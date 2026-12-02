#!/usr/bin/env python3
"""Build composites and temporal effects from real frames: a keyframed layer stack with animated masks, mattes and blend
modes; a test of whether the layer order matters; light wrap; matte growth with colour extension; transforms and filters
on associated colour; shutter motion blur; echo trails; loop seams closed by cross-dissolve; and a check that a reset is
hidden behind its cover.

Subcommands:
  stack        composite a stack of layers (bottom first) from a JSON file, frame by frame. Layers are files or numbered
               sequences with keyframed offset and opacity, a blend mode, an animated mask (rect, ellipse, wipe or an image
               sequence, in canvas or layer coordinates, with a feather) and an optional track matte from another layer.
               --compare-order composites the same frame in other orders and reports how far the result moves.
  light-wrap   let blurred background light spill over the inside of a foreground edge (associated linear light, adds
               light only where the foreground covers).
  matte        grow or shrink a matte by whole or fractional pixels with a disc or square, extend the foreground colour
               into the grown ring so no dark fringe appears, and feather.
  transform    scale, rotate and move a layer about a pivot, resampled in associated linear light (the matrix and
               supersampling come from geometry_transform.py).
  filter       blur, unsharp or median on associated linear colour, so transparent pixels do not bleed black.
  motion-blur  integrate a layer along a motion path over a shutter interval (--input --path), or average rendered subframes
               in linear light (--frames --subframes); reports the step between samples and warns when it would band.
  shutter      the sample times of a shutter interval for a frame rate and angle, and the samples a given speed needs.
  echo         a trail of earlier states of a moving subject: count, spacing, opacity decay, tint, and a check that the
               echoes read as motion and not as extra copies.
  crossfade-loop  join the end of a sequence to its start with a controlled overlap and dissolve; reports the seam step,
               the doubling and contrast dip through the overlap, and can search overlaps.
  reset-check  confirm that every pixel that changes at a reset lies behind a cover that is solid on both frames.

Usage:
  composite_effects_builder.py stack stack.json --out-dir comp/ [--frames 1-24 | --frame 12] [--prefix comp_]
      [--bits 8|16|float] [--save-masks] [--compare-order adjacent|reverse|"A,B,C;C,B,A" --sheet order.png]
  composite_effects_builder.py light-wrap --fg fg.png --bg plate.png --out wrapped.png [--radius 6] [--blur 8]
      [--amount 0.35] [--mode add|screen] [--over comp.png]
  composite_effects_builder.py matte --input fg.png --out grown.png [--expand 2.5] [--feather 1] [--shape disc|square]
  composite_effects_builder.py transform --input layer.png --out out.png [--scale 1.2] [--rotate 15] [--shift 10,-4]
      [--pivot x,y] [--order 1|3]
  composite_effects_builder.py filter --input in.png --out out.png --mode blur|sharpen|median [--amount 2]
      [--percent 150] [--threshold 0.02]
  composite_effects_builder.py motion-blur --input frame.png --out out.png --path dx,dy[,rotate_deg[,scale]] [--shutter 180]
      [--samples auto|N] [--pivot x,y] [--weights box|triangle]
  composite_effects_builder.py motion-blur --frames sub/ --out-dir blur/ --subframes 8 [--shutter 180]
  composite_effects_builder.py shutter --fps 24 --angle 180 --samples 8 [--frame 1] [--phase centre|start|end]
      [--speed 600]
  composite_effects_builder.py echo --frames dir/ --out-dir trail/ --count 4 --spacing 3 [--decay 0.55] [--tint "#6aa0ff"
      --tint-amount 0.5] [--mode over|add|lighten]
  composite_effects_builder.py crossfade-loop --frames dir/ [--out-dir loop/] (--overlap 12 | --search 4-24)
      [--curve linear|equal-power|smooth] [--space linear|encoded]
  composite_effects_builder.py reset-check --frames dir/ --reset-at 37 --cover cover_dir/ [--threshold 0.04] [--out leak.png]
  composite_effects_builder.py --self-test

Layer keyframes are [[frame, value(, ease)], ...] with ease linear (default), smooth, ease-in, ease-out or hold, applied from
that key to the next. Coordinates are continuous with pixel centres at integers. Every write refuses to replace an existing
file without --force and never writes over an input. Requires numpy, Pillow and scipy; a missing module is NOT RUN.
"""
from __future__ import annotations

import argparse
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
from _comp_io import (emit_json, finding, finite, list_frames, load_json, overall, parse_floats, parse_hex,  # noqa: E402
                      read_image, write_image)

TOOL = "composite_effects_builder"
BLEND_MODES = ("normal", "add", "multiply", "screen", "overlay", "darken", "lighten", "difference")


# ---------------------------------------------------------------- keyframes
EASES = {"linear": lambda t: t, "smooth": lambda t: t * t * (3 - 2 * t), "ease-in": lambda t: t * t,
         "ease-out": lambda t: 1 - (1 - t) ** 2, "hold": lambda t: 0.0}


def is_keyed(spec):
    return (isinstance(spec, list) and len(spec) > 0 and all(
        isinstance(k, list) and 2 <= len(k) <= 3 and isinstance(k[0], (int, float)) and not isinstance(k[0], bool) for k in spec))


def as_number(value, name):
    if isinstance(value, list):
        return np.asarray([finite(v, name) for v in value], dtype=np.float64)
    return finite(value, name)


def value_at(spec, frame, name="value"):
    """A constant (number or list) or keyframes [[frame, value(, ease)], ...] evaluated at a frame; held outside the keys."""
    if not is_keyed(spec):
        return as_number(spec, name)
    keys = sorted(spec, key=lambda k: k[0])
    if frame <= keys[0][0]:
        return as_number(keys[0][1], name)
    for a, b in zip(keys, keys[1:]):
        if frame <= b[0]:
            ease = a[2] if len(a) == 3 else "linear"
            if ease not in EASES:
                raise ValueError(f"{name}: ease must be one of {sorted(EASES)}")
            t = (frame - a[0]) / max(b[0] - a[0], 1e-12)
            va, vb = as_number(a[1], name), as_number(b[1], name)
            return va + (vb - va) * EASES[ease](t)
    return as_number(keys[-1][1], name)


# ---------------------------------------------------------------- layer loading and placement
def load_rgba(path, alpha_mode="straight", encoding="auto"):
    """Associated linear colour + alpha as an HxWx4 array."""
    import alpha_composite as ac
    lin, alpha, _ = ac.load_layer(path, alpha_mode, encoding)
    return np.concatenate([lin, alpha[..., None]], axis=-1)


def place(rgba, offset, canvas_hw):
    """Put an image on a canvas at a possibly fractional offset (bilinear), empty outside it."""
    h, w = canvas_hw
    ox, oy = float(offset[0]), float(offset[1])
    if abs(ox - round(ox)) < 1e-9 and abs(oy - round(oy)) < 1e-9:
        ox, oy = int(round(ox)), int(round(oy))
        out = np.zeros((h, w, 4))
        sy, sx, dy, dx = max(0, -oy), max(0, -ox), max(0, oy), max(0, ox)
        hh, ww = min(rgba.shape[0] - sy, h - dy), min(rgba.shape[1] - sx, w - dx)
        if hh > 0 and ww > 0:
            out[dy:dy + hh, dx:dx + ww] = rgba[sy:sy + hh, sx:sx + ww]
        return out
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    return cc.sample(rgba, xx - ox, yy - oy, order=1, boundary="transparent")


class Source:
    """Frame-numbered file lookups with a cache for files that do not change."""

    def __init__(self, base):
        self.base = Path(base)
        self.cache = {}

    def path(self, template, frame, time_offset=0):
        text = str(template)
        full = text.format(frame=int(frame) + int(time_offset)) if "{" in text else text
        p = Path(full)
        return p if p.is_absolute() else self.base / p

    def rgba(self, template, frame, alpha, encoding, time_offset=0, on_missing="error"):
        p = self.path(template, frame, time_offset)
        if not p.exists():
            if on_missing == "transparent":
                return None
            if on_missing == "hold":
                for back in range(1, 100000):
                    q = self.path(template, frame - back, time_offset)
                    if q.exists():
                        p = q
                        break
            if not p.exists():
                raise FileNotFoundError(f"{p} is missing (on_missing: {on_missing})")
        key = (str(p), alpha, encoding)
        if "{" not in str(template) and key in self.cache:
            return self.cache[key]
        arr = load_rgba(p, alpha, encoding)
        if "{" not in str(template):
            self.cache[key] = arr
        return arr


