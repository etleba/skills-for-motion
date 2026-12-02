#!/usr/bin/env python3
"""Solve lens and projection relationships for a camera: field of view with gate fit, focal length for a
field of view, projected subject size, frustum size and a top-view frustum diagram, dolly-zoom tracks,
dolly versus zoom comparison, screen velocity, and near/far clipping with depth precision.

Perspective uses focal length (mm), filmback (mm) and a gate fit that decides which filmback dimension
fills which image dimension. Orthographic uses a view width or height in world units, so projected size
does not change with distance. Every subcommand prints a JSON report; --output also writes it.
"""
from __future__ import annotations

import argparse
import math
import sys

import _camera_core as cc

SELF_TEST_TOLERANCE = 1e-6


def lens_from(args):
    spec = {"projection": args.projection, "focal_mm": args.focal_mm, "filmback_mm": args.filmback_mm,
            "gate_fit": args.gate_fit, "film_offset_mm": args.film_offset_mm}
    if args.projection == "orthographic":
        spec = {"projection": "orthographic", "ortho_width": args.ortho_width, "ortho_height": args.ortho_height}
    frame = {"width": args.resolution[0], "height": args.resolution[1], "pixel_aspect": args.pixel_aspect}
    return cc.Lens(spec, frame)


def report(kind, lens, **body):
    return {"tool": "lens_projection", "operation": kind, "status": body.pop("status", "PASS"),
            "lens": lens.summary() if lens else None, **body}


def cmd_fov(args):
    lens = lens_from(args)
    findings = []
    if lens.projection == "perspective":
        film_aspect = lens.film_w / lens.film_h
        image_aspect = lens.display_width / lens.height
        if abs(film_aspect - image_aspect) > 0.01:
            w, h = lens.image_film_mm()
            findings.append(cc.finding("WARN", "gate-mismatch",
                                       "filmback and image aspects differ, so the gate fit crops or pads the filmback; "
                                       "match this gate fit in every application that receives the camera",
                                       film_aspect=film_aspect, image_aspect=image_aspect, image_on_film_mm=[w, h]))
    return report("fov", lens, findings=findings, status=cc.overall(findings))


def cmd_focal(args):
    if args.hfov is None and args.vfov is None:
        raise ValueError("give --hfov or --vfov")
    probe = lens_from(argparse.Namespace(**{**vars(args), "focal_mm": 50.0, "projection": "perspective"}))
    w, h = probe.image_film_mm()
    if args.hfov is not None:
        a = cc.num(args.hfov, "hfov", exclusive_min=0, maximum=179.9)
        focal = w / (2 * math.tan(math.radians(a) / 2))
    else:
        a = cc.num(args.vfov, "vfov", exclusive_min=0, maximum=179.9)
        focal = h / (2 * math.tan(math.radians(a) / 2))
    lens = lens_from(argparse.Namespace(**{**vars(args), "focal_mm": focal, "projection": "perspective"}))
    return report("focal", lens, focal_mm=focal)


def cmd_projected(args):
    lens = lens_from(args)
    sw, sh = args.subject_size
    rows = []
    for d in args.distances:
        d = cc.num(d, "distance", exclusive_min=0)
        ppu = lens.pixels_per_world_unit(d)
        wpx, hpx = sw * ppu / lens.pixel_aspect, sh * ppu
        rows.append({"distance": d, "width_px": wpx, "height_px": hpx,
                     "frame_width_fraction": wpx / lens.width, "frame_height_fraction": hpx / lens.height})
    findings = []
    if lens.projection == "orthographic" and len(rows) > 1:
        findings.append(cc.finding("PASS", "orthographic-constant", "orthographic size does not change with distance"))
    return report("projected", lens, subject_size=[sw, sh], samples=rows, findings=findings)


def frustum_rows(lens, distances):
    rows = []
    for d in distances:
        d = cc.num(d, "distance", exclusive_min=0)
        ppu = lens.pixels_per_world_unit(d)
        rows.append({"distance": d, "width": lens.display_width / ppu, "height": lens.height / ppu})
    return rows


