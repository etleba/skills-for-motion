#!/usr/bin/env python3
"""Image mathematics shared by the Developing Looks scripts. Import only; there is no command line.

Colour
  sRGB, gamma 2.2 and gamma 2.4 transfer; linear RGB conversion between sRGB/Rec. 709, Display P3,
  Rec. 2020 and ACEScg primaries through XYZ (D65, ACES white adapted by Bradford); CIELAB (D65 white),
  Oklab, CIEDE2000 and Rec. 709 relative luminance. The colour code is adapted from the colour and light
  Skill's verified core and rechecked here against colour-science.
Filters
  Gaussian blur (scipy when installed, otherwise three matched box passes), 3x3 Sobel gradients with
  reflect-101 borders, binomial Gaussian and Laplacian pyramids (OpenCV's pyrDown and pyrUp kernel),
  three-band frequency split, and the Immerkaer (1996) noise estimate.
Resampling
  Separable antialiased convolution with Pillow's kernel placement and support scaling (box, triangle,
  hamming, bicubic a=-0.5, lanczos3) plus Mitchell-Netravali (B = C = 1/3). Callers resample linear light,
  premultiplied by alpha when there is one.
Registration
  Phase correlation for a whole-frame translation, and a translation by bilinear interpolation.
Look operations
  white-balance gains, exposure in stops, contrast about a grey pivot, Oklab chroma scale, ASC CDL
  (slope, offset, power, saturation), tone curves and seeded grain; one fixed, stated order.
Contact sheets
  labelled grids of frames at one scale, with an optional nearest-neighbour enlargement of a crop.
Every array function works on the last axis or on whole images, so a pixel and a frame use the same code.
"""
from __future__ import annotations

import math

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])


# ---------------------------------------------------------------- transfer functions
def srgb_decode(v):
    """sRGB piecewise curve, extended to negative values by symmetry (as CSS Color 4 does)."""
    v = np.asarray(v, dtype=np.float64)
    a = np.abs(v)
    return np.sign(v) * np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def srgb_encode(v):
    v = np.asarray(v, dtype=np.float64)
    a = np.abs(v)
    return np.sign(v) * np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


ENCODINGS = ("srgb", "linear", "gamma2.2", "gamma2.4")


def decode(values, encoding):
    """Code values -> linear light for a named encoding."""
    v = np.asarray(values, dtype=np.float64)
    if encoding == "srgb":
        return srgb_decode(v)
    if encoding == "linear":
        return v
    if encoding in ("gamma2.2", "gamma2.4"):
        g = float(encoding[5:])
        return np.sign(v) * np.abs(v) ** g
    raise ValueError(f"unknown encoding {encoding!r}; use one of {ENCODINGS}")


def encode(values, encoding):
    v = np.asarray(values, dtype=np.float64)
    if encoding == "srgb":
        return srgb_encode(v)
    if encoding == "linear":
        return v
    if encoding in ("gamma2.2", "gamma2.4"):
        g = float(encoding[5:])
        return np.sign(v) * np.abs(v) ** (1.0 / g)
    raise ValueError(f"unknown encoding {encoding!r}; use one of {ENCODINGS}")


# ---------------------------------------------------------------- linear RGB spaces
_WHITES_XY = {"D65": (0.3127, 0.3290), "ACES": (0.32168, 0.33767)}
_PRIMARIES = {
    "srgb": ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060), "D65"),
    "display-p3": ((0.680, 0.320), (0.265, 0.690), (0.150, 0.060), "D65"),
    "rec2020": ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046), "D65"),
    "acescg": ((0.713, 0.293), (0.165, 0.830), (0.128, 0.044), "ACES"),
}
LINEAR_SPACES = tuple(_PRIMARIES)
_BRADFORD = np.array([[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]])


def _xyz(x, y):
    return np.array([x / y, 1.0, (1.0 - x - y) / y])


def _rgb_to_xyz65(space):
    r, g, b, white = _PRIMARIES[space]
    p = np.column_stack([_xyz(*xy) for xy in (r, g, b)])
    m = p * np.linalg.solve(p, _xyz(*_WHITES_XY[white]))
    if white != "D65":
        s = _BRADFORD @ _xyz(*_WHITES_XY[white])
        d = _BRADFORD @ _xyz(*_WHITES_XY["D65"])
        m = np.linalg.inv(_BRADFORD) @ np.diag(d / s) @ _BRADFORD @ m
    return m


def linear_convert(rgb, source, destination):
    """Linear RGB in one set of primaries -> linear RGB in another (no transfer, no gamut mapping)."""
    for name in (source, destination):
        if name not in _PRIMARIES:
            raise ValueError(f"unknown primaries {name!r}; use one of {LINEAR_SPACES}")
    if source == destination:
        return np.asarray(rgb, dtype=np.float64)
    m = np.linalg.inv(_rgb_to_xyz65(destination)) @ _rgb_to_xyz65(source)
    return np.asarray(rgb, dtype=np.float64) @ m.T


_SRGB_TO_XYZ = _rgb_to_xyz65("srgb")
_D65 = _xyz(*_WHITES_XY["D65"])


def luminance(lin):
    """Rec. 709 / sRGB relative luminance of linear RGB."""
    return np.asarray(lin, dtype=np.float64)[..., :3] @ LUMA


def _lab_f(t):
    eps = 216 / 24389
    return np.where(t > eps, np.cbrt(t), (24389 / 27 * t + 16) / 116)


