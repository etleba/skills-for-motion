#!/usr/bin/env python3
"""Numeric operations shared by the frame-by-frame scripts. Import only; there is no command line.

- sRGB transfer, relative luminance (linear Rec. 709 weights) and code-value grey (0.299/0.587/0.114).
- Translation between two frames by phase correlation, refined below a pixel by evaluating the inverse
  DFT of the normalised cross-power spectrum on a fine grid around the peak (Guizar-Sicairos 2008).
- Similarity transforms fitted to point pairs, and frame warps through scipy's spline resampling.
- Porter-Duff over on associated (premultiplied) colour, a multiply blend for ink and paint on paper.
- Binary mask morphology, holes, connected regions and Canny edges (Sobel, four-sector non-maximum
  suppression with OpenCV's tie rules, 8-connected hysteresis).
"""
from __future__ import annotations

import math

import numpy as np

LUMA_709 = np.array([0.2126, 0.7152, 0.0722])
LUMA_601 = np.array([0.299, 0.587, 0.114])


# ---------------------------------------------------------------- colour
def srgb_decode(v):
    v = np.asarray(v, dtype=np.float64)
    return np.where(v <= 0.04045, v / 12.92, ((np.clip(v, 0, None) + 0.055) / 1.055) ** 2.4)


def srgb_encode(v):
    v = np.asarray(v, dtype=np.float64)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.clip(v, 0, None) ** (1 / 2.4) - 0.055)


def split_alpha(array):
    """(colour HxWx1|3, alpha HxW or None) from a 1-4 channel array."""
    if array.shape[-1] in (2, 4):
        return array[..., :-1], array[..., -1]
    return array, None


def rgb_of(array):
    colour, alpha = split_alpha(array)
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, axis=-1)
    return colour[..., :3], alpha


def grey(array):
    """Code-value grey 0..1 (the weighting OpenCV uses for edges and alignment)."""
    colour, _ = split_alpha(array)
    if colour.shape[-1] == 1:
        return colour[..., 0]
    return colour[..., :3] @ LUMA_601


def luminance(array, encoding="srgb"):
    """Relative luminance of the colour channels; code values are decoded first unless encoding is linear."""
    colour, _ = rgb_of(array)
    lin = srgb_decode(np.clip(colour, 0, 1)) if encoding == "srgb" else np.clip(colour, 0, None)
    return lin @ LUMA_709


