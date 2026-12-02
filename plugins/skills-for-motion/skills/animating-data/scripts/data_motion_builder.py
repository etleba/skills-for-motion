#!/usr/bin/env python3
"""Build animated SVG data transitions, axes and annotation cue timing.

  chart        a staged chart transition as one SMIL SVG, from a chart-transition spec (the same
               model and plan chart_transition_render.py draws): bars, points or line segments,
               moving axis ticks and gridlines, intervals, missing markers and category labels.
               Every animated attribute is sampled from the model at stage boundaries and inside
               each stage, begins at 0 s and freezes on the final state; the base attributes ARE the
               final state, so a host that never animates, a screenshot and a reduced-motion
               viewer all see the settled comparison. A still copy is swapped in under
               prefers-reduced-motion. Value labels appear once values have settled.
  marks        a keyed transition between two mark sets already in screen coordinates
               ({"marks": [{"id", "x", "y", "r", "opacity", "fill"}]}). Persistent marks move and
               resize, entering marks fade in where they land, exiting marks fade out where they
               stood; nothing grows from zero. --engine css (honours reduced motion) or smil.
               Stagger follows the target's left-to-right order and --max-spread caps it.
  axis         a static SVG axis from tick values, or nice ticks for --domain lo,hi.
  annotations  enter / hold / exit cue times for annotation records. A record may anchor to a
               stage of a transition_plan.py plan ("after_stage": "values"), so a caption arrives
               with the change it explains; --reading-rate warns when a hold is shorter than the
               words need at that rate.
  self-test

Every output refuses to overwrite without --force.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _chart_model as cm  # noqa: E402
from _data_io import emit_json, finding, finite, load_json, overall, run_cli, write_text  # noqa: E402

MARK = "#2f6db5"
# the still copy is hidden by a presentation attribute, so a host that drops <style> shows only the
# animation (which settles on the same state); the rule below swaps them for reduced-motion viewers
REDUCED = "<style>@media (prefers-reduced-motion: reduce){.motion{display:none}.still{visibility:visible}}</style>"


def _n(v):
    text = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _anim(attr, samples, times, total, base):
    """SMIL animate that starts at 0 s, holds its first value and freezes on BASE (the settled value)."""
    vals = [_n(v) if isinstance(v, (int, float)) else str(v) for v in samples]
    settled = _n(base) if isinstance(base, (int, float)) else str(base)
    if len(set(vals)) == 1 and vals[0] == settled:
        return ""  # never changes: the base attribute already says it
    kt = ";".join(_n(t / total) if total > 0 else "0" for t in times)
    return (f'<animate attributeName="{attr}" begin="0s" dur="{_n(total)}s" fill="freeze" calcMode="linear" '
            f'keyTimes="{kt}" values="{";".join(vals)}"/>')


def sample_times(schedule, total, per_stage=8):
    pts = {0.0, total}
    for s in schedule:
        a, b = s["start"], s["end"]
        for i in range(per_stage + 1):
            pts.add(round(a + (b - a) * i / per_stage, 6))
    return sorted(t for t in pts if 0 <= t <= total)


def build_chart(spec, plan=None, per_stage=8):
    from transition_plan import make_plan
    model, report = make_plan(spec) if plan is None else (cm.load(spec), plan)
    if plan is not None:
        cm.prepare_layouts(model)
    schedule, total = report["schedule"], max(report["total"], 1e-3)
    times = sample_times(schedule, total, per_stage)
    states = [cm.frame_state(model, schedule, t) for t in times]
    final = states[-1]
    ch = model.chart
    left, top, right, bottom = model.plot
    yscale = ch["y"]["scale"]
    colours = ch.get("colours", {})
    motion, still = [], []
    findings = list(report["findings"])

    def series(key, getter):
        return [getter(st, key) for st in states]

    def mark_of(st, key):
        return next(m for m in st["marks"] if m["key"] == key)
    def tick_label_map(layer, scale):
        """Each tick value's label, chosen with its neighbours in the last sample that shows it."""
        out = {}
        for st in states:
            vals = [tk["value"] for tk in st[layer]]
            for v, lab in zip(vals, cm.tick_labels(vals, scale)):
                out[round(v, 9)] = lab
        return out
    # gridlines and tick labels: every tick value that is ever shown, placed and faded per sample
    tick_values = sorted({tk["value"] for st in states for tk in st["y_ticks"]})
    ylabels = tick_label_map("y_ticks", yscale)
    for v in tick_values:
        ys, ops = [], []
        for st in states:
            tk = next((x for x in st["y_ticks"] if abs(x["value"] - v) < 1e-9), None)
            ys.append(cm.project(v, st["y_domain"], bottom, top, yscale) if cm.contains(st["y_domain"], v, 1e-6) else bottom)
            ops.append(tk["opacity"] if tk else 0.0)
        fy, fo = ys[-1], ops[-1]
        label = ylabels[round(v, 9)]
        g = (f'<line x1="{_n(left)}" x2="{_n(right)}" y1="{_n(fy)}" y2="{_n(fy)}" stroke="#e4e7eb" opacity="{_n(fo)}">'
             f'{_anim("y1", ys, times, total, fy)}{_anim("y2", ys, times, total, fy)}{_anim("opacity", ops, times, total, fo)}</line>'
             f'<text x="{_n(left - 6)}" y="{_n(fy)}" text-anchor="end" dominant-baseline="middle" font-size="11" '
             f'fill="#57606a" opacity="{_n(fo)}">{_anim("y", ys, times, total, fy)}{_anim("opacity", ops, times, total, fo)}'
             f'{html.escape(label)}</text>')
        motion.append(g)
        if fo > 0.001:
            still.append(f'<line x1="{_n(left)}" x2="{_n(right)}" y1="{_n(fy)}" y2="{_n(fy)}" stroke="#e4e7eb"/>'
                         f'<text x="{_n(left - 6)}" y="{_n(fy)}" text-anchor="end" dominant-baseline="middle" '
                         f'font-size="11" fill="#57606a">{html.escape(label)}</text>')
    if ch["type"] != "bar":
        # a point or line chart has a quantitative or time x axis: its ticks move with the x domain like the y ticks do
        xscale = ch["x"]["scale"]
        xlabels = tick_label_map("x_ticks", xscale)
        for v in sorted({tk["value"] for st in states for tk in st["x_ticks"]}):
            xs, ops = [], []
            for st in states:
                tk = next((x for x in st["x_ticks"] if abs(x["value"] - v) < 1e-9), None)
                xs.append(cm.project(v, st["x_domain"], left, right, xscale) if cm.contains(st["x_domain"], v, 1e-6) else left)
                ops.append(tk["opacity"] if tk else 0.0)
            fx, fo = xs[-1], ops[-1]
            label = html.escape(xlabels[round(v, 9)])
            motion.append(f'<line x1="{_n(fx)}" x2="{_n(fx)}" y1="{_n(bottom)}" y2="{_n(bottom + 4)}" stroke="#57606a" '
                          f'opacity="{_n(fo)}">{_anim("x1", xs, times, total, fx)}{_anim("x2", xs, times, total, fx)}'
                          f'{_anim("opacity", ops, times, total, fo)}</line>'
                          f'<text x="{_n(fx)}" y="{_n(bottom + 16)}" text-anchor="middle" font-size="11" fill="#57606a" '
                          f'opacity="{_n(fo)}">{_anim("x", xs, times, total, fx)}{_anim("opacity", ops, times, total, fo)}{label}</text>')
            if fo > 0.001:
                still.append(f'<line x1="{_n(fx)}" x2="{_n(fx)}" y1="{_n(bottom)}" y2="{_n(bottom + 4)}" stroke="#57606a"/>'
                             f'<text x="{_n(fx)}" y="{_n(bottom + 16)}" text-anchor="middle" font-size="11" '
                             f'fill="#57606a">{label}</text>')
    keys = [m["key"] for m in final["marks"]]

    def whisker(key, cxs):
        """The interval as an animated whisker that moves between its real before and after bounds."""
        ops = [mark_of(st, key)["interval_opacity"] for st in states]
        if max(ops) <= 0.001:
            return
        lo, hi = [], []
        for st in states:
            mk = mark_of(st, key)
            if mk["lower"] is not None:
                lo.append(cm.project(mk["lower"], st["y_domain"], bottom, top, yscale))
                hi.append(cm.project(mk["upper"], st["y_domain"], bottom, top, yscale))
            else:
                lo.append(lo[-1] if lo else bottom)
                hi.append(hi[-1] if hi else bottom)
        f = (cxs[-1], lo[-1], hi[-1], ops[-1])
        motion.append(f'<line x1="{_n(f[0])}" x2="{_n(f[0])}" y1="{_n(f[1])}" y2="{_n(f[2])}" stroke="#24292f" '
                      f'opacity="{_n(f[3])}">' + _anim("x1", cxs, times, total, f[0]) + _anim("x2", cxs, times, total, f[0])
                      + _anim("y1", lo, times, total, f[1]) + _anim("y2", hi, times, total, f[2])
                      + _anim("opacity", ops, times, total, f[3]) + "</line>")
        if f[3] > 0.001:
            still.append(f'<line x1="{_n(f[0])}" x2="{_n(f[0])}" y1="{_n(f[1])}" y2="{_n(f[2])}" stroke="#24292f"/>')
    for key in keys:
        fm = mark_of(final, key)
        col = fm.get("colour") or colours.get(key) or colours.get(str(fm.get("series"))) or ch.get("colour", MARK)
        if ch["type"] == "bar":
            cx = series(key, lambda st, k: mark_of(st, k)["geometry"]["cx"])
            w = series(key, lambda st, k: mark_of(st, k)["geometry"]["width"])
            base = series(key, lambda st, k: mark_of(st, k)["geometry"]["base"])
            topv = [mark_of(st, key)["geometry"].get("top", b) for st, b in zip(states, base)]
            x = [c - ww / 2 for c, ww in zip(cx, w)]
            y = [min(t, b) for t, b in zip(topv, base)]
            hgt = [abs(b - t) for t, b in zip(topv, base)]
            op = series(key, lambda st, k: mark_of(st, k)["opacity"])
            fx, fy, fw, fh, fo = x[-1], y[-1], w[-1], hgt[-1], op[-1]
            motion.append(f'<rect x="{_n(fx)}" y="{_n(fy)}" width="{_n(fw)}" height="{_n(fh)}" fill="{col}" opacity="{_n(fo)}">'
                          + "".join(_anim(a, v, times, total, f) for a, v, f in
                                    (("x", x, fx), ("y", y, fy), ("width", w, fw), ("height", hgt, fh), ("opacity", op, fo)))
                          + "</rect>")
            if fo > 0.001 and fm["value"] is not None:
                still.append(f'<rect x="{_n(fx)}" y="{_n(fy)}" width="{_n(fw)}" height="{_n(fh)}" fill="{col}"/>')
            whisker(key, cx)
            mop = series(key, lambda st, k: mark_of(st, k)["missing_opacity"])
            if max(mop) > 0.001:
                kind = next((mark_of(st, key)["missing"] for st in reversed(states) if mark_of(st, key)["missing"]), None)
                label = cm.MISSING_LABEL.get(kind, "missing")
                motion.append(f'<g opacity="{_n(mop[-1])}">{_anim("opacity", mop, times, total, mop[-1])}'
                              f'<rect x="{_n(fx)}" y="{_n(base[-1] - 10)}" width="{_n(fw)}" height="10" fill="none" '
                              f'stroke="#8c959f" stroke-dasharray="2 2"/><text x="{_n(cx[-1])}" y="{_n(base[-1] - 12)}" '
                              f'text-anchor="middle" font-size="10" fill="#57606a">{html.escape(label)}</text></g>')
                if mop[-1] > 0.001:
                    still.append(f'<rect x="{_n(fx)}" y="{_n(base[-1] - 10)}" width="{_n(fw)}" height="10" fill="none" '
                                 f'stroke="#8c959f" stroke-dasharray="2 2"/><text x="{_n(cx[-1])}" y="{_n(base[-1] - 12)}" '
                                 f'text-anchor="middle" font-size="10" fill="#57606a">{html.escape(label)}</text>')
            pres = series(key, lambda st, k: mark_of(st, k)["label_opacity"])
            lab = html.escape(fm["label"])
            motion.append(f'<text x="{_n(cx[-1])}" y="{_n(bottom + 16)}" text-anchor="middle" font-size="11" fill="#1f2328" '
                          f'opacity="{_n(pres[-1])}">{_anim("x", cx, times, total, cx[-1])}'
                          f'{_anim("opacity", pres, times, total, pres[-1])}{lab}</text>')
            if pres[-1] > 0.001:
                still.append(f'<text x="{_n(cx[-1])}" y="{_n(bottom + 16)}" text-anchor="middle" font-size="11" '
                             f'fill="#1f2328">{lab}</text>')
            # SMIL cannot count a number, so the exact value appears when the values have landed, and only
            # while its mark is present (an entering mark has no label before it, a splitting or merging
            # one loses it as the label of its successor arrives)
            v_end = next((s["end"] for s in schedule if s["id"] == "values"), 0.0)
            lab_op = [o if t >= v_end - 1e-9 else 0.0
                      for o, t in zip(series(key, lambda st, k: mark_of(st, k)["value_label_opacity"]), times)]
            if fm["value"] is not None and max(lab_op) > 0.001 and ch.get("labels"):
                text = html.escape(cm.format_value(fm["value"], model.fmt))
                ly = fy if fm["upper"] is None else min(fy, cm.project(fm["upper"], final["y_domain"], bottom, top, yscale))
                motion.append(f'<text x="{_n(cx[-1])}" y="{_n(ly - 4)}" text-anchor="middle" font-size="11" fill="#1f2328" '
                              f'opacity="{_n(lab_op[-1])}">{_anim("opacity", lab_op, times, total, lab_op[-1])}{text}</text>')
                if lab_op[-1] > 0.001:
                    still.append(f'<text x="{_n(cx[-1])}" y="{_n(ly - 4)}" text-anchor="middle" font-size="11" '
                                 f'fill="#1f2328">{text}</text>')
        elif ch["type"] == "point":
            if not fm.get("geometry"):
                continue
            cxs = [mark_of(st, key).get("geometry", {}).get("cx", fm["geometry"]["cx"]) for st in states]
            cys = [mark_of(st, key).get("geometry", {}).get("cy", fm["geometry"].get("cy", bottom)) for st in states]
            op = series(key, lambda st, k: mark_of(st, k)["opacity"])
            fcx, fcy, fo = cxs[-1], cys[-1], op[-1]
            motion.append(f'<circle cx="{_n(fcx)}" cy="{_n(fcy)}" r="5" fill="{col}" opacity="{_n(fo)}">'
                          + "".join(_anim(a, v, times, total, f) for a, v, f in (("cx", cxs, fcx), ("cy", cys, fcy), ("opacity", op, fo)))
                          + "</circle>")
            if fo > 0.001:
                still.append(f'<circle cx="{_n(fcx)}" cy="{_n(fcy)}" r="5" fill="{col}"/>')
            whisker(key, cxs)
    if ch["type"] == "line":
        by_series = {}
        for key in keys:
            by_series.setdefault(mark_of(final, key).get("series") or "_", []).append(key)
        for name, ks in by_series.items():
            ks.sort(key=lambda k: mark_of(final, k).get("x_value") or 0)
            col = colours.get(str(name)) or ch.get("colour", MARK)
            for a, b in zip(ks, ks[1:]):
                pts = {"x1": [], "y1": [], "x2": [], "y2": [], "opacity": []}
                for st in states:
                    ma, mb = mark_of(st, a), mark_of(st, b)
                    ok = ma["value"] is not None and mb["value"] is not None and ma.get("geometry") and mb.get("geometry") \
                        and "cy" in ma["geometry"] and "cy" in mb["geometry"]
                    pts["x1"].append(ma["geometry"]["cx"] if ok else (pts["x1"][-1] if pts["x1"] else left))
                    pts["y1"].append(ma["geometry"]["cy"] if ok else (pts["y1"][-1] if pts["y1"] else bottom))
                    pts["x2"].append(mb["geometry"]["cx"] if ok else (pts["x2"][-1] if pts["x2"] else left))
                    pts["y2"].append(mb["geometry"]["cy"] if ok else (pts["y2"][-1] if pts["y2"] else bottom))
                    pts["opacity"].append(min(ma["opacity"], mb["opacity"]) if ok else 0.0)
                f = {k: v[-1] for k, v in pts.items()}
                motion.append(f'<line x1="{_n(f["x1"])}" y1="{_n(f["y1"])}" x2="{_n(f["x2"])}" y2="{_n(f["y2"])}" '
                              f'stroke="{col}" stroke-width="2.5" stroke-linecap="round" opacity="{_n(f["opacity"])}">'
                              + "".join(_anim(k, v, times, total, f[k]) for k, v in pts.items()) + "</line>")
                if f["opacity"] > 0.001:
                    still.append(f'<line x1="{_n(f["x1"])}" y1="{_n(f["y1"])}" x2="{_n(f["x2"])}" y2="{_n(f["y2"])}" '
                                 f'stroke="{col}" stroke-width="2.5" stroke-linecap="round"/>')
        findings.append(finding("WARN", "line-interval-not-in-svg",
                                "line intervals and missing markers are drawn in rendered frames only; use "
                                "chart_transition_render.py when the band must be seen") if model.interval else
                        finding("PASS", "line-segments", "line drawn as keyed segments"))
    baseline = cm.project(0.0 if cm.contains(final["y_domain"], 0.0) and yscale != "log" else final["y_domain"][0],
                          final["y_domain"], bottom, top, yscale)
    axis = f'<line x1="{_n(left)}" x2="{_n(right)}" y1="{_n(baseline)}" y2="{_n(baseline)}" stroke="#57606a"/>'
    title = html.escape(ch.get("title") or f"{ch['type']} chart transition")
    desc = html.escape(f"{model.meta['before'].get('label') or 'before'} to {model.meta['after'].get('label') or 'after'}; "
                       f"stages: {', '.join(s['id'] for s in schedule)}")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{model.width}" height="{model.height}" '
           f'viewBox="0 0 {model.width} {model.height}" role="img" aria-label="{title}" font-family="Verdana, Arial, sans-serif">'
           f'<title>{title}</title><desc>{desc}</desc>{REDUCED}<rect width="100%" height="100%" fill="#ffffff"/>'
           f'<g class="motion">{"".join(motion)}</g><g class="still" visibility="hidden">{"".join(still)}</g>{axis}</svg>\n')
    return svg, {"tool": "data_motion_builder", "operation": "chart", "status": overall(findings), "total": total,
                 "samples": len(times), "stages": [s["id"] for s in schedule], "findings": findings}


