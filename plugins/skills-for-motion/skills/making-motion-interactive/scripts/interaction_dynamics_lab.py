#!/usr/bin/env python3
"""Analyse frame pacing and compare input smoothing and response shaping for real-time motion.

Modes: frame-pacing (measured frame timestamps against the display refresh: dropped vsyncs, judder, 1 percent low, stalls),
ema, deadzone, velocity, one-euro (speed-adaptive pointer filter with its jitter and lag), attack-release (separate rise and
fall time constants with a hysteresis gate for audio-driven or noisy controls) and envelope (windowed RMS, onset strength
and peak picking from audio samples). Each mode reads a JSON object and prints a JSON report.
"""
from __future__ import annotations

import argparse
import math
import statistics
import sys

from _ir_io import emit, finding, load_json, main_wrapper, num, nums, percentile, worst

TOOL = "interaction_dynamics_lab"
PURPOSE = __doc__.strip().splitlines()[0]
MODES = ("frame-pacing", "ema", "deadzone", "velocity", "one-euro", "attack-release", "envelope")
EPILOG = """Inputs by mode (JSON object):
  frame-pacing   {"timestamps": [seconds...]} or {"timestamps_ms": [...]}, optional "refresh_hz": 60
  ema            {"values": [...], "alpha": 0.3, "dt": 0.016}
  deadzone       {"values": [-1..1 ...], "zone": 0.1, "exponent": 1}
  velocity       {"values": [...], "dt": 0.016}
  one-euro       {"values": [...], "rate_hz": 120, "min_cutoff": 1.0, "beta": 0.02, "d_cutoff": 1.0}
  attack-release {"values": [...], "dt": 0.016, "attack_s": 0.02, "release_s": 0.25, "on": 0.6, "off": 0.4}
  envelope       {"samples": [...] (or per-channel arrays), "sample_rate": 48000, "window_ms": 20, "hop_ms": 10, "channels": "mean",
                  "onset_threshold": 0.05, "min_separation_ms": 120, "origin_s": 0}
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


def frame_pacing(d):
    if d.get("timestamps_ms") is not None:
        ts = [v / 1000.0 for v in nums(d["timestamps_ms"], "timestamps_ms", 2)]
    else:
        ts = nums(d.get("timestamps"), "timestamps", 2)
    dt = [b - a for a, b in zip(ts, ts[1:])]
    if any(x < 0 for x in dt):
        raise ValueError("timestamps must not go backwards")
    mean = statistics.fmean(dt)
    med = statistics.median(dt)
    out = {"intervals": dt, "mean_interval": mean, "median_interval": med, "fps": 1 / mean if mean > 0 else None,
           "p95_interval": sorted(dt)[min(len(dt) - 1, math.ceil(.95 * len(dt)) - 1)],
           "jank_ratio_over_1_5x_median": sum(x > 1.5 * med for x in dt) / len(dt) if med else 0}
    findings = []
    worst_n = max(1, int(math.ceil(len(dt) * 0.01)))
    low = sorted(dt, reverse=True)[:worst_n]
    out["one_percent_low_fps"] = 1.0 / statistics.fmean(low) if statistics.fmean(low) > 0 else None
    out["longest_stall_ms"] = max(dt) * 1000.0
    hz = d.get("refresh_hz")
    if hz:
        hz = num(hz, "refresh_hz", exclusive_min=0)
        v = 1.0 / hz
        counts = [max(0, int(round(x / v))) for x in dt]
        dropped = sum(max(0, c - 1) for c in counts)
        dup = sum(1 for c in counts if c == 0)
        out["refresh_hz"] = hz
        out["vsyncs_per_frame"] = {str(k): counts.count(k) for k in sorted(set(counts))}
        out["dropped_vsyncs"] = dropped
        out["dropped_ratio"] = dropped / max(1, sum(counts))
        out["frames_faster_than_refresh"] = dup
        steady = sorted(set(counts))
        if len(steady) > 1 and out["dropped_ratio"] > 0.01:
            findings.append(finding("WARN", "dropped-frames", f"{dropped} refreshes were skipped ({out['dropped_ratio'] * 100:.1f} percent); find the work in those frames before changing the animation",
                                    dropped=dropped))
        if len(steady) == 2 and abs(steady[1] - steady[0]) == 1 and min(counts.count(steady[0]), counts.count(steady[1])) > 0.2 * len(counts):
            findings.append(finding("WARN", "judder", f"frames alternate between {steady[0]} and {steady[1]} refreshes (cadence mismatch such as 24/30 fps on a 60 Hz display); lock the animation to the refresh rate or a divisor of it"))
    if out["longest_stall_ms"] > 100:
        findings.append(finding("FAIL" if out["longest_stall_ms"] > 250 else "WARN", "stall", f"the longest gap is {out['longest_stall_ms']:.0f} ms, which reads as a freeze; reproduce the task that causes it and look at what ran in that frame"))
    if out["jank_ratio_over_1_5x_median"] > 0.05:
        findings.append(finding("WARN", "uneven-pacing", f"{out['jank_ratio_over_1_5x_median'] * 100:.1f} percent of frames took over 1.5 times the median"))
    out["status"], out["findings"] = worst(findings), findings
    return out


def ema(d):
    alpha = num(d.get("alpha"), "alpha", exclusive_min=0, maximum=1)
    values = nums(d.get("values"), "values")
    out, y = [], None
    for x in values:
        y = x if y is None else alpha * x + (1 - alpha) * y
        out.append(y)
    res = {"values": out}
    if d.get("dt") is not None and alpha < 1:
        dt = num(d["dt"], "dt", exclusive_min=0)
        tau = -dt / math.log(1 - alpha)
        res.update({"time_constant_s": tau, "lag_to_63_percent_s": tau, "note": "alpha is per sample; the same alpha at a different frame rate is a different time constant. Derive it from the time constant: alpha = 1 - exp(-dt / tau)."})
    return res


def deadzone(d):
    z, e = num(d.get("zone"), "zone", minimum=0, maximum=0.999999), num(d.get("exponent", 1), "exponent", exclusive_min=0)
    out = []
    for x in nums(d.get("values"), "values"):
        s, q = (-1 if x < 0 else 1), abs(x)
        out.append(0 if q <= z else s * ((q - z) / (1 - z)) ** e)
    return {"values": out}


def velocity(d):
    dt = num(d.get("dt"), "dt", exclusive_min=0)
    xs = nums(d.get("values"), "values", 2)
    return {"velocity": [(b - a) / dt for a, b in zip(xs, xs[1:])]}


def one_euro(d):
    xs = nums(d.get("values"), "values", 2)
    rate = num(d.get("rate_hz", 120), "rate_hz", exclusive_min=0)
    fc_min = num(d.get("min_cutoff", 1.0), "min_cutoff", exclusive_min=0)
    beta = num(d.get("beta", 0.0), "beta", minimum=0)
    dcut = num(d.get("d_cutoff", 1.0), "d_cutoff", exclusive_min=0)
    dt = 1.0 / rate

    def alpha(fc):
        tau = 1.0 / (2 * math.pi * fc)
        return 1.0 / (1.0 + tau / dt)
    xp, dxp, out = xs[0], 0.0, [xs[0]]
    for x in xs[1:]:
        dx = (x - xp) / dt
        dxh = dxp + alpha(dcut) * (dx - dxp)
        fc = fc_min + beta * abs(dxh)
        xh = out[-1] + alpha(fc) * (x - out[-1])
        out.append(xh)
        xp, dxp = x, dxh
    res = {"values": out, "rate_hz": rate}
    # jitter at rest: standard deviation of the first stationary stretch (values within 1 percent of range of the median of the head)
    head = xs[: max(3, len(xs) // 10)]
    res["rest_jitter_raw"] = statistics.pstdev(head)
    res["rest_jitter_filtered"] = statistics.pstdev(out[: len(head)])
    # lag at speed: delay (in samples) that best aligns the filtered track with the raw one
    best, best_err = 0, float("inf")
    for lag in range(0, min(40, len(xs) - 2)):
        err = statistics.fmean((out[i] - xs[i - lag]) ** 2 for i in range(lag, len(xs)))
        if err < best_err:
            best, best_err = lag, err
    res["lag_ms_at_best_alignment"] = best * dt * 1000.0
    res["note"] = "Lower min_cutoff removes more jitter at rest; higher beta cuts lag during fast moves. Tune min_cutoff on a held pointer, then raise beta until the lag at speed is acceptable."
    return res


def attack_release(d):
    xs = nums(d.get("values"), "values")
    dt = num(d.get("dt", 1 / 60), "dt", exclusive_min=0)
    ta, tr = num(d.get("attack_s", 0.02), "attack_s", minimum=0), num(d.get("release_s", 0.25), "release_s", minimum=0)
    aa = 1.0 if ta == 0 else 1 - math.exp(-dt / ta)
    ar = 1.0 if tr == 0 else 1 - math.exp(-dt / tr)
    on, off = d.get("on"), d.get("off")
    y, out, gate, gates, toggles = xs[0], [], False, [], 0
    for x in xs:
        a = aa if x > y else ar
        y = y + a * (x - y)
        out.append(y)
        if on is not None and off is not None:
            if not gate and y >= on:
                gate, toggles = True, toggles + 1
            elif gate and y <= off:
                gate, toggles = False, toggles + 1
            gates.append(gate)
    res = {"values": out, "attack_alpha": aa, "release_alpha": ar,
           "delay_to_63_percent_attack_ms": ta * 1000.0, "delay_to_63_percent_release_ms": tr * 1000.0}
    if gates:
        res.update({"gate": gates, "gate_toggles": toggles})
    return res


def envelope(d):
    sr = num(d.get("sample_rate"), "sample_rate", exclusive_min=0)
    raw = d.get("samples")
    if not isinstance(raw, list) or not raw:
        raise ValueError("samples must be a non-empty array")
    if isinstance(raw[0], list):
        chans = [nums(c, "samples[channel]") for c in raw]
        n = min(len(c) for c in chans)
        mode = d.get("channels", "mean")
        mono = [statistics.fmean(c[i] for c in chans) if mode == "mean" else chans[int(mode)][i] for i in range(n)]
    else:
        mono = nums(raw, "samples")
    win = max(1, int(round(num(d.get("window_ms", 20), "window_ms", exclusive_min=0) * sr / 1000.0)))
    hop = max(1, int(round(num(d.get("hop_ms", 10), "hop_ms", exclusive_min=0) * sr / 1000.0)))
    origin = num(d.get("origin_s", 0), "origin_s")
    times, rms = [], []
    for start in range(0, max(1, len(mono) - win + 1), hop):
        seg = mono[start:start + win]
        rms.append(math.sqrt(sum(v * v for v in seg) / len(seg)))
        times.append(origin + (start + win / 2.0) / sr)  # the window centre carries the timestamp
    onset = [0.0] + [max(0.0, b - a) for a, b in zip(rms, rms[1:])]
    signed = [0.0] + [b - a for a, b in zip(rms, rms[1:])]
    thr = num(d.get("onset_threshold", 0.05), "onset_threshold", minimum=0)
    sep = num(d.get("min_separation_ms", 120), "min_separation_ms", minimum=0) / 1000.0
    peaks, last = [], -1e9
    for i in range(1, len(onset) - 1):
        if onset[i] >= thr and onset[i] >= onset[i - 1] and onset[i] > onset[i + 1] and times[i] - last >= sep:
            peaks.append({"time_s": times[i], "strength": onset[i]})
            last = times[i]
    return {"window_samples": win, "hop_samples": hop, "hop_s": hop / sr, "times_s": times, "rms": rms, "signed_difference": signed, "onset_strength": onset, "onsets": peaks,
            "note": "RMS over a window is neither loudness nor importance; a longer window smooths more and places onsets later by about half a window."}


DISPATCH = {"frame-pacing": frame_pacing, "ema": ema, "deadzone": deadzone, "velocity": velocity, "one-euro": one_euro, "attack-release": attack_release, "envelope": envelope}


def _self_test():
    import json
    checks = []
    r = frame_pacing({"timestamps": [0, .016, .032, .048]})
    checks.append(("original fixture: about 62 fps", 60 < r["fps"] < 65, r["fps"]))
    ts = [0.0]
    for i in range(1, 121):
        ts.append(ts[-1] + (1 / 60 if i % 40 else 3 / 60))
    r = frame_pacing({"timestamps": ts, "refresh_hz": 60})
    checks.append(("three skipped refreshes are counted as dropped vsyncs", r["dropped_vsyncs"] == 6, r["dropped_vsyncs"]))
    j = [0.0]
    for i in range(1, 241):
        j.append(j[-1] + (2 / 60 if i % 2 else 3 / 60))
    r = frame_pacing({"timestamps": j, "refresh_hz": 60})
    checks.append(("alternating 2 and 3 refresh frames are reported as judder", any(f["code"] == "judder" for f in r["findings"]), [f["code"] for f in r["findings"]]))
    s = frame_pacing({"timestamps": [0, .016, .032, .45, .466]})
    checks.append(("a 418 ms gap is a FAIL stall", s["status"] == "FAIL", s["longest_stall_ms"]))
    e = ema({"values": [0, 1, 1, 1, 1], "alpha": 0.5, "dt": 1 / 60})
    checks.append(("EMA alpha 0.5 at 60 Hz has a 24 ms time constant", abs(e["time_constant_s"] - (1 / 60) / math.log(2)) < 1e-12 and abs(e["values"][1] - 0.5) < 1e-12, e["time_constant_s"]))
    checks.append(("deadzone keeps sign and zeroes the centre", deadzone({"values": [-0.5, 0.05, 0.5], "zone": 0.1, "exponent": 1})["values"][1] == 0 and deadzone({"values": [-0.55, 0.55], "zone": 0.1})["values"][0] < 0, ""))
    checks.append(("velocity of a ramp is constant", all(abs(v - 60.0) < 1e-9 for v in velocity({"values": [0, 1, 2, 3], "dt": 1 / 60})["velocity"]), ""))
    noisy = [0.5 + (0.02 if i % 2 else -0.02) for i in range(60)] + [0.5 + 0.02 * ((i % 2) * 2 - 1) + i * 0.05 for i in range(60)]
    o = one_euro({"values": noisy, "rate_hz": 120, "min_cutoff": 1.0, "beta": 0.0})
    checks.append(("one-euro filter reduces jitter at rest", o["rest_jitter_filtered"] < 0.5 * o["rest_jitter_raw"], (o["rest_jitter_raw"], o["rest_jitter_filtered"])))
    ar = attack_release({"values": [0, 1, 1, 0.9] + [0] * 40, "dt": 0.01, "attack_s": 0.01, "release_s": 0.1, "on": 0.6, "off": 0.3})
    checks.append(("attack rises faster than release falls and the gate toggles on then off", ar["values"][1] > 0.6 and ar["gate_toggles"] == 2, ar["gate_toggles"]))
    sr = 8000
    sig = [0.0] * sr + [0.8 if (i // 4) % 2 else -0.8 for i in range(sr // 2)] + [0.0] * sr
    en = envelope({"samples": sig, "sample_rate": sr, "window_ms": 20, "hop_ms": 10, "min_separation_ms": 100, "onset_threshold": 0.1, "origin_s": 2.0})
    checks.append(("one onset is found near 3.0 s on the shifted timeline", len(en["onsets"]) == 1 and abs(en["onsets"][0]["time_s"] - 3.0) < 0.03, en["onsets"]))
    checks.append(("a constant-amplitude square wave has an RMS of 0.8", abs(max(en["rms"]) - 0.8) < 1e-9, max(en["rms"])))
    sys.stdout.write(json.dumps({"tool": TOOL, "self_test": "PASS" if all(c[1] for c in checks) else "FAIL",
                                 "checks": [{"name": n, "pass": bool(ok), "detail": dd} for n, ok, dd in checks]}, indent=2, default=str) + "\n")
    return 0 if all(c[1] for c in checks) else 1


def main():
    ap = argparse.ArgumentParser(prog=TOOL, description=PURPOSE, epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=MODES, default="frame-pacing")
    ap.add_argument("--input", help="JSON input path")
    ap.add_argument("--output", help="write the JSON report here as well as printing it")
    ap.add_argument("--force", action="store_true", help="allow --output to replace an existing file")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    a = ap.parse_args()
    if a.self_test:
        return _self_test()
    if not a.input:
        ap.error("provide --input FILE or --self-test")
    res = DISPATCH[a.mode](load_json(a.input))
    res = {"tool": TOOL, "mode": a.mode, "status": res.get("status", "PASS"), **res}
    emit(res, a.output, a.force, [a.input])
    return 1 if res["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
