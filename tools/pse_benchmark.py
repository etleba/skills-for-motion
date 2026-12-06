#!/usr/bin/env python3
"""Check flash_luminance_audit.py against Trace Center's photosensitive-epilepsy test media.

The benchmark (https://github.com/traceRERC/pse-test-media, BSD-3-Clause) defines each test video as
spatial masks (PNG) recoloured frame by frame from colour tables (CSV), with an expected pass or fail
per video. This tool rebuilds the frames in memory from that data, following the repository's own
generate_frames.py (pixels with alpha other than 0 take the frame's colour, layers are composited in
order over the background) and its default 10 lead-in frames, then screens them with the same
screen_frames() the command line uses, at full resolution. None of the benchmark's own code is run.

    git clone https://github.com/traceRERC/pse-test-media.git
    git -C pse-test-media checkout ef78542aad496827f25064f57aaf13d6a741ba75
    python tools/pse_benchmark.py pse-test-media [--set wcagc_30fps_area01 ...] [--json results.json]

Exit status: 0 when every video agrees with its label (apart from the known disagreements below),
1 when a video disagrees unexpectedly or a known disagreement stops disagreeing, 2 on bad input.
Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/skills-for-motion/skills/making-motion-accessible/scripts"
sys.path.insert(0, str(SCRIPTS))

PINNED_COMMIT = "ef78542aad496827f25064f57aaf13d6a741ba75"
# The WCAG sets (classic 341 x 256 area) and the alternating-transition count set.
DEFAULT_SETS = ["wcagc_30fps_area01", "wcagc_30fps_area02", "wcagc_30fps_area03", "30fps_alternating_01"]
# Videos whose label this tool does not reproduce, with the reason. Each rests on a 'fail' mask in
# area_patterns/25pct_341x256 whose largest 341 x 256 window holds fewer pixels than the 21,824 limit
# (f011: 21,282; f012: 21,402, counted over every placement). If upstream changes the masks or the
# labels, the entry stops disagreeing and the run fails, so the list is kept honest.
KNOWN_DISAGREEMENTS = {
    "f011f014": "mask f011_on_341x256 covers 21,282 px in its best 341 x 256 window, below 21,824",
    "f012fr014": "mask f012_on_341x256 covers 21,402 px in its best 341 x 256 window, below 21,824",
    "f011f005": "mask f011_on_341x256 covers 21,282 px in its best 341 x 256 window, below 21,824",
    "f012fr013": "mask f012_on_341x256 covers 21,402 px in its best 341 x 256 window, below 21,824",
}
LEAD_IN_FRAMES = 10  # pse-test-media video_config.json "padding": copies of the first frame


def _colour_rows(path):
    with open(path, newline="") as handle:
        return [(int(r["r"]), int(r["g"]), int(r["b"]), int(r["a"])) for r in csv.DictReader(handle)]


def build_timeline(spec_path):
    """A Timeline of RGBA frames for one benchmark video, built lazily from its JSON description."""
    import numpy as np
    from PIL import Image
    from _access_io import Timeline
    spec = json.loads(Path(spec_path).read_text())
    base = Path(spec_path).parent
    background = tuple(int(v) for v in spec["bgcolor"].strip("()").split(","))
    layers = []
    for pattern in spec["pattern"]:
        with Image.open(base / pattern["spatial"]) as image:
            mask = np.asarray(image.convert("RGBA"))[..., 3] != 0
        layers.append((mask, _colour_rows(base / pattern["temporal_color"])))
    count = max(len(rows) for _, rows in layers)
    height, width = layers[0][0].shape
    fps = float(spec.get("framerate", 30))
    step = 1000.0 / fps
    order = [0] * int(spec.get("padding", LEAD_IN_FRAMES)) + list(range(count))

    def frame(index):
        out = np.empty((height, width, 3), np.float64)
        out[...] = background[:3]
        out_alpha = background[3] / 255.0
        for mask, rows in layers:
            if index >= len(rows):
                continue
            r, g, b, a = rows[index]
            alpha = a / 255.0
            # Pillow's alpha_composite of an opaque-or-transparent layer: colour where the mask is set
            out[mask] = np.array((r, g, b), np.float64) * alpha + out[mask] * (1.0 - alpha)
        rgba = np.empty((height, width, 4), np.uint8)
        rgba[..., :3] = np.rint(out).astype(np.uint8)
        rgba[..., 3] = int(round(255 * out_alpha))
        return rgba

    def frames():
        cache = {}
        for n, index in enumerate(order):
            key = tuple(rows[index] if index < len(rows) else None for _, rows in layers)
            if key not in cache:
                cache[key] = frame(index)
            yield n * step, step, cache[key]

    info = {"source": str(spec_path), "format": "pse-test-media", "source_size": [width, height],
            "analysis_size": [width, height], "plays": 1}
    return Timeline(info, frames()), spec


def run(media_root, sets):
    from flash_luminance_audit import screen_frames
    from _access_io import parse_colour
    backgrounds = [parse_colour("#ffffff"), parse_colour("#000000")]
    rows, unexpected, stale = [], [], []
    for name in sets:
        folder = Path(media_root) / "video_creation" / name
        listing = folder / f"{name}.csv"
        if not listing.is_file():
            raise FileNotFoundError(f"no listing at {listing}")
        with open(listing, newline="") as handle:
            entries = list(csv.DictReader(handle))
        for entry in entries:
            video = entry["filename"].strip()
            expected_fail = entry["pass"].strip().upper() == "FALSE"
            timeline, _ = build_timeline(folder / f"{video}.json")
            report = screen_frames(timeline, backgrounds, plays=1)
            got_fail = report["status"] == "FAIL"
            general = report["backgrounds"]["#000000"]["general"]
            red = report["backgrounds"]["#000000"]["red"]
            agrees = got_fail == expected_fail
            row = {"set": name, "video": video, "expected": "FAIL" if expected_fail else "PASS",
                   "status": report["status"], "agrees": agrees,
                   "general_area_of_limit": general["flashing_area_fraction_of_limit"],
                   "red_area_of_limit": red["flashing_area_fraction_of_limit"],
                   "max_flashes_per_second": max(general["max_flashes_per_second"], red["max_flashes_per_second"])}
            if video in KNOWN_DISAGREEMENTS:
                row["known_disagreement"] = KNOWN_DISAGREEMENTS[video]
                if agrees:
                    stale.append(f"{name}/{video}")
            elif not agrees:
                unexpected.append(f"{name}/{video}")
            rows.append(row)
            mark = "ok " if agrees else ("known" if video in KNOWN_DISAGREEMENTS else "BAD")
            print(f"{mark:5} {name}/{video}: expected {row['expected']}, got {report['status']} "
                  f"(area {max(row['general_area_of_limit'], row['red_area_of_limit']):.3f} of limit, "
                  f"{row['max_flashes_per_second']} flashes/s)", flush=True)
    return {"benchmark": "traceRERC/pse-test-media", "pinned_commit": PINNED_COMMIT, "sets": sets,
            "videos": len(rows), "agree": sum(r["agrees"] for r in rows),
            "unexpected_disagreements": unexpected, "known_disagreements_now_agreeing": stale,
            "status": "FAIL" if unexpected or stale else "PASS", "results": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("media_root", help="a checkout of traceRERC/pse-test-media")
    parser.add_argument("--set", action="append", dest="sets", help=f"a video set (repeatable; default {', '.join(DEFAULT_SETS)})")
    parser.add_argument("--json", help="write the full results here")
    args = parser.parse_args()
    try:
        summary = run(args.media_root, args.sets or DEFAULT_SETS)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        sys.stderr.write(f"pse_benchmark: {exc}\n")
        return 2
    print(f"{summary['agree']}/{summary['videos']} agree; unexpected: {summary['unexpected_disagreements'] or 'none'}; "
          f"known disagreements now agreeing: {summary['known_disagreements_now_agreeing'] or 'none'}")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(summary, indent=2) + "\n")
    return 1 if summary["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
