#!/usr/bin/env python3
"""Recover usable frames from degraded captures: model a blur and invert it four ways, reduce block and
ringing artefacts before anything magnifies them, fuse bracketed exposures into a display picture, merge an
aligned burst while rejecting motion, and prepare captured lettering for reading.

Subcommands:
  psf             build a point-spread function (gaussian, disk, motion, box) as .npy and preview, or estimate a
                  Gaussian blur's sigma from a straight edge inside --edge-region (edge spread to line spread).
  inverse         pseudo-inverse filter G / H where |H| > --threshold; frequencies the blur erased stay at zero.
  wiener          H* G / (|H|^2 + K), K the noise-to-signal power ratio (given, or from --noise-sigma).
  cls             constrained least squares: H* G / (|H|^2 + gamma |P|^2) with P the Laplacian; gamma is chosen so
                  the re-blurred result differs from the input by the measured noise (or given with --gamma).
  richardson-lucy iterative maximum-likelihood deconvolution for a known PSF, stopped after --iterations or when
                  the re-blurred residual reaches the noise level; reports the residual at every step.
  deblock         find the 8x8 block grid, smooth only boundary steps that sit between smooth sides (real edges
                  are left), then reduce ringing beside strong edges with an edge-preserving filter.
  fuse            Mertens exposure fusion of aligned brackets (contrast, saturation and well-exposedness weights,
                  blended band by band): a display picture, not scene radiance.
  burst           align a burst to a reference by phase correlation, then merge with per-pixel weights that fall
                  where a frame disagrees with the reference beyond the noise (moving subjects are not ghosted).
  text-prep       captured text: flatten uneven lighting, find and remove the skew, optionally rectify four
                  corners to a rectangle, denoise, then threshold (Otsu or Sauvola). Writes the binary for
                  extraction and a faithful greyscale for use as artwork.

Usage:
  restoration_ops.py psf --kind gaussian|disk|motion|box --size 15 [--sigma 2] [--radius 4] [--length 9 --angle 30]
      --out psf.npy [--preview psf.png]
  restoration_ops.py psf --estimate --input f.png --edge-region x,y,w,h
  restoration_ops.py inverse|wiener|cls|richardson-lucy --input blurred.png --psf psf.npy --out restored.png
      [--threshold 0.05] [--k 0.01 | --noise-sigma auto] [--gamma auto] [--iterations 30] [--pad reflect|none]
  restoration_ops.py deblock --input f.jpg --out o.png [--alpha 0.06 --beta 0.02] [--dering 0.6] [--reference clean.png]
  restoration_ops.py fuse --inputs a.png b.png c.png --out fused.png [--align]
  restoration_ops.py burst --inputs f1.png f2.png ... --out merged.png [--reference-index 0] [--reject 3.0]
  restoration_ops.py text-prep --input page.png --out binary.png [--faithful clean.png] [--method otsu|sauvola]
      [--max-skew 15] [--corners "x,y;x,y;x,y;x,y" --size WxH] [--light-text]
  restoration_ops.py --self-test
Restorations work on code values by default (--space linear for light). Requires numpy, Pillow and scipy.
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
from _comp_io import emit_json, finding, finite, overall, parse_floats, read_image, write_bytes, write_image  # noqa: E402

TOOL = "restoration_ops"


def load(path, space="encoded"):
    array, info = read_image(path)
    colour, alpha = cc.split_alpha(array)
    enc = "linear" if Path(path).suffix.lower() in (".npy", ".hdr") else "srgb"
    if space == "linear":
        colour = cc.to_linear(colour, enc)
    return colour, alpha, dict(info, path=str(path), encoding=enc, space=space)


def save(path, colour, alpha, info, force, sources):
    out = cc.from_linear(colour, info["encoding"]) if info.get("space") == "linear" else colour
    write_image(path, cc.join_alpha(out, alpha), bits=16 if info.get("bits") == 16 else 8, force=force, sources=sources)


def save_npy(path, array, force, sources=()):
    import io
    buf = io.BytesIO()
    np.save(buf, np.asarray(array, dtype=np.float64), allow_pickle=False)
    return write_bytes(path, buf.getvalue(), force, sources)


# ---------------------------------------------------------------- point-spread functions
def psf_kernel(kind, size, sigma=1.0, radius=3.0, length=9.0, angle=0.0):
    if size < 1 or size % 2 == 0:
        raise ValueError("--size must be a positive odd number")
    c = size // 2
    yy, xx = np.mgrid[-c:c + 1, -c:c + 1].astype(np.float64)
    if kind == "gaussian":
        k = np.exp(-(xx * xx + yy * yy) / (2 * sigma * sigma))
    elif kind == "disk":
        # Coverage of each pixel by the disk, from a 4x4 sub-pixel grid, so small radii are not blocky.
        sub = (np.arange(4) + 0.5) / 4 - 0.5
        k = sum((np.hypot(xx + dx, yy + dy) <= radius).astype(float) for dx in sub for dy in sub) / 16
    elif kind == "box":
        k = np.ones_like(xx)
    elif kind == "motion":
        # A line of `length` pixels at `angle` degrees, drawn with sub-pixel samples along it.
        t = np.linspace(-length / 2, length / 2, int(length * 8) + 1)
        k = np.zeros_like(xx)
        a = math.radians(angle)
        for s in t:
            px, py = s * math.cos(a) + c, -s * math.sin(a) + c
            x0, y0 = int(math.floor(px)), int(math.floor(py))
            fx, fy = px - x0, py - y0
            for yy_, xx_, wgt in ((y0, x0, (1 - fx) * (1 - fy)), (y0, x0 + 1, fx * (1 - fy)),
                                  (y0 + 1, x0, (1 - fx) * fy), (y0 + 1, x0 + 1, fx * fy)):
                if 0 <= yy_ < size and 0 <= xx_ < size:
                    k[yy_, xx_] += wgt
    else:
        raise ValueError("kind must be gaussian, disk, motion or box")
    if k.sum() <= 0:
        raise ValueError("the PSF is empty at this size")
    return k / k.sum()


def edge_sigma(plane, region):
    """Estimate a Gaussian blur from a straight edge: project pixels onto the edge normal, bin the edge spread
    function at quarter-pixel steps, differentiate to the line spread function, and take its spread."""
    x, y, w, h = [int(v) for v in region]
    patch = plane[y:y + h, x:x + w]
    gy, gx = np.gradient(patch)
    gxs, gys = float(gx.sum()), float(gy.sum())
    norm = math.hypot(gxs, gys)
    if norm < 1e-9:
        raise ValueError("no edge in --edge-region")
    nx, ny = gxs / norm, gys / norm
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    weight = np.hypot(gx, gy)
    cx, cy = float((xx * weight).sum() / weight.sum()), float((yy * weight).sum() / weight.sum())
    dist = (xx - cx) * nx + (yy - cy) * ny
    bins = np.round(dist * 4).astype(int)
    lo = bins.min()
    counts = np.bincount(bins.ravel() - lo)
    sums = np.bincount(bins.ravel() - lo, weights=patch.ravel())
    valid = counts > 0
    esf = sums[valid] / counts[valid]
    pos = (np.arange(len(counts))[valid] + lo) / 4.0
    lsf = np.abs(np.gradient(esf, pos))
    lsf = lsf / max(lsf.sum(), 1e-12)
    mean = float((pos * lsf).sum())
    spread = math.sqrt(max(float(((pos - mean) ** 2 * lsf).sum()), 0.0))
    return {"sigma_px": round(spread, 3), "edge_normal": [round(nx, 4), round(ny, 4)], "samples": int(valid.sum()),
            "note": "includes the camera's and the pixel's own spread; a sharp pixel edge alone measures about 0.3-0.5"}


def cmd_psf(args):
    if args.estimate:
        colour, _, info = load(args.input, args.space)
        plane = colour.mean(axis=-1)
        region = parse_floats(args.edge_region, "edge region", 4)
        return {"tool": TOOL, "operation": "psf estimate", "input": info, **edge_sigma(plane, region), "status": "PASS"}
    k = psf_kernel(args.kind, int(args.size), args.sigma, args.radius, args.length, args.angle)
    save_npy(args.out, k, args.force)
    report = {"tool": TOOL, "operation": "psf", "kind": args.kind, "size": int(args.size), "output": str(args.out)}
    if args.preview:
        write_image(args.preview, (k / k.max())[..., None], bits=16, force=args.force)
        report["preview"] = str(args.preview)
    report["status"] = "PASS"
    return report


# ---------------------------------------------------------------- frequency-domain restoration
def otf(psf, shape):
    """Transfer function of a centred PSF for an image of `shape` (PSF centre moved to the origin)."""
    pad = np.zeros(shape)
    kh, kw = psf.shape
    pad[:kh, :kw] = psf
    pad = np.roll(pad, (-(kh // 2), -(kw // 2)), axis=(0, 1))
    return np.fft.fft2(pad)


LAPLACIAN = np.array([[0, -1, 0], [-1, 4, -1], [0, -1, 0]], dtype=np.float64)


def deconvolve(plane, psf, method, threshold=0.05, k=0.01, gamma=0.01, pad=0):
    """One plane through a frequency-domain inverse. Mirrored margins of `pad` pixels reduce the wrap-around
    ringing that circular convolution assumes."""
    p = np.pad(plane, pad, mode="symmetric") if pad else plane
    g = np.fft.fft2(p)
    h = otf(psf, p.shape)
    mag2 = np.abs(h) ** 2
    if method == "inverse":
        safe = np.abs(h) > threshold
        f = np.where(safe, g / np.where(safe, h, 1.0), 0.0)
        info = {"frequencies_not_inverted": round(float(1 - safe.mean()), 5)}
    elif method == "wiener":
        f = np.conj(h) * g / (mag2 + k)
        info = {"k": k}
    elif method == "cls":
        lap = otf(LAPLACIAN, p.shape)
        f = np.conj(h) * g / (mag2 + gamma * np.abs(lap) ** 2)
        info = {"gamma": gamma}
    else:
        raise ValueError(method)
    out = np.real(np.fft.ifft2(f))
    return (out[pad:-pad, pad:-pad] if pad else out), info


def reblur(plane, psf, pad=0):
    """The blur model the deconvolution inverts: circular convolution after the same mirrored margins."""
    p = np.pad(plane, pad, mode="symmetric") if pad else plane
    out = np.real(np.fft.ifft2(np.fft.fft2(p) * otf(psf, p.shape)))
    return out[pad:-pad, pad:-pad] if pad else out


def cls_auto_gamma(plane, psf, sigma, pad):
    """Bisection on log10(gamma) in -8..2 so the re-blurred estimate leaves a residual with the noise's own RMS
    (the residual grows with gamma). Returns (gamma, residual RMS); when the residual cannot reach the noise
    level inside that range the returned residual says so."""
    lo, hi = -8.0, 2.0
    best = None
    for _ in range(30):
        mid = (lo + hi) / 2
        est, _ = deconvolve(plane, psf, "cls", gamma=10 ** mid, pad=pad)
        rms = float(np.sqrt(np.mean((reblur(est, psf, pad) - plane) ** 2)))
        best = (10 ** mid, rms)
        if rms > sigma:
            hi = mid
        else:
            lo = mid
    return best


def richardson_lucy(plane, psf, iterations, stop_sigma=None, eps=1e-12, pad=0):
    """f <- f * (psf_mirror (x) (g / (psf (x) f))), starting from a flat 0.5 as scikit-image does."""
    from scipy.signal import fftconvolve
    g = np.pad(plane, pad, mode="symmetric") if pad else plane.copy()
    f = np.full(g.shape, 0.5)
    mirror = psf[::-1, ::-1]
    history = []
    for i in range(int(iterations)):
        conv = fftconvolve(f, psf, mode="same")
        ratio = np.where(conv < eps, 0.0, g / np.where(conv < eps, 1.0, conv))
        f = f * fftconvolve(ratio, mirror, mode="same")
        resid = float(np.sqrt(np.mean((fftconvolve(f, psf, mode="same") - g) ** 2)))
        history.append(round(resid, 6))
        if stop_sigma is not None and resid <= stop_sigma:
            break
    out = f[pad:-pad, pad:-pad] if pad else f
    return out, history


def cmd_deconvolve(args):
    colour, alpha, info = load(args.input, args.space)
    psf = np.load(args.psf, allow_pickle=False).astype(np.float64)
    if psf.ndim != 2 or psf.shape[0] % 2 == 0 or psf.shape[0] != psf.shape[1]:
        raise ValueError("--psf must be a square .npy kernel with odd size")
    psf = psf / psf.sum()
    pad = psf.shape[0] * 2 if args.pad == "reflect" else 0
    method = args.command
    noise = None
    if args.noise_sigma not in (None, "auto"):
        noise = finite(float(args.noise_sigma), "noise sigma", 0)
    elif args.noise_sigma == "auto":
        noise = float(np.median([cc.sigma_mad(colour[..., c]) for c in range(colour.shape[-1])]))
    out, details, unreached = [], [], []
    for c in range(colour.shape[-1]):
        plane = colour[..., c]
        if method == "richardson-lucy":
            if plane.min() < 0:
                raise ValueError("Richardson-Lucy needs non-negative values")
            est, hist = richardson_lucy(plane, psf, args.iterations, noise if args.stop_at_noise else None, pad=pad)
            details.append({"iterations_run": len(hist), "residual_rms_first_last": [hist[0], hist[-1]]})
        elif method == "cls":
            if args.gamma == "auto":
                if noise is None:
                    raise ValueError("--gamma auto needs --noise-sigma (a value or auto)")
                gamma, rms = cls_auto_gamma(plane, psf, max(noise, 1e-4), pad)
                details.append({"gamma": gamma, "residual_rms": round(rms, 6)})
                if abs(rms - max(noise, 1e-4)) > 0.25 * max(noise, 1e-4):
                    unreached.append(c)
            else:
                gamma = finite(float(args.gamma), "gamma", 0)
            est, _ = deconvolve(plane, psf, "cls", gamma=gamma, pad=pad)
            if args.gamma != "auto":
                details.append({"gamma": gamma})
        elif method == "wiener":
            k = finite(args.k, "k", 0) if args.k is not None else (noise ** 2 / max(float(plane.var()), 1e-12) if noise else 0.01)
            est, d = deconvolve(plane, psf, "wiener", k=k, pad=pad)
            details.append(d)
        else:
            est, d = deconvolve(plane, psf, "inverse", threshold=finite(args.threshold, "threshold", 1e-9), pad=pad)
            details.append(d)
        out.append(est)
    result = np.stack(out, -1)
    save(args.out, result, alpha, info, args.force, [args.input])
    ringing = float(np.mean(np.abs(result - np.clip(result, 0, 1)) > 0))
    findings = []
    if ringing > 0.01:
        findings.append(finding("WARN", "overshoot", "over 1% of values left 0..1: ringing or amplified noise. Use wiener "
                                "or cls, raise the regularisation, or check the PSF", fraction=round(ringing, 4)))
    if unreached:
        findings.append(finding("WARN", "gamma-not-matched", "the re-blurred result could not be brought to the noise level "
                                "with gamma in 1e-8..100: the PSF or the noise estimate does not fit this picture",
                                channels=unreached))
    report = {"tool": TOOL, "operation": method, "input": info, "psf": str(args.psf), "output": str(args.out),
              "pad": args.pad, "noise_sigma": noise, "per_channel": details,
              "out_of_range_fraction": round(ringing, 5),
              "note": "restoration cannot recreate frequencies the blur erased; check fine detail against the source"}
    if args.reference:
        ref, _, _ = load(args.reference, args.space)
        report["psnr_blurred_db"] = round(cc.psnr(colour, ref), 3)
        report["psnr_restored_db"] = round(cc.psnr(np.clip(result, 0, 1), ref), 3)
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- deblocking
def blockiness(plane, axis, period=8, cap=0.06):
    """Mean step across each candidate grid line over the mean step elsewhere, for offsets 0..period-1. Only
    steps below `cap` count: block artefacts are small steps, and a few strong real edges that happen to share
    a column would otherwise outvote the grid."""
    steps = np.abs(np.diff(plane, axis=axis))
    small = steps < cap
    d = np.where(small, steps, 0.0).sum(axis=1 - axis) / np.maximum(small.sum(axis=1 - axis), 1)
    ratios = []
    for off in range(period):
        on = d[off::period]
        off_mask = np.ones(len(d), bool)
        off_mask[off::period] = False
        ratios.append(float(on.mean() / max(d[off_mask].mean(), 1e-12)))
    return int(np.argmax(ratios)), ratios


def deblock_plane(plane, ox, oy, alpha, beta, period=8):
    """Smooth each boundary step that sits between smooth sides: the step is spread over two pixels each side.
    A step larger than alpha, or a side busier than beta, is treated as a real edge and kept."""
    out = plane.copy()
    for axis, off in ((1, ox), (0, oy)):
        a = np.moveaxis(out, axis, 0)
        n = a.shape[0]
        for b in range(off, n - 1, period):
            if b - 1 < 0 or b + 2 >= n:
                continue
            p1, p0, q0, q1 = a[b - 1], a[b], a[b + 1], a[b + 2]
            step = q0 - p0
            smooth = (np.abs(step) < alpha) & (np.abs(p0 - p1) < beta) & (np.abs(q1 - q0) < beta)
            corr = np.where(smooth, step, 0.0)
            a[b - 1] = p1 + corr / 8
            a[b] = p0 + corr * 3 / 8
            a[b + 1] = q0 - corr * 3 / 8
            a[b + 2] = q1 - corr / 8
        out = np.moveaxis(a, 0, axis)
    return out


def cmd_deblock(args):
    colour, alpha, info = load(args.input, args.space)
    grey = colour.mean(axis=-1)
    a, b = finite(args.alpha, "alpha", 0), finite(args.beta, "beta", 0)
    ox, rxs = blockiness(grey, 1, cap=max(a, 1e-3))
    oy, rys = blockiness(grey, 0, cap=max(a, 1e-3))
    rx, ry = rxs[ox], rys[oy]
    out = np.stack([deblock_plane(colour[..., c], ox, oy, a, b) for c in range(colour.shape[-1])], -1)
    dering = finite(args.dering, "dering", 0, 1)
    if dering > 0:
        import denoise_filters as dn
        gy, gx = np.gradient(cc.gaussian(out.mean(axis=-1), 1.0))
        grad = np.hypot(gx, gy)
        strong = grad > np.percentile(grad, 97)
        near = (cc.box(strong.astype(float), 4) > 0) & ~strong
        smoothed = dn.bilateral(out, 2, 1.5, 30.0)
        out = np.where(near[..., None], (1 - dering) * out + dering * smoothed, out)
    save(args.out, out, alpha, info, args.force, [args.input])
    after_x = blockiness(out.mean(axis=-1), 1, cap=max(a, 1e-3))[1][ox]            # measured on the same grid
    after_y = blockiness(out.mean(axis=-1), 0, cap=max(a, 1e-3))[1][oy]
    report = {"tool": TOOL, "operation": "deblock", "input": info, "output": str(args.out),
              "grid_offset_xy": [ox, oy], "blockiness_before_xy": [round(rx, 3), round(ry, 3)],
              "blockiness_after_xy": [round(after_x, 3), round(after_y, 3)], "alpha": a, "beta": b, "dering": dering}
    findings = []
    if max(rx, ry) < 1.15:
        findings.append(finding("WARN", "no-block-grid", "no 8-pixel grid stands out: the picture may not be block-coded, "
                                "or it was resized after coding; deblocking may only soften it"))
    if args.reference:
        ref, _, _ = load(args.reference, args.space)
        report["psnr_before_db"] = round(cc.psnr(colour, ref), 3)
        report["psnr_after_db"] = round(cc.psnr(out, ref), 3)
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- exposure fusion
def mertens_weights(code, wc=1.0, ws=1.0, we=1.0):
    """Contrast |Laplacian of grey|, saturation (std of R, G, B) and well-exposedness
    prod_c exp(-(v - 0.5)^2 / 0.08), each raised to its exponent and multiplied (Mertens, Kautz, Van Reeth)."""
    grey = code @ np.array([0.299, 0.587, 0.114])
    contrast = np.abs(cc.correlate2d(grey, [[0, 1, 0], [1, -4, 1], [0, 1, 0]], mode="mirror"))
    mean = code.mean(axis=-1, keepdims=True)
    saturation = np.sqrt(((code - mean) ** 2).sum(axis=-1))
    well = np.exp(-((code - 0.5) ** 2) / 0.08).prod(axis=-1)
    return contrast ** wc * saturation ** ws * well ** we + 1e-12


def fuse_codes(codes, wc=1.0, ws=1.0, we=1.0):
    weights = [mertens_weights(c, wc, ws, we) for c in codes]
    total = np.sum(weights, axis=0)
    weights = [w / total for w in weights]
    h, w = codes[0].shape[:2]
    levels = int(math.log(min(h, w)) / math.log(2))
    result = None
    for code, weight in zip(codes, weights):
        g_img, g_w = [code], [weight]
        for _ in range(levels):
            g_img.append(cc.pyr_down(g_img[-1]))
            g_w.append(cc.pyr_down(g_w[-1]))
        lap = [g_img[k] - cc.pyr_up(g_img[k + 1], g_img[k].shape) for k in range(levels)] + [g_img[-1]]
        blended = [b * wt[..., None] for b, wt in zip(lap, g_w)]
        result = blended if result is None else [r + b for r, b in zip(result, blended)]
    out = result[-1]
    for k in range(levels - 1, -1, -1):
        out = result[k] + cc.pyr_up(out, result[k].shape)
    return out, weights


def align_to(reference, frames):
    """Phase-correlate each frame's luma against the reference and shift it onto the reference."""
    ref_l = reference.mean(axis=-1)
    aligned, shifts = [], []
    for f in frames:
        dx, dy, peak = cc.phase_correlate(ref_l, f.mean(axis=-1))
        aligned.append(cc.shift_image(f, -dx, -dy, order=3, boundary="edge"))
        shifts.append({"dx": round(dx, 3), "dy": round(dy, 3), "peak": round(peak, 3)})
    return aligned, shifts


