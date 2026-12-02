#!/usr/bin/env python3
"""Shared helpers for the Experimenting with Motion scripts: overwrite-protected atomic writes, JSON reports with
PASS/WARN/FAIL findings, number checks, frame-sequence reading and writing, labelled contact sheets and a
portable seeded generator.

Import only; this module has no command line.

The generator is SplitMix64 on Python integers and every derived seed comes from BLAKE2b over a canonical text
key. Both are defined bit for bit, so the same seed and key give the same numbers on any machine and Python
version. The generator and the write helpers are adapted from animating-procedurally's `_proc_io.py` (copied and
retested here, never imported across Skills).
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MASK64 = (1 << 64) - 1
SEVERITY = {"PASS": 0, "WARN": 1, "FAIL": 2}
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp")
ANIMATED_SUFFIXES = (".gif", ".apng", ".webp")
VIDEO_SUFFIXES = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi")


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
    gone = []
    for name in modules:
        try:
            __import__(name)
        except ImportError:
            gone.append(name)
    return gone


def not_run(tool, gone, operation=None):
    return {"tool": tool, "operation": operation, "status": "NOT RUN", "missing": gone,
            "message": "install " + ", ".join(gone) + " to run this operation"}


def clean(value, digits=6):
    """Make a value JSON-safe: numpy scalars and arrays become Python numbers and lists, floats are rounded,
    NaN and infinity become None."""
    try:
        import numpy as np
        if isinstance(value, np.generic):
            value = value.item()
        elif isinstance(value, np.ndarray):
            return clean(value.tolist(), digits)
    except ImportError:
        pass
    if isinstance(value, float):
        return None if not math.isfinite(value) else round(value, digits)
    if isinstance(value, dict):
        return {str(k): clean(v, digits) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v, digits) for v in value]
    return value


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
    text = json.dumps(clean(report), indent=2, sort_keys=True, allow_nan=False) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def load_json(path):
    try:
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
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sequence_digest(frames):
    """SHA-256 over the 8-bit code values of every frame: a content identity for a rendered sequence."""
    import numpy as np
    digest = hashlib.sha256()
    for frame in frames:
        digest.update(np.round(np.clip(frame, 0, 1) * 255).astype(np.uint8).tobytes())
    return digest.hexdigest()


# ---------------------------------------------------------------- portable seeded generator
def hash_u64(*parts):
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
        if n <= 0:
            raise ValueError("n must be positive")
        limit = (1 << 64) - ((1 << 64) % n)
        while True:
            value = self.next_u64()
            if value < limit:
                return value % n

    def normal(self, mean=0.0, sd=1.0):
        u1 = max(self.random(), 1e-300)
        u2 = self.random()
        return mean + sd * math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)

    def normals(self, shape):
        """A numpy array of standard normals filled from this stream (portable: Box-Muller on SplitMix64)."""
        import numpy as np
        count = int(np.prod(shape))
        pairs = (count + 1) // 2
        u = np.array([(self.next_u64() >> 11) * (1.0 / 9007199254740992.0) for _ in range(2 * pairs)])
        u1, u2 = np.maximum(u[0::2], 1e-300), u[1::2]
        radius = np.sqrt(-2.0 * np.log(u1))
        out = np.empty(2 * pairs)
        out[0::2], out[1::2] = radius * np.cos(2 * np.pi * u2), radius * np.sin(2 * np.pi * u2)
        return out[:count].reshape(shape)

    def shuffle(self, items):
        items = list(items)
        for i in range(len(items) - 1, 0, -1):
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]
        return items


def stream(seed, *key):
    """An independent generator for one named purpose, so adding a consumer elsewhere never shifts this one."""
    return Rng(hash_u64(int(seed), *key))


# ---------------------------------------------------------------- images and sequences
def parse_colour(text):
    """'#rgb', '#rrggbb' or 'r,g,b' (0..255 or 0..1) to a float RGB tuple in 0..1."""
    s = str(text).strip()
    if s.startswith("#"):
        s = s[1:]
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if len(s) != 6 or any(c not in "0123456789abcdefABCDEF" for c in s):
            raise ValueError(f"not a colour: {text}")
        return tuple(int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    parts = [float(x) for x in s.split(",")]
    if len(parts) != 3:
        raise ValueError(f"not a colour: {text}")
    return tuple(v / 255.0 if max(parts) > 1.0 else v for v in parts)


def natural_key(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", str(name))]


def to_rgb(array, background=(0.0, 0.0, 0.0)):
    """Float image (h, w, c) or (h, w) in 0..1 to float RGB (h, w, 3); alpha is composited on `background`."""
    import numpy as np
    a = np.asarray(array, dtype=np.float64)
    if a.ndim == 2:
        a = a[..., None]
    c = a.shape[-1]
    if c == 1:
        return np.repeat(a, 3, axis=-1)
    if c == 2:
        grey, alpha = a[..., :1], a[..., 1:]
        return np.repeat(grey * alpha + np.asarray(background)[None, None, :1] * (1 - alpha), 3, axis=-1)
    if c == 4:
        alpha = a[..., 3:4]
        return a[..., :3] * alpha + np.asarray(background, dtype=np.float64)[None, None, :] * (1 - alpha)
    return a[..., :3]


def read_image(path, background=(0.0, 0.0, 0.0)):
    """Decode an image file to float RGB (h, w, 3) in 0..1."""
    import numpy as np
    from PIL import Image
    with Image.open(path) as image:
        mode = image.mode
        if mode in ("I;16", "I;16B", "I;16L", "I"):
            array = np.asarray(image, dtype=np.float64) / 65535.0
        else:
            if mode == "P":
                image = image.convert("RGBA" if "transparency" in image.info else "RGB")
            elif mode not in ("L", "LA", "RGB", "RGBA"):
                image = image.convert("RGBA")
            array = np.asarray(image, dtype=np.float64) / 255.0
    return to_rgb(array, background)


def luma(frame):
    """Rec. 709 luma of the stored code values, shape (h, w)."""
    import numpy as np
    return np.asarray(frame)[..., :3] @ np.array([0.2126, 0.7152, 0.0722])


def to_uint8(frame):
    import numpy as np
    return np.round(np.clip(np.nan_to_num(np.asarray(frame, dtype=np.float64)), 0.0, 1.0) * 255.0).astype(np.uint8)


def png_bytes(frame):
    from PIL import Image
    buffer = io.BytesIO()
    Image.fromarray(to_uint8(frame)).save(buffer, format="PNG")
    return buffer.getvalue()


def write_png(path, frame, force=False, sources=()):
    return write_bytes(path, png_bytes(frame), force, sources)


def list_frames(directory, pattern="*"):
    root = Path(directory)
    if not root.is_dir():
        raise ValueError(f"not a folder: {directory}")
    files = [p for p in root.glob(pattern) if p.suffix.lower() in IMAGE_SUFFIXES]
    return sorted(files, key=lambda p: natural_key(p.name))


def find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


class Sequence:
    """Frames as float RGB arrays plus timing. `durations_ms` has one entry per frame."""

    def __init__(self, frames, fps, durations_ms=None, source=None):
        self.frames = frames
        self.fps = float(fps)
        self.durations_ms = durations_ms or [1000.0 / self.fps] * len(frames)
        self.source = source

    def __len__(self):
        return len(self.frames)

    @property
    def size(self):
        return (self.frames[0].shape[1], self.frames[0].shape[0])

    def info(self):
        return {"source": self.source, "frames": len(self.frames), "size": list(self.size), "fps": round(self.fps, 4),
                "duration_s": round(sum(self.durations_ms) / 1000.0, 4)}


def load_sequence(source, fps=24.0, pattern="*", max_frames=None, background=(0.0, 0.0, 0.0)):
    """Read a folder of images, a GIF, APNG or animated WebP, or (with ffmpeg) a video file as a Sequence."""
    import numpy as np
    from PIL import Image, ImageSequence
    path = Path(source)
    if path.is_dir():
        files = list_frames(path, pattern)
        if not files:
            raise ValueError(f"no image files in {source}")
        if max_frames:
            files = files[:max_frames]
        frames = [read_image(p, background) for p in files]
        durations = None
    elif path.suffix.lower() in ANIMATED_SUFFIXES:
        frames, durations = [], []
        with Image.open(path) as image:
            for frame in ImageSequence.Iterator(image):
                durations.append(float(frame.info.get("duration", 1000.0 / fps)) or 1000.0 / fps)
                frames.append(to_rgb(np.asarray(frame.convert("RGBA"), dtype=np.float64) / 255.0, background))
                if max_frames and len(frames) >= max_frames:
                    break
        if len(frames) == 1:
            durations = None
        elif len(set(durations)) == 1:
            fps = 1000.0 / durations[0]
            durations = None
    elif path.suffix.lower() in VIDEO_SUFFIXES:
        exe = find_ffmpeg()
        if exe is None:
            raise ValueError("reading a video needs ffmpeg on PATH or imageio-ffmpeg installed")
        with tempfile.TemporaryDirectory(prefix="expseq_") as temp:
            command = [exe, "-v", "error", "-i", str(path), "-vf", f"fps={fps}"]
            if max_frames:
                command += ["-frames:v", str(max_frames)]
            subprocess.run(command + [str(Path(temp) / "f_%05d.png")], check=True, timeout=300)
            files = sorted(Path(temp).glob("f_*.png"))
            frames = [read_image(p, background) for p in files]
        durations = None
    elif path.suffix.lower() in IMAGE_SUFFIXES:
        frames, durations = [read_image(path, background)], None
    else:
        raise ValueError(f"cannot read {source}: expected a folder of images, an animated image or a video")
    if not frames:
        raise ValueError(f"no frames in {source}")
    if len({f.shape for f in frames}) != 1:
        raise ValueError("frames must share one size")
    return Sequence(frames, fps, durations, str(path))


def write_frames(directory, frames, prefix="frame_", force=False, sources=()):
    """Write numbered PNG frames. Refuses if any target exists unless `force`. Returns the written paths."""
    root = Path(directory).expanduser().resolve()
    names = [root / f"{prefix}{i:04d}.png" for i in range(len(frames))]
    if not force:
        clash = [p for p in names if p.exists()]
        if clash:
            raise FileExistsError(f"{len(clash)} frame files already exist in {root} (first: {clash[0].name}); pass --force")
    root.mkdir(parents=True, exist_ok=True)
    for path, frame in zip(names, frames):
        write_png(path, frame, force=True, sources=sources)
    return [str(p) for p in names]


def write_gif(path, frames, durations_ms, loop=0, force=False, sources=()):
    """Write an animated GIF with per-frame durations in centiseconds (rounded; 20 ms floor)."""
    from PIL import Image
    images = [Image.fromarray(to_uint8(f)).convert("RGB") for f in frames]
    cs = [max(2, int(round(d / 10.0))) for d in durations_ms]
    buffer = io.BytesIO()
    images[0].save(buffer, format="GIF", save_all=True, append_images=images[1:], duration=[c * 10 for c in cs],
                   loop=loop, disposal=2)
    return write_bytes(path, buffer.getvalue(), force, sources)


# ---------------------------------------------------------------- contact sheets
def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def fit(frame, width, height, nearest=False):
    """Scale a float RGB frame to fit inside width x height (aspect kept) on a mid-grey cell."""
    import numpy as np
    from PIL import Image
    h, w = frame.shape[:2]
    scale = min(width / w, height / h)
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    method = Image.NEAREST if (nearest or scale > 1) else Image.LANCZOS
    resized = np.asarray(Image.fromarray(to_uint8(frame)).resize((nw, nh), method), dtype=np.float64) / 255.0
    cell = np.full((height, width, 3), 0.18)
    y0, x0 = (height - nh) // 2, (width - nw) // 2
    cell[y0:y0 + nh, x0:x0 + nw] = resized
    return cell


def contact_sheet(rows, row_labels=None, col_labels=None, cell=(160, 120), pad=6, label_h=16, left_w=0, nearest=False):
    """Lay out rows of frames as one float image. rows: list of lists of float RGB frames (rows may differ in
    length); row_labels: text left of each row; col_labels: text above each column."""
    import numpy as np
    from PIL import Image, ImageDraw
    cw, ch = cell
    ncols = max(len(r) for r in rows)
    left = left_w if row_labels else 0
    if row_labels and not left:
        left = 118
    top = label_h + pad if col_labels else pad
    width = left + pad + ncols * (cw + pad)
    height = top + len(rows) * (ch + pad)
    sheet = np.full((height, width, 3), 0.10)
    image = Image.fromarray(to_uint8(sheet))
    draw = ImageDraw.Draw(image)
    font = _font(11)
    for c in range(ncols):
        if col_labels and c < len(col_labels):
            draw.text((left + pad + c * (cw + pad), 2), str(col_labels[c])[:int(cw / 6.2)], fill=(230, 230, 230), font=font)
    for r, row in enumerate(rows):
        y = top + r * (ch + pad)
        if row_labels and r < len(row_labels):
            words, line, lines = str(row_labels[r]).split(), "", []
            for w in words:
                if len(line) + len(w) + 1 > max(8, int(left / 6.4)):
                    lines.append(line)
                    line = w
                else:
                    line = (line + " " + w).strip()
            lines.append(line)
            for k, text in enumerate(lines[:6]):
                draw.text((pad, y + 2 + 13 * k), text, fill=(230, 230, 230), font=font)
        for c, frame in enumerate(row):
            x = left + pad + c * (cw + pad)
            cell_array = fit(frame, cw, ch, nearest=nearest)
            image.paste(Image.fromarray(to_uint8(cell_array)), (x, y))
    return np.asarray(image, dtype=np.float64) / 255.0


def pick_indices(count, n):
    """n frame indices spread over `count` frames, always including the first and the last."""
    if n >= count:
        return list(range(count))
    if n <= 1:
        return [0]
    return sorted({int(round(i * (count - 1) / (n - 1))) for i in range(n)})
