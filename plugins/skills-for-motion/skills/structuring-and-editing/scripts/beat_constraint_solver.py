#!/usr/bin/env python3
"""Solve a precedence-constrained editorial beat schedule with duration windows and emphasis holds, and
snap it to frames.

Each beat has an id and optional: after (ids it must follow), duration_ms (preferred length), min_ms (shortest
it can be), max_ms (longest it can be), earliest_ms and latest_ms (window for its start), hold_ms (a pause
after the beat that its dependants must wait out, for recognition or emphasis). A beat starts at the latest of
its predecessors' ends plus their holds and its own earliest_ms, and lasts max(min_ms, duration_ms).

--total-ms fits the whole schedule to a length: when it is too long, beats that declare a min_ms below their
duration_ms shrink in proportion to how much they can give, on the critical path only; when it is too short and
--stretch is given, beats with a max_ms grow the same way. A beat with no min_ms is rigid. If the target cannot
be met the report says by how much it misses. --fps rounds every start and end once to a frame, keeping
dependants after their predecessors. Exit 0 when solved, 1 when a latest_ms window or the total cannot be met,
2 for unusable input.
"""
from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

from _narrative_io import InputError, emit, finding, main_guard, parse_rate, snap, status_of
from _schema_check import require_valid


def _schedule(order, deps, beats, dur):
    start, end = {}, {}
    for x in order:
        b = beats[x]
        s = max([end[p] + float(beats[p].get("hold_ms", 0)) for p in deps[x]] + [float(b.get("earliest_ms", 0))])
        start[x], end[x] = s, s + dur[x]
    return start, end


def solve(d, fps=None, total_ms=None, stretch=False):
    require_valid(d, "beat-constraints.schema.json")
    beats = {b["id"]: dict(b) for b in d["beats"]}
    if len(beats) != len(d["beats"]):
        raise ValueError("beat ids repeat")
    deps = {k: set(v.get("after", [])) for k, v in beats.items()}
    unknown = {x for s in deps.values() for x in s if x not in beats}
    if unknown:
        raise ValueError(f"unknown dependencies: {sorted(unknown)}")
    order = []
    remaining = set(beats)
    while remaining:
        ready = sorted([x for x in remaining if deps[x].issubset(order)])
        if not ready:
            raise ValueError("dependency cycle")
        x = ready[0]
        order.append(x)
        remaining.remove(x)
    findings = []
    dur = {}
    for x in order:
        b = beats[x]
        dur[x] = max(float(b.get("min_ms", 0)), float(b.get("duration_ms", b.get("min_ms", 0))))
        if b.get("max_ms") is not None and dur[x] > float(b["max_ms"]):
            findings.append(finding("WARN", "above-max", f"{x}: asked for {dur[x]:g} ms but max_ms is {b['max_ms']:g}; clamped", "Raise max_ms or shorten the beat."))
            dur[x] = float(b["max_ms"])
    start, end = _schedule(order, deps, beats, dur)
    target = None if total_ms is None else float(total_ms)
    deficit = 0.0
    if target is not None:
        for _ in range(40):
            total = max(end.values(), default=0.0)
            if abs(total - target) < 1e-6:
                break
            if total > target:
                give = {x: max(0.0, dur[x] - float(beats[x]["min_ms"])) if beats[x].get("min_ms") is not None and float(beats[x]["min_ms"]) < dur[x] else 0.0 for x in order}
            elif stretch:
                give = {x: max(0.0, float(beats[x]["max_ms"]) - dur[x]) if beats[x].get("max_ms") is not None else 0.0 for x in order}
            else:
                break
            # critical beats: those whose end plus hold chain reaches the total
            crit = _critical(order, deps, beats, start, end, total)
            pool = sum(give[x] for x in crit)
            if pool <= 1e-9:
                break
            need = abs(total - target)
            f = min(1.0, need / pool)
            for x in crit:
                dur[x] += (-1 if total > target else 1) * give[x] * f
            start, end = _schedule(order, deps, beats, dur)
        total = max(end.values(), default=0.0)
        if total > target + 1e-6:
            deficit = total - target
            findings.append(finding("FAIL", "total-too-long", f"the schedule is {total:g} ms and cannot be fitted to {target:g} ms: every beat on the critical path is at its minimum",
                                    "Cut a beat, lower a min_ms, or relax the total.", deficit_ms=round(deficit, 3)))
        elif total < target - 1e-6 and stretch:
            findings.append(finding("WARN", "total-too-short", f"the schedule is {total:g} ms and cannot be stretched to {target:g} ms with the declared max_ms values", "Raise max_ms on beats that may grow, or add a hold."))
    rows = []
    for x in order:
        b = beats[x]
        latest = b.get("latest_ms")
        if latest is not None and start[x] > float(latest) + 1e-9:
            raise ValueError(f"{x}: cannot satisfy latest_ms")
        slack = None if latest is None else round(float(latest) - start[x], 6)
        row = {"id": x, "start_ms": start[x], "end_ms": end[x], "duration_ms": dur[x], "after": sorted(deps[x])}
        if b.get("hold_ms"):
            row["hold_ms"] = float(b["hold_ms"])
        if slack is not None:
            row["start_slack_ms"] = slack
        rows.append(row)
    result = {"order": order, "duration_ms": max(end.values(), default=0), "beats": rows}
    if fps is not None or d.get("fps") is not None:
        rate = parse_rate(fps if fps is not None else d["fps"])
        fr = {}
        for r in rows:
            sf, ef = snap(r["start_ms"] / 1000.0, rate), snap(r["end_ms"] / 1000.0, rate)
            if ef <= sf and r["duration_ms"] > 0:
                findings.append(finding("FAIL", "collapses-to-zero-frames", f"{r['id']}: {r['duration_ms']:g} ms is less than a frame at {rate} fps", "Lengthen the beat or merge it."))
            r["start_frame"], r["end_frame"], r["frames"] = sf, ef, ef - sf
            if r.get("hold_ms"):
                r["hold_frames"] = snap(r["hold_ms"] / 1000.0, rate)
            r["edge_error_ms"] = round(max(abs(sf / float(rate) * 1000 - r["start_ms"]), abs(ef / float(rate) * 1000 - r["end_ms"])), 3)
            fr[r["id"]] = r
        for r in rows:
            for p in r["after"]:
                if r["start_frame"] < fr[p]["end_frame"]:
                    findings.append(finding("FAIL", "frame-order", f"{r['id']} starts at frame {r['start_frame']}, before {p} ends at {fr[p]['end_frame']}", "Rounding broke the precedence; lengthen the predecessor's hold."))
        result["fps"] = str(rate)
        result["duration_frames"] = max((r["end_frame"] for r in rows), default=0)
    if findings:
        result["findings"] = findings
    result["status"] = status_of(findings)
    return result


