#!/usr/bin/env python3
"""Validate animator-facing rig hierarchy, control metadata, constraints and space-switch declarations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from _schema_check import require_valid


def analyse(spec):
    nodes = spec.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("nodes must be a non-empty array")
    by_id = {}
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            raise ValueError(f"nodes[{index}] must be an object")
        ident = str(node.get("id", "")).strip()
        if not ident:
            raise ValueError(f"nodes[{index}].id is required")
        if ident in by_id:
            raise ValueError(f"duplicate node id: {ident}")
        by_id[ident] = node

    findings = []
    parent = {}
    for ident, node in by_id.items():
        raw_parent = node.get("parent")
        parent[ident] = None if raw_parent in (None, "") else str(raw_parent)
        if parent[ident] is not None and parent[ident] not in by_id:
            findings.append({"level": "FAIL", "code": "missing-parent", "node": ident, "parent": parent[ident]})

    cycles = []
    for start in by_id:
        seen = []
        current = start
        while current is not None and current in parent:
            if current in seen:
                cycles.append(seen[seen.index(current):] + [current])
                break
            seen.append(current)
            current = parent[current]
    unique_cycles = []
    signatures = set()
    for cycle in cycles:
        core = cycle[:-1]
        signature = tuple(sorted(core))
        if signature not in signatures:
            signatures.add(signature)
            unique_cycles.append(cycle)
    for cycle in unique_cycles:
        findings.append({"level": "FAIL", "code": "parent-cycle", "cycle": cycle})

    required = [str(x) for x in spec.get("required_control_fields", [])]
    for ident, node in by_id.items():
        if str(node.get("kind", "")) != "control":
            continue
        missing = [field for field in required if field not in node or node.get(field) in (None, "")]
        if missing:
            findings.append({"level": "WARN", "code": "control-metadata", "control": ident, "missing": missing})

    constraints = spec.get("constraints", [])
    if not isinstance(constraints, list):
        raise ValueError("constraints must be an array")
    constraint_ids = set()
    for index, constraint in enumerate(constraints):
        if not isinstance(constraint, dict):
            raise ValueError(f"constraints[{index}] must be an object")
        ident = str(constraint.get("id", index))
        if ident in constraint_ids:
            raise ValueError(f"duplicate constraint id: {ident}")
        constraint_ids.add(ident)
        source = str(constraint.get("source", ""))
        target = str(constraint.get("target", ""))
        if source not in by_id or target not in by_id:
            findings.append({"level": "FAIL", "code": "constraint-endpoint", "constraint": ident,
                             "source": source, "target": target})
        elif source == target:
            findings.append({"level": "WARN", "code": "self-constraint", "constraint": ident})

    switches = spec.get("space_switches", [])
    if not isinstance(switches, list):
        raise ValueError("space_switches must be an array")
    for index, switch in enumerate(switches):
        if not isinstance(switch, dict):
            raise ValueError(f"space_switches[{index}] must be an object")
        control = str(switch.get("control", ""))
        if control not in by_id:
            findings.append({"level": "FAIL", "code": "space-switch-control", "index": index, "control": control})
            continue
        if not switch.get("from_space") or not switch.get("to_space"):
            findings.append({"level": "FAIL", "code": "space-switch-space", "index": index, "control": control})
        if switch.get("preserve_transform") is not True:
            findings.append({"level": "WARN", "code": "space-switch-pop-risk", "index": index, "control": control})
        if "frame" not in switch and "time" not in switch:
            findings.append({"level": "WARN", "code": "space-switch-time", "index": index, "control": control})

    roots = sorted(ident for ident, p in parent.items() if p is None)
    status = "FAIL" if any(f["level"] == "FAIL" for f in findings) else "WARN" if findings else "PASS"
    return {
        "tool": "rig_hierarchy_lint",
        "status": status,
        "roots": roots,
        "node_count": len(by_id),
        "constraint_count": len(constraints),
        "space_switch_count": len(switches),
        "findings": findings,
        "interpretation_boundary": "Graph and switch checks do not prove deformation quality or animator usability. Test representative performance poses after structural validation."
    }


def self_test():
    result = analyse({
        "required_control_fields": ["space", "purpose"],
        "nodes": [
            {"id": "root", "parent": None, "kind": "joint"},
            {"id": "hand", "parent": "root", "kind": "control", "space": "world", "purpose": "hand contact"},
        ],
        "constraints": [{"id": "hand-target", "source": "hand", "target": "root"}],
        "space_switches": [{"control": "hand", "from_space": "world", "to_space": "prop", "frame": 12, "preserve_transform": True}],
    })
    assert result["status"] == "PASS"
    return {"status": "PASS", "nodes": result["node_count"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON rig specification")
    parser.add_argument("--input", dest="input_flag", help="JSON rig specification")
    parser.add_argument("--output")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    else:
        source = args.input_flag or args.input
        if not source:
            parser.error("input required unless --self-test")
        spec = json.loads(Path(source).read_text(encoding="utf-8"))
        require_valid(spec, "rig-control-graph.schema.json")
        result = analyse(spec)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
