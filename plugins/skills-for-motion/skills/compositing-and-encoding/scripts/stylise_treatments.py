#!/usr/bin/env python3
"""Stylised image treatments that behave like the media they imitate, with the checks that keep them readable: hatching
that follows form and light, pigment mixing, colour-plate separation with misregistration, contour stamps, halftone screens,
selective painterly filtering and scanline and phosphor looks.

Subcommands:
  hatch      line shading from an image: tone sets how many hatch layers are active (cross-hatching as it darkens), the line
             direction follows a flow field (constant, an authored angle image, or the image's own form from its structure
             tensor) and the pattern can be anchored to a surface coordinate map so lines stay on the object while it moves.
  pigment    composite layers or mix colours the way pigments mix (Kubelka-Munk single-constant, or transparent ink
             transmission) instead of adding light; reports what additive mixing would have produced for comparison.
  separate   split an image into colour plates (CMYK, RGB or luma bands), offset each by a chosen misregistration, optionally
             scaled by a depth map, and protect thin text, small faces and a mask from the offset; reports what was protected
             and how much the picture opened up.
  stamps     scatter stamps (discs, blobs, squares) around a matte's visible contour with controlled density, spread, size,
             inside/outside split and per-point density map; writes the stamp list so it can be adjusted and re-rendered.
  halftone   an amplitude-modulated screen (round, ellipse, line, square) at an angle and period, whose dot area equals the
             ink amount, in one ink or as four CMYK screens at the standard angles.
  kuwahara   edge-preserving painterly smoothing (four-window Kuwahara), applied selectively by a mask or depth map, with a
             check of how many edges survive inside and outside the region.
  scanlines  scanline beams, aperture-grille or shadow-mask pixel structure, bloom and phosphor persistence over a sequence,
             with warnings for non-integer line pitch, interlace flicker and lost letter cores.

Usage:
  stylise_treatments.py hatch --input shaded.png --out hatch.png [--spacing 6] [--width 1.4] [--layers 3] [--angle 45]
      [--cross 60] [--flow-from structure|gradient | --flow angle.png] [--flow-bins 12] [--coords uv.png --coords-scale 64]
      [--ink "#1a1a1a"] [--paper "#f4efe6"]
  stylise_treatments.py pigment (--layers a.png b.png ... | --mix "#ffd400:0.5,#0033cc:0.5") [--out mix.png]
      [--space km|ink|rgb] [--paper "#f2ede4"]
  stylise_treatments.py separate --input art.png --out-dir plates/ [--plates cmyk|rgb|luma:3]
      [--offsets "c:2,-1;m:-2,1;y:0,2;k:0,0"] [--depth depth.png --depth-gain 3] [--protect-thin 3] [--protect mask.png]
  stylise_treatments.py stamps --matte alpha.png --out stamps.png [--list stamps.json | --from-list stamps.json]
      [--density 0.25] [--spread 5] [--size 2,6] [--shape disc|blob|square] [--inside 0.2] [--seed 1] [--colour "#hex"]
  stylise_treatments.py halftone --input image.png --out ht.png [--period 8] [--angle 45] [--shape round] [--mode lum|cmyk]
  stylise_treatments.py kuwahara --input image.png --out out.png [--radius 4] [--region mask.png --feather 3]
      [--depth depth.png --near 0.3 --far 0.7] [--sheet compare.png]
  stylise_treatments.py scanlines --input image.png --out out.png [--pitch 3] [--beam 0.3] [--floor 0.15]
      [--mask none|grille|shadow] [--bloom 0.1]
  stylise_treatments.py scanlines --frames dir/ --out-dir crt/ [--persistence 1.5] [--interlace] [--fps 30]
  stylise_treatments.py --self-test
Every write refuses to replace an existing file without --force and never writes over an input. Treatments run in linear light
unless noted. Requires numpy, Pillow and scipy; a missing module is NOT RUN.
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

import _comp_core as cc  # noqa: E402
from _comp_io import (emit_json, finding, finite, list_frames, overall, parse_floats, parse_hex, read_image,  # noqa: E402
                      write_image, write_text)

TOOL = "stylise_treatments"


# ---------------------------------------------------------------- shared
def load_assoc(path):
    """Associated linear RGB and alpha of an image file (sRGB straight codes in, as authored)."""
    import alpha_composite as ac
    lin, alpha, _ = ac.load_layer(path, "straight", "auto")
    return lin, alpha


def luma_encoded(path_or_arrays, alpha_mode=None):
    lin, alpha = path_or_arrays
    straight = cc.unpremultiply(lin, alpha)
    return cc.srgb_encode(np.clip(straight, 0, None)) @ cc.LUMA_709


def hex_lin(text):
    return cc.srgb_decode(np.asarray(parse_hex(text)[0]))


def save_straight(path, colour_lin, alpha, bits, force, sources):
    """Write linear straight colour and alpha as an sRGB PNG; alpha is dropped when it is 1 everywhere."""
    a = np.clip(alpha, 0, 1)
    coded = cc.srgb_encode(np.clip(colour_lin, 0, 1))
    arr = coded if a.min() >= 1.0 - 1e-9 else np.concatenate([coded, a[..., None]], -1)
    write_image(path, arr, bits=16 if str(bits) == "16" else 8, force=force, sources=sources)
    return str(path)


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- hatch
def structure_orientation(luma, sigma_grad=1.0, sigma_int=3.0):
    """Dominant gradient orientation (radians, x right, y down) from the smoothed structure tensor."""
    g = cc.gaussian(luma, sigma_grad)
    gy, gx = np.gradient(g)
    jxx, jxy, jyy = (cc.gaussian(gx * gx, sigma_int), cc.gaussian(gx * gy, sigma_int), cc.gaussian(gy * gy, sigma_int))
    return 0.5 * np.arctan2(2 * jxy, jxx - jyy), np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / np.maximum(jxx + jyy, 1e-12)


def stripe_coverage(px, py, angle, spacing, width):
    """Antialiased parallel lines of the given width and spacing running in direction `angle`: the signed distance to the
    nearest line centre ramps over one pixel."""
    s = (-px * np.sin(angle) + py * np.cos(angle)) / spacing
    dist = np.abs((s + 0.5) % 1.0 - 0.5) * spacing
    return np.clip(width / 2.0 + 0.5 - dist, 0, 1)


def cmd_hatch(args):
    lin, alpha = load_assoc(args.input)
    h, w = alpha.shape
    tone = np.clip(luma_encoded((lin, alpha)), 0, 1) ** finite(args.tone_gamma, "tone-gamma", 0.1, 10)
    spacing, width = finite(args.spacing, "spacing", 1.0), finite(args.width, "width", 0.1)
    layers = int(args.layers)
    if not 1 <= layers <= 6:
        raise ValueError("--layers must be 1..6")
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    findings = []
    if args.coords:
        c, _ = read_image(args.coords)
        if c.ndim != 3 or c.shape[-1] < 2 or c.shape[:2] != (h, w):
            raise ValueError("--coords must be an image of the same size whose first two channels are u and v")
        scale = finite(args.coords_scale, "coords-scale", 1e-6)
        px, py = c[..., 0] * scale, c[..., 1] * scale
        anchor = "surface coordinates"
    else:
        px, py, anchor = xx, yy, "screen"
    if args.flow:
        fa, _ = read_image(args.flow)
        base = np.pi * cc.to_grey(fa)                                  # angle image: black 0, white 180 degrees
        flow = "angle image"
    elif args.flow_from:
        theta, coherence = structure_orientation(tone)
        base = theta + (np.pi / 2 if args.flow_from == "structure" else 0.0)    # along isophotes, or across them
        flow = f"{args.flow_from} of the image"
        if float(np.median(coherence)) < 0.05:
            findings.append(finding("WARN", "weak-flow", "the image has little structure to follow, so the direction field is noisy; "
                                    "give --flow or a constant --angle"))
    else:
        base, flow = np.full((h, w), math.radians(finite(args.angle, "angle"))), "constant angle"
    bins = max(1, int(args.flow_bins))
    cross = math.radians(finite(args.cross, "cross"))
    bin_idx = np.round((base % np.pi) / (np.pi / bins)).astype(int) % bins
    soft = 0.04
    union = np.zeros((h, w))
    shares = []
    for layer in range(layers):
        thr = (layers - layer) / (layers + 1.0)
        active = smoothstep((thr - tone) / soft + 0.5)
        wl = width * (0.7 + 0.6 * np.clip((thr - tone) / max(thr, 1e-6), 0, 1)) if args.vary_width else width
        cov = np.zeros((h, w))
        for b in range(bins):
            sel = bin_idx == b
            if sel.any():
                cov = np.where(sel, stripe_coverage(px, py, b * np.pi / bins + layer * cross, spacing, wl if np.isscalar(wl) else wl), cov)
        union = 1 - (1 - union) * (1 - active * cov)
        shares.append(round(float(np.mean(active > 0.5)), 4))
    ink = hex_lin(args.ink)
    cover = np.clip(union * alpha, 0, 1)
    if args.paper == "transparent":
        out_rgb, out_a = np.broadcast_to(ink, (h, w, 3)), cover
    else:
        paper = hex_lin(args.paper)
        out_rgb, out_a = ink * cover[..., None] + paper * (1 - cover[..., None]), np.ones((h, w))
    path = save_straight(args.out, out_rgb, out_a, args.bits, args.force, [args.input] + ([args.coords] if args.coords else []))
    findings.append(finding("PASS", "judge-moving", "judge hatching in motion: lines anchored to the screen swim over a moving "
                            "surface; anchor them to surface coordinates with --coords" if anchor == "screen" else
                            "lines are anchored to the supplied surface coordinates, so they travel with the surface"))
    return {"tool": TOOL, "operation": "hatch", "output": path, "spacing_px": spacing, "width_px": width, "layers": layers,
            "layer_area_share_active": shares, "orientation": flow, "direction_bins": bins, "anchor": anchor,
            "mean_ink_coverage": round(float(cover.mean()), 5), "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- pigment
def km_ks(r):
    r = np.clip(r, 1e-4, 1.0)
    return (1 - r) ** 2 / (2 * r)


def km_reflectance(ks):
    return 1 + ks - np.sqrt(ks * ks + 2 * ks)


def mix_colours(colours, weights, space, paper=None):
    """Mix solid colours (linear RGB) by weights. km: add absorption/scattering (K/S) in proportion; ink: transmittances
    multiply (each colour is a filter); rgb: weighted mean of linear light."""
    w = np.asarray(weights, dtype=np.float64)
    w = w / w.sum()
    cols = np.asarray(colours, dtype=np.float64)
    if space == "km":
        return km_reflectance((w[:, None] * km_ks(cols)).sum(0))
    if space == "ink":
        return np.prod(cols ** w[:, None], axis=0)          # weighted geometric mean: Beer-Lambert densities add
    if space == "rgb":
        return (w[:, None] * cols).sum(0)
    raise ValueError("space must be km, ink or rgb")


def cmd_pigment(args):
    findings = []
    if args.mix:
        pairs = []
        for item in args.mix.split(","):
            c, _, wt = item.partition(":")
            pairs.append((hex_lin(c.strip()), float(wt) if wt else 1.0))
        cols, wts = [p[0] for p in pairs], [p[1] for p in pairs]
        res = {sp: mix_colours(cols, wts, sp) for sp in ("km", "ink", "rgb")}
        chosen = res[args.space]
        report = {"tool": TOOL, "operation": "pigment", "mode": "mix", "space": args.space,
                  "result_hex": {sp: "#" + "".join(f"{int(round(float(v) * 255)):02x}" for v in cc.srgb_encode(np.clip(r, 0, 1))) for sp, r in res.items()},
                  "result_linear": {sp: [round(float(v), 6) for v in r] for sp, r in res.items()},
                  "max_channel_difference_pigment_vs_additive": round(float(np.abs(res["km"] - res["rgb"]).max()), 5)}
        if report["max_channel_difference_pigment_vs_additive"] > 0.05:
            findings.append(finding("WARN", "additive-differs", "additive light gives a visibly different mixture from pigment; "
                                    "use the pigment result for ink and paint layers"))
        if args.out:
            h, w = 32, 96
            panel = np.concatenate([np.broadcast_to(cc.srgb_encode(np.clip(res[sp], 0, 1)), (h, w // 3, 3)) for sp in ("km", "ink", "rgb")], 1)
            write_image(args.out, panel, force=args.force)
            report["swatches"] = "left to right: km, ink, additive rgb"
        report.update(findings=findings, status=overall(findings))
        return report
    if not args.layers:
        raise ValueError("give --layers or --mix")
    paper = hex_lin(args.paper)
    layers = [load_assoc(p) for p in args.layers]
    h, w = layers[0][1].shape
    if any(a.shape != (h, w) for _, a in layers):
        raise ValueError("layers must be the same size")
    out_straight = {}
    for space in ("km", "ink", "rgb"):
        canvas = np.broadcast_to(paper, (h, w, 3)).copy()
        for lin, a in layers:
            colour = cc.unpremultiply(lin, a)
            if space == "km":
                ks = km_ks(canvas) * (1 - a[..., None]) + km_ks(colour) * a[..., None]
                canvas = km_reflectance(ks)
            elif space == "ink":
                canvas = canvas * (1 - a[..., None] * (1 - colour))
            else:
                canvas = canvas * (1 - a[..., None]) + colour * a[..., None]
        out_straight[space] = canvas
    mine = out_straight[args.space]
    diff = float(np.abs(out_straight["km"] - out_straight["rgb"]).max())
    path = None
    if args.out:
        path = save_straight(args.out, mine, np.ones((h, w)), args.bits, args.force, args.layers)
    if diff > 0.05:
        findings.append(finding("WARN", "additive-differs", "additive light would give a visibly different colour where layers overlap",
                                max_channel_difference=round(diff, 4)))
    findings.append(finding("PASS", "check-overlaps", "view the overlaps: pigment mixing darkens and shifts hue (blue over yellow makes "
                            "green); additive mixing lightens"))
    return {"tool": TOOL, "operation": "pigment", "mode": "layers", "space": args.space, "output": path, "layers": len(layers),
            "max_channel_difference_pigment_vs_additive": round(diff, 5), "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- separate
def to_plates(coded, kind):
    """Plates from encoded RGB in 0..1. cmyk: K = 1 - max, then C, M, Y from the remainder."""
    if kind == "rgb":
        return {"r": coded[..., 0], "g": coded[..., 1], "b": coded[..., 2]}
    if kind == "cmyk":
        k = 1 - coded.max(-1)
        d = np.maximum(1 - k, 1e-9)
        return {"c": (1 - coded[..., 0] - k) / d, "m": (1 - coded[..., 1] - k) / d, "y": (1 - coded[..., 2] - k) / d, "k": k}
    if kind.startswith("luma:"):
        n = int(kind.split(":")[1])
        lum = coded @ cc.LUMA_709
        edges = np.linspace(0, 1, n + 1)
        return {f"band{i + 1}": ((lum >= edges[i]) & (lum < edges[i + 1] + (1e-9 if i == n - 1 else 0))).astype(np.float64) * (1 - lum) for i in range(n)}
    raise ValueError("plates must be cmyk, rgb or luma:N")


def from_plates(plates, kind, lum_src=None):
    if kind == "rgb":
        return np.stack([plates["r"], plates["g"], plates["b"]], -1)
    if kind == "cmyk":
        k = plates["k"]
        return np.stack([(1 - plates["c"]) * (1 - k), (1 - plates["m"]) * (1 - k), (1 - plates["y"]) * (1 - k)], -1)
    lum = 1 - sum(plates.values())
    return np.repeat(lum[..., None], 3, -1)


def thin_feature_mask(luma, size):
    """Dark features narrower than `size` pixels (strokes, small type): black top-hat of the luma by a square element."""
    from scipy.ndimage import grey_closing
    closed = grey_closing(luma, size=(size, size), mode="nearest")
    return (closed - luma) > 0.15


def cmd_separate(args):
    lin, alpha = load_assoc(args.input)
    h, w = alpha.shape
    coded = np.clip(cc.srgb_encode(cc.unpremultiply(lin, alpha)), 0, 1)
    if alpha.min() < 1.0:
        coded = coded * alpha[..., None] + (1 - alpha[..., None])               # separate over white paper
    plates = to_plates(coded, args.plates)
    offsets = {}
    for item in [s for s in (args.offsets or "").split(";") if s.strip()]:
        name, _, xy = item.partition(":")
        vx, vy = parse_floats(xy, "offset", 2)
        offsets[name.strip()] = (vx, vy)
    unknown = [n for n in offsets if n not in plates]
    if unknown:
        raise ValueError(f"offsets name plates that do not exist: {unknown}; the plates are {list(plates)}")
    depth_gain = finite(args.depth_gain, "depth-gain")
    depth = None
    if args.depth:
        d, _ = read_image(args.depth)
        depth = cc.to_grey(d) - finite(args.depth_focus, "depth-focus")
    protect = np.zeros((h, w))
    if args.protect_thin:
        protect = np.maximum(protect, thin_feature_mask(coded @ cc.LUMA_709, int(args.protect_thin)).astype(np.float64))
    if args.protect:
        m, _ = read_image(args.protect)
        protect = np.maximum(protect, cc.mask_from(m, "luma" if m.ndim == 3 and m.shape[-1] < 4 else "auto"))
    protect = cc.gaussian(protect, finite(args.protect_feather, "protect-feather", 0)) if args.protect_feather else protect
    protect = np.clip(protect, 0, 1)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    out_dir = Path(args.out_dir)
    moved = {}
    max_off = 0.0
    for name, plane in plates.items():
        dx, dy = offsets.get(name, (0.0, 0.0))
        if depth is not None:
            ox, oy = dx * (1 + depth_gain * depth), dy * (1 + depth_gain * depth)
        else:
            ox, oy = np.full((h, w), dx), np.full((h, w), dy)
        max_off = max(max_off, float(np.max(np.hypot(ox, oy))))
        shifted = cc.sample(plane, xx - ox, yy - oy, order=1, boundary="edge")
        moved[name] = shifted * (1 - protect) + plane * protect
        write_image(out_dir / f"plate_{name}.png", np.repeat(moved[name][..., None], 3, -1), bits=16 if str(args.bits) == "16" else 8, force=args.force, sources=[args.input])
    recombined = np.clip(from_plates(moved, args.plates), 0, 1)
    original_back = np.clip(from_plates(plates, args.plates), 0, 1)
    out_path = save_straight(args.recombine, cc.srgb_decode(recombined), np.ones((h, w)), args.bits, args.force, [args.input]) if args.recombine else None
    lum_o, lum_r = original_back @ cc.LUMA_709, recombined @ cc.LUMA_709
    gaps = float(np.mean((lum_r - lum_o) > 0.1))
    thin = thin_feature_mask(coded @ cc.LUMA_709, max(int(args.protect_thin or 3), 3))
    kept = float(np.mean(np.abs(lum_r - lum_o)[thin] < 0.05)) if thin.any() else 1.0
    findings = []
    if gaps > 0.02:
        findings.append(finding("WARN", "paper-gaps", "plate offsets open light gaps between shapes over more than 2 percent of the "
                                "picture; reduce the offset or overprint (trap) the plates", share=round(gaps, 4)))
    if thin.any() and kept < 0.9 and not args.protect_thin and not args.protect:
        findings.append(finding("WARN", "thin-features-damaged", "thin strokes or small type no longer match their original after the "
                                "offset; protect them with --protect-thin or --protect", kept=round(kept, 4)))
    if (protect > 0.5).any():
        findings.append(finding("PASS", "protected", "protected pixels keep their original registration"))
    return {"tool": TOOL, "operation": "separate", "plates": list(plates), "plate_files": [f"plate_{n}.png" for n in plates],
            "recombined": out_path, "max_offset_px": round(max_off, 4), "protected_share": round(float(np.mean(protect > 0.5)), 5),
            "paper_gap_share": round(gaps, 5), "thin_feature_pixels_kept": round(kept, 4), "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- stamps
def contour_points(matte, step=1.0):
    """Points spaced `step` pixels apart along the 0.5 level of a matte, their unit normals (smoothed over three steps each
    way, because marching-squares segments are jagged) and the contour's true length."""
    import mask_morphology as mm
    pts, nrm, total = [], [], 0.0
    for poly in mm.marching_squares(matte, 0.5, 8):
        poly = np.asarray(poly, dtype=np.float64)
        if len(poly) < 3:
            continue
        closed = np.vstack([poly, poly[:1]])
        seg = np.diff(closed, axis=0)
        lengths = np.hypot(seg[:, 0], seg[:, 1])
        cum = np.concatenate([[0.0], np.cumsum(lengths)])
        length = float(cum[-1])
        total += length
        n = max(int(round(length / step)), 3)
        s = np.arange(n) * (length / n)
        x, y = np.interp(s, cum, closed[:, 0]), np.interp(s, cum, closed[:, 1])
        p = np.stack([x, y], 1)
        tangent = np.roll(p, -3, axis=0) - np.roll(p, 3, axis=0)
        tangent /= np.maximum(np.hypot(tangent[:, 0], tangent[:, 1]), 1e-12)[:, None]
        pts.append(p)
        nrm.append(np.stack([tangent[:, 1], -tangent[:, 0]], 1))
    if not pts:
        return np.zeros((0, 2)), np.zeros((0, 2)), 0.0
    return np.concatenate(pts), np.concatenate(nrm), total


