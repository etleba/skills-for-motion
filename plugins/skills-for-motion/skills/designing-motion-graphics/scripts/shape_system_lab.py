#!/usr/bin/env python3
"""Analyse and synthesise 2D shape systems: outline statistics, convex hull, resampling, repeaters and rhythm.

  --mode stats      area, perimeter, centroid, circularity, bounding box, convex hull area and solidity of a
                    polygon {"points": [[x, y], ...]}
  --mode hull       the convex hull of a point set or polygon, its area, and the area the hull adds to the shape
                    (the concavities a bridge or thickening would fill)
  --mode resample   arc-length resampling of a polyline {"points": [...], "count": n, "closed": false}
  --mode repeater   copies of a base polygon with an offset, rotation and scale step per copy
                    {"points": [...], "count": n, "dx": 0, "dy": 0, "rotation_deg": 0, "scale_step": 0}
  --mode rhythm     a repeated unit reduced to an ordered sequence of relative sizes and intervals, variants by
                    omission, reversal or scaling, and the onset times that make motion follow the spatial rhythm
                    {"boxes": [[x, y, w, h], ...], "axis": "x"} or {"modules": [{"size": 10, "gap_after": 4}, ...]}

Input is a JSON file (--input) or standard input. The result is printed as JSON; --output also writes it (--force
replaces an existing file). Exit 0 on success, 2 on invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402


def poly_stats(points):
    p = np.array([[float(v) for v in pt[:2]] for pt in points], dtype=float)
    if len(p) < 3:
        raise ValueError("polygon needs >=3 points")
    A = core.signed_area(p)
    if abs(A) < 1e-12:
        raise ValueError("degenerate polygon")
    per = core.polyline_length(p, True)
    c = core.polygon_centroid(p)
    hull = core.convex_hull(p)
    hull_area = abs(core.signed_area(hull)) if len(hull) >= 3 else abs(A)
    return {"signed_area": A, "area": abs(A), "perimeter": per, "centroid": [float(c[0]), float(c[1])],
            "circularity": 4 * math.pi * abs(A) / (per * per) if per else 0.0, "bbox": [round(v, 6) for v in core.bbox(p)],
            "hull_area": hull_area, "solidity": abs(A) / hull_area if hull_area else 1.0,
            "winding_on_screen": "clockwise" if A > 0 else "counterclockwise"}


def hull_report(points):
    p = np.array([[float(v) for v in pt[:2]] for pt in points], dtype=float)
    if len(p) < 3:
        raise ValueError("hull needs >=3 points")
    h = core.convex_hull(p)
    out = {"hull": h.round(6).tolist(), "hull_area": abs(core.signed_area(h)), "hull_vertices": int(len(h))}
    if abs(core.signed_area(p)) > 1e-12:
        a = abs(core.signed_area(p))
        out.update({"shape_area": a, "added_by_hull": out["hull_area"] - a, "added_fraction": (out["hull_area"] - a) / out["hull_area"] if out["hull_area"] else 0.0,
                    "note": "the area a hull-based bridge would fill; large values mean deep concavities or separate parts"})
    return out


def resample(points, n, closed=False):
    p = np.array([[float(v) for v in pt[:2]] for pt in points], dtype=float)
    if len(p) < 2:
        raise ValueError("need at least two points")
    if n < 2:
        raise ValueError("count must be at least 2")
    return core.resample_polyline(p, int(n), closed).tolist()


def repeater(base, count, dx, dy, rotation_deg=0, scale_step=0):
    out = []
    for i in range(int(count)):
        th = math.radians(rotation_deg * i)
        s = 1 + scale_step * i
        c, sn = math.cos(th), math.sin(th)
        out.append({"index": i, "points": [[s * (x * c - y * sn) + dx * i, s * (x * sn + y * c) + dy * i] for x, y in base]})
    return out


def rhythm(spec, seconds_per_unit=0.1):
    if "boxes" in spec:
        axis = spec.get("axis", "x")
        boxes = sorted([[float(v) for v in b] for b in spec["boxes"]], key=lambda b: b[0] if axis == "x" else b[1])
        sizes = [b[2] if axis == "x" else b[3] for b in boxes]
        gaps = []
        for a, b in zip(boxes, boxes[1:]):
            gaps.append((b[0] - (a[0] + a[2])) if axis == "x" else (b[1] - (a[1] + a[3])))
        gaps.append(0.0)
    else:
        mods = spec.get("modules")
        if not mods:
            raise ValueError("give boxes or modules")
        sizes = [float(m["size"]) for m in mods]
        gaps = [float(m.get("gap_after", 0.0)) for m in mods]
    if len(sizes) < 3:
        raise ValueError("rhythm needs at least three modules")
    med = float(np.median(sizes)) or 1.0
    rel_sizes = [s / med for s in sizes]
    rel_gaps = [g / med for g in gaps[:-1]]
    seq = [{"size": round(s, 4), "gap_after": round(g, 4) if i < len(rel_gaps) else None} for i, (s, g) in enumerate(zip(rel_sizes, rel_gaps + [None]))]

    def onsets(rs, rg):
        t, out = 0.0, []
        for i, s in enumerate(rs):
            out.append(round(t, 4))
            t += (s + (rg[i] if i < len(rg) else 0.0)) * seconds_per_unit
        return out
    variants = {"original": {"sizes": rel_sizes, "gaps": rel_gaps, "onsets_s": onsets(rel_sizes, rel_gaps)}}
    omit = [i for i in range(1, len(sizes), 3)]
    keep = [i for i in range(len(sizes)) if i not in omit]
    sizes_o = [rel_sizes[i] for i in keep]
    gaps_o = []
    for a, b in zip(keep, keep[1:]):
        gaps_o.append(sum(rel_gaps[a:b]) + sum(rel_sizes[a + 1:b]))
    variants["omission"] = {"omitted": omit, "sizes": sizes_o, "gaps": gaps_o, "onsets_s": onsets(sizes_o, gaps_o)}
    variants["reversal"] = {"sizes": rel_sizes[::-1], "gaps": rel_gaps[::-1], "onsets_s": onsets(rel_sizes[::-1], rel_gaps[::-1])}
    variants["scaling_1.5x"] = {"sizes": [s * 1.5 for s in rel_sizes], "gaps": [g * 1.5 for g in rel_gaps], "onsets_s": onsets([s * 1.5 for s in rel_sizes], [g * 1.5 for g in rel_gaps])}
    regular = max(rel_sizes) - min(rel_sizes) < 0.05 and (not rel_gaps or max(rel_gaps) - min(rel_gaps) < 0.05)
    return {"modules": len(sizes), "median_size": med, "sequence": seq, "regular": regular, "variants": variants, "seconds_per_unit": seconds_per_unit,
            "note": "Sizes and gaps are relative to the median module. Onsets follow the intervals, so motion phrases repeat the spatial rhythm; vary by omission, reversal or scale instead of copying the outlines."}


def self_test():
    r = poly_stats([[0, 0], [2, 0], [2, 1], [0, 1]])
    L = poly_stats([[0, 0], [4, 0], [4, 1], [1, 1], [1, 4], [0, 4]])
    h = hull_report([[0, 0], [4, 0], [4, 1], [1, 1], [1, 4], [0, 4]])
    rs = resample([[0, 0], [10, 0], [10, 10]], 5)
    rc = resample([[0, 0], [4, 0], [4, 4], [0, 4]], 8, True)
    rep = repeater([[0, 0], [1, 0], [1, 1]], 3, 5, 0, 90, 0.5)
    rh = rhythm({"boxes": [[0, 0, 10, 10], [14, 0, 10, 10], [28, 0, 20, 10], [52, 0, 10, 10], [66, 0, 10, 10]], "axis": "x"})
    checks = {"rectangle area and centroid": abs(r["area"] - 2) < 1e-9 and r["centroid"] == [1.0, 0.5],
              "rectangle is its own hull": abs(r["solidity"] - 1) < 1e-9,
              "L shape solidity below 1": abs(L["area"] - 7) < 1e-9 and L["solidity"] < 0.8,
              "hull adds the notch": abs(h["added_by_hull"] - (h["hull_area"] - 7)) < 1e-9 and h["added_by_hull"] > 0,
              "open resample keeps both ends and spaces equally": rs[0] == [0, 0] and rs[-1] == [10, 10] and abs(rs[1][0] - 5) < 1e-9,
              "closed resample does not repeat the start": len(rc) == 8 and rc[0] != rc[-1] and abs(rc[1][0] - 2) < 1e-9,
              "repeater scales and offsets": abs(rep[2]["points"][1][0] - 8.0) < 1e-9 and abs(rep[2]["points"][1][1]) < 1e-9 and len(rep) == 3,
              "rhythm: gaps and sizes relative to the median": rh["modules"] == 5 and abs(rh["sequence"][2]["size"] - 2.0) < 1e-9 and abs(rh["sequence"][0]["gap_after"] - 0.4) < 1e-9,
              "rhythm: onsets follow intervals": rh["variants"]["original"]["onsets_s"][1] > 0.1 and not rh["regular"],
              "rhythm: omission folds the removed module into the next gap": rh["variants"]["omission"]["gaps"][0] > rh["variants"]["original"]["gaps"][0]}
    try:
        poly_stats([[0, 0], [1, 1], [2, 2]])
        checks["degenerate polygon rejected"] = False
    except ValueError:
        checks["degenerate polygon rejected"] = True
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": "shape_system_lab", "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["stats", "hull", "resample", "repeater", "rhythm"], default="stats")
    ap.add_argument("--input", help="JSON input file (default: standard input)")
    ap.add_argument("--seconds-per-unit", type=float, default=0.1, help="rhythm: seconds per median module of space")
    ap.add_argument("--output", help="also write the JSON result here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        d = core.load_json(a.input) if a.input else json.load(sys.stdin)
        if a.mode == "stats":
            r = poly_stats(d["points"])
        elif a.mode == "hull":
            r = hull_report(d["points"])
        elif a.mode == "resample":
            r = {"points": resample(d["points"], int(d["count"]), bool(d.get("closed")))}
        elif a.mode == "repeater":
            r = {"copies": repeater(d["points"], d["count"], d.get("dx", 0), d.get("dy", 0), d.get("rotation_deg", 0), d.get("scale_step", 0))}
        else:
            r = rhythm(d, a.seconds_per_unit)
        core.emit_json(r, a.output, a.force, sources=[a.input])
        return 0
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