def lab_from_linear(lin):
    """Linear sRGB -> CIELAB with the D65 white (L* 0..100)."""
    xyz = np.asarray(lin, dtype=np.float64)[..., :3] @ _SRGB_TO_XYZ.T
    f = _lab_f(xyz / _D65)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def lstar_from_y(y):
    return 116 * _lab_f(np.asarray(y, dtype=np.float64)) - 16


def y_from_lstar(lstar):
    """Inverse of lstar_from_y: CIE L* (0..100) -> relative luminance Y (0..1)."""
    f = (np.asarray(lstar, dtype=np.float64) + 16) / 116
    return np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) / (24389 / 27))


_OK_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                   [0.0883024619, 0.2817188376, 0.6299787005]])
_OK_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]])
_OK_M1_INV, _OK_M2_INV = np.linalg.inv(_OK_M1), np.linalg.inv(_OK_M2)


def oklab_from_linear(lin):
    return np.cbrt(np.asarray(lin, dtype=np.float64)[..., :3] @ _OK_M1.T) @ _OK_M2.T


def linear_from_oklab(lab):
    return ((np.asarray(lab, dtype=np.float64) @ _OK_M2_INV.T) ** 3) @ _OK_M1_INV.T


def delta_e2000(lab1, lab2, kl=1.0, kc=1.0, kh=1.0):
    """CIEDE2000, following Sharma, Wu and Dalal (2005), including their hue-mean and hue-difference rules."""
    l1, l2 = np.asarray(lab1, float), np.asarray(lab2, float)
    L1, a1, b1 = l1[..., 0], l1[..., 1], l1[..., 2]
    L2, a2, b2 = l2[..., 0], l2[..., 1], l2[..., 2]
    cbar = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 0.5 * (1 - np.sqrt(cbar ** 7 / (cbar ** 7 + 25.0 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.where((a1p == 0) & (b1 == 0), 0.0, np.degrees(np.arctan2(b1, a1p)) % 360)
    h2p = np.where((a2p == 0) & (b2 == 0), 0.0, np.degrees(np.arctan2(b2, a2p)) % 360)
    zero = (c1p * c2p) == 0
    dh = h2p - h1p
    dh = np.where(zero, 0.0, np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh)))
    dL, dC = L2 - L1, c2p - c1p
    dH = 2 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh / 2))
    lbar, cbarp = (L1 + L2) / 2, (c1p + c2p) / 2
    hsum = h1p + h2p
    hbar = np.where(zero, hsum, np.where(np.abs(h1p - h2p) <= 180, hsum / 2,
                                         np.where(hsum < 360, (hsum + 360) / 2, (hsum - 360) / 2)))
    t = (1 - 0.17 * np.cos(np.radians(hbar - 30)) + 0.24 * np.cos(np.radians(2 * hbar))
         + 0.32 * np.cos(np.radians(3 * hbar + 6)) - 0.20 * np.cos(np.radians(4 * hbar - 63)))
    dtheta = 30 * np.exp(-(((hbar - 275) / 25) ** 2))
    rc = 2 * np.sqrt(cbarp ** 7 / (cbarp ** 7 + 25.0 ** 7))
    sl = 1 + 0.015 * (lbar - 50) ** 2 / np.sqrt(20 + (lbar - 50) ** 2)
    sc, sh = 1 + 0.045 * cbarp, 1 + 0.015 * cbarp * t
    rt = -np.sin(np.radians(2 * dtheta)) * rc
    tl, tc, th = dL / (kl * sl), dC / (kc * sc), dH / (kh * sh)
    return np.sqrt(np.maximum(tl ** 2 + tc ** 2 + th ** 2 + rt * tc * th, 0.0))


# ---------------------------------------------------------------- filters
def box_blur(image, radius):
    """Mean over a (2r+1)^2 window with edge replication, by cumulative sums along each axis."""
    if radius < 1:
        return np.array(image, dtype=np.float64, copy=True)
    out = np.asarray(image, dtype=np.float64)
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
    """Gaussian blur with edge replication. Sigmas up to 12 px use scipy when installed; larger ones (and all
    of them without scipy) use three box passes of matched variance, whose cost does not grow with sigma."""
    image = np.asarray(image, dtype=np.float64)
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


def sobel(plane):
    """3x3 Sobel derivatives (gx, gy) with reflect-101 borders, OpenCV's default; returns float arrays."""
    p = np.pad(np.asarray(plane, dtype=np.float64), 1, mode="reflect")
    h, w = p.shape[0] - 2, p.shape[1] - 2
    s = lambda dy, dx: p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
    gx = (s(-1, 1) + 2 * s(0, 1) + s(1, 1)) - (s(-1, -1) + 2 * s(0, -1) + s(1, -1))
    gy = (s(1, -1) + 2 * s(1, 0) + s(1, 1)) - (s(-1, -1) + 2 * s(-1, 0) + s(-1, 1))
    return gx, gy


def gradient_magnitude(plane):
    gx, gy = sobel(plane)
    return np.hypot(gx, gy)


_BINOMIAL = np.array([1.0, 4.0, 6.0, 4.0, 1.0]) / 16.0


