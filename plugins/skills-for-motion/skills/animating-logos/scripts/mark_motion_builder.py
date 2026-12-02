#!/usr/bin/env python3
"""Build brand-mark motion: stroke reveals, transform signatures, correspondence morphs and timeline stings, and render them to frames.

  stroke-reveal  draw a mark on along its real path lengths (live strokes, an outline trace of filled shapes, or a
                 centreline mask for filled glyphs); SMIL or CSS, settled state as the base attributes
  transform      a transform-signature track (anticipate, compress, turn, arrive, settle) with optional squash that
                 preserves area, pivoting about the mark's optical centre; JSON track and optionally an animated SVG
  morph          morph one mark into another through topology and contour correspondence (--from-svg/--to-svg), or
                 a polygon morph from explicit point lists (--from-points/--to-points); optional frames
  sting          an animated SVG from a timeline of layers and tracks (assets/sting-timeline.schema.json)
  render         PNG frames of a timeline at a frame rate and size, with a check that the last frame is the artwork

Writes only to the explicit --output / --frames-dir, never over an input, and refuses to replace an existing file
without --force. Frames come from this Skill's own renderer; a browser or player is not needed (and not used).
Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import math
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402
import path_correspondence as pcorr  # noqa: E402
import topology_correspondence as tcorr  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "mark_motion_builder"
SVG = core.SVG_NS
for _p, _u in (("", SVG), ("xlink", core.XLINK_NS)):
    ET.register_namespace(_p, _u)


def q(tag):
    return f"{{{SVG}}}{tag}"


def fmt(v, p=4):
    s = f"{float(v):.{p}f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


# ------------------------------------------------------------------------------------------------ tracks

IDENTITY = {"opacity": np.array([1.0]), "translate": np.array([0.0, 0.0]), "scale": np.array([1.0, 1.0]),
            "rotate": np.array([0.0]), "reveal": np.array([1.0])}


class Track:
    def __init__(self, kind, frames, duration):
        if kind not in IDENTITY:
            raise ValueError(f"unknown track {kind!r}; use {sorted(IDENTITY)}")
        self.kind, self.duration = kind, float(duration)
        fr = sorted(frames, key=lambda k: float(k["t"]))
        self.t, self.v, self.params = [], [], []
        for k in fr:
            t = core.finite(k["t"], "keyframe t", 0)
            v = k["v"]
            if kind in ("translate", "scale"):
                arr = np.array([v, v], dtype=float) if (kind == "scale" and not isinstance(v, (list, tuple))) else np.array(v, dtype=float)
                if arr.shape != (2,):
                    raise ValueError(f"{kind} keyframe needs [x, y]" + (" or one number" if kind == "scale" else ""))
            else:
                if isinstance(v, (list, tuple)):
                    raise ValueError(f"{kind} keyframe needs one number")
                arr = np.array([core.finite(v, f"{kind} value")])
            if kind == "opacity" and not (0 <= arr[0] <= 1):
                raise ValueError("opacity must be within 0..1")
            if kind == "reveal" and not (0 <= arr[0] <= 1):
                raise ValueError("reveal must be within 0..1")
            self.t.append(t)
            self.v.append(arr)
            self.params.append(core.ease_params(k.get("ease")))
        self.fns = [core.cubic_bezier_ease(*p) for p in self.params]

    def at(self, t):
        if t <= self.t[0] or len(self.t) == 1:
            return self.v[0].copy()
        if t >= self.t[-1]:
            return self.v[-1].copy()
        i = int(np.searchsorted(self.t, t, side="right") - 1)
        span = self.t[i + 1] - self.t[i]
        u = (t - self.t[i]) / span if span > 0 else 1.0
        return self.v[i] + (self.v[i + 1] - self.v[i]) * self.fns[i](u)

    def final_value(self):
        return self.at(self.duration)

    def padded(self):
        """Keyframes covering 0..duration: (times, values, ease params)."""
        D = self.duration
        times, vals, pars = [], [], []
        for t, v, p in zip(self.t, self.v, self.params):
            if t > D + 1e-9:
                continue
            times.append(t)
            vals.append(v)
            pars.append(p)
        if not times:
            times, vals, pars = [0.0], [self.at(0.0)], [core.NAMED_EASES["linear"]]
        if times[0] > 1e-9:
            times.insert(0, 0.0)
            vals.insert(0, vals[0])
            pars.insert(0, core.NAMED_EASES["linear"])
        if times[-1] < D - 1e-9:
            times.append(D)
            vals.append(self.at(D))
            pars.append(core.NAMED_EASES["linear"])
        # SMIL keySplines must stay within 0..1, so a segment that overshoots (control y outside 0..1) is sampled
        lin = core.NAMED_EASES["linear"]
        et, ev, ep = [], [], []
        for i in range(len(times)):
            et.append(times[i])
            ev.append(vals[i])
            ep.append(pars[i])
            p = pars[i]
            if i < len(times) - 1 and not (0 <= p[1] <= 1 and 0 <= p[3] <= 1):
                fn = core.cubic_bezier_ease(*p)
                ep[-1] = lin
                for k in range(1, 17):
                    u = k / 17
                    et.append(times[i] + (times[i + 1] - times[i]) * u)
                    ev.append(vals[i] + (vals[i + 1] - vals[i]) * fn(u))
                    ep.append(lin)
        return et, ev, ep


# ------------------------------------------------------------------------------------------------ model


def parent_map(root):
    return {c: p for p in root.iter() for c in p}


def parent_ctm(doc, el, pmap):
    chain = []
    n = el
    while n in pmap:
        n = pmap[n]
        chain.append(n)
    m = core.identity()
    for node in reversed(chain):
        if node is not doc.root:
            m = m @ core.own_matrix(node)
    return m


class Layer:
    def __init__(self, spec, doc, duration, pmap, base_dir):
        self.id = spec["id"]
        self.el = doc.ids.get(self.id)
        if self.el is None:
            raise ValueError(f"layer id {self.id!r} is not in the SVG")
        if core.local(self.el.tag) in core.NON_RENDERED:
            raise ValueError(f"layer {self.id!r} is inside definitions and is not painted")
        self.tracks = {k: Track(k, v, duration) for k, v in (spec.get("tracks") or {}).items()}
        self.reveal = spec.get("reveal") or {}
        if "reveal" in self.tracks and not self.reveal:
            self.reveal = {"route": "stroke"}
        self.route = self.reveal.get("route", "stroke")
        comps = [c for c in core.vector_components(doc) if self.id in c["drawable"].chain]
        if not comps:
            raise ValueError(f"layer {self.id!r} has no paintable geometry")
        self.components = comps
        allb = np.array([c["bbox"] for c in comps])
        self.bbox = [float(allb[:, 0].min()), float(allb[:, 1].min()), float(allb[:, 2].max()), float(allb[:, 3].max())]
        w = np.array([c["area"] for c in comps])
        cen = np.array([[c["cx"], c["cy"]] for c in comps])
        optical = (cen * w[:, None]).sum(axis=0) / w.sum()
        piv = spec.get("pivot", "optical")
        if piv == "optical":
            self.pivot_root = optical
        elif piv == "bbox":
            self.pivot_root = np.array([(self.bbox[0] + self.bbox[2]) / 2, (self.bbox[1] + self.bbox[3]) / 2])
        else:
            self.pivot_root = np.array(piv, dtype=float)
        inv = np.linalg.inv(parent_ctm(doc, self.el, pmap))
        self.pivot_local = (inv @ np.array([self.pivot_root[0], self.pivot_root[1], 1.0]))[:2]
        self.centreline = self.reveal.get("centreline")
        self.mask_width = self.reveal.get("width")

    def values(self, t):
        return {k: tr.at(t) for k, tr in self.tracks.items()}


class Model:
    def __init__(self, spec, base_dir):
        require_valid(spec, "sting-timeline.schema.json")
        self.svg_path = (Path(base_dir) / spec["svg"]).resolve()
        self.doc = core.parse_svg(self.svg_path)
        self.root = self.doc.root
        self.duration = float(spec["duration"])
        self.fps = float(spec.get("fps", 30))
        pmap = parent_map(self.root)
        self.layers = [Layer(s, self.doc, self.duration, pmap, base_dir) for s in spec["layers"]]
        seen = set()
        for L in self.layers:
            if L.id in seen:
                raise ValueError(f"layer {L.id!r} appears twice")
            seen.add(L.id)
        self.findings = []
        for L in self.layers:
            for k, tr in L.tracks.items():
                fin = tr.final_value()
                if not np.allclose(fin, IDENTITY[k], atol=1e-6):
                    self.findings.append(core.finding("WARN", "not-settled", f"layer {L.id} track {k} ends at {fin.tolist()}, not at the artwork's own state {IDENTITY[k].tolist()}; "
                                                      "non-animating hosts and the final frame will differ from the artwork", layer=L.id, track=k))
                if k == "reveal" and L.route not in ("stroke", "outline", "mask"):
                    raise ValueError(f"layer {L.id}: unknown reveal route {L.route!r}")
            if "reveal" in L.tracks and L.route == "mask" and not L.centreline:
                raise ValueError(f"layer {L.id}: route mask needs reveal.centreline path data")

    def hold_info(self):
        out = []
        for L in self.layers:
            times = [t for tr in L.tracks.values() for t in tr.t]
            moving = [(tr.t[i], tr.t[i + 1]) for tr in L.tracks.values() for i in range(len(tr.t) - 1)
                      if not np.allclose(tr.v[i], tr.v[i + 1])]
            out.append({"layer": L.id, "start": min([a for a, _ in moving], default=None), "end": max([b for _, b in moving], default=None)})
        return out


def thickest_width(components, vb, size=256):
    """Diameter of the largest circle that fits inside the filled components (user units)."""
    s = size / max(vb[2], vb[3])
    W, H = int(math.ceil(vb[2] * s)) + 2, int(math.ceil(vb[3] * s)) + 2
    polys = []
    for c in components:
        for p in [c["outer"]] + list(c["counters"]):
            polys.append((p - np.array([vb[0], vb[1]])) * s)
    cov = core.fill_coverage(polys, W, H, "evenodd", 4) > 0.5
    return float(2 * core.distance_transform(cov).max() / s)


# ------------------------------------------------------------------------------------------------ frame trees


def style_set(el, **props):
    st = core.parse_declarations(el.get("style", ""))
    for k, v in props.items():
        st[k.replace("_", "-")] = str(v)
    el.set("style", ";".join(f"{k}:{v}" for k, v in st.items()))


def path_length_of(d):
    """Length of the drawable's path in its own coordinates, which is what stroke-dasharray and pathLength measure."""
    return sum(core.polyline_length(core.flatten_subpath(sp, 0.02), sp.closed) for sp in d.subpaths) or 1.0


