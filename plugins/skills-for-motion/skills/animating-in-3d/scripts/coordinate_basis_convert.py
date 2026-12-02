#!/usr/bin/env python3
"""Convert points, vectors, normals and 4x4 transforms through one explicit 3D basis and unit change."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


def finite(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def mat(value, n, label):
    if not isinstance(value, list) or len(value) != n or any(not isinstance(row, list) or len(row) != n for row in value):
        raise ValueError(f"{label} must be {n}x{n}")
    return [[finite(x, label) for x in row] for row in value]


def vec(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    return [finite(x, label) for x in value]


def eye(n):
    return [[1.0 if r == c else 0.0 for c in range(n)] for r in range(n)]


def mmul(a, b):
    return [[sum(a[r][k] * b[k][c] for k in range(len(b))) for c in range(len(b[0]))] for r in range(len(a))]


def mvec(a, v):
    return [sum(a[r][c] * v[c] for c in range(len(v))) for r in range(len(a))]


def inverse(a):
    n = len(a)
    aug = [row[:] + ident for row, ident in zip(a, eye(n))]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) <= 1e-12:
            raise ValueError("basis/transform is singular")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        scale = aug[col][col]
        aug[col] = [x / scale for x in aug[col]]
        for row in range(n):
            if row == col:
                continue
            factor = aug[row][col]
            aug[row] = [x - factor * y for x, y in zip(aug[row], aug[col])]
    return [row[n:] for row in aug]


def transpose(a):
    return [list(row) for row in zip(*a)]


def normalize(v):
    length = math.sqrt(sum(x * x for x in v))
    if length <= 1e-12:
        raise ValueError("cannot normalize zero vector")
    return [x / length for x in v]


def homogeneous(basis, scale):
    h = eye(4)
    for r in range(3):
        for c in range(3):
            h[r][c] = basis[r][c] * scale
    return h


def convert(spec):
    basis = mat(spec.get("basis"), 3, "basis")
    scale = finite(spec.get("unit_scale", 1.0), "unit_scale")
    if scale <= 0:
        raise ValueError("unit_scale must be positive")
    inv_basis = inverse(basis)
    normal_matrix = transpose(inv_basis)
    h = homogeneous(basis, scale)
    h_inv = inverse(h)
    out = {"unit_scale": scale, "basis": basis}

    if "points" in spec:
        out["points"] = [[scale * x for x in mvec(basis, vec(p, f"points[{i}]"))] for i, p in enumerate(spec["points"])]
    if "vectors" in spec:
        vector_scale = scale if spec.get("scale_vectors", False) else 1.0
        out["vectors"] = [[vector_scale * x for x in mvec(basis, vec(v, f"vectors[{i}]"))] for i, v in enumerate(spec["vectors"])]
    if "normals" in spec:
        out["normals"] = [normalize(mvec(normal_matrix, vec(v, f"normals[{i}]"))) for i, v in enumerate(spec["normals"])]
    if "transforms" in spec:
        converted = []
        for i, value in enumerate(spec["transforms"]):
            source = mat(value, 4, f"transforms[{i}]")
            converted.append(mmul(mmul(h, source), h_inv))
        out["transforms"] = converted
    if not any(k in out for k in ("points", "vectors", "normals", "transforms")):
        raise ValueError("provide points, vectors, normals or transforms")
    out["interpretation_boundary"] = "Basis conversion is mechanical. Scene semantics still require checking winding, constraints, bind/rest state, camera and nested animation after conversion."
    return out


def self_test():
    basis = [[1, 0, 0], [0, 0, 1], [0, 1, 0]]
    source_transform = [[1, 0, 0, 2], [0, 1, 0, 3], [0, 0, 1, 4], [0, 0, 0, 1]]
    result = convert({
        "basis": basis,
        "unit_scale": 100,
        "points": [[1, 2, 3]],
        "normals": [[0, 1, 0]],
        "transforms": [source_transform],
    })
    assert result["points"][0] == [100.0, 300.0, 200.0]
    assert result["normals"][0] == [0.0, 0.0, 1.0]
    assert result["transforms"][0][0][3] == 200.0
    assert result["transforms"][0][1][3] == 400.0
    assert result["transforms"][0][2][3] == 300.0
    return {"status": "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON conversion specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else convert(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
