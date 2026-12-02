#!/usr/bin/env python3
"""File handling shared by the frame-by-frame scripts. Import only; there is no command line.

- Atomic writes that refuse to replace an existing file without force, or to overwrite an input.
- JSON emission (stdout, and the same document to --output when given), loading and number checks.
- PASS/WARN/FAIL findings, each with a code and a message that says what to do.
- Frames: natural-order listing; 8-bit images through Pillow; 16-bit PNG (grey, grey+alpha, RGB, RGBA)
  through a small built-in codec, because Pillow reduces 16-bit colour PNGs to 8 bits; float .npy arrays.
  Integer images load as code values in 0..1 (still encoded, not linearised). Nothing here applies a
  transfer function: the calling tool decides.
"""
from __future__ import annotations

import json
import math
import os
import re
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path

import numpy as np

SEVERITY = {"PASS": 0, "WARN": 1, "FAIL": 2}
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".gif", ".npy")


def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def overall(findings):
    return max((f["status"] for f in findings), key=lambda s: SEVERITY[s], default="PASS")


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
    """Write to a temporary sibling, then rename into place, so a failed write leaves no partial file."""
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


def _json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"cannot serialise {type(value).__name__}")


def dumps(obj):
    return json.dumps(obj, indent=2, sort_keys=True, default=_json_default) + "\n"


def emit_json(obj, output=None, force=False, sources=()):
    """Print JSON to stdout and, when output is given, also write the same document there."""
    text = dumps(obj)
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def load_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"input does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path} at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("input JSON root must be an object")
    return data


def finite(value, name, minimum=None, maximum=None, allow_none=False):
    """Return value as float, rejecting booleans, non-numbers and non-finite values."""
    if value is None and allow_none:
        return None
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


def whole(value, name, minimum=None, maximum=None):
    """An integer that was written as an integer (1 or 1.0), never a fraction silently truncated."""
    number = finite(value, name, minimum, maximum)
    if not float(number).is_integer():
        raise ValueError(f"{name} must be a whole number, got {value!r}")
    return int(number)


def parse_hex(text):
    """'#rgb', '#rrggbb' or '#rrggbbaa' -> ((r, g, b) encoded 0..1, alpha 0..1)."""
    match = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", str(text).strip())
    if not match:
        raise ValueError(f"colour must be #rgb, #rrggbb or #rrggbbaa, got {text!r}")
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    values = [int(digits[i:i + 2], 16) / 255.0 for i in range(0, len(digits), 2)]
    return tuple(values[:3]), (values[3] if len(values) == 4 else 1.0)


def parse_region(text, shape=None, name="region"):
    """'x,y,w,h' in pixels -> (x, y, w, h), checked against an (h, w) frame shape when given."""
    try:
        values = [int(v) for v in str(text).split(",")]
    except ValueError as exc:
        raise ValueError(f"{name} must be x,y,w,h in whole pixels, got {text!r}") from exc
    if len(values) != 4 or values[2] < 1 or values[3] < 1 or min(values[:2]) < 0:
        raise ValueError(f"{name} must be x,y,w,h with a positive width and height, got {text!r}")
    if shape is not None and (values[0] + values[2] > shape[1] or values[1] + values[3] > shape[0]):
        raise ValueError(f"{name} {text} does not fit inside {shape[1]}x{shape[0]} frames")
    return tuple(values)


def natural_key(path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", Path(path).name)]


def list_frames(folder, pattern="*"):
    folder = Path(folder)
    if not folder.is_dir():
        raise ValueError(f"frame folder not found: {folder}")
    paths = sorted((p for p in folder.glob(pattern) if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES),
                   key=natural_key)
    if not paths:
        raise ValueError(f"no image files match {pattern} in {folder}")
    return paths


# ---------------------------------------------------------------- PNG with 16-bit samples
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}


def _png_chunks(data):
    if not data.startswith(_PNG_SIGNATURE):
        raise ValueError("not a PNG file")
    offset = 8
    while offset + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[offset:offset + 8])
        yield kind, data[offset + 8:offset + 8 + length]
        offset += 12 + length


def _unfilter(raw, height, row_bytes, bpp):
    """Undo PNG scanline filters for 16-bit samples. Rows without Average or Paeth filters are undone in one
    vectorised step each; with them, pixels are decoded one anti-diagonal at a time (width + height steps)."""
    stride = row_bytes + 1
    table = np.frombuffer(raw, dtype=np.uint8, count=height * stride).reshape(height, stride)
    kinds, filtered = table[:, 0].astype(np.int32), table[:, 1:].astype(np.int32)
    if np.any(kinds > 4):
        raise ValueError(f"unknown PNG filter type {int(kinds.max())}")
    if not np.any(kinds >= 3):
        out = np.zeros((height, row_bytes), dtype=np.int32)
        prior = np.zeros(row_bytes, dtype=np.int32)
        for y in range(height):
            line = filtered[y]
            if kinds[y] == 2:
                line = (line + prior) & 0xFF
            elif kinds[y] == 1:
                line = (np.cumsum(line.reshape(-1, bpp), axis=0) & 0xFF).reshape(-1)
            out[y] = prior = line
        return out.astype(np.uint8)
    width = row_bytes // bpp
    f = filtered.reshape(height, width, bpp)
    out = np.zeros((height + 1, width + 1, bpp), dtype=np.int32)
    for d in range(height + width - 1):
        ys = np.arange(max(0, d - width + 1), min(height, d + 1))
        xs = d - ys
        left, up, upper_left = out[ys + 1, xs], out[ys, xs + 1], out[ys, xs]
        p = left + up - upper_left
        pa, pb, pc = np.abs(p - left), np.abs(p - up), np.abs(p - upper_left)
        paeth = np.where((pa <= pb) & (pa <= pc), left, np.where(pb <= pc, up, upper_left))
        kind = kinds[ys][:, None]
        predictor = np.select([kind == 1, kind == 2, kind == 3, kind == 4],
                              [left, up, (left + up) >> 1, paeth], 0)
        out[ys + 1, xs + 1] = (f[ys, xs] + predictor) & 0xFF
    return out[1:, 1:].reshape(height, row_bytes).astype(np.uint8)


