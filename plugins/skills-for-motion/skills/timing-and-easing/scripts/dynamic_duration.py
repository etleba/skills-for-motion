#!/usr/bin/env python3
"""Derive a calibrated candidate duration from explicit motion-scale relationships."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

TOOL = "dynamic_duration"


def num(value: Any, label: str, positive: bool = False) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be numeric, not boolean")
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    if positive and out <= 0:
        raise ValueError(f"{label} must be positive")
    return out


def load(path: str) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("input root must be an object")
    return value

def derive(spec: dict[str, Any]) -> dict[str, Any]:
    ref = spec.get("reference")
    candidate = spec.get("candidate")
    if not isinstance(ref, dict) or not isinstance(candidate, dict):
        raise ValueError("reference and candidate must be objects")
    ref_distance = num(ref.get("distance"), "reference.distance", True)
    ref_duration = num(ref.get("duration_ms"), "reference.duration_ms", True)
    distance = num(candidate.get("distance"), "candidate.distance", True)
    distance_exp = num(spec.get("distance_exponent"), "distance_exponent")
    if distance_exp < 0:
        raise ValueError("distance_exponent must be non-negative")

    factors = {"distance": (distance / ref_distance) ** distance_exp}
    for name in ("area", "viewing_scale"):
        ratio_key = f"{name}_ratio"
        exponent_key = f"{name}_exponent"
        if spec.get(ratio_key) is not None:
            ratio = num(spec[ratio_key], ratio_key, True)
            exponent = num(spec.get(exponent_key), exponent_key)
            if exponent < 0:
                raise ValueError(f"{exponent_key} must be non-negative")
            factors[name] = ratio ** exponent
    for name in ("task_multiplier", "repetition_multiplier"):
        if spec.get(name) is not None:
            factors[name] = num(spec[name], name, True)

    raw = ref_duration
    for value in factors.values():
        raw *= value
    minimum = num(spec["min_ms"], "min_ms", True) if spec.get("min_ms") is not None else None
    maximum = num(spec["max_ms"], "max_ms", True) if spec.get("max_ms") is not None else None
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ValueError("min_ms must not exceed max_ms")
    duration = max(minimum, raw) if minimum is not None else raw
    duration = min(maximum, duration) if maximum is not None else duration
    return {
        "tool": TOOL,
        "status": "PASS",
        "reference": {"distance": ref_distance, "duration_ms": ref_duration},
        "candidate_distance": distance,
        "factors": factors,
        "raw_duration_ms": round(raw, 6),
        "duration_ms": round(duration, 6),
        "clamped": not math.isclose(raw, duration),
        "interpretation_boundary": (
            "This is a caller-calibrated relative duration model. Published guidance names vendor "
            "dynamic-duration systems but does not supply an authoritative vendor formula; this "
            "tool therefore does not claim to reproduce one. Review entry, exit and in-place events separately."
        ),
    }


def emit(report: dict[str, Any], output: str | None, force: bool) -> None:
    payload = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if output:
        target = Path(output).expanduser().resolve()
        if target.exists() and not force:
            raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)


def self_test() -> dict[str, Any]:
    report = derive({
        "reference": {"distance": 100, "duration_ms": 200},
        "candidate": {"distance": 400},
        "distance_exponent": 0.5,
        "area_ratio": 2,
        "area_exponent": 0.25,
    })
    checks = {
        "distance_factor": report["factors"]["distance"] == 2.0,
        "greater": report["duration_ms"] > 400,
        "boundary": "does not claim" in report["interpretation_boundary"],
    }
    return {"tool": TOOL, "status": "PASS" if all(checks.values()) else "FAIL", "checks": checks}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?", help="JSON duration model")
    parser.add_argument("--output", help="optional JSON result path")
    parser.add_argument("--force", action="store_true", help="replace an existing output path")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        report = self_test() if args.self_test else derive(load(args.spec)) if args.spec else None
        if report is None:
            parser.error("spec is required unless --self-test is used")
        emit(report, args.output, args.force)
        return 0 if report.get("status") == "PASS" else 1
    except (ValueError, OSError, json.JSONDecodeError, TypeError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
