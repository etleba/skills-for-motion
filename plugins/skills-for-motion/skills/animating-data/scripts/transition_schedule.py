#!/usr/bin/env python3
"""Build or check the timing of a staged data transition.

A stage is one kind of change (exits, an axis rescale, value updates, a reorder, entrances). Each
stage may depend on others. A dependency is satisfied only when the dependant starts at or after
the dependency's end plus its hold, plus the declared lag:

    start(dependant) >= end(dependency) + hold_after(dependency) + lag(dependant)

A negative lag declares a deliberate overlap of that many seconds. Nothing else may overlap a stage
it depends on.

  build      compute the earliest schedule from durations, dependencies, lags and holds; cap a
             per-item stagger at max_spread; optionally scale every time to --fit-total seconds.
  check      take authored start/end times and FAIL every dependant that starts before what it
             depends on has finished; also cycles, unknown or duplicate ids, negative durations.
  self-test  run the built-in fixtures.

Both report the critical path, the total, every span with the stages active in it, gaps,
overlaps, peak concurrency against an optional max_concurrency budget, and the pause segments
that stages marked pause_after create for viewer-controlled stepping.

Input JSON (assets/transition-schedule.schema.json):
  {"stages": [{"id": "rescale", "duration": 0.6, "depends_on": ["exit"], "lag": 0,
               "hold_after": 0.2, "pause_after": false,
               "items": {"count": 12, "item_duration": 0.4, "per_item_delay": 0.05, "max_spread": 0.3},
               "start": 0.3, "end": 0.9}],
   "max_concurrency": 2}
start/end are required by check and ignored by build.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _data_io import emit_json, finding, finite, load_json, overall, run_cli  # noqa: E402
from _schema_check import require_valid  # noqa: E402

EPS = 1e-9


def _stages(spec, findings):
    raw = spec.get("stages")
    if not isinstance(raw, list) or not raw:
        raise ValueError("stages must be a non-empty array")
    stages, seen = [], set()
    for index, item in enumerate(raw):
        sid = str(item["id"])
        if sid in seen:
            findings.append(finding("FAIL", "duplicate-id", f"stage id {sid!r} is used twice; ids must be unique",
                                    index=index))
            continue
        seen.add(sid)
        deps = item.get("depends_on", [])
        if isinstance(deps, str) or not isinstance(deps, list):
            raise ValueError(f"stages[{index}].depends_on must be an array of ids, not {type(deps).__name__}")
        stage = {"id": sid, "depends_on": [str(d) for d in deps],
                 "lag": finite(item.get("lag", 0.0), f"{sid}.lag"),
                 "hold_after": finite(item.get("hold_after", 0.0), f"{sid}.hold_after", minimum=0),
                 "pause_after": bool(item.get("pause_after", False)),
                 "purpose": str(item.get("purpose", "")),
                 "operation": str(item.get("operation", ""))}
        duration = item.get("duration")
        items = item.get("items")
        if items:
            count = int(finite(items["count"], f"{sid}.items.count", minimum=1))
            delay = finite(items.get("per_item_delay", 0.0), f"{sid}.items.per_item_delay", minimum=0)
            spread = delay * (count - 1)
            cap = items.get("max_spread")
            capped = False
            if cap is not None and count > 1 and spread > finite(cap, f"{sid}.items.max_spread", minimum=0) + EPS:
                spread, delay, capped = float(cap), float(cap) / (count - 1), True
            if "item_duration" in items:
                item_duration = finite(items["item_duration"], f"{sid}.items.item_duration", minimum=0)
            elif duration is not None:
                item_duration = max(0.0, finite(duration, f"{sid}.duration") - spread)
            else:
                raise ValueError(f"{sid}: items need item_duration, or the stage needs a duration")
            stage["items"] = {"count": count, "per_item_delay": round(delay, 9), "spread": round(spread, 9),
                              "item_duration": item_duration, "capped": capped}
            duration = item_duration + spread
            if capped:
                findings.append(finding("WARN", "stagger-capped",
                                        f"{sid}: {count} items at the requested delay would spread over "
                                        f"{items.get('per_item_delay', 0) * (count - 1):.3f} s; the per-item delay "
                                        f"was reduced to {delay:.4f} s to keep the spread at {spread:.3f} s"))
        if duration is None:
            if "start" in item and "end" in item:
                duration = finite(item["end"], f"{sid}.end") - finite(item["start"], f"{sid}.start")
            else:
                raise ValueError(f"{sid}: give a duration (or start and end)")
        stage["duration"] = finite(duration, f"{sid}.duration")
        if stage["duration"] < 0:
            findings.append(finding("FAIL", "negative-duration", f"{sid} has a negative duration"))
        for key in ("start", "end"):
            if key in item:
                stage[key] = finite(item[key], f"{sid}.{key}")
        stages.append(stage)
    return stages


def _order(stages, findings):
    """Kahn topological order; reports unknown ids, self-dependencies and cycles without recursion."""
    ids = {s["id"] for s in stages}
    for s in stages:
        if s["id"] in s["depends_on"]:
            findings.append(finding("FAIL", "self-dependency", f"{s['id']} depends on itself"))
        unknown = sorted(set(s["depends_on"]) - ids)
        if unknown:
            findings.append(finding("FAIL", "unknown-dependency",
                                    f"{s['id']} depends on stages that do not exist: {unknown}", stage=s["id"]))
    deps = {s["id"]: [d for d in s["depends_on"] if d in ids and d != s["id"]] for s in stages}
    indegree = {sid: len(d) for sid, d in deps.items()}
    children = {sid: [] for sid in deps}
    for sid, ds in deps.items():
        for d in ds:
            children[d].append(sid)
    queue = [s["id"] for s in stages if indegree[s["id"]] == 0]
    order = []
    while queue:
        sid = queue.pop(0)
        order.append(sid)
        for child in children[sid]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if len(order) < len(stages):
        stuck = sorted(sid for sid in deps if sid not in order)
        findings.append(finding("FAIL", "cycle", f"these stages depend on each other in a cycle: {stuck}",
                                stages=stuck))
    return order, deps


def _sweep(stages):
    """Spans between consecutive event times with the stages active in each, gaps and overlaps."""
    timed = sorted((s for s in stages if s["end"] > s["start"] + EPS), key=lambda s: (s["start"], s["end"], s["id"]))
    points = sorted({s["start"] for s in timed} | {s["end"] for s in timed})
    spans, peak = [], 0
    for a, b in zip(points, points[1:]):
        mid = (a + b) / 2
        active = [s["id"] for s in timed if s["start"] <= mid < s["end"]]
        peak = max(peak, len(active))
        if active:
            spans.append({"start": round(a, 6), "end": round(b, 6), "active": active, "count": len(active)})
    gaps, overlaps = [], []
    for left, right in zip(spans, spans[1:]):
        if right["start"] - left["end"] > EPS:
            gaps.append({"start": left["end"], "end": right["start"], "duration": round(right["start"] - left["end"], 6)})
    for i, a in enumerate(timed):
        for b in timed[i + 1:]:
            shared = min(a["end"], b["end"]) - max(a["start"], b["start"])
            if shared > EPS:
                overlaps.append({"a": a["id"], "b": b["id"], "duration": round(shared, 6)})
    instants = [s["id"] for s in stages if abs(s["end"] - s["start"]) <= EPS]
    return spans, peak, gaps, overlaps, instants


def _report(stages, order, deps, findings, spec, mode):
    by_id = {s["id"]: s for s in stages}
    # dependency check: every dependant starts after what it depends on is finished and held
    for sid in order:
        s = by_id[sid]
        for d in deps[sid]:
            dep = by_id[d]
            ready = dep["end"] + dep["hold_after"] + s["lag"]
            if s["start"] < ready - 1e-6:
                findings.append(finding(
                    "FAIL", "starts-before-dependency-ends",
                    f"{sid} starts at {s['start']:.3f} s but depends on {d}, which ends at {dep['end']:.3f} s"
                    + (f" and holds {dep['hold_after']:.3f} s" if dep["hold_after"] else "")
                    + (f" with a declared lag of {s['lag']:.3f} s" if s["lag"] else "")
                    + f"; start it at {ready:.3f} s or declare the overlap as a negative lag",
                    stage=sid, dependency=d, start=s["start"], ready=round(ready, 6)))
            if s["lag"] < -dep["duration"] - EPS:
                findings.append(finding("WARN", "lag-before-dependency-start",
                                        f"{sid}'s lag lets it start before {d} has even begun"))
        if abs(s["end"] - s["start"] - s["duration"]) > 1e-6 and mode == "check":
            findings.append(finding("WARN", "duration-mismatch",
                                    f"{sid}: end - start is {s['end'] - s['start']:.3f} s but the duration says "
                                    f"{s['duration']:.3f} s"))
    spans, peak, gaps, overlaps, instants = _sweep(stages)
    limit = spec.get("max_concurrency")
    if limit is not None and peak > int(limit):
        busiest = max(spans, key=lambda r: r["count"])
        findings.append(finding("WARN", "concurrency-budget",
                                f"{peak} stages change at once ({', '.join(busiest['active'])} at "
                                f"{busiest['start']:.2f} s); the budget is {int(limit)}. Stage them apart or "
                                f"merge changes the viewer reads as one", peak=peak, limit=int(limit)))
    total = max((s["end"] + s["hold_after"] for s in stages), default=0.0)
    origin = min((s["start"] for s in stages), default=0.0)
    # critical path: walk back from the last-ready stage through the dependency that set each start
    path = []
    if stages and not any(f["code"] == "cycle" for f in findings):
        current = max(order, key=lambda sid: (round(by_id[sid]["end"] + by_id[sid]["hold_after"], 9), order.index(sid)))
        while current:
            path.append(current)
            s = by_id[current]
            binding = [d for d in deps[current]
                       if abs(by_id[d]["end"] + by_id[d]["hold_after"] + s["lag"] - s["start"]) <= 1e-6]
            current = binding[0] if binding else None
        path.reverse()
    segments, seg_start, current_stages = [], origin, []
    for s in sorted(stages, key=lambda r: (r["start"], r["id"])):
        current_stages.append(s["id"])
        if s["pause_after"]:
            boundary = s["end"] + s["hold_after"]
            segments.append({"index": len(segments), "start": round(seg_start, 6), "end": round(boundary, 6),
                             "stages": current_stages})
            seg_start, current_stages = boundary, []
    if current_stages or not segments:
        segments.append({"index": len(segments), "start": round(seg_start, 6), "end": round(total, 6),
                         "stages": current_stages})
    rows = []
    for sid in order + [s["id"] for s in stages if s["id"] not in order]:
        s = by_id[sid]
        row = {k: s[k] for k in ("id", "operation", "purpose", "depends_on", "lag", "hold_after", "pause_after")}
        row.update({"start": round(s["start"], 6), "end": round(s["end"], 6), "duration": round(s["duration"], 6)})
        if "items" in s:
            row["items"] = s["items"]
        rows.append(row)
    return {"tool": "transition_schedule", "mode": mode, "status": overall(findings), "stages": rows,
            "total": round(total - origin, 6), "start": round(origin, 6), "critical_path": path,
            "peak_concurrency": peak, "spans": spans, "gaps": gaps, "overlaps": overlaps,
            "instant_stages": instants, "segments": segments, "findings": findings}


def build_schedule(spec):
    findings = []
    stages = _stages(spec, findings)
    order, deps = _order(stages, findings)
    by_id = {s["id"]: s for s in stages}
    for sid in order:
        s = by_id[sid]
        ready = [by_id[d]["end"] + by_id[d]["hold_after"] + s["lag"] for d in deps[sid]]
        s["start"] = max(ready + [finite(spec.get("origin", 0.0), "origin")])
        if s["start"] < 0:
            s["start"] = 0.0
        s["end"] = s["start"] + max(s["duration"], 0.0)
    for s in stages:
        s.setdefault("start", 0.0)
        s.setdefault("end", s["start"] + max(s["duration"], 0.0))
    fit = spec.get("fit_total")
    if fit is not None and not any(f["status"] == "FAIL" for f in findings):
        fit = finite(fit, "fit_total", minimum=0)
        total = max(s["end"] + s["hold_after"] for s in stages) - min(s["start"] for s in stages)
        if total > EPS:
            k = fit / total
            for s in stages:
                for key in ("start", "end", "duration", "lag", "hold_after"):
                    s[key] *= k
                if "items" in s:
                    for key in ("per_item_delay", "spread", "item_duration"):
                        s["items"][key] = round(s["items"][key] * k, 9)
            findings.append(finding("PASS", "fitted", f"every time was scaled by {k:.4f} to fit {fit:.3f} s",
                                    factor=round(k, 6)))
    return _report(stages, order, deps, findings, spec, "build")


def check_schedule(spec):
    findings = []
    stages = _stages(spec, findings)
    for s in stages:
        if "start" not in s:
            raise ValueError(f"{s['id']}: check needs authored start (and end or duration) for every stage")
        s.setdefault("end", s["start"] + s["duration"])
    order, deps = _order(stages, findings)
    return _report(stages, order, deps, findings, spec, "check")


def _self_test():
    # 1. the defect the old lint missed: acyclic, positive durations, but values start before the rescale ends
    bad = {"stages": [{"id": "rescale", "duration": 0.6, "start": 0.0, "end": 0.6},
                      {"id": "values", "depends_on": ["rescale"], "duration": 0.6, "start": 0.3, "end": 0.9}]}
    r = check_schedule(bad)
    assert r["status"] == "FAIL" and any(f["code"] == "starts-before-dependency-ends" for f in r["findings"])
    # 2. a declared overlap is accepted
    ok = {"stages": [{"id": "rescale", "duration": 0.6, "start": 0.0, "end": 0.6},
                     {"id": "values", "depends_on": ["rescale"], "lag": -0.3, "duration": 0.6, "start": 0.3, "end": 0.9}]}
    assert check_schedule(ok)["status"] == "PASS"
    # 3. holds count: a dependant may not start during its dependency's hold
    hold = {"stages": [{"id": "values", "duration": 0.5, "hold_after": 0.4, "start": 0, "end": 0.5},
                       {"id": "reorder", "depends_on": ["values"], "duration": 0.5, "start": 0.6, "end": 1.1}]}
    assert check_schedule(hold)["status"] == "FAIL"
    # 4. build: diamond with a lag, a hold and a capped stagger
    spec = {"stages": [{"id": "exit", "duration": 0.3},
                       {"id": "rescale", "depends_on": ["exit"], "duration": 0.6, "hold_after": 0.2},
                       {"id": "values", "depends_on": ["rescale"], "items": {"count": 21, "item_duration": 0.5,
                                                                              "per_item_delay": 0.05, "max_spread": 0.4}},
                       {"id": "enter", "depends_on": ["exit"], "duration": 0.4, "lag": 0.1},
                       {"id": "settle", "depends_on": ["values", "enter"], "duration": 0.0, "pause_after": True}],
            "max_concurrency": 1}
    b = build_schedule(spec)
    times = {s["id"]: (s["start"], s["end"]) for s in b["stages"]}
    assert times["rescale"] == (0.3, 0.9) and abs(times["values"][0] - 1.1) < 1e-9
    assert abs(times["values"][1] - 2.0) < 1e-9, times  # 0.5 + capped 0.4 spread
    assert abs(times["enter"][0] - 0.4) < 1e-9 and b["critical_path"] == ["exit", "rescale", "values", "settle"]
    assert any(f["code"] == "stagger-capped" for f in b["findings"])
    assert any(f["code"] == "concurrency-budget" for f in b["findings"]) and b["peak_concurrency"] == 2
    assert check_schedule({**spec, "stages": [{**s, "start": times[s["id"]][0], "end": times[s["id"]][1]}
                                              for s in spec["stages"]]})["status"] in ("PASS", "WARN")
    # 5. fit to a total keeps every relationship
    f = build_schedule({**spec, "fit_total": 4.0})
    assert abs(f["total"] - 4.0) < 1e-6
    assert all(not x["code"].startswith("starts-before") for x in check_schedule(
        {"stages": [{**s, "start": s["start"], "end": s["end"]} for s in f["stages"]]})["findings"])
    # 6. structural errors: cycle, unknown, duplicate, string depends_on
    cyc = check_schedule({"stages": [{"id": "a", "depends_on": ["b"], "duration": 1, "start": 0},
                                     {"id": "b", "depends_on": ["a"], "duration": 1, "start": 1},
                                     {"id": "b", "duration": 1, "start": 2},
                                     {"id": "c", "depends_on": ["zz"], "duration": 1, "start": 0}]})
    codes = {x["code"] for x in cyc["findings"]}
    assert {"cycle", "duplicate-id", "unknown-dependency"} <= codes, codes
    try:
        build_schedule({"stages": [{"id": "a", "duration": 1, "depends_on": "bc"}]})
        raise AssertionError("a string depends_on must be rejected")
    except ValueError:
        pass
    # 7. a cut is an instant stage, not an error
    cut = build_schedule({"stages": [{"id": "cut", "duration": 0}, {"id": "hold", "depends_on": ["cut"], "duration": 1}]})
    assert cut["instant_stages"] == ["cut"] and cut["status"] == "PASS"
    return {"tool": "transition_schedule", "status": "PASS",
            "checked": ["finish-before-start", "declared overlap", "holds", "build diamond", "stagger cap",
                        "concurrency budget", "fit total", "cycle/unknown/duplicate", "string depends_on", "instant cut"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "check"):
        p = sub.add_parser(name, help=f"{name} a schedule from a JSON spec")
        p.add_argument("spec", help="schedule JSON")
        p.add_argument("--fit-total", type=float, help="build only: scale every time so the total is this many seconds")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace an existing --output")
    sub.add_parser("self-test", help="run the built-in fixtures")
    args = parser.parse_args()
    if args.command == "self-test":
        emit_json(_self_test())
        return 0
    spec = load_json(args.spec)
    require_valid(spec, "transition-schedule.schema.json")
    if args.command == "build":
        if args.fit_total is not None:
            spec["fit_total"] = args.fit_total
        report = build_schedule(spec)
    else:
        report = check_schedule(spec)
    emit_json(report, args.output, args.force, sources=[args.spec])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    run_cli(main)
