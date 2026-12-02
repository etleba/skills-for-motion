#!/usr/bin/env python3
"""Compare physical-baseline and hybrid rollout state by channel, target error and declared invariants."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from _safe_output import emit_json_text
from _schema_check import require_valid


def finite(value, label):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def parse_matrix(value, label, width):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must be a non-empty array")
    rows = []
    for index, row in enumerate(value):
        if not isinstance(row, list) or len(row) != width:
            raise ValueError(f"{label}[{index}] must contain {width} values")
        rows.append([finite(x, f"{label}[{index}]") for x in row])
    return rows


def parse(spec):
    channels = spec.get("channels")
    if not isinstance(channels, list) or not channels:
        raise ValueError("channels must be a non-empty array")
    channels = [str(channel).strip() for channel in channels]
    if any(not channel for channel in channels) or len(channels) != len(set(channels)):
        raise ValueError("channels must be unique non-empty strings")
    baseline = parse_matrix(spec.get("baseline"), "baseline", len(channels))
    hybrid = parse_matrix(spec.get("hybrid"), "hybrid", len(channels))
    if len(hybrid) != len(baseline):
        raise ValueError("baseline and hybrid must have equal length")
    target = None
    if spec.get("target") is not None:
        target = parse_matrix(spec["target"], "target", len(channels))
        if len(target) != len(baseline):
            raise ValueError("target must match rollout length")
    times = spec.get("times")
    if times is not None:
        if not isinstance(times, list) or len(times) != len(baseline):
            raise ValueError("times must match rollout length")
        times = [finite(value, f"times[{i}]") for i, value in enumerate(times)]
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("times must strictly increase")
    return channels, baseline, hybrid, target, times


def channel_rmse(left, right, index):
    return math.sqrt(sum((a[index]-b[index])**2 for a,b in zip(left,right)) / len(left))


def audit(spec):
    channels, baseline, hybrid, target, times = parse(spec)
    per_channel = {}
    for index, channel in enumerate(channels):
        row = {"hybrid_vs_baseline_rmse": channel_rmse(hybrid, baseline, index),
               "hybrid_vs_baseline_max_abs": max(abs(a[index]-b[index]) for a,b in zip(hybrid,baseline))}
        if target is not None:
            base_error = channel_rmse(baseline, target, index)
            hybrid_error = channel_rmse(hybrid, target, index)
            row.update({"baseline_vs_target_rmse": base_error, "hybrid_vs_target_rmse": hybrid_error,
                        "target_rmse_change": hybrid_error - base_error})
        per_channel[channel] = row

    corrections = []
    for frame in range(1, len(baseline)):
        physical_step = math.sqrt(sum((baseline[frame][j]-baseline[frame-1][j])**2 for j in range(len(channels))))
        state_delta = math.sqrt(sum((hybrid[frame][j]-baseline[frame][j])**2 for j in range(len(channels))))
        corrections.append({"index": frame, "time": None if times is None else times[frame],
                            "hybrid_state_delta_norm": state_delta,
                            "baseline_step_norm": physical_step,
                            "state_delta_to_baseline_step_ratio": None if physical_step <= 1e-15 else state_delta/physical_step})
    violations = []
    invariants = spec.get("invariants", [])
    if not isinstance(invariants, list):
        raise ValueError("invariants must be an array")
    for index, invariant in enumerate(invariants):
        if not isinstance(invariant, dict) or invariant.get("channel") not in channels:
            raise ValueError(f"invariants[{index}] has invalid channel")
        if "min" not in invariant and "max" not in invariant:
            raise ValueError(f"invariants[{index}] needs min and/or max")
        lower = None if "min" not in invariant else finite(invariant["min"], "invariant.min")
        upper = None if "max" not in invariant else finite(invariant["max"], "invariant.max")
        if lower is not None and upper is not None and lower > upper:
            raise ValueError("invariant min must not exceed max")
        channel_index = channels.index(invariant["channel"])
        for frame, row in enumerate(hybrid):
            value = row[channel_index]
            if lower is not None and value < lower:
                violations.append({"index": frame, "channel": invariant["channel"], "value": value, "kind": "below_min", "bound": lower})
            if upper is not None and value > upper:
                violations.append({"index": frame, "channel": invariant["channel"], "value": value, "kind": "above_max", "bound": upper})
    return {"frames": len(baseline), "channels": channels, "per_channel": per_channel,
            "state_delta_vs_baseline_step": corrections,
            "invariant_violations": violations, "status": "FAIL" if violations else "PASS",
            "interpretation_boundary": "Per-channel state differences do not prove that a learned residual is the cause of the difference. Mixed-unit channels are intentionally not collapsed into one global RMSE without an authored normalisation.",
            }


def self_test():
    spec = {"channels": ["x","contact"],
            "baseline": [[0,0],[1,0],[2,0]],
            "hybrid": [[0,0],[1.05,0],[2.05,0]],
            "target": [[0,0],[1.1,0],[2.1,0]],
            "invariants": [{"channel": "contact", "min": -0.01, "max": 0.01}]}
    result = audit(spec)
    assert result["per_channel"]["x"]["hybrid_vs_target_rmse"] < result["per_channel"]["x"]["baseline_vs_target_rmse"]
    assert result["status"] == "PASS"
    bad = dict(spec)
    bad["hybrid"] = [[0,0],[1.05,0.2],[2.05,0]]
    assert audit(bad)["status"] == "FAIL"
    return {"status": "PASS", "x_target_change": result["per_channel"]["x"]["target_rmse_change"]}


def checked_input(spec):
    try:
        require_valid(spec, "hybrid-rollout-audit.schema.json")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
    return spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON hybrid-rollout specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else audit(checked_input(json.loads(Path(args.input).read_text(encoding="utf-8")))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)
    return 1 if result.get("status") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
