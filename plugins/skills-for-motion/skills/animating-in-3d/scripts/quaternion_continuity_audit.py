#!/usr/bin/env python3
"""Normalize quaternion samples, repair optional hemisphere continuity, and measure timed orientation change."""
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


def dot(a, b): return sum(x * y for x, y in zip(a, b))
def norm(q): return math.sqrt(dot(q, q))


def normalize(q, label):
    if not isinstance(q, list) or len(q) != 4:
        raise ValueError(f"{label} must contain four quaternion components")
    values = [finite(x, label) for x in q]
    length = norm(values)
    if length <= 1e-12:
        raise ValueError(f"{label} is a zero quaternion")
    return [x / length for x in values], abs(length - 1.0)


def orientation_angle_deg(a, b):
    d = max(-1.0, min(1.0, abs(dot(a, b))))
    return math.degrees(2.0 * math.acos(d))


def parse_samples(raw, fps):
    if not isinstance(raw, list) or not raw:
        raise ValueError("samples must be a non-empty array")
    rows = []
    for i, item in enumerate(raw):
        if isinstance(item, dict):
            q = item.get("q")
            if "time" in item:
                time = finite(item["time"], f"samples[{i}].time")
            elif "t" in item:
                time = finite(item["t"], f"samples[{i}].t")
            elif "frame" in item:
                if fps is None:
                    raise ValueError("fps is required when samples use frame")
                time = finite(item["frame"], f"samples[{i}].frame") / fps
            else:
                time = None
            preserve = bool(item.get("preserve_representation_sign", False))
        else:
            q, time, preserve = item, None, False
        normalized, norm_error = normalize(q, f"samples[{i}].q")
        rows.append({"source_index": i, "time": time, "q": normalized,
                     "norm_error": norm_error, "preserve_sign": preserve})
    return rows


def analyse(spec):
    fps = spec.get("fps")
    fps = finite(fps, "fps") if fps is not None else None
    if fps is not None and fps <= 0:
        raise ValueError("fps must be positive")
    rows = parse_samples(spec.get("samples"), fps)
    times = [row["time"] for row in rows]
    if any(t is not None for t in times):
        if any(t is None for t in times):
            raise ValueError("either all quaternion samples need times or none do")
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("sample times must strictly increase")

    corrected = []
    sign_flips = []
    for i, row in enumerate(rows):
        q = row["q"][:]
        if corrected and dot(corrected[-1]["q"], q) < 0 and not row["preserve_sign"]:
            q = [-x for x in q]
            sign_flips.append(i)
        corrected.append({**row, "q": q})

    steps = []
    for i, (left, right) in enumerate(zip(corrected, corrected[1:]), start=1):
        angle = orientation_angle_deg(left["q"], right["q"])
        dt = None if left["time"] is None else right["time"] - left["time"]
        steps.append({"to_sample": i, "angle_deg": angle,
                      "duration_s": dt,
                      "angular_speed_deg_s": None if dt is None else angle / dt})
    max_step = spec.get("max_step_deg")
    max_speed = spec.get("max_speed_deg_s")
    findings = []
    if max_step is not None:
        limit = finite(max_step, "max_step_deg")
        findings.extend({"code": "angular-step", **step} for step in steps if step["angle_deg"] > limit)
    if max_speed is not None:
        limit = finite(max_speed, "max_speed_deg_s")
        if any(step["angular_speed_deg_s"] is None for step in steps):
            raise ValueError("timed samples are required for max_speed_deg_s")
        findings.extend({"code": "angular-speed", **step} for step in steps if step["angular_speed_deg_s"] > limit)
    return {
        "samples": [{"time": row["time"], "q": row["q"]} for row in corrected],
        "hemisphere_flips_applied": sign_flips,
        "max_input_norm_error": max((row["norm_error"] for row in rows), default=0.0),
        "steps": steps,
        "findings": findings,
        "status": "WARN" if findings else "PASS",
        "interpretation_boundary": "Sign repair removes representation discontinuity for shortest-path interpolation. Explicit long-turn intent needs a representation that encodes that turn, not an accidental quaternion sign flip."
    }


def self_test():
    result = analyse({"fps": 10, "samples": [
        {"frame": 0, "q": [1, 0, 0, 0]},
        {"frame": 2, "q": [-1, 0, 0, 0]},
        {"frame": 4, "q": [0.9238795325, 0, 0.3826834324, 0]},
    ]})
    assert result["hemisphere_flips_applied"] == [1]
    assert abs(result["steps"][1]["angular_speed_deg_s"] - 225.0) < 1e-3
    return {"status": "PASS", "flips": result["hemisphere_flips_applied"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON quaternion specification")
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