# ---------------------------------------------------------------- masks
def mask_coverage(m, frame, canvas_hw, offset, source):
    """Coverage 0..1 of an animated mask. Edges are signed distances ramped over the feather width (at least one pixel,
    so an unfeathered edge is antialiased); coordinates are canvas pixels, or relative to the layer when
    space is 'layer' (the mask then moves with the layer)."""
    h, w = canvas_hw
    kind = m.get("kind")
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    space = m.get("space", "canvas")
    if space not in ("canvas", "layer"):
        raise ValueError("mask.space must be canvas or layer")
    size = canvas_hw[::-1]
    if space == "layer":
        xx, yy = xx - offset[0], yy - offset[1]
    feather = float(value_at(m.get("feather", 0), frame, "mask.feather"))
    ramp = max(feather, 1.0)
    if kind == "rect":
        x0, y0, x1, y1 = value_at(m["box"], frame, "mask.box")
        # separable: the share of the pixel inside the box along each axis, multiplied, which is exact area coverage at
        # corners for an unfeathered box (a minimum of edge distances would under-cover corner pixels)
        cx = np.clip(np.clip(0.5 + (xx - x0) / ramp, 0, 1) + np.clip(0.5 + (x1 - xx) / ramp, 0, 1) - 1, 0, 1)
        cy = np.clip(np.clip(0.5 + (yy - y0) / ramp, 0, 1) + np.clip(0.5 + (y1 - yy) / ramp, 0, 1) - 1, 0, 1)
        cov = cx * cy
    elif kind == "ellipse":
        cx, cy = value_at(m["centre"], frame, "mask.centre")
        rx, ry = value_at(m["radii"], frame, "mask.radii")
        if rx <= 0 or ry <= 0:
            raise ValueError("mask.radii must be positive")
        u, v = (xx - cx) / rx, (yy - cy) / ry
        rho = np.maximum(np.hypot(u, v), 1e-9)
        grad = np.hypot(u / rx, v / ry) / rho
        sd = (1 - rho) / np.maximum(grad, 1e-12)
        cov = np.clip(0.5 + sd / ramp, 0, 1)
    elif kind == "wipe":
        angle = math.radians(float(value_at(m.get("angle", 0), frame, "mask.angle")))
        progress = float(value_at(m["progress"], frame, "mask.progress"))
        cs, sn = math.cos(angle), math.sin(angle)
        extent = abs(size[0] * cs) + abs(size[1] * sn)
        s = (xx - (size[0] - 1) / 2) * cs + (yy - (size[1] - 1) / 2) * sn + extent / 2
        edge = -ramp / 2 + progress * (extent + ramp)
        cov = np.clip((edge - s) / ramp + 0.5, 0, 1)
    elif kind == "image":
        arr = source.rgba(m["path"], frame, m.get("alpha", "straight"), m.get("encoding", "auto"), m.get("time_offset", 0),
                          m.get("on_missing", "error"))
        if arr is None:
            cov = np.zeros((h, w))
        else:
            straight = cc.unpremultiply(arr[..., :3], arr[..., 3])
            plane = cc.mask_from(np.concatenate([cc.srgb_encode(straight), arr[..., 3:4]], -1), m.get("channel", "auto"))
            cov = np.clip(place(plane[..., None].repeat(4, -1), offset if space == "layer" else (0, 0), canvas_hw)[..., 0], 0, 1)
    else:
        raise ValueError("mask.kind must be rect, ellipse, wipe or image")
    if m.get("invert"):
        cov = 1 - cov
    return cov * float(value_at(m.get("amount", 1), frame, "mask.amount"))


# ---------------------------------------------------------------- blending
def _overlay(cb, cs):
    return np.where(cb <= 0.5, 2 * cb * cs, 1 - 2 * (1 - cb) * (1 - cs))


SEPARABLE = {"multiply": lambda cb, cs: cb * cs, "screen": lambda cb, cs: cb + cs - cb * cs, "overlay": _overlay,
             "darken": np.minimum, "lighten": np.maximum, "difference": lambda cb, cs: np.abs(cb - cs)}


def blend_over(src, bd, mode="normal", space="linear"):
    """src and bd are HxWx4 associated linear RGBA. Normal is Porter-Duff over. A separable mode B mixes colours as
    co = cs as (1 - ab) + cb ab (1 - as) + as ab B(cb, cs) on straight colours (the W3C compositing formula); B runs
    in linear light or on encoded values (hosts that blend code values) according to space. add is plus-lighter."""
    sa, ba = src[..., 3:4], bd[..., 3:4]
    if mode == "normal":
        if space == "encoded":
            # a host that mixes code values: associated colour is built from encoded straight colour, then decoded again
            se = cc.srgb_encode(cc.unpremultiply(src[..., :3], src[..., 3])) * sa
            be = cc.srgb_encode(cc.unpremultiply(bd[..., :3], bd[..., 3])) * ba
            mixed_e = se + be * (1 - sa)
            out_a = sa + ba * (1 - sa)
            straight = cc.srgb_decode(np.where(out_a > 1e-9, mixed_e / np.maximum(out_a, 1e-9), 0.0))
            return np.concatenate([straight * out_a, out_a], axis=-1)
        return src + bd * (1 - sa)
    if mode == "add":
        out = src + bd
        out[..., 3:4] = np.minimum(out[..., 3:4], 1.0)
        return out
    if mode not in SEPARABLE:
        raise ValueError(f"blend must be one of {list(BLEND_MODES)}")
    cs = cc.unpremultiply(src[..., :3], src[..., 3])
    cb = cc.unpremultiply(bd[..., :3], bd[..., 3])
    if space == "encoded":
        mixed = cc.srgb_decode(SEPARABLE[mode](cc.srgb_encode(cb), cc.srgb_encode(cs)))
    elif space == "linear":
        mixed = SEPARABLE[mode](cb, cs)
    else:
        raise ValueError("space must be linear or encoded")
    rgb = src[..., :3] * (1 - ba) + bd[..., :3] * (1 - sa) + sa * ba * mixed
    return np.concatenate([rgb, sa + ba * (1 - sa)], axis=-1)


def luma_of(rgba):
    straight = cc.unpremultiply(rgba[..., :3], rgba[..., 3])
    return cc.srgb_encode(straight) @ cc.LUMA_709 * rgba[..., 3]


# ---------------------------------------------------------------- stack
def evaluate_layers(spec, frame, source, canvas_hw):
    """Every layer placed on the canvas with its mask, matte and opacity applied. Returns a list of dicts."""
    evald, by_name = [], {}
    for i, layer in enumerate(spec["layers"]):
        name = str(layer.get("name", f"layer{i + 1}"))
        if name in by_name:
            raise ValueError(f"duplicate layer name {name!r}")
        mode = layer.get("blend", "normal")
        if mode not in BLEND_MODES:
            raise ValueError(f"layer {name}: blend must be one of {list(BLEND_MODES)}")
        offset = value_at(layer.get("offset", [0, 0]), frame, name + ".offset")
        arr = source.rgba(layer["path"], frame, layer.get("alpha", "straight"), layer.get("encoding", "auto"),
                          layer.get("time_offset", 0), layer.get("on_missing", "error"))
        if arr is None:
            placed = np.zeros(canvas_hw + (4,))
        else:
            placed = place(arr, offset, canvas_hw)
        item = {"name": name, "mode": mode, "offset": [float(offset[0]), float(offset[1])], "visible": layer.get("visible", True),
                "matte": layer.get("matte"), "raw": placed, "mask_cov": None}
        if layer.get("mask"):
            item["mask_cov"] = mask_coverage(layer["mask"], frame, canvas_hw, offset, source)
        item["opacity"] = float(value_at(layer.get("opacity", 1.0), frame, name + ".opacity"))
        evald.append(item)
        by_name[name] = item
    for item in evald:
        rgba = item["raw"]
        if item["mask_cov"] is not None:
            rgba = rgba * item["mask_cov"][..., None]
        m = item["matte"]
        item["matte_plane"] = None
        if m:
            ref = by_name.get(m.get("layer"))
            if ref is None:
                raise ValueError(f"layer {item['name']}: matte names unknown layer {m.get('layer')!r}")
            use = m.get("use", "alpha")
            plane = ref["raw"][..., 3] if use == "alpha" else luma_of(ref["raw"]) if use == "luma" else None
            if plane is None:
                raise ValueError("matte.use must be alpha or luma")
            plane = np.clip(1 - plane if m.get("invert") else plane, 0, 1)
            item["matte_plane"] = plane
            rgba = rgba * plane[..., None]
        item["rgba"] = rgba * item["opacity"]
    return evald


def background_canvas(spec, frame, source, canvas_hw):
    bg = spec.get("background")
    if not bg:
        return np.zeros(canvas_hw + (4,)), False
    if "colour" in bg:
        rgb, a = parse_hex(bg["colour"])
        lin = cc.srgb_decode(np.asarray(rgb))
        canvas = np.zeros(canvas_hw + (4,))
        canvas[..., :3] = lin * a
        canvas[..., 3] = a
        return canvas, a >= 1.0
    arr = source.rgba(bg["path"], frame, bg.get("alpha", "straight"), bg.get("encoding", "auto"), bg.get("time_offset", 0),
                      bg.get("on_missing", "error"))
    return place(arr, (0, 0), canvas_hw), bool(arr[..., 3].min() >= 1.0)


def composite_stack(evald, base, order, space):
    out = base.copy()
    for idx in order:
        if evald[idx]["visible"]:
            out = blend_over(evald[idx]["rgba"], out, evald[idx]["mode"], space)
    return out


def save_comp(path, rgba, bits, force, sources, opaque):
    a = np.clip(rgba[..., 3], 0, 1)
    if bits == "float":
        write_image(path, rgba, force=force, sources=sources)
        return 0.0
    straight = cc.srgb_encode(cc.unpremultiply(rgba[..., :3], a))
    array = straight if opaque else np.concatenate([straight, a[..., None]], -1)
    clipped = float(np.mean((array < 0) | (array > 1)))
    write_image(path, array, bits=16 if bits == "16" else 8, force=force, sources=sources)
    return clipped


def parse_frame_range(text, spec):
    if text:
        m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", str(text))
        if not m:
            raise ValueError("--frames must be N or FIRST-LAST")
        a = int(m.group(1))
        return list(range(a, int(m.group(2) or a) + 1))
    fr = spec.get("frames")
    if fr:
        return list(range(int(fr[0]), int(fr[1]) + 1))
    return [1]


def parse_orders(text, names):
    n = len(names)
    base = list(range(n))
    if text == "adjacent":
        out = []
        for i in range(n - 1):
            o = base.copy()
            o[i], o[i + 1] = o[i + 1], o[i]
            out.append(o)
        return out
    if text == "reverse":
        return [base[::-1]]
    out = []
    for part in text.split(";"):
        order = [names.index(x.strip()) for x in part.split(",") if x.strip()]
        if sorted(order) != base:
            raise ValueError(f"order {part!r} must name every layer exactly once: {names}")
        out.append(order)
    return out


def display_codes(rgba):
    return np.concatenate([cc.srgb_encode(np.clip(rgba[..., :3], 0, None)) * 255.0, rgba[..., 3:4] * 255.0], -1)


