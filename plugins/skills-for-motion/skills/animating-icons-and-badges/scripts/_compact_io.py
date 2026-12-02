#!/usr/bin/env python3
"""Internal helpers for Animating Icons and Badges scripts: atomic, overwrite-protected writes and JSON emission.

Import only; this module has no command line.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path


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
    """Write bytes to a temporary sibling, then rename into place."""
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
    """Save a Pillow image atomically. The format comes from save_args or the target suffix."""
    target = _target(path, force, sources)
    fmt = save_args.pop("format", None) or {".png": "PNG", ".gif": "GIF", ".webp": "WEBP",
                                             ".apng": "PNG"}.get(target.suffix.lower())
    if fmt is None:
        raise ValueError(f"cannot infer image format from {target.name}; use .png, .gif or .webp")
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
    """Print JSON to stdout, and also write it to --output when given."""
    text = json.dumps(obj, indent=2, sort_keys=True) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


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
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}")
    return value


def natural_key(path):
    import re
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", Path(path).name)]


def load_frames(media=None, frames_dir=None, pattern="*.png", durations=None, duration_ms=None, manifest=None):
    """Decode a timeline into ([(RGBA image, duration_ms)], info).

    media: an animated GIF/APNG/WebP (or still) file; its own delays and play count are used.
    frames_dir + pattern: naturally sorted stills with durations (list) or one duration_ms each.
    manifest: {"frames": [{"path", "duration_ms"}], "plays": n} with paths relative to the manifest.
    """
    from PIL import Image
    frames, info = [], {}
    if media:
        from badge_media_inspect import inspect_bytes
        container = inspect_bytes(Path(media).read_bytes())
        info = {"source": str(media), "format": container.get("format"), "loop": container.get("loop")}
        with Image.open(media) as image:
            for index in range(getattr(image, "n_frames", 1)):
                image.seek(index)
                delay = image.info.get("duration")
                frames.append((image.convert("RGBA").copy(), float(delay) if delay else 0.0))
        loop = container.get("loop") or {}
        info["plays"] = 0 if loop.get("infinite") else (loop.get("plays") or 1)
        return frames, info
    rows = []
    if manifest:
        data = load_json(manifest)
        base = Path(manifest).parent
        for index, row in enumerate(data.get("frames") or []):
            path = Path(row["path"])
            rows.append((path if path.is_absolute() else base / path, finite(row.get("duration_ms"), f"frames[{index}].duration_ms", minimum=0)))
        info = {"source": str(manifest), "plays": int(data.get("plays", 1))}
    elif frames_dir:
        paths = sorted((p for p in Path(frames_dir).glob(pattern) if p.is_file()), key=natural_key)
        if durations is not None:
            if len(durations) != len(paths):
                raise ValueError(f"{len(durations)} durations for {len(paths)} frames")
            values = [finite(d, "duration", minimum=0) for d in durations]
        elif duration_ms is not None:
            values = [finite(duration_ms, "duration_ms", minimum=0)] * len(paths)
        else:
            raise ValueError("frame folders need durations or duration_ms")
        rows = list(zip(paths, values))
        info = {"source": str(frames_dir), "plays": 1}
    if not rows:
        raise ValueError("no frames: give media, a frame folder or a manifest")
    size = None
    for path, duration in rows:
        with Image.open(path) as image:
            rgba = image.convert("RGBA")
        if size and rgba.size != size:
            raise ValueError(f"{path} is {rgba.size}, other frames are {size}")
        size = rgba.size
        frames.append((rgba, duration))
    return frames, info


def parse_colour(text):
    import re
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(text).strip())
    if not match:
        raise ValueError(f"colour must be #rrggbb, got {text!r}")
    value = match.group(1)
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


SEVERITY = {"PASS": 0, "WARN": 1, "FAIL": 2}


def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def overall(findings):
    return max((f["status"] for f in findings), key=lambda s: SEVERITY[s], default="PASS")
