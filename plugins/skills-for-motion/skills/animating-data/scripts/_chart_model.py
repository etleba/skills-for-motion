#!/usr/bin/env python3
"""Chart model shared by transition_plan.py, chart_transition_render.py and data_motion_builder.py.

Import only; this module has no command line.

It turns a before/after dataset pair and a chart description into:
  * marks keyed by a typed identity (1 and "1" are refused as the same key; duplicates are refused);
  * missing values with a declared kind, never zero;
  * scales (linear, log, band, time) with nice ticks;
  * a classification of what changed (exits, entrances, value updates, missingness changes,
    reorders, category-set changes, axis domain growth or shrinkage, interval definition changes,
    unit, definition and denominator changes, merges, splits and renames);
  * a dependency-ordered stage list in which axis rescaling has its own stage and is placed so that
    no visible value is ever outside the axis;
  * the eased state of every mark, tick and interval at any time t of a schedule, with checks that
    values move only in value stages, domains only in rescale stages, intervals contain their
    estimates and nothing visible is clipped.
"""
from __future__ import annotations

import datetime as dt
import math

from _data_io import finding, finite

MISSING_KINDS = ("not_observed", "unavailable", "suppressed", "redacted", "not_applicable", "pending")
MISSING_LABEL = {"not_observed": "no data", "unavailable": "unavailable", "suppressed": "suppressed",
                 "redacted": "redacted", "not_applicable": "n/a", "pending": "pending"}
INTERVAL_KINDS = ("confidence", "prediction", "credible", "empirical", "range", "tolerance")
DEFAULT_TIMING = {"exit": 0.4, "merge": 0.7, "rescale": 0.6, "relayout": 0.6, "values": 0.8, "reorder": 0.7,
                  "uncertainty": 0.5, "split": 0.7, "enter": 0.45}
DEFAULT_HOLD = {"rescale": 0.2, "values": 0.4, "uncertainty": 0.3}
STAGE_ORDER = ("exit", "merge", "rescale-x-out", "rescale-x", "rescale-out", "rescale", "relayout", "values",
               "uncertainty", "rescale-x-in", "rescale-in", "reorder", "split", "enter")
VALUE_STAGES = {"values", "merge", "split"}


# ---------------------------------------------------------------- keys and rows
def canonical_key(raw, field):
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"key field {field!r} has an unusable value {raw!r}")
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    if isinstance(raw, (int, float)):
        return str(raw), "number"
    if isinstance(raw, str):
        if not raw.strip():
            raise ValueError(f"key field {field!r} has an empty string")
        return raw, "string"
    raise ValueError(f"key field {field!r} must be a string or number, got {type(raw).__name__}")


def row_key(row, fields, types):
    parts = []
    for f in fields:
        if f not in row:
            raise ValueError(f"a row has no key field {f!r}: {row}")
        text, kind = canonical_key(row[f], f)
        seen = types.setdefault((f, text), kind)
        if seen != kind:
            raise ValueError(f"key {text!r} in field {f!r} appears both as a number and as a string; "
                             "make the key type consistent before joining")
        parts.append(text)
    return "|".join(parts)


def parse_x(value, scale, name):
    if scale == "time":
        if isinstance(value, str):
            try:
                return float(dt.date.fromisoformat(value[:10]).toordinal())
            except ValueError as exc:
                raise ValueError(f"{name}: {value!r} is not an ISO date") from exc
        return finite(value, name)
    return finite(value, name)


# ---------------------------------------------------------------- scales and ticks
def nice_step(span, count):
    if span <= 0:
        return 1.0
    raw = span / max(count, 1)
    power = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * power * (1 + 1e-9):
            return m * power
    return 10 * power


def nice_domain(lo, hi, count=5, scale="linear"):
    if scale == "log":
        if lo <= 0:
            raise ValueError("a log scale needs positive values")
        return [10 ** math.floor(math.log10(lo) + 1e-12), 10 ** math.ceil(math.log10(hi) - 1e-12)]
    if hi == lo:
        hi = lo + (abs(lo) or 1.0)
    step = nice_step(hi - lo, count)
    return [math.floor(lo / step + 1e-9) * step, math.ceil(hi / step - 1e-9) * step]


def time_ticks(domain, count=6):
    """Calendar ticks on day ordinals: month starts every 1, 2, 3, 6 or 12 months, so labels are real dates."""
    lo, hi = dt.date.fromordinal(int(math.ceil(domain[0]))), dt.date.fromordinal(int(math.floor(domain[1])))
    months = (hi.year - lo.year) * 12 + hi.month - lo.month + 1
    step = next((s for s in (1, 2, 3, 6, 12, 24, 60) if months / s <= count), 120)
    y, mth = lo.year, lo.month
    if lo.day != 1:
        mth += 1
    out = []
    while True:
        y += (mth - 1) // 12
        mth = (mth - 1) % 12 + 1
        d = dt.date(y, mth, 1)
        if d > hi:
            break
        if ((y * 12 + mth - 1) % step) == 0:
            out.append(float(d.toordinal()))
        mth += 1
    return out


def ticks(domain, count=5, scale="linear"):
    lo, hi = domain
    if scale == "time":
        return time_ticks(domain, count + 1)
    if scale == "log":
        out, p = [], math.floor(math.log10(lo) + 1e-12)
        while 10 ** p <= hi * (1 + 1e-9):
            if 10 ** p >= lo * (1 - 1e-9):
                out.append(10.0 ** p)
            p += 1
        return out
    step = nice_step(hi - lo, count)
    first = math.ceil(lo / step - 1e-9) * step
    out, v = [], first
    while v <= hi + step * 1e-9:
        out.append(round(v, 12) + 0.0)
        v += step
    return out


