#!/usr/bin/env python3
"""Summarise time-aligned AOI fixation events for motion art-direction review.

Input fixations must already have been detected and assigned to semantic AOIs by
the eye-tracking workflow. This tool gates low-quality trials and reports overt
gaze order, time to fixation, dwell, and revisits. It does not infer attention,
comprehension, emotion, or eye-tracker calibration quality from coordinates.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import Any

class GazeError(ValueError):
    pass


def finite(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GazeError(f"{where} must be numeric")
    value = float(value)
    if not math.isfinite(value):
        raise GazeError(f"{where} must be finite")
    return value


def load(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GazeError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise GazeError("top-level JSON must be an object")
    return value

def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def parse(spec: dict[str, Any]) -> tuple[list[str], float, list[dict[str, Any]]]:
    order = spec.get("intended_aoi_order")
    if not isinstance(order, list) or not order or not all(isinstance(x, str) and x for x in order):
        raise GazeError("intended_aoi_order must be a non-empty string array")
    if len(set(order)) != len(order):
        raise GazeError("intended_aoi_order must not contain duplicates")
    threshold = finite(spec.get("min_tracking_quality", 0), "min_tracking_quality")
    if not 0 <= threshold <= 1:
        raise GazeError("min_tracking_quality must be between 0 and 1")
    trials = spec.get("trials")
    if not isinstance(trials, list) or not trials:
        raise GazeError("trials must be a non-empty array")
    return order, threshold, trials


def analyse_trial(trial: dict[str, Any], order: list[str], threshold: float, index: int) -> dict[str, Any]:
    if not isinstance(trial, dict):
        raise GazeError(f"trials[{index}] must be an object")
    ident = trial.get("id")
    if not isinstance(ident, str) or not ident:
        raise GazeError(f"trials[{index}].id must be non-empty")
    quality = finite(trial.get("tracking_quality"), f"trial {ident}.tracking_quality")
    if not 0 <= quality <= 1:
        raise GazeError(f"trial {ident}.tracking_quality must be between 0 and 1")
    fixations = trial.get("fixations")
    if not isinstance(fixations, list):
        raise GazeError(f"trial {ident}.fixations must be an array")
    if quality < threshold:
        return {"id": ident, "tracking_quality": quality, "included": False,
                "reason": "below min_tracking_quality", "outcome": trial.get("outcome")}

    parsed: list[dict[str, Any]] = []
    for f_index, fixation in enumerate(fixations):
        if not isinstance(fixation, dict):
            raise GazeError(f"trial {ident}.fixations[{f_index}] must be an object")
        aoi = fixation.get("aoi")
        if not isinstance(aoi, str) or not aoi:
            raise GazeError(f"trial {ident}.fixations[{f_index}].aoi must be non-empty")
        start = finite(fixation.get("start_ms"), f"trial {ident}.fixations[{f_index}].start_ms")
        duration = finite(fixation.get("duration_ms"), f"trial {ident}.fixations[{f_index}].duration_ms")
        if start < 0 or duration <= 0:
            raise GazeError(f"trial {ident}: fixation start must be >= 0 and duration > 0")
        parsed.append({"aoi": aoi, "start_ms": start, "duration_ms": duration})
    parsed.sort(key=lambda row: row["start_ms"])
    first: dict[str, float] = {}
    dwell: dict[str, float] = {aoi: 0.0 for aoi in order}
    visits: dict[str, int] = {aoi: 0 for aoi in order}
    previous: str | None = None
    for fixation in parsed:
        aoi = fixation["aoi"]
        if aoi not in dwell:
            continue
        first.setdefault(aoi, fixation["start_ms"])
        dwell[aoi] += fixation["duration_ms"]
        if aoi != previous:
            visits[aoi] += 1
        previous = aoi

    observed = [aoi for aoi, _ in sorted(first.items(), key=lambda pair: pair[1])]
    intended_seen = [aoi for aoi in order if aoi in first]
    observed_relevant = [aoi for aoi in observed if aoi in intended_seen]
    sequence_match = observed_relevant == intended_seen
    first_relevant = observed[0] if observed else None

    return {
        "id": ident,
        "tracking_quality": quality,
        "included": True,
        "first_relevant_aoi": first_relevant,
        "first_fixation_ms": {aoi: first.get(aoi) for aoi in order},
        "dwell_ms": dwell,
        "revisits": {aoi: max(0, visits[aoi] - 1) for aoi in order},
        "observed_aoi_order": observed,
        "sequence_match": sequence_match,
        "outcome": trial.get("outcome"),
    }


def analyse(spec: dict[str, Any]) -> dict[str, Any]:
    order, threshold, trials = parse(spec)
    rows = [analyse_trial(trial, order, threshold, i) for i, trial in enumerate(trials)]
    included = [row for row in rows if row["included"]]
    aggregate: dict[str, Any] = {}
    for aoi in order:
        firsts = [row["first_fixation_ms"][aoi] for row in included if row["first_fixation_ms"][aoi] is not None]
        dwells = [row["dwell_ms"][aoi] for row in included]
        aggregate[aoi] = {
            "median_first_fixation_ms": median(firsts),
            "median_dwell_ms": median(dwells),
            "trials_fixating": len(firsts),
        }
    return {
        "status": "WARN" if not included else "PASS",
        "operation": "analyse",
        "task": spec.get("task"),
        "intended_aoi_order": order,
        "min_tracking_quality": threshold,
        "included_trials": len(included),
        "excluded_trials": len(rows) - len(included),
        "sequence_match_rate": (sum(bool(row["sequence_match"]) for row in included) / len(included)) if included else None,
        "aggregate": aggregate,
        "trials": rows,
        "limitations": [
            "AOI assignment and fixation detection must come from the actual eye-tracking workflow.",
            "Overt gaze is not identical to covert attention, comprehension, agreement, or emotion.",
            "Interpret gaze alongside task and comprehension outcomes rather than as a standalone quality score."
        ]
    }

def self_test() -> dict[str, Any]:
    fixture = {
        "task": "find primary then supporting detail",
        "intended_aoi_order": ["primary", "detail"],
        "min_tracking_quality": 0.8,
        "trials": [
            {"id": "good", "tracking_quality": 0.95, "fixations": [
                {"aoi": "primary", "start_ms": 120, "duration_ms": 210},
                {"aoi": "detail", "start_ms": 410, "duration_ms": 180},
                {"aoi": "primary", "start_ms": 680, "duration_ms": 90}
            ], "outcome": {"task_success": True}},
            {"id": "bad-quality", "tracking_quality": 0.5, "fixations": [
                {"aoi": "detail", "start_ms": 50, "duration_ms": 100}
            ]}
        ]
    }
    result = analyse(fixture)
    checks = {
        "quality_gate": result["included_trials"] == 1 and result["excluded_trials"] == 1,
        "order": result["trials"][0]["sequence_match"] is True,
        "first_fixation": result["aggregate"]["primary"]["median_first_fixation_ms"] == 120,
        "revisit": result["trials"][0]["revisits"]["primary"] == 1,
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def emit(payload: dict[str, Any], output: Path | None) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    print(text, end="")

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", type=Path, help="JSON gaze-review input")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            payload = self_test()
        elif args.input is not None:
            payload = analyse(load(args.input))
        else:
            parser.error("provide INPUT or --self-test")
        emit(payload, args.output)
        return 1 if payload["status"] == "FAIL" else 0
    except GazeError as exc:
        emit({"status": "FAIL", "operation": "analyse", "error": str(exc)}, None)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())