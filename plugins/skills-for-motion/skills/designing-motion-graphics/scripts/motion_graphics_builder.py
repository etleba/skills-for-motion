#!/usr/bin/env python3
"""Build designing-motion-graphics SVG assets and timing documents.

  morph         a SMIL path morph between two outlines (polygon points or path data), landmark-matched where the
                corner counts agree; the base path is the final state
  reveal        wrap an SVG fragment in a wipe (clip rectangle), iris (clip circle) or draw-on (stroke dash)
                reveal; the base state is fully revealed
  shape-family  a parametric family of outlines (regular, rounded, star, organic, diamond, circle), optionally
                scaled to equal apparent size, as paths with a measurement report
  sequence      enter, accent, settled and exit times for named elements with stagger, plus the events list that
                track_timeline.py reads
  grid          a review overlay SVG of margins, columns, gutters, baselines and the title and action safe areas
  clone         copies of an element that leave a source and settle on distinct destinations, each with its own
                identity and a settled base state
  smil          a self-contained declarative SVG animation from a JSON spec of elements and tracks: values,
                keyTimes, per-interval easing as keySplines, delays held through keyTimes, transform tracks nested
                so each keeps its own timeline, and a base state equal to the final state

Every builder writes only to --output and refuses to replace a file without --force. A one-line JSON report goes to
stdout. SMIL runs in image-embedded SVG and where scripts cannot; it does not run in every host, so keep a still of
the settled state. Exit 0 on success, 2 on invalid input.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "motion_graphics_builder"
DESCRIPTION = "Build morphable shape SVGs, animated reveals, shape families, cadence, review grids, clones and SMIL animation."
NS = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'


def pts(s):
    return [[float(a), float(b)] for a, b in (p.split(",") for p in s.split(";") if p.strip())]


def poly(P):
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in P)


def spline_for(ease):
    """keySplines text for an easing, or None when the easing is not a cubic Bezier."""
    if ease is None:
        return "0 0 1 1", []
    text = str(ease).strip().lower()
    if text in core._NAMED:
        v = core._NAMED[text]
    else:
        m = re.fullmatch(r"cubic-bezier\(\s*([^)]*)\)", text)
        if not m:
            raise ValueError(f"easing {ease!r} cannot be written as keySplines; use a named easing or cubic-bezier(...)")
        v = [float(x) for x in m.group(1).split(",")]
    issues = []
    if any(c < 0 or c > 1 for c in v):
        issues.append(f"keySplines {v} leave 0 to 1; the SVG rule is that every keySplines value lies in 0 to 1, so browsers may ignore the spline. Use an explicit overshoot keyframe instead")
    return " ".join(f"{c:g}" for c in v), issues


def _write(a, text, report):
    out = core.write_text(a.output, text, a.force)
    report.update({"tool": TOOL, "status": "PASS", "output": out, "bytes": len(text.encode("utf-8"))})
    print(json.dumps(report))
    return 0


# --------------------------------------------------------------------------- morph

def _outline(text, name):
    if text.startswith(("d:", "M", "m")):
        d = text[2:] if text.startswith("d:") else text
        subs = core.parse_path(d)
        shapes = core.shapes_from_subpaths(subs)
        shapes = [s for s in shapes if s["closed"]]
        if not shapes:
            raise ValueError(f"{name}: path data has no closed subpath")
        return shapes[0]["points"]
    return np.array(pts(text), dtype=float)


def cmd_morph(a):
    src = _outline(a.source, "source")
    dst = _outline(a.target, "target")
    n = max(a.points, len(src), len(dst)) if not (a.source.startswith(("d:", "M", "m"))) else a.points
    A, B, info = core.align_closed(src, dst, n, not a.no_landmarks)
    spl, issues = spline_for(a.ease)
    d0 = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in A) + " Z"
    d1 = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in B) + " Z"
    svg = (f'<svg {NS} viewBox="0 0 {a.width} {a.height}" role="img"><title>{html.escape(a.title)}</title>'
           f'<path d="{d1}" fill="{html.escape(a.fill)}">'
           f'<animate attributeName="d" values="{d0};{d1}" keyTimes="0;1" calcMode="spline" keySplines="{spl}" dur="{a.duration}s" begin="0s" fill="freeze"/></path></svg>\n')
    inter = len(core.self_intersections(core.interpolate_shapes(A, B, 0.5), True))
    return _write(a, svg, {"command": "morph", "points": int(n), "alignment": info, "midpoint_self_intersections": inter, "notes": issues + (["midpoint outline crosses itself; stage the move or add landmarks (svg_path_morph.py check)"] if inter else [])})


# --------------------------------------------------------------------------- reveal

def cmd_reveal(a):
    frag = Path(a.fragment).read_text(encoding="utf-8")
    spl, issues = spline_for(a.ease)
    W, H = a.width, a.height
    notes = list(issues)
    if a.mode == "wipe":
        # the clip rect slides in from the named side; base geometry is the fully revealed rect
        if a.direction in ("left", "right"):
            start = -W if a.direction == "left" else W
            anim = f'<animate attributeName="x" values="{start};0" keyTimes="0;1" calcMode="spline" keySplines="{spl}" dur="{a.duration}s" begin="0s" fill="freeze"/>'
        else:
            start = -H if a.direction == "up" else H
            anim = f'<animate attributeName="y" values="{start};0" keyTimes="0;1" calcMode="spline" keySplines="{spl}" dur="{a.duration}s" begin="0s" fill="freeze"/>'
        clip = f'<clipPath id="reveal"><rect x="0" y="0" width="{W}" height="{H}">{anim}</rect></clipPath>'
        body = f'<g clip-path="url(#reveal)">{frag}</g>'
    elif a.mode == "iris":
        ox, oy = (float(v) for v in (a.origin or f"{W / 2},{H / 2}").split(","))
        r = math.hypot(max(ox, W - ox), max(oy, H - oy))
        anim = f'<animate attributeName="r" values="0;{r:.1f}" keyTimes="0;1" calcMode="spline" keySplines="{spl}" dur="{a.duration}s" begin="0s" fill="freeze"/>'
        clip = f'<clipPath id="reveal"><circle cx="{ox}" cy="{oy}" r="{r:.1f}">{anim}</circle></clipPath>'
        body = f'<g clip-path="url(#reveal)">{frag}</g>'
    else:  # draw
        n_paths = len(re.findall(r"<path\b", frag))
        if not n_paths:
            raise ValueError("draw needs a fragment with <path> elements")
        counter = [0]

        def draw(m):
            counter[0] += 1
            tag = m.group(0)
            tag = re.sub(r"\s(pathLength|stroke-dasharray|stroke-dashoffset)=\"[^\"]*\"", "", tag)
            end = tag.rstrip("/>").rstrip()
            begin = (counter[0] - 1) * a.stagger
            total = begin + a.duration
            if begin > 0:  # hold the hidden state through keyTimes; an offset begin would show the drawn base state first
                vals, kt, spls = "1;1;0", f"0;{begin / total:.4f};1", f"0 0 1 1;{spl}"
            else:
                vals, kt, spls = "1;0", "0;1", spl
            return (f'{end} pathLength="1" stroke-dasharray="1" stroke-dashoffset="0"><animate attributeName="stroke-dashoffset" values="{vals}" keyTimes="{kt}" '
                    f'calcMode="spline" keySplines="{spls}" dur="{total:g}s" begin="0s" fill="freeze"/></path>')
        body = re.sub(r"<path\b[^>]*?/?>(?:</path>)?", draw, frag)
        clip = ""
        notes.append("draw-on shows a drawn line: use it only where the form is a stroke or a centreline; a filled glyph needs a mask along its centreline")
    svg = f'<svg {NS} viewBox="0 0 {W} {H}" role="img"><title>{html.escape(a.title)}</title><defs>{clip}</defs>{body}</svg>\n'
    return _write(a, svg, {"command": "reveal", "mode": a.mode, "base_state": "fully revealed", "notes": notes})


# --------------------------------------------------------------------------- shape family

def _rounded_path(P, roundness):
    P = np.asarray(P, dtype=float)
    n = len(P)
    if roundness <= 0:
        return "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in P) + " Z"
    k = min(0.5, roundness) * 1.0
    parts = []
    for i in range(n):
        p0, p1, p2 = P[i - 1], P[i], P[(i + 1) % n]
        a = p1 + (p0 - p1) * k
        b = p1 + (p2 - p1) * k
        parts.append((a, p1, b))
    d = f"M{parts[0][2][0]:.2f} {parts[0][2][1]:.2f}"
    for i in range(1, n + 1):
        a, c, b = parts[i % n]
        d += f" L{a[0]:.2f} {a[1]:.2f} Q{c[0]:.2f} {c[1]:.2f} {b[0]:.2f} {b[1]:.2f}"
    return d + " Z"


def shape_points(kind, cx, cy, r, n, roundness):
    P = []
    if kind == "circle":
        n = max(n, 48)
    for i in range(n):
        ang = 2 * math.pi * i / n - math.pi / 2
        rr = r * (1 + (0.16 * math.sin(3 * ang) if kind == "organic" else 0))
        if kind == "star":
            rr = r if i % 2 == 0 else r * 0.45
        if kind == "diamond":
            ang += math.pi / 4
        P.append([cx + rr * math.cos(ang), cy + rr * math.sin(ang)])
    return P


def cmd_family(a):
    kinds = [x.strip() for x in a.kinds.split(",") if x.strip()]
    shapes = []
    for i, k in enumerate(kinds):
        n = a.vertices * 2 if k == "star" else a.vertices
        if k == "diamond":
            n = 4
        cx = (i + 0.5) * a.width / len(kinds)
        P = shape_points(k, cx, a.height / 2, a.radius, n, a.roundness)
        shapes.append((k, np.array(P), cx))
    meas = []
    for k, P, cx in shapes:
        hull = core.convex_hull(P)
        meas.append({"kind": k, "area": abs(core.signed_area(P)), "hull_area": abs(core.signed_area(hull)),
                     "visual_size": math.sqrt(0.5 * abs(core.signed_area(P)) + 0.5 * abs(core.signed_area(hull)))})
    med = float(np.median([m["visual_size"] for m in meas]))
    cells = []
    for (k, P, cx), m in zip(shapes, meas):
        if a.equalise:
            s = med / m["visual_size"]
            P = np.array([cx, a.height / 2]) + (P - np.array([cx, a.height / 2])) * s
            m["scale_applied"] = s
        cells.append(f'<path d="{_rounded_path(P, a.roundness)}" fill="{html.escape(a.fill)}"/>')
    svg = f'<svg {NS} viewBox="0 0 {a.width} {a.height}" role="img"><title>{html.escape(a.title)}</title>{"".join(cells)}</svg>\n'
    return _write(a, svg, {"command": "shape-family", "members": meas, "equalised_to_apparent_size": bool(a.equalise)})


# --------------------------------------------------------------------------- sequence

def cmd_sequence(a):
    names = [x.strip() for x in a.items.split(",") if x.strip()]
    if not names:
        raise ValueError("no items")
    tracks, events = [], []
    for i, name in enumerate(names):
        start = a.start + i * a.stagger
        t = {"id": name, "enter": start, "accent": start + a.duration * 0.55, "settled": start + a.duration, "exit": start + a.duration + a.hold}
        tracks.append(t)
        events.append({"id": name, "start": start, "end": t["settled"], "group": "enter", "purpose": "enter and settle", "ease": a.ease})
    doc = {"tracks": tracks, "duration": tracks[-1]["exit"], "events": events, "ease": a.ease}
    return _write(a, json.dumps(doc, indent=2) + "\n", {"command": "sequence", "items": len(names), "duration": doc["duration"]})


# --------------------------------------------------------------------------- grid

def cmd_grid(a):
    W, H = a.width, a.height
    m = a.margin
    lines = {"margins": {"left": m, "top": m, "right": W - m, "bottom": H - m}}
    cols = []
    if a.columns:
        gw = (W - 2 * m - a.gutter * (a.columns - 1)) / a.columns
        for k in range(a.columns):
            x = m + k * (gw + a.gutter)
            cols.append([x, x + gw])
        lines["columns"] = cols
    parts = [f'<rect x="{W * a.safe_action:.2f}" y="{H * a.safe_action:.2f}" width="{W * (1 - 2 * a.safe_action):.2f}" height="{H * (1 - 2 * a.safe_action):.2f}" fill="none" stroke="#2563eb" stroke-dasharray="6 4"/>',
             f'<rect x="{W * a.safe_title:.2f}" y="{H * a.safe_title:.2f}" width="{W * (1 - 2 * a.safe_title):.2f}" height="{H * (1 - 2 * a.safe_title):.2f}" fill="none" stroke="#dc2626" stroke-dasharray="6 4"/>',
             f'<rect x="{m}" y="{m}" width="{W - 2 * m}" height="{H - 2 * m}" fill="none" stroke="#16a34a"/>']
    for x0, x1 in cols:
        parts.append(f'<rect x="{x0:.2f}" y="{m}" width="{x1 - x0:.2f}" height="{H - 2 * m}" fill="#f97316" fill-opacity="0.12"/>')
    if a.baseline:
        y = m
        count = 0
        while y <= H - m and count < 400:
            parts.append(f'<line x1="{m}" y1="{y:.2f}" x2="{W - m}" y2="{y:.2f}" stroke="#a855f7" stroke-opacity="0.35" stroke-width="0.5"/>')
            y += a.baseline
            count += 1
        lines["baseline"] = a.baseline
    parts.append(f'<line x1="{W / 2}" y1="0" x2="{W / 2}" y2="{H}" stroke="#555" stroke-opacity="0.3"/><line x1="0" y1="{H / 2}" x2="{W}" y2="{H / 2}" stroke="#555" stroke-opacity="0.3"/>')
    svg = f'<svg {NS} viewBox="0 0 {W} {H}" role="img"><title>Grid overlay</title>{"".join(parts)}</svg>\n'
    lines["safe_areas"] = {"action": a.safe_action, "title": a.safe_title}
    return _write(a, svg, {"command": "grid", "lines": lines, "legend": "green margins, orange columns, blue action safe, red title safe, purple baselines"})


# --------------------------------------------------------------------------- clone

def cmd_clone(a):
    frag = Path(a.fragment).read_text(encoding="utf-8") if a.fragment else None
    sx, sy = (float(v) for v in a.source.split(","))
    dests = pts(a.destinations)
    findings = []
    if len(dests) < 1:
        raise ValueError("--destinations needs at least one x,y pair")
    w, h = (float(v) for v in a.size.split(","))
    for i, d in enumerate(dests):
        if math.hypot(d[0] - sx, d[1] - sy) < 0.5 * min(w, h):
            findings.append(f"destination {i + 1} lies on the source; the clone would not leave it")
        for j in range(i):
            if abs(d[0] - dests[j][0]) < w * 0.9 and abs(d[1] - dests[j][1]) < h * 0.9:
                findings.append(f"destinations {j + 1} and {i + 1} overlap; the copies will merge into one shape")
    spl, issues = spline_for(a.ease)
    base_shape = frag if frag else f'<rect id="src" x="{sx - w / 2}" y="{sy - h / 2}" width="{w}" height="{h}" rx="{min(w, h) * 0.12:.1f}" fill="{html.escape(a.fill)}"/>'
    ident = re.search(r'\bid="([^"]+)"', base_shape)
    sid = ident.group(1) if ident else "src"
    if not ident:
        base_shape = base_shape.replace("<", "<", 1).replace(" ", f' id="{sid}" ', 1)
    clones = []
    for i, (dx, dy) in enumerate(dests):
        tx, ty = dx - sx, dy - sy
        t0 = i * a.stagger
        total = t0 + a.duration
        kt = "0;1" if t0 == 0 else f"0;{t0 / total:.4f};1"
        vals = f"0 0;{tx:g} {ty:g}" if t0 == 0 else f"0 0;0 0;{tx:g} {ty:g}"
        splines = spl if t0 == 0 else f"0 0 1 1;{spl}"
        clones.append(f'<use id="{sid}-clone-{i + 1}" data-source="{sid}" data-destination="{i + 1}" href="#{sid}" xlink:href="#{sid}" transform="translate({tx:g} {ty:g})">'
                      f'<animateTransform attributeName="transform" type="translate" values="{vals}" keyTimes="{kt}" calcMode="spline" keySplines="{splines}" dur="{total:g}s" begin="0s" fill="freeze"/></use>')
    vb = a.viewbox or f"0 0 {max(d[0] for d in dests) + w} {max(d[1] for d in dests) + h}"
    svg = f'<svg {NS} viewBox="{vb}" role="img"><title>{html.escape(a.title)}</title><defs>{base_shape}</defs>{base_shape.replace(" id=" + chr(34) + sid + chr(34), "", 1)}{"".join(clones)}</svg>\n'
    return _write(a, svg, {"command": "clone", "source_id": sid, "copies": len(dests), "destinations": dests, "base_state": "each copy sits on its destination", "notes": findings + issues})


# --------------------------------------------------------------------------- smil

def _anim(attr, values, times, eases, dur, begin, repeat, kind=None, tvals=None):
    n = len(values)
    if times is None:
        times = [i / (n - 1) for i in range(n)]
    if len(times) != n or abs(times[0]) > 1e-9 or abs(times[-1] - 1) > 1e-9 or any(b < a for a, b in zip(times, times[1:])):
        raise ValueError(f"{attr}: times must have one entry per value, start at 0, end at 1 and not decrease")
    if isinstance(eases, str) or eases is None:
        eases = [eases or "linear"] * (n - 1)
    if len(eases) != n - 1:
        raise ValueError(f"{attr}: needs {n - 1} easings (one per interval), got {len(eases)}")
    splines, issues = [], []
    for e in eases:
        s, iss = spline_for(e)
        splines.append(s)
        issues += iss
    total = dur + begin
    if begin > 0:  # hold the first value through keyTimes: an offset begin would show the base state first
        times = [0.0] + [(begin + t * dur) / total for t in times]
        values = [values[0]] + list(values)
        splines = ["0 0 1 1"] + splines
    reps = "" if repeat in (None, 1) else f' repeatCount="{repeat}"'
    tag = "animateTransform" if kind else "animate"
    name = "transform" if kind else attr
    typ = f' type="{kind}"' if kind else ""
    vtxt = ";".join(str(v) for v in values)
    return (f'<{tag} attributeName="{name}"{typ} values="{vtxt}" keyTimes="{";".join(f"{t:.4f}" for t in times)}" calcMode="spline" '
            f'keySplines="{";".join(splines)}" dur="{total:g}s" begin="0s"{reps} fill="freeze"/>'), issues


def cmd_smil(a):
    spec = core.load_json(a.spec)
    vb = spec.get("viewBox", [0, 0, 100, 100])
    if not (isinstance(vb, list) and len(vb) == 4):
        raise ValueError("viewBox must be [x, y, w, h]")
    out, notes, tracks_n, end = [], [], 0, 0.0
    for el in spec.get("elements", []):
        tag = el.get("tag")
        if tag not in ("rect", "circle", "ellipse", "path", "g", "text", "line", "polygon", "image", "use"):
            raise ValueError(f"unsupported tag {tag!r}")
        attrs = dict(el.get("attrs", {}))
        attr_tracks = [t for t in el.get("tracks", []) if not t.get("type")]
        transform_tracks = [t for t in el.get("tracks", []) if t.get("type")]
        for t in attr_tracks:
            vals = t["values"]
            if len(vals) < 2:
                raise ValueError(f"{el.get('id', tag)}: a track needs at least two values")
            attrs[t["attribute"]] = vals[-1]  # base state is the final state
        children = []
        for t in attr_tracks:
            s, iss = _anim(t["attribute"], t["values"], t.get("times"), t.get("ease"), core.finite(t.get("dur", 0.6), "dur", minimum=0.001), core.finite(t.get("begin", 0.0), "begin", minimum=0), t.get("repeat"))
            children.append(s)
            notes += iss
            tracks_n += 1
            end = max(end, t.get("begin", 0.0) + t.get("dur", 0.6))
            if t.get("repeat") == "indefinite":
                notes.append(f"{el.get('id', tag)}.{t['attribute']} repeats forever; an image-embedded badge must settle")
        if "id" in el:
            attrs["id"] = el["id"]
        attr_txt = " ".join(f'{k}="{html.escape(str(v))}"' for k, v in attrs.items())
        inner = (html.escape(el["text"]) if el.get("text") else "") + "".join(children)
        node = f"<{tag} {attr_txt}>{inner}</{tag}>" if inner else f"<{tag} {attr_txt}/>"
        for t in reversed(transform_tracks):  # outermost first in the list, so wrap from the innermost out
            s, iss = _anim("transform", t["values"], t.get("times"), t.get("ease"), core.finite(t.get("dur", 0.6), "dur", minimum=0.001), core.finite(t.get("begin", 0.0), "begin", minimum=0), t.get("repeat"), kind=t["type"])
            notes += iss
            tracks_n += 1
            end = max(end, t.get("begin", 0.0) + t.get("dur", 0.6))
            final = t["values"][-1]
            base = {"translate": f"translate({final})", "scale": f"scale({final})", "rotate": f"rotate({final})"}[t["type"]]
            node = f'<g transform="{base}">{s}{node}</g>'
        out.append(node)
    title = html.escape(spec.get("title", "Animation"))
    desc = html.escape(spec.get("description", ""))
    svg = (f'<svg {NS} viewBox="{" ".join(str(v) for v in vb)}" role="img" aria-labelledby="t d"><title id="t">{title}</title><desc id="d">{desc}</desc>{"".join(out)}</svg>\n')
    return _write(a, svg, {"command": "smil", "tracks": tracks_n, "total_seconds": end, "base_state": "final values", "notes": notes})


# --------------------------------------------------------------------------- self-test and CLI

def self_test():
    import tempfile
    import xml.etree.ElementTree as ET
    checks = {}
    with tempfile.TemporaryDirectory() as d:
        D = Path(d)
        def run(argv):
            import io, contextlib
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(argv)
            return rc, json.loads(buf.getvalue().strip().splitlines()[-1])
        rc, rep = run(["morph", "--source", "0,0;10,0;10,10;0,10", "--target", "5,0;10,10;0,10", "--output", str(D / "m.svg")])
        root = ET.parse(D / "m.svg").getroot()
        checks["morph: SVG parses, base d is the final state"] = rc == 0 and root.find(".//{http://www.w3.org/2000/svg}path").attrib["d"].count("L") >= 8
        (D / "frag.svg").write_text('<circle cx="50" cy="50" r="30"/>')
        for mode in ("wipe", "iris"):
            rc, rep = run(["reveal", "--fragment", str(D / "frag.svg"), "--mode", mode, "--output", str(D / f"r_{mode}.svg"), "--width", "100", "--height", "100"])
            ET.parse(D / f"r_{mode}.svg")
            checks[f"reveal {mode}: parses with a settled base"] = rc == 0
        (D / "p.svg").write_text('<path d="M10 10 L90 90" stroke="#000" fill="none"/><path d="M10 90 L90 10" stroke="#000" fill="none"/>')
        rc, rep = run(["reveal", "--fragment", str(D / "p.svg"), "--mode", "draw", "--output", str(D / "draw.svg"), "--width", "100", "--height", "100", "--stagger", "0.2"])
        txt = (D / "draw.svg").read_text()
        checks["draw: both paths normalised to pathLength 1, the second delayed through keyTimes (values 1;1;0), begin always 0s"] = txt.count('pathLength="1"') == 2 and 'values="1;1;0"' in txt and txt.count('begin="0s"') == 2
        rc, rep = run(["shape-family", "--kinds", "geometric,star,circle,diamond", "--roundness", "0.3", "--equalise", "--output", str(D / "f.svg")])
        checks["shape-family: roundness is used (Q curves) and members equalised"] = "Q" in (D / "f.svg").read_text() and all("scale_applied" in m for m in rep["members"])
        rc, rep = run(["sequence", "--items", "a,b,c", "--output", str(D / "s.json")])
        doc = json.loads((D / "s.json").read_text())
        checks["sequence: events for track_timeline"] = len(doc["events"]) == 3 and abs(doc["tracks"][1]["enter"] - 0.08) < 1e-9
        rc, rep = run(["grid", "--output", str(D / "g.svg"), "--columns", "4", "--margin", "60", "--gutter", "20", "--baseline", "24"])
        ET.parse(D / "g.svg")
        checks["grid: overlay parses"] = rc == 0 and len(rep["lines"]["columns"]) == 4
        rc, rep = run(["clone", "--source", "50,50", "--destinations", "150,50;250,50;350,50", "--size", "40,40", "--output", str(D / "c.svg")])
        root = ET.parse(D / "c.svg").getroot()
        uses = root.findall(".//{http://www.w3.org/2000/svg}use")
        checks["clone: three copies with source identity and settled base transforms"] = len(uses) == 3 and uses[1].attrib["data-source"] == "src" and "translate(200 0)" in uses[1].attrib["transform"]
        spec = {"viewBox": [0, 0, 200, 100], "title": "Demo", "elements": [
            {"id": "box", "tag": "rect", "attrs": {"x": 10, "y": 10, "width": 40, "height": 40, "fill": "#e11d48", "opacity": 0},
             "tracks": [{"attribute": "opacity", "values": [0, 1], "dur": 0.4, "begin": 0.2, "ease": "ease-out"},
                        {"type": "translate", "values": ["-40 0", "0 0"], "dur": 0.5, "begin": 0.2, "ease": "out-cubic"}]}]}
        (D / "spec.json").write_text(json.dumps(spec))
        rc, rep = run(["smil", str(D / "spec.json"), "--output", str(D / "a.svg")])
        root = ET.parse(D / "a.svg").getroot()
        an = root.findall(".//{http://www.w3.org/2000/svg}animate")[0]
        rect = root.find(".//{http://www.w3.org/2000/svg}rect")
        checks["smil: delay held through keyTimes, base equals final value"] = an.attrib["values"] == "0;0;1" and an.attrib["begin"] == "0s" and abs(float(an.attrib["keyTimes"].split(";")[1]) - 0.2 / 0.6) < 1e-3 and rect.attrib["opacity"] == "1"
        checks["smil: transform track wrapped in a group whose base is the final transform"] = 'transform="translate(0 0)"' in (D / "a.svg").read_text()
        spec["elements"][0]["tracks"][0]["ease"] = "out-back"
        (D / "spec2.json").write_text(json.dumps(spec))
        rc, rep = run(["smil", str(D / "spec2.json"), "--output", str(D / "b.svg")])
        checks["smil: overshoot easing is flagged as invalid keySplines"] = any("leave 0 to 1" in n for n in rep["notes"])
        import io, contextlib
        with contextlib.redirect_stderr(io.StringIO()):
            rc2 = main(["morph", "--source", "0,0;1,0;1,1", "--target", "0,0;1,0;1,1", "--output", str(D / "m.svg")])
        checks["refuses to overwrite"] = rc2 == 2
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="cmd")

    def common(p, size=True):
        p.add_argument("--output", required=False, help="file to write (never replaced without --force)")
        p.add_argument("--force", action="store_true")
        p.add_argument("--title", default="Motion graphic", help="accessible name")
        if size:
            p.add_argument("--width", type=int, default=640)
            p.add_argument("--height", type=int, default=360)
    p = sub.add_parser("morph", help="SMIL polygon or path morph")
    p.add_argument("--source", required=True, help="x,y;x,y;... or d:PATHDATA")
    p.add_argument("--target", required=True, help="x,y;x,y;... or d:PATHDATA")
    p.add_argument("--points", type=int, default=48)
    p.add_argument("--duration", type=float, default=0.7)
    p.add_argument("--fill", default="currentColor")
    p.add_argument("--ease", default="ease-in-out")
    p.add_argument("--no-landmarks", action="store_true")
    common(p)
    p = sub.add_parser("reveal", help="wipe, iris or draw-on reveal of an SVG fragment")
    p.add_argument("--fragment", required=True, help="file with the SVG elements to reveal")
    p.add_argument("--mode", choices=["wipe", "iris", "draw"], default="wipe")
    p.add_argument("--direction", choices=["left", "right", "up", "down"], default="left", help="wipe: the side the reveal comes from")
    p.add_argument("--origin", help="iris centre x,y (default the middle)")
    p.add_argument("--duration", type=float, default=0.6)
    p.add_argument("--stagger", type=float, default=0.0, help="draw: delay between paths")
    p.add_argument("--ease", default="ease-out")
    common(p)
    p = sub.add_parser("shape-family", help="a parametric family of outlines")
    p.add_argument("--kinds", default="geometric,organic,diamond", help="geometric, organic, diamond, star, circle")
    p.add_argument("--vertices", type=int, default=8)
    p.add_argument("--roundness", type=float, default=0.0, help="0 to 0.5: how far corners are cut into curves")
    p.add_argument("--radius", type=float, default=60)
    p.add_argument("--fill", default="#111827")
    p.add_argument("--equalise", action="store_true", help="scale members to the family's median apparent size")
    common(p)
    p.set_defaults(width=720, height=240)
    p = sub.add_parser("sequence", help="enter, accent, settled and exit times")
    p.add_argument("--items", required=True)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--duration", type=float, default=0.5)
    p.add_argument("--stagger", type=float, default=0.08)
    p.add_argument("--hold", type=float, default=0.5)
    p.add_argument("--ease", default="ease-out")
    common(p, size=False)
    p = sub.add_parser("grid", help="review overlay of margins, columns, baselines and safe areas")
    p.add_argument("--margin", type=float, default=60)
    p.add_argument("--columns", type=int, default=0)
    p.add_argument("--gutter", type=float, default=20)
    p.add_argument("--baseline", type=float, default=0, help="baseline unit in px (0 for none)")
    p.add_argument("--safe-action", type=float, default=0.035)
    p.add_argument("--safe-title", type=float, default=0.05)
    common(p)
    p.set_defaults(width=1280, height=720)
    p = sub.add_parser("clone", help="copies that leave a source and settle on destinations")
    p.add_argument("--source", required=True, help="x,y of the source centre")
    p.add_argument("--destinations", required=True, help="x,y;x,y;... centres")
    p.add_argument("--size", default="40,40", help="w,h of the element (for overlap checks and the default shape)")
    p.add_argument("--fragment", help="SVG element with an id to clone instead of the default rectangle")
    p.add_argument("--duration", type=float, default=0.6)
    p.add_argument("--stagger", type=float, default=0.1)
    p.add_argument("--ease", default="out-cubic")
    p.add_argument("--fill", default="#2563eb")
    p.add_argument("--viewbox")
    common(p, size=False)
    p = sub.add_parser("smil", help="SMIL animation from a JSON spec")
    p.add_argument("spec", help="JSON: {viewBox, title, description, elements: [{id, tag, attrs, text, tracks: [{attribute|type, values, times, ease, dur, begin, repeat}]}]}")
    common(p, size=False)
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.cmd:
            ap.error("choose an operator or --self-test")
        if not a.output:
            ap.error(f"{a.cmd} needs --output")
        return {"morph": cmd_morph, "reveal": cmd_reveal, "shape-family": cmd_family, "sequence": cmd_sequence, "grid": cmd_grid, "clone": cmd_clone, "smil": cmd_smil}[a.cmd](a)
    except (ValueError, OSError, core.PathError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
