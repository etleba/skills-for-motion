#!/usr/bin/env python3
"""Measure how pictures move: align two frames, register them robustly from matched features, estimate dense
optical flow with occlusion and texture checks, track a planar region through a shot into a track file,
stabilise a shot from its track, and judge a track's residuals.

Subcommands:
  estimate   global map between two frames without features: translation by phase correlation, or rotation,
             scale and translation by Fourier-Mellin (log-polar phase correlation of the spectra, the 180-degree
             ambiguity settled by the translation peak), refined on corners. Writes a matrix JSON that
             geometry_transform.py warp reads, the aligned frame and a difference picture.
  register   robust feature registration: Shi-Tomasi corners in frame A, pyramidal Lucas-Kanade into frame B
             (started from a coarse phase-correlation shift), forward-backward check, RANSAC fit of a
             translation, similarity, affine or homography, least-squares refit on the inliers. Reports
             inliers, residuals, and a grid of tiles the model leaves misaligned (parallax, moving subjects).
  flow       dense optical flow from frame A to frame B (pyramidal Lucas-Kanade with warping, a median step and
             a regulariser), plus the backward flow for a forward-backward consistency mask (occlusions,
             disocclusions) and a texture confidence map. Writes flow .npy, a colour-wheel picture, the masks and
             frame B pulled back into A's geometry.
  track      follow a planar region (x,y,w,h in the reference frame) through a frame folder. Each frame is
             matched against the reference picture warped by the previous frame's estimate, so error does not
             accumulate from frame to frame. Writes the track file (assets/tracking-and-matte-handoff.schema.json)
             with a status, score and residual per frame, and optional overlay frames outlining the region.
  stabilise  warp a frame folder with its track: lock every frame to the reference, or remove only the jitter
             (the track minus its moving average). Reports the largest correction and the border it uncovers.
  residuals  summarise a track file (residuals, scores, statuses, sudden jumps in the tracked corners) or an
             authored list of residuals against a threshold.

Usage:
  registration_flow.py estimate --a a.png --b b.png [--model translation|similarity] [--matrix-out m.json]
      [--aligned b_in_a.png] [--diff diff.png] [--region x,y,w,h] [--no-refine]
  registration_flow.py register --a a.png --b b.png [--model homography] [--threshold 1.5] [--coarse translation|similarity|none]
      [--matrix-out m.json] [--aligned b_in_a.png] [--diff diff.png] [--max-corners 600] [--tiles 6]
  registration_flow.py flow --a a.png --b b.png --out flow.npy [--colour flow.png] [--mask bad.png] [--warped b_in_a.png]
      [--levels 4] [--window 7] [--iterations 5]
  registration_flow.py track --frames dir/ --region x,y,w,h --out track.json [--model homography] [--reference-index 0]
      [--overlay-dir dir/] [--holdout-dir dir/] [--pattern "*.png"]
  registration_flow.py stabilise --frames dir/ --track track.json --out-dir dir/ [--mode lock|smooth] [--window 9]
  registration_flow.py residuals (--track track.json | --input residuals.json) [--max-residual 0.5]
  registration_flow.py --self-test
Pictures are tracked on the luminance of their code values. Coordinates are pixel centres at integers, x right,
y down; a matrix maps frame A (or the reference) to frame B. Requires numpy, Pillow and scipy.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import (emit_json, finding, finite, list_frames, load_json, overall, parse_floats,  # noqa: E402
                      read_image, write_image, write_text)

TOOL = "registration_flow"
SCHARR_X = np.array([[-3, 0, 3], [-10, 0, 10], [-3, 0, 3]], dtype=np.float64) / 32.0


# ---------------------------------------------------------------- pictures
def load_grey(path):
    array, info = read_image(path)
    return cc.to_grey(array), array, dict(info, path=str(path))


def parse_region(text, shape):
    x, y, w, h = parse_floats(text, "region", 4)
    if w < 4 or h < 4:
        raise ValueError("region must be at least 4x4 pixels")
    if x < 0 or y < 0 or x + w > shape[1] or y + h > shape[0]:
        raise ValueError("region must lie inside the frame")
    return x, y, w, h


def pyramid(img, levels):
    out = [np.asarray(img, dtype=np.float64)]
    for _ in range(levels - 1):
        if min(out[-1].shape) < 16:
            break
        out.append(cc.pyr_down(out[-1]))
    return out


def scharr(img):
    return cc.correlate2d(img, SCHARR_X, "nearest"), cc.correlate2d(img, SCHARR_X.T, "nearest")


# ---------------------------------------------------------------- corners and sparse Lucas-Kanade
def min_eigen(img, block=3):
    gx = cc.correlate2d(img, np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float64), "reflect")
    gy = cc.correlate2d(img, np.array([[-1, -2, -1], [0, 0, 0], [1, 2, 1]], dtype=np.float64), "reflect")
    r = block // 2
    sxx, syy, sxy = cc.box(gx * gx, r, "reflect"), cc.box(gy * gy, r, "reflect"), cc.box(gx * gy, r, "reflect")
    return 0.5 * ((sxx + syy) - np.sqrt((sxx - syy) ** 2 + 4 * sxy * sxy))


def good_features(img, max_corners=500, quality=0.01, min_distance=8, mask=None, block=3):
    """Shi-Tomasi corners: local maxima of the smaller structure-tensor eigenvalue above quality x the best,
    taken strongest first and kept at least min_distance apart."""
    from scipy.ndimage import maximum_filter
    lam = min_eigen(img, block)
    if mask is not None:
        lam = np.where(mask, lam, 0.0)
    peak = float(lam.max())
    if peak <= 0:
        return np.zeros((0, 2))
    keep = (lam >= quality * peak) & (lam == maximum_filter(lam, size=3))
    ys, xs = np.nonzero(keep)
    order = np.argsort(-lam[ys, xs], kind="stable")
    chosen = []
    occupied = np.zeros(img.shape, bool)
    r = int(math.ceil(min_distance))
    for i in order:
        y, x = ys[i], xs[i]
        if occupied[y, x]:
            continue
        chosen.append((x, y))
        y0, y1 = max(0, y - r), min(img.shape[0], y + r + 1)
        x0, x1 = max(0, x - r), min(img.shape[1], x + r + 1)
        yy, xx = np.ogrid[y0:y1, x0:x1]
        occupied[y0:y1, x0:x1] |= (yy - y) ** 2 + (xx - x) ** 2 < min_distance ** 2
        if len(chosen) >= max_corners:
            break
    return np.asarray(chosen, dtype=np.float64)


class CubicSampler:
    """Cubic B-spline sampling with the spline coefficients computed once, so a Newton loop that samples the
    same picture many times does not refilter it every time."""

    def __init__(self, img):
        from scipy.ndimage import spline_filter
        self.coef = spline_filter(np.asarray(img, dtype=np.float64), order=3, mode="nearest")

    def __call__(self, xs, ys):
        from scipy.ndimage import map_coordinates
        return map_coordinates(self.coef, np.stack([ys, xs]), order=3, mode="nearest", prefilter=False)


def lk_points(prev_pyr, next_pyr, pts, guess=None, win=10, iterations=30, eps=0.01):
    """Pyramidal Lucas-Kanade (Bouguet): each point's displacement solved coarse to fine on a (2 win + 1)^2
    window by Newton steps on the image difference, sampling both pictures with cubic splines (bilinear
    sampling biases sub-pixel answers on hard-edged texture). Returns (new points, ok, error, min eigenvalue)."""
    pts = np.asarray(pts, dtype=np.float64)
    n = len(pts)
    if n == 0:
        return pts.copy(), np.zeros(0, bool), np.zeros(0), np.zeros(0)
    levels = len(prev_pyr)
    off = np.arange(-win, win + 1, dtype=np.float64)
    oy, ox = np.meshgrid(off, off, indexing="ij")
    d = np.zeros((n, 2)) if guess is None else (np.asarray(guess, dtype=np.float64) - pts) / 2 ** (levels - 1)
    ok = np.ones(n, bool)
    eig = np.zeros(n)
    err = np.zeros(n)
    area = (2 * win + 1) ** 2
    for level in reversed(range(levels)):
        img, nxt = prev_pyr[level], next_pyr[level]
        gx, gy = scharr(img)
        p = pts / 2 ** level
        xs = p[:, 0, None, None] + ox
        ys = p[:, 1, None, None] + oy
        ip = CubicSampler(img)(xs, ys)
        ixp = CubicSampler(gx)(xs, ys)
        iyp = CubicSampler(gy)(xs, ys)
        sample_next = CubicSampler(nxt)
        gxx, gyy, gxy = (ixp * ixp).sum((1, 2)), (iyp * iyp).sum((1, 2)), (ixp * iyp).sum((1, 2))
        det = gxx * gyy - gxy * gxy
        lam = 0.5 * ((gxx + gyy) - np.sqrt((gxx - gyy) ** 2 + 4 * gxy * gxy)) / area
        if level == 0:
            eig = lam
        solvable = det > 1e-12
        active = solvable.copy()
        for _ in range(iterations):
            jp = sample_next(xs + d[:, 0, None, None], ys + d[:, 1, None, None])
            e = ip - jp
            bx, by = (e * ixp).sum((1, 2)), (e * iyp).sum((1, 2))
            sdet = np.where(solvable, det, 1.0)
            dx = (gyy * bx - gxy * by) / sdet
            dy = (gxx * by - gxy * bx) / sdet
            step = np.where(active[:, None], np.stack([dx, dy], -1), 0.0)
            d += step
            active &= np.hypot(step[:, 0], step[:, 1]) > eps
            if not active.any():
                break
        ok &= solvable
        if level == 0:
            err = np.abs(e).mean((1, 2))
        else:
            d = d * 2
    new = pts + d
    h, w = prev_pyr[0].shape
    ok &= (new[:, 0] >= 0) & (new[:, 0] <= w - 1) & (new[:, 1] >= 0) & (new[:, 1] <= h - 1)
    return new, ok, err, eig


def track_pairs(img_a, img_b, pts, guess=None, levels=4, win=10, fb_limit=0.5, presmooth=1.0):
    if presmooth > 0:
        img_a, img_b = cc.gaussian(img_a, presmooth), cc.gaussian(img_b, presmooth)
    pa, pb = pyramid(img_a, levels), pyramid(img_b, levels)
    new, ok, err, eig = lk_points(pa, pb, pts, guess, win)
    back, ok2, _, _ = lk_points(pb, pa, new, pts, win)
    fb = np.hypot(*(back - pts).T)
    good = ok & ok2 & (fb < fb_limit)
    return new, good, fb, err, eig


# ---------------------------------------------------------------- robust fitting
def ransac(src, dst, model, threshold=1.5, max_iter=2000, confidence=0.999, seed=0):
    """RANSAC with an adaptive iteration count, then a least-squares refit on the inliers (twice)."""
    k = cc.PLANE_MODELS[model]
    n = len(src)
    if n < k:
        raise ValueError(f"{model} needs at least {k} matched points, found {n}")
    rng = np.random.default_rng(seed)
    best, best_count, it, limit = None, -1, 0, max_iter
    while it < limit:
        it += 1
        idx = rng.choice(n, k, replace=False)
        try:
            m = cc.estimate_plane_map(src[idx], dst[idx], model)
        except (ValueError, np.linalg.LinAlgError):
            continue
        if not np.all(np.isfinite(m)) or abs(np.linalg.det(m)) < 1e-10:
            continue
        inl = np.hypot(*(cc.apply_h(m, src) - dst).T) < threshold
        count = int(inl.sum())
        if count > best_count:
            best, best_count = inl, count
            frac = count / n
            if frac >= 1:
                break
            denom = math.log(max(1 - frac ** k, 1e-12))
            limit = min(max_iter, int(math.ceil(math.log(1 - confidence) / denom)) if denom < 0 else max_iter)
    if best is None or best_count < k:
        raise ValueError("no consistent model found among the matches")
    inl = best
    for _ in range(2):
        m = cc.estimate_plane_map(src[inl], dst[inl], model)
        inl = np.hypot(*(cc.apply_h(m, src) - dst).T) < threshold
        if inl.sum() < k:
            break
    m = cc.estimate_plane_map(src[inl], dst[inl], model)
    if abs(m[2, 2]) > 1e-12:
        m = m / m[2, 2]
    return m, inl, it


def misaligned_tiles(a, b_aligned, valid, tiles):
    """Normalised difference per tile after alignment; tiles far above the median are what the model misses."""
    h, w = a.shape
    rows = []
    for i in range(tiles):
        for j in range(tiles):
            ys, xs = slice(i * h // tiles, (i + 1) * h // tiles), slice(j * w // tiles, (j + 1) * w // tiles)
            v = valid[ys, xs]
            if v.mean() < 0.5:
                continue
            da, db = a[ys, xs][v], b_aligned[ys, xs][v]
            spread = max(float(da.std()), 1e-6)
            rows.append({"tile": [int(xs.start), int(ys.start), int(xs.stop - xs.start), int(ys.stop - ys.start)],
                         "rms_over_spread": round(float(np.sqrt(np.mean((da - db) ** 2))) / spread, 4)})
    if not rows:
        return rows, []
    med = float(np.median([r["rms_over_spread"] for r in rows]))
    bad = [r for r in rows if r["rms_over_spread"] > max(3 * med, 0.25)]
    return rows, bad


# ---------------------------------------------------------------- Fourier-Mellin rotation and scale
def _highpass_log_spectrum(img):
    h, w = img.shape
    win = np.outer(np.hanning(h), np.hanning(w))
    spec = np.fft.fftshift(np.abs(np.fft.fft2((img - img.mean()) * win)))
    fy = np.fft.fftshift(np.fft.fftfreq(h))[:, None]
    fx = np.fft.fftshift(np.fft.fftfreq(w))[None, :]
    x = np.cos(np.pi * fy) * np.cos(np.pi * fx)
    return np.log1p(spec) * (1 - x) * (2 - x)          # Reddy and Chatterji's emphasis of high frequencies


def log_polar(spec, n_angle=360, n_radius=128, fmin=0.02, fmax=0.45):
    """Resample a centred spectrum on log radius (cycles per pixel, fmin..fmax) by angle (0..180 degrees).
    Radius is measured in cycles per pixel on both axes; FFT bins are 1/h and 1/w apart, so sampling in bin
    units would stretch rotations on a non-square frame."""
    h, w = spec.shape
    cy, cx = h // 2, w // 2
    base = math.log(fmax / fmin) / (n_radius - 1)
    rr = fmin * np.exp(np.arange(n_radius) * base)
    th = np.arange(n_angle) * np.pi / n_angle
    ys = cy + rr[None, :] * np.sin(th[:, None]) * h
    xs = cx + rr[None, :] * np.cos(th[:, None]) * w
    return cc.sample(spec, xs, ys, order=1, boundary="edge"), base


def about_centre(theta_deg, scale, centre):
    a = math.radians(theta_deg)
    cx, cy = centre
    r = np.array([[scale * math.cos(a), -scale * math.sin(a), 0], [scale * math.sin(a), scale * math.cos(a), 0], [0, 0, 1.0]])
    return np.array([[1, 0, cx], [0, 1, cy], [0, 0, 1.0]]) @ r @ np.array([[1, 0, -cx], [0, 1, -cy], [0, 0, 1.0]])


def fourier_mellin(a, b):
    """Rotation (degrees, clockwise on screen) and scale of b relative to a, then translation; returns (M, peak)."""
    n_angle = 360
    la, base = log_polar(_highpass_log_spectrum(a), n_angle)
    lb, _ = log_polar(_highpass_log_spectrum(b), n_angle)
    d_logr, d_angle, _ = cc.phase_correlate(la, lb, window=False, refine=False)
    theta = d_angle * 180.0 / n_angle
    scale = math.exp(-d_logr * base)
    h, w = a.shape
    centre = ((w - 1) / 2.0, (h - 1) / 2.0)
    best = None
    for t in (theta, theta + 180.0):
        s_mat = about_centre(t, scale, centre)
        b_back = cc.warp_matrix(b, np.linalg.inv(s_mat), (w, h), order=1, boundary="edge")
        dx, dy, peak = cc.phase_correlate(a, b_back)
        m = s_mat @ np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1.0]])
        if best is None or peak > best[1]:
            best = (m, peak, t)
    return best[0], best[1], {"rotation_deg": round(((best[2] + 180) % 360) - 180, 4), "scale": round(scale, 6)}


def refine_by_corners(a, b, m, model, threshold=1.0, max_corners=400, levels=3, win=8):
    """Track corners of a into b pulled back by m; fit the small remaining map d; return m @ d and the stats."""
    h, w = a.shape
    b_back = cc.warp_matrix(b, np.linalg.inv(m), (w, h), order=1, boundary="edge")
    pts = good_features(a, max_corners, 0.01, 7)
    if len(pts) < cc.PLANE_MODELS[model] + 2:
        return m, {"refined": False, "reason": "too few corners"}
    new, good, fb, _, _ = track_pairs(a, b_back, pts, None, levels, win)
    if good.sum() < cc.PLANE_MODELS[model] + 2:
        return m, {"refined": False, "reason": "too few points survived tracking"}
    d, inl, _ = ransac(pts[good], new[good], model, threshold)
    return m @ d, {"refined": True, "points": int(good.sum()), "inliers": int(inl.sum())}


# ---------------------------------------------------------------- dense flow
def dense_flow(i0, i1, levels=4, win=7, iterations=5, reg=1e-4, presmooth=1.0):
    """Flow f with i1(x + f(x)) ~ i0(x), coarse to fine. Each iteration warps i1 by the current flow (cubic), solves
    the 2x2 Lucas-Kanade system per pixel over a Gaussian window (radius ~ win), adds the update, and takes a 3x3
    median of the flow to reject outliers. Both pictures are blurred slightly first: on hard-edged texture,
    bilinear warping without it pulls the iteration to a biased answer (0.3 px on a 1 px shift in the
    self-test picture, against 0.013 px with it)."""
    from scipy.ndimage import median_filter
    if presmooth > 0:
        i0, i1 = cc.gaussian(i0, presmooth), cc.gaussian(i1, presmooth)
    p0, p1 = pyramid(i0, levels), pyramid(i1, levels)
    flow = np.zeros(p0[-1].shape + (2,))
    sigma = max(win / 2.0, 1.0)
    for level in reversed(range(len(p0))):
        a, b = p0[level], p1[level]
        h, w = a.shape
        if flow.shape[:2] != (h, w):
            flow = np.stack([cc.resize(flow[..., c], (w, h), "bilinear") for c in range(2)], -1) * 2.0
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
        ga_y, ga_x = np.gradient(a)
        for _ in range(iterations):
            bw = cc.sample(b, xx + flow[..., 0], yy + flow[..., 1], order=3, boundary="edge")
            gb_y, gb_x = np.gradient(bw)
            gx, gy = 0.5 * (ga_x + gb_x), 0.5 * (ga_y + gb_y)
            it = bw - a
            sxx, syy, sxy = cc.gaussian(gx * gx, sigma), cc.gaussian(gy * gy, sigma), cc.gaussian(gx * gy, sigma)
            sxt, syt = cc.gaussian(gx * it, sigma), cc.gaussian(gy * it, sigma)
            r = reg * max(float(sxx.mean() + syy.mean()), 1e-12)
            det = (sxx + r) * (syy + r) - sxy * sxy
            du = -((syy + r) * sxt - sxy * syt) / det
            dv = -((sxx + r) * syt - sxy * sxt) / det
            flow = flow + np.stack([du, dv], -1)
            flow = np.stack([median_filter(flow[..., c], size=3, mode="nearest") for c in range(2)], -1)
    ga_y, ga_x = np.gradient(p0[0])
    sxx, syy, sxy = cc.gaussian(ga_x ** 2, sigma), cc.gaussian(ga_y ** 2, sigma), cc.gaussian(ga_x * ga_y, sigma)
    confidence = 0.5 * ((sxx + syy) - np.sqrt((sxx - syy) ** 2 + 4 * sxy * sxy))
    return flow, confidence


def flow_consistency(fwd, bwd):
    h, w = fwd.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    bx = cc.sample(bwd[..., 0], xx + fwd[..., 0], yy + fwd[..., 1], order=1, boundary="edge")
    by = cc.sample(bwd[..., 1], xx + fwd[..., 0], yy + fwd[..., 1], order=1, boundary="edge")
    err = np.hypot(fwd[..., 0] + bx, fwd[..., 1] + by)
    limit = np.maximum(0.5, 0.05 * np.hypot(fwd[..., 0], fwd[..., 1]))
    return err, err > limit


def flow_colour(flow, max_mag=None):
    """Hue = direction, saturation = speed (normalised to max_mag), value 1: the usual flow colour wheel."""
    mag = np.hypot(flow[..., 0], flow[..., 1])
    peak = max_mag or max(float(np.percentile(mag, 99)), 1e-6)
    hue = (np.arctan2(flow[..., 1], flow[..., 0]) / (2 * np.pi)) % 1.0
    sat = np.clip(mag / peak, 0, 1)
    i = np.floor(hue * 6).astype(int) % 6
    f = hue * 6 - np.floor(hue * 6)
    p, q, t = 1 - sat, 1 - sat * f, 1 - sat * (1 - f)
    v = np.ones_like(sat)
    table = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]
    out = np.zeros(flow.shape[:2] + (3,))
    for k, (r, g, b) in enumerate(table):
        sel = i == k
        out[sel] = np.stack([r[sel], g[sel], b[sel]], -1)
    return out, peak


# ---------------------------------------------------------------- shared outputs
def write_matrix(path, m, extra, force, sources):
    body = {"matrix": np.asarray(m).tolist(), "maps": "frame A pixel coordinates to frame B",
            "convention": "pixel centres at integers, x right, y down"}
    body.update(extra)
    write_text(path, json.dumps(body, indent=2) + "\n", force, sources)


def write_alignment(args, a_grey, b_array, m, sources):
    """B pulled back into A's geometry (B(M x)) and an amplified difference picture against A."""
    h, w = a_grey.shape
    out = {}
    if args.aligned or args.diff:
        aligned = cc.warp_matrix(b_array, np.linalg.inv(m), (w, h), order=1, boundary="transparent")
        valid = cc.warp_matrix(np.ones((b_array.shape[0], b_array.shape[1])), np.linalg.inv(m), (w, h), order=1,
                               boundary="transparent") > 0.999
        if args.aligned:
            write_image(args.aligned, np.clip(aligned, 0, 1), bits=16, force=args.force, sources=sources)
            out["aligned"] = str(args.aligned)
        if args.diff:
            diff = np.abs(cc.to_grey(aligned) - a_grey) * 4 * valid
            write_image(args.diff, np.clip(diff, 0, 1)[..., None], force=args.force, sources=sources)
            out["diff"] = str(args.diff)
            out["diff_scale"] = "absolute luminance difference x4, zero where B has no pixels"
    return out