def tick_text(v, step):
    """A linear tick's label: as many decimals as the step needs, thousands grouped when whole."""
    decimals = max(0, -int(math.floor(math.log10(step))) if step > 0 else 0)
    if abs(v) >= 1000 and decimals == 0:
        return f"{v:,.0f}"
    return f"{v:.{decimals}f}"


def tick_labels(values, scale):
    """Labels for one axis's tick values, chosen together: years when every tick is 1 January, year-month
    when every tick is the first of a month, ISO dates otherwise; log ticks as plain numbers."""
    if not values:
        return []
    if scale == "time":
        days = [dt.date.fromordinal(int(round(v))) for v in values]
        if all(d.day == 1 and d.month == 1 for d in days):
            return [f"{d.year}" for d in days]
        if all(d.day == 1 for d in days):
            return [f"{d.year}-{d.month:02d}" for d in days]
        return [d.isoformat() for d in days]
    if scale == "log":
        return [f"{v:g}" for v in values]
    step = abs(values[1] - values[0]) if len(values) > 1 else 1.0
    return [tick_text(v, step) for v in values]


def lerp(a, b, p):
    """Linear interpolation that lands exactly on b at p = 1 and on a at p = 0."""
    if p >= 1:
        return b
    if p <= 0:
        return a
    return a + (b - a) * p


def lerp_value(a, b, p, scale):
    """Interpolate a data value in its scale's space: geometric on a log axis, linear otherwise."""
    if p >= 1:
        return b
    if p <= 0:
        return a
    if scale == "log":
        return 10 ** (math.log10(a) + (math.log10(b) - math.log10(a)) * p)
    return a + (b - a) * p


def lerp_domain(d0, d1, p, scale):
    if scale == "log":
        return [10 ** lerp(math.log10(d0[0]), math.log10(d1[0]), p), 10 ** lerp(math.log10(d0[1]), math.log10(d1[1]), p)]
    return [lerp(d0[0], d1[0], p), lerp(d0[1], d1[1], p)]


def project(value, domain, r0, r1, scale):
    lo, hi = domain
    if scale == "log":
        value, lo, hi = math.log10(value), math.log10(lo), math.log10(hi)
    return r0 + (value - lo) / ((hi - lo) or 1.0) * (r1 - r0)


def invert(px, domain, r0, r1, scale):
    lo, hi = domain
    if scale == "log":
        lo, hi = math.log10(lo), math.log10(hi)
    v = lo + (px - r0) / ((r1 - r0) or 1.0) * (hi - lo)
    return 10 ** v if scale == "log" else v


def ease(p):
    p = min(max(p, 0.0), 1.0)
    return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2


def contains(domain, v, tol=1e-9):
    span = abs(domain[1] - domain[0]) or 1.0
    return domain[0] - tol * span <= v <= domain[1] + tol * span


def format_value(value, fmt):
    if value is None:
        return ""
    decimals = int(fmt.get("decimals", 0))
    v = value * 100 if fmt.get("percent") else value
    text = f"{v:,.{decimals}f}" if fmt.get("grouping", True) else f"{v:.{decimals}f}"
    if text.startswith("-") and float(text.replace(",", "").lstrip("-") or 0) == 0:
        text = text[1:]
    return text + ("%" if fmt.get("percent") else "") + (fmt.get("suffix", ""))


def display_value(a, b, p, fmt):
    """Interpolate a displayed number in its own domain and land exactly on the final value."""
    if p >= 1:
        return b
    if p <= 0:
        return a
    v = lerp(a, b, p)
    if fmt.get("integer"):
        v = round(v)
    return v


# ---------------------------------------------------------------- loading
class Model:
    pass


def _state_rows(state, chart, name, types, findings):
    rows = state.get("rows")
    if not isinstance(rows, list):
        raise ValueError(f"{name}.rows must be an array")
    kind = chart["type"]
    key_fields = chart["key"] if isinstance(chart["key"], list) else [chart["key"]]
    yf, xf = chart["y"]["field"], chart.get("x", {}).get("field")
    xscale = chart.get("x", {}).get("scale", "band" if kind == "bar" else "linear")
    interval = chart.get("interval") or {}
    marks, order = {}, []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"{name}.rows[{i}] must be an object")
        if kind == "line":
            sk, _ = canonical_key(row.get(chart.get("series", "series"), "series"), "series") if chart.get("series") else ("series", "string")
            xv = parse_x(row.get(xf), xscale, f"{name}.rows[{i}].{xf}")
            key = f"{sk}@{xv:g}"
        else:
            key = row_key(row, key_fields, types)
            xv = parse_x(row[xf], xscale, f"{name}.rows[{i}].{xf}") if (kind == "point" and xf) else None
            sk = None
        if key in marks:
            raise ValueError(f"{name}: key {key!r} appears twice; aggregate or deduplicate before animating")
        value = row.get(yf)
        missing = row.get("missing")
        if missing is not None and missing not in MISSING_KINDS:
            raise ValueError(f"{name}.rows[{i}].missing must be one of {list(MISSING_KINDS)}")
        if value is None and missing is None:
            missing = "unavailable"
            findings.append(finding("WARN", "missing-kind-undeclared",
                                    f"{name}: {key} has no value and no declared missing kind; shown as 'unavailable'. "
                                    "Declare not_observed, suppressed, redacted, not_applicable or pending",
                                    key=key))
        if missing is not None and value is not None:
            findings.append(finding("WARN", "value-with-missing-kind",
                                    f"{name}: {key} has both a value and missing={missing!r}; the value is not drawn",
                                    key=key))
            value = None
        if value is not None:
            value = finite(value, f"{name}.rows[{i}].{yf}")
        lo = hi = None
        if interval and value is not None:
            lo, hi = row.get(interval.get("lower")), row.get(interval.get("upper"))
            lo = None if lo is None else finite(lo, f"{name}.rows[{i}].{interval['lower']}")
            hi = None if hi is None else finite(hi, f"{name}.rows[{i}].{interval['upper']}")
            if lo is not None and hi is not None and not lo <= value <= hi:
                raise ValueError(f"{name}: {key} has an interval [{lo}, {hi}] that does not contain its estimate {value}")
        label = row.get(chart.get("label", key_fields[0] if kind != "line" else ""), key) if kind != "line" else key
        marks[key] = {"key": key, "value": value, "missing": missing, "lower": lo, "upper": hi, "x": xv,
                      "series": sk, "label": str(label), "partial": bool(row.get("partial", False)),
                      "colour": row.get("colour")}
        order.append(key)
    explicit = state.get("order")
    if explicit:
        explicit = [str(k) for k in explicit]
        if sorted(explicit) != sorted(order):
            raise ValueError(f"{name}.order must list exactly the keys of {name}.rows")
        order = explicit
    elif kind == "bar":
        rule = chart.get("order", "data")
        if rule in ("value-desc", "value-asc"):
            sign = -1 if rule == "value-desc" else 1
            order = sorted(order, key=lambda k: (marks[k]["value"] is None, sign * (marks[k]["value"] or 0), k))
        elif rule == "key":
            order = sorted(order)
    return marks, order


