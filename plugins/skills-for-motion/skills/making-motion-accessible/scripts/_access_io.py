#!/usr/bin/env python3
"""Internal helpers for the Making Motion Accessible scripts.

Import only; this module has no command line. It provides atomic, overwrite-protected writes, JSON
emission, finding records, sRGB maths and a frame reader that turns an animated image, a video (through
ffmpeg) or a folder of stills into a timeline of RGB arrays.
"""
from __future__ import annotations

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

SEVERITY = {"PASS": 0, "NOT RUN": 0, "WARN": 1, "FAIL": 2}


# ---------------------------------------------------------------- output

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
    """Save a Pillow image atomically; the format comes from save_args or the target suffix."""
    target = _target(path, force, sources)
    fmt = save_args.pop("format", None) or {".png": "PNG", ".gif": "GIF", ".webp": "WEBP"}.get(target.suffix.lower())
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
    """Print JSON to stdout and also write it to --output when given."""
    text = json.dumps(obj, indent=2, sort_keys=True, default=_json_default) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def _json_default(value):
    try:
        import numpy as np
        if isinstance(value, np.generic):
            return value.item()
        if isinstance(value, np.ndarray):
            return value.tolist()
    except ImportError:
        pass
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"not JSON serialisable: {type(value).__name__}")


def load_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, (dict, list)):
        raise ValueError("input JSON root must be an object or an array")
    return data


# ---------------------------------------------------------------- findings

def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def overall(findings, floor="PASS"):
    return max([f["status"] for f in findings] + [floor], key=lambda s: SEVERITY[s])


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


def parse_colour(text):
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(text).strip())
    if not match:
        raise ValueError(f"colour must be #rrggbb, got {text!r}")
    value = match.group(1)
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def parse_size(text, name="size"):
    match = re.fullmatch(r"(\d+(?:\.\d+)?)[x,](\d+(?:\.\d+)?)", str(text).strip().lower())
    if not match:
        raise ValueError(f"{name} must look like 1280x800, got {text!r}")
    return float(match.group(1)), float(match.group(2))


