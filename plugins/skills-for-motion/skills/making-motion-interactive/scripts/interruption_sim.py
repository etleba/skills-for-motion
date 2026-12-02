#!/usr/bin/env python3
"""Simulate in-flight animation that is interrupted and retargeted, sampled on real curves, and measure the handoff.

The first move runs on smoothstep, linear, a cubic-bezier (CSS time inversion) or a damped spring. One or more
interrupts then hand the current position and velocity to a new move with a chosen policy: cubic-hermite (velocity
matched), additive-blend (old velocity decays while the new curve takes over), spring (state carried into a spring),
linear, restart-zero-velocity (the stale restart) or restart-from-start. The report gives position, velocity and
acceleration just before and after each handoff, the largest speed and overshoot, runaway speed over repeated
retargets, and the sampled track.
"""
from __future__ import annotations

import math
import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst

TOOL = "interruption_sim"
PURPOSE = __doc__.strip().splitlines()[0]
POLICIES = ("cubic-hermite", "additive-blend", "spring", "linear", "restart-zero-velocity", "restart-from-start")
EPILOG = """Single interrupt (original form): start, target, duration, interrupt_time, new_target, new_duration, retarget,
incoming_velocity, final_velocity, velocity_tolerance, fps.
Extensions: curve ("smoothstep", "linear", {"type": "cubic-bezier", "p": [x1, y1, x2, y2]}, {"type": "spring", "stiffness", "damping", "mass", "initial_velocity"}),
interrupts [{"time", "new_target", "new_duration", "retarget", "final_velocity"}] (absolute times from the start),
spring {"stiffness", "damping", "mass"} (for retarget "spring"), blend_tau (additive-blend decay, default new_duration/4),
bounds [low, high] (overshoot check), position_tolerance, runaway_factor (default 3), include_samples (default true).
Policies: """ + ", ".join(POLICIES) + """.
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


# ---- curves: f(u) -> (value, derivative) for u in [0, 1]
def smoothstep(u):
    return u * u * (3 - 2 * u), 6 * u * (1 - u)


def linear(u):
    return u, 1.0


def cubic_bezier(p):
    x1, y1, x2, y2 = p
    if not (0 <= x1 <= 1 and 0 <= x2 <= 1):
        raise ValueError("cubic-bezier x control values must lie in [0, 1]")

    def bez(a, b, s):
        return 3 * a * s * (1 - s) ** 2 + 3 * b * s * s * (1 - s) + s ** 3

    def dbez(a, b, s):
        return 3 * a * (1 - s) ** 2 + 6 * (b - a) * s * (1 - s) + 3 * (1 - b) * s * s

    def f(u):
        u = min(1.0, max(0.0, u))
        lo, hi, s = 0.0, 1.0, u
        for _ in range(60):  # solve x(s) = u by bisection (monotone for x control values in [0, 1])
            s = 0.5 * (lo + hi)
            if bez(x1, x2, s) < u:
                lo = s
            else:
                hi = s
        dx = dbez(x1, x2, s)
        dy = dbez(y1, y2, s)
        return bez(y1, y2, s), (dy / dx if abs(dx) > 1e-12 else 0.0)
    return f


def make_curve(spec):
    if spec is None or spec == "smoothstep":
        return smoothstep
    if spec == "linear":
        return linear
    if isinstance(spec, dict) and spec.get("type") == "cubic-bezier":
        p = spec.get("p")
        if not isinstance(p, list) or len(p) != 4:
            raise ValueError("curve.p must be [x1, y1, x2, y2]")
        return cubic_bezier([num(v, "curve.p") for v in p])
    raise ValueError(f"unsupported curve {spec!r}")


def spring_state(k, c, m, x0, v0, t):
    """Damped oscillator x'' = -(k/m)x - (c/m)x' from x0, v0 (relative to the rest point): returns (x, v) at t."""
    w2 = k / m
    z = c / (2.0 * math.sqrt(k * m))
    if t <= 0:
        return x0, v0
    if abs(z - 1.0) < 1e-9:
        w = math.sqrt(w2)
        e = math.exp(-w * t)
        a = x0
        b = v0 + w * x0
        return e * (a + b * t), e * (b - w * (a + b * t))
    if z < 1.0:
        wd = math.sqrt(w2) * math.sqrt(1 - z * z)
        s = z * math.sqrt(w2)
        e = math.exp(-s * t)
        a = x0
        b = (v0 + s * x0) / wd
        cs, sn = math.cos(wd * t), math.sin(wd * t)
        return e * (a * cs + b * sn), e * (-s * (a * cs + b * sn) + wd * (-a * sn + b * cs))
    r = math.sqrt(w2) * math.sqrt(z * z - 1)
    s = z * math.sqrt(w2)
    r1, r2 = -s + r, -s - r
    c2 = (v0 - r1 * x0) / (r2 - r1)
    c1 = x0 - c2
    return c1 * math.exp(r1 * t) + c2 * math.exp(r2 * t), c1 * r1 * math.exp(r1 * t) + c2 * r2 * math.exp(r2 * t)


