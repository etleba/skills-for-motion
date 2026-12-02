#!/usr/bin/env python3
"""Numeric primitives shared by the Compositing and Encoding scripts. Import only; there is no command line.

Conventions used throughout:
- Arrays are float64, shape HxWxC, rows first. Pixel centres sit at integer coordinates (x right, y down).
- "linear" means values proportional to light; "srgb" means IEC 61966-2-1 code values. Decoding and
  encoding extend the curve as an odd function, so negative wide-gamut components and values above 1 pass
  through instead of being clipped.
- Associated (premultiplied) colour is RGB already multiplied by coverage; unassociated (straight) colour
  is RGB before that multiplication. Filters, resampling and the over operation run on associated colour.
"""
from __future__ import annotations

import importlib.util
import math

import numpy as np

LUMA_709 = np.array([0.2126, 0.7152, 0.0722])


def missing(*modules):
    """Names of the given modules that cannot be imported here."""
    return [m for m in modules if importlib.util.find_spec(m) is None]


def not_run(tool, modules, extra=None):
    report = {"tool": tool, "status": "NOT RUN", "reason": "missing module(s): " + ", ".join(modules)}
    if extra:
        report.update(extra)
    return report


# ---------------------------------------------------------------- transfer functions
def srgb_decode(code):
    code = np.asarray(code, dtype=np.float64)
    a = np.abs(code)
    out = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return np.sign(code) * out


def srgb_encode(linear):
    linear = np.asarray(linear, dtype=np.float64)
    a = np.abs(linear)
    out = np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)
    return np.sign(linear) * out


def to_linear(rgb, encoding):
    if encoding == "linear":
        return np.asarray(rgb, dtype=np.float64)
    if encoding == "srgb":
        return srgb_decode(rgb)
    raise ValueError(f"unknown encoding {encoding!r}; use srgb or linear")


def from_linear(rgb, encoding):
    if encoding == "linear":
        return np.asarray(rgb, dtype=np.float64)
    if encoding == "srgb":
        return srgb_encode(rgb)
    raise ValueError(f"unknown encoding {encoding!r}; use srgb or linear")


def luminance(rgb_linear):
    rgb = np.asarray(rgb_linear, dtype=np.float64)
    if rgb.shape[-1] == 1:
        return rgb[..., 0]
    return rgb[..., :3] @ LUMA_709


# ---------------------------------------------------------------- alpha
def split_alpha(array):
    """(colour HxWxC with C 1 or 3, alpha HxW or None)."""
    array = np.asarray(array, dtype=np.float64)
    if array.shape[-1] in (2, 4):
        return array[..., :-1], array[..., -1]
    return array, None


def join_alpha(colour, alpha):
    if alpha is None:
        return colour
    return np.concatenate([colour, alpha[..., None]], axis=-1)


def premultiply(colour, alpha):
    return colour * alpha[..., None]


def unpremultiply(colour, alpha, floor=1e-6):
    """Divide associated colour by coverage where coverage exceeds `floor`; elsewhere return 0.
    Pixels between 0 and a small floor carry little colour information and divide noise up hugely."""
    safe = np.where(alpha > floor, alpha, 1.0)
    return np.where((alpha > floor)[..., None], colour / safe[..., None], 0.0)


def to_grey(array):
    """2-D plane from an image: alpha if present and requested elsewhere; here the first colour channel or luma."""
    array = np.asarray(array, dtype=np.float64)
    if array.ndim == 2:
        return array
    colour, _ = split_alpha(array)
    return colour[..., 0] if colour.shape[-1] == 1 else colour @ LUMA_709


