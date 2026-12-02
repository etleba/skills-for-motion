#!/usr/bin/env python3
"""Shared helpers for the Animating Procedurally scripts: overwrite-protected atomic writes, JSON reports with
PASS/WARN/FAIL findings, number checks, PNG reading and writing, and a portable seeded generator.

Import only; this module has no command line.

The generator is SplitMix64 on Python integers, and every derived seed comes from BLAKE2b over a canonical
text key. Both are defined bit for bit, so the same seed and key give the same numbers on any machine,
operating system or Python version, unlike `random.Random`, whose stream is an implementation detail.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

MASK64 = (1 << 64) - 1
SEVERITY = {"PASS": 0, "WARN": 1, "FAIL": 2}


# ---------------------------------------------------------------- findings and numbers
def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def overall(findings):
    return max((f["status"] for f in findings), key=lambda s: SEVERITY[s], default="PASS")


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


def integer(value, name, minimum=None, maximum=None):
    number = finite(value, name, minimum, maximum)
    if not number.is_integer():
        raise ValueError(f"{name} must be a whole number")
    return int(number)


def missing(*modules):
    """Names of optional modules that cannot be imported."""
    gone = []
    for name in modules:
        try:
            __import__(name)
        except ImportError:
            gone.append(name)
    return gone


def not_run(tool, gone, operation=None):
    return {"tool": tool, "operation": operation, "status": "NOT RUN",
            "missing": gone, "message": "install " + ", ".join(gone) + " to run this operation"}


# ---------------------------------------------------------------- writes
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
    handle, temp = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        _replace(temp, target)
    except Exception:
        Path(temp).unlink(missing_ok=True)
        raise
    return str(target)


def write_text(path, text, force=False, sources=()):
    return write_bytes(path, text.encode("utf-8"), force, sources)


def emit_json(report, output=None, force=False, sources=()):
    """Print the report, and also write it to `output` when one is given."""
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def load_json(path):
    try:
        # utf-8-sig: Windows PowerShell 5.1 writes a byte-order mark with `Set-Content -Encoding utf8`.
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise ValueError(f"input does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path} at line {exc.lineno}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("input JSON root must be an object")
    return data


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value):
    """Canonical JSON text for hashing: sorted keys, no spaces, floats as Python's shortest repr."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


# ---------------------------------------------------------------- images
def read_image(path):
    """Decode an image to float64 in 0..1 with shape (h, w, c), c in 1..4, plus info about the file."""
    import numpy as np
    from PIL import Image
    with Image.open(path) as image:
        mode = image.mode
        if mode in ("I;16", "I;16B", "I;16L", "I"):
            array = np.asarray(image, dtype=np.float64) / 65535.0
            return array[..., None], {"mode": mode, "bits": 16, "size": list(image.size)}
        if mode == "P":
            image = image.convert("RGBA" if "transparency" in image.info else "RGB")
        elif mode not in ("L", "LA", "RGB", "RGBA"):
            image = image.convert("RGBA")
        array = np.asarray(image, dtype=np.float64) / 255.0
    if array.ndim == 2:
        array = array[..., None]
    return array, {"mode": mode, "bits": 8, "size": [int(array.shape[1]), int(array.shape[0])]}


def grey_of(array):
    """Rec. 709 luma of the stored code values (alpha ignored), shape (h, w)."""
    import numpy as np
    channels = array.shape[-1]
    if channels in (1, 2):
        return array[..., 0]
    return array[..., :3] @ np.array([0.2126, 0.7152, 0.0722])


def to_png_bytes(array, bits=8):
    """Encode a float array in 0..1, shape (h, w) or (h, w, c), as PNG. 16-bit is greyscale only."""
    import io
    import numpy as np
    from PIL import Image
    data = np.asarray(array, dtype=np.float64)
    if data.ndim == 3 and data.shape[-1] == 1:
        data = data[..., 0]
    data = np.clip(np.nan_to_num(data, nan=0.0), 0.0, 1.0)
    if bits == 16:
        if data.ndim != 2:
            raise ValueError("16-bit output is greyscale only")
        image = Image.fromarray(np.round(data * 65535.0).astype(np.uint16))
    else:
        image = Image.fromarray(np.round(data * 255.0).astype(np.uint8))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def write_png(path, array, bits=8, force=False, sources=()):
    return write_bytes(path, to_png_bytes(array, bits), force, sources)


# ---------------------------------------------------------------- portable seeded generator
def hash_u64(*parts):
    """64-bit integer from BLAKE2b of the canonical text of `parts`; stable across machines."""
    digest = hashlib.blake2b(canonical(list(parts)).encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "little")


class Rng:
    """SplitMix64 (Steele, Lea and Flood 2014). Floats use the top 53 bits, so they are exact dyadic numbers."""

    def __init__(self, seed):
        self.state = int(seed) & MASK64

    def next_u64(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        return z ^ (z >> 31)

    def random(self):
        return (self.next_u64() >> 11) * (1.0 / 9007199254740992.0)

    def uniform(self, low, high):
        return low + (high - low) * self.random()

    def below(self, n):
        """Unbiased integer in [0, n) by rejection."""
        if n <= 0:
            raise ValueError("n must be positive")
        limit = (1 << 64) - ((1 << 64) % n)
        while True:
            value = self.next_u64()
            if value < limit:
                return value % n

    def normal(self, mean=0.0, sd=1.0):
        """Box-Muller from two uniforms; deterministic, uses math.log/cos which are correctly rounded enough
        that results agree to the last few ulps across platforms."""
        u1 = max(self.random(), 1e-300)
        u2 = self.random()
        return mean + sd * math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)


def stream(seed, *key):
    """An independent generator for one named purpose, so adding a consumer elsewhere never shifts this one."""
    return Rng(hash_u64(int(seed), *key))
