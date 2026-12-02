#!/usr/bin/env python3
"""Map output times to source-cache times, interpolation brackets and optional numeric state samples."""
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


def ordered(values, label):
    if not isinstance(values, list) or len(values) < 2:
        raise ValueError(f"{label} must contain at least two values")
    rows = [finite(value, f"{label}[{i}]") for i, value in enumerate(values)]
    if any(b <= a for a, b in zip(rows, rows[1:])):
        raise ValueError(f"{label} must be strictly increasing")
    return rows


def lerp_value(left, right, alpha):
    if isinstance(left, bool) or isinstance(right, bool):
        raise ValueError("boolean cache state cannot be linearly interpolated")
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return finite(left, "sample") + (finite(right, "sample") - finite(left, "sample")) * alpha
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right) and left:
        return [finite(a, "sample") + (finite(b, "sample") - finite(a, "sample")) * alpha
                for a, b in zip(left, right)]
    raise ValueError("sample_values must be numeric scalars or equal-length numeric vectors")


def quaternion(value, order, label):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError(f"{label} must be a 4-component quaternion")
    q = [finite(x, label) for x in value]
    if order == "xyzw":
        q = [q[3], q[0], q[1], q[2]]
    length = math.sqrt(sum(x * x for x in q))
    if length <= 1e-12:
        raise ValueError(f"{label} is a zero quaternion")
    return [x / length for x in q]


def emit_quaternion(q, order):
    return [q[1], q[2], q[3], q[0]] if order == "xyzw" else q


def slerp(left, right, alpha):
    """Shortest-arc interpolation: q and -q are the same orientation, so align hemispheres first."""
    dot = sum(a * b for a, b in zip(left, right))
    if dot < 0:
        right = [-x for x in right]
        dot = -dot
    if dot > 0.9995:
        mixed = [a + (b - a) * alpha for a, b in zip(left, right)]
        length = math.sqrt(sum(x * x for x in mixed))
        return [x / length for x in mixed]
    theta = math.acos(min(1.0, dot))
    s = math.sin(theta)
    wa = math.sin((1 - alpha) * theta) / s
    wb = math.sin(alpha * theta) / s
    return [wa * a + wb * b for a, b in zip(left, right)]


def bracket(source, requested, policy):
    if requested < source[0]:
        if policy == "fail": return None
        return (0, 0, 0.0) if policy == "hold" else (0, 1, (requested-source[0])/(source[1]-source[0]))
    if requested > source[-1]:
        if policy == "fail": return None
        last = len(source) - 1
        return (last, last, 0.0) if policy == "hold" else (last-1, last, (requested-source[-2])/(source[-1]-source[-2]))
    for index, value in enumerate(source):
        if abs(requested - value) <= 1e-12:
            return index, index, 0.0
        if requested < value:
            left = index - 1
            alpha = (requested - source[left]) / (value - source[left])
            return left, index, alpha
    raise RuntimeError("unreachable bracket state")


