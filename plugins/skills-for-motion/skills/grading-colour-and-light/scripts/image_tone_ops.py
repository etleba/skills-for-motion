#!/usr/bin/env python3
"""Correct and reshape tone, colour and illumination in frames, one operation at a time, with its side effects measured.

Operations (each works in a stated domain and reports what it changed):
  white-balance  grey-world, white-patch (a high percentile becomes neutral), a reference region known to be
                 neutral, or explicit gains; applied in linear light, separate from exposure and tone.
  exposure       a change in stops in linear light, with the highlight clipping it causes.
  power          y = ((x - in_low) / (in_high - in_low)) ** gamma remapped to [out_low, out_high], on encoded
                 or linear values, on luminance (chroma ratios kept) or per channel (hue may shift).
  equalise       global histogram equalisation of luminance (or of each channel), with clipping reported.
  clahe          contrast-limited adaptive equalisation (Zuiderveld) of Oklab lightness, matching OpenCV's
                 tiling, clip limit (a multiple of the mean bin count) and bilinear blending of tile mappings;
                 reports the steepest local gain and how differently regions map the same tone.
  retinex        single- or multi-scale Retinex on luminance (colour ratios kept) or per channel; the output
                 percentiles are mapped onto the same percentiles of the source so the overall key holds,
                 `strength` blends with the original, and the change to broad tones is reported.
  homomorphic    log-domain frequency filtering of luminance with a Gaussian high-emphasis filter: gamma_low
                 for slow illumination, gamma_high for detail, cutoff in pixels of wavelength.
  dehaze         dark-channel-prior haze removal (He, Sun and Tang 2009) with a guided-filter refined
                 transmission, an airlight estimate, a transmission floor, and `keep` to leave some haze on
                 purpose; reports where the haze was dense enough for the recovery to be unstable.
  bands          tone and texture by scale in Oklab: a Laplacian pyramid with a gain per detail band and a
                 contrast for the coarse residual, or an edge-aware (guided filter) base and detail split that
                 keeps strong edges out of the detail; optional band-by-band blending of a second picture under
                 a mask (Burt and Adelson). Reports band energies, halos near strong edges and hue shift.
  despill        limit a keyed foreground's green or blue to the average, max or min of the other channels in
                 linear light, put the removed light back as neutral or as the new background's colour, protect
                 real screen-coloured areas with a mask, and composite before/after over test backgrounds.
  noise          measure noise (Immerkaer's estimator away from edges): per channel, as Y'CbCr luma and chroma,
                 and by brightness, to set a denoiser per channel; the picture is not changed and --out is optional.
  deflicker      (sequences only) even out exposure or lighting flicker: each frame's level (a trimmed mean of
                 luminance or of each channel, over pixels unclipped in every frame, or over a static --region
                 such as a grey card) is brought by a gain in linear light to a target from a window of
                 neighbours (the window's mean, or a straight line through it); reports each frame's gain in
                 stops, flicker before and after measured on the written frames, and runs of frames pushed the
                 same way, which mean a real change shorter than the window is being flattened.
A folder of frames can be processed as a sequence: per-frame statistics (gains, histograms, airlight,
stretch limits) are pooled or averaged over a sliding window so the correction does not pump.

Usage:
  image_tone_ops.py OPERATION --input in.png --out out.png [options] [--report r.json] [--force]
  image_tone_ops.py OPERATION --frames dir/ --out-dir out/ [--window 9] [options]
  image_tone_ops.py --self-test
Options by operation: white-balance --method grey-world|white-patch|reference|gains [--percentile 99]
  [--region x,y,w,h] [--gains 1.1,1,0.9]; exposure --stops 0.5; power --gamma 0.8 [--in-low 0 --in-high 1
  --out-low 0 --out-high 1] [--domain encoded|linear] [--channel luminance|rgb]; equalise [--channel luminance|rgb]
  [--bins 256]; clahe [--tiles 8,8] [--clip 2.0] [--bins 256]; retinex [--scales 15,80,250]
  [--channel luminance|rgb] [--stretch 1,99] [--strength 1]; homomorphic [--gamma-low 0.6] [--gamma-high 1.4]
  [--cutoff 60] [--sharpness 1]; dehaze [--patch 15] [--omega 0.95] [--keep 0.0] [--t-min 0.1] [--radius 40]
  [--eps 0.001] [--transmission-out t.png]; bands [--split pyramid|guided] [--detail-gains 1.2,1.1,1,1,1]
  [--base-gain 0.8] [--channel lightness|lab] [--radius 16 --eps 0.01] [--blend other.png --mask m.png];
  despill [--screen green|blue] [--method average|max|min] [--replace luminance|none|#hex] [--protect m.png]
  [--spill-out s.png] [--check-backgrounds "#000000,#ffffff" --check-out sheet.png]; noise (no --out needed);
  deflicker --frames dir/ --out-dir out/ [--window 9] [--channel luminance|rgb] [--region x,y,w,h]
  [--target trend|level].
Common: --encoding srgb|linear (how input code values are to be read; default srgb), --bits 8|16 for PNG output,
--side-by-side pair.png (source and result together), --pattern for --frames.
Requires numpy (Pillow for 8-bit files; scipy, when installed, gives exact Gaussians for small blur radii).
--tiles is rows,columns.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, list_frames, overall, parse_hex, read_image, write_image

LUMA = np.array([0.2126, 0.7152, 0.0722])


# ---------------------------------------------------------------- filters
def box_blur(image, radius):
    """Mean over a (2r+1)^2 window with edge replication, by cumulative sums along each axis."""
    if radius < 1:
        return image.copy()
    out = image
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (radius + 1, radius)
        padded = np.pad(out, pad, mode="edge")
        c = np.cumsum(padded, axis=axis)
        hi = np.take(c, np.arange(2 * radius + 1, c.shape[axis]), axis=axis)
        lo = np.take(c, np.arange(0, c.shape[axis] - 2 * radius - 1), axis=axis)
        out = (hi - lo) / (2 * radius + 1)
    return out


def gaussian_blur(image, sigma):
    """Gaussian blur with edge replication. Small sigmas use scipy when installed; large ones (and all of them
    without scipy) use three box passes of matched variance, whose cost does not grow with the radius."""
    if sigma <= 0:
        return image.copy()
    if sigma <= 12:
        try:
            from scipy.ndimage import gaussian_filter
            return gaussian_filter(image, (sigma, sigma) + (0,) * (image.ndim - 2), mode="nearest")
        except ImportError:
            pass
    radius = max(1, int(round((math.sqrt(4 * sigma * sigma + 1) - 1) / 2)))
    out = image
    for _ in range(3):
        out = box_blur(out, radius)
    return out


def min_filter(image, radius):
    """Minimum over a square window, separable, with edge replication."""
    out = image
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (radius, radius)
        padded = np.pad(out, pad, mode="edge")
        n = out.shape[axis]
        result = np.take(padded, np.arange(0, n), axis=axis)
        for k in range(1, 2 * radius + 1):
            result = np.minimum(result, np.take(padded, np.arange(k, k + n), axis=axis))
        out = result
    return out


def guided_filter(guide, src, radius, eps):
    """He, Sun and Tang (2010) guided filter with a grey guide."""
    mean_i, mean_p = box_blur(guide, radius), box_blur(src, radius)
    cov = box_blur(guide * src, radius) - mean_i * mean_p
    var = box_blur(guide * guide, radius) - mean_i * mean_i
    a = cov / (var + eps)
    b = mean_p - a * mean_i
    return box_blur(a, radius) * guide + box_blur(b, radius)


# ---------------------------------------------------------------- helpers
def luminance(lin):
    return np.maximum(lin @ LUMA, 0.0)


def scale_to_luminance(lin, new_y):
    """Scale linear RGB so its luminance becomes new_y, keeping chromaticity; returns (rgb, clipped fraction)."""
    y = luminance(lin)
    ratio = np.where(y > 1e-6, new_y / np.maximum(y, 1e-6), 0.0)
    out = lin * ratio[..., None] + np.where(y > 1e-6, 0.0, new_y)[..., None]
    clipped = float(np.mean(np.any(out > 1.0, axis=-1)))
    return out, clipped


def with_lightness(lin, new_l):
    """Replace Oklab L, keep a and b; returns (linear RGB, fraction pushed out of gamut)."""
    lab = cc.linear_srgb_to_oklab(lin)
    lab[..., 0] = new_l
    out = cc.oklab_to_linear_srgb(lab)
    outside = float(np.mean(np.any((out < -1e-4) | (out > 1 + 1e-4), axis=-1)))
    return out, outside


def clipping(lin):
    return {"highlights_clipped": round(float(np.mean(np.any(lin >= 0.999, axis=-1))), 5),
            "shadows_crushed": round(float(np.mean(luminance(lin) <= 0.0005)), 5)}


def neutral_cast(lin, mask=None):
    """Mean chromaticity offset from D65 white (u'v' distance) of the region, a measure of colour cast."""
    region = lin[mask] if mask is not None else lin.reshape(-1, 3)
    mean = region.mean(axis=0)
    u, v = cc.uv_prime(cc.apply_matrix(cc.rgb_matrices("srgb-linear")[0], mean))
    uw, vw = cc.uv_prime(cc.D65)
    return round(float(math.hypot(u - uw, v - vw)), 5)


# ---------------------------------------------------------------- white balance and exposure
def wb_stats(lin, args):
    method = args.method
    if method == "gains":
        return np.array([finite(float(g), "gain", 0.01, 100) for g in args.gains.split(",")])
    if method == "grey-world":
        means = lin.reshape(-1, 3).mean(axis=0)
    elif method == "white-patch":
        means = np.percentile(lin.reshape(-1, 3), finite(args.percentile, "percentile", 50, 100), axis=0)
    elif method == "reference":
        x, y, w, h = (int(v) for v in args.region.split(","))
        means = lin[y:y + h, x:x + w].reshape(-1, 3).mean(axis=0)
    else:
        raise ValueError("method must be grey-world, white-patch, reference or gains")
    means = np.maximum(means, 1e-6)
    gains = means[1] / means  # green stays fixed, so exposure is not changed by the balance
    return gains


def white_balance(lin, args, stats=None):
    gains = stats if stats is not None else wb_stats(lin, args)
    out = lin * gains
    mask = None
    if args.method == "reference":
        x, y, w, h = (int(v) for v in args.region.split(","))
        mask = np.zeros(lin.shape[:2], bool)
        mask[y:y + h, x:x + w] = True
    return out, {"gains_rgb": [round(float(g), 5) for g in gains], "cast_before": neutral_cast(lin, mask),
                 "cast_after": neutral_cast(out, mask), **clipping(out)}


def exposure(lin, args, stats=None):
    factor = 2.0 ** finite(args.stops, "stops", -16, 16)
    out = lin * factor
    return out, {"factor": round(factor, 6), "before": clipping(lin), "after": clipping(out)}


def power(lin, args, stats=None):
    lo, hi = finite(args.in_low, "in_low"), finite(args.in_high, "in_high")
    olo, ohi = finite(args.out_low, "out_low"), finite(args.out_high, "out_high")
    gamma = finite(args.gamma, "gamma", 0.01, 100)
    if hi <= lo:
        raise ValueError("in_high must exceed in_low")
    encoded = args.domain == "encoded"

    def curve(x):
        t = np.clip((x - lo) / (hi - lo), 0, 1)
        return olo + (ohi - olo) * t ** gamma

    if args.channel == "rgb":
        values = cc.srgb_encode(np.clip(lin, 0, 1)) if encoded else lin
        mapped = curve(values)
        out = cc.srgb_decode(mapped) if encoded else mapped
        shift = hue_shift(lin, out)
    else:
        y = luminance(lin)
        target = cc.srgb_decode(curve(cc.srgb_encode(np.clip(y, 0, 1)))) if encoded else curve(y)
        out, _ = scale_to_luminance(lin, target)
        shift = hue_shift(lin, out)
    return out, {"domain": args.domain, "channel": args.channel, "mean_hue_shift_degrees": shift,
                 "shadows_below_2pct": [round(float(np.mean(luminance(lin) < 0.02)), 4), round(float(np.mean(luminance(out) < 0.02)), 4)],
                 **clipping(out)}


def hue_shift(before, after):
    """Chroma-weighted mean Oklab hue change, in degrees: how far a tonal operation moved colours."""
    a = cc.to_polar(cc.linear_srgb_to_oklab(np.clip(before, 0, None)))
    b = cc.to_polar(cc.linear_srgb_to_oklab(np.clip(after, 0, None)))
    weight = np.minimum(a[..., 1], b[..., 1])
    d = np.abs(((b[..., 2] - a[..., 2] + 180) % 360) - 180)
    return round(float((d * weight).sum() / max(weight.sum(), 1e-9)), 3)


# ---------------------------------------------------------------- histogram equalisation
def _channel_values(lin, channel):
    """Values to equalise, 0..1: Oklab L for 'luminance', encoded sRGB per channel for 'rgb'."""
    if channel == "luminance":
        return np.clip(cc.linear_srgb_to_oklab(np.clip(lin, 0, None))[..., 0], 0, 1)[..., None]
    return np.clip(cc.srgb_encode(np.clip(lin, 0, 1)), 0, 1)


def _from_channel_values(lin, values, channel):
    if channel == "luminance":
        return with_lightness(np.clip(lin, 0, None), values[..., 0])
    return cc.srgb_decode(values), 0.0


def eq_stats(lin, args):
    values = _channel_values(lin, args.channel)
    bins = int(args.bins)
    return np.stack([np.bincount(np.minimum((values[..., c] * bins).astype(int), bins - 1).ravel(), minlength=bins)
                     for c in range(values.shape[-1])]).astype(float)


def equalise_values(values, hist):
    """Map 0..1 values (H x W x C) through each channel's cumulative histogram; the first occupied bin goes to 0."""
    bins = hist.shape[1]
    out = np.empty_like(values)
    for c in range(values.shape[-1]):
        cdf = np.cumsum(hist[c])
        nonzero = cdf[cdf > 0]
        first = nonzero[0] if len(nonzero) else 0.0
        lut = np.clip((cdf - first) / max(cdf[-1] - first, 1e-9), 0, 1)
        out[..., c] = lut[np.minimum((values[..., c] * bins).astype(int), bins - 1)]
    return out