def _load_marks(path):
    data = load_json(path) if str(path).endswith(".json") else json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("marks", data) if isinstance(data, dict) else data
    out = {}
    for i, m in enumerate(rows):
        key = str(m["id"])
        if key in out:
            raise ValueError(f"{path}: mark id {key!r} appears twice")
        out[key] = {"x": finite(m["x"], f"marks[{i}].x"), "y": finite(m["y"], f"marks[{i}].y"),
                    "r": finite(m.get("r", 5), f"marks[{i}].r", minimum=0),
                    "opacity": finite(m.get("opacity", 1), f"marks[{i}].opacity", minimum=0, maximum=1),
                    "fill": str(m.get("fill", MARK))}
    return out


def build_marks(src, dst, width, height, duration, stagger, max_spread, easing, engine):
    keys = sorted(set(src) | set(dst), key=lambda k: ((dst.get(k) or src[k])["x"], k))
    persist = [k for k in keys if k in src and k in dst]
    delay = stagger
    if len(keys) > 1 and max_spread is not None and stagger * (len(keys) - 1) > max_spread:
        delay = max_spread / (len(keys) - 1)
    elems, css = [], []
    spline = {"ease": "0.25 0.1 0.25 1", "ease-out": "0 0 0.58 1", "ease-in-out": "0.42 0 0.58 1",
              "linear": "0 0 1 1"}.get(easing, "0.42 0 0.58 1")
    total = duration + delay * (len(keys) - 1)
    for i, k in enumerate(keys):
        s, d = src.get(k), dst.get(k)
        end = d or s           # the settled state: the target, or where an exiting mark stood
        o0 = s["opacity"] if s else 0.0
        o1 = d["opacity"] if d else 0.0
        x0, y0, r0 = (s or d)["x"], (s or d)["y"], (s or d)["r"]
        x1, y1, r1 = end["x"], end["y"], end["r"]
        mid = f"m{i}"
        fill = html.escape(end["fill"])
        begin = i * delay
        if engine == "smil":
            kt = f"0;{_n(begin / total)};{_n((begin + duration) / total)};1" if total > 0 else "0;0;1;1"
            anim = ""
            for attr, a, b in (("cx", x0, x1), ("cy", y0, y1), ("r", r0, r1), ("opacity", o0, o1)):
                if abs(a - b) > 1e-9:
                    anim += (f'<animate attributeName="{attr}" begin="0s" dur="{_n(total)}s" fill="freeze" calcMode="spline" '
                             f'keyTimes="{kt}" keySplines="0 0 1 1;{spline};0 0 1 1" values="{_n(a)};{_n(a)};{_n(b)};{_n(b)}"/>')
            elems.append(f'<circle id="{mid}" data-key="{html.escape(k)}" cx="{_n(x1)}" cy="{_n(y1)}" r="{_n(r1)}" '
                         f'fill="{fill}" opacity="{_n(o1)}">{anim}</circle>')
        else:
            sc = r0 / r1 if r1 > 0 else 1.0
            css.append(f"#{mid}{{transform-box:fill-box;transform-origin:center;animation:{mid} {_n(duration)}s {easing} "
                       f"{_n(begin)}s both}}@keyframes {mid}{{from{{transform:translate({_n(x0 - x1)}px,{_n(y0 - y1)}px) "
                       f"scale({sc:.4f});opacity:{_n(o0)}}}to{{transform:none;opacity:{_n(o1)}}}}}")
            elems.append(f'<circle id="{mid}" data-key="{html.escape(k)}" cx="{_n(x1)}" cy="{_n(y1)}" r="{_n(r1)}" '
                         f'fill="{fill}" opacity="{_n(o1)}"/>')
    style = "".join(css) + "@media (prefers-reduced-motion: reduce){circle{animation:none!important}}"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
           f'<style>{style}</style>{"".join(elems)}</svg>\n')
    return svg, {"tool": "data_motion_builder", "operation": "marks", "status": "PASS", "engine": engine,
                 "persist": len(persist), "enter": len([k for k in keys if k not in src]),
                 "exit": len([k for k in keys if k not in dst]), "per_item_delay": round(delay, 6),
                 "total": round(total, 6)}


