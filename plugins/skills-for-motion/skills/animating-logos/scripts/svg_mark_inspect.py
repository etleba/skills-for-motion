#!/usr/bin/env python3
"""Inspect an SVG mark: parsed geometry, vector components, optical measures, path economy and hazards.

The mark is parsed as XML, styles and transforms are resolved, every path is flattened into contours, and
the ink is rendered at a chosen size, so the report states what the mark actually is: how many pieces, how
many counters, where its ink sits against its box and its viewBox, how thin its thinnest feature is, which
nodes are redundant, and which features (text, filters, patterns, external references) a delivery host or
this Skill's renderer may not reproduce.

Input: an .svg file, or the original JSON spec {"path": "mark.svg"} / {"svg_text": "<svg ...>"} with the optional
"allow_external_refs": true.
Exit: 0 PASS or WARN, 1 FAIL finding, 2 unreadable or invalid input.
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

TOOL = "svg_mark_inspect"


def _cross(a, b):
    return float(a[0] * b[1] - a[1] * b[0])


def path_economy(drawable):
    """Count nodes and flag removable ones in the drawable's own path data."""
    nodes = curves = lines = redundant = zero = degenerate = 0
    for sp in drawable.subpaths:
        prev = np.array(sp.start)
        pts = [prev]
        kinds = []
        for seg in sp.segs:
            if seg[0] == "L":
                lines += 1
                p = np.array(seg[1])
                if np.allclose(p, prev):
                    zero += 1
                kinds.append(("L", prev, p, None, None))
                prev = p
            elif seg[0] == "C":
                curves += 1
                p1, p2, p3 = (np.array(q) for q in seg[1:])
                if np.allclose(p1, prev) and np.allclose(p2, p3):
                    degenerate += 1
                kinds.append(("C", prev, p3, p1, p2))
                prev = p3
            else:
                curves += 1
                p1, p2 = (np.array(q) for q in seg[1:])
                kinds.append(("Q", prev, p2, p1, p1))
                prev = p2
            pts.append(prev)
        nodes += len(sp.segs) + 1
        for a, b in zip(kinds, kinds[1:]):
            if a[0] == "L" and b[0] == "L":
                u, v = a[2] - a[1], b[2] - b[1]
                if np.linalg.norm(u) > 1e-12 and np.linalg.norm(v) > 1e-12:
                    cr = u[0] * v[1] - u[1] * v[0]
                    if abs(cr) < 1e-9 * np.linalg.norm(u) * np.linalg.norm(v) and np.dot(u, v) > 0:
                        redundant += 1
            elif a[0] == "C" and b[0] == "C":
                # a smooth join with collinear handles whose two curves have the same curvature direction is a
                # candidate; report only when the two handles and the node are collinear and the curves are straight
                u, v = a[2] - a[4], b[3] - b[1]
                straight_a = abs(_cross(a[3] - a[1], a[4] - a[1])) < 1e-9 and abs(_cross(a[2] - a[1], a[3] - a[1])) < 1e-9
                straight_b = abs(_cross(b[3] - b[1], b[4] - b[1])) < 1e-9 and abs(_cross(b[2] - b[1], b[3] - b[1])) < 1e-9
                if straight_a and straight_b:
                    redundant += 1
    return {"nodes": nodes, "line_segments": lines, "curve_segments": curves, "collinear_line_joins_or_straight_curves": redundant,
            "zero_length_segments": zero, "degenerate_curve_handles": degenerate}


