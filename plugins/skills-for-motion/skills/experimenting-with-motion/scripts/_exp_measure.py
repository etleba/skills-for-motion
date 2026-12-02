#!/usr/bin/env python3
"""Measurements on rendered frame sequences, shared by the Experimenting with Motion scripts.

Import only; this module has no command line.

What is measured, and what it is not:
- foreground: pixels that differ from a background model (the per-pixel temporal median unless one is given).
  A subject that never moves is part of the median and is not found; give a background to override it.
- signature: per-frame motion energy, changed area, foreground area and centroid, speed, mean luma, plus event
  times (first change, peak, settle) and holds. These describe the pictures, not whether the motion reads well.
- structure and appearance distances: structure compares timing, speed, path and size profiles; appearance
  compares colour and edge statistics. Two variants that differ only in appearance have a structure distance
  near zero, which is how a palette swap is told from a different mechanism.
- invariant report: how much of a base sequence survives in a perturbed one (silhouette overlap, edge
  structure, path drift, event timing shift, luma drift), and how the perturbation itself behaves (size,
  temporal coherence, cadence, spatial coherence, concentration in a protected area).
- flash screen: the WCAG 2.2 general and red flash definitions on every pixel, as a screening proxy only.
"""
from __future__ import annotations

import math

import numpy as np

from _exp_io import luma

WHITE_UV = (0.1978, 0.4683)
FIELD_AREA_CSS_PX = 341 * 256
FLASH_AREA_LIMIT = 0.25 * FIELD_AREA_CSS_PX


# ---------------------------------------------------------------- foreground and signature
def stack(frames):
    return np.stack([np.asarray(f, dtype=np.float32) for f in frames])


