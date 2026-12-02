#!/usr/bin/env python3
"""Check an interface state machine: reachable states, dead ends, traps, missing event handling, interruption outcomes, resource release and property ownership.

Input is a JSON machine: states (names or objects), events, transitions with an event and an optional guard,
declared ignores, safe states, scenarios and optional concurrent regions. A plain states plus from/to list
still works. Findings are PASS, WARN or FAIL facts about the declared machine; they do not judge the motion.
"""
from __future__ import annotations

import sys
from collections import deque

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, run_self_test, worst
from _schema_check import require_valid, validate

TOOL = "state_machine_lint"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """Input fields (all optional except states):
  states        ["idle", {"id": "saving", "kind": "transient", "holds": ["busy"], "writes": ["transform"], "parent": "active"}]
  events        ["press", "cancel"]  (default: every event named by a transition)
  transitions   [{"from": "idle", "to": "saving", "event": "press", "guard": "valid"}]  ("source"/"target" also accepted)
  start         initial state (default: first state)
  terminal      states allowed to have no exit
  safe          states every state must be able to return to (default: [start])
  ignore        [{"state": "saving", "event": "press", "reason": "debounced"}]  deliberate non-handling
  require_reverse  true: warn for transitions with no explicit reverse edge
  scenarios     [{"name": "double press", "events": ["press", "press"], "guards": {"valid": true}, "expect_final": "saving"}]
  regions       {"drag": {machine}, "scroll": {machine}}  concurrent machines; two regions writing one property fail
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


def _state_table(spec):
    states = {}
    for i, item in enumerate(spec.get("states") or []):
        if isinstance(item, str):
            item = {"id": item}
        if not isinstance(item, dict) or not str(item.get("id", "")):
            raise ValueError(f"states[{i}] needs an id")
        sid = str(item["id"])
        if sid in states:
            raise ValueError(f"duplicate state id {sid!r}")
        states[sid] = {"kind": item.get("kind", "stable"), "holds": list(item.get("holds") or []),
                       "writes": list(item.get("writes") or []), "parent": item.get("parent")}
    if not states:
        raise ValueError("states must be a non-empty array")
    return states


def _handlers(state, event, states, by_state_event):
    """Transitions for event in state, falling back to ancestors (nested states)."""
    seen = set()
    cur = state
    while cur is not None and cur not in seen:
        seen.add(cur)
        found = by_state_event.get((cur, event))
        if found:
            return found, cur
        cur = states[cur]["parent"] if cur in states else None
    return [], None


def _witness_paths(start, edges, states):
    """Shortest event path (list of 'event' labels) from start to every reachable state, breadth first."""
    paths = {start: []}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for t in edges.get(cur, []):
            if t["to"] not in paths:
                paths[t["to"]] = paths[cur] + [t.get("event") or f"->{t['to']}"]
                queue.append(t["to"])
    return paths


def analyse_machine(spec, label=""):
    findings = []
    states = _state_table(spec)
    raw = spec.get("transitions", spec.get("mappings", [])) or []
    if not isinstance(raw, list):
        raise ValueError("transitions must be an array")
    transitions = []
    for i, t in enumerate(raw):
        if not isinstance(t, dict):
            raise ValueError(f"transitions[{i}] must be an object")
        a = str(t.get("from", t.get("source", "")))
        b = str(t.get("to", t.get("target", "")))
        if not a or not b:
            findings.append(finding("FAIL", "missing-endpoint", f"transition {i} lacks from or to"))
            continue
        if a not in states or b not in states:
            findings.append(finding("FAIL", "unknown-state", f"transition {i} references a state that is not declared",
                                    source=a, target=b))
            continue
        transitions.append({"from": a, "to": b, "event": t.get("event"), "guard": t.get("guard"), "index": i})
    start = str(spec.get("start", next(iter(states))))
    if start not in states:
        findings.append(finding("FAIL", "unknown-start", f"start state {start!r} is not declared"))
        start = next(iter(states))
    edges = {s: [] for s in states}
    by_se = {}
    for t in transitions:
        edges[t["from"]].append(t)
        by_se.setdefault((t["from"], t["event"]), []).append(t)
    # children inherit a parent's transitions for reachability
    for sid, info in states.items():
        parent = info["parent"]
        if parent is not None and parent not in states:
            findings.append(finding("FAIL", "unknown-parent", f"{sid} names an undeclared parent {parent!r}"))

    def successors(s):
        out, cur, seen = [], s, set()
        while cur is not None and cur not in seen:
            seen.add(cur)
            out.extend(t["to"] for t in edges.get(cur, []))
            cur = states[cur]["parent"] if cur in states else None
        return out

    reachable, queue = {start}, deque([start])
    while queue:
        for nxt in successors(queue.popleft()):
            if nxt not in reachable:
                reachable.add(nxt)
                queue.append(nxt)
    unreachable = sorted(set(states) - reachable)
    if unreachable:
        findings.append(finding("WARN", "unreachable", "states cannot be reached from the start state; remove them or add the entry transition",
                                states=unreachable))
    terminal = set(map(str, spec.get("terminal") or []))
    dead = sorted(s for s in states if s not in terminal and not successors(s))
    if dead:
        findings.append(finding("FAIL", "dead-end", "states have no way out and are not declared terminal; add an exit or list them under terminal",
                                states=dead))
    safe = [str(s) for s in (spec.get("safe") or [start])]
    for s in safe:
        if s not in states:
            findings.append(finding("FAIL", "unknown-safe", f"safe state {s!r} is not declared"))
    safe = [s for s in safe if s in states]
    # states from which no safe state can be reached (traps)
    can_reach_safe = set(safe)
    changed = True
    while changed:
        changed = False
        for s in states:
            if s not in can_reach_safe and any(n in can_reach_safe for n in successors(s)):
                can_reach_safe.add(s)
                changed = True
    traps = sorted(s for s in reachable if s not in can_reach_safe and s not in terminal)
    if traps and safe:
        findings.append(finding("FAIL", "no-return-to-safe", "reachable states have no path back to a safe state; add a cancel, timeout or reset edge",
                                states=traps, safe=safe))
    # events and handling
    declared_events = [str(e) for e in (spec.get("events") or [])]
    used_events = sorted({str(t["event"]) for t in transitions if t["event"] is not None})
    events = declared_events or used_events
    ignores = {(str(i.get("state")), str(i.get("event"))): i.get("reason") for i in (spec.get("ignore") or []) if isinstance(i, dict)}
    outcomes, unhandled_transient, unhandled_stable = [], [], []
    if events:
        for s in sorted(states):
            for ev in events:
                handlers, owner = _handlers(s, ev, states, by_se)
                if handlers:
                    outcomes.append({"state": s, "event": ev, "to": sorted({h["to"] for h in handlers}),
                                     "guarded": any(h["guard"] for h in handlers), "via": owner})
                elif (s, ev) in ignores:
                    outcomes.append({"state": s, "event": ev, "to": "ignored", "reason": ignores[(s, ev)]})
                else:
                    outcomes.append({"state": s, "event": ev, "to": "unhandled"})
                    (unhandled_transient if states[s]["kind"] == "transient" else unhandled_stable).append(f"{s}/{ev}")
        if unhandled_transient:
            findings.append(finding("FAIL", "interruption-undefined",
                                    "an event can arrive during a transient state with no declared outcome; add a transition or an ignore with its reason (queue, coalesce, reverse, retarget, supersede or drop)",
                                    pairs=unhandled_transient))
        if unhandled_stable:
            findings.append(finding("WARN", "event-unhandled", "events have no declared outcome in stable states; confirm they are meant to do nothing and list them under ignore",
                                    pairs=unhandled_stable[:60], count=len(unhandled_stable)))
    # nondeterminism
    for (s, ev), group in sorted(by_se.items(), key=lambda kv: str(kv[0])):
        if len(group) < 2:
            continue
        unguarded = [g for g in group if not g["guard"]]
        guards = [g["guard"] for g in group if g["guard"]]
        if len(unguarded) > 1 or (unguarded and guards):
            findings.append(finding("FAIL", "nondeterministic", "several transitions can fire for one state and event; add mutually exclusive guards or remove one",
                                    state=s, event=ev, targets=[g["to"] for g in group]))
        elif len(set(guards)) < len(guards):
            findings.append(finding("FAIL", "duplicate-guard", "two transitions share a guard for one state and event", state=s, event=ev))
        elif not unguarded:
            findings.append(finding("WARN", "guards-not-exhaustive", "every transition for this state and event is guarded; add an else path or confirm the guards cover every case",
                                    state=s, event=ev, guards=guards))
    # reverse edges (original option)
    if spec.get("require_reverse"):
        pairs = {(t["from"], t["to"]) for t in transitions}
        missing = sorted({(b, a) for a, b in pairs if (b, a) not in pairs and a != b})
        if missing:
            findings.append(finding("WARN", "reverse-missing", "some transitions have no explicit reverse; add the reverse or accept one-way flow",
                                    pairs=[list(p) for p in missing]))
    # resources held (busy, focus trap, pointer capture, scroll lock)
    holds = sorted({h for s in states.values() for h in s["holds"]})
    for flag in holds:
        holders = [s for s, info in states.items() if flag in info["holds"]]
        free = {s for s, info in states.items() if flag not in info["holds"]}
        stuck = []
        for h in holders:
            if not any(n in free for n in successors(h)) and not any(
                    n in free for m in successors(h) if m in states for n in successors(m)) and h not in terminal:
                stuck.append(h)
        if stuck:
            findings.append(finding("FAIL", "held-resource-not-released",
                                    f"states hold {flag!r} with no exit to a state that releases it within two steps; release it on cancel, error and timeout paths",
                                    states=stuck))
    # scenarios
    scenario_results = []
    for k, sc in enumerate(spec.get("scenarios") or []):
        cur, trail, guards = start, [start], sc.get("guards") or {}
        ok_path = True
        for ev in sc.get("events") or []:
            handlers, _ = _handlers(cur, str(ev), states, by_se)
            handlers = [h for h in handlers if not h["guard"] or guards.get(h["guard"], False)]
            if not handlers:
                trail.append(f"[{ev}: {'ignored' if (cur, str(ev)) in ignores else 'unhandled'}]")
                if (cur, str(ev)) not in ignores:
                    ok_path = False
                continue
            cur = handlers[0]["to"]
            trail.append(f"--{ev}-->{cur}")
        res = {"name": sc.get("name", f"scenario-{k}"), "final": cur, "trail": trail, "all_events_handled": ok_path}
        if sc.get("expect_final") is not None and sc["expect_final"] != cur:
            findings.append(finding("FAIL", "scenario-mismatch", f"scenario {res['name']!r} ended in {cur!r}, expected {sc['expect_final']!r}", trail=trail))
            res["pass"] = False
        elif not ok_path:
            findings.append(finding("WARN", "scenario-unhandled-event", f"scenario {res['name']!r} met an event with no declared outcome", trail=trail))
            res["pass"] = False
        else:
            res["pass"] = True
        scenario_results.append(res)
    paths = _witness_paths(start, edges, states)
    report = {"states": sorted(states), "transition_count": len(transitions), "start": start,
              "reachable": sorted(reachable), "unreachable": unreachable, "dead_ends": dead,
              "no_return_to_safe": traps, "events": events,
              "interruption_outcomes": [o for o in outcomes if states[o["state"]]["kind"] == "transient"],
              "witness_paths": {s: paths[s] for s in sorted(paths)}, "scenarios": scenario_results}
    if label:
        report["region"] = label
    return report, findings


def analyse(spec):
    if spec.get("regions"):
        regions = spec["regions"]
        if not isinstance(regions, dict) or not regions:
            raise ValueError("regions must be an object of machines")
        reports, findings, writers = {}, [], {}
        for name, sub in regions.items():
            rep, fnd = analyse_machine(sub, name)
            reports[name] = rep
            for f in fnd:
                f.setdefault("details", {})["region"] = name
            findings.extend(fnd)
            for sid in _state_table(sub):
                for prop in _state_table(sub)[sid]["writes"]:
                    writers.setdefault(prop, set()).add(name)
        owners = spec.get("owners") or {}
        for prop, who in sorted(writers.items()):
            if len(who) > 1 and prop not in owners:
                findings.append(finding("FAIL", "two-owners", f"property {prop!r} is written by several concurrent regions; give it one owner or declare the arbitration under owners",
                                        regions=sorted(who)))
        out = {"tool": TOOL, "status": worst(findings), "regions": reports, "property_writers": {k: sorted(v) for k, v in writers.items()},
               "findings": findings}
    else:
        rep, findings = analyse_machine(spec)
        out = {"tool": TOOL, "status": worst(findings), **rep, "findings": findings}
    out["interpretation_boundary"] = ("Reachability, coverage and ownership are structural facts about the declared machine. "
                                      "Whether a transition should exist, and whether the feedback reads, is a design decision.")
    return out


def _self_test():
    checks = []
    original_form = {"states": ["idle", "active", "done"], "transitions": [{"from": "idle", "to": "active"}, {"from": "active", "to": "done"}, {"from": "done", "to": "idle"}]}
    r = analyse(original_form)
    checks.append(("original graph form passes", r["status"] == "PASS" and r["reachable"] == ["active", "done", "idle"], r["status"]))
    checks.append(("the contract schema accepts the original form and the regions form", validate(original_form, "interaction-state-contract.schema.json") == []
                   and validate({"regions": {"a": {"states": ["x"]}}}, "interaction-state-contract.schema.json") == [], validate(original_form, "interaction-state-contract.schema.json")))
    checks.append(("the contract schema rejects a machine with no states and a bad kind", validate({"transitions": []}, "interaction-state-contract.schema.json") != []
                   and validate({"states": [{"id": "a", "kind": "weird"}]}, "interaction-state-contract.schema.json") != [], ""))
    bad = {"states": ["idle", {"id": "saving", "kind": "transient", "holds": ["busy"]}, "done", "orphan"],
           "events": ["press", "cancel"], "start": "idle",
           "transitions": [{"from": "idle", "to": "saving", "event": "press"}, {"from": "saving", "to": "done", "event": "ok"},
                           {"from": "done", "to": "idle", "event": "press"}]}
    r = analyse(bad)
    codes = {f["code"] for f in r["findings"]}
    checks.append(("transient state with unhandled press and cancel is FAIL", "interruption-undefined" in codes, sorted(codes)))
    checks.append(("unreachable state reported", r["unreachable"] == ["orphan"], r["unreachable"]))
    leak = {"states": ["idle", {"id": "uploading", "holds": ["busy"]}, {"id": "failed", "holds": ["busy"]}, {"id": "retrying", "holds": ["busy"]}],
            "transitions": [{"from": "idle", "to": "uploading", "event": "go"}, {"from": "uploading", "to": "failed", "event": "error"},
                            {"from": "failed", "to": "retrying", "event": "retry"}, {"from": "retrying", "to": "failed", "event": "error"}]}
    lc = {f["code"] for f in analyse(leak)["findings"]}
    checks.append(("busy held on every exit path is FAIL", "held-resource-not-released" in lc and "no-return-to-safe" in lc, sorted(lc)))
    fixed = {"states": ["idle", {"id": "saving", "kind": "transient", "holds": ["busy"]}, "done"], "events": ["press", "cancel"], "start": "idle",
             "ignore": [{"state": "saving", "event": "press", "reason": "debounced while saving"}],
             "transitions": [{"from": "idle", "to": "saving", "event": "press"}, {"from": "saving", "to": "idle", "event": "cancel"},
                             {"from": "saving", "to": "done", "event": "ok"}, {"from": "done", "to": "idle", "event": "press"}],
             "scenarios": [{"name": "double press", "events": ["press", "press", "ok"], "expect_final": "done"}]}
    r = analyse(fixed)
    checks.append(("declared ignore removes the interruption FAIL", not any(f["code"] == "interruption-undefined" for f in r["findings"]), [f["code"] for f in r["findings"]]))
    checks.append(("scenario runs through the ignore", r["scenarios"][0]["final"] == "done" and r["scenarios"][0]["pass"], r["scenarios"][0]["trail"]))
    nd = {"states": ["a", "b", "c"], "transitions": [{"from": "a", "to": "b", "event": "x"}, {"from": "a", "to": "c", "event": "x"}, {"from": "b", "to": "a", "event": "y"}, {"from": "c", "to": "a", "event": "y"}]}
    checks.append(("two unguarded transitions for one event fail", any(f["code"] == "nondeterministic" for f in analyse(nd)["findings"]), ""))
    trap = {"states": ["idle", "stuck"], "transitions": [{"from": "idle", "to": "stuck", "event": "go"}, {"from": "stuck", "to": "stuck", "event": "go"}]}
    checks.append(("trap state with no way back is FAIL", any(f["code"] == "no-return-to-safe" for f in analyse(trap)["findings"]), ""))
    two = {"regions": {"drag": {"states": [{"id": "d", "writes": ["transform"]}]}, "spring": {"states": [{"id": "s", "writes": ["transform"]}]}}}
    checks.append(("two regions writing one property fail", any(f["code"] == "two-owners" for f in analyse(two)["findings"]), ""))
    nested = {"states": ["on", {"id": "hover", "parent": "on"}, "off"], "events": ["toggle"], "start": "on",
              "transitions": [{"from": "on", "to": "off", "event": "toggle"}, {"from": "off", "to": "on", "event": "toggle"}]}
    rn = analyse(nested)
    checks.append(("a child inherits its parent's transitions", rn["status"] != "FAIL" and "off" in rn["reachable"], rn["reachable"]))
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
    require_valid(spec, "interaction-state-contract.schema.json")
    out = analyse(spec)
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
