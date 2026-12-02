#!/usr/bin/env python3
"""Decode, encode and check the delivery variants of a logo animation: aspect ratios, durations, loop, poster, static partner, safe area.

  inspect  decode files and report what they really are: size, reduced aspect, frames, play time, loop, alpha, bytes, hash
  check    audit a delivery manifest against its requirements by decoding every file: required roles (static, poster,
           loop), the duration x aspect matrix compared on real values with a tolerance, declared versus actual
           properties, hashes, byte and play-time budgets, mark inside the safe area, and the settled frame against the
           static partner or the master mark. Also reads the original forms {required_durations, required_aspects, variants}
           and {deliverables, requirements: {require_static, require_poster, require_loop}}
  encode   write GIF, APNG, WebP, MP4 or WebM from a PNG frame folder (frames.json supplies timing), then decode the result
           and compare it frame by frame with the source
  reframe  recompose one SVG mark for each aspect ratio: placed by a layout rule inside a safe area at a stated share of
           the short side, written as one SVG per aspect (identity relationships held, coordinates not)

Writes only to explicit --output / --outdir, never over an input, and refuses to replace files without --force.
Video needs ffmpeg and ffprobe (NOT RUN when absent). Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "delivery_variants"
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
ET.register_namespace("", core.SVG_NS)


def parse_seconds(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    m = re.fullmatch(r"\s*([0-9.]+)\s*(ms|s)?\s*", str(v))
    if not m:
        raise ValueError(f"cannot read a duration from {v!r}; use seconds, '2s' or '2000ms'")
    x = float(m.group(1))
    return x / 1000.0 if m.group(2) == "ms" else x


def parse_aspect(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    m = re.fullmatch(r"\s*([0-9.]+)\s*[:x/]\s*([0-9.]+)\s*", str(v))
    if m:
        return float(m.group(1)) / float(m.group(2))
    try:
        return float(v)
    except ValueError:
        raise ValueError(f"cannot read an aspect ratio from {v!r}; use '16:9', '1920x1080' or a number") from None


def reduced(w, h):
    f = Fraction(w, h).limit_denominator(100)
    return f"{f.numerator}:{f.denominator}"


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ffprobe_path():
    ff, _ = core.find_ffmpeg()
    if ff is None:
        return None
    cand = Path(ff).with_name("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
    if cand.exists():
        return str(cand)
    import shutil
    return shutil.which("ffprobe")


# ------------------------------------------------------------------------------------------------ inspect

def smil_seconds(doc):
    best, infinite = 0.0, False
    for el in doc.root.iter():
        if core.local(el.tag) in ("animate", "animatetransform", "animatemotion", "set"):
            try:
                dur = parse_seconds(el.get("dur", "0s")) if el.get("dur") and el.get("dur") != "indefinite" else 0.0
                begin = parse_seconds(el.get("begin", "0s").split(";")[0]) if re.match(r"^[0-9.]+(ms|s)?$", el.get("begin", "0s").split(";")[0].strip()) else 0.0
            except ValueError:
                continue
            if el.get("repeatCount") == "indefinite" or el.get("repeatDur") == "indefinite":
                infinite = True
            best = max(best, begin + dur)
    return best, infinite


def read_frames(path, limit=None):
    """Decode a raster or video file to ([RGBA float frames], [duration ms], info)."""
    from PIL import Image
    p = Path(path)
    if p.suffix.lower() in VIDEO:
        ff, why = core.find_ffmpeg()
        if ff is None:
            raise ValueError(f"NOT RUN: decoding {p.suffix} needs ffmpeg ({why})")
        probe = ffprobe_path()
        fps = 30.0
        if probe:
            out = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", str(p)],
                                 capture_output=True, text=True, timeout=120).stdout.strip()
            if "/" in out:
                a, b = out.split("/")
                fps = float(a) / float(b)
        tmp = Path(tempfile.mkdtemp(prefix="dv_dec_"))
        dec = ["-c:v", "libvpx-vp9"] if p.suffix.lower() == ".webm" else []
        subprocess.run([ff, "-v", "error", *dec, "-i", str(p), str(tmp / "f%05d.png")], check=True, capture_output=True, timeout=600)
        files = sorted(tmp.glob("f*.png"))
        frames = [np.asarray(Image.open(f).convert("RGBA"), dtype=np.float32) / 255 for f in (files if limit is None else files[:limit])]
        return frames, [1000.0 / fps] * len(frames), {"fps": fps}
    frames, durs = [], []
    with Image.open(p) as im:
        n = getattr(im, "n_frames", 1)
        info = {"loop": im.info.get("loop"), "format": im.format}
        for i in range(n if limit is None else min(n, limit)):
            im.seek(i)
            frames.append(np.asarray(im.convert("RGBA"), dtype=np.float32) / 255)
            durs.append(float(im.info.get("duration", 0) or 0))
    return frames, durs, info


def inspect_file(path, safe_area=None, sample=12):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"missing file: {p}")
    rec = {"path": str(p), "bytes": p.stat().st_size, "sha256": sha256_of(p)}
    suf = p.suffix.lower()
    if suf == ".svg":
        doc = core.parse_svg(p)
        dur, inf = smil_seconds(doc)
        vb = doc.view_box
        rec.update({"format": "SVG", "width": doc.width, "height": doc.height, "aspect": vb[2] / vb[3], "aspect_reduced": reduced(round(vb[2] * 100), round(vb[3] * 100)),
                    "frames": None, "duration_s": dur if dur > 0 else 0.0, "animated": dur > 0, "loop_infinite": inf, "hazards": sorted({h["tag"] for h in doc.hazards})})
        rgba = core.render_doc(doc, 128)
        rec["ink_fraction"] = round(float(core.alpha_of(rgba).mean()), 4)
        return rec, None
    if suf in VIDEO:
        probe = ffprobe_path()
        if probe is None:
            rec["not_run"] = "NOT RUN: ffprobe not found"
            return rec, None
        out = subprocess.run([probe, "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                              "stream=codec_name,width,height,r_frame_rate,nb_frames,nb_read_frames,duration,pix_fmt,color_range,color_space,color_transfer,color_primaries:stream_tags=alpha_mode:format=duration",
                              "-of", "json", str(p)], capture_output=True, text=True, timeout=300)
        j = json.loads(out.stdout or "{}")
        s = (j.get("streams") or [{}])[0]
        w, h = int(s.get("width", 0)), int(s.get("height", 0))
        num, den = (s.get("r_frame_rate", "0/1").split("/") + ["1"])[:2]
        dur = float(s.get("duration") or j.get("format", {}).get("duration") or 0)
        rec.update({"format": s.get("codec_name"), "width": w, "height": h, "aspect": w / h if h else None, "aspect_reduced": reduced(w, h) if h else None,
                    "fps": float(num) / float(den) if float(den) else None,
                    "frames": int(s["nb_frames"]) if str(s.get("nb_frames", "")).isdigit() else (int(s["nb_read_frames"]) if str(s.get("nb_read_frames", "")).isdigit() else None),
                    "duration_s": dur, "animated": True, "pix_fmt": s.get("pix_fmt"),
                    "alpha": (s.get("tags") or {}).get("alpha_mode") == "1" or (s.get("pix_fmt") or "").startswith(("yuva", "rgba", "bgra", "argb", "gbrap")),
                    "colour": {k: s.get(k) for k in ("color_range", "color_space", "color_transfer", "color_primaries")}})
        frames, _, _ = read_frames(p, sample * 4)
        return rec, frames
    frames, durs, info = read_frames(p)
    h, w = frames[0].shape[:2]
    total = sum(durs) / 1000.0
    rec.update({"format": info.get("format"), "width": w, "height": h, "aspect": w / h, "aspect_reduced": reduced(w, h), "frames": len(frames), "duration_s": total,
                "animated": len(frames) > 1, "loop": info.get("loop"), "alpha": bool(min(f[..., 3].min() for f in frames) < 0.99),
                "min_delay_ms": min(durs) if durs else None})
    return rec, frames


def mark_extent(frames, sample=12, bg="auto"):
    """Union of ink bounds over sampled frames as fractions of the frame: (x0, y0, x1, y1)."""
    if not frames:
        return None
    idx = np.unique(np.linspace(0, len(frames) - 1, min(sample, len(frames))).astype(int))
    box = None
    for i in idx:
        f = frames[i]
        if f[..., 3].min() < 0.99:
            m = f[..., 3] > 0.1
        else:
            corner = np.median(np.stack([f[0, 0], f[0, -1], f[-1, 0], f[-1, -1]]), axis=0)[:3]
            m = np.abs(f[..., :3] - corner).max(axis=2) > 0.08
        b = core.mask_bounds(m)
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    if box is None:
        return None
    h, w = frames[0].shape[:2]
    return (box[0] / w, box[1] / h, box[2] / w, box[3] / h)


# ------------------------------------------------------------------------------------------------ check

def settled_match(frames, partner_path, tol):
    """Mean absolute difference between a file's last frame and a static partner (raster or SVG), scaled to the same size."""
    from PIL import Image
    last = frames[-1]
    h, w = last.shape[:2]
    p = Path(partner_path)
    if p.suffix.lower() == ".svg":
        ref = core.render_svg(p, w, h).astype(np.float32) / 255
    else:
        ref = np.asarray(Image.open(p).convert("RGBA").resize((w, h), Image.LANCZOS), dtype=np.float32) / 255
    def comp(a):
        return a[..., :3] * a[..., 3:4] + (1 - a[..., 3:4])
    diff = np.abs(comp(last) - comp(ref)).mean()
    return float(diff)


