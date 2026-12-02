#!/usr/bin/env python3
"""Work on pictures by frequency and scale: find and remove periodic contamination, build and edit pyramids,
blend across a seam band by band, split tone from texture, sharpen after the last resize, transform blocks or
whole frames into a chosen basis, and trace what each stage of a block codec does to pixels and to size.

Subcommands:
  spectrum      centred log power spectrum (Hann-windowed so frame edges do not streak it) with isolated peaks
                above the radial background, each as cycles per pixel, period and orientation, paired with its
                conjugate twin.
  notch         reject the given or detected peaks (and their twins) with Gaussian or Butterworth notches of a
                stated radius in frequency bins, reconstruct, and report the energy removed at and away from them.
  pyramid       Gaussian levels or Laplacian bands (OpenCV pyrDown/pyrUp kernel) written to a folder, with the
                exact reconstruction error and the energy of each band.
  blend         Burt-Adelson multiband blend of two pictures under a mask: each band is mixed with the mask
                blurred to that band's scale, so a seam is as wide as the detail it joins and no wider.
  bands         split coarse tone from fine texture with a Gaussian or an edge-aware guided base, scale the detail
                and the base contrast (optionally inside a mask only), and rebuild; reports halos and change.
  sharpen       unsharp masking on luma or every channel: out = in + amount (in - blur(in)), only where the detail
                exceeds --threshold; optional --resize first so sharpening is the last spatial operation. Reports
                overshoot (halo) and how much noise grew.
  transform     forward transform in a chosen basis (dct, dst, hartley, walsh, slant, haar), per block or for the
                whole frame, coefficient editing (keep the strongest fraction, zero above a frequency, scale Haar
                levels and orientations), inverse, and the energy compaction and error that result.
  codec-stages  a block codec taken apart: Y'CbCr and chroma subsampling, 8x8 DCT (reversible), quantisation with
                the JPEG tables at a quality (irreversible), and zigzag run-length symbols with their entropy and
                deflate size (lossless): which stage changes pixels and which only changes size.

Usage:
  frequency_ops.py spectrum --input f.png [--out spectrum.png] [--min-db 12] [--exclude 4]
  frequency_ops.py notch --input f.png --out o.png [--peaks "0.125,0;0,0.25" | --auto] [--radius 3] [--shape gaussian|butterworth]
  frequency_ops.py pyramid --input f.png --out-dir dir/ [--levels 5] [--kind laplacian|gaussian]
  frequency_ops.py blend --a a.png --b b.png --mask m.png --out o.png [--levels 6]
  frequency_ops.py bands --input f.png --out o.png [--split gaussian|guided] [--sigma 4] [--detail-gain 0.6]
      [--base-gain 1.0] [--mask m.png]
  frequency_ops.py sharpen --input f.png --out o.png [--radius 1.0] [--amount 0.6] [--threshold 0.01]
      [--channel luma|rgb] [--resize WxH]
  frequency_ops.py transform --input f.png --out o.png --basis dct|dst|hartley|walsh|slant|haar [--block 8]
      [--keep 0.1 | --cutoff 0.5] [--levels 3 --level-gains "1:0,2:0.5" --orientations h,v,d]
  frequency_ops.py codec-stages --input f.png [--quality 75] [--subsampling 420|444] [--out decoded.png]
  frequency_ops.py --self-test
Pictures are processed on their code values (as stored) unless --space linear. Requires numpy, Pillow and scipy.
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
import zlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import emit_json, finding, finite, overall, parse_floats, read_image, write_image  # noqa: E402

TOOL = "frequency_ops"


def load(path, space="encoded"):
    array, info = read_image(path)
    colour, alpha = cc.split_alpha(array)
    enc = "linear" if Path(path).suffix.lower() in (".npy", ".hdr") else "srgb"
    if space == "linear":
        colour = cc.to_linear(colour, enc)
    return colour, alpha, dict(info, path=str(path), encoding=enc, space=space)


def save(path, colour, alpha, info, force, sources, bits=None):
    out = cc.from_linear(colour, info["encoding"]) if info.get("space") == "linear" else colour
    write_image(path, cc.join_alpha(out, alpha), bits=bits or (16 if info.get("bits") == 16 else 8), force=force,
                sources=sources)


def grey_of(colour):
    return colour[..., 0] if colour.shape[-1] == 1 else colour[..., :3] @ cc.LUMA_709


# ---------------------------------------------------------------- spectrum and notch
def power_spectrum(plane):
    """Centred log10 power of the Hann-windowed, mean-removed plane."""
    h, w = plane.shape
    win = np.outer(np.hanning(h), np.hanning(w))
    f = np.fft.fftshift(np.fft.fft2((plane - plane.mean()) * win))
    return 10 * np.log10(np.abs(f) ** 2 + 1e-20)


def isolation(db, reach=6, gap=2):
    """How far each spectral point stands above its surroundings in every direction: the background is the
    largest, over eight directions, of the median along a short line through the point (the point and its
    nearest neighbours left out). A periodic stain is an isolated point and stands out in all directions; the
    lines that straight edges in the picture draw through the spectrum do not stand out along themselves."""
    background = np.full(db.shape, -np.inf)
    for angle in np.arange(8) * np.pi / 8:
        shifts = [(int(round(k * np.sin(angle))), int(round(k * np.cos(angle))))
                  for k in list(range(-reach, -gap + 1)) + list(range(gap, reach + 1))]
        stack = np.stack([np.roll(db, (dy, dx), axis=(0, 1)) for dy, dx in shifts])
        background = np.maximum(background, np.median(stack, axis=0))
    return db - background


def find_peaks(plane, min_db=12.0, exclude=4, limit=12):
    """Isolated local maxima of the spectrum standing at least min_db above their surroundings."""
    from scipy.ndimage import maximum_filter
    db = power_spectrum(plane)
    h, w = db.shape
    cy, cx = h // 2, w // 2
    yy, xx = np.mgrid[0:h, 0:w]
    radius = np.hypot((yy - cy) / h, (xx - cx) / w) * max(h, w)
    excess = isolation(db)
    local = (db == maximum_filter(db, size=5, mode="wrap")) & (excess >= min_db) & (radius > exclude)
    ys, xs = np.nonzero(local)
    order = np.argsort(-excess[ys, xs])
    peaks, seen = [], set()
    for k in order:
        y, x = int(ys[k]), int(xs[k])
        u, v = (x - cx) / w, (y - cy) / h                       # cycles per pixel, x and y
        if u < 0 or (u == 0 and v < 0):                         # report one of each conjugate pair
            u, v = -u, -v
        key = (round(u, 4), round(v, 4))
        if key in seen:
            continue
        seen.add(key)
        freq = math.hypot(u, v)
        peaks.append({"u_cycles_per_px": round(u, 5) + 0.0, "v_cycles_per_px": round(v, 5) + 0.0,
                      "period_px": round(1 / freq, 3) if freq else None,
                      "orientation_deg": round(math.degrees(math.atan2(v, u)) % 180, 2),
                      "excess_db": round(float(excess[y, x]), 2)})
        if len(peaks) == limit:
            break
    return peaks, db


def notch_mask(shape, peaks, radius, shape_kind="gaussian", order=2):
    """Multiplicative reject filter in unshifted FFT layout, with each peak and its conjugate twin removed."""
    h, w = shape
    fy = np.fft.fftfreq(h)[:, None] * h
    fx = np.fft.fftfreq(w)[None, :] * w
    keep = np.ones(shape)
    for u, v in peaks:
        for su, sv in ((u, v), (-u, -v)):
            d = np.hypot(fx - su * w, fy - sv * h)
            if shape_kind == "gaussian":
                keep *= 1 - np.exp(-(d * d) / (2 * radius * radius))
            else:
                keep *= 1 / (1 + (radius / np.maximum(d, 1e-9)) ** (2 * order))
    return keep


def cmd_spectrum(args):
    colour, _, info = load(args.input, args.space)
    peaks, db = find_peaks(grey_of(colour), finite(args.min_db, "min db", 0), finite(args.exclude, "exclude", 0))
    report = {"tool": TOOL, "operation": "spectrum", "input": info, "peaks": peaks,
              "note": "peaks are candidates: a repeating texture in the artwork also makes peaks; look before removing"}
    if args.out:
        lo, hi = np.percentile(db, [1, 99.9])
        write_image(args.out, np.clip((db - lo) / max(hi - lo, 1e-9), 0, 1)[..., None], bits=16, force=args.force,
                    sources=[args.input])
        report["output"] = str(args.out)
    report["status"] = "PASS"
    return report


def cmd_notch(args):
    colour, alpha, info = load(args.input, args.space)
    if args.auto:
        found, _ = find_peaks(grey_of(colour), finite(args.min_db, "min db", 0), finite(args.exclude, "exclude", 0))
        peaks = [(p["u_cycles_per_px"], p["v_cycles_per_px"]) for p in found]
    elif args.peaks:
        peaks = [tuple(parse_floats(item, "peak", 2)) for item in args.peaks.split(";") if item.strip()]
    else:
        raise ValueError("give --peaks u,v;u,v (cycles per pixel) or --auto")
    if not peaks:
        raise ValueError("no peaks to remove")
    radius = finite(args.radius, "radius", 0.5)
    h, w = colour.shape[:2]
    pad = int(min(h, w) // 8)
    out = np.empty_like(colour)
    removed_peak = removed_rest = 0.0
    for c in range(colour.shape[-1]):
        padded = np.pad(colour[..., c], pad, mode="reflect")        # mirrored margins keep frame edges from ringing
        keep = notch_mask(padded.shape, peaks, radius, args.shape)
        spec = np.fft.fft2(padded)
        filtered = np.real(np.fft.ifft2(spec * keep))
        out[..., c] = filtered[pad:pad + h, pad:pad + w]
        lost = np.abs(spec) ** 2 * (1 - keep ** 2)
        near = keep < 0.5
        removed_peak += float(lost[near].sum())
        removed_rest += float(lost[~near].sum())
    save(args.out, out, alpha, info, args.force, [args.input])
    total = removed_peak + removed_rest
    return {"tool": TOOL, "operation": "notch", "input": info, "output": str(args.out), "peaks_cycles_per_px": peaks,
            "radius_bins": radius, "shape": args.shape,
            "share_of_removed_energy_at_peaks": round(removed_peak / total, 4) if total else None,
            "mean_change": round(float(np.abs(out - colour).mean()), 6), "status": "PASS"}


# ---------------------------------------------------------------- pyramids and blending
def cmd_pyramid(args):
    colour, _, info = load(args.input, args.space)
    levels = int(args.levels)
    out_dir = Path(args.out_dir)
    rows = []
    if args.kind == "gaussian":
        for i, level in enumerate(cc.gaussian_pyramid(colour, levels)):
            write_image(out_dir / f"gaussian_{i}.png", np.clip(level, 0, 1), force=args.force, sources=[args.input])
            rows.append({"level": i, "size": [level.shape[1], level.shape[0]]})
        error = 0.0
    else:
        bands, residual = cc.laplacian_pyramid(colour, levels)
        error = float(np.abs(cc.reconstruct(bands, residual) - colour).max())
        for i, band in enumerate(bands):
            write_image(out_dir / f"band_{i}.png", np.clip(0.5 + band * 2, 0, 1), force=args.force, sources=[args.input])
            rows.append({"band": i, "wavelength_px": f"{2 ** i * 2}-{2 ** (i + 1) * 2}",
                         "size": [band.shape[1], band.shape[0]], "rms": round(float(np.sqrt(np.mean(band ** 2))), 6)})
        write_image(out_dir / "residual.png", np.clip(residual, 0, 1), force=args.force, sources=[args.input])
    return {"tool": TOOL, "operation": "pyramid", "kind": args.kind, "input": info, "out_dir": str(out_dir), "levels": rows,
            "reconstruction_max_error": error, "note": "bands are written as 0.5 + 2 x band for viewing", "status": "PASS"}


def multiband_blend(a, b, mask, levels):
    bands_a, res_a = cc.laplacian_pyramid(a, levels)
    bands_b, res_b = cc.laplacian_pyramid(b, levels)
    masks = cc.gaussian_pyramid(mask, len(bands_a))
    merged = [m[..., None] * bb + (1 - m[..., None]) * aa for aa, bb, m in zip(bands_a, bands_b, masks)]
    m = masks[len(bands_a)][..., None]
    return cc.reconstruct(merged, m * res_b + (1 - m) * res_a), len(bands_a)


def cmd_blend(args):
    a, alpha, info = load(args.a, args.space)
    b, _, _ = load(args.b, args.space)
    arr, _ = read_image(args.mask)
    mask = cc.mask_from(arr, "auto")
    if a.shape != b.shape or mask.shape != a.shape[:2]:
        raise ValueError("--a, --b and --mask must have the same size and channels")
    out, used = multiband_blend(a, b, mask, int(args.levels))
    save(args.out, out, alpha, info, args.force, [args.a, args.b, args.mask])
    hard = np.where(mask[..., None] >= 0.5, b, a)
    seam = (cc.gaussian(mask, 2.0) > 0.02) & (cc.gaussian(mask, 2.0) < 0.98)
    return {"tool": TOOL, "operation": "blend", "levels_used": used, "output": str(args.out),
            "mean_difference_from_hard_cut": round(float(np.abs(out - hard).mean()), 6),
            "seam_step_hard_cut": round(float(np.abs(np.gradient(grey_of(hard))[1])[seam].mean()), 6) if seam.any() else None,
            "seam_step_blend": round(float(np.abs(np.gradient(grey_of(out))[1])[seam].mean()), 6) if seam.any() else None,
            "status": "PASS"}


# ---------------------------------------------------------------- tone and texture bands
def halo_fraction(source, result, reach=8):
    """Share of the ring 2..reach px around strong edges where the result has gained slope the source did
    not have: the soft band beside an edge that reads as a halo."""
    def slope(p):
        gy, gx = np.gradient(p)
        return np.hypot(gx, gy)
    gs, gr = slope(source), slope(result)
    strong = (gs > max(np.percentile(gs, 98), 1e-3)).astype(float)
    ring = (cc.box(strong, reach) > 0) & ~(cc.box(strong, 1) > 0)
    if not ring.any():
        return 0.0
    return round(float(np.mean((gr > gs + 0.004)[ring])), 5)


def cmd_bands(args):
    colour, alpha, info = load(args.input, args.space)
    planes = colour
    if args.split == "gaussian":
        base = cc.gaussian(planes, finite(args.sigma, "sigma", 0.3), mode="reflect")
        reach = int(math.ceil(3 * args.sigma))
    elif args.split == "guided":
        guide = grey_of(planes)
        base = np.stack([cc.guided_colour(guide, planes[..., c], int(args.radius), finite(args.eps, "eps", 1e-9))
                         for c in range(planes.shape[-1])], -1)
        reach = int(args.radius)
    else:
        raise ValueError("split must be gaussian or guided")
    detail = planes - base
    mean = base.mean(axis=(0, 1))
    edited = mean + finite(args.base_gain, "base gain", 0, 4) * (base - mean) + finite(args.detail_gain, "detail gain", 0, 8) * detail
    if args.mask:
        arr, _ = read_image(args.mask)
        m = cc.mask_from(arr, "auto")[..., None]
        if m.shape[:2] != planes.shape[:2]:
            raise ValueError("--mask must match the input size")
        edited = m * edited + (1 - m) * planes
    save(args.out, edited, alpha, info, args.force, [args.input, args.mask])
    findings = []
    halo = halo_fraction(grey_of(planes), grey_of(edited), max(reach, 4))
    if halo > 0.15:
        findings.append(finding("WARN", "halos", "the edit adds slope beside strong edges (halos); use --split guided or a "
                                "smaller sigma, or reduce the base change", halo_fraction=halo))
    return {"tool": TOOL, "operation": "bands", "split": args.split, "input": info, "output": str(args.out),
            "detail_gain": args.detail_gain, "base_gain": args.base_gain,
            "detail_rms_before": round(float(np.sqrt(np.mean(detail ** 2))), 6),
            "halo_fraction": halo, "mean_change": round(float(np.abs(edited - planes).mean()), 6),
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- sharpen
def unsharp(plane, radius, amount, threshold):
    blurred = cc.gaussian(plane, radius, mode="reflect")
    detail = plane - blurred
    gate = np.abs(detail) > threshold
    return plane + amount * detail * gate


def overshoot(before, after):
    """Pixels pushed beyond the 3x3 neighbourhood range of the input by more than half an 8-bit code."""
    from scipy.ndimage import maximum_filter, minimum_filter
    hi, lo = maximum_filter(before, size=3), minimum_filter(before, size=3)
    return float(np.mean((after > hi + 0.5 / 255) | (after < lo - 0.5 / 255)))


def cmd_sharpen(args):
    colour, alpha, info = load(args.input, args.space)
    if args.resize:
        w, h = [int(v) for v in args.resize.lower().split("x")]
        if alpha is not None:
            assoc = cc.resize(colour * alpha[..., None], (w, h), "lanczos")
            alpha = np.clip(cc.resize(alpha, (w, h), "lanczos"), 0, 1)
            colour = cc.unpremultiply(assoc, alpha)
        else:
            colour = cc.resize(colour, (w, h), "lanczos")
    radius, amount, threshold = finite(args.radius, "radius", 0.1), finite(args.amount, "amount", 0), finite(args.threshold, "threshold", 0)
    if args.channel == "luma" and colour.shape[-1] == 3:
        y = grey_of(colour)
        out = colour + (unsharp(y, radius, amount, threshold) - y)[..., None]
    else:
        out = np.stack([unsharp(colour[..., c], radius, amount, threshold) for c in range(colour.shape[-1])], -1)
    save(args.out, out, alpha, info, args.force, [args.input])
    over = overshoot(grey_of(colour), grey_of(out))
    noise_b, noise_a = cc.sigma_mad(grey_of(colour)), cc.sigma_mad(grey_of(out))
    findings = []
    if over > 0.02:
        findings.append(finding("WARN", "halo-overshoot", "over 2% of pixels now overshoot their neighbourhood: visible halos "
                                "and ringing. Lower the amount or radius, or raise the threshold", fraction=round(over, 4)))
    if noise_a > 1.3 * noise_b:
        findings.append(finding("WARN", "noise-amplified", "sharpening raised the measured noise by over 30%: raise "
                                "--threshold or denoise first", before=round(noise_b, 6), after=round(noise_a, 6)))
    return {"tool": TOOL, "operation": "sharpen", "input": info, "output": str(args.out), "resized_first": args.resize,
            "radius": radius, "amount": amount, "threshold": threshold, "channel": args.channel,
            "overshoot_fraction": round(over, 5), "noise_before": round(noise_b, 6), "noise_after": round(noise_a, 6),
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- bases
def _sylvester(n):
    h = np.array([[1.0]])
    while h.shape[0] < n:
        h = np.block([[h, h], [h, -h]])
    return h


def _slant(n):
    """Slant transform (Enomoto and Shibata; Pratt's recursion): orthonormal, and its second basis vector is a
    straight ramp, which compacts smooth gradients."""
    s = np.array([[1.0, 1.0], [1.0, -1.0]]) / np.sqrt(2.0)
    size = 2
    while size < n:
        size *= 2
        half = size // 2
        a = np.sqrt(3.0 * size * size / (4.0 * (size * size - 1)))
        b = np.sqrt((size * size - 4.0) / (4.0 * (size * size - 1)))
        m = np.zeros((size, size))
        m[0, 0] = m[0, half] = 1
        m[1, 0], m[1, 1], m[1, half], m[1, half + 1] = a, b, -a, b
        m[half, 1], m[half, half + 1] = 1, -1
        m[half + 1, 0], m[half + 1, 1], m[half + 1, half], m[half + 1, half + 1] = -b, a, b, a
        for i in range(2, half):
            m[i, i] = m[i, half + i] = 1
            m[half + i, i], m[half + i, half + i] = 1, -1
        s = (m @ np.block([[s, np.zeros_like(s)], [np.zeros_like(s), s]])) / np.sqrt(2.0)
    return s


def basis_matrix(kind, n):
    """Orthonormal n x n analysis matrix: rows are basis vectors, so coefficients = M @ x and x = M.T @ coefficients."""
    k = np.arange(n)[:, None].astype(np.float64)
    m = np.arange(n)[None, :].astype(np.float64)
    power_of_two = n & (n - 1) == 0
    if kind == "dct":                                  # DCT-II
        out = np.sqrt(2.0 / n) * np.cos(np.pi * (2 * m + 1) * k / (2 * n))
        out[0] /= np.sqrt(2.0)
        return out
    if kind == "dst":                                  # DST-II
        out = np.sqrt(2.0 / n) * np.sin(np.pi * (2 * m + 1) * (k + 1) / (2 * n))
        out[-1] /= np.sqrt(2.0)
        return out
    if kind == "hartley":                              # cas(2 pi k m / n) / sqrt(n); symmetric, its own inverse
        return (np.cos(2 * np.pi * k * m / n) + np.sin(2 * np.pi * k * m / n)) / np.sqrt(n)
    if not power_of_two:
        raise ValueError(f"the {kind} basis needs a power-of-two size, got {n}")
    if kind == "walsh":                                # Walsh-Hadamard in sequency order (by sign changes)
        h = _sylvester(n) / np.sqrt(n)
        changes = (np.diff(np.sign(h), axis=1) != 0).sum(axis=1)
        return h[np.argsort(changes, kind="stable")]
    if kind == "slant":
        return _slant(n)
    if kind == "haar":
        h = np.array([[1.0]])
        while h.shape[0] < n:
            size = h.shape[0]
            h = np.vstack([np.kron(h, [1.0, 1.0]), np.kron(np.eye(size), [1.0, -1.0])]) / np.sqrt(2.0)
        return h
    raise ValueError("basis must be dct, dst, hartley, walsh, slant or haar")


def frequency_index(kind, n):
    """A 0..1 frequency for each coefficient index along one axis (Hartley folds k and n - k together)."""
    k = np.arange(n, dtype=np.float64)
    if kind == "hartley":
        return np.minimum(k, n - k) / max(n / 2.0, 1.0)
    return k / max(n - 1, 1)


def haar2_forward(plane, levels):
    """Two-dimensional Haar wavelet decomposition (the pywt 'haar' periodization layout): per level the
    approximation splits into approximation and horizontal, vertical and diagonal detail."""
    details = []
    a = plane
    s = 1 / np.sqrt(2.0)
    for _ in range(levels):
        lo, hi = (a[0::2] + a[1::2]) * s, (a[0::2] - a[1::2]) * s
        aa, ad = (lo[:, 0::2] + lo[:, 1::2]) * s, (lo[:, 0::2] - lo[:, 1::2]) * s
        da, dd = (hi[:, 0::2] + hi[:, 1::2]) * s, (hi[:, 0::2] - hi[:, 1::2]) * s
        details.append({"h": da, "v": ad, "d": dd})
        a = aa
    return a, details


def haar2_inverse(a, details):
    s = 1 / np.sqrt(2.0)
    for det in reversed(details):
        da, ad, dd = det["h"], det["v"], det["d"]
        lo = np.empty((a.shape[0], a.shape[1] * 2))
        hi = np.empty_like(lo)
        lo[:, 0::2], lo[:, 1::2] = (a + ad) * s, (a - ad) * s
        hi[:, 0::2], hi[:, 1::2] = (da + dd) * s, (da - dd) * s
        out = np.empty((lo.shape[0] * 2, lo.shape[1]))
        out[0::2], out[1::2] = (lo + hi) * s, (lo - hi) * s
        a = out
    return a


def compaction(coefs):
    flat = np.sort(np.abs(coefs).ravel() ** 2)[::-1]
    total = flat.sum()
    if total == 0:
        return {"top_1pct": 1.0, "top_5pct": 1.0, "top_10pct": 1.0}
    n = len(flat)
    return {f"top_{p}pct": round(float(flat[:max(1, int(n * p / 100))].sum() / total), 5) for p in (1, 5, 10)}


def edit_matrix_coefs(coefs, kind, keep=None, cutoff=None, quantise=None):
    """Edit one 2-D coefficient array (rows, cols) of a separable transform; the DC term is always kept."""
    out = coefs.copy()
    if cutoff is not None:
        fy = frequency_index(kind, coefs.shape[0])[:, None]
        fx = frequency_index(kind, coefs.shape[1])[None, :]
        out[(fy > cutoff) | (fx > cutoff)] = 0.0
    if keep is not None:
        flat = np.abs(out).ravel()
        count = max(1, int(round(keep * flat.size)))
        if count < flat.size:
            limit = np.partition(flat, -count)[-count]
            dc = out[0, 0]
            out[np.abs(out) < limit] = 0.0
            out[0, 0] = dc
    if quantise:
        out = np.round(out / quantise) * quantise
    return out


def transform_plane(plane, kind, block, keep, cutoff, quantise, levels, gains, orientations):
    h, w = plane.shape
    if kind == "haar":
        unit = 2 ** levels if not block else block
        ph, pw = -h % unit, -w % unit
        padded = np.pad(plane, ((0, ph), (0, pw)), mode="reflect")
        a, det = haar2_forward(padded, levels)
        coef_list = [a] + [d[o] for d in det for o in ("h", "v", "d")]
        stats = compaction(np.concatenate([c.ravel() for c in coef_list]))
        for i, d in enumerate(det, start=1):
            g = gains.get(i, 1.0)
            for o in orientations:
                d[o] = d[o] * g
        if keep is not None:
            allc = np.concatenate([np.abs(d[o]).ravel() for d in det for o in ("h", "v", "d")])
            count = max(1, int(round(keep * allc.size)))
            limit = np.partition(allc, -count)[-count] if count < allc.size else 0.0
            for d in det:
                for o in ("h", "v", "d"):
                    d[o] = np.where(np.abs(d[o]) >= limit, d[o], 0.0)
        return haar2_inverse(a, det)[:h, :w], stats
    if block:
        ph, pw = -h % block, -w % block
        padded = np.pad(plane, ((0, ph), (0, pw)), mode="reflect")
        m = basis_matrix(kind, block)
        tiles = padded.reshape(padded.shape[0] // block, block, padded.shape[1] // block, block).transpose(0, 2, 1, 3)
        coefs = m @ tiles @ m.T
        stats = compaction(coefs)
        edited = np.stack([np.stack([edit_matrix_coefs(c, kind, keep, cutoff, quantise) for c in row]) for row in coefs])
        back = (m.T @ edited @ m).transpose(0, 2, 1, 3).reshape(padded.shape)
        return back[:h, :w], stats
    if kind in ("walsh", "slant"):
        size_h, size_w = 1 << (h - 1).bit_length(), 1 << (w - 1).bit_length()
        padded = np.pad(plane, ((0, size_h - h), (0, size_w - w)), mode="reflect")
    else:
        padded = plane
    mr, mc = basis_matrix(kind, padded.shape[0]), basis_matrix(kind, padded.shape[1])
    coefs = mr @ padded @ mc.T
    stats = compaction(coefs)
    edited = edit_matrix_coefs(coefs, kind, keep, cutoff, quantise)
    return (mr.T @ edited @ mc)[:h, :w], stats


def cmd_transform(args):
    colour, alpha, info = load(args.input, args.space)
    gains = {}
    if args.level_gains:
        for item in args.level_gains.split(","):
            level, gain = item.split(":")
            gains[int(level)] = finite(float(gain), "level gain", 0)
    orientations = [o for o in args.orientations.split(",") if o]
    if set(orientations) - {"h", "v", "d"}:
        raise ValueError("--orientations takes h, v and d")
    keep = finite(args.keep, "keep", 0, 1) if args.keep is not None else None
    cutoff = finite(args.cutoff, "cutoff", 0, 1) if args.cutoff is not None else None
    quantise = finite(args.quantise, "quantise", 0) if args.quantise else None
    out, stats = [], []
    for c in range(colour.shape[-1]):
        o, s = transform_plane(colour[..., c], args.basis, args.block, keep, cutoff, quantise, int(args.levels), gains,
                               orientations)
        out.append(o)
        stats.append(s)
    result = np.stack(out, -1)
    save(args.out, result, alpha, info, args.force, [args.input])
    unedited = keep is None and cutoff is None and not quantise and not gains
    return {"tool": TOOL, "operation": "transform", "basis": args.basis, "block": args.block, "input": info,
            "output": str(args.out), "energy_compaction": stats[0], "edits": {"keep": keep, "cutoff": cutoff,
            "quantise": quantise, "level_gains": gains or None, "orientations": orientations if gains else None},
            "reconstruction_error_max": round(float(np.abs(result - colour).max()), 9),
            "psnr_db": round(cc.psnr(result, colour), 3) if not unedited else None,
            "note": "an unedited transform reconstructs exactly; any error comes from the edits", "status": "PASS"}


# ---------------------------------------------------------------- block codec stages
JPEG_LUMA = np.array([
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99], dtype=np.float64).reshape(8, 8)
JPEG_CHROMA = np.full((8, 8), 99.0)
JPEG_CHROMA[:4, :4] = np.array([17, 18, 24, 47, 18, 21, 26, 66, 24, 26, 56, 99, 47, 66, 99, 99], dtype=np.float64).reshape(4, 4)
ZIGZAG = sorted(((y, x) for y in range(8) for x in range(8)),
                key=lambda p: (p[0] + p[1], p[0] if (p[0] + p[1]) % 2 else p[1]))


def quality_table(base, quality):
    """IJG scaling of the Annex K tables in integer arithmetic, as libjpeg does it: 5000 // q below 50,
    200 - 2q from 50, then (entry * scale + 50) // 100 clamped to 1..255."""
    q = int(min(max(quality, 1), 100))
    scale = 5000 // q if q < 50 else 200 - 2 * q
    return np.clip(np.floor((base * scale + 50) / 100), 1, 255)


def rgb_to_jpeg_ycc(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cb = -0.168736 * r - 0.331264 * g + 0.5 * b + 128
    cr = 0.5 * r - 0.418688 * g - 0.081312 * b + 128
    return np.stack([y, cb, cr], -1)


def jpeg_ycc_to_rgb(ycc):
    y, cb, cr = ycc[..., 0], ycc[..., 1] - 128, ycc[..., 2] - 128
    return np.stack([y + 1.402 * cr, y - 0.344136 * cb - 0.714136 * cr, y + 1.772 * cb], -1)


ZIGZAG_ORDER = np.array([y * 8 + x for y, x in ZIGZAG])


def symbols_for(blocks):
    """Zigzag scan, differential DC, and AC (run, size) symbols with ZRL (sixteen zeros) and EOB (end of block,
    omitted when position 63 is coded). Returns the DC sizes, DC differences, the AC stream as
    (run, size, value) and the amplitude bits."""
    flat = blocks.reshape(-1, 64)[:, ZIGZAG_ORDER].astype(np.int64)
    dc_sizes, dc_diffs, ac_stream, amp_bits = [], [], [], 0
    previous = 0
    for row in flat:
        diff = int(row[0] - previous)
        previous = int(row[0])
        dc_sizes.append(abs(diff).bit_length())
        dc_diffs.append(diff)
        amp_bits += abs(diff).bit_length()
        nonzero = np.nonzero(row[1:])[0]
        last = int(nonzero.max()) + 1 if len(nonzero) else 0
        run = 0
        for k in range(1, last + 1):
            v = int(row[k])
            if v == 0:
                run += 1
                continue
            while run > 15:
                ac_stream.append((15, 0, 0))
                run -= 16
            ac_stream.append((run, abs(v).bit_length(), v))
            amp_bits += abs(v).bit_length()
            run = 0
        if last < 63:
            ac_stream.append((0, 0, 0))
    return dc_sizes, dc_diffs, ac_stream, amp_bits


def decode_symbols(dc_diffs, ac_stream, count):
    """Rebuild the coefficient blocks from the symbol streams alone."""
    out = np.zeros((count, 64), np.int64)
    position = 0
    previous = 0
    for i in range(count):
        previous += dc_diffs[i]
        out[i, 0] = previous
        k = 1
        while k < 64:
            run, size, value = ac_stream[position]
            position += 1
            if (run, size) == (0, 0):
                break
            if (run, size) == (15, 0):
                k += 16
                continue
            k += run
            out[i, k] = value
            k += 1
    inverse = np.empty(64, int)
    inverse[ZIGZAG_ORDER] = np.arange(64)
    return out[:, inverse]


def entropy_bits(symbols):
    if not symbols:
        return 0.0
    _, counts = np.unique(np.array([str(s) for s in symbols]), return_counts=True)
    p = counts / counts.sum()
    return float(-(p * np.log2(p)).sum() * counts.sum())


def blockify(plane):
    h, w = plane.shape
    padded = np.pad(plane, ((0, -h % 8), (0, -w % 8)), mode="edge")
    return padded.reshape(padded.shape[0] // 8, 8, padded.shape[1] // 8, 8).transpose(0, 2, 1, 3), padded.shape


def unblockify(blocks, shape, h, w):
    return blocks.transpose(0, 2, 1, 3).reshape(shape)[:h, :w]


def cmd_codec_stages(args):
    from PIL import Image
    import io
    array, info = read_image(args.input)
    colour, _ = cc.split_alpha(array)
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, -1)
    rgb = np.round(np.clip(colour[..., :3], 0, 1) * 255)
    h, w = rgb.shape[:2]
    stages = []
    ycc = rgb_to_jpeg_ycc(rgb)
    back = jpeg_ycc_to_rgb(ycc)
    stages.append({"stage": "colour transform to Y'CbCr", "reversible": True,
                   "max_pixel_change_codes": round(float(np.abs(back - rgb).max()), 6)})
    planes = [ycc[..., 0], ycc[..., 1], ycc[..., 2]]
    if args.subsampling == "420":
        small = [cc.resize(np.pad(p, ((0, h % 2), (0, w % 2)), mode="edge"), ((w + 1) // 2, (h + 1) // 2), "box") for p in planes[1:]]
        up = [cc.resize(s, (w + w % 2, h + h % 2), "bilinear")[:h, :w] for s in small]
        sub_rgb = jpeg_ycc_to_rgb(np.stack([planes[0]] + up, -1))
        stages.append({"stage": "chroma subsampling 4:2:0", "reversible": False,
                       "max_pixel_change_codes": round(float(np.abs(sub_rgb - rgb).max()), 3),
                       "psnr_db": round(cc.psnr(sub_rgb / 255, rgb / 255), 3)})
        coded_planes = [planes[0]] + small
    else:
        coded_planes = planes
    m = basis_matrix("dct", 8)
    tables = [quality_table(JPEG_LUMA, args.quality), quality_table(JPEG_CHROMA, args.quality), quality_table(JPEG_CHROMA, args.quality)]
    recon_planes, dc_all, ac_all, amp_total, zero_share, roundtrip = [], [], [], 0, [], 0.0
    lossless_ok = True
    for plane, table in zip(coded_planes, tables):
        ph, pw = plane.shape
        blocks, shape = blockify(plane - 128.0)
        coefs = m @ blocks @ m.T
        roundtrip = max(roundtrip, float(np.abs(m.T @ coefs @ m - blocks).max()))
        quant = np.round(coefs / table)
        zero_share.append(float(np.mean(quant == 0)))
        dc_sizes, dc_diffs, ac_stream, amp = symbols_for(quant)
        rebuilt = decode_symbols(dc_diffs, ac_stream, quant.reshape(-1, 64).shape[0]).reshape(quant.shape)
        lossless_ok &= bool(np.array_equal(rebuilt, quant.astype(np.int64)))
        dc_all += dc_sizes
        ac_all += [(r, s) for r, s, _ in ac_stream]
        amp_total += amp
        recon_planes.append(unblockify(m.T @ (quant * table) @ m, shape, ph, pw) + 128.0)
    stages.append({"stage": "8x8 DCT", "reversible": True, "max_pixel_change_codes": round(roundtrip, 9)})
    if args.subsampling == "420":
        up = [cc.resize(s, (w + w % 2, h + h % 2), "bilinear")[:h, :w] for s in recon_planes[1:]]
        decoded_rgb = jpeg_ycc_to_rgb(np.stack([recon_planes[0]] + up, -1))
    else:
        decoded_rgb = jpeg_ycc_to_rgb(np.stack(recon_planes, -1))
    decoded_rgb = np.clip(np.round(decoded_rgb), 0, 255)
    stages.append({"stage": f"quantisation (JPEG tables, quality {args.quality})", "reversible": False,
                   "zero_coefficients_share": [round(z, 4) for z in zero_share],
                   "psnr_db_after_all_lossy_stages": round(cc.psnr(decoded_rgb / 255, rgb / 255), 3)})
    bits = entropy_bits(dc_all) + entropy_bits(ac_all) + amp_total
    serial = np.array([s for s in dc_all] + [r * 16 + s for r, s in ac_all], dtype=np.uint8).tobytes()
    stages.append({"stage": "zigzag run-length symbols and entropy coding", "reversible": lossless_ok,
                   "max_pixel_change_codes": 0.0 if lossless_ok else None,
                   "estimated_bytes_entropy": int(math.ceil(bits / 8)), "symbols": len(dc_all) + len(ac_all),
                   "estimate_excludes": "file headers, quantisation and Huffman tables (about 600 bytes in a baseline "
                                        "JPEG) and Huffman's excess over the entropy",
                   "deflate_bytes_of_symbols_only": len(zlib.compress(serial, 9))})
    buffer = io.BytesIO()
    Image.fromarray(rgb.astype(np.uint8)).save(buffer, format="JPEG", quality=int(args.quality),
                                               subsampling=2 if args.subsampling == "420" else 0)
    real = np.asarray(Image.open(io.BytesIO(buffer.getvalue())).convert("RGB"), dtype=np.float64)
    report = {"tool": TOOL, "operation": "codec-stages", "input": dict(info, path=str(args.input)), "quality": args.quality,
              "subsampling": args.subsampling, "stages": stages, "raw_bytes": int(h * w * 3),
              "reference_encoder": {"encoder": "Pillow JPEG (libjpeg)", "bytes": len(buffer.getvalue()),
                                    "psnr_db": round(cc.psnr(real / 255, rgb / 255), 3),
                                    "mean_difference_from_model_codes": round(float(np.abs(real - decoded_rgb).mean()), 3)},
              "note": "only the stages marked irreversible change pixels; the transform and the symbol coding change size"}
    if args.out:
        write_image(args.out, decoded_rgb / 255, force=args.force, sources=[args.input])
        report["output"] = str(args.out)
    if args.error_map:
        err = np.abs(decoded_rgb - rgb).max(axis=-1)
        write_image(args.error_map, np.clip(err / max(float(err.max()), 1), 0, 1)[..., None], force=args.force, sources=[args.input])
        report["error_map"] = str(args.error_map)
    report["status"] = "PASS" if lossless_ok and roundtrip < 1e-6 else "FAIL"
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    rng = np.random.default_rng(12)
    yy, xx = np.mgrid[0:96, 0:128].astype(np.float64)
    content = 0.3 + 0.4 * ((xx > 30) & (xx < 90) & (yy > 20) & (yy < 70)) + 0.1 * np.sin(yy / 15)
    stripes = 0.08 * np.sin(2 * np.pi * xx / 8)                    # u = 0.125 cycles per pixel
    dirty = content + stripes
    peaks, _ = find_peaks(dirty)
    top = peaks[0]
    assert abs(top["u_cycles_per_px"] - 0.125) < 0.01 and abs(top["v_cycles_per_px"]) < 0.01, peaks[:3]
    results["spectrum_peak"] = top
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        write_image(tmp / "dirty.png", dirty[..., None], bits=16)
        ns = argparse.Namespace
        r = cmd_notch(ns(input=tmp / "dirty.png", out=tmp / "clean.png", auto=False, peaks="0.125,0", radius=2.0,
                         shape="gaussian", min_db=12, exclude=4, space="encoded", force=False))
        cleaned, _ = read_image(tmp / "clean.png")
        before = cc.psnr(dirty, content)
        after = cc.psnr(cleaned[..., 0], content)
        assert after > before + 10, (before, after)
        results["notch"] = {"psnr_before": round(before, 2), "psnr_after": round(after, 2),
                            "energy_at_peaks": r["share_of_removed_energy_at_peaks"]}
        # Pyramids reconstruct exactly; the multiband blend softens the seam step compared with a hard cut.
        bands, residual = cc.laplacian_pyramid(content, 4)
        assert np.abs(cc.reconstruct(bands, residual) - content).max() < 1e-12
        a = np.stack([content] * 3, -1)
        b = np.stack([0.7 - 0.3 * np.cos(xx / 9)] * 3, -1)
        mask = (xx >= 64).astype(np.float64)
        blended, _ = multiband_blend(a, b, mask, 5)
        hard = np.where(mask[..., None] >= 0.5, b, a)
        step_hard = np.abs(hard[:, 64] - hard[:, 63]).mean()
        step_blend = np.abs(blended[:, 64] - blended[:, 63]).mean()
        assert step_blend < 0.5 * step_hard, (step_blend, step_hard)
        results["pyramid_and_blend"] = "PASS"
        # Bands: the guided split halos less than the Gaussian when the base contrast is cut.
        write_image(tmp / "content.png", np.stack([content] * 3, -1), bits=16)
        base_args = dict(input=tmp / "content.png", detail_gain=1.0, base_gain=0.5, mask=None, sigma=6.0, radius=6,
                         eps=1e-3, space="encoded", force=False)
        g = cmd_bands(ns(out=tmp / "bg.png", split="gaussian", **base_args))
        gd = cmd_bands(ns(out=tmp / "bgd.png", split="guided", **base_args))
        assert gd["halo_fraction"] < g["halo_fraction"], (g["halo_fraction"], gd["halo_fraction"])
        results["bands_halo"] = {"gaussian": g["halo_fraction"], "guided": gd["halo_fraction"]}
        # Sharpening: more amount, more overshoot; a threshold keeps noise from being amplified.
        noisy = np.clip(content + rng.normal(0, 0.01, content.shape), 0, 1)
        write_image(tmp / "noisy.png", noisy[..., None], bits=16)
        s1 = cmd_sharpen(ns(input=tmp / "noisy.png", out=tmp / "s1.png", radius=1.0, amount=0.3, threshold=0.0,
                            channel="luma", resize=None, space="encoded", force=False))
        s2 = cmd_sharpen(ns(input=tmp / "noisy.png", out=tmp / "s2.png", radius=1.0, amount=1.5, threshold=0.0,
                            channel="luma", resize=None, space="encoded", force=False))
        s3 = cmd_sharpen(ns(input=tmp / "noisy.png", out=tmp / "s3.png", radius=1.0, amount=1.5, threshold=0.03,
                            channel="luma", resize=None, space="encoded", force=False))
        assert s2["overshoot_fraction"] > s1["overshoot_fraction"] and s3["noise_after"] < s2["noise_after"]
        results["sharpen"] = "PASS"
        # Codec stages: DCT and symbols reversible; quantisation close to the real encoder.
        picture = np.clip(np.stack([content, content * 0.8 + 0.1, 1 - content * 0.6], -1) + rng.normal(0, 0.01, (96, 128, 3)), 0, 1)
        write_image(tmp / "pic.png", picture)
        cs = cmd_codec_stages(ns(input=tmp / "pic.png", quality=75, subsampling="420", out=None, error_map=None, force=False))
        stages = {s["stage"]: s for s in cs["stages"]}
        assert cs["status"] == "PASS" and stages["8x8 DCT"]["max_pixel_change_codes"] < 1e-6
        model = [s for s in cs["stages"] if s["stage"].startswith("quantisation")][0]["psnr_db_after_all_lossy_stages"]
        assert abs(model - cs["reference_encoder"]["psnr_db"]) < 1.5, (model, cs["reference_encoder"])
        results["codec_stages"] = {"model_psnr": model, "pillow_psnr": cs["reference_encoder"]["psnr_db"],
                                   "estimated_bytes": [s for s in cs["stages"] if "entropy" in s["stage"]][0]["estimated_bytes_entropy"],
                                   "pillow_bytes": cs["reference_encoder"]["bytes"]}
    # Every basis is orthonormal; the slant basis carries a straight ramp; Haar levels invert exactly.
    for kind in ("dct", "dst", "hartley", "walsh", "slant", "haar"):
        m = basis_matrix(kind, 16)
        assert np.allclose(m @ m.T, np.eye(16), atol=1e-12), kind
    ramp = basis_matrix("slant", 8)[1]
    assert np.allclose(np.diff(ramp), np.diff(ramp)[0]), ramp
    a, det = haar2_forward(content[:64, :64], 3)
    assert np.abs(haar2_inverse(a, det) - content[:64, :64]).max() < 1e-12
    smooth = content[:64, :64]
    dct_c = compaction(basis_matrix("dct", 64) @ smooth @ basis_matrix("dct", 64).T)["top_1pct"]
    wal_c = compaction(basis_matrix("walsh", 64) @ smooth @ basis_matrix("walsh", 64).T)["top_1pct"]
    assert dct_c >= wal_c, (dct_c, wal_c)
    results["bases"] = {"orthonormal": "PASS", "dct_top1pct_energy": dct_c, "walsh_top1pct_energy": wal_c}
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
    p = sub.add_parser("spectrum", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", help="log power spectrum picture")
    p.add_argument("--min-db", type=float, default=12.0)
    p.add_argument("--exclude", type=float, default=4.0, help="ignore peaks within this many bins of zero frequency")
    p = sub.add_parser("notch", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--peaks", help="u,v pairs in cycles per pixel separated by ';'")
    p.add_argument("--auto", action="store_true", help="remove the peaks spectrum would report")
    p.add_argument("--radius", type=float, default=3.0, help="notch radius in frequency bins")
    p.add_argument("--shape", default="gaussian", choices=["gaussian", "butterworth"])
    p.add_argument("--min-db", type=float, default=12.0)
    p.add_argument("--exclude", type=float, default=4.0)
    p = sub.add_parser("pyramid", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--levels", type=int, default=5)
    p.add_argument("--kind", default="laplacian", choices=["laplacian", "gaussian"])
    p = sub.add_parser("blend", parents=[common])
    p.add_argument("--a", required=True, help="picture where the mask is 0")
    p.add_argument("--b", required=True, help="picture where the mask is 1")
    p.add_argument("--mask", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--levels", type=int, default=6)
    p = sub.add_parser("bands", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--split", default="guided", choices=["gaussian", "guided"])
    p.add_argument("--sigma", type=float, default=4.0, help="gaussian split scale in pixels")
    p.add_argument("--radius", type=int, default=8, help="guided split radius")
    p.add_argument("--eps", type=float, default=1e-3, help="guided split regulariser")
    p.add_argument("--detail-gain", type=float, default=1.0)
    p.add_argument("--base-gain", type=float, default=1.0)
    p.add_argument("--mask", help="apply the edit only here")
    p = sub.add_parser("sharpen", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--radius", type=float, default=1.0)
    p.add_argument("--amount", type=float, default=0.6)
    p.add_argument("--threshold", type=float, default=0.01, help="ignore detail smaller than this (code values)")
    p.add_argument("--channel", default="luma", choices=["luma", "rgb"])
    p.add_argument("--resize", help="WxH: resize (premultiplied, Lanczos) before sharpening")
    p = sub.add_parser("transform", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--basis", required=True, choices=["dct", "dst", "hartley", "walsh", "slant", "haar"])
    p.add_argument("--block", type=int, default=0, help="transform per block of this size (0 = whole frame)")
    p.add_argument("--keep", type=float, help="keep this fraction of the strongest coefficients")
    p.add_argument("--cutoff", type=float, help="zero coefficients above this 0..1 frequency")
    p.add_argument("--quantise", type=float, help="uniform quantisation step for coefficients")
    p.add_argument("--levels", type=int, default=3, help="haar: decomposition levels")
    p.add_argument("--level-gains", help="haar: level:gain pairs, level 1 finest, e.g. 1:0,2:0.5")
    p.add_argument("--orientations", default="h,v,d", help="haar: which details the gains touch")
    p = sub.add_parser("codec-stages", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--quality", type=int, default=75)
    p.add_argument("--subsampling", default="420", choices=["420", "444"])
    p.add_argument("--out", help="decoded picture from the model")
    p.add_argument("--error-map", help="where the lossy stages changed pixels")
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
        report = {"spectrum": cmd_spectrum, "notch": cmd_notch, "pyramid": cmd_pyramid, "blend": cmd_blend,
                  "bands": cmd_bands, "sharpen": cmd_sharpen, "transform": cmd_transform,
                  "codec-stages": cmd_codec_stages}[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.report, args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
