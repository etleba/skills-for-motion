#!/usr/bin/env python3
"""Render seeded gradient-noise fields to PNG frames, warp an image with them, sample curl flow at points,
and measure any frame sequence for flicker, loop seams, tile seams and visible repetition.

The noise is Perlin-style gradient noise on an integer lattice with a quintic fade (continuous value, slope
and curvature). Lattice gradients come from a fixed 32-bit integer hash of (cell, seed), so a seed gives the
same field on every machine. Time is a third lattice axis: with --loop-frames the time axis wraps, and frame
N is exactly frame 0, value and slope alike. With --tile the spatial axes wrap too.

Subcommands:
  render   frames of fractal (fBm) noise: --scale cells across the width, --octaves with integer
           --lacunarity and --gain, optional --warp (domain warp in cells), --asset-id (a hashed lattice offset
           so related assets do not clone each other), --interrupt mask (white keeps variation, black holds the
           base value), --ramp colours interpolated in Oklab, 8- or 16-bit grey output, and a contact strip.
           Normalisation is fixed by the octave amplitudes, never per frame, so brightness does not pump.
  warp     displace a still image by two noise channels over time (--amplitude is the displacement scale in
           pixels; the report gives the largest displacement reached), with clamp, wrap or
           mirror borders and an optional --protect mask (white = no displacement) for landmarks and text.
  vectors  curl-noise velocity (d psi/dy, -d psi/dx) at JSON points: divergence-free flow for advection.
  measure  read a PNG sequence and report frame-to-frame correlation (flicker), the wrap step against the
           median step (loop seam), left/right and top/bottom edge steps (tile seam), the strongest
           off-centre autocorrelation peak of the first frame (cloned repetition), and with --return-window
           the late frames closest to the first (where a longer capture could be cut into a loop).

Usage:
  noise_field_render.py render --out-dir frames/ --width 256 --height 256 --frames 48 --fps 24
      [--scale 4] [--octaves 4] [--lacunarity 2] [--gain 0.5] [--seed 7] [--loop-frames 48] [--tile]
      [--time-cells 2] [--warp 0] [--asset-id rock_03] [--interrupt mask.png] [--ramp "#0b1d3a,#f2c14e"]
      [--bits 8] [--strip strip.png] [--temporal coherent|independent] [--force]
  noise_field_render.py warp --image in.png --out-dir frames/ --frames 48 --amplitude 6 [--scale 3]
      [--loop-frames 48] [--border clamp|wrap|mirror] [--protect mask.png] [--seed 3]
  noise_field_render.py vectors --input points.json [--output v.json]
  noise_field_render.py measure --frames-dir frames/ [--pattern "*.png"] [--open|--closed] [--output m.json]
  noise_field_render.py --self-test
Requires numpy and Pillow.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import (emit_json, finding, finite, hash_u64, integer, load_json, missing, not_run, overall,  # noqa: E402
                      read_image, grey_of, to_png_bytes, write_bytes, write_png)

TOOL = "noise_field_render"
M32 = 0xFFFFFFFF


# ---------------------------------------------------------------- lattice noise
def _hash32(ix, iy, iz, seed):
    """lowbias32 (Wellons) over a mix of the cell coordinates; numpy uint64 with explicit 32-bit masks."""
    import numpy as np
    u = lambda a: np.asarray(a).astype(np.int64).astype(np.uint64) & np.uint64(M32)  # noqa: E731
    h = (u(ix) * np.uint64(0x8DA6B343)) ^ (u(iy) * np.uint64(0xD8163841)) ^ (u(iz) * np.uint64(0xCB1AB31F))
    h = (h ^ np.uint64(seed & M32)) & np.uint64(M32)
    h ^= h >> np.uint64(16)
    h = (h * np.uint64(0x7FEB352D)) & np.uint64(M32)
    h ^= h >> np.uint64(15)
    h = (h * np.uint64(0x846CA68B)) & np.uint64(M32)
    h ^= h >> np.uint64(16)
    return h


GRAD3 = [(1, 1, 0), (-1, 1, 0), (1, -1, 0), (-1, -1, 0), (1, 0, 1), (-1, 0, 1), (1, 0, -1), (-1, 0, -1),
         (0, 1, 1), (0, -1, 1), (0, 1, -1), (0, -1, -1), (1, 1, 0), (-1, 1, 0), (0, -1, 1), (0, -1, -1)]


def _fade(t):
    return t * t * t * (t * (t * 6 - 15) + 10)


def gradient_noise(x, y, z, seed, period=(None, None, None)):
    """Improved-Perlin gradient noise at arrays x, y, z (in cells). `period` wraps each axis (whole cells)."""
    import numpy as np
    grads = np.array(GRAD3, dtype=np.float64)
    xi, yi, zi = np.floor(x), np.floor(y), np.floor(z)
    xf, yf, zf = x - xi, y - yi, z - zi
    xi, yi, zi = xi.astype(np.int64), yi.astype(np.int64), zi.astype(np.int64)
    u, v, w = _fade(xf), _fade(yf), _fade(zf)
    total = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                cx, cy, cz = xi + dx, yi + dy, zi + dz
                if period[0]:
                    cx = np.mod(cx, period[0])
                if period[1]:
                    cy = np.mod(cy, period[1])
                if period[2]:
                    cz = np.mod(cz, period[2])
                g = grads[(_hash32(cx, cy, cz, seed) & np.uint64(15)).astype(np.int64)]
                d = g[..., 0] * (xf - dx) + g[..., 1] * (yf - dy) + g[..., 2] * (zf - dz)
                weight = (u if dx else 1 - u) * (v if dy else 1 - v) * (w if dz else 1 - w)
                total = total + weight * d
    return total


def fbm(x, y, z, seed, octaves, lacunarity, gain, period=(None, None, None), time_lacunarity=1):
    """Sum of octaves; each octave's lattice period scales with it, so periodic fields stay periodic."""
    total, amp, amps = 0.0, 1.0, 0.0
    for k in range(octaves):
        f, ft = lacunarity ** k, time_lacunarity ** k
        per = tuple(None if p is None else p * (f if i < 2 else ft) for i, p in enumerate(period))
        total = total + amp * gradient_noise(x * f, y * f, z * ft, (seed + 7919 * k) & M32, per)
        amps += amp
        amp *= gain
    return total, amps


