#!/usr/bin/env python3
"""Sample curves for procedural motion: CSS cubic-bezier timing functions, scalar cubics, multi-segment
Bezier paths by arc length with rotation-minimising frames and join continuity, and keyed tracks with an
easing per interval.

Modes (the JSON field "mode"; when it is absent, x1/y1/x2/y2 or control_points mean css and p1/p2 mean
scalar, as before):

  css     input progress is the curve's x and output progress its y: x is inverted to the curve parameter
          (Newton, then bisection), and velocity and acceleration are d(output)/d(input) and its derivative.
          Where dx/dt is zero (x1 = 0 at the start, x2 = 1 at the end) the derivative is the finite-difference
          limit. The numbers match timing-and-easing' bezier_profile.py sample for sample.
  scalar  the legacy analytic cubic over its own parameter t, with parametric derivatives.
  path    a chain of cubic Bezier segments in 2-D or 3-D. Builds an arc-length table by Gauss-Legendre
          quadrature, resamples at equal distance or by a separate easing of distance over time, reports
          tangent, speed, curvature, rotation-minimising frames (double reflection) and the twist left over a
          closed path, and grades every join as G0, G1, C1 and G2 with the measured gaps.
  track   keyed values {t, value, ease} where ease shapes the interval that starts at that key: linear, hold,
          or [x1, y1, x2, y2]. Two keys at the same time make a jump; outside the keys the end values hold.

Input JSON examples:
  {"mode": "css", "x1": 0.42, "y1": 0, "x2": 0.58, "y2": 1, "samples": 41}
  {"mode": "path", "segments": [[[0,0],[40,0],[60,100],[100,100]]], "samples": 50,
   "timing": {"duration": 1.0, "ease": [0.42, 0, 0.58, 1]}, "up": [0,0,1]}
  {"mode": "track", "keys": [{"t": 0, "value": 0, "ease": [0.3,0,0.2,1]}, {"t": 0.5, "value": 80, "ease": "hold"},
   {"t": 0.8, "value": 80}, {"t": 1.2, "value": 0}], "times": [0, 0.25, 0.5, 1.0]}
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import emit_json, finding, finite, integer, load_json, overall  # noqa: E402

TOOL = "curve_sampler"

# Gauss-Legendre nodes and weights on [-1, 1], 8 points.
GL_X = [-0.9602898564975363, -0.7966664774136267, -0.5255324099163290, -0.1834346424956498,
        0.1834346424956498, 0.5255324099163290, 0.7966664774136267, 0.9602898564975363]
GL_W = [0.1012285362903763, 0.2223810344533745, 0.3137066458778873, 0.3626837833783620,
        0.3626837833783620, 0.3137066458778873, 0.2223810344533745, 0.1012285362903763]


# ---------------------------------------------------------------- one-dimensional cubic
def bez(p0, p1, p2, p3, t):
    u = 1 - t
    return u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3


def dbez(p0, p1, p2, p3, t):
    u = 1 - t
    return 3 * u * u * (p1 - p0) + 6 * u * t * (p2 - p1) + 3 * t * t * (p3 - p2)


def ddbez(p0, p1, p2, p3, t):
    return 6 * (1 - t) * (p2 - 2 * p1 + p0) + 6 * t * (p3 - 2 * p2 + p1)


def solve_t_for_x(x, x1, x2):
    """Same inversion as timing-and-easing: eight Newton steps, then sixty bisections if Newton stalls."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    t = x
    for _ in range(8):
        fx = bez(0, x1, x2, 1, t) - x
        d = dbez(0, x1, x2, 1, t)
        if abs(fx) < 1e-12:
            return t
        if abs(d) < 1e-10:
            break
        nt = t - fx / d
        if not 0 <= nt <= 1:
            break
        t = nt
    lo, hi = 0.0, 1.0
    for _ in range(60):
        t = (lo + hi) / 2
        if bez(0, x1, x2, 1, t) < x:
            lo = t
        else:
            hi = t
    return (lo + hi) / 2


def css_value(progress, x1, y1, x2, y2):
    return bez(0, y1, y2, 1, solve_t_for_x(progress, x1, x2))


