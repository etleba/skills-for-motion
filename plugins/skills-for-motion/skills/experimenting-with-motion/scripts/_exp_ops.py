#!/usr/bin/env python3
"""Perturbation operators for real frames, shared by the Experimenting with Motion scripts.

Import only; this module has no command line.

Every operator takes a list of float RGB frames (h, w, 3) in 0..1, one amplitude, a seed and a parameter dict,
and returns (frames, notes). Operators are deterministic for a given seed, time-coherent where their name says
so, and never change the frame count. The amplitude is the one number that the instability probe ladders:

  boil          amplitude = RMS displacement in px of a smooth field, re-seeded every `cadence` frames
  jitter-time   amplitude = largest timing offset in frames
  registration  amplitude = colour-plate offset in px (R one way, B the other)
  scanline      amplitude = 0..1 darkness of scan lines and phosphor triads
  spectral      amplitude = strength of a coefficient edit (basis: dct dst hartley walsh slant haar)
  pyramid       amplitude = gain change of one Laplacian-pyramid band
  diffuse       amplitude = Perona-Malik iterations reached at the last frame
  warp          amplitude = peak displacement in px of a heat, liquid, signal or force field
  echo          amplitude = opacity 0..1 of the first temporal echo
  glitch        amplitude = largest horizontal band shift in px
  contour       amplitude = 0..1 share of the figure hidden behind drifting bars, with a texture inside the contour
  motion-lines  amplitude = line length in per-frame travels

The basis matrices (DCT-II, DST-II, Hartley, Walsh-Hadamard in sequency order, slant, Haar) are adapted from
animating-procedurally's basis_transforms.py, copied and retested here.
"""
from __future__ import annotations

import math

import numpy as np

from _exp_io import stream
from _exp_measure import centroid, foreground, luma

ORDER = ("boil", "jitter-time", "registration", "scanline", "spectral", "pyramid", "diffuse", "warp", "echo", "glitch",
         "contour", "motion-lines")
BASES = ("dct", "dst", "hartley", "walsh", "slant", "haar")

DEFAULTS = {
    "boil": {"lattice": 24.0, "cadence": 2, "period": 0, "protect_strength": 1.0},
    "jitter-time": {"cadence": 1, "monotonic": True},
    "registration": {"angle": 0.0, "mode": "constant", "protect_strength": 1.0},
    "scanline": {"pitch": 3, "duty": 0.5, "triad": 0.0, "persistence": 0.0, "interlace": False},
    "spectral": {"basis": "dct", "mode": "noise", "cadence": 3, "band": [0.3, 0.7], "period": 24, "block": 0},
    "pyramid": {"levels": 4, "band": 1, "period": 0},
    "diffuse": {"kappa": 0.1, "lam": 0.2, "conductance": "exp", "evolve": True},
    "warp": {"kind": "liquid", "wavelength": 48.0, "speed": 0.5, "cadence": 1, "border": "reflect", "sigma": 40.0,
             "centre": [0.5, 0.5], "landmarks": []},
    "echo": {"count": 4, "spacing": 2, "decay": 0.6, "tint": [0.0, 0.6, 1.0], "tint_mix": 0.5},
    "glitch": {"bands": 12, "max_band": 10, "channel_shift": 3, "hold": 2},
    "contour": {"texture": "stripes", "bar_height": 5, "period": 24},
    "motion-lines": {"density": 14, "life": 3, "min_speed": None},
}


# ---------------------------------------------------------------- sampling and noise
def reflect_coords(c, size):
    if size == 1:
        return np.zeros_like(c)
    p = 2.0 * (size - 1)
    c = np.abs(np.mod(c, p))
    return np.where(c > size - 1, p - c, c)


def sample(frame, xs, ys, border="reflect", fill=None):
    """Bilinear sample of frame (h, w, c) at float coordinates xs, ys (h, w)."""
    h, w = frame.shape[:2]
    outside = None
    if border == "reflect":
        xs, ys = reflect_coords(xs, w), reflect_coords(ys, h)
    else:
        if border == "fill":
            outside = (xs < 0) | (xs > w - 1) | (ys < 0) | (ys > h - 1)
        xs, ys = np.clip(xs, 0, w - 1), np.clip(ys, 0, h - 1)
    x0, y0 = np.floor(xs).astype(int), np.floor(ys).astype(int)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (xs - x0)[..., None], (ys - y0)[..., None]
    out = (frame[y0, x0] * (1 - fx) * (1 - fy) + frame[y0, x1] * fx * (1 - fy)
           + frame[y1, x0] * (1 - fx) * fy + frame[y1, x1] * fx * fy)
    if outside is not None:
        out = np.where(outside[..., None], np.asarray(fill if fill is not None else (0, 0, 0), dtype=np.float64), out)
    return out