def ramp(value, inner, outer):
    """0 at or below inner, 1 at or above outer, smoothstep between."""
    if outer <= inner:
        raise ValueError("outer must exceed inner")
    t = np.clip((value - inner) / (outer - inner), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- compositing
def premultiply(colour, alpha):
    return colour * alpha[..., None]


def unpremultiply(colour, alpha):
    safe = np.where(alpha > 1e-8, alpha, 1.0)[..., None]
    return np.where(alpha[..., None] > 1e-8, colour / safe, 0.0)


def over(fg, fa, bg, ba):
    """Porter-Duff over on associated colour: returns (colour, alpha)."""
    return fg + bg * (1 - fa[..., None]), fa + ba * (1 - fa)


def place(layer, alpha, canvas_shape, offset):
    """A layer on a canvas of (h, w) at a whole-pixel offset (x, y); uncovered canvas is transparent."""
    h, w = canvas_shape
    out_c, out_a = np.zeros((h, w, layer.shape[-1])), np.zeros((h, w))
    ox, oy = int(offset[0]), int(offset[1])
    sy, sx, dy, dx = max(0, -oy), max(0, -ox), max(0, oy), max(0, ox)
    hh, ww = min(layer.shape[0] - sy, h - dy), min(layer.shape[1] - sx, w - dx)
    if hh > 0 and ww > 0:
        out_c[dy:dy + hh, dx:dx + ww] = layer[sy:sy + hh, sx:sx + ww]
        out_a[dy:dy + hh, dx:dx + ww] = alpha[sy:sy + hh, sx:sx + ww]
    return out_c, out_a


def shift_layer(colour, alpha, canvas_shape, offset, order=3):
    """Place a layer at a possibly fractional offset (x, y): whole pixels are exact, fractions resample the
    associated colour and alpha together so edges keep their colour."""
    ox, oy = float(offset[0]), float(offset[1])
    if ox.is_integer() and oy.is_integer():
        return place(colour, alpha, canvas_shape, (ox, oy))
    from scipy.ndimage import shift as nd_shift
    big_c, big_a = place(colour, alpha, canvas_shape, (math.floor(ox), math.floor(oy)))
    fx, fy = ox - math.floor(ox), oy - math.floor(oy)
    assoc = premultiply(big_c, big_a)
    out_a = np.clip(nd_shift(big_a, (fy, fx), order=order, mode="constant"), 0, 1)
    out_c = np.stack([nd_shift(assoc[..., c], (fy, fx), order=order, mode="constant")
                      for c in range(assoc.shape[-1])], -1)
    return unpremultiply(np.clip(out_c, 0, None), out_a), out_a


# ---------------------------------------------------------------- registration
def hann2(shape):
    return np.outer(np.hanning(shape[0]), np.hanning(shape[1]))


def _upsampled_peak(cps, coarse, factor):
    """Evaluate the inverse DFT of cps on a grid of step 1/factor within 1.5 px of the coarse peak."""
    h, w = cps.shape
    half = int(math.ceil(1.5 * factor))
    offsets = np.arange(-half, half + 1) / factor
    ys, xs = coarse[0] + offsets, coarse[1] + offsets
    ky, kx = np.fft.fftfreq(h) * h, np.fft.fftfreq(w) * w
    ey = np.exp(2j * np.pi * np.outer(ys, ky) / h)
    ex = np.exp(2j * np.pi * np.outer(kx, xs) / w)
    surface = np.real(ey @ cps @ ex)
    iy, ix = np.unravel_index(int(np.argmax(surface)), surface.shape)
    return float(ys[iy]), float(xs[ix]), float(surface[iy, ix] / (h * w))


def phase_shift(reference, moving, window=True, upsample=20):
    """Translation (dx, dy) in pixels of `moving` relative to `reference`: content at (x, y) in the reference
    appears at (x + dx, y + dy) in the moving frame. Returns (dx, dy, peak) where peak (0..1) is the height of
    the normalised correlation peak: near 1 for a clean shift of the same picture, low when the region changed
    or holds too little texture to measure."""
    a = np.asarray(reference, dtype=np.float64)
    b = np.asarray(moving, dtype=np.float64)
    if a.shape != b.shape or a.ndim != 2:
        raise ValueError("phase correlation needs two grey planes of the same size")
    a = a - a.mean()
    b = b - b.mean()
    if window:
        win = hann2(a.shape)
        a, b = a * win, b * win
    fa, fb = np.fft.fft2(a), np.fft.fft2(b)
    cross = np.conj(fa) * fb
    magnitude = np.abs(cross)
    cps = np.where(magnitude > 1e-12 * max(float(magnitude.max()), 1e-300), cross / np.maximum(magnitude, 1e-300), 0)
    corr = np.real(np.fft.ifft2(cps))
    py, px = np.unravel_index(int(np.argmax(corr)), corr.shape)
    h, w = corr.shape
    py = py - h if py > h // 2 else py
    px = px - w if px > w // 2 else px
    if upsample and upsample > 1:
        dy, dx, peak = _upsampled_peak(cps, (py, px), int(upsample))
    else:
        dy, dx, peak = float(py), float(px), float(corr.max())
    return dx, dy, peak


def register_region(reference, moving, region, upsample=20, iterations=30):
    """Translation (dx, dy) of a region from the reference frame to the moving frame, and a match score.

    A coarse estimate from windowed phase correlation (robust to large shifts) is refined by Gauss-Newton
    (Lucas-Kanade) on the whole moving frame, sampled with cubic splines inside the region. Each sample of the
    region is normalised to zero mean and unit spread first, so an exposure change between frames does not
    bias the shift. Windowed phase correlation alone is pulled towards zero by about a tenth of a pixel on
    real content; the refinement removes that. The score is the normalised cross-correlation after alignment:
    1 for the same picture, falling when something crossed the region or its light changed locally."""
    from scipy.ndimage import map_coordinates
    x, y, w, h = region
    a = np.asarray(reference, float)[y:y + h, x:x + w]
    full_b = np.asarray(moving, float)
    tx, ty, _ = phase_shift(a, full_b[y:y + h, x:x + w], window=True, upsample=upsample)
    an = (a - a.mean()) / (a.std() + 1e-12)
    yy, xx = np.mgrid[y:y + h, x:x + w].astype(float)
    inner = (slice(2, -2), slice(2, -2)) if min(w, h) > 8 else (slice(None), slice(None))
    for _ in range(iterations):
        bs = map_coordinates(full_b, [yy + ty, xx + tx], order=3, mode="nearest")
        sd = bs.std() + 1e-12
        gy, gx = np.gradient(bs)
        r = ((bs - bs.mean()) / sd - an)[inner]
        gx, gy = (gx / sd)[inner], (gy / sd)[inner]
        hess = np.array([[np.sum(gx * gx), np.sum(gx * gy)], [np.sum(gx * gy), np.sum(gy * gy)]])
        if abs(np.linalg.det(hess)) < 1e-9:
            break
        step = np.linalg.solve(hess, -np.array([np.sum(gx * r), np.sum(gy * r)]))
        if np.abs(step).max() > 2:
            break
        tx, ty = tx + float(step[0]), ty + float(step[1])
        if np.abs(step).max() < 1e-4:
            break
    bs = map_coordinates(full_b, [yy + ty, xx + tx], order=3, mode="nearest")
    score = float(np.mean(an * (bs - bs.mean()) / (bs.std() + 1e-12)))
    return tx, ty, score


def fit_similarity(src, dst, allow_scale=True):
    """Least-squares similarity (rotation, uniform scale, translation) taking src points (N x 2, x y) to dst.
    Returns a 2x3 matrix M with dst ~ M @ [x, y, 1], plus rotation in degrees and scale."""
    src, dst = np.asarray(src, float), np.asarray(dst, float)
    if src.shape != dst.shape or src.ndim != 2 or src.shape[1] != 2 or len(src) < 1:
        raise ValueError("similarity fit needs matching N x 2 point lists")
    if len(src) == 1:
        t = dst[0] - src[0]
        return np.array([[1, 0, t[0]], [0, 1, t[1]]], float), 0.0, 1.0
    ms, md = src.mean(0), dst.mean(0)
    s, d = src - ms, dst - md
    a = float((s * d).sum())
    b = float((s[:, 0] * d[:, 1] - s[:, 1] * d[:, 0]).sum())
    norm = float((s * s).sum())
    angle = math.atan2(b, a)
    scale = math.hypot(a, b) / norm if (allow_scale and norm > 0) else 1.0
    r = scale * np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
    t = md - r @ ms
    return np.hstack([r, t[:, None]]), math.degrees(angle), scale


def warp_frame(array, matrix, order=3, fill="edge"):
    """Resample a frame so output pixel p takes the input at M @ [x, y, 1] (M is 2x3, x right, y down).
    fill: 'edge' repeats border pixels, 'black' fills 0, 'transparent' fills 0 and adds or keeps alpha."""
    from scipy.ndimage import affine_transform
    m = np.asarray(matrix, float)
    # affine_transform works in (row, col): input[r, c] = matrix @ [r_out, c_out] + offset.
    rc = np.array([[m[1, 1], m[1, 0]], [m[0, 1], m[0, 0]]])
    offset = np.array([m[1, 2], m[0, 2]])
    data = np.asarray(array, float)
    if fill == "transparent" and data.shape[-1] in (1, 3):
        data = np.concatenate([data, np.ones(data.shape[:2] + (1,))], -1)
    mode = "nearest" if fill == "edge" else "constant"
    if data.shape[-1] in (2, 4) and fill == "transparent":
        colour, alpha = data[..., :-1], data[..., -1]
        assoc = premultiply(colour, alpha)
        out_a = affine_transform(alpha, rc, offset, order=order, mode=mode, cval=0.0)
        out_c = np.stack([affine_transform(assoc[..., c], rc, offset, order=order, mode=mode, cval=0.0)
                          for c in range(assoc.shape[-1])], -1)
        out_a = np.clip(out_a, 0, 1)
        return np.concatenate([np.clip(unpremultiply(out_c, out_a), 0, 1), out_a[..., None]], -1)
    out = np.stack([affine_transform(data[..., c], rc, offset, order=order, mode=mode, cval=0.0)
                    for c in range(data.shape[-1])], -1)
    return np.clip(out, 0, 1)


def blob_centroid(plane, polarity="dark", threshold=None):
    """Intensity-weighted centroid (x, y) of the largest dark or bright blob in a grey plane. The threshold
    defaults to midway between the 5th and 95th percentiles. Returns (x, y, area) or None when nothing stands out."""
    from scipy.ndimage import label
    p = np.asarray(plane, float)
    lo, hi = np.percentile(p, [5, 95])
    if hi - lo < 0.05:
        return None
    t = (lo + hi) / 2 if threshold is None else threshold
    mask = p < t if polarity == "dark" else p > t
    lab, n = label(mask)
    if n == 0:
        return None
    sizes = np.bincount(lab.ravel())[1:]
    keep = lab == (int(np.argmax(sizes)) + 1)
    weight = (t - p) if polarity == "dark" else (p - t)
    weight = np.where(keep, np.clip(weight, 0, None), 0)
    total = float(weight.sum())
    if total <= 0:
        return None
    ys, xs = np.mgrid[0:p.shape[0], 0:p.shape[1]]
    return float((xs * weight).sum() / total), float((ys * weight).sum() / total), int(keep.sum())


def sharpness(plane):
    """Variance of the 3x3 Laplacian of a grey plane in 8-bit units: falls when focus or detail is lost."""
    from scipy.ndimage import laplace
    return float(np.var(laplace(np.asarray(plane, float) * 255.0, mode="reflect")))


# ---------------------------------------------------------------- masks and regions
def element(shape, radius):
    r = int(radius)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    if shape == "disc":
        return xx * xx + yy * yy <= r * r + r
    if shape == "square":
        return np.ones((2 * r + 1, 2 * r + 1), bool)
    if shape == "cross":
        return (xx == 0) | (yy == 0)
    raise ValueError("element must be disc, square or cross")


def structure(connectivity):
    if connectivity == 4:
        return np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
    if connectivity == 8:
        return np.ones((3, 3), bool)
    raise ValueError("connectivity must be 4 or 8")


def morph(mask, op, se):
    """Binary erode, dilate, open or close. Outside the frame counts as background for dilation and as
    foreground for erosion, so shapes touching the edge are not eaten from outside."""
    import scipy.ndimage as nd

    def ero(a):
        return nd.binary_erosion(a, structure=se, border_value=1)

    def dil(a):
        return nd.binary_dilation(a, structure=se, border_value=0)

    if op == "erode":
        return ero(mask)
    if op == "dilate":
        return dil(mask)
    if op == "open":
        return dil(ero(mask))
    if op == "close":
        return ero(dil(mask))
    raise ValueError("op must be erode, dilate, open or close")


def holes(mask, fg_connectivity=8):
    """Label image and ids of background regions not connected to the frame edge (dual connectivity)."""
    import scipy.ndimage as nd
    lab, n = nd.label(~mask, structure(4 if fg_connectivity == 8 else 8))
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist())
    return lab, [i for i in range(1, n + 1) if i not in edge]


