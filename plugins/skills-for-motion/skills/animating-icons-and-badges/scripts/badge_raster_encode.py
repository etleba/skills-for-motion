#!/usr/bin/env python3
"""Encode an ordered frame sequence as an animated GIF, APNG or WebP badge, then decode it and compare.

GIF branch: one shared palette built from the frames you name (all by default, so rare but
important states are included), optional reserved transparent index with a binary alpha
threshold, no dithering by default, and centisecond timing with the rounding error carried
forward so the total stays on time. APNG and WebP keep full colour and alpha.

Every branch merges identical adjacent frames (summing their exposure), writes atomically,
refuses to overwrite without --force, then reopens the result and reports decoded frame count,
exposures, play count and per-frame pixel error against the source composited on the same matte.

Usage:
  badge_raster_encode.py --frames DIR [--pattern "*.png"] (--duration-ms N | --durations 80,80,600 | --manifest m.json)
                         --format gif|apng|webp --output out.gif [--plays 1] [--matte "#ffffff"]
                         [--alpha-threshold 128] [--colors 256] [--dither none|floyd]
                         [--palette-frames all|sample:N] [--include-frames 3,7] [--lossy --quality 90]
                         [--report report.json] [--force]
  badge_raster_encode.py --self-test

A manifest is {"frames": [{"path": "f000.png", "duration_ms": 80}, ...]}, paths relative to the manifest.
--plays 0 means repeat forever (reported as a warning). Requires Pillow and numpy.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finding, finite, natural_key, overall, parse_colour, save_image  # noqa: E402

try:
    import numpy as np
    from PIL import Image
except ImportError as exc:  # pragma: no cover - reported at run time
    np = Image = None
    IMPORT_ERROR = exc
else:
    IMPORT_ERROR = None

GIF_MIN_DELAY_MS = 20


def load_sequence(frames_dir=None, pattern="*.png", manifest=None, duration_ms=None, durations=None):
    """Return [(path, duration_ms)] in playback order."""
    if manifest:
        manifest_path = Path(manifest)
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        rows = data.get("frames") if isinstance(data, dict) else None
        if not rows:
            raise ValueError("manifest needs a non-empty 'frames' list")
        sequence = []
        for index, row in enumerate(rows):
            path = Path(row["path"])
            path = path if path.is_absolute() else manifest_path.parent / path
            sequence.append((path, finite(row.get("duration_ms"), f"frames[{index}].duration_ms", minimum=1)))
        return sequence
    if not frames_dir:
        raise ValueError("give --frames or --manifest")
    paths = sorted((p for p in Path(frames_dir).glob(pattern) if p.is_file()), key=natural_key)
    if not paths:
        raise ValueError(f"no frames match {pattern} in {frames_dir}")
    if durations:
        values = [finite(float(v), "durations", minimum=1) for v in durations.split(",")]
        if len(values) != len(paths):
            raise ValueError(f"{len(values)} durations for {len(paths)} frames")
    elif duration_ms is not None:
        values = [finite(duration_ms, "duration-ms", minimum=1)] * len(paths)
    else:
        raise ValueError("give --duration-ms, --durations or a manifest with durations")
    return list(zip(paths, values))


def _open_rgba(path, size=None):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
    if size and rgba.size != size:
        raise ValueError(f"{path} is {rgba.size}, expected {size}; resize frames deliberately before encoding")
    return rgba


def _composite(rgba, matte):
    base = Image.new("RGBA", rgba.size, matte + (255,))
    return Image.alpha_composite(base, rgba).convert("RGB")


def merge_identical(frames, durations):
    merged_frames, merged_durations, merged_from = [], [], []
    for index, (frame, duration) in enumerate(zip(frames, durations)):
        if merged_frames and np.array_equal(np.asarray(frame), np.asarray(merged_frames[-1])):
            merged_durations[-1] += duration
            merged_from[-1].append(index)
        else:
            merged_frames.append(frame)
            merged_durations.append(duration)
            merged_from.append([index])
    return merged_frames, merged_durations, merged_from


def centisecond_schedule(durations_ms, minimum_ms=GIF_MIN_DELAY_MS):
    """Quantise exposures to 10 ms steps, carrying rounding error forward; report clamps and drift."""
    encoded, cumulative_target, cumulative_encoded, clamped = [], 0.0, 0, []
    for index, duration in enumerate(durations_ms):
        cumulative_target += duration
        step = int(round(cumulative_target / 10.0)) * 10 - cumulative_encoded
        if step < minimum_ms:
            clamped.append(index)
            step = minimum_ms
        encoded.append(step)
        cumulative_encoded += step
    return encoded, {"requested_total_ms": round(cumulative_target, 3), "encoded_total_ms": cumulative_encoded,
                     "drift_ms": round(cumulative_encoded - cumulative_target, 3), "clamped_frames": clamped}


def _palette_source(frames_rgba, indices, matte, threshold, transparent):
    pixels = []
    for index in indices:
        array = np.asarray(frames_rgba[index])
        rgb = np.asarray(_composite(frames_rgba[index], matte)) if not transparent else array[..., :3]
        mask = array[..., 3] >= threshold if transparent else np.ones(array.shape[:2], bool)
        pixels.append(rgb[mask])
    stack = np.concatenate(pixels) if pixels else np.zeros((1, 3), np.uint8)
    if len(stack) == 0:
        stack = np.zeros((1, 3), np.uint8)
    limit = 1_000_000
    if len(stack) > limit:
        stack = stack[:: int(np.ceil(len(stack) / limit))]
    return Image.fromarray(stack.reshape(1, -1, 3).astype(np.uint8), "RGB")


def encode_gif(frames_rgba, durations, plays, matte, threshold, colors, dither, palette_indices):
    alphas = [np.asarray(f)[..., 3] for f in frames_rgba]
    partial = any(((a > 0) & (a < 255)).any() for a in alphas)
    transparent = matte is None and any((a < threshold).any() for a in alphas)
    notes = []
    effective_matte = matte or (255, 255, 255)
    if partial:
        notes.append(f"partially transparent pixels were flattened onto {effective_matte}; GIF has only binary transparency, "
                     "so pass --matte with the real background or use APNG/WebP for soft edges")
    content_colors = colors - 1 if transparent else colors
    source = _palette_source(frames_rgba, palette_indices, effective_matte, threshold, transparent)
    palette_image = source.quantize(colors=max(1, content_colors), method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    full = palette_image.getpalette()
    used_indices = sorted(i for _, i in palette_image.getcolors(maxcolors=256))
    palette = [c for i in used_indices for c in full[3 * i:3 * i + 3]]
    used = len(used_indices)
    colours = np.array(palette, dtype=np.int32).reshape(-1, 3)
    if transparent:
        palette = palette + [255, 0, 255]
        transparent_index = used
    else:
        transparent_index = None
    mapper = Image.new("P", (1, 1))
    mapper.putpalette(palette[: 3 * used])
    dither_mode = Image.Dither.FLOYDSTEINBERG if dither == "floyd" else Image.Dither.NONE
    indexed = []
    for frame in frames_rgba:
        rgb = _composite(frame, effective_matte)
        mapped = rgb.quantize(palette=mapper, dither=dither_mode)
        array = np.asarray(mapped).copy()
        stray = array >= used
        if stray.any():  # a padded palette slot was chosen: map those pixels to the nearest real colour
            pixels = np.asarray(rgb, dtype=np.int32)[stray]
            nearest = ((pixels[:, None, :] - colours[None, :, :]) ** 2).sum(-1).argmin(1)
            array[stray] = nearest
        if transparent:
            array[np.asarray(frame)[..., 3] < threshold] = transparent_index
        image = Image.fromarray(array, "P")
        image.putpalette(palette)
        indexed.append(image)
    schedule, timing = centisecond_schedule(durations)
    save = {"save_all": True, "append_images": indexed[1:], "duration": schedule, "optimize": False,
            "disposal": 2 if transparent else 1}
    if transparent:
        save["transparency"] = transparent_index
    if plays == 0:
        save["loop"] = 0
    elif plays > 1:
        save["loop"] = plays - 1
        notes.append("GIF loop field = plays - 1: browsers commonly play the loop field + 1 times; confirm on the target")
    return indexed[0], save, timing, {"palette_colours": used, "transparent_index": transparent_index,
                                      "dither": dither, "notes": notes}


def _decoded_frames(path):
    out = []
    with Image.open(path) as image:
        for index in range(getattr(image, "n_frames", 1)):
            image.seek(index)
            out.append((image.convert("RGBA").copy(), image.info.get("duration", 0) or 0))
    return out


def compare_decoded(path, source_frames, source_durations, matte):
    decoded = _decoded_frames(path)
    starts, t = [], 0.0
    for _, duration in decoded:
        starts.append(t)
        t += duration
    rows, src_t = [], 0.0
    for index, (frame, duration) in enumerate(zip(source_frames, source_durations)):
        probe = src_t + duration / 2.0  # exposure midpoint survives small timebase rounding
        which = max(i for i, s in enumerate(starts) if s <= probe) if starts else 0
        a = np.asarray(_composite(frame, matte), dtype=np.int16)
        b = np.asarray(_composite(decoded[which][0], matte), dtype=np.int16)
        diff = np.abs(a - b)
        rows.append({"frame": index, "decoded_frame": which, "mean_abs_error": round(float(diff.mean()), 3),
                     "max_abs_error": int(diff.max())})
        src_t += duration
    return {"decoded_frames": len(decoded), "decoded_total_ms": round(t, 3), "frames": rows,
            "worst_max_abs_error": max(r["max_abs_error"] for r in rows),
            "worst_mean_abs_error": max(r["mean_abs_error"] for r in rows)}


def encode(sequence, fmt, output, plays=1, matte=None, threshold=128, colors=256, dither="none",
           palette_frames="all", include_frames=(), lossy=False, quality=90, force=False, merge=True):
    if IMPORT_ERROR:
        raise RuntimeError(f"Pillow and numpy are required: {IMPORT_ERROR}")
    if fmt not in ("gif", "apng", "webp"):
        raise ValueError("format must be gif, apng or webp")
    if not 2 <= colors <= 256:
        raise ValueError("colors must be 2..256")
    if plays < 0:
        raise ValueError("plays must be >= 0 (0 = repeat forever)")
    findings = []
    first = _open_rgba(sequence[0][0])
    frames = [first] + [_open_rgba(p, first.size) for p, _ in sequence[1:]]
    durations = [float(d) for _, d in sequence]
    source_frames, source_durations = frames, durations
    merged_from = [[i] for i in range(len(frames))]
    if merge:
        frames, durations, merged_from = merge_identical(frames, durations)
    if len(frames) < len(source_frames):
        findings.append(finding("PASS", "merged-identical", "identical adjacent frames were merged and their exposures summed",
                                groups=[g for g in merged_from if len(g) > 1]))
    report = {"tool": "badge_raster_encode", "format": fmt, "output": str(output), "source_frames": len(source_frames),
              "encoded_frames": len(frames), "plays": plays, "size": list(first.size)}
    if fmt == "gif":
        if palette_frames == "all":
            indices = list(range(len(frames)))
        else:
            match = re.fullmatch(r"sample:(\d+)", palette_frames)
            if not match:
                raise ValueError("palette-frames must be 'all' or 'sample:N'")
            n = max(1, int(match.group(1)))
            indices = sorted({round(i * (len(frames) - 1) / max(1, n - 1)) for i in range(n)})
        lookup = {src: k for k, group in enumerate(merged_from) for src in group}
        indices = sorted(set(indices) | {lookup[i] for i in include_frames if i in lookup})
        head, save, timing, detail = encode_gif(frames, durations, plays, matte, threshold, colors, dither, indices)
        report.update({"timing": timing, "gif": detail, "palette_frames": indices})
        if timing["clamped_frames"]:
            findings.append(finding("WARN", "delay-clamped", "exposures under 20 ms were raised to 20 ms; merge frames or use APNG/WebP to keep the cadence",
                                    frames=timing["clamped_frames"], drift_ms=timing["drift_ms"]))
        save_image(head, output, force=force, format="GIF", **save)
        compare_matte = matte or (255, 255, 255)
    else:
        save = {"save_all": True, "append_images": frames[1:], "duration": [int(round(d)) for d in durations],
                "loop": plays}
        if fmt == "webp":
            save.update({"lossless": not lossy, "quality": quality, "method": 6})
            target_format = "WEBP"
        else:
            target_format = "PNG"
        save_image(frames[0], output, force=force, format=target_format, **save)
        report["timing"] = {"requested_total_ms": sum(durations), "encoded_total_ms": sum(save["duration"])}
        compare_matte = matte or (255, 255, 255)
    if plays == 0:
        findings.append(finding("WARN", "infinite-loop", "encoded to repeat forever; a badge normally plays a finite number of times"))
    comparison = compare_decoded(output, source_frames, source_durations, compare_matte)
    report["decoded"] = comparison
    if abs(comparison["decoded_total_ms"] - report["timing"]["encoded_total_ms"]) > 1:
        findings.append(finding("FAIL", "timing-readback", "decoded total duration differs from the encoded schedule",
                                decoded=comparison["decoded_total_ms"], encoded=report["timing"]["encoded_total_ms"]))
    from badge_media_inspect import inspect_path
    report["container"] = inspect_path(output, allow_infinite=plays == 0)
    report["findings"] = findings + [f for f in report["container"]["findings"] if f["code"] not in ("infinite-loop",)]
    report["status"] = overall(report["findings"])
    return report


def _self_test():
    import os
    if IMPORT_ERROR:
        return {"status": "NOT RUN", "reason": str(IMPORT_ERROR)}
    with tempfile.TemporaryDirectory() as tmp:
        frames_dir = Path(tmp) / "frames"
        frames_dir.mkdir()
        colours = [(30, 120, 220), (30, 120, 220), (230, 70, 40), (40, 170, 90)]
        for i, colour in enumerate(colours):
            image = Image.new("RGBA", (40, 16), (0, 0, 0, 0))
            for x in range(4 + i * 6, 14 + i * 6):
                for y in range(3, 13):
                    image.putpixel((x, y), colour + (255,))
            image.save(frames_dir / f"f{i:03d}.png")
        identical = frames_dir / "f001.png"
        Image.open(frames_dir / "f000.png").save(identical)
        sequence = load_sequence(frames_dir, "*.png", durations="83,83,83,600")
        gif_out = Path(tmp) / "badge.gif"
        report = encode(sequence, "gif", gif_out, plays=1)
        assert report["encoded_frames"] == 3 and report["decoded"]["decoded_frames"] == 3, report
        assert report["timing"]["encoded_total_ms"] == 850 and abs(report["timing"]["drift_ms"]) <= 5, report["timing"]
        assert report["gif"]["transparent_index"] is not None and report["gif"]["palette_colours"] == 3
        assert report["decoded"]["worst_max_abs_error"] == 0, report["decoded"]
        assert report["container"]["media"]["loop"]["plays"] == 1
        # A palette built only from the opening frame loses the later red and green states...
        thin = encode(sequence, "gif", Path(tmp) / "thin.gif", palette_frames="sample:1")
        assert thin["decoded"]["worst_max_abs_error"] > 100, thin["decoded"]
        # ...and naming those rare frames restores them.
        named = encode(sequence, "gif", Path(tmp) / "named.gif", palette_frames="sample:1", include_frames=(2, 3))
        assert named["decoded"]["worst_max_abs_error"] == 0, named["decoded"]
        try:
            encode(sequence, "gif", gif_out)
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
        apng = encode(sequence, "apng", Path(tmp) / "badge.png", plays=2)
        assert apng["container"]["media"]["format"] == "APNG" and apng["container"]["media"]["loop"]["plays"] == 2
        assert apng["decoded"]["worst_max_abs_error"] == 0 and apng["decoded"]["decoded_total_ms"] == 849
        webp = encode(sequence, "webp", Path(tmp) / "badge.webp")
        assert webp["decoded"]["worst_max_abs_error"] == 0
        schedule, timing = centisecond_schedule([16.7] * 6)
        assert timing["clamped_frames"] and timing["encoded_total_ms"] == 120
        schedule, timing = centisecond_schedule([33.3] * 6)
        assert schedule == [30, 40, 30, 30, 40, 30] and timing["drift_ms"] == 0.2
        return {"status": "PASS", "gif_frames": report["encoded_frames"], "gif_total_ms": report["timing"]["encoded_total_ms"],
                "apng_total_ms": apng["decoded"]["decoded_total_ms"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--frames")
    parser.add_argument("--pattern", default="*.png")
    parser.add_argument("--manifest")
    parser.add_argument("--duration-ms", type=float)
    parser.add_argument("--durations", help="comma-separated exposures in ms, one per frame")
    parser.add_argument("--format", choices=["gif", "apng", "webp"])
    parser.add_argument("--output")
    parser.add_argument("--plays", type=int, default=1, help="total plays; 0 repeats forever")
    parser.add_argument("--matte", help="flatten alpha onto this #rrggbb colour")
    parser.add_argument("--alpha-threshold", type=int, default=128)
    parser.add_argument("--colors", type=int, default=256)
    parser.add_argument("--dither", choices=["none", "floyd"], default="none")
    parser.add_argument("--palette-frames", default="all")
    parser.add_argument("--include-frames", default="", help="source frame indices that must shape the palette")
    parser.add_argument("--lossy", action="store_true", help="WebP: lossy instead of lossless")
    parser.add_argument("--quality", type=int, default=90)
    parser.add_argument("--no-merge", action="store_true", help="keep identical adjacent frames")
    parser.add_argument("--report")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = _self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    if not args.format or not args.output:
        parser.error("--format and --output are required")
    sequence = load_sequence(args.frames, args.pattern, args.manifest, args.duration_ms, args.durations)
    include = tuple(int(v) for v in args.include_frames.split(",") if v.strip())
    report = encode(sequence, args.format, args.output, args.plays, parse_colour(args.matte) if args.matte else None,
                    args.alpha_threshold, args.colors, args.dither, args.palette_frames, include, args.lossy,
                    args.quality, args.force, not args.no_merge)
    emit_json(report, args.report, args.force, sources=[p for p, _ in sequence])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