def css_controls(spec, prefix=""):
    if "control_points" in spec:
        cp = spec["control_points"]
        if not isinstance(cp, list) or len(cp) != 2:
            raise ValueError("control_points must contain P1 and P2")
        x1, y1 = [finite(v, "control_points[0]") for v in cp[0]]
        x2, y2 = [finite(v, "control_points[1]") for v in cp[1]]
    else:
        x1, y1, x2, y2 = (finite(spec.get(k), prefix + k) for k in ("x1", "y1", "x2", "y2"))
    if not (0 <= x1 <= 1 and 0 <= x2 <= 1):
        raise ValueError("CSS cubic-bezier x1/x2 must be in [0,1]")
    return x1, y1, x2, y2


def ease_list(value, name):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError(f"{name} must be [x1, y1, x2, y2]")
    x1, y1, x2, y2 = (finite(v, name) for v in value)
    if not (0 <= x1 <= 1 and 0 <= x2 <= 1):
        raise ValueError(f"{name}: x1/x2 must be in [0,1]")
    return x1, y1, x2, y2


def sample_count(spec, default=101):
    raw = spec.get("samples", default)
    if isinstance(raw, bool):
        raise ValueError("samples must be an integer")
    n = integer(raw, "samples")
    if not 3 <= n <= 10001:
        raise ValueError("samples must be an integer from 3 through 10001")
    return n


def mode_css(spec):
    n = sample_count(spec)
    x1, y1, x2, y2 = css_controls(spec)
    rows, vals, findings = [], [], []
    for i in range(n):
        x = i / (n - 1)
        t = solve_t_for_x(x, x1, x2)
        y = bez(0, y1, y2, 1, t)
        xp, yp = dbez(0, x1, x2, 1, t), dbez(0, y1, y2, 1, t)
        xpp, ypp = ddbez(0, x1, x2, 1, t), ddbez(0, y1, y2, 1, t)
        if abs(xp) > 1e-12:
            dydx, d2, method = yp / xp, (ypp * xp - yp * xpp) / (xp ** 3), "analytic"
        else:
            h = 1e-5
            f = lambda p: css_value(p, x1, y1, x2, y2)  # noqa: E731
            if x <= h:
                f0, f1, f2 = f(x), f(min(1.0, x + h)), f(min(1.0, x + 2 * h))
                dydx, d2 = (f1 - f0) / h, (f2 - 2 * f1 + f0) / (h * h)
            elif x >= 1 - h:
                f0, f1, f2 = f(x), f(max(0.0, x - h)), f(max(0.0, x - 2 * h))
                dydx, d2 = (f0 - f1) / h, (f0 - 2 * f1 + f2) / (h * h)
            else:
                fm, f0, fp = f(x - h), f(x), f(x + h)
                dydx, d2 = (fp - fm) / (2 * h), (fp - 2 * f0 + fm) / (h * h)
            method = "finite-difference-limit"
        rows.append({"input_progress": x, "parameter_t": t, "output_progress": y, "velocity": dydx,
                     "acceleration": d2, "derivative_method": method})
        vals.append(y)
    if any(b < a - 1e-10 for a, b in zip(vals, vals[1:])):
        findings.append(finding("WARN", "output-reversal", "output progress reverses: the property moves back "
                                "before it arrives; keep only if the overshoot or anticipation is intended"))
    if max(vals) > 1 + 1e-9 or min(vals) < -1e-9:
        findings.append(finding("WARN", "outside-unit-range", "output leaves 0..1: clamp the driven property or "
                                "check it can take values beyond its endpoints", range=[min(vals), max(vals)]))
    return {"tool": TOOL, "status": overall(findings), "mode": "css-cubic-bezier", "control_points": [[x1, y1], [x2, y2]],
            "samples": rows, "output_range": [min(vals), max(vals)],
            "start_slope": rows[0]["velocity"], "end_slope": rows[-1]["velocity"],
            "peak_velocity": max(abs(r["velocity"]) for r in rows),
            "peak_acceleration": max(abs(r["acceleration"]) for r in rows), "findings": findings}