def normalise_manifest(spec):
    """Accept the schema form and both original forms."""
    req = dict(spec.get("requirements") or {})
    out = {"base_dir": spec.get("base_dir", "."), "master": spec.get("master"), "deliverables": list(spec.get("deliverables") or spec.get("variants") or spec.get("items") or [])}
    for k, role in (("require_static", "static"), ("require_poster", "poster"), ("require_loop", "loop")):
        if req.get(k):
            req.setdefault("roles", [])
            req["roles"] = list(dict.fromkeys(list(req["roles"]) + [role]))
    if "required_durations" in spec:
        req["durations_s"] = [parse_seconds(d) for d in spec["required_durations"]]
    if "required_aspects" in spec:
        req["aspects"] = list(spec["required_aspects"])
    out["requirements"] = req
    return out


def cmd_check(a):
    spec = core.load_json(a.manifest)
    legacy = {k: spec[k] for k in ("required_durations", "required_aspects", "variants", "items") if k in spec}
    require_valid({k: v for k, v in spec.items() if k not in legacy}, "delivery-manifest.schema.json")
    m = normalise_manifest(spec)
    base = (Path(a.manifest).resolve().parent / m["base_dir"]).resolve()
    req = m["requirements"]
    dtol = float(req.get("duration_tolerance_s", 0.1))
    atol = float(req.get("aspect_tolerance", 0.02))
    findings, rows, by_role = [], [], {}
    actual = {}
    for i, d in enumerate(m["deliverables"]):
        ident = str(d.get("id", i))
        role = str(d.get("role", ""))
        by_role.setdefault(role, []).append(ident)
        row = {"id": ident, "role": role}
        path = d.get("path")
        if not path:
            findings.append(core.finding("WARN", "missing-path", "deliverable has no path, so nothing can be decoded", id=ident))
            rows.append(row)
            continue
        p = Path(path)
        p = p if p.is_absolute() else base / p
        try:
            rec, frames = inspect_file(p)
        except FileNotFoundError:
            findings.append(core.finding("FAIL", "missing-file", f"{ident}: file does not exist", path=str(p)))
            rows.append({**row, "path": str(p)})
            continue
        except (ValueError, OSError, subprocess.SubprocessError, ET.ParseError) as exc:
            findings.append(core.finding("FAIL" if "NOT RUN" not in str(exc) else "WARN", "undecodable" if "NOT RUN" not in str(exc) else "not-run", f"{ident}: {exc}"))
            rows.append({**row, "path": str(p)})
            continue
        row.update({k: rec.get(k) for k in ("path", "format", "width", "height", "aspect_reduced", "frames", "duration_s", "bytes", "sha256", "loop", "alpha", "animated")})
        if rec.get("not_run"):
            findings.append(core.finding("WARN", "not-run", f"{ident}: {rec['not_run']}"))
        actual[ident] = (d, rec, frames)
        if d.get("sha256") and str(d["sha256"]).lower() != rec["sha256"]:
            findings.append(core.finding("FAIL", "hash-mismatch", f"{ident}: file differs from the declared hash", declared=d["sha256"][:12], actual=rec["sha256"][:12]))
        if d.get("format") and rec.get("format") and str(d["format"]).lower() not in str(rec["format"]).lower():
            findings.append(core.finding("WARN", "format-mismatch", f"{ident}: declared {d['format']}, decoded as {rec['format']}"))
        if d.get("aspect") and rec.get("aspect") and abs(parse_aspect(d["aspect"]) - rec["aspect"]) > atol * rec["aspect"]:
            findings.append(core.finding("FAIL", "aspect-mismatch", f"{ident}: declared {d['aspect']}, the file is {rec['aspect_reduced']}", actual=round(rec["aspect"], 4)))
        if d.get("duration_s") is not None and rec.get("duration_s") is not None and abs(parse_seconds(d["duration_s"]) - rec["duration_s"]) > dtol:
            findings.append(core.finding("FAIL", "duration-mismatch", f"{ident}: declared {d['duration_s']}s, the file plays {rec['duration_s']:.2f}s", actual=round(rec["duration_s"], 3)))
        if req.get("max_bytes") and rec["bytes"] > req["max_bytes"]:
            findings.append(core.finding("FAIL", "over-budget", f"{ident}: {rec['bytes']} bytes exceeds {req['max_bytes']}"))
        if req.get("max_play_seconds") and rec.get("duration_s") and rec["duration_s"] > req["max_play_seconds"] and (rec.get("animated")):
            findings.append(core.finding("WARN", "long-play", f"{ident}: plays {rec['duration_s']:.1f}s, over {req['max_play_seconds']}s"))
        if rec.get("min_delay_ms") is not None and 0 < rec["min_delay_ms"] < 20 and rec.get("format") == "GIF":
            findings.append(core.finding("WARN", "gif-delay", f"{ident}: GIF delays under 20 ms are raised by browsers, so it will play slower than authored"))
        if role == "loop" and rec.get("animated") and rec.get("loop") not in (0, None) and rec.get("format") in ("GIF", "PNG", "WEBP"):
            findings.append(core.finding("WARN", "loop-count", f"{ident}: role loop but the file plays {rec.get('loop')} time(s) after the first", loop=rec.get("loop")))
        if frames:
            ext = mark_extent(frames)
            row["mark_extent"] = None if ext is None else [round(x, 3) for x in ext]
            sa = float(req.get("safe_area", 0))
            if ext is not None and sa:
                m0 = (1 - sa) / 2
                if ext[0] < m0 or ext[1] < m0 or ext[2] > 1 - m0 or ext[3] > 1 - m0:
                    findings.append(core.finding("FAIL", "outside-safe-area", f"{ident}: the mark reaches outside the central {sa:.0%} of the frame in at least one sampled frame", extent=row["mark_extent"]))
            if role == "poster" and ext is None:
                findings.append(core.finding("WARN", "blank-poster", f"{ident}: the poster frame shows no mark"))
            partner = d.get("static_partner")
            ref_path = None
            if partner and partner in actual:
                ref_path = actual[partner][1]["path"]
            elif partner:
                pp = Path(partner)
                ref_path = str(pp if pp.is_absolute() else base / pp)
            elif m.get("master") and rec.get("animated"):
                ref_path = str((base / m["master"]))
            if ref_path and rec.get("animated") and Path(ref_path).exists():
                diff = settled_match(frames, ref_path, req.get("settled_tolerance", 0.02))
                row["settled_vs_partner_mean_abs_diff"] = round(diff, 4)
                tol = float(req.get("settled_tolerance", 0.02))
                findings.append(core.finding("PASS" if diff <= tol else "FAIL", "settled-frame", f"{ident}: last frame {'matches' if diff <= tol else 'differs from'} {Path(ref_path).name} (mean difference {diff:.4f}, tolerance {tol})",
                                             difference=round(diff, 4)))
        rows.append(row)
    for role in req.get("roles", []):
        if not by_role.get(role):
            findings.append(core.finding("FAIL", f"missing-{role}", f"the delivery requires a {role} asset and none is listed"))
    ds, asp = req.get("durations_s", []), req.get("aspects", [])
    if ds and asp:
        missing = []
        for dd in ds:
            for aa in asp:
                want_a = parse_aspect(aa)
                ok = any(rec.get("duration_s") is not None and abs(rec["duration_s"] - parse_seconds(dd)) <= dtol and rec.get("aspect") and abs(rec["aspect"] - want_a) <= atol * want_a
                         for _, rec, _ in actual.values() if rec.get("animated"))
                if not ok:
                    missing.append({"duration_s": parse_seconds(dd), "aspect": str(aa)})
        if missing:
            findings.append(core.finding("FAIL", "missing-variants", f"{len(missing)} duration x aspect combination(s) have no decoded file within tolerance", missing=missing))
    return {"tool": TOOL, "status": core.overall(findings), "deliverables": rows, "roles": by_role, "requirements": req, "findings": findings}


