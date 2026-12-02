#!/usr/bin/env python3
"""Compile an authored temporal-type event plan without inventing reading rates."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from _schema_check import require_valid


def number(value: Any, label: str) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def load_json(path: str) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"input does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise ValueError("input root must be an object")
    require_valid(value, "temporal-type-plan.schema.json")
    return value

def resolve_durations(spec: dict[str, Any], events: list[dict[str, Any]]) -> list[float]:
    durations: list[float | None] = []
    explicit_total = 0.0
    missing: list[int] = []
    for i, event in enumerate(events):
        if event.get("duration_ms") is None:
            durations.append(None)
            missing.append(i)
        else:
            value = number(event["duration_ms"], f"events[{i}].duration_ms")
            if value <= 0:
                raise ValueError(f"events[{i}].duration_ms must be positive")
            durations.append(value)
            explicit_total += value

    if missing:
        if spec.get("duration_budget_ms") is None:
            raise ValueError("duration_budget_ms is required when an event omits duration_ms")
        budget = number(spec["duration_budget_ms"], "duration_budget_ms")
        remainder = budget - explicit_total
        if remainder <= 0:
            raise ValueError("duration_budget_ms must exceed the sum of explicit durations")
        weights = []
        for i in missing:
            weight = number(events[i].get("weight", 1.0), f"events[{i}].weight")
            if weight <= 0:
                raise ValueError(f"events[{i}].weight must be positive")
            weights.append(weight)
        total_weight = sum(weights)
        for i, weight in zip(missing, weights):
            durations[i] = remainder * weight / total_weight
    return [float(value) for value in durations]

def compile_plan(spec: dict[str, Any]) -> dict[str, Any]:
    raw = spec.get("events", spec.get("words"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("events must be a non-empty array")
    events: list[dict[str, Any]] = []
    for i, value in enumerate(raw):
        if not isinstance(value, dict):
            raise ValueError(f"events[{i}] must be an object")
        events.append(value)

    durations = resolve_durations(spec, events)
    start_ms = number(spec.get("start_ms", 0.0), "start_ms")
    beat_ms = None if spec.get("beat_ms") is None else number(spec["beat_ms"], "beat_ms")
    if beat_ms is not None and beat_ms <= 0:
        raise ValueError("beat_ms must be positive")
    beat_origin = number(spec.get("beat_origin_ms", 0.0), "beat_origin_ms")

    cursor = start_ms
    rows: list[dict[str, Any]] = []
    for i, (event, duration) in enumerate(zip(events, durations)):
        if event.get("anchor_ms") is not None:
            cursor = max(cursor, number(event["anchor_ms"], f"events[{i}].anchor_ms"))
        if beat_ms is not None and event.get("snap_to_beat", False):
            steps = math.ceil((cursor - beat_origin - 1e-9) / beat_ms)
            cursor = beat_origin + max(0, steps) * beat_ms
        overlap = number(event.get("overlap", 0.0), f"events[{i}].overlap")
        if overlap < 0 or overlap > 0.8:
            raise ValueError(f"events[{i}].overlap must be between 0 and 0.8")
        start = cursor
        end = start + duration
        rows.append({
            "index": i,
            "id": str(event.get("id", i)),
            "text": str(event.get("text", "")),
            "start_ms": round(start, 3),
            "end_ms": round(end, 3),
            "duration_ms": round(duration, 3),
            "lane": str(event.get("lane", "default")),
            "timing_source": str(event.get("timing_source", "authored")),
        })
        cursor = end - duration * overlap

    collisions: list[dict[str, Any]] = []
    lanes: dict[str, dict[str, Any]] = {}
    for row in rows:
        previous = lanes.get(row["lane"])
        if previous is not None and row["start_ms"] < previous["end_ms"]:
            collisions.append({
                "lane": row["lane"], "a": previous["id"], "b": row["id"],
                "overlap_ms": round(previous["end_ms"] - row["start_ms"], 3),
            })
        lanes[row["lane"]] = row

    finish = max((row["end_ms"] for row in rows), default=start_ms)
    return {"tool": "temporal_type_optimizer", "status": "WARN" if collisions else "PASS", "start_ms": start_ms,
            "duration_ms": round(finish - start_ms, 3), "events": rows, "collisions": collisions,
            "interpretation_boundary": "This compiles authored timing constraints. It does not infer reading speed, linguistic emphasis or perceptual adequacy."}

def self_test() -> dict[str, Any]:
    explicit = compile_plan({"events": [
        {"id": "a", "text": "MOVE", "duration_ms": 300},
        {"id": "b", "text": "WITH", "duration_ms": 450, "overlap": 0.25},
        {"id": "c", "text": "ME", "duration_ms": 250},
    ]})
    allocated = compile_plan({"duration_budget_ms": 900, "events": [
        {"id": "a", "text": "one", "weight": 1},
        {"id": "b", "text": "two", "weight": 2},
    ]})
    snapped = compile_plan({"start_ms": 105, "beat_ms": 100, "events": [{"id": "a", "duration_ms": 100, "snap_to_beat": True}]})
    checks = {
        "explicit": explicit["events"][1]["duration_ms"] == 450,
        "allocation": allocated["events"][1]["duration_ms"] == 600,
        "forward_snap": snapped["events"][0]["start_ms"] == 200,
        "boundary": "does not infer reading speed" in explicit["interpretation_boundary"],
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile authored temporal-type event durations, anchors, overlaps, lanes and optional beat snapping.")
    parser.add_argument("input", nargs="?", help="JSON plan")
    parser.add_argument("--output", help="optional JSON result path")
    parser.add_argument("--force", action="store_true", help="replace an existing output path")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        report = self_test() if args.self_test else compile_plan(load_json(args.input)) if args.input else None
        if report is None:
            parser.error("input is required unless --self-test is used")
        payload = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        if args.output:
            target = Path(args.output).expanduser().resolve()
            if target.exists() and not args.force:
                raise ValueError(f"output exists; pass --force to replace it: {target}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(payload, encoding="utf-8")
        else:
            sys.stdout.write(payload)
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())