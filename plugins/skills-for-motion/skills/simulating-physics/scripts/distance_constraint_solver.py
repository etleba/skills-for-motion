#!/usr/bin/env python3
"""Advance particles under gravity and solve PBD/XPBD distance constraints with explicit residuals."""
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


def integer(value, label, minimum=1):
    number = finite(value, label)
    if not number.is_integer() or number < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return int(number)


def vec3(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    return [finite(x, label) for x in value]


def add(a, b): return [a[i] + b[i] for i in range(3)]
def sub(a, b): return [a[i] - b[i] for i in range(3)]
def mul(a, scalar): return [x * scalar for x in a]
def norm(a): return math.sqrt(sum(x*x for x in a))


def parse_particles(raw):
    if not isinstance(raw, list) or not raw:
        raise ValueError("particles must be a non-empty array")
    particles = []
    ids = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"particles[{index}] must be an object")
        ident = str(item.get("id", "")).strip()
        if not ident or ident in ids:
            raise ValueError("particle IDs must be unique non-empty strings")
        ids.add(ident)
        inverse_mass = finite(item.get("inverse_mass", 1), f"{ident}.inverse_mass")
        if inverse_mass < 0:
            raise ValueError("inverse_mass must be non-negative")
        particles.append({"id": ident, "position": vec3(item.get("position"), f"{ident}.position"),
                          "velocity": vec3(item.get("velocity", [0,0,0]), f"{ident}.velocity"),
                          "inverse_mass": inverse_mass})
    return particles


def parse_constraints(raw, particle_ids):
    if not isinstance(raw, list) or not raw:
        raise ValueError("constraints must be a non-empty array")
    constraints = []
    ids = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"constraints[{index}] must be an object")
        ident = str(item.get("id", f"constraint:{index}")).strip()
        a, b = str(item.get("a", "")), str(item.get("b", ""))
        if not ident or ident in ids or a not in particle_ids or b not in particle_ids or a == b:
            raise ValueError(f"constraints[{index}] has invalid id/endpoints")
        ids.add(ident)
        mode = str(item.get("mode", "xpbd"))
        if mode not in {"pbd", "xpbd"}:
            raise ValueError("constraint mode must be pbd or xpbd")
        rest = finite(item.get("rest_length"), f"{ident}.rest_length")
        compliance = finite(item.get("compliance", 0), f"{ident}.compliance")
        stiffness = finite(item.get("stiffness", 1), f"{ident}.stiffness")
        if rest < 0 or compliance < 0 or not 0 <= stiffness <= 1:
            raise ValueError("rest_length/compliance must be non-negative and stiffness in [0,1]")
        constraints.append({"id": ident, "a": a, "b": b, "mode": mode,
                            "rest_length": rest, "compliance": compliance,
                            "stiffness": stiffness, "lambda": 0.0, "last_direction": None})
    return constraints


def project_distance(constraint, state, dt):
    left = state[constraint["a"]]
    right = state[constraint["b"]]
    delta = sub(right["position"], left["position"])
    distance = norm(delta)
    if distance <= 1e-12:
        direction = constraint.get("last_direction")
        if direction is None:
            return abs(constraint["rest_length"])
    else:
        direction = mul(delta, 1.0 / distance)
        constraint["last_direction"] = direction[:]
    value = distance - constraint["rest_length"]
    weight = left["inverse_mass"] + right["inverse_mass"]
    if weight <= 0:
        return abs(value)
    if constraint["mode"] == "xpbd":
        alpha_tilde = constraint["compliance"] / (dt * dt)
        delta_lambda = (-value - alpha_tilde * constraint["lambda"]) / (weight + alpha_tilde)
        constraint["lambda"] += delta_lambda
        correction = delta_lambda
    else:
        correction = -constraint["stiffness"] * value / weight
    left["position"] = add(left["position"], mul(direction, -left["inverse_mass"] * correction))
    right["position"] = add(right["position"], mul(direction, right["inverse_mass"] * correction))
    return abs(value)


def residuals(constraints, state):
    rows = []
    for constraint in constraints:
        distance = norm(sub(state[constraint["b"]]["position"], state[constraint["a"]]["position"]))
        rows.append({"id": constraint["id"], "absolute_error": abs(distance - constraint["rest_length"])})
    return rows


