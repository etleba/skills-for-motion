#!/usr/bin/env python3
"""Build look assets: 3D .cube LUTs, applied LUT proofs, grain plates and sequences, and exposure by
saturation wedge sheets.

Subcommands
  cube-lut   write a 3D .cube LUT from lift/gamma/gain/saturation controls (model lgg, the original
             controls, now safe for negative lift) or from an ASC CDL (model cdl: slope, offset, power,
             saturation); the file is read back and checked before it is reported written.
  apply-lut  apply a 1D or 3D .cube (trilinear or tetrahedral) to an image's code values, as a proof of
             what the LUT does to real frames; reports how much of the image fell outside the LUT domain.
  grain      generate a monochrome or colour grain plate of a given strength and size, or a sequence that
             is static (one seed), fresh (a new seed per frame) or boils (a short cycle of seeds); with
             --overlay, add it to a folder of frames with a mid-tone response. Reports the measured
             strength, the grain size implied by the measured autocorrelation, and frame-to-frame correlation.
  wedge      lay out one still across exposure (stops) and saturation (Oklab chroma scale) as a labelled
             sheet; exposure acts on linear light, not on encoded values.

Usage
  lookdev_builder.py cube-lut [--model lgg|cdl] [--size 33] [--lift L --gamma G --gain K --saturation S]
                              [--slope r,g,b --offset r,g,b --power r,g,b --cdl-saturation S] [--title T]
                              --output look.cube [--force]
  lookdev_builder.py apply-lut --lut look.cube --input frame.png [--interpolation trilinear|tetrahedral]
                               --output proof.png [--bits 8|16] [--force]
  lookdev_builder.py grain [--width 1920 --height 1080] [--sigma 14] [--size 0] [--colour] [--seed 1]
                           [--frames N --temporal static|fresh|boil --boil-cycle 3 --boil-hold 1] [--overlay frames/]
                           --output plate.png | --outdir seq/ [--force]
  lookdev_builder.py wedge --input frame.png [--encoding srgb] [--exposures -1,0,1] [--saturations .75,1,1.25]
                           [--tone none|clip|reinhard|aces-fit|hable] --output sheet.png [--report r.json] [--force]
  lookdev_builder.py --self-test
--sigma is in 8-bit code levels around mid grey (the plate is 128 + noise), as in the original tool.
Needs numpy; images need Pillow. Exit 0 done, 1 a FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _look_image as li  # noqa: E402
from _look_io import (emit_json, finding, finite, list_frames, overall, read_image, write_bytes,  # noqa: E402
                      write_image, write_text)


# ---------------------------------------------------------------- .cube files
def lut_lgg(rgb, lift=0.0, gamma=1.0, gain=1.0, saturation=1.0):
    """The original builder's controls: clamp((x + lift)^(1/gamma) * gain), then saturation about Rec. 709
    luma. The base is clamped at 0 before the power, so a negative lift crushes instead of failing."""
    base = np.maximum(np.asarray(rgb, dtype=np.float64) + lift, 0.0)
    out = np.clip(base ** (1.0 / max(gamma, 1e-6)) * gain, 0.0, 1.0)
    luma = out @ li.LUMA
    return np.clip(luma[..., None] + (out - luma[..., None]) * saturation, 0.0, 1.0)


def lattice(n):
    """Cube lattice in file order: red changes fastest, then green, then blue."""
    b, g, r = np.meshgrid(*(np.linspace(0, 1, n),) * 3, indexing="ij")
    return np.stack([r, g, b], axis=-1).reshape(-1, 3)


def cube_text(table, n, title, domain_min=(0, 0, 0), domain_max=(1, 1, 1)):
    lines = [f'TITLE "{title}"', f"LUT_3D_SIZE {n}",
             "DOMAIN_MIN " + " ".join(f"{v:g}" for v in domain_min),
             "DOMAIN_MAX " + " ".join(f"{v:g}" for v in domain_max)]
    lines += [" ".join(f"{v:.6f}" for v in row) for row in table]
    return "\n".join(lines) + "\n"


def read_cube(path):
    """Parse an Adobe/Resolve .cube: TITLE, LUT_1D_SIZE or LUT_3D_SIZE, DOMAIN_MIN/MAX (or the
    LUT_*_INPUT_RANGE variant), comments and data rows. Returns a dict with kind, size, domain and table
    (3D: array [b][g][r][3]; 1D: array [n][3])."""
    kind = size = None
    dmin, dmax, rows, title = np.zeros(3), np.ones(3), [], None
    for number, raw in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        head = line.split()[0].upper()
        if head == "TITLE":
            title = line[5:].strip().strip('"')
        elif head in ("LUT_3D_SIZE", "LUT_1D_SIZE"):
            kind, size = ("3d" if "3D" in head else "1d"), int(line.split()[1])
        elif head == "DOMAIN_MIN":
            dmin = np.array([float(v) for v in line.split()[1:4]])
        elif head == "DOMAIN_MAX":
            dmax = np.array([float(v) for v in line.split()[1:4]])
        elif head in ("LUT_3D_INPUT_RANGE", "LUT_1D_INPUT_RANGE"):
            lo, hi = (float(v) for v in line.split()[1:3])
            dmin, dmax = np.full(3, lo), np.full(3, hi)
        elif re.match(r"^[-+0-9.eE]", head):
            values = [float(v) for v in line.split()]
            if len(values) != 3:
                raise ValueError(f"{path}:{number}: a data row needs three numbers")
            rows.append(values)
        else:
            raise ValueError(f"{path}:{number}: unknown keyword {head}")
    if kind is None:
        raise ValueError("no LUT_1D_SIZE or LUT_3D_SIZE line")
    expected = size ** 3 if kind == "3d" else size
    if len(rows) != expected:
        raise ValueError(f"{kind} LUT of size {size} needs {expected} rows, found {len(rows)}")
    if np.any(dmax <= dmin):
        raise ValueError("DOMAIN_MAX must exceed DOMAIN_MIN on every channel")
    table = np.array(rows, dtype=np.float64)
    if kind == "3d":
        table = table.reshape(size, size, size, 3)
    return {"kind": kind, "size": size, "domain_min": dmin, "domain_max": dmax, "table": table, "title": title}


def apply_cube(lut, rgb, interpolation="trilinear"):
    """Apply a parsed LUT to code values. Inputs are clamped to the domain (and the clamped share reported)."""
    rgb = np.asarray(rgb, dtype=np.float64)[..., :3]
    dmin, dmax = lut["domain_min"], lut["domain_max"]
    outside = float(np.mean(np.any((rgb < dmin - 1e-9) | (rgb > dmax + 1e-9), axis=-1)))
    n = lut["size"]
    pos = np.clip((rgb - dmin) / (dmax - dmin), 0.0, 1.0) * (n - 1)
    if lut["kind"] == "1d":
        out = np.empty_like(pos)
        grid = np.arange(n)
        for c in range(3):
            out[..., c] = np.interp(pos[..., c], grid, lut["table"][:, c])
        return out, outside
    t = lut["table"]
    i0 = np.minimum(np.floor(pos).astype(int), n - 2)
    f = pos - i0
    r0, g0, b0 = i0[..., 0], i0[..., 1], i0[..., 2]
    def c(dr, dg, db):
        return t[b0 + db, g0 + dg, r0 + dr]
    fr, fg, fb = f[..., 0:1], f[..., 1:2], f[..., 2:3]
    if interpolation == "trilinear":
        c00 = c(0, 0, 0) * (1 - fr) + c(1, 0, 0) * fr
        c10 = c(0, 1, 0) * (1 - fr) + c(1, 1, 0) * fr
        c01 = c(0, 0, 1) * (1 - fr) + c(1, 0, 1) * fr
        c11 = c(0, 1, 1) * (1 - fr) + c(1, 1, 1) * fr
        return (c00 * (1 - fg) + c10 * fg) * (1 - fb) + (c01 * (1 - fg) + c11 * fg) * fb, outside
    if interpolation != "tetrahedral":
        raise ValueError("interpolation must be trilinear or tetrahedral")
    c000, c111 = c(0, 0, 0), c(1, 1, 1)
    cases = [
        ((fr >= fg) & (fg >= fb), (1 - fr) * c000 + (fr - fg) * c(1, 0, 0) + (fg - fb) * c(1, 1, 0) + fb * c111),
        ((fr >= fb) & (fb > fg), (1 - fr) * c000 + (fr - fb) * c(1, 0, 0) + (fb - fg) * c(1, 0, 1) + fg * c111),
        ((fb > fr) & (fr >= fg), (1 - fb) * c000 + (fb - fr) * c(0, 0, 1) + (fr - fg) * c(1, 0, 1) + fg * c111),
        ((fg > fr) & (fr >= fb), (1 - fg) * c000 + (fg - fr) * c(0, 1, 0) + (fr - fb) * c(1, 1, 0) + fb * c111),
        ((fg >= fb) & (fb > fr), (1 - fg) * c000 + (fg - fb) * c(0, 1, 0) + (fb - fr) * c(0, 1, 1) + fr * c111),
    ]
    out = (1 - fb) * c000 + (fb - fg) * c(0, 0, 1) + (fg - fr) * c(0, 1, 1) + fr * c111    # fb > fg > fr
    for mask, value in reversed(cases):
        out = np.where(mask, value, out)
    return out, outside


def build_cube(args):
    n = args.size
    if not 2 <= n <= 129:
        raise ValueError("--size must be between 2 and 129")
    points = lattice(n)
    if args.model == "lgg":
        table = lut_lgg(points, args.lift, args.gamma, args.gain, args.saturation)
        controls = {"lift": args.lift, "gamma": args.gamma, "gain": args.gain, "saturation": args.saturation}
    else:
        trip = lambda s: [float(v) for v in s.split(",")] if "," in s else float(s)
        controls = {"slope": trip(args.slope), "offset": trip(args.offset), "power": trip(args.power),
                    "saturation": args.cdl_saturation}
        table = np.clip(li.asc_cdl(points, controls["slope"], controls["offset"], controls["power"],
                                   controls["saturation"]), 0.0, 1.0)
    written = write_text(args.output, cube_text(table, n, args.title), args.force)
    back = read_cube(written)
    findings = []
    deviation = float(np.abs(back["table"].reshape(-1, 3) - points).max())
    neutral = back["table"][np.arange(n), np.arange(n), np.arange(n)]
    if np.any(np.diff(neutral, axis=0) < -1e-6):
        findings.append(finding("WARN", "non-monotonic-neutral", "the grey axis reverses somewhere; tones will invert"))
    flat = int(np.sum(np.all(np.abs(np.diff(neutral, axis=0)) < 1e-9, axis=1)))
    if flat:
        findings.append(finding("WARN", "flat-steps", f"{flat} grey-axis steps map to one value; detail there is "
                                "crushed or clipped", steps=flat))
    return {"tool": "lookdev_builder", "operation": "cube-lut", "status": overall(findings), "output": written,
            "model": args.model, "controls": controls, "size": n, "rows_read_back": int(back["table"].size // 3),
            "max_deviation_from_identity": round(deviation, 6), "findings": findings}


def apply_lut_command(args):
    lut = read_cube(args.lut)
    array, info = read_image(args.input)
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    alpha = array[..., 3:4] if array.shape[-1] == 4 else None
    out, outside = apply_cube(lut, array[..., :3], args.interpolation)
    findings = []
    if outside > 0.001:
        findings.append(finding("WARN", "outside-domain", f"{outside:.2%} of pixels lie outside the LUT domain and were "
                                "clamped; check that the frame is in the encoding the LUT was built for",
                                fraction=round(outside, 6)))
    if info["bits"] == "float":
        findings.append(finding("WARN", "float-input", "a float image was fed to a LUT; a .cube expects the code values "
                                "of the space it was built for"))
    written = write_image(args.output, out if alpha is None else np.concatenate([out, alpha], -1),
                          bits=args.bits, force=args.force, sources=[args.input, args.lut])
    change = np.abs(np.clip(out, 0, 1) - np.clip(array[..., :3], 0, 1))
    return {"tool": "lookdev_builder", "operation": "apply-lut", "status": overall(findings), "output": written,
            "lut": {"kind": lut["kind"], "size": lut["size"], "title": lut["title"],
                    "domain": [lut["domain_min"].tolist(), lut["domain_max"].tolist()]},
            "interpolation": args.interpolation, "outside_domain_fraction": round(outside, 6),
            "mean_code_change": round(float(change.mean()), 6), "max_code_change": round(float(change.max()), 6),
            "findings": findings}


def grain_field(width, height, sigma_levels, size, colour, seed):
    """Plate values in 0..1: mid grey 0.5 plus grain whose standard deviation is sigma_levels / 255."""
    return 0.5 + li.make_grain((height, width), sigma_levels / 255.0, size, seed, colour)


def correlation_size(plate):
    """Grain size implied by the lag-1 autocorrelation of a Gaussian-blurred field: rho = exp(-1 / (4 s^2))."""
    g = plate[..., 0] - plate[..., 0].mean()
    rho = float((g[:, 1:] * g[:, :-1]).mean() / max((g * g).mean(), 1e-12))
    return rho, (round(math.sqrt(-1.0 / (4.0 * math.log(rho))), 3) if 0 < rho < 0.999 else 0.0)


def grain_command(args):
    if args.width < 8 or args.height < 8:
        raise ValueError("grain plates need at least 8x8 pixels")
    sigma = finite(args.sigma, "--sigma", minimum=0)
    findings = []
    if args.frames <= 1 and not args.overlay:
        if not args.output:
            raise ValueError("a single plate needs --output")
        plate = grain_field(args.width, args.height, sigma, args.size, args.colour, args.seed)
        if np.mean((plate <= 0) | (plate >= 1)) > 0.001:
            findings.append(finding("WARN", "plate-clips", "the plate clips at 0 or 1; lower --sigma"))
        written = write_image(args.output, np.clip(plate if args.colour else plate[..., :1], 0, 1), bits=args.bits,
                              force=args.force)
        rho, implied = correlation_size(plate)
        return {"tool": "lookdev_builder", "operation": "grain", "status": overall(findings), "output": written,
                "measured_sigma_levels": round(float(plate[..., 0].std() * 255), 3), "lag1_correlation": round(rho, 4),
                "implied_grain_size_px": implied, "seed": args.seed, "findings": findings}
    if not args.outdir:
        raise ValueError("a sequence or overlay needs --outdir")
    sources = list_frames(args.overlay, args.pattern) if args.overlay else None
    count = len(sources) if sources else args.frames
    seeds = []
    for i in range(count):
        if args.temporal == "static":
            seeds.append(args.seed)
        elif args.temporal == "fresh":
            seeds.append(args.seed + i)
        else:
            seeds.append(args.seed + (i // max(args.boil_hold, 1)) % max(args.boil_cycle, 1))
    plates, written = [], []
    for i in range(count):
        if sources:
            array, _ = read_image(sources[i])
            if array.shape[-1] == 1:
                array = np.repeat(array, 3, axis=-1)
            h, w = array.shape[:2]
            plate = grain_field(w, h, sigma, args.size, args.colour, seeds[i])
            y = np.clip(array[..., :3] @ li.LUMA, 0, 1)
            out = array[..., :3] + (plate - 0.5) * (4.0 * y * (1.0 - y))[..., None]
            if array.shape[-1] == 4:
                out = np.concatenate([out, array[..., 3:4]], -1)
            target = Path(args.outdir) / Path(sources[i]).name
            written.append(write_image(target, np.clip(out, 0, 1), bits=args.bits, force=args.force,
                                       sources=[sources[i]]))
        else:
            plate = grain_field(args.width, args.height, sigma, args.size, args.colour, seeds[i])
            target = Path(args.outdir) / f"grain.{i:04d}.png"
            written.append(write_image(target, np.clip(plate, 0, 1), bits=args.bits, force=args.force))
        plates.append(plate[..., 0] - 0.5)
    corr = [round(float(np.corrcoef(a.ravel(), b.ravel())[0, 1]), 4) for a, b in zip(plates, plates[1:])]
    rho, implied = correlation_size(np.stack([plates[0] + 0.5] * 3, -1))
    return {"tool": "lookdev_builder", "operation": "grain", "status": overall(findings), "frames": len(written),
            "outdir": str(Path(args.outdir).resolve()), "temporal": args.temporal, "seeds": seeds,
            "frame_to_frame_correlation": corr, "implied_grain_size_px": implied,
            "note": "static grain stays fixed to the screen; fresh grain changes every frame; boil repeats a short "
                    "cycle. Judge it moving, at delivery size, after encoding.", "findings": findings}


def wedge_command(args):
    exposures = [float(v) for v in args.exposures.split(",")]
    saturations = [float(v) for v in args.saturations.split(",")]
    array, info = read_image(args.input)
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    lin = li.decode(array[..., :3], "linear" if info["bits"] == "float" else args.encoding)
    cells, rows = [], []
    for sat in saturations:
        for ev in exposures:
            codes, report = li.apply_look(lin, {"exposure": ev, "saturation": sat, "tone": args.tone})
            cells.append((codes, f"EV {ev:+.2f} / sat {sat:.2f}"))
            rows.append({"exposure": ev, "saturation": sat, "clipped_code_fraction": report["clipped_code_fraction"],
                         "metrics": li.frame_metrics(li.srgb_decode(codes))})
    sheet = li.contact_sheet(cells, len(exposures), title=f"exposure x saturation, tone {args.tone}")
    buffer = io.BytesIO()
    sheet.save(buffer, format="PNG")
    written = write_bytes(args.output, buffer.getvalue(), args.force, [args.input])
    return {"tool": "lookdev_builder", "operation": "wedge", "status": "PASS", "output": written,
            "order": list(li.LOOK_ORDER), "cells": rows}


def self_test():
    checks = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        parser = build_parser()
        ident = build_cube(parser.parse_args(["cube-lut", "--size", "9", "--output", str(tmp / "id.cube")]))
        checks["identity_lut_is_identity"] = ident["max_deviation_from_identity"] < 1e-6 and ident["rows_read_back"] == 729
        neg = build_cube(parser.parse_args(["cube-lut", "--size", "5", "--lift", "-0.1", "--gamma", "1.2",
                                            "--output", str(tmp / "neg.cube")]))
        checks["negative_lift_no_longer_crashes"] = neg["rows_read_back"] == 125
        cdl = build_cube(parser.parse_args(["cube-lut", "--model", "cdl", "--size", "17", "--slope", "1.1,1.0,0.9",
                                            "--offset", "0.01", "--power", "1.0", "--cdl-saturation", "0.8",
                                            "--output", str(tmp / "cdl.cube")]))
        lut = read_cube(cdl["output"])
        probe = np.array([[0.25, 0.5, 0.75], [0.1, 0.1, 0.1]])
        direct = np.clip(li.asc_cdl(probe, [1.1, 1.0, 0.9], 0.01, 1.0, 0.8), 0, 1)
        tri, _ = apply_cube(lut, probe, "trilinear")
        tet, _ = apply_cube(lut, probe, "tetrahedral")
        checks["cdl_lut_reproduces_cdl"] = float(np.abs(tri - direct).max()) < 2e-3 and float(np.abs(tet - direct).max()) < 2e-3
        on_lattice = lattice(17)[[100, 2000, 4000]]
        a, _ = apply_cube(lut, on_lattice, "tetrahedral")
        b, _ = apply_cube(lut, on_lattice, "trilinear")
        checks["lattice_points_exact"] = float(np.abs(a - b).max()) < 1e-9
        # grain: strength and size come out as asked, and the temporal modes behave
        g = grain_field(256, 256, 20, 2.0, False, 5)
        rho, implied = correlation_size(g)
        checks["grain_strength_and_size"] = abs(g[..., 0].std() * 255 - 20) < 1.0 and abs(implied - 2.0) < 0.35
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            static = grain_command(parser.parse_args(["grain", "--width", "64", "--height", "64", "--frames", "3",
                                                      "--temporal", "static", "--outdir", str(tmp / "s")]))
            fresh = grain_command(parser.parse_args(["grain", "--width", "64", "--height", "64", "--frames", "3",
                                                     "--temporal", "fresh", "--outdir", str(tmp / "f")]))
            boil = grain_command(parser.parse_args(["grain", "--width", "64", "--height", "64", "--frames", "4",
                                                    "--temporal", "boil", "--boil-cycle", "2", "--outdir", str(tmp / "b")]))
        checks["temporal_modes"] = (min(static["frame_to_frame_correlation"]) > 0.999
                                    and max(abs(c) for c in fresh["frame_to_frame_correlation"]) < 0.2
                                    and boil["seeds"] == [1, 2, 1, 2])
        # wedge in linear light: +1 stop doubles linear median of an unclipped frame
        lin = np.tile(np.linspace(0.02, 0.3, 64)[None, :, None], (32, 1, 3))
        write_image(tmp / "f.png", li.srgb_encode(lin), bits=16)
        with contextlib.redirect_stdout(io.StringIO()):
            w = wedge_command(parser.parse_args(["wedge", "--input", str(tmp / "f.png"), "--exposures", "0,1",
                                                 "--saturations", "1", "--output", str(tmp / "w.png")]))
        m0, m1 = (c["metrics"]["median_luminance"] for c in w["cells"])
        checks["wedge_exposure_in_linear_light"] = abs(m1 / m0 - 2.0) < 0.02
        write_image(tmp / "p.png", np.clip(lattice(4).reshape(4, 16, 3), 0, 1), bits=16)
        with contextlib.redirect_stdout(io.StringIO()):
            r = apply_lut_command(parser.parse_args(["apply-lut", "--lut", str(tmp / "id.cube"), "--input",
                                                     str(tmp / "p.png"), "--output", str(tmp / "p2.png"), "--bits", "16"]))
        checks["identity_apply_changes_nothing"] = r["max_code_change"] < 1e-4
        try:
            build_cube(parser.parse_args(["cube-lut", "--size", "5", "--output", str(tmp / "neg.cube")]))
            checks["refuses_overwrite"] = False
        except FileExistsError:
            checks["refuses_overwrite"] = True
        bad = tmp / "bad.cube"
        bad.write_text("LUT_3D_SIZE 2\n0 0 0\n1 1 1\n")
        try:
            read_cube(bad)
            checks["short_cube_rejected"] = False
        except ValueError:
            checks["short_cube_rejected"] = True
    ok = all(checks.values())
    return {"tool": "lookdev_builder", "self_test": "PASS" if ok else "FAILED", "checks": checks}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("cube-lut", help="write a 3D .cube LUT")
    p.add_argument("--model", choices=("lgg", "cdl"), default="lgg")
    p.add_argument("--size", type=int, default=33)
    p.add_argument("--lift", type=float, default=0.0)
    p.add_argument("--gamma", type=float, default=1.0)
    p.add_argument("--gain", type=float, default=1.0)
    p.add_argument("--saturation", type=float, default=1.0)
    p.add_argument("--slope", default="1")
    p.add_argument("--offset", default="0")
    p.add_argument("--power", default="1")
    p.add_argument("--cdl-saturation", type=float, default=1.0)
    p.add_argument("--title", default="Generated Look")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("apply-lut", help="apply a .cube LUT to an image")
    p.add_argument("--lut", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--interpolation", choices=("trilinear", "tetrahedral"), default="tetrahedral")
    p.add_argument("--output", required=True)
    p.add_argument("--bits", type=int, choices=(8, 16), default=8)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("grain", help="grain plates, sequences and overlays")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--sigma", type=float, default=14.0, help="standard deviation in 8-bit levels")
    p.add_argument("--size", type=float, default=0.0, help="grain size as a Gaussian sigma in pixels")
    p.add_argument("--colour", action="store_true", help="independent grain per channel")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--frames", type=int, default=1)
    p.add_argument("--temporal", choices=("static", "fresh", "boil"), default="fresh")
    p.add_argument("--boil-cycle", type=int, default=3, help="seeds in a boil cycle")
    p.add_argument("--boil-hold", type=int, default=1, help="frames each boil seed is held")
    p.add_argument("--overlay", help="folder of frames to add grain to")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--bits", type=int, choices=(8, 16), default=8)
    p.add_argument("--output")
    p.add_argument("--outdir")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("wedge", help="exposure x saturation sheet from one still")
    p.add_argument("--input", required=True)
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
    p.add_argument("--exposures", default="-1,0,1")
    p.add_argument("--saturations", default="0.75,1,1.25")
    p.add_argument("--tone", default="clip", choices=li.TONE_CURVES)
    p.add_argument("--output", required=True)
    p.add_argument("--report")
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
        parser.error("choose cube-lut, apply-lut, grain or wedge, or --self-test")
    try:
        handler = {"cube-lut": build_cube, "apply-lut": apply_lut_command, "grain": grain_command,
                   "wedge": wedge_command}[args.command]
        result = handler(args)
        emit_json(result, getattr(args, "report", None), args.force)
        return 1 if result["status"] == "FAIL" else 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"tool": "lookdev_builder", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
