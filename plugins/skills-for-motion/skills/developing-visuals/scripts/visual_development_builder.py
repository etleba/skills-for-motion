#!/usr/bin/env python3
"""Build shape-language studies as SVG: families, silhouette variants, edge studies, mass blockouts, proportion ladders.

Subcommands
  shape-family         A row of forms from shape-language parameters: vertex count, angularity, taper, asymmetry, seed.
  silhouette-variants  A grid of controlled variants of one normalised polygon: positional jitter and scale jitter.
  edge-study           The same contour with hard (miter, butt), soft (round), graphic (bevel, square) and
                       broken (dashed) edge treatments, labelled.
  mass-blockout        Primary-mass blockout from three to five primitives (ellipse, box, wedge, capsule) as solid
                       masses, with the union area, centre of gravity, principal axis and the weight of each mass,
                       and an annotated copy showing them.
  proportion-ladder    One invariant fixed, one proportion varied across a ladder of variants of a three-mass figure
                       (head, body, base), each labelled with its parameter and measured proportions.

Every command writes to an explicit --output, refuses to replace an existing file without --force and never writes
over an input. Studies are made to be looked at beside the brief: they generate candidate forms, they do not choose one.

Usage
  visual_development_builder.py shape-family --count 5 --vertices 8 --angularity .8 --output family.svg [--force]
  visual_development_builder.py silhouette-variants --points "0,-40;30,30;-30,30" --count 12 --output variants.svg
  visual_development_builder.py edge-study --path-d "M0,0 C40,-40 80,40 120,0" --output edges.svg
  visual_development_builder.py mass-blockout --primitives "ellipse:200,150,60,80;ellipse:200,60,30,30;box:150,220,100,20"
        --output blockout.svg [--annotate annotated.svg] [--png blockout.png] [--report r.json]
  visual_development_builder.py proportion-ladder --vary head_ratio --range 0.2,0.6 --steps 5 --output ladder.svg
"""
from __future__ import annotations

import argparse
import html
import json
import math
import random
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402


def poly(P):
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in P)


def svg_doc(width, height, body, background=None):
    bg = f'<rect width="100%" height="100%" fill="{html.escape(background)}"/>' if background else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" width="{width:g}" height="{height:g}">{bg}{body}</svg>\n'


def shape(cx, cy, r, n, angularity, taper, asym, seed):
    rng = random.Random(seed)
    P = []
    for i in range(n):
        ang = 2 * math.pi * i / n - math.pi / 2
        mod = 1 + taper * math.cos(ang) + asym * math.sin(2 * ang)
        if angularity < 1:
            mod *= 1 + rng.uniform(-.08, .08) * (1 - angularity)
        P.append([cx + r * mod * math.cos(ang), cy + r * mod * math.sin(ang)])
    return P


def cmd_family(a):
    svgs = []
    for i in range(a.count):
        cx = (i + .5) * a.width / a.count
        P = shape(cx, a.height / 2, a.radius, a.vertices, a.angularity, a.taper, a.asymmetry, a.seed + i)
        svgs.append(f'<polygon points="{poly(P)}" fill="{html.escape(a.fill)}"/>')
    core.write_text(a.output, svg_doc(a.width, a.height, "".join(svgs)), a.force)
    return {"command": "shape-family", "output": str(Path(a.output).resolve()), "forms": a.count}