def prepare_reveal(root, layer, wrapper_inner):
    """Rewrite the layer's element for its reveal route. Returns derived properties:
    [{'el': element, 'attr': name, 'fn': r -> value, 'sampled': bool}] to be applied or animated."""
    doc = core.Doc(root)
    drawables = [d for d in core.iter_drawables(doc) if layer.id in d.chain]
    derived = []
    pmap = parent_map(root)
    route = layer.route
    if route == "stroke":
        for d in drawables:
            st = d.style
            if (st.get("stroke", "none") or "none").strip().lower() == "none":
                continue
            L = path_length_of(d)
            width = core._length(st.get("stroke-width", "1"), 1.0, 1.0)
            eps = width / 2 / L + 0.002
            d.el.set("pathLength", "1")
            style_set(d.el, stroke_dasharray="1 2")
            derived.append({"el": d.el, "attr": "stroke-dashoffset", "fn": (lambda r, e=eps: (1 - r) * (1 + e)), "sampled": False})
        if not derived:
            raise ValueError(f"layer {layer.id}: route stroke found no live strokes; use route outline or mask for filled artwork")
    elif route == "outline":
        fs = float(layer.reveal.get("fill_start", 0.7))
        ow = layer.mask_width or 1.5
        for d in drawables:
            st = d.style
            fill = (st.get("fill", "black") or "black").strip()
            if fill.lower() == "none":
                continue
            clone = copy.deepcopy(d.el)
            for a in ("id", "class", "style", "pathLength"):
                clone.attrib.pop(a, None)
            clone.set("pathLength", "1")
            style_set(clone, fill="none", stroke=fill, stroke_width=fmt(ow), stroke_dasharray="1 2", stroke_linejoin="round", stroke_linecap="round")
            L = path_length_of(d)
            eps = ow / 2 / L + 0.002
            par = pmap[d.el]
            par.insert(list(par).index(d.el) + 1, clone)
            derived.append({"el": clone, "attr": "stroke-dashoffset", "fn": (lambda r, e=eps: (1 - r) * (1 + e)), "sampled": False})
            derived.append({"el": d.el, "attr": "fill-opacity", "fn": (lambda r, f=fs: float(np.clip((r - f) / max(1 - f, 1e-6), 0, 1))), "sampled": True})
            derived.append({"el": clone, "attr": "stroke-opacity", "fn": (lambda r: 1.0 if r < 0.999 else 0.0), "sampled": True})
        if not derived:
            raise ValueError(f"layer {layer.id}: route outline found no filled shapes")
    else:
        width = layer.mask_width or thickest_width([c for c in layer.components if c["basis"] == "fill"] or layer.components, layer.doc_vb) * 1.15
        mid = f"reveal-{layer.id}"
        defs = ET.Element(q("defs"))
        mask = ET.SubElement(defs, q("mask"), {"id": mid, "maskUnits": "userSpaceOnUse", "x": "-10000", "y": "-10000", "width": "20000", "height": "20000"})
        path = ET.SubElement(mask, q("path"), {"d": layer.centreline, "fill": "none", "stroke": "#fff", "stroke-width": fmt(width),
                                                "stroke-linecap": "round", "stroke-linejoin": "round", "pathLength": "1"})
        style_set(path, stroke_dasharray="1 2")
        sps = core.parse_path(layer.centreline)
        tol = 0.02
        L = sum(core.polyline_length(core.flatten_subpath(sp, tol), sp.closed) for sp in sps) or 1.0
        eps = width / 2 / L + 0.002
        root.insert(0, defs)
        wrapper_inner.set("mask", f"url(#{mid})")
        derived.append({"el": path, "attr": "stroke-dashoffset", "fn": (lambda r, e=eps: (1 - r) * (1 + e)), "sampled": False})
    return derived


def compose_transform(vals, pivot, css=False):
    """Transform list about a pivot. css=True writes CSS units (px, deg) for use inside @keyframes."""
    px, deg, sep = ("px", "deg", ",") if css else ("", "", " ")
    parts = []
    if "translate" in vals:
        parts.append(f"translate({fmt(vals['translate'][0])}{px}{sep}{fmt(vals['translate'][1])}{px})")
    if "rotate" in vals or "scale" in vals:
        parts.append(f"translate({fmt(pivot[0])}{px}{sep}{fmt(pivot[1])}{px})")
        if "rotate" in vals:
            parts.append(f"rotate({fmt(vals['rotate'][0])}{deg})")
        if "scale" in vals:
            # an exact zero scale is dropped by some SMIL engines, so the smallest scale written is 0.001
            parts.append(f"scale({fmt(max(vals['scale'][0], 0.001), 5)}{sep}{fmt(max(vals['scale'][1], 0.001), 5)})")
        parts.append(f"translate({fmt(-pivot[0])}{px}{sep}{fmt(-pivot[1])}{px})")
    return " ".join(parts)


