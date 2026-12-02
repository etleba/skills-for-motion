#!/usr/bin/env python3
"""Build, measure, smooth and drive camera paths on real geometry.

  build   sample a camera move per frame: path shape (centripetal Catmull-Rom, cubic Bezier segments,
          polyline or orbit) traversed by arc length under keyed progress with per-interval easing,
          orientation by look-at (fixed or moving target) or by parallel-transported path tangent,
          roll and focal-length keys. Quaternions are kept on one hemisphere.
  measure speed, acceleration, jerk and curvature from real sample times; angular speed from the
          relative rotation, split into pan, tilt and roll in the camera's own frame; zoom rate;
          uneven frame intervals and repeated poses; loop wrap continuity; authored limits.
  smooth  bounded Laplacian smoothing of sampled positions with locked anchors.
  follow  damped-spring camera follow of a moving target, exact per step, with handoff state.
  fling   inertial release with exponential decay, snap-target choice, spring settle and
          rational resistance past navigation bounds.

Conventions: camera looks down local -Z, +Y up, quaternions [w, x, y, z], times in seconds.
"""
from __future__ import annotations

import argparse
import math
import sys

import _camera_core as cc
from _schema_check import require_valid

NAMED_BEZIER = {"ease": (0.25, 0.1, 0.25, 1.0), "ease-in": (0.42, 0.0, 1.0, 1.0),
                "ease-out": (0.0, 0.0, 0.58, 1.0), "ease-in-out": (0.42, 0.0, 0.58, 1.0)}


# ---------------------------------------------------------------- easing and keyed tracks

def cubic_bezier_ease(x1, y1, x2, y2, t):
    """CSS-style timing curve: solve x(s) = t for s (Newton, then bisection), return y(s)."""
    if not (0 <= x1 <= 1 and 0 <= x2 <= 1):
        raise ValueError("cubic-bezier x control values must lie in [0, 1]")
    def bx(s): return 3 * (1 - s) ** 2 * s * x1 + 3 * (1 - s) * s * s * x2 + s ** 3
    def by(s): return 3 * (1 - s) ** 2 * s * y1 + 3 * (1 - s) * s * s * y2 + s ** 3
    def dbx(s): return 3 * (1 - s) ** 2 * x1 + 6 * (1 - s) * s * (x2 - x1) + 3 * s * s * (1 - x2)
    s = t
    for _ in range(8):
        err = bx(s) - t
        if abs(err) < 1e-12:
            return by(s)
        d = dbx(s)
        if abs(d) < 1e-9:
            break
        s = min(1.0, max(0.0, s - err / d))
    lo, hi = 0.0, 1.0
    s = t
    for _ in range(60):
        if bx(s) < t:
            lo = s
        else:
            hi = s
        s = (lo + hi) / 2
    return by(s)


def ease(spec, u):
    u = min(1.0, max(0.0, u))
    if spec is None or spec == "linear":
        return u
    if spec == "hold":
        return 0.0 if u < 1.0 else 1.0
    if spec == "smoothstep":
        return u * u * (3 - 2 * u)
    if isinstance(spec, str) and spec in NAMED_BEZIER:
        return cubic_bezier_ease(*NAMED_BEZIER[spec], u)
    if isinstance(spec, (list, tuple)) and len(spec) == 4:
        return cubic_bezier_ease(*[float(v) for v in spec], u)
    raise ValueError(f"unknown easing {spec!r}: use linear, hold, smoothstep, ease, ease-in, ease-out, ease-in-out or [x1,y1,x2,y2]")


def parse_keys(raw, label, size=None, policy="jump"):
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label} must be a non-empty list of keys")
    keys = []
    for i, k in enumerate(raw):
        t = cc.num(k.get("time"), f"{label}[{i}].time")
        v = k.get("value")
        v = [cc.num(x, f"{label}[{i}].value") for x in v] if isinstance(v, list) else cc.num(v, f"{label}[{i}].value")
        if size and (not isinstance(v, list) or len(v) != size):
            raise ValueError(f"{label}[{i}].value must have {size} components")
        e = k.get("easing", "linear")
        ease(e, 0.5)
        keys.append((t, v, e))
    keys.sort(key=lambda k: k[0])
    for a, b in zip(keys, keys[1:]):
        if a[0] == b[0] and policy == "error":
            raise ValueError(f"{label}: two keys share time {a[0]}; set the repeated-key policy to jump to allow a cut")
    return keys


def eval_keys(keys, t):
    """Evaluate a keyed track: hold before the first and after the last key; a repeated time is a jump."""
    if t < keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    for (t0, v0, e0), (t1, v1, _) in zip(keys, keys[1:]):
        if t0 <= t < t1:
            w = ease(e0, (t - t0) / (t1 - t0))
            if isinstance(v0, list):
                return [a + (b - a) * w for a, b in zip(v0, v1)]
            return v0 + (v1 - v0) * w
    return keys[-1][1]


# ---------------------------------------------------------------- path shapes