def outward_sign(matte, pts, nrm):
    """+1 where the normal points to lower matte values (out of the shape), -1 otherwise."""
    probe = pts + nrm * 1.5
    v = cc.sample(matte, probe[:, 0], probe[:, 1], order=1, boundary="edge")
    v0 = cc.sample(matte, pts[:, 0] - nrm[:, 0] * 1.5, pts[:, 1] - nrm[:, 1] * 1.5, order=1, boundary="edge")
    return np.where(v < v0, 1.0, -1.0)


def render_stamps(stamps, shape_hw, shape, aa=True):
    h, w = shape_hw
    cov = np.zeros((h, w))
    colour = np.zeros((h, w, 3))
    for s in stamps:
        x, y, r = s["x"], s["y"], s["radius"]
        x0, x1, y0, y1 = int(max(0, x - r - 2)), int(min(w, x + r + 3)), int(max(0, y - r - 2)), int(min(h, y + r + 3))
        if x0 >= x1 or y0 >= y1:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float64)
        dx, dy = xx - x, yy - y
        if shape == "square":
            c, sn = math.cos(s["rotation"]), math.sin(s["rotation"])
            u, v = c * dx + sn * dy, -sn * dx + c * dy
            sd = r - np.maximum(np.abs(u), np.abs(v))
        elif shape == "blob":
            ang = np.arctan2(dy, dx)
            rr = r * (1 + 0.25 * np.sin(3 * ang + s["rotation"]) + 0.12 * np.sin(5 * ang + 2 * s["rotation"]))
            sd = rr - np.hypot(dx, dy)
        else:
            sd = r - np.hypot(dx, dy)
        a = np.clip(sd + 0.5, 0, 1) * s.get("opacity", 1.0)
        col = np.asarray(s["colour"])
        region = (slice(y0, y1), slice(x0, x1))
        colour[region] = col * a[..., None] + colour[region] * (1 - a[..., None])
        cov[region] = a + cov[region] * (1 - a)
    return colour, cov