def remove_small(mask, min_area, connectivity=8):
    """Drop connected regions smaller than min_area pixels; returns (kept mask, regions removed, pixels removed)."""
    import scipy.ndimage as nd
    lab, n = nd.label(mask, structure(connectivity))
    if n == 0:
        return mask.copy(), 0, 0
    sizes = np.bincount(lab.ravel())
    small = sizes < min_area
    small[0] = False
    removed = small[lab]
    return mask & ~removed, int(small.sum()), int(removed.sum())


# ---------------------------------------------------------------- edges
SOBEL_X = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float64)
TAN_22_5 = 13573 / 32768          # tan(22.5 degrees) in the 15-bit fixed point OpenCV's Canny uses


def sobel(plane, mode="mirror"):
    """3x3 Sobel (x right, y down). 'mirror' reflects without repeating the edge sample (OpenCV's default
    border); 'nearest' repeats it (the border OpenCV's Canny uses)."""
    from scipy.ndimage import correlate
    return correlate(plane, SOBEL_X, mode=mode), correlate(plane, SOBEL_X.T, mode=mode)


def _non_max(mag, dx, dy):
    h, w = mag.shape
    p = np.pad(mag, 1)
    c = p[1:-1, 1:-1]
    ax, ay = np.abs(dx), np.abs(dy)
    horizontal = ay < ax * TAN_22_5
    vertical = ay > ax * (TAN_22_5 + 2)
    diagonal = ~horizontal & ~vertical
    same_sign = (dx * dy) >= 0
    keep = np.zeros((h, w), bool)
    keep |= horizontal & (c > p[1:-1, :-2]) & (c >= p[1:-1, 2:])
    keep |= vertical & (c > p[:-2, 1:-1]) & (c >= p[2:, 1:-1])
    keep |= diagonal & same_sign & (c > p[:-2, :-2]) & (c > p[2:, 2:])
    keep |= diagonal & ~same_sign & (c > p[:-2, 2:]) & (c > p[2:, :-2])
    return keep