def frustum_svg(lens, rows, subjects, size=(640, 420)):
    w, h = size
    far = max(r["distance"] for r in rows)
    half = max(r["width"] for r in rows) / 2
    scale = min((h * 0.8) / far, (w * 0.45) / max(half, 1e-9))
    cx, base = w / 2, h * 0.9
    def pt(x, z): return f"{cx + x * scale:.2f},{base - z * scale:.2f}"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<polygon points="{pt(0, 0)} {pt(-half, far)} {pt(half, far)}" fill="#e8eef8" stroke="#2b4a7a" stroke-width="1.5"/>']
    for r in rows:
        x = r["width"] / 2
        parts.append(f'<line x1="{cx - x * scale:.2f}" y1="{base - r["distance"] * scale:.2f}" x2="{cx + x * scale:.2f}" '
                     f'y2="{base - r["distance"] * scale:.2f}" stroke="#2b4a7a" stroke-dasharray="4 3"/>')
        parts.append(f'<text x="{cx + x * scale + 6:.2f}" y="{base - r["distance"] * scale + 4:.2f}" font-size="11" '
                     f'font-family="sans-serif">{r["distance"]:g}: {r["width"]:.3g} wide</text>')
    for s in subjects:
        x, z, sw = s
        parts.append(f'<line x1="{cx + (x - sw / 2) * scale:.2f}" y1="{base - z * scale:.2f}" x2="{cx + (x + sw / 2) * scale:.2f}" '
                     f'y2="{base - z * scale:.2f}" stroke="#b03030" stroke-width="4"/>')
    parts.append(f'<circle cx="{cx}" cy="{base}" r="4" fill="#2b4a7a"/></svg>')
    return "\n".join(parts) + "\n"


def cmd_frustum(args):
    lens = lens_from(args)
    rows = frustum_rows(lens, args.distances)
    out = {}
    if args.svg:
        subjects = [tuple(cc.vec(s, "subject", 3)) for s in (args.subject or [])]
        out["svg"] = cc.write_bytes(frustum_svg(lens, rows, subjects).encode("utf-8"), args.svg, (), args.force)
    return report("frustum", lens, samples=rows, **out)


def ease(name, t):
    if name == "linear":
        return t
    if name == "smoothstep":
        return t * t * (3 - 2 * t)
    if name == "smootherstep":
        return t * t * t * (t * (6 * t - 15) + 10)
    raise ValueError("easing must be linear, smoothstep or smootherstep")


def cmd_dolly_zoom(args):
    """Keep a subject plane at constant projected size while the camera dollies: f(d) = f0 * d / d0."""
    lens0 = lens_from(args)
    if lens0.projection != "perspective":
        raise ValueError("a dolly zoom needs a perspective lens")
    d0 = cc.num(args.distance_start, "distance_start", exclusive_min=0)
    d1 = cc.num(args.distance_end, "distance_end", exclusive_min=0)
    f0 = lens0.focal
    if args.subject_px is not None:
        # focal that puts a subject of known world height at a given pixel height at the start distance
        f0 = args.subject_px * d0 / (args.subject_world * lens0.ppm)
    frames = max(2, int(round(args.duration * args.fps)) + 1)
    rows, findings = [], []
    bg = args.background_offset
    for i in range(frames):
        t = i / (frames - 1)
        d = d0 + (d1 - d0) * ease(args.easing, t)
        f = f0 * d / d0
        lens = lens_from(argparse.Namespace(**{**vars(args), "focal_mm": f}))
        row = {"frame": i, "time": i / args.fps, "distance": d, "focal_mm": f,
               "horizontal_fov_deg": lens.fov_deg()[0], "vertical_fov_deg": lens.fov_deg()[1]}
        if bg is not None:
            row["background_magnification"] = (f / (d + bg)) / (f0 / (d0 + bg))
        rows.append(row)
    fmin, fmax = min(r["focal_mm"] for r in rows), max(r["focal_mm"] for r in rows)
    if args.lens_range and (fmin < args.lens_range[0] or fmax > args.lens_range[1]):
        findings.append(cc.finding("FAIL", "outside-lens-range", "the solved focal lengths leave the available zoom range; "
                                   "shorten the dolly or change the start focal", needed=[fmin, fmax], available=args.lens_range))
    return report("dolly-zoom", lens0, start_focal_mm=f0, samples=rows, findings=findings, status=cc.overall(findings))


