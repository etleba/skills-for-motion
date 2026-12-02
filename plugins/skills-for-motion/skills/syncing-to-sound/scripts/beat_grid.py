#!/usr/bin/env python3
"""Generate a constant-tempo beat/subdivision grid from an explicit JSON specification."""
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


def positive_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{label} must be a positive integer")
    return value


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    bpm = number(spec.get("bpm"), "bpm")
    if bpm <= 0:
        raise ValueError("bpm must be > 0")
    start = number(spec.get("start", 0.0), "start")
    bars = positive_int(spec.get("bars", 1), "bars")
    beats_per_bar = positive_int(spec.get("beats_per_bar", 4), "beats_per_bar")
    beat_unit = positive_int(spec.get("beat_unit", 4), "beat_unit")
    if beat_unit not in {1, 2, 4, 8, 16, 32}:
        raise ValueError("beat_unit must be one of 1, 2, 4, 8, 16, 32")
    subdivision = positive_int(spec.get("subdivision", 1), "subdivision")
    include_end = bool(spec.get("include_end_boundary", True))
    steps = bars * beats_per_bar * subdivision
    count = steps + 1 if include_end else steps
    if count > 1_000_000:
        raise ValueError("requested beat grid exceeds 1,000,000 cue points")
    beat_seconds = 60.0 / bpm
    step_seconds = beat_seconds / subdivision
    cues = []
    for i in range(count):
        absolute_beat = i // subdivision
        cues.append({
            "index": i,
            "time_s": start + i * step_seconds,
            "bar": absolute_beat // beats_per_bar + 1,
            "beat": absolute_beat % beats_per_bar + 1,
            "subdivision": i % subdivision,
            "subdivision_index": i % subdivision,
            "is_end_boundary": include_end and i == steps,
        })
    return {
        "status": "PASS",
        "operation": "beat-grid",
        "bpm": bpm,
        "bars": bars,
        "beats_per_bar": beats_per_bar,
        "beat_unit": beat_unit,
        "subdivision": subdivision,
        "start_s": start,
        "beat_seconds": beat_seconds,
        "subdivision_seconds": step_seconds,
        "cues": cues,
        "interpretation": "A constant metrical grid is not a command to synchronise every audiovisual event."
    }


def self_test() -> dict:
    result = analyse({"bpm": 120, "start": 0, "bars": 2,
                      "beats_per_bar": 6, "beat_unit": 8, "subdivision": 2})
    checks = {
        "step_duration": abs(result["subdivision_seconds"] - 0.25) < 1e-12,
        "beat_unit_preserved": result["beat_unit"] == 8,
        "end_boundary": len(result["cues"]) == 25 and result["cues"][-1]["is_end_boundary"],
        "bar_boundary": result["cues"][12]["bar"] == 2 and result["cues"][12]["beat"] == 1,
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?", help="JSON specification path")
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
        return 0 if result.get("status") == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "beat-grid",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

