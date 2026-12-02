#!/usr/bin/env python3
"""Internal helpers for Developing Visuals scripts.

Import only; this module has no command line. It holds atomic, overwrite-protected writes, image and
JSON loading, CIE lightness, subject masks, convex hulls and labelled contact sheets so every script
measures the same way.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}


# ---------------------------------------------------------------- writing
def _target(path, force, sources=()):
    target = Path(path).expanduser().resolve()
    for source in sources:
        if source is not None and target == Path(source).expanduser().resolve():
            raise ValueError(f"output {target} would overwrite an input file")
    if target.exists() and not force:
        raise FileExistsError(f"output exists: {target}; pass --force to replace it")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _replace(temp, target, attempts=6, delay=0.05):
    """os.replace, retried briefly on Windows, where a virus scanner or indexer can hold a file just written."""
    for attempt in range(attempts):
        try:
            os.replace(temp, target)
            return
        except PermissionError:
            if os.name != "nt" or attempt == attempts - 1:
                raise
            time.sleep(delay * (attempt + 1))


def write_bytes(path, data, force=False, sources=()):
    target = _target(path, force, sources)
    handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        _replace(temp_name, target)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return str(target)


def write_text(path, text, force=False, sources=()):
    return write_bytes(path, text.encode("utf-8"), force, sources)


def save_image(image, path, force=False, sources=(), **save_args):
    """Save a Pillow image atomically; the format comes from the suffix (png, jpg, gif, webp)."""
    target = _target(path, force, sources)
    fmt = save_args.pop("format", None) or {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".gif": "GIF",
                                             ".webp": "WEBP"}.get(target.suffix.lower())
    if fmt is None:
        raise ValueError(f"cannot infer image format from {target.name}; use .png, .jpg, .gif or .webp")
    if fmt == "JPEG" and image.mode != "RGB":
        image = image.convert("RGB")
    handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    os.close(handle)
    try:
        image.save(temp_name, format=fmt, **save_args)
        _replace(temp_name, target)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return str(target)


def emit_json(obj, output=None, force=False, sources=()):
    """Print a JSON report on stdout and also write it to --output when given."""
    text = json.dumps(obj, indent=2, sort_keys=True, default=_json_default) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def _json_default(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if not math.isfinite(float(value)) else float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"not JSON serialisable: {type(value).__name__}")


# ---------------------------------------------------------------- reading
def load_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("input JSON root must be an object")
    return data


def finite(value, name, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}")
    return value


def natural_key(path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", Path(path).name)]


def expand_inputs(items, suffixes=IMAGE_SUFFIXES):
    """Files, directories (naturally sorted images inside) and glob patterns -> ordered list of paths."""
    out = []
    for item in items:
        p = Path(item).expanduser()
        if p.is_dir():
            out.extend(sorted((q for q in p.iterdir() if q.suffix.lower() in suffixes), key=natural_key))
        elif p.exists():
            out.append(p)
        elif any(ch in str(item) for ch in "*?["):
            base = p.parent if str(p.parent) != "" else Path(".")
            out.extend(sorted(base.glob(p.name), key=natural_key))
        else:
            raise FileNotFoundError(f"input not found: {item}")
    if not out:
        raise ValueError("no input images found")
    return out


def open_rgba(path):
    from PIL import Image
    with Image.open(path) as image:
        image.seek(0)
        out = image.convert("RGBA")
    out.info["source_size"] = out.size
    return out


def source_size(image):
    """Pixel size of the file an image came from, before any working-size reduction."""
    return tuple(image.info.get("source_size", image.size))


def parse_size(text):
    m = re.fullmatch(r"\s*(\d+)\s*[xX,]\s*(\d+)\s*", str(text))
    if not m:
        raise ValueError(f"size must look like 640x360, got {text!r}")
    w, h = int(m.group(1)), int(m.group(2))
    if w < 1 or h < 1:
        raise ValueError("size must be positive")
    return w, h


def parse_region(text, size, source=None):
    """'x,y,w,h' in pixels, or 'n:x,y,w,h' as fractions of the frame -> (x0, y0, x1, y1) clamped to size.

    Pixel values are read in the coordinates of the file the user gave (`source`, from source_size) and
    scaled to the working size, so a region read off the original image still lands on the same content
    when the tool measures a reduced copy."""
    width, height = size
    s = str(text).strip()
    fractional = s.lower().startswith("n:")
    if fractional:
        s = s[2:]
    try:
        x, y, w, h = [float(v) for v in s.split(",")]
    except ValueError as exc:
        raise ValueError(f"region must be x,y,w,h (prefix n: for fractions), got {text!r}") from exc
    if fractional:
        x, w, y, h = x * width, w * width, y * height, h * height
    elif source and tuple(source) != (width, height):
        sx, sy = width / source[0], height / source[1]
        x, w, y, h = x * sx, w * sx, y * sy, h * sy
    x0, y0 = max(0, int(round(x))), max(0, int(round(y)))
    x1, y1 = min(width, int(round(x + w))), min(height, int(round(y + h)))
    if x1 - x0 < 1 or y1 - y0 < 1:
        raise ValueError(f"region {text!r} is empty inside a {width}x{height} frame")
    return x0, y0, x1, y1


def parse_named_region(text, size, source=None):
    """'name=x,y,w,h[:role]' -> (name, box, role); pixel values are in the source file's coordinates."""
    if "=" not in text:
        raise ValueError(f"region must look like name=x,y,w,h[:role], got {text!r}")
    name, rest = text.split("=", 1)
    role = "support"
    if ":" in rest and not rest.lower().startswith("n:"):
        rest, role = rest.rsplit(":", 1)
    elif rest.lower().startswith("n:") and rest.count(":") > 1:
        rest, role = rest.rsplit(":", 1)
    return name.strip(), parse_region(rest, size, source), role.strip() or "support"