def mask_from(array, channel="auto"):
    """A 0..1 matte plane from an image: 'alpha', 'luma', 'red'... 'auto' takes alpha when present, else luma."""
    array = np.asarray(array, dtype=np.float64)
    if array.ndim == 2:
        return array
    colour, alpha = split_alpha(array)
    if channel == "alpha" or (channel == "auto" and alpha is not None):
        if alpha is None:
            raise ValueError("the image has no alpha channel")
        return alpha
    if channel in ("luma", "auto"):
        return colour[..., 0] if colour.shape[-1] == 1 else colour @ LUMA_709
    index = {"red": 0, "green": 1, "blue": 2}.get(channel)
    if index is None or index >= colour.shape[-1]:
        raise ValueError(f"cannot take channel {channel!r} from this image")
    return colour[..., index]


# ---------------------------------------------------------------- filters (scipy.ndimage)
def _spatial(sigma, ndim):
    return (sigma, sigma) + (0,) * (ndim - 2)


def gaussian(image, sigma, mode="nearest", truncate=4.0):
    """Gaussian blur over the two spatial axes only."""
    from scipy.ndimage import gaussian_filter
    image = np.asarray(image, dtype=np.float64)
    if sigma <= 0:
        return image.copy()
    return gaussian_filter(image, _spatial(sigma, image.ndim), mode=mode, truncate=truncate)


def box(image, radius, mode="nearest"):
    """Mean over a (2r+1) square window over the two spatial axes."""
    from scipy.ndimage import uniform_filter
    image = np.asarray(image, dtype=np.float64)
    if radius < 1:
        return image.copy()
    size = (2 * radius + 1, 2 * radius + 1) + (1,) * (image.ndim - 2)
    return uniform_filter(image, size=size, mode=mode)


def correlate2d(plane, kernel, mode="reflect"):
    from scipy.ndimage import correlate
    return correlate(np.asarray(plane, dtype=np.float64), np.asarray(kernel, dtype=np.float64), mode=mode)


# ---------------------------------------------------------------- pyramids (OpenCV-compatible)
_BINOMIAL = np.array([1.0, 4.0, 6.0, 4.0, 1.0]) / 16.0


def blur5(a):
    """5-tap binomial blur on both spatial axes, edges reflected without repeating the edge sample
    (OpenCV's BORDER_REFLECT_101), which is the filter pyrDown and pyrUp use."""
    out = np.asarray(a, dtype=np.float64)
    for axis in (0, 1):
        pad = [(0, 0)] * out.ndim
        pad[axis] = (2, 2)
        padded = np.pad(out, pad, mode="reflect")
        n = out.shape[axis]
        out = sum(_BINOMIAL[k] * np.take(padded, np.arange(k, k + n), axis=axis) for k in range(5))
    return out


def pyr_down(a):
    return blur5(a)[::2, ::2]


def pyr_up(a, shape):
    """Upsample to `shape` (rows, cols) by zero insertion and the same kernel scaled by 4."""
    up = np.zeros((2 * a.shape[0], 2 * a.shape[1]) + a.shape[2:])
    up[::2, ::2] = a
    return (blur5(up) * 4)[:shape[0], :shape[1]]


def gaussian_pyramid(a, levels):
    out = [np.asarray(a, dtype=np.float64)]
    for _ in range(levels):
        if min(out[-1].shape[:2]) < 2:
            break
        out.append(pyr_down(out[-1]))
    return out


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


# ---------------------------------------------------------------- filling unknown pixels
def _block_sum(a):
    """Sum 2x2 blocks, padding an odd edge with zeros."""
    h, w = a.shape[:2]
    a = np.pad(a, [(0, h % 2), (0, w % 2)] + [(0, 0)] * (a.ndim - 2))
    return a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]


def push_pull(colour, known):
    """Fill unknown pixels with colour averaged from known pixels at progressively coarser scales: each level
    sums colour and weight over 2x2 blocks (push); on the way back each unknown pixel takes the bilinearly
    expanded colour of the coarser level (pull). Known pixels never change. `known` may be a 0..1 weight."""
    weight = np.asarray(known, dtype=np.float64)
    levels = [(colour * weight[..., None], weight)]
    while min(levels[-1][1].shape) > 1:
        c, w = levels[-1]
        levels.append((_block_sum(c), _block_sum(w)))
    c, w = levels[-1]
    filled = np.where(w[..., None] > 0, c / np.maximum(w, 1e-12)[..., None], 0.0)
    for c, w in reversed(levels[:-1]):
        expanded = resize(filled, (w.shape[1], w.shape[0]), "bilinear")
        mine = np.where(w[..., None] > 0, c / np.maximum(w, 1e-12)[..., None], 0.0)
        filled = np.where(w[..., None] > 0, mine, expanded)
    return filled


