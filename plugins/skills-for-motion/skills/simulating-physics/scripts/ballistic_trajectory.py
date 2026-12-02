#!/usr/bin/env python3
"""Sample constant-acceleration or linear-drag free flight and locate apex/plane-impact events."""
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


def vec3(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    return [finite(x, label) for x in value]


def state_at(time, position, velocity, acceleration, drag):
    if drag == 0:
        p = [position[i] + velocity[i]*time + 0.5*acceleration[i]*time*time for i in range(3)]
        v = [velocity[i] + acceleration[i]*time for i in range(3)]
        return p, v
    decay = math.exp(-drag * time)
    terminal = [a / drag for a in acceleration]
    v = [terminal[i] + (velocity[i] - terminal[i]) * decay for i in range(3)]
    p = [position[i] + terminal[i] * time + (velocity[i] - terminal[i]) * (1 - decay) / drag
         for i in range(3)]
    return p, v


def apex_time(velocity, acceleration, drag, axis, duration):
    v0 = velocity[axis]
    a = acceleration[axis]
    if drag == 0:
        if abs(a) <= 1e-15:
            return None
        time = -v0 / a
    else:
        terminal = a / drag
        denominator = v0 - terminal
        if abs(denominator) <= 1e-15:
            return None
        ratio = -terminal / denominator
        if ratio <= 0 or ratio > 1:
            return None
        time = -math.log(ratio) / drag
    return time if 0 < time <= duration else None


def impact_time(position, velocity, acceleration, drag, axis, plane, duration):
    def value(time):
        return state_at(time, position, velocity, acceleration, drag)[0][axis] - plane
    previous_t = 0.0
    previous = value(previous_t)
    seen_away = abs(previous) > 1e-12
    for index in range(1, 2049):
        current_t = duration * index / 2048
        current = value(current_t)
        if not seen_away and abs(current) > 1e-12:
            seen_away = True
            previous_t, previous = current_t, current
            continue
        if seen_away and previous * current <= 0 and abs(previous - current) > 1e-15:
            lo, hi = previous_t, current_t
            flo = previous
            for _ in range(70):
                mid = 0.5 * (lo + hi)
                fm = value(mid)
                if flo * fm <= 0:
                    hi = mid
                else:
                    lo, flo = mid, fm
            return 0.5 * (lo + hi)
        previous_t, previous = current_t, current
    return None


def simulate(spec):
    position = vec3(spec.get("initial_position", [0,0,0]), "initial_position")
    velocity = vec3(spec.get("initial_velocity"), "initial_velocity")
    acceleration = vec3(spec.get("acceleration", [0,-9.81,0]), "acceleration")
    drag = finite(spec.get("linear_drag_per_s", 0.0), "linear_drag_per_s")
    duration = finite(spec.get("duration"), "duration")
    fps = finite(spec.get("sample_fps", 24), "sample_fps")
    axis = int(spec.get("vertical_axis", 1))
    if drag < 0 or duration <= 0 or fps <= 0 or axis not in (0,1,2):
        raise ValueError("drag must be non-negative; duration/fps positive; vertical_axis 0..2")
    count = max(1, math.ceil(duration * fps))
    times = [i / fps for i in range(count + 1) if i / fps < duration]
    times.append(duration)
    samples = []
    for time in times:
        p, v = state_at(time, position, velocity, acceleration, drag)
        samples.append({"time": time, "position": p, "velocity": v})

    apex = apex_time(velocity, acceleration, drag, axis, duration)
    impact = None
    if "impact_plane" in spec:
        plane = finite(spec["impact_plane"], "impact_plane")
        impact = impact_time(position, velocity, acceleration, drag, axis, plane, duration)
    events = {}
    if apex is not None:
        p, v = state_at(apex, position, velocity, acceleration, drag)
        events["apex"] = {"time": apex, "position": p, "velocity": v}
    if impact is not None:
        p, v = state_at(impact, position, velocity, acceleration, drag)
        events["impact"] = {"time": impact, "position": p, "velocity": v}
    return {
        "model": "constant acceleration with optional isotropic linear velocity drag",
        "samples": samples,
        "events": events,
        "interpretation_boundary": "This is the free-flight segment only. Collision response, articulated body motion, aerodynamic orientation and post-impact recovery require their own model or authored continuation.",
    }


def self_test():
    result = simulate({"initial_position": [0,0,0], "initial_velocity": [2,10,0],
                       "acceleration": [0,-10,0], "duration": 2.2,
                       "sample_fps": 20, "impact_plane": 0})
    assert abs(result["events"]["apex"]["time"] - 1.0) < 1e-10
    assert abs(result["events"]["impact"]["time"] - 2.0) < 1e-8
    assert abs(result["events"]["impact"]["position"][0] - 4.0) < 1e-8
    return {"status": "PASS", "apex": result["events"]["apex"]["time"],
            "impact": result["events"]["impact"]["time"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON free-flight specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else simulate(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)


if __name__ == "__main__":
    main()
