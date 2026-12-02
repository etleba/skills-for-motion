#!/usr/bin/env python3
"""Split an SVG logo or symbol into reusable animation layers without losing styles or alignment, and verify the result.

Each layer is a complete SVG: the original root element (viewBox, size, namespaces), every <defs> and <style>
block, and only the pruned branch of the original tree that leads to the layer's elements. The ancestors that
carry transforms, inherited fills, classes and clip or mask references are kept as they were, so styling and
position cannot drift. `split` then renders the original and the stack of layers at the same size and reports
the difference, so a layer set is accepted on pixels and not on structure.

  split   write layer-NN-<name>.svg files and layers.json (bounds, area, pivots) into --outdir, then verify
  verify  re-render a layer set from layers.json against the original (use after editing layer files)

Units of a layer (--by): drawables (each path or shape, default), groups (each top-level element), or ids
(each element named in --ids; drawables between named elements stay together as residual layers).
Live <text> becomes a layer but is not rendered here: verification then covers the geometry only and says so.
Exit: 0 PASS or WARN, 1 verification FAIL, 2 invalid input.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402

TOOL = "svg_mark_layers"
KEEP_ALWAYS = {"defs", "style", "lineargradient", "radialgradient", "clippath", "mask", "pattern", "filter", "marker", "symbol"}

for prefix, uri in (("", core.SVG_NS), ("xlink", core.XLINK_NS), ("inkscape", "http://www.inkscape.org/namespaces/inkscape"),
                    ("sodipodi", "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"),
                    ("dc", "http://purl.org/dc/elements/1.1/"), ("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#")):
    ET.register_namespace(prefix, uri)


def leaves(doc):
    """(element, ancestors) for every paintable leaf in paint order: shapes, <use> and <text>."""
    out = []

    def walk(el, anc):
        name = core.local(el.tag)
        if name in core.NON_RENDERED:
            return
        st = doc.style_of(el, {})
        if st.get("display", "").strip() == "none":
            return
        if name in core.SHAPES or name in ("use", "text", "image"):
            out.append((el, anc))
            return
        for c in list(el):
            if isinstance(c.tag, str):
                walk(c, anc + [el])

    walk(doc.root, [])
    return out


def assign_units(doc, items, by, ids):
    """Group paintable leaves into layers. Returns [(name, leaf elements, target elements to keep whole)]."""
    top = [c for c in doc.root if isinstance(c.tag, str)]
    keyed = []
    for idx, (el, anc) in enumerate(items):
        if by == "drawables":
            keyed.append((el.get("id") or f"{core.local(el.tag)}-{idx + 1}", el))
        elif by == "groups":
            holder = next(x for x in anc + [el] if x in top)
            keyed.append((holder.get("id") or f"{core.local(holder.tag)}-{top.index(holder) + 1}", holder))
        else:
            chosen = next((x for x in anc + [el] if x.get("id") in ids), None)
            keyed.append((chosen.get("id"), chosen) if chosen is not None else (None, None))
    layers = []
    for (key, holder), (el, _) in zip(keyed, items):
        last = layers[-1] if layers else None
        if last is not None and by != "drawables" and (
                (key is None and last["key"] is None) or (key is not None and last["holder"] is holder)):
            last["leaves"].append(el)
            continue
        layers.append({"key": key, "holder": holder, "leaves": [el]})
    out, residual = [], 0
    for L in layers:
        name = L["key"]
        if name is None:
            residual += 1
            name = f"rest-{residual}"
        targets = [L["holder"]] if (L["holder"] is not None and by != "drawables") else L["leaves"]
        out.append((name, L["leaves"], targets))
    return out

def build_layer_svg(doc, targets):
    """Serialise the root with only the branches leading to `targets` (kept whole) plus defs and styles."""
    parent = {c: p for p in doc.root.iter() for c in p}
    keep = set()
    for t in targets:
        keep.add(t)
        n = t
        while n in parent:
            n = parent[n]
            keep.add(n)
    refs = set()
    for t in targets:
        for el in t.iter():
            if core.local(el.tag) == "use":
                tgt = doc.href(el)
                if tgt is not None:
                    refs.add(tgt)
    extra = [r for r in refs if r not in keep and not any(core.local(a.tag) in KEEP_ALWAYS for a in _ancestors(parent, r))]

    def clone(el, whole):
        if whole:
            return copy.deepcopy(el)
        new = ET.Element(el.tag, dict(el.attrib))
        new.text = el.text if core.local(el.tag) in ("style",) else None
        for ch in list(el):
            if not isinstance(ch.tag, str):
                continue
            name = core.local(ch.tag)
            if ch in keep:
                new.append(clone(ch, ch in targets))
            elif name in KEEP_ALWAYS:
                new.append(copy.deepcopy(ch))
        return new

    root = clone(doc.root, False)
    if extra:
        defs = ET.SubElement(root, f"{{{core.SVG_NS}}}defs")
        for r in extra:
            defs.append(copy.deepcopy(r))
    return ET.tostring(root, encoding="unicode")


def _ancestors(parent, el):
    out = []
    while el in parent:
        el = parent[el]
        out.append(el)
    return out


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def render_stack(layer_texts, size, ref_doc):
    """Composite layers in order (premultiplied over) at the original's aspect; returns uint8 straight RGBA."""
    vb = ref_doc.view_box
    w = size if vb[2] >= vb[3] else int(round(size * vb[2] / vb[3]))
    h = int(round(w * vb[3] / vb[2]))
    canvas = core.Canvas(w, h)
    texts_unrendered = 0
    for text in layer_texts:
        doc = core.parse_svg(text)
        arr = core.render_doc(doc, w, h)
        if doc.hazards:
            texts_unrendered += sum(1 for hz in doc.hazards if hz["tag"] == "text")
        layer = core.Canvas(w, h)
        a = arr[..., 3:4].astype(np.float32) / 255
        layer.px = np.concatenate([arr[..., :3].astype(np.float32) / 255 * a, a], axis=-1)
        canvas.composite(layer)
    px = canvas.px
    a = px[..., 3:4]
    rgb = np.where(a > 1e-9, px[..., :3] / np.maximum(a, 1e-9), 0)
    return np.clip(np.round(np.concatenate([rgb, a], axis=-1) * 255), 0, 255).astype(np.uint8), (w, h)