def load(spec):
    """Normalise a chart-transition spec (assets/chart-transition.schema.json) into a Model."""
    chart = dict(spec["chart"])
    kind = chart.get("type", "bar")
    if kind not in ("bar", "point", "line"):
        raise ValueError("chart.type must be bar, point or line")
    chart["type"] = kind
    chart.setdefault("key", "id")
    chart["y"] = {"field": "value", "scale": "linear", **chart.get("y", {})}
    chart["y"].setdefault("zero", kind == "bar")
    xdef = {"scale": "band" if kind == "bar" else "linear", "field": None if kind == "bar" else "x"}
    chart["x"] = {**xdef, **chart.get("x", {})}
    if kind == "bar" and chart["x"]["scale"] != "band":
        raise ValueError("bar charts use a band x scale")
    if kind != "bar" and chart["x"]["scale"] == "band":
        raise ValueError("point and line charts need a linear, log or time x scale")
    if chart["y"]["scale"] == "log" and kind == "bar":
        raise ValueError("bars encode length from a zero baseline; a log axis has no zero. Use points or a line")
    m = Model()
    m.chart, m.findings, m.spec = chart, [], spec
    m.width, m.height = int(chart.get("width", 640)), int(chart.get("height", 360))
    margin = {"left": 64, "right": 24, "top": 40, "bottom": 56, **chart.get("margin", {})}
    m.plot = (margin["left"], margin["top"], m.width - margin["right"], m.height - margin["bottom"])
    if m.plot[2] - m.plot[0] < 40 or m.plot[3] - m.plot[1] < 40:
        raise ValueError("the plot area is too small for the margins")
    types = {}
    m.before, m.border = _state_rows(spec["before"], chart, "before", types, m.findings)
    m.after, m.aorder = _state_rows(spec["after"], chart, "after", types, m.findings)
    m.meta = {s: {k: spec[s].get(k) for k in ("label", "units", "definition", "denominator", "as_of", "domain",
                                                "interval_kind", "interval_level")} for s in ("before", "after")}
    m.interval = chart.get("interval") or {}
    m.fmt = chart.get("format", {})
    m.mapping = spec.get("mapping", [])
    _classify(m)
    return m


# ---------------------------------------------------------------- classification
def _extent(marks, axis, include_zero, scale):
    vals = []
    for mk in marks.values():
        if axis == "y":
            if mk["value"] is None:
                continue
            vals += [mk["value"]] + [v for v in (mk["lower"], mk["upper"]) if v is not None]
        elif mk["x"] is not None:
            vals.append(mk["x"])
    if include_zero and scale != "log":
        vals.append(0.0)
    return (min(vals), max(vals)) if vals else None


def _domain(m, state, axis):
    marks = m.before if state == "before" else m.after
    cfg = m.chart["y"] if axis == "y" else m.chart["x"]
    ext = _extent(marks, axis, axis == "y" and cfg.get("zero"), cfg["scale"])
    explicit = m.meta[state]["domain"] if axis == "y" else None
    explicit = explicit or (cfg.get("domain") if cfg.get("domain") else None)
    if explicit:
        dom = [finite(explicit[0], f"{axis} domain"), finite(explicit[1], f"{axis} domain")]
        if ext and not (contains(dom, ext[0]) and contains(dom, ext[1])):
            m.findings.append(finding("FAIL", "domain-clips-values",
                                      f"the declared {axis} domain {dom} for {state} does not contain the data "
                                      f"extent {list(ext)}; widen it or show extreme values as their own state"))
        return dom
    if ext is None:
        m.findings.append(finding("WARN", "no-values", f"{state} has no values on {axis}; using [0, 1]"))
        return [0.0, 1.0]
    if not cfg.get("nice", True) or cfg["scale"] == "time":
        return [ext[0], ext[1]] if ext[1] > ext[0] else [ext[0], ext[0] + 1]
    return nice_domain(ext[0], ext[1], int(cfg.get("ticks", 5)), cfg["scale"])


