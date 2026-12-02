#!/usr/bin/env python3
"""Normalise timed multisensory cues and compute truthful interval overlap/concurrency."""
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


def normalise(spec: dict) -> tuple[list[dict], list[dict], list[dict]]:
    raw = spec.get("cues")
    if not isinstance(raw, list) or not raw:
        raise ValueError("cues must be a non-empty array")
    intervals: list[dict] = []
    events: list[dict] = []
    findings: list[dict] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"cues[{index}] must be an object")
        ident = str(item.get("id", index))
        if ident in seen:
            raise ValueError(f"duplicate cue id: {ident}")
        seen.add(ident)
        raw_channels = item.get("channels")
        if raw_channels is not None:
            if not isinstance(raw_channels, list) or not raw_channels:
                raise ValueError(f"{ident}.channels must be a non-empty string array")
            channels = []
            for channel_index, value in enumerate(raw_channels):
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{ident}.channels[{channel_index}] must be a non-empty string")
                channels.append(value.strip())
            if len(set(channels)) != len(channels):
                raise ValueError(f"{ident}.channels must not contain duplicates")
        else:
            legacy_channel = item.get("channel", item.get("group", "unspecified"))
            if not isinstance(legacy_channel, str) or not legacy_channel.strip():
                raise ValueError(f"{ident}.channel must be a non-empty string")
            channels = [legacy_channel.strip()]
        purpose = str(item.get("purpose", ""))
        metadata = {k: v for k, v in item.items()
                    if k not in {"id", "kind", "start", "end", "time", "channel", "channels", "group", "purpose"}}
        if not purpose:
            findings.append({"level": "WARN", "code": "missing-purpose", "id": ident})
        if item.get("enabled", True) is False:
            continue
        has_time = "time" in item and "start" not in item and "end" not in item
        if has_time:
            time_s = number(item["time"], f"{ident}.time")
            row = {"id": ident, "kind": "event", "time": time_s,
                   "channels": channels, "purpose": purpose, "metadata": metadata}
            if len(channels) == 1:
                row["channel"] = channels[0]
            events.append(row)
            continue
        start = number(item.get("start"), f"{ident}.start")
        end = number(item.get("end"), f"{ident}.end")
        if end < start:
            raise ValueError(f"{ident}: end must be >= start")
        if end == start:
            row = {"id": ident, "kind": "event", "time": start,
                   "channels": channels, "purpose": purpose, "metadata": metadata}
            if len(channels) == 1:
                row["channel"] = channels[0]
            events.append(row)
        else:
            row = {"id": ident, "kind": "interval", "start": start,
                   "end": end, "duration": end - start, "channels": channels,
                   "purpose": purpose, "metadata": metadata}
            if len(channels) == 1:
                row["channel"] = channels[0]
            intervals.append(row)
    intervals.sort(key=lambda x: (x["start"], x["end"], x["id"]))
    events.sort(key=lambda x: (x["time"], x["id"]))
    return intervals, events, findings


def sweep(intervals: list[dict]) -> dict:
    if not intervals:
        return {"peak_concurrency": 0, "active_spans": [], "overlap_spans": [], "gaps": []}
    points = sorted({x["start"] for x in intervals} | {x["end"] for x in intervals})
    spans = []
    peak = 0
    for left, right in zip(points, points[1:]):
        if right <= left:
            continue
        mid = (left + right) / 2.0
        active = [x for x in intervals if x["start"] <= mid < x["end"]]
        if not active:
            continue
        ids = [x["id"] for x in active]
        channels = sorted({channel for x in active for channel in x["channels"]})
        row = {"start": left, "end": right, "duration": right - left,
               "active_ids": ids, "channels": channels, "count": len(ids)}
        spans.append(row)
        peak = max(peak, len(ids))
    overlaps = [row for row in spans if row["count"] > 1]

    merged = []
    for item in intervals:
        if not merged or item["start"] > merged[-1][1]:
            merged.append([item["start"], item["end"]])
        else:
            merged[-1][1] = max(merged[-1][1], item["end"])
    gaps = [{"start": left[1], "end": right[0], "duration": right[0] - left[1]}
            for left, right in zip(merged, merged[1:]) if right[0] > left[1]]
    return {"peak_concurrency": peak, "active_spans": spans,
            "overlap_spans": overlaps, "gaps": gaps}


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    intervals, events, findings = normalise(spec)
    global_analysis = sweep(intervals)
    by_channel = {}
    channels = sorted({channel for x in intervals + events for channel in x["channels"]})
    for channel in channels:
        channel_intervals = [x for x in intervals if channel in x["channels"]]
        channel_events = [x for x in events if channel in x["channels"]]
        by_channel[channel] = {**sweep(channel_intervals), "events": channel_events}
    limit = spec.get("max_concurrency")
    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("max_concurrency must be a positive integer")
        if global_analysis["peak_concurrency"] > limit:
            findings.append({"level": "WARN", "code": "concurrency-budget",
                             "peak": global_analysis["peak_concurrency"], "limit": limit})
    status = "WARN" if findings else "PASS"
    return {
        "status": status,
        "operation": "cue-map",
        "intervals": intervals,
        "events": events,
        "global": global_analysis,
        "by_channel": by_channel,
        "findings": findings,
        "interpretation": "Overlap/concurrency are timing facts. Review whether coincident cues form one intended event or compete for attention."
    }


def self_test() -> dict:
    result = analyse({"cues": [
        {"id": "outer", "start": 0.0, "end": 2.0, "channel": "visual", "purpose": "hold"},
        {"id": "inner", "start": 0.5, "end": 1.0, "channels": ["audio", "visual"], "purpose": "accent"},
        {"id": "later", "start": 3.0, "end": 4.0, "channel": "visual", "purpose": "return"},
        {"id": "hit", "time": 0.75, "channel": "haptic", "purpose": "impact"},
    ]})
    checks = {
        "nested_interval_no_false_gap": result["global"]["gaps"] == [{"start": 2.0, "end": 3.0, "duration": 1.0}],
        "event_preserved": result["events"][0]["id"] == "hit",
        "peak_overlap": result["global"]["peak_concurrency"] == 2,
        "multichannel_preserved": set(result["intervals"][1]["channels"]) == {"audio", "visual"},
        "channels_separate": set(result["by_channel"]) == {"audio", "haptic", "visual"},
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.spec:
                parser.error("spec is required unless --self-test is used")
            result = analyse(json.loads(Path(args.spec).read_text(encoding="utf-8")))
        text = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if result.get("status") in {"PASS", "WARN"} else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "cue-map",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
