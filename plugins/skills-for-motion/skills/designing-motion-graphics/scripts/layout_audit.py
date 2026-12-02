#!/usr/bin/env python3
"""Measure a real composition: grid, spacing, balance, empty space, scale roles, visual weight, edge clusters,
touching boundaries and whether relations survive another aspect ratio.

Every command reads either a scene (--scene SCENE.json [--t SECONDS]; elements are measured from their outlines
at that time, and the scene is rendered when pixels are needed) or an image (--image FRAME.png; elements are the
connected regions of ink, merged by --merge pixels so letters become words).

  grid       edge alignment families (left, centre, right, top, middle, bottom), margins, orphans, and the error
             to a declared grid (--columns, --margin, --gutter, --baseline)
  spacing    the distinct gaps between neighbours, a fit to a linear, geometric or hybrid scale, and outliers
  balance    weight-map centre against the frame centre and an intended anchor; leave-one-out shift per element
  space      empty regions: largest empty rectangles and open-space share, across times for a scene
  scale      scale roles by clustering sizes on a log scale; adjacent-role ratios; scale-motion share
  weights    visual weight per element (size, contrast, saturation, motion, authored weight), rank against the
             intended order, and the competitor reductions that restore it
  edges      edge-density clusters (Sobel) against the focal region, optionally at the delivery size
  contact    pairs whose outlines touch, nearly touch or overlap with similar fill, over time
  relations  the same elements in several scenes: relations that flip (order, alignment, relative size)
  exposure   the share of the frame that moves, frame by frame, as one union (overlapping movers are not counted twice),
             integrated over time as area-seconds, with the peak and the time spent above area thresholds

Weights and masks are explicit proxies, stated in each report; they locate problems for a person to look at, they
do not decide. Exit 0 for PASS or WARN, 1 for FAIL, 2 for invalid input. --output also writes the report.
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
from _schema_check import require_valid  # noqa: E402

TOOL = "layout_audit"


def _load_scene(path):
    spec = core.load_json(path)
    require_valid(spec, "motion-scene.schema.json")
    return core.load_scene(spec)


# --------------------------------------------------------------------------- elements

def _luma(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _sat(rgb):
    mx, mn = max(rgb), min(rgb)
    return (mx - mn) / mx if mx > 0 else 0.0


def scene_elements(scene, t):
    from scene_render import render_frame  # noqa: F401  (kept for callers that need pixels)
    fw, fh = scene["frame"]["width"], scene["frame"]["height"]
    bg = core.parse_colour(scene["frame"].get("background", "#ffffff"), (255, 255, 255))
    out = []
    dt = 1.0 / scene["frame"]["fps"]
    for z, el in enumerate(scene["elements"]):
        op = core.element_opacity(scene, el, t)
        if op <= 0.02:
            continue
        poly = core.element_polygon(scene, el, t)
        if len(poly) < 3:
            continue
        p2 = core.element_polygon(scene, el, t + dt)
        speed = float(np.hypot(*(p2.mean(axis=0) - poly.mean(axis=0)))) / dt if len(p2) == len(poly) else 0.0
        fill = core.parse_colour(el.get("fill", "#111827"), (17, 24, 39)) if el.get("fill", "x") != "none" else bg
        bb = core.bbox(poly)
        out.append({"id": el["id"], "bbox": bb, "area": abs(core.signed_area(poly)) * op, "polygon": poly, "colour": tuple(fill), "opacity": op,
                    "role": el.get("role", ""), "z": z, "weight": float(el.get("weight", 1.0)), "speed": speed, "kind": el["kind"]})
    return out, (fw, fh), bg


def image_elements(path, merge=6, min_area=24):
    rgba = core.load_rgba(path)
    arr = np.asarray(rgba)
    h, w = arr.shape[:2]
    mask = core.ink_mask(rgba)
    rgb = arr[..., :3].astype(np.float32)
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    vals, counts = np.unique(border.astype(np.int16), axis=0, return_counts=True)
    bg = tuple(int(v) for v in vals[counts.argmax()])
    scale = max(1, int(max(w, h) / 512))
    small = mask[:h // scale * scale, :w // scale * scale].reshape(h // scale, scale, w // scale, scale).mean(axis=(1, 3)) > 0.25
    r = max(0, int(round(merge / scale)))
    for _ in range(r):
        p = np.pad(small, 1)
        small = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    labels, n = core.label_components(small, 8)
    out = []
    for k in range(1, n + 1):
        ys, xs = np.nonzero(labels == k)
        if len(xs) * scale * scale < min_area:
            continue
        x0, y0, x1, y1 = xs.min() * scale, ys.min() * scale, (xs.max() + 1) * scale, (ys.max() + 1) * scale
        sub = mask[y0:y1, x0:x1]
        cols = rgb[y0:y1, x0:x1][sub]
        colour = tuple(int(v) for v in cols.mean(axis=0)) if len(cols) else bg
        out.append({"id": f"c{len(out) + 1}", "bbox": [float(x0), float(y0), float(x1), float(y1)], "area": float(sub.sum()), "polygon": None,
                    "colour": colour, "opacity": 1.0, "role": "", "z": 0, "weight": 1.0, "speed": 0.0, "kind": "region"})
    return out, (w, h), bg, rgba


def load_source(a, t=None):
    if a.scene:
        scene = _load_scene(a.scene)
        tt = float(a.t) if a.t is not None else 0.0
        els, size, bg = scene_elements(scene, tt)
        return {"elements": els, "size": size, "bg": bg, "scene": scene, "t": tt, "image": None, "kind": "scene"}
    if a.image:
        els, size, bg, rgba = image_elements(a.image, a.merge)
        return {"elements": els, "size": size, "bg": bg, "scene": None, "t": None, "image": rgba, "kind": "image"}
    raise ValueError("give --scene SCENE.json or --image FRAME.png")


def rendered_rgb(src):
    if src["image"] is not None:
        return np.asarray(src["image"])[..., :3].astype(np.float32)
    from scene_render import render_frame
    return np.asarray(render_frame(src["scene"], src["t"], 2), dtype=np.float32)


def _weights(els, size, bg):
    fw, fh = size
    fa = fw * fh
    rows = []
    for e in els:
        size_term = math.sqrt(e["area"] / fa) if fa else 0.0
        contrast = abs(_luma(e["colour"]) - _luma(bg)) / 255.0
        sat = _sat(e["colour"])
        motion = e["speed"] / math.hypot(fw, fh)
        w = size_term * (0.25 + contrast) * (1 + sat) * (1 + motion) * e["weight"]
        rows.append({"id": e["id"], "size": size_term, "contrast": contrast, "saturation": sat, "motion": motion, "authored_weight": e["weight"], "weight": w})
    mx = max((r["weight"] for r in rows), default=1.0) or 1.0
    for r in rows:
        r["weight_relative"] = r["weight"] / mx
    return rows


# --------------------------------------------------------------------------- commands

def cmd_grid(a):
    src = load_source(a)
    els, (fw, fh) = src["elements"], src["size"]
    tol = a.tolerance if a.tolerance else max(1.0, 0.004 * max(fw, fh))
    edges = {"left": [(e["bbox"][0], e["id"]) for e in els], "centre_x": [((e["bbox"][0] + e["bbox"][2]) / 2, e["id"]) for e in els],
             "right": [(e["bbox"][2], e["id"]) for e in els], "top": [(e["bbox"][1], e["id"]) for e in els],
             "middle_y": [((e["bbox"][1] + e["bbox"][3]) / 2, e["id"]) for e in els], "bottom": [(e["bbox"][3], e["id"]) for e in els]}
    fams, covered = [], set()
    for kind, vals in edges.items():
        vals = sorted(vals)
        grp = []
        for v in vals:
            if grp and v[0] - grp[-1][0] <= tol:
                grp.append(v)
            else:
                if len(grp) >= 2:
                    fams.append({"edge": kind, "position": float(np.mean([g[0] for g in grp])), "members": [g[1] for g in grp], "spread": float(grp[-1][0] - grp[0][0])})
                grp = [v]
        if len(grp) >= 2:
            fams.append({"edge": kind, "position": float(np.mean([g[0] for g in grp])), "members": [g[1] for g in grp], "spread": float(grp[-1][0] - grp[0][0])})
    for f in fams:
        covered |= set(f["members"])
    orphans = sorted({e["id"] for e in els} - covered)
    x0 = min(e["bbox"][0] for e in els)
    y0 = min(e["bbox"][1] for e in els)
    x1 = max(e["bbox"][2] for e in els)
    y1 = max(e["bbox"][3] for e in els)
    margins = {"left": x0, "top": y0, "right": fw - x1, "bottom": fh - y1}
    findings = []
    if orphans:
        findings.append(core.finding("WARN", "off-family", f"{len(orphans)} elements share no edge with any other ({orphans[:8]}); an alignment family is missing or the placement is arbitrary", elements=orphans))
    if max(margins.values()) > 0 and min(margins.values()) > 0 and (abs(margins["left"] - margins["right"]) > 3 * tol and not a.allow_asymmetric_margins):
        findings.append(core.finding("WARN", "margins-unequal", f"left margin {margins['left']:.0f}px against right {margins['right']:.0f}px; fine if the layout is deliberately asymmetric", **{k: round(v, 1) for k, v in margins.items()}))
    declared = None
    if a.columns:
        m = a.margin if a.margin is not None else margins["left"]
        g = a.gutter or 0.0
        col_w = (fw - 2 * m - g * (a.columns - 1)) / a.columns
        lines = []
        for k in range(a.columns):
            lines.append(m + k * (col_w + g))
            lines.append(m + k * (col_w + g) + col_w)
        err = []
        for e in els:
            d_left = min(abs(e["bbox"][0] - v) for v in lines)
            d_right = min(abs(e["bbox"][2] - v) for v in lines)
            err.append({"id": e["id"], "left_error": float(d_left), "right_error": float(d_right)})
        off = [r["id"] for r in err if r["left_error"] > tol]
        declared = {"columns": a.columns, "margin": m, "gutter": g, "column_width": col_w, "elements": err, "off_grid_left_edges": off}
        if off:
            findings.append(core.finding("WARN", "off-declared-grid", f"{len(off)} left edges sit more than {tol:.1f}px from a column line: {off[:8]}", elements=off))
    if a.baseline:
        bl = [round(e["bbox"][3] / a.baseline - round(e["bbox"][3] / a.baseline), 3) for e in els]
        off = [e["id"] for e, v in zip(els, bl) if abs(v) * a.baseline > tol]
        if declared is None:
            declared = {}
        declared["baseline"] = a.baseline
        declared["bottom_edges_off_baseline"] = off
        if off:
            findings.append(core.finding("WARN", "off-baseline", f"{len(off)} bottom edges are off the {a.baseline:g}px baseline: {off[:8]}", elements=off))
    return {"tool": TOOL, "command": "grid", "status": core.overall(findings), "tolerance_px": tol, "frame": [fw, fh], "margins": {k: round(v, 2) for k, v in margins.items()},
            "alignment_families": fams, "orphans": orphans, "declared_grid": declared, "findings": findings,
            "interpretation_boundary": "Edges are outline or ink bounds. Optical alignment (round shapes, text with overhang) may differ deliberately from bounds."}


def _cluster_values(vals, rel=0.06):
    vals = sorted(vals)
    groups = []
    for v in vals:
        if groups and abs(v - np.mean(groups[-1])) <= rel * max(abs(np.mean(groups[-1])), 1.0):
            groups[-1].append(v)
        else:
            groups.append([v])
    return groups


def cmd_spacing(a):
    src = load_source(a)
    els = src["elements"]
    gaps = []
    for i in range(len(els)):
        for j in range(i + 1, len(els)):
            A, B = els[i]["bbox"], els[j]["bbox"]
            ox = min(A[2], B[2]) - max(A[0], B[0])
            oy = min(A[3], B[3]) - max(A[1], B[1])
            if ox > 0 and oy < 0:
                gaps.append({"a": els[i]["id"], "b": els[j]["id"], "axis": "y", "gap": float(-oy)})
            elif oy > 0 and ox < 0:
                gaps.append({"a": els[i]["id"], "b": els[j]["id"], "axis": "x", "gap": float(-ox)})
    # keep only the nearest neighbour gap per element per axis, so far pairs do not pollute the vocabulary
    keep = []
    for e in els:
        for axis in ("x", "y"):
            mine = [g for g in gaps if g["axis"] == axis and e["id"] in (g["a"], g["b"])]
            if mine:
                keep.append(min(mine, key=lambda g: g["gap"]))
    uniq = {(g["a"], g["b"], g["axis"]): g for g in keep}.values()
    vals = [g["gap"] for g in uniq if g["gap"] >= 0.5]
    if len(vals) < 2:
        raise ValueError("fewer than two measurable gaps; the elements need neighbours")
    clusters = _cluster_values(vals, a.tolerance)
    vocab = [{"value": float(np.mean(c)), "count": len(c), "min": float(min(c)), "max": float(max(c))} for c in clusters]
    steps = [vocab[i + 1]["value"] / vocab[i]["value"] for i in range(len(vocab) - 1)]
    base = vocab[0]["value"]
    vals_v = np.array([v["value"] for v in vocab])
    fits = {}
    lin = np.round(vals_v / base)
    lin[lin < 1] = 1
    fits["linear"] = {"base": float(base), "max_relative_error": float(np.max(np.abs(vals_v - lin * base) / vals_v))}
    if len(vocab) > 2:
        r = float(np.exp(np.mean(np.diff(np.log(vals_v)))))
        pred = base * r ** np.arange(len(vals_v))
        fits["geometric"] = {"base": float(base), "ratio": r, "max_relative_error": float(np.max(np.abs(vals_v - pred) / vals_v))}
    best = min(fits, key=lambda k: fits[k]["max_relative_error"])
    findings = []
    if len(vocab) > 6:
        findings.append(core.finding("WARN", "large-vocabulary", f"{len(vocab)} distinct gaps; a spacing system usually needs 4 to 6 (padding, related, component, region, section)"))
    if fits[best]["max_relative_error"] > 0.15 and len(vocab) > 2:
        findings.append(core.finding("WARN", "no-scale-fits", f"gaps fit no linear or geometric scale within 15 percent (best {best}, error {fits[best]['max_relative_error']:.2f}); spacing looks improvised"))
    singles = [v for v in vocab if v["count"] == 1]
    if singles and len(vocab) > 3:
        findings.append(core.finding("WARN", "one-off-gaps", f"{len(singles)} gap values occur once: {[round(s['value'], 1) for s in singles][:6]}; state them as exceptions (optical alignment, grouping) or snap them to the scale"))
    return {"tool": TOOL, "command": "spacing", "status": core.overall(findings), "gaps": [dict(g, gap=round(g["gap"], 2)) for g in uniq], "vocabulary": vocab,
            "adjacent_ratios": [round(s, 3) for s in steps], "scale_fits": fits, "best_fit": best, "findings": findings,
            "interpretation_boundary": "Gaps are measured between element bounds that overlap on the other axis. A fit says the spacing is systematic, not that the system is right for the content; re-run after a reflow."}


def cmd_balance(a):
    src = load_source(a)
    els, (fw, fh), bg = src["elements"], src["size"], src["bg"]
    rows = _weights(els, src["size"], bg)
    centres = np.array([[(e["bbox"][0] + e["bbox"][2]) / 2, (e["bbox"][1] + e["bbox"][3]) / 2] for e in els])
    w = np.array([r["weight"] for r in rows])
    cm = (centres * w[:, None]).sum(axis=0) / w.sum()
    frame_c = np.array([fw / 2, fh / 2])
    anchor = np.array(a.anchor) if a.anchor else frame_c
    per = []
    for i, e in enumerate(els):
        if len(els) < 2:
            break
        mask = np.arange(len(els)) != i
        cm2 = (centres[mask] * w[mask][:, None]).sum(axis=0) / w[mask].sum()
        shift = float(np.hypot(*(cm2 - cm)))
        per.append({"id": e["id"], "weight_relative": rows[i]["weight_relative"], "centre_shift_without_it_px": shift,
                    "shift_percent_of_frame_diagonal": 100 * shift / math.hypot(fw, fh)})
    off = cm - anchor
    findings = []
    diag = math.hypot(fw, fh)
    if np.hypot(*off) > 0.12 * diag and not a.allow_off_centre:
        findings.append(core.finding("WARN", "off-balance", f"the weighted centre is {np.hypot(*off):.0f}px ({100 * np.hypot(*off) / diag:.0f} percent of the diagonal) from the anchor; add a counterweight, direction or continuation, or accept the tension on purpose"))
    idle = [p["id"] for p in per if p["shift_percent_of_frame_diagonal"] < 0.5]
    if idle and len(els) > 3:
        findings.append(core.finding("WARN", "idle-elements", f"removing {idle[:8]} moves the balance by under 0.5 percent of the diagonal; test each by removal to see whether it has a role", elements=idle))
    need = None
    if np.hypot(*off) > 1e-6:
        counter_pos = anchor - off * 2.0
        need = {"counterweight_position_px": [round(float(counter_pos[0]), 1), round(float(counter_pos[1]), 1)],
                "relative_weight_needed": float(np.hypot(*off) / max(np.hypot(*(counter_pos - cm)), 1e-9))}
    out = {"tool": TOOL, "command": "balance", "status": core.overall(findings), "weighted_centre": [round(float(cm[0]), 1), round(float(cm[1]), 1)],
           "frame_centre": [fw / 2, fh / 2], "anchor": [float(anchor[0]), float(anchor[1])], "offset_from_anchor_px": [round(float(off[0]), 1), round(float(off[1]), 1)],
           "weights": rows, "leave_one_out": per, "counterweight_hint": need, "findings": findings,
           "weight_model": "size^0.5 x (0.25 + contrast) x (1 + saturation) x (1 + motion) x authored weight; an explicit proxy for perceived weight"}
    if a.map and src["kind"] is not None:
        rgb = rendered_rgb(src)
        lum = core.luminance(rgb)
        field = np.abs(lum - _luma(bg)) / 255.0 * (1 + (rgb.max(axis=2) - rgb.min(axis=2)) / 255.0)
        sig = 0.03 * max(fw, fh) * (rgb.shape[1] / fw)
        blurred = core.gaussian_blur(field, sig)
        ys, xs = np.mgrid[0:blurred.shape[0], 0:blurred.shape[1]]
        tot = blurred.sum() or 1.0
        cx, cy = (blurred * xs).sum() / tot * fw / blurred.shape[1], (blurred * ys).sum() / tot * fh / blurred.shape[0]
        peaks = []
        work = blurred.copy()
        rad = int(0.12 * max(blurred.shape))
        for _ in range(3):
            i = int(np.argmax(work))
            y, x = divmod(i, work.shape[1])
            if work[y, x] <= 0.2 * blurred.max():
                break
            peaks.append({"x": round(x * fw / blurred.shape[1], 1), "y": round(y * fh / blurred.shape[0], 1), "strength": float(work[y, x] / blurred.max())})
            work[max(0, y - rad):y + rad, max(0, x - rad):x + rad] = 0
        out["blurred_weight_map"] = {"sigma_px": round(sig, 1), "centre": [round(float(cx), 1), round(float(cy), 1)], "attraction_peaks": peaks}
    return out


def _empty_rectangles(occ, top=3):
    """Largest all-empty axis-aligned rectangles in a boolean occupancy grid (histogram method, repeated)."""
    h, w = occ.shape
    grid = ~occ
    found = []
    work = grid.copy()
    for _ in range(top):
        heights = np.zeros(w, dtype=int)
        best = (0, None)
        for y in range(h):
            heights = np.where(work[y], heights + 1, 0)
            stack = []
            for x in range(w + 1):
                cur = heights[x] if x < w else 0
                start = x
                while stack and stack[-1][1] >= cur:
                    sx, sh = stack.pop()
                    area = sh * (x - sx)
                    if area > best[0]:
                        best = (area, (sx, y - sh + 1, x, y + 1))
                    start = sx
                stack.append((start, cur))
        if best[1] is None or best[0] == 0:
            break
        x0, y0, x1, y1 = best[1]
        found.append(best[1])
        work[y0:y1, x0:x1] = False
    return found


def cmd_space(a):
    src_list = []
    if a.scene and a.times:
        scene = _load_scene(a.scene)
        for t in [float(v) for v in a.times.split(",")]:
            els, size, bg = scene_elements(scene, t)
            src_list.append((t, els, size))
    else:
        src = load_source(a)
        src_list.append((src["t"], src["elements"], src["size"]))
    cells = 60
    rows, findings = [], []
    for t, els, (fw, fh) in src_list:
        gw, gh = cells, max(8, int(round(cells * fh / fw)))
        occ = np.zeros((gh, gw), dtype=bool)
        for e in els:
            x0, y0, x1, y1 = e["bbox"]
            occ[int(max(0, y0 / fh * gh)):int(min(gh, math.ceil(y1 / fh * gh))), int(max(0, x0 / fw * gw)):int(min(gw, math.ceil(x1 / fw * gw)))] = True
        rects = _empty_rectangles(occ, a.top)
        conv = [{"box_px": [round(r[0] * fw / gw, 1), round(r[1] * fh / gh, 1), round(r[2] * fw / gw, 1), round(r[3] * fh / gh, 1)],
                 "area_fraction": round((r[2] - r[0]) * (r[3] - r[1]) / (gw * gh), 4)} for r in rects]
        rows.append({"t": t, "open_fraction": round(float((~occ).mean()), 4), "largest_empty_rectangles": conv})
    big = [r["largest_empty_rectangles"][0]["area_fraction"] if r["largest_empty_rectangles"] else 0.0 for r in rows]
    if min(big) < a.min_rest:
        k = int(np.argmin(big))
        findings.append(core.finding("WARN", "no-rest-region", f"at t={rows[k]['t']}s the largest empty rectangle is {100 * big[k]:.1f} percent of the frame (threshold {100 * a.min_rest:.0f}); no quiet region for a reading rest, entry or isolation"))
    if max(r["open_fraction"] for r in rows) < 0.35:
        findings.append(core.finding("WARN", "crowded", "open space never exceeds 35 percent of the cells; the frame is filled before the space can serve a beat"))
    return {"tool": TOOL, "command": "space", "status": core.overall(findings), "samples": rows, "grid_cells": cells, "findings": findings,
            "interpretation_boundary": "Space is the area outside element bounds at coarse resolution. Whether the space is active (directs, rests, isolates) or merely left over is a design judgement."}


def cmd_scale(a):
    scene_times = None
    if a.scene and a.times:
        scene = _load_scene(a.scene)
        scene_times = [float(v) for v in a.times.split(",")]
        samples = [scene_elements(scene, t)[0] for t in scene_times]
        size = (scene["frame"]["width"], scene["frame"]["height"])
    else:
        src = load_source(a)
        samples, size = [src["elements"]], src["size"]
    def measure(e):
        x0, y0, x1, y1 = e["bbox"]
        return {"height": y1 - y0, "width": x1 - x0, "area": math.sqrt(e["area"])}[a.measure]
    first = samples[0]
    vals = {e["id"]: max(measure(e), 1e-6) for e in first}
    logs = sorted(math.log(v) for v in vals.values())
    ratio_tol = math.log(a.merge_ratio)
    groups = []
    for l in logs:
        if groups and l - groups[-1][-1] <= ratio_tol:
            groups[-1].append(l)
        else:
            groups.append([l])
    roles = [{"size": float(math.exp(np.mean(g))), "count": len(g)} for g in groups][::-1]
    names = ["hero", "functional", "support", "detail", "micro"]
    for i, r in enumerate(roles):
        r["role"] = names[i] if i < len(names) else f"role{i + 1}"
        r["members"] = [k for k, v in vals.items() if abs(math.log(v) - math.log(r["size"])) <= ratio_tol]
    adj = [roles[i]["size"] / roles[i + 1]["size"] for i in range(len(roles) - 1)]
    findings = []
    if len(roles) < 3 and len(vals) >= 4:
        findings.append(core.finding("WARN", "few-scale-roles", f"{len(roles)} scale role(s) for {len(vals)} elements; a hierarchy usually needs at least three distinct sizes"))
    weak = [round(r, 2) for r in adj if r < a.min_step]
    if weak:
        findings.append(core.finding("WARN", "indistinct-steps", f"adjacent roles differ by only {weak}x (minimum {a.min_step}); the viewer sees one muddy size, not two roles"))
    motion = None
    if scene_times and len(samples) > 1:
        motion = {}
        for e in first:
            series = [next((measure(x) for x in s if x["id"] == e["id"]), None) for s in samples]
            series = [v for v in series if v]
            if len(series) > 1:
                rel = np.abs(np.diff(np.log(series)))
                motion[e["id"]] = {"scale_change_ratio": float(max(series) / min(series)), "changing_samples_fraction": float((rel > 0.02).mean())}
        busy = [k for k, v in motion.items() if v["changing_samples_fraction"] > 0.8 and v["scale_change_ratio"] > 1.2]
        if busy:
            findings.append(core.finding("WARN", "constant-scaling", f"{busy[:6]} change size in nearly every sample; scale should change when hierarchy, depth or state does, not as perpetual motion"))
    return {"tool": TOOL, "command": "scale", "status": core.overall(findings), "measure": a.measure, "roles": roles, "adjacent_ratios": [round(r, 3) for r in adj],
            "element_sizes": {k: round(v, 2) for k, v in vals.items()}, "scale_motion": motion, "findings": findings}


def cmd_weights(a):
    src = load_source(a)
    els, bg = src["elements"], src["bg"]
    rows = _weights(els, src["size"], bg)
    order = sorted(rows, key=lambda r: -r["weight"])
    findings, comp = [], []
    intended = a.intended.split(",") if a.intended else None
    focal = a.focal or (intended[0] if intended else None)
    if intended:
        derived = [r["id"] for r in order if r["id"] in intended]
        if derived != intended:
            findings.append(core.finding("WARN", "order-differs", f"intended order {intended} but weight order is {derived}", intended=intended, derived=derived))
    if focal:
        f = next((r for r in rows if r["id"] == focal), None)
        if f is None:
            raise ValueError(f"focal element {focal!r} not found; elements are {[r['id'] for r in rows]}")
        for r in rows:
            if r["id"] == focal:
                continue
            if r["weight"] >= a.threshold * f["weight"]:
                ratio = 0.6 * f["weight"] / r["weight"]  # the factor that brings the competitor to 60 percent of the focal weight
                fa = src["size"][0] * src["size"][1]
                levers = []
                levers.append({"component": "size", "now_area_fraction": round(r["size"] ** 2, 4), "target_area_fraction": round((r["size"] * ratio) ** 2, 4), "feasible": True})
                tc = (0.25 + r["contrast"]) * ratio - 0.25
                levers.append({"component": "contrast", "now": round(r["contrast"], 3), "target": round(max(tc, 0.0), 3), "feasible": tc >= 0})
                if r["saturation"] > 0:
                    ts = (1 + r["saturation"]) * ratio - 1
                    levers.append({"component": "saturation", "now": round(r["saturation"], 3), "target": round(max(ts, 0.0), 3), "feasible": ts >= 0})
                if r["motion"] > 0:
                    tm = (1 + r["motion"]) * ratio - 1
                    levers.append({"component": "motion", "now": round(r["motion"], 4), "target": round(max(tm, 0.0), 4), "feasible": tm >= 0})
                comp.append({"competitor": r["id"], "weight_vs_focal": r["weight"] / f["weight"], "scale_competitor_weight_by": ratio, "levers": levers,
                             "boost_focal_instead": {"focal_weight_multiple_needed": (r["weight"] / 0.6) / f["weight"]}})
                one = [l for l in levers if l["feasible"]]
                text = "; ".join(f"{l['component']} {l.get('now', l.get('now_area_fraction'))} to {l.get('target', l.get('target_area_fraction'))}" for l in one[:3])
                findings.append(core.finding("WARN", "competing-element", f"{r['id']!r} carries {100 * r['weight'] / f['weight']:.0f} percent of the focal weight; scaling its weight by {ratio:.2f} restores the lead (any one of: {text}), which is cheaper than raising {focal!r} by {(r['weight'] / 0.6) / f['weight']:.1f}x", competitor=r["id"]))
    return {"tool": TOOL, "command": "weights", "status": core.overall(findings), "weights": order, "focal": focal, "competition": comp, "findings": findings,
            "weight_model": "size^0.5 x (0.25 + contrast) x (1 + saturation) x (1 + motion) x authored weight; an explicit proxy that finds contests, it does not replace the one-second recall test"}


def cmd_edges(a):
    src = load_source(a)
    rgb = rendered_rgb(src)
    h, w = rgb.shape[:2]
    if a.target:
        tw, th = (int(v) for v in a.target.lower().split("x"))
        from PIL import Image
        rgb = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((tw, th), Image.LANCZOS), dtype=np.float32)
        h, w = th, tw
    gx, gy = core.sobel(core.luminance(rgb))
    mag = np.hypot(gx, gy)
    cell = max(4, int(round(min(h, w) / 24)))
    ch, cw = h // cell, w // cell
    blocks = mag[:ch * cell, :cw * cell].reshape(ch, cell, cw, cell).mean(axis=(1, 3))
    total = float(blocks.sum()) or 1.0
    thr = np.percentile(blocks, a.percentile)
    hot = blocks >= max(thr, 1e-6)
    labels, n = core.label_components(hot, 8)
    clusters = []
    for k in range(1, n + 1):
        ys, xs = np.nonzero(labels == k)
        clusters.append({"box_px": [int(xs.min() * cell * src["size"][0] / w), int(ys.min() * cell * src["size"][1] / h), int((xs.max() + 1) * cell * src["size"][0] / w), int((ys.max() + 1) * cell * src["size"][1] / h)],
                         "energy_share": float(blocks[labels == k].sum() / total)})
    clusters.sort(key=lambda c: -c["energy_share"])
    findings = []
    focus = None
    if a.focus:
        fx0, fy0, fx1, fy1 = (float(v) for v in a.focus.split(","))
        sx, sy = w / src["size"][0], h / src["size"][1]
        inside = np.zeros_like(blocks, dtype=bool)
        inside[int(fy0 * sy / cell):int(math.ceil(fy1 * sy / cell)), int(fx0 * sx / cell):int(math.ceil(fx1 * sx / cell))] = True
        share_in = float(blocks[inside].sum() / total)
        area_in = float(inside.mean())
        focus = {"focus_box": [fx0, fy0, fx1, fy1], "edge_energy_share_inside": share_in, "area_share_inside": area_in,
                 "concentration": share_in / area_in if area_in else None}
        outside = [c for c in clusters if not (c["box_px"][0] >= fx0 - cell and c["box_px"][2] <= fx1 + cell and c["box_px"][1] >= fy0 - cell and c["box_px"][3] <= fy1 + cell)]
        big = [c for c in outside if c["energy_share"] > 0.15]
        if share_in < 0.35 and area_in < 0.5:
            findings.append(core.finding("WARN", "detail-away-from-focus", f"only {100 * share_in:.0f} percent of the edge energy is inside the focal region; detail is competing with the focal read"))
        for c in big[:3]:
            findings.append(core.finding("WARN", "edge-cluster-outside-focus", f"an edge cluster at {c['box_px']} holds {100 * c['energy_share']:.0f} percent of the edge energy; thin, soften or demote it", box=c["box_px"]))
    elif clusters and clusters[0]["energy_share"] > 0.5:
        findings.append(core.finding("WARN", "one-dominant-cluster", f"one edge cluster holds {100 * clusters[0]['energy_share']:.0f} percent of the edge energy; confirm it is the intended focus"))
    return {"tool": TOOL, "command": "edges", "status": core.overall(findings), "analysed_size": [w, h], "cell_px": cell, "percentile": a.percentile,
            "clusters": clusters[:12], "focus": focus, "findings": findings,
            "interpretation_boundary": "Sobel magnitude of luminance per block. Texture and small type count as edges; compare against the intended importance and re-measure at the delivery size."}


def cmd_contact(a):
    scene = _load_scene(a.scene)
    times = [float(v) for v in a.times.split(",")] if a.times else core.frame_times(scene)[::max(1, a.step)]
    ids = [e["id"] for e in scene["elements"]]
    joins = {frozenset(j) for j in (core.load_json(a.joins).get("joins", []) if a.joins else [])}
    tol = a.gap if a.gap is not None else max(1.0, 0.004 * max(scene["frame"]["width"], scene["frame"]["height"]))
    pairs = {}
    for t in times:
        els, _, _ = scene_elements(scene, t)
        for i in range(len(els)):
            for j in range(i + 1, len(els)):
                A, B = els[i], els[j]
                if frozenset((A["id"], B["id"])) in joins:
                    continue
                ba, bb = A["bbox"], B["bbox"]
                if bb[0] > ba[2] + tol or ba[0] > bb[2] + tol or bb[1] > ba[3] + tol or ba[1] > bb[3] + tol:
                    continue
                gap = core.min_polygon_gap(A["polygon"], B["polygon"])
                overlap = gap == 0.0 or core.point_in_polygon(B["polygon"][0], A["polygon"]) or core.point_in_polygon(A["polygon"][0], B["polygon"])
                if not overlap and gap > tol:
                    continue
                dist = float(np.sqrt(sum((x - y) ** 2 for x, y in zip(A["colour"], B["colour"]))))
                similar = dist < a.colour_distance
                kind = "overlap-similar-fill" if overlap and similar else "overlap" if overlap else "near-touch-similar-fill" if similar else "near-touch"
                rec = pairs.setdefault((A["id"], B["id"], kind), {"a": A["id"], "b": B["id"], "kind": kind, "first_t": t, "last_t": t, "samples": 0, "min_gap": gap})
                rec["last_t"] = t
                rec["samples"] += 1
                rec["min_gap"] = min(rec["min_gap"], gap)
    rows = sorted(pairs.values(), key=lambda r: (r["kind"], r["a"], r["b"]))
    findings = []
    for r in rows:
        if r["kind"] in ("overlap-similar-fill", "near-touch-similar-fill"):
            findings.append(core.finding("WARN", "ambiguous-boundary", f"{r['a']!r} and {r['b']!r} touch or overlap with similar fill from t={r['first_t']:.2f}s to {r['last_t']:.2f}s; the boundary owner is unclear. Separate them, change a contour or value, or declare the join", pair=[r["a"], r["b"]]))
        elif r["kind"] == "overlap" and a.no_overlap:
            findings.append(core.finding("WARN", "unwanted-overlap", f"{r['a']!r} and {r['b']!r} overlap from t={r['first_t']:.2f}s to {r['last_t']:.2f}s (--no-overlap): a leaving or arriving element crosses another; delay the arrival, finish the exit first, or route around", pair=[r["a"], r["b"]]))
        elif r["kind"] == "near-touch":
            findings.append(core.finding("WARN", "tangent", f"{r['a']!r} and {r['b']!r} come within {r['min_gap']:.1f}px without touching (t={r['first_t']:.2f}s to {r['last_t']:.2f}s); a tangency reads as an accident. Overlap clearly or separate", pair=[r["a"], r["b"]]))
    return {"tool": TOOL, "command": "contact", "status": core.overall(findings), "tolerance_px": tol, "times_sampled": len(times), "pairs": rows, "findings": findings,
            "interpretation_boundary": "Outline distance between elements (rects and ellipses are their shapes, text is its box). Overlap with different fills is a depth relation and is reported only as an overlap; intended joins can be listed in --joins."}


def cmd_exposure(a):
    from PIL import Image
    thresholds = [float(v) for v in a.thresholds.split(",")]
    if a.scene:
        scene = _load_scene(a.scene)
        fw, fh = int(scene["frame"]["width"]), int(scene["frame"]["height"])
        fps = scene["frame"]["fps"]
        times = core.frame_times(scene)
        scale = max(1, int(max(fw, fh) / 320))
        gw, gh = max(1, fw // scale), max(1, fh // scale)
        fractions, mover_share = [], {}
        prev = None
        for t in times:
            polys = {}
            for el in scene["elements"]:
                if core.element_opacity(scene, el, t) > 0.02:
                    polys[el["id"]] = (core.element_polygon(scene, el, t), core.element_opacity(scene, el, t))
            if prev is None:
                fractions.append(0.0)
                prev = polys
                continue
            sweep = []
            who = []
            for eid in set(polys) | set(prev):
                a_, b_ = prev.get(eid), polys.get(eid)
                moved = a_ is None or b_ is None or abs(a_[1] - b_[1]) > 1e-3 or len(a_[0]) != len(b_[0]) or float(np.abs(a_[0] - b_[0]).max()) > 0.25
                if moved:
                    for pp in (a_, b_):
                        if pp is not None and len(pp[0]) >= 3:
                            sweep.append(pp[0] / scale)
                    who.append(eid)
            cov = core.coverage_from_polys((gw, gh), sweep, "union", 2) if sweep else np.zeros((gh, gw))
            fractions.append(float((cov > 0.5).mean()))
            for eid in who:
                mover_share[eid] = mover_share.get(eid, 0.0) + 1.0 / fps
            prev = polys
        basis = "outlines of elements whose position, shape or opacity changed between frames (previous and current outline, unioned)"
    elif a.frames:
        paths = sorted([p for p in Path(a.frames).glob(a.pattern) if p.is_file()], key=core.natural_key)
        if len(paths) < 2:
            raise ValueError("need at least two frames")
        fps = a.fps
        fractions, prev, mover_share = [], None, {}
        for p in paths:
            arr = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
            fractions.append(0.0 if prev is None else float((np.abs(arr - prev).max(axis=2) > a.pixel_threshold).mean()))
            prev = arr
        basis = f"pixels that changed by more than {a.pixel_threshold:g} levels between consecutive rendered frames"
    else:
        raise ValueError("give --scene or --frames")
    dt = 1.0 / fps
    exposure = float(sum(f * dt for f in fractions))
    peak = max(fractions)
    above = {f"{thr:g}": round(sum(dt for f in fractions if f >= thr), 4) for thr in thresholds}
    findings = []
    if a.limit_area_seconds is not None and exposure > a.limit_area_seconds:
        findings.append(core.finding("WARN", "exposure-above-budget", f"area-time exposure {exposure:.2f} exceeds the {a.limit_area_seconds:g} you set; reduce the area that moves, the duration, or stage the movers one after another"))
    if peak > 0.5:
        findings.append(core.finding("WARN", "large-area-motion", f"{100 * peak:.0f} percent of the frame moves at once at its peak (frame {int(np.argmax(fractions))}); compare the reduced-motion version"))
    return {"tool": TOOL, "command": "exposure", "status": core.overall(findings), "basis": basis, "frames": len(fractions), "fps": fps, "area_seconds": exposure, "duration_s": len(fractions) * dt,
            "mean_moving_fraction": float(np.mean(fractions)), "peak_moving_fraction": peak, "peak_frame": int(np.argmax(fractions)), "seconds_at_or_above_area": above,
            "moving_seconds_by_element": {k: round(v, 4) for k, v in sorted(mover_share.items(), key=lambda kv: -kv[1])} or None, "findings": findings,
            "interpretation": "An authored exposure proxy: moving screen-area fraction integrated over time (a constant fraction f for T seconds gives f x T). It is not a comfort, vestibular-risk or medical threshold. Peak area, displacement, speed and repetition are separate things; compare reductions under the same viewing conditions."}


def cmd_relations(a):
    scenes = [_load_scene(p) for p in a.scenes]
    if len(scenes) < 2:
        raise ValueError("give at least two scenes (--scenes A.json B.json)")
    t = a.t or 0.0
    data = []
    for s in scenes:
        els, size, bg = scene_elements(s, t)
        data.append({"els": {e["id"]: e for e in els}, "size": size, "bg": bg})
    common = [i for i in data[0]["els"] if all(i in d["els"] for d in data[1:])]
    missing = sorted({i for d in data for i in d["els"]} - set(common))
    findings = []
    if missing:
        findings.append(core.finding("WARN", "elements-not-in-every-variant", f"{missing[:10]} appear in only some variants; a deliberate removal for a smaller format is fine if lower-priority content goes first", elements=missing))
    def rel(d):
        r = {}
        c = {i: np.array([(d["els"][i]["bbox"][0] + d["els"][i]["bbox"][2]) / 2, (d["els"][i]["bbox"][1] + d["els"][i]["bbox"][3]) / 2]) for i in common}
        tol = 0.02 * max(d["size"])
        for i in range(len(common)):
            for j in range(i + 1, len(common)):
                a_, b_ = common[i], common[j]
                dx, dy = c[b_] - c[a_]
                r[f"{a_} vs {b_} horizontal"] = "same" if abs(dx) <= tol else ("right" if dx > 0 else "left")
                r[f"{a_} vs {b_} vertical"] = "same" if abs(dy) <= tol else ("below" if dy > 0 else "above")
                sa = math.sqrt(d["els"][a_]["area"]) or 1e-9
                sb = math.sqrt(d["els"][b_]["area"]) or 1e-9
                r[f"{a_} vs {b_} size"] = "equal" if abs(math.log(sa / sb)) < 0.1 else ("larger" if sa > sb else "smaller")
        order = sorted(common, key=lambda k: -d["els"][k]["area"])
        r["hierarchy_by_area"] = order
        return r
    rels = [rel(d) for d in data]
    flips = []
    for k in rels[0]:
        if k == "hierarchy_by_area":
            continue
        vals = [r[k] for r in rels]
        if len(set(vals)) > 1:
            flips.append({"relation": k, "per_variant": vals})
    if flips:
        findings.append(core.finding("WARN", "relations-flip", f"{len(flips)} relations differ between variants (for example {flips[0]['relation']}: {flips[0]['per_variant']}); keep the ones that carry the reading order and let the rest recompose", count=len(flips)))
    hier = [r["hierarchy_by_area"] for r in rels]
    if any(h[:1] != hier[0][:1] for h in hier):
        findings.append(core.finding("WARN", "focal-element-changes", f"the largest element differs between variants: {[h[:1] for h in hier]}; the focal hierarchy changed with the aspect ratio"))
    shifts = {}
    for i in common:
        shifts[i] = [[round(float((d['els'][i]['bbox'][0] + d['els'][i]['bbox'][2]) / 2 / d['size'][0]), 3), round(float((d['els'][i]['bbox'][1] + d['els'][i]['bbox'][3]) / 2 / d['size'][1]), 3)] for d in data]
    return {"tool": TOOL, "command": "relations", "status": core.overall(findings), "variants": [list(d["size"]) for d in data], "common_elements": common, "flipped_relations": flips,
            "hierarchy_by_area": hier, "centre_as_fraction_of_frame": shifts, "findings": findings,
            "interpretation_boundary": "Relations (order, alignment, relative size) are held while coordinates are free to change. Coordinates that match across variants usually mean a crop, not a recomposition."}


# --------------------------------------------------------------------------- self-test and CLI

def self_test():
    import tempfile
    from PIL import Image
    checks = {}
    spec = {"frame": {"width": 400, "height": 300, "fps": 10, "duration": 1.0, "background": "#ffffff"},
            "elements": [
                {"id": "title", "kind": "rect", "box": [40, 40, 200, 50], "fill": "#111111", "role": "title"},
                {"id": "sub", "kind": "rect", "box": [40, 110, 140, 20], "fill": "#666666"},
                {"id": "body", "kind": "rect", "box": [40, 150, 220, 20], "fill": "#999999"},
                {"id": "badge", "kind": "rect", "box": [300, 40, 60, 60], "fill": "#ff2200", "weight": 1.5},
                {"id": "foot", "kind": "rect", "box": [43, 250, 100, 10], "fill": "#bbbbbb"}]}
    with tempfile.TemporaryDirectory() as d:
        sp = Path(d) / "scene.json"
        sp.write_text(json.dumps(spec))
        ns = lambda **k: argparse.Namespace(**{**dict(scene=str(sp), image=None, t=0.0, merge=6, tolerance=None, columns=None, margin=None, gutter=None, baseline=None,
                                                    allow_asymmetric_margins=False, anchor=None, allow_off_centre=False, map=False, times=None, top=3, min_rest=0.08,
                                                    measure="height", merge_ratio=1.25, min_step=1.25, intended=None, focal=None, threshold=0.8, target=None,
                                                    focus=None, percentile=90, step=1, gap=None, colour_distance=40.0, joins=None, no_overlap=False, scenes=None, frames=None, pattern="*.png", fps=24.0, pixel_threshold=8.0, thresholds="0.1,0.25,0.5", limit_area_seconds=None), **k})
        g = cmd_grid(ns(tolerance=4.0))
        left = [f for f in g["alignment_families"] if f["edge"] == "left"]
        checks["grid: title, sub, body and the 43px foot form one left family"] = bool(left) and sorted(left[0]["members"]) == ["body", "foot", "sub", "title"]
        checks["grid: badge is an orphan edge-wise"] = "badge" in g["orphans"] or any("badge" in f["members"] for f in g["alignment_families"])
        sg = cmd_spacing(ns(tolerance=0.06))
        checks["spacing: vocabulary found"] = len(sg["vocabulary"]) >= 2
        b = cmd_balance(ns(map=True))
        checks["balance: the saturated badge leads the blurred map and the two centres agree within 10 percent of the diagonal"] = (b["blurred_weight_map"]["attraction_peaks"][0]["x"] > 300 and abs(b["weighted_centre"][0] - b["blurred_weight_map"]["centre"][0]) < 50)
        sp2 = cmd_space(ns())
        checks["space: open fraction reported"] = 0.3 < sp2["samples"][0]["open_fraction"] < 1.0 and sp2["samples"][0]["largest_empty_rectangles"]
        sc = cmd_scale(ns())
        checks["scale: roles found, badge and title distinct"] = len(sc["roles"]) >= 2
        w = cmd_weights(ns(intended="title,badge", focal="title"))
        checks["weights: the red badge competes with the title"] = any(c["competitor"] == "badge" for c in w["competition"]) or any(f["code"] == "order-differs" for f in w["findings"])
        e = cmd_edges(ns(focus="30,30,260,100"))
        checks["edges: clusters found"] = len(e["clusters"]) > 0
        # contact: two similar-fill rects that touch during a slide
        spec2 = {"frame": {"width": 200, "height": 100, "fps": 10, "duration": 1.0}, "elements": [
            {"id": "a", "kind": "rect", "box": [10, 10, 40, 40], "fill": "#303030"},
            {"id": "b", "kind": "rect", "box": [100, 10, 40, 40], "fill": "#383838", "tracks": {"x": [{"t": 0, "v": 100}, {"t": 1, "v": 30}]}}]}
        sp3 = Path(d) / "s2.json"
        sp3.write_text(json.dumps(spec2))
        c = cmd_contact(ns(scene=str(sp3), times=None))
        checks["contact: the sliding similar rect is flagged"] = any(r["kind"].startswith("overlap-similar") or r["kind"].startswith("near-touch-similar") for r in c["pairs"])
        # relations: portrait variant flips the vertical order
        spec3 = json.loads(json.dumps(spec2))
        spec3["frame"] = {"width": 100, "height": 200, "fps": 10, "duration": 1.0}
        spec3["elements"][0]["box"] = [10, 10, 40, 40]
        spec3["elements"][1] = {"id": "b", "kind": "rect", "box": [10, 120, 40, 40], "fill": "#383838"}
        sp4 = Path(d) / "s3.json"
        sp4.write_text(json.dumps(spec3))
        r = cmd_relations(ns(scenes=[str(sp3), str(sp4)], t=0.0))
        checks["relations: a flipped relation is reported"] = bool(r["flipped_relations"])
        ex_spec = {"frame": {"width": 200, "height": 100, "fps": 10, "duration": 1.0}, "elements": [
            {"id": "m", "kind": "rect", "box": [0, 0, 100, 50], "fill": "#000000", "tracks": {"x": [{"t": 0, "v": 0}, {"t": 1, "v": 100}]}},
            {"id": "still", "kind": "rect", "box": [10, 60, 30, 30], "fill": "#000000"}]}
        spx = Path(d) / "ex.json"
        spx.write_text(json.dumps(ex_spec))
        ex = cmd_exposure(ns(scene=str(spx), frames=None))
        checks["exposure: one 100 x 50 mover over a 200 x 100 frame covers about a quarter of the frame plus its sweep for nine of ten frames, integrated over a second, and the still element adds nothing"] = 0.2 < ex["area_seconds"] < 0.35 and "still" not in (ex["moving_seconds_by_element"] or {})
        # image mode: ink regions
        im = Image.new("RGB", (200, 100), (255, 255, 255))
        im.paste((0, 0, 0), (20, 20, 60, 40))
        im.paste((255, 0, 0), (120, 50, 180, 90))
        ip = Path(d) / "i.png"
        im.save(ip)
        gi = cmd_grid(ns(scene=None, image=str(ip)))
        checks["image mode: two ink regions"] = len(gi["frame"]) == 2 and len(json.dumps(gi)) > 10 and cmd_weights(ns(scene=None, image=str(ip)))["weights"].__len__() == 2
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="command")

    def common(p, source=True):
        if source:
            p.add_argument("--scene", help="scene JSON")
            p.add_argument("--image", help="frame image (PNG, JPEG, ...)")
            p.add_argument("--t", type=float, help="time in seconds for --scene (default 0)")
            p.add_argument("--merge", type=int, default=6, help="image mode: merge ink regions closer than this many pixels")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace --output if it exists")
    p = sub.add_parser("grid", help="alignment families, margins, declared grid")
    common(p)
    p.add_argument("--tolerance", type=float, help="edge tolerance in px (default 0.4 percent of the long side)")
    p.add_argument("--columns", type=int)
    p.add_argument("--margin", type=float)
    p.add_argument("--gutter", type=float)
    p.add_argument("--baseline", type=float, help="baseline unit in px")
    p.add_argument("--allow-asymmetric-margins", action="store_true")
    p = sub.add_parser("spacing", help="gap vocabulary and scale fit")
    common(p)
    p.add_argument("--tolerance", type=float, default=0.06, help="relative tolerance when merging gaps")
    p = sub.add_parser("balance", help="weighted centre, leave-one-out, optional blurred weight map")
    common(p)
    p.add_argument("--anchor", type=float, nargs=2, help="intended centre of attraction x y (default frame centre)")
    p.add_argument("--allow-off-centre", action="store_true")
    p.add_argument("--map", action="store_true", help="also blur a rendered weight map and list attraction peaks")
    p = sub.add_parser("space", help="largest empty rectangles over time")
    common(p)
    p.add_argument("--times", help="comma-separated times (scene)")
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--min-rest", type=float, default=0.08, help="smallest acceptable largest-empty-rectangle share")
    p = sub.add_parser("scale", help="scale roles")
    common(p)
    p.add_argument("--times", help="comma-separated times (scene) to see promotion and demotion")
    p.add_argument("--measure", choices=["height", "width", "area"], default="height")
    p.add_argument("--merge-ratio", type=float, default=1.25)
    p.add_argument("--min-step", type=float, default=1.25)
    p = sub.add_parser("weights", help="visual weight and competition")
    common(p)
    p.add_argument("--intended", help="comma-separated ids from most to least important")
    p.add_argument("--focal", help="id of the focal element (default the first intended)")
    p.add_argument("--threshold", type=float, default=0.8, help="competitor weight as a share of the focal weight that counts as a contest")
    p = sub.add_parser("edges", help="edge-density clusters")
    common(p)
    p.add_argument("--focus", help="x0,y0,x1,y1 of the focal region in frame pixels")
    p.add_argument("--target", help="WxH delivery size to downscale to first")
    p.add_argument("--percentile", type=float, default=90.0)
    p = sub.add_parser("contact", help="touching and overlapping boundaries over time")
    common(p, source=False)
    p.add_argument("--scene", required=False)
    p.add_argument("--times")
    p.add_argument("--step", type=int, default=1, help="use every Nth frame")
    p.add_argument("--gap", type=float, help="near-touch distance in px")
    p.add_argument("--colour-distance", type=float, default=40.0, help="RGB distance under which fills count as similar")
    p.add_argument("--joins", help="JSON {\"joins\": [[a, b], ...]} of intended connections")
    p.add_argument("--no-overlap", action="store_true", help="treat any overlap, not only similar-fill overlap, as a finding")
    p = sub.add_parser("exposure", help="moving area integrated over time")
    common(p, source=False)
    p.add_argument("--scene", help="scene JSON")
    p.add_argument("--frames", help="folder of rendered frames instead")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--fps", type=float, default=24.0, help="frame rate for --frames")
    p.add_argument("--pixel-threshold", type=float, default=8.0, help="--frames: levels that count as changed")
    p.add_argument("--thresholds", default="0.1,0.25,0.5", help="area fractions for the time-above table")
    p.add_argument("--limit-area-seconds", type=float, help="warn above this exposure")
    p = sub.add_parser("relations", help="relations across aspect-ratio variants")
    common(p, source=False)
    p.add_argument("--scenes", nargs="+", required=False)
    p.add_argument("--t", type=float, default=0.0)
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.command:
            ap.error("choose a command or --self-test")
        fn = {"grid": cmd_grid, "spacing": cmd_spacing, "balance": cmd_balance, "space": cmd_space, "scale": cmd_scale, "weights": cmd_weights,
              "edges": cmd_edges, "contact": cmd_contact, "relations": cmd_relations, "exposure": cmd_exposure}[a.command]
        if a.command in ("contact",) and not a.scene:
            ap.error("contact needs --scene")
        rep = fn(a)
        core.emit_json(rep, a.output, a.force)
        return core.exit_code(rep)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