def _domain_plan(d0, d1):
    if abs(d0[0] - d1[0]) < 1e-12 and abs(d0[1] - d1[1]) < 1e-12:
        return "none", None
    if d1[0] <= d0[0] + 1e-12 and d1[1] >= d0[1] - 1e-12:
        return "grow", None
    if d1[0] >= d0[0] - 1e-12 and d1[1] <= d0[1] + 1e-12:
        return "shrink", None
    return "both", [min(d0[0], d1[0]), max(d0[1], d1[1])]


def _relative_order_changed(seq_a, seq_b, keys):
    a = [k for k in seq_a if k in keys]
    b = [k for k in seq_b if k in keys]
    return a != b


def _classify(m):
    c, ch = {}, m.chart
    bkeys, akeys = set(m.before), set(m.after)
    merges, splits, renames = [], [], {}
    for item in m.mapping:
        kind = item.get("kind")
        if kind == "merge":
            merges.append({"sources": [str(s) for s in item["sources"]], "target": str(item["target"])})
        elif kind == "split":
            splits.append({"source": str(item["source"]), "targets": [str(t) for t in item["targets"]]})
        elif kind == "rename":
            renames[str(item["source"])] = str(item["target"])
        else:
            raise ValueError("mapping kind must be merge, split or rename")
    if (merges or splits) and ch["type"] != "bar":
        raise ValueError("merge and split mappings are drawn for bar charts only; show other forms as exit and enter")
    for mg in merges:
        bad = [s for s in mg["sources"] if s not in bkeys] + ([mg["target"]] if mg["target"] not in akeys else [])
        if bad or mg["target"] in bkeys:
            raise ValueError(f"merge {mg}: sources must be before keys and the target a new after key ({bad})")
    for sp in splits:
        bad = ([sp["source"]] if sp["source"] not in bkeys else []) + [t for t in sp["targets"] if t not in akeys]
        if bad or sp["source"] in akeys:
            raise ValueError(f"split {sp}: the source must be a before key that ends and targets new after keys ({bad})")
    for old, new in renames.items():
        if old not in bkeys or new not in akeys or new in bkeys:
            raise ValueError(f"rename {old!r} -> {new!r} must join a before-only key to an after-only key")
    merge_children = {s: mg["target"] for mg in merges for s in mg["sources"]}
    merge_parents = {mg["target"]: mg["sources"] for mg in merges}
    split_parents = {sp["source"]: sp["targets"] for sp in splits}
    split_children = {t: sp["source"] for sp in splits for t in sp["targets"]}
    if (merges or splits) and not ch.get("aggregation"):
        m.findings.append(finding("WARN", "aggregation-undeclared",
                                  "merges or splits need the aggregation that relates parts to the whole; sum assumed"))
    agg = ch.get("aggregation", "sum")
    m.agg = agg
    # renamed keys continue as one mark under the new key
    for old, new in renames.items():
        m.before[new] = {**m.before.pop(old), "key": new, "renamed_from": old}
        m.border = [new if k == old else k for k in m.border]
    bkeys = set(m.before)
    persist = sorted(bkeys & akeys)
    exits = sorted(k for k in bkeys - akeys if k not in merge_children and k not in split_parents)
    enters = sorted(k for k in akeys - bkeys if k not in merge_parents and k not in split_children)
    value_changed, missing_changed = [], []
    for k in persist:
        b, a = m.before[k], m.after[k]
        if b["missing"] or a["missing"]:
            if b["missing"] != a["missing"]:
                missing_changed.append({"key": k, "before": b["missing"] or "value", "after": a["missing"] or "value"})
        elif b["value"] != a["value"] or b["lower"] != a["lower"] or b["upper"] != a["upper"] or b["x"] != a["x"]:
            value_changed.append(k)
    c.update(persist=persist, exits=exits, enters=enters, value_changed=value_changed,
             missing_changed=missing_changed, merges=merges, splits=splits,
             renames=[{"source": o, "target": n} for o, n in renames.items()])
    c["category_set_changed"] = ch["type"] == "bar" and set(m.border) != set(m.aorder)
    c["reorder"] = ch["type"] == "bar" and _relative_order_changed(m.border, m.aorder, set(persist))
    # derived values for merge parents and split parents
    def aggregate(values):
        vals = [v for v in values if v is not None]
        if not vals:
            return None
        return {"sum": sum(vals), "mean": sum(vals) / len(vals), "max": max(vals), "min": min(vals)}[agg]
    m.derived_before = {p: aggregate([m.before[s]["value"] for s in srcs]) for p, srcs in merge_parents.items()}
    m.derived_after = {p: aggregate([m.after[t]["value"] for t in tgts]) for p, tgts in split_parents.items()}
    m.merge_children, m.merge_parents, m.split_parents, m.split_children = merge_children, merge_parents, split_parents, split_children
    # domains
    yscale = ch["y"]["scale"]
    m.ydom = {"before": _domain(m, "before", "y"), "after": _domain(m, "after", "y")}
    for p, v in {**m.derived_before, **m.derived_after}.items():
        for s in ("before", "after"):
            if v is not None and not contains(m.ydom[s], v):
                lo, hi = min(m.ydom[s][0], v), max(m.ydom[s][1], v)
                m.ydom[s] = nice_domain(lo, hi, 5, yscale)
    c["y_domain"] = {"before": m.ydom["before"], "after": m.ydom["after"]}
    c["y_domain_change"], m.ydom["union"] = _domain_plan(m.ydom["before"], m.ydom["after"])
    if c["y_domain_change"] == "both":
        m.ydom["union"] = nice_domain(*m.ydom["union"], 5, yscale)
        c["y_domain"]["union"] = m.ydom["union"]
    if ch["type"] != "bar":
        m.xdom = {"before": _domain(m, "before", "x"), "after": _domain(m, "after", "x")}
        c["x_domain"] = {"before": m.xdom["before"], "after": m.xdom["after"]}
        c["x_domain_change"], m.xdom["union"] = _domain_plan(m.xdom["before"], m.xdom["after"])
        if c["x_domain_change"] == "both":
            m.xdom["union"] = nice_domain(*m.xdom["union"], 5, ch["x"]["scale"])
            c["x_domain"]["union"] = m.xdom["union"]
    else:
        m.xdom, c["x_domain_change"] = None, "none"
    # interval and definitional changes
    ib, ia = m.meta["before"], m.meta["after"]
    kind_b = ib.get("interval_kind") or m.interval.get("kind")
    kind_a = ia.get("interval_kind") or m.interval.get("kind")
    lev_b = ib.get("interval_level") or m.interval.get("level")
    lev_a = ia.get("interval_level") or m.interval.get("level")
    has_b = any(v["lower"] is not None for v in m.before.values())
    has_a = any(v["lower"] is not None for v in m.after.values())
    if m.interval and not kind_b and not kind_a:
        m.findings.append(finding("FAIL", "interval-kind-undeclared",
                                  "an interval is drawn but its kind (confidence, prediction, credible, empirical, "
                                  "range, tolerance) and level are not declared; a band with no stated meaning "
                                  "reads as certainty it does not have"))
    for kname in (kind_b, kind_a):
        if kname and kname not in INTERVAL_KINDS:
            raise ValueError(f"interval kind must be one of {list(INTERVAL_KINDS)}")
    c["interval"] = {"before": {"present": has_b, "kind": kind_b, "level": lev_b},
                     "after": {"present": has_a, "kind": kind_a, "level": lev_a}}
    c["interval_change"] = (has_b != has_a) or (has_a and has_b and (kind_b != kind_a or lev_b != lev_a))
    if c["interval_change"] and has_a and has_b:
        m.findings.append(finding("WARN", "interval-definition-changed",
                                  f"the interval changes from {kind_b} {lev_b} to {kind_a} {lev_a}; it gets its own "
                                  "stage and must be labelled, or a narrower band will read as more certainty"))
    for field, code, status in (("units", "units-changed", "FAIL"), ("definition", "definition-changed", "WARN"),
                                ("denominator", "denominator-changed", "WARN")):
        if ib.get(field) != ia.get(field) and (ib.get(field) or ia.get(field)):
            msg = {"units": "units differ, so the two states are not the same quantity; convert one before animating",
                   "definition": "the measure's definition changed; a movement across this break is partly a "
                                 "methodological change. Annotate the break at the moment it occurs, or cut",
                   "denominator": "the denominator changed; a share can move without the underlying count moving. "
                                  "Annotate the new base"}[field]
            m.findings.append(finding(status, code, msg, before=ib.get(field), after=ia.get(field)))
            c[code] = True
    m.changes = c