def _blur5(a):
    """5-tap binomial blur along both axes, edges mirrored without repeating the edge sample (reflect-101)."""
    out = np.asarray(a, dtype=np.float64)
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
    """Upsample to `shape` (rows, cols) by zero insertion and the same kernel scaled by 4, computed at twice
    the coarse size and cropped, which is what OpenCV's pyrUp does for odd sizes too."""
    up = np.zeros((2 * a.shape[0], 2 * a.shape[1]) + a.shape[2:])
    up[::2, ::2] = a
    return (_blur5(up) * 4)[:shape[0], :shape[1]]


def laplacian_pyramid(a, levels):
    """(detail bands fine to coarse, residual). Each band is a level minus the expansion of the next, so
    reconstruction with the same expansion is exact whatever the filter."""
    bands, current = [], np.asarray(a, dtype=np.float64)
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
    out = [np.asarray(a, dtype=np.float64)]
    for _ in range(levels):
        if min(out[-1].shape[:2]) < 2:
            break
        out.append(pyr_down(out[-1]))
    return out


def band_split(image, fine_sigma, coarse_sigma):
    """Additive three-band split: macro = G(coarse); meso = G(fine) - G(coarse); micro = image - G(fine).
    The three bands sum back to the image exactly. Sigmas are in pixels of this image."""
    if not 0 < fine_sigma < coarse_sigma:
        raise ValueError("need 0 < fine sigma < coarse sigma")
    image = np.asarray(image, dtype=np.float64)
    fine, coarse = gaussian_blur(image, fine_sigma), gaussian_blur(image, coarse_sigma)
    return coarse, fine - coarse, image - fine


_IMMERKAER = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float64)


def noise_sigma(plane, mask=None):
    """Immerkaer (1996): the Laplacian-difference operator cancels smooth signal; sigma = sqrt(pi/2) mean|r| / 6.
    Strong edges leak into r, so only pixels below the 90th percentile of gradient are used."""
    plane = np.asarray(plane, dtype=np.float64)
    h, w = plane.shape
    if h < 8 or w < 8:
        return None
    r = sum(_IMMERKAER[i, j] * plane[i:h - 2 + i, j:w - 2 + j] for i in range(3) for j in range(3))
    gy, gx = np.gradient(plane)
    grad = np.hypot(gx, gy)[1:-1, 1:-1]
    keep = grad <= np.percentile(grad, 90)
    if mask is not None:
        keep &= mask[1:-1, 1:-1]
    return float(math.sqrt(math.pi / 2) * np.abs(r[keep]).mean() / 6) if keep.sum() > 50 else None


# ---------------------------------------------------------------- resampling
def _box(x):
    return np.where((x > -0.5) & (x <= 0.5), 1.0, 0.0)


def _triangle(x):
    x = np.abs(x)
    return np.where(x < 1.0, 1.0 - x, 0.0)


def _hamming(x):
    x = np.abs(x)
    px = np.pi * np.where(x == 0, 1.0, x)
    return np.where(x == 0, 1.0, np.where(x >= 1.0, 0.0, np.sin(px) / px * (0.54 + 0.46 * np.cos(px))))


def _bicubic(x, a=-0.5):
    x = np.abs(x)
    return np.where(x < 1.0, ((a + 2.0) * x - (a + 3.0)) * x * x + 1,
                    np.where(x < 2.0, (((x - 5) * x + 8) * x - 4) * a, 0.0))


def _sinc(x):
    px = np.pi * np.where(x == 0, 1.0, x)
    return np.where(x == 0, 1.0, np.sin(px) / px)


def _lanczos3(x):
    return np.where((x >= -3.0) & (x < 3.0), _sinc(x) * _sinc(x / 3.0), 0.0)


def _mitchell(x, b=1 / 3, c=1 / 3):
    x = np.abs(x)
    near = ((12 - 9 * b - 6 * c) * x ** 3 + (-18 + 12 * b + 6 * c) * x ** 2 + (6 - 2 * b)) / 6
    far = ((-b - 6 * c) * x ** 3 + (6 * b + 30 * c) * x ** 2 + (-12 * b - 48 * c) * x + (8 * b + 24 * c)) / 6
    return np.where(x < 1, near, np.where(x < 2, far, 0.0))


FILTERS = {"box": (_box, 0.5), "triangle": (_triangle, 1.0), "hamming": (_hamming, 1.0),
           "bicubic": (_bicubic, 2.0), "lanczos3": (_lanczos3, 3.0), "mitchell": (_mitchell, 2.0)}


def _coefficients(in_size, out_size, name):
    """Pillow's coefficient placement: centre = (i + 0.5) * scale, support widened by the scale when
    reducing, taps clipped to the image and renormalised (so edges are not darkened)."""
    kernel, support = FILTERS[name]
    scale = in_size / out_size
    filterscale = max(scale, 1.0)
    support = support * filterscale
    ksize = int(math.ceil(support)) * 2 + 1
    index = np.zeros((out_size, ksize), dtype=np.int64)
    weight = np.zeros((out_size, ksize))
    for i in range(out_size):
        centre = (i + 0.5) * scale
        lo = max(int(centre - support + 0.5), 0)
        hi = min(int(centre + support + 0.5), in_size)
        taps = np.arange(lo, hi)
        w = kernel((taps - centre + 0.5) / filterscale)
        total = w.sum()
        if total != 0:
            w = w / total
        index[i, :len(taps)] = taps
        weight[i, :len(taps)] = w
    return index, weight


