#!/usr/bin/env python3
"""Separate and measure the cues a material or surface is read by: value, colour, texture frequency and edges.

Subcommands
  views    diagnostic views of a frame: luminance only, blurred value groups (squint), colour at one equal
           Oklab lightness, chroma, fine detail, edge strength and a plain blur; written as files and/or a
           labelled sheet. Reports how much of the frame's edge structure is carried by colour alone.
  bands    split a frame into macro, meso and micro frequency bands (an exact additive split), write the
           band-toggled variants (no micro, no meso, macro only, and each band visualised), measure each
           band's strength, and with --deliver measure how much of each band survives resizing to the
           delivered size (band sigmas scale with the image).
  regions  compare named regions (rectangles or masks): lightness, chroma, hue, fine and mid texture,
           edge density and bright-highlight share, then for each pair name the channels that carry the
           distinction and flag pairs that differ by colour alone or by nothing measured.

Usage
  material_cue_lab.py views --image frame.png [--encoding srgb] [--groups 5] [--squint 0.01]
                            [--outdir views/] [--sheet views.png] [--output r.json] [--force]
  material_cue_lab.py bands --image frame.png [--encoding srgb] [--micro 1.5] [--macro 8]
                            [--deliver 960x540] [--filter lanczos3] [--outdir bands/] [--sheet b.png]
                            [--output r.json] [--force]
  material_cue_lab.py regions --image frame.png [--encoding srgb] --region wood=x,y,w,h
                              [--region metal=...] [--mask cloth=mask.png] [--output r.json] [--force]
  material_cue_lab.py --self-test
Sigmas are Gaussian standard deviations in pixels of the input frame. Channel thresholds in regions are
starting points for review, stated in the report. Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import tempfile
from itertools import combinations
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _look_image as li  # noqa: E402
from _look_io import (emit_json, finding, overall, parse_named, parse_region, parse_size, read_image,  # noqa: E402
                      write_bytes, write_image)


def load(path, encoding):
    array, info = read_image(path)
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    alpha = array[..., 3] if array.shape[-1] == 4 else None
    lin = li.decode(array[..., :3], "linear" if info["bits"] == "float" else encoding)
    return np.maximum(lin, 0.0), alpha


def codes_of(lin):
    return np.clip(li.srgb_encode(np.clip(lin, 0, None)), 0, 1)


def _save(image, path, force, sources):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return write_bytes(path, buffer.getvalue(), force, sources)


def grey(plane):
    return np.repeat(np.clip(plane, 0, 1)[..., None], 3, axis=-1)


# ---------------------------------------------------------------- views
def make_views(lin, groups, squint_fraction):
    h, w = lin.shape[:2]
    sigma = max(1.0, squint_fraction * max(h, w))
    lab = li.lab_from_linear(lin)
    ok = li.oklab_from_linear(lin)
    lum_codes = codes_of(li.luminance(lin))
    blurred_l = li.gaussian_blur(lab[..., 0], sigma)
    step = 100.0 / groups
    value_groups = (np.floor(np.clip(blurred_l, 0, 99.999) / step) + 0.5) * step / 100.0
    equal = ok.copy()
    equal[..., 0] = 0.7
    equal_codes = codes_of(np.maximum(li.linear_from_oklab(equal), 0))
    chroma = np.hypot(ok[..., 1], ok[..., 2])
    detail = lum_codes - li.gaussian_blur(lum_codes, 2.0)
    edges = li.gradient_magnitude(lab[..., 0] / 100.0)
    edge_scale = max(float(np.percentile(edges, 99)), 1e-6)
    views = {
        "colour": codes_of(lin),
        "luminance": grey(lum_codes),
        f"value-groups-{groups}": grey(li.srgb_encode(li.y_from_lstar(value_groups * 100.0))),
        "colour-at-equal-lightness": equal_codes,
        "chroma": grey(chroma / max(float(np.percentile(chroma, 99)), 1e-6)),
        "fine-detail": grey(0.5 + 4.0 * detail),
        "edge-strength": grey(edges / edge_scale),
        "squint": codes_of(li.gaussian_blur(lin, sigma)),
    }
    colour_edges = np.hypot(*li.sobel(ok[..., 1])) + np.hypot(*li.sobel(ok[..., 2]))
    value_edges = li.gradient_magnitude(ok[..., 0])
    ratio = float(colour_edges.mean() / max(value_edges.mean(), 1e-9))
    return views, {"squint_sigma_px": round(sigma, 2), "value_group_steps": groups,
                   "colour_to_value_edge_ratio": round(ratio, 4)}


def views_command(args):
    lin, _ = load(args.image, args.encoding)
    views, stats = make_views(lin, args.groups, args.squint)
    findings, written = [], {}
    if stats["colour_to_value_edge_ratio"] > 1.0:
        findings.append(finding("WARN", "colour-carries-structure", "more of the frame's edges are hue or chroma "
                                "changes than lightness changes; check the read in greyscale and under colour-vision "
                                "simulation before relying on it", ratio=stats["colour_to_value_edge_ratio"]))
    if args.outdir:
        for name, codes in views.items():
            written[name] = write_image(Path(args.outdir) / f"{name}.png", codes, bits=8, force=args.force,
                                        sources=[args.image])
    result = {"tool": "material_cue_lab", "operation": "views", "image": str(args.image), **stats,
              "views": list(views), "written": written, "findings": findings, "status": overall(findings)}
    if args.sheet:
        cells = [(v, k) for k, v in views.items()]
        result["sheet"] = _save(li.contact_sheet(cells, 4, title="diagnostic views"), args.sheet, args.force,
                                [args.image])
    return result


# ---------------------------------------------------------------- bands
def band_energy(codes, micro, macro):
    lum = codes @ li.LUMA
    low, mid, high = li.band_split(lum, micro, macro)
    return {"macro": float(low.std()), "meso": float(mid.std()), "micro": float(high.std())}


def bands_command(args):
    lin, alpha = load(args.image, args.encoding)
    codes = codes_of(lin)
    low, mid, high = li.band_split(codes, args.micro, args.macro)
    variants = {"all": codes, "no-micro": low + mid, "no-meso": low + high, "macro-only": low,
                "micro-visualised": 0.5 + 4.0 * high, "meso-visualised": 0.5 + 2.0 * mid}
    source = band_energy(codes, args.micro, args.macro)
    result = {"tool": "material_cue_lab", "operation": "bands", "image": str(args.image),
              "sigmas_px": {"micro_below": args.micro, "macro_above": args.macro},
              "band_rms_code": {k: round(v, 5) for k, v in source.items()}}
    findings = []
    if args.deliver:
        w, h = parse_size(args.deliver)
        scale = w / lin.shape[1]
        if abs(h / lin.shape[0] - scale) > 0.02:
            findings.append(finding("WARN", "aspect-change", "the delivered size changes the aspect ratio; band scaling "
                                    "uses the horizontal factor"))
        small_lin, _ = li.resize_premultiplied(lin, alpha, w, h, args.filter)
        small = codes_of(np.maximum(small_lin, 0))
        micro_d, macro_d = max(args.micro * scale, 0.3), max(args.macro * scale, 0.6)
        delivered = band_energy(small, micro_d, macro_d)
        survival = {k: round(delivered[k] / source[k], 4) if source[k] > 1e-6 else None for k in source}
        result["delivered"] = {"size": [w, h], "filter": args.filter, "scale": round(scale, 4),
                               "band_rms_code": {k: round(v, 5) for k, v in delivered.items()}, "survival": survival}
        for band, value in survival.items():
            if value is not None and value < 0.5:
                findings.append(finding("WARN", "band-lost", f"only {value:.0%} of the {band} band survives at "
                                        f"{w}x{h}; a cue carried there will not read at delivery", band=band))
        if args.outdir:
            result["delivered_output"] = write_image(Path(args.outdir) / "delivered.png", small, bits=8,
                                                     force=args.force, sources=[args.image])
    written = {}
    if args.outdir:
        for name, v in variants.items():
            written[name] = write_image(Path(args.outdir) / f"{name}.png", np.clip(v, 0, 1), bits=8,
                                        force=args.force, sources=[args.image])
    result["written"] = written
    if args.sheet:
        cells = [(np.clip(v, 0, 1), k) for k, v in variants.items()]
        result["sheet"] = _save(li.contact_sheet(cells, 3, title=f"bands: micro < {args.micro}px < meso < {args.macro}px"),
                                args.sheet, args.force, [args.image])
    result["findings"] = findings
    result["status"] = overall(findings)
    return result


# ---------------------------------------------------------------- regions
THRESHOLDS = {"lightness_dl": 8.0, "chroma_dc": 0.03, "hue_deg": 20.0, "texture_ratio": 1.5, "edge_ratio": 1.5,
              "highlight_share": 0.05, "flat_texture_rms": 0.002, "flat_edge_density": 0.002}


def region_masks(args, shape):
    masks = {}
    for name, text in parse_named(args.region, "region").items():
        x, y, w, h = parse_region(text, shape)
        m = np.zeros(shape[:2], bool)
        m[y:y + h, x:x + w] = True
        masks[name] = m
    for name, path in parse_named(args.mask, "mask").items():
        if name in masks:
            raise ValueError(f"{name} is both a region and a mask")
        array, _ = read_image(path)
        if array.shape[:2] != shape[:2]:
            raise ValueError(f"mask {path} is not the frame's size")
        masks[name] = array[..., 0] > 0.5
    if len(masks) < 1:
        raise ValueError("give at least one --region or --mask")
    for name, m in masks.items():
        if m.sum() < 16:
            raise ValueError(f"region {name} has fewer than 16 pixels")
    return masks


def describe(lin, masks):
    lab = li.lab_from_linear(lin)
    ok = li.oklab_from_linear(lin)
    lum_codes = codes_of(li.luminance(lin))
    micro = lum_codes - li.gaussian_blur(lum_codes, 1.5)
    meso = li.gaussian_blur(lum_codes, 1.5) - li.gaussian_blur(lum_codes, 8.0)
    edges = li.gradient_magnitude(lab[..., 0] / 100.0)
    out = {}
    for name, m in masks.items():
        a, b = ok[..., 1][m], ok[..., 2][m]
        chroma = np.hypot(a, b)
        hue = None
        if chroma.sum() > 1e-9:
            hue = float(np.degrees(np.arctan2((chroma * b / np.maximum(chroma, 1e-12)).sum(),
                                              (chroma * a / np.maximum(chroma, 1e-12)).sum())) % 360)
        mean_lab = lab[m].mean(axis=0)
        out[name] = {"pixels": int(m.sum()), "lightness_mean": round(float(lab[..., 0][m].mean()), 3),
                     "lightness_sd": round(float(lab[..., 0][m].std()), 3), "chroma_mean": round(float(chroma.mean()), 5),
                     "hue_degrees": None if hue is None else round(hue, 2),
                     "micro_texture_rms": round(float(micro[m].std()), 5), "meso_texture_rms": round(float(meso[m].std()), 5),
                     "edge_density": round(float(edges[m].mean()), 5),
                     "highlight_share": round(float(np.mean(lab[..., 0][m] >= 90.0)), 5),
                     "_lab": mean_lab}
    return out


def _ratio(a, b, floor):
    """Larger over smaller, with both raised to a floor below which the channel is treated as flat, so
    two featureless regions do not differ by an arbitrary ratio of quantisation noise."""
    lo, hi = sorted((max(a, floor), max(b, floor)))
    return hi / lo


def compare(stats):
    rows, findings = [], []
    for (na, a), (nb, b) in combinations(stats.items(), 2):
        dl = b["lightness_mean"] - a["lightness_mean"]
        dc = b["chroma_mean"] - a["chroma_mean"]
        dh = None
        if a["hue_degrees"] is not None and b["hue_degrees"] is not None:
            dh = abs((b["hue_degrees"] - a["hue_degrees"] + 180) % 360 - 180)
        tex = _ratio(a["micro_texture_rms"] + a["meso_texture_rms"], b["micro_texture_rms"] + b["meso_texture_rms"],
                     THRESHOLDS["flat_texture_rms"])
        edge = _ratio(a["edge_density"], b["edge_density"], THRESHOLDS["flat_edge_density"])
        carried = []
        if abs(dl) >= THRESHOLDS["lightness_dl"]:
            carried.append("lightness")
        if abs(dc) >= THRESHOLDS["chroma_dc"]:
            carried.append("chroma")
        if dh is not None and dh >= THRESHOLDS["hue_deg"] and min(a["chroma_mean"], b["chroma_mean"]) >= THRESHOLDS["chroma_dc"]:
            carried.append("hue")
        if tex >= THRESHOLDS["texture_ratio"]:
            carried.append("texture")
        if edge >= THRESHOLDS["edge_ratio"]:
            carried.append("edges")
        if abs(b["highlight_share"] - a["highlight_share"]) >= THRESHOLDS["highlight_share"]:
            carried.append("highlights")
        de = float(li.delta_e2000(a["_lab"], b["_lab"]))
        row = {"pair": [na, nb], "delta_lightness": round(dl, 3), "delta_chroma": round(dc, 5),
               "delta_hue_degrees": None if dh is None else round(dh, 2), "texture_ratio": round(tex, 3),
               "edge_ratio": round(edge, 3), "de2000_of_means": round(de, 3), "carried_by": carried}
        rows.append(row)
        if not carried:
            findings.append(finding("WARN", "indistinct", f"{na} and {nb} differ in no measured channel; if they must "
                                    "read as different materials, change the channel the story allows", pair=[na, nb]))
        elif set(carried) <= {"chroma", "hue"}:
            findings.append(finding("WARN", "colour-only", f"{na} and {nb} differ only in colour; they will merge in "
                                    "greyscale, low light and some colour-vision types", pair=[na, nb]))
    return rows, findings


def regions_command(args):
    lin, _ = load(args.image, args.encoding)
    masks = region_masks(args, lin.shape)
    stats = describe(lin, masks)
    rows, findings = compare(stats) if len(stats) > 1 else ([], [])
    for s in stats.values():
        s.pop("_lab")
    return {"tool": "material_cue_lab", "operation": "regions", "image": str(args.image), "regions": stats,
            "pairs": rows, "thresholds": THRESHOLDS, "findings": findings, "status": overall(findings),
            "note": "A measured difference is not a read: confirm on target geometry, under the intended light, "
                    "in motion and at delivery size."}


# ---------------------------------------------------------------- command line
def self_test():
    checks = {}
    parser = build_parser()
    import contextlib
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rng = np.random.default_rng(9)
        h, w = 64, 192
        lin = np.zeros((h, w, 3))
        grey_lin = li.srgb_decode(np.array([0.55, 0.55, 0.55]))
        lin[:, :64] = grey_lin                                                     # flat grey
        ok_grey = li.oklab_from_linear(grey_lin)
        lin[:, 64:128] = li.linear_from_oklab(np.array([ok_grey[0], 0.06, 0.04]))  # same lightness, warmer
        rough = 0.55 + 0.12 * rng.standard_normal((h, 64))
        lin[:, 128:] = li.srgb_decode(np.clip(rough, 0, 1))[..., None]            # textured grey
        frame = tmp / "f.png"
        write_image(frame, li.srgb_encode(lin), bits=16)
        r = regions_command(parser.parse_args(["regions", "--image", str(frame), "--region", "grey=4,4,56,56",
                                               "--region", "warm=68,4,56,56", "--region", "textured=132,4,56,56"]))
        pairs = {tuple(p["pair"]): p for p in r["pairs"]}
        checks["colour_only_pair_flagged"] = "lightness" not in pairs[("grey", "warm")]["carried_by"] and \
            any(f["code"] == "colour-only" for f in r["findings"])
        checks["texture_pair_found"] = "texture" in pairs[("grey", "textured")]["carried_by"]
        with contextlib.redirect_stdout(io.StringIO()):
            v = views_command(parser.parse_args(["views", "--image", str(frame), "--outdir", str(tmp / "v"),
                                                 "--sheet", str(tmp / "v.png")]))
        checks["views_written"] = len(v["written"]) == 8 and Path(v["sheet"]).is_file()
        # bands: a fine checker survives at full size and vanishes at half size; the coarse ramp survives
        yy, xx = np.mgrid[0:128, 0:128]
        fine = 0.5 + 0.15 * (((xx // 1) + (yy // 1)) % 2 * 2 - 1)
        coarse = 0.2 * np.sin(xx / 128 * 2 * np.pi)
        tex = np.clip(fine + coarse, 0, 1)
        write_image(tmp / "t.png", np.repeat(tex[..., None], 3, -1), bits=16)
        b = bands_command(parser.parse_args(["bands", "--image", str(tmp / "t.png"), "--micro", "1.0",
                                             "--macro", "12", "--deliver", "64x64", "--outdir", str(tmp / "b")]))
        s = b["delivered"]["survival"]
        checks["micro_band_lost_at_half_size"] = s["micro"] < 0.2 and s["macro"] > 0.8
        recon = sum(li.band_split(tex, 1.0, 12.0))
        checks["band_split_exact"] = float(np.abs(recon - tex).max()) < 1e-12
        try:
            bands_command(parser.parse_args(["bands", "--image", str(tmp / "t.png"), "--outdir", str(tmp / "b")]))
            checks["refuses_overwrite"] = False
        except FileExistsError:
            checks["refuses_overwrite"] = True
    ok = all(checks.values())
    return {"tool": "material_cue_lab", "self_test": "PASS" if ok else "FAILED", "checks": checks}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("views", help="diagnostic views of a frame")
    p.add_argument("--groups", type=int, default=5, help="lightness steps in the value-groups view")
    p.add_argument("--squint", type=float, default=0.01, help="blur sigma as a fraction of the longer side")
    p.add_argument("--outdir")
    p.add_argument("--sheet")
    p = sub.add_parser("bands", help="macro, meso and micro bands and their survival at delivery size")
    p.add_argument("--micro", type=float, default=1.5, help="detail finer than this sigma (px) is micro")
    p.add_argument("--macro", type=float, default=8.0, help="structure coarser than this sigma (px) is macro")
    p.add_argument("--deliver", help="WIDTHxHEIGHT to measure band survival at")
    p.add_argument("--filter", default="lanczos3", choices=sorted(li.FILTERS))
    p.add_argument("--outdir")
    p.add_argument("--sheet")
    p = sub.add_parser("regions", help="compare named material regions")
    p.add_argument("--region", action="append", default=[], help="NAME=x,y,w,h (repeatable)")
    p.add_argument("--mask", action="append", default=[], help="NAME=mask.png, white inside (repeatable)")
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
        parser.error("choose views, bands or regions, or --self-test")
    try:
        if args.command == "views" and args.groups < 2:
            raise ValueError("--groups must be >= 2")
        if args.command == "bands" and not 0 < args.micro < args.macro:
            raise ValueError("need 0 < --micro < --macro")
        handler = {"views": views_command, "bands": bands_command, "regions": regions_command}[args.command]
        result = handler(args)
        emit_json(result, args.output, args.force, sources=[args.image])
        return 1 if result["status"] == "FAIL" else 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"tool": "material_cue_lab", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
