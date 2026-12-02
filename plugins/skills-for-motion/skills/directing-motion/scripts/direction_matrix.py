#!/usr/bin/env python3
"""Compare art-direction alternatives without turning a score into creative authority.

Hard constraints are applied first, Pareto dominance is reported on feasible
alternatives, and weighted comparison uses declared value anchors when available.
Sensitivity checks expose conclusions that depend on preferences or the option set.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any
from _schema_check import require_valid

OPS = {
    "<=": lambda x, y: x <= y,
    "<": lambda x, y: x < y,
    ">=": lambda x, y: x >= y,
    ">": lambda x, y: x > y,
    "==": lambda x, y: x == y,
}

class MatrixError(ValueError):
    pass


def finite_number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MatrixError(f"{where} must be numeric")
    value = float(value)
    if not math.isfinite(value):
        raise MatrixError(f"{where} must be finite")
    return value


def load_spec(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MatrixError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise MatrixError("top-level JSON must be an object")
    return value


def write_result(payload: dict[str, Any], output: Path | None) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    print(text, end="")


def parse_spec(data: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    criteria = data.get("criteria")
    directions = data.get("directions", data.get("alternatives"))
    constraints = data.get("hard_constraints", [])
    sensitivity = data.get("sensitivity", {})
    if not isinstance(criteria, list) or not criteria:
        raise MatrixError("criteria must be a non-empty array")
    if not isinstance(directions, list) or not directions:
        raise MatrixError("directions must be a non-empty array")
    if not isinstance(constraints, list):
        raise MatrixError("hard_constraints must be an array")
    if not isinstance(sensitivity, dict):
        raise MatrixError("sensitivity must be an object")

    seen: set[str] = set()
    for i, criterion in enumerate(criteria):
        if not isinstance(criterion, dict):
            raise MatrixError(f"criteria[{i}] must be an object")
        cid = criterion.get("id")
        if not isinstance(cid, str) or not cid:
            raise MatrixError(f"criteria[{i}].id must be a non-empty string")
        if cid in seen:
            raise MatrixError(f"duplicate criterion id: {cid}")
        seen.add(cid)
        if criterion.get("direction") not in {"max", "min"}:
            raise MatrixError(f"criterion {cid}: direction must be max or min")
        epsilon = finite_number(criterion.get("epsilon", 0), f"criterion {cid}.epsilon")
        if epsilon < 0:
            raise MatrixError(f"criterion {cid}.epsilon must be >= 0")
        criterion["epsilon"] = epsilon
        if "weight" in criterion and "swing" in criterion:
            raise MatrixError(f"criterion {cid}: provide weight or swing, not both")
        for key in ("weight", "swing"):
            if key in criterion:
                value = finite_number(criterion[key], f"criterion {cid}.{key}")
                if value < 0:
                    raise MatrixError(f"criterion {cid}.{key} must be >= 0")
                criterion[key] = value
        scale = criterion.get("value_scale")
        if scale is not None:
            if not isinstance(scale, dict):
                raise MatrixError(f"criterion {cid}.value_scale must be an object")
            worst = finite_number(scale.get("worst"), f"criterion {cid}.value_scale.worst")
            best = finite_number(scale.get("best"), f"criterion {cid}.value_scale.best")
            if worst == best:
                raise MatrixError(f"criterion {cid}: value_scale worst and best must differ")
            direction = criterion["direction"]
            if direction == "max" and best < worst:
                raise MatrixError(f"criterion {cid}: max criterion requires best > worst")
            if direction == "min" and best > worst:
                raise MatrixError(f"criterion {cid}: min criterion requires best < worst")
            criterion["value_scale"] = {
                "worst": worst,
                "best": best,
                "clamp": bool(scale.get("clamp", True)),
            }

    direction_ids: set[str] = set()
    criterion_ids = [c["id"] for c in criteria]
    for i, row in enumerate(directions):
        if not isinstance(row, dict):
            raise MatrixError(f"directions[{i}] must be an object")
        did = row.get("id")
        if not isinstance(did, str) or not did:
            raise MatrixError(f"directions[{i}].id must be a non-empty string")
        if did in direction_ids:
            raise MatrixError(f"duplicate direction id: {did}")
        direction_ids.add(did)
        scores = row.get("scores")
        if not isinstance(scores, dict):
            raise MatrixError(f"direction {did}.scores must be an object")
        missing = [cid for cid in criterion_ids if cid not in scores]
        extra = sorted(set(scores) - set(criterion_ids))
        if missing or extra:
            raise MatrixError(f"direction {did}: score keys mismatch; missing={missing}, extra={extra}")
        row["scores"] = {cid: finite_number(scores[cid], f"direction {did}.scores.{cid}") for cid in criterion_ids}

    constraint_ids: set[str] = set()
    for i, rule in enumerate(constraints):
        if not isinstance(rule, dict):
            raise MatrixError(f"hard_constraints[{i}] must be an object")
        rid = rule.get("id", f"constraint-{i+1}")
        if not isinstance(rid, str) or not rid or rid in constraint_ids:
            raise MatrixError(f"hard_constraints[{i}].id must be unique and non-empty")
        constraint_ids.add(rid)
        if rule.get("criterion") not in criterion_ids:
            raise MatrixError(f"constraint {rid}: unknown criterion {rule.get('criterion')!r}")
        if rule.get("op") not in OPS:
            raise MatrixError(f"constraint {rid}: op must be one of {sorted(OPS)}")
        rule["id"] = rid
        rule["value"] = finite_number(rule.get("value"), f"constraint {rid}.value")
    return criteria, directions, constraints, sensitivity


def normalised_weights(criteria: list[dict[str, Any]]) -> tuple[dict[str, float], str]:
    has_swing = ["swing" in c for c in criteria]
    has_weight = ["weight" in c for c in criteria]
    if any(has_swing):
        if not all(has_swing):
            raise MatrixError("when swing weighting is used, every criterion requires swing")
        raw = {c["id"]: c["swing"] for c in criteria}
        source = "swing-range"
    elif any(has_weight):
        if not all(has_weight):
            raise MatrixError("when direct weights are used, every criterion requires weight")
        raw = {c["id"]: c["weight"] for c in criteria}
        source = "direct"
    else:
        raw = {c["id"]: 1.0 for c in criteria}
        source = "equal"
    total = sum(raw.values())
    if total <= 0:
        raise MatrixError("criterion weights/swing values must sum to more than zero")
    return {cid: value / total for cid, value in raw.items()}, source


def feasible_rows(directions: list[dict[str, Any]], constraints: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    failures: dict[str, list[str]] = {}
    feasible: list[dict[str, Any]] = []
    for row in directions:
        failed = [rule["id"] for rule in constraints if not OPS[rule["op"]](row["scores"][rule["criterion"]], rule["value"])]
        failures[row["id"]] = failed
        if not failed:
            feasible.append(row)
    return feasible, failures


def dominates(a: dict[str, Any], b: dict[str, Any], criteria: list[dict[str, Any]]) -> bool:
    no_worse = True
    better = False
    for criterion in criteria:
        cid = criterion["id"]
        eps = criterion["epsilon"]
        av, bv = a["scores"][cid], b["scores"][cid]
        if criterion["direction"] == "max":
            no_worse = no_worse and av + eps >= bv
            better = better or av > bv + eps
        else:
            no_worse = no_worse and av <= bv + eps
            better = better or av < bv - eps
    return no_worse and better


def pareto(feasible: list[dict[str, Any]], criteria: list[dict[str, Any]]) -> tuple[list[str], dict[str, list[str]]]:
    dominated_by: dict[str, list[str]] = {row["id"]: [] for row in feasible}
    for b in feasible:
        for a in feasible:
            if a is not b and dominates(a, b, criteria):
                dominated_by[b["id"]].append(a["id"])
        dominated_by[b["id"]].sort()
    frontier = sorted(did for did, parents in dominated_by.items() if not parents)
    return frontier, dominated_by


def utility_table(criteria: list[dict[str, Any]], rows: list[dict[str, Any]]) -> tuple[dict[str, dict[str, float]], list[str]]:
    utilities: dict[str, dict[str, float]] = {row["id"]: {} for row in rows}
    warnings: list[str] = []
    for criterion in criteria:
        cid = criterion["id"]
        scale = criterion.get("value_scale")
        if scale is None:
            values = [row["scores"][cid] for row in rows]
            lo, hi = min(values), max(values)
            warnings.append(f"criterion {cid} uses candidate-relative normalisation; add value_scale for stable comparison")
            for row in rows:
                if hi == lo:
                    u = 0.5
                elif criterion["direction"] == "max":
                    u = (row["scores"][cid] - lo) / (hi - lo)
                else:
                    u = (hi - row["scores"][cid]) / (hi - lo)
                utilities[row["id"]][cid] = u
            continue
        worst, best = scale["worst"], scale["best"]
        for row in rows:
            u = (row["scores"][cid] - worst) / (best - worst)
            if scale["clamp"]:
                u = min(1.0, max(0.0, u))
            utilities[row["id"]][cid] = u
    return utilities, warnings


def rank_rows(rows: list[dict[str, Any]], criteria: list[dict[str, Any]], weights: dict[str, float]) -> tuple[list[dict[str, Any]], list[str]]:
    utilities, warnings = utility_table(criteria, rows)
    ranking: list[dict[str, Any]] = []
    for row in rows:
        contributions = {cid: weights[cid] * utilities[row["id"]][cid] for cid in weights}
        ranking.append({
            "id": row["id"],
            "score": sum(contributions.values()),
            "utilities": utilities[row["id"]],
            "contributions": contributions,
        })
    ranking.sort(key=lambda item: (-item["score"], item["id"]))
    for index, row in enumerate(ranking, start=1):
        row["rank"] = index
    return ranking, warnings


def top_cluster(ranking: list[dict[str, Any]], tolerance: float = 1e-12) -> list[str]:
    if not ranking:
        return []
    best = ranking[0]["score"]
    return [row["id"] for row in ranking if abs(row["score"] - best) <= tolerance]


def renormalise(weights: dict[str, float], changed: str, target: float) -> dict[str, float]:
    target = min(1.0, max(0.0, target))
    others = [cid for cid in weights if cid != changed]
    if not others:
        return {changed: 1.0}
    old_other = sum(weights[cid] for cid in others)
    remaining = 1.0 - target
    if old_other <= 0:
        share = remaining / len(others)
        out = {cid: share for cid in others}
    else:
        out = {cid: weights[cid] / old_other * remaining for cid in others}
    out[changed] = target
    return out


def run_sensitivity(criteria: list[dict[str, Any]], feasible: list[dict[str, Any]], weights: dict[str, float], config: dict[str, Any]) -> dict[str, Any]:
    if len(feasible) < 2:
        return {"status": "indeterminate", "reason": "fewer than two feasible alternatives", "runs": []}
    delta = finite_number(config.get("weight_delta", 0.05), "sensitivity.weight_delta")
    if delta < 0 or delta > 1:
        raise MatrixError("sensitivity.weight_delta must be between 0 and 1")
    base_ranking, _ = rank_rows(feasible, criteria, weights)
    base_top = top_cluster(base_ranking)
    runs: list[dict[str, Any]] = []
    for criterion in criteria:
        cid = criterion["id"]
        for sign in (-1, 1):
            test_weights = renormalise(weights, cid, weights[cid] + sign * delta)
            ranking, _ = rank_rows(feasible, criteria, test_weights)
            runs.append({
                "kind": "weight-perturbation",
                "criterion": cid,
                "delta": sign * delta,
                "weights": test_weights,
                "top_cluster": top_cluster(ranking),
            })
    if config.get("omit_each_criterion", True) and len(criteria) > 1:
        for removed in criteria:
            kept = [c for c in criteria if c["id"] != removed["id"]]
            raw = {cid: value for cid, value in weights.items() if cid != removed["id"]}
            total = sum(raw.values())
            test_weights = {cid: value / total for cid, value in raw.items()}
            ranking, _ = rank_rows(feasible, kept, test_weights)
            runs.append({
                "kind": "criterion-omission",
                "criterion": removed["id"],
                "top_cluster": top_cluster(ranking),
            })
    if config.get("omit_each_alternative", True) and len(feasible) > 2:
        for removed in feasible:
            kept_rows = [row for row in feasible if row["id"] != removed["id"]]
            ranking, _ = rank_rows(kept_rows, criteria, weights)
            runs.append({
                "kind": "alternative-omission",
                "alternative": removed["id"],
                "top_cluster": top_cluster(ranking),
            })
    changed = [row for row in runs if row["top_cluster"] != base_top]
    return {
        "status": "sensitive" if changed else "stable",
        "base_top_cluster": base_top,
        "changed_runs": len(changed),
        "runs": runs,
    }


def analyse(data: dict[str, Any], sensitivity_delta: float | None = None) -> dict[str, Any]:
    require_valid(data, "creative-direction-decision.schema.json")
    criteria, directions, constraints, sensitivity = parse_spec(data)
    if sensitivity_delta is not None:
        sensitivity = {**sensitivity, "weight_delta": sensitivity_delta}
    weights, weight_source = normalised_weights(criteria)
    feasible, constraint_failures = feasible_rows(directions, constraints)
    frontier, dominated_by = pareto(feasible, criteria)
    ranking, warnings = rank_rows(feasible, criteria, weights) if feasible else ([], [])
    sensitivity_report = run_sensitivity(criteria, feasible, weights, sensitivity)
    return {
        "status": "FAIL" if not feasible else ("WARN" if warnings else "PASS"),
        "operation": "analyse",
        "interpretation": "advisory comparison only; final creative selection remains a human judgement",
        "weight_source": weight_source,
        "weights": weights,
        "hard_constraints": constraints,
        "constraint_failures": constraint_failures,
        "feasible": [row["id"] for row in feasible],
        "pareto_frontier": frontier,
        "dominated": [
            {"id": did, "dominated_by": parents}
            for did, parents in sorted(dominated_by.items()) if parents
        ],
        "ranking": ranking,
        "sensitivity": sensitivity_report,
        "warnings": warnings,
    }


def self_test() -> dict[str, Any]:
    fixture = {
        "criteria": [
            {"id": "clarity", "direction": "max", "swing": 3, "epsilon": 0.1,
             "value_scale": {"worst": 1, "best": 5}},
            {"id": "cost", "direction": "min", "swing": 1,
             "value_scale": {"worst": 10, "best": 2}},
        ],
        "directions": [
            {"id": "a", "scores": {"clarity": 5, "cost": 4}},
            {"id": "b", "scores": {"clarity": 4, "cost": 6}},
            {"id": "c", "scores": {"clarity": 3, "cost": 11}},
        ],
        "hard_constraints": [{"id": "budget", "criterion": "cost", "op": "<=", "value": 10}],
        "sensitivity": {"weight_delta": 0.1},
    }
    result = analyse(fixture)
    checks = {
        "hard_gate": result["constraint_failures"]["c"] == ["budget"] and "c" not in result["feasible"],
        "pareto": result["pareto_frontier"] == ["a"],
        "swing_weights": abs(result["weights"]["clarity"] - 0.75) < 1e-12,
        "ranking": result["ranking"][0]["id"] == "a",
        "sensitivity_ran": bool(result["sensitivity"]["runs"]),
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("analyse", help="apply hard gates, Pareto filtering, anchored scoring and sensitivity")
    p.add_argument("input", type=Path, help="comparison JSON")
    p.add_argument("--output", type=Path, help="optional path for the same JSON result printed to stdout")
    p.add_argument("--sensitivity-delta", type=float, help="absolute normalised-weight perturbation, e.g. 0.05")
    sub.add_parser("self-test", help="run deterministic built-in fixtures")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        payload = self_test() if args.command == "self-test" else analyse(load_spec(args.input), args.sensitivity_delta)
        write_result(payload, getattr(args, "output", None))
        return 1 if payload["status"] == "FAIL" else 0
    except MatrixError as exc:
        write_result({"status": "FAIL", "operation": getattr(args, "command", None), "error": str(exc)}, None)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