def compare(original, stack, tolerance):
    a = original.astype(np.float32)
    b = stack.astype(np.float32)
    # compare premultiplied so transparent pixels do not count their hidden colour
    pa, pb = a[..., :3] * a[..., 3:4] / 255, b[..., :3] * b[..., 3:4] / 255
    d = np.maximum(np.abs(pa - pb).max(axis=2), np.abs(a[..., 3] - b[..., 3]))
    return {"max_diff": float(d.max()), "mean_diff": float(d.mean()), "pixels_over_tolerance": int((d > tolerance).sum()),
            "tolerance": tolerance, "pixels": int(d.size)}


def verify_set(original_doc, layer_texts, size, tolerance, findings):
    ref = core.render_doc(original_doc, size if original_doc.view_box[2] >= original_doc.view_box[3]
                          else int(round(size * original_doc.view_box[2] / original_doc.view_box[3])))
    stack, (w, h) = render_stack(layer_texts, size, original_doc)
    if ref.shape != stack.shape:
        raise ValueError(f"original renders {ref.shape[:2]}, layers render {stack.shape[:2]}")
    result = compare(ref, stack, tolerance)
    if original_doc.hazards:
        unrendered = sorted({h["tag"] for h in original_doc.hazards})
        findings.append(core.finding("WARN", "partial-verification", "these features are not rendered by this tool, so they are outside the pixel check",
                                     features=unrendered))
    if result["pixels_over_tolerance"] == 0:
        findings.append(core.finding("PASS", "stack-equals-original", f"the layer stack matches the original within {tolerance}/255 at {w}x{h}"))
    else:
        findings.append(core.finding("FAIL", "stack-differs", "the layer stack does not reproduce the original; an ancestor effect (group opacity, mask, blend) "
                                     "applies across layers, or a reference was lost",
                                     fix="split by groups so the effect stays inside one layer, or move the effect onto each layer", **result))
    return result