def equalise(lin, args, stats=None):
    hist = stats if stats is not None else eq_stats(lin, args)
    bins = hist.shape[1]
    values = _channel_values(lin, args.channel)
    new_values = equalise_values(values, hist)
    out, outside = _from_channel_values(lin, new_values, args.channel)
    report = {"channel": args.channel, "bins": bins, "fine_detail_gain": _fine_gain(values.mean(-1), new_values.mean(-1)),
              "pushed_out_of_gamut": round(outside, 5), **clipping(out)}
    if args.channel == "rgb":
        report["mean_hue_shift_degrees"] = hue_shift(lin, out)
    return out, report


# ---------------------------------------------------------------- CLAHE
def _tile_grid(shape, tiles):
    """Tile size as OpenCV computes it: exact division when both sides divide evenly; otherwise each side is
    padded by (tiles - size % tiles), which adds a whole tile's worth of rows to a side that already divides."""
    ty, tx = tiles
    if ty < 1 or tx < 1:
        raise ValueError("tiles must be at least 1,1")
    h, w = shape
    if h % ty == 0 and w % tx == 0:
        return ty, tx, h // ty, w // tx
    return ty, tx, (h + ty - h % ty) // ty, (w + tx - w % tx) // tx


def clahe_stats(lin, args):
    ty, tx = (int(v) for v in args.tiles.split(","))
    return clahe_histograms(_channel_values(lin, "luminance")[..., 0], (ty, tx), int(args.bins))


def clahe_histograms(values, tiles, bins):
    """Per-tile histograms of 0..1 values; the image is padded by reflection to whole tiles, as OpenCV does."""
    ty, tx, th, tw = _tile_grid(values.shape, tiles)
    padded = np.pad(values, ((0, ty * th - values.shape[0]), (0, tx * tw - values.shape[1])), mode="reflect")
    q = np.minimum((padded * bins).astype(int), bins - 1)
    hist = np.zeros((ty, tx, bins))
    for i in range(ty):
        for j in range(tx):
            hist[i, j] = np.bincount(q[i * th:(i + 1) * th, j * tw:(j + 1) * tw].ravel(), minlength=bins)
    return hist


