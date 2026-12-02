#!/usr/bin/env python3
"""Plan and render focus and shutter behaviour from one thin-lens camera model.

  dof          hyperfocal distance, near and far limits of acceptable focus, and the blur-disc diameter
               (mm on the filmback and pixels in the frame) of subjects at other distances.
  focus-pull   evaluate a keyed focus distance (and optional f-number keys) over time against subjects
               with their own depth tracks; reports each subject's blur in pixels per frame, when it is
               readable, and frames where an essential subject is unreadable or nothing essential is sharp.
               Input follows assets/lens-and-shutter.schema.json.
  shutter      exposure time from shutter angle and frame rate (0 < angle <= 360), motion-blur length,
               the gap between blurred steps (judder), temporal aliasing of repeating detail, and
               rolling-shutter skew for a given readout time.
  render-dof   blur an image by its depth map with blur radii from the lens, focus distance and f-number:
               depth is cut into slices, each slice is blurred with its own disc and the slices are
               composited far to near in premultiplied linear light.

Distances are metres; focal length, filmback and circle of confusion are millimetres.
"""
from __future__ import annotations

import argparse
import math
import sys

import numpy as np

import _camera_core as cc
from _schema_check import require_valid


def blur_mm(f_mm, n, focus_m, d_m):
    """Thin-lens blur-disc diameter on the filmback for an object at d when focused at focus."""
    s, d = focus_m * 1000.0, d_m * 1000.0
    if s <= f_mm:
        raise ValueError("focus distance must exceed the focal length")
    return (f_mm * f_mm / (n * (s - f_mm))) * abs(d - s) / d


def dof_limits(f_mm, n, coc_mm, focus_m):
    h = f_mm * f_mm / (n * coc_mm) + f_mm
    s = focus_m * 1000.0
    near = s * (h - f_mm) / (h + s - 2 * f_mm)
    far = math.inf if s >= h else s * (h - f_mm) / (h - s)
    return h / 1000.0, near / 1000.0, (far / 1000.0 if math.isfinite(far) else None)


def default_coc(film):
    return math.hypot(*film) / 1500.0


def lens_frame(lens_spec, frame):
    return cc.Lens({"projection": "perspective", **lens_spec}, frame)


def cmd_dof(args):
    frame = {"width": args.resolution[0], "height": args.resolution[1]}
    lens = lens_frame({"focal_mm": args.focal_mm, "filmback_mm": args.filmback_mm, "gate_fit": args.gate_fit}, frame)
    coc = args.coc_mm or default_coc(args.filmback_mm)
    h, near, far = dof_limits(args.focal_mm, args.f_number, coc, args.focus_m)
    rows = []
    for d in args.distances or []:
        b = blur_mm(args.focal_mm, args.f_number, args.focus_m, d)
        rows.append({"distance_m": d, "blur_mm": b, "blur_px": b * lens.ppm, "within_dof": b <= coc + 1e-12})
    return {"tool": "focus_and_shutter", "operation": "dof", "status": "PASS", "focal_mm": args.focal_mm,
            "f_number": args.f_number, "focus_m": args.focus_m, "coc_mm": coc, "coc_px": coc * lens.ppm,
            "hyperfocal_m": h, "near_limit_m": near, "far_limit_m": far,
            "depth_of_field_m": None if far is None else far - near, "subjects": rows}


def keys(spec, label):
    raw = spec.get(label)
    if raw is None:
        return None
    out = sorted(((cc.num(k["time"], f"{label}.time"), cc.num(k["value"], f"{label}.value"), k.get("easing", "linear")) for k in raw),
                 key=lambda k: k[0])
    return out


