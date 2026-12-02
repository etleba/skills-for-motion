#!/usr/bin/env python3
"""File handling shared by the Developing Looks scripts. Import only; there is no command line.

- Atomic writes that refuse to replace an existing file without force, or to overwrite an input.
- JSON emission and loading, number validation, colour-string parsing and PASS/WARN/FAIL findings.
- Images: 8-bit files through Pillow; 16-bit PNG (grey, grey+alpha, RGB, RGBA) through a small
  built-in codec, because Pillow reduces 16-bit colour PNGs to 8 bits; float arrays as .npy; and
  Radiance .hdr (RGBE, flat or run-length encoded) for scene-referred light.
  Integer images load as code values in 0..1 (still encoded, not linearised); .npy and .hdr load
  as stored floats. Nothing here applies a transfer function: the calling tool decides.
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


def emit_json(obj, output=None, force=False, sources=()):
    """Print JSON to stdout and, when output is given, also write it there."""
    text = json.dumps(obj, indent=2, sort_keys=True, default=_json_default) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def _json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"cannot serialise {type(value).__name__}")


def load_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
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


def to_hex(rgb, alpha=None):
    """Encoded 0..1 RGB -> '#rrggbb' (clipped). Out-of-range input is clipped here, so test gamut first."""
    channels = [max(0, min(255, int(round(float(c) * 255.0)))) for c in rgb]
    if alpha is not None and alpha < 1.0:
        channels.append(max(0, min(255, int(round(alpha * 255.0)))))
    return "#" + "".join(f"{c:02x}" for c in channels)


def natural_key(path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", Path(path).name)]


def list_frames(folder, pattern="*"):
    paths = sorted((p for p in Path(folder).glob(pattern) if p.is_file()), key=natural_key)
    if not paths:
        raise ValueError(f"no files match {pattern} in {folder}")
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
    """Undo PNG scanline filters (16-bit samples, so a row is a whole number of bpp-byte pixels).
    Without Average or Paeth rows, each row is undone in one vectorised step. With them, every pixel
    depends on its decoded left, upper and upper-left neighbours, so pixels are decoded one anti-diagonal
    at a time: all pixels on a diagonal are independent, and the whole frame takes width + height steps."""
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
    out = np.zeros((height + 1, width + 1, bpp), dtype=np.int32)     # a zero row and column for the borders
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
    raw = zlib.decompress(b"".join(idat))
    rows = _unfilter(raw, height, row_bytes, channels * 2)
    samples = rows.reshape(height, width * channels, 2).astype(np.uint16)
    values = (samples[..., 0] << 8) | samples[..., 1]
    return values.reshape(height, width, channels).astype(np.float64) / 65535.0


def _write_png16(path, array, force, sources):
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

    data = (_PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 16, colour, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    return write_bytes(path, data, force, sources)


# ---------------------------------------------------------------- Radiance RGBE (.hdr)
def _read_hdr(data):
    header_end = data.find(b"\n\n")
    if not data.startswith(b"#?") or header_end < 0:
        raise ValueError("not a Radiance .hdr file")
    header = data[:header_end].decode("ascii", "replace")
    if "FORMAT=32-bit_rle_rgbe" not in header:
        raise ValueError("only 32-bit_rle_rgbe Radiance files are supported")
    exposure = 1.0
    for line in header.splitlines():
        if line.startswith("EXPOSURE="):
            exposure *= float(line.split("=", 1)[1])
    line_end = data.find(b"\n", header_end + 2)
    size = data[header_end + 2:line_end].decode("ascii").split()
    if size[0] != "-Y" or size[2] != "+X":
        raise ValueError("only the standard -Y H +X W orientation is supported")
    height, width = int(size[1]), int(size[3])
    pos = line_end + 1
    rgbe = np.zeros((height, width, 4), dtype=np.uint8)
    for y in range(height):
        if 8 <= width < 0x8000 and data[pos] == 2 and data[pos + 1] == 2 and data[pos + 2] < 128:
            pos += 4
            for channel in range(4):
                x = 0
                while x < width:
                    count = data[pos]
                    pos += 1
                    if count > 128:
                        count -= 128
                        rgbe[y, x:x + count, channel] = data[pos]
                        pos += 1
                    else:
                        rgbe[y, x:x + count, channel] = np.frombuffer(data, np.uint8, count, pos)
                        pos += count
                    x += count
        else:
            rgbe[y] = np.frombuffer(data, np.uint8, width * 4, pos).reshape(width, 4)
            pos += width * 4
    exponent = rgbe[..., 3].astype(np.int32)
    scale = np.where(exponent > 0, np.ldexp(1.0, exponent - 136), 0.0)
    return (rgbe[..., :3].astype(np.float64) + 0.5) * scale[..., None] / exposure * (exponent[..., None] > 0)


def _write_hdr(path, array, force, sources):
    rgb = np.maximum(np.asarray(array, dtype=np.float64)[..., :3], 0.0)
    height, width, _ = rgb.shape
    peak = rgb.max(axis=-1)
    mantissa, exponent = np.frexp(peak)
    scale = np.where(peak > 1e-32, mantissa * 256.0 / np.where(peak > 1e-32, peak, 1.0), 0.0)
    rgbe = np.zeros((height, width, 4), dtype=np.uint8)
    rgbe[..., :3] = np.clip(np.floor(rgb * scale[..., None]), 0, 255).astype(np.uint8)
    rgbe[..., 3] = np.where(peak > 1e-32, exponent + 128, 0).astype(np.uint8)
    header = f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {height} +X {width}\n".encode("ascii")
    return write_bytes(path, header + rgbe.tobytes(), force, sources)


# ---------------------------------------------------------------- generic image access
def read_image(path):
    """Return (array HxWxC float64, info). Integer formats give code values in 0..1, not linear light."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".npy":
        array = np.load(path, allow_pickle=False).astype(np.float64)
        if array.ndim == 2:
            array = array[..., None]
        return array, {"format": "npy", "bits": "float", "channels": array.shape[-1], "encoding": "as stored"}
    data = path.read_bytes()
    if suffix == ".hdr" or data.startswith(b"#?"):
        return _read_hdr(data), {"format": "hdr", "bits": "float", "channels": 3, "encoding": "linear (RGBE)"}
    if data.startswith(_PNG_SIGNATURE):
        for kind, body in _png_chunks(data):
            if kind == b"IHDR":
                depth, colour = body[8], body[9]
                if depth == 16 and colour in _PNG_CHANNELS:
                    array = _read_png16(data)
                    return array, {"format": "png", "bits": 16, "channels": array.shape[-1], "encoding": "code values"}
                break
    from PIL import Image
    with Image.open(path) as image:
        mode = image.mode
        if mode in ("I;16", "I;16B", "I;16L", "I"):
            array = np.asarray(image, dtype=np.float64)[..., None] / 65535.0
            bits = 16
        else:
            image = image.convert("RGBA" if "A" in mode or "transparency" in image.info else "RGB")
            array = np.asarray(image, dtype=np.float64) / 255.0
            bits = 8
    return array, {"format": path.suffix.lstrip(".").lower(), "bits": bits, "channels": array.shape[-1],
                   "encoding": "code values"}