def build_tree(model, t=None, engine=None):
    """A copy of the SVG with every layer wrapped. t gives a static frame at that time; engine 'smil'/'css'
    gives the animated, settled-first document instead."""
    root = copy.deepcopy(model.root)
    ids = {e.get("id"): e for e in root.iter() if e.get("id")}
    pmap = parent_map(root)
    for L in model.layers:
        L.doc_vb = model.doc.view_box
    css_rules, css_kf = [], []
    for n, L in enumerate(model.layers):
        el = ids[L.id]
        par = pmap[el]
        idx = list(par).index(el)
        par.remove(el)
        outer = ET.Element(q("g"), {"data-layer": L.id})
        inner = outer
        # nested groups for SMIL transforms; one group for static and CSS
        vals = L.values(t) if t is not None else {k: tr.final_value() for k, tr in L.tracks.items()}
        smil_groups = {}
        if engine == "smil":
            cur = outer
            for key in ("translate",):
                if key in L.tracks:
                    g = ET.SubElement(cur, q("g"))
                    smil_groups["translate"] = g
                    cur = g
            if "rotate" in L.tracks or "scale" in L.tracks:
                g = ET.SubElement(cur, q("g"), {"transform": f"translate({fmt(L.pivot_local[0])} {fmt(L.pivot_local[1])})"})
                cur = g
                if "rotate" in L.tracks:
                    g = ET.SubElement(cur, q("g"))
                    smil_groups["rotate"] = g
                    cur = g
                if "scale" in L.tracks:
                    g = ET.SubElement(cur, q("g"))
                    smil_groups["scale"] = g
                    cur = g
                g = ET.SubElement(cur, q("g"), {"transform": f"translate({fmt(-L.pivot_local[0])} {fmt(-L.pivot_local[1])})"})
                cur = g
            inner = cur
            if "translate" in vals:
                smil_groups["translate"].set("transform", f"translate({fmt(vals['translate'][0])} {fmt(vals['translate'][1])})")
            if "rotate" in vals:
                smil_groups["rotate"].set("transform", f"rotate({fmt(vals['rotate'][0])})")
            if "scale" in vals:
                smil_groups["scale"].set("transform", f"scale({fmt(max(vals['scale'][0], 0.001), 5)} {fmt(max(vals['scale'][1], 0.001), 5)})")
            if "opacity" in vals:
                outer.set("opacity", fmt(vals["opacity"][0], 5))
        else:
            tr = compose_transform({k: v for k, v in vals.items() if k in ("translate", "rotate", "scale")}, L.pivot_local)
            if tr:
                outer.set("transform", tr)
            if "opacity" in vals and (t is not None or engine == "css"):
                outer.set("opacity", fmt(vals["opacity"][0], 5))
            inner = outer
        par.insert(idx, outer)
        mask_holder = inner
        if "reveal" in L.tracks and L.route == "mask":
            mask_holder = ET.SubElement(inner, q("g"))
        mask_holder.append(el)
        derived = []
        if "reveal" in L.tracks:
            derived = prepare_reveal(root, L, mask_holder)
            r_now = float(vals["reveal"][0]) if "reveal" in vals else 1.0
            for dv in derived:
                value = dv["fn"](r_now)
                if dv["attr"] in ("fill-opacity",):
                    style_set(dv["el"], **{dv["attr"].replace("-", "_"): fmt(value, 5)})
                else:
                    style_set(dv["el"], **{dv["attr"].replace("-", "_"): fmt(value, 5)})
        if engine == "smil":
            add_smil(model, L, outer, smil_groups, derived)
        elif engine == "css":
            add_css(model, L, n, outer, derived, css_rules, css_kf)
        ids = {e.get("id"): e for e in root.iter() if e.get("id")}
        pmap = parent_map(root)
    if engine == "css":
        style = ET.Element(q("style"))
        style.text = "\n" + "\n".join(css_kf + css_rules) + (
            "\n@media (prefers-reduced-motion: reduce){[data-layer],[data-reveal]{animation:none!important}}\n")
        root.insert(0, style)
    return root


def _splines(pars):
    return ";".join(" ".join(fmt(x, 4) for x in p) for p in pars[:-1])


def smil_animate(attr, times, values, pars, D, kind="animate", ttype=None, linear=False):
    for p in pars[:-1]:
        if not linear and not (0 <= p[1] <= 1 and 0 <= p[3] <= 1):
            raise ValueError("SMIL keySplines cannot overshoot: an easing with a control-point y outside 0..1 needs --engine css, or a track built by the timeline, which samples it")
    kt = ";".join(fmt(t / D, 5) for t in times)
    el = ET.Element(q(kind), {"attributeName": attr, "begin": "0s", "dur": f"{fmt(D, 4)}s", "fill": "freeze", "keyTimes": kt,
                              "values": ";".join(values)})
    if ttype:
        el.set("type", ttype)
    if linear or all(p == core.NAMED_EASES["linear"] for p in pars[:-1]):
        el.set("calcMode", "linear")
    else:
        el.set("calcMode", "spline")
        el.set("keySplines", _splines(pars))
    return el


def add_smil(model, L, outer, groups, derived):
    D = model.duration
    if "opacity" in L.tracks:
        times, vals, pars = L.tracks["opacity"].padded()
        outer.append(smil_animate("opacity", times, [fmt(v[0], 5) for v in vals], pars, D))
    if "translate" in L.tracks:
        times, vals, pars = L.tracks["translate"].padded()
        groups["translate"].append(smil_animate("transform", times, [f"{fmt(v[0])} {fmt(v[1])}" for v in vals], pars, D, "animateTransform", "translate"))
    if "rotate" in L.tracks:
        times, vals, pars = L.tracks["rotate"].padded()
        groups["rotate"].append(smil_animate("transform", times, [fmt(v[0]) for v in vals], pars, D, "animateTransform", "rotate"))
    if "scale" in L.tracks:
        times, vals, pars = L.tracks["scale"].padded()
        groups["scale"].append(smil_animate("transform", times, [f"{fmt(max(v[0], 0.001), 5)} {fmt(max(v[1], 0.001), 5)}" for v in vals], pars, D, "animateTransform", "scale"))
    if "reveal" in L.tracks:
        times, vals, pars = L.tracks["reveal"].padded()
        for dv in derived:
            if dv["sampled"]:
                # piecewise-linear sampling of a clamped function of an eased track
                ts = sorted(set(np.linspace(0, D, 49).tolist() + times))
                vs = [fmt(dv["fn"](float(L.tracks["reveal"].at(t)[0])), 5) for t in ts]
                dv["el"].append(smil_animate(dv["attr"], ts, vs, [core.NAMED_EASES["linear"]] * len(ts), D, linear=True))
            else:
                dv["el"].append(smil_animate(dv["attr"], times, [fmt(dv["fn"](float(v[0])), 5) for v in vals], pars, D))


def add_css(model, L, n, outer, derived, rules, kfs):
    D = model.duration
    names = []
    # union of key times plus subdivisions inside eased segments
    for key, tr in (("tf", None),):
        keys = sorted(set([0.0, D] + [t for k in ("translate", "rotate", "scale", "opacity") if k in L.tracks for t in L.tracks[k].t if t <= D]))
        pts = set(keys)
        for k in ("translate", "rotate", "scale", "opacity"):
            if k in L.tracks:
                tr_ = L.tracks[k]
                for i in range(len(tr_.t) - 1):
                    if tr_.params[i] != core.NAMED_EASES["linear"] and tr_.t[i] < D:
                        for u in np.linspace(tr_.t[i], min(tr_.t[i + 1], D), 13):
                            pts.add(float(u))
        pts = sorted(pts)
        if any(k in L.tracks for k in ("translate", "rotate", "scale", "opacity")):
            body = []
            for t in pts:
                vals = L.values(t)
                props = []
                tf = compose_transform({k: v for k, v in vals.items() if k in ("translate", "rotate", "scale")}, L.pivot_local, css=True)
                if tf:
                    props.append(f"transform:{tf}")
                if "opacity" in vals:
                    props.append(f"opacity:{fmt(vals['opacity'][0], 5)}")
                body.append(f"{fmt(100 * t / D, 3)}%{{{';'.join(props)}}}")
            kfs.append(f"@keyframes kf-{n}{{" + "".join(body) + "}")
            outer.set("class", f"layer-{n}")
            rules.append(f".layer-{n}{{animation:kf-{n} {fmt(D)}s linear both;transform-box:view-box;transform-origin:0 0}}")
    if "reveal" in L.tracks:
        for j, dv in enumerate(derived):
            ts = sorted(set(np.linspace(0, D, 49).tolist() if dv["sampled"] else [t for t in L.tracks["reveal"].t if t <= D] + [0.0, D]))
            if not dv["sampled"]:
                tr_ = L.tracks["reveal"]
                for i in range(len(tr_.t) - 1):
                    if tr_.params[i] != core.NAMED_EASES["linear"]:
                        ts += list(np.linspace(tr_.t[i], min(tr_.t[i + 1], D), 13))
                ts = sorted(set(ts))
            body = "".join(f"{fmt(100 * t / D, 3)}%{{{dv['attr']}:{fmt(dv['fn'](float(L.tracks['reveal'].at(t)[0])), 5)}}}" for t in ts)
            nm = f"kr-{n}-{j}"
            kfs.append(f"@keyframes {nm}{{{body}}}")
            cls = f"reveal-{n}-{j}"
            dv["el"].set("class", cls)
            dv["el"].set("data-reveal", "1")
            rules.append(f".{cls}{{animation:{nm} {fmt(D)}s linear both}}")


# ------------------------------------------------------------------------------------------------ commands


def write_svg(root, path, force, sources):
    text = ET.tostring(root, encoding="unicode")
    if not text.startswith("<svg"):
        raise ValueError("serialisation failed")
    return core.write_text(path, text + "\n", force, sources)


def render_frame(model, t, size, background=None):
    root = build_tree(model, t=t)
    return core.render_svg(ET.tostring(root, encoding="unicode"), size, None, background)


def load_model(path, svg_override=None):
    """Read a timeline. svg_override points the same timeline at another SVG, for example an aspect-ratio variant."""
    spec = core.load_json(path)
    if svg_override:
        spec["svg"] = str(Path(svg_override).resolve())
    return Model(spec, Path(path).resolve().parent), spec


