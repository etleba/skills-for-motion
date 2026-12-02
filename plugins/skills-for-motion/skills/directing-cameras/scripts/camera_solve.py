#!/usr/bin/env python3
"""Recover a plate camera from image measurements and on-set data, and handle lens distortion.

  resect      camera from surveyed 3D points and their image positions. With unknown intrinsics:
              normalised DLT for the 3x4 camera matrix (six or more non-coplanar points), RQ decomposition
              into focal, principal point and pose. With a known lens (focal + filmback, or fx): pose only.
              Both are refined by Levenberg-Marquardt on reprojection error. Points marked `holdout` are
              left out of the fit and reported separately. Known distortion is removed first.
  vanishing   focal length, horizon and camera tilt/roll from image line segments grouped by world
              direction: least-squares vanishing points, focal from two orthogonal directions with the
              principal point at the image centre (or from three directions as the orthocentre).
  distortion  Brown-Conrady radial (k1, k2, k3) and tangential (p1, p2) model: distort or undistort
              points, report displacement at the corners and the overscan needed, and write an ST-map
              (.npy pixel map plus 16-bit S and T PNGs) for undistorting or redistorting plates.

Output poses use this Skill's convention (camera looks down -Z, +Y up, quaternion [w,x,y,z],
camera-to-world). Image coordinates are continuous pixels, origin top-left.
"""
from __future__ import annotations

import argparse
import io
import math
import sys

import numpy as np

import _camera_core as cc

CV_TO_GL = np.diag([1.0, -1.0, -1.0])    # OpenCV camera axes (x right, y down, z forward) to this Skill's


# ---------------------------------------------------------------- distortion

def distort_norm(xy, k):
    k1, k2, k3, p1, p2 = k
    x, y = xy[:, 0], xy[:, 1]
    r2 = x * x + y * y
    radial = 1 + k1 * r2 + k2 * r2 * r2 + k3 * r2 ** 3
    xd = x * radial + 2 * p1 * x * y + p2 * (r2 + 2 * x * x)
    yd = y * radial + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y
    return np.stack([xd, yd], -1)


def undistort_norm(xyd, k, iterations=50):
    xy = xyd.copy()
    for _ in range(iterations):
        err = distort_norm(xy, k) - xyd
        xy = xy - err
        if np.abs(err).max() < 1e-12:
            break
    return xy


def coeffs(spec):
    d = spec.get("distortion") or {}
    return [float(d.get(n, 0.0)) for n in ("k1", "k2", "k3", "p1", "p2")]


def intrinsics(spec, size):
    """fx, fy, cx, cy from fx/fy/cx/cy fields or focal_mm + filmback (horizontal fit), cx, cy default centre."""
    w, h = size
    if "fx" in spec:
        fx = cc.num(spec["fx"], "fx", exclusive_min=0); fy = cc.num(spec.get("fy", fx), "fy", exclusive_min=0)
    else:
        lens = cc.Lens({"focal_mm": spec["focal_mm"], "filmback_mm": spec.get("filmback_mm", [36, 24]),
                        "gate_fit": spec.get("gate_fit", "horizontal")}, {"width": w, "height": h})
        fx, fy, _, _ = lens.focal_pixels()
    return fx, fy, float(spec.get("cx", w / 2)), float(spec.get("cy", h / 2))


def to_pixels(norm, K):
    fx, fy, cx, cy = K
    return np.stack([norm[:, 0] * fx + cx, norm[:, 1] * fy + cy], -1)


def to_norm(px, K):
    fx, fy, cx, cy = K
    return np.stack([(px[:, 0] - cx) / fx, (px[:, 1] - cy) / fy], -1)


# ---------------------------------------------------------------- resection

def rodrigues_vec(r):
    th = np.linalg.norm(r)
    if th < 1e-12:
        return np.eye(3)
    k = r / th
    kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * kx + (1 - math.cos(th)) * kx @ kx


def rot_to_vec(R):
    q = cc.q_from_matrix(R.tolist())
    ang = 2 * math.acos(max(-1.0, min(1.0, q[0])))
    s = math.sqrt(max(0.0, 1 - q[0] * q[0]))
    return np.zeros(3) if s < 1e-12 else np.array(q[1:]) / s * ang