def cmd_dolly_vs_zoom(args):
    """Compare magnifying a subject by m with a zoom against the dolly that gives the same subject size."""
    d = cc.num(args.subject_distance, "subject_distance", exclusive_min=0)
    m = cc.num(args.magnification, "magnification", exclusive_min=0)
    rows = []
    for b in args.background_distances:
        b = cc.num(b, "background distance", exclusive_min=0)
        move = d - d / m
        if b - move <= 0:
            rows.append({"background_distance": b, "zoom_background_magnification": m, "dolly_background_magnification": None,
                         "note": "the dolly passes this depth"})
            continue
        rows.append({"background_distance": b, "zoom_background_magnification": m,
                     "dolly_background_magnification": b / (b - move),
                     "dolly_minus_zoom": b / (b - move) - m})
    return {"tool": "lens_projection", "operation": "dolly-vs-zoom", "status": "PASS", "subject_distance": d,
            "subject_magnification": m, "dolly_travel": d - d / m, "zoom_focal_factor": m, "samples": rows,
            "reading": "a zoom scales every depth by the same factor (no perspective change); a dolly scales near depths "
                       "more than far ones, so background and subject separate. Choose by whether the shot needs that change."}


def cmd_screen_velocity(args):
    lens = lens_from(args)
    out = {}
    if args.world_speed is not None:
        d = cc.num(args.distance, "distance", exclusive_min=0)
        pxs = args.world_speed * lens.pixels_per_world_unit(d) / lens.pixel_aspect
        out["translation"] = {"world_speed": args.world_speed, "distance": d, "px_per_second": pxs,
                              "px_per_frame": pxs / args.fps, "frame_widths_per_second": pxs / lens.width}
    if args.pan_deg_s is not None:
        if lens.projection != "perspective":
            raise ValueError("a pan rate needs a perspective lens")
        fx = lens.focal_pixels()[0]
        pxs = fx * math.radians(args.pan_deg_s)
        out["pan_at_centre"] = {"deg_per_second": args.pan_deg_s, "px_per_second": pxs, "px_per_frame": pxs / args.fps,
                                "seconds_to_cross_frame": lens.width / pxs if pxs else None}
    if not out:
        raise ValueError("give --world-speed with --distance, or --pan-deg-s")
    return report("screen-velocity", lens, fps=args.fps, **out)


def depth01(z, near, far): return far / (far - near) - (far * near) / ((far - near) * z)


def z_of(depth, near, far):
    denom = far - depth * (far - near)
    return math.inf if denom <= 0 else far * near / denom


def cmd_clip(args):
    near = cc.num(args.near, "near", exclusive_min=0)
    far = cc.num(args.far, "far")
    if far <= near:
        raise ValueError("far must exceed near")
    levels = (1 << args.depth_bits) - 1
    rows, outside, findings = [], [], []
    for z in (args.distances or [near, math.sqrt(near * far), far]):
        if z < near or z > far:
            outside.append(z)
            continue
        d = depth01(z, near, far)
        lo = z - z_of(max(0.0, d - 1 / levels), near, far)
        hi = z_of(min(1.0, d + 1 / levels), near, far) - z
        rows.append({"distance": z, "depth_0_1": d, "world_step": max(lo, hi)})
    if outside:
        findings.append(cc.finding("FAIL", "clipped", "geometry that must be visible lies outside near/far", distances=outside))
    if args.required_separation is not None:
        worst = max((r["world_step"] for r in rows), default=0.0)
        if worst > args.required_separation:
            findings.append(cc.finding("WARN", "depth-precision", "conventional fixed-point depth cannot separate surfaces this "
                                       "close at the far samples; tighten near/far or use the renderer's reversed or float depth",
                                       worst_step=worst, required=args.required_separation))
    return {"tool": "lens_projection", "operation": "clip", "status": cc.overall(findings), "near": near, "far": far,
            "far_near_ratio": far / near, "depth_bits": args.depth_bits, "samples": rows, "findings": findings,
            "model": "conventional perspective depth, near=0 far=1, uniform fixed-point steps"}


