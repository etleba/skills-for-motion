#!/usr/bin/env python3
"""Build, vary and measure lighting from separate light passes, normal maps and masks.

Subcommands
  mix          weighted sum of linear light passes (key, fill, rim, bounce, atmosphere...) with gains in stops
               and tints as colours or kelvin, a view transform for display output, and each pass's share
               of the light overall and inside a subject mask.
  variants     the full mix, each pass removed in turn and each pass alone, on one contact sheet, with the
               subject/background separation of every variant, so a look that depends on its rim or
               finishing light shows up as a number as well as a picture.
  match        solve each pass's gain (or gain per channel, i.e. its colour) that best reproduces a plate or
               reference inside a mask, by non-negative least squares in linear light, holding passes with a
               known --gain fixed; reports gains in stops, the fit on the region and on a held-out region, and
               passes that light the region too alike to be told apart.
  separation   figure/ground separation along a subject mask's boundary: lightness and colour difference
               between an inner and an outer band, overall and per sector, naming where the subject merges.
  depth-edges  edge contrast, edge crispness, lightness and chroma per depth layer, flagging layers that
               break the near-to-far recession (focal or landmark exceptions should be deliberate).
  contact      contact-shadow strength under an object through a frame sequence, judged at declared
               contact and release frames.
  rim-marks    turn a rim pass (or the bright edge of a subject) into irregular graphic highlight marks
               with controlled coverage, breakup scale, softness and colour, still or through a sequence.
  relight      render a normal map (with optional albedo and mask) under a diagnostic rig: broad, hard
               grazing from the side and from above, reflection-rich, low-key, high-key, or lights from a
               JSON file, at one fixed exposure, with grey and chrome reference balls in every render.
  planes       group a normal map into its major turning planes and paint each flat, reporting how much
               of the surface is in fragments too small to read as structure.
  --self-test

Inputs are linear light (.hdr, .npy, or PNG read with --encoding). Passes are given as name=path.
Requires numpy and Pillow; scipy, when installed, speeds up component labelling.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, list_frames, overall, parse_hex, read_image, write_image
from image_tone_ops import LUMA, box_blur, gaussian_blur, luminance
from image_tone_ops import load_linear as _load_linear
from capture_merge import global_curve


def load_linear(path, encoding):
    """Read a frame or pass as linear RGB. 'auto' reads .hdr/.npy as linear and other files as sRGB."""
    if encoding == "auto":
        encoding = "linear" if Path(path).suffix.lower() in (".hdr", ".npy") else "srgb"
    return _load_linear(path, encoding)


# ---------------------------------------------------------------- shared helpers
def parse_named(items, name, convert=str):
    """['key=a.hdr', 'fill=b.hdr'] -> {'key': ..., 'fill': ...} keeping order."""
    out = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"{name} entries are name=value, got {item!r}")
        key, value = item.split("=", 1)
        out[key.strip()] = convert(value.strip())
    return out


def light_colour(spec):
    """'#ffd0a0' (sRGB, scaled to luminance 1), '3200K' (Planckian), 'D5600K' (daylight) -> linear RGB."""
    text = str(spec).strip()
    if text.upper().endswith("K"):
        locus = "daylight" if text.upper().startswith("D") else "planckian"
        return cc.kelvin_to_linear_srgb(float(text.strip("DdKk")), locus)
    rgb, _ = parse_hex(text)
    lin = cc.srgb_decode(np.asarray(rgb))
    y = float(lin @ LUMA)
    if y <= 0:
        raise ValueError(f"tint {spec} has no luminance")
    return lin / y


def load_mask(path, shape):
    array, _ = read_image(path)
    mask = array[..., -1] if array.shape[-1] in (2, 4) else array.mean(axis=-1)
    if mask.shape != shape[:2]:
        raise ValueError(f"mask {path} is {mask.shape[1]}x{mask.shape[0]}, image is {shape[1]}x{shape[0]}")
    return mask > 0.5


def dilate(mask, radius):
    return box_blur(mask.astype(float), radius) > 1e-9 if radius > 0 else mask.copy()


def erode(mask, radius):
    return box_blur(mask.astype(float), radius) > 1 - 1e-9 if radius > 0 else mask.copy()


def view(lin, transform):
    """Linear light -> display-linear 0..1 for viewing: clip, or a Reinhard/filmic shoulder."""
    if transform == "clip":
        return np.clip(lin, 0, 1)
    if transform == "reinhard":
        white = max(float(np.percentile(lin, 99.9)), 1.0)
        return np.clip(global_curve(np.clip(lin, 0, None), "reinhard", white), 0, 1)
    return np.clip(global_curve(np.clip(lin, 0, None), transform, 1.0), 0, 1)


def oklab(lin):
    return cc.linear_srgb_to_oklab(np.clip(lin, 0, None))


def write_display(path, lin, transform, force, sources, bits=8):
    """PNG gets the view transform and sRGB encoding; .hdr/.npy keep scene-linear values."""
    if Path(path).suffix.lower() == ".png":
        return write_image(path, cc.srgb_encode(view(lin, transform)), bits=bits, force=force, sources=sources)
    return write_image(path, lin, force=force, sources=sources)


def label_components(mask):
    """Connected components (4-neighbour) -> (labels, count). scipy when present, else min-label
    propagation, which needs as many passes as the longest component path and suits thin marks."""
    try:
        from scipy.ndimage import label
        labels, count = label(mask)
        return labels, int(count)
    except ImportError:
        pass
    h, w = mask.shape
    labels = np.where(mask, np.arange(1, h * w + 1).reshape(h, w), 0)
    big = h * w + 1
    while True:
        work = np.where(mask, labels, big)
        neighbours = [work]
        neighbours.append(np.pad(work, ((1, 0), (0, 0)), constant_values=big)[:-1])
        neighbours.append(np.pad(work, ((0, 1), (0, 0)), constant_values=big)[1:])
        neighbours.append(np.pad(work, ((0, 0), (1, 0)), constant_values=big)[:, :-1])
        neighbours.append(np.pad(work, ((0, 0), (0, 1)), constant_values=big)[:, 1:])
        smallest = np.where(mask, np.min(neighbours, axis=0), 0)
        if np.array_equal(smallest, labels):
            break
        labels = smallest
    unique = np.unique(labels[mask])
    remap = np.zeros(big + 1, int)
    remap[unique] = np.arange(1, unique.size + 1)
    return remap[labels], int(unique.size)


def contact_sheet(tiles, labels, path, force, sources, tile_width=480, columns=4):
    """Encoded 0..1 RGB tiles -> one labelled PNG grid, every tile scaled to the same width."""
    from PIL import Image, ImageDraw
    columns = min(columns, len(tiles))
    h, w = tiles[0].shape[:2]
    tw = min(tile_width, w)
    th = max(1, round(h * tw / w))
    label_h = 18
    rows = math.ceil(len(tiles) / columns)
    sheet = Image.new("RGB", (columns * tw + (columns + 1) * 6, rows * (th + label_h) + (rows + 1) * 6), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for k, (tile, label) in enumerate(zip(tiles, labels)):
        image = Image.fromarray(np.round(np.clip(tile, 0, 1) * 255).astype(np.uint8)).resize((tw, th), Image.LANCZOS)
        x = 6 + (k % columns) * (tw + 6)
        y = 6 + (k // columns) * (th + label_h + 6)
        sheet.paste(image, (x, y + label_h))
        draw.text((x + 2, y + 3), str(label), fill=(230, 230, 230))
    array = np.asarray(sheet, dtype=np.float64) / 255.0
    return write_image(path, array, force=force, sources=sources)


# ---------------------------------------------------------------- mix and variants
def load_passes(args):
    paths = parse_named(args.passes, "--pass")
    if not paths:
        raise ValueError("give at least one --pass name=path")
    passes, shape = {}, None
    for name, path in paths.items():
        lin, _, _ = load_linear(path, args.encoding)
        if shape is not None and lin.shape != shape:
            raise ValueError(f"pass {name} is {lin.shape[1]}x{lin.shape[0]}; passes must share a size")
        shape = lin.shape
        passes[name] = np.clip(lin, 0, None)
    gains = parse_named(args.gain, "--gain", float)
    tints = parse_named(args.tint, "--tint", light_colour)
    unknown = (set(gains) | set(tints)) - set(passes)
    if unknown:
        raise ValueError(f"--gain/--tint name passes that were not given: {sorted(unknown)}")
    return passes, gains, tints, list(paths.values())


def combine(passes, gains, tints, include=None):
    total, parts = None, {}
    for name, image in passes.items():
        if include is not None and name not in include:
            continue
        part = image * 2.0 ** gains.get(name, 0.0) * tints.get(name, np.ones(3))
        parts[name] = part
        total = part if total is None else total + part
    if total is None:
        raise ValueError("a variant must include at least one pass")
    return total, parts


def shares(parts, mask=None):
    """Each pass's share of the summed luminance, overall and inside/outside the mask."""
    def share(region):
        sums = {n: float(luminance(p)[region].sum()) if region is not None else float(luminance(p).sum())
                for n, p in parts.items()}
        total = sum(sums.values()) or 1.0
        return {n: round(v / total, 4) for n, v in sums.items()}
    out = {"overall": share(None)}
    if mask is not None:
        out["subject"] = share(mask)
        out["background"] = share(~mask)
    return out


