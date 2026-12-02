#!/usr/bin/env python3
"""Move, resize, warp, pin, displace, lens-correct and re-orient pictures with one explicit coordinate convention
(pixel centres at integers, x right, y down) and one resample per operation, in associated linear light.

Subcommands:
  matrix    compose 2-D operations (translate, scale, rotate, shear, flip, raw matrix), each optionally about a
            pivot, into one 3x3 matrix; return it, its inverse, determinant and decomposition (rotation, scale,
            shear, reflection), and map points forward and back. Operations apply in the order listed. Positive
            rotation turns clockwise on screen because y points down.
  fit       place a source raster in a target frame: fit (pad), fill (crop), stretch, width, height or integer
            (the largest whole-number scale, for pixel grids). A focal point keeps the subject in the crop. Reports
            scale, crop window and padding in pixel-edge coordinates; with --input and --out it performs the
            crop and resize as one resample.
  warp      apply an affine or projective matrix by inverse sampling (each output pixel reads the source at
            H^-1 of its centre), or first estimate the matrix from point pairs (similarity, affine, homography)
            with per-point residuals. Reports local scale, area outside the source and points beyond the
            horizon, and supersamples where the warp shrinks the picture. Mattes, depth or ID passes given with
            --aux are warped by the same matrix.
  pin       corner-pin a layer: its corners go to four points in a plate, or follow a track file
            (assets/tracking-and-matte-handoff.schema.json) frame by frame, with per-frame holdout mattes keeping
            foreground occluders in front. Writes the warped layer, or the composite over each plate.
  displace  move pixels along a field: an image (two offset channels, or a luminance gradient), a procedural
            field (noise, waves, ripple, heat) with amplitude in pixels and motion per frame, or a coarse mesh
            of sample positions. A protect matte holds landmarks still, a falloff matte and a frame envelope
            limit where and when it acts. Reports peak displacement and folding.
  lens      Brown-Conrady distortion (radial k1 k2 k3, tangential p1 p2, principal point, focal in pixels):
            undistort a plate, redistort a render or comp to match it with the same parameters, and estimate k1
            (and k2, p1, p2) from points that should lie on straight lines (plumb-line).
  orient    apply a stored EXIF orientation to the pixels and reset the tag to 1, then keep or strip metadata by
            policy, so pixels and tags never disagree and nothing private ships by accident.

Usage:
  geometry_transform.py matrix spec.json [--output r.json]
      spec: {"operations": [{"type": "rotate", "degrees": 15, "about": [960, 540]}, ...], "points": [[x, y]]}
  geometry_transform.py fit --source 1920x1080 --target 1080x1350 --mode fill [--focal 1210,430]
      [--input in.png --out out.png --filter lanczos]
  geometry_transform.py warp --input in.png --out out.png (--matrix m.json | --values a,b,c,d,e,f[,g,h,i] |
      --pairs pairs.json --model similarity|affine|homography) [--size WxH] [--filter bilinear]
      [--boundary transparent] [--supersample auto|1..4] [--aux matte.png=matte_warped.png]
  geometry_transform.py pin --layer logo.png --corners "x,y;x,y;x,y;x,y" (--plate p.png --out comp.png |
      --track track.json --out-dir dir/ [--plates dir/] [--holdout-dir dir/]) [--layer-only]
  geometry_transform.py displace --input in.png --out out.png (--field f.png --field-mode xy|gradient |
      --procedural noise|waves|ripple|heat | --mesh mesh.json) [--amplitude 6] [--scale 40]
      [--frames 24 --out-dir dir/ --speed 1.5] [--protect m.png] [--falloff m.png] [--envelope "0:0,6:1"]
  geometry_transform.py lens undistort|redistort --input in.png --out out.png (--k1 -0.1 [--k2 ...] | --params lens.json)
      [--size WxH | --overscan 1.1] [--original-size WxH] [--params-out lens.json]
  geometry_transform.py lens estimate --lines lines.json --params-out lens.json [--fit-k2] [--tangential]
  geometry_transform.py orient --input photo.jpg --out upright.jpg [--policy keep|strip-location|profile-only|strip-all]
  geometry_transform.py --self-test
Code values are read as sRGB unless --encoding linear (or .npy/.hdr). Every write refuses to replace an existing
file without --force and never writes over an input. Requires numpy, Pillow and scipy.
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

import _comp_core as cc  # noqa: E402
from _comp_io import (emit_json, finding, finite, list_frames, load_json, overall, parse_floats,  # noqa: E402
                      read_image, read_text_any, write_bytes, write_image, write_text)

TOOL = "geometry_transform"
ORDERS = {"nearest": 0, "bilinear": 1, "cubic": 3}


# ---------------------------------------------------------------- loading and saving
def encoding_for(path, requested):
    if requested != "auto":
        return requested
    return "linear" if Path(path).suffix.lower() in (".npy", ".hdr") else "srgb"


def load_assoc(path, encoding="auto", space="linear"):
    """(working array HxWx4 associated colour + alpha, had_alpha, info). Working colour is linear light unless
    space is 'encoded', in which case the stored code values are used as they are."""
    array, info = read_image(path)
    colour, alpha = cc.split_alpha(array)
    if colour.shape[-1] == 1:
        colour = np.repeat(colour, 3, -1)
    had_alpha = alpha is not None
    if alpha is None:
        alpha = np.ones(colour.shape[:2])
    enc = encoding_for(path, encoding)
    work = cc.to_linear(colour, enc) if space == "linear" else colour
    return np.concatenate([work * alpha[..., None], alpha[..., None]], -1), had_alpha, dict(info, path=str(path), encoding=enc)


def save_assoc(path, assoc, info, keep_alpha, space, bits, force, sources):
    alpha = np.clip(assoc[..., 3], 0, 1)
    colour = cc.unpremultiply(assoc[..., :3], alpha)
    coded = cc.from_linear(colour, info["encoding"]) if space == "linear" else colour
    array = cc.join_alpha(coded, alpha) if keep_alpha else coded
    write_image(path, array, bits=bits, force=force, sources=sources)
    return str(path)


def parse_size(text, name="size"):
    match = re.fullmatch(r"\s*(\d+)\s*[x,]\s*(\d+)\s*", str(text))
    if not match or int(match.group(1)) < 1 or int(match.group(2)) < 1:
        raise ValueError(f"{name} must be WIDTHxHEIGHT with positive integers, got {text!r}")
    return int(match.group(1)), int(match.group(2))


def parse_points(text, name, count=None):
    points = []
    for part in [p for p in str(text).split(";") if p.strip()]:
        points.append(parse_floats(part, name, 2))
    if count is not None and len(points) != count:
        raise ValueError(f"{name} needs {count} points as 'x,y;x,y;...', got {len(points)}")
    return np.asarray(points, dtype=np.float64)


# ---------------------------------------------------------------- matrix
def op_matrix(op, index):
    kind = op.get("type")
    label = f"operations[{index}]"
    if kind == "translate":
        m = np.array([[1, 0, finite(op.get("x", 0), label + ".x")], [0, 1, finite(op.get("y", 0), label + ".y")], [0, 0, 1.0]])
    elif kind == "scale":
        sx = finite(op.get("x", 1), label + ".x")
        sy = finite(op.get("y", op.get("x", 1)), label + ".y")
        m = np.diag([sx, sy, 1.0])
    elif kind == "rotate":
        a = math.radians(finite(op.get("degrees"), label + ".degrees"))
        m = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1.0]])
    elif kind == "shear":
        kx = math.tan(math.radians(finite(op.get("x_degrees", 0), label + ".x_degrees")))
        ky = math.tan(math.radians(finite(op.get("y_degrees", 0), label + ".y_degrees")))
        m = np.array([[1, kx, 0], [ky, 1, 0], [0, 0, 1.0]])
    elif kind == "flip":
        axis = op.get("axis")
        if axis not in ("x", "y"):
            raise ValueError(f"{label}.axis must be x (mirror left-right) or y (mirror top-bottom)")
        m = np.diag([-1.0, 1.0, 1.0]) if axis == "x" else np.diag([1.0, -1.0, 1.0])
    elif kind == "matrix":
        values = np.asarray(op.get("m"), dtype=np.float64)
        if values.shape == (2, 3):
            values = np.vstack([values, [0, 0, 1.0]])
        if values.shape != (3, 3) or not np.all(np.isfinite(values)):
            raise ValueError(f"{label}.m must be a finite 2x3 or 3x3 array")
        m = values
    else:
        raise ValueError(f"{label}: unsupported type {kind!r}; use translate, scale, rotate, shear, flip or matrix")
    if "about" in op:
        px, py = [finite(v, label + ".about") for v in op["about"]]
        m = np.array([[1, 0, px], [0, 1, py], [0, 0, 1.0]]) @ m @ np.array([[1, 0, -px], [0, 1, -py], [0, 0, 1.0]])
    return m


def compose(operations):
    m = np.eye(3)
    for i, op in enumerate(operations):
        m = op_matrix(op, i) @ m          # each later operation acts on the result of the earlier ones
    return m


def decompose(m):
    """Affine part as rotation x (scale and shear): A = R(theta) [[sx, k], [0, sy]], sy negative when reflected."""
    a = m[:2, :2]
    det = float(np.linalg.det(a))
    sx = math.hypot(a[0, 0], a[1, 0])
    if sx < 1e-15:
        return {"degenerate": True}
    theta = math.atan2(a[1, 0], a[0, 0])
    r = np.array([[math.cos(theta), -math.sin(theta)], [math.sin(theta), math.cos(theta)]])
    u = r.T @ a
    return {"rotation_degrees": round(math.degrees(theta), 10), "scale_x": round(float(u[0, 0]), 12),
            "scale_y": round(float(u[1, 1]), 12), "shear_xy": round(float(u[0, 1] / u[1, 1]) if abs(u[1, 1]) > 1e-15 else math.inf, 12),
            "translation": [round(float(m[0, 2]), 12), round(float(m[1, 2]), 12)], "reflection": det < 0}


def cmd_matrix(spec):
    ops = spec.get("operations")
    if not isinstance(ops, list):
        raise ValueError("spec.operations must be a list")
    m = compose(ops)
    if spec.get("invert"):
        m = np.linalg.inv(m)
    projective = not np.allclose(m[2], [0, 0, 1])
    det = float(np.linalg.det(m))
    findings = []
    report = {"tool": TOOL, "operation": "matrix", "order": "operations apply in the order listed",
              "convention": "pixel centres at integers, x right, y down; positive rotation is clockwise on screen",
              "matrix": m.tolist(), "projective": projective, "determinant": det}
    if abs(det) < 1e-12:
        findings.append(finding("FAIL", "singular", "the matrix collapses the plane to a line or point; it has no inverse"))
    else:
        inv = np.linalg.inv(m)
        report["inverse"] = inv.tolist()
        report["inverse_check_max_error"] = float(np.abs(inv @ m - np.eye(3)).max())
    if not projective:
        report["decomposition"] = decompose(m)
        if det < 0:
            findings.append(finding("WARN", "reflection", "the matrix mirrors the picture; text and logos read backwards"))
    points = spec.get("points") or []
    if points:
        pts = np.asarray([[finite(v, "points") for v in p[:2]] for p in points])
        report["transformed_points"] = cc.apply_h(m, pts).tolist()
        if "inverse" in report:
            report["points_mapped_back"] = cc.apply_h(np.asarray(report["inverse"]), cc.apply_h(m, pts)).tolist()
    back = spec.get("points_back") or []
    if back and "inverse" in report:
        report["inverse_points"] = cc.apply_h(np.asarray(report["inverse"]),
                                              np.asarray([[finite(v, "points_back") for v in p[:2]] for p in back])).tolist()
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- fit
def fit_plan(source, target, mode, focal=None, focal_target=(0.5, 0.5), allow_upscale=True):
    """Geometry of placing a source (w, h) in a target (w, h). Coordinates are pixel edges: pixel n spans n..n+1."""
    sw, sh = source
    tw, th = target
    if mode == "fit":
        sx = sy = min(tw / sw, th / sh)
    elif mode == "fill":
        sx = sy = max(tw / sw, th / sh)
    elif mode == "stretch":
        sx, sy = tw / sw, th / sh
    elif mode == "width":
        sx = sy = tw / sw
    elif mode == "height":
        sx = sy = th / sh
    elif mode == "integer":
        k = min(tw / sw, th / sh)
        sx = sy = float(math.floor(k)) if k >= 1 else 1.0 / math.ceil(1.0 / k)
    elif mode == "none":
        sx = sy = 1.0
    else:
        raise ValueError("mode must be fit, fill, stretch, width, height, integer or none")
    if not allow_upscale and mode != "integer":
        sx, sy = (min(sx, 1.0), min(sy, 1.0)) if mode == "stretch" else (min(sx, 1.0),) * 2
    fx, fy = focal if focal is not None else (sw / 2.0, sh / 2.0)
    # Window of the source that lands in the target (may extend past the source where the target is padded).
    win_w, win_h = tw / sx, th / sy
    if win_w <= sw:
        x0 = min(max(fx - focal_target[0] * win_w, 0.0), sw - win_w)
    else:
        x0 = (sw - win_w) / 2.0
    if win_h <= sh:
        y0 = min(max(fy - focal_target[1] * win_h, 0.0), sh - win_h)
    else:
        y0 = (sh - win_h) / 2.0
    crop = [max(x0, 0.0), max(y0, 0.0), min(x0 + win_w, sw), min(y0 + win_h, sh)]
    placed = [(crop[0] - x0) * sx, (crop[1] - y0) * sy, (crop[2] - x0) * sx, (crop[3] - y0) * sy]
    focal_out = [(fx - x0) * sx, (fy - y0) * sy]
    return {"mode": mode, "source": [sw, sh], "target": [tw, th], "scale": [sx, sy],
            "window_in_source_edges": [x0, y0, x0 + win_w, y0 + win_h],
            "crop_in_source_edges": crop,
            "cropped_px": {"left": crop[0], "top": crop[1], "right": sw - crop[2], "bottom": sh - crop[3]},
            "placed_in_target_edges": placed,
            "pad_px": {"left": placed[0], "top": placed[1], "right": tw - placed[2], "bottom": th - placed[3]},
            "focal_in_source": [fx, fy], "focal_in_target": focal_out,
            "focal_inside_target": bool(0 <= focal_out[0] <= tw and 0 <= focal_out[1] <= th)}


def resize_box(array, size, filter_name, box):
    """Resample every channel to (w, h) from the source window box = (x0, y0, x1, y1) in pixel edges, through
    Pillow's float path (its filters widen when shrinking, so downscaling is antialiased)."""
    from PIL import Image
    planes = array[..., None] if array.ndim == 2 else array
    out = [np.asarray(Image.fromarray(planes[..., c].astype(np.float32)).resize(tuple(size), cc.PIL_FILTERS[filter_name],
                                                                                box=tuple(float(b) for b in box)),
                      dtype=np.float64) for c in range(planes.shape[-1])]
    return np.stack(out, -1)