# ---------------------------------------------------------------- colour
def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def composite_rgb(rgba, background=(255, 255, 255)):
    """RGBA Pillow image -> float sRGB array (h, w, 3) in 0..1 composited over a flat background."""
    a = np.asarray(rgba, dtype=np.float64) / 255.0
    bg = np.asarray(background, dtype=np.float64) / 255.0
    return a[..., :3] * a[..., 3:4] + bg * (1.0 - a[..., 3:4])


def lstar_from_rgb(rgb):
    """CIE L* (0..100) from encoded sRGB in 0..1 (Rec. 709 luminance of linear light)."""
    lin = srgb_to_linear(rgb)
    y = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]
    f = np.where(y > 216 / 24389, np.cbrt(y), (24389 / 27 * y + 16) / 116)
    return 116.0 * f - 16.0


def lab_from_rgb(rgb):
    """CIELAB (D65) from encoded sRGB in 0..1; returns (h, w, 3) L*, a*, b*."""
    lin = srgb_to_linear(rgb)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def lstar_to_gray(lstar):
    """L* array -> uint8 encoded-sRGB grey."""
    fy = (np.asarray(lstar, dtype=np.float64) + 16) / 116
    y = np.where(fy > 6 / 29, fy ** 3, (116 * fy - 16) / (24389 / 27))
    return np.clip(np.round(linear_to_srgb(y) * 255), 0, 255).astype(np.uint8)


def load_lstar(path, background=(255, 255, 255), max_side=None):
    """Load an image as (L*, rgb float, RGBA image) composited over a background; optional downscale."""
    from PIL import Image
    image = open_rgba(path)
    if max_side and max(image.size) > max_side:
        scale = max_side / max(image.size)
        src = image.size
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
        image.info["source_size"] = src
    rgb = composite_rgb(image, background)
    return lstar_from_rgb(rgb), rgb, image


# ---------------------------------------------------------------- filters
def gaussian(array, sigma):
    from scipy import ndimage
    if sigma <= 0:
        return np.asarray(array, dtype=np.float64)
    return ndimage.gaussian_filter(np.asarray(array, dtype=np.float64), sigma, mode="reflect")