def catmull_rom(points, closed, alpha=0.5):
    """Centripetal (alpha 0.5) Catmull-Rom by the Barry-Goldman recursion; returns f(seg, u)."""
    pts = [list(p) for p in points]
    if closed:
        ext = [pts[-2]] + pts + [pts[1]]
    else:
        ext = [cc.sub(cc.mul(pts[0], 2), pts[1])] + pts + [cc.sub(cc.mul(pts[-1], 2), pts[-2])]
    def seg(i, u):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        def knot(a, b, t): return t + max(cc.norm(cc.sub(b, a)), 1e-9) ** alpha
        t0 = 0.0; t1 = knot(p0, p1, t0); t2 = knot(p1, p2, t1); t3 = knot(p2, p3, t2)
        t = t1 + (t2 - t1) * u
        def mix(a, b, ta, tb): return cc.add(cc.mul(a, (tb - t) / (tb - ta)), cc.mul(b, (t - ta) / (tb - ta)))
        a1, a2, a3 = mix(p0, p1, t0, t1), mix(p1, p2, t1, t2), mix(p2, p3, t2, t3)
        b1, b2 = mix(a1, a2, t0, t2), mix(a2, a3, t1, t3)
        return mix(b1, b2, t1, t2)
    return seg, len(pts) - 1


def bezier_eval(seg, u):
    p0, p1, p2, p3 = seg
    a = (1 - u) ** 3; b = 3 * (1 - u) ** 2 * u; c = 3 * (1 - u) * u * u; d = u ** 3
    return [a * x0 + b * x1 + c * x2 + d * x3 for x0, x1, x2, x3 in zip(p0, p1, p2, p3)]


def bezier_join_findings(segments):
    findings = []
    for i, (left, right) in enumerate(zip(segments, segments[1:]), start=1):
        gap = cc.norm(cc.sub(left[3], right[0]))
        dl, dr = cc.sub(left[3], left[2]), cc.sub(right[1], right[0])
        angle = None
        if cc.norm(dl) > 1e-12 and cc.norm(dr) > 1e-12:
            angle = math.degrees(math.acos(max(-1, min(1, cc.dot(dl, dr) / (cc.norm(dl) * cc.norm(dr))))))
        if gap > 1e-6:
            findings.append(cc.finding("FAIL", "bezier-gap", "segments do not meet; the camera would jump", join=i, gap=gap))
        elif angle is None or angle > 0.5:
            findings.append(cc.finding("WARN", "bezier-kink", "tangent direction changes at a join (not G1); the camera "
                                       "changes direction abruptly there", join=i, tangent_angle_deg=angle))
        elif abs(cc.norm(dl) - cc.norm(dr)) > 1e-6 * max(1.0, cc.norm(dl)):
            findings.append(cc.finding("WARN", "bezier-speed-step", "G1 but not C1: handle lengths differ, so parametric "
                                       "speed jumps; arc-length sampling hides it, spline sampling does not",
                                       join=i, handle_lengths=[cc.norm(dl), cc.norm(dr)]))
    return findings


def build_shape(path):
    kind = path.get("type", "catmull-rom")
    findings = []
    if kind == "orbit":
        centre = cc.vec(path["centre"], "path.centre")
        r = cc.num(path["radius"], "path.radius", exclusive_min=0)
        a0 = math.radians(cc.num(path.get("start_deg", 0), "path.start_deg"))
        a1 = math.radians(cc.num(path.get("end_deg", 90), "path.end_deg"))
        h0 = cc.num(path.get("height_start", 0), "path.height_start")
        h1 = cc.num(path.get("height_end", h0), "path.height_end")
        def f(u): a = a0 + (a1 - a0) * u; return [centre[0] + r * math.cos(a), centre[1] + h0 + (h1 - h0) * u, centre[2] + r * math.sin(a)]
        return f, findings
    if kind == "bezier":
        segs = [[cc.vec(p, "bezier control") for p in s] for s in path["segments"]]
        if not segs or any(len(s) != 4 for s in segs):
            raise ValueError("path.segments must be cubic segments of four control points")
        findings += bezier_join_findings(segs)
        def f(u):
            x = min(u, 1.0) * len(segs); i = min(int(x), len(segs) - 1)
            return bezier_eval(segs[i], x - i)
        return f, findings
    pts = [cc.vec(p, f"path.points[{i}]") for i, p in enumerate(path.get("points", []))]
    if len(pts) < 2:
        raise ValueError("path.points needs at least two points")
    closed = bool(path.get("closed", False))
    if closed and cc.norm(cc.sub(pts[0], pts[-1])) > 1e-9:
        pts.append(pts[0])
    if kind == "linear":
        def f(u):
            x = min(u, 1.0) * (len(pts) - 1); i = min(int(x), len(pts) - 2)
            return cc.lerp(pts[i], pts[i + 1], x - i)
        return f, findings
    if kind == "catmull-rom":
        if len(pts) < 3 and closed:
            raise ValueError("a closed Catmull-Rom path needs three distinct points")
        seg, n = catmull_rom(pts, closed, cc.num(path.get("alpha", 0.5), "path.alpha", 0.0, 1.0))
        def f(u):
            x = min(u, 1.0) * n; i = min(int(x), n - 1)
            return seg(i, x - i)
        return f, findings
    raise ValueError("path.type must be catmull-rom, bezier, linear or orbit")


def arc_table(f, samples=4096):
    us = [i / samples for i in range(samples + 1)]
    pts = [f(u) for u in us]
    s = [0.0]
    for a, b in zip(pts, pts[1:]):
        s.append(s[-1] + cc.norm(cc.sub(b, a)))
    return us, s


def u_at_arc(us, s, frac):
    total = s[-1]
    if total <= 1e-12:
        return 0.0
    target = min(1.0, max(0.0, frac)) * total
    lo, hi = 0, len(s) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if s[mid] < target:
            lo = mid
        else:
            hi = mid
    span = s[hi] - s[lo]
    w = 0.0 if span <= 1e-15 else (target - s[lo]) / span
    return us[lo] + (us[hi] - us[lo]) * w