# ---------------------------------------------------------------- commands
def cmd_estimate(args):
    a, _, ai = load_grey(args.a)
    b, b_arr, bi = load_grey(args.b)
    if a.shape != b.shape:
        raise ValueError("frames A and B must be the same size")
    work_a, work_b, origin = a, b, (0, 0)
    if args.region:
        x, y, w, h = [int(round(v)) for v in parse_region(args.region, a.shape)]
        work_a, work_b, origin = a[y:y + h, x:x + w], b[y:y + h, x:x + w], (x, y)
    findings = []
    if args.model == "translation":
        dx, dy, peak = cc.phase_correlate(work_a, work_b)
        m = np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1.0]])
        detail = {"dx": round(dx, 4), "dy": round(dy, 4)}
    elif args.model == "similarity":
        m_local, peak, detail = fourier_mellin(work_a, work_b)
        ox, oy = origin
        m = np.array([[1, 0, ox], [0, 1, oy], [0, 0, 1.0]]) @ m_local @ np.array([[1, 0, -ox], [0, 1, -oy], [0, 0, 1.0]])
    else:
        raise ValueError("estimate model must be translation or similarity (use register for affine or homography)")
    refine = {"refined": False}
    # Phase correlation already ends in a dense Gauss-Newton refinement of the shift; corner refinement only
    # helps the similarity model, whose log-polar estimate is coarse (the oracle measured it making pure
    # translations worse).
    if args.model == "similarity" and not args.no_refine:
        try:
            m, refine = refine_by_corners(a, b, m, args.model)
        except ValueError as exc:
            refine = {"refined": False, "reason": str(exc)}
    if peak < 0.05:
        findings.append(finding("WARN", "weak-peak", "the correlation peak is low: the frames differ by more than this "
                                "model (parallax, large change, little shared texture); try register or a region", peak=round(peak, 4)))
    if args.model == "similarity":
        sc = math.sqrt(abs(np.linalg.det(m[:2, :2])))
        detail.update(final_rotation_deg=round(math.degrees(math.atan2(m[1, 0], m[0, 0])), 4), final_scale=round(sc, 6))
    report = {"tool": TOOL, "operation": "estimate", "model": args.model, "a": ai, "b": bi, "matrix": m.tolist(),
              "peak": round(float(peak), 4), "detail": detail, "refinement": refine}
    if args.matrix_out:
        write_matrix(args.matrix_out, m, {"model": args.model, "peak": round(float(peak), 4)}, args.force, [args.a, args.b])
        report["matrix_out"] = str(args.matrix_out)
    report.update(write_alignment(args, a, b_arr, m, [args.a, args.b]))
    report.update(findings=findings, status=overall(findings))
    return report


