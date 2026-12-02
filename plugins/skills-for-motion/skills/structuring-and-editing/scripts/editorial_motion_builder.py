#!/usr/bin/env python3
"""Build editorial artefacts from real frames and timings: an animatic, a reel, a cut-rhythm schedule and a
storyboard sheet.

Commands
  animatic    shots (image or folder of frames, duration or frames, transition_in) to an animated GIF, and
              optionally an MP4, with every duration rounded once from exact cumulative time and the result
              read back and compared with the plan
  reel        stills and finished scenes (images, GIF/APNG/WebP, folders of frames) in order, with explicit holds
              and transitions, canvases normalised, a closing transition only when the reel is meant to repeat
  cut-rhythm  durations for N shots over a total from an editorial pattern (even, accelerando, decelerando,
              pulse, arc), in seconds and in frames, ready for animatic_timing.py and the animatic command
  storyboard  numbered contact sheet of frames, optionally labelled with each shot's length and timecode

A dissolve or dip occupies the head of the incoming shot, as an editor's transition does, so shot lengths do
not change. Output files are never written over an existing file without --force, and never over an input.
Pillow is required; MP4 output also needs ffmpeg and is reported NOT RUN without it.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

from _narrative_io import (InputError, emit, finding, frames_to_tc, guard_output, load_json, main_guard, number, parse_rate,
                           quantise_cumulative, snap, status_of, write_bytes_atomic, write_text_atomic, ensure_object)
from _schema_check import require_valid

TOOL = "editorial_motion_builder"
IMG_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif"}


def pil():
    try:
        from PIL import Image, ImageDraw, ImageOps, ImageSequence
        return Image, ImageDraw, ImageOps, ImageSequence
    except Exception as exc:
        raise InputError("this command needs Pillow (NOT RUN without it)") from exc


def fit(im, size, pad):
    Image, _, ImageOps, _ = pil()
    im = im.convert("RGB")
    im = ImageOps.contain(im, size, Image.LANCZOS)
    canvas = Image.new("RGB", size, pad)
    canvas.paste(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
    return canvas


def load_visual(path: str, base: Path, size, pad, fps: Fraction, notes: list[str]):
    """Return (frames [(RGB image, frame_count_or_ms)], native_size, kind). Stills return one image with None."""
    Image, _, _, ImageSequence = pil()
    p = Path(path)
    if not p.is_absolute():
        p = base / p
    if p.is_dir():
        files = sorted(f for f in p.iterdir() if f.suffix.lower() in IMG_EXT)
        if not files:
            raise InputError(f"no frames in {p}")
        with Image.open(files[0]) as first:
            native = first.size
        return [(fit(Image.open(f), size, pad), 1) for f in files], native, "frames"
    if not p.exists():
        raise InputError(f"missing image: {p}")
    with Image.open(p) as im:
        native = im.size
        n = getattr(im, "n_frames", 1)
        if n > 1:
            out = []
            for fr in ImageSequence.Iterator(im):
                ms = float(fr.info.get("duration", 100) or 100)
                out.append((fit(fr.copy(), size, pad), max(1, round(ms / 1000.0 * float(fps)))))
            return out, native, "animated"
        return [(fit(im.copy(), size, pad), None)], native, "still"


def blend(a, b, t):
    Image, _, _, _ = pil()
    return Image.blend(a, b, t)


def build_exposures(segments, fps: Fraction, size, pad, loop_back=None):
    """segments: [{frames, count, transition_in:{type,frames}}] -> [(image, frame_count)], total frames, notes."""
    Image, _, _, _ = pil()
    out: list[tuple] = []
    black = Image.new("RGB", size, (0, 0, 0))
    for si, seg in enumerate(segments):
        imgs = seg["frames"]
        total = seg["count"]
        tr = seg.get("transition_in") or {}
        ty = (tr.get("type") or "cut").lower()
        tf = int(tr.get("frames", 0)) if ty != "cut" and si > 0 else 0
        tf = min(tf, max(0, total - 1))
        head_used = 0
        if tf and out:
            prev = out[-1][0]
            first = imgs[0][0]
            for k in range(tf):
                u = (k + 1) / (tf + 1)
                if ty == "dip":
                    img = blend(prev, black, min(1.0, u * 2)) if u <= 0.5 else blend(black, first, (u - 0.5) * 2)
                else:
                    img = blend(prev, first, u)
                out.append((img, 1))
            head_used = tf
        remaining = total - head_used
        if all(c is None for _, c in imgs) or len(imgs) == 1:
            out.append((imgs[0][0], remaining))
        else:
            counts = [c or 1 for _, c in imgs]
            left = remaining
            for (im, _), c in zip(imgs, counts):
                if left <= 0:
                    break
                take = min(c, left)
                out.append((im, take))
                left -= take
            if left > 0:
                out.append((imgs[-1][0], left))
    return out


def write_gif(exposures, fps: Fraction, path: Path, loop: bool) -> dict:
    Image, _, _, _ = pil()
    # merge consecutive identical objects, then round each boundary to a centisecond once from exact time
    frames_ms = [Fraction(n) * 1000 / fps for _, n in exposures]
    edges, acc = [Fraction(0)], Fraction(0)
    for ms in frames_ms:
        acc += ms
        edges.append(acc)
    cs = [int(math.floor(e / 10 + Fraction(1, 2))) for e in edges]
    durs = [max(2, (cs[i + 1] - cs[i])) * 10 for i in range(len(exposures))]
    imgs = [e[0].convert("P", palette=Image.ADAPTIVE, colors=255) for e in exposures]
    tmp = path.with_name(path.name + ".part")
    kw = {"save_all": True, "append_images": imgs[1:], "duration": durs, "optimize": False, "disposal": 1}
    if loop:
        kw["loop"] = 0
    imgs[0].save(tmp, format="GIF", **kw)
    data = tmp.read_bytes()
    tmp.unlink()
    write_bytes_atomic(path, data)
    return {"planned_ms": float(sum(frames_ms)), "written_delays_ms": durs}


def read_back_gif(path: Path):
    Image, _, _, ImageSequence = pil()
    with Image.open(path) as im:
        ds = [int(f.info.get("duration", 0)) for f in ImageSequence.Iterator(im)]
        return len(ds), sum(ds), ds


def write_mp4(exposures, fps: Fraction, path: Path, ffmpeg: str) -> None:
    w, h = exposures[0][0].size
    w2, h2 = w // 2 * 2, h // 2 * 2
    tmp = path.with_name(path.name + ".part.mp4")
    cmd = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{fps.numerator}/{fps.denominator}", "-i", "-",
           "-vf", f"crop={w2}:{h2}:0:0", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(tmp)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for im, n in exposures:
            raw = im.convert("RGB").tobytes()
            for _ in range(n):
                proc.stdin.write(raw)
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        if tmp.exists():
            tmp.unlink()
        raise InputError("ffmpeg failed to encode the MP4")
    data = tmp.read_bytes()
    tmp.unlink()
    write_bytes_atomic(path, data)


def find_ffmpeg() -> str | None:
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def draw_label(img, text):
    _, ImageDraw, _, _ = pil()
    d = ImageDraw.Draw(img)
    d.rectangle((0, img.height - 24, img.width, img.height), fill=(0, 0, 0))
    d.text((8, img.height - 18), text, fill=(255, 255, 255))
    return img


def plan_frames(shots, fps: Fraction) -> list[int]:
    """Frames per shot by rounding each cumulative boundary once."""
    starts, cursor = [], 0.0
    spans = []
    for i, s in enumerate(shots):
        if "start" in s and "end" in s:
            a, b = float(s["start"]), float(s["end"])
        elif "frames" in s:
            a = float(s["start"]) if "start" in s else cursor
            b = a + float(Fraction(s["frames"]) / fps)
        elif "duration" in s:
            a = float(s["start"]) if "start" in s else cursor
            b = a + float(s["duration"])
        else:
            raise InputError(f"shots[{i}]: give start and end, a duration, or frames")
        if b <= a:
            raise InputError(f"shots[{i}]: ends at {b} s, not after its start {a} s")
        spans.append((a, b))
        cursor = b
    edges = [snap(a, fps) for a, _ in spans] + [snap(spans[-1][1], fps)]
    for i in range(len(spans) - 1):
        if snap(spans[i][1], fps) != edges[i + 1]:
            edges[i + 1] = snap(spans[i][1], fps)
    counts = [max(1, snap(b, fps) - snap(a, fps)) for a, b in spans]
    return counts


def cmd_animatic(a) -> dict:
    spec = ensure_object(load_json(a.input))
    require_valid(spec, "animatic-shots.schema.json")
    fps = parse_rate(a.fps or spec.get("fps") or 12)
    size = (a.width, a.height)
    pad = tuple(int(x) for x in a.pad.split(","))
    out = guard_output(a.output, a.force, [a.input])
    vout = guard_output(a.video, a.force, [a.input]) if a.video else None
    counts = plan_frames(spec["shots"], fps)
    base = Path(a.input).parent
    segs, notes = [], []
    for s, n in zip(spec["shots"], counts):
        src = s.get("image") or s.get("frames_dir")
        if not src:
            raise InputError(f"shot {s.get('id', '?')}: needs image or frames_dir")
        frames, native, kind = load_visual(src, base, size, pad, fps, notes)
        if kind == "frames":
            frames = [(im, 1) for im, _ in frames]
        tr = s.get("transition_in") or {}
        seg = {"frames": frames, "count": n, "transition_in": {"type": tr.get("type", "cut"), "frames": snap(float(tr.get("duration", 0)), fps)}}
        if a.labels:
            lab = f"{s.get('label') or s.get('id', '')}  {n}f"
            seg["frames"] = [(draw_label(im.copy(), lab), c) for im, c in frames]
        segs.append(seg)
    exp = build_exposures(segs, fps, size, pad)
    total = sum(n for _, n in exp)
    rep = write_gif(exp, fps, out, a.loop)
    count, ms, delays = read_back_gif(out)
    planned = total * 1000.0 / float(fps)
    findings = []
    if abs(ms - planned) > 10.0:
        findings.append(finding("WARN", "gif-duration-differs", f"the GIF plays {ms} ms against {planned:.1f} ms planned", "GIF delays are whole centiseconds; use the MP4 for frame-exact timing."))
    if any(d < 20 for d in delays):
        findings.append(finding("WARN", "short-gif-delay", "some delays are under 20 ms, which browsers raise", "Use a lower --fps, or the MP4."))
    video = None
    if vout:
        ff = find_ffmpeg()
        if ff:
            write_mp4(exp, fps, vout, ff)
            video = str(vout)
        else:
            findings.append(finding("WARN", "mp4-not-run", "ffmpeg was not found, so no MP4 was written (NOT RUN)", "Install ffmpeg or omit --video."))
    schedule, cursor = [], 0
    for s, n in zip(spec["shots"], counts):
        schedule.append({"id": s.get("id", ""), "start_frame": cursor, "end_frame": cursor + n, "frames": n, "start_tc": frames_to_tc(cursor, fps)})
        cursor += n
    return {"tool": TOOL, "command": "animatic", "status": status_of(findings), "output": str(out), "video": video, "fps": str(fps), "canvas": list(size), "shots": len(counts),
            "total_frames": total, "planned_ms": round(planned, 1), "gif_frames": count, "gif_ms": ms, "gif_delays_ms": delays[:40], "schedule": schedule, "findings": findings}


def cmd_reel(a) -> dict:
    spec = ensure_object(load_json(a.input))
    items = spec.get("items")
    if not isinstance(items, list) or not items:
        raise InputError("items must be a non-empty array")
    fps = parse_rate(a.fps or spec.get("fps") or 12)
    Image, _, _, _ = pil()
    base = Path(a.input).parent
    out = guard_output(a.output, a.force, [a.input])
    vout = guard_output(a.video, a.force, [a.input]) if a.video else None
    pad = tuple(int(x) for x in a.pad.split(","))
    if a.canvas:
        w, h = (int(x) for x in a.canvas.lower().split("x"))
    else:
        first = items[0]["path"]
        fp = Path(first) if Path(first).is_absolute() else base / first
        if fp.is_dir():
            fp = sorted(f for f in fp.iterdir() if f.suffix.lower() in IMG_EXT)[0]
        with Image.open(fp) as im0:
            w, h = im0.size
    size = (w // 2 * 2, h // 2 * 2)
    segs, findings, natives = [], [], []
    for i, it in enumerate(items):
        frames, native, kind = load_visual(it["path"], base, size, pad, fps, [])
        natives.append({"path": it["path"], "native": list(native), "kind": kind})
        if native != size and (native[0] / native[1]) != (size[0] / size[1]):
            findings.append(finding("WARN", "canvas-mismatch", f"{it['path']}: {native[0]}x{native[1]} is not the reel's {size[0]}x{size[1]} aspect, so it is padded", "Re-export at the reel's canvas, or choose the canvas deliberately."))
        if kind == "still":
            hold = snap(float(it.get("hold", 2.0)), fps)
            count = max(1, hold)
        else:
            count = sum(c or 1 for _, c in frames)
            if it.get("hold") is not None:
                count = max(count, snap(float(it["hold"]), fps))
        tr = it.get("transition_in") or {}
        segs.append({"frames": frames, "count": count, "transition_in": {"type": tr.get("type", "cut"), "frames": snap(float(tr.get("duration", 0)), fps)}})
    repeat = bool(spec.get("repeat", False))
    closing = spec.get("closing_transition")
    if closing and not repeat:
        findings.append(finding("WARN", "closing-transition-ignored", "closing_transition is set but repeat is false, so no return to the first scene was built", "Set repeat to true only when the reel loops."))
    exp = build_exposures(segs, fps, size, pad)
    if repeat and closing:
        tf = snap(float(closing.get("duration", 0)), fps)
        ty = (closing.get("type") or "dissolve").lower()
        first_img = segs[0]["frames"][0][0]
        last = exp[-1][0]
        for k in range(tf):
            u = (k + 1) / (tf + 1)
            exp.append((blend(last, first_img, u), 1))
    total = sum(n for _, n in exp)
    wr = write_gif(exp, fps, out, repeat)
    count, ms, delays = read_back_gif(out)
    planned = total * 1000.0 / float(fps)
    if abs(ms - planned) > 10:
        findings.append(finding("WARN", "gif-duration-differs", f"the GIF plays {ms} ms against {planned:.1f} ms planned", "GIF delays are whole centiseconds; use the MP4 for frame-exact timing."))
    video = None
    if vout:
        ff = find_ffmpeg()
        if ff:
            write_mp4(exp, fps, vout, ff)
            video = str(vout)
        else:
            findings.append(finding("WARN", "mp4-not-run", "ffmpeg was not found, so no MP4 was written (NOT RUN)", "Install ffmpeg or omit --video."))
    return {"tool": TOOL, "command": "reel", "status": status_of(findings), "output": str(out), "video": video, "fps": str(fps), "canvas": list(size), "items": natives,
            "repeat": repeat, "closing_transition_built": bool(repeat and closing), "total_frames": total, "planned_ms": round(planned, 1), "gif_frames": count, "gif_ms": ms, "findings": findings}


def cmd_rhythm(a) -> dict:
    n = a.shots
    if n < 1:
        raise InputError("shots must be positive")
    if not 0 < a.min_ratio <= 1:
        raise InputError("min-ratio must be above 0 and at most 1")
    weights = []
    for i in range(n):
        t = i / max(1, n - 1)
        if a.pattern == "accelerando":
            w = 1 - (1 - a.min_ratio) * t
        elif a.pattern == "decelerando":
            w = a.min_ratio + (1 - a.min_ratio) * t
        elif a.pattern == "pulse":
            w = 1 if i % 2 == 0 else a.min_ratio
        elif a.pattern == "arc":
            w = a.min_ratio + (1 - a.min_ratio) * (1 - abs(2 * t - 1))
        else:
            w = 1
        weights.append(w)
    scale = a.total / sum(weights)
    durs = [w * scale for w in weights]
    out = guard_output(a.output, a.force, [])
    rep = {"tool": TOOL, "command": "cut-rhythm", "pattern": a.pattern, "total": a.total, "min_ratio": a.min_ratio}
    findings = []
    t = 0.0
    shots, cuts = [], []
    if a.fps:
        fps = parse_rate(a.fps)
        fr = quantise_cumulative(durs, fps)
        short = [i + 1 for i, f in enumerate(fr) if f < max(1, a.min_frames)]
        if short:
            findings.append(finding("WARN", "shot-under-minimum", f"shots {short} are shorter than {a.min_frames} frame(s) at {fps} fps", "Use fewer shots, a longer total, or a higher --min-ratio."))
        cf = 0
        for i, (d, f) in enumerate(zip(durs, fr)):
            a_s, b_s = float(Fraction(cf) / fps), float(Fraction(cf + f) / fps)
            shots.append({"id": f"s{i + 1:02d}", "start": a_s, "end": b_s, "duration": b_s - a_s, "frames": f, "start_frame": cf, "end_frame": cf + f, "start_tc": frames_to_tc(cf, fps), "purpose": f"{a.pattern} shot {i + 1}"})
            cuts.append({"shot": i + 1, "in": a_s, "duration": b_s - a_s, "out": b_s})
            cf += f
        rep.update({"fps": str(fps), "total_frames": cf, "total_after_rounding": float(Fraction(cf) / fps)})
    else:
        for i, d in enumerate(durs):
            shots.append({"id": f"s{i + 1:02d}", "start": t, "end": t + d, "duration": d, "purpose": f"{a.pattern} shot {i + 1}"})
            cuts.append({"shot": i + 1, "in": t, "duration": d, "out": t + d})
            t += d
    rep.update({"shots": shots, "cuts": cuts, "findings": findings, "status": status_of(findings)})
    if out:
        write_text_atomic(out, json.dumps({"fps": rep.get("fps"), "pattern": a.pattern, "total": a.total, "shots": shots, "cuts": cuts}, indent=2) + "\n")
        rep["output"] = str(out)
    return rep


def cmd_storyboard(a) -> dict:
    Image, ImageDraw, ImageOps, _ = pil()
    d = Path(a.input_dir)
    files = sorted(d.glob(a.pattern))
    if not files:
        raise InputError("no images matched")
    out = guard_output(a.output, a.force, [str(f) for f in files])
    timing = {}
    fps = None
    if a.timing:
        spec = ensure_object(load_json(a.timing))
        fps = parse_rate(spec["fps"]) if spec.get("fps") else None
        counts = plan_frames(spec["shots"], fps or Fraction(24))
        cur = 0
        for s, n in zip(spec["shots"], counts):
            timing[str(s.get("id", ""))] = (n, cur)
            cur += n
        ids = [str(s.get("id", "")) for s in spec["shots"]]
    cols = a.columns
    rows = math.ceil(len(files) / cols)
    ch = a.cell_h + 42
    sheet = Image.new("RGB", (cols * a.cell_w, rows * ch), (245, 245, 245))
    dr = ImageDraw.Draw(sheet)
    for i, p in enumerate(files):
        with Image.open(p) as src:
            im = ImageOps.contain(src.convert("RGB"), (a.cell_w - 8, a.cell_h - 8), Image.LANCZOS)
        x = (i % cols) * a.cell_w + (a.cell_w - im.width) // 2
        y = (i // cols) * ch + (a.cell_h - im.height) // 2
        sheet.paste(im, (x, y))
        label = f"{i + 1:02d}  {p.stem}"
        if timing and i < len(ids):
            n, start = timing[ids[i]]
            label += f"  {n}f" + (f"  {frames_to_tc(start, fps)}" if fps else "")
        dr.text(((i % cols) * a.cell_w + 8, (i // cols) * ch + a.cell_h + 8), label, fill=(20, 20, 20))
    buf = tempfile.SpooledTemporaryFile()
    sheet.save(buf, format="PNG")
    buf.seek(0)
    write_bytes_atomic(out, buf.read())
    return {"tool": TOOL, "command": "storyboard", "status": "PASS", "output": str(out), "images": len(files), "columns": cols, "size": list(sheet.size), "findings": []}


def self_test() -> int:
    Image, ImageDraw, _, _ = pil()
    d = Path(tempfile.mkdtemp(prefix="edbuild_"))
    try:
        cols = [(200, 40, 40), (40, 160, 60), (50, 60, 200)]
        for i, c in enumerate(cols):
            im = Image.new("RGB", (160, 90), c)
            ImageDraw.Draw(im).text((8, 8), f"S{i + 1}", fill=(255, 255, 255))
            im.save(d / f"s{i + 1}.png")
        spec = {"fps": 12, "shots": [{"id": "a", "image": "s1.png", "duration": 1.0}, {"id": "b", "image": "s2.png", "duration": 1.0, "transition_in": {"type": "dissolve", "duration": 0.25}},
                                     {"id": "c", "image": "s3.png", "duration": 0.5, "transition_in": {"type": "dip", "duration": 0.25}}]}
        (d / "shots.json").write_text(json.dumps(spec), encoding="utf-8")
        ns = argparse.Namespace(input=str(d / "shots.json"), output=str(d / "an.gif"), video=None, fps=None, width=160, height=90, pad="0,0,0", labels=True, loop=False, force=False)
        rep = cmd_animatic(ns)
        assert rep["total_frames"] == 30 and rep["gif_ms"] == 2500, rep
        assert rep["gif_frames"] == 1 + 3 + 1 + 3 + 1, rep["gif_frames"]  # shot a, dissolve, rest of b, dip, rest of c
        assert rep["schedule"][1]["start_frame"] == 12 and rep["schedule"][2]["start_frame"] == 24
        try:
            cmd_animatic(ns)
            raise AssertionError("must refuse to overwrite")
        except InputError:
            pass
        reel = {"fps": 12, "repeat": True, "closing_transition": {"type": "dissolve", "duration": 0.25}, "items": [
            {"path": "s1.png", "hold": 1.0}, {"path": "an.gif"}, {"path": "s3.png", "hold": 0.5, "transition_in": {"type": "dissolve", "duration": 0.25}}]}
        (d / "reel.json").write_text(json.dumps(reel), encoding="utf-8")
        rs = argparse.Namespace(input=str(d / "reel.json"), output=str(d / "reel.gif"), video=None, fps=None, canvas=None, pad="0,0,0", force=False)
        rr = cmd_reel(rs)
        assert rr["closing_transition_built"] and rr["total_frames"] == 12 + 30 + 6 + 3, rr
        cr = cmd_rhythm(argparse.Namespace(shots=6, total=12.0, pattern="accelerando", min_ratio=0.4, fps="24", min_frames=3, output=str(d / "rh.json"), force=False))
        assert cr["total_frames"] == 288 and cr["shots"][0]["duration"] > cr["shots"][-1]["duration"] and abs(sum(s["duration"] for s in cr["shots"]) - 12.0) < 1e-9
        sb = cmd_storyboard(argparse.Namespace(input_dir=str(d), pattern="s?.png", columns=2, cell_w=160, cell_h=90, output=str(d / "sheet.png"), timing=None, force=False))
        assert sb["size"] == [320, 264]
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["animatic timing planned vs read back", "dissolve and dip inside the incoming shot", "refuses to overwrite", "reel with scene, repeat and closing transition", "cut-rhythm frame total", "storyboard sheet"]}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures (needs Pillow)")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("animatic", help="build an animated GIF (and MP4) from shot images and timings")
    p.add_argument("--input", required=True, help="shots JSON (assets/animatic-shots.schema.json) with image or frames_dir per shot")
    p.add_argument("--output", required=True, help="GIF to write")
    p.add_argument("--video", help="also write an MP4 (needs ffmpeg)")
    p.add_argument("--fps", help="sequence rate (default: the file's fps, else 12)")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--pad", default="0,0,0", help="RGB letterbox colour")
    p.add_argument("--labels", action="store_true", help="burn the shot id and frame count into each frame")
    p.add_argument("--loop", action="store_true", help="loop forever; otherwise the GIF plays once")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("reel", help="assemble stills and finished scenes into a reel")
    p.add_argument("--input", required=True, help="JSON: {\"fps\", \"repeat\", \"closing_transition\", \"items\": [{\"path\", \"hold\", \"transition_in\"}]}")
    p.add_argument("--output", required=True)
    p.add_argument("--video")
    p.add_argument("--fps")
    p.add_argument("--canvas", help="WxH; default: the first item's size")
    p.add_argument("--pad", default="0,0,0")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("cut-rhythm", help="shot durations from an editorial pattern")
    p.add_argument("--shots", type=int, required=True)
    p.add_argument("--total", type=float, required=True, help="total seconds")
    p.add_argument("--pattern", choices=["even", "accelerando", "decelerando", "pulse", "arc"], default="arc")
    p.add_argument("--min-ratio", type=float, default=0.45, help="shortest shot as a fraction of the longest weight")
    p.add_argument("--fps", help="also give frames, rounding each cut once from exact cumulative time")
    p.add_argument("--min-frames", type=int, default=1)
    p.add_argument("--output", help="write the schedule JSON here")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("storyboard", help="numbered contact sheet of frames")
    p.add_argument("--input-dir", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--columns", type=int, default=4)
    p.add_argument("--cell-w", type=int, default=320)
    p.add_argument("--cell-h", type=int, default=180)
    p.add_argument("--timing", help="shots JSON; labels each cell with its length in frames and timecode")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    return ap


def main() -> int:
    ap = build_parser()
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    if not a.cmd:
        ap.error("choose a command or --self-test")
    fn = {"animatic": cmd_animatic, "reel": cmd_reel, "cut-rhythm": cmd_rhythm, "storyboard": cmd_storyboard}[a.cmd]

    def run() -> int:
        rep = fn(a)
        emit(rep)
        return 1 if rep.get("status") == "FAIL" else 0

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
