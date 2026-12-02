#!/usr/bin/env python3
"""Measure how sampled vector control points move: speed, acceleration, jerk, spikes, holds and validity.

Input JSON:
  {"frames": [{"time": 0, "groups": {"logo": [[x, y], ...]}}, ...], "closed": ["logo"], "spike_factor": 6, "pop_ratio": 0.5}
Every group needs the same point count in every frame (point i is the same landmark throughout) and times must
increase. Derivatives use the actual, possibly uneven, time steps. Per group the report gives peak speed,
acceleration and jerk as pixels per second, per second squared and per second cubed, the same normalised by the
first frame's bounding-box diagonal, the point and time of each peak, jerk spikes against the group's median, the
share of time the group is still, one-frame pops against the neighbouring frames, endpoint displacement, and for closed groups orientation flips and
self-intersections per frame. At least four frames are needed for jerk. Exit 1 on a correspondence or validity
failure, 2 on invalid input. --output writes the report too (--force replaces it).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "vector_motion_metrics"


def _nonuniform_derivative(values, times):
    """Derivative of samples at nonuniform times: one-sided at the ends, three-point formula inside."""
    v = np.asarray(values, dtype=float)
    t = np.asarray(times, dtype=float)
    n = len(t)
    out = np.zeros_like(v)
    out[0] = (v[1] - v[0]) / (t[1] - t[0])
    out[-1] = (v[-1] - v[-2]) / (t[-1] - t[-2])
    for i in range(1, n - 1):
        h0, h1 = t[i] - t[i - 1], t[i + 1] - t[i]
        out[i] = (-h1 / (h0 * (h0 + h1))) * v[i - 1] + ((h1 - h0) / (h0 * h1)) * v[i] + (h0 / (h1 * (h0 + h1))) * v[i + 1]
    return out


def run(spec):
    frames = spec.get("frames")
    if not isinstance(frames, list) or len(frames) < 4:
        raise ValueError("at least 4 frames are required")
    times = np.array([core.finite(f.get("time"), f"frames[{i}].time") for i, f in enumerate(frames)])
    if np.any(np.diff(times) <= 0):
        raise ValueError("times must strictly increase")
    group_sets = [set((f.get("groups") or {}).keys()) for f in frames]
    all_ids = sorted(set.union(*group_sets))
    findings = []
    closed = set(spec.get("closed") or [])
    spike_factor = core.finite(spec.get("spike_factor", 6.0), "spike_factor", minimum=1.0)
    pop_ratio = core.finite(spec.get("pop_ratio", 0.5), "pop_ratio", minimum=0.01)
    groups = {}
    for gid in all_ids:
        missing = [i for i, s in enumerate(group_sets) if gid not in s]
        if missing:
            findings.append(core.finding("FAIL", "group-missing", f"group {gid!r} is absent from frames {missing[:10]}", group=gid))
            continue
        counts = [len(f["groups"][gid]) for f in frames]
        if len(set(counts)) != 1:
            findings.append(core.finding("FAIL", "point-count-changes", f"group {gid!r} changes point count {sorted(set(counts))}; a morph needs a fixed correspondence", group=gid, counts=counts))
            continue
        P = np.array([[[core.finite(c, f"{gid} point") for c in pt[:2]] for pt in f["groups"][gid]] for f in frames])  # F, N, 2
        F, N, _ = P.shape
        diag = float(np.hypot(*(P[0].max(axis=0) - P[0].min(axis=0)))) or 1.0
        flat = P.reshape(F, -1)
        vel = _nonuniform_derivative(flat, times)
        acc = _nonuniform_derivative(vel, times)
        jerk = _nonuniform_derivative(acc, times)
        def per_point(a):
            return np.hypot(a.reshape(F, N, 2)[..., 0], a.reshape(F, N, 2)[..., 1])  # F, N
        sp, ac, jk = per_point(vel), per_point(acc), per_point(jerk)
        def peak(m):
            f, n = np.unravel_index(int(np.argmax(m)), m.shape)
            return {"value": float(m[f, n]), "point": int(n), "time": float(times[f])}
        row = {"point_count": N, "diagonal": diag,
               "max_velocity_norm": float(np.hypot(*vel.reshape(F, N, 2).transpose(2, 0, 1)).max()),
               "max_acceleration_norm": float(ac.max()), "max_jerk_norm": float(jk.max()),
               "peak_speed": peak(sp), "peak_acceleration": peak(ac), "peak_jerk": peak(jk),
               "normalised": {"speed_diagonals_per_s": float(sp.max() / diag), "acceleration_diagonals_per_s2": float(ac.max() / diag),
                              "jerk_diagonals_per_s3": float(jk.max() / diag)},
               "endpoint_displacement_norm": float(np.hypot(*(P[-1] - P[0]).T).max())}
        frame_jerk = jk.max(axis=1)
        med = float(np.median(frame_jerk)) or 1e-12
        spikes = [{"time": float(times[i]), "jerk": float(frame_jerk[i])} for i in range(1, F - 1) if frame_jerk[i] > spike_factor * med and frame_jerk[i] > 1e-6 * diag]
        row["jerk_spikes"] = spikes[:12]
        # a pop: one frame that departs from the straight line between its neighbours far more than the others do
        resid = np.zeros(F)
        for i in range(1, F - 1):
            w = (times[i] - times[i - 1]) / (times[i + 1] - times[i - 1])
            pred = P[i - 1] + (P[i + 1] - P[i - 1]) * w
            resid[i] = float(np.hypot(*(P[i] - pred).T).max())
        steps_ = np.hypot(*(np.diff(P, axis=0)).transpose(2, 0, 1)).max(axis=1)
        base = max(pop_ratio * float(np.median(steps_)), 0.01 * diag)
        flagged = [i for i in range(1, F - 1) if resid[i] > base]
        groups_ = []
        for i in flagged:  # a pop also lifts its neighbours, so report the peak of each run of flagged frames
            if groups_ and i == groups_[-1][-1] + 1:
                groups_[-1].append(i)
            else:
                groups_.append([i])
        pops = []
        for g in groups_:
            i = max(g, key=lambda k: resid[k])
            pops.append({"time": float(times[i]), "departure": float(resid[i]), "ratio_to_typical": float(resid[i] / (base / pop_ratio if pop_ratio else base))})
        row["pop_frames"] = pops[:12]
        if pops:
            findings.append(core.finding("WARN", "pop-frame", f"group {gid!r}: the frame at t={pops[0]['time']:.3f} departs {pops[0]['departure']:.1f} units from the line between its neighbours, {pops[0]['ratio_to_typical']:.1f}x a typical frame-to-frame step; a pop or a keyframe error", group=gid, first_time=pops[0]["time"]))
        if spikes and not pops:
            findings.append(core.finding("WARN", "jerk-spike", f"group {gid!r} has {len(spikes)} frames where jerk exceeds {spike_factor:g}x the group's median (first at t={spikes[0]['time']:.3f}); check the timing of the keyframes there", group=gid, first_time=spikes[0]["time"]))
        step = np.hypot(*(np.diff(P, axis=0)).transpose(2, 0, 1)).max(axis=1)
        still = step < 1e-6 * diag
        dur = np.diff(times)
        row["still_fraction"] = float((dur * still).sum() / (times[-1] - times[0]))
        if gid in closed:
            areas = np.array([core.signed_area(P[i]) for i in range(F)])
            signs = np.sign(areas)
            row["orientation_flips"] = int(np.sum(signs[1:] * signs[:-1] < 0))
            inter = [len(core.self_intersections(P[i], True)) if N >= 4 else 0 for i in range(F)]
            row["self_intersection_frames"] = [int(i) for i, v in enumerate(inter) if v]
            if row["orientation_flips"]:
                findings.append(core.finding("FAIL", "orientation-flip", f"group {gid!r} turns inside out {row['orientation_flips']} time(s)", group=gid))
            if row["self_intersection_frames"]:
                findings.append(core.finding("FAIL", "self-intersection", f"group {gid!r} crosses its own outline in {len(row['self_intersection_frames'])} frames (first {row['self_intersection_frames'][0]})", group=gid))
        groups[gid] = row
    if not groups and not findings:
        findings.append(core.finding("FAIL", "no-groups", "no groups found"))
    return {"tool": TOOL, "status": core.overall(findings), "frame_count": len(frames), "duration": float(times[-1] - times[0]),
            "groups": groups, "findings": findings,
            "note": "Point correspondence is taken as given (same index, same landmark). Large derivatives describe how hard the shape is driven, not whether it looks good; judge them against the move at playback speed."}


def self_test():
    frames = []
    for i in range(6):
        t = [0, 0.1, 0.25, 0.4, 0.5, 0.7][i]
        frames.append({"time": t, "groups": {"g": [[t * 10, 0], [t * 10 + 5, 5]], "sq": [[0, 0], [4, 0], [4, 4 + t], [0, 4]]}})
    r = run({"frames": frames, "closed": ["sq"]})
    g = r["groups"]["g"]
    checks = {"uniform speed on uneven times": abs(g["max_velocity_norm"] - 10 * math.sqrt(1)) < 1e-6,
              "no acceleration on a straight constant move": g["max_acceleration_norm"] < 1e-6,
              "no jerk spike": not g["jerk_spikes"],
              "closed group passes": "orientation_flips" in r["groups"]["sq"] and r["groups"]["sq"]["orientation_flips"] == 0}
    bad_frames = [dict(f) for f in frames]
    bad_frames[3] = {"time": 0.4, "groups": {"g": [[40, 0], [40, 0]], "sq": [[0, 0], [4, 4], [4, 0], [0, 4]]}}
    r2 = run({"frames": bad_frames, "closed": ["sq"]})
    codes = {f["code"] for f in r2["findings"]}
    checks["a bowtie frame is caught"] = "self-intersection" in codes
    pop_frames = [json.loads(json.dumps(f)) for f in frames]
    pop_frames[3]["groups"]["g"][0] = [pop_frames[3]["groups"]["g"][0][0] + 5, pop_frames[3]["groups"]["g"][0][1] + 6]
    checks["a one-frame pop is caught and located"] = any(f["code"] == "pop-frame" and abs(f["details"]["first_time"] - 0.4) < 1e-9 for f in run({"frames": pop_frames})["findings"])
    short = [dict(f) for f in frames]
    short[2] = {"time": 0.25, "groups": {"g": [[0, 0]], "sq": frames[2]["groups"]["sq"]}}
    codes3 = {f["code"] for f in run({"frames": short})["findings"]}
    checks["a point-count change is caught"] = "point-count-changes" in codes3
    try:
        run({"frames": frames[:3]})
        checks["fewer than four frames rejected"] = False
    except ValueError:
        checks["fewer than four frames rejected"] = True
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON file as described above")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.input:
            ap.error("give an input JSON file or --self-test")
        report = run(core.load_json(a.input))
        core.emit_json(report, a.output, a.force, sources=[a.input])
        return core.exit_code(report)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
