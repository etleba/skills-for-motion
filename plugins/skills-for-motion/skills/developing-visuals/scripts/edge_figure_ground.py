#!/usr/bin/env python3
"""Edge maps, lost-and-found boundaries, figure-ground contrast and edge stability through frames.

Subcommands
  map         Find edges in CIE L*, estimate each edge's width from contrast over peak slope, and class it
              hard, soft or diffuse relative to the image size. Writes a colour-coded edge map and reports
              edge density by grid cell and, with --focal, whether the focal region carries the most edge
              structure or a quieter support area is louder.
  lost-found  Walk the outline of a subject (a mask, or one extracted from alpha, background or a luminance
              threshold) and measure the contrast across it. Runs of boundary where the figure dissolves
              into its ground are listed as lost; the rest is found. Also reports polarity (figure lighter
              or darker than ground) and whether the outline is one uniform cut-out line.
  temporal    Edge-only motion test over ordered frames: how many strong edges persist from one frame to
              the next after optional global-motion compensation, and how far edges swim. Intentional
              boil is declared with --expect-boil and judged against that amplitude.

Regions are x,y,w,h in pixels or n:x,y,w,h as fractions. Pixels are read in the coordinates of the file you pass in, whatever working size the tool measures at. Widths and distances are in pixels at the working
size (the longer side is limited by --max-side). Edge maps are diagnostics read beside the image, not a
replacement for looking at it. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.

Usage
  edge_figure_ground.py map IMAGE --focal n:.4,.2,.3,.5 --output edges.png [--grid 4x3] [--report r.json] [--force]
  edge_figure_ground.py lost-found IMAGE [--mask mask.png | --mode background] --output overlay.png [--lost-delta 6]
  edge_figure_ground.py temporal frames/ [--tolerance 1.5] [--compensate] [--expect-boil 1.0] [--focal REGION]
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402

MAX_SIDE = 1400
CLASS_COLOURS = {"hard": (255, 150, 40), "soft": (70, 140, 255), "diffuse": (90, 220, 130)}


# ---------------------------------------------------------------- edge measurement
def edge_field(lstar, sigma=0.7, window=None, min_contrast=6.0):
    """Edge pixels (non-maximum suppressed gradient ridges) with contrast, native width and class values."""
    from scipy import ndimage
    short = min(lstar.shape)
    r = window or max(3, int(round(0.01 * short)) + 2)
    gx = ndimage.gaussian_filter(lstar, sigma, order=(0, 1), mode="reflect")
    gy = ndimage.gaussian_filter(lstar, sigma, order=(1, 0), mode="reflect")
    mag = np.hypot(gx, gy)
    ang = (np.degrees(np.arctan2(gy, gx)) + 180.0) % 180.0
    q = np.zeros(mag.shape, np.int8)
    q[(ang >= 22.5) & (ang < 67.5)] = 1
    q[(ang >= 67.5) & (ang < 112.5)] = 2
    q[(ang >= 112.5) & (ang < 157.5)] = 3
    pad = np.pad(mag, 1, mode="edge")
    h, w = mag.shape
    shifts = {0: ((0, 1), (0, -1)), 1: ((-1, 1), (1, -1)), 2: ((-1, 0), (1, 0)), 3: ((-1, -1), (1, 1))}
    keep = np.zeros(mag.shape, bool)
    for k, ((dy1, dx1), (dy2, dx2)) in shifts.items():
        n1 = pad[1 + dy1:1 + dy1 + h, 1 + dx1:1 + dx1 + w]
        n2 = pad[1 + dy2:1 + dy2 + h, 1 + dx2:1 + dx2 + w]
        keep |= (q == k) & (mag >= n1) & (mag >= n2)
    contrast = ndimage.maximum_filter(lstar, size=2 * r + 1) - ndimage.minimum_filter(lstar, size=2 * r + 1)
    edge = keep & (contrast >= min_contrast) & (mag > 1e-6)
    width_raw = np.where(edge, contrast / np.maximum(mag, 1e-6), 0.0)
    blur_w = 2.5066 * sigma  # equivalent width the derivative filter itself adds to a perfect step
    width = np.sqrt(np.maximum(width_raw ** 2 - blur_w ** 2, 0.0))
    return {"edge": edge, "contrast": contrast, "width": width, "magnitude": mag, "window": r}


def classify_widths(width, short, hard_px=None, soft_px=None):
    hard = hard_px if hard_px is not None else max(1.5, 0.0015 * short)
    soft = soft_px if soft_px is not None else max(4.0, 0.012 * short)
    cls = np.zeros(width.shape, np.int8)
    cls[width > hard] = 1
    cls[width > soft] = 2
    return cls, hard, soft


def grid_density(edge, cols, rows):
    h, w = edge.shape
    out = np.zeros((rows, cols))
    for r in range(rows):
        for c in range(cols):
            sub = edge[r * h // rows:(r + 1) * h // rows, c * w // cols:(c + 1) * w // cols]
            out[r, c] = sub.mean() if sub.size else 0
    return out


def parse_grid(text):
    c, r = text.lower().split("x")
    return int(c), int(r)


# ---------------------------------------------------------------- map
def cmd_map(args):
    lstar, _, image = core.load_lstar(args.image, max_side=args.max_side)
    short = min(lstar.shape)
    ef = edge_field(lstar, min_contrast=args.min_contrast)
    cls, hard, soft = classify_widths(ef["width"], short, args.hard_px, args.soft_px)
    edge = ef["edge"]
    total = int(edge.sum())
    findings = []
    if total == 0:
        findings.append(core.finding("WARN", "no-edges", "no edge reaches the contrast floor", "lower --min-contrast or check the image is not flat"))
    fractions = {name: round(float(((cls == k) & edge).sum() / max(total, 1)), 4) for k, name in enumerate(["hard", "soft", "diffuse"])}
    if total and max(fractions.values()) > 0.9:
        findings.append(core.finding("WARN", "uniform-edge-treatment", f"{max(fractions, key=fractions.get)} edges make up {max(fractions.values()):.0%} of all edges",
                                     "vary edge roles by hierarchy, depth and material; one treatment everywhere reads as a cut-out or a filter"))
    cols, rows = parse_grid(args.grid)
    dens = grid_density(edge, cols, rows)
    outline = fractions["hard"] + fractions["soft"]
    report = {"tool": "edge_figure_ground", "command": "map", "image": str(args.image), "working_size": [lstar.shape[1], lstar.shape[0]],
              "edge_pixel_fraction": round(total / lstar.size, 5), "class_fractions": fractions,
              "hard_share_of_outline_edges": round(fractions["hard"] / outline, 4) if outline > 0 else None,
              "class_meaning": {"hard": "a step within the hard limit", "soft": "a transition up to the soft limit (defocus, blur, painted edge)",
                                "diffuse": "a gradient wider than the soft limit: shading, glow or haze, not an outline"},
              "class_limits_px": {"hard_up_to": round(hard, 2), "soft_up_to": round(soft, 2)}, "median_edge_width_px": round(float(np.median(ef["width"][edge])), 2) if total else None,
              "grid": {"columns": cols, "rows": rows, "edge_density": [[round(float(v), 5) for v in row] for row in dens]}}
    if args.focal and total:
        x0, y0, x1, y1 = core.parse_region(args.focal, (lstar.shape[1], lstar.shape[0]), core.source_size(image))
        inner = np.zeros(edge.shape, bool)
        inner[y0:y1, x0:x1] = True
        d_in, d_out = float(edge[inner].mean()), float(edge[~inner].mean()) if (~inner).any() else 0.0
        report["focal"] = {"region": [x0, y0, x1, y1], "edge_density": round(d_in, 5), "elsewhere_edge_density": round(d_out, 5),
                           "ratio": round(d_in / max(d_out, 1e-9), 3), "hard_fraction_in_focal": round(float(((cls == 0) & edge & inner).sum() / max((edge & inner).sum(), 1)), 3)}
        if d_in < d_out:
            findings.append(core.finding("WARN", "edges-ignore-hierarchy", f"the focal region has {d_in / max(d_out, 1e-9):.2f}x the edge density of the rest",
                                         "quiet support edges (soften, group, lose them) before sharpening the focal area; see detail_density_grid.py for the wider map"))
    if args.output:
        canvas = (np.asarray(image.convert("RGB"), dtype=np.float64) * 0.22).astype(np.uint8)
        for k, name in enumerate(["hard", "soft", "diffuse"]):
            canvas[(cls == k) & edge] = CLASS_COLOURS[name]
        core.save_image(core.array_to_image(canvas), args.output, args.force)
        report["output"] = str(Path(args.output).resolve())
        report["legend"] = {k: "rgb%s" % (v,) for k, v in CLASS_COLOURS.items()}
    report["findings"], report["status"] = findings, core.status_of(findings)
    return report


# ---------------------------------------------------------------- lost-found
def disk_kernel(radius):
    r = int(math.ceil(radius))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return ((xx * xx + yy * yy) <= radius * radius).astype(np.float64)


def load_subject_mask(args, image, size):
    if args.mask:
        from PIL import Image
        m = Image.open(args.mask)
        if m.mode in ("RGBA", "LA") and np.asarray(m.getchannel("A")).min() < 250:
            arr = np.asarray(m.getchannel("A")) > 127
        else:
            arr = np.asarray(m.convert("L")) > 127
            if arr.mean() > 0.5:
                arr = ~arr
        if arr.shape != (size[1], size[0]):
            arr = np.asarray(Image.fromarray(arr.astype(np.uint8) * 255).resize(size, Image.NEAREST)) > 127
        return arr
    bg = tuple(float(v) for v in args.bg.split(",")) if args.bg else None
    mask, _, _ = core.subject_mask(image, args.mode, bg)
    return mask


def cmd_lost_found(args):
    from scipy import ndimage
    lstar, rgb, image = core.load_lstar(args.image, max_side=args.max_side)
    mask = load_subject_mask(args, image, (lstar.shape[1], lstar.shape[0]))
    if not mask.any() or mask.all():
        raise ValueError("no usable subject mask; pass --mask or adjust --mode/--bg")
    lab = core.lab_from_rgb(rgb)
    r = max(2.0, args.band * min(lstar.shape))
    k = disk_kernel(r)
    inside, outside = mask.astype(np.float64), (~mask).astype(np.float64)
    n_in, n_out = ndimage.convolve(inside, k, mode="nearest"), ndimage.convolve(outside, k, mode="nearest")
    boundary = mask & ~ndimage.binary_erosion(mask)
    boundary &= (n_in > 0.5) & (n_out > 0.5)
    if boundary.sum() < 10:
        raise ValueError("the subject outline is too short to measure")
    mean_l = lambda ch, m, n: ndimage.convolve(ch * m, k, mode="nearest") / np.maximum(n, 1e-6)
    dl = mean_l(lstar, inside, n_in) - mean_l(lstar, outside, n_out)
    de = np.sqrt(sum((mean_l(lab[..., i], inside, n_in) - mean_l(lab[..., i], outside, n_out)) ** 2 for i in range(3)))
    lost = boundary & (de < args.lost_delta)
    runs_lab, n_runs = ndimage.label(lost, structure=np.ones((3, 3)))
    runs = []
    for i in range(1, n_runs + 1):
        ys, xs = np.nonzero(runs_lab == i)
        if len(xs) >= args.min_run:
            runs.append({"length_px": int(len(xs)), "bbox": [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)],
                         "mean_delta_E": round(float(de[ys, xs].mean()), 2), "mean_delta_L": round(float(dl[ys, xs].mean()), 2)})
    runs.sort(key=lambda r_: -r_["length_px"])
    nb = int(boundary.sum())
    lost_frac = float(lost.sum() / nb)
    value_lost = float((boundary & (np.abs(dl) < args.lost_delta / 2)).sum() / nb)
    findings = []
    bd_de, bd_dl = de[boundary], dl[boundary]
    cv = float(bd_de.std() / max(bd_de.mean(), 1e-6))
    ef = edge_field(lstar)
    wid = ef["width"][boundary & ef["edge"]]
    wcv = float(wid.std() / max(wid.mean(), 1e-6)) if wid.size > 5 else None
    if lost_frac < 0.02 and cv < 0.3 and (wcv is None or wcv < 0.5):
        findings.append(core.finding("WARN", "uniform-outline", "the whole outline has the same strong contrast and edge width",
                                     "lose or soften the outline where value and context already carry the form; keep it hard where the read depends on it"))
    if lost_frac > 0.6:
        findings.append(core.finding("WARN", "mostly-lost-outline", f"{lost_frac:.0%} of the outline dissolves into its ground",
                                     "restore the structural edges that define the form or add the value difference that supports the loss"))
    if value_lost > 0.25 and lost_frac < 0.1:
        findings.append(core.finding("WARN", "boundary-carried-by-hue", f"{value_lost:.0%} of the outline has almost no value difference",
                                     "the separation depends on hue; check it in greyscale and under colour-vision simulation"))
    report = {"tool": "edge_figure_ground", "command": "lost-found", "image": str(args.image), "boundary_pixels": nb,
              "lost_fraction": round(lost_frac, 4), "value_only_lost_fraction": round(value_lost, 4), "lost_runs": runs[:12], "lost_run_count": len(runs),
              "figure_lighter_fraction": round(float((bd_dl > args.lost_delta / 2).mean()), 4),
              "figure_darker_fraction": round(float((bd_dl < -args.lost_delta / 2).mean()), 4),
              "delta_E_along_outline": {"median": round(float(np.median(bd_de)), 2), "p10": round(float(np.percentile(bd_de, 10)), 2),
                                        "p90": round(float(np.percentile(bd_de, 90)), 2), "variation": round(cv, 3)},
              "edge_width_px_median": round(float(np.median(wid)), 2) if wid.size else None, "edge_width_variation": None if wcv is None else round(wcv, 3),
              "findings": findings, "status": core.status_of(findings),
              "interpretation_boundary": "A lost edge is only a fault when value, motion or context fail to carry recognition. Judge it in the image."}
    if args.output:
        canvas = (np.asarray(image.convert("RGB"), dtype=np.float64) * 0.5).astype(np.uint8)
        canvas[boundary & ~lost] = (80, 220, 120)
        canvas[ndimage.binary_dilation(lost, iterations=1)] = (235, 60, 60)
        core.save_image(core.array_to_image(canvas), args.output, args.force)
        report["output"] = str(Path(args.output).resolve())
        report["legend"] = "green: found outline, red: lost outline"
    return report


# ---------------------------------------------------------------- temporal
def phase_shift(a, b):
    """Integer (dy, dx) that moves b onto a, by phase correlation."""
    fa, fb = np.fft.rfft2(a - a.mean()), np.fft.rfft2(b - b.mean())
    cross = fa * np.conj(fb)
    cross /= np.maximum(np.abs(cross), 1e-12)
    corr = np.fft.irfft2(cross, s=a.shape)
    dy, dx = np.unravel_index(int(np.argmax(corr)), corr.shape)
    if dy > a.shape[0] // 2:
        dy -= a.shape[0]
    if dx > a.shape[1] // 2:
        dx -= a.shape[1]
    return int(dy), int(dx)


def cmd_temporal(args):
    from scipy import ndimage
    paths = core.expand_inputs(args.inputs)
    if len(paths) < 2:
        raise ValueError("temporal needs at least two frames")
    loaded = [core.load_lstar(p, max_side=args.max_side) for p in paths]
    frames = [l[0] for l in loaded]
    if any(f.shape != frames[0].shape for f in frames):
        raise ValueError("all frames must have the same size")
    edges = [edge_field(f, min_contrast=args.min_contrast)["edge"] for f in frames]
    focal = None
    if args.focal:
        x0, y0, x1, y1 = core.parse_region(args.focal, (frames[0].shape[1], frames[0].shape[0]), core.source_size(loaded[0][2]))
        focal = np.zeros(edges[0].shape, bool)
        focal[y0:y1, x0:x1] = True
    rows, findings = [], []
    for i in range(len(frames) - 1):
        a, b = edges[i], edges[i + 1]
        shift = (0, 0)
        if args.compensate:
            shift = phase_shift(frames[i], frames[i + 1])
            b = np.roll(b, shift, axis=(0, 1))
        dist_b = ndimage.distance_transform_edt(~b)
        dist_a = ndimage.distance_transform_edt(~a)
        fwd = float((dist_b[a] <= args.tolerance).mean()) if a.any() else 1.0
        bwd = float((dist_a[b] <= args.tolerance).mean()) if b.any() else 1.0
        row = {"from": i, "to": i + 1, "edge_pixels": int(a.sum()), "persistence_forward": round(fwd, 4), "persistence_backward": round(bwd, 4),
               "persistence": round((fwd + bwd) / 2, 4), "median_displacement_px": round(float(np.median(dist_b[a])), 3) if a.any() else 0.0,
               "global_shift_px": [shift[1], shift[0]] if args.compensate else None}
        if focal is not None and (a & focal).any() and (a & ~focal).any():
            row["focal_displacement_px"] = round(float(np.median(dist_b[a & focal])), 3)
            row["background_displacement_px"] = round(float(np.median(dist_b[a & ~focal])), 3)
        rows.append(row)
        if row["persistence"] < args.min_persistence:
            findings.append(core.finding("WARN", "edges-pop", f"frames {i}->{i + 1}: only {row['persistence']:.0%} of strong edges persist within {args.tolerance}px",
                                         "anchor marks to reference space, rig or tracked features, or add hysteresis; check the move is not a cut"))
    disp = [r["median_displacement_px"] for r in rows]
    limit = args.expect_boil * 1.5 if args.expect_boil else args.tolerance
    if disp and float(np.median(disp)) > limit:
        findings.append(core.finding("WARN", "edges-swim", f"edges drift a median {float(np.median(disp)):.2f}px between frames against a limit of {limit:.2f}px",
                                     "stabilise the mapping (screen-space versus object-space anchors) or declare the boil amplitude with --expect-boil"))
    if focal is not None:
        fb = [(r.get("focal_displacement_px"), r.get("background_displacement_px")) for r in rows if "focal_displacement_px" in r]
        if fb and float(np.median([b for f, b in fb])) > float(np.median([f for f, b in fb])) * 1.1 and args.expect_boil:
            findings.append(core.finding("WARN", "background-boils-harder", "background edges move more than the focal edges",
                                         "keep background boil subtler than focal acting lines unless the story asks for the reverse"))
    report = {"tool": "edge_figure_ground", "command": "temporal", "frames": len(frames), "tolerance_px": args.tolerance,
              "compensated": bool(args.compensate), "pairs": rows,
              "summary": {"mean_persistence": round(float(np.mean([r["persistence"] for r in rows])), 4),
                          "min_persistence": round(float(np.min([r["persistence"] for r in rows])), 4),
                          "median_displacement_px": round(float(np.median(disp)), 3)},
              "findings": findings, "status": core.status_of(findings),
              "interpretation_boundary": "Persistence measures strong-edge stability only. Judge the moving edges at playback speed."}
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image, ImageDraw
    from scipy import ndimage
    checks = 0
    # analytic: a Gaussian-blurred step has equivalent width sigma * sqrt(2 pi)
    x = np.arange(400)
    for sigma, expect in ((0.01, 0.0), (3.0, 3.0 * math.sqrt(2 * math.pi)), (6.0, 6.0 * math.sqrt(2 * math.pi))):
        step = np.tile((x > 200).astype(np.float64) * 60 + 20, (80, 1))
        step = ndimage.gaussian_filter(step, sigma) if sigma > 0.5 else step
        ef = edge_field(step, window=24)
        w = float(np.median(ef["width"][ef["edge"]]))
        # an unblurred step is sampled on a pixel grid, so it reads about 1.3 px wide, inside the hard limit
        assert abs(w - expect) < max(1.5, 0.2 * expect), (sigma, w, expect)
    checks += 3
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # a dark disc on a grey ground whose right half fades up to the ground tone, so the outline is lost there
        base = np.full((220, 300, 3), 150.0)
        yy, xx = np.mgrid[0:220, 0:300]
        disc = ((xx - 150) / 60.0) ** 2 + ((yy - 110) / 60.0) ** 2 <= 1
        tone = np.where(xx < 150, 90.0, 90.0 + (np.clip((xx - 150) / 60.0, 0, 1) * 56.0))
        base[disc] = tone[disc][:, None]
        Image.fromarray(base.astype(np.uint8)).save(td / "fade.png")
        ns = argparse.Namespace(image=str(td / "fade.png"), mask=None, mode="auto", bg=None, band=0.02, lost_delta=6.0, min_run=6,
                                output=str(td / "ov.png"), report=None, force=False, max_side=MAX_SIDE)
        mask_img = Image.fromarray((disc * 255).astype(np.uint8))
        mask_img.save(td / "mask.png")
        ns.mask = str(td / "mask.png")
        rep = cmd_lost_found(ns)
        assert 0.15 < rep["lost_fraction"] < 0.6, rep["lost_fraction"]
        assert rep["lost_runs"] and (td / "ov.png").exists()
        checks += 2
        mp = argparse.Namespace(image=str(td / "fade.png"), focal="90,50,120,120", output=str(td / "map.png"), grid="3x3", min_contrast=6.0,
                                hard_px=None, soft_px=None, report=None, force=False, max_side=MAX_SIDE)
        rep = cmd_map(mp)
        assert rep["edge_pixel_fraction"] > 0 and (td / "map.png").exists()
        checks += 1
        # temporal: a disc translated one pixel a frame persists once compensated; random jumps do not
        rng = np.random.default_rng(1)
        for i in range(4):
            im = Image.new("L", (160, 120), 40)
            ImageDraw.Draw(im).ellipse((40 + i, 30, 100 + i, 90), fill=200)
            im.save(td / f"s{i}.png")
            im2 = Image.new("L", (160, 120), 40)
            jx, jy = int(rng.integers(-9, 10)), int(rng.integers(-9, 10))
            ImageDraw.Draw(im2).ellipse((50 + jx, 40 + jy, 110 + jx, 100 + jy), fill=200)
            im2.save(td / f"j{i}.png")
        tp = argparse.Namespace(inputs=[str(td / f"s{i}.png") for i in range(4)], tolerance=1.5, compensate=True, expect_boil=None, focal=None,
                                min_persistence=0.6, min_contrast=6.0, report=None, force=False, max_side=MAX_SIDE)
        rep = cmd_temporal(tp)
        assert rep["summary"]["min_persistence"] > 0.9 and rep["status"] == "PASS", rep["summary"]
        tp2 = argparse.Namespace(**{**vars(tp), "inputs": [str(td / f"j{i}.png") for i in range(4)], "compensate": False})
        rep2 = cmd_temporal(tp2)
        assert rep2["summary"]["min_persistence"] < 0.6 and rep2["status"] == "WARN", rep2["summary"]
        checks += 2
        try:
            cmd_map(mp)
            raise AssertionError("existing output was overwritten")
        except FileExistsError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--max-side", type=int, default=MAX_SIDE)
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")

    m = sub.add_parser("map", help="classified edge map")
    m.add_argument("image")
    m.add_argument("--focal")
    m.add_argument("--grid", default="4x3")
    m.add_argument("--min-contrast", type=float, default=6.0, help="smallest local L* range that counts as an edge")
    m.add_argument("--hard-px", type=float, help="widest hard edge in pixels (default: 0.15%% of the short side, at least 1.5)")
    m.add_argument("--soft-px", type=float, help="widest soft edge in pixels (default: 1.2%% of the short side, at least 4)")
    m.add_argument("--output", help="write the colour-coded edge map here (PNG)")
    common(m)
    lf = sub.add_parser("lost-found", help="contrast along a subject outline")
    lf.add_argument("image")
    lf.add_argument("--mask", help="subject mask (white subject on black, or alpha)")
    lf.add_argument("--mode", default="auto", choices=["auto", "alpha", "background"], help="how to extract the subject when no mask is given")
    lf.add_argument("--bg", help="background R,G,B for --mode background")
    lf.add_argument("--band", type=float, default=0.012, help="sampling radius either side of the outline, as a fraction of the short side")
    lf.add_argument("--lost-delta", type=float, default=6.0, help="CIE76 colour difference below which the outline counts as lost")
    lf.add_argument("--min-run", type=int, default=8, help="shortest lost run in pixels to list")
    lf.add_argument("--output", help="write the lost/found overlay here (PNG)")
    common(lf)
    t = sub.add_parser("temporal", help="edge persistence through frames")
    t.add_argument("inputs", nargs="+")
    t.add_argument("--tolerance", type=float, default=1.5, help="pixels within which an edge counts as persisting")
    t.add_argument("--compensate", action="store_true", help="remove the global shift between frames before comparing")
    t.add_argument("--expect-boil", type=float, help="declared boil amplitude in pixels")
    t.add_argument("--focal")
    t.add_argument("--min-persistence", type=float, default=0.6)
    t.add_argument("--min-contrast", type=float, default=6.0)
    common(t)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose map, lost-found or temporal (or --self-test)")
    try:
        report = {"map": cmd_map, "lost-found": cmd_lost_found, "temporal": cmd_temporal}[args.command](args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
