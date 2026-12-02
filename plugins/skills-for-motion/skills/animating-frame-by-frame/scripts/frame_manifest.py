#!/usr/bin/env python3
"""Frame folders and their timing manifests: scan numbering, collect a manifest, validate it, inspect the frames,
normalise them to one pixel format, change one frame's hold, and quantise durations to GIF centiseconds.

A manifest (contract motion.frames/v1) keeps pixels and presentation time apart: each row names a PNG beside
the manifest and its duration in microseconds, so a long hold is one stored image with a long duration.

Subcommands:
  scan       group file names into numbered sequences (prefix, number, extension) and report the first and last
             number, gaps against --step, numbers claimed by two files (shot_0003.png and shot_003.png), mixed
             padding and names that match no sequence. Works on a folder or a JSON list of names.
  collect    write a manifest for a folder of PNGs in natural order, with durations from --default-ms or a
             timings file (a list of milliseconds, a {filename: ms} map, or another manifest), each frame's
             SHA-256 and byte size; refuses mixed sizes or pixel modes.
  validate   check a manifest: contract, canvas, every path stays inside its folder and is a real PNG of the
             canvas size in RGBA, hashes, the total duration, frame and byte limits.
  inspect    validate, then report identical frames (by hash), blank frames, single-colour frames, alpha
             coverage, duration spread and how many pixels change between neighbours.
  normalise  rewrite every frame as 8-bit RGBA PNG (frame-000000.png onwards) with a fresh manifest.
  hold       set one frame's duration (a hold) and write a new manifest that points at the same frames.
  quantize   convert microsecond durations to GIF delays in centiseconds by cumulative rounding, so the total
             stays right and no frame is under 10 ms; reports the per-frame and total error.

Usage:
  frame_manifest.py scan --frames dir/ [--step 1] [--pattern "*"] | --names names.json
  frame_manifest.py collect --frames dir/ --output manifest.json [--default-ms 40] [--timings t.json] [--force]
  frame_manifest.py validate --manifest m.json
  frame_manifest.py inspect --manifest m.json
  frame_manifest.py normalise --manifest m.json --out-dir out/ [--force]
  frame_manifest.py hold --manifest m.json --frame 5 --duration-ms 500 --output held.json [--force]
  frame_manifest.py quantize 16667 16667 16667 50000
  frame_manifest.py --self-test
Requires numpy and Pillow.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

from _fbf_io import (dumps, emit_json, fail_report, finding, load_json, natural_key, output_folder, overall,  # noqa: E402
                     sha256, write_bytes, write_text)

TOOL = "frame_manifest"
FRAMES_CONTRACT = "motion.frames/v1"


@dataclass(frozen=True)
class FrameLimits:
    max_frames: int = 20000
    max_output_bytes: int = 4 * 1024 ** 3
    max_single_file_bytes: int = 256 * 1024 ** 2
    max_width: int = 20000
    max_height: int = 20000
    max_decoded_pixels: int = 20000 * 20000


# ---------------------------------------------------------------- scan
NUMBERED = re.compile(r"^(.*?)(\d+)(\.[^.]+)$")


def scan_names(names, step=1, pattern=None):
    rx = re.compile(pattern) if pattern else NUMBERED
    groups, unmatched = {}, []
    for name in names:
        m = rx.match(name)
        if not m:
            unmatched.append(name)
            continue
        prefix, digits, ext = m.groups()
        groups.setdefault((prefix, ext.lower()), []).append((int(digits), digits, name))
    findings, sequences = [], []
    for (prefix, ext), items in sorted(groups.items()):
        by_number = {}
        for number, digits, name in items:
            by_number.setdefault(number, []).append(name)
        numbers = sorted(by_number)
        first, last = numbers[0], numbers[-1]
        expected = set(range(first, last + 1, step))
        missing = sorted(expected - set(numbers))
        off_step = sorted(n for n in numbers if (n - first) % step)
        doubled = {n: v for n, v in by_number.items() if len(v) > 1}
        widths = sorted({len(d) for _, d, _ in items})
        sequences.append({"prefix": prefix, "extension": ext, "first": first, "last": last, "files": len(items),
                          "numbers": len(numbers), "missing": missing[:500], "off_step": off_step[:500],
                          "claimed_twice": {str(k): v for k, v in sorted(doubled.items())[:100]},
                          "padding_widths": widths})
        if doubled:
            findings.append(finding("FAIL", "number-claimed-twice", f"{len(doubled)} frame numbers in {prefix}*{ext} "
                                    "belong to two files: keep the right take and rename or remove the other before "
                                    "anything orders these frames", prefix=prefix, numbers=sorted(doubled)[:50]))
        if missing:
            findings.append(finding("WARN", "frame-gap", f"{len(missing)} numbers are missing from {prefix}*{ext} "
                                    f"(step {step}): find the missing captures or confirm the gaps are intended",
                                    prefix=prefix, missing=missing[:50]))
        if off_step:
            findings.append(finding("WARN", "off-step", f"numbers in {prefix}*{ext} do not follow step {step}",
                                    prefix=prefix, numbers=off_step[:50]))
        if len(widths) > 1 and not (widths == [len(str(last))] or min(widths) >= len(str(last))):
            findings.append(finding("WARN", "mixed-padding", "numbers use different zero padding, so plain text sorting "
                                    "misorders them; renumber with one width", prefix=prefix, widths=widths))
    if len(sequences) > 1:
        findings.append(finding("WARN", "several-sequences", f"{len(sequences)} differently named sequences share the "
                                "folder; make sure the right one is used", prefixes=[s["prefix"] for s in sequences]))
    if unmatched:
        findings.append(finding("WARN", "unmatched-files", "some names carry no frame number", names=unmatched[:50]))
    findings = findings or [finding("PASS", "numbering-continuous", "one sequence, no gaps and no number used twice")]
    return {"tool": TOOL, "operation": "scan", "step": step, "sequences": sequences, "unmatched": unmatched[:200],
            "findings": findings, "status": overall(findings),
            "note": "numbering continuity is not picture continuity; open the frames to check them"}


# ---------------------------------------------------------------- manifest helpers
def _safe_relative_file(root, raw):
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("frame path must be a non-empty string")
    candidate = Path(raw)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"unsafe frame path: {raw}")
    full = root / candidate
    if full.is_symlink():
        raise ValueError(f"symlinked frame is not allowed: {raw}")
    try:
        resolved = full.resolve(strict=True)
    except FileNotFoundError as exc:
        raise ValueError(f"frame does not exist: {raw}") from exc
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"frame escapes the manifest folder: {raw}") from exc
    if not resolved.is_file():
        raise ValueError(f"frame is not a regular file: {raw}")
    return resolved


def _png_paths(directory):
    directory = Path(directory).expanduser().resolve()
    if not directory.is_dir():
        raise ValueError(f"frame folder not found: {directory}")
    paths = sorted((p for p in directory.iterdir() if p.is_file() and p.suffix.lower() == ".png"), key=natural_key)
    if not paths:
        raise ValueError(f"no PNG frames in {directory}")
    return paths


def _durations(path, frame_paths, default_us):
    if path is None:
        return [default_us] * len(frame_paths)
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, list):
        if len(data) != len(frame_paths):
            raise ValueError("a timing list needs one entry per frame")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0 for v in data):
            raise ValueError("timing list entries must be positive milliseconds")
        return [int(round(float(v) * 1000)) for v in data]
    if isinstance(data, dict) and data.get("contract") == FRAMES_CONTRACT:
        rows = data.get("frames")
        if not isinstance(rows, list) or len(rows) != len(frame_paths):
            raise ValueError("the timing manifest's frame count does not match the folder")
        return [int(row["duration_us"]) for row in rows]
    if isinstance(data, dict):
        values = []
        for frame in frame_paths:
            value = data.get(frame.name, default_us / 1000)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
                raise ValueError(f"invalid duration for {frame.name}")
            values.append(int(round(float(value) * 1000)))
        return values
    raise ValueError(f"timings must be a list, a filename map or a {FRAMES_CONTRACT} manifest")


def collect_manifest(directory, default_ms=40, timings=None, iterations="infinite", static_frame=None):
    from PIL import Image
    if default_ms <= 0:
        raise ValueError("--default-ms must be positive")
    paths = _png_paths(directory)
    durations = _durations(timings, paths, int(default_ms * 1000))
    size = mode = None
    rows, total_bytes = [], 0
    for path, duration_us in zip(paths, durations):
        with Image.open(path) as image:
            image.load()
            if image.mode not in {"RGB", "RGBA"}:
                raise ValueError(f"frame {path.name} is {image.mode}; run normalise first")
            if size is None:
                size, mode = image.size, image.mode
            elif image.size != size:
                raise ValueError(f"mixed frame sizes: {path.name} is {image.size}, expected {size}")
            elif image.mode != mode:
                raise ValueError(f"mixed pixel modes: {path.name} is {image.mode}, expected {mode}")
        total_bytes += path.stat().st_size
        rows.append({"path": path.name, "duration_us": int(duration_us), "sha256": sha256(path),
                     "bytes": path.stat().st_size})
    if static_frame is not None and not (0 <= static_frame < len(rows)):
        raise ValueError("the static frame index is outside the frame list")
    manifest = {"contract": FRAMES_CONTRACT,
                "canvas": {"width": size[0], "height": size[1], "pixel_format": "rgba8" if mode == "RGBA" else "rgb8",
                           "colour_space": "srgb", "alpha": "straight" if mode == "RGBA" else "none"},
                "frames": rows, "total_duration_us": sum(durations), "playback": {"iterations": iterations},
                "summary": {"frame_count": len(rows), "bytes": total_bytes}}
    if static_frame is not None:
        manifest["static_alternative"] = {"frame_index": static_frame}
    return manifest


def validate_manifest(path, limits=None, verify_hashes=True, require_rgba=False):
    from PIL import Image
    limits = limits or FrameLimits()
    path = Path(path).expanduser().resolve()
    data = load_json(path)
    errors, warnings = [], []
    if data.get("contract") != FRAMES_CONTRACT:
        errors.append(f"unsupported contract {data.get('contract')!r}; expected {FRAMES_CONTRACT}")
    canvas = data.get("canvas") if isinstance(data.get("canvas"), dict) else {}
    if not canvas:
        errors.append("canvas must be an object")
    width, height = canvas.get("width"), canvas.get("height")
    if not isinstance(width, int) or not 1 <= width <= limits.max_width:
        errors.append("canvas.width is missing or outside the limits")
    if not isinstance(height, int) or not 1 <= height <= limits.max_height:
        errors.append("canvas.height is missing or outside the limits")
    if isinstance(width, int) and isinstance(height, int) and width * height > limits.max_decoded_pixels:
        errors.append("canvas pixel count exceeds the decode limit")
    rows = data.get("frames") if isinstance(data.get("frames"), list) else []
    if not rows:
        errors.append("frames must be a non-empty list")
    if len(rows) > limits.max_frames:
        errors.append(f"{len(rows)} frames exceed the limit of {limits.max_frames}")
    root = path.parent
    total_bytes = total_duration = 0
    seen = set()
    expected_mode = "RGBA" if (require_rgba or canvas.get("alpha") == "straight") else "RGB"
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"frames[{index}] must be an object")
            continue
        duration = row.get("duration_us")
        if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
            errors.append(f"frames[{index}].duration_us must be a positive integer")
            continue
        total_duration += duration
        raw = row.get("path")
        if raw in seen:
            warnings.append(f"frame path used twice: {raw} (a hold written as a repeat; one row with a longer "
                            "duration is smaller)")
        seen.add(raw)
        try:
            full = _safe_relative_file(root, raw)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        size_bytes = full.stat().st_size
        total_bytes += size_bytes
        if size_bytes > limits.max_single_file_bytes:
            errors.append(f"frame exceeds the single-file limit: {raw}")
            continue
        try:
            with Image.open(full) as image:
                image.load()
                if image.format != "PNG":
                    errors.append(f"frame is not PNG: {raw}")
                if image.size != (width, height):
                    errors.append(f"frame size differs from the canvas: {raw} is {image.size}")
                if image.mode != expected_mode:
                    errors.append(f"frame mode is {image.mode}, the canvas says {expected_mode}: {raw}")
        except Exception as exc:  # Pillow raises several decode exceptions
            errors.append(f"could not decode {raw}: {type(exc).__name__}: {exc}")
            continue
        if verify_hashes and row.get("sha256") and row["sha256"] != sha256(full):
            errors.append(f"hash mismatch for {raw}: the file changed after the manifest was written")
    if total_bytes > limits.max_output_bytes:
        errors.append(f"frame bytes {total_bytes} exceed the limit {limits.max_output_bytes}")
    if data.get("total_duration_us") != total_duration:
        errors.append(f"total_duration_us is {data.get('total_duration_us')!r}; the rows add up to {total_duration}")
    summary = data.get("summary")
    if isinstance(summary, dict):
        if summary.get("frame_count") not in (None, len(rows)):
            warnings.append("summary.frame_count does not match the rows")
        if summary.get("bytes") not in (None, total_bytes):
            warnings.append("summary.bytes does not match the frame files")
    static = data.get("static_alternative")
    if isinstance(static, dict):
        fi = static.get("frame_index")
        if not isinstance(fi, int) or not 0 <= fi < len(rows):
            errors.append("static_alternative.frame_index is outside the frame list")
    return {"valid": not errors, "contract": data.get("contract"), "manifest": str(path), "frame_count": len(rows),
            "width": width, "height": height, "total_duration_us": total_duration, "total_bytes": total_bytes,
            "errors": errors, "warnings": warnings}


def inspect_manifest(path):
    from PIL import Image
    validation = validate_manifest(path)
    if not validation["valid"]:
        return {"validation": validation, "inspection": None}
    data = load_json(path)
    root = Path(path).expanduser().resolve().parent
    hashes, coverage, blank, single, changed, durations = {}, [], [], [], [], []
    previous = None
    for index, row in enumerate(data["frames"]):
        full = _safe_relative_file(root, row["path"])
        hashes.setdefault(row.get("sha256") or sha256(full), []).append(index)
        durations.append(row["duration_us"])
        with Image.open(full) as source:
            rgba = np.asarray(source.convert("RGBA"))
        cov = float((rgba[..., 3] > 0).mean())
        coverage.append(cov)
        if cov == 0:
            blank.append(index)
        if (rgba.reshape(-1, 4) == rgba.reshape(-1, 4)[0]).all():
            single.append(index)
        if previous is not None:
            changed.append(float(np.any(previous[..., :3] != rgba[..., :3], axis=-1).mean()))
        previous = rgba
    return {"validation": validation, "inspection": {
        "duplicate_groups": [v for v in hashes.values() if len(v) > 1], "blank_frames": blank,
        "single_colour_frames": single,
        "alpha_coverage": {"minimum": min(coverage), "maximum": max(coverage), "mean": statistics.fmean(coverage)},
        "duration_us": {"minimum": min(durations), "maximum": max(durations), "median": statistics.median(durations)},
        "adjacent_changed_pixel_ratio": {"minimum": min(changed, default=0.0), "maximum": max(changed, default=0.0),
                                         "mean": statistics.fmean(changed) if changed else 0.0}}}


def normalise_manifest(path, out_dir, force=False):
    from PIL import Image
    import io
    source_path = Path(path).expanduser().resolve()
    data = load_json(source_path)
    if data.get("contract") != FRAMES_CONTRACT:
        raise ValueError(f"expected a {FRAMES_CONTRACT} manifest")
    out = output_folder(out_dir, force)
    rows = []
    for index, row in enumerate(data.get("frames", [])):
        source = _safe_relative_file(source_path.parent, row["path"])
        target = out / f"frame-{index:06d}.png"
        with Image.open(source) as image:
            buffer = io.BytesIO()
            image.convert("RGBA").save(buffer, format="PNG")
        write_bytes(target, buffer.getvalue(), force, [source])
        rows.append({"path": target.name, "duration_us": int(row["duration_us"]), "sha256": sha256(target),
                     "bytes": target.stat().st_size})
    if not rows:
        raise ValueError("the manifest has no frames")
    with Image.open(out / rows[0]["path"]) as first:
        width, height = first.size
    manifest = {"contract": FRAMES_CONTRACT,
                "canvas": {"width": width, "height": height, "pixel_format": "rgba8", "colour_space": "srgb",
                           "alpha": "straight"},
                "frames": rows, "total_duration_us": sum(r["duration_us"] for r in rows),
                "playback": data.get("playback", {"iterations": "infinite"}),
                "summary": {"frame_count": len(rows), "bytes": sum(r["bytes"] for r in rows)},
                "normalised_from": str(source_path)}
    if "static_alternative" in data:
        manifest["static_alternative"] = data["static_alternative"]
    write_text(out / "manifest.json", dumps(manifest), force)
    return manifest, out / "manifest.json"


def hold_manifest(path, frame_index, duration_ms, output, force=False):
    if duration_ms <= 0:
        raise ValueError("--duration-ms must be positive")
    source, target = Path(path).expanduser().resolve(), Path(output).expanduser().resolve()
    data = load_json(source)
    if data.get("contract") != FRAMES_CONTRACT:
        raise ValueError(f"expected a {FRAMES_CONTRACT} manifest")
    rows = data.get("frames")
    if not isinstance(rows, list) or not 0 <= frame_index < len(rows):
        raise ValueError("the frame index is outside the frame list")
    for row in rows:
        full = _safe_relative_file(source.parent, row["path"])
        try:
            row["path"] = full.relative_to(target.parent).as_posix()
        except ValueError as exc:
            raise ValueError("the new manifest must sit in or above the frame folder") from exc
    rows[frame_index]["duration_us"] = int(round(duration_ms * 1000))
    data["total_duration_us"] = sum(int(r["duration_us"]) for r in rows)
    write_text(target, dumps(data), force, [source])
    return data


def quantize_duration_us_to_gif_ms(durations_us):
    """Cumulative rounding to centiseconds: each frame ends on the centisecond nearest its true end, with a
    floor of one centisecond (many browsers then raise delays under 20 ms to 100 ms; see the delivery notes)."""
    values = [int(v) for v in durations_us]
    if not values or any(v <= 0 for v in values):
        raise ValueError("durations must be positive integers")
    encoded, cumulative_us, cumulative_cs, errors, clamped = [], 0, 0, [], 0
    for duration in values:
        cumulative_us += duration
        delta = round(cumulative_us / 10_000) - cumulative_cs
        if delta < 1:
            delta, clamped = 1, clamped + 1
        cumulative_cs += delta
        encoded.append(delta * 10)
        errors.append(delta * 10_000 - duration)
    total = sum(values)
    return encoded, {"requested_total_us": total, "encoded_total_us": sum(encoded) * 1000,
                     "cumulative_error_us": sum(encoded) * 1000 - total,
                     "maximum_absolute_frame_error_us": max(abs(e) for e in errors), "clamped_frames": clamped,
                     "frames_under_20ms": sum(1 for e in encoded if e < 20)}


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image
    s = scan_names(["shot_0001.png", "shot_0002.png", "shot_0004.png", "shot_004.png", "notes.txt"])
    codes = {f["code"] for f in s["findings"]}
    assert {"number-claimed-twice", "frame-gap", "unmatched-files"} <= codes, codes
    assert s["sequences"][0]["missing"] == [3] and s["sequences"][0]["claimed_twice"] == {"4": ["shot_0004.png", "shot_004.png"]}
    twos = scan_names([f"f{n:03d}.png" for n in (1, 3, 5, 9)], step=2)
    assert twos["sequences"][0]["missing"] == [7] and not twos["sequences"][0]["off_step"]
    vals, audit = quantize_duration_us_to_gif_ms([16667, 16667, 16667, 50000])
    assert vals == [20, 10, 20, 50] and audit["cumulative_error_us"] == -1, (vals, audit)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        frames = root / "frames"
        frames.mkdir()
        for i in range(4):
            im = Image.new("RGBA", (16, 12), (0, 0, 0, 0))
            if i != 2:
                im.paste((200, 20 * i, 10, 255), (2 + i, 2, 8 + i, 8))
            im.save(frames / f"f{i + 1}.png")
        (frames / "f4.png").write_bytes((frames / "f2.png").read_bytes())
        manifest = collect_manifest(frames, default_ms=80)
        out = frames / "manifest.json"
        write_text(out, dumps(manifest))
        try:
            write_text(out, dumps(manifest))
            raise AssertionError("an existing manifest must not be replaced without force")
        except FileExistsError:
            pass
        v = validate_manifest(out)
        assert v["valid"] and v["total_duration_us"] == 320000, v
        ins = inspect_manifest(out)["inspection"]
        assert ins["duplicate_groups"] == [[1, 3]] and ins["blank_frames"] == [2], ins
        held = hold_manifest(out, 0, 500, frames / "held.json")
        assert held["total_duration_us"] == 740000
        (frames / "f3.png").write_bytes((frames / "f1.png").read_bytes())
        broken = validate_manifest(out)
        assert not broken["valid"] and any("hash mismatch" in e for e in broken["errors"])
        rgb = root / "rgb"
        rgb.mkdir()
        Image.new("RGB", (8, 8), (9, 9, 9)).save(rgb / "a.png")
        Image.new("RGB", (8, 8), (9, 9, 9)).save(rgb / "b.png")
        m2 = collect_manifest(rgb)
        write_text(rgb / "m.json", dumps(m2))
        assert validate_manifest(rgb / "m.json")["valid"], "RGB frames with an alpha-less canvas are valid"
        norm, norm_path = normalise_manifest(rgb / "m.json", root / "norm")
        assert validate_manifest(norm_path)["valid"] and norm["canvas"]["alpha"] == "straight"
    return {"tool": TOOL, "self_test": "PASS", "checks": ["scan duplicate numbers", "scan gaps on twos", "quantize",
                                                          "collect", "refuse overwrite", "validate", "inspect",
                                                          "hold", "hash mismatch", "normalise"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("scan")
    p.add_argument("--frames")
    p.add_argument("--names", help="JSON file holding a list of names, or {\"names\": [...]}")
    p.add_argument("--pattern", default="*", help="glob of files to scan in --frames")
    p.add_argument("--regex", help="custom regex with groups (prefix)(number)(.ext)")
    p.add_argument("--step", type=int, default=1, help="expected numbering step (2 for captures numbered on twos)")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("collect")
    p.add_argument("--frames", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--default-ms", type=float, default=40)
    p.add_argument("--timings")
    p.add_argument("--static-frame", type=int)
    p.add_argument("--force", action="store_true")
    for name in ("validate", "inspect"):
        p = sub.add_parser(name)
        p.add_argument("--manifest", required=True)
    p = sub.add_parser("normalise")
    p.add_argument("--manifest", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("hold")
    p.add_argument("--manifest", required=True)
    p.add_argument("--frame", type=int, required=True, help="index from 0")
    p.add_argument("--duration-ms", type=float, required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("quantize")
    p.add_argument("durations_us", nargs="+", type=int)
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose a subcommand or --self-test")
    try:
        if args.cmd == "scan":
            if args.names:
                raw = json.loads(Path(args.names).read_text(encoding="utf-8"))
                names = raw.get("names") if isinstance(raw, dict) else raw
            elif args.frames:
                names = [p.name for p in Path(args.frames).glob(args.pattern) if p.is_file()]
            else:
                raise ValueError("give --frames or --names")
            if args.step < 1:
                raise ValueError("--step must be 1 or more")
            report = scan_names(sorted(names, key=natural_key), args.step, args.regex)
            emit_json(report, args.output, args.force)
            return 1 if report["status"] == "FAIL" else 0
        if args.cmd == "collect":
            manifest = collect_manifest(args.frames, args.default_ms, args.timings, static_frame=args.static_frame)
            emit_json(manifest, args.output, args.force)
            return 0
        if args.cmd == "validate":
            report = validate_manifest(args.manifest)
            emit_json(report)
            return 0 if report["valid"] else 1
        if args.cmd == "inspect":
            report = inspect_manifest(args.manifest)
            emit_json(report)
            return 0 if report["validation"]["valid"] else 1
        if args.cmd == "normalise":
            manifest, path = normalise_manifest(args.manifest, args.out_dir, args.force)
            emit_json({"tool": TOOL, "operation": "normalise", "manifest": str(path),
                       "frames": manifest["summary"]["frame_count"], "status": "PASS"})
            return 0
        if args.cmd == "hold":
            data = hold_manifest(args.manifest, args.frame, args.duration_ms, args.output, args.force)
            emit_json({"tool": TOOL, "operation": "hold", "output": str(args.output),
                       "total_duration_us": data["total_duration_us"], "status": "PASS"})
            return 0
        vals, audit = quantize_duration_us_to_gif_ms(args.durations_us)
        emit_json({"tool": TOOL, "operation": "quantize", "durations_ms": vals, "audit": audit})
        return 0
    except (ValueError, OSError, KeyError, re.error) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
