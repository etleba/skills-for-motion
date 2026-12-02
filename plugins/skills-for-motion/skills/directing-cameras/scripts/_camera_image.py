"""Import-only image operations for the Directing Cameras scripts. Never run directly.

Images are held as float32 arrays (rows, columns, 4) in premultiplied linear light. 8-bit PNG or JPEG
input is decoded from sRGB; output is encoded back to sRGB and written as 8-bit RGBA PNG.
Continuous image coordinates put the top-left corner of the top-left pixel at (0, 0), so pixel
(column i, row j) has its centre at (i + 0.5, j + 0.5).
"""
from __future__ import annotations

import io
import math
from pathlib import Path

import numpy as np

from _camera_core import write_bytes

try:
    from PIL import Image, ImageDraw
except ImportError:  # reported by the scripts that need it
    Image = None
    ImageDraw = None


def require_pillow():
    if Image is None:
        raise ValueError("Pillow is required for image input and output; install Pillow")


def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float32), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055).astype(np.float32)


def load_rgba(path):
    """Decode an image file to premultiplied linear RGBA float32."""
    require_pillow()
    with Image.open(path) as im:
        im = im.convert("RGBA")
        arr = np.asarray(im, dtype=np.float32) / 255.0
    rgb = srgb_to_linear(arr[..., :3])
    a = arr[..., 3:4]
    return np.concatenate([rgb * a, a], axis=-1).astype(np.float32)


def solid_rgba(width, height, rgb, alpha=1.0):
    lin = srgb_to_linear(np.asarray(rgb, dtype=np.float32))
    out = np.zeros((height, width, 4), dtype=np.float32)
    out[..., :3] = lin * alpha
    out[..., 3] = alpha
    return out


def encode_png(premult):
    """Premultiplied linear RGBA float -> sRGB 8-bit RGBA PNG bytes."""
    require_pillow()
    a = np.clip(premult[..., 3:4], 0.0, 1.0)
    rgb = np.where(a > 1e-6, premult[..., :3] / np.maximum(a, 1e-6), 0.0)
    out = np.concatenate([linear_to_srgb(rgb), a], axis=-1)
    out8 = np.round(out * 255.0).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(out8).save(buf, format="PNG")
    return buf.getvalue()


def save_rgba(premult, output, sources=(), force=False):
    data = encode_png(premult)
    path = write_bytes(data, output, sources, force)
    with Image.open(path) as check:
        if check.size != (premult.shape[1], premult.shape[0]):
            raise ValueError(f"decoded size {check.size} differs from the written array for {path}")
    return path


def save_gray(values01, output, sources=(), force=False, bits=8):
    require_pillow()
    v = np.clip(np.asarray(values01, dtype=np.float64), 0.0, 1.0)
    buf = io.BytesIO()
    if bits == 16:
        Image.fromarray(np.round(v * 65535).astype(np.uint16)).save(buf, format="PNG")
    else:
        Image.fromarray(np.round(v * 255).astype(np.uint8)).save(buf, format="PNG")
    path = write_bytes(buf.getvalue(), output, sources, force)
    with Image.open(path) as check:
        if check.size != (v.shape[1], v.shape[0]):
            raise ValueError(f"decoded size {check.size} differs from the written array for {path}")
    return path


def load_gray(path):
    """Grayscale image -> float64 in [0, 1], keeping 16-bit precision when present."""
    require_pillow()
    with Image.open(path) as im:
        if im.mode in ("I;16", "I;16B", "I;16L", "I"):
            arr = np.asarray(im, dtype=np.float64)
            peak = 65535.0 if im.mode != "I" or arr.max() > 255 else 255.0
            return arr / peak
        return np.asarray(im.convert("L"), dtype=np.float64) / 255.0


def load_depth(path, near=None, far=None, encoding="linear-near-black"):
    """Depth map -> distance along the viewing axis.

    `.npy` holds distances directly. Grayscale images are mapped with `near`/`far`:
    `linear-near-black` (0 is near), `linear-near-white` (1 is near) or `inverse` (1 is near,
    linear in 1/depth, the usual output of monocular depth estimators).
    """
    p = Path(path)
    if p.suffix.lower() == ".npy":
        d = np.load(p, allow_pickle=False).astype(np.float64)
        if d.ndim != 2:
            raise ValueError("depth .npy must be a 2D array")
    else:
        if near is None or far is None:
            raise ValueError("an image depth map needs depth_near and depth_far")
        if not 0 < near < far:
            raise ValueError("require 0 < depth_near < depth_far")
        g = load_gray(p)
        if encoding == "linear-near-black":
            d = near + g * (far - near)
        elif encoding == "linear-near-white":
            d = far - g * (far - near)
        elif encoding == "inverse":
            d = 1.0 / (1.0 / far + g * (1.0 / near - 1.0 / far))
        else:
            raise ValueError("depth encoding must be linear-near-black, linear-near-white or inverse")
    if not np.all(np.isfinite(d)) or d.min() <= 0:
        raise ValueError("depth values must be finite and positive")
    return d


