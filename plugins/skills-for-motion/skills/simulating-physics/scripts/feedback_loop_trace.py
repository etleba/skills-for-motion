#!/usr/bin/env python3
"""Trace signed delayed feedback cycles and show how declared edge interventions change loop gain."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


def finite(value, label):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def parse(spec):
    nodes = spec.get("nodes")
    edges = spec.get("edges")
    if not isinstance(nodes, list) or not nodes or not isinstance(edges, list) or not edges:
        raise ValueError("nodes and edges must be non-empty arrays")
    nodes = [str(node).strip() for node in nodes]
    if any(not node for node in nodes) or len(nodes) != len(set(nodes)):
        raise ValueError("nodes must be unique non-empty strings")
    known = set(nodes)
    parsed = []
    ids = set()
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            raise ValueError(f"edges[{index}] must be an object")
        ident = str(edge.get("id", f"edge:{index}")).strip()
        source, target = str(edge.get("from", "")).strip(), str(edge.get("to", "")).strip()
        sign = finite(edge.get("sign"), f"{ident}.sign")
        gain = finite(edge.get("gain", 1), f"{ident}.gain")
        delay = finite(edge.get("delay", 0), f"{ident}.delay")
        if not ident or ident in ids or source not in known or target not in known:
            raise ValueError(f"edges[{index}] has invalid id/endpoints")
        if sign not in (-1, 1) or gain < 0 or delay < 0:
            raise ValueError("edge sign must be -1/+1 and gain/delay non-negative")
        ids.add(ident)
        parsed.append({"id": ident, "from": source, "to": target,
                       "sign": int(sign), "gain": gain, "delay": delay})
    return nodes, parsed


def canonical_cycle(edge_ids):
    variants = [tuple(edge_ids[i:] + edge_ids[:i]) for i in range(len(edge_ids))]
    return min(variants)


def find_cycles(nodes, edges, limit=10000):
    outgoing = {node: [] for node in nodes}
    for edge in edges:
        outgoing[edge["from"]].append(edge)
    found = {}
    def walk(start, current, visited, path):
        if len(found) >= limit:
            return
        for edge in outgoing[current]:
            target = edge["to"]
            if target == start:
                sequence = path + [edge]
                key = canonical_cycle([item["id"] for item in sequence])
                found.setdefault(key, sequence)
            elif target not in visited and len(visited) < len(nodes):
                walk(start, target, visited | {target}, path + [edge])
    for start in nodes:
        walk(start, start, {start}, [])
        if len(found) >= limit:
            break
    return list(found.values()), len(found) >= limit


def describe_cycle(edges):
    sign = math.prod(edge["sign"] for edge in edges)
    gain = math.prod(edge["gain"] for edge in edges)
    return {"edge_ids": [edge["id"] for edge in edges],
            "nodes": [edges[0]["from"]] + [edge["to"] for edge in edges],
            "sign": sign, "kind": "reinforcing" if sign > 0 else "balancing",
            "open_loop_gain_product": gain,
            "total_declared_delay": sum(edge["delay"] for edge in edges)}


def reachable_from(starts, edges):
    outgoing = {}
    for edge in edges:
        outgoing.setdefault(edge["from"], []).append(edge["to"])
    seen = set(starts)
    stack = list(starts)
    while stack:
        current = stack.pop()
        for target in outgoing.get(current, []):
            if target not in seen:
                seen.add(target)
                stack.append(target)
    return seen


def classify_symptoms(symptoms, nodes, edges, cycle_rows):
    """Separate a recurring symptom on a loop from one merely downstream of a loop or outside any loop."""
    if not isinstance(symptoms, list):
        raise ValueError("symptoms must be an array of node IDs")
    known = set(nodes)
    rows = []
    for symptom in symptoms:
        symptom = str(symptom).strip()
        if symptom not in known:
            raise ValueError(f"symptom {symptom!r} is not a declared node")
        on = [index for index, row in enumerate(cycle_rows) if symptom in row["nodes"]]
        if on:
            rows.append({"node": symptom, "classification": "on-loop", "cycles": on,
                         "meaning": "The symptom state is part of a closed influence chain; intervene on an edge inside that cycle."})
            continue
        feeding = [index for index, row in enumerate(cycle_rows)
                   if symptom in reachable_from(set(row["nodes"]), edges)]
        if feeding:
            rows.append({"node": symptom, "classification": "downstream-of-loop", "cycles": feeding,
                         "meaning": "The symptom repeats because an upstream loop repeats; editing the symptom alone does not change the loop."})
        else:
            rows.append({"node": symptom, "classification": "outside-any-loop", "cycles": [],
                         "meaning": "No declared cycle reaches this node; look for a repeated input, bottleneck or unrelated cause rather than feedback."})
    return rows


def analyse(spec):
    nodes, edges = parse(spec)
    cycles, truncated = find_cycles(nodes, edges)
    rows = [describe_cycle(cycle) for cycle in cycles]
    interventions = spec.get("interventions", [])
    if not isinstance(interventions, list):
        raise ValueError("interventions must be an array")
    edge_ids = {edge["id"] for edge in edges}
    intervention_rows = []
    for index, intervention in enumerate(interventions):
        if not isinstance(intervention, dict):
            raise ValueError(f"interventions[{index}] must be an object")
        edge_id = str(intervention.get("edge_id", ""))
        scale = finite(intervention.get("gain_scale"), f"interventions[{index}].gain_scale")
        if edge_id not in edge_ids or scale < 0:
            raise ValueError("intervention edge_id must exist and gain_scale be non-negative")
        affected = []
        for cycle_index, row in enumerate(rows):
            if edge_id in row["edge_ids"]:
                affected.append({"cycle": cycle_index,
                                 "old_gain_product": row["open_loop_gain_product"],
                                 "new_gain_product": row["open_loop_gain_product"] * scale,
                                 "broken": scale == 0})
        intervention_rows.append({"edge_id": edge_id, "gain_scale": scale, "affected_cycles": affected})
    symptom_rows = classify_symptoms(spec.get("symptoms", []), nodes, edges, rows)
    return {"cycles": rows, "interventions": intervention_rows,
            "symptoms": symptom_rows,
            "cycle_search_truncated": truncated,
            "interpretation_boundary": "Cycle sign and gain product describe the declared influence graph. They do not establish nonlinear stability or oscillation by themselves; delays, saturation, state equations and operating point still matter."}


def self_test():
    result = analyse({"nodes": ["error", "correction", "state"], "edges": [
        {"id": "e1", "from": "error", "to": "correction", "sign": 1, "gain": 2, "delay": 0.1},
        {"id": "e2", "from": "correction", "to": "state", "sign": 1, "gain": 0.5},
        {"id": "e3", "from": "state", "to": "error", "sign": -1, "gain": 1}],
        "interventions": [{"edge_id": "e1", "gain_scale": 0.25}]})
    assert len(result["cycles"]) == 1 and result["cycles"][0]["kind"] == "balancing"
    assert abs(result["interventions"][0]["affected_cycles"][0]["new_gain_product"] - 0.25) < 1e-12
    symptoms = analyse({"nodes": ["error", "correction", "state", "jitter", "render_queue", "late_frames"],
                        "edges": [
        {"id": "e1", "from": "error", "to": "correction", "sign": 1},
        {"id": "e2", "from": "correction", "to": "state", "sign": 1},
        {"id": "e3", "from": "state", "to": "error", "sign": -1},
        {"id": "e4", "from": "state", "to": "jitter", "sign": 1},
        {"id": "e5", "from": "render_queue", "to": "late_frames", "sign": 1}],
        "symptoms": ["state", "jitter", "late_frames"]})["symptoms"]
    assert [row["classification"] for row in symptoms] == ["on-loop", "downstream-of-loop", "outside-any-loop"]
    return {"status": "PASS", "kind": result["cycles"][0]["kind"],
            "symptom_classes": [row["classification"] for row in symptoms]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON signed feedback-graph specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)


if __name__ == "__main__":
    main()
