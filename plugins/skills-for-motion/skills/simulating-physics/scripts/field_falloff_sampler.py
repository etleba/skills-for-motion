#!/usr/bin/env python3
"""Evaluate bounded uniform, radial and vortex vector fields at explicit 3D sample points."""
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


def vec3(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    return [finite(x, label) for x in value]


def add(a, b): return [a[i] + b[i] for i in range(3)]
def sub(a, b): return [a[i] - b[i] for i in range(3)]
def mul(a, scalar): return [x * scalar for x in a]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def norm(a): return math.sqrt(dot(a, a))


def unit(value, label):
    length = norm(value)
    if length <= 1e-12:
        raise ValueError(f"{label} must be non-zero")
    return mul(value, 1.0 / length)


def modulation(field, time):
    mod = field.get("modulation")
    if mod is None:
        return 1.0
    if not isinstance(mod, dict):
        raise ValueError("modulation must be an object")
    frequency = finite(mod.get("frequency_hz", 0), "modulation.frequency_hz")
    phase = math.radians(finite(mod.get("phase_deg", 0), "modulation.phase_deg"))
    bias = finite(mod.get("bias", 0), "modulation.bias")
    amplitude = finite(mod.get("amplitude", 1), "modulation.amplitude")
    if frequency < 0:
        raise ValueError("modulation.frequency_hz must be non-negative")
    return bias + amplitude * math.sin(2 * math.pi * frequency * time + phase)


def envelope(field, time):
    """Piecewise-linear influence ramp from [[time, value], ...]; held at its first/last value."""
    keys = field.get("envelope")
    if keys is None:
        return 1.0
    if not isinstance(keys, list) or not keys:
        raise ValueError("envelope must be a non-empty array of [time, value] pairs")
    rows = []
    for index, key in enumerate(keys):
        if not isinstance(key, list) or len(key) != 2:
            raise ValueError(f"envelope[{index}] must be [time, value]")
        rows.append((finite(key[0], f"envelope[{index}].time"), finite(key[1], f"envelope[{index}].value")))
    if any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("envelope times must strictly increase")
    if time <= rows[0][0]:
        return rows[0][1]
    if time >= rows[-1][0]:
        return rows[-1][1]
    for (t0, v0), (t1, v1) in zip(rows, rows[1:]):
        if t0 <= time <= t1:
            return v0 + (v1 - v0) * (time - t0) / (t1 - t0)
    raise RuntimeError("unreachable envelope state")


def falloff(distance, radius, exponent):
    if radius is None:
        return 1.0
    if distance >= radius:
        return 0.0
    return max(0.0, 1.0 - distance / radius) ** exponent


def evaluate_field(field, point, time):
    if not isinstance(field, dict):
        raise ValueError("fields must contain objects")
    kind = str(field.get("type", ""))
    strength = finite(field.get("strength", 1), "field.strength") * modulation(field, time) * envelope(field, time)
    if kind == "uniform":
        return mul(unit(vec3(field.get("direction"), "field.direction"), "field.direction"), strength)

    centre = vec3(field.get("centre", [0,0,0]), "field.centre")
    radial = sub(point, centre)
    distance = norm(radial)
    radius = field.get("radius")
    radius = None if radius is None else finite(radius, "field.radius")
    exponent = finite(field.get("exponent", 1), "field.exponent")
    if radius is not None and radius <= 0 or exponent <= 0:
        raise ValueError("field radius/exponent must be positive")
    weight = falloff(distance, radius, exponent)
    if kind in {"attract", "repel"}:
        if distance <= 1e-12:
            return [0.0, 0.0, 0.0]
        direction = unit(radial, "radial direction")
        if kind == "attract":
            direction = mul(direction, -1)
        return mul(direction, strength * weight)
    if kind == "vortex":
        axis = unit(vec3(field.get("axis", [0,0,1]), "field.axis"), "field.axis")
        axial = mul(axis, dot(radial, axis))
        planar = sub(radial, axial)
        if norm(planar) <= 1e-12:
            return [0.0, 0.0, 0.0]
        return mul(unit(cross(axis, planar), "vortex tangent"), strength * weight)
    raise ValueError("field type must be uniform, attract, repel or vortex")


def sample_points(points, fields, time):
    rows = []
    for index, point in enumerate(points):
        contributions = [evaluate_field(field, point, time) for field in fields]
        resultant = [sum(value[axis] for value in contributions) for axis in range(3)]
        rows.append({"index": index, "point": point, "contributions": contributions,
                     "resultant": resultant, "magnitude": norm(resultant)})
    return rows


def run(spec):
    points = spec.get("points")
    fields = spec.get("fields")
    if not isinstance(points, list) or not points or not isinstance(fields, list) or not fields:
        raise ValueError("points and fields must be non-empty arrays")
    points = [vec3(point, f"points[{i}]") for i, point in enumerate(points)]
    times = spec.get("times")
    if times is not None:
        if not isinstance(times, list) or not times:
            raise ValueError("times must be a non-empty array")
        times = [finite(value, f"times[{i}]") for i, value in enumerate(times)]
        series = [{"time": time, "samples": sample_points(points, fields, time)} for time in times]
        peak = max(((row["time"], sample["index"], sample["magnitude"]) for row in series
                    for sample in row["samples"]), key=lambda item: item[2])
        return {
            "series": series,
            "peak_magnitude": {"time": peak[0], "point_index": peak[1], "magnitude": peak[2]},
            "interpretation_boundary": "This evaluates declared vector fields over time but does not integrate particle/body state. Envelopes and modulation scale field strength; whether the ramp reads as the intended event still needs playback review.",
        }
    time = finite(spec.get("time", 0), "time")
    return {
        "time": time,
        "samples": sample_points(points, fields, time),
        "interpretation_boundary": "This evaluates declared vector fields but does not integrate particle/body state. The same modulation can be driven from an authored sound feature, but causal audio analysis and mapping remain separate decisions.",
    }


def self_test():
    result = run({"time": 0.25, "points": [[1,0,0]], "fields": [
        {"type": "attract", "centre": [0,0,0], "strength": 2, "radius": 2},
        {"type": "vortex", "centre": [0,0,0], "axis": [0,0,1], "strength": 1, "radius": 2},
        {"type": "uniform", "direction": [0,1,0], "strength": 1,
         "modulation": {"frequency_hz": 1, "phase_deg": 0, "bias": 0, "amplitude": 1}},
    ]})
    vector = result["samples"][0]["resultant"]
    assert abs(vector[0] + 1.0) < 1e-9 and abs(vector[1] - 1.5) < 1e-9
    # An envelope ramps a field through an event: off, ramping, full, released.
    ramp = run({"times": [0, 0.5, 1, 2, 3], "points": [[0,0,0]], "fields": [
        {"type": "uniform", "direction": [1,0,0], "strength": 4,
         "envelope": [[0.5, 0], [1.0, 1], [2.0, 1], [2.5, 0]]}]})
    magnitudes = [row["samples"][0]["magnitude"] for row in ramp["series"]]
    assert magnitudes == [0.0, 0.0, 4.0, 4.0, 0.0], magnitudes
    assert ramp["peak_magnitude"]["magnitude"] == 4.0
    return {"status": "PASS", "resultant": vector, "envelope_magnitudes": magnitudes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON vector-field specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else run(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)


if __name__ == "__main__":
    main()
