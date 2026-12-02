#!/usr/bin/env python3
"""Measure the small geometry a badge depends on: text fit, optical centre, shape-family balance, pixel phase.

Modes:
  text-fit  measure strings with a real font (advance width and inked bounds), compare with the
            available width, and find the widest of several values that will occupy one slot,
            so a changing number gets a stable measure instead of nudging its neighbours.
  centre    compare a rendered mark's alpha-weighted centroid with its bounding-box centre and the
            canvas centre; the difference is a candidate optical offset, not an order.
  family    for several marks drawn on equal canvases, report filled area, box area, convex-hull
            fill and centroid offset, and the scale that would equalise filled area with a reference.
            These are hypotheses to test by eye at size: round and pointed shapes rarely want exact area parity.
  snap      for positions and stroke widths, report the fractional pixel phase at each device-pixel
            ratio; an odd-width stroke centred on a whole pixel straddles two device pixels and blurs.

Usage:
  micro_layout_lab.py text-fit --font Verdana.ttf --size 11 --width 40 --padding 6 "passing" ["failing" ...]
  micro_layout_lab.py centre mark.png [--canvas-only]
  micro_layout_lab.py family a.png b.png c.png [--reference 0]
  micro_layout_lab.py snap --positions 3.5,10.25 --strokes 1,1.5 [--ratios 1,1.25,1.5,2]
  micro_layout_lab.py --self-test
Add --output r.json [--force] to save. Needs Pillow for text-fit, centre and family.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json  # noqa: E402


def _font(path, size):
    from PIL import ImageFont
    if path:
        return ImageFont.truetype(str(path), size=int(round(size)))
    return ImageFont.load_default(size=size)


def text_fit(strings, font=None, size=11.0, width=None, padding=0.0):
    face = _font(font, size)
    rows = []
    for text in strings:
        advance = float(face.getlength(text))
        left, top, right, bottom = face.getbbox(text)
        rows.append({"text": text, "advance": round(advance, 2), "ink_left": left, "ink_right": right,
                     "ink_top": top, "ink_bottom": bottom, "ink_height": bottom - top})
    widest = max(rows, key=lambda r: r["advance"])
    result = {"font": str(font) if font else "Pillow default", "size": size, "strings": rows,
              "stable_measure": widest["advance"], "widest": widest["text"]}
    if width is not None:
        available = width - 2 * padding
        result.update({"available": available, "fits": widest["advance"] <= available,
                       "overflow": round(max(0.0, widest["advance"] - available), 2),
                       "required_width": round(widest["advance"] + 2 * padding, 2)})
    return result


def _alpha(path):
    import numpy as np
    from PIL import Image
    with Image.open(path) as image:
        return np.asarray(image.convert("RGBA"), dtype=np.float64)[..., 3] / 255.0


def centre(path):
    import numpy as np
    alpha = _alpha(path)
    total = alpha.sum()
    if total == 0:
        raise ValueError(f"{path} has no visible pixels")
    ys, xs = np.indices(alpha.shape)
    cx, cy = float((xs * alpha).sum() / total) + 0.5, float((ys * alpha).sum() / total) + 0.5
    rows, cols = np.nonzero(alpha > 0.02)
    box = [int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1]
    box_c = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    canvas_c = (alpha.shape[1] / 2, alpha.shape[0] / 2)
    return {"file": str(path), "canvas": [alpha.shape[1], alpha.shape[0]], "ink_box": box,
            "mass_centroid": [round(cx, 3), round(cy, 3)], "box_centre": list(box_c),
            "centroid_minus_box_centre": [round(cx - box_c[0], 3), round(cy - box_c[1], 3)],
            "offset_to_canvas_centre": [round(canvas_c[0] - cx, 3), round(canvas_c[1] - cy, 3)],
            "filled_area": round(float(total), 2)}


def family(paths, reference=0):
    import numpy as np
    rows = []
    for path in paths:
        alpha = _alpha(path)
        info = centre(path)
        x0, y0, x1, y1 = info["ink_box"]
        points = np.argwhere(alpha > 0.5)
        hull_area = None
        if len(points) >= 3:
            try:
                from scipy.spatial import ConvexHull
                hull_area = float(ConvexHull(points + 0.5).volume)
            except Exception:
                hull_area = None
        rows.append({"file": str(path), "filled_area": info["filled_area"], "box_area": (x1 - x0) * (y1 - y0),
                     "box_fill": round(info["filled_area"] / max(1, (x1 - x0) * (y1 - y0)), 3),
                     "hull_fill": round(info["filled_area"] / hull_area, 3) if hull_area else None,
                     "centroid_offset": info["centroid_minus_box_centre"]})
    base = rows[reference]["filled_area"]
    for row in rows:
        row["scale_for_equal_area"] = round((base / row["filled_area"]) ** 0.5, 3)
    return {"reference": rows[reference]["file"], "members": rows,
            "note": "equal filled area is a starting hypothesis; judge apparent size at delivery size and polarity"}


def snap(positions, strokes, ratios):
    out = []
    for ratio in ratios:
        pos = [{"css": p, "device": round(p * ratio, 4), "phase": round((p * ratio) % 1, 4)} for p in positions]
        strokes_out = []
        for s in strokes:
            device = s * ratio
            centred_on_whole = abs(device - round(device)) < 1e-9 and round(device) % 2 == 1
            strokes_out.append({"css": s, "device": round(device, 4), "fractional_width": abs(device - round(device)) > 1e-9,
                                "odd_device_width": centred_on_whole,
                                "advice": "centre on a half device pixel" if centred_on_whole else
                                          "width is fractional at this ratio: edges will be soft" if abs(device - round(device)) > 1e-9 else
                                          "centre on a whole device pixel"})
        out.append({"ratio": ratio, "positions": pos, "strokes": strokes_out,
                    "blurred_positions": [p["css"] for p in pos if p["phase"] not in (0.0, 0.5)]})
    return {"ratios": out}


def _self_test():
    import numpy as np
    results = {"snap": snap([3.5, 10.25], [1, 1.5], [1, 2])}
    r1 = results["snap"]["ratios"][0]
    assert r1["strokes"][0]["odd_device_width"] and r1["strokes"][1]["fractional_width"]
    assert results["snap"]["ratios"][1]["blurred_positions"] == [], results["snap"]["ratios"][1]
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return {"status": "PASS", "pillow": "NOT RUN (Pillow absent)"}
    fit = text_fit(["9%", "100%", "42%"], size=11, width=30, padding=6)
    assert fit["widest"] == "100%" and fit["fits"] is False and fit["required_width"] > 30
    with tempfile.TemporaryDirectory() as tmp:
        tri = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
        ImageDraw.Draw(tri).polygon([(2, 18), (18, 18), (10, 2)], fill=(0, 0, 0, 255))
        tri.save(Path(tmp) / "tri.png")
        sq = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
        ImageDraw.Draw(sq).rectangle([2, 2, 17, 17], fill=(0, 0, 0, 255))  # same box as the triangle
        sq.save(Path(tmp) / "sq.png")
        info = centre(Path(tmp) / "tri.png")
        assert info["centroid_minus_box_centre"][1] > 1.5, info
        fam = family([Path(tmp) / "sq.png", Path(tmp) / "tri.png"])
        assert fam["members"][1]["scale_for_equal_area"] > 1.0
        assert np.isclose(fam["members"][0]["box_fill"], 1.0)
    return {"status": "PASS", "text_fit_widest": fit["widest"], "triangle_centroid_offset": info["centroid_minus_box_centre"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    sub = parser.add_subparsers(dest="mode")
    t = sub.add_parser("text-fit")
    t.add_argument("strings", nargs="+")
    t.add_argument("--font")
    t.add_argument("--size", type=float, default=11)
    t.add_argument("--width", type=float)
    t.add_argument("--padding", type=float, default=0)
    c = sub.add_parser("centre")
    c.add_argument("image")
    f = sub.add_parser("family")
    f.add_argument("images", nargs="+")
    f.add_argument("--reference", type=int, default=0)
    s = sub.add_parser("snap")
    s.add_argument("--positions", default="")
    s.add_argument("--strokes", default="")
    s.add_argument("--ratios", default="1,1.25,1.5,2")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if args.mode == "text-fit":
        result = text_fit(args.strings, args.font, args.size, args.width, args.padding)
    elif args.mode == "centre":
        result = centre(args.image)
    elif args.mode == "family":
        result = family(args.images, args.reference)
    elif args.mode == "snap":
        parse = lambda text: [float(v) for v in text.split(",") if v.strip()]  # noqa: E731
        result = snap(parse(args.positions), parse(args.strokes), parse(args.ratios))
    else:
        parser.error("choose text-fit, centre, family, snap or --self-test")
    emit_json({"tool": "micro_layout_lab", "mode": args.mode, **result}, args.output, args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