def project_cv(X, R, t, K, k=None):
    pc = X @ R.T + t
    n = pc[:, :2] / pc[:, 2:3]
    if k is not None and any(k):
        n = distort_norm(n, k)
    return to_pixels(n, K), pc[:, 2]


def dlt_camera(X, x):
    """Normalised DLT 3x4 camera matrix."""
    def norm2(p):
        c = p.mean(0); s = math.sqrt(2) / np.sqrt(((p - c) ** 2).sum(1)).mean()
        return np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1]])
    def norm3(p):
        c = p.mean(0); s = math.sqrt(3) / np.sqrt(((p - c) ** 2).sum(1)).mean()
        return np.array([[s, 0, 0, -s * c[0]], [0, s, 0, -s * c[1]], [0, 0, s, -s * c[2]], [0, 0, 0, 1]])
    T, U = norm2(x), norm3(X)
    xn = np.c_[x, np.ones(len(x))] @ T.T
    Xn = np.c_[X, np.ones(len(X))] @ U.T
    A = []
    for Xi, (u, v, w) in zip(Xn, xn):
        A.append(np.r_[np.zeros(4), -w * Xi, v * Xi])
        A.append(np.r_[w * Xi, np.zeros(4), -u * Xi])
    _, s, vt = np.linalg.svd(np.array(A))
    P = np.linalg.inv(T) @ vt[-1].reshape(3, 4) @ U
    return P, float(s[-2] / s[0])


def planar_start(X, xn):
    """Camera pose (world to OpenCV camera) from coplanar points and their undistorted normalised image positions.

    The plane's own 2D coordinates map to the image by a homography H ~ [r1 r2 t]; r3 completes the rotation."""
    c = X.mean(0)
    e1, e2 = np.linalg.svd(X - c)[2][:2]
    ab = np.c_[(X - c) @ e1, (X - c) @ e2]
    H = np.asarray(cc.homography_dlt(ab, xn)[0], dtype=float)
    lam = (np.linalg.norm(H[:, 0]) + np.linalg.norm(H[:, 1])) / 2
    h1, h2, h3 = H[:, 0] / lam, H[:, 1] / lam, H[:, 2] / lam
    if h3[2] < 0:
        h1, h2, h3 = -h1, -h2, -h3
    u, _, vt = np.linalg.svd(np.column_stack([h1, h2, np.cross(h1, h2)]))
    Rp = u @ vt
    if np.linalg.det(Rp) < 0:
        Rp[:, 2] = -Rp[:, 2]
    R = Rp @ np.column_stack([e1, e2, np.cross(e1, e2)]).T
    return R, h3 - R @ c


def rq3(M):
    """RQ decomposition with a positive-diagonal upper-triangular factor."""
    P = np.flipud(np.eye(3))
    q, r = np.linalg.qr((P @ M).T)
    R = P @ r.T @ P
    Q = P @ q.T
    S = np.diag(np.sign(np.diag(R)))
    return R @ S, S @ Q


def decompose(P):
    K, R = rq3(P[:, :3])
    t = np.linalg.inv(K) @ P[:, 3]
    if np.linalg.det(R) < 0:
        R, t = -R, -t
    K = K / K[2, 2]
    return K, R, t


def lm(residual, params, iterations=60):
    lam = 1e-3
    r = residual(params); cost = float(r @ r)
    for _ in range(iterations):
        J = np.empty((len(r), len(params)))
        for j in range(len(params)):
            step = 1e-6 * max(1.0, abs(params[j]))
            p2 = params.copy(); p2[j] += step
            J[:, j] = (residual(p2) - r) / step
        A = J.T @ J; g = J.T @ r
        improved = False
        for _ in range(10):
            try:
                delta = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
            except np.linalg.LinAlgError:
                lam *= 10; continue
            trial = params + delta
            rt = residual(trial); ct = float(rt @ rt)
            if ct < cost:
                params, r, cost = trial, rt, ct
                lam = max(lam / 10, 1e-12); improved = True
                break
            lam *= 10
        if not improved or float(np.abs(delta).max()) < 1e-12:
            break
    return params, cost


