#!/usr/bin/env python3
"""Render a review sheet that exposes a compact animation's time: the key frames of each variant at
native size and enlarged, on every review background, under identical conditions.

For each variant (an animated GIF/APNG/WebP or a still PNG) it picks frames for a reason and labels
each with its index, start time and the reason:
  first     what a viewer sees before anything moves
  peak-N    the N largest changes between consecutive frames (the focal events)
  hold      the start of the longest hold
  seam      the last frame, next to the first, when the animation repeats
  final     the settled state the badge leaves on screen
  at-T      any extra times you ask for (--times)
Cells show the frame at 1x (no resampling) and at --zoom with nearest-neighbour scaling, so the
enlarged view shows real pixels rather than interpolation. Variants share cell size, backgrounds
and zoom; size differences between variants are reported, not hidden.

Usage:
  badge_review_sheet.py --variant smil=a.gif --variant raster=b.png [--background "#ffffff,#0d1117"]
                        [--zoom 4] [--peaks 2] [--times 300,900] --output sheet.png [--report r.json] [--force]
  badge_review_sheet.py --self-test
SVG must be rendered to frames first (for example a browser capture at fixed times). Needs Pillow and numpy.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, load_frames, parse_colour, save_image  # noqa: E402


def select_frames(frames, plays, peaks=2, times=()):
    import numpy as np
    durations = [d for _, d in frames]
    starts = [sum(durations[:i]) for i in range(len(frames))]
    arrays = [np.asarray(f.convert("RGBA"), dtype=np.int16) for f, _ in frames]
    picks = {0: "first"}
    if len(frames) > 1:
        changes = [float(np.abs(arrays[i + 1] - arrays[i]).mean()) for i in range(len(frames) - 1)]
        for rank, step in enumerate(sorted(range(len(changes)), key=lambda s: -changes[s])[:peaks], start=1):
            if changes[step] > 0:
                picks.setdefault(step + 1, f"peak-{rank}")
        hold = max(range(len(frames)), key=lambda i: durations[i])
        picks.setdefault(hold, "hold")
        last = len(frames) - 1
        picks[last] = "seam+final" if plays != 1 else "final"
    for t in times:
        index = max(i for i, s in enumerate(starts) if s <= t) if t >= 0 else 0
        picks.setdefault(index, f"at-{int(t)}")
    return [{"frame": i, "start_ms": starts[i], "reason": picks[i]} for i in sorted(picks)]


def build_sheet(variants, backgrounds, zoom=4, peaks=2, times=()):
    from PIL import Image, ImageDraw
    decoded, report = [], {"variants": [], "backgrounds": ["#%02x%02x%02x" % b for b in backgrounds], "zoom": zoom}
    for name, path in variants:
        frames, info = load_frames(media=path)
        plays = info.get("plays", 1)
        picks = select_frames(frames, plays, peaks, times)
        decoded.append((name, frames, picks))
        report["variants"].append({"name": name, "source": str(path), "size": list(frames[0][0].size),
                                   "frames": len(frames), "plays": plays, "selected": picks})
    sizes = {tuple(v["size"]) for v in report["variants"]}
    if len(sizes) > 1:
        report["size_mismatch"] = sorted(sizes)
    max_w = max(s[0] for s in sizes)
    max_h = max(s[1] for s in sizes)
    label_h, gap = 12, 6
    cell_w = max(max_w + gap + max_w * zoom, 90) + gap
    cell_h = max_h * zoom + label_h + gap
    columns = max(len(p) for _, _, p in decoded)
    name_w = 70
    rows = len(decoded) * len(backgrounds)
    sheet = Image.new("RGB", (name_w + columns * cell_w + gap, rows * cell_h + gap), (246, 248, 250))
    draw = ImageDraw.Draw(sheet)
    row = 0
    for background in backgrounds:
        for name, frames, picks in decoded:
            y = gap + row * cell_h
            draw.text((4, y + 2), f"{name}"[:11], fill=(36, 41, 47))
            draw.text((4, y + 14), "#%02x%02x%02x" % background, fill=(87, 96, 106))
            for col, pick in enumerate(picks):
                x = name_w + col * cell_w
                image = frames[pick["frame"]][0]
                tile = Image.new("RGBA", image.size, background + (255,))
                tile = Image.alpha_composite(tile, image).convert("RGB")
                panel = Image.new("RGB", (cell_w - gap, max_h * zoom), background)
                panel.paste(tile, (0, 0))
                panel.paste(tile.resize((image.width * zoom, image.height * zoom), Image.NEAREST), (max_w + gap, 0))
                sheet.paste(panel, (x, y))
                draw.text((x, y + max_h * zoom + 1), f"#{pick['frame']} {int(pick['start_ms'])}ms {pick['reason']}",
                          fill=(36, 41, 47))
            row += 1
    return sheet, report


def _self_test():
    try:
        from PIL import Image
    except ImportError:
        return {"status": "NOT RUN", "reason": "Pillow absent"}
    with tempfile.TemporaryDirectory() as tmp:
        frames = []
        for i in range(5):
            image = Image.new("RGBA", (30, 10), (0, 0, 0, 0))
            for x in range(i * 5, i * 5 + 6):
                for y in range(2, 8):
                    image.putpixel((x, y), (9, 105, 218, 255))
            frames.append(image)
        a = Path(tmp) / "a.gif"
        frames[0].save(a, save_all=True, append_images=frames[1:], duration=[80, 80, 80, 80, 900], loop=2, disposal=2)
        b = Path(tmp) / "b.png"
        frames[-1].save(b)
        sheet, report = build_sheet([("anim", a), ("still", b)], [(255, 255, 255), (13, 17, 23)], zoom=3, times=(250,))
        reasons = [p["reason"] for p in report["variants"][0]["selected"]]
        assert reasons == ["first", "peak-1", "peak-2", "at-250", "seam+final"], reasons
        assert report["variants"][1]["selected"] == [{"frame": 0, "start_ms": 0, "reason": "first"}]
        out = Path(tmp) / "sheet.png"
        save_image(sheet, out)
        try:
            save_image(sheet, out)
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
        with Image.open(out) as check:
            assert check.size == sheet.size
    return {"status": "PASS", "sheet_size": list(sheet.size), "anim_reasons": reasons}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--variant", action="append", default=[], help="NAME=PATH, repeatable")
    parser.add_argument("--background", default="#ffffff,#0d1117")
    parser.add_argument("--zoom", type=int, default=4)
    parser.add_argument("--peaks", type=int, default=2)
    parser.add_argument("--times", default="", help="extra frame times in ms")
    parser.add_argument("--output")
    parser.add_argument("--report")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = _self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    if not args.variant or not args.output:
        parser.error("give --variant NAME=PATH (one or more) and --output")
    variants = []
    for item in args.variant:
        name, _, path = item.partition("=")
        if not path:
            parser.error(f"--variant needs NAME=PATH, got {item!r}")
        variants.append((name, Path(path)))
    times = [float(t) for t in args.times.split(",") if t.strip()]
    sheet, report = build_sheet(variants, [parse_colour(c) for c in args.background.split(",")], args.zoom, args.peaks, times)
    report["output"] = save_image(sheet, args.output, force=args.force, sources=[p for _, p in variants])
    emit_json({"tool": "badge_review_sheet", "status": "PASS", **report}, args.report, args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