def guided_colour(guide, src, radius, eps):
    """Guided filter with a colour guide (He, Sun and Tang 2013): in every (2r+1) window the output is an
    affine function of the guide's RGB, fitted to `src` by ridge regression with regulariser eps."""
    I = np.asarray(guide, dtype=np.float64)
    p = np.asarray(src, dtype=np.float64)
    if I.ndim == 2 or I.shape[-1] == 1:
        g = I if I.ndim == 2 else I[..., 0]
        mi, mp = box(g, radius), box(p, radius)
        a = (box(g * p, radius) - mi * mp) / (box(g * g, radius) - mi * mi + eps)
        b = mp - a * mi
        return box(a, radius) * g + box(b, radius)
    mean_i = box(I, radius)
    mean_p = box(p, radius)
    cov_ip = box(I * p[..., None], radius) - mean_i * mean_p[..., None]
    var = np.empty(I.shape[:2] + (3, 3))
    for r in range(3):
        for c in range(r, 3):
            v = box(I[..., r] * I[..., c], radius) - mean_i[..., r] * mean_i[..., c]
            var[..., r, c] = var[..., c, r] = v
    var += eps * np.eye(3)
    a = np.linalg.solve(var, cov_ip[..., None])[..., 0]
    b = mean_p - np.sum(a * mean_i, axis=-1)
    return np.sum(box(a, radius) * I, axis=-1) + box(b, radius)


# ---------------------------------------------------------------- resampling
PIL_FILTERS = {"nearest": 0, "box": 4, "bilinear": 2, "hamming": 5, "bicubic": 3, "lanczos": 1}


def resize(array, size, filter_name="lanczos"):
    """Resize every channel to (width, height) with Pillow's float path. Resize associated colour, not
    straight colour, when the image has alpha (the caller premultiplies)."""
    from PIL import Image
    if filter_name not in PIL_FILTERS:
        raise ValueError(f"filter must be one of {sorted(PIL_FILTERS)}")
    array = np.asarray(array, dtype=np.float64)
    planes = array[..., None] if array.ndim == 2 else array
    out = [np.asarray(Image.fromarray(planes[..., c].astype(np.float32)).resize(tuple(size), PIL_FILTERS[filter_name]),
                      dtype=np.float64) for c in range(planes.shape[-1])]
    stacked = np.stack(out, axis=-1)
    return stacked[..., 0] if array.ndim == 2 else stacked


def sample(image, xs, ys, order=1, boundary="transparent", fill=0.0):
    """Sample an HxWxC image at float pixel coordinates (pixel centres at integers) with scipy's spline
    interpolation: order 0 nearest, 1 bilinear, 3 cubic B-spline (prefiltered). Boundary: transparent (fill
    outside), edge (clamp), reflect or wrap. Returns xs.shape + (C,)."""
    from scipy.ndimage import map_coordinates
    image = np.asarray(image, dtype=np.float64)
    planes = image[..., None] if image.ndim == 2 else image
    mode = {"transparent": "constant", "edge": "nearest", "reflect": "mirror", "wrap": "grid-wrap"}.get(boundary)
    if mode is None:
        raise ValueError("boundary must be transparent, edge, reflect or wrap")
    coords = np.stack([np.asarray(ys, dtype=np.float64), np.asarray(xs, dtype=np.float64)])
    out = np.stack([map_coordinates(planes[..., c], coords, order=order, mode=mode, cval=fill,
                                    prefilter=order > 1) for c in range(planes.shape[-1])], axis=-1)
    return out[..., 0] if image.ndim == 2 else out