def cmd_fit(args):
    findings = []
    info = None
    if args.input:
        assoc, had_alpha, info = load_assoc(args.input, args.encoding, args.space)
        source = (assoc.shape[1], assoc.shape[0])
        if args.source and parse_size(args.source) != source:
            raise ValueError(f"--source {args.source} does not match the input's {source[0]}x{source[1]}")
    elif args.source:
        source = parse_size(args.source, "source")
    else:
        raise ValueError("give --source WxH or --input")
    target = parse_size(args.target, "target")
    focal = parse_floats(args.focal, "focal", 2) if args.focal else None
    focal_target = parse_floats(args.focal_target, "focal-target", 2)
    plan = fit_plan(source, target, args.mode, focal, focal_target, not args.no_upscale)
    if focal is not None and not (0 <= focal[0] <= source[0] and 0 <= focal[1] <= source[1]):
        findings.append(finding("WARN", "focal-outside-source", "the focal point lies outside the source picture"))
    if args.mode == "fill" and not plan["focal_inside_target"]:
        findings.append(finding("WARN", "focal-cropped", "the focal point falls outside the crop; the subject is cut"))
    if max(plan["scale"]) > 1 and args.mode != "integer":
        findings.append(finding("WARN", "upscaled", "the source is enlarged; no detail is added. Check edges and text at "
                                "delivery size, or pass --no-upscale", scale=plan["scale"]))
    filt = args.filter if args.filter != "auto" else ("nearest" if args.mode == "integer" else "lanczos")
    if args.mode == "integer" and plan["scale"][0] >= 1 and filt not in ("nearest", "box"):
        findings.append(finding("WARN", "smoothed-pixel-grid", "an integer scale of a pixel grid normally uses nearest; "
                                "the chosen filter blurs the cells"))
    report = {"tool": TOOL, "operation": "fit", "plan": plan}
    if args.input and args.out:
        tw, th = target
        crop, placed = plan["crop_in_source_edges"], plan["placed_in_target_edges"]
        pw = max(1, int(round(placed[2] - placed[0])))
        ph = max(1, int(round(placed[3] - placed[1])))
        ox, oy = int(round(placed[0])), int(round(placed[1]))
        part = resize_box(assoc, (pw, ph), filt, crop)
        canvas = np.zeros((th, tw, 4))
        y0, x0 = max(oy, 0), max(ox, 0)
        y1, x1 = min(oy + ph, th), min(ox + pw, tw)
        canvas[y0:y1, x0:x1] = part[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        padded = pw < tw or ph < th or ox > 0 or oy > 0
        keep_alpha = had_alpha or padded
        if padded and not had_alpha:
            findings.append(finding("PASS", "padding-transparent", "padding is transparent; composite over the intended "
                                    "background or matte colour before delivery"))
        report["output"] = save_assoc(args.out, canvas, info, keep_alpha, args.space, args.bits, args.force, [args.input])
        report["filter"] = filt
        report["placed_size_px"] = [pw, ph]
        report["placed_offset_px"] = [ox, oy]
        report["note"] = "one resample from the source window, in associated " + args.space + " values"
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- estimating plane maps
similarity_lsq = cc.similarity_lsq
estimate_map = cc.estimate_plane_map


def residual_table(h, src, dst):
    err = np.hypot(*(cc.apply_h(h, src) - np.asarray(dst)).T)
    median = float(np.median(err))
    flagged = [int(i) for i in np.nonzero(err > max(3 * median, 0.5))[0]] if len(err) > 4 else []
    return {"per_point_px": [round(float(e), 4) for e in err], "rms_px": round(float(np.sqrt(np.mean(err ** 2))), 5),
            "max_px": round(float(err.max()), 5), "median_px": round(median, 5), "suspect_points": flagged}


# ---------------------------------------------------------------- inverse sampling with supersampling
def sample_assoc(image, sx, sy, order, boundary):
    """Sample associated colour + alpha. With a transparent boundary, outside reads as empty."""
    out = cc.sample(image, sx, sy, order=order, boundary=boundary, fill=0.0)
    if order > 1:
        out[..., 3] = np.clip(out[..., 3], 0, 1)
    return out


def render_inverse(image, inverse_fn, out_size, order, boundary, supersample):
    """out(x) = mean over an s x s grid of sub-positions of image(inverse_fn(sub-position)). inverse_fn returns
    (sx, sy, valid or None); invalid samples count as empty."""
    w, h = out_size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    s = int(supersample)
    offsets = [(i + 0.5) / s - 0.5 for i in range(s)]
    acc = np.zeros((h, w, image.shape[-1]))
    for oy in offsets:
        for ox in offsets:
            sx, sy, valid = inverse_fn(xx + ox, yy + oy)
            v = sample_assoc(image, sx, sy, order, boundary)
            if valid is not None:
                v = v * valid[..., None]
            acc += v
    return acc / (s * s)


def homography_inverse_fn(h):
    h = np.asarray(h, dtype=np.float64)
    inv = np.linalg.inv(h)

    def fn(x, y):
        den = inv[2, 0] * x + inv[2, 1] * y + inv[2, 2]
        valid = (den > 1e-12).astype(np.float64)
        safe = np.where(np.abs(den) > 1e-12, den, 1e-12)
        return (inv[0, 0] * x + inv[0, 1] * y + inv[0, 2]) / safe, (inv[1, 0] * x + inv[1, 1] * y + inv[1, 2]) / safe, valid
    return fn


def normalise_h(h):
    """Scale H so points of the source plane map with a positive homogeneous coordinate."""
    h = np.asarray(h, dtype=np.float64)
    return h / h[2, 2] if abs(h[2, 2]) > 1e-12 else h


def local_scale_stats(h, src_size, out_size, step=8):
    """Linear scale (output pixels per source pixel) of a plane map, over output pixels that read the source."""
    h = normalise_h(h)
    inv = np.linalg.inv(h)
    w, hh = out_size
    yy, xx = np.mgrid[0:hh:step, 0:w:step].astype(np.float64)
    den = inv[2, 0] * xx + inv[2, 1] * yy + inv[2, 2]
    ahead = den > 1e-12
    sx = (inv[0, 0] * xx + inv[0, 1] * yy + inv[0, 2]) / np.where(ahead, den, 1)
    sy = (inv[1, 0] * xx + inv[1, 1] * yy + inv[1, 2]) / np.where(ahead, den, 1)
    inside = ahead & (sx >= -0.5) & (sx <= src_size[0] - 0.5) & (sy >= -0.5) & (sy <= src_size[1] - 0.5)
    if not inside.any():
        return None, None, 0.0, float(np.mean(~ahead))
    wq = h[2, 0] * sx + h[2, 1] * sy + h[2, 2]
    scale = np.sqrt(np.abs(np.linalg.det(h)) / np.abs(wq[inside]) ** 3)
    return float(scale.min()), float(scale.max()), float(np.mean(inside)), float(np.mean(~ahead))


def auto_supersample(min_scale, requested):
    if requested != "auto":
        value = int(requested)
        if not 1 <= value <= 8:
            raise ValueError("--supersample must be auto or 1..8")
        return value
    if min_scale is None or min_scale >= 0.75:
        return 1
    return int(min(4, math.ceil(1.0 / min_scale)))


def load_matrix(args):
    if args.matrix:
        data = json.loads(read_text_any(args.matrix))
        m = np.asarray(data.get("matrix", data) if isinstance(data, dict) else data, dtype=np.float64)
    elif args.values:
        v = parse_floats(args.values, "values")
        if len(v) == 6:
            m = np.array([v[0:3], v[3:6], [0, 0, 1.0]])
        elif len(v) == 9:
            m = np.array([v[0:3], v[3:6], v[6:9]])
        else:
            raise ValueError("--values takes 6 (affine) or 9 (projective) numbers, row by row")
    else:
        return None
    if m.shape == (2, 3):
        m = np.vstack([m, [0, 0, 1.0]])
    if m.shape != (3, 3) or not np.all(np.isfinite(m)):
        raise ValueError("the matrix must be finite 2x3 or 3x3")
    if abs(np.linalg.det(m)) < 1e-12:
        raise ValueError("the matrix is singular; it has no inverse to sample with")
    return m


def cmd_warp(args):
    assoc, had_alpha, info = load_assoc(args.input, args.encoding, args.space)
    src_size = (assoc.shape[1], assoc.shape[0])
    out_size = parse_size(args.size) if args.size else src_size
    findings = []
    report = {"tool": TOOL, "operation": "warp", "input": info}
    m = load_matrix(args)
    if m is None:
        if not args.pairs:
            raise ValueError("give --matrix, --values or --pairs")
        pairs = load_json(args.pairs)
        src, dst = np.asarray(pairs.get("src"), dtype=np.float64), np.asarray(pairs.get("dst"), dtype=np.float64)
        if src.ndim != 2 or src.shape != dst.shape or src.shape[1] != 2:
            raise ValueError("pairs.json needs src and dst as equal-length lists of [x, y]")
        m = estimate_map(src, dst, args.model)
        report["estimated"] = {"model": args.model, "pairs": int(len(src)), "residuals": residual_table(m, src, dst)}
        res = report["estimated"]["residuals"]
        if res["suspect_points"]:
            findings.append(finding("WARN", "suspect-pairs", "some pairs sit far off the fitted map: mismatched points, "
                                    "or a scene the model cannot describe (parallax, bending); check them or use "
                                    "registration_flow.py register for a robust fit", points=res["suspect_points"]))
        if args.model == "homography" and len(src) == 4:
            findings.append(finding("PASS", "exact-fit", "four pairs determine a homography exactly; residuals are zero "
                                    "by construction and say nothing about accuracy"))
    m = normalise_h(m)
    lo, hi, inside, behind = local_scale_stats(m, src_size, out_size)
    s = auto_supersample(lo, args.supersample)
    order = ORDERS[args.filter]
    fn = homography_inverse_fn(m)
    out = render_inverse(assoc, fn, out_size, order, args.boundary, s)
    keep_alpha = had_alpha or args.boundary == "transparent"
    report["output"] = save_assoc(args.out, out, info, keep_alpha, args.space, args.bits, args.force,
                                  [args.input] + [a.split("=", 1)[0] for a in args.aux])
    aux_out = []
    for item in args.aux:
        a_in, sep, a_out = item.partition("=")
        if not sep:
            raise ValueError("--aux takes IN=OUT")
        arr, _ = read_image(a_in)
        if arr.shape[:2] != assoc.shape[:2]:
            raise ValueError(f"--aux {a_in} must match the input size")
        # IDs are categories: nearest, one sample per pixel, never averaged. Mattes and depth may be filtered.
        aux = render_inverse(arr, fn, out_size, ORDERS[args.aux_filter], args.boundary,
                             1 if args.aux_filter == "nearest" else s)
        write_image(a_out, aux if Path(a_out).suffix.lower() == ".npy" else np.clip(aux, 0, 1),
                    bits=16 if Path(a_out).suffix.lower() == ".png" else 8, force=args.force, sources=[a_in, args.input])
        aux_out.append({"input": a_in, "output": a_out, "filter": args.aux_filter})
    report.update({"matrix": m.tolist(), "inverse": np.linalg.inv(m).tolist(), "projective": not np.allclose(m[2], [0, 0, 1]),
                   "output_size": list(out_size), "filter": args.filter, "boundary": args.boundary, "supersample": s,
                   "local_scale_min": None if lo is None else round(lo, 5), "local_scale_max": None if hi is None else round(hi, 5),
                   "output_reading_source": round(inside, 5), "output_beyond_horizon": round(behind, 5), "aux": aux_out})
    if lo is None:
        findings.append(finding("FAIL", "no-overlap", "no output pixel reads the source: the matrix moves the picture out of frame"))
    elif lo < 0.5 and s == 1:
        findings.append(finding("WARN", "aliasing", "the warp shrinks parts of the picture more than 2x without supersampling; "
                                "fine detail will alias. Use --supersample auto", local_scale_min=round(lo, 4)))
    if hi is not None and hi > 1.5:
        findings.append(finding("PASS", "enlarged", "parts of the picture are enlarged; no detail is created there",
                                local_scale_max=round(hi, 4)))
    if behind > 0:
        findings.append(finding("WARN", "beyond-horizon", "part of the output lies beyond the plane's horizon and is left "
                                "empty; the homography is extreme for this frame", fraction=round(behind, 5)))
    if args.filter == "cubic":
        findings.append(finding("PASS", "cubic-overshoot", "the cubic spline can overshoot at hard edges; colour is not "
                                "clipped, alpha is"))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- pin
def corners_of(w, h):
    return np.array([[-0.5, -0.5], [w - 0.5, -0.5], [w - 0.5, h - 0.5], [-0.5, h - 0.5]])


def quad_area(q):
    x, y = q[:, 0], q[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def convex_quad(q):
    signs = []
    for i in range(4):
        a, b, c = q[i], q[(i + 1) % 4], q[(i + 2) % 4]
        signs.append(np.sign((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])))
    return all(s == signs[0] and s != 0 for s in signs)


def pin_frame(layer, h_layer, out_size, order, supersample, plate=None, holdout=None):
    lo, _, _, _ = local_scale_stats(h_layer, (layer.shape[1], layer.shape[0]), out_size)
    s = auto_supersample(lo, supersample)
    warped = render_inverse(layer, homography_inverse_fn(h_layer), out_size, order, "transparent", s)
    if holdout is not None:
        warped = warped * (1 - np.clip(holdout, 0, 1))[..., None]
    if plate is None:
        return warped, s
    comp = warped[..., :3] + plate[..., :3] * (1 - warped[..., 3:4])
    alpha = warped[..., 3] + plate[..., 3] * (1 - warped[..., 3])
    return np.concatenate([comp, alpha[..., None]], -1), s


def cmd_pin(args):
    from _schema_check import require_valid
    layer, _, linfo = load_assoc(args.layer, args.encoding, "linear")
    lw, lh = layer.shape[1], layer.shape[0]
    corners = parse_points(args.corners, "corners", 4)
    h_quad = normalise_h(cc.homography_dlt(corners_of(lw, lh), corners))
    findings = []
    if not convex_quad(corners):
        findings.append(finding("FAIL", "twisted-corners", "the four corners do not form a convex quad in order "
                                "(top-left, top-right, bottom-right, bottom-left); the layer would fold"))
    order = ORDERS[args.filter]
    frames_report = []
    if args.track:
        track = load_json(args.track)
        require_valid(track, "tracking-and-matte-handoff.schema.json")
        base = Path(args.track).resolve().parent
        out_size = tuple(track["image_size"])
        if not args.out_dir:
            raise ValueError("--track needs --out-dir")
        plate_paths = list_frames(args.plates, args.pattern) if args.plates else None
        hold_paths = list_frames(args.holdout_dir, args.pattern) if args.holdout_dir else None
        last_good = None
        for i, fr in enumerate(track["frames"]):
            status = fr.get("status", "tracked")
            m = np.asarray(fr["matrix"], dtype=np.float64)
            if status == "lost":
                if last_good is None:
                    findings.append(finding("WARN", "lost-before-first-lock", "the track is lost before any good frame; "
                                            "the layer is left out of this frame", frame=fr["frame"]))
                    m = None
                else:
                    m = last_good
                    findings.append(finding("WARN", "lost-frame-held", "track lost: the last good placement is held, which "
                                            "will slide against the plate; fix the track here", frame=fr["frame"]))
            else:
                last_good = m
            plate = None
            if not args.layer_only:
                p = plate_paths[i] if plate_paths else (base / fr["path"] if fr.get("path") else None)
                if p is None:
                    raise ValueError("compositing needs --plates or a path in each track frame (or pass --layer-only)")
                plate, _, _ = load_assoc(p, args.encoding, "linear")
                if (plate.shape[1], plate.shape[0]) != out_size:
                    raise ValueError(f"plate {p} is not the track's image size {out_size}")
            hold = None
            hp = hold_paths[i] if hold_paths else (base / fr["holdout"] if fr.get("holdout") else None)
            if hp is not None:
                arr, _ = read_image(hp)
                hold = cc.mask_from(arr, "auto")
            target = Path(args.out_dir) / f"{args.prefix}{int(fr['frame']):04d}.png"
            if m is None:
                result = plate if plate is not None else np.zeros((out_size[1], out_size[0], 4))
                s = 0
                quad = None
            else:
                h_frame = normalise_h(m @ h_quad)
                result, s = pin_frame(layer, h_frame, out_size, order, args.supersample, plate, hold)
                quad = cc.apply_h(m, corners)
            save_assoc(target, result, linfo, True, "linear", args.bits, args.force, [args.layer, args.track])
            row = {"frame": fr["frame"], "status": status, "output": str(target), "supersample": s}
            if quad is not None:
                row["corners"] = np.round(quad, 3).tolist()
                row["area_px"] = round(abs(quad_area(quad)), 1)
                row["corner_outside_frame"] = bool(np.any((quad < -0.5) | (quad > np.asarray(out_size) - 0.5)))
            frames_report.append(row)
        areas = [r["area_px"] for r in frames_report if "area_px" in r]
        if areas and max(areas) > 1.6 * min(areas):
            findings.append(finding("PASS", "scale-change", "the pinned layer changes area by more than 1.6x across the "
                                    "shot; check its resolution holds at the largest size", min_area=min(areas), max_area=max(areas)))
        report = {"tool": TOOL, "operation": "pin", "layer": linfo, "track": str(args.track), "model": track["model"],
                  "frames": frames_report}
    else:
        if not args.out:
            raise ValueError("give --out (single plate) or --track with --out-dir")
        plate = None
        if args.plate and not args.layer_only:
            plate, _, pinfo = load_assoc(args.plate, args.encoding, "linear")
            out_size = (plate.shape[1], plate.shape[0])
        elif args.size:
            out_size = parse_size(args.size)
        elif args.plate:
            arr, _ = read_image(args.plate)
            out_size = (arr.shape[1], arr.shape[0])
        else:
            raise ValueError("give --plate, or --size with --layer-only")
        hold = None
        if args.holdout:
            arr, _ = read_image(args.holdout)
            hold = cc.mask_from(arr, "auto")
        result, s = pin_frame(layer, h_quad, out_size, order, args.supersample, plate, hold)
        save_assoc(args.out, result, linfo, True, "linear", args.bits, args.force, [args.layer, args.plate, args.holdout])
        report = {"tool": TOOL, "operation": "pin", "layer": linfo, "output": str(args.out), "supersample": s,
                  "corners": corners.tolist(), "area_px": round(abs(quad_area(corners)), 1)}
    report["matrix_layer_to_reference"] = h_quad.tolist()
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- displacement fields
def value_noise(shape, scale, seed, offset=(0.0, 0.0), channels=2):
    """Smooth noise with features about `scale` pixels across: Gaussian-filtered white noise on a grid twice the
    frame, sampled with an offset so it can drift between frames. Normalised to unit standard deviation."""
    h, w = shape
    rng = np.random.default_rng(seed)
    pad = int(3 * scale) + 4
    big = rng.standard_normal((h + 2 * pad, w + 2 * pad, channels))
    from scipy.ndimage import gaussian_filter
    big = gaussian_filter(big, (scale / 2.5, scale / 2.5, 0), mode="wrap")
    big /= max(float(big.std()), 1e-12)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    return cc.sample(big, xx + pad + offset[0], yy + pad + offset[1], order=1, boundary="wrap")


def procedural_field(kind, shape, amplitude, scale, frame, speed, seed, centre, angle):
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    if kind == "noise":
        f = value_noise(shape, scale, seed, (frame * speed, frame * speed * 0.37))
    elif kind == "heat":
        f = value_noise(shape, scale, seed, (0.0, frame * speed))     # drifts upward through the frame
        f[..., 0] *= 0.35                                             # heat haze wobbles mostly vertically
    elif kind == "waves":
        a = math.radians(angle)
        phase = 2 * math.pi * ((xx * math.cos(a) + yy * math.sin(a)) / scale) - frame * speed
        across = np.sin(phase)
        f = np.stack([-math.sin(a) * across, math.cos(a) * across], -1)
    elif kind == "ripple":
        cx, cy = centre
        r = np.hypot(xx - cx, yy - cy)
        wave = np.sin(2 * math.pi * r / scale - frame * speed) * np.exp(-r / (4 * scale))
        ux, uy = (xx - cx) / np.maximum(r, 1e-9), (yy - cy) / np.maximum(r, 1e-9)
        f = np.stack([ux * wave, uy * wave], -1)
    else:
        raise ValueError("procedural field must be noise, waves, ripple or heat")
    return f * amplitude


def field_from_image(path, mode, amplitude, blur, shape):
    arr, info = read_image(path)
    if arr.shape[:2] != shape:
        raise ValueError("--field must match the input size")
    if mode == "xy":
        if info["format"] == "npy":
            if arr.shape[-1] < 2:
                raise ValueError("an .npy field needs two channels (x offset, y offset) in pixels")
            return arr[..., :2] * amplitude               # .npy offsets are already in pixels
        colour, _ = cc.split_alpha(arr)
        if colour.shape[-1] < 3:
            raise ValueError("--field-mode xy needs an RGB picture (red = x, green = y) or a two-channel .npy")
        return (colour[..., :2] - 0.5) * 2.0 * amplitude  # code values: 0.5 is still, 0 and 1 are -/+ amplitude
    if mode == "gradient":
        plane = cc.gaussian(cc.to_grey(arr), blur)
        gy, gx = np.gradient(plane)
        peak = max(float(np.hypot(gx, gy).max()), 1e-12)
        return np.stack([gx, gy], -1) / peak * amplitude
    raise ValueError("--field-mode must be xy or gradient")


def field_from_mesh(path, shape):
    """Mesh: {"cols": C, "rows": R, "points": [[x, y] * R*C]} row-major, the source position each node of a regular
    output grid (spanning pixel centres 0..W-1, 0..H-1) samples. Offsets between nodes are cubic-interpolated."""
    data = load_json(path)
    cols, rows = int(data.get("cols", 0)), int(data.get("rows", 0))
    pts = np.asarray(data.get("points"), dtype=np.float64)
    if cols < 2 or rows < 2 or pts.shape != (rows * cols, 2):
        raise ValueError("mesh needs cols >= 2, rows >= 2 and rows*cols points")
    h, w = shape
    gx = np.linspace(0, w - 1, cols)
    gy = np.linspace(0, h - 1, rows)
    node = np.stack(np.meshgrid(gx, gy), -1)
    offsets = pts.reshape(rows, cols, 2) - node
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    u = xx / max(w - 1, 1) * (cols - 1)
    v = yy / max(h - 1, 1) * (rows - 1)
    order = 3 if min(rows, cols) >= 4 else 1
    return np.stack([cc.sample(offsets[..., c], u, v, order=order, boundary="edge") for c in range(2)], -1)


def parse_envelope(text):
    keys = []
    for part in [p for p in str(text).split(",") if p.strip()]:
        f, _, g = part.partition(":")
        keys.append((float(f), float(g)))
    keys.sort()
    if not keys:
        raise ValueError("--envelope needs frame:gain keys")
    return keys


def envelope_gain(keys, frame):
    fs, gs = [k[0] for k in keys], [k[1] for k in keys]
    return float(np.interp(frame, fs, gs))


def fold_stats(d):
    dyx, dxx = np.gradient(d[..., 0])
    dyy, dxy = np.gradient(d[..., 1])
    det = (1 + dxx) * (1 + dyy) - dyx * dxy
    return det


def cmd_displace(args):
    assoc, had_alpha, info = load_assoc(args.input, args.encoding, args.space)
    h, w = assoc.shape[:2]
    findings = []
    sources = [args.input, args.field, args.protect, args.falloff, args.mesh]
    weight = np.ones((h, w))
    if args.falloff:
        arr, _ = read_image(args.falloff)
        weight = weight * np.clip(cc.mask_from(arr, "auto"), 0, 1)
    if args.protect:
        arr, _ = read_image(args.protect)
        prot = np.clip(cc.mask_from(arr, "auto"), 0, 1)
        if args.protect_feather > 0:
            prot = np.clip(cc.gaussian(prot, args.protect_feather), 0, 1)
        weight = weight * (1 - prot)
    keys = parse_envelope(args.envelope) if args.envelope else None
    amplitude = finite(args.amplitude, "amplitude", 0)
    frames = int(args.frames) if args.frames else 1
    if frames > 1 and not args.out_dir:
        raise ValueError("--frames above 1 needs --out-dir")
    if frames == 1 and not args.out:
        raise ValueError("give --out (or --frames N --out-dir)")
    centre = parse_floats(args.centre, "centre", 2) if args.centre else ((w - 1) / 2, (h - 1) / 2)
    rows = []
    static = None
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    for f in range(frames):
        if args.procedural:
            d = procedural_field(args.procedural, (h, w), amplitude, finite(args.scale, "scale", 1), f,
                                 finite(args.speed, "speed"), int(args.seed), centre, finite(args.angle, "angle"))
        else:
            if static is None:
                if args.mesh:
                    static = field_from_mesh(args.mesh, (h, w))
                elif args.field:
                    static = field_from_image(args.field, args.field_mode, amplitude, args.field_blur, (h, w))
                else:
                    raise ValueError("give --field, --procedural or --mesh")
            d = static
        gain = envelope_gain(keys, f) if keys else 1.0
        d = d * (weight * gain)[..., None]
        det = fold_stats(d)
        magnification = 1.0 / np.sqrt(np.maximum(np.abs(det), 1e-12))
        lo = float(magnification.min())
        s = auto_supersample(lo, args.supersample)

        def fn(x, y, d=d):
            # Sub-positions share their pixel's displacement; the field is smooth at pixel scale.
            return x + d[..., 0], y + d[..., 1], None
        out = render_inverse(assoc, fn, (w, h), ORDERS[args.filter], args.boundary, s)
        keep_alpha = had_alpha or args.boundary == "transparent"
        target = args.out if frames == 1 else str(Path(args.out_dir) / f"{args.prefix}{f:04d}.png")
        save_assoc(target, out, info, keep_alpha, args.space, args.bits, args.force, sources)
        mag = np.hypot(d[..., 0], d[..., 1])
        rows.append({"frame": f, "output": target, "gain": round(gain, 4), "peak_px": round(float(mag.max()), 4),
                     "mean_px": round(float(mag.mean()), 4), "folded_fraction": round(float(np.mean(det <= 0)), 6),
                     "supersample": s})
    peak_fold = max(r["folded_fraction"] for r in rows)
    if peak_fold > 0:
        findings.append(finding("WARN", "folding", "the field folds the picture back over itself (neighbouring pixels "
                                "swap order) on some pixels; lower the amplitude or raise the feature scale",
                                folded_fraction=peak_fold))
    if args.protect:
        findings.append(finding("PASS", "landmarks-protected", "displacement is scaled down under the protect matte; "
                                "check the transition at its edge does not smear"))
    report = {"tool": TOOL, "operation": "displace", "input": info,
              "field": args.procedural or ("mesh" if args.mesh else f"image ({args.field_mode})"),
              "convention": "each output pixel samples the source at (x + dx, y + dy); content moves opposite to the offset",
              "amplitude_px": amplitude, "boundary": args.boundary, "filter": args.filter, "frames": rows,
              "findings": findings, "status": overall(findings)}
    return report


# ---------------------------------------------------------------- lens distortion
def lens_params(args, size):
    w, h = size
    if args.params:
        p = load_json(args.params)
    else:
        p = {}
    get = lambda key, default: p.get(key, default) if getattr(args, key, None) is None else getattr(args, key)  # noqa: E731
    out = {"k1": float(get("k1", 0.0)), "k2": float(get("k2", 0.0)), "k3": float(get("k3", 0.0)),
           "p1": float(get("p1", 0.0)), "p2": float(get("p2", 0.0))}
    half_diag = math.hypot(w, h) / 2.0
    out["fx"] = float(get("fx", half_diag))
    out["fy"] = float(get("fy", out["fx"]))
    out["cx"] = float(get("cx", (w - 1) / 2.0))
    out["cy"] = float(get("cy", (h - 1) / 2.0))
    out["image_size"] = list(p.get("image_size", [w, h]))
    for k, v in out.items():
        if k != "image_size" and not math.isfinite(v):
            raise ValueError(f"lens parameter {k} must be finite")
    return out


def distort_norm(x, y, p):
    r2 = x * x + y * y
    radial = 1 + p["k1"] * r2 + p["k2"] * r2 * r2 + p["k3"] * r2 ** 3
    xd = x * radial + 2 * p["p1"] * x * y + p["p2"] * (r2 + 2 * x * x)
    yd = y * radial + p["p1"] * (r2 + 2 * y * y) + 2 * p["p2"] * x * y
    return xd, yd


def undistort_norm(xd, yd, p, iterations=40):
    """Invert the distortion by Newton's method on the 2x2 Jacobian, starting from the distorted point.
    Returns (x, y, converged)."""
    x, y = np.array(xd, dtype=np.float64), np.array(yd, dtype=np.float64)
    k1, k2, k3, p1, p2 = p["k1"], p["k2"], p["k3"], p["p1"], p["p2"]
    for _ in range(iterations):
        fx, fy = distort_norm(x, y, p)
        ex, ey = fx - xd, fy - yd
        r2 = x * x + y * y
        radial = 1 + k1 * r2 + k2 * r2 * r2 + k3 * r2 ** 3
        drad = 2 * k1 + 4 * k2 * r2 + 6 * k3 * r2 * r2          # d(radial)/d(r2) * 2
        jxx = radial + x * drad * x + 2 * p1 * y + p2 * 6 * x
        jxy = x * drad * y + 2 * p1 * x + p2 * 2 * y
        jyx = y * drad * x + p1 * 2 * x + 2 * p2 * y
        jyy = radial + y * drad * y + p1 * 6 * y + 2 * p2 * x
        det = jxx * jyy - jxy * jyx
        ok = np.abs(det) > 1e-12
        sdet = np.where(ok, det, 1.0)
        dx = (jyy * ex - jxy * ey) / sdet
        dy = (-jyx * ex + jxx * ey) / sdet
        x = x - np.where(ok, dx, 0)
        y = y - np.where(ok, dy, 0)
        if float(np.max(np.abs(np.where(ok, np.hypot(dx, dy), 0)))) < 1e-12:
            break
    fx, fy = distort_norm(x, y, p)
    err = np.hypot(fx - xd, fy - yd)
    # A Jacobian that turns negative means the polynomial has folded: beyond that radius there is no valid inverse.
    r2 = x * x + y * y
    radial = 1 + k1 * r2 + k2 * r2 * r2 + k3 * r2 ** 3
    monotone = (radial + r2 * (2 * k1 + 4 * k2 * r2 + 6 * k3 * r2 * r2)) > 0
    return x, y, (err < 1e-9) & monotone


def cmd_lens(args):
    if args.action == "estimate":
        return cmd_lens_estimate(args)
    assoc, had_alpha, info = load_assoc(args.input, args.encoding, args.space)
    in_size = (assoc.shape[1], assoc.shape[0])
    findings = []
    if args.action == "undistort":
        p = lens_params(args, in_size)
        if args.size:
            out_size = parse_size(args.size)
        else:
            ov = finite(args.overscan, "overscan", 0.25, 4)
            out_size = (int(round(in_size[0] * ov)), int(round(in_size[1] * ov)))
        # The undistorted canvas keeps the focal length; its principal point moves with the canvas growth.
        ocx = p["cx"] + (out_size[0] - in_size[0]) / 2.0
        ocy = p["cy"] + (out_size[1] - in_size[1]) / 2.0

        def fn(u, v):
            x, y = (u - ocx) / p["fx"], (v - ocy) / p["fy"]
            xd, yd = distort_norm(x, y, p)
            return xd * p["fx"] + p["cx"], yd * p["fy"] + p["cy"], None
        p_out = dict(p, image_size=list(in_size), undistorted_size=list(out_size))
    elif args.action == "redistort":
        if not (args.params or args.k1 is not None):
            raise ValueError("redistort needs the parameters that undistorted the plate (--params lens.json)")
        orig = parse_size(args.original_size) if args.original_size else None
        base = load_json(args.params) if args.params else {}
        if orig is None:
            orig = tuple(base.get("image_size", in_size))
        p = lens_params(args, orig)
        out_size = orig
        icx = p["cx"] + (in_size[0] - orig[0]) / 2.0
        icy = p["cy"] + (in_size[1] - orig[1]) / 2.0

        def fn(u, v):
            xd, yd = (u - p["cx"]) / p["fx"], (v - p["cy"]) / p["fy"]
            x, y, ok = undistort_norm(xd, yd, p)
            return x * p["fx"] + icx, y * p["fy"] + icy, ok.astype(np.float64)
        p_out = dict(p, image_size=list(orig), undistorted_size=list(in_size))
    else:
        raise ValueError("lens action must be undistort, redistort or estimate")
    # How far the frame corners move, and how much of the output reads outside the source.
    w, h = out_size
    yy, xx = np.mgrid[0:h:4, 0:w:4].astype(np.float64)
    sx, sy, valid = fn(xx, yy)
    outside = (sx < -0.5) | (sx > in_size[0] - 0.5) | (sy < -0.5) | (sy > in_size[1] - 0.5)
    if valid is not None:
        outside = outside | (valid < 0.5)
    corner_shift = float(np.max(np.hypot(sx - xx - (in_size[0] - w) / 2.0, sy - yy - (in_size[1] - h) / 2.0)))
    out = render_inverse(assoc, fn, out_size, ORDERS[args.filter], args.boundary, int(args.supersample))
    keep_alpha = had_alpha or args.boundary == "transparent"
    written = save_assoc(args.out, out, info, keep_alpha, args.space, args.bits, args.force, [args.input, args.params])
    # Round trip of a point grid through distortion and its inverse, in pixels.
    gy, gx = np.mgrid[0:orig_h(p_out):17, 0:orig_w(p_out):17].astype(np.float64)
    nx, ny = (gx - p["cx"]) / p["fx"], (gy - p["cy"]) / p["fy"]
    ux, uy, ok = undistort_norm(nx, ny, p)
    rx, ry = distort_norm(ux, uy, p)
    round_trip = float(np.max(np.hypot((rx - nx) * p["fx"], (ry - ny) * p["fy"])[ok])) if ok.any() else None
    if not ok.all():
        findings.append(finding("WARN", "no-inverse-at-edge", "the distortion polynomial folds before the frame edge, so "
                                "part of the frame has no inverse; the parameters are only valid inside that radius",
                                fraction=round(float(np.mean(~ok)), 5)))
    if float(np.mean(outside)) > 0.001 and args.boundary == "transparent":
        findings.append(finding("WARN", "empty-border", "part of the output reads outside the source and is empty; raise "
                                "--overscan (undistort) or render the CG with more overscan (redistort)",
                                fraction=round(float(np.mean(outside)), 5)))
    if args.params_out:
        write_text(args.params_out, json.dumps(p_out, indent=2) + "\n", args.force, [args.input])
    report = {"tool": TOOL, "operation": f"lens {args.action}", "input": info, "output": written,
              "parameters": p_out, "output_size": list(out_size), "max_shift_px": round(corner_shift, 3),
              "round_trip_max_px": None if round_trip is None else round(round_trip, 9),
              "output_outside_source": round(float(np.mean(outside)), 5), "params_out": args.params_out,
              "findings": findings, "status": overall(findings)}
    return report


def orig_w(p):
    return int(p["image_size"][0])


def orig_h(p):
    return int(p["image_size"][1])


def line_residuals(points_list, p):
    res = []
    for pts in points_list:
        x, y, _ = undistort_norm((pts[:, 0] - p["cx"]) / p["fx"], (pts[:, 1] - p["cy"]) / p["fy"], p)
        q = np.stack([x * p["fx"], y * p["fy"]], -1)
        c = q - q.mean(0)
        _, _, vt = np.linalg.svd(c, full_matrices=False)
        res.append(c @ vt[-1])                   # signed distance from the total-least-squares line, in pixels
    return np.concatenate(res)


def cmd_lens_estimate(args):
    from scipy.optimize import least_squares
    data = load_json(args.lines)
    size = tuple(int(v) for v in data.get("image_size", []))
    if len(size) != 2:
        raise ValueError("lines.json needs image_size [w, h]")
    lines = [np.asarray(l, dtype=np.float64) for l in data.get("lines", [])]
    lines = [l for l in lines if l.ndim == 2 and l.shape[1] == 2 and len(l) >= 3]
    if len(lines) < 2:
        raise ValueError("give at least two lines of three or more points each")
    p0 = lens_params(argparse.Namespace(params=None, k1=None, k2=None, k3=None, p1=None, p2=None,
                                        fx=args.fx, fy=args.fy, cx=args.cx, cy=args.cy), size)
    names = ["k1"] + (["k2"] if args.k2 else []) + (["p1", "p2"] if args.tangential else [])

    def params_of(v):
        q = dict(p0)
        q.update(zip(names, v))
        return q
    before = line_residuals(lines, p0)
    fit = least_squares(lambda v: line_residuals(lines, params_of(v)), np.zeros(len(names)), method="lm")
    p = params_of(fit.x)
    after = line_residuals(lines, p)
    findings = []
    spread = np.concatenate(lines)
    radius = float(np.max(np.hypot((spread[:, 0] - p["cx"]) / p["fx"], (spread[:, 1] - p["cy"]) / p["fy"])))
    if radius < 0.5:
        findings.append(finding("WARN", "lines-near-centre", "the lines stay near the centre, where distortion is small; "
                                "add lines near the frame edges or the estimate is weak", max_radius=round(radius, 3)))
    if float(np.sqrt(np.mean(after ** 2))) > 0.5:
        findings.append(finding("WARN", "lines-not-straightened", "after the fit the lines still bend by over half a pixel: "
                                "the points may not be straight in the scene, or the model needs k2 or tangential terms"))
    p_out = dict(p, image_size=list(size))
    if args.params_out:
        write_text(args.params_out, json.dumps(p_out, indent=2) + "\n", args.force, [args.lines])
    return {"tool": TOOL, "operation": "lens estimate", "lines": len(lines), "points": int(sum(len(l) for l in lines)),
            "fitted": {n: float(p[n]) for n in names}, "parameters": p_out,
            "straightness_rms_px_before": round(float(np.sqrt(np.mean(before ** 2))), 5),
            "straightness_rms_px_after": round(float(np.sqrt(np.mean(after ** 2))), 5),
            "max_radius_normalised": round(radius, 4), "params_out": args.params_out,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- orientation and metadata
ORIENT_OPS = {1: [], 2: ["flip_lr"], 3: ["rot180"], 4: ["flip_tb"], 5: ["transpose"], 6: ["rot90cw"],
              7: ["transverse"], 8: ["rot90ccw"]}


def apply_orientation(array, value):
    """Turn stored pixels into display pixels for EXIF orientation 1..8 (TIFF 6.0 / Exif 2.3 semantics)."""
    a = array
    for op in ORIENT_OPS[value]:
        if op == "flip_lr":
            a = a[:, ::-1]
        elif op == "flip_tb":
            a = a[::-1]
        elif op == "rot180":
            a = a[::-1, ::-1]
        elif op == "transpose":
            a = np.swapaxes(a, 0, 1)
        elif op == "rot90cw":
            a = np.rot90(a, k=-1)
        elif op == "rot90ccw":
            a = np.rot90(a, k=1)
        elif op == "transverse":
            a = np.swapaxes(a[::-1, ::-1], 0, 1)
    return np.ascontiguousarray(a)


def _xmp_orientation(xmp):
    if not xmp:
        return None
    text = xmp.decode("utf-8", "replace") if isinstance(xmp, bytes) else str(xmp)
    m = re.search(r"tiff:Orientation(?:=\"|>)\s*(\d)", text)
    return int(m.group(1)) if m else None


def cmd_orient(args):
    from PIL import Image
    with Image.open(args.input) as image:
        fmt = image.format
        exif = image.getexif()
        for pointer in (0x8769, 0x8825):            # load the Exif and GPS sub-directories while the file is open
            if pointer in exif:
                exif.get_ifd(pointer)
        icc = image.info.get("icc_profile")
        xmp = image.info.get("xmp") or image.info.get("XML:com.adobe.xmp")
        mode = image.mode
        array = np.asarray(image.convert("RGBA" if "A" in mode or "transparency" in image.info else "RGB"))
    value = int(exif.get(0x0112, 1) or 1)
    if value not in ORIENT_OPS:
        raise ValueError(f"orientation tag {value} is outside 1..8")
    gps = 0x8825 in exif
    before = {"format": fmt, "size": [array.shape[1], array.shape[0]], "orientation": value,
              "exif_tags": len(exif), "gps": gps, "icc_profile_bytes": len(icc) if icc else 0,
              "xmp_bytes": len(xmp) if xmp else 0, "xmp_orientation": _xmp_orientation(xmp)}
    upright = apply_orientation(array, value)
    findings = []
    policy = args.policy
    if policy in ("keep", "strip-location"):
        # Edit the file's own Exif object, so its sub-directories are written back with valid offsets.
        exif[0x0112] = 1
        if policy == "strip-location" and gps:
            del exif[0x8825]
        if policy == "keep" and gps:
            findings.append(finding("WARN", "location-kept", "GPS location is kept in the file; use --policy "
                                    "strip-location for anything published"))
    keep_icc = policy != "strip-all"
    if not keep_icc and icc:
        findings.append(finding("WARN", "profile-removed", "the ICC profile was removed: viewers will read the colours "
                                "as sRGB, which changes them unless the profile was sRGB"))
    keep_xmp = policy == "keep" and xmp
    out_xmp = None
    if keep_xmp:
        text = xmp.decode("utf-8", "replace") if isinstance(xmp, bytes) else str(xmp)
        text = re.sub(r'(tiff:Orientation=")\d(")', r"\g<1>1\g<2>", text)
        text = re.sub(r"(<tiff:Orientation>)\s*\d\s*(</tiff:Orientation>)", r"\g<1>1\g<2>", text)
        out_xmp = text.encode("utf-8")
    elif xmp:
        findings.append(finding("PASS", "xmp-removed", "the XMP packet was dropped (it can hold location and a second "
                                "orientation)"))
    target = Path(args.out)
    out_fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".tif": "TIFF", ".tiff": "TIFF", ".webp": "WEBP"}.get(target.suffix.lower())
    if out_fmt is None:
        raise ValueError("write .jpg, .png, .tif or .webp")
    out_image = Image.fromarray(upright)
    save = {}
    if policy in ("keep", "strip-location"):
        save["exif"] = exif.tobytes()
    if keep_icc and icc:
        save["icc_profile"] = icc
    if out_xmp is not None and out_fmt in ("JPEG", "PNG", "WEBP", "TIFF"):
        save["xmp"] = out_xmp
    if out_fmt == "JPEG":
        if upright.shape[-1] == 4:
            raise ValueError("JPEG has no alpha; write .png or .webp")
        save.update(quality=int(args.quality), subsampling=0 if args.no_chroma_subsampling else 2)
        findings.append(finding("WARN" if fmt == "JPEG" else "PASS", "re-encoded", "the pixels were re-encoded as JPEG, "
                                "which adds a generation of loss; keep the original as the master",
                                quality=int(args.quality)))
    buffer = io.BytesIO()
    out_image.save(buffer, format=out_fmt, **save)
    written = write_bytes(args.out, buffer.getvalue(), args.force, [args.input])
    with Image.open(args.out) as check:
        after_exif = check.getexif()
        after = {"format": check.format, "size": list(check.size), "orientation": int(after_exif.get(0x0112, 1) or 1),
                 "exif_tags": len(after_exif), "gps": 0x8825 in after_exif,
                 "icc_profile_bytes": len(check.info.get("icc_profile") or b""),
                 "xmp_orientation": _xmp_orientation(check.info.get("xmp") or check.info.get("XML:com.adobe.xmp"))}
    if after["orientation"] != 1 or (after["xmp_orientation"] not in (None, 1)):
        findings.append(finding("FAIL", "orientation-left", "the written file still carries an orientation other than 1; "
                                "viewers would rotate the already-upright pixels again"))
    if policy != "keep" and after["gps"]:
        findings.append(finding("FAIL", "location-left", "location survived the strip policy"))
    if value == 1:
        findings.append(finding("PASS", "already-upright", "the stored pixels were already upright"))
    return {"tool": TOOL, "operation": "orient", "input": str(args.input), "output": written, "policy": policy,
            "applied": ORIENT_OPS[value] or ["none"], "before": before, "after": after,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    from PIL import Image
    results = {}
    ns = argparse.Namespace
    # matrix: the reference fixture, plus an exact inverse and rotation about a pivot.
    r = cmd_matrix({"operations": [{"type": "translate", "x": 10, "y": 20}, {"type": "scale", "x": 2, "y": 2},
                                   {"type": "rotate", "degrees": 90}], "points": [[1, 0], [0, 1]]})
    assert np.allclose(r["transformed_points"], [[-40, 22], [-42, 20]]), r["transformed_points"]
    assert np.allclose(r["points_mapped_back"], [[1, 0], [0, 1]]) and r["inverse_check_max_error"] < 1e-12
    rp = cmd_matrix({"operations": [{"type": "rotate", "degrees": 30, "about": [100, 50]}], "points": [[100, 50]]})
    assert np.allclose(rp["transformed_points"], [[100, 50]]) and abs(rp["decomposition"]["rotation_degrees"] - 30) < 1e-9
    rs = cmd_matrix({"operations": [{"type": "scale", "x": 0, "y": 1}]})
    assert rs["status"] == "FAIL"
    results["matrix"] = "PASS"
    # fit: the reference fill fixture, a focal point at the left, integer scaling of a pixel grid.
    plan = fit_plan((1920, 1080), (1080, 1080), "fill")
    assert plan["scale"] == [1.0, 1.0] and plan["crop_in_source_edges"] == [420.0, 0.0, 1500.0, 1080.0]
    left = fit_plan((1920, 1080), (1080, 1080), "fill", focal=(300, 540))
    assert left["crop_in_source_edges"][0] == 0.0 and left["focal_inside_target"]
    integer = fit_plan((320, 180), (1920, 1080), "integer")
    assert integer["scale"] == [6.0, 6.0] and integer["pad_px"]["left"] == 0
    fitp = fit_plan((1920, 1080), (1080, 1350), "fit")
    assert abs(fitp["pad_px"]["top"] - fitp["pad_px"]["bottom"]) < 1e-9 and fitp["pad_px"]["left"] == 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rng = np.random.default_rng(7)
        grid = np.zeros((18, 32, 3))
        grid[5, 9] = [1, 0, 0]
        write_image(tmp / "grid.png", grid)
        base = dict(encoding="auto", space="linear", bits=8, force=False, no_upscale=False, focal_target="0.5,0.5")
        f = cmd_fit(ns(input=tmp / "grid.png", out=tmp / "grid4.png", source=None, target="128x72", mode="integer",
                       focal=None, filter="auto", **base))
        big, _ = read_image(tmp / "grid4.png")
        assert big.shape[:2] == (72, 128) and np.allclose(big[20:24, 36:40, 0], 1) and big[19, 36, 0] < 0.01, f
        results["fit"] = "PASS"
        # warp: estimate a homography from four corners, then the warped picture agrees with direct sampling.
        pic = cc.gaussian(rng.random((60, 80, 3)), 1.2)
        np.save(tmp / "pic.npy", pic)
        h_true = np.array([[0.9, 0.08, 6.0], [-0.05, 1.05, 3.0], [0.0007, -0.0004, 1.0]])
        src = corners_of(80, 60)
        (tmp / "pairs.json").write_text(json.dumps({"src": src.tolist(), "dst": cc.apply_h(h_true, src).tolist()}))
        wb = dict(encoding="auto", space="linear", bits=8, force=False, size=None, filter="bilinear",
                  boundary="transparent", supersample="1", aux=[], aux_filter="nearest", matrix=None, values=None)
        w = cmd_warp(ns(input=tmp / "pic.npy", out=tmp / "warp.npy", pairs=tmp / "pairs.json", model="homography", **wb))
        assert np.allclose(w["matrix"], h_true / h_true[2, 2], atol=1e-9), w["matrix"]
        out = np.load(tmp / "warp.npy")
        yy, xx = np.mgrid[0:60, 0:80].astype(np.float64)
        sx, sy, valid = homography_inverse_fn(h_true)(xx, yy)
        direct = cc.sample(pic, sx, sy, order=1, boundary="transparent")
        inside = (sx > 1) & (sx < 78) & (sy > 1) & (sy < 58)
        assert np.abs(out[..., :3][inside] - direct[inside]).max() < 1e-6
        results["warp_homography"] = "PASS"
        # warp: shrinking fine stripes 4x aliases into moire without supersampling, and settles to grey with it.
        stripes = np.repeat(((np.arange(256) // 2) % 2).astype(np.float64)[None, :, None], 64, 0).repeat(3, -1)
        np.save(tmp / "stripes.npy", stripes)
        (tmp / "m.json").write_text(json.dumps({"matrix": [[0.237, 0, 0], [0, 0.237, 0], [0, 0, 1]]}))
        args1 = dict(wb, matrix=tmp / "m.json", pairs=None, model="affine", size="60x15")
        cmd_warp(ns(input=tmp / "stripes.npy", out=tmp / "s1.npy", **args1))
        wa = cmd_warp(ns(input=tmp / "stripes.npy", out=tmp / "s4.npy", **dict(args1, supersample="auto")))
        a1, a4 = np.load(tmp / "s1.npy")[2:-2, 2:-2, 0], np.load(tmp / "s4.npy")[2:-2, 2:-2, 0]
        assert wa["supersample"] == 4 and a4.std() < 0.5 * a1.std(), (a1.std(), a4.std())
        results["warp_supersample"] = "PASS"
        # pin: a red square onto a quad over a grey plate; then a three-frame track moving 5 px right, with a holdout.
        layer = np.zeros((20, 20, 4))
        layer[..., 0], layer[..., 3] = 1.0, 1.0
        write_image(tmp / "layer.png", layer)
        plate = np.full((60, 80, 3), 0.5)
        pb = dict(encoding="auto", bits=8, force=False, filter="bilinear", supersample="auto", layer_only=False,
                  holdout=None, size=None, plates=None, holdout_dir=None, pattern="*.png", prefix="pin_")
        for i in range(3):
            write_image(tmp / f"plate_{i}.png", plate)
        hold = np.zeros((60, 80, 1))
        hold[:, 40:] = 1
        write_image(tmp / "hold.png", hold)
        corners = "20,10;40,10;40,30;20,30"
        p1 = cmd_pin(ns(layer=tmp / "layer.png", corners=corners, plate=tmp / "plate_0.png", out=tmp / "pin.png",
                        track=None, out_dir=None, **pb))
        comp, _ = read_image(tmp / "pin.png")
        assert comp[20, 30, 0] > 0.99 and abs(comp[50, 70, 0] - 0.5) < 0.01, p1
        track = {"model": "translation", "reference_frame": 0, "image_size": [80, 60],
                 "frames": [{"frame": i, "matrix": [[1, 0, 5 * i], [0, 1, 0], [0, 0, 1]], "path": f"plate_{i}.png",
                             "status": "reference" if i == 0 else "tracked"} for i in range(3)]}
        track["frames"][2]["holdout"] = "hold.png"
        (tmp / "track.json").write_text(json.dumps(track))
        p2 = cmd_pin(ns(layer=tmp / "layer.png", corners=corners, plate=None, out=None, track=tmp / "track.json",
                        out_dir=tmp / "pinseq", **pb))
        f1, _ = read_image(tmp / "pinseq" / "pin_0001.png")
        f2, _ = read_image(tmp / "pinseq" / "pin_0002.png")
        assert f1[20, 44, 0] > 0.99 and abs(f1[20, 47, 0] - 0.5) < 0.01, "frame 1 not moved 5 px"
        assert f2[20, 35, 0] > 0.99 and abs(f2[20, 42, 0] - 0.5) < 0.01, "holdout not applied"
        bad = dict(track, model="spline")
        (tmp / "bad.json").write_text(json.dumps(bad))
        try:
            cmd_pin(ns(layer=tmp / "layer.png", corners=corners, plate=None, out=None, track=tmp / "bad.json",
                       out_dir=tmp / "pinbad", **pb))
            raise AssertionError("an invalid track file was accepted")
        except ValueError:
            pass
        results["pin"] = "PASS"
        # displace: a constant field moves content opposite to the offset; folding is reported; protect holds still.
        db = dict(encoding="auto", space="linear", bits=8, force=False, field_mode="xy", field_blur=1.0, procedural=None,
                  mesh=None, amplitude=1.0, scale=40.0, frames=None, out_dir=None, speed=0.0, seed=1, centre=None,
                  angle=0.0, protect=None, protect_feather=0.0, falloff=None, envelope=None, filter="bilinear",
                  boundary="edge", supersample="1", prefix="d_")
        field = np.zeros((60, 80, 2))
        field[..., 0] = 3.0
        np.save(tmp / "field.npy", field)
        cmd_displace(ns(input=tmp / "pic.npy", out=tmp / "disp.npy", field=tmp / "field.npy", **db))
        moved = np.load(tmp / "disp.npy")
        assert np.abs(moved[:, :70, :3] - pic[:, 3:73]).max() < 1e-6     # stored as float32
        # Transverse waves shear but cannot fold; a ripple displaces along its own direction and folds once
        # amplitude x 2 pi / wavelength exceeds 1.
        wave = cmd_displace(ns(input=tmp / "pic.npy", out=tmp / "wave.npy", field=None,
                               **dict(db, procedural="waves", amplitude=12.0, scale=20.0)))
        assert not any(f["code"] == "folding" for f in wave["findings"]), wave
        ripple = cmd_displace(ns(input=tmp / "pic.npy", out=tmp / "fold.npy", field=None,
                                 **dict(db, procedural="ripple", amplitude=12.0, scale=20.0)))
        assert any(f["code"] == "folding" for f in ripple["findings"]), ripple
        prot = np.ones((60, 80, 1))
        write_image(tmp / "prot.png", prot)
        cmd_displace(ns(input=tmp / "pic.npy", out=tmp / "held.npy", field=tmp / "field.npy",
                        **dict(db, protect=tmp / "prot.png")))
        assert np.abs(np.load(tmp / "held.npy")[..., :3] - pic).max() < 1e-6
        mesh = {"cols": 2, "rows": 2, "points": [[2, 0], [81, 0], [2, 59], [81, 59]]}
        (tmp / "mesh.json").write_text(json.dumps(mesh))
        cmd_displace(ns(input=tmp / "pic.npy", out=tmp / "mesh.npy", field=None, **dict(db, mesh=tmp / "mesh.json")))
        assert np.abs(np.load(tmp / "mesh.npy")[:, :70, :3] - pic[:, 2:72]).max() < 1e-6
        seq = cmd_displace(ns(input=tmp / "pic.npy", out=None, field=None,
                              **dict(db, procedural="heat", amplitude=2.0, scale=12.0, frames=3, out_dir=tmp / "heat",
                                     speed=2.0, envelope="0:0,2:1")))
        assert seq["frames"][0]["peak_px"] == 0 and seq["frames"][2]["peak_px"] > 0.5, seq["frames"]
        results["displace"] = "PASS"
        # lens: undistort and redistort return the picture; plumb-line recovers a known k1 and k2.
        lb = dict(encoding="auto", space="linear", bits=8, force=False, k1=-0.12, k2=0.02, k3=None, p1=None, p2=None,
                  fx=None, fy=None, cx=None, cy=None, params=None, size=None, overscan=1.15, original_size=None,
                  filter="cubic", boundary="transparent", supersample="1")
        smooth = cc.gaussian(rng.random((90, 120, 3)), 3.0)
        np.save(tmp / "plate.npy", smooth)
        u = cmd_lens(ns(action="undistort", input=tmp / "plate.npy", out=tmp / "und.npy", params_out=tmp / "lens.json", **lb))
        rd = cmd_lens(ns(action="redistort", input=tmp / "und.npy", out=tmp / "red.npy", params_out=None,
                         **dict(lb, k1=None, k2=None, params=tmp / "lens.json")))
        back = np.load(tmp / "red.npy")[..., :3]
        assert np.abs(back[10:-10, 10:-10] - smooth[10:-10, 10:-10]).max() < 0.01, np.abs(back - smooth)[10:-10, 10:-10].max()
        assert u["round_trip_max_px"] < 1e-6 and rd["output_size"] == [120, 90]
        p_true = {"k1": -0.12, "k2": 0.02, "k3": 0.0, "p1": 0.0, "p2": 0.0, "fx": math.hypot(1280, 720) / 2,
                  "fy": math.hypot(1280, 720) / 2, "cx": 639.5, "cy": 359.5}
        lines = []
        for yv in np.linspace(40, 680, 6):
            xs = np.linspace(30, 1250, 12)
            x, y = (xs - p_true["cx"]) / p_true["fx"], (yv - p_true["cy"]) / p_true["fy"]
            xd, yd = distort_norm(x, np.full_like(xs, y), p_true)
            lines.append(np.stack([xd * p_true["fx"] + p_true["cx"], yd * p_true["fy"] + p_true["cy"]], -1).tolist())
        for xv in np.linspace(40, 1240, 6):
            ys = np.linspace(20, 700, 10)
            x, y = (xv - p_true["cx"]) / p_true["fx"], (ys - p_true["cy"]) / p_true["fy"]
            xd, yd = distort_norm(np.full_like(ys, x), y, p_true)
            lines.append(np.stack([xd * p_true["fx"] + p_true["cx"], yd * p_true["fy"] + p_true["cy"]], -1).tolist())
        (tmp / "lines.json").write_text(json.dumps({"image_size": [1280, 720], "lines": lines}))
        e = cmd_lens_estimate(ns(lines=tmp / "lines.json", params_out=None, k2=True, tangential=False, fx=None, fy=None,
                                 cx=None, cy=None, force=False))
        assert abs(e["fitted"]["k1"] + 0.12) < 2e-3 and abs(e["fitted"]["k2"] - 0.02) < 4e-3, e["fitted"]
        assert e["straightness_rms_px_after"] < 0.01 < e["straightness_rms_px_before"]
        results["lens"] = {"k1": round(e["fitted"]["k1"], 5), "k2": round(e["fitted"]["k2"], 5),
                           "redistort_max_error": round(float(np.abs(back - smooth)[10:-10, 10:-10].max()), 5)}
        # orient: every EXIF orientation comes back upright with the tag reset; location stripped, profile kept.
        upright = (rng.random((6, 10, 3)) * 255).astype(np.uint8)
        inverse = {1: lambda a: a, 2: lambda a: a[:, ::-1], 3: lambda a: a[::-1, ::-1], 4: lambda a: a[::-1],
                   5: lambda a: np.swapaxes(a, 0, 1), 6: lambda a: np.rot90(a, 1), 7: lambda a: np.swapaxes(a, 0, 1)[::-1, ::-1],
                   8: lambda a: np.rot90(a, -1)}
        for value in range(1, 9):
            stored = np.ascontiguousarray(inverse[value](upright))
            ex = Image.Exif()
            ex[0x0112] = value
            ex[0x8825] = {1: "N", 2: (51.0, 30.0, 0.0)}
            Image.fromarray(stored).save(tmp / f"o{value}.png", exif=ex.tobytes(), icc_profile=b"fake-profile-bytes")
            o = cmd_orient(ns(input=tmp / f"o{value}.png", out=tmp / f"u{value}.png", policy="strip-location",
                              quality=95, no_chroma_subsampling=False, force=False))
            got = np.asarray(Image.open(tmp / f"u{value}.png").convert("RGB"))
            assert np.array_equal(got, upright), f"orientation {value}"
            from PIL import ImageOps
            with Image.open(tmp / f"o{value}.png") as stored_file:
                assert np.array_equal(np.asarray(ImageOps.exif_transpose(stored_file).convert("RGB")), upright), \
                    f"orientation {value} disagrees with Pillow"
            assert o["after"]["orientation"] == 1 and not o["after"]["gps"] and o["after"]["icc_profile_bytes"] > 0, o
        results["orient"] = "PASS"
        try:
            cmd_orient(ns(input=tmp / "o1.png", out=tmp / "u1.png", policy="keep", quality=95,
                          no_chroma_subsampling=False, force=False))
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
        results["overwrite_refused"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--encoding", default="auto", choices=["auto", "srgb", "linear"],
                        help="how stored values relate to light (auto: .npy/.hdr linear, others sRGB)")
    common.add_argument("--space", default="linear", choices=["linear", "encoded"],
                        help="resample in linear light (default) or on the stored code values")
    common.add_argument("--bits", type=int, default=8, choices=[8, 16], help="PNG bit depth")
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    sampling = argparse.ArgumentParser(add_help=False)
    sampling.add_argument("--filter", default="bilinear", choices=list(ORDERS), help="interpolation for inverse sampling")
    sampling.add_argument("--boundary", default="transparent", choices=["transparent", "edge", "reflect", "wrap"])
    sampling.add_argument("--supersample", default="auto", help="auto, or 1..8 sub-samples per axis")

    p = sub.add_parser("matrix", help="compose, invert and decompose 2-D transforms")
    p.add_argument("spec", help="JSON: operations, points, points_back, invert")
    p.add_argument("--output", help="also write the JSON result here")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("fit", parents=[common], help="fit, fill, stretch or integer-scale into a target frame")
    p.add_argument("--source", help="source size WxH (or give --input)")
    p.add_argument("--target", required=True, help="target size WxH")
    p.add_argument("--mode", default="fit", choices=["fit", "fill", "stretch", "width", "height", "integer", "none"])
    p.add_argument("--focal", help="x,y in source pixels to keep in frame (default the centre)")
    p.add_argument("--focal-target", default="0.5,0.5", help="where the focal point should land, as fractions of the target")
    p.add_argument("--no-upscale", action="store_true", help="never enlarge the source")
    p.add_argument("--input")
    p.add_argument("--out")
    p.add_argument("--filter", default="auto", choices=["auto", "nearest", "box", "bilinear", "hamming", "bicubic", "lanczos"],
                   help="auto: lanczos, or nearest for --mode integer")

    p = sub.add_parser("warp", parents=[common, sampling], help="affine or projective warp by inverse sampling")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--matrix", help="JSON file with a 3x3 'matrix' (for example a matrix report)")
    p.add_argument("--values", help="6 or 9 comma-separated matrix values, row by row")
    p.add_argument("--pairs", help="JSON with src and dst point lists to estimate the matrix from")
    p.add_argument("--model", default="homography", choices=["translation", "similarity", "affine", "homography"])
    p.add_argument("--size", help="output size WxH (default the input size)")
    p.add_argument("--aux", action="append", default=[], help="IN=OUT: warp a matte, depth or ID pass the same way")
    p.add_argument("--aux-filter", default="nearest", choices=list(ORDERS), help="nearest for IDs, bilinear for mattes")

    p = sub.add_parser("pin", parents=[common], help="corner-pin a layer onto a plate or along a track")
    p.add_argument("--layer", required=True)
    p.add_argument("--corners", required=True, help="x,y;x,y;x,y;x,y clockwise from top-left, in plate pixels")
    p.add_argument("--plate")
    p.add_argument("--out")
    p.add_argument("--size", help="output size WxH with --layer-only and no plate")
    p.add_argument("--holdout", help="matte of foreground that stays in front of the layer")
    p.add_argument("--track", help="track file; --corners are then in the reference frame")
    p.add_argument("--out-dir")
    p.add_argument("--plates", help="plate frames in track order (else each track frame's path)")
    p.add_argument("--holdout-dir", help="holdout mattes in track order (else each track frame's holdout)")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--prefix", default="pin_")
    p.add_argument("--layer-only", action="store_true", help="write the warped layer with alpha, not the composite")
    p.add_argument("--filter", default="bilinear", choices=list(ORDERS))
    p.add_argument("--supersample", default="auto")

    p = sub.add_parser("displace", parents=[common, sampling], help="displacement warp from a field, procedure or mesh")
    p.add_argument("--input", required=True)
    p.add_argument("--out")
    p.add_argument("--field", help="image of offsets (xy) or of height (gradient)")
    p.add_argument("--field-mode", default="xy", choices=["xy", "gradient"])
    p.add_argument("--field-blur", type=float, default=2.0, help="gradient mode: blur before the gradient")
    p.add_argument("--procedural", choices=["noise", "waves", "ripple", "heat"])
    p.add_argument("--mesh", help="JSON mesh of source positions for a regular output grid")
    p.add_argument("--amplitude", type=float, default=4.0, help="peak offset in pixels (scale for .npy offsets)")
    p.add_argument("--scale", type=float, default=40.0, help="feature size or wavelength in pixels")
    p.add_argument("--angle", type=float, default=0.0, help="waves: direction of travel in degrees")
    p.add_argument("--centre", help="ripple centre x,y (default the frame centre)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--frames", type=int, help="render this many frames of a moving field")
    p.add_argument("--speed", type=float, default=1.0, help="pixels (noise, heat) or radians (waves, ripple) per frame")
    p.add_argument("--out-dir")
    p.add_argument("--prefix", default="displace_")
    p.add_argument("--protect", help="matte of landmarks that must not move")
    p.add_argument("--protect-feather", type=float, default=2.0)
    p.add_argument("--falloff", help="matte scaling the displacement by place")
    p.add_argument("--envelope", help="frame:gain keys scaling it over time, for example 0:0,8:1,40:1,48:0")
    p.set_defaults(boundary="edge")

    p = sub.add_parser("lens", parents=[common], help="undistort, redistort or estimate lens distortion")
    p.add_argument("action", choices=["undistort", "redistort", "estimate"])
    p.add_argument("--input")
    p.add_argument("--out")
    p.add_argument("--lines", help="estimate: JSON with image_size and lines of points that should be straight")
    p.add_argument("--params", help="lens JSON from an earlier undistort or estimate")
    p.add_argument("--params-out", help="write the parameters used, for the matching redistort")
    for name in ("k1", "k2", "k3", "p1", "p2", "fx", "fy", "cx", "cy"):
        p.add_argument(f"--{name}", type=float)
    p.add_argument("--fit-k2", dest="fit_k2", action="store_true", help="estimate: also fit k2")
    p.add_argument("--tangential", action="store_true", help="estimate: also fit p1 and p2")
    p.add_argument("--size", help="undistort: output canvas WxH")
    p.add_argument("--overscan", type=float, default=1.0, help="undistort: output canvas scale (1.1 keeps 10%% more)")
    p.add_argument("--original-size", help="redistort: the plate size to return to (else from --params)")
    p.add_argument("--filter", default="cubic", choices=list(ORDERS))
    p.add_argument("--boundary", default="transparent", choices=["transparent", "edge", "reflect", "wrap"])
    p.add_argument("--supersample", default="1")

    p = sub.add_parser("orient", help="apply EXIF orientation to the pixels and set metadata by policy")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--policy", default="strip-location", choices=["keep", "strip-location", "profile-only", "strip-all"],
                   help="keep: all metadata; strip-location: drop GPS and XMP; profile-only: ICC only; strip-all: nothing")
    p.add_argument("--quality", type=int, default=95, help="JPEG quality when writing .jpg")
    p.add_argument("--no-chroma-subsampling", action="store_true", help="JPEG 4:4:4 (keeps coloured edges)")
    p.add_argument("--report")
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
    if gone and args.command != "matrix":
        emit_json(cc.not_run(TOOL, gone, {"operation": args.command}))
        return 0
    try:
        if args.command == "matrix":
            report = cmd_matrix(load_json(args.spec))
            emit_json(report, args.output, args.force, sources=[args.spec])
            return 1 if report["status"] == "FAIL" else 0
        if args.command == "lens":
            args.k2 = args.fit_k2 if args.action == "estimate" else args.k2
            if args.action == "estimate":
                if not args.lines:
                    raise ValueError("lens estimate needs --lines")
                report = cmd_lens_estimate(args)
            else:
                if not (args.input and args.out):
                    raise ValueError(f"lens {args.action} needs --input and --out")
                report = cmd_lens(args)
        else:
            report = {"fit": cmd_fit, "warp": cmd_warp, "pin": cmd_pin, "displace": cmd_displace,
                      "orient": cmd_orient}[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError, np.linalg.LinAlgError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, getattr(args, "report", None), args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