def spring_settle_time(k, c, m, x0, v0, band=0.005, limit=10.0):
    dt = 1.0 / 240.0
    scale = max(abs(x0), 1e-9)
    t, last_out = 0.0, 0.0
    while t < limit:
        x, v = spring_state(k, c, m, x0, v0, t)
        if abs(x) > band * scale or abs(v) * 0.05 > band * scale:
            last_out = t
        t += dt
    return min(limit, last_out + dt)


class Segment:
    """A move from time t0 with position and velocity functions of absolute time."""

    def __init__(self, t0, dur, p0, v0, target, kind, fn):
        self.t0, self.dur, self.p0, self.v0, self.target, self.kind, self.fn = t0, dur, p0, v0, target, kind, fn

    def at(self, t):
        return self.fn(t)

    @property
    def end(self):
        return self.t0 + self.dur


def curve_segment(t0, dur, p0, target, curve, kind="curve"):
    def fn(t):
        u = min(1.0, max(0.0, (t - t0) / dur)) if dur > 0 else 1.0
        y, dy = curve(u)
        v = (target - p0) * dy / dur if dur > 0 and 0.0 < u < 1.0 or (dur > 0 and u in (0.0, 1.0) and dy != 0) else 0.0
        if u >= 1.0:
            return target, 0.0
        return p0 + (target - p0) * y, v
    return Segment(t0, dur, p0, None, target, kind, fn)


def hermite_segment(t0, dur, p0, v0, target, vf):
    def fn(t):
        u = min(1.0, max(0.0, (t - t0) / dur))
        h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
        d00, d10, d01, d11 = 6 * u * u - 6 * u, 3 * u * u - 4 * u + 1, -6 * u * u + 6 * u, 3 * u * u - 2 * u
        pos = h00 * p0 + h10 * dur * v0 + h01 * target + h11 * dur * vf
        vel = (d00 * p0 + d10 * dur * v0 + d01 * target + d11 * dur * vf) / dur
        return (pos, vel) if u < 1.0 else (target, vf)
    return Segment(t0, dur, p0, v0, target, "cubic-hermite", fn)


def spring_segment(t0, p0, v0, target, k, c, m, dur=None):
    x0 = p0 - target
    if dur is None:
        dur = spring_settle_time(k, c, m, x0, v0)

    def fn(t):
        x, v = spring_state(k, c, m, x0, v0, max(0.0, t - t0))
        return target + x, v
    return Segment(t0, dur, p0, v0, target, "spring", fn)


def additive_segment(t0, dur, p0, v_in, target, curve, tau):
    base = curve_segment(t0, dur, p0, target, curve)
    v_base0 = base.at(t0 + 1e-9)[1]
    vd = v_in - v_base0

    def fn(t):
        pos, vel = base.at(t)
        s = max(0.0, t - t0)
        e = math.exp(-s / tau)
        return pos + vd * s * e, vel + vd * e * (1 - s / tau)
    return Segment(t0, dur, p0, v_in, target, "additive-blend", fn)


def state_at(seg, t):
    if t >= seg.end and seg.kind not in ("spring",):
        return seg.target, 0.0
    return seg.at(t)