# ---------------------------------------------------------------- stage plan
def plan(m, timing=None, holds=None, stagger=None):
    t = {**DEFAULT_TIMING, **(timing or {})}
    h = {**DEFAULT_HOLD, **(holds or {})}
    c, stages = m.changes, []
    rank = {k: i for i, k in enumerate(m.aorder)}
    rank.update({k: len(rank) + i for i, k in enumerate(m.border) if k not in rank})
    if m.chart["type"] != "bar":
        xs = {k: (m.after.get(k) or m.before.get(k))["x"] for k in rank}
        rank = {k: (xs[k] if xs[k] is not None else 0.0, i) for k, i in rank.items()}

    def add(sid, op, keys, purpose):
        # stagger and reading order follow the layout (left to right), never key sort or chance
        keys = sorted(keys, key=lambda k: rank.get(k, (float("inf"), 0) if m.chart["type"] != "bar" else 10 ** 9))
        stage = {"id": sid, "operation": op, "keys": keys, "duration": t[op], "purpose": purpose}
        if h.get(op):
            stage["hold_after"] = h[op]
        if stagger and len(keys) > 1 and op in ("exit", "values", "reorder", "enter", "relayout"):
            per = finite(stagger.get("per_item_delay", 0.0), "stagger.per_item_delay", minimum=0)
            if per > 0:
                stage["items"] = {"count": len(keys), "item_duration": t[op], "per_item_delay": per}
                if stagger.get("max_spread") is not None:
                    stage["items"]["max_spread"] = stagger["max_spread"]
        stages.append(stage)

    if c["exits"]:
        add("exit", "exit", c["exits"], "remove marks that end, at their own values, before anything moves")
    if c["merges"]:
        add("merge", "merge", [mg["target"] for mg in c["merges"]],
            f"gather parts into their whole ({m.agg}) before the layout changes")
    for axis, dom_change, prefix in (("x", c["x_domain_change"], "rescale-x"), ("y", c["y_domain_change"], "rescale")):
        if dom_change == "grow":
            add(prefix, "rescale", [axis], f"widen the {axis} axis first so the new values have room; marks keep their values")
        elif dom_change == "both":
            add(prefix + "-out", "rescale", [axis], f"widen the {axis} axis to cover both states before values move")
    if c["category_set_changed"] or (c["merges"] or c["splits"]):
        add("relayout", "relayout", sorted(set(m.aorder) | set(c["persist"])),
            "move remaining bars to their new slots, keeping their order, and open slots for new categories")
    changed = c["value_changed"] + [x["key"] for x in c["missing_changed"]] + [mg["target"] for mg in c["merges"]] \
        + [sp["source"] for sp in c["splits"]]
    ib, ia = c["interval"]["before"]["present"], c["interval"]["after"]["present"]
    if c["interval_change"] and ib:
        # a changed definition is announced, and a disappearing interval leaves, before any value moves
        add("uncertainty", "uncertainty", ["interval"],
            "relabel the interval's new kind or level before values move" if ia else
            "remove the interval at the old values, labelled, before values move")
    if changed:
        add("values", "values", sorted(set(changed)), "change values with every axis held still; intervals move "
            "between their real before and after bounds")
    if c["interval_change"] and ia and not ib:
        add("uncertainty", "uncertainty", ["interval"], "add the interval at the new values, labelled with its meaning")
    for axis, dom_change, prefix in (("x", c["x_domain_change"], "rescale-x"), ("y", c["y_domain_change"], "rescale")):
        if dom_change == "shrink":
            add(prefix, "rescale", [axis], f"tighten the {axis} axis after values settle; marks keep their values")
        elif dom_change == "both":
            add(prefix + "-in", "rescale", [axis], f"tighten the {axis} axis to the final domain")
    if c["reorder"]:
        add("reorder", "reorder", list(m.aorder), "sort into the new order after the values that justify it are shown")
    if c["splits"]:
        add("split", "split", [t_ for sp in c["splits"] for t_ in sp["targets"]],
            f"divide wholes into their parts ({m.agg}) where they will stand")
    if c["enters"]:
        add("enter", "enter", c["enters"], "add new marks last, at their values, once the comparison frame is final")
    for i, s in enumerate(stages):
        s["depends_on"] = [stages[i - 1]["id"]] if i else []
    return stages