# ---------------------------------------------------------------- build

def frame_times(spec):
    fps = cc.num(spec.get("fps", 24), "fps", exclusive_min=0)
    if "sample_times" in spec:                      # explicit times, e.g. shutter subframes
        ts = [cc.num(t, "sample_times") for t in spec["sample_times"]]
        if any(b <= a for a, b in zip(ts, ts[1:])):
            raise ValueError("sample_times must strictly increase")
        return fps, list(enumerate(ts))
    if "frames" in spec:
        f0, f1 = [int(cc.num(x, "frames")) for x in spec["frames"]]
    else:
        f0, f1 = 0, int(round(cc.num(spec.get("duration", 2.0), "duration", exclusive_min=0) * fps))
    if f1 < f0:
        raise ValueError("frames must run forwards")
    return fps, [(f, f / fps) for f in range(f0, f1 + 1)]


def build(spec):
    fps, times = frame_times(spec)
    path = spec.get("path") or {}
    shape, findings = build_shape(path)
    us, s = arc_table(shape)
    prog = spec.get("progress") or {}
    parameter = prog.get("parameter", "arc-length")
    if parameter not in ("arc-length", "spline"):
        raise ValueError("progress.parameter must be arc-length or spline")
    policy = prog.get("repeated_key_policy", "jump")
    pkeys = parse_keys(prog.get("keys") or [{"time": times[0][1], "value": 0.0, "easing": "ease-in-out"},
                                              {"time": times[-1][1], "value": 1.0}], "progress.keys", policy=policy)
    orient = spec.get("orientation") or {"mode": "look-at", "target": [0, 0, 0]}
    mode = orient.get("mode", "look-at")
    up = cc.vec(orient.get("up", [0, 1, 0]), "orientation.up")
    target_keys = parse_keys(orient["target_keys"], "orientation.target_keys", 3) if "target_keys" in orient else None
    target = cc.vec(orient["target"], "orientation.target") if "target" in orient else None
    roll_keys = parse_keys(orient["roll_keys"], "orientation.roll_keys") if "roll_keys" in orient else None
    lens = spec.get("lens") or {}
    focal_keys = parse_keys(lens["focal_keys"], "lens.focal_keys") if "focal_keys" in lens else None
    if mode == "look-at" and target is None and target_keys is None:
        raise ValueError("look-at orientation needs orientation.target or orientation.target_keys")
    rows, degenerate, prev_up, prev_t = [], [], None, None
    for frame, t in times:
        p = eval_keys(pkeys, t)
        if p < -1e-9 or p > 1 + 1e-9:
            findings.append(cc.finding("WARN", "progress-overshoot", "progress leaves [0, 1]; the camera is held at the path end",
                                       frame=frame, progress=p))
        u = u_at_arc(us, s, p) if parameter == "arc-length" else min(1.0, max(0.0, p))
        pos = shape(u)
        roll = eval_keys(roll_keys, t) if roll_keys else 0.0
        if mode == "look-at":
            tgt = eval_keys(target_keys, t) if target_keys else target
            m, deg = cc.look_at_matrix(pos, tgt, up, roll, prev_up)
            if deg:
                degenerate.append(frame)
        elif mode == "tangent":
            ahead = shape(min(1.0, u + 1e-4)) if u < 1.0 - 1e-4 else pos
            behind = shape(max(0.0, u - 1e-4)) if u > 1e-4 else pos
            tangent = cc.unit(cc.sub(ahead, behind), "path tangent")
            if prev_t is None:
                ref = cc.sub(up, cc.mul(tangent, cc.dot(up, tangent)))
                if cc.norm(ref) < 1e-9:
                    ref = cc.any_perpendicular(tangent)
                    degenerate.append(frame)
                cur_up = cc.unit(ref)
            else:
                axis = cc.cross(prev_t, tangent)
                ang = math.atan2(cc.norm(axis), max(-1.0, min(1.0, cc.dot(prev_t, tangent))))
                cur_up = cc.rodrigues(prev_up, axis, ang) if cc.norm(axis) > 1e-12 else prev_up
                cur_up = cc.unit(cc.sub(cur_up, cc.mul(tangent, cc.dot(cur_up, tangent))))
            m, _ = cc.look_at_matrix(pos, cc.add(pos, tangent), cur_up, roll)
            prev_t = tangent
        elif mode == "fixed":
            base = cc.q_to_matrix(cc.vec(orient["rotation"], "orientation.rotation", 4))
            m = cc.mat_mul(base, cc.q_to_matrix(cc.q_from_axis_angle([0, 0, 1], math.radians(roll)))) if roll else base
        else:
            raise ValueError("orientation.mode must be look-at, tangent or fixed")
        prev_up = [m[0][1], m[1][1], m[2][1]]
        row = {"frame": frame, "time": t, "progress": p, "position": pos, "rotation": cc.q_from_matrix(m),
               "forward": [-m[0][2], -m[1][2], -m[2][2]], "up": prev_up}
        if mode == "look-at":
            row["look_at"] = tgt
        if roll_keys:
            row["roll_deg"] = roll
        if focal_keys:
            row["focal_mm"] = eval_keys(focal_keys, t)
        rows.append(row)
    quats, flips = cc.q_hemisphere([r["rotation"] for r in rows])
    for r, q in zip(rows, quats):
        r["rotation"] = q
    if degenerate:
        findings.append(cc.finding("WARN", "look-at-degenerate", "the view direction is parallel to the up vector; the previous "
                                   "frame's up was carried through, so check for roll at these frames or bank the path",
                                   frames=degenerate))
    report = {"tool": "camera_path", "operation": "build", "fps": fps, "path_type": path.get("type", "catmull-rom"),
              "arc_length": s[-1], "parameter": parameter, "samples": rows, "hemisphere_flips": flips}
    if len(rows) >= 3:
        m = measure({"samples": rows, "limits": spec.get("limits", {}), "loop": bool(path.get("closed", False))})
        report["kinematics"] = m["summary"]
        findings += m["findings"]
    report["findings"] = findings
    report["status"] = cc.overall(findings)
    return report


