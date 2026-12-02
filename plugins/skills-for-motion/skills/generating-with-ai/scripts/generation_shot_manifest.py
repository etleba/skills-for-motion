#!/usr/bin/env python3
"""Validate generated-shot ranges, timebase, invariants and optional source files."""
from __future__ import annotations

import argparse
import hashlib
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


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    timebase = spec.get("timebase")
    shots = spec.get("shots")
    if not isinstance(timebase, dict):
        raise ValueError("timebase must be an object")
    unit = timebase.get("unit")
    if unit not in {"frames", "seconds"}:
        raise ValueError("timebase.unit must be frames or seconds")
    frame_rate = timebase.get("frame_rate")
    if unit == "frames":
        frame_rate = number(frame_rate, "timebase.frame_rate")
        if frame_rate <= 0:
            raise ValueError("timebase.frame_rate must be > 0")
    if not isinstance(shots, list) or not shots:
        raise ValueError("shots must be a non-empty array")
    rows = []
    seen = set()
    findings = []
    previous_start = None
    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            raise ValueError(f"shots[{index}] must be an object")
        ident = str(shot.get("id", ""))
        if not ident or ident in seen:
            raise ValueError(f"shots[{index}].id must be unique and non-empty")
        seen.add(ident)
        start = number(shot.get("start"), f"{ident}.start")
        end = number(shot.get("end"), f"{ident}.end")
        if end <= start:
            raise ValueError(f"{ident}: end must be greater than start")
        if unit == "frames" and (not start.is_integer() or not end.is_integer()):
            raise ValueError(f"{ident}: frame ranges require integer start/end")
        if previous_start is not None and start < previous_start:
            findings.append({"level": "WARN", "code": "input-order", "id": ident})
        previous_start = start
        invariants = shot.get("invariants", [])
        if not isinstance(invariants, list) or not all(isinstance(x, str) and x for x in invariants):
            raise ValueError(f"{ident}.invariants must be a string array")
        if not invariants:
            findings.append({"level": "WARN", "code": "no-invariants", "id": ident})
        row = {"id": ident, "start": start, "end": end, "duration": end - start,
               "invariants": invariants, "source_path": shot.get("source_path")}
        source_path = shot.get("source_path")
        if source_path is not None:
            path = Path(source_path)
            if not path.is_file():
                findings.append({"level": "FAIL", "code": "source-missing", "id": ident,
                                 "path": str(path)})
            else:
                row["source_bytes"] = path.stat().st_size
                row["source_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(row)

    ordered = sorted(rows, key=lambda row: (row["start"], row["end"], row["id"]))
    coverage_end = ordered[0]["end"]
    coverage_owner = ordered[0]["id"]
    for row in ordered[1:]:
        if row["start"] > coverage_end:
            findings.append({"level": "WARN", "code": "gap", "left": coverage_owner,
                             "right": row["id"], "amount": row["start"] - coverage_end})
            coverage_end = row["end"]
            coverage_owner = row["id"]
        else:
            if row["start"] < coverage_end:
                findings.append({"level": "WARN", "code": "overlap", "left": coverage_owner,
                                 "right": row["id"], "amount": min(coverage_end, row["end"]) - row["start"]})
            if row["end"] > coverage_end:
                coverage_end = row["end"]
                coverage_owner = row["id"]
    levels = {row["level"] for row in findings}
    status = "FAIL" if "FAIL" in levels else ("WARN" if "WARN" in levels else "PASS")
    return {"status": status, "operation": "generation-shot-manifest",
            "timebase": {"unit": unit, "frame_rate": frame_rate},
            "cut_id": spec.get("cut_id"), "shots": ordered, "findings": findings,
            "interpretation": "Ranges and file hashes are production facts; they do not establish visual or temporal quality."}

def self_test() -> dict:
    result = analyse({"timebase": {"unit": "frames", "frame_rate": 24}, "shots": [
        {"id": "a", "start": 0, "end": 24, "invariants": ["subject"]},
        {"id": "b", "start": 24, "end": 48, "invariants": ["world"]}]})
    checks = {"status": result["status"] == "PASS",
              "ordered": [row["id"] for row in result["shots"]] == ["a", "b"],
              "frame_rate": result["timebase"]["frame_rate"] == 24.0}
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
        result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else None
        if result is None:
            parser.error("input JSON is required unless --self-test is used")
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
        print(json.dumps({"status": "FAIL", "operation": "generation-shot-manifest",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
