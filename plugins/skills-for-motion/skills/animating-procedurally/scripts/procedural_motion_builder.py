#!/usr/bin/env python3
"""Build procedural motion tracks: oscillator banks, seamless band-limited variation, particles advected
through curl noise, procedural paths, state handoffs between controllers, layered control resolution,
and parameter tracks driven by an audio file's envelope and onsets.

Subcommands:
  oscillator  sum of sine terms amp:freq:phase (Hz, phase in cycles) sampled at --fps over --duration. With
              --loop the duration must hold whole cycles of every term; samples are open (no repeated end
              frame) and the closure is reported.
  loop-noise  seamless variation: harmonics with whole cycles per loop, seeded with a portable generator,
              amplitude falling by --rolloff per octave, normalised by the fixed sum of amplitudes (not by the
              samples seen), sampled open over --frames.
  particles   seeded particles advected through divergence-free curl noise (from noise_field_render), with
              wrap-around and stable ids; writes tracks JSON and, with --frames-dir, PNG frames with trails.
  path        a spiral or expanding path as SVG path data and samples, with the spatial speed per sample.
  handoff     move a state from one controller to another (drag to inertia, inertia to spring, value to
              eased tween): converts space and velocity units explicitly, projects an inertial rest point
              and snaps it, and reports the position and velocity jump at the handoff; for an eased tween it
              gives the cubic-bezier start handle whose slope matches the incoming speed.
  controls    resolve layered controls per instance: defaults, then global, then tagged groups, then local
              overrides by id, with units, clamping, linked controls and an optional reset of one layer; reports
              the effective value and the layer that set it (the debug view), and differences from a second file.
  drive       read a WAV file: windowed RMS envelope (window and hop in seconds, from the stated time origin),
              onset candidates (positive envelope rise over a threshold, local peaks, minimum separation),
              attack/release smoothing with a hysteresis gate, mapped to a parameter range at --fps.

Usage:
  procedural_motion_builder.py oscillator --terms 1:0.5:0,0.3:1.5:0.25 --duration 2 --fps 30 --loop --output o.json
  procedural_motion_builder.py loop-noise --seed 1 --octaves 4 --frames 48 --output n.json
  procedural_motion_builder.py particles --count 64 --frames 96 --seed 3 --output p.json [--frames-dir out/]
  procedural_motion_builder.py path --turns 3 --growth 4 --output path.json
  procedural_motion_builder.py handoff --input state.json --output h.json
  procedural_motion_builder.py controls --input controls.json [--reset local] [--compare other.json] --output c.json
  procedural_motion_builder.py drive --wav hit.wav --fps 30 --map 0:1 --output track.json
  procedural_motion_builder.py --self-test
Every writing command refuses to replace an existing file unless --force is given.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import (emit_json, finding, finite, integer, load_json, missing, overall, stream,  # noqa: E402
                      write_png, write_text)

TOOL = "procedural_motion_builder"


def dump(report, path, force, sources=()):
    write_text(path, json.dumps(report, indent=2, sort_keys=True) + "\n", force, sources)
    return report


# ---------------------------------------------------------------- oscillator
def parse_terms(text):
    terms = []
    for item in text.split(","):
        parts = item.split(":")
        if len(parts) != 3:
            raise ValueError("terms are amp:freq:phase separated by commas")
        terms.append((finite(float(parts[0]), "amp"), Fraction(parts[1].strip()), finite(float(parts[2]), "phase")))
    return terms


def oscillator(terms, offset, duration, fps, loop):
    findings = []
    n = duration * fps
    if loop:
        if n.denominator != 1:
            raise ValueError("--loop needs duration x fps to be a whole number of frames")
        bad = [str(f) for _, f, _ in terms if (f * duration).denominator != 1]
        if bad:
            findings.append(finding("FAIL", "term-does-not-close", "these frequencies do not complete whole cycles "
                                    "in the loop duration", frequencies=bad))
        count = int(n)
    else:
        count = int(n) + 1
    rows = []
    for i in range(count):
        t = i / float(fps)
        v = offset + sum(a * math.sin(2 * math.pi * (float(f) * t + p)) for a, f, p in terms)
        dv = sum(a * 2 * math.pi * float(f) * math.cos(2 * math.pi * (float(f) * t + p)) for a, f, p in terms)
        rows.append({"t": t, "value": v, "velocity": dv})
    return {"tool": TOOL, "operation": "oscillator", "terms": [[a, str(f), p] for a, f, p in terms],
            "duration": float(duration), "fps": float(fps), "loop": loop,
            "sampling": "open: the frame after the last is the first" if loop else "closed: includes t = duration",
            "samples": rows, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- loop noise
def loop_noise(seed, octaves, frames, rolloff, base_harmonic=1):
    rng = stream(seed, "loop-noise")
    harmonics = []
    for k in range(octaves):
        h = base_harmonic * (2 ** k) + rng.below(2 ** k) if k else base_harmonic
        harmonics.append((rolloff ** k, h, rng.random()))
    bound = sum(a for a, _, _ in harmonics)
    values = [sum(a * math.sin(2 * math.pi * (h * i / frames + p)) for a, h, p in harmonics) / bound
              for i in range(frames)]
    return values, harmonics


# ---------------------------------------------------------------- particles
def particles(count, frames, width, height, speed, field_force, field_scale, seed, drag=0.02):
    import numpy as np
    from noise_field_render import curl_at
    rng = stream(seed, "particles")
    pos = np.array([[rng.uniform(0, width), rng.uniform(0, height)] for _ in range(count)])
    vel = np.array([[rng.uniform(-speed, speed), rng.uniform(-speed, speed)] for _ in range(count)])
    tracks = np.zeros((count, frames, 2))
    for f in range(frames):
        acc = curl_at(pos, seed & 0xFFFFFFFF, field_scale, z=f * 0.01)
        norm = np.maximum(np.linalg.norm(acc, axis=1, keepdims=True), 1e-12)
        vel = vel * (1 - drag) + field_force * acc / norm
        pos = np.mod(pos + vel, [width, height])
        tracks[:, f] = pos
    return tracks


def render_particles(tracks, width, height, folder, trail, force):
    import numpy as np
    count, frames, _ = tracks.shape
    folder = Path(folder)
    targets = [folder / f"frame_{f:05d}.png" for f in range(frames)]
    if not force and any(t.exists() for t in targets):
        raise FileExistsError(f"frames already exist in {folder}; pass --force")
    for f in range(frames):
        img = np.zeros((int(height), int(width)))
        for k in range(trail):
            g = f - k
            if g < 0:
                break
            xy = tracks[:, g]
            jump = np.linalg.norm(tracks[:, g] - tracks[:, max(0, g - 1)], axis=1) > min(width, height) / 2
            for (x, y), j in zip(xy, jump):
                if not j:
                    img[int(y) % int(height), int(x) % int(width)] = max(img[int(y) % int(height), int(x) % int(width)], 1 - k / trail)
        write_png(targets[f], img, force=force)
    return [str(t) for t in targets]


# ---------------------------------------------------------------- handoff
def vec(v, n, name):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        v = [v]
    if not isinstance(v, list) or len(v) != n:
        raise ValueError(f"{name} must have {n} components")
    return [finite(x, name) for x in v]


def handoff(spec):
    src = spec["state"]
    dims = len(src["position"]) if isinstance(src["position"], list) else 1
    p = vec(src["position"], dims, "position")
    v = vec(src.get("velocity", [0] * dims), dims, "velocity")
    units = src.get("velocity_units", "per_second")
    fps = finite(spec.get("fps", 60), "fps", 1, 1000)
    if units == "per_frame":
        v = [x * fps for x in v]
    elif units != "per_second":
        raise ValueError("velocity_units must be per_second or per_frame (normalised is set on the receiver)")
    tf = spec.get("transform")
    if tf:                                                  # source space to receiver space, once, at the boundary
        s = finite(tf.get("scale", 1), "scale")
        off = vec(tf.get("offset", [0] * dims), dims, "offset")
        if dims == 2 and tf.get("rotation_deg"):
            c, sn = math.cos(math.radians(tf["rotation_deg"])), math.sin(math.radians(tf["rotation_deg"]))
            rot = lambda a: [c * a[0] - sn * a[1], sn * a[0] + c * a[1]]  # noqa: E731
        else:
            rot = lambda a: a  # noqa: E731
        p = [s * x + o for x, o in zip(rot(p), off)]
        v = [s * x for x in rot(v)]                          # velocity takes the linear part only
    recv = spec["receiver"]
    kind = recv.get("kind")
    duration = finite(spec.get("duration", 1.0), "duration", 1e-6)
    n = int(round(duration * fps))
    rows, findings, report = [], [], {}
    if kind == "inertia":
        k = finite(recv.get("decay_per_second"), "decay_per_second", 1e-9)
        rest = [x + vx / k for x, vx in zip(p, v)]
        report["projected_rest"] = rest
        snaps = recv.get("snap_points")
        target = rest
        if snaps:
            target = min((vec(sp, dims, "snap") for sp in snaps), key=lambda q: sum((a - b) ** 2 for a, b in zip(q, rest)))
            report["snap_target"] = target
        if snaps and recv.get("settle"):
            spr = recv["settle"]
            kind, recv = "spring", dict(spr, kind="spring", target=target)
            report["chain"] = "inertia projection chose the snap target; a spring carries the current state to it"
        else:
            for i in range(n + 1):
                t = i / fps
                e = math.exp(-k * t)
                rows.append({"t": t, "position": [x + vx / k * (1 - e) for x, vx in zip(p, v)],
                             "velocity": [vx * e for vx in v]})
    if kind == "spring":
        from spring_sampler import spring_state
        target = vec(recv["target"], dims, "target")
        f, z = finite(recv.get("frequency_hz", 2.0), "frequency_hz", 1e-6), finite(recv.get("damping_ratio", 0.8), "damping_ratio", 0)
        stiff, damp = (2 * math.pi * f) ** 2, 2 * z * (2 * math.pi * f)
        vin = v
        if recv.get("velocity_units") == "normalised":       # engine wants velocity as a share of the distance
            dist = [tg - x for tg, x in zip(target, p)]
            report["normalised_velocity"] = [vx / d if abs(d) > 1e-12 else None for vx, d in zip(v, dist)]
        for i in range(n + 1):
            t = i / fps
            st = [spring_state(t, 1.0, stiff, damp, x, vx, tg) for x, vx, tg in zip(p, vin, target)]
            rows.append({"t": t, "position": [a for a, _ in st], "velocity": [b for _, b in st]})
    elif kind == "tween":
        target = vec(recv["target"], dims, "target")
        x1, y1, x2, y2 = (finite(c, "ease") for c in recv.get("ease", [0.25, 0.1, 0.25, 1.0]))
        from curve_sampler import css_value
        dist = [tg - x for tg, x in zip(target, p)]
        length = math.sqrt(sum(d * d for d in dist))
        speed_in = sum(vx * d for vx, d in zip(v, dist)) / length if length > 0 else 0.0
        start_slope = (y1 / x1) if x1 > 0 else math.inf
        out_speed = start_slope * length / duration if math.isfinite(start_slope) else math.inf
        report["incoming_speed_along_path"] = speed_in
        report["tween_start_speed"] = out_speed
        if length > 0 and x1 > 0:
            report["matching_y1_for_x1"] = speed_in * duration / length * x1
        for i in range(n + 1):
            t = i / fps
            e = css_value(min(1.0, t / duration), x1, y1, x2, y2)
            rows.append({"t": t, "position": [x + d * e for x, d in zip(p, dist)]})
        perpendicular = math.sqrt(max(0.0, sum(vx * vx for vx in v) - speed_in ** 2))
        if abs(out_speed - speed_in) > 0.05 * max(abs(speed_in), 1e-9) or perpendicular > 1e-6:
            findings.append(finding("WARN", "velocity-jump", "the tween starts at a different speed or direction "
                                    "from the incoming motion; use the matching start handle, or a spring that "
                                    "keeps velocity", incoming=speed_in, tween=out_speed, sideways=perpendicular))
    elif kind not in ("inertia",):
        raise ValueError("receiver.kind must be inertia, spring or tween")
    if rows and "velocity" in rows[0]:
        jump = math.sqrt(sum((a - b) ** 2 for a, b in zip(rows[0]["velocity"], v)))
        report["velocity_jump"] = jump
        if jump > 1e-6:
            findings.append(finding("FAIL", "velocity-jump", "the receiving controller did not start from the "
                                    "incoming velocity", jump=jump))
    report.update(tool=TOOL, operation="handoff", receiver=kind, state_in_receiver_space={"position": p, "velocity_per_second": v},
                  samples=rows, findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- controls
def resolve_controls(spec, reset=None):
    controls = spec.get("controls")
    if not isinstance(controls, dict) or not controls:
        raise ValueError("controls must map names to {default, min, max, unit}")
    layers = [l for l in spec.get("layers", []) if l.get("name") != reset]
    instances = spec.get("instances") or [{"id": "all"}]
    findings, out = [], {}
    for inst in instances:
        tags = set(inst.get("tags", []))
        values, source = {}, {}
        for name, c in controls.items():
            values[name], source[name] = c.get("default"), "default"
        for layer in layers:
            scope = layer.get("scope", "global")
            applies = scope == "global" or (scope == "group" and tags & set(layer.get("tags", []))) or \
                (scope == "local" and inst["id"] in layer.get("ids", []))
            if not applies:
                continue
            for name, val in layer.get("values", {}).items():
                if name not in controls:
                    findings.append(finding("WARN", "unknown-control", f"layer {layer.get('name')} sets {name}, which "
                                            "is not a declared control"))
                    continue
                values[name], source[name] = val, layer.get("name", scope)
        for name, c in controls.items():
            link = c.get("link")
            if link:
                values[name] = values[link["to"]] * finite(link.get("ratio", 1), "ratio") + finite(link.get("offset", 0), "offset")
                source[name] = f"linked to {link['to']}"
            val = values[name]
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                lo, hi = c.get("min"), c.get("max")
                clamped = min(max(val, lo if lo is not None else val), hi if hi is not None else val)
                if clamped != val:
                    findings.append(finding("WARN", "clamped", f"{inst['id']}.{name}={val} was outside its range "
                                            f"and became {clamped}", layer=source[name]))
                    values[name] = clamped
        out[inst["id"]] = {n: {"value": values[n], "unit": controls[n].get("unit"), "set_by": source[n]} for n in controls}
    order = ["default"] + [l.get("name") for l in layers]
    return {"tool": TOOL, "operation": "controls", "precedence": order, "reset": reset, "effective": out,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- drive from audio
def read_wav(path):
    import wave
    import numpy as np
    with wave.open(str(path), "rb") as w:
        rate, chans, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if width == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128) / 128.0
    elif width == 4:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    else:
        raise ValueError("only 8, 16 and 32-bit PCM WAV is read")
    return data.reshape(-1, chans), rate


def drive(wav, fps, window, hop, channel, threshold, min_gap, attack, release, gate, lo, hi, origin):
    import numpy as np
    data, rate = read_wav(wav)
    mono = data.mean(axis=1) if channel == "mix" else data[:, int(channel)]
    win, step = max(1, int(round(window * rate))), max(1, int(round(hop * rate)))
    centres, env = [], []
    for start in range(0, max(1, len(mono) - win + 1), step):
        seg = mono[start:start + win]
        env.append(math.sqrt(float((seg * seg).mean())))
        centres.append(origin + (start + win / 2) / rate)
    env = np.array(env)
    rise = np.maximum(np.diff(env, prepend=env[0]), 0)
    onsets, last = [], -math.inf
    for i in range(1, len(rise) - 1):
        if rise[i] >= threshold and rise[i] >= rise[i - 1] and rise[i] >= rise[i + 1] and centres[i] - last >= min_gap:
            onsets.append(round(centres[i], 4))
            last = centres[i]
    duration = len(mono) / rate
    frames = int(math.floor(duration * fps)) + 1
    times = [origin + f / fps for f in range(frames)]
    raw = np.interp(times, centres, env) if len(env) > 1 else np.full(frames, env[0] if len(env) else 0.0)
    peak = float(raw.max()) or 1.0
    norm = raw / peak
    dt = 1 / fps
    a_coef = 1 - math.exp(-dt / attack) if attack > 0 else 1.0
    r_coef = 1 - math.exp(-dt / release) if release > 0 else 1.0
    out, state, open_ = [], 0.0, False
    g_on, g_off = gate
    for x in norm:
        if not open_ and x >= g_on:
            open_ = True
        elif open_ and x < g_off:
            open_ = False
        targ = x if open_ else 0.0
        state += (a_coef if targ > state else r_coef) * (targ - state)
        out.append(state)
    track = [{"t": t, "value": lo + (hi - lo) * v} for t, v in zip(times, out)]
    return {"tool": TOOL, "operation": "drive", "sample_rate": rate, "window_s": window, "hop_s": hop,
            "time_origin_s": origin, "channel": channel, "envelope_peak_rms": peak, "onsets_s": onsets,
            "attack_s": attack, "release_s": release, "gate": list(gate), "fps": fps, "track": track,
            "note": "RMS is signal energy, not loudness or meaning; choose which onsets earn an accent by eye and ear",
            "status": "PASS"}


# ---------------------------------------------------------------- self-test
def self_test():
    import tempfile
    checks = {}
    osc = oscillator(parse_terms("1:0.5:0,0.3:1.5:0.25"), 0.0, Fraction(2), Fraction(30), True)
    assert osc["status"] == "PASS" and len(osc["samples"]) == 60
    bad = oscillator(parse_terms("1:0.7:0"), 0.0, Fraction(2), Fraction(30), True)
    assert bad["status"] == "FAIL"
    vals, _ = loop_noise(3, 4, 48, 0.5)
    step = [abs(b - a) for a, b in zip(vals, vals[1:])]
    assert abs(vals[0] - vals[-1]) < 3 * max(step) and abs(vals[0] - vals[-1]) > 0 and max(map(abs, vals)) <= 1
    assert loop_noise(3, 4, 48, 0.5)[0] == vals
    ho = handoff({"state": {"position": [100, 50], "velocity": [12, 0], "velocity_units": "per_frame"}, "fps": 60,
                  "receiver": {"kind": "inertia", "decay_per_second": 4, "snap_points": [[300, 50], [400, 50]],
                               "settle": {"frequency_hz": 1.5, "damping_ratio": 0.9}}, "duration": 1.5})
    assert ho["projected_rest"][0] == 100 + 720 / 4 and ho["snap_target"] == [300, 50] and ho["status"] == "PASS"
    tw = handoff({"state": {"position": [0], "velocity": [200]}, "fps": 60,
                  "receiver": {"kind": "tween", "target": [100], "ease": [0.25, 0.1, 0.25, 1]}, "duration": 0.5})
    assert any(f["code"] == "velocity-jump" for f in tw["findings"]) and abs(tw["matching_y1_for_x1"] - 0.25) < 1e-12
    ctl = resolve_controls({"controls": {"amp": {"default": 1, "min": 0, "max": 2, "unit": "px"},
                                         "freq": {"default": 0.5, "unit": "Hz"},
                                         "stride": {"default": 0, "link": {"to": "amp", "ratio": 3}}},
                            "layers": [{"name": "global", "values": {"amp": 1.5}},
                                       {"name": "rocks", "scope": "group", "tags": ["rock"], "values": {"freq": 0.25}},
                                       {"name": "local", "scope": "local", "ids": ["r7"], "values": {"amp": 9}}],
                            "instances": [{"id": "r7", "tags": ["rock"]}, {"id": "t1", "tags": ["tree"]}]})
    e = ctl["effective"]
    assert e["r7"]["amp"]["value"] == 2 and e["r7"]["amp"]["set_by"] == "local" and e["r7"]["freq"]["value"] == 0.25
    assert e["t1"]["stride"]["value"] == 4.5 and ctl["status"] == "WARN"
    reset = resolve_controls({"controls": {"amp": {"default": 1}}, "layers": [{"name": "local", "scope": "local",
                              "ids": ["a"], "values": {"amp": 3}}], "instances": [{"id": "a"}]}, reset="local")
    assert reset["effective"]["a"]["amp"]["value"] == 1
    if not missing("numpy", "PIL"):
        import numpy as np
        import wave
        tr = particles(8, 20, 64, 48, 0.5, 0.2, 0.05, 4)
        assert tr.shape == (8, 20, 2) and np.array_equal(tr, particles(8, 20, 64, 48, 0.5, 0.2, 0.05, 4))
        with tempfile.TemporaryDirectory() as tmp:
            render_particles(tr, 64, 48, Path(tmp) / "p", 4, False)
            rate = 8000
            t = np.arange(rate) / rate
            sig = np.where((t > 0.5) & (t < 0.6), 0.8, 0.02) * np.sin(2 * np.pi * 220 * t)
            path = Path(tmp) / "hit.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes((sig * 32767).astype("<i2").tobytes())
            d = drive(path, 30.0, 0.02, 0.01, "mix", 0.05, 0.1, 0.01, 0.15, (0.3, 0.2), 0.0, 1.0, 0.0)
            assert len(d["onsets_s"]) == 1 and abs(d["onsets_s"][0] - 0.5) < 0.03
            peak_t = max(d["track"], key=lambda r: r["value"])["t"]
            assert 0.5 < peak_t <= 0.65
            checks["onset_s"] = d["onsets_s"][0]
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("oscillator")
    p.add_argument("--terms", default="1:1:0", help="amp:freq_hz:phase_cycles,...")
    p.add_argument("--offset", type=float, default=0)
    p.add_argument("--duration", default="1", help="seconds (decimal or ratio)")
    p.add_argument("--fps", default="30")
    p.add_argument("--loop", action="store_true")
    p = sub.add_parser("loop-noise")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--octaves", type=int, default=4)
    p.add_argument("--rolloff", type=float, default=0.5)
    p.add_argument("--center", type=float, default=0)
    p.add_argument("--amplitude", type=float, default=1)
    p.add_argument("--frames", type=int, default=48)
    p = sub.add_parser("particles")
    p.add_argument("--count", type=int, default=32)
    p.add_argument("--frames", type=int, default=120)
    p.add_argument("--width", type=float, default=1280)
    p.add_argument("--height", type=float, default=720)
    p.add_argument("--speed", type=float, default=1.5, help="initial speed range, px per frame")
    p.add_argument("--field-force", type=float, default=0.08, help="push from the flow field per frame")
    p.add_argument("--field-scale", type=float, default=0.01, help="noise cells per pixel")
    p.add_argument("--drag", type=float, default=0.02)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--frames-dir", help="also render PNG frames here")
    p.add_argument("--trail", type=int, default=6)
    p = sub.add_parser("path")
    p.add_argument("--cx", type=float, default=320)
    p.add_argument("--cy", type=float, default=180)
    p.add_argument("--radius", type=float, default=24)
    p.add_argument("--growth", type=float, default=4)
    p.add_argument("--turns", type=float, default=3)
    p.add_argument("--samples", type=int, default=181)
    for name in ("handoff", "controls"):
        p = sub.add_parser(name)
        p.add_argument("--input", required=True)
        if name == "controls":
            p.add_argument("--reset", help="drop this layer before resolving")
            p.add_argument("--compare", help="a second controls file; report changed effective values")
    p = sub.add_parser("drive")
    p.add_argument("--wav", required=True)
    p.add_argument("--fps", type=float, default=30)
    p.add_argument("--window", type=float, default=0.03, help="RMS window, s")
    p.add_argument("--hop", type=float, default=0.01, help="RMS hop, s")
    p.add_argument("--channel", default="mix", help="mix or a channel index")
    p.add_argument("--threshold", type=float, default=0.05, help="envelope rise counted as an onset")
    p.add_argument("--min-gap", type=float, default=0.12, help="minimum seconds between onsets")
    p.add_argument("--attack", type=float, default=0.01)
    p.add_argument("--release", type=float, default=0.2)
    p.add_argument("--gate", default="0.25:0.15", help="open:close levels of the normalised envelope")
    p.add_argument("--map", default="0:1", help="output range low:high")
    p.add_argument("--origin", type=float, default=0.0, help="time of the first sample on the motion timeline")
    for sp in sub.choices.values():
        sp.add_argument("--output", required=True)
        sp.add_argument("--force", action="store_true", help="replace an existing output")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            emit_json(self_test())
            return 0
        if not args.cmd:
            parser.error("choose a subcommand or --self-test")
        if args.cmd == "oscillator":
            report = oscillator(parse_terms(args.terms), args.offset, Fraction(args.duration), Fraction(args.fps), args.loop)
        elif args.cmd == "loop-noise":
            vals, harm = loop_noise(args.seed, integer(args.octaves, "octaves", 1, 16), integer(args.frames, "frames", 2),
                                    finite(args.rolloff, "rolloff", 0, 1))
            report = {"tool": TOOL, "operation": "loop-noise", "seed": args.seed, "harmonics": [[a, h, p] for a, h, p in harm],
                      "sampling": "open", "samples": [{"frame": i, "value": args.center + args.amplitude * v}
                                                      for i, v in enumerate(vals)], "status": "PASS"}
        elif args.cmd == "particles":
            if missing("numpy"):
                raise ValueError("particles needs numpy")
            tr = particles(args.count, args.frames, args.width, args.height, args.speed, args.field_force,
                           args.field_scale, args.seed, args.drag)
            report = {"tool": TOOL, "operation": "particles", "seed": args.seed, "width": args.width, "height": args.height,
                      "field": "curl noise (divergence-free)",
                      "particles": [{"id": i, "track": [[round(float(x), 3), round(float(y), 3)] for x, y in tr[i]]}
                                    for i in range(args.count)], "status": "PASS"}
            if args.frames_dir:
                report["frames"] = len(render_particles(tr, args.width, args.height, args.frames_dir, args.trail, args.force))
        elif args.cmd == "path":
            pts = []
            for i in range(args.samples):
                t = i / (args.samples - 1)
                r = args.radius * (1 + args.growth * t)
                a = 2 * math.pi * args.turns * t
                pts.append([args.cx + r * math.cos(a), args.cy + r * math.sin(a)])
            spd = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
            report = {"tool": TOOL, "operation": "path", "svg_path": "M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in pts),
                      "samples": [{"t": i / (args.samples - 1), "x": p[0], "y": p[1]} for i, p in enumerate(pts)],
                      "step_lengths": {"min": min(spd), "max": max(spd)},
                      "note": "equal parameter steps are not equal distances on a growing spiral; resample by arc "
                              "length with curve_sampler.py path mode when constant speed matters", "status": "PASS"}
        elif args.cmd == "handoff":
            report = handoff(load_json(args.input))
        elif args.cmd == "controls":
            report = resolve_controls(load_json(args.input), args.reset)
            if args.compare:
                other = resolve_controls(load_json(args.compare), args.reset)["effective"]
                report["changed"] = {f"{i}.{n}": [v["value"], other.get(i, {}).get(n, {}).get("value")]
                                     for i, row in report["effective"].items() for n, v in row.items()
                                     if other.get(i, {}).get(n, {}).get("value") != v["value"]}
        else:
            lo, hi = (float(x) for x in args.map.split(":"))
            g_on, g_off = (float(x) for x in args.gate.split(":"))
            if g_off > g_on:
                raise ValueError("the gate's close level must not exceed its open level")
            report = drive(args.wav, args.fps, args.window, args.hop, args.channel, args.threshold, args.min_gap,
                           args.attack, args.release, (g_on, g_off), lo, hi, args.origin)
        sources = [getattr(args, "input", None), getattr(args, "wav", None)]
        dump(report, args.output, args.force, sources)
        emit_json({k: v for k, v in report.items() if k not in ("samples", "particles", "track", "effective")}
                  | {"output": args.output})
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError, AssertionError, ZeroDivisionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
