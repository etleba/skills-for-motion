#!/usr/bin/env python3
"""Validate and schedule a finite acyclic generation/control event graph."""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict, deque
from pathlib import Path


def finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    nodes = spec.get("nodes")
    edges = spec.get("edges")
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("nodes must be a non-empty array")
    if not isinstance(edges, list):
        raise ValueError("edges must be an array")
    ids = []
    for i, node in enumerate(nodes):
        if not isinstance(node, dict) or not isinstance(node.get("id"), str) or not node["id"]:
            raise ValueError(f"nodes[{i}] requires a non-empty id")
        if node["id"] in ids:
            raise ValueError(f"duplicate node id: {node['id']}")
        ids.append(node["id"])
    outgoing = defaultdict(list)
    indegree = {ident: 0 for ident in ids}
    parsed_edges = []
    seen_edges = set()
    for i, edge in enumerate(edges):
        if not isinstance(edge, dict):
            raise ValueError(f"edges[{i}] must be an object")
        left, right = edge.get("from"), edge.get("to")
        if left not in indegree or right not in indegree:
            raise ValueError(f"edges[{i}] references an unknown node")
        key = (left, right, str(edge.get("event", "")))
        if key in seen_edges:
            raise ValueError(f"duplicate edge: {key}")
        seen_edges.add(key)
        lag = finite(edge.get("min_lag_s", 0.0), f"edges[{i}].min_lag_s")
        if lag < 0:
            raise ValueError(f"edges[{i}].min_lag_s must be >= 0")
        outgoing[left].append((right, lag))
        indegree[right] += 1
        parsed_edges.append({"from": left, "to": right, "event": edge.get("event"),
                             "min_lag_s": lag})
    queue = deque(sorted(k for k, value in indegree.items() if value == 0))
    order = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for nxt, _ in outgoing[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(ids):
        raise ValueError("graph contains a cycle")
    earliest = {ident: 0.0 for ident in ids}
    for node in order:
        for nxt, lag in outgoing[node]:
            earliest[nxt] = max(earliest[nxt], earliest[node] + lag)
    return {"status": "PASS", "operation": "interaction-graph",
            "topological_order": order, "earliest_s": earliest,
            "edges": parsed_edges,
            "interpretation": "This schedules declared dependency lags. It does not measure model latency or author interaction semantics."}


def self_test() -> dict:
    result = analyse({"nodes": [{"id": "request"}, {"id": "result"}, {"id": "display"}],
                      "edges": [{"from": "request", "to": "result", "min_lag_s": 1.0},
                                {"from": "result", "to": "display", "min_lag_s": 0.1}]})
    checks = {"order": result["topological_order"] == ["request", "result", "display"],
              "lag": abs(result["earliest_s"]["display"] - 1.1) < 1e-12}
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.input:
                parser.error("input JSON is required unless --self-test is used")
            result = analyse(json.loads(Path(args.input).read_text(encoding="utf-8")))
        text = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if result.get("status") == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "interaction-graph", "error": str(exc)},
                         indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
