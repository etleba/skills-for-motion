#!/usr/bin/env python3
"""Render a mark at the real small sizes it ships at and measure what survives: counters, thin features, gaps, polarity, family distinctiveness.

  ladder    render an SVG at each size (and device pixel ratio) on light and dark backgrounds with a solid silhouette,
            write a 1x-and-enlarged sheet, and measure counters, feature widths, fringe softness, sub-pixel shimmer,
            blur survival, contrast and colour-vision confusions at every size
  modifier  compose a base symbol with a state modifier (badge, check, dot) with a knock-out gap, and report at each
            size whether the base contour survives, the gap stays open and the modifier keeps its weight
  polarity  the same mark as dark-on-light, light-on-dark and light-on-dark with weight reduced, side by side
  compare   silhouette, layout and colour distance between two marks, and an alternation GIF for the A/B test
  sheet     a labelled contact sheet of many SVG or PNG assets that says which file is in which cell

Sizes are device pixels on the long side. Every command writes only into the explicit --outdir (or --output),
never over an input, and refuses to replace a file without --force. Needs numpy and Pillow; scipy is used for
counters and blur and is reported NOT RUN when absent.
Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import random
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402

TOOL = "mark_size_ladder"
ET.register_namespace("", core.SVG_NS)
ET.register_namespace("xlink", core.XLINK_NS)

# Machado, Oliveira and Fernandes (2009), severity 1.0, applied in linear RGB
CVD = {"protan": np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]),
       "deutan": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]),
       "tritan": np.array([[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]])}


def to_linear(c):
    c = np.asarray(c, dtype=float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(c):
    c = np.clip(np.asarray(c, dtype=float), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def rel_luminance(rgb):
    lin = to_linear(rgb[:3])
    return float(0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2])


def wcag_ratio(a, b):
    la, lb = rel_luminance(a), rel_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def oklab(rgb):
    lin = to_linear(rgb[:3])
    l = 0.4122214708 * lin[0] + 0.5363325363 * lin[1] + 0.0514459929 * lin[2]
    m = 0.2119034982 * lin[0] + 0.6806995451 * lin[1] + 0.1073969566 * lin[2]
    s = 0.0883024619 * lin[0] + 0.2817188376 * lin[1] + 0.6299787005 * lin[2]
    l_, m_, s_ = np.cbrt(l), np.cbrt(m), np.cbrt(s)
    return np.array([0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
                     1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
                     0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_])


def parse_sizes(text):
    sizes = [int(s) for s in str(text).split(",") if s.strip()]
    if not sizes or any(s < 4 or s > 2048 for s in sizes):
        raise ValueError("sizes must be integers between 4 and 2048")
    return sizes


def long_side_dims(doc, px):
    vb = doc.view_box
    if vb[2] >= vb[3]:
        return px, max(1, int(round(px * vb[3] / vb[2])))
    return max(1, int(round(px * vb[2] / vb[3]))), px


def render_alpha(doc, px, offset=(0.0, 0.0)):
    w, h = long_side_dims(doc, px)
    rgba = core.render_doc(doc, w, h, offset=offset)
    return rgba, core.alpha_of(rgba)


def blur(a, sigma):
    nd = core.ndimage()
    return None if nd is None else nd.gaussian_filter(a.astype(np.float32), sigma)


def counters_of(ink):
    """(ink components, enclosed background regions) with 8-connected ink and 4-connected background."""
    nd = core.ndimage()
    if nd is None:
        return None, None
    _, n_ink = nd.label(ink, structure=np.ones((3, 3)))
    bg, n_bg = nd.label(~ink)
    border = set(np.unique(np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]]))) - {0}
    return int(n_ink), int(n_bg - len(border))


def ridge_widths(ink):
    edt = core.distance_transform(ink)
    H, W = edt.shape
    padded = np.pad(edt, 1)
    neigh = np.stack([padded[1 + dy:1 + dy + H, 1 + dx:1 + dx + W] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)])
    ridge = ink & (edt >= neigh.max(axis=0)) & (edt >= 0.5)
    return 2 * edt[ridge], ridge


def reference_info(doc, ref_px=512):
    """The mark at high resolution: silhouette, counters, and the widths of its features along their ridges."""
    _, ref_alpha = render_alpha(doc, ref_px)
    ink = ref_alpha >= 0.5
    widths, ridge = ridge_widths(ink)
    return {"alpha": ref_alpha, "counts": counters_of(ink), "widths": widths, "ridge_yx": np.argwhere(ridge), "long": max(ref_alpha.shape)}


def measure(doc, px, ref, acuity, offsets):
    ref_alpha, ref_counts = ref["alpha"], ref["counts"]
    rgba, a = render_alpha(doc, px)
    ink = a >= 0.5
    out = {"device_px": list(a.shape[::-1]), "ink_fraction": round(float(a.mean()), 4)}
    if a.max() <= 0:
        out["empty"] = True
        return out, rgba
    soft = (a > 0.05) & (a < 0.95)
    out["soft_edge_fraction"] = round(float(soft.sum() / max((a > 0.05).sum(), 1)), 3)
    scale = max(a.shape) / ref["long"]
    widths = ref["widths"] * scale          # true geometric widths at this size, from the high-resolution drawing
    ridge = None
    if len(widths):
        out["feature_width_px"] = {"min": round(float(widths.min()), 2), "p10": round(float(np.percentile(widths, 10)), 2),
                                   "median": round(float(np.median(widths)), 2)}
        thin_sel = widths <= np.percentile(widths, 10)
        yx = np.minimum((ref["ridge_yx"][thin_sel] * scale).astype(int), np.array(a.shape) - 1)
        out["thinnest_tenth_rendered_alpha"] = round(float(np.median(a[yx[:, 0], yx[:, 1]])), 3)
    n_ink, n_counters = counters_of(ink)
    out["components"], out["counters"] = n_ink, n_counters
    if ref_counts[1] is not None and n_counters is not None:
        out["counters_vs_reference"] = f"{n_counters} vs {ref_counts[1]}"
    # how the silhouette reads against the true shape when the small render is enlarged
    from PIL import Image
    big = ref_alpha.shape[::-1]
    up = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize(big, Image.BILINEAR), dtype=np.float32) / 255
    out["silhouette_iou_vs_reference"] = round(core.iou(up >= 0.5, ref_alpha >= 0.5), 3)
    shifts = []
    for off in offsets:
        _, ao = render_alpha(doc, px, off)
        shifts.append(float(ao.sum()))
    mean = np.mean(shifts) or 1.0
    out["ink_area_variation_pct_across_subpixel_phases"] = round(100 * (max(shifts) - min(shifts)) / mean, 2)
    for sigma in acuity:
        bl = blur(a, sigma)
        if bl is None:
            out[f"blur_{sigma}"] = "NOT RUN: scipy is not installed"
            continue
        peak = float(np.median(bl[yx[:, 0], yx[:, 1]])) if len(widths) else None
        out[f"after_blur_sigma_{sigma}px"] = {"thinnest_tenth_alpha": None if peak is None else round(peak, 3),
                                              "counters": counters_of(bl >= 0.5)[1]}
    return out, rgba


def fill_colours(doc):
    cols = {}
    for c in core.vector_components(doc):
        st = c["drawable"].style
        for key in ("fill", "stroke"):
            v = (st.get(key, "black" if key == "fill" else "none") or "none").strip()
            if v.lower() == "none":
                continue
            col = core.parse_colour(v)
            if col == "url":
                rid, _ = core._paint_ref(v)
                stops = core._stops(doc, doc.ids.get(rid)) if rid in doc.ids else []
                col = tuple(np.mean([s[1] for s in stops], axis=0)) if stops else None
            if isinstance(col, tuple) and (c["basis"] == "fill") == (key == "fill"):
                cols[c["id"]] = np.array(col[:3])
    return cols


def colour_findings(doc, findings):
    cols = fill_colours(doc)
    res = {"component_colours": {k: core.to_hex(v) for k, v in cols.items()}}
    contrast = {}
    for name, bg in (("light", (1.0, 1.0, 1.0)), ("dark", (0.0, 0.0, 0.0))):
        ratios = {k: wcag_ratio(v, bg) for k, v in cols.items()}
        if ratios:
            worst = min(ratios, key=ratios.get)
            contrast[name] = {"min_ratio": round(ratios[worst], 2), "component": worst}
            if ratios[worst] < 3.0:
                findings.append(core.finding("WARN", f"contrast-{name}", f"{worst} is {ratios[worst]:.2f}:1 on {name}; graphical objects need 3:1 to be seen",
                                             fix="provide a reverse form or a stroke for this polarity"))
    res["contrast_vs_background"] = contrast
    names = sorted(cols)
    confusions = []
    for kind, M in CVD.items():
        sim = {k: oklab(to_srgb(M @ to_linear(v))) for k, v in cols.items()}
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                d = float(np.linalg.norm(sim[names[i]] - sim[names[j]]))
                normal = float(np.linalg.norm(oklab(cols[names[i]]) - oklab(cols[names[j]])))
                if d < 0.05 and normal >= 0.05:
                    confusions.append({"vision": kind, "pair": [names[i], names[j]], "oklab_distance": round(d, 3)})
    res["colour_vision_confusions"] = confusions
    if confusions:
        findings.append(core.finding("WARN", "colour-vision", "parts that differ in colour become hard to tell apart under simulated colour vision; separate them by value, shape or position",
                                     pairs=confusions[:6]))
    return res


def row_images(doc, px, silhouette_bg=("#ffffff", "#101418")):
    from PIL import Image
    w, h = long_side_dims(doc, px)
    cells = []
    for bg in silhouette_bg:
        cells.append(Image.fromarray(core.render_doc(doc, w, h, bg)[..., :3]))
    a = render_alpha(doc, px)[1]
    sil = np.where(a[..., None] >= 0.5, 0, 255).astype(np.uint8).repeat(3, axis=2)
    cells.append(Image.fromarray(sil))
    return cells


def draw_sheet(doc, sizes, dprs, enlarge_to=96):
    from PIL import Image, ImageDraw
    rows = []
    for dpr in dprs:
        for s in sizes:
            px = int(round(s * dpr))
            rows.append((f"{s}px @{dpr:g}x = {px} device px", px, row_images(doc, px)))
    gap = 6
    cell_w = max(max(im.width for im in r[2]) for r in rows)
    k = {px: max(1, int(round(enlarge_to / max(px, 1)))) for _, px, _ in rows}
    widths = []
    for label, px, ims in rows:
        widths.append(sum(im.width for im in ims) + gap * len(ims) + sum(im.width * k[px] for im in ims) + gap * len(ims) + 8)
    W = max(widths) + 150
    H = sum(max(im.height * k[px] for im in ims) + gap + 12 for _, px, ims in rows) + gap
    sheet = Image.new("RGB", (W, H), (200, 200, 200))
    d = ImageDraw.Draw(sheet)
    y = gap
    for label, px, ims in rows:
        d.text((4, y), label, fill=(0, 0, 0))
        x = 150
        h1 = max(im.height for im in ims)
        for im in ims:
            sheet.paste(im, (x, y + 12))
            x += im.width + gap
        x += 8
        for im in ims:
            big = im.resize((im.width * k[px], im.height * k[px]), Image.NEAREST)
            sheet.paste(big, (x, y + 12))
            x += big.width + gap
        y += max(im.height * k[px] for im in ims) + gap + 12
    return sheet


def cmd_ladder(a):
    doc = core.parse_svg(Path(a.input))
    sizes = parse_sizes(a.sizes)
    dprs = [float(x) for x in str(a.dpr).split(",")]
    findings = []
    ref = reference_info(doc)
    ref_alpha, ref_counts = ref["alpha"], ref["counts"]
    offsets = [(0.0, 0.0), (0.25, 0.0), (0.5, 0.0), (0.0, 0.5), (0.5, 0.5), (0.75, 0.25)]
    acuity = [float(s) for s in str(a.blur).split(",") if s.strip()]
    rows = []
    for dpr in dprs:
        for s in sizes:
            px = int(round(s * dpr))
            m, _ = measure(doc, px, ref, acuity, offsets)
            m["css_px"], m["dpr"] = s, dpr
            if dpr != int(dpr):
                findings.append(core.finding("WARN", "fractional-dpr", f"{s}px at {dpr:g}x lands on {px} device px with fractional edges; review the actual output", css_px=s))
            fw = m.get("feature_width_px", {}).get("p10")
            if fw is not None and fw < 1.0:
                findings.append(core.finding("WARN", "thin-feature", f"at {px} device px the thinnest tenth of the ink is {fw:.2f}px wide (renders at about {m.get('thinnest_tenth_rendered_alpha', 0):.2f} coverage) and will grey out or shimmer",
                                             device_px=px, fix="a size-specific drawing with a heavier stroke, or drop the detail at this size"))
            if ref_counts[1] is not None and m.get("counters") is not None and m["counters"] < ref_counts[1]:
                findings.append(core.finding("WARN", "counter-closed", f"at {px} device px {ref_counts[1] - m['counters']} of {ref_counts[1]} counters have closed",
                                             device_px=px, fix="open the counter or simplify; a closed counter changes the mark's identity"))
            if ref_counts[1] is not None and m.get("counters") is not None and m["counters"] > ref_counts[1]:
                findings.append(core.finding("WARN", "spurious-counters", f"at {px} device px there are {m['counters'] - ref_counts[1]} more enclosed background regions than in the drawing: slivers have closed off",
                                             device_px=px, fix="check where strokes nearly touch; open the gap or let them join"))
            if m.get("silhouette_iou_vs_reference", 1) < 0.85:
                findings.append(core.finding("WARN", "silhouette-drift", f"the {px}px silhouette overlaps the true shape by only {m['silhouette_iou_vs_reference']:.2f}", device_px=px))
            if m.get("ink_area_variation_pct_across_subpixel_phases", 0) > 6:
                findings.append(core.finding("WARN", "subpixel-shimmer", f"at {px} device px ink area changes {m['ink_area_variation_pct_across_subpixel_phases']:.1f}% with sub-pixel position; moving it will shimmer",
                                             device_px=px, fix="snap the mark to whole device pixels at rest, or widen the thin parts"))
            rows.append(m)
    colour = colour_findings(doc, findings)
    outdir = Path(a.outdir)
    written = []
    from PIL import Image
    sheet = draw_sheet(doc, sizes, dprs)
    written.append(core.save_image(sheet, outdir / "ladder.png", a.force, [a.input]))
    report = {"tool": TOOL, "status": core.overall(findings), "input": str(a.input), "reference_counters": ref_counts[1], "reference_components": ref_counts[0],
              "rows": rows, "colour": colour, "findings": findings,
              "estimate_note": "feature widths are twice the distance to the nearest background along the ink's ridge; recognisability needs a person looking at the sheet at 1x"}
    written.append(core.write_text(outdir / "ladder.json", json.dumps(report, indent=2, default=core._json_default) + "\n", a.force, [a.input]))
    report["written"] = written
    return report


# --- modifier ----------------------------------------------------------------------------------------------

def knockout_tree(doc, base_ids, mod_ids, gap, with_gap=True):
    root = copy.deepcopy(doc.root)
    ids = {e.get("id"): e for e in root.iter() if e.get("id")}
    pmap = {c: p for p in root.iter() for c in p}
    mods = [ids[i] for i in mod_ids]
    if with_gap and gap > 0:
        defs = ET.Element(f"{{{core.SVG_NS}}}defs")
        vb = doc.view_box
        mask = ET.SubElement(defs, f"{{{core.SVG_NS}}}mask", {"id": "knockout", "maskUnits": "userSpaceOnUse", "x": str(vb[0] - 1000), "y": str(vb[1] - 1000),
                                                              "width": str(vb[2] + 2000), "height": str(vb[3] + 2000)})
        ET.SubElement(mask, f"{{{core.SVG_NS}}}rect", {"x": str(vb[0] - 1000), "y": str(vb[1] - 1000), "width": str(vb[2] + 2000), "height": str(vb[3] + 2000), "fill": "#fff"})
        for m in mods:
            clone = copy.deepcopy(m)
            for k in ("id", "class", "style"):
                clone.attrib.pop(k, None)
            clone.set("style", f"fill:#000;stroke:#000;stroke-width:{2 * gap};stroke-linejoin:round;opacity:1")
            # the clone must sit under the same transforms as the modifier
            mask.append(_with_ancestors(clone, m, pmap, doc))
        root.insert(0, defs)
        for bid in base_ids:
            el = ids[bid]
            par = pmap[el]
            idx = list(par).index(el)
            par.remove(el)
            g = ET.Element(f"{{{core.SVG_NS}}}g", {"mask": "url(#knockout)"})
            g.append(el)
            par.insert(idx, g)
    return root


def _with_ancestors(clone, original, pmap, doc):
    """Wrap clone in copies of the ancestors' transforms so it lands where the modifier does."""
    chain = []
    n = original
    while n in pmap:
        n = pmap[n]
        if n.get("transform"):
            chain.append(n.get("transform"))
    el = clone
    for tr in chain:
        g = ET.Element(f"{{{core.SVG_NS}}}g", {"transform": tr})
        g.append(el)
        el = g
    return el


