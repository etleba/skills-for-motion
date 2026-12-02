#!/usr/bin/env python3
"""Integrate a damped linear oscillator with several explicit, symplectic, RK4 and implicit schemes."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text

METHODS = {"explicit_euler", "semi_implicit_euler", "velocity_verlet", "rk4", "backward_euler"}


def finite(value, label):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def positive_integer(value, label):
    number = finite(value, label)
    if not number.is_integer() or number < 1:
        raise ValueError(f"{label} must be an integer >= 1")
    return int(number)


def acceleration(x, v, mass, stiffness, damping, force):
    return (force - damping * v - stiffness * x) / mass


def derivative(state, mass, stiffness, damping, force):
    x, v = state
    return [v, acceleration(x, v, mass, stiffness, damping, force)]


def rk4_step(x, v, dt, mass, stiffness, damping, force):
    def add(state, slope, scale):
        return [state[i] + scale * slope[i] for i in range(2)]
    state = [x, v]
    k1 = derivative(state, mass, stiffness, damping, force)
    k2 = derivative(add(state, k1, dt / 2), mass, stiffness, damping, force)
    k3 = derivative(add(state, k2, dt / 2), mass, stiffness, damping, force)
    k4 = derivative(add(state, k3, dt), mass, stiffness, damping, force)
    result = [state[i] + dt * (k1[i] + 2*k2[i] + 2*k3[i] + k4[i]) / 6 for i in range(2)]
    return result[0], result[1]


def backward_euler_step(x, v, dt, mass, stiffness, damping, force):
    denominator = 1 + dt * damping / mass + dt * dt * stiffness / mass
    v_next = (v + dt * (force - stiffness * x) / mass) / denominator
    return x + dt * v_next, v_next


def step(method, x, v, dt, mass, stiffness, damping, force):
    a = acceleration(x, v, mass, stiffness, damping, force)
    if method == "explicit_euler":
        return x + dt * v, v + dt * a
    if method == "semi_implicit_euler":
        v_next = v + dt * a
        return x + dt * v_next, v_next
    if method == "velocity_verlet":
        if damping != 0:
            raise ValueError("velocity_verlet probe requires damping=0; velocity-dependent forces need a compatible variant")
        x_next = x + dt * v + 0.5 * dt * dt * a
        a_next = acceleration(x_next, v, mass, stiffness, 0.0, force)
        return x_next, v + 0.5 * dt * (a + a_next)
    if method == "rk4":
        return rk4_step(x, v, dt, mass, stiffness, damping, force)
    if method == "backward_euler":
        return backward_euler_step(x, v, dt, mass, stiffness, damping, force)
    raise ValueError(f"method must be one of {sorted(METHODS)}")


def mechanical_energy(x, v, mass, stiffness):
    return 0.5 * mass * v * v + 0.5 * stiffness * x * x


def simulate(spec, method):
    mass = finite(spec.get("mass", 1.0), "mass")
    stiffness = finite(spec.get("stiffness", 1.0), "stiffness")
    damping = finite(spec.get("damping", 0.0), "damping")
    force = finite(spec.get("constant_force", 0.0), "constant_force")
    dt = finite(spec.get("dt"), "dt")
    steps = positive_integer(spec.get("steps"), "steps")
    x = finite(spec.get("x0", 1.0), "x0")
    v = finite(spec.get("v0", 0.0), "v0")
    if mass <= 0 or stiffness < 0 or damping < 0 or dt <= 0:
        raise ValueError("mass/dt must be positive; stiffness/damping must be non-negative")
    samples = []
    initial_energy = mechanical_energy(x, v, mass, stiffness)
    for index in range(steps + 1):
        samples.append({"step": index, "time": index * dt, "x": x, "v": v,
                        "mechanical_energy": mechanical_energy(x, v, mass, stiffness)})
        if index < steps:
            x, v = step(method, x, v, dt, mass, stiffness, damping, force)
    final_energy = samples[-1]["mechanical_energy"]
    scale = max(abs(initial_energy), 1e-12)
    return {"method": method, "dt": dt, "samples": samples,
            "relative_final_energy_change": (final_energy - initial_energy) / scale,
            "max_relative_energy_deviation": max(abs(row["mechanical_energy"] - initial_energy) / scale for row in samples)}


def run(spec):
    methods = spec.get("methods", sorted(METHODS))
    if not isinstance(methods, list) or not methods or any(str(method) not in METHODS for method in methods):
        raise ValueError(f"methods must be a non-empty subset of {sorted(METHODS)}")
    results = [simulate(spec, str(method)) for method in methods]
    return {
        "model": "m*x'' + c*x' + k*x = constant_force",
        "results": results,
        "interpretation_boundary": "These are real integrations of one bounded linear oscillator model. Energy is diagnostic for the undriven conservative case; damping and external work legitimately change mechanical energy. Contact, nonlinear constitutive laws and discontinuous events require their own integrator treatment.",
    }


def self_test():
    result = run({"dt": 0.01, "steps": 100, "mass": 1, "stiffness": 1, "damping": 0,
                  "methods": ["explicit_euler", "semi_implicit_euler", "velocity_verlet", "rk4", "backward_euler"]})
    rows = {item["method"]: item for item in result["results"]}
    exact_x = math.cos(1.0)
    assert abs(rows["rk4"]["samples"][-1]["x"] - exact_x) < 1e-8
    assert rows["velocity_verlet"]["max_relative_energy_deviation"] < 1e-4
    stiff = run({"dt": 0.1, "steps": 10, "mass": 1, "stiffness": 1000, "methods": ["backward_euler"]})
    assert math.isfinite(stiff["results"][0]["samples"][-1]["x"])
    return {"status": "PASS", "rk4_x_at_1": rows["rk4"]["samples"][-1]["x"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON oscillator/integrator specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else run(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