def ink_measures(doc, size, background=None):
    rgba, notes = core.render_doc(doc, size if doc.view_box[2] >= doc.view_box[3] else int(round(size * doc.view_box[2] / doc.view_box[3])),
                                  None if doc.view_box[2] >= doc.view_box[3] else size, background, 4, True)
    H, W = rgba.shape[:2]
    alpha = core.alpha_of(rgba)
    total = float(alpha.sum())
    out = {"render_px": [W, H], "ink_fraction": float(alpha.mean()), "renderer_notes": sorted(set(notes))}
    if total <= 0:
        out["empty"] = True
        return out, rgba
    ink = alpha >= 0.5
    b = core.mask_bounds(alpha > 0.02)
    cx, cy = core.mask_centroid(alpha)
    out["ink_bounds_px"] = list(b)
    out["ink_bounds_fraction"] = [b[0] / W, b[1] / H, b[2] / W, b[3] / H]
    out["clear_space_fraction"] = {"left": b[0] / W, "top": b[1] / H, "right": (W - b[2]) / W, "bottom": (H - b[3]) / H}
    bw, bh = b[2] - b[0], b[3] - b[1]
    out["ink_centroid_px"] = [cx, cy]
    out["bbox_centre_px"] = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]
    out["optical_offset_from_bbox_centre_pct"] = [100 * (cx - (b[0] + b[2]) / 2) / bw, 100 * (cy - (b[1] + b[3]) / 2) / bh]
    out["optical_offset_from_view_centre_pct"] = [100 * (cx - W / 2) / W, 100 * (cy - H / 2) / H]
    pts = np.argwhere(ink)[:, ::-1] + 0.5
    hull = core.convex_hull(pts[:: max(1, len(pts) // 4000)] if len(pts) > 4000 else pts)
    hull_area = abs(core.signed_area(hull)) if len(hull) >= 3 else 0.0
    out["solidity_ink_over_hull"] = float(ink.sum() / hull_area) if hull_area > 0 else None
    out["fill_of_bbox"] = float(ink.sum() / (bw * bh))
    edt = core.distance_transform(ink)
    padded = np.pad(edt, 1)
    neigh = np.stack([padded[1 + dy:1 + dy + H, 1 + dx:1 + dx + W] for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)])
    ridge = ink & (edt >= neigh.max(axis=0)) & (edt >= 1.0)
    if ridge.any():
        widths = 2 * edt[ridge]
        out["feature_width_px"] = {"min": float(widths.min()), "p10": float(np.percentile(widths, 10)),
                                   "median": float(np.median(widths)), "estimate": "twice the distance to the nearest background along the ink's ridge"}
        out["feature_width_fraction_of_ink_height"] = float(np.percentile(widths, 10) / max(bh, 1))
    return out, rgba


def analyse(spec, size=256, features_out=None, preview=None, force=False, source_path=None):
    if "svg_text" in spec:
        doc = core.parse_svg(str(spec["svg_text"]))
    elif spec.get("path"):
        p = Path(spec["path"])
        doc = core.parse_svg(p)
    else:
        raise ValueError("spec needs 'path' or 'svg_text'")
    findings = []
    root = doc.root
    vb = doc.view_box
    svg = {"viewBox": {"declared": doc.view_box_declared, "value": list(vb), "aspect": vb[2] / vb[3]},
           "width": doc.width, "height": doc.height}
    if not doc.view_box_declared:
        findings.append(core.finding("WARN", "missing-viewbox", "no valid viewBox; the artwork cannot scale as a unit",
                                     fix="add a viewBox that matches the artboard"))
    ids, dup = {}, []
    classes = set()
    ext, anims, texts, transforms, paints = [], [], [], [], {"fills": {}, "strokes": {}, "gradients": 0}
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        name = core.local(el.tag)
        i = el.get("id")
        if i:
            if i in ids:
                dup.append(i)
            ids[i] = name
        if el.get("class"):
            classes.update(el.get("class").split())
        for k, v in el.attrib.items():
            if k.endswith("href") and isinstance(v, str) and ("://" in v or v.startswith("//") or (not v.startswith("#") and not v.startswith("data:"))):
                ext.append({"tag": name, "id": i, "href": v})
        if name in ("animate", "animatetransform", "animatemotion", "set"):
            anims.append({"tag": name, "id": i, "attributeName": el.get("attributeName"), "dur": el.get("dur"),
                          "begin": el.get("begin")})
        if name == "text":
            texts.append({"id": i, "text": "".join(el.itertext()).strip(), "font-family": doc.style_of(el, {}).get("font-family")})
        if el.get("transform"):
            transforms.append({"tag": name, "id": i, "transform": el.get("transform")})
        if name == "lineargradient" or name == "radialgradient":
            paints["gradients"] += 1
    svg.update({"ids": ids, "duplicate_ids": dup, "classes": sorted(classes), "external_refs": ext,
                "animation_elements": anims, "live_text": texts, "transforms": transforms,
                "css_rules": len(doc.rules), "hazards": doc.hazards})
    if dup:
        findings.append(core.finding("FAIL", "duplicate-id", "duplicate ids make references and layers ambiguous", ids=dup))
    if ext and not spec.get("allow_external_refs"):
        findings.append(core.finding("WARN", "external-ref", "external references will not load in an image or sandboxed host", refs=ext))
    if texts:
        findings.append(core.finding("WARN", "live-text", "live <text> is not rendered by these tools and changes with the viewer's fonts; outline it or supply the font",
                                     count=len(texts)))
    for h in doc.hazards:
        if h["tag"] != "text":
            findings.append(core.finding("WARN", "unsupported-feature", f"<{h['tag']}> ({h['what']}) is not reproduced by this Skill's renderer", id=h["id"]))
    if anims:
        findings.append(core.finding("WARN", "animated-source", "the file already contains animation elements; geometry is read at its base state"))

    tol = core.tolerance_for(doc)
    drawables = core.iter_drawables(doc)
    rows, comps, econ_total = [], [], {"nodes": 0, "collinear_line_joins_or_straight_curves": 0, "zero_length_segments": 0,
                                       "degenerate_curve_handles": 0}
    for d in drawables:
        for key, store in (("fill", paints["fills"]), ("stroke", paints["strokes"])):
            v = d.style.get(key, "black" if key == "fill" else "none")
            store[v] = store.get(v, 0) + 1
        econ = path_economy(d)
        for k in econ_total:
            econ_total[k] += econ[k]
        cs = core.drawable_components(d, tol)
        label = d.id or f"{d.tag}[{d.order}]"
        for k, c in enumerate(cs):
            c["id"] = f"{label}/{k}" if len(cs) > 1 else label
            c["source"] = label
            c.pop("outer", None)
            c.pop("counters", None)
            comps.append(c)
        rows.append({"id": label, "tag": d.tag, "chain": d.chain, "subpaths": len(d.subpaths), "components": len(cs),
                     "fill": d.style.get("fill", "black"), "stroke": d.style.get("stroke", "none"),
                     "fill_rule": d.style.get("fill-rule", "nonzero"), "path_economy": econ})
    if not drawables:
        findings.append(core.finding("FAIL", "no-geometry", "the SVG contains no drawable paths or shapes"))
    paints["fills"] = dict(paints["fills"])
    geometry = {"drawables": rows, "paint": paints, "path_economy_total": econ_total}
    if econ_total["collinear_line_joins_or_straight_curves"] or econ_total["degenerate_curve_handles"] or econ_total["zero_length_segments"]:
        findings.append(core.finding("WARN", "redundant-nodes", "nodes that carry no shape can be removed before animating or morphing",
                                     total=econ_total))
    total_area = sum(c["area"] for c in comps) or 1.0
    ink = None
    if drawables:
        try:
            ink, rgba = ink_measures(doc, size)
            if preview:
                from PIL import Image
                bg = np.full(rgba.shape[:2] + (3,), 255, dtype=np.float32)
                a = rgba[..., 3:4] / 255.0
                img = (rgba[..., :3] * a + bg * (1 - a)).astype(np.uint8)
                core.save_image(Image.fromarray(img), preview, force)
        except Exception as exc:
            findings.append(core.finding("WARN", "render-failed", f"the mark could not be rendered: {exc}"))
    if ink and ink.get("empty"):
        findings.append(core.finding("FAIL", "empty-render", "the mark renders no ink; check fills, display and opacity"))
    if ink and ink.get("renderer_notes"):
        findings.append(core.finding("WARN", "partial-render", "some paint was not reproduced", notes=ink["renderer_notes"]))
    comps_out = []
    for c in comps:
        comps_out.append({**{k: (round(v, 6) if isinstance(v, float) else v) for k, v in c.items() if k != "source"},
                          "area_fraction": round(c["area"] / total_area, 6), "source": c["source"]})
    features = {"source": [{"id": c["id"], "area": c["area_fraction"], "cx": (c["cx"] - vb[0]) / vb[2], "cy": (c["cy"] - vb[1]) / vb[3],
                            "perimeter": c["perimeter"] / math.hypot(vb[2], vb[3]), "holes": c["holes"]} for c in comps_out]}
    report = {"tool": TOOL, "status": core.overall(findings), "file": doc.source, "svg": svg, "geometry": geometry,
              "components": comps_out, "optical": ink, "findings": findings,
              "feature_note": "features.source is normalised (area as a fraction of total ink, positions as fractions of the viewBox) "
                              "and is the shape topology_correspondence.py reads"}
    if features_out:
        core.write_text(features_out, json.dumps({"viewBox": list(vb), "components": features["source"]}, indent=2) + "\n", force)
        report["features_written"] = str(features_out)
    return report


def self_test():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path id="ring" fill-rule="evenodd" '
           'd="M10 50A40 40 0 1 1 90 50A40 40 0 1 1 10 50ZM30 50A20 20 0 1 1 70 50A20 20 0 1 1 30 50Z"/>'
           '<rect id="dot" x="45" y="45" width="10" height="10"/></svg>')
    r = analyse({"svg_text": svg}, 128)
    comp = {c["source"]: c for c in r["components"]}
    ring = [c for c in r["components"] if c["source"] == "ring"][0]
    assert abs(ring["area"] - math.pi * (40 ** 2 - 20 ** 2)) / (math.pi * 1200) < 0.01, ring
    assert ring["holes"] == 1 and abs(ring["cx"] - 50) < 0.1 and abs(ring["cy"] - 50) < 0.1, ring
    assert "dot" in comp and abs(comp["dot"]["area"] - 100) < 0.5
    assert r["status"] == "PASS" and abs(r["optical"]["optical_offset_from_view_centre_pct"][0]) < 0.5
    dup = analyse({"svg_text": svg.replace('id="dot"', 'id="ring"')}, 64)
    assert dup["status"] == "FAIL" and dup["svg"]["duplicate_ids"] == ["ring"]
    nodes = analyse({"svg_text": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M0 0L5 0L10 0L10 10Z"/></svg>'}, 32)
    assert nodes["geometry"]["path_economy_total"]["collinear_line_joins_or_straight_curves"] == 1
    try:
        analyse({"svg_text": "<svg><path"}, 32)
        raise AssertionError("invalid XML accepted")
    except ValueError:
        pass
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "f.json"
        analyse({"svg_text": svg}, 64, features_out=str(out))
        assert json.loads(out.read_text())["components"]
        try:
            analyse({"svg_text": svg}, 64, features_out=str(out))
            raise AssertionError("overwrote without force")
        except FileExistsError:
            pass
    return {"self_test": "PASS", "checks": 8}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="an .svg file, or a JSON spec {path|svg_text, allow_external_refs}")
    ap.add_argument("--input", dest="input_flag", help="same as the positional input")
    ap.add_argument("--size", type=int, default=256, help="pixels on the longest side for the optical measures (default 256)")
    ap.add_argument("--features-out", help="write normalised component features for topology_correspondence.py")
    ap.add_argument("--preview", help="write the rendered mark on white as a PNG")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace existing output files")
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        ip = a.input_flag or a.input
        if not ip:
            ap.error("provide an SVG or JSON spec, or --self-test")
        p = Path(ip)
        if p.suffix.lower() == ".json":
            spec = core.load_json(p)
            if spec.get("path") and not Path(spec["path"]).is_absolute():
                spec["path"] = str((p.parent / spec["path"]).resolve())
        else:
            spec = {"path": str(p)}
        if a.size < 16 or a.size > 4096:
            raise ValueError("--size must be between 16 and 4096")
        report = analyse(spec, a.size, a.features_out, a.preview, a.force)
        if a.output:
            core.write_text(a.output, json.dumps(report, indent=2, default=core._json_default) + "\n", a.force, [ip])
        print(json.dumps(report, indent=2, default=core._json_default))
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