def poses_at(block, times):
    """Camera poses at arbitrary times from a `camera` build block or explicit `camera_samples`.

    Explicit samples are interpolated (position linearly, rotation by shortest-arc slerp, focal linearly)
    and held beyond their ends. Returns dicts with position, rotation [w,x,y,z] and focal_mm (or None).
    """
    if "camera_samples" in block:
        raw = sorted(block["camera_samples"], key=lambda s: cc.num(s["time"], "camera_samples.time"))
        out = []
        for t in times:
            if t <= raw[0]["time"]:
                a = b = raw[0]; u = 0.0
            elif t >= raw[-1]["time"]:
                a = b = raw[-1]; u = 0.0
            else:
                i = next(k for k in range(len(raw) - 1) if raw[k]["time"] <= t <= raw[k + 1]["time"])
                a, b = raw[i], raw[i + 1]
                u = (t - a["time"]) / (b["time"] - a["time"])
            qa, qb = cc.q_from_matrix(cc.pose_rotation(a)), cc.q_from_matrix(cc.pose_rotation(b))
            focal = a["focal_mm"] + (b["focal_mm"] - a["focal_mm"]) * u if "focal_mm" in a and "focal_mm" in b else None
            out.append({"position": cc.lerp(cc.vec(a["position"], "position"), cc.vec(b["position"], "position"), u),
                        "rotation": cc.q_slerp(qa, qb, u), "focal_mm": focal})
        return out
    if "camera" not in block:
        raise ValueError("give a `camera` block (camera_path build specification) or `camera_samples`")
    spec = dict(block["camera"])
    spec["sample_times"] = list(times)
    return [{"position": s["position"], "rotation": s["rotation"], "focal_mm": s.get("focal_mm")} for s in build(spec)["samples"]]


# ---------------------------------------------------------------- measure

def euler_to_matrix(angles_deg, order):
    if sorted(order.upper()) != ["X", "Y", "Z"]:
        raise ValueError("euler_order must be a permutation of XYZ")
    axes = {"X": [1, 0, 0], "Y": [0, 1, 0], "Z": [0, 0, 1]}
    q = [1.0, 0.0, 0.0, 0.0]
    for axis, a in zip(order.upper(), angles_deg):
        q = cc.q_mul(cc.q_from_axis_angle(axes[axis], math.radians(a)), q)
    return cc.q_to_matrix(q)


def sample_rotation(s, i, order):
    if "rotation" in s:
        return cc.q_to_matrix(cc.vec(s["rotation"], f"samples[{i}].rotation", 4))
    if "look_at" in s:
        return cc.pose_rotation(s, f"samples[{i}]")
    if "orientation_euler_deg" in s:
        return euler_to_matrix(cc.vec(s["orientation_euler_deg"], f"samples[{i}].orientation_euler_deg"), order)
    return None


