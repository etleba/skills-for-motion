#!/usr/bin/env python3
"""Measure noise and reduce it with the filter the defect calls for, on a frame or a whole sequence with fixed
settings, reporting what each filter removed besides noise.

Subcommands (each writes the result and a JSON report):
  estimate    noise level per channel: wavelet median absolute deviation (Donoho) and Immerkaer's operator away
              from edges, as code values, plus luma and chroma, so a filter's strength can be set from data.
  gaussian    low-pass smoothing at --sigma: removes fine noise and fine detail alike.
  median      order-statistic filter over a disc; --switching replaces only pixels that differ from the median by
              more than --threshold (impulse noise), leaving every other pixel untouched.
  bilateral   weights neighbours by spatial distance (--sigma-space) and by colour difference (--sigma-colour,
              in 8-bit code units, summed over channels as OpenCV does), so strong edges do not mix.
  guided      edge-preserving smoothing with the picture (or --guide) as guidance, radius and regulariser eps.
  nlm         non-local means: each pixel becomes a weighted mean of pixels whose surrounding patches look alike
              within a search window; weights exp(-max(d^2 - 2 sigma^2, 0) / h^2).
  bm3d        block-matching and 3-D collaborative filtering (Dabov et al. 2007): similar 8x8 blocks are stacked,
              transformed (2-D DCT and 1-D Haar), hard-thresholded, inverted and aggregated, then a second pass
              repeats the grouping on that estimate and applies empirical Wiener shrinkage.
  tv          total-variation denoising by Chambolle's projection algorithm: flat regions flatten, edges stay, fine
              texture can turn into terraces (staircasing).
  diffusion   Perona-Malik anisotropic diffusion with exponential or rational conductance, explicit steps of at
              most 0.25 and a fixed number of iterations.
Common: --space encoded (default: code values, where sensor and codec noise is closest to uniform) or linear;
--split ycbcr with --chroma-scale to filter chroma harder than luma; --frames/--out-dir for sequences (the same
settings on every frame, with frame-to-frame change reported before and after); --reference clean.png to score
the result against a known clean picture.

Usage:
  denoise_filters.py estimate --input f.png
  denoise_filters.py gaussian --input f.png --out o.png --sigma 1.2
  denoise_filters.py median --input f.png --out o.png [--radius 1] [--switching --threshold 0.1]
  denoise_filters.py bilateral --input f.png --out o.png [--radius 4 --sigma-space 3 --sigma-colour 25]
  denoise_filters.py guided --input f.png --out o.png [--radius 4 --eps 0.002] [--guide g.png]
  denoise_filters.py nlm --input f.png --out o.png [--sigma auto] [--h 0.8] [--patch 3 --search 10]
  denoise_filters.py bm3d --input f.png --out o.png [--sigma auto] [--profile normal|fast]
  denoise_filters.py tv --input f.png --out o.png [--weight 0.08] [--iterations 200]
  denoise_filters.py diffusion --input f.png --out o.png [--kappa 0.05 --step 0.2 --iterations 15]
      [--conductance exp|rational]
  denoise_filters.py --self-test
Requires numpy, Pillow and scipy.
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import emit_json, finding, finite, list_frames, overall, read_image, write_image  # noqa: E402

TOOL = "denoise_filters"
KR, KB = 0.2126, 0.0722


# ---------------------------------------------------------------- colour handling
def to_ycbcr(rgb):
    y = KR * rgb[..., 0] + (1 - KR - KB) * rgb[..., 1] + KB * rgb[..., 2]
    return np.stack([y, (rgb[..., 2] - y) / (2 * (1 - KB)), (rgb[..., 0] - y) / (2 * (1 - KR))], -1)


def from_ycbcr(ycc):
    y, cb, cr = ycc[..., 0], ycc[..., 1], ycc[..., 2]
    r = y + 2 * (1 - KR) * cr
    b = y + 2 * (1 - KB) * cb
    g = (y - KR * r - KB * b) / (1 - KR - KB)
    return np.stack([r, g, b], -1)


def load(path, space, encoding="auto"):
    array, info = read_image(path)
    colour, alpha = cc.split_alpha(array)
    enc = encoding if encoding != "auto" else ("linear" if Path(path).suffix.lower() in (".npy", ".hdr") else "srgb")
    if space == "linear":
        colour = cc.to_linear(colour, enc)
    return colour, alpha, dict(info, path=str(path), encoding=enc, space=space)


def save(path, colour, alpha, info, force, sources):
    out = cc.from_linear(colour, info["encoding"]) if info["space"] == "linear" else colour
    write_image(path, cc.join_alpha(out, alpha), bits=16 if info.get("bits") == 16 else 8, force=force, sources=sources)


# ---------------------------------------------------------------- noise estimation
sigma_mad = cc.sigma_mad          # Donoho's median-absolute-deviation estimator, shared with other tools


def sigma_immerkaer(plane):
    """Immerkaer (1996): the Laplacian-difference operator cancels smooth signal; sigma = sqrt(pi/2) mean|r| / 6,
    measured away from the strongest 10% of gradients."""
    k = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float64)
    h, w = plane.shape
    r = sum(k[i, j] * plane[i:h - 2 + i, j:w - 2 + j] for i in range(3) for j in range(3))
    gy, gx = np.gradient(plane)
    grad = np.hypot(gx, gy)[1:-1, 1:-1]
    keep = grad <= np.percentile(grad, 90)
    return float(math.sqrt(math.pi / 2) * np.abs(r[keep]).mean() / 6) if keep.sum() > 50 else float("nan")


def estimate(colour):
    planes = [colour[..., c] for c in range(colour.shape[-1])]
    report = {"sigma_mad": [round(sigma_mad(p), 6) for p in planes],
              "sigma_immerkaer": [round(sigma_immerkaer(p), 6) for p in planes]}
    if colour.shape[-1] == 3:
        ycc = to_ycbcr(colour)
        report["sigma_luma"] = round(sigma_mad(ycc[..., 0]), 6)
        report["sigma_chroma"] = round(max(sigma_mad(ycc[..., 1]), sigma_mad(ycc[..., 2])), 6)
        report["chroma_to_luma"] = round(report["sigma_chroma"] / max(report["sigma_luma"], 1e-9), 3)
    report["sigma_8bit_codes"] = round(float(np.mean(report["sigma_mad"])) * 255, 2)
    return report


def plane_sigma(plane, given):
    return sigma_mad(plane) if given in (None, "auto") else finite(float(given), "sigma", 0)


# ---------------------------------------------------------------- simple filters
def gaussian_plane(p, args):
    return cc.gaussian(p, finite(args.sigma, "sigma", 0), mode="reflect")


def disc(radius):
    yy, xx = np.mgrid[-radius:radius + 1, -radius:radius + 1]
    return xx * xx + yy * yy <= radius * radius + radius


def median_plane(p, args):
    from scipy.ndimage import median_filter
    med = median_filter(p, footprint=disc(int(args.radius)), mode="reflect")
    if args.switching:
        t = finite(args.threshold, "threshold", 0)
        return np.where(np.abs(p - med) > t, med, p)
    return med


def bilateral(colour, radius, sigma_space, sigma_colour):
    """Brute-force bilateral over a circular window; colour distance is the sum of absolute channel differences
    in 8-bit code units (as OpenCV computes it), spatial distance Euclidean."""
    h, w, c = colour.shape
    pad = np.pad(colour, ((radius, radius), (radius, radius), (0, 0)), mode="reflect")
    num = np.zeros_like(colour)
    den = np.zeros((h, w))
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            r2 = dy * dy + dx * dx
            if r2 > radius * radius:
                continue
            shifted = pad[radius + dy:radius + dy + h, radius + dx:radius + dx + w]
            d = np.abs(shifted - colour).sum(axis=-1) * 255.0
            wgt = math.exp(-r2 / (2 * sigma_space ** 2)) * np.exp(-d * d / (2 * sigma_colour ** 2))
            num += shifted * wgt[..., None]
            den += wgt
    return num / den[..., None]


def tv_chambolle(plane, weight, eps=2e-4, max_iter=200):
    """Chambolle (2004) dual projection for ROF total variation, forward differences, Neumann boundary."""
    p = np.zeros((2,) + plane.shape)
    d = np.zeros_like(plane)
    out = plane.copy()
    e_init = e_prev = None
    for i in range(max_iter):
        if i > 0:
            d = -p[0] - p[1]
            d[1:, :] += p[0][:-1, :]
            d[:, 1:] += p[1][:, :-1]
            out = plane + d
        energy = float((d ** 2).sum())
        g = np.zeros_like(p)
        g[0][:-1, :] = np.diff(out, axis=0)
        g[1][:, :-1] = np.diff(out, axis=1)
        norm = np.sqrt((g ** 2).sum(axis=0))
        energy += weight * float(norm.sum())
        tau = 1.0 / 4.0
        norm *= tau / weight
        norm += 1.0
        p -= tau * g
        p /= norm[None]
        energy /= plane.size
        if i == 0:
            e_init = e_prev = energy
        else:
            if abs(e_prev - energy) < eps * e_init:
                return out, i + 1
            e_prev = energy
    return out, max_iter


def perona_malik(plane, kappa, step, iterations, conductance="exp"):
    """Explicit Perona-Malik with 4-neighbour differences; a step above 0.25 is unstable and is refused."""
    if step > 0.25:
        raise ValueError("--step above 0.25 makes the explicit scheme unstable")
    u = plane.copy()
    for _ in range(iterations):
        p = np.pad(u, 1, mode="edge")
        diffs = [p[:-2, 1:-1] - u, p[2:, 1:-1] - u, p[1:-1, :-2] - u, p[1:-1, 2:] - u]
        flux = 0
        for d in diffs:
            c = np.exp(-(d / kappa) ** 2) if conductance == "exp" else 1.0 / (1.0 + (d / kappa) ** 2)
            flux = flux + c * d
        u = u + step * flux
    return u


# ---------------------------------------------------------------- non-local means
def nl_means(colour, sigma, h, patch=3, search=10):
    """Non-local means with uniform patch weights: the patch distance is the mean squared difference over the
    (2*patch//2+1)^2 window and all channels; every offset in the search window contributes."""
    hh, ww, c = colour.shape
    half = patch // 2
    pad = search + half
    padded = np.pad(colour, ((pad, pad), (pad, pad), (0, 0)), mode="reflect")
    centre = padded[search:search + hh + 2 * half, search:search + ww + 2 * half]
    num = np.zeros_like(colour)
    den = np.zeros((hh, ww))
    from scipy.ndimage import uniform_filter
    for dy in range(-search, search + 1):
        for dx in range(-search, search + 1):
            other = padded[search + dy:search + dy + hh + 2 * half, search + dx:search + dx + ww + 2 * half]
            sq = ((centre - other) ** 2).sum(axis=-1) / c
            dist = uniform_filter(sq, size=patch, mode="constant")[half:half + hh, half:half + ww]
            wgt = np.exp(-np.maximum(dist - 2 * sigma * sigma, 0.0) / (h * h))
            num += other[half:half + hh, half:half + ww] * wgt[..., None]
            den += wgt
    return num / den[..., None]


# ---------------------------------------------------------------- BM3D
def _dct_matrix(n=8):
    k = np.arange(n)[:, None]
    m = np.cos(np.pi * (2 * np.arange(n)[None, :] + 1) * k / (2 * n)) * np.sqrt(2.0 / n)
    m[0] /= np.sqrt(2.0)
    return m


def _haar_matrix(n):
    h = np.array([[1.0]])
    while h.shape[0] < n:
        size = h.shape[0]
        top = np.kron(h, [1.0, 1.0])
        bottom = np.kron(np.eye(size), [1.0, -1.0])
        h = np.vstack([top, bottom]) / np.sqrt(2.0)
    return h


PROFILES = {
    # block size, step, max group (stage 1, stage 2), search half-width, match thresholds (stage 1, stage 2), lambda
    "normal": {"n1": 8, "step": 3, "n2": (16, 32), "search": 12, "tau": (3000.0, 400.0), "lam": 2.7},
    "fast": {"n1": 8, "step": 4, "n2": (8, 16), "search": 8, "tau": (3000.0, 400.0), "lam": 2.7},
}


def _reference_grid(size, n1, step):
    pos = list(range(0, size - n1 + 1, step))
    if pos[-1] != size - n1:
        pos.append(size - n1)
    return np.array(pos)


def _match(plane, refs_y, refs_x, n1, search, n2, tau):
    """For every reference block, the n2 most similar blocks (squared distance per pixel <= tau, 0..255 scale)
    in a window of +-search blocks, the reference itself first."""
    from scipy.ndimage import uniform_filter
    h, w = plane.shape
    ry, rx = np.meshgrid(refs_y, refs_x, indexing="ij")
    ry, rx = ry.reshape(-1), rx.reshape(-1)
    count = len(ry)
    best_d = np.full((count, n2), np.inf)
    best_y = np.zeros((count, n2), np.int64)
    best_x = np.zeros((count, n2), np.int64)
    best_d[:, 0], best_y[:, 0], best_x[:, 0] = 0.0, ry, rx
    pad = search
    padded = np.pad(plane, pad, mode="constant", constant_values=np.nan)
    for dy in range(-search, search + 1):
        for dx in range(-search, search + 1):
            if dy == 0 and dx == 0:
                continue
            shifted = padded[pad + dy:pad + dy + h, pad + dx:pad + dx + w]
            sq = (plane - shifted) ** 2
            mean = uniform_filter(np.nan_to_num(sq, nan=1e12), size=n1, mode="constant", origin=-(n1 // 2))
            d = mean[ry, rx]
            cy, cx = ry + dy, rx + dx
            d = np.where((cy >= 0) & (cy <= h - n1) & (cx >= 0) & (cx <= w - n1) & (d <= tau), d, np.inf)
            worst = np.argmax(best_d, axis=1)
            better = d < best_d[np.arange(count), worst]
            idx = np.nonzero(better)[0]
            best_d[idx, worst[idx]] = d[idx]
            best_y[idx, worst[idx]] = cy[idx]
            best_x[idx, worst[idx]] = cx[idx]
    order = np.argsort(best_d, axis=1, kind="stable")          # the reference stays first among equal distances
    best_d = np.take_along_axis(best_d, order, 1)
    best_y = np.take_along_axis(best_y, order, 1)
    best_x = np.take_along_axis(best_x, order, 1)
    found = np.isfinite(best_d).sum(axis=1)
    sizes = 2 ** np.floor(np.log2(np.maximum(found, 1))).astype(int)
    return best_y, best_x, sizes


def _blocks(plane, ys, xs, n1):
    """Gather n1 x n1 blocks at top-left corners (ys, xs) of any shape -> shape + (n1, n1)."""
    oy, ox = np.meshgrid(np.arange(n1), np.arange(n1), indexing="ij")
    return plane[ys[..., None, None] + oy, xs[..., None, None] + ox]


def _aggregate(num, den, blocks, ys, xs, weights, window):
    n1 = blocks.shape[-1]
    oy, ox = np.meshgrid(np.arange(n1), np.arange(n1), indexing="ij")
    flat = ((ys[..., None, None] + oy) * num.shape[1] + (xs[..., None, None] + ox)).reshape(-1)
    wk = (weights[..., None, None] * window).reshape(-1) * np.ones_like(blocks).reshape(-1)
    num += np.bincount(flat, weights=(blocks * weights[..., None, None] * window).reshape(-1), minlength=num.size).reshape(num.shape)
    den += np.bincount(flat, weights=wk, minlength=den.size).reshape(den.shape)


def bm3d_planes(planes, sigmas, profile="normal", guide_index=0):
    """BM3D on a list of planes (0..1). Matching runs on planes[guide_index]; every plane is filtered with the
    same groups and its own noise sigma. Returns (estimate planes, details)."""
    cfg = PROFILES[profile]
    n1, step, search, lam = cfg["n1"], cfg["step"], cfg["search"], cfg["lam"]
    c8 = _dct_matrix(n1)
    window = np.outer(np.kaiser(n1, 2.0), np.kaiser(n1, 2.0))
    scaled = [p * 255.0 for p in planes]
    sig = [max(s * 255.0, 1e-3) for s in sigmas]
    h, w = scaled[0].shape
    refs_y, refs_x = _reference_grid(h, n1, step), _reference_grid(w, n1, step)
    details = {"profile": profile, "reference_blocks": int(len(refs_y) * len(refs_x))}

    def transform(group):          # (..., n, 8, 8) with n a power of two
        t = c8 @ group @ c8.T
        n = group.shape[-3]
        return np.einsum("ij,...jkl->...ikl", _haar_matrix(n), t)

    def inverse(coef):
        n = coef.shape[-3]
        t = np.einsum("ij,...jkl->...ikl", _haar_matrix(n).T, coef)
        return c8.T @ t @ c8

    def run(stage, basic=None):
        n2, tau = cfg["n2"][stage], cfg["tau"][stage]
        match_plane = scaled[guide_index] if basic is None else basic[guide_index]
        ys, xs, sizes = _match(match_plane, refs_y, refs_x, n1, search, n2, tau)
        out = []
        for k, plane in enumerate(scaled):
            num, den = np.zeros_like(plane), np.zeros_like(plane)
            for size in np.unique(sizes):
                sel = np.nonzero(sizes == size)[0]
                for start in range(0, len(sel), 2000):
                    part = sel[start:start + 2000]
                    gy, gx = ys[part, :size], xs[part, :size]
                    coef = transform(_blocks(plane, gy, gx, n1))
                    if basic is None:
                        keep = np.abs(coef) >= lam * sig[k]
                        keep[..., 0, 0, 0] = True
                        coef = coef * keep
                        nonzero = keep.reshape(len(part), -1).sum(axis=1)
                        weights = 1.0 / (sig[k] ** 2 * np.maximum(nonzero, 1))
                    else:
                        est = transform(_blocks(basic[k], gy, gx, n1))
                        shrink = est ** 2 / (est ** 2 + sig[k] ** 2)
                        coef = coef * shrink
                        weights = 1.0 / (sig[k] ** 2 * np.maximum((shrink ** 2).reshape(len(part), -1).sum(axis=1), 1e-12))
                    blocks = inverse(coef)
                    _aggregate(num, den, blocks, gy, gx, np.repeat(weights[:, None], size, axis=1), window)
            out.append(np.where(den > 0, num / np.maximum(den, 1e-30), plane))
        details[f"stage{stage + 1}_mean_group_size"] = round(float(sizes.mean()), 2)
        return out

    basic = run(0)
    final = run(1, basic)
    return [p / 255.0 for p in final], details


# ---------------------------------------------------------------- dispatch
def ycbcr_sigmas(sigma_rgb):
    """Noise sigma of each Y'CbCr plane for independent RGB noise of sigma_rgb."""
    kg = 1 - KR - KB
    rows = [np.array([KR, kg, KB]),
            np.array([-KR, -kg, 1 - KB]) / (2 * (1 - KB)),
            np.array([1 - KR, -kg, -KB]) / (2 * (1 - KR))]
    return [sigma_rgb * float(np.linalg.norm(r)) for r in rows]


def apply_filter(name, colour, args):
    """Run one filter on HxWxC colour (C 1 or 3); returns (result, details)."""
    split = getattr(args, "split", "none") == "ycbcr" and colour.shape[-1] == 3
    k = finite(getattr(args, "chroma_scale", 1.0), "chroma scale", 0)
    work = to_ycbcr(colour) if split else colour
    planes = [work[..., i] for i in range(work.shape[-1])]
    scale = [1.0] + [k, k] if split else [1.0] * len(planes)
    details = {"filter": name, "split": "ycbcr" if split else "none", "chroma_scale": k if split else None}
    if name == "gaussian":
        out = [cc.gaussian(p, finite(args.sigma, "sigma", 0) * s, mode="reflect") for p, s in zip(planes, scale)]
    elif name == "median":
        from scipy.ndimage import median_filter
        out = []
        for p, s in zip(planes, scale):
            r = max(1, int(round(int(args.radius) * s)))
            med = median_filter(p, footprint=disc(r), mode="reflect")
            out.append(np.where(np.abs(p - med) > finite(args.threshold, "threshold", 0), med, p) if args.switching else med)
        if args.switching:
            changed = sum(int((np.abs(o - p) > 0).sum()) for o, p in zip(out, planes))
            details["switching_pixels_changed"] = changed
    elif name == "bilateral":
        res = bilateral(colour, int(args.radius), finite(args.sigma_space, "sigma space", 0.1),
                        finite(args.sigma_colour, "sigma colour", 0.1))
        details["split"] = "none (joint colour distance)"
        return res, details
    elif name == "guided":
        guide = args.guide_plane if getattr(args, "guide_plane", None) is not None else planes[0]
        eps = finite(args.eps, "eps", 1e-9)
        out = [cc.guided_colour(guide, p, int(args.radius), eps * s * s) for p, s in zip(planes, scale)]
    elif name == "nlm":
        sigma = float(np.mean([sigma_mad(p) for p in [colour[..., i] for i in range(colour.shape[-1])]])) \
            if args.sigma in (None, "auto") else finite(float(args.sigma), "sigma", 0)
        h = finite(args.h, "h", 0.01) * max(sigma, 1e-4)
        res = nl_means(colour, sigma, h, int(args.patch), int(args.search))
        details.update({"sigma": round(sigma, 6), "h": round(h, 6), "patch": int(args.patch), "search": int(args.search),
                        "split": "none (joint patch distance)"})
        return res, details
    elif name == "bm3d":
        if colour.shape[-1] == 3:
            ycc = to_ycbcr(colour)
            planes = [ycc[..., i] for i in range(3)]
            if args.sigma in (None, "auto"):
                sigmas = [sigma_mad(p) for p in planes]
            else:
                sigmas = ycbcr_sigmas(finite(float(args.sigma), "sigma", 0))
            est, info = bm3d_planes(planes, sigmas, args.profile, 0)
            details.update(info, sigmas_ycbcr=[round(s, 6) for s in sigmas], split="ycbcr (groups found on luma)")
            return from_ycbcr(np.stack(est, -1)), details
        sig = sigma_mad(planes[0]) if args.sigma in (None, "auto") else finite(float(args.sigma), "sigma", 0)
        est, info = bm3d_planes(planes, [sig], args.profile, 0)
        details.update(info, sigma=round(sig, 6))
        return np.stack(est, -1), details
    elif name == "tv":
        out, iters = [], []
        for p, s in zip(planes, scale):
            o, n = tv_chambolle(p, finite(args.weight, "weight", 1e-6) * s, max_iter=int(args.iterations))
            out.append(o)
            iters.append(n)
        details["iterations_used"] = iters
    elif name == "diffusion":
        out = [perona_malik(p, finite(args.kappa, "kappa", 1e-6), finite(args.step, "step", 0),
                            int(args.iterations), args.conductance) for p in planes]
    else:
        raise ValueError(f"unknown filter {name}")
    res = np.stack(out, -1)
    return (from_ycbcr(res) if split else res), details


def side_effects(before, after):
    """What the filter removed: residual energy on strong edges against flat areas, and noise left. Edge
    contrast is the result's gradient on the strongest 10% of edges relative to the input's gradient after a
    sigma-1 blur, so noise in the input does not count as edge; below about 0.8 the edges have softened."""
    lum_b, lum_a = before.mean(axis=-1), after.mean(axis=-1)
    gy, gx = np.gradient(cc.gaussian(lum_b, 1.0))
    grad = np.hypot(gx, gy)
    edges = grad >= np.percentile(grad, 90)
    flat = grad <= np.percentile(grad, 40)
    resid = np.abs(lum_b - lum_a)
    return {"residual_on_edges": round(float(resid[edges].mean()), 6),
            "residual_on_flat": round(float(resid[flat].mean()), 6),
            "edge_to_flat_residual": round(float(resid[edges].mean() / max(resid[flat].mean(), 1e-9)), 3),
            "edge_contrast_kept": round(float(np.hypot(*np.gradient(lum_a))[edges].mean() / max(grad[edges].mean(), 1e-9)), 3),
            "noise_before": round(sigma_mad(lum_b), 6), "noise_after": round(sigma_mad(lum_a), 6)}


def cmd_filter(args):
    name = args.command
    findings = []
    if args.frames:
        paths = list_frames(args.frames, args.pattern)
        prev_in = prev_out = None
        rows, change_in, change_out = [], [], []
        for p in paths:
            colour, alpha, info = load(p, args.space, args.encoding)
            out, details = apply_filter(name, colour, args)
            save(Path(args.out_dir) / (p.stem + ".png"), out, alpha, info, args.force, [p])
            if prev_in is not None:
                change_in.append(float(np.abs(colour - prev_in).mean()))
                change_out.append(float(np.abs(out - prev_out).mean()))
            prev_in, prev_out = colour, out
            rows.append({"frame": p.name, **side_effects(colour, out)})
        report = {"tool": TOOL, "operation": name + " (sequence)", "frames": len(paths), "settings": details,
                  "per_frame": rows,
                  "mean_frame_change_before": round(float(np.mean(change_in)), 6) if change_in else None,
                  "mean_frame_change_after": round(float(np.mean(change_out)), 6) if change_out else None}
        if change_in and np.mean(change_out) > np.mean(change_in):
            findings.append(finding("WARN", "more-temporal-change", "frames differ more from each other after filtering "
                                    "than before: the filter decides differently on each frame. Lower its strength, "
                                    "or use a temporally aware method"))
    else:
        colour, alpha, info = load(args.input, args.space, args.encoding)
        if name == "guided" and args.guide:
            g, _, _ = load(args.guide, args.space, args.encoding)
            if g.shape[:2] != colour.shape[:2]:
                raise ValueError("--guide must match the input size")
            args.guide_plane = g.mean(axis=-1)
        else:
            args.guide_plane = None
        out, details = apply_filter(name, colour, args)
        save(args.out, out, alpha, info, args.force, [args.input])
        report = {"tool": TOOL, "operation": name, "input": info, "output": str(args.out), "settings": details,
                  "side_effects": side_effects(colour, out)}
        if args.reference:
            ref, _, _ = load(args.reference, args.space, args.encoding)
            if ref.shape != colour.shape:
                raise ValueError("--reference must match the input")
            report["psnr_before_db"] = round(cc.psnr(colour, ref), 3)
            report["psnr_after_db"] = round(cc.psnr(out, ref), 3)
            if report["psnr_after_db"] < report["psnr_before_db"]:
                findings.append(finding("WARN", "worse-than-input", "the result is further from the clean reference than "
                                        "the noisy input: the filter is too strong or the wrong kind for this noise"))
        se = report["side_effects"]
        if se["edge_contrast_kept"] < 0.8:
            findings.append(finding("WARN", "edges-softened", "strong edges lost over a fifth of their contrast; use an "
                                    "edge-preserving filter or lower the strength", kept=se["edge_contrast_kept"]))
    report.update(space=args.space, findings=findings, status=overall(findings))
    return report


def cmd_estimate(args):
    colour, _, info = load(args.input, args.space, args.encoding)
    return {"tool": TOOL, "operation": "estimate", "input": info, **estimate(colour),
            "note": "sigmas are in the units of the chosen space (code values 0..1 by default)", "status": "PASS"}


# ---------------------------------------------------------------- self-test
def _test_picture(size=96, seed=1):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    img = 0.25 + 0.5 * ((xx > size * 0.3) & (xx < size * 0.7) & (yy > size * 0.25) & (yy < size * 0.75))
    img = img + 0.15 * (np.hypot(xx - size * 0.25, yy - size * 0.7) < size * 0.12)
    img = img + 0.08 * np.sin(xx / 3.0) * (yy < size * 0.2)                      # fine texture band
    clean = np.clip(np.stack([img, img * 0.9 + 0.05, img * 0.8 + 0.1], -1), 0, 1)
    return clean, rng


def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    clean, rng = _test_picture()
    sigma = 0.05
    noisy = clean + rng.normal(0, sigma, clean.shape)
    base = argparse.Namespace(split="none", chroma_scale=1.0, guide_plane=None)
    est = estimate(noisy)
    assert all(abs(s - sigma) < 0.25 * sigma for s in est["sigma_mad"]), est
    results["estimate"] = est["sigma_mad"]
    scores = {"input": round(cc.psnr(noisy, clean), 2)}
    runs = {
        "gaussian": dict(sigma=1.0),
        "median": dict(radius=1, switching=False, threshold=0.1),
        "bilateral": dict(radius=4, sigma_space=3.0, sigma_colour=40.0),
        "guided": dict(radius=3, eps=0.004),
        "nlm": dict(sigma="auto", h=0.8, patch=5, search=6),
        "bm3d": dict(sigma="auto", profile="fast"),
        "tv": dict(weight=0.06, iterations=200),
        "diffusion": dict(kappa=0.08, step=0.2, iterations=12, conductance="exp"),
    }
    outs = {}
    for name, params in runs.items():
        args = argparse.Namespace(**vars(base), **params)
        out, _ = apply_filter(name, noisy, args)
        outs[name] = out
        scores[name] = round(cc.psnr(out, clean), 2)
        assert scores[name] > scores["input"] + 1.0, (name, scores)
    assert scores["bm3d"] > scores["nlm"] and scores["bm3d"] > scores["gaussian"], scores
    results["psnr_db"] = scores
    # Edge preservation: the bilateral and TV keep the rectangle's edge contrast better than the Gaussian.
    keep = {n: side_effects(noisy, outs[n])["edge_contrast_kept"] for n in ("gaussian", "bilateral", "tv")}
    assert keep["bilateral"] > keep["gaussian"] and keep["tv"] > keep["gaussian"], keep
    results["edge_contrast_kept"] = keep
    # Switching median: impulse noise removed, untouched pixels left exactly as they were.
    salt = clean.copy()
    hits = rng.random(clean.shape[:2]) < 0.02
    salt[hits] = rng.choice([0.0, 1.0], size=(hits.sum(), 1))
    a = argparse.Namespace(**vars(base), radius=1, switching=True, threshold=0.2)
    fixed, d = apply_filter("median", salt, a)
    assert np.abs(fixed - clean)[hits].mean() < 0.1 and np.mean(np.all(fixed == salt, axis=-1)[~hits]) > 0.95, d
    results["switching_median"] = "PASS"
    # Explicit diffusion refuses an unstable step.
    try:
        perona_malik(noisy[..., 0], 0.1, 0.3, 2)
        raise AssertionError("unstable step accepted")
    except ValueError:
        pass
    results["diffusion_stability_guard"] = "PASS"
    # Files and a short sequence through the command layer.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        frames = tmp / "frames"
        frames.mkdir()
        for i in range(4):
            write_image(frames / f"f{i}.png", np.clip(clean + rng.normal(0, sigma, clean.shape), 0, 1), bits=16)
        write_image(tmp / "clean.png", clean, bits=16)
        args = argparse.Namespace(command="gaussian", frames=frames, pattern="*.png", out_dir=tmp / "out", space="encoded",
                                  encoding="auto", force=False, sigma=1.0, split="none", chroma_scale=1.0)
        r = cmd_filter(args)
        assert r["mean_frame_change_after"] < r["mean_frame_change_before"], r
        single = argparse.Namespace(command="tv", input=frames / "f0.png", out=tmp / "tv.png", reference=tmp / "clean.png",
                                    space="encoded", encoding="auto", force=False, weight=0.06, iterations=100,
                                    split="ycbcr", chroma_scale=2.0, frames=None, guide=None)
        r2 = cmd_filter(single)
        assert r2["psnr_after_db"] > r2["psnr_before_db"], r2
        results["command_layer"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--input")
    common.add_argument("--out")
    common.add_argument("--frames", help="filter every frame in this folder with the same settings")
    common.add_argument("--pattern", default="*.png")
    common.add_argument("--out-dir")
    common.add_argument("--space", default="encoded", choices=["encoded", "linear"])
    common.add_argument("--encoding", default="auto", choices=["auto", "srgb", "linear"])
    common.add_argument("--split", default="none", choices=["none", "ycbcr"], help="filter luma and chroma separately")
    common.add_argument("--chroma-scale", type=float, default=1.0, help="strength multiplier for chroma with --split")
    common.add_argument("--reference", help="known clean picture, to score the result")
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    sub.add_parser("estimate", parents=[common], help="measure noise")
    p = sub.add_parser("gaussian", parents=[common])
    p.add_argument("--sigma", type=float, default=1.0)
    p = sub.add_parser("median", parents=[common])
    p.add_argument("--radius", type=int, default=1)
    p.add_argument("--switching", action="store_true", help="replace only pixels far from the median")
    p.add_argument("--threshold", type=float, default=0.1)
    p = sub.add_parser("bilateral", parents=[common])
    p.add_argument("--radius", type=int, default=4)
    p.add_argument("--sigma-space", type=float, default=3.0)
    p.add_argument("--sigma-colour", type=float, default=25.0, help="in 8-bit code units, summed over channels")
    p = sub.add_parser("guided", parents=[common])
    p.add_argument("--radius", type=int, default=4)
    p.add_argument("--eps", type=float, default=0.002)
    p.add_argument("--guide", help="guidance picture (default: the input's luma)")
    p = sub.add_parser("nlm", parents=[common])
    p.add_argument("--sigma", default="auto", help="noise sigma in code values, or auto")
    p.add_argument("--h", type=float, default=0.8, help="filtering strength as a multiple of sigma")
    p.add_argument("--patch", type=int, default=5)
    p.add_argument("--search", type=int, default=6, help="half-width of the search window")
    p = sub.add_parser("bm3d", parents=[common])
    p.add_argument("--sigma", default="auto", help="noise sigma of RGB in code values, or auto (per plane)")
    p.add_argument("--profile", default="normal", choices=sorted(PROFILES))
    p = sub.add_parser("tv", parents=[common])
    p.add_argument("--weight", type=float, default=0.08)
    p.add_argument("--iterations", type=int, default=200)
    p = sub.add_parser("diffusion", parents=[common])
    p.add_argument("--kappa", type=float, default=0.05, help="edge threshold in code values")
    p.add_argument("--step", type=float, default=0.2)
    p.add_argument("--iterations", type=int, default=15)
    p.add_argument("--conductance", default="exp", choices=["exp", "rational"])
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
    if gone:
        emit_json(cc.not_run(TOOL, gone, {"operation": args.command}))
        return 0
    if args.command == "estimate":
        if not args.input:
            parser.error("estimate needs --input")
    elif not ((args.input and args.out) or (args.frames and args.out_dir)):
        parser.error("give --input and --out, or --frames and --out-dir")
    try:
        report = cmd_estimate(args) if args.command == "estimate" else cmd_filter(args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.report, args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