def resect(spec):
    size = cc.vec(spec["image_size"], "image_size", 2)
    pts = spec["points"]
    X = np.array([cc.vec(p["world"], "points.world") for p in pts])
    x = np.array([cc.vec(p["image"], "points.image", 2) for p in pts])
    hold = np.array([bool(p.get("holdout", False)) for p in pts])
    fit = ~hold
    k = coeffs(spec)
    findings = []
    known = "fx" in spec or "focal_mm" in spec
    if known:
        K = intrinsics(spec, size)
        if fit.sum() < 4:
            raise ValueError("a pose-only solve needs four or more fitted points")
        xn = undistort_norm(to_norm(x[fit], K), k) if any(k) else to_norm(x[fit], K)
        Xf = X[fit]
        def residual(p):
            px, _ = project_cv(Xf, rodrigues_vec(p[:3]), p[3:6], K, k)
            return (px - x[fit]).ravel()
        # starting poses: the linear DLT (non-coplanar points) and, when the points lie in a plane (a floor grid, a
        # wall), the pose from the plane's homography; the refinement runs from each and the best, with every point
        # in front of the camera, is kept
        starts = []
        sv = np.linalg.svd(Xf - Xf.mean(0), compute_uv=False)
        if sv[-1] < 1e-3 * sv[0]:
            starts.append(planar_start(Xf, xn))
        try:
            P, gap = dlt_camera(Xf, xn)       # camera in normalised coordinates: P ~ [R | t]
            u, s, vt = np.linalg.svd(P[:, :3])
            R0, t0 = u @ vt, P[:, 3] / s.mean()
            if np.linalg.det(R0) < 0:
                R0, t0 = -R0, -t0
            if (Xf @ R0.T + t0)[:, 2].mean() < 0:
                R0, t0 = -R0, -t0
            starts.append((R0, t0))
        except np.linalg.LinAlgError:
            pass
        best = None
        for R0, t0 in starts:
            params, cost = lm(residual, np.r_[rot_to_vec(R0), t0])
            behind = bool(((Xf @ rodrigues_vec(params[:3]).T + params[3:6])[:, 2] <= 0).any())
            if best is None or (behind, cost) < (best[0], best[1]):
                best = (behind, cost, params)
        gap = None
        params = best[2]
        R, t = rodrigues_vec(params[:3]), params[3:6]
    else:
        if fit.sum() < 6:
            raise ValueError("an unknown-lens solve needs six or more fitted points; give focal_mm or fx for fewer")
        Xf = X[fit]
        centred = Xf - Xf.mean(0)
        planarity = np.linalg.svd(centred, compute_uv=False)
        if planarity[-1] < 1e-6 * planarity[0]:
            raise ValueError("the surveyed points are coplanar, which cannot fix focal length by DLT; add off-plane points "
                             "or give the lens (focal_mm and filmback_mm)")
        # the linear solve ignores distortion; the refinement below includes it when coefficients are given
        P, gap = dlt_camera(Xf, x[fit])
        Kd, R0, t0 = decompose(P)
        if (Xf @ R0.T + t0)[:, 2].mean() < 0:
            R0, t0 = -R0, -t0
        params = np.r_[Kd[0, 0], Kd[1, 1], Kd[0, 2], Kd[1, 2], rot_to_vec(R0), t0]
        def residual(p):
            px, _ = project_cv(Xf, rodrigues_vec(p[4:7]), p[7:10], tuple(p[:4]), k)
            return (px - x[fit]).ravel()
        params, _ = lm(residual, params)
        K = tuple(params[:4]); R, t = rodrigues_vec(params[4:7]), params[7:10]
        if abs(Kd[0, 1]) > 1e-3 * Kd[0, 0]:
            findings.append(cc.finding("WARN", "skew", "the linear solve found pixel skew; the measurements may be inconsistent",
                                       skew=float(Kd[0, 1])))
    px, depth = project_cv(X, R, t, K, k)
    err = np.linalg.norm(px - x, axis=1)
    if (depth[fit] <= 0).any():
        findings.append(cc.finding("FAIL", "points-behind", "some fitted points end up behind the camera; check the "
                                   "correspondences", indices=[int(i) for i in np.nonzero(depth <= 0)[0]]))
    limit = float(spec.get("max_residual_px", 2.0))
    if err[fit].max() > limit:
        findings.append(cc.finding("WARN", "residual-high", "a fitted point reprojects far from its measurement; remeasure it or "
                                   "check the survey", worst_index=int(np.argmax(np.where(fit, err, -1))), worst_px=float(err[fit].max())))
    if hold.any() and err[hold].max() > limit:
        findings.append(cc.finding("WARN", "holdout-residual-high", "held-out points do not reproject well, so the solve does not "
                                   "generalise away from the fitted points", worst_px=float(err[hold].max())))
    centre = -R.T @ t
    R_gl = (R.T @ CV_TO_GL)                                 # camera-to-world in -Z forward, +Y up
    fx, fy, cx, cy = K
    out = {"tool": "camera_solve", "operation": "resect", "lens_known": known, "fx_px": fx, "fy_px": fy,
           "principal_point_px": [cx, cy], "position": centre.tolist(), "rotation": cc.q_from_matrix(R_gl.tolist()),
           "residual_px": [float(e) for e in err], "rms_fit_px": float(np.sqrt((err[fit] ** 2).mean())),
           "rms_holdout_px": float(np.sqrt((err[hold] ** 2).mean())) if hold.any() else None, "dlt_conditioning": gap}
    if "filmback_mm" in spec:
        film_w = float(spec["filmback_mm"][0])
        out["focal_mm_horizontal_fit"] = fx * film_w / size[0]
    out["findings"] = findings
    out["status"] = cc.overall(findings)
    return out


