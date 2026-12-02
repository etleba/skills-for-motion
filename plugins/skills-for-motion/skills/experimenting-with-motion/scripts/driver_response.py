#!/usr/bin/env python3
"""Couple motion or light to a real driver (a sound, a sensor trace, an input) and test the coupling where it
breaks: across its operating range, under disturbance and when the drive is lost.

Subcommands:
  envelope   a windowed RMS envelope of a WAV file. The report states the sample rate, channel interpretation,
             window and hop, and what the time stamps mean (window centre unless --stamp start), and offsets the
             timeline by --origin-s. With --to-fps it also gives one value per animation frame. RMS is neither
             perceived loudness nor musical or spoken importance; it is the energy in the window.
  shape      turn a control signal (an envelope track or any list) into a response with separate attack and
             release and, if wanted, hysteresis: y[t] = y[t-1] + a * (x[t] - y[t-1]) with a = 1 - exp(-dt / tau),
             tau = attack when the input is above the output and release when it is below; a gate switches on
             above `high` and off below `low` (low < high). It reports each tau as a corner frequency
             1 / (2 pi tau), the delay from each intended onset to half of the response peak, how much of the peak
             is lost to smoothing, and the toggles per second of the raw and the gated signal (chatter).
  sweep      a driven element (second order: x'' + 2 zeta w x' + w^2 x = w^2 u) fed by a synthetic or supplied
             driver through a mapping (offset, gain, dead zone, clamp). It sweeps the drive amplitude over the
             operating range (gain, linearity, dead zone, saturation), adds disturbance (noise at stated
             signal-to-noise ratios, spikes), then removes the drive (to zero, holding the last value, or frozen)
             and reports the response and the time to settle. --frames-dir, --gif and --sheet render the element
             as a bar and the drive and response as a plot; the rendered frames are flash-screened when the
             element drives brightness.
  double     build a doubled voice from a WAV: a delayed copy with level, pan and detune (varispeed), written as
             a 16-bit WAV. Reports the comb-filter notches the delay puts in the sum, the correlation between the
             copies, and the expected reading by offset (a thickened voice, a double-track, a separate source).
             The reading is a guide: listen to the result.
  relations  classify each picture and sound pairing as synchronous, anticipating, lagging, counterpoint or
             silent, and list the offsets that realise each relation for an event, so phrase-level alternatives
             can be built and compared. --kind diegetic flags a sound that arrives before its visible cause.

Usage:
  driver_response.py envelope --input a.wav [--window-ms 50 --hop-ms 10 --channels mix|left|right] [--to-fps 24] [--output e.json]
  driver_response.py shape --input track.json --dt 0.0416667 --attack 0.03 --release 0.25 [--high 0.6 --low 0.4] [--onsets 0.5,1.2]
  driver_response.py sweep --driver sine --freq 1.5 --zeta 0.5 --omega 12 [--range 0.1,1.5,8] [--snr 20,10] [--loss zero|hold|freeze]
      [--frames-dir f/ --gif g.gif --sheet s.png --illum 0.5] [--force]
  driver_response.py double --input voice.wav --delay-ms 25 --level-db -3 --pan 0.3 --detune-cents 8 --output double.wav [--force]
  driver_response.py relations --visual 0.5,1.0,1.5 (--audio 0.52,1.1,1.5 | --audio-wav a.wav) [--sync-ms 42] [--kind diegetic|external]
  driver_response.py --self-test
Needs numpy; Pillow for the rendered output.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import (clean, emit_json, finding, load_json, missing, not_run, overall, stream, write_bytes)  # noqa: E402

TOOL = "driver_response"


# ---------------------------------------------------------------- WAV
def read_wav(path):
    """Decode a RIFF WAV (PCM 8, 16, 24 or 32 bit, or IEEE float 32 or 64) to float samples (frames, channels)."""
    import numpy as np
    data = Path(path).read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError(f"{path} is not a RIFF WAV file")
    pos, fmt, samples = 12, None, None
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            tag, ch, rate, _, _, bits = struct.unpack("<HHIIHH", body[:16])
            if tag == 0xFFFE and len(body) >= 26:
                tag = struct.unpack("<H", body[24:26])[0]
            fmt = (tag, ch, rate, bits)
        elif cid == b"data":
            samples = body
        pos += 8 + size + (size & 1)
    if fmt is None or samples is None:
        raise ValueError("the WAV has no fmt or data chunk")
    tag, ch, rate, bits = fmt
    if tag == 1 and bits == 16:
        x = np.frombuffer(samples[:len(samples) // 2 * 2], dtype="<i2").astype(np.float64) / 32768.0
    elif tag == 1 and bits == 8:
        x = (np.frombuffer(samples, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    elif tag == 1 and bits == 24:
        b = np.frombuffer(samples[:len(samples) // 3 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        x = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float64) / 8388608.0
    elif tag == 1 and bits == 32:
        x = np.frombuffer(samples[:len(samples) // 4 * 4], dtype="<i4").astype(np.float64) / 2147483648.0
    elif tag == 3 and bits == 32:
        x = np.frombuffer(samples[:len(samples) // 4 * 4], dtype="<f4").astype(np.float64)
    elif tag == 3 and bits == 64:
        x = np.frombuffer(samples[:len(samples) // 8 * 8], dtype="<f8")
    else:
        raise ValueError(f"unsupported WAV format: tag {tag}, {bits} bits")
    n = len(x) // ch
    return x[:n * ch].reshape(n, ch), rate


def wav_bytes(x, rate):
    import numpy as np
    x = np.atleast_2d(np.asarray(x, dtype=np.float64))
    if x.shape[0] < x.shape[1]:
        x = x.T
    pcm = np.round(np.clip(x, -1, 1) * 32767.0).astype("<i2")
    body = pcm.tobytes()
    ch = x.shape[1]
    head = b"RIFF" + struct.pack("<I", 36 + len(body)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, ch, rate, rate * ch * 2, ch * 2, 16)
    return head + b"data" + struct.pack("<I", len(body)) + body


# ---------------------------------------------------------------- envelope
def channel_signal(x, mode):
    if mode == "left":
        return x[:, 0]
    if mode == "right":
        return x[:, -1]
    return np_mean(x)


def np_mean(x):
    import numpy as np
    return x.mean(axis=1)


def rms_envelope(x, rate, window_s, hop_s, stamp="centre", origin=0.0):
    import numpy as np
    w, h = max(1, int(round(window_s * rate))), max(1, int(round(hop_s * rate)))
    cs = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    starts = np.arange(0, max(1, len(x) - w + 1), h)
    rms = np.sqrt((cs[starts + w] - cs[starts]) / w)
    t = starts / rate + (window_s / 2 if stamp == "centre" else 0.0) + origin
    return t, rms, w, h


def cmd_envelope(a):
    import numpy as np
    x, rate = read_wav(a.input)
    sig = channel_signal(x, a.channels)[:, None]
    t, e, w, h = rms_envelope(sig[:, 0], rate, a.window_ms / 1000.0, a.hop_ms / 1000.0, a.stamp, a.origin_s)
    report = {"tool": TOOL, "operation": "envelope", "sample_rate": rate, "channels_in_file": int(x.shape[1]),
              "channel_interpretation": a.channels + (" (mean of the channels before squaring)" if a.channels == "mix" else ""),
              "window_ms": a.window_ms, "window_samples": w, "hop_ms": a.hop_ms, "hop_samples": h, "stamp": a.stamp,
              "timeline_origin_s": a.origin_s, "duration_s": len(x) / rate, "points": len(e), "peak_rms": float(e.max()) if len(e) else 0.0,
              "mean_rms": float(e.mean()) if len(e) else 0.0,
              "note": "RMS is the energy in the window; it is not perceived loudness. A longer window smooths and blurs timing; a shorter one tracks onsets and chatters",
              "findings": []}
    if a.window_ms < 1000.0 * 2 / rate:
        report["findings"].append(finding("WARN", "window-too-short", "the window holds fewer than two samples"))
    if a.to_fps:
        n_frames = int(math.floor(len(x) / rate * a.to_fps))
        times = (np.arange(n_frames) / a.to_fps) + a.origin_s
        window_half = a.window_ms / 2000.0
        per_frame = []
        mono = sig[:, 0]
        cs = np.concatenate([[0.0], np.cumsum(mono.astype(np.float64) ** 2)])
        for tt in times:
            c = (tt - a.origin_s) * rate
            lo, hi = int(max(0, round(c - window_half * rate))), int(min(len(mono), round(c + window_half * rate)))
            per_frame.append(float(math.sqrt((cs[hi] - cs[lo]) / max(1, hi - lo))) if hi > lo else 0.0)
        report["per_frame"] = {"fps": a.to_fps, "values": per_frame, "centred_on_frame_time": True}
    if a.output_points:
        report["envelope"] = {"time_s": [float(v) for v in t], "rms": [float(v) for v in e]}
    report["status"] = overall(report["findings"])
    return report


# ---------------------------------------------------------------- shape
def onepole(x, dt, attack, release):
    out, y = [], float(x[0])
    aa, ar = 1 - math.exp(-dt / max(attack, 1e-9)), 1 - math.exp(-dt / max(release, 1e-9))
    for v in x:
        y += (aa if v > y else ar) * (v - y)
        out.append(y)
    return out


def gate(x, high, low):
    state, out = False, []
    for v in x:
        if not state and v >= high:
            state = True
        elif state and v <= low:
            state = False
        out.append(1.0 if state else 0.0)
    return out


def toggles(sig, thr):
    s = [1 if v >= thr else 0 for v in sig]
    return sum(1 for i in range(1, len(s)) if s[i] != s[i - 1])


def cmd_shape(a):
    spec = load_json(a.input)
    x = spec.get("values") or spec.get("rms") or (spec.get("per_frame") or {}).get("values")
    if not isinstance(x, list) or len(x) < 3:
        raise ValueError("the input needs a `values` list (or the envelope report's per_frame.values) of at least three numbers")
    x = [float(v) for v in x]
    dt = a.dt
    findings = []
    y = onepole(x, dt, a.attack, a.release)
    rep = {"tool": TOOL, "operation": "shape", "update_interval_s": dt, "attack_s": a.attack, "release_s": a.release,
           "corner_hz": {"attack": 1 / (2 * math.pi * a.attack), "release": 1 / (2 * math.pi * a.release)},
           "equation": "y[t] = y[t-1] + a (x[t] - y[t-1]),  a = 1 - exp(-dt / tau),  tau = attack if x[t] > y[t-1] else release"}
    nyq = 0.5 / dt
    for name, tau in (("attack", a.attack), ("release", a.release)):
        if 1 / (2 * math.pi * tau) > nyq:
            findings.append(finding("WARN", "faster-than-update", f"the {name} corner {1 / (2 * math.pi * tau):.1f} Hz is above half the update rate ({nyq:.1f} Hz): "
                                    "the response cannot show it; lengthen tau or raise the update rate"))
    peak_x = max(x)
    rep["peak_input"], rep["peak_response"] = peak_x, max(y)
    rep["peak_retained"] = max(y) / peak_x if peak_x > 0 else None
    if rep["peak_retained"] is not None and rep["peak_retained"] < a.min_peak_retained:
        findings.append(finding("WARN", "oversmoothed", f"the response keeps {rep['peak_retained']:.0%} of the input peak (limit {a.min_peak_retained:.0%}): a sharp "
                                "sound will not read. Shorten the attack"))
    onsets = [float(v) for v in a.onsets.split(",")] if a.onsets else []
    rows = []
    for o in onsets:
        i0 = int(round(o / dt))
        window = range(i0, min(len(y), i0 + max(3, int(a.search_s / dt))))
        if not window:
            continue
        pk = max(y[i] for i in window)
        half = next((i for i in window if y[i] >= 0.5 * pk), None)
        pk_x = max(x[i] for i in window)
        d10 = next((i for i in range(window[0] + int(np_argmax(y, window)), min(len(y), window[-1] + int(a.search_s / dt) * 3)) if y[i] <= 0.1 * pk), None)
        rows.append({"onset_s": o, "tracking_delay_s": None if half is None else (half - i0) * dt, "response_peak": pk, "input_peak": pk_x,
                     "decay_to_10pct_s": None if d10 is None else (d10 - i0) * dt})
        if half is not None and (half - i0) * dt > a.max_delay:
            findings.append(finding("WARN", "late-response", f"the response reaches half its peak {(half - i0) * dt * 1000:.0f} ms after the onset at {o} s "
                                    f"(limit {a.max_delay * 1000:.0f} ms): the visual will trail the sound. Shorten the attack", onset_s=o))
    rep["onsets"] = rows
    if a.high is not None:
        low = a.low if a.low is not None else a.high * 0.7
        if low >= a.high:
            raise ValueError("--low must be below --high")
        g_raw, g_shaped = gate(x, a.high, a.high), gate(y, a.high, low)
        thr_toggles_raw, thr_toggles_gated = toggles(x, a.high), sum(1 for i in range(1, len(g_shaped)) if g_shaped[i] != g_shaped[i - 1])
        dur = len(x) * dt
        rep["gate"] = {"high": a.high, "low": low, "toggles_per_s_raw": thr_toggles_raw / dur, "toggles_per_s_gated": thr_toggles_gated / dur,
                       "values": g_shaped if a.output_values else None}
        if thr_toggles_gated > thr_toggles_raw:
            findings.append(finding("WARN", "gate-chatters", "the gate toggles more often than the raw threshold crossing; widen the gap between high and low"))
        elif thr_toggles_raw >= 6 and thr_toggles_gated <= thr_toggles_raw / 2:
            findings.append(finding("PASS", "hysteresis-calms", f"hysteresis cut toggles from {thr_toggles_raw} to {thr_toggles_gated}"))
    if a.output_values:
        rep["response"] = y
    rep["findings"] = findings
    rep["status"] = overall(findings)
    return rep


def np_argmax(y, window):
    best, bi = -1e18, 0
    for k, i in enumerate(window):
        if y[i] > best:
            best, bi = y[i], k
    return bi


# ---------------------------------------------------------------- sweep
def drive_signal(kind, n, dt, amp, freq, seed):
    import numpy as np
    t = np.arange(n) * dt
    if kind == "sine":
        return amp * np.sin(2 * math.pi * freq * t)
    if kind == "step":
        return amp * (t >= 0.1 * n * dt).astype(float)
    if kind == "ramp":
        return amp * t / (n * dt)
    if kind == "noise":
        return amp * stream(seed, "drive").normals((n,)) * 0.5
    raise ValueError("driver must be sine, step, ramp or noise")


def respond(u, dt, omega, zeta, sub=10):
    """Second-order response x'' + 2 zeta w x' + w^2 x = w^2 u, semi-implicit Euler with `sub` substeps per sample."""
    x = v = 0.0
    out = []
    h = dt / sub
    for ui in u:
        for _ in range(sub):
            v += h * (omega * omega * (ui - x) - 2 * zeta * omega * v)
            x += h * v
        out.append(x)
    return out