def cmd_register(args):
    a, _, ai = load_grey(args.a)
    b, b_arr, bi = load_grey(args.b)
    if a.shape != b.shape:
        raise ValueError("frames A and B must be the same size")
    findings = []
    if args.coarse == "translation":
        dx, dy, peak = cc.phase_correlate(a, b)
        coarse = np.array([[1, 0, dx], [0, 1, dy], [0, 0, 1.0]])
    elif args.coarse == "similarity":
        coarse, peak, _ = fourier_mellin(a, b)
    else:
        coarse, peak = np.eye(3), None
    mask = None
    if args.region:
        x, y, w, h = parse_region(args.region, a.shape)
        mask = np.zeros(a.shape, bool)
        mask[int(y):int(y + h), int(x):int(x + w)] = True
    pts = good_features(a, int(args.max_corners), finite(args.quality, "quality", 1e-6, 1), finite(args.min_distance, "min distance", 1), mask)
    if len(pts) < cc.PLANE_MODELS[args.model]:
        raise ValueError("too few corners to register; the frame (or region) has little texture")
    new, good, fb, _, eig = track_pairs(a, b, pts, cc.apply_h(coarse, pts), int(args.levels), int(args.window))
    m, inl, iterations = ransac(pts[good], new[good], args.model, finite(args.threshold, "threshold", 0.05))
    res = np.hypot(*(cc.apply_h(m, pts[good][inl]) - new[good][inl]).T)
    h_, w_ = a.shape
    aligned_grey = cc.warp_matrix(b, np.linalg.inv(m), (w_, h_), order=1, boundary="transparent")
    valid = cc.warp_matrix(np.ones_like(b), np.linalg.inv(m), (w_, h_), order=1, boundary="transparent") > 0.999
    tiles, bad = misaligned_tiles(a, aligned_grey, valid, int(args.tiles))
    ratio = float(inl.sum()) / max(int(good.sum()), 1)
    if ratio < 0.5:
        findings.append(finding("WARN", "few-inliers", "under half the tracked points agree with one plane map: the scene "
                                "has parallax or large moving subjects; register a region, or use flow", inlier_ratio=round(ratio, 3)))
    if bad:
        findings.append(finding("WARN", "misaligned-regions", "some tiles stay misaligned after the fit: parallax, a moving "
                                "subject or a surface the model cannot describe. Inspect them; do not trust the comp there",
                                tiles=[t["tile"] for t in bad]))
    if args.model == "homography" and int(inl.sum()) < 12:
        findings.append(finding("WARN", "thin-support", "a homography from under a dozen inliers is fragile; check the corners"))
    report = {"tool": TOOL, "operation": "register", "model": args.model, "a": ai, "b": bi, "matrix": m.tolist(),
              "coarse": args.coarse, "coarse_peak": None if peak is None else round(float(peak), 4),
              "corners": int(len(pts)), "tracked": int(good.sum()), "inliers": int(inl.sum()),
              "inlier_ratio": round(ratio, 4), "ransac_iterations": iterations,
              "residual_rms_px": round(float(np.sqrt(np.mean(res ** 2))), 5) if len(res) else None,
              "residual_max_px": round(float(res.max()), 5) if len(res) else None,
              "forward_backward_median_px": round(float(np.median(fb)), 5),
              "tiles": tiles, "misaligned_tiles": bad}
    if args.matrix_out:
        write_matrix(args.matrix_out, m, {"model": args.model, "inliers": int(inl.sum())}, args.force, [args.a, args.b])
        report["matrix_out"] = str(args.matrix_out)
    if args.points_out:
        write_text(args.points_out, json.dumps({"src": pts[good][inl].tolist(), "dst": new[good][inl].tolist()}) + "\n",
                   args.force, [args.a, args.b])
        report["points_out"] = str(args.points_out)
    report.update(write_alignment(args, a, b_arr, m, [args.a, args.b]))
    report.update(findings=findings, status=overall(findings))
    return report