def measure(spec):
    raw = spec.get("samples")
    if not isinstance(raw, list) or len(raw) < 3:
        raise ValueError("samples needs at least three poses")
    order = str(spec.get("euler_order", "XYZ"))
    rows = []
    for i, s in enumerate(raw):
        t = cc.num(s.get("time", s.get("t")), f"samples[{i}].time")
        if "position" in s:
            p = cc.vec(s["position"], f"samples[{i}].position", len(s["position"]))
        else:
            p = [cc.num(s.get("value"), f"samples[{i}].value")]
        rows.append({"t": t, "p": p, "R": sample_rotation(s, i, order), "f": s.get("focal_mm"),
                     "euler": s.get("orientation_euler_deg")})
    if any(b["t"] <= a["t"] for a, b in zip(rows, rows[1:])):
        raise ValueError("sample times must strictly increase")
    loop = bool(spec.get("loop", False))
    vel, ang, findings = [], [], []
    for a, b in zip(rows, rows[1:]):
        dt = b["t"] - a["t"]
        v = cc.mul(cc.sub(b["p"], a["p"]), 1 / dt)
        row = {"t": (a["t"] + b["t"]) / 2, "dt": dt, "velocity": v, "speed": cc.norm(v)}
        if a["R"] is not None and b["R"] is not None:
            rel = cc.mat_mul(cc.mat_t(a["R"]), b["R"])          # rotation in the camera's own frame
            q = cc.q_from_matrix(rel)
            angle = 2 * math.acos(max(-1.0, min(1.0, q[0])))
            axis = q[1:] if cc.norm(q[1:]) > 1e-12 else [0.0, 0.0, 0.0]
            axis = cc.unit(axis) if cc.norm(axis) > 0 else axis
            w = math.degrees(angle) / dt
            row.update({"angular_speed_deg_s": w, "tilt_deg_s": w * axis[0], "pan_deg_s": w * axis[1],
                        "roll_deg_s": w * axis[2]})
        if a["euler"] is not None and b["euler"] is not None:
            row["euler_axis_rates_deg_s"] = [((y - x + 180) % 360 - 180) / dt for x, y in zip(a["euler"], b["euler"])]
        if a["f"] is not None and b["f"] is not None:
            row["zoom_log_rate_per_s"] = math.log(float(b["f"]) / float(a["f"])) / dt
        vel.append(row)
    acc = [{"t": (a["t"] + b["t"]) / 2, "vector": cc.mul(cc.sub(b["velocity"], a["velocity"]), 1 / (b["t"] - a["t"]))} for a, b in zip(vel, vel[1:])]
    for r in acc:
        r["magnitude"] = cc.norm(r["vector"])
    jerk = [{"t": (a["t"] + b["t"]) / 2, "magnitude": cc.norm(cc.mul(cc.sub(b["vector"], a["vector"]), 1 / (b["t"] - a["t"])))} for a, b in zip(acc, acc[1:])]
    curvature = []
    if len(rows[0]["p"]) >= 2:
        for i in range(1, len(rows) - 1):
            a, b, c = rows[i - 1]["p"], rows[i]["p"], rows[i + 1]["p"]
            pa, pb, pc = (a + [0, 0])[:3], (b + [0, 0])[:3], (c + [0, 0])[:3]
            ab, bc, ac = cc.sub(pb, pa), cc.sub(pc, pb), cc.sub(pc, pa)
            denom = cc.norm(ab) * cc.norm(bc) * cc.norm(ac)
            curvature.append({"t": rows[i]["t"], "curvature": 0.0 if denom < 1e-15 else 2 * cc.norm(cc.cross(ab, bc)) / denom})
    dts = [r["dt"] for r in vel]
    mean_dt = sum(dts) / len(dts)
    uneven = [i for i, d in enumerate(dts, start=1) if abs(d - mean_dt) > 0.25 * mean_dt]
    repeated = [i for i, r in enumerate(vel, start=1) if r["speed"] < 1e-12 and r.get("angular_speed_deg_s", 0.0) < 1e-9]
    moving = [r for r in vel if r["speed"] > 1e-9 or r.get("angular_speed_deg_s", 0) > 1e-6]
    if uneven:
        findings.append(cc.finding("WARN", "uneven-intervals", "sample intervals differ from their mean by over 25%; judge "
                                   "smoothness on the presented frame times, not on the path", samples=uneven[:50], mean_dt=mean_dt))
    if repeated and moving:
        findings.append(cc.finding("WARN", "repeated-poses", "the pose repeats between moving frames, which reads as a "
                                   "hitch or a dropped frame", samples=repeated[:50]))
    limits = spec.get("limits") or {}
    checks = [("max_speed", [r["speed"] for r in vel]), ("max_acceleration", [r["magnitude"] for r in acc]),
              ("max_jerk", [r["magnitude"] for r in jerk]),
              ("max_angular_speed_deg_s", [r.get("angular_speed_deg_s", 0.0) for r in vel]),
              ("max_roll_deg_s", [abs(r.get("roll_deg_s", 0.0)) for r in vel])]
    for key, values in checks:
        if limits.get(key) is not None and values:
            lim = cc.num(limits[key], f"limits.{key}")
            over = [i for i, v in enumerate(values) if v > lim]
            if over:
                findings.append(cc.finding("WARN", key.replace("max_", "") + "-limit", f"{key} exceeded", peak=max(values),
                                           limit=lim, first_index=over[0], count=len(over)))
    if loop and len(vel) >= 2:
        wrap = cc.mul(cc.sub(rows[1]["p"], rows[0]["p"]), 1 / (rows[1]["t"] - rows[0]["t"]))
        last = vel[-1]["velocity"]
        gap = cc.norm(cc.sub(rows[-1]["p"], rows[0]["p"]))
        dv = cc.norm(cc.sub(wrap, last))
        scale = max(1e-9, sum(r["speed"] for r in vel) / len(vel))
        if dv > 0.1 * scale:
            findings.append(cc.finding("WARN", "loop-velocity-step", "position closes but velocity changes across the wrap, "
                                       "which pops on repeat", end_gap=gap, velocity_change=dv))
    summary = {"peak_speed": max((r["speed"] for r in vel), default=0.0),
               "peak_acceleration": max((r["magnitude"] for r in acc), default=0.0),
               "peak_jerk": max((r["magnitude"] for r in jerk), default=0.0),
               "peak_angular_speed_deg_s": max((r.get("angular_speed_deg_s", 0.0) for r in vel), default=0.0),
               "peak_roll_deg_s": max((abs(r.get("roll_deg_s", 0.0)) for r in vel), default=0.0),
               "path_length": sum(r["speed"] * r["dt"] for r in vel), "duration": rows[-1]["t"] - rows[0]["t"],
               "mean_interval": mean_dt}
    return {"tool": "camera_path", "operation": "measure", "status": cc.overall(findings), "summary": summary,
            "velocity": vel, "acceleration": acc, "jerk": jerk, "curvature": curvature, "findings": findings}


# ---------------------------------------------------------------- smooth (bounded Laplacian)

