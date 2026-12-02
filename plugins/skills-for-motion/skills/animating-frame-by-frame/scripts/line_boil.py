#!/usr/bin/env python3
"""Line boil and handmade variation under control: make a boil from one drawing, and measure the boil in frames.

Subcommands:
  make     a boil cycle from one drawing: --drawings variants, each warped by its own smooth random displacement
           field (wavelength --scale px, so neighbouring marks move together and the line wobbles rather than
           fizzes; 95th-percentile displacement --amplitude px), each held --hold frames (boil on twos is
           --hold 2) and cycled to --frames. An --anchor mask (white = keep still, blurred into the field) holds
           eyes, contacts, lettering or registration marks steady. --texture adds a paper or grain layer that
           stays put unless --texture-boil. --mode rigid keeps the older behaviour: each variant shifted by up to
           --jitter whole pixels and turned by up to --rotation degrees. Writes frames and a manifest.
  measure  boil in a frame sequence: the whole-frame shift between neighbours (registration: camera, peg or
           scan drift) is measured and removed first, then local shifts on tiles that hold ink give the boil
           amplitude, how coherent it is across the drawing (neighbouring tiles moving alike), the hold cadence
           (how many frames each boil drawing stays) and the cycle length if the drawings repeat. A frame-wide
           shift larger than the local wobble is registration error, not boil.
  series   the older statistics of one sampled value through time (a mark's x, a line's width): mean,
           amplitude, RMS step, direction reversals and RMS second difference.

Usage:
  line_boil.py make --input drawing.png --out-dir boil/ [--frames 24] [--drawings 3] [--hold 2]
      [--amplitude 1.2] [--scale 40] [--seed 1] [--anchor keep.png] [--texture paper.png] [--fps 24] [--force]
  line_boil.py make --input drawing.png --out-dir boil/ --mode rigid [--jitter 1] [--rotation 0.5]
  line_boil.py measure --frames boil/ [--tile 32] [--min-ink 0.02]
  line_boil.py series SPEC.json            ({"series": [0, 1, 0, 1, 0]})
  line_boil.py --self-test
Requires numpy, scipy and Pillow.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _fbf_ops as ops  # noqa: E402
from _fbf_io import (dumps, emit_json, fail_report, finding, finite, list_frames, load_json, output_folder,  # noqa: E402
                     overall, read_image, sha256, write_image, write_text)

TOOL = "line_boil"


def smooth_field(shape, scale, amplitude, rng, weight=None):
    """Two-channel displacement field: Gaussian noise on a grid one cell per `scale` pixels, cubic-upsampled,
    so it varies smoothly over about `scale` pixels; normalised so the 95th percentile magnitude is amplitude.
    `weight` (the drawing's line energy) decides where the mean shift is removed."""
    from scipy.ndimage import zoom
    h, w = shape
    gh, gw = max(2, math.ceil(h / scale) + 3), max(2, math.ceil(w / scale) + 3)
    out = []
    for _ in range(2):
        coarse = rng.normal(0, 1, (gh, gw))
        fine = zoom(coarse, (h / (gh - 3) + 1e-9, w / (gw - 3) + 1e-9), order=3)
        out.append(fine[:h, :w] if fine.shape[0] >= h and fine.shape[1] >= w else np.resize(fine, (h, w)))
    field = np.stack(out, -1)
    # A boil wobbles the lines while the drawing stays registered: remove the shift the whole drawing would
    # seem to make, which would otherwise read as camera or peg jitter. Each pixel constrains movement only
    # across its line (a horizontal stroke says nothing about horizontal movement), so the shift is the mean
    # weighted by the drawing's structure tensor, as a registration fit sees it.
    if weight is None:
        field = field - field.reshape(-1, 2).mean(0)
    else:
        gx, gy = weight
        sxx, sxy, syy = float((gx * gx).sum()), float((gx * gy).sum()), float((gy * gy).sum())
        bx = float((gx * gx * field[..., 0] + gx * gy * field[..., 1]).sum())
        by = float((gx * gy * field[..., 0] + gy * gy * field[..., 1]).sum())
        tensor = np.array([[sxx, sxy], [sxy, syy]])
        if abs(np.linalg.det(tensor)) > 1e-12:
            field = field - np.linalg.solve(tensor, [bx, by])
        else:
            field = field - field.reshape(-1, 2).mean(0)
    mag = np.linalg.norm(field, axis=-1)
    p95 = float(np.percentile(mag, 95))
    return field * (amplitude / p95 if p95 > 0 else 0.0)


def warp_by_field(array, field, order=1):
    """out(p) = in(p + d(p)) on associated colour, so line edges keep their colour."""
    from scipy.ndimage import map_coordinates
    h, w = array.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    coords = [yy + field[..., 1], xx + field[..., 0]]
    colour, alpha = ops.split_alpha(array)
    if alpha is None:
        return np.stack([map_coordinates(colour[..., c], coords, order=order, mode="nearest")
                         for c in range(colour.shape[-1])], -1)
    assoc = ops.premultiply(colour, alpha)
    a = np.clip(map_coordinates(alpha, coords, order=order, mode="constant", cval=0.0), 0, 1)
    c = np.stack([map_coordinates(assoc[..., k], coords, order=order, mode="constant", cval=0.0)
                  for k in range(assoc.shape[-1])], -1)
    return np.concatenate([np.clip(ops.unpremultiply(c, a), 0, 1), a[..., None]], -1)


def rigid_variant(array, jitter, rotation, rng):
    from scipy.ndimage import affine_transform
    dx, dy = int(rng.integers(-jitter, jitter + 1)), int(rng.integers(-jitter, jitter + 1))
    ang = math.radians(float(rng.uniform(-rotation, rotation)))
    h, w = array.shape[:2]
    c, s = math.cos(ang), math.sin(ang)
    cx, cy = w / 2, h / 2
    m = np.array([[c, -s, cx - c * cx + s * cy - dx], [s, c, cy - s * cx - c * cy - dy]])
    return ops.warp_frame(array, m, order=3, fill="transparent" if array.shape[-1] in (2, 4) else "edge"), (dx, dy, math.degrees(ang))


def cmd_make(args):
    from scipy.ndimage import gaussian_filter
    array, info = read_image(args.input)
    if args.frames < 1 or args.drawings < 1 or args.hold < 1:
        raise ValueError("--frames, --drawings and --hold must be 1 or more")
    rng = np.random.default_rng(args.seed)
    h, w = array.shape[:2]
    keep = None
    if args.anchor:
        mask, _ = read_image(args.anchor)
        m = ops.grey(mask) if mask.shape[-1] != 2 else mask[..., -1]
        if m.shape != (h, w):
            raise ValueError("--anchor must match the drawing's size")
        keep = np.clip(gaussian_filter(m, max(1.0, args.scale / 6)), 0, 1)
    texture = None
    if args.texture:
        texture, _ = read_image(args.texture)
        texture = ops.rgb_of(texture)[0]
        if texture.shape[:2] != (h, w):
            raise ValueError("--texture must match the drawing's size")
    variants, notes = [], []
    plane = ops.grey(array) if array.shape[-1] not in (2, 4) else array[..., -1]
    gy, gx = np.gradient(plane)
    if keep is not None:
        gx, gy = gx * (1 - keep), gy * (1 - keep)
    for k in range(args.drawings):
        if args.mode == "rigid":
            v, n = rigid_variant(array, int(args.jitter), float(args.rotation), rng)
            notes.append({"variant": k, "shift_px": n[:2], "rotation_deg": round(n[2], 4)})
        else:
            field = smooth_field((h, w), finite(args.scale, "scale", 2), finite(args.amplitude, "amplitude", 0), rng,
                                 (gx, gy))
            if keep is not None:
                field = field * (1 - keep)[..., None]
            v = warp_by_field(array, field)
            notes.append({"variant": k, "p95_displacement_px": round(float(np.percentile(np.linalg.norm(field, axis=-1), 95)), 3)})
        if texture is not None:
            tex = texture
            if args.texture_boil and args.mode != "rigid":
                tex = warp_by_field(texture, smooth_field((h, w), args.scale, args.amplitude, rng))
            colour, alpha = ops.split_alpha(v)
            if alpha is not None:
                v = colour * alpha[..., None] + tex * (1 - alpha[..., None])
            else:
                v = np.minimum(colour if colour.shape[-1] == 3 else np.repeat(colour, 3, -1), tex)
        variants.append(v)
    out = output_folder(args.out_dir, args.force)
    rows, fps = [], finite(args.fps, "fps", 1e-6)
    for f in range(args.frames):
        k = (f // args.hold) % args.drawings
        name = f"boil_{f + 1:04d}.png"
        write_image(out / name, variants[k], bits=16 if info["bits"] == 16 else 8, force=args.force, sources=[args.input])
        rows.append({"path": name, "duration_us": int(round((f + 1) * 1e6 / fps)) - int(round(f * 1e6 / fps)),
                     "sha256": sha256(out / name), "bytes": (out / name).stat().st_size, "boil_drawing": k})
    manifest = {"contract": "motion.frames/v1", "frames": rows, "total_duration_us": sum(r["duration_us"] for r in rows),
                "canvas": {"width": w, "height": h, "pixel_format": "rgba8" if variants[0].shape[-1] == 4 else "rgb8",
                           "colour_space": "srgb", "alpha": "straight" if variants[0].shape[-1] == 4 else "none"},
                "playback": {"iterations": "infinite"}, "summary": {"frame_count": len(rows),
                                                                    "bytes": sum(r["bytes"] for r in rows)},
                "fps": fps, "seed": args.seed}
    write_text(out / "manifest.json", dumps(manifest), args.force)
    cycle = args.drawings * args.hold
    findings = []
    if args.frames % cycle:
        findings.append(finding("WARN", "cycle-not-closed", f"{args.frames} frames is not a whole number of {cycle}-frame "
                                "boil cycles, so the boil jumps at the loop point; use a multiple of drawings x hold"))
    if args.mode != "rigid" and args.amplitude > 0.06 * min(h, w):
        findings.append(finding("WARN", "large-boil", "the boil moves lines more than 6% of the frame: shapes may stop "
                                "reading as the same drawing; lower --amplitude or anchor the landmarks"))
    if args.drawings == 2 and args.hold == 1:
        findings.append(finding("WARN", "two-on-ones", "two boil drawings on ones alternate twelve or more times a "
                                "second: a high-contrast drawing then flickers. Use three drawings, or hold on twos"))
    findings = findings or [finding("PASS", "boil-written", f"{args.frames} frames from {args.drawings} boil drawings "
                                    f"on {args.hold}s; watch them at speed and at the delivered size")]
    return {"tool": TOOL, "operation": "make", "mode": args.mode, "out_dir": str(out), "frames": args.frames,
            "drawings": args.drawings, "hold": args.hold, "cycle_frames": cycle, "variants": notes,
            "seed": args.seed, "findings": findings, "status": overall(findings)}


def measure(paths, tile=32, min_ink=0.02):
    greys = []
    for p in paths:
        array, _ = read_image(p)
        g = ops.grey(array) if array.shape[-1] not in (2, 4) else 1 - array[..., -1] * (1 - ops.grey(array))
        greys.append(g)
    if len({g.shape for g in greys}) != 1:
        raise ValueError("frames must share one size")
    h, w = greys[0].shape
    holds, rows = [], []
    whole = (2, 2, w - 4, h - 4)
    for i in range(1, len(greys)):
        a, b = greys[i - 1], greys[i]
        if np.abs(a - b).max() < 1e-6:
            rows.append({"frame": paths[i].name, "held": True})
            continue
        gx, gy, score = ops.register_region(a, b, whole)
        tiles = []
        for y0 in range(0, h - tile + 1, tile):
            for x0 in range(0, w - tile + 1, tile):
                ink = float((a[y0:y0 + tile, x0:x0 + tile] < 0.6).mean())
                if ink < min_ink:
                    continue
                # Shift this tile against the previous frame, with the global shift already allowed for.
                tx, ty, s = ops.register_region(a, b, (x0, y0, tile, tile))
                tiles.append((x0 // tile, y0 // tile, tx - gx, ty - gy, s))
        mags = [math.hypot(t[2], t[3]) for t in tiles if t[4] > 0.3]
        coherence = None
        if len(tiles) >= 4:
            index = {(t[0], t[1]): np.array(t[2:4]) for t in tiles}
            sims = []
            for (cx, cy), v in index.items():
                for nb in ((cx + 1, cy), (cx, cy + 1)):
                    if nb in index:
                        u = index[nb]
                        den = np.linalg.norm(u) * np.linalg.norm(v)
                        if den > 1e-6:
                            sims.append(float(u @ v / den))
            coherence = round(float(np.mean(sims)), 3) if sims else None
        rows.append({"frame": paths[i].name, "held": False, "global_shift_px": [round(gx, 3), round(gy, 3)],
                     "tiles_measured": len(tiles), "boil_median_px": round(float(np.median(mags)), 3) if mags else None,
                     "boil_p90_px": round(float(np.percentile(mags, 90)), 3) if mags else None,
                     "coherence": coherence})
    runs, current = [], 1
    for r in rows:
        if r["held"]:
            current += 1
        else:
            runs.append(current)
            current = 1
    runs.append(current)
    period = None
    for p in range(2, min(13, len(greys))):
        same = [np.abs(greys[i] - greys[i + p]).max() < 1e-6 for i in range(len(greys) - p)]
        if same and all(same):
            period = p
            break
    changes = [r for r in rows if not r["held"]]
    boil = [r["boil_median_px"] for r in changes if r["boil_median_px"] is not None]
    glob = [math.hypot(*r["global_shift_px"]) for r in changes]
    coh = [r["coherence"] for r in changes if r["coherence"] is not None]
    summary = {"boil_median_px": round(float(np.median(boil)), 3) if boil else 0.0,
               "global_shift_median_px": round(float(np.median(glob)), 3) if glob else 0.0,
               "coherence_mean": round(float(np.mean(coh)), 3) if coh else None,
               "hold_frames_typical": int(statistics.median(runs)) if runs else 1, "repeat_period_frames": period}
    findings = []
    if summary["global_shift_median_px"] > max(0.3, 1.5 * summary["boil_median_px"]):
        findings.append(finding("WARN", "registration-not-boil", f"the whole frame shifts {summary['global_shift_median_px']} "
                                f"px between drawings, more than the lines wobble ({summary['boil_median_px']} px): this "
                                "reads as unstable capture or scanning. Register the frames, then judge the boil"))
    if summary["coherence_mean"] is not None and summary["coherence_mean"] < 0.3 and summary["boil_median_px"] > 0.3:
        findings.append(finding("WARN", "incoherent-boil", "neighbouring parts of the drawing move independently: the "
                                "boil fizzes like noise instead of wobbling like a redrawn line. Use a larger --scale or "
                                "redraw over a shared guide"))
    if summary["hold_frames_typical"] == 1 and summary["boil_median_px"] > 0.8:
        findings.append(finding("WARN", "boil-on-ones", "the boil changes every frame at a visible amplitude; on ones a "
                                "boil is busy and can flicker. Hold boil drawings on twos or threes"))
    findings = findings or [finding("PASS", "boil-measured", "the boil is coherent and larger than any registration drift")]
    return {"tool": TOOL, "operation": "measure", "frames": len(paths), "tile": tile, "summary": summary,
            "per_step": rows, "findings": findings, "status": overall(findings),
            "note": "amplitude and coherence are measured; whether the boil suits the look is a viewing judgement"}


def series_stats(series):
    xs = [finite(v, "series value") for v in series]
    if len(xs) < 3:
        raise ValueError("a series needs at least three samples")
    d = [b - a for a, b in zip(xs, xs[1:])]
    dd = [b - a for a, b in zip(d, d[1:])]
    return {"tool": TOOL, "operation": "series", "mean": statistics.fmean(xs), "amplitude": max(xs) - min(xs),
            "step_rms": math.sqrt(statistics.fmean(x * x for x in d)),
            "direction_reversals": sum((a < 0 < b) or (a > 0 > b) for a, b in zip(d, d[1:])),
            "roughness_rms": math.sqrt(statistics.fmean(x * x for x in dd)) if dd else 0.0, "status": "PASS"}


# ---------------------------------------------------------------- self-test
def _drawing(h=128, w=160):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.ellipse([30, 20, 130, 110], outline=(20, 20, 20), width=3)
    d.line([(50, 60), (110, 70)], fill=(20, 20, 20), width=2)
    d.arc([55, 70, 105, 100], 10, 170, fill=(20, 20, 20), width=2)
    for x in range(20, 150, 24):
        d.line([(x, 8), (x + 8, 14)], fill=(30, 30, 30), width=2)
    return np.asarray(im, float) / 255


def self_test():
    assert series_stats([0, 1, 0, 1, 0])["direction_reversals"] == 3
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write_image(root / "d.png", _drawing())
        keep = np.zeros((128, 160))
        keep[50:80, 40:120] = 1.0
        write_image(root / "keep.png", keep[..., None])

        def make(out, **kw):
            d = dict(input=str(root / "d.png"), out_dir=str(root / out), frames=12, drawings=3, hold=2, amplitude=1.5,
                     scale=40, seed=4, anchor=None, texture=None, texture_boil=False, fps=24, mode="warp", jitter=1,
                     rotation=0.5, force=False)
            d.update(kw)
            return cmd_make(argparse.Namespace(**d))

        r = make("boil")
        assert r["status"] == "PASS" and r["cycle_frames"] == 6, r["findings"]
        paths = list_frames(root / "boil", "*.png")
        m = measure(paths, tile=32)
        s = m["summary"]
        assert s["hold_frames_typical"] == 2 and s["repeat_period_frames"] == 6, s
        assert 0.4 < s["boil_median_px"] < 2.5 and s["coherence_mean"] > 0.2, s
        assert s["global_shift_median_px"] < 0.3, s
        # anchored region stays almost still
        a = make("anchored", anchor=str(root / "keep.png"))
        f1, _ = read_image(root / "anchored" / "boil_0001.png")
        f3, _ = read_image(root / "anchored" / "boil_0003.png")
        assert np.abs(f1[55:75, 50:110] - f3[55:75, 50:110]).mean() < 0.25 * np.abs(f1 - f3).mean() + 1e-6
        assert a["status"] == "PASS"
        # incoherent fizz (tiny scale) and frame-wide jitter are both told apart from a good boil
        fizz = measure(list_frames(root / make("fizz", scale=3, amplitude=1.5, hold=1)["out_dir"], "*.png"))
        assert fizz["summary"]["coherence_mean"] < s["coherence_mean"] - 0.15, (fizz["summary"], s)
        rigid = make("rigid", mode="rigid", jitter=3, rotation=0.0, hold=1, drawings=4, frames=8)
        rm = measure(list_frames(root / "rigid", "*.png"))
        assert any(f["code"] == "registration-not-boil" for f in rm["findings"]), rm["summary"]
        assert rigid["mode"] == "rigid"
        assert make("open", frames=10)["findings"][0]["code"] == "cycle-not-closed"
        try:
            make("boil")
            raise AssertionError("a used output folder must not be written without --force")
        except FileExistsError:
            pass
    return {"tool": TOOL, "self_test": "PASS", "checks": ["series", "coherent boil on twos", "cycle period",
                                                          "anchor holds landmarks", "fizz less coherent",
                                                          "rigid jitter is registration", "open cycle", "refuse folder"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("make")
    p.add_argument("--input", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--frames", type=int, default=24)
    p.add_argument("--drawings", type=int, default=3)
    p.add_argument("--hold", type=int, default=2)
    p.add_argument("--amplitude", type=float, default=1.2, help="95th-percentile line displacement in pixels")
    p.add_argument("--scale", type=float, default=40, help="wavelength of the wobble in pixels")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--anchor", help="mask image: white parts stay still")
    p.add_argument("--texture", help="paper or grain image under the drawing")
    p.add_argument("--texture-boil", action="store_true")
    p.add_argument("--fps", type=float, default=24)
    p.add_argument("--mode", choices=("warp", "rigid"), default="warp")
    p.add_argument("--jitter", type=int, default=1)
    p.add_argument("--rotation", type=float, default=0.5)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("measure")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--tile", type=int, default=32)
    p.add_argument("--min-ink", type=float, default=0.02)
    p = sub.add_parser("series")
    p.add_argument("spec")
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose make, measure or series, or --self-test")
    try:
        if args.cmd == "make":
            report = cmd_make(args)
        elif args.cmd == "measure":
            report = measure(list_frames(args.frames, args.pattern), args.tile, args.min_ink)
        else:
            report = series_stats(load_json(args.spec).get("series", []))
        emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