def resize(image, width, height, name="lanczos3"):
    """Separable resize of a float image (H, W) or (H, W, C): horizontal pass, then vertical, as Pillow does.
    Resample linear light, premultiplied by alpha, for a correct result; this function only filters numbers."""
    if name not in FILTERS:
        raise ValueError(f"unknown filter {name!r}; use one of {sorted(FILTERS)}")
    out = np.asarray(image, dtype=np.float64)
    if width < 1 or height < 1:
        raise ValueError("target size must be at least 1x1")
    extra = (None,) * (out.ndim - 2)
    if out.shape[1] != width:
        index, weight = _coefficients(out.shape[1], width, name)        # (W_out, K)
        out = (out[:, index] * weight[(None, slice(None), slice(None)) + extra]).sum(axis=2)
    if out.shape[0] != height:
        index, weight = _coefficients(out.shape[0], height, name)       # (H_out, K)
        out = (out[index] * weight[(slice(None), slice(None), None) + extra]).sum(axis=1)
    return out


def resize_premultiplied(lin, alpha, width, height, name="lanczos3"):
    """Resize linear RGB with alpha: premultiply, filter colour and alpha alike, divide back where alpha > 0."""
    if alpha is None:
        return resize(lin, width, height, name), None
    a = np.asarray(alpha, dtype=np.float64)
    pre = resize(lin * a[..., None], width, height, name)
    a2 = resize(a, width, height, name)
    safe = np.where(a2 > 1e-6, a2, 1.0)
    return np.where(a2[..., None] > 1e-6, pre / safe[..., None], 0.0), np.clip(a2, 0.0, 1.0)


# ---------------------------------------------------------------- registration
def phase_shift(reference, moving):
    """Whole-frame translation (dx, dy) such that moving(x, y) ~ reference(x - dx, y - dy), by phase
    correlation with a Hann window and a parabolic subpixel peak. Returns (dx, dy, peak) where peak in 0..1
    is the normalised correlation height; a low peak means the frames share little structure."""
    a, b = np.asarray(reference, float), np.asarray(moving, float)
    if a.shape != b.shape or a.ndim != 2:
        raise ValueError("phase correlation needs two single-channel frames of one size")
    window = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    fa, fb = np.fft.fft2((a - a.mean()) * window), np.fft.fft2((b - b.mean()) * window)
    cross = fb * np.conj(fa)
    r = np.real(np.fft.ifft2(cross / np.maximum(np.abs(cross), 1e-12)))
    py, px = np.unravel_index(np.argmax(r), r.shape)
    def sub(v_minus, v0, v_plus):
        d = v_minus - 2 * v0 + v_plus
        return 0.0 if d == 0 else 0.5 * (v_minus - v_plus) / d
    h, w = r.shape
    dy = py + sub(r[(py - 1) % h, px], r[py, px], r[(py + 1) % h, px])
    dx = px + sub(r[py, (px - 1) % w], r[py, px], r[py, (px + 1) % w])
    dy = dy - h if dy > h / 2 else dy
    dx = dx - w if dx > w / 2 else dx
    dx, dy = _refine_translation(a, b, dx, dy)
    return float(dx), float(dy), float(r[py, px])


def _refine_translation(reference, moving, dx, dy, iterations=6):
    """Refine a whole-frame translation by Gauss-Newton on the image difference (Lucas-Kanade with one
    global displacement), starting from the phase-correlation estimate; the parabolic peak alone is biased
    by a few tenths of a pixel. Keeps the start value if the refinement wanders off."""
    start = (dx, dy)
    for _ in range(iterations):
        back, valid = translate(moving, -dx, -dy)          # moving shifted back onto the reference
        gx, gy = sobel(back)
        gx, gy = gx / 8.0, gy / 8.0
        r = (back - reference)[valid]
        gxv, gyv = gx[valid], gy[valid]
        m = np.array([[np.sum(gxv * gxv), np.sum(gxv * gyv)], [np.sum(gxv * gyv), np.sum(gyv * gyv)]])
        if valid.sum() < 64 or abs(np.linalg.det(m)) < 1e-12:
            break
        # back(x) = moving(x + d) ~ reference(x) + (d - d_true) . grad, so the residual solves for d - d_true
        step = np.linalg.solve(m, np.array([np.sum(gxv * r), np.sum(gyv * r)]))
        dx, dy = dx - step[0], dy - step[1]
        if abs(step[0]) < 1e-4 and abs(step[1]) < 1e-4:
            break
    if not (np.isfinite(dx) and np.isfinite(dy)) or abs(dx - start[0]) > 1.0 or abs(dy - start[1]) > 1.0:
        return start
    return dx, dy


def translate(image, dx, dy):
    """Shift content by (dx, dy) with bilinear interpolation; returns (shifted, valid mask). Pixels whose
    source lies outside the frame are marked invalid rather than filled."""
    image = np.asarray(image, dtype=np.float64)
    h, w = image.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float64)
    sx, sy = xs - dx, ys - dy
    valid = (sx >= 0) & (sx <= w - 1) & (sy >= 0) & (sy <= h - 1)
    x0 = np.clip(np.floor(sx).astype(int), 0, w - 1)
    y0 = np.clip(np.floor(sy).astype(int), 0, h - 1)
    x1, y1 = np.clip(x0 + 1, 0, w - 1), np.clip(y0 + 1, 0, h - 1)
    fx, fy = np.clip(sx - x0, 0, 1), np.clip(sy - y0, 0, 1)
    if image.ndim == 3:
        fx, fy = fx[..., None], fy[..., None]
    top = image[y0, x0] * (1 - fx) + image[y0, x1] * fx
    bottom = image[y1, x0] * (1 - fx) + image[y1, x1] * fx
    return top * (1 - fy) + bottom * fy, valid