# ---------------------------------------------------------------- plane geometry
def _normaliser(points):
    """Hartley normalisation: move the centroid to the origin and scale the mean distance to sqrt(2)."""
    pts = np.asarray(points, dtype=np.float64)
    centre = pts.mean(axis=0)
    scale = np.sqrt(2.0) / max(float(np.mean(np.hypot(*(pts - centre).T))), 1e-12)
    return np.array([[scale, 0, -scale * centre[0]], [0, scale, -scale * centre[1]], [0, 0, 1.0]])


def homography_dlt(src, dst):
    """Least-squares homography (dst ~ H src) by the normalised direct linear transform; needs 4+ points."""
    src, dst = np.asarray(src, dtype=np.float64), np.asarray(dst, dtype=np.float64)
    if len(src) < 4 or len(src) != len(dst):
        raise ValueError("a homography needs at least four matching point pairs")
    ts, td = _normaliser(src), _normaliser(dst)
    s = (ts @ np.c_[src, np.ones(len(src))].T).T
    d = (td @ np.c_[dst, np.ones(len(dst))].T).T
    rows = []
    for (x, y, _), (u, v, _) in zip(s, d):
        rows.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        rows.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, _, vt = np.linalg.svd(np.asarray(rows))
    h = vt[-1].reshape(3, 3)
    h = np.linalg.inv(td) @ h @ ts
    return h / h[2, 2]


def affine_lsq(src, dst):
    """Least-squares affine map (6 parameters) as a 3x3 matrix; needs 3+ points."""
    src, dst = np.asarray(src, dtype=np.float64), np.asarray(dst, dtype=np.float64)
    if len(src) < 3 or len(src) != len(dst):
        raise ValueError("an affine map needs at least three matching point pairs")
    a = np.c_[src, np.ones(len(src))]
    params, *_ = np.linalg.lstsq(a, dst, rcond=None)
    return np.vstack([params.T, [0, 0, 1.0]])


def similarity_lsq(src, dst):
    """Least-squares rotation, uniform scale and translation (Umeyama 1991, reflection excluded); needs 2+ points."""
    src, dst = np.asarray(src, dtype=np.float64), np.asarray(dst, dtype=np.float64)
    if len(src) < 2 or len(src) != len(dst):
        raise ValueError("a similarity needs at least two matching point pairs")
    ms, md = src.mean(0), dst.mean(0)
    s0, d0 = src - ms, dst - md
    u, d, vt = np.linalg.svd(d0.T @ s0 / len(src))
    sign = np.diag([1.0, np.sign(np.linalg.det(u @ vt)) or 1.0])
    r = u @ sign @ vt
    scale = float(np.trace(np.diag(d) @ sign)) / max(float((s0 ** 2).sum() / len(src)), 1e-300)
    t = md - scale * r @ ms
    return np.array([[scale * r[0, 0], scale * r[0, 1], t[0]], [scale * r[1, 0], scale * r[1, 1], t[1]], [0, 0, 1.0]])


PLANE_MODELS = {"translation": 1, "similarity": 2, "affine": 3, "homography": 4}


def estimate_plane_map(src, dst, model):
    """Least-squares plane map of the named model as a 3x3 matrix (dst ~ M src)."""
    if model == "translation":
        d = (np.asarray(dst, dtype=np.float64) - np.asarray(src, dtype=np.float64)).mean(0)
        return np.array([[1, 0, d[0]], [0, 1, d[1]], [0, 0, 1.0]])
    if model == "similarity":
        return similarity_lsq(src, dst)
    if model == "affine":
        return affine_lsq(src, dst)
    if model == "homography":
        return homography_dlt(src, dst)
    raise ValueError("model must be translation, similarity, affine or homography")


def apply_h(h, points):
    pts = np.asarray(points, dtype=np.float64)
    q = (np.asarray(h) @ np.c_[pts, np.ones(len(pts))].T).T
    return q[:, :2] / q[:, 2:3]