def write_image(path, array, bits=8, force=False, sources=()):
    """Write .png (8 or 16 bit), .npy (float32) or .hdr. PNG values are clipped to 0..1 code values."""
    path = Path(path)
    suffix = path.suffix.lower()
    array = np.asarray(array, dtype=np.float64)
    if not np.all(np.isfinite(array)):
        raise ValueError("image contains non-finite values")
    if suffix == ".npy":
        import io
        buffer = io.BytesIO()
        np.save(buffer, array.astype(np.float32), allow_pickle=False)
        return write_bytes(path, buffer.getvalue(), force, sources)
    if suffix == ".hdr":
        return _write_hdr(path, array, force, sources)
    if suffix != ".png":
        raise ValueError("write .png, .npy or .hdr")
    if bits == 16:
        return _write_png16(path, array, force, sources)
    from PIL import Image
    if array.ndim == 3 and array.shape[-1] == 1:
        array = array[..., 0]
    image = Image.fromarray(np.round(np.clip(array, 0, 1) * 255).astype(np.uint8))
    target = _target(path, force, sources)
    handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    os.close(handle)
    try:
        image.save(temp_name, format="PNG")
        _replace(temp_name, target)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return str(target)


# ---------------------------------------------------------------- small argument parsers
def parse_size(text):
    """'WIDTHxHEIGHT' -> (width, height), both positive integers."""
    match = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", str(text))
    if not match or int(match.group(1)) < 1 or int(match.group(2)) < 1:
        raise ValueError(f"size must be WIDTHxHEIGHT with positive integers, got {text!r}")
    return int(match.group(1)), int(match.group(2))


def parse_region(text, shape=None):
    """'x,y,w,h' in pixels -> (x, y, w, h); checked against an image shape (H, W, ...) when given."""
    parts = [p.strip() for p in str(text).split(",")]
    if len(parts) != 4 or not all(re.fullmatch(r"-?\d+", p) for p in parts):
        raise ValueError(f"region must be x,y,w,h in whole pixels, got {text!r}")
    x, y, w, h = (int(p) for p in parts)
    if w < 1 or h < 1 or x < 0 or y < 0:
        raise ValueError(f"region {text!r} needs x,y >= 0 and w,h >= 1")
    if shape is not None and (x + w > shape[1] or y + h > shape[0]):
        raise ValueError(f"region {text!r} falls outside the {shape[1]}x{shape[0]} image")
    return x, y, w, h


def parse_named(items, what="item"):
    """['name=value', ...] -> {name: value}, refusing duplicates and empty parts."""
    out = {}
    for item in items or []:
        name, sep, value = str(item).partition("=")
        if not sep or not name.strip() or not value.strip():
            raise ValueError(f"{what} must be NAME=VALUE, got {item!r}")
        if name.strip() in out:
            raise ValueError(f"duplicate {what} name {name.strip()!r}")
        out[name.strip()] = value.strip()
    return out


def sha256_file(path):
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()