def cmd_split(a):
    src = Path(a.input)
    doc = core.parse_svg(src)
    items = leaves(doc)
    if not items:
        raise ValueError("no paintable elements to split")
    ids = {i.strip() for i in (a.ids or "").split(",") if i.strip()}
    if a.by == "ids":
        if not ids:
            raise ValueError("--by ids needs --ids a,b,c")
        missing = sorted(i for i in ids if i not in doc.ids)
        if missing:
            raise ValueError(f"ids not found in the SVG: {missing}")
    units = assign_units(doc, items, a.by, ids)
    outdir = Path(a.outdir)
    findings, rows, texts = [], [], []
    seen = {}
    for n, (name, leaf_list, targets) in enumerate(units, 1):
        slug = "".join(c if c.isalnum() or c in "-_" else "-" for c in str(name))[:40]
        seen[slug] = seen.get(slug, 0) + 1
        fname = f"layer-{n:02d}-{slug}.svg"
        text = build_layer_svg(doc, targets)
        texts.append(text)
        ldoc = core.parse_svg(text)
        arr = core.render_doc(ldoc, a.size)
        al = core.alpha_of(arr)
        row = {"file": fname, "name": name, "order": n, "elements": [e.get("id") or core.local(e.tag) for e in leaf_list],
               "tags": sorted({core.local(e.tag) for e in leaf_list})}
        if al.any():
            b = core.mask_bounds(al > 0.02)
            vb = doc.view_box
            W, H = arr.shape[1], arr.shape[0]
            sx, sy = vb[2] / W, vb[3] / H
            cx, cy = core.mask_centroid(al)
            row["bounds"] = [vb[0] + b[0] * sx, vb[1] + b[1] * sy, vb[0] + b[2] * sx, vb[1] + b[3] * sy]
            row["pivot_bbox"] = [(row["bounds"][0] + row["bounds"][2]) / 2, (row["bounds"][1] + row["bounds"][3]) / 2]
            row["pivot_optical"] = [vb[0] + cx * sx, vb[1] + cy * sy]
            row["ink_fraction"] = float(al.mean())
        else:
            row["bounds"] = None
            findings.append(core.finding("WARN", "empty-layer", f"layer {fname} renders no ink here (text, image or unsupported paint)", layer=name))
        rows.append(row)
    findings.append(core.finding("PASS", "split", f"{len(rows)} layers from {len(items)} paintable elements, by {a.by}"))
    result = verify_set(doc, texts, a.size, a.tolerance, findings)
    status = core.overall(findings)
    # write only after verification so a failing split still leaves the evidence but is labelled in the manifest
    manifest = {"tool": TOOL, "source": src.name, "source_sha256": sha256(src.read_bytes()), "by": a.by,
                "viewBox": list(doc.view_box), "size_checked": a.size, "verification": result, "status": status, "layers": rows}
    written = []
    for row, text in zip(rows, texts):
        written.append(core.write_text(outdir / row["file"], text, a.force, [src]))
    written.append(core.write_text(outdir / "layers.json", json.dumps(manifest, indent=2) + "\n", a.force, [src]))
    return {"tool": TOOL, "status": status, "layers": rows, "verification": result, "findings": findings, "written": written}


def cmd_verify(a):
    src = Path(a.input)
    doc = core.parse_svg(src)
    manifest_path = Path(a.manifest)
    manifest = core.load_json(manifest_path)
    texts, findings = [], []
    for row in manifest["layers"]:
        p = manifest_path.parent / row["file"]
        if not p.exists():
            raise ValueError(f"layer file missing: {p}")
        texts.append(p.read_text(encoding="utf-8"))
    if sha256(src.read_bytes()) != manifest.get("source_sha256"):
        findings.append(core.finding("WARN", "source-changed", "the original differs from the file the layers were split from"))
    result = verify_set(doc, texts, a.size, a.tolerance, findings)
    return {"tool": TOOL, "status": core.overall(findings), "verification": result, "findings": findings}