def cmd_sting(a):
    model, _ = load_model(a.timeline, getattr(a, "svg", None))
    root = build_tree(model, engine=a.engine)
    out = write_svg(root, a.output, a.force, [a.timeline, model.svg_path])
    findings = list(model.findings)
    return {"tool": TOOL, "status": core.overall(findings), "output": out, "engine": a.engine, "duration": model.duration,
            "layers": model.hold_info(), "findings": findings,
            "note": "base attributes are the settled state; reduced motion removes the animation (css) or needs a still partner (smil)"}


def cmd_render(a):
    model, _ = load_model(a.timeline, getattr(a, "svg", None))
    fps = float(a.fps or model.fps)
    if not 1 <= fps <= 240:
        raise ValueError("--fps must be 1..240")
    n = int(math.ceil(model.duration * fps - 1e-9)) + (1 if a.include_end else 0)
    n = max(n, 1)
    outdir = Path(a.frames_dir)
    from PIL import Image
    written, rows = [], []
    ref = core.render_doc(model.doc, a.size, None, a.background)
    last_t = min(model.duration, (n - 1) / fps) if a.include_end else (n - 1) / fps
    frames = []
    for i in range(n):
        t = min(i / fps, model.duration)
        arr = render_frame(model, t, a.size, a.background)
        name = f"frame-{i:05d}.png"
        written.append(core.save_image(Image.fromarray(arr), outdir / name, a.force, [model.svg_path]))
        rows.append({"file": name, "t": round(t, 6), "duration_ms": round(1000 / fps, 4)})
        frames.append(arr)
    final = render_frame(model, model.duration, a.size, a.background)
    diff = np.abs(final.astype(np.float32) - ref.astype(np.float32))
    tol = a.tolerance
    findings = list(model.findings)
    ok = float(diff.max()) <= tol
    findings.append(core.finding("PASS" if ok else "FAIL", "settles-on-artwork",
                                 "the state at the end of the timeline matches the artwork" if ok else
                                 "the state at the end of the timeline differs from the artwork",
                                 max_diff=float(diff.max()), tolerance=tol,
                                 **({} if ok else {"fix": "end every track on the artwork's own values; for a mask reveal, widen the mask or fix the centreline"})))
    # motion continuity across frames, from transparent renders so a background colour cannot hide the shape
    sil_frames = frames if not a.background else [render_frame(model, min(i / fps, model.duration), a.size, None) for i in range(n)]
    ious = [core.iou(core.silhouette(sil_frames[i]), core.silhouette(sil_frames[i + 1])) for i in range(len(sil_frames) - 1)
            if core.silhouette(sil_frames[i]).any() and core.silhouette(sil_frames[i + 1]).any()]
    manifest = {"fps": fps, "size": a.size, "frames": rows, "duration_s": model.duration}
    written.append(core.write_text(outdir / "frames.json", json.dumps(manifest, indent=2) + "\n", a.force, [model.svg_path]))
    return {"tool": TOOL, "status": core.overall(findings), "frames": n, "fps": fps, "size": a.size, "frames_dir": str(outdir),
            "min_consecutive_silhouette_iou": min(ious) if ious else None, "findings": findings, "written": len(written)}


# --- stroke-reveal (original command, repaired)

def cmd_stroke_reveal(a):
    src = Path(a.input)
    doc = core.parse_svg(src)
    root = copy.deepcopy(doc.root)
    drawables = core.iter_drawables(core.Doc(root))
    want = {s.strip() for s in (a.select or "").split(",") if s.strip()}
    route = a.route
    targets = []
    for d in drawables:
        if want and not (set(d.chain) & want):
            continue
        has_stroke = (d.style.get("stroke", "none") or "none").strip().lower() != "none"
        if route == "stroke" and has_stroke:
            targets.append(d)
        elif route == "outline" and (d.style.get("fill", "black") or "black").strip().lower() != "none":
            targets.append(d)
    findings = []
    if route == "mask":
        if not a.centreline:
            raise ValueError("--route mask needs --centreline 'path data'")
        targets = [d for d in drawables if not want or (set(d.chain) & want)]
        targets = [d for d in targets if (d.style.get("fill", "black") or "black").strip().lower() != "none"]
    if not targets:
        raise ValueError(f"no shapes to reveal by route {route!r}" +
                         ("; this mark has no live strokes: use --route outline (trace the outline) or --route mask with a centreline" if route == "stroke" else ""))
    D = a.delay + a.duration * 1.0 + (a.stagger * (len(targets) - 1) if route != "mask" else 0.0) + (max(a.fill_after, 0.02) + 0.001 if route == "outline" else 0.0)
    if a.order == "length":
        targets.sort(key=lambda d: -path_length_of(d))
    elif a.order == "reading":
        targets.sort(key=lambda d: (round(float(core.apply_m(d.matrix, [d.subpaths[0].start])[0][1]), 1), core.apply_m(d.matrix, [d.subpaths[0].start])[0][0]))
    pmap = parent_map(root)
    anim_sets = []
    ease = a.easing
    m = re.match(r"cubic-bezier\(([^)]*)\)", ease or "")
    params = tuple(float(x) for x in m.group(1).split(",")) if m else core.ease_params(ease if ease in core.NAMED_EASES else "ease-in-out")
    css_rules, css_kf = [], []
    spline = " ".join(fmt(x) for x in params)
    if route == "mask":
        width = a.mask_width or thickest_width([c for c in core.vector_components(doc) if (not want or c["drawable"].chain and set(c["drawable"].chain) & want)], doc.view_box) * 1.15
        sps = core.parse_path(a.centreline)
        L = sum(core.polyline_length(core.flatten_subpath(sp, 0.02), sp.closed) for sp in sps) or 1.0
        eps = width / 2 / L + 0.002
        defs = ET.Element(q("defs"))
        mask = ET.SubElement(defs, q("mask"), {"id": "reveal-mask", "maskUnits": "userSpaceOnUse", "x": "-10000", "y": "-10000", "width": "20000", "height": "20000"})
        mp = ET.SubElement(mask, q("path"), {"d": a.centreline, "fill": "none", "stroke": "#fff", "stroke-width": fmt(width),
                                               "stroke-linecap": "round", "stroke-linejoin": "round", "pathLength": "1", "stroke-dasharray": "1 2",
                                               "stroke-dashoffset": "0"})
        root.insert(0, defs)
        top = [c for c in root if isinstance(c.tag, str) and core.local(c.tag) not in core.NON_RENDERED]
        holder = ET.Element(q("g"), {"mask": "url(#reveal-mask)"})
        for c in top:
            root.remove(c)
            holder.append(c)
        root.append(holder)
        anim_sets.append((mp, "stroke-dashoffset", fmt(1 + eps, 5), "0", 0.0, a.duration, "mask"))
    else:
        for i, d in enumerate(targets):
            el = d.el
            width = core._length(d.style.get("stroke-width", "1"), 1.0, 1.0) if route == "stroke" else a.outline_width
            L = path_length_of(d)
            eps = width / 2 / L + 0.002
            if route == "outline":
                clone = copy.deepcopy(el)
                for k in ("id", "class", "style", "pathLength"):
                    clone.attrib.pop(k, None)
                fill = (d.style.get("fill", "black") or "black").strip()
                clone.set("pathLength", "1")
                style_set(clone, fill="none", stroke=fill, stroke_width=fmt(width), stroke_dasharray="1 2", stroke_linejoin="round", stroke_linecap="round")
                par = pmap[el]
                par.insert(list(par).index(el) + 1, clone)
                trace = clone
                anim_sets.append((el, "fill-opacity", "0", "1", a.delay + i * a.stagger + a.duration, a.fill_after, "fill"))
                style_set(clone, stroke_opacity="0")
                anim_sets.append((clone, "stroke-opacity", "1", "0", a.delay + i * a.stagger + a.duration + max(a.fill_after, 0.02), 0.001, "trace"))
            else:
                el.set("pathLength", "1")
                style_set(el, stroke_dasharray="1 2")
                trace = el
            style_set(trace, stroke_dashoffset="0")
            anim_sets.append((trace, "stroke-dashoffset", fmt(1 + eps, 5), "0", a.delay + i * a.stagger, a.duration, "draw"))
    n_css = 0
    for el, attr, v0, v1, begin, dur, kind in anim_sets:
        if dur <= 0:
            continue
        # points: start at 0 s holding the first value through any delay (a begin offset would flash the base value),
        # move over [begin, begin + dur] with the easing, then hold the last value to the end
        pts = [(0.0, v0, False)]
        if begin > 1e-9:
            pts.append((begin, v0, False))
        pts.append((begin + dur, v1, True))
        if begin + dur < D - 1e-9:
            pts.append((D, v1, False))
        if kind == "trace":
            # the traced outline disappears once the fill is in: discrete step at the end of the fill fade
            pass
        if a.engine == "smil":
            ks = ";".join((spline if eased else "0 0 1 1") for _, _, eased in pts[1:])
            # an eased segment is the one that ends at the move's end
            seg_eased = [pts[i + 1][2] for i in range(len(pts) - 1)]
            ks = ";".join(spline if e else "0 0 1 1" for e in seg_eased)
            ET.SubElement(el, q("animate"), {"attributeName": attr, "begin": "0s", "dur": f"{fmt(D)}s", "fill": "freeze", "calcMode": "spline",
                                              "keyTimes": ";".join(fmt(t / D, 5) for t, _, _ in pts), "values": ";".join(v for _, v, _ in pts), "keySplines": ks})
        else:
            n_css += 1
            nm = f"mark-reveal-{n_css}"
            cls = f"rv{n_css}"
            el.set("class", ((el.get("class") + " ") if el.get("class") else "") + cls)
            body = "".join(f"{fmt(100 * t / D, 3)}%{{{attr}:{v}}}" for t, v, _ in pts)
            css_kf.append(f"@keyframes {nm}{{{body}}}")
            css_rules.append(f".{cls}{{animation:{nm} {fmt(D)}s cubic-bezier({','.join(fmt(x) for x in params)}) both}}")
    if a.engine == "css":
        style = ET.Element(q("style"))
        style.text = "\n" + "\n".join(css_kf + css_rules) + "\n@media (prefers-reduced-motion: reduce){[class*=rv]{animation:none!important}}\n"
        root.insert(0, style)
    out = write_svg(root, a.output, a.force, [a.input])
    findings.append(core.finding("PASS", "built", f"{len(targets)} shape(s) revealed by route {route}, {a.engine}", total_seconds=D))
    # settled check: the base document equals the source
    ref = core.render_doc(doc, 192)
    got = core.render_svg(Path(a.output), 192)
    diff = float(np.abs(ref.astype(np.float32) - got.astype(np.float32)).max())
    ok = diff <= 2.0
    findings.append(core.finding("PASS" if ok else "FAIL", "settled-equals-artwork",
                                 "the settled state matches the artwork" if ok else
                                 "the settled state differs from the artwork" + (": the mask does not uncover everything; widen --mask-width or fix the centreline" if route == "mask" else ""),
                                 max_diff=diff))
    return {"tool": TOOL, "status": core.overall(findings), "output": out, "route": route, "engine": a.engine, "total_seconds": D,
            "findings": findings}


