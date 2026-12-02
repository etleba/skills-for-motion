#!/usr/bin/env python3
"""Compute the summaries that small data forms show, with their definitions kept explicit.

Each subcommand reads one JSON file (--input) and prints a report; --output also writes it.
Times are ISO dates or datetimes, or plain numbers; naive and timezone-aware times are never mixed.
No subcommand reads the clock: give the reference time ("end", "at") explicitly.

  rolling       a success ratio over a declared moving window: time (days) or the last n events;
                numerator, eligible denominator, empty and partly observed windows, too few
                events, and the weighted ratio beside the equal-weight one.
  intervals     state over time: sorts, clips to the window, merges same-state overlaps, FAILs
                conflicting overlaps, fills gaps as unknown, closes an open current interval at
                the window end, totals each state, uptime over observed time and over the whole
                window, and the interruptions narrower than one pixel at --width-px.
  distribution  n, missing, range, quantiles (linear, type 7), a histogram by Freedman-Diaconis,
                Sturges, square-root, a bin count or explicit edges, kernel-density modes, skew,
                and Tukey outliers: what a single mean would hide.
  subgroups     a total against its groups: rates before and after, group weights, the shift-share
                split of the total change into within-group change and mix change, reversals
                (the total improves while the groups worsen) and a recommended form: one
                trajectory, parallel trajectories, or a qualified conclusion.
  cadence       event counts at several windows ending at a reference time: rate, active days,
                longest hold, bursts, recent rate against the longer history, events per pixel
                column at the spec's width_px, and observation gaps kept apart from quiet time.
  feed          a bounded record feed: window filter, dedupe by real identity, future dates,
                pagination completeness, days without records, and streaks from actual dates.
  calendar      dated values into week columns and weekday rows with a declared week start,
                partial weeks, explicit zero versus missing, and a fixed or declared-local scale.
  shares        part-to-whole: shares of a stated whole, the unaccounted remainder, largest-
                remainder rounding that adds up, small parts, and ring/pie angles.
  delta         a change against a declared baseline: absolute, relative (undefined at zero),
                percentage points for percentages, and whether it is favourable.
  self-test
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _data_io import emit_json, finding, finite, load_json, overall, run_cli  # noqa: E402

DAY = 86400.0


# ---------------------------------------------------------------- time
class Clock:
    """Parses times consistently: all numbers, all naive datetimes or all aware datetimes."""

    def __init__(self):
        self.kind = None

    def __call__(self, value, name="time"):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            kind, out = "number", float(value)
        elif isinstance(value, str):
            text = value.replace("Z", "+00:00")
            try:
                parsed = dt.datetime.fromisoformat(text) if ("T" in text or " " in text or len(text) > 10) \
                    else dt.datetime.combine(dt.date.fromisoformat(text), dt.time())
            except ValueError as exc:
                raise ValueError(f"{name}: {value!r} is not an ISO date or datetime") from exc
            kind = "aware" if parsed.tzinfo else "naive"
            if parsed.tzinfo is None:
                out = (parsed - dt.datetime(1970, 1, 1)).total_seconds()
            else:
                out = parsed.timestamp()
        else:
            raise ValueError(f"{name}: {value!r} is not a time")
        if self.kind is None:
            self.kind = kind
        elif self.kind != kind:
            raise ValueError(f"{name}: {value!r} is a {kind} time but earlier times were {self.kind}; "
                             "give every time the same form and timezone convention")
        return out

    def unit(self):
        return 1.0 if self.kind == "number" else DAY


# ---------------------------------------------------------------- rolling
def rolling(spec):
    clock = Clock()
    window = spec["window"]
    events = []
    for i, e in enumerate(spec["events"]):
        if e.get("eligible", True) is False:
            continue
        ok = e.get("ok")
        if not isinstance(ok, bool):
            raise ValueError(f"events[{i}].ok must be true or false")
        events.append((clock(e["t"], f"events[{i}].t"), ok, finite(e.get("weight", 1.0), f"events[{i}].weight", minimum=0)))
    events.sort()
    first_obs = clock(spec["observed_from"], "observed_from") if spec.get("observed_from") is not None else \
        (events[0][0] if events else None)
    at = [clock(t, "at[]") for t in spec["at"]] if spec.get("at") else [e[0] for e in events]
    min_events = int(spec.get("min_events", 1))
    rows, findings = [], []
    for t in at:
        if window["type"] == "time":
            span = finite(window["days"], "window.days", minimum=0) * clock.unit()
            inside = [e for e in events if t - span < e[0] <= t]
            partial = first_obs is None or t - span < first_obs
        elif window["type"] == "count":
            n = int(window["n"])
            upto = [e for e in events if e[0] <= t]
            inside = upto[-n:]
            partial = len(inside) < n
        else:
            raise ValueError("window.type must be time or count")
        den = len(inside)
        num = sum(1 for e in inside if e[1])
        wden = sum(e[2] for e in inside)
        wnum = sum(e[2] for e in inside if e[1])
        row = {"at": t, "numerator": num, "denominator": den, "partial_window": partial}
        if den == 0:
            row.update(ratio=None, reason="empty window")
        elif den < min_events:
            row.update(ratio=None, reason=f"not enough events ({den} < {min_events})")
        else:
            row["ratio"] = num / den
            if any(e[2] != 1.0 for e in inside):
                row["weighted_ratio"] = wnum / wden if wden else None
        rows.append(row)
    if any(r["partial_window"] and r.get("ratio") is not None for r in rows):
        findings.append(finding("WARN", "partial-window", "some ratios come from windows that started before observation "
                                "began; mark them as partial or drop them"))
    if any("weighted_ratio" in r and r["ratio"] is not None and abs(r["weighted_ratio"] - r["ratio"]) > 0.05 for r in rows):
        findings.append(finding("WARN", "weighting-matters", "equal-weight and weighted ratios differ by more than 5 "
                                "points; say which one the display shows"))
    return {"window": window, "min_events": min_events, "rows": rows, "findings": findings,
            "note": "a rolling ratio is recomputed per event; animate it in steps at those events, not as a continuous quantity"}


# ---------------------------------------------------------------- intervals
def intervals(spec):
    clock = Clock()
    w0, w1 = clock(spec["window"][0], "window[0]"), clock(spec["window"][1], "window[1]")
    if w1 <= w0:
        raise ValueError("the window must run forward")
    findings, items = [], []
    for i, iv in enumerate(spec["intervals"]):
        a = clock(iv["start"], f"intervals[{i}].start")
        b = w1 if iv.get("end") is None else clock(iv["end"], f"intervals[{i}].end")
        if b < a:
            raise ValueError(f"intervals[{i}] ends before it starts")
        a, b = max(a, w0), min(b, w1)
        if b > a:
            items.append({"start": a, "end": b, "state": str(iv["state"]), "open": iv.get("end") is None})
    items.sort(key=lambda r: (r["start"], r["end"]))
    merged = []
    for it in items:
        if merged and it["start"] < merged[-1]["end"] - 1e-9:
            prev = merged[-1]
            if prev["state"] == it["state"]:
                prev["end"] = max(prev["end"], it["end"])
                findings.append(finding("WARN", "overlap-merged", f"overlapping {it['state']} intervals were merged"))
                continue
            findings.append(finding("FAIL", "conflicting-overlap",
                                    f"{prev['state']} and {it['state']} overlap at {it['start']}; one time cannot have two "
                                    "states. Resolve the source before drawing"))
            continue
        merged.append(dict(it))
    out, cursor = [], w0
    for it in merged:
        if it["start"] > cursor + 1e-9:
            out.append({"start": cursor, "end": it["start"], "state": "unknown", "open": False})
        out.append(it)
        cursor = max(cursor, it["end"])
    if cursor < w1 - 1e-9:
        out.append({"start": cursor, "end": w1, "state": "unknown", "open": False})
    totals = {}
    for it in out:
        totals[it["state"]] = totals.get(it["state"], 0.0) + it["end"] - it["start"]
    span = w1 - w0
    observed = span - totals.get("unknown", 0.0)
    up_state = spec.get("good_state", "up")
    report = {"window": [w0, w1], "intervals": out, "totals": totals,
              "share_of_window": {k: v / span for k, v in totals.items()},
              f"{up_state}_share_of_observed": (totals.get(up_state, 0.0) / observed) if observed > 0 else None,
              f"{up_state}_share_of_window": totals.get(up_state, 0.0) / span,
              "open_intervals": [i for i, it in enumerate(out) if it["open"]], "findings": findings}
    if totals.get("unknown"):
        findings.append(finding("WARN", "unobserved-time",
                                f"{100 * totals['unknown'] / span:.1f}% of the window is unobserved; it is drawn as unknown, "
                                "not as up or down, and the two uptime figures differ"))
    width = spec.get("width_px")
    if width:
        per_px = span / float(width)
        brief = [dict(it, width_px=round((it["end"] - it["start"]) / per_px, 3)) for it in out
                 if it["state"] != up_state and (it["end"] - it["start"]) < per_px]
        report["narrower_than_a_pixel"] = brief
        if brief:
            findings.append(finding("WARN", "brief-interruptions",
                                    f"{len(brief)} interruptions are narrower than one pixel at {width} px; widen them to a "
                                    "visible minimum and say they were widened"))
    return report


# ---------------------------------------------------------------- distribution
def quantile(sorted_vals, q):
    """Linear interpolation between order statistics (Hyndman and Fan type 7)."""
    n = len(sorted_vals)
    h = (n - 1) * q
    lo = math.floor(h)
    hi = min(lo + 1, n - 1)
    return sorted_vals[lo] + (h - lo) * (sorted_vals[hi] - sorted_vals[lo])


def bin_edges(vals, rule):
    lo, hi = min(vals), max(vals)
    n = len(vals)
    if isinstance(rule, list):
        return [float(x) for x in rule]
    if hi == lo:
        return [lo - 0.5, hi + 0.5]
    if isinstance(rule, (int, float)) and not isinstance(rule, bool):
        k = int(rule)
    elif rule == "sturges":
        k = int(math.ceil(math.log2(n) + 1))
    elif rule == "sqrt":
        k = int(math.ceil(math.sqrt(n)))
    elif rule == "fd":
        s = sorted(vals)
        iqr = quantile(s, 0.75) - quantile(s, 0.25)
        width = 2 * iqr * n ** (-1 / 3)
        k = int(math.ceil((hi - lo) / width)) if width > 0 else int(math.ceil(math.log2(n) + 1))
    else:
        raise ValueError("bins must be fd, sturges, sqrt, a count or a list of edges")
    k = max(k, 1)
    edges = [lo + (hi - lo) * i / k for i in range(k + 1)]
    edges[0], edges[-1] = lo, hi  # pinned: rounding must never leave the largest value outside the last bin
    return edges


def distribution(spec):
    raw = spec["values"]
    vals = [finite(v, "values[]") for v in raw if v is not None]
    missing = len(raw) - len(vals)
    if len(vals) < 2:
        raise ValueError("a distribution needs at least two known values")
    s = sorted(vals)
    n = len(s)
    mean = sum(s) / n
    sd = math.sqrt(sum((v - mean) ** 2 for v in s) / (n - 1))
    qs = spec.get("quantiles", [0.05, 0.25, 0.5, 0.75, 0.95])
    edges = bin_edges(s, spec.get("bins", "fd"))
    counts = [0] * (len(edges) - 1)
    beyond = 0
    for v in s:
        if v < edges[0] or v > edges[-1]:
            beyond += 1
            continue
        i = min(len(counts) - 1, max(0, int(next((j for j in range(len(edges) - 1) if v < edges[j + 1]), len(counts) - 1))))
        counts[i] += 1
    q1, q3 = quantile(s, 0.25), quantile(s, 0.75)
    iqr = q3 - q1
    fences = (q1 - 1.5 * iqr, q3 + 1.5 * iqr)
    outliers = [v for v in s if v < fences[0] or v > fences[1]]
    skew = (sum((v - mean) ** 3 for v in s) / n) / (sd ** 3) if sd > 0 else 0.0
    # kernel density on a grid with Silverman's bandwidth; peaks above 10% of the tallest are modes
    bw = 0.9 * min(sd, iqr / 1.34 if iqr > 0 else sd) * n ** (-0.2) if sd > 0 else 1.0
    grid = [s[0] - 3 * bw + (s[-1] - s[0] + 6 * bw) * i / 255 for i in range(256)]
    dens = [sum(math.exp(-0.5 * ((g - v) / bw) ** 2) for v in s) for g in grid]
    top = max(dens)
    modes = [round(grid[i], 6) for i in range(1, 255) if dens[i] > dens[i - 1] and dens[i] >= dens[i + 1] and dens[i] > 0.1 * top]
    findings = []
    if beyond:
        findings.append(finding("WARN", "values-outside-edges", f"{beyond} values fall outside the given bin edges and "
                                "are not in any bar; widen the edges or add open-ended end bins"))
    if len(modes) > 1:
        findings.append(finding("WARN", "multimodal", f"{len(modes)} modes near {modes}; a mean or one bar would hide them"))
    if outliers:
        findings.append(finding("WARN", "outliers", f"{len(outliers)} values lie beyond the Tukey fences; keep them visible"))
    if abs(skew) > 1:
        findings.append(finding("WARN", "skewed", f"skewness {skew:.2f}: the mean ({mean:.4g}) sits away from the median "
                                f"({quantile(s, 0.5):.4g}); show the spread, not the mean alone"))
    return {"n": n, "missing": missing, "min": s[0], "max": s[-1], "mean": mean, "sd": sd,
            "quantiles": {f"{q:g}": quantile(s, q) for q in qs}, "bins": spec.get("bins", "fd"),
            "edges": edges, "counts": counts, "iqr": iqr, "tukey_fences": list(fences), "outliers": outliers,
            "skewness": skew, "kde_bandwidth": bw, "modes": modes, "findings": findings}


# ---------------------------------------------------------------- subgroups
def subgroups(spec):
    better_up = spec.get("higher_is_better", True)
    groups, unknown = [], []
    for g in spec["groups"]:
        b, a = g.get("before"), g.get("after")
        if not b or not a or not b.get("den") or not a.get("den"):
            unknown.append(g["name"])
            continue
        rb, ra = b["num"] / b["den"], a["num"] / a["den"]
        groups.append({"name": g["name"], "before": rb, "after": ra, "change": ra - rb,
                       "den_before": b["den"], "den_after": a["den"]})
    if not groups:
        raise ValueError("no group has both a before and an after rate")
    db, da = sum(g["den_before"] for g in groups), sum(g["den_after"] for g in groups)
    for g in groups:
        g["weight_before"], g["weight_after"] = g["den_before"] / db, g["den_after"] / da
    tb = sum(g["weight_before"] * g["before"] for g in groups)
    ta = sum(g["weight_after"] * g["after"] for g in groups)
    within = sum(g["weight_before"] * (g["after"] - g["before"]) for g in groups)
    mix = sum((g["weight_after"] - g["weight_before"]) * g["after"] for g in groups)
    sign = 1 if better_up else -1

    def good(x):
        return sign * x > 1e-12

    def bad(x):
        return sign * x < -1e-12
    total = ta - tb
    findings = []
    if good(total) and all(bad(g["change"]) or abs(g["change"]) <= 1e-12 for g in groups) and any(bad(g["change"]) for g in groups):
        form = "parallel trajectories"
        findings.append(finding("WARN", "aggregate-reverses-groups",
                                "the total improves while no group does: the mix shifted toward better-performing groups. "
                                "Show each group's trajectory; a single total would claim an improvement nobody had"))
    elif bad(total) and all(good(g["change"]) or abs(g["change"]) <= 1e-12 for g in groups) and any(good(g["change"]) for g in groups):
        form = "parallel trajectories"
        findings.append(finding("WARN", "aggregate-reverses-groups",
                                "the total worsens while no group does: the mix shifted. Show the groups"))
    elif any(good(g["change"]) for g in groups) and any(bad(g["change"]) for g in groups):
        form = "qualified conclusion"
        findings.append(finding("WARN", "groups-disagree", "groups move in different directions; qualify the total and "
                                "name the group that moved against it"))
    else:
        form = "one trajectory"
    if unknown:
        findings.append(finding("WARN", "unknown-segments", f"{unknown} lack rates; the claim cannot cover them"))
        if form == "one trajectory":
            form = "qualified conclusion"
    return {"higher_is_better": better_up, "groups": groups, "total_before": tb, "total_after": ta, "total_change": total,
            "within_group_change": within, "mix_change": mix, "unknown_groups": unknown, "recommended_form": form,
            "findings": findings}


# ---------------------------------------------------------------- cadence
def cadence(spec):
    clock = Clock()
    end = clock(spec["end"], "end")
    times = sorted(clock(t, "events[]") for t in spec["events"])
    future = [t for t in times if t > end]
    times = [t for t in times if t <= end]
    unit = clock.unit()
    gaps = [(clock(a, "gaps[]"), clock(b, "gaps[]")) for a, b in spec.get("gaps", [])]
    rows, findings = [], []
    if future:
        findings.append(finding("WARN", "future-events", f"{len(future)} events are after the reference time and were left out"))
    for w in spec.get("windows", [{"label": "all", "days": (end - (times[0] if times else end)) / unit + 1}]):
        span = finite(w["days"], "windows[].days", minimum=0) * unit
        start = end - span
        inside = [t for t in times if start < t <= end]
        unobserved = sum(max(0.0, min(b, end) - max(a, start)) for a, b in gaps)
        observed = span - unobserved
        edges = [start] + inside + [end]
        holds = [b - a for a, b in zip(edges, edges[1:])]
        days = {int(math.floor(t / unit)) for t in inside} if unit == DAY else set()
        row = {"label": w.get("label", f"{w['days']} days"), "days": w["days"], "events": len(inside),
               "rate_per_day": len(inside) / (observed / unit) if observed > 0 else None,
               "observed_fraction": observed / span if span else None, "longest_hold_days": max(holds) / unit if holds else None}
        if unit == DAY:
            row["active_days"] = len(days)
            per_day = {}
            for t in inside:
                d = int(math.floor(t / unit))
                per_day[d] = per_day.get(d, 0) + 1
            counts = [per_day.get(d, 0) for d in range(int(math.floor(start / unit)) + 1, int(math.floor(end / unit)) + 1)]
            if counts:
                m = sum(counts) / len(counts)
                sdv = math.sqrt(sum((c - m) ** 2 for c in counts) / len(counts))
                row["burst_days"] = sum(1 for c in counts if c > m + 2 * sdv and c >= 3)
        rows.append(row)
    if len(rows) >= 2 and rows[0]["rate_per_day"] is not None and rows[-1]["rate_per_day"]:
        ratio = rows[0]["rate_per_day"] / rows[-1]["rate_per_day"]
        for r in rows:
            r["rate_vs_longest"] = round(r["rate_per_day"] / rows[-1]["rate_per_day"], 6) if r["rate_per_day"] is not None else None
        if ratio < 0.25:
            findings.append(finding("WARN", "recent-quiet",
                                    f"the {rows[0]['label']} rate is {ratio:.0%} of the {rows[-1]['label']} rate; check the "
                                    "longer history for seasonal pauses before calling it inactive"))
    report = {"end": end, "windows": rows, "findings": findings}
    width = spec.get("width_px")
    if width and spec.get("strip_window_days"):
        span = float(spec["strip_window_days"]) * unit
        start = end - span
        cols = [0] * int(width)
        for t in times:
            if start < t <= end:
                cols[min(int(width) - 1, int((t - start) / span * width))] += 1
        unobs = [c for c in range(int(width))
                 if any(a < start + (c + 1) * span / width and b > start + c * span / width for a, b in gaps)]
        report["strip"] = {"columns": cols, "columns_with_several_events": sum(1 for c in cols if c > 1),
                           "unobserved_columns": unobs, "max_per_column": max(cols)}
    return report


# ---------------------------------------------------------------- feed
def feed(spec):
    clock = Clock()
    key = spec.get("key", ["id"])
    key = key if isinstance(key, list) else [key]
    tf = spec.get("time_field", "date")
    w0, w1 = clock(spec["window"][0], "window[0]"), clock(spec["window"][1], "window[1]")
    findings, kept, seen, dupes, outside, future = [], [], set(), 0, 0, 0
    ref = clock(spec["reference_time"], "reference_time") if spec.get("reference_time") is not None else w1
    for i, r in enumerate(spec["records"]):
        ident = tuple(str(r.get(k)) for k in key)
        if any(r.get(k) is None for k in key):
            raise ValueError(f"records[{i}] lacks identity field(s) {key}")
        t = clock(r[tf], f"records[{i}].{tf}")
        if t > ref:
            future += 1
            continue
        if not (w0 <= t <= w1):
            outside += 1
            continue
        if ident in seen:
            dupes += 1
            continue
        seen.add(ident)
        kept.append((t, r))
    pages = spec.get("pages", {})
    if pages.get("has_more") is True:
        findings.append(finding("FAIL", "partial-feed", "the source reports more pages; totals, ranks and streaks from "
                                "this sample are wrong, not approximate. Fetch the rest or label it as a sample"))
    elif pages.get("has_more") is None:
        findings.append(finding("WARN", "completeness-unknown", "the feed does not say whether more pages exist; "
                                "check pagination before computing totals"))
    if pages.get("total_reported") is not None and int(pages["total_reported"]) != len(kept) + dupes + outside:
        findings.append(finding("WARN", "count-mismatch", f"the source reports {pages['total_reported']} records, "
                                f"{len(kept) + dupes + outside} arrived"))
    if future:
        findings.append(finding("WARN", "future-dates", f"{future} records are dated after the reference time"))
    report = {"records_in_window": len(kept), "duplicates_removed": dupes, "outside_window": outside,
              "dated_after_reference": future, "findings": findings}
    if clock.unit() == DAY:
        days = sorted({int(math.floor(t / DAY)) for t, _ in kept})
        first, last = int(math.floor(w0 / DAY)), int(math.floor(w1 / DAY))
        have = set(days)
        empty = [d for d in range(first, last + 1) if d not in have]
        longest = current = run = 0
        prev = None
        for d in days:
            run = run + 1 if prev is not None and d == prev + 1 else 1
            longest = max(longest, run)
            prev = d
        if days and days[-1] == last:
            current = run
        counts = {}
        for t, _ in kept:
            d = int(math.floor(t / DAY))
            counts[d] = counts.get(d, 0) + 1

        def iso(d):
            return (dt.date(1970, 1, 1) + dt.timedelta(days=d)).isoformat()
        report.update(days_with_records=len(days), days_without_records=[iso(d) for d in empty],
                      longest_streak_days=longest, current_streak_days=current,
                      daily_counts={iso(d): c for d, c in sorted(counts.items())},
                      note="days without records are not known zeros unless the source says it observed them")
    return report


# ---------------------------------------------------------------- calendar
def calendar(spec):
    start, end = dt.date.fromisoformat(spec["start"]), dt.date.fromisoformat(spec["end"])
    if end < start:
        raise ValueError("end is before start")
    values = spec["values"]
    if isinstance(values, dict):
        values = [{"date": k, "value": v} for k, v in values.items()]
    data = {}
    for i, row in enumerate(values):
        d = dt.date.fromisoformat(row["date"])
        if d in data:
            raise ValueError(f"{row['date']} appears twice")
        v = row.get("value")
        if v is not None:
            v = finite(v, f"values[{i}].value")
            if v < 0:
                raise ValueError(f"{row['date']}: a negative count cannot be placed on an intensity scale")
        data[d] = {"value": v, "missing": row.get("missing") or (None if v is not None else "not_observed")}
    first_wd = {"monday": 0, "sunday": 6, "saturday": 5}[spec.get("week_start", "monday")]
    offset = (start.weekday() - first_wd) % 7
    findings = []
    th = spec.get("thresholds")
    known = [x["value"] for d, x in data.items() if x["value"] is not None and start <= d <= end]
    if th == "local" or th is None:
        top = max(known) if known else 1.0
        th = [top * q for q in (0.25, 0.5, 0.75, 1.0)] if top > 0 else [1.0]
        findings.append(finding("WARN", "local-scale", "thresholds come from this period's maximum, so the same count looks "
                                "different in another period; give fixed thresholds when periods are compared"))
    th = sorted(float(x) for x in th)
    cells, counts = [], {"missing": 0, "zero": 0, "value": 0}
    for k in range((end - start).days + 1):
        d = start + dt.timedelta(days=k)
        slot = offset + k
        rec = data.get(d)
        cell = {"date": d.isoformat(), "week": slot // 7, "weekday_row": slot % 7}
        if rec is None or rec["value"] is None:
            cell.update(state="missing", missing=(rec or {}).get("missing", "not_observed"))
            counts["missing"] += 1
        else:
            v = rec["value"]
            cell.update(state="zero" if v == 0 else "value", value=v, level=sum(v >= t for t in th) if v > 0 else 0)
            counts["zero" if v == 0 else "value"] += 1
        cells.append(cell)
    weeks = (offset + (end - start).days) // 7 + 1
    last_slot = offset + (end - start).days
    partial = {"first_week_days": 7 - offset, "last_week_days": last_slot % 7 + 1}
    if counts["missing"]:
        findings.append(finding("WARN", "missing-days", f"{counts['missing']} days have no value; draw them unlike zero"))
    return {"start": start.isoformat(), "end": end.isoformat(), "week_start": spec.get("week_start", "monday"),
            "weeks": weeks, "partial_weeks": partial, "thresholds": th, "counts": counts, "cells": cells,
            "timezone_note": spec.get("timezone", "dates are taken as given; bin events into dates in the audience's timezone first"),
            "findings": findings}


# ---------------------------------------------------------------- shares
def shares(spec):
    items = spec["items"]
    vals = []
    for i, it in enumerate(items):
        v = it.get("value")
        if v is None:
            vals.append(None)
            continue
        v = finite(v, f"items[{i}].value")
        if v < 0:
            raise ValueError(f"{it.get('label')}: a part of a whole cannot be negative")
        vals.append(v)
    total = sum(v for v in vals if v is not None)
    den = finite(spec.get("denominator", total), "denominator", minimum=0)
    if den <= 0:
        raise ValueError("the whole must be positive")
    if total > den * (1 + 1e-9):
        raise ValueError(f"the parts add up to {total:g}, more than the stated whole {den:g}")
    decimals = int(spec.get("decimals", 0))
    unit = 10 ** decimals
    parts = [{"label": str(it.get("label")), "value": v, "share": (v / den if v is not None else None)} for it, v in zip(items, vals)]
    rem = den - total
    if rem > den * 1e-9:
        parts.append({"label": spec.get("remainder_label", "unaccounted"), "value": rem, "share": rem / den, "remainder": True})
    # largest-remainder rounding: displayed percentages add up to exactly 100
    known = [p for p in parts if p["share"] is not None]
    raw = [p["share"] * 100 * unit for p in known]
    floor = [math.floor(r) for r in raw]
    short = int(round(100 * unit - sum(floor)))
    order = sorted(range(len(raw)), key=lambda i: -(raw[i] - floor[i]))
    for i in order[:max(0, short)]:
        floor[i] += 1
    for p, f in zip(known, floor):
        p["percent"] = f / unit
    min_share = float(spec.get("min_share", 0.0))
    small = [p["label"] for p in known if p["share"] < min_share and not p.get("remainder")]
    findings = []
    if any(v is None for v in vals):
        findings.append(finding("WARN", "missing-parts", "some categories have no value; list them as missing, not as zero"))
    if small:
        findings.append(finding("WARN", "small-parts", f"{small} are under {min_share:.0%}; merge them into a named 'other' "
                                "or label them outside the strip"))
    angle = 0.0
    for p in known:
        p["start_deg"] = round(angle, 6)
        angle += p["share"] * 360
        p["end_deg"] = round(angle, 6)
    naive = sum(round(p["share"] * 100, decimals) for p in known)
    return {"denominator": den, "parts": parts, "rounded_sum": round(sum(p["percent"] for p in known), decimals),
            "naive_rounded_sum": round(naive, decimals), "small_parts": small,
            "angles": "degrees clockwise from twelve o'clock", "findings": findings}


# ---------------------------------------------------------------- delta
def delta(spec):
    b = finite(spec["baseline"]["value"], "baseline.value")
    c = finite(spec["current"]["value"], "current.value")
    units = spec.get("units", "")
    absolute = c - b
    relative = None if b == 0 else absolute / abs(b)
    hib = spec.get("higher_is_better")
    favourable = None if hib is None or absolute == 0 else (absolute > 0) == bool(hib)
    findings = []
    if b == 0:
        findings.append(finding("WARN", "zero-baseline", "a relative change from zero is undefined; show the absolute change"))
    out = {"baseline": spec["baseline"], "current": spec["current"], "absolute_change": absolute,
           "relative_change": relative, "favourable": favourable, "findings": findings}
    if units == "%":
        out["percentage_points"] = absolute
        out["note"] = "for percentages the absolute change is in percentage points; a relative change is a percent of a percent"
    sign = "+" if absolute > 0 else ("" if absolute == 0 else "-")
    pts = " pts" if units == "%" else (f" {units}" if units else "")
    label = spec["baseline"].get("label", "baseline")
    out["settled_text"] = f"{c:g}{'%' if units == '%' else ''} ({sign}{abs(absolute):g}{pts} vs {label})"
    return out


OPS = {"rolling": rolling, "intervals": intervals, "distribution": distribution, "subgroups": subgroups,
       "cadence": cadence, "feed": feed, "calendar": calendar, "shares": shares, "delta": delta}


def _self_test():
    # rolling: count window with too few events, and weights
    r = rolling({"window": {"type": "count", "n": 4}, "min_events": 3,
                 "events": [{"t": i, "ok": i % 3 != 0, "weight": 1 + (i == 5) * 9} for i in range(1, 8)]})
    assert r["rows"][1]["ratio"] is None and r["rows"][-1]["ratio"] == 0.75 and "weighted_ratio" in r["rows"][-1]
    rt = rolling({"window": {"type": "time", "days": 2}, "events": [{"t": "2026-01-01", "ok": True},
                 {"t": "2026-01-02", "ok": False}, {"t": "2026-01-05", "ok": True}], "at": ["2026-01-04"]})
    assert rt["rows"][0]["ratio"] is None and rt["rows"][0]["reason"] == "empty window"
    try:
        rolling({"window": {"type": "time", "days": 1}, "events": [{"t": "2026-01-01", "ok": True},
                {"t": "2026-01-02T00:00:00+00:00", "ok": True}]})
        raise AssertionError("mixed naive and aware times must be refused")
    except ValueError:
        pass
    # intervals: gap becomes unknown, a brief outage is reported, the open interval closes at the window end
    iv = intervals({"window": [0, 100], "width_px": 50, "intervals": [{"start": 0, "end": 40, "state": "up"},
                    {"start": 40, "end": 41, "state": "down"}, {"start": 41, "end": 80, "state": "up"},
                    {"start": 90, "end": None, "state": "up"}]})
    assert iv["totals"]["unknown"] == 10 and abs(iv["up_share_of_observed"] - 89 / 90) < 1e-9 and iv["narrower_than_a_pixel"]
    assert iv["open_intervals"] == [4]
    clash = intervals({"window": [0, 10], "intervals": [{"start": 0, "end": 6, "state": "up"}, {"start": 5, "end": 9, "state": "down"}]})
    assert any(f["code"] == "conflicting-overlap" for f in clash["findings"])
    # distribution: two modes, an outlier, type-7 quantiles
    vals = [1.0, 1.1, 1.2, 0.9, 1.05, 5.0, 5.1, 4.9, 5.2, 4.95, 30.0]
    d = distribution({"values": vals + [None], "quantiles": [0.5]})
    assert d["missing"] == 1 and len(d["modes"]) >= 2 and 30.0 in d["outliers"] and d["quantiles"]["0.5"] == 4.9
    assert sum(d["counts"]) == 11
    # the largest value always lands in the last bin, whatever the rounding of the computed edges
    awkward = [0.1 * i + 2.7395041331083 for i in range(77)]
    for rule in ("fd", "sturges", "sqrt"):
        assert sum(distribution({"values": awkward, "bins": rule})["counts"]) == 77
    # subgroups: Simpson's reversal
    sg = subgroups({"groups": [{"name": "A", "before": {"num": 90, "den": 100}, "after": {"num": 850, "den": 1000}},
                               {"name": "B", "before": {"num": 300, "den": 1000}, "after": {"num": 25, "den": 100}}]})
    assert sg["total_change"] > 0 and sg["recommended_form"] == "parallel trajectories"
    assert abs(sg["within_group_change"] + sg["mix_change"] - sg["total_change"]) < 1e-12
    # cadence: quiet week inside an active year
    days = [f"2026-{m:02d}-{dd:02d}" for m in range(1, 10) for dd in (3, 10, 17, 24)]
    cd = cadence({"end": "2026-12-31", "events": days, "windows": [{"label": "last 30 days", "days": 30},
                  {"label": "last 365 days", "days": 365}], "width_px": 52, "strip_window_days": 364})
    assert cd["windows"][0]["events"] == 0 and any(f["code"] == "recent-quiet" for f in cd["findings"])
    # feed: dedupe by identity, streak from dates, pagination
    fd = feed({"key": ["id"], "time_field": "date", "window": ["2026-03-01", "2026-03-07"], "pages": {"has_more": False},
               "records": [{"id": 1, "date": "2026-03-01"}, {"id": 2, "date": "2026-03-02"}, {"id": 2, "date": "2026-03-02"},
                           {"id": 3, "date": "2026-03-02"}, {"id": 4, "date": "2026-03-04"}, {"id": 5, "date": "2026-03-05"},
                           {"id": 6, "date": "2026-03-06"}, {"id": 7, "date": "2026-03-07"}, {"id": 8, "date": "2026-04-01"}]})
    assert fd["duplicates_removed"] == 1 and fd["longest_streak_days"] == 4 and fd["current_streak_days"] == 4
    assert fd["days_without_records"] == ["2026-03-03"] and fd["outside_window"] == 0 and fd["dated_after_reference"] == 1
    part = feed({"key": "id", "window": ["2026-03-01", "2026-03-02"], "pages": {"has_more": True}, "records": []})
    assert part["findings"][0]["code"] == "partial-feed"
    # calendar: Sunday start, partial weeks, zero vs missing
    cal = calendar({"start": "2026-09-01", "end": "2026-09-30", "week_start": "sunday", "thresholds": [1, 3, 6],
                    "values": [{"date": "2026-09-01", "value": 0}, {"date": "2026-09-02", "value": 4},
                               {"date": "2026-09-03", "value": None, "missing": "unavailable"}]})
    first = cal["cells"][0]
    assert first["weekday_row"] == 2 and first["state"] == "zero" and cal["cells"][2]["missing"] == "unavailable"
    assert cal["counts"] == {"missing": 28, "zero": 1, "value": 1} and cal["partial_weeks"]["first_week_days"] == 5
    # shares: largest remainder sums to 100 where naive rounding gives 101
    sh = shares({"items": [{"label": "a", "value": 1}, {"label": "b", "value": 1}, {"label": "c", "value": 1}]})
    assert sh["rounded_sum"] == 100 and sorted(p["percent"] for p in sh["parts"]) == [33, 33, 34]
    sh2 = shares({"items": [{"label": "x", "value": 60}, {"label": "y", "value": 30}], "denominator": 100, "min_share": 0.05})
    assert sh2["parts"][-1]["label"] == "unaccounted" and sh2["parts"][1]["end_deg"] == 324.0
    try:
        shares({"items": [{"label": "x", "value": 80}, {"label": "y", "value": 40}], "denominator": 100})
        raise AssertionError("parts over the whole must be refused")
    except ValueError:
        pass
    dl = delta({"baseline": {"value": 84, "label": "v2.1"}, "current": {"value": 87}, "units": "%", "higher_is_better": True})
    assert dl["settled_text"] == "87% (+3 pts vs v2.1)" and dl["favourable"] is True
    assert delta({"baseline": {"value": 0}, "current": {"value": 5}})["relative_change"] is None
    return {"tool": "data_summaries", "status": "PASS", "operations": sorted(OPS)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="op", required=True)
    for name in OPS:
        p = sub.add_parser(name, help=f"compute {name}")
        p.add_argument("--input", required=True)
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
        if name == "intervals":
            p.add_argument("--width-px", type=int, help="report interruptions narrower than a pixel at this width")
    sub.add_parser("self-test")
    args = parser.parse_args()
    if args.op == "self-test":
        emit_json(_self_test())
        return 0
    spec = load_json(args.input)
    if getattr(args, "width_px", None):
        spec["width_px"] = args.width_px
    result = OPS[args.op](spec)
    findings = result.get("findings", [])
    report = {"tool": "data_summaries", "operation": args.op, "status": overall(findings), **result}
    emit_json(report, args.output, args.force, [args.input])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    run_cli(main)
