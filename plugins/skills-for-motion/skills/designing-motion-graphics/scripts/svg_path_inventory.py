#!/usr/bin/env python3
"""Parse an SVG and report what a morph, animation or hand-off depends on.

The XML is parsed, every path's data is tokenised and flattened (arcs become cubics), and the report gives per
path: subpaths, closure, winding, start point, segment mix, length and bounds in the element's own space and in
the root's space after every ancestor transform. It also builds the reference graph (use, gradients, clips,
masks, filters, markers, CSS url()), flags unresolved or external references, nested or skewed transforms, an
unclosed filled subpath, and animation elements whose keyTimes do not match their values.

Input is a JSON spec, {"path": "file.svg"} or {"svg_text": "<svg ...>"}, or --svg FILE. Exit 0 for PASS or WARN,
1 for FAIL, 2 for invalid input. The report is printed on stdout; --output also writes it (--force to replace).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "svg_path_inventory"
SELF_TEST_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' xmlns:xlink='http://www.w3.org/1999/xlink' viewBox='0 0 100 60'>"
    "<defs><linearGradient id='g'><stop offset='0' stop-color='#000'/></linearGradient>"
    "<clipPath id='c'><rect width='50' height='50'/></clipPath><path id='unused' d='M0 0h1'/></defs>"
    "<g transform='translate(10 5) scale(2)'><path id='mark' fill='url(#g)' clip-path='url(#c)' "
    "d='M0 0 L10 0 L10 10 Z M2 2 L2 8 L8 8 Z'/>"
    "<path id='arc' d='M20 0 A10 10 0 1 1 20 20' stroke='#000' fill='none'/></g>"
    "<use xlink:href='#mark'/><use href='#missing'/>"
    "<animate attributeName='opacity' values='0;1;0' keyTimes='0;1' dur='1s'/>"
    "<text x='5' y='55'>OK</text><title>Demo</title></svg>"
)

_REF_ATTRS = ("clip-path", "mask", "filter", "marker-start", "marker-mid", "marker-end", "fill", "stroke", "style")
_URL = re.compile(r"url\(\s*['\"]?#([^)'\"\s]+)['\"]?\s*\)")


def _local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def _href(el):
    for k, v in el.attrib.items():
        if k == "href" or k.endswith("}href"):
            return v
    return None


def _viewbox(text):
    if text is None:
        return None
    parts = [p for p in re.split(r"[\s,]+", text.strip()) if p]
    if len(parts) != 4:
        raise ValueError(f"viewBox needs four numbers, got {text!r}")
    vb = [float(p) for p in parts]
    if vb[2] <= 0 or vb[3] <= 0:
        raise ValueError("viewBox width and height must be positive")
    return vb


def _length_attr(text):
    if text is None:
        return None
    m = re.fullmatch(r"\s*([-+]?(?:\d+\.?\d*|\.\d+))\s*(px|pt|em|%|)?\s*", text)
    return float(m.group(1)) if m and m.group(2) in ("", "px", None) else None


def inventory(svg_text):
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        raise ValueError(f"invalid SVG XML: {exc}")
    if _local(root.tag) != "svg":
        raise ValueError("root element is not <svg>")
    parent = {c: p for p in root.iter() for c in p}
    findings = []
    ids, dup = {}, []
    for el in root.iter():
        i = el.attrib.get("id")
        if i:
            if i in ids:
                dup.append(i)
            ids[i] = _local(el.tag)
    for i in dict.fromkeys(dup):
        findings.append(core.finding("FAIL", "duplicate-id", f"id {i!r} is used more than once", id=i))

    def matrix_for(el):
        chain = []
        cur = el
        while cur is not None:
            chain.append(cur)
            cur = parent.get(cur)
        m = np.eye(3)
        for node in reversed(chain):
            t = node.attrib.get("transform")
            if t:
                m = m @ core.parse_transform(t)
        return m, sum(1 for n in chain if n.attrib.get("transform"))

    paths, transforms, texts, titles, descs, anims, external, images = [], [], [], [], [], [], [], []
    for el in root.iter():
        tag = _local(el.tag)
        eid = el.attrib.get("id")
        if el.attrib.get("transform"):
            try:
                parts = core.matrix_parts(core.parse_transform(el.attrib["transform"]))
            except Exception as exc:
                findings.append(core.finding("FAIL", "bad-transform", f"unparsable transform on {tag} {eid or ''}: {exc}"))
                parts = None
            transforms.append({"tag": tag, "id": eid, "transform": el.attrib["transform"], "parts": parts})
        h = _href(el)
        if h and ("://" in h or h.startswith("//")):
            external.append({"tag": tag, "id": eid, "href": h})
        if tag == "image" and h:
            images.append({"id": eid, "embedded": h.startswith("data:"), "href": h if not h.startswith("data:") else "data:...",
                           "width": el.attrib.get("width"), "height": el.attrib.get("height")})
        if tag == "path":
            d = el.attrib.get("d", "")
            try:
                subs = core.parse_path(d)
            except core.PathError as exc:
                findings.append(core.finding("FAIL", "bad-path-data", f"path {eid or '(no id)'}: {exc}", id=eid))
                paths.append({"id": eid, "error": str(exc), "d_length": len(d)})
                continue
            m, depth = matrix_for(el)
            rows, all_local, all_world = [], [], []
            fill = el.attrib.get("fill")
            for k, sub in enumerate(subs):
                pts = core.flatten_subpath(sub, 0.05)
                world = core.apply_matrix(m, pts)
                area = core.signed_area(pts) if len(pts) >= 3 else 0.0
                kinds = {}
                for seg in sub["segments"]:
                    kinds[seg[0]] = kinds.get(seg[0], 0) + 1
                rows.append({"index": k, "closed": sub["closed"], "start": [round(sub["start"][0], 4), round(sub["start"][1], 4)],
                             "segments": kinds, "arc_commands": sub["arc_count"], "area": round(area, 4),
                             "winding_on_screen": ("clockwise" if area > 0 else "counterclockwise" if area < 0 else "none"),
                             "length": round(core.polyline_length(pts, sub["closed"]), 4),
                             "self_intersections": len(core.self_intersections(pts, True)) if len(pts) >= 4 and sub["closed"] else None})
                all_local.append(pts)
                all_world.append(world)
                if not sub["closed"] and fill not in ("none",) and len(sub["segments"]) > 1 and el.attrib.get("stroke") is None:
                    findings.append(core.finding("WARN", "open-filled-subpath", f"path {eid or '(no id)'} subpath {k} is open but filled; a morph treats it as closed by an implicit edge", id=eid, subpath=k))
            local_all = np.vstack(all_local) if all_local else np.zeros((0, 2))
            world_all = np.vstack(all_world) if all_world else np.zeros((0, 2))
            parts = core.matrix_parts(m)
            non_uniform = abs(parts["sx"] - abs(parts["sy"])) > 1e-6 * max(1.0, parts["sx"]) or abs(m[0, 0] * m[0, 1] + m[1, 0] * m[1, 1]) > 1e-6
            if depth >= 3:
                findings.append(core.finding("WARN", "nested-transforms", f"path {eid or '(no id)'} sits under {depth} transforms; resolve them before animating or morphing", id=eid, depth=depth))
            if non_uniform and depth:
                findings.append(core.finding("WARN", "skew-or-nonuniform-scale", f"path {eid or '(no id)'} is under a non-uniform scale or skew; stroke widths and rotation will distort", id=eid))
            cmds = sub_cmds = [c for s in subs for c in s["commands"]]
            paths.append({"id": eid, "commands": cmds, "command_count": len(cmds), "closed": any(s["closed"] for s in subs),
                          "d_length": len(d), "subpath_count": len(subs), "subpaths": rows,
                          "bbox_local": [round(v, 3) for v in core.bbox(local_all)] if len(local_all) else None,
                          "bbox_root": [round(v, 3) for v in core.bbox(world_all)] if len(world_all) else None,
                          "effective_transform": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in parts.items()},
                          "transform_depth": depth})
        if tag in ("animate", "animateTransform", "animateMotion", "set"):
            info = {"tag": tag, "id": eid, "attribute": el.attrib.get("attributeName"), "dur": el.attrib.get("dur"),
                    "repeatCount": el.attrib.get("repeatCount"), "begin": el.attrib.get("begin")}
            vals = el.attrib.get("values")
            kt = el.attrib.get("keyTimes")
            ks = el.attrib.get("keySplines")
            if vals and kt:
                nv = len([v for v in vals.split(";") if v.strip() != ""])
                nk = len([v for v in kt.split(";") if v.strip() != ""])
                if nv != nk:
                    findings.append(core.finding("FAIL", "keytimes-count", f"{tag} {eid or ''}: {nk} keyTimes for {nv} values", id=eid))
                if ks and el.attrib.get("calcMode") == "spline":
                    nspl = len([v for v in ks.split(";") if v.strip() != ""])
                    if nspl != nv - 1:
                        findings.append(core.finding("FAIL", "keysplines-count", f"{tag} {eid or ''}: {nspl} keySplines for {nv} values (needs {nv - 1})", id=eid))
            anims.append(info)
        if tag == "text":
            texts.append("".join(el.itertext()).strip())
        if tag == "title":
            titles.append("".join(el.itertext()).strip())
        if tag == "desc":
            descs.append("".join(el.itertext()).strip())

    # reference graph
    refs = []
    for el in root.iter():
        tag = _local(el.tag)
        eid = el.attrib.get("id")
        h = _href(el)
        if h and h.startswith("#"):
            refs.append({"from": eid or tag, "to": h[1:], "via": "href", "tag": tag})
        for attr in _REF_ATTRS:
            v = el.attrib.get(attr)
            if v:
                for m in _URL.finditer(v):
                    refs.append({"from": eid or tag, "to": m.group(1), "via": attr, "tag": tag})
        if tag == "style" and el.text:
            for m in _URL.finditer(el.text):
                refs.append({"from": "style", "to": m.group(1), "via": "css", "tag": tag})
    unresolved = sorted({r["to"] for r in refs if r["to"] not in ids})
    for u in unresolved:
        findings.append(core.finding("FAIL", "unresolved-reference", f"reference to #{u} has no target", target=u))
    used = {r["to"] for r in refs}
    in_defs = set()
    for d in root.iter():
        if _local(d.tag) == "defs":
            in_defs |= {c.attrib["id"] for c in d.iter() if c.attrib.get("id")}
    unused = sorted(i for i in in_defs if i not in used)
    for u in unused:
        findings.append(core.finding("WARN", "unused-definition", f"#{u} is defined in <defs> but never referenced", id=u))
    # use cycles
    graph = {}
    for r in refs:
        if r["via"] == "href" and r["tag"] == "use":
            graph.setdefault(r["from"], set()).add(r["to"])
    for start in graph:
        seen, stack = set(), [start]
        while stack:
            n = stack.pop()
            for nx in graph.get(n, ()):
                if nx == start:
                    findings.append(core.finding("FAIL", "use-cycle", f"use chain returns to {start!r}"))
                    stack = []
                    break
                if nx not in seen:
                    seen.add(nx)
                    stack.append(nx)
    for e in external:
        findings.append(core.finding("WARN", "external-reference", f"{e['tag']} refers to {e['href']}; an image-embedded SVG will not load it", **e))
    for im in images:
        if not im["embedded"]:
            findings.append(core.finding("WARN", "linked-image", f"image {im['id'] or ''} links {im['href']}; relocating the file breaks it", href=im["href"]))

    vb_text = root.attrib.get("viewBox")
    vb = None
    if vb_text is None:
        findings.append(core.finding("WARN", "missing-viewbox", "SVG has no viewBox; scaling it will not scale its contents"))
    else:
        vb = _viewbox(vb_text)
    w, h = _length_attr(root.attrib.get("width")), _length_attr(root.attrib.get("height"))
    if vb and w and h and abs((w / h) - (vb[2] / vb[3])) > 0.01 * (vb[2] / vb[3]):
        findings.append(core.finding("WARN", "aspect-mismatch", f"width/height ratio {w / h:.3f} differs from viewBox ratio {vb[2] / vb[3]:.3f}; preserveAspectRatio decides the letterboxing"))
    if not titles and not root.attrib.get("aria-label") and not root.attrib.get("aria-labelledby"):
        findings.append(core.finding("WARN", "no-accessible-name", "no <title> or aria-label; the graphic has no text alternative"))
    # morph signatures
    signature = [{"id": p.get("id"), "subpaths": p.get("subpath_count"), "closed": [s["closed"] for s in p.get("subpaths", [])],
                  "winding": [s["winding_on_screen"] for s in p.get("subpaths", [])]} for p in paths if "subpaths" in p]
    return {"tool": TOOL, "status": core.overall(findings),
            "svg": {"viewBox": vb_text, "width": root.attrib.get("width"), "height": root.attrib.get("height"),
                    "paths": paths, "transforms": transforms, "ids": ids, "duplicate_ids": sorted(set(dup)),
                    "external_refs": external, "images": images, "animation_elements": anims, "texts": texts,
                    "titles": titles, "descriptions": descs},
            "references": refs, "unresolved_references": unresolved, "unused_definitions": unused,
            "path_signatures": signature, "findings": findings,
            "interpretation_boundary": "A structural and geometric inventory from parsed XML and flattened path data. Browser rasterisation, fonts and filters are separate render tests; path compatibility for a morph is decided by svg_path_morph.py compat."}


def analyze(spec):
    if spec.get("path"):
        text = Path(spec["path"]).read_text(encoding="utf-8")
    elif spec.get("svg_text"):
        text = str(spec["svg_text"])
    else:
        raise ValueError("spec needs path or svg_text")
    return inventory(text)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON spec with path or svg_text (positional form)")
    ap.add_argument("--input", dest="input_flag", help="JSON spec (flag form)")
    ap.add_argument("--svg", help="inspect this SVG file directly")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--pretty", action="store_true", help="accepted for compatibility; output is always indented")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if a.svg:
            spec = {"path": a.svg}
        else:
            ip = a.input_flag or a.input
            if not ip:
                ap.error("give a JSON spec, --svg FILE or --self-test")
            spec = core.load_json(ip)
        report = analyze(spec)
        core.emit_json(report, a.output, a.force, sources=[a.svg or a.input_flag or a.input])
        return core.exit_code(report)
    except (ValueError, OSError, core.PathError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def self_test():
    rep = inventory(SELF_TEST_SVG)
    codes = {f["code"] for f in rep["findings"]}
    mark = next(p for p in rep["svg"]["paths"] if p.get("id") == "mark")
    arc = next(p for p in rep["svg"]["paths"] if p.get("id") == "arc")
    checks = {
        "two subpaths parsed": mark["subpath_count"] == 2,
        "first subpath closed by Z": mark["subpaths"][0]["closed"] is True,
        "unresolved #missing found": "unresolved-reference" in codes and rep["unresolved_references"] == ["missing"],
        "unused def found": rep["unused_definitions"] == ["unused"],
        "keyTimes mismatch found": "keytimes-count" in codes,
        "transform scaled bounds": abs(mark["bbox_root"][2] - 30.0) < 1e-6,
        "arc flattened (not regex)": arc["subpaths"][0]["arc_commands"] == 1 and abs(arc["subpaths"][0]["length"] - math.pi * 10) < 0.05,
        "status FAIL for broken refs": rep["status"] == "FAIL",
    }
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
