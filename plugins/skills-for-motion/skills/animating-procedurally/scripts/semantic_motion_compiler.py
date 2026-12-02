#!/usr/bin/env python3
"""Compile semantic motion relations into a timed plan: who starts when, the chain that sets the total
length, deadlines missed and how many events overlap.

Input (assets/semantic-motion-graph.schema.json): nodes with id, duration_ms, an optional earliest start_ms
and must_end_by_ms; edges from -> to with a relation and delay_ms.

Relations and what they anchor:
  after, emit_after, impact_after   the target starts when the source ends, plus delay. emit_after is a
                                     release (particles leave as the source finishes); impact_after is contact
                                     (a delay over 34 ms, about 2 frames at 60 fps, reads as a miss and is flagged).
  follow_after                       the target starts when the source starts, plus delay: overlapping
                                     follow-through that begins while the source still moves.
  with                               the target starts with the source, plus delay (a shared onset).
A node's start is the latest of its constraints; an edge's delay may be negative only for follow_after and
with (an anticipation that leads its driver is not expressible as a start-anchor and is refused).

Usage:
  semantic_motion_compiler.py graph.json [--output plan.json] [--force]
  semantic_motion_compiler.py --self-test
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import emit_json, finding, load_json, overall  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "semantic_motion_compiler"
END_ANCHORED = {"after", "emit_after", "impact_after"}
START_ANCHORED = {"follow_after", "with"}


def compile_graph(d):
    nodes = {n["id"]: n for n in d["nodes"]}
    if len(nodes) != len(d["nodes"]):
        raise ValueError("node ids must be unique")
    deps = {n: [] for n in nodes}
    findings = []
    for e in d.get("edges", []):
        a, b = e["from"], e["to"]
        if a not in nodes or b not in nodes:
            raise ValueError(f"unknown node in {e}")
        rel = e.get("relation", "after")
        delay = float(e.get("delay_ms", 0))
        if rel in END_ANCHORED and delay < 0:
            raise ValueError(f"{a} -> {b}: a negative delay on {rel} would start before its cause ends; "
                             "use follow_after or with")
        if rel == "impact_after" and delay > 34:
            findings.append(finding("WARN", "late-impact", f"{b} lands {delay:.0f} ms after {a} ends; contact that "
                                    "late reads as a miss", edge=[a, b]))
        deps[b].append((a, rel, delay))
    order, rem = [], set(nodes)
    while rem:
        ready = sorted(n for n in rem if all(p in order for p, _, _ in deps[n]))
        if not ready:
            raise ValueError("cyclic semantic motion graph")
        order.append(ready[0])
        rem.remove(ready[0])
    start, end, driver = {}, {}, {}
    plan = []
    for n in order:
        candidates = [(float(nodes[n].get("start_ms", 0)), None)]
        for p, rel, delay in deps[n]:
            anchor = end[p] if rel in END_ANCHORED else start[p]
            candidates.append((anchor + delay, p))
        start[n], driver[n] = max(candidates, key=lambda c: c[0])
        end[n] = start[n] + float(nodes[n].get("duration_ms", 0))
        row = {"id": n, "start_ms": start[n], "end_ms": end[n], "kind": nodes[n].get("kind", "motion"),
               "depends_on": sorted(p for p, _, _ in deps[n]), "set_by": driver[n]}
        plan.append(row)
        limit = nodes[n].get("must_end_by_ms")
        if limit is not None and end[n] > float(limit):
            findings.append(finding("FAIL", "deadline-missed", f"{n} ends at {end[n]:.0f} ms, after its "
                                    f"{float(limit):.0f} ms limit; shorten the chain that sets its start",
                                    node=n, chain=None))
    last = max(order, key=lambda n: end[n])
    chain, cur = [], last
    while cur is not None:
        chain.append(cur)
        cur = driver[cur]
    for f in findings:
        if f["code"] == "deadline-missed":
            c, cur = [], f["details"]["node"]
            while cur is not None:
                c.append(cur)
                cur = driver[cur]
            f["details"]["chain"] = list(reversed(c))
    events = sorted([(start[n], 1) for n in order] + [(end[n], -1) for n in order], key=lambda r: (r[0], r[1]))
    active = peak = 0
    peak_at = 0.0
    for t, delta in events:
        active += delta
        if active > peak:
            peak, peak_at = active, t
    return {"tool": TOOL, "contract": "motion.semantic-plan/v1", "order": order,
            "duration_ms": max(end.values(), default=0), "plan": plan, "critical_chain": list(reversed(chain)),
            "peak_overlap": peak, "peak_overlap_at_ms": peak_at, "findings": findings, "status": overall(findings)}


def checked_input(spec):
    try:
        require_valid(spec, "semantic-motion-graph.schema.json")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
    return spec


def self_test():
    r = compile_graph({"nodes": [{"id": "hit", "duration_ms": 20}, {"id": "spark", "duration_ms": 40}],
                       "edges": [{"from": "hit", "to": "spark", "relation": "emit_after", "delay_ms": 5}]})
    assert r["plan"][1]["start_ms"] == 25
    g = compile_graph({"nodes": [{"id": "arm", "duration_ms": 300}, {"id": "sleeve", "duration_ms": 360},
                                 {"id": "ball", "duration_ms": 400}, {"id": "dust", "duration_ms": 200, "must_end_by_ms": 700}],
                       "edges": [{"from": "arm", "to": "sleeve", "relation": "follow_after", "delay_ms": 60},
                                 {"from": "arm", "to": "ball", "relation": "emit_after"},
                                 {"from": "ball", "to": "dust", "relation": "impact_after", "delay_ms": 50}]})
    rows = {p["id"]: p for p in g["plan"]}
    assert rows["sleeve"]["start_ms"] == 60 and rows["ball"]["start_ms"] == 300 and rows["dust"]["start_ms"] == 750
    assert g["critical_chain"] == ["arm", "ball", "dust"] and g["status"] == "FAIL"
    assert {f["code"] for f in g["findings"]} == {"late-impact", "deadline-missed"}
    try:
        compile_graph({"nodes": [{"id": "a"}, {"id": "b"}], "edges": [{"from": "a", "to": "b", "delay_ms": -5}]})
        raise AssertionError("negative end-anchored delay accepted")
    except ValueError:
        pass
    return {"tool": TOOL, "status": "PASS", "checks": {"spark_start_ms": r["plan"][1]["start_ms"],
                                                       "critical_chain": g["critical_chain"]}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="semantic motion graph JSON")
    ap.add_argument("--output", help="also write the plan here; refuses to replace a file without --force")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        emit_json(self_test())
        return 0
    if not a.input:
        ap.error("input required unless --self-test")
    try:
        report = compile_graph(checked_input(load_json(a.input)))
        emit_json(report, a.output, a.force, [a.input])
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