def warp_matrix(image, h, out_size, order=1, boundary="transparent"):
    """Inverse-mapped warp: every output pixel centre (x, y) samples the input at H^-1 (x, y). `h` maps input
    to output pixel coordinates (pixel centres at integers); out_size is (width, height)."""
    w, hgt = out_size
    inv = np.linalg.inv(np.asarray(h, dtype=np.float64))
    yy, xx = np.mgrid[0:hgt, 0:w].astype(np.float64)
    den = inv[2, 0] * xx + inv[2, 1] * yy + inv[2, 2]
    sx = (inv[0, 0] * xx + inv[0, 1] * yy + inv[0, 2]) / den
    sy = (inv[1, 0] * xx + inv[1, 1] * yy + inv[1, 2]) / den
    return sample(image, sx, sy, order=order, boundary=boundary)


def refine_translation(ref, mov, dx, dy, iterations=12, tol=1e-3):
    """Gauss-Newton refinement of a translation (the Lucas-Kanade step for a pure shift). Shift `mov` back by the
    current estimate, linearise its difference from `ref` with the mean of both gradients, solve the 2x2 least
    squares system, and repeat until the update is below `tol` pixels. Both pictures are normalised to zero mean
    and unit spread over the interior first, so a gain or offset between them (brackets, flicker) does not bias
    the shift. Edge pixels within the shift plus three are left out. Returns (dx, dy, converged)."""
    ref = np.asarray(ref, dtype=np.float64)
    mov = np.asarray(mov, dtype=np.float64)
    h, w = ref.shape
    gy_r, gx_r = np.gradient(ref)
    for _ in range(int(iterations)):
        m = int(np.ceil(max(abs(dx), abs(dy)))) + 3
        if 2 * m >= min(h, w) - 8:
            return dx, dy, False
        inner = (slice(m, h - m), slice(m, w - m))
        back = shift_image(mov, -dx, -dy, order=3, boundary="edge")
        r_in, b_in = ref[inner], back[inner]
        rs, bs = max(float(r_in.std()), 1e-12), max(float(b_in.std()), 1e-12)
        gy_b, gx_b = np.gradient(back)
        gx = 0.5 * (gx_r[inner] / rs + gx_b[inner] / bs)
        gy = 0.5 * (gy_r[inner] / rs + gy_b[inner] / bs)
        e = (b_in - b_in.mean()) / bs - (r_in - r_in.mean()) / rs
        a = np.array([[np.sum(gx * gx), np.sum(gx * gy)], [np.sum(gx * gy), np.sum(gy * gy)]])
        if np.linalg.det(a) <= 1e-9 * max(np.trace(a) ** 2, 1e-30):
            return dx, dy, False                                  # no texture in one direction: cannot refine
        ex, ey = np.linalg.solve(a, [np.sum(gx * e), np.sum(gy * e)])
        dx, dy = dx - float(ex), dy - float(ey)
        if math.hypot(ex, ey) < tol:
            return dx, dy, True
    return dx, dy, False