SELF_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs><linearGradient id="g" x1="0" x2="1">'
            '<stop offset="0" stop-color="#e33"/><stop offset="1" stop-color="#33e"/></linearGradient></defs>'
            '<style>.ink{fill:#123}</style><g id="m" transform="translate(10 10) scale(0.8)" fill="#0a0">'
            '<circle id="a" class="ink" cx="30" cy="30" r="25"/><rect id="b" x="40" y="40" width="40" height="40" fill="url(#g)"/>'
            '<path id="c" d="M5 90L90 90" stroke="#f60" stroke-width="6" stroke-linecap="round"/></g>'
            '<g id="o" opacity="0.5"><rect x="70" y="0" width="25" height="25" fill="#000"/><rect x="82" y="12" width="18" height="25" fill="#000"/></g></svg>')


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        src = td / "mark.svg"
        src.write_text(SELF_SVG, encoding="utf-8")

        class A:
            pass

        a = A()
        a.input, a.outdir, a.by, a.ids, a.size, a.tolerance, a.force = str(src), str(td / "l1"), "groups", None, 128, 2.0, False
        r = cmd_split(a)
        assert r["status"] == "PASS" and len(r["layers"]) == 2, r["findings"]
        # drawables inside a group with opacity: the stack cannot match, and the tool must say so
        a.by, a.outdir = "drawables", str(td / "l2")
        r2 = cmd_split(a)
        assert r2["status"] == "FAIL" and any(f["code"] == "stack-differs" for f in r2["findings"]), r2["findings"]
        # splitting the first group by drawables keeps style, gradient, class and transform
        s2 = td / "mark2.svg"
        s2.write_text(SELF_SVG.replace('<g id="o" opacity="0.5">', '<g id="o">'), encoding="utf-8")
        a.input, a.outdir = str(s2), str(td / "l3")
        r3 = cmd_split(a)
        assert r3["status"] == "PASS" and len(r3["layers"]) == 5 and r3["verification"]["pixels_over_tolerance"] == 0, r3["findings"]
        layer_a = (td / "l3" / r3["layers"][0]["file"]).read_text(encoding="utf-8")
        assert "scale(0.8)" in layer_a and "linearGradient" in layer_a and 'class="ink"' in layer_a
        # an edited layer is caught by verify
        (td / "l3" / r3["layers"][0]["file"]).write_text(layer_a.replace('r="25"', 'r="10"'), encoding="utf-8")
        a.manifest = str(td / "l3" / "layers.json")
        v = cmd_verify(a)
        assert v["status"] == "FAIL"
        try:
            cmd_split(_redo(a, td))
            raise AssertionError("overwrote a layer set without --force")
        except FileExistsError:
            pass
        # ids mode: named elements are layers, the rest stay together
        a2 = A()
        a2.input, a2.outdir, a2.by, a2.ids, a2.size, a2.tolerance, a2.force = str(s2), str(td / "l4"), "ids", "b", 128, 2.0, False
        r4 = cmd_split(a2)
        assert r4["status"] == "PASS" and [row["name"] for row in r4["layers"]][1] == "b", r4["layers"]
    return {"self_test": "PASS", "checks": 9}


def _redo(a, td):
    class B:
        pass
    b = B()
    b.input, b.outdir, b.by, b.ids, b.size, b.tolerance, b.force = str(td / "mark2.svg"), str(td / "l3"), "drawables", None, 128, 2.0, False
    return b


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("split", help="split an SVG into layer files and verify the stack against the original")
    p.add_argument("input")
    p.add_argument("--outdir", required=True, help="folder for layer-NN-name.svg and layers.json")
    p.add_argument("--by", choices=["drawables", "groups", "ids"], default="drawables")
    p.add_argument("--ids", help="comma-separated element ids that become layers (with --by ids)")
    p.add_argument("--size", type=int, default=256, help="pixels on the long side for the verification render")
    p.add_argument("--tolerance", type=float, default=2.0, help="largest accepted per-pixel difference out of 255")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_split)
    p = sub.add_parser("verify", help="check an existing layer set (layers.json) against the original SVG")
    p.add_argument("input")
    p.add_argument("--manifest", required=True)
    p.add_argument("--size", type=int, default=256)
    p.add_argument("--tolerance", type=float, default=2.0)
    p.set_defaults(fn=cmd_verify)
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        if not a.cmd:
            ap.error("choose split, verify or --self-test")
        if not 16 <= a.size <= 4096:
            raise ValueError("--size must be between 16 and 4096")
        report = a.fn(a)
        print(json.dumps(report, indent=2, default=core._json_default))
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError, ET.ParseError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
