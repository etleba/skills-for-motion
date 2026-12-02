#!/usr/bin/env python3
"""Sample a damped spring analytically, retarget it mid-flight without losing its state, convert between
parameterisations and velocity conventions, and measure how much a fixed-step integrator at a given frame
rate departs from the exact response.

The closed-form solution covers the underdamped, critical and overdamped regimes, so results do not depend
on how the time line is cut into frames. With no retargets and default parameters the samples match
timing-and-easing' spring_response.py sample for sample.

Input JSON (all optional except as noted):
  mass, stiffness, damping            physical form (positive, positive, non-negative), or
  frequency_hz, damping_ratio         perceptual form; converted with k = m (2 pi f)^2 and c = 2 zeta sqrt(k m)
  initial, target, velocity           start value, rest target and start velocity
  velocity_units                      "per_second" (default) or "normalised": a fraction of (target - initial)
                                      per second, as some engines take it; converted before use
  duration, fps                       sampling span (s) and rate
  settle_tolerance                    position band for "settled" (default 0.02); settle_velocity_tolerance too
  retargets                           [{"t": 0.3, "target": 2.0}, ...]: at each time the spring keeps its
                                      current position and velocity and heads for the new target
  compare_fps                         [24, 60]: integrate with semi-implicit Euler at these step rates and
                                      report the worst position error against the exact response
Example: {"frequency_hz": 2.2, "damping_ratio": 0.55, "initial": 0, "target": 1, "duration": 1.5, "fps": 60,
          "retargets": [{"t": 0.25, "target": 0.4}], "compare_fps": [24, 60]}
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import emit_json, finding, finite, load_json, overall  # noqa: E402

TOOL = "spring_sampler"


def spring_state(t, m, k, c, x0, v0, target):
    """Position and velocity at time t after starting at (x0, v0); same closed forms as timing-and-easing."""
    w0 = math.sqrt(k / m)
    z = c / (2 * math.sqrt(k * m))
    y0 = x0 - target
    if z < 1 - 1e-9:
        wd = w0 * math.sqrt(1 - z * z)
        a, b = y0, (v0 + z * w0 * y0) / wd
        e = math.exp(-z * w0 * t)
        co, si = math.cos(wd * t), math.sin(wd * t)
        y = e * (a * co + b * si)
        v = e * ((-z * w0) * (a * co + b * si) + (-a * wd * si + b * wd * co))
    elif z <= 1 + 1e-9:
        a, b = y0, v0 + w0 * y0
        e = math.exp(-w0 * t)
        y, v = (a + b * t) * e, (b - w0 * (a + b * t)) * e
    else:
        s = math.sqrt(z * z - 1)
        r1, r2 = -w0 * (z - s), -w0 * (z + s)
        a = (v0 - r2 * y0) / (r1 - r2)
        b = y0 - a
        y = a * math.exp(r1 * t) + b * math.exp(r2 * t)
        v = a * r1 * math.exp(r1 * t) + b * r2 * math.exp(r2 * t)
    return target + y, v


def parameters(spec):
    m = finite(spec.get("mass", 1), "mass")
    if "frequency_hz" in spec or "damping_ratio" in spec:
        if any(k in spec for k in ("stiffness", "damping")):
            raise ValueError("give stiffness/damping or frequency_hz/damping_ratio, not both")
        f = finite(spec.get("frequency_hz"), "frequency_hz")
        zeta = finite(spec.get("damping_ratio"), "damping_ratio")
        if f <= 0 or zeta < 0:
            raise ValueError("frequency_hz must be positive and damping_ratio non-negative")
        k = m * (2 * math.pi * f) ** 2
        c = 2 * zeta * math.sqrt(k * m)
    else:
        k = finite(spec.get("stiffness", 100), "stiffness")
        c = finite(spec.get("damping", 10), "damping")
    if m <= 0 or k <= 0 or c < 0:
        raise ValueError("mass/stiffness/duration/fps must be positive and damping nonnegative")
    return m, k, c


def segments(spec, x0, v0, target, duration):
    """The piecewise plan: (start time, target) pairs; each piece starts from the state the last one reached."""
    pieces = [(0.0, target)]
    for i, r in enumerate(spec.get("retargets") or []):
        t = finite(r.get("t"), f"retargets[{i}].t")
        if not 0 < t < duration or t <= pieces[-1][0]:
            raise ValueError("retarget times must increase and lie inside (0, duration)")
        pieces.append((t, finite(r.get("target"), f"retargets[{i}].target")))
    return pieces


def evaluate(pieces, starts, t, m, k, c):
    index = max(i for i, (t0, _) in enumerate(pieces) if t0 <= t)
    t0, target = pieces[index]
    x, v = starts[index]
    return spring_state(t - t0, m, k, c, x, v, target) + (target,)


def semi_implicit(m, k, c, pieces, x0, v0, duration, fps):
    """Fixed-step semi-implicit (symplectic) Euler at 1/fps, retargeting at the first step after each time."""
    h = 1.0 / fps
    x, v, t = x0, v0, 0.0
    out = [(0.0, x)]
    steps = int(round(duration * fps))
    for _ in range(steps):
        target = [g for t0, g in pieces if t0 <= t + 1e-12][-1]
        a = (-k * (x - target) - c * v) / m
        v += a * h
        x += v * h
        t += h
        out.append((t, x))
    return out


def analyse(spec):
    m, k, c = parameters(spec)
    x0 = finite(spec.get("initial", 0), "initial")
    target = finite(spec.get("target", 1), "target")
    v0 = finite(spec.get("velocity", 0), "velocity")
    units = spec.get("velocity_units", "per_second")
    if units == "normalised":
        v0 = v0 * (target - x0)
    elif units != "per_second":
        raise ValueError("velocity_units must be per_second or normalised")
    duration = finite(spec.get("duration", 2), "duration")
    fps = finite(spec.get("fps", 60), "fps")
    if duration <= 0 or fps <= 0:
        raise ValueError("mass/stiffness/duration/fps must be positive and damping nonnegative")
    if fps > 1000:
        raise ValueError("fps must be <= 1000")
    n = max(2, int(round(duration * fps)))
    if n > 100000:
        raise ValueError("sample count exceeds 100000; reduce duration or fps")
    tol = finite(spec.get("settle_tolerance", 0.02), "settle_tolerance")
    if tol <= 0:
        raise ValueError("settle_tolerance must be positive")
    vtol = finite(spec.get("settle_velocity_tolerance", tol * max(1, abs(target - x0)) * fps / 10),
                  "settle_velocity_tolerance")
    if vtol <= 0:
        raise ValueError("settle_velocity_tolerance must be positive")
    pieces = segments(spec, x0, v0, target, duration)
    starts = [(x0, v0)]
    handoffs = []
    for i in range(1, len(pieces)):
        t_switch = pieces[i][0]
        x, v = spring_state(t_switch - pieces[i - 1][0], m, k, c, *starts[i - 1], pieces[i - 1][1])
        starts.append((x, v))
        handoffs.append({"t": t_switch, "new_target": pieces[i][1], "position": x, "velocity_kept": v,
                         "velocity_jump_if_restarted_from_rest": -v})
    final_target = pieces[-1][1]
    rows = []
    for i in range(n + 1):
        t = duration * i / n
        x, v, _ = evaluate(pieces, starts, t, m, k, c)
        rows.append({"t": t, "value": x, "velocity": v})
    direction = 1 if final_target >= starts[-1][0] else -1
    last_start = pieces[-1][0]
    overshoot = max(max(0.0, direction * (r["value"] - final_target)) for r in rows if r["t"] >= last_start)
    settle = None
    for i, r in enumerate(rows):
        if r["t"] >= last_start and all(abs(q["value"] - final_target) <= tol and abs(q["velocity"]) <= vtol
                                        for q in rows[i:]):
            settle = r["t"]
            break
    z = c / (2 * math.sqrt(k * m))
    regime = "underdamped" if z < 1 - 1e-9 else ("critical" if z <= 1 + 1e-9 else "overdamped")
    findings = []
    if settle is None:
        findings.append(finding("WARN", "not-settled", "spring did not settle within supplied duration",
                                duration=duration, tolerance=tol))
    report = {"tool": TOOL, "solver": "analytic", "regime": regime, "damping_ratio": z,
              "natural_frequency_rad_s": math.sqrt(k / m), "natural_frequency_hz": math.sqrt(k / m) / (2 * math.pi),
              "mass": m, "stiffness": k, "damping": c, "initial_velocity_per_second": v0,
              "overshoot": overshoot, "settling_time": settle, "retargets": handoffs, "samples": rows}
    if spec.get("compare_fps"):
        comparisons = []
        for f in spec["compare_fps"]:
            f = finite(f, "compare_fps", 1, 1000)
            sim = semi_implicit(m, k, c, pieces, x0, v0, duration, f)
            worst = max(abs(x - evaluate(pieces, starts, t, m, k, c)[0]) for t, x in sim)
            omega_h = math.sqrt(k / m) / f
            comparisons.append({"fps": f, "max_position_error": worst, "omega_times_step": omega_h,
                                "stable": omega_h < 2.0})
            if omega_h >= 2.0:
                findings.append(finding("FAIL", "step-unstable", "the fixed step is too long for this stiffness "
                                        "(omega*h >= 2): an engine stepping at this rate will explode; raise the "
                                        "step rate or substep", fps=f))
            elif worst > tol:
                findings.append(finding("WARN", "step-sensitive", "a fixed-step engine at this rate departs from the "
                                        "exact response by more than the settle tolerance; substep or sample the "
                                        "closed form", fps=f, error=worst))
        report["step_comparison"] = comparisons
    report.update(findings=findings, status=overall(findings))
    return report


def self_test():
    base = analyse({"mass": 1, "stiffness": 120, "damping": 16, "initial": 0, "target": 1, "velocity": 0,
                    "duration": 2, "fps": 60, "settle_tolerance": 0.02})
    assert base["regime"] == "underdamped" and base["settling_time"] is not None
    # equal parameterisations agree
    alt = analyse({"frequency_hz": math.sqrt(120) / (2 * math.pi), "damping_ratio": 16 / (2 * math.sqrt(120)),
                   "duration": 2, "fps": 60})
    assert max(abs(a["value"] - b["value"]) for a, b in zip(base["samples"], alt["samples"])) < 1e-12
    # retarget keeps position and velocity continuous
    rt = analyse({"stiffness": 200, "damping": 10, "duration": 1, "fps": 1000,
                  "retargets": [{"t": 0.3005, "target": -1}]})
    left = [r for r in rt["samples"] if r["t"] < 0.3005][-1]
    right = [r for r in rt["samples"] if r["t"] >= 0.3005][0]
    assert abs(right["value"] - left["value"]) < 0.01 and abs(right["velocity"] - left["velocity"]) < 0.5
    assert rt["retargets"][0]["velocity_kept"] != 0
    norm = analyse({"stiffness": 100, "damping": 20, "initial": 2, "target": 4, "velocity": 0.5,
                    "velocity_units": "normalised", "duration": 0.5, "fps": 30})
    assert abs(norm["initial_velocity_per_second"] - 1.0) < 1e-12
    stiff = analyse({"stiffness": 40000, "damping": 20, "duration": 0.5, "fps": 60, "compare_fps": [60, 240]})
    codes = {f["code"] for f in stiff["findings"]}
    assert "step-unstable" in codes and stiff["step_comparison"][1]["stable"]
    return {"tool": TOOL, "status": "PASS", "checks": {"settling_time": base["settling_time"],
                                                       "retarget_velocity_kept": rt["retargets"][0]["velocity_kept"]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?", help="JSON specification (positional form)")
    parser.add_argument("--input", dest="input_flag", help="JSON specification (flag form)")
    parser.add_argument("--output", help="also write the JSON report here; refuses to replace a file without --force")
    parser.add_argument("--force", action="store_true", help="replace an existing --output file")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            report = self_test()
        else:
            path = args.input_flag or args.input
            if not path:
                parser.error("provide INPUT/--input or --self-test")
            report = analyse(load_json(path))
        emit_json(report, None if args.self_test else args.output, args.force, [args.input_flag or args.input])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
