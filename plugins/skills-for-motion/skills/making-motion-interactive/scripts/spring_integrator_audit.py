#!/usr/bin/env python3
"""Compare ways of advancing a live spring or damper each frame against its exact solution, at the frame rates the host will run.

For a linear spring (mass, stiffness, damping) the script builds the one-step update of explicit Euler, semi-implicit
Euler, velocity Verlet, RK4 and backward Euler as a 2x2 matrix, so it reports the spectral radius (stable or not, and
how much energy each step adds or removes), the amplitude error per period, the largest position error along the track,
overshoot, settling time, how much the result changes between frame rates, the substeps each method needs to stay inside
an error limit, and the stability limit of the frame time. A measured frame-time trace can replace fixed rates. It can also
convert a constraint stiffness to XPBD compliance per step and a PBD stiffness to its per-iteration value.
"""
from __future__ import annotations

import math
import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, nums, run_self_test, worst
from interruption_sim import spring_state

TOOL = "spring_integrator_audit"
PURPOSE = __doc__.strip().splitlines()[0]
METHODS = ("explicit-euler", "semi-implicit-euler", "velocity-verlet", "rk4", "backward-euler")
EPILOG = """Input: {"spring": {"mass": 1, "stiffness": 120, "damping": 14}, "x0": 1, "v0": 0, "duration": 2,
 "fps_list": [30, 60, 120, 144], "methods": [...], "frame_trace_ms": [16.7, 16.7, 33.4, ...], "error_limit": 0.01,
 "substeps_max": 64, "constraint": {"stiffness": 1000, "dt": 0.016, "substeps": 4, "iterations": 8, "pbd_stiffness": 0.5}}.
x is measured from the rest point. Methods: """ + ", ".join(METHODS) + """. Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


def _mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(2)) * 1.0 for j in range(2)] for i in range(2)]


def _step_matrix(method, k, c, m, dt):
    a, b = -k / m, -c / m
    if method == "explicit-euler":
        return [[1.0, dt], [dt * a, 1.0 + dt * b]]
    if method == "semi-implicit-euler":
        return [[1.0 + dt * dt * a, dt + dt * dt * b], [dt * a, 1.0 + dt * b]]
    if method == "velocity-verlet":
        # x' = x + dt v + dt^2/2 (a x + b v); v' (1 - dt b / 2) = v + dt/2 (a x + b v + a x')
        x_x, x_v = 1.0 + 0.5 * dt * dt * a, dt + 0.5 * dt * dt * b
        d = 1.0 - 0.5 * dt * b
        v_x = (0.5 * dt * a + 0.5 * dt * a * x_x) / d
        v_v = (1.0 + 0.5 * dt * b + 0.5 * dt * a * x_v) / d
        return [[x_x, x_v], [v_x, v_v]]
    if method == "rk4":
        def f(s):
            return [s[1], a * s[0] + b * s[1]]
        cols = []
        for s in ([1.0, 0.0], [0.0, 1.0]):
            k1 = f(s)
            k2 = f([s[0] + 0.5 * dt * k1[0], s[1] + 0.5 * dt * k1[1]])
            k3 = f([s[0] + 0.5 * dt * k2[0], s[1] + 0.5 * dt * k2[1]])
            k4 = f([s[0] + dt * k3[0], s[1] + dt * k3[1]])
            cols.append([s[i] + dt / 6.0 * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i]) for i in range(2)])
        return [[cols[0][0], cols[1][0]], [cols[0][1], cols[1][1]]]
    if method == "backward-euler":
        # (I - dt M) y' = y with M = [[0, 1], [a, b]]
        p, q, r, s = 1.0, -dt, -dt * a, 1.0 - dt * b
        det = p * s - q * r
        return [[s / det, -q / det], [-r / det, p / det]]
    if method == "exact":
        cols = [spring_state(k, c, m, 1.0, 0.0, dt), spring_state(k, c, m, 0.0, 1.0, dt)]
        return [[cols[0][0], cols[1][0]], [cols[0][1], cols[1][1]]]
    raise ValueError(f"unknown method {method!r}")


def spectral_radius(mat):
    tr, det = mat[0][0] + mat[1][1], mat[0][0] * mat[1][1] - mat[0][1] * mat[1][0]
    disc = tr * tr - 4 * det
    if disc >= 0:
        r = math.sqrt(disc)
        return max(abs((tr + r) / 2), abs((tr - r) / 2))
    return math.sqrt(max(det, 0.0))


def _apply(mat, x, v):
    return mat[0][0] * x + mat[0][1] * v, mat[1][0] * x + mat[1][1] * v


def track(method, k, c, m, x0, v0, dts, substeps=1):
    """Advance with the given frame times, each split into substeps; return [(t, x, v)] at frame ends."""
    t, x, v = 0.0, x0, v0
    out = [(0.0, x, v)]
    cache = {}
    for dt in dts:
        h = dt / substeps
        key = round(h, 12)
        if key not in cache:
            cache[key] = _step_matrix(method, k, c, m, h)
        for _ in range(substeps):
            x, v = _apply(cache[key], x, v)
        t += dt
        out.append((t, x, v))
        if not math.isfinite(x) or abs(x) > 1e6 * max(abs(x0), 1e-9):
            break
    return out


def exact_track(k, c, m, x0, v0, times):
    return [(t,) + spring_state(k, c, m, x0, v0, t) for t in times]


def stability_limit(method, k, c, m, hi=None):
    """Largest frame time with spectral radius below 1 (bisection), or None when stable for any tested step."""
    hi = hi or 4.0 / math.sqrt(k / m) * 8
    if spectral_radius(_step_matrix(method, k, c, m, hi)) <= 1.0 + 1e-12:
        return None
    lo = 1e-9
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if spectral_radius(_step_matrix(method, k, c, m, mid)) <= 1.0 + 1e-12:
            lo = mid
        else:
            hi = mid
    return lo


def evaluate(method, k, c, m, x0, v0, duration, dts, error_limit):
    sim = track(method, k, c, m, x0, v0, dts)
    ex = exact_track(k, c, m, x0, v0, [t for t, _, _ in sim])
    scale = max(abs(x0), abs(v0) / math.sqrt(k / m), 1e-12)
    err = max(abs(a[1] - b[1]) for a, b in zip(sim, ex)) / scale
    energy = lambda x, v: 0.5 * m * v * v + 0.5 * k * x * x
    e0 = energy(x0, v0)
    e_end = energy(sim[-1][1], sim[-1][2])
    e_exact = energy(ex[-1][1], ex[-1][2])
    over = max((abs(x) for _, x, _ in sim), default=0.0) / scale
    thr = 0.005 * scale
    settle = None
    for i in range(len(sim) - 1, -1, -1):
        if abs(sim[i][1]) > thr or abs(sim[i][2]) * 0.05 > thr:
            settle = sim[min(i + 1, len(sim) - 1)][0]
            break
    if settle is None:
        settle = 0.0
    diverged = (not math.isfinite(sim[-1][1])) or abs(sim[-1][1]) > 1e3 * scale or len(sim) < len(dts) + 1
    return {"max_position_error": err, "peak_displacement_ratio": over, "energy_end_ratio": (e_end / e0) if e0 else None,
            "energy_end_exact_ratio": (e_exact / e0) if e0 else None, "settle_time_s": settle, "diverged": bool(diverged)}


def audit(spec):
    sp = spec.get("spring") or {}
    m = num(sp.get("mass", 1), "spring.mass", exclusive_min=0)
    k = num(sp.get("stiffness", 120), "spring.stiffness", exclusive_min=0)
    c = num(sp.get("damping", 14), "spring.damping", minimum=0)
    x0 = num(spec.get("x0", 1), "x0")
    v0 = num(spec.get("v0", 0), "v0")
    dur = num(spec.get("duration", 2), "duration", exclusive_min=0)
    limit = num(spec.get("error_limit", 0.01), "error_limit", exclusive_min=0)
    smax = int(num(spec.get("substeps_max", 64), "substeps_max", minimum=1))
    methods = list(spec.get("methods") or METHODS)
    for mth in methods:
        if mth not in METHODS:
            raise ValueError(f"unknown method {mth!r}")
    omega = math.sqrt(k / m)
    zeta = c / (2 * math.sqrt(k * m))
    period = 2 * math.pi / (omega * math.sqrt(1 - zeta * zeta)) if zeta < 1 else None
    findings, rows = [], []
    fps_list = [num(f, "fps_list", exclusive_min=0) for f in (spec.get("fps_list") or [30, 60, 120, 144])]
    cases = [(f"{f:g} fps", [1.0 / f] * int(math.ceil(dur * f))) for f in fps_list]
    if spec.get("frame_trace_ms"):
        trace = [v / 1000.0 for v in nums(spec["frame_trace_ms"], "frame_trace_ms")]
        cases.append(("measured frame trace", trace))
    for mth in methods:
        per, worst_err = [], 0.0
        for label, dts in cases:
            ev = evaluate(mth, k, c, m, x0, v0, dur, dts, limit)
            mean_dt = sum(dts) / len(dts)
            rho = spectral_radius(_step_matrix(mth, k, c, m, mean_dt))
            rho_ex = spectral_radius(_step_matrix("exact", k, c, m, mean_dt))
            ev.update({"case": label, "mean_frame_ms": round(mean_dt * 1000, 4), "spectral_radius": rho, "exact_spectral_radius": rho_ex,
                       "amplitude_error_per_period": ((rho / rho_ex) ** (period / mean_dt) - 1.0) if period and rho_ex > 0 else None})
            per.append(ev)
            worst_err = max(worst_err, ev["max_position_error"] if math.isfinite(ev["max_position_error"]) else float("inf"))
            if ev["diverged"] or rho > 1.0 + 1e-9:
                findings.append(finding("FAIL", "unstable", f"{mth} diverges at {label} for this spring; use substeps, a smaller step or the exact solution",
                                        method=mth, case=label, spectral_radius=round(rho, 6)))
            elif rho > rho_ex * 1.001 and rho_ex < 1:
                findings.append(finding("WARN", "adds-energy", f"{mth} decays less than the real spring at {label}; motion rings longer than designed", method=mth, case=label,
                                        spectral_radius=round(rho, 6), exact=round(rho_ex, 6)))
            elif ev["max_position_error"] > limit:
                findings.append(finding("WARN", "error-over-limit", f"{mth} is {ev['max_position_error'] * 100:.2f} percent off the exact track at {label}, over the {limit * 100:g} percent limit",
                                        method=mth, case=label))
        need = None
        mean_dts = [(lab, dts) for lab, dts in cases]
        for sub in range(1, smax + 1):
            ok = True
            for _, dts in mean_dts:
                sim = track(mth, k, c, m, x0, v0, dts, sub)
                ex = exact_track(k, c, m, x0, v0, [t for t, _, _ in sim])
                scale = max(abs(x0), abs(v0) / omega, 1e-12)
                e = max(abs(a[1] - b[1]) for a, b in zip(sim, ex)) / scale
                if not math.isfinite(e) or e > limit:
                    ok = False
                    break
            if ok:
                need = sub
                break
        lim = stability_limit(mth, k, c, m)
        rows.append({"method": mth, "stability_limit_frame_ms": None if lim is None else round(lim * 1000, 4), "substeps_for_error_limit": need,
                     "frame_rate_dependence": worst_err, "per_case": per})
        if need is None:
            findings.append(finding("WARN", "substeps-exceeded", f"{mth} needs more than {smax} substeps to stay within the limit; prefer RK4, the exact solution or a smaller step", method=mth))
    best = min((r for r in rows if r["substeps_for_error_limit"]), key=lambda r: (r["substeps_for_error_limit"], r["frame_rate_dependence"]), default=None)
    out = {"tool": TOOL, "status": worst(findings), "spring": {"mass": m, "stiffness": k, "damping": c, "omega_rad_s": omega, "damping_ratio": zeta,
                                                                "period_s": period}, "cases": [lab for lab, _ in cases], "methods": rows,
           "cheapest_within_limit": best["method"] if best else None, "findings": findings,
           "note": "For a linear spring the exact solution costs one exp, one sin and one cos per frame and has no frame-rate dependence; use it where the force law is linear."}
    con = spec.get("constraint")
    if con:
        out["constraint"] = constraint_report(con)
    return out


def constraint_report(con):
    stiff = num(con.get("stiffness", 1000), "constraint.stiffness", exclusive_min=0)
    dt = num(con.get("dt", 1 / 60), "constraint.dt", exclusive_min=0)
    sub = int(num(con.get("substeps", 1), "constraint.substeps", minimum=1))
    it = int(num(con.get("iterations", 1), "constraint.iterations", minimum=1))
    h = dt / sub
    alpha = 1.0 / stiff
    rep = {"compliance_alpha_m_per_N": alpha, "substep_h_s": h, "alpha_tilde": alpha / (h * h),
           "note": "XPBD uses alpha / h^2 per substep, so the physical stiffness stays 1/alpha when dt, substeps or iterations change."}
    if con.get("pbd_stiffness") is not None:
        s = num(con["pbd_stiffness"], "constraint.pbd_stiffness", minimum=0, maximum=1)
        rep["pbd_per_iteration_stiffness"] = 1.0 - (1.0 - s) ** (1.0 / it)
        rep["pbd_note"] = "PBD stiffness s applied once per iteration compounds to 1-(1-s)^n; a stiffness tuned at one iteration count changes with n and with the time step."
    return rep


def _self_test():
    checks = []
    k, c, m = 120.0, 14.0, 1.0
    ex = _step_matrix("exact", k, c, m, 1 / 60)
    s = spring_state(k, c, m, 1.0, 0.0, 1 / 60)
    checks.append(("exact one-step matrix matches the closed form", abs(ex[0][0] - s[0]) < 1e-12 and abs(ex[1][0] - s[1]) < 1e-12, ""))
    # semi-implicit Euler has a known stability limit for the undamped oscillator: dt < 2/omega
    om = math.sqrt(k / m)
    lim = stability_limit("semi-implicit-euler", k, 0.0, m)
    checks.append(("semi-implicit Euler undamped stability limit is 2/omega", lim is not None and abs(lim - 2.0 / om) < 1e-6 * (2.0 / om), (lim, 2.0 / om)))
    checks.append(("explicit Euler adds energy for any step (undamped radius above 1)", spectral_radius(_step_matrix("explicit-euler", k, 0.0, m, 1e-3)) > 1.0, ""))
    checks.append(("backward Euler never exceeds radius 1", stability_limit("backward-euler", k, c, m) is None, ""))
    checks.append(("rk4 one-step error is much smaller than semi-implicit at 60 fps", abs(_apply(_step_matrix("rk4", k, c, m, 1 / 60), 1.0, 0.0)[0] - s[0]) < abs(_apply(_step_matrix("semi-implicit-euler", k, c, m, 1 / 60), 1.0, 0.0)[0] - s[0]) / 50, ""))
    stiff = audit({"spring": {"mass": 1, "stiffness": 20000, "damping": 40}, "x0": 1, "duration": 1, "fps_list": [30, 60]})
    byname = {r["method"]: r for r in stiff["methods"]}
    checks.append(("a stiff spring at 30 fps diverges with explicit Euler (FAIL) but not backward Euler", stiff["status"] == "FAIL" and any(f["details"]["method"] == "explicit-euler" and f["code"] == "unstable" for f in stiff["findings"]) and not byname["backward-euler"]["per_case"][0]["diverged"], ""))
    soft = audit({"spring": {"mass": 1, "stiffness": 120, "damping": 14}, "x0": 1, "duration": 2, "fps_list": [60, 144], "frame_trace_ms": [16.7] * 60 + [50.0] * 3 + [16.7] * 40})
    sb = {r["method"]: r for r in soft["methods"]}
    checks.append(("rk4 needs fewer substeps than explicit Euler", sb["rk4"]["substeps_for_error_limit"] is not None and sb["rk4"]["substeps_for_error_limit"] < (sb["explicit-euler"]["substeps_for_error_limit"] or 10 ** 9), (sb["rk4"]["substeps_for_error_limit"], sb["explicit-euler"]["substeps_for_error_limit"])))
    checks.append(("a measured frame trace is analysed as its own case", "measured frame trace" in soft["cases"], soft["cases"]))
    con = constraint_report({"stiffness": 1000, "dt": 1 / 60, "substeps": 4, "iterations": 8, "pbd_stiffness": 0.5})
    checks.append(("XPBD alpha-tilde is alpha / h^2", abs(con["alpha_tilde"] - (1 / 1000) / ((1 / 240) ** 2)) < 1e-9 and abs(con["pbd_per_iteration_stiffness"] - (1 - 0.5 ** (1 / 8))) < 1e-12, con["alpha_tilde"]))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    out = audit(load_json(path))
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