def build_axis(ticks, width, height, margin, y, orient):
    if not ticks:
        raise ValueError("no ticks")
    lo, hi = min(ticks), max(ticks)
    span = (hi - lo) or 1.0
    items = []
    if orient == "bottom":
        for v in ticks:
            x = margin + (v - lo) / span * (width - 2 * margin)
            items.append(f'<line x1="{_n(x)}" y1="{_n(y)}" x2="{_n(x)}" y2="{_n(y + 6)}" stroke="currentColor"/>'
                         f'<text x="{_n(x)}" y="{_n(y + 20)}" text-anchor="middle" font-size="12">{v:g}</text>')
        line = f'<line x1="{_n(margin)}" y1="{_n(y)}" x2="{_n(width - margin)}" y2="{_n(y)}" stroke="currentColor"/>'
    else:
        for v in ticks:
            yy = height - margin - (v - lo) / span * (height - 2 * margin)
            items.append(f'<line x1="{_n(y - 6)}" y1="{_n(yy)}" x2="{_n(y)}" y2="{_n(yy)}" stroke="currentColor"/>'
                         f'<text x="{_n(y - 9)}" y="{_n(yy)}" text-anchor="end" dominant-baseline="middle" font-size="12">{v:g}</text>')
        line = f'<line x1="{_n(y)}" y1="{_n(margin)}" x2="{_n(y)}" y2="{_n(height - margin)}" stroke="currentColor"/>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
            f'{line}{"".join(items)}</svg>\n')


