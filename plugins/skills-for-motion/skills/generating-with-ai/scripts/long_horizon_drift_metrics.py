#!/usr/bin/env python3
"""Measure labelled static, dynamic and camera tracks over a generated time horizon."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROLES = {"static", "dynamic", "camera"}


def vector(value, label):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{label} must be a non-empty numeric vector")
    out = []
    for i, item in enumerate(value):
        if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(float(item)):
            raise ValueError(f"{label}[{i}] must be finite numeric")
        out.append(float(item))
    return out


def distance(a, b):
    if len(a) != len(b):
        raise ValueError("track vector dimensions must match")
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def analyse(spec: dict) -> dict:
    tracks = spec.get("tracks") if isinstance(spec, dict) else None
    if not isinstance(tracks, list) or not tracks:
        raise ValueError("tracks must be a non-empty array")
    rows, findings, seen = [], [], set()
    for index, track in enumerate(tracks):
        if not isinstance(track, dict):
            raise ValueError(f"tracks[{index}] must be an object")
        ident = str(track.get("id", ""))
        role = track.get("role")
        if not ident or ident in seen or role not in ROLES:
            raise ValueError(f"tracks[{index}] requires unique id and role static/dynamic/camera")
        seen.add(ident)
        samples = track.get("samples")
        if not isinstance(samples, list) or len(samples) < 2:
            raise ValueError(f"{ident}.samples must contain at least two samples")
        visible = []
        previous_t = None
        dims = None
        break_next = True
        for sample_index, sample in enumerate(samples):
            if not isinstance(sample, dict):
                raise ValueError(f"{ident}.samples[{sample_index}] must be an object")
            t = sample.get("t")
            if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(float(t)):
                raise ValueError(f"{ident}.samples[{sample_index}].t must be finite numeric")
            t = float(t)
            if previous_t is not None and t <= previous_t:
                raise ValueError(f"{ident} sample times must be strictly increasing")
            previous_t = t
            if sample.get("visible", True) is False:
                break_next = True
                continue
            pos = vector(sample.get("position"), f"{ident}.samples[{sample_index}].position")
            if dims is None:
                dims = len(pos)
            elif len(pos) != dims:
                raise ValueError(f"{ident} position dimensions must match")
            visible.append({"t": t, "position": pos, "break_before": break_next})
            break_next = False
        if len(visible) < 2:
            findings.append({"level": "WARN", "code": "insufficient-visible-samples", "id": ident})
            rows.append({"id": ident, "role": role, "visible_samples": len(visible),
                         "path_length": None, "max_from_first": None})
            continue
        path_length = sum(distance(a["position"], b["position"])
                          for a, b in zip(visible, visible[1:]) if not b["break_before"])
        max_from_first = max(distance(visible[0]["position"], row["position"]) for row in visible)
        result = {"id": ident, "role": role, "visible_samples": len(visible),
                  "first_t": visible[0]["t"], "last_t": visible[-1]["t"],
                  "path_length": path_length, "max_from_first": max_from_first}
        max_drift = track.get("max_drift")
        if max_drift is not None:
            if isinstance(max_drift, bool) or not isinstance(max_drift, (int, float)) or max_drift < 0:
                raise ValueError(f"{ident}.max_drift must be >= 0")
            result["max_drift"] = float(max_drift)
            if max_from_first > float(max_drift):
                findings.append({"level": "WARN", "code": "drift-limit", "id": ident,
                                 "value": max_from_first, "limit": float(max_drift)})
        min_path = track.get("min_path")
        if min_path is not None:
            if isinstance(min_path, bool) or not isinstance(min_path, (int, float)) or min_path < 0:
                raise ValueError(f"{ident}.min_path must be >= 0")
            result["min_path"] = float(min_path)
            if path_length < float(min_path):
                findings.append({"level": "WARN", "code": "insufficient-intended-motion", "id": ident,
                                 "value": path_length, "limit": float(min_path)})
        rows.append(result)
    return {"status": "WARN" if findings else "PASS", "operation": "long-horizon-drift-metrics",
            "tracks": rows, "findings": findings,
            "interpretation": "Static, dynamic and camera tracks are reported separately; role-specific thresholds come from the authored shot."}

def self_test() -> dict:
    result = analyse({"tracks": [
        {"id": "bg", "role": "static", "max_drift": 0.2, "samples": [
            {"t": 0, "position": [0, 0, 0]}, {"t": 1, "position": [0.1, 0, 0]}]},
        {"id": "actor", "role": "dynamic", "min_path": 1.0, "samples": [
            {"t": 0, "position": [0, 0, 0]}, {"t": 1, "position": [2, 0, 0]}]},
        {"id": "camera", "role": "camera", "samples": [
            {"t": 0, "position": [0, 0, 5]}, {"t": 1, "position": [1, 0, 5]}]}]})
    checks = {"status": result["status"] == "PASS",
              "roles": {row["role"] for row in result["tracks"]} == ROLES,
              "three_dimensions": result["tracks"][1]["path_length"] == 2.0}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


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
        print(json.dumps({"status": "FAIL", "operation": "long-horizon-drift-metrics", "error": str(exc)},
                         indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
