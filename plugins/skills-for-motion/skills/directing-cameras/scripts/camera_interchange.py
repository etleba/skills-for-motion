#!/usr/bin/env python3
"""Move a camera between applications without changing what it sees.

  convert  apply one world basis change and unit scale to camera positions and orientations, switch the
           camera-axis convention (opengl: looks down -Z, +Y up; opencv: looks down +Z, +Y down), and carry
           the lens across filmbacks by keeping the field of view on the fitted dimension. Check points are
           projected through the source and converted cameras; any pixel difference is reported.
  bake     sample sparse camera keys (position linear or keyed, rotation by shortest-arc slerp, focal) at a
           receiver frame rate over a frame range with handles, label frames with timecode (drop-frame for
           29.97 and 59.94), and report the largest per-frame position and rotation steps and the error
           at the original key times.
  verify   compare two camera sample sets (for example source and reimport) frame by frame by projecting
           check points; reports the worst pixel difference per frame and the frame offset that best
           aligns them, which exposes off-by-one reconforms.

Rotations are camera-to-world quaternions [w, x, y, z]. A basis change with negative determinant flips
handedness; the camera axes must flip with it, or the result is not a rotation and is refused.
"""
from __future__ import annotations

import argparse
import math
import sys

import _camera_core as cc

CAMERA_AXES = {"opengl": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "opencv": [[1, 0, 0], [0, -1, 0], [0, 0, -1]]}


def det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def matrix(value, label):
    if not isinstance(value, list) or len(value) != 3 or any(not isinstance(r, list) or len(r) != 3 for r in value):
        raise ValueError(f"{label} must be a 3x3 matrix")
    return [[cc.num(x, label) for x in r] for r in value]


def rotation_of(sample, axes, label):
    """Camera-to-world rotation in this Skill's (opengl) camera axes."""
    R = cc.q_to_matrix(cc.vec(sample["rotation"], f"{label}.rotation", 4))
    return cc.mat_mul(R, CAMERA_AXES[axes])     # opencv local -> opengl local is the same diagonal flip


def lens_fov(lens, frame):
    L = cc.Lens({"projection": "perspective", **lens}, frame)
    return L, L.fov_deg()


def convert_samples(spec):
    B = matrix(spec.get("basis", [[1, 0, 0], [0, 1, 0], [0, 0, 1]]), "basis")
    btb = cc.mat_mul(B, cc.mat_t(B))
    if any(abs(btb[r][c] - (1.0 if r == c else 0.0)) > 1e-9 for r in range(3) for c in range(3)):
        raise ValueError("basis must be orthonormal (axis swaps and sign flips); put unit changes in unit_scale")
    s = cc.num(spec.get("unit_scale", 1.0), "unit_scale", exclusive_min=0)
    src_axes, dst_axes = spec.get("source_axes", "opengl"), spec.get("target_axes", "opengl")
    if src_axes not in CAMERA_AXES or dst_axes not in CAMERA_AXES:
        raise ValueError("camera axes must be opengl or opencv")
    C_dst = CAMERA_AXES[dst_axes]
    flip_local = det3(B) < 0
    handed = [[1, 0, 0], [0, 1, 0], [0, 0, -1]] if flip_local else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    out = []
    for i, smp in enumerate(spec["samples"]):
        label = f"samples[{i}]"
        R_gl = rotation_of(smp, src_axes, label)
        Rt = cc.mat_mul(cc.mat_mul(B, R_gl), handed)        # target world, opengl-style local axes
        Rt = cc.mat_mul(Rt, C_dst)
        if det3(Rt) < 0.5:
            raise ValueError("the converted orientation is not a rotation; check the basis and the camera axes")
        row = {"time": smp.get("time", i), "position": [s * x for x in cc.mat_vec(B, cc.vec(smp["position"], f"{label}.position"))],
               "rotation": cc.q_from_matrix(Rt)}
        if "focal_mm" in smp:
            row["focal_mm"] = smp["focal_mm"]
        out.append(row)
    quats, _ = cc.q_hemisphere([r["rotation"] for r in out])
    for r, q in zip(out, quats):
        r["rotation"] = q
    return out, B, s, flip_local