def cmd_stamps(args):
    matte_img, _ = read_image(args.matte)
    matte = cc.mask_from(matte_img, "auto")
    h, w = matte.shape
    findings = []
    if args.from_list:
        data = json.loads(Path(args.from_list).read_text(encoding="utf-8"))
        stamps = data["stamps"]
        for s in stamps:
            s["radius"] *= finite(args.scale, "scale", 1e-3)
            s["opacity"] = s.get("opacity", 1.0) * finite(args.opacity, "opacity", 0, 1)
        shape = data.get("shape", args.shape)
        contour_len = data.get("contour_length_px")
    else:
        pts, nrm, contour_len = contour_points(matte)
        if not len(pts):
            raise ValueError("the matte has no contour at 0.5")
        rng = np.random.default_rng(int(args.seed))
        density = finite(args.density, "density", 0, 5)
        weights = np.ones(len(pts))
        if args.density_map:
            dm, _ = read_image(args.density_map)
            dmap = cc.to_grey(dm)
            weights = cc.sample(dmap, pts[:, 0], pts[:, 1], order=1, boundary="edge")
        n = int(round(density * len(pts) * float(weights.mean())))
        p = weights / weights.sum()
        idx = rng.choice(len(pts), size=n, replace=True, p=p) if n else np.array([], dtype=int)
        spread = finite(args.spread, "spread", 0)
        smin, smax = parse_floats(args.size, "size", 2)
        sign = outward_sign(matte, pts, nrm)
        inside = finite(args.inside, "inside", 0, 1)
        stamps = []
        colour_img = None
        if args.colour_from:
            colour_img, _ = read_image(args.colour_from)
        fixed = hex_lin(args.colour) if args.colour else None
        for i in idx:
            dist = abs(rng.normal(0, spread))
            side = 1.0 if rng.random() >= inside else -1.0
            pos = pts[i] + nrm[i] * sign[i] * side * dist
            if colour_img is not None:
                col = cc.srgb_decode(cc.sample(colour_img[..., :3], np.array([pos[0]]), np.array([pos[1]]), order=1, boundary="edge")[0])
            else:
                col = fixed if fixed is not None else np.zeros(3)
            stamps.append({"x": float(pos[0]), "y": float(pos[1]), "radius": float(rng.uniform(smin, smax)), "rotation": float(rng.uniform(0, math.pi)),
                           "colour": [float(v) for v in col], "side": "outside" if side > 0 else "inside", "distance_px": float(dist), "opacity": 1.0})
        shape = args.shape
    colour, cov = render_stamps(stamps, (h, w), shape)
    straight = cc.unpremultiply(colour, cov)
    path = save_straight(args.out, straight, cov, args.bits, args.force, [args.matte])
    listed = None
    if args.list and not args.from_list:
        listed = str(args.list)
        write_text(args.list, json.dumps({"shape": shape, "contour_length_px": contour_len, "seed": int(args.seed),
                                          "stamps": stamps}, indent=1) + "\n", args.force, [args.matte])
    if len(stamps) > 4000:
        findings.append(finding("WARN", "many-stamps", "thousands of stamps cost render time and read as noise; lower --density or "
                                "raise --size", count=len(stamps)))
    if stamps and np.mean([s["distance_px"] for s in stamps]) > 0 and cov.max() == 0:
        findings.append(finding("WARN", "nothing-drawn", "no stamp fell inside the frame"))
    findings.append(finding("PASS", "adjust-downstream", "the stamp list is the downstream adjustment path: change count, size or "
                            "opacity there and re-render with --from-list"))
    return {"tool": TOOL, "operation": "stamps", "output": path, "list": listed, "stamps": len(stamps), "contour_length_px": contour_len,
            "stamps_per_contour_px": round(len(stamps) / contour_len, 4) if contour_len else None,
            "outside_share": round(float(np.mean([s["side"] == "outside" for s in stamps])), 4) if stamps else None,
            "mean_distance_px": round(float(np.mean([s["distance_px"] for s in stamps])), 4) if stamps else None, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- halftone
SPOTS = {"round": lambda u, v: np.hypot(u - 0.5, v - 0.5), "ellipse": lambda u, v: np.hypot((u - 0.5) * 0.7, (v - 0.5) * 1.3),
         "line": lambda u, v: np.abs(v - 0.5), "square": lambda u, v: np.maximum(np.abs(u - 0.5), np.abs(v - 0.5))}


def threshold_table(shape, n=128):
    """Per-cell threshold map T(u, v) in 0..1 whose area below any level a is exactly a (the rank of the spot function)."""
    u, v = np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(n) + 0.5) / n)
    s = SPOTS[shape](u, v)
    order = np.argsort(s.ravel(), kind="stable")
    t = np.empty(s.size)
    t[order] = (np.arange(s.size) + 0.5) / s.size
    return t.reshape(n, n)