def mode_scalar(spec):
    n = sample_count(spec)
    p0, p1, p2, p3 = (finite(spec.get(k, d), k) for k, d in (("p0", 0), ("p1", None), ("p2", None), ("p3", 1)))
    rows, vals = [], []
    for i in range(n):
        t = i / (n - 1)
        y = bez(p0, p1, p2, p3, t)
        rows.append({"t": t, "value": y, "velocity_parameter": dbez(p0, p1, p2, p3, t),
                     "acceleration_parameter": ddbez(p0, p1, p2, p3, t)})
        vals.append(y)
    mono = all(b >= a - 1e-12 for a, b in zip(vals, vals[1:]))
    findings = [] if mono else [finding("WARN", "non-monotone", "scalar cubic reverses over its parameter")]
    return {"tool": TOOL, "status": overall(findings), "mode": "scalar-cubic", "samples": rows,
            "range": [min(vals), max(vals)], "monotone_non_decreasing": mono, "findings": findings,
            "note": "parameter t is not time unless the curve was authored that way; use css for timing functions"}


# ---------------------------------------------------------------- paths
def vadd(a, b):
    return [x + y for x, y in zip(a, b)]


def vsub(a, b):
    return [x - y for x, y in zip(a, b)]


def vscale(a, s):
    return [x * s for x in a]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def norm(a):
    return math.sqrt(dot(a, a))