def cmd_fuse(args):
    loaded = [load(p, "encoded") for p in args.inputs]
    codes = [np.repeat(c, 3, -1) if c.shape[-1] == 1 else c[..., :3] for c, _, _ in loaded]
    if len(codes) < 2 or any(c.shape != codes[0].shape for c in codes):
        raise ValueError("fuse needs two or more inputs of the same size")
    shifts = None
    if args.align:
        mid = len(codes) // 2
        codes, shifts = align_to(codes[mid], codes)
    fused, weights = fuse_codes(codes, args.contrast_weight, args.saturation_weight, args.exposure_weight)
    over = float(np.mean(np.any((fused < 0) | (fused > 1), axis=-1)))
    write_image(args.out, np.clip(fused, 0, 1), bits=16 if args.bits == 16 else 8, force=args.force, sources=args.inputs)
    dominant = np.stack(weights).argmax(axis=0)
    findings = []
    if over > 0.01:
        findings.append(finding("WARN", "overshoot", "pyramid blending pushed over 1% of pixels out of range (clipped); "
                                "lower the contrast exponent or check alignment", fraction=round(over, 4)))
    return {"tool": TOOL, "operation": "fuse", "inputs": [str(p) for p in args.inputs], "output": str(args.out),
            "alignment": shifts, "mean_weight": [round(float(w.mean()), 4) for w in weights],
            "dominant_fraction": [round(float(np.mean(dominant == i)), 4) for i in range(len(codes))],
            "out_of_range_before_clip": round(over, 5),
            "note": "a display picture made from well-exposed parts; it is not radiance and should not be lit or graded as light",
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- burst merge
def cmd_burst(args):
    loaded = [load(p, args.space) for p in args.inputs]
    frames = [c for c, _, _ in loaded]
    if len(frames) < 2 or any(f.shape != frames[0].shape for f in frames):
        raise ValueError("burst needs two or more frames of the same size")
    ref_i = int(args.reference_index)
    ref = frames[ref_i]
    aligned, shifts = align_to(ref, frames)
    sigma = max(float(np.median([cc.sigma_mad(ref[..., c]) for c in range(ref.shape[-1])])), 1e-4)
    k = finite(args.reject, "reject", 0.5)
    num = np.zeros_like(ref)
    den = np.zeros(ref.shape[:2])
    rejected = []
    for i, f in enumerate(aligned):
        diff = cc.gaussian(np.abs(f - ref).mean(axis=-1), 1.0)
        # Where nothing moved, two noisy frames differ by about 1.13 sigma on average (the mean absolute value of
        # a difference of two noises); exp(-(diff / (k sigma))^2) keeps such pixels near full weight (0.87 for
        # k = 3) and drops pixels that disagree by several noise levels, which is motion or misalignment.
        wgt = np.exp(-(diff / (k * sigma)) ** 2) if i != ref_i else np.ones_like(diff)
        num += f * wgt[..., None]
        den += wgt
        rejected.append(round(float(np.mean(wgt < 0.5)), 4))
    merged = num / den[..., None]
    alpha, info = loaded[ref_i][1], loaded[ref_i][2]
    save(args.out, merged, alpha, info, args.force, args.inputs)
    noise_after = float(np.median([cc.sigma_mad(merged[..., c]) for c in range(merged.shape[-1])]))
    findings = []
    if any(s["peak"] < 0.05 for s in shifts):
        findings.append(finding("WARN", "weak-alignment", "a frame's phase correlation peak is weak: large motion, blur or "
                                "rotation; check that frame's alignment before trusting the merge"))
    return {"tool": TOOL, "operation": "burst", "inputs": [str(p) for p in args.inputs], "output": str(args.out),
            "reference_index": ref_i, "shifts": shifts, "rejected_fraction_per_frame": rejected,
            "noise_sigma_reference": round(sigma, 6), "noise_sigma_merged": round(noise_after, 6),
            "noise_reduction_factor": round(sigma / max(noise_after, 1e-9), 3),
            "ideal_factor_for_static_scene": round(math.sqrt(len(frames)), 3),
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- captured text
def otsu(values, bins=256):
    """Otsu's threshold over `bins` bins spanning the data range (the between-class variance maximum)."""
    hist, edges = np.histogram(values.ravel(), bins=bins, range=(float(values.min()), float(values.max())))
    centres = (edges[:-1] + edges[1:]) / 2
    hist = hist.astype(np.float64)
    w1 = np.cumsum(hist)
    w2 = np.cumsum(hist[::-1])[::-1]
    m1 = np.cumsum(hist * centres) / np.maximum(w1, 1e-12)
    m2 = (np.cumsum((hist * centres)[::-1]) / np.maximum(w2[::-1], 1e-12))[::-1]
    between = w1[:-1] * w2[1:] * (m1[:-1] - m2[1:]) ** 2
    return float(centres[int(np.argmax(between))])


def sauvola(plane, window=25, k=0.2, r=0.5):
    """Local threshold m (1 + k (s / r - 1)) from the mean and standard deviation in a window."""
    from scipy.ndimage import uniform_filter
    if window % 2 == 0:
        raise ValueError("--window must be odd")
    mean = uniform_filter(plane, size=window, mode="mirror")
    sq = uniform_filter(plane * plane, size=window, mode="mirror")
    std = np.sqrt(np.maximum(sq - mean * mean, 0.0))
    return mean * (1 + k * (std / r - 1))


def skew_angle(ink, max_skew=15.0):
    """Angle (degrees, positive counter-clockwise) that makes text lines horizontal: the rotation whose row
    sums of ink vary most. Coarse 1-degree search, then 0.1-degree refinement."""
    from scipy.ndimage import rotate

    def score(a, img):
        r = rotate(img.astype(np.float64), a, reshape=False, order=1, mode="constant")
        return float(np.var(r.sum(axis=1)))
    small = ink[::2, ::2] if min(ink.shape) > 400 else ink
    coarse = max(np.arange(-max_skew, max_skew + 0.5, 1.0), key=lambda a: score(a, small))
    fine = max(np.arange(coarse - 1.0, coarse + 1.05, 0.1), key=lambda a: score(a, ink))
    return round(float(fine), 2)


def cmd_text_prep(args):
    from scipy.ndimage import grey_closing, grey_opening, median_filter, rotate
    colour, _, info = load(args.input, "encoded")
    grey = colour.mean(axis=-1) if colour.shape[-1] == 1 else colour[..., :3] @ np.array([0.299, 0.587, 0.114])
    dark_text = not args.light_text
    radius = int(args.background_radius)
    size = 2 * radius + 1
    background = grey_closing(grey, size=(size, size)) if dark_text else grey_opening(grey, size=(size, size))
    if dark_text:
        flat = np.clip(grey / np.maximum(background, 1e-3), 0, 1)
    else:
        flat = 1 - np.clip((1 - grey) / np.maximum(1 - background, 1e-3), 0, 1)
    angle = None
    if args.corners:
        pts = [parse_floats(p, "corner", 2) for p in args.corners.split(";")]
        if len(pts) != 4:
            raise ValueError("--corners needs four points: top-left;top-right;bottom-right;bottom-left")
        w, h = [int(v) for v in args.size.lower().split("x")]
        target = [(0, 0), (w - 1, 0), (w - 1, h - 1), (0, h - 1)]
        hmat = cc.homography_dlt(pts, target)
        flat = cc.warp_matrix(flat, hmat, (w, h), order=3, boundary="edge")
    else:
        ink = (flat < otsu(flat)) if dark_text else (flat > otsu(flat))
        angle = skew_angle(ink, finite(args.max_skew, "max skew", 0, 45))
        if abs(angle) >= 0.05:
            flat = rotate(flat, angle, reshape=False, order=3, mode="nearest")
    flat = np.clip(median_filter(flat, size=3, mode="nearest"), 0, 1)
    if args.method == "otsu":
        t = otsu(flat)
        binary = flat > t if dark_text else flat < t
        threshold = round(t, 4)
    else:
        t = sauvola(flat, int(args.window), finite(args.k, "k", 0, 1))
        binary = flat > t if dark_text else flat < t
        threshold = "local (Sauvola)"
    write_image(args.out, binary.astype(np.float64)[..., None], force=args.force, sources=[args.input])
    report = {"tool": TOOL, "operation": "text-prep", "input": info, "output": str(args.out), "polarity": "dark text" if dark_text else "light text",
              "skew_corrected_deg": angle, "rectified": bool(args.corners), "method": args.method, "threshold": threshold,
              "ink_fraction": round(float(np.mean(~binary)), 4)}
    if args.faithful:
        write_image(args.faithful, flat[..., None], bits=16, force=args.force, sources=[args.input])
        report["faithful"] = str(args.faithful)
    findings = []
    if report["ink_fraction"] > 0.5:
        findings.append(finding("WARN", "polarity", "more than half the page came out as ink: the polarity is probably "
                                "wrong; try --light-text (or the reverse)"))
    report["note"] = ("the binary is for reading and extraction; use the faithful greyscale (or the source) as artwork, "
                      "and check every character against the source before it appears on screen")
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    from scipy.signal import fftconvolve
    results = {}
    rng = np.random.default_rng(17)
    yy, xx = np.mgrid[0:96, 0:96].astype(np.float64)
    sharp = 0.2 + 0.6 * ((xx // 12 + yy // 12) % 2) * ((xx > 10) & (xx < 86) & (yy > 10) & (yy < 86))
    sharp = sharp + 0.1 * (np.hypot(xx - 48, yy - 48) < 9)
    psf = psf_kernel("gaussian", 15, sigma=2.0)
    blurred = fftconvolve(np.pad(sharp, 15, mode="symmetric"), psf, mode="same")[15:-15, 15:-15]
    noisy = blurred + rng.normal(0, 0.005, blurred.shape)
    base = cc.psnr(noisy, sharp)
    scores = {"blurred": round(base, 2)}
    w, _ = deconvolve(noisy, psf, "wiener", k=0.002, pad=30)
    scores["wiener"] = round(cc.psnr(w, sharp), 2)
    gamma, _ = cls_auto_gamma(noisy, psf, 0.005, 30)
    c, _ = deconvolve(noisy, psf, "cls", gamma=gamma, pad=30)
    scores["cls_auto"] = round(cc.psnr(c, sharp), 2)
    r, hist = richardson_lucy(np.clip(noisy, 0, None), psf, 30, pad=30)
    scores["richardson_lucy"] = round(cc.psnr(r, sharp), 2)
    inv, info = deconvolve(noisy, psf, "inverse", threshold=0.1, pad=30)
    scores["inverse"] = round(cc.psnr(inv, sharp), 2)
    assert scores["wiener"] > base + 1 and scores["cls_auto"] > base + 1 and scores["richardson_lucy"] > base + 1, scores
    assert hist[-1] < hist[0] and info["frequencies_not_inverted"] > 0
    results["deconvolution_psnr_db"] = scores
    # PSF from an edge: a step blurred with sigma 2 measures close to 2.
    step = (xx > 48).astype(float)
    est = edge_sigma(fftconvolve(np.pad(step, 15, mode="edge"), psf, mode="same")[15:-15, 15:-15], (30, 20, 36, 50))
    assert abs(est["sigma_px"] - 2.0) < 0.35, est
    results["edge_sigma"] = est["sigma_px"]
    # Deblocking: a real JPEG at low quality gets closer to the original.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        from PIL import Image
        smooth = np.clip(0.5 + 0.3 * np.sin(xx / 13) * np.cos(yy / 17) + 0.15 * (xx / 96), 0, 1)
        rgb = np.round(np.stack([smooth, smooth * 0.9, 1 - smooth * 0.5], -1) * 255).astype(np.uint8)
        Image.fromarray(rgb).save(tmp / "orig.png")
        Image.fromarray(rgb).save(tmp / "low.jpg", quality=12)
        ns = argparse.Namespace
        d = cmd_deblock(ns(input=tmp / "low.jpg", out=tmp / "deblocked.png", alpha=0.06, beta=0.02, dering=0.0,
                           reference=tmp / "orig.png", space="encoded", force=False))
        assert d["psnr_after_db"] > d["psnr_before_db"] and max(d["blockiness_after_xy"]) < max(d["blockiness_before_xy"]), d
        results["deblock"] = {"psnr_before": d["psnr_before_db"], "psnr_after": d["psnr_after_db"],
                              "grid": d["grid_offset_xy"]}
        # Burst: shifted noisy copies with a moving square merge to lower noise without a ghost.
        clean = np.stack([sharp] * 3, -1)
        paths = []
        for i, (dx, dy) in enumerate([(0, 0), (1.5, -0.75), (-2.25, 1.0), (0.5, 2.0)]):
            frame = cc.shift_image(clean, dx, dy, order=3, boundary="edge")
            frame[60 + i * 4:70 + i * 4, 20:30] = 0.95                      # a subject that moves
            frame = frame + rng.normal(0, 0.03, frame.shape)
            write_image(tmp / f"b{i}.png", np.clip(frame, 0, 1), bits=16)
            paths.append(tmp / f"b{i}.png")
        b = cmd_burst(ns(inputs=paths, out=tmp / "merged.png", reference_index=0, reject=3.0, space="encoded", force=False))
        true = [(1.5, -0.75), (-2.25, 1.0), (0.5, 2.0)]
        for s, (tx, ty) in zip(b["shifts"][1:], true):
            assert abs(s["dx"] - tx) < 0.2 and abs(s["dy"] - ty) < 0.2, b["shifts"]
        merged, _ = read_image(tmp / "merged.png")
        assert b["noise_reduction_factor"] > 1.5, b
        assert merged[62:68, 22:28].mean() > 0.85                          # the reference's square is not washed out
        results["burst"] = {"noise_reduction": b["noise_reduction_factor"], "rejected": b["rejected_fraction_per_frame"]}
        # Fusion: dark and bright brackets fuse to a picture with detail from both ends.
        # A coloured, textured scene (grey or flat brackets would give every bracket the same weight).
        scene = np.stack([0.02 + 1.4 * smooth ** 2 * (0.6 + 0.5 * sharp), 0.02 + 1.1 * smooth ** 2.2 + 0.2 * sharp,
                          0.05 + 0.9 * smooth * (0.5 + sharp)], -1)
        brackets = []
        for i, gain in enumerate((0.3, 1.0, 3.0)):
            write_image(tmp / f"e{i}.png", np.clip(cc.srgb_encode(np.clip(scene * gain, 0, 1)), 0, 1))
            brackets.append(tmp / f"e{i}.png")
        f = cmd_fuse(ns(inputs=brackets, out=tmp / "fused.png", align=False, contrast_weight=1.0, saturation_weight=1.0,
                        exposure_weight=1.0, bits=8, force=False))
        fused, _ = read_image(tmp / "fused.png")
        assert 0.25 < fused.mean() < 0.75 and min(f["mean_weight"]) > 0.005, f
        assert sum(d > 0.05 for d in f["dominant_fraction"]) >= 2, f              # more than one bracket contributes
        assert f["mean_weight"][2] == min(f["mean_weight"]), f                   # the mostly clipped bracket counts least
        results["fuse"] = {"mean_weight": f["mean_weight"], "dominant_fraction": f["dominant_fraction"]}
        # Text: skew removed and the lettering recovered under uneven light.
        from PIL import ImageDraw, ImageFont
        page = Image.new("L", (360, 200), 235)
        draw = ImageDraw.Draw(page)
        try:
            font = ImageFont.load_default(size=26)
        except TypeError:
            font = ImageFont.load_default()
        for row, line in enumerate(("Compositing reads", "text from frames", "of moving pictures.")):
            draw.text((20, 25 + row * 50), line, fill=25, font=font)
        clean_text = np.asarray(page, dtype=np.float64) / 255
        tilted = np.asarray(page.rotate(4.0, resample=Image.BICUBIC, fillcolor=235), dtype=np.float64) / 255
        lit = np.clip(tilted * (0.65 + 0.35 * (np.arange(360)[None, :] / 360)), 0, 1)        # light falls off to the left
        lit = np.clip(lit + rng.normal(0, 0.02, lit.shape), 0, 1)
        write_image(tmp / "page.png", lit[..., None])
        t = cmd_text_prep(ns(input=tmp / "page.png", out=tmp / "page_bin.png", faithful=None, method="sauvola", window=25,
                             k=0.2, max_skew=10.0, corners=None, size=None, light_text=False, background_radius=15,
                             force=False))
        assert abs(t["skew_corrected_deg"] + 4.0) < 0.3, t          # turned 4 degrees anticlockwise, so -4 undoes it
        binary, _ = read_image(tmp / "page_bin.png")
        truth = clean_text > 0.5
        agree = float(np.mean((binary[..., 0] > 0.5) == truth))
        assert agree > 0.95, agree
        results["text_prep"] = {"skew": t["skew_corrected_deg"], "agreement_with_clean": round(agree, 4)}
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--space", default="encoded", choices=["encoded", "linear"])
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    p = sub.add_parser("psf", parents=[common])
    p.add_argument("--kind", default="gaussian", choices=["gaussian", "disk", "motion", "box"])
    p.add_argument("--size", type=int, default=15)
    p.add_argument("--sigma", type=float, default=2.0)
    p.add_argument("--radius", type=float, default=4.0)
    p.add_argument("--length", type=float, default=9.0)
    p.add_argument("--angle", type=float, default=0.0, help="motion direction in degrees, counter-clockwise from +x")
    p.add_argument("--out", help="PSF as .npy")
    p.add_argument("--preview")
    p.add_argument("--estimate", action="store_true", help="estimate a Gaussian sigma from an edge instead")
    p.add_argument("--input")
    p.add_argument("--edge-region", help="x,y,w,h around one straight edge")
    for name in ("inverse", "wiener", "cls", "richardson-lucy"):
        p = sub.add_parser(name, parents=[common])
        p.add_argument("--input", required=True)
        p.add_argument("--psf", required=True, help="square odd-sized kernel as .npy (see psf)")
        p.add_argument("--out", required=True)
        p.add_argument("--threshold", type=float, default=0.05, help="inverse: smallest |H| inverted")
        p.add_argument("--k", type=float, help="wiener: noise-to-signal power ratio")
        p.add_argument("--noise-sigma", help="noise sigma in code values, or auto")
        p.add_argument("--gamma", default="auto", help="cls: regularisation weight, or auto (needs --noise-sigma)")
        p.add_argument("--iterations", type=int, default=30, help="richardson-lucy")
        p.add_argument("--stop-at-noise", action="store_true", help="richardson-lucy: stop when the residual reaches the noise")
        p.add_argument("--pad", default="reflect", choices=["reflect", "none"])
        p.add_argument("--reference", help="known sharp picture, to score the result")
    p = sub.add_parser("deblock", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--alpha", type=float, default=0.06, help="largest boundary step treated as an artefact")
    p.add_argument("--beta", type=float, default=0.02, help="largest step beside the boundary for a smooth side")
    p.add_argument("--dering", type=float, default=0.5, help="0..1 strength of edge-preserving smoothing beside edges")
    p.add_argument("--reference")
    p = sub.add_parser("fuse", parents=[common])
    p.add_argument("--inputs", nargs="+", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--align", action="store_true", help="phase-correlate to the middle bracket first")
    p.add_argument("--contrast-weight", type=float, default=1.0)
    p.add_argument("--saturation-weight", type=float, default=1.0)
    p.add_argument("--exposure-weight", type=float, default=1.0)
    p.add_argument("--bits", type=int, default=8, choices=[8, 16])
    p = sub.add_parser("burst", parents=[common])
    p.add_argument("--inputs", nargs="+", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--reference-index", type=int, default=0)
    p.add_argument("--reject", type=float, default=3.0, help="disagreement, in noise sigmas, that starts rejection")
    p = sub.add_parser("text-prep", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True, help="binary for reading and extraction")
    p.add_argument("--faithful", help="normalised, deskewed greyscale for use as artwork")
    p.add_argument("--method", default="sauvola", choices=["otsu", "sauvola"])
    p.add_argument("--window", type=int, default=25)
    p.add_argument("--k", type=float, default=0.2)
    p.add_argument("--max-skew", type=float, default=15.0)
    p.add_argument("--corners", help="top-left;top-right;bottom-right;bottom-left as x,y pairs")
    p.add_argument("--size", help="WxH of the rectified page (with --corners)")
    p.add_argument("--light-text", action="store_true", help="light lettering on a dark ground")
    p.add_argument("--background-radius", type=int, default=15, help="larger than the thickest stroke")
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
    if args.command == "psf" and not (args.estimate and args.input and args.edge_region) and not (not args.estimate and args.out):
        parser.error("psf needs --out, or --estimate with --input and --edge-region")
    if args.command == "text-prep" and args.corners and not args.size:
        parser.error("--corners needs --size")
    try:
        handler = {"psf": cmd_psf, "deblock": cmd_deblock, "fuse": cmd_fuse, "burst": cmd_burst,
                   "text-prep": cmd_text_prep}.get(args.command, cmd_deconvolve)
        report = handler(args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.report, args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