def build_annotations(records, start, duration, enter, stagger, plan=None, reading_rate=None):
    stages = {s["id"]: s for s in (plan or {}).get("schedule", [])}
    out, findings = [], []
    for i, x in enumerate(records):
        anchor = x.get("after_stage")
        if anchor:
            if anchor not in stages:
                raise ValueError(f"annotation {x.get('id', i)} anchors to stage {anchor!r}, which the plan does not have")
            s0 = stages[anchor]["end"] + float(x.get("offset", 0.0))
        else:
            s0 = float(x.get("start", start + i * stagger))
        dur = float(x.get("duration", duration))
        rec = {"id": x.get("id", f"a{i}"), "text": x.get("text", ""), "enter": round(s0, 6),
               "hold_start": round(s0 + enter, 6), "exit": round(s0 + dur, 6)}
        if anchor:
            rec["anchored_to"] = anchor
        if reading_rate:
            words = len(str(rec["text"]).split())
            need = words / reading_rate
            rec["hold"] = round(rec["exit"] - rec["hold_start"], 6)
            if rec["hold"] < need:
                findings.append(finding("WARN", "hold-shorter-than-reading",
                                        f"{rec['id']}: {words} words need about {need:.2f} s at {reading_rate:g} words/s; "
                                        f"the hold is {rec['hold']:.2f} s. Lengthen it, shorten the text or let the viewer advance",
                                        id=rec["id"]))
        out.append(rec)
    out.sort(key=lambda r: r["enter"])
    return {"annotations": out}, findings