def mix(args):
    passes, gains, tints, sources = load_passes(args)
    shape = next(iter(passes.values())).shape
    mask = load_mask(args.mask, shape) if args.mask else None
    total, parts = combine(passes, gains, tints)
    total = total * 2.0 ** args.exposure
    written = write_display(args.out, total, args.view, args.force, sources, args.bits)
    report = {"passes": list(passes), "gains_stops": gains,
              "tints_linear_rgb": {n: np.round(t, 5).tolist() for n, t in tints.items()},
              "exposure_stops": args.exposure, "view": args.view, "light_share": shares(parts, mask),
              "clipped_before_view": round(float(np.mean(np.any(total > 1, axis=-1))), 5), "output": written}
    if mask is not None:
        report["separation"] = separation(total, mask, args.band, args.sectors)
    found = []
    if report["clipped_before_view"] > 0.02 and args.view == "clip":
        found.append(finding("WARN", "clipped", f"{report['clipped_before_view']:.1%} of pixels exceed 1.0 and clip; "
                             "lower exposure or use --view filmic"))
    if mask is not None:
        found += separation_findings(report["separation"], args.min_separation)
    report["findings"] = found or [finding("PASS", "mixed", "no measured problem crossed a review threshold")]
    report["status"] = overall(report["findings"])
    return report


def parse_variant(spec, names):
    """'all', '-rim' or '-rim,-fill' (all but those), 'key' or 'key+fill' (only those)."""
    spec = spec.strip()
    if spec == "all":
        return list(names)
    if spec.startswith("-"):
        drop = {s.strip().lstrip("-") for s in spec.split(",")}
        if drop - set(names):
            raise ValueError(f"variant {spec!r} removes unknown passes")
        return [n for n in names if n not in drop]
    keep = [s.strip() for s in spec.split("+")]
    if set(keep) - set(names):
        raise ValueError(f"variant {spec!r} names unknown passes")
    return keep


def variants(args):
    passes, gains, tints, sources = load_passes(args)
    names = list(passes)
    shape = passes[names[0]].shape
    mask = load_mask(args.mask, shape) if args.mask else None
    specs = args.variant or (["all"] + [f"-{n}" for n in names] + names if len(names) > 1 else ["all"])
    tiles, rows = [], []
    for spec in specs:
        include = parse_variant(spec, names)
        total, _ = combine(passes, gains, tints, include)
        total = total * 2.0 ** args.exposure          # one exposure for every variant: no auto-exposure
        tiles.append(cc.srgb_encode(view(total, args.view)))
        row = {"variant": spec, "passes": include, "mean_luminance": round(float(luminance(total).mean()), 5)}
        if mask is not None:
            row["separation"] = separation(total, mask, args.band, args.sectors)
        rows.append(row)
    sheet = contact_sheet(tiles, specs, args.out, args.force, sources)
    report = {"variants": rows, "exposure_stops": args.exposure, "view": args.view, "sheet": sheet}
    found = []
    if mask is not None:
        baseline = next((r for r in rows if r["variant"] == "all"), rows[0])
        full = baseline["separation"]["delta_e_ok"]
        for row in rows:
            if row["variant"].startswith("-") and full > 0:
                kept = row["separation"]["delta_e_ok"] / full
                row["separation_kept"] = round(kept, 3)
                if kept < 0.6:
                    found.append(finding("WARN", "depends-on-pass", f"without {row['variant'][1:]} the subject keeps "
                                         f"only {kept:.0%} of its separation; the read depends on that light",
                                         variant=row["variant"]))
    report["findings"] = found or [finding("PASS", "variants", "no single pass carries most of the separation")]
    report["status"] = overall(report["findings"])
    return report


# ---------------------------------------------------------------- matching passes to a plate or reference
def _nnls(a, b):
    """Non-negative least squares for a handful of columns: of the unconstrained solutions on every subset of
    columns, the one with all coefficients non-negative and the smallest residual. Exact, and cheap for the
    few light passes a shot has (2^k - 1 small solves)."""
    k = a.shape[1]
    best, best_r = np.zeros(k), float(np.sum(b ** 2))
    for bits in range(1, 2 ** k):
        cols = [j for j in range(k) if bits >> j & 1]
        x = np.linalg.lstsq(a[:, cols], b, rcond=None)[0]
        if np.all(x >= 0):
            full = np.zeros(k)
            full[cols] = x
            r = float(np.sum((a @ full - b) ** 2))
            if r < best_r - 1e-15:
                best, best_r = full, r
    return best


