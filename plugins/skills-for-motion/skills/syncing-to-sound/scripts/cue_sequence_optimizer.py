#!/usr/bin/env python3
"""Move authored events towards cue times within explicit per-event timing limits."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from _schema_check import require_valid


def number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def solve(data: dict) -> dict:
    if not isinstance(data, dict):
        raise ValueError("input root must be an object")
    raw_cues = data.get("cues_ms")
    raw_events = data.get("events")
    if not isinstance(raw_cues, list) or not raw_cues:
        raise ValueError("cues_ms must be a non-empty array")
    if not isinstance(raw_events, list) or not raw_events:
        raise ValueError("events must be a non-empty array")
    cues = sorted(number(value, f"cues_ms[{i}]") for i, value in enumerate(raw_cues))
    events = []
    seen = set()
    total_cost = 0.0
    for index, event in enumerate(raw_events):
        if not isinstance(event, dict):
            raise ValueError(f"events[{index}] must be an object")
        ident = str(event.get("id", ""))
        if not ident:
            raise ValueError(f"events[{index}].id must be non-empty")
        if ident in seen:
            raise ValueError(f"duplicate event id: {ident}")
        seen.add(ident)
        original = number(event.get("time_ms"), f"{ident}.time_ms")
        max_shift = number(event.get("max_shift_ms", 80.0), f"{ident}.max_shift_ms")
        weight = number(event.get("weight", 1.0), f"{ident}.weight")
        if max_shift < 0 or weight < 0:
            raise ValueError(f"{ident}: max_shift_ms and weight must be >= 0")
        nearest = min(cues, key=lambda cue: (abs(cue - original), cue))
        requested = nearest - original
        applied = max(-max_shift, min(max_shift, requested))
        aligned = original + applied
        cost = weight * abs(applied)
        total_cost += cost
        events.append({"id": ident, "original_ms": original, "aligned_ms": aligned,
                       "shift_ms": applied, "requested_shift_ms": requested,
                       "nearest_cue_ms": nearest, "max_shift_ms": max_shift,
                       "weight": weight, "cost": cost})

    crossings = []
    for left, right in zip(events, events[1:]):
        if left["aligned_ms"] > right["aligned_ms"]:
            crossings.append({"before": left["id"], "after": right["id"],
                              "before_aligned_ms": left["aligned_ms"],
                              "after_aligned_ms": right["aligned_ms"]})
    return {
        "status": "WARN" if crossings else "PASS",
        "operation": "cue-sequence-optimizer",
        "events": events,
        "weighted_shift_cost": total_cost,
        "order_crossings": crossings,
        "interpretation": "This minimises each event's distance to its nearest supplied cue within its own shift bound. It does not decide whether the cue relationship is perceptually or narratively correct."
    }


def self_test() -> dict:
    result = solve({"cues_ms": [100, 200], "events": [
        {"id": "a", "time_ms": 92, "max_shift_ms": 20},
        {"id": "b", "time_ms": 150, "max_shift_ms": 10}
    ]})
    checks = {
        "nearest_alignment": result["events"][0]["aligned_ms"] == 100,
        "bounded_shift": result["events"][1]["aligned_ms"] == 140,
        "cost_reported": result["weighted_shift_cost"] == 18,
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.input:
                parser.error("input is required unless --self-test is used")
            data = json.loads(Path(args.input).read_text(encoding="utf-8"))
            require_valid(data, "cue-alignment.schema.json")
            result = solve(data)
        text = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if result.get("status") in {"PASS", "WARN"} else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "cue-sequence-optimizer",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