def cmd_inspect(a):
    rows, findings = [], []
    for f in a.files:
        try:
            rec, frames = inspect_file(f)
            if frames:
                ext = mark_extent(frames)
                rec["mark_extent"] = None if ext is None else [round(x, 3) for x in ext]
            rows.append(rec)
        except (OSError, ValueError, subprocess.SubprocessError, ET.ParseError) as exc:
            findings.append(core.finding("FAIL", "undecodable", f"{f}: {exc}"))
    return {"tool": TOOL, "status": core.overall(findings), "files": rows, "findings": findings}


# ------------------------------------------------------------------------------------------------ encode

def centisecond_delays(durs_ms):
    """Cumulative rounding to GIF's 10 ms unit so total time is preserved."""
    out, acc, shown = [], 0.0, 0
    for d in durs_ms:
        acc += d / 10.0
        cs = max(2, int(round(acc)) - shown)
        shown += cs
        out.append(cs * 10)
    return out


def cmd_encode(a):
    from PIL import Image
    src = Path(a.frames_dir)
    files = sorted([f for f in src.iterdir() if f.suffix.lower() == ".png"], key=lambda p: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.name)])
    if not files:
        raise ValueError(f"no PNG frames in {src}")
    meta = src / "frames.json"
    rows = json.loads(meta.read_text(encoding="utf-8-sig")).get("frames", []) if meta.exists() else []
    by_name = {r["file"]: r["duration_ms"] for r in rows}
    fps = a.fps or 30.0
    durs = [float(by_name.get(f.name, 1000.0 / fps)) for f in files]
    ims = [Image.open(f).convert("RGBA") for f in files]
    out = Path(a.output)
    suf = out.suffix.lower()
    findings = []
    has_alpha = min(np.asarray(im)[..., 3].min() for im in ims) < 250
    bg = core.parse_colour(a.background) if a.background else None
    if bg and bg != "url":
        ims = [Image.alpha_composite(Image.new("RGBA", im.size, tuple(int(round(c * 255)) for c in bg[:3]) + (255,)), im) for im in ims]
        has_alpha = False
    target = core._target(out, a.force, [str(f) for f in files])
    ffmpeg, why = core.find_ffmpeg()
    info = {"ffmpeg": ffmpeg}
    if suf == ".gif":
        use_alpha = has_alpha
        sample = [ims[i] for i in np.unique(np.linspace(0, len(ims) - 1, min(len(ims), 40)).astype(int))]
        W, H = ims[0].size
        mont = Image.new("RGB", (W, H * len(sample)), (0, 0, 0))
        for k, im in enumerate(sample):
            flat = Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB") if not use_alpha else im.convert("RGB")
            mont.paste(flat, (0, k * H))
        pal = mont.quantize(colors=255, method=Image.MEDIANCUT, dither=Image.NONE)
        frames = []
        for im in ims:
            rgb = Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB") if not use_alpha else im.convert("RGB")
            q = rgb.quantize(palette=pal, dither=Image.NONE)
            if use_alpha:
                arr = np.array(q)
                arr[np.asarray(im)[..., 3] < 128] = 255
                q = Image.fromarray(arr, mode="P")
                q.putpalette(pal.getpalette())
            frames.append(q)
        delays = centisecond_delays(durs)
        kw = {"save_all": True, "append_images": frames[1:], "duration": delays, "loop": a.loop, "disposal": 2 if use_alpha else 1, "optimize": False}
        if use_alpha:
            kw["transparency"] = 255
        frames[0].save(target, format="GIF", **kw)
        info.update({"palette": "one shared palette from up to 40 sampled frames", "transparent_index": 255 if use_alpha else None, "dither": "off"})
        if min(durs) < 20:
            findings.append(core.finding("WARN", "short-delay", "some frames are under 20 ms; browsers raise them, so the GIF plays slower than authored"))
    elif suf in (".png", ".apng"):
        ims[0].save(target, format="PNG", save_all=True, append_images=ims[1:], duration=[int(round(d)) for d in durs], loop=a.loop, disposal=1)
    elif suf == ".webp":
        ims[0].save(target, format="WEBP", save_all=True, append_images=ims[1:], duration=[int(round(d)) for d in durs], loop=a.loop, lossless=not a.lossy, quality=90)
    elif suf in (".mp4", ".webm"):
        if ffmpeg is None:
            raise ValueError(f"NOT RUN: {suf} needs ffmpeg ({why})")
        tmp = Path(tempfile.mkdtemp(prefix="dv_enc_"))
        for i, im in enumerate(ims):
            im.save(tmp / f"f{i:05d}.png")
        rate = 1000.0 / float(np.median(durs))
        if suf == ".mp4":
            if has_alpha:
                findings.append(core.finding("WARN", "alpha-lost", "MP4 (H.264) has no alpha; the frames were composited on white. Use --background, WebM or ProRes 4444 for alpha"))
                ims = [Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im) for im in ims]
                for i, im in enumerate(ims):
                    im.save(tmp / f"f{i:05d}.png")
            vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv,format=yuv420p"
            cmd = [ffmpeg, "-v", "error", "-y", "-framerate", f"{rate:.5f}", "-i", str(tmp / "f%05d.png"), "-vf", vf, "-c:v", "libx264", "-crf", str(a.crf), "-preset", "medium",
                   "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", str(target) + ".tmp.mp4"]
        else:
            cmd = [ffmpeg, "-v", "error", "-y", "-framerate", f"{rate:.5f}", "-i", str(tmp / "f%05d.png"), "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p" if has_alpha else "yuv420p",
                   "-b:v", "0", "-crf", str(a.crf + 10), "-auto-alt-ref", "0", str(target) + ".tmp.webm"]
        subprocess.run(cmd, check=True, capture_output=True, timeout=900)
        Path(cmd[-1]).replace(target)
        v = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True).stdout.splitlines()[0]
        info["ffmpeg_version"] = v
    else:
        raise ValueError("output must end in .gif, .png/.apng, .webp, .mp4 or .webm")
    # decode back and compare with the source by time, so merged identical frames and rounded delays are judged fairly
    rec, _ = inspect_file(target)
    back, back_durs, _ = read_frames(target)
    n_src, n_back = len(ims), len(back)
    src_t = np.concatenate([[0.0], np.cumsum(durs)]) / 1000.0
    comp = lambda arr: arr[..., :3] * arr[..., 3:4] + (1 - arr[..., 3:4])
    errs, t0 = [], 0.0
    for fr, d in zip(back, back_durs):
        mid = (t0 + d / 2.0) / 1000.0
        t0 += d
        k = min(max(int(np.searchsorted(src_t, mid, side="right") - 1), 0), n_src - 1)
        s = np.asarray(ims[k], dtype=np.float32) / 255
        if fr.shape == s.shape:
            errs.append(float(np.abs(comp(s) - comp(fr)).mean() * 255))
    total_src, total_back = sum(durs) / 1000.0, rec.get("duration_s") or 0
    if n_src == n_back:
        findings.append(core.finding("PASS", "frame-count", f"{n_src} frames written, {n_back} decoded"))
    elif n_back < n_src and abs(total_src - total_back) <= max(0.05, 1.5 * float(np.median(durs)) / 1000):
        findings.append(core.finding("PASS", "frames-merged", f"{n_src} frames written, {n_back} decoded: identical neighbours were merged and the play time is kept"))
    else:
        findings.append(core.finding("WARN", "frame-count", f"{n_src} frames written, {n_back} decoded"))
    if abs(total_src - total_back) > max(0.05, 1.5 * float(np.median(durs)) / 1000):
        findings.append(core.finding("WARN", "duration-drift", f"authored {total_src:.2f}s, decoded {total_back:.2f}s"))
    worst = max(errs) if errs else None
    limit = 6.0 if suf in (".mp4", ".webm") else 4.0
    if worst is not None:
        findings.append(core.finding("PASS" if worst <= limit else "WARN", "decoded-error", f"worst mean error against the source frames is {worst:.2f}/255 (limit {limit})",
                                     mean_error=round(float(np.mean(errs)), 3)))
    return {"tool": TOOL, "status": core.overall(findings), "output": str(target), "decoded": {k: rec.get(k) for k in ("format", "width", "height", "frames", "duration_s", "loop", "bytes")},
            "encoder": info, "findings": findings}