def eval_scalar(track, t):
    if t <= track[0][0]:
        return track[0][1]
    if t >= track[-1][0]:
        return track[-1][1]
    for (t0, v0, e), (t1, v1, _) in zip(track, track[1:]):
        if t0 <= t <= t1:
            u = (t - t0) / (t1 - t0) if t1 > t0 else 1.0
            if e == "smoothstep" or e == "ease-in-out":
                u = u * u * (3 - 2 * u)
            elif e == "hold":
                u = 0.0 if u < 1 else 1.0
            elif e != "linear":
                raise ValueError("focus keys use linear, smoothstep, ease-in-out or hold easing")
            return v0 + (v1 - v0) * u
    return track[-1][1]


def focus_pull(spec):
    lens_spec = spec["lens"]
    frame = spec["frame"]
    lens = lens_frame(lens_spec, frame)
    fps = cc.num(spec.get("fps", 24), "fps", exclusive_min=0)
    fkeys = keys(spec, "focus_keys")
    nkeys = keys(spec, "f_number_keys") or [(0.0, cc.num(lens_spec.get("f_number", 2.8), "lens.f_number", exclusive_min=0), "linear")]
    if not fkeys:
        raise ValueError("focus_keys are required")
    t0 = min(k[0] for k in fkeys)
    t1 = cc.num(spec.get("end_time", max(k[0] for k in fkeys)), "end_time")
    readable = cc.num(spec.get("readable_blur_px", 3.0), "readable_blur_px", exclusive_min=0)
    subjects = []
    for i, s in enumerate(spec.get("subjects", [])):
        track = keys(s, "distance_keys") or [(0.0, cc.num(s.get("distance_m"), f"subjects[{i}].distance_m", exclusive_min=0), "linear")]
        subjects.append({"id": str(s.get("id", i)), "track": track, "essential": bool(s.get("essential", False)),
                         "limit": cc.num(s.get("readable_blur_px", readable), f"subjects[{i}].readable_blur_px", exclusive_min=0)})
    if not subjects:
        raise ValueError("subjects are required")
    frames = int(round((t1 - t0) * fps))
    rows, findings, unreadable, dead = [], [], {}, []
    for k in range(frames + 1):
        t = t0 + k / fps
        focus = eval_scalar(fkeys, t)
        n = eval_scalar(nkeys, t)
        row = {"frame": k, "time": t, "focus_m": focus, "f_number": n, "subjects": {}}
        sharp_essential = False
        for s in subjects:
            d = eval_scalar(s["track"], t)
            px = blur_mm(lens.focal, n, focus, d) * lens.ppm
            ok = px <= s["limit"]
            row["subjects"][s["id"]] = {"distance_m": d, "blur_px": px, "readable": ok}
            if s["essential"]:
                sharp_essential |= ok
                if not ok:
                    unreadable.setdefault(s["id"], []).append(k)
        if any(s["essential"] for s in subjects) and not sharp_essential:
            dead.append(k)
        rows.append(row)
    for sid, frs in unreadable.items():
        findings.append(cc.finding("WARN", "essential-unreadable", "an essential subject is blurred past its readable limit; "
                                   "check that this is the intended hand-off, or broaden depth of field, shorten the rack or "
                                   "restage", subject=sid, frames=frs[:60], count=len(frs)))
    if dead:
        findings.append(cc.finding("WARN", "nothing-essential-sharp", "for these frames no essential subject is readable; a long "
                                   "gap reads as a focus miss rather than a rack", frames=dead[:60], seconds=len(dead) / fps))
    return {"tool": "focus_and_shutter", "operation": "focus-pull", "status": cc.overall(findings), "fps": fps,
            "lens": lens.summary(), "readable_blur_px": readable, "frames": rows, "findings": findings}