def phase_correlate(ref, mov, window=True, upsample=20, refine=True):
    """Global translation of `mov` relative to `ref` by phase correlation: returns (dx, dy, peak) with
    mov(x) ~ ref(x - (dx, dy)). The integer peak of the correlation surface is refined by evaluating the
    inverse transform on a grid 1/upsample of a pixel fine around it (the matrix-multiply DFT of Guizar-Sicairos,
    Thurman and Fienup 2008), then, with `refine`, by Gauss-Newton on the pixel difference (kept only when it
    converges within half a pixel of the correlation estimate). A peak height near 1 means one clean
    translation; low peaks mean the frames differ by more than a shift."""
    ref = np.asarray(ref, dtype=np.float64)
    mov = np.asarray(mov, dtype=np.float64)
    h, w = ref.shape
    win = np.outer(np.hanning(h), np.hanning(w)) if window else 1.0
    a = np.fft.fft2((ref - ref.mean()) * win)
    b = np.fft.fft2((mov - mov.mean()) * win)
    product = b * np.conj(a)
    product /= np.maximum(np.abs(product), 1e-12)
    r = np.real(np.fft.ifft2(product))
    py, px = np.unravel_index(int(np.argmax(r)), r.shape)
    dy0 = py - h if py > h // 2 else py
    dx0 = px - w if px > w // 2 else px
    if upsample <= 1:
        return float(dx0), float(dy0), float(r.max())
    region = int(np.ceil(1.5 * upsample))
    steps = (np.arange(region) - region // 2) / float(upsample)
    ys, xs = dy0 + steps, dx0 + steps
    ey = np.exp(2j * np.pi * ys[:, None] * np.fft.fftfreq(h)[None, :])
    ex = np.exp(2j * np.pi * xs[:, None] * np.fft.fftfreq(w)[None, :])
    surface = np.real(ey @ product @ ex.T) / (h * w)
    iy, ix = np.unravel_index(int(np.argmax(surface)), surface.shape)
    dx, dy, peak = float(xs[ix]), float(ys[iy]), float(surface[iy, ix])
    if refine:
        rx, ry, ok = refine_translation(ref, mov, dx, dy)
        if ok and math.hypot(rx - dx, ry - dy) <= 0.5:
            dx, dy = rx, ry
    return dx, dy, peak


def shift_image(image, dx, dy, order=3, boundary="edge"):
    """Move an image by (dx, dy) pixels: out(x) = image(x - (dx, dy))."""
    image = np.asarray(image, dtype=np.float64)
    h, w = image.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    return sample(image, xx - dx, yy - dy, order=order, boundary=boundary)


# ---------------------------------------------------------------- review sheets
def over_background(array, colour_rgb_linear, encoding="srgb"):
    """Composite an RGBA code-value image (straight alpha) over a flat colour in linear light; return code values."""
    colour, alpha = split_alpha(array)
    if alpha is None:
        return np.asarray(colour)
    lin = to_linear(colour, encoding)
    out = lin * alpha[..., None] + np.asarray(colour_rgb_linear)[None, None, :lin.shape[-1]] * (1 - alpha[..., None])
    return from_linear(out, encoding)


def hstack_sheet(panels, gap=4, fill=0.5):
    """Lay equally tall panels side by side with a grey gap; grey panels are broadcast to RGB."""
    rgb = [np.repeat(p, 3, axis=-1) if p.ndim == 3 and p.shape[-1] == 1 else (p[..., None].repeat(3, -1) if p.ndim == 2 else p[..., :3])
           for p in panels]
    height = max(p.shape[0] for p in rgb)
    parts = []
    for i, p in enumerate(rgb):
        if p.shape[0] < height:
            p = np.concatenate([p, np.full((height - p.shape[0],) + p.shape[1:], fill)], axis=0)
        parts.append(p)
        if i < len(rgb) - 1:
            parts.append(np.full((height, gap, 3), fill))
    return np.concatenate(parts, axis=1)


def checkerboard(height, width, cell=8, a=0.35, b=0.65):
    yy, xx = np.mgrid[0:height, 0:width]
    return np.where(((yy // cell) + (xx // cell)) % 2 == 0, a, b)[..., None].repeat(3, -1)


def sigma_mad(plane):
    """Donoho's noise estimator: median |finest diagonal Haar detail| / 0.6745, robust to edges and texture."""
    plane = np.asarray(plane, dtype=np.float64)
    h, w = plane.shape[0] // 2 * 2, plane.shape[1] // 2 * 2
    p = plane[:h, :w]
    hh = (p[0::2, 0::2] - p[0::2, 1::2] - p[1::2, 0::2] + p[1::2, 1::2]) / 2.0
    return float(np.median(np.abs(hh)) / 0.6745)


def psnr(a, b, peak=1.0):
    mse = float(np.mean((np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64)) ** 2))
    return math.inf if mse == 0 else 10 * math.log10(peak * peak / mse)


if __name__ == "__main__":
    print(__doc__)