# ---------------------------------------------------------------- tone curves and look operations
def tone_curve(x, name):
    """Per-channel display curves for non-negative linear input. 'aces-fit' is Narkowicz's fit of the ACES
    reference rendering; its author multiplies input by 0.6 (about -0.74 stops) to match the original curve.
    'hable' is Hable's filmic curve (A..F = 0.15, 0.50, 0.10, 0.20, 0.02, 0.30, white 11.2, input bias 2)."""
    x = np.maximum(np.asarray(x, dtype=np.float64), 0.0)
    if name == "none":
        return x
    if name == "clip":
        return np.minimum(x, 1.0)
    if name == "reinhard":
        return x / (1.0 + x)
    if name == "aces-fit":
        return np.clip((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0)
    if name == "hable":
        def f(v):
            a, b, c, d, e, g = 0.15, 0.50, 0.10, 0.20, 0.02, 0.30
            return ((v * (a * v + c * b) + d * e) / (v * (a * v + b) + d * g)) - e / g
        return np.clip(f(2.0 * x) / f(11.2), 0.0, 1.0)
    raise ValueError(f"unknown tone curve {name!r}; use none, clip, reinhard, aces-fit or hable")


TONE_CURVES = ("none", "clip", "reinhard", "aces-fit", "hable")

LOOK_DEFAULTS = {"wb_r": 1.0, "wb_g": 1.0, "wb_b": 1.0, "exposure": 0.0, "contrast": 1.0, "pivot": 0.18,
                 "saturation": 1.0, "cdl_slope": 1.0, "cdl_offset": 0.0, "cdl_power": 1.0, "cdl_saturation": 1.0,
                 "tone": "clip", "grain": 0.0, "grain_size": 0.0, "grain_seed": 0, "grain_colour": False}
LOOK_ORDER = ("white balance gains", "exposure", "contrast about pivot (luminance)", "Oklab chroma scale",
              "ASC CDL slope/offset/power then saturation", "tone curve per channel", "encode",
              "grain in code values", "clip to 0..1")


def split_look_params(params):
    """Separate parameters this module can apply to a frame from ones that must be rendered upstream."""
    known = {k: v for k, v in params.items() if k in LOOK_DEFAULTS}
    unknown = sorted(k for k in params if k not in LOOK_DEFAULTS)
    return known, unknown


def _triple(value, name):
    if isinstance(value, (list, tuple)):
        if len(value) != 3:
            raise ValueError(f"{name} needs one value or three (R, G, B)")
        return np.array([float(v) for v in value])
    return np.array([float(value)] * 3)


def asc_cdl(rgb, slope=1.0, offset=0.0, power=1.0, saturation=1.0):
    """ASC CDL v1.2: out = clamp(in * slope + offset)^power per channel, then saturation about Rec. 709 luma.
    Values are clamped to 0..1 before the power, as the CDL defines; apply it to the values it was graded on."""
    v = np.asarray(rgb, dtype=np.float64) * _triple(slope, "cdl_slope") + _triple(offset, "cdl_offset")
    v = np.clip(v, 0.0, 1.0) ** _triple(power, "cdl_power")
    luma = v @ LUMA
    return luma[..., None] + float(saturation) * (v - luma[..., None])


def make_grain(shape, amount, size=0.0, seed=0, colour=False):
    """Zero-mean Gaussian grain with standard deviation `amount`, blurred to `size` px sigma and renormalised
    so the blur changes grain size, not strength. The same seed gives the same field: a static grain."""
    rng = np.random.default_rng(int(seed))
    h, w = shape[:2]
    field = rng.standard_normal((h, w, 3) if colour else (h, w))
    if size > 0:
        field = gaussian_blur(field, size)
        std = field.std()
        field = field / std if std > 0 else field
    field = field * amount
    return field if colour else np.repeat(field[..., None], 3, axis=-1)


def apply_look(lin, params, encoding="srgb"):
    """Apply image-domain look parameters to linear RGB in LOOK_ORDER. Returns (code values 0..1, report).
    Exposure, contrast and white balance act on linear light; saturation on Oklab chroma, so lightness
    is held; the tone curve maps to display before encoding; grain is added to code values with a
    mid-tone response (strongest at mid grey, fading towards black and white)."""
    p = dict(LOOK_DEFAULTS)
    known, unknown = split_look_params(params)
    if unknown:
        raise ValueError(f"cannot apply {unknown} to a frame; render those upstream")
    p.update(known)
    out = np.asarray(lin, dtype=np.float64)[..., :3] * np.array([p["wb_r"], p["wb_g"], p["wb_b"]], dtype=float)
    out = out * 2.0 ** float(p["exposure"])
    if float(p["contrast"]) != 1.0:
        y = np.maximum(luminance(out), 1e-9)
        pivot = float(p["pivot"])
        out = out * ((pivot * (y / pivot) ** float(p["contrast"])) / y)[..., None]
    if float(p["saturation"]) != 1.0:
        lab = oklab_from_linear(np.maximum(out, 0.0))
        lab[..., 1:] *= float(p["saturation"])
        out = linear_from_oklab(lab)
    cdl = (p["cdl_slope"], p["cdl_offset"], p["cdl_power"], p["cdl_saturation"])
    if cdl != (1.0, 0.0, 1.0, 1.0):
        out = asc_cdl(out, *cdl)
    negative = float(np.mean(np.any(out < -1e-6, axis=-1)))
    over = float(np.mean(np.any(out > 1.0, axis=-1)))
    display = tone_curve(out, str(p["tone"]))
    codes = encode(display, encoding)
    if float(p["grain"]) > 0:
        y = np.clip(codes @ LUMA, 0.0, 1.0)
        codes = codes + make_grain(codes.shape, float(p["grain"]), float(p["grain_size"]), int(p["grain_seed"]),
                                   bool(p["grain_colour"])) * (4.0 * y * (1.0 - y))[..., None]
    clipped = float(np.mean(np.any(codes >= 0.998, axis=-1)))
    return np.clip(codes, 0.0, 1.0), {"applied": {k: known[k] for k in sorted(known)}, "order": list(LOOK_ORDER),
                                      "scene_values_above_1": round(over, 6), "negative_after_grade": round(negative, 6),
                                      "clipped_code_fraction": round(clipped, 6)}


# ---------------------------------------------------------------- frame measurements
def frame_metrics(lin, alpha=None, region=None, encoding="srgb"):
    """Look statistics of linear RGB (H, W, 3). Exposure is log2 of median luminance; contrast is the stop
    range between the 5th and 95th luminance percentiles; clipped and crushed fractions are judged on
    code values (>= 0.998, luminance <= 0.004); chroma and hue come from Oklab; detail is the standard
    deviation of luminance code values minus their Gaussian blur at sigma 1.5 px."""
    lin = np.asarray(lin, dtype=np.float64)[..., :3]
    if region is not None:
        x, y, w, h = region
        lin = lin[y:y + h, x:x + w]
        alpha = None if alpha is None else alpha[y:y + h, x:x + w]
    keep = np.ones(lin.shape[:2], bool) if alpha is None else np.asarray(alpha) > 0.5
    if keep.sum() < 4:
        raise ValueError("fewer than four opaque pixels to measure")
    lum = np.maximum(luminance(lin), 0.0)
    codes = np.clip(encode(np.clip(lin, 0, None), encoding), 0, None)
    lab = oklab_from_linear(np.maximum(lin, 0.0))
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    weight = chroma[keep]
    hue = None
    if weight.sum() > 1e-9:
        angle = np.arctan2(lab[..., 2], lab[..., 1])[keep]
        hue = round(float(np.degrees(np.arctan2((weight * np.sin(angle)).sum(), (weight * np.cos(angle)).sum())) % 360), 2)
    luma_codes = np.clip(codes @ LUMA, 0, 1)
    detail = luma_codes - gaussian_blur(luma_codes, 1.5)
    floor = 1e-4
    p5, p50, p95 = np.percentile(lum[keep], [5, 50, 95])
    return {
        "pixels": int(keep.sum()),
        "mean_luminance": round(float(lum[keep].mean()), 6),
        "median_luminance": round(float(p50), 6),
        "exposure_stops": round(math.log2(max(p50, floor)), 4),
        "contrast_stops": round(math.log2(max(p95, floor) / max(p5, floor)), 4),
        "p1_p99_luminance": [round(float(v), 6) for v in np.percentile(lum[keep], [1, 99])],
        "clipped_fraction": round(float(np.mean(np.any(codes >= 0.998, axis=-1)[keep])), 6),
        "crushed_fraction": round(float(np.mean((luma_codes <= 0.004)[keep])), 6),
        "mean_chroma": round(float(chroma[keep].mean()), 6),
        "hue_degrees": hue,
        "detail_rms": round(float(detail[keep].std()), 6),
    }


# ---------------------------------------------------------------- contact sheets
def contact_sheet(cells, columns, title=None, background=(28, 28, 28), text=(232, 232, 232),
                  zoom_region=None, zoom=4, pad=8):
    """cells: [(code values HxWx3 in 0..1, label text)] of one size; returns a Pillow RGB image.
    Each cell is shown at 1x with no resampling and, when zoom_region (x, y, w, h) is given, beside a
    nearest-neighbour enlargement of that crop, so pixels are seen rather than interpolated."""
    from PIL import Image, ImageDraw, ImageFont
    if not cells:
        raise ValueError("no cells to lay out")
    sizes = {c[0].shape[:2] for c in cells}
    if len(sizes) != 1:
        raise ValueError(f"cells differ in size {sorted(sizes)}; letterbox or render them at one size first")
    h, w = cells[0][0].shape[:2]
    font = ImageFont.load_default()
    line_h = 14
    lines = max(len(str(label).split("\n")) for _, label in cells)
    zw = zh = 0
    if zoom_region is not None:
        zx, zy, zw, zh = zoom_region
        zw, zh = zw * zoom, zh * zoom
    cell_w = w + (pad + zw if zoom_region is not None else 0)
    cell_h = max(h, zh) + lines * line_h + 4
    rows = math.ceil(len(cells) / columns)
    top = (line_h + pad) if title else 0
    sheet = Image.new("RGB", (pad + columns * (cell_w + pad), top + pad + rows * (cell_h + pad)), background)
    draw = ImageDraw.Draw(sheet)
    if title:
        draw.text((pad, pad // 2), str(title), fill=text, font=font)
    for i, (codes, label) in enumerate(cells):
        x0 = pad + (i % columns) * (cell_w + pad)
        y0 = top + pad + (i // columns) * (cell_h + pad)
        tile = Image.fromarray(np.round(np.clip(codes[..., :3], 0, 1) * 255).astype(np.uint8))
        sheet.paste(tile, (x0, y0))
        if zoom_region is not None:
            zx, zy, rw, rh = zoom_region
            crop = tile.crop((zx, zy, zx + rw, zy + rh)).resize((rw * zoom, rh * zoom), Image.NEAREST)
            sheet.paste(crop, (x0 + w + pad, y0))
            draw.rectangle((x0 + zx - 1, y0 + zy - 1, x0 + zx + rw, y0 + zy + rh), outline=(255, 64, 64))
        for j, line in enumerate(str(label).split("\n")):
            draw.text((x0, y0 + max(h, zh) + 2 + j * line_h), line, fill=text, font=font)
    return sheet


def letterbox(codes, width, height, fill=0.0):
    """Centre a frame on a width x height canvas without scaling it; refuses frames larger than the canvas."""
    h, w = codes.shape[:2]
    if w > width or h > height:
        raise ValueError(f"{w}x{h} does not fit a {width}x{height} cell")
    out = np.full((height, width, codes.shape[2]), float(fill))
    y, x = (height - h) // 2, (width - w) // 2
    out[y:y + h, x:x + w] = codes
    return out


# ---------------------------------------------------------------- edge profiles
def bilinear_sample(plane, x, y):
    """Sample a 2D plane at fractional coordinates, clamped to the frame."""
    h, w = plane.shape
    x = np.clip(x, 0, w - 1.001)
    y = np.clip(y, 0, h - 1.001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    return (plane[y0, x0] * (1 - fx) * (1 - fy) + plane[y0, x0 + 1] * fx * (1 - fy)
            + plane[y0 + 1, x0] * (1 - fx) * fy + plane[y0 + 1, x0 + 1] * fx * fy)


def strong_edges(plane, percentile=98.0, floor=0.02):
    """Pixels whose Sobel slope (per pixel, so /8) is in the top percentile and above an absolute floor."""
    grad = gradient_magnitude(plane) / 8.0
    return grad >= max(float(np.percentile(grad, percentile)), floor)


def edge_sites(levels, strong, limit=4000):
    """Positions and unit gradient directions of strong-edge pixels, thinned evenly to at most `limit`."""
    ys, xs = np.nonzero(strong)
    if len(ys) > limit:
        pick = np.linspace(0, len(ys) - 1, limit).astype(int)
        ys, xs = ys[pick], xs[pick]
    gx, gy = sobel(levels)
    norm = np.maximum(np.hypot(gx[ys, xs], gy[ys, xs]), 1e-9)
    return xs, ys, gx[ys, xs] / norm, gy[ys, xs] / norm


def profile_overshoot(levels, sites, reach=8):
    """Per site: how far the profile across the edge (sampled along the gradient, in the plane's units) goes
    above the brighter plateau's highest sample or below the darker plateau's lowest, and whether the site is
    an isolated step. Plateaus are the four samples 5 to 8 px either side. An isolated step has plateaus at
    least 8 units apart, each flat to within a quarter of that difference; anything else (a thin line, a
    corner, texture, a second edge close by) is clutter, where any 'overshoot' is scene content."""
    xs, ys, dx, dy = sites
    t = np.arange(-reach, reach + 1, dtype=float)
    prof = bilinear_sample(levels, xs[:, None] + dx[:, None] * t, ys[:, None] + dy[:, None] * t)
    near, far = prof[:, :4], prof[:, -4:]
    low, high = near.mean(axis=1), far.mean(axis=1)
    height = np.abs(high - low)
    spread = np.maximum(np.ptp(near, axis=1), np.ptp(far, axis=1))
    isolated = (height >= 8.0) & (spread <= 0.25 * height)
    bright = np.where(high >= low, far.max(axis=1), near.max(axis=1))
    dark = np.where(high >= low, near.min(axis=1), far.min(axis=1))
    amount = np.maximum(np.maximum(prof.max(axis=1) - bright, dark - prof.min(axis=1)), 0.0)
    return amount, isolated


def _overshoot_summary(values, floor, base):
    if values.size < 20:
        return {**base, "overshoot_share": None, "overshoot_median_levels": None, "overshoot_p95_levels": None,
                "note": "too few isolated steps to judge ringing; measure a region with clean silhouettes or lines"}
    return {**base, "overshoot_share": round(float(np.mean(values >= floor)), 4),
            "overshoot_median_levels": round(float(np.median(values)), 3),
            "overshoot_p95_levels": round(float(np.percentile(values, 95)), 3)}


def edge_overshoot(levels, strong, reach=8, limit=4000, noise=None):
    """Ringing candidates in one image (levels: 8-bit units by convention). Only isolated steps are measured,
    and overshoot counts when it reaches 2 levels or three times the image noise, whichever is larger, so
    noise and nearby scene detail are not read as ringing. Without a reference this cannot tell a filter lobe
    from a real rim or highlight next to an edge; use added_overshoot against an unfiltered or unsharpened
    version to confirm."""
    sites = edge_sites(levels, strong, limit)
    if noise is None:
        noise = noise_sigma(levels) or 0.0
    floor = max(2.0, 3.0 * float(noise))
    if len(sites[0]) == 0:
        return _overshoot_summary(np.zeros(0), floor, {"edge_samples": 0, "isolated_step_samples": 0,
                                                       "count_floor_levels": round(floor, 3)})
    amount, isolated = profile_overshoot(levels, sites, reach)
    base = {"edge_samples": int(amount.size), "isolated_step_samples": int(isolated.sum()),
            "count_floor_levels": round(floor, 3)}
    return _overshoot_summary(amount[isolated], floor, base)


def added_overshoot(reference_levels, test_levels, strong, reach=8, limit=4000):
    """Overshoot a process adds (same-size images): profiles at the reference's isolated strong-edge sites,
    with the reference's own overshoot at each site subtracted, so scene content cancels and what is left is
    the filter, sharpening or codec. Counts additions of 2 levels or more."""
    sites = edge_sites(reference_levels, strong, limit)
    base = {"edge_samples": int(len(sites[0]))}
    if len(sites[0]) == 0:
        return _overshoot_summary(np.zeros(0), 2.0, {**base, "isolated_step_samples": 0})
    ref_amount, isolated = profile_overshoot(reference_levels, sites, reach)
    test_amount, _ = profile_overshoot(test_levels, sites, reach)
    base["isolated_step_samples"] = int(isolated.sum())
    return _overshoot_summary((test_amount - ref_amount)[isolated], 2.0, base)


# ---------------------------------------------------------------- Y'CbCr for delivery proofs
# Adapted from the colour and light Skill's verified delivery code: the conversion is done here, in numpy,
# and ffmpeg is used only as a codec, because ffmpeg's filter negotiation can override a requested matrix.
KR_KB = {"bt709": (0.2126, 0.0722), "bt601": (0.299, 0.114), "bt2020nc": (0.2627, 0.0593)}


def _down_h(c):
    """Halve chroma horizontally at the left (co-sited) position: [1 2 1] / 4 around each even column."""
    padded = np.pad(c, ((0, 0), (1, 1)), mode="edge")
    return 0.25 * padded[:, 0:-2:2] + 0.5 * padded[:, 1:-1:2] + 0.25 * padded[:, 2::2]


def _up_h(c):
    out = np.empty((c.shape[0], c.shape[1] * 2))
    out[:, 0::2] = c
    out[:, 1::2] = (c + np.concatenate([c[:, 1:], c[:, -1:]], 1)) / 2
    return out


def _up_v(c):
    """Chroma rows sit between luma rows 2j and 2j+1."""
    previous, following = np.concatenate([c[:1], c[:-1]], 0), np.concatenate([c[1:], c[-1:]], 0)
    out = np.empty((c.shape[0] * 2, c.shape[1]))
    out[0::2], out[1::2] = 0.75 * c + 0.25 * previous, 0.75 * c + 0.25 * following
    return out


def rgb_to_planes(rgb, matrix="bt709", value_range="tv", subsampling=(2, 2), depth=8):
    """Encoded R'G'B' 0..1 -> quantised Y', Cb, Cr planes (limited 'tv' or full 'pc' range). Even sizes only."""
    kr, kb = KR_KB[matrix]
    y = kr * rgb[..., 0] + (1 - kr - kb) * rgb[..., 1] + kb * rgb[..., 2]
    cb, cr = (rgb[..., 2] - y) / (2 * (1 - kb)), (rgb[..., 0] - y) / (2 * (1 - kr))
    if subsampling[0] == 2:
        cb, cr = _down_h(cb), _down_h(cr)
    if subsampling[1] == 2:
        cb, cr = (cb[0::2] + cb[1::2]) / 2, (cr[0::2] + cr[1::2]) / 2
    top, scale = 2 ** depth - 1, 2 ** (depth - 8)
    if value_range == "tv":
        planes = [(16 + 219 * y) * scale, (128 + 224 * cb) * scale, (128 + 224 * cr) * scale]
    else:
        planes = [y * top, 2 ** (depth - 1) + top * cb, 2 ** (depth - 1) + top * cr]
    return [np.clip(np.round(p), 0, top).astype("<u2" if depth > 8 else np.uint8) for p in planes]


def planes_to_rgb(planes, matrix="bt709", value_range="tv", subsampling=(2, 2), depth=8):
    """Y', Cb, Cr planes -> encoded R'G'B' (unclipped), upsampling chroma bilinearly from its siting."""
    y, cb, cr = (p.astype(np.float64) for p in planes)
    top, scale = 2 ** depth - 1, 2 ** (depth - 8)
    if value_range == "tv":
        y, cb, cr = (y / scale - 16) / 219, (cb / scale - 128) / 224, (cr / scale - 128) / 224
    else:
        y, cb, cr = y / top, (cb - 2 ** (depth - 1)) / top, (cr - 2 ** (depth - 1)) / top
    if subsampling[1] == 2:
        cb, cr = _up_v(cb), _up_v(cr)
    if subsampling[0] == 2:
        cb, cr = _up_h(cb), _up_h(cr)
    kr, kb = KR_KB[matrix]
    r, b = y + 2 * (1 - kr) * cr, y + 2 * (1 - kb) * cb
    return np.stack([r, (y - kr * r - kb * b) / (1 - kr - kb), b], -1)


def find_ffmpeg(explicit=None):
    """An ffmpeg executable: the explicit path, one on PATH, or the imageio-ffmpeg build; None when absent."""
    import shutil
    if explicit:
        return explicit
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None
