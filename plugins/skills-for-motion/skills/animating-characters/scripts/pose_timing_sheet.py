#!/usr/bin/env python3
"""Build and validate pose, breakdown, hold, contact and accent timing on an explicit frame clock."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

KINDS = {"key", "breakdown", "hold", "contact", "accent", "transition"}


def number(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def frame_of(seconds, fps):
    value = number(seconds, "time") * fps
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


def parse_pose(item, index, fps):
    if not isinstance(item, dict):
        raise ValueError(f"poses[{index}] must be an object")
    ident = str(item.get("id", "")).strip()
    if not ident:
        raise ValueError(f"poses[{index}].id is required")
    kind = str(item.get("kind", "key"))
    if kind not in KINDS:
        raise ValueError(f"unsupported pose kind: {kind}")
    if "frame" in item:
        start = int(item["frame"])
    elif "start_frame" in item:
        start = int(item["start_frame"])
    elif "start" in item:
        start = frame_of(item["start"], fps)
    else:
        raise ValueError(f"pose {ident} needs frame/start_frame/start")

    if "end_frame" in item:
        end = int(item["end_frame"])
    elif "end" in item:
        end = frame_of(item["end"], fps)
    else:
        end = start
    if end < start:
        raise ValueError(f"pose {ident} ends before it starts")
    if kind == "hold" and end <= start:
        raise ValueError(f"hold {ident} needs positive exposure")
    return {
        "id": ident,
        "kind": kind,
        "frame": start,
        "end_frame": end,
        "duration_frames": end - start,
        "purpose": str(item.get("purpose", "")),
        "group": str(item.get("group", "")),
    }


def analyse(spec):
    fps = number(spec.get("fps", 24), "fps")
    if fps <= 0:
        raise ValueError("fps must be positive")
    raw = spec.get("poses")
    if not isinstance(raw, list) or not raw:
        raise ValueError("poses must be a non-empty array")
    poses = [parse_pose(item, i, fps) for i, item in enumerate(raw)]
    ids = [p["id"] for p in poses]
    if len(ids) != len(set(ids)):
        raise ValueError("pose ids must be unique")
    poses.sort(key=lambda p: (p["frame"], p["end_frame"], p["id"]))

    findings = []
    same_frame = {}
    for pose in poses:
        same_frame.setdefault(pose["frame"], []).append(pose["id"])
        if not pose["purpose"]:
            findings.append({"level": "WARN", "code": "missing-purpose", "pose": pose["id"]})
    for frame, names in same_frame.items():
        if len(names) > 1:
            findings.append({"level": "WARN", "code": "shared-frame", "frame": frame, "poses": names})

    intervals = []
    for pose, following in zip(poses, poses[1:]):
        exposure = following["frame"] - pose["frame"]
        intervals.append({"from": pose["id"], "to": following["id"], "exposure_frames": exposure,
                          "exposure_seconds": exposure / fps})
        if exposure < 0:
            findings.append({"level": "FAIL", "code": "negative-exposure", "from": pose["id"], "to": following["id"]})

    required = {str(x) for x in spec.get("required_kinds", [])}
    unknown_required = required - KINDS
    if unknown_required:
        raise ValueError(f"unknown required kinds: {sorted(unknown_required)}")
    present = {p["kind"] for p in poses}
    missing = sorted(required - present)
    if missing:
        findings.append({"level": "WARN", "code": "missing-kinds", "kinds": missing})

    status = "FAIL" if any(f["level"] == "FAIL" for f in findings) else "WARN" if findings else "PASS"
    return {"tool": "pose_timing_sheet", "status": status, "fps": fps, "poses": poses,
            "intervals": intervals, "present_kinds": sorted(present), "findings": findings,
            "interpretation_boundary": "Frame exposure and event structure are mechanical. Acting value and appeal require playback review."}


def self_test():
    result = analyse({
        "fps": 24,
        "required_kinds": ["key", "breakdown", "hold"],
        "poses": [
            {"id": "key-a", "kind": "key", "frame": 0, "purpose": "start"},
            {"id": "break", "kind": "breakdown", "frame": 5, "purpose": "arc"},
            {"id": "key-b", "kind": "key", "frame": 9, "purpose": "contact"},
            {"id": "hold-b", "kind": "hold", "start_frame": 9, "end_frame": 13, "purpose": "read"},
        ],
    })
    assert result["intervals"][0]["exposure_frames"] == 5
    assert "hold" in result["present_kinds"]
    return {"status": "PASS", "pose_count": len(result["poses"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON timing specification")
    parser.add_argument("--output")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
