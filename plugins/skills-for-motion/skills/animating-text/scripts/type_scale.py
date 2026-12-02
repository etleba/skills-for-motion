#!/usr/bin/env python3
"""Generate an inspectable typographic scale as a starting ladder, not a design verdict."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

TOOL = "type_scale"


def positive(value: float, label: str) -> float:
    value = float(value)
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{label} must be a positive finite number")
    return value


def round_increment(value: float, increment: float | None) -> float:
    if increment is None:
        return value
    increment = positive(increment, "round_to")
    return round(value / increment) * increment


def build_scale(base: float, ratio: float, down: int, up: int, round_to: float | None, roles: list[str]) -> dict[str, Any]:
    base = positive(base, "base")
    ratio = positive(ratio, "ratio")
    if ratio <= 1:
        raise ValueError("ratio must be greater than 1")
    if down < 0 or up < 0:
        raise ValueError("steps-down and steps-up must be non-negative")
    exponents = list(range(-down, up + 1))
    if roles and len(roles) != len(exponents):
        raise ValueError(
            f"roles count ({len(roles)}) must equal generated values ({len(exponents)})"
        )
    rows = []
    for index, exponent in enumerate(exponents):
        try:
            raw = base * (ratio ** exponent)
        except OverflowError as exc:
            raise ValueError("generated size overflow; reduce ratio or step range") from exc
        if not math.isfinite(raw) or raw <= 0:
            raise ValueError("generated size must remain positive and finite")
        rounded = round_increment(raw, round_to)
        if rounded <= 0:
            raise ValueError("rounding produced a non-positive candidate size; use a smaller --round-to")
        rows.append({
            "step": exponent,
            "role": roles[index] if roles else None,
            "raw_size": round(raw, 6),
            "candidate_size": round(rounded, 6),
            "relative_to_base": round(raw / base, 6),
        })
    return {
        "tool": TOOL,
        "status": "PASS",
        "base": base,
        "ratio": ratio,
        "round_to": round_to,
        "values": rows,
        "interpretation_boundary": (
            "This is a geometric candidate ladder. Choose role sizes from it against the actual "
            "typeface, copy, format, viewing condition and hierarchy."
        ),
    }


def parse_roles(value: str | None) -> list[str]:
    if not value:
        return []
    roles = [item.strip() for item in value.split(",")]
    if not all(roles):
        raise ValueError("roles must be comma-separated non-empty names")
    if len(set(roles)) != len(roles):
        raise ValueError("roles must be unique")
    return roles


def emit(obj: dict[str, Any], output: str | None, force: bool = False) -> None:
    payload = json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if output:
        p = Path(output).expanduser().resolve()
        if p.exists() and not force:
            raise ValueError(f"output exists; pass --force to replace it: {p}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)


def self_test() -> dict[str, Any]:
    report = build_scale(16, 1.25, 1, 2, 0.5, ["caption", "body", "title", "display"])
    expected = [13.0, 16.0, 20.0, 25.0]
    checks = {
        "values": [row["candidate_size"] for row in report["values"]] == expected,
        "base_step": report["values"][1]["step"] == 0,
        "roles": report["values"][-1]["role"] == "display",
    }
    return {"tool": TOOL, "status": "PASS" if all(checks.values()) else "FAIL", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=float, default=16.0, help="base size in caller-defined units")
    parser.add_argument("--ratio", type=float, default=1.2, help="geometric ratio, greater than 1")
    parser.add_argument("--steps-down", type=int, default=1, help="steps below the base")
    parser.add_argument("--steps-up", type=int, default=4, help="steps above the base")
    parser.add_argument("--round-to", type=float, help="optional size increment for candidate rounding")
    parser.add_argument("--roles", help="comma-separated role names from smallest to largest; count must match values")
    parser.add_argument("--output", help="optional path for the JSON report")
    parser.add_argument("--force", action="store_true", help="replace an existing output path")
    parser.add_argument("--self-test", action="store_true", help="run deterministic fixtures")
    args = parser.parse_args()
    try:
        report = self_test() if args.self_test else build_scale(
            args.base,
            args.ratio,
            args.steps_down,
            args.steps_up,
            args.round_to,
            parse_roles(args.roles),
        )
        emit(report, args.output, args.force)
        return 0 if report.get("status") == "PASS" else 1
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
