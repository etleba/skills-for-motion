#!/usr/bin/env python3
"""Check, align and render shape morphs between two SVG paths or polygons.

  compat   subpath count, closure, winding, area ratio, corner (landmark) counts, start points, and what the
           aligned morph does at 25, 50 and 75 percent (self-intersections, collapse), with a recommendation:
           morph, morph with landmarks, stage it, or use another transition.
  align    equal-count point correspondence (landmark-matched when the corner counts agree, otherwise arc-length
           with the best start point and direction), as JSON and as path data.
  check    per-frame metrics for the morph: area, self-intersections, orientation, and the share of a container
           the shape owns (a proxy for figure and ground exchange).
  render   PNG frames of the morph, a labelled contact sheet, the same metrics, and optionally a SMIL SVG whose
           base path is the final state.

Shapes are given as 'd:M0 0 L...', 'points:x,y;x,y;...' or 'svg:file.svg#id' (path, polygon, polyline, rect,
circle or ellipse, with ancestor transforms applied). Exit 0 for PASS or WARN, 1 for FAIL, 2 for invalid input.
Output files are only written to explicit paths and never replaced without --force.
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

TOOL = "svg_path_morph"


# --------------------------------------------------------------------------- loading shapes

def _svg_element_points(el):
    tag = el.tag.split("}")[-1]
    a = el.attrib
    f = lambda k, d=0.0: float(re.sub(r"[a-z%]+$", "", a.get(k, str(d))) or d)
    if tag == "path":
        return a.get("d", ""), None
    if tag in ("polygon", "polyline"):
        nums = [float(v) for v in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", a.get("points", ""))]
        pts = list(zip(nums[0::2], nums[1::2]))
        d = "M" + " L".join(f"{x} {y}" for x, y in pts) + (" Z" if tag == "polygon" else "")
        return d, None
    if tag == "rect":
        x, y, w, h = f("x"), f("y"), f("width"), f("height")
        return f"M{x} {y} H{x + w} V{y + h} H{x} Z", None
    if tag in ("circle", "ellipse"):
        cx, cy = f("cx"), f("cy")
        rx = f("r") if tag == "circle" else f("rx")
        ry = f("r") if tag == "circle" else f("ry")
        return f"M{cx - rx} {cy} A{rx} {ry} 0 1 0 {cx + rx} {cy} A{rx} {ry} 0 1 0 {cx - rx} {cy} Z", None
    raise ValueError(f"<{tag}> is not a shape element this tool reads")


def load_shape(text, name="shape"):
    """Return (subpaths-as-shapes, source description). Prefixes: d:, points:, svg:file#id."""
    if not isinstance(text, str) or ":" not in text:
        raise ValueError(f"{name} must start with d:, points: or svg:")
    kind, _, rest = text.partition(":")
    if kind == "d":
        subs = core.parse_path(rest)
        desc = {"kind": "d", "length": len(rest)}
    elif kind == "points":
        pts = [tuple(float(v) for v in p.split(",")) for p in rest.split(";") if p.strip()]
        if len(pts) < 2 or any(len(p) != 2 for p in pts):
            raise ValueError(f"{name}: points need at least two x,y pairs")
        subs = core.parse_path("M" + " L".join(f"{x} {y}" for x, y in pts) + " Z")
        desc = {"kind": "points", "count": len(pts)}
    elif kind == "svg":
        file, _, ident = rest.partition("#")
        if not ident:
            raise ValueError(f"{name}: svg:file.svg#id needs an id")
        root = ET.parse(file).getroot()
        parent = {c: p for p in root.iter() for c in p}
        target = next((e for e in root.iter() if e.attrib.get("id") == ident), None)
        if target is None:
            raise ValueError(f"{name}: no element with id {ident!r} in {file}")
        d, _ = _svg_element_points(target)
        m = np.eye(3)
        chain, cur = [], target
        while cur is not None:
            chain.append(cur)
            cur = parent.get(cur)
        for node in reversed(chain):
            if node.attrib.get("transform"):
                m = m @ core.parse_transform(node.attrib["transform"])
        subs = [core.transform_subpath(s, m) for s in core.parse_path(d)]
        desc = {"kind": "svg", "file": file, "id": ident}
    else:
        raise ValueError(f"{name}: unknown prefix {kind!r}")
    shapes = core.shapes_from_subpaths(subs)
    if not shapes:
        raise ValueError(f"{name}: no drawable subpath")
    return shapes, desc


