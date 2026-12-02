#!/usr/bin/env python3
"""Make the sheets and difference images people review motion graphics with.

  contact   a labelled contact sheet of frames (every Nth, chosen frames or a frame list) at 1x beside a
            nearest-neighbour enlargement of one region, so detail at native size and the whole sequence can
            be compared
  diff      the difference between two versions of an image or of two matching frame folders: a heatmap, an
            overlay of what changed, the changed area and its box, mean and peak error, PSNR, SSIM, a per-region
            table and an optional integer registration first; it shows where and how much changed, not whether
            the change is better
  thumbs    the reductions used to test hierarchy before finish: the delivery-size thumbnail, a blur, a
            greyscale, N value groups with their areas, a flat silhouette and an edge map, on one sheet
  seam      a looping frame sequence: the wrap step against ordinary steps, and the late frames that best match the
            opening frame (a defensible cut point), with their times
  contrast  WCAG contrast of known text colour against the pixels behind it in a box, frame by frame, with the
            failing time intervals
  cvd       dichromat simulation (Machado 2009, severity 1) of an image, and the distance between supplied colours
            before and after
  ramp      a colour transition between two colours in encoded sRGB, linear light, Oklab or Oklch, step by step:
            lightness and chroma profile, muddy middles, out-of-gamut steps and how they were mapped back
  flash     a screening of a frame sequence for general flashes: pairs of opposing luminance changes over a large
            enough area, per second
  flicker   two images alternated at a set rate as a GIF, in random order, for the alternation test

PSNR uses the 0 to 255 range over all channels. SSIM follows the common reference setting (7 x 7 uniform window,
K1 0.01, K2 0.03, sample covariance, channels averaged); `--gaussian` uses an 11 x 11 Gaussian window, sigma 1.5,
with population covariance (the Wang et al. recipe). Outputs go to --out-dir, never replaced without --force. Exit 0 for PASS or WARN, 1 for FAIL, 2 for
invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "review_sheets"


def load(path):
    from PIL import Image
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=np.float32)


def psnr(a, b):
    mse = float(((a - b) ** 2).mean())
    return float("inf") if mse == 0 else 10 * math.log10(255.0 ** 2 / mse)


def _box_mean(x, w):
    """Mean over every full w x w window (valid positions) for a 2D array, via an integral image."""
    c = np.cumsum(np.cumsum(x, axis=0), axis=1)
    c = np.pad(c, ((1, 0), (1, 0)))
    s = c[w:, w:] - c[:-w, w:] - c[w:, :-w] + c[:-w, :-w]
    return s / (w * w)


def ssim_channel(x, y, win=7, gaussian=False, data_range=255.0, k1=0.01, k2=0.03):
    x = x.astype(np.float64)
    y = y.astype(np.float64)
    if gaussian:
        win = 11
        k = core.gaussian_kernel(1.5).astype(np.float64)
        r = len(k) // 2
        # 11 taps cover truncate 3.5 sigma = 5.25 -> 5; rebuild exactly
        t = np.arange(-5, 6, dtype=np.float64)
        k = np.exp(-(t ** 2) / (2 * 1.5 ** 2))
        k /= k.sum()

        def filt(a):
            h, w = a.shape
            out = np.zeros((h - 10, w - 10))
            tmp = np.zeros((h - 10, w))
            for i, kv in enumerate(k):
                tmp += kv * a[i:h - 10 + i]
            for i, kv in enumerate(k):
                out += kv * tmp[:, i:w - 10 + i]
            return out
    else:
        def filt(a):
            return _box_mean(a, win)
    if min(x.shape) < win:
        raise ValueError(f"images must be at least {win} px in both directions for SSIM")
    npix = win * win
    cov_norm = 1.0 if gaussian else npix / (npix - 1)  # the Gaussian recipe (Wang et al.) uses population covariance
    ux, uy = filt(x), filt(y)
    uxx, uyy, uxy = filt(x * x), filt(y * y), filt(x * y)
    vx, vy, vxy = cov_norm * (uxx - ux * ux), cov_norm * (uyy - uy * uy), cov_norm * (uxy - ux * uy)
    c1, c2 = (k1 * data_range) ** 2, (k2 * data_range) ** 2
    s = ((2 * ux * uy + c1) * (2 * vxy + c2)) / ((ux ** 2 + uy ** 2 + c1) * (vx + vy + c2))
    return float(s.mean()), s


def ssim(a, b, win=7, gaussian=False):
    vals = [ssim_channel(a[..., c], b[..., c], win, gaussian)[0] for c in range(a.shape[2])]
    return float(np.mean(vals))


def register(a, b, max_shift=16):
    """Integer translation of b that best matches a, by phase correlation on luminance."""
    la, lb = core.luminance(a), core.luminance(b)
    fa, fb = np.fft.fft2(la - la.mean()), np.fft.fft2(lb - lb.mean())
    r = fa * np.conj(fb)
    r /= np.maximum(np.abs(r), 1e-9)
    corr = np.fft.ifft2(r).real
    dy, dx = np.unravel_index(int(np.argmax(corr)), corr.shape)
    h, w = corr.shape
    dy = dy - h if dy > h // 2 else dy
    dx = dx - w if dx > w // 2 else dx
    if abs(dx) > max_shift or abs(dy) > max_shift:
        return 0, 0
    return int(dx), int(dy)


def shift_image(img, dx, dy):
    out = np.roll(img, (dy, dx), axis=(0, 1))
    if dy > 0:
        out[:dy] = img[:1]
    elif dy < 0:
        out[dy:] = img[-1:]
    if dx > 0:
        out[:, :dx] = img[:, :1]
    elif dx < 0:
        out[:, dx:] = img[:, -1:]
    return out


def heat(diff, gain):
    d = np.clip(diff * gain / 255.0, 0, 1)
    r = np.clip(d * 2, 0, 1)
    g = np.clip(d * 2 - 1, 0, 1)
    b = np.zeros_like(d)
    return (np.stack([r, g, b], axis=-1) * 255).astype(np.uint8)


def compare(a, b, threshold, grid, do_register=False, gaussian=False, max_shift=16):
    info = {}
    if a.shape != b.shape:
        raise ValueError(f"image sizes differ: {a.shape[1]}x{a.shape[0]} against {b.shape[1]}x{b.shape[0]}; resample one deliberately first")
    if do_register:
        dx, dy = register(a, b, max_shift)
        info["registered_shift_px"] = [dx, dy]
        b = shift_image(b, dx, dy)
    d = np.abs(a - b).max(axis=2)
    changed = d > threshold
    ys, xs = np.nonzero(changed)
    gw, gh = grid
    H, W = d.shape
    regions = []
    for gy in range(gh):
        for gx in range(gw):
            sub = changed[gy * H // gh:(gy + 1) * H // gh, gx * W // gw:(gx + 1) * W // gw]
            regions.append({"cell": [gx + 1, gy + 1], "changed_fraction": round(float(sub.mean()), 5)})
    ss = ssim(a, b, 7, gaussian) if min(H, W) >= 11 else None
    p = psnr(a, b)
    out = {"changed_fraction": float(changed.mean()), "changed_pixels": int(changed.sum()), "threshold_levels": threshold,
           "changed_box": [int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)] if len(xs) else None,
           "mean_abs_error": float(np.abs(a - b).mean()), "max_abs_error": float(np.abs(a - b).max()), "psnr_db": None if math.isinf(p) else round(p, 3),
           "identical": bool(math.isinf(p)), "ssim": None if ss is None else round(ss, 5), "ssim_window": "gaussian 11 x 11, sigma 1.5, population covariance" if gaussian else "uniform 7 x 7, sample covariance", "regions": regions, **info}
    return out, d


def cmd_diff(a):
    A_path, B_path = Path(a.a), Path(a.b)
    out_dir = Path(a.out_dir) if a.out_dir else None
    findings = []
    if A_path.is_dir():
        names = sorted([p.name for p in A_path.glob(a.pattern)], key=core.natural_key)
        rows, worst = [], None
        for nm in names:
            if not (B_path / nm).exists():
                findings.append(core.finding("FAIL", "missing-in-b", f"{nm} is not in {B_path}"))
                continue
            x, y = load(A_path / nm), load(B_path / nm)
            rep, d = compare(x, y, a.threshold, (a.grid, a.grid), a.register, a.gaussian)
            rows.append({"file": nm, "changed_fraction": rep["changed_fraction"], "psnr_db": rep["psnr_db"], "ssim": rep["ssim"], "max_abs_error": rep["max_abs_error"]})
            if worst is None or rep["changed_fraction"] > worst[0]:
                worst = (rep["changed_fraction"], nm, x, y, d, rep)
        only_b = sorted(set(p.name for p in B_path.glob(a.pattern)) - set(names))
        if only_b:
            findings.append(core.finding("WARN", "extra-in-b", f"{len(only_b)} files only in B (first {only_b[:3]})"))
        changed_frames = [r["file"] for r in rows if r["changed_fraction"] > 0]
        report = {"tool": TOOL, "command": "diff", "mode": "sequence", "frames_compared": len(rows), "frames_changed": len(changed_frames), "per_frame": rows[:500],
                  "worst_frame": worst[1] if worst else None, "worst": worst[5] if worst else None, "findings": findings}
        if worst and out_dir:
            _write_diff_images(out_dir, worst[2], worst[3], worst[4], a, report)
        report["status"] = core.overall(findings)
        return report
    x, y = load(A_path), load(B_path)
    rep, d = compare(x, y, a.threshold, (a.grid, a.grid), a.register, a.gaussian)
    report = {"tool": TOOL, "command": "diff", "mode": "image", **rep, "findings": findings,
              "note": "A difference image shows what changed and by how much. It does not say the change is an improvement: judge the images themselves, separately."}
    if out_dir:
        _write_diff_images(out_dir, x, y, d, a, report)
    report["status"] = core.overall(findings)
    return report


def _write_diff_images(out_dir, x, y, d, a, report):
    from PIL import Image
    out_dir.mkdir(parents=True, exist_ok=True)
    h = heat(d, a.gain)
    files = [core.save_image(Image.fromarray(h), out_dir / "diff_heatmap.png", a.force)]
    over = x.copy()
    mask = d > a.threshold
    over[mask] = over[mask] * 0.4 + np.array([255, 0, 0]) * 0.6
    files.append(core.save_image(Image.fromarray(np.clip(over, 0, 255).astype(np.uint8)), out_dir / "diff_overlay.png", a.force))
    side = np.concatenate([x, y, h.astype(np.float32)], axis=1)
    files.append(core.save_image(Image.fromarray(np.clip(side, 0, 255).astype(np.uint8)), out_dir / "diff_side_by_side.png", a.force))
    report["files"] = files


def _select(frames, a):
    if a.frames:
        idx = [int(v) for v in a.frames.split(",")]
        return [frames[i] for i in idx if 0 <= i < len(frames)], idx
    step = max(1, a.every)
    idx = list(range(0, len(frames), step))
    if idx[-1] != len(frames) - 1:
        idx.append(len(frames) - 1)
    return [frames[i] for i in idx], idx


def cmd_contact(a):
    from PIL import Image, ImageDraw
    d = Path(a.dir)
    paths = sorted([p for p in d.glob(a.pattern) if p.is_file()], key=core.natural_key)
    if not paths:
        raise ValueError(f"no frames match {a.pattern} in {d}")
    chosen, idx = _select(paths, a)
    cw, ch = (int(v) for v in a.cell.lower().split("x"))
    cols = min(a.columns, len(chosen))
    rows = (len(chosen) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (cw + 6), rows * (ch + 18) + 6), (232, 232, 232))
    dr = ImageDraw.Draw(sheet)
    for n, (p, k) in enumerate(zip(chosen, idx)):
        with Image.open(p) as im:
            im = im.convert("RGB")
            thumb = im.copy()
            thumb.thumbnail((cw, ch), Image.LANCZOS)
        x, y = 6 + (n % cols) * (cw + 6), 6 + (n // cols) * (ch + 18)
        sheet.paste(thumb, (x, y + 14))
        dr.text((x, y), f"{k}  {p.name}", fill=(20, 20, 20))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = [core.save_image(sheet, out / "contact_1x.png", a.force)]
    if a.zoom:
        x0, y0, x1, y1 = (int(v) for v in a.zoom.split(","))
        k = max(1, int(a.zoom_factor))
        tiles = []
        for p in chosen:
            with Image.open(p) as im:
                crop = im.convert("RGB").crop((x0, y0, x1, y1)).resize(((x1 - x0) * k, (y1 - y0) * k), Image.NEAREST)
            tiles.append(crop)
        zc = min(cols, len(tiles))
        zr = (len(tiles) + zc - 1) // zc
        tw, th = tiles[0].size
        z = Image.new("RGB", (zc * (tw + 6) + 6, zr * (th + 18) + 6), (232, 232, 232))
        zd = ImageDraw.Draw(z)
        for n, (t, k_) in enumerate(zip(tiles, idx)):
            x, y = 6 + (n % zc) * (tw + 6), 6 + (n // zc) * (th + 18)
            z.paste(t, (x, y + 14))
            zd.text((x, y), f"{k_}  {a.zoom_factor}x nearest", fill=(20, 20, 20))
        files.append(core.save_image(z, out / "contact_zoom.png", a.force))
    return {"tool": TOOL, "command": "contact", "status": "PASS", "frames_total": len(paths), "frames_shown": idx, "files": files,
            "note": "Look at the 1x sheet for sequence and hierarchy, the enlarged sheet for edges and fringes. Neither replaces watching at speed."}


def value_thresholds(lum, groups, bins=256):
    """Luminance thresholds for `groups` value groups with the least spread inside each group (multilevel Otsu,
    solved exactly by dynamic programming over a 256-bin histogram). A flat background stays one group however much
    of the frame it fills, so the other groups still separate the tones of the figures."""
    hist, edges = np.histogram(lum, bins=bins, range=(0.0, 256.0))
    mid = (edges[:-1] + edges[1:]) / 2
    n = np.concatenate([[0.0], np.cumsum(hist)])
    s = np.concatenate([[0.0], np.cumsum(hist * mid)])
    q = np.concatenate([[0.0], np.cumsum(hist * mid * mid)])

    def spread(i, j):
        cnt, tot = n[j] - n[i], s[j] - s[i]
        return q[j] - q[i] - np.where(cnt > 0, tot * tot / np.maximum(cnt, 1.0), 0.0)

    best = spread(np.zeros(bins + 1, dtype=int), np.arange(bins + 1))
    back = []
    for k in range(1, groups):
        cost, arg = np.full(bins + 1, np.inf), np.zeros(bins + 1, dtype=int)
        for j in range(k + 1, bins + 1):
            i = np.arange(k, j)
            c = best[i] + spread(i, j)
            m = int(np.argmin(c))
            cost[j], arg[j] = c[m], i[m]
        back.append(arg)
        best = cost
    cuts, j = [], bins
    for arg in reversed(back):
        j = int(arg[j])
        cuts.append(edges[j])
    return np.array(cuts[::-1])


def cmd_thumbs(a):
    from PIL import Image, ImageDraw
    img = Image.open(a.image).convert("RGB")
    arr = np.asarray(img, dtype=np.float32)
    W, H = img.size
    tw, th = (int(v) for v in a.size.lower().split("x"))
    thumb = img.resize((tw, th), Image.LANCZOS)
    blur = core.gaussian_blur(arr, a.blur * max(W, H))
    lum = core.luminance(arr)
    groups = max(2, a.groups)
    level = np.digitize(lum, value_thresholds(lum, groups))
    means = [float(lum[level == k].mean()) if (level == k).any() else None for k in range(groups)]
    poster = np.zeros_like(arr)
    for k in range(groups):
        if means[k] is not None:
            poster[level == k] = means[k]
    sil = np.where(lum[..., None] < a.silhouette_threshold * 255, 0, 255).repeat(3, axis=2).astype(np.float32)
    gx, gy = core.sobel(lum)
    mag = np.hypot(gx, gy)
    edge = np.repeat((255 - np.clip(mag / max(mag.max(), 1) * 255 * 2, 0, 255))[..., None], 3, axis=2)
    panels = [("original", arr), ("delivery thumbnail", np.asarray(thumb.resize((W, H), Image.NEAREST), dtype=np.float32)), (f"blur {a.blur:g}", blur),
              ("greyscale", np.repeat(lum[..., None], 3, axis=2)), (f"{groups} value groups", poster), ("silhouette", sil), ("edges", edge)]
    cw = 320
    ch = int(cw * H / W)
    cols = 4
    rows = (len(panels) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (cw + 6) + 6, rows * (ch + 18) + 6), (232, 232, 232))
    dr = ImageDraw.Draw(sheet)
    for n, (nm, p) in enumerate(panels):
        x, y = 6 + (n % cols) * (cw + 6), 6 + (n // cols) * (ch + 18)
        sheet.paste(Image.fromarray(np.clip(p, 0, 255).astype(np.uint8)).resize((cw, ch), Image.LANCZOS), (x, y + 14))
        dr.text((x, y), nm, fill=(20, 20, 20))
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    f = core.save_image(sheet, out / "thumbs.png", a.force)
    findings = []
    areas = [float((level == k).mean()) for k in range(groups)]
    labels, n = core.label_components(level == 0, 8)
    report = {"tool": TOOL, "command": "thumbs", "status": core.overall(findings), "sheet": f, "value_groups": [{"group": k + 1, "mean_luminance": None if means[k] is None else round(means[k], 1), "area_fraction": round(areas[k], 4)} for k in range(groups)],
              "note": "Groups are the luminance ranges with the least spread inside each, so a flat background stays one group and the figures' tones still separate; a group with no pixels has no luminance. The sheet shows whether the masses and the focal relationship survive. Judge the sheet, not the numbers."}
    return report


def cmd_seam(a):
    d = Path(a.dir)
    paths = sorted([p for p in d.glob(a.pattern) if p.is_file()], key=core.natural_key)
    if len(paths) < 4:
        raise ValueError("a seam check needs at least four frames")
    frames = [load(p) for p in paths]
    n = len(frames)
    steps = [float(np.abs(frames[i + 1] - frames[i]).mean()) for i in range(n - 1)]
    wrap = float(np.abs(frames[0] - frames[-1]).mean())
    med = float(np.median(steps)) or 1e-9
    start = int(math.floor(a.from_fraction * n))
    cands = []
    for i in range(max(1, start), n):
        mae = float(np.abs(frames[i] - frames[0]).mean())
        p_ = psnr(frames[i], frames[0])
        cands.append({"index": i, "file": paths[i].name, "time_s": round(i / a.fps, 4), "mae": mae, "psnr_db": None if math.isinf(p_) else round(p_, 2), "mae_vs_median_step": mae / med})
    cands.sort(key=lambda c: c["mae"])
    findings = []
    ratio = wrap / med
    if wrap == 0:
        findings.append(core.finding("WARN", "repeated-endpoint", "the last frame equals the first; on a loop it plays twice in a row and holds. Drop one of them"))
    elif ratio > a.pop_ratio:
        findings.append(core.finding("WARN", "seam-pop", f"the wrap step (last to first) differs {ratio:.1f}x as much as the median ordinary step; the loop will pop. Best late match is frame {cands[0]['index']} at {cands[0]['time_s']}s", ratio=ratio))
    return {"tool": TOOL, "command": "seam", "status": core.overall(findings), "frames": n, "fps": a.fps, "median_step_mae": med, "max_step_mae": max(steps), "wrap_step_mae": wrap, "wrap_to_median_step": ratio,
            "best_return_frames": cands[:a.top], "findings": findings,
            "note": "Mismatch is mean absolute pixel error against the opening frame. A low number is a candidate, not a decision: inspect neighbouring motion, exposure and continuity before cutting there."}


# --------------------------------------------------------------------------- contrast, colour vision, flashes

def srgb_to_linear(a):
    a = np.asarray(a, dtype=np.float64) / 255.0
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055) * 255.0


def rel_luminance(rgb):
    lin = srgb_to_linear(rgb)
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def contrast_ratio(l1, l2):
    hi, lo = np.maximum(l1, l2), np.minimum(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


MACHADO = {  # Machado, Oliveira and Fernandes 2009, severity 1.0, applied to linear RGB
    "protan": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
    "deutan": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
    "tritan": [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]],
}


def simulate_cvd(rgb, kind):
    lin = srgb_to_linear(rgb)
    out = lin @ np.array(MACHADO[kind]).T
    return linear_to_srgb(out)


def rgb_to_lab(rgb):
    lin = srgb_to_linear(rgb)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def _hex(c):
    return np.array(core.parse_colour(c), dtype=np.float64)


def _intervals(flags, times):
    out, start = [], None
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        if not f and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(flags) - 1))
    return [{"from_frame": a, "to_frame": b, "from_s": round(times[a], 4), "to_s": round(times[b], 4)} for a, b in out]


def cmd_contrast(a):
    src = Path(a.source)
    paths = sorted([p for p in src.glob(a.pattern) if p.is_file()], key=core.natural_key) if src.is_dir() else [src]
    if not paths:
        raise ValueError("no frames found")
    x0, y0, x1, y1 = (int(v) for v in a.box.split(","))
    fg = _hex(a.text_colour)
    fl = float(rel_luminance(fg))
    rows, worst = [], []
    for k, p in enumerate(paths):
        img = load(p)[y0:y1, x0:x1]
        near = np.sqrt(((img - fg) ** 2).sum(axis=2)) < a.ink_tolerance
        bg = img[~near]
        if len(bg) == 0:
            rows.append({"frame": k, "worst_ratio": None, "median_ratio": None})
            worst.append(False)
            continue
        ratios = contrast_ratio(fl, rel_luminance(bg))
        w = float(np.percentile(ratios, a.percentile))
        rows.append({"frame": k, "worst_ratio": round(w, 3), "median_ratio": round(float(np.median(ratios)), 3)})
        worst.append(w < a.min_ratio)
    times = [i / a.fps for i in range(len(paths))]
    bad = _intervals(worst, times)
    findings = []
    for iv in bad:
        findings.append(core.finding("FAIL", "contrast-below-minimum", f"text colour {a.text_colour} falls below {a.min_ratio:g}:1 against what is behind it from {iv['from_s']}s to {iv['to_s']}s (frames {iv['from_frame']} to {iv['to_frame']}); change the text colour, add a supporting surface or readable state, or move the text", **iv))
    vals = [r["worst_ratio"] for r in rows if r["worst_ratio"] is not None]
    return {"tool": TOOL, "command": "contrast", "status": core.overall(findings), "text_colour": a.text_colour, "minimum_ratio": a.min_ratio, "percentile": a.percentile, "frames": len(paths),
            "lowest_worst_ratio": min(vals) if vals else None, "failing_intervals": bad, "per_frame": rows[:600], "findings": findings,
            "note": "Relative luminance from decoded sRGB, ratio (L1 + 0.05) / (L2 + 0.05). The ratio is taken against every pixel in the box that is not the text colour, at the chosen low percentile, on the composited frames. Use 4.5:1 for normal text and 3:1 for large text and non-text parts; a pass says nothing about legibility of thin or small type."}


def cmd_cvd(a):
    from PIL import Image
    kinds = [a.type] if a.type != "all" else ["protan", "deutan", "tritan"]
    rep = {"tool": TOOL, "command": "cvd", "status": "PASS", "model": "Machado, Oliveira and Fernandes 2009, severity 1.0 (dichromacy), on linear RGB; one model of colour vision, not a person's", "simulations": [], "colour_pairs": [], "findings": []}
    if a.image:
        img = load(a.image)
        out = Path(a.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        for k in kinds:
            sim = np.clip(simulate_cvd(img, k), 0, 255).astype(np.uint8)
            rep["simulations"].append(core.save_image(Image.fromarray(sim), out / f"cvd_{k}.png", a.force))
    if a.colours:
        cols = [_hex(c) for c in a.colours]
        for k in ["none"] + kinds:
            sims = [c if k == "none" else simulate_cvd(c, k) for c in cols]
            labs = [rgb_to_lab(s) for s in sims]
            for i in range(len(cols)):
                for j in range(i + 1, len(cols)):
                    dist = float(np.sqrt(((labs[i] - labs[j]) ** 2).sum()))
                    rep["colour_pairs"].append({"a": a.colours[i], "b": a.colours[j], "vision": k, "delta_e_76": round(dist, 2)})
                    if k != "none" and dist < a.min_delta_e:
                        rep["findings"].append(core.finding("WARN", "confusable-under-simulation", f"{a.colours[i]} and {a.colours[j]} are {dist:.1f} apart in CIELAB under {k} simulation (minimum {a.min_delta_e:g}); add shape, value, spacing or timing as a second cue, or change the palette", vision=k))
        rep["status"] = core.overall(rep["findings"])
    if not a.image and not a.colours:
        raise ValueError("give an image, colours or both")
    return rep


def cmd_flash(a):
    d = Path(a.dir)
    paths = sorted([p for p in d.glob(a.pattern) if p.is_file()], key=core.natural_key)
    if len(paths) < 3:
        raise ValueError("a flash screening needs at least three frames")
    prev = None
    events = []
    thr_px = None
    for k, p in enumerate(paths):
        y = rel_luminance(load(p))
        if thr_px is None:
            thr_px = max(1, int(a.area_fraction * y.size))
        if prev is not None:
            dy = y - prev
            lo = np.minimum(y, prev)
            sig = (np.abs(dy) >= a.luminance_step) & (lo < 0.8)
            n = int(sig.sum())
            if n >= thr_px:
                net = float(dy[sig].sum())
                events.append({"frame": k, "direction": 1 if net > 0 else -1, "area_fraction": n / y.size})
        prev = y
    window = int(round(a.fps))
    worst, worst_at = 0, None
    for i, e in enumerate(events):
        inwin = [x for x in events if e["frame"] <= x["frame"] < e["frame"] + window]
        changes = sum(1 for u, v in zip(inwin, inwin[1:]) if u["direction"] != v["direction"]) + 1
        if changes > worst:
            worst, worst_at = changes, e["frame"]
    flashes = worst / 2
    findings = []
    if worst > 6:
        findings.append(core.finding("FAIL", "flash-rate", f"{flashes:g} flashes ({worst} opposing changes) in one second starting at frame {worst_at} ({worst_at / a.fps:.2f}s); more than three in any second is over the general flash limit. Slow it, reduce the area or the luminance step, or remove it", flashes=flashes, from_frame=worst_at))
    elif worst == 6:
        findings.append(core.finding("WARN", "flash-rate-at-limit", f"three flashes in one second at frame {worst_at}; that is the limit, with no margin for the real display"))
    return {"tool": TOOL, "command": "flash", "status": core.overall(findings), "frames": len(paths), "fps": a.fps, "flash_events": len(events), "max_opposing_changes_in_one_second": worst, "max_flashes_in_one_second": flashes, "from_frame": worst_at,
            "criteria": {"luminance_step": a.luminance_step, "darker_image_below": 0.8, "area_fraction_of_frame": a.area_fraction}, "findings": findings,
            "note": "A screening of general flashes: pixels whose relative luminance changes by the step with the darker image below 0.8, counted when they cover the stated share of the frame, and flashes as pairs of opposing changes in any one-second window. It does not test red flashes (treat a saturated-red alternation as a flash at the same rate) and is not a certification; test with a recognised tool for broadcast or regulated use."}


# --------------------------------------------------------------------------- colour ramps

_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])
_M2I = np.array([[1.0, 0.3963377774, 0.2158037573], [1.0, -0.1055613458, -0.0638541728], [1.0, -0.0894841775, -1.2914855480]])
_M1I = np.array([[4.0767416621, -3.3077115913, 0.2309699292], [-1.2684380046, 2.6097574011, -0.3413193965], [-0.0041960863, -0.7034186147, 1.7076147010]])


def linear_to_oklab(lin):
    lms = np.cbrt(np.asarray(lin, dtype=np.float64) @ _M1.T)
    return lms @ _M2.T


def oklab_to_linear(lab):
    lms = (np.asarray(lab, dtype=np.float64) @ _M2I.T) ** 3
    return lms @ _M1I.T


def _in_gamut(lin, eps=1e-6):
    return bool(np.all(lin >= -eps) and np.all(lin <= 1 + eps))


def gamut_map(lab, mode):
    """Bring an Oklab colour into the sRGB gamut. clip: clamp the linear components. chroma: reduce chroma at constant
    lightness and hue. anchor: project toward an adaptive lightness anchor on the grey axis (Ottosson's L0 rule)."""
    lin = oklab_to_linear(lab)
    if _in_gamut(lin):
        return lin, False
    if mode == "clip":
        return np.clip(lin, 0, 1), True
    L, a, b = lab
    C = math.hypot(a, b)
    h = math.atan2(b, a)
    if C < 1e-9:
        return np.clip(lin, 0, 1), True
    if mode == "chroma":
        L0 = L
    else:
        Ld = L - 0.5
        e1 = 0.5 + abs(Ld) + 0.05 * C
        L0 = 0.5 * (1 + math.copysign(1.0, Ld) * (e1 - math.sqrt(max(e1 * e1 - 2 * abs(Ld), 0.0))))
    lo, hi = 0.0, 1.0
    for _ in range(40):
        t = (lo + hi) / 2
        cand = np.array([L0 + (L - L0) * t, C * t * math.cos(h), C * t * math.sin(h)])
        if _in_gamut(oklab_to_linear(cand), 1e-9):
            lo = t
        else:
            hi = t
    t = lo
    cand = np.array([L0 + (L - L0) * t, C * t * math.cos(h), C * t * math.sin(h)])
    return np.clip(oklab_to_linear(cand), 0, 1), True


def ramp_colours(c0, c1, steps, space, gamut):
    out = []
    t = np.linspace(0, 1, steps)
    l0, l1 = srgb_to_linear(c0), srgb_to_linear(c1)
    o0, o1 = linear_to_oklab(l0), linear_to_oklab(l1)
    for x in t:
        mapped = False
        if space == "srgb":
            enc = c0 + (c1 - c0) * x
        elif space == "linear":
            enc = linear_to_srgb(l0 + (l1 - l0) * x)
        else:
            if space == "oklab":
                lab = o0 + (o1 - o0) * x
            else:
                ch0, ch1 = math.hypot(o0[1], o0[2]), math.hypot(o1[1], o1[2])
                h0, h1 = math.atan2(o0[2], o0[1]), math.atan2(o1[2], o1[1])
                dh = (h1 - h0 + math.pi) % (2 * math.pi) - math.pi
                if ch0 < 1e-4:
                    h0 = h1
                    dh = 0.0
                if ch1 < 1e-4:
                    dh = 0.0
                ch, hh = ch0 + (ch1 - ch0) * x, h0 + dh * x
                lab = np.array([o0[0] + (o1[0] - o0[0]) * x, ch * math.cos(hh), ch * math.sin(hh)])
            lin, mapped = gamut_map(lab, gamut)
            enc = linear_to_srgb(lin)
        out.append((np.clip(enc, 0, 255), mapped))
    return out


def cmd_ramp(a):
    from PIL import Image, ImageDraw
    c0, c1 = _hex(a.start), _hex(a.end)
    spaces = ["srgb", "linear", "oklab", "oklch"] if a.compare else [a.space]
    findings, results, rows_img = [], {}, []
    for sp in spaces:
        cols = ramp_colours(c0, c1, a.steps, sp, a.gamut)
        labs = [linear_to_oklab(srgb_to_linear(c)) for c, _ in cols]
        L = np.array([x[0] for x in labs])
        C = np.array([math.hypot(x[1], x[2]) for x in labs])
        h = [round(math.degrees(math.atan2(x[2], x[1])) % 360, 1) for x in labs]
        end_l = (L[0], L[-1])
        dip = float(min(end_l) - L.min())
        mid_c = float(C[len(C) // 2])
        end_c = float((C[0] + C[-1]) / 2)
        mapped = sum(1 for _, m in cols if m)
        res = {"space": sp, "lightness": [round(float(v), 3) for v in L], "chroma": [round(float(v), 3) for v in C], "hue_degrees": h, "lightness_dip_below_ends": round(dip, 3),
               "midpoint_chroma_over_end_chroma": round(mid_c / end_c, 3) if end_c > 1e-6 else None, "steps_mapped_into_gamut": mapped, "gamut_mode": a.gamut if sp in ("oklab", "oklch") else "n/a"}
        results[sp] = res
        if dip > a.dip_tolerance:
            findings.append(core.finding("WARN", "lightness-dip", f"{sp}: the middle of the ramp is {dip:.2f} Oklab lightness darker than both ends; the transition passes through a muddy tone", space=sp))
        if res["midpoint_chroma_over_end_chroma"] is not None and res["midpoint_chroma_over_end_chroma"] < a.chroma_tolerance and end_c > 0.05:
            findings.append(core.finding("WARN", "grey-middle", f"{sp}: chroma at the midpoint is {100 * res['midpoint_chroma_over_end_chroma']:.0f} percent of the end colours'; the transition desaturates through grey", space=sp))
        if mapped:
            findings.append(core.finding("PASS", "gamut-mapped", f"{sp}: {mapped} of {a.steps} steps left the sRGB gamut and were mapped back by {a.gamut}", space=sp))
        strip = np.zeros((40, a.steps * 24, 3), dtype=np.uint8)
        for i, (c, _) in enumerate(cols):
            strip[:, i * 24:(i + 1) * 24] = np.rint(c).astype(np.uint8)
        rows_img.append((sp, strip))
    image = None
    if a.out_dir:
        out = Path(a.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        sheet = Image.new("RGB", (a.steps * 24 + 90, len(rows_img) * 46 + 4), (245, 245, 245))
        dr = ImageDraw.Draw(sheet)
        for i, (nm, st) in enumerate(rows_img):
            sheet.paste(Image.fromarray(st), (86, 4 + i * 46))
            dr.text((4, 18 + i * 46), nm, fill=(20, 20, 20))
        image = core.save_image(sheet, out / "ramp.png", a.force)
    return {"tool": TOOL, "command": "ramp", "status": core.overall(findings), "from": a.start, "to": a.end, "steps": a.steps, "results": results, "image": image, "findings": findings,
            "note": "Oklab lightness and chroma are the yardstick for every space. Encoded sRGB interpolation is what most tools do by default; linear light mixes light the way it adds; Oklab and Oklch keep lightness and chroma steps perceptually even. Pigment-like mixing is a different model and is not computed here."}


def cmd_flicker(a):
    from PIL import Image
    ia, ib = Image.open(a.a).convert("RGB"), Image.open(a.b).convert("RGB")
    if ia.size != ib.size:
        raise ValueError("images must be the same size")
    rng = random.Random(a.seed)
    frames = []
    for _ in range(a.cycles):
        pair = [("A", ia), ("B", ib)]
        rng.shuffle(pair)
        frames += [p[1] for p in pair]
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    target = out / "flicker.gif"
    core._target(target, a.force)
    frames[0].save(target, save_all=True, append_images=frames[1:], duration=int(1000 / a.hz), loop=0)
    return {"tool": TOOL, "command": "flicker", "status": "PASS", "file": str(target), "hz": a.hz, "cycles": a.cycles, "seed": a.seed}


def self_test():
    import tempfile
    from PIL import Image
    rng = np.random.default_rng(2)
    base = (rng.random((40, 48, 3)) * 200).astype(np.float32)
    checks = {}
    checks["PSNR of identical images is infinite"] = math.isinf(psnr(base, base))
    noisy = base + 10
    checks["PSNR of a +10 offset is 20 log10(255/10)"] = abs(psnr(base, noisy) - 20 * math.log10(25.5)) < 1e-6
    checks["SSIM of identical images is 1"] = abs(ssim(base, base) - 1.0) < 1e-12
    checks["SSIM falls for different images"] = ssim(base, base[::-1]) < 0.5
    with tempfile.TemporaryDirectory() as d:
        D = Path(d)
        a_img = np.full((60, 80, 3), 255, dtype=np.uint8)
        a_img[10:30, 10:40] = (0, 0, 0)
        b_img = a_img.copy()
        b_img[40:50, 50:70] = (255, 0, 0)
        Image.fromarray(a_img).save(D / "a.png")
        Image.fromarray(b_img).save(D / "b.png")
        ns = lambda **k: argparse.Namespace(**{**dict(a=str(D / "a.png"), b=str(D / "b.png"), out_dir=str(D / "o"), threshold=8.0, grid=2, register=False, gaussian=False, gain=4.0, force=False,
                                                      pattern="*.png", max_shift=16, dir=None, frames=None, every=1, cell="120x90", columns=4, zoom=None, zoom_factor=4, image=None,
                                                      size="16x12", blur=0.02, groups=4, silhouette_threshold=0.5, seed=1, hz=2.0, cycles=3), **k})
        r = cmd_diff(ns())
        checks["diff: changed area and box are exact"] = r["changed_pixels"] == 200 and r["changed_box"] == [50, 40, 70, 50]
        checks["diff: files written"] = all(Path(f).exists() for f in r["files"])
        shifted = np.roll(a_img, (3, -2), axis=(0, 1))
        Image.fromarray(shifted).save(D / "s.png")
        r2 = cmd_diff(ns(b=str(D / "s.png"), register=True, out_dir=None))
        checks["diff: integer registration finds the shift and removes it"] = r2["registered_shift_px"] == [2, -3] and r2["changed_fraction"] < 0.02
        (D / "fa").mkdir()
        (D / "fb").mkdir()
        for i in range(3):
            Image.fromarray(a_img).save(D / "fa" / f"f{i}.png")
            Image.fromarray(a_img if i != 1 else b_img).save(D / "fb" / f"f{i}.png")
        r3 = cmd_diff(ns(a=str(D / "fa"), b=str(D / "fb"), out_dir=None))
        checks["diff: sequences find the changed frame"] = r3["frames_changed"] == 1 and r3["worst_frame"] == "f1.png"
        c = cmd_contact(ns(dir=str(D / "fa"), out_dir=str(D / "c"), zoom="0,0,20,20"))
        checks["contact: 1x and zoom sheets"] = len(c["files"]) == 2
        t = cmd_thumbs(ns(image=str(D / "b.png"), out_dir=str(D / "t")))
        checks["thumbs: sheet and value groups"] = Path(t["sheet"]).exists() and len(t["value_groups"]) == 4
        flat = np.full((90, 160, 3), 226, np.uint8)
        flat[10:30, 10:60] = 40
        flat[40:80, 90:140] = 180
        Image.fromarray(flat).save(D / "flat.png")
        tf = cmd_thumbs(ns(image=str(D / "flat.png"), out_dir=str(D / "tf")))
        held = sorted(g["area_fraction"] for g in tf["value_groups"] if g["mean_luminance"] is not None)
        checks["thumbs: a flat background stays one group and dark type and a light figure stay apart"] = (
            [round(v, 4) for v in held] == [0.0694, 0.1389, 0.7917])
        f = cmd_flicker(ns(out_dir=str(D / "fl")))
        checks["flicker: GIF written"] = Path(f["file"]).exists()
        (D / "loop").mkdir()
        for i in range(12):
            frame = np.full((30, 40, 3), 255 - 20 * i, dtype=np.uint8)
            Image.fromarray(frame).save(D / "loop" / f"f{i:02d}.png")
        sm = cmd_seam(ns(dir=str(D / "loop"), pattern="*.png", fps=12.0, from_fraction=0.6, top=3, pop_ratio=3.0))
        checks["seam: a one-way fade pops at the wrap"] = any(f["code"] == "seam-pop" for f in sm["findings"]) and sm["wrap_to_median_step"] > 3
        for i in range(12):
            frame = np.full((30, 40, 3), 255, dtype=np.uint8)
            x = int(round(2 + 16 * (0.5 - 0.5 * math.cos(2 * math.pi * i / 12))))
            frame[10:20, x:x + 5] = (0, 0, 0)
            Image.fromarray(frame).save(D / "loop" / f"f{i:02d}.png", format="PNG")
        sm2 = cmd_seam(ns(dir=str(D / "loop"), pattern="*.png", fps=12.0, from_fraction=0.6, top=3, pop_ratio=3.0))
        checks["seam: a periodic move closes, and its best return frame is the last one"] = not any(f["code"] == "seam-pop" for f in sm2["findings"]) and sm2["best_return_frames"][0]["index"] == 11
        (D / "txt").mkdir()
        for i, g in enumerate((255, 255, 255, 120, 120, 60, 60, 255)):
            Image.fromarray(np.full((20, 40, 3), g, dtype=np.uint8)).save(D / "txt" / f"f{i}.png")
        ct = cmd_contrast(ns(source=str(D / "txt"), box="0,0,40,20", text_colour="#000000", ink_tolerance=10.0, min_ratio=4.5, percentile=2.0, fps=4.0))
        checks["contrast: black text on 255, 120 and 60 greys fails only on the dark frames, as one interval"] = len(ct["failing_intervals"]) == 1 and ct["failing_intervals"][0]["from_frame"] == 5 and ct["failing_intervals"][0]["to_frame"] == 6
        checks["contrast: black on white is 21:1 and black on 120 grey is about 4.8:1"] = abs(contrast_ratio(1.0, 0.0) - 21.0) < 1e-9 and 4.7 < ct["per_frame"][3]["worst_ratio"] < 4.9
        checks["cvd: a neutral grey stays grey under every model"] = all(np.abs(simulate_cvd(np.array([128.0, 128.0, 128.0]), k) - 128).max() < 0.5 for k in MACHADO)
        cv = cmd_cvd(ns(image=None, type="deutan", colours=["#d62728", "#2ca02c"], min_delta_e=10.0, out_dir=None))
        checks["cvd: a red and a green are far apart normally and close under deutan simulation"] = any(f["code"] == "confusable-under-simulation" for f in cv["findings"]) and next(r for r in cv["colour_pairs"] if r["vision"] == "none")["delta_e_76"] > 40
        (D / "fast").mkdir()
        (D / "slow").mkdir()
        for i in range(24):
            Image.fromarray(np.full((40, 60, 3), 255 if i % 2 == 0 else 0, dtype=np.uint8)).save(D / "fast" / f"f{i:02d}.png")
            Image.fromarray(np.full((40, 60, 3), 255 if (i // 6) % 2 == 0 else 0, dtype=np.uint8)).save(D / "slow" / f"f{i:02d}.png")
        fa = cmd_flash(ns(dir=str(D / "fast"), pattern="*.png", fps=24.0, luminance_step=0.1, area_fraction=0.0278))
        sl = cmd_flash(ns(dir=str(D / "slow"), pattern="*.png", fps=24.0, luminance_step=0.1, area_fraction=0.0278))
        checks["flash: on and off every frame at 24 fps fails, every quarter second does not"] = fa["status"] == "FAIL" and fa["max_flashes_in_one_second"] >= 10 and sl["status"] == "PASS" and sl["max_flashes_in_one_second"] <= 2
        for name, toggles in (("six", range(1, 17, 3)), ("seven", range(1, 20, 3))):
            (D / name).mkdir()
            for i in range(30):
                on = sum(1 for t in toggles if t <= i) % 2 == 0
                Image.fromarray(np.full((40, 60, 3), 255 if on else 0, dtype=np.uint8)).save(D / name / f"f{i:02d}.png")
        six = cmd_flash(ns(dir=str(D / "six"), pattern="*.png", fps=24.0, luminance_step=0.1, area_fraction=0.0278))
        seven = cmd_flash(ns(dir=str(D / "seven"), pattern="*.png", fps=24.0, luminance_step=0.1, area_fraction=0.0278))
        checks["flash: six opposing changes in a second (three flashes) warn at the limit, seven (three and a half) fail"] = six["status"] == "WARN" and seven["status"] == "FAIL" and seven["max_flashes_in_one_second"] == 3.5
        rp = cmd_ramp(ns(start="#ff0000", end="#00ffff", space="srgb", compare=True, steps=11, gamut="chroma", dip_tolerance=0.04, chroma_tolerance=0.5, out_dir=str(D / "ramp")))
        checks["ramp: red to cyan in encoded sRGB desaturates through grey, Oklch keeps chroma"] = (rp["results"]["srgb"]["midpoint_chroma_over_end_chroma"] < 0.2 and rp["results"]["oklch"]["midpoint_chroma_over_end_chroma"] > 0.6 and any(f["code"] == "grey-middle" and f["details"]["space"] == "srgb" for f in rp["findings"]))
        l0 = linear_to_oklab(srgb_to_linear(np.array([255.0, 255.0, 255.0])))
        checks["oklab: white is L=1 with no chroma, and the round trip returns the colour"] = abs(l0[0] - 1.0) < 1e-3 and abs(l0[1]) < 1e-3 and np.abs(oklab_to_linear(linear_to_oklab(np.array([0.2, 0.5, 0.7]))) - np.array([0.2, 0.5, 0.7])).max() < 1e-5
        lab = linear_to_oklab(srgb_to_linear(np.array([0.0, 255.0, 255.0])))
        lab_hi = np.array([lab[0], lab[1] * 1.6, lab[2] * 1.6])
        mapped, flag = gamut_map(lab_hi, "chroma")
        back = linear_to_oklab(mapped)
        checks["gamut: chroma reduction lands inside the gamut at the same lightness and hue"] = flag and _in_gamut(mapped) and abs(back[0] - lab_hi[0]) < 1e-4 and abs(math.atan2(back[2], back[1]) - math.atan2(lab_hi[2], lab_hi[1])) < 1e-3
        try:
            cmd_diff(ns())
            checks["refuses to overwrite"] = False
        except FileExistsError:
            checks["refuses to overwrite"] = True
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="command")

    def out(p):
        p.add_argument("--out-dir", help="folder for images")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing outputs")
    p = sub.add_parser("contact", help="labelled contact sheet with an optional enlarged region")
    p.add_argument("dir", help="folder of frames")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--every", type=int, default=1, help="use every Nth frame (the last is always included)")
    p.add_argument("--frames", help="comma-separated frame indices instead")
    p.add_argument("--cell", default="240x135", help="cell size WxH")
    p.add_argument("--columns", type=int, default=6)
    p.add_argument("--zoom", help="x0,y0,x1,y1 region to enlarge with nearest-neighbour")
    p.add_argument("--zoom-factor", type=int, default=4)
    out(p)
    p = sub.add_parser("diff", help="difference between two images or two frame folders")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--pattern", default="*.png", help="folder mode: frame pattern")
    p.add_argument("--threshold", type=float, default=8.0, help="levels (0-255) above which a pixel counts as changed")
    p.add_argument("--grid", type=int, default=4, help="regions per axis in the table")
    p.add_argument("--register", action="store_true", help="align B to A by an integer shift first")
    p.add_argument("--max-shift", type=int, default=16)
    p.add_argument("--gaussian", action="store_true", help="SSIM with the Gaussian 11 x 11 window")
    p.add_argument("--gain", type=float, default=4.0, help="heatmap gain")
    out(p)
    p = sub.add_parser("thumbs", help="thumbnail, blur, greyscale, value groups, silhouette and edge panels")
    p.add_argument("image")
    p.add_argument("--size", default="96x54", help="delivery thumbnail size WxH")
    p.add_argument("--blur", type=float, default=0.02, help="blur sigma as a fraction of the long side")
    p.add_argument("--groups", type=int, default=4, help="number of value groups")
    p.add_argument("--silhouette-threshold", type=float, default=0.5)
    out(p)
    p = sub.add_parser("seam", help="loop seam and return-frame candidates for a frame folder")
    p.add_argument("dir", help="folder of frames in order")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--fps", type=float, default=24.0, help="frame rate, to report times")
    p.add_argument("--from-fraction", type=float, default=0.6, help="search return frames from this fraction of the sequence onward")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--pop-ratio", type=float, default=3.0, help="wrap step over median step that counts as a pop")
    p.add_argument("--output", help="also write the JSON report here")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("contrast", help="text contrast against what is behind it, frame by frame")
    p.add_argument("source", help="a frame folder or one image")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--box", required=True, help="x0,y0,x1,y1 region containing the text and what is behind it")
    p.add_argument("--text-colour", required=True, help="the text colour, #rrggbb")
    p.add_argument("--ink-tolerance", type=float, default=40.0, help="RGB distance within which a pixel counts as the text itself")
    p.add_argument("--min-ratio", type=float, default=4.5, help="4.5 for normal text, 3 for large text and non-text parts")
    p.add_argument("--percentile", type=float, default=2.0, help="low percentile of the ratios used as the worst case")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("cvd", help="colour-vision simulation and colour-pair distances")
    p.add_argument("image", nargs="?")
    p.add_argument("--type", choices=["protan", "deutan", "tritan", "all"], default="all")
    p.add_argument("--colours", nargs="+", help="colours (#rrggbb) whose distances are compared before and after simulation")
    p.add_argument("--min-delta-e", type=float, default=10.0, help="CIELAB distance below which two colours are confusable")
    p.add_argument("--out-dir")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("flash", help="general-flash screening of a frame sequence")
    p.add_argument("dir")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--luminance-step", type=float, default=0.1, help="relative luminance change that counts (default 0.1)")
    p.add_argument("--area-fraction", type=float, default=0.0278, help="share of the frame that must change (default 0.0278, 21,824 of 1024 x 768 px)")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("ramp", help="colour transition profile in sRGB, linear light, Oklab or Oklch")
    p.add_argument("start", help="#rrggbb")
    p.add_argument("end", help="#rrggbb")
    p.add_argument("--space", choices=["srgb", "linear", "oklab", "oklch"], default="oklch")
    p.add_argument("--compare", action="store_true", help="all four spaces on one sheet")
    p.add_argument("--steps", type=int, default=11)
    p.add_argument("--gamut", choices=["clip", "chroma", "anchor"], default="chroma", help="how an out-of-gamut Oklab/Oklch step is mapped back")
    p.add_argument("--dip-tolerance", type=float, default=0.04)
    p.add_argument("--chroma-tolerance", type=float, default=0.5)
    p.add_argument("--out-dir", help="folder for ramp.png")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("flicker", help="A/B alternation GIF in random order")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--hz", type=float, default=2.0)
    p.add_argument("--cycles", type=int, default=6)
    p.add_argument("--seed", type=int, default=1)
    out(p)
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.command:
            ap.error("choose contact, diff, thumbs, seam, contrast, cvd, flash, ramp, flicker or --self-test")
        if a.command in ("contact", "thumbs", "flicker") and not a.out_dir:
            ap.error(f"{a.command} needs --out-dir")
        if a.command == "cvd" and a.image and not a.out_dir:
            ap.error("cvd with an image needs --out-dir")
        rep = {"contact": cmd_contact, "diff": cmd_diff, "thumbs": cmd_thumbs, "flicker": cmd_flicker, "seam": cmd_seam, "contrast": cmd_contrast, "cvd": cmd_cvd, "flash": cmd_flash, "ramp": cmd_ramp}[a.command](a)
        core.emit_json(rep, a.output, a.force)
        return core.exit_code(rep)
    except (ValueError, OSError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