# ---------------------------------------------------------------- vanishing points

def vanishing_point(segments):
    lines = []
    for s in segments:
        a = np.array([*cc.vec(s[0], "segment", 2), 1.0]); b = np.array([*cc.vec(s[1], "segment", 2), 1.0])
        l = np.cross(a, b)
        lines.append(l / np.linalg.norm(l[:2]))
    _, sv, vt = np.linalg.svd(np.array(lines))
    v = vt[-1]
    residual = float(sv[-1])
    if abs(v[2]) < 1e-12:
        return None, residual
    return v[:2] / v[2], residual


def vanishing(spec):
    size = cc.vec(spec["image_size"], "image_size", 2)
    groups = spec["groups"]
    vps = {}
    for g in groups:
        if len(g["segments"]) < 2:
            raise ValueError(f"group {g.get('id')} needs two or more segments")
        vp, res = vanishing_point(g["segments"])
        vps[g["id"]] = {"point": None if vp is None else vp.tolist(), "line_residual": res, "direction": g.get("direction")}
    finite = [g["id"] for g in groups if vps[g["id"]]["point"] is not None]
    findings = []
    c = np.array([float(spec.get("cx", size[0] / 2)), float(spec.get("cy", size[1] / 2))])
    pair = spec.get("orthogonal_pair") or finite[:2]
    out = {"tool": "camera_solve", "operation": "vanishing", "vanishing_points": vps}
    if len(finite) >= 3 and spec.get("principal_from_three", False):
        a, b, d = (np.array(vps[i]["point"]) for i in finite[:3])
        # orthocentre of the triangle of three orthogonal vanishing points
        A = np.array([d - b, d - a]); rhs = np.array([(d - b) @ a, (d - a) @ b])
        c = np.linalg.solve(A, rhs)
        out["principal_point_px"] = c.tolist()
    if len(pair) == 2 and all(p in finite for p in pair):
        v1, v2 = (np.array(vps[p]["point"]) for p in pair)
        f2 = -float((v1 - c) @ (v2 - c))
        if f2 <= 0:
            findings.append(cc.finding("FAIL", "not-orthogonal", "these two directions cannot be orthogonal for any focal length "
                                       "with this principal point; check the grouping of lines", pair=pair))
        else:
            f = math.sqrt(f2)
            out["focal_px"] = f
            if "filmback_mm" in spec:
                out["focal_mm_horizontal_fit"] = f * float(spec["filmback_mm"][0]) / size[0]
            out["hfov_deg"] = math.degrees(2 * math.atan(size[0] / (2 * f)))
            h = v2 - v1
            roll = math.degrees(math.atan2(h[1], h[0]))
            if roll > 90: roll -= 180
            if roll < -90: roll += 180
            # tilt from the horizon's offset from the principal point
            n = np.array([-h[1], h[0]]) / np.linalg.norm(h)
            dist = float((c - v1) @ n)
            out.update({"horizon_through": [v1.tolist(), v2.tolist()], "horizon_roll_deg": roll,
                        "camera_tilt_deg": math.degrees(math.atan2(dist, f))})
    else:
        findings.append(cc.finding("WARN", "need-two-directions", "give two groups of lines along orthogonal world directions "
                                   "with finite vanishing points to recover focal length"))
    out["findings"] = findings
    out["status"] = cc.overall(findings)
    return out


