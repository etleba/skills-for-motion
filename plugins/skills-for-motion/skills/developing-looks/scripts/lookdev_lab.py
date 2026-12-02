#!/usr/bin/env python3
"""Measure tone mapping, light ratios and temporal shimmer for motion look development.

Subcommands (each keeps the original scalar form and adds images or frame sequences)
  tone         scalar: map a list of linear values through exposure and the Reinhard, ACES-fit and Hable
               curves. image: tone-map a linear frame (.hdr, .npy or a linear 16-bit PNG) with each curve,
               report where mid grey lands, how much clips and how far highlights extend above white, and
               write the mapped frames and a side-by-side sheet. --match-grey gives each curve its own
               exposure so mid grey lands on the same code, which compares roll-off rather than brightness.
  light-ratio  scalar: key and fill values to ratio and stops. image: median linear luminance of a lit
               region, a shadow region and optionally rim and grey-card regions, as a ratio and in stops.
  shimmer      scalar: a sampled channel's mean, peak-to-peak, frame-delta RMS and sign reversals. frames:
               per-pixel temporal instability split into fine detail (image minus a Gaussian blur) and
               coarse tone, with the share of frame steps that reverse direction (alternation, typical of
               aliasing, Monte Carlo noise and boil) versus steady change (motion, drift), whole-frame
               exposure flicker, the most unstable blocks, and a heat map. --align removes a whole-frame
               translation (camera pan) by phase correlation before measuring. With --align and a --region
               on a patch of a moving surface, the shifts are that patch's motion: near zero while the form
               visibly moves means the texture is not attached to the surface.

Usage
  lookdev_lab.py tone --input values.json | --image frame.hdr [--encoding linear] [--exposure 0]
                      [--curves clip,reinhard,aces-fit,hable] [--match-grey 0.46] [--outdir dir]
                      [--sheet s.png] [--output r.json]
  lookdev_lab.py light-ratio --input kf.json | --image frame.png [--encoding srgb] --lit x,y,w,h
                             --shadow x,y,w,h [--rim x,y,w,h] [--grey x,y,w,h] [--output r.json]
  lookdev_lab.py shimmer --input series.json | --frames dir [--pattern *.png] [--encoding srgb] [--align]
                         [--region x,y,w,h] [--sigma 1.5] [--block 16] [--fine-limit 0.01] [--flicker-limit 0.03]
                         [--map heat.png] [--map-scale 0.05] [--output r.json]
  lookdev_lab.py --self-test
Scalar JSON: tone {"values": [...], "exposure_stops": 0}; light-ratio {"key": k, "fill": f};
shimmer {"series": [...]}. Thresholds in reports are review prompts, not verdicts. Needs numpy (and Pillow
for images). Writes only to explicit paths and refuses to overwrite without --force.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import statistics
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _look_image as li  # noqa: E402
from _look_io import (emit_json, finding, finite, list_frames, load_json, overall, parse_region,  # noqa: E402
                      read_image, write_bytes, write_image)


# ---------------------------------------------------------------- scalar forms (original behaviour)
def reinhard(x):
    return x / (1 + x)


def aces_fitted(x):
    a, b, c, d, e = 2.51, .03, 2.43, .59, .14
    return max(0, min(1, (x * (a * x + b)) / (x * (c * x + d) + e)))


def tone_scalar(values, exposure=0):
    gain = 2 ** float(exposure)
    rows = []
    for x in values:
        x = finite(x, "value")
        y = max(0, x * gain)
        rows.append({"linear": x, "exposed": y, "reinhard": reinhard(y), "aces_fitted": aces_fitted(y),
                     "hable": float(li.tone_curve(y, "hable"))})
    return {"samples": rows}


def light_ratio_scalar(key, fill):
    key, fill = finite(key, "key"), finite(fill, "fill")
    if key <= 0 or fill <= 0:
        raise ValueError("key and fill must be > 0")
    return {"ratio": key / fill, "stops": math.log2(key / fill)}


def shimmer_scalar(series):
    xs = [finite(v, "series value") for v in series]
    if len(xs) < 2:
        raise ValueError("need >= 2 samples")
    dif = [b - a for a, b in zip(xs, xs[1:])]
    return {"mean": statistics.fmean(xs), "peak_to_peak": max(xs) - min(xs),
            "frame_delta_rms": math.sqrt(statistics.fmean(d * d for d in dif)),
            "sign_reversals": sum((a < 0 < b) or (a > 0 > b) for a, b in zip(dif, dif[1:]))}


# ---------------------------------------------------------------- images
def _load(path, encoding):
    array, info = read_image(path)
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    enc = "linear" if info["bits"] == "float" else encoding
    return li.decode(array[..., :3], enc), info


def _save_png(image, path, force, sources):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return write_bytes(path, buffer.getvalue(), force, sources)


def _grey_code(name, stops):
    return float(li.srgb_encode(li.tone_curve(np.array([0.18 * 2.0 ** stops]), name))[0])


def grey_offset(name, target, base=0.0):
    """Stops to add to `base` so that an 18% grey lands on display code `target` through curve `name`."""
    lo, hi = -10.0, 10.0
    if not _grey_code(name, base + lo) <= target <= _grey_code(name, base + hi):
        raise ValueError(f"{name} cannot place mid grey at code {target}")
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if _grey_code(name, base + mid) < target else (lo, mid)
    return 0.5 * (lo + hi)


def tone_image(args):
    lin, info = _load(args.image, args.encoding)
    if info["bits"] != "float" and args.encoding != "linear":
        note = "an encoded display image carries no light above white; tone-map scene-linear renders (.hdr, .npy)"
    else:
        note = None
    if args.match_grey is not None and not 0.0 < args.match_grey < 1.0:
        raise ValueError("--match-grey is a display code between 0 and 1, such as 0.46")
    exposed = np.maximum(lin * 2.0 ** args.exposure, 0.0)
    y = li.luminance(exposed)
    above = y > 1.0
    curves = [c.strip() for c in args.curves.split(",") if c.strip()]
    rows, cells, findings = [], [], []
    for name in curves:
        # with --match-grey each curve gets its own exposure offset, so the comparison is of roll-off and
        # contrast shape rather than of how bright each curve happens to place mid grey
        offset = grey_offset(name, args.match_grey, args.exposure) if args.match_grey is not None else 0.0
        display = li.tone_curve(exposed * 2.0 ** offset, name)
        codes = np.clip(li.srgb_encode(display), 0, 1)
        clipped = float(np.mean(np.any(codes >= 0.998, axis=-1)))
        grey = _grey_code(name, args.exposure + offset)
        row = {"curve": name, "grey_offset_stops": round(offset, 4), "mid_grey_code": round(grey, 4),
               "clipped_fraction": round(clipped, 6),
               "highlight_code_p999": round(float(np.percentile(codes @ li.LUMA, 99.9)), 4),
               "shadow_code_p1": round(float(np.percentile(codes @ li.LUMA, 1)), 4)}
        if args.outdir:
            row["output"] = write_image(Path(args.outdir) / f"tone-{name}.png", codes, bits=16, force=args.force,
                                        sources=[args.image])
        rows.append(row)
        cells.append((codes, f"{name}: grey {grey:.2f}, clip {clipped:.1%}"))
        if clipped > 0.02:
            findings.append(finding("WARN", "curve-clips", f"{name} clips {clipped:.1%} of pixels at this exposure",
                                    curve=name))
    result = {"tool": "lookdev_lab", "operation": "tone", "image": str(args.image), "exposure_stops": args.exposure,
              "scene_above_white_fraction": round(float(above.mean()), 6),
              "scene_peak_stops_above_white": round(math.log2(max(float(y.max()), 1e-9)), 3) if above.any() else 0.0,
              "curves": rows, "note": note, "findings": findings,
              "curve_notes": "aces-fit is Narkowicz's fit of the ACES reference rendering (its author pre-scales input by 0.6 "
                             "to match the original); it is not an ACES output transform. Compare curves on the real "
                             "display path before locking one."}
    if args.sheet:
        title = f"tone curves at {args.exposure:+.2f} stops" + (
            f", each exposed to put mid grey on {args.match_grey:.2f}" if args.match_grey is not None else "")
        result["sheet"] = _save_png(li.contact_sheet(cells, len(cells), title=title),
                                    args.sheet, args.force, [args.image])
    result["status"] = overall(findings)
    return result


def _median_lum(lin, region):
    x, y, w, h = region
    return float(np.median(li.luminance(lin[y:y + h, x:x + w])))


def light_ratio_image(args):
    lin, _ = _load(args.image, args.encoding)
    shape = lin.shape
    regions = {"lit": parse_region(args.lit, shape), "shadow": parse_region(args.shadow, shape)}
    if args.rim:
        regions["rim"] = parse_region(args.rim, shape)
    if args.grey:
        regions["grey"] = parse_region(args.grey, shape)
    values = {k: _median_lum(lin, r) for k, r in regions.items()}
    findings = []
    for name, (x, y, w, h) in regions.items():
        codes = li.srgb_encode(np.clip(lin[y:y + h, x:x + w], 0, None))
        if np.mean(np.any(codes >= 0.998, axis=-1)) > 0.05:
            findings.append(finding("WARN", "region-clipped", f"the {name} region clips; its ratio is a lower bound",
                                    region=name))
    if values["shadow"] <= 0 or values["lit"] <= 0:
        raise ValueError("lit and shadow regions must have luminance above zero")
    out = {"tool": "lookdev_lab", "operation": "light-ratio", "regions": {k: list(v) for k, v in regions.items()},
           "median_luminance": {k: round(v, 6) for k, v in values.items()},
           "key_to_fill": light_ratio_scalar(values["lit"], values["shadow"])}
    if "rim" in values and values["rim"] > 0:
        out["rim_stops_over_key"] = round(math.log2(values["rim"] / values["lit"]), 3)
    if "grey" in values and values["grey"] > 0:
        out["stops_relative_to_grey"] = {k: round(math.log2(max(v, 1e-9) / values["grey"]), 3)
                                         for k, v in values.items() if k != "grey"}
    out["findings"] = findings
    out["status"] = overall(findings)
    return out


def heat_map(values, scale):
    """Black through red to yellow, scaled so `scale` reaches yellow."""
    t = np.clip(values / max(scale, 1e-9), 0, 1)
    return np.stack([np.clip(2 * t, 0, 1), np.clip(2 * t - 1, 0, 1), np.zeros_like(t)], axis=-1)


def shimmer_frames(args):
    paths = list_frames(args.frames, args.pattern)
    if len(paths) < 3:
        raise ValueError("shimmer needs at least three frames")
    planes, means = [], []
    for p in paths:
        lin, _ = _load(p, args.encoding)
        if args.region:
            x, y, w, h = parse_region(args.region, lin.shape)
            lin = lin[y:y + h, x:x + w]
        lum = np.maximum(li.luminance(lin), 0.0)
        means.append(float(lum.mean()))
        planes.append(np.clip(li.srgb_encode(lum), 0, 1))
    shapes = {p.shape for p in planes}
    if len(shapes) != 1:
        raise ValueError(f"frames differ in size: {sorted(shapes)}")
    valid = np.ones(planes[0].shape, bool)
    shifts, step_shifts = [(0.0, 0.0)], []
    if args.align:
        total_dx = total_dy = 0.0
        aligned = [planes[0]]
        for prev, cur in zip(planes, planes[1:]):
            dx, dy, _ = li.phase_shift(prev, cur)
            step_shifts.append(math.hypot(dx, dy))
            total_dx, total_dy = total_dx + dx, total_dy + dy
            moved, ok = li.translate(cur, -total_dx, -total_dy)
            aligned.append(moved)
            valid &= ok
            shifts.append((round(total_dx, 3), round(total_dy, 3)))
        planes = aligned
    motion = {"cumulative_shift_px": shifts if args.align else None,
              "median_step_shift_px": round(float(np.median(step_shifts)), 3) if step_shifts else None}
    if int(valid.sum()) < 64:
        return {"tool": "lookdev_lab", "operation": "shimmer", "frames": len(paths), "aligned": True, **motion,
                "measured_pixels": int(valid.sum()),
                "findings": [finding("WARN", "content-left-region", "the content moved further than the region holds, so "
                                     "too few pixels stay in common to measure instability; the shifts above are still "
                                     "the content's motion. Use a larger region or fewer frames.")],
                "status": "WARN", "note": None}
    stack = np.stack(planes)
    blur = np.stack([li.gaussian_blur(p, args.sigma) for p in planes])
    fine, coarse = stack - blur, blur
    d_fine, d_coarse = np.diff(fine, axis=0), np.diff(coarse, axis=0)
    rms_fine = np.sqrt((d_fine ** 2).mean(axis=0))
    rms_coarse = np.sqrt((d_coarse ** 2).mean(axis=0))
    eps = 1.0 / 255
    moving = (np.abs(d_fine[:-1]) > eps) & (np.abs(d_fine[1:]) > eps)
    reversals = moving & (d_fine[:-1] * d_fine[1:] < 0)
    pairs = moving.sum(axis=0)
    reversal_rate = np.where(pairs > 0, reversals.sum(axis=0) / np.maximum(pairs, 1), 0.0)
    v = valid
    hot = rms_fine[v]
    series = [math.log2(max(m, 1e-9)) for m in means]
    steps = np.diff(series)
    block = max(4, args.block)
    h, w = rms_fine.shape
    blocks = []
    for by in range(0, h - block + 1, block):
        for bx in range(0, w - block + 1, block):
            sel = v[by:by + block, bx:bx + block]
            if sel.mean() > 0.5:
                blocks.append((float(rms_fine[by:by + block, bx:bx + block][sel].mean()), bx, by))
    blocks.sort(reverse=True)
    active = pairs[v] > 0
    result = {
        "tool": "lookdev_lab", "operation": "shimmer", "frames": len(paths), "aligned": bool(args.align),
        **motion, "measured_pixels": int(v.sum()),
        "fine_band_sigma_px": args.sigma,
        "fine_delta_rms_code": {"mean": round(float(hot.mean()), 5), "p99": round(float(np.percentile(hot, 99)), 5)},
        "coarse_delta_rms_code": {"mean": round(float(rms_coarse[v].mean()), 5),
                                  "p99": round(float(np.percentile(rms_coarse[v], 99)), 5)},
        "fine_reversal_rate_where_changing": round(float(reversal_rate[v][active].mean()), 4) if active.any() else None,
        "exposure_series_stops": [round(s, 4) for s in series],
        "exposure_step_rms_stops": round(float(np.sqrt((steps ** 2).mean())), 4),
        "exposure_peak_to_peak_stops": round(float(max(series) - min(series)), 4),
        "worst_blocks": [{"x": bx, "y": by, "size": block, "fine_delta_rms_code": round(val, 5)} for val, bx, by in blocks[:5]],
    }
    findings = []
    if result["fine_delta_rms_code"]["p99"] > args.fine_limit:
        rate = result["fine_reversal_rate_where_changing"] or 0.0
        kind = ("alternating fine detail: aliasing, sampling noise, unstable denoising or boil" if rate >= 0.5 else
                "steady fine change: motion that alignment did not remove, or drifting texture")
        findings.append(finding("WARN", "fine-instability", f"fine detail changes frame to frame ({kind}); inspect the "
                                "worst blocks at speed", p99=result["fine_delta_rms_code"]["p99"], reversal_rate=rate))
    if result["exposure_step_rms_stops"] > args.flicker_limit:
        findings.append(finding("WARN", "exposure-flicker", "whole-frame brightness steps between frames; check light, "
                                "exposure, volume sampling and denoiser history", rms_stops=result["exposure_step_rms_stops"]))
    if args.map:
        scale = args.map_scale if args.map_scale else max(float(np.percentile(hot, 99.5)), args.fine_limit)
        heat = heat_map(np.where(v, rms_fine, 0.0), scale)
        result["map_scale_code"] = round(scale, 5)
        result["map"] = write_image(args.map, heat, bits=8, force=args.force)
    result["findings"] = findings
    result["status"] = overall(findings)
    result["note"] = ("Numbers locate instability; whether it reads as shimmer, intended boil or life is judged by "
                      "watching the sequence at speed and delivery size.")
    return result


# ---------------------------------------------------------------- command line
def run(args):
    if args.command == "tone":
        if args.input:
            d = load_json(args.input)
            return {"tool": "lookdev_lab", "operation": "tone", "status": "PASS",
                    **tone_scalar(d["values"], d.get("exposure_stops", 0))}
        if not args.image:
            raise ValueError("tone needs --input or --image")
        return tone_image(args)
    if args.command == "light-ratio":
        if args.input:
            d = load_json(args.input)
            return {"tool": "lookdev_lab", "operation": "light-ratio", "status": "PASS",
                    **light_ratio_scalar(d["key"], d["fill"])}
        if not (args.image and args.lit and args.shadow):
            raise ValueError("light-ratio needs --input, or --image with --lit and --shadow")
        return light_ratio_image(args)
    if args.input:
        d = load_json(args.input)
        return {"tool": "lookdev_lab", "operation": "shimmer", "status": "PASS", **shimmer_scalar(d["series"])}
    if not args.frames:
        raise ValueError("shimmer needs --input or --frames")
    return shimmer_frames(args)


def self_test():
    checks = {}
    parser = build_parser()
    s = tone_scalar([0, 0.18, 1, 4], 0)["samples"]
    checks["scalar_tone_reference"] = abs(s[2]["reinhard"] - 0.5) < 1e-12 and abs(s[2]["aces_fitted"] - 2.54 / 3.16) < 1e-9
    checks["scalar_ratio_reference"] = abs(light_ratio_scalar(8, 2)["stops"] - 2) < 1e-9
    checks["scalar_shimmer_reference"] = shimmer_scalar([1, 2, 1, 2])["sign_reversals"] == 2
    import contextlib
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ramp = np.tile(np.geomspace(0.01, 8.0, 128)[None, :, None], (16, 1, 3))
        np.save(tmp / "ramp.npy", ramp.astype(np.float32))
        with contextlib.redirect_stdout(io.StringIO()):
            t = run(parser.parse_args(["tone", "--image", str(tmp / "ramp.npy"), "--curves", "clip,reinhard,aces-fit",
                                       "--sheet", str(tmp / "tone.png")]))
        by = {r["curve"]: r for r in t["curves"]}
        checks["tone_clip_vs_rolloff"] = by["clip"]["clipped_fraction"] > 0.25 and by["reinhard"]["clipped_fraction"] == 0.0
        checks["tone_peak_above_white"] = abs(t["scene_peak_stops_above_white"] - 3.0) < 0.05
        with contextlib.redirect_stdout(io.StringIO()):
            m = run(parser.parse_args(["tone", "--image", str(tmp / "ramp.npy"), "--curves", "clip,reinhard,aces-fit,hable",
                                       "--match-grey", "0.46"]))
        checks["tone_match_grey"] = all(abs(r["mid_grey_code"] - 0.46) < 1e-4 for r in m["curves"]) and \
            abs([r for r in m["curves"] if r["curve"] == "clip"][0]["grey_offset_stops"]) < 0.01
        img = np.zeros((40, 80, 3))
        img[:, :40] = 0.4
        img[:, 40:] = 0.1
        write_image(tmp / "lr.png", li.srgb_encode(img), bits=16)
        r = run(parser.parse_args(["light-ratio", "--image", str(tmp / "lr.png"), "--lit", "5,5,30,30",
                                   "--shadow", "45,5,30,30"]))
        checks["image_ratio_two_stops"] = abs(r["key_to_fill"]["stops"] - 2.0) < 0.01
        rng = np.random.default_rng(4)
        base = li.gaussian_blur(rng.random((96, 128)), 2.0)
        base = (base - base.min()) / (base.max() - base.min()) * 0.6 + 0.1
        light = np.linspace(0.5, 1.0, 128)[None, :]
        for name, maker in (("pan", lambda i: np.roll(base, 2 * i, axis=1)),
                            ("swim", lambda i: base * np.roll(light, 6 * i, axis=1)),   # shading moves, texture does not
                            ("alias", lambda i: base + np.where((np.arange(128)[None, :] % 2 == i % 2)
                                                                & (np.arange(96)[:, None] < 32)
                                                                & (np.arange(128)[None, :] < 32), 0.15, 0.0))):
            folder = tmp / name
            for i in range(8):
                frame = maker(i)
                write_image(folder / f"f{i:03d}.png", np.repeat(np.clip(frame, 0, 1)[..., None], 3, -1), bits=16)
        with contextlib.redirect_stdout(io.StringIO()):
            raw = run(parser.parse_args(["shimmer", "--frames", str(tmp / "pan"), "--encoding", "linear"]))
            aligned = run(parser.parse_args(["shimmer", "--frames", str(tmp / "pan"), "--encoding", "linear", "--align"]))
            alias = run(parser.parse_args(["shimmer", "--frames", str(tmp / "alias"), "--encoding", "linear",
                                           "--map", str(tmp / "heat.png")]))
        checks["pan_removed_by_alignment"] = (aligned["fine_delta_rms_code"]["p99"] < 0.3 * raw["fine_delta_rms_code"]["p99"]
                                              and abs(aligned["cumulative_shift_px"][1][0] - 2.0) < 0.1)
        with contextlib.redirect_stdout(io.StringIO()):
            swim = run(parser.parse_args(["shimmer", "--frames", str(tmp / "swim"), "--encoding", "linear", "--align",
                                          "--region", "40,20,48,48"]))
            stuck = run(parser.parse_args(["shimmer", "--frames", str(tmp / "pan"), "--encoding", "linear", "--align",
                                           "--region", "40,20,48,48"]))
            gone = run(parser.parse_args(["shimmer", "--frames", str(tmp / "pan"), "--encoding", "linear", "--align",
                                          "--region", "40,20,10,10"]))
        checks["attachment_read_from_patch_motion"] = (swim["median_step_shift_px"] < 0.3
                                                       and abs(stuck["median_step_shift_px"] - 2.0) < 0.2)
        checks["content_leaving_region_reported"] = gone["findings"][0]["code"] == "content-left-region"
        worst = alias["worst_blocks"][0]
        checks["alias_located_and_alternating"] = (worst["x"] < 32 and worst["y"] < 32
                                                   and alias["fine_reversal_rate_where_changing"] > 0.9)
        try:
            run(parser.parse_args(["shimmer", "--frames", str(tmp / "alias"), "--encoding", "linear",
                                   "--map", str(tmp / "heat.png")]))
            checks["refuses_overwrite"] = False
        except FileExistsError:
            checks["refuses_overwrite"] = True
    ok = all(checks.values())
    return {"tool": "lookdev_lab", "self_test": "PASS" if ok else "FAILED", "checks": checks}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("tone", help="tone curves on values or a linear frame")
    p.add_argument("--input", help="scalar JSON")
    p.add_argument("--image")
    p.add_argument("--encoding", default="linear", choices=li.ENCODINGS, help="transfer of an integer image file")
    p.add_argument("--exposure", type=float, default=0.0, help="stops applied before the curve")
    p.add_argument("--curves", default="clip,reinhard,aces-fit,hable")
    p.add_argument("--match-grey", type=float, default=None,
                   help="give each curve the exposure that puts 18%% grey on this display code (e.g. 0.46)")
    p.add_argument("--outdir")
    p.add_argument("--sheet")
    p = sub.add_parser("light-ratio", help="key to fill ratio from values or regions")
    p.add_argument("--input", help="scalar JSON")
    p.add_argument("--image")
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
    p.add_argument("--lit")
    p.add_argument("--shadow")
    p.add_argument("--rim")
    p.add_argument("--grey")
    p = sub.add_parser("shimmer", help="temporal instability of a series or frames")
    p.add_argument("--input", help="scalar JSON")
    p.add_argument("--frames")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
    p.add_argument("--align", action="store_true", help="remove whole-frame translation first")
    p.add_argument("--region")
    p.add_argument("--sigma", type=float, default=1.5, help="fine band is detail finer than this Gaussian sigma (px)")
    p.add_argument("--block", type=int, default=16)
    p.add_argument("--fine-limit", type=float, default=0.01, help="p99 fine delta RMS in code values that prompts review")
    p.add_argument("--flicker-limit", type=float, default=0.03, help="exposure step RMS in stops that prompts review")
    p.add_argument("--map")
    p.add_argument("--map-scale", type=float, default=None,
                   help="fine delta RMS (code values) shown as full heat; give the same value to compare two runs")
    for p in sub.choices.values():
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["self_test"] == "PASS" else 1
    if not args.command:
        parser.error("choose tone, light-ratio or shimmer, or --self-test")
    try:
        result = run(args)
        emit_json(result, args.output, args.force)
        return 1 if result.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({"tool": "lookdev_lab", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