def _hysteresis(candidates, strong):
    from scipy.ndimage import label
    lab, n = label(candidates, structure=np.ones((3, 3), bool))
    if n == 0:
        return np.zeros_like(candidates)
    keep = np.zeros(n + 1, bool)
    keep[np.unique(lab[strong & candidates])] = True
    keep[0] = False
    return keep[lab]


def canny(plane255, low, high, sigma=1.0, previous=None):
    """Canny edges on a grey plane in 8-bit units with L1 gradient magnitude, thresholds as OpenCV uses them.
    `previous` (an edge mask) keeps last frame's edges on above the low threshold so edges do not blink."""
    from scipy.ndimage import gaussian_filter
    if low > high:
        low, high = high, low
    g = gaussian_filter(plane255, sigma, mode="reflect") if sigma > 0 else plane255
    dx, dy = sobel(g, mode="nearest")
    mag = np.abs(dx) + np.abs(dy)
    candidates = _non_max(mag, dx, dy) & (mag > low)
    strong = candidates & (mag > high)
    if previous is not None:
        strong = strong | (candidates & previous)
    return _hysteresis(candidates, strong), mag


def edge_flicker(previous, current):
    """Share of edge pixels with no edge within one pixel in the other frame (appearing plus vanishing)."""
    from scipy.ndimage import binary_dilation
    near_prev = binary_dilation(previous, structure=np.ones((3, 3), bool))
    near_cur = binary_dilation(current, structure=np.ones((3, 3), bool))
    total = max(int(previous.sum() + current.sum()), 1)
    return (int((current & ~near_prev).sum()) + int((previous & ~near_cur).sum())) / total
