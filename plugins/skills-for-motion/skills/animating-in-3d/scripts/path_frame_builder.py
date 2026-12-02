#!/usr/bin/env python3
"""Build parallel-transport orientation frames along a sampled 3D path."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


def vec(v, label):
    if not isinstance(v, list) or len(v) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    out = [float(x) for x in v]
    if any(not math.isfinite(x) for x in out):
        raise ValueError(f"{label} must be finite")
    return out


def add(a, b): return [a[i] + b[i] for i in range(3)]
def sub(a, b): return [a[i] - b[i] for i in range(3)]
def mul(a, s): return [x * s for x in a]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def norm(a): return math.sqrt(dot(a, a))


def unit(a, label="vector"):
    n = norm(a)
    if n <= 1e-12:
        raise ValueError(f"{label} has zero length")
    return mul(a, 1.0 / n)


def rodrigues(v, axis, angle):
    k = unit(axis, "rotation axis")
    c = math.cos(angle); s = math.sin(angle)
    return add(add(mul(v, c), mul(cross(k, v), s)), mul(k, dot(k, v) * (1 - c)))


def fallback_axis(tangent):
    basis = min(([1.0,0,0], [0,1.0,0], [0,0,1.0]), key=lambda a: abs(dot(a, tangent)))
    return unit(cross(tangent, basis), "fallback axis")


def tangents(points, closed):
    n = len(points)
    out = []
    for i in range(n):
        if closed and i == 0:
            delta = sub(points[1], points[-2])
        elif closed and i == n - 1:
            delta = sub(points[1], points[-2])
        elif i == 0:
            delta = sub(points[1], points[0])
        elif i == n - 1:
            delta = sub(points[-1], points[-2])
        else:
            delta = sub(points[i + 1], points[i - 1])
        out.append(unit(delta, f"tangent[{i}]"))
    return out


def initial_normal(tangent, reference):
    projected = sub(reference, mul(tangent, dot(reference, tangent)))
    if norm(projected) <= 1e-10:
        projected = fallback_axis(tangent)
    return unit(projected, "initial normal")


def transport(normal, old_t, new_t):
    c = max(-1.0, min(1.0, dot(old_t, new_t)))
    axis = cross(old_t, new_t)
    s = norm(axis)
    if s <= 1e-10:
        moved = normal if c > 0 else rodrigues(normal, fallback_axis(old_t), math.pi)
    else:
        moved = rodrigues(normal, axis, math.atan2(s, c))
    moved = sub(moved, mul(new_t, dot(moved, new_t)))
    return unit(moved, "transported normal")


def signed_angle(a, b, axis):
    aa = unit(a); bb = unit(b); k = unit(axis)
    return math.atan2(dot(k, cross(aa, bb)), max(-1.0, min(1.0, dot(aa, bb))))


def build(spec):
    raw = spec.get("points")
    if not isinstance(raw, list) or len(raw) < 3:
        raise ValueError("points must contain at least three 3D points")
    points = [vec(p, f"points[{i}]") for i, p in enumerate(raw)]
    closed = bool(spec.get("closed", False))
    closure_tolerance = float(spec.get("closure_tolerance", 1e-6))
    if not math.isfinite(closure_tolerance) or closure_tolerance < 0:
        raise ValueError("closure_tolerance must be finite and non-negative")
    if closed and norm(sub(points[0], points[-1])) > closure_tolerance:
        raise ValueError("closed path must repeat its first point at the end")
    tangent = tangents(points, closed)
    reference = vec(spec.get("reference_up", [0, 1, 0]), "reference_up")
    normals = [initial_normal(tangent[0], reference)]
    for i in range(1, len(points)):
        normals.append(transport(normals[-1], tangent[i - 1], tangent[i]))

    closure_twist = 0.0
    if closed:
        closure_twist = signed_angle(normals[-1], normals[0], tangent[0])
        if spec.get("correct_closed_twist", True):
            denom = max(1, len(points) - 1)
            normals = [rodrigues(n, tangent[i], closure_twist * i / denom) for i, n in enumerate(normals)]

    rolls = spec.get("roll_degrees", 0.0)
    if isinstance(rolls, list):
        if len(rolls) != len(points):
            raise ValueError("roll_degrees list must match point count")
        roll_values = [float(x) for x in rolls]
    else:
        roll_values = [float(rolls)] * len(points)
    if any(not math.isfinite(x) for x in roll_values):
        raise ValueError("roll_degrees must be finite")

    frames = []
    for i, (p, t, n, roll) in enumerate(zip(points, tangent, normals, roll_values)):
        if abs(roll) > 1e-12:
            n = rodrigues(n, t, math.radians(roll))
        b = unit(cross(t, n), "binormal")
        n = unit(cross(b, t), "normal")
        frames.append({"index": i, "position": p, "tangent": t, "normal": n, "binormal": b, "roll_degrees": roll})
    return {"frames": frames, "closed": closed, "closure_twist_before_correction_deg": math.degrees(closure_twist),
            "interpretation_boundary": "Parallel transport supplies a stable geometric frame. Camera framing, object bank and authored orientation remain design choices."}


def self_test():
    result = build({
        "points": [[0,0,0], [1,0,0], [1,1,0], [0,1,0], [0,0,0]],
        "reference_up": [0,0,1],
        "closed": True,
    })
    assert len(result["frames"]) == 5
    for frame in result["frames"]:
        assert abs(dot(frame["tangent"], frame["normal"])) < 1e-9
        assert abs(dot(frame["tangent"], frame["binormal"])) < 1e-9
    assert dot(result["frames"][0]["normal"], result["frames"][-1]["normal"]) > 0.999999
    return {"status": "PASS", "closure_twist_deg": result["closure_twist_before_correction_deg"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON path specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else build(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
