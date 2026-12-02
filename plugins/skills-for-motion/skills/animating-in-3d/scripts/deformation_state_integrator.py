#!/usr/bin/env python3
"""Integrate a bounded linear continuous deformation/control state at requested sample times with RK4."""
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


def vector(value, label):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must be a non-empty vector")
    return [finite(x, label) for x in value]


def add(a, b): return [x + y for x, y in zip(a, b)]
def scale(a, s): return [x * s for x in a]


def parse_model(spec, size):
    matrix = spec.get("matrix")
    bias = spec.get("bias", [0.0] * size)
    if not isinstance(matrix, list) or len(matrix) != size:
        raise ValueError("matrix must be square with the same size as state")
    parsed = []
    for i, row in enumerate(matrix):
        if not isinstance(row, list) or len(row) != size:
            raise ValueError(f"matrix[{i}] has wrong size")
        parsed.append([finite(x, f"matrix[{i}]") for x in row])
    return parsed, vector(bias, "bias")


def derivative(state, matrix, bias):
    return [sum(matrix[i][j] * state[j] for j in range(len(state))) + bias[i]
            for i in range(len(state))]


def rk4_step(state, dt, matrix, bias):
    k1 = derivative(state, matrix, bias)
    k2 = derivative(add(state, scale(k1, dt * 0.5)), matrix, bias)
    k3 = derivative(add(state, scale(k2, dt * 0.5)), matrix, bias)
    k4 = derivative(add(state, scale(k3, dt)), matrix, bias)
    return [state[i] + dt * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]) / 6.0
            for i in range(len(state))]


def integrate(spec):
    state = vector(spec.get("initial_state"), "initial_state")
    matrix, bias = parse_model(spec, len(state))
    start_time = finite(spec.get("initial_time", 0), "initial_time")
    sample_times = spec.get("sample_times")
    if not isinstance(sample_times, list) or not sample_times:
        raise ValueError("sample_times must be a non-empty array")
    times = [finite(value, "sample_times") for value in sample_times]
    if any(time < start_time for time in times) or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("sample_times must strictly increase from initial_time")
    max_step = finite(spec.get("max_step", 1 / 120), "max_step")
    if max_step <= 0:
        raise ValueError("max_step must be positive")
    current_time = start_time
    rows = []
    for target_time in times:
        while current_time < target_time - 1e-15:
            dt = min(max_step, target_time - current_time)
            state = rk4_step(state, dt, matrix, bias)
            current_time += dt
        rows.append({"time": target_time, "state": state[:],
                     "derivative": derivative(state, matrix, bias)})
    return {"initial_time": start_time, "samples": rows, "max_step": max_step,
            "model": "dx/dt = matrix*x + bias",
            "interpretation_boundary": "This is a concrete linear continuous-time state model. Retiming its sampled output is not equivalent to resimulating a nonlinear, contact-rich or force-dependent system."}


def self_test():
    result = integrate({"initial_state": [1.0], "matrix": [[-1.0]], "bias": [0.0],
                        "sample_times": [0.5, 1.0], "max_step": 0.01})
    assert abs(result["samples"][-1]["state"][0] - math.exp(-1)) < 1e-8
    return {"status": "PASS", "state_at_1": result["samples"][-1]["state"][0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON state-model specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else integrate(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