# --- transform (original command, repaired)

STAGES = {"anticipate": (0.0, 1.0, 0.0, 0.0), "compress": (0.18, 0.9, 0.0, 0.0), "turn": (0.55, 1.04, 1.0, 0.65), "arrive": (0.82, 1.02, 1.0, 1.0),
          "settle": (1.0, 1.0, 1.0, 1.0)}


def cmd_transform(a):
    stages = [s.strip() for s in a.sequence.split(",") if s.strip()]
    unknown = [s for s in stages if s not in STAGES]
    if unknown:
        raise ValueError(f"unknown stage {unknown}; use {sorted(STAGES)}")
    moves = []
    for s in stages:
        t, sc, rot_f, trav_f = STAGES[s]
        row = {"stage": s, "t": t, "scale": sc, "rotation": a.rotation * rot_f if s in ("turn", "arrive", "settle") else 0.0,
               "x": a.travel_x * trav_f, "y": a.travel_y * trav_f}
        if a.squash != "none":
            # complementary scale keeps the area: along the axis s, across it 1/s
            row["scale_xy"] = [sc, 1 / sc] if a.squash == "x" else [1 / sc, sc]
        moves.append(row)
    result = {"transform_origin": [a.origin_x, a.origin_y], "keyframes": moves}
    findings = []
    if a.mark:
        doc = core.parse_svg(a.mark)
        comps = core.vector_components(doc)
        w = np.array([c["area"] for c in comps])
        cen = np.array([[c["cx"], c["cy"]] for c in comps])
        pivot = (cen * w[:, None]).sum(axis=0) / w.sum()
        result["transform_origin_optical_user_units"] = pivot.tolist()
        tracks = {"translate": [], "rotate": [], "scale": []}
        D = a.duration
        for row in moves:
            t = row["t"] * D
            tracks["translate"].append({"t": t, "v": [row["x"], row["y"]], "ease": "ease-in-out"})
            tracks["rotate"].append({"t": t, "v": row["rotation"], "ease": "ease-in-out"})
            tracks["scale"].append({"t": t, "v": row.get("scale_xy", row["scale"]), "ease": "ease-in-out"})
        # artwork-relative: the signature must settle on the artwork, so shift the end values to zero travel and rotation
        spec = {"svg": Path(a.mark).name, "duration": D, "layers": [{"id": a.layer_id or "", "pivot": [float(pivot[0]), float(pivot[1])], "tracks": tracks}]}
        top = [c for c in doc.root if isinstance(c.tag, str) and core.local(c.tag) not in core.NON_RENDERED]
        wrapped = doc.root
        # wrap the whole artwork in a layer group so the signature moves it as one
        root = copy.deepcopy(doc.root)
        holder = ET.Element(q("g"), {"id": "mark-signature"})
        for c in [c for c in root if isinstance(c.tag, str) and core.local(c.tag) not in core.NON_RENDERED]:
            root.remove(c)
            holder.append(c)
        root.append(holder)
        spec["layers"][0]["id"] = "mark-signature"
        # settle-first: the last keyframe must be the artwork's own state
        for k, ident in (("translate", [0, 0]), ("rotate", 0), ("scale", [1, 1])):
            tracks[k][-1]["v"] = ident
        if a.output_svg:
            tmp = Path(tempfile.mkdtemp(prefix="sig_")) / "mark.svg"
            tmp.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
            spec["svg"] = "mark.svg"
            model = Model(spec, tmp.parent)
            tree = build_tree(model, engine=a.engine)
            result["svg"] = write_svg(tree, a.output_svg, a.force, [a.mark])
            findings.extend(model.findings)
        result["timeline"] = spec
    out = core.write_text(a.output, json.dumps(result, indent=2) + "\n", a.force, [a.mark] if a.mark else [])
    return {"tool": TOOL, "status": core.overall(findings), "output": out, "stages": stages, "findings": findings, "result_keys": sorted(result)}


# --- morph (original command, repaired and extended)

def parse_points(s):
    return [[float(x), float(y)] for x, y in (p.split(",") for p in s.split(";"))]


def _poly_d(points, closed=True):
    return core.polygon_d(points, closed, 3)


def _colour(style, key, doc=None):
    """(raw paint value, solid colour or None). A gradient stands in as the average of its stops while it is not the settled paint."""
    v = (style.get(key, "black" if key == "fill" else "none") or "none").strip()
    c = core.parse_colour(v)
    if c == "url":
        rid, _ = core._paint_ref(v)
        grad = doc.ids.get(rid) if doc is not None else None
        stops = core._stops(doc, grad) if grad is not None else []
        if stops:
            c = tuple(float(np.mean([s[1][i] for s in stops])) for i in range(4))
        else:
            c = None
    return v, (c if isinstance(c, tuple) else None)