def fit_image(image, max_side):
    from PIL import Image
    if max(image.size) <= max_side:
        return image
    scale = max_side / max(image.size)
    out = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
    out.info["source_size"] = source_size(image)
    return out


def array_to_image(array_u8):
    from PIL import Image
    return Image.fromarray(np.ascontiguousarray(array_u8))


def heat_rgb(values):
    """0..1 float array -> uint8 RGB heat map (black, purple, orange, near white)."""
    v = np.clip(values, 0, 1)
    stops = np.array([[0, 0, 0], [90, 20, 120], [230, 90, 40], [255, 245, 200]], dtype=np.float64)
    pos = v * (len(stops) - 1)
    i = np.minimum(pos.astype(int), len(stops) - 2)
    f = (pos - i)[..., None]
    return np.clip(stops[i] * (1 - f) + stops[i + 1] * f, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- subject masks
def estimate_background(rgba, fraction=0.02):
    """Median RGB of the frame border (corners dominate); None when the border is transparent."""
    a = np.asarray(rgba, dtype=np.float64)
    h, w = a.shape[:2]
    t = max(1, int(round(min(h, w) * fraction)))
    border = np.concatenate([a[:t].reshape(-1, 4), a[-t:].reshape(-1, 4), a[:, :t].reshape(-1, 4), a[:, -t:].reshape(-1, 4)])
    if np.median(border[:, 3]) < 128:
        return None
    return tuple(float(v) for v in np.median(border[:, :3], axis=0))


def subject_coverage(rgba, mode="auto", background=None, ramp=(0.04, 0.2), threshold=None, invert=False):
    """Soft coverage 0..1 of the subject and a description of how it was found.

    alpha      the alpha channel.
    background distance (0..1 of the RGB diagonal) from the border colour, mapped through the soft ramp lo..hi.
    threshold  dark-on-light luminance below `threshold` (0..1); invert for light-on-dark.
    auto       alpha when any alpha is below 250, otherwise background.
    """
    arr = np.asarray(rgba, dtype=np.float64)
    alpha = arr[..., 3] / 255.0
    if mode == "auto":
        mode = "alpha" if alpha.min() < 0.98 else "background"
    if mode == "alpha":
        return alpha, {"mode": "alpha"}
    rgb = arr[..., :3] / 255.0
    if mode == "background":
        if background is None:
            bg = estimate_background(rgba)
            if bg is None:
                return alpha, {"mode": "alpha", "note": "transparent border; used alpha"}
            background = bg
        bgv = np.asarray(background, dtype=np.float64) / 255.0
        dist = np.sqrt(((rgb - bgv) ** 2).sum(axis=-1)) / math.sqrt(3.0)
        lo, hi = ramp
        cov = np.clip((dist - lo) / max(hi - lo, 1e-9), 0, 1)
        return cov, {"mode": "background", "background": [round(float(v), 1) for v in background], "ramp": list(ramp)}
    if mode == "threshold":
        lum = lstar_from_rgb(rgb) / 100.0
        t = 0.5 if threshold is None else float(threshold)
        cov = np.clip((t - lum) / 0.1 + 0.5, 0, 1) if not invert else np.clip((lum - t) / 0.1 + 0.5, 0, 1)
        return cov, {"mode": "threshold", "threshold": t, "invert": bool(invert)}
    raise ValueError(f"unknown mask mode {mode!r}; use auto, alpha, background or threshold")


def clean_mask(mask, keep="largest", min_area_fraction=0.0002):
    """Keep the largest 8-connected component, or every component above a fractional size."""
    from scipy import ndimage
    labels, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        return mask
    sizes = ndimage.sum(mask, labels, index=np.arange(1, n + 1))
    if keep == "largest":
        keepers = [int(np.argmax(sizes)) + 1]
    else:
        floor = max(1.0, min_area_fraction * mask.size)
        keepers = [i + 1 for i, s in enumerate(sizes) if s >= floor] or [int(np.argmax(sizes)) + 1]
    return np.isin(labels, keepers)


def fill_small_holes(mask, fraction):
    """Fill enclosed background regions smaller than `fraction` of the subject area (cursors, text, pinholes,
    highlights close to the ground colour) so they are not counted as negative space."""
    from scipy import ndimage
    if fraction <= 0 or not mask.any():
        return mask
    hole_mask, n, labels = holes_of(mask)
    if n == 0:
        return mask
    limit = fraction * float(mask.sum())
    out = mask.copy()
    ids = [i for i in np.unique(labels[hole_mask]) if i > 0]
    sizes = ndimage.sum(np.ones_like(labels), labels, index=ids)
    for i, s in zip(ids, np.atleast_1d(sizes)):
        if s < limit:
            out[labels == i] = True
    return out


def subject_mask(rgba, mode="auto", background=None, ramp=(0.04, 0.2), threshold=None, invert=False,
                 keep="largest", min_area_fraction=0.0002, fill_holes=0.003):
    cov, info = subject_coverage(rgba, mode, background, ramp, threshold, invert)
    mask = cov >= 0.5
    mask = clean_mask(mask, keep, min_area_fraction) if mask.any() else mask
    if fill_holes:
        mask = fill_small_holes(mask, fill_holes)
        info["small_holes_filled_below_fraction"] = fill_holes
    soft = float(((cov > 0.1) & (cov < 0.9)).mean())
    info["soft_edge_pixel_fraction"] = round(soft, 5)
    return mask, cov, info


# ---------------------------------------------------------------- geometry
def convex_hull_mask(mask):
    """Rasterised convex hull of the pixel centres of a boolean mask, boundary pixels included (the
    convention of scikit-image's convex_hull_image), so a filled rectangle equals its own hull."""
    from PIL import Image, ImageDraw
    from scipy.spatial import ConvexHull
    ys, xs = np.nonzero(mask)
    if len(xs) < 3:
        return mask.copy()
    pts = np.stack([xs, ys], 1).astype(np.float64)
    try:
        hull = ConvexHull(pts)
    except Exception:
        return mask.copy()
    poly = [tuple(pts[i]) for i in hull.vertices]
    canvas = Image.new("L", (mask.shape[1], mask.shape[0]), 0)
    ImageDraw.Draw(canvas).polygon(poly, fill=255)
    out = np.asarray(canvas) > 127
    return out | mask


def holes_of(mask):
    """Enclosed background components (4-connected), excluding any that touch the frame border."""
    from scipy import ndimage
    labels, n = ndimage.label(~mask)
    if n == 0:
        return np.zeros_like(mask), 0, labels
    border = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]])).tolist())
    keep = [i for i in range(1, n + 1) if i not in border]
    return np.isin(labels, keep), len(keep), labels


