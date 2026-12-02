#!/usr/bin/env python3
"""Audit deformation influence weights for finite values, normalization, receiver limits and joint identity."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def finite(value, label):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"{label} must be finite")
    return parsed


def audit(spec):
    raw_joints = spec.get("joints")
    vertices = spec.get("vertices")
    if not isinstance(raw_joints, list) or not raw_joints:
        raise ValueError("joints must be a non-empty array")
    joints = [str(value).strip() for value in raw_joints]
    if any(not value for value in joints) or len(joints) != len(set(joints)):
        raise ValueError("joints must contain unique non-empty IDs")
    if not isinstance(vertices, list):
        raise ValueError("vertices must be an array")
    tolerance = finite(spec.get("sum_tolerance", 1e-4), "sum_tolerance")
    max_value = finite(spec.get("max_influences", 4), "max_influences")
    if tolerance < 0 or not max_value.is_integer() or max_value < 1:
        raise ValueError("sum_tolerance must be non-negative and max_influences an integer >= 1")
    max_influences = int(max_value)
    known = set(joints)
    non_normalized = []
    too_many = []
    unknown = []
    negative = []
    zero_support = []
    for i, vertex in enumerate(vertices):
        if not isinstance(vertex, dict):
            raise ValueError(f"vertices[{i}] must be an object")
        weights = vertex.get("weights")
        if not isinstance(weights, dict):
            raise ValueError(f"vertices[{i}].weights must be an object")
        parsed = {str(joint): finite(value, f"vertices[{i}].weights.{joint}") for joint, value in weights.items()}
        total = sum(parsed.values())
        if abs(total - 1.0) > tolerance:
            non_normalized.append({"vertex": i, "sum": total})
        active = [joint for joint, value in parsed.items() if abs(value) > tolerance]
        if len(active) > max_influences:
            too_many.append({"vertex": i, "count": len(active)})
        if not active:
            zero_support.append(i)
        for joint, value in parsed.items():
            if joint not in known:
                unknown.append({"vertex": i, "joint": joint})
            if value < 0:
                negative.append({"vertex": i, "joint": joint, "weight": value})
    return {"vertices": len(vertices), "non_normalized": non_normalized,
            "too_many_influences": too_many, "unknown_joints": unknown,
            "negative_weights": negative, "zero_support_vertices": zero_support,
            "pass": not any([non_normalized, too_many, unknown, negative, zero_support]),
            "interpretation_boundary": "Numerically valid weights do not establish good deformation. Stress poses remain the test of whether retained influences support the intended form."}


def self_test():
    result = audit({"joints": ["a", "b"], "vertices": [{"weights": {"a": 0.5, "b": 0.5}}]})
    assert result["pass"]
    return {"status": "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json", nargs="?")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else audit(json.loads(Path(args.json).read_text(encoding="utf-8"))) if args.json else parser.error("json required unless --self-test")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if args.self_test or result.get("pass", False) else 1


if __name__ == "__main__":
    raise SystemExit(main())