def _self_test():
    import xml.etree.ElementTree as ET
    spec = {"chart": {"type": "bar", "key": "id", "y": {"field": "v"}, "labels": True, "width": 320, "height": 200},
            "before": {"label": "2023", "rows": [{"id": "a", "v": 10}, {"id": "b", "v": 20}, {"id": "c", "v": 30}]},
            "after": {"label": "2024", "rows": [{"id": "a", "v": 55}, {"id": "b", "v": None, "missing": "suppressed"},
                                               {"id": "d", "v": 15}]}}
    svg, rep = build_chart(spec)
    root = ET.fromstring(svg)
    ns = "{http://www.w3.org/2000/svg}"
    anims = root.iter(ns + "animate")
    assert all(a.get("begin") == "0s" and a.get("fill") == "freeze" for a in anims)
    # settle-first: each animated rect's base attributes equal its last animated value
    for rect in root.iter(ns + "rect"):
        for a in rect.findall(ns + "animate"):
            assert a.get("values").split(";")[-1] == rect.get(a.get("attributeName")), (a.get("attributeName"), rect.attrib)
    assert "prefers-reduced-motion" in svg and rep["stages"] == ["exit", "rescale", "relayout", "values", "enter"]
    assert "suppressed" in svg
    # a merge and a split: the settled still shows only the settled marks' labels, each label animates on its own timing
    ms = {"chart": {"type": "bar", "key": "r", "y": {"field": "n"}, "labels": True, "format": {"integer": True},
                    "width": 320, "height": 200},
          "before": {"rows": [{"r": "N", "n": 14}, {"r": "S", "n": 9}, {"r": "E", "n": 22}]},
          "after": {"rows": [{"r": "NS", "n": 25}, {"r": "E1", "n": 12}, {"r": "E2", "n": 13}]},
          "mapping": [{"kind": "merge", "sources": ["N", "S"], "target": "NS"},
                      {"kind": "split", "source": "E", "targets": ["E1", "E2"]}]}
    msvg, mrep = build_chart(ms)
    mroot = ET.fromstring(msvg)
    still = [g for g in mroot.iter(ns + "g") if g.get("class") == "still"][0]
    still_text = sorted("".join(t.itertext()) for t in still.iter(ns + "text") if (t.text or "").strip())
    assert all(x in still_text for x in ("NS", "E1", "E2", "12", "13")), still_text
    assert "N" not in still_text and "E" not in still_text and "22" not in still_text, still_text
    motion_text = {"".join(t.itertext()): t for t in mroot.iter(ns + "text")}
    assert "N" in motion_text and "E" in motion_text, "the parts' labels exist while they are still on screen"
    assert motion_text["E"].get("opacity") == "0", "a label that has been replaced settles hidden, not at opacity 1"
    pspec = {"chart": {"type": "line", "series": "s", "x": {"field": "t"}, "y": {"field": "v", "zero": False}},
             "before": {"rows": [{"s": "m", "t": i, "v": i * 2} for i in range(4)]},
             "after": {"rows": [{"s": "m", "t": i, "v": i * 3} for i in range(5)]}}
    lsvg, lrep = build_chart(pspec)
    assert lsvg.count("<line") >= 4 and lrep["status"] in ("PASS", "WARN")
    # a line chart's x axis is labelled in the SVG as it is in the frames (a time axis reads as dates, not ordinals)
    tspec = {"chart": {"type": "line", "series": "s", "x": {"field": "d", "scale": "time"}, "y": {"field": "v", "zero": False}},
             "before": {"rows": [{"s": "m", "d": f"2024-{i + 1:02d}-01", "v": i + 1} for i in range(6)]},
             "after": {"rows": [{"s": "m", "d": f"2024-{i + 1:02d}-01", "v": 2 * i + 1} for i in range(6)]}}
    tsvg, _ = build_chart(tspec)
    xtexts = ["".join(t.itertext()) for t in ET.fromstring(tsvg).iter(ns + "text")]
    assert any(x.startswith("2024-0") for x in xtexts), xtexts
    src = {"a": {"x": 10, "y": 10, "r": 4, "opacity": 1, "fill": MARK}, "b": {"x": 50, "y": 20, "r": 4, "opacity": 1, "fill": MARK}}
    dst = {"a": {"x": 30, "y": 15, "r": 6, "opacity": 1, "fill": MARK}, "c": {"x": 70, "y": 40, "r": 4, "opacity": 1, "fill": MARK}}
    for engine in ("css", "smil"):
        msvg, mrep = build_marks(src, dst, 100, 60, 0.6, 0.1, 0.1, "ease-in-out", engine)
        mroot = ET.fromstring(msvg)
        circles = {c.get("data-key"): c for c in mroot.iter(ns + "circle")}
        assert circles["a"].get("cx") == "30" and circles["b"].get("opacity") == "0" and circles["c"].get("opacity") == "1"
        assert mrep["per_item_delay"] == 0.05 and "scale(0.001" not in msvg
    ax = build_axis(cm.ticks(cm.nice_domain(0, 47)), 300, 60, 20, 20, "bottom")
    assert ET.fromstring(ax) is not None and ">50<" in ax
    plan = {"schedule": [{"id": "values", "start": 1.0, "end": 1.8}]}
    ann, f = build_annotations([{"id": "n1", "text": "Bristol rose by fourteen points after the new line opened",
                                 "after_stage": "values", "duration": 1.5}], 0, 1.5, 0.25, 0.15, plan, reading_rate=4.0)
    assert ann["annotations"][0]["enter"] == 1.8 and any(x["code"] == "hold-shorter-than-reading" for x in f)
    return {"tool": "data_motion_builder", "status": "PASS",
            "checked": ["chart settle-first SMIL", "reduced-motion still", "missing marker", "merge and split label timing",
                        "line segments",
                        "marks css and smil honest enter/exit", "capped stagger", "axis nice ticks", "anchored annotations",
                        "reading-time warning"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("chart", help="staged chart transition as a settle-first SMIL SVG")
    p.add_argument("spec")
    p.add_argument("--plan", help="use this transition_plan.py output's schedule")
    p.add_argument("--samples-per-stage", type=int, default=8)
    p.add_argument("--output", required=True)
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("marks", help="animated SVG transition between keyed mark sets in screen coordinates")
    p.add_argument("--source", required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--width", type=int, default=800)
    p.add_argument("--height", type=int, default=450)
    p.add_argument("--duration", type=float, default=0.7)
    p.add_argument("--stagger", type=float, default=0.0, help="per-mark delay in left-to-right order of the target")
    p.add_argument("--max-spread", type=float, help="cap on the total stagger spread")
    p.add_argument("--easing", default="ease-in-out", help="ease, ease-out, ease-in-out or linear")
    p.add_argument("--engine", choices=("css", "smil"), default="css")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("axis", help="static SVG axis from tick values")
    p.add_argument("--ticks", help="comma-separated tick values")
    p.add_argument("--domain", help="lo,hi: compute nice ticks instead")
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--orient", choices=("bottom", "left"), default="bottom")
    p.add_argument("--width", type=int, default=800)
    p.add_argument("--height", type=int, default=120)
    p.add_argument("--margin", type=float, default=48)
    p.add_argument("--y", type=float, default=60, help="axis line position (row for bottom, column for left)")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("annotations", help="enter/hold/exit cue timing for annotation records")
    p.add_argument("--input", required=True)
    p.add_argument("--plan", help="transition_plan.py output for after_stage anchors")
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--duration", type=float, default=1.5)
    p.add_argument("--enter", type=float, default=0.25)
    p.add_argument("--stagger", type=float, default=0.15)
    p.add_argument("--reading-rate", type=float, help="words per second the audience reads at; warns on short holds")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    sub.add_parser("self-test")
    a = parser.parse_args()
    if a.cmd == "self-test":
        emit_json(_self_test())
        return 0
    if a.cmd == "chart":
        from _schema_check import require_valid
        spec = load_json(a.spec)
        require_valid(spec, "chart-transition.schema.json")
        svg, rep = build_chart(spec, load_json(a.plan) if a.plan else None, a.samples_per_stage)
        rep["output"] = write_text(a.output, svg, a.force, [a.spec])
        emit_json(rep, a.report, a.force, [a.spec])
        return 1 if rep["status"] == "FAIL" else 0
    if a.cmd == "marks":
        svg, rep = build_marks(_load_marks(a.source), _load_marks(a.target), a.width, a.height, a.duration,
                               a.stagger, a.max_spread, a.easing, a.engine)
        rep["output"] = write_text(a.output, svg, a.force, [a.source, a.target])
        emit_json(rep)
        return 0
    if a.cmd == "axis":
        if a.domain:
            lo, hi = (float(v) for v in a.domain.split(","))
            ticks = cm.ticks(cm.nice_domain(lo, hi, a.count), a.count)
        elif a.ticks:
            ticks = [float(x) for x in a.ticks.split(",") if x.strip()]
        else:
            parser.error("give --ticks or --domain")
        path = write_text(a.output, build_axis(ticks, a.width, a.height, a.margin, a.y, a.orient), a.force)
        emit_json({"tool": "data_motion_builder", "operation": "axis", "status": "PASS", "ticks": ticks, "output": path})
        return 0
    data = load_json(a.input)
    records = data.get("annotations", [])
    out, findings = build_annotations(records, a.start, a.duration, a.enter, a.stagger,
                                      load_json(a.plan) if a.plan else None, a.reading_rate)
    out.update({"status": overall(findings), "findings": findings})
    path = write_text(a.output, json.dumps(out, indent=2) + "\n", a.force, [a.input, a.plan])
    emit_json({"tool": "data_motion_builder", "operation": "annotations", "status": out["status"],
               "count": len(out["annotations"]), "findings": findings, "output": path})
    return 0


if __name__ == "__main__":
    run_cli(main)
