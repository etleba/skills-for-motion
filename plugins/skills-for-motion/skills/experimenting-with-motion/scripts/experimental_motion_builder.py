#!/usr/bin/env python3
"""Make visible roughs: motion sketches, phase studies, transform studies, poke loops and glitch variants, as
SVG and as real frames that can be sheeted, measured and compared.

Subcommands (each keeps the flags of the earlier builder):
  sketch           a dot driven by two coupled oscillators along its own traced path
  phase            several sine lines at spread phases (an interference study); the frames drift one phase step
  transform-study  translate, rotate, scale and skew side by side, each easing out and back
  poke-loop        a disc that compresses, overshoots and settles, as a loopable input response
  glitch           a seeded band-shift and colour-plate glitch of an image, or of every frame of a folder

Outputs, any combination: --output an SVG (sketch, phase, transform-study, poke-loop) or the glitched image;
--frames-dir numbered PNG frames; --gif an animated GIF; --sheet a labelled contact sheet of the frames.
Nothing is overwritten without --force, and an output never replaces an input. The frames are drawn by the
same models as the SVG, one loop of --frames frames at --fps, so a rough can be measured by variant_sheet.py
and perturbed by instability_probe.py without a browser.

Usage:
  experimental_motion_builder.py sketch --output s.svg [--frames-dir f/ --frames 48 --fps 24 --size 320x180
      --gif s.gif --sheet s.png] [--ax 220 --ay 120 --fx 1 --fy 2 --phase-x 0 --phase-y .25 ...] [--force]
  experimental_motion_builder.py glitch --input frames_or_image --output out_path [--seed 1 --bands 18
      --max-band 12 --shift 28 --channel-shift 3 --hold 1] [--force]
  experimental_motion_builder.py --self-test
Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import (contact_sheet, emit_json, finding, list_frames, load_sequence, missing, not_run, overall, parse_colour,  # noqa: E402
                     pick_indices, read_image, sequence_digest, stream, write_frames, write_gif, write_png, write_text)

TOOL = "experimental_motion_builder"


# ---------------------------------------------------------------- SVG (as the earlier builder wrote it)
def svg_sketch(a):
    pts = []
    for i in range(a.samples):
        t = i / (a.samples - 1)
        pts.append((a.cx + a.ax * math.sin(2 * math.pi * (a.fx * t + a.phase_x)),
                    a.cy + a.ay * math.sin(2 * math.pi * (a.fy * t + a.phase_y))))
    d = "M " + " L ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {a.width} {a.height}"><path d="{d}" fill="none" '
            f'stroke="{a.stroke}" stroke-width="{a.stroke_width}"/><circle r="{a.dot}" fill="{a.dot_fill}">'
            f'<animateMotion dur="{a.duration}s" repeatCount="indefinite" path="{d}"/></circle></svg>')


def svg_phase(a):
    lines = []
    for i in range(a.count):
        ph = 2 * math.pi * i / a.count
        pts = [f"{x},{a.height / 2 + a.amplitude * math.sin(2 * math.pi * a.cycles * x / a.width + ph):.2f}" for x in range(a.width)]
        lines.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="currentColor" stroke-opacity="{1 / a.count:.3f}"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {a.width} {a.height}">{"".join(lines)}</svg>'


def svg_transform_study(a):
    transforms = [("translate", f"translate({a.travel} 0)"), ("rotate", f"rotate({a.rotation} 60 60)"),
                  ("scale", f"translate(60 60) scale({a.scale}) translate(-60 -60)"), ("skew", f"skewX({a.skew})")]
    cells = []
    for i, (name, tr) in enumerate(transforms):
        cells.append(f'<g transform="translate({i * a.cell_w},0)"><rect x="20" y="30" width="80" height="60" rx="12" '
                     f'fill="{a.fill}" transform="{tr}"/><text x="12" y="{a.cell_h - 12}" font-size="12">{name}</text></g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {len(cells) * a.cell_w} {a.cell_h}">'
            f'{"".join(cells)}</svg>')


def svg_poke_loop(a):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {a.width} {a.height}">'
            f'<circle cx="{a.width / 2}" cy="{a.height / 2}" r="{a.radius}" fill="{a.fill}" '
            f'transform-origin="{a.width / 2}px {a.height / 2}px">'
            f'<animateTransform attributeName="transform" type="scale" values="1;{a.compress};{a.overshoot};1" '
            f'keyTimes="0;.18;.58;1" dur="{a.duration}s" repeatCount="indefinite"/></circle></svg>')


SVG = {"sketch": svg_sketch, "phase": svg_phase, "transform-study": svg_transform_study, "poke-loop": svg_poke_loop}


# ---------------------------------------------------------------- frames
def scene_overrides(kind, a):
    from _exp_ops import SCENE_DEFAULTS
    key = "poke" if kind == "poke-loop" else kind
    ov = {}
    for name in SCENE_DEFAULTS[key]:
        if hasattr(a, name):
            v = getattr(a, name)
            ov[name] = parse_colour(v) if name in ("stroke", "dot_fill", "fill", "bg") and isinstance(v, str) else v
    ov.pop("bg", None)
    return key, ov


def run_scene(kind, a):
    from _exp_ops import render_scene
    key, ov = scene_overrides(kind, a)
    size = None
    if a.size:
        w, h = (int(v) for v in a.size.lower().split("x"))
        size = (w, h)
    return render_scene(key, a.frames, size, **ov)


def deliver_frames(frames, a, kind, report, sources=()):
    findings = report.setdefault("findings", [])
    report["frames"] = len(frames)
    report["size"] = [frames[0].shape[1], frames[0].shape[0]]
    report["fps"] = a.fps
    report["sequence_sha256"] = sequence_digest(frames)
    if a.frames_dir:
        report["frames_written"] = len(write_frames(a.frames_dir, frames, f"{kind.replace('-', '_')}_", a.force, sources))
        report["frames_dir"] = str(Path(a.frames_dir).resolve())
    if a.gif:
        report["gif"] = write_gif(a.gif, frames, [1000.0 / a.fps] * len(frames), 0, a.force, sources)
    if a.sheet:
        idx = pick_indices(len(frames), 12)
        sheet = contact_sheet([[frames[i] for i in idx]], None, [f"{i / a.fps:.2f}s" for i in idx], cell=(150, 100))
        report["sheet"] = write_png(a.sheet, sheet, a.force, sources)
    if not (a.frames_dir or a.gif or a.sheet):
        findings.append(finding("WARN", "no-frames-written", "no --frames-dir, --gif or --sheet was given, so only the SVG exists"))


def cmd_scene(a):
    kind = a.cmd
    report = {"tool": TOOL, "operation": kind, "findings": []}
    wanted = a.output or a.frames_dir or a.gif or a.sheet
    if not wanted:
        raise ValueError("give at least one of --output, --frames-dir, --gif or --sheet")
    if a.output:
        report["svg"] = write_text(a.output, SVG[kind](a), a.force)
    if a.frames_dir or a.gif or a.sheet:
        deliver_frames(run_scene(kind, a), a, kind, report)
    report["status"] = overall(report["findings"])
    return report


def cmd_glitch(a):
    from _exp_ops import glitch_frame
    src = Path(a.input)
    report = {"tool": TOOL, "operation": "glitch", "seed": a.seed, "findings": []}
    params = dict(shift=a.shift, bands=a.bands, max_band=a.max_band, channel_shift=a.channel_shift)
    if src.is_dir():
        if Path(a.output).resolve() == src.resolve():
            raise ValueError("--output is the input folder; write the glitched frames to a new folder")
        seq = load_sequence(src)
        hold = max(1, a.hold)
        frames = [glitch_frame(f, stream(a.seed, "glitch", t // hold), **params) for t, f in enumerate(seq.frames)]
        paths = write_frames(a.output, frames, "glitch_", a.force, sources=list_frames(src))
        report.update(frames=len(frames), output_dir=str(Path(a.output).resolve()), re_seeded_every_frames=hold)
        if a.gif:
            report["gif"] = write_gif(a.gif, frames, seq.durations_ms, 0, a.force)
    else:
        frames = [glitch_frame(read_image(src), stream(a.seed, "glitch", 0), **params)]
        report.update(frames=1, output=write_png(a.output, frames[0], a.force, sources=[src]))
    report["sequence_sha256"] = sequence_digest(frames)
    report["parameters"] = params
    report["status"] = overall(report["findings"])
    return report


# ---------------------------------------------------------------- command line
def add_common(p):
    p.add_argument("--output")
    p.add_argument("--frames-dir")
    p.add_argument("--frames", type=int, default=48, help="frames in one loop (default 48)")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--size", help="WxH of the frames; default is the SVG viewBox")
    p.add_argument("--gif")
    p.add_argument("--sheet")
    p.add_argument("--force", action="store_true")


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("sketch", help="coupled-oscillator motion sketch")
    for name, default, kind in (("width", 640, int), ("height", 360, int), ("cx", 320.0, float), ("cy", 180.0, float),
                                ("ax", 220.0, float), ("ay", 120.0, float), ("fx", 1.0, float), ("fy", 2.0, float),
                                ("phase-x", 0.0, float), ("phase-y", 0.25, float), ("samples", 240, int),
                                ("duration", 4.0, float), ("stroke-width", 1.0, float), ("dot", 6.0, float)):
        p.add_argument("--" + name, type=kind, default=default)
    p.add_argument("--stroke", default="#444")
    p.add_argument("--dot-fill", default="#111")
    add_common(p)
    p = sp.add_parser("phase", help="multi-phase interference study")
    p.add_argument("--count", type=int, default=12)
    p.add_argument("--cycles", type=float, default=3.0)
    p.add_argument("--amplitude", type=float, default=72.0)
    p.add_argument("--width", type=int, default=640)
    p.add_argument("--height", type=int, default=360)
    add_common(p)
    p = sp.add_parser("transform-study", help="translate, rotate, scale and skew alternatives side by side")
    p.add_argument("--travel", type=float, default=24.0)
    p.add_argument("--rotation", type=float, default=24.0)
    p.add_argument("--scale", type=float, default=1.18)
    p.add_argument("--skew", type=float, default=18.0)
    p.add_argument("--cell-w", type=int, default=140)
    p.add_argument("--cell-h", type=int, default=130)
    p.add_argument("--fill", default="#111827")
    add_common(p)
    p = sp.add_parser("poke-loop", help="loopable compress and overshoot input response")
    p.add_argument("--width", type=int, default=180)
    p.add_argument("--height", type=int, default=180)
    p.add_argument("--radius", type=float, default=36.0)
    p.add_argument("--compress", type=float, default=0.82)
    p.add_argument("--overshoot", type=float, default=1.08)
    p.add_argument("--duration", type=float, default=0.7)
    p.add_argument("--fill", default="#111827")
    add_common(p)
    p = sp.add_parser("glitch", help="seeded glitch of an image or of every frame in a folder")
    p.add_argument("--input", required=True)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--bands", type=int, default=18)
    p.add_argument("--max-band", type=int, default=12)
    p.add_argument("--shift", type=int, default=28)
    p.add_argument("--channel-shift", type=int, default=3)
    p.add_argument("--hold", type=int, default=1, help="frames per seed when the input is a folder")
    p.add_argument("--output", required=True)
    p.add_argument("--gif")
    p.add_argument("--force", action="store_true")
    return ap


# ---------------------------------------------------------------- self-test
def self_test():
    import numpy as np
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone)
    ap = build_parser()
    checks = []
    with tempfile.TemporaryDirectory(prefix="exp_builder_") as td:
        root = Path(td)
        for kind, extra in (("sketch", ["--size", "160x90"]), ("phase", ["--size", "160x90"]), ("poke-loop", ["--size", "90x90"]),
                            ("transform-study", ["--size", "280x65"])):
            a = ap.parse_args([kind, "--output", str(root / f"{kind}.svg"), "--frames-dir", str(root / kind),
                               "--frames", "12", "--sheet", str(root / f"{kind}.png"), "--gif", str(root / f"{kind}.gif")] + extra)
            r = cmd_scene(a)
            assert r["frames"] == 12 and r["frames_written"] == 12 and r["status"] == "PASS", r
            assert (root / f"{kind}.svg").read_text().startswith("<svg"), kind
            checks.append(f"{kind}: svg, 12 frames, gif, sheet")
            try:
                cmd_scene(a)
            except FileExistsError:
                pass
            else:
                raise AssertionError("an existing output was overwritten without --force")
            a.force = True
            cmd_scene(a)
        # the sketch is one loop: the step across the wrap is like the steps inside it
        a = ap.parse_args(["sketch", "--frames-dir", str(root / "loop"), "--frames", "24", "--size", "160x90"])
        cmd_scene(a)
        frames = [read_image(p) for p in list_frames(root / "loop")]
        steps = [float(np.abs(frames[(i + 1) % 24] - frames[i]).mean()) for i in range(24)]
        assert max(steps) < 3 * float(np.median(steps)) + 1e-9, steps
        checks.append("sketch loop closes at the wrap")
        # the poke loop compresses then overshoots
        a = ap.parse_args(["poke-loop", "--frames-dir", str(root / "poke2"), "--frames", "50", "--size", "90x90"])
        cmd_scene(a)
        areas = [float((1 - read_image(p)[..., 0]).sum()) for p in list_frames(root / "poke2")]
        assert min(areas) < areas[0] < max(areas), "compress then overshoot"
        checks.append("poke loop compresses below and overshoots above rest")
        # glitch: seeded, deterministic, changes the picture, and respects hold
        src = root / "src"
        cmd_scene(ap.parse_args(["sketch", "--frames-dir", str(src), "--frames", "6", "--size", "120x68"]))
        g1 = ap.parse_args(["glitch", "--input", str(src), "--output", str(root / "g1"), "--seed", "5", "--hold", "2"])
        g2 = ap.parse_args(["glitch", "--input", str(src), "--output", str(root / "g2"), "--seed", "5", "--hold", "2"])
        r1, r2 = cmd_glitch(g1), cmd_glitch(g2)
        assert r1["sequence_sha256"] == r2["sequence_sha256"], "same seed, same frames"
        orig = sequence_digest([read_image(p) for p in list_frames(src)])
        assert r1["sequence_sha256"] != orig, "glitch changed nothing"
        checks.append("glitch is seeded and deterministic")
        try:
            cmd_glitch(ap.parse_args(["glitch", "--input", str(src), "--output", str(src)]))
        except (FileExistsError, ValueError):
            checks.append("glitch refuses to write over its input")
        else:
            raise AssertionError("glitch wrote over its input")
        # single image path
        one = list_frames(src)[0]
        r = cmd_glitch(ap.parse_args(["glitch", "--input", str(one), "--output", str(root / "one.png")]))
        assert r["frames"] == 1
        checks.append("single image glitch")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose sketch, phase, transform-study, poke-loop or glitch, or --self-test")
    gone = missing("numpy", "PIL")
    if gone:
        emit_json(not_run(TOOL, gone, a.cmd))
        return 0
    try:
        report = cmd_glitch(a) if a.cmd == "glitch" else cmd_scene(a)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    emit_json(report)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