def smooth(spec):
    p = [cc.vec(q, f"positions[{i}]") for i, q in enumerate(spec.get("positions", []))]
    if len(p) < 4:
        raise ValueError("positions must contain four or more xyz samples")
    dt = cc.num(spec.get("dt", 1 / 24), "dt", exclusive_min=0)
    iterations = int(cc.num(spec.get("iterations", 60), "iterations", minimum=1))
    lam = cc.num(spec.get("smoothness", 0.3), "smoothness", 0.0, 1.0)
    limit = cc.num(spec.get("max_displacement", 1e9), "max_displacement", minimum=0)
    locked = {i if i >= 0 else len(p) + i for i in spec.get("locked_indices", [0, -1])}
    original = [q[:] for q in p]
    for _ in range(iterations):
        nxt = [q[:] for q in p]
        for i in range(1, len(p) - 1):
            if i in locked:
                continue
            mid = cc.mul(cc.add(p[i - 1], p[i + 1]), 0.5)
            cand = cc.add(p[i], cc.mul(cc.sub(mid, p[i]), lam))
            delta = cc.sub(cand, original[i]); dn = cc.norm(delta)
            if dn > limit:
                cand = cc.add(original[i], cc.mul(delta, limit / dn))
            nxt[i] = cand
        p = nxt
    def stats(points):
        samples = [{"time": i * dt, "position": q} for i, q in enumerate(points)]
        return measure({"samples": samples})["summary"]
    return {"tool": "camera_path", "operation": "smooth", "status": "PASS", "positions": p, "locked_indices": sorted(locked),
            "max_shift": max(cc.norm(cc.sub(a, b)) for a, b in zip(p, original)), "before": stats(original), "after": stats(p)}


# ---------------------------------------------------------------- follow (damped spring, exact per step)

def spring_step(x, v, target, omega, zeta, h):
    """Exact solution of x'' = -2 zeta omega x' - omega^2 (x - target) over h for a constant target."""
    y0, v0 = x - target, v
    if zeta < 1.0 - 1e-9:
        wd = omega * math.sqrt(1 - zeta * zeta)
        e = math.exp(-zeta * omega * h)
        c, s = math.cos(wd * h), math.sin(wd * h)
        b = (v0 + zeta * omega * y0) / wd
        y = e * (y0 * c + b * s)
        dy = e * (-zeta * omega * (y0 * c + b * s) + (-y0 * wd * s + b * wd * c))
    elif zeta > 1.0 + 1e-9:
        r = omega * math.sqrt(zeta * zeta - 1)
        r1, r2 = -zeta * omega + r, -zeta * omega - r
        c2 = (v0 - r1 * y0) / (r2 - r1); c1 = y0 - c2
        y = c1 * math.exp(r1 * h) + c2 * math.exp(r2 * h)
        dy = c1 * r1 * math.exp(r1 * h) + c2 * r2 * math.exp(r2 * h)
    else:
        e = math.exp(-omega * h)
        b = v0 + omega * y0
        y = (y0 + b * h) * e
        dy = (b - omega * (y0 + b * h)) * e
    return target + y, dy


def spring_params(spec):
    if "frequency_hz" in spec:
        omega = 2 * math.pi * cc.num(spec["frequency_hz"], "spring.frequency_hz", exclusive_min=0)
        zeta = cc.num(spec.get("damping_ratio", 1.0), "spring.damping_ratio", minimum=0)
    else:
        m = cc.num(spec.get("mass", 1.0), "spring.mass", exclusive_min=0)
        k = cc.num(spec["stiffness"], "spring.stiffness", exclusive_min=0)
        c = cc.num(spec.get("damping", 0.0), "spring.damping", minimum=0)
        omega, zeta = math.sqrt(k / m), c / (2 * math.sqrt(k * m))
    regime = "underdamped" if zeta < 0.999 else "overdamped" if zeta > 1.001 else "critically damped"
    return omega, zeta, regime


def follow(spec):
    fps, times = frame_times(spec)
    omega, zeta, regime = spring_params(spec.get("spring") or {"frequency_hz": 1.0, "damping_ratio": 1.0})
    tkeys = parse_keys(spec["target_keys"], "target_keys")
    dim = len(tkeys[0][1]) if isinstance(tkeys[0][1], list) else 1
    def target_at(t):
        v = eval_keys(tkeys, t)
        return v if isinstance(v, list) else [v]
    x = [float(c) for c in spec.get("initial_position", target_at(times[0][1]))]
    v = [float(c) for c in spec.get("initial_velocity", [0.0] * dim)]
    if len(x) != dim or len(v) != dim:
        raise ValueError("initial_position and initial_velocity must match the target dimension")
    substeps = int(cc.num(spec.get("substeps", 4), "substeps", minimum=1))
    tol = cc.num(spec.get("settle_tolerance", 1e-3), "settle_tolerance", exclusive_min=0)
    rows, settled_at, peak_overshoot = [], None, 0.0
    t_prev = times[0][1]
    for frame, t in times:
        if t > t_prev:
            h = (t - t_prev) / substeps
            for k in range(substeps):
                tgt = target_at(t_prev + (k + 0.5) * h)
                nx, nv = [], []
                for xi, vi, gi in zip(x, v, tgt):
                    a, b = spring_step(xi, vi, gi, omega, zeta, h)
                    nx.append(a); nv.append(b)
                x, v = nx, nv
        t_prev = t
        tgt = target_at(t)
        err = cc.norm(cc.sub(x, tgt))
        if err < tol and cc.norm(v) < tol * omega:
            settled_at = t if settled_at is None else settled_at
        else:
            settled_at = None
        rows.append({"frame": frame, "time": t, "position": x[:], "velocity": v[:], "target": tgt, "error": err})
    final = rows[-1]["target"]
    start = rows[0]["position"]
    travel = cc.sub(final, start)
    if cc.norm(travel) > 1e-12:
        u = cc.unit(travel)
        peak_overshoot = max(0.0, max(cc.dot(cc.sub(r["position"], final), u) for r in rows))
    findings = []
    if settled_at is None:
        findings.append(cc.finding("WARN", "not-settled", "the camera has not settled by the last frame; extend the shot, raise "
                                   "the frequency or raise damping", final_error=rows[-1]["error"]))
    return {"tool": "camera_path", "operation": "follow", "status": cc.overall(findings), "regime": regime,
            "omega_rad_s": omega, "damping_ratio": zeta, "settled_at": settled_at, "peak_overshoot": peak_overshoot,
            "samples": rows, "findings": findings}


