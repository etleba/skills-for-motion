#!/usr/bin/env python3
"""Measure bounded numeric temporal drift, descriptor mismatch and loop endpoint difference."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def finite_vector(value, label):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must be a non-empty numeric array")
    out = []
    for i, item in enumerate(value):
        if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(float(item)):
            raise ValueError(f"{label}[{i}] must be finite numeric")
        out.append(float(item))
    return out


def distance(a, b):
    if len(a) != len(b):
        raise ValueError("vector dimensions must match")
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def finite_scalar(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be finite numeric")
    return float(value)


def static_drift(spec: dict) -> dict:
    points = spec.get("points") if isinstance(spec, dict) else None
    if not isinstance(points, list) or len(points) < 2:
        raise ValueError("static-drift requires at least two points")
    vectors = [finite_vector(row.get("value"), f"points[{i}].value") if isinstance(row, dict) else finite_vector(row, f"points[{i}]") for i, row in enumerate(points)]
    values = [distance(vectors[0], row) for row in vectors]
    return {"status": "PASS", "operation": "static-drift", "from_first": values,
            "max_from_first": max(values)}

def descriptor(spec: dict) -> dict:
    reference = spec.get("reference") if isinstance(spec, dict) else None
    candidate = spec.get("candidate") if isinstance(spec, dict) else None
    if not isinstance(reference, list) or not isinstance(candidate, list) or len(reference) != len(candidate) or not reference:
        raise ValueError("descriptor requires equal non-empty reference/candidate arrays")
    distances = []
    for i, (left, right) in enumerate(zip(reference, candidate)):
        distances.append(distance(finite_vector(left, f"reference[{i}]"), finite_vector(right, f"candidate[{i}]")))
    return {"status": "PASS", "operation": "descriptor", "distances": distances,
            "mean_distance": sum(distances) / len(distances), "max_distance": max(distances)}


def loop(spec: dict) -> dict:
    if not isinstance(spec, dict) or not isinstance(spec.get("first"), dict) or not isinstance(spec.get("last"), dict):
        raise ValueError("loop requires first and last objects")
    first, last = spec["first"], spec["last"]
    fields = spec.get("fields")
    if not isinstance(fields, list) or not fields or not all(isinstance(x, str) and x for x in fields):
        raise ValueError("fields must be a non-empty string array")
    if len(set(fields)) != len(fields):
        raise ValueError("fields must be unique")
    weights = spec.get("weights", {})
    if not isinstance(weights, dict):
        raise ValueError("weights must be an object")
    rows, total = [], 0.0
    for field in fields:
        if field not in first or field not in last:
            raise ValueError(f"loop field missing: {field}")
        left, right = first[field], last[field]
        if isinstance(left, list) and isinstance(right, list):
            delta = distance(finite_vector(left, field), finite_vector(right, field))
        elif isinstance(left, (int, float)) and isinstance(right, (int, float)) and not isinstance(left, bool) and not isinstance(right, bool):
            delta = abs(finite_scalar(left, f"first.{field}") - finite_scalar(right, f"last.{field}"))
        else:
            delta = 0.0 if left == right else 1.0
        weight = weights.get(field, 1.0)
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or weight < 0 or not math.isfinite(float(weight)):
            raise ValueError(f"weight for {field} must be finite and >= 0")
        rows.append({"field": field, "difference": delta, "weight": float(weight)})
        total += float(weight) * delta
    return {"status": "PASS", "operation": "loop", "fields": rows, "weighted_difference": total,
            "interpretation": "Endpoint difference is a seam diagnostic; it does not measure velocity, phase or narrative continuity."}

def self_test() -> dict:
    a = static_drift({"points": [[0, 0, 0], [0.1, 0, 0]]})
    b = descriptor({"reference": [[0, 0], [1, 1]], "candidate": [[0, 0], [1, 2]]})
    c = loop({"first": {"p": [0, 0], "count": 2}, "last": {"p": [0, 0], "count": 2},
              "fields": ["p", "count"]})
    checks = {"static": abs(a["max_from_first"] - 0.1) < 1e-12,
              "descriptor": b["max_distance"] == 1.0,
              "loop": c["weighted_difference"] == 0.0}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", nargs="?", choices=["static-drift", "descriptor", "loop"])
    parser.add_argument("input", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.operation or not args.input:
                parser.error("operation and input JSON are required unless --self-test is used")
            spec = json.loads(Path(args.input).read_text(encoding="utf-8"))
            result = {"static-drift": static_drift, "descriptor": descriptor, "loop": loop}[args.operation](spec)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 0 if result.get("status") == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError, TypeError, OverflowError) as exc:
        print(json.dumps({"status": "FAIL", "operation": args.operation or "temporal-consistency-lab",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