def cmd_flow(args):
    a, a_arr, ai = load_grey(args.a)
    b, b_arr, bi = load_grey(args.b)
    if a.shape != b.shape:
        raise ValueError("frames A and B must be the same size")
    lv, win, it = int(args.levels), int(args.window), int(args.iterations)
    fwd, conf = dense_flow(a, b, lv, win, it)
    bwd, _ = dense_flow(b, a, lv, win, it)
    err, inconsistent = flow_consistency(fwd, bwd)
    weak = conf < finite(args.texture, "texture", 0) * max(float(np.percentile(conf, 90)), 1e-12)
    findings = []
    sources = [args.a, args.b]
    if Path(args.out).suffix.lower() != ".npy":
        raise ValueError("--out must be .npy (flow in pixels, channels dx, dy)")
    from _comp_io import write_bytes
    import io
    buffer = io.BytesIO()
    np.save(buffer, fwd.astype(np.float32), allow_pickle=False)
    write_bytes(args.out, buffer.getvalue(), args.force, sources)
    report = {"tool": TOOL, "operation": "flow", "a": ai, "b": bi, "output": str(args.out),
              "convention": "B(x + flow(x)) matches A(x): a point at x in A moves to x + flow in B",
              "magnitude_px": {"median": round(float(np.median(np.hypot(*fwd.transpose(2, 0, 1)))), 4),
                               "p99": round(float(np.percentile(np.hypot(*fwd.transpose(2, 0, 1)), 99)), 4)},
              "inconsistent_fraction": round(float(inconsistent.mean()), 5),
              "weak_texture_fraction": round(float(weak.mean()), 5),
              "forward_backward_median_px": round(float(np.median(err)), 5)}
    if args.colour:
        colour, peak = flow_colour(fwd)
        write_image(args.colour, colour, force=args.force, sources=sources)
        report["colour"] = {"path": str(args.colour), "saturation_full_at_px": round(peak, 4)}
    if args.mask:
        bad = (inconsistent | weak).astype(np.float64)
        write_image(args.mask, bad[..., None], force=args.force, sources=sources)
        report["mask"] = {"path": str(args.mask), "white": "inconsistent forward/backward (occlusion) or weak texture"}
    if args.warped:
        h, w = a.shape
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
        pulled = cc.sample(b_arr, xx + fwd[..., 0], yy + fwd[..., 1], order=1, boundary="edge")
        write_image(args.warped, np.clip(pulled, 0, 1), bits=16, force=args.force, sources=sources)
        report["warped"] = str(args.warped)
    if report["inconsistent_fraction"] > 0.15:
        findings.append(finding("WARN", "occlusion-heavy", "over 15 percent of pixels fail the forward-backward check: "
                                "occlusion, motion blur or motion larger than the pyramid handles; mask those pixels "
                                "before using the flow"))
    if report["weak_texture_fraction"] > 0.3:
        findings.append(finding("WARN", "flat-areas", "large flat areas carry no motion information; the flow there is "
                                "filled in by smoothing, not measured"))
    findings.append(finding("PASS", "apparent-motion", "optical flow is apparent image motion; it is not the 3D motion of "
                            "objects and fails at transparency, reflections and changing light"))
    report.update(findings=findings, status=overall(findings))
    return report


