#!/usr/bin/env python3
"""Render a designing-motion-graphics scene (rects, ellipses, polygons, paths and text with keyframed tracks) to PNG frames.

The scene is the same JSON the other tools read (assets/motion-scene.schema.json): a frame, a safe area and
elements whose x, y, w, h, scale, rotation and opacity tracks use per-interval easing, with parent transforms.
Frames are anti-aliased (exact scanline coverage, supersampled) and composited with source-over in 8-bit sRGB.
This is a layout and timing preview with real geometry; it is not a browser, so fonts, filters and blend modes
are not reproduced. Use it to look at the in-between frames of a layout, the midpoint of a transition and the
densest overlap, and to feed review_sheets.py and frame_safe_area.py --frames.

  scene_render.py SCENE.json --out-dir DIR [--fps 24] [--times 0,0.5,1] [--sheet] [--ss 3] [--force]

Writes frame_NNNN.png (or t_<ms>.png for --times) and, with --sheet, contact.png with labels. Never replaces an
existing file without --force. Exit 0 on success, 2 on invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "scene_render"


def rounded_rect(x, y, w, h, r, seg=8):
    r = max(0.0, min(r, w / 2, h / 2))
    if r <= 0:
        return np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], dtype=float)
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append([cx + r * math.cos(a), cy + r * math.sin(a)])
    return np.array(pts, dtype=float)


def _load_font(el, size_px):
    from PIL import ImageFont
    path = el.get("font")
    try:
        if path:
            return ImageFont.truetype(path, int(round(size_px)))
    except OSError:
        pass
    try:
        return ImageFont.load_default(size=max(1, int(round(size_px))))
    except TypeError:
        return ImageFont.load_default()


def text_coverage(scene, el, t, size, ss):
    """Coverage of a text element under its world matrix, at the supersampled size, as a float array."""
    from PIL import Image, ImageDraw
    w, h = int(size[0]), int(size[1])
    bx, by, bw, bh = el["box"]
    fs = float(el.get("font_size", max(8.0, bh * 0.8)))
    k = float(ss)
    font = _load_font(el, fs * k)
    layer = Image.new("L", (max(1, int(math.ceil(bw * k))), max(1, int(math.ceil(bh * k)))), 0)
    dr = ImageDraw.Draw(layer)
    anchor = el.get("align", "left")
    tx = 0.0
    if anchor in ("center", "right"):
        wtxt = dr.textlength(str(el.get("text", "")), font=font)
        tx = (layer.width - wtxt) / (2 if anchor == "center" else 1)
    dr.text((tx, 0), str(el.get("text", "")), fill=255, font=font)
    m = core.world_matrix(scene, el, t)
    inv = np.linalg.inv(m)
    # output (supersampled) pixel (X, Y) -> frame coords (X / ss, Y / ss) -> rest coords -> layer pixel
    to_layer = np.array([[k, 0, -bx * k], [0, k, -by * k], [0, 0, 1]]) @ inv @ np.array([[1.0 / ss, 0, 0], [0, 1.0 / ss, 0], [0, 0, 1]])
    data = (to_layer[0, 0], to_layer[0, 1], to_layer[0, 2], to_layer[1, 0], to_layer[1, 1], to_layer[1, 2])
    out = layer.transform((w * ss, h * ss), Image.AFFINE, data, resample=Image.BILINEAR)
    arr = np.asarray(out, dtype=np.float32) / 255.0
    return arr.reshape(h, ss, w, ss).mean(axis=(1, 3))


def render_frame(scene, t, ss=3):
    fw, fh = int(scene["frame"]["width"]), int(scene["frame"]["height"])
    bg = core.parse_colour(scene["frame"].get("background", "#ffffff"), (255, 255, 255))
    canvas = np.empty((fh, fw, 3), dtype=np.float32)
    canvas[:] = np.array(bg, dtype=np.float32)
    for el in scene["elements"]:
        op = core.element_opacity(scene, el, t)
        if op <= 0:
            continue
        fill = core.parse_colour(el.get("fill", "#111827"), (17, 24, 39)) if el.get("fill", "x") != "none" else None
        stroke = core.parse_colour(el["stroke"]) if el.get("stroke") else None
        if el["kind"] == "text":
            if fill is not None:
                canvas = core.composite_over(canvas, text_coverage(scene, el, t, (fw, fh), ss), fill, op)
            continue
        if el["kind"] == "rect" and el.get("radius"):
            tr = el["tracks"]
            x, y, w, h = el["box"]
            if "w" in tr or "h" in tr:
                w = core._track_value(tr["w"], t) if "w" in tr else w
                h = core._track_value(tr["h"], t) if "h" in tr else h
            base = rounded_rect(x, y, w, h, float(el["radius"]))
            poly = core.apply_matrix(core.world_matrix(scene, el, t), base)
            subs = [(poly, True)]
        elif el["kind"] == "path":
            m = core.world_matrix(scene, el, t)
            subs = []
            for s in core.parse_path(el["d"]):
                pts = core.apply_matrix(m, core.flatten_subpath(s, 0.1))
                subs.append((pts, s["closed"]))
        else:
            subs = [(core.element_polygon(scene, el, t), True)]
        if fill is not None:
            cov = core.coverage_from_polys((fw, fh), [p for p, c in subs if c and len(p) >= 3], el.get("fill_rule", "nonzero"), ss)
            canvas = core.composite_over(canvas, cov, fill, op)
        if stroke is not None:
            m = core.world_matrix(scene, el, t)
            scale = math.sqrt(abs(np.linalg.det(m[:2, :2]))) or 1.0
            width = float(el.get("stroke_width", 1.0)) * scale
            polys = []
            for p, c in subs:
                polys += core.stroke_polygons(p, width, c, el.get("stroke_join", "miter"), el.get("stroke_cap", "butt"), float(el.get("miterlimit", 4.0)))
            canvas = core.composite_over(canvas, core.coverage_from_polys((fw, fh), polys, "union", ss), stroke, op)
    return core.to_image(canvas)


def render_scene(scene, out_dir, times=None, ss=3, force=False, sheet=False, columns=6):
    from PIL import Image, ImageDraw
    times = times if times is not None else core.frame_times(scene)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files, thumbs = [], []
    for k, t in enumerate(times):
        img = render_frame(scene, t, ss)
        files.append(core.save_image(img, out / f"frame_{k:04d}.png", force))
        thumbs.append((k, t, img))
    contact = None
    if sheet and thumbs:
        tw = max(160, int(scene["frame"]["width"] // 4))
        th = int(tw * scene["frame"]["height"] / scene["frame"]["width"])
        cols = max(1, min(columns, len(thumbs)))
        rows = (len(thumbs) + cols - 1) // cols
        im = Image.new("RGB", (cols * tw, rows * (th + 14)), (236, 236, 236))
        dr = ImageDraw.Draw(im)
        for i, (k, t, img) in enumerate(thumbs):
            cx, cy = (i % cols) * tw, (i // cols) * (th + 14)
            im.paste(img.resize((tw, th), Image.LANCZOS), (cx, cy + 14))
            dr.text((cx + 3, cy + 1), f"{k}  t={t:.3f}s", fill=(20, 20, 20))
        contact = core.save_image(im, out / "contact.png", force)
    return files, contact


def self_test():
    import tempfile
    spec = {"frame": {"width": 160, "height": 90, "fps": 4, "duration": 1.0, "background": "#ffffff"},
            "elements": [
                {"id": "bar", "kind": "rect", "box": [10, 10, 40, 20], "fill": "#ff0000",
                 "tracks": {"x": [{"t": 0, "v": 10, "ease": "linear"}, {"t": 1, "v": 110}]}},
                {"id": "dot", "kind": "ellipse", "box": [60, 50, 20, 20], "fill": "#0000ff", "parent": "bar",
                 "tracks": {"opacity": [{"t": 0, "v": 1}, {"t": 1, "v": 0}]}},
                {"id": "txt", "kind": "text", "box": [10, 60, 80, 20], "text": "Hi", "font_size": 16, "fill": "#000000"}]}
    scene = core.load_scene(spec)
    img0 = render_frame(scene, 0.0)
    img1 = render_frame(scene, 0.75)
    a0, a1 = np.asarray(img0), np.asarray(img1)
    checks = {
        "size": img0.size == (160, 90),
        "red bar at t=0 covers its rest box": tuple(a0[20, 30]) == (255, 0, 0) and tuple(a0[5, 5]) == (255, 255, 255),
        "red bar moved at t=0.75 (x = 85)": tuple(a1[20, 105]) == (255, 0, 0) and tuple(a1[20, 30]) == (255, 255, 255),
        "child follows its parent": tuple(a0[60, 70]) == (0, 0, 255) and a1[60, 70 + 75].tolist()[2] > a1[60, 70 + 75].tolist()[0],
        "child opacity track fades it": a1[60, 145].tolist()[0] > 150,
        "text drew some ink": int((np.asarray(img0)[60:80, 10:50].sum(axis=2) < 700).sum()) > 20,
    }
    with tempfile.TemporaryDirectory() as d:
        files, contact = render_scene(scene, d, None, 2, False, True)
        checks["frames and sheet written"] = len(files) == 4 and contact is not None and Path(contact).exists()
        try:
            render_scene(scene, d, None, 2, False, False)
            checks["refuses to overwrite"] = False
        except FileExistsError:
            checks["refuses to overwrite"] = True
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", nargs="?", help="scene JSON")
    ap.add_argument("--out-dir", help="folder for the frames")
    ap.add_argument("--fps", type=float, help="override the scene frame rate")
    ap.add_argument("--duration", type=float, help="override the scene duration in seconds")
    ap.add_argument("--times", help="comma-separated times in seconds instead of every frame")
    ap.add_argument("--ss", type=int, default=3, help="supersampling per axis (default 3)")
    ap.add_argument("--sheet", action="store_true", help="also write contact.png")
    ap.add_argument("--force", action="store_true", help="replace existing outputs")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.scene or not a.out_dir:
            ap.error("give SCENE.json and --out-dir, or --self-test")
        spec = core.load_json(a.scene)
        require_valid(spec, "motion-scene.schema.json")
        if a.fps:
            spec.setdefault("frame", {})["fps"] = a.fps
        if a.duration is not None:
            spec.setdefault("frame", {})["duration"] = a.duration
        scene = core.load_scene(spec)
        times = [float(v) for v in a.times.split(",")] if a.times else None
        files, contact = render_scene(scene, a.out_dir, times, max(1, a.ss), a.force, a.sheet)
        report = {"tool": TOOL, "status": "PASS", "frames": len(files), "directory": str(Path(a.out_dir).resolve()), "contact_sheet": contact,
                  "size": [int(scene["frame"]["width"]), int(scene["frame"]["height"])], "times": times or core.frame_times(scene)}
        core.emit_json(report)
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
