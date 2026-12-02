#!/usr/bin/env python3
"""Classify what makes a frame look weak before changing settings, and show where its detail budget goes.

Subcommands
  symptoms     measure the visible-quality symptoms of one frame: noise (Immerkaer estimate, in 8-bit
               levels), banding (plateau length and step size in smooth gradients, and whether dither
               is present), clipping and crushed blacks, edge softness (median 10-90 style edge width in
               pixels), ringing candidates beside strong edges, and the share of energy near the pixel
               Nyquist limit (an aliasing and noise pointer). Each symptom names where to look next.
  edge-budget  map edge and fine-detail energy against the focal region(s): the share of the frame's edge
               energy inside the focus compared with the focus's share of the area, and the blocks outside
               the focus that compete with it. Writes an overlay when asked.

Usage
  quality_diagnosis.py symptoms --image frame.png [--encoding srgb] [--region x,y,w,h] [--output r.json] [--force]
  quality_diagnosis.py edge-budget --image frame.png [--encoding srgb] --focus x,y,w,h [--focus ...]
                                   [--mask focus.png] [--block 32] [--overlay o.png] [--output r.json] [--force]
  quality_diagnosis.py --self-test
Measurements point at causes; they do not grade beauty. A symptom is confirmed by looking at the frame at
delivery size and in motion. Needs numpy (and Pillow for files); scipy speeds up the morphology.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _look_image as li  # noqa: E402
from _look_io import emit_json, finding, overall, parse_region, read_image, write_image  # noqa: E402

NEXT = {
    "noise": "renderer sampling and denoising: separate Monte Carlo noise from texture before adding samples",
    "banding": "output proof: bit depth, dither and encode settings; smooth gradients need dither or more bits",
    "clipping": "exposure and tone curve: bring highlights back under white or choose a curve that rolls off",
    "crushing": "exposure, lift and display transform: shadow separation is lost",
    "softness": "focus, motion blur, the downsample filter or texture filtering; compare with the source render",
    "ringing": "the resampling filter or output sharpening: try a softer kernel, sharpen less, sharpen last",
    "near_nyquist": "aliasing-prone detail or noise: supersample, filter textures, or simplify the finest band",
}


def load(path, encoding):
    array, info = read_image(path)
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    lin = li.decode(array[..., :3], "linear" if info["bits"] == "float" else encoding)
    return np.maximum(lin, 0.0)


def _local(plane, size, kind):
    try:
        from scipy.ndimage import maximum_filter, minimum_filter
        return (maximum_filter if kind == "max" else minimum_filter)(plane, size=size, mode="nearest")
    except ImportError:
        pad = size // 2
        p = np.pad(plane, pad, mode="edge")
        stack = [p[dy:dy + plane.shape[0], dx:dx + plane.shape[1]] for dy in range(size) for dx in range(size)]
        return np.max(stack, axis=0) if kind == "max" else np.min(stack, axis=0)


def symptoms(lin):
    codes = np.clip(li.srgb_encode(lin), 0, 1)
    lum = codes @ li.LUMA
    levels = lum * 255.0
    out = {}
    sigma = li.noise_sigma(levels)
    out["noise_sigma_levels"] = None if sigma is None else round(sigma, 3)
    # banding: runs of identical 8-bit levels inside smooth, sloped areas, per channel (each channel steps at
    # its own places, so luma alone would hide the plateaus); the channel with the longest plateaus is reported
    best = None
    for c, channel in enumerate("RGB"):
        plane_levels = codes[..., c] * 255.0
        q = np.round(plane_levels).astype(int)
        smooth = li.gaussian_blur(plane_levels, 8.0)    # wide enough to see the underlying slope through steps
        slope = li.gradient_magnitude(smooth) / 8.0
        gentle = (slope > 0.02) & (slope < 0.6)
        runs, steps = [], []
        for plane, mask in ((q, gentle), (q.T, gentle.T)):
            for row, m in zip(plane, mask):
                if m.sum() < 16:
                    continue
                idx = np.flatnonzero(m)
                for part in np.split(idx, np.flatnonzero(np.diff(idx) != 1) + 1):
                    if len(part) < 16:
                        continue
                    seg = row[part]
                    change = np.flatnonzero(np.diff(seg) != 0)
                    if len(change) >= 2:
                        runs.extend(np.diff(change).tolist())          # plateaus between interior changes
                        steps.extend(np.abs(np.diff(seg)[change]).tolist())
        plateau = float(np.median(runs)) if runs else None
        if best is None or (plateau or 0) > (best["plateau_median_px"] or 0):
            best = {"channel": channel, "smooth_sloped_fraction": round(float(gentle.mean()), 4),
                    "plateau_median_px": plateau, "step_median_levels": float(np.median(steps)) if steps else None}
    channel_noise = li.noise_sigma(codes[..., "RGB".index(best["channel"])] * 255.0)
    best["dither_present"] = bool(channel_noise is not None and channel_noise >= 0.5)
    out["banding"] = best
    out["clipped_fraction"] = round(float(np.mean(np.any(codes >= 0.998, axis=-1))), 6)
    out["crushed_fraction"] = round(float(np.mean(lum <= 0.004)), 6)
    # edge width: step height over peak slope at strong edges (an ideal ramp gives its own width)
    grad = li.gradient_magnitude(lum) / 8.0
    strong = grad >= max(np.percentile(grad, 98), 0.02)
    hi, lo = _local(lum, 9, "max"), _local(lum, 9, "min")
    height = (hi - lo)[strong]
    peak = grad[strong]
    usable = height > 0.1
    out["edge_width_median_px"] = round(float(np.median(height[usable] / peak[usable])), 3) if usable.sum() > 20 else None
    # ringing candidates: profiles across isolated strong steps, overshoot beyond the plateaus 5 to 8 px either
    # side, counted only above the noise; a reference comparison (added_overshoot) is what confirms it
    out["ringing"] = li.edge_overshoot(levels, strong, noise=sigma or 0.0)
    # energy within the top fifth of the frequency range
    spec = np.abs(np.fft.fftshift(np.fft.fft2(lum - lum.mean()))) ** 2
    fy = np.fft.fftshift(np.fft.fftfreq(lum.shape[0]))[:, None]
    fx = np.fft.fftshift(np.fft.fftfreq(lum.shape[1]))[None, :]
    radius = np.hypot(fx, fy)
    total = spec.sum()
    out["near_nyquist_energy_share"] = round(float(spec[radius > 0.4].sum() / total), 5) if total > 0 else 0.0
    return out


def symptom_findings(s):
    f = []
    if s["noise_sigma_levels"] is not None and s["noise_sigma_levels"] > 2.0:
        f.append(finding("WARN", "noise", f"noise of about {s['noise_sigma_levels']:.1f} levels", next=NEXT["noise"]))
    b = s["banding"]
    if b["plateau_median_px"] and b["plateau_median_px"] >= 8 and not b["dither_present"]:
        f.append(finding("WARN", "banding", f"gradients step in plateaus of about {b['plateau_median_px']:.0f} px with "
                         "no dither", next=NEXT["banding"]))
    if s["clipped_fraction"] > 0.01:
        f.append(finding("WARN", "clipping", f"{s['clipped_fraction']:.1%} of pixels clip", next=NEXT["clipping"]))
    if s["crushed_fraction"] > 0.05:
        f.append(finding("WARN", "crushing", f"{s['crushed_fraction']:.1%} of pixels are crushed to black",
                         next=NEXT["crushing"]))
    if s["edge_width_median_px"] and s["edge_width_median_px"] > 3.0:
        f.append(finding("WARN", "softness", f"strong edges are about {s['edge_width_median_px']:.1f} px wide",
                         next=NEXT["softness"]))
    r = s["ringing"]
    # a filter or sharpening lobe sits on nearly every isolated step, so most of them must overshoot past the
    # noise; scattered exceedances on a noisy frame are noise tails and real rims, not ringing
    if r["overshoot_share"] is not None and r["overshoot_share"] >= 0.5 \
            and r["overshoot_p95_levels"] >= max(4.0, r["count_floor_levels"]):
        f.append(finding("WARN", "ringing-candidate", f"profiles across isolated edges overshoot their plateaus by up to "
                         f"{r['overshoot_p95_levels']:.0f} levels (95th percentile); a rim or highlight beside the "
                         "edge reads the same, so confirm against an unsharpened or box-filtered version",
                         next=NEXT["ringing"]))
    if s["near_nyquist_energy_share"] > 0.05:
        f.append(finding("WARN", "near-nyquist", "much of the energy sits at the finest frequencies the pixels can hold",
                         next=NEXT["near_nyquist"]))
    return f


def edge_budget(lin, focus_mask, block):
    lab = li.lab_from_linear(lin)
    lum_codes = np.clip(li.srgb_encode(li.luminance(lin)), 0, 1)
    energy = li.gradient_magnitude(lab[..., 0] / 100.0) / 8.0 + np.abs(lum_codes - li.gaussian_blur(lum_codes, 1.5))
    total = float(energy.sum())
    if total <= 0:
        raise ValueError("the frame has no edges or detail to budget")
    area_share = float(focus_mask.mean())
    energy_share = float(energy[focus_mask].sum() / total)
    focus_mean = float(energy[focus_mask].mean())
    competitors = []
    h, w = energy.shape
    for by in range(0, h - block + 1, block):
        for bx in range(0, w - block + 1, block):
            if focus_mask[by:by + block, bx:bx + block].mean() > 0.5:
                continue
            value = float(energy[by:by + block, bx:bx + block].mean())
            if value >= focus_mean:
                competitors.append({"x": bx, "y": by, "size": block, "energy_vs_focus": round(value / focus_mean, 3)})
    competitors.sort(key=lambda c: -c["energy_vs_focus"])
    return energy, {"focus_area_share": round(area_share, 4), "focus_energy_share": round(energy_share, 4),
                    "concentration": round(energy_share / area_share, 3) if area_share > 0 else None,
                    "competing_blocks": competitors[:12], "competing_block_count": len(competitors)}


def run(args):
    lin = load(args.image, args.encoding)
    if args.command == "symptoms":
        if args.region:
            x, y, w, h = parse_region(args.region, lin.shape)
            lin = lin[y:y + h, x:x + w]
        if min(lin.shape[:2]) < 16:
            raise ValueError("measure at least 16x16 pixels")
        s = symptoms(lin)
        findings = symptom_findings(s)
        return {"tool": "quality_diagnosis", "operation": "symptoms", "image": str(args.image), "region": args.region,
                "symptoms": s, "findings": findings, "status": overall(findings),
                "note": "Classify the visible symptom first, then fix its cause in the order: intent, form, value and "
                        "material, light, sampling, colour pipeline, stylisation, finish."}
    mask = np.zeros(lin.shape[:2], bool)
    for text in args.focus:
        x, y, w, h = parse_region(text, lin.shape)
        mask[y:y + h, x:x + w] = True
    if args.mask:
        m, _ = read_image(args.mask)
        if m.shape[:2] != lin.shape[:2]:
            raise ValueError("the focus mask is not the frame's size")
        mask |= m[..., 0] > 0.5
    if not mask.any() or mask.all():
        raise ValueError("give a focus region that covers part of the frame (--focus or --mask)")
    energy, report = edge_budget(lin, mask, max(8, args.block))
    findings = []
    noise = li.noise_sigma(np.clip(li.srgb_encode(li.luminance(lin)), 0, 1) * 255.0)
    if noise is not None and noise > 2.0:
        findings.append(finding("WARN", "noise-counts-as-detail", f"the frame carries about {noise:.1f} levels of noise, "
                                "which this measure counts as detail; budget a converged or denoised frame"))
    if report["concentration"] is not None and report["concentration"] < 1.0:
        findings.append(finding("WARN", "detail-outside-focus", "the focus holds less than its share of edge and detail "
                                "energy; quiet the competing blocks before adding detail to the subject",
                                concentration=report["concentration"]))
    if report["competing_block_count"]:
        findings.append(finding("WARN", "competitors", f"{report['competing_block_count']} block(s) outside the focus "
                                "are at least as busy as the focus", blocks=report["competing_blocks"][:5]))
    if args.overlay:
        codes = np.clip(li.srgb_encode(lin), 0, 1) * 0.45
        heat = np.clip(energy / max(float(np.percentile(energy, 99)), 1e-6), 0, 1)
        overlay = codes.copy()
        overlay[..., 0] = np.clip(codes[..., 0] + heat, 0, 1)
        overlay[..., 1] = np.clip(codes[..., 1] + 0.5 * heat ** 2, 0, 1)
        edge = mask ^ (li.box_blur(mask.astype(float), 1) > 0.999)
        overlay[edge] = [0.2, 0.8, 1.0]
        report["overlay"] = write_image(args.overlay, overlay, bits=8, force=args.force, sources=[args.image])
    return {"tool": "quality_diagnosis", "operation": "edge-budget", "image": str(args.image), **report,
            "findings": findings, "status": overall(findings),
            "note": "Energy shows where the eye is invited, not where it must go; meaning and motion also steer it."}


def self_test():
    checks = {}
    parser = build_parser()
    import contextlib
    rng = np.random.default_rng(2)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        flat = np.full((96, 96), 0.45) + rng.normal(0, 3 / 255, (96, 96))
        s = symptoms(li.srgb_decode(np.repeat(np.clip(flat, 0, 1)[..., None], 3, -1)))
        checks["noise_measured"] = abs(s["noise_sigma_levels"] - 3.0) < 0.4
        ramp = np.tile(np.linspace(0.40, 0.45, 256)[None, :], (64, 1))
        quant = np.round(ramp * 255) / 255
        b = symptoms(li.srgb_decode(np.repeat(quant[..., None], 3, -1)))
        dithered = np.round(ramp * 255 + rng.normal(0, 0.8, ramp.shape)) / 255
        d = symptoms(li.srgb_decode(np.repeat(dithered[..., None], 3, -1)))
        checks["banding_found_and_dither_seen"] = (b["banding"]["plateau_median_px"] >= 15
                                                   and not b["banding"]["dither_present"] and d["banding"]["dither_present"])
        step = np.zeros((64, 64))
        step[:, 32:] = 1.0
        sharp = symptoms(li.srgb_decode(np.repeat(np.clip(step * 0.6 + 0.2, 0, 1)[..., None], 3, -1)))
        soft = symptoms(li.srgb_decode(np.repeat(np.clip(li.gaussian_blur(step, 2.0) * 0.6 + 0.2, 0, 1)[..., None], 3, -1)))
        # a one-pixel step measures 2 px wide (the 3x3 derivative spreads it); a sigma-2 blur about 2.5 sigma
        checks["softness_orders_edges"] = sharp["edge_width_median_px"] <= 2.01 and 4.0 < soft["edge_width_median_px"] < 6.0
        small = np.repeat(np.clip(step[::4, ::4] * 0.6 + 0.2, 0, 1)[..., None], 3, -1)
        ring = li.resize(small, 64, 64, "lanczos3")
        boxy = li.resize(small, 64, 64, "box")
        r1 = symptoms(li.srgb_decode(np.clip(ring, 0, 1)))["ringing"]
        r2 = symptoms(li.srgb_decode(np.clip(boxy, 0, 1)))["ringing"]
        checks["ringing_seen_after_lanczos"] = (r1["overshoot_p95_levels"] > 10 and r2["overshoot_p95_levels"] < 0.5
                                                and sharp["ringing"]["overshoot_share"] == 0.0
                                                and soft["ringing"]["overshoot_share"] == 0.0)
        noisy = np.clip(ring + rng.normal(0, 2 / 255, ring.shape), 0, 1)
        r3 = symptoms(li.srgb_decode(np.clip(boxy + rng.normal(0, 2 / 255, ring.shape), 0, 1)))
        checks["noise_not_read_as_ringing"] = r3["ringing"]["overshoot_share"] is not None and \
            r3["ringing"]["overshoot_share"] < 0.1 and \
            symptoms(li.srgb_decode(noisy))["ringing"]["overshoot_share"] > 0.5
        frame = np.full((128, 128, 3), 0.3)
        frame[:48, 80:] = li.srgb_decode(np.clip(0.5 + 0.3 * rng.standard_normal((48, 48, 1)), 0, 1))
        frame[60:100, 20:60] = 0.6
        path = tmp / "f.png"
        write_image(path, li.srgb_encode(frame), bits=16)
        with contextlib.redirect_stdout(io.StringIO()):
            busy = run(parser.parse_args(["edge-budget", "--image", str(path), "--focus", "20,60,40,40",
                                          "--overlay", str(tmp / "o.png")]))
            on = run(parser.parse_args(["edge-budget", "--image", str(path), "--focus", "80,0,48,48"]))
        checks["edge_budget_finds_competitor"] = busy["concentration"] < 1.0 and busy["competing_block_count"] >= 1 \
            and on["concentration"] > 2.0
        checks["overlay_written"] = Path(busy["overlay"]).is_file()
    ok = all(checks.values())
    return {"tool": "quality_diagnosis", "self_test": "PASS" if ok else "FAILED", "checks": checks}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("symptoms", help="measure visible-quality symptoms")
    p.add_argument("--region")
    p = sub.add_parser("edge-budget", help="edge and detail energy against the focus")
    p.add_argument("--focus", action="append", default=[], help="x,y,w,h (repeatable)")
    p.add_argument("--mask", help="focus mask PNG, white inside")
    p.add_argument("--block", type=int, default=32)
    p.add_argument("--overlay")
    for p in sub.choices.values():
        p.add_argument("--image", required=True)
        p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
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
        parser.error("choose symptoms or edge-budget, or --self-test")
    try:
        result = run(args)
        emit_json(result, args.output, args.force, sources=[args.image])
        return 1 if result["status"] == "FAIL" else 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"tool": "quality_diagnosis", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