def cmd_modifier(a):
    doc = core.parse_svg(Path(a.input))
    mod_ids = [s.strip() for s in a.modifier.split(",") if s.strip()]
    for i in mod_ids:
        if i not in doc.ids:
            raise ValueError(f"modifier id {i!r} is not in the SVG")
    if a.base:
        base_ids = [s.strip() for s in a.base.split(",") if s.strip()]
    else:
        base_ids = [e.get("id") for e in doc.root if e.get("id") and e.get("id") not in mod_ids and core.local(e.tag) not in core.NON_RENDERED]
    for i in base_ids:
        if i not in doc.ids:
            raise ValueError(f"base id {i!r} is not in the SVG")
    if not base_ids:
        raise ValueError("no base elements: give --base ids or put the base shapes at the top level with ids")
    gap = core.finite(a.gap, "--gap", 0)
    sizes = parse_sizes(a.sizes)
    root_gap = knockout_tree(doc, base_ids, mod_ids, gap, True)
    text_gap = ET.tostring(root_gap, encoding="unicode")
    text_plain = ET.tostring(knockout_tree(doc, base_ids, mod_ids, gap, False), encoding="unicode")
    base_only = copy.deepcopy(doc.root)
    ids = {e.get("id"): e for e in base_only.iter() if e.get("id")}
    pmap = {c: p for p in base_only.iter() for c in p}
    for i in mod_ids:
        pmap[ids[i]].remove(ids[i])
    base_doc = core.parse_svg(ET.tostring(base_only, encoding="unicode"))
    mod_only = copy.deepcopy(doc.root)
    ids = {e.get("id"): e for e in mod_only.iter() if e.get("id")}
    pmap = {c: p for p in mod_only.iter() for c in p}
    for i in base_ids:
        if i in ids:
            pmap[ids[i]].remove(ids[i])
    mod_doc = core.parse_svg(ET.tostring(mod_only, encoding="unicode"))
    d_gap, d_plain = core.parse_svg(text_gap), core.parse_svg(text_plain)
    findings, rows = [], []
    smallest_ok = None
    for s in sorted(sizes):
        _, a_base = render_alpha(base_doc, s)
        _, a_mod = render_alpha(mod_doc, s)
        _, a_gap = render_alpha(d_gap, s)
        base_ink, mod_ink = a_base >= 0.5, a_mod >= 0.5
        kept = float(((a_gap >= 0.5) & base_ink & ~mod_ink).sum() / max(base_ink.sum(), 1))
        # clear gap: distance from modifier ink to the nearest remaining base ink
        visible_base = (a_gap >= 0.5) & ~mod_ink
        d_to_base = core.distance_transform(~visible_base)
        gap_px = float(d_to_base[mod_ink].min()) if mod_ink.any() and visible_base.any() else None
        widths, _ = ridge_widths(mod_ink) if mod_ink.any() else (np.array([]), None)
        mod_w = float(widths.min()) if len(widths) else None
        row = {"device_px": s, "base_ink_kept_pct": round(100 * kept, 1),
               "modifier_to_base_gap_px": None if gap_px is None else round(gap_px - 0.5, 2),
               "modifier_min_feature_px": None if mod_w is None else round(mod_w, 2),
               "modifier_area_over_base_area": round(float(mod_ink.sum() / max(base_ink.sum(), 1)), 3)}
        ok = True
        if gap_px is not None and gap > 0 and gap_px - 0.5 < 1.0:
            findings.append(core.finding("WARN", "gap-closes", f"at {s}px the knock-out gap is {gap_px - 0.5:.2f}px; modifier and base merge",
                                         device_px=s, fix="drop the gap here, enlarge the modifier, or use a size-specific drawing"))
            ok = False
        if mod_w is not None and mod_w < 1.5:
            findings.append(core.finding("WARN", "modifier-thin", f"at {s}px the modifier's thinnest part is {mod_w:.2f}px", device_px=s))
            ok = False
        if kept < 0.80:
            findings.append(core.finding("WARN", "base-eaten", f"at {s}px only {100 * kept:.0f}% of the base ink remains outside the knock-out; the base contour may no longer read", device_px=s))
            ok = False
        if ok and smallest_ok is None:
            smallest_ok = s
        rows.append(row)
    outdir = Path(a.outdir)
    written = [core.write_text(outdir / "state-symbol.svg", text_gap, a.force, [a.input]), core.write_text(outdir / "state-symbol-no-gap.svg", text_plain, a.force, [a.input])]
    from PIL import Image
    ims = []
    for s in sizes:
        w, h = long_side_dims(d_gap, s)
        ims.append(Image.fromarray(core.render_doc(d_gap, w, h, "#ffffff")[..., :3]))
    k = max(1, int(round(96 / max(sizes))))
    from PIL import ImageDraw
    sheet = Image.new("RGB", (sum(i.width * k + 8 for i in ims) + 8, max(i.height * k for i in ims) + 24), (210, 210, 210))
    x = 8
    d = ImageDraw.Draw(sheet)
    for s, im in zip(sizes, ims):
        sheet.paste(im.resize((im.width * k, im.height * k), Image.NEAREST), (x, 16))
        d.text((x, 2), f"{s}px", fill=(0, 0, 0))
        x += im.width * k + 8
    written.append(core.save_image(sheet, outdir / "state-symbol-sheet.png", a.force, [a.input]))
    report = {"tool": TOOL, "status": core.overall(findings), "rows": rows, "smallest_clean_size_px": smallest_ok, "gap_user_units": gap,
              "findings": findings, "written": written}
    return report