def cross3(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def seg_point(seg, t):
    return [bez(*(p[k] for p in seg), t) for k in range(len(seg[0]))]


def seg_d1(seg, t):
    return [dbez(*(p[k] for p in seg), t) for k in range(len(seg[0]))]


def seg_d2(seg, t):
    return [ddbez(*(p[k] for p in seg), t) for k in range(len(seg[0]))]


def seg_length(seg, a=0.0, b=1.0, pieces=16):
    total = 0.0
    step = (b - a) / pieces
    for j in range(pieces):
        lo = a + j * step
        mid, half = lo + step / 2, step / 2
        total += half * sum(w * norm(seg_d1(seg, mid + half * x)) for x, w in zip(GL_X, GL_W))
    return total


def curvature(d1, d2):
    speed = norm(d1)
    if speed < 1e-12:
        return None
    if len(d1) == 2:
        return (d1[0] * d2[1] - d1[1] * d2[0]) / speed ** 3          # signed in 2-D
    return norm(cross3(d1, d2)) / speed ** 3


def parse_segments(spec):
    segs = spec.get("segments")
    if not isinstance(segs, list) or not segs:
        raise ValueError("path mode needs segments: a list of [P0, P1, P2, P3]")
    out, dim = [], None
    for i, seg in enumerate(segs):
        if not isinstance(seg, list) or len(seg) != 4:
            raise ValueError(f"segments[{i}] must have four control points")
        pts = []
        for j, p in enumerate(seg):
            if not isinstance(p, list) or len(p) not in (2, 3):
                raise ValueError(f"segments[{i}][{j}] must be [x, y] or [x, y, z]")
            pts.append([finite(v, f"segments[{i}][{j}]") for v in p])
        dim = dim or len(pts[0])
        if any(len(p) != dim for p in pts):
            raise ValueError("all control points must have the same dimension")
        out.append(pts)
    return out, dim


def join_report(segs):
    rows = []
    for i in range(len(segs) - 1):
        a, b = segs[i], segs[i + 1]
        gap = norm(vsub(a[3], b[0]))
        ta, tb = seg_d1(a, 1.0), seg_d1(b, 0.0)
        na, nb = norm(ta), norm(tb)
        row = {"join": i + 1, "position_gap": gap}
        if na < 1e-12 or nb < 1e-12:
            row.update(tangent_angle_deg=None, grade="degenerate-tangent")
        else:
            angle = math.degrees(math.acos(max(-1.0, min(1.0, dot(ta, tb) / (na * nb)))))
            ka, kb = curvature(ta, seg_d2(a, 1.0)), curvature(tb, seg_d2(b, 0.0))
            row.update(tangent_angle_deg=angle, speed_ratio=nb / na, curvature_before=ka, curvature_after=kb)
            grade = "G0" if gap <= 1e-6 else "broken"
            if grade == "G0" and angle <= 0.5:
                grade = "G1"
                if abs(nb / na - 1) <= 1e-3:
                    grade = "C1"
                if ka is not None and kb is not None and abs(ka - kb) <= 1e-3 * max(1.0, abs(ka), abs(kb)):
                    grade = grade + "+G2"
            row["grade"] = grade
        rows.append(row)
    return rows


def rotation_minimising(points, tangents, up):
    """Double-reflection frames (Wang, Juttler, Zheng and Liu 2008); returns normals for each sample."""
    t0 = tangents[0]
    r = vsub(up, vscale(t0, dot(up, t0)))
    if norm(r) < 1e-9:                                   # up is parallel to the first tangent: pick another
        alt = [1.0, 0.0, 0.0] if abs(t0[0]) < 0.9 else [0.0, 1.0, 0.0]
        r = vsub(alt, vscale(t0, dot(alt, t0)))
    r = vscale(r, 1 / norm(r))
    normals = [r]
    for i in range(len(points) - 1):
        v1 = vsub(points[i + 1], points[i])
        c1 = dot(v1, v1)
        if c1 < 1e-18:
            normals.append(normals[-1])
            continue
        rl = vsub(normals[-1], vscale(v1, 2 / c1 * dot(v1, normals[-1])))
        tl = vsub(tangents[i], vscale(v1, 2 / c1 * dot(v1, tangents[i])))
        v2 = vsub(tangents[i + 1], tl)
        c2 = dot(v2, v2)
        nxt = rl if c2 < 1e-18 else vsub(rl, vscale(v2, 2 / c2 * dot(v2, rl)))
        normals.append(vscale(nxt, 1 / max(norm(nxt), 1e-18)))
    return normals


def mode_path(spec):
    segs, dim = parse_segments(spec)
    n = sample_count(spec, 101)
    table_per_seg = integer(spec.get("table_per_segment", 64), "table_per_segment", 8, 4096)
    # arc-length table: (segment, t, cumulative length)
    table, total = [(0, 0.0, 0.0)], 0.0
    lengths = []
    for si, seg in enumerate(segs):
        seg_total = 0.0
        for j in range(1, table_per_seg + 1):
            a, b = (j - 1) / table_per_seg, j / table_per_seg
            piece = seg_length(seg, a, b, pieces=2)
            seg_total += piece
            table.append((si, b, total + seg_total))
        total += seg_total
        lengths.append(seg_total)
    if total <= 0:
        raise ValueError("the path has zero length")

    def at_distance(s):
        s = min(max(s, 0.0), total)
        lo, hi = 0, len(table) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if table[mid][2] < s:
                lo = mid
            else:
                hi = mid
        si, tb, sb = table[hi]
        sa = table[lo][2]
        ta = table[lo][1] if table[lo][0] == si else 0.0
        seg = segs[si]
        t = ta + (tb - ta) * ((s - sa) / (sb - sa) if sb > sa else 0.0)
        for _ in range(4):                               # Newton polish on the true arc length
            err = (sa + seg_length(seg, ta, t, pieces=1)) - s
            speed = norm(seg_d1(seg, t))
            if speed < 1e-12 or abs(err) < 1e-10:
                break
            t = min(max(t - err / speed, ta), tb)
        return si, t

    timing = spec.get("timing") or {}
    duration = finite(timing.get("duration", 1.0), "timing.duration", 1e-9)
    ease = ease_list(timing["ease"], "timing.ease") if "ease" in timing else None
    up = spec.get("up", [0.0, 0.0, 1.0])
    rows, pts, tans = [], [], []
    for i in range(n):
        u = i / (n - 1)
        progress = css_value(u, *ease) if ease else u
        si, t = at_distance(progress * total)
        seg = segs[si]
        p, d1, d2 = seg_point(seg, t), seg_d1(seg, t), seg_d2(seg, t)
        speed = norm(d1)
        tangent = vscale(d1, 1 / speed) if speed > 1e-12 else None
        rows.append({"time": u * duration, "distance": progress * total, "segment": si, "parameter_t": t,
                     "point": p, "tangent": tangent, "curvature": curvature(d1, d2)})
        pts.append(p)
        tans.append(tangent)
    findings = []
    degenerate = [r["time"] for r in rows if r["tangent"] is None]
    if degenerate:
        findings.append(finding("WARN", "degenerate-tangent", "the tangent vanishes at some samples (coincident "
                                "control points); frames there are carried from the neighbour",
                                times=degenerate[:20]))
        last = next((t for t in tans if t is not None), [1.0] + [0.0] * (dim - 1))
        for i, t in enumerate(tans):
            tans[i] = t if t is not None else last
            last = tans[i]
    # spatial speed in distance per second, from the timing
    for a, b in zip(rows, rows[1:]):
        a["speed"] = (b["distance"] - a["distance"]) / max(b["time"] - a["time"], 1e-12)
    rows[-1]["speed"] = rows[-2]["speed"]
    report = {"tool": TOOL, "mode": "path", "dimension": dim, "total_length": total, "segment_lengths": lengths,
              "joins": join_report(segs), "duration": duration,
              "timing": "equal distance per sample" if not ease else {"ease_of_distance": list(ease)}}
    closed = norm(vsub(segs[0][0], segs[-1][3])) <= 1e-6
    report["closed"] = closed
    if dim == 3:
        upv = [finite(v, "up") for v in up]
        normals = rotation_minimising(pts, tans, upv)
        for row, nrm, tg in zip(rows, normals, tans):
            row["normal"] = nrm
            row["binormal"] = cross3(tg, nrm)
        if closed:
            a, b = normals[0], normals[-1]
            axis = tans[0]
            twist = math.degrees(math.atan2(dot(cross3(a, b), axis), dot(a, b)))
            report["closed_twist_deg"] = twist
            if abs(twist) > 0.5:
                findings.append(finding("WARN", "frame-twist-at-close", "the transported frame does not return to "
                                        "itself on this closed path: spread the twist along the loop (add "
                                        "twist*distance/length roll) or the orientation pops at the wrap",
                                        twist_deg=twist))
    for j in report["joins"]:
        if j["grade"] == "broken":
            findings.append(finding("FAIL", "join-gap", "segments do not meet", join=j["join"], gap=j["position_gap"]))
        elif j["grade"] in ("G0", "degenerate-tangent"):
            findings.append(finding("WARN", "join-corner", "the path turns sharply at a join; keep it only if the "
                                    "corner is designed", join=j["join"], angle=j.get("tangent_angle_deg")))
    report.update(samples=rows, findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- tracks
def parse_keys(spec):
    keys = spec.get("keys")
    if not isinstance(keys, list) or len(keys) < 2:
        raise ValueError("track mode needs at least two keys")
    out = []
    for i, k in enumerate(keys):
        if not isinstance(k, dict):
            raise ValueError(f"keys[{i}] must be an object")
        ease = k.get("ease", "linear")
        if isinstance(ease, list):
            ease = ease_list(ease, f"keys[{i}].ease")
        elif ease not in ("linear", "hold"):
            raise ValueError(f"keys[{i}].ease must be linear, hold or [x1, y1, x2, y2]")
        out.append({"t": finite(k.get("t"), f"keys[{i}].t"), "value": finite(k.get("value"), f"keys[{i}].value"),
                    "ease": ease})
    if any(b["t"] < a["t"] for a, b in zip(out, out[1:])):
        raise ValueError("keys must be in time order")
    if any(a["t"] == b["t"] == c["t"] for a, b, c in zip(out, out[1:], out[2:])):
        raise ValueError("at most two keys may share a time (a jump)")
    return out


def track_value(keys, t):
    if t <= keys[0]["t"]:
        return keys[0]["value"]
    if t >= keys[-1]["t"]:
        return keys[-1]["value"]
    for a, b in zip(keys, keys[1:]):
        if a["t"] <= t < b["t"]:
            u = (t - a["t"]) / (b["t"] - a["t"])
            if a["ease"] == "hold":
                return a["value"]
            e = u if a["ease"] == "linear" else css_value(u, *a["ease"])
            return a["value"] + (b["value"] - a["value"]) * e
    return keys[-1]["value"]


def mode_track(spec):
    keys = parse_keys(spec)
    if "times" in spec:
        times = [finite(v, "times") for v in spec["times"]]
    else:
        fps = finite(spec.get("fps", 60), "fps", 1, 1000)
        t0, t1 = keys[0]["t"], keys[-1]["t"]
        count = int(round((t1 - t0) * fps)) + 1
        if count > 100001:
            raise ValueError("too many samples; lower fps")
        times = [t0 + i / fps for i in range(count)]
    h = 1e-6
    rows = []
    for t in times:
        v = track_value(keys, t)
        vel = (track_value(keys, t + h) - track_value(keys, t - h)) / (2 * h)
        rows.append({"t": t, "value": v, "velocity": vel})
    jumps = [a["t"] for a, b in zip(keys, keys[1:]) if a["t"] == b["t"] and a["value"] != b["value"]]
    findings = []
    if jumps:
        findings.append(finding("WARN", "jump", "two keys share a time with different values: the property jumps; "
                                "keep it only for a cut or a deliberate snap", times=jumps))
    for a, b in zip(keys, keys[1:]):
        if a["t"] < b["t"] and isinstance(a["ease"], tuple):
            end_slope = mode_css({"x1": a["ease"][0], "y1": a["ease"][1], "x2": a["ease"][2], "y2": a["ease"][3],
                                  "samples": 3})["end_slope"]
            if abs(end_slope) > 1e-6 and b is not keys[-1] and keys[keys.index(b)]["ease"] == "hold":
                findings.append(finding("WARN", "arrives-moving-into-hold", "an interval arrives with speed and the "
                                        "next interval holds: the motion stops dead; ease out to zero slope or "
                                        "accept the hit", at=b["t"]))
    return {"tool": TOOL, "mode": "track", "keys": len(keys), "samples": rows, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- dispatch and tests
def analyse(spec):
    mode = spec.get("mode")
    if mode is None:
        if any(k in spec for k in ("x1", "y1", "x2", "y2", "control_points")):
            mode = "css"
        elif "segments" in spec:
            mode = "path"
        elif "keys" in spec:
            mode = "track"
        else:
            mode = "scalar"
    handlers = {"css": mode_css, "scalar": mode_scalar, "path": mode_path, "track": mode_track}
    if mode not in handlers:
        raise ValueError("mode must be css, scalar, path or track")
    return handlers[mode](spec)


def self_test():
    checks = {}
    ease = analyse({"x1": 0.42, "y1": 0, "x2": 0.58, "y2": 1, "samples": 41})
    assert abs(ease["samples"][20]["output_progress"] - 0.5) < 1e-9          # symmetric curve: half at half
    checks["css_symmetric_midpoint"] = ease["samples"][20]["output_progress"]
    edge = analyse({"x1": 0, "y1": 0, "x2": 1, "y2": 1, "samples": 5})
    assert edge["samples"][0]["derivative_method"] == "finite-difference-limit"
    over = analyse({"x1": 0.3, "y1": 1.4, "x2": 0.6, "y2": 1, "samples": 51})
    assert any(f["code"] == "outside-unit-range" for f in over["findings"])
    line = analyse({"mode": "path", "segments": [[[0, 0], [1, 0], [2, 0], [3, 0]]], "samples": 4})
    assert abs(line["total_length"] - 3) < 1e-9 and abs(line["samples"][1]["distance"] - 1) < 1e-9
    assert abs(line["samples"][1]["point"][0] - 1) < 1e-6                 # equal distance, not equal t
    quarter = [[1, 0, 0], [1, 0.5522847498, 0], [0.5522847498, 1, 0], [0, 1, 0]]
    circle = [quarter, [[0, 1, 0], [-0.5522847498, 1, 0], [-1, 0.5522847498, 0], [-1, 0, 0]],
              [[-1, 0, 0], [-1, -0.5522847498, 0], [-0.5522847498, -1, 0], [0, -1, 0]],
              [[0, -1, 0], [0.5522847498, -1, 0], [1, -0.5522847498, 0], [1, 0, 0]]]
    ring = analyse({"mode": "path", "segments": circle, "samples": 65, "up": [0, 0, 1]})
    assert abs(ring["total_length"] - 2 * math.pi) < 2e-3 and ring["closed"]
    assert abs(ring["closed_twist_deg"]) < 0.5 and all(j["grade"].startswith("C1") for j in ring["joins"])
    checks["circle_length"] = ring["total_length"]
    kink = analyse({"mode": "path", "segments": [[[0, 0], [1, 0], [2, 0], [3, 0]], [[3, 0], [3, 1], [3, 2], [3, 3]]],
                    "samples": 9})
    assert any(f["code"] == "join-corner" for f in kink["findings"])
    track = analyse({"mode": "track", "keys": [{"t": 0, "value": 0}, {"t": 1, "value": 10, "ease": "hold"},
                                               {"t": 2, "value": 10}, {"t": 2, "value": 0}, {"t": 3, "value": 5}],
                     "times": [0.5, 1.5, 2.0, 2.5]})
    vals = [r["value"] for r in track["samples"]]
    assert vals == [5.0, 10.0, 0.0, 2.5] and any(f["code"] == "jump" for f in track["findings"])
    return {"tool": TOOL, "status": "PASS", "checks": checks}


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
        emit_json(report, None if args.self_test else args.output, args.force,
                  [args.input_flag or args.input])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