def mask_properties(mask, profile_bands=8):
    """Plain-number description of a binary silhouette (pixels; positions relative to the frame)."""
    from scipy import ndimage
    h, w = mask.shape
    area = int(mask.sum())
    if area == 0:
        return {"area": 0, "area_fraction": 0.0, "empty": True}
    ys, xs = np.nonzero(mask)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    bw, bh = x1 - x0, y1 - y0
    cx, cy = float(xs.mean() + 0.5), float(ys.mean() + 0.5)
    mu20 = float(((xs + 0.5 - cx) ** 2).mean()) + 1 / 12
    mu02 = float(((ys + 0.5 - cy) ** 2).mean()) + 1 / 12
    mu11 = float(((xs + 0.5 - cx) * (ys + 0.5 - cy)).mean())
    tr, det = mu20 + mu02, mu20 * mu02 - mu11 ** 2
    disc = math.sqrt(max(tr * tr / 4 - det, 0.0))
    l1, l2 = tr / 2 + disc, max(tr / 2 - disc, 0.0)
    angle = 0.5 * math.degrees(math.atan2(2 * mu11, mu20 - mu02))
    hull = convex_hull_mask(mask)
    hole_mask, hole_count, _ = holes_of(mask)
    _, comps = ndimage.label(mask, structure=np.ones((3, 3)))
    crop = mask[y0:y1, x0:x1]
    mirror = crop[:, ::-1]
    sym = float((crop & mirror).sum() / max((crop | mirror).sum(), 1))
    rows = np.array_split(np.arange(bh), profile_bands)
    profile = [float(max((crop[r].sum(axis=1).max() if len(r) else 0), 0)) / max(bh, 1) for r in rows]
    border_touch = int(mask[0].sum() + mask[-1].sum() + mask[:, 0].sum() + mask[:, -1].sum())
    return {
        "area": area, "area_fraction": area / (h * w), "bbox": [x0, y0, bw, bh], "aspect": bw / bh,
        "centroid": [cx, cy], "centroid_in_bbox": [(cx - x0) / bw, (cy - y0) / bh],
        "extent": area / (bw * bh), "solidity": area / max(int(hull.sum()), 1),
        "hull_added_fraction": (int(hull.sum()) - area) / max(int(hull.sum()), 1),
        "components": int(comps), "holes": int(hole_count), "hole_area_fraction": float(hole_mask.sum()) / area,
        "principal_axis_deg": angle, "eccentricity": math.sqrt(max(1 - l2 / l1, 0.0)) if l1 > 0 else 0.0,
        "mirror_symmetry": sym, "width_profile": profile, "border_touch_pixels": border_touch,
    }


