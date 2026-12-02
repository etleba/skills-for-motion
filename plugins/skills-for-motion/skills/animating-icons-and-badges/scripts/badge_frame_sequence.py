#!/usr/bin/env python3
"""Inspect a numbered frame folder and write the exposure schedule an encoder will use.

inspect: groups files by a name pattern (prefix, frame number, suffix), keeps each file's own name,
and reports missing numbers against a declared start/step, two files claiming one number (f7.png
and f007.png), frames that fail to decode, size or alpha-mode drift, adjacent frames with identical
pixels (an intended hold, or a wasted frame), and fully transparent or single-colour frames.

manifest: writes {"frames": [{"path", "duration_ms"}], "plays", "total_ms"} for
badge_raster_encode.py and the audit tools. Exposures come from one default or a list; then
--hold INDEX=MS sets a frame's exposure, --extend INDEX=MS adds to it (these differ: a hold
replaces, an extension adds), and --merge-identical folds identical neighbours into one exposure.

Usage:
  badge_frame_sequence.py inspect DIR [--regex "^(?P<prefix>.*?)(?P<num>\\d+)(?P<suffix>\\.png)$"]
                                      [--start 0] [--step 1]
  badge_frame_sequence.py manifest DIR --duration-ms 80 | --durations 80,80,600 [--hold 5=900]
                                      [--extend 0=200] [--merge-identical] [--plays 1] --output frames.json [--force]
  badge_frame_sequence.py --self-test
Add --report r.json to save the inspect report. Pillow is needed to decode frames.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finding, finite, overall, write_text  # noqa: E402

DEFAULT_REGEX = r"^(?P<prefix>.*?)(?P<num>\d+)(?P<suffix>\.(?:png|PNG))$"
MAX_LISTED = 100


def discover(directory, regex=DEFAULT_REGEX):
    pattern = re.compile(regex)
    if "num" not in pattern.groupindex:
        raise ValueError("the regex needs a named group (?P<num>...)")
    groups = {}
    for path in sorted(Path(directory).iterdir()):
        match = pattern.match(path.name) if path.is_file() else None
        if match:
            key = (match.groupdict().get("prefix", ""), match.groupdict().get("suffix", ""))
            groups.setdefault(key, []).append((int(match.group("num")), path))
    if not groups:
        raise ValueError(f"no files in {directory} match {regex}")
    if len(groups) > 1:
        sizes = {f"{k[0]}*{k[1]}": len(v) for k, v in groups.items()}
        raise ValueError(f"several sequences share the folder: {sizes}; narrow the regex")
    return sorted(next(iter(groups.values())), key=lambda item: (item[0], item[1].name))


def inspect(directory, regex=DEFAULT_REGEX, start=None, step=1):
    frames = discover(directory, regex)
    numbers = [n for n, _ in frames]
    findings = []
    seen = {}
    for number, path in frames:
        seen.setdefault(number, []).append(path.name)
    clashes = {n: names for n, names in seen.items() if len(names) > 1}
    if clashes:
        findings.append(finding("FAIL", "number-clash", "several files claim the same frame number", clashes=clashes))
    first = numbers[0] if start is None else start
    expected_count = (numbers[-1] - first) // step + 1
    if expected_count > 1_000_000:
        raise ValueError("declared range is implausibly large; check --start and --step")
    present = set(numbers)
    missing = [first + k * step for k in range(expected_count) if first + k * step not in present]
    off_step = sorted(n for n in present if (n - first) % step)
    if missing:
        findings.append(finding("FAIL", "sequence-gap", "frame numbers are missing", missing=missing[:MAX_LISTED], count=len(missing)))
    if off_step:
        findings.append(finding("WARN", "off-step", "frame numbers fall between declared steps", numbers=off_step[:MAX_LISTED]))
    rows, sizes, modes, previous = [], set(), set(), None
    try:
        from PIL import Image
    except ImportError:
        Image = None
    for number, path in frames:
        row = {"frame": number, "file": path.name, "bytes": path.stat().st_size}
        if Image is not None:
            try:
                with Image.open(path) as image:
                    image.load()
                    row.update({"size": list(image.size), "mode": image.mode})
                    rgba = image.convert("RGBA")
                    sizes.add(image.size)
                    modes.add(image.mode)
                    pixels = rgba.tobytes()
                    row["pixel_sha256"] = hashlib.sha256(pixels).hexdigest()[:16]
                    alpha = rgba.getchannel("A").getextrema()
                    colours = rgba.getcolors(2)
                    if alpha == (0, 0):
                        row["note"] = "fully transparent"
                    elif colours is not None and len(colours) == 1:
                        row["note"] = "single colour"
                    if previous is not None and previous == row["pixel_sha256"]:
                        row["same_as_previous"] = True
                    previous = row["pixel_sha256"]
            except Exception as exc:
                findings.append(finding("FAIL", "decode-failure", "frame does not decode", file=path.name, error=str(exc)))
        rows.append(row)
    if len(sizes) > 1:
        findings.append(finding("FAIL", "size-drift", "frames differ in size", sizes=sorted(sizes)))
    if len(modes) > 1:
        findings.append(finding("WARN", "mode-drift", "frames use different pixel modes; alpha handling may change mid-sequence",
                                modes=sorted(modes)))
    repeats = [r["file"] for r in rows if r.get("same_as_previous")]
    if repeats:
        findings.append(finding("WARN", "identical-neighbours", "frames identical to their predecessor: merge them into one longer exposure "
                                "unless the duplicate is deliberate", files=repeats[:MAX_LISTED]))
    return {"tool": "badge_frame_sequence", "mode": "inspect", "directory": str(directory), "frame_count": len(frames),
            "numbers": [numbers[0], numbers[-1]], "decoded": Image is not None, "frames": rows,
            "findings": findings, "status": overall(findings)}


def _assignments(items, name):
    out = {}
    for item in items:
        index, _, value = item.partition("=")
        out[int(index)] = finite(float(value), name, minimum=0)
    return out


def manifest(directory, regex=DEFAULT_REGEX, duration_ms=None, durations=None, holds=(), extends=(),
             merge_identical=False, plays=1):
    frames = discover(directory, regex)
    if durations:
        values = [finite(float(v), "durations", minimum=1) for v in durations]
        if len(values) != len(frames):
            raise ValueError(f"{len(values)} durations for {len(frames)} frames")
    elif duration_ms is not None:
        values = [finite(duration_ms, "duration-ms", minimum=1)] * len(frames)
    else:
        raise ValueError("give --duration-ms or --durations")
    for index, ms in _assignments(holds, "hold").items():
        values[index] = ms
    for index, ms in _assignments(extends, "extend").items():
        values[index] += ms
    rows = [{"path": path.name, "duration_ms": ms} for (_, path), ms in zip(frames, values)]
    merged = []
    if merge_identical:
        from PIL import Image
        digests = []
        for _, path in frames:
            with Image.open(path) as image:
                digests.append(hashlib.sha256(image.convert("RGBA").tobytes()).hexdigest())
        kept, kept_digests = [], []
        for row, digest in zip(rows, digests):
            if kept and kept_digests[-1] == digest:
                kept[-1]["duration_ms"] += row["duration_ms"]
                merged.append(row["path"])
            else:
                kept.append(dict(row))
                kept_digests.append(digest)
        rows = kept
    if plays < 0:
        raise ValueError("plays must be >= 0 (0 = forever)")
    return {"frames": rows, "plays": plays, "total_ms": sum(r["duration_ms"] for r in rows), "merged": merged}


def _self_test():
    try:
        from PIL import Image
    except ImportError:
        return {"status": "NOT RUN", "reason": "Pillow absent"}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        colours = [(10, 10, 10), (10, 10, 10), (200, 30, 30), (30, 200, 30)]
        for number, colour in zip((1, 2, 3, 5), colours):
            Image.new("RGBA", (8, 4), colour + (255,)).save(folder / f"f{number:03d}.png")
        report = inspect(folder)
        codes = {f["code"] for f in report["findings"]}
        assert codes == {"sequence-gap", "identical-neighbours"}, report["findings"]
        assert report["findings"][0]["details"]["missing"] == [4]
        Image.new("RGBA", (8, 4), (0, 0, 0, 255)).save(folder / "f5.png")
        assert "number-clash" in {f["code"] for f in inspect(folder)["findings"]}
        (folder / "f5.png").unlink()
        built = manifest(folder, durations=["80", "80", "80", "80"], holds=["3=900"], extends=["0=40"], merge_identical=True)
        assert [r["duration_ms"] for r in built["frames"]] == [200, 80, 900] and built["merged"] == ["f002.png"], built
        target = folder / "frames.json"
        write_text(target, json.dumps(built))
        try:
            write_text(target, json.dumps(built))
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
    return {"status": "PASS", "gap_detected": [4], "schedule": [200, 80, 900]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")
    i = sub.add_parser("inspect")
    i.add_argument("directory")
    i.add_argument("--regex", default=DEFAULT_REGEX)
    i.add_argument("--start", type=int)
    i.add_argument("--step", type=int, default=1)
    i.add_argument("--report")
    i.add_argument("--force", action="store_true")
    m = sub.add_parser("manifest")
    m.add_argument("directory")
    m.add_argument("--regex", default=DEFAULT_REGEX)
    m.add_argument("--duration-ms", type=float)
    m.add_argument("--durations")
    m.add_argument("--hold", action="append", default=[])
    m.add_argument("--extend", action="append", default=[])
    m.add_argument("--merge-identical", action="store_true")
    m.add_argument("--plays", type=int, default=1)
    m.add_argument("--output", required=True)
    m.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if args.command == "inspect":
        report = inspect(args.directory, args.regex, args.start, args.step)
        emit_json(report, args.report, args.force)
        return 1 if report["status"] == "FAIL" else 0
    if args.command == "manifest":
        built = manifest(args.directory, args.regex, args.duration_ms, args.durations.split(",") if args.durations else None,
                         args.hold, args.extend, args.merge_identical, args.plays)
        target = Path(args.output)
        if target.resolve().parent != Path(args.directory).resolve():
            built["frames"] = [{**row, "path": str((Path(args.directory) / row["path"]).resolve())} for row in built["frames"]]
        write_text(target, json.dumps(built, indent=2) + "\n", args.force)
        emit_json({"tool": "badge_frame_sequence", "mode": "manifest", "status": "PASS", "output": str(target),
                   "frames": len(built["frames"]), "total_ms": built["total_ms"], "merged": built["merged"]})
        return 0
    parser.error("choose inspect, manifest or --self-test")


if __name__ == "__main__":
    raise SystemExit(main())
