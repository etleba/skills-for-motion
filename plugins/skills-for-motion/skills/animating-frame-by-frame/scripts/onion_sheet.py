#!/usr/bin/env python3
"""Onion skins, in-between and contact sheets, timing charts, and spacing measured on drawings.

Subcommands:
  onion    light-table composites: for each frame (or one --frame), earlier drawings tinted one colour and later
           ones another, fading with distance, multiplied onto paper so lines darken as graphite does, with the
           current drawing on top. Dark-on-light and transparent line art both work. --stack keeps the older
           behaviour: a comma list of images stacked with --opacity, the last at full strength.
  sheet    a labelled grid of frames (a range, every Nth, or all) at --scale, each cell numbered and, given a
           manifest or exposure sheet, marked with its exposure; for flipping through roughs, reviewing
           in-betweens and comparing passes side by side.
  chart    in-betweens between two keys: from {"start": {name: [x, y]}, "end": {...}} with --count, spacing
           (linear, slow-out, slow-in, slow-in-out, halves-in, halves-out; the older names ease-in, ease-out and
           ease-in-out are accepted) and an optional arc of --arc-height pixels for named points, which follows
           the spacing so every drawing lies on the arc; writes the positions and a timing-chart picture with
           the keys long, the middle breakdown medium and in-betweens short, as on a drawing's margin.
  spacing  where a feature is in each frame (the centroid of pixels near --track-colour, or of the darkest blob
           in --region), or supplied samples {"samples": [{"t": 0, "position": [x, y]}]}: step per frame,
           velocity, acceleration, holds, evenly spaced runs (which read mechanical), the largest step against
           --max-step-px (strobing) and how far the path bows from its chord.

Usage:
  onion_sheet.py onion --frames dir/ --out-dir out/ [--frame 12] [--before 2 --after 1] [--opacity 0.35]
      [--falloff 0.6] [--before-colour "#d23c3c"] [--after-colour "#2f6fd6"] [--paper "#ffffff"] [--force]
  onion_sheet.py onion --stack a.png,b.png,c.png --output o.png [--opacity 0.22] [--force]
  onion_sheet.py sheet --frames dir/ --output sheet.png [--range 1-24] [--every 1] [--columns 6] [--scale 0.5]
      [--manifest m.json | --exposure-sheet x.json] [--force]
  onion_sheet.py chart KEYS.json --output positions.json [--count 3] [--spacing slow-in-out] [--arc-joints hand]
      [--arc-height 12] [--chart chart.png] [--force]
  onion_sheet.py spacing (--frames dir/ (--track-colour "#c03020" [--tolerance 0.12] | --region x,y,w,h)
      | --samples s.json) [--fps 24] [--max-step-px 20]
  onion_sheet.py --self-test
Requires numpy and Pillow (scipy for blob tracking).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _fbf_ops as ops  # noqa: E402
from _fbf_io import (dumps, emit_json, fail_report, finding, finite, list_frames, load_json, output_folder,  # noqa: E402
                     overall, parse_hex, parse_region, read_image, write_bytes, write_image, write_text)

TOOL = "onion_sheet"


# ---------------------------------------------------------------- onion skins
def ink_density(array):
    """How much a drawing darkens paper, 0..1, and its line colour: from alpha for transparent art, from
    darkness for drawings on white."""
    colour, alpha = ops.rgb_of(array)
    dark = 1 - colour @ ops.LUMA_601
    density = np.clip(alpha if alpha is not None else dark, 0, 1)
    if alpha is not None:
        density = density * np.clip(np.maximum(dark, 0.15), 0, 1) / max(float(np.clip(np.maximum(dark, 0.15), 0, 1).max()), 1e-6)
        density = np.where(alpha > 0, np.maximum(density, alpha * 0.15), 0)
    return density, colour


def light_table(frames, index, before, after, opacity, falloff, before_rgb, after_rgb, paper_rgb):
    h, w = frames[0].shape[:2]
    out = np.ones((h, w, 3)) * np.asarray(paper_rgb)
    order = [(index - k, before_rgb, k) for k in range(before, 0, -1)] + \
            [(index + k, after_rgb, k) for k in range(after, 0, -1)]
    for j, tint, k in order:
        if 0 <= j < len(frames):
            d, _ = ink_density(frames[j])
            d = d * opacity * (falloff ** (k - 1))
            out = out * (1 - d[..., None] + d[..., None] * np.asarray(tint))
    d, colour = ink_density(frames[index])
    line = colour if frames[index].shape[-1] in (2, 4) else np.zeros_like(colour)
    if frames[index].shape[-1] not in (2, 4):
        return np.minimum(out, colour)          # an opaque drawing on paper: keep its own marks exactly
    return out * (1 - d[..., None] + d[..., None] * line)


def cmd_onion(args):
    if args.stack:
        # the older stack: every image but the last at --opacity, composited over the previous ones
        files = [Path(p) for p in args.stack.split(",")]
        layers = [ops.rgb_of(read_image(p)[0]) for p in files]
        h, w = layers[0][0].shape[:2]
        colour, alpha = np.zeros((h, w, 3)), np.zeros((h, w))
        for i, (c, a) in enumerate(layers):
            a = np.ones((h, w)) if a is None else a
            a = a * (args.opacity if i < len(layers) - 1 else 1.0)
            colour, alpha = ops.over(ops.premultiply(c, a), a, colour, alpha)
        image = np.concatenate([ops.unpremultiply(colour, alpha), alpha[..., None]], -1)
        write_image(args.output, image, force=args.force, sources=files)
        return {"tool": TOOL, "operation": "onion (stack)", "layers": len(files), "output": str(args.output),
                "status": "PASS"}
    paths = list_frames(args.frames, args.pattern)
    frames = [read_image(p)[0] for p in paths]
    if len({f.shape[:2] for f in frames}) != 1:
        raise ValueError("frames must share one size")
    out = output_folder(args.out_dir, args.force)
    targets = [args.frame - 1] if args.frame else range(len(frames))
    if args.frame and not 0 <= args.frame - 1 < len(frames):
        raise ValueError("--frame is outside the sequence (frames count from 1)")
    written = []
    for i in targets:
        img = light_table(frames, i, args.before, args.after, finite(args.opacity, "opacity", 0, 1),
                          finite(args.falloff, "falloff", 0, 1), parse_hex(args.before_colour)[0],
                          parse_hex(args.after_colour)[0], parse_hex(args.paper)[0])
        name = f"onion_{paths[i].stem}.png"
        write_image(out / name, img, force=args.force, sources=paths)
        written.append(name)
    return {"tool": TOOL, "operation": "onion", "frames": len(frames), "written": len(written), "out_dir": str(out),
            "before": args.before, "after": args.after, "status": "PASS",
            "note": f"earlier drawings in {args.before_colour}, later in {args.after_colour}"}


# ---------------------------------------------------------------- sheets
def _parse_range(text, n):
    if not text:
        return 1, n
    a, _, b = text.partition("-")
    lo, hi = int(a), int(b or a)
    if not 1 <= lo <= hi <= n:
        raise ValueError(f"--range must lie within 1-{n}")
    return lo, hi


def cmd_sheet(args):
    from PIL import Image, ImageDraw
    paths = list_frames(args.frames, args.pattern)
    lo, hi = _parse_range(args.range, len(paths))
    chosen = list(range(lo, hi + 1, max(1, args.every)))
    labels = {}
    if args.manifest:
        data = load_json(args.manifest)
        fps = float(data.get("fps", args.fps))
        for i, row in enumerate(data["frames"]):
            labels[i + 1] = f"x{row['duration_us'] * fps / 1e6:.2g}"
    elif args.exposure_sheet:
        from exposure_sheet import expand, normalise
        sheet = normalise(load_json(args.exposure_sheet))
        expanded = [expand(column) for column in sheet["columns"]]
        for f in range(1, max(len(per) for per in expanded) + 1):
            new = [str(per[f - 1]) for per in expanded
                   if f <= len(per) and per[f - 1] is not None and (f == 1 or per[f - 1] != per[f - 2])]
            labels[f] = " ".join(new) if new else "held"      # the drawings that start on this frame, in every column
    cells = []
    for f in chosen:
        array, _ = read_image(paths[f - 1])
        colour, alpha = ops.rgb_of(array)
        if alpha is not None:
            colour = colour * alpha[..., None] + (1 - alpha[..., None])
        im = Image.fromarray(np.round(np.clip(colour, 0, 1) * 255).astype(np.uint8))
        if args.scale != 1:
            im = im.resize((max(1, round(im.width * args.scale)), max(1, round(im.height * args.scale))),
                           Image.Resampling.LANCZOS if args.scale < 1 else Image.Resampling.NEAREST)
        cells.append((f, im))
    cw, ch = max(c[1].width for c in cells), max(c[1].height for c in cells)
    cols = max(1, min(args.columns, len(cells)))
    rows = math.ceil(len(cells) / cols)
    pad, label_h = 6, 14
    sheet = Image.new("RGB", (cols * (cw + pad) + pad, rows * (ch + pad + label_h) + pad), (236, 236, 232))
    draw = ImageDraw.Draw(sheet)
    for k, (f, im) in enumerate(cells):
        x = pad + (k % cols) * (cw + pad)
        y = pad + (k // cols) * (ch + pad + label_h)
        sheet.paste(im, (x, y + label_h))
        draw.text((x + 1, y + 1), f"{f}" + (f"  {labels[f]}" if f in labels else ""), fill=(20, 20, 20))
    import io
    buf = io.BytesIO()
    sheet.save(buf, format="PNG")
    write_bytes(args.output, buf.getvalue(), args.force, paths)
    return {"tool": TOOL, "operation": "sheet", "cells": len(cells), "frames": [c[0] for c in cells],
            "size": list(sheet.size), "output": str(args.output), "status": "PASS"}


# ---------------------------------------------------------------- charts
SPACINGS = {
    "linear": lambda t: t,
    "slow-out": lambda t: t * t, "ease-in": lambda t: t * t,
    "slow-in": lambda t: 1 - (1 - t) * (1 - t), "ease-out": lambda t: 1 - (1 - t) * (1 - t),
    "slow-in-out": lambda t: t * t * (3 - 2 * t), "ease-in-out": lambda t: t * t * (3 - 2 * t),
}


def chart_positions(count, spacing):
    """Parametric positions u (0 at the first key, 1 at the second) for count in-betweens."""
    if count < 0:
        raise ValueError("--count must be 0 or more")
    if spacing in ("halves-in", "halves-out"):
        us = [1 - 0.5 ** k for k in range(1, count + 1)]
        if spacing == "halves-out":
            us = [1 - u for u in reversed(us)]
        return [0.0] + us + [1.0]
    if spacing not in SPACINGS:
        raise ValueError(f"--spacing must be one of {', '.join(sorted(SPACINGS) + ['halves-in', 'halves-out'])}")
    return [SPACINGS[spacing](i / (count + 1)) for i in range(count + 2)]


def inbetween_points(start, end, us, arc_joints=(), arc_height=0.0):
    frames = []
    for i, u in enumerate(us):
        pts = {}
        for k in sorted(set(start) & set(end)):
            x = start[k][0] + (end[k][0] - start[k][0]) * u
            y = start[k][1] + (end[k][1] - start[k][1]) * u
            if k in arc_joints:
                y -= 4 * arc_height * u * (1 - u)      # the arc follows the spacing, so drawings sit on one curve
            pts[k] = [round(x, 4), round(y, 4)]
        frames.append({"index": i, "u": round(u, 6), "points": pts})
    return frames


def chart_image(us, width=420, height=70):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (width, height), (250, 250, 246))
    d = ImageDraw.Draw(im)
    x0, x1, y = 20, width - 20, height // 2
    d.line([(x0, y), (x1, y)], fill=(40, 40, 40), width=1)
    n = len(us) - 1
    mid = n // 2 if n >= 2 else None
    for i, u in enumerate(us):
        x = x0 + u * (x1 - x0)
        size = 18 if i in (0, n) else (12 if i == mid else 7)
        d.line([(x, y - size), (x, y + size)], fill=(20, 20, 20) if i in (0, n) else (60, 60, 160), width=1)
        d.text((x - 3, y + size + 2), str(i + 1), fill=(20, 20, 20))
    return im


def cmd_chart(args):
    data = load_json(args.keys)
    start, end = data.get("start"), data.get("end")
    if not isinstance(start, dict) or not isinstance(end, dict):
        raise ValueError("KEYS needs start and end objects of named [x, y] points")
    us = chart_positions(args.count, args.spacing)
    joints = [j for j in args.arc_joints.split(",") if j] if args.arc_joints else []
    frames = inbetween_points(start, end, us, joints, finite(args.arc_height, "arc_height"))
    result = {"tool": TOOL, "operation": "chart", "spacing": args.spacing, "count": args.count,
              "frames": frames, "steps_u": [round(b - a, 6) for a, b in zip(us, us[1:])]}
    write_text(args.output, dumps(result), args.force, [args.keys])
    if args.chart:
        import io
        buf = io.BytesIO()
        chart_image(us).save(buf, format="PNG")
        write_bytes(args.chart, buf.getvalue(), args.force, [args.keys])
        result["chart"] = str(args.chart)
    result["status"] = "PASS"
    return result


# ---------------------------------------------------------------- spacing
def track_frames(paths, colour=None, tolerance=0.12, region=None):
    samples = []
    for p in paths:
        array, _ = read_image(p)
        rgb, alpha = ops.rgb_of(array)
        pos = None
        if colour is not None:
            mask = np.linalg.norm(rgb - np.asarray(colour), axis=-1) <= tolerance
            if alpha is not None:
                mask &= alpha > 0.5
            if mask.any():
                ys, xs = np.nonzero(mask)
                pos = [float(xs.mean()), float(ys.mean())]
        else:
            x, y, w, h = region
            c = ops.blob_centroid(ops.grey(array)[y:y + h, x:x + w], "dark")
            if c:
                pos = [c[0] + x, c[1] + y]
        samples.append(pos)
    return samples


def spacing_report(positions, times, max_step=None, fps=None):
    rows, findings = [], []
    pts = [np.asarray(p, float) for p in positions]
    steps = [float(np.linalg.norm(b - a)) for a, b in zip(pts, pts[1:])]
    vel = []
    for i, (a, b) in enumerate(zip(pts, pts[1:])):
        dt = times[i + 1] - times[i]
        if dt <= 0:
            raise ValueError("sample times must increase")
        v = (b - a) / dt
        vel.append({"t": round((times[i] + times[i + 1]) / 2, 6), "step": round(steps[i], 4),
                    "velocity": [round(float(c), 4) for c in v], "speed": round(float(np.linalg.norm(v)), 4)})
    acc = []
    for a, b in zip(vel, vel[1:]):
        dt = b["t"] - a["t"]
        g = (np.asarray(b["velocity"]) - np.asarray(a["velocity"])) / dt
        acc.append({"t": round((a["t"] + b["t"]) / 2, 6), "acceleration": [round(float(c), 4) for c in g],
                    "magnitude": round(float(np.linalg.norm(g)), 4)})
    holds = [i + 1 for i, s in enumerate(steps) if s < 0.25]
    moving = [s for s in steps if s >= 0.25]
    even_runs, run = [], [0]
    for i in range(1, len(steps)):
        if steps[i] >= 0.25 and steps[i - 1] >= 0.25 and abs(steps[i] - steps[i - 1]) <= 0.08 * max(steps[i], steps[i - 1]):
            run.append(i)
        else:
            if len(run) >= 4:
                even_runs.append([run[0], run[-1] + 1])
            run = [i]
    if len(run) >= 4:
        even_runs.append([run[0], run[-1] + 1])
    if even_runs:
        findings.append(finding("WARN", "even-spacing", "runs of four or more equal steps: the move will read "
                                "mechanical or floaty unless that is the intent. Favour the keys (slow in or out) or "
                                "add a breakdown off the middle", runs=even_runs[:10]))
    if max_step and moving and max(moving) > max_step:
        big = [i + 1 for i, s in enumerate(steps) if s > max_step]
        findings.append(finding("WARN", "large-step", f"steps of up to {max(moving):.1f} px exceed {max_step} px: the "
                                "drawing will strobe at this cadence. Add in-betweens, shoot on ones there, or use a "
                                "smear or motion lines", frames=big[:20]))
    chord = pts[-1] - pts[0]
    length = float(np.linalg.norm(chord))
    sag = 0.0
    if length > 1e-9:
        nrm = np.array([-chord[1], chord[0]]) / length
        sag = max(float(abs((p - pts[0]) @ nrm)) for p in pts)
    report = {"steps": [round(s, 4) for s in steps], "velocity": vel, "acceleration": acc, "holds_after_sample": holds,
              "path_length": round(sum(steps), 3), "chord": round(length, 3), "arc_sag_px": round(sag, 3),
              "largest_step": round(max(steps), 4) if steps else 0.0}
    if fps:
        report["largest_step_px_per_second"] = round(report["largest_step"] * fps, 2)
    return report, findings


def cmd_spacing(args):
    if args.samples:
        spec = load_json(args.samples)
        raw = spec.get("samples", [])
        if len(raw) < 3:
            raise ValueError("samples need at least three entries")
        rows = sorted(({"t": finite(s.get("t", i), f"samples[{i}].t"),
                        "p": [finite(v, "position") for v in s.get("position", s.get("value"))]}
                       for i, s in enumerate(raw)), key=lambda r: r["t"])
        positions, times, names = [r["p"] for r in rows], [r["t"] for r in rows], None
    else:
        paths = list_frames(args.frames, args.pattern)
        colour = parse_hex(args.track_colour)[0] if args.track_colour else None
        first, _ = read_image(paths[0])
        region = parse_region(args.region, first.shape) if args.region else None
        if colour is None and region is None:
            raise ValueError("give --track-colour or --region to find the feature")
        found = track_frames(paths, colour, finite(args.tolerance, "tolerance", 0), region)
        lost = [p.name for p, f in zip(paths, found) if f is None]
        if len([f for f in found if f]) < 3:
            raise ValueError("the feature was found in fewer than three frames")
        keep = [(p.name, f, i) for i, (p, f) in enumerate(zip(paths, found)) if f is not None]
        fps = finite(args.fps, "fps", 1e-6)
        positions, times, names = [k[1] for k in keep], [k[2] / fps for k in keep], [k[0] for k in keep]
    report, findings = spacing_report(positions, times, args.max_step_px, args.fps)
    if not args.samples and lost:
        findings.append(finding("WARN", "feature-lost", "the feature was not found in some frames", frames=lost[:20]))
    findings = findings or [finding("PASS", "spacing-measured", "no even runs or oversized steps found")]
    return {"tool": TOOL, "operation": "spacing", "samples": len(positions), "frames": names,
            "positions": [[round(c, 3) for c in p] for p in positions], **report, "findings": findings,
            "status": overall(findings), "note": "spacing is measured, not judged: watch the move at speed"}


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image, ImageDraw
    us = chart_positions(3, "halves-in")
    assert us == [0.0, 0.5, 0.75, 0.875, 1.0]
    lin = chart_positions(3, "linear")
    pts = inbetween_points({"hand": [0, 100]}, {"hand": [100, 100]}, chart_positions(3, "slow-in-out"), ["hand"], 20)
    ys = [f["points"]["hand"][1] for f in pts]
    assert ys[0] == 100 and ys[-1] == 100 and min(ys) < 85, ys
    xs = [f["points"]["hand"][0] for f in pts]
    # every drawing sits on the same parabola y = 100 - 4*20*u*(1-u) with u = x / 100
    assert all(abs(y - (100 - 80 * (x / 100) * (1 - x / 100))) < 1e-3 for x, y in zip(xs, ys))
    old = inbetween_points({"a": [0, 0]}, {"a": [10, 0]}, chart_positions(1, "ease-in"))
    assert old[1]["points"]["a"][0] == 2.5 and lin[1] == 0.25
    # measured spacing: an evenly spaced run is flagged; a slow-in is not
    times = [i / 24 for i in range(8)]
    even, f1 = spacing_report([[10 * i, 0] for i in range(8)], times, 30, 24)
    assert any(f["code"] == "even-spacing" for f in f1)
    eased, f2 = spacing_report([[100 * (1 - (1 - i / 7) ** 2), 0] for i in range(8)], times, 30, 24)
    assert not f2 and eased["largest_step"] < 30, f2
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        frames = root / "f"
        frames.mkdir()
        xs = [10, 14, 22, 34, 46, 54, 58, 60]
        for i, x in enumerate(xs):
            im = Image.new("RGB", (80, 40), (255, 255, 255))
            ImageDraw.Draw(im).ellipse([x - 4, 16, x + 4, 24], outline=(20, 20, 20), fill=(200, 40, 30), width=1)
            im.save(frames / f"d{i + 1:02d}.png")
        rep = cmd_spacing(argparse.Namespace(samples=None, frames=str(frames), pattern="*.png", track_colour="#c8281e",
                                             tolerance=0.15, region=None, fps=12, max_step_px=10))
        assert np.allclose([p[0] for p in rep["positions"]], xs, atol=0.3), rep["positions"]
        assert any(f["code"] == "large-step" for f in rep["findings"])
        on = cmd_onion(argparse.Namespace(stack=None, frames=str(frames), pattern="*.png", out_dir=str(root / "onion"),
                                          frame=4, before=2, after=1, opacity=0.4, falloff=0.6, before_colour="#d23c3c",
                                          after_colour="#2f6fd6", paper="#ffffff", force=False))
        img = np.asarray(Image.open(root / "onion" / "onion_d04.png")).astype(int)
        assert img[20, 34][0] > 150 and img[20, 34][1] < 100, img[20, 34]          # the current drawing, unchanged
        assert img[20, 22][0] > img[20, 22][2] and img[20, 22].max() < 255, img[20, 22]   # earlier: reddish ghost
        assert img[20, 46][2] > img[20, 46][0], img[20, 46]                          # later: bluish ghost
        sh = cmd_sheet(argparse.Namespace(frames=str(frames), pattern="*.png", range="2-7", every=2, columns=3,
                                          scale=0.5, manifest=None, exposure_sheet=None, fps=24,
                                          output=str(root / "sheet.png"), force=False))
        assert sh["frames"] == [2, 4, 6]
        stack = cmd_onion(argparse.Namespace(stack=f"{frames / 'd01.png'},{frames / 'd02.png'}", output=str(root / "s.png"),
                                             opacity=0.22, force=False))
        assert stack["layers"] == 2
        keys = root / "keys.json"
        keys.write_text(json.dumps({"start": {"hand": [0, 50]}, "end": {"hand": [200, 50]}}))
        ch = cmd_chart(argparse.Namespace(keys=str(keys), output=str(root / "pos.json"), count=5, spacing="slow-in",
                                          arc_joints="hand", arc_height=10, chart=str(root / "chart.png"), force=False))
        assert len(ch["frames"]) == 7 and ch["steps_u"][0] > ch["steps_u"][-1]
        try:
            cmd_chart(argparse.Namespace(keys=str(keys), output=str(root / "pos.json"), count=5, spacing="slow-in",
                                         arc_joints="", arc_height=0, chart=None, force=False))
            raise AssertionError("existing output must not be replaced without --force")
        except FileExistsError:
            pass
    return {"tool": TOOL, "self_test": "PASS", "checks": ["halves", "arc follows spacing", "older ease names",
                                                          "even spacing flagged", "slow-in passes", "tracked spacing",
                                                          "large step", "light-table onion", "sheet", "stack",
                                                          "chart", "refuse overwrite"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("onion")
    p.add_argument("--frames")
    p.add_argument("--pattern", default="*")
    p.add_argument("--out-dir")
    p.add_argument("--frame", type=int, help="one frame (from 1) instead of all")
    p.add_argument("--before", type=int, default=2)
    p.add_argument("--after", type=int, default=1)
    p.add_argument("--opacity", type=float, default=0.35)
    p.add_argument("--falloff", type=float, default=0.6)
    p.add_argument("--before-colour", default="#d23c3c")
    p.add_argument("--after-colour", default="#2f6fd6")
    p.add_argument("--paper", default="#ffffff")
    p.add_argument("--stack", help="comma list of images for the older opacity stack")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("sheet")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*")
    p.add_argument("--output", required=True)
    p.add_argument("--range")
    p.add_argument("--every", type=int, default=1)
    p.add_argument("--columns", type=int, default=6)
    p.add_argument("--scale", type=float, default=0.5)
    p.add_argument("--manifest")
    p.add_argument("--exposure-sheet")
    p.add_argument("--fps", type=float, default=24)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("chart")
    p.add_argument("keys")
    p.add_argument("--output", required=True)
    p.add_argument("--count", type=int, default=3)
    p.add_argument("--spacing", default="slow-in-out")
    p.add_argument("--arc-joints", default="")
    p.add_argument("--arc-height", type=float, default=0.0)
    p.add_argument("--chart")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("spacing")
    p.add_argument("--frames")
    p.add_argument("--pattern", default="*")
    p.add_argument("--track-colour")
    p.add_argument("--tolerance", type=float, default=0.12, help="RGB distance (0..1.7) from the tracked colour")
    p.add_argument("--region")
    p.add_argument("--samples")
    p.add_argument("--fps", type=float, default=24)
    p.add_argument("--max-step-px", type=float)
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose onion, sheet, chart or spacing, or --self-test")
    try:
        if args.cmd == "onion":
            if args.stack and not args.output:
                raise ValueError("--stack needs --output")
            if not args.stack and not (args.frames and args.out_dir):
                raise ValueError("onion needs --frames and --out-dir, or --stack and --output")
            report = cmd_onion(args)
        elif args.cmd == "sheet":
            report = cmd_sheet(args)
        elif args.cmd == "chart":
            report = cmd_chart(args)
        else:
            if not (args.samples or args.frames):
                raise ValueError("give --frames or --samples")
            report = cmd_spacing(args)
        emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report.get("status") == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