def halftone_ink(amount, shape, period, angle_deg, h, w, table=None, origin=(0.0, 0.0), supersample=3):
    """Ink coverage 0..1 of a screen whose dot area equals `amount` (HxW in 0..1): each pixel is sampled on a
    supersample x supersample grid and a sample is ink where the amount exceeds the cell's threshold there, so the mean
    coverage equals the amount (a one-pixel antialiasing ramp would inflate small dots)."""
    from scipy.ndimage import map_coordinates
    table = threshold_table(shape) if table is None else table
    n = table.shape[0]
    padded = np.pad(table, 1, mode="wrap")
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    s = max(1, int(supersample))
    count = s * s
    acc = np.zeros((h, w))
    shift = np.random.default_rng(20260).random((2, h, w))
    for k in range(count):
        # low-discrepancy (R2) sample positions inside the pixel, each pixel's pattern shifted by a fixed random amount
        # (Cranley-Patterson rotation): a regular pattern repeats in every cell of an axis-aligned screen and biases its
        # dot size, the shift removes the bias and leaves only a static grain at dot edges
        ox = (0.5 + (k + 1) * 0.7548776662466927 + shift[0]) % 1.0 - 0.5
        oy = (0.5 + (k + 1) * 0.5698402909980532 + shift[1]) % 1.0 - 0.5
        x, y = xx + ox - origin[0], yy + oy - origin[1]
        u, v = (x * ca + y * sa) / period, (-x * sa + y * ca) / period
        fu, fv = (u % 1.0) * n - 0.5, (v % 1.0) * n - 0.5
        t = map_coordinates(padded, [fv.ravel() + 1, fu.ravel() + 1], order=1, mode="nearest").reshape(h, w)
        acc += amount > t
    return acc / count

