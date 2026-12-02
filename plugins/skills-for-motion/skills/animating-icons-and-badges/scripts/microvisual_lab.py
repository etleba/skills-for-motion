#!/usr/bin/env python3
"""Build compact data marks as SVG that keep the data's meaning at badge size.

Every mode separates "no data" from zero, keeps the declared interval or denominator, reports what
the reduction to a few pixels hides, and writes a <title> plus a suggested text alternative.

Modes (JSON spec "mode"):
  sparkline  values (null = gap), optional "times" (same length, increasing) so uneven samples are spaced
             by time, optional threshold band and min/max/last marks. When there are more values than
             pixel columns it draws a per-column min-max envelope, so peaks survive.
  bars       values (null = missing stub, 0 = baseline tick, negatives below zero), drawn on the current
             values' own scale. With "previous" values and "animate": true, bars grow from their previous
             heights (finite, settles on data); when the previous values need a wider scale, the values
             change on the shared scale first and the scale then settles on the current values.
  strip      part-to-whole shares of a declared denominator; an unaccounted remainder is hatched;
             segments thinner than min_px are reported (and merged into "other" when merge_small).
             Stated percentages are whole numbers that add up to 100 (largest remainder).
  states     intervals of discrete states over a window, clipped to it; "unknown" is hatched, not
             coloured as a state; interruptions narrower than min_px are widened and reported.
  events     event times over a window, binned per pixel column; observation gaps are hatched so
             "no observation" never reads as "no event".
  bullet     a value against a threshold or band on a stated scale; out-of-range values get an edge
             arrow; an unknown value gets a hollow marker.
  matrix     rows x columns of support states drawn as distinct shapes (filled, cross, dash, ring),
             so colour is never the only cue.
  calendar   dated values in week columns with declared intensity thresholds; missing days differ
             from zero days.

Usage:
  microvisual_lab.py --input spec.json --output mark.svg [--report r.json] [--force]
  microvisual_lab.py --self-test
Spec keys common to all modes: mode, width, height, title, colour (default currentColor).
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finite, load_json, write_text  # noqa: E402

STATE_COLOURS = {"ok": "#2da44e", "pass": "#2da44e", "up": "#2da44e", "warn": "#bf8700", "degraded": "#bf8700",
                 "fail": "#cf222e", "down": "#cf222e", "error": "#cf222e", "skip": "#8c959f", "unsupported": "#8c959f"}
HATCH = ('<pattern id="hatch" width="3" height="3" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         '<rect width="3" height="3" fill="none"/><line x1="0" y1="0" x2="0" y2="3" stroke="#8c959f" stroke-width="1"/></pattern>')


def _n(value):
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _svg(width, height, title, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(width)}" height="{_n(height)}" '
            f'viewBox="0 0 {_n(width)} {_n(height)}" role="img" aria-label="{html.escape(title, quote=True)}">'
            f'<title>{html.escape(title)}</title><defs>{HATCH}{defs}</defs>{body}</svg>\n')


def sparkline(spec):
    values = [None if v is None else finite(v, "values[]") for v in spec["values"]]
    known = [v for v in values if v is not None]
    if not known:
        raise ValueError("sparkline needs at least one known value")
    w, h, pad = float(spec.get("width", 80)), float(spec.get("height", 16)), float(spec.get("padding", 1.5))
    lo, hi = spec.get("scale", [min(known), max(known)])
    lo, hi = finite(lo, "scale[0]"), finite(hi, "scale[1]")
    band = spec.get("band")
    if band:
        lo, hi = min(lo, band[0]), max(hi, band[1])
    span = hi - lo or 1.0
    colour = spec.get("colour", "currentColor")

    def y(v):
        return pad + (hi - v) / span * (h - 2 * pad)

    n = len(values)
    times = spec.get("times")
    if times is not None:
        if len(times) != n:
            raise ValueError("times must match values in length")
        times = [finite(t, "times[]") for t in times]
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("times must increase strictly")
    # x position as a 0..1 fraction of the plot: by time when times are given, otherwise by index
    if times is not None and n > 1:
        frac = [(t - times[0]) / (times[-1] - times[0]) for t in times]
    else:
        frac = [i / (n - 1) for i in range(n)] if n > 1 else [0.5]
    columns = max(1, int(w - 2 * pad))
    body, report = [], {"values": n, "gaps": sum(v is None for v in values), "min": min(known), "max": max(known),
                        "spacing": "by time" if times is not None else "by index (give 'times' when samples are uneven)"}
    if band:
        body.append(f'<rect x="0" y="{_n(y(band[1]))}" width="{_n(w)}" height="{_n(y(band[0]) - y(band[1]))}" fill="{colour}" opacity="0.12"/>')
    if n > columns:
        report["drawing"] = "min-max envelope per pixel column"
        chunks = [[] for _ in range(columns)]
        for f, v in zip(frac, values):
            if v is not None:
                chunks[min(columns - 1, int(f * columns))].append(v)
        for c, chunk in enumerate(chunks):
            if chunk:
                x = pad + c + 0.5
                body.append(f'<line x1="{_n(x)}" x2="{_n(x)}" y1="{_n(y(max(chunk)))}" y2="{_n(y(min(chunk)) + 0.01)}" '
                            f'stroke="{colour}" stroke-width="1"/>')
    else:
        report["drawing"] = "polyline, broken at gaps"
        xs = [pad + f * (w - 2 * pad) for f in frac] if n > 1 else [w / 2]
        segment = []
        for x, v in list(zip(xs, values)) + [(None, None)]:
            if v is None:
                if len(segment) > 1:
                    body.append(f'<polyline fill="none" stroke="{colour}" stroke-width="1.25" stroke-linejoin="round" '
                                f'points="{" ".join(f"{_n(px)},{_n(py)}" for px, py in segment)}"/>')
                elif len(segment) == 1:
                    body.append(f'<circle cx="{_n(segment[0][0])}" cy="{_n(segment[0][1])}" r="1" fill="{colour}"/>')
                segment = []
            else:
                segment.append((x, y(v)))
        marks = spec.get("marks", ["last"])
        indices = {"last": max(i for i, v in enumerate(values) if v is not None),
                   "max": values.index(max(known)), "min": values.index(min(known))}
        for name in marks:
            i = indices[name]
            body.append(f'<circle cx="{_n(xs[i])}" cy="{_n(y(values[i]))}" r="1.75" fill="{colour}"/>')
    title = spec.get("title") or f"{n} values from {min(known):g} to {max(known):g}, latest {known[-1]:g}"
    report["alt"] = title + (f"; {report['gaps']} missing" if report["gaps"] else "")
    return _svg(w, h, title, "".join(body)), report


def bars(spec):
    values = [None if v is None else finite(v, "values[]") for v in spec["values"]]
    previous = spec.get("previous")
    if previous is not None and len(previous) != len(values):
        raise ValueError("previous must match values in length (same keys, same order)")
    if previous is not None:
        previous = [None if p is None else finite(p, "previous[]") for p in previous]
    current =[v for v in values if v is not None]
    w, h, gap = float(spec.get("width", 60)), float(spec.get("height", 16)), float(spec.get("gap", 1))
    # the settled scale is the current data's own; previous values never stretch it
    lo, hi = min(0.0, min(current or [0.0])), max(0.0, max(current or [1.0]))
    bw = (w - gap * (len(values) - 1)) / len(values)
    colour = spec.get("colour", "currentColor")
    animate = bool(spec.get("animate")) and previous is not None
    dur = finite(spec.get("duration_s", 0.45), "duration_s", minimum=0.05)
    # previous values outside the settled scale: change values on the shared scale, then rescale
    prior = [p for p in (previous or []) if p is not None]
    ulo, uhi = (min(lo, min(prior or [0.0])), max(hi, max(prior or [0.0]))) if animate else (lo, hi)
    staged = (ulo, uhi) != (lo, hi)

    def geometry(v, a, b):
        span = b - a or 1.0
        zero = h * b / span
        top, height = (zero - v / span * h, v / span * h) if v >= 0 else (zero, -v / span * h)
        return top, max(height, 0.75), zero

    def animation(attribute, frames):
        times, splines = ("0;0.6;1", "0.2 0 0 1;0.2 0 0 1") if len(frames) == 3 else ("0;1", "0.2 0 0 1")
        return (f'<animate attributeName="{attribute}" values="{";".join(_n(f) for f in frames)}" dur="{_n(dur)}s" '
                f'fill="freeze" calcMode="spline" keyTimes="{times}" keySplines="{splines}"/>')

    zero, uzero = geometry(0, lo, hi)[2], geometry(0, ulo, uhi)[2]
    body, missing, report = [], [], {"bars": len(values), "bar_width": round(bw, 2), "scale": [lo, hi]}
    if bw < 1:
        report["warning"] = "bars are narrower than one pixel; use fewer bars or a sparkline"
    for i, v in enumerate(values):
        x = i * (bw + gap)
        if v is None:
            missing.append(i)
            stub = f'<rect x="{_n(x)}" y="{_n(zero - 2)}" width="{_n(bw)}" height="2" fill="url(#hatch)"'
            body.append(stub + (f'>{animation("y", [uzero - 2, uzero - 2, zero - 2])}</rect>' if staged else "/>"))
            continue
        top, height, _ = geometry(v, lo, hi)
        rect = f'<rect x="{_n(x)}" y="{_n(top)}" width="{_n(bw)}" height="{_n(height)}" fill="{colour}"'
        p = previous[i] if animate else None
        if staged:
            # every bar shares the moving scale; an item with no previous value starts at its own value
            ptop, pheight, _ = geometry(v if p is None else p, ulo, uhi)
            utop, uheight, _ = geometry(v, ulo, uhi)
            rect += f'>{animation("y", [ptop, utop, top])}{animation("height", [pheight, uheight, height])}</rect>'
        elif p is not None and p != v:
            ptop, pheight, _ = geometry(p, lo, hi)
            rect += f'>{animation("y", [ptop, top])}{animation("height", [pheight, height])}</rect>'
        else:
            rect += "/>"
        body.append(rect)
    line = f'<line x1="0" x2="{_n(w)}" y1="{_n(zero)}" y2="{_n(zero)}" stroke="{colour}" stroke-width="0.5" opacity="0.5"'
    body.append(line + (f'>{animation("y1", [uzero, uzero, zero])}{animation("y2", [uzero, uzero, zero])}</line>' if staged else "/>"))
    report.update({"missing": missing, "animated": animate})
    if staged:
        report["rescale"] = {"from": [ulo, uhi], "to": [lo, hi],
                             "note": "values change on the scale that holds both states (first 60% of the duration), then the scale settles on the current values"}
    if animate:
        report["note"] = ("bars grow from their previous values with SMIL, which ignores reduced-motion settings; "
                          "the base attributes are the new data, so build without 'animate' for a static variant")
    title = spec.get("title") or f"{len(values)} bars" + (f", {len(missing)} missing" if missing else "")
    report["alt"] = title
    return _svg(w, h, title, "".join(body)), report


def strip(spec):
    items = spec["items"]
    w, h = float(spec.get("width", 80)), float(spec.get("height", 8))
    total = sum(finite(i["value"], "items[].value", minimum=0) for i in items)
    denominator = finite(spec.get("denominator", total), "denominator", minimum=0)
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    if total > denominator * (1 + 1e-9):
        raise ValueError("parts add up to more than the declared denominator")
    min_px = float(spec.get("min_px", 2))
    small = [i["label"] for i in items if i["value"] / denominator * w < min_px]
    if spec.get("merge_small") and small:
        kept = [i for i in items if i["label"] not in small]
        kept.append({"label": "other", "value": sum(i["value"] for i in items if i["label"] in small), "colour": "#8c959f"})
        items = kept
    body, x, palette = [], 0.0, ["#0969da", "#bf3989", "#1a7f37", "#9a6700", "#8250df", "#cf222e"]
    for k, item in enumerate(items):
        seg = item["value"] / denominator * w
        body.append(f'<rect x="{_n(x)}" width="{_n(seg)}" height="{_n(h)}" fill="{item.get("colour", palette[k % len(palette)])}"/>')
        x += seg
        if k < len(items) - 1:
            body.append(f'<rect x="{_n(x - 0.5)}" width="1" height="{_n(h)}" fill="#ffffff"/>')
    unaccounted = denominator - total
    if unaccounted > 1e-12:
        body.append(f'<rect x="{_n(x)}" width="{_n(w - x)}" height="{_n(h)}" fill="url(#hatch)"/>')
    # whole percentages by largest remainder, so the stated shares (and any unaccounted part) add up to 100
    values = [i["value"] for i in items] + ([unaccounted] if unaccounted > 1e-12 else [])
    exact = [100 * v / denominator for v in values]
    whole = [math.floor(e) for e in exact]
    for k in sorted(range(len(exact)), key=lambda k: whole[k] - exact[k])[:max(0, 100 - sum(whole))]:
        whole[k] += 1
    shares = [{"label": i["label"], "percent": p} for i, p in zip(items, whole)]
    text = [f'{s["label"]} {s["percent"]}%' for s in shares]
    if unaccounted > 1e-12:
        shares.append({"label": "unaccounted", "percent": whole[-1]})
        text.append(f"{whole[-1]}% unaccounted")
    title = spec.get("title") or ", ".join(text)
    return _svg(w, h, title, "".join(body)), {"segments": len(items), "denominator": denominator, "unaccounted": unaccounted,
                                              "shares_percent": shares, "thinner_than_min_px": small,
                                              "merged": bool(spec.get("merge_small") and small), "alt": title}


def states(spec):
    t0, t1 = finite(spec["window"][0], "window[0]"), finite(spec["window"][1], "window[1]")
    if t1 <= t0:
        raise ValueError("window must run forward")
    w, h, min_px = float(spec.get("width", 80)), float(spec.get("height", 8)), float(spec.get("min_px", 1))
    scale = w / (t1 - t0)
    body, widened, covered = [], [], 0.0
    for k, iv in enumerate(sorted(spec["intervals"], key=lambda r: r["start"])):
        a, b = max(t0, finite(iv["start"], "start")), min(t1, finite(iv["end"], "end"))
        if b <= a:
            continue
        covered += b - a
        x, width = (a - t0) * scale, (b - a) * scale
        if width < min_px:
            widened.append({"index": k, "state": iv["state"], "width_px": round(width, 3)})
            x, width = x - (min_px - width) / 2, min_px
        state = str(iv["state"]).lower()
        fill = "url(#hatch)" if state == "unknown" else STATE_COLOURS.get(state, "#57606a")
        body.append(f'<rect x="{_n(x)}" width="{_n(width)}" height="{_n(h)}" fill="{fill}"/>')
    uncovered = (t1 - t0) - covered
    if uncovered > 1e-9:
        body.insert(0, f'<rect width="{_n(w)}" height="{_n(h)}" fill="url(#hatch)"/>')
    title = spec.get("title") or f"state over {t1 - t0:g} {spec.get('unit', 'time units')}"
    return _svg(w, h, title, "".join(body)), {"widened_brief_intervals": widened, "unobserved_time": uncovered,
                                              "alt": title + (f"; {uncovered:g} unobserved" if uncovered > 1e-9 else "")}


def events(spec):
    t0, t1 = finite(spec["window"][0], "window[0]"), finite(spec["window"][1], "window[1]")
    w, h = float(spec.get("width", 80)), float(spec.get("height", 10))
    columns = max(1, int(w))
    bins = [0] * columns
    outside = 0
    for t in spec["events"]:
        t = finite(t, "events[]")
        if not t0 <= t < t1:
            outside += 1
            continue
        bins[min(columns - 1, int((t - t0) / (t1 - t0) * columns))] += 1
    body = []
    for a, b in spec.get("gaps", []):
        x0, x1 = (max(t0, a) - t0) / (t1 - t0) * w, (min(t1, b) - t0) / (t1 - t0) * w
        body.append(f'<rect x="{_n(x0)}" width="{_n(x1 - x0)}" height="{_n(h)}" fill="url(#hatch)"/>')
    peak = max(bins) or 1
    colour = spec.get("colour", "currentColor")
    for c, count in enumerate(bins):
        if count:
            mark = h * (0.45 + 0.55 * count / peak)
            body.append(f'<rect x="{c}" y="{_n(h - mark)}" width="1" height="{_n(mark)}" fill="{colour}"/>')
    merged = sum(1 for b in bins if b > 1)
    title = spec.get("title") or f"{sum(bins)} events over the window"
    return _svg(w, h, title, "".join(body)), {"events_in_window": sum(bins), "outside_window": outside,
                                              "columns_with_several_events": merged, "alt": title}


def bullet(spec):
    lo, hi = finite(spec["scale"][0], "scale[0]"), finite(spec["scale"][1], "scale[1]")
    w, h = float(spec.get("width", 60)), float(spec.get("height", 10))
    colour = spec.get("colour", "currentColor")

    def x(v):
        return (min(max(v, lo), hi) - lo) / (hi - lo) * w

    body = [f'<rect width="{_n(w)}" height="{_n(h)}" fill="{colour}" opacity="0.08"/>']
    if spec.get("band"):
        a, b = spec["band"]
        body.append(f'<rect x="{_n(x(a))}" width="{_n(x(b) - x(a))}" height="{_n(h)}" fill="{colour}" opacity="0.2"/>')
    if spec.get("threshold") is not None:
        t = x(finite(spec["threshold"], "threshold"))
        body.append(f'<rect x="{_n(t - 0.5)}" width="1" height="{_n(h)}" fill="{colour}"/>')
    value = spec.get("value")
    state = "unknown"
    if value is None:
        body.append(f'<circle cx="{_n(w / 2)}" cy="{_n(h / 2)}" r="{_n(h / 3)}" fill="none" stroke="{colour}" stroke-width="1"/>')
    else:
        v = finite(value, "value")
        state = "below" if v < lo else "above" if v > hi else "in range"
        if lo <= v <= hi:
            body.append(f'<rect x="0" y="{_n(h / 3)}" width="{_n(x(v))}" height="{_n(h / 3)}" fill="{colour}"/>')
        else:
            tip = w if v > hi else 0
            body.append(f'<path d="M{_n(tip)} {_n(h / 2)} L{_n(tip - (3 if v > hi else -3))} {_n(h / 2 - 3)} '
                        f'L{_n(tip - (3 if v > hi else -3))} {_n(h / 2 + 3)} Z" fill="{colour}"/>')
    title = spec.get("title") or (f"value {value} ({state})" if value is not None else "value unknown")
    return _svg(w, h, title, "".join(body)), {"state": state, "alt": title}


def matrix(spec):
    rows, cols, cells = spec["rows"], spec["columns"], spec["cells"]
    size, gap = float(spec.get("cell", 8)), float(spec.get("gap", 2))
    w, h = len(cols) * (size + gap) - gap, len(rows) * (size + gap) - gap
    body, counts = [], {}
    for r, row in enumerate(rows):
        for c, col in enumerate(cols):
            state = str(cells.get(f"{row}|{col}", "unknown")).lower()
            counts[state] = counts.get(state, 0) + 1
            x, y, s = c * (size + gap), r * (size + gap), size
            colour = STATE_COLOURS.get(state, "#57606a")
            if state in ("pass", "ok", "supported"):
                body.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(s)}" height="{_n(s)}" rx="1" fill="{colour}"/>')
            elif state in ("fail", "error"):
                body.append(f'<path d="M{_n(x + 1)} {_n(y + 1)}L{_n(x + s - 1)} {_n(y + s - 1)}M{_n(x + s - 1)} {_n(y + 1)}L{_n(x + 1)} {_n(y + s - 1)}" '
                            f'stroke="{colour}" stroke-width="1.6"/>')
            elif state in ("unsupported", "skip"):
                body.append(f'<rect x="{_n(x + 1)}" y="{_n(y + s / 2 - 0.75)}" width="{_n(s - 2)}" height="1.5" fill="{colour}"/>')
            else:
                body.append(f'<circle cx="{_n(x + s / 2)}" cy="{_n(y + s / 2)}" r="{_n(s / 2 - 1)}" fill="none" stroke="{colour}" stroke-width="1"/>')
    title = spec.get("title") or ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))
    return _svg(w, h, title, "".join(body)), {"counts": counts, "alt": title,
                                              "note": "row and column labels belong in adjacent text or the linked page"}


def calendar(spec):
    start, end = dt.date.fromisoformat(spec["start"]), dt.date.fromisoformat(spec["end"])
    data = {dt.date.fromisoformat(k): v for k, v in spec["values"].items()}
    thresholds = spec.get("thresholds", [1, 3, 6, 10])
    size, gap = float(spec.get("cell", 7)), float(spec.get("gap", 1))
    first_weekday = 0 if spec.get("week_start", "monday") == "monday" else 6
    offset = (start.weekday() - first_weekday) % 7
    days = (end - start).days + 1
    weeks = math.ceil((offset + days) / 7)
    colour = spec.get("colour", "#1a7f37")
    body, missing, zero = [], 0, 0
    for k in range(days):
        day = start + dt.timedelta(days=k)
        slot = offset + k
        x, y = (slot // 7) * (size + gap), (slot % 7) * (size + gap)
        value = data.get(day)
        if value is None:
            missing += 1
            body.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(size)}" height="{_n(size)}" fill="url(#hatch)"/>')
            continue
        level = sum(value >= t for t in thresholds)
        if value == 0:
            zero += 1
        opacity = 0.08 if level == 0 else 0.25 + 0.75 * level / len(thresholds)
        body.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(size)}" height="{_n(size)}" rx="1" fill="{colour}" opacity="{_n(opacity)}"/>')
    w, h = weeks * (size + gap) - gap, 7 * (size + gap) - gap
    title = spec.get("title") or f"{days} days from {start} to {end}"
    return _svg(w, h, title, "".join(body)), {"days": days, "missing_days": missing, "zero_days": zero, "weeks": weeks,
                                              "thresholds": thresholds, "alt": title + f"; {missing} days without data"}


MODES = {"sparkline": sparkline, "bars": bars, "strip": strip, "states": states, "events": events,
         "bullet": bullet, "matrix": matrix, "calendar": calendar}


def build(spec):
    mode = spec.get("mode")
    if mode not in MODES:
        raise ValueError(f"mode must be one of {sorted(MODES)}")
    return MODES[mode](spec)


def _self_test():
    import xml.etree.ElementTree as ET
    from badge_svg_lint import lint
    out = {}
    cases = {
        "sparkline": {"mode": "sparkline", "values": [3, 4, None, 6, 5, 9, 8], "band": [4, 7], "marks": ["last", "max"]},
        "sparkline_dense": {"mode": "sparkline", "width": 40, "values": [0] * 200 + [50] + [0] * 199},
        "bars": {"mode": "bars", "values": [3, 0, None, -2, 5], "previous": [1, 0, None, -1, 6], "animate": True},
        "strip": {"mode": "strip", "items": [{"label": "py", "value": 60}, {"label": "c", "value": 30}, {"label": "sh", "value": 1}],
                  "denominator": 100, "merge_small": True},
        "states": {"mode": "states", "window": [0, 100], "intervals": [{"start": 0, "end": 40, "state": "up"},
                   {"start": 40, "end": 40.4, "state": "down"}, {"start": 40.4, "end": 90, "state": "up"},
                   {"start": 90, "end": 120, "state": "unknown"}]},
        "events": {"mode": "events", "window": [0, 80], "events": [1, 1.2, 10, 79.9, 85], "gaps": [[40, 50]]},
        "bullet": {"mode": "bullet", "scale": [0, 100], "threshold": 80, "value": 112},
        "matrix": {"mode": "matrix", "rows": ["py3.11", "py3.12"], "columns": ["linux", "mac"],
                   "cells": {"py3.11|linux": "pass", "py3.11|mac": "fail", "py3.12|linux": "unsupported"}},
        "calendar": {"mode": "calendar", "start": "2026-09-01", "end": "2026-09-30",
                     "values": {"2026-09-01": 0, "2026-09-02": 4, "2026-09-03": 12}},
    }
    reports = {}
    for name, spec in cases.items():
        svg, report = build(spec)
        ET.fromstring(svg)
        verdict = lint(svg, "img")
        assert verdict["status"] in ("PASS", "WARN") and not [f for f in verdict["findings"] if f["status"] == "FAIL"], (name, verdict)
        reports[name] = report
    assert reports["sparkline"]["gaps"] == 1 and "envelope" in reports["sparkline_dense"]["drawing"]
    dense_svg = build(cases["sparkline_dense"])[0]
    assert 'y1="1.5"' in dense_svg, "the single peak must survive the per-column envelope"
    assert reports["bars"]["missing"] == [2] and reports["bars"]["animated"]
    assert reports["strip"]["merged"] and reports["strip"]["thinner_than_min_px"] == ["sh"] and abs(reports["strip"]["unaccounted"] - 9) < 1e-9
    assert reports["states"]["widened_brief_intervals"][0]["state"] == "down"
    assert reports["events"]["outside_window"] == 1 and reports["events"]["columns_with_several_events"] == 1
    assert reports["bullet"]["state"] == "above"
    assert reports["matrix"]["counts"] == {"pass": 1, "fail": 1, "unsupported": 1, "unknown": 1}
    assert reports["calendar"]["missing_days"] == 27 and reports["calendar"]["zero_days"] == 1
    timed = build({"mode": "sparkline", "values": [0, 10, 0], "times": [0, 1, 10]})[0]
    assert 'points="1.5,14.5 9.2,1.5 78.5,14.5"' in timed, "uneven samples must be spaced by time"
    thirds = build({"mode": "strip", "items": [{"label": "a", "value": 1}, {"label": "b", "value": 1}, {"label": "c", "value": 1}]})[1]
    assert sum(s["percent"] for s in thirds["shares_percent"]) == 100, "stated shares must add up to 100"
    shrink_svg, shrink = build({"mode": "bars", "values": [2, 3], "previous": [10, 3], "animate": True})
    assert shrink["scale"] == [0.0, 3.0] and shrink["rescale"]["from"] == [0.0, 10.0]
    assert 'height="16"' in shrink_svg and 'keyTimes="0;0.6;1"' in shrink_svg, "settled bars use the current scale, reached in a separate rescale"
    for bad in ({"mode": "strip", "items": [{"label": "a", "value": 80}, {"label": "b", "value": 40}], "denominator": 100},
                {"mode": "bars", "values": [1, 2], "previous": [1]}, {"mode": "sparkline", "values": [None]}):
        try:
            build(bad)
            raise AssertionError(f"accepted {bad}")
        except ValueError:
            pass
    out["modes"] = sorted(cases)
    return {"status": "PASS", **out}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", help="JSON spec")
    parser.add_argument("--output", help="SVG path")
    parser.add_argument("--report")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.input or not args.output:
        parser.error("--input and --output are required")
    svg, report = build(load_json(args.input))
    report["output"] = write_text(args.output, svg, args.force, sources=[args.input])
    emit_json({"tool": "microvisual_lab", "status": "PASS", **report}, args.report, args.force, sources=[args.input])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