# ---------------------------------------------------------------- frame state
def _band_layout(m, order):
    x0, _, x1, _ = m.plot
    n = max(len(order), 1)
    step = (x1 - x0) / n
    pad = float(m.chart.get("band_padding", 0.2))
    return {k: (x0 + step * (i + 0.5), step * (1 - pad)) for i, k in enumerate(order)}, step * (1 - pad)


def prepare_layouts(m):
    if m.chart["type"] != "bar":
        return
    persist = set(m.changes["persist"])
    lb, width = _band_layout(m, m.border)
    for parent, kids in m.merge_parents.items():
        lb[parent] = (sum(lb[k][0] for k in kids) / len(kids), width)
    after_keys = list(m.aorder)
    if m.changes["reorder"]:
        mid = [k for k in m.border if k in persist and k in set(after_keys)]
        for k in after_keys:
            if k not in mid:
                mid.insert(min(after_keys.index(k), len(mid)), k)
    else:
        mid = after_keys
    lm, _ = _band_layout(m, mid)
    la, _ = _band_layout(m, after_keys)
    for parent, kids in m.split_parents.items():
        lm[parent] = (sum(lm[k][0] for k in kids) / len(kids), lm[kids[0]][1])
        la[parent] = (sum(la[k][0] for k in kids) / len(kids), la[kids[0]][1])
    m.layouts = {"before": lb, "mid": lm, "after": la}


def _progress(stage, t, index=0):
    start, dur = stage["start"], max(stage["end"] - stage["start"], 0.0)
    items = stage.get("items")
    if items:
        start += min(index, items["count"] - 1) * items["per_item_delay"]
        dur = items["item_duration"]
    if dur <= 0:
        return 1.0 if t >= start else 0.0
    return ease((t - start) / dur)


