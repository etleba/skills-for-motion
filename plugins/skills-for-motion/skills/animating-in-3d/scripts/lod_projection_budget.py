#!/usr/bin/env python3
"""Estimate projected object width and select a state-aware screen-space LOD with hysteresis."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def finite(value, label):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"{label} must be finite")
    return parsed


def positive(value, label):
    parsed = finite(value, label)
    if parsed <= 0:
        raise ValueError(f"{label} must be positive")
    return parsed


def positive_integer(value, label):
    parsed = positive(value, label)
    if not parsed.is_integer():
        raise ValueError(f"{label} must be an integer")
    return int(parsed)


def parse_thresholds(raw):
    if not isinstance(raw, list) or not raw:
        raise ValueError("lod_thresholds must be a non-empty array")
    rows = []
    names = set()
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"lod_thresholds[{i}] must be an object")
        name = str(item.get("name", "")).strip()
        if not name or name in names:
            raise ValueError("LOD names must be unique non-empty strings")
        names.add(name)
        enter = finite(item.get("min_px"), f"lod_thresholds[{i}].min_px")
        exit_px = finite(item.get("exit_px", enter), f"lod_thresholds[{i}].exit_px")
        if enter < 0 or exit_px < 0 or exit_px > enter:
            raise ValueError("require 0 <= exit_px <= min_px for each LOD")
        rows.append({"name": name, "min_px": enter, "exit_px": exit_px})
    rows.sort(key=lambda row: row["min_px"], reverse=True)
    return rows


def project(spec):
    sensor = positive(spec.get("sensor_width_mm"), "sensor_width_mm")
    focal = positive(spec.get("focal_length_mm"), "focal_length_mm")
    depth = positive(spec.get("depth_m"), "depth_m")
    width = positive(spec.get("object_width_m"), "object_width_m")
    pixels = positive_integer(spec.get("image_width_px"), "image_width_px")
    fov = 2 * math.atan(sensor / (2 * focal))
    view_width = 2 * depth * math.tan(fov / 2)
    projected = width / view_width * pixels
    thresholds = parse_thresholds(spec.get("lod_thresholds"))

    eligible = next((row["name"] for row in thresholds if projected >= row["min_px"]), None)
    current = spec.get("current_lod")
    selected = eligible
    reason = "entry-threshold"
    if current is not None:
        current = str(current)
        matches = [row for row in thresholds if row["name"] == current]
        if not matches:
            raise ValueError("current_lod must name one of lod_thresholds")
        current_row = matches[0]
        higher = next((row["name"] for row in thresholds
                       if row["min_px"] > current_row["min_px"] and projected >= row["min_px"]), None)
        if higher is not None:
            selected = higher
            reason = "higher-detail-entry"
        elif projected >= current_row["exit_px"]:
            selected = current
            reason = "held-by-hysteresis"
        else:
            selected = eligible if eligible != current else None
            reason = "left-current-exit"

    return {"horizontal_fov_deg": math.degrees(fov), "projected_width_px": projected,
            "selected_lod": selected, "selection_reason": reason,
            "thresholds": thresholds, "current_lod": current,
            "interpretation_boundary": "Projected width and hysteresis are deterministic selection mechanics. Salience, silhouette error and actual runtime cost still require authored thresholds and representative profiling."}


def self_test():
    base = {"sensor_width_mm": 36, "focal_length_mm": 50, "depth_m": 10,
            "object_width_m": 1, "image_width_px": 1920,
            "lod_thresholds": [{"name": "high", "min_px": 300, "exit_px": 260},
                               {"name": "mid", "min_px": 200, "exit_px": 160},
                               {"name": "low", "min_px": 50, "exit_px": 35}]}
    result = project({**base, "current_lod": "mid"})
    assert result["selected_lod"] == "mid"
    return {"status": "PASS", "selected_lod": result["selected_lod"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json", nargs="?")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else project(json.loads(Path(args.json).read_text(encoding="utf-8"))) if args.json else parser.error("json required unless --self-test")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