# ---------------------------------------------------------------- fling (inertia, snap, bounds)

def rubber_band(x, lo, hi, extent, coefficient):
    """Rational resistance past a bound: displacement approaches `extent` but never reaches it."""
    if lo <= x <= hi:
        return x
    over = x - hi if x > hi else lo - x
    shown = (1 - 1 / (over * coefficient / extent + 1)) * extent
    return hi + shown if x > hi else lo - shown


def fling(spec):
    fps, times = frame_times(spec)
    x0 = cc.num(spec["position"], "position")
    v0 = cc.num(spec["velocity"], "velocity")
    if "decay_per_second" in spec:
        k = cc.num(spec["decay_per_second"], "decay_per_second", exclusive_min=0)
    else:
        d = cc.num(spec["decay_per_frame"], "decay_per_frame", exclusive_min=0, maximum=0.999999)
        k = -math.log(d) * cc.num(spec.get("decay_reference_fps", fps), "decay_reference_fps", exclusive_min=0)
    rest = x0 + v0 / k
    snaps = [cc.num(s, "snap") for s in spec.get("snap_targets", [])]
    bounds = spec.get("bounds")
    chosen = min(snaps, key=lambda s: abs(s - rest)) if snaps else rest
    if bounds:
        lo, hi = cc.num(bounds[0], "bounds[0]"), cc.num(bounds[1], "bounds[1]")
        chosen = min(hi, max(lo, chosen))
    omega, zeta, regime = spring_params(spec.get("spring") or {"frequency_hz": 1.5, "damping_ratio": 1.0})
    handoff = cc.num(spec.get("handoff_speed", abs(v0) * 0.1), "handoff_speed", minimum=0)
    rows, x, v, phase, t_prev = [], x0, v0, "inertia", times[0][1]
    for frame, t in times:
        h = t - t_prev
        t_prev = t
        if h > 0:
            if phase == "inertia":
                e = math.exp(-k * h)
                x, v = x + v * (1 - e) / k, v * e
                if abs(v) <= handoff or (snaps and (x - chosen) * v > 0):
                    phase = "spring"
            else:
                x, v = spring_step(x, v, chosen, omega, zeta, h)
        shown = x
        if bounds:
            ext = cc.num(spec.get("overscroll_extent", (hi - lo) * 0.1 or 1.0), "overscroll_extent", exclusive_min=0)
            shown = rubber_band(x, lo, hi, ext, cc.num(spec.get("overscroll_coefficient", 0.55), "overscroll_coefficient", exclusive_min=0))
        rows.append({"frame": frame, "time": t, "phase": phase, "position": x, "displayed": shown, "velocity": v})
    return {"tool": "camera_path", "operation": "fling", "status": "PASS", "decay_per_second": k, "projected_rest": rest,
            "chosen_target": chosen, "spring_regime": regime, "samples": rows}


# ---------------------------------------------------------------- self-test

