#!/usr/bin/env python3
"""Compute shutter exposure and uniform-bin projected-motion diagnostics for a render plan."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from _schema_check import require_valid


def finite(value, label):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"{label} must be finite")
    return parsed


def positive_integer(value, label):
    parsed = finite(value, label)
    if not parsed.is_integer() or parsed < 1:
        raise ValueError(f"{label} must be an integer >= 1")
    return int(parsed)


def compute(spec):
    require_valid(spec, "render-sampling-plan.schema.json")
    fps = finite(spec.get("fps"), "fps")
    shutter = finite(spec.get("shutter_angle_deg", 180), "shutter_angle_deg")
    velocity = finite(spec.get("screen_velocity_px_per_s", 0), "screen_velocity_px_per_s")
    if fps <= 0 or not 0 <= shutter <= 360:
        raise ValueError("require fps > 0 and shutter_angle_deg in [0, 360]")
    samples = positive_integer(spec.get("temporal_samples", 1), "temporal_samples")
    frame_interval = 1.0 / fps
    exposure = (shutter / 360.0) * frame_interval
    centre_offset_frames = finite(spec.get("shutter_center_offset_frames", 0.0), "shutter_center_offset_frames")
    centre = centre_offset_frames * frame_interval
    shutter_open = centre - exposure / 2.0
    shutter_close = centre + exposure / 2.0
    bin_duration = exposure / samples
    sample_midpoints = [shutter_open + (i + 0.5) * bin_duration for i in range(samples)] if exposure > 0 else [centre] * samples
    blur = abs(velocity) * exposure
    motion_per_bin = abs(velocity) * bin_duration
    threshold = spec.get("max_motion_per_sample_px")
    threshold = None if threshold is None else finite(threshold, "max_motion_per_sample_px")
    if threshold is not None and threshold < 0:
        raise ValueError("max_motion_per_sample_px must be non-negative")
    warning = None
    if threshold is not None and motion_per_bin > threshold:
        warning = "uniform temporal-bin motion exceeds authored threshold"
    return {"frame_interval_s": frame_interval, "exposure_s": exposure,
            "shutter_open_relative_s": shutter_open, "shutter_close_relative_s": shutter_close,
            "shutter_center_offset_frames": centre_offset_frames,
            "blur_extent_px": blur, "temporal_samples": samples,
            "uniform_bin_duration_s": bin_duration,
            "sample_midpoints_relative_s": sample_midpoints,
            "motion_per_uniform_temporal_bin_px": motion_per_bin,
            "max_motion_per_sample_px": threshold, "warning": warning,
            "interpretation_boundary": "The sample midpoints assume uniform temporal bins. A renderer may use stratified, weighted, adaptive or otherwise different temporal samples, so use its actual distribution for convergence decisions."}


def self_test():
    result = compute({"fps": 24, "shutter_angle_deg": 180,
                      "screen_velocity_px_per_s": 240, "temporal_samples": 5,
                      "max_motion_per_sample_px": 2})
    assert abs(result["exposure_s"] - 1/48) < 1e-9
    assert abs(result["blur_extent_px"] - 5) < 1e-9
    assert len(result["sample_midpoints_relative_s"]) == 5
    return {"status": "PASS", "motion_per_bin_px": result["motion_per_uniform_temporal_bin_px"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json", nargs="?")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else compute(json.loads(Path(args.json).read_text(encoding="utf-8"))) if args.json else parser.error("json required unless --self-test")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