def _clip_hist(hist, limit):
    """Clip each bin at `limit` and spread the excess evenly, then the remainder one bin at a time (OpenCV)."""
    bins = len(hist)
    clipped = np.minimum(hist, limit)
    excess = float((hist - clipped).sum())
    batch = math.floor(excess / bins)
    residual = int(excess - batch * bins)
    clipped += batch
    if residual:
        step = max(bins // residual, 1)
        for k in range(0, bins, step):
            if residual <= 0:
                break
            clipped[k] += 1
            residual -= 1
    return clipped


def clahe(lin, args, stats=None):
    hist = stats if stats is not None else clahe_stats(lin, args)
    values = _channel_values(lin, "luminance")[..., 0]
    new_l, limit, luts = clahe_values(values, hist, finite(args.clip, "clip", 0.01))
    ty, tx, bins = hist.shape
    out, outside = with_lightness(np.clip(lin, 0, None), new_l)
    gain, spread = _clahe_side_effects(luts, hist)
    return out, {"tiles": [ty, tx], "clip": args.clip, "clip_limit_counts": limit, "bins": bins,
                 "max_local_gain": gain, "regional_mapping_spread": spread,
                 "fine_detail_gain": _fine_gain(values, new_l),
                 "pushed_out_of_gamut": round(outside, 5), **clipping(out)}


def _clahe_side_effects(luts, hist):
    """Steepest slope any tile mapping applies to its occupied tones (noise there is multiplied by about this),
    and the frequency-weighted spread of outputs one input tone receives across tiles (blotching/halo risk)."""
    bins = luts.shape[-1]
    slope = np.diff(luts, axis=-1) * (bins - 1)
    occupied = hist[..., 1:] > 0
    gain = float(slope[occupied].max()) if occupied.any() else 0.0
    spread_by_bin = luts.max(axis=(0, 1)) - luts.min(axis=(0, 1))
    weight = hist.sum(axis=(0, 1))
    spread = float((spread_by_bin * weight).sum() / max(weight.sum(), 1))
    return round(gain, 3), round(spread, 4)


def _fine_gain(before, after):
    """Ratio of 3x3 high-pass energy after/before an operation on a 0..1 plane. Noise and fine texture are
    amplified together, so a large value on a noisy source means the noise grew by about that much."""
    def hf(v):
        return float(np.std(v - box_blur(v, 1)))
    return round(hf(after) / max(hf(before), 1e-9), 3)


def clahe_values(values, hist, clip):
    """Contrast-limited equalisation of a 0..1 plane from per-tile histograms.
    Returns (new plane, clip limit in counts, per-tile lookup tables)."""
    ty, tx, bins = hist.shape
    _, _, th, tw = _tile_grid(values.shape, (ty, tx))
    area = th * tw
    limit = max(1.0, math.floor(clip * area / bins))
    luts = np.zeros_like(hist)
    for i in range(ty):
        for j in range(tx):
            cdf = np.cumsum(_clip_hist(hist[i, j], limit))
            luts[i, j] = np.round(cdf * (bins - 1) / area) / (bins - 1)
    q = np.minimum((values * bins).astype(int), bins - 1)
    yy, xx = np.mgrid[0:values.shape[0], 0:values.shape[1]]
    fy, fx = yy / th - 0.5, xx / tw - 0.5
    y1, x1 = np.floor(fy).astype(int), np.floor(fx).astype(int)
    wy, wx = fy - y1, fx - x1
    y2, x2 = np.clip(y1 + 1, 0, ty - 1), np.clip(x1 + 1, 0, tx - 1)
    y1, x1 = np.clip(y1, 0, ty - 1), np.clip(x1, 0, tx - 1)
    top = luts[y1, x1, q] * (1 - wx) + luts[y1, x2, q] * wx
    bottom = luts[y2, x1, q] * (1 - wx) + luts[y2, x2, q] * wx
    return top * (1 - wy) + bottom * wy, limit, luts


# ---------------------------------------------------------------- Retinex
def _scales(args):
    scales = [finite(float(s), "scale", 0.5, 5000) for s in str(args.scales).split(",")]
    if not scales:
        raise ValueError("give at least one Retinex scale")
    return scales


def _retinex_raw(lin, args):
    """log(I) - log(G_sigma * I), averaged over the scales; I is linear luminance or each linear channel."""
    planes = luminance(lin)[..., None] if args.channel == "luminance" else np.clip(lin, 0, None)
    eps = 1e-4
    logs = np.log(planes + eps)
    out = np.zeros_like(planes)
    scales = _scales(args)
    for sigma in scales:
        out += logs - np.log(gaussian_blur(planes, sigma) + eps)
    return out / len(scales)


def _stretch_limits(raw, source, stretch):
    """Per channel: the low/high percentiles of the Retinex output, and the same percentiles of the source
    values they are mapped onto, so the result keeps the source's overall key and range (C x 4)."""
    lo, hi = (finite(float(v), "stretch", 0, 100) for v in str(stretch).split(","))
    if hi <= lo:
        raise ValueError("stretch must be low,high percentiles with high > low")
    return np.array([np.concatenate([np.percentile(raw[..., c], [lo, hi]), np.percentile(source[..., c], [lo, hi])])
                     for c in range(raw.shape[-1])])


def _retinex_source(lin, channel):
    """Values the Retinex result replaces: Oklab L, or encoded sRGB per channel."""
    return _channel_values(lin, channel)


def retinex_stats(lin, args):
    """The percentile limits used to bring the Retinex output back to the source's range (C x 4)."""
    return _stretch_limits(_retinex_raw(lin, args), _retinex_source(lin, args.channel), args.stretch)


def retinex(lin, args, stats=None):
    raw = _retinex_raw(lin, args)
    source = _retinex_source(lin, args.channel)
    limits = stats if stats is not None else _stretch_limits(raw, source, args.stretch)
    span = np.maximum(limits[:, 1] - limits[:, 0], 1e-6)
    unit = np.clip((raw - limits[:, 0]) / span, 0, 1)
    stretched = limits[:, 2] + (limits[:, 3] - limits[:, 2]) * unit
    strength = finite(args.strength, "strength", 0, 1)
    largest = max(_scales(args))
    before_l = _channel_values(lin, "luminance")[..., 0]
    mixed = (1 - strength) * source + strength * stretched
    if args.channel == "luminance":
        out, outside = with_lightness(np.clip(lin, 0, None), mixed[..., 0])
    else:
        out, outside = cc.srgb_decode(mixed), 0.0
    after_l = _channel_values(out, "luminance")[..., 0]
    broad_before, broad_after = gaussian_blur(before_l, largest), gaussian_blur(after_l, largest)

    def spread(v):
        lo, hi = np.percentile(v, [5, 95])
        return round(float(hi - lo), 4)
    return out, {"channel": args.channel, "scales": _scales(args), "strength": strength,
                 "stretch_percentiles": args.stretch, "stretch_limits": limits.round(5).tolist(),
                 "broad_tone_change": round(float(np.mean(np.abs(broad_after - broad_before))), 4),
                 "broad_tone_range_5_95": [spread(broad_before), spread(broad_after)],
                 "mean_hue_shift_degrees": hue_shift(lin, out), "fine_detail_gain": _fine_gain(before_l, after_l),
                 "pushed_out_of_gamut": round(outside, 5), **clipping(out)}


# ---------------------------------------------------------------- homomorphic filtering
def homomorphic(lin, args, stats=None):
    """Filter log luminance with H(f) = (gh - gl)(1 - exp(-c f^2 / f0^2)) + gl, f0 = 1 / cutoff wavelength.
    gl < 1 compresses slow illumination, gh > 1 lifts detail; the median log luminance is restored after."""
    gl = finite(args.gamma_low, "gamma_low", 0, 4)
    gh = finite(args.gamma_high, "gamma_high", 0, 4)
    cutoff = finite(args.cutoff, "cutoff", 2, 1e5)
    c = finite(args.sharpness, "sharpness", 0.05, 20)
    y = luminance(lin)
    log_y = np.log(y + 1e-4)
    pad = max(1, int(min(cutoff, max(y.shape))))
    padded = np.pad(log_y, pad, mode="reflect")
    fy = np.fft.fftfreq(padded.shape[0])[:, None]
    fx = np.fft.rfftfreq(padded.shape[1])[None, :]
    f0 = 1.0 / cutoff
    response = (gh - gl) * (1 - np.exp(-c * (fy ** 2 + fx ** 2) / f0 ** 2)) + gl
    filtered = np.fft.irfft2(np.fft.rfft2(padded) * response, s=padded.shape)[pad:-pad, pad:-pad]
    filtered += np.median(log_y) - np.median(filtered)
    new_y = np.maximum(np.exp(filtered) - 1e-4, 0.0)
    out, _ = scale_to_luminance(np.clip(lin, 0, None), new_y)
    sigma = math.sqrt(c) * cutoff / (math.pi * math.sqrt(2))  # spatial Gaussian matching the transition
    def light_range(v):
        broad = gaussian_blur(v, sigma) / math.log(2)
        lo, hi = np.percentile(broad, [5, 95])
        return round(float(hi - lo), 3)
    l_before = _channel_values(lin, "luminance")[..., 0]
    l_after = _channel_values(out, "luminance")[..., 0]
    return out, {"gamma_low": gl, "gamma_high": gh, "cutoff_px": cutoff, "sharpness": c,
                 "illumination_range_stops_5_95": [light_range(log_y), light_range(np.log(luminance(out) + 1e-4))],
                 "fine_detail_gain": _fine_gain(l_before, l_after), "mean_hue_shift_degrees": hue_shift(lin, out),
                 **clipping(out)}


# ---------------------------------------------------------------- haze removal
def dark_channel(lin, radius):
    return min_filter(np.clip(lin, 0, None).min(axis=-1), radius)


def dehaze_stats(lin, args):
    """Airlight: the mean colour of the 0.1% of pixels with the highest dark channel (the haziest, most
    opaque places). He et al. take the brightest of those pixels; the mean is steadier through a sequence."""
    dark = dark_channel(lin, int(args.patch) // 2)
    count = max(1, int(dark.size * 0.001))
    index = np.argpartition(dark.ravel(), -count)[-count:]
    return np.maximum(lin.reshape(-1, 3)[index].mean(axis=0), 1e-4)


def dehaze(lin, args, stats=None):
    """Invert I = J t + A (1 - t). t = 1 - omega (1 - keep) dark(I / A), refined by a guided filter with the
    luminance as guide, floored at t_min before division."""
    airlight = stats if stats is not None else dehaze_stats(lin, args)
    omega = finite(args.omega, "omega", 0, 1)
    keep = finite(args.keep, "keep", 0, 1)
    t_min = finite(args.t_min, "t_min", 0.01, 1)
    radius = int(args.patch) // 2
    raw_t = 1 - omega * (1 - keep) * dark_channel(lin / airlight, radius)
    guide = luminance(lin)
    t = np.clip(guided_filter(guide, raw_t, int(args.radius), finite(args.eps, "eps", 1e-8, 1)), 0, 1)
    floored = np.maximum(t, t_min)
    out = (lin - airlight) / floored[..., None] + airlight
    y_air = float(airlight @ LUMA)
    local_var = box_blur(guide * guide, 7) - box_blur(guide, 7) ** 2
    sky = (guide > 0.8 * y_air) & (local_var < 1e-4)
    report = {"airlight_linear_rgb": [round(float(a), 5) for a in airlight], "omega": omega, "keep": keep,
              "t_min": t_min, "patch": int(args.patch), "guided_radius": int(args.radius), "eps": args.eps,
              "transmission": {"min": round(float(t.min()), 4), "median": round(float(np.median(t)), 4),
                               "mean": round(float(t.mean()), 4)},
              "unstable_fraction_t_below_0_2": round(float(np.mean(t < 0.2)), 5),
              "floored_fraction": round(float(np.mean(t < t_min)), 5),
              "max_noise_gain": round(float(1 / floored.min()), 3),
              "sky_like_fraction": round(float(np.mean(sky)), 5),
              "mean_hue_shift_degrees": hue_shift(lin, out),
              "negative_after_recovery": round(float(np.mean(np.any(out < 0, axis=-1))), 5),
              **clipping(out)}
    return np.clip(out, 0, None), report, t


# ---------------------------------------------------------------- tone and texture bands
_BINOMIAL = np.array([1.0, 4.0, 6.0, 4.0, 1.0]) / 16.0


def _blur5(a):
    """5-tap binomial blur along both axes, edges mirrored without repeating the edge sample (reflect-101)."""
    out = a
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (2, 2)
        padded = np.pad(out, pad, mode="reflect")
        n = out.shape[axis]
        out = sum(_BINOMIAL[k] * np.take(padded, np.arange(k, k + n), axis=axis) for k in range(5))
    return out


def pyr_down(a):
    return _blur5(a)[::2, ::2]


def pyr_up(a, shape):
    """Upsample to `shape` (rows, cols) by zero insertion and the same kernel, scaled by 4: computed at twice
    the coarse size and cropped, which is what OpenCV's pyrUp does for odd sizes too."""
    up = np.zeros((2 * a.shape[0], 2 * a.shape[1]) + a.shape[2:])
    up[::2, ::2] = a
    return (_blur5(up) * 4)[:shape[0], :shape[1]]


def laplacian_pyramid(a, levels):
    """(detail bands fine to coarse, residual). Each band is a level minus the expansion of the next, so
    reconstruction with the same expansion is exact whatever the filter."""
    bands, current = [], a
    for _ in range(levels):
        if min(current.shape[:2]) < 4:
            break
        down = pyr_down(current)
        bands.append(current - pyr_up(down, current.shape))
        current = down
    return bands, current


def reconstruct(bands, residual):
    current = residual
    for band in reversed(bands):
        current = band + pyr_up(current, band.shape)
    return current


def gaussian_pyramid(a, levels):
    out = [a]
    for _ in range(levels):
        out.append(pyr_down(out[-1]))
    return out


def _halo_fraction(source_l, result_l, gain=1.0, reach=8):
    """Share of the ring around strong edges (2 to `reach` px away) where the result has gained slope the
    source did not have: the gradual dark or bright band beside an edge that reads as a halo. A tone change
    that keeps plateaus flat adds no slope there; detail gains are allowed for by `gain`."""
    def slope(plane):
        gy, gx = np.gradient(plane)
        return np.hypot(gx, gy)
    g_s, g_r = slope(source_l), slope(result_l)
    strong = (g_s > max(np.percentile(g_s, 98), 1e-3)).astype(float)
    ring = (box_blur(strong, reach) > 0) & ~(box_blur(strong, 1) > 0)
    if not ring.any():
        return 0.0
    spurious = g_r > gain * g_s + 0.004
    return round(float(np.mean(spurious[ring])), 5)


def bands(lin, args, stats=None):
    """Edit tone and texture by scale in Oklab. Pyramid split: a Laplacian pyramid of --levels detail bands,
    each scaled by its --detail-gains entry (fine to coarse), and the coarse residual's contrast scaled by
    --base-gain around its mean. Guided split: one edge-aware base (guided filter) and the detail left over,
    which keeps strong edges out of the detail band and so avoids halos when the base is compressed.
    --blend with --mask first merges another picture band by band (Burt and Adelson), so a seam is as wide
    as each band's scale and no wider."""
    lab = cc.linear_srgb_to_oklab(lin)
    channels = slice(0, 1) if args.channel == "lightness" else slice(0, 3)
    gains = [finite(float(g), "detail gain", 0, 8) for g in str(args.detail_gains).split(",")]
    base_gain = finite(args.base_gain, "base_gain", 0, 4)
    report = {"split": args.split, "channel": args.channel, "detail_gains": gains, "base_gain": base_gain}
    if getattr(args, "blend", None):
        other, _, _ = load_linear(args.blend, args.encoding)
        mask_array, _ = read_image(args.mask)
        mask = mask_array[..., 0]
        if other.shape != lin.shape or mask.shape != lin.shape[:2]:
            raise ValueError("--blend picture and --mask must match the input size")
        lab_b = cc.linear_srgb_to_oklab(other)
        levels = len(gains) if args.split == "pyramid" else 5
        bands_a, res_a = laplacian_pyramid(lab, levels)
        bands_b, res_b = laplacian_pyramid(lab_b, levels)
        masks = gaussian_pyramid(mask, len(bands_a))
        merged = [m[..., None] * b + (1 - m[..., None]) * a for a, b, m in zip(bands_a, bands_b, masks)]
        m = masks[len(bands_a)][..., None]
        lab = reconstruct(merged, m * res_b + (1 - m) * res_a)
        hard = np.where(mask[..., None] > 0.5, lab_b, cc.linear_srgb_to_oklab(lin))
        report["blend"] = {"other": str(args.blend), "levels": len(bands_a),
                           "mean_difference_from_hard_cut": round(float(np.abs(lab - hard)[..., 0].mean()), 5)}
    target = lab[..., channels]
    if args.split == "pyramid":
        detail, residual = laplacian_pyramid(target, len(gains))
        if len(detail) < len(gains):
            raise ValueError(f"the picture supports only {len(detail)} pyramid levels")
        identity = float(np.max(np.abs(reconstruct(detail, residual) - target)))
        mean = residual.mean(axis=(0, 1))
        edited = reconstruct([g * d for g, d in zip(gains, detail)], mean + base_gain * (residual - mean))
        report["band_rms_before"] = [round(float(np.sqrt(np.mean(d ** 2))), 5) for d in detail]
        report["band_rms_after"] = [round(float(np.sqrt(np.mean((g * d) ** 2))), 5) for g, d in zip(gains, detail)]
        report["reconstruction_error"] = identity
        report["finest_band_wavelength_px"], report["coarsest_band_wavelength_px"] = 2, 2 ** len(gains)
    else:
        if len(gains) != 1:
            raise ValueError("the guided split has one detail band: give one --detail-gains value")
        base = np.stack([guided_filter(target[..., c], target[..., c], int(args.radius),
                                       finite(args.eps, "eps", 1e-8, 1)) for c in range(target.shape[-1])], -1)
        detail = target - base
        mean = base.mean(axis=(0, 1))
        edited = mean + base_gain * (base - mean) + gains[0] * detail
        report["detail_rms_before"] = round(float(np.sqrt(np.mean(detail ** 2))), 5)
        report["guided_radius"], report["eps"] = int(args.radius), args.eps
    out_lab = lab.copy()
    out_lab[..., channels] = edited
    out = cc.oklab_to_linear_srgb(out_lab)
    reach = 2 ** len(gains) if args.split == "pyramid" else int(args.radius)
    report.update({"halo_fraction": _halo_fraction(lab[..., 0], out_lab[..., 0], max(max(gains), 1.0), max(reach, 4)),
                   "mean_hue_shift_degrees": hue_shift(lin, out),
                   "pushed_out_of_gamut": round(float(np.mean(np.any((out < -1e-4) | (out > 1 + 1e-4), axis=-1))), 5),
                   **clipping(out)})
    return np.clip(out, 0, None), report


# ---------------------------------------------------------------- spill suppression
def despill(lin, args, stats=None):
    """Limit the screen channel of a keyed foreground to a function of the other two (linear light):
    average (the usual, moderate), max (gentle, keeps yellows and cyans) or min (strong). The amount removed
    can be put back as neutral light (luminance kept) or as the new background's colour, so edges do not
    darken. --protect excludes regions whose screen colour is real."""
    screen = 1 if args.screen == "green" else 2
    others = lin[..., [i for i in range(3) if i != screen]]
    limit = {"average": others.mean(axis=-1), "max": others.max(axis=-1), "min": others.min(axis=-1)}[args.method]
    spill = np.maximum(lin[..., screen] - limit, 0) * finite(args.strength, "strength", 0, 1)
    if args.protect:
        protect, _ = read_image(args.protect)
        if protect.shape[:2] != lin.shape[:2]:
            raise ValueError("--protect must match the input size")
        spill *= 1 - np.clip(protect[..., 0], 0, 1)
    out = lin.copy()
    out[..., screen] -= spill
    lost = spill * LUMA[screen]
    if args.replace == "luminance":
        out += lost[..., None]
    elif args.replace != "none":
        colour = cc.srgb_decode(np.asarray(parse_hex(args.replace)[0]))
        out += (lost / max(float(colour @ LUMA), 1e-6))[..., None] * colour
    alpha = getattr(args, "current_alpha", None)
    changed = spill > 1e-3
    report = {"screen": args.screen, "method": args.method, "replace": args.replace,
              "changed_fraction": round(float(changed.mean()), 5),
              "mean_spill_removed": round(float(spill[changed].mean()), 5) if changed.any() else 0.0,
              "mean_hue_shift_degrees": hue_shift(lin, out), **clipping(out)}
    if alpha is not None:
        solid, edge = alpha > 0.99, (alpha > 0.01) & (alpha <= 0.99)
        report["changed_in_solid_foreground"] = round(float(changed[solid].mean()), 5) if solid.any() else 0.0
        report["changed_on_soft_edges"] = round(float(changed[edge].mean()), 5) if edge.any() else 0.0
    report["_spill"] = spill
    return out, report


# ---------------------------------------------------------------- noise measurement
_IMMERKAER = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float64)


def _noise_sigma(plane, mask=None):
    """Immerkaer (1996): the Laplacian-difference operator cancels smooth signal; sigma = sqrt(pi/2) mean|r| / 6.
    Strong edges leak into r, so only pixels below the 90th percentile of gradient are used."""
    h, w = plane.shape
    r = sum(_IMMERKAER[i, j] * plane[i:h - 2 + i, j:w - 2 + j] for i in range(3) for j in range(3))
    gy, gx = np.gradient(plane)
    grad = np.hypot(gx, gy)[1:-1, 1:-1]
    keep = grad <= np.percentile(grad, 90)
    if mask is not None:
        keep &= mask[1:-1, 1:-1]
    return float(math.sqrt(math.pi / 2) * np.abs(r[keep]).mean() / 6) if keep.sum() > 50 else None


def noise(lin, args, stats=None):
    """Measure noise in the file's own code values: per channel, as Y'CbCr luma and chroma, and by brightness,
    so a denoiser's strength can be set per channel and the signal-dependence seen. The picture is unchanged."""
    codes = np.clip(cc.srgb_encode(np.clip(lin, 0, 1)), 0, 1) if args.encoding == "srgb" else lin
    kr, kb = 0.2126, 0.0722
    y = kr * codes[..., 0] + (1 - kr - kb) * codes[..., 1] + kb * codes[..., 2]
    cb, cr = (codes[..., 2] - y) / (2 * (1 - kb)), (codes[..., 0] - y) / (2 * (1 - kr))
    smooth = box_blur(y, 3)
    levels = []
    edges = np.percentile(smooth, [0, 20, 40, 60, 80, 100])
    def r5(v):
        return None if v is None else round(v, 5)
    for lo, hi in zip(edges[:-1], edges[1:]):
        band = (smooth >= lo) & (smooth <= hi)
        levels.append({"level": round(float((lo + hi) / 2), 3), "luma_sigma": r5(_noise_sigma(y, band))})
    luma, s_cb, s_cr = _noise_sigma(y), _noise_sigma(cb), _noise_sigma(cr)
    if luma is None or s_cb is None or s_cr is None:
        raise ValueError("the picture is too small to measure noise")
    report = {"domain": "encoded code values 0..1" if args.encoding == "srgb" else "linear values",
              "sigma_rgb": [r5(_noise_sigma(codes[..., c])) for c in range(3)],
              "sigma_luma": r5(luma), "sigma_cb": r5(s_cb), "sigma_cr": r5(s_cr),
              "chroma_to_luma": round(max(s_cb, s_cr) / max(luma, 1e-9), 3), "sigma_8bit_codes": round(luma * 255, 2),
              "by_brightness": levels}
    return lin, report


# ---------------------------------------------------------------- file handling
OPERATIONS = {
    "white-balance": (white_balance, wb_stats),
    "exposure": (exposure, None),
    "power": (power, None),
    "equalise": (equalise, eq_stats),
    "clahe": (clahe, clahe_stats),
    "retinex": (retinex, retinex_stats),
    "homomorphic": (homomorphic, None),
    "dehaze": (dehaze, dehaze_stats),
    "bands": (bands, None),
    "despill": (despill, None),
    "noise": (noise, None),
}


def load_linear(path, encoding):
    """Read a file and return (linear RGB, alpha or None, info). Grey becomes RGB; .hdr is always linear."""
    array, info = read_image(path)
    alpha = None
    if array.shape[-1] in (2, 4):
        alpha = array[..., -1].copy()
        array = array[..., :-1]
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    linear = info["format"] == "hdr" or encoding == "linear"
    return (array if linear else cc.srgb_decode(array)), alpha, info


def save_linear(path, lin, alpha, encoding, bits, force, sources):
    """Write linear RGB back in the input's encoding (.hdr always linear); alpha passes through untouched."""
    suffix = Path(path).suffix.lower()
    values = lin if (suffix == ".hdr" or encoding == "linear") else cc.srgb_encode(np.clip(lin, 0, 1))
    if alpha is not None and suffix != ".hdr":
        values = np.concatenate([values, alpha[..., None]], axis=-1)
    return write_image(path, values, bits=bits, force=force, sources=sources)


def run_operation(name, lin, args, stats=None):
    """-> (result, report, extra map or None): dehaze's transmission, despill's removed-spill amount."""
    function = OPERATIONS[name][0]
    result = function(lin, args, stats)
    if name == "dehaze":
        out, report, t = result
        return out, report, t
    out, report = result
    return out, report, report.pop("_spill", None)


# ---------------------------------------------------------------- findings
def findings_for(name, before, report):
    """Turn measured side effects into PASS/WARN findings. Thresholds are review prompts, not verdicts on taste."""
    found = []
    after_clip = report.get("highlights_clipped", report.get("after", {}).get("highlights_clipped", 0.0))
    if after_clip > before["highlights_clipped"] + 0.01:
        found.append(finding("WARN", "highlights-clipped",
                             f"{after_clip:.1%} of pixels now clip (was {before['highlights_clipped']:.1%})"))
    crushed = report.get("shadows_crushed", report.get("after", {}).get("shadows_crushed", 0.0))
    if crushed > before["shadows_crushed"] + 0.01:
        found.append(finding("WARN", "shadows-crushed", f"{crushed:.1%} of pixels are now at black"))
    if report.get("mean_hue_shift_degrees", 0) > 5:
        found.append(finding("WARN", "hue-shift", f"colours moved {report['mean_hue_shift_degrees']} degrees of "
                             "hue on average; a luminance-only variant keeps them"))
    if report.get("pushed_out_of_gamut", 0) > 0.01:
        found.append(finding("WARN", "out-of-gamut", f"{report['pushed_out_of_gamut']:.1%} of pixels left the "
                             "sRGB gamut when lightness changed and were clipped on output"))
    if report.get("fine_detail_gain", 1) > 2.5:
        found.append(finding("WARN", "detail-amplified", f"fine detail (and any noise) grew {report['fine_detail_gain']}x"))
    if name == "clahe":
        if report["max_local_gain"] > 4:
            found.append(finding("WARN", "local-gain", f"a tile mapping steepens some tones {report['max_local_gain']}x; "
                                 "lower --clip if noise or grain becomes visible"))
        if report["regional_mapping_spread"] > 0.25:
            found.append(finding("WARN", "regional-spread", "the same input tone lands far apart in different "
                                 "regions; look for halos and blotches, or use more tiles with a lower clip"))
    if name == "dehaze":
        if report["unstable_fraction_t_below_0_2"] > 0.05:
            found.append(finding("WARN", "dense-haze", f"{report['unstable_fraction_t_below_0_2']:.1%} of the frame "
                                 "had transmission under 0.2; recovery there amplifies noise and invents colour"))
        if report["sky_like_fraction"] > 0.1:
            found.append(finding("WARN", "sky-violates-prior", "large bright smooth regions (sky, haze-coloured walls) "
                                 "break the dark-channel assumption; raise --keep or mask them"))
        if report["negative_after_recovery"] > 0.01:
            found.append(finding("WARN", "airlight-too-bright", "recovery pushed pixels below zero; the airlight "
                                 "estimate is brighter than parts of the scene"))
    if name == "white-balance" and report["cast_after"] > report["cast_before"]:
        found.append(finding("WARN", "cast-increased", "the measured region is further from neutral after balancing"))
    if name == "bands":
        if report["halo_fraction"] > 0.05:
            found.append(finding("WARN", "halos", f"{report['halo_fraction']:.0%} of the band beside strong edges gained "
                                 "slope the source did not have (halos, rims or ringing): use the guided split, or "
                                 "gentler base, coarse or finest gains"))
        if report.get("reconstruction_error", 0) > 1e-6:
            found.append(finding("FAIL", "reconstruction", "the unedited pyramid does not rebuild the picture"))
    if name == "despill":
        if report.get("changed_in_solid_foreground", 0) > 0.3:
            found.append(finding("WARN", "solid-areas-changed", f"{report['changed_in_solid_foreground']:.0%} of the solid "
                                 "foreground lost screen colour: genuine greens or blues may be damaged; --protect them "
                                 "or use --method max"))
    if name == "noise":
        if report["chroma_to_luma"] > 1.5:
            found.append(finding("WARN", "chroma-noise", f"chroma noise is {report['chroma_to_luma']}x the luma noise: "
                                 "denoise colour more strongly than lightness"))
        levels = [l["luma_sigma"] for l in report["by_brightness"] if l["luma_sigma"]]
        if len(levels) >= 2 and levels[0] > 2 * levels[-1]:
            found.append(finding("WARN", "shadow-noise", "the darkest fifth is more than twice as noisy as the "
                                 "brightest: lifted shadows or under-exposure; denoise before lifting"))
    return found or [finding("PASS", "no-side-effects-flagged", "no measured side effect crossed a review threshold")]


def side_by_side(before, after):
    gap = np.ones((before.shape[0], 4, 3))
    return np.concatenate([before, gap, after], axis=1)


# ---------------------------------------------------------------- single image and sequence runs
def _over(lin, alpha, colour_hex):
    background = cc.srgb_decode(np.asarray(parse_hex(colour_hex)[0]))
    return lin * alpha[..., None] + background * (1 - alpha[..., None])


def run_single(args):
    lin, alpha, info = load_linear(args.input, args.encoding)
    before = clipping(lin)
    args.current_alpha = alpha
    out, report, extra = run_operation(args.operation, lin, args)
    written = []
    if args.out:
        written.append(save_linear(args.out, out, alpha, args.encoding, args.bits, args.force, [args.input]))
    if args.operation == "dehaze" and args.transmission_out:
        written.append(write_image(args.transmission_out, extra[..., None], bits=16, force=args.force,
                                   sources=[args.input]))
    if args.operation == "despill":
        if args.spill_out:
            written.append(write_image(args.spill_out, np.clip(extra / max(float(extra.max()), 1e-6), 0, 1)[..., None],
                                       bits=16, force=args.force, sources=[args.input]))
        if args.check_backgrounds:
            if alpha is None:
                raise ValueError("--check-backgrounds needs a foreground with alpha")
            tiles = [np.concatenate([_over(lin, alpha, c), np.ones((lin.shape[0], 4, 3)), _over(out, alpha, c)], 1)
                     for c in args.check_backgrounds.split(",")]
            sheet = np.concatenate([np.concatenate([t, np.ones((4, t.shape[1], 3))], 0) for t in tiles], 0)
            written.append(save_linear(args.check_out, sheet, None, "srgb", 8, args.force, [args.input]))
    if args.side_by_side:
        pair = side_by_side(lin, out)
        written.append(save_linear(args.side_by_side, pair, None, args.encoding, args.bits, args.force, [args.input]))
    findings = findings_for(args.operation, before, report)
    return {"operation": args.operation, "input": str(args.input), "input_info": info, "encoding": args.encoding,
            "before": before, "result": report, "outputs": written, "findings": findings, "status": overall(findings)}


def _pool(stats, index, window):
    half = window // 2
    lo, hi = max(0, index - half), min(len(stats), index + half + 1)
    return np.mean(np.stack(stats[lo:hi]), axis=0)


def run_sequence(args):
    frames = list_frames(args.frames, args.pattern)
    window = int(args.window)
    if window < 1 or window % 2 == 0:
        raise ValueError("--window must be an odd number of frames, 1 or more")
    stats_fn = OPERATIONS[args.operation][1]
    stats, shape = [], None
    for path in frames:
        lin, _, _ = load_linear(path, args.encoding)
        if shape is not None and lin.shape != shape:
            raise ValueError(f"{path.name} is {lin.shape[1]}x{lin.shape[0]}; frames must share a size")
        shape = lin.shape
        if stats_fn is not None:
            stats.append(stats_fn(lin, args))
    if getattr(args, "blend", None):
        raise ValueError("--blend works on a single picture; blend frames one at a time with their own masks")
    out_dir = Path(args.out_dir) if args.out_dir else None
    rows, l_before, l_after, findings = [], [], [], []
    for i, path in enumerate(frames):
        lin, alpha, _ = load_linear(path, args.encoding)
        pooled = _pool(stats, i, window) if stats_fn is not None else None
        args.current_alpha = alpha
        out, report, _ = run_operation(args.operation, lin, args, pooled)
        suffix = path.suffix.lower() if path.suffix.lower() in (".png", ".hdr", ".npy") else ".png"
        target = None
        if out_dir is not None:
            target = save_linear(out_dir / (path.stem + suffix), out, alpha, args.encoding, args.bits, args.force,
                                 list(frames))
        l_before.append(float(_channel_values(lin, "luminance").mean()))
        l_after.append(float(_channel_values(out, "luminance").mean()))
        frame_findings = [f for f in findings_for(args.operation, clipping(lin), report) if f["status"] != "PASS"]
        for f in frame_findings:
            f["frame"] = path.name
        findings += frame_findings
        rows.append({"frame": path.name, "output": target, "result": report})
    added = np.abs(np.diff(l_after) - np.diff(l_before)) if len(frames) > 1 else np.zeros(1)
    flicker = round(float(added.max()), 4)
    if flicker > 0.02:
        findings.append(finding("WARN", "added-flicker", f"the operation changed frame-to-frame mean lightness by up "
                                f"to {flicker} Oklab L more than the source did; widen --window",
                                frame=frames[int(added.argmax()) + 1].name))
    findings = findings or [finding("PASS", "sequence-stable", "no frame crossed a review threshold and the "
                                     "operation added no visible mean-lightness pumping")]
    return {"operation": args.operation, "frames": len(frames), "window": window, "pooled": stats_fn is not None,
            "added_mean_lightness_flicker_max": flicker, "mean_lightness_before": [round(v, 4) for v in l_before],
            "mean_lightness_after": [round(v, 4) for v in l_after], "per_frame": rows, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- deflicker: steady exposure through a sequence
def _deflicker_samples(lin, channel, stride, region):
    """Values a frame's level is measured on (luminance, or each linear channel), every `stride`-th pixel,
    inside `region` when given; with each sample's largest and smallest value, to find clipped or black ones."""
    if region is not None:
        x, y, w, h = region
        lin = lin[y:y + h, x:x + w]
    lin = np.clip(lin[::stride, ::stride], 0, None).reshape(-1, 3)
    values = (lin @ LUMA)[:, None] if channel == "luminance" else lin
    low = values[:, 0] if channel == "luminance" else lin.min(axis=-1)
    return values.astype(np.float32), lin.max(axis=-1).astype(np.float32), low.astype(np.float32)


def _trimmed_level(values, usable, trim=5.0):
    """log2 of the mean of the usable samples between the trim and 100 - trim percentiles, per column. A gain
    scales every sample, so it moves this level by exactly the gain whatever the picture holds."""
    levels = []
    for c in range(values.shape[-1]):
        v = values[usable, c].astype(np.float64)
        lo, hi = np.percentile(v, [trim, 100 - trim])
        kept = v[(v >= lo) & (v <= hi)]
        levels.append(math.log2(max(float(kept.mean()), 1e-12)))
    return np.array(levels)


def deflicker_targets(levels, window, target):
    """Per-frame target level (log2, frames x columns) from a window of `window` frames, shifted rather than
    shortened at the ends of the sequence: its mean ('level') or a straight line fitted through it and read at
    the frame ('trend'). Inside the sequence the two agree; at the ends the line keeps a ramp running to the
    first and last frames, while the mean holds them at the window's average. A window as long as the sequence
    holds the whole shot to one level, or to one straight drift."""
    n = len(levels)
    w = min(window, n)
    out = np.empty_like(levels)
    for i in range(n):
        lo = min(max(0, i - w // 2), n - w)
        segment = levels[lo:lo + w]
        if target == "trend" and w >= 3:
            design = np.stack([np.ones(w), np.arange(lo, lo + w) - i], 1)
            out[i] = np.linalg.lstsq(design, segment, rcond=None)[0][0]
        else:
            out[i] = segment.mean(axis=0)
    return out


def _sustained_runs(correction, noise, minimum=3):
    """Runs of at least `minimum` frames whose correction keeps one sign and exceeds twice the frame-to-frame
    noise (and 0.05 stops). Random flicker alternates; a run like this means the target was flattening a real
    change shorter than the window: a lighting cue, a fade or a cut. Returns (first, last) frame indices."""
    limit = max(2 * noise, 0.05)
    sign = np.sign(correction) * (np.abs(correction) > limit)
    runs, start = [], None
    for i in range(len(sign) + 1):
        s = sign[i] if i < len(sign) else 0
        if start is not None and (s == 0 or s != sign[start]):
            if i - start >= minimum:
                runs.append((start, i - 1))
            start = None
        if start is None and s != 0:
            start = i
    return runs


def _flicker_summary(level):
    """Frame-to-frame change of a level series, in stops, and its jitter: the RMS second difference over
    sqrt(6), which estimates the standard deviation of frame-by-frame flicker while ignoring a steady ramp."""
    steps = np.diff(level)
    curve = np.diff(level, 2)
    return {"frame_to_frame_rms": round(float(np.sqrt(np.mean(steps ** 2))), 4),
            "frame_to_frame_max": round(float(np.abs(steps).max()), 4),
            "jitter_rms": round(float(np.sqrt(np.mean(curve ** 2)) / math.sqrt(6)), 4)}


def run_deflicker(args):
    """Bring every frame's measured level to a target taken from its neighbours, by one gain (luminance) or one
    gain per channel (rgb) in linear light, then decode the written frames and measure them again."""
    frames = list_frames(args.frames, args.pattern)
    window = int(args.window)
    if window < 3 or window % 2 == 0:
        raise ValueError("--window must be an odd number of frames, 3 or more")
    if len(frames) < 3:
        raise ValueError("deflicker needs at least three frames")
    region = None
    if args.region:
        region = tuple(int(v) for v in args.region.split(","))
        if len(region) != 4 or region[2] < 1 or region[3] < 1 or min(region[:2]) < 0:
            raise ValueError("--region is x,y,w,h with a positive width and height")
    samples, highs, lows, shape, info = [], [], [], None, None
    for path in frames:
        lin, _, info = load_linear(path, args.encoding)
        if shape is None:
            shape = lin.shape
            if region is not None and (region[0] + region[2] > shape[1] or region[1] + region[3] > shape[0]):
                raise ValueError(f"--region {args.region} does not fit inside {shape[1]}x{shape[0]} frames")
            area = region[2] * region[3] if region is not None else shape[0] * shape[1]
            stride = max(1, int(math.sqrt(area / 40000)))
        elif lin.shape != shape:
            raise ValueError(f"{path.name} is {lin.shape[1]}x{lin.shape[0]}; frames must share a size")
        values, high, low = _deflicker_samples(lin, args.channel, stride, region)
        samples.append(values)
        highs.append(high)
        lows.append(low)
    floating = info["bits"] == "float" or args.encoding == "linear"
    clip_level = np.inf if info["bits"] == "float" else (0.98 if floating else float(cc.srgb_decode(np.array(0.98))))
    black_level = 1e-4 if floating else float(cc.srgb_decode(np.array(0.02)))
    usable = np.all((np.stack(highs) < clip_level) & (np.stack(lows) > black_level), axis=0)
    if usable.mean() < 0.05:
        raise ValueError(f"only {usable.mean():.1%} of the measured pixels stay unclipped and above black in every "
                         "frame; give --region on a static, well-exposed reference such as a grey card")
    levels = np.stack([_trimmed_level(s, usable) for s in samples])
    targets = deflicker_targets(levels, window, args.target)
    gains = targets - levels
    out_dir = Path(args.out_dir)
    rows, after, clip_before, clip_after = [], [], [], []
    for i, path in enumerate(frames):
        lin, alpha, _ = load_linear(path, args.encoding)
        out = lin * (2.0 ** gains[i])
        suffix = path.suffix.lower() if path.suffix.lower() in (".png", ".hdr", ".npy") else ".png"
        target = save_linear(out_dir / (path.stem + suffix), out, alpha, args.encoding, args.bits, args.force,
                             list(frames))
        written, _, _ = load_linear(target, args.encoding)
        values, _, _ = _deflicker_samples(written, args.channel, stride, region)
        after.append(_trimmed_level(values, usable))
        clip_before.append(clipping(lin)["highlights_clipped"])
        clip_after.append(clipping(written)["highlights_clipped"])
        rows.append({"frame": path.name, "level_stops": levels[i].round(4).tolist(),
                     "target_stops": targets[i].round(4).tolist(), "gain_stops": gains[i].round(4).tolist(),
                     "level_after_stops": after[-1].round(4).tolist(), "highlights_clipped_after": clip_after[-1],
                     "output": target})
    after = np.stack(after)
    weight = np.array([1.0]) if args.channel == "luminance" else LUMA
    level_y, target_y, after_y = levels @ weight, targets @ weight, after @ weight
    steps = np.diff(level_y)
    noise = 1.4826 * float(np.median(np.abs(steps - np.median(steps)))) / math.sqrt(2)
    report = {"operation": "deflicker", "frames": len(frames), "window": window, "target": args.target,
              "channel": args.channel, "measure": f"region {args.region}" if region else
              "whole frame: pixels unclipped and above black in every frame, mean of the 5-95% range",
              "usable_fraction": round(float(usable.mean()), 4), "sample_stride": stride,
              "frame_noise_stops": round(noise, 4),
              "flicker_stops": {"before": _flicker_summary(level_y), "after": _flicker_summary(after_y)},
              "kept": f"changes slower than about {window} frames follow the target and are kept; anything faster, "
                      "intended or not, is evened out", "per_frame": rows}
    if args.channel == "rgb":
        def colour_steps(lv):
            ratios = np.stack([lv[:, 0] - lv[:, 1], lv[:, 2] - lv[:, 1]], 1)
            return round(float(np.sqrt(np.mean(np.diff(ratios, axis=0) ** 2))), 4)
        report["colour_flicker_stops"] = {"before": colour_steps(levels), "after": colour_steps(after)}
    found = []
    for first, last in _sustained_runs(target_y - level_y, noise):
        found.append(finding("WARN", "sustained-correction", f"frames {frames[first].name} to {frames[last].name} were "
                             "all pushed the same way, beyond the flicker: the window is flattening a real change (a "
                             "lighting cue, a fade or a cut). Split the sequence there and process each part, or "
                             "narrow the window", first=frames[first].name, last=frames[last].name))
    large = [frames[i].name for i in np.flatnonzero(np.abs(gains @ weight) > 1.0)]
    if large:
        found.append(finding("WARN", "large-gain", f"{len(large)} frames moved by more than a stop (first: {large[0]}); "
                             "check for a cut, a misfire or a dropped frame before trusting the correction",
                             frames=large[:20]))
    if max(np.array(clip_after) - np.array(clip_before)) > 0.01:
        found.append(finding("WARN", "highlights-clipped", "raising some frames pushed more than 1% of their pixels "
                             "into clipping; deflicker linear or 16-bit masters, or accept a lower target"))
    if region is not None and usable.mean() < 0.9:
        found.append(finding("WARN", "reference-clipped", f"only {usable.mean():.0%} of the reference region stays "
                             "unclipped and above black in every frame; choose a mid-grey, evenly lit reference"))
    if region is not None:
        # a static reference keeps its pattern once each frame's level is taken out; something passing in front
        # of it, or light falling on it differently from the scene, changes the pattern
        logs = np.stack([np.log2(np.maximum(s[usable].astype(np.float64), 1e-12)) - lv for s, lv in zip(samples, levels)])
        spread = np.percentile(np.abs(logs - np.median(logs, axis=0)), 90, axis=(1, 2))
        report["reference_pattern_change_p90_stops"] = [round(float(v), 4) for v in spread]
        changed = [frames[i].name for i in np.flatnonzero(spread > 0.25)]
        if changed:
            found.append(finding("WARN", "reference-occluded", f"the reference region looks different in "
                                 f"{len(changed)} frames (first: {changed[0]}): something passed in front of it or "
                                 "its light changed on its own; those gains are wrong. Choose a reference nothing "
                                 "crosses, or correct those frames by hand", frames=changed[:20]))
    before_jitter = report["flicker_stops"]["before"]["jitter_rms"]
    after_jitter = report["flicker_stops"]["after"]["jitter_rms"]
    if before_jitter > 0.01 and after_jitter > 0.5 * before_jitter:
        found.append(finding("WARN", "flicker-remains", f"frame-to-frame jitter only fell from {before_jitter} to "
                             f"{after_jitter} stops: the change may be local to part of the frame (moving content, "
                             "rolling-shutter bands), in colour only (try --channel rgb), or clipped"))
    if not any(f["status"] == "WARN" for f in found):
        found.append(finding("PASS", "flicker-reduced", f"frame-to-frame jitter {before_jitter} -> {after_jitter} stops; "
                             f"changes slower than the {window}-frame window were kept"))
    report.update({"findings": found, "status": overall(found)})
    return report


# ---------------------------------------------------------------- command line
def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--input", help="one image (.png, .jpg, .tif, .hdr, .npy)")
    common.add_argument("--out", help="output image for --input")
    common.add_argument("--frames", help="folder of frames to process as a sequence")
    common.add_argument("--pattern", default="*", help="glob for --frames (default all files)")
    common.add_argument("--out-dir", help="output folder for --frames")
    common.add_argument("--window", type=int, default=9, help="odd number of frames whose statistics are pooled")
    common.add_argument("--encoding", choices=("srgb", "linear"), default="srgb",
                        help="how code values in the file are to be read; .hdr is always linear")
    common.add_argument("--bits", type=int, choices=(8, 16), default=8, help="PNG output depth")
    common.add_argument("--side-by-side", help="also write the input and result next to each other")
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing outputs")

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="operation")
    p = sub.add_parser("white-balance", parents=[common])
    p.add_argument("--method", choices=("grey-world", "white-patch", "reference", "gains"), default="grey-world")
    p.add_argument("--percentile", type=float, default=99.0)
    p.add_argument("--region", help="x,y,w,h of a region known to be neutral")
    p.add_argument("--gains", help="r,g,b multipliers in linear light")
    p = sub.add_parser("exposure", parents=[common])
    p.add_argument("--stops", type=float, required=True)
    p = sub.add_parser("power", parents=[common])
    p.add_argument("--gamma", type=float, required=True)
    for name, default in (("--in-low", 0.0), ("--in-high", 1.0), ("--out-low", 0.0), ("--out-high", 1.0)):
        p.add_argument(name, type=float, default=default)
    p.add_argument("--domain", choices=("encoded", "linear"), default="encoded")
    p.add_argument("--channel", choices=("luminance", "rgb"), default="luminance")
    p = sub.add_parser("equalise", parents=[common])
    p.add_argument("--channel", choices=("luminance", "rgb"), default="luminance")
    p.add_argument("--bins", type=int, default=256)
    p = sub.add_parser("clahe", parents=[common])
    p.add_argument("--tiles", default="8,8", help="rows,columns of tiles")
    p.add_argument("--clip", type=float, default=2.0, help="clip limit as a multiple of the mean bin count")
    p.add_argument("--bins", type=int, default=256)
    p = sub.add_parser("retinex", parents=[common])
    p.add_argument("--scales", default="15,80,250", help="Gaussian sigmas in pixels; one value is single-scale")
    p.add_argument("--channel", choices=("luminance", "rgb"), default="luminance")
    p.add_argument("--stretch", default="1,99", help="low,high percentiles mapped to 0 and 1")
    p.add_argument("--strength", type=float, default=1.0, help="blend of the Retinex lightness with the original")
    p = sub.add_parser("homomorphic", parents=[common])
    p.add_argument("--gamma-low", type=float, default=0.6)
    p.add_argument("--gamma-high", type=float, default=1.4)
    p.add_argument("--cutoff", type=float, default=60.0, help="transition wavelength in pixels")
    p.add_argument("--sharpness", type=float, default=1.0)
    p = sub.add_parser("dehaze", parents=[common])
    p.add_argument("--patch", type=int, default=15)
    p.add_argument("--omega", type=float, default=0.95)
    p.add_argument("--keep", type=float, default=0.0, help="fraction of the estimated haze to leave in")
    p.add_argument("--t-min", type=float, default=0.1)
    p.add_argument("--radius", type=int, default=40, help="guided-filter radius")
    p.add_argument("--eps", type=float, default=1e-3, help="guided-filter regularisation")
    p.add_argument("--transmission-out", help="also write the refined transmission map (16-bit grey PNG)")
    p = sub.add_parser("bands", parents=[common])
    p.add_argument("--split", choices=("pyramid", "guided"), default="pyramid")
    p.add_argument("--detail-gains", default="1,1,1,1,1",
                   help="pyramid: one gain per detail band, fine to coarse; guided: one gain for the detail")
    p.add_argument("--base-gain", type=float, default=1.0, help="contrast of the coarse residual or base, around its mean")
    p.add_argument("--channel", choices=("lightness", "lab"), default="lightness",
                   help="edit Oklab L only, or L, a and b together")
    p.add_argument("--radius", type=int, default=16, help="guided split radius in pixels")
    p.add_argument("--eps", type=float, default=0.01, help="guided split regularisation (Oklab L units squared)")
    p.add_argument("--blend", help="another picture to merge in band by band (single pictures only)")
    p.add_argument("--mask", help="where --blend shows: white for the other picture, black for this one")
    p = sub.add_parser("despill", parents=[common])
    p.add_argument("--screen", choices=("green", "blue"), default="green")
    p.add_argument("--method", choices=("average", "max", "min"), default="average")
    p.add_argument("--strength", type=float, default=1.0)
    p.add_argument("--replace", default="luminance", help="none, luminance, or #hex of the new background's light")
    p.add_argument("--protect", help="mask, white where the screen colour is real and must stay")
    p.add_argument("--spill-out", help="also write the removed spill as a grey map")
    p.add_argument("--check-backgrounds", help="#hex,#hex,... : composite before and after over each")
    p.add_argument("--check-out", help="contact sheet for --check-backgrounds")
    sub.add_parser("noise", parents=[common])
    p = sub.add_parser("deflicker", parents=[common],
                       help="even out exposure or lighting flicker through a sequence (--frames only)")
    p.add_argument("--channel", choices=("luminance", "rgb"), default="luminance",
                   help="one gain per frame, or one per channel when the flicker changes colour")
    p.add_argument("--region", help="x,y,w,h of a static, unclipped reference in every frame (grey card, wall); "
                                    "default the whole frame")
    p.add_argument("--target", choices=("trend", "level"), default="trend",
                   help="trend keeps a straight-line drift through each window, ends included; level holds each "
                        "window's mean (with a window longer than the shot, one level for the whole shot)")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.operation:
        parser.error("choose an operation, or pass --self-test")
    try:
        if args.operation == "white-balance":
            if args.method == "reference" and not args.region:
                raise ValueError("--method reference needs --region x,y,w,h")
            if args.method == "gains" and not args.gains:
                raise ValueError("--method gains needs --gains r,g,b")
        if args.operation == "bands" and bool(args.blend) != bool(args.mask):
            raise ValueError("--blend and --mask go together")
        if args.operation == "despill" and args.check_backgrounds and not args.check_out:
            raise ValueError("--check-backgrounds needs --check-out")
        measuring = args.operation == "noise"
        if args.operation == "deflicker":
            if not (args.frames and args.out_dir):
                raise ValueError("deflicker works on a sequence: give --frames and --out-dir")
            result = run_deflicker(args)
        elif args.input and (args.out or measuring):
            result = run_single(args)
        elif args.frames and (args.out_dir or measuring):
            result = run_sequence(args)
        else:
            raise ValueError("give --input and --out, or --frames and --out-dir")
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    emit_json(result, args.report, args.force)
    return 0 if result["status"] != "FAIL" else 1


# ---------------------------------------------------------------- self-test
def _ns(**values):
    return argparse.Namespace(**values)


def self_test():
    import tempfile
    rng = np.random.default_rng(7)
    h, w = 96, 128
    yy, xx = np.mgrid[0:h, 0:w]
    # reflectance: coloured blocks with fine texture; illumination: a broad diagonal falloff
    blocks = np.stack([(xx // 16 % 3) * 0.25 + 0.2, (yy // 16 % 2) * 0.3 + 0.3, ((xx + yy) // 24 % 2) * 0.3 + 0.25], -1)
    texture = 1 + 0.08 * np.sin(xx * 1.3)[..., None] * np.cos(yy * 0.9)[..., None]
    illumination = (0.15 + 0.85 * (xx + yy) / (w + h))[..., None]
    scene = np.clip(blocks * texture * illumination, 0, 1)

    # white balance: a known cast is removed and green (exposure) is untouched
    cast = np.array([1.25, 1.0, 0.8])
    grey = np.full((h, w, 3), 0.18)
    out, rep = white_balance(grey * cast, _ns(method="grey-world"))
    assert np.allclose(out, 0.18, atol=1e-9), rep
    out, rep = white_balance(scene * cast, _ns(method="reference", region="0,0,8,8", percentile=99))
    assert rep["cast_after"] < 1e-6 < rep["cast_before"], rep
    gains = wb_stats(scene, _ns(method="gains", gains="1.1,1,0.9"))
    assert np.allclose(gains, [1.1, 1, 0.9])

    # exposure doubles linear light per stop
    out, rep = exposure(scene, _ns(stops=1.0))
    assert np.allclose(out, scene * 2) and rep["factor"] == 2.0

    # power: identity at gamma 1; luminance mode keeps hue, per-channel encoded mode moves it
    out, _ = power(scene, _ns(gamma=1.0, in_low=0, in_high=1, out_low=0, out_high=1, domain="encoded", channel="rgb"))
    assert np.allclose(out, scene, atol=1e-9)
    _, lum = power(scene, _ns(gamma=2.0, in_low=0, in_high=1, out_low=0, out_high=1, domain="encoded", channel="luminance"))
    _, rgb = power(scene, _ns(gamma=2.0, in_low=0, in_high=1, out_low=0, out_high=1, domain="encoded", channel="rgb"))
    assert lum["mean_hue_shift_degrees"] < 0.5 < rgb["mean_hue_shift_degrees"], (lum, rgb)

    # equalisation stretches a narrow lightness range to the full range
    narrow = cc.oklab_to_linear_srgb(np.stack([0.45 + 0.1 * xx / w, np.zeros_like(xx, float), np.zeros_like(xx, float)], -1))
    out, rep = equalise(narrow, _ns(channel="luminance", bins=256))
    l_out = _channel_values(out, "luminance")[..., 0]
    assert l_out.min() < 0.02 and l_out.max() > 0.98, (l_out.min(), l_out.max())

    # CLAHE: one tile with no effective clip is OpenCV-style global equalisation, round(cdf * 255 / N);
    # the clip bounds every tile mapping's slope (redistributed excess and LUT rounding add about a step each)
    plane = np.clip(rng.normal(0.5, 0.12, (h, w)), 0, 1)
    full, _, _ = clahe_values(plane, clahe_histograms(plane, (1, 1), 256), 1e6)
    q = np.minimum((plane * 256).astype(int), 255)
    expected = np.round(np.cumsum(np.bincount(q.ravel(), minlength=256)) * 255 / plane.size)[q] / 255
    assert np.allclose(full, expected), "single-tile CLAHE must equal global cumulative mapping"
    _, gentle = clahe(scene, _ns(tiles="4,4", clip=1.5, bins=256))
    _, strong = clahe(scene, _ns(tiles="4,4", clip=8.0, bins=256))
    assert gentle["max_local_gain"] <= 1.5 + 2 and gentle["max_local_gain"] < strong["max_local_gain"], (gentle, strong)
    assert gentle["fine_detail_gain"] < strong["fine_detail_gain"], (gentle, strong)

    # Retinex and homomorphic filtering both shrink a broad illumination ramp under fine reflectance detail,
    # when the scales sit between the detail size and the ramp, and keep colour
    ly, lx = np.mgrid[0:64, 0:512]
    checker = np.where(((lx // 4) + (ly // 4)) % 2, 0.6, 0.3)[..., None] * np.array([1.0, 0.8, 0.5])
    lit = checker * (0.08 + 0.92 * lx / 512)[..., None]
    out, rep = retinex(lit, _ns(scales="12,30", channel="luminance", stretch="1,99", strength=1.0))
    assert rep["broad_tone_range_5_95"][1] < 0.5 * rep["broad_tone_range_5_95"][0], rep
    assert rep["mean_hue_shift_degrees"] < 2.0, rep
    out, rep = homomorphic(lit, _ns(gamma_low=0.5, gamma_high=1.3, cutoff=40, sharpness=1.0))
    stops = rep["illumination_range_stops_5_95"]
    assert stops[1] < stops[0] and rep["fine_detail_gain"] > 1.0, rep

    # dehaze: synthetic haze over a scene whose dark channel is near zero is mostly undone
    clear = np.clip(blocks * texture, 0, 1)
    clear[..., 2] *= 0.1   # a channel near zero in every patch: the condition the dark-channel prior relies on
    depth = 4.0 * (xx / w) ** 2            # the far right is almost pure airlight, as a distant horizon is
    t_true = np.exp(-depth)[..., None]
    air = np.array([0.8, 0.85, 0.9])
    hazy = clear * t_true + air * (1 - t_true)
    out, rep, t = dehaze(hazy, _ns(patch=9, omega=1.0, keep=0.0, t_min=0.1, radius=12, eps=1e-3))
    assert np.max(np.abs(np.array(rep["airlight_linear_rgb"]) - air)) < 0.05, rep
    usable = t_true[..., 0] > 0.3
    err_before = np.mean(np.abs(hazy - clear)[usable])
    err_after = np.mean(np.abs(out - clear)[usable])
    assert err_after < 0.5 * err_before, (err_before, err_after)
    assert np.corrcoef(t.ravel(), t_true[..., 0].ravel())[0, 1] > 0.9
    assert rep["unstable_fraction_t_below_0_2"] > 0.1   # the dense far field is reported, not hidden

    # bands: unit gains rebuild the picture exactly; lifting the finest band raises fine detail only; compressing
    # the base across a hard edge overshoots with the pyramid and much less with the guided split
    def band_args(**k):
        base = dict(split="pyramid", detail_gains="1,1,1,1", base_gain=1.0, channel="lightness", radius=8, eps=0.01,
                    blend=None, mask=None, encoding="srgb")
        base.update(k)
        return _ns(**base)
    out, rep = bands(scene, band_args())
    assert rep["reconstruction_error"] < 1e-9 and np.max(np.abs(out - np.clip(scene, 0, None))) < 1e-6, rep
    _, rep = bands(scene, band_args(detail_gains="1.6,1,1,1"))
    assert rep["band_rms_after"][0] > 1.5 * rep["band_rms_before"][0] and rep["band_rms_after"][1:] == rep["band_rms_before"][1:]
    step = np.where(xx < w // 2, 0.05, 0.6)[..., None] * np.ones(3) * (1 + 0.05 * np.sin(yy * 1.7))[..., None]
    _, pyramid = bands(step, band_args(detail_gains="1,1,1,1", base_gain=0.3))
    _, guided = bands(step, band_args(split="guided", detail_gains="1", base_gain=0.3, radius=12, eps=0.001))
    assert guided["halo_fraction"] < pyramid["halo_fraction"], (guided["halo_fraction"], pyramid["halo_fraction"])

    # despill: green spill on a grey foreground is limited to the average of red and blue, luminance kept;
    # a protected region keeps its green
    spilled = np.full((h, w, 3), 0.3)
    spilled[..., 1] = 0.45
    protect_area = np.zeros((h, w))
    protect_area[:, : w // 4] = 1
    out, rep = despill(spilled, _ns(screen="green", method="average", strength=1.0, protect=None, replace="none"))
    assert np.allclose(out, 0.3) and rep["changed_fraction"] == 1.0
    out, rep = despill(spilled, _ns(screen="green", method="average", strength=1.0, protect=None, replace="luminance"))
    assert np.allclose(luminance(out), luminance(spilled)) and np.ptp(out[0, 0]) < 1e-9

    # noise: a known Gaussian noise level is recovered in luma and chroma, and colour noise is told apart
    flat = np.full((128, 128, 3), 0.4)
    noisy = cc.srgb_decode(np.clip(cc.srgb_encode(flat) + rng.normal(0, 0.02, flat.shape), 0, 1))
    _, rep = noise(noisy, _ns(encoding="srgb"))
    assert all(abs(s - 0.02) < 0.003 for s in rep["sigma_rgb"]), rep["sigma_rgb"]
    grey_noise = rng.normal(0, 0.02, (128, 128, 1))
    _, rep = noise(cc.srgb_decode(np.clip(cc.srgb_encode(flat) + grey_noise, 0, 1)), _ns(encoding="srgb"))
    assert rep["chroma_to_luma"] < 0.2, rep

    # files: 16-bit round trip, single run, and a pooled sequence
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        save_linear(root / "in.png", scene, None, "srgb", 16, False, [])
        back, alpha, info = load_linear(root / "in.png", "srgb")
        assert info["bits"] == 16 and alpha is None and np.max(np.abs(back - scene)) < 1e-4
        args = build_parser().parse_args(["clahe", "--input", str(root / "in.png"), "--out", str(root / "o.png"),
                                          "--side-by-side", str(root / "pair.png")])
        result = run_single(args)
        assert result["status"] in ("PASS", "WARN") and (root / "pair.png").exists()
        frames = root / "frames"
        frames.mkdir()
        for i in range(5):
            save_linear(frames / f"f{i:02d}.png", scene * (1 + 0.02 * (i % 2)), None, "srgb", 8, False, [])
        args = build_parser().parse_args(["equalise", "--frames", str(frames), "--out-dir", str(root / "eq"),
                                          "--window", "5"])
        result = run_sequence(args)
        assert result["frames"] == 5 and result["pooled"] and len(list((root / "eq").glob("*.png"))) == 5
        # despill through the command line on an RGBA key, with the background check sheet and a spill map;
        # and band blending of two pictures under a soft mask
        rgba = np.concatenate([spilled, np.clip((xx - 20) / 40, 0, 1)[..., None]], -1)
        write_image(root / "key.png", np.concatenate([cc.srgb_encode(rgba[..., :3]), rgba[..., 3:]], -1))
        write_image(root / "protect.png", protect_area[..., None])
        args = build_parser().parse_args(["despill", "--input", str(root / "key.png"), "--out", str(root / "k.png"),
                                          "--spill-out", str(root / "spill.png"), "--check-backgrounds",
                                          "#000000,#ffffff", "--check-out", str(root / "check.png"),
                                          "--protect", str(root / "protect.png")])
        result = run_single(args)
        soft = (xx > 20.4) & (xx < 59.6)                      # alpha strictly between 0.01 and 0.99
        expected = np.mean(xx[soft] >= w // 4)                # the protected quarter keeps its green
        assert abs(result["result"]["changed_on_soft_edges"] - expected) < 0.03 and (root / "check.png").exists()
        kept, _, _ = load_linear(root / "k.png", "srgb")
        assert read_image(root / "k.png")[0].shape[-1] == 4
        assert abs(kept[5, 5, 1] - 0.45) < 0.01 and abs(kept[5, -5, 1] - kept[5, -5, 0]) < 0.01, (kept[5, 5], kept[5, -5])
        write_image(root / "other.png", cc.srgb_encode(scene[:, ::-1]))
        write_image(root / "mask.png", np.clip((xx - 48) / 32, 0, 1)[..., None])
        args = build_parser().parse_args(["bands", "--input", str(root / "in.png"), "--out", str(root / "b.png"),
                                          "--blend", str(root / "other.png"), "--mask", str(root / "mask.png"),
                                          "--detail-gains", "1,1,1", "--force"])
        result = run_single(args)
        merged = load_linear(root / "b.png", "srgb")[0]
        assert np.max(np.abs(merged[:, :8] - scene[:, :8])) < 0.02 and np.max(np.abs(merged[:, -8:] - scene[:, ::-1][:, -8:])) < 0.02
        result = run_single(build_parser().parse_args(["noise", "--input", str(root / "in.png")]))
        assert result["outputs"] == [] and "sigma_luma" in result["result"]
        try:
            save_linear(root / "in.png", scene, None, "srgb", 8, False, [])
            raise AssertionError("existing output must not be replaced without --force")
        except FileExistsError:
            pass

    # deflicker, on 16-bit frames written and read back through files
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        n = 41
        base = np.clip(blocks * texture * 0.5, 0, 1)
        base[4:20, 4:20] = 0.18                                   # a grey card, static in every frame

        def sequence(name, stops, per_channel=None, cover=None, box=(24, 88, 48, 120)):
            path = root / name
            path.mkdir()
            for i, s in enumerate(stops):
                frame = base * 2.0 ** s
                if per_channel is not None:
                    frame = frame * 2.0 ** per_channel[i]
                if cover is not None and cover(i):
                    frame = frame.copy()
                    frame[box[0]:box[1], box[2]:box[3]] = 0.9     # something bright moves through, not the light
                save_linear(path / f"f{i:03d}.png", frame, None, "srgb", 16, False, [])
            return path

        def deflick(source, out, *extra):
            return run_deflicker(build_parser().parse_args(["deflicker", "--frames", str(source), "--out-dir",
                                                            str(root / out), "--bits", "16", *extra]))

        def after_levels(report, column=0):
            return np.array([row["level_after_stops"][column] for row in report["per_frame"]])

        # random exposure flicker over a slow one-stop ramp: jitter falls about tenfold, the ramp survives
        ramp = -0.5 + np.arange(n) / (n - 1)
        shaky = sequence("shaky", ramp + rng.normal(0, 0.15, n))
        report = deflick(shaky, "shaky_out")
        before, after = report["flicker_stops"]["before"]["jitter_rms"], report["flicker_stops"]["after"]["jitter_rms"]
        assert after < 0.25 * before and report["status"] == "PASS", (before, after, report["findings"])
        level, x = after_levels(report), np.arange(n)
        level_before = np.array([row["level_stops"][0] for row in report["per_frame"]])
        assert abs((np.polyfit(x, level, 1)[0] - np.polyfit(x, level_before, 1)[0]) * (n - 1)) < 0.05
        assert abs(np.polyfit(x, level, 1)[0] * (n - 1) - 1.0) < 0.25, level
        assert np.std(level - ramp - np.mean(level - ramp)) < 0.09
        try:
            deflick(shaky, "shaky_out")
            raise AssertionError("existing frames must not be replaced without --force")
        except FileExistsError:
            pass

        # a clean ramp is left alone by the trend target, ends included; holding one level over the whole shot
        # flattens it, and the runs of same-sign corrections that causes are reported
        smooth = sequence("smooth", ramp)
        report = deflick(smooth, "smooth_out")
        assert max(abs(row["gain_stops"][0]) for row in report["per_frame"]) < 0.01 and report["status"] == "PASS"
        report = deflick(smooth, "smooth_level", "--target", "level", "--window", "61")
        assert np.ptp(after_levels(report)) < 0.01, np.ptp(after_levels(report))
        assert "sustained-correction" in {f["code"] for f in report["findings"]}, report["findings"]

        # a lighting cue (one stop up at frame 20, held) under light flicker is flagged, not silently smeared
        cue = sequence("cue", np.where(np.arange(n) >= 20, 0.5, -0.5) + rng.normal(0, 0.03, n))
        report = deflick(cue, "cue_out")
        runs = [(f["details"]["first"], f["details"]["last"]) for f in report["findings"]
                if f["code"] == "sustained-correction"]
        assert any(last == "f019.png" for _, last in runs) and any(first == "f020.png" for first, _ in runs), runs

        # colour flicker (red and blue drifting against green frame by frame) needs one gain per channel
        tint = np.stack([rng.normal(0, 0.1, n), np.zeros(n), rng.normal(0, 0.1, n)], 1)
        tinted = sequence("tinted", np.zeros(n), per_channel=tint)
        report = deflick(tinted, "tinted_out", "--channel", "rgb")
        colour = report["colour_flicker_stops"]
        assert colour["after"] < 0.3 * colour["before"], colour

        # a bright object passing through changes the whole-frame level without any change of light: measured on
        # the grey card the gains stay at zero, measured on the whole frame they would chase the object
        passing = sequence("passing", np.zeros(n), cover=lambda i: i % 4 < 2)
        report = deflick(passing, "passing_card", "--region", "4,4,16,16")
        assert max(abs(row["gain_stops"][0]) for row in report["per_frame"]) < 0.01, report["per_frame"][:3]
        report = deflick(passing, "passing_frame")
        assert max(abs(row["gain_stops"][0]) for row in report["per_frame"]) > 0.05
        # the same object crossing a corner of the card in frames 10 to 12 makes those gains wrong, and is reported
        crossing = sequence("crossing", np.zeros(n), cover=lambda i: 10 <= i <= 12, box=(0, 12, 0, 12))
        report = deflick(crossing, "crossing_out", "--region", "4,4,16,16")
        occluded = [f for f in report["findings"] if f["code"] == "reference-occluded"]
        assert occluded and occluded[0]["details"]["frames"] == ["f010.png", "f011.png", "f012.png"], report["findings"]
        try:
            deflick(passing, "even", "--window", "8")
            raise AssertionError("an even window must be refused")
        except ValueError:
            pass
    print("image_tone_ops self-test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
