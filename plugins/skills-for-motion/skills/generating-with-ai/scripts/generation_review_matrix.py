#!/usr/bin/env python3
"""Hard-gate and Pareto-compare generated candidates using caller-authored criteria."""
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


def parse_spec(spec: dict) -> tuple[list[dict], list[dict]]:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    criteria = spec.get("criteria")
    candidates = spec.get("candidates")
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("criteria must be a non-empty array")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("candidates must be a non-empty array")
    seen = set()
    parsed = []
    for i, row in enumerate(criteria):
        if not isinstance(row, dict):
            raise ValueError(f"criteria[{i}] must be an object")
        ident = str(row.get("id", ""))
        if not ident or ident in seen:
            raise ValueError(f"criteria[{i}].id must be unique and non-empty")
        seen.add(ident)
        direction = row.get("direction", "max")
        if direction not in {"max", "min"}:
            raise ValueError(f"{ident}.direction must be max or min")
        weight = number(row.get("weight", 1.0), f"{ident}.weight")
        if weight < 0:
            raise ValueError(f"{ident}.weight must be >= 0")
        hard_min = None if row.get("hard_min") is None else number(row["hard_min"], f"{ident}.hard_min")
        hard_max = None if row.get("hard_max") is None else number(row["hard_max"], f"{ident}.hard_max")
        if hard_min is not None and hard_max is not None and hard_min > hard_max:
            raise ValueError(f"{ident}: hard_min must be <= hard_max")
        parsed.append({"id": ident, "direction": direction, "weight": weight,
                       "hard_min": hard_min, "hard_max": hard_max})
    return parsed, candidates

def analyse(spec: dict) -> dict:
    criteria, raw_candidates = parse_spec(spec)
    seen = set()
    candidates = []
    for i, raw in enumerate(raw_candidates):
        if not isinstance(raw, dict):
            raise ValueError(f"candidates[{i}] must be an object")
        ident = str(raw.get("id", ""))
        if not ident or ident in seen:
            raise ValueError(f"candidates[{i}].id must be unique and non-empty")
        seen.add(ident)
        scores = raw.get("scores")
        if not isinstance(scores, dict):
            raise ValueError(f"{ident}.scores must be an object")
        parsed_scores = {}
        failures = []
        for criterion in criteria:
            cid = criterion["id"]
            if cid not in scores:
                raise ValueError(f"{ident}.scores missing criterion {cid}")
            value = number(scores[cid], f"{ident}.{cid}")
            parsed_scores[cid] = value
            if criterion["hard_min"] is not None and value < criterion["hard_min"]:
                failures.append({"criterion": cid, "code": "below-hard-min", "value": value,
                                 "limit": criterion["hard_min"]})
            if criterion["hard_max"] is not None and value > criterion["hard_max"]:
                failures.append({"criterion": cid, "code": "above-hard-max", "value": value,
                                 "limit": criterion["hard_max"]})
        candidates.append({"id": ident, "scores": parsed_scores, "hard_gate_failures": failures})
    feasible = [row for row in candidates if not row["hard_gate_failures"]]

    def dominates(left: dict, right: dict) -> bool:
        no_worse = True
        strictly = False
        for criterion in criteria:
            cid = criterion["id"]
            a, b = left["scores"][cid], right["scores"][cid]
            if criterion["direction"] == "max":
                no_worse &= a >= b
                strictly |= a > b
            else:
                no_worse &= a <= b
                strictly |= a < b
        return bool(no_worse and strictly)

    pareto_ids = []
    dominated_by = {}
    for candidate in feasible:
        dominators = [other["id"] for other in feasible
                      if other["id"] != candidate["id"] and dominates(other, candidate)]
        dominated_by[candidate["id"]] = dominators
        if not dominators:
            pareto_ids.append(candidate["id"])

    ranges = {}
    for criterion in criteria:
        cid = criterion["id"]
        values = [row["scores"][cid] for row in feasible]
        ranges[cid] = (min(values), max(values)) if values else (None, None)
    weighted = []
    total_weight = sum(row["weight"] for row in criteria)
    for candidate in feasible:
        contributions = {}
        total = 0.0
        for criterion in criteria:
            cid = criterion["id"]
            low, high = ranges[cid]
            norm = 0.0 if low == high else (candidate["scores"][cid] - low) / (high - low)
            if criterion["direction"] == "min" and low != high:
                norm = 1.0 - norm
            contribution = criterion["weight"] * norm
            contributions[cid] = contribution
            total += contribution
        weighted.append({"id": candidate["id"],
                         "weighted_score": total / total_weight if total_weight else None,
                         "contributions": contributions})
    weighted.sort(key=lambda row: (-(row["weighted_score"] or 0.0), row["id"]))
    return {
        "status": "PASS" if feasible else "FAIL",
        "operation": "generation-review-matrix",
        "criteria": criteria,
        "candidates": candidates,
        "feasible_ids": [row["id"] for row in feasible],
        "pareto_ids": pareto_ids,
        "dominated_by": dominated_by,
        "weighted_ranking": weighted,
        "interpretation": "Hard gates are non-compensable. Pareto and weighted views compare caller-authored criteria; neither establishes aesthetic truth."
    }

def self_test() -> dict:
    result = analyse({"criteria": [
        {"id": "text", "direction": "max", "hard_min": 1},
        {"id": "drift", "direction": "min", "weight": 2},
        {"id": "appeal", "direction": "max", "weight": 1}],
        "candidates": [
            {"id": "a", "scores": {"text": 1, "drift": 2, "appeal": 6}},
            {"id": "b", "scores": {"text": 1, "drift": 4, "appeal": 5}},
            {"id": "c", "scores": {"text": 0, "drift": 1, "appeal": 9}},
            {"id": "d", "scores": {"text": 1, "drift": 1, "appeal": 4}}]})
    checks = {
        "hard_gate": result["feasible_ids"] == ["a", "b", "d"],
        "dominated_removed": "b" not in result["pareto_ids"],
        "tradeoff_retained": set(result["pareto_ids"]) == {"a", "d"},
        "weighted_advisory": len(result["weighted_ranking"]) == 3,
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
            result = analyse(json.loads(Path(args.input).read_text(encoding="utf-8")))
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
        print(json.dumps({"status": "FAIL", "operation": "generation-review-matrix",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
