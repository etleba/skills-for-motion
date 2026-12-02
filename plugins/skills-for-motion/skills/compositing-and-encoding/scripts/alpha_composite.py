#!/usr/bin/env python3
"""Combine layers with fractional coverage, convert between alpha conventions, diagnose which convention a file
really uses, extend edge colour into transparent pixels, and lay a cutout over test backgrounds.

Subcommands:
  over            foreground over background: Co = Cf + Cb (1 - af), ao = af + ab (1 - af) on associated
                  (premultiplied) colour, in linear light by default (--space encoded reproduces hosts that
                  blend code values, such as most browsers). Inputs may be straight or premultiplied; values
                  above 1 and below 0 are kept (.npy in and out); an --emission layer adds light without
                  occluding (associated colour with zero coverage), which is how glows and fire belong in a comp.
  premultiply     straight -> associated colour, same file layout.
  unpremultiply   associated -> straight, dividing only where alpha exceeds --floor (pixels below it get zero
                  colour and are counted, because tiny coverage divides noise up hugely).
  check           evidence for the convention a file actually uses, against the one it is declared to use:
                  colour under zero alpha, colour above alpha, values outside 0..1, and how soft-edge colour
                  compares with the adjacent opaque interior (about equal: straight; scaled by alpha:
                  associated). Colour above alpha is legal in associated HDR or emissive data, so it is reported
                  as evidence, never as an impossibility.
  edge-extend     push foreground colour outward into transparent pixels (pyramid push-pull, or ring by ring
                  up to --radius) so later straight-alpha filtering, resizing or defocus does not pull in the
                  colour of empty pixels. Coverage is untouched. Reports the fringe a test blur makes before
                  and after.
  sheet           the cutout composited over several backgrounds side by side, for review.
  sample          the over (and multiply, screen, add) arithmetic on authored RGBA samples from a JSON spec.

Usage:
  alpha_composite.py over --fg fg.png --bg plate.png --out comp.png [--fg-alpha straight|premultiplied]
      [--bg-alpha ...] [--encoding auto|srgb|linear] [--space linear|encoded] [--opacity 1] [--offset X,Y]
      [--emission glow.npy --emission-gain 1] [--out-alpha straight|premultiplied] [--bits 8|16]
      [--report r.json] [--force]
  alpha_composite.py premultiply|unpremultiply --input in.png --out out.png [--encoding ...] [--floor 1e-4]
  alpha_composite.py check --input in.png --declared straight|premultiplied [--report r.json]
  alpha_composite.py edge-extend --input cutout.png --out extended.png [--method push-pull|rings]
      [--radius 8] [--test-sigma 2]
  alpha_composite.py sheet --input cutout.png --out sheet.png [--backgrounds "#000000,#ffffff,#808080,#00b140"]
      [--plate plate.png]
  alpha_composite.py sample spec.json [--output r.json]
  alpha_composite.py --self-test
--encoding auto reads .npy and .hdr as linear and integer files as sRGB code values. PNG output clips to
0..1 and the report says how much was clipped; write .npy to keep scene-linear or associated HDR values.
Requires numpy, Pillow and scipy; a missing module is reported as NOT RUN.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import (clipped_fraction, emit_json, finding, finite, load_json, overall, parse_floats,  # noqa: E402
                      parse_hex, read_image, write_image)

TOOL = "alpha_composite"


# ---------------------------------------------------------------- loading
def encoding_for(path, requested):
    if requested != "auto":
        return requested
    return "linear" if Path(path).suffix.lower() in (".npy", ".hdr") else "srgb"


def load_layer(path, alpha_mode, encoding="auto"):
    """Return (associated linear RGB HxWx3, alpha HxW, info) from a file in the stated convention."""
    array, info = read_image(path)
    enc = encoding_for(path, encoding)
    colour, alpha = cc.split_alpha(array)
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, axis=-1)
    if alpha is None:
        alpha = np.ones(colour.shape[:2])
    if alpha_mode == "premultiplied":
        # Associated colour was encoded as stored: decode the stored values directly. A transfer function is
        # not linear, so encoded associated colour is only exact for alpha 0 and 1; say so in the report.
        lin = cc.to_linear(colour, enc)
    elif alpha_mode == "straight":
        lin = cc.premultiply(cc.to_linear(colour, enc), alpha)
    else:
        raise ValueError("alpha convention must be straight or premultiplied")
    info = dict(info, path=str(path), encoding=enc, alpha=alpha_mode)
    return lin, alpha, info


def save_layer(path, assoc, alpha, out_alpha, encoding, bits, force, sources, keep_alpha=True):
    """Write associated linear colour in the requested convention and encoding."""
    colour = assoc if out_alpha == "premultiplied" else cc.unpremultiply(assoc, alpha)
    enc = encoding_for(path, encoding)
    coded = cc.from_linear(colour, enc)
    array = cc.join_alpha(coded, alpha) if keep_alpha else coded
    clipped = clipped_fraction(array) if Path(path).suffix.lower() == ".png" else 0.0
    write_image(path, array, bits=bits, force=force, sources=sources)
    return {"path": str(path), "encoding": enc, "alpha": out_alpha if keep_alpha else "none",
            "clipped_fraction": round(clipped, 6)}


def place(layer, alpha, canvas_shape, offset):
    """Put a layer on a canvas of canvas_shape at an integer offset; uncovered canvas is transparent."""
    h, w = canvas_shape
    out_c, out_a = np.zeros((h, w, 3)), np.zeros((h, w))
    ox, oy = offset
    sy, sx, dy, dx = max(0, -oy), max(0, -ox), max(0, oy), max(0, ox)
    hh, ww = min(layer.shape[0] - sy, h - dy), min(layer.shape[1] - sx, w - dx)
    if hh > 0 and ww > 0:
        out_c[dy:dy + hh, dx:dx + ww] = layer[sy:sy + hh, sx:sx + ww]
        out_a[dy:dy + hh, dx:dx + ww] = alpha[sy:sy + hh, sx:sx + ww]
    return out_c, out_a


# ---------------------------------------------------------------- the operation
def over(fg, fa, bg, ba):
    """Porter-Duff over on associated colour."""
    return fg + bg * (1 - fa[..., None]), fa + ba * (1 - fa)


def composite(fg, fa, bg, ba, space="linear", opacity=1.0, emission=None, emission_gain=1.0):
    fa = fa * opacity
    fg = fg * opacity
    if space == "encoded":
        # Hosts that blend code values: straight colour is encoded first, then mixed by coverage.
        fs, bs = cc.srgb_encode(cc.unpremultiply(fg, fa)), cc.srgb_encode(cc.unpremultiply(bg, ba))
        out_c, out_a = over(fs * fa[..., None], fa, bs * ba[..., None], ba)
        out = cc.premultiply(cc.srgb_decode(cc.unpremultiply(out_c, out_a)), out_a)
    elif space == "linear":
        out, out_a = over(fg, fa, bg, ba)
    else:
        raise ValueError("space must be linear or encoded")
    if emission is not None:
        out = out + emission * emission_gain
    return out, out_a


def cmd_over(args):
    fg, fa, fi = load_layer(args.fg, args.fg_alpha, args.encoding)
    bg, ba, bi = load_layer(args.bg, args.bg_alpha, args.encoding)
    offset = [int(v) for v in parse_floats(args.offset, "offset", 2)]
    if fg.shape[:2] != bg.shape[:2] or any(offset):
        fg, fa = place(fg, fa, bg.shape[:2], offset)
    emission = None
    if args.emission:
        e_arr, _ = read_image(args.emission)
        e_col, _ = cc.split_alpha(e_arr)
        emission = cc.to_linear(np.repeat(e_col, 3, -1) if e_col.shape[-1] == 1 else e_col,
                                encoding_for(args.emission, args.encoding))
        if emission.shape[:2] != bg.shape[:2]:
            raise ValueError("--emission must match the background size")
    opacity = finite(args.opacity, "opacity", 0, 1)
    out, out_a = composite(fg, fa, bg, ba, args.space, opacity, emission, finite(args.emission_gain, "emission gain", 0))
    findings = []
    if fi["alpha"] == "premultiplied" and fi["encoding"] == "srgb":
        findings.append(finding("WARN", "encoded-associated-input",
                                "associated colour stored as sRGB code values is exact only at alpha 0 and 1; "
                                "soft edges decode slightly wrong. Prefer straight PNG or linear .npy for associated data."))
    hdr = float(np.mean(out > 1.0))
    if hdr > 0 and Path(args.out).suffix.lower() == ".png":
        findings.append(finding("WARN", "clipped-light", "composite has light above 1 that a PNG write clips; "
                                "write .npy, or tone-map deliberately before delivery", fraction=round(hdr, 6)))
    written = save_layer(args.out, out, out_a, args.out_alpha, args.encoding, args.bits, args.force,
                         [args.fg, args.bg, args.emission])
    soft = (fa > 0.002) & (fa < 0.998)
    report = {"tool": TOOL, "operation": "over", "space": args.space, "opacity": opacity,
              "foreground": fi, "background": bi, "output": written,
              "coverage": {"foreground_mean": round(float(fa.mean()), 5),
                           "soft_edge_pixels": int(soft.sum()),
                           "output_alpha_min": round(float(out_a.min()), 5)},
              "emission": bool(args.emission), "findings": findings, "status": overall(findings)}
    return report


# ---------------------------------------------------------------- conventions
def cmd_convert(args, to):
    array, info = read_image(args.input)
    colour, alpha = cc.split_alpha(array)
    if alpha is None:
        raise ValueError("the input has no alpha channel")
    enc = encoding_for(args.input, args.encoding)
    lin = cc.to_linear(colour, enc)
    findings = []
    if to == "premultiplied":
        out = cc.premultiply(lin, alpha)
    else:
        floor = finite(args.floor, "floor", 0, 0.5)
        out = cc.unpremultiply(lin, alpha, floor)
        tiny = int(((alpha > 0) & (alpha <= floor)).sum())
        if tiny:
            findings.append(finding("WARN", "below-floor", "pixels with coverage above 0 but at or below the floor "
                                    "lost their colour; raise or lower --floor if they matter", pixels=tiny, floor=floor))
    written_path = args.out
    write_image(written_path, cc.join_alpha(cc.from_linear(out, enc), alpha), bits=args.bits, force=args.force,
                sources=[args.input])
    return {"tool": TOOL, "operation": to, "input": dict(info, path=str(args.input)), "encoding": enc,
            "output": str(written_path), "findings": findings, "status": overall(findings)}


def convention_evidence(colour, alpha, ring=1):
    """Measure what the stored numbers say about their convention."""
    transparent = alpha <= 1e-6
    soft = (alpha > 0.05) & (alpha < 0.95)
    peak = colour.max(axis=-1)
    evidence = {
        "pixels": int(alpha.size),
        "transparent_pixels": int(transparent.sum()),
        "colour_under_zero_alpha": round(float(np.mean(peak[transparent] > 1e-4)), 5) if transparent.any() else 0.0,
        "colour_above_alpha": round(float(np.mean(peak > alpha + 1e-4)), 5),
        "values_above_one": round(float(np.mean(colour > 1.0)), 6),
        "values_below_zero": round(float(np.mean(colour < 0.0)), 6),
        "soft_edge_pixels": int(soft.sum()),
    }
    # Compare each soft-edge pixel's luminance with the mean of the opaque pixels in its 5x5 neighbourhood.
    if soft.sum() >= 20:
        opaque = alpha >= 0.98
        weight = np.where(opaque, 1.0, 0.0)
        lum = cc.luminance(colour)
        num = cc.box(lum * weight, 2)
        den = cc.box(weight, 2)
        has = (den > 1e-6) & soft
        if has.sum() >= 10:
            neighbour = num[has] / den[has]
            ratio = lum[has] / np.maximum(neighbour, 1e-6)
            a = alpha[has]
            keep = neighbour > 0.05
            if keep.sum() >= 10:
                err_straight = float(np.median(np.abs(ratio[keep] - 1.0)))
                err_assoc = float(np.median(np.abs(ratio[keep] - a[keep])))
                evidence["soft_edge_ratio_vs_interior_median"] = round(float(np.median(ratio[keep])), 4)
                evidence["soft_edge_alpha_median"] = round(float(np.median(a[keep])), 4)
                evidence["fit_straight"] = round(err_straight, 4)
                evidence["fit_associated"] = round(err_assoc, 4)
    return evidence


def cmd_check(args):
    array, info = read_image(args.input)
    colour, alpha = cc.split_alpha(array)
    if alpha is None:
        raise ValueError("the input has no alpha channel; there is no convention to check")
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, -1)
    ev = convention_evidence(colour, alpha)
    findings = []
    declared = args.declared
    suggests = None
    if "fit_straight" in ev:
        if ev["fit_associated"] + 0.05 < ev["fit_straight"]:
            suggests = "premultiplied"
        elif ev["fit_straight"] + 0.05 < ev["fit_associated"]:
            suggests = "straight"
    ev["edge_colour_suggests"] = suggests or "undecided (edges too few, too dark or too similar)"
    if suggests and declared and suggests != declared:
        findings.append(finding("FAIL", "convention-mismatch",
                                f"soft-edge colour behaves like {suggests} alpha but the file is declared {declared}; "
                                "compositing it as declared gives dark or bright fringes. Relabel the file or convert it.",
                                fit_straight=ev["fit_straight"], fit_associated=ev["fit_associated"]))
    if declared == "premultiplied" and ev["colour_above_alpha"] > 0:
        findings.append(finding("WARN", "colour-above-alpha",
                                "associated colour exceeds coverage here: legitimate for emissive or HDR light, "
                                "otherwise a sign of straight colour labelled premultiplied. Look at those pixels.",
                                fraction=ev["colour_above_alpha"]))
    if declared == "premultiplied" and ev["colour_under_zero_alpha"] > 0:
        findings.append(finding("WARN", "light-without-coverage",
                                "associated colour with zero coverage adds light when composited (an emission); "
                                "make sure that is intended and not leftover matte colour.",
                                fraction=ev["colour_under_zero_alpha"]))
    if declared == "straight" and ev["colour_under_zero_alpha"] > 0:
        findings.append(finding("PASS", "hidden-colour", "straight colour under zero alpha is ignored by over, but "
                                "straight-alpha filters and resizes pull it into edges; edge-extend or premultiply "
                                "before filtering", fraction=ev["colour_under_zero_alpha"]))
    if ev["values_above_one"] or ev["values_below_zero"]:
        findings.append(finding("PASS", "extended-range", "values outside 0..1 are present (scene-linear highlights or "
                                "wide-gamut components); keep them in float files and do not clip before compositing",
                                above=ev["values_above_one"], below=ev["values_below_zero"]))
    return {"tool": TOOL, "operation": "check", "input": dict(info, path=str(args.input)), "declared": declared,
            "evidence": ev, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- edge colour extension
def rings(colour, known, radius):
    """Grow known colour outward one 4-connected ring at a time, each new pixel the mean of its known
    neighbours, for `radius` rings."""
    def shift(a, dy, dx):
        out = np.zeros_like(a)
        h, w = a.shape[:2]
        out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = a[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
        return out
    colour, known = colour.copy(), known.copy()
    for _ in range(radius):
        total, count = np.zeros_like(colour), np.zeros(known.shape)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            k = shift(known.astype(np.float64), dy, dx)
            total += shift(colour, dy, dx) * k[..., None]
            count += k
        grow = ~known & (count > 0)
        if not grow.any():
            break
        colour[grow] = total[grow] / count[grow][:, None]
        known = known | grow
    return colour


def fringe_error(colour_straight, alpha, sigma):
    """Mean luminance error, on the softened edge band over mid grey, of a straight-alpha blur (colour and
    alpha blurred separately, the failure case) against the correct associated blur."""
    if sigma <= 0:
        return 0.0
    grey = np.full(colour_straight.shape, 0.18)
    wrong_c, wrong_a = cc.gaussian(colour_straight, sigma), cc.gaussian(alpha, sigma)
    right_p, right_a = cc.gaussian(cc.premultiply(colour_straight, alpha), sigma), wrong_a
    wrong = wrong_c * wrong_a[..., None] + grey * (1 - wrong_a[..., None])
    right = right_p + grey * (1 - right_a[..., None])
    band = (right_a > 0.02) & (right_a < 0.98)
    if not band.any():
        return 0.0
    return float(np.mean(np.abs(cc.luminance(wrong) - cc.luminance(right))[band]))


def cmd_edge_extend(args):
    array, info = read_image(args.input)
    colour, alpha = cc.split_alpha(array)
    if alpha is None:
        raise ValueError("the input has no alpha channel")
    enc = encoding_for(args.input, args.encoding)
    lin = cc.to_linear(colour, enc)
    known = alpha > finite(args.threshold, "threshold", 0, 0.5)
    if not known.any():
        raise ValueError("no pixel has coverage above the threshold; nothing to extend")
    radius = int(args.radius)
    if args.method == "push-pull":
        filled = cc.push_pull(lin, known)
        if radius > 0:
            from scipy.ndimage import distance_transform_edt
            far = distance_transform_edt(~known) > radius
            filled[far] = lin[far]
    elif args.method == "rings":
        if radius < 1:
            raise ValueError("--method rings needs --radius of at least 1")
        filled = rings(lin, known, radius)
    else:
        raise ValueError("method must be push-pull or rings")
    filled[known] = lin[known]
    sigma = finite(args.test_sigma, "test sigma", 0)
    before, after = fringe_error(lin, alpha, sigma), fringe_error(filled, alpha, sigma)
    write_image(args.out, cc.join_alpha(cc.from_linear(filled, enc), alpha), bits=args.bits, force=args.force,
                sources=[args.input])
    findings = []
    if sigma > 0 and after > before:
        findings.append(finding("WARN", "fringe-not-reduced", "the extension did not reduce the straight-blur fringe; "
                                "check the threshold and whether the edge colour itself is contaminated (despill first)",
                                before=before, after=after))
    return {"tool": TOOL, "operation": "edge-extend", "method": args.method, "radius": radius,
            "input": dict(info, path=str(args.input)), "output": str(args.out),
            "pixels_filled": int((~known & (np.abs(filled - lin).max(axis=-1) > 1e-9)).sum()),
            "alpha_changed": False,
            "test_blur_sigma": sigma, "straight_blur_fringe_before": round(before, 6),
            "straight_blur_fringe_after": round(after, 6),
            "note": "extension changes only colour under zero or near-zero coverage; it is not alpha dilation",
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- review sheet
def cmd_sheet(args):
    array, info = read_image(args.input)
    colour, alpha = cc.split_alpha(array)
    if alpha is None:
        raise ValueError("the input has no alpha channel")
    enc = encoding_for(args.input, args.encoding)
    assoc = cc.premultiply(cc.to_linear(np.repeat(colour, 3, -1) if colour.shape[-1] == 1 else colour, enc), alpha) \
        if args.alpha == "straight" else cc.to_linear(colour, enc)
    panels, labels = [], []
    for text in [t for t in args.backgrounds.split(",") if t.strip()]:
        rgb, _ = parse_hex(text)
        bg = np.broadcast_to(cc.srgb_decode(np.asarray(rgb)), assoc.shape)
        panels.append(cc.srgb_encode(assoc + bg * (1 - alpha[..., None])))
        labels.append(text.strip())
    if args.plate:
        plate, _ = read_image(args.plate)
        pc, _ = cc.split_alpha(plate)
        if pc.shape[:2] != assoc.shape[:2]:
            raise ValueError("--plate must match the cutout size")
        pl = cc.to_linear(np.repeat(pc, 3, -1) if pc.shape[-1] == 1 else pc, encoding_for(args.plate, args.encoding))
        panels.append(cc.srgb_encode(assoc + pl * (1 - alpha[..., None])))
        labels.append(str(args.plate))
    panels.append(np.repeat(alpha[..., None], 3, -1))
    labels.append("alpha")
    sheet = cc.hstack_sheet(panels)
    write_image(args.out, np.clip(sheet, 0, 1), force=args.force, sources=[args.input, args.plate])
    return {"tool": TOOL, "operation": "sheet", "input": dict(info, path=str(args.input)), "panels": labels,
            "output": str(args.out), "status": "PASS",
            "note": "composited in linear light; look for dark or light fringes, spill and holes on every panel"}


# ---------------------------------------------------------------- authored samples
BLENDS = {
    "normal": lambda b, s: s,
    "multiply": lambda b, s: b * s,
    "screen": lambda b, s: b + s - b * s,
    "add": lambda b, s: b + s,
}


def sample_composite(spec):
    fg = [finite(v, "foreground.rgba") for v in (spec.get("foreground") or {}).get("rgba", [])]
    bg = [finite(v, "background.rgba") for v in (spec.get("background") or {}).get("rgba", [])]
    if len(fg) != 4 or len(bg) != 4:
        raise ValueError("foreground.rgba and background.rgba need four numbers")
    if not (0 <= fg[3] <= 1 and 0 <= bg[3] <= 1):
        raise ValueError("alpha must be within 0..1; colour may be any finite value")
    mode = spec.get("mode", "straight")
    if mode not in ("straight", "premultiplied"):
        raise ValueError("mode must be straight or premultiplied")
    blend = spec.get("blend", "normal")
    if blend not in BLENDS:
        raise ValueError(f"blend must be one of {sorted(BLENDS)}")
    space = spec.get("space", "as-given")
    fa, ba = fg[3], bg[3]
    if mode == "premultiplied":
        fs = [c / fa if fa > 0 else 0.0 for c in fg[:3]]
        bs = [c / ba if ba > 0 else 0.0 for c in bg[:3]]
    else:
        fs, bs = fg[:3], bg[:3]
    if spec.get("decode_srgb"):
        fs = [float(cc.srgb_decode(c)) for c in fs]
        bs = [float(cc.srgb_decode(c)) for c in bs]
        space = "linear (decoded from sRGB)"
    findings = []
    # W3C Compositing and Blending: the source colour is first mixed with the blend result by backdrop alpha.
    mixed = [(1 - ba) * s + ba * BLENDS[blend](b, s) for s, b in zip(fs, bs)]
    out_a = fa + ba * (1 - fa)
    assoc = [fa * m + ba * b * (1 - fa) for m, b in zip(mixed, bs)]
    straight = [c / out_a if out_a > 0 else 0.0 for c in assoc]
    if blend == "screen" and any(v > 1 for v in fs + bs):
        findings.append(finding("WARN", "screen-above-one", "screen assumes values within 0..1; with light above 1 "
                                "it subtracts. Use add for scene-linear light"))
    if mode == "premultiplied" and any(c > fa + 1e-9 for c in fg[:3]):
        findings.append(finding("PASS", "emissive-sample", "associated colour above coverage: an emissive "
                                "contribution, kept as given"))
    if spec.get("decode_srgb"):
        straight_out = [float(cc.srgb_encode(c)) for c in straight]
        assoc_out = [float(cc.srgb_encode(c)) if out_a in (0, 1) else None for c in assoc]
    else:
        straight_out, assoc_out = straight, assoc
    return {"tool": TOOL, "operation": "sample", "input_mode": mode, "blend": blend, "space": space,
            "output_rgba_straight": straight_out + [out_a], "output_rgba_premultiplied": assoc_out + [out_a],
            "output_rgba": (straight_out if mode == "straight" else assoc_out) + [out_a],
            "output_convention": mode, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    # Reference fixture: red at half coverage over opaque blue, values as given.
    r = sample_composite({"foreground": {"rgba": [1, 0, 0, 0.5]}, "background": {"rgba": [0, 0, 1, 1]}})
    assert np.allclose(r["output_rgba"], [0.5, 0, 0.5, 1]), r
    rp = sample_composite({"foreground": {"rgba": [0.5, 0, 0, 0.5]}, "background": {"rgba": [0, 0, 1, 1]},
                           "mode": "premultiplied"})
    assert np.allclose(rp["output_rgba"], [0.5, 0, 0.5, 1]), rp
    rm = sample_composite({"foreground": {"rgba": [0.5, 0.5, 0.5, 1]}, "background": {"rgba": [0.8, 0.4, 0.2, 1]},
                           "blend": "multiply"})
    assert np.allclose(rm["output_rgba"], [0.4, 0.2, 0.1, 1]), rm
    results["sample"] = "PASS"
    rng = np.random.default_rng(3)
    h, w = 24, 32
    a = np.clip(rng.random((h, w)) * 1.4 - 0.2, 0, 1)
    b = np.clip(rng.random((h, w)) * 1.4 - 0.2, 0, 1)
    c = np.clip(rng.random((h, w)) * 1.4 - 0.2, 0, 1)
    ca, cb, cc_ = (rng.random((h, w, 3)) * 3 * x[..., None] for x in (a, b, c))      # associated, HDR allowed
    left = over(*over(ca, a, cb, b), cc_, c)
    right = over(ca, a, *over(cb, b, cc_, c))
    assert np.allclose(left[0], right[0]) and np.allclose(left[1], right[1])
    results["over_associative_hdr"] = "PASS"
    emit = np.zeros((h, w, 3))
    emit[4:8, 4:8] = 2.5
    out, out_a = composite(ca, a, cb, b, emission=emit)
    assert np.allclose(out - over(ca, a, cb, b)[0], emit) and np.allclose(out_a, over(ca, a, cb, b)[1])
    results["emission_adds_without_occluding"] = "PASS"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # A soft-edged disc, straight colour constant orange; the associated copy has colour scaled by alpha.
        yy, xx = np.mgrid[0:64, 0:64]
        alpha = np.clip(18 - np.hypot(xx - 32, yy - 32), 0, 3) / 3
        orange = np.ones((64, 64, 3)) * [0.9, 0.5, 0.1]
        straight = np.concatenate([orange, alpha[..., None]], -1)
        assoc = np.concatenate([orange * alpha[..., None], alpha[..., None]], -1)
        write_image(tmp / "straight.png", straight, bits=16)
        write_image(tmp / "assoc.png", assoc, bits=16)
        ns = argparse.Namespace
        chk = cmd_check(ns(input=tmp / "straight.png", declared="premultiplied"))
        assert chk["evidence"]["edge_colour_suggests"] == "straight" and chk["status"] == "FAIL", chk
        chk2 = cmd_check(ns(input=tmp / "assoc.png", declared="premultiplied"))
        assert chk2["evidence"]["edge_colour_suggests"] == "premultiplied" and chk2["status"] != "FAIL", chk2
        results["check_detects_mislabel"] = "PASS"
        # Composite through files: the straight and associated linear copies give the same result.
        np.save(tmp / "straight.npy", straight)
        np.save(tmp / "assoc.npy", assoc)
        np.save(tmp / "bg.npy", np.concatenate([np.full((64, 64, 3), 0.05), np.ones((64, 64, 1))], -1))
        base = dict(bg=tmp / "bg.npy", bg_alpha="straight", encoding="auto", space="linear", opacity=1.0, offset="0,0",
                    emission=None, emission_gain=1.0, out_alpha="straight", bits=16, force=False)
        cmd_over(ns(fg=tmp / "straight.npy", fg_alpha="straight", out=tmp / "o1.npy", **base))
        cmd_over(ns(fg=tmp / "assoc.npy", fg_alpha="premultiplied", out=tmp / "o2.npy", **base))
        r1, r2 = np.load(tmp / "o1.npy"), np.load(tmp / "o2.npy")
        assert np.max(np.abs(r1 - r2)) < 1e-6, np.max(np.abs(r1 - r2))
        # Associated colour stored as sRGB code values is flagged, because decoding it is exact only at 0 and 1.
        o2 = cmd_over(ns(fg=tmp / "assoc.png", fg_alpha="premultiplied", out=tmp / "o2b.npy", **base))
        assert any(f["code"] == "encoded-associated-input" for f in o2["findings"])
        try:
            cmd_over(ns(fg=tmp / "straight.png", fg_alpha="straight", out=tmp / "o1.npy", **base))
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
        results["over_files_and_overwrite_guard"] = "PASS"
        # HDR survives a float round trip; a PNG write reports clipping.
        hdr = np.concatenate([np.full((8, 8, 3), 4.0), np.full((8, 8, 1), 0.5)], -1)
        np.save(tmp / "hdr.npy", hdr)
        o3 = cmd_over(ns(fg=tmp / "hdr.npy", fg_alpha="straight", out=tmp / "o3.png",
                         **dict(base, bg=tmp / "bg.npy", out_alpha="straight", bits=8)))
        assert any(f["code"] == "clipped-light" for f in o3["findings"]), o3
        o4 = cmd_over(ns(fg=tmp / "hdr.npy", fg_alpha="straight", out=tmp / "o4.npy", **base))
        assert np.load(tmp / "o4.npy")[..., 0].max() > 1.9 and o4["output"]["clipped_fraction"] == 0
        results["hdr_kept_in_float"] = "PASS"
        # Edge extension: transparent pixels hold black; extension must cut the straight-blur fringe.
        cut = straight.copy()
        cut[alpha <= 0, :3] = 0
        write_image(tmp / "cut.png", cut, bits=16)
        e = cmd_edge_extend(ns(input=tmp / "cut.png", out=tmp / "ext.png", method="push-pull", radius=0,
                               threshold=0.0, test_sigma=2.0, encoding="auto", bits=16, force=False))
        assert e["straight_blur_fringe_after"] < 0.25 * e["straight_blur_fringe_before"], e
        ext, _ = read_image(tmp / "ext.png")
        stored, _ = read_image(tmp / "cut.png")
        assert np.array_equal(ext[..., 3], stored[..., 3]), "alpha changed"
        e2 = cmd_edge_extend(ns(input=tmp / "cut.png", out=tmp / "ext2.png", method="rings", radius=6,
                                threshold=0.0, test_sigma=2.0, encoding="auto", bits=16, force=False))
        assert e2["straight_blur_fringe_after"] < 0.25 * e2["straight_blur_fringe_before"], e2
        results["edge_extend_reduces_fringe"] = "PASS"
        s = cmd_sheet(ns(input=tmp / "cut.png", out=tmp / "sheet.png", backgrounds="#000000,#ffffff", plate=None,
                         alpha="straight", encoding="auto", force=False))
        assert s["panels"] == ["#000000", "#ffffff", "alpha"]
        results["sheet"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--encoding", default="auto", choices=["auto", "srgb", "linear"],
                        help="how stored values relate to light (auto: .npy/.hdr linear, others sRGB)")
    common.add_argument("--bits", type=int, default=8, choices=[8, 16], help="PNG bit depth")
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    p = sub.add_parser("over", parents=[common], help="foreground over background")
    p.add_argument("--fg", required=True)
    p.add_argument("--bg", required=True)
    p.add_argument("--fg-alpha", default="straight", choices=["straight", "premultiplied"])
    p.add_argument("--bg-alpha", default="straight", choices=["straight", "premultiplied"])
    p.add_argument("--space", default="linear", choices=["linear", "encoded"])
    p.add_argument("--opacity", type=float, default=1.0)
    p.add_argument("--offset", default="0,0", help="integer x,y position of the foreground on the background")
    p.add_argument("--emission", help="image of light to add without occlusion (linear when .npy/.hdr)")
    p.add_argument("--emission-gain", type=float, default=1.0)
    p.add_argument("--out-alpha", default="straight", choices=["straight", "premultiplied"])
    p.add_argument("--out", required=True)
    for name in ("premultiply", "unpremultiply"):
        p = sub.add_parser(name, parents=[common], help=f"{name} an RGBA file")
        p.add_argument("--input", required=True)
        p.add_argument("--out", required=True)
        p.add_argument("--floor", type=float, default=1e-4, help="unpremultiply: coverage at or below this gets no colour")
    p = sub.add_parser("check", parents=[common], help="evidence for the file's real alpha convention")
    p.add_argument("--input", required=True)
    p.add_argument("--declared", choices=["straight", "premultiplied"], help="the convention the file claims")
    p = sub.add_parser("edge-extend", parents=[common], help="extend edge colour into transparent pixels")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--method", default="push-pull", choices=["push-pull", "rings"])
    p.add_argument("--radius", type=int, default=0, help="limit in pixels (0 = fill everything with push-pull)")
    p.add_argument("--threshold", type=float, default=0.0, help="coverage above which colour is trusted")
    p.add_argument("--test-sigma", type=float, default=2.0, help="blur used to measure the fringe before and after")
    p = sub.add_parser("sheet", parents=[common], help="cutout over test backgrounds")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--alpha", default="straight", choices=["straight", "premultiplied"])
    p.add_argument("--backgrounds", default="#000000,#ffffff,#808080,#00b140")
    p.add_argument("--plate")
    p = sub.add_parser("sample", help="arithmetic on authored RGBA samples")
    p.add_argument("spec", help="JSON: foreground.rgba, background.rgba, mode, blend, decode_srgb, space")
    p.add_argument("--output", help="also write the JSON result here")
    p.add_argument("--force", action="store_true")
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
    if gone and args.command != "sample":
        emit_json(cc.not_run(TOOL, gone, {"operation": args.command}))
        return 0
    try:
        if args.command == "sample":
            report = sample_composite(load_json(args.spec))
            emit_json(report, args.output, args.force, sources=[args.spec])
            return 1 if report["status"] == "FAIL" else 0
        handler = {"over": cmd_over, "check": cmd_check, "edge-extend": cmd_edge_extend, "sheet": cmd_sheet,
                   "premultiply": lambda a: cmd_convert(a, "premultiplied"),
                   "unpremultiply": lambda a: cmd_convert(a, "straight")}[args.command]
        report = handler(args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, getattr(args, "report", None), args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