def build_first(spec):
    start = num(spec.get("start", 0), "start")
    target = num(spec.get("target", 1), "target")
    dur = num(spec.get("duration", 1), "duration", exclusive_min=0)
    c = spec.get("curve")
    if isinstance(c, dict) and c.get("type") == "spring":
        k, cd, m = (num(c.get("stiffness", 120), "stiffness", exclusive_min=0), num(c.get("damping", 14), "damping", minimum=0),
                    num(c.get("mass", 1), "mass", exclusive_min=0))
        return spring_segment(0.0, start, num(c.get("initial_velocity", 0), "initial_velocity"), target, k, cd, m), (k, cd, m)
    return curve_segment(0.0, dur, start, target, make_curve(c)), None


def interrupt_list(spec):
    if spec.get("interrupts"):
        out = []
        for i, it in enumerate(spec["interrupts"]):
            out.append({"time": num(it.get("time"), f"interrupts[{i}].time", minimum=0), "new_target": num(it.get("new_target"), f"interrupts[{i}].new_target"),
                        "new_duration": num(it.get("new_duration", spec.get("new_duration", spec.get("duration", 1))), "new_duration", exclusive_min=0),
                        "retarget": str(it.get("retarget", spec.get("retarget", "cubic-hermite"))), "final_velocity": num(it.get("final_velocity", 0), "final_velocity")})
        return sorted(out, key=lambda x: x["time"])
    dur = num(spec.get("duration", 1), "duration", exclusive_min=0)
    t = num(spec.get("interrupt_time"), "interrupt_time", minimum=0)
    if not (0 <= t <= dur) or num(spec.get("new_duration", dur), "new_duration") <= 0:
        raise ValueError("interrupt_time must lie in [0,duration] and new_duration > 0")
    return [{"time": t, "new_target": num(spec.get("new_target"), "new_target"), "new_duration": num(spec.get("new_duration", dur), "new_duration", exclusive_min=0),
             "retarget": str(spec.get("retarget", "cubic-hermite")), "final_velocity": num(spec.get("final_velocity", 0), "final_velocity")}]