def _critical(order, deps, beats, start, end, total):
    """Beats on a chain whose end (plus its hold) reaches the schedule's end."""
    crit = set()
    last = [x for x in order if abs(end[x] - total) < 1e-6]
    stack = list(last)
    while stack:
        x = stack.pop()
        if x in crit:
            continue
        crit.add(x)
        for p in deps[x]:
            if abs(end[p] + float(beats[p].get("hold_ms", 0)) - start[x]) < 1e-6:
                stack.append(p)
    return [x for x in order if x in crit]


def self_test():
    r = solve({"beats": [{"id": "a", "duration_ms": 100}, {"id": "b", "after": ["a"], "duration_ms": 50}]})
    assert r["beats"][1]["start_ms"] == 100 and r["duration_ms"] == 150
    h = solve({"beats": [{"id": "a", "duration_ms": 1000, "hold_ms": 400}, {"id": "b", "after": ["a"], "duration_ms": 500, "earliest_ms": 0}]})
    assert h["beats"][1]["start_ms"] == 1400, h
    t = solve({"beats": [{"id": "a", "duration_ms": 1000, "min_ms": 600}, {"id": "b", "after": ["a"], "duration_ms": 1000, "min_ms": 800}, {"id": "side", "duration_ms": 300}]}, total_ms=1800)
    assert abs(t["duration_ms"] - 1800) < 1e-6 and abs(sum(x["duration_ms"] for x in t["beats"] if x["id"] != "side") - 1800) < 1e-6, t
    assert [x["duration_ms"] for x in t["beats"] if x["id"] == "side"] == [300]
    miss = solve({"beats": [{"id": "a", "duration_ms": 1000, "min_ms": 900}, {"id": "b", "after": ["a"], "duration_ms": 1000, "min_ms": 900}]}, total_ms=1500)
    assert miss["status"] == "FAIL" and miss["findings"][0]["context"]["deficit_ms"] == 300.0, miss
    st = solve({"beats": [{"id": "a", "duration_ms": 500, "max_ms": 900}, {"id": "b", "after": ["a"], "duration_ms": 500, "max_ms": 700}]}, total_ms=1400, stretch=True)
    assert abs(st["duration_ms"] - 1400) < 1e-6
    f = solve({"fps": 24, "beats": [{"id": "a", "duration_ms": 1000}, {"id": "b", "after": ["a"], "duration_ms": 1000}, {"id": "c", "after": ["b"], "duration_ms": 1000}]})
    assert [x["frames"] for x in f["beats"]] == [24, 24, 24] and f["duration_frames"] == 72, f
    try:
        solve({"beats": [{"id": "a", "duration_ms": 100, "earliest_ms": 500, "latest_ms": 300}]})
        raise AssertionError("latest_ms violation must raise")
    except ValueError as exc:
        assert "latest_ms" in str(exc)
    try:
        solve({"beats": [{"id": "a", "after": ["b"]}, {"id": "b", "after": ["a"]}]})
        raise AssertionError("cycle must raise")
    except ValueError as exc:
        assert "cycle" in str(exc)
    print(json.dumps({"PASS": True, "checked": ["precedence", "hold", "compress to total on the critical path only", "deficit reported", "stretch", "frame snapping", "latest window", "cycle"]}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="beat-constraints JSON (assets/beat-constraints.schema.json)")
    ap.add_argument("--fps", help="snap starts and ends to frames at this rate (or set fps in the file)")
    ap.add_argument("--total-ms", type=float, help="fit the whole schedule to this length")
    ap.add_argument("--stretch", action="store_true", help="with --total-ms, also grow beats (up to max_ms) when the schedule is too short")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(lambda: (self_test(), 0)[1])
    if not a.input:
        ap.error("input is required unless --self-test is used")

    def run():
        data = json.loads(Path(a.input).read_text(encoding="utf-8-sig"))
        rep = solve(data, a.fps, a.total_ms, a.stretch)
        emit(rep, a.output, a.force, [a.input])
        return 1 if rep.get("status") == "FAIL" else 0

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