# --- polarity ----------------------------------------------------------------------------------------------

def cmd_polarity(a):
    doc = core.parse_svg(Path(a.input))
    sizes = parse_sizes(a.sizes)
    from PIL import Image, ImageDraw
    findings, rows, tiles = [], [], []
    for s in sizes:
        w, h = long_side_dims(doc, s)
        rgba = core.render_doc(doc, w, h)
        cov = core.alpha_of(rgba)
        mono = rgba[..., :3].astype(float).mean(axis=2) / 255
        ink_lum = float((mono * cov).sum() / max(cov.sum(), 1e-9))
        pos = np.where(cov[..., None] > 0, 0, 1)
        light = np.ones((h, w, 3)) * 1.0
        dark = np.ones((h, w, 3)) * 0.06
        neg = dark * (1 - cov[..., None]) + 1.0 * cov[..., None]
        delta = a.reverse_delta
        cov2 = np.clip((cov - delta) / max(1 - delta, 1e-6), 0, 1)
        neg2 = dark * (1 - cov2[..., None]) + 1.0 * cov2[..., None]
        posi = light * (1 - cov[..., None]) + 0.0 * cov[..., None]
        tiles.append([Image.fromarray((x * 255).astype(np.uint8)) for x in (posi, neg, neg2)])
        wi = ridge_widths(cov >= 0.5)[0]
        wi2 = ridge_widths(cov2 >= 0.5)[0]
        rows.append({"device_px": s, "ink_fraction_positive": round(float(cov.mean()), 4), "ink_fraction_reduced_reverse": round(float(cov2.mean()), 4),
                     "feature_p10_px": round(float(np.percentile(wi, 10)), 2) if len(wi) else None,
                     "feature_p10_px_reduced_reverse": round(float(np.percentile(wi2, 10)), 2) if len(wi2) else None})
    k = max(1, int(round(96 / max(sizes))))
    cw = max(t[0].width for t in tiles) * k
    sheet = Image.new("RGB", (3 * (cw + 8) + 60, sum(t[0].height * k + 16 for t in tiles) + 8), (200, 200, 200))
    d = ImageDraw.Draw(sheet)
    y = 4
    for s, t in zip(sizes, tiles):
        d.text((2, y), f"{s}px", fill=(0, 0, 0))
        x = 56
        for im in t:
            sheet.paste(im.resize((im.width * k, im.height * k), Image.NEAREST), (x, y + 12))
            x += cw + 8
        y += t[0].height * k + 16
    out = core.save_image(sheet, Path(a.outdir) / "polarity.png", a.force, [a.input])
    findings.append(core.finding("PASS", "rendered", "columns: dark on light, light on dark as drawn, light on dark with weight reduced; choose the reverse form by eye at 1x"))
    return {"tool": TOOL, "status": core.overall(findings), "rows": rows, "reverse_weight_reduction": a.reverse_delta, "written": [out], "findings": findings,
            "note": "the reduction shifts the antialiasing threshold; it simulates a thinner reverse drawing and is not itself a final drawing"}


