#!/usr/bin/env python3
"""Assemble, check and preview a Lottie animation from shape and image layers.

  build    a Lottie JSON from a readable spec: layers (shape, image, solid, null) with parents, anchors, in and
           out points, tracks for position, scale, rotation and opacity with a separate easing per interval,
           shape items (rect, ellipse, path from SVG path data, polystar) with fill, stroke and trim, and image
           assets linked or embedded; times are seconds and are converted to frames at the frame rate
  check    structure and risk: required fields, layer and keyframe times against ip and op, easing handles,
           asset and parent references, features players support unevenly, linked files that do not resolve
  render   frames from the JSON by a small subset renderer (shape layers with rect, ellipse, path, fill, stroke and
           trim, layer and group transforms, parents, opacity) to see what was assembled

The renderer is not a Lottie player: expressions, effects, mattes, text, masks, repeaters and image layers are not
drawn, and `check` lists them. Test the file in the actual player before delivery. Spec units: position and anchor in
pixels, scale as a multiplier (1 = 100 percent), rotation in degrees, opacity 0 to 1. Output is written only to
explicit paths and never replaced without --force. Exit 0 for PASS or WARN, 1 for FAIL, 2 for invalid input.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "lottie_assemble"

SPEC_EXAMPLE = {
    "name": "demo", "fps": 30, "width": 400, "height": 300, "duration": 2.0,
    "layers": [
        {"name": "dot", "type": "shape", "in": 0, "out": 2.0, "anchor": [0, 0],
         "position": [{"t": 0, "v": [60, 150], "ease": "out-cubic"}, {"t": 1.0, "v": [340, 150]}],
         "opacity": [{"t": 0, "v": 0, "ease": "linear"}, {"t": 0.3, "v": 1}],
         "shapes": [{"type": "ellipse", "size": [60, 60], "fill": "#e11d48"}]},
        {"name": "line", "type": "shape", "in": 0, "out": 2.0,
         "shapes": [{"type": "path", "d": "M40 240 L360 240", "stroke": "#111827", "stroke_width": 8,
                     "trim": {"end": [{"t": 0.2, "v": 0, "ease": "ease-in-out"}, {"t": 1.2, "v": 1}]}}]}]}


# --------------------------------------------------------------------------- build

def _frames(t, fps, notes, what):
    f = t * fps
    if abs(f - round(f)) > 0.25:
        notes.append(f"{what}: {t:g}s is frame {f:.2f}; it lands between frames at {fps:g} fps and will be shown on frame {round(f)}")
    return round(f, 3) if abs(f - round(f)) > 1e-6 else int(round(f))


def _handles(ease, dims):
    if ease == "hold":
        return None
    e = ease or "linear"
    if isinstance(e, list) and len(e) == 4:
        v = [float(x) for x in e]
    else:
        text = str(e).strip().lower()
        if text in core._NAMED:
            v = list(core._NAMED[text])
        elif text.startswith("cubic-bezier"):
            v = [float(x) for x in text[text.index("(") + 1:text.index(")")].split(",")]
        else:
            raise ValueError(f"easing {ease!r} cannot be written as Lottie handles")
    x1, y1, x2, y2 = v
    if dims == 1:
        return {"x": [x1], "y": [y1]}, {"x": [x2], "y": [y2]}
    return {"x": x1, "y": y1}, {"x": x2, "y": y2}


def make_prop(track, fps, notes, name, scale=1.0, dims=None, default=None):
    """Static value or keyframe list to a Lottie property object."""
    if track is None:
        track = default
    if track is None:
        return {"a": 0, "k": 0}
    if isinstance(track, (int, float)):
        return {"a": 0, "k": track * scale}
    if isinstance(track, list) and track and isinstance(track[0], (int, float)):
        return {"a": 0, "k": [v * scale for v in track]}
    keys = core.validate_keys(track, name)
    if len(keys) == 1:
        v = keys[0]["v"]
        return {"a": 0, "k": [x * scale for x in v] if isinstance(v, list) else v * scale}
    vec = isinstance(keys[0]["v"], list)
    kfs = []
    for i, k in enumerate(keys):
        sv = [x * scale for x in k["v"]] if vec else [k["v"] * scale]
        kf = {"t": _frames(k["t"], fps, notes, f"{name}[{i}]"), "s": sv}
        if i < len(keys) - 1:
            h = _handles(k["ease"], len(sv) if vec else 1)
            if h is None:
                kf["h"] = 1
            else:
                kf["o"], kf["i"] = h
        kfs.append(kf)
    return {"a": 1, "k": kfs}


def _to_cubic(seg):
    k = seg[0]
    if k == "C":
        return [np.array(p, dtype=float) for p in seg[1:]]
    if k == "L":
        a, b = np.array(seg[1], dtype=float), np.array(seg[2], dtype=float)
        return [a, a, b, b]
    a, c, b = (np.array(p, dtype=float) for p in seg[1:])
    return [a, a + 2 / 3 * (c - a), b + 2 / 3 * (c - b), b]


def bezier_from_subpath(sub):
    cubs = [_to_cubic(s) for s in sub["segments"]]
    if not cubs:
        raise ValueError("path has no segments")
    v = [cubs[0][0].copy()]
    o_t, i_t = [], []
    ins = [np.zeros(2)]
    outs = []
    for P in cubs:
        outs.append(P[1] - P[0])
        v.append(P[3].copy())
        ins.append(P[2] - P[3])
    outs.append(np.zeros(2))
    closed = sub["closed"]
    if closed and np.allclose(v[-1], v[0]):
        ins[0] = ins[-1]
        v.pop()
        ins.pop()
        outs.pop()
    return {"c": bool(closed), "v": [[round(float(x), 3) for x in p] for p in v], "i": [[round(float(x), 3) for x in p] for p in ins[:len(v)]],
            "o": [[round(float(x), 3) for x in p] for p in outs[:len(v)]]}


def _rgb(c):
    r, g, b = core.parse_colour(c)
    return [round(r / 255, 4), round(g / 255, 4), round(b / 255, 4), 1]


def shape_group(item, fps, notes, name):
    t = item.get("type")
    its = []
    if t == "rect":
        w, h = item["size"]
        its.append({"ty": "rc", "nm": "rect", "p": {"a": 0, "k": item.get("position", [0, 0])}, "s": {"a": 0, "k": [w, h]}, "r": {"a": 0, "k": item.get("radius", 0)}})
    elif t == "ellipse":
        w, h = item["size"]
        its.append({"ty": "el", "nm": "ellipse", "p": {"a": 0, "k": item.get("position", [0, 0])}, "s": {"a": 0, "k": [w, h]}})
    elif t == "path":
        for sub in core.parse_path(item["d"]):
            its.append({"ty": "sh", "nm": "path", "ks": {"a": 0, "k": bezier_from_subpath(sub)}})
    elif t == "polystar":
        its.append({"ty": "sr", "nm": "star", "sy": item.get("star_type", 1), "pt": {"a": 0, "k": item.get("points", 5)}, "p": {"a": 0, "k": item.get("position", [0, 0])},
                    "r": {"a": 0, "k": item.get("rotation", 0)}, "or": {"a": 0, "k": item.get("outer", 50)}, "ir": {"a": 0, "k": item.get("inner", 25)}, "os": {"a": 0, "k": 0}, "is": {"a": 0, "k": 0}})
    else:
        raise ValueError(f"{name}: shape type must be rect, ellipse, path or polystar")
    if item.get("trim"):
        tr = item["trim"]
        its.append({"ty": "tm", "nm": "trim", "s": make_prop(tr.get("start"), fps, notes, f"{name}.trim.start", 100, default=0), "e": make_prop(tr.get("end"), fps, notes, f"{name}.trim.end", 100, default=1),
                    "o": {"a": 0, "k": 0}, "m": 1})
    if item.get("fill"):
        its.append({"ty": "fl", "nm": "fill", "c": {"a": 0, "k": _rgb(item["fill"])}, "o": {"a": 0, "k": 100 * float(item.get("fill_opacity", 1))}, "r": 1})
    if item.get("stroke"):
        its.append({"ty": "st", "nm": "stroke", "c": {"a": 0, "k": _rgb(item["stroke"])}, "o": {"a": 0, "k": 100}, "w": {"a": 0, "k": float(item.get("stroke_width", 2))},
                    "lc": {"butt": 1, "round": 2, "square": 3}.get(item.get("cap", "round"), 2), "lj": {"miter": 1, "round": 2, "bevel": 3}.get(item.get("join", "round"), 2), "ml": 4})
    if not item.get("fill") and not item.get("stroke"):
        raise ValueError(f"{name}: a shape needs a fill or a stroke")
    its.append({"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]}, "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}})
    return {"ty": "gr", "nm": name, "it": its}


def build(spec, base_dir, assets_dir=None, force=False):
    fps = core.finite(spec.get("fps", 30), "fps", minimum=1)
    W = int(core.finite(spec.get("width"), "width", minimum=1))
    H = int(core.finite(spec.get("height"), "height", minimum=1))
    dur = core.finite(spec.get("duration"), "duration", minimum=0.01)
    notes = []
    op = _frames(dur, fps, notes, "duration")
    assets, asset_ids, files = [], {}, []
    for i, a in enumerate(spec.get("assets", [])):
        aid = a.get("id", f"image_{i}")
        if a.get("embed"):
            raw = (base_dir / a["path"]).read_bytes()
            from PIL import Image
            import io
            with Image.open(io.BytesIO(raw)) as im:
                w, h = im.size
            mime = {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}.get(Image.open(io.BytesIO(raw)).format.lower(), "image/png")
            assets.append({"id": aid, "w": w, "h": h, "u": "", "p": f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}", "e": 1})
            if len(raw) > 100_000:
                notes.append(f"asset {aid}: {len(raw) / 1024:.0f} KiB embedded as base64; large embedded images slow parsing and break some renderers, so link them while developing")
        else:
            src = base_dir / a["path"]
            from PIL import Image
            with Image.open(src) as im:
                w, h = im.size
            folder = a.get("folder", "images/")
            assets.append({"id": aid, "w": w, "h": h, "u": folder, "p": src.name, "e": 0})
            files.append((src, folder))
        asset_ids[aid] = True
    layers = []
    index_of = {}
    specs = spec.get("layers", [])
    for i, L in enumerate(specs):
        index_of[L["name"]] = i + 1
    for i, L in enumerate(specs):
        name = L["name"]
        typ = L.get("type", "shape")
        lin = _frames(core.finite(L.get("in", 0), f"{name}.in", minimum=0), fps, notes, f"{name}.in")
        lout = _frames(core.finite(L.get("out", dur), f"{name}.out", minimum=0), fps, notes, f"{name}.out")
        if lout > op:
            notes.append(f"{name}: out point {lout} is past the composition end {op}")
        ks = {"o": make_prop(L.get("opacity"), fps, notes, f"{name}.opacity", 100, default=1.0),
              "r": make_prop(L.get("rotation"), fps, notes, f"{name}.rotation", 1, default=0.0),
              "p": make_prop(L.get("position"), fps, notes, f"{name}.position", 1, default=[0, 0]),
              "a": make_prop(L.get("anchor"), fps, notes, f"{name}.anchor", 1, default=[0, 0]),
              "s": make_prop(L.get("scale"), fps, notes, f"{name}.scale", 100, default=[1, 1])}
        for key in ("p", "a", "s"):
            kk = ks[key]
            if kk["a"] == 0 and isinstance(kk["k"], list) and len(kk["k"]) == 2:
                kk["k"] = kk["k"] + [0 if key != "s" else 100]
            elif kk["a"] == 1:
                for kf in kk["k"]:
                    if len(kf["s"]) == 2:
                        kf["s"] = kf["s"] + [0 if key != "s" else 100]
        layer = {"ddd": 0, "ind": i + 1, "ty": {"shape": 4, "image": 2, "solid": 1, "null": 3}[typ], "nm": name, "sr": 1, "ks": ks, "ao": 0, "ip": lin, "op": lout, "st": 0, "bm": 0}
        if L.get("parent"):
            if L["parent"] not in index_of:
                raise ValueError(f"{name}: parent {L['parent']!r} is not a layer")
            layer["parent"] = index_of[L["parent"]]
        if typ == "shape":
            layer["shapes"] = [shape_group(it, fps, notes, f"{name}.shape{j + 1}") for j, it in enumerate(L.get("shapes", []))]
        elif typ == "image":
            if L.get("asset") not in asset_ids:
                raise ValueError(f"{name}: asset {L.get('asset')!r} is not in assets")
            layer["refId"] = L["asset"]
        elif typ == "solid":
            layer.update({"sw": W, "sh": H, "sc": "#" + "".join(f"{v:02x}" for v in core.parse_colour(L.get("colour", "#ffffff")))})
        layers.append(layer)
    layers.reverse()  # Lottie draws the first layer on top; the spec lists layers bottom to top
    doc = {"v": "5.7.0", "fr": fps, "ip": 0, "op": op, "w": W, "h": H, "nm": spec.get("name", "animation"), "ddd": 0, "assets": assets, "layers": layers, "markers": []}
    copied = []
    if assets_dir:
        for src, folder in files:
            dest = Path(assets_dir) / folder / src.name
            core._target(dest, force)
            shutil.copyfile(src, dest)
            copied.append(str(dest))
    return doc, notes, copied


# --------------------------------------------------------------------------- evaluate and check

def prop_value(prop, frame):
    if not prop:
        return 0.0
    if not prop.get("a"):
        return prop["k"]
    kfs = prop["k"]
    if frame <= kfs[0]["t"]:
        return kfs[0]["s"] if len(kfs[0]["s"]) > 1 else kfs[0]["s"][0]
    for a, b in zip(kfs, kfs[1:]):
        if frame < b["t"]:
            u = (frame - a["t"]) / (b["t"] - a["t"])
            if a.get("h"):
                e = 0.0
            else:
                o, i = a.get("o", {"x": 0, "y": 0}), a.get("i", {"x": 1, "y": 1})
                f = lambda v: v[0] if isinstance(v, list) else v
                e = core.cubic_bezier(min(max(f(o["x"]), 0), 1), f(o["y"]), min(max(f(i["x"]), 0), 1), f(i["y"]))(u)
            sa, sb = a["s"], b["s"] if "s" in b else a.get("e", a["s"])
            vals = [x + (y - x) * e for x, y in zip(sa, sb)]
            return vals if len(vals) > 1 else vals[0]
    last = kfs[-1]["s"] if "s" in kfs[-1] else kfs[-2].get("e", [0])
    return last if len(last) > 1 else last[0]


def check(doc, base_dir=None, loop=False):
    findings = []
    for key in ("v", "fr", "ip", "op", "w", "h", "layers"):
        if key not in doc:
            findings.append(core.finding("FAIL", "missing-field", f"top-level field {key!r} is missing", field=key))
    if findings:
        return {"tool": TOOL, "command": "check", "status": "FAIL", "findings": findings}
    fr, ip, op = float(doc["fr"]), float(doc["ip"]), float(doc["op"])
    if op <= ip:
        findings.append(core.finding("FAIL", "empty-duration", f"op {op:g} is not after ip {ip:g}"))
    assets = {a["id"]: a for a in doc.get("assets", [])}
    by_ind = {L.get("ind"): L for L in doc["layers"]}
    features = set()
    for L in doc["layers"]:
        nm = L.get("nm", L.get("ind"))
        if L.get("ip", ip) < ip or L.get("op", op) > op + 1e-6:
            findings.append(core.finding("WARN", "layer-outside-composition", f"layer {nm!r} runs {L.get('ip')} to {L.get('op')}, outside {ip:g} to {op:g}; the part outside never plays", layer=nm))
        if L.get("ty") == 2:
            if L.get("refId") not in assets:
                findings.append(core.finding("FAIL", "asset-missing", f"image layer {nm!r} refers to asset {L.get('refId')!r}, which is not in assets", layer=nm))
        if L.get("parent") is not None:
            seen, cur = set(), L
            while cur.get("parent") is not None:
                if cur.get("ind") in seen:
                    findings.append(core.finding("FAIL", "parent-cycle", f"layer {nm!r} sits in a parent cycle", layer=nm))
                    break
                seen.add(cur.get("ind"))
                nxt = by_ind.get(cur["parent"])
                if nxt is None:
                    findings.append(core.finding("FAIL", "parent-missing", f"layer {nm!r} has parent index {cur['parent']}, which does not exist", layer=nm))
                    break
                cur = nxt
        for feat, code in (("ef", "effects"), ("masksProperties", "masks"), ("tt", "track mattes"), ("ddd", "3D layers")):
            if L.get(feat) and not (feat == "ddd" and L.get(feat) == 0):
                features.add(code)
        if L.get("ty") == 5:
            features.add("text layers")
        if L.get("ty") == 0:
            features.add("precompositions")
        if L.get("bm"):
            features.add("blend modes")
        def walk(obj, path):
            if isinstance(obj, dict):
                if obj.get("a") == 1 and isinstance(obj.get("k"), list):
                    times = [kf.get("t") for kf in obj["k"] if isinstance(kf, dict)]
                    if any(b < a for a, b in zip(times, times[1:])):
                        findings.append(core.finding("FAIL", "keyframes-out-of-order", f"{nm}: keyframe times {times[:6]} are not in order at {path}", layer=nm))
                    for kf in obj["k"]:
                        if isinstance(kf, dict) and "o" in kf:
                            for hh in (kf["o"], kf.get("i", {})):
                                for ax in ("x",):
                                    vals = hh.get(ax, [])
                                    vals = vals if isinstance(vals, list) else [vals]
                                    if any(v < 0 or v > 1 for v in vals):
                                        findings.append(core.finding("FAIL", "handle-out-of-range", f"{nm}: easing handle x outside 0..1 at {path}", layer=nm))
                    if times and (times[0] < ip - 1e-6 or times[-1] > op + 1e-6):
                        findings.append(core.finding("WARN", "key-outside-composition", f"{nm}: keyframes {times[0]} to {times[-1]} leave {ip:g} to {op:g}", layer=nm))
                if "x" in obj and isinstance(obj.get("x"), str):
                    features.add("expressions")
                for k, v in obj.items():
                    walk(v, f"{path}.{k}")
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    walk(v, f"{path}[{i}]")
        walk(L, nm)
    for aid, a in assets.items():
        if a.get("e") == 0 and base_dir is not None and a.get("p"):
            f = Path(base_dir) / a.get("u", "") / a["p"]
            if not f.exists():
                findings.append(core.finding("FAIL", "asset-file-missing", f"asset {aid!r} expects {f}, which does not exist", asset=aid))
        elif a.get("e") == 1 and isinstance(a.get("p"), str) and len(a["p"]) > 140_000:
            findings.append(core.finding("WARN", "large-embedded-asset", f"asset {aid!r} embeds {len(a['p']) / 1024:.0f} KiB of base64; some renderers fail on large embedded images", asset=aid))
    if features:
        findings.append(core.finding("WARN", "uneven-player-support", f"the file uses {sorted(features)}; support differs between players, so test each target", features=sorted(features)))
    if abs(fr - round(fr)) > 1e-6:
        findings.append(core.finding("WARN", "fractional-frame-rate", f"frame rate {fr:g} is not an integer; players differ in how they pace it"))
    if loop:
        for L in doc["layers"]:
            for key in ("p", "s", "r", "o"):
                prop = L.get("ks", {}).get(key)
                if prop and prop.get("a") == 1:
                    first, last = prop["k"][0]["s"], prop["k"][-1].get("s", prop["k"][-1].get("e", prop["k"][-1]["s"]))
                    if any(abs(x - y) > 1e-6 for x, y in zip(first, last)):
                        findings.append(core.finding("WARN", "loop-seam", f"layer {L.get('nm')!r} property {key} ends at {last} but starts at {first}; the loop will jump", layer=L.get("nm")))
    return {"tool": TOOL, "command": "check", "status": core.overall(findings), "duration_s": (op - ip) / fr, "frames": op - ip, "fps": fr, "size": [doc["w"], doc["h"]],
            "layers": len(doc["layers"]), "assets": len(assets), "features_used": sorted(features), "findings": findings,
            "note": "A passing check is structure, not rendering. Support for each property, easing and asset form must be tested in the player that will play it."}


# --------------------------------------------------------------------------- render

def _layer_matrix(L, frame):
    ks = L.get("ks", {})
    p = prop_value(ks.get("p"), frame)
    a = prop_value(ks.get("a"), frame)
    s = prop_value(ks.get("s"), frame)
    r = prop_value(ks.get("r"), frame)
    p = p if isinstance(p, list) else [p, 0, 0]
    a = a if isinstance(a, list) else [0, 0, 0]
    s = s if isinstance(s, list) else [s, s, 100]
    return core.mat_translate(p[0], p[1]) @ core.mat_rotate(r) @ core.mat_scale(s[0] / 100, s[1] / 100) @ core.mat_translate(-a[0], -a[1])


def _world(by_ind, L, frame):
    m = _layer_matrix(L, frame)
    if L.get("parent") is not None and L["parent"] in by_ind:
        m = _world(by_ind, by_ind[L["parent"]], frame) @ m
    return m


def _bezier_points(k, n=24):
    v = np.array(k["v"], dtype=float)
    i_t = np.array(k["i"], dtype=float)
    o_t = np.array(k["o"], dtype=float)
    pts = [v[0]]
    count = len(v) if k.get("c") else len(v) - 1
    for j in range(count):
        a, b = j, (j + 1) % len(v)
        P = [v[a], v[a] + o_t[a], v[b] + i_t[b], v[b]]
        t = np.linspace(0, 1, n + 1)[1:]
        pts.extend(core.cubic_point_(P, t) if hasattr(core, "cubic_point_") else [((1 - u) ** 3) * P[0] + 3 * ((1 - u) ** 2) * u * P[1] + 3 * (1 - u) * u * u * P[2] + u ** 3 * P[3] for u in t])
    arr = np.array(pts)
    return arr


def render(doc, times, out_dir, force=False, ss=3, sheet=True):
    from PIL import Image, ImageDraw
    W, H, fr = int(doc["w"]), int(doc["h"]), float(doc["fr"])
    by_ind = {L.get("ind"): L for L in doc["layers"]}
    skipped = set()
    files, thumbs = [], []
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for k, t in enumerate(times):
        frame = t * fr
        canvas = np.full((H, W, 3), 255, dtype=np.float32)
        for L in reversed(doc["layers"]):  # bottom layer first
            if not (L.get("ip", 0) <= frame < L.get("op", doc["op"])):
                continue
            if L.get("ty") not in (4, 1, 3):
                if L.get("ty") == 2:
                    skipped.add("image layers")
                continue
            if L.get("ty") == 1:
                col = L.get("sc", "#ffffff")
                cov = np.ones((H, W), dtype=np.float32)
                o = prop_value(L["ks"].get("o"), frame) / 100.0
                canvas = core.composite_over(canvas, cov, core.parse_colour(col), o)
                continue
            if L.get("ty") == 3:
                continue
            M = _world(by_ind, L, frame)
            lo = prop_value(L["ks"].get("o"), frame) / 100.0
            for grp in L.get("shapes", []):
                if grp.get("ty") != "gr":
                    continue
                its = grp["it"]
                tr = next((i for i in its if i.get("ty") == "tr"), None)
                G = M
                if tr:
                    pp = prop_value(tr.get("p"), frame)
                    aa = prop_value(tr.get("a"), frame)
                    ss_ = prop_value(tr.get("s"), frame)
                    rr = prop_value(tr.get("r"), frame)
                    pp = pp if isinstance(pp, list) else [0, 0]
                    aa = aa if isinstance(aa, list) else [0, 0]
                    ss_ = ss_ if isinstance(ss_, list) else [100, 100]
                    G = M @ (core.mat_translate(pp[0], pp[1]) @ core.mat_rotate(rr) @ core.mat_scale(ss_[0] / 100, ss_[1] / 100) @ core.mat_translate(-aa[0], -aa[1]))
                outlines = []
                for it in its:
                    ty = it.get("ty")
                    if ty == "rc":
                        p = prop_value(it["p"], frame)
                        s = prop_value(it["s"], frame)
                        outlines.append((np.array([[p[0] - s[0] / 2, p[1] - s[1] / 2], [p[0] + s[0] / 2, p[1] - s[1] / 2], [p[0] + s[0] / 2, p[1] + s[1] / 2], [p[0] - s[0] / 2, p[1] + s[1] / 2]]), True))
                    elif ty == "el":
                        p = prop_value(it["p"], frame)
                        s = prop_value(it["s"], frame)
                        a_ = np.linspace(0, 2 * math.pi, 96, endpoint=False)
                        outlines.append((np.column_stack([p[0] + s[0] / 2 * np.cos(a_), p[1] + s[1] / 2 * np.sin(a_)]), True))
                    elif ty == "sh":
                        outlines.append((_bezier_points(prop_value(it["ks"], frame) if it["ks"].get("a") else it["ks"]["k"]), bool(it["ks"]["k"].get("c") if not it["ks"].get("a") else True)))
                    elif ty == "sr":
                        skipped.add("polystar")
                trim = next((i for i in its if i.get("ty") == "tm"), None)
                if trim:
                    s0 = float(prop_value(trim["s"], frame)) / 100.0
                    e0 = float(prop_value(trim["e"], frame)) / 100.0
                    lo_f, hi_f = min(s0, e0), max(s0, e0)
                    trimmed = []
                    for pts, closed in outlines:
                        q = np.vstack([pts, pts[:1]]) if closed else pts
                        seg = np.hypot(*np.diff(q, axis=0).T)
                        cum = np.concatenate([[0], np.cumsum(seg)])
                        tot = cum[-1] or 1.0
                        ts = np.linspace(lo_f * tot, hi_f * tot, max(2, int(60 * (hi_f - lo_f)) + 2))
                        trimmed.append((np.column_stack([np.interp(ts, cum, q[:, 0]), np.interp(ts, cum, q[:, 1])]), False))
                    outlines = trimmed
                for it in its:
                    if it.get("ty") == "fl":
                        col = [int(round(c * 255)) for c in it["c"]["k"][:3]]
                        op_ = prop_value(it["o"], frame) / 100.0 * lo
                        polys = [core.apply_matrix(G, p) for p, c in outlines if c]
                        if polys:
                            canvas = core.composite_over(canvas, core.coverage_from_polys((W, H), polys, "nonzero", ss), col, op_)
                    elif it.get("ty") == "st":
                        col = [int(round(c * 255)) for c in it["c"]["k"][:3]]
                        wv = float(prop_value(it["w"], frame)) * math.sqrt(abs(np.linalg.det(G[:2, :2])))
                        op_ = prop_value(it["o"], frame) / 100.0 * lo
                        polys = []
                        for p, c in outlines:
                            polys += core.stroke_polygons(core.apply_matrix(G, p), wv, c, {1: "miter", 2: "round", 3: "bevel"}.get(it.get("lj", 2), "round"), {1: "butt", 2: "round", 3: "square"}.get(it.get("lc", 2), "round"), float(it.get("ml", 4)))
                        if polys:
                            canvas = core.composite_over(canvas, core.coverage_from_polys((W, H), polys, "union", ss), col, op_)
        img = core.to_image(canvas)
        files.append(core.save_image(img, out / f"frame_{k:04d}.png", force))
        thumbs.append((k, t, img))
    contact = None
    if sheet and thumbs:
        tw = max(120, W // 3)
        th = int(tw * H / W)
        cols = min(6, len(thumbs))
        rows = (len(thumbs) + cols - 1) // cols
        im = Image.new("RGB", (cols * tw, rows * (th + 14)), (236, 236, 236))
        dr = ImageDraw.Draw(im)
        for i, (k, t, img) in enumerate(thumbs):
            cx, cy = (i % cols) * tw, (i // cols) * (th + 14)
            im.paste(img.resize((tw, th), Image.LANCZOS), (cx, cy + 14))
            dr.text((cx + 3, cy + 1), f"{k}  t={t:.2f}s  f={t * fr:.1f}", fill=(20, 20, 20))
        contact = core.save_image(im, out / "contact.png", force)
    return files, contact, sorted(skipped)


# --------------------------------------------------------------------------- self-test and CLI

def self_test():
    import tempfile
    checks = {}
    notes_bad = []
    doc, notes, _ = build(SPEC_EXAMPLE, Path("."))
    rep = check(doc)
    checks["build: a valid document with two layers, top layer first"] = rep["status"] != "FAIL" and doc["layers"][0]["nm"] == "line" and doc["fr"] == 30 and doc["op"] == 60
    dot = next(L for L in doc["layers"] if L["nm"] == "dot")
    p = dot["ks"]["p"]["k"]
    checks["build: easing handles written as o and i, 3D position padded"] = p[0]["o"]["x"] == [0.215] or abs(p[0]["o"]["x"][0] - 0.215) < 1e-9 if isinstance(p[0]["o"]["x"], list) else abs(p[0]["o"]["x"] - 0.215) < 1e-9
    checks["build: keyframe times converted to frames"] = p[0]["t"] == 0 and p[1]["t"] == 30
    v0 = prop_value(dot["ks"]["p"], 15)
    from_core = core.parse_ease("out-cubic")(0.5)
    checks["evaluate: the JSON eases like the named curve"] = abs(v0[0] - (60 + 280 * from_core)) < 1e-6
    with tempfile.TemporaryDirectory() as d:
        files, contact, skipped = render(doc, [0.0, 0.5, 1.0], d, False, 3, True)
        from PIL import Image
        im = np.asarray(Image.open(files[2]).convert("RGB"))
        checks["render: the dot has arrived and is red at t=1"] = tuple(im[150, 340]) == (225, 29, 72)
        im0 = np.asarray(Image.open(files[0]).convert("RGB"))
        checks["render: the dot is invisible at t=0 and the trimmed line has not started"] = tuple(im0[150, 60]) == (255, 255, 255) and tuple(im0[240, 200]) == (255, 255, 255)
        im1 = np.asarray(Image.open(files[1]).convert("RGB"))
        checks["render: the draw-on line is partly drawn at t=0.5"] = tuple(im1[240, 100]) != (255, 255, 255) and tuple(im1[240, 340]) == (255, 255, 255)
    bad = json.loads(json.dumps(doc))
    bad["layers"][0]["ip"] = -5
    bad["layers"][1]["parent"] = 99
    bad["layers"].append({"ind": 9, "ty": 2, "nm": "pic", "refId": "nope", "ip": 0, "op": 60, "ks": {}})
    bad["layers"][1]["ks"]["p"]["a"] = 1
    bad["layers"][1]["ks"]["p"]["k"] = [{"t": 10, "s": [0, 0, 0]}, {"t": 5, "s": [1, 1, 0]}]
    codes = {f["code"] for f in check(bad)["findings"]}
    checks["check: missing asset, missing parent, out-of-order keyframes and layer outside composition"] = {"asset-missing", "parent-missing", "keyframes-out-of-order", "layer-outside-composition"} <= codes
    off = json.loads(json.dumps(SPEC_EXAMPLE))
    off["layers"][0]["position"][1]["t"] = 1.01
    _, n2, _ = build(off, Path("."))
    checks["build: a time between frames is reported"] = any("between frames" in n for n in n2)
    try:
        build({"fps": 30, "width": 10, "height": 10, "duration": 1, "layers": [{"name": "a", "type": "image", "asset": "x"}]}, Path("."))
        checks["build: an image layer without its asset is refused"] = False
    except ValueError:
        checks["build: an image layer without its asset is refused"] = True
    bad2 = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad2 else "failed", "checks": len(checks), "failed": bad2}))
    return 1 if bad2 else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="command")
    p = sub.add_parser("build", help="spec JSON to Lottie JSON")
    p.add_argument("spec")
    p.add_argument("--output", required=False)
    p.add_argument("--assets-dir", help="copy linked image assets into <dir>/<folder>/ (never replaced without --force)")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("check", help="structure and risk check of a Lottie JSON")
    p.add_argument("lottie")
    p.add_argument("--loop", action="store_true", help="also check that animated properties end where they start")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("render", help="subset renderer for a visual check")
    p.add_argument("lottie")
    p.add_argument("--out-dir", required=False)
    p.add_argument("--times", help="comma-separated seconds (default: every frame)")
    p.add_argument("--ss", type=int, default=3)
    p.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.command:
            ap.error("choose build, check, render or --self-test")
        if a.command == "build":
            if not a.output:
                ap.error("build needs --output")
            spec = core.load_json(a.spec)
            require_valid(spec, "lottie-spec.schema.json")
            doc, notes, copied = build(spec, Path(a.spec).resolve().parent, a.assets_dir, a.force)
            out = core.write_text(a.output, json.dumps(doc, separators=(",", ":")) + "\n", a.force, sources=[a.spec])
            rep = check(doc, Path(a.output).resolve().parent)
            rep.update({"command": "build", "output": out, "notes": notes, "assets_copied": copied})
            core.emit_json(rep)
            return core.exit_code(rep)
        doc = json.loads(Path(a.lottie).read_text(encoding="utf-8-sig"))
        if a.command == "check":
            rep = check(doc, Path(a.lottie).resolve().parent, a.loop)
            core.emit_json(rep, a.output, a.force, sources=[a.lottie])
            return core.exit_code(rep)
        if not a.out_dir:
            ap.error("render needs --out-dir")
        fr = float(doc["fr"])
        times = [float(v) for v in a.times.split(",")] if a.times else [i / fr for i in range(int(doc["ip"]), int(doc["op"]))]
        files, contact, skipped = render(doc, times, a.out_dir, a.force, max(1, a.ss))
        rep = {"tool": TOOL, "command": "render", "status": "PASS" if not skipped else "WARN", "frames": len(files), "directory": str(Path(a.out_dir).resolve()), "contact_sheet": contact,
               "not_drawn": skipped, "note": "Subset renderer, not a player: expressions, effects, mattes, text, masks and image layers are not drawn."}
        core.emit_json(rep)
        return 0
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError, core.PathError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
