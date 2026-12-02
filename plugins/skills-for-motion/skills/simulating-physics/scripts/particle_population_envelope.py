#!/usr/bin/env python3
"""Construct a deterministic particle birth/death schedule and sampled live-population envelope."""
from __future__ import annotations

import argparse
import json
import math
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


def nonnegative_integer(value, label):
    number = finite(value, label)
    if not number.is_integer() or number < 0:
        raise ValueError(f"{label} must be an integer >= 0")
    return int(number)


def parse_lifetime(value, label):
    lifetime = finite(value, label)
    if lifetime <= 0:
        raise ValueError(f"{label} must be positive")
    return lifetime


def rate_births(segment, default_lifetime):
    if not isinstance(segment, dict):
        raise ValueError("rate segments must be objects")
    start = finite(segment.get("start", 0), "rate.start")
    end = finite(segment.get("end"), "rate.end")
    rate = finite(segment.get("rate"), "rate.rate")
    phase = finite(segment.get("phase", 0.5), "rate.phase")
    lifetime = parse_lifetime(segment.get("lifetime", default_lifetime), "rate.lifetime")
    if end <= start or rate < 0 or not 0 <= phase < 1:
        raise ValueError("rate segment needs end>start, rate>=0 and phase in [0,1)")
    if rate == 0:
        return []
    rows = []
    index = 0
    while True:
        time = start + (index + phase) / rate
        if time >= end - 1e-12:
            break
        rows.append({"birth_time": time, "lifetime": lifetime, "source": "rate"})
        index += 1
        if index > 10_000_000:
            raise ValueError("rate segment would create more than 10,000,000 particles")
    return rows


def burst_births(burst, default_lifetime):
    if not isinstance(burst, dict):
        raise ValueError("bursts must be objects")
    time = finite(burst.get("time"), "burst.time")
    count = nonnegative_integer(burst.get("count"), "burst.count")
    lifetime = parse_lifetime(burst.get("lifetime", default_lifetime), "burst.lifetime")
    return [{"birth_time": time, "lifetime": lifetime, "source": "burst"} for _ in range(count)]


def build(spec):
    duration = finite(spec.get("duration"), "duration")
    default_lifetime = parse_lifetime(spec.get("lifetime"), "lifetime")
    sample_fps = finite(spec.get("sample_fps", spec.get("fps", 24)), "sample_fps")
    if duration <= 0 or sample_fps <= 0:
        raise ValueError("duration and sample_fps must be positive")
    rates = spec.get("rates")
    if rates is None:
        rates = [{"start": 0, "end": duration, "rate": finite(spec.get("rate", 0), "rate")}]
    if not isinstance(rates, list):
        raise ValueError("rates must be an array")
    bursts = spec.get("bursts", [])
    if not isinstance(bursts, list):
        raise ValueError("bursts must be an array")
    births = []
    for segment in rates:
        births.extend(rate_births(segment, default_lifetime))
    for burst in bursts:
        births.extend(burst_births(burst, default_lifetime))
    if any(row["birth_time"] < 0 or row["birth_time"] > duration for row in births):
        raise ValueError("birth times must lie inside [0,duration]")
    births.sort(key=lambda row: (row["birth_time"], 0 if row["source"] == "burst" else 1))
    prefix = str(spec.get("id_prefix", "particle")).strip()
    if not prefix:
        raise ValueError("id_prefix must be non-empty")
    particles = []
    for index, row in enumerate(births):
        death = row["birth_time"] + row["lifetime"]
        particles.append({"id": f"{prefix}:{index:06d}", "birth_time": row["birth_time"],
                          "death_time": death, "lifetime": row["lifetime"], "source": row["source"]})

    frame_count = math.ceil(duration * sample_fps)
    sample_times = [i / sample_fps for i in range(frame_count + 1) if i / sample_fps < duration]
    sample_times.append(duration)
    population = []
    for time in sample_times:
        live = [particle["id"] for particle in particles
                if particle["birth_time"] <= time < particle["death_time"]]
        population.append({"time": time, "live_count": len(live), "live_ids": live})
    peak = max((row["live_count"] for row in population), default=0)
    limit = spec.get("max_population")
    limit = None if limit is None else nonnegative_integer(limit, "max_population")
    return {
        "particles": particles,
        "population_samples": population,
        "peak_sampled_population": peak,
        "max_population": limit,
        "status": "FAIL" if limit is not None and peak > limit else "PASS",
        "identity_note": "Each birth receives a new stable ID. Reusing a storage slot must not reuse this lifecycle identity.",
        "interpretation_boundary": "Constant-rate births use the declared deterministic phase within each rate interval. This constructs lifecycle timing and identity, not particle positions, forces or camera-projected density.",
    }


def self_test():
    result = build({"duration": 2, "lifetime": 1, "sample_fps": 10,
                    "rates": [{"start": 0, "end": 2, "rate": 4, "phase": 0.5}],
                    "bursts": [{"time": 0.5, "count": 2}]})
    assert len(result["particles"]) == 10
    assert len({row["id"] for row in result["particles"]}) == 10
    assert all(row["death_time"] > row["birth_time"] for row in result["particles"])
    return {"status": "PASS", "particles": len(result["particles"]),
            "peak": result["peak_sampled_population"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON particle lifecycle specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else build(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)
    return 1 if result.get("status") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
