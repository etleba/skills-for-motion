#!/usr/bin/env python3
"""Compute bounded variable-axis, approximate Unicode-group, reflow and pace diagnostics."""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import unicodedata
from pathlib import Path
from typing import Any

TOOL = "type_motion_lab"


def finite(value: Any, label: str) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def load(path: str | None) -> dict[str, Any]:
    if path:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    else:
        value = json.load(sys.stdin)
    if not isinstance(value, dict):
        raise ValueError("input root must be an object")
    return value


def approximate_groups(text: str) -> list[str]:
    """Group common combining/ZWJ sequences without claiming UAX #29 conformance."""
    out: list[str] = []
    for ch in text:
        combine = bool(unicodedata.combining(ch)) or ch in ("\ufe0e", "\ufe0f", "\u200d")
        follows_joiner = bool(out and out[-1].endswith("\u200d"))
        if not out or (not combine and not follows_joiner):
            out.append(ch)
        else:
            out[-1] += ch
    return out


def axis_plan(axes: list[dict[str, Any]], keyframes: list[dict[str, Any]]) -> dict[str, Any]:
    amap = {str(axis["tag"]): axis for axis in axes}
    rows = []
    for keyframe in keyframes:
        values = {}
        for tag, raw in keyframe["axes"].items():
            if tag not in amap:
                raise ValueError(f"unknown axis {tag}")
            spec = amap[tag]
            value = finite(raw, f"axis {tag}")
            lo, hi = finite(spec["min"], f"{tag}.min"), finite(spec["max"], f"{tag}.max")
            if hi < lo:
                raise ValueError(f"{tag} range must have min <= max")
            if not lo <= value <= hi:
                raise ValueError(f"{tag}={value} outside {lo}..{hi}")
            values[tag] = {"value": value, "normalized": 0 if hi == lo else (value - lo) / (hi - lo)}
        rows.append({"t": finite(keyframe["t"], "keyframe time"), "axes": values})
    if any(b["t"] <= a["t"] for a, b in zip(rows, rows[1:])):
        raise ValueError("keyframe times must increase")
    return {
        "keyframes": rows,
        "animated_axes": sorted({tag for row in rows for tag in row["axes"]}),
        "interpretation_boundary": (
            "Axis arithmetic uses caller-supplied ranges. Inspect the actual font with font_probe.py "
            "and render intermediates before treating the sequence as typographically valid."
        ),
    }


def reflow(words: list[str], width: float, average_advance: float = 1.0) -> dict[str, Any]:
    width = finite(width, "width")
    average_advance = finite(average_advance, "average_advance")
    if width <= 0 or average_advance <= 0:
        raise ValueError("width and average_advance must be positive")
    lines: list[dict[str, Any]] = []
    current: list[str] = []
    used = 0.0
    for word in words:
        cost = len(approximate_groups(str(word))) * average_advance
        gap = average_advance if current else 0.0
        if current and used + gap + cost > width:
            lines.append({"words": current, "used": used, "pressure": used / width})
            current = []
            used = 0.0
            gap = 0.0
        if cost > width:
            lines.append({"words": [str(word)], "used": cost, "pressure": cost / width, "overflow": True})
            continue
        if current:
            used += gap
        current.append(str(word))
        used += cost
    if current:
        lines.append({"words": current, "used": used, "pressure": used / width})
    return {
        "lines": lines,
        "max_pressure": max((line["pressure"] for line in lines), default=0.0),
        "interpretation_boundary": (
            "Reflow uses a caller-supplied average advance and approximate groups. It is a pressure "
            "estimate, not shaped font layout."
        ),
    }


def pace(cues: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for cue in cues:
        start = finite(cue["start"], "cue start")
        end = finite(cue["end"], "cue end")
        duration = end - start
        if duration <= 0:
            raise ValueError("each cue must have end > start")
        count = len(approximate_groups(str(cue["text"])))
        rows.append({
            "text": str(cue["text"]),
            "duration": duration,
            "approximate_groups": count,
            "groups_per_second": count / duration,
        })
    values = [row["groups_per_second"] for row in rows]
    return {
        "cues": rows,
        "mean_groups_per_second": statistics.fmean(values) if values else 0.0,
        "interpretation_boundary": (
            "Group rate is descriptive. It is not a universal reading-speed limit and does not "
            "replace shaped-script or human reading tests."
        ),
    }


def self_test() -> dict[str, Any]:
    checks = {
        "combining": approximate_groups("a\u0301b") == ["a\u0301", "b"],
        "zwj": approximate_groups("👩\u200d🚀") == ["👩\u200d🚀"],
        "axis": axis_plan(
            [{"tag": "wght", "min": 100, "max": 900}],
            [{"t": 0, "axes": {"wght": 100}}, {"t": 1, "axes": {"wght": 900}}],
        )["animated_axes"] == ["wght"],
        "overflow": bool(reflow(["oversized"], 2)["lines"][0].get("overflow")),
    }
    return {"tool": TOOL, "status": "PASS" if all(checks.values()) else "FAIL", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["axis", "clusters", "reflow", "pace"], default="pace")
    parser.add_argument("--input", help="JSON input path; stdin when omitted for data modes")
    parser.add_argument("--text", help="text for clusters mode")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        elif args.mode == "clusters":
            groups = approximate_groups(args.text or "")
            result = {
                "tool": TOOL,
                "status": "PASS",
                "clusters": groups,
                "approximate_clusters": groups,
                "interpretation_boundary": (
                    "These are common combining/ZWJ groups, not a complete Unicode grapheme or shaping implementation."
                ),
            }
        else:
            data = load(args.input)
            if args.mode == "axis":
                payload = axis_plan(data["axes"], data["keyframes"])
            elif args.mode == "reflow":
                payload = reflow(data["words"], float(data["width"]), float(data.get("average_advance", 1)))
            else:
                payload = pace(data["cues"])
            result = {"tool": TOOL, "status": "PASS", **payload}
        print(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True))
        return 0 if result.get("status") == "PASS" else 1
    except (ValueError, OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