def sample_bilinear(img, x, y):
    """Sample img (H, W, C) at continuous coordinates; outside the image is transparent zero.

    The image is padded with a one-pixel zero border and every coordinate is clamped into the padded
    range, so texels outside the image read as zero without per-corner masks.
    """
    h, w, c = img.shape
    fx = np.asarray(x, dtype=np.float64) - 0.5
    fy = np.asarray(y, dtype=np.float64) - 0.5
    fx = np.clip(fx, -2.0, w + 1.0)
    fy = np.clip(fy, -2.0, h + 1.0)
    x0 = np.floor(fx).astype(np.int64)
    y0 = np.floor(fy).astype(np.int64)
    tx = (fx - x0).astype(np.float32)[..., None]
    ty = (fy - y0).astype(np.float32)[..., None]
    pad = np.zeros((h + 2, w + 2, c), dtype=np.float32)
    pad[1:-1, 1:-1] = img
    flat = pad.reshape(-1, c)
    ix0 = np.clip(x0 + 1, 0, w + 1); ix1 = np.clip(x0 + 2, 0, w + 1)
    iy0 = np.clip(y0 + 1, 0, h + 1) * (w + 2); iy1 = np.clip(y0 + 2, 0, h + 1) * (w + 2)
    top = flat[iy0 + ix0] * (1 - tx) + flat[iy0 + ix1] * tx
    bottom = flat[iy1 + ix0] * (1 - tx) + flat[iy1 + ix1] * tx
    return (top * (1 - ty) + bottom * ty).astype(np.float32)


def warp_homography(src, h_dst_from_src, out_w, out_h, region=None):
    """Inverse-map warp: each output pixel centre is mapped back through H^-1 and sampled bilinearly.

    Output pixels whose back-projection has a non-positive homogeneous scale (the far side of the
    camera for a plane-to-image homography with depth as its third row) are left transparent.
    `region` (x0, y0, x1, y1) limits the work to part of the output; the rest stays zero.
    Returns (image, source coordinates, homogeneous scale).
    """
    hinv = np.linalg.inv(np.asarray(h_dst_from_src, dtype=np.float64))
    x0, y0, x1, y1 = region if region else (0, 0, out_w, out_h)
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    x1, y1 = min(out_w, int(math.ceil(x1))), min(out_h, int(math.ceil(y1)))
    out = np.zeros((out_h, out_w, src.shape[2]), dtype=np.float32)
    coords = np.full((out_h, out_w, 2), -1e9)
    scale = np.zeros((out_h, out_w))
    if x1 <= x0 or y1 <= y0:
        return out, coords, scale
    us = (np.arange(x0, x1) + 0.5)[None, :]
    vs = (np.arange(y0, y1) + 0.5)[:, None]
    wz = hinv[2, 0] * us + hinv[2, 1] * vs + hinv[2, 2]
    valid = wz > 1e-12
    inv = np.where(valid, 1.0 / np.where(valid, wz, 1.0), 0.0)
    sx = np.where(valid, (hinv[0, 0] * us + hinv[0, 1] * vs + hinv[0, 2]) * inv, -1e9)
    sy = np.where(valid, (hinv[1, 0] * us + hinv[1, 1] * vs + hinv[1, 2]) * inv, -1e9)
    out[y0:y1, x0:x1] = sample_bilinear(src, sx, sy)
    coords[y0:y1, x0:x1] = np.stack([sx, sy], axis=-1)
    scale[y0:y1, x0:x1] = wz
    return out, coords, scale


def over(top, bottom):
    """Premultiplied over."""
    return top + bottom * (1.0 - top[..., 3:4])


def disc_kernel(radius):
    r = max(radius, 0.0)
    n = int(math.ceil(r)) + 1
    ys, xs = np.mgrid[-n:n + 1, -n:n + 1]
    dist = np.sqrt(xs ** 2 + ys ** 2)
    k = np.clip(r + 0.5 - dist, 0.0, 1.0)
    if k.sum() <= 0:
        k[n, n] = 1.0
    return k / k.sum()


def convolve_fft(img, kernel):
    """Convolve each channel of img (H, W, C) with a centred kernel, zero padding."""
    h, w, c = img.shape
    kh, kw = kernel.shape
    ph, pw = h + kh, w + kw
    fk = np.fft.rfft2(kernel, s=(ph, pw))
    out = np.empty_like(img)
    oy, ox = kh // 2, kw // 2
    for ch in range(c):
        f = np.fft.irfft2(np.fft.rfft2(img[..., ch], s=(ph, pw)) * fk, s=(ph, pw))
        out[..., ch] = f[oy:oy + h, ox:ox + w]
    return out


def disc_blur(img, radius):
    if radius < 0.5:
        return img.copy()
    return convolve_fft(img, disc_kernel(radius)).astype(np.float32)


def contact_sheet(frames, labels, columns, output, sources=(), force=False, background=(0.18, 0.18, 0.18)):
    """Lay premultiplied linear frames out in a grid on a solid background, with a text label each."""
    require_pillow()
    columns = max(1, int(columns))
    h, w = frames[0].shape[:2]
    rows = int(math.ceil(len(frames) / columns))
    pad, label_h = 8, 16
    sheet = solid_rgba(columns * (w + pad) + pad, rows * (h + pad + label_h) + pad, background)
    for i, f in enumerate(frames):
        r, c = divmod(i, columns)
        y = pad + r * (h + pad + label_h) + label_h
        x = pad + c * (w + pad)
        region = sheet[y:y + h, x:x + w]
        sheet[y:y + h, x:x + w] = over(f, region)
    data = encode_png(sheet)
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGBA")
        draw = ImageDraw.Draw(im)
        for i, text in enumerate(labels):
            r, c = divmod(i, columns)
            draw.text((pad + c * (w + pad), pad + r * (h + pad + label_h)), str(text), fill=(230, 230, 230, 255))
        buf = io.BytesIO()
        im.save(buf, format="PNG")
    return write_bytes(buf.getvalue(), output, sources, force)
