#!/usr/bin/env python3
"""Summarise aligned simulation-run spread, event-time variation and explicit failure frequency."""
from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path

from _safe_output import emit_json_text


def finite(value, label):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def parse_sample(value, width, label):
    if width == 1 and isinstance(value, (int, float)) and not isinstance(value, bool):
        return [finite(value, label)]
    if not isinstance(value, list) or len(value) != width:
        raise ValueError(f"{label} must contain {width} numeric values")
    return [finite(x, label) for x in value]


def analyse(spec):
    runs = spec.get("runs")
    if not isinstance(runs, list) or len(runs) < 2:
        raise ValueError("runs must contain at least two simulations")
    channels = spec.get("channels", ["value"])
    if not isinstance(channels, list) or not channels:
        raise ValueError("channels must be a non-empty array")
    channels = [str(channel).strip() for channel in channels]
    if any(not channel for channel in channels) or len(channels) != len(set(channels)):
        raise ValueError("channels must be unique non-empty strings")
    width = len(channels)
    parsed = []
    sample_count = None
    for index, run in enumerate(runs):
        if not isinstance(run, dict) or not isinstance(run.get("samples"), list) or not run["samples"]:
            raise ValueError(f"runs[{index}].samples must be non-empty")
        samples = [parse_sample(value, width, f"runs[{index}].samples[{i}]") for i, value in enumerate(run["samples"])]
        sample_count = len(samples) if sample_count is None else sample_count
        if len(samples) != sample_count:
            raise ValueError("all runs must use the same aligned sample count")
        parsed.append({"id": str(run.get("id", index)), "samples": samples,
                       "failed": bool(run.get("failed", False)), "events": run.get("events", {})})
    times = spec.get("times")
    if times is not None:
        if not isinstance(times, list) or len(times) != sample_count:
            raise ValueError("times must match the sample count")
        times = [finite(value, f"times[{i}]") for i, value in enumerate(times)]
        if any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError("times must strictly increase")
    spread = []
    for sample_index in range(sample_count):
        values = [run["samples"][sample_index] for run in parsed]
        channel_rows = {}
        for channel_index, channel in enumerate(channels):
            column = [row[channel_index] for row in values]
            channel_rows[channel] = {"min": min(column), "max": max(column),
                                     "mean": statistics.fmean(column), "range": max(column)-min(column)}
        centroid = [statistics.fmean(row[j] for row in values) for j in range(width)]
        radial = [math.dist(row, centroid) for row in values]
        spread.append({"index": sample_index, "time": None if times is None else times[sample_index],
                       "channels": channel_rows, "max_distance_from_centroid": max(radial)})

    event_names = sorted({name for run in parsed if isinstance(run["events"], dict) for name in run["events"]})
    events = {}
    for name in event_names:
        values = [finite(run["events"][name], f"event.{name}") for run in parsed if name in run["events"]]
        events[name] = {"reported_runs": len(values), "min": min(values), "max": max(values),
                        "mean": statistics.fmean(values), "range": max(values)-min(values)}
    failures = [run["id"] for run in parsed if run["failed"]]
    return {"run_count": len(parsed), "sample_count": sample_count, "channels": channels,
            "spread": spread, "events": events,
            "failed_runs": failures, "failure_rate": len(failures)/len(parsed),
            "interpretation_boundary": "Runs must already represent aligned observation times and common channel units. Spread and event statistics describe the supplied ensemble; they do not generate uncertainty samples or establish why a run failed.",
            }


def self_test():
    result = analyse({"channels": ["x","y"], "times": [0,1], "runs": [
        {"id": "a", "samples": [[0,0],[1,0]], "events": {"impact": 1.0}},
        {"id": "b", "samples": [[0,0],[1.2,0.1]], "events": {"impact": 1.1}, "failed": True},
        {"id": "c", "samples": [[0,0],[0.9,-0.1]], "events": {"impact": 0.9}}]})
    assert abs(result["failure_rate"] - 1/3) < 1e-12
    assert abs(result["events"]["impact"]["range"] - 0.2) < 1e-12
    assert abs(result["spread"][1]["channels"]["x"]["range"] - 0.3) < 1e-12
    return {"status": "PASS", "failure_rate": result["failure_rate"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON ensemble comparison specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)


if __name__ == "__main__":
    main()
