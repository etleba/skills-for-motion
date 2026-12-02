#!/usr/bin/env python3
"""Turn captures into scene light, and scene light into display images, with each assumption and loss reported.

Subcommands
  develop   Bayer mosaic -> linear RGB in a stated space. Order: dark frame or black level, clipped-photosite
            mask, lens shading (flat-field frame or radial model), photon-transfer noise estimate, white
            balance on the mosaic, demosaicing (bilinear or Malvar-He-Cutler 2004), highlight handling,
            camera matrix (XYZ->camera as published for DNG/Adobe, row-normalised as dcraw does) -> output.
  merge     bracketed or equal exposures -> one linear radiance image: exposure times, camera response
            (linear, sRGB, or recovered from the brackets by Debevec-Malik 1997), median-threshold-bitmap
            alignment (Ward 2003), hat or SNR weights, exclusion of clipped and noise-floor samples, and
            motion rejection against a reference frame. Equal exposures make it a burst merge.
  fuse      exposure fusion (Mertens, Kautz and Van Reeth 2007): contrast, saturation and well-exposedness
            weights blended through Laplacian pyramids -> a display image. No radiance is recovered.
  tonemap   high-range linear image -> display image: global Reinhard (2002), Hable filmic or Narkowicz
            ACES fit, or local base/detail compression (Durand and Dorsey 2002) with a bilateral, guided or
            Gaussian base; reports dynamic range, halo index, clipping, hue shift and detail retained. With
            --frames, a shot is mapped under one adaptation policy (the frame statistics the operator adapts
            to held for the shot, smoothed with separate brightening and darkening time constants, or taken
            per frame), and the brightness change the adaptation adds is measured.
  shutter   subframes rendered across each frame's open shutter -> motion-blurred frames: coverage-weighted
            (premultiplied) integration in linear light with a box, triangle or cosine shutter profile; how far
            edges travel between neighbouring subframes is measured (and computed from --speed when the motion
            is known) to show whether the blur will be continuous, and the result is compared with averaging
            encoded values to show what that would have cost; records the shutter time and the exposure a
            physical camera would gain or lose against 180 degrees.

Usage
  capture_merge.py develop --input mosaic.npy|.png|.tif --meta meta.json --out linear.hdr [options]
  capture_merge.py merge --inputs a.png b.png c.png --times 1/30,1/125,1/500 --out merged.hdr [options]
  capture_merge.py fuse --inputs a.png b.png c.png --out fused.png [options]
  capture_merge.py tonemap --input merged.hdr --out display.png [options]
  capture_merge.py tonemap --frames shot/ --out-dir display/ [--adapt shot|smooth|frame] [--fps 24] [options]
  capture_merge.py shutter --subframes sub/ --per-frame 8 --out-dir blurred/ [--profile box] [--shutter-angle 180]
                           [--speed 12] [--max-travel 1.5]
  capture_merge.py --self-test
A mosaic is one grey plane of raw photosite values: a 16-bit PNG or TIFF (for example `dcraw -D -4 -T`),
or .npy (for example rawpy's raw_image_visible). meta.json holds pattern (RGGB/BGGR/GRBG/GBRG), black (one
value or four in pattern order), white, and optionally as_shot_gains [r,g,b] and xyz_to_camera (9 numbers).
Every option on the command line overrides the same key in meta.json.
Requires numpy; Pillow for 8-bit and TIFF files.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, overall, read_image, write_image
from image_tone_ops import (LUMA, box_blur, clipping, gaussian_blur, guided_filter, hue_shift, load_linear,
                            luminance, save_linear)

CHANNEL = {"R": 0, "G": 1, "B": 2}
# Mean squared rank difference left after aligning two brackets. On textured test scenes the true shift
# leaves about 1e-5, one pixel off about 0.009, and a tenth of the frame moving about 0.013; noise and
# smooth content move these, so the limit is a prompt to look at the difference, not a verdict.
RANK_RESIDUAL_LIMIT = 0.004
SRGB_TO_XYZ = cc.rgb_matrices("srgb-linear")[0]


def parse_numbers(text, name, counts=None):
    """'1/30,1/125' or '0.5, 2' -> floats; counts is the tuple of allowed lengths."""
    try:
        values = [float(Fraction(v.strip())) for v in str(text).split(",") if v.strip()]
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"{name} must be comma-separated numbers or fractions, got {text!r}") from None
    if counts is not None and len(values) not in counts:
        raise ValueError(f"{name} needs {' or '.join(map(str, counts))} comma-separated numbers")
    return [finite(v, name) for v in values]


def convolve(image, kernel):
    """2-D correlation with a small kernel and reflect-101 borders (which keep a Bayer mosaic's phase)."""
    k = np.asarray(kernel, float)
    ry, rx = k.shape[0] // 2, k.shape[1] // 2
    pad = [(ry, ry), (rx, rx)] + [(0, 0)] * (image.ndim - 2)
    padded = np.pad(image, pad, mode="reflect")
    out = np.zeros(image.shape)
    h, w = image.shape[:2]
    for dy in range(k.shape[0]):
        for dx in range(k.shape[1]):
            if k[dy, dx]:
                out += k[dy, dx] * padded[dy:dy + h, dx:dx + w]
    return out


# ---------------------------------------------------------------- develop: mosaic -> linear RGB
def cfa_index(shape, pattern):
    """Channel index (0 R, 1 G, 2 B) of every photosite for a 2x2 pattern such as RGGB."""
    pattern = str(pattern).upper()
    if len(pattern) != 4 or set(pattern) - set("RGB") or pattern.count("G") != 2 or "R" not in pattern:
        raise ValueError("pattern must be RGGB, BGGR, GRBG or GBRG")
    tile = np.array([[CHANNEL[pattern[0]], CHANNEL[pattern[1]]], [CHANNEL[pattern[2]], CHANNEL[pattern[3]]]])
    return per_site(tile.ravel(), shape).astype(int)


def per_site(values4, shape):
    """Expand one value per 2x2 pattern position (row-major) over the whole mosaic."""
    h, w = shape
    return np.tile(np.asarray(values4, float).reshape(2, 2), (h // 2 + 1, w // 2 + 1))[:h, :w]


def read_mosaic(path):
    """Raw photosite values as stored: 8- and 16-bit code values are scaled back to integers."""
    array, info = read_image(path)
    if array.shape[-1] in (3, 4) and np.array_equal(array[..., 0], array[..., 1]):
        array = array[..., :1]
    if array.shape[-1] != 1:
        raise ValueError(f"{path}: a mosaic must be a single grey plane, one value per photosite")
    plane = array[..., 0]
    if info["bits"] in (8, 16):
        plane = np.round(plane * (2 ** info["bits"] - 1))
    if plane.shape[0] < 8 or plane.shape[1] < 8:
        raise ValueError("mosaic is too small")
    return plane, info


def mosaic_settings(args):
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8")) if args.meta else {}
    if not isinstance(meta, dict):
        raise ValueError("meta.json must hold an object")
    pattern = args.pattern or meta.get("pattern")
    black = args.black if args.black is not None else meta.get("black")
    white = args.white if args.white is not None else meta.get("white")
    if pattern is None or black is None or white is None:
        raise ValueError("pattern, black and white are required (command line or meta.json)")
    black = parse_numbers(black, "black", (1, 4)) if isinstance(black, str) else \
        [finite(float(b), "black") for b in (black if isinstance(black, list) else [black])]
    black4 = black * 4 if len(black) == 1 else black
    if len(black4) != 4:
        raise ValueError("black needs one value or four in pattern order")
    white = finite(float(white), "white")
    if white <= max(black4):
        raise ValueError("white level must exceed the black level")
    gains = args.gains if args.gains is not None else meta.get("as_shot_gains")
    matrix = args.xyz_to_camera if args.xyz_to_camera is not None else meta.get("xyz_to_camera")
    if isinstance(gains, str):
        gains = parse_numbers(gains, "gains", (3,))
    if isinstance(matrix, str):
        matrix = parse_numbers(matrix, "xyz_to_camera", (9,))
    if matrix is not None and np.asarray(matrix, float).size != 9:
        raise ValueError("xyz_to_camera needs 9 numbers")
    return {"pattern": str(pattern).upper(), "black4": black4, "white": white, "gains": gains, "xyz_to_camera": matrix}


def _sublattices(cfa, channel):
    return [(oy, ox) for oy in (0, 1) for ox in (0, 1) if cfa[oy, ox] == channel]


def _chi2_low_quantile_factor(dof, z=-1.2815515655):
    """Wilson-Hilferty: the 10th percentile of a chi-square(dof)/dof variable."""
    a = 2.0 / (9.0 * dof)
    return (1 - a + z * math.sqrt(a)) ** 3


def noise_model(norm, cfa, clipped, block=8):
    """Photon-transfer estimate per channel: variance = shot_slope * signal + read_variance.
    Each same-colour sub-lattice is split into blocks; the variance of a 3x3 high-pass (scaled by 9/8 for
    independent noise) is binned by block mean, and the 10th-percentile variance of each bin (the blocks
    with least texture), corrected for that percentile's bias, is fitted with a line."""
    result = {}
    for name, c in CHANNEL.items():
        means, variances = [], []
        for oy, ox in _sublattices(cfa, c):
            plane, clip = norm[oy::2, ox::2], clipped[oy::2, ox::2]
            resid = plane - box_blur(plane, 1)
            bh, bw = plane.shape[0] // block, plane.shape[1] // block
            if bh == 0 or bw == 0:
                continue
            crop = (slice(0, bh * block), slice(0, bw * block))
            shape = (bh, block, bw, block)
            ok = ~clip[crop].reshape(shape).any(axis=(1, 3))
            means.append(plane[crop].reshape(shape).mean(axis=(1, 3))[ok])
            variances.append(resid[crop].reshape(shape).var(axis=(1, 3))[ok] * 9 / 8)
        m, v = (np.concatenate(x) if x else np.zeros(0) for x in (means, variances))
        xs, ys = [], []
        if m.size:
            edges = np.linspace(m.min(), m.max() + 1e-12, 17)
            for k in range(16):
                sel = (m >= edges[k]) & (m < edges[k + 1])
                if sel.sum() >= 8:
                    xs.append(float(np.median(m[sel])))
                    ys.append(float(np.percentile(v[sel], 10)) / _chi2_low_quantile_factor(block * block - 1))
        if len(xs) >= 2:
            slope, floor = np.polyfit(xs, ys, 1)
            snr = 0.18 / math.sqrt(max(slope * 0.18 + floor, 1e-12))
            result[name] = {"shot_slope": round(float(slope), 8), "read_variance": round(float(floor), 10),
                            "snr_at_18_percent": round(snr, 2), "bins_used": len(xs)}
        else:
            result[name] = {"shot_slope": None, "read_variance": None, "snr_at_18_percent": None,
                            "bins_used": len(xs), "note": "too few flat blocks across the signal range"}
    return result


def shading_gain(shape, cfa, args, black, span):
    """Per-photosite gain that undoes lens falloff. A flat-field frame (same sensor, black-subtracted) is
    smoothed per sub-lattice and normalised to its own centre, so colour shading is corrected too while
    the white balance at the centre is left alone. Without one, a radial model 1 + k1 r^2 + k2 r^4 with r
    the distance from the centre over the half-diagonal."""
    h, w = shape
    if args.flat:
        flat, _ = read_mosaic(args.flat)
        if flat.shape != shape:
            raise ValueError("flat-field frame must match the mosaic size")
        f = (flat - black) / span
        gain = np.ones(shape)
        for oy in (0, 1):
            for ox in (0, 1):
                sub = gaussian_blur(f[oy::2, ox::2], max(f[oy::2, ox::2].shape) / 24)
                ch, cw = sub.shape
                centre = sub[ch * 9 // 20: ch * 11 // 20 + 1, cw * 9 // 20: cw * 11 // 20 + 1].mean()
                gain[oy::2, ox::2] = centre / np.maximum(sub, 1e-4)
        return gain, "flat-field"
    if args.shading:
        k1, k2 = parse_numbers(args.shading, "shading", (2,))
        yy, xx = np.mgrid[0:h, 0:w]
        r2 = ((yy - (h - 1) / 2) ** 2 + (xx - (w - 1) / 2) ** 2) / (((h - 1) / 2) ** 2 + ((w - 1) / 2) ** 2)
        return 1 + k1 * r2 + k2 * r2 * r2, f"radial k1={k1} k2={k2}"
    return np.ones(shape), "none"


BILINEAR = [[1, 2, 1], [2, 4, 2], [1, 2, 1]]
# Malvar, He and Cutler (2004) gradient-corrected linear interpolation kernels (divided by 8 below)
MHC_G_AT_RB = [[0, 0, -1, 0, 0], [0, 0, 2, 0, 0], [-1, 2, 4, 2, -1], [0, 0, 2, 0, 0], [0, 0, -1, 0, 0]]
MHC_ROW = [[0, 0, 0.5, 0, 0], [0, -1, 0, -1, 0], [-1, 4, 5, 4, -1], [0, -1, 0, -1, 0], [0, 0, 0.5, 0, 0]]
MHC_COL = [list(r) for r in zip(*MHC_ROW)]
MHC_DIAG = [[0, 0, -1.5, 0, 0], [0, 2, 0, 2, 0], [-1.5, 0, 6, 0, -1.5], [0, 2, 0, 2, 0], [0, 0, -1.5, 0, 0]]


def demosaic_bilinear(mosaic, cfa):
    """Normalised convolution per channel: each missing value is the mean of its nearest same-colour sites."""
    out = np.empty(mosaic.shape + (3,))
    for c in range(3):
        mask = (cfa == c).astype(float)
        estimate = convolve(mosaic * mask, BILINEAR) / convolve(mask, BILINEAR)
        out[..., c] = np.where(mask > 0, mosaic, estimate)
    return out


def demosaic_mhc(mosaic, cfa):
    """Malvar-He-Cutler: bilinear estimates corrected by the Laplacian of the known channel at that site."""
    r_site, g_site, b_site = (cfa == 0), (cfa == 1), (cfa == 2)
    red_row = np.repeat(r_site.any(axis=1, keepdims=True), cfa.shape[1], axis=1)
    blue_row = np.repeat(b_site.any(axis=1, keepdims=True), cfa.shape[1], axis=1)
    g = np.where(g_site, mosaic, convolve(mosaic, MHC_G_AT_RB) / 8)
    along_row = convolve(mosaic, MHC_ROW) / 8      # same-colour neighbours to the left and right
    along_col = convolve(mosaic, MHC_COL) / 8      # same-colour neighbours above and below
    diagonal = convolve(mosaic, MHC_DIAG) / 8      # R at B sites and B at R sites
    r = np.where(r_site, mosaic, 0.0)
    b = np.where(b_site, mosaic, 0.0)
    r = np.where(g_site & red_row, along_row, r)
    r = np.where(g_site & blue_row, along_col, r)
    r = np.where(b_site, diagonal, r)
    b = np.where(g_site & blue_row, along_row, b)
    b = np.where(g_site & red_row, along_col, b)
    b = np.where(r_site, diagonal, b)
    return np.stack([r, g, b], axis=-1)


def camera_to_srgb(xyz_to_camera):
    """dcraw's construction: camera <- sRGB = (XYZ->camera)(sRGB->XYZ), rows normalised to sum 1 so a
    white-balanced neutral stays neutral, then inverted to give sRGB-linear <- camera."""
    cam_rgb = np.asarray(xyz_to_camera, float).reshape(3, 3) @ SRGB_TO_XYZ
    cam_rgb = cam_rgb / cam_rgb.sum(axis=1, keepdims=True)
    return np.linalg.inv(cam_rgb)


def fine_chroma(lin):
    """Std of the 3x3 high-pass of Oklab a and b: zipper and false-colour fringes raise it."""
    lab = cc.linear_srgb_to_oklab(np.clip(lin, 0, None))[..., 1:]
    return round(float(np.std(lab - box_blur(lab, 1))), 5)


def white_balance_gains(norm, cfa, args, settings):
    """Mosaic white balance gains [r, g, b] normalised to green, and where they came from."""
    method = args.wb
    if method == "as-shot":
        if settings["gains"] is None:
            raise ValueError("--wb as-shot needs as_shot_gains in meta.json or --gains")
        gains = np.asarray(settings["gains"], float)
    elif method == "gains":
        if args.gains is None:
            raise ValueError("--wb gains needs --gains r,g,b")
        gains = np.asarray(parse_numbers(args.gains, "gains", (3,)), float)
    elif method == "grey-region":
        if not args.region:
            raise ValueError("--wb grey-region needs --region x,y,w,h on the mosaic")
        x, y, w, h = (int(v) for v in args.region.split(","))
        patch, sites = norm[y:y + h, x:x + w], cfa[y:y + h, x:x + w]
        means = np.array([patch[sites == c].mean() for c in range(3)])
        gains = means[1] / np.maximum(means, 1e-9)
    else:
        gains = np.ones(3)
    if np.any(gains <= 0) or not np.all(np.isfinite(gains)):
        raise ValueError("white balance gains must be positive")
    return gains / gains[1], method


def develop(args):
    raw, info = read_mosaic(args.input)
    settings = mosaic_settings(args)
    cfa = cfa_index(raw.shape, settings["pattern"])
    black = per_site(settings["black4"], raw.shape)
    white = settings["white"]
    span = white - black
    base = black
    if args.dark:
        dark, _ = read_mosaic(args.dark)
        if dark.shape != raw.shape:
            raise ValueError("dark frame must match the mosaic size")
        base = dark
    clipped = raw >= white - max(1.0, 0.002 * float(np.mean(span)))
    norm = (raw - base) / span
    noise = noise_model(norm, cfa, clipped)
    gains, wb_source = white_balance_gains(norm, cfa, args, settings)
    balanced = norm * gains[cfa]
    if args.highlights == "clip":
        balanced = np.minimum(balanced, float(gains.min()))   # clipped sites become neutral, not magenta
    shading, shading_source = shading_gain(raw.shape, cfa, args, black, span)
    balanced = balanced * shading
    camera = demosaic_mhc(balanced, cfa) if args.demosaic == "mhc" else demosaic_bilinear(balanced, cfa)
    if settings["xyz_to_camera"] is not None:
        matrix = camera_to_srgb(settings["xyz_to_camera"])
        linear = camera @ matrix.T
        matrix_note = "XYZ->camera row-normalised and inverted (dcraw)"
    else:
        matrix, linear = np.eye(3), camera
        matrix_note = "none: values are white-balanced camera RGB treated as linear sRGB"
    space = cc.space_name(args.space)
    out = linear if space == "srgb-linear" else cc.convert(linear, "srgb-linear", space)
    suffix = Path(args.out).suffix.lower()
    if suffix == ".png" and space != "srgb-linear":
        raise ValueError("PNG output is encoded sRGB; write .hdr or .npy for other linear spaces")
    if suffix == ".png":
        written = write_image(args.out, cc.srgb_encode(np.clip(out * 2 ** args.exposure, 0, 1)), bits=16,
                              force=args.force, sources=[args.input])
    else:
        written = write_image(args.out, out * 2 ** args.exposure, force=args.force, sources=[args.input])
    clip_by_channel = {n: round(float(clipped[cfa == c].mean()), 5) for n, c in CHANNEL.items()}
    report = {"input": str(args.input), "input_info": info, "pattern": settings["pattern"],
              "black": settings["black4"], "white": white, "dark_frame": bool(args.dark),
              "clipped_photosites": clip_by_channel, "noise": noise,
              "white_balance": {"source": wb_source, "gains_rgb": [round(float(g), 5) for g in gains]},
              "highlights": args.highlights,
              "shading": {"source": shading_source, "gain_range": [round(float(shading.min()), 4),
                                                                   round(float(shading.max()), 4)]},
              "demosaic": args.demosaic, "fine_chroma_energy": fine_chroma(linear),
              "matrix": {"note": matrix_note, "srgb_from_camera": matrix.round(6).tolist()},
              "output": {"path": written, "space": space, "exposure_stops": args.exposure,
                         "max": round(float(out.max()), 4), "negative_fraction": round(float(np.mean(out < 0)), 5)}}
    found = []
    worst = max(clip_by_channel.values())
    if worst > 0.005:
        found.append(finding("WARN", "clipped-photosites", f"{worst:.2%} of one channel's photosites are clipped; "
                             "that highlight detail is gone unless a shorter bracket is merged"))
    if settings["xyz_to_camera"] is None:
        found.append(finding("WARN", "no-camera-matrix", "colours stay in the camera's own primaries; supply "
                             "xyz_to_camera (DNG ColorMatrix for D65, or the Adobe coefficients) for true colour"))
    if shading.max() > 2.0:
        found.append(finding("WARN", "corner-gain", f"lens shading correction multiplies corners by "
                             f"{shading.max():.2f}, and their noise with them"))
    snrs = [v["snr_at_18_percent"] for v in noise.values() if v["snr_at_18_percent"] is not None]
    if snrs and min(snrs) < 20:
        found.append(finding("WARN", "noisy-capture", f"estimated SNR at 18% grey is {min(snrs)}; denoise on the "
                             "mosaic or merge a burst before sharpening or grading"))
    report["findings"] = found or [finding("PASS", "developed", "no measured problem crossed a review threshold")]
    report["status"] = overall(report["findings"])
    return report


# ---------------------------------------------------------------- merge: brackets -> radiance
def debevec_response(codes, times, samples=200, smoothness=50.0, seed=0):
    """Recover g(z) = ln(exposure) for 8-bit codes from P differently exposed images (Debevec and Malik
    1997). codes: list of H x W x 3 integer arrays. Returns a 256 x 3 table of relative linear exposure
    (exp g, scaled so code 255 maps to 1 in the green channel) and the per-channel monotonic check."""
    rng = np.random.default_rng(seed)
    p = len(codes)
    middle = codes[p // 2]
    h, w = middle.shape[:2]
    weight = np.minimum(np.arange(256), 255 - np.arange(256)).astype(float)
    log_t = np.log(np.asarray(times, float))
    table = np.zeros((256, 3))
    for c in range(3):
        # stratify sample sites by the middle exposure's code so the whole range is constrained
        picks = []
        for lo in range(0, 256, 16):
            sites = np.flatnonzero((middle[..., c].ravel() >= lo) & (middle[..., c].ravel() < lo + 16))
            if sites.size:
                picks.append(rng.choice(sites, size=min(sites.size, max(1, samples // 16)), replace=False))
        sites = np.concatenate(picks)
        n = sites.size
        z = np.stack([img[..., c].ravel()[sites] for img in codes], axis=1).astype(int)   # n x p
        rows = n * p + 1 + 254
        a = np.zeros((rows, 256 + n))
        b = np.zeros(rows)
        k = 0
        for i in range(n):
            for j in range(p):
                wij = weight[z[i, j]]
                a[k, z[i, j]] = wij
                a[k, 256 + i] = -wij
                b[k] = wij * log_t[j]
                k += 1
        a[k, 128] = 1.0          # fix the curve's scale: g(128) = 0
        k += 1
        for v in range(1, 255):
            a[k, v - 1:v + 2] = smoothness * weight[v] * np.array([1.0, -2.0, 1.0])
            k += 1
        solution = np.linalg.lstsq(a, b, rcond=None)[0]
        table[:, c] = solution[:256]
    linear = np.exp(table - table[255, 1])
    decreasing = {n: int(np.sum(np.diff(linear[:, c]) < 0)) for n, c in CHANNEL.items()}
    return linear, decreasing


def _ward_grey(encoded):
    return (54 * encoded[..., 0] + 183 * encoded[..., 1] + 19 * encoded[..., 2]) / 256 * 255


def _half(image):
    h, w = image.shape[0] // 2 * 2, image.shape[1] // 2 * 2
    i = image[:h, :w]
    return (i[0::2, 0::2] + i[1::2, 0::2] + i[0::2, 1::2] + i[1::2, 1::2]) / 4


def _shift(image, dx, dy, fill=0):
    out = np.full_like(image, fill)
    h, w = image.shape[:2]
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = image[ys, xs]
    return out


def shared_percentile(reference, moving, black=5, clip=250):
    """The percentile at which to threshold both frames: the middle of the range of ranks that is
    neither crushed nor clipped in either. With nothing clipped it is the median, as in Ward (2003);
    when one bracket is mostly blown out or black, the median would be a clipped value that splits nothing."""
    low = max(np.mean(reference <= black), np.mean(moving <= black))
    high = 1 - max(np.mean(reference >= clip), np.mean(moving >= clip))
    if high - low < 0.05:
        raise ValueError("the frames share too little unclipped tonal range to align")
    return 100 * (low + high) / 2


def mtb_levels(shape, max_bits):
    """Pyramid levels above full size: the coarsest keeps at least 8 pixels on its short side.
    The search then reaches 2**(levels + 1) - 1 pixels."""
    return max(0, min(int(math.log2(min(shape))) - 3, max_bits - 1))


def mtb_shift(reference, moving, max_bits=6, noise=4):
    """Median threshold bitmap alignment (Ward 2003): the integer (dx, dy) that moves `moving` onto
    `reference`. Each image is thresholded at its own value for a shared percentile (see
    shared_percentile), so differently exposed frames give the same partition; pixels within `noise`
    of the threshold are excluded. Each candidate's disagreement is divided by the number of compared
    pixels, so a large shift does not win merely by pushing pixels out of the overlap. Coarse to fine,
    reaching 2**(levels + 1) - 1 pixels (see mtb_levels). Grey images 0..255."""
    reference, moving = reference.astype(float), moving.astype(float)
    percentile = shared_percentile(reference, moving)
    pyramid = [(reference, moving)]
    levels = mtb_levels(reference.shape, max_bits)
    while len(pyramid) <= levels:
        r, m = pyramid[-1]
        pyramid.append((_half(r), _half(m)))
    dx = dy = 0
    for r, m in reversed(pyramid):
        dx, dy = dx * 2, dy * 2
        t_r, t_m = np.percentile(r, percentile), np.percentile(m, percentile)
        tb_r, tb_m = r > t_r, m > t_m
        eb_r, eb_m = np.abs(r - t_r) > noise, np.abs(m - t_m) > noise
        best = (math.inf, dx, dy)
        for sx in (-1, 0, 1):
            for sy in (-1, 0, 1):
                cx, cy = dx + sx, dy + sy
                if abs(cx) >= r.shape[1] // 2 or abs(cy) >= r.shape[0] // 2:
                    continue
                counted = eb_r & _shift(eb_m, cx, cy, False)
                n = int(counted.sum())
                if n == 0:
                    continue
                score = int(((tb_r ^ _shift(tb_m, cx, cy, False)) & counted).sum()) / n
                if score < best[0]:
                    best = (score, cx, cy)
        _, dx, dy = best
    return dx, dy


def _rank_map(grey, valid):
    """Each pixel's mid-rank among the valid pixels (0..1). Any monotonic change of exposure or response
    leaves ranks unchanged, so ranks of two exposures of the same content agree."""
    q = np.clip(np.round(grey * 4).astype(int), 0, 1023)
    hist = np.bincount(q[valid], minlength=1024).astype(float)
    cdf = np.cumsum(hist)
    return ((cdf - hist / 2) / max(cdf[-1], 1.0))[q]


def refine_shift(reference, moving, dx, dy, radius=1):
    """Check the MTB answer and its neighbours by the mean squared difference of within-overlap rank
    maps, ignoring pixels near black or clipping in either frame. Median bitmaps of two crops that do
    not hold exactly the same content can settle one pixel off; ranks computed over the shared overlap
    do not have that bias. Grey images 0..255; returns (dx, dy, error at the chosen shift)."""
    h, w = reference.shape
    best = None
    for sx in range(-radius, radius + 1):
        for sy in range(-radius, radius + 1):
            cx, cy = dx + sx, dy + sy
            if abs(cx) >= w // 2 or abs(cy) >= h // 2:
                continue
            r = reference[max(0, cy):min(h, h + cy), max(0, cx):min(w, w + cx)]
            m = moving[max(0, -cy):min(h, h - cy), max(0, -cx):min(w, w - cx)]
            valid = (r > 5) & (r < 250) & (m > 5) & (m < 250)
            if valid.sum() < 0.25 * h * w:
                continue
            error = float(np.mean((_rank_map(r, valid) - _rank_map(m, valid))[valid] ** 2))
            if best is None or error < best[2]:
                best = (cx, cy, error)
    return best if best is not None else (dx, dy, float("nan"))


def align_frames(greys, brightness, ref, max_bits):
    """Integer shifts that move every frame onto frame `ref`, chained through neighbours in brightness
    order (adjacent brackets share the most unclipped tones, so each pair is aligned where MTB works
    best). Returns per-frame [dx, dy], the rank residual of each pairwise step, and the search reach."""
    order = [int(i) for i in np.argsort(brightness)]
    pos = order.index(ref)
    shifts, residual = {ref: (0, 0)}, {ref: 0.0}
    for step in (-1, 1):
        k = pos
        while 0 <= k + step < len(order):
            anchor, frame = order[k], order[k + step]
            dx, dy = mtb_shift(greys[anchor], greys[frame], max_bits)
            dx, dy, error = refine_shift(greys[anchor], greys[frame], dx, dy)
            shifts[frame] = (shifts[anchor][0] + dx, shifts[anchor][1] + dy)
            residual[frame] = round(error, 6)
            k += step
    reach = 2 ** (mtb_levels(greys[ref].shape, max_bits) + 1) - 1
    n = len(greys)
    return [list(shifts[j]) for j in range(n)], [residual[j] for j in range(n)], reach


def alignment_findings(shifts, residuals, reach, shape):
    found = []
    if reach is None:
        return found
    largest = max(max(abs(dx), abs(dy)) for dx, dy in shifts)
    if largest >= reach:
        found.append(finding("WARN", "alignment-at-limit", f"a shift reached the {reach}px search limit; the frames "
                             "may be further apart than the search can see (raise --max-bits or crop)"))
    elif largest > 0.01 * max(shape[:2]):
        found.append(finding("WARN", "large-shift", "frames moved more than 1% of the width; translation alignment "
                             "cannot remove rotation or parallax, so inspect edges for doubling"))
    worst = max((r for r in residuals if r == r), default=0.0)
    if worst > RANK_RESIDUAL_LIMIT:
        found.append(finding("WARN", "alignment-residual", f"aligned neighbours still disagree (rank residual "
                             f"{worst}); look for rotation, parallax, rolling shutter or moving content"))
    return found


def _rgb(path):
    array, info = read_image(path)
    if array.shape[-1] in (2, 4):
        array = array[..., :-1]
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    return array, info


def exposure_window(code, mode, time):
    """Per-pixel weight from the brightest channel's code value (so a frame that clips any channel at a
    pixel gives that pixel nothing). hat: 1 - |2v - 1|. snr: flat over 0.05..0.9, ramps to 0 at 0 and at
    0.98, times the exposure time (shot-noise-limited inverse variance of v / t grows with t)."""
    v = code.max(axis=-1)
    if mode == "hat":
        w = 1 - np.abs(2 * v - 1)
    else:
        w = np.clip(np.minimum(v / 0.05, (0.98 - v) / 0.08), 0, 1) * time
    return np.where(v >= 0.98, 0.0, w)


def _dilate(mask, radius):
    return box_blur(mask.astype(float), radius) > 1e-9 if radius > 0 else mask


def merge(args):
    paths = [Path(p) for p in args.inputs]
    if len(paths) < 2:
        raise ValueError("merge needs at least two inputs")
    times = parse_numbers(args.times, "times") if args.times else None
    if times is None and args.ev:
        times = [2.0 ** e for e in parse_numbers(args.ev, "ev")]
    if times is None or len(times) != len(paths) or min(times) <= 0:
        raise ValueError("give one positive exposure time (--times 1/30,...) or EV offset (--ev) per input")
    loaded = [_rgb(p) for p in paths]
    shape = loaded[0][0].shape
    if any(a.shape != shape for a, _ in loaded):
        raise ValueError("all inputs must share a size")
    floats = all(info["bits"] == "float" for _, info in loaded)
    response_note, curve = args.response, None
    if floats:
        clip_level = finite(args.clip_level, "clip_level", 1e-6)
        linear = [a for a, _ in loaded]
        codes = [np.clip(a / clip_level, 0, 1) for a in linear]
        response_note = "inputs already linear (float files)"
    else:
        codes = [a for a, _ in loaded]
        if args.response == "recover":
            if any(info["bits"] != 8 for _, info in loaded):
                raise ValueError("--response recover needs 8-bit inputs")
            ints = [np.round(c * 255).astype(int) for c in codes]
            curve, decreasing = debevec_response(ints, times, smoothness=args.smoothness)
            linear = [np.stack([curve[i[..., c], c] for c in range(3)], -1) for i in ints]
        elif args.response == "srgb":
            linear = [cc.srgb_decode(c) for c in codes]
        else:
            linear = [c.copy() for c in codes]
    order = np.argsort(times)
    ref = int(order[len(order) // 2]) if args.reference is None else int(args.reference)
    if not 0 <= ref < len(paths):
        raise ValueError("--reference is an input index")
    shifts, residuals, reach = [[0, 0] for _ in paths], [0.0] * len(paths), None
    if args.align == "mtb":
        grey = [_ward_grey(cc.srgb_encode(np.clip(c, 0, 1)) if floats else c) for c in codes]
        shifts, residuals, reach = align_frames(grey, times, ref, args.max_bits)
        for j, (dx, dy) in enumerate(shifts):
            if (dx, dy) != (0, 0):
                linear[j], codes[j] = _shift(linear[j], dx, dy), _shift(codes[j], dx, dy)
    weights = [exposure_window(codes[j], args.weighting, times[j]) for j in range(len(paths))]
    radiance = [linear[j] / times[j] for j in range(len(paths))]
    ghost_fraction = [0.0] * len(paths)
    if args.ghost_threshold > 0:
        y_ref = radiance[ref] @ LUMA
        for j in range(len(paths)):
            if j == ref:
                continue
            y_j = radiance[j] @ LUMA
            comparable = (weights[j] > 0) & (weights[ref] > 0) & \
                (np.minimum(codes[j].max(-1), codes[ref].max(-1)) > 0.05)
            deviation = np.abs(np.log2((y_j + 1e-9) / (y_ref + 1e-9)))
            ghost = _dilate(comparable & (deviation > args.ghost_threshold), 2)
            weights[j] = np.where(ghost, 0.0, weights[j])
            ghost_fraction[j] = round(float(ghost.mean()), 5)
    total = np.sum(weights, axis=0)
    merged = np.sum([w[..., None] * r for w, r in zip(weights, radiance)], axis=0) / np.maximum(total, 1e-12)[..., None]
    shortest, longest = int(order[0]), int(order[-1])
    bright = codes[shortest].max(-1) >= 0.98
    empty = total <= 0
    fallback = np.where(bright[..., None], radiance[shortest],
                        np.where((codes[ref].max(-1) > 0.02)[..., None], radiance[ref], radiance[longest]))
    merged = np.where(empty[..., None], fallback, merged) * times[ref]
    squares = np.sum([w * w for w in weights], axis=0)
    effective = np.where(total > 0, total * total / np.maximum(squares, 1e-12), 0)
    y = merged @ LUMA
    positive = y[y > 0]
    stops = float(np.log2(np.percentile(positive, 99.9) / np.percentile(positive, 0.1))) if positive.size else 0.0
    written = write_image(args.out, merged, force=args.force, sources=paths)
    report = {"inputs": [str(p) for p in paths], "times": times, "reference": ref, "response": response_note,
              "alignment": {"method": args.align, "shifts_dx_dy": shifts, "rank_residual": residuals,
                            "search_reach_px": reach}, "weighting": args.weighting,
              "ghost_threshold_stops": args.ghost_threshold, "ghost_fraction": ghost_fraction,
              "burst": len(set(times)) == 1,
              "unrecovered_highlights": round(float(np.mean(empty & bright)), 5),
              "unrecovered_shadows": round(float(np.mean(empty & ~bright)), 5),
              "mean_effective_frames": round(float(effective.mean()), 3),
              "dynamic_range_stops_0_1_to_99_9": round(stops, 2),
              "output": {"path": written, "units": f"linear light scaled to input {ref}'s exposure"}}
    found = []
    if curve is not None:
        report["recovered_response"] = {"codes": list(range(0, 256, 32)) + [255],
                                        "relative_linear": curve[list(range(0, 256, 32)) + [255]].round(5).tolist(),
                                        "decreasing_steps": decreasing,
                                        "note": "channels were solved separately with g(128) = 0 each, so code "
                                                "128 is treated as neutral; check white balance after merging"}
        if any(decreasing.values()):
            found.append(finding("WARN", "response-not-monotonic", "the recovered curve decreases somewhere; "
                                 "raise --smoothness or add brackets with more overlap"))
    if report["unrecovered_highlights"] > 0.005:
        found.append(finding("WARN", "highlights-unrecovered", f"{report['unrecovered_highlights']:.2%} of pixels "
                             "clip even in the shortest exposure; add a shorter bracket"))
    if max(ghost_fraction) > 0.05:
        found.append(finding("WARN", "motion", f"up to {max(ghost_fraction):.1%} of the frame disagreed with the "
                             "reference and was taken from fewer frames; check those regions for noise and clipping"))
    found += alignment_findings(shifts, residuals, reach, shape)
    report["findings"] = found or [finding("PASS", "merged", "no measured problem crossed a review threshold")]
    report["status"] = overall(report["findings"])
    return report


# ---------------------------------------------------------------- fuse: brackets -> display image
_BURT = np.outer([1, 4, 6, 4, 1], [1, 4, 6, 4, 1]) / 256.0


def pyr_down(image):
    """Gaussian 5x5 (Burt-Adelson) with reflect-101 borders, then every second row and column (OpenCV pyrDown)."""
    return convolve(image, _BURT)[::2, ::2]


def pyr_up(image, shape):
    """Zero-insert to twice the size, filter with 4x the same kernel (reflect-101), crop to `shape`."""
    h, w = image.shape[:2]
    up = np.zeros((2 * h, 2 * w) + image.shape[2:])
    up[::2, ::2] = image
    return (convolve(up, _BURT * 4))[:shape[0], :shape[1]]


def mertens_weights(code, wc=1.0, ws=1.0, we=1.0):
    """Contrast |Laplacian of grey|, saturation (std of R, G, B) and well-exposedness
    prod_c exp(-(v - 0.5)^2 / 0.08), each raised to its exponent and multiplied."""
    grey = code @ np.array([0.299, 0.587, 0.114])
    contrast = np.abs(convolve(grey, [[0, 1, 0], [1, -4, 1], [0, 1, 0]]))
    mean = code.mean(axis=-1, keepdims=True)
    saturation = np.sqrt(((code - mean) ** 2).sum(axis=-1))
    well = np.exp(-((code - 0.5) ** 2) / 0.08).prod(axis=-1)
    return contrast ** wc * saturation ** ws * well ** we + 1e-12


def fuse_codes(codes, wc=1.0, ws=1.0, we=1.0):
    """Mertens-Kautz-Van Reeth exposure fusion of encoded 0..1 images; returns (fused, normalised weights)."""
    weights = [mertens_weights(c, wc, ws, we) for c in codes]
    total = np.sum(weights, axis=0)
    weights = [w / total for w in weights]
    h, w = codes[0].shape[:2]
    levels = int(math.log(min(h, w)) / math.log(2))
    result = None
    for code, weight in zip(codes, weights):
        gauss_img, gauss_w = [code], [weight]
        for _ in range(levels):
            gauss_img.append(pyr_down(gauss_img[-1]))
            gauss_w.append(pyr_down(gauss_w[-1]))
        laplace = [gauss_img[k] - pyr_up(gauss_img[k + 1], gauss_img[k].shape) for k in range(levels)] + [gauss_img[-1]]
        blended = [lap * wt[..., None] for lap, wt in zip(laplace, gauss_w)]
        result = blended if result is None else [r + b for r, b in zip(result, blended)]
    out = result[-1]
    for k in range(levels - 1, -1, -1):
        out = result[k] + pyr_up(out, result[k].shape)
    return out, weights


def fuse(args):
    paths = [Path(p) for p in args.inputs]
    if len(paths) < 2:
        raise ValueError("fuse needs at least two inputs")
    loaded = [_rgb(p) for p in paths]
    if any(a.shape != loaded[0][0].shape for a, _ in loaded):
        raise ValueError("all inputs must share a size")
    codes = [cc.srgb_encode(np.clip(a, 0, 1)) if info["bits"] == "float" else a for a, info in loaded]
    shifts, residuals, reach = [[0, 0] for _ in paths], [0.0] * len(paths), None
    if args.align == "mtb":
        grey = [_ward_grey(c) for c in codes]
        brightness = [float(g.mean()) for g in grey]
        ref = int(np.argsort(brightness)[len(paths) // 2])
        shifts, residuals, reach = align_frames(grey, brightness, ref, args.max_bits)
        codes = [_shift(c, dx, dy) if (dx, dy) != (0, 0) else c for c, (dx, dy) in zip(codes, shifts)]
    fused, weights = fuse_codes(codes, args.contrast_weight, args.saturation_weight, args.exposure_weight)
    out_of_range = float(np.mean(np.any((fused < 0) | (fused > 1), axis=-1)))
    stacked = np.stack(weights)
    dominant = stacked.argmax(axis=0)
    written = write_image(args.out, np.clip(fused, 0, 1), bits=args.bits, force=args.force, sources=paths)
    report = {"inputs": [str(p) for p in paths],
              "alignment": {"method": args.align, "shifts_dx_dy": shifts, "rank_residual": residuals,
                            "search_reach_px": reach},
              "exponents": {"contrast": args.contrast_weight, "saturation": args.saturation_weight,
                            "well_exposedness": args.exposure_weight},
              "mean_weight": [round(float(w.mean()), 4) for w in weights],
              "dominant_fraction": [round(float(np.mean(dominant == j)), 4) for j in range(len(paths))],
              "out_of_range_before_clip": round(out_of_range, 5),
              "output": {"path": written, "encoding": "display code values (no radiance; do not light or "
                         "composite with it as scene light)"}}
    found = []
    if out_of_range > 0.01:
        found.append(finding("WARN", "overshoot", f"{out_of_range:.1%} of pixels overshot 0..1 in the pyramid "
                             "blend and were clipped; lower the contrast exponent or check misalignment"))
    if min(report["mean_weight"]) < 0.02:
        found.append(finding("WARN", "unused-input", "one input contributes almost nothing; it may be redundant "
                             "or misaligned"))
    found += alignment_findings(shifts, residuals, reach, codes[0].shape)
    report["findings"] = found or [finding("PASS", "fused", "no measured problem crossed a review threshold")]
    report["status"] = overall(report["findings"])
    return report


# ---------------------------------------------------------------- tonemap: radiance -> display
def hable(x):
    a, b, c, d, e, f = 0.15, 0.50, 0.10, 0.20, 0.02, 0.30
    return (x * (a * x + c * b) + d * e) / (x * (a * x + b) + d * f) - e / f


def global_curve(values, operator, white):
    """Display-linear 0..1 from scene-linear values (already exposed)."""
    if operator == "reinhard":
        return values * (1 + values / (white * white)) / (1 + values)
    if operator == "filmic":
        return hable(2.0 * values) / hable(11.2)
    if operator == "aces-fit":
        return (values * (2.51 * values + 0.03)) / (values * (2.43 * values + 0.59) + 0.14)
    raise ValueError(f"unknown operator {operator}")


def bilateral_log(plane, sigma_space, sigma_range):
    """Edge-preserving smoothing of a log-luminance plane by Durand and Dorsey's piecewise-linear
    acceleration: Gaussian-weighted averages computed at intensity levels sigma_range apart, then
    interpolated by each pixel's own value."""
    lo, hi = float(plane.min()), float(plane.max())
    count = max(2, int(math.ceil((hi - lo) / sigma_range)) + 1)
    levels = np.linspace(lo, hi, count)
    step = levels[1] - levels[0] if count > 1 else 1.0
    out = np.zeros_like(plane)
    for level in levels:
        g = np.exp(-((plane - level) ** 2) / (2 * sigma_range ** 2))
        smoothed = gaussian_blur(g * plane, sigma_space) / np.maximum(gaussian_blur(g, sigma_space), 1e-12)
        out += np.clip(1 - np.abs(plane - level) / step, 0, 1) * smoothed
    return out


def halo_index(log_lum, detail, sigma_space):
    """Mean |detail| in a band of width sigma_space beside the strongest 2% of edges, over mean |detail|
    in flat regions. A blurred (non-edge-aware) base leaves the edge step in the detail layer across that
    band, which shows as halos once the base is compressed; edge-aware bases keep this near 1-3."""
    gy, gx = np.gradient(log_lum)
    magnitude = np.hypot(gx, gy)
    edges = magnitude > np.percentile(magnitude, 98)
    near = box_blur(edges.astype(float), max(1, int(sigma_space))) > 1e-9
    band = near & ~(box_blur(edges.astype(float), 1) > 1e-9)
    flat = ~near
    if not band.any() or not flat.any():
        return None
    return round(float(np.abs(detail[band]).mean() / max(np.abs(detail[flat]).mean(), 1e-9)), 3)


def _scene(raw, args):
    """Exposed scene-linear RGB, its luminance, and for the local operator the log2 base layer."""
    lin = np.clip(raw, 0, None) * 2.0 ** args.exposure
    y = luminance(lin)
    if not np.any(y > 0):
        raise ValueError("image has no positive luminance")
    base = sigma_space = None
    if args.operator == "local":
        log_y = np.log2(y + 1e-6)
        sigma_space = args.sigma_space if args.sigma_space else 0.02 * math.hypot(*y.shape)
        if args.base == "bilateral":
            base = bilateral_log(log_y, sigma_space, args.sigma_range)
        elif args.base == "guided":
            base = guided_filter(log_y, log_y, max(1, int(sigma_space)), args.sigma_range ** 2)
        else:
            base = gaussian_blur(log_y, sigma_space)
    return lin, y, base, sigma_space


def adaptation_stats(lin, y, base, args):
    """What the tone mapper adapts to in one frame, all in log2: the log-average luminance (Reinhard's key
    anchor), the white level (99.9th percentile of luminance, or of the channels with --apply rgb) and, for the
    local operator, the 0.5th and 99.5th percentiles of the base layer. Filmic and ACES curves use none."""
    stats = {"log_average": float(np.mean(np.log2(1e-6 + y))),
             "white": math.log2(max(float(np.percentile(lin if args.apply == "rgb" else y, 99.9)), 1e-9))}
    if base is not None:
        lo, hi = np.percentile(base, [0.5, 99.5])
        stats.update({"base_low": float(lo), "base_high": float(hi)})
    return stats


def map_display(lin, y, base, args, stats):
    """Display-linear RGB (not yet clipped) for the given adaptation statistics, with the operator's
    parameters and, for the local operator, the detail layer."""
    sat = finite(args.saturation, "saturation", 0, 2)
    ratio = np.where(y[..., None] > 1e-12, lin / np.maximum(y, 1e-12)[..., None], 1.0)
    ratio = ratio ** sat if sat != 1 else ratio
    if args.operator == "local":
        detail = np.log2(y + 1e-6) - base
        lo, hi = stats["base_low"], stats["base_high"]
        compression = min(1.0, args.target_stops / max(hi - lo, 1e-6))
        y_out = 2.0 ** ((base - hi) * compression + args.detail * detail)
        return ratio * y_out[..., None], {"base_range_stops": round(hi - lo, 3), "compression": round(compression, 4)}, detail
    if args.apply == "rgb":
        white = args.white if args.white else 2.0 ** stats["white"]
        return global_curve(lin, args.operator, white), {"white": round(white, 4)}, None
    params = {}
    if args.operator == "reinhard":
        log_avg = 2.0 ** stats["log_average"]
        white = args.white if args.white else args.key * 2.0 ** (stats["white"] - stats["log_average"])
        y_out = global_curve(args.key / log_avg * y, "reinhard", white)
        params = {"key": args.key, "log_average_luminance": round(log_avg, 6), "white": round(white, 4)}
    else:
        y_out = global_curve(y, args.operator, 1.0)
    return ratio * y_out[..., None], params, None


def describe_tonemap(lin, y, display, args, params, detail, sigma_space):
    """Measured side effects of one mapped frame."""
    positive = y[y > 0]
    report = {"operator": args.operator, "exposure_stops": args.exposure, "saturation_exponent": args.saturation,
              "input_range_stops_0_1_to_99_9": round(float(np.log2(np.percentile(positive, 99.9) /
                                                                   np.percentile(positive, 0.1))), 2), **params}
    if args.operator == "local":
        report.update({"base": args.base, "sigma_space_px": round(sigma_space, 2), "sigma_range_stops": args.sigma_range,
                       "detail_gain": args.detail, "halo_index": halo_index(np.log2(y + 1e-6), detail, sigma_space)})
    elif args.apply == "rgb":
        report["applied_to"] = "each channel (highlights desaturate toward white; hue can skew)"
    else:
        report["applied_to"] = "luminance, colour ratios kept (saturated highlights can leave the gamut)"
    clipped = np.clip(display, 0, 1)
    reference = lin / max(float(np.percentile(y, 99.9)), 1e-9)
    l_in = cc.linear_srgb_to_oklab(np.clip(reference, 0, 1))[..., 0]
    l_out = cc.linear_srgb_to_oklab(clipped)[..., 0]
    detail_in = float(np.std(l_in - box_blur(l_in, 2)))
    detail_out = float(np.std(l_out - box_blur(l_out, 2)))
    mid_index = np.unravel_index(np.argmin(np.abs(y - float(np.median(y)))), y.shape)
    report.update({"out_of_gamut_before_clip": round(float(np.mean(np.any(display > 1.0 + 1e-6, axis=-1))), 5),
                   "display_clipped": round(float(np.mean(np.any(display >= 1.0, axis=-1))), 5),
                   "median_scene_pixel_display_lightness": round(float(l_out[mid_index]), 4),
                   "fine_detail_retained": round(detail_out / max(detail_in, 1e-9), 3),
                   "mean_hue_shift_degrees": hue_shift(reference, clipped)})
    return report


def tonemap_findings(report):
    found = []
    if report.get("halo_index") is not None and report["halo_index"] > 4:
        found.append(finding("WARN", "halos", f"detail beside strong edges is {report['halo_index']}x the flat-"
                             "region level; use an edge-aware base or a smaller compression"))
    if report["display_clipped"] > 0.02:
        found.append(finding("WARN", "clipped", f"{report['display_clipped']:.1%} of the output clips"))
    if report["mean_hue_shift_degrees"] > 6:
        found.append(finding("WARN", "hue-skew", f"tone mapping moved hues {report['mean_hue_shift_degrees']} "
                             "degrees on average; map luminance with --apply luminance to keep them"))
    return found


def tonemap(args):
    if args.frames:
        return tonemap_sequence(args)
    if not (args.input and args.out):
        raise ValueError("tonemap needs --input and --out, or --frames and --out-dir")
    raw, alpha, _ = load_linear(args.input, args.encoding)
    lin, y, base, sigma_space = _scene(raw, args)
    display, params, detail = map_display(lin, y, base, args, adaptation_stats(lin, y, base, args))
    report = describe_tonemap(lin, y, display, args, params, detail, sigma_space)
    written = save_linear(args.out, np.clip(display, 0, 1), alpha, "srgb", args.bits, args.force, [args.input])
    report["output"] = {"path": written, "encoding": "sRGB display code values"}
    report["findings"] = tonemap_findings(report) or [finding("PASS", "tonemapped", "no measured problem crossed a "
                                                              "review threshold")]
    report["status"] = overall(report["findings"])
    return report


def adapt_series(series, policy, fps, up, down):
    """Adaptation statistics through a shot (frames x statistics, log2). frame: each frame's own (pumps when
    content changes); shot: the median of the shot for every frame (one fixed mapping); smooth: a causal
    exponential approach to each frame's value, with time constant `up` seconds toward brighter values and
    `down` toward darker ones, like an eye or a camera adapting."""
    if policy == "frame":
        return series.copy()
    if policy == "shot":
        return np.repeat(np.median(series, axis=0)[None], len(series), axis=0)
    out = np.empty_like(series)
    out[0] = series[0]
    for t in range(1, len(series)):
        change = series[t] - out[t - 1]
        tau = np.where(change > 0, up, down)
        out[t] = out[t - 1] + change * (1 - np.exp(-1.0 / (fps * np.maximum(tau, 1e-6))))
    return out


def tonemap_sequence(args):
    """Tone-map a shot with one adaptation policy, then measure how much brightness change the adaptation
    itself adds compared with one fixed mapping for the whole shot."""
    from _colour_io import list_frames
    if not args.out_dir:
        raise ValueError("tonemap --frames needs --out-dir")
    frames = list_frames(args.frames, args.pattern)
    fps = finite(args.fps, "fps", 1, 1000)
    up, down = finite(args.adapt_up, "adapt_up", 0), finite(args.adapt_down, "adapt_down", 0)
    raw_stats = []
    for path in frames:
        lin, y, base, _ = _scene(load_linear(path, args.encoding)[0], args)
        raw_stats.append(adaptation_stats(lin, y, base, args))
    keys = list(raw_stats[0])
    series = np.array([[s[k] for k in keys] for s in raw_stats])
    used = adapt_series(series, args.adapt, fps, up, down)
    fixed = dict(zip(keys, np.median(series, axis=0)))
    out_dir = Path(args.out_dir)
    rows, l_used, l_fixed, found = [], [], [], []
    for i, path in enumerate(frames):
        raw, alpha, _ = load_linear(path, args.encoding)
        lin, y, base, sigma_space = _scene(raw, args)
        display, params, detail = map_display(lin, y, base, args, dict(zip(keys, used[i])))
        steady, _, _ = map_display(lin, y, base, args, fixed)
        l_used.append(float(cc.linear_srgb_to_oklab(np.clip(display, 0, 1))[..., 0].mean()))
        l_fixed.append(float(cc.linear_srgb_to_oklab(np.clip(steady, 0, 1))[..., 0].mean()))
        frame_report = describe_tonemap(lin, y, display, args, params, detail, sigma_space)
        for f in tonemap_findings(frame_report):
            f["frame"] = path.name
            found.append(f)
        written = save_linear(out_dir / f"{path.stem}.png", np.clip(display, 0, 1), alpha, "srgb", args.bits,
                              args.force, list(frames))
        rows.append({"frame": path.name, "log_average_stops": round(float(series[i][0]), 4),
                     "adapted_log_average_stops": round(float(used[i][0]), 4),
                     "mean_display_lightness": round(l_used[-1], 4), "output": written,
                     "clipped": frame_report["display_clipped"], "halo_index": frame_report.get("halo_index")})
    added = np.abs(np.diff(l_used) - np.diff(l_fixed)) if len(frames) > 1 else np.zeros(1)
    spread = float(np.percentile(series[:, 0], 95) - np.percentile(series[:, 0], 5))
    report = {"operator": args.operator, "frames": len(frames), "adapt": args.adapt, "fps": fps,
              "adapt_up_s": up, "adapt_down_s": down, "statistics": keys,
              "shot_log_average_range_stops_5_95": round(spread, 3),
              "adaptation_added_change_max": round(float(added.max()), 4),
              "note": "adaptation_added_change is the frame-to-frame change in mean display lightness (Oklab L) "
                      "beyond what one fixed mapping for the whole shot would give",
              "per_frame": rows}
    worst = float(added.max())
    if args.adapt == "frame" and worst > 0.02:
        found.append(finding("WARN", "adaptation-pumping", f"adapting every frame on its own changes brightness by up "
                             f"to {worst:.3f} L beyond the scene's own change (at {frames[int(added.argmax()) + 1].name}); "
                             "use --adapt shot, or smooth for a deliberate eye-adaptation"))
    if args.adapt == "shot" and spread > 2.0:
        found.append(finding("WARN", "wide-shot-range", f"the light level moves {spread:.1f} stops through the shot; "
                             "one fixed mapping will crush its dark part or clip its bright part: split the shot or "
                             "use --adapt smooth"))
    if args.adapt == "smooth":
        found.append(finding("PASS", "adaptation-smoothed", f"the adaptation adds up to {worst:.3f} L per frame, "
                             f"approaching brighter light in about {up} s and darker in about {down} s"))
    if not any(f["status"] == "WARN" for f in found) and args.adapt != "smooth":
        found.append(finding("PASS", "tonemapped", "no frame crossed a review threshold and the mapping does not pump"))
    report.update({"findings": found, "status": overall(found)})
    return report


# ---------------------------------------------------------------- motion blur by temporal integration
SHUTTER_PROFILES = {
    "box": lambda u: np.ones_like(u),                              # an ideal shutter: open fully, at once
    "triangle": lambda u: 1 - np.abs(2 * u - 1),                    # opening and closing take the whole interval
    "cosine": lambda u: np.sin(np.pi * u),                          # a smooth opening and closing
}


def edge_centres(slope, gx, gy):
    """Pixels on the crest of an edge: slope not below either neighbour along the gradient direction
    (non-maximum suppression with the direction quantised to 0, 45, 90 or 135 degrees)."""
    sector = np.round(((np.degrees(np.arctan2(gy, gx)) + 180) % 180) / 45).astype(int) % 4
    p = np.pad(slope, 1, mode="edge")
    centre = p[1:-1, 1:-1]
    neighbours = {0: (p[1:-1, 2:], p[1:-1, :-2]), 1: (p[2:, 2:], p[:-2, :-2]),
                  2: (p[2:, 1:-1], p[:-2, 1:-1]), 3: (p[2:, :-2], p[:-2, 2:])}
    crest = np.zeros(slope.shape, bool)
    for s, (n1, n2) in neighbours.items():
        crest |= (sector == s) & (centre >= n1) & (centre >= n2)
    return crest


def edge_travel(planes, sigma=1.5):
    """Largest edge travel between neighbouring subframes, in pixels, by normal flow: the change over time
    divided by the spatial slope, read on edge crests (where that ratio is closest to the true displacement
    whatever the edge's contrast), 95th percentile per pair, worst pair. Measured on luminance of premultiplied
    linear light blurred by `sigma`, so hard edges have a ramp and an antialiased edge keeps its profile at
    every subpixel position (lightness would not); pixels within 3 sigma of the frame border are left out,
    where the blur's padding distorts the ramp. Antialiased hard edges moving exactly 1 px per subframe
    measure about 1.1, 1.5 px about 1.7 and 2 px about 2.4; a jump larger than the object reads high but
    bounded. Repeating detail that moves a whole period between subframes measures as still, which no image
    comparison can see."""
    blurred = [gaussian_blur(p, sigma) for p in planes]
    scale = max(float(np.percentile(np.stack(planes), 99)), 1e-6)
    margin = int(math.ceil(3 * sigma))
    inside = np.zeros(planes[0].shape, bool)
    inside[margin:-margin or None, margin:-margin or None] = True
    if not inside.any():
        inside[:] = True
    steps = []
    for a, b in zip(blurred[:-1], blurred[1:]):
        gy, gx = np.gradient((a + b) / 2)
        slope = np.hypot(gx, gy)
        crest = edge_centres(slope, gx, gy) & inside & (slope > max(0.05 * slope[inside].max(), 0.002 * scale))
        if crest.any():
            steps.append(float(np.percentile(np.abs(b - a)[crest] / slope[crest], 95)))
    return max(steps) if steps else 0.0


def shutter(args):
    """Integrate subframes rendered across each frame's open shutter into motion-blurred frames, in linear
    light, with a shutter efficiency profile; check that the subframes are dense enough by how far edges
    travel between them (measured, and computed from --speed when the motion is known)."""
    from _colour_io import list_frames
    paths = list_frames(args.subframes, args.pattern)
    n = int(args.per_frame)
    if n < 2 or len(paths) % n:
        raise ValueError(f"{len(paths)} subframes do not divide into frames of {n}; --per-frame must be 2 or more")
    angle = finite(args.shutter_angle, "shutter_angle", 1, 360)
    limit = finite(args.max_travel, "max_travel", 0.1, 100)
    u = (np.arange(n) + 0.5) / n
    weights = SHUTTER_PROFILES[args.profile](u)
    out_dir = Path(args.out_dir)
    frames, written = [], []
    for index in range(len(paths) // n):
        group = paths[index * n:(index + 1) * n]
        stack, alpha = [], []
        for path in group:
            lin, a, _ = load_linear(path, args.encoding)
            stack.append(lin)
            alpha.append(a if a is not None else np.ones(lin.shape[:2]))
        stack, alpha = np.stack(stack), np.stack(alpha)
        coverage = np.tensordot(weights, alpha, 1) / weights.sum()
        colour = np.tensordot(weights, stack * alpha[..., None], 1) / weights.sum()   # premultiplied
        full = np.where(coverage[..., None] > 1e-6, colour / np.maximum(coverage, 1e-6)[..., None], 0.0)
        travel = edge_travel([luminance(s * a[..., None]) for s, a in zip(stack, alpha)])
        row = {"frame": index, "subframes": [p.name for p in group],
               "edge_travel_per_subframe_px": round(travel, 2)}
        if args.encoding == "srgb":                                # what averaging encoded values would have given
            encoded = np.tensordot(weights, cc.srgb_encode(np.clip(stack, 0, 1)), 1) / weights.sum()
            l_full = cc.linear_srgb_to_oklab(np.clip(full, 0, None))[..., 0]
            l_enc = cc.linear_srgb_to_oklab(cc.srgb_decode(encoded))[..., 0]
            row["encoded_average_difference_p99"] = round(float(np.percentile(np.abs(l_full - l_enc), 99)), 4)
        has_alpha = bool(np.any(alpha < 1))
        written.append(save_linear(out_dir / f"{group[0].stem}_blur.png" if args.encoding == "srgb" or
                                   group[0].suffix.lower() == ".png" else out_dir / f"{group[0].stem}_blur.hdr",
                                   full, coverage if has_alpha else None, args.encoding, args.bits, args.force,
                                   list(paths)))
        frames.append(row)
    worst = max(r["edge_travel_per_subframe_px"] for r in frames)
    open_fraction = angle / 360
    report = {"frames": len(frames), "per_frame": n, "profile": args.profile, "shutter_angle": angle,
              "shutter_seconds_at_fps": round(open_fraction / finite(args.fps, "fps", 1, 1000), 6),
              "exposure_vs_180_degrees_stops": round(math.log2(angle / 180), 3),
              "max_travel_px": limit, "worst_measured_travel_px": worst,
              "note": "subframes are averaged, so brightness does not follow the shutter angle; a physical camera's "
                      "exposure does, by exposure_vs_180_degrees_stops"}
    found = []
    if worst > limit:
        found.append(finding("WARN", "undersampled-blur", f"edges travel about {worst} px between subframes "
                             f"(limit {limit}): the blur will show steps or separate copies of moving edges; render "
                             "more subframes across the open shutter, about one per pixel of the fastest edge's travel"))
    if args.speed is not None:
        speed = finite(args.speed, "speed", 0)
        from_speed = speed * open_fraction / n
        report.update({"speed_px_per_frame": speed, "travel_from_speed_px": round(from_speed, 3),
                       "subframes_for_one_px_steps": max(2, math.ceil(speed * open_fraction))})
        if from_speed > limit:
            found.append(finding("WARN", "too-few-subframes-for-speed", f"at {speed} px per frame and {angle} degrees "
                                 f"the shutter sweeps {speed * open_fraction:.1f} px, so {n} subframes are "
                                 f"{from_speed:.2f} px apart; render {report['subframes_for_one_px_steps']} or more"))
    if any(r.get("encoded_average_difference_p99", 0) > 0.02 for r in frames):
        found.append(finding("PASS", "linear-integration", "averaging encoded values would have dimmed bright "
                             "streaks and darkened blurred edges; the integration here is in linear light"))
    if not any(f["status"] == "WARN" for f in found):
        found.insert(0, finding("PASS", "subframes-dense-enough", f"edges travel at most {worst} px between subframes "
                                f"(limit {limit}), so the blur should be continuous; repeating detail that moves a whole "
                                "period per subframe would still look still to this check, so give --speed when the "
                                "motion is known"))
    report.update({"per_frame_report": frames, "outputs": written, "findings": found, "status": overall(found)})
    return report


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("develop", help="Bayer mosaic -> linear RGB")
    p.add_argument("--input", required=True)
    p.add_argument("--meta", help="JSON with pattern, black, white, as_shot_gains, xyz_to_camera")
    p.add_argument("--pattern", help="RGGB, BGGR, GRBG or GBRG")
    p.add_argument("--black", help="one value or four in pattern order, in raw units")
    p.add_argument("--white", type=float, help="saturation level in raw units")
    p.add_argument("--dark", help="dark frame (same exposure, lens capped) subtracted instead of the black level")
    p.add_argument("--flat", help="flat-field frame for lens shading")
    p.add_argument("--shading", help="radial model k1,k2 when there is no flat-field frame")
    p.add_argument("--wb", choices=("as-shot", "gains", "grey-region", "none"), default="as-shot")
    p.add_argument("--gains", help="r,g,b white balance multipliers")
    p.add_argument("--region", help="x,y,w,h of a neutral region on the mosaic, for --wb grey-region")
    p.add_argument("--demosaic", choices=("mhc", "bilinear"), default="mhc")
    p.add_argument("--highlights", choices=("clip", "keep"), default="clip",
                   help="clip makes clipped sites neutral; keep leaves them for a later bracket merge")
    p.add_argument("--xyz-to-camera", help="9 numbers, row-major (DNG ColorMatrix / Adobe coefficients)")
    p.add_argument("--space", default="srgb-linear", help="output linear space, e.g. acescg, rec2020-linear")
    p.add_argument("--exposure", type=float, default=0.0, help="stops applied on output")
    p.add_argument("--out", required=True, help=".hdr or .npy (linear), or .png (16-bit encoded sRGB)")
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")

    for name in ("merge", "fuse"):
        p = sub.add_parser(name)
        p.add_argument("--inputs", nargs="+", required=True)
        p.add_argument("--align", choices=("none", "mtb"), default="none")
        p.add_argument("--max-bits", type=int, default=6, help="MTB search reaches 2**max_bits - 1 pixels")
        p.add_argument("--out", required=True)
        p.add_argument("--report")
        p.add_argument("--force", action="store_true")
        if name == "merge":
            p.add_argument("--times", help="exposure times, e.g. 1/30,1/125,1/500")
            p.add_argument("--ev", help="EV offsets instead of times, e.g. 0,-2,-4")
            p.add_argument("--response", choices=("srgb", "linear", "recover"), default="srgb")
            p.add_argument("--smoothness", type=float, default=50.0, help="Debevec smoothness weight")
            p.add_argument("--clip-level", type=float, default=1.0, help="saturation level of float inputs")
            p.add_argument("--weighting", choices=("hat", "snr"), default="snr")
            p.add_argument("--reference", type=int, help="input index motion is judged against (default middle)")
            p.add_argument("--ghost-threshold", type=float, default=0.5, help="stops; 0 turns rejection off")
        else:
            p.add_argument("--contrast-weight", type=float, default=1.0)
            p.add_argument("--saturation-weight", type=float, default=1.0)
            p.add_argument("--exposure-weight", type=float, default=1.0)
            p.add_argument("--bits", type=int, choices=(8, 16), default=8)

    p = sub.add_parser("tonemap")
    p.add_argument("--input", help="one high-range image (with --out)")
    p.add_argument("--frames", help="a folder of frames forming one shot (with --out-dir)")
    p.add_argument("--pattern", default="*")
    p.add_argument("--adapt", choices=("shot", "smooth", "frame"), default="shot",
                   help="for --frames: one mapping for the whole shot (no pumping), a smoothed adaptation that "
                        "follows the light with --adapt-up/--adapt-down time constants, or each frame on its own")
    p.add_argument("--adapt-up", type=float, default=0.3, help="seconds to adapt toward brighter light (smooth)")
    p.add_argument("--adapt-down", type=float, default=1.0, help="seconds to adapt toward darker light (smooth)")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--out-dir", help="output folder for --frames")
    p.add_argument("--encoding", choices=("linear", "srgb"), default="linear",
                   help="how a PNG/.npy input is to be read; .hdr is always linear")
    p.add_argument("--operator", choices=("reinhard", "filmic", "aces-fit", "local"), default="local")
    p.add_argument("--apply", choices=("luminance", "rgb"), default="luminance")
    p.add_argument("--exposure", type=float, default=0.0)
    p.add_argument("--key", type=float, default=0.18)
    p.add_argument("--white", type=float, help="Reinhard burn-out level (default the 99.9th percentile)")
    p.add_argument("--base", choices=("bilateral", "guided", "gaussian"), default="bilateral")
    p.add_argument("--target-stops", type=float, default=5.0, help="base range after compression")
    p.add_argument("--detail", type=float, default=1.0)
    p.add_argument("--sigma-space", type=float, help="pixels (default 2%% of the diagonal)")
    p.add_argument("--sigma-range", type=float, default=1.0, help="stops")
    p.add_argument("--saturation", type=float, default=1.0, help="exponent on colour ratios")
    p.add_argument("--bits", type=int, choices=(8, 16), default=8)
    p.add_argument("--out", help="output PNG for --input")
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("shutter")
    p.add_argument("--subframes", required=True, help="folder of subframes, sorted in time order")
    p.add_argument("--pattern", default="*")
    p.add_argument("--per-frame", type=int, required=True, help="subframes spread across each open shutter")
    p.add_argument("--shutter-angle", type=float, default=180.0, help="degrees, for the exposure record")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--profile", choices=tuple(SHUTTER_PROFILES), default="box")
    p.add_argument("--encoding", choices=("srgb", "linear"), default="srgb")
    p.add_argument("--max-travel", type=float, default=1.5,
                   help="edge travel between neighbouring subframes accepted, in pixels (default 1.5). Hard "
                        "antialiased edges moving 1 px per subframe measure about 1.1 and blur smoothly; steps "
                        "start to show from about 1.5 px; soft or defocused content tolerates several")
    p.add_argument("--speed", type=float,
                   help="fastest screen-space motion in pixels per frame, when known: the subframe spacing is "
                        "also computed from it, which catches repeating detail the image measure cannot")
    p.add_argument("--bits", type=int, choices=(8, 16), default=16)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.command:
        parser.error("choose develop, merge, fuse, tonemap or shutter, or pass --self-test")
    handlers = {"develop": develop, "merge": merge, "fuse": fuse, "tonemap": tonemap, "shutter": shutter}
    try:
        result = handlers[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    emit_json(result, args.report, args.force)
    return 0 if result["status"] != "FAIL" else 1


# ---------------------------------------------------------------- self-test
def _mosaic_from(camera, pattern, black, white):
    cfa = cfa_index(camera.shape[:2], pattern)
    picked = np.take_along_axis(camera, cfa[..., None], axis=-1)[..., 0]
    return black + np.clip(picked, 0, 1) * (white - black), cfa


def self_test():
    import tempfile
    rng = np.random.default_rng(11)
    h, w = 64, 96
    yy, xx = np.mgrid[0:h, 0:w]
    scene = np.stack([0.15 + 0.6 * (xx / w), 0.2 + 0.5 * (yy / h), 0.5 - 0.35 * (xx / w) * (yy / h)], -1)
    xyz_to_cam = np.array([4716, 603, -830, -7798, 15474, 2480, -1496, 1937, 6651]) / 10000.0  # published D65 matrix
    cam_rgb = np.linalg.inv(camera_to_srgb(xyz_to_cam))
    assert np.allclose(camera_to_srgb(xyz_to_cam) @ np.ones(3), np.ones(3)), "camera white must map to sRGB white"
    as_shot = np.array([2.1, 1.0, 1.6])
    camera = (scene @ cam_rgb.T) / as_shot

    # demosaicing reproduces a constant colour exactly and a smooth field closely
    flat = np.ones((h, w, 3)) * np.array([0.3, 0.5, 0.2])
    for pattern in ("RGGB", "BGGR", "GRBG", "GBRG"):
        cfa = cfa_index((h, w), pattern)
        m = np.take_along_axis(flat, cfa[..., None], axis=-1)[..., 0]
        assert np.allclose(demosaic_mhc(m, cfa), flat) and np.allclose(demosaic_bilinear(m, cfa), flat), pattern

    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        raw, cfa = _mosaic_from(camera, "RGGB", 256.0, 4095.0)
        np.save(root / "mosaic.npy", raw)
        meta = {"pattern": "RGGB", "black": 256, "white": 4095, "as_shot_gains": as_shot.tolist(),
                "xyz_to_camera": xyz_to_cam.tolist()}
        (root / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        args = build_parser().parse_args(["develop", "--input", str(root / "mosaic.npy"), "--meta",
                                          str(root / "meta.json"), "--out", str(root / "dev.npy")])
        report = develop(args)
        developed = np.load(root / "dev.npy")
        inner = (slice(2, -2), slice(2, -2))
        assert np.max(np.abs(developed[inner] - scene[inner])) < 2e-3, np.max(np.abs(developed[inner] - scene[inner]))
        assert report["status"] == "PASS", report["findings"]

        # radial lens falloff applied to the sensor is undone by the same model
        r2 = ((yy - (h - 1) / 2) ** 2 + (xx - (w - 1) / 2) ** 2) / (((h - 1) / 2) ** 2 + ((w - 1) / 2) ** 2)
        vignetted = 256.0 + (raw - 256.0) / (1 + 0.6 * r2)
        np.save(root / "vig.npy", vignetted)
        args = build_parser().parse_args(["develop", "--input", str(root / "vig.npy"), "--meta", str(root / "meta.json"),
                                          "--shading", "0.6,0", "--out", str(root / "vig_dev.npy")])
        develop(args)
        assert np.max(np.abs(np.load(root / "vig_dev.npy")[inner] - scene[inner])) < 2e-3

        # clipped photosites are counted and, with --highlights clip, come out neutral
        burnt = raw.copy()
        burnt[10:20, 10:30] = 4095.0
        np.save(root / "burnt.npy", burnt)
        args = build_parser().parse_args(["develop", "--input", str(root / "burnt.npy"), "--meta", str(root / "meta.json"),
                                          "--out", str(root / "burnt_dev.npy")])
        report = develop(args)
        assert report["clipped_photosites"]["R"] > 0 and report["status"] == "WARN"
        patch = np.load(root / "burnt_dev.npy")[12:18, 12:28]
        assert np.ptp(patch, axis=-1).max() < 1e-6, "clipped highlights must be neutral"

    # photon-transfer noise model recovers a known slope and floor
    signal = np.tile(np.linspace(0.05, 0.85, 256), (256, 1))
    slope_true, floor_true = 4e-4, 4e-6
    noisy = signal + rng.normal(0, 1, signal.shape) * np.sqrt(slope_true * signal + floor_true)
    model = noise_model(noisy, cfa_index(noisy.shape, "RGGB"), np.zeros(noisy.shape, bool))
    assert abs(model["G"]["shot_slope"] / slope_true - 1) < 0.25, model["G"]

    # merge: three brackets of a 15-stop scene, quantised to 8 bits through the sRGB curve
    radiance = 2.0 ** (-9 + 15 * (xx / w))[..., None] * np.array([1.0, 0.9, 0.7]) * (1 + 0.3 * np.sin(yy / 5.0))[..., None]
    times = [1.0, 1 / 16, 1 / 256]
    brackets = [np.round(cc.srgb_encode(np.clip(radiance * t, 0, 1)) * 255) / 255 for t in times]
    truth = radiance * times[1]
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        files = []
        for k, b in enumerate(brackets):
            files.append(str(root / f"b{k}.png"))
            write_image(files[-1], b)
        args = build_parser().parse_args(["merge", "--inputs", *files, "--times", "1,1/16,1/256",
                                          "--out", str(root / "m.npy")])
        report = merge(args)
        merged = np.load(root / "m.npy")
        valid = (truth @ LUMA > 1e-4)
        rel = np.abs(merged - truth)[valid] / truth[valid]
        assert np.median(rel) < 0.02 and report["unrecovered_highlights"] == 0, (np.median(rel), report)
        assert report["dynamic_range_stops_0_1_to_99_9"] > 12, report

        # Debevec-Malik recovers the sRGB-shaped response from the brackets alone
        curve, decreasing = debevec_response([np.round(b * 255).astype(int) for b in brackets], times)
        expected = cc.srgb_decode(np.arange(256) / 255.0)
        mid = slice(40, 230)
        ratio = curve[mid, 1] / expected[mid]
        assert np.std(ratio / ratio.mean()) < 0.06, np.std(ratio / ratio.mean())

        # alignment: two crops of one scene, differently exposed and offset, are brought back together.
        # The scene has structure at several scales, as MTB needs: it decides coarse level first.
        big = sum(gaussian_blur(rng.random((h + 20, w + 20)), s) * s for s in (1.5, 4.0, 12.0))
        big = (np.argsort(np.argsort(big.ravel())).reshape(big.shape) + 0.5) / big.size   # tones spread 0..1
        frames = [np.round(cc.srgb_encode(np.repeat(np.clip(big[oy:oy + h, ox:ox + w, None] * g, 0, 1), 3, -1)) * 255)
                  for oy, ox, g in ((10, 10, 1.0), (13, 5, 0.25), (8, 12, 0.06))]   # content moved (+5,-3), (-2,+2)
        greys = [_ward_grey(f / 255) for f in frames]
        shifts, residuals, reach = align_frames(greys, [1.0, 0.25, 0.06], 0, 6)
        assert shifts == [[0, 0], [-5, 3], [2, -2]], (shifts, residuals)
        assert max(residuals) < RANK_RESIDUAL_LIMIT and reach == 15, (residuals, reach)

        # motion: an object present only in the longest exposure is rejected where both frames are measurable
        ghosted = brackets[0].copy()
        ghosted[20:40, 40:50] = 0.15
        write_image(str(root / "ghost.png"), ghosted)
        args = build_parser().parse_args(["merge", "--inputs", str(root / "ghost.png"), files[1], files[2],
                                          "--times", "1,1/16,1/256", "--out", str(root / "g.npy")])
        report = merge(args)
        assert report["ghost_fraction"][0] > 0.02, report["ghost_fraction"]

        # burst: equal exposures average down the noise
        clean = cc.srgb_encode(np.clip(scene * 0.5, 0, 1))
        burst = []
        for k in range(4):
            burst.append(str(root / f"n{k}.png"))
            write_image(burst[-1], np.clip(clean + rng.normal(0, 0.02, clean.shape), 0, 1), bits=16)
        args = build_parser().parse_args(["merge", "--inputs", *burst, "--times", "1,1,1,1", "--out",
                                          str(root / "burst.npy"), "--weighting", "hat"])
        report = merge(args)
        assert report["burst"] and report["mean_effective_frames"] > 3.5, report
        single = np.std(cc.srgb_decode(np.clip(clean + rng.normal(0, 0.02, clean.shape), 0, 1)) - scene * 0.5)
        assert np.std(np.load(root / "burst.npy") - scene * 0.5) < 0.7 * single

        # fusion: weights sum to one, so fusing copies of one image returns it
        same, _ = fuse_codes([brackets[1], brackets[1]])
        assert np.allclose(same, brackets[1], atol=1e-9)
        args = build_parser().parse_args(["fuse", "--inputs", *files, "--out", str(root / "f.png")])
        report = fuse(args)
        # the report rounds each fraction to 4 decimals, so their sum can miss 1 by up to 1.5e-4
        assert abs(sum(report["dominant_fraction"]) - 1) < 5e-4 and report["dominant_fraction"][0] > 0.1, report

        # tone mapping: luminance mapping keeps hue; per-channel filmic skews it; edge-aware bases halo less
        write_image(str(root / "hdr.npy"), merged)
        window = np.ones((h, w, 3)) * np.array([0.05, 0.045, 0.04]) * (1 + 0.2 * np.sin(xx / 3) * np.sin(yy / 3))[..., None]
        window[16:48, 40:70] = np.array([40.0, 36.0, 30.0])
        write_image(str(root / "window.npy"), window)
        reports = {}
        for name, source, extra in (("reinhard", "hdr", ["--operator", "reinhard"]),
                                    ("filmic-rgb", "hdr", ["--operator", "filmic", "--apply", "rgb"]),
                                    ("filmic-lum", "hdr", ["--operator", "filmic"]),
                                    ("bilateral", "window", ["--operator", "local", "--base", "bilateral"]),
                                    ("gaussian", "window", ["--operator", "local", "--base", "gaussian"])):
            args = build_parser().parse_args(["tonemap", "--input", str(root / f"{source}.npy"), "--out",
                                              str(root / f"{name}.png"), *extra])
            reports[name] = tonemap(args)
        assert reports["filmic-lum"]["mean_hue_shift_degrees"] < reports["filmic-rgb"]["mean_hue_shift_degrees"]
        assert reports["bilateral"]["halo_index"] < reports["gaussian"]["halo_index"], reports

        # a shot: a bright window opens at frame 5 while the room's light stays the same. Adapting each frame on
        # its own darkens the room when it opens (reported as pumping); one mapping for the shot keeps the room
        # steady; a smoothed adaptation spreads the change over several frames
        shot = root / "shot"
        shot.mkdir()
        room = np.ones((h, w, 3)) * np.array([0.05, 0.045, 0.04]) * (1 + 0.2 * np.sin(xx / 3) * np.sin(yy / 3))[..., None]
        for k in range(10):
            frame = room.copy()
            if k >= 5:
                frame[16:48, 40:70] = np.array([40.0, 36.0, 30.0])
            write_image(str(shot / f"t{k:02d}.npy"), frame)
        corner = {}
        for policy in ("frame", "shot", "smooth"):
            args = build_parser().parse_args(["tonemap", "--frames", str(shot), "--out-dir", str(root / f"tm_{policy}"),
                                              "--operator", "reinhard", "--adapt", policy])
            reports[policy] = tonemap(args)
            corner[policy] = np.array([read_image(r["output"])[0][4:12, 4:12, 1].mean() for r in reports[policy]["per_frame"]])
        assert "adaptation-pumping" in {f["code"] for f in reports["frame"]["findings"]}, reports["frame"]["findings"]
        assert np.ptp(corner["shot"]) < 1 / 255 and reports["shot"]["adaptation_added_change_max"] == 0, corner["shot"]
        jumps = {p: np.abs(np.diff(c)).max() for p, c in corner.items()}
        assert jumps["frame"] > 0.05 and jumps["smooth"] < 0.6 * jumps["frame"], jumps
        assert np.sum(np.abs(np.diff(corner["smooth"])) > 2 / 255) >= 3, corner["smooth"]   # spread over frames

        # shutter: a bright square moving under the shutter integrates to its time average in linear light;
        # dense subframes converge, sparse ones are reported; encoded averaging would have dimmed the streak
        for name, step, count in (("dense", 1, 16), ("sparse", 8, 2)):
            folder = root / name
            folder.mkdir()
            for k in range(count):
                frame = np.full((24, 64, 3), 0.02)
                frame[8:16, 4 + k * step:12 + k * step] = 1.0
                write_image(str(folder / f"s{k:03d}.png"), cc.srgb_encode(frame), bits=16)
            args = build_parser().parse_args(["shutter", "--subframes", str(folder), "--per-frame", str(count),
                                              "--out-dir", str(root / f"{name}_out"), "--shutter-angle", "90"])
            report = shutter(args)
            if name == "dense":
                blurred = load_linear(report["outputs"][0], "srgb")[0]
                expected = 0.02 + (1.0 - 0.02) * np.clip(np.convolve(((np.arange(64) >= 4) & (np.arange(64) < 12)) * 1.0,
                                                                      np.ones(16) / 16, mode="full")[:64], 0, 1)
                assert np.max(np.abs(blurred[12, :, 1] - expected)) < 2e-3, np.max(np.abs(blurred[12, :, 1] - expected))
                assert report["status"] == "PASS" and report["exposure_vs_180_degrees_stops"] == -1.0, report
                assert 0.8 <= report["worst_measured_travel_px"] <= 1.4, report["worst_measured_travel_px"]
                assert report["per_frame_report"][0]["encoded_average_difference_p99"] > 0.02
                assert report["findings"][0]["code"] == "subframes-dense-enough", report["findings"]
                # the same subframes judged against a known speed of 64 px per frame at 90 degrees (16 px swept):
                # 16 subframes are 1 px apart and pass; at 128 px per frame they are 2 px apart and warn
                for speed, ok in ((64, True), (128, False)):
                    args = build_parser().parse_args(["shutter", "--subframes", str(folder), "--per-frame", "16",
                                                      "--out-dir", str(root / f"speed{speed}"), "--shutter-angle", "90",
                                                      "--speed", str(speed)])
                    report = shutter(args)
                    codes = {f["code"] for f in report["findings"]}
                    assert ("too-few-subframes-for-speed" in codes) != ok, (speed, report["findings"])
                assert report["subframes_for_one_px_steps"] == 32 and report["travel_from_speed_px"] == 2.0, report
            else:
                assert "undersampled-blur" in {f["code"] for f in report["findings"]}, report["findings"]
                assert report["worst_measured_travel_px"] > 3, report["worst_measured_travel_px"]

        # coverage: a red square moving over transparency integrates premultiplied, so the streak keeps its
        # red all the way to its faint ends instead of darkening, and its alpha is the time-averaged coverage
        folder = root / "alpha"
        folder.mkdir()
        for k in range(8):
            frame = np.zeros((16, 40, 4))
            frame[4:12, 4 + k:12 + k] = [1.0, 0.0, 0.0, 1.0]
            write_image(str(folder / f"a{k:02d}.png"), frame, bits=16)
        args = build_parser().parse_args(["shutter", "--subframes", str(folder), "--per-frame", "8",
                                          "--out-dir", str(root / "alpha_out")])
        report = shutter(args)
        streak, _ = read_image(report["outputs"][0])
        coverage_row = streak[8, :, 3]
        assert abs(coverage_row[4] - 1 / 8) < 1e-3 and abs(coverage_row[12] - 7 / 8) < 1e-3, coverage_row[:20]
        visible = coverage_row > 0
        assert np.allclose(streak[8, visible, 0], 1.0, atol=1e-3) and np.allclose(streak[8, visible, 1:3], 0, atol=1e-3)
    print("capture_merge self-test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
