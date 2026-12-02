#!/usr/bin/env python3
"""Analyse an input-to-motion transfer function: dead zone, clamp, curve, overscroll resistance, hysteresis chatter and gain, monotonicity and continuity; map a raster grid to the display and the pointer.

Three analyses share one input file. mapping + input_samples samples the transfer function (dead zone, clamp, smoothstep,
smootherstep or power curve, optional rational or power overscroll beyond the range) and reports gain, monotonicity, jumps and
the gain step where overscroll joins normal tracking. mapping.hysteresis + trace replays a noisy input through enter and exit
thresholds and counts state toggles with and without hysteresis. raster maps a logical grid, backing store, CSS size and device
pixel ratio, reporting uneven cell replication, resampling and the pointer round trip.
"""
from __future__ import annotations

import math
import statistics
import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst

TOOL = "input_motion_map"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """mapping: {"input_min", "input_max", "output_min", "output_max", "dead_zone", "center", "clamp", "curve": "linear" | "smoothstep" | "smootherstep" | {"type": "power", "exponent": 0.5},
  "overscroll": {"model": "rational", "limit": 100, "c": 0.55} | {"model": "power", "knee": 0, "scale": 40, "exponent": 0.5},
  "hysteresis": {"enter": 0.6, "exit": 0.4}}, input_samples [..], expected_direction, max_jump, trace [..] (time-ordered inputs for hysteresis),
raster: {"logical_w", "logical_h", "backing_w", "backing_h", "css_w", "css_h", "dpr", "filter": "nearest" | "smooth", "origin_css": [x, y]}.
Overscroll applies only when clamp is false. Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


def map_scalar(x, m):
    imin, imax = num(m.get("input_min", 0), "mapping.input_min"), num(m.get("input_max", 1), "mapping.input_max")
    omin, omax = num(m.get("output_min", 0), "mapping.output_min"), num(m.get("output_max", 1), "mapping.output_max")
    if imax <= imin:
        raise ValueError("input_max must exceed input_min")
    dz = max(0.0, num(m.get("dead_zone", 0), "mapping.dead_zone"))
    center = num(m.get("center", 0.0 if imin <= 0 <= imax else imin), "mapping.center")
    if not imin <= center <= imax:
        raise ValueError("mapping.center must lie inside the input range")
    clamp = bool(m.get("clamp", True))
    raw = x
    excess = 0.0
    if clamp:
        x = min(imax, max(imin, x))
    elif x > imax or x < imin:
        excess = (x - imax) if x > imax else (x - imin)
        x = imax if x > imax else imin
    lo, hi = max(imin, center - dz), min(imax, center + dz)
    u_center = (center - imin) / (imax - imin)
    if lo <= x <= hi:
        u = u_center
    elif x < lo:
        u = u_center * (x - imin) / max(lo - imin, 1e-12)
    else:
        u = u_center + (1 - u_center) * (x - hi) / max(imax - hi, 1e-12)
    u = min(1, max(0, u))
    curve = m.get("curve", "linear")
    if curve == "linear":
        v = u
    elif curve == "smoothstep":
        v = u * u * (3 - 2 * u)
    elif curve == "smootherstep":
        v = u ** 3 * (u * (u * 6 - 15) + 10)
    elif isinstance(curve, dict) and curve.get("type") == "power":
        exp = num(curve.get("exponent", 1), "mapping.curve.exponent", exclusive_min=0)
        v = u ** exp
    else:
        raise ValueError(f"unsupported mapping curve: {curve}")
    out = omin + (omax - omin) * v
    if excess:
        over = m.get("overscroll")
        if over:
            sign = 1.0 if excess > 0 else -1.0
            e = abs(excess) * abs((omax - omin) / (imax - imin))
            if over.get("model", "rational") == "rational":
                limit, c = num(over.get("limit", 100), "overscroll.limit", exclusive_min=0), num(over.get("c", 0.55), "overscroll.c", exclusive_min=0)
                off = limit * (1 - 1 / (e * c / limit + 1))
            elif over["model"] == "power":
                knee, scale, p = (num(over.get("knee", 0), "overscroll.knee", minimum=0), num(over.get("scale", 40), "overscroll.scale", exclusive_min=0),
                                  num(over.get("exponent", 0.5), "overscroll.exponent", exclusive_min=0, maximum=1))
                off = e if e <= knee else knee + scale / p * ((1 + (e - knee) / scale) ** p - 1)
            else:
                raise ValueError("overscroll.model must be rational or power")
            out += sign * off * (1 if omax >= omin else -1)
        # with no overscroll model the output stays at the edge (a hard clamp that ignores the excess)
    return out, raw, x


def analyse_transfer(spec, findings):
    if "input_samples" not in spec and "samples" in spec:
        xs = [num(s.get("input", s.get("x")), f"samples[{i}].input") for i, s in enumerate(spec["samples"])]
    else:
        xs = [num(x, f"input_samples[{i}]") for i, x in enumerate(spec.get("input_samples", []))]
    if len(xs) < 2:
        raise ValueError("input_samples must contain at least two values")
    m = spec.get("mapping", {})
    if not isinstance(m, dict):
        raise ValueError("mapping must be an object")
    rows = []
    for x in xs:
        y, raw, xc = map_scalar(x, m)
        rows.append({"input": raw, "mapped_input": xc, "output": y})
    rows.sort(key=lambda r: r["input"])
    slopes, jumps = [], []
    for a, b in zip(rows, rows[1:]):
        dx = b["input"] - a["input"]
        if dx <= 0:
            continue
        slopes.append((b["output"] - a["output"]) / dx)
        jumps.append(abs(b["output"] - a["output"]))
    direction = str(spec.get("expected_direction", "increasing"))
    if direction == "increasing" and any(s < -1e-9 for s in slopes):
        findings.append(finding("FAIL", "non-monotone", "output reverses while the input increases"))
    if direction == "decreasing" and any(s > 1e-9 for s in slopes):
        findings.append(finding("FAIL", "non-monotone", "output increases where a decreasing response was expected"))
    if spec.get("max_jump") is not None:
        mj = num(spec["max_jump"], "max_jump")
        bad = [j for j in jumps if j > mj]
        if bad:
            findings.append(finding("WARN", "continuity-jump", "adjacent sampled outputs jump by more than the threshold; add samples or smooth the join", peak=max(bad), threshold=mj))
    over = m.get("overscroll")
    join = None
    if over and not bool(m.get("clamp", True)):
        imax, imin = num(m.get("input_max", 1), "input_max"), num(m.get("input_min", 0), "input_min")
        h = (imax - imin) * 1e-4
        y0, _, _ = map_scalar(imax, m)
        y1, _, _ = map_scalar(imax + h, m)
        inside, _, _ = map_scalar(imax - h, m)
        g_in, g_out = (y0 - inside) / h, (y1 - y0) / h
        join = {"gain_inside": g_in, "gain_outside": g_out, "gain_step": g_out - g_in}
        if abs(g_in) > 1e-9 and abs(g_out / g_in - 1) > 0.05:
            findings.append(finding("WARN", "overscroll-gain-step", "gain changes where overscroll starts, so the object seems to stiffen or slip at the boundary; choose c=1 (rational) or a power knee with slope 1",
                                    gain_inside=g_in, gain_outside=g_out))
        far = map_scalar(imax + 1e6 * (imax - imin), m)[0]
        join["bounded"] = over.get("model", "rational") == "rational"
        join["offset_at_extreme"] = far
    return {"mapping": m, "samples": rows,
            "gain": {"min": min(slopes) if slopes else None, "max": max(slopes) if slopes else None, "median": statistics.median(slopes) if slopes else None},
            "peak_sample_jump": max(jumps) if jumps else 0.0, "overscroll_join": join}


def analyse_hysteresis(spec, findings):
    h = spec.get("mapping", {}).get("hysteresis")
    if not h:
        return None
    m = spec.get("mapping", {})
    lo_r, hi_r = min(num(m.get("input_min", 0), "input_min"), num(m.get("input_max", 1), "input_max")), max(num(m.get("input_min", 0), "input_min"), num(m.get("input_max", 1), "input_max"))
    enter, exit_ = num(h.get("enter"), "hysteresis.enter"), num(h.get("exit"), "hysteresis.exit")
    if enter == exit_:
        findings.append(finding("WARN", "zero-hysteresis", "enter and exit thresholds are identical; noise around the threshold will make the state chatter"))
    for name, v in (("enter", enter), ("exit", exit_)):
        if not lo_r <= v <= hi_r:
            findings.append(finding("FAIL", "hysteresis-range", f"{name} threshold lies outside the input range"))
    if enter < exit_:
        findings.append(finding("FAIL", "hysteresis-order", "enter is below exit, so a rising input leaves the state before it can enter; swap them"))
    out = {"enter": enter, "exit": exit_, "band": enter - exit_}
    trace = spec.get("trace")
    if trace:
        xs = [num(v, f"trace[{i}]") for i, v in enumerate(trace)]
        state, toggles = False, 0
        single, prev = 0, None
        mid = (enter + exit_) / 2
        for x in xs:
            if not state and x >= enter:
                state, toggles = True, toggles + 1
            elif state and x <= exit_:
                state, toggles = False, toggles + 1
            cur = x >= mid
            if prev is not None and cur != prev:
                single += 1
            prev = cur
        out.update({"toggles_with_hysteresis": toggles, "toggles_with_single_threshold": single})
        if single > 2 * max(toggles, 1) and single - toggles >= 2:
            out["effect"] = f"hysteresis removed {single - toggles} spurious toggles"
        elif toggles > 2 and abs(single - toggles) <= 1:
            findings.append(finding("WARN", "chatter-remains", "the trace still toggles repeatedly; widen the band or filter the input", toggles=toggles))
    return out


def analyse_raster(r, findings):
    lw, lh = num(r.get("logical_w"), "logical_w", exclusive_min=0), num(r.get("logical_h"), "logical_h", exclusive_min=0)
    cw, ch = num(r.get("css_w"), "css_w", exclusive_min=0), num(r.get("css_h"), "css_h", exclusive_min=0)
    dpr = num(r.get("dpr", 1), "dpr", exclusive_min=0)
    bw, bh = num(r.get("backing_w", lw), "backing_w", exclusive_min=0), num(r.get("backing_h", lh), "backing_h", exclusive_min=0)
    filt = r.get("filter", "nearest")
    dev_w, dev_h = cw * dpr, ch * dpr
    sx, sy = dev_w / lw, dev_h / lh
    out = {"device_pixels": [dev_w, dev_h], "device_px_per_cell": [sx, sy], "css_px_per_cell": [cw / lw, ch / lh]}
    if abs(sx - sy) > 1e-6:
        findings.append(finding("WARN", "anisotropic-scale", "cells are not square on the display; correct the aspect ratio or letterbox", scale=[sx, sy]))
    integer = abs(sx - round(sx)) < 1e-6 and abs(sy - round(sy)) < 1e-6 and round(sx) >= 1
    if filt == "nearest":
        widths = sorted({int(math.floor((i + 1) * sx) - math.floor(i * sx)) for i in range(int(lw))})
        out["cell_width_device_px"] = widths
        if not integer and len(widths) > 1:
            findings.append(finding("WARN", "uneven-cells", f"nearest-neighbour scaling gives cells {widths[0]} to {widths[-1]} device pixels wide, so the grid shimmers when it moves; scale by an integer, or snap the position and size to whole device pixels",
                                    scale=[sx, sy]))
    elif not integer:
        out["resampling"] = "smooth filtering blends neighbouring cells"
    if (bw, bh) != (dev_w, dev_h):
        out["backing_vs_device"] = [bw / dev_w, bh / dev_h]
        if abs(bw - dev_w) > 0.5 or abs(bh - dev_h) > 0.5:
            findings.append(finding("WARN", "backing-store-mismatch", f"the backing store is {bw:g}x{bh:g} but the display needs {dev_w:g}x{dev_h:g} device pixels, so the browser resamples it; size the store to the device pixels and scale the drawing by dpr"))
    ox, oy = (r.get("origin_css") or [0, 0])
    phase = [(num(ox, "origin_css[0]") * dpr) % 1.0, (num(oy, "origin_css[1]") * dpr) % 1.0]
    out["origin_phase_device_px"] = phase
    if any(0.001 < p < 0.999 for p in phase):
        findings.append(finding("WARN", "fractional-origin", "the canvas origin falls between device pixels, so the whole grid is resampled; snap the origin to a device pixel", phase=phase))
    worst_err = 0.0
    for fx in (0.0, 0.25, 0.5, 0.999):
        for i in (0, int(lw) // 2, int(lw) - 1):
            css_x = (i + fx) * cw / lw + float(ox)
            cell = int(math.floor((css_x - float(ox)) / (cw / lw)))
            worst_err = max(worst_err, abs(cell - i))
    out["pointer_round_trip_cell_error"] = worst_err
    if worst_err:
        findings.append(finding("FAIL", "pointer-mapping", "a pointer inside a cell maps to a different cell; convert with the same origin and scale as the drawing"))
    return out


def analyse(spec):
    findings = []
    out = {"tool": TOOL}
    if spec.get("input_samples") or spec.get("samples"):
        out.update(analyse_transfer(spec, findings))
    hy = analyse_hysteresis(spec, findings) if spec.get("mapping", {}).get("hysteresis") else None
    if hy is not None:
        out["hysteresis"] = hy
    if spec.get("raster"):
        out["raster"] = analyse_raster(spec["raster"], findings)
    if len(out) == 1:
        raise ValueError("provide input_samples with a mapping, a hysteresis trace or a raster block")
    out["status"] = worst(findings)
    out["findings"] = findings
    return out


def _self_test():
    checks = []
    original_form = {"input_samples": [-1, -0.1, 0, 0.1, 0.5, 1, 1.5], "mapping": {"input_min": 0, "input_max": 1, "output_min": 0, "output_max": 100, "dead_zone": 0.05, "clamp": True, "curve": "linear"}, "max_jump": 20}
    r = analyse(original_form)
    checks.append(("original fixture: clamp holds the ends and the dead zone is flat", r["samples"][0]["output"] == 0 and r["samples"][-1]["output"] == 100, [s["output"] for s in r["samples"]]))
    checks.append(("original fixture: warns about the dead-zone jump", any(f["code"] == "continuity-jump" for f in r["findings"]), ""))
    over = {"input_samples": [0.8, 1.0, 1.01, 1.2, 2.0, 50.0], "mapping": {"input_min": 0, "input_max": 1, "output_min": 0, "output_max": 100, "clamp": False, "overscroll": {"model": "rational", "limit": 40, "c": 0.55}}}
    r = analyse(over)
    mx = max(s["output"] for s in r["samples"])
    checks.append(("rational overscroll stays below output_max plus its limit", mx < 140.0 and r["overscroll_join"]["bounded"], mx))
    checks.append(("rational c=0.55 reports a gain step at the boundary", r["overscroll_join"]["gain_step"] < -0.3 * 100 and any(f["code"] == "overscroll-gain-step" for f in r["findings"]), r["overscroll_join"]))
    over["mapping"]["overscroll"]["c"] = 1.0
    r = analyse(over)
    checks.append(("rational c=1 joins without a gain step", not any(f["code"] == "overscroll-gain-step" for f in r["findings"]), r["overscroll_join"]))
    over["mapping"]["overscroll"] = {"model": "power", "knee": 0, "scale": 20, "exponent": 0.5}
    r = analyse(over)
    checks.append(("power overscroll is unbounded but sublinear", r["overscroll_join"]["offset_at_extreme"] > 140 and not r["overscroll_join"]["bounded"], r["overscroll_join"]["offset_at_extreme"]))
    hy = {"mapping": {"input_min": 0, "input_max": 1, "hysteresis": {"enter": 0.55, "exit": 0.45}}, "trace": [0.4, 0.52, 0.48, 0.53, 0.47, 0.51, 0.49, 0.6, 0.5, 0.4]}
    r = analyse(hy)
    checks.append(("hysteresis suppresses chatter around 0.5", r["hysteresis"]["toggles_with_hysteresis"] == 2 and r["hysteresis"]["toggles_with_single_threshold"] > 4, r["hysteresis"]))
    checks.append(("exit above enter is FAIL", analyse({"mapping": {"input_min": 0, "input_max": 1, "hysteresis": {"enter": 0.4, "exit": 0.6}}})["status"] == "FAIL", ""))
    rs = analyse({"raster": {"logical_w": 160, "logical_h": 90, "css_w": 400, "css_h": 225, "dpr": 1.5, "filter": "nearest", "backing_w": 160, "backing_h": 90, "origin_css": [10.2, 0]}})
    codes = {f["code"] for f in rs["findings"]}
    checks.append(("a 3.75 device-pixel scale gives uneven cells, a mismatched store and a fractional origin", {"uneven-cells", "backing-store-mismatch", "fractional-origin"} <= codes, sorted(codes)))
    ok = analyse({"raster": {"logical_w": 160, "logical_h": 90, "css_w": 320, "css_h": 180, "dpr": 2, "filter": "nearest", "backing_w": 640, "backing_h": 360}})
    checks.append(("a 4x integer scale with a matching store passes", ok["status"] == "PASS" and ok["raster"]["cell_width_device_px"] == [4], ok["findings"]))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ap.add_argument("--pretty", action="store_true", help="accepted for compatibility; output is always indented")
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    out = analyse(load_json(path))
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
