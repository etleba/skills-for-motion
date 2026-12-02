#!/usr/bin/env python3
"""Clean scanned or photographed drawings into line layers, and make tracing guides from live-action reference.

Subcommands:
  lines   paper to transparency for drawings on paper, one frame or a whole sequence with fixed settings:
          - --flatten R divides out uneven paper light (a scanner's falloff, a light table's hot spot, a
            photographed page) estimated as the brightest paper within R pixels, so one threshold works across
            the sheet;
          - darkness against the paper colour (--paper auto takes the bright paper level) becomes alpha through a
            soft ramp between --levels (ink at or below the first value of lightness, paper at or above the
            second), and the line colour is unmixed from the paper, or set flat with --ink;
          - --min-area removes specks (dust, eraser crumbs, scanner noise) smaller than that many pixels;
          - --close R bridges line breaks up to about 2R pixels so regions close for paint fills, and reports
            how many enclosed regions that made; --regions-out writes those regions, each a different colour,
            as a paint map.
          Each sequence frame reports its line coverage, so a frame scanned or drawn heavier than its neighbours
          stands out before it boils.
  guide   a tracing guide from reference footage: Canny edges (Gaussian --sigma, thresholds --low and --high in
          8-bit gradient units) drawn dark over the plate faded to --fade, one frame or a sequence; in a
          sequence, --temporal-hysteresis keeps an edge that was on in the previous frame, so the guide does
          not blink, and each frame's edge flicker is reported where the plate held still (edges that follow
          movement are expected to move).

Usage:
  scan_cleanup.py lines (--input scan.png --output line.png | --frames scans/ --out-dir lines/)
      [--flatten 40] [--paper auto|"#f4efe4"] [--levels 0.45,0.85] [--ink "#1a1a1a"] [--min-area 12]
      [--close 0] [--regions-out regions.png] [--bits 8|16] [--force]
  scan_cleanup.py guide (--input plate.png --output guide.png | --frames plates/ --out-dir guides/)
      [--sigma 1.5] [--low 30] [--high 80] [--fade 0.35] [--temporal-hysteresis] [--force]
  scan_cleanup.py --self-test
Requires numpy, scipy and Pillow.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _fbf_ops as ops  # noqa: E402
from _fbf_io import (emit_json, fail_report, finding, finite, list_frames, output_folder, overall, parse_hex,  # noqa: E402
                     read_image, write_image)

TOOL = "scan_cleanup"


def paper_light(lum, radius):
    """Paper brightness at each pixel: the brightest value within `radius` (ink is darker than paper), then a
    smoothing of the same size so the estimate has no blocks."""
    from scipy.ndimage import gaussian_filter, maximum_filter
    r = max(1, int(radius))
    return np.maximum(gaussian_filter(maximum_filter(lum, size=2 * r + 1, mode="nearest"), r / 2, mode="nearest"), 1e-3)


def clean_lines(array, flatten=0, paper="auto", levels=(0.45, 0.85), ink=None, min_area=0, close=0):
    """-> (RGBA line layer, details). Lightness here is code-value grey relative to the paper."""
    rgb, alpha_in = ops.rgb_of(array)
    lum = rgb @ ops.LUMA_601
    details = {}
    if flatten:
        light = paper_light(lum, flatten)
        rel = np.clip(lum / light, 0, 1.2)
        rgb = np.clip(rgb / light[..., None], 0, 1)
        details["paper_light_range"] = [round(float(light.min()), 4), round(float(light.max()), 4)]
    else:
        rel = lum
    if paper == "auto":
        paper_rgb = np.percentile(rgb.reshape(-1, 3), 90, axis=0)
    else:
        paper_rgb = np.asarray(parse_hex(paper)[0])
    paper_l = float(paper_rgb @ ops.LUMA_601)
    lo, hi = levels
    if not 0 <= lo < hi <= 1.2:
        raise ValueError("--levels must be two lightness values with 0 <= ink < paper")
    alpha = 1 - ops.ramp(rel / max(paper_l, 1e-3), lo, hi)
    if alpha_in is not None:
        alpha = alpha * alpha_in
    mask = alpha >= 0.5
    if min_area:
        kept, regions, pixels = ops.remove_small(mask, int(min_area))
        removed = mask & ~kept
        # a speck takes its soft fringe with it
        from scipy.ndimage import binary_dilation
        alpha = np.where(binary_dilation(removed, iterations=1) & ~binary_dilation(kept, iterations=1), 0.0, alpha)
        mask = kept
        details.update(specks_removed=regions, speck_pixels=pixels)
    holes_before = len(ops.holes(mask)[1])
    if close:
        closed = ops.morph(mask, "close", ops.element("disc", int(close)))
        added = closed & ~mask
        alpha = np.maximum(alpha, added.astype(float))
        mask = closed
        details["gap_pixels_added"] = int(added.sum())
    lab, hole_ids = ops.holes(mask)
    details.update(enclosed_regions_before_close=holes_before, enclosed_regions=len(hole_ids),
                   line_coverage=round(float(mask.mean()), 5))
    if ink:
        colour = np.ones(rgb.shape) * np.asarray(parse_hex(ink)[0])
    else:
        a = np.clip(alpha, 1e-3, 1)[..., None]
        colour = np.clip((rgb - (1 - a) * paper_rgb) / a, 0, 1)        # unmix the paper from the ink
    from scipy.ndimage import distance_transform_edt
    dist = distance_transform_edt(mask)
    from scipy.ndimage import maximum_filter
    ridge = mask & (dist >= maximum_filter(dist, size=3)) & (dist > 0)
    details["line_width_median_px"] = round(float(np.median(2 * dist[ridge] - 1)), 2) if ridge.any() else 0.0
    return np.concatenate([colour, alpha[..., None]], -1), details, (lab, hole_ids)


def region_map(lab, ids):
    out = np.zeros(lab.shape + (4,))
    for k in ids:
        rng = np.random.default_rng(k * 7919)
        out[lab == k] = np.concatenate([0.35 + 0.6 * rng.random(3), [1.0]])
    return out


def cmd_lines(args):
    levels = tuple(float(v) for v in args.levels.split(","))
    if len(levels) != 2:
        raise ValueError("--levels is ink,paper")
    opts = dict(flatten=int(args.flatten), paper=args.paper, levels=levels, ink=args.ink,
                min_area=int(args.min_area), close=int(args.close))
    if args.input:
        array, info = read_image(args.input)
        layer, details, (lab, ids) = clean_lines(array, **opts)
        bits = args.bits or (16 if info["bits"] == 16 else 8)
        write_image(args.output, layer, bits=bits, force=args.force, sources=[args.input])
        if args.regions_out:
            write_image(args.regions_out, region_map(lab, ids), force=args.force, sources=[args.input])
        findings = []
        if args.close and details["enclosed_regions"] == details["enclosed_regions_before_close"]:
            findings.append(finding("WARN", "gaps-not-closed", "closing made no new enclosed regions: the gaps are wider "
                                    "than the radius, or the shapes are open by design; close them in the drawing"))
        if details.get("speck_pixels", 0) > 0.2 * max(details["line_coverage"] * array.shape[0] * array.shape[1], 1):
            findings.append(finding("WARN", "specks-heavy", "the speck filter removed a fifth of the line pixels: fine "
                                    "marks (stipple, dry brush, dots on i) may be going too; lower --min-area"))
        findings = findings or [finding("PASS", "cleaned", "paper removed and line layer written; check it over dark "
                                         "and light backgrounds at 1:1")]
        return {"tool": TOOL, "operation": "lines", "output": str(args.output), **details, "findings": findings,
                "status": overall(findings)}
    paths = list_frames(args.frames, args.pattern)
    out = output_folder(args.out_dir, args.force)
    rows = []
    for p in paths:
        array, info = read_image(p)
        layer, details, _ = clean_lines(array, **opts)
        write_image(out / (p.stem + ".png"), layer, bits=args.bits or (16 if info["bits"] == 16 else 8),
                    force=args.force, sources=paths)
        rows.append({"frame": p.name, **details})
    cov = np.array([r["line_coverage"] for r in rows])
    med = float(np.median(cov))
    heavy = [r["frame"] for r in rows if med > 0 and abs(r["line_coverage"] - med) > 0.25 * med]
    findings = []
    if heavy:
        findings.append(finding("WARN", "line-weight-jump", f"{len(heavy)} frames carry much more or less line than the "
                                "sequence median: a darker scan, heavier pencil or a missed clean-up. They will pop; "
                                "match them before boil or paint", frames=heavy[:30]))
    findings = findings or [finding("PASS", "sequence-cleaned", "every frame cleaned with the same settings and similar "
                                    "line coverage")]
    return {"tool": TOOL, "operation": "lines (sequence)", "frames": len(rows), "out_dir": str(out),
            "line_coverage_median": round(med, 5), "per_frame": rows, "findings": findings, "status": overall(findings)}


def guide_image(array, low, high, sigma, fade, previous=None):
    rgb, _ = ops.rgb_of(array)
    g = ops.grey(array) * 255
    edges, _ = ops.canny(g, low, high, sigma, previous)
    faded = 1 - fade * (1 - rgb)                 # the plate, lightened towards white
    out = np.where(edges[..., None], np.array([0.05, 0.05, 0.1]), faded)
    return out, edges


def cmd_guide(args):
    low, high, sigma, fade = (finite(args.low, "low", 0), finite(args.high, "high", 0), finite(args.sigma, "sigma", 0),
                              finite(args.fade, "fade", 0, 1))
    if args.input:
        array, _ = read_image(args.input)
        img, edges = guide_image(array, low, high, sigma, fade)
        write_image(args.output, img, force=args.force, sources=[args.input])
        from scipy.ndimage import label
        pieces = int(label(edges, structure=np.ones((3, 3), bool))[1])
        findings = []
        if edges.any() and pieces > 0.02 * edges.sum():
            findings.append(finding("WARN", "fragmented", "the guide breaks into many short pieces: grain or texture is "
                                    "passing the thresholds; raise --sigma or --low", pieces=pieces))
        findings = findings or [finding("PASS", "guide-written", "trace the forms that matter, not every edge")]
        return {"tool": TOOL, "operation": "guide", "output": str(args.output), "edge_pixels": int(edges.sum()),
                "edge_pieces": pieces, "findings": findings, "status": overall(findings)}
    from scipy.ndimage import binary_dilation, gaussian_filter
    paths = list_frames(args.frames, args.pattern)
    out = output_folder(args.out_dir, args.force)
    previous, prev_grey, rows, flicker = None, None, [], []
    for p in paths:
        array, _ = read_image(p)
        img, edges = guide_image(array, low, high, sigma, fade, previous if args.temporal_hysteresis else None)
        write_image(out / (p.stem + ".png"), img, force=args.force, sources=paths)
        g = ops.grey(array)
        row = {"frame": p.name, "edge_pixels": int(edges.sum())}
        if previous is not None:
            # Flicker counts only where the plate itself held still; edges that follow movement are expected to move.
            moving = gaussian_filter(np.abs(g - prev_grey), 1.5) * 255 > 6
            still = ~binary_dilation(moving, iterations=3)
            row["edge_flicker_on_still_plate"] = round(ops.edge_flicker(previous & still, edges & still), 4)
            row["still_fraction"] = round(float(still.mean()), 4)
            flicker.append(row["edge_flicker_on_still_plate"])
        rows.append(row)
        previous, prev_grey = edges, g
    findings = []
    if flicker and float(np.median(flicker)) > 0.2:
        findings.append(finding("WARN", "guide-flicker", "over a fifth of the guide's edges appear or vanish between "
                                "frames: raise --sigma, separate --low and --high, or add --temporal-hysteresis",
                                median=round(float(np.median(flicker)), 4)))
    findings = findings or [finding("PASS", "guides-written", "guide edges are steady from frame to frame")]
    return {"tool": TOOL, "operation": "guide (sequence)", "frames": len(paths), "out_dir": str(out),
            "temporal_hysteresis": bool(args.temporal_hysteresis), "per_frame": rows, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def _scan(seed=2, h=96, w=128, gap=True, weight=3):
    from PIL import Image, ImageDraw
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, 100, 76], outline=255, width=weight)
    if gap:
        d.rectangle([58, 16, 60, 26], fill=0)                      # a 3-pixel break in the top edge
    d.line([(20, 48), (100, 48)], fill=255, width=2)
    ink = np.asarray(im, float) / 255
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w]
    light = 0.95 - 0.25 * (xx / w) * (yy / h)                       # the scanner falls off to one corner
    paper = np.stack([light * 0.98, light * 0.95, light * 0.88], -1)
    graphite = np.array([0.18, 0.18, 0.2])
    rgb = paper * (1 - ink[..., None]) + graphite * light[..., None] * ink[..., None]
    for y, x in ((8, 8), (8, 110), (86, 10), (86, 112), (35, 40), (65, 80)):    # dust, clear of the lines
        rgb[y:y + 2, x:x + 2] = 0.25
    return np.clip(rgb + rng.normal(0, 0.008, rgb.shape), 0, 1)


def self_test():
    scan = _scan()
    layer, details, (lab, ids) = clean_lines(scan, flatten=12, levels=(0.45, 0.85), min_area=12, close=2)
    assert details["specks_removed"] >= 5, details
    assert details["enclosed_regions_before_close"] < details["enclosed_regions"] == 2, details
    a = layer[..., 3]
    assert a[20, 40] > 0.9 and a[60, 60] < 0.05 and a[90, 120] < 0.05, (a[20, 40], a[60, 60], a[90, 120])
    assert layer[21, 40, :3].max() < 0.35, layer[21, 40]           # unmixed line colour stays graphite-dark
    plain, d2, _ = clean_lines(scan, flatten=0, levels=(0.45, 0.85))
    assert d2["line_coverage"] > details["line_coverage"] * 0.9    # the dark corner reads as ink without flattening
    assert plain[90, 125, 3] >= a[90, 125]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        scans = root / "scans"
        scans.mkdir()
        for i in range(4):
            s = _scan(seed=i, weight=6 if i == 2 else 3)            # one drawing inked much heavier
            if i == 3:
                s = s * 0.8                                         # a darker scan: auto paper level absorbs it
            write_image(scans / f"s{i}.png", s)
        rep = cmd_lines(argparse.Namespace(input=None, frames=str(scans), pattern="*.png", out_dir=str(root / "lines"),
                                           flatten=0, paper="auto", levels="0.45,0.85", ink=None, min_area=12, close=0,
                                           regions_out=None, bits=None, force=False))
        assert rep["findings"][0]["details"]["frames"] == ["s2.png"], rep["findings"]
        one = cmd_lines(argparse.Namespace(input=str(scans / "s0.png"), output=str(root / "l.png"), flatten=12,
                                           paper="auto", levels="0.45,0.85", ink="#202020", min_area=12, close=2,
                                           regions_out=str(root / "regions.png"), bits=None, force=False))
        assert one["status"] == "PASS" and (root / "regions.png").exists()
        try:
            cmd_lines(argparse.Namespace(input=str(scans / "s0.png"), output=str(root / "l.png"), flatten=0,
                                         paper="auto", levels="0.45,0.85", ink=None, min_area=0, close=0,
                                         regions_out=None, bits=None, force=False))
            raise AssertionError("existing output must not be replaced without --force")
        except FileExistsError:
            pass
        plates = root / "plates"
        plates.mkdir()
        rng = np.random.default_rng(1)
        for i in range(5):
            f = np.full((80, 100, 3), 0.6)
            f[20:60, 30 + i * 3:50 + i * 3] = 0.15
            f = np.clip(f + rng.normal(0, 0.04, f.shape), 0, 1)
            write_image(plates / f"p{i}.png", f)
        g = cmd_guide(argparse.Namespace(input=None, frames=str(plates), pattern="*.png", out_dir=str(root / "g"),
                                         sigma=1.5, low=40, high=100, fade=0.35, temporal_hysteresis=True, force=False))
        assert g["status"] == "PASS" and all(r["edge_pixels"] > 60 for r in g["per_frame"]), g
        noisy = cmd_guide(argparse.Namespace(input=None, frames=str(plates), pattern="*.png", out_dir=str(root / "n"),
                                             sigma=0.0, low=10, high=20, fade=0.35, temporal_hysteresis=False, force=False))
        assert noisy["status"] == "WARN", noisy["findings"]                 # grain passing the thresholds blinks
    return {"tool": TOOL, "self_test": "PASS", "checks": ["paper falloff flattened", "specks removed", "gap closed",
                                                          "ink unmixed", "heavy scan flagged", "region map",
                                                          "refuse overwrite", "tracing guide with hysteresis"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    for name in ("lines", "guide"):
        p = sub.add_parser(name)
        p.add_argument("--input")
        p.add_argument("--output")
        p.add_argument("--frames")
        p.add_argument("--pattern", default="*")
        p.add_argument("--out-dir")
        p.add_argument("--force", action="store_true")
        if name == "lines":
            p.add_argument("--flatten", type=int, default=0, help="radius in pixels for the paper-light estimate")
            p.add_argument("--paper", default="auto")
            p.add_argument("--levels", default="0.45,0.85", help="ink,paper lightness relative to the paper")
            p.add_argument("--ink", help="flat line colour instead of the unmixed one")
            p.add_argument("--min-area", type=int, default=0)
            p.add_argument("--close", type=int, default=0)
            p.add_argument("--regions-out")
            p.add_argument("--bits", type=int, choices=(8, 16))
        else:
            p.add_argument("--sigma", type=float, default=1.5)
            p.add_argument("--low", type=float, default=30)
            p.add_argument("--high", type=float, default=80)
            p.add_argument("--fade", type=float, default=0.35)
            p.add_argument("--temporal-hysteresis", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose lines or guide, or --self-test")
    try:
        if bool(args.input) == bool(args.frames):
            raise ValueError("give either --input with --output, or --frames with --out-dir")
        if args.input and not args.output:
            raise ValueError("--input needs --output")
        if args.frames and not args.out_dir:
            raise ValueError("--frames needs --out-dir")
        report = cmd_lines(args) if args.cmd == "lines" else cmd_guide(args)
        emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
