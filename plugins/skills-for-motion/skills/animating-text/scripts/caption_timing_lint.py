#!/usr/bin/env python3
"""Inspect caption intervals, authored exposure limits, gaps and concurrency."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

TOOL = "caption_timing_lint"


def load_json(path: str) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"input does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise ValueError("input root must be an object")
    return value


def number(value: Any, label: str) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out

def optional_nonnegative(spec: dict[str, Any], key: str) -> float | None:
    if spec.get(key) is None:
        return None
    value = number(spec[key], key)
    if value < 0:
        raise ValueError(f"{key} must be non-negative")
    return value


def status(findings: list[dict[str, Any]]) -> str:
    levels = {row["level"] for row in findings}
    return "FAIL" if "FAIL" in levels else ("WARN" if "WARN" in levels else "PASS")


def add(findings: list[dict[str, Any]], level: str, code: str, message: str, **context: Any) -> None:
    row: dict[str, Any] = {"level": level, "code": code, "message": message}
    if context:
        row["context"] = context
    findings.append(row)


def analyze(spec: dict[str, Any]) -> dict[str, Any]:
    raw = spec.get("captions")
    if not isinstance(raw, list) or not raw:
        raise ValueError("captions must be a non-empty array")
    min_exposure = optional_nonnegative(spec, "min_exposure")
    max_exposure = optional_nonnegative(spec, "max_exposure")
    min_gap = optional_nonnegative(spec, "min_gap")
    if min_exposure is not None and max_exposure is not None and min_exposure > max_exposure:
        raise ValueError("min_exposure must not exceed max_exposure")
    findings: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"captions[{i}] must be an object")
        start = number(item.get("start"), f"captions[{i}].start")
        end = number(item.get("end"), f"captions[{i}].end")
        duration = end - start
        ident = str(item.get("id", i))
        if duration <= 0:
            add(findings, "FAIL", "nonpositive-duration", f"caption {ident} must end after it starts")
        if min_exposure is not None and duration < min_exposure:
            add(findings, "WARN", "below-min-exposure", f"caption {ident} is shorter than the caller-authored minimum", duration=duration, minimum=min_exposure)
        if max_exposure is not None and duration > max_exposure:
            add(findings, "WARN", "above-max-exposure", f"caption {ident} is longer than the caller-authored maximum", duration=duration, maximum=max_exposure)
        items.append({
            "id": ident, "start": start, "end": end, "duration": duration,
            "purpose": str(item.get("purpose", "")), "group": str(item.get("group", "")),
        })

    items.sort(key=lambda row: (row["start"], row["end"], row["id"]))
    points = sorted({row["start"] for row in items} | {row["end"] for row in items})
    spans: list[dict[str, Any]] = []
    peak = 0
    for left, right in zip(points, points[1:]):
        middle = (left + right) / 2
        active = [row["id"] for row in items if row["start"] <= middle < row["end"]]
        peak = max(peak, len(active))
        if active:
            spans.append({"start": left, "end": right, "active": active, "count": len(active)})

    gaps: list[dict[str, Any]] = []
    overlaps: list[dict[str, Any]] = []
    for left, right in zip(items, items[1:]):
        delta = right["start"] - left["end"]
        if delta > 0:
            gaps.append({"after": left["id"], "before": right["id"], "duration": delta})
            if min_gap is not None and delta < min_gap:
                add(findings, "WARN", "below-min-gap", "gap is shorter than the caller-authored minimum", after=left["id"], before=right["id"], duration=delta, minimum=min_gap)
        elif delta < 0:
            overlaps.append({"a": left["id"], "b": right["id"], "duration": -delta})

    limit = spec.get("max_concurrency")
    if limit is not None:
        numeric_limit = number(limit, "max_concurrency")
        if isinstance(limit, bool) or numeric_limit < 1 or not numeric_limit.is_integer():
            raise ValueError("max_concurrency must be an integer >= 1")
        limit = int(numeric_limit)
        if peak > limit:
            add(findings, "WARN", "concurrency-budget", "peak concurrency exceeds caller-authored budget", peak=peak, limit=limit)
    if any(not row["purpose"] for row in items):
        add(findings, "WARN", "missing-purpose", "one or more captions has no recorded purpose")
    return {
        "tool": TOOL,
        "status": status(findings),
        "items": items,
        "peak_concurrency": peak,
        "spans": spans,
        "gaps": gaps,
        "overlaps": overlaps,
        "thresholds": {"min_exposure": min_exposure, "max_exposure": max_exposure, "min_gap": min_gap, "max_concurrency": limit},
        "findings": findings,
        "interpretation_boundary": "Intervals and caller-authored thresholds are mechanical evidence. Caption readability and channel competition require contextual review.",
    }


def self_test() -> dict[str, Any]:
    report = analyze({
        "captions": [
            {"id": "a", "start": 0.0, "end": 0.4, "purpose": "dialogue"},
            {"id": "b", "start": 0.3, "end": 1.1, "purpose": "dialogue"},
            {"id": "c", "start": 1.15, "end": 2.7, "purpose": "dialogue"},
        ],
        "min_exposure": 0.5, "max_exposure": 1.2, "min_gap": 0.1, "max_concurrency": 1,
    })
    codes = {row["code"] for row in report["findings"]}
    checks = {"short": "below-min-exposure" in codes, "long": "above-max-exposure" in codes, "gap": "below-min-gap" in codes, "concurrency": "concurrency-budget" in codes}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks}

def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect caption intervals, authored exposure limits, gaps and concurrency.")
    parser.add_argument("spec", nargs="?", help="JSON timing specification")
    parser.add_argument("--output", help="optional JSON result path")
    parser.add_argument("--force", action="store_true", help="replace an existing output path")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        report = self_test() if args.self_test else analyze(load_json(args.spec)) if args.spec else None
        if report is None:
            parser.error("spec is required unless --self-test is used")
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