# ---------------------------------------------------------------- distortion

def distortion(spec, stmap_dir=None, force=False):
    size = cc.vec(spec["image_size"], "image_size", 2)
    K = intrinsics(spec, size)
    k = coeffs(spec)
    out = {"tool": "camera_solve", "operation": "distortion", "coefficients": dict(zip(("k1", "k2", "k3", "p1", "p2"), k))}
    w, h = size
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h], [w / 2, 0], [0, h / 2]], dtype=float)
    dc = to_pixels(distort_norm(to_norm(corners, K), k), K)
    out["corner_displacement_px"] = [float(v) for v in np.linalg.norm(dc - corners, axis=1)]
    uc = to_pixels(undistort_norm(to_norm(corners, K), k), K)
    reach = np.abs(uc - np.array([w / 2, h / 2])).max(axis=0) / np.array([w / 2, h / 2])
    out["undistorted_extent_factor"] = [float(reach[0]), float(reach[1])]
    out["overscan_to_keep_corners"] = float(max(reach.max(), 1.0))
    for key in ("distort", "undistort"):
        if key in spec:
            p = np.array([cc.vec(q, f"{key} point", 2) for q in spec[key]])
            f = distort_norm if key == "distort" else undistort_norm
            out[key + "ed"] = to_pixels(f(to_norm(p, K), k), K).tolist()
    if stmap_dir:
        from pathlib import Path
        import _camera_image as ci
        mode = spec.get("stmap", "undistort")
        us, vs = np.meshgrid(np.arange(int(w)) + 0.5, np.arange(int(h)) + 0.5)
        grid = np.stack([us.ravel(), vs.ravel()], -1)
        if mode == "undistort":   # for each clean output pixel, where to read in the distorted plate
            src = to_pixels(distort_norm(to_norm(grid, K), k), K)
        else:                     # for each distorted output pixel, where to read in the clean render
            src = to_pixels(undistort_norm(to_norm(grid, K), k), K)
        src = src.reshape(int(h), int(w), 2).astype(np.float32)
        d = Path(stmap_dir)
        bio = io.BytesIO(); np.save(bio, src)
        out["stmap_npy"] = cc.write_bytes(bio.getvalue(), d / f"stmap_{mode}.npy", (), force)
        out["stmap_s_png"] = ci.save_gray(src[..., 0] / w, d / f"stmap_{mode}_s.png", (), force, bits=16)
        out["stmap_t_png"] = ci.save_gray(1.0 - src[..., 1] / h, d / f"stmap_{mode}_t.png", (), force, bits=16)
        out["stmap_convention"] = "S = x / width, T = 1 - y / height (bottom-up, as Nuke's STMap); the .npy holds pixel x, y"
    out["status"] = "PASS"
    return out


# ---------------------------------------------------------------- self-test

def synth_camera():
    R_gl, _ = cc.look_at_matrix([4.0, 2.0, 6.0], [0.0, 0.5, 0.0], [0, 1, 0])
    R_gl = np.array(R_gl)
    R = (R_gl @ CV_TO_GL).T                                  # world -> OpenCV camera
    C = np.array([4.0, 2.0, 6.0])
    t = -R @ C
    return R, t, C, R_gl


