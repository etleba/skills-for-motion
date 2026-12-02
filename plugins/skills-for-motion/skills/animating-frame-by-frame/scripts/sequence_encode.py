#!/usr/bin/env python3
"""Encode a frame sequence with its exposures to GIF, APNG or WebP, then decode the file and compare it with the
source; and measure palettes on real pixels.

Subcommands:
  encode   frames from a motion.frames/v1 manifest (durations per image) or a folder plus --fps. GIF: one
           median-cut palette built from all frames or from --palette-sample frames plus --palette-include
           ones (rare but important states), dither off unless --dither, binary transparency with one reserved
           index unless --matte flattens onto a colour, disposal to background when transparent, delays by
           cumulative centisecond rounding. APNG: lossless RGBA, each frame replacing the last. WebP: lossless
           unless --quality. Every format: --loops (0 plays forever). The written file is then decoded: frame
           count, delays, total time, loop field and, for every source image, the decoded frame showing at the
           midpoint of its exposure, compared pixel by pixel.
  palette  count the colours each frame really uses and the union over the sequence, and the error each frame
           would take from one shared palette of --colours entries (the frames that lose most hold states the
           palette should be built from). --authored keeps the older check of declared colour lists.

Usage:
  sequence_encode.py encode (--manifest m.json | --frames dir/ --fps 12) --output anim.gif|.png|.webp
      [--loops 0] [--matte "#ffffff"] [--dither] [--palette-sample 8] [--palette-include 0,14] [--quality 90] [--force]
  sequence_encode.py palette (--manifest m.json | --frames dir/) [--colours 256]
  sequence_encode.py palette --authored colours.json
  sequence_encode.py --self-test
Requires numpy and Pillow.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

from _fbf_io import (emit_json, fail_report, finding, finite, list_frames, load_json, overall, parse_hex,  # noqa: E402
                     write_bytes)

TOOL = "sequence_encode"
FRAMES_CONTRACT = "motion.frames/v1"


def load_sequence(manifest=None, frames=None, fps=None, pattern="*.png"):
    """(list of RGBA uint8 arrays, durations in microseconds, source paths)."""
    from PIL import Image
    if manifest:
        data = load_json(manifest)
        if data.get("contract") != FRAMES_CONTRACT:
            raise ValueError(f"expected a {FRAMES_CONTRACT} manifest")
        root = Path(manifest).resolve().parent
        paths = [root / row["path"] for row in data["frames"]]
        durations = [int(row["duration_us"]) for row in data["frames"]]
    else:
        if not fps:
            raise ValueError("--frames needs --fps")
        paths = list_frames(frames, pattern)
        rate = finite(fps, "fps", 1e-6)
        durations = [int(round((i + 1) * 1e6 / rate)) - int(round(i * 1e6 / rate)) for i in range(len(paths))]
    images = []
    for p in paths:
        with Image.open(p) as im:
            images.append(np.asarray(im.convert("RGBA")))
    if len({a.shape for a in images}) != 1:
        raise ValueError("frames must share one size")
    return images, durations, [str(p) for p in paths]


def gif_delays(durations_us):
    delays, cum_us, cum_cs = [], 0, 0
    for d in durations_us:
        cum_us += d
        step = max(1, round(cum_us / 10_000) - cum_cs)
        cum_cs += step
        delays.append(step * 10)
    return delays


def _flatten(rgba, matte):
    a = rgba[..., 3:4].astype(np.float64) / 255
    return np.round(rgba[..., :3] * a + np.asarray(matte) * 255 * (1 - a)).astype(np.uint8)


def build_palette(images, sample, include, colours, matte):
    """Median-cut palette from a mosaic of the chosen frames' visible pixels."""
    from PIL import Image
    n = len(images)
    if sample and sample < n:
        chosen = sorted(set(np.linspace(0, n - 1, sample).round().astype(int).tolist()) | set(include))
    else:
        chosen = sorted(set(range(n)) | set(include))
    pixels = []
    for i in chosen:
        rgba = images[i]
        if matte is not None:
            pixels.append(_flatten(rgba, matte).reshape(-1, 3))
        else:
            pixels.append(rgba[..., :3][rgba[..., 3] >= 128])
    flat = np.concatenate(pixels) if pixels else np.zeros((1, 3), np.uint8)
    if len(flat) == 0:
        flat = np.zeros((1, 3), np.uint8)
    width = 1024
    rows = -(-len(flat) // width)
    pad = np.concatenate([flat, np.repeat(flat[-1:], rows * width - len(flat), 0)])
    mosaic = Image.fromarray(pad.reshape(rows, width, 3))
    return mosaic.quantize(colors=colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE), chosen


def encode(images, durations, output, fmt=None, loops=0, matte=None, dither=False, sample=0, include=(),
           quality=None, force=False, sources=()):
    from PIL import Image
    fmt = (fmt or Path(output).suffix.lstrip(".")).lower()
    report = {"format": fmt, "frames_in": len(images), "loops": loops}
    if fmt == "gif":
        transparent = matte is None and any((a[..., 3] < 255).any() for a in images)
        palette_img, chosen = build_palette(images, sample, include, 255 if transparent else 256, matte)
        report.update(palette_built_from=chosen, transparency=transparent)
        frames = []
        for rgba in images:
            rgb = _flatten(rgba, matte) if matte is not None else rgba[..., :3]
            q = Image.fromarray(np.ascontiguousarray(rgb)).quantize(
                palette=palette_img, dither=Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE)
            if transparent:
                idx = np.asarray(q).copy()
                idx[rgba[..., 3] < 128] = 255
                pal = q.getpalette()[:768]
                pal += [0] * (768 - len(pal))
                q = Image.frombytes("P", q.size, idx.tobytes())
                q.putpalette(pal)
            frames.append(q)
        delays = gif_delays(durations)
        report["delays_ms"] = delays
        kwargs = dict(save_all=True, append_images=frames[1:], duration=delays, optimize=False,
                      disposal=2 if transparent else 1)
        if loops != 1:
            kwargs["loop"] = 0 if loops == 0 else loops - 1
        if transparent:
            kwargs["transparency"] = 255
        partial = sum(int(((a[..., 3] > 0) & (a[..., 3] < 255)).sum()) for a in images)
        report["partially_transparent_pixels"] = partial
        buffer = io.BytesIO()
        frames[0].save(buffer, format="GIF", **kwargs)
    elif fmt in ("png", "apng"):
        ims = [Image.fromarray(a) for a in images]
        buffer = io.BytesIO()
        ims[0].save(buffer, format="PNG", save_all=True, append_images=ims[1:],
                    duration=[d / 1000 for d in durations], loop=loops, disposal=0, blend=0)
    elif fmt == "webp":
        ims = [Image.fromarray(a) for a in images]
        buffer = io.BytesIO()
        opts = {"lossless": True} if quality is None else {"lossless": False, "quality": int(quality)}
        ims[0].save(buffer, format="WEBP", save_all=True, append_images=ims[1:],
                    duration=[int(round(d / 1000)) for d in durations], loop=loops, **opts)
    else:
        raise ValueError("output must end in .gif, .png (APNG) or .webp")
    write_bytes(output, buffer.getvalue(), force, sources)
    report["bytes"] = len(buffer.getvalue())
    return report


def decode(path):
    """[(RGBA uint8, duration ms)], loop field, format of a written animation."""
    from PIL import Image, ImageSequence
    out = []
    with Image.open(path) as im:
        fmt = im.format
        loop = im.info.get("loop")
        for frame in ImageSequence.Iterator(im):
            out.append((np.asarray(frame.convert("RGBA")), float(frame.info.get("duration", 0))))
    return out, loop, fmt


def verify(images, durations, decoded, matte=None):
    """Compare each source image with the decoded frame on screen at the midpoint of its exposure."""
    ends, t = [], 0.0
    for _, d in decoded:
        t += d
        ends.append(t)
    errors, start = [], 0.0
    for rgba, d in zip(images, durations):
        mid = start + d / 2000.0
        start += d / 1000.0
        k = next((i for i, e in enumerate(ends) if mid < e), len(decoded) - 1)
        got = decoded[k][0]
        if matte is not None:
            a = _flatten(rgba, matte).astype(int)
            b = _flatten(got, matte).astype(int)
        else:
            visible = rgba[..., 3] >= 128
            a = np.where(visible[..., None], rgba[..., :3], 0).astype(int)
            b = np.where(got[..., 3:4] >= 128, got[..., :3], 0).astype(int)
            alpha_wrong = int(((got[..., 3] >= 128) != visible).sum())
            if alpha_wrong:
                errors.append({"max": 255, "mean": float(alpha_wrong), "alpha_mismatch_px": alpha_wrong})
                continue
        diff = np.abs(a - b)
        errors.append({"max": int(diff.max()), "mean": round(float(diff.mean()), 3)})
    return errors, ends[-1] if ends else 0.0


def cmd_encode(args):
    images, durations, sources = load_sequence(args.manifest, args.frames, args.fps, args.pattern)
    matte = parse_hex(args.matte)[0] if args.matte else None
    include = [int(v) for v in args.palette_include.split(",")] if args.palette_include else []
    if any(not 0 <= i < len(images) for i in include):
        raise ValueError("--palette-include names a frame outside the sequence")
    rep = encode(images, durations, args.output, None, args.loops, matte, args.dither, args.palette_sample, include,
                 args.quality, args.force, sources + ([args.manifest] if args.manifest else []))
    decoded, loop, fmt = decode(args.output)
    errors, total_ms = verify(images, durations, decoded, matte)
    requested_ms = sum(durations) / 1000
    findings = []
    rep.update(decoded_frames=len(decoded), decoded_delays_ms=[d for _, d in decoded][:500], decoded_loop_field=loop,
               decoded_total_ms=total_ms, requested_total_ms=requested_ms,
               worst_frame_error=max((e["max"] for e in errors), default=0),
               mean_frame_error=round(float(np.mean([e["mean"] for e in errors])), 3) if errors else 0)
    if abs(total_ms - requested_ms) > 10:
        findings.append(finding("FAIL", "timing-changed", f"the file plays for {total_ms:.0f} ms, the source for "
                                f"{requested_ms:.0f} ms: an exposure was lost or rounded away"))
    if rep["format"] == "gif":
        short = [d for _, d in decoded if d < 20]
        if short:
            findings.append(finding("WARN", "gif-delay-under-20ms", f"{len(short)} GIF frames are under 20 ms; many "
                                    "browsers play those at 100 ms. Hold drawings for two or more frames, merge "
                                    "identical frames, or deliver APNG or WebP"))
        if rep.get("partially_transparent_pixels", 0) and rep.get("transparency"):
            findings.append(finding("WARN", "gif-binary-alpha", "soft edges were cut to on or off; they will show a "
                                    "hard or haloed edge. Give --matte for the page colour or deliver APNG or WebP",
                                    pixels=rep["partially_transparent_pixels"]))
        expected_loop = None if args.loops == 1 else (0 if args.loops == 0 else args.loops - 1)
        if loop != expected_loop:
            findings.append(finding("WARN", "loop-field", f"the GIF loop field reads {loop!r}, expected {expected_loop!r}"))
    if rep["worst_frame_error"] > (48 if rep["format"] == "gif" else 2 if args.quality is None else 40):
        worst = int(np.argmax([e["max"] for e in errors]))
        findings.append(finding("WARN", "decoded-error", f"frame {worst} differs from its source by up to "
                                f"{rep['worst_frame_error']} levels after decoding: build the palette from frames that "
                                "hold that state (--palette-include), or raise quality", frame=worst))
    findings = findings or [finding("PASS", "decoded-matches", "the decoded file keeps the exposures and pictures "
                                    "within the format's tolerance; watch it in the target player")]
    rep.update(output=str(args.output), per_frame_error=errors[:500], findings=findings, status=overall(findings))
    return {"tool": TOOL, "operation": "encode", **rep}


def cmd_palette(args):
    from PIL import Image
    if args.authored:
        spec = load_json(args.authored)
        limit = int(spec.get("max_colors", 256))
        union, rows, findings = set(), [], []
        for i, f in enumerate(spec.get("frames", [])):
            cols = {str(c).lower() for c in f.get("colors", [])}
            union |= cols
            rows.append({"id": str(f.get("id", i)), "declared_colours": len(cols)})
            if len(cols) > limit:
                findings.append(finding("WARN", "frame-palette", "a frame declares more colours than the budget",
                                        id=f.get("id", i), count=len(cols)))
        if len(union) > limit:
            findings.append(finding("WARN", "shared-palette", "the union of declared colours exceeds the budget",
                                    count=len(union)))
        findings = findings or [finding("PASS", "within-budget", "declared colours fit the budget")]
        return {"tool": TOOL, "operation": "palette (declared lists)", "shared_declared_colours": len(union),
                "frames": rows, "findings": findings, "status": overall(findings),
                "note": "declared lists are not pixels; run palette on the frames to measure what they use"}
    images, _, sources = load_sequence(args.manifest, args.frames, args.fps or 1, args.pattern)
    colours = int(args.colours)
    if not 2 <= colours <= 256:
        raise ValueError("--colours must be 2 to 256")
    union, rows = set(), []
    pal, _ = build_palette(images, 0, (), colours, None)
    for i, rgba in enumerate(images):
        visible = rgba[..., :3][rgba[..., 3] >= 128]
        packed = (visible[:, 0].astype(np.int64) << 16) | (visible[:, 1].astype(np.int64) << 8) | visible[:, 2]
        uniq = np.unique(packed)
        union.update(uniq.tolist()[:200000])
        q = Image.fromarray(np.ascontiguousarray(rgba[..., :3])).quantize(palette=pal, dither=Image.Dither.NONE)
        back = np.asarray(q.convert("RGB")).astype(int)
        err = np.abs(back - rgba[..., :3].astype(int))[rgba[..., 3] >= 128]
        rows.append({"frame": Path(sources[i]).name, "colours": int(len(uniq)),
                     "shared_palette_error_mean": round(float(err.mean()), 3) if err.size else 0.0,
                     "shared_palette_error_max": int(err.max()) if err.size else 0})
    worst = sorted(range(len(rows)), key=lambda i: -rows[i]["shared_palette_error_max"])[:5]
    findings = []
    if len(union) > colours:
        findings.append(finding("WARN", "needs-quantising", f"the sequence uses {len(union)} colours; a {colours}-entry "
                                "palette will merge some. Build it from all frames, or include the worst frames",
                                worst_frames=[rows[i]["frame"] for i in worst]))
    findings = findings or [finding("PASS", "fits-palette", "every colour fits one shared palette")]
    return {"tool": TOOL, "operation": "palette", "colours_in_sequence": len(union), "palette_size": colours,
            "frames": rows, "worst_frames": [rows[i]["frame"] for i in worst], "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image
    w, h = 48, 32
    images, durations = [], [83333, 83334, 83333, 250000, 41667]
    for i in range(5):
        a = np.zeros((h, w, 4), np.uint8)
        a[4:28, 4 + 6 * i:16 + 6 * i] = (30 + 40 * i, 90, 200 - 30 * i, 255)
        a[0:3, :, :] = (250, 250, 250, 255)
        images.append(a)
    images[3][20:24, 40:44] = (255, 0, 0, 255)          # a rare state seen in one frame only
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for fmt in ("gif", "png", "webp"):
            out = root / f"a.{fmt}"
            rep = encode(images, durations, out, loops=0)
            decoded, loop, _ = decode(out)
            errors, total = verify(images, durations, decoded)
            assert abs(total - sum(durations) / 1000) <= 10, (fmt, total)
            assert max(e["max"] for e in errors) <= (48 if fmt == "gif" else 0), (fmt, errors)
        try:
            encode(images, durations, root / "a.gif")
            raise AssertionError("existing output must not be replaced without force")
        except FileExistsError:
            pass
        # a 16 ms exposure is raised to the 10 ms floor and flagged; soft alpha in GIF is flagged
        soft = [im.copy() for im in images]
        soft[0][10, 10, 3] = 100
        frames = root / "soft"
        frames.mkdir()
        for i, im in enumerate(soft):
            Image.fromarray(im).save(frames / f"s{i}.png")
        ns = argparse.Namespace(manifest=None, frames=str(frames), fps=60, pattern="*.png", output=str(root / "s.gif"),
                                loops=1, matte=None, dither=False, palette_sample=0, palette_include="3", quality=None,
                                force=False)
        rep = cmd_encode(ns)
        codes = {f["code"] for f in rep["findings"]}
        assert {"gif-delay-under-20ms", "gif-binary-alpha"} <= codes, codes
        assert rep["decoded_loop_field"] is None, rep["decoded_loop_field"]
        pal = cmd_palette(argparse.Namespace(authored=None, manifest=None, frames=str(frames), fps=1, pattern="*.png",
                                             colours=4))
        assert pal["colours_in_sequence"] > 4 and pal["status"] == "WARN"
        spec = root / "declared.json"
        spec.write_text(json.dumps({"frames": [{"id": "1", "colors": ["#000", "#fff"]},
                                               {"id": "2", "colors": ["#000", "#f00"]}], "max_colors": 2}))
        declared = cmd_palette(argparse.Namespace(authored=str(spec)))
        assert declared["shared_declared_colours"] == 3 and declared["status"] == "WARN"
    return {"tool": TOOL, "self_test": "PASS", "checks": ["gif", "apng", "webp", "midpoint timing",
                                                          "refuse overwrite", "short gif delay", "binary alpha",
                                                          "play once", "pixel palette", "declared palette"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    for name in ("encode", "palette"):
        p = sub.add_parser(name)
        p.add_argument("--manifest")
        p.add_argument("--frames")
        p.add_argument("--fps", type=float)
        p.add_argument("--pattern", default="*.png")
        if name == "encode":
            p.add_argument("--output", required=True)
            p.add_argument("--loops", type=int, default=0, help="number of plays; 0 plays forever")
            p.add_argument("--matte", help="flatten onto this page colour instead of GIF binary transparency")
            p.add_argument("--dither", action="store_true", help="Floyd-Steinberg dither (can crawl between frames)")
            p.add_argument("--palette-sample", type=int, default=0, help="build the GIF palette from N evenly spaced frames")
            p.add_argument("--palette-include", help="frame indices (from 0) that must inform the palette")
            p.add_argument("--quality", type=float, help="lossy WebP quality; lossless when omitted")
            p.add_argument("--force", action="store_true")
        else:
            p.add_argument("--colours", type=int, default=256)
            p.add_argument("--authored", help="JSON of declared colour lists per frame (no pixels read)")
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose encode or palette, or --self-test")
    try:
        if args.cmd == "encode":
            if args.loops < 0:
                raise ValueError("--loops must be 0 (forever) or a number of plays")
            report = cmd_encode(args)
        else:
            if not (args.authored or args.manifest or args.frames):
                raise ValueError("give --manifest, --frames or --authored")
            report = cmd_palette(args)
        emit_json(report)
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