def cmd_stack(args):
    from _schema_check import require_valid
    spec = load_json(args.stack)
    require_valid(spec, "layer-render-manifest.schema.json")
    base_dir = Path(args.stack).resolve().parent
    source = Source(base_dir)
    if not spec.get("layers"):
        raise ValueError("the stack lists no layers")
    space = spec.get("space", "linear")
    frames = parse_frame_range(args.frames, spec)
    canvas = spec.get("canvas")
    findings, per_frame = [], []
    out_dir = Path(args.out_dir) if args.out_dir else None
    for frame in frames:
        if canvas:
            hw = (int(canvas[1]), int(canvas[0]))
        else:
            first = source.rgba(spec["layers"][0]["path"], frame, spec["layers"][0].get("alpha", "straight"),
                                spec["layers"][0].get("encoding", "auto"), spec["layers"][0].get("time_offset", 0))
            hw = first.shape[:2]
        evald = evaluate_layers(spec, frame, source, hw)
        base, opaque = background_canvas(spec, frame, source, hw)
        order = list(range(len(evald)))
        final = composite_stack(evald, base, order, space)
        info = {"frame": frame, "layers": [{
            "name": e["name"], "blend": e["mode"], "offset": [round(v, 4) for v in e["offset"]], "opacity": round(e["opacity"], 4),
            **({"mask_mean_coverage": round(float(e["mask_cov"].mean()), 5),
                "mask_partial_pixels": int(np.sum((e["mask_cov"] > 0.02) & (e["mask_cov"] < 0.98))),
                "mask_box": _bbox(e["mask_cov"] > 0.5)} if e["mask_cov"] is not None else {}),
            **({"matte_from": e["matte"]["layer"]} if e["matte"] else {})} for e in evald]}
        if out_dir is not None:
            sources = [source.path(l["path"], frame, l.get("time_offset", 0)) for l in spec["layers"] if l.get("path")]
            name = out_dir / f"{args.prefix}{frame:04d}{'.npy' if args.bits == 'float' else '.png'}"
            info["clipped_fraction"] = round(save_comp(name, final, args.bits, args.force, sources, opaque), 6)
            info["output"] = str(name)
            if args.save_masks:
                for e in evald:
                    if e["mask_cov"] is not None:
                        write_image(out_dir / f"mask_{e['name']}_{frame:04d}.png", e["mask_cov"][..., None].repeat(3, -1), bits=8,
                                    force=args.force)
        per_frame.append(info)
        if info.get("clipped_fraction", 0) > 0:
            findings.append(finding("WARN", "clipped", "values above 1 were clipped by the PNG write; use --bits float to keep "
                                    "scene-linear light", frame=frame, fraction=info["clipped_fraction"]))
        if args.compare_order and frame == frames[0]:
            order_report = compare_orders(evald, base, args.compare_order, space)
            findings += order_report.pop("findings")
            if args.sheet:
                panels = order_report.pop("_panels")
                write_image(args.sheet, cc.hstack_sheet(panels, gap=6), force=args.force)
            else:
                order_report.pop("_panels")
    report = {"tool": TOOL, "operation": "stack", "space": space, "frames": [f["frame"] for f in per_frame],
              "per_frame": per_frame[:200], "findings": findings}
    if args.compare_order:
        report["order_test"] = order_report
    report["status"] = overall(findings)
    return report


def _bbox(mask):
    ys, xs = np.nonzero(mask)
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None


def compare_orders(evald, base, text, space):
    names = [e["name"] for e in evald]
    reference = composite_stack(evald, base, list(range(len(evald))), space)
    ref_codes = display_codes(reference)
    rows, panels, findings = [], [], []
    panels.append(_panel(reference))
    for order in parse_orders(text, names):
        other = composite_stack(evald, base, order, space)
        d = np.abs(display_codes(other) - ref_codes)
        row = {"order": [names[i] for i in order], "max_code_difference": round(float(d.max()), 3),
               "share_of_pixels_over_1_code": round(float(np.mean(d.max(-1) > 1.0)), 5),
               "max_linear_difference": round(float(np.abs(other - reference).max()), 6)}
        rows.append(row)
        if len(panels) <= 2:
            panels += [_panel(other), np.clip(d[..., :3].max(-1, keepdims=True).repeat(3, -1) / 255.0 * 8, 0, 1)]
        if row["max_code_difference"] > 1.0:
            findings.append(finding("WARN", "order-matters", "the result changes with layer order: these layers do not commute "
                                    "(normal blending of partial alpha, masks and mattes, or non-normal blend modes); keep the "
                                    "order you chose on purpose", order=row["order"], max_code=row["max_code_difference"]))
    return {"orders": rows, "reference": names, "findings": findings, "_panels": panels,
            "verdict": "order matters" if findings else "the compared orders give the same image"}


def _panel(rgba):
    bg = cc.checkerboard(rgba.shape[0], rgba.shape[1], 8)
    lin_bg = cc.srgb_decode(bg)
    return cc.srgb_encode(np.clip(rgba[..., :3] + lin_bg * (1 - rgba[..., 3:4]), 0, 1))


