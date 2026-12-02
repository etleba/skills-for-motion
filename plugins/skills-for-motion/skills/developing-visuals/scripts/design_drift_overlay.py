#!/usr/bin/env python3
"""Redline a model or render against its intended design, overlay revisions, and build quick-alternation frames.

Subcommands
  measure    Align a render (B) to the intended design (A) by silhouette (bounding-box height, centroid or none),
             then compare the relationships that carry the design, not the pixels: mass ratio, centre of gravity,
             principal axis, aspect, mirror symmetry, enclosed gaps, and the width of the form in bands from top
             to bottom. Writes a three-panel redline (design, render, difference). Exact tracing of one projection
             can destroy a dimensional form, so run it on several views (see views).
  views      Run measure over several design/render pairs (name=A|B) and report which differences repeat across
             views (real drift) and which appear in one view only (a perspective effect or a pose difference).
  overlay    Register two images of the same work (previous and revised) and write an onion-skin, anaglyph,
             difference or flicker (GIF) view. The report lists where the images differ and, given the regions
             that were meant to change (--expected), how much change falls outside them.
  alternate  Quick-alternation frames: two forms normalised to one size and position, alternated with
             randomised starting order, at chosen sizes and polarities, as GIFs with exact frame timing. Perceived
             jumps show differences in mass, baseline or centre.

A measured difference marks where to look. A correction is a drawn redline that restores a meaningful
relationship and rebuilds only what supports it; judge the revised result as an image. Exit 0 for PASS or WARN,
1 for FAIL, 2 for unusable input.

Usage
  design_drift_overlay.py measure DESIGN RENDER [--align bbox-height|centroid|none] [--tol-width 0.08] --output redline.png [--force]
  design_drift_overlay.py views "front=design_f.png|render_f.png" "side=design_s.png|render_s.png" --outdir redlines/
  design_drift_overlay.py overlay OLD NEW --mode onion|anaglyph|difference|flicker --output out.png [--expected n:.4,.2,.2,.3]
  design_drift_overlay.py alternate A.png B.png --sizes 64,128 --polarity both --cycles 6 --seed 3 --outdir alt/ [--force]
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

BANDS = 12


def mask_args(p):
    p.add_argument("--mode", default="auto", choices=["auto", "alpha", "background", "threshold"], help="how the subject is found")
    p.add_argument("--bg", help="background R,G,B (default: median of the frame border)")
    p.add_argument("--threshold", type=float, help="luminance threshold 0..1 for --mode threshold")
    p.add_argument("--invert", action="store_true")
    p.add_argument("--max-side", type=int, default=1200)
    p.add_argument("--report", help="also write the JSON report here")
    p.add_argument("--force", action="store_true", help="replace existing output files")


def load_subject(path, args):
    image = core.fit_image(core.open_rgba(path), args.max_side)
    bg = tuple(float(v) for v in args.bg.split(",")) if args.bg else None
    mask, _, _ = core.subject_mask(image, args.mode, bg, threshold=args.threshold, invert=args.invert, keep="largest")
    if not mask.any():
        raise ValueError(f"{Path(path).name}: no subject found; adjust --mode, --bg or --threshold")
    return image, mask


def place(image, mask, scale, dx, dy, canvas_size, background=(255, 255, 255)):
    """Scale an image and its mask and paste them on a canvas at an integer offset."""
    from PIL import Image
    w, h = canvas_size
    nw, nh = max(1, round(image.width * scale)), max(1, round(image.height * scale))
    img = image.resize((nw, nh), Image.LANCZOS)
    m = Image.fromarray(mask.astype(np.uint8) * 255).resize((nw, nh), Image.BILINEAR)
    canvas = Image.new("RGBA", (w, h), background + (255,))
    canvas.paste(img, (dx, dy), img)
    mcanvas = Image.new("L", (w, h), 0)
    mcanvas.paste(m, (dx, dy))
    return canvas, np.asarray(mcanvas) > 127


def align_pair(ia, ma, ib, mb, how):
    pa, pb = core.mask_properties(ma), core.mask_properties(mb)
    size = ia.size
    if how == "none":
        scale, dx, dy = 1.0, 0, 0
        if ib.size != ia.size:
            raise ValueError("--align none needs images of the same size")
    elif how == "centroid":
        scale = math.sqrt(pa["area"] / max(pb["area"], 1))
        dx, dy = int(round(pa["centroid"][0] - pb["centroid"][0] * scale)), int(round(pa["centroid"][1] - pb["centroid"][1] * scale))
    else:
        ax, ay, aw, ah = pa["bbox"]
        bx, by, bw, bh = pb["bbox"]
        scale = ah / bh
        dx = int(round(ax + aw / 2 - (bx + bw / 2) * scale))
        dy = int(round(ay + ah - (by + bh) * scale))
    canvas, mb2 = place(ib, mb, scale, dx, dy, size)
    return canvas, mb2, {"scale": round(scale, 4), "dx": dx, "dy": dy, "mode": how}


def band_widths(mask, y0, y1):
    edges = np.linspace(y0, y1, BANDS + 1).astype(int)
    return [float(mask[edges[i]:max(edges[i + 1], edges[i] + 1)].sum() / max(edges[i + 1] - edges[i], 1)) for i in range(BANDS)]


def redline_image(ra, ma, rb, mb):
    from PIL import Image
    h, w = ma.shape
    diff = np.full((h, w, 3), 250, np.uint8)
    both = ma & mb
    diff[both] = (160, 160, 160)
    diff[mb & ~ma] = (225, 60, 50)       # render extends beyond the design
    diff[ma & ~mb] = (50, 110, 225)      # design extends beyond the render
    panel = Image.new("RGB", (w * 3 + 20, h), (255, 255, 255))
    panel.paste(ra.convert("RGB"), (0, 0))
    panel.paste(rb.convert("RGB"), (w + 10, 0))
    panel.paste(Image.fromarray(diff), (2 * w + 20, 0))
    return panel


def measure_pair(a_path, b_path, args):
    ia, ma = load_subject(a_path, args)
    ib, mb = load_subject(b_path, args)
    canvas, mb2, tr = align_pair(ia, ma, ib, mb, args.align)
    pa = core.mask_properties(ma)
    pb = core.mask_properties(mb2)
    ax, ay, aw, ah = pa["bbox"]
    bwid_a, bwid_b = band_widths(ma, ay, ay + ah), band_widths(mb2, ay, ay + ah)
    iou = float((ma & mb2).sum() / max((ma | mb2).sum(), 1))
    rel = lambda x, y: (y - x) / max(abs(x), 1e-9)
    metrics = {"silhouette_overlap_iou": round(iou, 4), "mass_ratio_render_over_design": round(pb["area"] / max(pa["area"], 1), 4),
               "centroid_offset_of_height": [round((pb["centroid"][0] - pa["centroid"][0]) / ah, 4), round((pb["centroid"][1] - pa["centroid"][1]) / ah, 4)],
               "principal_axis_difference_deg": round(((pb["principal_axis_deg"] - pa["principal_axis_deg"] + 90) % 180) - 90, 2),
               "aspect_design": round(pa["aspect"], 4), "aspect_render": round(pb["aspect"], 4), "mirror_symmetry_design": round(pa["mirror_symmetry"], 4),
               "mirror_symmetry_render": round(pb["mirror_symmetry"], 4), "holes_design": pa["holes"], "holes_render": pb["holes"],
               "solidity_design": round(pa["solidity"], 4), "solidity_render": round(pb["solidity"], 4)}
    bands = []
    for i, (u, v) in enumerate(zip(bwid_a, bwid_b)):
        if u > 0.5:
            bands.append({"band": i, "from_top_fraction": round(i / BANDS, 3), "design_width_px": round(u, 1), "render_width_px": round(v, 1), "relative": round(rel(u, v), 3)})
    findings = []
    if args.align == "bbox-height":
        pass
    drifts = []
    for b in bands:
        if abs(b["relative"]) > args.tol_width:
            word = "wider" if b["relative"] > 0 else "narrower"
            drifts.append(b)
            findings.append(core.finding("WARN", "width-drift", f"band {b['band']} ({b['from_top_fraction']:.0%} down from the top): the render is {abs(b['relative']):.0%} {word} than the design",
                                         "redline the change in mass there and rebuild only what supports it"))
    if abs(metrics["mass_ratio_render_over_design"] - 1) > args.tol_mass:
        findings.append(core.finding("WARN", "mass-drift", f"overall mass is x{metrics['mass_ratio_render_over_design']:.2f} of the design at matched height", "check the largest mass relationships first: head to body, body to base"))
    if max(abs(v) for v in metrics["centroid_offset_of_height"]) > args.tol_centre:
        findings.append(core.finding("WARN", "centre-of-gravity-drift", f"centre of gravity is offset {metrics['centroid_offset_of_height']} of the height", "a shifted centre changes weight and stance; restore it before adjusting detail"))
    if abs(metrics["principal_axis_difference_deg"]) > args.tol_axis and max(pa["eccentricity"], pb["eccentricity"]) > 0.4:
        findings.append(core.finding("WARN", "axis-drift", f"principal axis differs by {metrics['principal_axis_difference_deg']} degrees", "restore the gesture line"))
    if abs(rel(pa["aspect"], pb["aspect"])) > args.tol_width:
        findings.append(core.finding("WARN", "aspect-drift", f"aspect {pb['aspect']:.2f} against {pa['aspect']:.2f} in the design", "restore the proportion of the overall form"))
    if abs(pa["mirror_symmetry"] - pb["mirror_symmetry"]) > 0.08:
        findings.append(core.finding("WARN", "asymmetry-drift", "the amount of asymmetry differs from the design", "the distinctive asymmetries set in exploration should survive refinement; restore them or record the change"))
    if pb["holes"] != pa["holes"]:
        findings.append(core.finding("WARN", "gap-count-differs", f"enclosed gaps: design {pa['holes']}, render {pb['holes']}", "check which negative spaces carry identity or articulation"))
    return {"pair": {"design": str(a_path), "render": str(b_path)}, "alignment": tr, "metrics": metrics, "bands": bands, "findings": findings,
            "drifted_bands": [b["band"] for b in drifts]}, canvas, ia, ma, mb2


def cmd_measure(args):
    res, canvas, ia, ma, mb2 = measure_pair(args.design, args.render, args)
    report = {"tool": "design_drift_overlay", "command": "measure", **res, "status": core.status_of(res["findings"]),
              "interpretation_boundary": "Compares outline mass and proportion. It does not judge appeal, surface or pose meaning; draw the correction and look at the result."}
    if args.output:
        core.save_image(redline_image(ia, ma, canvas, mb2), args.output, args.force)
        report["redline"] = str(Path(args.output).resolve())
        report["legend"] = "panels: design, aligned render, difference (red: render extends beyond the design, blue: design extends beyond the render)"
    return report


def cmd_views(args):
    pairs = []
    for spec in args.pairs:
        if "=" not in spec or "|" not in spec.split("=", 1)[1]:
            raise ValueError(f"view must look like name=design.png|render.png, got {spec!r}")
        name, rest = spec.split("=", 1)
        a, b = rest.split("|", 1)
        pairs.append((name, a, b))
    outs, per_view, count = [], {}, {}
    for name, a, b in pairs:
        res, canvas, ia, ma, mb2 = measure_pair(a, b, args)
        flagged = sorted({f["code"] for f in res["findings"]})
        per_view[name] = {"flags": flagged, "drifted_bands": res["drifted_bands"], "iou": res["metrics"]["silhouette_overlap_iou"]}
        for code in flagged:
            count[code] = count.get(code, 0) + 1
        if args.outdir:
            core.save_image(redline_image(ia, ma, canvas, mb2), Path(args.outdir) / f"{name}.redline.png", args.force)
    consistent = sorted(k for k, v in count.items() if v >= 2)
    single = sorted(k for k, v in count.items() if v == 1)
    findings = [core.finding("WARN", "consistent-drift", f"{k} appears in {count[k]} of {len(pairs)} views", "a difference seen from several views is real; correct the form, not one projection") for k in consistent]
    return {"tool": "design_drift_overlay", "command": "views", "views": per_view, "consistent_across_views": consistent, "single_view_only": single,
            "findings": findings, "status": core.status_of(findings),
            "interpretation_boundary": "A single-view difference may be perspective or pose, not drift. Define which views are authoritative and which production cheats are allowed."}


def cmd_overlay(args):
    from PIL import Image
    a = core.open_rgba(args.old)
    b = core.open_rgba(args.new)
    if b.size != a.size:
        b = b.resize(a.size, Image.LANCZOS)
    la = core.lstar_from_rgb(core.composite_rgb(a))
    lb = core.lstar_from_rgb(core.composite_rgb(b))
    diff = np.abs(la - lb)
    findings = []
    cols, rows = 6, 4
    h, w = diff.shape
    cells = []
    for r in range(rows):
        for c in range(cols):
            v = float(diff[r * h // rows:(r + 1) * h // rows, c * w // cols:(c + 1) * w // cols].mean())
            cells.append({"cell": [c, r], "mean_abs_L_change": round(v, 3)})
    cells.sort(key=lambda x: -x["mean_abs_L_change"])
    report = {"tool": "design_drift_overlay", "command": "overlay", "mode": args.mode, "size": [w, h], "mean_abs_L_change": round(float(diff.mean()), 3),
              "changed_pixel_fraction": round(float((diff > args.threshold).mean()), 4), "most_changed_cells": cells[:5]}
    if args.expected:
        inside = np.zeros(diff.shape, bool)
        for e in args.expected:
            x0, y0, x1, y1 = core.parse_region(e, (w, h))
            inside[y0:y1, x0:x1] = True
        changed = diff > args.threshold
        outside = float((changed & ~inside).sum() / max(changed.sum(), 1))
        report["expected_regions"] = {"change_inside_expected": round(1 - outside, 4), "unintended_change_fraction": round(outside, 4)}
        if outside > 0.25:
            findings.append(core.finding("WARN", "unintended-change", f"{outside:.0%} of the changed pixels fall outside the regions meant to change",
                                         "inspect the most changed cells for collateral edits (local redraw, regeneration, a filter) before judging the intended change"))
    if args.mode == "difference":
        out = core.array_to_image(core.heat_rgb(np.clip(diff / 30.0, 0, 1)))
    elif args.mode == "anaglyph":
        arr = np.zeros((h, w, 3), np.uint8)
        arr[..., 0] = core.lstar_to_gray(la)
        arr[..., 1] = arr[..., 2] = core.lstar_to_gray(lb)
        out = core.array_to_image(arr)
    elif args.mode == "onion":
        out = Image.blend(Image.alpha_composite(Image.new("RGBA", a.size, (255, 255, 255, 255)), a).convert("RGB"),
                          Image.alpha_composite(Image.new("RGBA", b.size, (255, 255, 255, 255)), b).convert("RGB"), 0.5)
    else:
        fa = Image.alpha_composite(Image.new("RGBA", a.size, (255, 255, 255, 255)), a).convert("RGB")
        fb = Image.alpha_composite(Image.new("RGBA", b.size, (255, 255, 255, 255)), b).convert("RGB")
        if Path(args.output).suffix.lower() != ".gif":
            raise ValueError("--mode flicker writes a GIF; give an --output ending in .gif")
        core.save_image(fa, args.output, args.force, save_all=True, append_images=[fb], duration=[args.hold_ms, args.hold_ms], loop=0)
        report["output"] = str(Path(args.output).resolve())
        report["frame_duration_ms"] = args.hold_ms
        report["findings"], report["status"] = findings, core.status_of(findings)
        return report
    core.save_image(out, args.output, args.force)
    report["output"] = str(Path(args.output).resolve())
    report["findings"], report["status"] = findings, core.status_of(findings)
    return report


def cmd_alternate(args):
    from PIL import Image
    rng = np.random.default_rng(args.seed)
    ia, ma = load_subject(args.a, args)
    ib, mb = load_subject(args.b, args)
    sizes = [int(v) for v in args.sizes.split(",")]
    pols = ["normal", "inverted"] if args.polarity == "both" else [args.polarity]
    outdir = Path(args.outdir)
    outputs = []
    for size in sizes:
        for pol in pols:
            frames = []
            for img, m in ((ia, ma), (ib, mb)):
                p = core.mask_properties(m)
                x0, y0, bw, bh = p["bbox"]
                crop = img.crop((x0, y0, x0 + bw, y0 + bh)).convert("RGBA")
                cm = Image.fromarray(m[y0:y0 + bh, x0:x0 + bw].astype(np.uint8) * 255)
                s = size / bh
                canvas = Image.new("RGB", (round(size * args.canvas_ratio), size), (255, 255, 255))
                fit = crop.resize((max(1, round(bw * s)), size), Image.LANCZOS)
                canvas.paste(fit, ((canvas.width - fit.width) // 2, 0), fit)
                frames.append(canvas)
            if pol == "inverted":
                from PIL import ImageOps
                frames = [ImageOps.invert(f) for f in frames]
            order = [0, 1] if rng.integers(0, 2) == 0 else [1, 0]
            seq = [frames[i] for i in order] * args.cycles
            dest = outdir / f"alt_{size}px_{pol}.gif"
            core.save_image(seq[0], dest, args.force, save_all=True, append_images=seq[1:], duration=[args.hold_ms] * len(seq), loop=0)
            outputs.append({"file": str(dest.resolve()), "size_px": size, "polarity": pol, "first": "A" if order[0] == 0 else "B", "frames": len(seq)})
    return {"tool": "design_drift_overlay", "command": "alternate", "frame_duration_ms": args.hold_ms, "outputs": outputs, "findings": [], "status": "PASS",
            "note": "Show each GIF at its stated size; ask where the form jumps (mass, baseline, centre). Record answers with perceptual_trials.py."}


def self_test():
    from PIL import Image, ImageDraw
    checks = 0

    def figure(path, shoulder=60, offset=(0, 0), scale=1.0, size=(300, 400)):
        img = Image.new("RGB", size, (245, 245, 245))
        d = ImageDraw.Draw(img)
        ox, oy = offset
        s = scale
        d.ellipse((ox + (150 - 25 * s), oy + (40 * s), ox + (150 + 25 * s), oy + (90 * s)), fill=(30, 30, 40))
        d.rectangle((ox + (150 - shoulder * s), oy + (95 * s), ox + (150 + shoulder * s), oy + (125 * s)), fill=(30, 30, 40))
        d.polygon([(ox + 150 - 40 * s, oy + 125 * s), (ox + 150 + 40 * s, oy + 125 * s), (ox + 150 + 30 * s, oy + 300 * s), (ox + 150 - 30 * s, oy + 300 * s)], fill=(30, 30, 40))
        img.save(path)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        figure(td / "design.png", 60)
        figure(td / "moved.png", 60, offset=(20, 10), scale=0.8)
        figure(td / "narrow.png", 35)
        ns = argparse.Namespace(design=str(td / "design.png"), render=str(td / "moved.png"), align="bbox-height", tol_width=0.08, tol_mass=0.1, tol_centre=0.05, tol_axis=6.0,
                                output=str(td / "r.png"), mode="auto", bg=None, threshold=None, invert=False, max_side=1200, report=None, force=False)
        rep = cmd_measure(ns)
        assert rep["metrics"]["silhouette_overlap_iou"] > 0.9 and rep["status"] == "PASS", (rep["metrics"], rep["findings"])
        assert abs(rep["alignment"]["scale"] - 1 / 0.8) < 0.03
        checks += 2
        rep = cmd_measure(argparse.Namespace(**{**vars(ns), "render": str(td / "narrow.png"), "output": str(td / "r2.png")}))
        bands = [f for f in rep["findings"] if f["code"] == "width-drift"]
        assert bands and rep["drifted_bands"][0] <= 3 and (td / "r2.png").exists(), rep["drifted_bands"]
        assert rep["bands"][0]["relative"] < 0 or any(b["relative"] < 0 for b in rep["bands"])
        checks += 2
        vs = cmd_views(argparse.Namespace(pairs=[f"front={td / 'design.png'}|{td / 'narrow.png'}", f"side={td / 'design.png'}|{td / 'moved.png'}"], outdir=str(td / "v"), align="bbox-height",
                                          tol_width=0.08, tol_mass=0.1, tol_centre=0.05, tol_axis=6.0, mode="auto", bg=None, threshold=None, invert=False, max_side=1200,
                                          report=None, force=False))
        assert "width-drift" in vs["single_view_only"] and not vs["consistent_across_views"], vs
        checks += 1
        ov = cmd_overlay(argparse.Namespace(old=str(td / "design.png"), new=str(td / "narrow.png"), mode="difference", output=str(td / "o.png"), threshold=10.0,
                                            expected=["n:0,0.2,1,0.1"], hold_ms=500, report=None, force=False))
        assert ov["changed_pixel_fraction"] > 0 and (td / "o.png").exists()
        cmd_overlay(argparse.Namespace(old=str(td / "design.png"), new=str(td / "narrow.png"), mode="flicker", output=str(td / "f.gif"), expected=None,
                                       threshold=10.0, hold_ms=400, report=None, force=False))
        assert Image.open(td / "f.gif").n_frames == 2 and Image.open(td / "f.gif").info["duration"] == 400
        checks += 2
        al = cmd_alternate(argparse.Namespace(a=str(td / "design.png"), b=str(td / "narrow.png"), sizes="64,128", polarity="both", cycles=3, seed=3, hold_ms=300, canvas_ratio=1.0,
                                              outdir=str(td / "alt"), mode="auto", bg=None, threshold=None, invert=False, max_side=1200, report=None, force=False))
        assert len(al["outputs"]) == 4 and Image.open(td / "alt" / "alt_64px_normal.gif").n_frames == 6 and Image.open(td / "alt" / "alt_64px_normal.gif").height == 64
        checks += 2
        try:
            cmd_measure(ns)
            raise AssertionError("existing redline was overwritten")
        except FileExistsError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def tol(p):
        p.add_argument("--align", default="bbox-height", choices=["bbox-height", "centroid", "none"], help="how the render is registered to the design")
        p.add_argument("--tol-width", type=float, default=0.08, help="relative width or aspect difference tolerated (default 0.08)")
        p.add_argument("--tol-mass", type=float, default=0.10)
        p.add_argument("--tol-centre", type=float, default=0.05, help="centre-of-gravity offset tolerated as a fraction of height")
        p.add_argument("--tol-axis", type=float, default=6.0, help="principal-axis difference tolerated in degrees")
    m = sub.add_parser("measure", help="redline a render against its design")
    m.add_argument("design")
    m.add_argument("render")
    m.add_argument("--output", help="write the three-panel redline here (PNG)")
    tol(m)
    mask_args(m)
    v = sub.add_parser("views", help="measure several views and separate real drift from single-view differences")
    v.add_argument("pairs", nargs="+", help="name=design.png|render.png (a vertical bar separates the two files)")
    v.add_argument("--outdir", help="write one redline per view here")
    tol(v)
    mask_args(v)
    o = sub.add_parser("overlay", help="onion, anaglyph, difference or flicker view of two images")
    o.add_argument("old")
    o.add_argument("new")
    o.add_argument("--mode", default="difference", choices=["onion", "anaglyph", "difference", "flicker"])
    o.add_argument("--threshold", type=float, default=6.0, help="L* difference that counts as changed")
    o.add_argument("--expected", action="append", help="region that was meant to change (repeatable)")
    o.add_argument("--hold-ms", type=int, default=500, help="flicker frame duration in milliseconds")
    o.add_argument("--output", required=True)
    o.add_argument("--report", help="also write the JSON report here")
    o.add_argument("--force", action="store_true")
    a = sub.add_parser("alternate", help="quick-alternation GIFs of two forms")
    a.add_argument("a")
    a.add_argument("b")
    a.add_argument("--sizes", default="64,128")
    a.add_argument("--polarity", default="both", choices=["normal", "inverted", "both"])
    a.add_argument("--cycles", type=int, default=6)
    a.add_argument("--hold-ms", type=int, default=400, help="duration of each frame in milliseconds")
    a.add_argument("--canvas-ratio", type=float, default=1.0, help="canvas width over height")
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--outdir", required=True)
    mask_args(a)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose measure, views, overlay or alternate (or --self-test)")
    try:
        report = {"measure": cmd_measure, "views": cmd_views, "overlay": cmd_overlay, "alternate": cmd_alternate}[args.command](args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
