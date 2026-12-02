#!/usr/bin/env python3
"""Pull mattes from pictures, recover fractional coverage in uncertain edges, refine mattes against the picture,
and remove backing-colour spill, on single frames or whole sequences with fixed settings.

Subcommands:
  key       a first matte from brightness, chroma distance, a colour-difference (screen) measure or a clean
            background plate, each with a soft ramp between an inner and an outer tolerance; optional region,
            garbage (forced out) and core (forced in) mattes. Reports how much of the matte is soft.
  trimap    definite foreground, definite background and an uncertain band from a matte: thresholds, then
            erosion of each certain region by its own radius.
  matte     closed-form matting (Levin, Lischinski and Weiss 2008): solves the matting Laplacian over 3x3
            windows inside the uncertain band with the trimap as a soft constraint, so hair, fabric and blur
            get fractional alpha. Optional foreground colour estimate F = (I - (1 - a) B) / a with B extended
            from the known background, written as straight RGBA, and the reconstruction error it implies.
  refine    edge-aware refinement of a rough matte with a colour-guided filter (He, Sun and Tang 2013).
  despill   limit the screen channel of a keyed foreground to the average, max or min of the other two in
            linear light, put the removed light back as neutral or as the new background's colour, protect
            real screen-coloured areas, and report what changed on solid areas versus soft edges.
  chatter   temporal stability of a matte sequence: per-frame coverage, and the mean frame-to-frame change
            on the soft edge band against the interior, which separates edge chatter from real motion.

Usage:
  matte_extract.py key --input plate.png --out alpha.png --method luma|chroma|difference|clean-plate
      [--key-colour "#00b140"] [--inner 0.05 --outer 0.25] [--screen green|blue] [--clean bg.png]
      [--region x,y,w,h] [--garbage g.png] [--core c.png] [--invert] [--cutout cut.png]
  matte_extract.py trimap --matte alpha.png --out trimap.png [--low 0.05 --high 0.95] [--fg-erode 3 --bg-erode 6]
  matte_extract.py matte --input plate.png --trimap trimap.png --out alpha.png [--lambda 100] [--eps 1e-7]
      [--scale 1.0] [--max-pixels 400000] [--foreground fg.png] [--cutout cut.png]
  matte_extract.py refine --input plate.png --matte rough.png --out alpha.png [--radius 8] [--eps 1e-4]
  matte_extract.py despill --input fg.png --out clean.png [--screen green|blue] [--method average|max|min]
      [--strength 1] [--replace luminance|none|#hex] [--protect m.png] [--sheet sheet.png]
  matte_extract.py chatter --frames dir/ [--pattern "*.png"] [--channel alpha|luma]
  Sequence mode for key, refine and despill: --frames dir/ --out-dir out/ (same settings on every frame).
  matte_extract.py --self-test
Mattes are written as 16-bit grey PNG unless the name ends in .npy. Code values are read as sRGB unless
--encoding linear (or .npy/.hdr input). Requires numpy, Pillow and scipy (scipy.sparse for matte).
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import (emit_json, finding, finite, list_frames, overall, parse_floats, parse_hex,  # noqa: E402
                      read_image, write_image)

TOOL = "matte_extract"


def encoding_for(path, requested):
    if requested != "auto":
        return requested
    return "linear" if Path(path).suffix.lower() in (".npy", ".hdr") else "srgb"


def load_rgb(path, encoding):
    array, info = read_image(path)
    colour, alpha = cc.split_alpha(array)
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, -1)
    enc = encoding_for(path, encoding)
    return cc.to_linear(colour, enc), alpha, dict(info, path=str(path), encoding=enc)


def load_plane(path):
    array, _ = read_image(path)
    return cc.mask_from(array, "auto")


def save_matte(path, alpha, force, sources):
    write_image(path, np.clip(alpha, 0, 1)[..., None], bits=16, force=force, sources=sources)


def ramp(value, inner, outer):
    """0 at or below inner, 1 at or above outer, smoothstep between (a soft tolerance, not a hard cut)."""
    if outer <= inner:
        raise ValueError("outer tolerance must exceed inner tolerance")
    t = np.clip((value - inner) / (outer - inner), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- key
def rgb_to_ycbcr(rgb_codes):
    y = rgb_codes @ np.array([0.2126, 0.7152, 0.0722])
    cb = (rgb_codes[..., 2] - y) / 1.8556
    cr = (rgb_codes[..., 0] - y) / 1.5748
    return y, cb, cr


def key_alpha(lin, args):
    inner, outer = finite(args.inner, "inner", 0), finite(args.outer, "outer", 0)
    method = args.method
    detail = {"method": method, "inner": inner, "outer": outer}
    if method == "luma":
        # Brightness in perceptual code values, so tolerances read like a levels control.
        value = cc.srgb_encode(np.clip(cc.luminance(lin), 0, None))
        alpha = ramp(value, inner, outer)
    elif method == "chroma":
        key_rgb, _ = parse_hex(args.key_colour)
        _, kb, kr = rgb_to_ycbcr(np.asarray(key_rgb))
        _, cb, cr = rgb_to_ycbcr(cc.srgb_encode(np.clip(lin, 0, None)))
        distance = np.hypot(cb - kb, cr - kr)
        alpha = ramp(distance, inner, outer)
        detail["key_colour"] = args.key_colour
    elif method == "difference":
        # Colour-difference measure: how far the screen channel exceeds the larger of the other two, relative
        # to the same measure on the backing colour. 1 - that ratio is coverage.
        s = 1 if args.screen == "green" else 2
        others = [i for i in range(3) if i != s]
        screen = lin[..., s] - np.max(lin[..., others], axis=-1)
        if args.key_colour:
            key_rgb, _ = parse_hex(args.key_colour)
            backing = cc.srgb_decode(np.asarray(key_rgb))
            reference = float(backing[s] - backing[others].max())
        else:
            reference = float(np.percentile(screen, 99))
        if reference <= 1e-6:
            raise ValueError("the backing colour has no screen excess; check --screen and --key-colour")
        coverage = 1 - np.clip(screen / reference, 0, 1)
        alpha = ramp(coverage, inner, max(outer, inner + 1e-6)) if (inner, outer) != (0.0, 1.0) else coverage
        detail.update({"screen": args.screen, "backing_excess": round(reference, 5)})
    elif method == "clean-plate":
        if not args.clean:
            raise ValueError("--method clean-plate needs --clean (the plate without the subject)")
        clean, _, _ = load_rgb(args.clean, args.encoding)
        if clean.shape != lin.shape:
            raise ValueError("--clean must match the input size")
        distance = np.linalg.norm(cc.srgb_encode(np.clip(lin, 0, None)) - cc.srgb_encode(np.clip(clean, 0, None)), axis=-1)
        alpha = ramp(distance, inner, outer)
        detail["clean"] = str(args.clean)
    else:
        raise ValueError("method must be luma, chroma, difference or clean-plate")
    if args.invert:
        alpha = 1 - alpha
    if args.region:
        x, y, w, h = [int(v) for v in parse_floats(args.region, "region", 4)]
        keep = np.zeros(alpha.shape, bool)
        keep[max(0, y):y + h, max(0, x):x + w] = True
        alpha = np.where(keep, alpha, 0.0)
    if args.garbage:
        alpha = alpha * (1 - np.clip(load_plane(args.garbage), 0, 1))
    if args.core:
        alpha = np.maximum(alpha, np.clip(load_plane(args.core), 0, 1))
    return alpha, detail


def matte_stats(alpha):
    soft = (alpha > 0.02) & (alpha < 0.98)
    return {"coverage_mean": round(float(alpha.mean()), 5), "soft_fraction": round(float(soft.mean()), 5),
            "solid_fraction": round(float((alpha >= 0.98).mean()), 5)}


def cmd_key(args, lin=None, info=None, out=None):
    if lin is None:
        lin, _, info = load_rgb(args.input, args.encoding)
    alpha, detail = key_alpha(lin, args)
    out = out or args.out
    save_matte(out, alpha, args.force, [args.input])
    if args.cutout:
        cut = np.concatenate([cc.from_linear(lin, info["encoding"]), alpha[..., None]], -1)
        write_image(args.cutout, cut, bits=16, force=args.force, sources=[args.input])
    findings = []
    stats = matte_stats(alpha)
    if stats["soft_fraction"] > 0.25:
        findings.append(finding("WARN", "mostly-soft", "over a quarter of the frame is partially covered: the tolerances "
                                "are too wide or the backing is uneven; tighten them or build a trimap and matte",
                                soft_fraction=stats["soft_fraction"]))
    return {"tool": TOOL, "operation": "key", "input": info, "output": str(out), **detail, "matte": stats,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- trimap
def disc(radius):
    yy, xx = np.mgrid[-radius:radius + 1, -radius:radius + 1]
    return (xx * xx + yy * yy) <= radius * radius


def make_trimap(alpha, low, high, fg_erode, bg_erode):
    from scipy.ndimage import binary_erosion
    fg = alpha >= high
    bg = alpha <= low
    if fg_erode > 0:
        fg = binary_erosion(fg, structure=disc(fg_erode), border_value=1)
    if bg_erode > 0:
        bg = binary_erosion(bg, structure=disc(bg_erode), border_value=1)
    tri = np.full(alpha.shape, 0.5)
    tri[fg] = 1.0
    tri[bg] = 0.0
    return tri


def cmd_trimap(args):
    alpha = load_plane(args.matte)
    low, high = finite(args.low, "low", 0, 1), finite(args.high, "high", 0, 1)
    if low >= high:
        raise ValueError("--low must be below --high")
    tri = make_trimap(alpha, low, high, int(args.fg_erode), int(args.bg_erode))
    write_image(args.out, tri[..., None], bits=8, force=args.force, sources=[args.matte])
    unknown = float(np.mean(tri == 0.5))
    findings = []
    if unknown > 0.4:
        findings.append(finding("WARN", "wide-band", "the uncertain band covers over 40% of the frame; matting is slow "
                                "and loosely constrained there. Reduce the erosion or improve the first matte.",
                                unknown_fraction=round(unknown, 4)))
    if not (tri == 1).any() or not (tri == 0).any():
        findings.append(finding("FAIL", "one-sided", "the trimap needs both definite foreground and definite background"))
    return {"tool": TOOL, "operation": "trimap", "matte": str(args.matte), "output": str(args.out),
            "foreground_fraction": round(float(np.mean(tri == 1)), 5), "background_fraction": round(float(np.mean(tri == 0)), 5),
            "unknown_fraction": round(unknown, 5), "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- closed-form matting
def matting_laplacian(image, solve_mask, eps=1e-7, radius=1, chunk=40000):
    """Sparse matting Laplacian L = D - W over all (2r+1)^2 windows that touch `solve_mask`.
    W_ij sums, over windows containing i and j, (1 + (I_i - mu)^T (Sigma + eps/n U)^-1 (I_j - mu)) / n."""
    import scipy.sparse as sp
    from numpy.lib.stride_tricks import sliding_window_view
    from scipy.ndimage import binary_dilation
    h, w, _ = image.shape
    size = 2 * radius + 1
    n = size * size
    index = np.arange(h * w).reshape(h, w)
    windows = sliding_window_view(index, (size, size)).reshape(-1, n)
    touch = binary_dilation(solve_mask, structure=np.ones((size, size), bool))[radius:h - radius, radius:w - radius]
    windows = windows[touch.reshape(-1)]
    flat = image.reshape(-1, 3)
    W = sp.csr_matrix((h * w, h * w))
    for start in range(0, len(windows), chunk):
        idx = windows[start:start + chunk]
        I = flat[idx]
        mu = I.mean(axis=1, keepdims=True)
        centred = I - mu
        cov = np.einsum("kni,knj->kij", centred, centred) / n + (eps / n) * np.eye(3)
        values = (1 + np.einsum("kni,kij,kmj->knm", centred, np.linalg.inv(cov), centred)) / n
        rows = np.repeat(idx, n, axis=1).reshape(-1)
        cols = np.tile(idx, (1, n)).reshape(-1)
        W = W + sp.csr_matrix((values.reshape(-1), (rows, cols)), shape=(h * w, h * w))
    degree = np.asarray(W.sum(axis=1)).reshape(-1)
    return sp.diags(degree) - W, len(windows)


def closed_form_alpha(image, trimap, lam=100.0, eps=1e-7):
    """Solve (L + lam D) a = lam D t on the bounding box of the uncertain band, where D marks known pixels."""
    import scipy.sparse as sp
    from scipy.sparse.linalg import spsolve
    known = (trimap <= 0.01) | (trimap >= 0.99)
    unknown = ~known
    alpha = np.where(trimap >= 0.99, 1.0, 0.0)
    if not unknown.any():
        return alpha, {"solved_pixels": 0, "windows": 0}
    ys, xs = np.nonzero(unknown)
    y0, y1 = max(0, ys.min() - 2), min(trimap.shape[0], ys.max() + 3)
    x0, x1 = max(0, xs.min() - 2), min(trimap.shape[1], xs.max() + 3)
    crop_i, crop_t = image[y0:y1, x0:x1], trimap[y0:y1, x0:x1]
    crop_known = known[y0:y1, x0:x1]
    L, windows = matting_laplacian(crop_i, ~crop_known, eps)
    d = crop_known.reshape(-1).astype(np.float64)
    target = np.where(crop_t >= 0.99, 1.0, 0.0).reshape(-1)
    A = (L + lam * sp.diags(d)).tocsc()
    solution = spsolve(A, lam * d * target)
    alpha[y0:y1, x0:x1] = np.clip(solution.reshape(crop_t.shape), 0, 1)
    return alpha, {"solved_pixels": int(crop_t.size), "windows": int(windows), "box": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]}


def estimate_foreground(lin, alpha, low=0.02, reliable=0.1):
    """B from the known background extended into the band; F = (I - (1 - a) B) / a where a is reliable,
    extended outward elsewhere. Returns straight F, B and the per-pixel reconstruction error."""
    background = cc.push_pull(lin, (alpha <= low).astype(np.float64)) if (alpha <= low).any() else np.zeros_like(lin)
    safe = np.maximum(alpha, 1e-6)[..., None]
    f = (lin - (1 - alpha[..., None]) * background) / safe
    good = alpha > reliable
    f = np.where(good[..., None], np.maximum(f, 0.0), 0.0)
    f = cc.push_pull(f, good.astype(np.float64)) if good.any() else f
    f[good] = np.maximum((lin[good] - (1 - alpha[good][:, None]) * background[good]) / alpha[good][:, None], 0)
    recon = alpha[..., None] * f + (1 - alpha[..., None]) * background
    return f, background, np.abs(recon - lin).max(axis=-1)


def cmd_matte(args):
    lin, _, info = load_rgb(args.input, args.encoding)
    trimap = load_plane(args.trimap)
    if trimap.shape != lin.shape[:2]:
        raise ValueError("--trimap must match the input size")
    scale = finite(args.scale, "scale", 0.05, 1)
    guide = np.clip(cc.srgb_encode(np.clip(lin, 0, None)), 0, 1)     # matting works on perceptual code values
    work_i, work_t = guide, trimap
    if scale < 1:
        size = (max(8, round(lin.shape[1] * scale)), max(8, round(lin.shape[0] * scale)))
        work_i = cc.resize(guide, size, "box")
        work_t = cc.resize(trimap, size, "nearest")
    unknown = (work_t > 0.01) & (work_t < 0.99)
    ys, xs = np.nonzero(unknown)
    if len(ys):
        box_pixels = (ys.max() - ys.min() + 5) * (xs.max() - xs.min() + 5)
        if box_pixels > int(args.max_pixels):
            raise ValueError(f"the uncertain band's bounding box holds {box_pixels} pixels, over --max-pixels "
                             f"{args.max_pixels}; pass --scale (for example {max(0.1, round((args.max_pixels / box_pixels) ** 0.5, 2))}) "
                             "or matte the shot in tiles")
    alpha, solve = closed_form_alpha(work_i, work_t, finite(args.lam, "lambda", 1e-3), finite(args.eps, "eps", 1e-12, 1))
    if scale < 1:
        alpha = cc.resize(alpha, (lin.shape[1], lin.shape[0]), "bilinear")
        alpha = np.clip(cc.guided_colour(guide, alpha, max(2, int(round(2 / scale))), 1e-5), 0, 1)
        alpha = np.where(trimap >= 0.99, 1.0, np.where(trimap <= 0.01, 0.0, alpha))
    save_matte(args.out, alpha, args.force, [args.input, args.trimap])
    report = {"tool": TOOL, "operation": "matte", "input": info, "trimap": str(args.trimap), "output": str(args.out),
              "lambda": args.lam, "eps": args.eps, "scale": scale, "solve": solve, "matte": matte_stats(alpha)}
    findings = []
    band = (trimap > 0.01) & (trimap < 0.99)
    if args.foreground or args.cutout:
        f, _, error = estimate_foreground(lin, alpha)
        report["foreground_reconstruction_error_mean"] = round(float(error[band].mean()), 5) if band.any() else 0.0
        if args.foreground:
            write_image(args.foreground, np.concatenate([cc.from_linear(f, info["encoding"]), alpha[..., None]], -1),
                        bits=16, force=args.force, sources=[args.input])
            report["foreground"] = str(args.foreground)
        if args.cutout:
            write_image(args.cutout, np.concatenate([cc.from_linear(lin, info["encoding"]), alpha[..., None]], -1),
                        bits=16, force=args.force, sources=[args.input])
            report["cutout"] = str(args.cutout)
            findings.append(finding("WARN", "cutout-keeps-backing", "the cutout keeps the picture's own colour, which "
                                    "still carries backing colour at soft edges; use --foreground for compositing"))
    if band.any():
        settled = float(np.mean((alpha[band] < 0.02) | (alpha[band] > 0.98)))
        report["band_resolved_to_solid"] = round(settled, 4)
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- refine
def cmd_refine(args, lin=None, info=None, rough=None, out=None):
    if lin is None:
        lin, _, info = load_rgb(args.input, args.encoding)
    rough = load_plane(args.matte) if rough is None else rough
    if rough.shape != lin.shape[:2]:
        raise ValueError("--matte must match the input size")
    guide = np.clip(cc.srgb_encode(np.clip(lin, 0, None)), 0, 1)
    alpha = np.clip(cc.guided_colour(guide, rough, int(args.radius), finite(args.eps, "eps", 1e-9, 1)), 0, 1)
    out = out or args.out
    save_matte(out, alpha, args.force, [getattr(args, "input", None), getattr(args, "matte", None)])
    return {"tool": TOOL, "operation": "refine", "input": info, "output": str(out), "radius": int(args.radius),
            "eps": args.eps, "matte_before": matte_stats(rough), "matte_after": matte_stats(alpha),
            "mean_change": round(float(np.abs(alpha - rough).mean()), 5), "status": "PASS"}


# ---------------------------------------------------------------- despill
def despill_linear(lin, screen_name, method, strength, replace, protect=None):
    screen = 1 if screen_name == "green" else 2
    others = lin[..., [i for i in range(3) if i != screen]]
    limit = {"average": others.mean(axis=-1), "max": others.max(axis=-1), "min": others.min(axis=-1)}[method]
    spill = np.maximum(lin[..., screen] - limit, 0) * strength
    if protect is not None:
        spill = spill * (1 - np.clip(protect, 0, 1))
    out = lin.copy()
    out[..., screen] -= spill
    lost = spill * cc.LUMA_709[screen]
    if replace == "luminance":
        out += lost[..., None]
    elif replace != "none":
        colour = cc.srgb_decode(np.asarray(parse_hex(replace)[0]))
        out += (lost / max(float(colour @ cc.LUMA_709), 1e-6))[..., None] * colour
    return out, spill


def cmd_despill(args, lin=None, alpha=None, info=None, out=None):
    if lin is None:
        lin, alpha, info = load_rgb(args.input, args.encoding)
    protect = load_plane(args.protect) if args.protect else None
    if protect is not None and protect.shape != lin.shape[:2]:
        raise ValueError("--protect must match the input size")
    result, spill = despill_linear(lin, args.screen, args.method, finite(args.strength, "strength", 0, 1),
                                   args.replace, protect)
    out = out or args.out
    coded = cc.from_linear(result, info["encoding"])
    write_image(out, cc.join_alpha(coded, alpha), bits=16, force=args.force, sources=[getattr(args, "input", None)])
    changed = spill > 1e-3
    report = {"tool": TOOL, "operation": "despill", "input": info, "output": str(out), "screen": args.screen,
              "method": args.method, "replace": args.replace,
              "changed_fraction": round(float(changed.mean()), 5),
              "mean_spill_removed": round(float(spill[changed].mean()), 5) if changed.any() else 0.0}
    findings = []
    if alpha is not None:
        solid, edge = alpha > 0.98, (alpha > 0.02) & (alpha <= 0.98)
        report["changed_in_solid_foreground"] = round(float(changed[solid].mean()), 5) if solid.any() else 0.0
        report["changed_on_soft_edges"] = round(float(changed[edge].mean()), 5) if edge.any() else 0.0
        if solid.any() and report["changed_in_solid_foreground"] > 0.2 and protect is None:
            findings.append(finding("WARN", "solid-areas-changed", "despill changed over a fifth of the solid foreground: "
                                    "real screen-coloured surfaces may be losing their colour; protect them with --protect "
                                    "or use --method max", fraction=report["changed_in_solid_foreground"]))
    if getattr(args, "sheet", None) and alpha is not None:
        panels = []
        for text in ("#000000", "#ffffff", "#808080"):
            bg = cc.srgb_decode(np.asarray(parse_hex(text)[0]))
            for picture in (lin, result):
                panels.append(cc.srgb_encode(picture * alpha[..., None] + bg * (1 - alpha[..., None])))
        write_image(args.sheet, np.clip(cc.hstack_sheet(panels), 0, 1), force=args.force, sources=[args.input])
        report["sheet"] = str(args.sheet)
        report["sheet_layout"] = "before/after pairs over black, white, grey"
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- temporal edge stability
def chatter(mattes):
    rows, edge_changes, inner_changes = [], [], []
    for i, a in enumerate(mattes):
        row = {"frame": i, "coverage": round(float(a.mean()), 5)}
        if i:
            prev = mattes[i - 1]
            band = ((a > 0.02) & (a < 0.98)) | ((prev > 0.02) & (prev < 0.98))
            inner = ~band
            d = np.abs(a - prev)
            e = float(d[band].mean()) if band.any() else 0.0
            n = float(d[inner].mean()) if inner.any() else 0.0
            row.update({"edge_band_change": round(e, 5), "interior_change": round(n, 5),
                        "coverage_change": round(float(a.mean() - prev.mean()), 5)})
            edge_changes.append(e)
            inner_changes.append(n)
        rows.append(row)
    findings = []
    if edge_changes:
        median = float(np.median(edge_changes))
        spikes = [i + 1 for i, e in enumerate(edge_changes) if median > 0 and e > 3 * median and e > 0.01]
        if spikes:
            findings.append(finding("WARN", "edge-spikes", "the soft edge changes far more on these frame steps than its "
                                    "median: look for a key or matte that jumps", frames=spikes[:50]))
        ratio = float(np.mean(edge_changes)) / max(float(np.mean(inner_changes)), 1e-6)
        if np.mean(edge_changes) > 0.02 and ratio > 5:
            findings.append(finding("WARN", "edge-chatter", "the soft edge changes much more than the interior from frame "
                                    "to frame: chatter rather than movement. Refine with temporal consistency, widen the "
                                    "core matte or hold the edge settings fixed", edge_to_interior=round(ratio, 2)))
    return rows, findings


def cmd_chatter(args):
    paths = list_frames(args.frames, args.pattern)
    mattes = []
    for p in paths:
        array, _ = read_image(p)
        mattes.append(cc.mask_from(array, args.channel))
    if len({m.shape for m in mattes}) != 1:
        raise ValueError("all mattes must be the same size")
    rows, findings = chatter(mattes)
    return {"tool": TOOL, "operation": "chatter", "frames": len(paths), "per_frame": rows,
            "findings": findings, "status": overall(findings)}


def run_sequence(args):
    paths = list_frames(args.frames, args.pattern)
    out_dir = Path(args.out_dir)
    reports, mattes = [], []
    for p in paths:
        target = out_dir / (p.stem + ".png")
        if args.command == "key":
            args.input = p
            r = cmd_key(args, out=target)
            mattes.append(load_plane(target))
        elif args.command == "refine":
            args.input = p
            rough = load_plane(Path(args.matte_dir) / p.name)
            r = cmd_refine(args, rough=rough, out=target)
            mattes.append(load_plane(target))
        else:
            args.input = p
            r = cmd_despill(args, out=target)
        reports.append({"frame": p.name, "status": r["status"], "findings": r.get("findings", [])})
    findings = [f for r in reports for f in r["findings"]]
    summary = {"tool": TOOL, "operation": args.command + " (sequence)", "frames": len(paths), "out_dir": str(out_dir),
               "per_frame": reports}
    if mattes:
        rows, chat = chatter(mattes)
        summary["chatter"] = rows
        findings += chat
    summary.update(findings=findings, status=overall(findings))
    return summary


# ---------------------------------------------------------------- self-test
def _synthetic(size=72, seed=5):
    """A warm textured subject with fine strands over a textured green backing, with its true coverage."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    r = np.hypot(xx - size / 2, yy - size / 2)
    alpha = np.clip((size * 0.28 - r) / 3.0, 0, 1)
    for angle in np.linspace(0, 2 * np.pi, 9, endpoint=False):      # thin semi-transparent strands
        d = np.abs((xx - size / 2) * np.sin(angle) - (yy - size / 2) * np.cos(angle))
        along = (xx - size / 2) * np.cos(angle) + (yy - size / 2) * np.sin(angle)
        strand = np.clip(1 - d / 0.9, 0, 1) * ((along > size * 0.25) & (along < size * 0.42)) * 0.7
        alpha = np.maximum(alpha, strand)
    smooth = lambda s: cc.gaussian(rng.random((size, size, 3)), s)  # noqa: E731
    fg = np.clip(np.array([0.75, 0.45, 0.30]) + (smooth(3) - 0.5) * 0.6, 0, 1)
    bg = np.clip(np.array([0.15, 0.70, 0.25]) + (smooth(4) - 0.5) * 0.4, 0, 1)
    image = alpha[..., None] * fg + (1 - alpha[..., None]) * bg
    return image, alpha, fg, bg


