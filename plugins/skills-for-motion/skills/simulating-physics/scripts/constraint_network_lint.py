#!/usr/bin/env python3
"""Inspect simulation constraint graphs for invalid relations, conflicts, support components and degree concentration."""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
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


def node_ids(raw):
    if not isinstance(raw, list) or not raw:
        raise ValueError("nodes must be a non-empty array")
    ids = [str(item.get("id") if isinstance(item, dict) else item).strip() for item in raw]
    if any(not ident for ident in ids) or len(ids) != len(set(ids)):
        raise ValueError("node IDs must be unique non-empty strings")
    return ids


def parse_constraints(raw):
    if not isinstance(raw, list) or not raw:
        raise ValueError("constraints must be a non-empty array")
    rows = []
    ids = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"constraints[{index}] must be an object")
        ident = str(item.get("id", f"constraint:{index}")).strip()
        kind = str(item.get("type", "distance")).strip()
        endpoints = item.get("endpoints")
        if endpoints is None and "a" in item and "b" in item:
            endpoints = [item["a"], item["b"]]
        if not isinstance(endpoints, list) or len(endpoints) < 2:
            raise ValueError(f"constraints[{index}] needs at least two endpoints")
        endpoints = [str(value).strip() for value in endpoints]
        if not ident or ident in ids or not kind or any(not value for value in endpoints):
            raise ValueError(f"constraints[{index}] has invalid id/type/endpoints")
        ids.add(ident)
        target = item.get("target")
        target = None if target is None else finite(target, f"{ident}.target")
        order = item.get("order")
        if order is not None:
            order_value = finite(order, f"{ident}.order")
            if not order_value.is_integer():
                raise ValueError("constraint order must be an integer")
            order = int(order_value)
        rows.append({"id": ident, "type": kind, "endpoints": endpoints,
                     "target": target, "order": order})
    return rows


def components(nodes, constraints):
    graph = {node: set() for node in nodes}
    for constraint in constraints:
        endpoints = [node for node in constraint["endpoints"] if node in graph]
        for node in endpoints:
            graph[node].update(other for other in endpoints if other != node)
    remaining = set(nodes)
    groups = []
    while remaining:
        start = remaining.pop()
        stack = [start]
        group = {start}
        while stack:
            current = stack.pop()
            neighbours = graph[current] & remaining
            remaining -= neighbours
            group |= neighbours
            stack.extend(neighbours)
        groups.append(sorted(group))
    return sorted(groups, key=lambda group: (-len(group), group))


def analyse(spec):
    nodes = node_ids(spec.get("nodes"))
    constraints = parse_constraints(spec.get("constraints"))
    known = set(nodes)
    errors, warnings = [], []
    degree = {node: 0 for node in nodes}
    relation_groups = defaultdict(list)
    for constraint in constraints:
        missing = [node for node in constraint["endpoints"] if node not in known]
        if missing:
            errors.append({"code": "missing-endpoint", "constraint": constraint["id"], "nodes": missing})
        if len(set(constraint["endpoints"])) != len(constraint["endpoints"]):
            errors.append({"code": "repeated-endpoint", "constraint": constraint["id"]})
        for node in set(constraint["endpoints"]) & known:
            degree[node] += 1
        key = (constraint["type"], tuple(sorted(constraint["endpoints"])))
        relation_groups[key].append(constraint)

    for (kind, endpoints), rows in relation_groups.items():
        if len(rows) <= 1:
            continue
        targets = {row["target"] for row in rows if row["target"] is not None}
        if len(targets) > 1:
            errors.append({"code": "conflicting-targets", "type": kind, "endpoints": list(endpoints),
                           "constraints": [row["id"] for row in rows], "targets": sorted(targets)})
        else:
            warnings.append({"code": "duplicate-relation", "type": kind, "endpoints": list(endpoints),
                             "constraints": [row["id"] for row in rows]})
    threshold = spec.get("high_degree_threshold")
    threshold = None if threshold is None else finite(threshold, "high_degree_threshold")
    if threshold is not None and (not threshold.is_integer() or threshold < 1):
        raise ValueError("high_degree_threshold must be an integer >= 1")
    high_degree = [] if threshold is None else [{"node": node, "degree": value} for node, value in degree.items() if value >= threshold]
    if high_degree:
        warnings.append({"code": "high-degree-region", "nodes": high_degree})
    groups = components(nodes, constraints)
    if len(groups) > 1:
        warnings.append({"code": "disconnected-support", "components": groups})
    ordered = [row for row in constraints if row["order"] is not None]
    order_clusters = []
    for node in nodes:
        attached = sorted((row["order"], row["id"]) for row in ordered if node in row["endpoints"])
        if len(attached) > 1:
            order_clusters.append({"node": node, "ordered_constraints": attached})
    return {"node_degree": degree, "components": groups,
            "order_sensitive_clusters": order_clusters,
            "errors": errors, "warnings": warnings,
            "status": "FAIL" if errors else ("WARN" if warnings else "PASS"),
            "interpretation_boundary": "Graph structure can locate likely coupled or ordering-sensitive regions. It does not decide whether a closed cycle is wrong or whether the numerical solver converges; inspect residuals and the smallest failing constraint interaction.",
            }


def self_test():
    good = analyse({"nodes": ["a","b","c"], "constraints": [
        {"id": "ab", "type": "distance", "endpoints": ["a","b"], "target": 1},
        {"id": "bc", "type": "distance", "endpoints": ["b","c"], "target": 1}]})
    assert good["status"] == "PASS"
    bad = analyse({"nodes": ["a","b"], "constraints": [
        {"id": "one", "type": "distance", "endpoints": ["a","b"], "target": 1},
        {"id": "two", "type": "distance", "endpoints": ["a","b"], "target": 2}]})
    assert bad["status"] == "FAIL" and bad["errors"][0]["code"] == "conflicting-targets"
    return {"status": "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON constraint-network specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)
    return 1 if result.get("status") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
