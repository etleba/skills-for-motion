#!/usr/bin/env python3
"""Compare declared invariant attributes across authored generation keyframes."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def metric(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return 0.0 if a == b else None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if not math.isfinite(float(a)) or not math.isfinite(float(b)):
            raise ValueError("numeric invariant values must be finite")
        return abs(float(a) - float(b))
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return None
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in a + b):
            if not all(math.isfinite(float(x)) for x in a + b):
                raise ValueError("vector invariant values must be finite")
            return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))
        return 0.0 if a == b else None
    return 0.0 if a == b else None


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    invariants = spec.get("invariants")
    keyframes = spec.get("keyframes")
    if not isinstance(invariants, list) or not invariants or not all(isinstance(x, str) and x for x in invariants):
        raise ValueError("invariants must be a non-empty string array")
    if len(set(invariants)) != len(invariants):
        raise ValueError("invariants must be unique")
    if not isinstance(keyframes, list) or len(keyframes) < 2:
        raise ValueError("keyframes must contain at least two records")
    tolerances = spec.get("tolerances", {})
    if not isinstance(tolerances, dict):
        raise ValueError("tolerances must be an object")
    frames = []
    seen = set()
    for i, row in enumerate(keyframes):
        if not isinstance(row, dict):
            raise ValueError(f"keyframes[{i}] must be an object")
        frame = row.get("frame")
        if isinstance(frame, bool) or not isinstance(frame, int) or frame < 0 or frame in seen:
            raise ValueError(f"keyframes[{i}].frame must be unique non-negative integer")
        seen.add(frame)
        attrs = row.get("attributes")
        if not isinstance(attrs, dict):
            raise ValueError(f"keyframes[{i}].attributes must be an object")
        for invariant in invariants:
            if invariant not in attrs:
                raise ValueError(f"frame {frame} missing invariant {invariant}")
        frames.append({"frame": frame, "attributes": attrs})
    frames.sort(key=lambda row: row["frame"])
    expected = spec.get("expected", frames[0]["attributes"])
    if not isinstance(expected, dict):
        raise ValueError("expected must be an object")
    findings = []
    for invariant in invariants:
        if invariant not in expected:
            raise ValueError(f"expected missing invariant {invariant}")
        tolerance = tolerances.get(invariant, 0.0)
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or tolerance < 0:
            raise ValueError(f"tolerance for {invariant} must be >= 0")
        for row in frames:
            distance = metric(row["attributes"][invariant], expected[invariant])
            if distance is None or distance > float(tolerance):
                findings.append({"level": "WARN", "code": "invariant-drift", "frame": row["frame"],
                                 "invariant": invariant, "distance": distance, "tolerance": float(tolerance)})
    return {"status": "WARN" if findings else "PASS", "operation": "keyframe-consistency",
            "invariants": invariants, "frames": frames, "findings": findings,
            "interpretation": "Only declared attributes are compared; passing does not establish between-frame pixel or semantic consistency."}


def self_test() -> dict:
    result = analyse({"invariants": ["count", "centre"], "tolerances": {"centre": 0.2},
        "keyframes": [
            {"frame": 0, "attributes": {"count": 2, "centre": [0.0, 0.0]}},
            {"frame": 10, "attributes": {"count": 2, "centre": [0.1, 0.0]}}]})
    checks = {"tolerance": result["status"] == "PASS", "fields": result["invariants"] == ["count", "centre"]}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else None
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
        return 1 if result.get("status") == "FAIL" else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "keyframe-consistency", "error": str(exc)},
                         indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
