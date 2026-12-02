#!/usr/bin/env python3
"""Compare a revision with what it replaces, and measure picture quality with stated settings: where pixels
changed, full-reference error (PSNR), structural similarity (SSIM, MS-SSIM) and no-reference natural-scene
statistics (NIQE, BRISQUE features). Numbers point at where to look; they never approve a picture.

Subcommands:
  diff     before against after, optionally registered first (phase-correlation shift): the changed regions
           above a threshold with their boxes, a difference heat map, and a review sheet (before, after, heat,
           checkerboard interleave) so the change can be judged on the real pictures.
  psnr     10 log10(range^2 / MSE) on luma, RGB or RGBA code values (or linear light), inside an optional region
           or mask, with per-channel values, the worst 32x32 block and an error map. Folders compare frame by frame.
  ssim     Wang et al. 2004: Gaussian window (11 taps, sigma 1.5) or uniform window, K1 0.01, K2 0.03, stated data
           range, mean over the valid area (the border half-window is excluded), plus the SSIM map. --ms gives
           multi-scale SSIM (5 scales, Wang, Simoncelli and Bovik 2003 weights). Folders compare frame by frame.
  niqe     Mittal, Soundararajan and Bovik 2013: mean-subtracted contrast-normalised coefficients in 96x96 patches
           at two scales, generalised Gaussian fits (36 features per patch), and the distance between the
           picture's feature distribution and a pristine one. The pristine model is fitted here from clean frames
           of the same kind of content (--pristine-dir), saved with --model-out and reused with --model; no model
           is bundled, because the published one describes photographs, not this project.
  brisque  Mittal, Moorthy and Bovik 2012: the 36 BRISQUE features (two scales, the MSCN coefficients and four
           neighbour products, generalised Gaussian fits). A score needs a trained regressor: give it as JSON with
           --model; without one the score is NOT RUN and only the features are reported.

Usage:
  quality_metrics.py diff --before v1.png --after v2.png [--register translation] [--threshold 0.008]
      [--min-area 16] [--sheet sheet.png] [--mask changed.png]
  quality_metrics.py psnr --a ref.png --b test.png [--channels luma|rgb|rgba] [--space encoded|linear]
      [--region x,y,w,h] [--mask m.png] [--map err.png] | --a-dir ref/ --b-dir test/
  quality_metrics.py ssim --a ref.png --b test.png [--window gaussian|uniform] [--size 7] [--ms] [--map ssim.png]
  quality_metrics.py niqe --input f.png (--pristine-dir clean/ [--model-out niqe.json] | --model niqe.json)
  quality_metrics.py brisque --input f.png [--model brisque.json]
  quality_metrics.py --self-test
Values are code values in 0..1 (data range 1) unless --space linear. Requires numpy, Pillow and scipy.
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

TOOL = "quality_metrics"


# ---------------------------------------------------------------- loading
def load(path, space="encoded"):
    array, info = read_image(path)
    colour, alpha = cc.split_alpha(array)
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, -1)
    if space == "linear":
        enc = "linear" if Path(path).suffix.lower() in (".npy", ".hdr") else "srgb"
        colour = cc.to_linear(colour, enc)
    return colour, alpha, dict(info, path=str(path))


def planes(colour, alpha, channels):
    if channels == "luma":
        return {"luma": colour @ cc.LUMA_709}
    out = {"R": colour[..., 0], "G": colour[..., 1], "B": colour[..., 2]}
    if channels == "rgba":
        out["A"] = alpha if alpha is not None else np.ones(colour.shape[:2])
    return out


def region_mask(shape, region=None, mask_path=None):
    m = np.ones(shape, bool)
    if region:
        x, y, w, h = [int(v) for v in parse_floats(region, "region", 4)]
        r = np.zeros(shape, bool)
        r[max(0, y):y + h, max(0, x):x + w] = True
        m &= r
    if mask_path:
        arr, _ = read_image(mask_path)
        mm = cc.mask_from(arr, "auto")
        if mm.shape != shape:
            raise ValueError("--mask must match the picture size")
        m &= mm > 0.5
    if not m.any():
        raise ValueError("the region or mask selects no pixels")
    return m


# ---------------------------------------------------------------- PSNR
def psnr_value(a, b, mask, data_range):
    mse = float(np.mean((a[mask] - b[mask]) ** 2))
    return (math.inf if mse == 0 else 10 * math.log10(data_range ** 2 / mse)), mse


def worst_block(err, block=32):
    h, w = err.shape
    best, where = -1.0, None
    for y in range(0, max(h - block + 1, 1), block // 2):
        for x in range(0, max(w - block + 1, 1), block // 2):
            v = float(err[y:y + block, x:x + block].mean())
            if v > best:
                best, where = v, [x, y, min(block, w - x), min(block, h - y)]
    return where, best


def psnr_pair(a_path, b_path, args):
    ca, aa, ia = load(a_path, args.space)
    cb, ab, ib = load(b_path, args.space)
    if ca.shape != cb.shape:
        raise ValueError(f"{Path(a_path).name} and {Path(b_path).name} differ in size; resample or crop first")
    data_range = finite(args.data_range, "data range", 1e-9)
    mask = region_mask(ca.shape[:2], args.region, args.mask)
    pa, pb = planes(ca, aa, args.channels), planes(cb, ab, args.channels)
    per = {}
    se = np.zeros(ca.shape[:2])
    for k in pa:
        v, _ = psnr_value(pa[k], pb[k], mask, data_range)
        per[k] = "inf" if math.isinf(v) else round(v, 4)
        se += (pa[k] - pb[k]) ** 2
    se /= len(pa)
    total = float(np.mean(se[mask]))
    value = math.inf if total == 0 else 10 * math.log10(data_range ** 2 / total)
    err = np.sqrt(se) * mask
    where, worst = worst_block(err)
    return {"a": ia, "b": ib, "psnr_db": "inf" if math.isinf(value) else round(value, 4), "mse": total,
            "per_channel_db": per, "max_abs_error": round(float(np.abs(np.sqrt(se))[mask].max()), 6),
            "worst_block": {"box": where, "mean_error": round(worst, 6)}}, err


def cmd_psnr(args):
    settings = {"channels": args.channels, "space": args.space, "data_range": args.data_range,
                "region": args.region, "mask": args.mask, "reference": "a"}
    findings = []
    if args.a_dir:
        pa, pb = list_frames(args.a_dir, args.pattern), list_frames(args.b_dir, args.pattern)
        if len(pa) != len(pb):
            raise ValueError(f"{len(pa)} reference frames against {len(pb)} test frames")
        rows = []
        for x, y in zip(pa, pb):
            r, _ = psnr_pair(x, y, args)
            rows.append({"a": x.name, "b": y.name, "psnr_db": r["psnr_db"], "worst_block": r["worst_block"]["box"]})
        finite_vals = [r["psnr_db"] for r in rows if r["psnr_db"] != "inf"]
        worst = sorted((r for r in rows if r["psnr_db"] != "inf"), key=lambda r: r["psnr_db"])[:5]
        if finite_vals and min(finite_vals) < np.median(finite_vals) - 6:
            findings.append(finding("WARN", "outlier-frames", "some frames score far below the shot's median: open them",
                                    frames=[r["b"] for r in worst]))
        report = {"tool": TOOL, "operation": "psnr", "settings": settings, "frames": rows,
                  "min_db": min(finite_vals) if finite_vals else "inf",
                  "mean_db": round(float(np.mean(finite_vals)), 4) if finite_vals else "inf", "worst_frames": worst}
    else:
        r, err = psnr_pair(args.a, args.b, args)
        report = {"tool": TOOL, "operation": "psnr", "settings": settings, **r}
        if args.map:
            peak = max(float(err.max()), 1e-12)
            write_image(args.map, (err / peak)[..., None], force=args.force, sources=[args.a, args.b])
            report["map"] = {"path": str(args.map), "white_is": round(peak, 6)}
    findings.append(finding("PASS", "where-not-whether", "PSNR averages squared error; a high value can hide one ruined "
                            "glyph or edge. Look at the worst block and the error map"))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- SSIM
def _filter(x, window, size, sigma):
    if window == "gaussian":
        from scipy.ndimage import gaussian_filter
        radius = (size - 1) // 2
        return gaussian_filter(x, sigma, truncate=radius / sigma, mode="reflect")
    from scipy.ndimage import uniform_filter
    return uniform_filter(x, size=size, mode="reflect")


def ssim_maps(a, b, data_range=1.0, window="gaussian", size=11, sigma=1.5, k1=0.01, k2=0.03, sample_cov=False):
    """(ssim map, contrast-structure map) over the full frame; the caller averages the valid area."""
    c1, c2 = (k1 * data_range) ** 2, (k2 * data_range) ** 2
    n = size * size
    norm = n / (n - 1) if sample_cov else 1.0
    ma, mb = _filter(a, window, size, sigma), _filter(b, window, size, sigma)
    vaa = norm * (_filter(a * a, window, size, sigma) - ma * ma)
    vbb = norm * (_filter(b * b, window, size, sigma) - mb * mb)
    vab = norm * (_filter(a * b, window, size, sigma) - ma * mb)
    cs = (2 * vab + c2) / (vaa + vbb + c2)
    lum = (2 * ma * mb + c1) / (ma * ma + mb * mb + c1)
    return lum * cs, cs


def valid_mean(m, size):
    p = (size - 1) // 2
    inner = m[p:m.shape[0] - p, p:m.shape[1] - p]
    return float(inner.mean()) if inner.size else float(m.mean())


MS_WEIGHTS = np.array([0.0448, 0.2856, 0.3001, 0.2363, 0.1333])


def ms_ssim(a, b, data_range=1.0, size=11, sigma=1.5):
    scales = int(min(5, max(1, math.floor(math.log2(min(a.shape) / size)) + 1)))
    weights = MS_WEIGHTS[:scales] / MS_WEIGHTS[:scales].sum()
    values = []
    for s in range(scales):
        smap, cs = ssim_maps(a, b, data_range, "gaussian", size, sigma)
        values.append(valid_mean(smap if s == scales - 1 else cs, size))
        if s < scales - 1:
            h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
            a = a[:h, :w].reshape(h // 2, 2, w // 2, 2).mean((1, 3))
            b = b[:h, :w].reshape(h // 2, 2, w // 2, 2).mean((1, 3))
    values = np.maximum(np.asarray(values), 0.0)
    return float(np.prod(values ** weights)), scales, [round(float(v), 6) for v in values]


def ssim_pair(a_path, b_path, args):
    ca, aa, ia = load(a_path, args.space)
    cb, ab, ib = load(b_path, args.space)
    if ca.shape != cb.shape:
        raise ValueError(f"{Path(a_path).name} and {Path(b_path).name} differ in size")
    dr = finite(args.data_range, "data range", 1e-9)
    size = int(args.size) if args.size else (11 if args.window == "gaussian" else 7)
    if size % 2 == 0 or size < 3:
        raise ValueError("--size must be odd and at least 3")
    pa, pb = planes(ca, aa, args.channels), planes(cb, ab, args.channels)
    per, maps = {}, []
    for k in pa:
        if args.ms:
            v, scales, parts = ms_ssim(pa[k], pb[k], dr, size, finite(args.sigma, "sigma", 0.1))
            per[k] = round(v, 6)
        else:
            smap, _ = ssim_maps(pa[k], pb[k], dr, args.window, size, finite(args.sigma, "sigma", 0.1))
            per[k] = round(valid_mean(smap, size), 6)
            maps.append(smap)
    value = float(np.mean(list(per.values())))
    out = {"a": ia, "b": ib, "ssim" if not args.ms else "ms_ssim": round(value, 6), "per_channel": per}
    if args.ms:
        out["scales_used"] = scales
        out["per_scale_last_channel"] = parts
    return out, (np.mean(maps, axis=0) if maps else None)


def cmd_ssim(args):
    size = int(args.size) if args.size else (11 if args.window == "gaussian" else 7)
    settings = {"window": args.window, "size": size, "sigma": args.sigma if args.window == "gaussian" else None,
                "k1": 0.01, "k2": 0.03, "data_range": args.data_range, "channels": args.channels, "space": args.space,
                "multi_scale": bool(args.ms), "averaged_over": "valid area (half a window in from each edge)"}
    findings = []
    key = "ms_ssim" if args.ms else "ssim"
    if args.a_dir:
        pa, pb = list_frames(args.a_dir, args.pattern), list_frames(args.b_dir, args.pattern)
        if len(pa) != len(pb):
            raise ValueError(f"{len(pa)} reference frames against {len(pb)} test frames")
        rows = [dict(a=x.name, b=y.name, value=ssim_pair(x, y, args)[0][key]) for x, y in zip(pa, pb)]
        vals = [r["value"] for r in rows]
        report = {"tool": TOOL, "operation": key, "settings": settings, "frames": rows, "min": min(vals),
                  "mean": round(float(np.mean(vals)), 6), "worst_frames": sorted(rows, key=lambda r: r["value"])[:5]}
    else:
        r, smap = ssim_pair(args.a, args.b, args)
        report = {"tool": TOOL, "operation": key, "settings": settings, **r}
        if args.map and smap is not None:
            write_image(args.map, np.clip((smap + 1) / 2, 0, 1)[..., None], force=args.force, sources=[args.a, args.b])
            report["map"] = {"path": str(args.map), "mapping": "black = -1, mid grey = 0, white = 1 (identical)"}
    findings.append(finding("PASS", "settings-stated", "SSIM depends on window, constants, data range and channels; "
                            "quote them with the number, and compare only like with like"))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- natural-scene statistics
def mscn(grey255, sigma=7.0 / 6.0, c=1.0):
    """Mean-subtracted contrast-normalised coefficients on a 0..255 grey picture (7x7 Gaussian, sigma 7/6)."""
    from scipy.ndimage import gaussian_filter
    mu = gaussian_filter(grey255, sigma, truncate=3.0 / sigma, mode="nearest")
    var = gaussian_filter(grey255 * grey255, sigma, truncate=3.0 / sigma, mode="nearest") - mu * mu
    return (grey255 - mu) / (np.sqrt(np.abs(var)) + c), np.sqrt(np.abs(var))


_ALPHAS = np.arange(0.2, 10.0, 0.001)


def _gamma_ratio_tables():
    from scipy.special import gammaln
    g1, g2, g3 = gammaln(1 / _ALPHAS), gammaln(2 / _ALPHAS), gammaln(3 / _ALPHAS)
    ggd = np.exp(2 * g2 - g1 - g3)                       # (E|x|)^2 / E[x^2] for a GGD of shape alpha
    return ggd


_TABLE = None


def ggd_fit(x):
    """Generalised Gaussian shape and variance by moment matching (Sharifi and Leon-Garcia)."""
    global _TABLE
    if _TABLE is None:
        _TABLE = _gamma_ratio_tables()
    x = np.asarray(x, dtype=np.float64).ravel()
    var = float(np.mean(x * x))
    rho = float(np.mean(np.abs(x))) ** 2 / max(var, 1e-12)
    alpha = float(_ALPHAS[np.argmin(np.abs(_TABLE - rho))])
    return alpha, var


def aggd_fit(x):
    """Asymmetric generalised Gaussian: shape, mean, left and right variances (Lasmar, Stitou and Berthoumieu)."""
    from scipy.special import gamma
    global _TABLE
    if _TABLE is None:
        _TABLE = _gamma_ratio_tables()
    x = np.asarray(x, dtype=np.float64).ravel()
    left, right = x[x < 0], x[x >= 0]
    sl = math.sqrt(float(np.mean(left * left))) if len(left) else 1e-6
    sr = math.sqrt(float(np.mean(right * right))) if len(right) else 1e-6
    g = sl / max(sr, 1e-12)
    rhat = float(np.mean(np.abs(x))) ** 2 / max(float(np.mean(x * x)), 1e-12)
    rnorm = rhat * (g ** 3 + 1) * (g + 1) / (g * g + 1) ** 2
    alpha = float(_ALPHAS[np.argmin(np.abs(_TABLE - rnorm))])
    eta = (sr - sl) * gamma(2 / alpha) / gamma(1 / alpha) * math.sqrt(gamma(1 / alpha) / gamma(3 / alpha))
    return alpha, eta, sl * sl, sr * sr


def pair_products(m):
    return [m[:, :-1] * m[:, 1:], m[:-1, :] * m[1:, :], m[:-1, :-1] * m[1:, 1:], m[:-1, 1:] * m[1:, :-1]]


def scale_features(m, niqe_order=False):
    a, v = ggd_fit(m)
    feats = [a, v]
    for p in pair_products(m):
        al, eta, l, r = aggd_fit(p)
        feats += [al, eta, l, r]
    return feats


def half(grey):
    """Downsample by 2 with Pillow's bicubic (antialiased) resize, as the reference implementations do."""
    h, w = grey.shape
    return cc.resize(grey, (max(1, w // 2), max(1, h // 2)), "bicubic")


def brisque_features(grey255):
    m1, _ = mscn(grey255)
    m2, _ = mscn(half(grey255))
    return np.asarray(scale_features(m1) + scale_features(m2))


def niqe_patch_features(grey255, patch=96, sharp_select=None):
    """Per-patch 36-dimensional NIQE features; with sharp_select, keep only patches whose mean local deviation is
    at least that fraction of the sharpest patch's (the pristine-model rule)."""
    h, w = grey255.shape
    h, w = h // patch * patch, w // patch * patch
    if h == 0 or w == 0:
        raise ValueError(f"the picture must be at least {patch}x{patch}")
    g = grey255[:h, :w]
    m1, sd1 = mscn(g)
    g2 = half(g)
    m2, _ = mscn(g2)
    rows, sharp = [], []
    p2 = patch // 2
    for y in range(0, h, patch):
        for x in range(0, w, patch):
            f1 = scale_features(m1[y:y + patch, x:x + patch])
            f2 = scale_features(m2[y // 2:y // 2 + p2, x // 2:x // 2 + p2])
            rows.append(f1 + f2)
            sharp.append(float(sd1[y:y + patch, x:x + patch].mean()))
    rows, sharp = np.asarray(rows), np.asarray(sharp)
    if sharp_select is not None and len(rows) > 1:
        keep = sharp >= sharp_select * sharp.max()
        rows = rows[keep]
    return rows


def mvg_distance(mu1, cov1, mu2, cov2):
    d = np.asarray(mu1) - np.asarray(mu2)
    return float(math.sqrt(max(float(d @ np.linalg.pinv((np.asarray(cov1) + np.asarray(cov2)) / 2) @ d), 0.0)))


def grey255_of(path):
    colour, _, info = load(path, "encoded")
    return np.clip(colour @ cc.LUMA_709, 0, 1) * 255.0, info


def cmd_niqe(args):
    findings = []
    if args.model:
        model = load_json(args.model)
        mu, cov = np.asarray(model["mu"]), np.asarray(model["cov"])
        source = {"model": str(args.model), "patches": model.get("patches"), "pristine_frames": model.get("frames")}
    elif args.pristine_dir:
        feats = []
        paths = list_frames(args.pristine_dir, args.pattern)
        for p in paths:
            g, _ = grey255_of(p)
            feats.append(niqe_patch_features(g, int(args.patch), 0.75))
        feats = np.concatenate(feats)
        if len(feats) < 40:
            findings.append(finding("WARN", "thin-pristine-model", "fewer than 40 sharp pristine patches: the model's "
                                    "covariance is poorly estimated; add more clean frames", patches=int(len(feats))))
        mu, cov = feats.mean(0), np.cov(feats, rowvar=False)
        source = {"pristine_dir": str(args.pristine_dir), "frames": len(paths), "patches": int(len(feats))}
        if args.model_out:
            write_text(args.model_out, json.dumps({"kind": "niqe pristine model", "patch": int(args.patch), "frames": len(paths),
                                                   "patches": int(len(feats)), "mu": mu.tolist(), "cov": cov.tolist()}) + "\n",
                       args.force, paths)
            source["model_out"] = str(args.model_out)
    else:
        return {"tool": TOOL, "operation": "niqe", "status": "NOT RUN",
                "reason": "NIQE needs a pristine model: fit one from clean frames of the same kind of content with "
                          "--pristine-dir, or reuse one with --model. None is bundled."}
    scores = []
    targets = list_frames(args.input_dir, args.pattern) if args.input_dir else [Path(args.input)]
    for t in targets:
        g, _ = grey255_of(t)
        f = niqe_patch_features(g, int(args.patch))
        cov2 = np.cov(f, rowvar=False) if len(f) > 1 else np.zeros_like(cov)
        scores.append({"input": str(t), "niqe": round(mvg_distance(mu, cov, f.mean(0), cov2), 4), "patches": int(len(f))})
    findings.append(finding("PASS", "domain-bound", "NIQE measures departure from the pristine frames' statistics: lower is "
                            "closer. Stylised, flat or graphic pictures depart on purpose; use it to find suspicious "
                            "frames, then look at them"))
    return {"tool": TOOL, "operation": "niqe", "model_source": source, "patch": int(args.patch), "scores": scores,
            "findings": findings, "status": overall(findings)}


def cmd_brisque(args):
    g, info = grey255_of(args.input)
    feats = brisque_features(g)
    names = []
    for s in (1, 2):
        names += [f"s{s}_mscn_alpha", f"s{s}_mscn_var"]
        for o in ("h", "v", "d1", "d2"):
            names += [f"s{s}_{o}_alpha", f"s{s}_{o}_mean", f"s{s}_{o}_left_var", f"s{s}_{o}_right_var"]
    report = {"tool": TOOL, "operation": "brisque", "input": info, "features": dict(zip(names, [round(float(v), 6) for v in feats]))}
    if not args.model:
        report.update(score=None, score_status="NOT RUN",
                      reason="a BRISQUE score needs a regressor trained on human quality ratings; give one with --model "
                             "(JSON: range min/max, support_vectors, dual_coef, intercept, gamma). None is bundled.",
                      status="NOT RUN")
        return report
    model = load_json(args.model)
    lo, hi = np.asarray(model["range"]["min"]), np.asarray(model["range"]["max"])
    x = -1 + 2 * (feats - lo) / np.where(hi > lo, hi - lo, 1.0)
    sv = np.asarray(model["support_vectors"])
    k = np.exp(-float(model["gamma"]) * np.sum((sv - x) ** 2, axis=1))
    score = float(np.asarray(model["dual_coef"]) @ k + float(model["intercept"]))
    report.update(score=round(score, 4), score_status="RUN", model=str(args.model),
                  findings=[finding("PASS", "model-bound", "the score reflects the model's training pictures and ratings; "
                                    "it is not a ranking of motion or design quality")], status="PASS")
    return report


# ---------------------------------------------------------------- diff
def cmd_diff(args):
    from scipy.ndimage import label, find_objects
    cb, ab, ib = load(args.before, "encoded")
    ca, aa, ia = load(args.after, "encoded")
    if cb.shape != ca.shape:
        raise ValueError("before and after must be the same size (resize or crop deliberately first)")
    shift = None
    if args.register == "translation":
        dx, dy, peak = cc.phase_correlate(cb @ cc.LUMA_709, ca @ cc.LUMA_709)
        ca = cc.shift_image(ca, -dx, -dy, order=3, boundary="edge")
        if aa is not None:
            aa = cc.shift_image(aa, -dx, -dy, order=3, boundary="edge")
        shift = {"dx": round(dx, 4), "dy": round(dy, 4), "peak": round(peak, 4)}
    diff = np.abs(ca - cb).max(-1)
    if ab is not None or aa is not None:
        diff = np.maximum(diff, np.abs((aa if aa is not None else 1) - (ab if ab is not None else 1)))
    thr = finite(args.threshold, "threshold", 0)
    changed = diff > thr
    lab, n = label(changed, structure=np.ones((3, 3)))
    regions = []
    for i, sl in enumerate(find_objects(lab), start=1):
        area = int((lab[sl] == i).sum())
        if area < int(args.min_area):
            continue
        regions.append({"box": [sl[1].start, sl[0].start, sl[1].stop - sl[1].start, sl[0].stop - sl[0].start],
                        "area_px": area, "max_diff": round(float(diff[sl][lab[sl] == i].max()), 5)})
    regions.sort(key=lambda r: -r["area_px"])
    findings = []
    report = {"tool": TOOL, "operation": "diff", "before": ib, "after": ia, "registration": shift,
              "threshold": thr, "changed_fraction": round(float(changed.mean()), 6),
              "max_diff": round(float(diff.max()), 6), "regions": regions[:200], "region_count": len(regions)}
    if args.mask:
        write_image(args.mask, changed.astype(np.float64)[..., None], force=args.force, sources=[args.before, args.after])
        report["mask"] = str(args.mask)
    if args.sheet:
        heat = np.clip(diff / max(float(diff.max()), 1e-9), 0, 1)
        heat_rgb = np.stack([heat, heat ** 2, np.zeros_like(heat)], -1)
        yy, xx = np.mgrid[0:cb.shape[0], 0:cb.shape[1]]
        checker = np.where((((yy // 16) + (xx // 16)) % 2 == 0)[..., None], cb, ca)
        write_image(args.sheet, np.clip(cc.hstack_sheet([cb, ca, heat_rgb, checker]), 0, 1), force=args.force,
                    sources=[args.before, args.after])
        report["sheet"] = {"path": str(args.sheet), "panels": ["before", "after", "difference (bright = larger)",
                                                              "16 px checkerboard of before and after"]}
    if regions and args.expect:
        x, y, w, h = [int(v) for v in parse_floats(args.expect, "expect", 4)]
        outside = [r for r in regions if not (r["box"][0] >= x and r["box"][1] >= y and r["box"][0] + r["box"][2] <= x + w
                                              and r["box"][1] + r["box"][3] <= y + h)]
        if outside:
            findings.append(finding("WARN", "collateral-change", "pixels changed outside the area the revision was meant "
                                    "to touch; check each region", regions=outside[:20]))
    findings.append(finding("PASS", "judge-separately", "the difference shows where pixels changed, not whether the "
                            "change is better; look at before and after on their own at delivery size"))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    ns = argparse.Namespace
    rng = np.random.default_rng(9)
    base_pic = np.stack([cc.gaussian(rng.random((192, 256)), 2.0) for _ in range(3)], -1)
    base_pic = (base_pic - base_pic.min()) / (base_pic.max() - base_pic.min())
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        write_image(tmp / "a.png", base_pic, bits=16)
        noisy = np.clip(base_pic + rng.normal(0, 0.02, base_pic.shape), 0, 1)
        write_image(tmp / "b.png", noisy, bits=16)
        pb = dict(channels="rgb", space="encoded", data_range=1.0, region=None, mask=None, map=tmp / "err.png",
                  a_dir=None, b_dir=None, pattern="*.png", force=False)
        p = cmd_psnr(ns(a=tmp / "a.png", b=tmp / "b.png", **pb))
        a16, _ = read_image(tmp / "a.png")
        b16, _ = read_image(tmp / "b.png")
        expect = 10 * math.log10(1 / float(np.mean((a16 - b16) ** 2)))
        assert abs(p["psnr_db"] - expect) < 1e-3 and 33 < p["psnr_db"] < 35, p
        same = cmd_psnr(ns(a=tmp / "a.png", b=tmp / "a.png", **dict(pb, map=None)))
        assert same["psnr_db"] == "inf"
        results["psnr"] = p["psnr_db"]
        sb = dict(channels="luma", space="encoded", data_range=1.0, window="gaussian", size=None, sigma=1.5, ms=False,
                  map=None, a_dir=None, b_dir=None, pattern="*.png", force=False)
        s_same = cmd_ssim(ns(a=tmp / "a.png", b=tmp / "a.png", **sb))
        s_noisy = cmd_ssim(ns(a=tmp / "a.png", b=tmp / "b.png", **sb))
        blurred = np.stack([cc.gaussian(base_pic[..., c], 1.5) for c in range(3)], -1)
        write_image(tmp / "c.png", blurred, bits=16)
        s_blur = cmd_ssim(ns(a=tmp / "a.png", b=tmp / "c.png", **sb))
        assert abs(s_same["ssim"] - 1) < 1e-9 and s_noisy["ssim"] < 0.99 and s_blur["ssim"] < 0.95, (s_noisy, s_blur)
        ms = cmd_ssim(ns(a=tmp / "a.png", b=tmp / "c.png", **dict(sb, ms=True)))
        assert ms["scales_used"] == 5 and 0 < ms["ms_ssim"] < 1, ms
        results["ssim"] = {"noisy": s_noisy["ssim"], "blurred": s_blur["ssim"], "ms_ssim_blurred": ms["ms_ssim"]}
        # GGD fit recovers known shapes; AGGD sees asymmetry.
        for shape in (0.8, 2.0, 4.0):
            from scipy.stats import gennorm
            sample = gennorm.rvs(shape, size=200000, random_state=3)
            a_est, _ = ggd_fit(sample)
            assert abs(a_est - shape) < 0.05 * shape + 0.02, (shape, a_est)
        asym = np.concatenate([-np.abs(rng.normal(0, 0.5, 50000)), np.abs(rng.normal(0, 1.5, 50000))])
        _, eta, lv, rv = aggd_fit(asym)
        assert eta > 0 and rv > 4 * lv
        results["ggd_aggd_fits"] = "PASS"
        # NIQE from a pristine set: blur and noise both move the picture away from the clean statistics.
        clean_dir = tmp / "clean"
        clean_dir.mkdir()
        for i in range(4):
            pic = np.stack([cc.gaussian(np.random.default_rng(20 + i).random((288, 384)), 1.2)] * 3, -1)
            pic = (pic - pic.min()) / (pic.max() - pic.min())
            write_image(clean_dir / f"c{i}.png", pic)
        test = np.stack([cc.gaussian(np.random.default_rng(99).random((288, 384)), 1.2)] * 3, -1)
        test = (test - test.min()) / (test.max() - test.min())
        write_image(tmp / "t_clean.png", test)
        write_image(tmp / "t_blur.png", np.stack([cc.gaussian(test[..., 0], 2.0)] * 3, -1))
        write_image(tmp / "t_noise.png", np.clip(test + np.random.default_rng(5).normal(0, 0.08, test.shape), 0, 1))
        nb = dict(pristine_dir=clean_dir, model=None, model_out=tmp / "niqe.json", patch=96, pattern="*.png", input_dir=None,
                  force=False)
        n_clean = cmd_niqe(ns(input=tmp / "t_clean.png", **nb))["scores"][0]["niqe"]
        n_blur = cmd_niqe(ns(input=tmp / "t_blur.png", **dict(nb, pristine_dir=None, model=tmp / "niqe.json", model_out=None)))["scores"][0]["niqe"]
        n_noise = cmd_niqe(ns(input=tmp / "t_noise.png", **dict(nb, pristine_dir=None, model=tmp / "niqe.json", model_out=None)))["scores"][0]["niqe"]
        assert n_blur > n_clean and n_noise > n_clean, (n_clean, n_blur, n_noise)
        none = cmd_niqe(ns(input=tmp / "t_clean.png", **dict(nb, pristine_dir=None, model=None, model_out=None)))
        assert none["status"] == "NOT RUN"
        results["niqe"] = {"clean": n_clean, "blurred": n_blur, "noisy": n_noise}
        # BRISQUE: features always; the score only with a model (a two-vector toy model checks the arithmetic).
        br = cmd_brisque(ns(input=tmp / "t_clean.png", model=None))
        assert br["status"] == "NOT RUN" and len(br["features"]) == 36
        feats = np.array(list(br["features"].values()))
        toy = {"range": {"min": (feats - 1).tolist(), "max": (feats + 1).tolist()}, "support_vectors": [[0.0] * 36, [0.5] * 36],
               "dual_coef": [2.0, -1.0], "intercept": 10.0, "gamma": 0.1}
        (tmp / "toy.json").write_text(json.dumps(toy))
        bs = cmd_brisque(ns(input=tmp / "t_clean.png", model=tmp / "toy.json"))
        assert abs(bs["score"] - (2.0 - math.exp(-0.1 * 36 * 0.25) + 10.0)) < 1e-3, bs["score"]
        results["brisque"] = "PASS"
        # diff: a moved logo-sized patch is found, and a change outside the expected area is flagged.
        after = base_pic.copy()
        after[40:60, 50:90] = [0.9, 0.2, 0.1]
        after[150:155, 200:230] += 0.2
        write_image(tmp / "after.png", np.clip(after, 0, 1), bits=16)
        d = cmd_diff(ns(before=tmp / "a.png", after=tmp / "after.png", register="none", threshold=0.01, min_area=8,
                        sheet=tmp / "sheet.png", mask=tmp / "changed.png", expect="40,30,60,40", force=False))
        boxes = [r["box"] for r in d["regions"]]
        assert [50, 40, 40, 20] in boxes and any(f["code"] == "collateral-change" for f in d["findings"]), d
        results["diff"] = {"regions": len(boxes)}
        try:
            cmd_diff(ns(before=tmp / "a.png", after=tmp / "after.png", register="none", threshold=0.01, min_area=8,
                        sheet=tmp / "sheet.png", mask=None, expect=None, force=False))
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
    full = argparse.ArgumentParser(add_help=False)
    full.add_argument("--a", help="reference picture")
    full.add_argument("--b", help="picture under test")
    full.add_argument("--a-dir", help="reference frames (compared in sorted order)")
    full.add_argument("--b-dir", help="test frames")
    full.add_argument("--pattern", default="*.png")
    full.add_argument("--channels", default="luma", choices=["luma", "rgb", "rgba"])
    full.add_argument("--space", default="encoded", choices=["encoded", "linear"])
    full.add_argument("--data-range", type=float, default=1.0, help="value range (1.0 for code values in 0..1)")
    full.add_argument("--map", help="write the error or SSIM map")

    p = sub.add_parser("diff", parents=[common], help="where a revision changed pixels, with a review sheet")
    p.add_argument("--before", required=True)
    p.add_argument("--after", required=True)
    p.add_argument("--register", default="none", choices=["none", "translation"])
    p.add_argument("--threshold", type=float, default=0.008, help="largest channel difference that counts as unchanged")
    p.add_argument("--min-area", type=int, default=16, help="ignore changed regions smaller than this many pixels")
    p.add_argument("--expect", help="x,y,w,h the revision was meant to change; changes elsewhere are flagged")
    p.add_argument("--sheet", help="before, after, heat and checkerboard side by side")
    p.add_argument("--mask", help="white where pixels changed")

    p = sub.add_parser("psnr", parents=[common, full], help="peak signal-to-noise ratio with stated settings")
    p.add_argument("--region", help="x,y,w,h to measure inside")
    p.add_argument("--mask", help="measure only where this matte is white")

    p = sub.add_parser("ssim", parents=[common, full], help="SSIM or MS-SSIM with stated settings")
    p.add_argument("--window", default="gaussian", choices=["gaussian", "uniform"])
    p.add_argument("--size", type=int, help="window size (default 11 gaussian, 7 uniform)")
    p.add_argument("--sigma", type=float, default=1.5)
    p.add_argument("--ms", action="store_true", help="multi-scale SSIM")

    p = sub.add_parser("niqe", parents=[common], help="no-reference naturalness against a pristine model")
    p.add_argument("--input")
    p.add_argument("--input-dir", help="score every frame in this folder")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--pristine-dir", help="clean frames of the same kind of content to fit the model from")
    p.add_argument("--model", help="a model JSON written earlier with --model-out")
    p.add_argument("--model-out", help="save the fitted pristine model")
    p.add_argument("--patch", type=int, default=96)

    p = sub.add_parser("brisque", parents=[common], help="BRISQUE features, and a score when a model is given")
    p.add_argument("--input", required=True)
    p.add_argument("--model", help="trained regressor as JSON")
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
    try:
        if args.command in ("psnr", "ssim"):
            if not ((args.a and args.b) or (args.a_dir and args.b_dir)):
                raise ValueError("give --a and --b, or --a-dir and --b-dir")
        if args.command == "niqe" and not (args.input or args.input_dir):
            raise ValueError("give --input or --input-dir")
        report = {"diff": cmd_diff, "psnr": cmd_psnr, "ssim": cmd_ssim, "niqe": cmd_niqe,
                  "brisque": cmd_brisque}[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError, KeyError, np.linalg.LinAlgError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, getattr(args, "report", None), args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