def _read_png16(data):
    header, idat = None, []
    for kind, body in _png_chunks(data):
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    width, height, depth, colour, _, _, interlace = header
    if depth != 16 or colour not in _PNG_CHANNELS or interlace:
        raise ValueError("built-in PNG reader handles non-interlaced 16-bit grey, grey+alpha, RGB and RGBA")
    channels = _PNG_CHANNELS[colour]
    row_bytes = width * channels * 2
    rows = _unfilter(zlib.decompress(b"".join(idat)), height, row_bytes, channels * 2)
    samples = rows.reshape(height, width * channels, 2).astype(np.uint16)
    values = (samples[..., 0] << 8) | samples[..., 1]
    return values.reshape(height, width, channels).astype(np.float64) / 65535.0


def _png16_bytes(array):
    array = np.asarray(array, dtype=np.float64)
    if array.ndim == 2:
        array = array[..., None]
    height, width, channels = array.shape
    colour = {1: 0, 2: 4, 3: 2, 4: 6}[channels]
    samples = np.round(np.clip(array, 0.0, 1.0) * 65535.0).astype(">u2")
    rows = samples.reshape(height, width * channels).tobytes()
    stride = width * channels * 2
    raw = b"".join(b"\x00" + rows[y * stride:(y + 1) * stride] for y in range(height))

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    return (_PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 16, colour, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- generic image access
def read_image(path):
    """Return (array HxWxC float64 in 0..1 code values, info). Palette and grey files become RGB or RGBA."""
    path = Path(path)
    if path.suffix.lower() == ".npy":
        array = np.load(path, allow_pickle=False).astype(np.float64)
        if array.ndim == 2:
            array = array[..., None]
        return array, {"format": "npy", "bits": "float", "channels": array.shape[-1]}
    data = path.read_bytes()
    if data.startswith(_PNG_SIGNATURE):
        for kind, body in _png_chunks(data):
            if kind == b"IHDR":
                if body[8] == 16 and body[9] in _PNG_CHANNELS and body[12] == 0:
                    array = _read_png16(data)
                    return array, {"format": "png", "bits": 16, "channels": array.shape[-1]}
                break
    from PIL import Image
    with Image.open(path) as image:
        mode = image.mode
        if mode in ("I;16", "I;16B", "I;16L", "I"):
            array = np.asarray(image, dtype=np.float64)[..., None] / 65535.0
            bits = 16
        else:
            image = image.convert("RGBA" if ("A" in mode or "transparency" in image.info) else "RGB")
            array = np.asarray(image, dtype=np.float64) / 255.0
            bits = 8
    return array, {"format": path.suffix.lstrip(".").lower(), "bits": bits, "channels": array.shape[-1]}


def image_bytes(array, bits=8):
    """PNG bytes for an HxW or HxWxC (1-4 channel) array of 0..1 code values at 8 or 16 bits."""
    array = np.asarray(array, dtype=np.float64)
    if not np.all(np.isfinite(array)):
        raise ValueError("image contains non-finite values")
    if bits == 16:
        return _png16_bytes(array)
    if bits != 8:
        raise ValueError("PNG bits must be 8 or 16")
    import io
    from PIL import Image
    if array.ndim == 3 and array.shape[-1] == 1:
        array = array[..., 0]
    buffer = io.BytesIO()
    Image.fromarray(np.round(np.clip(array, 0, 1) * 255).astype(np.uint8)).save(buffer, format="PNG")
    return buffer.getvalue()


def write_image(path, array, bits=8, force=False, sources=()):
    """Write .png (8 or 16 bit) or .npy (float32). PNG values are clipped to 0..1 code values."""
    path = Path(path)
    if path.suffix.lower() == ".npy":
        import io
        buffer = io.BytesIO()
        np.save(buffer, np.asarray(array, dtype=np.float32), allow_pickle=False)
        return write_bytes(path, buffer.getvalue(), force, sources)
    if path.suffix.lower() != ".png":
        raise ValueError(f"write frames as .png or .npy, not {path.suffix}")
    return write_bytes(path, image_bytes(array, bits), force, sources)


def output_folder(folder, force):
    """An output folder that is new or empty, unless force allows writing into a used one."""
    folder = Path(folder).expanduser().resolve()
    if folder.exists() and any(folder.iterdir()) and not force:
        raise FileExistsError(f"output folder is not empty: {folder}; pass --force to write into it")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def sha256(path):
    import hashlib
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fail_report(tool, exc):
    return {"tool": tool, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}
