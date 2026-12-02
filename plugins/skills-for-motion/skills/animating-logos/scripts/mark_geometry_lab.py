#!/usr/bin/env python3
"""Geometry measurements for marks: optical mass, draw-on lengths, resampling, curve continuity, gap shapes and symbol-family balance.

  --mode centroid    optical centroid of parts {x, y, width, height, weight}          (JSON input)
  --mode reveal      path length, dash recipe and drawing speed of a polyline         (JSON input)
  --mode resample    arc-length resampling of a polyline                              (JSON input)
  --mode curvature   joins and curvature of an SVG path: tangent and curvature jumps at every join (G0, G1, G2), flats before
                     bends, inflections, and an SVG curvature comb to look at       (--svg, --id)
  --mode gaps        the shapes of the gaps in a mark: enclosed counters and open channels, their area, width and where they sit,
                     written as a coloured PNG                                        (--svg)
  --mode family      apparent size and balance across a symbol family drawn on one canvas: ink area, bounds, hull, solidity,
                     optical centre, outliers against the family median, and a live-area overlay sheet      (--svgs ...)

Measurements guide an optical correction; they do not make it. Output goes only to explicit --outdir / --comb-out,
never over an input, and not over an existing file without --force.
Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402

TOOL = "mark_geometry_lab"


# ------------------------------------------------------------------------------------------------ original modes

def load(p):
    if p:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    return json.load(sys.stdin)


def weighted_centroid(parts):
    total = sx = sy = 0.0
    for p in parts:
        w = float(p.get("weight", float(p["width"]) * float(p["height"])))
        cx, cy = float(p["x"]) + float(p["width"]) / 2, float(p["y"]) + float(p["height"]) / 2
        total += w
        sx += cx * w
        sy += cy * w
    if total <= 0:
        raise ValueError("total weight must be positive")
    return {"optical_centroid": [sx / total, sy / total], "total_weight": total}


def path_length(points, closed=False):
    return core.polyline_length(np.asarray(points, dtype=float), closed)


def reveal(points, duration, closed=False):
    L = path_length(points, closed)
    d = core.finite(duration, "duration", 1e-9)
    return {"path_length": L, "duration": d, "units_per_second": L / d, "dasharray": L, "dashoffset_start": L, "dashoffset_end": 0,
            "pathLength_form": {"pathLength": 1, "stroke-dasharray": "1 2", "stroke-dashoffset_start": 1, "stroke-dashoffset_end": 0}}


def resample(points, n):
    p = np.asarray(points, dtype=float)
    if len(p) < 2:
        raise ValueError("need >=2 points")
    if n < 2:
        raise ValueError("count must be at least 2")
    seg = np.hypot(*np.diff(p, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    s = np.linspace(0, cum[-1], n)
    idx = np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(p) - 2)
    u = np.where(seg[idx] > 0, (s - cum[idx]) / np.where(seg[idx] > 0, seg[idx], 1), 0.0)
    return (p[idx] + (p[idx + 1] - p[idx]) * u[:, None]).tolist()


# ------------------------------------------------------------------------------------------------ curvature

def _derivs(seg, start):
    """Return (B'(0), B''(0), B'(1), B''(1)) of one segment from its start point."""
    k = seg[0]
    if k == "L":
        d = np.array(seg[1]) - np.array(start)
        z = np.zeros(2)
        return d, z, d, z
    if k == "Q":
        p0, p1, p2 = np.array(start), np.array(seg[1]), np.array(seg[2])
        return 2 * (p1 - p0), 2 * (p0 - 2 * p1 + p2), 2 * (p2 - p1), 2 * (p0 - 2 * p1 + p2)
    p0, p1, p2, p3 = np.array(start), np.array(seg[1]), np.array(seg[2]), np.array(seg[3])
    return 3 * (p1 - p0), 6 * (p0 - 2 * p1 + p2), 3 * (p3 - p2), 6 * (p1 - 2 * p2 + p3)


def _curv(d1, d2):
    n = np.hypot(*d1)
    return 0.0 if n < 1e-12 else float((d1[0] * d2[1] - d1[1] * d2[0]) / n ** 3)


def seg_end(seg):
    return np.array(seg[-1])


def analyse_curvature(sp, g1_deg=1.0, g2_rel=0.25, flat_k=0.0, scale=1.0):
    """Join table and curvature samples for one Subpath."""
    joins, samples = [], []
    pos = np.array(sp.start)
    segs = list(sp.segs)
    prev = None
    firsts = []
    for i, seg in enumerate(segs):
        d0, a0, d1, a1 = _derivs(seg, pos)
        # a handle of zero length means the tangent comes from the next control point
        if np.hypot(*d0) < 1e-12 and seg[0] == "C":
            d0 = 3 * (np.array(seg[2]) - np.array(seg[1])) if np.hypot(*(np.array(seg[2]) - np.array(seg[1]))) > 1e-12 else 3 * (np.array(seg[3]) - pos)
        if np.hypot(*d1) < 1e-12 and seg[0] == "C":
            d1 = 3 * (np.array(seg[3]) - np.array(seg[1])) if np.hypot(*(np.array(seg[3]) - np.array(seg[1]))) > 1e-12 else 3 * (np.array(seg[3]) - pos)
        firsts.append((d0, a0, pos.copy()))
        if prev is not None:
            pd1, pa1, ppos = prev
            ang = math.degrees(math.atan2(pd1[0] * d0[1] - pd1[1] * d0[0], float(np.dot(pd1, d0))))
            k_in, k_out = _curv(pd1, pa1), _curv(d0, a0)
            jump = abs(k_out - k_in)
            ref = max(abs(k_in), abs(k_out), 1e-9)
            if abs(ang) > g1_deg:
                cls = "G0 corner"
            elif jump > g2_rel * ref and jump > 1e-4:
                cls = "G1 tangent-continuous, curvature jumps"
            else:
                cls = "G2 curvature-continuous"
            joins.append({"at": [float(pos[0]), float(pos[1])], "segment": i, "tangent_turn_deg": round(ang, 3), "curvature_before": round(k_in, 5),
                          "curvature_after": round(k_out, 5), "class": cls})
        # curvature samples along the segment
        t = np.linspace(0, 1, 25)
        p0 = pos
        if seg[0] == "C":
            p1, p2, p3 = (np.array(q) for q in seg[1:])
            P = ((1 - t) ** 3)[:, None] * p0 + (3 * (1 - t) ** 2 * t)[:, None] * p1 + (3 * (1 - t) * t ** 2)[:, None] * p2 + (t ** 3)[:, None] * p3
            D1 = (3 * (1 - t) ** 2)[:, None] * (p1 - p0) + (6 * (1 - t) * t)[:, None] * (p2 - p1) + (3 * t ** 2)[:, None] * (p3 - p2)
            D2 = (6 * (1 - t))[:, None] * (p2 - 2 * p1 + p0) + (6 * t)[:, None] * (p3 - 2 * p2 + p1)
        elif seg[0] == "Q":
            p1, p2 = (np.array(q) for q in seg[1:])
            P = ((1 - t) ** 2)[:, None] * p0 + (2 * (1 - t) * t)[:, None] * p1 + (t ** 2)[:, None] * p2
            D1 = (2 * (1 - t))[:, None] * (p1 - p0) + (2 * t)[:, None] * (p2 - p1)
            D2 = np.tile(2 * (p2 - 2 * p1 + p0), (len(t), 1))
        else:
            P = p0 + (np.array(seg[1]) - p0) * t[:, None]
            D1 = np.tile(np.array(seg[1]) - p0, (len(t), 1))
            D2 = np.zeros_like(D1)
        K = np.array([_curv(D1[j], D2[j]) for j in range(len(t))])
        N = np.stack([-D1[:, 1], D1[:, 0]], axis=1)
        N = N / np.maximum(np.hypot(*N.T), 1e-12)[:, None]
        samples.append((P, K, N))
        prev = (d1, a1, pos.copy())
        pos = seg_end(seg).astype(float)
    if sp.closed and len(segs) > 1:
        d0, a0, p00 = firsts[0]
        pd1, pa1, _ = prev
        ang = math.degrees(math.atan2(pd1[0] * d0[1] - pd1[1] * d0[0], float(np.dot(pd1, d0))))
        k_in, k_out = _curv(pd1, pa1), _curv(d0, a0)
        jump = abs(k_out - k_in)
        ref = max(abs(k_in), abs(k_out), 1e-9)
        cls = "G0 corner" if abs(ang) > g1_deg else ("G1 tangent-continuous, curvature jumps" if jump > g2_rel * ref and jump > 1e-4 else "G2 curvature-continuous")
        joins.append({"at": [float(p00[0]), float(p00[1])], "segment": 0, "tangent_turn_deg": round(ang, 3), "curvature_before": round(k_in, 5),
                      "curvature_after": round(k_out, 5), "class": cls + " (closing join)"})
    allK = np.concatenate([s[1] for s in samples]) if samples else np.zeros(1)
    allP = np.vstack([s[0] for s in samples]) if samples else np.zeros((1, 2))
    infl, flats = [], []
    sign = np.sign(np.where(np.abs(allK) < 1e-6, 0, allK))
    last = 0
    for j in range(len(allK)):
        if sign[j] != 0:
            if last != 0 and sign[j] != last:
                infl.append([float(allP[j, 0]), float(allP[j, 1])])
            last = sign[j]
    scale_k = float(np.percentile(np.abs(allK), 90)) or 1.0
    run = 0
    for j in range(len(allK) - 1):
        if abs(allK[j]) < 0.05 * scale_k:
            run += 1
        else:
            if run >= 10 and abs(allK[j]) > 0.6 * scale_k:
                flats.append({"ends_at": [float(allP[j, 0]), float(allP[j, 1])], "samples_flat": run})
            run = 0
    return joins, samples, infl, flats


def cmd_curvature(a):
    doc = core.parse_svg(Path(a.svg))
    targets = [d for d in core.iter_drawables(doc) if (a.id is None or d.id == a.id) and d.tag == "path"]
    if not targets:
        raise ValueError("no path with that id" if a.id else "the SVG has no <path>")
    findings, report_paths, comb = [], [], []
    for d in targets:
        for k, sp in enumerate(d.subpaths):
            joins, samples, infl, flats = analyse_curvature(sp, a.g1_deg, a.g2_rel)
            counts = {}
            for j in joins:
                counts[j["class"].split(" ")[0]] = counts.get(j["class"].split(" ")[0], 0) + 1
            report_paths.append({"id": d.id or f"path[{d.order}]", "subpath": k, "joins": joins, "inflections": infl, "flats_before_bends": flats, "join_counts": counts})
            for j in joins:
                if j["class"].startswith("G1") and not a.allow_g1:
                    findings.append(core.finding("WARN", "curvature-jump", f"{d.id or d.tag} join at ({j['at'][0]:.1f}, {j['at'][1]:.1f}): tangents meet but curvature jumps from {j['curvature_before']} to {j['curvature_after']}; it will read as a flat then a snap",
                                                 fix="redistribute the handle lengths so curvature changes gradually, unless a lower continuity is intended"))
            for fl in flats:
                findings.append(core.finding("WARN", "flat-before-bend", f"{d.id or d.tag}: a straight-looking run ends at ({fl['ends_at'][0]:.1f}, {fl['ends_at'][1]:.1f}) in a bend", fix="lengthen the bend's handle or move the controlling point instead of patching locally"))
            for P, K, N in samples:
                comb.append((P, K, N))
    out = {"tool": TOOL, "mode": "curvature", "paths": report_paths}
    if a.comb_out:
        vb = doc.view_box
        allK = np.concatenate([c[1] for c in comb]) if comb else np.zeros(1)
        s = a.comb_scale * max(vb[2], vb[3]) / (np.percentile(np.abs(allK), 95) or 1.0) * 0.08
        lines = []
        for P, K, N in comb:
            for p, k, n in zip(P, K, N):
                q = p - n * k * s
                lines.append(f"M{p[0]:.3f} {p[1]:.3f}L{q[0]:.3f} {q[1]:.3f}")
        d_all = "".join(lines)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(f"{x:g}" for x in vb)}"><path d="{targets[0].el.get("d") if targets[0].tag == "path" else ""}" fill="none" stroke="#999" stroke-width="{vb[2] / 300:.3f}" '
               f'transform="{targets[0].el.get("transform", "")}"/><path d="{d_all}" fill="none" stroke="#d33" stroke-width="{vb[2] / 600:.3f}"/></svg>')
        # the comb is built in each path's own space; apply the first target's matrix so it overlays the outline
        out["comb"] = core.write_text(a.comb_out, svg, a.force, [a.svg])
        out["comb_note"] = "hairs show curvature along the normal; a smooth comb means smooth curvature, steps mean G1 joins"
    out["status"] = core.overall(findings)
    out["findings"] = findings
    return out


# ------------------------------------------------------------------------------------------------ gaps

def cmd_gaps(a):
    from PIL import Image
    nd = core.ndimage()
    if nd is None:
        raise ValueError("NOT RUN: gap labelling needs scipy")
    doc = core.parse_svg(Path(a.svg))
    size = a.size
    w = size if doc.view_box[2] >= doc.view_box[3] else int(round(size * doc.view_box[2] / doc.view_box[3]))
    rgba = core.render_doc(doc, w)
    al = core.alpha_of(rgba)
    pad = int(0.1 * max(al.shape))
    ink = np.pad(al >= 0.5, pad)
    lab, n = nd.label(~ink)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    ys, xs = np.nonzero(ink)
    bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    edt = core.distance_transform(~ink)
    gaps, findings = [], []
    img = np.full(ink.shape + (3,), 255, dtype=np.uint8)
    img[ink] = (40, 40, 40)
    rng = np.random.RandomState(3)
    ink_w = core.distance_transform(ink).max() * 2
    for i in range(1, n + 1):
        region = lab == i
        area = int(region.sum())
        if area < 4:
            continue
        enclosed = i not in border
        if not enclosed:
            # open background region: keep only the part inside the mark's box
            box = np.zeros_like(region)
            box[ys.min():ys.max() + 1, xs.min():xs.max() + 1] = True
            region = region & box
            area = int(region.sum())
            if area < 4:
                continue
        yy, xx = np.nonzero(region)
        width = float(2 * edt[region].max())
        col = tuple(int(c) for c in rng.randint(80, 230, 3))
        img[region] = col
        gaps.append({"kind": "enclosed counter" if enclosed else "open channel", "area_pct_of_mark_box": round(100 * area / (bw * bh), 2),
                     "widest_px": round(width, 1), "centroid_fraction": [round(float((xx.mean() - xs.min()) / bw), 3), round(float((yy.mean() - ys.min()) / bh), 3)]})
    gaps.sort(key=lambda g: -g["area_pct_of_mark_box"])
    for g in gaps:
        if g["widest_px"] < a.min_gap_px:
            findings.append(core.finding("WARN", "tight-gap", f"a {g['kind']} at {g['centroid_fraction']} is only {g['widest_px']}px wide at {size}px; it will close at small sizes",
                                         fix="widen it, or keep it open at the smallest size with a size-specific drawing"))
    out = {"tool": TOOL, "mode": "gaps", "mark_box_px": [int(bw), int(bh)], "heaviest_stroke_px": round(float(ink_w), 1), "gaps": gaps[:a.top], "findings": findings,
           "note": "judge gaps by the area they read as, not only the shortest distance across them; adjust perceived area and sequence together"}
    if a.outdir:
        out["written"] = core.save_image(Image.fromarray(img), Path(a.outdir) / "gaps.png", a.force, [a.svg])
    out["status"] = core.overall(findings)
    return out


# ------------------------------------------------------------------------------------------------ family

def family_member(path, size):
    doc = core.parse_svg(Path(path))
    w = size if doc.view_box[2] >= doc.view_box[3] else int(round(size * doc.view_box[2] / doc.view_box[3]))
    h = int(round(w * doc.view_box[3] / doc.view_box[2]))
    rgba = core.render_doc(doc, w, h)
    al = core.alpha_of(rgba)
    ink = al >= 0.5
    b = core.mask_bounds(al > 0.02)
    pts = np.argwhere(ink)[:, ::-1] + 0.5
    hull = core.convex_hull(pts[::max(1, len(pts) // 3000)])
    hull_area = abs(core.signed_area(hull)) if len(hull) >= 3 else 0.0
    cx, cy = core.mask_centroid(al)
    return {"file": str(path), "size": (w, h), "area": float(al.sum()), "bounds": b, "hull_area": hull_area, "solidity": float(ink.sum() / hull_area) if hull_area else None,
            "centroid": (cx, cy), "alpha": al}


def cmd_family(a):
    from PIL import Image, ImageDraw
    members = [family_member(p, a.size) for p in a.svgs]
    if len(members) < 2:
        raise ValueError("a family needs at least two members")
    W, H = members[0]["size"]
    if any(m["size"] != (W, H) for m in members):
        raise ValueError("family members must share one canvas size (same viewBox aspect)")
    live = [float(x) for x in a.live_area.split(",")] if a.live_area else [0.08, 0.08, 0.92, 0.92]
    lx0, ly0, lx1, ly1 = live[0] * W, live[1] * H, live[2] * W, live[3] * H
    areas = np.array([m["area"] for m in members])
    med = float(np.median(areas))
    heights = np.array([m["bounds"][3] - m["bounds"][1] for m in members], dtype=float)
    widths = np.array([m["bounds"][2] - m["bounds"][0] for m in members], dtype=float)
    findings, rows = [], []
    for m, ar, bw, bh in zip(members, areas, widths, heights):
        b = m["bounds"]
        row = {"file": Path(m["file"]).name, "ink_area_vs_median": round(ar / med, 3), "bounds_px": [int(b[0]), int(b[1]), int(b[2]), int(b[3])], "width_px": int(bw), "height_px": int(bh),
               "solidity": None if m["solidity"] is None else round(m["solidity"], 3),
               "optical_centre_offset_from_canvas_pct": [round(100 * (m["centroid"][0] - W / 2) / W, 2), round(100 * (m["centroid"][1] - H / 2) / H, 2)],
               "bbox_centre_offset_from_canvas_pct": [round(100 * ((b[0] + b[2]) / 2 - W / 2) / W, 2), round(100 * ((b[1] + b[3]) / 2 - H / 2) / H, 2)]}
        fit = min(1.0, (lx1 - lx0) / max(bw, 1), (ly1 - ly0) / max(bh, 1))
        row["suggested_scale_to_match_median_area"] = round(min(math.sqrt(med / max(ar, 1)), fit if fit < 1 else 99), 3)
        row["inside_live_area"] = bool(b[0] >= lx0 - 0.5 and b[1] >= ly0 - 0.5 and b[2] <= lx1 + 0.5 and b[3] <= ly1 + 0.5)
        if not row["inside_live_area"]:
            findings.append(core.finding("WARN", "outside-live-area", f"{row['file']} reaches outside the live area", bounds=row["bounds_px"]))
        if abs(ar / med - 1) > a.tolerance:
            findings.append(core.finding("WARN", "size-outlier", f"{row['file']} carries {ar / med:.2f}x the family's median ink; it will read {'larger' if ar > med else 'smaller'} than its neighbours",
                                         fix="correct apparent size and weight first, then optical position, and check against every other member at the shipped size"))
        rows.append(row)
    out = {"tool": TOOL, "mode": "family", "size_px": [W, H], "median_ink_px": round(med, 1), "live_area_fraction": live, "members": rows, "findings": findings,
           "note": "ink area, hull and bounds are signals that guide optical corrections; a deliberate exception stays, and judgement is made by looking at the set at actual size"}
    if a.outdir:
        k = max(1, int(round(160 / max(W, H))))
        cell = Image.new("RGB", (len(members) * (W * k + 6) + 6, H * k + 6), (225, 225, 225))
        d = ImageDraw.Draw(cell)
        for i, m in enumerate(members):
            x = 6 + i * (W * k + 6)
            tile = Image.fromarray(np.where(m["alpha"][..., None] >= 0.5, 30, 255).astype(np.uint8).repeat(3, axis=2)).resize((W * k, H * k), Image.NEAREST)
            cell.paste(tile, (x, 3))
            d.rectangle([x + lx0 * k, 3 + ly0 * k, x + lx1 * k, 3 + ly1 * k], outline=(220, 60, 60))
            b = m["bounds"]
            d.rectangle([x + b[0] * k, 3 + b[1] * k, x + b[2] * k, 3 + b[3] * k], outline=(60, 90, 220))
        out["written"] = core.save_image(cell, Path(a.outdir) / "family.png", a.force, a.svgs)
    out["status"] = core.overall(findings)
    return out


# ------------------------------------------------------------------------------------------------ self test

class _A:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def self_test():
    c = weighted_centroid([{"x": 0, "y": 0, "width": 2, "height": 2}, {"x": 2, "y": 0, "width": 2, "height": 2}])
    assert c["optical_centroid"] == [2.0, 1.0]
    r = reveal([[0, 0], [3, 4]], 2)
    assert r["path_length"] == 5 and r["units_per_second"] == 2.5
    pts = resample([[0, 0], [10, 0]], 5)
    assert pts[2] == [5.0, 0.0] and len(pts) == 5
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # a circle built from four arcs is G2 everywhere; a rounded square built from lines and quarter arcs is G1 with curvature jumps
        circ = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path id="c" d="M50 10A40 40 0 0 1 90 50A40 40 0 0 1 50 90A40 40 0 0 1 10 50A40 40 0 0 1 50 10Z"/></svg>'
        rsq = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path id="r" d="M30 10H70A20 20 0 0 1 90 30V70A20 20 0 0 1 70 90H30A20 20 0 0 1 10 70V30A20 20 0 0 1 30 10Z"/></svg>'
        tri = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path id="t" d="M50 10L90 85L10 85Z"/></svg>'
        for n, s in (("c", circ), ("r", rsq), ("t", tri)):
            (td / f"{n}.svg").write_text(s, encoding="utf-8")
        base = dict(id=None, g1_deg=1.0, g2_rel=0.25, allow_g1=False, comb_out=None, comb_scale=1.0, force=False)
        rc = cmd_curvature(_A(svg=str(td / "c.svg"), **base))
        classes = [j["class"].split(" ")[0] for j in rc["paths"][0]["joins"]]
        assert set(classes) == {"G2"}, rc["paths"][0]["joins"]
        rr = cmd_curvature(_A(svg=str(td / "r.svg"), **base))
        classes = {j["class"].split(" ")[0] for j in rr["paths"][0]["joins"]}
        assert classes == {"G1"} and any(f["code"] == "curvature-jump" for f in rr["findings"]), rr["paths"][0]["joins"]
        rt = cmd_curvature(_A(svg=str(td / "t.svg"), **base))
        assert {j["class"].split(" ")[0] for j in rt["paths"][0]["joins"]} == {"G0"}
        base["comb_out"] = str(td / "comb.svg")
        cmd_curvature(_A(svg=str(td / "c.svg"), **base))
        assert (td / "comb.svg").exists()
        ring = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path fill-rule="evenodd" d="M50 5A45 45 0 1 1 49.9 5ZM50 28A22 22 0 1 0 50.1 28Z"/><rect x="45" y="46" width="10" height="8"/></svg>'
        (td / "ring.svg").write_text(ring, encoding="utf-8")
        g = cmd_gaps(_A(svg=str(td / "ring.svg"), size=200, top=6, min_gap_px=3.0, outdir=str(td / "g"), force=False))
        assert any(x["kind"] == "enclosed counter" for x in g["gaps"]) and (td / "g" / "gaps.png").exists(), g
        small = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect x="20" y="20" width="60" height="60"/></svg>'
        big = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="46"/></svg>'
        (td / "s.svg").write_text(small, encoding="utf-8")
        (td / "b.svg").write_text(big, encoding="utf-8")
        f = cmd_family(_A(svgs=[str(td / "s.svg"), str(td / "b.svg"), str(td / "ring.svg")], size=120, live_area=None, tolerance=0.2, outdir=str(td / "fam"), force=False))
        assert any(x["code"] == "size-outlier" for x in f["findings"]) and (td / "fam" / "family.png").exists()
    return {"self_test": "PASS", "checks": 9}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["centroid", "reveal", "resample", "curvature", "gaps", "family"], default="centroid")
    ap.add_argument("--input", help="JSON input for centroid, reveal and resample (stdin when omitted)")
    ap.add_argument("--svg", help="SVG file for curvature and gaps")
    ap.add_argument("--svgs", nargs="+", help="SVG files of one family")
    ap.add_argument("--id", help="path id for curvature (default every path)")
    ap.add_argument("--size", type=int, default=240, help="render size for gaps and family")
    ap.add_argument("--g1-deg", type=float, default=1.0, help="tangent turn above which a join is a corner")
    ap.add_argument("--g2-rel", type=float, default=0.25, help="relative curvature jump above which a smooth join is flagged")
    ap.add_argument("--allow-g1", action="store_true", help="do not warn about G1 joins")
    ap.add_argument("--comb-out", help="write a curvature comb SVG here")
    ap.add_argument("--comb-scale", type=float, default=1.0)
    ap.add_argument("--min-gap-px", type=float, default=3.0)
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--live-area", help="x0,y0,x1,y1 as fractions of the canvas (default 0.08,0.08,0.92,0.92)")
    ap.add_argument("--tolerance", type=float, default=0.15, help="ink-area ratio from the family median that counts as an outlier")
    ap.add_argument("--outdir", help="folder for gaps.png or family.png")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        if a.mode == "curvature":
            if not a.svg:
                raise ValueError("--mode curvature needs --svg")
            r = cmd_curvature(a)
        elif a.mode == "gaps":
            if not a.svg:
                raise ValueError("--mode gaps needs --svg")
            r = cmd_gaps(a)
        elif a.mode == "family":
            if not a.svgs:
                raise ValueError("--mode family needs --svgs a.svg b.svg ...")
            r = cmd_family(a)
        else:
            d = load(a.input)
            if a.mode == "centroid":
                r = weighted_centroid(d["parts"])
            elif a.mode == "reveal":
                r = reveal(d["points"], d["duration"], d.get("closed", False))
            else:
                r = {"points": resample(d["points"], int(d["count"]))}
            r["tool"], r["mode"], r["status"] = TOOL, a.mode, "PASS"
        print(json.dumps(r, indent=2, default=core._json_default))
        return 1 if r.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
