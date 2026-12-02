#!/usr/bin/env python3
"""Compute a new local 4x4 transform that preserves an object's world transform across a parent-space switch."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def matrix(value, label):
    if not isinstance(value, list) or len(value) != 4 or any(not isinstance(row, list) or len(row) != 4 for row in value):
        raise ValueError(f"{label} must be a 4x4 array")
    out = [[float(x) for x in row] for row in value]
    if any(not math.isfinite(x) for row in out for x in row):
        raise ValueError(f"{label} must contain finite numbers")
    return out


def identity():
    return [[1.0 if r == c else 0.0 for c in range(4)] for r in range(4)]


def multiply(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4)] for r in range(4)]


def inverse(a):
    aug = [row[:] + ident for row, ident in zip(a, identity())]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) <= 1e-12:
            raise ValueError("new parent transform is singular")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        scale = aug[col][col]
        aug[col] = [x / scale for x in aug[col]]
        for row in range(4):
            if row == col:
                continue
            factor = aug[row][col]
            aug[row] = [x - factor * y for x, y in zip(aug[row], aug[col])]
    return [row[4:] for row in aug]


def max_error(a, b):
    return max(abs(x - y) for ra, rb in zip(a, b) for x, y in zip(ra, rb))


def solve(spec):
    world = matrix(spec.get("world_transform"), "world_transform")
    parent = matrix(spec.get("new_parent_world"), "new_parent_world")
    local = multiply(inverse(parent), world)
    reconstructed = multiply(parent, local)
    error = max_error(world, reconstructed)
    tolerance = float(spec.get("tolerance", 1e-9))
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be non-negative and finite")
    return {
        "new_local_transform": local,
        "reconstructed_world_transform": reconstructed,
        "max_abs_world_error": error,
        "within_tolerance": error <= tolerance,
        "interpretation_boundary": "This preserves the sampled world transform at the switch frame. Velocity, constraint state and the correct artistic space still require explicit handling."
    }


def self_test():
    parent = [[1, 0, 0, 5], [0, 1, 0, 2], [0, 0, 1, 0], [0, 0, 0, 1]]
    world = [[1, 0, 0, 8], [0, 1, 0, 4], [0, 0, 1, 1], [0, 0, 0, 1]]
    result = solve({"world_transform": world, "new_parent_world": parent})
    assert result["within_tolerance"]
    assert abs(result["new_local_transform"][0][3] - 3) < 1e-12
    assert abs(result["new_local_transform"][1][3] - 2) < 1e-12
    return {"status": "PASS", "error": result["max_abs_world_error"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON transform specification")
    parser.add_argument("--output")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else solve(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