def map_retime(spec):
    source = ordered(spec.get("source_times"), "source_times")
    requested = spec.get("target_source_times")
    if not isinstance(requested, list) or not requested:
        raise ValueError("target_source_times must be a non-empty array")
    requested = [finite(value, f"target_source_times[{i}]") for i, value in enumerate(requested)]
    output_times = spec.get("output_times")
    if output_times is not None:
        if not isinstance(output_times, list) or len(output_times) != len(requested):
            raise ValueError("output_times must match target_source_times")
        output_times = [finite(value, f"output_times[{i}]") for i, value in enumerate(output_times)]
        if any(b <= a for a, b in zip(output_times, output_times[1:])):
            raise ValueError("output_times must strictly increase")
    policy = str(spec.get("outside_policy", "fail"))
    if policy not in {"fail", "hold", "extrapolate"}:
        raise ValueError("outside_policy must be fail, hold or extrapolate")
    sample_values = spec.get("sample_values")
    if sample_values is not None and (not isinstance(sample_values, list) or len(sample_values) != len(source)):
        raise ValueError("sample_values must match source_times")
    value_kind = str(spec.get("value_kind", "linear"))
    if value_kind not in {"linear", "quaternion"}:
        raise ValueError("value_kind must be linear or quaternion")
    order = str(spec.get("quaternion_order", "wxyz"))
    if order not in {"wxyz", "xyzw"}:
        raise ValueError("quaternion_order must be wxyz or xyzw")
    quats = None
    sign_flips = []
    if value_kind == "quaternion":
        if sample_values is None:
            raise ValueError("value_kind quaternion requires sample_values")
        if policy == "extrapolate":
            raise ValueError("orientation samples cannot be extrapolated reliably; use hold or fail")
        quats = [quaternion(value, order, f"sample_values[{i}]") for i, value in enumerate(sample_values)]
        sign_flips = [i for i in range(1, len(quats))
                      if sum(a * b for a, b in zip(quats[i - 1], quats[i])) < 0]
    velocity_values = spec.get("velocity_values")
    if velocity_values is not None:
        if not isinstance(velocity_values, list) or len(velocity_values) != len(source):
            raise ValueError("velocity_values must match source_times")
        if output_times is None:
            raise ValueError("velocity_values require output_times so the source-time rate ds/dt is defined")
    local_rate = []
    if output_times is not None and len(requested) >= 2:
        for i in range(len(requested)):
            lo, hi = max(0, i - 1), min(len(requested) - 1, i + 1)
            local_rate.append((requested[hi] - requested[lo]) / (output_times[hi] - output_times[lo]))
    elif output_times is not None:
        local_rate = [1.0]
    rows = []
    outside = []
    for index, value in enumerate(requested):
        info = bracket(source, value, policy)
        if info is None:
            outside.append(index)
            rows.append({"index": index, "requested_source_time": value, "status": "OUTSIDE_SOURCE"})
            continue
        left, right, alpha = info
        row = {"index": index, "requested_source_time": value,
               "left_index": left, "right_index": right, "alpha": alpha,
               "left_time": source[left], "right_time": source[right],
               "outside_source_range": value < source[0] or value > source[-1]}
        if quats is not None:
            row["sampled_value"] = emit_quaternion(quats[left] if left == right else slerp(quats[left], quats[right], alpha), order)
        elif sample_values is not None:
            row["sampled_value"] = sample_values[left] if left == right else lerp_value(sample_values[left], sample_values[right], alpha)
        if velocity_values is not None:
            source_velocity = velocity_values[left] if left == right else lerp_value(velocity_values[left], velocity_values[right], alpha)
            rate = local_rate[index]
            row["source_velocity"] = source_velocity
            row["source_time_rate"] = rate
            row["retimed_velocity"] = ([x * rate for x in source_velocity] if isinstance(source_velocity, list)
                                       else source_velocity * rate)
        rows.append(row)

    velocity_scale = []
    if output_times is not None:
        for left, right in zip(range(len(requested)-1), range(1, len(requested))):
            velocity_scale.append({"from_output": output_times[left], "to_output": output_times[right],
                                   "source_time_scale": (requested[right]-requested[left])/(output_times[right]-output_times[left])})
    return {"source_range": [source[0], source[-1]], "outside_policy": policy,
            "value_kind": value_kind,
            "mappings": rows, "outside_indices": outside,
            "velocity_time_scale_segments": velocity_scale,
            "quaternion_sign_flips_in_source": sign_flips,
            "status": "FAIL" if outside else ("WARN" if any(row.get("outside_source_range") for row in rows) else "PASS"),
            "interpretation_boundary": "Linear interpolation is valid only for supplied numeric state whose representation supports it; orientations use hemisphere-aligned slerp, which assumes the shortest arc between samples was the intended turn. Retimed velocities are scaled by the local source-time rate so blur and downstream advection match the new timing. Contacts, births/deaths, topology changes, sparse volumes and solver restart state may require event-aware treatment or resimulation.",
            }


def self_test():
    result = map_retime({"source_times": [0,1,2], "sample_values": [[0,0],[10,0],[20,0]],
                         "output_times": [0,1,2], "target_source_times": [0,0.5,2]})
    assert result["mappings"][1]["sampled_value"] == [5.0, 0.0]
    assert result["velocity_time_scale_segments"][0]["source_time_scale"] == 0.5
    held = map_retime({"source_times": [0,1], "target_source_times": [-1,2], "outside_policy": "hold"})
    assert held["mappings"][0]["left_index"] == held["mappings"][0]["right_index"] == 0 and held["status"] == "WARN"
    # A sign-flipped quaternion sample must still interpolate along the short 45-degree arc.
    half = math.sqrt(0.5)
    turn = map_retime({"source_times": [0, 1], "target_source_times": [0.5], "value_kind": "quaternion",
                       "sample_values": [[1, 0, 0, 0], [-half, 0, 0, -half]]})
    mid = turn["mappings"][0]["sampled_value"]
    expected = [math.cos(math.pi / 8), 0, 0, math.sin(math.pi / 8)]
    assert all(abs(a - b) < 1e-9 for a, b in zip(mid, expected)), mid
    assert turn["quaternion_sign_flips_in_source"] == [1]
    # Half-speed retime: velocities read from the cache must be halved for blur and downstream advection.
    slow = map_retime({"source_times": [0, 1, 2], "velocity_values": [[4, 0], [4, 0], [4, 0]],
                       "output_times": [0, 1, 2, 3, 4], "target_source_times": [0, 0.5, 1, 1.5, 2]})
    assert all(row["retimed_velocity"] == [2.0, 0.0] for row in slow["mappings"])
    return {"status": "PASS", "sample": result["mappings"][1]["sampled_value"], "slerp_midpoint": mid}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON cache-retime specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else map_retime(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)
    return 1 if result.get("status") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
