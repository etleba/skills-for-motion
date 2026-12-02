#!/usr/bin/env python3
"""Turn renders into deliverable frames and files, and prove what was delivered by decoding it: ordered sequences
with explicit timing, real conversions of canvas, depth, colour and alpha, supersampled downscales, retiming to a
coarser clock, APNG, animated WebP and GIF encodes, a delivery test through the real codec, and resumable batches.

Subcommands:
  sequence       write frames from a folder (natural order) or an animated file as one numbered sequence on one
                 canvas, with a timing manifest (path, duration_ms, start_ms, plays) that declares the alpha and
                 colour interpretation. Every written frame is decoded and checked.
  convert        change canvas (fit, fill, pad or none, never a silent crop), channel depth (8, 16, float .npy),
                 colour interpretation (the values are converted between sRGB and linear, not relabelled) and alpha
                 (straight, premultiplied, matted onto a colour, or dropped only when fully opaque); every output is
                 read back and compared with what was intended.
  supersample    filter a render made at a higher resolution down to the delivery size in associated linear light,
                 with several filters side by side, reporting overshoot (ringing) and edge sharpness for each.
  retime         move frame durations onto a coarser clock (GIF 10 ms ticks, a frame rate) by carrying the rounding
                 error forward, honouring a minimum delay and keeping chosen boundaries, with per-frame drift.
  apng           animated PNG with plays, per-frame delays and a blend choice (source replaces the region; over
                 composites onto the previous canvas); the file is decoded the way a player composites it and
                 compared frame by frame with the source.
  webp           animated WebP, lossless or lossy at a quality, decoded and compared (worst error, PSNR per frame).
  gif            one shared palette built from all frames (or a sample plus named frames), dither off by default,
                 binary transparency or a matte colour, disposal to background, delays on 10 ms ticks by carried
                 rounding with a 20 ms floor; decoded and compared.
  delivery-test  encode representative frames with the intended video settings through ffmpeg, decode them back and
                 compare with the master: PSNR, SSIM, lost and thickened edges, block structure and chroma bleed on
                 saturated edges, with a side-by-side sheet of the worst area.
  batch          run a per-frame command over a folder ({in} and {out} in the template), writing each result to a
                 temporary name and renaming it into place, keyed on the input's hash and the command, so an
                 interrupted job resumes without redoing finished frames or reusing stale ones.

Usage:
  frame_export.py sequence (--input-dir renders/ | --input anim.gif) --out-dir seq/ [--fps 24 | --durations ...]
      [--alpha straight] [--encoding srgb] [--prefix frame_] [--start 1] [--plays 1]
  frame_export.py convert --frames dir/ --out-dir out/ [--canvas 1920x1080 --place fit] [--out-encoding linear]
      [--out-alpha premultiplied|straight|matte:#101010|drop] [--bits 8|16|float]
  frame_export.py supersample --input big.png --out-dir dir/ (--size WxH | --factor 4) [--filters box,lanczos,bicubic]
  frame_export.py retime --manifest seq.json --out new.json (--tick 10 [--min-delay 20] | --fps 30) [--keep 12,40]
  frame_export.py apng|webp|gif --manifest seq.json --out anim.png [--plays 0] [--blend source|over]
      [--lossless | --quality 90] [--matte "#ffffff"] [--palette-frames all|sample:8] [--include-frames 3,17]
  frame_export.py delivery-test --manifest seq.json --out-dir test/ [--codec libx264 --crf 18 --pix-fmt yuv420p]
      [--sample 6] [--ffmpeg path] [--extra "-tune animation"] [--keep-encoded]
  frame_export.py batch --frames dir/ --out-dir out/ --command "python tool.py op --input {in} --out {out}" [--suffix .png]
  frame_export.py --self-test
Every write refuses to replace an existing file without --force and never writes over an input. Requires numpy,
Pillow and scipy; delivery-test also needs ffmpeg (imageio-ffmpeg's or one on PATH), reported NOT RUN without it.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import (emit_json, finding, finite, list_frames, load_json, natural_key, overall, parse_floats,  # noqa: E402
                      parse_hex, read_image, write_bytes, write_image, write_text)

TOOL = "frame_export"


def parse_size(text):
    m = re.fullmatch(r"\s*(\d+)\s*[x,]\s*(\d+)\s*", str(text))
    if not m:
        raise ValueError(f"size must be WIDTHxHEIGHT, got {text!r}")
    return int(m.group(1)), int(m.group(2))


# ---------------------------------------------------------------- manifests and frames
def load_manifest(path):
    data = load_json(path)
    base = Path(path).resolve().parent
    rows = []
    for i, row in enumerate(data.get("frames") or []):
        p = Path(row["path"])
        rows.append({"path": p if p.is_absolute() else base / p,
                     "duration_ms": finite(row.get("duration_ms"), f"frames[{i}].duration_ms", 0)})
    if not rows:
        raise ValueError("the manifest lists no frames")
    return rows, data


def rgba_frames(rows):
    out = []
    for r in rows:
        arr, info = read_image(r["path"])
        colour, alpha = cc.split_alpha(arr)
        if colour.shape[-1] == 1:
            colour = np.repeat(colour, 3, -1)
        if alpha is None:
            alpha = np.ones(colour.shape[:2])
        out.append(np.concatenate([colour, alpha[..., None]], -1))
    if len({f.shape for f in out}) != 1:
        raise ValueError("frames differ in size; run convert with a canvas first")
    return out


def to_u8(rgba):
    return np.round(np.clip(rgba, 0, 1) * 255).astype(np.uint8)


def compare_decoded(source, decoded):
    """Per-frame worst channel error (8-bit codes) and PSNR on premultiplied RGBA code values."""
    rows = []
    for i, (s, d) in enumerate(zip(source, decoded)):
        sp = np.concatenate([s[..., :3] * s[..., 3:4], s[..., 3:4]], -1)
        dp = np.concatenate([d[..., :3] * d[..., 3:4], d[..., 3:4]], -1)
        err = np.abs(sp - dp)
        mse = float(np.mean(err ** 2))
        rows.append({"frame": i, "max_code_error": int(round(float(err.max()) * 255)),
                     "psnr_db": "inf" if mse == 0 else round(10 * math.log10(1 / mse), 3)})
    return rows


# ---------------------------------------------------------------- sequence
def cmd_sequence(args):
    findings = []
    if args.input:
        frames, delays, loop, fmt = read_animation(args.input)
        durations = [float(d) for d in delays]
        sources = [args.input]
        if args.plays is not None:
            plays = args.plays
        elif fmt == "GIF":              # the NETSCAPE field counts repeats after the first play; absent means once
            plays = 1 if loop is None else (0 if loop == 0 else loop + 1)
        else:                           # APNG num_plays and WebP loop count are plays, 0 meaning endless
            plays = 1 if loop is None else loop
    else:
        paths = list_frames(args.input_dir, args.pattern)
        frames = [read_image(p)[0] for p in paths]
        sources = paths
        n = len(frames)
        if args.durations:
            durations = parse_floats(args.durations, "durations")
            if len(durations) != n:
                raise ValueError(f"{len(durations)} durations for {n} frames")
        elif args.fps:
            durations = [1000.0 / finite(args.fps, "fps", 0.001)] * n
        else:
            raise ValueError("a folder needs --fps or --durations")
        plays = args.plays if args.plays is not None else 1
    if args.holds:
        for item in args.holds.split(","):
            i, _, ms = item.partition("=")
            durations[int(i)] = finite(float(ms), "hold", 0)
    shapes = {f.shape[:2] for f in frames}
    if len(shapes) != 1:
        raise ValueError(f"frames have {len(shapes)} different sizes; normalise them with convert first, choosing how "
                         "each is placed on the canvas")
    out_dir = Path(args.out_dir)
    rows, start = [], 0.0
    for i, (f, d) in enumerate(zip(frames, durations)):
        name = f"{args.prefix}{int(args.start) + i:0{int(args.padding)}d}.png"
        bits = 16 if args.bits == "16" else 8
        write_image(out_dir / name, f, bits=bits, force=args.force, sources=sources)
        back, _ = read_image(out_dir / name)
        if back.shape != f.shape or np.abs(back - f).max() > (0.6 / (65535 if bits == 16 else 255)):
            findings.append(finding("FAIL", "decode-mismatch", "a written frame does not decode to what was intended", frame=name))
        rows.append({"path": name, "duration_ms": round(d, 4), "start_ms": round(start, 4)})
        start += d
    manifest = {"kind": "frame sequence", "canvas": [frames[0].shape[1], frames[0].shape[0]], "alpha": args.alpha,
                "encoding": args.encoding, "plays": plays, "total_ms": round(start, 4), "frames": rows}
    write_text(out_dir / args.manifest_name, json.dumps(manifest, indent=1) + "\n", args.force, sources)
    if any(d < 20 for d in durations):
        findings.append(finding("WARN", "short-durations", "some exposures are under 20 ms; GIF and many browsers cannot "
                                "show them, so retime before encoding"))
    return {"tool": TOOL, "operation": "sequence", "frames": len(rows), "canvas": manifest["canvas"],
            "manifest": str(out_dir / args.manifest_name), "total_ms": manifest["total_ms"], "plays": plays,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- convert
def place_on_canvas(rgba_assoc, canvas, place):
    """rgba_assoc: associated linear colour + alpha. Returns the canvas image and the placement used."""
    h, w = rgba_assoc.shape[:2]
    cw, ch = canvas
    if (w, h) == (cw, ch):
        return rgba_assoc, {"placement": "same size"}
    if place == "none":
        raise ValueError(f"frame is {w}x{h}, the canvas {cw}x{ch}: choose --place fit, fill or pad (no silent crop or stretch)")
    if place == "pad":
        if w > cw or h > ch:
            raise ValueError("pad cannot place a frame larger than the canvas; use fit or fill")
        out = np.zeros((ch, cw, 4))
        ox, oy = (cw - w) // 2, (ch - h) // 2
        out[oy:oy + h, ox:ox + w] = rgba_assoc
        return out, {"placement": "pad", "offset": [ox, oy]}
    scale = min(cw / w, ch / h) if place == "fit" else max(cw / w, ch / h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    resized = cc.resize(rgba_assoc, (nw, nh), "lanczos")
    out = np.zeros((ch, cw, 4))
    ox, oy = (cw - nw) // 2, (ch - nh) // 2
    ys, xs = max(0, oy), max(0, ox)
    ye, xe = min(ch, oy + nh), min(cw, ox + nw)
    out[ys:ye, xs:xe] = resized[ys - oy:ye - oy, xs - ox:xe - ox]
    return out, {"placement": place, "scale": round(scale, 6), "offset": [ox, oy]}


def cmd_convert(args):
    paths = list_frames(args.frames, args.pattern)
    out_dir = Path(args.out_dir)
    canvas = parse_size(args.canvas) if args.canvas else None
    findings, rows = [], []
    for p in paths:
        arr, info = read_image(p)
        enc_in = args.in_encoding if args.in_encoding != "auto" else ("linear" if p.suffix.lower() in (".npy", ".hdr") else "srgb")
        colour, alpha = cc.split_alpha(arr)
        if colour.shape[-1] == 1:
            colour = np.repeat(colour, 3, -1)
        if alpha is None:
            alpha = np.ones(colour.shape[:2])
        lin = cc.to_linear(colour, enc_in)
        assoc = lin if args.in_alpha == "premultiplied" else cc.premultiply(lin, alpha)
        work = np.concatenate([assoc, alpha[..., None]], -1)
        placement = {"placement": "same size"}
        if canvas:
            work, placement = place_on_canvas(work, canvas, args.place)
        a = np.clip(work[..., 3], 0, 1)
        out_alpha = args.out_alpha
        if out_alpha.startswith("matte:"):
            matte = cc.srgb_decode(np.asarray(parse_hex(out_alpha.split(":", 1)[1])[0]))
            colour_out = work[..., :3] + matte * (1 - a[..., None])
            alpha_out = None
        elif out_alpha == "drop":
            if a.min() < 1 - 1e-6:
                raise ValueError(f"{p.name} has partial coverage; dropping alpha would show premultiplied fringes. "
                                 "Use matte:#rrggbb or keep alpha")
            colour_out, alpha_out = work[..., :3], None
        elif out_alpha == "premultiplied":
            colour_out, alpha_out = work[..., :3], a
        else:
            colour_out, alpha_out = cc.unpremultiply(work[..., :3], a), a
        coded = cc.from_linear(colour_out, args.out_encoding)
        out = cc.join_alpha(coded, alpha_out)
        suffix = ".npy" if args.bits == "float" else ".png"
        target = out_dir / (p.stem + suffix)
        if suffix == ".png":
            clipped = float(np.mean((out < 0) | (out > 1)))
            if clipped > 0:
                findings.append(finding("WARN", "clipped", "values outside 0..1 were clipped by the PNG write; use --bits float "
                                        "to keep scene-linear light", frame=p.name, fraction=round(clipped, 6)))
        if args.out_encoding == "linear" and args.bits == "8":
            findings.append(finding("WARN", "linear-in-8-bits", "linear light in 8 bits bands in the shadows; use 16 or float"))
        write_image(target, out, bits=16 if args.bits == "16" else 8, force=args.force, sources=[p])
        back, _ = read_image(target)
        tol = 1e-6 if suffix == ".npy" else 0.6 / (65535 if args.bits == "16" else 255)
        err = float(np.abs(back - (np.clip(out, 0, 1) if suffix == ".png" else out)).max())
        ok = back.shape == out.shape and err <= tol + (3e-7 if suffix == ".npy" else 0)
        if not ok:
            findings.append(finding("FAIL", "decode-mismatch", "the written file does not decode to the intended values",
                                    frame=p.name, max_error=err))
        rows.append({"input": p.name, "output": target.name, "in": {"encoding": enc_in, "alpha": args.in_alpha, "bits": info.get("bits")},
                     **placement, "decoded_ok": ok})
    if args.place in ("fill",) and canvas:
        findings.append(finding("WARN", "cropped-to-fill", "fill crops whatever does not fit the canvas; check the edges"))
    findings = list({(f["code"], json.dumps(f.get("details", {}), sort_keys=True)): f for f in findings}.values())
    return {"tool": TOOL, "operation": "convert", "frames": len(rows), "out_dir": str(out_dir),
            "out": {"encoding": args.out_encoding, "alpha": args.out_alpha, "bits": args.bits,
                    "canvas": list(canvas) if canvas else None}, "per_frame": rows[:500],
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- supersample
def cmd_supersample(args):
    arr, info = read_image(args.input)
    colour, alpha = cc.split_alpha(arr)
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, -1)
    enc = "linear" if Path(args.input).suffix.lower() in (".npy", ".hdr") else "srgb"
    a = np.ones(colour.shape[:2]) if alpha is None else alpha
    assoc = np.concatenate([cc.premultiply(cc.to_linear(colour, enc), a), a[..., None]], -1)
    h, w = assoc.shape[:2]
    if args.size:
        tw, th = parse_size(args.size)
    else:
        k = int(args.factor)
        if k < 1 or w % k or h % k:
            raise ValueError("--factor must divide the input size exactly (render at a whole multiple of the delivery size)")
        tw, th = w // k, h // k
    rows, panels = [], []
    out_dir = Path(args.out_dir)
    for name in [f.strip() for f in args.filters.split(",") if f.strip()]:
        small = cc.resize(assoc, (tw, th), name)
        overshoot = float(np.mean((small[..., :3] < -1e-6) | (small[..., 3:4] - small[..., :3] < -1e-6) & (small[..., 3:4] > 0)))
        al = np.clip(small[..., 3], 0, 1)
        straight = cc.unpremultiply(small[..., :3], al)
        coded = np.clip(cc.from_linear(straight, enc), 0, 1)
        out = cc.join_alpha(coded, al if alpha is not None else None)
        target = out_dir / f"{Path(args.input).stem}_{name}.png"
        write_image(target, out, bits=16, force=args.force, sources=[args.input])
        lum = coded @ cc.LUMA_709
        gy, gx = np.gradient(lum)
        rows.append({"filter": name, "output": str(target), "ringing_fraction": round(overshoot, 6),
                     "edge_sharpness": round(float(np.percentile(np.hypot(gx, gy), 99)), 5)})
        panels.append(coded)
    if args.sheet:
        zoom = int(args.zoom)
        crop = [p[:min(th, 64), :min(tw, 96)] for p in panels]
        big = [np.repeat(np.repeat(c, zoom, 0), zoom, 1) for c in crop]
        write_image(args.sheet, cc.hstack_sheet(big, gap=8), force=args.force, sources=[args.input])
    findings = [finding("PASS", "judge-at-size", "compare the outputs at 1x on the delivery display, moving if the result "
                        "moves; ringing shows as light or dark halos on hard edges")]
    worst = max(rows, key=lambda r: r["ringing_fraction"])
    if worst["ringing_fraction"] > 0.001:
        findings.append(finding("WARN", "ringing", "a filter with negative lobes overshoots on hard edges", filter=worst["filter"],
                                fraction=worst["ringing_fraction"]))
    return {"tool": TOOL, "operation": "supersample", "input": dict(info, path=str(args.input)), "from": [w, h],
            "to": [tw, th], "linear_light": True, "filters": rows, "sheet": args.sheet,
            "note": "the render must scale every spatial quantity (stroke widths, blur radii, offsets) by the same factor",
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- retime
def retime_ticks(durations, tick, min_delay=0.0):
    """Cumulative rounding onto a tick: each frame ends on the tick nearest its exact end time, so rounding error
    never accumulates. A frame shorter than the floor (min_delay rounded up to a tick, at least one tick) is raised,
    and the following frames absorb it because they still aim at their own exact end times."""
    floor = max(math.ceil(min_delay / tick), 1) * tick
    delivered, last = [], 0.0
    for b in np.cumsum(durations):
        d = max(round(b / tick) * tick - last, floor)
        delivered.append(d)
        last += d
    return delivered


def cmd_retime(args):
    rows, data = load_manifest(args.manifest)
    durations = [r["duration_ms"] for r in rows]
    findings = []
    keep = [int(k) for k in args.keep.split(",")] if args.keep else []
    out_rows = []
    if args.tick:
        tick = finite(args.tick, "tick", 0.001)
        delivered = retime_ticks(durations, tick, finite(args.min_delay, "min delay", 0))
        exact, got = np.cumsum(durations), np.cumsum(delivered)
        missed = [k for k in keep if 0 <= k < len(exact) and abs(got[k] - exact[k]) > tick / 2 + 1e-9]
        if missed:
            findings.append(finding("WARN", "kept-boundary-moved", "a boundary you asked to keep moved by more than half a "
                                    "tick because earlier frames were raised to the minimum; shorten or merge those frames",
                                    frames=missed))
        for i, (r, d) in enumerate(zip(rows, delivered)):
            out_rows.append({"path": str(Path(r["path"]).name), "duration_ms": d, "requested_ms": durations[i],
                             "boundary_drift_ms": round(float(got[i] - exact[i]), 4)})
        raised = [i for i, (a, d) in enumerate(zip(durations, delivered)) if d > a + tick / 2 and d <= args.min_delay + 1e-9]
        if raised:
            findings.append(finding("WARN", "raised-to-minimum", "frames shorter than the minimum delay were raised; the "
                                    "animation is longer than requested. Merge frames or use APNG/WebP", frames=raised[:50]))
        total_drift = float(got[-1] - exact[-1])
        mode = {"tick_ms": tick, "min_delay_ms": args.min_delay}
    elif args.fps:
        fps = finite(args.fps, "fps", 0.001)
        starts = np.concatenate([[0.0], np.cumsum(durations)])
        n_out = int(round(starts[-1] * fps / 1000.0))
        shown = [int(np.searchsorted(starts, (k + 0.5) * 1000.0 / fps, side="right") - 1) for k in range(n_out)]
        shown = [min(max(s, 0), len(rows) - 1) for s in shown]
        counts = [shown.count(i) for i in range(len(rows))]
        dropped = [i for i, c in enumerate(counts) if c == 0]
        for k, s in enumerate(shown):
            out_rows.append({"path": str(Path(rows[s]["path"]).name), "duration_ms": round(1000.0 / fps, 6), "source_frame": s})
        if dropped:
            findings.append(finding("WARN", "dropped-frames", "source frames that no output frame shows: they were shorter "
                                    "than one output frame", frames=dropped[:50]))
        total_drift = n_out * 1000.0 / fps - float(starts[-1])
        mode = {"fps": fps, "sampling": "each output frame shows the source frame on screen at its centre time"}
    else:
        raise ValueError("give --tick or --fps")
    out = dict(data, frames=out_rows, retimed=mode)
    base = Path(args.manifest).resolve().parent
    out_path = Path(args.out).resolve()
    if out_path.parent != base:
        for r in out["frames"]:
            r["path"] = str((base / r["path"]).resolve())
    write_text(args.out, json.dumps(out, indent=1) + "\n", args.force, [args.manifest])
    if abs(total_drift) > 0.5:
        findings.append(finding("PASS", "total-length-changed", "the delivered total differs from the request",
                                drift_ms=round(total_drift, 3)))
    return {"tool": TOOL, "operation": "retime", "mode": mode, "frames_in": len(rows), "frames_out": len(out_rows),
            "total_drift_ms": round(total_drift, 4), "output": str(args.out), "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- animated encoders
def read_animation(path):
    """Every frame of an animated file as float RGBA, its delay in ms, the loop field and the format. The frame is
    loaded before its delay is read: Pillow's WebP reader only updates the duration when a frame is decoded, so a
    delay read straight after seek() belongs to the previous frame."""
    from PIL import Image
    frames, delays = [], []
    with Image.open(path) as im:
        loop, fmt = im.info.get("loop"), im.format
        for i in range(getattr(im, "n_frames", 1)):
            im.seek(i)
            im.load()
            delays.append(int(im.info.get("duration", 0) or 0))
            frames.append(np.asarray(im.convert("RGBA"), dtype=np.float64) / 255.0)
    return frames, delays, loop, fmt


def decode_all(path):
    frames, delays, loop, _ = read_animation(path)
    return frames, delays, loop


def expand_by_time(frames, delays, durations):
    """Decoded frames may be fewer (identical neighbours merged); map each source frame to the decoded frame on
    screen at its exposure midpoint."""
    starts = np.concatenate([[0.0], np.cumsum(delays)])
    mids = np.cumsum(durations) - np.asarray(durations) / 2
    idx = [min(int(np.searchsorted(starts, m, side="right") - 1), len(frames) - 1) for m in mids]
    return [frames[i] for i in idx]


def encode_report(kind, args, rows, source, out, extra, findings):
    frames, delays, loop = decode_all(out)
    durations = [r["duration_ms"] for r in rows]
    matched = expand_by_time(frames, delays, durations)
    cmp_rows = compare_decoded(source, matched)
    worst = max(r["max_code_error"] for r in cmp_rows)
    report = {"tool": TOOL, "operation": kind, "output": str(out), "bytes": Path(out).stat().st_size,
              "frames_source": len(rows), "frames_decoded": len(frames), "decoded_delays_ms": delays[:240],
              "decoded_total_ms": int(sum(delays)), "requested_total_ms": round(float(sum(durations)), 3),
              "loop_field": loop, "worst_code_error": worst, "per_frame": cmp_rows[:240]}
    report.update(extra)
    return report, worst


def cmd_apng(args):
    from PIL import Image, PngImagePlugin
    rows, data = load_manifest(args.manifest)
    source = rgba_frames(rows)
    durations = [max(1, int(round(r["duration_ms"]))) for r in rows]
    plays = int(args.plays if args.plays is not None else data.get("plays", 1))
    blend = {"source": PngImagePlugin.Blend.OP_SOURCE, "over": PngImagePlugin.Blend.OP_OVER}[args.blend]
    images = [Image.fromarray(to_u8(f)) for f in source]
    buffer = io.BytesIO()
    images[0].save(buffer, format="PNG", save_all=True, append_images=images[1:], duration=durations,
                   loop=0 if plays == 0 else plays, disposal=PngImagePlugin.Disposal.OP_NONE, blend=blend,
                   default_image=False)
    write_bytes(args.out, buffer.getvalue(), args.force, [r["path"] for r in rows])
    findings = []
    report, worst = encode_report("apng", args, rows, source, args.out, {"blend": args.blend, "plays": plays}, findings)
    if worst > 1:
        findings.append(finding("FAIL", "composited-mismatch", "the frames a player composites differ from the source: with "
                                "blend over, pixels cannot become more transparent; use --blend source", worst=worst))
    if report["loop_field"] != (0 if plays == 0 else plays):
        findings.append(finding("FAIL", "play-count", "the written play count is not the requested one"))
    report.update(findings=findings, status=overall(findings))
    return report


def cmd_webp(args):
    from PIL import Image
    rows, data = load_manifest(args.manifest)
    source = rgba_frames(rows)
    durations = [max(1, int(round(r["duration_ms"]))) for r in rows]
    plays = int(args.plays if args.plays is not None else data.get("plays", 1))
    images = [Image.fromarray(to_u8(f)) for f in source]
    buffer = io.BytesIO()
    opts = dict(lossless=True, quality=100, method=6) if args.lossless else dict(lossless=False, quality=int(args.quality), method=6)
    images[0].save(buffer, format="WEBP", save_all=True, append_images=images[1:], duration=durations,
                   loop=0 if plays == 0 else plays, allow_mixed=False, **opts)
    write_bytes(args.out, buffer.getvalue(), args.force, [r["path"] for r in rows])
    findings = []
    report, worst = encode_report("webp", args, rows, source, args.out, {"lossless": bool(args.lossless),
                                                                        "quality": None if args.lossless else int(args.quality)}, findings)
    if args.lossless and worst > 1:
        findings.append(finding("FAIL", "lossless-mismatch", "a lossless encode decoded differently from the source", worst=worst))
    if not args.lossless:
        low = [r for r in report["per_frame"] if r["psnr_db"] != "inf" and r["psnr_db"] < 35]
        if low:
            findings.append(finding("WARN", "lossy-damage", "frames below 35 dB: look at small text and edges, or raise quality",
                                    frames=[r["frame"] for r in low][:50]))
    report.update(findings=findings, status=overall(findings))
    return report


def shared_palette(frames_u8, colours, choose):
    from PIL import Image
    picks = frames_u8 if choose is None else [frames_u8[i] for i in choose]
    sheet = np.concatenate([f[..., :3].reshape(-1, 3) for f in picks])[None]
    pal_img = Image.fromarray(sheet).quantize(colors=colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    return pal_img


def cmd_gif(args):
    from PIL import Image
    rows, data = load_manifest(args.manifest)
    source = rgba_frames(rows)
    durations = [r["duration_ms"] for r in rows]
    delays = retime_ticks(durations, 10.0, 20.0)
    plays = int(args.plays if args.plays is not None else data.get("plays", 1))
    findings = []
    matte = cc.srgb_decode(np.asarray(parse_hex(args.matte)[0])) if args.matte else None
    flat, transparent = [], []
    for f in source:
        a = f[..., 3:4]
        if matte is not None:
            lin = cc.srgb_decode(f[..., :3]) * a + matte * (1 - a)
            flat.append(np.concatenate([cc.srgb_encode(lin), np.ones_like(a)], -1))
            transparent.append(np.zeros(a.shape[:2], bool))
        else:
            soft = (a > 0.02) & (a < 0.98)
            if soft.any():
                findings.append(finding("WARN", "soft-alpha-in-gif", "GIF transparency is on or off: soft edges become "
                                        "jagged or carry a fringe on other backgrounds; give --matte with the real background"))
            flat.append(f)
            transparent.append(a[..., 0] < 0.5)
    u8 = [to_u8(f) for f in flat]
    reserve = any(t.any() for t in transparent)
    colours = 255 if reserve else 256
    if args.palette_frames == "all":
        choose = None
    else:
        n = int(args.palette_frames.split(":")[1])
        choose = sorted({int(round(i * (len(u8) - 1) / max(n - 1, 1))) for i in range(n)} |
                        {int(v) for v in (args.include_frames.split(",") if args.include_frames else [])})
    pal_img = shared_palette(u8, colours, choose)
    pal = pal_img.getpalette()[:3 * colours]
    images = []
    for f, t in zip(u8, transparent):
        q = Image.fromarray(f[..., :3]).quantize(palette=pal_img, dither=Image.Dither.FLOYDSTEINBERG if args.dither else Image.Dither.NONE)
        idx = np.asarray(q).copy()
        if reserve:
            idx[t] = 255
        im = Image.frombytes("P", q.size, idx.astype(np.uint8).tobytes())   # indices as they are, no requantising
        im.putpalette(pal + [0, 0, 0] * (256 - colours))
        images.append(im)
    buffer = io.BytesIO()
    # palette= makes Pillow write the colours once, as the global table; without it every delta frame repeats a
    # 768-byte local table
    save = dict(save_all=True, append_images=images[1:], duration=[int(d) for d in delays], disposal=2, optimize=False,
                palette=bytes(pal + [0, 0, 0] * (256 - colours)))
    if plays != 1:
        save["loop"] = 0 if plays == 0 else plays - 1
    if reserve:
        save["transparency"] = 255
    images[0].save(buffer, format="GIF", **save)
    write_bytes(args.out, buffer.getvalue(), args.force, [r["path"] for r in rows])
    source_cmp = [np.concatenate([f[..., :3], (~t[..., None]).astype(float)], -1) if reserve else f
                  for f, t in zip(flat, transparent)]
    report, worst = encode_report("gif", args, [dict(r, duration_ms=d) for r, d in zip(rows, delays)], source_cmp, args.out,
                                  {"palette_colours": colours, "palette_from": "all frames" if choose is None else choose,
                                   "dither": bool(args.dither), "delays_ms": delays, "matte": args.matte}, findings)
    if worst > 48:
        findings.append(finding("WARN", "palette-miss", "some frame decodes far from its source: its colours are missing from "
                                "the palette sample; include that frame with --include-frames", worst=worst))
    if any(d > r + 5 for d, r in zip(delays, durations)):
        findings.append(finding("WARN", "delays-raised", "delays under 20 ms were raised; the GIF runs longer than requested"))
    report.update(findings=list({f["code"]: f for f in findings}.values()), status=overall(findings))
    return report


# ---------------------------------------------------------------- delivery test
def find_ffmpeg(explicit=None):
    if explicit:
        return explicit if Path(explicit).exists() else None
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # imageio-ffmpeg is optional; fall back to PATH
        return shutil.which("ffmpeg")


def edge_map(lum, thr):
    from scipy.ndimage import sobel
    return np.hypot(sobel(lum, 0), sobel(lum, 1)) > thr


def grid_step_ratio(lum, period=8):
    """Mean luma step across the block-grid lines (between pixels 7|8, 15|16, ...) over the mean step everywhere, both
    axes. About 1 when nothing favours the grid. The delivery test divides the decoded value by the master's, so
    artwork whose own edges sit on the grid does not read as blocking."""
    dx, dy = np.abs(np.diff(lum, axis=1)), np.abs(np.diff(lum, axis=0))
    on = (dx[:, period - 1::period].sum() + dy[period - 1::period, :].sum()) / (dx[:, period - 1::period].size + dy[period - 1::period, :].size)
    return float(on / max((dx.sum() + dy.sum()) / (dx.size + dy.size), 1e-12))


def cmd_delivery_test(args):
    ff = find_ffmpeg(args.ffmpeg)
    if not ff:
        return {"tool": TOOL, "operation": "delivery-test", "status": "NOT RUN",
                "reason": "no ffmpeg found (imageio-ffmpeg, PATH or --ffmpeg)"}
    from scipy.ndimage import binary_dilation
    rows, data = load_manifest(args.manifest)
    n = len(rows)
    k = min(int(args.sample), n)
    pick = sorted({int(round(i * (n - 1) / max(k - 1, 1))) for i in range(k)})
    masters = []
    for i in pick:
        arr, _ = read_image(rows[i]["path"])
        colour, alpha = cc.split_alpha(arr)
        if colour.shape[-1] == 1:
            colour = np.repeat(colour, 3, -1)
        if alpha is not None:
            bg = cc.srgb_decode(np.asarray(parse_hex(args.background)[0]))
            colour = cc.srgb_encode(cc.srgb_decode(colour) * alpha[..., None] + bg * (1 - alpha[..., None]))
        masters.append(np.clip(colour, 0, 1))
    h, w = masters[0].shape[:2]
    out_dir = Path(args.out_dir)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for j, m in enumerate(masters):
            write_image(tmp / f"m_{j:04d}.png", m, bits=16)
        encoded = tmp / f"enc{args.container}"
        enc_cmd = [ff, "-v", "error", "-y", "-framerate", str(args.fps), "-i", str(tmp / "m_%04d.png"), "-c:v", args.codec,
                   "-pix_fmt", args.pix_fmt]
        if args.crf is not None:
            enc_cmd += ["-crf", str(args.crf)]
        if args.preset:
            enc_cmd += ["-preset", args.preset]
        enc_cmd += ["-vf", f"scale=out_color_matrix={args.matrix}:out_range={args.range}:flags=bicubic+accurate_rnd+full_chroma_int",
                    "-colorspace", args.matrix, "-color_range", args.range]
        enc_cmd += shlex.split(args.extra) if args.extra else []
        enc_cmd += [str(encoded)]
        r = subprocess.run(enc_cmd, capture_output=True, text=True)
        if r.returncode:
            raise ValueError("ffmpeg encode failed: " + r.stderr[-500:])
        dec_cmd = [ff, "-v", "error", "-y", "-i", str(encoded), "-vf",
                   f"scale=in_color_matrix={args.matrix}:in_range={args.range}:flags=bicubic+accurate_rnd+full_chroma_int",
                   "-pix_fmt", "rgb48be", str(tmp / "d_%04d.png")]
        r = subprocess.run(dec_cmd, capture_output=True, text=True)
        if r.returncode:
            raise ValueError("ffmpeg decode failed: " + r.stderr[-500:])
        decoded = [read_image(tmp / f"d_{j + 1:04d}.png")[0][..., :3] for j in range(len(masters))]
        size = encoded.stat().st_size
        version = subprocess.run([ff, "-version"], capture_output=True, text=True).stdout.splitlines()[0]
        kept = None
        if args.keep_encoded:
            kept = write_bytes(out_dir / f"delivery_test{args.container}", encoded.read_bytes(), args.force)
    from quality_metrics import ssim_maps, valid_mean
    per, worst_area = [], None
    for j, (m, d) in enumerate(zip(masters, decoded)):
        lm, ld = m @ cc.LUMA_709, d @ cc.LUMA_709
        mse = float(np.mean((m - d) ** 2))
        smap, _ = ssim_maps(lm, ld)
        em, ed = edge_map(lm, args.edge_threshold), edge_map(ld, args.edge_threshold)
        lost = float(np.mean(em & ~binary_dilation(ed, iterations=1))) / max(float(em.mean()), 1e-9)
        added = float(np.mean(ed & ~binary_dilation(em, iterations=1))) / max(float(em.mean()), 1e-9)
        diff = np.abs(d - m).max(-1)
        bx = grid_step_ratio(ld) / max(grid_step_ratio(lm), 1e-9) if min(w, h) > 16 else 1.0
        cm = m[..., :3] - lm[..., None]
        cd = d[..., :3] - ld[..., None]
        sat_edges = edge_map(np.abs(cm).max(-1), args.edge_threshold)
        bleed = float(np.abs(cd - cm).max(-1)[binary_dilation(sat_edges, iterations=2)].mean()) if sat_edges.any() else 0.0
        per.append({"frame": rows[pick[j]]["path"].name, "psnr_db": "inf" if mse == 0 else round(10 * math.log10(1 / mse), 3),
                    "ssim_luma": round(valid_mean(smap, 11), 5), "lost_edge_share": round(lost, 4),
                    "spurious_edge_share": round(added, 4), "block_boundary_ratio": round(float(bx), 3),
                    "chroma_error_on_coloured_edges": round(bleed, 5)})
        y, x = np.unravel_index(int(np.argmax(cc.box(diff, 8))), diff.shape)
        if worst_area is None or diff[y, x] > worst_area[0]:
            worst_area = (float(diff[y, x]), j, x, y)
    findings = []
    if args.sheet:
        _, j, x, y = worst_area
        x0, y0 = max(0, min(w - 96, x - 48)), max(0, min(h - 64, y - 32))
        crops = [masters[j][y0:y0 + 64, x0:x0 + 96], decoded[j][y0:y0 + 64, x0:x0 + 96],
                 np.clip(np.abs(decoded[j] - masters[j])[y0:y0 + 64, x0:x0 + 96] * 4, 0, 1)]
        big = [np.repeat(np.repeat(c, 4, 0), 4, 1) for c in crops]
        write_image(out_dir / args.sheet, cc.hstack_sheet(big, gap=8), force=args.force)
    if any(p["lost_edge_share"] > 0.05 for p in per):
        findings.append(finding("WARN", "lost-lines", "over 5% of the master's edges are missing after encoding: thin lines "
                                "or small type are dissolving; raise bitrate, change the artwork or the delivery size"))
    if any(p["chroma_error_on_coloured_edges"] > 0.05 for p in per) and args.pix_fmt.endswith("420p"):
        findings.append(finding("WARN", "chroma-bleed", "colour smears across saturated edges: 4:2:0 halves colour "
                                "resolution; try yuv444p where the host accepts it, or redesign the coloured detail"))
    if any(p["block_boundary_ratio"] > 1.5 for p in per):
        findings.append(finding("WARN", "blocking", "steps on the 8-pixel grid are 1.5 times stronger than in the master: "
                                "visible blocks"))
    findings.append(finding("PASS", "watch-the-decode", "numbers locate damage; play the decoded file at speed on the target "
                            "device before approving"))
    return {"tool": TOOL, "operation": "delivery-test", "ffmpeg": {"path": ff, "version": version},
            "settings": {"codec": args.codec, "crf": args.crf, "pix_fmt": args.pix_fmt, "preset": args.preset,
                         "matrix": args.matrix, "range": args.range, "extra": args.extra},
            "frames_tested": len(per), "encoded_bytes": size, "encoded_file": kept, "per_frame": per,
            "sheet": str(out_dir / args.sheet) if args.sheet else None, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- resumable batch
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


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


def cmd_batch(args):
    paths = list_frames(args.frames, args.pattern)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if out_dir.resolve() == Path(args.frames).resolve():
        raise ValueError("--out-dir must differ from the source folder")
    journal_path = out_dir / ".batch_journal.json"
    journal = json.loads(journal_path.read_text(encoding="utf-8")) if journal_path.exists() else {}
    template = args.command
    if "{in}" not in template or "{out}" not in template:
        raise ValueError("the command needs {in} and {out}")
    cmd_hash = hashlib.sha256(template.encode("utf-8")).hexdigest()[:16]
    done, skipped, failed, stale = [], [], [], []
    for p in paths:
        target = out_dir / (p.stem + (args.suffix or p.suffix))
        key = p.name
        src_hash = sha256_file(p)
        entry = journal.get(key)
        if entry and entry.get("input_sha256") == src_hash and entry.get("command") == cmd_hash and target.exists() \
                and sha256_file(target) == entry.get("output_sha256") and not args.force:
            skipped.append(key)
            continue
        if entry and target.exists() and not args.force:
            stale.append(key)
        temp = out_dir / f".{target.stem}.partial{target.suffix}"
        if temp.exists():
            temp.unlink()
        argv = [a.replace("{in}", str(p)).replace("{out}", str(temp)) for a in shlex.split(template, posix=os.name != "nt")]
        argv = [a.strip('"') for a in argv]
        r = subprocess.run(argv, capture_output=True, text=True)
        if r.returncode not in (0,) or not temp.exists():
            failed.append({"frame": key, "exit": r.returncode, "stderr": (r.stderr or r.stdout)[-300:]})
            if temp.exists():
                temp.unlink()
            continue
        if target.exists() and not args.force and key not in stale:
            temp.unlink()
            raise FileExistsError(f"output exists and is not from this batch: {target}; pass --force")
        _replace(temp, target)
        journal[key] = {"input_sha256": src_hash, "command": cmd_hash, "output": target.name, "output_sha256": sha256_file(target)}
        journal_path.write_text(json.dumps(journal, indent=1), encoding="utf-8")
        done.append(key)
    findings = []
    if failed:
        findings.append(finding("FAIL", "frames-failed", "some frames failed; fix and rerun, finished frames are kept",
                                frames=failed[:20]))
    if stale:
        findings.append(finding("PASS", "stale-redone", "outputs from an earlier input or command were redone", frames=stale[:50]))
    return {"tool": TOOL, "operation": "batch", "frames": len(paths), "done": len(done), "skipped_up_to_date": len(skipped),
            "failed": len(failed), "journal": str(journal_path), "command_key": cmd_hash,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    ns = argparse.Namespace
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src = tmp / "renders"
        src.mkdir()
        yy, xx = np.mgrid[0:40, 0:64]
        for i in range(6):
            a = np.clip((12 - np.hypot(xx - 12 - 7 * i, yy - 20)) / 2, 0, 1)
            col = np.stack([0.9 * np.ones_like(a), 0.3 + 0.1 * i * np.ones_like(a), 0.2 * np.ones_like(a)], -1)
            write_image(src / f"r{i}.png", np.concatenate([col, a[..., None]], -1), bits=16)
        sb = dict(input=None, input_dir=src, pattern="*.png", fps=None, durations="33.3,33.3,33.3,33.3,33.3,500", holds=None,
                  alpha="straight", encoding="srgb", prefix="f_", start=1, padding=4, plays=0, bits="8",
                  manifest_name="seq.json", force=False)
        s = cmd_sequence(ns(out_dir=tmp / "seq", **sb))
        assert s["frames"] == 6 and s["status"] == "PASS", s
        results["sequence"] = "PASS"
        # Retime onto GIF ticks: cumulative rounding keeps the total; a 12 ms frame is raised to 20.
        assert retime_ticks([33.3] * 6, 10.0) == [30, 40, 30, 30, 40, 30]
        assert retime_ticks([12, 50, 50], 10.0, 20.0)[0] == 20
        rt = cmd_retime(ns(manifest=tmp / "seq" / "seq.json", out=tmp / "seq" / "gif.json", tick=10.0, min_delay=20.0, fps=None,
                           keep=None, force=False))
        assert abs(rt["total_drift_ms"]) < 5.0, rt
        rf = cmd_retime(ns(manifest=tmp / "seq" / "seq.json", out=tmp / "seq" / "f30.json", tick=None, min_delay=20.0, fps=30.0,
                           keep=None, force=False))
        assert rf["frames_out"] == round(666.5 * 30 / 1000), rf
        results["retime"] = "PASS"
        # APNG: source blend decodes exactly; over blend fails when coverage moves away.
        ab = dict(manifest=tmp / "seq" / "seq.json", plays=None, force=False)
        a1 = cmd_apng(ns(out=tmp / "a.png", blend="source", **ab))
        assert a1["worst_code_error"] <= 1 and a1["status"] == "PASS", a1
        a2 = cmd_apng(ns(out=tmp / "b.png", blend="over", **ab))
        assert a2["status"] == "FAIL", a2["worst_code_error"]
        results["apng"] = {"source_blend_worst": a1["worst_code_error"], "over_blend_worst": a2["worst_code_error"]}
        w1 = cmd_webp(ns(out=tmp / "a.webp", lossless=True, quality=90, **ab))
        assert w1["worst_code_error"] <= 1, w1
        w2 = cmd_webp(ns(out=tmp / "b.webp", lossless=False, quality=60, **ab))
        assert w2["bytes"] < w1["bytes"] or w2["worst_code_error"] > 0
        results["webp"] = {"lossless_worst": w1["worst_code_error"], "lossy_worst": w2["worst_code_error"]}
        g1 = cmd_gif(ns(out=tmp / "a.gif", matte="#202020", palette_frames="all", include_frames=None, dither=False, **ab))
        assert g1["worst_code_error"] <= 12 and g1["decoded_total_ms"] == sum(g1["delays_ms"]), g1["worst_code_error"]
        g2 = cmd_gif(ns(out=tmp / "b.gif", matte=None, palette_frames="sample:2", include_frames="3", dither=False, **ab))
        assert any(f["code"] == "soft-alpha-in-gif" for f in g2["findings"])
        results["gif"] = {"matte_worst": g1["worst_code_error"]}
        # Convert: sRGB straight to linear premultiplied float, then back; and a refusal to drop partial alpha.
        cb = dict(pattern="*.png", in_encoding="auto", in_alpha="straight", canvas=None, place="none", force=False)
        c1 = cmd_convert(ns(frames=src, out_dir=tmp / "lin", out_encoding="linear", out_alpha="premultiplied", bits="float", **cb))
        assert c1["status"] != "FAIL", c1
        lin = np.load(tmp / "lin" / "r2.npy")
        orig, _ = read_image(src / "r2.png")
        assert np.abs(lin[..., :3] - cc.srgb_decode(orig[..., :3]) * orig[..., 3:4]).max() < 1e-6
        c2 = cmd_convert(ns(frames=src, out_dir=tmp / "pad", out_encoding="srgb", out_alpha="straight", bits="16",
                            **dict(cb, canvas="96x48", place="pad")))
        assert c2["per_frame"][0]["offset"] == [16, 4]
        try:
            cmd_convert(ns(frames=src, out_dir=tmp / "drop", out_encoding="srgb", out_alpha="drop", bits="8", **cb))
            raise AssertionError("dropping partial alpha was allowed")
        except ValueError:
            pass
        try:
            cmd_convert(ns(frames=src, out_dir=tmp / "crop", out_encoding="srgb", out_alpha="straight", bits="8",
                           **dict(cb, canvas="32x32", place="none")))
            raise AssertionError("a size change without a placement was allowed")
        except ValueError:
            pass
        results["convert"] = "PASS"
        # Supersample: a 4x render of a thin line; Lanczos rings, box does not.
        big = np.zeros((160, 160, 3))
        big[:, 78:82] = 1.0
        write_image(tmp / "big.png", big, bits=16)
        ss = cmd_supersample(ns(input=tmp / "big.png", out_dir=tmp / "ss", size=None, factor=4, filters="box,lanczos",
                                sheet=tmp / "ss_sheet.png", zoom=4, force=False))
        ring = {r["filter"]: r["ringing_fraction"] for r in ss["filters"]}
        assert ring["box"] == 0 and ring["lanczos"] > 0, ring
        results["supersample"] = ring
        # Batch: a copy command runs once, then resumes with nothing to do; a changed input is redone.
        cmd = f'"{sys.executable}" -c "import shutil,sys; shutil.copy(sys.argv[1], sys.argv[2])" {{in}} {{out}}'
        b1 = cmd_batch(ns(frames=src, pattern="*.png", out_dir=tmp / "batch", command=cmd, suffix=None, force=False))
        b2 = cmd_batch(ns(frames=src, pattern="*.png", out_dir=tmp / "batch", command=cmd, suffix=None, force=False))
        assert b1["done"] == 6 and b2["skipped_up_to_date"] == 6 and b2["done"] == 0, (b1, b2)
        write_image(src / "r3.png", np.zeros((40, 64, 4)), force=True)
        b3 = cmd_batch(ns(frames=src, pattern="*.png", out_dir=tmp / "batch", command=cmd, suffix=None, force=False))
        assert b3["done"] == 1 and b3["skipped_up_to_date"] == 5, b3
        results["batch"] = "PASS"
        # Delivery test through ffmpeg when one is present.
        ff = find_ffmpeg()
        if ff:
            dt = cmd_delivery_test(ns(manifest=tmp / "seq" / "seq.json", out_dir=tmp / "dt", sample=3, ffmpeg=None, codec="libx264",
                                      crf=23, pix_fmt="yuv420p", preset="medium", matrix="bt709", range="tv", extra=None,
                                      container=".mp4", fps=24, background="#ffffff", edge_threshold=0.1, sheet="dt.png",
                                      keep_encoded=True, force=False))
            assert (tmp / "dt" / "delivery_test.mp4").stat().st_size == dt["encoded_bytes"], dt
            assert dt["frames_tested"] == 3 and all(p["psnr_db"] == "inf" or p["psnr_db"] > 25 for p in dt["per_frame"]), dt
            results["delivery_test"] = {"psnr": [p["psnr_db"] for p in dt["per_frame"]], "ffmpeg": dt["ffmpeg"]["version"][:40]}
        else:
            results["delivery_test"] = "NOT RUN (no ffmpeg)"
        try:
            cmd_sequence(ns(out_dir=tmp / "seq", **sb))
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
        results["overwrite_refused"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="operation")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")

    p = sub.add_parser("sequence", parents=[common], help="ordered frames on one canvas with a timing manifest")
    p.add_argument("--input-dir")
    p.add_argument("--input", help="an animated GIF, APNG or WebP")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--fps", type=float)
    p.add_argument("--durations", help="comma-separated milliseconds, one per frame")
    p.add_argument("--holds", help="index=ms pairs that override durations, for example 0=400,11=800")
    p.add_argument("--alpha", default="straight", choices=["straight", "premultiplied", "none"])
    p.add_argument("--encoding", default="srgb", choices=["srgb", "linear"])
    p.add_argument("--prefix", default="frame_")
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--padding", type=int, default=4)
    p.add_argument("--plays", type=int, help="0 for endless")
    p.add_argument("--bits", default="8", choices=["8", "16"])
    p.add_argument("--manifest-name", default="sequence.json")

    p = sub.add_parser("convert", parents=[common], help="canvas, depth, colour and alpha conversion with checks")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--in-encoding", default="auto", choices=["auto", "srgb", "linear"])
    p.add_argument("--in-alpha", default="straight", choices=["straight", "premultiplied"])
    p.add_argument("--canvas", help="output canvas WxH")
    p.add_argument("--place", default="none", choices=["none", "fit", "fill", "pad"])
    p.add_argument("--out-encoding", default="srgb", choices=["srgb", "linear"])
    p.add_argument("--out-alpha", default="straight", help="straight, premultiplied, matte:#rrggbb or drop")
    p.add_argument("--bits", default="8", choices=["8", "16", "float"])

    p = sub.add_parser("supersample", parents=[common], help="downscale a high-resolution render with filter comparison")
    p.add_argument("--input", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--size", help="delivery size WxH")
    p.add_argument("--factor", type=int, default=2, help="whole-number reduction when --size is not given")
    p.add_argument("--filters", default="box,bilinear,bicubic,lanczos")
    p.add_argument("--sheet", help="crops of each filter's result, enlarged with nearest neighbour")
    p.add_argument("--zoom", type=int, default=4)

    p = sub.add_parser("retime", parents=[common], help="move durations onto a coarser clock")
    p.add_argument("--manifest", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--tick", type=float, help="clock step in ms (10 for GIF)")
    p.add_argument("--min-delay", type=float, default=20.0)
    p.add_argument("--fps", type=float, help="resample onto a frame rate instead")
    p.add_argument("--keep", help="frame indices whose end boundary must land on its nearest tick")

    for name, helptext in (("apng", "animated PNG, decoded and compared"), ("webp", "animated WebP, decoded and compared"),
                           ("gif", "GIF with one shared palette, decoded and compared")):
        p = sub.add_parser(name, parents=[common], help=helptext)
        p.add_argument("--manifest", required=True)
        p.add_argument("--out", required=True)
        p.add_argument("--plays", type=int, help="0 for endless (default: the manifest's)")
        if name == "apng":
            p.add_argument("--blend", default="source", choices=["source", "over"])
        if name == "webp":
            p.add_argument("--lossless", action="store_true")
            p.add_argument("--quality", type=int, default=90)
        if name == "gif":
            p.add_argument("--matte", help="flatten soft alpha onto this background (#rrggbb)")
            p.add_argument("--palette-frames", default="all", help="all, or sample:N")
            p.add_argument("--include-frames", help="indices always in the palette sample")
            p.add_argument("--dither", action="store_true", help="Floyd-Steinberg (crawls on flat colour)")

    p = sub.add_parser("delivery-test", parents=[common], help="encode and decode with the real codec, then compare")
    p.add_argument("--manifest", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--sample", type=int, default=6)
    p.add_argument("--ffmpeg")
    p.add_argument("--codec", default="libx264")
    p.add_argument("--crf", type=int, default=18)
    p.add_argument("--pix-fmt", default="yuv420p")
    p.add_argument("--preset", default="medium")
    p.add_argument("--matrix", default="bt709")
    p.add_argument("--range", default="tv", choices=["tv", "pc"])
    p.add_argument("--container", default=".mp4")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--extra", help="more encoder arguments, as in the production command")
    p.add_argument("--background", default="#000000", help="what transparent frames are composited over")
    p.add_argument("--edge-threshold", type=float, default=0.1)
    p.add_argument("--sheet", default="delivery_sheet.png")
    p.add_argument("--keep-encoded", action="store_true", help="also write the encoded sample clip to --out-dir, to play on the "
                   "target device")

    p = sub.add_parser("batch", parents=[common], help="resumable per-frame command over a folder")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--command", required=True, help="command template with {in} and {out}")
    p.add_argument("--suffix", help="output suffix (default the input's)")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    if not args.operation:
        parser.error("choose a subcommand or --self-test")
    gone = cc.missing("PIL", "scipy")
    if gone:
        emit_json(cc.not_run(TOOL, gone, {"operation": args.operation}))
        return 0
    try:
        if args.operation == "sequence" and not (args.input or args.input_dir):
            raise ValueError("give --input-dir or --input")
        report = {"sequence": cmd_sequence, "convert": cmd_convert, "supersample": cmd_supersample, "retime": cmd_retime,
                  "apng": cmd_apng, "webp": cmd_webp, "gif": cmd_gif, "delivery-test": cmd_delivery_test,
                  "batch": cmd_batch}[args.operation](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError, KeyError) as exc:
        emit_json({"tool": TOOL, "operation": args.operation, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, getattr(args, "report", None), args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
