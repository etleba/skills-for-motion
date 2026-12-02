#!/usr/bin/env python3
"""Compare the full-motion and reduced-motion versions of each interface state: facts, the channels that carry them, actions, status, outcome, focus and looping.

Both versions are listed state by state. A reduced state fails when it drops a fact or an action, changes the outcome or the focus
target, carries a fact on motion alone, or keeps looping motion; it warns when the status wording differs or information arrives later.
The check compares what is declared. It does not replace testing the reduced path in the real host with the setting on.
"""
from __future__ import annotations

import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, run_self_test, worst

TOOL = "reduced_motion_state_map"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """Each state: {"id", "facts": ["waiting" | {"fact": "waiting", "channels": ["motion", "text"]}], "actions": [...], "status": "busy", "outcome": "...",
"focus_target": "...", "looping": false, "info_ms": 0}. Input: {"full": [states], "reduced": [states], "essential_facts": [...]} ("full_motion" and "reduced_motion" also accepted).
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""

STATIC_CHANNELS = {"text", "label", "shape", "position", "colour", "color", "icon", "aria", "static", "layout"}


def _norm(x, i, label):
    if not isinstance(x, dict):
        raise ValueError(f"{label}[{i}] must be an object")
    sid = str(x.get("id", ""))
    if not sid:
        raise ValueError(f"{label}[{i}].id is required")
    facts = {}
    for f in (x.get("facts", x.get("communicates", [])) or []):
        if isinstance(f, dict):
            facts[str(f.get("fact"))] = set(map(str, f.get("channels") or []))
        else:
            facts[str(f)] = None
    return {"id": sid, "facts": facts, "actions": set(map(str, x.get("actions", []) or [])), "status": x.get("status"), "outcome": x.get("outcome"),
            "focus_target": x.get("focus_target"), "looping": bool(x.get("looping", False)), "info_ms": x.get("info_ms")}


def analyse(spec):
    full = spec.get("full", spec.get("full_motion", []))
    reduced = spec.get("reduced", spec.get("reduced_motion", []))
    if not isinstance(full, list) or not isinstance(reduced, list) or not full or not reduced:
        raise ValueError("full and reduced arrays are required")
    f = {s["id"]: s for s in (_norm(x, i, "full") for i, x in enumerate(full))}
    r = {s["id"]: s for s in (_norm(x, i, "reduced") for i, x in enumerate(reduced))}
    essential = set(map(str, spec.get("essential_facts", [])))
    findings, comparisons = [], []
    for sid in sorted(set(f) | set(r)):
        if sid not in f:
            findings.append(finding("WARN", "reduced-only-state", f"{sid} exists only in the reduced version; confirm it is not a different flow"))
            continue
        if sid not in r:
            findings.append(finding("FAIL", "missing-reduced-state", f"{sid} has no reduced-motion equivalent; give it a static or fade version that keeps its facts and actions"))
            continue
        a, b = f[sid], r[sid]
        missing_facts = sorted(set(a["facts"]) - set(b["facts"]))
        missing_actions = sorted(a["actions"] - b["actions"])
        motion_only = sorted(k for k, ch in b["facts"].items() if ch is not None and ch and not (ch & STATIC_CHANNELS))
        status_equal = a["status"] == b["status"] or a["status"] is None
        outcome_equal = a["outcome"] == b["outcome"] or a["outcome"] is None
        focus_equal = a["focus_target"] == b["focus_target"] or a["focus_target"] is None
        lost_essential = sorted(essential - set(b["facts"]))
        if missing_facts:
            findings.append(finding("FAIL", "information-loss", f"{sid} loses facts in reduced motion; carry each in text, shape, position or colour", missing=missing_facts))
        if missing_actions:
            findings.append(finding("FAIL", "action-loss", f"{sid} loses actions in reduced motion", missing=missing_actions))
        if not status_equal:
            findings.append(finding("WARN", "status-difference", f"{sid} announces a different status in reduced motion", full=a["status"], reduced=b["status"]))
        if not outcome_equal:
            findings.append(finding("FAIL", "outcome-difference", f"{sid} reaches a different outcome in reduced motion", full=a["outcome"], reduced=b["outcome"]))
        if not focus_equal:
            findings.append(finding("FAIL", "focus-difference", f"{sid} moves focus somewhere else in reduced motion", full=a["focus_target"], reduced=b["focus_target"]))
        if motion_only:
            findings.append(finding("FAIL", "fact-on-motion-only", f"{sid} carries these facts only on motion or sound in the reduced version; add a static channel", facts=motion_only))
        if b["looping"]:
            findings.append(finding("FAIL", "reduced-still-loops", f"{sid} keeps a looping animation in reduced motion; replace it with a static indicator or a finite, quiet cue"))
        if lost_essential:
            findings.append(finding("FAIL", "essential-fact-missing", f"{sid} lacks facts that every reduced state must carry", missing=lost_essential))
        if a["info_ms"] is not None and b["info_ms"] is not None and float(b["info_ms"]) > float(a["info_ms"]) + 100:
            findings.append(finding("WARN", "information-later", f"{sid} shows its information {float(b['info_ms']) - float(a['info_ms']):.0f} ms later in reduced motion"))
        comparisons.append({"id": sid, "missing_facts": missing_facts, "missing_actions": missing_actions, "status_equal": status_equal, "outcome_equal": outcome_equal,
                            "focus_equal": focus_equal, "motion_only_facts": motion_only})
    return {"tool": TOOL, "status": worst(findings), "state_count_full": len(f), "state_count_reduced": len(r), "comparisons": comparisons, "findings": findings,
            "interpretation_boundary": "Declared equivalence only. Test the reduced path with the platform setting on, using the real controls and a screen reader."}


def _self_test():
    checks = []
    same = {"full": [{"id": "loading", "facts": ["waiting"], "actions": ["cancel"], "status": "busy"}, {"id": "done", "facts": ["complete"], "actions": ["continue"], "status": "complete"}],
            "reduced": [{"id": "loading", "facts": ["waiting"], "actions": ["cancel"], "status": "busy"}, {"id": "done", "facts": ["complete"], "actions": ["continue"], "status": "complete"}]}
    checks.append(("original fixture passes", analyse(same)["status"] == "PASS", ""))
    bad = {"full": [{"id": "loading", "facts": ["waiting", "eta"], "actions": ["cancel"], "status": "busy", "focus_target": "cancel"}, {"id": "done", "facts": ["complete"], "outcome": "saved"}],
           "reduced": [{"id": "loading", "facts": [{"fact": "waiting", "channels": ["motion"]}], "actions": [], "status": "busy", "focus_target": "body", "looping": True}, {"id": "done", "facts": ["complete"], "outcome": "discarded"}],
           "essential_facts": ["waiting"]}
    r = analyse(bad)
    codes = {f["code"] for f in r["findings"]}
    checks.append(("lost fact, action, focus, motion-only fact, loop and outcome change all fail", {"information-loss", "action-loss", "focus-difference", "fact-on-motion-only", "reduced-still-loops", "outcome-difference"} <= codes, sorted(codes)))
    checks.append(("a state with no reduced version fails", analyse({"full": [{"id": "a"}, {"id": "b"}], "reduced": [{"id": "a"}]})["status"] == "FAIL", ""))
    ok = {"full": [{"id": "a", "facts": ["waiting"], "info_ms": 0}], "reduced": [{"id": "a", "facts": [{"fact": "waiting", "channels": ["text", "motion"]}], "info_ms": 300}]}
    ro = analyse(ok)
    checks.append(("a fact on text plus motion is acceptable and later information warns", ro["status"] == "WARN" and ro["findings"][0]["code"] == "information-later", [f["code"] for f in ro["findings"]]))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ap.add_argument("--pretty", action="store_true", help="accepted for compatibility; output is always indented")
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    out = analyse(load_json(path))
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
