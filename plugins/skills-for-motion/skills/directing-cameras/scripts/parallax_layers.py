#!/usr/bin/env python3
"""Build parallax layers from depth and compute their displacement.

  split     cut an image into depth layers using its depth map (quantile, log-depth k-means or explicit
            boundaries); feather cut edges, fill each layer's hidden region behind nearer layers by
            diffusion so a camera move can reveal it, pad every layer for overscan, write RGBA PNGs and
            a layer-scene JSON that `layer_camera_render.py` can render directly.
  displace  screen displacement of layers at given depths for a lateral camera move (exact pinhole:
            dx_px = -t * fx / depth) and scale change for a dolly; the relative shift between neighbours
            is the disocclusion each move opens, compared with the hidden-region fill.
  scroll    scroll-linked parallax: progress of an element through the viewport for several viewport
            heights, each layer's offset from a reference plane, the reduced-motion (static) offsets,
            and offsets that would exceed a layer's overscan.
  loop      speeds for tiled layers that close one common cycle: travel per cycle must be a whole number
            (at least one) of tile widths; keeps the depth ordering of speeds and reports the ratio error.

Depth is distance along the viewing axis. Image paths in written scenes are relative to the scene file.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import _camera_core as cc
import _camera_image as ci


# ---------------------------------------------------------------- split

def kmeans_1d(values, k, iterations=50):
    v = np.sort(values)
    centres = np.quantile(v, (np.arange(k) + 0.5) / k)
    for _ in range(iterations):
        edges = (centres[:-1] + centres[1:]) / 2
        labels = np.searchsorted(edges, v)
        new = np.array([v[labels == i].mean() if np.any(labels == i) else centres[i] for i in range(k)])
        if np.allclose(new, centres):
            break
        centres = new
    return (centres[:-1] + centres[1:]) / 2


def layer_edges(depth, count, method, boundaries):
    if boundaries:
        inner = sorted(float(b) for b in boundaries)
    elif method == "quantile":
        inner = list(np.quantile(depth, np.linspace(0, 1, count + 1))[1:-1])
    elif method == "kmeans":
        inner = list(np.exp(kmeans_1d(np.log(depth.ravel()), count)))
    else:
        raise ValueError("method must be quantile or kmeans, or give --boundaries")
    return [float(depth.min()) - 1e-9] + inner + [float(depth.max()) + 1e-9]


def shift(a, dy, dx):
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = a[ys, xs]
    return out


def upsample2(a):
    """Double an (h, w, c) array with bilinear weights on half-pixel centres (0.75 own, 0.25 nearer neighbour)."""
    for axis in (0, 1):
        n = a.shape[axis]
        prev = np.take(a, np.maximum(np.arange(n) - 1, 0), axis=axis)
        nxt = np.take(a, np.minimum(np.arange(n) + 1, n - 1), axis=axis)
        both = np.stack([0.75 * a + 0.25 * prev, 0.75 * a + 0.25 * nxt], axis=axis + 1)
        shape = list(a.shape); shape[axis] = 2 * n
        a = both.reshape(shape)
    return a


def push_pull(colour, known):
    """Fill unknown pixels from known ones with a push-pull pyramid (box-filtered pull, bilinear blended push)."""
    levels = [(colour * known[..., None], known.astype(np.float64))]
    while min(levels[-1][1].shape) > 1:
        c, w = levels[-1]
        h, wd = w.shape
        if h % 2 or wd % 2:
            c = np.pad(c, ((0, h % 2), (0, wd % 2), (0, 0)))
            w = np.pad(w, ((0, h % 2), (0, wd % 2)))
        c2 = c[0::2, 0::2] + c[1::2, 0::2] + c[0::2, 1::2] + c[1::2, 1::2]
        w2 = w[0::2, 0::2] + w[1::2, 0::2] + w[0::2, 1::2] + w[1::2, 1::2]
        levels.append((c2, w2))
    c, w = levels[-1]
    col = np.where(w[..., None] > 0, c / np.maximum(w, 1e-12)[..., None], 0.0)
    for c, w in reversed(levels[:-1]):
        up = upsample2(col)[: w.shape[0], : w.shape[1]]
        a = np.minimum(w, 1.0)[..., None]
        col = a * (c / np.maximum(w, 1e-12)[..., None]) + (1 - a) * up
    return col


def dilate(mask, radius):
    out = mask.copy()
    for _ in range(int(radius)):
        grown = out.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            grown |= shift(out, dy, dx)
        out = grown
    return out


def diffuse_fill(colour, known, region, radius):
    """Fill straight colour into `region` within `radius` pixels of known pixels (radius None: everywhere)."""
    filled = push_pull(colour, known)
    reach = region if radius is None else (dilate(known, radius) & region)
    have = known | reach
    col = np.where(known[..., None], colour, filled)
    return col.astype(np.float32), have


def feather_alpha(mask, px):
    if px <= 0:
        return mask.astype(np.float32)
    k = ci.disc_kernel(px)
    return np.clip(ci.convolve_fft(mask.astype(np.float32)[..., None], k)[..., 0], 0.0, 1.0)


def split(args):
    img = ci.load_rgba(args.image)
    depth = ci.load_depth(args.depth, args.depth_near, args.depth_far, args.depth_encoding)
    if depth.shape != img.shape[:2]:
        raise ValueError(f"depth map {depth.shape} does not match image {img.shape[:2]}")
    edges = layer_edges(depth, args.layers, args.method, args.boundaries)
    out_dir = Path(args.out_dir)
    a = np.clip(img[..., 3:4], 1e-6, 1.0)
    straight = img[..., :3] / a
    h, w = depth.shape
    pad_x = int(round((args.overscan - 1) * w / 2))
    pad_y = int(round((args.overscan - 1) * h / 2))
    layers, findings = [], []
    masks = [(depth >= edges[i]) & (depth < edges[i + 1]) for i in range(len(edges) - 1)]
    for i in range(len(masks) - 1, -1, -1):   # far to near: index 0 is nearest
        mask = masks[i]
        if not mask.any():
            continue
        nearer = np.zeros_like(mask)
        for j in range(i):
            nearer |= masks[j]
        col, have = diffuse_fill(straight, mask, nearer, args.fill_px if i > 0 else 0)
        filled = have & nearer
        alpha = feather_alpha(mask, args.feather_px)
        alpha = np.maximum(alpha, filled.astype(np.float32))
        if i == len(masks) - 1:
            alpha = np.ones_like(alpha)        # the farthest layer is the backdrop: keep it solid
            col, _ = diffuse_fill(straight, mask, np.ones_like(mask), None)
        alpha = alpha * img[..., 3]
        rgba = np.concatenate([col * alpha[..., None], alpha[..., None]], axis=-1).astype(np.float32)
        if pad_x or pad_y:
            straight_pad = np.pad(col, ((pad_y, pad_y), (pad_x, pad_x), (0, 0)), mode="edge")
            alpha_pad = np.pad(alpha, ((pad_y, pad_y), (pad_x, pad_x)), mode="edge")
            rgba = np.concatenate([straight_pad * alpha_pad[..., None], alpha_pad[..., None]], axis=-1).astype(np.float32)
        name = f"layer_{i:02d}.png"
        path = ci.save_rgba(rgba, out_dir / name, (args.image, args.depth), args.force)
        med = float(np.median(depth[mask]))
        unfilled = int((nearer & ~have).sum()) if i > 0 else 0
        layers.append({"index": i, "image": path, "file": name, "depth_range_m": [float(depth[mask].min()), float(depth[mask].max())],
                       "median_depth_m": med, "pixel_fraction": float(mask.mean()), "hidden_pixels_filled": int(filled.sum()),
                       "hidden_pixels_unfilled": unfilled})
    layers.sort(key=lambda r: -r["median_depth_m"])
    report = {"tool": "parallax_layers", "operation": "split", "boundaries_m": edges[1:-1], "overscan": args.overscan,
              "fill_px": args.fill_px, "feather_px": args.feather_px, "layers": layers}
    if args.scene:
        scene_path = Path(args.scene)
        cards = []
        for r in layers:
            img_rel = Path(r["image"]).resolve()
            try:
                img_rel = img_rel.relative_to(scene_path.resolve().parent)
            except ValueError:
                pass
            cards.append({"id": f"layer_{r['index']:02d}", "image": img_rel.as_posix(), "fit": "start-frame",
                          "depth": r["median_depth_m"], "overscan": args.overscan})
        scene = {"frame": {"width": w, "height": h}, "fps": 24, "frames": [0, 47],
                 "lens": {"focal_mm": args.focal_mm, "filmback_mm": args.filmback_mm, "gate_fit": "horizontal"},
                 "camera": {"fps": 24, "frames": [0, 47], "path": {"type": "linear", "points": [[0, 0, 0], [0, 0, -0.1 * layers[-1]["median_depth_m"]]]},
                            "orientation": {"mode": "fixed", "rotation": [1, 0, 0, 0]}},
                 "shutter": {"angle_deg": 180, "samples": 1}, "cards": cards}
        report["scene"] = cc.write_bytes((json.dumps(scene, indent=2) + "\n").encode("utf-8"), scene_path, (), args.force)
        report["scene_note"] = "the camera block is a starting push of 10% of the nearest depth; replace it with the shot's move"
    unfilled = [r for r in layers if r["hidden_pixels_unfilled"] > 0]
    if unfilled:
        findings.append(cc.finding("WARN", "hidden-region-unfilled", "some hidden pixels behind nearer layers lie beyond the fill "
                                   "radius; a large move would reveal empty card there", layers=[r["index"] for r in unfilled]))
    report["findings"] = findings
    report["status"] = cc.overall(findings)
    return report


# ---------------------------------------------------------------- displace

def displace(args):
    lens = cc.Lens({"focal_mm": args.focal_mm, "filmback_mm": args.filmback_mm, "gate_fit": args.gate_fit},
                   {"width": args.resolution[0], "height": args.resolution[1]})
    fx, fy, _, _ = lens.focal_pixels()
    tx, ty, tz = args.camera_move
    rows = []
    for d in sorted(args.depths):
        d = cc.num(d, "depth", exclusive_min=0)
        # the camera looks down its local -Z, so a translation of tz along local Z changes the depth to d + tz
        # (a push is negative tz and brings the layer closer); the shift is taken at that depth, after the scale
        end = d + tz
        row = {"depth": d}
        if end <= 0:
            row.update({"dx_px": None, "dy_px": None, "scale": None, "note": "the dolly reaches or passes this layer"})
        else:
            row.update({"dx_px": -tx * fx / end, "dy_px": ty * fy / end})
            if tz:
                row["scale"] = d / end
        if args.reference_depth:
            row["reciprocal_ratio"] = args.reference_depth / d
        rows.append(row)
    findings = []
    for near, far in zip(rows, rows[1:]):
        if near["dx_px"] is None or far["dx_px"] is None:
            continue
        gap = math.hypot(near["dx_px"] - far["dx_px"], near["dy_px"] - far["dy_px"])
        near["reveals_behind_px"] = gap
        if args.fill_px is not None and gap > args.fill_px:
            findings.append(cc.finding("WARN", "disocclusion-exceeds-fill", "this move reveals more of the layer behind than its "
                                       "hidden-region fill; shorten the move or fill further", near_depth=near["depth"],
                                       far_depth=far["depth"], reveal_px=gap, fill_px=args.fill_px))
    return {"tool": "parallax_layers", "operation": "displace", "status": cc.overall(findings), "camera_move": args.camera_move,
            "fx_px": fx, "layers": rows, "findings": findings,
            "relation": "a lateral move t shifts a layer at depth d by t*fx/d pixels, so nearer layers move further; this is "
                        "exact for planes facing the camera. A push (negative tz) first scales a layer by d/(d + tz) about the "
                        "frame centre and the lateral shift is then taken at the new depth d + tz; reveals_behind_px is the "
                        "relative shift of neighbouring layers at the frame centre, and a push opens more reveal towards the edges"}


# ---------------------------------------------------------------- scroll

def scroll(args):
    rows, findings = [], []
    ref = cc.num(args.reference_depth, "reference_depth", exclusive_min=0)
    for vh in args.viewport_heights:
        span = vh + args.element_height
        for y in args.scroll_positions:
            p = (y + vh - args.element_top) / span
            pc = min(1.0, max(0.0, p))
            centred = (pc - 0.5) * span                     # element travel relative to its centred position
            offsets = {}
            for d in args.depths:
                rate = ref / d                              # on-screen speed relative to the reference plane
                off = -centred * (rate - 1.0)               # extra translation to apply to the layer
                offsets[str(d)] = off
                if args.layer_overscan_px is not None and abs(off) > args.layer_overscan_px:
                    findings.append(cc.finding("WARN", "offset-exceeds-overscan", "this layer moves further than its extra "
                                               "margin, so its edge would show", depth=d, scroll=y, viewport_height=vh, offset_px=off))
            rows.append({"viewport_height": vh, "scroll": y, "progress": p, "progress_clamped": pc, "offsets_px": offsets,
                         "reduced_motion_offsets_px": {str(d): 0.0 for d in args.depths}})
    return {"tool": "parallax_layers", "operation": "scroll", "status": cc.overall(findings), "reference_depth": ref,
            "rates": {str(d): ref / d for d in args.depths}, "samples": rows, "findings": findings[:40],
            "notes": "progress runs from the element's top entering the viewport bottom (0) to its bottom leaving the top (1); "
                     "the mapping is stateless, so scrolling back retraces it exactly"}


# ---------------------------------------------------------------- loop

def loop(args):
    if len(args.depths) != len(args.tile_widths):
        raise ValueError("give one tile width per depth")
    T = cc.num(args.cycle_s, "cycle_s", exclusive_min=0)
    base = cc.num(args.base_speed, "base_speed", exclusive_min=0)
    want = [base * args.reference_depth / d for d in args.depths]     # px/s keeping depth ratios
    best = None
    for scale_num in range(1, 400):
        # choose the reference count n0 for the nearest layer, derive the rest from the same world speed
        i0 = int(np.argmin(args.depths))
        v0 = scale_num * args.tile_widths[i0] / T
        k = v0 / want[i0]
        counts = [max(1, round(w * k * T / tw)) for w, tw in zip(want, args.tile_widths)]
        speeds = [n * tw / T for n, tw in zip(counts, args.tile_widths)]
        ratio_err = max(abs(s / (w * k) - 1) for s, w in zip(speeds, want))
        speed_err = abs(k - 1)
        # nearer layers must stay at least as fast as farther ones, or the depth order reverses
        ordered = all(speeds[i] >= speeds[j] - 1e-9 for i in range(len(speeds)) for j in range(len(speeds))
                      if args.depths[i] < args.depths[j])
        score = ratio_err + 0.25 * speed_err
        if ordered and (best is None or score < best[0]):
            best = (score, counts, speeds, ratio_err, k)
    if best is None:
        raise ValueError("no closing speed set keeps nearer layers at least as fast as farther ones")
    _, counts, speeds, ratio_err, k = best
    rows = [{"depth": d, "tile_width_px": tw, "wanted_px_s": w, "closing_px_s": s, "tiles_per_cycle": n}
            for d, tw, w, s, n in zip(args.depths, args.tile_widths, want, speeds, counts)]
    findings = []
    if ratio_err > 0.05:
        findings.append(cc.finding("WARN", "depth-ratio-drift", "closing speeds bend the depth ratios by more than 5%; lengthen "
                                   "the cycle or change tile widths", max_ratio_error=ratio_err))
    return {"tool": "parallax_layers", "operation": "loop", "status": cc.overall(findings), "cycle_s": T,
            "overall_speed_factor": k, "layers": rows, "max_ratio_error": ratio_err, "findings": findings,
            "check": "the tile images must also match their own left and right edges; render the wrap frame to confirm"}


# ---------------------------------------------------------------- self-test

def self_test():
    import tempfile
    # displacement is exact pinhole and nearer layers move further
    ns = argparse.Namespace(focal_mm=35.0, filmback_mm=[36.0, 24.0], gate_fit="horizontal", resolution=[1920, 1080],
                            camera_move=[0.2, 0.0, 0.0], depths=[2.0, 8.0], reference_depth=4.0, fill_px=30.0)
    d = displace(ns)
    fx = 35 * 1920 / 36
    assert abs(d["layers"][0]["dx_px"] + 0.2 * fx / 2) < 1e-9 and abs(d["layers"][0]["reciprocal_ratio"] - 2.0) < 1e-12
    assert d["layers"][0]["reveals_behind_px"] > 30 and d["status"] == "WARN"
    # a push (negative local Z, the camera looks down -Z) enlarges layers, nearest most; a pull shrinks them
    push = displace(argparse.Namespace(**{**vars(ns), "camera_move": [0.0, 0.0, -1.0], "depths": [2.0, 4.0, 0.5]}))
    scales = {r["depth"]: r["scale"] for r in push["layers"]}
    assert abs(scales[2.0] - 2.0) < 1e-12 and abs(scales[4.0] - 4.0 / 3.0) < 1e-12 and scales[0.5] is None
    pull = displace(argparse.Namespace(**{**vars(ns), "camera_move": [0.0, 0.0, 1.0], "depths": [4.0]}))
    assert abs(pull["layers"][0]["scale"] - 0.8) < 1e-12
    # scroll: the reference plane never needs an offset; reduced motion is static
    s = scroll(argparse.Namespace(reference_depth=1.0, depths=[1.0, 2.0], viewport_heights=[800.0, 600.0], element_top=1000.0,
                                  element_height=400.0, scroll_positions=[200.0, 800.0], layer_overscan_px=None))
    assert all(r["offsets_px"]["1.0"] == 0 for r in s["samples"])
    # loop: closing speeds are whole tiles per cycle and nearer layers stay faster
    lp = loop(argparse.Namespace(depths=[1.0, 2.0, 4.0], tile_widths=[512.0, 512.0, 1024.0], cycle_s=8.0, base_speed=200.0,
                                 reference_depth=1.0))
    for row in lp["layers"]:
        assert abs(row["closing_px_s"] * 8.0 / row["tile_width_px"] - row["tiles_per_cycle"]) < 1e-9 and row["tiles_per_cycle"] >= 1
    # split: two depths give two layers; the far layer's hidden region is filled with far colour
    tmp = Path(tempfile.mkdtemp(prefix="plx_"))
    try:
        from PIL import Image
        rgb = np.zeros((40, 60, 3), dtype=np.uint8); rgb[...] = (40, 90, 200); rgb[10:30, 20:40] = (220, 60, 40)
        Image.fromarray(rgb).save(tmp / "img.png")
        dep = np.full((40, 60), 10.0); dep[10:30, 20:40] = 2.0
        np.save(tmp / "depth.npy", dep)
        r = split(argparse.Namespace(image=str(tmp / "img.png"), depth=str(tmp / "depth.npy"), depth_near=None, depth_far=None,
                                     depth_encoding="linear-near-black", layers=2, method="quantile", boundaries=[5.0],
                                     out_dir=str(tmp / "layers"), fill_px=20, feather_px=0.0, overscan=1.2,
                                     scene=str(tmp / "scene.json"), focal_mm=35.0, filmback_mm=[36.0, 24.0], force=False))
        assert len(r["layers"]) == 2 and r["status"] == "PASS"
        far = ci.load_rgba(tmp / "layers" / "layer_01.png")
        assert far.shape[:2] == (48, 72)
        cy, cx = 24, 36
        assert far[cy, cx, 3] > 0.99 and far[cy, cx, 2] > far[cy, cx, 0]   # hidden region filled blue, opaque
        scene = json.loads((tmp / "scene.json").read_text(encoding="utf-8"))
        assert scene["cards"][0]["fit"] == "start-frame" and (tmp / scene["cards"][0]["image"]).exists()
    finally:
        for p in sorted(tmp.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
        tmp.rmdir()
    return {"tool": "parallax_layers", "status": "PASS", "checks": 12}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    def common(p):
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
    p = sp.add_parser("split", help="cut an image into depth layers with hidden-region fill and overscan")
    common(p)
    p.add_argument("--image", required=True); p.add_argument("--depth", required=True, help="depth .npy (metres) or grayscale image")
    p.add_argument("--depth-near", type=float); p.add_argument("--depth-far", type=float)
    p.add_argument("--depth-encoding", choices=["linear-near-black", "linear-near-white", "inverse"], default="linear-near-black")
    p.add_argument("--layers", type=int, default=4); p.add_argument("--method", choices=["quantile", "kmeans"], default="kmeans")
    p.add_argument("--boundaries", type=float, nargs="+", help="explicit depth boundaries (metres) instead of a method")
    p.add_argument("--out-dir", required=True); p.add_argument("--fill-px", type=float, default=40.0)
    p.add_argument("--feather-px", type=float, default=1.0, help="softness of cut edges")
    p.add_argument("--overscan", type=float, default=1.1, help="pad each layer by this factor for camera travel")
    p.add_argument("--scene", help="also write a layer-scene JSON here for layer_camera_render.py")
    p.add_argument("--focal-mm", type=float, default=35.0, help="lens written into the scene")
    p.add_argument("--filmback-mm", type=float, nargs=2, default=[36.0, 24.0])
    p.set_defaults(fn=split)
    p = sp.add_parser("displace", help="screen displacement and reveal per layer for a camera move")
    common(p)
    p.add_argument("--focal-mm", type=float, required=True); p.add_argument("--filmback-mm", type=float, nargs=2, default=[36.0, 24.0])
    p.add_argument("--gate-fit", choices=["horizontal", "vertical", "fill", "overscan", "auto"], default="horizontal")
    p.add_argument("--resolution", type=int, nargs=2, default=[1920, 1080])
    p.add_argument("--camera-move", type=float, nargs=3, required=True, metavar=("TX", "TY", "TZ"), help="camera translation in its own frame (it looks down -Z, so a push is negative TZ)")
    p.add_argument("--depths", type=float, nargs="+", required=True)
    p.add_argument("--reference-depth", type=float, help="also report the reciprocal ratio reference/depth")
    p.add_argument("--fill-px", type=float, help="hidden-region fill each layer carries")
    p.set_defaults(fn=displace)
    p = sp.add_parser("scroll", help="scroll-linked layer offsets for several viewport heights")
    common(p)
    p.add_argument("--reference-depth", type=float, required=True, help="depth of the plane that scrolls with the page")
    p.add_argument("--depths", type=float, nargs="+", required=True)
    p.add_argument("--viewport-heights", type=float, nargs="+", required=True)
    p.add_argument("--element-top", type=float, required=True); p.add_argument("--element-height", type=float, required=True)
    p.add_argument("--scroll-positions", type=float, nargs="+", required=True)
    p.add_argument("--layer-overscan-px", type=float)
    p.set_defaults(fn=scroll)
    p = sp.add_parser("loop", help="closing speeds for tiled layers over one cycle")
    common(p)
    p.add_argument("--depths", type=float, nargs="+", required=True); p.add_argument("--tile-widths", type=float, nargs="+", required=True)
    p.add_argument("--cycle-s", type=float, required=True); p.add_argument("--base-speed", type=float, required=True,
                                                                           help="px/s wanted at the reference depth")
    p.add_argument("--reference-depth", type=float, default=1.0)
    p.set_defaults(fn=loop)
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.cmd:
        ap.error("choose a subcommand or --self-test")
    sources = tuple(x for x in (getattr(args, "image", None), getattr(args, "depth", None)) if x)
    return cc.run_cli(args.fn, args, sources)


if __name__ == "__main__":
    sys.exit(main())
