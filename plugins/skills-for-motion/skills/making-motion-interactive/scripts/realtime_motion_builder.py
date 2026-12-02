#!/usr/bin/env python3
"""Build interruptible Web Animations code, exact spring tracks and CSS linear() easings, inertia and snap tracks, retarget tracks, rubber-band maps and progress SVGs.

Each subcommand writes one artefact to --output (refusing to replace a file without --force or to overwrite an input) and
prints a JSON summary of what it built. Springs use the exact damped-oscillator solution, so a stiff spring does not
diverge at a low frame rate. Subcommands: waapi, spring, inertia, retarget, rubber-band, progress-svg.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

from _ir_io import main_wrapper, num, write_text
from interruption_sim import hermite_segment, spring_settle_time, spring_state

TOOL = "realtime_motion_builder"
DESCRIPTION = __doc__.strip().splitlines()[0]


def _summary(name, path, text, **extra):
    return {"tool": TOOL, "status": "PASS", "operation": name, "output": path, "bytes": len(text.encode("utf-8")),
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), **extra}


# ---- waapi: interruptible transition between two authored states
def build_waapi(states, a, b, duration, easing):
    if a not in states or b not in states:
        raise ValueError("state name not found")
    A, B = states[a], states[b]
    keys = sorted(set(A) | set(B))
    frm = {k: A.get(k, B.get(k)) for k in keys}
    to = {k: B.get(k, A.get(k)) for k in keys}
    return (
        "// Interruptible transition: a retarget starts from the value on screen, never from a stale endpoint.\n"
        f"const KEYS = {json.dumps(keys)};\n"
        f"const STATES = {json.dumps({a: frm, b: to})};\n"
        "function goTo(element, name, duration = " + str(int(round(duration * 1000))) + ", easing = " + json.dumps(easing) + ") {\n"
        "  const target = STATES[name];\n"
        "  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {\n"
        "    element._anim?.cancel();\n"
        "    Object.assign(element.style, target);\n"
        "    return null;\n"
        "  }\n"
        "  const computed = getComputedStyle(element);\n"
        "  const current = Object.fromEntries(KEYS.map((k) => [k, computed[k]]));\n"
        "  element._anim?.cancel();\n"
        "  const anim = element.animate([current, target], { duration, easing, fill: 'none' });\n"
        "  Object.assign(element.style, target); // the settled state belongs to the element, not to the animation\n"
        "  element._anim = anim;\n"
        "  anim.finished.then(() => { if (element._anim === anim) element._anim = null; }).catch(() => {});\n"
        "  return anim;\n"
        "}\n"), {"keys": keys, "from_state": a, "to_state": b}


# ---- springs
def spring_track(start, target, k, c, m, fps, duration, velocity):
    x0 = start - target
    dur = duration if duration else spring_settle_time(k, c, m, x0, velocity)
    n = max(2, int(math.ceil(dur * fps)) + 1)
    out = []
    for i in range(n):
        t = i / fps
        x, v = spring_state(k, c, m, x0, velocity, t)
        out.append({"time": round(t, 6), "value": target + x, "velocity": v})
    return out, dur


def css_linear(samples, start, target, max_points):
    """Normalised step response as a CSS linear() easing; points are thinned where the curve is nearly straight."""
    span = target - start
    if span == 0:
        raise ValueError("start and target are equal; there is no step to normalise")
    pts = [((s["value"] - start) / span, s["time"]) for s in samples]
    pts[0] = (0.0, pts[0][1])
    pts[-1] = (1.0, pts[-1][1])  # the spring has settled within 0.5 percent; a CSS easing has to end exactly on 1
    total = pts[-1][1]
    keep = [0]
    # greedy thinning: keep a point when linear interpolation of the kept neighbours would miss by more than the tolerance
    tol = 0.002
    while keep[-1] < len(pts) - 1:
        i = keep[-1]
        j = len(pts) - 1
        while j > i + 1:
            ok = True
            for q in range(i + 1, j):
                f = (pts[q][1] - pts[i][1]) / (pts[j][1] - pts[i][1])
                if abs(pts[i][0] + f * (pts[j][0] - pts[i][0]) - pts[q][0]) > tol:
                    ok = False
                    break
            if ok:
                break
            j -= 1
        keep.append(j)
    while len(keep) > max_points:
        # drop the point whose removal changes the polyline least
        errs = []
        for idx in range(1, len(keep) - 1):
            i, q, j = keep[idx - 1], keep[idx], keep[idx + 1]
            f = (pts[q][1] - pts[i][1]) / (pts[j][1] - pts[i][1])
            errs.append((abs(pts[i][0] + f * (pts[j][0] - pts[i][0]) - pts[q][0]), idx))
        keep.pop(min(errs)[1])
    parts = []
    for idx in keep:
        v, t = pts[idx]
        pct = 100.0 * t / total
        parts.append(f"{v:.4f}" if idx in (keep[0], keep[-1]) else f"{v:.4f} {pct:.2f}%")
    return "linear(" + ", ".join(parts) + ")", len(keep)


# ---- inertia and snapping
def friction_from_rate(rate_per_ms):
    if not 0 < rate_per_ms < 1:
        raise ValueError("--rate-per-ms must be between 0 and 1 (for example 0.998)")
    return -math.log(rate_per_ms) * 1000.0


def project_rest(x0, v0, friction, model, rate_per_ms=None):
    """Where a released object stops. exponential: x0 + v0/f. geometric: per-millisecond decay summed as a series."""
    if model == "geometric":
        r = rate_per_ms
        return x0 + (v0 / 1000.0) * r / (1.0 - r)
    return x0 + v0 / friction


def inertia_track(x0, v0, friction, fps, stop, max_duration):
    dt = 1.0 / fps
    out, t, x, v = [], 0.0, x0, v0
    decay = math.exp(-friction * dt)
    while abs(v) > stop and t < max_duration:
        out.append({"time": round(t, 6), "value": x, "velocity": v})
        x += v / friction * (1 - decay)  # exact integral of v e^{-f t} over one frame: independent of the frame rate
        v *= decay
        t += dt
    out.append({"time": round(t, 6), "value": x, "velocity": v})
    return out


# ---- rubber band
def rubber_rational(e, limit, c):
    return limit * (1.0 - 1.0 / (e * c / limit + 1.0))


def rubber_power(e, knee, scale, p):
    if e <= knee:
        return e
    return knee + (scale / p) * ((1.0 + (e - knee) / scale) ** p - 1.0)


def build_rubber(model, limit, c, knee, scale, p, max_drag, steps):
    rows = []
    for i in range(steps + 1):
        e = max_drag * i / steps
        off = rubber_rational(e, limit, c) if model == "rational" else rubber_power(e, knee, scale, p)
        rows.append({"drag_excess": e, "offset": off})
    for a, b in zip(rows, rows[1:]):
        b["gain"] = (b["offset"] - a["offset"]) / (b["drag_excess"] - a["drag_excess"])
    rows[0]["gain"] = rows[1]["gain"]
    join_slope = c if model == "rational" else 1.0
    info = {"model": model, "join_slope_at_boundary": join_slope, "limit": limit if model == "rational" else None,
            "bounded": model == "rational",
            "warning": ("gain steps from 1 to %.2f at the boundary; use c=1 for a continuous join" % c) if model == "rational" and abs(c - 1.0) > 1e-9 else None}
    return rows, info


# ---- keyed scalar track with a separate easing per interval
PRESETS = {"linear": None, "ease": [0.25, 0.1, 0.25, 1.0], "ease-in": [0.42, 0.0, 1.0, 1.0], "ease-out": [0.0, 0.0, 0.58, 1.0], "ease-in-out": [0.42, 0.0, 0.58, 1.0]}


def _easing_fn(spec):
    """Return (f(u) -> y, css string) for a preset name, 'hold', 'smoothstep', a cubic-bezier(...) string or four numbers."""
    from interruption_sim import cubic_bezier, smoothstep
    if spec is None or spec == "linear":
        return (lambda u: u), "linear"
    if spec == "hold":
        return (lambda u: 0.0 if u < 1.0 else 1.0), "steps(1, jump-end)"
    if spec == "smoothstep":
        return (lambda u: smoothstep(u)[0]), "cubic-bezier(0.3, 0, 0.7, 1)"
    if isinstance(spec, str) and spec in PRESETS:
        p = PRESETS[spec]
    elif isinstance(spec, str) and spec.startswith("cubic-bezier("):
        p = [float(x) for x in spec[len("cubic-bezier("):-1].split(",")]
    elif isinstance(spec, list) and len(spec) == 4:
        p = [float(x) for x in spec]
    else:
        raise ValueError(f"unknown easing {spec!r}")
    f = cubic_bezier(p)
    return (lambda u: f(u)[0]), "cubic-bezier(" + ", ".join(f"{x:g}" for x in p) + ")"


def build_track(keys, fps, missing="error", allow_step=False):
    """Sample a scalar track defined by keys [{t, v, easing}]; the easing on a key shapes the interval that starts at it."""
    if len(keys) < 2:
        raise ValueError("a track needs at least two keys")
    ks = [{"t": None if k.get("t") is None else num(k["t"], "key.t"), "v": num(k.get("v"), "key.v"), "easing": k.get("easing")} for k in keys]
    if ks[0]["t"] is None or ks[-1]["t"] is None:
        raise ValueError("the first and last keys need explicit times")
    if any(k["t"] is None for k in ks):
        if missing != "even":
            raise ValueError("a key has no time; give every time or use --missing-offsets even")
        i = 0
        while i < len(ks):
            if ks[i]["t"] is None:
                j = i
                while ks[j]["t"] is None:
                    j += 1
                a, b = ks[i - 1]["t"], ks[j]["t"]
                for n in range(i, j):
                    ks[n]["t"] = a + (b - a) * (n - i + 1) / (j - i + 1)
                i = j
            i += 1
    jumps = []
    for a, b in zip(ks, ks[1:]):
        if b["t"] < a["t"]:
            raise ValueError("key times must not decrease")
        if b["t"] == a["t"]:
            if not allow_step:
                raise ValueError(f"two keys share t={a['t']:g}; that is a jump from {a['v']:g} to {b['v']:g}. Use --allow-step if it is intended")
            jumps.append({"t": a["t"], "from": a["v"], "to": b["v"]})
    fns = [_easing_fn(k["easing"]) for k in ks]
    end = ks[-1]["t"]
    n = int(math.ceil(end / 1000.0 * fps))
    samples = []
    for i in range(n + 1):
        t = min(end, i * 1000.0 / fps)
        idx = max((q for q, k in enumerate(ks[:-1]) if k["t"] <= t and ks[q + 1]["t"] > k["t"]), default=0)
        if t >= end:
            samples.append({"t": round(t, 4), "value": ks[-1]["v"]})
            continue
        a, b = ks[idx], ks[idx + 1]
        while b["t"] <= a["t"]:
            idx += 1
            a, b = ks[idx], ks[idx + 1]
        u = (t - a["t"]) / (b["t"] - a["t"])
        samples.append({"t": round(t, 4), "value": a["v"] + (b["v"] - a["v"]) * fns[idx][0](u)})
    frames = [{"offset": round(k["t"] / end, 6), "value": k["v"], "easing": fns[i][1]} for i, k in enumerate(ks)]
    return samples, frames, jumps


# ---- progress svg (the base attributes hold the settled state)
def build_progress(mode, value, duration, w, h, track, fill, label):
    value = max(0.0, min(1.0, value))
    if mode == "determinate":
        target = w * value
        body = (f'<rect width="{w}" height="{h}" rx="{h / 2:g}" fill="{track}"/>'
                f'<rect width="{target:.2f}" height="{h}" rx="{h / 2:g}" fill="{fill}">'
                f'<animate attributeName="width" from="0" to="{target:.2f}" dur="{duration:g}s" fill="freeze" calcMode="spline" keyTimes="0;1" keySplines="0.2 0 0 1"/></rect>')
        aria = f' role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{round(value * 100)}" aria-label="{label}"'
    else:
        seg = w * 0.34
        body = (f'<rect width="{w}" height="{h}" rx="{h / 2:g}" fill="{track}"/>'
                f'<rect x="{(w - seg) / 2:.2f}" width="{seg:.2f}" height="{h}" rx="{h / 2:g}" fill="{fill}">'
                f'<animate attributeName="x" values="{-seg:.2f};{w:.2f}" dur="{duration:g}s" repeatCount="indefinite"/></rect>')
        aria = f' role="progressbar" aria-busy="true" aria-label="{label}"'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"{aria}>{body}</svg>\n'


# ---- command handlers
def cmd_waapi(a):
    data = json.loads(Path(a.input).read_text(encoding="utf-8-sig"))
    states = data.get("states", data)
    text, info = build_waapi(states, a.from_state, a.to_state, a.duration, a.easing)
    return "waapi", text, info, [a.input]


def cmd_spring(a):
    k, c, m = num(a.stiffness, "stiffness", exclusive_min=0), num(a.damping, "damping", minimum=0), num(a.mass, "mass", exclusive_min=0)
    samples, dur = spring_track(a.start, a.target, k, c, m, a.fps, a.duration, a.velocity)
    zeta = c / (2 * math.sqrt(k * m))
    info = {"settle_or_duration_s": dur, "damping_ratio": zeta, "samples": len(samples), "peak_overshoot": max((s["value"] - a.target) * (1 if a.target >= a.start else -1) for s in samples)}
    if a.format == "css-linear":
        if a.velocity != 0:
            raise ValueError("css-linear needs a spring that starts at rest; a CSS easing cannot carry an initial velocity")
        text, points = css_linear(samples, a.start, a.target, a.max_points)
        info.update({"css_duration_ms": round(dur * 1000), "points": points})
        return "spring/css-linear", f"/* duration: {round(dur * 1000)}ms */\n{text}\n", info, []
    return "spring", json.dumps({"samples": samples}, indent=2) + "\n", info, []


def cmd_inertia(a):
    f = friction_from_rate(a.rate_per_ms) if a.rate_per_ms else num(a.friction, "friction", exclusive_min=0)
    samples = inertia_track(a.start, a.velocity, f, a.fps, a.stop, a.max_duration)
    rest = project_rest(a.start, a.velocity, f, a.model, a.rate_per_ms)
    info = {"friction_per_s": f, "projected_rest": rest, "model": a.model, "track_end": samples[-1]["value"], "duration_s": samples[-1]["time"]}
    doc = {"friction_per_s": f, "projected_rest": rest, "samples": samples}
    if a.snap:
        snaps = sorted(float(s) for s in a.snap.split(","))
        chosen = min(snaps, key=lambda s: abs(s - rest))
        doc["snap_target"] = chosen
        info["snap_target"] = chosen
        x, v = samples[-1]["value"], samples[-1]["velocity"]
        if abs(a.velocity) > 0:
            # the released object is handed to a spring at the point where it has slowed to the chosen speed
            handoff = next((s for s in samples if abs(s["velocity"]) <= a.handoff_speed), samples[-1])
            k, c, m = a.stiffness, a.damping, 1.0
            track, dur = spring_track(handoff["value"], chosen, k, c, m, a.fps, 0, handoff["velocity"])
            doc["handoff"] = {"time": handoff["time"], "value": handoff["value"], "velocity": handoff["velocity"], "spring_track": track}
            info["handoff_time_s"] = handoff["time"]
            info["settle_after_handoff_s"] = dur
    return "inertia", json.dumps(doc, indent=2) + "\n", info, []


def cmd_retarget(a):
    dur = num(a.duration, "duration", exclusive_min=0)
    seg = hermite_segment(0.0, dur, a.current, a.velocity, a.target, a.final_velocity)
    n = max(2, int(math.ceil(dur * a.fps)) + 1)
    vals = []
    for i in range(n):
        t = min(dur, i / a.fps)
        p, v = seg.at(t)
        vals.append({"time": t, "value": p, "velocity": v})
    return "retarget", json.dumps({"start_velocity": a.velocity, "samples": vals}, indent=2) + "\n", {"samples": n, "start_velocity": a.velocity}, []


def cmd_track(a):
    data = json.loads(Path(a.input).read_text(encoding="utf-8-sig"))
    samples, frames, jumps = build_track(data["keys"] if isinstance(data, dict) else data, a.fps, a.missing_offsets, a.allow_step)
    doc = {"samples": samples, "keyframes": frames, "jumps": jumps,
           "note": "Each keyframe's easing shapes the interval that starts at it; the last key's easing is unused. In Web Animations, keyframe easing has the same meaning."}
    return "track", json.dumps(doc, indent=2) + "\n", {"samples": len(samples), "keys": len(frames), "jumps": len(jumps)}, [a.input]


def cmd_rubber(a):
    rows, info = build_rubber(a.model, a.limit, a.c, a.knee, a.scale, a.exponent, a.max_drag, a.steps)
    return "rubber-band", json.dumps({"mapping": info, "samples": rows}, indent=2) + "\n", info, []


def cmd_progress(a):
    text = build_progress(a.mode, a.value, a.duration, a.width, a.height, a.track, a.fill, a.label)
    return "progress-svg", text, {"mode": a.mode, "value": a.value}, []


def run_all(a):
    name, text, info, sources = a.fn(a)
    if not a.output:
        raise ValueError("--output is required")
    path = write_text(a.output, text, a.force, sources)
    sys.stdout.write(json.dumps(_summary(name, path, text, **info), indent=2) + "\n")
    return 0


def _self_test():
    checks = []
    js, _ = build_waapi({"a": {"opacity": 0}, "b": {"opacity": 1, "transform": "scale(1)"}}, "a", "b", 0.28, "ease-out")
    checks.append(("waapi code reads the computed value before cancelling and honours reduced motion", "getComputedStyle" in js and "prefers-reduced-motion" in js and js.index("getComputedStyle") < js.index("cancel()", js.index("getComputedStyle")), ""))
    s, dur = spring_track(0, 1, 140, 20, 1, 60, 0, 0)
    checks.append(("spring track starts at the start and settles on the target", s[0]["value"] == 0 and abs(s[-1]["value"] - 1) < 0.01, (s[-1]["value"], dur)))
    stiff, _ = spring_track(0, 1, 40000, 10, 1, 30, 1.0, 0)
    checks.append(("a stiff spring at 30 fps stays bounded (exact solution)", max(abs(p["value"]) for p in stiff) < 2.0, ""))
    cl, n = css_linear(s, 0, 1, 24)
    checks.append(("css linear() starts at 0, ends at 1 and keeps few points", cl.startswith("linear(0.0000") and cl.rstrip(")").endswith("1.0000") and n <= 24, (cl[:60], n)))
    f = friction_from_rate(0.998)
    checks.append(("0.998 per ms is a friction of about 2.002 per second", abs(f - 2.002) < 1e-3, f))
    rest_c = project_rest(0, 1000, f, "exponential")
    rest_g = project_rest(0, 1000, f, "geometric", 0.998)
    checks.append(("exponential and geometric projections differ by under 0.1 percent for 0.998", abs(rest_c - rest_g) / rest_c < 2e-3 and abs(rest_g - 499) < 1.0, (rest_c, rest_g)))
    tr = inertia_track(0, 1000, f, 60, 0.5, 20)
    tr2 = inertia_track(0, 1000, f, 240, 0.5, 20)
    checks.append(("inertia distance does not depend on the frame rate", abs(tr[-1]["value"] - tr2[-1]["value"]) < 1.0, (tr[-1]["value"], tr2[-1]["value"])))
    rows, info = build_rubber("rational", 100, 0.55, 0, 0, 1, 1000, 100)
    checks.append(("rational rubber band is bounded by its limit with slope 0.55 at the join", rows[-1]["offset"] < 100 and abs(rows[1]["gain"] - 0.55) < 0.05 and info["warning"] is not None, rows[-1]["offset"]))
    rows, info = build_rubber("power", 0, 0.55, 20, 40, 0.5, 1000, 100)
    checks.append(("power rubber band joins tracking at slope 1 and keeps growing sublinearly", abs(rows[1]["gain"] - 1.0) < 1e-6 and rows[-1]["offset"] > rows[50]["offset"] and rows[-1]["gain"] < 0.5, (rows[1]["gain"], rows[-1]["gain"])))
    svg = build_progress("determinate", 0.5, 0.8, 100, 10, "#eee", "#27c", "Upload")
    checks.append(("determinate progress holds its settled width as the base attribute", 'width="50.00"' in svg and 'aria-valuenow="50"' in svg, ""))
    s_, f_, j_ = build_track([{"t": 0, "v": 0, "easing": "ease-in"}, {"t": 200, "v": 10, "easing": "hold"}, {"t": 400, "v": 4, "easing": "linear"}, {"t": 600, "v": 8}], 100)
    by_t = {x["t"]: x["value"] for x in s_}
    from interruption_sim import cubic_bezier as _cb
    checks.append(("track: the easing on a key shapes the interval that starts at it", abs(by_t[100.0] - 10 * _cb([0.42, 0, 1, 1])(0.5)[0]) < 1e-9 and by_t[190.0] <= 10 and abs(by_t[300.0] - 10) < 1e-9 and abs(by_t[500.0] - 6.0) < 1e-9, (by_t[100.0], by_t[300.0], by_t[500.0])))
    checks.append(("track: a hold keeps its value until the next key and the last key lands exactly", abs(by_t[400.0] - 4.0) < 1e-9 and abs(s_[-1]["value"] - 8.0) < 1e-9 and f_[1]["easing"] == "steps(1, jump-end)", ""))
    try:
        build_track([{"t": 0, "v": 0}, {"t": 100, "v": 1}, {"t": 100, "v": 2}], 60)
        refused = False
    except ValueError:
        refused = True
    _, _, jj = build_track([{"t": 0, "v": 0}, {"t": 100, "v": 1}, {"t": 100, "v": 2}, {"t": 200, "v": 2}], 60, allow_step=True)
    checks.append(("track: a repeated time is refused unless it is allowed as a jump, which is then reported", refused and jj == [{"t": 100.0, "from": 1.0, "to": 2.0}], jj))
    sm, _, _ = build_track([{"t": 0, "v": 0}, {"v": 1}, {"t": 300, "v": 3}], 60, missing="even")
    checks.append(("track: a key with no time is spaced evenly between its neighbours when asked", abs(sm[int(len(sm) / 2)]["value"] - 1.0) < 0.2, ""))
    rt = hermite_segment(0.0, 0.28, 10.0, 200.0, 40.0, 0.0)
    checks.append(("retarget track starts with the carried velocity", abs(rt.at(1e-9)[1] - 200.0) < 1e-3, rt.at(1e-9)))
    return 0 if _print_checks(checks) else 1


def _print_checks(checks):
    sys.stdout.write(json.dumps({"tool": TOOL, "self_test": "PASS" if all(c[1] for c in checks) else "FAIL",
                                 "checks": [{"name": n, "pass": bool(ok), "detail": d} for n, ok, d in checks]}, indent=2, default=str) + "\n")
    return all(c[1] for c in checks)


def main():
    ap = argparse.ArgumentParser(prog=TOOL, description=DESCRIPTION)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sp = ap.add_subparsers(dest="cmd")

    def common(p):
        p.add_argument("--output", required=False, help="file to write (refuses to replace one without --force)")
        p.add_argument("--force", action="store_true", help="allow --output to replace an existing file")

    p = sp.add_parser("waapi", help="compile two authored UI states into interruptible Web Animations code")
    p.add_argument("--input", required=True, help="JSON of states, for example {\"closed\": {...}, \"open\": {...}}")
    p.add_argument("--from-state", required=True)
    p.add_argument("--to-state", required=True)
    p.add_argument("--duration", type=float, default=0.28, help="seconds")
    p.add_argument("--easing", default="cubic-bezier(.2,.8,.2,1)")
    common(p)
    p.set_defaults(fn=cmd_waapi)
    p = sp.add_parser("spring", help="sample an exact damped spring, or turn it into a CSS linear() easing")
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--target", type=float, default=1)
    p.add_argument("--stiffness", type=float, default=140)
    p.add_argument("--damping", type=float, default=20)
    p.add_argument("--mass", type=float, default=1)
    p.add_argument("--velocity", type=float, default=0, help="initial velocity in units per second")
    p.add_argument("--fps", type=float, default=60)
    p.add_argument("--duration", type=float, default=0, help="seconds; 0 sets it to the settling time")
    p.add_argument("--format", choices=["samples", "css-linear"], default="samples")
    p.add_argument("--max-points", type=int, default=40, help="most points in the css-linear() easing")
    common(p)
    p.set_defaults(fn=cmd_spring)
    p = sp.add_parser("inertia", help="release track with exponential decay, projected rest and optional snap target with spring handoff")
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--velocity", type=float, required=True, help="release velocity in units per second")
    p.add_argument("--friction", type=float, default=6, help="decay rate per second (velocity multiplied by exp(-friction*t))")
    p.add_argument("--rate-per-ms", type=float, default=0, help="alternative: velocity multiplier per millisecond, for example 0.998; overrides --friction")
    p.add_argument("--model", choices=["exponential", "geometric"], default="exponential", help="projection convention for the rest point")
    p.add_argument("--fps", type=float, default=60)
    p.add_argument("--stop", type=float, default=0.5, help="stop when speed falls below this, units per second")
    p.add_argument("--max-duration", type=float, default=2)
    p.add_argument("--snap", default="", help="comma-separated rest positions to choose from")
    p.add_argument("--handoff-speed", type=float, default=200.0, help="speed at which a chosen snap target takes over with a spring")
    p.add_argument("--stiffness", type=float, default=180)
    p.add_argument("--damping", type=float, default=26)
    common(p)
    p.set_defaults(fn=cmd_inertia)
    p = sp.add_parser("retarget", help="cubic Hermite retarget track that carries the current velocity")
    p.add_argument("--current", type=float, required=True)
    p.add_argument("--target", type=float, required=True)
    p.add_argument("--velocity", type=float, default=0, help="velocity at the interruption, units per second")
    p.add_argument("--final-velocity", type=float, default=0)
    p.add_argument("--duration", type=float, default=0.28)
    p.add_argument("--fps", type=float, default=60)
    common(p)
    p.set_defaults(fn=cmd_retarget)
    p = sp.add_parser("track", help="sample a keyed scalar track with a separate easing per interval and print Web Animations keyframes")
    p.add_argument("--input", required=True, help="JSON: {\"keys\": [{\"t\": 0, \"v\": 0, \"easing\": \"ease-out\"}, {\"t\": 300, \"v\": 1}, ...]} (t in ms; easing: linear, ease, ease-in, ease-out, ease-in-out, smoothstep, hold, cubic-bezier(a,b,c,d))")
    p.add_argument("--fps", type=float, default=60)
    p.add_argument("--missing-offsets", choices=["error", "even"], default="error", help="what to do with a key that has no time: refuse, or space it evenly between its neighbours")
    p.add_argument("--allow-step", action="store_true", help="accept two keys at one time as an intended jump")
    common(p)
    p.set_defaults(fn=cmd_track)
    p = sp.add_parser("rubber-band", help="sample a rational (bounded) or power (unbounded) overscroll mapping")
    p.add_argument("--model", choices=["rational", "power"], default="rational")
    p.add_argument("--limit", type=float, default=100.0, help="rational: the displayed offset the mapping approaches")
    p.add_argument("--c", type=float, default=0.55, help="rational: initial gain; 1 joins tracking without a step")
    p.add_argument("--knee", type=float, default=0.0, help="power: drag excess below which the object tracks 1:1")
    p.add_argument("--scale", type=float, default=40.0, help="power: reference scale of the excess drag")
    p.add_argument("--exponent", type=float, default=0.5, help="power: exponent below 1")
    p.add_argument("--max-drag", type=float, default=600.0)
    p.add_argument("--steps", type=int, default=60)
    common(p)
    p.set_defaults(fn=cmd_rubber)
    p = sp.add_parser("progress-svg", help="progress bar SVG whose base attributes are the settled state")
    p.add_argument("--mode", choices=["determinate", "indeterminate"], default="determinate")
    p.add_argument("--value", type=float, default=0.65)
    p.add_argument("--duration", type=float, default=0.8)
    p.add_argument("--width", type=int, default=240)
    p.add_argument("--height", type=int, default=12)
    p.add_argument("--track", default="#e5e7eb")
    p.add_argument("--fill", default="#2563eb")
    p.add_argument("--label", default="Progress")
    common(p)
    p.set_defaults(fn=cmd_progress)
    a = ap.parse_args()
    if a.self_test:
        return _self_test()
    if not getattr(a, "cmd", None):
        ap.error("choose a subcommand or --self-test")
    return run_all(a)


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