def match_shapes(src, dst):
    """Pair subpaths by role and area rank. Returns (pairs, unmatched_source, unmatched_target)."""
    pairs, used = [], set()
    for role in ("outer", "hole"):
        a = [s for s in src if (s["role"] == role if s["closed"] else False)]
        b = [s for s in dst if (s["role"] == role if s["closed"] else False)]
        for x, y in zip(a, b):
            pairs.append((x, y))
            used.add(id(x))
            used.add(id(y))
    oa = [s for s in src if not s["closed"]]
    ob = [s for s in dst if not s["closed"]]
    for x, y in zip(oa, ob):
        pairs.append((x, y))
        used.add(id(x))
        used.add(id(y))
    return pairs, [s["index"] for s in src if id(s) not in used], [s["index"] for s in dst if id(s) not in used]


def align_pair(a, b, n, landmarks, threshold):
    if a["closed"] and b["closed"]:
        return core.align_closed(a["points"], b["points"], n, landmarks, threshold)
    return core.align_open(a["points"], b["points"], n)


# --------------------------------------------------------------------------- frame metrics

def frame_polys(aligned, u_move, u_shape=None):
    out = []
    for (A, B, closed, role) in aligned:
        out.append((core.interpolate_shapes(A, B, u_move, u_shape), closed, role))
    return out


def frame_metrics(polys, container_area=None):
    area = 0.0
    inter = 0
    flips = []
    for pts, closed, role in polys:
        if not closed:
            continue
        a = core.signed_area(pts)
        area += (-1 if role == "hole" else 1) * abs(a)
        flips.append(1 if a >= 0 else -1)
        inter += len(core.self_intersections(pts, True))
    row = {"area": float(area), "self_intersections": int(inter), "orientation": flips[0] if flips else 0}
    if container_area:
        row["ownership_share"] = float(area / container_area)
    return row