def match(args):
    """Solve the gain of each light pass (one gain, or one per channel) that best reproduces a reference image
    inside a mask, in linear light, with passes given --gain held fixed; report the gains in stops, the fit
    in Oklab distance on the fitted region and on a held-out region, and which passes cannot be told apart."""
    passes, gains, tints, sources = load_passes(args)
    names = list(passes)
    shape = passes[names[0]].shape
    target, _, _ = load_linear(args.target, args.encoding)
    if target.shape != shape:
        raise ValueError("--target must match the passes in size")
    fit_region = load_mask(args.mask, shape)
    check_region = load_mask(args.check_mask, shape) if args.check_mask else None
    free = [n for n in names if n not in gains]
    if not free or len(free) > 10:
        raise ValueError("leave between one and ten passes without --gain to be solved")
    lit = {n: passes[n] * tints.get(n, np.ones(3)) for n in names}
    base = sum((lit[n] * 2.0 ** gains[n] for n in names if n in gains), np.zeros(shape))
    remainder = np.clip(target, 0, None) - base
    solved = np.zeros((len(free), 3))
    if args.per_channel:
        for c in range(3):
            solved[:, c] = _nnls(np.stack([lit[n][..., c][fit_region] for n in free], 1), remainder[..., c][fit_region])
    else:
        g = _nnls(np.stack([lit[n][fit_region].ravel() for n in free], 1), remainder[fit_region].ravel())
        solved = np.repeat(g[:, None], 3, axis=1)
    fitted = base + sum(lit[n] * solved[i] for i, n in enumerate(free))
    columns = np.stack([lit[n][fit_region].ravel() for n in free], 1)
    unit = columns / np.maximum(np.linalg.norm(columns, axis=0), 1e-12)
    singular = np.linalg.svd(unit, compute_uv=False)
    condition = float(singular[0] / max(singular[-1], 1e-12))
    similar = None
    if len(free) > 1:
        cosine = np.abs(unit.T @ unit) - np.eye(len(free))
        i, j = np.unravel_index(int(np.argmax(cosine)), cosine.shape)
        similar = {"passes": [free[i], free[j]], "cosine": round(float(cosine[i, j]), 4)}

    def residual(region):
        if region is None or not region.any():
            return None
        return round(float(cc.delta_eok(oklab(fitted[region]), oklab(target[region])).mean()), 4)

    solved_rows = {}
    for i, n in enumerate(free):
        y = float(solved[i] @ LUMA)
        row = {"gain_stops": round(math.log2(y), 3) if y > 1e-9 else None}
        if args.per_channel:
            row["gain_rgb"] = solved[i].round(5).tolist()
            row["light_colour"] = to_hex_light(solved[i] / y) if y > 1e-9 else None
        solved_rows[n] = row
    written = write_display(args.out, fitted * 2.0 ** args.exposure, args.view, args.force, sources + [args.target],
                            args.bits)
    report = {"solved": solved_rows, "held": {n: gains[n] for n in names if n in gains},
              "per_channel": bool(args.per_channel), "fit_pixels": int(fit_region.sum()),
              "fit_mean_delta_e_ok": residual(fit_region), "check_mean_delta_e_ok": residual(check_region),
              "condition_number": round(condition, 2), "most_similar_passes": similar, "output": written,
              "note": "gains are relative to the passes as rendered; light colours are linear RGB scaled to "
                      "luminance 1, shown as display hex"}
    found = []
    if condition > 30 and similar:
        found.append(finding("WARN", "ambiguous-lights", f"{similar['passes'][0]} and {similar['passes'][1]} light the "
                             "fitted region almost the same way, so their gains trade off against each other; fit on a "
                             "region where they differ (a grey ball lit from both sides, a chrome ball, a second surface)"))
    unused = [n for n, row in solved_rows.items() if row["gain_stops"] is None]
    if unused:
        found.append(finding("WARN", "unused-pass", f"{', '.join(unused)} add nothing to the match: the reference has "
                             "no such light in the fitted region, or the pass lights something else", passes=unused))
    if report["fit_mean_delta_e_ok"] is not None and report["fit_mean_delta_e_ok"] > 0.02:
        found.append(finding("WARN", "poor-fit", f"the fitted mix is {report['fit_mean_delta_e_ok']} Oklab distance from "
                             "the reference on average: a light is missing, a pass has the wrong colour or direction, "
                             "or the reference and passes are not in the same space and exposure"))
    check = report["check_mean_delta_e_ok"]
    if check is not None and check > max(2 * (report["fit_mean_delta_e_ok"] or 0), 0.02):
        found.append(finding("WARN", "holdout-worse", f"the held-out region misses by {check}, against "
                             f"{report['fit_mean_delta_e_ok']} where the gains were fitted: the solution fits that "
                             "region only; widen the fitted region or add the missing light"))
    report["findings"] = found or [finding("PASS", "matched", "the passes reproduce the reference in the fitted and "
                                           "held-out regions")]
    report["status"] = overall(report["findings"])
    return report


def to_hex_light(rgb_linear):
    """A light's linear colour (luminance 1) as an sRGB hex, scaled so its largest channel is 1."""
    rgb = np.clip(np.asarray(rgb_linear, float), 0, None)
    rgb = rgb / max(float(rgb.max()), 1e-12)
    return "#" + "".join(f"{int(round(v * 255)):02x}" for v in cc.srgb_encode(rgb))


# ---------------------------------------------------------------- separation
def separation(lin, mask, band=6, sectors=16):
    """Compare an inner band just inside the mask edge with an outer band just outside it, in Oklab.
    Overall means hide a local merge, so the boundary is also split into angular sectors around the
    mask's centroid and each sector is compared on its own."""
    band = max(1, int(band))
    inner = mask & ~erode(mask, band)
    outer = dilate(mask, band) & ~mask
    if not inner.any() or not outer.any():
        raise ValueError("mask has no boundary inside the frame")
    lab = oklab(lin)
    li, lo = lab[inner].mean(axis=0), lab[outer].mean(axis=0)
    cy, cx = np.argwhere(mask).mean(axis=0)
    yy, xx = np.mgrid[0:mask.shape[0], 0:mask.shape[1]]
    sector = (((np.arctan2(yy - cy, xx - cx) + math.pi) / (2 * math.pi)) * sectors).astype(int) % sectors
    rows = []
    for s in range(sectors):
        a, b = inner & (sector == s), outer & (sector == s)
        if a.sum() < 4 or b.sum() < 4:
            continue
        ma, mb = lab[a].mean(axis=0), lab[b].mean(axis=0)
        rows.append({"sector": s, "angle_deg": [round(-180 + 360 * s / sectors, 1), round(-180 + 360 * (s + 1) / sectors, 1)],
                     "delta_l": round(float(ma[0] - mb[0]), 4), "delta_e_ok": round(float(np.linalg.norm(ma - mb)), 4)})
    weakest = min(rows, key=lambda r: r["delta_e_ok"]) if rows else None
    return {"band_px": band, "inner_l": round(float(li[0]), 4), "outer_l": round(float(lo[0]), 4),
            "delta_l": round(float(li[0] - lo[0]), 4), "delta_e_ok": round(float(np.linalg.norm(li - lo)), 4),
            "polarity": "subject lighter" if li[0] > lo[0] else "subject darker", "sectors": rows,
            "weakest_sector": weakest, "angle_convention": "image coordinates: 0 deg = right, 90 deg = down"}


def separation_findings(sep, minimum):
    found = []
    if sep["delta_e_ok"] < minimum:
        found.append(finding("WARN", "weak-separation", f"subject and surround differ by {sep['delta_e_ok']} (Oklab "
                             f"dE) across the edge, under the {minimum} review level"))
    weak = [r for r in sep["sectors"] if r["delta_e_ok"] < minimum]
    if weak and sep["delta_e_ok"] >= minimum:
        found.append(finding("WARN", "local-merge", f"{len(weak)} of {len(sep['sectors'])} boundary sectors fall under "
                             f"{minimum}; the subject merges with its surround around {sep['weakest_sector']['angle_deg']}"
                             " degrees", sectors=[r["sector"] for r in weak]))
    return found