def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    ns = argparse.Namespace
    image, truth, fg, bg = _synthetic()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        write_image(tmp / "plate.png", image, bits=16)
        # The backing is textured, so the raw screen measure leaves 0..0.3 coverage on it; the soft tolerance
        # ramp from 0.2 to 0.8 is what clears an uneven backing without hardening the edge.
        base = dict(encoding="auto", inner=0.2, outer=0.8, screen="green", key_colour=None, clean=None, region=None,
                    garbage=None, core=None, invert=False, cutout=None, force=False)
        k = cmd_key(ns(input=tmp / "plate.png", out=tmp / "key.png", method="difference", **base))
        key, _ = read_image(tmp / "key.png")
        key = key[..., 0]
        solid = truth > 0.99
        empty = truth < 0.01
        assert key[solid].mean() > 0.95 and key[empty].mean() < 0.1, (key[solid].mean(), key[empty].mean())
        results["key_difference"] = "PASS"
        t = cmd_trimap(ns(matte=tmp / "key.png", out=tmp / "tri.png", low=0.05, high=0.95, fg_erode=2, bg_erode=3,
                          force=False))
        assert t["status"] != "FAIL" and 0 < t["unknown_fraction"] < 0.6, t
        results["trimap"] = "PASS"
        # Closed-form matting against the true coverage, with a trimap built from the truth.
        tri = make_trimap(truth, 0.01, 0.99, 2, 2)
        write_image(tmp / "tri_truth.png", tri[..., None])
        m = cmd_matte(ns(input=tmp / "plate.png", trimap=tmp / "tri_truth.png", out=tmp / "alpha.png", lam=100.0,
                         eps=1e-7, scale=1.0, max_pixels=400000, foreground=tmp / "fg.png", cutout=None,
                         encoding="auto", force=False))
        alpha, _ = read_image(tmp / "alpha.png")
        alpha = alpha[..., 0]
        band = (tri > 0) & (tri < 1)
        err = float(np.abs(alpha - truth)[band].mean())
        baseline = float(np.abs(np.clip(cc.gaussian(tri, 1.5), 0, 1) - truth)[band].mean())
        assert err < 0.05 and err < 0.5 * baseline, (err, baseline)
        assert m["foreground_reconstruction_error_mean"] < 0.03, m
        results["closed_form_matting"] = {"mean_abs_error_band": round(err, 4), "blurred_trimap_error": round(baseline, 4)}
        # Guided refinement pulls a blocky matte toward the true edge.
        blocky = cc.resize(cc.resize(truth, (18, 18), "box"), (72, 72), "nearest")
        write_image(tmp / "rough.png", blocky[..., None], bits=16)
        cmd_refine(ns(input=tmp / "plate.png", matte=tmp / "rough.png", out=tmp / "refined.png", radius=4, eps=1e-3,
                      encoding="auto", force=False))
        refined, _ = read_image(tmp / "refined.png")
        assert np.abs(refined[..., 0] - truth).mean() < np.abs(blocky - truth).mean()
        results["refine"] = "PASS"
        # Despill: green-contaminated edges lose their excess; a protected green patch keeps it.
        cut = np.concatenate([image, truth[..., None]], -1)
        write_image(tmp / "cut.png", cut, bits=16)
        protect = np.zeros(truth.shape)
        protect[30:42, 30:42] = 1
        write_image(tmp / "protect.png", protect[..., None])
        d = cmd_despill(ns(input=tmp / "cut.png", out=tmp / "clean.png", screen="green", method="average", strength=1.0,
                           replace="luminance", protect=tmp / "protect.png", sheet=tmp / "sheet.png",
                           encoding="auto", force=False))
        clean, _ = read_image(tmp / "clean.png")
        edge = (truth > 0.05) & (truth < 0.95)
        excess = lambda a: (cc.srgb_decode(a[..., 1]) - (cc.srgb_decode(a[..., 0]) + cc.srgb_decode(a[..., 2])) / 2)  # noqa: E731
        assert excess(clean)[edge].mean() < 0.25 * max(excess(cut)[edge].mean(), 1e-6)
        assert d["changed_on_soft_edges"] > 0.5, d
        results["despill"] = "PASS"
        # Chatter: an edge that jitters frame to frame is flagged; a solid shape moving steadily is not.
        jitter, moving = [], []
        for i in range(8):
            jitter.append(np.clip((20 + (i % 2) * 2.5 - np.hypot(*np.mgrid[-32:32, -32:32])) / 3, 0, 1))
            moving.append((np.mgrid[0:64, 0:64][1] < 20 + i * 3).astype(np.float64))
        _, f1 = chatter(jitter)
        _, f2 = chatter(moving)
        assert any(f["code"] == "edge-chatter" for f in f1) and not any(f["code"] == "edge-chatter" for f in f2)
        results["chatter"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--encoding", default="auto", choices=["auto", "srgb", "linear"])
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    seq = argparse.ArgumentParser(add_help=False)
    seq.add_argument("--frames", help="process every frame in this folder with the same settings")
    seq.add_argument("--pattern", default="*.png")
    seq.add_argument("--out-dir", help="output folder for --frames")
    p = sub.add_parser("key", parents=[common, seq], help="first matte from brightness, chroma, screen or clean plate")
    p.add_argument("--input")
    p.add_argument("--out")
    p.add_argument("--method", required=True, choices=["luma", "chroma", "difference", "clean-plate"])
    p.add_argument("--key-colour", help="backing colour as #rrggbb (chroma; optional for difference)")
    p.add_argument("--inner", type=float, default=0.0, help="tolerance where coverage starts")
    p.add_argument("--outer", type=float, default=1.0, help="tolerance where coverage is full")
    p.add_argument("--screen", default="green", choices=["green", "blue"])
    p.add_argument("--clean", help="clean background plate for clean-plate")
    p.add_argument("--region", help="x,y,w,h kept; everything else forced out")
    p.add_argument("--garbage", help="matte of areas forced out")
    p.add_argument("--core", help="matte of areas forced in")
    p.add_argument("--invert", action="store_true")
    p.add_argument("--cutout", help="also write the picture with this matte as RGBA")
    p = sub.add_parser("trimap", parents=[common], help="foreground, background and uncertain band")
    p.add_argument("--matte", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--low", type=float, default=0.05)
    p.add_argument("--high", type=float, default=0.95)
    p.add_argument("--fg-erode", type=int, default=3)
    p.add_argument("--bg-erode", type=int, default=6)
    p = sub.add_parser("matte", parents=[common], help="closed-form matting inside the uncertain band")
    p.add_argument("--input", required=True)
    p.add_argument("--trimap", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--lambda", dest="lam", type=float, default=100.0, help="weight of the trimap constraint")
    p.add_argument("--eps", type=float, default=1e-7, help="regulariser of the colour-line model")
    p.add_argument("--scale", type=float, default=1.0, help="solve at this scale, then refine at full size")
    p.add_argument("--max-pixels", type=int, default=400000)
    p.add_argument("--foreground", help="write the estimated straight foreground colour with the matte")
    p.add_argument("--cutout", help="write the picture itself with the matte (keeps backing colour at edges)")
    p = sub.add_parser("refine", parents=[common, seq], help="colour-guided refinement of a rough matte")
    p.add_argument("--input")
    p.add_argument("--matte")
    p.add_argument("--matte-dir", help="rough mattes for --frames, same file names")
    p.add_argument("--out")
    p.add_argument("--radius", type=int, default=8)
    p.add_argument("--eps", type=float, default=1e-4)
    p = sub.add_parser("despill", parents=[common, seq], help="remove backing-colour spill")
    p.add_argument("--input")
    p.add_argument("--out")
    p.add_argument("--screen", default="green", choices=["green", "blue"])
    p.add_argument("--method", default="average", choices=["average", "max", "min"])
    p.add_argument("--strength", type=float, default=1.0)
    p.add_argument("--replace", default="luminance", help="luminance, none, or the new background as #rrggbb")
    p.add_argument("--protect", help="matte of real screen-coloured areas to leave alone")
    p.add_argument("--sheet", help="before/after over black, white and grey")
    p = sub.add_parser("chatter", parents=[common], help="temporal stability of a matte sequence")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--channel", default="auto", choices=["auto", "alpha", "luma", "red"])
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    if not args.command:
        parser.error("choose a subcommand or --self-test")
    gone = cc.missing("PIL", "scipy")
    if gone:
        emit_json(cc.not_run(TOOL, gone, {"operation": args.command}))
        return 0
    try:
        if getattr(args, "frames", None) and args.command in ("key", "refine", "despill"):
            if not args.out_dir:
                raise ValueError("--frames needs --out-dir")
            if args.command == "refine" and not args.matte_dir:
                raise ValueError("refine --frames needs --matte-dir")
            report = run_sequence(args)
        else:
            required = {"key": ("input", "out"), "refine": ("input", "matte", "out"), "despill": ("input", "out")}
            for name in required.get(args.command, ()):
                if not getattr(args, name, None):
                    raise ValueError(f"--{name.replace('_', '-')} is required")
            report = {"key": cmd_key, "trimap": cmd_trimap, "matte": cmd_matte, "refine": cmd_refine,
                      "despill": cmd_despill, "chatter": cmd_chatter}[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError, np.linalg.LinAlgError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.report, args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
