"""Shared helpers for coordinate-motion's scripts: media probing, exact rates, timecode,
frame reading, findings and safe writes. Imported by the public scripts; never run directly."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mxf", ".ts"}
AUDIO_EXT = {".wav", ".aif", ".aiff", ".mp3", ".aac", ".m4a", ".flac", ".ogg", ".opus"}
ANIM_EXT = {".gif", ".webp", ".png", ".apng"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


# ---------------------------------------------------------------- findings and output
def finding(status, code, message, **data):
    out = {"status": status, "code": code, "message": message}
    out.update({k: v for k, v in data.items() if v is not None})
    return out


def overall(findings):
    states = {f["status"] for f in findings}
    for s in ("FAIL", "WARN", "PASS"):
        if s in states:
            return s
    return "NOT RUN" if states else "PASS"


def emit(report, output=None, force=False, inputs=()):
    text = json.dumps(report, indent=2, ensure_ascii=False, default=str)
    print(text)
    if output:
        write_text(output, text + "\n", force=force, inputs=inputs)


def write_text(path, text, force=False, inputs=()):
    path = Path(path)
    guard(path, force, inputs)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def guard(path, force=False, inputs=()):
    """Refuse to replace an existing file without --force, and never write over an input."""
    path = Path(path).resolve()
    for i in inputs:
        if i and Path(i).resolve() == path:
            raise ValueError(f"refusing to write over the input {path}")
    if path.exists() and not force:
        raise ValueError(f"{path} exists; pass --force to replace it")


def fail_report(tool, exc):
    return {"tool": tool, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}


# ---------------------------------------------------------------- external tools
def tool_path(name):
    env = os.environ.get(name.upper())
    if env and Path(env).exists():
        return env
    found = shutil.which(name)
    if found:
        return found
    if name == "ffmpeg":
        try:
            import imageio_ffmpeg  # type: ignore
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            return None
    return None


def need(name):
    path = tool_path(name)
    if not path:
        raise RuntimeError(f"{name} not found on PATH (or ${name.upper()}); this check is NOT RUN without it")
    return path


def missing_tools(*names):
    """The names among `names` that tool_path cannot find. imageio-ffmpeg supplies ffmpeg but not ffprobe,
    so a self-test that decodes video must check both before taking its video path."""
    return [n for n in names if not tool_path(n)]


def run(cmd, binary=False, check=True):
    r = subprocess.run(cmd, capture_output=True, text=not binary)
    if check and r.returncode != 0:
        err = r.stderr if not binary else r.stderr.decode("utf-8", "replace")
        raise RuntimeError(f"{Path(cmd[0]).name} failed: {err.strip()[-600:]}")
    return r


# ---------------------------------------------------------------- rates and timecode
def frac(value):
    """'30000/1001', '25', 29.97 or a Fraction to an exact Fraction (0 when unknown)."""
    if value is None:
        return Fraction(0)
    if isinstance(value, Fraction):
        return value
    s = str(value).strip()
    if not s or s in ("0/0", "N/A"):
        return Fraction(0)
    if "/" in s:
        n, d = s.split("/", 1)
        return Fraction(int(n), int(d)) if int(d) else Fraction(0)
    f = Fraction(s).limit_denominator(1001000)
    for exact in (Fraction(24000, 1001), Fraction(30000, 1001), Fraction(60000, 1001), Fraction(120000, 1001)):
        if abs(f - exact) < Fraction(1, 2000):
            return exact
    return f


def rate_label(rate):
    rate = frac(rate)
    if not rate:
        return "unknown"
    return f"{float(rate):.3f}".rstrip("0").rstrip(".") + (f" ({rate.numerator}/{rate.denominator})" if rate.denominator != 1 else "")


def is_drop_rate(rate):
    return frac(rate) in (Fraction(30000, 1001), Fraction(60000, 1001))


def timecode(frame, rate, drop=None):
    """Frame number to SMPTE timecode; drop-frame by default at 29.97 and 59.94."""
    rate = frac(rate)
    if not rate:
        return f"f{frame}"
    drop = is_drop_rate(rate) if drop is None else drop
    nominal = round(rate)
    frame = int(frame)
    if drop:
        dropped = 2 if nominal == 30 else 4
        per_10min = nominal * 600 - dropped * 9
        per_min = nominal * 60 - dropped
        tens, rem = divmod(frame, per_10min)
        frame += dropped * 9 * tens + (dropped * ((rem - dropped) // per_min) if rem > dropped else 0)
    ff = frame % nominal
    s = frame // nominal
    sep = ";" if drop else ":"
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}{sep}{ff:02d}"


def time_to_frame(seconds, rate):
    return int(round(Fraction(str(seconds)) * frac(rate)))


def parse_time(value, rate):
    """A moment to a frame index: 132 or 'f132' or '132f' (frames), '4.2s' or 4.2 as a float string
    with a decimal point (seconds), or SMPTE 'HH:MM:SS:FF' / 'HH:MM:SS;FF' (drop-frame)."""
    rate = frac(rate)
    s = str(value).strip()
    if s.startswith("f") and s[1:].isdigit():
        return int(s[1:])
    if s.endswith("f") and s[:-1].isdigit():
        return int(s[:-1])
    if s.isdigit():
        return int(s)
    if not rate:
        raise ValueError(f"{value!r} needs a frame rate (give --rate)")
    if ":" in s or ";" in s:
        drop = ";" in s
        parts = [int(p) for p in s.replace(";", ":").split(":")]
        while len(parts) < 4:
            parts.insert(0, 0)
        hh, mm, ss, ff = parts
        nominal = round(rate)
        if ff >= nominal:
            raise ValueError(f"{value!r}: frame field {ff} is not below {nominal}")
        frame = (hh * 3600 + mm * 60 + ss) * nominal + ff
        if drop:
            dropped = 2 if nominal == 30 else 4
            minutes = hh * 60 + mm
            frame -= dropped * (minutes - minutes // 10)
        return frame
    return time_to_frame(s[:-1] if s.endswith("s") else s, rate)


def frame_to_time(frame, rate):
    rate = frac(rate)
    return float(Fraction(int(frame)) / rate) if rate else 0.0


# ---------------------------------------------------------------- media kinds and probing
def media_kind(path):
    p = Path(path)
    if p.is_dir():
        return "sequence"
    ext = p.suffix.lower()
    if ext == ".svg":
        return "svg"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in (".gif", ".webp", ".apng", ".png"):
        try:
            from PIL import Image
            with Image.open(p) as im:
                return "animated" if getattr(im, "n_frames", 1) > 1 else "image"
        except Exception:
            return "image"
    if ext in IMAGE_EXT:
        return "image"
    return "video"  # let ffprobe decide


def ffprobe(path):
    exe = need("ffprobe")
    r = run([exe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    return json.loads(r.stdout or "{}")


def video_timing(path, stream_index=0):
    """Exact frame count and variable-frame-rate test from packet timestamps."""
    exe = need("ffprobe")
    r = run([exe, "-v", "error", "-select_streams", f"v:{stream_index}", "-show_entries", "packet=pts",
             "-of", "csv=p=0", str(path)])
    pts = sorted(int(x) for x in r.stdout.split() if x.strip().lstrip("-").isdigit())
    if len(pts) < 3:
        return {"frames": len(pts), "vfr": False, "deltas": {}}
    deltas = [b - a for a, b in zip(pts, pts[1:])]
    counts = {}
    for d in deltas:
        counts[d] = counts.get(d, 0) + 1
    median = sorted(deltas)[len(deltas) // 2]
    off = [d for d in deltas if abs(d - median) > max(1, median // 50)]
    return {"frames": len(pts), "vfr": len(off) > max(1, len(deltas) // 200),
            "irregular_intervals": len(off), "deltas": dict(sorted(counts.items(), key=lambda kv: -kv[1])[:5])}


def image_sequence(folder):
    files = sorted([p for p in Path(folder).iterdir() if p.suffix.lower() in IMAGE_EXT and p.is_file()],
                   key=lambda p: natural_key(p.name))
    return files


def natural_key(name):
    import re
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def media_summary(path):
    """Size, exact rate and frame count for any frame source (video, animated image, sequence)."""
    kind = media_kind(path)
    if kind == "video":
        info = ffprobe(path)
        v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
        if not v:
            raise ValueError(f"{path} has no video stream")
        rate = frac(v.get("avg_frame_rate")) or frac(v.get("r_frame_rate"))
        timing = video_timing(path)
        return {"kind": kind, "width": int(v["width"]), "height": int(v["height"]), "rate": rate,
                "frames": timing["frames"] or int(v.get("nb_frames") or 0), "vfr": timing["vfr"]}
    if kind == "animated":
        from PIL import Image, ImageSequence
        with Image.open(path) as im:
            durs = [fr.info.get("duration", im.info.get("duration", 100)) or 100 for fr in ImageSequence.Iterator(im)]
            w, h = im.size
        mean = sum(durs) / len(durs)
        return {"kind": kind, "width": w, "height": h, "rate": frac(1000 / mean), "frames": len(durs),
                "durations_ms": durs, "vfr": len(set(durs)) > 1}
    if kind == "sequence":
        files = image_sequence(path)
        if not files:
            raise ValueError(f"{path} holds no images")
        from PIL import Image
        with Image.open(files[0]) as im:
            w, h = im.size
        return {"kind": kind, "width": w, "height": h, "rate": Fraction(0), "frames": len(files), "files": files, "vfr": False}
    if kind == "image":
        from PIL import Image
        with Image.open(path) as im:
            w, h = im.size
        return {"kind": kind, "width": w, "height": h, "rate": Fraction(0), "frames": 1, "vfr": False}
    raise ValueError(f"{path} is not a frame source ({kind})")


# ---------------------------------------------------------------- frame reading
def iter_gray(path, width=160, rate=None):
    """Yield (index, HxW uint8 array) for every frame, scaled to `width`, for analysis."""
    import numpy as np
    s = media_summary(path)
    height = max(2, int(round(s["height"] * width / s["width"] / 2)) * 2)
    if s["kind"] == "video":
        exe = need("ffmpeg")
        cmd = [exe, "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf", f"scale={width}:{height}:flags=area,format=gray",
               "-f", "rawvideo", "-fps_mode", "passthrough", "-"]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        size = width * height
        i = 0
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield i, np.frombuffer(buf, np.uint8).reshape(height, width)
            i += 1
        proc.wait()
        return
    from PIL import Image, ImageSequence
    if s["kind"] == "animated":
        with Image.open(path) as im:
            for i, fr in enumerate(ImageSequence.Iterator(im)):
                yield i, np.asarray(fr.convert("L").resize((width, height), Image.BOX))
        return
    if s["kind"] == "sequence":
        for i, f in enumerate(s["files"]):
            with Image.open(f) as im:
                yield i, np.asarray(im.convert("L").resize((width, height), Image.BOX))
        return
    with Image.open(path) as im:
        yield 0, np.asarray(im.convert("L").resize((width, height), Image.BOX))


def iter_rgba(path):
    """Yield (index, HxWx4 uint8 RGBA, straight alpha as stored) for every frame. VP8/VP9 are decoded with
    libvpx, because ffmpeg's native VP9 decoder drops the alpha plane."""
    import numpy as np
    s = media_summary(path)
    w, h = s["width"], s["height"]
    if s["kind"] == "video":
        exe = need("ffmpeg")
        info = ffprobe(path)
        v = next(x for x in info["streams"] if x.get("codec_type") == "video")
        dec = {"vp9": ["-c:v", "libvpx-vp9"], "vp8": ["-c:v", "libvpx"]}.get(v.get("codec_name"), [])
        matrix = v.get("color_space") if v.get("color_space") in ("bt709", "bt470bg", "smpte170m", "bt2020nc") else "bt709"
        vf = f"scale=in_color_matrix={matrix}:in_range={'pc' if v.get('color_range') == 'pc' else 'tv'},format=rgba"
        if v.get("pix_fmt", "").startswith(("rgb", "bgr", "argb", "abgr", "gbr", "pal8")):
            vf = "format=rgba"
        proc = subprocess.Popen([exe, "-v", "error", *dec, "-i", str(path), "-map", "0:v:0", "-vf", vf,
                                 "-fps_mode", "passthrough", "-f", "rawvideo", "-"], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        size = w * h * 4
        i = 0
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield i, np.frombuffer(buf, np.uint8).reshape(h, w, 4)
            i += 1
        proc.wait()
        return
    from PIL import Image, ImageSequence
    if s["kind"] == "animated":
        with Image.open(path) as im:
            for i, fr in enumerate(ImageSequence.Iterator(im)):
                yield i, np.asarray(fr.convert("RGBA"))
        return
    files = s["files"] if s["kind"] == "sequence" else [Path(path)]
    for i, f in enumerate(files):
        with Image.open(f) as im:
            yield i, np.asarray(im.convert("RGBA"))


def frames_at(path, indices, width=None):
    """Exact frames by index, as RGB PIL images, in the order asked."""
    from PIL import Image, ImageSequence
    s = media_summary(path)
    wanted = sorted(set(int(i) for i in indices if 0 <= int(i) < max(1, s["frames"])))
    out = {}
    if s["kind"] == "video" and wanted:
        exe = need("ffmpeg")
        sel = "+".join(f"eq(n\\,{i})" for i in wanted)
        vf = f"select='{sel}'" + (f",scale={width}:-2:flags=lanczos" if width else "")
        r = run([exe, "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf", vf, "-fps_mode", "passthrough",
                 "-f", "image2pipe", "-vcodec", "png", "-"], binary=True)
        import io
        data, pos, imgs = r.stdout, 0, []
        sig = b"\x89PNG\r\n\x1a\n"
        starts = []
        while True:
            k = data.find(sig, pos)
            if k < 0:
                break
            starts.append(k)
            pos = k + 8
        for a, b in zip(starts, starts[1:] + [len(data)]):
            imgs.append(Image.open(io.BytesIO(data[a:b])).convert("RGB"))
        for i, im in zip(wanted, imgs):
            out[i] = im
    elif s["kind"] == "animated":
        with Image.open(path) as im:
            for i, fr in enumerate(ImageSequence.Iterator(im)):
                if i in wanted:
                    out[i] = fr.convert("RGB").copy()
    elif s["kind"] == "sequence":
        for i in wanted:
            out[i] = Image.open(s["files"][i]).convert("RGB")
    elif s["kind"] == "image":
        out[0] = Image.open(path).convert("RGB")
    if width:
        out = {i: (im if im.width == width else im.resize((width, max(1, round(im.height * width / im.width))), Image.LANCZOS))
               for i, im in out.items()}
    return [out[i] for i in indices if int(i) in out]


def font(size=14):
    from PIL import ImageFont
    for name in ("DejaVuSansMono.ttf", "DejaVuSans.ttf", "Arial.ttf", "Menlo.ttc", "consola.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def ensure_dir_on_path(file):
    """Put the calling script's folder first on sys.path, so sibling imports work under -I and -m."""
    d = str(Path(file).resolve().parent)
    if d not in sys.path:
        sys.path.insert(0, d)