def cmd_silhouette(a):
    base = [[float(x), float(y)] for x, y in (p.split(",") for p in a.points.split(";"))]
    if len(base) < 3:
        raise ValueError("--points needs at least three x,y pairs")
    rng = random.Random(a.seed)
    groups = []
    cols, cellw = a.columns, a.width / a.columns
    for i in range(a.count):
        dx, dy = (i % cols) * cellw + cellw / 2, (i // cols) * a.cell_h + a.cell_h / 2
        scale = 1 + rng.uniform(-a.scale_jitter, a.scale_jitter)
        P = [[dx + x * scale + rng.uniform(-a.jitter, a.jitter), dy + y * scale + rng.uniform(-a.jitter, a.jitter)] for x, y in base]
        groups.append(f'<polygon points="{poly(P)}" fill="{html.escape(a.fill)}"/>')
    rows = math.ceil(a.count / cols)
    core.write_text(a.output, svg_doc(a.width, rows * a.cell_h, "".join(groups)), a.force)
    return {"command": "silhouette-variants", "output": str(Path(a.output).resolve()), "variants": a.count}


def cmd_edge(a):
    styles = [("hard", "stroke-linejoin:miter;stroke-linecap:butt"), ("soft", "stroke-linejoin:round;stroke-linecap:round"),
              ("graphic", "stroke-linejoin:bevel;stroke-linecap:square"), ("broken", f"stroke-dasharray:{a.dash},{a.gap}")]
    y, elems = 40, []
    for name, style in styles:
        elems.append(f'<path d="{html.escape(a.path_d)}" transform="translate(20,{y})" fill="none" stroke="{html.escape(a.stroke)}" '
                     f'stroke-width="{a.width_px}" style="{style}"/><text x="20" y="{y - 10}" font-size="12">{name}</text>')
        y += a.row
    core.write_text(a.output, svg_doc(a.canvas_width, y, "".join(elems), "#ffffff"), a.force)
    return {"command": "edge-study", "output": str(Path(a.output).resolve()), "treatments": [s[0] for s in styles]}


# ---------------------------------------------------------------- mass blockout
def parse_primitives(text):
    prims = []
    for item in text.split(";"):
        item = item.strip()
        if not item:
            continue
        kind, _, rest = item.partition(":")
        vals = [float(v) for v in rest.split(",")]
        need = {"ellipse": 4, "box": 4, "capsule": 4, "wedge": 6}.get(kind)
        if need is None or len(vals) != need:
            raise ValueError(f"bad primitive {item!r}: use ellipse:cx,cy,rx,ry | box:x,y,w,h | capsule:x,y,w,h | wedge:x1,y1,x2,y2,x3,y3")
        prims.append((kind, vals))
    if not prims:
        raise ValueError("--primitives is empty")
    return prims


def prim_svg(kind, v, fill):
    if kind == "ellipse":
        return f'<ellipse cx="{v[0]}" cy="{v[1]}" rx="{v[2]}" ry="{v[3]}" fill="{fill}"/>'
    if kind == "box":
        return f'<rect x="{v[0]}" y="{v[1]}" width="{v[2]}" height="{v[3]}" fill="{fill}"/>'
    if kind == "capsule":
        return f'<rect x="{v[0]}" y="{v[1]}" width="{v[2]}" height="{v[3]}" rx="{min(v[2], v[3]) / 2}" fill="{fill}"/>'
    return f'<polygon points="{v[0]},{v[1]} {v[2]},{v[3]} {v[4]},{v[5]}" fill="{fill}"/>'


def prim_mask(kind, v, w, h):
    from PIL import Image, ImageDraw
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    if kind == "ellipse":
        d.ellipse((v[0] - v[2], v[1] - v[3], v[0] + v[2] - 1, v[1] + v[3] - 1), fill=255)
    elif kind == "box":
        d.rectangle((v[0], v[1], v[0] + v[2] - 1, v[1] + v[3] - 1), fill=255)
    elif kind == "capsule":
        d.rounded_rectangle((v[0], v[1], v[0] + v[2] - 1, v[1] + v[3] - 1), radius=min(v[2], v[3]) / 2, fill=255)
    else:
        d.polygon([(v[0], v[1]), (v[2], v[3]), (v[4], v[5])], fill=255)
    return np.asarray(img) > 127


def cmd_blockout(a):
    prims = parse_primitives(a.primitives)
    w, h = a.width, a.height
    masks = [prim_mask(k, v, w, h) for k, v in prims]
    union = np.logical_or.reduce(masks)
    props = core.mask_properties(union)
    areas = [int(m.sum()) for m in masks]
    cx, cy = props["centroid"]
    ang = math.radians(props["principal_axis_deg"])
    findings = []
    if len(prims) > 6:
        findings.append(core.finding("WARN", "too-many-masses", f"{len(prims)} masses", "a blockout is an exercise in few masses; merge pieces until three to five remain"))
    if len(prims) < 2:
        findings.append(core.finding("WARN", "single-mass", "one mass gives no hierarchy to judge", "add the secondary mass or accept a deliberately single read"))
    if max(areas) / max(sum(areas), 1) > 0.85 and len(prims) > 1:
        findings.append(core.finding("WARN", "one-mass-dominates", "one mass holds more than 85% of the area", "the others will read as detail; enlarge them or drop them from the blockout"))
    body = "".join(prim_svg(k, v, a.fill) for k, v in prims)
    core.write_text(a.output, svg_doc(w, h, body, "#ffffff"), a.force)
    out = {"command": "mass-blockout", "output": str(Path(a.output).resolve()), "canvas": [w, h], "masses": len(prims),
           "mass_area_fractions": [round(x / max(sum(areas), 1), 4) for x in areas], "union_area": int(union.sum()), "overlap_area": int(sum(areas) - union.sum()),
           "centre_of_gravity": [round(cx, 2), round(cy, 2)], "bbox": props["bbox"], "principal_axis_deg": round(props["principal_axis_deg"], 2),
           "eccentricity": round(props["eccentricity"], 3), "mirror_symmetry": round(props["mirror_symmetry"], 3), "holes": props["holes"],
           "findings": findings, "status": core.status_of(findings)}
    if a.annotate:
        r = max(props["bbox"][2], props["bbox"][3]) * 0.6
        extra = (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="#e11d48"/><line x1="{cx - r * math.cos(ang):.1f}" y1="{cy - r * math.sin(ang):.1f}" '
                 f'x2="{cx + r * math.cos(ang):.1f}" y2="{cy + r * math.sin(ang):.1f}" stroke="#e11d48" stroke-width="2" stroke-dasharray="6 4"/>'
                 f'<rect x="{props["bbox"][0]}" y="{props["bbox"][1]}" width="{props["bbox"][2]}" height="{props["bbox"][3]}" fill="none" stroke="#2563eb" stroke-width="1"/>'
                 f'<line x1="{cx:.1f}" y1="{props["bbox"][1]}" x2="{cx:.1f}" y2="{props["bbox"][1] + props["bbox"][3]}" stroke="#16a34a" stroke-width="1" stroke-dasharray="2 3"/>')
        core.write_text(a.annotate, svg_doc(w, h, prims_body(prims, a.fill, 0.85) + extra, "#ffffff"), a.force)
        out["annotated"] = str(Path(a.annotate).resolve())
    if a.png:
        core.save_image(core.array_to_image(np.where(union, 0, 255).astype(np.uint8)), a.png, a.force)
        out["png"] = str(Path(a.png).resolve())
    return out


def prims_body(prims, fill, opacity):
    return f'<g opacity="{opacity}">' + "".join(prim_svg(k, v, fill) for k, v in prims) + "</g>"


# ---------------------------------------------------------------- proportion ladder
FIG = {"head_ratio": 0.35, "body_width": 60.0, "height": 90.0, "taper": 0.0, "base_flare": 1.25, "base_height": 18.0}


def figure_prims(p, cx, base_y):
    head_d = p["head_ratio"] * p["height"]
    body_top = base_y - p["base_height"] - p["height"]
    bw = p["body_width"]
    top_w = bw * (1 - p["taper"])
    body_poly = [(cx - top_w / 2, body_top), (cx + top_w / 2, body_top), (cx + bw / 2, base_y - p["base_height"]), (cx - bw / 2, base_y - p["base_height"])]
    base_poly = [(cx - bw * p["base_flare"] / 2, base_y), (cx + bw * p["base_flare"] / 2, base_y), (cx + bw / 2, base_y - p["base_height"]), (cx - bw / 2, base_y - p["base_height"])]
    head = (cx, body_top - head_d * 0.4, head_d / 2)
    return head, body_poly, base_poly


def cmd_ladder(a):
    if a.vary not in FIG:
        raise ValueError(f"--vary must be one of {', '.join(FIG)}")
    if a.values:
        values = [float(v) for v in a.values.split(",")]
    else:
        lo, hi = (float(v) for v in a.range.split(","))
        values = list(np.linspace(lo, hi, a.steps))
    if len(values) < 3:
        raise ValueError("a ladder needs at least three values")
    cell_w, cell_h = 160, 220
    items, rows = [], []
    for i, val in enumerate(values):
        p = {**FIG, a.vary: float(val)}
        cx = cell_w * i + cell_w / 2
        head, body, base = figure_prims(p, cx, cell_h - 30)
        items.append(f'<circle cx="{head[0]:.1f}" cy="{head[1]:.1f}" r="{head[2]:.1f}" fill="{a.fill}"/><polygon points="{poly(body)}" fill="{a.fill}"/>'
                     f'<polygon points="{poly(base)}" fill="{a.fill}"/><text x="{cx - 28:.0f}" y="{cell_h - 8}" font-size="12">{a.vary} {val:.3g}</text>')
        ys = [head[1] - head[2]] + [q[1] for q in body + base]
        xs = [head[0] - head[2], head[0] + head[2]] + [q[0] for q in body + base]
        rows.append({a.vary: round(float(val), 4), "height_px": round(max(ys[1:]) - ys[0], 2), "width_px": round(max(xs) - min(xs), 2),
                     "aspect": round((max(xs) - min(xs)) / (max(ys[1:]) - ys[0]), 3)})
    core.write_text(a.output, svg_doc(cell_w * len(values), cell_h, "".join(items), "#ffffff"), a.force)
    return {"command": "proportion-ladder", "output": str(Path(a.output).resolve()), "varied": a.vary, "held": {k: v for k, v in FIG.items() if k != a.vary},
            "variants": rows}


# ---------------------------------------------------------------- self-test
def self_test():
    checks = 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        ns = argparse.Namespace(count=4, vertices=8, angularity=.8, taper=.08, asymmetry=.04, radius=40, seed=1, width=600, height=160, fill="#111827",
                                output=str(td / "f.svg"), force=False)
        assert cmd_family(ns)["forms"] == 4
        ET.parse(td / "f.svg")
        assert len(shape(0, 0, 10, 8, 1, 0, 0, 1)) == 8
        checks += 2
        try:
            cmd_family(ns)
            raise AssertionError("existing output was overwritten")
        except FileExistsError:
            checks += 1
        sv = argparse.Namespace(points="0,-40;30,30;-30,30", count=6, columns=3, cell_h=120, width=450, jitter=3, scale_jitter=.05, seed=2, fill="#111", output=str(td / "s.svg"), force=False)
        assert cmd_silhouette(sv)["variants"] == 6
        es = argparse.Namespace(path_d="M0,0 C40,-40 80,40 120,0", stroke="#111", width_px=8, dash=16, gap=10, row=100, canvas_width=300, output=str(td / "e.svg"), force=False)
        assert len(cmd_edge(es)["treatments"]) == 4
        ET.parse(td / "s.svg")
        ET.parse(td / "e.svg")
        checks += 3
        bo = argparse.Namespace(primitives="ellipse:100,100,30,40;box:20,20,20,20;box:150,150,20,20", width=240, height=240, fill="#111", output=str(td / "b.svg"),
                                annotate=str(td / "ba.svg"), png=str(td / "b.png"), force=False)
        rep = cmd_blockout(bo)
        assert rep["overlap_area"] == 0 and abs(sum(rep["mass_area_fractions"]) - 1) < 1e-3
        ell = rep["mass_area_fractions"][0]
        assert abs(ell - (math.pi * 30 * 40) / (math.pi * 30 * 40 + 800)) < 0.01, ell
        single = cmd_blockout(argparse.Namespace(**{**vars(bo), "primitives": "ellipse:120,120,40,60", "output": str(td / "o.svg"), "annotate": None, "png": None}))
        assert abs(single["centre_of_gravity"][0] - 120) < 0.6 and abs(single["centre_of_gravity"][1] - 120) < 0.6 and abs(single["mirror_symmetry"] - 1) < 0.02
        checks += 3
        ld = argparse.Namespace(vary="head_ratio", values=None, range="0.2,0.6", steps=5, fill="#111", output=str(td / "l.svg"), force=False)
        rep = cmd_ladder(ld)
        assert len(rep["variants"]) == 5 and rep["variants"][0]["height_px"] < rep["variants"][-1]["height_px"]
        ET.parse(td / "l.svg")
        checks += 2
        try:
            parse_primitives("star:1,2")
            raise AssertionError("unknown primitive accepted")
        except ValueError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sp = ap.add_subparsers(dest="cmd")

    def out(p, required=True):
        p.add_argument("--output", required=required, help="SVG file to write (refused if it exists unless --force)")
        p.add_argument("--force", action="store_true", help="replace existing output files")
        p.add_argument("--report", help="also write the JSON report here")
    p = sp.add_parser("shape-family", help="a row of forms from shape-language parameters")
    for n, t, d in (("--count", int, 5), ("--vertices", int, 8), ("--angularity", float, .8), ("--taper", float, .08), ("--asymmetry", float, .04),
                    ("--radius", float, 60), ("--seed", int, 1), ("--width", int, 900), ("--height", int, 240)):
        p.add_argument(n, type=t, default=d)
    p.add_argument("--fill", default="#111827")
    out(p)
    p.set_defaults(fn=cmd_family)
    p = sp.add_parser("silhouette-variants", help="controlled variants of a normalised polygon")
    p.add_argument("--points", required=True, help="x,y;x,y;... a polygon centred on 0,0")
    for n, t, d in (("--count", int, 12), ("--columns", int, 4), ("--cell-h", float, 180), ("--width", float, 800), ("--jitter", float, 4),
                    ("--scale-jitter", float, .08), ("--seed", int, 1)):
        p.add_argument(n, type=t, default=d)
    p.add_argument("--fill", default="#111827")
    out(p)
    p.set_defaults(fn=cmd_silhouette)
    p = sp.add_parser("edge-study", help="one contour, four edge treatments")
    p.add_argument("--path-d", required=True, help="SVG path data")
    p.add_argument("--stroke", default="#111827")
    for n, t, d in (("--width-px", float, 8), ("--dash", float, 16), ("--gap", float, 10), ("--row", float, 100), ("--canvas-width", int, 800)):
        p.add_argument(n, type=t, default=d)
    out(p)
    p.set_defaults(fn=cmd_edge)
    p = sp.add_parser("mass-blockout", help="solid primary masses with centre of gravity and axis")
    p.add_argument("--primitives", required=True, help="ellipse:cx,cy,rx,ry;box:x,y,w,h;capsule:x,y,w,h;wedge:x1,y1,x2,y2,x3,y3")
    p.add_argument("--width", type=int, default=400)
    p.add_argument("--height", type=int, default=400)
    p.add_argument("--fill", default="#111827")
    p.add_argument("--annotate", help="annotated SVG with the centre of gravity (red), principal axis and bounding box")
    p.add_argument("--png", help="solid silhouette PNG for use with the silhouette and value tools")
    out(p)
    p.set_defaults(fn=cmd_blockout)
    p = sp.add_parser("proportion-ladder", help="one proportion varied across a ladder of variants")
    p.add_argument("--vary", required=True, help="head_ratio, body_width, height, taper, base_flare or base_height")
    p.add_argument("--values", help="comma-separated values")
    p.add_argument("--range", default="0.2,0.6", help="lo,hi when --values is not given")
    p.add_argument("--steps", type=int, default=5)
    p.add_argument("--fill", default="#111827")
    out(p)
    p.set_defaults(fn=cmd_ladder)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        self_test()
        return 0
    if not getattr(a, "cmd", None):
        ap.error("choose a command or --self-test")
    try:
        result = a.fn(a)
        result.setdefault("tool", "visual_development_builder")
        result.setdefault("status", "PASS")
        core.emit_json(result, a.report, a.force)
        return core.exit_code(result)
    except (ValueError, FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
