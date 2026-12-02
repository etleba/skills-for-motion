#!/usr/bin/env python3
"""Inspect perspective near/far clipping and conventional fixed-point depth precision."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


def number(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def integer(value, label):
    parsed = number(value, label)
    if not parsed.is_integer():
        raise ValueError(f"{label} must be an integer")
    return int(parsed)

def depth_of(z, near, far):
    return far / (far - near) - (far * near) / ((far - near) * z)


def z_of(depth, near, far):
    denom = far - depth * (far - near)
    if denom <= 0:
        return math.inf
    return far * near / denom


def precision_at(z, near, far, levels):
    d = depth_of(z, near, far)
    step = 1.0 / levels
    lo = z_of(max(0.0, d - step), near, far)
    hi = z_of(min(1.0, d + step), near, far)
    lower = z - lo
    upper = hi - z
    return {"distance": z, "depth_0_1": d, "world_step_nearer": lower, "world_step_farther": upper,
            "worst_adjacent_world_step": max(lower, upper)}


def analyse(spec):
    near = number(spec.get("near"), "near")
    far = number(spec.get("far"), "far")
    if near <= 0 or far <= near:
        raise ValueError("require 0 < near < far")
    bits = integer(spec.get("depth_bits", 24), "depth_bits")
    if bits < 1 or bits > 32:
        raise ValueError("depth_bits must be 1..32 for this fixed-point model")
    levels = (1 << bits) - 1
    samples = spec.get("distances", [near, math.sqrt(near * far), far])
    if not isinstance(samples, list) or not samples:
        raise ValueError("distances must be a non-empty array")
    rows = []
    clipped = []
    for i, value in enumerate(samples):
        z = number(value, f"distances[{i}]")
        if z < near or z > far:
            clipped.append(z)
            continue
        rows.append(precision_at(z, near, far, levels))
    return {
        "near": near,
        "far": far,
        "far_near_ratio": far / near,
        "depth_bits": bits,
        "model": "conventional perspective depth mapped near=0 far=1 with uniform fixed-point quantisation",
        "samples": rows,
        "outside_clip_range": clipped,
        "interpretation_boundary": "This estimates conventional fixed-point depth precision only. Floating-point, reversed-Z, logarithmic depth, shadow maps and renderer-specific depth conventions require their own model."
    }


def self_test():
    result = analyse({"near": 0.1, "far": 1000, "depth_bits": 24, "distances": [0.1, 10, 900]})
    assert result["far_near_ratio"] == 10000
    assert result["samples"][2]["worst_adjacent_world_step"] > result["samples"][1]["worst_adjacent_world_step"]
    return {"status": "PASS", "far_step": result["samples"][2]["worst_adjacent_world_step"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON depth-range specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
