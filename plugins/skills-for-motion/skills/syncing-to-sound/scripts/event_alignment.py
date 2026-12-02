#!/usr/bin/env python3
"""Align two ordered authored event sequences by dynamic programming with explicit gap/label costs."""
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


def sequence(raw: Any, label: str) -> list[dict]:
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label} must be a non-empty array")
    out = []
    previous = None
    ids = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"{label}[{index}] must be an object")
        time_s = number(item.get("time"), f"{label}[{index}].time")
        if previous is not None and time_s < previous:
            raise ValueError(f"{label} times must be nondecreasing; item {index} is earlier than its predecessor")
        previous = time_s
        ident = str(item.get("id", f"{label}-{index}"))
        if ident in ids:
            raise ValueError(f"duplicate {label} id: {ident}")
        ids.add(ident)
        out.append({"id": ident, "time": time_s, "label": str(item.get("label", "")),
                    "source": item})
    return out


def run(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    audio = sequence(spec.get("audio"), "audio")
    motion = sequence(spec.get("motion"), "motion")
    gap = number(spec.get("gap_cost", 0.15), "gap_cost")
    label_penalty = number(spec.get("label_penalty", 0.0), "label_penalty")
    if gap < 0 or label_penalty < 0:
        raise ValueError("gap_cost and label_penalty must be >= 0")
    n, m = len(audio), len(motion)
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    previous = {}
    for i in range(1, n + 1):
        dp[i][0] = i * gap
        previous[(i, 0)] = (i - 1, 0, "drop_audio")
    for j in range(1, m + 1):
        dp[0][j] = j * gap
        previous[(0, j)] = (0, j - 1, "drop_motion")
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = abs(audio[i - 1]["time"] - motion[j - 1]["time"])
            if audio[i - 1]["label"] and motion[j - 1]["label"] and audio[i - 1]["label"] != motion[j - 1]["label"]:
                cost += label_penalty
            candidates = [
                (dp[i - 1][j - 1] + cost, i - 1, j - 1, "match"),
                (dp[i - 1][j] + gap, i - 1, j, "drop_audio"),
                (dp[i][j - 1] + gap, i, j - 1, "drop_motion"),
            ]
            value, pi, pj, action = min(candidates, key=lambda row: (row[0], row[3]))
            dp[i][j] = value
            previous[(i, j)] = (pi, pj, action)

    i, j = n, m
    matches = []
    gaps = []
    while i or j:
        pi, pj, action = previous[(i, j)]
        if action == "match":
            a = audio[i - 1]
            b = motion[j - 1]
            matches.append({
                "audio_index": i - 1,
                "motion_index": j - 1,
                "audio_id": a["id"],
                "motion_id": b["id"],
                "offset_s": b["time"] - a["time"],
                "audio": a["source"],
                "motion": b["source"],
            })
        elif action == "drop_audio":
            gaps.append({"action": action, "audio_index": i - 1,
                         "audio_id": audio[i - 1]["id"]})
        else:
            gaps.append({"action": action, "motion_index": j - 1,
                         "motion_id": motion[j - 1]["id"]})
        i, j = pi, pj
    matches.reverse()
    gaps.reverse()
    offsets = [row["offset_s"] for row in matches]
    return {
        "status": "PASS",
        "operation": "event-alignment",
        "cost": dp[n][m],
        "gap_cost": gap,
        "label_penalty": label_penalty,
        "matches": matches,
        "gaps": gaps,
        "mean_offset_s": sum(offsets) / len(offsets) if offsets else None,
        "mean_abs_offset_s": sum(abs(value) for value in offsets) / len(offsets) if offsets else None,
        "max_abs_offset_s": max((abs(value) for value in offsets), default=None),
        "interpretation": "The optimal sequence alignment is defined only by the supplied temporal, label and gap costs; it does not establish perceptual or narrative equivalence."
    }


def self_test() -> dict:
    result = run({
        "audio": [{"id": "a", "time": 0.0, "label": "hit"},
                  {"id": "b", "time": 1.0, "label": "hit"}],
        "motion": [{"id": "x", "time": 0.02, "label": "hit"},
                   {"id": "y", "time": 1.03, "label": "hit"}],
        "gap_cost": 0.2,
        "label_penalty": 0.05,
    })
    checks = {
        "two_matches": len(result["matches"]) == 2,
        "offset_bound": result["max_abs_offset_s"] is not None and result["max_abs_offset_s"] < 0.04,
        "ids_preserved": result["matches"][0]["audio_id"] == "a" and result["matches"][0]["motion_id"] == "x",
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
            result = run(json.loads(Path(args.input).read_text(encoding="utf-8")))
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
        print(json.dumps({"status": "FAIL", "operation": "event-alignment",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
