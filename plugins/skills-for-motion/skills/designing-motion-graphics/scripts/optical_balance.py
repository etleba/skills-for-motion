#!/usr/bin/env python3
"""Measure and test optical balance in a family of marks, icons or letters.

Members are PNG files (alpha, or ink on a plain background), or path data given as NAME=d:M0 0 ... with --viewbox.

  family        bounding box, ink area, convex hull, fill ratios, centroid and hull-centre offsets from the box
                centre, an apparent-size proxy and the scale each member would need to match the family median,
                and whether the family contains the reference types (filled, open, round, pointed)
  alternate     two members overlaid at one position and size, at several scales and both polarities: an A/B
                strip, a flicker GIF in randomised order, and the shift and mismatch numbers behind any jump
  spaces        counters and the gaps between neighbours as coloured shapes, with their areas in order
  polarity      dark-on-light against light-on-dark under a stated irradiation model: apparent weight change and
                counters that close
  grid          a randomised, unlabelled sheet of the family (optionally mirrored or rotated) with a key
  aggregate     repeated judgements of that sheet reduced to outliers that more than one judgement agrees on
  phase         vector members rasterised at their delivered sizes through sub-pixel phases: stroke width in pixels,
                the swing in edge sharpness as the feature crosses the pixel grid, and a magnified strip
  threshold-plan  paired stimuli for a detection threshold (size, offset or weight) and the trial key
  threshold-fit   a 2AFC psychometric fit of the responses: proportion correct per level, the 75 percent
                threshold and a bootstrap interval

Numbers locate suspects for a person to look at, at the delivered size; they do not set the correction. The
apparent-size, irradiation and threshold models are stated in each report. Exit 0 for PASS or WARN, 1 for FAIL,
2 for invalid input. Image outputs go to --out-dir and are never replaced without --force.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "optical_balance"


# --------------------------------------------------------------------------- members

def load_members(a):
    members = []
    n = a.size
    if a.members:
        for p in a.members:
            if "=" in p and ":" in p.split("=", 1)[1][:3]:
                name, spec = p.split("=", 1)
                members.append((name, spec))
            else:
                members.append((Path(p).stem, p))
    if getattr(a, "dir", None):
        for p in sorted(Path(a.dir).glob("*.png"), key=core.natural_key):
            members.append((p.stem, str(p)))
    if len(members) < 1:
        raise ValueError("give --members (PNG files or NAME=d:... shapes) or --dir")
    out = []
    shapes = [(nm, s) for nm, s in members if s.startswith("d:")]
    if shapes:
        subs_all = {nm: core.parse_path(s[2:]) for nm, s in shapes}
        pts = np.vstack([core.flatten_subpath(sp, 0.05) for subs in subs_all.values() for sp in subs])
        if a.viewbox:
            vb = [float(v) for v in a.viewbox.split(",")]
        else:
            x0, y0, x1, y1 = core.bbox(pts)
            side = max(x1 - x0, y1 - y0) * 1.2
            vb = [(x0 + x1) / 2 - side / 2, (y0 + y1) / 2 - side / 2, side, side]
        k = n / max(vb[2], vb[3])
    for nm, s in members:
        if s.startswith("d:"):
            polys = [(core.flatten_subpath(sp, 0.05) - np.array(vb[:2])) * k for sp in subs_all[nm]]
            cov = core.coverage_from_polys((n, n), polys, a.fill_rule, 4)
        else:
            rgba = core.load_rgba(s)
            if rgba.size != (n, n):
                from PIL import Image
                rgba = rgba.resize((n, n), Image.LANCZOS)
            arr = np.asarray(rgba, dtype=np.float32)
            if arr[..., 3].min() < 250:
                cov = arr[..., 3] / 255.0
            else:
                lum = core.luminance(arr[..., :3])
                border = np.concatenate([lum[0], lum[-1], lum[:, 0], lum[:, -1]])
                bgl = float(np.median(border))
                d = np.abs(lum - bgl)
                cov = np.clip(d / max(float(d.max()), 1.0), 0, 1)
        out.append({"name": nm, "mask": cov.astype(np.float32)})
    return out


def _stats(mask):
    h, w = mask.shape
    ink = mask > 0.5
    if not ink.any():
        return None
    ys, xs = np.nonzero(ink)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    area = float(mask.sum())
    edge = ink & ~(np.pad(ink, 1)[1:-1, :-2] & np.pad(ink, 1)[1:-1, 2:] & np.pad(ink, 1)[:-2, 1:-1] & np.pad(ink, 1)[2:, 1:-1])
    ey, ex = np.nonzero(edge)
    hull = core.convex_hull(np.column_stack([ex + 0.5, ey + 0.5]))
    hull_area = abs(core.signed_area(hull)) if len(hull) >= 3 else area
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = float((mask * (xx + 0.5)).sum() / area), float((mask * (yy + 0.5)).sum() / area)
    bx, by = (x0 + x1) / 2, (y0 + y1) / 2
    hc = core.polygon_centroid(hull) if len(hull) >= 3 else np.array([bx, by])
    bw, bh = float(x1 - x0), float(y1 - y0)
    per = float(edge.sum())
    return {"bbox": [int(x0), int(y0), int(x1), int(y1)], "box_w": bw, "box_h": bh, "ink_area": area, "hull_area": float(hull_area),
            "fill_ratio_of_box": area / (bw * bh), "fill_ratio_of_hull": area / hull_area if hull_area else 1.0,
            "centroid": [cx, cy], "box_centre": [bx, by], "hull_centre": [float(hc[0]), float(hc[1])],
            "centroid_offset_percent_of_box": [100 * (cx - bx) / bw, 100 * (cy - by) / bh],
            "hull_offset_percent_of_box": [100 * (float(hc[0]) - bx) / bw, 100 * (float(hc[1]) - by) / bh],
            "circularity": 4 * math.pi * area / (per ** 2) if per else 0.0, "visual_size": math.sqrt(0.5 * hull_area + 0.5 * area)}


def cmd_family(a):
    mem = load_members(a)
    rows = []
    for m in mem:
        s = _stats(m["mask"])
        if s is None:
            raise ValueError(f"{m['name']}: no ink found")
        s["name"] = m["name"]
        rows.append(s)
    sizes = np.array([r["visual_size"] for r in rows])
    med = float(np.median(sizes))
    findings = []
    for r in rows:
        r["scale_to_family_median"] = med / r["visual_size"]
        if abs(math.log(r["scale_to_family_median"])) > a.size_tolerance:
            findings.append(core.finding("WARN", "size-outlier", f"{r['name']}: apparent size is {100 * (r['visual_size'] / med - 1):+.1f} percent of the family median (proxy); compare at delivered size before correcting", member=r["name"]))
        off = max(abs(v) for v in r["centroid_offset_percent_of_box"])
        if off > a.offset_tolerance:
            findings.append(core.finding("WARN", "centre-offset", f"{r['name']}: ink centroid is {r['centroid_offset_percent_of_box'][0]:+.1f} percent, {r['centroid_offset_percent_of_box'][1]:+.1f} percent from the box centre; the box-centred mark may look off-centre", member=r["name"]))
    kinds = {"filled": [r["name"] for r in rows if r["fill_ratio_of_box"] > 0.7], "open": [r["name"] for r in rows if r["fill_ratio_of_hull"] < 0.6],
             "round": [r["name"] for r in rows if r["circularity"] > 0.7 and 0.9 < r["box_w"] / r["box_h"] < 1.1], "pointed": [r["name"] for r in rows if r["fill_ratio_of_box"] < 0.6 and r["fill_ratio_of_hull"] > 0.85]}
    missing = [k for k, v in kinds.items() if not v]
    if len(rows) >= 3 and missing:
        findings.append(core.finding("WARN", "reference-types-missing", f"the family has no {missing} member; calibrate against references that span filled, open, round and pointed forms, not one square"))
    for r in rows:
        r.pop("bbox", None)
    return {"tool": TOOL, "command": "family", "status": core.overall(findings), "members": rows, "family_median_visual_size": med, "reference_types": kinds,
            "findings": findings,
            "model": "visual_size = sqrt(0.5 x convex-hull area + 0.5 x ink area). Perceived size has been found to follow hull properties more than box size, with only a modest gain from any formula; this is a guide to locate outliers, and a person compares them at delivered size"}


# --------------------------------------------------------------------------- alternate

def _place(mask, align, canvas):
    s = _stats(mask)
    shifted = np.zeros_like(mask)
    if align == "none":
        return mask
    cx, cy = (s["box_centre"] if align == "bbox" else s["centroid"])
    dx, dy = int(round(canvas / 2 - cx)), int(round(canvas / 2 - cy))
    ys, xs = np.nonzero(mask > 0)
    ny, nx = ys + dy, xs + dx
    ok = (ny >= 0) & (ny < canvas) & (nx >= 0) & (nx < canvas)
    shifted[ny[ok], nx[ok]] = mask[ys[ok], xs[ok]]
    return shifted


def _scaled(mask, factor):
    from PIL import Image
    n = mask.shape[0]
    m = n * factor
    im = Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8)).resize((max(1, int(round(m))),) * 2, Image.LANCZOS)
    out = np.zeros_like(mask)
    sm = np.asarray(im, dtype=np.float32) / 255.0
    k = sm.shape[0]
    o = (n - k) // 2
    if k <= n:
        out[o:o + k, o:o + k] = sm
    else:
        c = (k - n) // 2
        out = sm[c:c + n, c:c + n]
    return out


def _to_image(mask, polarity="dark"):
    from PIL import Image
    v = (1 - mask) if polarity == "dark" else mask
    return Image.fromarray((np.clip(v, 0, 1) * 255).astype(np.uint8)).convert("RGB")


def cmd_alternate(a):
    mem = load_members(a)
    if len(mem) != 2:
        raise ValueError("alternate compares exactly two members")
    A, B = mem
    scales = [float(v) for v in a.scales.split(",")]
    rng = random.Random(a.seed)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    n = a.size
    pa, pb = _place(A["mask"], a.align, n), _place(B["mask"], a.align, n)
    sa, sb = _stats(pa), _stats(pb)
    xor = float(np.abs((pa > 0.5).astype(int) - (pb > 0.5).astype(int)).sum() / max((pa > 0.5).sum(), 1))
    rep = {"aligned_by": a.align, "centroid_shift_px": [sb["centroid"][0] - sa["centroid"][0], sb["centroid"][1] - sa["centroid"][1]],
           "box_centre_shift_px": [sb["box_centre"][0] - sa["box_centre"][0], sb["box_centre"][1] - sa["box_centre"][1]],
           "ink_area_ratio_b_to_a": sb["ink_area"] / sa["ink_area"], "visual_size_ratio_b_to_a": sb["visual_size"] / sa["visual_size"],
           "mismatch_fraction_of_a": xor}
    frames, order = [], []
    for sc in scales:
        for pol in ("dark", "light"):
            seq = [("A", pa), ("B", pb)]
            if rng.random() < 0.5:
                seq.reverse()
            for _ in range(3):
                for lab, m in seq:
                    frames.append(_to_image(_scaled(m, sc), pol))
                    order.append((lab, sc, pol))
    strip = Image.new("RGB", (n * 2 + 10, n), (200, 200, 200))
    strip.paste(_to_image(pa), (0, 0))
    strip.paste(_to_image(pb), (n + 10, 0))
    files = [core.save_image(strip, out / "ab_strip.png", a.force)]
    gif = out / "flicker.gif"
    core._target(gif, a.force)
    frames[0].save(gif, save_all=True, append_images=frames[1:], duration=int(1000 / a.hz), loop=0)
    files.append(str(gif))
    findings = []
    if abs(rep["centroid_shift_px"][0]) > 0.02 * n or abs(rep["centroid_shift_px"][1]) > 0.02 * n:
        findings.append(core.finding("WARN", "mass-shift", f"the ink centroid jumps by {rep['centroid_shift_px'][0]:.1f}, {rep['centroid_shift_px'][1]:.1f}px between A and B on a {n}px canvas; a cut or state change between them will show it"))
    if abs(math.log(rep["visual_size_ratio_b_to_a"])) > 0.05:
        findings.append(core.finding("WARN", "size-jump", f"apparent size changes by {100 * (rep['visual_size_ratio_b_to_a'] - 1):+.1f} percent from A to B (proxy)"))
    return {"tool": TOOL, "command": "alternate", "status": core.overall(findings), **rep, "files": files, "flicker": {"hz": a.hz, "seed": a.seed, "frames": len(frames), "order_of_first_pair_per_scale_and_polarity": [o for o in order[::6]]},
            "findings": findings, "note": "Watch the GIF at the delivered size. A jump you can see is a mass, baseline or centre difference; the numbers say where to look."}


# --------------------------------------------------------------------------- spaces

def _counters(ink):
    h, w = ink.shape
    labels, n = core.label_components(~ink, 4)
    border = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))) - {0}
    out = []
    for k in range(1, n + 1):
        if k in border:
            continue
        ys, xs = np.nonzero(labels == k)
        out.append({"label": k, "area": int(len(xs)), "bbox": [int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)]})
    return out, labels


def cmd_spaces(a):
    mem = load_members(a)
    n = a.size
    findings, rows = [], []
    from PIL import Image
    overlay = np.ones((n, n * len(mem), 3), dtype=np.float32) * 255
    for i, m in enumerate(mem):
        ink = m["mask"] > 0.5
        counters, labels = _counters(ink)
        rows.append({"name": m["name"], "counters": [{"area": c["area"], "box": c["bbox"]} for c in counters], "counter_area_total": sum(c["area"] for c in counters)})
        sub = overlay[:, i * n:(i + 1) * n]
        sub[ink] = (30, 30, 30)
        for c in counters:
            sub[labels == c["label"]] = (60, 170, 160)
    gaps = []
    for i in range(len(mem) - 1):
        A, B = mem[i]["mask"] > 0.5, mem[i + 1]["mask"] > 0.5
        band = np.nonzero(A.any(axis=1) & B.any(axis=1))[0]
        if len(band) == 0:
            continue
        area = 0.0
        prof = []
        for y in band:
            ra = np.nonzero(A[y])[0].max() + 1
            lb = np.nonzero(B[y])[0].min()
            g = max(0.0, (n - ra) + lb)
            prof.append(g)
            area += g
            overlay[y, n * i + ra:n * i + n] = (240, 160, 60)
            overlay[y, n * (i + 1):n * (i + 1) + lb] = (240, 160, 60)
        gaps.append({"pair": [mem[i]["name"], mem[i + 1]["name"]], "area_px": float(area), "min_gap_px": float(min(prof)), "mean_gap_px": float(np.mean(prof)), "rows": int(len(band))})
    if gaps:
        med = float(np.median([g["area_px"] for g in gaps]))
        for g in gaps:
            g["relative_to_median"] = g["area_px"] / med if med else 1.0
            if med and abs(g["relative_to_median"] - 1) > a.gap_tolerance:
                findings.append(core.finding("WARN", "uneven-gap", f"{g['pair'][0]}-{g['pair'][1]}: open area is {100 * (g['relative_to_median'] - 1):+.0f} percent of the median gap although the minimum distance is {g['min_gap_px']:.0f}px; adjust the shape of the space, not just the distance", pair=g["pair"]))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    img = core.save_image(Image.fromarray(np.clip(overlay, 0, 255).astype(np.uint8)), out / "spaces.png", a.force)
    return {"tool": TOOL, "command": "spaces", "status": core.overall(findings), "counters": rows, "gaps_between_neighbours": gaps, "image": img, "findings": findings,
            "note": "Counters are teal, the open space between neighbours (horizontal, over the shared vertical band) is orange. Compare the sequence of orange areas, not only the narrowest distance."}


# --------------------------------------------------------------------------- polarity

def cmd_polarity(a):
    mem = load_members(a)
    n = a.size
    rows, findings = [], []
    from PIL import Image
    sigma = a.spread * n
    bias = a.bias
    panels = []
    for m in mem:
        blurred = core.gaussian_blur(m["mask"], sigma) if sigma > 0 else m["mask"]
        dark = blurred > 0.5 + bias  # dark ink on light: spread eats the ink slightly
        light = blurred > 0.5 - bias  # light ink on dark: spread swells the ink
        base = m["mask"] > 0.5
        ad, al, a0 = float(dark.sum()), float(light.sum()), float(base.sum())
        cd, _ = _counters(dark)
        cl, _ = _counters(light)
        c0, _ = _counters(base)
        closed = max(0, len(c0) - len(cl))
        row = {"name": m["name"], "ink_area": a0, "apparent_area_dark_on_light": ad, "apparent_area_light_on_dark": al, "light_over_dark_weight": al / ad if ad else None,
               "counters_at_source": len(c0), "counters_open_dark_on_light": len(cd), "counters_open_light_on_dark": len(cl),
               "counter_area_light_over_dark": (sum(c["area"] for c in cl) / max(sum(c["area"] for c in cd), 1))}
        rows.append(row)
        if row["light_over_dark_weight"] and abs(row["light_over_dark_weight"] - 1) > a.weight_tolerance:
            findings.append(core.finding("WARN", "polarity-weight", f"{m['name']}: reversed it looks {100 * (row['light_over_dark_weight'] - 1):+.0f} percent heavier under this model; compare both polarities at delivered size and build a separately adjusted reverse form if the read changes", member=m["name"]))
        if closed:
            findings.append(core.finding("WARN", "counters-close", f"{m['name']}: {closed} counter(s) close in the light-on-dark rendering; open them in the reverse form", member=m["name"]))
        panels.append((m["name"], dark, light))
    out = Path(a.out_dir) if a.out_dir else None
    image = None
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        sheet = Image.new("RGB", (n * 2 * len(panels), n), (128, 128, 128))
        for i, (nm, d, l) in enumerate(panels):
            sheet.paste(_to_image(d.astype(np.float32), "dark"), (2 * i * n, 0))
            sheet.paste(_to_image(l.astype(np.float32), "light"), ((2 * i + 1) * n, 0))
        image = core.save_image(sheet, out / "polarity.png", a.force)
    return {"tool": TOOL, "command": "polarity", "status": core.overall(findings), "members": rows, "image": image, "findings": findings,
            "model": f"apparent ink = blur(mask, sigma {a.spread:g} x size) thresholded at 0.5 plus bias {bias:g} (dark on light) or minus bias (light on dark); an irradiation proxy. Check it against the real display and background"}


# --------------------------------------------------------------------------- grid and aggregate

def _state(mask, st):
    if st == "mirror":
        return mask[:, ::-1]
    if st == "rot90":
        return np.rot90(mask)
    if st == "rot180":
        return np.rot90(mask, 2)
    return mask


def cmd_grid(a):
    mem = load_members(a)
    n = a.size
    states = ["plain"] + [s for s in (a.states.split(",") if a.states else []) if s]
    cells = [(m["name"], st, _state(m["mask"], st)) for m in mem for st in states]
    rng = random.Random(a.seed)
    rng.shuffle(cells)
    cols = a.columns or int(math.ceil(math.sqrt(len(cells))))
    rows_n = int(math.ceil(len(cells) / cols))
    from PIL import Image
    sheet = Image.new("RGB", (cols * (n + 8) + 8, rows_n * (n + 8) + 8), (255, 255, 255))
    key = {}
    for i, (nm, st, mk) in enumerate(cells):
        x, y = 8 + (i % cols) * (n + 8), 8 + (i // cols) * (n + 8)
        sheet.paste(_to_image(mk), (x, y))
        key[f"c{i + 1:02d}"] = {"member": nm, "state": st, "row": i // cols + 1, "column": i % cols + 1}
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    image = core.save_image(sheet, out / "family_grid.png", a.force)
    keyfile = core.write_text(out / "family_grid_key.json", json.dumps({"seed": a.seed, "columns": cols, "cells": key}, indent=2) + "\n", a.force)
    return {"tool": TOOL, "command": "grid", "status": "PASS", "image": image, "key": keyfile, "cells": len(cells), "note": "Cells are numbered c01.. left to right, top to bottom. Show the sheet without the key; collect repeated judgements (larger, smaller, darker, lighter, softer, sharper, higher, lower, left, right, misaligned) and run aggregate."}


def cmd_aggregate(a):
    key = core.load_json(a.key)["cells"]
    data = json.loads(Path(a.judgements).read_text(encoding="utf-8-sig"))
    trials = data["judgements"] if isinstance(data, dict) else data
    tally = {}
    for t in trials:
        c = key.get(t["cell"])
        if c is None:
            raise ValueError(f"judgement for unknown cell {t['cell']!r}")
        rec = tally.setdefault((c["member"], c["state"], t["judgement"]), {"raters": set(), "count": 0})
        rec["raters"].add(t.get("rater", "r1"))
        rec["count"] += 1
    rows = [{"member": m, "state": s, "judgement": j, "judgements": v["count"], "distinct_raters": len(v["raters"])} for (m, s, j), v in tally.items()]
    rows.sort(key=lambda r: (-r["distinct_raters"], -r["judgements"]))
    rep = [r for r in rows if r["distinct_raters"] >= a.min_raters or r["judgements"] >= a.min_repeats]
    findings = []
    for r in rep:
        findings.append(core.finding("WARN", "repeatable-outlier", f"{r['member']} ({r['state']}) was judged {r['judgement']} by {r['distinct_raters']} rater(s), {r['judgements']} time(s); correct it, then reassess the whole family", member=r["member"]))
    singles = [r for r in rows if r not in rep]
    return {"tool": TOOL, "command": "aggregate", "status": core.overall(findings), "repeatable": rep, "single_judgements": singles, "findings": findings,
            "rule": f"an outlier is repeatable when at least {a.min_raters} raters or {a.min_repeats} repeats agree; one person's isolated preference is not corrected"}


# --------------------------------------------------------------------------- threshold

def _weibull(x, alpha, beta):
    return 0.5 + 0.5 * (1 - np.exp(-(np.maximum(x, 1e-12) / alpha) ** beta))


def _fit_weibull(levels, correct, trials):
    levels = np.asarray(levels, dtype=float)
    k = np.asarray(correct, dtype=float)
    n = np.asarray(trials, dtype=float)
    best = (None, -1e18)
    for alpha in np.geomspace(levels.min() / 4, levels.max() * 3, 120):
        for beta in (1, 1.5, 2, 3, 4, 6, 8):
            p = np.clip(_weibull(levels, alpha, beta), 1e-6, 1 - 1e-6)
            ll = float((k * np.log(p) + (n - k) * np.log(1 - p)).sum())
            if ll > best[1]:
                best = ((alpha, beta), ll)
    alpha, beta = best[0]
    thr = alpha * (-math.log(1 - 0.5)) ** (1 / beta) * 1.0  # p = 0.75: 1 - exp(-(x/a)^b) = 0.5
    return float(thr), float(alpha), float(beta)


def cmd_threshold_plan(a):
    mem = load_members(a)
    m = mem[0]
    levels = [float(v) for v in a.levels.split(",")]
    rng = random.Random(a.seed)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    n = a.size
    trials = []
    base = _place(m["mask"], "bbox", n)
    for lv in levels:
        for rep in range(a.reps):
            side = rng.choice(["left", "right"])
            if a.stimulus == "size":
                varied = _scaled(base, 1 + lv)
            elif a.stimulus == "offset":
                varied = np.roll(base, int(round(lv * n)), axis=1)
            else:
                varied = core.gaussian_blur(base, max(0.1, lv * n * 0.2)) > 0.5 - lv
                varied = varied.astype(np.float32)
            left, right = (varied, base) if side == "left" else (base, varied)
            sheet = Image.new("RGB", (n * 2 + 20, n), (255, 255, 255))
            sheet.paste(_to_image(left), (0, 0))
            sheet.paste(_to_image(right), (n + 20, 0))
            tid = f"t{len(trials) + 1:03d}"
            trials.append({"trial": tid, "level": lv, "varied_side": side})
            trials[-1]["file"] = None
            trials[-1]["_img"] = sheet
    rng.shuffle(trials)
    for i, t in enumerate(trials):
        name = f"trial_{i + 1:03d}.png"
        t["order"] = i + 1
        t["file"] = core.save_image(t.pop("_img"), out / name, a.force)
    keyfile = core.write_text(out / "trials.json", json.dumps({"stimulus": a.stimulus, "member": m["name"], "levels": levels, "trials": trials}, indent=2) + "\n", a.force)
    return {"tool": TOOL, "command": "threshold-plan", "status": "PASS", "trials": len(trials), "key": keyfile,
            "procedure": "Show each trial image at the delivered size and viewing distance in the shuffled order; ask which side is larger/offset/heavier (the varied side) and record chosen_side for every trial. Then run threshold-fit."}


def cmd_threshold_fit(a):
    plan = core.load_json(a.plan)
    resp = json.loads(Path(a.responses).read_text(encoding="utf-8-sig"))
    resp = resp["responses"] if isinstance(resp, dict) else resp
    truth = {t["trial"]: t for t in plan["trials"]}
    by = {}
    for r in resp:
        t = truth.get(r["trial"])
        if t is None:
            raise ValueError(f"response for unknown trial {r['trial']!r}")
        d = by.setdefault(t["level"], [0, 0])
        d[1] += 1
        d[0] += 1 if r["chosen_side"] == t["varied_side"] else 0
    levels = sorted(by)
    if len(levels) < 3:
        raise ValueError("need responses at three or more levels")
    k = [by[l][0] for l in levels]
    n = [by[l][1] for l in levels]
    thr, alpha, beta = _fit_weibull(levels, k, n)
    rng = np.random.default_rng(a.seed)
    boots = []
    for _ in range(a.bootstrap):
        kb = [int(rng.binomial(ni, float(_weibull(np.array([l]), alpha, beta)[0]))) for l, ni in zip(levels, n)]
        boots.append(_fit_weibull(levels, kb, n)[0])
    lo, hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
    findings = []
    prop = [ki / ni for ki, ni in zip(k, n)]
    if prop[-1] < 0.9:
        findings.append(core.finding("WARN", "top-level-not-detected", f"even the largest difference ({levels[-1]:g}) was detected only {100 * prop[-1]:.0f} percent of the time; extend the levels upward before trusting the fit"))
    if prop[0] > 0.7:
        findings.append(core.finding("WARN", "bottom-level-detected", f"the smallest difference ({levels[0]:g}) was already detected {100 * prop[0]:.0f} percent of the time; extend the levels downward"))
    if sum(n) < 40:
        findings.append(core.finding("WARN", "few-trials", f"{sum(n)} trials; the interval will be wide"))
    return {"tool": TOOL, "command": "threshold-fit", "status": core.overall(findings), "levels": levels, "correct": k, "trials": n, "proportion_correct": [round(p, 3) for p in prop],
            "threshold_75": thr, "interval_95": [lo, hi], "weibull": {"alpha": alpha, "beta": beta, "guess_rate": 0.5},
            "findings": findings,
            "interpretation": "The difference detected 75 percent of the time in this stimulus, procedure and viewing condition. It is not a universal tolerance: it does not say the difference matters, or that anyone prefers one side."}



# --------------------------------------------------------------------------- phase

def cmd_phase(a):
    if not a.members or not all("=" in m and m.split("=", 1)[1].startswith("d:") for m in a.members):
        raise ValueError("phase needs --members NAME=d:PATHDATA shapes and --viewbox x,y,w,h")
    if not a.viewbox:
        raise ValueError("phase needs --viewbox x,y,w,h so the shapes keep their scale")
    vb = [float(v) for v in a.viewbox.split(",")]
    sizes = [int(v) for v in a.sizes.split(",")]
    phases = max(2, a.phases)
    rows, findings, strips = [], [], []
    from PIL import Image
    for name_spec in a.members:
        name, spec = name_spec.split("=", 1)
        subs = core.parse_path(spec[2:])
        flat = [core.flatten_subpath(sp, 0.02) for sp in subs]
        for size in sizes:
            k = size / max(vb[2], vb[3])
            polys = [(f - np.array(vb[:2])) * k for f in flat]
            per = sum(core.polyline_length(p_, True) for p_ in polys)
            area0 = sum(abs(core.signed_area(p_)) * (1 if i == 0 else 1) for i, p_ in enumerate(polys))
            mean_w = 2 * abs(sum(core.signed_area(p_) for p_ in polys)) / per if per else 0.0
            canvas = size + 2
            sharp, tiles = [], []
            for ph in range(phases):
                dx, dy = (ph / phases if a.axis in ("x", "both") else 0.0), (ph / phases if a.axis in ("y", "both") else 0.0)
                cov = core.coverage_from_polys((canvas, canvas), [p_ + np.array([1 + dx, 1 + dy]) for p_ in polys], a.fill_rule, 8)
                tot = float(cov.sum())
                sharp.append(float((cov ** 2).sum() / tot) if tot else 0.0)
                tiles.append(cov)
            mean_s = float(np.mean(sharp))
            swing = (max(sharp) - min(sharp)) / mean_s if mean_s else 0.0
            row = {"member": name, "size_px": size, "mean_stroke_width_px": round(mean_w, 3), "sharpness_by_phase": [round(x, 3) for x in sharp], "sharpness_swing": round(swing, 3)}
            rows.append(row)
            if swing > a.swing and mean_w < a.max_width:
                findings.append(core.finding("WARN", "shimmer-risk", f"{name} at {size}px: mean stroke {mean_w:.2f}px and edge sharpness swings {100 * swing:.0f} percent across sub-pixel phases; it will shimmer when it moves. Widen toward 2px, snap it to the grid at rest, lower contrast, add motion blur or slow the move", member=name, size=size))
            elif mean_w < 1.0:
                findings.append(core.finding("WARN", "sub-pixel-feature", f"{name} at {size}px: mean stroke {mean_w:.2f}px is under one pixel and can vanish", member=name, size=size))
            if a.out_dir:
                strips.append(np.concatenate([np.pad(t, 1, constant_values=0.5) for t in tiles], axis=1))
    image = None
    if a.out_dir and strips:
        out = Path(a.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        h = max(t.shape[0] for t in strips)
        z = max(1, a.zoom)
        canvas = np.ones((sum(t.shape[0] for t in strips) * z, max(t.shape[1] for t in strips) * z), dtype=np.float32)
        y = 0
        for t in strips:
            big = np.kron(1 - t, np.ones((z, z), dtype=np.float32))
            canvas[y:y + big.shape[0], :big.shape[1]] = big
            y += big.shape[0]
        image = core.save_image(Image.fromarray((np.clip(canvas, 0, 1) * 255).astype(np.uint8)), out / "phase_strip.png", a.force)
    return {"tool": TOOL, "command": "phase", "status": core.overall(findings), "results": rows, "image": image, "findings": findings,
            "model": "the member is rasterised with exact area coverage at 8 x 8 samples per pixel and shifted in equal sub-pixel steps along the axis; sharpness is the coverage-weighted mean coverage (1.0 means pixel-aligned and crisp). The swing is the spread of that value over the phases. It predicts shimmer for thin features; it does not model a codec, a filter or temporal antialiasing"}


# --------------------------------------------------------------------------- self-test and CLI

def self_test():
    import tempfile
    from PIL import Image
    checks = {}
    sq = "d:M10 10 H90 V90 H10 Z"
    circ = "d:M90 50 A40 40 0 1 1 10 50 A40 40 0 1 1 90 50 Z"
    tri = "d:M50 10 L90 90 L10 90 Z"
    ring = "d:M10 10 H90 V90 H10 Z M30 30 V70 H70 V30 Z"
    ns = lambda **k: argparse.Namespace(**{**dict(members=None, dir=None, size=256, viewbox="0,0,100,100", fill_rule="evenodd", size_tolerance=0.06, offset_tolerance=4.0,
                                                  scales="1,0.5", seed=3, align="bbox", hz=2.0, out_dir=None, force=True, gap_tolerance=0.25, spread=0.008, bias=0.08,
                                                  weight_tolerance=0.06, states="mirror", columns=None, min_raters=2, min_repeats=3, levels="0.01,0.02,0.04,0.08,0.16", reps=6,
                                                  stimulus="size", bootstrap=100), **k})
    fam = cmd_family(ns(members=[f"square={sq}", f"circle={circ}", f"tri={tri}", f"ring={ring}"]))
    byname = {m["name"]: m for m in fam["members"]}
    checks["family: a circle in the same box has less ink than the square"] = byname["circle"]["ink_area"] < 0.85 * byname["square"]["ink_area"]
    checks["family: circle needs scaling up relative to the median"] = byname["circle"]["scale_to_family_median"] > byname["square"]["scale_to_family_median"] * 0.9
    checks["family: triangle centroid sits below the box centre"] = byname["tri"]["centroid_offset_percent_of_box"][1] > 5
    checks["family: hull ratio separates the ring from the square"] = byname["ring"]["fill_ratio_of_hull"] < 0.8 * byname["square"]["fill_ratio_of_hull"]
    with tempfile.TemporaryDirectory() as d:
        al = cmd_alternate(ns(members=[f"square={sq}", f"tri={tri}"], out_dir=d))
        checks["alternate: strip and flicker GIF written, mass shift found"] = Path(d, "flicker.gif").exists() and al["ink_area_ratio_b_to_a"] < 0.6
        sp = cmd_spaces(ns(members=[f"a={ring}", f"b={ring}", f"c={circ}"], out_dir=d))
        checks["spaces: ring has one counter, gaps measured"] = len(sp["counters"][0]["counters"]) == 1 and len(sp["gaps_between_neighbours"]) == 2
        pol = cmd_polarity(ns(members=[f"thin={'d:M10 10 H90 V16 H10 Z M10 40 H90 V46 H10 Z M10 70 H90 V76 H10 Z'}"], out_dir=d, spread=0.02))
        checks["polarity: light on dark is heavier under the model"] = pol["members"][0]["light_over_dark_weight"] > 1.05
        gr = cmd_grid(ns(members=[f"square={sq}", f"tri={tri}"], out_dir=d))
        key = Path(gr["key"])
        keyj = json.loads(key.read_text())
        cell = next(c for c, v in keyj["cells"].items() if v["member"] == "tri" and v["state"] == "plain")
        judg = Path(d) / "j.json"
        judg.write_text(json.dumps([{"rater": "r1", "cell": cell, "judgement": "larger"}, {"rater": "r2", "cell": cell, "judgement": "larger"}, {"rater": "r1", "cell": next(c for c, v in keyj["cells"].items() if v["member"] == "square" and v["state"] == "plain"), "judgement": "darker"}]))
        ag = cmd_aggregate(ns(key=str(key), judgements=str(judg)))
        checks["grid and aggregate: two raters make a repeatable outlier, one does not"] = len(ag["repeatable"]) == 1 and ag["repeatable"][0]["member"] == "tri"
        plan = cmd_threshold_plan(ns(members=[f"square={sq}"], out_dir=d))
        trials = json.loads(Path(plan["key"]).read_text())["trials"]
        rng = np.random.default_rng(11)
        thr_true = 0.05
        resp = []
        for t in trials:
            p = float(_weibull(np.array([t["level"]]), thr_true / 0.6931 ** (1 / 3), 3)[0])
            ok = rng.random() < p
            resp.append({"trial": t["trial"], "chosen_side": t["varied_side"] if ok else ("left" if t["varied_side"] == "right" else "right")})
        rp = Path(d) / "r.json"
        rp.write_text(json.dumps(resp))
        fit = cmd_threshold_fit(ns(plan=plan["key"], responses=str(rp)))
        checks["threshold: a simulated observer with threshold 0.05 is recovered inside the interval"] = fit["interval_95"][0] <= thr_true <= fit["interval_95"][1] * 1.3 and 0.02 < fit["threshold_75"] < 0.1
    thin = "d:M5 20 H95 V21.2 H5 Z"
    ph = cmd_phase(argparse.Namespace(members=[f"hair={thin}", f"bold={'d:M5 20 H95 V28 H5 Z'}"], viewbox="0,0,100,100", fill_rule="nonzero", sizes="100", phases=8, axis="y", swing=0.10, max_width=2.5, zoom=4, out_dir=None, force=True))
    sw = {r["member"]: r["sharpness_swing"] for r in ph["results"]}
    checks["phase: a 1.2px line swings across sub-pixel phases and is flagged, an 8px bar is not"] = sw["hair"] > 0.15 and sw["bold"] < 0.1 and [f["details"]["member"] for f in ph["findings"] if f["code"] == "shimmer-risk"] == ["hair"]
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="command")

    def common(p, members=True, outdir=False):
        if members:
            p.add_argument("--members", nargs="+", help="PNG files or NAME=d:PATHDATA shapes")
            p.add_argument("--dir", help="folder of PNG members")
            p.add_argument("--viewbox", help="x,y,w,h for d: shapes (default: the family's union box with 10 percent padding)")
            p.add_argument("--fill-rule", choices=["nonzero", "evenodd"], default="nonzero")
        p.add_argument("--size", type=int, default=256, help="analysis canvas in px (default 256)")
        if outdir:
            p.add_argument("--out-dir", required=False, help="folder for images")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing outputs")
    p = sub.add_parser("family", help="size, mass and centre measurements")
    common(p)
    p.add_argument("--size-tolerance", type=float, default=0.06, help="log-scale tolerance for apparent-size outliers (default 0.06)")
    p.add_argument("--offset-tolerance", type=float, default=4.0, help="centroid offset in percent of the box")
    p = sub.add_parser("alternate", help="A/B overlay strip and flicker GIF")
    common(p, outdir=True)
    p.add_argument("--scales", default="1,0.5,0.25")
    p.add_argument("--align", choices=["bbox", "centroid", "none"], default="bbox")
    p.add_argument("--hz", type=float, default=2.0)
    p.add_argument("--seed", type=int, default=1)
    p = sub.add_parser("spaces", help="counters and neighbour gaps as shapes")
    common(p, outdir=True)
    p.add_argument("--gap-tolerance", type=float, default=0.25)
    p = sub.add_parser("polarity", help="dark on light against light on dark")
    common(p, outdir=True)
    p.add_argument("--spread", type=float, default=0.008, help="blur sigma as a fraction of the canvas (default 0.008)")
    p.add_argument("--bias", type=float, default=0.08, help="threshold shift for the irradiation model (default 0.08)")
    p.add_argument("--weight-tolerance", type=float, default=0.06)
    p = sub.add_parser("grid", help="randomised unlabelled family sheet with a key")
    common(p, outdir=True)
    p.add_argument("--states", default="", help="extra states: mirror, rot90, rot180 (comma-separated)")
    p.add_argument("--columns", type=int)
    p.add_argument("--seed", type=int, default=1)
    p = sub.add_parser("aggregate", help="reduce repeated judgements of the grid to outliers")
    p.add_argument("--key", required=False, help="family_grid_key.json")
    p.add_argument("--judgements", required=False, help="JSON list of {rater, cell, judgement}")
    p.add_argument("--min-raters", type=int, default=2)
    p.add_argument("--min-repeats", type=int, default=3)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("phase", help="stroke width and shimmer risk through sub-pixel phases at delivered sizes")
    p.add_argument("--members", nargs="+", help="NAME=d:PATHDATA shapes")
    p.add_argument("--viewbox", help="x,y,w,h the shapes are drawn in (required)")
    p.add_argument("--fill-rule", choices=["nonzero", "evenodd"], default="nonzero")
    p.add_argument("--sizes", default="16,24,32", help="delivered sizes in px (the longer side of the viewbox)")
    p.add_argument("--phases", type=int, default=8, help="sub-pixel steps from 0 to 1 px")
    p.add_argument("--axis", choices=["x", "y", "both"], default="x")
    p.add_argument("--swing", type=float, default=0.10, help="sharpness swing that counts as shimmer risk")
    p.add_argument("--max-width", type=float, default=2.5, help="only features thinner than this (px) are flagged")
    p.add_argument("--zoom", type=int, default=8, help="magnification of the strip")
    p.add_argument("--out-dir", help="folder for phase_strip.png")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("threshold-plan", help="stimulus pairs and key for a detection threshold")
    common(p, outdir=True)
    p.add_argument("--stimulus", choices=["size", "offset", "weight"], default="size")
    p.add_argument("--levels", default="0.01,0.02,0.04,0.08,0.16", help="differences (fractions of size, canvas or weight)")
    p.add_argument("--reps", type=int, default=8)
    p.add_argument("--seed", type=int, default=1)
    p = sub.add_parser("threshold-fit", help="fit responses and report the 75 percent threshold")
    p.add_argument("--plan", help="trials.json from threshold-plan")
    p.add_argument("--responses", help="JSON list of {trial, chosen_side}")
    p.add_argument("--bootstrap", type=int, default=300)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.command:
            ap.error("choose a command or --self-test")
        needs_out = {"alternate", "spaces", "grid", "threshold-plan"}
        if a.command in needs_out and not a.out_dir:
            ap.error(f"{a.command} needs --out-dir")
        fn = {"family": cmd_family, "alternate": cmd_alternate, "spaces": cmd_spaces, "polarity": cmd_polarity, "grid": cmd_grid, "aggregate": cmd_aggregate,
              "threshold-plan": cmd_threshold_plan, "threshold-fit": cmd_threshold_fit, "phase": cmd_phase}[a.command]
        if a.command == "aggregate" and not (a.key and a.judgements):
            ap.error("aggregate needs --key and --judgements")
        if a.command == "threshold-fit" and not (a.plan and a.responses):
            ap.error("threshold-fit needs --plan and --responses")
        rep = fn(a)
        core.emit_json(rep, a.output, a.force)
        return core.exit_code(rep)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