def solve(spec):
    particles = parse_particles(spec.get("particles"))
    state = {row["id"]: {"position": row["position"][:], "velocity": row["velocity"][:],
                           "inverse_mass": row["inverse_mass"]} for row in particles}
    constraints = parse_constraints(spec.get("constraints"), set(state))
    dt = finite(spec.get("dt"), "dt")
    steps = integer(spec.get("steps", 1), "steps")
    substeps = integer(spec.get("substeps", 1), "substeps")
    iterations = integer(spec.get("iterations", 8), "iterations")
    gravity = vec3(spec.get("gravity", [0,-9.81,0]), "gravity")
    damping_rate = finite(spec.get("velocity_damping_per_s", 0), "velocity_damping_per_s")
    legacy_raw = spec.get("velocity_damping")
    legacy_damping = 0.0 if legacy_raw is None else finite(legacy_raw, "velocity_damping")
    carry_lambda = bool(spec.get("carry_lambda_across_substeps", False))
    if dt <= 0 or damping_rate < 0 or not 0 <= legacy_damping < 1:
        raise ValueError("dt must be positive, velocity_damping_per_s non-negative and velocity_damping in [0,1)")
    if damping_rate > 0 and legacy_damping > 0:
        raise ValueError("use velocity_damping_per_s or velocity_damping, not both")
    h = dt / substeps
    warnings = []
    if legacy_damping > 0:
        # Legacy per-substep multiplier: its effective decay per second changes with substep count.
        keep = 1.0 - legacy_damping
        warnings.append({"code": "substep-dependent-damping",
                         "message": "velocity_damping multiplies velocity once per substep, so changing substeps or dt changes the material's damping; prefer velocity_damping_per_s",
                         "effective_rate_per_s": -math.log(keep) / h})
    else:
        # Rate form: exp(-rate*h) per substep gives exp(-rate*dt) per step for any substep count.
        keep = math.exp(-damping_rate * h)
    trajectory = []
    for outer in range(steps):
        for _ in range(substeps):
            old = {ident: row["position"][:] for ident, row in state.items()}
            if not carry_lambda:
                for constraint in constraints:
                    constraint["lambda"] = 0.0
            for row in state.values():
                if row["inverse_mass"] > 0:
                    row["velocity"] = add(row["velocity"], mul(gravity, h))
                    row["position"] = add(row["position"], mul(row["velocity"], h))
            for _ in range(iterations):
                for constraint in constraints:
                    project_distance(constraint, state, h)
            for ident, row in state.items():
                if row["inverse_mass"] > 0:
                    row["velocity"] = mul(sub(row["position"], old[ident]), keep / h)
                else:
                    row["velocity"] = [0.0, 0.0, 0.0]
        errors = residuals(constraints, state)
        trajectory.append({
            "step": outer + 1,
            "time": (outer + 1) * dt,
            "particles": {ident: {"position": row["position"][:], "velocity": row["velocity"][:]}
                          for ident, row in state.items()},
            "constraint_errors": errors,
            "max_constraint_error": max((row["absolute_error"] for row in errors), default=0.0),
        })
    return {
        "dt": dt, "substeps": substeps, "iterations": iterations,
        "constraint_order": [row["id"] for row in constraints],
        "trajectory": trajectory,
        "final_lambdas": {row["id"]: row["lambda"] for row in constraints if row["mode"] == "xpbd"},
        "velocity_keep_factor_per_substep": keep,
        "warnings": warnings,
        "interpretation_boundary": "This is a bounded particle distance-constraint solver. It demonstrates PBD/XPBD prediction and projection, but does not implement bend/volume/contact constraints, continuous collision or a production cloth/soft-body backend.",
    }


def self_test():
    base = {"particles": [
        {"id": "fixed", "position": [0,0,0], "inverse_mass": 0},
        {"id": "free", "position": [2,0,0], "inverse_mass": 1}],
        "constraints": [{"id": "link", "a": "fixed", "b": "free", "rest_length": 1,
                         "mode": "xpbd", "compliance": 0}],
        "gravity": [0,0,0], "dt": 1/60, "steps": 2, "iterations": 4}
    result = solve(base)
    final = result["trajectory"][-1]
    assert abs(final["particles"]["free"]["position"][0] - 1.0) < 1e-9
    assert final["max_constraint_error"] < 1e-9
    # Rate damping must give the same decay for any substep count: a satisfied pair coasting together.
    coast = {"particles": [
        {"id": "a", "position": [0,0,0], "velocity": [1,0,0]},
        {"id": "b", "position": [1,0,0], "velocity": [1,0,0]}],
        "constraints": [{"id": "ab", "a": "a", "b": "b", "rest_length": 1}],
        "gravity": [0,0,0], "dt": 0.1, "steps": 10, "velocity_damping_per_s": 0.5}
    finals = []
    for substeps in (1, 8):
        run = solve({**coast, "substeps": substeps})
        finals.append(run["trajectory"][-1]["particles"]["a"]["velocity"][0])
    assert all(abs(v - math.exp(-0.5)) < 1e-9 for v in finals)
    legacy = solve({**{k: v for k, v in coast.items() if k != "velocity_damping_per_s"},
                    "velocity_damping": 0.05, "substeps": 4})
    assert legacy["warnings"] and legacy["warnings"][0]["code"] == "substep-dependent-damping"
    return {"status": "PASS", "max_error": final["max_constraint_error"],
            "rate_damped_velocity_after_1s": finals[0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON PBD/XPBD distance-system specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else solve(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)


if __name__ == "__main__":
    main()
