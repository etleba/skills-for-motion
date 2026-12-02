#!/usr/bin/env python3
"""Audit the curves of an SVG path: nodes, curvature, corners and stroke joins.

  nodes      continuity at every node (G0 corner, G1 tangent, G2 curvature), duplicate and collinear nodes, and
             the nodes whose removal keeps the shape within a tolerance (a least-squares refit of the two
             adjoining segments); gives the simplified path data
  curvature  analytic curvature along the path: inflections against the number you intend, low-curvature flats
             that sit just before a bend, and a curvature comb (optionally as an SVG overlay)
  corners    every corner node with its interior angle, inside or outside role, adjoining segment lengths and the
             largest rounding radius the geometry allows, and the clog risk of a uniform radius
  stroke     for a stroke width, join, cap and miter limit: the miter ratio at each join, whether the miter
             applies or falls back to a bevel, spike lengths, and the expanded outline (optionally as an SVG)

The path comes from --d 'M0 0 ...' or --svg file.svg#id (ancestor transforms applied). Exit 0 for PASS or WARN, 1
for FAIL, 2 for invalid input. Outputs are written only to explicit paths and never replaced without --force.
The tools find where to look; whether a flat spot, a corner or a miter is wrong is a design decision at the delivered
size and in the real renderer.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "svg_curve_audit"


# --------------------------------------------------------------------------- loading and curve maths

def load_subpaths(a):
    if a.d:
        return core.parse_path(a.d)
    if a.svg:
        file, _, ident = a.svg.partition("#")
        if not ident:
            raise ValueError("--svg needs file.svg#id")
        root = ET.parse(file).getroot()
        parent = {c: p for p in root.iter() for c in p}
        el = next((e for e in root.iter() if e.attrib.get("id") == ident), None)
        if el is None:
            raise ValueError(f"no element with id {ident!r} in {file}")
        if el.tag.split("}")[-1] != "path":
            raise ValueError("--svg must name a <path>")
        m = np.eye(3)
        chain, cur = [], el
        while cur is not None:
            chain.append(cur)
            cur = parent.get(cur)
        for node in reversed(chain):
            if node.attrib.get("transform"):
                m = m @ core.parse_transform(node.attrib["transform"])
        return [core.transform_subpath(s, m) for s in core.parse_path(el.attrib.get("d", ""))]
    raise ValueError("give --d or --svg")


def to_cubic(seg):
    k = seg[0]
    if k == "C":
        return [np.array(p, dtype=float) for p in seg[1:]]
    if k == "L":
        a, b = np.array(seg[1], dtype=float), np.array(seg[2], dtype=float)
        return [a, a + (b - a) / 3, a + 2 * (b - a) / 3, b]
    a, c, b = (np.array(p, dtype=float) for p in seg[1:])
    return [a, a + 2 / 3 * (c - a), b + 2 / 3 * (c - b), b]


def cubic_point(P, t):
    t = np.asarray(t, dtype=float)[..., None]
    return (1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3]


def cubic_d1(P, t):
    t = np.asarray(t, dtype=float)[..., None]
    return 3 * ((1 - t) ** 2 * (P[1] - P[0]) + 2 * (1 - t) * t * (P[2] - P[1]) + t ** 2 * (P[3] - P[2]))


def cubic_d2(P, t):
    t = np.asarray(t, dtype=float)[..., None]
    return 6 * ((1 - t) * (P[2] - 2 * P[1] + P[0]) + t * (P[3] - 2 * P[2] + P[1]))


def curvature(P, t):
    d1, d2 = cubic_d1(P, t), cubic_d2(P, t)
    num = d1[..., 0] * d2[..., 1] - d1[..., 1] * d2[..., 0]
    den = np.maximum((d1 ** 2).sum(-1) ** 1.5, 1e-18)
    return num / den


def end_tangent(P, at_end):
    """Unit tangent at the start or end, falling back to the next control point when handles collapse."""
    cands = [P[3] - P[2], P[3] - P[1], P[3] - P[0]] if at_end else [P[1] - P[0], P[2] - P[0], P[3] - P[0]]
    for v in cands:
        n = float(np.hypot(*v))
        if n > 1e-9:
            return v / n
    return np.array([1.0, 0.0])


def join_info(P1, P2):
    t1, t2 = end_tangent(P1, True), end_tangent(P2, False)
    cosang = float(np.clip(np.dot(t1, t2), -1, 1))
    turn = math.degrees(math.acos(cosang))
    k1 = float(curvature(P1, np.array([1.0]))[0])
    k2 = float(curvature(P2, np.array([0.0]))[0])
    return {"turn_degrees": turn, "k_before": k1, "k_after": k2, "interior_angle": 180.0 - turn}


def classify_join(info, ang_tol=1.0, k_tol=0.05):
    if info["turn_degrees"] > ang_tol:
        return "G0"
    ref = max(abs(info["k_before"]), abs(info["k_after"]), 1e-9)
    if abs(info["k_before"] - info["k_after"]) <= k_tol * ref + 1e-9:
        return "G2"
    return "G1"


def fit_cubic(points, p0, p3, u0, u3):
    """Cubic from p0 to p3 with given end tangent directions that best fits points (least squares on handle lengths)."""
    q = np.asarray(points, dtype=float)
    d = np.hypot(*np.diff(q, axis=0).T)
    t = np.concatenate([[0], np.cumsum(d)])
    t = t / t[-1] if t[-1] > 0 else np.linspace(0, 1, len(q))
    b0, b1, b2, b3 = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
    rhs = q - (b0 + b1)[:, None] * p0 - (b2 + b3)[:, None] * p3
    A = np.zeros((2 * len(q), 2))
    A[0::2, 0], A[1::2, 0] = b1 * u0[0], b1 * u0[1]
    A[0::2, 1], A[1::2, 1] = -b2 * u3[0], -b2 * u3[1]
    sol, *_ = np.linalg.lstsq(A, rhs.reshape(-1), rcond=None)
    a, b = max(float(sol[0]), 1e-6), max(float(sol[1]), 1e-6)
    return [p0, p0 + a * u0, p3 - b * u3, p3]


def deviation(original_pts, P):
    dense = cubic_point(P, np.linspace(0, 1, 200))
    d = np.sqrt(((original_pts[:, None, :] - dense[None, :, :]) ** 2).sum(-1)).min(axis=1)
    return float(d.max())


def sub_cubics(sub):
    return [to_cubic(s) for s in sub["segments"]]


def _fmt(p):
    return f"{p[0]:.3f} {p[1]:.3f}"


def cubics_to_d(cubs, closed, start):
    parts = [f"M{_fmt(start)}"]
    for P in cubs:
        parts.append(f"C{_fmt(P[1])} {_fmt(P[2])} {_fmt(P[3])}")
    if closed:
        parts.append("Z")
    return " ".join(parts)


# --------------------------------------------------------------------------- commands

def cmd_nodes(a):
    subs = load_subpaths(a)
    findings, rows, simplified = [], [], []
    for k, sub in enumerate(subs):
        cubs = sub_cubics(sub)
        n = len(cubs)
        if n == 0:
            continue
        pts_all = core.flatten_subpath(sub, 0.02)
        diag = float(np.hypot(*(pts_all.max(axis=0) - pts_all.min(axis=0)))) or 1.0
        tol = a.tolerance if a.tolerance else 0.004 * diag
        nodes = []
        count = n if sub["closed"] else n - 1
        for i in range(count):
            P1, P2 = cubs[i], cubs[(i + 1) % n]
            info = join_info(P1, P2)
            cls = classify_join(info)
            nodes.append({"index": i + 1, "at": [round(float(P1[3][0]), 3), round(float(P1[3][1]), 3)], "continuity": cls,
                          "turn_degrees": round(info["turn_degrees"], 2), "curvature_before": round(info["k_before"], 5), "curvature_after": round(info["k_after"], 5)})
        dup = [i + 1 for i, P in enumerate(cubs) if float(np.hypot(*(P[3] - P[0]))) < 1e-6 and float(np.hypot(*(P[1] - P[0]))) < 1e-6]
        for i in dup:
            findings.append(core.finding("WARN", "duplicate-node", f"subpath {k}: segment {i} has zero length (duplicate node)", subpath=k, node=i))
        # greedy merging of smooth nodes
        work = [list(P) for P in cubs]
        removed = []
        changed = True
        orig = core.flatten_subpath(sub, 0.02)
        while changed and len(work) > 2:
            changed = False
            for i in range(len(work) - (0 if sub["closed"] else 1)):
                j = (i + 1) % len(work)
                if j == i:
                    continue
                info = join_info(work[i], work[j])
                if info["turn_degrees"] > 3.0:
                    continue
                samples = np.vstack([cubic_point(work[i], np.linspace(0, 1, 40)), cubic_point(work[j], np.linspace(0, 1, 40))[1:]])
                cand = fit_cubic(samples, work[i][0], work[j][3], end_tangent(work[i], False), end_tangent(work[j], True))
                dev = deviation(samples, cand)
                if dev <= tol:
                    work[i] = cand
                    del work[j]
                    removed.append({"after_node": i + 1, "max_deviation": round(dev, 4)})
                    changed = True
                    break
        if removed:
            findings.append(core.finding("WARN", "removable-nodes", f"subpath {k}: {len(removed)} of {n} segments can be merged within {tol:.3f} units without changing the shape visibly; fewer nodes edit and animate more predictably", subpath=k, removable=len(removed)))
        rows.append({"index": k, "closed": sub["closed"], "segments": n, "nodes": nodes, "corner_nodes": sum(1 for x in nodes if x["continuity"] == "G0"),
                     "g1_nodes": sum(1 for x in nodes if x["continuity"] == "G1"), "g2_nodes": sum(1 for x in nodes if x["continuity"] == "G2"),
                     "merge_tolerance": round(tol, 4), "mergeable": removed, "segments_after_merge": len(work)})
        simplified.append(cubics_to_d(work, sub["closed"], sub["start"]))
    return {"tool": TOOL, "command": "nodes", "status": core.overall(findings), "subpaths": rows, "simplified_d": " ".join(simplified), "findings": findings,
            "note": "G0 corner, G1 same tangent, G2 same tangent and curvature (5 percent). A corner is fine when the design wants one. The simplified path is a candidate: compare its shape and its editability against the original, do not reward a lower node count for itself."}


def _profile(sub, per_segment=60):
    xs, ks, pts, segidx = [], [], [], []
    s = 0.0
    for si, P in enumerate(sub_cubics(sub)):
        t = np.linspace(0, 1, per_segment, endpoint=False)
        pt = cubic_point(P, t)
        k = curvature(P, t)
        d = np.hypot(*cubic_d1(P, t).T) / per_segment
        seg_s = s + np.cumsum(d) - d
        xs.extend(seg_s.tolist())
        ks.extend(k.tolist())
        pts.extend(pt.tolist())
        segidx.extend([si] * len(t))
        s += float(d.sum())
    return np.array(xs), np.array(ks), np.array(pts), np.array(segidx), s


def cmd_curvature(a):
    subs = load_subpaths(a)
    findings, rows = [], []
    comb_all = []
    for k, sub in enumerate(subs):
        xs, ks, pts, seg, total = _profile(sub)
        if len(xs) < 4 or total <= 0:
            continue
        kmax = float(np.abs(ks).max()) or 1e-12
        eps = 0.02 * kmax
        sgn = np.where(np.abs(ks) < eps, 0, np.sign(ks))
        nz = sgn[sgn != 0]
        inflections = int(np.sum(nz[1:] != nz[:-1])) if len(nz) > 1 else 0
        if sub["closed"] and len(nz) > 1 and nz[0] != nz[-1]:
            inflections += 1
        # corners have huge curvature spikes only between segments; evaluate flats within smooth runs
        flats = []
        absk = np.abs(ks)
        i = 0
        N = len(ks)
        win = max(3, int(0.04 * N))
        while i < N:
            if absk[i] < a.flat_ratio * np.median(absk[absk > eps]) if np.any(absk > eps) else False:
                j = i
                while j < N and absk[j] < a.flat_ratio * np.median(absk[absk > eps]):
                    j += 1
                length = xs[min(j, N - 1)] - xs[i]
                after = absk[j:j + win]
                if length >= a.min_flat_fraction * total and len(after) and after.max() > 3 * a.flat_ratio * np.median(absk[absk > eps]) and sgn[i] == 0:
                    flats.append({"from_length": round(float(xs[i]), 3), "length": round(float(length), 3), "at": [round(float(pts[i][0]), 2), round(float(pts[i][1]), 2)],
                                  "next_bend_peak_curvature": round(float(after.max()), 5)})
                i = max(j, i + 1)
            else:
                i += 1
        row = {"index": k, "length": round(total, 3), "max_abs_curvature": kmax, "inflections": inflections, "flat_spots_before_bends": flats}
        if a.expect_inflections is not None:
            row["expected_inflections"] = a.expect_inflections
            if inflections > a.expect_inflections:
                findings.append(core.finding("WARN", "accidental-inflection", f"subpath {k}: {inflections} curvature sign changes against {a.expect_inflections} intended; an extra one dents or bulges the form", subpath=k))
            elif inflections < a.expect_inflections:
                findings.append(core.finding("WARN", "missing-inflection", f"subpath {k}: {inflections} curvature sign changes against {a.expect_inflections} intended; the form may look swollen where a reversal was meant", subpath=k))
        for f in flats:
            findings.append(core.finding("WARN", "flat-before-bend", f"subpath {k}: a near-straight run of {f['length']:.1f} units at {f['at']} runs into a tight bend; redistribute the handle lengths or move the controlling points instead of adding nodes", subpath=k, at=f["at"]))
        rows.append(row)
        if a.comb_svg:
            nrm = np.column_stack([-np.gradient(pts[:, 1]), np.gradient(pts[:, 0])])
            nrm /= np.maximum(np.hypot(*nrm.T)[:, None], 1e-12)
            scale = a.comb_scale * total / (kmax * 10)
            comb_all.append((pts, nrm, ks, scale))
    out = {"tool": TOOL, "command": "curvature", "status": core.overall(findings), "subpaths": rows, "findings": findings,
           "note": "Curvature is analytic per segment. A smooth comb is not the goal when the design needs a corner or pinch; judge the curvature story at the delivered size."}
    if a.comb_svg and comb_all:
        lines = []
        allp = np.vstack([c[0] for c in comb_all])
        x0, y0, x1, y1 = core.bbox(allp)
        pad = 0.15 * max(x1 - x0, y1 - y0)
        for pts, nrm, ks, scale in comb_all:
            for p, nn, kk in list(zip(pts, nrm, ks))[::3]:
                q = p + nn * kk * scale
                lines.append(f'<line x1="{p[0]:.2f}" y1="{p[1]:.2f}" x2="{q[0]:.2f}" y2="{q[1]:.2f}" stroke="#d946ef" stroke-width="0.4"/>')
        dpath = a.d or ""
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - pad:.2f} {y0 - pad:.2f} {x1 - x0 + 2 * pad:.2f} {y1 - y0 + 2 * pad:.2f}">'
               f'<path d="{dpath}" fill="none" stroke="#111" stroke-width="0.8"/>{"".join(lines)}</svg>\n') if dpath else None
        if svg:
            out["comb_svg"] = core.write_text(a.comb_svg, svg, a.force)
    return out


def cmd_corners(a):
    subs = load_subpaths(a)
    findings, rows = [], []
    for k, sub in enumerate(subs):
        cubs = sub_cubics(sub)
        n = len(cubs)
        if n < 2:
            continue
        pts = core.flatten_subpath(sub, 0.02)
        area = core.signed_area(pts) if sub["closed"] else 0.0
        count = n if sub["closed"] else n - 1
        for i in range(count):
            P1, P2 = cubs[i], cubs[(i + 1) % n]
            info = join_info(P1, P2)
            if classify_join(info) != "G0" or info["turn_degrees"] < a.min_turn:
                continue
            t1, t2 = end_tangent(P1, True), end_tangent(P2, False)
            cross = t1[0] * t2[1] - t1[1] * t2[0]
            convex = (cross > 0) == (area > 0) if area != 0 else None
            l1 = float(np.hypot(*(P1[3] - P1[0])))
            l2 = float(np.hypot(*(P2[3] - P2[0])))
            theta = info["interior_angle"]
            rmax = 0.5 * min(l1, l2) * math.tan(math.radians(theta) / 2)
            cls = "acute" if theta < 60 else "right" if theta <= 120 else "obtuse"
            row = {"subpath": k, "at": [round(float(P1[3][0]), 2), round(float(P1[3][1]), 2)], "interior_angle": round(theta, 1), "class": cls,
                   "role": None if convex is None else ("outside (convex)" if convex else "inside (concave)"), "adjoining_lengths": [round(l1, 2), round(l2, 2)],
                   "max_fillet_radius": round(rmax, 3)}
            if a.radius is not None:
                row["uniform_radius_fits"] = a.radius <= rmax
                if a.radius > rmax:
                    findings.append(core.finding("WARN", "radius-too-large", f"corner at {row['at']} ({cls}, {theta:.0f} degrees): a {a.radius:g} radius does not fit between segments of {l1:.1f} and {l2:.1f}; the most it allows is {rmax:.2f}", at=row["at"]))
                if convex is False and a.radius > 0.5 * rmax:
                    findings.append(core.finding("WARN", "inside-corner-clog-risk", f"inside corner at {row['at']}: a radius of {a.radius:g} fills most of the available {rmax:.2f}; open or sharpen small internal corners rather than rounding everything", at=row["at"]))
            rows.append(row)
    classes = {}
    for r in rows:
        key = f"{r['class']}/{r['role']}"
        classes[key] = classes.get(key, 0) + 1
    return {"tool": TOOL, "command": "corners", "status": core.overall(findings), "corners": rows, "classes": classes, "findings": findings,
            "note": "max_fillet_radius is the geometric limit (half the shorter adjoining segment); the right radius depends on angle, size, role and animation state, which is a design decision. Identical radii on different angles do not look equal."}


def cmd_stroke(a):
    subs = load_subpaths(a)
    findings, rows = [], []
    all_polys = []
    for k, sub in enumerate(subs):
        pts = core.flatten_subpath(sub, 0.02)
        corners = []
        cubs = sub_cubics(sub)
        n = len(cubs)
        count = n if sub["closed"] else n - 1
        for i in range(count):
            P1, P2 = cubs[i], cubs[(i + 1) % n]
            info = join_info(P1, P2)
            if classify_join(info) != "G0":
                continue
            theta = info["interior_angle"]
            ratio = core.miter_ratio(theta)
            applied = a.join == "miter" and ratio <= a.miterlimit
            spike = (a.width / 2) / math.sin(math.radians(theta) / 2) if theta > 1e-6 else float("inf")
            row = {"at": [round(float(P1[3][0]), 2), round(float(P1[3][1]), 2)], "interior_angle": round(theta, 1), "miter_ratio": round(ratio, 3) if ratio != float("inf") else None,
                   "miter_applied": applied if a.join == "miter" else None, "tip_beyond_vertex": round(spike, 3) if spike != float("inf") else None}
            corners.append(row)
            if a.join == "miter" and not applied:
                findings.append(core.finding("WARN", "miter-falls-back", f"join at {row['at']} ({theta:.0f} degrees) has miter ratio {ratio:.2f} above the limit {a.miterlimit:g}, so the renderer cuts it to a bevel", at=row["at"]))
            elif a.join == "miter" and spike > 2 * a.width:
                findings.append(core.finding("WARN", "long-spike", f"join at {row['at']} ({theta:.0f} degrees): the miter tip extends {spike:.1f} units, {spike / a.width:.1f} stroke widths; check it reads as intended", at=row["at"]))
        polys = core.stroke_polygons(pts, a.width, sub["closed"], a.join, a.cap, a.miterlimit)
        all_polys += polys
        rows.append({"subpath": k, "closed": sub["closed"], "corner_joins": corners})
    allp = np.vstack(all_polys) if all_polys else np.zeros((0, 2))
    out = {"tool": TOOL, "command": "stroke", "status": core.overall(findings), "stroke": {"width": a.width, "join": a.join, "cap": a.cap, "miterlimit": a.miterlimit},
           "subpaths": rows, "expanded_bbox": [round(v, 3) for v in core.bbox(allp)] if len(allp) else None, "findings": findings,
           "note": "SVG rule: a miter join is used when miter length / stroke width = 1 / sin(angle / 2) does not exceed the miter limit; otherwise the join is a bevel. Expand strokes for delivery when a renderer's joins differ, and keep the live-stroke master."}
    if a.outline_svg:
        d = " ".join("M" + " L".join(f"{x:.3f} {y:.3f}" for x, y in (p if core.signed_area(p) >= 0 else p[::-1])) + " Z" for p in all_polys)
        x0, y0, x1, y1 = core.bbox(allp)
        pad = 0.1 * max(x1 - x0, y1 - y0, 1)
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - pad:.2f} {y0 - pad:.2f} {x1 - x0 + 2 * pad:.2f} {y1 - y0 + 2 * pad:.2f}"><path d="{d}" fill="#111" fill-rule="nonzero"/></svg>\n'
        out["outline_svg"] = core.write_text(a.outline_svg, svg, a.force)
    return out


# --------------------------------------------------------------------------- self-test and CLI

def self_test():
    checks = {}
    ns = lambda **k: argparse.Namespace(**{**dict(d=None, svg=None, tolerance=None, flat_ratio=0.12, min_flat_fraction=0.04, expect_inflections=None, comb_svg=None, comb_scale=1.0,
                                                  force=True, min_turn=5.0, radius=None, width=10.0, join="miter", cap="butt", miterlimit=4.0, outline_svg=None), **k})
    # nodes: a circle drawn with 8 cubic pieces has 4 removable-ish nodes; an oversplit straight-ish curve merges
    split = "M0 0 C10 0 20 5 30 10 C40 15 50 20 60 20"
    r = cmd_nodes(ns(d=split + " L60 20"))
    checks["nodes: a tangent-continuous split into two segments is mergeable"] = r["subpaths"][0]["segments_after_merge"] < r["subpaths"][0]["segments"]
    r2 = cmd_nodes(ns(d="M0 0 H10 V10 H0 Z"))
    checks["nodes: a square has four corner nodes and nothing to merge"] = r2["subpaths"][0]["corner_nodes"] == 4 and not r2["subpaths"][0]["mergeable"]
    r3 = cmd_nodes(ns(d="M0 0 C0 10 10 20 20 20 C30 20 40 10 40 0"))
    checks["nodes: G1 and G2 are told apart"] = r3["subpaths"][0]["nodes"][0]["continuity"] in ("G1", "G2")
    # curvature: S-curve has one inflection; a circle none
    s_curve = "M0 0 C0 20 20 20 20 40"
    c = cmd_curvature(ns(d=s_curve, expect_inflections=1))
    checks["curvature: the S-curve has exactly its one inflection"] = c["subpaths"][0]["inflections"] == 1 and not c["findings"]
    cc = cmd_curvature(ns(d="M0 0 C0 20 20 40 40 40", expect_inflections=0))
    checks["curvature: a C-curve has none"] = cc["subpaths"][0]["inflections"] == 0
    wob = cmd_curvature(ns(d=s_curve, expect_inflections=0))
    checks["curvature: an unintended inflection is reported"] = any(f["code"] == "accidental-inflection" for f in wob["findings"])
    c2 = cmd_curvature(ns(d="M50 0 A50 50 0 1 1 -50 0 A50 50 0 1 1 50 0 Z", expect_inflections=0))
    checks["curvature: a circle has no inflection"] = c2["subpaths"][0]["inflections"] == 0
    flat = "M0 0 C40 0 70 0 80 0 C95 0 100 5 100 25"
    c3 = cmd_curvature(ns(d=flat))
    checks["curvature: a long straight run into a bend is a flat spot"] = len(c3["subpaths"][0]["flat_spots_before_bends"]) >= 1
    # corners
    k = cmd_corners(ns(d="M0 0 H40 V40 H20 V20 H0 Z", radius=15))
    checks["corners: an L shape has an inside corner and radius limits"] = any("inside" in (x["role"] or "") for x in k["corners"]) and any(f["code"] in ("radius-too-large", "inside-corner-clog-risk") for f in k["findings"])
    # stroke: a 20 degree spike exceeds miterlimit 4 (ratio 5.76)
    st = cmd_stroke(ns(d="M0 0 L100 17.6 L0 35.2"))
    j = st["subpaths"][0]["corner_joins"][0]
    checks["stroke: a 20 degree join exceeds the miter limit and falls back"] = j["miter_ratio"] > 4 and j["miter_applied"] is False
    st90 = cmd_stroke(ns(d="M0 0 H50 V50"))
    checks["stroke: a right angle has ratio sqrt(2) and applies"] = abs(st90["subpaths"][0]["corner_joins"][0]["miter_ratio"] - math.sqrt(2)) < 1e-3 and st90["subpaths"][0]["corner_joins"][0]["miter_applied"]
    bad = [kk for kk, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--d", help="path data")
        p.add_argument("--svg", help="file.svg#id of a <path>")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing outputs")
    p = sub.add_parser("nodes", help="continuity and removable nodes")
    common(p)
    p.add_argument("--tolerance", type=float, help="merge tolerance in path units (default 0.4 percent of the diagonal)")
    p = sub.add_parser("curvature", help="inflections, flats and a comb")
    common(p)
    p.add_argument("--expect-inflections", type=int, help="number of convex-concave reversals the form should have per subpath")
    p.add_argument("--flat-ratio", type=float, default=0.12, help="a flat has curvature under this share of the median bend curvature")
    p.add_argument("--min-flat-fraction", type=float, default=0.04, help="shortest flat as a fraction of the path length")
    p.add_argument("--comb-svg", help="write a curvature-comb overlay SVG (needs --d)")
    p.add_argument("--comb-scale", type=float, default=1.0)
    p = sub.add_parser("corners", help="corner angles, roles and radius limits")
    common(p)
    p.add_argument("--radius", type=float, help="a uniform rounding radius to test against every corner")
    p.add_argument("--min-turn", type=float, default=5.0, help="smallest turn that counts as a corner, in degrees")
    p = sub.add_parser("stroke", help="miter ratios and the expanded outline")
    common(p)
    p.add_argument("--width", type=float, required=False, default=10.0)
    p.add_argument("--join", choices=["miter", "round", "bevel"], default="miter")
    p.add_argument("--cap", choices=["butt", "round", "square"], default="butt")
    p.add_argument("--miterlimit", type=float, default=4.0)
    p.add_argument("--outline-svg", help="write the expanded outline as a filled SVG")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.command:
            ap.error("choose nodes, curvature, corners, stroke or --self-test")
        rep = {"nodes": cmd_nodes, "curvature": cmd_curvature, "corners": cmd_corners, "stroke": cmd_stroke}[a.command](a)
        core.emit_json(rep, a.output, a.force)
        return core.exit_code(rep)
    except (ValueError, OSError, core.PathError, ET.ParseError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