def background_model(frames, background=None):
    """Per-pixel background: the temporal median, or the first frame when there are fewer than three, or a
    supplied colour (3 numbers) or image array."""
    if background is not None:
        bg = np.asarray(background, dtype=np.float32)
        if bg.ndim == 1:
            return np.broadcast_to(bg, frames[0].shape).copy()
        return bg
    if len(frames) < 3:
        return np.asarray(frames[0], dtype=np.float32).copy()
    step = max(1, len(frames) // 16)          # the median of 16 evenly spread frames is as good a background as that of all of them
    return np.median(stack(frames[::step]), axis=0)


def otsu_threshold(values, bins=64, low=0.04, high=0.5):
    """Otsu's threshold of values in 0..1, clipped to [low, high]; 0.08 when the values show no two classes."""
    v = np.asarray(values, dtype=np.float64).ravel()
    if v.size == 0 or float(v.max()) < low:
        return 0.08
    hist, edges = np.histogram(v, bins=bins, range=(0.0, 1.0))
    p = hist / hist.sum()
    centres = (edges[:-1] + edges[1:]) / 2
    w, mu = np.cumsum(p), np.cumsum(p * centres)
    between = (mu[-1] * w - mu) ** 2 / (w * (1 - w) + 1e-12)
    # With two well-separated classes the between-class variance is flat across the gap: take its middle,
    # which is the threshold least disturbed by noise on either side.
    plateau = np.nonzero(between >= between.max() * 0.999)[0]
    return float(min(high, max(low, edges[(int(plateau[0]) + int(plateau[-1])) // 2 + 1])))


def foreground_threshold(frames, background=None):
    """The automatic foreground threshold: Otsu on the difference from the background over all frames."""
    bg = background_model(frames, background)
    step = max(1, len(frames) // 12)
    diffs = np.concatenate([np.abs(np.asarray(f, dtype=np.float32) - bg).max(axis=-1).ravel()[::7] for f in frames[::step]])
    return otsu_threshold(diffs)


def foreground(frames, threshold=None, background=None):
    """Boolean foreground masks and the background model. threshold None picks one automatically (Otsu)."""
    bg = background_model(frames, background)
    if threshold is None:
        threshold = foreground_threshold(frames, background)
    masks = [np.abs(np.asarray(f, dtype=np.float32) - bg).max(axis=-1) > threshold for f in frames]
    return masks, bg


def centroid(mask_or_weight, weight=None):
    """Centroid (x, y) in pixels of a boolean mask or a weight image; None when empty."""
    w = mask_or_weight.astype(np.float64) if weight is None else weight
    total = w.sum()
    if total <= 1e-12:
        return None
    h, wd = w.shape
    ys, xs = np.mgrid[0:h, 0:wd]
    return float((w * xs).sum() / total), float((w * ys).sum() / total)


def dilate(mask, reach):
    """Grow a boolean mask by `reach` px in the horizontal and vertical directions (a square structuring element)."""
    m = np.asarray(mask, dtype=bool)
    for axis in (0, 1):
        out = m.copy()
        for s in range(1, reach + 1):
            lo = [slice(None), slice(None)]
            hi = [slice(None), slice(None)]
            lo[axis], hi[axis] = slice(s, None), slice(None, -s)
            out[tuple(hi)] |= m[tuple(lo)]
            out[tuple(lo)] |= m[tuple(hi)]
        m = out
    return m


def runs(flags, minimum=1):
    """(start, length) of runs of True in a sequence."""
    out, start = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and start is None:
            start = i
        if not f and start is not None:
            if i - start >= minimum:
                out.append((start, i - start))
            start = None
    return out


def signature(frames, fps, change_threshold=0.02, fg_threshold=None, background=None):
    """Motion signature of a sequence; see the module docstring for the limits of each number."""
    n = len(frames)
    h, w = frames[0].shape[:2]
    diag = math.hypot(w, h)
    lum = [luma(f) for f in frames]
    energy, area, cpath = [0.0], [0.0], [None]
    for i in range(1, n):
        d = np.abs(lum[i] - lum[i - 1])
        energy.append(float(d.mean()))
        area.append(float((d > change_threshold).mean()))
        cpath.append(centroid(d * (d > change_threshold)))
    masks, bg = foreground(frames, fg_threshold, background)
    fg_area = [float(m.mean()) for m in masks]
    fg_c = [centroid(m) for m in masks]
    speed = [0.0]
    for i in range(1, n):
        a, b = fg_c[i - 1], fg_c[i]
        speed.append(0.0 if a is None or b is None else math.hypot(b[0] - a[0], b[1] - a[1]) / diag * fps)
    mean_luma = [float(l.mean()) for l in lum]
    peak_e = max(energy) if n > 1 else 0.0
    moving = [e > 0.1 * peak_e for e in energy] if peak_e > 0 else [False] * n
    idx = [i for i, m in enumerate(moving) if m]
    quiet = [e <= 0.02 * peak_e for e in energy] if peak_e > 0 else [True] * n
    peak_speed = max(speed) if speed else 0.0
    return {
        "frames": n, "fps": fps, "size": [w, h], "diag_px": diag,
        "energy": energy, "changed_area": area, "fg_area": fg_area,
        "fg_centroid": [None if c is None else [c[0] / w, c[1] / h] for c in fg_c],
        "speed_diag_per_s": speed, "mean_luma": mean_luma,
        "mean_colour": [float(v) for v in np.mean([f.reshape(-1, 3).mean(axis=0) for f in frames], axis=0)],
        "events": {
            "first_change_s": None if not idx else idx[0] / fps,
            "peak_s": None if peak_e <= 0 else int(np.argmax(energy)) / fps,
            "peak_speed_s": None if peak_speed <= 0 else int(np.argmax(speed)) / fps,
            # the time-weighted mean of the energy: stable where several near-equal peaks make the argmax jump
            "energy_centroid_s": None if peak_e <= 0 else float(np.dot(np.arange(n), energy) / sum(energy)) / fps,
            "settle_s": None if not idx else idx[-1] / fps,
            "duration_s": n / fps,
            "moving_s": len(idx) / fps,
            "holds": [{"start_s": s / fps, "length_s": l / fps} for s, l in runs(quiet, 2)],
        },
        "_bg": bg,
    }


def resample(values, k):
    v = np.array([0.0 if x is None or (isinstance(x, float) and math.isnan(x)) else x for x in values], dtype=np.float64)
    if len(v) == 1:
        return np.full(k, v[0])
    return np.interp(np.linspace(0, len(v) - 1, k), np.arange(len(v)), v)


def _norm(v):
    m = np.max(np.abs(v))
    return v / m if m > 1e-12 else v


def structure_vector(sig, k=32):
    """Components of the structure signature, each resampled to k points over normalised time."""
    cx = [0.5 if c is None else c[0] for c in sig["fg_centroid"]]
    cy = [0.5 if c is None else c[1] for c in sig["fg_centroid"]]
    return {"timing": _norm(resample(sig["energy"], k)), "speed": _norm(resample(sig["speed_diag_per_s"], k)),
            "path_x": resample(cx, k), "path_y": resample(cy, k), "size": _norm(resample(sig["fg_area"], k))}


def structure_distance(a, b, k=32):
    """RMS difference of the structure components (0 identical, about 1 very different), their parts, and the
    log duration ratio. Signatures from `signature`."""
    va, vb = structure_vector(a, k), structure_vector(b, k)
    parts = {name: float(np.sqrt(np.mean((va[name] - vb[name]) ** 2))) for name in va}
    ratio = abs(math.log(max(a["events"]["duration_s"], 1e-9) / max(b["events"]["duration_s"], 1e-9)))
    total = float(np.sqrt(np.mean(np.square(list(parts.values()) + [min(1.0, 0.5 * ratio)]))))
    return {"distance": total, "parts": parts, "duration_log_ratio": ratio}


def edge_density(frame):
    g = luma(frame)
    gx, gy = np.abs(np.diff(g, axis=1)).mean(), np.abs(np.diff(g, axis=0)).mean()
    return float(gx + gy)


def appearance_vector(frames, sig):
    masks, _ = foreground(frames)
    bg = sig["_bg"]
    fg_pixels = np.concatenate([f[m] for f, m in zip(frames, masks) if m.any()] or [np.zeros((0, 3))])
    fg_colour = fg_pixels.mean(axis=0) if len(fg_pixels) else np.zeros(3)
    return np.concatenate([bg.reshape(-1, 3).mean(axis=0), fg_colour,
                           [np.mean([edge_density(f) for f in frames]) * 4.0, float(np.std(sig["mean_luma"])) * 4.0]])


def appearance_distance(frames_a, sig_a, frames_b, sig_b):
    va, vb = appearance_vector(frames_a, sig_a), appearance_vector(frames_b, sig_b)
    return float(np.sqrt(np.mean((va - vb) ** 2)))


def summary_metrics(frames, fps, sig=None):
    """Scalar measurements of a sequence, the scores other scripts rank and analyse. `sig` may be passed to
    avoid measuring twice."""
    sig = sig or signature(frames, fps)
    ev = sig["events"]
    pts = [c for c in sig["fg_centroid"] if c is not None]
    w, h = sig["size"]
    path = sum(math.hypot((q[0] - p[0]) * w, (q[1] - p[1]) * h) for p, q in zip(pts, pts[1:])) / sig["diag_px"]
    fl = flash_screen(frames, fps)
    return {"motion_energy_mean": float(np.mean(sig["energy"])), "moving_s": ev["moving_s"], "duration_s": ev["duration_s"],
            "peak_speed_diag_per_s": float(max(sig["speed_diag_per_s"])), "path_length_diag": path,
            "settle_s": ev["settle_s"] if ev["settle_s"] is not None else 0.0, "fg_area_mean": float(np.mean(sig["fg_area"])),
            "mean_luma": float(np.mean(sig["mean_luma"])), "edge_density": float(np.mean([edge_density(f) for f in frames])),
            "hold_s_total": float(sum(x["length_s"] for x in ev["holds"])),
            "flash_transitions_max": float(max(fl["general"]["max_transitions"], fl["red"]["max_transitions"])),
            "flash_area_css_px": float(max(fl["general"]["area_css_px"], fl["red"]["area_css_px"]))}


# ---------------------------------------------------------------- invariants and perturbation behaviour
def gradient_magnitude(g):
    gx = np.diff(g, axis=1, append=g[:, -1:])
    gy = np.diff(g, axis=0, append=g[-1:, :])
    return np.hypot(gx, gy)


def _corr(a, b):
    a, b = a.ravel() - a.mean(), b.ravel() - b.mean()
    den = math.sqrt(float((a * a).sum() * (b * b).sum()))
    return 1.0 if den < 1e-12 else float((a * b).sum() / den)


def low_frequency_share(field, fraction=0.25):
    """Share of a 2-D field's energy (mean removed) in the lowest `fraction` of the radial frequency range."""
    f = field - field.mean()
    spec = np.abs(np.fft.fftshift(np.fft.fft2(f))) ** 2
    h, w = f.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot((yy - h // 2) / (h / 2.0), (xx - w // 2) / (w / 2.0))
    total = spec.sum()
    return 1.0 if total <= 1e-18 else float(spec[r <= fraction].sum() / total)


def _path_series(cs):
    out = []
    for k in (0, 1):
        arr = np.array([np.nan if c is None else c[k] for c in cs], dtype=np.float64)
        ok = ~np.isnan(arr)
        out.append(np.interp(np.arange(len(arr)), np.nonzero(ok)[0], arr[ok]) if ok.any() else None)
    return out


def _lag_between(pb, pt, reach, n, h, w):
    """Shift in frames, within +-reach, that best aligns the test centroid path with the base path."""
    if pb[0] is None or pt[0] is None:
        return None
    if float(np.std(pb[0]) + np.std(pb[1])) < 1e-6 * max(h, w):
        return None
    best, best_k = -2.0, 0
    for k in range(-reach, reach + 1):
        if k >= 0:
            a_ = [pb[0][:n - k], pb[1][:n - k]]
            b_ = [pt[0][k:], pt[1][k:]]
        else:
            a_ = [pb[0][-k:], pb[1][-k:]]
            b_ = [pt[0][:n + k], pt[1][:n + k]]
        if len(a_[0]) < max(4, n // 2):
            continue
        u, v = np.concatenate(a_), np.concatenate(b_)
        den = float(np.std(u) * np.std(v))
        c = -1.0 if den < 1e-12 else float(np.mean((u - u.mean()) * (v - v.mean())) / den)
        if c > best + 1e-9:
            best, best_k = c, k
    return best_k


def prepare_base(base, fg_threshold=None, background=None):
    """Everything about the base sequence that `invariant_report` needs, computed once so a sweep of perturbed
    versions does not repeat it."""
    h, w = base[0].shape[:2]
    thr = fg_threshold if fg_threshold is not None else foreground_threshold(base, background)
    mb, _ = foreground(base, thr, background)
    reach = max(4, int(round(0.08 * min(h, w))))
    still = [None]
    for i in range(1, len(base)):
        moving = np.abs(np.asarray(base[i], dtype=np.float32) - np.asarray(base[i - 1], dtype=np.float32)).max(axis=-1) >= 0.004
        still.append(~dilate(moving, reach))
    cb = [centroid(m) for m in mb]
    lb = [luma(f) for f in base]
    return {"thr": thr, "mb": mb, "cb": cb, "pb": _path_series(cb), "lb": lb, "gb": [gradient_magnitude(l) for l in lb], "still": still,
            "reach": reach, "background": background}


def invariant_report(base, test, fps, protect=None, fg_threshold=None, background=None, prep=None):
    """How much of `base` survives in `test`, and how the perturbation behaves. Frame lists of equal size.
    Pass `prep` from `prepare_base(base)` when comparing many perturbed versions with one base."""
    n = len(base)
    h, w = base[0].shape[:2]
    diag = math.hypot(w, h)
    if prep is None:
        prep = prepare_base(base, fg_threshold, background)
    # Each sequence is compared with its own background so a global tone change is not read as new foreground;
    # the threshold that defines "subject" is the base's, so both are judged by one yardstick.
    mb = prep["mb"]
    mt, _ = foreground(test, prep["thr"], prep["background"])
    # Frames where the subject is a sliver (entering or leaving) are left out of the overlap and drift figures: a one-pixel
    # shift of a handful of pixels is a large share of them and says nothing about the design.
    keep = [i for i, m in enumerate(mb) if m.mean() >= 0.002] or list(range(n))
    iou, inter, union = [], 0, 0
    for i in keep:
        a, b = mb[i], mt[i]
        u = int((a | b).sum())
        iou.append(1.0 if u == 0 else float((a & b).sum() / u))
        inter, union = inter + int((a & b).sum()), union + u
    lb, lt = prep["lb"], [luma(f) for f in test]
    edge = [_corr(gb, gradient_magnitude(b)) for gb, b in zip(prep["gb"], lt)]
    ct = [centroid(m) for m in mt]
    drift = [math.hypot(prep["cb"][i][0] - ct[i][0], prep["cb"][i][1] - ct[i][1]) / diag for i in keep if prep["cb"][i] is not None and ct[i] is not None]
    shift = _lag_between(prep["pb"], _path_series(ct), max(3, n // 4), n, h, w)
    shift = None if shift is None else abs(shift)
    delta = [(np.asarray(t, dtype=np.float32) - np.asarray(b, dtype=np.float32)) for b, t in zip(base, test)]
    rms = [float(np.sqrt(np.mean(d * d))) for d in delta]
    mean_abs = [float(np.abs(d).mean()) for d in delta]
    dl = [d @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32) for d in delta]
    # Temporal coherence and cadence are read only where the base sequence is still, because there the
    # perturbation alone changes the picture. Without static, textured pixels they are reported as None.
    rho = []
    for i in range(1, n):
        still = prep["still"][i]
        a, b = dl[i - 1][still], dl[i][still]
        if a.size < 50 or (np.abs(a).max() < 1e-3 and np.abs(b).max() < 1e-3):
            rho.append(None)
        elif a.std() < 1e-9 or b.std() < 1e-9:
            rho.append(0.0 if (np.abs(a - b).max() > 1e-3) else 1.0)
        else:
            rho.append(_corr(a, b))
    known = [r for r in rho if r is not None]
    held = runs([r is not None and r > 0.9 for r in rho])
    cadence = None
    if known:
        cadence = float(np.mean([l + 1 for _, l in held])) if held else 1.0
    peak_i = int(np.argmax(rms)) if n else 0
    out = {
        "silhouette_iou_min": float(min(iou)), "silhouette_iou_mean": float(np.mean(iou)), "silhouette_iou_pooled": (inter / union) if union else 1.0,
        "edge_correlation_min": float(min(edge)), "edge_correlation_mean": float(np.mean(edge)),
        "path_drift_max_diag": float(max(drift)) if drift else 0.0,
        "event_shift_frames": shift,
        "luma_drift_mean": float(abs(np.mean([l.mean() for l in lt]) - np.mean([l.mean() for l in lb]))),
        "perturbation_rms_mean": float(np.mean(rms)), "perturbation_mean_abs": float(np.mean(mean_abs)),
        "changed_share_max": float(max((np.abs(d).max(axis=-1) >= 0.08).mean() for d in delta)),
        "temporal_coherence_mean": float(np.mean(known)) if known else None,
        "cadence_frames": cadence,
        "spatial_low_frequency_share": low_frequency_share(dl[peak_i]) if n and rms[peak_i] > 1e-9 else None,
    }
    if protect is not None:
        p = np.asarray(protect, dtype=bool)
        if p.any() and (~p).any():
            inside = float(np.mean([np.abs(d[p]).mean() for d in dl]))
            outside = float(np.mean([np.abs(d[~p]).mean() for d in dl]))
            out["protected_to_outside_ratio"] = None if outside < 1e-12 else inside / outside
    return out

# ---------------------------------------------------------------- flash screen
_LIN = np.array([(k / 255.0) / 12.92 if k / 255.0 <= 0.04045 else ((k / 255.0 + 0.055) / 1.055) ** 2.4 for k in range(256)])


def _linear(c):
    """sRGB code values to linear light by lookup. Frames are screened as the 8-bit values they would be delivered as."""
    return _LIN[(np.clip(c, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)]


def relative_luminance(frame):
    lin = _linear(frame)
    return lin[..., 0] * 0.2126 + lin[..., 1] * 0.7152 + lin[..., 2] * 0.0722


def flash_screen(frames, fps, css_scale=1.0, window_s=1.0, transitions=7):
    """WCAG 2.2 general and red flash screening on every pixel.

    A general transition is an opposing change of at least 0.1 in relative luminance with the darker state
    below 0.80; a red transition is an opposing change to or from a saturated red (R/(R+G+B) >= 0.8) whose
    CIE 1976 u'v' difference exceeds 0.2. Content fails when `transitions` or more (seven, the conservative
    reading of more than three flashes) fall in a one-second window over more than a quarter of a 10-degree
    field, 21,824 CSS px squared. A screening proxy, not a certified analysis."""
    n = len(frames)
    if n < 2:
        return {"general": {"max_transitions": 0, "area_css_px": 0.0}, "red": {"max_transitions": 0, "area_css_px": 0.0},
                "status": "PASS", "area_limit_css_px": FLASH_AREA_LIMIT, "window_frames": 1}
    h, w = frames[0].shape[:2]
    lum0 = relative_luminance(frames[0])
    extreme, direction = lum0.copy(), np.zeros((h, w), np.int8)

    def uv(lin):
        r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
        y = r * 0.2126 + g * 0.7152 + b * 0.0722
        x = 0.4124 * r + 0.3576 * g + 0.1805 * b
        z = 0.0193 * r + 0.1192 * g + 0.9505 * b
        den = x + 15 * y + 3 * z
        safe = np.where(den > 1e-9, den, 1.0)
        return np.where(den > 1e-9, 4 * x / safe, WHITE_UV[0]), np.where(den > 1e-9, 9 * y / safe, WHITE_UV[1])

    def red_flag(frame):
        total = frame.sum(axis=-1)
        return (total > 0) & (frame[..., 0] / np.where(total > 0, total, 1) >= 0.8)

    ru, rv = uv(_linear(frames[0]))
    rf = red_flag(frames[0])
    g_marks, r_marks = [], []
    for i in range(1, n):
        lin_i = _linear(frames[i])
        lum = lin_i[..., 0] * 0.2126 + lin_i[..., 1] * 0.7152 + lin_i[..., 2] * 0.0722
        delta = lum - extreme
        rising, falling = (delta >= 0.1) & (direction <= 0), (delta <= -0.1) & (direction >= 0)
        transition = (rising | falling) & (np.minimum(lum, extreme) < 0.8)
        cont = ((direction > 0) & (lum > extreme)) | ((direction < 0) & (lum < extreme))
        extreme = np.where(transition | cont, lum, extreme)
        direction = np.where(rising & transition, 1, np.where(falling & transition, -1, direction)).astype(np.int8)
        u, v = uv(lin_i)
        rd = red_flag(frames[i])
        rtrans = (np.hypot(u - ru, v - rv) > 0.2) & (rd | rf)
        ru, rv, rf = np.where(rtrans, u, ru), np.where(rtrans, v, rv), np.where(rtrans, rd, rf)
        g_marks.append(transition.astype(np.int16))
        r_marks.append(rtrans.astype(np.int16))
    win = max(1, int(math.ceil(fps * window_s)))

    def worst(marks):
        cs = np.concatenate([np.zeros((1, h, w), np.int32), np.cumsum(np.stack(marks), axis=0, dtype=np.int32)], axis=0)
        best = {"max_transitions": 0, "area_css_px": 0.0, "window_start_s": None}
        for i in range(0, len(marks)):
            counts = cs[min(len(marks), i + win)] - cs[i]
            area = float((counts >= transitions).sum()) * css_scale ** 2
            top = int(counts.max())
            if top > best["max_transitions"] or area > best["area_css_px"]:
                best = {"max_transitions": max(best["max_transitions"], top), "area_css_px": max(best["area_css_px"], area),
                        "window_start_s": i / fps}
        return best

    general, red = worst(g_marks), worst(r_marks)
    status = "PASS"
    for r in (general, red):
        r["flashes_per_second_max"] = r["max_transitions"] / 2.0 / window_s
        if r["area_css_px"] > FLASH_AREA_LIMIT:
            status = "FAIL"
        elif r["max_transitions"] >= transitions and status == "PASS":
            status = "WARN"
    return {"general": general, "red": red, "status": status, "area_limit_css_px": FLASH_AREA_LIMIT,
            "window_frames": win, "note": "screening proxy following the WCAG 2.2 definitions; not a certified flash test"}