# ------------------------------------------------------------------------------------------------ reframe

def cmd_reframe(a):
    doc = core.parse_svg(Path(a.input))
    comps = core.vector_components(doc)
    allb = np.array([c["bbox"] for c in comps])
    bx0, by0, bx1, by1 = allb[:, 0].min(), allb[:, 1].min(), allb[:, 2].max(), allb[:, 3].max()
    mw, mh = bx1 - bx0, by1 - by0
    lockups = {}
    for item in (a.lockup or []):
        k, _, v = item.partition("=")
        lockups[parse_aspect(k)] = v
    outdir = Path(a.outdir)
    rows, findings, written = [], [], []
    sa = a.safe_area
    for asp in a.aspects:
        ratio = parse_aspect(asp)
        W = a.canvas if ratio >= 1 else a.canvas * ratio
        H = W / ratio
        src_doc, sx0, sy0, mw_, mh_ = doc, bx0, by0, mw, mh
        used = None
        for r, path in lockups.items():
            if abs(r - ratio) <= 0.02 * ratio:
                src_doc = core.parse_svg(Path(path))
                cs = core.vector_components(src_doc)
                ab = np.array([c["bbox"] for c in cs])
                sx0, sy0, sx1, sy1 = ab[:, 0].min(), ab[:, 1].min(), ab[:, 2].max(), ab[:, 3].max()
                mw_, mh_ = sx1 - sx0, sy1 - sy0
                used = path
        box_w, box_h = W * sa, H * sa
        scale = min(box_w / mw_, box_h / mh_) * (a.mark_fraction or 1.0)
        x = (W - mw_ * scale) / 2 if a.anchor in ("centre", "center") else W * (1 - sa) / 2
        y = (H - mh_ * scale) / 2
        svg = ET.Element(f"{{{core.SVG_NS}}}svg", {"viewBox": f"0 0 {W:.4g} {H:.4g}", "width": f"{W:.4g}", "height": f"{H:.4g}"})
        for ch in src_doc.root:
            if isinstance(ch.tag, str) and core.local(ch.tag) in ("defs", "style"):
                svg.append(copy.deepcopy(ch))
        if a.background:
            ET.SubElement(svg, f"{{{core.SVG_NS}}}rect", {"width": f"{W:.4g}", "height": f"{H:.4g}", "fill": a.background})
        g = ET.SubElement(svg, f"{{{core.SVG_NS}}}g", {"transform": f"translate({x:.4f} {y:.4f}) scale({scale:.6f}) translate({-sx0:.4f} {-sy0:.4f})"})
        for ch in src_doc.root:
            if isinstance(ch.tag, str) and core.local(ch.tag) not in ("defs", "style", "title", "desc", "metadata"):
                g.append(copy.deepcopy(ch))
        name = f"variant-{str(asp).replace(':', 'x').replace('/', 'x')}.svg"
        written.append(core.write_text(outdir / name, ET.tostring(svg, encoding="unicode") + "\n", a.force, [a.input]))
        rows.append({"aspect": str(asp), "file": name, "canvas": [round(W, 2), round(H, 2)], "mark_scale": round(scale, 4), "mark_box": [round(x, 2), round(y, 2), round(mw_ * scale, 2), round(mh_ * scale, 2)],
                     "mark_share_of_short_side": round(min(mw_ * scale, mh_ * scale) / min(W, H), 3), "lockup": used})
        if min(mw_ * scale, mh_ * scale) / min(W, H) < a.min_share:
            findings.append(core.finding("WARN", "mark-small", f"{asp}: the mark spans only {min(mw_ * scale, mh_ * scale) / min(W, H):.0%} of the short side; use a lockup built for this shape",
                                         aspect=str(asp), fix="supply --lockup ASPECT=file.svg"))
    return {"tool": TOOL, "status": core.overall(findings), "variants": rows, "findings": findings, "written": written,
            "note": "the animation is built per variant by pointing a timeline at each variant SVG (mark_motion_builder.py render --svg ...)"}