def build_morph(src_doc, tgt_doc, n_outer, n_counter, findings, unmatched_cost=None):
    sc, tc = core.vector_components(src_doc), core.vector_components(tgt_doc)
    if not sc or not tc:
        raise ValueError("both marks need at least one component")
    fs = [{"id": c["id"], "area": c["area"], "cx": (c["cx"] - src_doc.view_box[0]) / src_doc.view_box[2], "cy": (c["cy"] - src_doc.view_box[1]) / src_doc.view_box[3],
           "perimeter": c["perimeter"], "holes": c["holes"]} for c in sc]
    ft = [{"id": c["id"], "area": c["area"], "cx": (c["cx"] - tgt_doc.view_box[0]) / tgt_doc.view_box[2], "cy": (c["cy"] - tgt_doc.view_box[1]) / tgt_doc.view_box[3],
           "perimeter": c["perimeter"], "holes": c["holes"]} for c in tc]
    match = tcorr.solve(fs, ft, unmatched_cost=unmatched_cost if unmatched_cost is not None else tcorr.DEFAULT_UNMATCHED)
    sid, tid = {c["id"]: c for c in sc}, {c["id"]: c for c in tc}
    pairs = []
    for p in match["pairs"]:
        s, t = sid[p["source"]], tid[p["target"]]
        item = {"source": s, "target": t, "checks": []}
        res = pcorr.correspond({"points": s["outer"], "closed": s["closed"]}, {"points": t["outer"], "closed": t["closed"]}, n_outer)
        if res.get("_S") is None:
            findings.append(core.finding("FAIL", "contour-mismatch", f"{s['id']} and {t['id']}: {res['findings'][0]['message']}"))
            continue
        item["S"], item["T"] = res.pop("_S"), res.pop("_T")
        item["checks"].append({"contour": "outer", "alignment": res["alignment"], "findings": res["findings"],
                               "max_travel": res["max_vertex_travel_fraction"]})
        findings.extend(core.finding(f["status"], f["code"], f"{s['id']} -> {t['id']}: {f['message']}", **f.get("details", {})) for f in res["findings"] if f["status"] != "PASS")
        # counters: pair by nearest centroid; unpaired counters close to or open from their own centroid
        cs, ct = list(s["counters"]), list(t["counters"])
        cpairs = []
        used = set()
        for i, c in enumerate(cs):
            ci = core.polygon_centroid(c)
            best, bd = None, 1e18
            for j, c2 in enumerate(ct):
                if j in used:
                    continue
                d = float(np.hypot(*(ci - core.polygon_centroid(c2))))
                if d < bd:
                    best, bd = j, d
            if best is not None:
                used.add(best)
                r2 = pcorr.correspond({"points": c, "closed": True}, {"points": ct[best], "closed": True}, n_counter)
                if r2.get("_S") is not None:
                    cpairs.append((r2["_S"], r2["_T"]))
                    findings.extend(core.finding(f["status"], f["code"], f"counter of {s['id']} -> {t['id']}: {f['message']}", **f.get("details", {}))
                                    for f in r2["findings"] if f["status"] != "PASS")
            else:
                pt = pcorr._clean(c, True)
                S = pcorr.sample_at(pt, True, pcorr.cumulative(pt, True), np.arange(n_counter) * pcorr.cumulative(pt, True)[-1] / n_counter)
                cpairs.append((S, np.tile(S.mean(axis=0), (n_counter, 1))))
        for j, c2 in enumerate(ct):
            if j not in used:
                pt = pcorr._clean(c2, True)
                T = pcorr.sample_at(pt, True, pcorr.cumulative(pt, True), np.arange(n_counter) * pcorr.cumulative(pt, True)[-1] / n_counter)
                cpairs.append((np.tile(T.mean(axis=0), (n_counter, 1)), T))
        item["counters"] = cpairs
        pairs.append(item)
    return match, pairs, sc, tc


def morph_d(item, p):
    subs = [(1 - p) * item["S"] + p * item["T"]]
    for S, T in item["counters"]:
        subs.append((1 - p) * S + p * T)
    return "".join(_poly_d(s, item["S"] is not None and item["source"]["closed"]) for s in subs)


def lerp_style(sa, sb, p, da=None, db=None):
    """Interpolated solid fill and stroke colours; returns presentation attributes.

    At p = 1 the target's own paint is written, gradient included, so the settled state is the target mark.
    """
    out = {}
    for key in ("fill", "stroke"):
        va, ca = _colour(sa, key, da)
        vb, cb = _colour(sb, key, db)
        if p >= 1.0:
            out[key] = vb
        elif ca and cb:
            out[key] = core.to_hex([ca[i] * (1 - p) + cb[i] * p for i in range(3)])
        elif ca and not cb and vb == "none":
            out[key] = core.to_hex(ca) if p < 0.5 else "none"
        else:
            out[key] = (core.to_hex(cb) if cb else vb) if p >= 0.5 else (core.to_hex(ca) if ca else va)
    wa, wb = core._length(sa.get("stroke-width", "1"), 1.0, 1.0), core._length(sb.get("stroke-width", "1"), 1.0, 1.0)
    out["stroke-width"] = fmt(wa * (1 - p) + wb * p)
    return out


def morph_tree(model, p, animated=None):
    """SVG root for morph progress p (static), or the animated settled-first document when animated is set."""
    pairs, unmatched_s, unmatched_t, vb, docs = model
    da, db = docs
    root = ET.Element(q("svg"), {"viewBox": " ".join(fmt(x) for x in vb)})
    for defs in db.root.iter(q("defs")):
        root.append(copy.deepcopy(defs))
    g = ET.SubElement(root, q("g"))
    D = animated["D"] if animated else 1.0
    for k, item in enumerate(pairs):
        sa, sb = item["source"]["drawable"].style, item["target"]["drawable"].style
        closed = item["source"]["closed"]
        attrs = lerp_style(sa, sb, 1.0 if animated else p, da, db)
        d = morph_d(item, 1.0 if animated else p)
        pe = ET.SubElement(g, q("path"), {"d": d, "fill-rule": "evenodd", "stroke-linejoin": sb.get("stroke-linejoin", "round"),
                                          "stroke-linecap": sb.get("stroke-linecap", "round")})
        for key, val in attrs.items():
            pe.set(key, val)
        if item["source"]["basis"] == "stroke" and attrs["fill"] != "none":
            pe.set("fill", "none")
        if animated:
            times = animated["times"]
            vals = [morph_d(item, e) for e in animated["eased"]]
            pe.append(smil_animate("d", times, vals, animated["pars"], D))
            for key in ("fill", "stroke", "stroke-width"):
                a0 = lerp_style(sa, sb, 0.0, da, db)[key]
                a1 = lerp_style(sa, sb, 1.0, da, db)[key]
                if a0 != a1 and "url" not in a1 and a0 != "none" and a1 != "none":
                    pe.append(smil_animate(key, times, [lerp_style(sa, sb, e, da, db)[key] for e in animated["eased"]], animated["pars"], D, linear=True))
    # unmatched components: shrink toward a partner, or grow from one
    for item in unmatched_s + unmatched_t:
        comp, appearing = item["component"], item["appearing"]
        pts = [comp["outer"]] + list(comp["counters"])
        d_full = "".join(_poly_d(x, True) for x in pts)
        c0 = np.array([comp["cx"], comp["cy"]])
        anchor = np.array(item["anchor"]) if item.get("anchor") is not None else c0
        pp = 1.0 if animated else p
        e = pp if appearing else 1 - pp
        s = max(e, 0.001)
        pos = anchor + (c0 - anchor) * e
        style = comp["drawable"].style
        pe = ET.Element(q("g"), {"opacity": fmt(e, 4), "transform": f"translate({fmt(pos[0])} {fmt(pos[1])})"})
        sg = ET.SubElement(pe, q("g"), {"transform": f"scale({fmt(s, 5)})"})
        tg = ET.SubElement(sg, q("g"), {"transform": f"translate({fmt(-c0[0])} {fmt(-c0[1])})"})
        path = ET.SubElement(tg, q("path"), {"d": d_full, "fill-rule": "evenodd"})
        fill, fc = _colour(style, "fill", db if appearing else da)
        stroke, _ = _colour(style, "stroke", db if appearing else da)
        if fill.startswith("url") and not appearing:
            fill = core.to_hex(fc) if fc else "none"
        path.set("fill", fill)
        path.set("stroke", stroke)
        if stroke != "none":
            path.set("stroke-width", style.get("stroke-width", "1"))
        if animated:
            times, pars = animated["times"], animated["pars"]
            es = animated["eased"]
            ee = [(x if appearing else 1 - x) for x in es]
            pe.append(smil_animate("opacity", times, [fmt(x, 5) for x in ee], pars, D, linear=False))
            pe.append(smil_animate("transform", times, [f"{fmt(anchor[0] + (c0[0] - anchor[0]) * x)} {fmt(anchor[1] + (c0[1] - anchor[1]) * x)}" for x in ee],
                                   pars, D, "animateTransform", "translate"))
            sg.append(smil_animate("transform", times, [f"{fmt(max(x, 0.001), 5)} {fmt(max(x, 0.001), 5)}" for x in ee], pars, D, "animateTransform", "scale"))
        g.append(pe)
    return root