def cmd_shutter(args):
    if args.exposure_s is not None:
        exposure = cc.num(args.exposure_s, "exposure_s", exclusive_min=0)
        angle = exposure * args.fps * 360.0
    else:
        angle = cc.num(args.shutter_angle, "shutter_angle", exclusive_min=0)
        exposure = angle / 360.0 / args.fps
    findings = []
    if angle > 360.0 + 1e-9:
        raise ValueError("a shutter cannot stay open longer than one frame interval (angle above 360 degrees)")
    out = {"tool": "focus_and_shutter", "operation": "shutter", "fps": args.fps, "shutter_angle_deg": angle,
           "exposure_s": exposure, "open_fraction": angle / 360.0}
    if args.px_per_frame is not None:
        step = abs(args.px_per_frame)
        blur = step * angle / 360.0
        out.update({"px_per_frame": step, "blur_length_px": blur, "gap_between_steps_px": step - blur})
        if step - blur > args.judder_gap_px:
            findings.append(cc.finding("WARN", "judder", "each frame jumps further than its blur covers, so motion steps; "
                                       "slow the move, open the shutter or accept a deliberate staccato",
                                       gap_px=step - blur, limit_px=args.judder_gap_px))
        if args.max_blur_px is not None and blur > args.max_blur_px:
            findings.append(cc.finding("WARN", "blur-too-long", "blur length exceeds what the detail can carry; narrow the "
                                       "shutter for this element or slow it", blur_px=blur, limit_px=args.max_blur_px))
        if args.pattern_period_px:
            p = args.pattern_period_px
            aliased = ((args.px_per_frame + p / 2) % p) - p / 2
            out["apparent_px_per_frame"] = aliased
            if abs(aliased) < abs(args.px_per_frame) - 1e-9:
                findings.append(cc.finding("WARN", "temporal-alias", "a repeating pattern moves more than half its period per "
                                           "frame, so it appears slower, stopped or reversed (wagon-wheel)",
                                           true_px=args.px_per_frame, apparent_px=aliased, period_px=p))
    if args.readout_s is not None:
        if args.px_per_second is None:
            raise ValueError("rolling-shutter skew needs --px-per-second")
        skew = args.px_per_second * args.readout_s
        out["rolling_skew_px"] = skew
        out["rolling_slant_deg"] = math.degrees(math.atan2(skew, args.frame_height))
    out["findings"] = findings
    out["status"] = cc.overall(findings)
    return out


def blur_radius_px(depth_m, f_mm, n, focus_m, ppm):
    s = focus_m * 1000.0
    if s <= f_mm:
        raise ValueError("focus distance must exceed the focal length")
    d = np.asarray(depth_m, dtype=np.float64) * 1000.0
    return (f_mm * f_mm / (n * (s - f_mm))) * np.abs(d - s) / d * ppm / 2.0


def render_dof(img, depth, f_mm, n, focus_m, ppm, slices=16, max_radius=64.0):
    """Layered depth-of-field: returns (image, radii_px_per_slice, edges_m).

    Each slice is blurred with one disc. Inside its own pixels the slice is divided by its blurred
    coverage (normalised convolution), so cutting a nearer object out of it does not darken its edge;
    outside its pixels the blurred slice spreads over what lies behind, as a defocused foreground does.
    """
    from _camera_image import disc_blur, over
    if depth.shape != img.shape[:2]:
        raise ValueError(f"depth map {depth.shape} does not match image {img.shape[:2]}")
    radius = np.minimum(blur_radius_px(depth, f_mm, n, focus_m, ppm), max_radius)
    # slice by signed blur radius: behind focus positive, in front negative. Radius grows monotonically
    # with distance from focus on each side, so descending signed bins run far to near.
    signed = np.where(depth >= focus_m, radius, -radius)
    step = max(0.5, float(radius.max()) / max(1, slices))
    bins = np.round(signed / step).astype(np.int64)
    out = np.zeros_like(img)
    radii = []
    for b in sorted(np.unique(bins), reverse=True):
        mask = bins == b
        r = float(np.median(radius[mask]))
        blurred = disc_blur(img * mask[..., None], r)
        coverage = disc_blur(mask.astype(np.float32)[..., None], r)[..., 0]
        inside = mask & (coverage > 1e-4)
        blurred[inside] = blurred[inside] / coverage[inside][:, None]
        out = over(blurred, out)
        radii.append({"side": "behind focus" if b > 0 else "in focus" if b == 0 else "in front of focus",
                      "depth_m": [float(depth[mask].min()), float(depth[mask].max())], "radius_px": r,
                      "pixels": int(mask.sum())})
    return out, radii, step