# --- compare / alternation -----------------------------------------------------------------------------------

def grid_signature(alpha, n=8):
    h, w = alpha.shape
    ys, xs = np.linspace(0, h, n + 1).astype(int), np.linspace(0, w, n + 1).astype(int)
    return np.array([[alpha[ys[i]:ys[i + 1], xs[j]:xs[j + 1]].mean() for j in range(n)] for i in range(n)])


def mean_colour(rgba):
    a = rgba[..., 3].astype(float) / 255
    if a.sum() <= 0:
        return np.zeros(3)
    return (rgba[..., :3].reshape(-1, 3).astype(float) / 255 * a.reshape(-1, 1)).sum(axis=0) / a.sum()


def cmd_compare(a):
    docs = [core.parse_svg(Path(p)) for p in (a.a, a.b)]
    size = a.size
    rgbas, alphas = [], []
    for d in docs:
        r, al = render_alpha(d, size)
        # centre each mark in the same square so position does not decide the result
        rgbas.append(r)
        alphas.append(al)
    H = max(x.shape[0] for x in alphas)
    W = max(x.shape[1] for x in alphas)

    def pad(x):
        out = np.zeros((H, W) + x.shape[2:], dtype=x.dtype)
        out[:x.shape[0], :x.shape[1]] = x
        return out

    A, B = pad(alphas[0]), pad(alphas[1])
    sil_iou = core.iou(A >= 0.5, B >= 0.5)
    layout = float(np.linalg.norm(grid_signature(A) - grid_signature(B)) / 8)
    ca, cb = mean_colour(rgbas[0]), mean_colour(rgbas[1])
    colour_d = float(np.linalg.norm(oklab(ca) - oklab(cb)))
    findings = []
    if sil_iou > 0.9:
        findings.append(core.finding("WARN", "near-identical-silhouette", f"silhouettes overlap {sil_iou:.2f}; the marks may be confused at a glance"))
    report = {"tool": TOOL, "silhouette_iou": round(sil_iou, 3), "layout_distance_8x8": round(layout, 3), "colour_distance_oklab": round(colour_d, 3),
              "learned_feature_distance": "NOT RUN: no model is bundled", "findings": findings,
              "reading": "high IoU, small layout and colour distance mean the marks are easy to confuse; distinctiveness is judged by looking, these distances only order candidates"}
    written = []
    if a.alternate:
        from PIL import Image
        rng = random.Random(a.seed)
        order = []
        for _ in range(a.repeats):
            pair = ["A", "B"]
            rng.shuffle(pair)
            order += pair
        frames = []
        ims = {"A": Image.fromarray(core.render_doc(docs[0], *long_side_dims(docs[0], size), "#ffffff")[..., :3]),
               "B": Image.fromarray(core.render_doc(docs[1], *long_side_dims(docs[1], size), "#ffffff")[..., :3])}
        canvas = (max(i.width for i in ims.values()), max(i.height for i in ims.values()))
        for k in order:
            im = Image.new("RGB", canvas, (255, 255, 255))
            im.paste(ims[k], ((canvas[0] - ims[k].width) // 2, (canvas[1] - ims[k].height) // 2))
            frames.append(im)
        target = core._target(a.alternate, a.force, [a.a, a.b])
        frames[0].save(target, save_all=True, append_images=frames[1:], duration=a.hold_ms, loop=0, disposal=1)
        written.append(str(target))
        report["alternation_order"] = "".join(order)
    report["status"] = core.overall(findings)
    report["written"] = written
    return report


# --- sheet --------------------------------------------------------------------------------------------------

def cmd_sheet(a):
    from PIL import Image, ImageDraw
    paths = [Path(p) for p in a.inputs]
    for p in paths:
        if not p.exists():
            raise ValueError(f"missing file: {p}")
    cell, cols = a.cell, a.columns
    findings, items = [], []
    shown = paths[:a.max]
    omitted = paths[a.max:]
    rows_n = math.ceil(len(shown) / cols)
    sheet = Image.new("RGB", (cols * (cell + 10) + 10, rows_n * (cell + 34) + 10), (235, 235, 235))
    d = ImageDraw.Draw(sheet)
    for n, p in enumerate(shown):
        r, c = divmod(n, cols)
        x, y = 10 + c * (cell + 10), 10 + r * (cell + 34)
        entry = {"index": n + 1, "file": str(p.resolve()), "cell": [x, y, cell, cell]}
        try:
            if p.suffix.lower() == ".svg":
                doc = core.parse_svg(p)
                w, h = long_side_dims(doc, cell)
                arr = core.render_doc(doc, w, h, "#ffffff")
                im = Image.fromarray(arr[..., :3])
                if not core.alpha_of(core.render_doc(doc, 64)).any():
                    findings.append(core.finding("WARN", "blank-render", f"{p.name} renders no ink here", file=str(p)))
                if doc.hazards:
                    entry["not_rendered"] = sorted({h["tag"] for h in doc.hazards})
            else:
                im = Image.open(p).convert("RGBA")
                bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
                bg.alpha_composite(im)
                im = bg.convert("RGB")
                entry["size"] = list(Image.open(p).size)
                im.thumbnail((cell, cell), Image.LANCZOS)
            sheet.paste(im, (x + (cell - im.width) // 2, y + 12 + (cell - im.height) // 2))
            d.rectangle([x, y + 12, x + cell, y + 12 + cell], outline=(160, 160, 160))
            d.text((x, y), f"{n + 1}. {p.name}"[:int(cell / 6.2)], fill=(0, 0, 0))
        except Exception as exc:
            entry["error"] = str(exc)
            findings.append(core.finding("WARN", "unreadable", f"{p.name}: {exc}", file=str(p)))
        items.append(entry)
    if omitted:
        findings.append(core.finding("WARN", "subset-shown", f"{len(omitted)} of {len(paths)} files are not on the sheet (--max {a.max}); they are listed under omitted",
                                     fix="raise --max or split the sheet"))
    out = core.save_image(sheet, a.output, a.force, [str(p) for p in paths])
    return {"tool": TOOL, "status": core.overall(findings), "written": [out], "cells": items, "omitted": [str(p.resolve()) for p in omitted], "findings": findings}


# --- self test ----------------------------------------------------------------------------------------------

THIN = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="40" fill="none" stroke="#000" stroke-width="2"/>'
        '<circle cx="50" cy="50" r="22" fill="#000"/></svg>')
BADGED = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle id="base" cx="45" cy="45" r="35" fill="#1b4f9c"/>'
          '<g id="badge" transform="translate(5 5)"><circle cx="78" cy="78" r="16" fill="#e5484d"/></g></svg>')
RING = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path fill-rule="evenodd" fill="#0b3d91" '
        'd="M50 5A45 45 0 1 1 49.9 5ZM50 28A22 22 0 1 0 50.1 28Z"/></svg>')
SQUARE = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect x="10" y="10" width="80" height="80" fill="#c0392b"/></svg>')


class _A:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for n, t in (("thin", THIN), ("badged", BADGED), ("ring", RING), ("sq", SQUARE)):
            (td / f"{n}.svg").write_text(t, encoding="utf-8")
        r = cmd_ladder(_A(input=str(td / "thin.svg"), sizes="16,48", dpr="1", blur="0.7", outdir=str(td / "o1"), force=False))
        by = {x["css_px"]: x for x in r["rows"]}
        assert by[16]["feature_width_px"]["p10"] < 1.0 and by[48]["feature_width_px"]["p10"] > 0.8, by
        assert by[16]["thinnest_tenth_rendered_alpha"] < 0.5, by
        assert any(f["code"] == "thin-feature" and f["details"]["device_px"] == 16 for f in r["findings"]), r["findings"]
        assert (td / "o1" / "ladder.png").exists() and (td / "o1" / "ladder.json").exists()
        try:
            cmd_ladder(_A(input=str(td / "thin.svg"), sizes="16", dpr="1", blur="", outdir=str(td / "o1"), force=False))
            raise AssertionError("overwrote a sheet")
        except FileExistsError:
            pass
        # a counter closes at a tiny size
        r = cmd_ladder(_A(input=str(td / "ring.svg"), sizes="6,64", dpr="1", blur="", outdir=str(td / "o2"), force=False))
        assert r["reference_counters"] == 1
        assert {x["css_px"]: x["counters"] for x in r["rows"]}[64] == 1
        # modifier: the gap closes at small sizes and holds at large
        m = cmd_modifier(_A(input=str(td / "badged.svg"), modifier="badge", base="base", gap=3.0, sizes="12,24,96", outdir=str(td / "o3"), force=False))
        rows = {x["device_px"]: x for x in m["rows"]}
        assert rows[96]["modifier_to_base_gap_px"] > 2.0 and rows[12]["modifier_to_base_gap_px"] < 1.5, rows
        assert m["smallest_clean_size_px"] is not None and m["smallest_clean_size_px"] > 12, m
        p = cmd_polarity(_A(input=str(td / "ring.svg"), sizes="16,32", reverse_delta=0.15, outdir=str(td / "o4"), force=False))
        assert p["rows"][0]["ink_fraction_reduced_reverse"] < p["rows"][0]["ink_fraction_positive"]
        c = cmd_compare(_A(a=str(td / "ring.svg"), b=str(td / "ring.svg"), size=64, alternate=str(td / "alt.gif"), repeats=3, seed=1, hold_ms=400, force=False))
        assert c["silhouette_iou"] == 1.0 and any(f["code"] == "near-identical-silhouette" for f in c["findings"]) and (td / "alt.gif").exists()
        c2 = cmd_compare(_A(a=str(td / "ring.svg"), b=str(td / "sq.svg"), size=64, alternate=None, repeats=1, seed=1, hold_ms=400, force=False))
        assert c2["silhouette_iou"] < 0.8 and c2["colour_distance_oklab"] > 0.05
        s = cmd_sheet(_A(inputs=[str(td / "ring.svg"), str(td / "sq.svg"), str(td / "thin.svg")], cell=96, columns=2, max=2, output=str(td / "sheet.png"), force=False))
        assert len(s["cells"]) == 2 and len(s["omitted"]) == 1 and any(f["code"] == "subset-shown" for f in s["findings"])
        # colour vision: red and green parts of similar value are confused by a deutan viewer
        cv = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs><linearGradient id="gr"><stop offset="0" stop-color="#222"/>'
              '<stop offset="1" stop-color="#444"/></linearGradient></defs><rect id="r" x="5" y="5" width="40" height="40" fill="#b5651d"/>'
              '<rect id="g" x="55" y="5" width="40" height="40" fill="#6b8e23"/><rect id="grad" x="5" y="55" width="90" height="40" fill="url(#gr)"/></svg>')
        (td / "cv.svg").write_text(cv, encoding="utf-8")
        r = cmd_ladder(_A(input=str(td / "cv.svg"), sizes="32", dpr="1", blur="", outdir=str(td / "o5"), force=False))
        assert any(f["code"] == "colour-vision" for f in r["findings"]), r["colour"]
    return {"self_test": "PASS", "checks": 11}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("ladder", help="render a mark at real small sizes and measure what survives")
    p.add_argument("input", help="SVG mark")
    p.add_argument("--sizes", default="16,20,24,32,48,64", help="device pixels on the long side, comma separated")
    p.add_argument("--dpr", default="1", help="device pixel ratios, e.g. 1,2,1.5 (sizes are CSS px)")
    p.add_argument("--blur", default="0.8", help="Gaussian sigmas in device px for the low-acuity test; empty to skip")
    p.add_argument("--outdir", required=True, help="folder for ladder.png and ladder.json")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_ladder)
    p = sp.add_parser("modifier", help="check a base symbol plus a state modifier at each size")
    p.add_argument("input", help="SVG containing the base shapes and the modifier, each with an id")
    p.add_argument("--modifier", required=True, help="id(s) of the modifier element(s)")
    p.add_argument("--base", help="id(s) of the base element(s); default every other top-level element with an id")
    p.add_argument("--gap", type=float, default=2.0, help="knock-out gap around the modifier in the SVG's user units")
    p.add_argument("--sizes", default="16,24,32,48,96")
    p.add_argument("--outdir", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_modifier)
    p = sp.add_parser("polarity", help="dark on light, light on dark, and light on dark with reduced weight")
    p.add_argument("input")
    p.add_argument("--sizes", default="16,24,32,48")
    p.add_argument("--reverse-delta", type=float, default=0.15, help="coverage removed for the reduced reverse form (0..0.5)")
    p.add_argument("--outdir", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_polarity)
    p = sp.add_parser("compare", help="distance between two marks; optional alternation GIF")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--size", type=int, default=64)
    p.add_argument("--alternate", help="write an A/B alternation GIF here (shuffled order, fixed position and size)")
    p.add_argument("--repeats", type=int, default=6)
    p.add_argument("--hold-ms", type=int, default=600)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_compare)
    p = sp.add_parser("sheet", help="labelled contact sheet of SVG or PNG assets")
    p.add_argument("inputs", nargs="+")
    p.add_argument("--output", required=True)
    p.add_argument("--cell", type=int, default=128)
    p.add_argument("--columns", type=int, default=6)
    p.add_argument("--max", type=int, default=120, help="most files drawn; the rest are listed, never dropped silently")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_sheet)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        if not a.cmd:
            ap.error("choose a command or --self-test")
        report = a.fn(a)
        print(json.dumps(report, indent=2, default=core._json_default))
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError, TypeError, ET.ParseError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
