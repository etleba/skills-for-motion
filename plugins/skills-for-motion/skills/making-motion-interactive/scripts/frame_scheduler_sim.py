#!/usr/bin/env python3
"""Simulate event-driven animation work against a frame budget: coalescing and queue policies, measured costs, vsync overruns, an adaptive quality governor and a concurrent-track sweep.

Events arrive with a cost (a number, or a kind whose measured samples are replayed). Each frame runs what fits in the budget left
after the fixed per-frame overhead, under the chosen policy. The report gives per-frame use, over-budget frames, dropped refreshes
(vsync model), latency from arrival to the start of processing and to presentation, the governor's levels and switches, and, for
authored tracks, the periods of simultaneous motion with their summed cost and which tracks to shed first.
"""
from __future__ import annotations

import heapq  # noqa: F401  (kept from the original module)
import math
import statistics
import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, percentile, run_self_test, worst
from _schema_check import require_valid

TOOL = "frame_scheduler_sim"
PURPOSE = __doc__.strip().splitlines()[0]
SCHEMA = "frame-scheduler-workload.schema.json"
EPILOG = """Input (assets/frame-scheduler-workload.schema.json): refresh_hz, policy (coalesce | latest | queue), tail_ms, overhead_ms,
model ("fixed-step" keeps one budget per frame; "vsync" lets an over-budget frame hold the next refreshes),
events [{"id", "at_ms", "cost_ms" or "kind", "key", "priority" (0 first), "scalable"}], costs {"kind": [measured ms...]}, cost_mode (p50 | p95 | max | sequence),
governor {"degrade_after": 3, "recover_after": 30, "levels": [{"name": "full", "cost_scale": 1}, ...]},
tracks [{"id", "start_ms", "end_ms", "cost_ms", "significance"}] for the concurrency sweep.
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


def _cost_table(d):
    mode = d.get("cost_mode", "p95")
    table = {}
    for kind, samples in (d.get("costs") or {}).items():
        xs = [num(v, f"costs.{kind}", minimum=0) for v in samples]
        if not xs:
            raise ValueError(f"costs.{kind} is empty")
        table[kind] = xs
    return mode, table


def _event_cost(e, mode, table, counters):
    if e.get("kind") is not None and e.get("cost_ms") is None:
        xs = table.get(e["kind"])
        if xs is None:
            raise ValueError(f"event {e.get('id')} names kind {e['kind']!r} with no measured costs")
        if mode == "sequence":
            i = counters.get(e["kind"], 0)
            counters[e["kind"]] = i + 1
            return xs[i % len(xs)]
        if mode == "max":
            return max(xs)
        return percentile(xs, 0.5 if mode == "p50" else 0.95)
    return float(e.get("cost_ms", 1))


def simulate(d):
    hz = float(d.get("refresh_hz", 60))
    budget = 1000 / hz
    overhead = num(d.get("overhead_ms", 0), "overhead_ms", minimum=0)
    avail = max(0.0, budget - overhead)
    policy = d.get("policy", "coalesce")
    model = d.get("model", "fixed-step")
    events = sorted(d["events"], key=lambda x: float(x["at_ms"]))
    mode, table = _cost_table(d)
    counters = {}
    gov = d.get("governor")
    levels = (gov or {}).get("levels") or [{"name": "full", "cost_scale": 1.0}]
    level, over_run, ok_run, switches, level_frames = 0, 0, 0, [], {}
    pending, ei, now = [], 0, 0.0
    end = max(float(e["at_ms"]) for e in events) + float(d.get("tail_ms", 500))
    frames, lat, lat_present, dropped, dropped_vsyncs, qmax = [], [], [], 0, 0, 0
    while now <= end or pending or ei < len(events):
        while ei < len(events) and float(events[ei]["at_ms"]) <= now + 1e-9:
            e = dict(events[ei])
            e["_arrival"] = float(e["at_ms"])
            e["_cost"] = _event_cost(e, mode, table, counters)
            ei += 1
            if policy == "coalesce":
                pending = [p for p in pending if p.get("key") != e.get("key") or e.get("key") is None]
            elif policy == "latest" and e.get("key") is not None:
                pending = [p for p in pending if p.get("key") != e.get("key")]
            pending.append(e)
        qmax = max(qmax, len(pending))
        scale = float(levels[level].get("cost_scale", 1.0))
        used, done, remain = 0.0, [], []
        ordered = sorted(pending, key=lambda p: (p.get("priority", 1), p["_arrival"]))
        for e in ordered:
            cost = e["_cost"] * (scale if (gov and e.get("scalable", True)) else 1.0)
            if cost > avail:
                if used == 0:  # cannot ever fit: run it alone and record the overrun instead of waiting forever
                    used = cost
                    done.append(e)
                else:
                    remain.append(e)
            elif used + cost <= avail:
                used += cost
                done.append(e)
            else:
                remain.append(e)
        held = max(1, int(math.ceil((used + overhead) / budget - 1e-9))) if model == "vsync" else 1
        over = used > avail or bool(remain)
        if over:
            dropped += 1
        dropped_vsyncs += held - 1
        for e in done:
            lat.append(max(0, now - e["_arrival"]))
            lat_present.append(max(0, now + held * budget - e["_arrival"]))
        level_frames[levels[level].get("name", str(level))] = level_frames.get(levels[level].get("name", str(level)), 0) + 1
        frames.append({"time_ms": round(now, 3), "used_ms": round(used, 3), "utilization": round(used / budget, 4), "completed": [e["id"] for e in done],
                       "queued": len(remain), "held_vsyncs": held, "level": levels[level].get("name", str(level))})
        pending = remain
        if gov:
            if used > avail:
                over_run, ok_run = over_run + 1, 0
                if over_run >= int(gov.get("degrade_after", 3)) and level < len(levels) - 1:
                    level, over_run = level + 1, 0
                    switches.append({"time_ms": round(now, 3), "to": levels[level].get("name", str(level))})
            else:
                over_run = 0
                if used <= 0.8 * avail:
                    ok_run += 1
                    if ok_run >= int(gov.get("recover_after", 30)) and level > 0:
                        level, ok_run = level - 1, 0
                        switches.append({"time_ms": round(now, 3), "to": levels[level].get("name", str(level))})
        now += held * budget
    out = {"refresh_hz": hz, "frame_budget_ms": budget, "script_budget_ms": avail, "policy": policy, "model": model, "frames": frames, "overbudget_frames": dropped,
           "dropped_vsyncs": dropped_vsyncs, "queue_max": qmax,
           "latency_ms": {"mean": statistics.fmean(lat) if lat else 0, "p95": sorted(lat)[int(.95 * (len(lat) - 1))] if lat else 0, "max": max(lat, default=0)},
           "latency_to_present_ms": {"mean": statistics.fmean(lat_present) if lat_present else 0, "p95": sorted(lat_present)[int(.95 * (len(lat_present) - 1))] if lat_present else 0,
                                     "max": max(lat_present, default=0)}}
    if gov:
        span_s = max(1e-9, end / 1000.0)
        out["governor"] = {"frames_at_level": level_frames, "switches": switches, "switches_per_second": len(switches) / span_s}
    return out


def sweep_tracks(d):
    """Periods of simultaneous motion by sweeping half-open [start, end) track intervals; sum cost and name what to shed first."""
    tracks = d.get("tracks") or []
    budget = (1000 / float(d.get("refresh_hz", 60))) - num(d.get("overhead_ms", 0), "overhead_ms", minimum=0)
    marks = []
    for i, t in enumerate(tracks):
        s, e = num(t.get("start_ms"), f"tracks[{i}].start_ms"), num(t.get("end_ms"), f"tracks[{i}].end_ms")
        if e < s:
            raise ValueError(f"tracks[{i}] ends before it starts")
        if e == s:
            continue  # a zero-length track never overlaps another under half-open intervals; list it as instantaneous if needed
        marks.append((s, 1, t))
        marks.append((e, 0, t))
    marks.sort(key=lambda m: (m[0], m[1]))  # ends before starts at one instant: touching tracks do not overlap
    active, segments, last = {}, [], None
    for time, is_start, t in marks:
        if last is not None and time > last and active:
            cost = sum(float(a.get("cost_ms", 0)) for a in active.values())
            seg = {"from_ms": last, "to_ms": time, "active": sorted(active), "count": len(active), "cost_ms": cost}
            if cost > budget:
                over = cost - budget
                shed, freed = [], 0.0
                for a in sorted(active.values(), key=lambda a: float(a.get("significance", 1))):
                    if freed >= over:
                        break
                    shed.append(a["id"])
                    freed += float(a.get("cost_ms", 0))
                seg["over_budget_by_ms"] = over
                seg["shed_first"] = shed
            segments.append(seg)
        if is_start:
            active[t["id"]] = t
        else:
            active.pop(t["id"], None)
        last = time
    return {"segments": segments, "peak_count": max((s["count"] for s in segments), default=0), "peak_cost_ms": max((s["cost_ms"] for s in segments), default=0.0),
            "over_budget_segments": [s for s in segments if "shed_first" in s]}


def run(d):
    findings = []
    out = {"tool": TOOL}
    if d.get("events"):
        sim = simulate(d)
        out.update(sim)
        n = len(sim["frames"])
        if sim["overbudget_frames"] / max(1, n) > 0.05:
            findings.append(finding("WARN", "over-budget-frames", f"{sim['overbudget_frames']} of {n} frames ran over the budget or left work queued; reduce per-event cost, coalesce repeated events or lower the quality level", count=sim["overbudget_frames"]))
        if sim["dropped_vsyncs"]:
            findings.append(finding("WARN", "dropped-vsyncs", f"{sim['dropped_vsyncs']} refreshes were missed because a frame ran long", count=sim["dropped_vsyncs"]))
        if d.get("latency_limit_ms") is not None and sim["latency_to_present_ms"]["p95"] > num(d["latency_limit_ms"], "latency_limit_ms"):
            findings.append(finding("WARN", "latency-limit", "p95 arrival-to-presentation latency exceeds the limit", p95=sim["latency_to_present_ms"]["p95"]))
        if "governor" in sim and sim["governor"]["switches_per_second"] > 1.0:
            findings.append(finding("WARN", "governor-flapping", "the quality level changes more than once a second; degrade fast, recover slowly, and add a margin before recovering"))
    if d.get("tracks"):
        sw = sweep_tracks(d)
        out["concurrency"] = sw
        if sw["over_budget_segments"]:
            findings.append(finding("WARN", "concurrent-motion-over-budget", f"{len(sw['over_budget_segments'])} periods of simultaneous motion exceed the frame budget; shed the lowest-significance tracks first or move their starts apart",
                                    first=sw["over_budget_segments"][0]))
    if len(out) == 1:
        raise ValueError("provide events and/or tracks")
    out["status"] = worst(findings)
    out["findings"] = findings
    return out


def _self_test():
    checks = []
    r = simulate({"events": [{"id": "a", "at_ms": 0, "cost_ms": 5}, {"id": "b", "at_ms": 0, "cost_ms": 20}], "tail_ms": 20})
    checks.append(("original fixture: the 20 ms event cannot fit, runs alone and later events wait", r["latency_ms"]["max"] > 0 and r["overbudget_frames"] >= 1, r["latency_ms"]))
    burst = {"refresh_hz": 60, "policy": "coalesce", "tail_ms": 100, "events": [{"id": f"m{i}", "at_ms": i * 2.0, "cost_ms": 6, "key": "pointer"} for i in range(40)]}
    rc = simulate(burst)
    rq = simulate(dict(burst, policy="queue"))
    checks.append(("coalescing a pointer burst finishes sooner than queueing it", rc["latency_ms"]["max"] < rq["latency_ms"]["max"], (rc["latency_ms"]["max"], rq["latency_ms"]["max"])))
    ov = simulate({"refresh_hz": 60, "overhead_ms": 6, "events": [{"id": "x", "at_ms": 0, "cost_ms": 12}, {"id": "y", "at_ms": 0, "cost_ms": 12}], "tail_ms": 50})
    checks.append(("per-frame overhead shrinks the script budget so only one 12 ms event fits", ov["script_budget_ms"] < 11 and ov["frames"][0]["completed"] == ["x"], ov["script_budget_ms"]))
    vs = simulate({"refresh_hz": 60, "model": "vsync", "events": [{"id": "big", "at_ms": 0, "cost_ms": 40}], "tail_ms": 100})
    checks.append(("a 40 ms frame holds three refreshes (two dropped) in the vsync model", vs["dropped_vsyncs"] == 2 and vs["frames"][0]["held_vsyncs"] == 3, vs["dropped_vsyncs"]))
    meas = simulate({"refresh_hz": 60, "cost_mode": "p95", "costs": {"layout": [4, 5, 6, 7, 30]}, "events": [{"id": "e", "at_ms": 0, "kind": "layout"}], "tail_ms": 40})
    checks.append(("a measured kind is costed at its p95", abs(meas["frames"][0]["used_ms"] - percentile([4, 5, 6, 7, 30], .95)) < 1e-6, meas["frames"][0]["used_ms"]))
    gv = simulate({"refresh_hz": 60, "tail_ms": 1000, "governor": {"degrade_after": 2, "recover_after": 10, "levels": [{"name": "full", "cost_scale": 1}, {"name": "reduced", "cost_scale": 0.4}]},
                   "events": [{"id": f"e{i}", "at_ms": i * 16.7, "cost_ms": 25, "key": None} for i in range(30)]})
    checks.append(("the governor degrades after repeated overruns", any(s["to"] == "reduced" for s in gv["governor"]["switches"]), gv["governor"]))
    tr = sweep_tracks({"refresh_hz": 60, "tracks": [{"id": "a", "start_ms": 0, "end_ms": 300, "cost_ms": 10, "significance": 3}, {"id": "b", "start_ms": 100, "end_ms": 400, "cost_ms": 8, "significance": 1},
                                                    {"id": "c", "start_ms": 300, "end_ms": 500, "cost_ms": 4, "significance": 2}]})
    segs = tr["segments"]
    checks.append(("a track ending where another starts does not overlap it", all(not ({"a", "c"} <= set(s["active"])) for s in segs), [s["active"] for s in segs]))
    checks.append(("the overlap of a and b is over budget and sheds the low-significance track b first", any(s["active"] == ["a", "b"] and s.get("shed_first", [""])[0] == "b" for s in segs), tr["over_budget_segments"][:1]))
    try:
        require_valid({"events": [{"id": "a"}]}, SCHEMA)
        bad = False
    except ValueError:
        bad = True
    checks.append(("27 Oct input check still rejects an event with no at_ms", bad, ""))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    spec = load_json(path)
    require_valid(spec, SCHEMA)
    out = run(spec)
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