def self_test():
    base = dict(projection="perspective", focal_mm=50.0, filmback_mm=[36.0, 24.0], gate_fit="horizontal",
                film_offset_mm=[0.0, 0.0], resolution=[1920, 1080], pixel_aspect=1.0, ortho_width=None, ortho_height=None)
    ns = argparse.Namespace(**base)
    lens = lens_from(ns)
    hfov, vfov = lens.fov_deg()
    assert abs(hfov - 39.597752709049864) < 1e-9
    assert abs(vfov - math.degrees(2 * math.atan(10.125 / 50))) < 1e-9
    over = lens_from(argparse.Namespace(**{**base, "gate_fit": "overscan"}))
    assert abs(over.image_film_mm()[1] - 24.0) < 1e-9 and over.image_film_mm()[0] > 36.0
    focal = cmd_focal(argparse.Namespace(**{**base, "hfov": hfov, "vfov": None}))["focal_mm"]
    assert abs(focal - 50.0) < 1e-9
    proj = cmd_projected(argparse.Namespace(**{**base, "subject_size": [1.8, 1.8], "distances": [2.0, 4.0]}))
    assert abs(proj["samples"][0]["height_px"] - 2 * proj["samples"][1]["height_px"]) < 1e-9
    ortho = cmd_projected(argparse.Namespace(**{**base, "projection": "orthographic", "ortho_width": 8.0,
                                                "subject_size": [1, 1], "distances": [2.0, 9.0]}))
    assert ortho["samples"][0]["width_px"] == ortho["samples"][1]["width_px"] == 240.0
    dz = cmd_dolly_zoom(argparse.Namespace(**{**base, "distance_start": 4.0, "distance_end": 2.0, "duration": 1.0, "fps": 24.0,
                                              "easing": "smoothstep", "subject_px": None, "subject_world": None,
                                              "background_offset": 6.0, "lens_range": [24.0, 70.0]}))
    for row in dz["samples"]:
        assert abs(50.0 / 4.0 - row["focal_mm"] / row["distance"]) < 1e-12
    assert dz["samples"][-1]["background_magnification"] < 1.0 and dz["status"] == "PASS"
    dvz = cmd_dolly_vs_zoom(argparse.Namespace(subject_distance=4.0, magnification=2.0, background_distances=[20.0]))
    assert abs(dvz["samples"][0]["dolly_background_magnification"] - 20.0 / 18.0) < 1e-12
    sv = cmd_screen_velocity(argparse.Namespace(**{**base, "world_speed": 1.0, "distance": 5.0, "pan_deg_s": 10.0, "fps": 24.0}))
    assert abs(sv["translation"]["px_per_second"] - 50 * (1920 / 36) / 5) < 1e-9
    clip = cmd_clip(argparse.Namespace(near=0.1, far=1000.0, depth_bits=24, distances=[0.1, 10.0, 900.0, 2000.0],
                                       required_separation=0.01))
    assert clip["samples"][2]["world_step"] > clip["samples"][1]["world_step"]
    assert any(f["code"] == "clipped" for f in clip["findings"])
    svg = frustum_svg(lens, frustum_rows(lens, [2.0, 10.0]), [(0.0, 5.0, 1.0)])
    assert svg.startswith("<svg") and "polygon" in svg
    return {"tool": "lens_projection", "status": "PASS", "checks": 12}


