#!/usr/bin/env python3
"""Audit authored audio/visual event offsets against intentional targets and tolerances."""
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


def audit(data: Any) -> dict:
    if isinstance(data, list):
        pairs = data
        defaults: dict[str, Any] = {}
    elif isinstance(data, dict):
        pairs = data.get("pairs")
        defaults = data
    else:
        raise ValueError("input must be an array or object with pairs")
    if not isinstance(pairs, list) or not pairs:
        raise ValueError("at least one audio/visual pair is required")

    rows = []
    for index, pair in enumerate(pairs):
        if not isinstance(pair, dict):
            raise ValueError(f"pairs[{index}] must be an object")
        ident = str(pair.get("id", f"pair-{index}"))
        audio = number(pair.get("audio_time_s"), f"{ident}.audio_time_s")
        visual = number(pair.get("visual_time_s"), f"{ident}.visual_time_s")
        target = number(pair.get("target_offset_ms", defaults.get("target_offset_ms", 0.0)),
                        f"{ident}.target_offset_ms")
        symmetric = pair.get("tolerance_ms", defaults.get("tolerance_ms", 80.0))
        early = number(pair.get("early_tolerance_ms", defaults.get("early_tolerance_ms", symmetric)),
                       f"{ident}.early_tolerance_ms")
        late = number(pair.get("late_tolerance_ms", defaults.get("late_tolerance_ms", symmetric)),
                      f"{ident}.late_tolerance_ms")
        if early < 0 or late < 0:
            raise ValueError(f"{ident}: tolerances must be >= 0")
        observed = 1000.0 * (visual - audio)
        error = observed - target
        within = (-early <= error <= late)
        rows.append({
            "id": ident,
            "relationship": pair.get("relationship", "unspecified"),
            "audio_time_s": audio,
            "visual_time_s": visual,
            "observed_offset_ms": observed,
            "target_offset_ms": target,
            "error_ms": error,
            "early_tolerance_ms": early,
            "late_tolerance_ms": late,
            "status": "PASS" if within else "WARN",
        })
    return {
        "status": "PASS" if all(row["status"] == "PASS" for row in rows) else "WARN",
        "operation": "av-sync-audit",
        "sign_convention": "positive observed_offset_ms means visual occurs after audio",
        "pairs": rows,
        "interpretation": "This checks authored timestamps only; it does not measure display, audio-device or haptic latency."
    }


def self_test() -> dict:
    result = audit({
        "pairs": [
            {"id": "coincident", "audio_time_s": 1.0, "visual_time_s": 1.025,
             "target_offset_ms": 25, "tolerance_ms": 5},
            {"id": "anticipated", "audio_time_s": 2.0, "visual_time_s": 1.96,
             "target_offset_ms": -40, "early_tolerance_ms": 3, "late_tolerance_ms": 3},
        ]
    })
    checks = {
        "intentional_offsets_pass": result["status"] == "PASS",
        "sign_convention": abs(result["pairs"][1]["observed_offset_ms"] + 40.0) < 1e-9,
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
                parser.error("input JSON is required unless --self-test is used")
            result = audit(json.loads(Path(args.input).read_text(encoding="utf-8")))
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
        print(json.dumps({"status": "FAIL", "operation": "av-sync-audit",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