def self_test():
    rng = np.random.default_rng(7)
    R, t, C, R_gl = synth_camera()
    K = (1600.0, 1600.0, 960.0, 540.0)
    k = [-0.08, 0.01, 0.0, 0.0005, -0.0003]
    X = rng.uniform([-2, 0, -2], [2, 2, 2], (14, 3))
    x, _ = project_cv(X, R, t, K, k)
    x += rng.normal(0, 0.2, x.shape)
    pts = [{"world": a.tolist(), "image": b.tolist(), "holdout": i >= 11} for i, (a, b) in enumerate(zip(X, x))]
    known = resect({"image_size": [1920, 1080], "fx": 1600, "points": pts, "distortion": dict(zip(("k1", "k2", "k3", "p1", "p2"), k))})
    assert np.linalg.norm(np.array(known["position"]) - C) < 0.05 and known["rms_holdout_px"] < 1.0, known["position"]
    xu, _ = project_cv(X, R, t, K)
    pts2 = [{"world": a.tolist(), "image": b.tolist()} for a, b in zip(X, xu)]
    unk = resect({"image_size": [1920, 1080], "points": pts2, "filmback_mm": [36, 24]})
    assert abs(unk["fx_px"] - 1600) < 1e-3 and abs(unk["focal_mm_horizontal_fit"] - 30.0) < 1e-4
    assert cc.q_angle_deg(unk["rotation"], cc.q_from_matrix(R_gl.tolist())) < 1e-4
    # vanishing points of a synthetic box: x-direction and z-direction lines
    segs = {"x": [], "z": []}
    for y0 in (0.0, 1.0):
        for z0 in (-1.0, 1.0):
            a, _ = project_cv(np.array([[-1.0, y0, z0], [1.0, y0, z0]]), R, t, K); segs["x"].append(a.tolist())
        for x0 in (-1.0, 1.0):
            a, _ = project_cv(np.array([[x0, y0, -1.0], [x0, y0, 1.0]]), R, t, K); segs["z"].append(a.tolist())
    v = vanishing({"image_size": [1920, 1080], "groups": [{"id": "x", "segments": segs["x"]}, {"id": "z", "segments": segs["z"]}]})
    assert abs(v["focal_px"] - 1600) < 1e-3 and abs(v["horizon_roll_deg"]) < 1e-6
    # distortion round trip
    d = distortion({"image_size": [1920, 1080], "fx": 1600, "distortion": {"k1": -0.08, "k2": 0.01},
                    "distort": [[100, 80], [1800, 1000]]})
    back = distortion({"image_size": [1920, 1080], "fx": 1600, "distortion": {"k1": -0.08, "k2": 0.01}, "undistort": d["distorted"]})
    assert np.allclose(back["undistorted"], [[100, 80], [1800, 1000]], atol=1e-6) and d["overscan_to_keep_corners"] > 1.0
    try:
        resect({"image_size": [1920, 1080], "points": [{"world": [a, b, 0], "image": [a * 100, b * 100]} for a in range(3) for b in range(3)]})
        raise AssertionError("coplanar points accepted")
    except ValueError:
        pass
    # a known lens and a floor grid: coplanar points are fine for a pose-only solve (four points are enough)
    for n in (4, 9):
        floor = np.c_[rng.uniform(-2, 2, n), np.zeros(n), rng.uniform(-2, 2, n)]
        xf, _ = project_cv(floor, R, t, K)
        flat = resect({"image_size": [1920, 1080], "fx": 1600, "points": [{"world": a.tolist(), "image": b.tolist()} for a, b in zip(floor, xf)]})
        assert np.linalg.norm(np.array(flat["position"]) - C) < 1e-3 and flat["rms_fit_px"] < 1e-3, (n, flat["position"], flat["rms_fit_px"])
    return {"tool": "camera_solve", "status": "PASS", "checks": 10}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    for name, help_text in (("resect", "camera from surveyed points and image positions"),
                            ("vanishing", "focal and horizon from grouped image lines"),
                            ("distortion", "distort/undistort points and write ST-maps")):
        p = sp.add_parser(name, help=help_text)
        p.add_argument("spec", help="JSON specification")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
        if name == "distortion":
            p.add_argument("--stmap-dir", help="write the ST-map (.npy and 16-bit S/T PNGs) here")
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.cmd:
        ap.error("choose a subcommand or --self-test")
    def handler(a):
        spec = cc.load_json(a.spec)
        if a.cmd == "resect":
            return resect(spec)
        if a.cmd == "vanishing":
            return vanishing(spec)
        return distortion(spec, a.stmap_dir, a.force)
    return cc.run_cli(handler, args, (args.spec,))


if __name__ == "__main__":
    sys.exit(main())