def morph_report(src_shapes, dst_shapes, n, landmarks, threshold, frames=24, ease="linear", shape_ease=None, container=None):
    pairs, un_s, un_d = match_shapes(src_shapes, dst_shapes)
    findings = []
    if not pairs:
        raise ValueError("no matching subpaths: one shape has no closed outer subpath and the other has no open path")
    if un_s or un_d:
        findings.append(core.finding("WARN", "subpath-count-mismatch",
                                     f"{len(src_shapes)} source subpaths against {len(dst_shapes)} target; unmatched source {un_s}, unmatched target {un_d}. Stage the topology change instead of morphing across it.",
                                     source=len(src_shapes), target=len(dst_shapes)))
    aligned, rows = [], []
    for a, b in pairs:
        if a["closed"] != b["closed"]:
            findings.append(core.finding("FAIL", "closure-mismatch", "an open path cannot morph into a closed one; draw the open path on, or close it first"))
            continue
        A, B, info = align_pair(a, b, n, landmarks, threshold)
        aligned.append((A, B, a["closed"], a.get("role", "outer")))
        row = {"source_index": a["index"], "target_index": b["index"], "role": a.get("role", "open"), "closed": a["closed"],
               "alignment": info}
        if a["closed"]:
            row["winding_on_screen"] = {"source": "clockwise" if a["signed_area"] > 0 else "counterclockwise",
                                        "target": "clockwise" if b["signed_area"] > 0 else "counterclockwise"}
            if (a["signed_area"] > 0) != (b["signed_area"] > 0):
                findings.append(core.finding("PASS", "winding-reversed", "source and target wind in opposite directions; the alignment reversed the target so the morph does not turn inside out", pair=[a["index"], b["index"]]))
            row["area_ratio_target_to_source"] = float(b["area"] / a["area"]) if a["area"] else None
            ratio = row["area_ratio_target_to_source"]
            if ratio and (ratio > 8 or ratio < 1 / 8):
                findings.append(core.finding("WARN", "large-scale-change", f"area changes {ratio:.2f}x; move and scale first, then change shape (use --shape-ease with a delay)", pair=[a["index"], b["index"]]))
            if info["corners_source"] != info["corners_target"]:
                findings.append(core.finding("WARN", "landmark-mismatch", f"{info['corners_source']} corners against {info['corners_target']}; points are matched by arc length, so corners slide along the other outline", pair=[a["index"], b["index"]]))
            elif info["corners_source"] >= 2 and info["mode"] != "landmarks":
                findings.append(core.finding("WARN", "landmarks-not-used", "equal corner counts but landmark matching was off or impossible with this point count"))
            row["twist_chord_crossings"] = core.chord_crossings(A, B)
            row["start_point_displacement"] = float(np.hypot(*(core.resample_polyline(a["points"], n, True)[0] - core.resample_polyline(b["points"], n, True)[0])))
        rows.append(row)
    if not aligned:
        raise ValueError("nothing could be aligned")
    ease_fn = core.parse_ease(ease)
    shape_fn = core.parse_ease(shape_ease) if shape_ease else None
    metrics = []
    for k in range(frames):
        u = k / (frames - 1) if frames > 1 else 1.0
        um = ease_fn(u)
        us = shape_fn(u) if shape_fn else None
        polys = frame_polys(aligned, um, us)
        m = frame_metrics(polys, container[2] * container[3] if container else None)
        m.update({"frame": k, "t": u})
        metrics.append(m)
    inner = metrics[1:-1] if len(metrics) > 2 else metrics
    bad = [m for m in inner if m["self_intersections"] > 0]
    if bad:
        findings.append(core.finding("WARN", "midpoint-self-intersection", f"{len(bad)} of {len(inner)} in-between frames cross their own outline (first at t={bad[0]['t']:.2f}); the interior will twist. Stage the move, add landmarks, or change the correspondence.", first_t=bad[0]["t"], frames=[m["frame"] for m in bad][:12]))
    end_min = min(metrics[0]["area"], metrics[-1]["area"])
    low = [m for m in inner if end_min > 0 and m["area"] < 0.25 * end_min]
    if low:
        findings.append(core.finding("WARN", "mid-morph-collapse", f"area falls below a quarter of the smaller end shape at t={low[0]['t']:.2f}; the shape pinches through a near-degenerate state", first_t=low[0]["t"]))
    flips = {m["orientation"] for m in metrics if m["orientation"]}
    if len(flips) > 1:
        findings.append(core.finding("FAIL", "orientation-flip", "the outline turns inside out during the morph"))
    own = [m["ownership_share"] for m in metrics if "ownership_share" in m]
    ownership = None
    if own:
        amb = [m["frame"] for m in metrics if 0.4 <= m["ownership_share"] <= 0.6]
        cross = next((m["t"] for a_, m in zip(metrics, metrics[1:]) if (a_["ownership_share"] - 0.5) * (m["ownership_share"] - 0.5) <= 0 and a_["ownership_share"] != m["ownership_share"]), None)
        ownership = {"container_area": container[2] * container[3], "crosses_half_at_t": cross, "ambiguous_frames": amb,
                     "note": "the share of the container the shape covers; a proxy for figure and ground exchange, not a perception measure"}
        if len(amb) > max(2, frames // 6):
            findings.append(core.finding("WARN", "ownership-ambiguous", f"the shape owns 40 to 60 percent of the container for {len(amb)} of {frames} frames; hold the exchange, speed through it, or mask it deliberately"))
    recommend = "morph"
    reasons = []
    if any(f["code"] in ("subpath-count-mismatch",) for f in findings):
        recommend = "stage the topology change (grow or remove the extra subpaths separately), or use another transition"
        reasons.append("subpath counts differ")
    elif any(f["code"] in ("midpoint-self-intersection", "mid-morph-collapse") for f in findings):
        recommend = "stage it: move and scale first, then change shape, or add landmarks"
        reasons.append("intermediate frames are not valid outlines")
    elif any(f["code"] == "landmark-mismatch" for f in findings):
        recommend = "morph, with the corner counts brought into agreement if corners must stay corners"
        reasons.append("corner counts differ")
    else:
        recommend = "morph with landmarks" if any(r["alignment"]["mode"] == "landmarks" for r in rows) else "morph"
    return {"tool": TOOL, "status": core.overall(findings), "pairs": rows, "findings": findings, "recommendation": recommend,
            "reasons": reasons, "frame_metrics": metrics, "ownership": ownership}, aligned


# --------------------------------------------------------------------------- output

def path_d(polys):
    parts = []
    for pts, closed, _ in polys:
        parts.append("M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts) + (" Z" if closed else ""))
    return " ".join(parts)


def spline_for(ease):
    """keySplines text for an easing and any findings; ValueError when it is not a cubic Bezier."""
    if ease is None:
        return "0 0 1 1", []
    text = str(ease).strip().lower()
    if text in core._NAMED:
        v = core._NAMED[text]
    else:
        m = re.fullmatch(r"cubic-bezier\(\s*([^)]*)\)", text)
        if not m:
            raise ValueError(f"easing {ease!r} cannot be written as SMIL keySplines; use a named easing or cubic-bezier(...), or deliver the rendered frames")
        v = [float(x) for x in m.group(1).split(",")]
        if len(v) != 4:
            raise ValueError(f"cubic-bezier needs four numbers, got {len(v)}")
    findings = []
    if any(c < 0 or c > 1 for c in v):
        findings.append(core.finding("WARN", "keysplines-out-of-range",
                                     f"easing {ease!r} gives keySplines {list(v)}, outside 0 to 1; SVG requires every keySplines value in 0 to 1, so browsers may ignore the spline and the SMIL will not match the rendered frames. Use an in-range easing for the SVG, or add an explicit overshoot keyframe.",
                                     ease=str(ease)))
    return " ".join(f"{c:g}" for c in v), findings


def write_smil(aligned, path, dur, spl, fill_from, fill_to, size, force, title="Shape morph"):
    start = path_d(frame_polys(aligned, 0.0))
    end = path_d(frame_polys(aligned, 1.0))
    w, h = size
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img"><title>{title}</title>'
           f'<path d="{end}" fill="{fill_to}" fill-rule="evenodd">'
           f'<animate attributeName="d" values="{start};{end}" keyTimes="0;1" calcMode="spline" keySplines="{spl}" dur="{dur}s" begin="0s" fill="freeze"/>'
           f'<animate attributeName="fill" values="{fill_from};{fill_to}" keyTimes="0;1" calcMode="spline" keySplines="{spl}" dur="{dur}s" begin="0s" fill="freeze"/>'
           f'</path></svg>\n')
    return core.write_text(path, svg, force)


def render_frames(aligned, out_dir, frames, ease, shape_ease, size, margin, fill_from, fill_to, force, sheet_columns=6, background="#ffffff", ss=3):
    from PIL import Image, ImageDraw
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pts_all = np.vstack([np.vstack([A, B]) for A, B, _, _ in aligned])
    x0, y0, x1, y1 = core.bbox(pts_all)
    w, h = size
    scale = min((w * (1 - 2 * margin)) / max(x1 - x0, 1e-9), (h * (1 - 2 * margin)) / max(y1 - y0, 1e-9))
    ox = (w - (x1 - x0) * scale) / 2 - x0 * scale
    oy = (h - (y1 - y0) * scale) / 2 - y0 * scale
    ease_fn = core.parse_ease(ease)
    shape_fn = core.parse_ease(shape_ease) if shape_ease else None
    c0, c1 = core.parse_colour(fill_from), core.parse_colour(fill_to)
    bg = core.parse_colour(background)
    written, thumbs = [], []
    for k in range(frames):
        u = k / (frames - 1) if frames > 1 else 1.0
        polys = frame_polys(aligned, ease_fn(u), shape_fn(u) if shape_fn else None)
        px = [np.column_stack([p[:, 0] * scale + ox, p[:, 1] * scale + oy]) for p, closed, _ in polys if closed]
        cov = core.coverage_from_polys((w, h), px, "evenodd", ss)
        canvas = np.empty((h, w, 3), dtype=np.float32)
        canvas[:] = np.array(bg, dtype=np.float32)
        col = tuple(c0[i] + (c1[i] - c0[i]) * ease_fn(u) for i in range(3))
        canvas = core.composite_over(canvas, cov, col)
        img = core.to_image(canvas)
        written.append(core.save_image(img, out / f"frame_{k:04d}.png", force))
        thumbs.append((k, u, img))
    cols = max(1, min(sheet_columns, len(thumbs)))
    rows = (len(thumbs) + cols - 1) // cols
    tw, th = max(96, w // 2), max(72, h // 2)
    sheet = Image.new("RGB", (cols * tw, rows * (th + 14)), (240, 240, 240))
    dr = ImageDraw.Draw(sheet)
    for i, (k, u, img) in enumerate(thumbs):
        cx, cy = (i % cols) * tw, (i // cols) * (th + 14)
        sheet.paste(img.resize((tw, th), Image.LANCZOS), (cx, cy + 14))
        dr.text((cx + 3, cy + 1), f"{k}  t={u:.2f}", fill=(20, 20, 20))
    contact = core.save_image(sheet, out / "contact.png", force)
    return written, contact


# --------------------------------------------------------------------------- command line

def _load_spec(a):
    spec = {}
    if getattr(a, "spec", None):
        spec = core.load_json(a.spec)
    src = a.source or spec.get("source")
    dst = a.target or spec.get("target")
    if not src or not dst:
        raise ValueError("give --source and --target (or --spec with both)")
    return src, dst, spec


def _common(a, spec):
    n = int(a.points or spec.get("points", 64))
    if n < 8:
        raise ValueError("--points must be at least 8")
    return n, not a.no_landmarks and spec.get("landmarks", True), float(a.corner_degrees or spec.get("corner_degrees", 35.0))


def run(a):
    src_t, dst_t, spec = _load_spec(a)
    src, _ = load_shape(src_t, "source")
    dst, _ = load_shape(dst_t, "target")
    n, lm, thr = _common(a, spec)
    container = None
    if a.container:
        container = [float(v) for v in a.container.split(",")]
        if len(container) != 4 or container[2] <= 0 or container[3] <= 0:
            raise ValueError("--container needs x,y,w,h with positive width and height")
    frames = int(a.frames or 24)
    if frames < 2:
        raise ValueError("--frames must be at least 2")
    report, aligned = morph_report(src, dst, n, lm, thr, frames, a.ease, a.shape_ease, container)
    cmd = a.command
    if cmd == "compat":
        report.pop("frame_metrics", None)
    if cmd == "align":
        report["aligned"] = [{"role": role, "closed": closed, "source_d": path_d([(A, closed, role)]), "target_d": path_d([(B, closed, role)]),
                              "source_points": A.round(3).tolist(), "target_points": B.round(3).tolist()} for A, B, closed, role in aligned]
        report.pop("frame_metrics", None)
    if cmd == "render":
        if not a.out_dir:
            raise ValueError("render needs --out-dir")
        spl = None
        if a.svg_out:
            spl, spline_findings = spline_for(a.ease)
            if a.shape_ease:
                spline_findings.append(core.finding("WARN", "smil-ignores-shape-ease",
                                                    "the SMIL SVG interpolates the whole path with --ease; the separate --shape-ease is only in the rendered frames"))
            report["findings"].extend(spline_findings)
            report["status"] = core.overall(report["findings"])
        w, h = (int(v) for v in a.size.lower().split("x"))
        files, contact = render_frames(aligned, a.out_dir, frames, a.ease, a.shape_ease, (w, h), 0.1, a.fill_from, a.fill_to, a.force, background=a.background)
        report["frames"] = {"count": len(files), "directory": str(Path(a.out_dir).resolve()), "contact_sheet": contact}
        if a.svg_out:
            ab = np.vstack([np.vstack([A, B]) for A, B, _, _ in aligned])
            x0, y0, x1, y1 = core.bbox(ab)
            pad = 0.1 * max(x1 - x0, y1 - y0)
            report["svg"] = _smil_shifted(aligned, a, spl, (x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad))
    core.emit_json(report, a.output, a.force)
    return core.exit_code(report)


def _smil_shifted(aligned, a, spl, vb):
    shifted = [(A - np.array(vb[:2]), B - np.array(vb[:2]), c, r) for A, B, c, r in aligned]
    return write_smil(shifted, a.svg_out, a.dur, spl, a.fill_from, a.fill_to, (round(vb[2], 2), round(vb[3], 2)), a.force)


def self_test():
    sq = "d:M0 0 H10 V10 H0 Z"
    tri = "d:M5 0 L10 10 L0 10 Z"
    circ = "d:M10 5 A5 5 0 1 1 0 5 A5 5 0 1 1 10 5 Z"
    flipped = "d:M0 0 V10 H10 V0 Z"
    donut = "d:M0 0 H30 V30 H0 Z M10 10 V20 H20 V10 Z"
    checks = {}
    s, _ = load_shape(sq)
    r, aligned = morph_report(s, load_shape(flipped)[0], 32, True, 35, 9)
    checks["opposite winding is reversed, not twisted"] = r["status"] != "FAIL" and not any(f["code"] == "orientation-flip" for f in r["findings"])
    checks["square to rotated-start square uses landmarks"] = r["pairs"][0]["alignment"]["mode"] == "landmarks" and r["pairs"][0]["alignment"]["rms"] < 1e-9
    r2, _ = morph_report(s, load_shape(tri)[0], 48, True, 35, 9)
    checks["square to triangle flags the corner counts"] = any(f["code"] == "landmark-mismatch" for f in r2["findings"])
    r3, _ = morph_report(s, load_shape(circ)[0], 48, True, 35, 9)
    checks["square to circle is a valid morph"] = r3["status"] in ("PASS", "WARN") and all(m["self_intersections"] == 0 for m in r3["frame_metrics"])
    r4, _ = morph_report(s, load_shape(donut)[0], 32, True, 35, 9)
    checks["hole without a partner is reported"] = any(f["code"] == "subpath-count-mismatch" for f in r4["findings"])
    # a deliberately twisted correspondence: reverse the target order by hand
    A, B, _ = core.align_closed(load_shape(sq)[0][0]["points"], load_shape(circ)[0][0]["points"], 32, False)
    twisted = [(A, B[::-1], True, "outer")]
    mid = frame_polys(twisted, 0.5)[0][0]
    checks["a reversed correspondence self-intersects at the midpoint"] = len(core.self_intersections(mid, True)) > 0
    r5, _ = morph_report(s, load_shape("d:M0 0 H100 V100 H0 Z")[0], 32, True, 35, 9, container=[0, 0, 100, 100])
    checks["ownership share is reported against the container"] = r5["ownership"] is not None
    checks["a named easing becomes its own keySplines, not linear"] = spline_for("out-cubic") == ("0.215 0.61 0.355 1", [])
    checks["an overshooting easing is flagged for SMIL"] = any(f["code"] == "keysplines-out-of-range" for f in spline_for("out-back")[1])
    try:
        spline_for("steps(4)")
        checks["steps cannot be written as keySplines"] = False
    except ValueError:
        checks["steps cannot be written as keySplines"] = True
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="command")
    for name, help_ in (("compat", "morph compatibility and recommendation"), ("align", "equal-count correspondence"),
                        ("check", "per-frame validity metrics"), ("render", "frames, contact sheet, optional SMIL")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--source", help="d:..., points:... or svg:file.svg#id")
        p.add_argument("--target", help="d:..., points:... or svg:file.svg#id")
        p.add_argument("--spec", help="JSON with source, target and optional points, landmarks, corner_degrees")
        p.add_argument("--points", type=int, help="points per outline (default 64)")
        p.add_argument("--no-landmarks", action="store_true", help="match by arc length only")
        p.add_argument("--corner-degrees", type=float, help="turn angle that counts as a corner (default 35)")
        p.add_argument("--frames", type=int, help="in-between samples including both ends (default 24)")
        p.add_argument("--ease", default="linear", help="easing for the move (name, cubic-bezier(...), steps(n)); --svg-out takes only a name or cubic-bezier")
        p.add_argument("--shape-ease", help="separate easing for the size-normalised shape change")
        p.add_argument("--container", help="x,y,w,h region whose share the shape owns (figure and ground proxy)")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing outputs")
        if name == "render":
            p.add_argument("--out-dir", help="folder for frame_NNNN.png and contact.png")
            p.add_argument("--size", default="640x480", help="WxH (default 640x480)")
            p.add_argument("--fill-from", default="#1f2937")
            p.add_argument("--fill-to", default="#e11d48")
            p.add_argument("--background", default="#ffffff")
            p.add_argument("--svg-out", help="write a SMIL SVG (base path is the final state)")
            p.add_argument("--dur", type=float, default=0.8, help="SMIL duration in seconds")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.command:
            ap.error("choose compat, align, check, render or --self-test")
        return run(a)
    except (ValueError, OSError, core.PathError, ET.ParseError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