def natural_key(path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", Path(path).name)]


# ---------------------------------------------------------------- colour maths

def srgb_to_linear(encoded):
    """sRGB-encoded values in 0..255 (or 0..1 when already scaled) to linear light, numpy or scalar."""
    import numpy as np
    c = np.asarray(encoded, dtype=np.float64)
    if c.size and np.nanmax(c) > 1.0:
        c = c / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(linear):
    import numpy as np
    v = np.clip(np.asarray(linear, dtype=np.float64), 0.0, 1.0)
    return np.where(v <= 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055)


def relative_luminance(rgb):
    """WCAG relative luminance of sRGB values (last axis = R, G, B)."""
    import numpy as np
    lin = srgb_to_linear(rgb)
    return lin @ np.array([0.2126, 0.7152, 0.0722])


# ---------------------------------------------------------------- frames

VIDEO_SUFFIXES = {".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi", ".mpg", ".mpeg", ".ts", ".wmv", ".flv"}
IMAGE_SUFFIXES = {".png", ".apng", ".gif", ".webp", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def find_ffmpeg():
    """Return a path to ffmpeg, or None. Order: FFMPEG environment variable, imageio-ffmpeg, PATH."""
    explicit = os.environ.get("FFMPEG")
    if explicit and Path(explicit).exists():
        return explicit
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return shutil.which("ffmpeg")


def _probe_video(ffmpeg, path):
    """Parse size, frame rate and duration from `ffmpeg -i` (which exits non-zero without an output)."""
    run = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=60)
    text = run.stderr
    stream = re.search(r"Stream #\d+:\d+[^\n]*Video:[^\n]*", text)
    if not stream:
        raise ValueError("ffmpeg found no video stream in " + str(path))
    line = stream.group(0)
    size = re.search(r"(?<![\d.])(\d{2,5})x(\d{2,5})(?![\d])", line)
    fps = re.search(r"([\d.]+) fps", line)
    tbr = re.search(r"([\d.]+) tbr", line)
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    seconds = None
    if duration:
        seconds = int(duration.group(1)) * 3600 + int(duration.group(2)) * 60 + float(duration.group(3))
    rotate = re.search(r"rotate\s*:\s*(-?\d+)", text)
    return {"width": int(size.group(1)), "height": int(size.group(2)),
            "fps": float(fps.group(1)) if fps else (float(tbr.group(1)) if tbr else None),
            "tbr": float(tbr.group(1)) if tbr else None, "duration_s": seconds,
            "rotate": int(rotate.group(1)) if rotate else 0}


class Timeline:
    """A decoded timeline: info plus a generator of (start_ms, duration_ms, rgba uint8 array at analysis size)."""

    def __init__(self, info, frames):
        self.info = info
        self._frames = frames

    def __iter__(self):
        return iter(self._frames)


def open_timeline(source, fps=None, durations=None, pattern="*.png", analysis_width=None, max_frames=None,
                  start_ms=0.0, end_ms=None):
    """Open a media file or a folder of stills as a Timeline.

    source: animated GIF/APNG/WebP, a still, a video file (needs ffmpeg), or a folder of stills with fps or durations.
    analysis_width: scale frames to this width (box filter) before analysis; height keeps the aspect ratio.
    Returned frames are RGBA so alpha can be composited over the review backgrounds.
    """
    import numpy as np
    from PIL import Image
    src = Path(source)
    if not src.exists():
        raise FileNotFoundError(f"input does not exist: {src}")
    info = {"source": str(src), "notes": []}

    def scale(image):
        if analysis_width and image.width > analysis_width:
            height = max(1, round(image.height * analysis_width / image.width))
            return image.resize((int(analysis_width), height), Image.BOX)
        return image

    if src.is_dir() or src.suffix.lower() in VIDEO_SUFFIXES:
        if src.is_dir():
            paths = sorted((p for p in src.glob(pattern) if p.is_file()), key=natural_key)
            if not paths:
                raise ValueError(f"no frames match {pattern} in {src}")
            if durations is not None:
                if len(durations) != len(paths):
                    raise ValueError(f"{len(durations)} durations for {len(paths)} frames")
                dur = [finite(d, "duration", minimum=0.001) for d in durations]
            elif fps:
                dur = [1000.0 / finite(fps, "fps", minimum=0.001)] * len(paths)
            else:
                raise ValueError("a frame folder needs --fps or --durations")
            with Image.open(paths[0]) as first:
                size = first.size
            shown = scale(Image.new("RGBA", size))
            info.update(format="frames", source_size=list(size), analysis_size=list(shown.size), frame_count=len(paths),
                        plays=1, fps=1000.0 * len(dur) / sum(dur))

            def folder_frames():
                t = 0.0
                for path, d in zip(paths, dur):
                    if t + d > start_ms and (end_ms is None or t < end_ms):
                        with Image.open(path) as image:
                            rgba = image.convert("RGBA")
                            if rgba.size != size:
                                raise ValueError(f"{path.name} is {rgba.size}, the first frame is {size}")
                            yield t, d, np.asarray(scale(rgba), dtype=np.uint8)
                    t += d
            return Timeline(info, folder_frames())
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("ffmpeg not found; set FFMPEG or install imageio-ffmpeg (video input NOT RUN)")
        probe = _probe_video(ffmpeg, src)
        width, height = probe["width"], probe["height"]
        if abs(probe["rotate"]) in (90, 270):
            width, height = height, width
        out_w = int(min(width, analysis_width)) if analysis_width else width
        out_w -= out_w % 2
        out_h = max(2, round(height * out_w / width))
        out_h -= out_h % 2
        video_fps = fps or probe["fps"]
        if not video_fps:
            raise ValueError("ffmpeg did not report a frame rate; pass --fps")
        if probe["tbr"] and probe["fps"] and abs(probe["tbr"] - probe["fps"]) / probe["fps"] > 0.02 and not fps:
            info["notes"].append("the container reports different average and nominal frame rates (possibly variable "
                                 "frame rate); timing assumes constant %.3f fps; pass --fps or re-encode to constant rate" % video_fps)
        info.update(format="video", source_size=[width, height], analysis_size=[out_w, out_h], fps=video_fps,
                    plays=1, duration_s=probe["duration_s"])

        def video_frames():
            command = [ffmpeg, "-v", "error", "-nostdin", "-i", str(src), "-an", "-sn",
                       "-vf", f"fps={video_fps},scale={out_w}:{out_h}:flags=area", "-pix_fmt", "rgb24",
                       "-f", "rawvideo", "-"]
            proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            size = out_w * out_h * 3
            index = 0
            step = 1000.0 / video_fps
            try:
                while True:
                    raw = proc.stdout.read(size)
                    if len(raw) < size:
                        break
                    t = index * step
                    index += 1
                    if t + step <= start_ms:
                        continue
                    if end_ms is not None and t >= end_ms:
                        break
                    if max_frames and index > max_frames:
                        break
                    rgb = np.frombuffer(raw, dtype=np.uint8).reshape(out_h, out_w, 3)
                    alpha = np.full((out_h, out_w, 1), 255, dtype=np.uint8)
                    yield t, step, np.concatenate([rgb, alpha], axis=2)
            finally:
                proc.kill()
                proc.wait()
        return Timeline(info, video_frames())
    # a single image file: animated GIF, APNG, WebP or a still
    image = Image.open(src)
    count = getattr(image, "n_frames", 1)
    loop = image.info.get("loop")
    plays = 0 if loop == 0 and count > 1 else (loop + 1 if isinstance(loop, int) and loop > 0 else 1)
    shown = scale(image.convert("RGBA"))
    info.update(format=(image.format or src.suffix.lstrip(".")).lower(), source_size=list(image.size),
                analysis_size=list(shown.size), frame_count=count, plays=plays)

    def image_frames():
        t = 0.0
        for index in range(count):
            image.seek(index)
            d = image.info.get("duration")
            d = float(d) if d else (1000.0 / fps if fps else 100.0)
            if t + d > start_ms and (end_ms is None or t < end_ms):
                yield t, d, np.asarray(scale(image.convert("RGBA")), dtype=np.uint8)
            t += d
        image.close()
    return Timeline(info, image_frames())


def composite_over(rgba, background):
    """Composite an RGBA uint8 array over an (r, g, b) background; returns an RGB uint8 array."""
    import numpy as np
    if rgba.dtype == np.uint8 and rgba[..., 3].min() == 255:
        return np.ascontiguousarray(rgba[..., :3])  # opaque: the background cannot show
    alpha = rgba[..., 3:4].astype(np.float64) / 255.0
    rgb = rgba[..., :3].astype(np.float64)
    bg = np.array(background, dtype=np.float64)
    return np.rint(rgb * alpha + bg * (1.0 - alpha)).astype(np.uint8)
