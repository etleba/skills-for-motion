#!/usr/bin/env python3
"""Check a hand-written speech interaction state graph (states, transitions, alternative input, recovery) for reachability. Structure only; it reads no audio."""
from __future__ import annotations

import argparse
import json
from collections import deque
from pathlib import Path

REQUIRED_ROLES = {"listening", "interpreting", "responding", "correction"}


def reachable(start: str, edges: dict[str, list[str]]) -> set[str]:
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in edges.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    states = spec.get("states")
    transitions = spec.get("transitions")
    start = spec.get("start_state")
    alternative = spec.get("alternative_input_state")
    recovery_states = spec.get("recovery_states")
    if not isinstance(states, list) or not states:
        raise ValueError("states must be a non-empty array")
    if not isinstance(transitions, list):
        raise ValueError("transitions must be an array")
    if not isinstance(start, str) or not start:
        raise ValueError("start_state is required")
    if not isinstance(alternative, str) or not alternative:
        raise ValueError("alternative_input_state is required")
    if not isinstance(recovery_states, list) or not recovery_states or not all(isinstance(x, str) and x for x in recovery_states):
        raise ValueError("recovery_states must be a non-empty string array")

    by_id = {}
    roles = {}
    for index, state in enumerate(states):
        if not isinstance(state, dict) or not isinstance(state.get("id"), str) or not state["id"]:
            raise ValueError(f"states[{index}] requires a non-empty id")
        ident = state["id"]
        if ident in by_id:
            raise ValueError(f"duplicate state id: {ident}")
        role = str(state.get("role", "other"))
        by_id[ident] = state
        roles.setdefault(role, []).append(ident)
    for ident in [start, alternative, *recovery_states]:
        if ident not in by_id:
            raise ValueError(f"unknown referenced state: {ident}")

    edges = {ident: [] for ident in by_id}
    findings = []
    for index, transition in enumerate(transitions):
        if not isinstance(transition, dict):
            raise ValueError(f"transitions[{index}] must be an object")
        left = transition.get("from")
        right = transition.get("to")
        if left not in by_id or right not in by_id:
            raise ValueError(f"transitions[{index}] references an unknown endpoint")
        edges[left].append(right)
    reached = reachable(start, edges)
    missing_roles = sorted(role for role in REQUIRED_ROLES
                           if not any(state in reached for state in roles.get(role, [])))
    if missing_roles:
        findings.append({"level": "FAIL", "code": "required-role-unreachable", "roles": missing_roles})
    if alternative not in reached:
        findings.append({"level": "FAIL", "code": "alternative-input-unreachable", "state": alternative})

    recovery_targets = set(recovery_states)
    for role in ("correction", "error", "ambiguous"):
        for ident in roles.get(role, []):
            if ident in reached and not (reachable(ident, edges) & recovery_targets):
                findings.append({"level": "FAIL", "code": "recovery-unreachable",
                                 "state": ident, "role": role})

    if bool(spec.get("permission_required", False)):
        permission_states = roles.get("permission", [])
        if not any(state in reached for state in permission_states):
            findings.append({"level": "FAIL", "code": "permission-state-unreachable"})

    cue_rows = []
    for index, cue in enumerate(spec.get("feedback_cues", [])):
        if not isinstance(cue, dict) or cue.get("state") not in by_id:
            raise ValueError(f"feedback_cues[{index}] requires a known state")
        delay = cue.get("delay_ms", 0.0)
        if isinstance(delay, bool) or not isinstance(delay, (int, float)) or delay < 0:
            raise ValueError(f"feedback_cues[{index}].delay_ms must be >= 0")
        cue_rows.append({"state": cue["state"], "modality": str(cue.get("modality", "unspecified")),
                         "delay_ms": float(delay), "purpose": str(cue.get("purpose", ""))})

    unreachable = sorted(set(by_id) - reached)
    if unreachable:
        findings.append({"level": "WARN", "code": "unreachable-states", "states": unreachable})
    levels = {finding["level"] for finding in findings}
    status = "FAIL" if "FAIL" in levels else ("WARN" if "WARN" in levels else "PASS")
    return {
        "status": status,
        "operation": "speech-interaction-lint",
        "start_state": start,
        "reachable_states": sorted(reached),
        "alternative_input_state": alternative,
        "recovery_states": recovery_states,
        "roles": roles,
        "feedback_cues": cue_rows,
        "findings": findings,
        "interpretation": "This verifies declared graph/fallback structure, not microphone permission, recogniser accuracy, latency or user comprehension."
    }


def self_test() -> dict:
    spec = {
        "start_state": "ready",
        "alternative_input_state": "typed",
        "recovery_states": ["ready"],
        "permission_required": True,
        "states": [
            {"id": "ready", "role": "ready"}, {"id": "permission", "role": "permission"},
            {"id": "listening", "role": "listening"}, {"id": "interpreting", "role": "interpreting"},
            {"id": "correction", "role": "correction"}, {"id": "responding", "role": "responding"},
            {"id": "typed", "role": "alternative-input"},
        ],
        "transitions": [
            {"from": "ready", "to": "permission"}, {"from": "permission", "to": "listening"},
            {"from": "listening", "to": "interpreting"}, {"from": "interpreting", "to": "responding"},
            {"from": "interpreting", "to": "correction"}, {"from": "correction", "to": "ready"},
            {"from": "ready", "to": "typed"}, {"from": "typed", "to": "responding"},
            {"from": "responding", "to": "ready"},
        ],
    }
    result = analyse(spec)
    checks = {"valid_graph": result["status"] == "PASS",
              "alternative_reachable": "typed" in result["reachable_states"],
              "correction_recovers": not any(f["code"] == "recovery-unreachable" for f in result["findings"])}
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.spec:
                parser.error("spec is required unless --self-test is used")
            result = analyse(json.loads(Path(args.spec).read_text(encoding="utf-8")))
        text = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 1 if result.get("status") == "FAIL" else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "speech-interaction-lint",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