def add_lens_args(p):
    p.add_argument("--projection", choices=["perspective", "orthographic"], default="perspective")
    p.add_argument("--focal-mm", type=float, default=35.0)
    p.add_argument("--filmback-mm", type=float, nargs=2, default=[36.0, 24.0], metavar=("W", "H"))
    p.add_argument("--gate-fit", choices=["horizontal", "vertical", "fill", "overscan", "auto"], default="horizontal")
    p.add_argument("--film-offset-mm", type=float, nargs=2, default=[0.0, 0.0], metavar=("X", "Y"))
    p.add_argument("--resolution", type=int, nargs=2, default=[1920, 1080], metavar=("W", "H"))
    p.add_argument("--pixel-aspect", type=float, default=1.0)
    p.add_argument("--ortho-width", type=float)
    p.add_argument("--ortho-height", type=float)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    def sub(name, fn, help_text, lens=True):
        p = sp.add_parser(name, help=help_text)
        if lens:
            add_lens_args(p)
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
        p.set_defaults(fn=fn)
        return p
    sub("fov", cmd_fov, "field of view, pixel focal length and principal point for a lens and frame")
    p = sub("focal", cmd_focal, "focal length that gives a horizontal or vertical field of view")
    p.add_argument("--hfov", type=float); p.add_argument("--vfov", type=float)
    p = sub("projected", cmd_projected, "projected size of a subject at several distances")
    p.add_argument("--subject-size", type=float, nargs=2, required=True, metavar=("W", "H"))
    p.add_argument("--distances", type=float, nargs="+", required=True)
    p = sub("frustum", cmd_frustum, "frustum width and height at distances, with an optional top-view SVG")
    p.add_argument("--distances", type=float, nargs="+", required=True)
    p.add_argument("--svg", help="write a top-view frustum diagram here")
    p.add_argument("--subject", type=float, nargs=3, action="append", metavar=("X", "Z", "WIDTH"),
                   help="mark a subject in the diagram (repeatable)")
    p = sub("dolly-zoom", cmd_dolly_zoom, "focal track that holds a subject's size while the camera dollies")
    p.add_argument("--distance-start", type=float, required=True); p.add_argument("--distance-end", type=float, required=True)
    p.add_argument("--duration", type=float, default=2.0); p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--easing", choices=["linear", "smoothstep", "smootherstep"], default="smoothstep")
    p.add_argument("--subject-px", type=float, help="subject height in pixels at the start (sets the start focal)")
    p.add_argument("--subject-world", type=float, help="subject height in world units, with --subject-px")
    p.add_argument("--background-offset", type=float, help="background depth behind the subject, for its magnification")
    p.add_argument("--lens-range", type=float, nargs=2, metavar=("MIN_MM", "MAX_MM"))
    p = sub("dolly-vs-zoom", cmd_dolly_vs_zoom, "background change for a zoom versus the equivalent dolly", lens=False)
    p.add_argument("--subject-distance", type=float, required=True); p.add_argument("--magnification", type=float, required=True)
    p.add_argument("--background-distances", type=float, nargs="+", required=True)
    p = sub("screen-velocity", cmd_screen_velocity, "pixels per second for a translation at a distance or a pan rate")
    p.add_argument("--world-speed", type=float); p.add_argument("--distance", type=float)
    p.add_argument("--pan-deg-s", type=float); p.add_argument("--fps", type=float, default=24.0)
    p = sub("clip", cmd_clip, "near/far clipping and fixed-point depth precision", lens=False)
    p.add_argument("--near", type=float, required=True); p.add_argument("--far", type=float, required=True)
    p.add_argument("--depth-bits", type=int, default=24, choices=range(8, 33), metavar="8..32")
    p.add_argument("--distances", type=float, nargs="+")
    p.add_argument("--required-separation", type=float, help="smallest surface gap that must stay separate")
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.cmd:
        ap.error("choose a subcommand or --self-test")
    if args.cmd == "dolly-zoom" and (args.subject_px is None) != (args.subject_world is None):
        ap.error("--subject-px and --subject-world go together")
    return cc.run_cli(args.fn, args)


if __name__ == "__main__":
    sys.exit(main())