def simulate(spec):
    fps = num(spec.get("fps", 60), "fps", exclusive_min=0)
    first, spring_params = build_first(spec)
    segs = [first]
    boundaries = []
    findings = []
    sp = spec.get("spring") or {}
    k = num(sp.get("stiffness", spring_params[0] if spring_params else 160), "spring.stiffness", exclusive_min=0)
    cd = num(sp.get("damping", spring_params[1] if spring_params else 18), "spring.damping", minimum=0)
    m = num(sp.get("mass", spring_params[2] if spring_params else 1), "spring.mass", exclusive_min=0)
    pol_tol = num(spec.get("position_tolerance", 1e-6), "position_tolerance", minimum=0)
    v_tol = num(spec.get("velocity_tolerance", 1e-8), "velocity_tolerance", minimum=0)
    eps = 0.5 / fps / 100.0
    for it in interrupt_list(spec):
        cur = segs[-1]
        t = it["time"]
        if t < cur.t0 - 1e-12:
            raise ValueError("interrupts must be ordered and each must come after the previous one started")
        pos, vel = state_at(cur, t)
        if spec.get("incoming_velocity") is not None and len(segs) == 1:
            vel = num(spec["incoming_velocity"], "incoming_velocity")
        pol = it["retarget"]
        if pol not in POLICIES:
            raise ValueError(f"retarget must be one of {', '.join(POLICIES)}")
        nd, tg = it["new_duration"], it["new_target"]
        if pol == "cubic-hermite":
            nxt = hermite_segment(t, nd, pos, vel, tg, it["final_velocity"])
        elif pol == "linear":
            nxt = curve_segment(t, nd, pos, tg, linear, "linear")
        elif pol == "restart-zero-velocity":
            nxt = curve_segment(t, nd, pos, tg, make_curve(spec.get("curve") if not isinstance(spec.get("curve"), dict) or spec["curve"].get("type") != "spring" else None), "restart-zero-velocity")
        elif pol == "restart-from-start":
            nxt = curve_segment(t, nd, segs[0].p0, tg, make_curve(spec.get("curve") if not isinstance(spec.get("curve"), dict) or spec["curve"].get("type") != "spring" else None), "restart-from-start")
        elif pol == "additive-blend":
            tau = num(spec.get("blend_tau", nd / 4.0), "blend_tau", exclusive_min=0)
            nxt = additive_segment(t, nd, pos, vel, tg, make_curve(None), tau)
        else:
            nxt = spring_segment(t, pos, vel, tg, k, cd, m, nd if spec.get("spring_fixed_duration") else None)
        before = (cur.at(t - eps) if t - eps >= cur.t0 else (pos, vel))
        after = nxt.at(t + eps)
        boundaries.append({"time": t, "policy": pol, "position_before": before[0], "position_after": after[0], "velocity_before": before[1], "velocity_after": after[1],
                           "incoming_velocity": vel, "outgoing_velocity": nxt.at(t)[1], "position_at_interrupt": pos})
        segs.append(nxt)
    end = max(s.end for s in segs) + 0.25
    n = int(math.ceil(end * fps))
    samples = []
    for i in range(n + 1):
        t = i / fps
        active = segs[0]
        for s in segs:
            if s.t0 <= t + 1e-12:
                active = s
        p, v = state_at(active, t)
        samples.append((t, p, v))
    accel = [(samples[i + 1][2] - samples[i - 1][2]) * fps / 2.0 for i in range(1, len(samples) - 1)]
    peak_speed = max(abs(s[2]) for s in samples)
    first_peak = max((abs(s[2]) for s in samples if s[0] <= (boundaries[0]["time"] if boundaries else end)), default=0.0)
    for b in boundaries:
        b["position_jump"] = abs(b["position_after"] - b["position_before"])
        b["velocity_jump"] = abs(b["outgoing_velocity"] - b["incoming_velocity"])
        if b["position_jump"] > max(pol_tol, abs(b["incoming_velocity"]) * 2 * eps + 1e-9):
            findings.append(finding("FAIL", "position-discontinuity", "the handoff jumps in position; start the new move from the displayed position", time=b["time"], jump=b["position_jump"], policy=b["policy"]))
        if b["velocity_jump"] > v_tol:
            findings.append(finding("WARN", "velocity-discontinuity", "retarget resets or changes incoming velocity; use cubic-hermite, additive-blend or spring to keep it",
                                    time=b["time"], incoming=b["incoming_velocity"], outgoing=b["outgoing_velocity"], difference=b["velocity_jump"]))
    bounds = spec.get("bounds")
    if bounds is not None:
        lo, hi = num(bounds[0], "bounds[0]"), num(bounds[1], "bounds[1]")
        out = [s[1] for s in samples if s[1] < lo - 1e-9 or s[1] > hi + 1e-9]
        if out:
            findings.append(finding("WARN", "overshoot-outside-bounds", "the track leaves the allowed range; lower the velocity carried in, add damping or clamp", worst_value=max(out, key=lambda x: max(lo - x, x - hi))))
    factor = num(spec.get("runaway_factor", 3), "runaway_factor", exclusive_min=1)
    if len(boundaries) >= 3 and first_peak > 0 and peak_speed > factor * first_peak:
        findings.append(finding("FAIL", "runaway-speed", f"peak speed grew to {peak_speed:.3g}, over {factor:g} times the first move's {first_peak:.3g}, across repeated retargets; bound the carried velocity or add damping",
                                peak_speed=peak_speed, first_peak=first_peak))
    last_target = segs[-1].target
    final_error = abs(samples[-1][1] - last_target)
    if final_error > max(1e-3 * (abs(last_target) + 1), pol_tol):
        findings.append(finding("WARN", "does-not-land", "the last move ends away from its target", error=final_error))
    first_b = boundaries[0] if boundaries else {}
    out = {"tool": TOOL, "status": worst(findings),
           "interrupt": {"time": first_b.get("time"), "position": first_b.get("position_at_interrupt"), "incoming_velocity": first_b.get("incoming_velocity")},
           "retarget": first_b.get("policy"), "outgoing_velocity": first_b.get("outgoing_velocity"),
           "velocity_difference": first_b.get("velocity_jump"), "boundaries": boundaries,
           "peak_speed": peak_speed, "max_acceleration": max((abs(a) for a in accel), default=0.0), "final_position": samples[-1][1], "final_error": final_error,
           "findings": findings}
    if spec.get("include_samples", True):
        out["samples"] = [{"t": round(t, 6), "value": p, "velocity": v} for t, p, v in samples]
    return out


