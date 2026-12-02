#!/usr/bin/env python3
"""Validate haptic pulse ranges, overlap, union duty cycle and declared fallback/control."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


def number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def union_duration(intervals: list[tuple[float, float]]) -> float:
    if not intervals:
        return 0.0
    merged = []
    for start, end in sorted(intervals):
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return math.fsum(end - start for start, end in merged)


def overlap_spans(pulses: list[dict]) -> list[dict]:
    if not pulses:
        return []
    points = sorted({p["start"] for p in pulses} | {p["end"] for p in pulses})
    rows = []
    for left, right in zip(points, points[1:]):
        if right <= left:
            continue
        mid = (left + right) / 2.0
        active = [p for p in pulses if p["start"] <= mid < p["end"]]
        if len(active) > 1:
            rows.append({"start": left, "end": right, "duration": right - left,
                         "active_ids": [p["id"] for p in active], "count": len(active)})
    return rows


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    raw = spec.get("pulses")
    if not isinstance(raw, list) or not raw:
        raise ValueError("pulses must be a non-empty array")
    window_start = number(spec.get("window_start", 0.0), "window_start")
    window_seconds = number(spec.get("window_seconds", 1.0), "window_seconds")
    if window_seconds <= 0:
        raise ValueError("window_seconds must be > 0")
    window_end = window_start + window_seconds
    limit = number(spec.get("max_duty_cycle", 1.0), "max_duty_cycle")
    if not 0 <= limit <= 1:
        raise ValueError("max_duty_cycle must be in 0..1")

    findings: list[dict] = []
    active_rows: list[dict] = []
    all_rows: list[dict] = []
    seen: set[str] = set()
    for index, pulse in enumerate(raw):
        if not isinstance(pulse, dict):
            raise ValueError(f"pulses[{index}] must be an object")
        ident = str(pulse.get("id", f"pulse-{index}"))
        if ident in seen:
            raise ValueError(f"duplicate pulse id: {ident}")
        seen.add(ident)
        start = number(pulse.get("start"), f"{ident}.start")
        duration_ms = number(pulse.get("duration_ms"), f"{ident}.duration_ms")
        amplitude = number(pulse.get("amplitude", 1.0), f"{ident}.amplitude")
        if duration_ms < 0 or not 0 <= amplitude <= 1:
            raise ValueError(f"{ident}: duration_ms must be >= 0 and amplitude must be in 0..1")
        actuator = str(pulse.get("actuator", "default"))
        end = start + duration_ms / 1000.0
        row = {"id": ident, "start": start, "end": end, "duration_ms": duration_ms,
               "amplitude": amplitude, "actuator": actuator}
        all_rows.append(row)
        clipped_start = max(start, window_start)
        clipped_end = min(end, window_end)
        if amplitude > 0 and clipped_end > clipped_start:
            active_rows.append({**row, "start": clipped_start, "end": clipped_end})

    by_actuator = {}
    for actuator in sorted({p["actuator"] for p in all_rows}):
        active = [p for p in active_rows if p["actuator"] == actuator]
        duty = union_duration([(p["start"], p["end"]) for p in active]) / window_seconds
        overlaps = overlap_spans(active)
        by_actuator[actuator] = {"duty_cycle": duty, "overlap_spans": overlaps,
                                 "peak_concurrent_commands": max([row["count"] for row in overlaps], default=1 if active else 0)}
        if duty > limit:
            findings.append({"level": "WARN", "code": "duty-cycle", "actuator": actuator,
                             "duty_cycle": duty, "limit": limit})
        if overlaps:
            findings.append({"level": "WARN", "code": "overlapping-commands", "actuator": actuator,
                             "spans": len(overlaps)})

    require_fallback = bool(spec.get("require_fallback", False))
    fallback = spec.get("fallback")
    if require_fallback and not (isinstance(fallback, str) and fallback.strip()):
        findings.append({"level": "FAIL", "code": "fallback-required",
                         "message": "require_fallback is true but fallback is empty"})
    require_control = bool(spec.get("require_disable_control", False))
    disable_supported = spec.get("disable_supported")
    if require_control and disable_supported is not True:
        findings.append({"level": "FAIL", "code": "disable-control-required",
                         "message": "require_disable_control is true but disable_supported is not true"})

    levels = {row["level"] for row in findings}
    status = "FAIL" if "FAIL" in levels else ("WARN" if "WARN" in levels else "PASS")
    return {
        "status": status,
        "operation": "haptic-pattern-lint",
        "window": {"start": window_start, "end": window_end, "seconds": window_seconds},
        "max_duty_cycle": limit,
        "pulses": all_rows,
        "by_actuator": by_actuator,
        "global_overlap_spans": overlap_spans(active_rows),
        "fallback": fallback,
        "disable_supported": disable_supported,
        "findings": findings,
        "interpretation": "Timing and command overlap are mechanical diagnostics; perceived intensity and semantic fit require target-device review."
    }


def self_test() -> dict:
    result = analyse({
        "pulses": [
            {"id": "a", "start": 0.0, "duration_ms": 100, "amplitude": 0.5, "actuator": "left"},
            {"id": "b", "start": 0.05, "duration_ms": 100, "amplitude": 0.8, "actuator": "left"},
            {"id": "silent", "start": 0.0, "duration_ms": 500, "amplitude": 0.0, "actuator": "left"},
        ],
        "window_seconds": 1.0,
        "max_duty_cycle": 0.2,
        "require_fallback": True,
        "fallback": "visual confirmation",
        "require_disable_control": True,
        "disable_supported": True,
    })
    checks = {
        "union_duty_not_sum": abs(result["by_actuator"]["left"]["duty_cycle"] - 0.15) < 1e-12,
        "overlap_detected": len(result["by_actuator"]["left"]["overlap_spans"]) == 1,
        "zero_amplitude_excluded": abs(result["by_actuator"]["left"]["duty_cycle"] - 0.15) < 1e-12,
        "fallback_present": not any(f["code"] == "fallback-required" for f in result["findings"]),
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.spec:
                parser.error("spec is required unless --self-test is used")
            result = analyse(json.loads(Path(args.spec).read_text(encoding="utf-8")))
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
        print(json.dumps({"status": "FAIL", "operation": "haptic-pattern-lint",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