def convert(spec):
    frame = spec.get("frame") or {"width": 1920, "height": 1080}
    out, B, s, flipped = convert_samples(spec)
    src_lens = spec.get("source_lens")
    dst_lens = None
    if src_lens:
        L, (hfov, vfov) = lens_fov(src_lens, frame)
        target = dict(spec.get("target_lens") or src_lens)
        fit = target.get("gate_fit", "horizontal")
        T = cc.Lens({"projection": "perspective", **{**target, "focal_mm": 50.0}}, frame)
        w, h = T.image_film_mm()
        focal = w / (2 * math.tan(math.radians(hfov) / 2)) if fit in ("horizontal", "auto", "fill", "overscan") else \
            h / (2 * math.tan(math.radians(vfov) / 2))
        dst_lens = {**target, "focal_mm": focal}
        scale_focal = focal / L.focal
        for r in out:
            if "focal_mm" in r:
                r["focal_mm"] = r["focal_mm"] * scale_focal
    findings = []
    checks = []
    if spec.get("check_points") and src_lens:
        Ls = cc.Lens({"projection": "perspective", **src_lens}, frame)
        Lt = cc.Lens({"projection": "perspective", **dst_lens}, frame)
        worst = 0.0
        for smp, conv in zip(spec["samples"], out):
            Rs = rotation_of(smp, spec.get("source_axes", "opengl"), "sample")
            Rt = cc.mat_mul(cc.q_to_matrix(conv["rotation"]), CAMERA_AXES[spec.get("target_axes", "opengl")])
            if flipped:
                Rt = cc.mat_mul(Rt, [[1, 0, 0], [0, 1, 0], [0, 0, -1]])
            for p in spec["check_points"]:
                p = cc.vec(p, "check_points")
                a = Ls.project_camera(cc.world_to_camera(p, cc.vec(smp["position"], "position"), Rs))
                pt = [s * x for x in cc.mat_vec(B, p)]
                local = cc.world_to_camera(pt, conv["position"], Rt)   # back in -Z forward, +Y up local axes
                b = Lt.project_camera([x / s for x in local])
                if a[0] is None or b[0] is None:
                    continue
                d = math.hypot(a[0] - b[0], a[1] - b[1])
                worst = max(worst, d)
            checks.append(worst)
        tol = cc.num(spec.get("tolerance_px", 0.01), "tolerance_px", minimum=0)
        if worst > tol:
            findings.append(cc.finding("FAIL", "projection-changed", "check points land in different places after conversion; "
                                       "the basis, axes or lens mapping is wrong", worst_px=worst))
    axes = spec.get("target_axes", "opengl")
    convention = {("opengl", False): "looks down -Z, +Y up, right-handed (OpenGL, USD, Blender, Maya)",
                  ("opencv", False): "looks down +Z, +Y down, right-handed (OpenCV, COLMAP)",
                  ("opengl", True): "looks down +Z, +Y up, left-handed (as Unity)",
                  ("opencv", True): "looks down -Z, +Y down, left-handed"}[(axes, flipped)]
    return {"tool": "camera_interchange", "operation": "convert", "status": cc.overall(findings), "basis": B, "unit_scale": s,
            "handedness_flipped": flipped, "target_camera_convention": convention, "target_lens": dst_lens, "samples": out,
            "check_worst_px": max(checks) if checks else None, "findings": findings}