# ---------------------------------------------------------------- drawing and sheets
def get_font(size=12):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def text_size(draw, text, font):
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def contact_sheet(cells, cols, cell_size, background=(24, 24, 28), margin=8, label_height=20, fit="contain",
                  title=None, label_fill=(235, 235, 235)):
    """Lay (image, label) cells on a grid. Each image is scaled once to fit its cell (never upscaled
    unless it is smaller and fit == 'fill'). Returns (sheet, placements) where placements give the
    scale used per cell so a reader knows what preview scale they are looking at."""
    from PIL import Image, ImageDraw
    cw, ch = cell_size
    rows = max(1, math.ceil(len(cells) / cols))
    title_h = 28 if title else 0
    sheet = Image.new("RGB", (cols * (cw + margin) + margin, title_h + rows * (ch + label_height + margin) + margin), background)
    draw = ImageDraw.Draw(sheet)
    font = get_font(12)
    if title:
        draw.text((margin, 6), title, fill=label_fill, font=get_font(15))
    placements = []
    for i, (image, label) in enumerate(cells):
        col, row = i % cols, i // cols
        ox = margin + col * (cw + margin)
        oy = title_h + margin + row * (ch + label_height + margin)
        scale = min(cw / image.width, ch / image.height)
        if fit != "fill":
            scale = min(scale, 1.0)
        nw, nh = max(1, round(image.width * scale)), max(1, round(image.height * scale))
        resample = Image.LANCZOS if scale < 1 else Image.NEAREST
        shown = image.convert("RGBA").resize((nw, nh), resample) if (nw, nh) != image.size else image.convert("RGBA")
        tile = Image.new("RGB", (cw, ch), (44, 44, 50))
        tile.paste(shown, ((cw - nw) // 2, (ch - nh) // 2), shown)
        sheet.paste(tile, (ox, oy))
        draw.text((ox, oy + ch + 3), str(label)[: max(8, cw // 7)], fill=label_fill, font=font)
        placements.append({"index": i, "label": label, "scale": round(scale, 4), "native_size": list(image.size)})
    return sheet, placements


def finding(level, code, message, action=None, **context):
    item = {"level": level, "code": code, "message": message}
    if action:
        item["action"] = action
    if context:
        item["context"] = context
    return item


def status_of(findings):
    levels = {f["level"] for f in findings}
    return "FAIL" if "FAIL" in levels else ("WARN" if "WARN" in levels else "PASS")


def exit_code(report):
    return 1 if report.get("status") == "FAIL" else 0


def find_ffmpeg():
    """Path of ffmpeg: PATH first, then the imageio-ffmpeg bundle; None when neither exists."""
    import shutil
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None
