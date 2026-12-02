#!/usr/bin/env python3
"""Measure positional, tangent and curvature continuity at cubic Bezier joins."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


def finite(value, label):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"{label} must be finite")
    return parsed

def vec(value, label):
    if not isinstance(value, list) or len(value) not in (2, 3):
        raise ValueError(f"{label} must be a 2D or 3D vector")
    out = [float(x) for x in value]
    if any(not math.isfinite(x) for x in out):
        raise ValueError(f"{label} must be finite")
    return out


def sub(a, b): return [x - y for x, y in zip(a, b)]
def mul(a, s): return [x * s for x in a]
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def norm(a): return math.sqrt(dot(a, a))


def cross_norm(a, b):
    if len(a) == 2:
        return abs(a[0] * b[1] - a[1] * b[0])
    c = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    return norm(c)


def derivative_end(points, at_end):
    return mul(sub(points[3], points[2]), 3) if at_end else mul(sub(points[1], points[0]), 3)


def second_derivative_end(points, at_end):
    if at_end:
        return mul([points[3][i] - 2 * points[2][i] + points[1][i] for i in range(len(points[0]))], 6)
    return mul([points[2][i] - 2 * points[1][i] + points[0][i] for i in range(len(points[0]))], 6)


def curvature(d1, d2):
    speed = norm(d1)
    return math.inf if speed <= 1e-12 else cross_norm(d1, d2) / (speed ** 3)


def angle_deg(a, b):
    na, nb = norm(a), norm(b)
    if na <= 1e-12 or nb <= 1e-12:
        return None
    cosine = max(-1.0, min(1.0, dot(a, b) / (na * nb)))
    return math.degrees(math.acos(cosine))


def cubic(value, label):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError(f"{label} must contain four control points")
    points = [vec(point, f"{label}[{i}]") for i, point in enumerate(value)]
    if len({len(point) for point in points}) != 1:
        raise ValueError("Bezier control points must share a dimension")
    return points


def analyse(spec):
    left = cubic(spec.get("left"), "left")
    right = cubic(spec.get("right"), "right")
    if len(left[0]) != len(right[0]):
        raise ValueError("both curves must share a dimension")
    position_error = norm(sub(left[3], right[0]))
    dl = derivative_end(left, True)
    dr = derivative_end(right, False)
    ddl = second_derivative_end(left, True)
    ddr = second_derivative_end(right, False)
    tangent_angle = angle_deg(dl, dr)
    derivative_error = norm(sub(dl, dr))
    left_curvature = curvature(dl, ddl)
    right_curvature = curvature(dr, ddr)
    curvature_error = abs(left_curvature - right_curvature)
    pos_tol = finite(spec.get("position_tolerance", 1e-6), "position_tolerance")
    angle_tol = finite(spec.get("tangent_angle_tolerance_deg", 0.1), "tangent_angle_tolerance_deg")
    derivative_tol = finite(spec.get("derivative_tolerance", 1e-6), "derivative_tolerance")
    curvature_tol = finite(spec.get("curvature_tolerance", 1e-5), "curvature_tolerance")
    if min(pos_tol, angle_tol, derivative_tol, curvature_tol) < 0:
        raise ValueError("continuity tolerances must be non-negative")
    c0 = position_error <= pos_tol
    g1 = c0 and tangent_angle is not None and tangent_angle <= angle_tol
    c1 = g1 and derivative_error <= derivative_tol
    c2 = c1 and curvature_error <= curvature_tol
    return {"position_error": position_error, "tangent_angle_deg": tangent_angle,
            "derivative_error": derivative_error, "left_curvature": left_curvature,
            "right_curvature": right_curvature, "curvature_error": curvature_error,
            "continuity": {"C0": c0, "G1": g1, "C1": c1, "C2_curvature_match": c2},
            "interpretation_boundary": "A numeric join classification does not decide whether a lower-continuity corner is visually wrong. Reflection and silhouette review remain required."}


def self_test():
    result = analyse({
        "left": [[0, 0], [1, 0], [2, 0], [3, 0]],
        "right": [[3, 0], [4, 0], [5, 0], [6, 0]],
    })
    assert result["continuity"]["C0"]
    assert result["continuity"]["G1"]
    assert result["continuity"]["C1"]
    assert result["continuity"]["C2_curvature_match"]
    return {"status": "PASS", "continuity": result["continuity"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON Bezier join specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else analyse(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
