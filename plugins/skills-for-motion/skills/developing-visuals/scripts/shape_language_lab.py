#!/usr/bin/env python3
"""Measure shape families: contour features, population spread, rhythm strips, curvature and family tests.

Shapes come from a JSON file, {"shapes": [{"id": "a", "points": [[x, y], ...], "family": "x", "role": "hero"}]},
or from silhouette images (--masks). Image masks are traced to a closed contour and simplified before the
polygon measures are taken.

Subcommands
  features    Per shape: area, perimeter, aspect, circularity, mean corner angle, acute-corner fraction and the
              rounded / angular / mixed signal of the earlier tool (a traced mask can also read lobed), plus
              solidity, mirror symmetry, taper, corner or tip count and centre of gravity.
  population  Spread of proportion, centre of gravity, axis, symmetry and corner density across the set, and
              clusters of members that are too alike to read as different individuals.
  rhythm      Reduce a repeated form to an ordered sequence of relative sizes and gaps, from numbers
              (positive size, negative gap) or from a scan line across a silhouette, and list variations by
              omission, reversal and scaling.
  curvature   Curvature along a contour, normalised so a circle is 1: low-curvature flats before a bend, flips
              between convex and concave, and the continuity at joins (position, tangent, curvature).
  classify    Family-invariant test: do the descriptors alone put each member with its own family? Lists
              misclassified members and the descriptors that separate the families.

Measures describe geometry. A shape language is a project-specific system of repeated relationships, and
circles do not mean friendliness. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.

Usage
  shape_language_lab.py features --input shapes.json            (or --masks a.png b.png)
  shape_language_lab.py population --input shapes.json [--min-distance 0.5]
  shape_language_lab.py rhythm --values 12,6,6,-4,9 | --scan silhouette.png --axis x --line 0.5
  shape_language_lab.py curvature --input shapes.json [--id name] [--comb comb.png] [--joins 12,40]
  shape_language_lab.py classify --input shapes.json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402


# ---------------------------------------------------------------- contours
def trace_outer(mask):
    """Moore-neighbour trace of the outer boundary of the largest component (pixel centres, clockwise)."""
    m = np.pad(mask.astype(np.uint8), 1)
    ys, xs = np.nonzero(m)
    start = (int(ys[0]), int(xs[ys == ys[0]].min()))
    dirs = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]
    path, cur, back = [start], start, 4
    for _ in range(m.size * 4):
        for k in range(8):
            d = (back + 1 + k) % 8
            ny, nx = cur[0] + dirs[d][0], cur[1] + dirs[d][1]
            if m[ny, nx]:
                back = (d + 4) % 8
                cur = (ny, nx)
                break
        else:
            break
        if cur == start and len(path) > 2:
            break
        path.append(cur)
    return [[float(x - 1), float(y - 1)] for y, x in path]


def rdp(points, eps):
    pts = np.asarray(points, dtype=np.float64)
    if len(pts) < 3:
        return pts.tolist()
    keep = np.zeros(len(pts), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        seg = pts[b] - pts[a]
        norm = np.hypot(*seg)
        rel = pts[a + 1:b] - pts[a]
        d = np.abs(seg[0] * rel[:, 1] - seg[1] * rel[:, 0]) / norm if norm > 1e-12 else np.hypot(rel[:, 0], rel[:, 1])
        i = int(np.argmax(d))
        if d[i] > eps:
            keep[a + 1 + i] = True
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return pts[keep].tolist()


def polygon_mask(points, size=256):
    from PIL import Image, ImageDraw
    pts = np.asarray(points, dtype=np.float64)
    x0, y0 = pts.min(axis=0)
    span = max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1]), 1e-9)
    s = (size - 8) / span
    img = Image.new("L", (size, size), 0)
    ImageDraw.Draw(img).polygon([((x - x0) * s + 4, (y - y0) * s + 4) for x, y in pts], fill=255)
    return np.asarray(img) > 127


def load_shapes(args):
    shapes = []
    if getattr(args, "masks", None):
        paths = core.expand_inputs(args.masks)
        fams = args.families.split(",") if getattr(args, "families", None) else [None] * len(paths)
        if len(fams) != len(paths):
            raise ValueError("--families needs one name per mask")
        for p, fam in zip(paths, fams):
            mask, _, _ = core.subject_mask(core.open_rgba(p))
            if not mask.any():
                raise ValueError(f"{p.name}: no subject found")
            pts = trace_outer(mask)
            if args.simplify and args.simplify > 0:
                diag = math.hypot(np.ptp([q[0] for q in pts]), np.ptp([q[1] for q in pts]))
                shapes.append({"id": p.stem, "points": rdp(pts, max(0.8, args.simplify * diag)), "family": fam, "dense": False})
            else:
                step = max(1, len(pts) // 600)
                shapes.append({"id": p.stem, "points": pts[::step], "family": fam, "dense": True})
        return shapes
    if not getattr(args, "input", None):
        raise ValueError("give --input shapes.json or --masks images")
    data = core.load_json(args.input)
    items = data.get("shapes")
    if not isinstance(items, list) or not items:
        raise ValueError("shapes must be a non-empty array")
    for i, item in enumerate(items):
        pts = item.get("points")
        if not isinstance(pts, list) or len(pts) < 3:
            raise ValueError(f"shapes[{i}] needs at least three points")
        shapes.append({"id": str(item.get("id", i)), "points": [[float(a) for a in p[:2]] for p in pts], "family": item.get("family"),
                       "role": item.get("role")})
    return shapes


# ---------------------------------------------------------------- features
def polygon_features(points, dense=False):
    """Contour features. For a designed polygon (dense=False) every vertex is a candidate corner. For a traced
    mask (dense=True) the contour is resampled to 256 points and each angle is taken across a window of 3% of
    the outline, so pixel staircase is not read as corners."""
    pts = [tuple(map(float, p)) for p in points]
    if len(pts) < 3:
        raise ValueError("need at least 3 contour points")
    nxt = pts[1:] + pts[:1]
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, nxt)) / 2)
    per = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, nxt))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    turns, turning = [], []
    ring, k = pts, 1
    flat_share, peak_count = None, None
    if dense:
        ring = [tuple(q) for q in resample_closed([list(p) for p in pts], 256)[0]]
        k = 8
        _, _, kn, per = curvature_series([list(p) for p in pts], 256, 4.0)      # smoothed outline: no pixel staircase in the perimeter
        n_ = len(kn)
        flat_share = float((np.abs(kn) < 0.3).mean())
        kn = kn * (1.0 if kn.sum() >= 0 else -1.0)           # convex positive, so a tip is a convex curvature peak
        tips = [i for i in range(n_) if kn[i] > 1.8 and kn[i] >= max(kn[(i + j) % n_] for j in range(-13, 14))]
        merged = []
        for i in tips:
            if not merged or i - merged[-1] > 13:
                merged.append(i)
        if len(merged) > 1 and merged[0] + n_ - merged[-1] <= 13:
            merged.pop()
        peak_count = len(merged)
    for i in range(len(ring)):
        a, b, c = ring[i - k], ring[i], ring[(i + k) % len(ring)]
        v1, v2 = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
        den = math.hypot(*v1) * math.hypot(*v2)
        if den:
            ang = math.degrees(math.acos(max(-1, min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / den))))
            turns.append(ang)
            turning.append(180 - ang)
    circ = min(1.0, 4 * math.pi * area / (per * per)) if per else 0
    acute = sum(1 for x in turns if x < 75) / len(turns) if turns else 0
    corners = sum(1 for t in turning if t > 30)
    total_turn = sum(turning) or 1e-9
    sharp = sum(t for t in turning if t > 30) / total_turn
    m = polygon_mask(pts)
    props = core.mask_properties(m)
    prof = props["width_profile"]
    taper = (prof[6] / prof[1]) if prof[1] > 1e-6 else None
    # The earlier rule called a square "rounded" (circularity 0.785 and no acute corners). Turning concentrated
    # in sharp corners is what makes a contour angular, so the signal now uses the corner share as well.
    if dense:
        corners = peak_count
        signal = ("rounded" if circ > .85 and corners <= 2 else "angular" if (acute > .25 or (flat_share >= 0.45 and corners >= 3))
                  else "lobed" if corners >= 4 and flat_share < 0.25 else "mixed")
    else:
        signal = "angular" if (acute > .25 or sharp >= 0.6) else ("rounded" if circ > .85 and corners <= 2 else "mixed")
    return {"area": area, "perimeter": per, "aspect_ratio": w / h if h else None, "circularity": circ,
            "mean_corner_angle": statistics.fmean(turns) if turns else None, "acute_corner_fraction": acute,
            "shape_signal": signal, "flat_outline_share": flat_share,
            "corner_count": corners, "corner_turning_share": sharp, "solidity": props["solidity"], "mirror_symmetry": props["mirror_symmetry"],
            "taper_75_over_25": taper, "centre_of_gravity_height": 1 - props["centroid_in_bbox"][1], "centre_of_gravity_x": props["centroid_in_bbox"][0],
            "principal_axis_deg": props["principal_axis_deg"], "eccentricity": props["eccentricity"], "holes": props["holes"]}


def rounded(d, n=4):
    return {k: (round(v, n) if isinstance(v, float) else v) for k, v in d.items()}


def cmd_features(args):
    shapes = load_shapes(args)
    rows = [{"id": s["id"], **rounded(polygon_features(s["points"], s.get("dense", False)))} for s in shapes]
    fam = {"circularity_mean": statistics.fmean(r["circularity"] for r in rows),
           "acute_corner_fraction_mean": statistics.fmean(r["acute_corner_fraction"] for r in rows),
           "signals": {k: sum(r["shape_signal"] == k for r in rows) for k in ("rounded", "angular", "mixed")}}
    return {"tool": "shape_language_lab", "command": "features", "shapes": rows, "family": rounded(fam), "findings": [], "status": "PASS",
            "interpretation_boundary": "Geometry only. Rounded, angular and mixed are descriptions of contour, not personalities."}


# ---------------------------------------------------------------- population
POP_KEYS = ["aspect_ratio", "centre_of_gravity_height", "centre_of_gravity_x", "principal_axis_deg", "mirror_symmetry", "solidity",
            "circularity", "corner_count", "taper_75_over_25"]


def zmatrix(rows, keys):
    arr = np.array([[0.0 if r[k] is None else float(r[k]) for k in keys] for r in rows])
    sd = arr.std(axis=0)
    return (arr - arr.mean(axis=0)) / np.where(sd < 1e-9, 1.0, sd), sd


def cmd_population(args):
    shapes = load_shapes(args)
    if len(shapes) < 3:
        raise ValueError("population needs at least three shapes")
    rows = [{"id": s["id"], "role": s.get("role"), **polygon_features(s["points"], s.get("dense", False))} for s in shapes]
    z, sd = zmatrix(rows, POP_KEYS)
    d = np.sqrt(((z[:, None, :] - z[None, :, :]) ** 2).mean(axis=2))
    n = len(rows)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            if d[i, j] < args.min_distance and (rows[i]["role"] == rows[j]["role"]):
                parent[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(rows[i]["id"])
    clusters = [g for g in groups.values() if len(g) > 1]
    findings = [core.finding("WARN", "redundant-members", f"{', '.join(g)} are within {args.min_distance} standard deviations of each other on every measure",
                             "give each a role-appropriate difference in proportion, centre of gravity, axis or symmetry; uniform statistics are not the goal, interchangeable members are the fault")
                for g in clusters]
    stats = {k: {"mean": round(float(np.mean([r[k] or 0 for r in rows])), 4), "std": round(float(sd[i]), 4),
                 "min": round(float(min((r[k] or 0) for r in rows)), 4), "max": round(float(max((r[k] or 0) for r in rows)), 4)}
             for i, k in enumerate(POP_KEYS)}
    spreadless = [k for i, k in enumerate(POP_KEYS) if sd[i] < 1e-6]
    if spreadless:
        findings.append(core.finding("WARN", "no-variation", f"every member has the same {', '.join(spreadless)}",
                                     "decide whether the shared value is the family invariant or an accidental uniformity"))
    return {"tool": "shape_language_lab", "command": "population", "members": n, "distribution": stats, "clusters_too_alike": clusters,
            "nearest_pairs": sorted(({"a": rows[i]["id"], "b": rows[j]["id"], "distance": round(float(d[i, j]), 3)} for i in range(n) for j in range(i + 1, n)),
                                    key=lambda r: r["distance"])[:6],
            "min_distance_sd": args.min_distance, "findings": findings, "status": core.status_of(findings)}


# ---------------------------------------------------------------- rhythm
def rhythm_from_values(values):
    sizes = [abs(v) for v in values if v > 0]
    if not sizes:
        raise ValueError("rhythm needs at least one positive size")
    med = statistics.median(sizes)
    tokens = []
    for v in values:
        if v < 0:
            tokens.append(("gap", abs(v) / med))
        else:
            r = v / med
            tokens.append(("small" if r < 0.6 else "large" if r > 1.4 else "medium", r))
    # a run of three or more steadily shrinking sizes is a taper
    out, i = [], 0
    while i < len(tokens):
        j = i
        while j + 1 < len(tokens) and tokens[j][0] != "gap" and tokens[j + 1][0] != "gap" and tokens[j + 1][1] < tokens[j][1] - 1e-9:
            j += 1
        if j - i >= 2:
            out.append(("taper", tokens[i][1]))
            i = j + 1
        else:
            out.append(tokens[i])
            i += 1
    return out, med


def scan_values(path, axis, line, args):
    mask, _, _ = core.subject_mask(core.open_rgba(path), keep="all")
    h, w = mask.shape
    row = mask[int(round(line * (h - 1))), :] if axis == "x" else mask[:, int(round(line * (w - 1)))]
    vals, run, cur = [], 0, bool(row[0])
    for v in row:
        if bool(v) == cur:
            run += 1
        else:
            vals.append(run if cur else -run)
            cur, run = bool(v), 1
    vals.append(run if cur else -run)
    if vals and vals[0] < 0:
        vals = vals[1:]
    if vals and vals[-1] < 0:
        vals = vals[:-1]
    return vals


def cmd_rhythm(args):
    if bool(args.values) == bool(args.scan):
        raise ValueError("give exactly one of --values or --scan")
    values = [float(v) for v in args.values.split(",")] if args.values else scan_values(args.scan, args.axis, args.line, args)
    if len(values) < 3:
        raise ValueError("a rhythm needs at least three elements or gaps")
    tokens, med = rhythm_from_values(values)
    strip = " - ".join(t[0] for t in tokens)
    sizes = [v for v in values if v > 0]
    variations = {"reversed": values[::-1], "scaled_by_1.5": [v * 1.5 for v in values],
                  "omissions": [{"omit_index": i, "values": values[:i] + values[i + 1:]} for i, v in enumerate(values) if v > 0][:6]}
    findings = []
    if len(set(round(s / med, 2) for s in sizes)) == 1 and len(sizes) > 2:
        findings.append(core.finding("WARN", "exact-repetition", "every element is the same size",
                                     "vary the sequence by scaling, reversal or omission rather than repeating the literal outline"))
    return {"tool": "shape_language_lab", "command": "rhythm", "values": values, "median_size": med, "strip": strip,
            "relative": [{"kind": k, "relative_size": round(r, 3)} for k, r in tokens], "interval_ratios": [round(b / a, 3) for a, b in zip(sizes, sizes[1:]) if a],
            "variations": variations, "findings": findings, "status": core.status_of(findings)}


# ---------------------------------------------------------------- curvature
def resample_closed(points, n):
    p = np.asarray(points + points[:1], dtype=np.float64)
    seg = np.hypot(*np.diff(p, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, s[-1], n, endpoint=False)
    return np.stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], 1), s[-1]


def curvature_series(points, n=256, smooth=2.0):
    from scipy import ndimage
    pts, per = resample_closed(points, n)
    xs = ndimage.gaussian_filter1d(pts[:, 0], smooth, mode="wrap")
    ys = ndimage.gaussian_filter1d(pts[:, 1], smooth, mode="wrap")
    ds = per / n
    dx, dy = np.gradient(xs, ds), np.gradient(ys, ds)
    ddx, ddy = np.gradient(dx, ds), np.gradient(dy, ds)
    kappa = (dx * ddy - dy * ddx) / np.maximum((dx * dx + dy * dy) ** 1.5, 1e-12)
    area = abs(0.5 * float(np.sum(xs * np.roll(ys, -1) - np.roll(xs, -1) * ys)))
    r_eq = math.sqrt(area / math.pi) if area > 0 else 1.0
    per_smooth = float(np.hypot(np.roll(xs, -1) - xs, np.roll(ys, -1) - ys).sum())
    return xs, ys, kappa * r_eq, per_smooth


def cmd_curvature(args):
    shapes = load_shapes(args)
    pick = [s for s in shapes if args.id in (None, s["id"])]
    if not pick:
        raise ValueError(f"no shape named {args.id!r}")
    results, findings = [], []
    for s in pick:
        smooth = args.smooth if args.smooth else (4.0 if s.get("dense") else 2.0)
        xs, ys, k, per = curvature_series(s["points"], args.samples, smooth)
        sign = 1.0 if np.sum(k) >= 0 else -1.0
        k = k * sign                       # convex positive whichever way the contour is wound
        n = len(k)
        flat = np.abs(k) < args.flat
        bend = np.abs(k) > args.bend
        runs, i = [], 0
        while i < n:
            if flat[i]:
                j = i
                while j + 1 < n and flat[j + 1]:
                    j += 1
                runs.append((i, j))
                i = j + 1
            else:
                i += 1
        flats = []
        for a, b in runs:
            length = (b - a + 1) / n
            if length >= args.min_flat:
                after = bend[(np.arange(b + 1, b + 1 + 6) % n)].any()
                before = bend[(np.arange(a - 6, a) % n)].any()
                flats.append({"start_fraction": round(a / n, 3), "length_fraction": round(length, 3), "before_a_bend": bool(after or before),
                              "position": [round(float(xs[(a + b) // 2]), 2), round(float(ys[(a + b) // 2]), 2)]})
        sgn = np.sign(np.where(np.abs(k) < args.flat * 0.5, 0, k))
        nz = sgn[sgn != 0]
        inflections = int(np.sum(nz[1:] != nz[:-1])) if len(nz) > 1 else 0
        if nz.size and nz[0] != nz[-1]:
            inflections += 1
        row = {"id": s["id"], "samples": n, "perimeter": round(per, 2), "normalised_curvature": {"mean_abs": round(float(np.abs(k).mean()), 3),
               "max": round(float(k.max()), 3), "min": round(float(k.min()), 3)}, "flats": flats, "convex_concave_flips": inflections}
        if args.joins:
            row["joins"] = join_report(s["points"], [int(v) for v in args.joins.split(",")], args)
            for j in row["joins"]:
                if j["class"] in ("G0", "G1") and j.get("tangent_angle_deg", 0) > args.max_tangent_break:
                    findings.append(core.finding("WARN", "tangent-break", f"{s['id']} vertex {j['vertex']}: tangent breaks by {j['tangent_angle_deg']:.1f} degrees",
                                                 "if the corner is not a design choice, set the handle directions along the tangent and balance the handle lengths"))
        for f in flats:
            if f["before_a_bend"]:
                findings.append(core.finding("WARN", "flat-before-bend", f"{s['id']}: a straight run ({f['length_fraction']:.0%} of the outline) feeds a bend near {f['position']}",
                                             "redistribute handle lengths and control points to spread the curvature; do not add a local patch"))
        results.append(row)
        if args.comb and len(pick) == 1:
            from PIL import Image, ImageDraw
            pad = 40
            w, h = int(xs.max() - xs.min() + 2 * pad), int(ys.max() - ys.min() + 2 * pad)
            img = Image.new("RGB", (w, h), (250, 250, 250))
            d = ImageDraw.Draw(img)
            px, py = xs - xs.min() + pad, ys - ys.min() + pad
            d.line(list(zip(px, py)) + [(px[0], py[0])], fill=(30, 30, 30), width=2)
            dxs, dys = np.gradient(px), np.gradient(py)
            norm = np.hypot(dxs, dys) + 1e-12
            nx, ny = dys / norm * -sign, -dxs / norm * -sign
            for a in range(0, n, 2):
                length = float(np.clip(k[a], -3, 3)) * 10
                d.line((px[a], py[a], px[a] + nx[a] * length, py[a] + ny[a] * length), fill=(210, 60, 60), width=1)
            core.save_image(img, args.comb, args.force)
            row["comb"] = str(Path(args.comb).resolve())
    return {"tool": "shape_language_lab", "command": "curvature", "results": results, "limits": {"flat_below": args.flat, "bend_above": args.bend},
            "findings": findings, "status": core.status_of(findings),
            "interpretation_boundary": "Curvature is normalised so a circle of the same area is 1. Deliberate low-continuity corners are design choices, not faults."}


def join_report(points, vertices, args):
    p = np.asarray(points, dtype=np.float64)
    out = []
    for v in vertices:
        if v < 2 or v > len(p) - 3:
            raise ValueError(f"join vertex {v} needs two neighbours on each side")
        t_in, t_out = p[v] - p[v - 1], p[v + 1] - p[v]
        ang = math.degrees(math.acos(max(-1, min(1, float(t_in @ t_out) / (np.linalg.norm(t_in) * np.linalg.norm(t_out) + 1e-12)))))

        def kappa(a, b, c):
            ab, bc, ca = np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c)
            area2 = abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
            return 2 * area2 / max(ab * bc * ca, 1e-12)
        k_in, k_out = kappa(p[v - 2], p[v - 1], p[v]), kappa(p[v], p[v + 1], p[v + 2])
        jump = abs(k_in - k_out) / max(k_in, k_out, 1e-12)
        out.append({"vertex": v, "tangent_angle_deg": round(ang, 3), "curvature_in": round(k_in, 5), "curvature_out": round(k_out, 5),
                    "curvature_jump_fraction": round(jump, 3), "class": "G1" if ang > 1.0 else ("G2" if jump < 0.1 else "G1+")})
    return out


# ---------------------------------------------------------------- classify
def cmd_classify(args):
    shapes = load_shapes(args)
    fams = [s.get("family") for s in shapes]
    if any(f is None for f in fams):
        raise ValueError("every shape needs a family (JSON 'family', or --families with --masks)")
    names = sorted(set(fams))
    if len(names) < 2:
        raise ValueError("classify needs at least two families")
    rows = [polygon_features(s["points"], s.get("dense", False)) for s in shapes]
    z, _ = zmatrix(rows, POP_KEYS)
    wrong, confusion = [], {a: {b: 0 for b in names} for a in names}
    for i, s in enumerate(shapes):
        cents = {}
        for f in names:
            idx = [j for j, g in enumerate(fams) if g == f and j != i]
            if not idx:
                raise ValueError(f"family {f!r} has too few members for a leave-one-out test")
            cents[f] = z[idx].mean(axis=0)
        guess = min(names, key=lambda f: float(np.linalg.norm(z[i] - cents[f])))
        confusion[fams[i]][guess] += 1
        if guess != fams[i]:
            wrong.append({"id": s["id"], "family": fams[i], "classified_as": guess})
    fr = []
    for k, key in enumerate(POP_KEYS):
        col = z[:, k]
        grand = col.mean()
        between = sum(sum(1 for g in fams if g == f) * (col[[j for j, g in enumerate(fams) if g == f]].mean() - grand) ** 2 for f in names)
        within = sum(((col[[j for j, g in enumerate(fams) if g == f]] - col[[j for j, g in enumerate(fams) if g == f]].mean()) ** 2).sum() for f in names)
        fr.append({"descriptor": key, "separation": round(float(between / max(within, 1e-9)), 3)})
    fr.sort(key=lambda r: -r["separation"])
    findings = [core.finding("WARN", "family-misclassified", f"{w['id']} (family {w['family']}) is closer to family {w['classified_as']} on outline measures",
                             "strengthen the family invariant (proportion, mass hierarchy, axis) or check whether surface or colour is carrying the identity")
                for w in wrong]
    acc = 1 - len(wrong) / len(shapes)
    return {"tool": "shape_language_lab", "command": "classify", "accuracy": round(acc, 3), "confusion": confusion, "misclassified": wrong,
            "descriptors_that_separate_families": fr[:5], "findings": findings, "status": core.status_of(findings),
            "interpretation_boundary": "A descriptor proxy for the reviewer family-sorting test; confirm with people sorting the shapes without colour, names or surface."}


# ---------------------------------------------------------------- self-test
def self_test():
    checks = 0
    sq = [[0, 0], [1, 0], [1, 1], [0, 1]]
    tri = [[0, 0], [1, 0], [0.5, 1]]
    circle = [[math.cos(2 * math.pi * i / 64), math.sin(2 * math.pi * i / 64)] for i in range(64)]
    f = polygon_features(sq)
    assert abs(f["area"] - 1) < 1e-9 and abs(f["circularity"] - math.pi / 4) < 1e-9 and f["shape_signal"] == "angular" and f["corner_count"] == 4
    ft = polygon_features(tri)
    assert ft["shape_signal"] == "angular" and abs(ft["circularity"] - 4 * math.pi * (math.sqrt(3) / 4 * 1.0 * 0 + 0.5) / (1 + 2 * math.hypot(0.5, 1)) ** 2) < 1e-9
    fc = polygon_features(circle)
    assert fc["shape_signal"] == "rounded" and fc["circularity"] > 0.99 and fc["corner_count"] == 0
    checks += 3
    # curvature: a circle is 1 everywhere; a stadium has straight flats that feed bends
    _, _, k, _ = curvature_series(circle, 256, 2.0)
    assert abs(abs(np.median(k)) - 1) < 0.03, np.median(k)
    stadium = [[x, 0] for x in np.linspace(0, 4, 40, endpoint=False)] + [[4 + math.sin(a), 1 - math.cos(a)] for a in np.linspace(0, math.pi, 30, endpoint=False)] \
        + [[x, 2] for x in np.linspace(4, 0, 40, endpoint=False)] + [[-math.sin(a), 1 + math.cos(a)] for a in np.linspace(0, math.pi, 30, endpoint=False)]
    ns = argparse.Namespace(input=None, masks=None, id=None, samples=256, smooth=2.0, flat=0.15, bend=1.0, min_flat=0.05, joins=None, max_tangent_break=3.0,
                            comb=None, force=False)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "s.json").write_text(json.dumps({"shapes": [{"id": "stadium", "points": stadium}, {"id": "circle", "points": circle}]}))
        ns.input = str(td / "s.json")
        rep = cmd_curvature(ns)
        res = {r["id"]: r for r in rep["results"]}
        assert len(res["stadium"]["flats"]) >= 2 and not res["circle"]["flats"], res
        assert any(f_["code"] == "flat-before-bend" for f_ in rep["findings"])
        checks += 2
        # inflection: a sine contour closed by a return path flips between convex and concave
        wave = [[x, math.sin(x)] for x in np.linspace(0, 2 * math.pi, 60)] + [[x, math.sin(x) + 3] for x in np.linspace(2 * math.pi, 0, 60)]
        (td / "w.json").write_text(json.dumps({"shapes": [{"id": "wave", "points": wave}]}))
        ns2 = argparse.Namespace(**{**vars(ns), "input": str(td / "w.json")})
        assert cmd_curvature(ns2)["results"][0]["convex_concave_flips"] >= 2
        checks += 1
        # G1 breaks at an actual corner
        elbow = [[x, 0.0] for x in range(0, 10)] + [[9 + i * 0.7, i * 0.7] for i in range(1, 10)]
        j = join_report(elbow, [9], ns)
        assert abs(j[0]["tangent_angle_deg"] - 45) < 0.5 and j[0]["class"] == "G1"
        checks += 1
        # population: two copies of a member are flagged alike
        shapes = [{"id": "a", "points": sq, "role": "r"}, {"id": "b", "points": sq, "role": "r"}, {"id": "c", "points": tri, "role": "r"},
                  {"id": "d", "points": [[0, 0], [3, 0], [3, 1], [0, 1]], "role": "r"}]
        (td / "p.json").write_text(json.dumps({"shapes": shapes}))
        rep = cmd_population(argparse.Namespace(input=str(td / "p.json"), masks=None, min_distance=0.3, simplify=0.01, families=None))
        assert any(set(g) == {"a", "b"} for g in rep["clusters_too_alike"]), rep["clusters_too_alike"]
        checks += 1
        # classify: circles and squares separate by outline alone, one mislabelled square does not
        fam = [{"id": f"c{i}", "points": [[r * math.cos(t) + i, r * math.sin(t)] for t in np.linspace(0, 2 * math.pi, 40, endpoint=False)], "family": "round"}
               for i, r in enumerate((1.0, 1.1, 1.2))]
        fam += [{"id": f"s{i}", "points": [[0, 0], [1 + 0.1 * i, 0], [1 + 0.1 * i, 1], [0, 1]], "family": "square"} for i in range(3)]
        (td / "f.json").write_text(json.dumps({"shapes": fam}))
        rep = cmd_classify(argparse.Namespace(input=str(td / "f.json"), masks=None, simplify=0.01, families=None))
        assert rep["accuracy"] == 1.0, rep
        fam[3]["family"] = "round"
        (td / "f2.json").write_text(json.dumps({"shapes": fam}))
        rep2 = cmd_classify(argparse.Namespace(input=str(td / "f2.json"), masks=None, simplify=0.01, families=None))
        assert rep2["accuracy"] < 1.0 and rep2["findings"]
        checks += 2
        # rhythm: the strip names sizes, gaps and a taper
        r = cmd_rhythm(argparse.Namespace(values="14,4,4,-4,9,8,7,6", scan=None, axis="x", line=0.5))
        assert r["strip"].startswith("large - small - small - gap") and "taper" in r["strip"], r["strip"]
        checks += 1
        # a traced mask recovers the polygon area
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (120, 100), (255, 255, 255))
        ImageDraw.Draw(im).polygon([(20, 20), (100, 30), (90, 80), (30, 70)], fill=(0, 0, 0))
        im.save(td / "q.png")
        shp = load_shapes(argparse.Namespace(masks=[str(td / "q.png")], families=None, simplify=0.02))
        area = polygon_features(shp[0]["points"])["area"]
        assert abs(area - 0.5 * abs((20 * 30 - 100 * 20) + (100 * 80 - 90 * 30) + (90 * 70 - 30 * 80) + (30 * 20 - 20 * 70))) / 4800 < 0.1, area
        checks += 1
        # traced masks: tip counts and signals of a circle, a square and an eight-lobed form
        expect = {"circle": ("rounded", 0), "square": ("angular", 4), "lobed": ("lobed", 8)}
        for name in expect:
            im = Image.new("RGB", (300, 300), (255, 255, 255))
            dr = ImageDraw.Draw(im)
            if name == "circle":
                dr.ellipse((50, 50, 250, 250), fill=(0, 0, 0))
            elif name == "square":
                dr.rectangle((60, 60, 240, 240), fill=(0, 0, 0))
            else:
                dr.polygon([(150 + (100 + 22 * math.sin(8 * t)) * math.cos(t), 150 + (100 + 22 * math.sin(8 * t)) * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 400)], fill=(0, 0, 0))
            im.save(td / f"{name}.png")
            s = load_shapes(argparse.Namespace(masks=[str(td / f"{name}.png")], families=None, simplify=0.0))[0]
            f = polygon_features(s["points"], s["dense"])
            assert (f["shape_signal"], f["corner_count"]) == expect[name], (name, f["shape_signal"], f["corner_count"])
        checks += 3
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def common(p, shapes=True):
        if shapes:
            p.add_argument("--input", help="JSON {shapes:[{id, points, family?, role?}]} (or '-' for stdin is not supported)")
            p.add_argument("--masks", nargs="+", help="silhouette images instead of JSON")
            p.add_argument("--families", help="comma-separated family per mask, in order")
            p.add_argument("--simplify", type=float, default=0.0, help="simplify a traced mask contour to this fraction of its bounding-box diagonal; 0 keeps the dense trace (default)")
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")

    f = sub.add_parser("features", help="contour features per shape")
    common(f)
    p = sub.add_parser("population", help="spread and redundant members")
    common(p)
    p.add_argument("--min-distance", type=float, default=0.5, help="standard deviations below which members of one role count as alike")
    r = sub.add_parser("rhythm", help="size and gap rhythm strip")
    r.add_argument("--values", help="comma-separated sizes in order; negative values are gaps")
    r.add_argument("--scan", help="silhouette image to scan")
    r.add_argument("--axis", default="x", choices=["x", "y"])
    r.add_argument("--line", type=float, default=0.5, help="scan line position as a fraction of the other axis")
    common(r, shapes=False)
    c = sub.add_parser("curvature", help="curvature, flats before bends and join continuity")
    common(c)
    c.add_argument("--id", help="only this shape")
    c.add_argument("--samples", type=int, default=256)
    c.add_argument("--smooth", type=float, default=None, help="smoothing in samples before differentiating (default 2 for a polygon, 4 for a traced mask)")
    c.add_argument("--flat", type=float, default=0.15, help="normalised curvature below which the contour counts as flat")
    c.add_argument("--bend", type=float, default=1.0, help="normalised curvature above which the contour counts as a bend")
    c.add_argument("--min-flat", type=float, default=0.05, help="shortest flat run as a fraction of the outline")
    c.add_argument("--joins", help="comma-separated vertex indices of the input polyline to test for continuity")
    c.add_argument("--max-tangent-break", type=float, default=3.0, help="degrees of tangent break tolerated at a join")
    c.add_argument("--comb", help="write a curvature-comb picture (one shape) here")
    k = sub.add_parser("classify", help="family-invariant test on outline descriptors")
    common(k)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose features, population, rhythm, curvature or classify (or --self-test)")
    try:
        fn = {"features": cmd_features, "population": cmd_population, "rhythm": cmd_rhythm, "curvature": cmd_curvature, "classify": cmd_classify}[args.command]
        report = fn(args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