def warp_by(frame, dx, dy, border="reflect", fill=None):
    """Output pixel (x, y) takes the frame value at (x + dx, y + dy)."""
    h, w = frame.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    return sample(frame, xx + dx, yy + dy, border, fill)


def value_noise(shape, lattice, rng):
    """Smooth unit-RMS noise: smoothstep interpolation of normal values on a lattice `lattice` px apart."""
    h, w = shape
    s = max(1.0, float(lattice))
    gh, gw = int(math.ceil(h / s)) + 3, int(math.ceil(w / s)) + 3
    g = rng.normals((gh, gw))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    gy, gx = yy / s, xx / s
    y0, x0 = np.floor(gy).astype(int), np.floor(gx).astype(int)
    fy, fx = gy - y0, gx - x0
    uy, ux = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    out = (g[y0, x0] * (1 - ux) * (1 - uy) + g[y0, x0 + 1] * ux * (1 - uy)
           + g[y0 + 1, x0] * (1 - ux) * uy + g[y0 + 1, x0 + 1] * ux * uy)
    rms = math.sqrt(float((out ** 2).mean()))
    return out / rms if rms > 1e-12 else out


def box_blur(mask, radius):
    """Soften a 0..1 mask with a separable box of the given radius (px)."""
    r = int(max(0, radius))
    if r == 0:
        return mask.astype(np.float64)
    out = mask.astype(np.float64)
    for axis in (0, 1):
        p = np.pad(out, [(r, r) if a == axis else (0, 0) for a in (0, 1)], mode="edge")
        c = np.cumsum(p, axis=axis, dtype=np.float64)
        c = np.concatenate([np.zeros_like(np.take(c, [0], axis=axis)), c], axis=axis)
        n = out.shape[axis]
        out = (np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis) - np.take(c, np.arange(0, n), axis=axis)) / (2 * r + 1)
    return out


def _protect_map(ctx, strength):
    p = ctx.get("protect")
    if p is None:
        return None
    return 1.0 - strength * box_blur(p, 3)


