#!/usr/bin/env python3
"""Find and measure edges in frames: gradients, Canny edges, Laplacian-of-Gaussian zero crossings, Hough lines and
circles, edge density against a focus mask, and edges held steady over a sequence.

Subcommands:
  sobel      3x3 Sobel derivatives (x right, y down) with reflected borders: magnitude, orientation in degrees and
             optionally the raw dx, dy as .npy. A gradient is local slope, not an object boundary.
  canny      Canny's stages: Gaussian smoothing (--sigma, 0 to skip), Sobel gradients, non-maximum suppression in
             four direction sectors, then double thresholds joined by 8-connected hysteresis. Thresholds are in
             gradient units of an 8-bit image (L1 |dx|+|dy| by default, --l2 for the Euclidean norm), as OpenCV uses.
             With --frames, an edge that was on in the previous frame stays on above the low threshold, so edges
             do not blink as they hover near the high one; per-frame edge flicker is reported.
  laplacian  Laplacian of Gaussian at --sigma, written signed (.npy) or as a mid-grey picture, plus zero crossings
             whose slope across the crossing exceeds --min-slope (second derivatives amplify noise).
  hough      straight lines (rho, theta) voted from an edge mask, with peak suppression; or circles of radii in
             --radii voted along the gradient direction. Overlay picture optional.
  density    local edge density (Canny edges averaged over a window) as a heat map, and the share of edges inside a
             focus mask against its share of the frame.

Usage:
  edge_detect.py sobel --input f.png [--out mag.png] [--npy dxdy.npy] [--sigma 0]
  edge_detect.py canny --input f.png --out edges.png [--sigma 1.0] [--low 50 --high 150] [--l2]
  edge_detect.py canny --frames dir/ --out-dir edges/ [--low 50 --high 150] [--temporal-hysteresis]
  edge_detect.py laplacian --input f.png [--out log.png|log.npy] [--crossings zc.png] [--sigma 2] [--min-slope 2]
  edge_detect.py hough --edges edges.png [--lines 10] [--min-votes 50] [--circles --radii 20:40]
      [--overlay over.png --input f.png]
  edge_detect.py density --input f.png --out heat.png [--window 15] [--focus mask.png]
  edge_detect.py --self-test
The picture is reduced to luminance of its code values (8-bit scale 0..255) before edge finding.
Requires numpy, Pillow and scipy.
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import emit_json, finding, finite, list_frames, overall, read_image, write_image  # noqa: E402

TOOL = "edge_detect"
SOBEL_X = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float64)
TAN_22_5 = 13573 / 32768          # tan(22.5 degrees) in the 15-bit fixed point OpenCV's Canny uses (0.414215...)


def load_grey(path):
    """Luminance of the stored code values on an 8-bit scale (an 8-bit file gives exact integers)."""
    array, info = read_image(path)
    colour, _ = cc.split_alpha(array)
    if colour.shape[-1] == 1:
        grey = colour[..., 0]
    else:
        grey = colour[..., :3] @ np.array([0.299, 0.587, 0.114])      # the same weights OpenCV's grey uses
    grey = grey * 255.0
    if info.get("bits") == 8:
        grey = np.round(grey)
    return grey, dict(info, path=str(path))


def smooth(grey, sigma):
    return cc.gaussian(grey, sigma, mode="reflect") if sigma > 0 else grey


def sobel(grey, mode="mirror"):
    """3x3 Sobel; mode 'mirror' reflects without repeating the edge sample (OpenCV's default border)."""
    dx = cc.correlate2d(grey, SOBEL_X, mode=mode)
    dy = cc.correlate2d(grey, SOBEL_X.T, mode=mode)
    return dx, dy


def non_max(mag, dx, dy):
    """Keep a pixel only where it is a maximum across the edge, in one of four direction sectors, with the
    same asymmetric ties as OpenCV (strictly greater than the first neighbour, at least the second)."""
    h, w = mag.shape
    p = np.pad(mag, 1)
    c = p[1:-1, 1:-1]
    ax, ay = np.abs(dx), np.abs(dy)
    horizontal = ay < ax * TAN_22_5                       # gradient mostly along x: compare left and right
    vertical = ay > ax * (TAN_22_5 + 2)                   # tan(67.5) = tan(22.5) + 2
    diagonal = ~horizontal & ~vertical
    left, right = p[1:-1, :-2], p[1:-1, 2:]
    up, down = p[:-2, 1:-1], p[2:, 1:-1]
    same_sign = (dx * dy) >= 0                           # gradient down-right or up-left
    ul, dr = p[:-2, :-2], p[2:, 2:]
    ur, dl = p[:-2, 2:], p[2:, :-2]
    keep = np.zeros((h, w), bool)
    keep |= horizontal & (c > left) & (c >= right)
    keep |= vertical & (c > up) & (c >= down)
    keep |= diagonal & same_sign & (c > ul) & (c > dr)
    keep |= diagonal & ~same_sign & (c > ur) & (c > dl)
    return keep


def hysteresis(candidates, strong):
    """Keep every 8-connected group of candidate pixels that contains a strong pixel."""
    from scipy.ndimage import label
    lab, n = label(candidates, structure=np.ones((3, 3), bool))
    if n == 0:
        return np.zeros_like(candidates)
    keep = np.zeros(n + 1, bool)
    keep[np.unique(lab[strong & candidates])] = True
    keep[0] = False
    return keep[lab]


def canny(grey, low, high, sigma=1.0, l2=False, previous=None):
    if low > high:
        low, high = high, low
    g = smooth(grey, sigma)
    dx, dy = sobel(g, mode="nearest")                      # replicated border, as OpenCV's Canny uses
    if l2:
        # Squared magnitude against floored squared thresholds, which is how OpenCV compares the L2 norm.
        mag = dx * dx + dy * dy
        low, high = math.floor(low * low), math.floor(high * high)
    else:
        mag = np.abs(dx) + np.abs(dy)
    nms = non_max(mag, dx, dy)
    candidates = nms & (mag > low)
    strong = candidates & (mag > high)
    if previous is not None:
        strong = strong | (candidates & previous)          # temporal hysteresis: an edge that was on stays on
    return hysteresis(candidates, strong), mag


def cmd_sobel(args):
    grey, info = load_grey(args.input)
    g = smooth(grey, finite(args.sigma, "sigma", 0))
    dx, dy = sobel(g)
    mag = np.hypot(dx, dy)
    angle = np.degrees(np.arctan2(dy, dx))
    report = {"tool": TOOL, "operation": "sobel", "input": info, "sigma": args.sigma,
              "magnitude_p50": round(float(np.percentile(mag, 50)), 3), "magnitude_p99": round(float(np.percentile(mag, 99)), 3),
              "magnitude_max": round(float(mag.max()), 3),
              "note": "orientation is the gradient direction in degrees, x right and y down; edges run across it"}
    strong = mag > np.percentile(mag, 90)
    if strong.any():
        hist, edges = np.histogram(np.mod(angle[strong], 180), bins=12, range=(0, 180), weights=mag[strong])
        report["dominant_gradient_directions_deg"] = [int(edges[i]) for i in np.argsort(hist)[::-1][:3]]
    if args.out:
        write_image(args.out, np.clip(mag / max(float(mag.max()), 1e-9), 0, 1)[..., None], bits=16, force=args.force,
                    sources=[args.input])
        report["output"] = str(args.out)
    if args.npy:
        from _comp_io import write_bytes
        import io as _io
        buf = _io.BytesIO()
        np.save(buf, np.stack([dx, dy], -1).astype(np.float32), allow_pickle=False)
        write_bytes(args.npy, buf.getvalue(), args.force, [args.input])
        report["derivatives"] = str(args.npy)
    report["status"] = "PASS"
    return report


def edge_flicker(previous, current):
    """Edges in `current` with no edge within one pixel in `previous`, and the reverse, over all edges."""
    from scipy.ndimage import binary_dilation
    near_prev = binary_dilation(previous, structure=np.ones((3, 3), bool))
    near_cur = binary_dilation(current, structure=np.ones((3, 3), bool))
    appeared = current & ~near_prev
    vanished = previous & ~near_cur
    total = max(int(previous.sum() + current.sum()), 1)
    return (int(appeared.sum()) + int(vanished.sum())) / total


def cmd_canny(args):
    low, high, sigma = finite(args.low, "low", 0), finite(args.high, "high", 0), finite(args.sigma, "sigma", 0)
    if args.frames:
        paths = list_frames(args.frames, args.pattern)
        out_dir = Path(args.out_dir)
        previous, rows, flicker = None, [], []
        for p in paths:
            grey, _ = load_grey(p)
            edges, _ = canny(grey, low, high, sigma, args.l2, previous if args.temporal_hysteresis else None)
            write_image(out_dir / (p.stem + ".png"), edges.astype(np.float64)[..., None], force=args.force, sources=[p])
            row = {"frame": p.name, "edge_pixels": int(edges.sum())}
            if previous is not None:
                row["flicker"] = round(edge_flicker(previous, edges), 4)
                flicker.append(row["flicker"])
            rows.append(row)
            previous = edges
        findings = []
        if flicker and float(np.median(flicker)) > 0.2:
            findings.append(finding("WARN", "edge-flicker", "over a fifth of the edges appear or vanish from frame to frame: "
                                    "raise sigma, separate the thresholds further, or use --temporal-hysteresis",
                                    median_flicker=round(float(np.median(flicker)), 4)))
        return {"tool": TOOL, "operation": "canny (sequence)", "frames": len(paths), "low": low, "high": high, "sigma": sigma,
                "temporal_hysteresis": bool(args.temporal_hysteresis), "per_frame": rows, "out_dir": str(out_dir),
                "findings": findings, "status": overall(findings)}
    grey, info = load_grey(args.input)
    edges, mag = canny(grey, low, high, sigma, args.l2)
    write_image(args.out, edges.astype(np.float64)[..., None], force=args.force, sources=[args.input])
    from scipy.ndimage import label
    pieces = int(label(edges, structure=np.ones((3, 3), bool))[1])
    findings = []
    if edges.any() and pieces > 0.02 * edges.sum():
        findings.append(finding("WARN", "fragmented", "edges break into many short pieces: noise or texture is reaching "
                                "the thresholds; increase sigma or the low threshold", pieces=pieces))
    p = np.percentile(np.sqrt(mag) if args.l2 else mag, [50, 90, 99])
    return {"tool": TOOL, "operation": "canny", "input": info, "output": str(args.out), "sigma": sigma, "low": low, "high": high,
            "norm": "L2" if args.l2 else "L1", "edge_pixels": int(edges.sum()), "edge_pieces": pieces,
            "gradient_percentiles_50_90_99": [round(float(v), 2) for v in p],
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- Laplacian of Gaussian
def log_response(grey, sigma):
    from scipy.ndimage import gaussian_laplace
    return gaussian_laplace(grey, sigma, mode="reflect") * sigma * sigma      # scale-normalised


def zero_crossings(resp, min_slope):
    """Pixels where the response changes sign against the right or lower neighbour with a jump above min_slope."""
    zc = np.zeros(resp.shape, bool)
    for a, b in ((resp[:, :-1], resp[:, 1:]), (resp[:-1, :], resp[1:, :])):
        cross = (np.sign(a) * np.sign(b) < 0) & (np.abs(a - b) > min_slope)
        if a.shape[1] != resp.shape[1]:
            zc[:, :-1] |= cross & (np.abs(a) <= np.abs(b))
            zc[:, 1:] |= cross & (np.abs(a) > np.abs(b))
        else:
            zc[:-1, :] |= cross & (np.abs(a) <= np.abs(b))
            zc[1:, :] |= cross & (np.abs(a) > np.abs(b))
    return zc


def cmd_laplacian(args):
    grey, info = load_grey(args.input)
    sigma = finite(args.sigma, "sigma", 0.3)
    resp = log_response(grey, sigma)
    zc = zero_crossings(resp, finite(args.min_slope, "min slope", 0))
    report = {"tool": TOOL, "operation": "laplacian", "input": info, "sigma": sigma, "min_slope": args.min_slope,
              "crossing_pixels": int(zc.sum()), "response_abs_p99": round(float(np.percentile(np.abs(resp), 99)), 3),
              "note": "zero crossings mark where intensity bends at this scale; they are candidate edges, not closed contours"}
    if args.out:
        if Path(args.out).suffix.lower() == ".npy":
            write_image(args.out, resp[..., None], force=args.force, sources=[args.input])
        else:
            scale = max(float(np.percentile(np.abs(resp), 99.5)), 1e-9)
            write_image(args.out, np.clip(0.5 + 0.5 * resp / scale, 0, 1)[..., None], bits=16, force=args.force,
                        sources=[args.input])
        report["output"] = str(args.out)
    if args.crossings:
        write_image(args.crossings, zc.astype(np.float64)[..., None], force=args.force, sources=[args.input])
        report["crossings"] = str(args.crossings)
    report["status"] = "PASS"
    return report


# ---------------------------------------------------------------- Hough
def hough_lines(edges, theta_step_deg=1.0, rho_step=1.0):
    ys, xs = np.nonzero(edges)
    h, w = edges.shape
    thetas = np.deg2rad(np.arange(0, 180, theta_step_deg))
    diag = math.hypot(h, w)
    nrho = int(2 * math.ceil(diag / rho_step) + 1)
    offset = (nrho - 1) // 2
    acc = np.zeros((len(thetas), nrho), np.int64)
    cos, sin = np.cos(thetas), np.sin(thetas)
    for i in range(len(thetas)):
        r = np.round((xs * cos[i] + ys * sin[i]) / rho_step).astype(np.int64) + offset
        np.add.at(acc[i], r, 1)
    return acc, thetas, offset, rho_step


def peaks(acc, thetas, offset, step, count, min_votes, theta_gap_deg=3.0, rho_gap=4.0):
    """Strongest local maxima, skipping any within the gaps of one already taken. A line near 0 degrees also
    appears near 180 with its rho negated, so that twin is checked as well."""
    from scipy.ndimage import maximum_filter
    local = acc == maximum_filter(acc, size=(3, 3), mode="nearest")
    cand = np.argwhere(local & (acc >= min_votes))
    order = np.argsort(-acc[cand[:, 0], cand[:, 1]], kind="stable")
    chosen = []
    for k in order:
        ti, ri = int(cand[k][0]), int(cand[k][1])
        th, rho = math.degrees(thetas[ti]), (ri - offset) * step
        twin = False
        for t2, r2, _, _ in chosen:
            if (abs(th - t2) <= theta_gap_deg and abs(rho - r2) <= rho_gap) or \
               (abs(abs(th - t2) - 180) <= theta_gap_deg and abs(rho + r2) <= rho_gap):
                twin = True
                break
        if not twin:
            chosen.append((th, rho, ti, ri))
        if len(chosen) == count:
            break
    return [(ti, ri) for _, _, ti, ri in chosen]


def hough_circles(grey, edges, radii, sigma=1.0):
    """Each edge pixel votes for centres at each radius along its gradient direction, both ways."""
    dx, dy = sobel(smooth(grey, sigma))
    ys, xs = np.nonzero(edges)
    mag = np.hypot(dx[ys, xs], dy[ys, xs])
    ok = mag > 1e-9
    ys, xs, ux, uy = ys[ok], xs[ok], dx[ys, xs][ok] / mag[ok], dy[ys, xs][ok] / mag[ok]
    h, w = edges.shape
    acc = np.zeros((len(radii), h, w), np.int64)
    for k, r in enumerate(radii):
        for sign in (1, -1):
            cx = np.round(xs + sign * r * ux).astype(int)
            cy = np.round(ys + sign * r * uy).astype(int)
            inside = (cx >= 0) & (cx < w) & (cy >= 0) & (cy < h)
            np.add.at(acc[k], (cy[inside], cx[inside]), 1)
    return acc


def cmd_hough(args):
    arr, info = read_image(args.edges)
    edges = cc.mask_from(arr, "auto") >= 0.5
    report = {"tool": TOOL, "operation": "hough", "edges": dict(info, path=str(args.edges)), "edge_pixels": int(edges.sum())}
    h, w = edges.shape
    overlay_lines, overlay_circles = [], []
    if args.circles:
        if not args.input:
            raise ValueError("--circles needs --input (the picture, for gradient directions)")
        grey, _ = load_grey(args.input)
        lo, hi = [int(v) for v in args.radii.split(":")]
        radii = list(range(lo, hi + 1))
        acc = hough_circles(grey, edges, radii, finite(args.sigma, "sigma", 0))
        found = []
        from scipy.ndimage import maximum_filter
        local = acc == maximum_filter(acc, size=(3, 7, 7))
        cand = np.argwhere(local & (acc >= args.min_votes))
        cand = cand[np.argsort(-acc[cand[:, 0], cand[:, 1], cand[:, 2]])][:args.lines]
        for k, cy, cx in cand:
            votes = int(acc[k, cy, cx])
            found.append({"centre": [int(cx), int(cy)], "radius": radii[k], "votes": votes,
                          "support": round(votes / (2 * math.pi * radii[k]), 3)})
            overlay_circles.append((cx, cy, radii[k]))
        report["circles"] = found
    else:
        acc, thetas, offset, step = hough_lines(edges, finite(args.theta_step, "theta step", 0.05, 10), 1.0)
        found = []
        for ti, ri in peaks(acc, thetas, offset, step, args.lines, args.min_votes):
            theta, rho = float(thetas[ti]), float((ri - offset) * step)
            found.append({"rho": round(rho, 2), "theta_deg": round(math.degrees(theta), 2), "votes": int(acc[ti, ri])})
            overlay_lines.append((rho, theta))
        report["lines"] = found
        report["convention"] = "x cos(theta) + y sin(theta) = rho, origin at the top-left pixel centre, y down"
    if args.overlay:
        if not args.input:
            raise ValueError("--overlay needs --input")
        from PIL import Image, ImageDraw
        base, _ = read_image(args.input)
        colour, _ = cc.split_alpha(base)
        rgb = np.repeat(colour, 3, -1) if colour.shape[-1] == 1 else colour[..., :3]
        img = Image.fromarray(np.round(np.clip(rgb, 0, 1) * 255).astype(np.uint8))
        draw = ImageDraw.Draw(img)
        for rho, theta in overlay_lines:
            c, s = math.cos(theta), math.sin(theta)
            x0, y0 = c * rho, s * rho
            draw.line([(x0 - 2 * (h + w) * s, y0 + 2 * (h + w) * c), (x0 + 2 * (h + w) * s, y0 - 2 * (h + w) * c)],
                      fill=(255, 40, 40), width=1)
        for cx, cy, r in overlay_circles:
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(40, 255, 40), width=1)
        write_image(args.overlay, np.asarray(img, dtype=np.float64) / 255, force=args.force, sources=[args.input, args.edges])
        report["overlay"] = str(args.overlay)
    findings = []
    if not found:
        findings.append(finding("WARN", "nothing-found", "no peak reached --min-votes; lower it or clean the edges first"))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- density
def cmd_density(args):
    grey, info = load_grey(args.input)
    edges, _ = canny(grey, finite(args.low, "low", 0), finite(args.high, "high", 0), finite(args.sigma, "sigma", 0))
    radius = max(1, int(args.window) // 2)
    density = cc.box(edges.astype(np.float64), radius)
    write_image(args.out, np.clip(density / max(float(density.max()), 1e-9), 0, 1)[..., None], bits=16,
                force=args.force, sources=[args.input])
    report = {"tool": TOOL, "operation": "density", "input": info, "output": str(args.out), "window_px": 2 * radius + 1,
              "edge_fraction": round(float(edges.mean()), 5),
              "densest_window_fraction": round(float(density.max()), 4)}
    findings = []
    if args.focus:
        arr, _ = read_image(args.focus)
        focus = cc.mask_from(arr, "auto") >= 0.5
        if focus.shape != edges.shape:
            raise ValueError("--focus must match the input size")
        share_edges = float(edges[focus].sum()) / max(float(edges.sum()), 1.0)
        share_area = float(focus.mean())
        report.update({"focus_area_share": round(share_area, 4), "focus_edge_share": round(share_edges, 4),
                       "focus_edge_concentration": round(share_edges / max(share_area, 1e-9), 3)})
        outside = density * ~focus
        report["busiest_outside_focus_xy"] = [int(v) for v in np.unravel_index(np.argmax(outside), outside.shape)[::-1]]
        if share_edges < share_area:
            findings.append(finding("WARN", "detail-outside-focus", "the focus area holds a smaller share of the fine edges "
                                    "than of the frame: busy detail elsewhere competes with it; quieten the busiest "
                                    "region first", focus_edge_share=round(share_edges, 4), focus_area_share=round(share_area, 4)))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    rng = np.random.default_rng(8)
    yy, xx = np.mgrid[0:80, 0:100]
    rect = ((xx >= 20) & (xx < 70) & (yy >= 15) & (yy < 60)).astype(float) * 160 + 40
    noisy = np.clip(rect + rng.normal(0, 6, rect.shape), 0, 255)
    # Sobel: a vertical step has its gradient along x.
    dx, dy = sobel(np.where(xx < 50, 30.0, 200.0))
    assert np.abs(dx).max() == 680 and np.abs(dy).max() == 0
    results["sobel_step"] = "PASS"
    # Canny: thin edges on the rectangle outline, none in the flat interior.
    edges, _ = canny(noisy, 60, 150, 1.4)
    on_outline = np.zeros_like(edges)
    on_outline[14:62, 18:72] = True
    on_outline[17:58, 22:68] = False
    blocks = edges[:-1, :-1] & edges[1:, :-1] & edges[:-1, 1:] & edges[1:, 1:]
    assert edges.sum() > 150 and (edges & ~on_outline).sum() == 0 and not blocks.any(), (edges.sum(), (edges & ~on_outline).sum())
    results["canny_rectangle"] = "PASS"
    # Temporal hysteresis: a short faint edge whose strength hovers just under the high threshold blinks on and
    # off without it, and holds once seen with it.
    faint = np.full(xx.shape, 100.0)
    faint[30:36, 50:] = 120.0
    _, clean_mag = canny(faint, 1, 2, 1.0)
    peak = float(clean_mag[30:36, 45:55].max())
    frames = [np.clip(faint + rng.normal(0, 2.0, faint.shape), 0, 255) for _ in range(16)]

    def run(temporal):
        prev, flick = None, []
        for f in frames:
            e, _ = canny(f, 0.4 * peak, peak + 6, 1.0, previous=prev if temporal else None)
            e[:, :40] = False                                 # judge only the faint edge, not noise elsewhere
            e[:20] = False
            e[45:] = False
            if prev is not None:
                flick.append(edge_flicker(prev, e))
            prev = e
        return float(np.mean(flick))
    plain_flicker, held_flicker = run(False), run(True)
    assert held_flicker < plain_flicker, (plain_flicker, held_flicker)
    results["temporal_hysteresis"] = {"flicker_plain": round(plain_flicker, 4), "flicker_held": round(held_flicker, 4)}
    # Laplacian of Gaussian: zero crossings of a bright disc ring it at about its radius.
    disc = np.where(np.hypot(xx - 50, yy - 40) <= 18, 220.0, 30.0)
    zc = zero_crossings(log_response(disc, 2.0), 5.0)
    r = np.hypot(xx - 50, yy - 40)[zc]
    assert zc.sum() > 80 and abs(np.median(r) - 18) < 1.5, (zc.sum(), np.median(r))
    results["log_crossings"] = "PASS"
    # Hough lines: the rectangle's sides come back at 0 and 90 degrees with the right offsets.
    clean_edges, _ = canny(rect, 60, 150, 1.0)
    acc, thetas, offset, step = hough_lines(clean_edges)
    # Smoothing can split a side's edge pixels across two rows, so a peak may sit one bin off 0 or 90 degrees.
    found = [(round(math.degrees(thetas[t])), float((ri - offset) * step)) for t, ri in peaks(acc, thetas, offset, step, 4, 30)]
    assert len(found) == 4, found
    vertical = sorted(r for t, r in found if t in (0, 1, 179))
    horizontal = sorted(r for t, r in found if 89 <= t <= 91)
    assert len(vertical) == 2 and len(horizontal) == 2, found
    assert abs(vertical[0] - 19.5) <= 1.5 and abs(vertical[1] - 69.5) <= 1.5, vertical
    assert abs(horizontal[0] - 14.5) <= 1.5 and abs(horizontal[1] - 59.5) <= 1.5, horizontal
    results["hough_lines"] = found
    # Hough circles: a ring's centre and radius.
    ring = np.where(np.hypot(xx - 47, yy - 38) <= 22, 200.0, 40.0)
    ring_edges, _ = canny(ring, 60, 150, 1.0)
    acc_c = hough_circles(ring, ring_edges, list(range(18, 27)))
    k, cy, cx = np.unravel_index(np.argmax(acc_c), acc_c.shape)
    assert abs(cx - 47) <= 1 and abs(cy - 38) <= 1 and abs(list(range(18, 27))[k] - 22) <= 1, (cx, cy, k)
    results["hough_circle"] = "PASS"
    # Density: busy texture outside the focus is flagged.
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        busy = np.where((xx // 3 + yy // 3) % 2 == 0, 200.0, 50.0)
        busy[20:60, 30:70] = 120.0
        busy[35:45, 45:55] = 200.0
        write_image(tmp / "busy.png", busy[..., None] / 255.0)
        focus = np.zeros((80, 100))
        focus[20:60, 30:70] = 1
        write_image(tmp / "focus.png", focus[..., None])
        ns = argparse.Namespace(input=tmp / "busy.png", out=tmp / "heat.png", window=15, focus=tmp / "focus.png",
                                low=50.0, high=150.0, sigma=1.0, force=False)
        d = cmd_density(ns)
        assert any(f["code"] == "detail-outside-focus" for f in d["findings"]), d
    results["density_focus"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    p = sub.add_parser("sobel", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", help="gradient magnitude picture")
    p.add_argument("--npy", help="raw dx, dy as HxWx2 float32")
    p.add_argument("--sigma", type=float, default=0.0)
    p = sub.add_parser("canny", parents=[common])
    p.add_argument("--input")
    p.add_argument("--out")
    p.add_argument("--frames")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--out-dir")
    p.add_argument("--sigma", type=float, default=1.0, help="Gaussian smoothing before gradients (0 skips it)")
    p.add_argument("--low", type=float, default=50.0)
    p.add_argument("--high", type=float, default=150.0)
    p.add_argument("--l2", action="store_true", help="Euclidean gradient norm instead of |dx| + |dy|")
    p.add_argument("--temporal-hysteresis", action="store_true", help="--frames: keep last frame's edges above low")
    p = sub.add_parser("laplacian", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", help="response as .npy (signed) or a mid-grey picture")
    p.add_argument("--crossings", help="zero-crossing mask")
    p.add_argument("--sigma", type=float, default=2.0)
    p.add_argument("--min-slope", type=float, default=2.0)
    p = sub.add_parser("hough", parents=[common])
    p.add_argument("--edges", required=True, help="edge mask, for example from canny")
    p.add_argument("--input", help="the picture (needed for circles and overlays)")
    p.add_argument("--lines", type=int, default=10, help="how many lines or circles to return")
    p.add_argument("--min-votes", type=int, default=50)
    p.add_argument("--theta-step", type=float, default=1.0, help="degrees per angle bin")
    p.add_argument("--circles", action="store_true")
    p.add_argument("--radii", default="10:40", help="circle radii as min:max pixels")
    p.add_argument("--sigma", type=float, default=1.0)
    p.add_argument("--overlay")
    p = sub.add_parser("density", parents=[common])
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--window", type=int, default=15)
    p.add_argument("--focus", help="mask of where attention should go")
    p.add_argument("--low", type=float, default=50.0)
    p.add_argument("--high", type=float, default=150.0)
    p.add_argument("--sigma", type=float, default=1.0)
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
    if args.command == "canny" and not ((args.input and args.out) or (args.frames and args.out_dir)):
        parser.error("canny needs --input and --out, or --frames and --out-dir")
    try:
        report = {"sobel": cmd_sobel, "canny": cmd_canny, "laplacian": cmd_laplacian, "hough": cmd_hough,
                  "density": cmd_density}[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.report, args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