# ---------------------------------------------------------------- light wrap
def cmd_light_wrap(args):
    fg = load_rgba(args.fg, args.fg_alpha, args.encoding)
    bg = load_rgba(args.bg, args.bg_alpha, args.encoding)
    if fg.shape != bg.shape:
        raise ValueError(f"foreground {fg.shape[:2]} and background {bg.shape[:2]} sizes must match; place the layer first")
    radius = finite(args.radius, "radius", 0.5)
    blur = finite(args.blur, "blur", 0.0)
    amount = finite(args.amount, "amount", 0.0)
    a = np.clip(fg[..., 3], 0, 1)
    inner = np.clip(2.0 * a * (1.0 - cc.gaussian(a, radius / 2.0)), 0, 1)        # 1 at a hard edge, falling to 0 inside
    bg_blur = cc.gaussian(bg, blur) if blur > 0 else bg
    add = bg_blur[..., :3] * (inner * amount)[..., None]          # associated light: scales with the background's own coverage
    if args.mode == "screen":
        rgb = fg[..., :3] + add * (1 - np.clip(fg[..., :3], 0, 1))
    else:
        rgb = fg[..., :3] + add
    out = np.concatenate([rgb, fg[..., 3:4]], -1)
    import alpha_composite as ac
    info = ac.save_layer(args.out, out[..., :3], out[..., 3], "straight", "srgb", 8 if args.bits == "8" else 16, args.force,
                         [args.fg, args.bg])
    lum_add = add @ cc.LUMA_709
    touched = float(np.mean(lum_add > 1 / 255.0 / 12.92))
    over_path = None
    if args.over:
        comp = out + bg * (1 - out[..., 3:4])
        ac.save_layer(args.over, comp[..., :3], comp[..., 3], "straight", "srgb", 8 if args.bits == "8" else 16, args.force,
                      [args.fg, args.bg])
        over_path = args.over
    findings = []
    if lum_add.max() > 0.5:
        findings.append(finding("WARN", "bright-halo", "the wrap adds a strong halo; lower --amount or --blur, or soften the "
                                "background it samples", max_added_luminance=round(float(lum_add.max()), 4)))
    if (a < 0.98).sum() == 0 and (a > 0.02).sum() == a.size:
        findings.append(finding("WARN", "no-edge", "the foreground is fully opaque everywhere, so there is no edge to wrap"))
    findings.append(finding("PASS", "judge-on-the-plate", "judge the wrap on the real plate at speed; it should read as light "
                            "from the scene, never as a bright outline"))
    return {"tool": TOOL, "operation": "light-wrap", "output": info, "composite": over_path, "radius_px": radius, "blur_sigma_px": blur,
            "amount": amount, "mode": args.mode, "share_of_pixels_lit": round(touched, 5),
            "max_added_linear_luminance": round(float(lum_add.max()), 5), "mean_added_in_lit": round(float(lum_add[lum_add > 0].mean()) if (lum_add > 0).any() else 0.0, 6),
            "coverage_changed": False, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- matte growth
def grow_alpha(alpha, expand, shape="disc"):
    """Grey dilation (expand > 0) or erosion with a disc or square of radius |expand| pixels; a fractional radius blends
    the two nearest whole radii."""
    import mask_morphology as mm
    import scipy.ndimage as nd
    op = "dilate" if expand > 0 else "erode"
    r = abs(expand)
    lo, hi = int(math.floor(r)), int(math.ceil(r))

    def run(k):
        if k == 0:
            return alpha
        return mm.morph_op(alpha, op, mm.element(shape, k), grey=True)
    if lo == hi:
        return run(lo)
    t = r - lo
    return run(lo) * (1 - t) + run(hi) * t


def cmd_matte(args):
    fg = load_rgba(args.input, args.alpha, args.encoding)
    a0 = np.clip(fg[..., 3], 0, 1)
    expand = finite(args.expand, "expand")
    feather = finite(args.feather, "feather", 0)
    a1 = grow_alpha(a0, expand, args.shape) if expand else a0.copy()
    if feather > 0:
        a1 = cc.gaussian(a1, feather)
    a1 = np.clip(a1, 0, 1)
    straight = cc.unpremultiply(fg[..., :3], a0)
    # colour for the new ring is copied from the nearest solid foreground pixel (not diffused, which would blend different
    # colours across the ring, and not taken from empty pixels, which is black)
    from scipy.ndimage import distance_transform_edt
    solid = a0 > 0.5
    if solid.any() and not solid.all():
        _, idx = distance_transform_edt(~solid, return_indices=True)
        extended = straight[idx[0], idx[1]]
    else:
        extended = straight
    straight_out = np.where((a0 > 0.05)[..., None], straight, extended)
    out = np.concatenate([straight_out * a1[..., None], a1[..., None]], -1)
    import alpha_composite as ac
    info = ac.save_layer(args.out, out[..., :3], out[..., 3], "straight", "srgb", 8 if args.bits == "8" else 16, args.force, [args.input])
    findings = []
    if expand > 0 and a0.sum() > 0 and (a1.sum() / a0.sum()) > 1.5:
        findings.append(finding("WARN", "large-growth", "the matte area grew by more than half; check that the object still reads and "
                                "that thin gaps have not closed"))
    if expand < 0 and a1.sum() < 0.5 * a0.sum():
        findings.append(finding("WARN", "large-shrink", "the matte lost more than half its area; thin parts may have vanished"))
    findings.append(finding("PASS", "colour-extended", "colour in the grown ring is copied from the nearest solid foreground pixel, so growth adds no dark fringe"))
    return {"tool": TOOL, "operation": "matte", "output": info, "expand_px": expand, "feather_px": feather, "shape": args.shape,
            "area_before": round(float(a0.sum()), 3), "area_after": round(float(a1.sum()), 3), "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- transform and filter
def cmd_transform(args):
    import geometry_transform as gt
    fg = load_rgba(args.input, args.alpha, args.encoding)
    h, w = fg.shape[:2]
    pivot = parse_floats(args.pivot, "pivot", 2) if args.pivot else [(w - 1) / 2, (h - 1) / 2]
    shift = parse_floats(args.shift, "shift", 2)
    ops = [{"type": "scale", "x": finite(args.scale, "scale", 1e-6), "about": pivot},
           {"type": "rotate", "degrees": finite(args.rotate, "rotate"), "about": pivot},
           {"type": "translate", "x": shift[0], "y": shift[1]}]
    m = gt.compose(ops)
    scale_min = float(np.sqrt(abs(np.linalg.det(m[:2, :2]))))
    ss = gt.auto_supersample(scale_min, args.supersample)
    out = gt.render_inverse(fg, gt.homography_inverse_fn(m), (w, h), int(args.order), "transparent", ss)
    import alpha_composite as ac
    info = ac.save_layer(args.out, out[..., :3], np.clip(out[..., 3], 0, 1), "straight", "srgb", 8 if args.bits == "8" else 16, args.force,
                         [args.input])
    findings = []
    if ss > 1:
        findings.append(finding("PASS", "supersampled", f"a reduction by {scale_min:.3f} was supersampled {ss}x per axis to avoid aliasing"))
    return {"tool": TOOL, "operation": "transform", "output": info, "matrix": m.tolist(), "pivot": pivot, "supersample": ss,
            "resampling": "cubic" if int(args.order) == 3 else "bilinear", "colour_space": "associated linear light",
            "findings": findings, "status": overall(findings)}


def cmd_filter(args):
    from scipy.ndimage import median_filter
    fg = load_rgba(args.input, args.alpha, args.encoding)
    amount = finite(args.amount, "amount", 0)
    findings = []
    if args.mode == "blur":
        out = cc.gaussian(fg, amount)
    elif args.mode == "sharpen":
        pct = finite(args.percent, "percent", 0) / 100.0
        thr = finite(args.threshold, "threshold", 0)
        base = fg[..., :3]
        detail = base - cc.gaussian(base, max(amount, 0.1))
        gate = (np.abs(detail) >= thr).astype(np.float64)
        out = fg.copy()
        out[..., :3] = base + pct * detail * gate
        out[..., :3] = np.minimum(out[..., :3], out[..., 3:4] * 1.0 + 1e-9) if args.limit_to_alpha else out[..., :3]
        if np.mean(out[..., :3] < 0) > 0:
            findings.append(finding("WARN", "negative-light", "sharpening drove some colour below zero (dark halos); lower --percent "
                                    "or raise --threshold"))
    elif args.mode == "median":
        size = 2 * max(int(round(amount)), 1) + 1
        out = median_filter(fg, size=(size, size, 1), mode="nearest")
    else:
        raise ValueError("mode must be blur, sharpen or median")
    import alpha_composite as ac
    a = np.clip(out[..., 3], 0, 1)
    info = ac.save_layer(args.out, out[..., :3], a, "straight", "srgb", 8 if args.bits == "8" else 16, args.force, [args.input])
    findings.append(finding("PASS", "associated-colour", "filtered as associated linear colour, so transparent pixels add no dark "
                            "fringe; for noise reduction with detail use denoise_filters.py, for sharpening by band use frequency_ops.py"))
    return {"tool": TOOL, "operation": "filter", "mode": args.mode, "amount": amount, "output": info, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- shutter and motion blur
def shutter_times(frame, fps, angle, samples, phase="centre"):
    frame_s = 1.0 / fps
    t0 = (frame - 1) * frame_s
    width = frame_s * angle / 360.0
    start = {"centre": t0 + frame_s / 2 - width / 2, "start": t0, "end": t0 + frame_s - width}[phase]
    return {"exposure_s": width, "open_s": start, "close_s": start + width,
            "sample_times_s": [start + (i + 0.5) * width / samples for i in range(samples)]}


def cmd_shutter(args):
    fps, angle, n = finite(args.fps, "fps", 1e-6), finite(args.angle, "angle", 0.001, 720), int(args.samples)
    if n < 1:
        raise ValueError("--samples must be at least 1")
    info = shutter_times(int(args.frame), fps, angle, n, args.phase)
    report = {"tool": TOOL, "operation": "shutter", "fps": fps, "angle_degrees": angle, "frame": int(args.frame), "phase": args.phase,
              "exposure_ms": round(info["exposure_s"] * 1000, 5), "open_s": round(info["open_s"], 8), "close_s": round(info["close_s"], 8),
              "sample_times_s": [round(t, 8) for t in info["sample_times_s"]],
              "note": "sample every changing quantity (camera, transforms, deformations, particles) at these times and average in linear light"}
    findings = []
    if args.speed is not None:
        speed = finite(args.speed, "speed", 0)
        blur_px = speed * info["exposure_s"]
        need = max(2, math.ceil(round(blur_px / finite(args.step, "step", 0.1), 9)))
        report.update({"speed_px_per_s": speed, "blur_length_px": round(blur_px, 3), "step_target_px": args.step, "samples_needed": need})
        if n < need:
            findings.append(finding("WARN", "too-few-samples", "the blur will step into ghost copies; use at least the samples needed",
                                    given=n, needed=need))
    if angle > 360:
        findings.append(finding("WARN", "long-exposure", "a shutter angle above 360 degrees exposes longer than the frame"))
    report.update(findings=findings, status=overall(findings))
    return report


def weights_for(n, kind):
    if kind == "box":
        w = np.ones(n)
    elif kind == "triangle":
        x = (np.arange(n) + 0.5) / n * 2 - 1
        w = 1 - np.abs(x) + 1.0 / n
    else:
        raise ValueError("weights must be box or triangle")
    return w / w.sum()


def cmd_motion_blur(args):
    findings = []
    shutter = finite(args.shutter, "shutter", 0.001, 720) / 360.0
    if args.input:
        import geometry_transform as gt
        fg = load_rgba(args.input, args.alpha, args.encoding)
        h, w = fg.shape[:2]
        path = parse_floats(args.path, "path")
        if len(path) not in (2, 3, 4):
            raise ValueError("--path is dx,dy[,rotate_degrees[,scale]] over one frame")
        dx, dy = path[0], path[1]
        rot = path[2] if len(path) > 2 else 0.0
        sc = path[3] if len(path) > 3 else 1.0
        if sc <= 0:
            raise ValueError("path scale must be positive")
        pivot = parse_floats(args.pivot, "pivot", 2) if args.pivot else [(w - 1) / 2, (h - 1) / 2]
        corners = np.array([[0, 0], [w - 1, 0], [0, h - 1], [w - 1, h - 1]], dtype=np.float64)

        def pose(u):
            ops = [{"type": "scale", "x": sc ** u, "about": pivot}, {"type": "rotate", "degrees": rot * u, "about": pivot},
                   {"type": "translate", "x": dx * u, "y": dy * u}]
            return gt.compose(ops)
        hom = np.c_[corners, np.ones(4)].T
        # the farthest any corner travels while the shutter is open (translation, rotation and scale together)
        reach = float(np.max(np.linalg.norm((pose(shutter / 2) @ hom)[:2].T - (pose(-shutter / 2) @ hom)[:2].T, axis=1)))
        if args.samples == "auto":
            n = int(min(96, max(2, math.ceil(round(reach / finite(args.step, "step", 0.1), 9)))))
        else:
            n = int(args.samples)
            if n < 1:
                raise ValueError("--samples must be at least 1 or auto")
        wts = weights_for(n, args.weights)
        us = [((i + 0.5) / n - 0.5) * shutter for i in range(n)]
        acc = np.zeros_like(fg)
        for u, wt in zip(us, wts):
            acc += wt * gt.render_inverse(fg, gt.homography_inverse_fn(pose(u)), (w, h), 1, "transparent", 1)
        import alpha_composite as ac
        info = ac.save_layer(args.out, acc[..., :3], np.clip(acc[..., 3], 0, 1), "straight", "srgb", 8 if args.bits == "8" else 16,
                             args.force, [args.input])
        step = reach / n
        if step > 1.5:
            findings.append(finding("WARN", "stepping", "the gap between samples exceeds 1.5 px, so the blur will band into "
                                    "copies; raise --samples", step_px=round(step, 3), samples=n))
        return {"tool": TOOL, "operation": "motion-blur", "mode": "path", "output": info, "shutter_angle": shutter * 360, "samples": n,
                "blur_length_px": round(reach, 3), "step_between_samples_px": round(step, 3), "weights": args.weights,
                "colour_space": "associated linear light", "findings": findings, "status": overall(findings)}
    paths = list_frames(args.frames, args.pattern)
    s = int(args.subframes)
    if s < 1 or len(paths) % s:
        raise ValueError(f"{len(paths)} frames do not divide into groups of {s} subframes")
    k = max(1, min(s, int(round(s * shutter))))
    start = (s - k) // 2
    wts = weights_for(k, args.weights)
    out_dir = Path(args.out_dir)
    rows = []
    steps = []
    for g in range(len(paths) // s):
        group = paths[g * s + start: g * s + start + k]
        acc = None
        luma_prev = None
        for p, wt in zip(group, wts):
            arr = load_rgba(p, args.alpha, args.encoding)
            acc = arr * wt if acc is None else acc + arr * wt
            lum = arr[..., :3] @ cc.LUMA_709
            if luma_prev is not None:
                dx, dy, _ = cc.phase_correlate(luma_prev, lum)
                steps.append(math.hypot(dx, dy))
            luma_prev = lum
        import alpha_composite as ac
        name = out_dir / f"{args.prefix}{g + 1:04d}.png"
        ac.save_layer(name, acc[..., :3], np.clip(acc[..., 3], 0, 1), "straight", "srgb", 8 if args.bits == "8" else 16, args.force,
                      group)
        rows.append({"output": name.name, "subframes": [p.name for p in group]})
    step = float(np.median(steps)) if steps else 0.0
    if step > 1.5:
        findings.append(finding("WARN", "stepping", "the median shift between averaged subframes exceeds 1.5 px, so the blur bands into "
                                "copies; render more subframes per frame", step_px=round(step, 3)))
    return {"tool": TOOL, "operation": "motion-blur", "mode": "subframes", "outputs": len(rows), "per_output": rows[:100],
            "subframes_per_frame": s, "subframes_averaged": k, "effective_shutter_angle": round(360.0 * k / s, 2),
            "median_step_px": round(step, 3), "weights": args.weights, "colour_space": "associated linear light",
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- echo trails
def tint_layer(rgba, tint_lin, amount):
    straight = cc.unpremultiply(rgba[..., :3], rgba[..., 3])
    mixed = straight * (1 - amount) + tint_lin * amount
    return np.concatenate([mixed * rgba[..., 3:4], rgba[..., 3:4]], -1)


def cmd_echo(args):
    paths = list_frames(args.frames, args.pattern)
    count, spacing = int(args.count), int(args.spacing)
    if not 1 <= count <= 64:
        raise ValueError("--count must be 1..64 (history is bounded because every echo is a decoded frame)")
    if spacing < 1:
        raise ValueError("--spacing must be at least 1 frame")
    decay = finite(args.decay, "decay", 0.0, 1.0)
    tint = cc.srgb_decode(np.asarray(parse_hex(args.tint)[0])) if args.tint else None
    tamount = finite(args.tint_amount, "tint-amount", 0.0, 1.0)
    out_dir = Path(args.out_dir)
    cache = {}

    def get(i):
        if i not in cache:
            cache[i] = load_rgba(paths[i], args.alpha, args.encoding)
            for old in [k for k in cache if k < i - count * spacing - 1]:
                del cache[old]
        return cache[i]
    findings, rows, first_metrics = [], [], None
    for i in range(len(paths)):
        cur = get(i)
        echoes = []
        for k in range(1, count + 1):
            j = i - k * spacing
            if j < 0:
                break
            e = get(j) * (decay ** k)
            if tint is not None:
                e = tint_layer(e, tint, tamount)
            echoes.append(e)
        if args.mode == "over":
            canvas = np.zeros_like(cur)
            for e in reversed(echoes):
                canvas = e + canvas * (1 - e[..., 3:4])
            out = cur + canvas * (1 - cur[..., 3:4])
        elif args.mode == "add":
            out = cur + sum(echoes) if echoes else cur.copy()
            out[..., 3] = np.minimum(out[..., 3], 1.0)
        elif args.mode == "lighten":
            out = cur.copy()
            for e in echoes:
                out = np.where((e[..., :3].sum(-1) > out[..., :3].sum(-1))[..., None], np.concatenate([e[..., :3], np.maximum(e[..., 3:4], out[..., 3:4])], -1), out)
        else:
            raise ValueError("mode must be over, add or lighten")
        name = out_dir / f"{args.prefix}{i + 1:04d}.png"
        import alpha_composite as ac
        ac.save_layer(name, out[..., :3], np.clip(out[..., 3], 0, 1), "straight", "srgb", 8 if args.bits == "8" else 16, args.force,
                      [paths[i]])
        rows.append({"output": name.name, "echoes": len(echoes)})
        if first_metrics is None and len(echoes) == count and count >= 1:
            sil, e1 = cur[..., 3] > 0.5, get(i - spacing)[..., 3] > 0.5
            inter, union = float(np.sum(sil & e1)), float(np.sum(sil | e1))
            iou = inter / union if union else 1.0
            c1, c2 = _centroid(sil), _centroid(e1)
            box = _bbox(sil)
            width = max(box[2] - box[0] + 1, 1) if box else 1
            first_metrics = {"frame": i + 1, "overlap_iou_first_echo": round(iou, 4),
                             "gap_px": round(math.hypot(c1[0] - c2[0], c1[1] - c2[1]), 3), "subject_width_px": int(width)}
            first_metrics["gap_over_width"] = round(first_metrics["gap_px"] / width, 4)
    if first_metrics:
        if first_metrics["gap_over_width"] > 1.0:
            findings.append(finding("WARN", "reads-as-copies", "the first echo is more than a subject-width away, so it reads as a "
                                    "second subject and not as motion; shorten --spacing or the move", **first_metrics))
        if first_metrics["overlap_iou_first_echo"] > 0.9:
            findings.append(finding("WARN", "reads-as-blur", "the first echo almost coincides with the subject, so the trail "
                                    "adds little; widen --spacing", **first_metrics))
    else:
        findings.append(finding("WARN", "no-full-trail", "the sequence is shorter than count x spacing frames, so no frame has a "
                                "full trail"))
    if decay ** count < 0.05:
        findings.append(finding("PASS", "faint-tail", "the oldest echo is under 5 percent opacity; fewer echoes give the same look "
                                "for less work", oldest_opacity=round(decay ** count, 4)))
    return {"tool": TOOL, "operation": "echo", "frames": len(rows), "count": count, "spacing_frames": spacing, "decay": decay,
            "mode": args.mode, "warm_up_frames": count * spacing, "history_frames_decoded_at_once": count * spacing + 1,
            "first_full_trail": first_metrics, "per_frame": rows[:100], "findings": findings, "status": overall(findings)}


def _centroid(mask):
    ys, xs = np.nonzero(mask)
    return (float(xs.mean()), float(ys.mean())) if len(xs) else (0.0, 0.0)


# ---------------------------------------------------------------- loop crossfade
def curve_weights(k, kind):
    t = (np.arange(k) + 1.0) / (k + 1.0)
    if kind == "linear":
        return t, 1 - t
    if kind == "smooth":
        s = t * t * (3 - 2 * t)
        return s, 1 - s
    if kind == "equal-power":
        return np.sin(t * math.pi / 2), np.cos(t * math.pi / 2)
    raise ValueError("curve must be linear, equal-power or smooth")


def mean_abs(a, b):
    return float(np.mean(np.abs(a - b)))


def channel_std(a):
    """Mean over the colour channels of each channel's own standard deviation (the constant alpha channel and the gap
    between channel means must not dilute the contrast)."""
    return float(np.mean([a[..., c].std() for c in range(3)]))


def loop_metrics(frames, k, curve, space):
    """frames: list of HxWx3 arrays in the blend space. Returns the blended loop and its seam facts."""
    n = len(frames)
    length = n - k
    w_in, w_out = curve_weights(k, curve)
    out = list(frames[:length])
    pair_diffs, contrast = [], []
    for j in range(k):
        tail, head = frames[length + j], frames[j]
        out[j] = head * w_in[j] + tail * w_out[j]
        pair_diffs.append(mean_abs(tail, head))
        sd_src = 0.5 * (channel_std(head) + channel_std(tail))
        contrast.append(channel_std(out[j]) / sd_src if sd_src > 1e-9 else 1.0)
    return out, pair_diffs, contrast


def cmd_crossfade_loop(args):
    paths = list_frames(args.frames, args.pattern)
    n = len(paths)
    space = args.space
    frames = []
    for p in paths:
        arr = load_rgba(p, args.alpha, args.encoding)
        if space == "encoded":
            arr = np.concatenate([cc.srgb_encode(cc.unpremultiply(arr[..., :3], arr[..., 3])) * arr[..., 3:4], arr[..., 3:4]], -1)
        frames.append(arr)
    typical = float(np.median([mean_abs(frames[i], frames[i + 1]) for i in range(n - 1)])) if n > 1 else 0.0
    if args.search:
        m = re.fullmatch(r"\s*(\d+)\s*-\s*(\d+)\s*", args.search)
        if not m:
            raise ValueError("--search must be LOW-HIGH, for example 4-24")
        lo, hi = int(m.group(1)), min(int(m.group(2)), n - 2)
        candidates = range(max(1, lo), hi + 1)
    elif args.overlap:
        candidates = [int(args.overlap)]
    else:
        raise ValueError("give --overlap K or --search LOW-HIGH")
    rows = []
    for k in candidates:
        if not 1 <= k < n - 1:
            raise ValueError(f"overlap {k} must leave at least two frames of the {n}")
        out, pairs, contrast = loop_metrics(frames, k, args.curve, space)
        seam = mean_abs(out[-1], out[0])
        rows.append({"overlap": k, "cycle_frames": n - k, "seam_step": round(seam, 6), "seam_over_typical_step": round(seam / typical, 3) if typical else None,
                     "overlap_pair_difference_mean": round(float(np.mean(pairs)), 6), "contrast_ratio_min": round(float(np.min(contrast)), 4)})
    before = mean_abs(frames[-1], frames[0])
    findings = []
    best = min(rows, key=lambda r: (r["seam_over_typical_step"] if r["seam_over_typical_step"] is not None else 0, r["overlap_pair_difference_mean"]))
    chosen = rows[0] if not args.search else best
    if args.search and not args.out_dir:
        pass
    if chosen["seam_over_typical_step"] is not None and chosen["seam_over_typical_step"] > 1.5:
        findings.append(finding("WARN", "visible-seam", "the step across the loop point is still larger than the typical frame step; "
                                "lengthen the overlap or the clip is not a suitable loop", seam_over_typical_step=chosen["seam_over_typical_step"]))
    if chosen["contrast_ratio_min"] < 0.85:
        findings.append(finding("WARN", "contrast-dip", "uncorrelated texture averages to lower contrast through the overlap; try "
                                "--curve equal-power or a shorter overlap", contrast_ratio=chosen["contrast_ratio_min"]))
    if typical and chosen["overlap_pair_difference_mean"] > 6 * typical:
        findings.append(finding("WARN", "doubled-structure", "head and tail differ strongly inside the overlap, so moving structure "
                                "will ghost; a dissolve cannot repair incompatible motion", pair_difference=chosen["overlap_pair_difference_mean"]))
    written = []
    if args.out_dir:
        k = chosen["overlap"]
        out, _, _ = loop_metrics(frames, k, args.curve, space)
        import alpha_composite as ac
        for i, arr in enumerate(out):
            if space == "encoded":
                straight = cc.unpremultiply(arr[..., :3], arr[..., 3])
                arr = np.concatenate([cc.srgb_decode(straight) * arr[..., 3:4], arr[..., 3:4]], -1)
            name = Path(args.out_dir) / f"{args.prefix}{i + 1:04d}.png"
            ac.save_layer(name, arr[..., :3], np.clip(arr[..., 3], 0, 1), "straight", "srgb", 8 if args.bits == "8" else 16, args.force,
                          [paths[min(i, n - 1)]])
            written.append(name.name)
    return {"tool": TOOL, "operation": "crossfade-loop", "frames_in": n, "curve": args.curve, "blend_space": space,
            "typical_step": round(typical, 6), "seam_step_before": round(before, 6),
            "seam_over_typical_before": round(before / typical, 3) if typical else None, "candidates": rows, "chosen_overlap": chosen["overlap"],
            "frames_written": len(written), "first_written": written[0] if written else None,
            "note": "the loop is the first (frames - overlap) output frames; play it with the first frame following the last",
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- reset check
def cmd_reset_check(args):
    paths = list_frames(args.frames, args.pattern)
    i = int(args.reset_at)
    if not 1 <= i < len(paths):
        raise ValueError(f"--reset-at must be between 1 and {len(paths) - 1}: the change happens between frame i-1 and frame i")
    a, b = load_rgba(paths[i - 1], args.alpha, args.encoding), load_rgba(paths[i], args.alpha, args.encoding)
    if a.shape != b.shape:
        raise ValueError("the two frames differ in size")
    cover_path = Path(args.cover)
    if cover_path.is_dir():
        cp = list_frames(cover_path, args.cover_pattern)
        ca, cb = cp[min(i - 1, len(cp) - 1)], cp[min(i, len(cp) - 1)]
    else:
        ca = cb = cover_path
    planes = []
    for p in (ca, cb):
        arr, _ = read_image(p)
        planes.append(cc.mask_from(arr, args.cover_channel))
    covered = np.minimum(planes[0], planes[1]) >= finite(args.cover_min, "cover-min", 0, 1)
    change = np.max(np.abs(cc.srgb_encode(np.clip(a[..., :3], 0, None)) - cc.srgb_encode(np.clip(b[..., :3], 0, None))), -1)
    change = np.maximum(change, np.abs(a[..., 3] - b[..., 3]))
    changed = change > finite(args.threshold, "threshold", 0)
    leak = changed & ~covered
    findings = []
    if leak.any():
        findings.append(finding("FAIL", "reset-visible", "pixels change outside the cover: the reset shows. Fix the cover, hide more of "
                                "the frame, or restore the dependent state (shadows, reflections, trails, labels) before it is uncovered",
                                leaked_pixels=int(leak.sum()), leaked_box=_bbox(leak)))
    if not changed.any():
        findings.append(finding("WARN", "nothing-changes", "no pixel changes between these frames: this is not the reset step"))
    if args.out:
        panel = np.stack([changed.astype(float), covered.astype(float) * 0.4, np.zeros_like(change)], -1)
        panel[leak] = [1.0, 0.0, 0.0]
        write_image(args.out, panel, force=args.force)
    return {"tool": TOOL, "operation": "reset-check", "reset_between_frames": [paths[i - 1].name, paths[i].name],
            "changed_pixels": int(changed.sum()), "covered_pixels": int(covered.sum()), "leaked_pixels": int(leak.sum()),
            "leaked_share_of_changed": round(float(leak.sum() / max(changed.sum(), 1)), 5), "threshold": args.threshold,
            "map": args.out, "map_legend": "red = changed outside the cover, dark green = cover, orange = changed under the cover",
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def _soft_disc(h, w, cx, cy, r, soft=1.0):
    yy, xx = np.mgrid[0:h, 0:w]
    return np.clip((r - np.hypot(xx - cx, yy - cy)) / soft + 0.5, 0, 1)


def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    results = {}
    ns = argparse.Namespace
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        h, w = 48, 64
        # --- keyframes
        assert abs(value_at([[1, 0], [11, 10]], 6) - 5) < 1e-12 and value_at([[1, 0], [11, 10]], 99) == 10
        assert abs(value_at([[1, 0, "smooth"], [11, 10]], 3) - 10 * (0.2 ** 2 * (3 - 0.4))) < 1e-12
        assert np.allclose(value_at([[1, [0, 0]], [3, [4, 8]]], 2), [2, 4]) and np.allclose(value_at([5, 6], 1), [5, 6])
        results["keyframes"] = "PASS"
        # --- masks: a half-way wipe covers half the canvas and is a one-pixel ramp; a rect keeps a straight edge
        cov = mask_coverage({"kind": "wipe", "angle": 0, "progress": 0.5}, 1, (h, w), (0, 0), Source(tmp))
        assert abs(cov.mean() - 0.5) < 0.02 and cov[:, 0].min() == 1 and cov[:, -1].max() == 0
        rect = mask_coverage({"kind": "rect", "box": [9.5, 9.5, 29.5, 24.5]}, 1, (h, w), (0, 0), Source(tmp))
        assert abs(rect.sum() - 20 * 15) < 1e-6 and rect[12, 10] == 1 and rect[12, 9] == 0
        corner = mask_coverage({"kind": "rect", "box": [9.5, 9.5, 29.5, 24.5]}, 1, (h, w), (0, 0), Source(tmp))[9:11, 9:11]
        half = mask_coverage({"kind": "rect", "box": [10.0, 10.0, 30.0, 25.0]}, 1, (h, w), (0, 0), Source(tmp))
        assert abs(half[10, 10] - 0.25) < 1e-9 and abs(half[10, 15] - 0.5) < 1e-9, (half[10, 10], half[10, 15])        # corner pixel is a quarter covered
        ell = mask_coverage({"kind": "ellipse", "centre": [32, 24], "radii": [12, 12]}, 1, (h, w), (0, 0), Source(tmp))
        assert abs(ell.sum() - math.pi * 144) < 4, ell.sum()
        results["masks"] = {"wipe_half_mean": round(float(cov.mean()), 4), "rect_area": float(rect.sum()), "circle_area": round(float(ell.sum()), 2)}
        # --- stack: normal over on a plate equals the arithmetic; an add layer commutes; normal over does not
        plate = np.dstack([np.tile(np.linspace(0.1, 0.9, w), (h, 1))] * 3 + [np.ones((h, w))])
        red = np.dstack([np.full((h, w), 0.9), np.full((h, w), 0.1), np.full((h, w), 0.1), _soft_disc(h, w, 24, 24, 12, 3)])
        blue = np.dstack([np.full((h, w), 0.1), np.full((h, w), 0.2), np.full((h, w), 0.9), _soft_disc(h, w, 36, 24, 12, 3) * 0.7])
        for name, arr in (("plate", plate), ("red", red), ("blue", blue)):
            write_image(tmp / f"{name}.png", arr, bits=16)
        stack = {"canvas": [w, h], "layers": [
            {"name": "plate", "path": "plate.png"},
            {"name": "red", "path": "red.png"},
            {"name": "blue", "path": "blue.png", "blend": "multiply", "opacity": [[1, 1.0], [5, 0.5]]}]}
        (tmp / "stack.json").write_text(json.dumps(stack), encoding="utf-8")
        r = cmd_stack(ns(stack=tmp / "stack.json", out_dir=tmp / "comp", frames="1-5", frame=None, prefix="comp_", bits="16", save_masks=False,
                         compare_order="adjacent", sheet=str(tmp / "order.png"), force=False))
        assert r["status"] in ("PASS", "WARN") and len(r["per_frame"]) == 5 and r["per_frame"][4]["layers"][2]["opacity"] == 0.5, r
        assert r["order_test"]["verdict"] == "order matters"
        got, _ = read_image(tmp / "comp" / "comp_0001.png")
        a1 = np.clip(red[..., 3], 0, 1)[..., None]
        p_lin, r_lin = cc.srgb_decode(plate[..., :3]), cc.srgb_decode(red[..., :3])
        mid = r_lin * a1 + p_lin * (1 - a1)
        b_lin, ba = cc.srgb_decode(blue[..., :3]), blue[..., 3:4]
        want = cc.srgb_encode(mid * (1 - ba) + ba * b_lin * mid)           # multiply over an opaque backdrop: cb (1 - as) + as cb cs
        assert np.abs(got[..., :3] - want).max() < 2.5 / 65535 + 1e-4, np.abs(got[..., :3] - want).max()
        results["stack"] = {"multiply_over_plate_max_error": round(float(np.abs(got[..., :3] - want).max()), 6), "order_test": r["order_test"]["verdict"]}
        # commuting layers: two add layers give the same image in either order
        (tmp / "stack_add.json").write_text(json.dumps({"canvas": [w, h], "layers": [
            {"name": "plate", "path": "plate.png"}, {"name": "a", "path": "red.png", "blend": "add", "opacity": 0.5},
            {"name": "b", "path": "blue.png", "blend": "add", "opacity": 0.5}]}), encoding="utf-8")
        r2 = cmd_stack(ns(stack=tmp / "stack_add.json", out_dir=None, frames="1", frame=None, prefix="x_", bits="8", save_masks=False,
                          compare_order="plate,b,a", sheet=None, force=False))
        assert r2["order_test"]["verdict"].startswith("the compared orders") and r2["order_test"]["orders"][0]["max_code_difference"] < 0.51, r2["order_test"]
        results["add_commutes"] = {"max_code_difference_a_b_swapped": r2["order_test"]["orders"][0]["max_code_difference"]}
        # animated mask through the stack: wipe progress 0 hides the layer, 1 shows it
        (tmp / "stack_wipe.json").write_text(json.dumps({"canvas": [w, h], "layers": [
            {"name": "plate", "path": "plate.png"},
            {"name": "red", "path": "red.png", "mask": {"kind": "wipe", "angle": 0, "progress": [[1, 0], [3, 1]], "feather": 8}}]}), encoding="utf-8")
        r3 = cmd_stack(ns(stack=tmp / "stack_wipe.json", out_dir=tmp / "wipe", frames="1-3", frame=None, prefix="w_", bits="8", save_masks=True,
                          compare_order=None, sheet=None, force=False))
        m1 = r3["per_frame"][0]["layers"][1]["mask_mean_coverage"]
        m3 = r3["per_frame"][2]["layers"][1]["mask_mean_coverage"]
        assert m1 == 0 and m3 == 1 and (tmp / "wipe" / "mask_red_0002.png").exists()
        results["animated_mask"] = {"coverage_by_frame": [f["layers"][1]["mask_mean_coverage"] for f in r3["per_frame"]]}
        # --- light wrap: adds light only inside coverage, leaves coverage untouched
        write_image(tmp / "fg.png", np.dstack([np.full((h, w, 3), 0.2), _soft_disc(h, w, 32, 24, 14, 1.2)]), bits=16)
        write_image(tmp / "bgbright.png", np.full((h, w, 3), 0.95), bits=16)
        lw = cmd_light_wrap(ns(fg=tmp / "fg.png", bg=tmp / "bgbright.png", out=tmp / "wrapped.png", over=None, radius=6, blur=6, amount=0.6,
                               mode="add", fg_alpha="straight", bg_alpha="straight", encoding="auto", bits="16", force=False))
        wrapped, _ = read_image(tmp / "wrapped.png")
        orig, _ = read_image(tmp / "fg.png")
        assert np.abs(wrapped[..., 3] - orig[..., 3]).max() < 1e-4
        assert wrapped[24, 32 - 13, 0] > orig[24, 32 - 13, 0] + 0.05 and abs(wrapped[24, 32, 0] - orig[24, 32, 0]) < 0.01
        assert wrapped[2, 2, 0] == orig[2, 2, 0] or wrapped[2, 2, 3] == 0
        results["light_wrap"] = {"edge_gain": round(float(wrapped[24, 19, 0] - orig[24, 19, 0]), 4), "centre_change": round(float(abs(wrapped[24, 32, 0] - orig[24, 32, 0])), 5)}
        # --- matte growth: area grows, new ring takes the foreground colour, no dark fringe
        solid = np.dstack([np.full((h, w), 0.8), np.full((h, w), 0.4), np.full((h, w), 0.1), _soft_disc(h, w, 32, 24, 10, 1.0)])
        write_image(tmp / "solid.png", solid, bits=16)
        mt = cmd_matte(ns(input=tmp / "solid.png", out=tmp / "grown.png", expand=3, feather=0, shape="disc", alpha="straight", encoding="auto",
                          bits="16", force=False))
        grown, _ = read_image(tmp / "grown.png")
        assert mt["area_after"] > mt["area_before"] * 1.4
        ring = (grown[..., 3] > 0.9) & (solid[..., 3] < 0.01)
        assert ring.any() and np.abs(grown[ring][:, :3] - solid[24, 32, :3]).max() < 0.02
        results["matte"] = {"area_before": mt["area_before"], "area_after": mt["area_after"], "ring_colour_error": round(float(np.abs(grown[ring][:, :3] - solid[24, 32, :3]).max()), 5)}
        # --- transform: a quarter turn about the centre of a square keeps its coverage
        write_image(tmp / "sq.png", np.dstack([np.full((40, 40, 3), 0.5), np.pad(np.ones((20, 20)), 10)]), bits=16)
        tr = cmd_transform(ns(input=tmp / "sq.png", out=tmp / "sq_r.png", scale=1.0, rotate=90.0, shift="0,0", pivot=None, order=1,
                              supersample="auto", alpha="straight", encoding="auto", bits="16", force=False))
        rot, _ = read_image(tmp / "sq_r.png")
        assert abs(rot[..., 3].sum() - 400) < 2.0, rot[..., 3].sum()
        results["transform"] = {"rotated_area": round(float(rot[..., 3].sum()), 3)}
        # --- filter: blur of a hard-edged layer does not darken the edge colour
        fl = cmd_filter(ns(input=tmp / "solid.png", out=tmp / "blur.png", mode="blur", amount=2.0, percent=150, threshold=0.0, limit_to_alpha=False,
                           alpha="straight", encoding="auto", bits="16", force=False))
        blur, _ = read_image(tmp / "blur.png")
        edge = (blur[..., 3] > 0.3) & (blur[..., 3] < 0.7)
        assert np.abs(blur[edge][:, :3] - solid[24, 32, :3]).max() < 0.02
        results["filter"] = {"edge_colour_error": round(float(np.abs(blur[edge][:, :3] - solid[24, 32, :3]).max()), 5)}
        # --- shutter: 180 degrees at 24 fps is 1/48 s; samples centred in the interval
        sh = cmd_shutter(ns(fps=24.0, angle=180.0, samples=4, frame=1, phase="centre", speed=480.0, step=1.0))
        assert abs(sh["exposure_ms"] - 1000 / 48) < 1e-3 and sh["samples_needed"] == 10 and sh["status"] == "WARN"
        results["shutter"] = {"exposure_ms": sh["exposure_ms"], "samples_needed": sh["samples_needed"]}
        # --- motion blur along a path: a hard edge moving 8 px over a full-shutter frame becomes an 8 px ramp
        edge_img = np.zeros((16, 64, 4))
        edge_img[:, 24:40] = [1, 1, 1, 1]               # a band with margins, so nothing moves across the image border
        write_image(tmp / "edge.png", edge_img, bits=16)
        mb = cmd_motion_blur(ns(input=tmp / "edge.png", frames=None, out=tmp / "edge_b.png", out_dir=None, path="8,0", shutter=360.0, samples="auto",
                                step=0.25, pivot=None, weights="box", alpha="straight", encoding="auto", bits="16", force=False, subframes=1,
                                pattern="*.png", prefix="b_"))
        eb, _ = read_image(tmp / "edge_b.png")
        row = eb[8, :, 3]
        ramp = row[:32][(row[:32] > 0.01) & (row[:32] < 0.99)]          # the left edge: an 8 px linear ramp, widened by bilinear taps
        assert 7 <= len(ramp) <= 11 and abs(row.sum() - 16) < 0.05, (row.sum(), len(ramp), mb)
        assert mb["blur_length_px"] == 8.0 and mb["status"] == "PASS"
        results["motion_blur"] = {"blur_length_px": mb["blur_length_px"], "samples": mb["samples"], "edge_ramp_pixels": int(len(ramp))}
        # --- echo: a disc moving 10 px a frame; spacing 1 overlaps, spacing 6 reads as separate copies
        mov = tmp / "mov"
        for i in range(10):
            a = _soft_disc(30, 120, 20 + 10 * i, 15, 7, 1.0)
            write_image(mov / f"m_{i:02d}.png", np.dstack([np.full((30, 120, 3), 0.9), a]), bits=8)
        ec = cmd_echo(ns(frames=mov, pattern="*.png", out_dir=tmp / "echo", count=3, spacing=1, decay=0.5, tint="#3366ff", tint_amount=0.6,
                         mode="over", alpha="straight", encoding="auto", prefix="e_", bits="8", force=False))
        ec2 = cmd_echo(ns(frames=mov, pattern="*.png", out_dir=tmp / "echo2", count=1, spacing=3, decay=0.5, tint=None, tint_amount=0.5,
                          mode="over", alpha="straight", encoding="auto", prefix="e_", bits="8", force=False))
        assert not any(f["code"] == "reads-as-copies" for f in ec["findings"]) and any(f["code"] == "reads-as-copies" for f in ec2["findings"]), (ec, ec2)
        results["echo"] = {"spacing1_gap_over_width": ec["first_full_trail"]["gap_over_width"], "spacing3_gap_over_width": ec2["first_full_trail"]["gap_over_width"]}
        # --- crossfade loop: a slowly drifting field that does not repeat; the seam step falls under the overlap
        loop_dir = tmp / "loopsrc"
        rng = np.random.default_rng(5)
        base = cc.gaussian(rng.random((32, 32, 1)), 2.5).repeat(3, -1)
        for i in range(24):
            shifted = np.roll(base, i, axis=1) * (0.7 + 0.3 * i / 23.0)
            write_image(loop_dir / f"l_{i:02d}.png", shifted, bits=16)
        cl = cmd_crossfade_loop(ns(frames=loop_dir, pattern="*.png", out_dir=tmp / "loopout", overlap=6, search=None, curve="linear", space="linear",
                                   alpha="straight", encoding="auto", prefix="c_", bits="16", force=False))
        assert cl["frames_written"] == 18 and cl["seam_over_typical_before"] > cl["candidates"][0]["seam_over_typical_step"], cl
        results["crossfade_loop"] = {"seam_over_typical_before": cl["seam_over_typical_before"], "after": cl["candidates"][0]["seam_over_typical_step"]}
        # --- reset check: a change under a solid cover passes; the same change with the cover shifted away fails
        rs = tmp / "reset"
        for i, v in enumerate((0.2, 0.2, 0.7, 0.7)):
            img = np.full((24, 32, 3), 0.2)
            img[4:20, 4:28] = v
            write_image(rs / f"r_{i}.png", img, bits=8)
        cover = np.zeros((24, 32, 3))
        cover[2:22, 2:30] = 1.0
        write_image(tmp / "cover_ok.png", cover, bits=8)
        shifted_cover = np.zeros((24, 32, 3))
        shifted_cover[2:22, 2:16] = 1.0
        write_image(tmp / "cover_bad.png", shifted_cover, bits=8)
        ok = cmd_reset_check(ns(frames=rs, pattern="*.png", reset_at=2, cover=tmp / "cover_ok.png", cover_pattern="*.png", cover_channel="luma",
                                cover_min=0.98, threshold=0.04, out=str(tmp / "leak.png"), alpha="straight", encoding="auto", force=False))
        bad = cmd_reset_check(ns(frames=rs, pattern="*.png", reset_at=2, cover=tmp / "cover_bad.png", cover_pattern="*.png", cover_channel="luma",
                                 cover_min=0.98, threshold=0.04, out=None, alpha="straight", encoding="auto", force=False))
        assert ok["leaked_pixels"] == 0 and bad["status"] == "FAIL" and bad["leaked_pixels"] > 0
        results["reset_check"] = {"covered_leak": ok["leaked_pixels"], "uncovered_leak": bad["leaked_pixels"]}
        # --- overwrite refusal
        try:
            cmd_stack(ns(stack=tmp / "stack.json", out_dir=tmp / "comp", frames="1", frame=None, prefix="comp_", bits="16", save_masks=False,
                         compare_order=None, sheet=None, force=False))
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            results["overwrite_refused"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def add_io(p, bits_default="8"):
    p.add_argument("--alpha", default="straight", choices=["straight", "premultiplied"], help="alpha convention of the inputs")
    p.add_argument("--encoding", default="auto", choices=["auto", "srgb", "linear"], help="auto: .npy and .hdr are linear, other files sRGB")
    p.add_argument("--bits", default=bits_default, choices=["8", "16"] if bits_default else ["8", "16", "float"])
    p.add_argument("--report", help="also write the JSON report here")
    p.add_argument("--force", action="store_true", help="replace existing output files")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="operation")

    p = sub.add_parser("stack", help="keyframed layer stack with masks, mattes and blend modes")
    p.add_argument("stack", help="stack JSON")
    p.add_argument("--out-dir")
    p.add_argument("--frames", help="N or FIRST-LAST (default: the stack's frames, else 1)")
    p.add_argument("--frame", type=int, help=argparse.SUPPRESS)
    p.add_argument("--prefix", default="comp_")
    p.add_argument("--bits", default="8", choices=["8", "16", "float"])
    p.add_argument("--save-masks", action="store_true", help="write each evaluated mask per frame to inspect edges and timing")
    p.add_argument("--compare-order", help="adjacent, reverse, or orders such as 'A,B,C;C,B,A' (layer names, bottom first)")
    p.add_argument("--sheet", help="side-by-side of the compared orders and their 8x difference")
    p.add_argument("--report", help="also write the JSON report here")
    p.add_argument("--force", action="store_true", help="replace existing output files")

    p = sub.add_parser("light-wrap", help="background light spilled over the inside of a foreground edge")
    p.add_argument("--fg", required=True)
    p.add_argument("--bg", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--over", help="also write the wrapped foreground composited over the background")
    p.add_argument("--radius", type=float, default=6.0, help="how far inside the edge the wrap reaches (pixels)")
    p.add_argument("--blur", type=float, default=8.0, help="blur of the background it samples (sigma, pixels)")
    p.add_argument("--amount", type=float, default=0.35)
    p.add_argument("--mode", default="add", choices=["add", "screen"])
    p.add_argument("--fg-alpha", default="straight", choices=["straight", "premultiplied"])
    p.add_argument("--bg-alpha", default="straight", choices=["straight", "premultiplied"])
    p.add_argument("--encoding", default="auto", choices=["auto", "srgb", "linear"])
    p.add_argument("--bits", default="8", choices=["8", "16"])
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("matte", help="grow or shrink a matte and extend colour into the new ring")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--expand", type=float, default=0.0, help="pixels; negative shrinks; fractions blend neighbouring radii")
    p.add_argument("--feather", type=float, default=0.0, help="Gaussian sigma applied after growing (pixels)")
    p.add_argument("--shape", default="disc", choices=["disc", "square"])
    add_io(p)

    p = sub.add_parser("transform", help="scale, rotate and move a layer in associated linear light")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--rotate", type=float, default=0.0, help="degrees, clockwise on screen")
    p.add_argument("--shift", default="0,0", help="dx,dy pixels")
    p.add_argument("--pivot", help="x,y (default the image centre)")
    p.add_argument("--order", type=int, default=3, choices=[1, 3], help="1 bilinear, 3 cubic")
    p.add_argument("--supersample", default="auto", help="auto or 1..8")
    add_io(p)

    p = sub.add_parser("filter", help="blur, unsharp or median on associated linear colour")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--mode", required=True, choices=["blur", "sharpen", "median"])
    p.add_argument("--amount", type=float, default=1.5, help="blur or unsharp sigma, or median radius (pixels)")
    p.add_argument("--percent", type=float, default=150.0)
    p.add_argument("--threshold", type=float, default=0.0, help="detail below this linear amount is left alone")
    p.add_argument("--limit-to-alpha", action="store_true", help="keep sharpened colour from exceeding coverage")
    add_io(p)

    p = sub.add_parser("motion-blur", help="shutter integration along a path, or an average of rendered subframes")
    p.add_argument("--input")
    p.add_argument("--path", help="dx,dy[,rotate_degrees[,scale]] over one frame")
    p.add_argument("--out")
    p.add_argument("--pivot")
    p.add_argument("--samples", default="auto")
    p.add_argument("--step", type=float, default=1.0, help="target distance between samples (pixels) when --samples is auto")
    p.add_argument("--frames")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--out-dir")
    p.add_argument("--subframes", type=int, default=1, help="rendered subframes per output frame")
    p.add_argument("--prefix", default="blur_")
    p.add_argument("--shutter", type=float, default=180.0, help="angle in degrees (360 exposes the whole frame)")
    p.add_argument("--weights", default="box", choices=["box", "triangle"])
    add_io(p)

    p = sub.add_parser("shutter", help="shutter interval and sample times")
    p.add_argument("--fps", type=float, required=True)
    p.add_argument("--angle", type=float, default=180.0)
    p.add_argument("--samples", type=int, default=8)
    p.add_argument("--frame", type=int, default=1, help="1-based frame number")
    p.add_argument("--phase", default="centre", choices=["centre", "start", "end"], help="where the exposure sits in the frame")
    p.add_argument("--speed", type=float, help="subject speed (pixels per second) to size the sample count")
    p.add_argument("--step", type=float, default=1.0, help="target pixels between samples")
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("echo", help="trail of earlier states with decay and tint")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--count", type=int, default=4)
    p.add_argument("--spacing", type=int, default=2, help="frames between echoes")
    p.add_argument("--decay", type=float, default=0.55, help="opacity of the k-th echo is decay^k")
    p.add_argument("--tint", help="#rrggbb colour mixed into the echoes")
    p.add_argument("--tint-amount", type=float, default=0.5)
    p.add_argument("--mode", default="over", choices=["over", "add", "lighten"])
    p.add_argument("--prefix", default="echo_")
    add_io(p)

    p = sub.add_parser("crossfade-loop", help="close a loop seam with an overlap and dissolve")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--out-dir")
    p.add_argument("--overlap", type=int)
    p.add_argument("--search", help="LOW-HIGH overlaps to compare; the best is written when --out-dir is given")
    p.add_argument("--curve", default="linear", choices=["linear", "equal-power", "smooth"])
    p.add_argument("--space", default="linear", choices=["linear", "encoded"])
    p.add_argument("--prefix", default="loop_")
    add_io(p)

    p = sub.add_parser("reset-check", help="confirm a reset is hidden behind its cover")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--reset-at", type=int, required=True, help="index of the first frame after the reset (0-based)")
    p.add_argument("--cover", required=True, help="cover mask image or folder of masks, one per frame")
    p.add_argument("--cover-pattern", default="*.png")
    p.add_argument("--cover-channel", default="auto", help="alpha, luma, red, green, blue or auto")
    p.add_argument("--cover-min", type=float, default=0.98, help="coverage that counts as solid")
    p.add_argument("--threshold", type=float, default=0.04, help="change in encoded value that counts as a visible change")
    p.add_argument("--out", help="leak map image")
    p.add_argument("--alpha", default="straight", choices=["straight", "premultiplied"])
    p.add_argument("--encoding", default="auto", choices=["auto", "srgb", "linear"])
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")
    return parser


DISPATCH = {"stack": cmd_stack, "light-wrap": cmd_light_wrap, "matte": cmd_matte, "transform": cmd_transform, "filter": cmd_filter,
            "motion-blur": cmd_motion_blur, "shutter": cmd_shutter, "echo": cmd_echo, "crossfade-loop": cmd_crossfade_loop,
            "reset-check": cmd_reset_check}


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    if not args.operation:
        parser.error("choose a subcommand or --self-test")
    gone = cc.missing("PIL", "scipy")
    if gone:
        emit_json(cc.not_run(TOOL, gone, {"operation": args.operation}))
        return 0
    try:
        if args.operation == "motion-blur":
            if bool(args.input) == bool(args.frames):
                raise ValueError("give either --input with --path and --out, or --frames with --out-dir")
            if args.input and not (args.path and args.out):
                raise ValueError("--input needs --path and --out")
            if args.frames and not args.out_dir:
                raise ValueError("--frames needs --out-dir")
        if args.operation == "stack" and args.frame:
            args.frames = str(args.frame)
        report = DISPATCH[args.operation](args)
    except (ValueError, FileExistsError, FileNotFoundError, KeyError, OSError) as exc:
        emit_json({"tool": TOOL, "operation": args.operation, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, getattr(args, "report", None), getattr(args, "force", False))
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
