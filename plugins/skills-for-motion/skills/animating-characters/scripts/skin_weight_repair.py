#!/usr/bin/env python3
"""Validate, prune and renormalise deformation influence weights."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _schema_check import require_valid


def finite_number(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def read_vertices(spec):
    raw = spec.get("vertices", spec.get("weights"))
    if isinstance(raw, dict):
        return [{"id": str(key), "weights": value} for key, value in raw.items()]
    if isinstance(raw, list):
        return raw
    raise ValueError("vertices or weights must be an object or array")


def normalise(weights):
    total = sum(weights.values())
    if total <= 0:
        raise ValueError("cannot normalise zero total influence")
    return {joint: value / total for joint, value in weights.items()}


def repair_vertex(vertex, valid, max_influences, min_weight, fallback_joint):
    ident = str(vertex.get("id", ""))
    raw = vertex.get("weights")
    if not ident or not isinstance(raw, dict):
        raise ValueError("each vertex requires id and weights object")
    original = {}
    removed_invalid = []
    removed_small = []
    for joint, value in raw.items():
        weight = finite_number(value, f"{ident}.{joint}")
        original[str(joint)] = weight
        if joint not in valid:
            removed_invalid.append(str(joint))
            continue
        if weight < 0:
            raise ValueError(f"negative weight at {ident}.{joint}")
        if weight < min_weight:
            removed_small.append(str(joint))

    kept = {joint: value for joint, value in original.items()
            if joint in valid and value >= min_weight and value > 0}
    pruned = []
    if len(kept) > max_influences:
        ordered = sorted(kept.items(), key=lambda item: (-item[1], item[0]))
        keep_names = {joint for joint, _ in ordered[:max_influences]}
        pruned = sorted(set(kept) - keep_names)
        kept = {joint: value for joint, value in kept.items() if joint in keep_names}

    if not kept:
        if fallback_joint is None:
            raise ValueError(f"{ident} has no valid influence after repair")
        if fallback_joint not in valid:
            raise ValueError("fallback_joint is not a valid joint")
        kept = {fallback_joint: 1.0}
        fallback_used = True
    else:
        kept = normalise(kept)
        fallback_used = False

    original_valid = {joint: max(0.0, value) for joint, value in original.items() if joint in valid}
    if sum(original_valid.values()) > 0:
        original_valid = normalise(original_valid)
    all_joints = set(original_valid) | set(kept)
    l1_change = sum(abs(original_valid.get(j, 0.0) - kept.get(j, 0.0)) for j in all_joints)
    return {
        "id": ident,
        "weights": dict(sorted(kept.items())),
        "removed_invalid": sorted(removed_invalid),
        "removed_below_threshold": sorted(removed_small),
        "pruned_for_limit": pruned,
        "fallback_used": fallback_used,
        "l1_weight_change": l1_change,
    }


def solve(spec):
    valid = {str(x) for x in spec.get("valid_joints", [])}
    if not valid:
        raise ValueError("valid_joints must be a non-empty array")
    max_influences = int(spec.get("max_influences", 4))
    min_weight = finite_number(spec.get("min_weight", 0.0), "min_weight")
    if max_influences < 1 or min_weight < 0:
        raise ValueError("max_influences must be >= 1 and min_weight non-negative")
    fallback_joint = spec.get("fallback_joint")
    if fallback_joint is not None:
        fallback_joint = str(fallback_joint)
    repaired = [repair_vertex(v, valid, max_influences, min_weight, fallback_joint)
                for v in read_vertices(spec)]
    changed = [row["id"] for row in repaired if
               row["removed_invalid"] or row["removed_below_threshold"] or
               row["pruned_for_limit"] or row["fallback_used"] or row["l1_weight_change"] > 1e-12]
    return {
        "vertices": repaired,
        "changed_vertices": changed,
        "max_influences": max_influences,
        "min_weight": min_weight,
        "interpretation_boundary": "Valid sums and influence limits do not prove good deformation. Stress-pose review remains required after repair."
    }


def self_test():
    result = solve({
        "valid_joints": ["hip", "knee", "ankle"],
        "max_influences": 2,
        "min_weight": 0.05,
        "vertices": [{"id": "v0", "weights": {"hip": 0.5, "knee": 0.3, "ankle": 0.1, "bad": 0.1}}],
    })
    row = result["vertices"][0]
    assert set(row["weights"]) == {"hip", "knee"}
    assert abs(sum(row["weights"].values()) - 1.0) < 1e-12
    assert row["removed_invalid"] == ["bad"]
    return {"status": "PASS", "weights": row["weights"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON weight specification")
    parser.add_argument("--output", help="optional JSON output path")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    elif args.input:
        spec = json.loads(Path(args.input).read_text(encoding="utf-8"))
        require_valid(spec, "skin-weight-repair.schema.json")
        result = solve(spec)
    else:
        parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