def frame_state(m, schedule, t):
    """Every mark, tick and interval at time t, plus the data value each mark shows."""
    by_op = {}
    for s in schedule:
        by_op.setdefault(s["id"], s)

    def prog(sid, index=0):
        s = by_op.get(sid)
        return None if s is None else _progress(s, t, index)

    def p_or(sid, default, index=0):
        p = prog(sid, index)
        return default if p is None else p

    ch = m.chart
    yscale = ch["y"]["scale"]
    # y domain through its rescale stages
    ydom = list(m.ydom["before"])
    mode = m.changes["y_domain_change"]
    if mode == "grow" or mode == "shrink":
        ydom = lerp_domain(m.ydom["before"], m.ydom["after"], p_or("rescale", 0.0), yscale)
    elif mode == "both":
        ydom = lerp_domain(m.ydom["before"], m.ydom["union"], p_or("rescale-out", 0.0), yscale)
        ydom = lerp_domain(ydom, m.ydom["after"], p_or("rescale-in", 0.0), yscale)
    xdom = None
    if m.xdom:
        xmode = m.changes["x_domain_change"]
        xscale = ch["x"]["scale"]
        xdom = list(m.xdom["before"])
        if xmode in ("grow", "shrink"):
            xdom = lerp_domain(m.xdom["before"], m.xdom["after"], p_or("rescale-x", 0.0), xscale)
        elif xmode == "both":
            xdom = lerp_domain(m.xdom["before"], m.xdom["union"], p_or("rescale-x-out", 0.0), xscale)
            xdom = lerp_domain(xdom, m.xdom["after"], p_or("rescale-x-in", 0.0), xscale)
    left, top, right, bottom = m.plot
    stage_index = {}
    for s in schedule:
        for i, k in enumerate(s.get("keys", [])):
            stage_index[(s["id"], k)] = i
    marks = []
    keys = list(dict.fromkeys(list(m.before) + list(m.after)))
    for key in keys:
        b, a = m.before.get(key), m.after.get(key)
        mk = {"key": key, "label": (a or b)["label"], "series": (a or b).get("series"), "colour": (a or b).get("colour")}
        idx = lambda sid: stage_index.get((sid, key), 0)  # noqa: E731
        presence, ghost = 1.0, None
        vb = b["value"] if b else None
        va = a["value"] if a else None
        if key in m.merge_parents:
            vb = m.derived_before[key]
        if key in m.split_parents:
            va = m.derived_after[key]
        miss_b = b["missing"] if b else None
        miss_a = a["missing"] if a else None
        pv = p_or("values", 0.0, idx("values"))
        # value, fill opacity and missing-marker opacity
        value, missing, fill, miss_op = None, None, 1.0, 0.0
        both = (b is not None or key in m.merge_parents) and (a is not None or key in m.split_parents)
        if both and miss_b and miss_a:
            missing, fill, miss_op = (miss_a if pv >= 0.5 else miss_b), 0.0, 1.0
        elif both and miss_a:
            # a value becomes missing: the mark fades at its last value; it never drops to zero
            value, missing, fill, miss_op = (vb if pv < 1 else None), miss_a, 1.0 - pv, pv
        elif both and miss_b:
            # missing becomes a value: the value fades in where it is; it never grows from zero
            value, missing, fill, miss_op = (va if pv > 0 else None), miss_b, pv, 1.0 - pv
        elif both:
            value = lerp_value(vb, va, pv, yscale)
            if ch.get("comparison") == "ghost" and pv > 0 and vb != va:
                ghost = {"value": vb, "opacity": round(pv, 6)}
        elif b is not None:
            value, missing = vb, miss_b
            fill, miss_op = (0.0, 1.0) if miss_b else (1.0, 0.0)
        else:
            value, missing = va, miss_a
            fill, miss_op = (0.0, 1.0) if miss_a else (1.0, 0.0)
        # the interval travels with its estimate; a change in its definition or presence has its own stage
        lower = upper = None
        interval_opacity = 1.0
        if value is not None:
            ib = (b["lower"], b["upper"]) if b and b["lower"] is not None else None
            ia = (a["lower"], a["upper"]) if a and a["lower"] is not None else None
            pu = p_or("uncertainty", pv) if m.changes["interval_change"] else pv

            def offsets(bounds, est):
                if yscale == "log":
                    return (bounds[0] / est, bounds[1] / est)
                return (bounds[0] - est, bounds[1] - est)

            def apply(off):
                return (value * off[0], value * off[1]) if yscale == "log" else (value + off[0], value + off[1])
            if ib and ia and both and vb is not None and va is not None:
                # only real bounds: the before interval moves to the after interval with its estimate
                lower, upper = lerp_value(ib[0], ia[0], pv, yscale), lerp_value(ib[1], ia[1], pv, yscale)
            elif ib and vb is not None:
                lower, upper = apply(offsets(ib, vb))
                interval_opacity = 1.0 - pu if both else 1.0
            elif ia and va is not None:
                lower, upper = apply(offsets(ia, va))
                interval_opacity = pu if both else 1.0
        # presence through exit, enter, merge and split
        if b is not None and a is None and key not in m.merge_children and key not in m.split_parents:
            presence *= 1.0 - p_or("exit", 0.0, idx("exit"))
        if a is not None and b is None and key not in m.merge_parents and key not in m.split_children:
            presence *= p_or("enter", 0.0, idx("enter"))
        # text presence: parts and whole converge on one place while a merge or split runs, so their labels
        # trade places in sequence (the old text is gone by the half-way point, the new text arrives after it)
        text_presence = presence
        if key in m.merge_children:
            presence *= 1.0 - p_or("merge", 0.0)
            text_presence *= max(0.0, 1.0 - 2.0 * p_or("merge", 0.0))
        if key in m.merge_parents:
            presence *= p_or("merge", 0.0)
            text_presence *= max(0.0, 2.0 * p_or("merge", 0.0) - 1.0)
        if key in m.split_parents:
            presence *= 1.0 - p_or("split", 0.0)
            text_presence *= max(0.0, 1.0 - 2.0 * p_or("split", 0.0))
        if key in m.split_children:
            presence *= p_or("split", 0.0)
            text_presence *= max(0.0, 2.0 * p_or("split", 0.0) - 1.0)
        opacity = presence * fill
        mk.update(value=value, missing=missing, lower=lower, upper=upper,
                  label_opacity=round(text_presence * max(fill, miss_op if missing else 0.0), 6),
                  value_label_opacity=round(text_presence * fill, 6),
                  opacity=round(opacity, 6), missing_opacity=round(presence * miss_op, 6) if missing else 0.0,
                  interval_opacity=round(presence * fill * interval_opacity, 6) if lower is not None else 0.0,
                  ghost=ghost, partial=bool((a or b).get("partial")))
        # geometry
        if ch["type"] == "bar":
            L = m.layouts
            pr = p_or("relayout", 0.0, idx("relayout"))
            po = p_or("reorder", 0.0, idx("reorder"))
            def pos(layout):
                return L[layout].get(key)
            p0 = pos("before") or pos("mid") or pos("after")
            p1 = pos("mid") or p0
            p2 = pos("after") or p1
            if key in m.merge_children:
                parent = m.merge_children[key]
                target = L["before"][parent]
                p1 = p2 = (lerp(p0[0], target[0], p_or("merge", 0.0)), p0[1])
                p0 = p1
            if key in m.split_children:
                parent = m.split_children[key]
                origin = L["after"][parent]
                ps = p_or("split", 0.0)
                p0 = p1 = p2 = (lerp(origin[0], L["after"][key][0], ps), L["after"][key][1])
            cx = lerp(lerp(p0[0], p1[0], pr), p2[0], po) if p0 and p1 and p2 else p0[0]
            w = lerp(lerp(p0[1], p1[1], pr), p2[1], po)
            base = project(0.0 if contains(ydom, 0.0) else ydom[0], ydom, bottom, top, yscale)
            mk["geometry"] = {"cx": cx, "width": w, "base": base}
            if value is not None:
                mk["geometry"]["top"] = project(value, ydom, bottom, top, yscale)
        else:
            xb = b["x"] if b else None
            xa = a["x"] if a else None
            xv = lerp_value(xb, xa, pv, ch["x"]["scale"]) if (xb is not None and xa is not None) \
                else (xa if xa is not None else xb)
            mk["x_value"] = xv
            if xv is not None and xdom:
                mk["geometry"] = {"cx": project(xv, xdom, left, right, ch["x"]["scale"])}
                if value is not None:
                    mk["geometry"]["cy"] = project(value, ydom, bottom, top, yscale)
        marks.append(mk)
    # ticks: during a rescale the old ticks fade out and the new fade in, all placed by the current scale
    def tick_layer(axis, dom_now, doms, prefix, scale):
        mode_ = m.changes[f"{axis}_domain_change"] if axis == "x" else m.changes["y_domain_change"]
        sets = []
        if mode_ in ("grow", "shrink"):
            p = p_or(prefix, 0.0)
            sets = [(ticks(doms["before"], 5, scale), 1 - p), (ticks(doms["after"], 5, scale), p)]
        elif mode_ == "both":
            po_, pi_ = p_or(prefix + "-out", 0.0), p_or(prefix + "-in", 0.0)
            sets = [(ticks(doms["before"], 5, scale), 1 - po_), (ticks(doms["union"], 5, scale), po_ * (1 - pi_)),
                    (ticks(doms["after"], 5, scale), pi_)]
        else:
            sets = [(ticks(doms["before"], 5, scale), 1.0)]
        merged = {}
        for values, op in sets:
            for v in values:
                merged[round(v, 9)] = max(merged.get(round(v, 9), 0.0), op)
        out = []
        for v, op in sorted(merged.items()):
            if op > 0.001 and contains(dom_now, v, 1e-6):
                r0, r1 = (bottom, top) if axis == "y" else (left, right)
                out.append({"value": v, "px": project(v, dom_now, r0, r1, scale), "opacity": round(op, 6)})
        return out
    yt = tick_layer("y", ydom, m.ydom, "rescale", yscale)
    xt = tick_layer("x", xdom, m.xdom, "rescale-x", ch["x"]["scale"]) if m.xdom else []
    active = [s["id"] for s in schedule if s["start"] <= t < s["end"]]
    return {"t": round(t, 6), "y_domain": ydom, "x_domain": xdom, "marks": marks, "y_ticks": yt, "x_ticks": xt,
            "active_stages": active}