def cmd_render_dof(args):
    from _camera_image import load_rgba, load_depth, save_rgba
    img = load_rgba(args.image)
    depth = load_depth(args.depth, args.depth_near, args.depth_far, args.depth_encoding)
    frame = {"width": img.shape[1], "height": img.shape[0]}
    lens = lens_frame({"focal_mm": args.focal_mm, "filmback_mm": args.filmback_mm, "gate_fit": args.gate_fit}, frame)
    out, radii, _ = render_dof(img, depth, args.focal_mm, args.f_number, args.focus_m, lens.ppm, args.slices, args.max_radius_px)
    path = save_rgba(out, args.image_out, (args.image, args.depth), args.force)
    return {"tool": "focus_and_shutter", "operation": "render-dof", "status": "PASS", "image": path,
            "focus_m": args.focus_m, "f_number": args.f_number, "focal_mm": args.focal_mm, "slices": radii,
            "limits": "layered approximation: each depth slice uses one disc radius, so blur varies in steps across a slice, and "
                      "occluded background behind a blurred foreground edge is not reconstructed"}


def self_test():
    h, near, far = dof_limits(50, 8, 0.03, 3.0)
    assert abs(h - 10.466666666666667) < 1e-9
    assert abs(near - 3.0 * 10416.666666666666 / 13366.666666666666) < 1e-9
    assert abs(far - 3.0 * 10416.666666666666 / 7466.666666666667) < 1e-9
    assert abs(blur_mm(50, 8, 3.0, near) - 0.03) < 1e-9 and abs(blur_mm(50, 8, 3.0, far) - 0.03) < 1e-9
    fp = focus_pull({"fps": 24, "lens": {"focal_mm": 85, "f_number": 1.8, "filmback_mm": [36, 24]},
                     "frame": {"width": 1920, "height": 1080},
                     "focus_keys": [{"time": 0, "value": 2.0, "easing": "smoothstep"}, {"time": 1.0, "value": 6.0}],
                     "end_time": 1.5,
                     "subjects": [{"id": "near", "distance_m": 2.0, "essential": True},
                                  {"id": "far", "distance_m": 6.0, "essential": True}]})
    first, last = fp["frames"][0]["subjects"], fp["frames"][-1]["subjects"]
    assert first["near"]["readable"] and not first["far"]["readable"]
    assert last["far"]["readable"] and not last["near"]["readable"]
    assert any(f["code"] == "nothing-essential-sharp" for f in fp["findings"])
    sh = cmd_shutter(argparse.Namespace(fps=24.0, shutter_angle=180.0, exposure_s=None, px_per_frame=20.0, judder_gap_px=8.0,
                                        max_blur_px=None, pattern_period_px=24.0, readout_s=0.02, px_per_second=480.0,
                                        frame_height=1080))
    assert abs(sh["exposure_s"] - 1 / 48) < 1e-12 and sh["blur_length_px"] == 10.0
    assert abs(sh["apparent_px_per_frame"] + 4.0) < 1e-12
    codes = {f["code"] for f in sh["findings"]}
    assert {"judder", "temporal-alias"} <= codes
    try:
        cmd_shutter(argparse.Namespace(fps=24.0, shutter_angle=400.0, exposure_s=None, px_per_frame=None, judder_gap_px=8.0,
                                       max_blur_px=None, pattern_period_px=None, readout_s=None, px_per_second=None, frame_height=1080))
        raise AssertionError("angle above 360 accepted")
    except ValueError:
        pass
    # render: a sharp near square over a striped far plane; focus on the square blurs only the stripes
    img = np.zeros((64, 64, 4), dtype=np.float32)
    img[..., 3] = 1.0
    img[:, ::4, :3] = 1.0
    img[24:40, 24:40, :3] = 0.5
    depth = np.full((64, 64), 10.0)
    depth[24:40, 24:40] = 2.0
    out, radii, _ = render_dof(img, depth, 50, 2.0, 2.0, 1920 / 36, slices=4)
    stripes_before = img[2:20, 2:60, 0].std()
    stripes_after = out[2:20, 2:60, 0].std()
    assert stripes_after < 0.5 * stripes_before
    assert abs(out[30, 30, 0] - 0.5) < 1e-3
    return {"tool": "focus_and_shutter", "status": "PASS", "checks": 11}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    def common(p):
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
    def lens(p):
        p.add_argument("--focal-mm", type=float, required=True)
        p.add_argument("--filmback-mm", type=float, nargs=2, default=[36.0, 24.0], metavar=("W", "H"))
        p.add_argument("--gate-fit", choices=["horizontal", "vertical", "fill", "overscan", "auto"], default="horizontal")
        p.add_argument("--f-number", type=float, required=True)
        p.add_argument("--focus-m", type=float, required=True)
    p = sp.add_parser("dof", help="hyperfocal, near/far limits and blur of subjects at other distances")
    lens(p); common(p)
    p.add_argument("--coc-mm", type=float, help="circle of confusion (default: filmback diagonal / 1500)")
    p.add_argument("--resolution", type=int, nargs=2, default=[1920, 1080], metavar=("W", "H"))
    p.add_argument("--distances", type=float, nargs="+", help="subject distances in metres")
    p.set_defaults(fn=cmd_dof)
    p = sp.add_parser("focus-pull", help="per-frame subject blur through keyed focus (assets/lens-and-shutter.schema.json)")
    p.add_argument("spec"); common(p)
    p.set_defaults(fn=None)
    p = sp.add_parser("shutter", help="exposure, blur length, judder, temporal aliasing and rolling-shutter skew")
    common(p)
    p.add_argument("--fps", type=float, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--shutter-angle", type=float); g.add_argument("--exposure-s", type=float)
    p.add_argument("--px-per-frame", type=float, help="screen-space travel per frame of the element")
    p.add_argument("--judder-gap-px", type=float, default=8.0, help="largest unblurred gap between steps before warning")
    p.add_argument("--max-blur-px", type=float, help="longest blur the detail can carry")
    p.add_argument("--pattern-period-px", type=float, help="period of repeating detail, for aliasing")
    p.add_argument("--readout-s", type=float, help="rolling-shutter readout time top to bottom")
    p.add_argument("--px-per-second", type=float, help="horizontal image speed, for rolling-shutter skew")
    p.add_argument("--frame-height", type=int, default=1080)
    p.set_defaults(fn=cmd_shutter)
    p = sp.add_parser("render-dof", help="blur an image by its depth map from lens, focus and f-number")
    lens(p); common(p)
    p.add_argument("--image", required=True); p.add_argument("--depth", required=True, help="depth .npy (metres) or grayscale image")
    p.add_argument("--depth-near", type=float); p.add_argument("--depth-far", type=float)
    p.add_argument("--depth-encoding", choices=["linear-near-black", "linear-near-white", "inverse"], default="linear-near-black")
    p.add_argument("--slices", type=int, default=16); p.add_argument("--max-radius-px", type=float, default=64.0)
    p.add_argument("--image-out", required=True, help="output PNG")
    p.set_defaults(fn=cmd_render_dof)
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.cmd:
        ap.error("choose a subcommand or --self-test")
    if args.cmd == "focus-pull":
        def handler(a):
            spec = cc.load_json(a.spec)
            require_valid(spec, "lens-and-shutter.schema.json")
            return focus_pull(spec)
        return cc.run_cli(handler, args, (args.spec,))
    sources = tuple(x for x in (getattr(args, "image", None), getattr(args, "depth", None)) if x)
    return cc.run_cli(args.fn, args, sources)


if __name__ == "__main__":
    sys.exit(main())
