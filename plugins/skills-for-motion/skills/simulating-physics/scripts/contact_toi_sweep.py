#!/usr/bin/env python3
"""Sweep two linearly moving spheres to time of impact and apply a bounded contact impulse."""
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


def add(a,b): return [a[i]+b[i] for i in range(3)]
def sub(a,b): return [a[i]-b[i] for i in range(3)]
def mul(a,s): return [x*s for x in a]
def dot(a,b): return sum(a[i]*b[i] for i in range(3))
def norm(a): return math.sqrt(dot(a,a))


def unit(value, label):
    length = norm(value)
    if length <= 1e-12:
        raise ValueError(f"{label} is undefined at zero length")
    return mul(value, 1.0 / length)


def parse_body(raw, label):
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be an object")
    radius = finite(raw.get("radius"), f"{label}.radius")
    if radius <= 0:
        raise ValueError("sphere radius must be positive")
    if raw.get("static", False):
        inverse_mass = 0.0
    else:
        mass = finite(raw.get("mass"), f"{label}.mass")
        if mass <= 0:
            raise ValueError("dynamic mass must be positive")
        inverse_mass = 1.0 / mass
    return {"position": vec3(raw.get("position"), f"{label}.position"),
            "velocity": vec3(raw.get("velocity", [0,0,0]), f"{label}.velocity"),
            "radius": radius, "inverse_mass": inverse_mass}


def first_root(a, b, c, horizon):
    if a <= 1e-15:
        return None
    discriminant = b*b - 4*a*c
    if discriminant < 0:
        return None
    root = math.sqrt(max(0.0, discriminant))
    q = -0.5 * (b + (root if b >= 0 else -root))
    roots = []
    if abs(q) > 1e-15:
        roots.extend([q/a, c/q])
    else:
        roots.append(-b/(2*a))
    valid = [time for time in roots if -1e-12 <= time <= horizon + 1e-12]
    return max(0.0, min(valid)) if valid else None


def solve(spec):
    body_a = parse_body(spec.get("body_a"), "body_a")
    body_b = parse_body(spec.get("body_b"), "body_b")
    horizon = finite(spec.get("horizon", 1.0), "horizon")
    restitution = finite(spec.get("restitution", 0.0), "restitution")
    friction = finite(spec.get("friction", 0.0), "friction")
    if horizon < 0 or not 0 <= restitution <= 1 or friction < 0:
        raise ValueError("horizon/friction must be non-negative and restitution in [0,1]")
    relative_position = sub(body_a["position"], body_b["position"])
    relative_velocity = sub(body_a["velocity"], body_b["velocity"])
    radius_sum = body_a["radius"] + body_b["radius"]
    c = dot(relative_position, relative_position) - radius_sum * radius_sum
    initial_overlap = c <= 0
    time = 0.0 if initial_overlap else first_root(dot(relative_velocity, relative_velocity),
                                                  2*dot(relative_position, relative_velocity), c, horizon)
    if time is None:
        return {"time_of_impact": None, "initial_overlap": False, "contact": None,
                "interpretation_boundary": "The sweep assumes constant linear velocity and spherical shapes."}
    position_a = add(body_a["position"], mul(body_a["velocity"], time))
    position_b = add(body_b["position"], mul(body_b["velocity"], time))
    separation = sub(position_a, position_b)
    normal = unit(separation if norm(separation) > 1e-12 else mul(relative_velocity, -1), "contact normal")
    inverse_sum = body_a["inverse_mass"] + body_b["inverse_mass"]
    relative = sub(body_a["velocity"], body_b["velocity"])
    normal_speed = dot(relative, normal)
    normal_impulse = 0.0
    friction_impulse = [0.0, 0.0, 0.0]
    impulse = [0.0, 0.0, 0.0]
    if inverse_sum > 0 and normal_speed < 0:
        normal_impulse = -(1 + restitution) * normal_speed / inverse_sum
        impulse = mul(normal, normal_impulse)
        tangent_velocity = sub(relative, mul(normal, normal_speed))
        tangent_speed = norm(tangent_velocity)
        if tangent_speed > 1e-12 and friction > 0:
            tangent = mul(tangent_velocity, 1.0 / tangent_speed)
            friction_magnitude = min(tangent_speed / inverse_sum, friction * normal_impulse)
            friction_impulse = mul(tangent, -friction_magnitude)
            impulse = add(impulse, friction_impulse)
    velocity_a = add(body_a["velocity"], mul(impulse, body_a["inverse_mass"]))
    velocity_b = sub(body_b["velocity"], mul(impulse, body_b["inverse_mass"]))
    return {
        "time_of_impact": time, "initial_overlap": initial_overlap,
        "contact": {"normal_b_to_a": normal, "position_a": position_a, "position_b": position_b,
                    "pre_relative_normal_speed": normal_speed,
                    "normal_impulse_magnitude": normal_impulse,
                    "friction_impulse": friction_impulse, "total_impulse_on_a": impulse,
                    "post_velocity_a": velocity_a, "post_velocity_b": velocity_b},
        "interpretation_boundary": "This is a sphere-sphere linear sweep and one impulse response. Rotation, contact manifolds, resting stacks, shape geometry, acceleration during the sweep and iterative multi-contact solving require a fuller rigid-body backend.",
    }


def self_test():
    result = solve({"body_a": {"position": [10,0,0], "velocity": [-2,0,0], "radius": 1, "mass": 1},
                    "body_b": {"position": [0,0,0], "velocity": [0,0,0], "radius": 1, "static": True},
                    "horizon": 10, "restitution": 1})
    assert abs(result["time_of_impact"] - 4.0) < 1e-9
    assert abs(result["contact"]["post_velocity_a"][0] - 2.0) < 1e-9
    miss = solve({"body_a": {"position": [10,0,0], "velocity": [2,0,0], "radius": 1, "mass": 1},
                  "body_b": {"position": [0,0,0], "velocity": [0,0,0], "radius": 1, "static": True}})
    assert miss["time_of_impact"] is None
    return {"status": "PASS", "impact": result["time_of_impact"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON sphere-contact specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else solve(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)


if __name__ == "__main__":
    main()