CMYK_ANGLES = {"c": 15.0, "m": 75.0, "y": 0.0, "k": 45.0}


def cmd_halftone(args):
    lin, alpha = load_assoc(args.input)
    h, w = alpha.shape
    period = finite(args.period, "period", 2.0)
    if args.shape not in SPOTS:
        raise ValueError(f"shape must be one of {list(SPOTS)}")
    table = threshold_table(args.shape)
    findings = []
    paper = hex_lin(args.paper)
    ink = hex_lin(args.ink)
    gain = finite(args.gain, "gain", 0.1, 4)
    if args.mode == "lum":
        # Murray-Davies: reflectance is the area-weighted mean of paper and ink, so the dot area is the linear darkness
        r = np.clip(cc.luminance(cc.unpremultiply(lin, alpha)), 0, 1)
        rp, ri = float(cc.luminance(paper)), float(cc.luminance(ink))
        amount = np.clip((rp - r) / max(rp - ri, 1e-9), 0, 1) ** (1.0 / gain)
        cover = halftone_ink(amount, args.shape, period, finite(args.angle, "angle"), h, w, table, supersample=int(args.supersample))
        rgb = ink * cover[..., None] + paper * (1 - cover[..., None])
        mean_area = float(cover.mean())
    else:
        coded = np.clip(cc.srgb_encode(cc.unpremultiply(lin, alpha)), 0, 1)
        plates = to_plates(coded, "cmyk")
        rgb_ink = {"c": np.array([0.0, 0.52, 0.83]), "m": np.array([0.9, 0.0, 0.45]), "y": np.array([1.0, 0.9, 0.0]), "k": np.array([0.02, 0.02, 0.02])}
        out = np.broadcast_to(paper, (h, w, 3)).copy()
        mean_area = {}
        for name, plane in plates.items():
            cover = halftone_ink(np.clip(plane, 0, 1), args.shape, period, CMYK_ANGLES[name], h, w, table, supersample=int(args.supersample))
            out = out * (1 - cover[..., None] * (1 - cc.srgb_decode(rgb_ink[name])))        # transparent ink: subtractive
            mean_area[name] = round(float(cover.mean()), 4)
        rgb = out
    path = save_straight(args.out, rgb, alpha, args.bits, args.force, [args.input])
    if period < 3.0:
        findings.append(finding("WARN", "fine-screen", "a period under 3 px cannot hold a round dot; the screen will alias and the "
                                "tones will band"))
    if args.mode == "cmyk" and args.shape == "line":
        findings.append(finding("WARN", "moire-risk", "line screens at the CMYK angles make strong moire; use round dots"))
    findings.append(finding("PASS", "view-at-size", "judge the screen at the delivered size and in motion: a fixed screen over moving "
                            "content shows the screen door; a screen carried with the surface shows tone"))
    return {"tool": TOOL, "operation": "halftone", "output": path, "shape": args.shape, "period_px": period, "mode": args.mode,
            "angles_degrees": (CMYK_ANGLES if args.mode == "cmyk" else {"ink": float(args.angle)}), "mean_ink_coverage": mean_area,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- kuwahara
def window_mean(a, y0, y1, x0, x1):
    """Mean of a over the window rows y+y0..y+y1 and columns x+x0..x+x1 (offsets relative to each pixel), edge-replicated."""
    r = max(abs(y0), abs(y1), abs(x0), abs(x1))
    p = np.pad(a, [(r + 1, r + 1), (r + 1, r + 1)] + [(0, 0)] * (a.ndim - 2), mode="edge")
    s = p.cumsum(0).cumsum(1)
    h, w = a.shape[:2]
    ys, xs = np.arange(h) + r + 1, np.arange(w) + r + 1
    Y0, Y1 = ys[:, None] + y0 - 1, ys[:, None] + y1
    X0, X1 = xs[None, :] + x0 - 1, xs[None, :] + x1
    total = s[Y1, X1] - s[Y0, X1] - s[Y1, X0] + s[Y0, X0]
    return total / ((y1 - y0 + 1) * (x1 - x0 + 1))


def kuwahara_filter(img, radius):
    """Classic Kuwahara: four (r+1) x (r+1) windows sharing the pixel; output the mean colour of the least-variance window
    (variance measured on luma)."""
    r = int(radius)
    luma = img @ cc.LUMA_709
    quads = [(-r, 0, -r, 0), (-r, 0, 0, r), (0, r, -r, 0), (0, r, 0, r)]
    means = [window_mean(img, *q) for q in quads]
    lm = [window_mean(luma, *q) for q in quads]
    var = np.stack([window_mean(luma * luma, *q) - m * m for q, m in zip(quads, lm)], 0)
    pick = np.argmin(var, axis=0)
    out = np.zeros_like(img)
    for i, m in enumerate(means):
        out = np.where((pick == i)[..., None], m, out)
    return out


def edge_strength(luma):
    from scipy.ndimage import sobel
    return np.hypot(sobel(luma, 0), sobel(luma, 1)) / 8.0


def cmd_kuwahara(args):
    lin, alpha = load_assoc(args.input)
    h, w = alpha.shape
    radius = int(args.radius)
    if radius < 1:
        raise ValueError("--radius must be at least 1")
    filtered = kuwahara_filter(lin, radius)
    weight = np.ones((h, w))
    if args.region:
        m, _ = read_image(args.region)
        weight = np.clip(cc.mask_from(m, "luma" if m.ndim == 3 and m.shape[-1] < 4 else "auto"), 0, 1)
        if args.invert:
            weight = 1 - weight
    if args.depth:
        d, _ = read_image(args.depth)
        dm = cc.to_grey(d)
        weight = weight * smoothstep((dm - finite(args.near, "near")) / max(finite(args.far, "far") - args.near, 1e-6))
    weight = np.clip(cc.gaussian(weight, finite(args.feather, "feather", 0)) if args.feather else weight, 0, 1)
    out = lin * (1 - weight[..., None]) + filtered * weight[..., None]
    path = save_straight(args.out, cc.unpremultiply(out, alpha), alpha, args.bits, args.force, [args.input])
    lo, lf = luma_encoded((lin, np.ones_like(alpha))), luma_encoded((out, np.ones_like(alpha)))
    eo, ef = edge_strength(lo), edge_strength(lf)
    strong = eo > 0.12
    inside, outside = weight > 0.9, weight < 0.1
    from scipy.ndimage import binary_dilation, laplace

    def kept(region):
        m = strong & region
        return round(float(np.mean(binary_dilation(ef > 0.12, iterations=1)[m])), 4) if m.any() else None

    def texture(region):
        return round(float(np.var(laplace(lf)[region]) / max(np.var(laplace(lo)[region]), 1e-12)), 4) if region.any() else None
    findings = []
    k_in = kept(inside)
    if k_in is not None and k_in < 0.85:
        findings.append(finding("WARN", "edges-lost", "strong edges inside the filtered region are not surviving; lower --radius or "
                                "mask the region more tightly", kept=k_in))
    if weight.max() > 0 and (weight < 1).any() and (kept(outside) or 1.0) < 0.999:
        findings.append(finding("WARN", "outside-changed", "pixels outside the region changed; the mask feather reaches too far"))
    if args.sheet:
        panels = [cc.srgb_encode(np.clip(a, 0, 1)) for a in (lin, out)]
        panels.append(np.clip(np.abs(panels[1] - panels[0]) * 4, 0, 1))
        write_image(args.sheet, cc.hstack_sheet(panels, gap=6), force=args.force)
    findings.append(finding("PASS", "compare-motion", "compare the filtered and unfiltered sequence for shape, depth and flicker: Kuwahara "
                            "regions change shape with small input changes and can shimmer in motion"))
    return {"tool": TOOL, "operation": "kuwahara", "output": path, "radius": radius, "region_share_filtered": round(float(np.mean(weight > 0.5)), 4),
            "strong_edges_kept_inside": k_in, "strong_edges_kept_outside": kept(outside), "texture_variance_ratio_inside": texture(inside),
            "sheet": args.sheet, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- scanlines
def beam_profile(height, pitch, beam, floor, offset=0.0):
    """Row weights of a scanline beam: Gaussian in the position within each line, never below `floor`, scaled to mean 1."""
    y = (np.arange(height) + 0.5 + offset) / pitch
    phase = y % 1.0 - 0.5
    prof = floor + (1 - floor) * np.exp(-0.5 * (phase / beam) ** 2)
    return prof / prof.mean()


def triad_weights(width, mask, pitch):
    """Column weights per colour channel for an aperture grille (stripes) at `pitch` pixels per triad."""
    x = (np.arange(width) % pitch) / pitch * 3
    ch = np.floor(x).astype(int) % 3
    wts = np.full((width, 3), 0.35)
    wts[np.arange(width), ch] = 1.0
    return wts / wts.mean(0, keepdims=True)


def apply_scanlines(lin, args, row_offset=0.0, field=None):
    h, w = lin.shape[:2]
    out = lin.copy()
    if args.bloom > 0:
        bright = np.clip(out - 0.6, 0, None)
        out = out + cc.gaussian(bright, 2.5) * args.bloom
    prof = beam_profile(h, args.pitch, args.beam, args.floor, row_offset)
    if field is not None:
        out = out * (np.where(np.arange(h) % 2 == field, 1.0, 0.25))[:, None, None] * 1.6
    out = out * prof[:, None, None]
    if args.mask in ("grille", "shadow"):
        wts = triad_weights(w, args.mask, args.mask_pitch)
        if args.mask == "shadow":
            shifted = np.roll(wts, args.mask_pitch // 2 + 1, axis=0)
            out = out * np.where((np.arange(h) % 2 == 0)[:, None, None], wts[None], shifted[None])
        else:
            out = out * wts[None]
    return out


def core_retention(before, after, region=None):
    lb, la = before @ cc.LUMA_709, after @ cc.LUMA_709
    m = lb > 0.5 if region is None else region
    return float(la[m].mean() / max(lb[m].mean(), 1e-12)) if m.any() else 1.0


def cmd_scanlines(args):
    findings = []
    pitch = finite(args.pitch, "pitch", 1.0)
    args.pitch = pitch
    if abs(pitch - round(pitch)) > 1e-6:
        findings.append(finding("WARN", "non-integer-pitch", f"a line pitch of {pitch} px does not divide the rows evenly, so lines alias "
                                f"into moire; use a whole number of pixels per line", pitch=pitch))
    if args.mask != "none" and args.mask_pitch < 3:
        findings.append(finding("WARN", "fine-mask", "a pixel-structure pitch under 3 px cannot hold three colour stripes"))
    if args.frames:
        paths = list_frames(args.frames, args.pattern)
        decay = math.exp(-1.0 / max(finite(args.persistence, "persistence", 1e-6), 1e-6)) if args.persistence else 0.0
        out_dir = Path(args.out_dir)
        prev = None
        retention = []
        for i, p in enumerate(paths):
            lin, a = load_assoc(p)
            field = (i % 2) if args.interlace else None
            frame = apply_scanlines(lin, args, 0.0, field)
            retention.append(core_retention(lin, frame))
            if prev is not None and decay > 0:
                frame = np.maximum(frame, prev * decay)
            prev = frame
            save_straight(out_dir / f"{args.prefix}{i + 1:04d}.png", frame, np.ones(a.shape), args.bits, args.force, [p])
        if args.interlace and finite(args.fps, "fps", 1) / 2 < 50 and decay < 0.5:
            findings.append(finding("WARN", "interlace-flicker", f"alternating fields flicker at {args.fps / 2:g} Hz, which is visible; add "
                                    "persistence or use progressive lines", flicker_hz=args.fps / 2))
        r = float(np.mean(retention))
        if r < 0.55:
            findings.append(finding("WARN", "letter-core-lost", "bright strokes lose too much light between the lines; raise --floor or "
                                    "--beam", retention=round(r, 3)))
        return {"tool": TOOL, "operation": "scanlines", "frames": len(paths), "persistence_frames": args.persistence,
                "decay_per_frame": round(decay, 5), "core_retention": round(r, 4), "findings": findings, "status": overall(findings)}
    lin, a = load_assoc(args.input)
    h = a.shape[0]
    if args.lines:
        pitch = h / int(args.lines)
        args.pitch = pitch
        if h % int(args.lines):
            findings.append(finding("WARN", "uneven-lines", f"{args.lines} lines do not divide {h} rows evenly (pitch {pitch:.3f} px): lines "
                                    "alias; choose a line count that divides the height", suggested=[n for n in range(max(2, int(args.lines) - 40), int(args.lines) + 41) if h % n == 0][:6]))
    out = apply_scanlines(lin, args)
    r = core_retention(lin, out)
    if r < 0.55:
        findings.append(finding("WARN", "letter-core-lost", "bright strokes lose too much light between the lines; raise --floor or --beam",
                                retention=round(r, 3)))
    path = save_straight(args.out, out, np.ones(a.shape), args.bits, args.force, [args.input])
    return {"tool": TOOL, "operation": "scanlines", "output": path, "pitch_px": args.pitch, "beam_sigma_of_pitch": args.beam, "floor": args.floor,
            "mask": args.mask, "core_retention": round(r, 4), "mean_brightness_ratio": round(float(cc.luminance(out).mean() / max(cc.luminance(lin).mean(), 1e-12)), 4),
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
        h, w = 96, 128
        base = dict(bits="8", force=False)
        # --- hatch: a flat mid-tone with one layer active gives line coverage width / spacing at the requested angle
        write_image(tmp / "flat.png", np.full((h, w, 3), 0.3), bits=8)          # tone 0.3: the single layer is active
        r = cmd_hatch(ns(input=tmp / "flat.png", out=tmp / "h.png", spacing=8.0, width=2.0, layers=1, angle=30.0, cross=60.0, flow_from=None, flow=None,
                         flow_bins=1, coords=None, coords_scale=1.0, ink="#000000", paper="#ffffff", tone_gamma=1.0, vary_width=False, **base))
        hatch, _ = read_image(tmp / "h.png")
        ink_cov = r["mean_ink_coverage"]                 # coverage, not the mean of encoded pixel values (the mix is in linear light)
        assert abs(ink_cov - 2.0 / 8.0) < 0.02 and hatch.min() < 0.02 and hatch.max() > 0.98, ink_cov
        results["hatch"] = {"coverage": round(ink_cov, 4), "expected": 0.25}
        # --- pigment: the Kubelka-Munk inverse round-trips, and blue and yellow make green where additive light makes grey
        refl = np.array([0.1, 0.4, 0.9])
        assert np.allclose(km_reflectance(km_ks(refl)), refl, atol=1e-9)
        pm = cmd_pigment(ns(layers=None, mix="#ffd400:1,#0033cc:1", out=None, space="km", paper="#ffffff", **base))
        km_hex, rgb_hex = pm["result_linear"]["km"], pm["result_linear"]["rgb"]
        assert km_hex[1] > 5 * max(km_hex[0], km_hex[2]) and rgb_hex[0] > rgb_hex[1]            # pigment: green; additive: not green
        results["pigment"] = {"km": pm["result_hex"]["km"], "additive": pm["result_hex"]["rgb"]}
        # --- separate: zero offsets recombine to the original; a protected thin stroke stays put
        art = np.full((48, 64, 3), 0.95)
        art[10:38, 10:30] = [0.8, 0.2, 0.2]
        art[22:24, 36:60] = 0.05                          # a thin dark stroke
        write_image(tmp / "art.png", art, bits=8)
        sp = cmd_separate(ns(input=tmp / "art.png", out_dir=tmp / "pl", plates="cmyk", offsets=None, depth=None, depth_gain=0.0, depth_focus=0.0, protect_thin=0,
                             protect=None, protect_feather=0.0, recombine=str(tmp / "back.png"), **base))
        back, _ = read_image(tmp / "back.png")
        assert np.abs(back - art).max() < 0.01, np.abs(back - art).max()
        sp2 = cmd_separate(ns(input=tmp / "art.png", out_dir=tmp / "pl2", plates="cmyk", offsets="c:3,0;k:-3,0", depth=None, depth_gain=0.0, depth_focus=0.0,
                              protect_thin=3, protect=None, protect_feather=0.0, recombine=str(tmp / "back2.png"), **base))
        back2, _ = read_image(tmp / "back2.png")
        assert np.abs(back2[22:24, 36:60] - art[22:24, 36:60]).max() < 0.02 and sp2["protected_share"] > 0
        results["separate"] = {"zero_offset_error": round(float(np.abs(back - art).max()), 5), "protected_share": sp2["protected_share"]}
        # --- stamps: deterministic, density scales the count, stamps sit near the contour
        yy, xx = np.mgrid[0:96, 0:96]
        disc = np.clip(20 - np.hypot(xx - 48, yy - 48) + 0.5, 0, 1)
        write_image(tmp / "m.png", np.repeat(disc[..., None], 3, -1), bits=8)
        a = cmd_stamps(ns(matte=tmp / "m.png", out=tmp / "s1.png", list=tmp / "s1.json", from_list=None, density=0.25, spread=4.0, size="1.5,3", shape="disc", inside=0.25,
                          seed=3, colour="#202020", colour_from=None, density_map=None, scale=1.0, opacity=1.0, **base))
        b = cmd_stamps(ns(matte=tmp / "m.png", out=tmp / "s2.png", list=None, from_list=None, density=0.25, spread=4.0, size="1.5,3", shape="disc", inside=0.25,
                          seed=3, colour="#202020", colour_from=None, density_map=None, scale=1.0, opacity=1.0, **base))
        assert a["stamps"] == b["stamps"] and (tmp / "s1.png").read_bytes() == (tmp / "s2.png").read_bytes()
        assert abs(a["stamps"] - 0.25 * 2 * math.pi * 20) < 12, a["stamps"]
        results["stamps"] = {"count": a["stamps"], "expected": round(0.25 * 2 * math.pi * 20, 1), "outside_share": a["outside_share"]}
        # --- halftone: dot area equals the ink amount
        for amount in (0.2, 0.5):
            cov = halftone_ink(np.full((120, 120), amount), "round", 10.0, 45.0, 120, 120)
            assert abs(cov.mean() - amount) < 0.02, (amount, cov.mean())
        results["halftone"] = "dot area equals ink amount at 0.2 and 0.5"
        # --- kuwahara: a step edge survives exactly, flat noise loses variance
        step = np.zeros((40, 40, 3))
        step[:, 20:] = 1.0
        out = kuwahara_filter(step, 3)
        assert np.abs(out - step).max() < 1e-12
        noise = 0.5 + 0.1 * np.random.default_rng(1).standard_normal((40, 40, 3))
        assert kuwahara_filter(noise, 3).std() < 0.5 * noise.std()
        results["kuwahara"] = "step edge preserved; noise variance halved or better"
        # --- scanlines: the beam profile has mean one; a non-integer pitch warns
        prof = beam_profile(96, 4.0, 0.3, 0.15)
        assert abs(prof.mean() - 1) < 1e-12 and prof.max() > 1.2 and prof.min() < 0.8 and abs(prof[0] - prof[3]) < 1e-12 and abs(prof[1] - prof[2]) < 1e-12
        write_image(tmp / "bar.png", np.full((96, 128, 3), 0.8), bits=8)
        sc = cmd_scanlines(ns(input=tmp / "bar.png", frames=None, out=tmp / "sc.png", out_dir=None, pitch=3.5, lines=None, beam=0.3, floor=0.15, mask="none", mask_pitch=3,
                              bloom=0.0, persistence=0.0, interlace=False, fps=30.0, pattern="*.png", prefix="crt_", **base))
        assert any(f["code"] == "non-integer-pitch" for f in sc["findings"])
        results["scanlines"] = {"mean_brightness_ratio": sc["mean_brightness_ratio"]}
        try:
            cmd_hatch(ns(input=tmp / "flat.png", out=tmp / "h.png", spacing=8.0, width=2.0, layers=1, angle=30.0, cross=60.0, flow_from=None, flow=None,
                         flow_bins=1, coords=None, coords_scale=1.0, ink="#000000", paper="#ffffff", tone_gamma=1.0, vary_width=False, **base))
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            results["overwrite_refused"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def common(p, with_force=True):
    p.add_argument("--bits", default="8", choices=["8", "16"])
    p.add_argument("--report", help="also write the JSON report here")
    p.add_argument("--force", action="store_true", help="replace existing output files")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="operation")

    p = sub.add_parser("hatch", help="tone-driven hatching that follows a flow field")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--spacing", type=float, default=6.0, help="pixels between line centres")
    p.add_argument("--width", type=float, default=1.4, help="line width in pixels")
    p.add_argument("--layers", type=int, default=3, help="hatch layers; darker tone activates more (cross-hatching)")
    p.add_argument("--angle", type=float, default=45.0, help="line direction when there is no flow, degrees")
    p.add_argument("--cross", type=float, default=60.0, help="angle added for each further layer, degrees")
    p.add_argument("--flow-from", choices=["structure", "gradient"], help="follow the picture's isophotes (structure) or its gradient")
    p.add_argument("--flow", help="angle image: black is 0 degrees, white 180")
    p.add_argument("--flow-bins", type=int, default=12, help="directions the field is quantised to")
    p.add_argument("--coords", help="surface coordinate image: u in red, v in green; the pattern is drawn in this space")
    p.add_argument("--coords-scale", type=float, default=64.0, help="pattern pixels per unit of u and v")
    p.add_argument("--tone-gamma", type=float, default=1.0)
    p.add_argument("--vary-width", action="store_true", help="thicken lines as the tone darkens")
    p.add_argument("--ink", default="#1a1a1a")
    p.add_argument("--paper", default="#f4efe6", help="a colour or 'transparent'")
    common(p)

    p = sub.add_parser("pigment", help="pigment-like mixing of layers or colours")
    p.add_argument("--layers", nargs="+")
    p.add_argument("--mix", help="colour:weight list, for example '#ffd400:0.5,#0033cc:0.5'")
    p.add_argument("--out")
    p.add_argument("--space", default="km", choices=["km", "ink", "rgb"])
    p.add_argument("--paper", default="#f2ede4")
    common(p)

    p = sub.add_parser("separate", help="colour plates with misregistration and protected features")
    p.add_argument("--input", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--plates", default="cmyk", help="cmyk, rgb or luma:N")
    p.add_argument("--offsets", help="plate:dx,dy pairs separated by semicolons")
    p.add_argument("--depth", help="depth map; offsets scale by 1 + gain x (depth - focus)")
    p.add_argument("--depth-gain", type=float, default=0.0)
    p.add_argument("--depth-focus", type=float, default=0.5)
    p.add_argument("--protect-thin", type=int, default=0, help="keep dark features thinner than this many pixels registered")
    p.add_argument("--protect", help="mask image of regions to keep registered")
    p.add_argument("--protect-feather", type=float, default=0.0)
    p.add_argument("--recombine", help="write the recombined picture here")
    common(p)

    p = sub.add_parser("stamps", help="stamps scattered around a matte contour")
    p.add_argument("--matte", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--list", help="write the stamp list here")
    p.add_argument("--from-list", help="re-render a stamp list instead of generating one")
    p.add_argument("--density", type=float, default=0.25, help="stamps per pixel of contour")
    p.add_argument("--spread", type=float, default=5.0, help="sigma of the distance from the contour (pixels)")
    p.add_argument("--size", default="2,6", help="min,max stamp radius")
    p.add_argument("--shape", default="disc", choices=["disc", "blob", "square"])
    p.add_argument("--inside", type=float, default=0.2, help="share of stamps placed inside the contour")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--colour", help="#rrggbb stamp colour (default black)")
    p.add_argument("--colour-from", help="take each stamp's colour from this image at its position")
    p.add_argument("--density-map", help="image whose value scales density along the contour (depth or material)")
    p.add_argument("--scale", type=float, default=1.0, help="with --from-list: scale every radius")
    p.add_argument("--opacity", type=float, default=1.0, help="with --from-list: scale every opacity")
    common(p)

    p = sub.add_parser("halftone", help="AM halftone screen")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--period", type=float, default=8.0, help="pixels per screen cell")
    p.add_argument("--angle", type=float, default=45.0)
    p.add_argument("--shape", default="round", choices=list(SPOTS))
    p.add_argument("--mode", default="lum", choices=["lum", "cmyk"])
    p.add_argument("--ink", default="#000000")
    p.add_argument("--paper", default="#ffffff")
    p.add_argument("--gain", type=float, default=1.0, help="tone curve exponent on the ink amount (dot gain)")
    p.add_argument("--supersample", type=int, default=4, help="samples per pixel per axis (squared in all); more gives smoother dot edges")
    common(p)

    p = sub.add_parser("kuwahara", help="selective four-window Kuwahara smoothing")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--radius", type=int, default=4)
    p.add_argument("--region", help="mask of where to filter (white filtered)")
    p.add_argument("--invert", action="store_true")
    p.add_argument("--feather", type=float, default=0.0)
    p.add_argument("--depth", help="depth map: filtering ramps in between --near and --far")
    p.add_argument("--near", type=float, default=0.3)
    p.add_argument("--far", type=float, default=0.7)
    p.add_argument("--sheet", help="original, filtered and 4x difference")
    common(p)

    p = sub.add_parser("scanlines", help="scanline, pixel-structure and phosphor treatment")
    p.add_argument("--input")
    p.add_argument("--out")
    p.add_argument("--frames")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--out-dir")
    p.add_argument("--prefix", default="crt_")
    p.add_argument("--pitch", type=float, default=3.0, help="rows per scanline")
    p.add_argument("--lines", type=int, help="number of lines over the frame height (sets the pitch)")
    p.add_argument("--beam", type=float, default=0.3, help="beam sigma as a fraction of the pitch")
    p.add_argument("--floor", type=float, default=0.15, help="light between lines")
    p.add_argument("--mask", default="none", choices=["none", "grille", "shadow"])
    p.add_argument("--mask-pitch", type=int, default=3)
    p.add_argument("--bloom", type=float, default=0.0)
    p.add_argument("--persistence", type=float, default=0.0, help="phosphor decay time constant in frames")
    p.add_argument("--interlace", action="store_true")
    p.add_argument("--fps", type=float, default=30.0)
    common(p)
    return parser


DISPATCH = {"hatch": cmd_hatch, "pigment": cmd_pigment, "separate": cmd_separate, "stamps": cmd_stamps, "halftone": cmd_halftone,
            "kuwahara": cmd_kuwahara, "scanlines": cmd_scanlines}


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
        if args.operation == "scanlines" and bool(args.input) == bool(args.frames):
            raise ValueError("give --input with --out, or --frames with --out-dir")
        if args.operation == "scanlines" and ((args.input and not args.out) or (args.frames and not args.out_dir)):
            raise ValueError("scanlines needs --out with --input, or --out-dir with --frames")
        report = DISPATCH[args.operation](args)
    except (ValueError, FileExistsError, FileNotFoundError, KeyError, OSError) as exc:
        emit_json({"tool": TOOL, "operation": args.operation, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, getattr(args, "report", None), getattr(args, "force", False))
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