def check_frames(m, schedule, states):
    """Checks every visible state against the data's rules. Returns findings."""
    findings = []
    value_stage_windows = [(s["start"], s["end"]) for s in schedule if s["id"] in VALUE_STAGES]
    domain_windows = [(s["start"], s["end"]) for s in schedule if s["id"].startswith("rescale")]

    def inside(t, windows):
        return any(a - 1e-9 <= t <= b + 1e-9 for a, b in windows)
    prev = None
    reported = set()
    for st in states:
        t = st["t"]
        for mk in st["marks"]:
            visible = mk["opacity"] > 1e-3
            band_visible = mk.get("interval_opacity", 0.0) > 1e-3
            if (visible or band_visible) and mk["value"] is not None:
                parts = ([("value", mk["value"])] if visible else []) + \
                        ([("lower", mk["lower"]), ("upper", mk["upper"])] if band_visible else [])
                for name, v in parts:
                    if v is not None and not contains(st["y_domain"], v, 1e-6) and ("clip", mk["key"]) not in reported:
                        reported.add(("clip", mk["key"]))
                        findings.append(finding("FAIL", "clipped",
                                                f"at {t:.3f} s {mk['key']}'s {name} {v:g} is outside the y axis "
                                                f"{[round(d, 6) for d in st['y_domain']]}; rescale before values grow "
                                                "or after they shrink", key=mk["key"], t=t))
                if band_visible and mk["lower"] is not None and not (mk["lower"] - 1e-9 <= mk["value"] <= mk["upper"] + 1e-9):
                    findings.append(finding("FAIL", "interval-excludes-estimate",
                                            f"at {t:.3f} s {mk['key']}'s interval does not contain its estimate"))
        if prev is not None:
            pm = {x["key"]: x for x in prev["marks"]}
            for mk in st["marks"]:
                old = pm.get(mk["key"])
                if old and old["value"] is not None and mk["value"] is not None \
                        and abs(old["value"] - mk["value"]) > 1e-9 and not inside(t, value_stage_windows) \
                        and not inside(prev["t"], value_stage_windows) and ("move", mk["key"]) not in reported:
                    reported.add(("move", mk["key"]))
                    findings.append(finding("FAIL", "value-moved-outside-value-stage",
                                            f"{mk['key']}'s data value changed at {t:.3f} s outside a value stage",
                                            key=mk["key"]))
            if any(abs(a - b) > 1e-9 for a, b in zip(prev["y_domain"], st["y_domain"])) \
                    and not inside(t, domain_windows) and not inside(prev["t"], domain_windows) \
                    and "domain" not in reported:
                reported.add("domain")
                findings.append(finding("FAIL", "domain-moved-outside-rescale",
                                        f"the y axis domain changed at {t:.3f} s outside a rescale stage"))
        prev = st
    return findings