# ---------------------------------------------------------------- colour ramps (Oklab)
def _srgb_to_linear(c):
    import numpy as np
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _linear_to_srgb(c):
    import numpy as np
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)


M1 = [[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
      [0.0883024619, 0.2817188376, 0.6299787005]]
M2 = [[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
      [0.0259040371, 0.7827717662, -0.8086757660]]


def to_oklab(rgb):
    import numpy as np
    lms = np.cbrt(_srgb_to_linear(rgb) @ np.array(M1).T)
    return lms @ np.array(M2).T


def from_oklab(lab):
    import numpy as np
    lms = lab @ np.linalg.inv(np.array(M2)).T
    return _linear_to_srgb((lms ** 3) @ np.linalg.inv(np.array(M1)).T)


def parse_ramp(text):
    import numpy as np
    stops = []
    for item in text.split(","):
        h = item.strip().lstrip("#")
        if len(h) != 6:
            raise ValueError("ramp colours must be #rrggbb separated by commas")
        stops.append([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    if len(stops) < 2:
        raise ValueError("a ramp needs at least two colours")
    return to_oklab(np.array(stops))


def apply_ramp(value, lab_stops):
    """Map 0..1 to colour by piecewise-linear interpolation in Oklab (even perceived steps)."""
    import numpy as np
    n = len(lab_stops) - 1
    pos = np.clip(value, 0, 1) * n
    i = np.minimum(np.floor(pos).astype(int), n - 1)
    f = (pos - i)[..., None]
    lab = lab_stops[i] * (1 - f) + lab_stops[i + 1] * f
    return from_oklab(lab)


# ---------------------------------------------------------------- render
def field_frames(width, height, frames, fps, scale, octaves, lacunarity, gain, seed, loop_frames, tile,
                 time_cells, warp, anchor, temporal="coherent", time_lacunarity=1):
    """Yield (index, value array in about -1..1) for each frame."""
    import numpy as np
    xs = (np.arange(width) + 0.5) / width * scale
    ys = (np.arange(height) + 0.5) / width * scale
    gx, gy = np.meshgrid(xs, ys)
    period_xy = None
    if tile:
        if abs(scale - round(scale)) > 1e-9 or abs(height / width * scale - round(height / width * scale)) > 1e-9:
            raise ValueError("--tile needs a whole number of cells across both width and height")
        period_xy = (int(round(scale)), int(round(height / width * scale)))
    zp = None
    if loop_frames:
        zp = int(time_cells)
        if zp < 1:
            raise ValueError("--time-cells must be at least 1 with --loop-frames")
    for i in range(frames):
        if temporal == "independent":
            z = np.full_like(gx, 0.5)
            s = (seed + 104729 * i) & M32                    # a fresh field every frame: the flicker case
        else:
            z = np.full_like(gx, (i % loop_frames) / loop_frames * zp if loop_frames else i / fps * time_cells)
            s = seed
        x, y = gx + anchor[0], gy + anchor[1]
        if not tile:
            pass
        period = (period_xy[0] if period_xy else None, period_xy[1] if period_xy else None, zp)
        if warp:
            wx, _ = fbm(x * 0.5, y * 0.5, z, (s + 101) & M32, 2, lacunarity, 0.5,
                        tuple(None if p is None else max(1, p // 2) if j < 2 else p for j, p in enumerate(period)))
            wy, _ = fbm(x * 0.5 + 17.3, y * 0.5 + 9.1, z, (s + 202) & M32, 2, lacunarity, 0.5,
                        tuple(None if p is None else max(1, p // 2) if j < 2 else p for j, p in enumerate(period)))
            if period_xy and (scale % 2 or (height / width * scale) % 2):
                raise ValueError("--warp with --tile needs an even number of cells on each axis")
            x, y = x + warp * wx, y + warp * wy
        value, amps = fbm(x, y, z, s, octaves, lacunarity, gain, period, time_lacunarity)
        yield i, value / amps


def cmd_render(args):
    import numpy as np
    width, height = integer(args.width, "width", 4, 8192), integer(args.height, "height", 4, 8192)
    frames = integer(args.frames, "frames", 1, 100000)
    loop = integer(args.loop_frames, "loop-frames", 2) if args.loop_frames else 0
    lac = integer(args.lacunarity, "lacunarity", 1, 8)
    anchor = (0.0, 0.0)
    if args.asset_id:
        h = hash_u64("anchor", args.asset_id)
        anchor = ((h & 0xFFFF) * 1.0 + 0.37, ((h >> 16) & 0xFFFF) * 1.0 + 0.61)
        if args.tile:
            anchor = (float(h % 1000), float((h >> 20) % 1000))         # whole cells keep the tile periodic
    interrupt = None
    if args.interrupt:
        arr, _ = read_image(args.interrupt)
        interrupt = grey_of(arr)
        if interrupt.shape != (height, width):
            raise ValueError("the interrupt mask must match the frame size")
    stops = parse_ramp(args.ramp) if args.ramp else None
    out_dir = Path(args.out_dir)
    targets = [out_dir / f"frame_{i:05d}.png" for i in range(frames)]
    if not args.force:
        clash = [str(t) for t in targets if t.exists()]
        if clash:
            raise FileExistsError(f"{len(clash)} frames already exist in {out_dir}; pass --force to replace them")
    contrast = finite(args.contrast, "contrast", 0.01, 20)
    strip_frames, written, lo, hi = [], [], 1e9, -1e9
    pick = set(np.linspace(0, frames - 1, min(frames, 8)).round().astype(int).tolist())
    for i, value in field_frames(width, height, frames, finite(args.fps, "fps", 1, 1000), finite(args.scale, "scale", 0.01),
                                 integer(args.octaves, "octaves", 1, 12), lac, finite(args.gain, "gain", 0, 1),
                                 integer(args.seed, "seed", 0), loop, args.tile, finite(args.time_cells, "time-cells", 0),
                                 finite(args.warp, "warp", 0), anchor, args.temporal):
        lo, hi = min(lo, float(value.min())), max(hi, float(value.max()))
        grey = np.clip(0.5 + 0.5 * contrast * value, 0, 1)
        if interrupt is not None:
            grey = 0.5 + (grey - 0.5) * interrupt
        image = apply_ramp(grey, stops) if stops is not None else grey
        write_png(targets[i], image, bits=16 if args.bits == 16 and stops is None else 8, force=args.force)
        written.append(str(targets[i]))
        if i in pick:
            strip_frames.append(image if image.ndim == 3 else np.repeat(image[..., None], 3, -1))
    report = {"tool": TOOL, "operation": "render", "frames_written": len(written), "out_dir": str(out_dir),
              "first": written[0], "size": [width, height], "seed": args.seed, "scale_cells": args.scale,
              "octaves": args.octaves, "lacunarity": lac, "gain": args.gain, "loop_frames": loop or None,
              "tile": bool(args.tile), "warp": args.warp, "asset_anchor_cells": list(anchor),
              "temporal": args.temporal, "value_range_seen": [lo, hi],
              "normalisation": "fixed by octave amplitudes (not per frame)",
              "ramp": "Oklab" if stops is not None else None}
    findings = []
    if loop and frames % loop:
        findings.append(finding("WARN", "partial-cycle", "frames is not a multiple of --loop-frames: the last cycle "
                                "stops early", frames=frames, loop_frames=loop))
    nyquist = width / (2.0 * args.scale * lac ** (args.octaves - 1))
    report["finest_octave_pixels_per_cell"] = 2 * nyquist
    if nyquist < 1.5:
        findings.append(finding("WARN", "octave-near-pixel-scale", "the finest octave has under three pixels per "
                                "cell and will shimmer when it moves; drop an octave or render larger and filter",
                                pixels_per_cell=2 * nyquist))
    if args.strip and strip_frames:
        strip = np.concatenate(strip_frames, axis=1)
        write_png(args.strip, strip, force=args.force)
        report["strip"] = str(args.strip)
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- warp an image
def bilinear(image, sx, sy, border):
    import numpy as np
    h, w = image.shape[:2]
    if border == "wrap":
        sx, sy = np.mod(sx, w), np.mod(sy, h)
    elif border == "mirror":
        sx = np.abs(np.mod(sx + w, 2 * w) - w)
        sy = np.abs(np.mod(sy + h, 2 * h) - h)
        sx, sy = np.clip(sx, 0, w - 1), np.clip(sy, 0, h - 1)
    else:
        sx, sy = np.clip(sx, 0, w - 1), np.clip(sy, 0, h - 1)
    x0, y0 = np.floor(sx).astype(int), np.floor(sy).astype(int)
    fx, fy = (sx - x0)[..., None], (sy - y0)[..., None]
    x1 = np.mod(x0 + 1, w) if border == "wrap" else np.minimum(x0 + 1, w - 1)
    y1 = np.mod(y0 + 1, h) if border == "wrap" else np.minimum(y0 + 1, h - 1)
    x0, y0 = np.mod(x0, w), np.mod(y0, h)
    top = image[y0, x0] * (1 - fx) + image[y0, x1] * fx
    bottom = image[y1, x0] * (1 - fx) + image[y1, x1] * fx
    return top * (1 - fy) + bottom * fy


def cmd_warp(args):
    import numpy as np
    image, info = read_image(args.image)
    h, w = image.shape[:2]
    frames = integer(args.frames, "frames", 1, 100000)
    loop = integer(args.loop_frames, "loop-frames", 2) if args.loop_frames else 0
    amp = finite(args.amplitude, "amplitude", 0, 512)
    protect = None
    if args.protect:
        arr, _ = read_image(args.protect)
        protect = grey_of(arr)
        if protect.shape != (h, w):
            raise ValueError("the protect mask must match the image size")
    out_dir = Path(args.out_dir)
    targets = [out_dir / f"frame_{i:05d}.png" for i in range(frames)]
    if not args.force and any(t.exists() for t in targets):
        raise FileExistsError(f"frames already exist in {out_dir}; pass --force to replace them")
    gy, gx = np.mgrid[0:h, 0:w].astype(np.float64)
    scale = finite(args.scale, "scale", 0.01)
    worst = 0.0
    for i in range(frames):
        z = (i % loop) / loop * 2 if loop else i / finite(args.fps, "fps", 1) * 0.5
        per = (None, None, 2 if loop else None)
        nx = (gx + 0.5) / w * scale
        ny = (gy + 0.5) / w * scale
        dx, _ = fbm(nx, ny, np.full_like(nx, z), args.seed, 3, 2, 0.5, per)
        dy, _ = fbm(nx + 31.7, ny + 11.3, np.full_like(nx, z), args.seed + 1, 3, 2, 0.5, per)
        dx, dy = dx / 1.75 * amp, dy / 1.75 * amp
        if protect is not None:
            dx, dy = dx * (1 - protect), dy * (1 - protect)
        worst = max(worst, float(np.hypot(dx, dy).max()))
        out = bilinear(image, gx + dx, gy + dy, args.border)
        write_png(targets[i], out, force=args.force, sources=[args.image])
    findings = []
    if protect is None:
        findings.append(finding("WARN", "no-protected-regions", "text, faces and landmarks warp too; pass --protect "
                                "with a mask of what must stay readable"))
    return {"tool": TOOL, "operation": "warp", "input": dict(info, path=str(args.image)), "frames_written": frames,
            "out_dir": str(out_dir), "amplitude_px": amp, "max_displacement_px": worst, "border": args.border,
            "loop_frames": loop or None, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- curl vectors
def curl_at(points, seed, scale, z=0.0, eps=1e-3):
    import numpy as np
    p = np.asarray(points, dtype=np.float64) * scale
    x, y = p[:, 0], p[:, 1]
    zz = np.full_like(x, z)
    n = lambda a, b: gradient_noise(a, b, zz, seed)  # noqa: E731
    dndy = (n(x, y + eps) - n(x, y - eps)) / (2 * eps)
    dndx = (n(x + eps, y) - n(x - eps, y)) / (2 * eps)
    return np.stack([dndy, -dndx], 1) * scale


def cmd_vectors(args):
    spec = load_json(args.input)
    pts = spec.get("points")
    if not isinstance(pts, list) or not pts:
        raise ValueError("points must be a non-empty list of [x, y]")
    pts = [[finite(a, "point"), finite(b, "point")] for a, b in pts]
    seed = integer(spec.get("seed", 0), "seed", 0)
    scale = finite(spec.get("scale", 1.0), "scale", 1e-9)
    vel = curl_at(pts, seed, scale, finite(spec.get("time", 0.0), "time"))
    return {"tool": TOOL, "operation": "vectors", "seed": seed, "scale": scale,
            "vectors": [{"p": p, "v": [float(a), float(b)]} for p, (a, b) in zip(pts, vel)],
            "note": "curl of a scalar potential has zero divergence: particles neither bunch nor thin from the "
                    "flow itself", "status": "PASS"}


# ---------------------------------------------------------------- measure
def load_sequence(folder, pattern):
    import numpy as np
    import re
    paths = sorted(Path(folder).glob(pattern),
                   key=lambda p: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.name)])
    if len(paths) < 2:
        raise ValueError("measure needs at least two frames")
    frames = []
    for p in paths:
        arr, _ = read_image(p)
        frames.append(grey_of(arr))
    if len({f.shape for f in frames}) != 1:
        raise ValueError("frames differ in size")
    return paths, np.stack(frames)


def measure_frames(stack, convention="open"):
    import numpy as np
    n = len(stack)
    temporal = [float(np.abs(stack[i + 1] - stack[i]).mean()) for i in range(n - 1)]
    spatial = float(np.abs(np.diff(stack[0], axis=1)).mean())
    def corr(a, b):
        a, b = a - a.mean(), b - b.mean()
        d = math.sqrt(float((a * a).sum() * (b * b).sum()))
        return float((a * b).sum()) / d if d > 0 else 1.0
    lag1 = [corr(stack[i], stack[i + 1]) for i in range(n - 1)]
    out = {"frames": n, "median_temporal_change": float(np.median(temporal)), "spatial_change": spatial,
           "temporal_to_spatial": float(np.median(temporal)) / spatial if spatial > 0 else None,
           "lag1_correlation": float(np.median(lag1))}
    if convention == "open":
        wrap = float(np.abs(stack[0] - stack[-1]).mean())
    else:
        wrap = float(np.abs(stack[1] - stack[-1]).mean())
    out["loop_wrap_change"] = wrap
    out["loop_wrap_to_median"] = wrap / out["median_temporal_change"] if out["median_temporal_change"] > 0 else None
    f0 = stack[0]
    inner_x = float(np.median(np.abs(np.diff(f0, axis=1)).mean(axis=0)))
    inner_y = float(np.median(np.abs(np.diff(f0, axis=0)).mean(axis=1)))
    out["tile_seam_x"] = float(np.abs(f0[:, 0] - f0[:, -1]).mean()) / inner_x if inner_x > 0 else None
    out["tile_seam_y"] = float(np.abs(f0[0] - f0[-1]).mean()) / inner_y if inner_y > 0 else None
    centred = f0 - f0.mean()
    spec = np.fft.rfft2(centred)
    acf = np.fft.irfft2(spec * np.conj(spec), s=f0.shape)
    acf = np.fft.fftshift(acf / acf.flat[0]) if acf.flat[0] != 0 else np.fft.fftshift(acf)
    h, w = f0.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(yy - h // 2, xx - w // 2)
    guard = max(4.0, min(h, w) / 16)
    masked = np.where(r > guard, acf, -np.inf)
    k = int(np.argmax(masked))
    out["repetition_peak"] = float(masked.flat[k])
    out["repetition_offset_px"] = [int(k % w - w // 2), int(k // w - h // 2)]
    return out


def return_candidates(stack, window, fps, count=3):
    """Frames in the last `window` share of the sequence closest to frame 0 (mean absolute difference)."""
    import numpy as np
    n = len(stack)
    start = max(1, int(n * (1 - window)))
    diffs = [(float(np.abs(stack[i] - stack[0]).mean()), i) for i in range(start, n)]
    return [{"frame": i, "time_s": (i / fps) if fps else None, "mismatch": d, "loop_length_frames": i}
            for d, i in sorted(diffs)[:count]]


def cmd_measure(args):
    paths, stack = load_sequence(args.frames_dir, args.pattern)
    m = measure_frames(stack, "closed" if args.closed else "open")
    if args.return_window:
        m["return_candidates"] = return_candidates(stack, finite(args.return_window, "return-window", 0.01, 0.95),
                                                   args.fps)
        m["return_note"] = ("cutting before a candidate frame makes it the next cycle's first frame; check motion "
                            "direction, speed and anything that accumulates around the cut before building the cycle")
    findings = []
    if m["lag1_correlation"] < 0.5:
        findings.append(finding("WARN", "flicker", "consecutive frames are weakly correlated: the variation is "
                                "close to independent per frame and will read as flicker or boil; drive it with "
                                "coherent time, slow it, or hold drawings for two frames if boil is wanted",
                                lag1_correlation=m["lag1_correlation"]))
    if m["loop_wrap_to_median"] is not None:
        if m["loop_wrap_to_median"] > 2.0:
            findings.append(finding("FAIL", "loop-seam", "the change across the wrap is over twice the typical frame "
                                    "change", ratio=m["loop_wrap_to_median"]))
        elif not args.closed and m["loop_wrap_change"] < 1e-6 < m["median_temporal_change"]:
            findings.append(finding("FAIL", "repeated-endpoint", "the last frame equals the first: drop it, or "
                                    "measure with --closed if that frame is removed on delivery"))
    if m["repetition_peak"] > 0.85:
        findings.append(finding("WARN", "visible-repetition", "the frame correlates strongly with a shifted copy of "
                                "itself: a tile or seed pattern repeats; add a lower octave, per-asset anchors or "
                                "authored breaks", peak=m["repetition_peak"], offset=m["repetition_offset_px"]))
    m.update(tool=TOOL, operation="measure", frames_dir=str(args.frames_dir), first=str(paths[0]),
             findings=findings, status=overall(findings))
    return m


# ---------------------------------------------------------------- self-test
def self_test():
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone, "self-test")
    import numpy as np
    import tempfile
    checks = {}
    x = np.linspace(0, 4, 97)
    a = gradient_noise(x, x * 0.7, np.zeros_like(x), 5, (4, 4, None))
    b = gradient_noise(x + 4, x * 0.7, np.zeros_like(x), 5, (4, 4, None))
    assert np.allclose(a, b)                                       # spatial period
    lattice = gradient_noise(np.arange(5.0), np.zeros(5), np.zeros(5), 5)
    assert np.allclose(lattice, 0)                                 # gradient noise is zero on lattice points
    h1 = _hash32(np.array([3, -2]), np.array([9, 9]), np.array([0, 0]), 77)
    assert [int(v) for v in h1] == [int(v) for v in _hash32(np.array([3, -2]), np.array([9, 9]), np.array([0, 0]), 77)]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        args = argparse.Namespace(width=64, height=64, frames=12, fps=12, scale=4, octaves=3, lacunarity=2,
                                  gain=0.5, seed=11, loop_frames=12, tile=True, time_cells=2, warp=0.0,
                                  asset_id=None, interrupt=None, ramp=None, bits=8, strip=str(tmp / "s.png"),
                                  temporal="coherent", contrast=1.0, out_dir=str(tmp / "a"), force=False)
        rep = cmd_render(args)
        assert rep["frames_written"] == 12
        try:
            cmd_render(args)
            raise AssertionError("overwrite was allowed")
        except FileExistsError:
            pass
        _, stack = load_sequence(tmp / "a", "*.png")
        m = measure_frames(stack)
        assert m["loop_wrap_to_median"] < 2.0 and m["tile_seam_x"] < 2.0 and m["tile_seam_y"] < 2.0
        checks["coherent_temporal_to_spatial"] = m["temporal_to_spatial"]
        args.out_dir, args.temporal, args.strip = str(tmp / "b"), "independent", None
        cmd_render(args)
        _, flick = load_sequence(tmp / "b", "*.png")
        mf = measure_frames(flick)
        assert mf["lag1_correlation"] < 0.3 < 0.7 < m["lag1_correlation"]
        checks["coherent_lag1_correlation"] = m["lag1_correlation"]
        checks["independent_lag1_correlation"] = mf["lag1_correlation"]
        big = np.tile(stack[0], (3, 3))
        assert measure_frames(np.stack([big, big]))["repetition_peak"] > 0.9
        longer = np.concatenate([stack, stack[:5]])                 # 17 frames; frame 12 equals frame 0
        assert return_candidates(longer, 0.4, 12)[0]["frame"] == 12
        args.out_dir, args.temporal, args.ramp, args.tile = str(tmp / "c"), "coherent", "#102040,#f0c050", False
        args.asset_id, args.warp = "rock_03", 0.8
        rep = cmd_render(args)
        arr, _ = read_image(tmp / "c" / "frame_00000.png")
        assert arr.shape == (64, 64, 3)
        src = np.zeros((32, 32, 3))
        src[8:24, 8:24] = 1
        write_png(tmp / "src.png", src)
        mask = np.zeros((32, 32))
        mask[12:20, 12:20] = 1
        write_png(tmp / "keep.png", mask)
        wargs = argparse.Namespace(image=str(tmp / "src.png"), out_dir=str(tmp / "w"), frames=4, loop_frames=4,
                                   amplitude=3.0, scale=3.0, border="clamp", protect=str(tmp / "keep.png"), seed=3,
                                   fps=24, force=False)
        wr = cmd_warp(wargs)
        out, _ = read_image(tmp / "w" / "frame_00002.png")
        assert np.allclose(out[14:18, 14:18], 1.0, atol=1 / 255) and wr["max_displacement_px"] > 0.5
    vel = curl_at([[0.3, 0.4], [1.7, 2.2]], 4, 1.0)
    eps = 1e-3
    div = []
    for px, py in [[0.31, 0.47], [2.2, 1.9]]:
        dvx = (curl_at([[px + eps, py]], 4, 1.0)[0, 0] - curl_at([[px - eps, py]], 4, 1.0)[0, 0]) / (2 * eps)
        dvy = (curl_at([[px, py + eps]], 4, 1.0)[0, 1] - curl_at([[px, py - eps]], 4, 1.0)[0, 1]) / (2 * eps)
        div.append(abs(dvx + dvy))
    assert max(div) < 1e-3 and vel.shape == (2, 2)
    checks["curl_divergence"] = max(div)
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("render", help="render fBm noise frames")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--width", type=int, default=256)
    p.add_argument("--height", type=int, default=256)
    p.add_argument("--frames", type=int, default=48)
    p.add_argument("--fps", type=float, default=24)
    p.add_argument("--scale", type=float, default=4.0, help="lattice cells across the width")
    p.add_argument("--octaves", type=int, default=4)
    p.add_argument("--lacunarity", type=int, default=2, help="integer frequency ratio between octaves")
    p.add_argument("--gain", type=float, default=0.5, help="amplitude ratio between octaves")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--loop-frames", type=int, default=0, help="wrap time every N frames (frame N equals frame 0)")
    p.add_argument("--time-cells", type=float, default=2.0, help="lattice cells travelled in time per loop (or per second)")
    p.add_argument("--tile", action="store_true", help="wrap space (needs whole cells across the frame)")
    p.add_argument("--warp", type=float, default=0.0, help="domain warp strength in cells")
    p.add_argument("--asset-id", help="hashed lattice offset so this asset's variation differs from its siblings")
    p.add_argument("--interrupt", help="mask: white keeps variation, black holds mid value")
    p.add_argument("--ramp", help="colours #rrggbb,#rrggbb,... interpolated in Oklab")
    p.add_argument("--contrast", type=float, default=1.0)
    p.add_argument("--bits", type=int, choices=[8, 16], default=8)
    p.add_argument("--strip", help="contact strip of up to 8 frames")
    p.add_argument("--temporal", choices=["coherent", "independent"], default="coherent",
                   help="independent draws a new field each frame (to show what flicker looks like)")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("warp", help="displace an image by noise over time")
    p.add_argument("--image", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--frames", type=int, default=48)
    p.add_argument("--fps", type=float, default=24)
    p.add_argument("--loop-frames", type=int, default=0)
    p.add_argument("--amplitude", type=float, default=4.0,
                   help="displacement scale in pixels; the field seldom reaches it, and the report gives the "
                        "largest displacement actually applied")
    p.add_argument("--scale", type=float, default=3.0)
    p.add_argument("--border", choices=["clamp", "wrap", "mirror"], default="clamp")
    p.add_argument("--protect", help="mask: white areas are not displaced")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("vectors", help="curl-noise velocity at points")
    p.add_argument("--input", required=True, help='JSON {"points": [[x, y]], "seed", "scale", "time"}')
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("measure", help="flicker, seams and repetition of a frame sequence")
    p.add_argument("--frames-dir", required=True)
    p.add_argument("--pattern", default="*.png")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--open", action="store_true", help="the frame after the last is the first (default)")
    group.add_argument("--closed", action="store_true", help="the last frame repeats the first")
    p.add_argument("--return-window", type=float, help="search this late share of the frames (e.g. 0.35) for the "
                   "frames closest to the first, to choose a loop cut")
    p.add_argument("--fps", type=float, default=0, help="frame rate, to report candidate times")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            report = self_test()
            emit_json(report)
            return 0 if report["status"] in ("PASS", "NOT RUN") else 1
        if not args.command:
            parser.error("choose render, warp, vectors or measure, or --self-test")
        gone = missing("numpy", "PIL")
        if gone:
            emit_json(not_run(TOOL, gone, args.command))
            return 0
        report = {"render": cmd_render, "warp": cmd_warp, "vectors": cmd_vectors, "measure": cmd_measure}[args.command](args)
        emit_json(report, getattr(args, "output", None), getattr(args, "force", False))
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