def region_corners(x, y, w, h):
    return np.array([[x - 0.5, y - 0.5], [x + w - 0.5, y - 0.5], [x + w - 0.5, y + h - 0.5], [x - 0.5, y + h - 0.5]])


def ncc(p, q):
    p, q = p - p.mean(), q - q.mean()
    den = math.sqrt(float((p * p).sum() * (q * q).sum()))
    return float((p * q).sum() / den) if den > 1e-12 else 0.0


def draw_overlay(array, quad, points, path, force, sources):
    from PIL import Image, ImageDraw
    colour, _ = cc.split_alpha(array)
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, -1)
    image = Image.fromarray(np.round(np.clip(colour, 0, 1) * 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    q = [tuple(float(v) + 0.5 for v in pt) for pt in quad]
    draw.line(q + [q[0]], fill=(255, 210, 0), width=2)
    for x, y in points:
        draw.rectangle([x - 1, y - 1, x + 2, y + 2], outline=(0, 255, 120))
    import io
    from _comp_io import write_bytes
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    write_bytes(path, buffer.getvalue(), force, sources)


def cmd_track(args):
    from _schema_check import require_valid
    paths = list_frames(args.frames, args.pattern)
    ref_index = int(args.reference_index)
    if not 0 <= ref_index < len(paths):
        raise ValueError("--reference-index is outside the frame folder")
    ref, ref_arr, _ = load_grey(paths[ref_index])
    h, w = ref.shape
    x, y, rw, rh = parse_region(args.region, ref.shape)
    mask = np.zeros(ref.shape, bool)
    mask[int(y):int(y + rh), int(x):int(x + rw)] = True
    pts_ref = good_features(ref, int(args.max_corners), 0.01, finite(args.min_distance, "min distance", 1), mask)
    need = cc.PLANE_MODELS[args.model] + 2
    if len(pts_ref) < need:
        raise ValueError(f"the region holds {len(pts_ref)} trackable corners; {args.model} needs at least {need}. "
                         "Enlarge the region or track a more textured surface")
    corners = region_corners(x, y, rw, rh)
    gy, gx = np.mgrid[int(y):int(y + rh), int(x):int(x + rw)].astype(np.float64)
    ref_patch = ref[int(y):int(y + rh), int(x):int(x + rw)]
    holds = list_frames(args.holdout_dir, args.pattern) if args.holdout_dir else None
    out_dir = Path(args.out).resolve().parent
    results = {ref_index: {"frame": ref_index, "matrix": np.eye(3).tolist(), "status": "reference", "score": 1.0,
                           "residual_px": 0.0, "inliers": int(len(pts_ref))}}
    findings = []
    for direction in (1, -1):
        prev = np.eye(3)
        lost_run = 0
        f = ref_index + direction
        while 0 <= f < len(paths):
            img, arr, _ = load_grey(paths[f])
            if img.shape != ref.shape:
                raise ValueError(f"{paths[f].name} is not the reference frame's size")
            # The reference as it should look in this frame, then the small remaining motion by Lucas-Kanade.
            predicted = cc.warp_matrix(ref, prev, (w, h), order=1, boundary="edge")
            q = cc.apply_h(prev, pts_ref)
            new, good, fb, _, _ = track_pairs(predicted, img, q, None, int(args.levels), int(args.window),
                                              finite(args.fb_limit, "fb limit", 0.05))
            row = {"frame": f}
            m = prev
            status = "lost"
            if good.sum() >= need:
                try:
                    d, inl, _ = ransac(q[good], new[good], args.model, finite(args.threshold, "threshold", 0.05))
                    m = d @ prev
                    m = m / m[2, 2]
                    res = np.hypot(*(cc.apply_h(d, q[good][inl]) - new[good][inl]).T)
                    sx, sy = cc.apply_h(m, np.c_[gx.ravel(), gy.ravel()]).T
                    back = cc.sample(img, sx.reshape(gx.shape), sy.reshape(gx.shape), order=1, boundary="edge")
                    score = ncc(ref_patch, back)
                    row.update(residual_px=round(float(np.sqrt(np.mean(res ** 2))), 5), score=round(score, 5),
                               inliers=int(inl.sum()))
                    frac = inl.sum() / len(pts_ref)
                    status = "tracked" if score >= float(args.weak_score) and frac >= 0.3 else "weak"
                    if score < float(args.lost_score):
                        status, m = "lost", prev
                except ValueError:
                    status = "lost"
            if status == "lost":
                row.update(residual_px=None, score=row.get("score"), inliers=0)
                lost_run += 1
            else:
                lost_run = 0
                prev = m
            row.update(matrix=m.tolist(), status=status, path=str(Path(paths[f]).resolve().relative_to(out_dir))
                       if Path(paths[f]).resolve().is_relative_to(out_dir) else str(Path(paths[f]).resolve()))
            results[f] = row
            if lost_run >= int(args.max_lost):
                findings.append(finding("WARN", "track-abandoned", f"{lost_run} frames in a row were lost; the rest of the "
                                        "shot in this direction is not tracked", from_frame=f))
                break
            f += direction
    frames = []
    for i in range(len(paths)):
        row = results.get(i)
        if row is None:
            continue
        row.setdefault("path", str(Path(paths[i]).resolve().relative_to(out_dir)) if Path(paths[i]).resolve().is_relative_to(out_dir)
                       else str(Path(paths[i]).resolve()))
        if holds:
            hp = Path(holds[i]).resolve()
            row["holdout"] = str(hp.relative_to(out_dir)) if hp.is_relative_to(out_dir) else str(hp)
        frames.append(row)
    track = {"model": args.model, "reference_frame": ref_index, "image_size": [w, h], "region": [x, y, rw, rh],
             "source": str(Path(args.frames).resolve()), "frames": frames}
    require_valid(track, "tracking-and-matte-handoff.schema.json")
    write_text(args.out, json.dumps(track, indent=1) + "\n", args.force, paths)
    if args.overlay_dir:
        for row in frames:
            arr, _ = read_image(paths[row["frame"]])
            quad = cc.apply_h(np.asarray(row["matrix"]), corners)
            draw_overlay(arr, quad, cc.apply_h(np.asarray(row["matrix"]), pts_ref),
                         Path(args.overlay_dir) / f"overlay_{row['frame']:04d}.png", args.force, paths)
    counts = {s: sum(1 for r in frames if r["status"] == s) for s in ("reference", "tracked", "weak", "lost")}
    if counts["weak"] or counts["lost"]:
        findings.append(finding("WARN", "weak-or-lost-frames", "some frames matched poorly or not at all: look at the "
                                "overlays there (occlusion, blur, light change) and fix or key them by hand",
                                weak=[r["frame"] for r in frames if r["status"] == "weak"][:50],
                                lost=[r["frame"] for r in frames if r["status"] == "lost"][:50]))
    findings.append(finding("PASS", "watch-the-overlay", "a low residual is not a good track: play the overlay frames at "
                            "speed and look for slip against the plate, especially at the ends and fastest moves"))
    return {"tool": TOOL, "operation": "track", "frames": len(frames), "corners": int(len(pts_ref)), "model": args.model,
            "status_counts": counts, "output": str(args.out), "overlay_dir": args.overlay_dir,
            "score_min": min((r["score"] for r in frames if r.get("score") is not None), default=None),
            "findings": findings, "status": overall(findings)}


def moving_average_matrices(ms, window):
    k = max(1, int(window)) // 2
    out = []
    for i in range(len(ms)):
        sel = ms[max(0, i - k):i + k + 1]
        avg = np.mean([m / m[2, 2] for m in sel], axis=0)
        out.append(avg / avg[2, 2])
    return out


def cmd_stabilise(args):
    from _schema_check import require_valid
    track = load_json(args.track)
    require_valid(track, "tracking-and-matte-handoff.schema.json")
    paths = list_frames(args.frames, args.pattern)
    rows = sorted(track["frames"], key=lambda r: r["frame"])
    if len(rows) != len(paths):
        raise ValueError(f"the track has {len(rows)} frames and the folder {len(paths)}")
    ms = [np.asarray(r["matrix"], dtype=np.float64) for r in rows]
    targets = moving_average_matrices(ms, args.window) if args.mode == "smooth" else [np.eye(3)] * len(ms)
    w, h = track["image_size"]
    corners = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float64)
    report_rows, findings = [], []
    worst_cover = 1.0
    for path, row, m, t in zip(paths, rows, ms, targets):
        arr, _ = read_image(path)
        correction = t @ np.linalg.inv(m)                 # where this frame's content should sit
        order = {"bilinear": 1, "cubic": 3}[args.filter]
        out = cc.warp_matrix(arr, correction, (w, h), order=order, boundary="transparent")
        cover = cc.warp_matrix(np.ones((h, w)), correction, (w, h), order=1, boundary="transparent")
        worst_cover = min(worst_cover, float((cover > 0.999).mean()))
        target = Path(args.out_dir) / f"{args.prefix}{row['frame']:04d}.png"
        alpha = np.clip(cover, 0, 1)
        colour, a0 = cc.split_alpha(out)
        a_out = alpha if a0 is None else np.clip(a0, 0, 1)
        safe = np.maximum(alpha, 1e-6)[..., None]
        write_image(target, np.concatenate([np.clip(colour / safe, 0, 1), a_out[..., None]], -1), force=args.force,
                    sources=[path, args.track])
        shift = float(np.max(np.hypot(*(cc.apply_h(correction, corners) - corners).T)))
        report_rows.append({"frame": row["frame"], "output": str(target), "correction_px": round(shift, 3),
                            "status": row.get("status")})
    if worst_cover < 0.98:
        findings.append(finding("WARN", "uncovered-border", "the correction uncovers the frame edge; crop or scale up by "
                                "the reported factor, or fill the border", worst_coverage=round(worst_cover, 4),
                                suggested_scale=round(1 / max(math.sqrt(worst_cover), 1e-6), 4)))
    if any(r.get("status") in ("weak", "lost") for r in rows):
        findings.append(finding("WARN", "weak-track", "weak or lost track frames will jump in the stabilised result"))
    return {"tool": TOOL, "operation": "stabilise", "mode": args.mode, "window": int(args.window), "frames": report_rows,
            "max_correction_px": max(r["correction_px"] for r in report_rows), "findings": findings, "status": overall(findings)}


def cmd_residuals(args):
    findings = []
    if args.track:
        track = load_json(args.track)
        from _schema_check import require_valid
        require_valid(track, "tracking-and-matte-handoff.schema.json")
        rows = sorted(track["frames"], key=lambda r: r["frame"])
        res = [r.get("residual_px") for r in rows]
        vals = [v for v in res if v is not None]
        x, y, w, h = track.get("region", [0, 0] + list(track["image_size"]))
        corners = region_corners(x, y, w, h)
        traj = np.array([cc.apply_h(np.asarray(r["matrix"]), corners) for r in rows])
        jumps = []
        if len(traj) >= 3:
            accel = np.linalg.norm(traj[2:] - 2 * traj[1:-1] + traj[:-2], axis=-1).max(axis=-1)
            med = float(np.median(accel))
            for i, a in enumerate(accel):
                if a > max(4 * med, 1.0):
                    jumps.append({"frame": rows[i + 1]["frame"], "corner_acceleration_px": round(float(a), 3)})
        limit = args.max_residual
        over = [r["frame"] for r in rows if r.get("residual_px") is not None and limit is not None and r["residual_px"] > limit]
        if over:
            findings.append(finding("FAIL", "residual-over-limit", "frames whose residual exceeds the stated limit",
                                    frames=over[:100], limit=limit))
        if jumps:
            findings.append(finding("WARN", "pops", "the tracked corners jump on these frames (a sudden acceleration far "
                                    "above the shot's median): look for a slip or a wrong match", frames=jumps[:50]))
        weak = [r["frame"] for r in rows if r.get("status") in ("weak", "lost")]
        if weak:
            findings.append(finding("WARN", "weak-frames", "weak or lost frames", frames=weak[:100]))
        findings.append(finding("PASS", "residual-is-not-integration", "residuals measure the fit to the tracked texture; "
                                "a convincing insert still needs witness geometry and playback against the plate"))
        return {"tool": TOOL, "operation": "residuals", "source": "track", "frames": len(rows),
                "residual_mean_px": round(float(np.mean(vals)), 5) if vals else None,
                "residual_median_px": round(float(np.median(vals)), 5) if vals else None,
                "residual_max_px": round(float(np.max(vals)), 5) if vals else None,
                "score_min": min((r.get("score") for r in rows if r.get("score") is not None), default=None),
                "jumps": jumps, "findings": findings, "status": overall(findings)}
    spec = load_json(args.input)
    vals = [finite(v, "residuals") for v in spec.get("residuals", [])]
    if not vals:
        raise ValueError("residuals required")
    limit = finite(spec.get("max_residual") if args.max_residual is None else args.max_residual, "max_residual")
    out = [i for i, v in enumerate(vals) if v > limit]
    med = float(np.median(vals))
    mad = float(np.median(np.abs(np.array(vals) - med))) * 1.4826
    robust = [i for i, v in enumerate(vals) if mad > 0 and v > med + 4 * mad]
    if out:
        findings.append(finding("FAIL", "residual-over-limit", "residuals above the stated limit", indices=out, limit=limit))
    if robust:
        findings.append(finding("WARN", "robust-outliers", "residuals far above the series' own spread (median + 4 MAD)",
                                indices=robust))
    return {"tool": TOOL, "operation": "residuals", "source": "authored list", "mean": float(np.mean(vals)),
            "median": med, "max": max(vals), "outlier_indices": out, "threshold": limit, "robust_outliers": robust,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def _texture(h, w, seed, sigma=1.6):
    rng = np.random.default_rng(seed)
    t = cc.gaussian(rng.random((h, w)), sigma)
    t = (t - t.min()) / (t.max() - t.min())
    yy, xx = np.mgrid[0:h, 0:w]
    t = 0.7 * t + 0.3 * (((xx // 13) + (yy // 11)) % 2)
    return t


def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    ns = argparse.Namespace
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        big = _texture(260, 320, 1)
        a = big[30:230, 40:280]
        write_image(tmp / "a.png", a[..., None], bits=16)
        # 1. Translation by phase correlation.
        b = cc.shift_image(big, 3.4, -2.2, order=3, boundary="edge")[30:230, 40:280]
        write_image(tmp / "b.png", b[..., None], bits=16)
        base = dict(region=None, no_refine=False, matrix_out=None, aligned=None, diff=None, force=False)
        e = cmd_estimate(ns(a=tmp / "a.png", b=tmp / "b.png", model="translation", **base))
        m = np.asarray(e["matrix"])
        assert abs(m[0, 2] - 3.4) < 0.05 and abs(m[1, 2] + 2.2) < 0.05, m
        results["estimate_translation_px"] = [round(m[0, 2], 4), round(m[1, 2], 4)]
        # 2. Rotation and scale by Fourier-Mellin, refined on corners.
        truth = about_centre(9.0, 1.12, (119.5, 99.5)) @ np.array([[1, 0, 4.0], [0, 1, -3.0], [0, 0, 1.0]])
        bs = cc.warp_matrix(a, truth, (240, 200), order=3, boundary="edge")
        write_image(tmp / "bs.png", np.clip(bs, 0, 1)[..., None], bits=16)
        s = cmd_estimate(ns(a=tmp / "a.png", b=tmp / "bs.png", model="similarity",
                            **dict(base, matrix_out=tmp / "m.json", aligned=tmp / "al.png", diff=tmp / "d.png")))
        ms = np.asarray(s["matrix"])
        grid = np.array([[40, 40], [200, 40], [200, 160], [40, 160]], dtype=np.float64)
        err = float(np.max(np.hypot(*(cc.apply_h(ms, grid) - cc.apply_h(truth, grid)).T)))
        assert abs(s["detail"]["rotation_deg"] - 9.0) < 0.5 and abs(s["detail"]["scale"] - 1.12) < 0.01, s["detail"]
        assert err < 0.2, err
        results["estimate_similarity"] = {"coarse_rotation": s["detail"]["rotation_deg"], "coarse_scale": s["detail"]["scale"],
                                          "refined_corner_error_px": round(err, 4)}
        # 3. Robust homography with a moving object as outliers; the misaligned tile is found.
        hom = np.array([[1.03, 0.04, 5.0], [-0.02, 0.98, 3.0], [0.0003, -0.0002, 1.0]])
        bh = cc.warp_matrix(a, hom, (240, 200), order=3, boundary="edge")
        bh[120:180, 150:220] = cc.shift_image(bh, 9, 6, order=1, boundary="edge")[120:180, 150:220]
        write_image(tmp / "bh.png", np.clip(bh, 0, 1)[..., None], bits=16)
        rb = dict(model="homography", threshold=1.0, coarse="translation", region=None, max_corners=500, quality=0.01,
                  min_distance=7.0, levels=4, window=10, tiles=5, matrix_out=None, points_out=None, aligned=None,
                  diff=None, force=False)
        r = cmd_register(ns(a=tmp / "a.png", b=tmp / "bh.png", **rb))
        mr = np.asarray(r["matrix"])
        herr = float(np.max(np.hypot(*(cc.apply_h(mr, grid) - cc.apply_h(hom, grid)).T)))
        assert herr < 0.25 and r["inliers"] < r["tracked"] and r["misaligned_tiles"], (herr, r["inliers"], r["misaligned_tiles"])
        results["register_homography"] = {"corner_error_px": round(herr, 4), "inlier_ratio": r["inlier_ratio"],
                                          "misaligned_tiles": len(r["misaligned_tiles"])}
        # 4. Dense flow on a smooth field; an occluding square is flagged by the consistency check.
        yy, xx = np.mgrid[0:200, 0:240].astype(np.float64)
        fx = 2.5 * np.sin(xx / 40.0) + 1.0
        fy = 1.5 * np.cos(yy / 35.0)
        bf = cc.sample(a, xx - fx, yy - fy, order=3, boundary="edge")      # forward flow (fx, fy) approximately
        write_image(tmp / "bf.png", np.clip(bf, 0, 1)[..., None], bits=16)
        fl = cmd_flow(ns(a=tmp / "a.png", b=tmp / "bf.png", out=tmp / "flow.npy", colour=tmp / "fc.png", mask=None,
                         warped=None, levels=4, window=7, iterations=5, texture=0.02, force=False))
        flow = np.load(tmp / "flow.npy")
        # Truth for the convention B(x + f) = A(x): solve x + f(x) = y with B(y) = A(y - g(y)), g = (fx, fy) at y.
        tx, ty = np.zeros_like(xx), np.zeros_like(yy)
        for _ in range(20):
            px, py = xx + tx, yy + ty
            tx = 2.5 * np.sin(px / 40.0) + 1.0
            ty = 1.5 * np.cos(py / 35.0)
        inner = (slice(12, -12), slice(12, -12))
        epe = float(np.mean(np.hypot(flow[..., 0] - tx, flow[..., 1] - ty)[inner]))
        assert epe < 0.25, epe
        results["flow_endpoint_error_px"] = round(epe, 4)
        occ = cc.shift_image(a, 3.0, 1.5, order=3, boundary="edge")
        occ[70:130, 90:150] = a[70:130, 90:150]              # a square that stays still while the world moves
        write_image(tmp / "bo.png", np.clip(occ, 0, 1)[..., None], bits=16)
        fo = cmd_flow(ns(a=tmp / "a.png", b=tmp / "bo.png", out=tmp / "flow2.npy", colour=None, mask=tmp / "bad.png",
                         warped=tmp / "pull.png", levels=3, window=5, iterations=5, texture=0.02, force=False))
        bad, _ = read_image(tmp / "bad.png")
        square = np.zeros(a.shape, bool)
        square[70:130, 90:150] = True
        from scipy.ndimage import binary_dilation, binary_erosion
        ring = binary_dilation(square, iterations=4) & ~binary_erosion(square, iterations=4)
        ring_rate, far_rate = float(bad[..., 0][ring].mean()), float(bad[..., 0][20:60, 20:70].mean())
        # The occluded strip is about 3 px wide on two sides of an 8 px ring, so roughly a tenth of the ring.
        assert ring_rate > 0.05 and ring_rate > 5 * far_rate, (ring_rate, far_rate, fo["inconsistent_fraction"])
        results["flow_consistency"] = {"flagged_at_motion_boundary": round(ring_rate, 4), "flagged_far_away": round(far_rate, 4)}
        # 5. Track a perspective plane through 10 frames, one of them blanked (lost), then stabilise and summarise.
        frames = tmp / "frames"
        frames.mkdir()
        plate = _texture(240, 320, 5)
        truth_ms = []
        for i in range(10):
            t = i / 9.0
            hm = np.array([[1 + 0.05 * t, 0.03 * t, 14 * t], [-0.02 * t, 1 - 0.04 * t, -9 * t], [0.0002 * t, 0.0001 * t, 1.0]])
            truth_ms.append(hm)
            fr = cc.warp_matrix(plate, hm, (320, 240), order=3, boundary="edge")
            fr = fr + np.random.default_rng(i).normal(0, 0.01, fr.shape)
            if i == 6:
                fr = np.full_like(fr, 0.5)
            write_image(frames / f"f_{i:03d}.png", np.clip(fr, 0, 1)[..., None], bits=16)
        tb = dict(frames=frames, region="90,60,140,110", model="homography", reference_index=0, pattern="*.png",
                  max_corners=300, min_distance=6.0, levels=3, window=9, fb_limit=0.5, threshold=1.0, weak_score=0.85,
                  lost_score=0.5, max_lost=3, overlay_dir=tmp / "ov", holdout_dir=None, out=tmp / "track.json", force=False)
        tr = cmd_track(ns(**tb))
        track = json.loads((tmp / "track.json").read_text())
        corners = region_corners(90, 60, 140, 110)
        errs = [float(np.max(np.hypot(*(cc.apply_h(np.asarray(row["matrix"]), corners) - cc.apply_h(truth_ms[row["frame"]], corners)).T)))
                for row in track["frames"] if row["status"] in ("tracked", "reference")]
        statuses = [row["status"] for row in track["frames"]]
        assert statuses[6] == "lost" and max(errs) < 0.3 and len(list((tmp / "ov").glob("*.png"))) == 10, (statuses, errs)
        results["track"] = {"max_corner_error_px": round(max(errs), 4), "statuses": tr["status_counts"]}
        st = cmd_stabilise(ns(frames=frames, track=tmp / "track.json", out_dir=tmp / "stab", mode="lock", window=9,
                              pattern="*.png", prefix="stab_", filter="cubic", force=False))
        s3, _ = read_image(tmp / "stab" / "stab_0003.png")
        f0, _ = read_image(frames / "f_000.png")
        assert np.abs(s3[60:170, 90:230, 0] - f0[60:170, 90:230, 0]).mean() < 0.02, st
        results["stabilise_lock"] = "PASS"
        rr = cmd_residuals(ns(track=tmp / "track.json", input=None, max_residual=None))
        assert any(f["code"] == "weak-frames" for f in rr["findings"])
        (tmp / "res.json").write_text(json.dumps({"residuals": [0.2, 0.3, 0.1, 0.25], "max_residual": 0.5}))
        v = cmd_residuals(ns(track=None, input=tmp / "res.json", max_residual=None))
        assert v["status"] == "PASS" and abs(v["mean"] - 0.2125) < 1e-12 and v["outlier_indices"] == []
        results["residuals"] = "PASS"
        try:
            cmd_track(ns(**tb))
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
        results["overwrite_refused"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    pair = argparse.ArgumentParser(add_help=False)
    pair.add_argument("--a", required=True, help="frame A (the reference)")
    pair.add_argument("--b", required=True, help="frame B")
    pair.add_argument("--matrix-out", help="write the A-to-B matrix as JSON (geometry_transform.py warp --matrix)")
    pair.add_argument("--aligned", help="write B pulled back into A's geometry")
    pair.add_argument("--diff", help="write |A - aligned B| x4")
    pair.add_argument("--region", help="x,y,w,h in A to measure from")

    p = sub.add_parser("estimate", parents=[common, pair], help="global translation or similarity without features")
    p.add_argument("--model", default="translation", choices=["translation", "similarity"])
    p.add_argument("--no-refine", action="store_true", help="similarity: skip the corner refinement")

    p = sub.add_parser("register", parents=[common, pair], help="robust registration from tracked corners")
    p.add_argument("--model", default="homography", choices=list(cc.PLANE_MODELS))
    p.add_argument("--threshold", type=float, default=1.5, help="RANSAC inlier distance in pixels")
    p.add_argument("--coarse", default="translation", choices=["translation", "similarity", "none"])
    p.add_argument("--max-corners", type=int, default=600)
    p.add_argument("--quality", type=float, default=0.01)
    p.add_argument("--min-distance", type=float, default=8.0)
    p.add_argument("--levels", type=int, default=4)
    p.add_argument("--window", type=int, default=10, help="Lucas-Kanade half window in pixels")
    p.add_argument("--tiles", type=int, default=6, help="tiles per side for the misalignment check")
    p.add_argument("--points-out", help="write the inlier pairs as JSON (geometry_transform.py warp --pairs)")

    p = sub.add_parser("flow", parents=[common], help="dense optical flow with consistency and texture masks")
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--out", required=True, help="flow .npy (dx, dy in pixels)")
    p.add_argument("--colour", help="colour-wheel picture of the flow")
    p.add_argument("--mask", help="white where the flow is inconsistent or the texture too weak")
    p.add_argument("--warped", help="B pulled back into A's geometry along the flow")
    p.add_argument("--levels", type=int, default=4)
    p.add_argument("--window", type=int, default=7)
    p.add_argument("--iterations", type=int, default=5)
    p.add_argument("--texture", type=float, default=0.02, help="weak below this fraction of the 90th-percentile texture")

    p = sub.add_parser("track", parents=[common], help="track a planar region into a track file")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--region", required=True, help="x,y,w,h in the reference frame")
    p.add_argument("--model", default="homography", choices=list(cc.PLANE_MODELS))
    p.add_argument("--reference-index", type=int, default=0, help="position of the reference in the sorted folder")
    p.add_argument("--out", required=True, help="track file JSON")
    p.add_argument("--overlay-dir", help="write each frame with the tracked region outlined")
    p.add_argument("--holdout-dir", help="holdout mattes to name in the track file, in frame order")
    p.add_argument("--max-corners", type=int, default=300)
    p.add_argument("--min-distance", type=float, default=6.0)
    p.add_argument("--levels", type=int, default=3)
    p.add_argument("--window", type=int, default=9)
    p.add_argument("--fb-limit", type=float, default=0.5, help="forward-backward agreement in pixels")
    p.add_argument("--threshold", type=float, default=1.0, help="RANSAC inlier distance in pixels")
    p.add_argument("--weak-score", type=float, default=0.85, help="normalised correlation below which a frame is weak")
    p.add_argument("--lost-score", type=float, default=0.5, help="below this the frame is lost and the last matrix held")
    p.add_argument("--max-lost", type=int, default=5, help="stop after this many lost frames in a row")

    p = sub.add_parser("stabilise", parents=[common], help="stabilise frames with their track")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--track", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--mode", default="lock", choices=["lock", "smooth"])
    p.add_argument("--window", type=int, default=9, help="smooth: moving-average length in frames")
    p.add_argument("--filter", default="cubic", choices=["bilinear", "cubic"], help="resampling of the delivered frames")
    p.add_argument("--prefix", default="stab_")

    p = sub.add_parser("residuals", parents=[common], help="summarise a track's residuals or an authored list")
    p.add_argument("--track")
    p.add_argument("--input", help="JSON with residuals and max_residual")
    p.add_argument("--max-residual", type=float)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    if not args.command:
        parser.error("choose a subcommand or --self-test")
    gone = cc.missing("PIL", "scipy")
    if gone and args.command != "residuals":
        emit_json(cc.not_run(TOOL, gone, {"operation": args.command}))
        return 0
    try:
        if args.command == "residuals" and not (args.track or args.input):
            raise ValueError("give --track or --input")
        report = {"estimate": cmd_estimate, "register": cmd_register, "flow": cmd_flow, "track": cmd_track,
                  "stabilise": cmd_stabilise, "residuals": cmd_residuals}[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError, np.linalg.LinAlgError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, getattr(args, "report", None), args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