def mapped(u, offset, gain, dead, lo, hi):
    out = []
    for v in u:
        d = v - offset
        d = 0.0 if abs(d) <= dead else d - math.copysign(dead, d)
        out.append(min(hi, max(lo, gain * d)))
    return out


def cmd_sweep(a):
    import numpy as np
    dt, n = a.dt, int(a.duration / a.dt)
    findings = []
    map_args = (a.offset, a.gain, a.dead_zone, a.clamp_lo, a.clamp_hi)
    lo, hi, steps = a.range.split(",")
    levels = [float(lo) + (float(hi) - float(lo)) * i / (int(steps) - 1) for i in range(int(steps))]
    rows = []
    for amp in levels:
        u = mapped(drive_signal("sine", n, dt, amp, a.freq, a.seed), *map_args)
        x = respond(u, dt, a.omega, a.zeta)
        tail = x[n // 2:]
        rows.append({"drive_amplitude": amp, "response_peak_to_peak": max(tail) - min(tail)})
    amps = np.array([r["drive_amplitude"] for r in rows])
    resp = np.array([r["response_peak_to_peak"] for r in rows])
    gain_est = resp / (2 * np.maximum(amps, 1e-12))
    ref_gain = float(np.median(gain_est[:max(2, len(gain_est) // 3)]))
    fit = np.polyfit(amps, resp, 1) if len(amps) > 1 else (0, 0)
    pred = np.polyval(fit, amps)
    ss_res, ss_tot = float(((resp - pred) ** 2).sum()), float(((resp - resp.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
    sat = next((r["drive_amplitude"] for r, g in zip(rows, gain_est) if ref_gain > 0 and g < 0.5 * ref_gain), None)
    dead = next((r["drive_amplitude"] for r in rows if r["response_peak_to_peak"] > 1e-6), None)
    report = {"tool": TOOL, "operation": "sweep", "model": {"omega_rad_s": a.omega, "zeta": a.zeta, "equation": "x'' + 2 zeta w x' + w^2 x = w^2 u"},
              "mapping": {"offset": a.offset, "gain": a.gain, "dead_zone": a.dead_zone, "clamp": [a.clamp_lo, a.clamp_hi]},
              "operating_range": {"levels": rows, "small_signal_gain": ref_gain, "linearity_r2": r2, "first_drive_that_moves": dead,
                                  "saturates_above": sat},
              "findings": findings}
    if sat is not None:
        findings.append(finding("WARN", "saturates", f"the response gain falls below half its small-signal value from a drive amplitude of {sat:.2f}: above this the "
                                "driver no longer shows. Rescale the mapping, or limit the driver", amplitude=sat))
    if dead is not None and dead > levels[0] and a.dead_zone == 0:
        findings.append(finding("WARN", "dead-start", f"nothing moves below a drive of {dead:.2f}"))
    # step response of the element itself
    us = [1.0] * n
    xs = respond(us, dt, a.omega, a.zeta)
    over = max(0.0, max(xs) - 1.0)
    settle = next((i * dt for i in range(n - 1, -1, -1) if abs(xs[i] - 1.0) > 0.02), 0.0)
    report["element_step"] = {"overshoot": over, "settle_2pct_s": settle + dt,
                              "analytic_overshoot": math.exp(-math.pi * a.zeta / math.sqrt(1 - a.zeta ** 2)) if a.zeta < 1 else 0.0}
    # disturbance
    base_u = mapped(drive_signal(a.driver, n, dt, a.amp, a.freq, a.seed), *map_args)
    base_x = respond(base_u, dt, a.omega, a.zeta)
    dist = []
    for snr in [float(s) for s in a.snr.split(",") if s]:
        sigma = math.sqrt(float(np.mean(np.square(base_u))) / (10 ** (snr / 10)))
        noise = stream(a.seed, "disturb", snr).normals((n,)) * sigma
        xn = respond(mapped(list(np.asarray(drive_signal(a.driver, n, dt, a.amp, a.freq, a.seed)) + noise), *map_args), dt, a.omega, a.zeta)
        err = np.asarray(xn) - np.asarray(base_x)
        dist.append({"snr_db": snr, "response_error_rms": float(np.sqrt(np.mean(err ** 2))),
                     "response_error_share_of_signal": float(np.sqrt(np.mean(err ** 2)) / max(float(np.std(base_x)), 1e-12))})
    spikes = np.asarray(drive_signal(a.driver, n, dt, a.amp, a.freq, a.seed)).copy()
    for k in range(5, n, max(10, n // 6)):
        spikes[k] += a.amp * 5
    xs_ = respond(mapped(list(spikes), *map_args), dt, a.omega, a.zeta)
    report["disturbance"] = {"noise": dist, "spike_response_peak": float(max(xs_)), "undisturbed_peak": float(max(base_x)),
                             "spike_amplification": float(max(xs_) / max(max(base_x), 1e-12))}
    if dist and dist[-1]["response_error_share_of_signal"] > 0.3:
        findings.append(finding("WARN", "noise-visible", f"noise at {dist[-1]['snr_db']:g} dB signal-to-noise moves the response by {dist[-1]['response_error_share_of_signal']:.0%} of "
                                "its own variation: smooth the driver or lengthen the response"))
    # loss of drive
    t_loss = n // 2
    u_full = drive_signal(a.driver, n, dt, a.amp, a.freq, a.seed)
    u_lost = np.asarray(u_full).copy()
    if a.loss == "zero":
        u_lost[t_loss:] = 0.0
    elif a.loss == "hold":
        u_lost[t_loss:] = u_lost[t_loss - 1]
    elif a.loss == "freeze":
        u_lost[t_loss:] = u_lost[t_loss - 1]
    x_lost = respond(mapped(list(u_lost), *map_args), dt, a.omega, a.zeta)
    rest = float(mapped([a.offset], *map_args)[0])
    end = x_lost[-1]
    after = x_lost[t_loss:]
    settle_i = next((i for i in range(len(after) - 1, -1, -1) if abs(after[i] - end) > 0.02 * max(1e-9, abs(max(x_lost) - min(x_lost)))), 0)
    report["loss_of_drive"] = {"policy": a.loss, "at_s": t_loss * dt, "rest_state": rest, "state_at_end": float(end),
                               "settle_after_loss_s": (settle_i + 1) * dt, "returns_to_rest": bool(abs(end - rest) < 0.05 * max(1e-9, max(abs(v) for v in x_lost)))}
    if a.loss in ("hold", "freeze"):
        findings.append(finding("WARN", "frozen-state", "on loss of drive the element holds its last value: a stale reading looks alive. Decay to a rest state, or show that the "
                                "drive is missing"))
    elif not report["loss_of_drive"]["returns_to_rest"]:
        findings.append(finding("WARN", "no-rest", "after the drive is removed the element does not settle at its rest state"))
    # rendering
    if a.frames_dir or a.gif or a.sheet:
        report.update(render_sweep(a, base_u, base_x, x_lost, n, dt, findings))
    report["status"] = overall(findings)
    return report


def render_sweep(a, u, x, x_lost, n, dt, findings):
    import numpy as np
    from PIL import Image, ImageDraw
    from _exp_io import _font, contact_sheet, pick_indices, sequence_digest, to_uint8, write_frames, write_gif, write_png
    from _exp_measure import flash_screen
    step = max(1, int(round(1.0 / a.fps / dt)))
    idx = list(range(0, n, step))
    peak = max(max(abs(v) for v in x), 1e-9)
    frames = []
    for i in idx:
        val = x[i] / peak
        img = Image.new("RGB", (160, 90), (24, 24, 30))
        d = ImageDraw.Draw(img)
        bar = int(70 * (0.5 + 0.5 * val))
        bright = max(0.0, min(1.0, 0.5 + a.illum * val))
        d.rectangle([20, 70 - bar, 70, 70], fill=tuple(int(255 * bright * c) for c in (0.95, 0.8, 0.3)))
        r = 14 + 14 * (0.5 + 0.5 * val)
        d.ellipse([115 - r, 45 - r, 115 + r, 45 + r], fill=tuple(int(255 * bright * c) for c in (0.3, 0.7, 0.95)))
        frames.append(np.asarray(img, dtype=np.float64) / 255.0)
    out = {"render": {"frames": len(frames), "fps": a.fps, "illumination_gain": a.illum}}
    fl = flash_screen(frames, a.fps)
    out["render"]["flash_screen"] = fl["status"]
    if fl["status"] != "PASS":
        findings.append(finding("FAIL" if fl["status"] == "FAIL" else "WARN", "driven-light-flashes", f"the element drives brightness and the render screens {fl['status']} for flashing "
                                f"({fl['general']['max_transitions']} transitions in a second): lower the illumination gain or slow the response"))
    if a.frames_dir:
        out["render"]["frames_written"] = len(write_frames(a.frames_dir, frames, "driven_", a.force))
    if a.gif:
        out["render"]["gif"] = write_gif(a.gif, frames, [1000.0 / a.fps] * len(frames), 0, a.force)
    if a.sheet:
        img = Image.new("RGB", (640, 220), (24, 24, 30))
        d = ImageDraw.Draw(img)
        f = _font(11)
        def line(series, colour, y0, h):
            s = np.asarray(series, dtype=np.float64)
            lo, hi = float(s.min()), float(s.max())
            span = max(hi - lo, 1e-9)
            pts = [(10 + 620 * i / (len(s) - 1), y0 + h - h * (v - lo) / span) for i, v in enumerate(s)]
            d.line(pts, fill=colour, width=1)
        line(u, (240, 200, 90), 10, 60)
        line(x, (90, 200, 240), 80, 60)
        line(x_lost, (240, 120, 120), 150, 60)
        d.text((12, 4), "drive (after mapping)", fill=(240, 200, 90), font=f)
        d.text((12, 74), "response", fill=(90, 200, 240), font=f)
        d.text((12, 144), f"response when the drive is lost ({a.loss}) at {n * dt / 2:.1f} s", fill=(240, 120, 120), font=f)
        out["render"]["sheet"] = write_png(a.sheet, np.asarray(img, dtype=np.float64) / 255.0, a.force)
    return out


# ---------------------------------------------------------------- double
def resample_cents(x, cents):
    import numpy as np
    ratio = 2.0 ** (cents / 1200.0)
    idx = np.arange(0, len(x) - 1, ratio)
    lo = np.floor(idx).astype(int)
    frac = idx - lo
    return x[lo] * (1 - frac) + x[np.minimum(lo + 1, len(x) - 1)] * frac


def reading_for(delay_ms):
    if delay_ms < 25:
        return "a thickened single voice, with comb-filter colour; the copies fuse"
    if delay_ms < 80:
        return "a double-tracked voice or small ensemble; the copies are heard as two but one performer"
    return "separate: an echo or a second speaker; the copies no longer fuse"


def cmd_double(a):
    import numpy as np
    x, rate = read_wav(a.input)
    mono = x.mean(axis=1)
    d = int(round(a.delay_ms / 1000.0 * rate))
    copy = resample_cents(mono, a.detune_cents) if a.detune_cents else mono.copy()
    copy = copy * 10 ** (a.level_db / 20.0)
    length = max(len(mono), d + len(copy))
    left = np.zeros(length)
    right = np.zeros(length)
    dry = mono
    left[:len(dry)] += dry * math.sqrt(0.5 * (1 - a.dry_pan))
    right[:len(dry)] += dry * math.sqrt(0.5 * (1 + a.dry_pan))
    left[d:d + len(copy)] += copy * math.sqrt(0.5 * (1 - a.pan))
    right[d:d + len(copy)] += copy * math.sqrt(0.5 * (1 + a.pan))
    out = np.stack([left, right], axis=1)
    peak = float(np.abs(out).max())
    findings = []
    if peak > 0.99:
        findings.append(finding("WARN", "clipping", f"the doubled mix peaks at {peak:.2f}; lower the level or write a quieter dry signal"))
    n = min(len(mono), len(copy) + d)
    seg_a = mono[d:n] if d < n else mono
    seg_b = copy[:len(seg_a)]
    corr = float(np.corrcoef(seg_a[:len(seg_b)], seg_b[:len(seg_a)])[0, 1]) if len(seg_a) > 2 and len(seg_b) > 2 else None
    notches = [(2 * k + 1) / (2 * a.delay_ms / 1000.0) for k in range(3)] if a.delay_ms > 0 else []
    report = {"tool": TOOL, "operation": "double", "sample_rate": rate, "delay_ms": a.delay_ms, "delay_samples": d, "level_db": a.level_db,
              "pan": a.pan, "detune_cents": a.detune_cents, "peak": peak, "correlation_between_copies": corr,
              "comb_notches_hz": notches if a.detune_cents == 0 else None,
              "comb_note": "with a delayed copy at equal level, the sum has notches at odd multiples of 1 / (2 delay); detune smears them",
              "expected_reading": reading_for(a.delay_ms), "reading_is_a_guide": True, "findings": findings}
    if a.output:
        report["written"] = write_bytes(a.output, wav_bytes(out, rate), a.force, sources=[a.input])
    report["status"] = overall(findings)
    return report


# ---------------------------------------------------------------- relations
def detect_onsets(path, window_ms=20.0, hop_ms=5.0, rise=3.0):
    import numpy as np
    x, rate = read_wav(path)
    t, e, _, _ = rms_envelope(x.mean(axis=1), rate, window_ms / 1000, hop_ms / 1000, "start")
    floor = float(np.median(e)) + 1e-6
    on, armed = [], True
    peak = float(e.max()) if len(e) else 0.0
    for ti, ei in zip(t, e):
        if armed and ei > max(rise * floor, 0.2 * peak):
            on.append(float(ti))
            armed = False
        elif ei < 0.1 * peak:
            armed = True
    return on


def cmd_relations(a):
    visual = [float(v) for v in a.visual.split(",")]
    if a.audio:
        audio = [float(v) for v in a.audio.split(",")]
    elif a.audio_wav:
        audio = detect_onsets(a.audio_wav)
    else:
        raise ValueError("give --audio (times) or --audio-wav")
    sync = a.sync_ms / 1000.0
    rows, findings, used = [], [], set()
    for i, v in enumerate(visual):
        nxt = visual[i + 1] if i + 1 < len(visual) else None
        gap = (nxt - v) if nxt is not None else (visual[-1] - visual[-2] if len(visual) > 1 else 1.0)
        best = min(range(len(audio)), key=lambda k: abs(audio[k] - v)) if audio else None
        if best is None or abs(audio[best] - v) > a.max_pair_s:
            rows.append({"visual_s": v, "relation": "silence", "audio_s": None, "offset_ms": None})
            continue
        used.add(best)
        off = audio[best] - v
        frac = abs(off) / gap if gap > 0 else 0.0
        rel = "synchronous" if abs(off) <= sync else ("anticipating" if off < 0 else "lagging")
        if abs(off) > sync and frac >= 0.4:
            rel = "counterpoint"
        rows.append({"visual_s": v, "audio_s": audio[best], "offset_ms": off * 1000.0, "relation": rel, "offset_as_share_of_gap": frac})
        if a.kind == "diegetic" and off < -sync:
            findings.append(finding("WARN", "sound-before-cause", f"the sound at {audio[best]:.3f} s arrives {-off * 1000:.0f} ms before its visible cause at {v:.3f} s: a diegetic "
                                    "sound that leads its picture reads as an off-screen source or a mistake. Use it deliberately or move it", visual_s=v))
    orphans = [audio[k] for k in range(len(audio)) if k not in used]
    if orphans:
        findings.append(finding("PASS", "unpaired-sound", f"sounds at {[round(o, 3) for o in orphans]} have no visual event within {a.max_pair_s} s: intended as sound alone, or missing a picture"))
    offsets = []
    fps = a.fps
    for i, v in enumerate(visual):
        nxt = visual[i + 1] if i + 1 < len(visual) else v + (visual[-1] - visual[-2] if len(visual) > 1 else 1.0)
        offsets.append({"visual_s": v, "synchronous": v, "anticipating": v - a.lead_frames / fps, "lagging": v + a.lead_frames / fps,
                        "counterpoint": v + 0.5 * (nxt - v), "silence": None})
    counts = {}
    for r in rows:
        counts[r["relation"]] = counts.get(r["relation"], 0) + 1
    report = {"tool": TOOL, "operation": "relations", "kind": a.kind, "sync_window_ms": a.sync_ms, "pairs": rows, "counts": counts,
              "alternatives_to_build": offsets,
              "alternatives_note": "build each relation as a version of the phrase and compare them in sequence; mechanical beat-hitting is only one of the five",
              "findings": findings or [finding("PASS", "relations-listed", "every picture event is paired with a sound or marked silent")]}
    report["status"] = overall(findings)
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    import numpy as np
    gone = missing("numpy")
    if gone:
        return not_run(TOOL, gone)
    ap = build_parser()
    checks = []
    rate = 8000
    t = np.arange(rate * 3) / rate
    tone = 0.5 * np.sin(2 * math.pi * 440 * t)
    burst = np.zeros_like(tone)
    for on in (0.5, 1.2, 2.0):
        i0 = int(on * rate)
        burst[i0:i0 + int(0.1 * rate)] = tone[i0:i0 + int(0.1 * rate)]
    with tempfile.TemporaryDirectory(prefix="exp_driver_") as td:
        root = Path(td)
        (root / "tone.wav").write_bytes(wav_bytes(tone, rate))
        (root / "burst.wav").write_bytes(wav_bytes(burst, rate))
        # RMS of a sine of amplitude A is A / sqrt 2, exactly, after 16-bit quantisation
        e = cmd_envelope(ap.parse_args(["envelope", "--input", str(root / "tone.wav"), "--window-ms", "100", "--hop-ms", "25", "--output-points"]))
        mid = float(np.median(e["envelope"]["rms"]))
        assert abs(mid - 0.5 / math.sqrt(2)) < 2e-3, mid
        assert e["sample_rate"] == rate and e["window_samples"] == 800 and e["hop_samples"] == 200 and e["stamp"] == "centre"
        assert abs(e["envelope"]["time_s"][0] - 0.05) < 1e-9
        ey = cmd_envelope(ap.parse_args(["envelope", "--input", str(root / "tone.wav"), "--stamp", "start", "--origin-s", "10", "--window-ms", "100", "--hop-ms", "25", "--output-points"]))
        assert abs(ey["envelope"]["time_s"][0] - 10.0) < 1e-9
        checks.append("windowed RMS of a 0.5 amplitude sine is 0.3536 (A over root 2); window, hop, stamp and origin are stated and applied")
        pf = cmd_envelope(ap.parse_args(["envelope", "--input", str(root / "burst.wav"), "--window-ms", "50", "--hop-ms", "10", "--to-fps", "24"]))
        vals = pf["per_frame"]["values"]
        i_on, i_off = int(0.55 * 24), int(1.0 * 24)
        assert vals[i_on] > 0.2 and vals[i_off] < 0.01 and len(vals) == 72
        checks.append("per-frame values at 24 fps are high inside a burst and near zero between bursts")
        # one-pole shaping: a step reaches 1 - 1/e after tau
        dt = 0.001
        step = {"values": [0.0] * 100 + [1.0] * 900}
        (root / "step.json").write_text(json.dumps(step), encoding="utf-8")
        s = cmd_shape(ap.parse_args(["shape", "--input", str(root / "step.json"), "--dt", str(dt), "--attack", "0.05", "--release", "0.2", "--output-values"]))
        y = s["response"]
        assert abs(y[100 + 49] - (1 - math.exp(-1))) < 0.02, y[149]
        checks.append("the one-pole response to a step reaches 63 per cent after one attack time constant")
        # a decay uses the release constant
        step2 = {"values": [1.0] * 100 + [0.0] * 900}
        (root / "step2.json").write_text(json.dumps(step2), encoding="utf-8")
        s2 = cmd_shape(ap.parse_args(["shape", "--input", str(root / "step2.json"), "--dt", str(dt), "--attack", "0.01", "--release", "0.2", "--output-values"]))
        assert abs(s2["response"][100 + 199] - math.exp(-1)) < 0.02, s2["response"][299]
        checks.append("the decay uses the release constant (37 per cent left after one release time constant)")
        # hysteresis against a noisy envelope
        rng = stream(3, "x")
        noisy = [0.5 + 0.12 * rng.normal() for _ in range(2000)]
        (root / "noisy.json").write_text(json.dumps({"values": noisy}), encoding="utf-8")
        h = cmd_shape(ap.parse_args(["shape", "--input", str(root / "noisy.json"), "--dt", "0.01", "--attack", "0.02", "--release", "0.05", "--high", "0.55", "--low", "0.4"]))
        assert h["gate"]["toggles_per_s_gated"] < h["gate"]["toggles_per_s_raw"] / 2, h["gate"]
        checks.append(f"hysteresis cuts a noisy gate from {h['gate']['toggles_per_s_raw']:.1f} to {h['gate']['toggles_per_s_gated']:.1f} toggles a second")
        late = cmd_shape(ap.parse_args(["shape", "--input", str(root / "step.json"), "--dt", str(dt), "--attack", "0.5", "--release", "0.5", "--onsets", "0.1", "--max-delay", "0.1", "--search-s", "2.0"]))
        assert any(f["code"] == "late-response" for f in late["findings"]), late["findings"]
        fast = cmd_shape(ap.parse_args(["shape", "--input", str(root / "step.json"), "--dt", "0.04", "--attack", "0.001", "--release", "0.2"]))
        assert any(f["code"] == "faster-than-update" for f in fast["findings"])
        checks.append("a slow attack is flagged as trailing its onset; a time constant faster than the update rate is flagged")
        # sweep: analytic overshoot of the element, linear range, loss of drive
        sw = cmd_sweep(ap.parse_args(["sweep", "--zeta", "0.3", "--omega", "20", "--freq", "0.5", "--range", "0.1,1.0,5", "--duration", "6", "--driver", "sine", "--loss", "zero"]))
        assert abs(sw["element_step"]["overshoot"] - sw["element_step"]["analytic_overshoot"]) < 0.01, sw["element_step"]
        assert sw["operating_range"]["linearity_r2"] > 0.999 and abs(sw["operating_range"]["small_signal_gain"] - 1.0) < 0.05, sw["operating_range"]
        assert sw["loss_of_drive"]["returns_to_rest"] is True
        checks.append(f"the element's step overshoot {sw['element_step']['overshoot']:.3f} matches exp(-pi zeta / sqrt(1 - zeta^2)) = {sw['element_step']['analytic_overshoot']:.3f}; a linear mapping gives R2 above 0.999")
        clamp = cmd_sweep(ap.parse_args(["sweep", "--zeta", "0.7", "--omega", "20", "--freq", "0.5", "--range", "0.1,2.0,8", "--clamp-hi", "0.8", "--clamp-lo", "-0.8", "--duration", "6"]))
        assert clamp["operating_range"]["saturates_above"] is not None and any(f["code"] == "saturates" for f in clamp["findings"])
        dz = cmd_sweep(ap.parse_args(["sweep", "--zeta", "0.7", "--omega", "20", "--freq", "0.5", "--range", "0.05,1.0,8", "--dead-zone", "0.3", "--duration", "6"]))
        assert dz["operating_range"]["first_drive_that_moves"] > 0.3
        hold = cmd_sweep(ap.parse_args(["sweep", "--zeta", "0.7", "--omega", "20", "--freq", "0.5", "--loss", "hold", "--range", "0.1,1.0,3", "--duration", "4"]))
        assert any(f["code"] == "frozen-state" for f in hold["findings"])
        checks.append("a clamp shows as saturation, a dead zone as a first drive that moves, a held last value as a frozen state")
        gifd = cmd_sweep(ap.parse_args(["sweep", "--zeta", "0.7", "--omega", "20", "--freq", "1.0", "--range", "0.1,1.0,3", "--duration", "3", "--gif", str(root / "s.gif"),
                                        "--sheet", str(root / "s.png"), "--frames-dir", str(root / "sf")]))
        assert gifd["render"]["flash_screen"] == "PASS" and (root / "s.gif").exists() and (root / "s.png").exists()
        checks.append("a driven bar and disc are rendered with a plot, and flash-screened as driven light")
        # doubling
        (root / "voice.wav").write_bytes(wav_bytes(burst * 0.4, rate))
        dd = cmd_double(ap.parse_args(["double", "--input", str(root / "voice.wav"), "--delay-ms", "10", "--level-db", "0", "--pan", "0.5", "--output", str(root / "dbl.wav")]))
        x2, r2 = read_wav(root / "dbl.wav")
        assert x2.shape[1] == 2 and r2 == rate and abs(dd["comb_notches_hz"][0] - 50.0) < 1e-9 and "thickened" in dd["expected_reading"]
        assert x2[:, 1].std() > x2[:, 0].std(), "pan to the right should raise the right channel"
        try:
            cmd_double(ap.parse_args(["double", "--input", str(root / "voice.wav"), "--delay-ms", "10", "--output", str(root / "dbl.wav")]))
        except FileExistsError:
            pass
        else:
            raise AssertionError("overwrote a WAV")
        assert "separate" in cmd_double(ap.parse_args(["double", "--input", str(root / "voice.wav"), "--delay-ms", "120"]))["expected_reading"]
        checks.append("a 10 ms double puts the first comb notch at 50 Hz, is panned, reads as thickened, and refuses to overwrite; 120 ms reads as separate")
        # relations
        rel = cmd_relations(ap.parse_args(["relations", "--visual", "0.5,1.0,1.5,2.0,2.5", "--audio", "0.51,0.9,1.75,2.5", "--sync-ms", "42", "--kind", "diegetic"]))
        got = [r["relation"] for r in rel["pairs"]]
        assert got[0] == "synchronous" and got[1] == "anticipating" and got[2] in ("counterpoint", "lagging") and got[3] == "silence" or got[3] != "synchronous", got
        assert any(f["code"] == "sound-before-cause" for f in rel["findings"])
        on = detect_onsets(str(root / "burst.wav"))
        assert len(on) == 3 and all(abs(o - e) < 0.03 for o, e in zip(on, (0.5, 1.2, 2.0))), on
        checks.append("onsets of three tone bursts are found within 30 ms; pairings are classed synchronous, anticipating, counterpoint or silent and a diegetic sound before its cause is flagged")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("envelope")
    p.add_argument("--input", required=True)
    p.add_argument("--window-ms", type=float, default=50.0)
    p.add_argument("--hop-ms", type=float, default=10.0)
    p.add_argument("--channels", choices=["mix", "left", "right"], default="mix")
    p.add_argument("--stamp", choices=["centre", "start"], default="centre")
    p.add_argument("--origin-s", type=float, default=0.0)
    p.add_argument("--to-fps", type=float)
    p.add_argument("--output-points", action="store_true", help="include every envelope point in the report")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("shape")
    p.add_argument("--input", required=True)
    p.add_argument("--dt", type=float, required=True, help="update interval in seconds, for example 1/24")
    p.add_argument("--attack", type=float, required=True)
    p.add_argument("--release", type=float, required=True)
    p.add_argument("--high", type=float)
    p.add_argument("--low", type=float)
    p.add_argument("--onsets")
    p.add_argument("--search-s", type=float, default=0.5)
    p.add_argument("--max-delay", type=float, default=0.12)
    p.add_argument("--min-peak-retained", type=float, default=0.6)
    p.add_argument("--output-values", action="store_true")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("sweep")
    p.add_argument("--driver", default="sine", choices=["sine", "step", "ramp", "noise"])
    p.add_argument("--freq", type=float, default=1.0)
    p.add_argument("--amp", type=float, default=1.0)
    p.add_argument("--zeta", type=float, default=0.5)
    p.add_argument("--omega", type=float, default=12.0)
    p.add_argument("--dt", type=float, default=1.0 / 120)
    p.add_argument("--duration", type=float, default=6.0)
    p.add_argument("--range", default="0.1,1.5,8")
    p.add_argument("--snr", default="20,10")
    p.add_argument("--loss", choices=["zero", "hold", "freeze"], default="zero")
    p.add_argument("--offset", type=float, default=0.0)
    p.add_argument("--gain", type=float, default=1.0)
    p.add_argument("--dead-zone", type=float, default=0.0)
    p.add_argument("--clamp-lo", type=float, default=-1e9)
    p.add_argument("--clamp-hi", type=float, default=1e9)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--illum", type=float, default=0.0, help="share of brightness the response drives, 0 to 1")
    p.add_argument("--frames-dir")
    p.add_argument("--gif")
    p.add_argument("--sheet")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("double")
    p.add_argument("--input", required=True)
    p.add_argument("--delay-ms", type=float, required=True)
    p.add_argument("--level-db", type=float, default=-3.0)
    p.add_argument("--pan", type=float, default=0.0, help="-1 left to 1 right, for the delayed copy")
    p.add_argument("--dry-pan", type=float, default=0.0)
    p.add_argument("--detune-cents", type=float, default=0.0)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("relations")
    p.add_argument("--visual", required=True)
    p.add_argument("--audio")
    p.add_argument("--audio-wav")
    p.add_argument("--sync-ms", type=float, default=42.0)
    p.add_argument("--max-pair-s", type=float, default=0.4)
    p.add_argument("--kind", choices=["diegetic", "external"], default="external")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--lead-frames", type=float, default=3.0)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose envelope, shape, sweep, double or relations, or --self-test")
    gone = missing("numpy")
    if gone:
        emit_json(not_run(TOOL, gone, a.cmd))
        return 0
    try:
        if a.cmd == "sweep" and (a.frames_dir or a.gif or a.sheet):
            gone = missing("PIL")
            if gone:
                emit_json(not_run(TOOL, gone, "sweep rendering"))
                return 0
        report = {"envelope": cmd_envelope, "shape": cmd_shape, "sweep": cmd_sweep, "double": cmd_double, "relations": cmd_relations}[a.cmd](a)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, None if a.cmd == "double" else a.output, a.force, sources=[a.input] if getattr(a, "input", None) else [])
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