def timecode(frame, fps, drop):
    """SMPTE timecode label; drop-frame for 29.97/59.94 skips frame numbers 0-1 (0-3) each minute except tenths."""
    nominal = int(round(fps))
    if drop:
        d = 2 if nominal == 30 else 4
        per10 = nominal * 600 - d * 9
        tens, rem = divmod(frame, per10)
        frame = frame + d * 9 * tens + (d * ((rem - d) // (nominal * 60 - d)) if rem > d else 0)
    ff = frame % nominal; ss = (frame // nominal) % 60; mm = (frame // (nominal * 60)) % 60; hh = frame // (nominal * 3600)
    return f"{hh:02d}:{mm:02d}:{ss:02d}{';' if drop else ':'}{ff:02d}"


def keyed(raw, size, label):
    rows = sorted(((cc.num(k["time"], f"{label}.time"), cc.vec(k["value"], f"{label}.value", size) if size else
                    cc.num(k["value"], f"{label}.value")) for k in raw), key=lambda r: r[0])
    if any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError(f"{label} times must be unique")
    return rows


def sample(rows, t, kind):
    if t <= rows[0][0]:
        return rows[0][1]
    if t >= rows[-1][0]:
        return rows[-1][1]
    for (t0, a), (t1, b) in zip(rows, rows[1:]):
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0)
            if kind == "rotation":
                return cc.q_slerp(a, b, u)
            if kind == "vector":
                return cc.lerp(a, b, u)
            return a + (b - a) * u
    return rows[-1][1]


def bake(spec):
    fps = cc.num(spec["fps"], "fps", exclusive_min=0)
    f0, f1 = [int(cc.num(x, "frame_range")) for x in spec["frame_range"]]
    handles = int(cc.num(spec.get("handles", 0), "handles", minimum=0))
    offset = cc.num(spec.get("time_offset_s", 0.0), "time_offset_s")
    drop = bool(spec.get("drop_frame", False))
    if drop and abs(fps - 29.97) > 0.01 and abs(fps - 59.94) > 0.01:
        raise ValueError("drop-frame timecode applies only to 29.97 and 59.94 fps")
    pos = keyed(spec["position_keys"], 3, "position_keys")
    rot = keyed(spec["rotation_keys"], 4, "rotation_keys")
    rot = [(t, q) for t, q in zip([r[0] for r in rot], cc.q_hemisphere([r[1] for r in rot])[0])]
    foc = keyed(spec["focal_keys"], None, "focal_keys") if "focal_keys" in spec else None
    frames = []
    for f in range(f0 - handles, f1 + handles + 1):
        t = f / fps + offset
        row = {"frame": f, "timecode": timecode(f, fps, drop), "time": t, "handle": not (f0 <= f <= f1),
               "position": sample(pos, t, "vector"), "rotation": sample(rot, t, "rotation")}
        if foc:
            row["focal_mm"] = sample(foc, t, "scalar")
        frames.append(row)
    steps_p = [cc.norm(cc.sub(b["position"], a["position"])) for a, b in zip(frames, frames[1:])]
    steps_r = [cc.q_angle_deg(a["rotation"], b["rotation"]) for a, b in zip(frames, frames[1:])]
    findings = []
    # the baked frames resampled linearly at each key time against the key itself
    key_err = []
    for t, q in rot:
        fr = (t - offset) * fps
        lo = math.floor(fr)
        if f0 - handles <= lo and lo + 1 <= f1 + handles:
            a, b = frames[lo - (f0 - handles)], frames[lo + 1 - (f0 - handles)]
            key_err.append(cc.q_angle_deg(cc.q_slerp(a["rotation"], b["rotation"], fr - lo), q))
    limit = spec.get("max_rotation_step_deg")
    if limit is not None and max(steps_r, default=0) > float(limit):
        findings.append(cc.finding("WARN", "fast-rotation-per-frame", "the camera turns more per frame than the limit; at this "
                                   "rate interpolation in the receiver can cut corners, so bake at a higher rate or with subframes",
                                   worst_deg=max(steps_r)))
    return {"tool": "camera_interchange", "operation": "bake", "status": cc.overall(findings), "fps": fps,
            "frame_range": [f0, f1], "handles": handles, "frames": frames, "max_position_step": max(steps_p, default=0.0),
            "max_rotation_step_deg": max(steps_r, default=0.0), "max_key_error_deg": max(key_err, default=0.0),
            "findings": findings}


def verify(spec):
    frame = spec.get("frame") or {"width": 1920, "height": 1080}
    lens_a = cc.Lens({"projection": "perspective", **spec["lens_a"]}, frame)
    lens_b = cc.Lens({"projection": "perspective", **spec.get("lens_b", spec["lens_a"])}, frame)
    A, Bs = spec["samples_a"], spec["samples_b"]
    pts = [cc.vec(p, "check_points") for p in spec["check_points"]]
    def proj(sample_row, lens):
        L = lens
        if "focal_mm" in sample_row:
            L = cc.Lens({"projection": "perspective", **{**spec["lens_a"], "focal_mm": sample_row["focal_mm"]}}, frame)
        R = cc.q_to_matrix(sample_row["rotation"])
        return [L.project_camera(cc.world_to_camera(p, sample_row["position"], R)) for p in pts]
    pa = [proj(s, lens_a) for s in A]
    pb = [proj(s, lens_b) for s in Bs]
    def diff(i, j):
        worst = 0.0
        for a, b in zip(pa[i], pb[j]):
            if a[0] is None or b[0] is None:
                continue
            worst = max(worst, math.hypot(a[0] - b[0], a[1] - b[1]))
        return worst
    max_shift = int(spec.get("max_offset_frames", 3))
    best = None
    for k in range(-max_shift, max_shift + 1):
        pairs = [(i, i + k) for i in range(len(pa)) if 0 <= i + k < len(pb)]
        if not pairs:
            continue
        err = sum(diff(i, j) for i, j in pairs) / len(pairs)
        if best is None or err < best[1] - 1e-9:
            best = (k, err)
    per_frame = [diff(i, i) for i in range(min(len(pa), len(pb)))]
    tol = cc.num(spec.get("tolerance_px", 0.5), "tolerance_px", minimum=0)
    findings = []
    if best and best[0] != 0 and best[1] < (sum(per_frame) / max(1, len(per_frame))) * 0.5:
        findings.append(cc.finding("FAIL", "frame-offset", "the second camera matches best when shifted; the reconform or bake "
                                   "is offset by whole frames", best_offset_frames=best[0], mean_px_at_best=best[1]))
    elif max(per_frame, default=0) > tol:
        findings.append(cc.finding("FAIL", "projection-differs", "the cameras project check points differently",
                                   worst_frame=per_frame.index(max(per_frame)), worst_px=max(per_frame)))
    return {"tool": "camera_interchange", "operation": "verify", "status": cc.overall(findings), "per_frame_worst_px": per_frame,
            "best_offset_frames": best[0] if best else None, "offset_meaning": "samples_a[i] matches samples_b[i + offset]",
            "findings": findings}


def self_test():
    # Y-up metres, opengl axes -> Z-up centimetres, opencv axes: check points must project identically
    R, _ = cc.look_at_matrix([3, 2, 5], [0, 1, 0], [0, 1, 0])
    q = cc.q_from_matrix(R)
    yup_to_zup = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    spec = {"basis": yup_to_zup, "unit_scale": 100.0, "source_axes": "opengl", "target_axes": "opencv",
            "samples": [{"time": 0, "position": [3, 2, 5], "rotation": q, "focal_mm": 35}],
            "source_lens": {"focal_mm": 35, "filmback_mm": [36, 24]}, "target_lens": {"filmback_mm": [23.76, 13.365]},
            "check_points": [[0, 1, 0], [1, 0.5, -1], [-1, 2, 1]]}
    r = convert(spec)
    assert r["status"] == "PASS" and r["samples"][0]["position"] == [300.0, -500.0, 200.0]
    assert abs(r["target_lens"]["focal_mm"] - 35 * 23.76 / 36) < 1e-9
    # a mirrored world converts with the camera's local Z mirrored too, and still projects identically
    m = convert({**spec, "basis": [[1, 0, 0], [0, 1, 0], [0, 0, -1]], "unit_scale": 1.0, "target_axes": "opengl"})
    assert m["handedness_flipped"] and m["status"] == "PASS" and "left-handed" in m["target_camera_convention"]
    try:
        convert({**spec, "basis": [[2, 0, 0], [0, 1, 0], [0, 0, 1]]})
        raise AssertionError("a scaling basis was accepted")
    except ValueError:
        pass
    # timecode: 29.97 drop-frame skips ;00 and ;01 at minute 1
    assert timecode(1799, 29.97, True) == "00:00:59;29" and timecode(1800, 29.97, True) == "00:01:00;02"
    assert timecode(17982, 29.97, True) == "00:10:00;00"
    b = bake({"fps": 24, "frame_range": [0, 24], "handles": 2,
              "position_keys": [{"time": 0, "value": [0, 0, 0]}, {"time": 1, "value": [1, 0, 0]}],
              "rotation_keys": [{"time": 0, "value": [1, 0, 0, 0]}, {"time": 1, "value": cc.q_from_axis_angle([0, 1, 0], math.radians(90))}],
              "max_rotation_step_deg": 3})
    assert len(b["frames"]) == 29 and b["frames"][0]["handle"] and abs(b["max_rotation_step_deg"] - 3.75) < 1e-6
    assert b["max_key_error_deg"] < 1e-6 and b["status"] == "WARN"
    frames = [{"position": [0.1 * i, 0, 5], "rotation": [1, 0, 0, 0]} for i in range(10)]
    v = verify({"lens_a": {"focal_mm": 35}, "samples_a": frames, "samples_b": frames[1:] + frames[-1:],
                "check_points": [[0, 0, 0], [1, 1, 0]]})
    # B shows at frame i what A shows at frame i + 1, so A[i] matches B[i - 1]
    assert v["best_offset_frames"] == -1 and v["findings"][0]["code"] == "frame-offset"
    return {"tool": "camera_interchange", "status": "PASS", "checks": 8}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    for name, fn, help_text in (("convert", convert, "basis, units, camera axes and lens across applications"),
                                ("bake", bake, "sample keys at a receiver frame rate with handles and timecode"),
                                ("verify", verify, "compare two cameras frame by frame through check points")):
        p = sp.add_parser(name, help=help_text)
        p.add_argument("spec", help="JSON specification")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace an existing output file")
        p.set_defaults(fn=fn)
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.cmd:
        ap.error("choose a subcommand or --self-test")
    return cc.run_cli(lambda a: a.fn(cc.load_json(a.spec)), args, (args.spec,))


if __name__ == "__main__":
    sys.exit(main())