def self_test():
    checks = 0
    # cubic-bezier inversion against the CSS ease-in-out midpoint symmetry
    assert abs(cubic_bezier_ease(0.42, 0, 0.58, 1, 0.5) - 0.5) < 1e-9; checks += 1
    assert abs(ease("hold", 0.99)) < 1e-12 and ease("hold", 1.0) == 1.0; checks += 1
    keys = parse_keys([{"time": 0, "value": 0}, {"time": 1, "value": 10, "easing": "hold"}, {"time": 1, "value": 20},
                       {"time": 2, "value": 30}], "k")
    assert eval_keys(keys, 0.5) == 5.0 and eval_keys(keys, 1.5) == 25.0; checks += 1
    # arc-length sampling of an uneven polyline gives even spacing
    spec = {"fps": 10, "duration": 1.0, "path": {"type": "linear", "points": [[0, 0, 0], [1, 0, 0], [10, 0, 0]]},
            "progress": {"keys": [{"time": 0, "value": 0}, {"time": 1, "value": 1}]},
            "orientation": {"mode": "look-at", "target": [5, 0, -10]}}
    r = build(spec)
    xs = [s["position"][0] for s in r["samples"]]
    steps = [b - a for a, b in zip(xs, xs[1:])]
    assert max(steps) - min(steps) < 1e-3 and abs(r["arc_length"] - 10) < 1e-6; checks += 1
    # spline parameter instead: uneven speed is visible
    r2 = build({**spec, "progress": {**spec["progress"], "parameter": "spline"}})
    # spline parameter: half the time covers 1 unit, the other half 9, so the peak is 18 against an even 10
    assert abs(r2["kinematics"]["peak_speed"] - 18.0) < 1e-6 and abs(r["kinematics"]["peak_speed"] - 10.0) < 1e-2; checks += 1
    # look-at puts the target on the optical axis
    s0 = r["samples"][3]
    fwd = cc.unit(cc.sub([5, 0, -10], s0["position"]))
    assert cc.dot(fwd, s0["forward"]) > 1 - 1e-9; checks += 1
    # straight-down look-at is degenerate with up +Y and is reported, not flipped
    r3 = build({"fps": 4, "duration": 1, "path": {"type": "linear", "points": [[0, 5, 0], [1, 5, 0]]},
                "orientation": {"mode": "look-at", "target_keys": [{"time": 0, "value": [0, 0, 0]}, {"time": 1, "value": [1, 0, 0]}]}})
    assert any(f["code"] == "look-at-degenerate" for f in r3["findings"]); checks += 1
    # orbit keeps radius; tangent mode keeps forward along the path
    r4 = build({"fps": 12, "duration": 2, "path": {"type": "orbit", "centre": [0, 0, 0], "radius": 4, "start_deg": 0, "end_deg": 180},
                "orientation": {"mode": "tangent"}})
    assert all(abs(math.hypot(s["position"][0], s["position"][2]) - 4) < 1e-6 for s in r4["samples"]); checks += 1
    # measure: a pure pan of 90 deg/s reads as pan, not roll
    samples = [{"time": i / 10, "position": [0, 0, 0], "rotation": cc.q_from_axis_angle([0, 1, 0], math.radians(9 * i))} for i in range(6)]
    m = measure({"samples": samples})
    assert abs(m["velocity"][0]["pan_deg_s"] - 90) < 1e-6 and abs(m["velocity"][0]["roll_deg_s"]) < 1e-9; checks += 1
    # Euler input is converted to a real rotation: wrapping 350 -> 10 is 20 degrees
    e = measure({"samples": [{"time": 0, "position": [0, 0, 0], "orientation_euler_deg": [0, 350, 0]},
                             {"time": 0.5, "position": [0, 0, 0], "orientation_euler_deg": [0, 10, 0]},
                             {"time": 1.0, "position": [0, 0, 0], "orientation_euler_deg": [0, 30, 0]}]})
    assert abs(e["velocity"][0]["angular_speed_deg_s"] - 40) < 1e-6; checks += 1
    # smooth keeps anchors and lowers jerk
    sm = smooth({"positions": [[0, 0, 0], [1, .4, 0], [2, -.3, 0], [3, .2, 0], [4, 0, 0]], "iterations": 30})
    assert sm["positions"][0] == [0, 0, 0] and sm["after"]["peak_jerk"] <= sm["before"]["peak_jerk"]; checks += 1
    # spring: exact step matches the analytic critically damped response
    x, v = spring_step(1.0, 0.0, 0.0, 2.0, 1.0, 0.5)
    assert abs(x - (1 + 2 * 0.5) * math.exp(-1.0)) < 1e-12; checks += 1
    fo = follow({"fps": 30, "duration": 4, "spring": {"frequency_hz": 1.0, "damping_ratio": 1.0},
                 "target_keys": [{"time": 0, "value": [0, 0, 0], "easing": "hold"}, {"time": 0.5, "value": [2, 0, 0]}],
                 "initial_velocity": [1, 0, 0]})
    assert fo["regime"] == "critically damped" and fo["settled_at"] is not None; checks += 1
    fl = fling({"fps": 60, "duration": 2, "position": 0, "velocity": 3, "decay_per_second": 4, "snap_targets": [0, 1, 2]})
    assert abs(fl["projected_rest"] - 0.75) < 1e-12 and fl["chosen_target"] == 1; checks += 1
    assert abs(rubber_band(10.0, 0, 5, 2, 0.55) - (5 + (1 - 1 / (5 * 0.55 / 2 + 1)) * 2)) < 1e-12; checks += 1
    # Bezier joins: a clean join reports nothing; a gap fails, a corner (not G1) and a handle-length step (G1, not C1) warn
    first = [[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]]
    def join_codes(nxt):
        return [f["code"] for f in bezier_join_findings([first, nxt])]
    assert join_codes([[3, 0, 0], [4, 0, 0], [5, 0, 0], [6, 0, 0]]) == []
    assert join_codes([[3.5, 0, 0], [4, 0, 0], [5, 0, 0], [6, 0, 0]]) == ["bezier-gap"]
    assert join_codes([[3, 0, 0], [3, 1, 0], [3, 2, 0], [3, 3, 0]]) == ["bezier-kink"]
    assert join_codes([[3, 0, 0], [5, 0, 0], [6, 0, 0], [7, 0, 0]]) == ["bezier-speed-step"]; checks += 4
    return {"tool": "camera_path", "status": "PASS", "checks": checks}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    for name, fn, help_text, schema in (
            ("build", build, "sample a camera move per frame (spec follows assets/camera-blocking.schema.json `camera`)", "camera"),
            ("measure", measure, "kinematics, pan/tilt/roll rates, zoom rate and interval checks on pose samples", None),
            ("smooth", smooth, "bounded Laplacian smoothing of sampled positions with locked anchors", None),
            ("follow", follow, "damped-spring follow of a target track with handoff state", None),
            ("fling", fling, "inertial release, snap target, spring settle and bounded overscroll", None)):
        p = sp.add_parser(name, help=help_text)
        p.add_argument("spec", help="JSON specification")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace an existing output file")
        p.set_defaults(fn=fn, schema=schema)
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.cmd:
        ap.error("choose a subcommand or --self-test")
    def handler(a):
        spec = cc.load_json(a.spec)
        if a.schema == "camera" and "camera" in spec:
            require_valid(spec, "camera-blocking.schema.json")
            spec = spec["camera"]
        return a.fn(spec)
    return cc.run_cli(handler, args, (args.spec,))


if __name__ == "__main__":
    sys.exit(main())
