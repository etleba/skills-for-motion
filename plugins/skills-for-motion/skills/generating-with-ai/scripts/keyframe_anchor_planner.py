#!/usr/bin/env python3
"""Select sparse authored keyframe anchors from temporal change/risk scores."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

FIELDS = ("motion_change", "semantic_change", "identity_risk", "camera_change")


def finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def analyse(spec: dict, min_gap: int, max_anchors: int) -> dict:
    frames = spec.get("frames") if isinstance(spec, dict) else None
    if not isinstance(frames, list) or len(frames) < 2:
        raise ValueError("frames must contain at least two records")
    if min_gap < 0 or max_anchors < 2:
        raise ValueError("min_gap must be >= 0 and max_anchors >= 2")
    weights = spec.get("weights", {})
    if not isinstance(weights, dict):
        raise ValueError("weights must be an object")
    w = {field: finite(weights.get(field, 1.0), f"weights.{field}") for field in FIELDS}
    if any(value < 0 for value in w.values()):
        raise ValueError("weights must be >= 0")
    rows = []
    seen = set()
    for i, row in enumerate(frames):
        if not isinstance(row, dict):
            raise ValueError(f"frames[{i}] must be an object")
        frame = row.get("frame")
        if isinstance(frame, bool) or not isinstance(frame, int) or frame < 0:
            raise ValueError(f"frames[{i}].frame must be a non-negative integer")
        if frame in seen:
            raise ValueError(f"duplicate frame: {frame}")
        seen.add(frame)
        values = {field: finite(row.get(field, 0.0), f"frame {frame}.{field}") for field in FIELDS}
        if any(value < 0 for value in values.values()):
            raise ValueError("change/risk scores must be >= 0")
        score = sum(w[field] * values[field] for field in FIELDS)
        rows.append({"frame": frame, "score": score, **values})
    rows.sort(key=lambda row: row["frame"])
    selected = [rows[0], rows[-1]]
    for row in sorted(rows[1:-1], key=lambda item: (-item["score"], item["frame"])):
        if len(selected) >= min(max_anchors, len(rows)):
            break
        if all(abs(row["frame"] - prior["frame"]) >= min_gap for prior in selected):
            selected.append(row)
    selected.sort(key=lambda row: row["frame"])
    return {"status": "PASS", "operation": "keyframe-anchor-planner",
            "min_gap_frames": min_gap, "max_anchors": max_anchors,
            "weights": w, "anchors": selected,
            "interpretation": "Scores prioritise supplied change/risk signals; semantic anchor importance remains authored."}

def self_test() -> dict:
    result = analyse({"frames": [
        {"frame": 0}, {"frame": 5, "motion_change": 2},
        {"frame": 10, "identity_risk": 5}, {"frame": 20}]}, min_gap=4, max_anchors=3)
    checks = {"endpoints": [result["anchors"][0]["frame"], result["anchors"][-1]["frame"]] == [0, 20],
              "risk_selected": any(row["frame"] == 10 for row in result["anchors"]),
              "actual_frame_gap": len(result["anchors"]) == 3}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--min-gap", type=int, default=1)
    parser.add_argument("--max-anchors", type=int, default=8)
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8")), args.min_gap, args.max_anchors) if args.input else None
        if result is None:
            parser.error("input JSON is required unless --self-test is used")
        text = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if result.get("status") == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "keyframe-anchor-planner", "error": str(exc)},
                         indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
