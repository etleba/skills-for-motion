#!/usr/bin/env python3
"""Analyse authored motion tracks in time: overlap, synchrony cues, temporal priority, repetition and builds.

  sweep     start and end events swept across the tracks: every span with its active set, peak overlap and where
            it occurs, time spent at each concurrency, dead time, overlapping pairs (nesting included). Boundary,
            zero-duration, repetition and visibility rules are options, because they change the count.
  groups    synchrony cues per declared group (onset, duration, easing, speed, direction, origin) and pairs of
            groups whose cues are so alike that the eye will merge them.
  allocate  exposure, first-onset order, time spent as the only mover, hold after the move and a novelty-weighted
            lead at chosen beats, compared with the intended rank (multi-panel and hierarchy checks).
  repeat    a repeated unit's dimension-by-dimension changes: how many dimensions change per step, trends, monotony
            and where a rule break lands after the rule has been seen enough times.
  builds    presenter builds resolved to absolute times for a rehearsed set of clicks, the visible set after each
            advance (the static versions), dependency order, and animation time against narration time.
  conform   two versions of an edit: each clip classified as unchanged, moved, slipped, trimmed, retimed, replaced,
            removed or inserted, and cues owned by a clip migrated to their new frames (or reported as lost), with
            timecode that honours drop-frame.
  eval      a keyframe track with a separate easing per interval, sampled at times or a frame rate.

Input is a JSON file per command (see --help of each command and assets/motion-scene.schema.json for scenes).
Exit 0 for PASS or WARN, 1 for FAIL, 2 for invalid input. --output also writes the report (--force replaces it).
A pass is a measurement of authored timing, not a judgement that the attention order works.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "track_timeline"


# --------------------------------------------------------------------------- sweep

def expand_events(spec, window=None, respect_visibility=False):
    raw = spec.get("events")
    if not isinstance(raw, list) or not raw:
        raise ValueError("events must be a non-empty array")
    out, findings = [], []
    for i, e in enumerate(raw):
        if not isinstance(e, dict):
            raise ValueError(f"events[{i}] must be an object")
        eid = str(e.get("id", i))
        start = core.finite(e.get("start"), f"events[{i}].start")
        end = core.finite(e.get("end"), f"events[{i}].end")
        if end < start:
            findings.append(core.finding("FAIL", "negative-duration", f"{eid} ends before it starts", id=eid))
            continue
        rep = e.get("repeat", 1)
        if (isinstance(rep, str) and rep.lower() in ("infinite", "inf")) or rep is True:
            if window is None:
                raise ValueError(f"{eid}: infinite repeat needs --window T (the horizon to count over)")
            period = core.finite(e.get("period", end - start + core.finite(e.get("gap", 0.0), "gap")), f"{eid}.period", minimum=1e-9)
            n = int(math.ceil((window - start) / period))
        else:
            n = int(core.finite(rep, f"{eid}.repeat", minimum=1))
            period = core.finite(e.get("period", end - start + core.finite(e.get("gap", 0.0), "gap")), f"{eid}.period", minimum=0.0)
        for k in range(n):
            s, t = start + k * period, end + k * period
            if window is not None and s >= window:
                break
            occ = {"id": eid if n == 1 else f"{eid}#{k + 1}", "base": eid, "start": s, "end": t, "group": str(e.get("group", "")),
                   "purpose": str(e.get("purpose", ""))}
            if respect_visibility and e.get("visible"):
                for w0, w1 in e["visible"]:
                    a, b = max(s, float(w0)), min(t, float(w1))
                    if b >= a and (b > a or s == t):
                        out.append({**occ, "start": a, "end": b, "id": occ["id"] + (f"@{w0}" if len(e["visible"]) > 1 else "")})
            else:
                out.append(occ)
    return out, findings


def sweep(spec, boundary="half-open", zero="count-instant", window=None, respect_visibility=False):
    items, findings = expand_events(spec, window, respect_visibility)
    if not items:
        raise ValueError("no events to sweep")
    inst = [x for x in items if x["end"] == x["start"]]
    timed = [x for x in items if x["end"] > x["start"]]
    if zero == "fail" and inst:
        findings.append(core.finding("FAIL", "zero-duration", f"{len(inst)} zero-duration events: {[x['id'] for x in inst][:8]}"))
    elif inst and zero == "ignore":
        pass
    for x in items:
        x["duration"] = x["end"] - x["start"]
    items.sort(key=lambda x: (x["start"], x["end"], x["id"]))
    pts = sorted({x["start"] for x in timed} | {x["end"] for x in timed})
    spans = []
    for a, b in zip(pts, pts[1:]):
        mid = (a + b) / 2
        active = [x["id"] for x in timed if x["start"] <= mid < x["end"]]
        spans.append({"start": a, "end": b, "active": active, "count": len(active)})
    peak = max((s["count"] for s in spans), default=0)
    touch = None
    if boundary == "closed":
        counts = {}
        for p in pts:
            ids = [x["id"] for x in timed if x["start"] <= p <= x["end"]]
            counts[p] = ids
        tp = max((len(v) for v in counts.values()), default=0)
        if tp > peak:
            touch = {"count": tp, "times": [p for p, v in counts.items() if len(v) == tp][:10]}
            peak = tp
    instants = []
    if zero == "count-instant" and inst:
        for x in inst:
            active = [y["id"] for y in timed if y["start"] <= x["start"] < y["end"]] + [x["id"]]
            instants.append({"id": x["id"], "time": x["start"], "concurrent_with": active, "count": len(active)})
            peak = max(peak, len(active)) if boundary == "closed" else peak
    hist = {}
    for s in spans:
        hist[s["count"]] = hist.get(s["count"], 0.0) + (s["end"] - s["start"])
    gaps, run = [], None
    for s in spans:
        if s["count"] == 0:
            run = [s["start"], s["end"]] if run is None else [run[0], s["end"]]
        elif run is not None:
            gaps.append({"start": run[0], "end": run[1], "duration": run[1] - run[0]})
            run = None
    if run is not None:
        gaps.append({"start": run[0], "end": run[1], "duration": run[1] - run[0]})
    overlaps = []
    for i in range(len(timed)):
        for j in range(i + 1, len(timed)):
            a, b = timed[i], timed[j]
            d = min(a["end"], b["end"]) - max(a["start"], b["start"])
            if d > 0:
                nested = (a["start"] <= b["start"] and a["end"] >= b["end"]) or (b["start"] <= a["start"] and b["end"] >= a["end"])
                overlaps.append({"a": a["id"], "b": b["id"], "duration": d, "nested": nested})
    peak_spans = [s for s in spans if s["count"] == peak and peak > 0]
    limit = spec.get("max_concurrency")
    crowded = []
    if limit is not None:
        crowded = [s for s in spans if s["count"] > int(limit)]
        if crowded:
            findings.append(core.finding("WARN", "concurrency-budget", f"{len(crowded)} spans exceed the budget of {int(limit)} (peak {peak}); first at {crowded[0]['start']:.3f}s with {crowded[0]['active']}", peak=peak, limit=int(limit)))
    if any(not x["purpose"] for x in items) and spec.get("require_purpose"):
        findings.append(core.finding("WARN", "missing-purpose", "one or more events has no stated purpose"))
    total = (max(x["end"] for x in items) - min(x["start"] for x in items)) if items else 0.0
    busy = sum(v for k, v in hist.items() if k > 0)
    return {"tool": TOOL, "command": "sweep", "status": core.overall(findings),
            "semantics": {"boundary": boundary, "zero_duration": zero, "window": window, "respect_visibility": respect_visibility},
            "items": items, "duration": total, "peak_concurrency": peak, "peak_spans": peak_spans, "touching_peak": touch, "instants": instants,
            "time_at_concurrency": {str(k): round(v, 6) for k, v in sorted(hist.items())},
            "active_fraction": (busy / total) if total else 0.0, "spans": spans, "gaps": gaps,
            "longest_dead_time": max((g["duration"] for g in gaps), default=0.0), "overlaps": overlaps, "findings": findings,
            "interpretation_boundary": "Counts of simultaneous tracks. Track count does not measure attention or render cost: inspect the competing events at the peak spans and judge them at playback speed."}


# --------------------------------------------------------------------------- groups

def _circ_spread(deg):
    a = np.radians(np.asarray(deg, dtype=float))
    r = math.hypot(np.cos(a).mean(), np.sin(a).mean())
    return float(math.degrees(math.sqrt(max(0.0, -2 * math.log(max(r, 1e-12))))))


def groups_report(spec, onset_tol=0.05, duration_tol=0.10, direction_tol=15.0, speed_tol=0.15, gap_px=None):
    ev = spec.get("events")
    if not isinstance(ev, list) or not ev:
        raise ValueError("events must be a non-empty array")
    by = {}
    for i, e in enumerate(ev):
        g = e.get("group")
        if g is None:
            continue
        by.setdefault(str(g), []).append({**e, "id": str(e.get("id", i)), "start": core.finite(e["start"], "start"), "end": core.finite(e["end"], "end")})
    findings, rows = [], {}
    for g, es in by.items():
        starts = np.array([e["start"] for e in es])
        durs = np.array([e["end"] - e["start"] for e in es])
        eases = sorted({str(e.get("ease", "linear")) for e in es})
        speeds = [e["speed"] for e in es if isinstance(e.get("speed"), (int, float))]
        dirs = [e["direction"] for e in es if isinstance(e.get("direction"), (int, float))]
        origins = [tuple(e["origin"]) for e in es if isinstance(e.get("origin"), list)]
        row = {"members": [e["id"] for e in es], "onset_spread": float(starts.max() - starts.min()),
               "duration_spread_ratio": float((durs.max() - durs.min()) / durs.mean()) if durs.mean() > 0 else 0.0,
               "easings": eases, "speed_spread_ratio": float((max(speeds) - min(speeds)) / np.mean(speeds)) if speeds and np.mean(speeds) else None,
               "direction_spread_deg": _circ_spread(dirs) if dirs else None, "shared_origin": len(set(origins)) <= 1 if origins else None}
        stagger = np.diff(np.sort(starts))
        row["stagger_regular"] = bool(len(stagger) > 1 and float(np.ptp(stagger)) < 1e-6 * max(1.0, abs(stagger.mean())) + 0.002)
        issues = []
        if row["onset_spread"] > onset_tol and not row["stagger_regular"]:
            issues.append(f"onsets spread {row['onset_spread']:.3f}s with no regular stagger")
        if row["duration_spread_ratio"] > duration_tol:
            issues.append(f"durations differ by {100 * row['duration_spread_ratio']:.0f}%")
        if len(eases) > 1:
            issues.append(f"mixed easings {eases}")
        if row["speed_spread_ratio"] is not None and row["speed_spread_ratio"] > speed_tol:
            issues.append(f"speeds differ by {100 * row['speed_spread_ratio']:.0f}%")
        if row["direction_spread_deg"] is not None and row["direction_spread_deg"] > direction_tol:
            issues.append(f"directions spread {row['direction_spread_deg']:.0f} degrees")
        row["split_cues"] = issues
        if issues and len(es) > 1:
            findings.append(core.finding("WARN", "group-not-coherent", f"group {g!r}: " + "; ".join(issues) + ". The eye will not read these as one group.", group=g))
        rows[g] = row
    names = list(rows)
    similar = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = rows[names[i]], rows[names[j]]
            ea = [e for e in by[names[i]]]
            eb = [e for e in by[names[j]]]
            sa, sb = np.mean([e["start"] for e in ea]), np.mean([e["start"] for e in eb])
            da, db = np.mean([e["end"] - e["start"] for e in ea]), np.mean([e["end"] - e["start"] for e in eb])
            same_ease = a["easings"] == b["easings"]
            dir_a = np.mean([e["direction"] for e in ea if "direction" in e]) if any("direction" in e for e in ea) else None
            dir_b = np.mean([e["direction"] for e in eb if "direction" in e]) if any("direction" in e for e in eb) else None
            same_dir = dir_a is not None and dir_b is not None and abs(dir_a - dir_b) <= direction_tol
            alike = abs(sa - sb) <= onset_tol and abs(da - db) <= duration_tol * max(da, db, 1e-9) and same_ease
            if alike:
                near = None
                if gap_px is not None:
                    from_boxes = [e["box"] for e in ea + eb if isinstance(e.get("box"), list)]
                    near = len(from_boxes) >= 2
                rec = {"groups": [names[i], names[j]], "onset_difference": float(abs(sa - sb)), "same_easing": same_ease, "same_direction": bool(same_dir)}
                similar.append(rec)
                findings.append(core.finding("WARN", "groups-merge", f"groups {names[i]!r} and {names[j]!r} start together, last the same time and ease alike; they will read as one group. Offset, re-ease or change direction for one of them if they must be separate.", groups=[names[i], names[j]]))
    return {"tool": TOOL, "command": "groups", "status": core.overall(findings), "groups": rows, "similar_group_pairs": similar,
            "tolerances": {"onset_s": onset_tol, "duration_ratio": duration_tol, "direction_deg": direction_tol, "speed_ratio": speed_tol},
            "findings": findings,
            "interpretation_boundary": "Common fate is measured from authored timing. Whether the grouping is the intended one depends on the spatial arrangement too; compare with the layout."}


# --------------------------------------------------------------------------- allocate

def allocate_report(spec, half_life=0.6):
    ev = spec.get("events")
    if not isinstance(ev, list) or not ev:
        raise ValueError("events must be a non-empty array")
    items = []
    for i, e in enumerate(ev):
        s, t = core.finite(e["start"], "start"), core.finite(e["end"], "end")
        items.append({"id": str(e.get("id", i)), "start": s, "end": t, "weight": core.finite(e.get("weight", 1.0), "weight", minimum=0),
                      "rank": e.get("rank"), "panel": e.get("panel"), "visible_until": core.finite(e.get("visible_until", t), "visible_until"),
                      "visible_from": core.finite(e.get("visible_from", s), "visible_from")})
    horizon = max(x["visible_until"] for x in items)
    pts = sorted({x["start"] for x in items} | {x["end"] for x in items} | {x["visible_from"] for x in items} | {x["visible_until"] for x in items})
    solo = {x["id"]: 0.0 for x in items}
    for a, b in zip(pts, pts[1:]):
        mid = (a + b) / 2
        movers = [x["id"] for x in items if x["start"] <= mid < x["end"]]
        if len(movers) == 1:
            solo[movers[0]] += b - a
    onset_order = {x["id"]: r for r, x in enumerate(sorted(items, key=lambda x: (x["start"], x["id"])), start=1)}
    rows = []
    for x in items:
        exposure = max(0.0, x["visible_until"] - x["visible_from"])
        hold = max(0.0, x["visible_until"] - x["end"])
        rows.append({"id": x["id"], "exposure_s": exposure, "hold_after_move_s": hold, "isolated_motion_s": solo[x["id"]],
                     "onset_order": onset_order[x["id"]], "weight": x["weight"], "intended_rank": x["rank"],
                     "still_share": hold / exposure if exposure else 0.0})
    # temporal priority: earlier onset, more isolation, more exposure and more weight each add priority
    def z(vals, invert=False):
        a = np.array(vals, dtype=float)
        sd = a.std() or 1.0
        v = (a - a.mean()) / sd
        return -v if invert else v
    score = z([r["onset_order"] for r in rows], True) + z([r["isolated_motion_s"] for r in rows]) + z([r["exposure_s"] for r in rows]) + z([r["weight"] for r in rows])
    for r, s in zip(rows, score):
        r["temporal_priority_score"] = float(s)
    order = sorted(rows, key=lambda r: -r["temporal_priority_score"])
    for rank, r in enumerate(order, start=1):
        r["derived_rank"] = rank
    findings = []
    ranked = [r for r in rows if r["intended_rank"] is not None]
    mism = [r for r in ranked if int(r["intended_rank"]) != r["derived_rank"]]
    if ranked:
        top = min(ranked, key=lambda r: int(r["intended_rank"]))
        if top["derived_rank"] != 1:
            findings.append(core.finding("WARN", "primary-not-leading", f"{top['id']!r} is the intended primary but ranks {top['derived_rank']} on onset, isolation, exposure and weight; {order[0]['id']!r} leads", intended=top["id"], leader=order[0]["id"]))
        elif mism:
            findings.append(core.finding("WARN", "rank-order-differs", f"{len(mism)} events differ from the intended order below the primary: {[m['id'] for m in mism][:8]}"))
    beats = []
    for b in spec.get("beats") or []:
        t = core.finite(b["t"], "beat.t")
        scores = []
        for x in items:
            if x["visible_from"] <= t < x["visible_until"]:
                age = max(0.0, t - x["start"])
                moving = x["start"] <= t < x["end"]
                novelty = 0.5 ** (age / half_life) if half_life > 0 else 0.0
                scores.append((x["weight"] * (novelty + (0.5 if moving else 0.0)), x["id"]))
        scores.sort(reverse=True)
        lead = scores[0] if scores else (0.0, None)
        run = scores[1] if len(scores) > 1 else (0.0, None)
        margin = lead[0] / run[0] if run[0] > 0 else None
        beat = {"t": t, "leader": lead[1], "runner_up": run[1], "margin": margin, "expected": b.get("expect")}
        beats.append(beat)
        if b.get("expect") and lead[1] != b["expect"]:
            findings.append(core.finding("WARN", "beat-leader-differs", f"at t={t:g}s the lead is {lead[1]!r}, not {b['expect']!r}; reduce {lead[1]!r} (weight, motion or novelty) before boosting the intended focus", t=t))
        elif margin is not None and margin < 1.25:
            findings.append(core.finding("WARN", "beat-contested", f"at t={t:g}s {lead[1]!r} and {run[1]!r} compete (lead only {margin:.2f}x); one of them needs less motion or weight", t=t))
    return {"tool": TOOL, "command": "allocate", "status": core.overall(findings), "events": rows, "beats": beats, "findings": findings,
            "model": {"novelty_half_life_s": half_life,
                      "note": "an explicit, simple proxy: priority rises with earlier onset, time as the only mover, exposure and weight; the beat lead is weight times a decaying novelty plus a movement bonus. Use it to find contests, then judge at playback."}}


# --------------------------------------------------------------------------- repeat

def repeat_report(spec, max_dims=1, break_factor=3.0):
    units = spec.get("units")
    if not isinstance(units, list) or len(units) < 3:
        raise ValueError("units needs at least three entries")
    dims = [k for k in ("interval", "scale", "orientation", "speed", "duration", "spacing", "content") if any(k in u for u in units)]
    if not dims:
        raise ValueError("units need at least one of interval, scale, orientation, speed, duration, spacing, content")
    findings, steps = [], []
    for a, b in zip(units, units[1:]):
        ch = {}
        for k in dims:
            va, vb = a.get(k), b.get(k)
            if va is None or vb is None:
                continue
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                base = abs(va) if abs(va) > 1e-12 else 1.0
                rel = abs(vb - va) / base if k != "orientation" else abs((vb - va + 180) % 360 - 180) / 180.0
                if rel > 0.02:
                    ch[k] = float(rel)
            elif va != vb:
                ch[k] = 1.0
        steps.append(ch)
    trends = {}
    for k in dims:
        vals = [u.get(k) for u in units]
        if all(isinstance(v, (int, float)) for v in vals) and len(set(vals)) > 1:
            c = float(np.corrcoef(np.arange(len(vals)), vals)[0, 1])
            trends[k] = {"correlation_with_index": c, "pattern": "escalating" if c > 0.9 else "diminishing" if c < -0.9 else "irregular"}
    varied = [k for k in dims if any(k in s for s in steps)]
    if not varied:
        findings.append(core.finding("WARN", "monotony", "no dimension changes by more than 2 percent across the units; the repetition never develops"))
    many = [i + 1 for i, s in enumerate(steps) if len(s) > max_dims]
    if many:
        findings.append(core.finding("WARN", "several-dimensions-change", f"steps {many[:10]} change more than {max_dims} dimension(s) at once ({[sorted(steps[i - 1]) for i in many[:3]]}); the viewer cannot tell which change carries the meaning", steps=many))
    mags = [sum(s.values()) for s in steps]
    breaks = []
    for i in range(2, len(mags)):
        prior = [m for m in mags[:i] if m > 0] or [1e-9]
        base = float(np.median(prior))
        if mags[i] > break_factor * max(base, 0.02):
            stable = 1 + sum(1 for m in mags[:i] if m <= 0.1 * mags[i])  # units seen in the unchanged state
            breaks.append({"step": i + 1, "magnitude": mags[i], "stable_repeats_before": stable})
            if stable < 3:
                findings.append(core.finding("WARN", "break-before-rule", f"a rule break at step {i + 1} follows only {stable} unchanged repeats; the rule is not yet perceptible, so the break reads as noise"))
    return {"tool": TOOL, "command": "repeat", "status": core.overall(findings), "dimensions": dims, "varied_dimensions": varied,
            "steps": [{"from": i + 1, "to": i + 2, "changes": s} for i, s in enumerate(steps)], "trends": trends, "breaks": breaks, "findings": findings}


# --------------------------------------------------------------------------- builds

def builds_report(spec, wpm=150.0, max_new=3):
    bl = spec.get("builds")
    if not isinstance(bl, list) or not bl:
        raise ValueError("builds must be a non-empty array")
    clicks = [float(c) for c in spec.get("click_times", [])]
    findings = []
    visible, timeline, states = set(), [], []
    click_idx = 0
    t_prev_start, t_prev_end = 0.0, 0.0
    deps = spec.get("depends_on", {})
    ever_shown = set()
    for i, b in enumerate(bl):
        adv = b.get("advance", "click")
        dur = core.finite(b.get("duration", 0.5), f"builds[{i}].duration", minimum=0)
        delay = core.finite(b.get("delay", 0.0), f"builds[{i}].delay", minimum=0)
        if adv == "click":
            if click_idx < len(clicks):
                start = clicks[click_idx]
            else:
                start = t_prev_end + 0.0
                if clicks:
                    findings.append(core.finding("WARN", "no-rehearsed-click", f"build {b.get('id', i)!r} has no rehearsed click time; assumed to follow the previous build"))
            click_idx += 1
        elif adv == "with-previous":
            start = t_prev_start
        elif adv == "after-previous":
            start = t_prev_end
        elif adv == "timed":
            start = core.finite(b.get("at"), f"builds[{i}].at")
        else:
            raise ValueError(f"builds[{i}].advance must be click, with-previous, after-previous or timed")
        start += delay
        end = start + dur
        shows, hides = list(b.get("shows", [])), list(b.get("hides", []))
        for h in hides:
            if h not in visible:
                findings.append(core.finding("FAIL", "hides-unseen", f"build {b.get('id', i)!r} hides {h!r}, which is not visible", build=b.get("id", i)))
        for s in shows:
            for dep in deps.get(s, []):
                if dep not in visible and dep not in shows:
                    findings.append(core.finding("FAIL", "shown-before-its-target", f"{s!r} appears before {dep!r} that it refers to", build=b.get("id", i)))
        visible |= set(shows)
        visible -= set(hides)
        ever_shown |= set(shows)
        new = len(shows)
        if new > max_new and adv == "click":
            findings.append(core.finding("WARN", "too-much-per-click", f"build {b.get('id', i)!r} introduces {new} elements on one click; the audience reads them while you speak", build=b.get("id", i)))
        words = b.get("narration_words")
        if words is not None:
            narr = float(words) / (wpm / 60.0)
            if dur > narr:
                findings.append(core.finding("WARN", "animation-outlasts-narration", f"build {b.get('id', i)!r} animates for {dur:.2f}s but its line takes about {narr:.1f}s at {wpm:g} words a minute", build=b.get("id", i)))
        timeline.append({"build": b.get("id", i), "advance": adv, "start": start, "end": end, "shows": shows, "hides": hides})
        states.append({"after_build": b.get("id", i), "time": end, "visible": sorted(visible)})
        required = b.get("required")
        if required:
            miss = [r for r in required if r not in visible]
            if miss:
                findings.append(core.finding("FAIL", "static-version-incomplete", f"after build {b.get('id', i)!r} the static frame lacks {miss}", build=b.get("id", i)))
        if adv != "with-previous":
            t_prev_start = start
        t_prev_end = max(t_prev_end, end) if adv == "with-previous" else end
    never = sorted(set(ever_shown) - visible) if False else []
    return {"tool": TOOL, "command": "builds", "status": core.overall(findings), "timeline": timeline, "static_states": states,
            "final_visible": sorted(visible), "total_time": max(x["end"] for x in timeline), "findings": findings,
            "note": "Click times are the rehearsed ones you supply; each static state is the frame to print or fall back to when the target cannot play the motion."}


# --------------------------------------------------------------------------- eval

def eval_report(spec, fps=None, times=None):
    keys_in = spec.get("keys")
    if not isinstance(keys_in, list) or len(keys_in) < 2:
        raise ValueError("keys needs at least two entries")
    policy = spec.get("missing_t", "error")
    keys = []
    for i, k in enumerate(keys_in):
        keys.append(dict(k))
    if any("t" not in k for k in keys):
        if policy != "even":
            raise ValueError("a key has no t; set missing_t to 'even' to spread undated keys evenly between dated neighbours")
        idx = [i for i, k in enumerate(keys) if "t" in k]
        if 0 not in idx or len(keys) - 1 not in idx:
            raise ValueError("the first and last keys must have t when others are undated")
        for a, b in zip(idx, idx[1:]):
            for j in range(a + 1, b):
                keys[j]["t"] = keys[a]["t"] + (keys[b]["t"] - keys[a]["t"]) * (j - a) / (b - a)
    keys = core.validate_keys(keys, "keys")
    repeated = [i for i in range(len(keys) - 1) if keys[i]["t"] == keys[i + 1]["t"]]
    findings = []
    if repeated:
        if spec.get("repeated_t", "jump") == "error":
            raise ValueError(f"repeated t at keys {repeated}; set repeated_t to jump to allow a discontinuity")
        findings.append(core.finding("WARN", "discontinuity", f"keys {repeated} share a time: the value jumps there", keys=repeated))
    t0, t1 = keys[0]["t"], keys[-1]["t"]
    if times is None:
        f = fps or spec.get("fps") or 30
        n = int(round((t1 - t0) * f))
        times = [t0 + i / f for i in range(n + 1)]
    vals = [core.eval_track(keys, t) for t in times]
    lo, hi = min(k["v"] if not isinstance(k["v"], list) else min(k["v"]) for k in keys), max(k["v"] if not isinstance(k["v"], list) else max(k["v"]) for k in keys)
    flat = [v if not isinstance(v, list) else v[0] for v in vals]
    over = max(0.0, max(flat) - hi) if flat else 0.0
    under = max(0.0, lo - min(flat)) if flat else 0.0
    if over > 1e-9 or under > 1e-9:
        findings.append(core.finding("PASS", "overshoot", f"the eased track leaves the key value range by {max(over, under):.4g} (overshoot is allowed; check it against the frame or container)", over=over, under=under))
    slopes = [abs((b - a) / (t2 - t1_)) for a, b, t1_, t2 in zip(flat, flat[1:], times, times[1:]) if t2 > t1_]
    intervals = [{"from_key": i, "to_key": i + 1, "t0": keys[i]["t"], "t1": keys[i + 1]["t"], "ease": keys[i]["ease"]} for i in range(len(keys) - 1)]
    return {"tool": TOOL, "command": "eval", "status": core.overall(findings), "samples": [{"t": float(t), "v": v} for t, v in zip(times, vals)],
            "intervals": intervals, "peak_speed": max(slopes) if slopes else 0.0, "findings": findings}


# --------------------------------------------------------------------------- conform

def frames_to_timecode(frame, fps_num, fps_den, drop=False):
    """Frame count to timecode. Drop-frame (29.97 or 59.94) skips frame numbers, not frames, so the count stays exact."""
    frame = int(frame)
    nominal = int(round(fps_num / fps_den))
    if drop:
        if (fps_num, fps_den) not in ((30000, 1001), (60000, 1001)):
            raise ValueError("drop-frame applies only to 30000/1001 and 60000/1001")
        d = 2 if nominal == 30 else 4
        per_10 = nominal * 600 - d * 9
        per_min = nominal * 60 - d
        q, r = divmod(frame, per_10)
        if r > d:
            frame += d * 9 * q + d * ((r - d) // per_min)
        else:
            frame += d * 9 * q
    ff = frame % nominal
    ss = (frame // nominal) % 60
    mm = (frame // (nominal * 60)) % 60
    hh = frame // (nominal * 3600)
    return f"{hh:02d}:{mm:02d}:{ss:02d}{';' if drop else ':'}{ff:02d}"


def _clip_rows(clips, inclusive, name):
    out = {}
    for i, c in enumerate(clips):
        cid = str(c.get("id", i))
        if cid in out:
            raise ValueError(f"{name}: duplicate clip id {cid!r}")
        ri, ro = int(core.finite(c["record_in"], f"{name}[{i}].record_in")), int(core.finite(c["record_out"], f"{name}[{i}].record_out"))
        si, so = int(core.finite(c.get("source_in", 0), "source_in")), int(core.finite(c.get("source_out", c.get("source_in", 0) + (ro - ri + (1 if inclusive else 0))), "source_out"))
        if inclusive:
            ro, so = ro + 1, so + 1
        if ro <= ri:
            raise ValueError(f"{name}: clip {cid!r} has no length")
        out[cid] = {"id": cid, "record_in": ri, "record_out": ro, "source": c.get("source", ""), "source_in": si, "source_out": so}
    return out


def conform_report(spec):
    fps = spec.get("fps", 24)
    if isinstance(fps, list):
        num, den = int(fps[0]), int(fps[1])
    else:
        num, den = int(round(float(fps))), 1
        if abs(float(fps) - 23.976) < 1e-3:
            num, den = 24000, 1001
        elif abs(float(fps) - 29.97) < 1e-2:
            num, den = 30000, 1001
    drop = bool(spec.get("drop_frame", False))
    inclusive = spec.get("range", "exclusive") == "inclusive"
    old, new = _clip_rows(spec["old"], inclusive, "old"), _clip_rows(spec["new"], inclusive, "new")
    findings, ops = [], []
    tc = lambda f: frames_to_timecode(f, num, den, drop)
    for cid, o in old.items():
        n = new.get(cid)
        if n is None:
            ops.append({"clip": cid, "operation": "removed", "old": [tc(o["record_in"]), tc(o["record_out"])]})
            continue
        od, nd = o["record_out"] - o["record_in"], n["record_out"] - n["record_in"]
        osd, nsd = o["source_out"] - o["source_in"], n["source_out"] - n["source_in"]
        if o["source"] != n["source"]:
            op = "replacement"
        elif (o["record_in"], o["record_out"], o["source_in"], o["source_out"]) == (n["record_in"], n["record_out"], n["source_in"], n["source_out"]):
            op = "unchanged"
        elif od / osd != nd / nsd if osd and nsd else False:
            op = "retime"
        elif od == nd and o["source_in"] == n["source_in"]:
            op = "move"
        elif od == nd:
            op = "slip" if o["record_in"] == n["record_in"] else "move and slip"
        elif o["source_in"] == n["source_in"]:
            op = "trim tail"
        elif o["source_out"] == n["source_out"]:
            op = "trim head"
        else:
            op = "trim"
        row = {"clip": cid, "operation": op, "old": [tc(o["record_in"]), tc(o["record_out"])], "new": [tc(n["record_in"]), tc(n["record_out"])], "frame_delta_record_in": n["record_in"] - o["record_in"], "duration_old": od, "duration_new": nd}
        ops.append(row)
        if op == "retime":
            findings.append(core.finding("WARN", "retime", f"clip {cid!r} changed speed ({od}/{osd} to {nd}/{nsd} record frames per source frame); owned motion must be rescaled, not just moved", clip=cid))
        if op == "replacement":
            findings.append(core.finding("WARN", "replacement", f"clip {cid!r} now cuts a different source; owned graphics and cues may no longer match the picture", clip=cid))
    for cid, n in new.items():
        if cid not in old:
            ops.append({"clip": cid, "operation": "inserted", "new": [tc(n["record_in"]), tc(n["record_out"])]})
    migrated = []
    for cue in spec.get("cues", []):
        cid = str(cue["owner"])
        o, n = old.get(cid), new.get(cid)
        start = int(cue["offset"])
        length = int(cue.get("length", 1))
        row = {"cue": cue.get("id"), "owner": cid, "old_start": None, "new_start": None}
        if o is None:
            findings.append(core.finding("FAIL", "cue-owner-unknown", f"cue {cue.get('id')!r} names clip {cid!r}, which is not in the old cut", cue=cue.get("id")))
            continue
        row["old_start"] = tc(o["record_in"] + start)
        if n is None:
            row.update({"status": "lost", "reason": "its clip was removed"})
            findings.append(core.finding("FAIL", "cue-lost", f"cue {cue.get('id')!r} was owned by {cid!r}, which is gone in the new cut; reassign it or drop it", cue=cue.get("id")))
        elif o["source"] != n["source"]:
            row.update({"status": "needs-review", "reason": "the clip cuts a different source"})
        else:
            src_frame = o["source_in"] + start * (o["source_out"] - o["source_in"]) // max(1, o["record_out"] - o["record_in"])
            if not (n["source_in"] <= src_frame < n["source_out"]):
                row.update({"status": "lost", "reason": "the source frame it was tied to is outside the new clip"})
                findings.append(core.finding("FAIL", "cue-lost", f"cue {cue.get('id')!r} was tied to source frame {src_frame}, now outside {n['source_in']}..{n['source_out']}; a handle is missing or the cue must move", cue=cue.get("id")))
            else:
                new_off = (src_frame - n["source_in"]) * (n["record_out"] - n["record_in"]) // max(1, n["source_out"] - n["source_in"])
                new_start = n["record_in"] + new_off
                row.update({"status": "migrated", "new_start": tc(new_start), "new_start_frame": new_start, "frame_delta": new_start - (o["record_in"] + start)})
                if new_start + length > n["record_out"]:
                    row["status"] = "truncated"
                    findings.append(core.finding("WARN", "cue-truncated", f"cue {cue.get('id')!r} now runs {new_start + length - n['record_out']} frames past the end of its clip", cue=cue.get("id")))
        migrated.append(row)
    return {"tool": TOOL, "command": "conform", "status": core.overall(findings), "timebase": {"fps": f"{num}/{den}", "drop_frame": drop, "range": "inclusive" if inclusive else "exclusive"},
            "operations": ops, "cues": migrated, "findings": findings,
            "note": "Cues tied to a clip follow its source frame. Verify the turnover against the exact conformed cut: boundary frames, handles, burn-ins and colour and audio assumptions."}


# --------------------------------------------------------------------------- command line

def self_test():
    checks = {}
    ev = {"events": [{"id": "a", "start": 0, "end": 0.4, "purpose": "x"}, {"id": "b", "start": 0.3, "end": 0.8}, {"id": "c", "start": 1.0, "end": 1.4},
                     {"id": "n", "start": 0.0, "end": 2.0}], "max_concurrency": 2}
    r = sweep(ev)
    checks["peak concurrency counts the nested track"] = r["peak_concurrency"] == 3
    r_gap = sweep({"events": ev["events"][:3]})
    checks["dead time is the union gap, and a nesting track leaves none"] = (len(r_gap["gaps"]) == 1 and abs(r_gap["gaps"][0]["start"] - 0.8) < 1e-9 and abs(r_gap["gaps"][0]["end"] - 1.0) < 1e-9 and r["gaps"] == [])
    r2 = sweep({"events": [{"id": "a", "start": 0, "end": 1}, {"id": "b", "start": 1, "end": 2}]})
    checks["back-to-back events do not overlap (half-open)"] = r2["peak_concurrency"] == 1 and not r2["overlaps"]
    r3 = sweep({"events": [{"id": "a", "start": 0, "end": 1}, {"id": "b", "start": 1, "end": 2}]}, boundary="closed")
    checks["closed boundary counts the touch"] = r3["peak_concurrency"] == 2
    r4 = sweep({"events": [{"id": "p", "start": 0, "end": 0.2, "repeat": "infinite", "period": 0.5}]}, window=2.0)
    checks["infinite repeat expands inside the window"] = len(r4["items"]) == 4
    try:
        sweep({"events": [{"id": "p", "start": 0, "end": 0.2, "repeat": "infinite"}]})
        checks["infinite repeat without a window is refused"] = False
    except ValueError:
        checks["infinite repeat without a window is refused"] = True
    r5 = sweep({"events": [{"id": "a", "start": 0, "end": 2, "visible": [[0.5, 1.0]]}]}, respect_visibility=True)
    checks["visibility clips the event"] = abs(r5["items"][0]["start"] - 0.5) < 1e-9 and abs(r5["items"][0]["end"] - 1.0) < 1e-9
    g = groups_report({"events": [{"id": "1", "start": 0, "end": 0.5, "group": "A", "ease": "ease-out"}, {"id": "2", "start": 0.0, "end": 0.5, "group": "A", "ease": "ease-out"},
                                  {"id": "3", "start": 0.0, "end": 0.5, "group": "B", "ease": "ease-out"}, {"id": "4", "start": 0.4, "end": 0.9, "group": "C", "ease": "linear"}]})
    checks["groups that move alike are flagged as merging"] = any(f["code"] == "groups-merge" for f in g["findings"])
    g2 = groups_report({"events": [{"id": "1", "start": 0, "end": 0.5, "group": "A"}, {"id": "2", "start": 0.3, "end": 0.9, "group": "A", "ease": "ease"}]})
    checks["a split group is flagged"] = any(f["code"] == "group-not-coherent" for f in g2["findings"])
    al = allocate_report({"events": [{"id": "title", "start": 0.0, "end": 0.5, "weight": 1.0, "rank": 1, "visible_until": 3}, {"id": "bg", "start": 0.0, "end": 2.5, "weight": 0.5, "rank": 2, "visible_until": 3}],
                          "beats": [{"t": 1.5, "expect": "title"}]})
    checks["a long background move outranks a short title move"] = any(f["code"] in ("primary-not-leading", "beat-leader-differs") for f in al["findings"])
    rp = repeat_report({"units": [{"scale": 1, "interval": 1}, {"scale": 1, "interval": 1}, {"scale": 1, "interval": 1}, {"scale": 1.5, "interval": 2}]})
    checks["two dimensions changing at once is flagged"] = any(f["code"] == "several-dimensions-change" for f in rp["findings"])
    checks["a break after three repeats is accepted"] = not any(f["code"] == "break-before-rule" for f in rp["findings"])
    b = builds_report({"builds": [{"id": "axis", "advance": "click", "duration": 0.5, "shows": ["axis"]}, {"id": "label", "advance": "click", "duration": 0.4, "shows": ["label"], "narration_words": 2}, {"id": "bar", "advance": "after-previous", "shows": ["bar"]}],
                       "depends_on": {"label": ["axis"], "bar": ["axis"]}, "click_times": [2.0, 6.0]})
    checks["builds resolve click times and static states"] = abs(b["timeline"][1]["start"] - 6.0) < 1e-9 and b["static_states"][-1]["visible"] == ["axis", "bar", "label"]
    b2 = builds_report({"builds": [{"id": "label", "shows": ["label"]}], "depends_on": {"label": ["axis"]}})
    checks["a label before its target fails"] = b2["status"] == "FAIL"
    e = eval_report({"keys": [{"t": 0, "v": 0, "ease": "ease-in-out"}, {"t": 1, "v": 10, "ease": "linear"}, {"t": 2, "v": 10}]}, fps=10)
    checks["per-interval easing evaluates"] = abs(e["samples"][5]["v"] - 5.0) < 1e-6 and e["samples"][-1]["v"] == 10
    e2 = eval_report({"keys": [{"t": 0, "v": 0}, {"v": 5}, {"t": 2, "v": 10}], "missing_t": "even"}, times=[0, 1, 2])
    checks["undated keys are spread evenly"] = abs(e2["samples"][1]["v"] - 5.0) < 1e-9
    checks["timecode: non-drop 24 fps"] = frames_to_timecode(24 * 3600 + 25, 24, 1) == "01:00:01:01"
    checks["timecode: drop-frame 29.97 skips frame numbers at the minute, not at the tenth minute"] = (frames_to_timecode(1799, 30000, 1001, True) == "00:00:59;29" and frames_to_timecode(1800, 30000, 1001, True) == "00:01:00;02" and frames_to_timecode(17982, 30000, 1001, True) == "00:10:00;00")
    cs = conform_report({"fps": 24, "old": [{"id": "A", "record_in": 0, "record_out": 48, "source": "s1", "source_in": 100, "source_out": 148}, {"id": "B", "record_in": 48, "record_out": 96, "source": "s2", "source_in": 0, "source_out": 48},
                                            {"id": "C", "record_in": 96, "record_out": 120, "source": "s3", "source_in": 0, "source_out": 24}, {"id": "D", "record_in": 120, "record_out": 144, "source": "s4", "source_in": 10, "source_out": 34}],
                         "new": [{"id": "A", "record_in": 0, "record_out": 36, "source": "s1", "source_in": 112, "source_out": 148}, {"id": "B", "record_in": 36, "record_out": 84, "source": "s2", "source_in": 0, "source_out": 48},
                                 {"id": "D", "record_in": 84, "record_out": 108, "source": "s9", "source_in": 10, "source_out": 34}, {"id": "E", "record_in": 108, "record_out": 120, "source": "s5", "source_in": 0, "source_out": 12}],
                         "cues": [{"id": "lt1", "owner": "A", "offset": 30, "length": 10}, {"id": "lt2", "owner": "A", "offset": 4, "length": 10}, {"id": "lt3", "owner": "B", "offset": 8, "length": 12}, {"id": "lt4", "owner": "C", "offset": 2}]})
    ops = {o["clip"]: o["operation"] for o in cs["operations"]}
    cues = {c["cue"]: c for c in cs["cues"]}
    checks["conform: trim head, move, removed, replacement, inserted"] = (ops == {"A": "trim head", "B": "move", "C": "removed", "D": "replacement", "E": "inserted"})
    checks["conform: a cue follows its source frame after a head trim, one trimmed off is lost, one on a removed clip is lost"] = (cues["lt1"]["status"] == "migrated" and cues["lt1"]["new_start_frame"] == 18 and cues["lt2"]["status"] == "lost" and cues["lt3"]["new_start_frame"] == 44 and cues["lt4"]["status"] == "lost")
    rt = conform_report({"fps": 24, "old": [{"id": "A", "record_in": 0, "record_out": 48, "source": "s", "source_in": 0, "source_out": 48}], "new": [{"id": "A", "record_in": 0, "record_out": 96, "source": "s", "source_in": 0, "source_out": 48}]})
    checks["conform: slower playback is a retime"] = rt["operations"][0]["operation"] == "retime"
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="command")
    p = sub.add_parser("sweep", help="overlap sweep of events {id,start,end,group,purpose,repeat,period,gap,visible}")
    p.add_argument("--boundary", choices=["half-open", "closed"], default="half-open", help="half-open: end excluded, so touching events do not overlap")
    p.add_argument("--zero-duration", choices=["count-instant", "ignore", "fail"], default="count-instant")
    p.add_argument("--window", type=float, help="horizon in seconds for infinite repeats")
    p.add_argument("--respect-visibility", action="store_true", help="count an event only inside its visible windows")
    p = sub.add_parser("groups", help="synchrony cues per group")
    p.add_argument("--onset-tol", type=float, default=0.05)
    p.add_argument("--duration-tol", type=float, default=0.10)
    p.add_argument("--direction-tol", type=float, default=15.0)
    p.add_argument("--speed-tol", type=float, default=0.15)
    p = sub.add_parser("allocate", help="temporal priority, isolation, hold and beat leads")
    p.add_argument("--half-life", type=float, default=0.6, help="novelty half-life in seconds for beat leads")
    p = sub.add_parser("repeat", help="repeated-unit variation")
    p.add_argument("--max-dimensions", type=int, default=1)
    p.add_argument("--break-factor", type=float, default=3.0)
    p = sub.add_parser("builds", help="presenter builds resolved to times and static states")
    p.add_argument("--wpm", type=float, default=150.0)
    p.add_argument("--max-new", type=int, default=3, help="new elements allowed per click")
    p = sub.add_parser("conform", help="classify edit changes and migrate cues {fps, drop_frame, range, old, new, cues}")
    p = sub.add_parser("eval", help="sample a keyframe track with per-interval easing")
    p.add_argument("--fps", type=float)
    p.add_argument("--times", help="comma-separated times in seconds (overrides --fps)")
    for name, sp in sub.choices.items():
        sp.add_argument("input", help="JSON file")
        sp.add_argument("--output", help="also write the JSON report here")
        sp.add_argument("--force", action="store_true", help="replace --output if it exists")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.command:
            ap.error("choose sweep, groups, allocate, repeat, builds, conform, eval or --self-test")
        spec = core.load_json(a.input)
        if a.command == "sweep":
            rep = sweep(spec, a.boundary, a.zero_duration, a.window, a.respect_visibility)
        elif a.command == "groups":
            rep = groups_report(spec, a.onset_tol, a.duration_tol, a.direction_tol, a.speed_tol)
        elif a.command == "allocate":
            rep = allocate_report(spec, a.half_life)
        elif a.command == "repeat":
            rep = repeat_report(spec, a.max_dimensions, a.break_factor)
        elif a.command == "builds":
            rep = builds_report(spec, a.wpm, a.max_new)
        elif a.command == "conform":
            rep = conform_report(spec)
        else:
            times = [float(v) for v in a.times.split(",")] if a.times else None
            rep = eval_report(spec, a.fps, times)
        core.emit_json(rep, a.output, a.force, sources=[a.input])
        return core.exit_code(rep)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