def _self_test():
    checks = []
    original_form = {"start": 0, "target": 100, "duration": 1, "interrupt_time": 0.4, "new_target": 20, "new_duration": 0.5, "retarget": "cubic-hermite"}
    r = simulate(original_form)
    exp_v = 100 * 6 * 0.4 * 0.6 / 1.0
    checks.append(("original hermite retarget keeps smoothstep velocity", abs(r["interrupt"]["incoming_velocity"] - exp_v) < 1e-9 and r["velocity_difference"] < 1e-8 and r["status"] == "PASS", (r["interrupt"]["incoming_velocity"], r["velocity_difference"])))
    r2 = simulate(dict(original_form, retarget="linear"))
    checks.append(("linear retarget loses velocity (WARN)", r2["status"] == "WARN" and r2["velocity_difference"] > 1.0, r2["velocity_difference"]))
    r3 = simulate(dict(original_form, retarget="restart-zero-velocity"))
    checks.append(("restart from current at zero velocity is a velocity jump of the incoming speed", abs(r3["velocity_difference"] - exp_v) < 1e-6, r3["velocity_difference"]))
    r4 = simulate(dict(original_form, retarget="restart-from-start"))
    checks.append(("restart from the original start snaps in position (FAIL)", r4["status"] == "FAIL" and any(f["code"] == "position-discontinuity" for f in r4["findings"]), [f["code"] for f in r4["findings"]]))
    r5 = simulate(dict(original_form, retarget="additive-blend"))
    checks.append(("additive blend keeps incoming velocity and lands within 0.5 percent", r5["velocity_difference"] < 1e-6 and abs(r5["final_position"] - 20) < 0.1, (r5["velocity_difference"], r5["final_position"])))
    r6 = simulate(dict(original_form, retarget="spring", spring={"stiffness": 200, "damping": 22, "mass": 1}))
    checks.append(("spring retarget carries velocity and settles on the target", r6["velocity_difference"] < 1e-6 and abs(r6["final_position"] - 20) < 0.5, (r6["velocity_difference"], r6["final_position"])))
    # spring closed form against the semi-implicit integration at a small step
    x, v, dt, k, c, m = 1.0, 0.0, 1e-5, 100.0, 4.0, 1.0
    for _ in range(int(0.5 / dt)):
        v += (-k * x - c * v) / m * dt
        x += v * dt
    xa, va = spring_state(k, c, m, 1.0, 0.0, 0.5)
    checks.append(("analytic spring matches fine numerical integration", abs(x - xa) < 1e-4 and abs(v - va) < 1e-3, (x, xa)))
    for z_name, c_val in (("underdamped", 4.0), ("critical", 20.0), ("overdamped", 60.0)):
        xa, _ = spring_state(100.0, c_val, 1.0, 1.0, -2.0, 0.0)
        xb, _ = spring_state(100.0, c_val, 1.0, 1.0, -2.0, 1e-9)
        checks.append((f"{z_name} spring starts at x0", abs(xa - 1.0) < 1e-12 and abs(xb - 1.0) < 1e-6, ""))
    f = cubic_bezier([0.25, 0.1, 0.25, 1.0])
    y, dy = f(0.5)
    checks.append(("CSS ease at t=0.5 is about 0.802 and monotone", abs(y - 0.8024) < 2e-3 and dy > 0, y))
    rapid = simulate({"start": 0, "target": 1, "duration": 0.4, "curve": {"type": "spring", "stiffness": 300, "damping": 12, "mass": 1}, "retarget": "spring",
                      "spring": {"stiffness": 300, "damping": 12, "mass": 1}, "include_samples": False,
                      "interrupts": [{"time": 0.05 * i, "new_target": (i % 2) * 1.0} for i in range(1, 9)]})
    checks.append(("eight rapid spring retargets do not run away", not any(f["code"] == "runaway-speed" for f in rapid["findings"]), rapid["peak_speed"]))
    bad = simulate({"start": 0, "target": 1, "duration": 0.3, "retarget": "restart-zero-velocity", "include_samples": False,
                    "interrupts": [{"time": 0.1, "new_target": 0}]})
    checks.append(("zero-velocity restart is reported as velocity-discontinuity", any(f["code"] == "velocity-discontinuity" for f in bad["findings"]), ""))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    out = simulate(load_json(path))
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