# ---------------------------------------------------------------- operators
def op_boil(frames, amp, seed, p, ctx):
    h, w = frames[0].shape[:2]
    cadence, period = max(1, int(p["cadence"])), int(p["period"])
    n_epochs = max(1, period // cadence) if period else None
    scale = _protect_map(ctx, p["protect_strength"])
    cache, out = {}, []
    for t, f in enumerate(frames):
        e = t // cadence
        if n_epochs:
            e %= n_epochs
        if e not in cache:
            cache[e] = (value_noise((h, w), p["lattice"], stream(seed, "boil", e, "x")),
                        value_noise((h, w), p["lattice"], stream(seed, "boil", e, "y")))
        nx, ny = cache[e]
        k = amp if scale is None else amp * scale
        out.append(warp_by(f, nx * k, ny * k, "reflect"))
    return out, {"epochs_used": len(cache), "recurs_every_frames": period or None}


def op_jitter_time(frames, amp, seed, p, ctx):
    n, cadence = len(frames), max(1, int(p["cadence"]))
    idx, held = [], 0.0
    for t in range(n):
        if t % cadence == 0:
            held = stream(seed, "jitter", t // cadence).uniform(-1.0, 1.0) * amp
        idx.append(int(min(n - 1, max(0, round(t + held)))))
    if p["monotonic"]:
        idx = list(np.maximum.accumulate(idx))
    return [frames[i] for i in idx], {"source_index": idx, "repeated": n - len(set(idx))}


def op_registration(frames, amp, seed, p, ctx):
    ang = math.radians(p["angle"])
    ux, uy = math.cos(ang), math.sin(ang)
    speed = [1.0] * len(frames)
    if p["mode"] == "speed":
        cs = [centroid(m) for m in foreground(frames, None, ctx.get("background"))[0]]
        sp = [0.0] + [0.0 if cs[i - 1] is None or cs[i] is None else math.hypot(cs[i][0] - cs[i - 1][0], cs[i][1] - cs[i - 1][1])
                      for i in range(1, len(cs))]
        top = max(sp) if sp else 0.0
        speed = [s / top if top > 0 else 0.0 for s in sp]
    keep = ctx.get("protect")
    out = []
    for t, f in enumerate(frames):
        o = amp * speed[t]
        g = f.copy()
        g[..., 0] = warp_by(f[..., :1], np.full(f.shape[:2], -o * ux), np.full(f.shape[:2], -o * uy), "clamp")[..., 0]
        g[..., 2] = warp_by(f[..., 2:], np.full(f.shape[:2], o * ux), np.full(f.shape[:2], o * uy), "clamp")[..., 0]
        if keep is not None:
            m = (keep > 0)[..., None] * p["protect_strength"]
            g = g * (1 - m) + f * m
        out.append(g)
    return out, {"offset_px_max": amp * max(speed)}


def op_scanline(frames, amp, seed, p, ctx):
    h, w = frames[0].shape[:2]
    pitch = max(2, int(p["pitch"]))
    rows = (np.arange(h) % pitch) >= int(round(pitch * (1 - p["duty"])))
    out, prev = [], None
    for t, f in enumerate(frames):
        m = np.ones((h, 1, 1))
        m[rows] = 1 - amp
        if p["interlace"]:
            other = (np.arange(h) % 2) == (t % 2)
            m[other] *= 1 - 0.5 * amp
        g = f * m
        if p["triad"] > 0:
            tri = np.ones((1, w, 3))
            for c in range(3):
                tri[0, (np.arange(w) % 3) != c, c] = 1 - p["triad"] * amp
            g = g * tri
        if p["persistence"] > 0 and prev is not None:
            g = np.maximum(g, p["persistence"] * prev)
        prev = g
        out.append(g)
    notes = {"line_pitch_px": pitch}
    if pitch < 2.5:
        notes["warning"] = "scan lines this fine alias at the output size; check the delivered sampling"
    return out, notes


def _sylvester(n):
    h = np.array([[1.0]])
    while h.shape[0] < n:
        h = np.block([[h, h], [h, -h]])
    return h


def _slant(n):
    s = np.array([[1.0, 1.0], [1.0, -1.0]]) / np.sqrt(2.0)
    size = 2
    while size < n:
        size *= 2
        half = size // 2
        a = np.sqrt(3.0 * size * size / (4.0 * (size * size - 1)))
        b = np.sqrt((size * size - 4.0) / (4.0 * (size * size - 1)))
        m = np.zeros((size, size))
        m[0, 0] = m[0, half] = 1
        m[1, 0], m[1, 1], m[1, half], m[1, half + 1] = a, b, -a, b
        m[half, 1], m[half, half + 1] = 1, -1
        m[half + 1, 0], m[half + 1, 1], m[half + 1, half], m[half + 1, half + 1] = -b, a, b, a
        for i in range(2, half):
            m[i, i] = m[i, half + i] = 1
            m[half + i, i], m[half + i, half + i] = 1, -1
        s = (m @ np.block([[s, np.zeros_like(s)], [np.zeros_like(s), s]])) / np.sqrt(2.0)
    return s


def basis_matrix(kind, n):
    """Orthonormal n x n analysis matrix: coefficients = M @ x, x = M.T @ coefficients."""
    k = np.arange(n)[:, None].astype(np.float64)
    m = np.arange(n)[None, :].astype(np.float64)
    if kind == "dct":
        out = np.sqrt(2.0 / n) * np.cos(np.pi * (2 * m + 1) * k / (2 * n))
        out[0] /= np.sqrt(2.0)
        return out
    if kind == "dst":
        out = np.sqrt(2.0 / n) * np.sin(np.pi * (2 * m + 1) * (k + 1) / (2 * n))
        out[-1] /= np.sqrt(2.0)
        return out
    if kind == "hartley":
        return (np.cos(2 * np.pi * k * m / n) + np.sin(2 * np.pi * k * m / n)) / np.sqrt(n)
    if n & (n - 1):
        raise ValueError(f"the {kind} basis needs a power-of-two size, got {n}")
    if kind == "walsh":
        h = _sylvester(n) / np.sqrt(n)
        changes = (np.diff(np.sign(h), axis=1) != 0).sum(axis=1)
        return h[np.argsort(changes, kind="stable")]
    if kind == "slant":
        return _slant(n)
    if kind == "haar":
        h = np.array([[1.0]])
        while h.shape[0] < n:
            size = h.shape[0]
            h = np.vstack([np.kron(h, [1.0, 1.0]), np.kron(np.eye(size), [1.0, -1.0])]) / np.sqrt(2.0)
        return h
    raise ValueError("basis must be " + ", ".join(BASES))


def frequency_index(kind, n):
    k = np.arange(n, dtype=np.float64)
    if kind == "hartley":
        return np.minimum(k, n - k) / max(n / 2.0, 1.0)
    return k / max(n - 1, 1)


def pad_for(plane, kind, block=0):
    h, w = plane.shape
    if block:
        return np.pad(plane, ((0, -h % block), (0, -w % block)), mode="reflect")
    if kind in ("walsh", "slant", "haar"):
        return np.pad(plane, ((0, (1 << (h - 1).bit_length()) - h), (0, (1 << (w - 1).bit_length()) - w)), mode="reflect")
    return plane


def forward(plane, kind, block=0):
    """(coefficients, padded shape, frequency map 0..1) for a plane; block 0 transforms the whole plane."""
    padded = pad_for(plane, kind, block)
    if block:
        m = basis_matrix(kind, block)
        tiles = padded.reshape(padded.shape[0] // block, block, padded.shape[1] // block, block).transpose(0, 2, 1, 3)
        coefs = m @ tiles @ m.T
        f = np.maximum(frequency_index(kind, block)[:, None], frequency_index(kind, block)[None, :])
        return coefs, padded.shape, np.broadcast_to(f, coefs.shape)
    mr, mc = basis_matrix(kind, padded.shape[0]), basis_matrix(kind, padded.shape[1])
    f = np.maximum(frequency_index(kind, padded.shape[0])[:, None], frequency_index(kind, padded.shape[1])[None, :])
    return mr @ padded @ mc.T, padded.shape, f


def inverse(coefs, kind, shape, block=0):
    if block:
        m = basis_matrix(kind, block)
        return (m.T @ coefs @ m).transpose(0, 2, 1, 3).reshape(shape)
    return basis_matrix(kind, shape[0]).T @ coefs @ basis_matrix(kind, shape[1])


def edit_coefficients(coefs, freq, mode, amp, t, p, rng):
    """Return edited coefficients. Modes: noise (random gain on every coefficient), lowpass and highpass (cut a
    share `amp` of the frequency range), quantise (step amp x the largest magnitude), shimmer (oscillate the
    gain of the band by amp), keep (drop the weakest share `amp` of coefficients)."""
    mode = p["mode"]
    if mode == "noise":
        return coefs * (1.0 + amp * rng.normals(coefs.shape))
    if mode == "lowpass":
        return coefs * (freq <= 1.0 - amp)
    if mode == "highpass":
        return coefs * (freq >= amp)
    if mode == "quantise":
        step = amp * float(np.abs(coefs).max())
        return coefs if step <= 0 else np.round(coefs / step) * step
    if mode == "shimmer":
        lo, hi = p["band"]
        gain = 1.0 + amp * math.sin(2 * math.pi * t / max(1, p["period"]))
        return np.where((freq >= lo) & (freq <= hi), coefs * gain, coefs)
    if mode == "keep":
        mag = np.abs(coefs).ravel()
        cut = np.quantile(mag, min(1.0, max(0.0, amp)))
        return coefs * (np.abs(coefs) >= cut)
    raise ValueError("spectral mode must be noise, lowpass, highpass, quantise, shimmer or keep")


def op_spectral(frames, amp, seed, p, ctx):
    kind, block = p["basis"], int(p["block"])
    cadence = max(1, int(p["cadence"]))
    out, cache = [], {}
    for t, f in enumerate(frames):
        lum = luma(f)
        coefs, shape, freq = forward(lum, kind, block)
        e = t // cadence
        rng = stream(seed, "spectral", e)
        edited = edit_coefficients(coefs, freq, p["mode"], amp, t, p, rng)
        new = inverse(edited, kind, shape, block)[:lum.shape[0], :lum.shape[1]]
        out.append(np.clip(f + (new - lum)[..., None], 0, 1))
    return out, {"basis": kind, "block": block, "mode": p["mode"], "edits_luma_only": True}


def _binomial(a):
    k = np.array([1, 4, 6, 4, 1], dtype=np.float64) / 16.0
    h, w = a.shape[:2]
    pad = [(2, 2), (2, 2)] + [(0, 0)] * (a.ndim - 2)
    q = np.pad(a, pad, mode="reflect")
    t = sum(k[i] * q[:, i:i + w] for i in range(5))
    return sum(k[i] * t[i:i + h] for i in range(5))


def pyr_down(a):
    return _binomial(a)[::2, ::2]


def pyr_up(a, shape):
    up = np.zeros((shape[0], shape[1]) + a.shape[2:])
    up[::2, ::2] = a[:(shape[0] + 1) // 2, :(shape[1] + 1) // 2]
    return _binomial(up) * 4.0


def laplacian_pyramid(a, levels):
    gauss = [a]
    for _ in range(levels):
        gauss.append(pyr_down(gauss[-1]))
    bands = [gauss[i] - pyr_up(gauss[i + 1], gauss[i].shape) for i in range(levels)]
    return bands, gauss[-1]


def rebuild_pyramid(bands, base):
    a = base
    for band in reversed(bands):
        a = pyr_up(a, band.shape) + band
    return a


def op_pyramid(frames, amp, seed, p, ctx):
    levels = int(min(p["levels"], max(1, int(math.log2(min(frames[0].shape[:2]))) - 2)))
    band = min(int(p["band"]), levels - 1)
    out = []
    for t, f in enumerate(frames):
        bands, base = laplacian_pyramid(f, levels)
        gain = 1.0 + amp * (math.sin(2 * math.pi * t / p["period"]) if p["period"] else 1.0)
        bands[band] = bands[band] * gain
        out.append(np.clip(rebuild_pyramid(bands, base), 0, 1))
    return out, {"levels": levels, "band": band, "band_0_is_finest": True}


def diffuse_once(a, kappa, lam, conductance="exp", guide=None):
    """One Perona-Malik step with four neighbours and reflecting borders. The conductance comes from the
    gradients of `guide` (default the channel mean), so colour channels diffuse together and edges stay joined."""
    g = a.mean(axis=-1) if guide is None else guide
    def nb(x):
        n = np.vstack([x[:1], x[:-1]]) - x
        s = np.vstack([x[1:], x[-1:]]) - x
        e = np.hstack([x[:, 1:], x[:, -1:]]) - x
        w = np.hstack([x[:, :1], x[:, :-1]]) - x
        return n, s, e, w
    gn, gs, ge, gw = nb(g)
    def c(d):
        return np.exp(-(d / kappa) ** 2) if conductance == "exp" else 1.0 / (1.0 + (d / kappa) ** 2)
    out = a.copy()
    for ch in range(a.shape[-1]):
        dn, ds, de, dw = nb(a[..., ch])
        out[..., ch] = a[..., ch] + lam * (c(gn) * dn + c(gs) * ds + c(ge) * de + c(gw) * dw)
    return out


def op_diffuse(frames, amp, seed, p, ctx):
    n = len(frames)
    out = []
    for t, f in enumerate(frames):
        iterations = int(round(amp * ((t + 1) / n if p["evolve"] else 1.0)))
        a = f
        for _ in range(iterations):
            a = diffuse_once(a, p["kappa"], min(0.25, p["lam"]), p["conductance"], guide=None)
        out.append(a)
    return out, {"iterations_last": int(round(amp)), "lambda": min(0.25, p["lam"]), "kappa": p["kappa"]}


def op_warp(frames, amp, seed, p, ctx):
    h, w = frames[0].shape[:2]
    kind, fps = p["kind"], ctx.get("fps", 24.0)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    fill = ctx.get("bg_colour")
    out, peaks = [], []
    cx, cy = p["centre"][0] * w, p["centre"][1] * h
    cache = {}
    for t, f in enumerate(frames):
        if kind == "heat":
            dx = amp * np.sin(2 * np.pi * (yy / p["wavelength"] - p["speed"] * t / fps))
            dy = np.zeros_like(dx)
        elif kind == "liquid":
            e = t // max(1, int(p["cadence"]))
            if e not in cache:
                cache[e] = (value_noise((h, w), p["wavelength"], stream(seed, "warp", e, "x")),
                            value_noise((h, w), p["wavelength"], stream(seed, "warp", e, "y")))
            dx, dy = cache[e][0] * amp, cache[e][1] * amp
        elif kind == "signal":
            band = max(2, int(p["wavelength"] // 4))
            rows = stream(seed, "warp-signal", t // max(1, int(p["cadence"]))).normals((h // band + 2,))
            dx = (np.repeat(rows, band)[:h] * amp)[:, None] * np.ones((1, w))
            dy = np.zeros_like(dx)
        elif kind == "force":
            r2 = (xx - cx) ** 2 + (yy - cy) ** 2
            pulse = math.sin(math.pi * min(1.0, t / max(1, len(frames) - 1)))
            falloff = np.exp(-r2 / (2 * p["sigma"] ** 2)) * pulse * amp
            r = np.sqrt(r2) + 1e-9
            dx, dy = (xx - cx) / r * falloff, (yy - cy) / r * falloff
        else:
            raise ValueError("warp kind must be heat, liquid, signal or force")
        out.append(warp_by(f, dx, dy, p["border"], fill))
        marks = [math.hypot(float(dx[min(h - 1, int(round(y))), min(w - 1, int(round(x)))]),
                            float(dy[min(h - 1, int(round(y))), min(w - 1, int(round(x)))])) for x, y in p["landmarks"]]
        peaks.append(max(marks) if marks else 0.0)
    notes = {"kind": kind, "border": p["border"], "peak_displacement_px": amp}
    if p["landmarks"]:
        notes["landmark_displacement_px_max"] = max(peaks)
    return out, notes


def op_echo(frames, amp, seed, p, ctx):
    masks, bg = foreground(frames, None, ctx.get("background"))
    tint = np.asarray(p["tint"], dtype=np.float64)
    out = []
    for t, f in enumerate(frames):
        g = f.copy()
        for k in range(int(p["count"]), 0, -1):
            src = max(0, t - k * int(p["spacing"]))
            if src == t:
                continue
            alpha = amp * p["decay"] ** (k - 1)
            m = (masks[src] & ~masks[t])[..., None]
            colour = (1 - p["tint_mix"]) * frames[src] + p["tint_mix"] * tint[None, None, :]
            g = g * (1 - alpha * m) + colour * alpha * m
        out.append(g)
    return out, {"echo_ages_frames": [k * int(p["spacing"]) for k in range(1, int(p["count"]) + 1)]}


def glitch_frame(frame, rng, shift, bands, max_band, channel_shift):
    """Seeded glitch of one frame: horizontal band shifts, then red and blue plates moved apart."""
    h, w = frame.shape[:2]
    out = frame.copy()
    for _ in range(int(bands)):
        y = rng.below(h)
        bh = 1 + rng.below(max(1, int(max_band)))
        dx = rng.below(2 * int(shift) + 1) - int(shift)
        y1 = min(h, y + bh)
        band = frame[y:y1]
        x0, x1 = max(0, dx), min(w, w + dx)
        out[y:y1, x0:x1] = band[:, x0 - dx:x1 - dx]
    cs = int(channel_shift)
    if cs:
        g = out.copy()
        g[..., 0] = 0
        g[..., 2] = 0
        if cs > 0:
            g[:, cs:, 0] = out[:, :w - cs, 0]
            g[:, :w - cs, 2] = out[:, cs:, 2]
        else:
            g[:, :cs, 0] = out[:, -cs:, 0]
            g[:, -cs:, 2] = out[:, :cs, 2]
        out = g
    return out


def op_glitch(frames, amp, seed, p, ctx):
    out, hold = [], max(1, int(p["hold"]))
    for t, f in enumerate(frames):
        rng = stream(seed, "glitch", t // hold)
        out.append(glitch_frame(f, rng, amp, p["bands"], p["max_band"], p["channel_shift"] if amp > 0 else 0))
    return out, {"re_seeded_every_frames": hold}


def op_contour(frames, amp, seed, p, ctx):
    masks, bg = foreground(frames, None, ctx.get("background"))
    h, w = frames[0].shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    out = []
    bh = max(1, int(p["bar_height"]))
    for t, f in enumerate(frames):
        phase = t / max(1, p["period"])
        if p["texture"] == "stripes":
            tex = 0.5 + 0.5 * np.sin(2 * np.pi * (xx + yy) / 10.0 + 2 * np.pi * phase)
            tex = np.stack([0.15 + 0.8 * tex, 0.25 + 0.5 * (1 - tex), 0.6 - 0.4 * tex], axis=-1)
        else:
            tex = np.stack([value_noise((h, w), 6.0, stream(seed, "contour", t, c)) * 0.2 + 0.5 for c in range(3)], axis=-1)
        g = np.where(masks[t][..., None], tex, f)
        if amp > 0 and masks[t].any():
            ys = np.where(masks[t].any(axis=1))[0]
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            rows = np.arange(h)
            cyc = bh * 2
            slot = ((rows - y0 + int(phase * cyc * 3)) % cyc) < (cyc * amp)
            bars = slot[:, None] & ((rows >= y0) & (rows < y1))[:, None]
            g = np.where(bars[..., None] & masks[t][..., None], bg, g)
        out.append(g)
    return out, {"texture": p["texture"], "hidden_share_target": amp}


def op_motion_lines(frames, amp, seed, p, ctx):
    from PIL import Image, ImageDraw
    masks, bg = foreground(frames, None, ctx.get("background"))
    cs = [centroid(m) for m in masks]
    h, w = frames[0].shape[:2]
    vel = [(0.0, 0.0)]
    for i in range(1, len(cs)):
        a, b = cs[i - 1], cs[i]
        vel.append((0.0, 0.0) if a is None or b is None else (b[0] - a[0], b[1] - a[1]))
    ink = 1.0 if float(luma(bg).mean()) < 0.5 else 0.0
    out = []
    for t, f in enumerate(frames):
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        for k in range(int(p["life"])):
            s = t - k
            if s < 1 or cs[s] is None:
                continue
            vx, vy = vel[s]
            speed = math.hypot(vx, vy)
            if speed < (p["min_speed"] if p["min_speed"] is not None else 0.003 * math.hypot(w, h)):
                continue
            ys, xs = np.nonzero(masks[s])
            cx, cy = cs[s]
            behind = ((xs - cx) * vx + (ys - cy) * vy) < 0
            if not behind.any():
                continue
            pool = np.nonzero(behind)[0]
            rng = stream(seed, "lines", s)
            alpha = int(255 * (1 - k / max(1, int(p["life"]))) * 0.9)
            for _ in range(int(p["density"])):
                j = pool[rng.below(len(pool))]
                x0, y0 = float(xs[j]), float(ys[j])
                length = amp * speed
                draw.line([(x0, y0), (x0 - vx / speed * length, y0 - vy / speed * length)],
                          fill=(int(255 * ink),) * 3 + (alpha,), width=1)
        lay = np.asarray(layer, dtype=np.float64) / 255.0
        g = f * (1 - lay[..., 3:4]) + lay[..., :3] * lay[..., 3:4]
        g = np.where(masks[t][..., None], f, g)
        out.append(g)
    return out, {"line_life_frames": int(p["life"]), "drawn_under_subject": True}


# ---------------------------------------------------------------- rough scenes
def _canvas(size, bg, ss):
    from PIL import Image
    return Image.new("RGB", (size[0] * ss, size[1] * ss), tuple(int(round(c * 255)) for c in bg))


def _finish(image, size):
    from PIL import Image
    if image.size != tuple(size):
        image = image.resize(tuple(size), Image.LANCZOS)
    return np.asarray(image, dtype=np.float64) / 255.0


def _rgb255(c):
    return tuple(int(round(v * 255)) for v in c)


def scene_sketch(n, size, p):
    """A dot driven by two coupled oscillators along its own traced path (Lissajous), one loop in n frames."""
    from PIL import ImageDraw
    vw, vh = p["width"], p["height"]
    k = size[0] / vw
    ss = 3
    pts = [(p["cx"] + p["ax"] * math.sin(2 * math.pi * (p["fx"] * i / (p["samples"] - 1) + p["phase_x"])),
            p["cy"] + p["ay"] * math.sin(2 * math.pi * (p["fy"] * i / (p["samples"] - 1) + p["phase_y"])))
           for i in range(p["samples"])]
    base = _canvas(size, p["bg"], ss)
    d = ImageDraw.Draw(base)
    d.line([(x * k * ss, y * k * ss) for x, y in pts], fill=_rgb255(p["stroke"]), width=max(1, int(round(p["stroke_width"] * k * ss))))
    frames = []
    for t in range(n):
        u = t / n
        x = p["cx"] + p["ax"] * math.sin(2 * math.pi * (p["fx"] * u + p["phase_x"]))
        y = p["cy"] + p["ay"] * math.sin(2 * math.pi * (p["fy"] * u + p["phase_y"]))
        img = base.copy()
        r = p["dot"] * k * ss
        ImageDraw.Draw(img).ellipse([x * k * ss - r, y * k * ss - r, x * k * ss + r, y * k * ss + r], fill=_rgb255(p["dot_fill"]))
        frames.append(_finish(img, size))
    return frames


def scene_phase(n, size, p):
    """Several sine lines at evenly spread phases, drifting by one full phase step per loop; opacity 1/count."""
    from PIL import ImageDraw
    vw, vh = p["width"], p["height"]
    k = size[0] / vw
    ss = 2
    frames = []
    xs = np.linspace(0, vw, 2 * vw)
    for t in range(n):
        acc = np.zeros((size[1], size[0], 3))
        for i in range(p["count"]):
            ph = 2 * math.pi * (i / p["count"] + t / n / p["count"])
            img = _canvas(size, p["bg"], ss)
            ys = vh / 2 + p["amplitude"] * np.sin(2 * math.pi * p["cycles"] * xs / vw + ph)
            ImageDraw.Draw(img).line([(x * k * ss, y * k * ss) for x, y in zip(xs, ys)], fill=_rgb255(p["stroke"]), width=ss)
            acc += (1.0 / p["count"]) * _finish(img, size)
        frames.append(np.clip(acc, 0, 1))
    return frames


def scene_poke(n, size, p):
    """A disc that compresses, overshoots and settles (key times 0, .18, .58, 1), repeating each n frames."""
    from PIL import ImageDraw
    vw, vh = p["width"], p["height"]
    k = size[0] / vw
    ss = 3
    keys_t, keys_v = [0.0, 0.18, 0.58, 1.0], [1.0, p["compress"], p["overshoot"], 1.0]
    frames = []
    for t in range(n):
        s = float(np.interp(t / n, keys_t, keys_v))
        img = _canvas(size, p["bg"], ss)
        r = p["radius"] * s * k * ss
        cx, cy = vw / 2 * k * ss, vh / 2 * k * ss
        ImageDraw.Draw(img).ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgb255(p["fill"]))
        frames.append(_finish(img, size))
    return frames


def _affine_inverse(m):
    return np.linalg.inv(np.vstack([m, [0, 0, 1]]))[:2]


def scene_transform_study(n, size, p):
    """Four panels (translate, rotate, scale, skew) each easing from rest to its transform and back."""
    from PIL import Image, ImageDraw
    cw, ch = p["cell_w"], p["cell_h"]
    k = size[0] / (4 * cw)
    ss = 2
    frames = []
    for t in range(n):
        prog = 0.5 - 0.5 * math.cos(2 * math.pi * t / n)
        panel = []
        for name in ("translate", "rotate", "scale", "skew"):
            if name == "translate":
                m = np.array([[1, 0, p["travel"] * prog], [0, 1, 0]], dtype=np.float64)
            elif name == "rotate":
                a = math.radians(p["rotation"] * prog)
                m = np.array([[math.cos(a), -math.sin(a), 60 - 60 * math.cos(a) + 60 * math.sin(a)],
                              [math.sin(a), math.cos(a), 60 - 60 * math.sin(a) - 60 * math.cos(a)]])
            elif name == "scale":
                s = 1 + (p["scale"] - 1) * prog
                m = np.array([[s, 0, 60 - 60 * s], [0, s, 60 - 60 * s]])
            else:
                m = np.array([[1, math.tan(math.radians(p["skew"] * prog)), 0], [0, 1, 0]])
            cell = Image.new("RGB", (int(cw * k * ss), int(ch * k * ss)), _rgb255(p["bg"]))
            sprite = Image.new("RGB", cell.size, _rgb255(p["bg"]))
            ImageDraw.Draw(sprite).rounded_rectangle([20 * k * ss, 30 * k * ss, 100 * k * ss, 90 * k * ss], radius=12 * k * ss,
                                                    fill=_rgb255(p["fill"]))
            inv = _affine_inverse(m)
            scale_m = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float64)
            # PIL maps output to input in pixel units; convert the unit-space inverse to pixel space.
            s_px = k * ss
            A = np.array([[inv[0, 0], inv[0, 1], inv[0, 2] * s_px], [inv[1, 0], inv[1, 1], inv[1, 2] * s_px]])
            cell = sprite.transform(sprite.size, Image.AFFINE, tuple(A.ravel()), resample=Image.BICUBIC, fillcolor=_rgb255(p["bg"]))
            panel.append(np.asarray(cell.resize((int(cw * k), int(ch * k)), Image.LANCZOS), dtype=np.float64) / 255.0)
        row = np.concatenate(panel, axis=1)
        frames.append(row[:size[1], :size[0]] if row.shape[:2] >= (size[1], size[0]) else
                      np.pad(row, ((0, size[1] - row.shape[0]), (0, size[0] - row.shape[1]), (0, 0)), mode="edge"))
    return frames


SCENE_DEFAULTS = {
    "sketch": {"width": 640, "height": 360, "cx": 320.0, "cy": 180.0, "ax": 220.0, "ay": 120.0, "fx": 1.0, "fy": 2.0,
               "phase_x": 0.0, "phase_y": 0.25, "samples": 240, "stroke": (0.27, 0.27, 0.27), "stroke_width": 1.0,
               "dot": 6.0, "dot_fill": (0.07, 0.07, 0.07), "bg": (1.0, 1.0, 1.0)},
    "phase": {"count": 12, "cycles": 3.0, "amplitude": 72.0, "width": 640, "height": 360, "stroke": (0.0, 0.0, 0.0),
              "bg": (1.0, 1.0, 1.0)},
    "poke": {"width": 180, "height": 180, "radius": 36.0, "compress": 0.82, "overshoot": 1.08, "fill": (0.07, 0.09, 0.15),
             "bg": (1.0, 1.0, 1.0)},
    "transform-study": {"travel": 24.0, "rotation": 24.0, "scale": 1.18, "skew": 18.0, "cell_w": 140, "cell_h": 130,
                        "fill": (0.07, 0.09, 0.15), "bg": (1.0, 1.0, 1.0)},
}
SCENES = {"sketch": scene_sketch, "phase": scene_phase, "poke": scene_poke, "transform-study": scene_transform_study}


def render_scene(kind, n, size=None, **overrides):
    """Render n frames of a rough scene (the same models the builder writes as SVG). size defaults to the
    scene's own viewBox."""
    p = dict(SCENE_DEFAULTS[kind])
    for k, v in overrides.items():
        if k not in p:
            raise ValueError(f"scene {kind} has no parameter {k!r}")
        p[k] = v
    if size is None:
        size = (p["cell_w"] * 4, p["cell_h"]) if kind == "transform-study" else (int(p["width"]), int(p["height"]))
    return SCENES[kind](int(n), (int(size[0]), int(size[1])), p)


OPERATORS = {"boil": op_boil, "jitter-time": op_jitter_time, "registration": op_registration, "scanline": op_scanline,
             "spectral": op_spectral, "pyramid": op_pyramid, "diffuse": op_diffuse, "warp": op_warp, "echo": op_echo,
             "glitch": op_glitch, "contour": op_contour, "motion-lines": op_motion_lines}


def apply_operator(name, frames, amplitude, seed=0, params=None, protect=None, fps=24.0, bg_colour=None, background=None):
    """Apply one named operator. `protect` is a boolean mask (h, w) of pixels to spare where the operator
    supports it. Returns (frames, notes)."""
    if name not in OPERATORS:
        raise ValueError("operator must be one of: " + ", ".join(ORDER))
    p = dict(DEFAULTS[name])
    for k, v in (params or {}).items():
        if k not in p:
            raise ValueError(f"{name} has no parameter {k!r}; it has: {', '.join(sorted(p))}")
        p[k] = v
    ctx = {"protect": None if protect is None else np.asarray(protect, dtype=np.float64), "fps": fps, "bg_colour": bg_colour, "background": background}
    frames = [np.asarray(f, dtype=np.float64) for f in frames]
    amplitude = float(amplitude)
    if name in ("scanline", "echo", "contour") or (name == "spectral" and p["mode"] in ("lowpass", "highpass", "keep")):
        amplitude = min(1.0, max(0.0, amplitude))      # these amplitudes are shares of something
    out, notes = OPERATORS[name](frames, amplitude, int(seed), p, ctx)
    return [np.clip(f, 0.0, 1.0) for f in out], notes