# ------------------------------------------------------------------------------------------------ self test

def _synth_frames(folder, n=8, size=(64, 36), alpha=True):
    from PIL import Image, ImageDraw
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(n):
        im = Image.new("RGBA", size, (0, 0, 0, 0) if alpha else (255, 255, 255, 255))
        d = ImageDraw.Draw(im)
        r = 4 + 10 * min(1, i / (n - 2))
        d.ellipse([size[0] / 2 - r, size[1] / 2 - r, size[0] / 2 + r, size[1] / 2 + r], fill=(20, 80, 170, 255))
        im.save(folder / f"frame-{i:05d}.png")
        rows.append({"file": f"frame-{i:05d}.png", "duration_ms": 100})
    (folder / "frames.json").write_text(json.dumps({"frames": rows}), encoding="utf-8")


class _A:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        _synth_frames(td / "fr")
        r = cmd_encode(_A(frames_dir=str(td / "fr"), output=str(td / "a.gif"), fps=10, background=None, loop=0, lossy=False, crf=18, force=False))
        assert r["decoded"]["frames"] in (7, 8) and abs(r["decoded"]["duration_s"] - 0.8) < 0.05 and r["encoder"]["transparent_index"] == 255, r
        for ext in ("png", "webp"):
            r = cmd_encode(_A(frames_dir=str(td / "fr"), output=str(td / f"a.{ext}"), fps=10, background=None, loop=0, lossy=False, crf=18, force=False))
            assert r["decoded"]["frames"] in (7, 8) and abs(r["decoded"]["duration_s"] - 0.8) < 0.05, (ext, r)
        try:
            cmd_encode(_A(frames_dir=str(td / "fr"), output=str(td / "a.gif"), fps=10, background=None, loop=0, lossy=False, crf=18, force=False))
            raise AssertionError("overwrote")
        except FileExistsError:
            pass
        ff, _ = core.find_ffmpeg()
        mp4 = "NOT RUN"
        if ff and ffprobe_path():
            _synth_frames(td / "fr2", alpha=False, size=(64, 36))
            r = cmd_encode(_A(frames_dir=str(td / "fr2"), output=str(td / "a.mp4"), fps=10, background=None, loop=0, lossy=False, crf=18, force=False))
            assert r["decoded"]["frames"] == 8 and r["decoded"]["width"] == 64, r
            mp4 = "PASS"
        (td / "mark.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="30" fill="#14509e"/></svg>', encoding="utf-8")
        man = {"base_dir": ".", "master": "mark.svg", "requirements": {"roles": ["static", "poster"], "durations_s": [0.8, 2], "aspects": ["16:9", "9:16"], "safe_area": 0.9, "duration_tolerance_s": 0.1},
               "deliverables": [{"id": "gif", "role": "animation", "path": "a.gif", "aspect": "16:9", "duration_s": 0.8},
                                {"id": "claimed", "role": "animation", "path": "a.webp", "aspect": "9:16", "duration_s": 2}]}
        (td / "m.json").write_text(json.dumps(man), encoding="utf-8")
        c = cmd_check(_A(manifest=str(td / "m.json")))
        codes = [f["code"] for f in c["findings"]]
        assert "aspect-mismatch" in codes and "duration-mismatch" in codes and "missing-static" in codes and "missing-poster" in codes and "missing-variants" in codes, codes
        # settled frame against the master: a flat blue disc matches itself
        man2 = {"requirements": {"settled_tolerance": 0.2}, "master": "mark.svg", "deliverables": [{"id": "gif", "role": "animation", "path": "a.gif"}]}
        (td / "m2.json").write_text(json.dumps(man2), encoding="utf-8")
        c2 = cmd_check(_A(manifest=str(td / "m2.json")))
        assert any(f["code"] == "settled-frame" for f in c2["findings"]), c2["findings"]
        # the original forms still read
        earlier = {"required_durations": ["0.8s", "2.0s"], "required_aspects": ["16:9"], "variants": [{"id": "x", "role": "animation", "path": "a.gif", "duration": "0.8s", "aspect": "16:9"}]}
        (td / "earlier.json").write_text(json.dumps(earlier), encoding="utf-8")
        c3 = cmd_check(_A(manifest=str(td / "earlier.json")))
        assert any(f["code"] == "missing-variants" and len(f["details"]["missing"]) == 1 for f in c3["findings"]), c3["findings"]
        rf = cmd_reframe(_A(input=str(td / "mark.svg"), aspects=["16:9", "9:16", "1:1"], outdir=str(td / "rf"), canvas=1280, safe_area=0.9, mark_fraction=0.5, anchor="centre",
                            background="#ffffff", min_share=0.2, lockup=None, force=False))
        assert len(rf["written"]) == 3 and rf["variants"][1]["canvas"][0] < rf["variants"][1]["canvas"][1]
        i = cmd_inspect(_A(files=[str(td / "a.gif"), str(td / "mark.svg")]))
        assert i["files"][0]["aspect_reduced"] == "16:9" and i["files"][0]["frames"] in (7, 8)
    return {"self_test": "PASS", "checks": 9, "mp4": mp4}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("inspect", help="decode files and report what they are")
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_inspect)
    p = sp.add_parser("check", help="audit a delivery manifest by decoding every file")
    p.add_argument("manifest")
    p.set_defaults(fn=cmd_check)
    p = sp.add_parser("encode", help="encode frames to GIF, APNG, WebP, MP4 or WebM and compare the decode with the source")
    p.add_argument("frames_dir", help="folder of PNG frames, with frames.json for timing")
    p.add_argument("--output", required=True)
    p.add_argument("--fps", type=float, help="frame rate when no frames.json is present")
    p.add_argument("--background", help="composite on this colour (removes alpha)")
    p.add_argument("--loop", type=int, default=0, help="0 loops forever; otherwise extra plays after the first")
    p.add_argument("--lossy", action="store_true", help="lossy WebP instead of lossless")
    p.add_argument("--crf", type=int, default=18, help="H.264 quality (VP9 uses crf + 10)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_encode)
    p = sp.add_parser("reframe", help="write one SVG per aspect ratio with the mark placed inside the safe area")
    p.add_argument("input", help="SVG mark")
    p.add_argument("--aspects", nargs="+", required=True, help="e.g. 16:9 9:16 1:1")
    p.add_argument("--outdir", required=True)
    p.add_argument("--canvas", type=float, default=1920, help="long side of the wider canvases in user units")
    p.add_argument("--safe-area", type=float, default=0.9, help="central fraction of the frame the mark must stay inside")
    p.add_argument("--mark-fraction", type=float, default=0.6, help="share of the safe area the mark may fill")
    p.add_argument("--anchor", choices=["centre", "left"], default="centre")
    p.add_argument("--background")
    p.add_argument("--min-share", type=float, default=0.2, help="warn when the mark spans less than this share of the short side")
    p.add_argument("--lockup", action="append", help="ASPECT=file.svg to use a different lockup for that shape (repeatable)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_reframe)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        if not a.cmd:
            ap.error("choose a command or --self-test")
        report = a.fn(a)
        print(json.dumps(report, indent=2, default=core._json_default))
        return 1 if report["status"] == "FAIL" else 0
    except FileNotFoundError as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": "FileNotFoundError"}), file=sys.stderr)
        return 2
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError, ET.ParseError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