def run_separation(args):
    lin, _, _ = load_linear(args.input, args.encoding)
    mask = load_mask(args.mask, lin.shape)
    sep = separation(lin, mask, args.band, args.sectors)
    found = separation_findings(sep, args.min_separation)
    return {"input": str(args.input), "separation": sep,
            "findings": found or [finding("PASS", "separated", "every boundary sector clears the review level")],
            "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- depth layers
def depth_edges(args):
    lin, _, _ = load_linear(args.input, args.encoding)
    depth, _ = read_image(args.depth)
    depth = depth[..., 0]
    if depth.shape != lin.shape[:2]:
        raise ValueError("depth map must match the image size")
    if args.near_is_high:
        depth = -depth
    lab = oklab(lin)
    l_plane = lab[..., 0]
    gy, gx = np.gradient(l_plane)
    grad = np.hypot(gx, gy)
    soft = gaussian_blur(l_plane, 2.0)
    gsy, gsx = np.gradient(soft)
    grad_soft = np.hypot(gsx, gsy)
    edges = np.quantile(depth, np.linspace(0, 1, args.layers + 1))
    layers = []
    for k in range(args.layers):
        sel = (depth >= edges[k]) & ((depth <= edges[k + 1]) if k == args.layers - 1 else (depth < edges[k + 1]))
        if sel.sum() < 16:
            continue
        g = grad[sel]
        strong = g >= np.percentile(g, 90)
        contrast = float(g[strong].mean())
        crisp = float(np.percentile(g, 90) / max(np.percentile(grad_soft[sel], 90), 1e-9))
        chroma = float(np.hypot(lab[..., 1][sel], lab[..., 2][sel]).mean())
        layers.append({"layer": k, "depth_range": [round(float(edges[k]), 5), round(float(edges[k + 1]), 5)],
                       "pixels": int(sel.sum()), "edge_contrast": round(contrast, 5),
                       "edge_crispness": round(crisp, 3), "mean_l": round(float(l_plane[sel].mean()), 4),
                       "mean_chroma": round(chroma, 4)})
    found = []
    for near, far in zip(layers, layers[1:]):
        for key, label in (("edge_contrast", "edge contrast"), ("edge_crispness", "edge crispness"),
                           ("mean_chroma", "chroma")):
            if far[key] > near[key] * 1.2:
                found.append(finding("WARN", f"recession-break-{key.replace('_', '-')}",
                                     f"layer {far['layer']} (farther) has more {label} than layer {near['layer']}; "
                                     "keep it only if it is a deliberate focal or landmark exception",
                                     near=near["layer"], far=far["layer"]))
    return {"input": str(args.input), "depth": str(args.depth), "layers": layers,
            "order": "layer 0 is nearest", "findings": found or [finding("PASS", "recedes", "contrast, crispness "
            "and chroma do not rise with distance")], "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- contact shadows
def contact(args):
    frames = list_frames(args.frames, args.pattern)
    masks = list_frames(args.masks, args.pattern)
    if len(frames) != len(masks):
        raise ValueError("--frames and --masks must hold the same number of files")
    contact_frames = {int(v) for v in args.contact.split(",")} if args.contact else set()
    release_frames = {int(v) for v in args.release.split(",")} if args.release else set()
    rows = []
    for index, (frame, mask_path) in enumerate(zip(frames, masks)):
        lin, _, _ = load_linear(frame, args.encoding)
        mask = load_mask(mask_path, lin.shape)
        if not mask.any():
            rows.append({"frame": index, "file": frame.name, "note": "empty mask"})
            continue
        y = luminance(lin)
        rows_with = np.flatnonzero(mask.any(axis=1))
        bottom = int(rows_with.max())
        below = np.zeros_like(mask)
        below[bottom - max(1, (bottom - rows_with.min()) // 4):, :] = True      # lower quarter of the object
        near = dilate(mask & below, args.radius) & ~mask
        far = dilate(mask & below, 3 * args.radius) & ~dilate(mask & below, 2 * args.radius) & ~mask
        if near.sum() < 4 or far.sum() < 4:
            rows.append({"frame": index, "file": frame.name, "note": "object touches the frame edge"})
            continue
        ratio = float(y[near].mean() / max(y[far].mean(), 1e-9))
        rows.append({"frame": index, "file": frame.name, "object_bottom_row": bottom,
                     "shadow_ratio": round(ratio, 4), "darkening": round(1 - ratio, 4),
                     "role": "contact" if index in contact_frames else ("release" if index in release_frames else "")})
    found = []
    for row in rows:
        if "darkening" not in row:
            continue
        if row["role"] == "contact" and row["darkening"] < args.min_darkening:
            found.append(finding("WARN", "contact-without-shadow", f"frame {row['frame']} is declared in contact but "
                                 f"the ground next to the object darkens only {row['darkening']:.0%}", frame=row["frame"]))
        if row["role"] == "release" and row["darkening"] > args.min_darkening:
            found.append(finding("WARN", "release-still-shadowed", f"frame {row['frame']} is declared released but "
                                 f"keeps a {row['darkening']:.0%} contact darkening, which reads as touching",
                                 frame=row["frame"]))
    return {"frames": len(frames), "radius_px": args.radius, "series": rows,
            "findings": found or [finding("PASS", "contact-cues", "declared contact and release frames carry the "
                                          "expected shadow cue")], "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- rim marks
def value_noise(shape, scale, seed, offset=(0.0, 0.0)):
    """Smooth 0..1 noise: random values on a lattice every `scale` pixels, blended with a smoothstep
    fade. `offset` (dy, dx) slides the lattice, which is how marks can travel with a moving subject."""
    h, w = shape
    scale = max(1.0, float(scale))
    gh, gw = int(h / scale) + 4, int(w / scale) + 4
    grid = np.random.default_rng(seed).random((gh, gw))
    fy = (np.arange(h) + offset[0]) / scale
    fx = (np.arange(w) + offset[1]) / scale
    iy, ix = np.floor(fy).astype(int), np.floor(fx).astype(int)
    ty, tx = fy - iy, fx - ix
    ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
    y0, y1, x0, x1 = iy % gh, (iy + 1) % gh, ix % gw, (ix + 1) % gw
    top = grid[y0][:, x0] * (1 - tx) + grid[y0][:, x1] * tx
    bottom = grid[y1][:, x0] * (1 - tx) + grid[y1][:, x1] * tx
    return top * (1 - ty)[:, None] + bottom * ty[:, None]


def rim_strength(lin, mask, band):
    """Rim light strength 0..1: luminance inside a band along the subject's edge, scaled by its 99th
    percentile there. With a dedicated rim pass the whole pass is used instead (mask may be None)."""
    y = luminance(lin)
    region = (mask & ~erode(mask, band)) if mask is not None else (y > 0)
    if not region.any():
        return np.zeros_like(y), region
    top = max(float(np.percentile(y[region], 99)), 1e-9)
    return np.where(region, np.clip(y / top, 0, 1), 0.0), region


def rim_marks_frame(strength, region, args, seed, offset):
    candidates = region & (strength > args.rim_floor)   # where there is rim light worth breaking up
    if not candidates.any():
        return np.zeros_like(strength), 0.0
    noise = value_noise(strength.shape, args.breakup, seed, offset)
    score = strength + args.irregularity * (noise - 0.5)
    threshold = np.quantile(score[candidates], 1 - finite(args.coverage, "coverage", 0.01, 1.0))
    alpha = np.where(candidates, np.clip((score - threshold) / max(args.softness, 1e-6) + 0.5, 0, 1), 0.0)
    kept = float(np.mean(alpha[candidates] > 0.5))
    return alpha, kept


def mark_stats(alpha):
    labels, count = label_components(alpha > 0.5)
    sizes = np.bincount(labels.ravel())[1:] if count else np.zeros(0)
    return {"marks": count, "median_mark_px": int(np.median(sizes)) if count else 0,
            "largest_mark_px": int(sizes.max()) if count else 0}


def rim_marks(args):
    colour = light_colour(args.colour) * args.intensity
    if args.frames:
        sources = list_frames(args.frames, args.pattern)
        masks = list_frames(args.masks, args.pattern) if args.masks else [None] * len(sources)
        if len(masks) != len(sources):
            raise ValueError("--masks must hold one mask per frame")
        out_dir = Path(args.out)
    else:
        sources, masks, out_dir = [Path(args.input)], [args.mask], None
    rows, previous, first_centre = [], None, None
    for index, (source, mask_path) in enumerate(zip(sources, masks)):
        lin, alpha_in, _ = load_linear(source, args.encoding)
        mask = load_mask(mask_path, lin.shape) if mask_path else None
        strength, region = rim_strength(lin, mask, args.band)
        offset = (0.0, 0.0)
        seed = args.seed
        if args.motion == "boil":
            seed = args.seed + index // max(1, args.boil_every)
        elif args.motion == "track" and mask is not None and mask.any():
            centre = np.argwhere(mask).mean(axis=0)
            first_centre = centre if first_centre is None else first_centre
            offset = tuple(-(centre - first_centre))
        alpha, kept = rim_marks_frame(strength, region, args, seed, offset)
        overlay = np.concatenate([cc.srgb_encode(np.clip(colour, 0, 1)) * np.ones(alpha.shape + (3,)), alpha[..., None]], -1)
        target = (out_dir / f"{source.stem}_marks.png") if out_dir else Path(args.out)
        written = [write_image(target, overlay, force=args.force, sources=[source])]
        if args.composite:
            comp = lin + alpha[..., None] * colour
            comp_target = (out_dir / f"{source.stem}_comp.png") if out_dir else Path(args.composite)
            written.append(write_display(comp_target, comp, args.view, args.force, [source]))
            if not out_dir:
                pair = Path(args.composite).with_name(Path(args.composite).stem + "_pair.png")
                written.append(contact_sheet([cc.srgb_encode(view(lin, args.view)), cc.srgb_encode(view(comp, args.view))],
                                             ["unaccented", "with rim marks"], pair, args.force, [source], columns=2))
        binary = alpha > 0.5
        change = None
        if previous is not None:
            union = (binary | previous).sum()
            change = round(float((binary ^ previous).sum() / max(union, 1)), 4)
        previous = binary
        rows.append({"frame": index, "file": source.name, "coverage_target": args.coverage,
                     "coverage_kept": round(kept, 4), "change_from_previous": change, **mark_stats(alpha),
                     "outputs": written})
    changes = [r["change_from_previous"] for r in rows if r["change_from_previous"] is not None]
    report = {"motion": args.motion, "breakup_px": args.breakup, "irregularity": args.irregularity,
              "softness": args.softness, "colour_linear": np.round(colour, 5).tolist(), "frames": rows,
              "mean_change": round(float(np.mean(changes)), 4) if changes else None}
    found = []
    if any(abs(r["coverage_kept"] - args.coverage) > 0.1 for r in rows):
        found.append(finding("WARN", "coverage-missed", "some frames keep a rim coverage more than 0.1 away from the "
                             "target; the rim region may be too small or too uniform"))
    if args.motion == "track" and changes and float(np.mean(changes)) > 0.5:
        found.append(finding("WARN", "marks-swim", "more than half of the marks change between frames while tracking; "
                             "the subject may be turning, so marks need object-space breakup (UVs) upstream"))
    report["findings"] = found or [finding("PASS", "rim-marks", "coverage on target")]
    report["status"] = overall(report["findings"])
    return report


# ---------------------------------------------------------------- relighting a normal map
# Directions: azimuth is measured in the image plane from +x (light from the right) toward +y (light from
# above); elevation is the angle from the image plane toward the camera (90 = from the camera, 0 = grazing,
# negative = from behind the subject, as a rim or back light).
DIAGNOSTIC_RIG = {
    "broad": [{"type": "hemisphere", "sky": 0.6, "ground": 0.15},
              {"type": "directional", "azimuth": 120, "elevation": 50, "softness": 35, "intensity": 0.6}],
    "grazing-side": [{"type": "directional", "azimuth": 0, "elevation": 5, "softness": 1, "intensity": 1.0},
                     {"type": "hemisphere", "sky": 0.03, "ground": 0.03}],
    "grazing-top": [{"type": "directional", "azimuth": 90, "elevation": 5, "softness": 1, "intensity": 1.0},
                    {"type": "hemisphere", "sky": 0.03, "ground": 0.03}],
    "reflection-rich": [{"type": "directional", "azimuth": 45, "elevation": 30, "softness": 12, "intensity": 0.4},
                        {"type": "directional", "azimuth": 160, "elevation": 40, "softness": 15, "intensity": 0.4},
                        {"type": "directional", "azimuth": 270, "elevation": 20, "softness": 10, "intensity": 0.4},
                        {"type": "hemisphere", "sky": 0.1, "ground": 0.05},
                        {"type": "surface", "roughness": 0.15, "f0": 0.08}],
    "low-key": [{"type": "directional", "azimuth": 200, "elevation": 10, "softness": 3, "intensity": 1.2},
                {"type": "hemisphere", "sky": 0.01, "ground": 0.0}],
    "high-key": [{"type": "hemisphere", "sky": 0.9, "ground": 0.6},
                 {"type": "directional", "azimuth": 60, "elevation": 60, "softness": 40, "intensity": 0.5}],
}


def direction(azimuth, elevation):
    a, e = math.radians(azimuth), math.radians(elevation)
    return np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])


def cone_samples(axis, half_angle_deg, count=24):
    """Directions spread evenly over a cone (Fibonacci spiral), so a soft light is an average of hard ones."""
    if half_angle_deg < 0.5:
        return axis[None, :]
    helper = np.array([0.0, 0.0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(axis, helper)
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    cos_max = math.cos(math.radians(half_angle_deg))
    k = np.arange(count) + 0.5
    cos_t = 1 - (1 - cos_max) * k / count
    sin_t = np.sqrt(1 - cos_t ** 2)
    phi = k * math.pi * (3 - math.sqrt(5))
    return (cos_t[:, None] * axis + sin_t[:, None] * (np.cos(phi)[:, None] * u + np.sin(phi)[:, None] * v))


def shade(normals, albedo, rig, roughness=0.5, f0=0.04):
    """Lambert diffuse plus GGX specular (Schlick Fresnel, Smith-Schlick visibility) for a camera looking
    down -z. Lights of intensity 1 give radiance = albedo on a surface facing them."""
    for light in rig:
        if light.get("type") == "surface":
            roughness = float(light.get("roughness", roughness))
            f0 = float(light.get("f0", f0))
    alpha = max(roughness, 0.02) ** 2
    view_dir = np.array([0.0, 0.0, 1.0])
    n_v = np.clip(normals[..., 2], 1e-4, 1)
    out = np.zeros(normals.shape)
    for light in rig:
        kind = light.get("type", "directional")
        colour = light_colour(light["colour"]) if "colour" in light else np.ones(3)
        if kind == "hemisphere":
            up = (1 + normals[..., 1]) / 2
            irradiance = float(light.get("ground", 0)) * (1 - up) + float(light.get("sky", 0)) * up
            out += albedo * irradiance[..., None] * colour
        elif kind == "directional":
            samples = cone_samples(direction(light["azimuth"], light["elevation"]), float(light.get("softness", 0)))
            weight = float(light.get("intensity", 1.0)) / len(samples)
            for l_dir in samples:
                n_l = np.clip(normals @ l_dir, 0, 1)
                half = (l_dir + view_dir) / np.linalg.norm(l_dir + view_dir)
                n_h = np.clip(normals @ half, 0, 1)
                d = alpha * alpha / (math.pi * ((n_h ** 2) * (alpha * alpha - 1) + 1) ** 2)
                k = alpha / 2
                vis = 1 / ((n_l * (1 - k) + k) * (n_v * (1 - k) + k)) / 4
                fresnel = f0 + (1 - f0) * (1 - float(np.clip(half @ view_dir, 0, 1))) ** 5
                specular = d * vis * fresnel * n_l * math.pi
                out += weight * (albedo * n_l[..., None] + specular[..., None]) * colour
    return out


def sphere(size):
    yy, xx = np.mgrid[0:size, 0:size]
    x = (xx + 0.5) / size * 2 - 1
    y = 1 - (yy + 0.5) / size * 2
    r2 = x * x + y * y
    inside = r2 < 1
    normals = np.stack([x, y, np.sqrt(np.clip(1 - r2, 0, 1))], -1)
    return normals, inside


def read_normals(path, green, encoding):
    array, info = read_image(path)
    n = array[..., :3]
    if encoding == "zero-one" or (encoding == "auto" and info["bits"] in (8, 16)):
        n = n * 2 - 1
    if green == "down":
        n = n * np.array([1.0, -1.0, 1.0])
    length = np.linalg.norm(n, axis=-1, keepdims=True)
    valid = length[..., 0] > 0.5
    return np.where(valid[..., None], n / np.maximum(length, 1e-9), 0.0), valid


def load_rig(spec):
    if spec in DIAGNOSTIC_RIG:
        return DIAGNOSTIC_RIG[spec]
    data = json.loads(Path(spec).read_text(encoding="utf-8"))
    lights = data.get("lights", data) if isinstance(data, dict) else data
    if not isinstance(lights, list) or not lights:
        raise ValueError(f"{spec}: a rig is a list of lights (or {{'lights': [...]}})")
    for light in lights:
        if light.get("type", "directional") == "directional":
            finite(float(light["azimuth"]), "azimuth")
            finite(float(light["elevation"]), "elevation", -90, 90)
    return lights


def relight(args):
    normals, valid = read_normals(args.normals, args.green, args.normal_encoding)
    h, w = valid.shape
    mask = load_mask(args.mask, (h, w)) & valid if args.mask else valid
    if args.albedo:
        albedo, _, _ = load_linear(args.albedo, args.encoding)
        if albedo.shape[:2] != (h, w):
            raise ValueError("albedo must match the normal map size")
    else:
        albedo = np.full((h, w, 3), finite(args.grey, "grey", 0, 1))   # neutral: judge form, not colour
    if args.rig == "diagnostic":
        rigs = dict(DIAGNOSTIC_RIG)
    else:
        rigs = {args.rig if args.rig in DIAGNOSTIC_RIG else Path(args.rig).stem: load_rig(args.rig)}
    if args.intended:
        rigs["intended"] = load_rig(args.intended)
    ball = max(16, min(h, w) // 6)
    ball_n, ball_in = sphere(ball)
    out_dir = Path(args.out_dir)
    tiles, labels, rows = [], [], []
    exposure = 2.0 ** args.exposure
    for name, rig in rigs.items():
        render = shade(normals, albedo, rig, args.roughness, args.f0) * exposure
        render = np.where(mask[..., None], render, args.background)
        grey = shade(ball_n, np.full((ball, ball, 3), 0.18), rig, 0.6, 0.04) * exposure
        chrome = shade(ball_n, np.zeros((ball, ball, 3)), rig, 0.08, 0.9) * exposure
        framed = render.copy()
        for k, inset in enumerate((grey, chrome)):
            y0, x0 = h - ball - 4, w - (k + 1) * (ball + 4)
            if y0 >= 0 and x0 >= 0:
                region = framed[y0:y0 + ball, x0:x0 + ball]
                framed[y0:y0 + ball, x0:x0 + ball] = np.where(ball_in[..., None], inset, region)
        written = write_display(out_dir / f"{name}.png", framed, args.view, args.force, [args.normals])
        y = luminance(render)[mask]
        positive = y[y > 1e-6]
        shading = (luminance(render) / np.maximum(luminance(albedo), 1e-6))[mask]
        rows.append({"rig": name, "output": written,
                     "mean_luminance": round(float(y.mean()), 5),
                     "range_stops_5_95": round(float(np.log2(np.percentile(positive, 95) / np.percentile(positive, 5))), 3)
                     if positive.size > 10 else None,
                     "form_signal": round(float(np.std(shading)), 4),
                     "dark_fraction": round(float(np.mean(y < 0.02)), 4),
                     "clipped_fraction": round(float(np.mean(np.any(render[mask] > 1, axis=-1))), 4),
                     "grey_ball_mean": round(float(luminance(grey)[ball_in].mean()), 4)})
        tiles.append(cc.srgb_encode(view(framed, args.view)))
        labels.append(name)
    sheet = contact_sheet(tiles, labels, out_dir / "relight_sheet.png", args.force, [args.normals], columns=3)
    found = []
    flat = [r["rig"] for r in rows if r["form_signal"] < 0.03]
    if flat:
        found.append(finding("WARN", "flat-under", f"form barely reads under {', '.join(flat)}; check whether the "
                             "design relies on one light direction"))
    return {"normals": str(args.normals), "exposure_stops": args.exposure, "albedo": args.albedo or f"grey {args.grey}",
            "rigs": rows, "sheet": sheet, "conventions": "azimuth from +x toward +y (light from right = 0, from "
            "above = 90); elevation toward the camera", "findings": found or [finding("PASS", "relit", "every rig "
            "rendered at the same exposure")], "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- turning planes
def planes(args):
    normals, valid = read_normals(args.normals, args.green, args.normal_encoding)
    mask = load_mask(args.mask, valid.shape) & valid if args.mask else valid
    vectors = normals[mask]
    if len(vectors) < args.planes:
        raise ValueError("too few valid normals for the requested number of planes")
    rng = np.random.default_rng(0)
    centres = [vectors[rng.integers(len(vectors))]]
    for _ in range(args.planes - 1):                        # farthest-point start: distinct directions first
        distance = np.min([1 - vectors @ c for c in centres], axis=0)
        centres.append(vectors[int(distance.argmax())])
    centres = np.array(centres)
    for _ in range(25):
        assign = np.argmax(vectors @ centres.T, axis=1)
        moved = np.array([vectors[assign == k].mean(axis=0) if np.any(assign == k) else centres[k]
                          for k in range(len(centres))])
        moved /= np.maximum(np.linalg.norm(moved, axis=1, keepdims=True), 1e-9)
        if np.allclose(moved, centres, atol=1e-6):
            break
        centres = moved
    labels = np.full(mask.shape, -1)
    labels[mask] = np.argmax(vectors @ centres.T, axis=1)
    key = direction(135, 45)
    flat_value = np.clip(centres @ key, 0, 1) * 0.8 + 0.1
    image = np.where(mask[..., None], flat_value[np.maximum(labels, 0)][..., None] * np.ones(3), 0.0)
    small_limit = max(4, int(args.fragment * mask.sum()))
    rows, fragment_area = [], 0
    for k in range(len(centres)):
        comp, count = label_components(labels == k)
        sizes = np.bincount(comp.ravel())[1:] if count else np.zeros(0, int)
        small = sizes[sizes < small_limit]
        fragment_area += int(small.sum())
        rows.append({"plane": k, "normal": np.round(centres[k], 3).tolist(),
                     "area_fraction": round(float(np.mean(labels[mask] == k)), 4),
                     "pieces": int(count), "small_pieces": int(small.size)})
    written = write_image(args.out, cc.srgb_encode(image), force=args.force, sources=[args.normals])
    noisy = fragment_area / max(int(mask.sum()), 1)
    found = []
    if noisy > args.max_fragments:
        found.append(finding("WARN", "noisy-planes", f"{noisy:.1%} of the surface sits in plane fragments under "
                             f"{small_limit}px; simplify bumps that do not belong to the structure or strengthen "
                             "the turns that do"))
    return {"normals": str(args.normals), "planes": rows, "fragment_fraction": round(noisy, 4),
            "fragment_limit_px": small_limit, "output": written,
            "findings": found or [finding("PASS", "planes-read", "the surface groups into readable planes")],
            "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- command line
VIEWS = ("filmic", "clip", "reinhard", "aces-fit")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")

    def common(p, report=True):
        p.add_argument("--encoding", choices=("auto", "srgb", "linear"), default="auto",
                       help="auto: .hdr/.npy linear, other files sRGB")
        if report:
            p.add_argument("--report")
            p.add_argument("--force", action="store_true")

    def separation_options(p):
        p.add_argument("--band", type=int, default=6, help="width in pixels of the bands either side of the edge")
        p.add_argument("--sectors", type=int, default=16)
        p.add_argument("--min-separation", type=float, default=0.08, help="Oklab dE review level")

    for name in ("mix", "variants"):
        p = sub.add_parser(name)
        p.add_argument("--pass", dest="passes", action="append", help="name=path, repeat per light pass")
        p.add_argument("--gain", action="append", help="name=stops")
        p.add_argument("--tint", action="append", help="name=#hex, name=3200K or name=D5600K")
        p.add_argument("--mask", help="subject mask (alpha or grey), for shares and separation")
        p.add_argument("--exposure", type=float, default=0.0)
        p.add_argument("--view", choices=VIEWS, default="filmic")
        p.add_argument("--bits", type=int, choices=(8, 16), default=8)
        p.add_argument("--out", required=True)
        if name == "variants":
            p.add_argument("--variant", action="append", help="all, -rim, -rim,-fill, key, key+fill (repeat)")
        separation_options(p)
        common(p)

    p = sub.add_parser("match", help="solve pass gains that reproduce a plate or reference inside a mask")
    p.add_argument("--pass", dest="passes", action="append", help="name=path, repeat per light pass")
    p.add_argument("--gain", action="append", help="name=stops: hold this pass at a known gain instead of solving it")
    p.add_argument("--tint", action="append", help="name=#hex or kelvin applied before solving")
    p.add_argument("--target", required=True, help="the reference to match, in the same space and exposure as the passes")
    p.add_argument("--mask", required=True, help="region to fit: a grey ball, a wall, the subject")
    p.add_argument("--check-mask", help="held-out region, not used for fitting, to test the solution")
    p.add_argument("--per-channel", action="store_true", help="solve a gain per channel, i.e. each light's colour too")
    p.add_argument("--exposure", type=float, default=0.0, help="stops applied to the written preview only")
    p.add_argument("--view", choices=VIEWS, default="filmic")
    p.add_argument("--bits", type=int, choices=(8, 16), default=8)
    p.add_argument("--out", required=True, help="the fitted mix: PNG through --view, or .hdr/.npy scene-linear")
    common(p)

    p = sub.add_parser("separation")
    p.add_argument("--input", required=True)
    p.add_argument("--mask", required=True)
    separation_options(p)
    common(p)

    p = sub.add_parser("depth-edges")
    p.add_argument("--input", required=True)
    p.add_argument("--depth", required=True, help="depth map; larger = farther unless --near-is-high")
    p.add_argument("--near-is-high", action="store_true")
    p.add_argument("--layers", type=int, default=4)
    common(p)

    p = sub.add_parser("contact")
    p.add_argument("--frames", required=True)
    p.add_argument("--masks", required=True, help="folder with one object mask per frame, same order")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--radius", type=int, default=6)
    p.add_argument("--contact", help="0-based frame indices where the object should touch")
    p.add_argument("--release", help="0-based frame indices where it should have left")
    p.add_argument("--min-darkening", type=float, default=0.1)
    common(p)

    p = sub.add_parser("rim-marks")
    p.add_argument("--input", help="beauty frame (with --mask) or a rim pass")
    p.add_argument("--mask")
    p.add_argument("--frames", help="folder of frames instead of --input")
    p.add_argument("--masks", help="folder of masks for --frames")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--band", type=int, default=8, help="edge band the rim is read from, with a mask")
    p.add_argument("--coverage", type=float, default=0.4, help="fraction of the rim kept as marks")
    p.add_argument("--rim-floor", type=float, default=0.25, help="rim strength (0..1) below which there is no rim")
    p.add_argument("--breakup", type=float, default=12.0, help="noise scale in pixels")
    p.add_argument("--irregularity", type=float, default=0.6)
    p.add_argument("--softness", type=float, default=0.05)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--motion", choices=("screen", "boil", "track"), default="track")
    p.add_argument("--boil-every", type=int, default=3)
    p.add_argument("--colour", default="#ffffff", help="#hex or kelvin, e.g. 3200K")
    p.add_argument("--intensity", type=float, default=1.0)
    p.add_argument("--composite", help="also write the frame with the marks added (and a before/after pair)")
    p.add_argument("--view", choices=VIEWS, default="filmic")
    p.add_argument("--out", required=True, help="RGBA marks PNG, or a folder with --frames")
    common(p)

    for name in ("relight", "planes"):
        p = sub.add_parser(name)
        p.add_argument("--normals", required=True)
        p.add_argument("--mask")
        p.add_argument("--green", choices=("up", "down"), default="up", help="down for DirectX-style maps")
        p.add_argument("--normal-encoding", choices=("auto", "zero-one", "unit"), default="auto")
        if name == "relight":
            p.add_argument("--albedo")
            p.add_argument("--grey", type=float, default=0.5, help="albedo when none is given")
            p.add_argument("--rig", default="diagnostic", help="diagnostic, one preset name, or a JSON file")
            p.add_argument("--intended", help="JSON rig for the shot's intended lighting, added to the sheet")
            p.add_argument("--roughness", type=float, default=0.5)
            p.add_argument("--f0", type=float, default=0.04)
            p.add_argument("--exposure", type=float, default=0.0)
            p.add_argument("--view", choices=VIEWS, default="filmic")
            p.add_argument("--background", type=float, default=0.02)
            p.add_argument("--out-dir", required=True)
        else:
            p.add_argument("--planes", type=int, default=8)
            p.add_argument("--fragment", type=float, default=0.002, help="pieces under this share of the "
                           "surface count as fragments")
            p.add_argument("--max-fragments", type=float, default=0.05)
            p.add_argument("--out", required=True)
        common(p)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    handlers = {"mix": mix, "variants": variants, "match": match, "separation": run_separation, "depth-edges": depth_edges,
                "contact": contact, "rim-marks": rim_marks, "relight": relight, "planes": planes}
    if args.command not in handlers:
        parser.error("choose a subcommand, or pass --self-test")
    try:
        if args.command == "rim-marks" and not (args.input or args.frames):
            raise ValueError("rim-marks needs --input or --frames")
        result = handlers[args.command](args)
    except (ValueError, KeyError, FileExistsError, FileNotFoundError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    emit_json(result, args.report, args.force)
    return 0 if result["status"] != "FAIL" else 1


# ---------------------------------------------------------------- self-test
def self_test():
    import tempfile
    # light colour: D65 is the daylight locus at 6504 K; warm Planckian light is red-heavy
    d65 = cc.kelvin_to_linear_srgb(6504, "daylight")
    assert np.allclose(d65 / d65.max(), 1, atol=0.01), d65
    warm = cc.kelvin_to_linear_srgb(3200)
    assert warm[0] > warm[1] > warm[2] and abs(float(warm @ LUMA) - 1) < 1e-3, warm   # LUMA is rounded

    h, w = 96, 128
    yy, xx = np.mgrid[0:h, 0:w]
    disc = (yy - 48) ** 2 + (xx - 64) ** 2 < 30 ** 2
    ring = disc & ~((yy - 48) ** 2 + (xx - 64) ** 2 < 26 ** 2)
    grey = np.full((h, w, 3), 0.18)
    key = grey.copy()                     # subject and background read the same under the key alone
    rim = np.where(ring[..., None], 1.5, 0.0) * np.ones(3)
    fill = np.where(disc[..., None], 0.02, 0.01) * np.ones(3)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name, image in (("key", key), ("rim", rim), ("fill", fill)):
            write_image(root / f"{name}.npy", image)
        write_image(root / "mask.png", disc[..., None] * np.ones(3))
        passes = ["--pass", f"key={root / 'key.npy'}", "--pass", f"rim={root / 'rim.npy'}",
                  "--pass", f"fill={root / 'fill.npy'}"]
        args = build_parser().parse_args(["variants", *passes, "--mask", str(root / "mask.png"),
                                          "--out", str(root / "sheet.png")])
        report = variants(args)
        no_rim = next(r for r in report["variants"] if r["variant"] == "-rim")
        assert no_rim["separation_kept"] < 0.2 and report["status"] == "WARN", no_rim
        args = build_parser().parse_args(["mix", *passes, "--gain", "rim=-1", "--tint", "rim=3200K", "--mask",
                                          str(root / "mask.png"), "--out", str(root / "mix.png")])
        report = mix(args)
        assert report["light_share"]["subject"]["rim"] > report["light_share"]["background"]["rim"]

        # separation: a subject that is lighter than its surround on one side only merges on the other
        half = np.where((disc & (xx > 64))[..., None], 0.6, 0.18) * np.ones(3)
        sep = separation(half, disc, 4, 8)
        assert sep["weakest_sector"]["delta_e_ok"] < 0.02 < max(r["delta_e_ok"] for r in sep["sectors"])
        assert separation_findings(sep, 0.08)

        # depth layers: crisp, contrasty near layer and softer far layers recede; a crisp far layer breaks it
        rng = np.random.default_rng(3)
        texture = rng.random((h, w))
        depth = np.repeat(np.linspace(0, 1, w)[None, :], h, axis=0)
        contrast = 0.4 * (1 - depth) + 0.05
        scene = 0.3 + contrast * (gaussian_blur(texture, 1.0) - 0.5) * 2
        write_image(root / "depth.npy", depth[..., None])
        write_image(root / "layers.png", cc.srgb_encode(np.clip(np.repeat(scene[..., None], 3, -1), 0, 1)))
        args = build_parser().parse_args(["depth-edges", "--input", str(root / "layers.png"), "--depth",
                                          str(root / "depth.npy")])
        assert depth_edges(args)["status"] == "PASS"
        broken = scene.copy()
        broken[:, 100:] = 0.3 + 0.6 * (texture[:, 100:] - 0.5)
        write_image(root / "broken.png", cc.srgb_encode(np.clip(np.repeat(broken[..., None], 3, -1), 0, 1)))
        args.input = str(root / "broken.png")
        assert depth_edges(args)["status"] == "WARN"

        # contact: a box over a lit floor, shadowed only while it touches (frames 1 and 2)
        (root / "frames").mkdir()
        (root / "masks").mkdir()
        for index, (top, shadow) in enumerate(((20, 0.0), (40, 0.6), (40, 0.6), (20, 0.0))):
            frame = np.full((h, w, 3), 0.5)
            box = (yy >= top) & (yy < top + 30) & (xx >= 50) & (xx < 80)
            under = (yy >= top + 30) & (yy < top + 36) & (xx >= 46) & (xx < 84)
            frame[under] *= 1 - shadow
            frame[box] = 0.8
            write_image(root / "frames" / f"f{index}.png", cc.srgb_encode(frame))
            write_image(root / "masks" / f"f{index}.png", box[..., None] * np.ones(3))
        args = build_parser().parse_args(["contact", "--frames", str(root / "frames"), "--masks", str(root / "masks"),
                                          "--contact", "1,2", "--release", "3", "--radius", "4"])
        assert contact(args)["status"] == "PASS"
        args = build_parser().parse_args(["contact", "--frames", str(root / "frames"), "--masks", str(root / "masks"),
                                          "--contact", "0", "--radius", "4"])
        assert contact(args)["status"] == "WARN"

        # rim marks: coverage holds, marks break up, boiling changes the marks only every N frames
        beauty = grey + rim
        write_image(root / "beauty.npy", beauty)
        args = build_parser().parse_args(["rim-marks", "--input", str(root / "beauty.npy"), "--mask", str(root / "mask.png"),
                                          "--coverage", "0.4", "--breakup", "6", "--out", str(root / "marks.png"),
                                          "--composite", str(root / "comp.png")])
        report = rim_marks(args)
        frame0 = report["frames"][0]
        assert abs(frame0["coverage_kept"] - 0.4) < 0.08 and frame0["marks"] >= 3, frame0
        (root / "seq").mkdir()
        (root / "seqmask").mkdir()
        for index in range(6):
            write_image(root / "seq" / f"s{index}.npy", beauty)
            write_image(root / "seqmask" / f"s{index}.png", disc[..., None] * np.ones(3))
        args = build_parser().parse_args(["rim-marks", "--frames", str(root / "seq"), "--masks", str(root / "seqmask"),
                                          "--pattern", "*", "--motion", "boil", "--boil-every", "3", "--breakup", "6",
                                          "--out", str(root / "seqout")])
        changes = [f["change_from_previous"] for f in rim_marks(args)["frames"]][1:]
        assert changes[0] == 0 and changes[1] == 0 and changes[2] > 0.2, changes

        # relighting a sphere: grazing light from the right lights the right half; exposure is fixed
        normals, inside = sphere(64)
        write_image(root / "normals.png", np.where(inside[..., None], (normals + 1) / 2, 0.5), bits=16)
        args = build_parser().parse_args(["relight", "--normals", str(root / "normals.png"), "--out-dir",
                                          str(root / "relit")])
        report = relight(args)
        assert (root / "relit" / "relight_sheet.png").exists() and len(report["rigs"]) == len(DIAGNOSTIC_RIG)
        side = shade(normals, np.full((64, 64, 3), 0.5), DIAGNOSTIC_RIG["grazing-side"])
        y_side = luminance(side)
        assert y_side[inside & (np.mgrid[0:64, 0:64][1] > 40)].mean() > 5 * y_side[inside & (np.mgrid[0:64, 0:64][1] < 24)].mean()
        rows = {r["rig"]: r for r in report["rigs"]}
        assert rows["high-key"]["grey_ball_mean"] > rows["low-key"]["grey_ball_mean"]

        # match: key, fill and rim passes rendered on a sphere, and a reference lit by known gains with a blue fill.
        # Fitted on the left half, the solve recovers the gains in stops and the fill's colour and holds on the right
        # half; a pass held at a known gain stays put; an extra light the reference lacks is reported unused; two
        # identical passes are reported as indistinguishable
        grey_albedo = np.full((64, 64, 3), 0.5)
        lights = {"key": [{"type": "directional", "azimuth": 30, "elevation": 40, "softness": 5}],
                  "fill": [{"type": "directional", "azimuth": 200, "elevation": 20, "softness": 20}],
                  "rim": [{"type": "directional", "azimuth": 90, "elevation": -20, "softness": 3}],
                  "practical": [{"type": "directional", "azimuth": 270, "elevation": 10, "softness": 10}]}
        rendered = {n: np.where(inside[..., None], shade(normals, grey_albedo, rig), 0.0) for n, rig in lights.items()}
        for n, image in rendered.items():
            write_image(root / f"p_{n}.npy", image)
        write_image(root / "p_key2.npy", rendered["key"])
        blue = np.array([0.6, 0.85, 1.6])
        write_image(root / "reference.npy", 2 ** 0.5 * rendered["key"] + 2 ** -1.5 * rendered["fill"] * blue
                    + 2 ** -1 * rendered["rim"])
        column = np.mgrid[0:64, 0:64][1]
        write_image(root / "left.png", (inside & (column < 40))[..., None] * np.ones(3))
        write_image(root / "right.png", (inside & (column >= 40))[..., None] * np.ones(3))

        def solve(*names, extra=()):
            argv = ["match", "--target", str(root / "reference.npy"), "--mask", str(root / "left.png"),
                    "--check-mask", str(root / "right.png"), "--out", str(root / "matched.npy"), "--force", *extra]
            for n in names:
                argv += ["--pass", f"{n}={root / f'p_{n}.npy'}"]
            return match(build_parser().parse_args(argv))

        report = solve("key", "fill", "rim", extra=["--per-channel"])
        got = report["solved"]
        assert abs(got["key"]["gain_stops"] - 0.5) < 0.01 and abs(got["rim"]["gain_stops"] + 1) < 0.01, got
        assert abs(got["fill"]["gain_stops"] - (-1.5 + math.log2(float(blue @ LUMA)))) < 0.01, got
        assert abs(got["fill"]["gain_rgb"][2] / got["fill"]["gain_rgb"][0] - 1.6 / 0.6) < 0.01, got
        assert report["status"] == "PASS" and report["check_mean_delta_e_ok"] < 0.002, report
        held = solve("key", "fill", "rim", extra=["--gain", "key=0.5", "--per-channel"])
        assert held["held"] == {"key": 0.5} and "key" not in held["solved"] and held["status"] == "PASS", held
        assert abs(held["solved"]["rim"]["gain_stops"] + 1) < 0.01, held["solved"]
        missing = solve("key", "rim")                                  # no fill pass, so the match cannot close
        assert "poor-fit" in {f["code"] for f in missing["findings"]}, missing
        unused = solve("key", "fill", "rim", "practical", extra=["--per-channel"])
        assert unused["solved"]["practical"]["gain_stops"] is None and \
            "unused-pass" in {f["code"] for f in unused["findings"]}, unused["solved"]
        twins = solve("key", "key2", "fill", "rim", extra=["--per-channel"])
        assert "ambiguous-lights" in {f["code"] for f in twins["findings"]} and \
            set(twins["most_similar_passes"]["passes"]) == {"key", "key2"}, twins

        # planes: three faces of a box read as three planes; a bumpy surface fragments
        faces = np.zeros((h, w, 3))
        faces[:, :40] = [-0.6, 0.0, 0.8]
        faces[:, 40:90] = [0.0, 0.0, 1.0]
        faces[:, 90:] = [0.6, 0.0, 0.8]
        write_image(root / "faces.png", (faces + 1) / 2, bits=16)
        args = build_parser().parse_args(["planes", "--normals", str(root / "faces.png"), "--planes", "3",
                                          "--out", str(root / "planes.png")])
        report = planes(args)
        assert report["status"] == "PASS" and sorted(p["area_fraction"] for p in report["planes"])[0] > 0.25, report
        bumpy = faces + np.stack([rng.normal(0, 0.35, (h, w)), rng.normal(0, 0.35, (h, w)), np.zeros((h, w))], -1)
        bumpy /= np.linalg.norm(bumpy, axis=-1, keepdims=True)
        write_image(root / "bumpy.png", (bumpy + 1) / 2, bits=16)
        args = build_parser().parse_args(["planes", "--normals", str(root / "bumpy.png"), "--planes", "6",
                                          "--out", str(root / "bumpy_planes.png")])
        assert planes(args)["status"] == "WARN"
    print("light_pass_mix self-test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