def cmd_morph(a):
    findings = []
    if a.from_svg or a.to_svg:
        if not (a.from_svg and a.to_svg):
            raise ValueError("give both --from-svg and --to-svg")
        sd, td = core.parse_svg(Path(a.from_svg)), core.parse_svg(Path(a.to_svg))
        if [round(x, 3) for x in sd.view_box] != [round(x, 3) for x in td.view_box]:
            findings.append(core.finding("WARN", "viewbox-differs", "the two marks use different viewBoxes; the morph uses the target's and the source is not rescaled",
                                         source=list(sd.view_box), target=list(td.view_box)))
        match, pairs, sc, tc = build_morph(sd, td, a.points, max(16, a.points // 2), findings, a.unmatched_cost)
        used_s = {p["source"]["id"] for p in pairs}
        used_t = {p["target"]["id"] for p in pairs}
        t_by_id = {c["id"]: c for c in tc}
        s_by_id = {c["id"]: c for c in sc}
        um_s, um_t = [], []
        for st in match["stages"]:
            if st["side"] == "source":
                comp = s_by_id[st["component"]]
                tgt = t_by_id.get(st.get("toward"))
                um_s.append({"component": comp, "appearing": False, "anchor": [tgt["cx"], tgt["cy"]] if tgt else None})
            else:
                comp = t_by_id[st["component"]]
                src = s_by_id.get(st.get("from"))
                um_t.append({"component": comp, "appearing": True, "anchor": [src["cx"], src["cy"]] if src else None})
        for f in match["findings"]:
            findings.append(f)
        model = (pairs, um_s, um_t, td.view_box, (sd, td))
        D = a.duration
        times = [0.0, a.hold_start, a.hold_start + a.duration, a.hold_start + a.duration + a.hold_end]
        total = times[-1]
        # keyTimes: hold the source, move, hold the target (hold_end only extends the timeline)
        steps = 1
        params = core.ease_params(a.easing if a.easing in core.NAMED_EASES else "ease-in-out")
        kts = sorted(set([0.0, a.hold_start, a.hold_start + a.duration, total]))
        eased_pts = [0.0 if t <= a.hold_start else 1.0 if t >= a.hold_start + a.duration else None for t in kts]
        pars = [core.NAMED_EASES["linear"] if eased_pts[i] is not None and eased_pts[i + 1] is not None and eased_pts[i] == eased_pts[i + 1] else params
                for i in range(len(kts) - 1)] + [core.NAMED_EASES["linear"]]
        animated = {"D": total, "times": kts, "eased": eased_pts, "pars": pars}
        root = morph_tree(model, 1.0, animated)
        out = write_svg(root, a.output, a.force, [a.from_svg, a.to_svg])
        # continuity and midpoint checks by rendering
        ease = core.cubic_bezier_ease(*params)
        n_cont = 24
        frames = []
        for i in range(n_cont + 1):
            tree = morph_tree(model, ease(i / n_cont))
            frames.append(core.render_svg(ET.tostring(tree, encoding="unicode"), 128))
        ious = [core.iou(core.silhouette(frames[i]), core.silhouette(frames[i + 1])) for i in range(n_cont)]
        findings.append(core.finding("WARN" if min(ious) < 0.8 else "PASS", "continuity", f"smallest silhouette overlap between adjacent steps is {min(ious):.3f}",
                                     steps=n_cont))
        end_ref = core.render_doc(td, 128)
        end_got = frames[-1]
        diff = float(np.abs(end_ref.astype(np.float32)[..., 3] - end_got.astype(np.float32)[..., 3]).mean())
        findings.append(core.finding("PASS" if diff < 3 else "WARN", "settles-on-target", "the last step matches the target mark's silhouette"
                                     if diff < 3 else "the last step differs from the target mark's silhouette (polygon resampling of curves)", mean_alpha_diff=diff))
        report = {"tool": TOOL, "status": core.overall(findings), "output": out, "pairs": [{"source": p["source"]["id"], "target": p["target"]["id"], "checks": p["checks"]} for p in pairs],
                  "stages": match["stages"], "topology_change": match["topology_change"], "points": a.points, "findings": findings}
        if a.frames_dir:
            from PIL import Image
            fps = a.fps
            total_t = a.hold_start + a.duration + a.hold_end
            n = int(math.ceil(total_t * fps)) + 1
            written = []
            for i in range(n):
                t = min(i / fps, total_t)
                p = ease(min(max((t - a.hold_start) / a.duration, 0.0), 1.0))
                tree = morph_tree(model, p)
                arr = core.render_svg(ET.tostring(tree, encoding="unicode"), a.size)
                written.append(core.save_image(Image.fromarray(arr), Path(a.frames_dir) / f"frame-{i:05d}.png", a.force, [a.from_svg, a.to_svg]))
            report["frames"] = n
            report["frames_dir"] = str(a.frames_dir)
        return report
    if not (a.from_points and a.to_points):
        raise ValueError("give --from-svg and --to-svg, or --from-points and --to-points")
    A, B = parse_points(a.from_points), parse_points(a.to_points)
    res = pcorr.correspond({"points": A, "closed": True}, {"points": B, "closed": True}, max(len(A), len(B), a.points))
    if res.get("_S") is None:
        raise ValueError(res["findings"][0]["message"])
    S, T = res.pop("_S"), res.pop("_T")
    svg = (f'<svg xmlns="{SVG}" viewBox="0 0 {a.width} {a.height}"><polygon fill="{html.escape(a.fill)}" points="{" ".join(f"{fmt(x, 2)},{fmt(y, 2)}" for x, y in T)}">'
           f'<animate attributeName="points" dur="{fmt(a.duration)}s" fill="freeze" calcMode="spline" keyTimes="0;1" keySplines="0.42 0 0.58 1" '
           f'values="{" ".join(f"{fmt(x, 2)},{fmt(y, 2)}" for x, y in S)};{" ".join(f"{fmt(x, 2)},{fmt(y, 2)}" for x, y in T)}"/></polygon></svg>')
    out = core.write_text(a.output, svg, a.force)
    findings = [core.finding(f["status"], f["code"], f["message"], **f.get("details", {})) for f in res["findings"]]
    return {"tool": TOOL, "status": core.overall(findings), "output": out, "alignment": res["alignment"], "points": len(S), "findings": findings}


# ------------------------------------------------------------------------------------------------ self test

SELF_MARK = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><style>.k{fill:#123}</style><g id="m">'
             '<path id="ring" class="k" fill-rule="evenodd" d="M50 5A45 45 0 1 1 49.9 5ZM50 25A25 25 0 1 0 50.1 25Z"/>'
             '<circle id="dot" cx="70" cy="30" r="6" fill="#d33"/>'
             '<path id="line" fill="none" stroke="#123" stroke-width="5" stroke-linecap="round" d="M25 82C40 70 60 94 75 82"/></g></svg>')
SELF_B = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><g>'
          '<path id="ring" fill="#123" fill-rule="evenodd" d="M50 5L95 50L50 95L5 50ZM50 25L75 50L50 75L25 50Z"/>'
          '<path id="line" fill="none" stroke="#123" stroke-width="5" stroke-linecap="round" d="M25 82L75 82"/></g></svg>')
SELF_TIMELINE = {"svg": "mark.svg", "duration": 1.0, "layers": [
    {"id": "ring", "tracks": {"opacity": [{"t": 0, "v": 0}, {"t": 0.4, "v": 1, "ease": "ease-out"}],
                              "scale": [{"t": 0, "v": 0.6}, {"t": 0.5, "v": 1, "ease": [0.2, 0, 0, 1]}]}},
    {"id": "line", "reveal": {"route": "stroke"}, "tracks": {"reveal": [{"t": 0.3, "v": 0}, {"t": 0.9, "v": 1, "ease": "ease-in-out"}]}},
    {"id": "dot", "tracks": {"translate": [{"t": 0.2, "v": [0, -20]}, {"t": 0.7, "v": [0, 0], "ease": "ease-out"}]}}]}


class _Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "mark.svg").write_text(SELF_MARK, encoding="utf-8")
        (td / "b.svg").write_text(SELF_B, encoding="utf-8")
        (td / "t.json").write_text(json.dumps(SELF_TIMELINE), encoding="utf-8")
        # timeline: smil and css builds, settled base equals artwork, frames render
        for eng in ("smil", "css"):
            r = cmd_sting(_Args(timeline=str(td / "t.json"), output=str(td / f"sting-{eng}.svg"), engine=eng, force=False))
            assert r["status"] in ("PASS", "WARN"), r
            svg = (td / f"sting-{eng}.svg").read_text(encoding="utf-8")
            assert ("<animate" in svg) if eng == "smil" else ("@keyframes" in svg and "prefers-reduced-motion" in svg)
            base = core.render_svg(svg, 100)
            ref = core.render_svg(SELF_MARK, 100)
            assert float(np.abs(base.astype(float) - ref.astype(float)).max()) <= 2.0, (eng, "base differs from artwork")
        try:
            cmd_sting(_Args(timeline=str(td / "t.json"), output=str(td / "sting-smil.svg"), engine="smil", force=False))
            raise AssertionError("overwrote output")
        except FileExistsError:
            pass
        r = cmd_render(_Args(timeline=str(td / "t.json"), frames_dir=str(td / "fr"), fps=10, size=64, background=None, include_end=False, tolerance=2.0, force=False))
        assert r["frames"] == 10 and r["status"] in ("PASS", "WARN") and any(f["code"] == "settles-on-artwork" and f["status"] == "PASS" for f in r["findings"]), r
        # an unsettled timeline is reported
        bad = json.loads(json.dumps(SELF_TIMELINE))
        bad["layers"][0]["tracks"]["opacity"][-1]["v"] = 0.5
        (td / "bad.json").write_text(json.dumps(bad), encoding="utf-8")
        r = cmd_render(_Args(timeline=str(td / "bad.json"), frames_dir=str(td / "fr2"), fps=5, size=48, background=None, include_end=False, tolerance=2.0, force=False))
        assert r["status"] == "FAIL" and any(f["code"] == "not-settled" for f in r["findings"])
        # stroke reveal: live stroke route on the line; the dot has no stroke so the outline route is used for it
        r = cmd_stroke_reveal(_Args(input=str(td / "mark.svg"), output=str(td / "sr.svg"), duration=0.8, delay=0.2, easing="cubic-bezier(.4,0,.2,1)", select="line",
                                    route="stroke", engine="smil", stagger=0.0, order="document", centreline=None, mask_width=None, fill_after=0.0, outline_width=1.5, force=False))
        assert r["status"] in ("PASS", "WARN") and 'pathLength="1"' in (td / "sr.svg").read_text(encoding="utf-8"), r
        r = cmd_stroke_reveal(_Args(input=str(td / "mark.svg"), output=str(td / "so.svg"), duration=0.8, delay=0.0, easing="ease-out", select="dot",
                                    route="outline", engine="css", stagger=0.0, order="document", centreline=None, mask_width=None, fill_after=0.3, outline_width=1.5, force=False))
        assert r["status"] in ("PASS", "WARN") and "@keyframes" in (td / "so.svg").read_text(encoding="utf-8")
        try:
            cmd_stroke_reveal(_Args(input=str(td / "mark.svg"), output=str(td / "sx.svg"), duration=0.8, delay=0.0, easing="ease", select="dot",
                                    route="stroke", engine="smil", stagger=0.0, order="document", centreline=None, mask_width=None, fill_after=0.0, outline_width=1.5, force=False))
            raise AssertionError("stroke route accepted a shape without a stroke")
        except ValueError:
            pass
        # transform track
        r = cmd_transform(_Args(sequence="anticipate,compress,turn,arrive,settle", rotation=12.0, travel_x=30.0, travel_y=0.0, origin_x=0.5, origin_y=0.5,
                                output=str(td / "tr.json"), mark=str(td / "mark.svg"), output_svg=str(td / "tr.svg"), duration=0.8, engine="smil", squash="x", layer_id=None, force=False))
        tj = json.loads((td / "tr.json").read_text(encoding="utf-8"))
        assert tj["keyframes"][1]["scale_xy"][0] * tj["keyframes"][1]["scale_xy"][1] == 1.0 or abs(tj["keyframes"][1]["scale_xy"][0] * tj["keyframes"][1]["scale_xy"][1] - 1) < 1e-9
        # morph: ring to diamond ring (topology 1 hole each), line to line, dot disappears (merge)
        r = cmd_morph(_Args(from_svg=str(td / "mark.svg"), to_svg=str(td / "b.svg"), output=str(td / "m.svg"), points=64, duration=0.6, hold_start=0.1, hold_end=0.2,
                            easing="ease-in-out", unmatched_cost=None, frames_dir=str(td / "mf"), fps=5, size=48, from_points=None, to_points=None,
                            width=0, height=0, fill="", force=False))
        assert r["status"] in ("PASS", "WARN") and r["topology_change"] and any(s["stage"].startswith("merge") for s in r["stages"]), r
        assert len(r["pairs"]) == 2 and (td / "m.svg").exists()
        # the original polygon morph still works
        r = cmd_morph(_Args(from_svg=None, to_svg=None, from_points="0,0;10,0;10,10;0,10", to_points="5,0;10,10;0,10", points=16, duration=0.7, width=64, height=64,
                            fill="currentColor", output=str(td / "poly.svg"), force=False, hold_start=0, hold_end=0, easing="ease", unmatched_cost=None, frames_dir=None, fps=10, size=32))
        assert r["points"] >= 16 and "<animate" in (td / "poly.svg").read_text(encoding="utf-8")
    return {"self_test": "PASS", "checks": 14}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("stroke-reveal", help="draw a mark on along its real path lengths")
    p.add_argument("--input", required=True, help="source SVG")
    p.add_argument("--output", required=True)
    p.add_argument("--route", choices=["stroke", "outline", "mask"], default="stroke", help="stroke: live strokes; outline: trace filled shapes then fade the fill in; mask: uncover filled artwork along --centreline")
    p.add_argument("--engine", choices=["smil", "css"], default="css")
    p.add_argument("--select", help="comma-separated element ids to reveal (default: every eligible shape)")
    p.add_argument("--duration", type=float, default=0.8, help="seconds to draw one shape")
    p.add_argument("--delay", type=float, default=0.0)
    p.add_argument("--stagger", type=float, default=0.0, help="seconds between shapes starting")
    p.add_argument("--order", choices=["document", "reading", "length"], default="document")
    p.add_argument("--easing", default="cubic-bezier(.4,0,.2,1)")
    p.add_argument("--centreline", help="path data the mask follows (route mask)")
    p.add_argument("--mask-width", type=float, help="mask stroke width; default the artwork's thickest part x 1.15")
    p.add_argument("--outline-width", type=float, default=1.5, help="traced outline width (route outline)")
    p.add_argument("--fill-after", type=float, default=0.0, help="seconds over which the fill fades in after the outline completes (route outline)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_stroke_reveal)
    p = sp.add_parser("transform", help="build a transform-signature track, optionally applied to a mark")
    p.add_argument("--sequence", default="anticipate,compress,turn,arrive,settle")
    p.add_argument("--rotation", type=float, default=0)
    p.add_argument("--travel-x", type=float, default=0)
    p.add_argument("--travel-y", type=float, default=0)
    p.add_argument("--origin-x", type=float, default=0.5)
    p.add_argument("--origin-y", type=float, default=0.5)
    p.add_argument("--squash", choices=["none", "x", "y"], default="none", help="complementary scale along an axis that keeps the area")
    p.add_argument("--mark", help="SVG to apply the signature to; the pivot becomes its optical centre")
    p.add_argument("--output-svg", help="animated SVG of the mark with the signature (needs --mark)")
    p.add_argument("--duration", type=float, default=0.8)
    p.add_argument("--engine", choices=["smil", "css"], default="smil")
    p.add_argument("--layer-id", help=argparse.SUPPRESS)
    p.add_argument("--output", required=True, help="signature track JSON")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_transform)
    p = sp.add_parser("morph", help="morph one mark into another with real correspondence, or from point lists")
    p.add_argument("--from-svg")
    p.add_argument("--to-svg")
    p.add_argument("--from-points", help='"x,y;x,y;..." closed polygon (original form)')
    p.add_argument("--to-points")
    p.add_argument("--points", type=int, default=96, help="samples per contour")
    p.add_argument("--duration", type=float, default=0.7)
    p.add_argument("--hold-start", type=float, default=0.0)
    p.add_argument("--hold-end", type=float, default=0.0)
    p.add_argument("--easing", default="ease-in-out")
    p.add_argument("--unmatched-cost", type=float, help="price of leaving a component unmatched (default 0.8)")
    p.add_argument("--width", type=int, default=512)
    p.add_argument("--height", type=int, default=512)
    p.add_argument("--fill", default="currentColor")
    p.add_argument("--frames-dir", help="also render PNG frames here")
    p.add_argument("--fps", type=float, default=30)
    p.add_argument("--size", type=int, default=256)
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_morph)
    p = sp.add_parser("sting", help="build an animated SVG from a timeline of layers and tracks")
    p.add_argument("--timeline", required=True)
    p.add_argument("--svg", help="use this SVG instead of the timeline's own (same element ids), e.g. an aspect-ratio variant")
    p.add_argument("--output", required=True)
    p.add_argument("--engine", choices=["smil", "css"], default="smil")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_sting)
    p = sp.add_parser("render", help="render a timeline to PNG frames and check the last frame against the artwork")
    p.add_argument("--timeline", required=True)
    p.add_argument("--svg", help="use this SVG instead of the timeline's own (same element ids), e.g. an aspect-ratio variant")
    p.add_argument("--frames-dir", required=True)
    p.add_argument("--fps", type=float)
    p.add_argument("--size", type=int, default=256, help="pixels on the long side")
    p.add_argument("--background", help="e.g. #ffffff; default transparent")
    p.add_argument("--include-end", action="store_true", help="add a frame at the exact end of the timeline")
    p.add_argument("--tolerance", type=float, default=2.0)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_render)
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
