#!/usr/bin/env python3
"""Stress an experimental look against how it will actually be shown: a limited palette, a bright room, a
different surround, a saturated accent beside a neutral, and the flash limits.

Subcommands:
  palette     one limited-colour palette for a whole sequence (GIF-style), built from frames that include the rare
              but important states (--priority-frames carry extra weight), applied with or without dither. The
              delivered file is written and read back, and every decoded frame is compared with its source: RMS
              error, Oklab colour difference, the error on the priority frames separately, and the share of pixels
              that change palette entry between source frames that are the same (dither shimmer). Flat colour
              wants no dither; a gradient that bands wants some, and a stable pattern.
  ambient     the same sequence as seen under ambient light and a weaker display: veiling glare added in linear
              light, display peak scaled, a smaller contrast at an angle, a slow response in the darks, and a
              white shift. Reports the dark steps that merge, the saturation kept, the WCAG contrast ratio of
              named colour pairs before and after, and writes the stressed frames and a before and after sheet.
              The model is simple and stated; it shows what to test on a real screen in a real room.
  matched     a saturated colour beside a neutral of the same relative luminance, on a stated surround, with
              their luminance, lightness, Oklab chroma and an A and B swatch image. At equal luminance a more
              chromatic colour tends to look brighter and draw the eye (the Helmholtz-Kohlrausch effect), so the
              pair is for judging by eye; the report flags high chroma.
  appearance  a colour under source viewing conditions mapped to the colour that looks the same under destination
              conditions (white point, adapting luminance, background, surround), by CAM16 forward under one set
              and inverse under the other. Reports the corresponding sRGB, whether it is in gamut, and how far it
              is from simply reusing the colour (Oklab distance).
  flash       the WCAG 2.2 general and red flash screen of a sequence, per second and over the 21,824 CSS px
              area limit, as a screening proxy.

Usage:
  delivery_stress.py palette --input seq/ --colours 32 [--dither none|floyd] [--priority-frames 12,40] [--sample 24]
      --out-gif p.gif [--out-dir decoded/] [--force]
  delivery_stress.py ambient --input seq/ [--glare 0.08] [--brightness 0.6] [--angle-contrast 0.85] [--dark-smear 0.5] [--white-shift 0.05]
      [--pair "#202020=#101010"] --out-dir stressed/ [--sheet s.png] [--force]
  delivery_stress.py matched --colour "#ff3b30" [--surround "#202020"] --output swatch.png [--force]
  delivery_stress.py appearance --colour "#ff3b30" [--src-la 64 --src-yb 20 --src-surround average]
      [--dst-white 96.42,100,82.51 --dst-la 5 --dst-yb 10 --dst-surround dark]
  delivery_stress.py flash --input seq/ [--fps 24] [--css-scale 1]
  delivery_stress.py --self-test
CAM16 is adapted from grading-colour-and-light's `_colour_core.py`, copied and retested here. Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import io
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import (contact_sheet, emit_json, finding, load_sequence, luma, missing, not_run, overall, parse_colour, pick_indices,  # noqa: E402
                     read_image, sequence_digest, to_uint8, write_frames, write_gif, write_png)

TOOL = "delivery_stress"
M_SRGB = [[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]]
D65 = (95.047, 100.0, 108.883)
CAT16 = [[0.401288, 0.650173, -0.051461], [-0.250268, 1.204414, 0.045854], [-0.002079, 0.048952, 0.953127]]
SURROUNDS = {"average": (1.0, 0.69, 1.0), "dim": (0.9, 0.59, 0.9), "dark": (0.8, 0.525, 0.8)}


# ---------------------------------------------------------------- colour
def srgb_to_linear(c):
    import numpy as np
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((np.abs(c) + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    import numpy as np
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.abs(c) ** (1 / 2.4) - 0.055)


def rel_luminance(rgb):
    import numpy as np
    lin = srgb_to_linear(np.asarray(rgb, dtype=np.float64))
    return lin @ np.array([0.2126, 0.7152, 0.0722]) if lin.ndim == 1 else lin[..., :3] @ np.array([0.2126, 0.7152, 0.0722])


def contrast_ratio(y1, y2):
    hi, lo = max(y1, y2), min(y1, y2)
    return (hi + 0.05) / (lo + 0.05)


def to_oklab(rgb):
    import numpy as np
    lin = srgb_to_linear(np.asarray(rgb, dtype=np.float64))
    m1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
    m2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])
    return np.cbrt(lin @ m1.T) @ m2.T


def delta_e_ok(a, b):
    import numpy as np
    return float(np.linalg.norm(to_oklab(a) - to_oklab(b), axis=-1).mean()) if np.ndim(a) > 1 else float(np.linalg.norm(to_oklab(a) - to_oklab(b)))


def chroma_ok(rgb):
    import numpy as np
    lab = to_oklab(rgb)
    return np.hypot(lab[..., 1], lab[..., 2])


class ViewingConditions:
    """CAM16 viewing conditions (Li et al. 2017): white XYZ scaled to Y = 100, adapting luminance L_A in cd/m^2,
    background luminance factor Y_b, and surround (average, dim, dark)."""

    def __init__(self, white=D65, la=64 / math.pi * 0.2, yb=20.0, surround="average"):
        import numpy as np
        self.white = np.asarray(white, float)
        self.la, self.yb = float(la), float(yb)
        self.f, self.c, self.nc = SURROUNDS[surround]
        k = 1 / (5 * self.la + 1)
        self.fl = 0.2 * k ** 4 * 5 * self.la + 0.1 * (1 - k ** 4) ** 2 * (5 * self.la) ** (1 / 3)
        self.n = self.yb / self.white[1]
        self.z = 1.48 + math.sqrt(self.n)
        self.nbb = self.ncb = 0.725 * self.n ** -0.2
        self.d = min(max(self.f * (1 - (1 / 3.6) * math.exp((-self.la - 42) / 92)), 0.0), 1.0)
        rgb_w = np.array(CAT16) @ self.white
        self.d_rgb = self.d * self.white[1] / rgb_w + 1 - self.d
        rgb_aw = self._adapt(self.d_rgb * rgb_w)
        self.aw = (2 * rgb_aw[0] + rgb_aw[1] + 0.05 * rgb_aw[2]) * self.nbb

    def _adapt(self, rgb_c):
        import numpy as np
        x = (self.fl * np.abs(rgb_c) / 100) ** 0.42
        return np.sign(rgb_c) * 400 * x / (x + 27.13)


def cam16_forward(xyz, vc):
    import numpy as np
    rgb_a = vc._adapt(vc.d_rgb * (np.asarray(xyz, float) @ np.array(CAT16).T))
    r, g, b = rgb_a[..., 0], rgb_a[..., 1], rgb_a[..., 2]
    a, bb = (11 * r - 12 * g + b) / 11, (r + g - 2 * b) / 9
    u, p2 = (20 * r + 20 * g + 21 * b) / 20, (40 * r + 20 * g + b) / 20
    h = np.degrees(np.arctan2(bb, a)) % 360
    j = 100 * np.maximum(p2 * vc.nbb / vc.aw, 0) ** (vc.c * vc.z)
    e_hue = 0.25 * (np.cos(np.radians(h) + 2) + 3.8)
    t = 50000 / 13 * e_hue * vc.nc * vc.ncb * np.hypot(a, bb) / (u + 0.305)
    alpha = t ** 0.9 * (1.64 - 0.29 ** vc.n) ** 0.73
    return {"J": j, "C": alpha * np.sqrt(j / 100), "h": h}


def cam16_inverse(j, c, h, vc):
    import numpy as np
    j, c, h = (np.asarray(x, float) for x in (j, c, h))
    alpha = np.where((c == 0) | (j == 0), 0.0, c / np.sqrt(np.maximum(j, 1e-12) / 100))
    t = (alpha / (1.64 - 0.29 ** vc.n) ** 0.73) ** (1 / 0.9)
    hr = np.radians(h)
    e_hue = 0.25 * (np.cos(hr + 2) + 3.8)
    ac = vc.aw * (np.maximum(j, 0) / 100) ** (1 / (vc.c * vc.z))
    p1, p2 = e_hue * 50000 / 13 * vc.nc * vc.ncb, ac / vc.nbb
    hs, hc = np.sin(hr), np.cos(hr)
    gamma = 23 * (p2 + 0.305) * t / (23 * p1 + 11 * t * hc + 108 * t * hs)
    a, b = gamma * hc, gamma * hs
    rgb_a = np.stack([(460 * p2 + 451 * a + 288 * b) / 1403, (460 * p2 - 891 * a - 261 * b) / 1403, (460 * p2 - 220 * a - 6300 * b) / 1403], axis=-1)
    base = np.maximum(0, 27.13 * np.abs(rgb_a) / (400 - np.abs(rgb_a)))
    rgb_c = np.sign(rgb_a) * 100 / vc.fl * base ** (1 / 0.42)
    return (rgb_c / vc.d_rgb) @ np.linalg.inv(np.array(CAT16)).T


def srgb_to_xyz100(rgb):
    import numpy as np
    return srgb_to_linear(rgb) @ np.array(M_SRGB).T * 100.0


def xyz100_to_srgb(xyz):
    import numpy as np
    return linear_to_srgb(np.asarray(xyz) / 100.0 @ np.linalg.inv(np.array(M_SRGB)).T)


# ---------------------------------------------------------------- palette
def quantise_with(frames, colours, dither, priority, sample, weight=4):
    import numpy as np
    from PIL import Image
    n = len(frames)
    picks = list(range(n)) if sample >= n else pick_indices(n, sample)
    chosen = list(picks) + [i for i in priority if 0 <= i < n for _ in range(weight)]
    h, w = frames[0].shape[:2]
    tile = Image.new("RGB", (w, h * len(chosen)))
    for k, i in enumerate(chosen):
        tile.paste(Image.fromarray(to_uint8(frames[i])), (0, k * h))
    pal = tile.quantize(colors=colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    mode = Image.Dither.FLOYDSTEINBERG if dither == "floyd" else Image.Dither.NONE
    out = [Image.fromarray(to_uint8(f)).quantize(palette=pal, dither=mode) for f in frames]
    return pal, out


def cmd_palette(a):
    import numpy as np
    from PIL import Image
    seq = load_sequence(a.input, a.fps)
    frames = seq.frames
    priority = [int(v) for v in a.priority_frames.split(",")] if a.priority_frames else []
    pal, quantised = quantise_with(frames, a.colours, a.dither, priority, a.sample)
    findings = []
    # deliver, read back, compare
    written = [max(20, int(round(d / 10.0)) * 10) for d in seq.durations_ms]
    buf = io.BytesIO()
    quantised[0].save(buf, format="GIF", save_all=True, append_images=quantised[1:], duration=written, loop=0, disposal=1, optimize=False)
    if a.out_gif:
        from _exp_io import write_bytes
        gif_path = write_bytes(a.out_gif, buf.getvalue(), a.force)
    else:
        gif_path = None
    back = load_sequence_from_bytes(buf.getvalue(), written)
    if len(back) != len(frames):
        findings.append(finding("FAIL", "frame-count", f"the delivered file has {len(back)} frames, the source {len(frames)}"))
    err, de, rows = [], [], []
    for i, (f, g) in enumerate(zip(frames, back)):
        rms = float(np.sqrt(np.mean((f - g) ** 2)))
        d = delta_e_ok(f.reshape(-1, 3)[::7], g.reshape(-1, 3)[::7])
        err.append(rms)
        de.append(d)
        rows.append({"frame": i, "rms_error": rms, "delta_e_ok_mean": d, "priority": i in priority})
    pri = [r for r in rows if r["priority"]]
    # dither shimmer: index changes where consecutive source frames are the same
    idx = [np.asarray(q) for q in quantised]
    flips, comparable = 0, 0
    for i in range(1, len(frames)):
        same = np.abs(frames[i] - frames[i - 1]).max(axis=-1) < 0.004
        comparable += int(same.sum())
        flips += int(((idx[i] != idx[i - 1]) & same).sum())
    flip = flips / comparable if comparable else 0.0
    used = len(set(np.concatenate([i.ravel() for i in idx]).tolist()))
    if flip > a.max_shimmer:
        findings.append(finding("WARN", "dither-shimmer", f"{flip:.2%} of pixels that are the same in consecutive source frames change palette entry (limit {a.max_shimmer:.1%}): "
                                "the dither crawls. Turn dither off for flat colour, or use a stable pattern"))
    if pri and max(r["delta_e_ok_mean"] for r in pri) > 2 * float(np.median(de)) + 0.01:
        findings.append(finding("WARN", "important-state-lost", "the priority frames are rendered much worse than the rest: give those states more palette weight or more colours",
                                frames=[r["frame"] for r in pri]))
    worst = max(rows, key=lambda r: r["delta_e_ok_mean"])
    report = {"tool": TOOL, "operation": "palette", "frames": len(frames), "colours_requested": a.colours, "colours_used": used,
              "dither": a.dither, "priority_frames": priority, "palette_built_from_frames": len(set(pick_indices(len(frames), a.sample))) + len(priority),
              "error": {"rms_mean": float(np.mean(err)), "rms_max": float(np.max(err)), "delta_e_ok_mean": float(np.mean(de)),
                        "delta_e_ok_priority_max": max((r["delta_e_ok_mean"] for r in pri), default=None), "worst_frame": worst["frame"]},
              "dither_shimmer_share": flip, "delivered_gif": gif_path, "sequence_sha256_source": sequence_digest(frames),
              "frames_detail": rows if a.detail else None,
              "findings": findings or [finding("PASS", "palette-holds", "the delivered frames stay close to the source and nothing shimmers")]}
    if a.out_dir:
        write_frames(a.out_dir, back, "decoded_", a.force)
        report["decoded_dir"] = str(Path(a.out_dir).resolve())
    report["status"] = overall(findings)
    return report


def load_sequence_from_bytes(data, written=None):
    """Decode a GIF to one frame per source frame. The GIF writer merges identical neighbouring frames into one with a longer
    delay; with the delays that were written, each merged frame is repeated to restore the source frame count."""
    import numpy as np
    from PIL import Image, ImageSequence
    from _exp_io import to_rgb
    im = Image.open(io.BytesIO(data))
    decoded = [(to_rgb(np.asarray(f.convert("RGBA"), dtype=np.float64) / 255.0), int(f.info.get("duration", 0))) for f in ImageSequence.Iterator(im)]
    if not written:
        return [d for d, _ in decoded]
    out, k = [], 0
    for frame, delay in decoded:
        acc = 0
        while k < len(written) and acc + written[k] <= delay:
            out.append(frame)
            acc += written[k]
            k += 1
        if acc == 0 and k < len(written):          # a delay shorter than the next written one: keep one frame
            out.append(frame)
            k += 1
    return out


# ---------------------------------------------------------------- ambient
def stress_frames(frames, glare, brightness, angle_contrast, dark_smear, white_shift):
    import numpy as np
    out, prev = [], None
    gain = np.array([1.0 + white_shift, 1.0, 1.0 - white_shift])
    for f in frames:
        lin = srgb_to_linear(f) * brightness                    # a weaker display
        lin = lin * gain                                         # a shifted white
        lin = (lin + glare) / (brightness + glare)               # ambient light reflected off the glass, then re-normalised
        lin = lin.mean() + (lin - lin.mean()) * angle_contrast   # contrast lost at an angle
        lin = np.clip(lin, 0.0, 1.0)
        if dark_smear > 0 and prev is not None:
            slow = (lin > prev) & (prev < 0.1)
            lin = np.where(slow, prev + (1 - dark_smear) * (lin - prev), lin)   # darks rise slowly
        prev = lin
        out.append(np.clip(linear_to_srgb(lin), 0, 1))
    return out


def cmd_ambient(a):
    import numpy as np
    seq = load_sequence(a.input, a.fps)
    frames = seq.frames
    stressed = stress_frames(frames, a.glare, a.brightness, a.angle_contrast, a.dark_smear, a.white_shift)
    findings = []
    # dark steps: distinct 8-bit levels in the darkest part of the source, before and after
    def dark_levels(fs):
        v = to_uint8(np.stack([luma(f) for f in fs]))
        return len(np.unique(v[v < 40]))
    before, after = dark_levels(frames), dark_levels(stressed)
    merged = 0 if before == 0 else 1 - after / before
    if merged > a.max_dark_merge:
        findings.append(finding("WARN", "dark-detail-merges", f"{merged:.0%} of the distinct dark levels (below 40 of 255) merge under these conditions: shadow detail will "
                                "read as one black. Lift the darks, or do not rely on them", before=before, after=after))
    chroma_b = float(np.mean([chroma_ok(f.reshape(-1, 3)[::11]).mean() for f in frames]))
    chroma_a = float(np.mean([chroma_ok(f.reshape(-1, 3)[::11]).mean() for f in stressed]))
    kept = chroma_a / chroma_b if chroma_b > 0 else 1.0
    if kept < a.min_saturation_kept:
        findings.append(finding("WARN", "saturation-lost", f"only {kept:.0%} of the Oklab chroma survives (limit {a.min_saturation_kept:.0%}): a look that depends on saturated colour "
                                "will wash out in this room"))
    pairs = []
    flat_lin = [(a.glare / (a.brightness + a.glare))]
    for p in a.pair or []:
        if "=" not in p:
            raise ValueError(f"--pair expects FG=BG colours, got {p!r}")
        c1, c2 = (parse_colour(x) for x in p.split("=", 1))
        y1, y2 = rel_luminance(c1), rel_luminance(c2)
        s1 = stress_frames([np.tile(np.array(c1), (4, 4, 1))], a.glare, a.brightness, a.angle_contrast, 0.0, a.white_shift)[0][0, 0]
        s2 = stress_frames([np.tile(np.array(c2), (4, 4, 1))], a.glare, a.brightness, a.angle_contrast, 0.0, a.white_shift)[0][0, 0]
        row = {"pair": p, "contrast_before": contrast_ratio(y1, y2), "contrast_after": contrast_ratio(rel_luminance(s1), rel_luminance(s2)),
               "delta_e_ok_before": delta_e_ok(c1, c2), "delta_e_ok_after": delta_e_ok(s1, s2)}
        pairs.append(row)
        if row["contrast_after"] < a.min_pair_contrast <= row["contrast_before"]:
            findings.append(finding("WARN", "pair-contrast-lost", f"{p}: contrast {row['contrast_before']:.2f}:1 in the proof falls to {row['contrast_after']:.2f}:1 in these conditions "
                                    f"(needs {a.min_pair_contrast:g}:1). Test it on the real screen in the real room", pair=p))
    report = {"tool": TOOL, "operation": "ambient", "conditions": {"glare": a.glare, "brightness": a.brightness, "angle_contrast": a.angle_contrast,
                                                                 "dark_smear": a.dark_smear, "white_shift": a.white_shift},
              "model": "linear-light: scale by display brightness, shift white, add glare and renormalise, scale contrast about the mean, slow dark rise, re-encode sRGB",
              "dark_levels": {"before": before, "after": after, "merged_share": merged}, "chroma_kept": kept, "pairs": pairs,
              "findings": findings or [finding("PASS", "holds-under-conditions", "dark detail, saturation and the named pairs survive these conditions")],
              "note": "a simple model of conditions to test, not a measurement of any screen or room"}
    if a.out_dir:
        write_frames(a.out_dir, stressed, "stressed_", a.force)
        report["stressed_dir"] = str(Path(a.out_dir).resolve())
    if a.sheet:
        idx = pick_indices(len(frames), 6)
        report["sheet"] = write_png(a.sheet, contact_sheet([[frames[i] for i in idx], [stressed[i] for i in idx]], ["proof", "in the room"],
                                                           [f"{i / seq.fps:.2f}s" for i in idx], cell=(150, 100)), a.force)
    report["status"] = overall(findings)
    return report


# ---------------------------------------------------------------- matched
def cmd_matched(a):
    import numpy as np
    col = np.array(parse_colour(a.colour))
    sur = np.array(parse_colour(a.surround))
    y = float(rel_luminance(col))
    g = float(linear_to_srgb(y))
    grey = np.array([g, g, g])
    lab_c, lab_g = to_oklab(col), to_oklab(grey)
    chroma = float(chroma_ok(col))
    findings = []
    if chroma > a.max_chroma:
        findings.append(finding("WARN", "chromatic-draws-the-eye", f"Oklab chroma {chroma:.2f} is high: at the same luminance a colour this chromatic tends to look brighter than the neutral "
                                "and pull attention. Judge the pair by eye on the real surround, then lower chroma, reduce the area or darken the surround if it dominates"))
    report = {"tool": TOOL, "operation": "matched", "colour": a.colour, "relative_luminance": y, "matched_neutral_srgb": [round(float(v), 4) for v in grey],
              "oklab_lightness": {"colour": float(lab_c[0]), "neutral": float(lab_g[0])}, "oklab_chroma": chroma,
              "surround": a.surround, "contrast_with_surround": {"colour": contrast_ratio(y, float(rel_luminance(sur))), "neutral": contrast_ratio(y, float(rel_luminance(sur)))},
              "findings": findings or [finding("PASS", "modest-chroma", "chroma is low enough that the match should hold; still judge it by eye")],
              "note": "equal luminance does not mean equal apparent brightness; this pair is for looking at"}
    if a.output:
        h, w = 160, 320
        img = np.zeros((h, w, 3)) + sur
        img[30:130, 30:140] = col
        img[30:130, 180:290] = grey
        report["swatch"] = write_png(a.output, img, a.force)
    report["status"] = overall(findings)
    return report


# ---------------------------------------------------------------- appearance
def cmd_appearance(a):
    import numpy as np
    col = np.array(parse_colour(a.colour))
    src = ViewingConditions(D65, a.src_la, a.src_yb, a.src_surround)
    dw = tuple(float(v) for v in a.dst_white.split(","))
    dst = ViewingConditions(dw, a.dst_la, a.dst_yb, a.dst_surround)
    xyz = srgb_to_xyz100(col)
    cam = cam16_forward(xyz, src)
    out_xyz = cam16_inverse(cam["J"], cam["C"], cam["h"], dst)
    srgb_raw = xyz100_to_srgb(out_xyz)
    in_gamut = bool(np.all(srgb_raw >= -1e-4) and np.all(srgb_raw <= 1 + 1e-4))
    clipped = np.clip(srgb_raw, 0, 1)
    findings = []
    if not in_gamut:
        findings.append(finding("WARN", "out-of-gamut", "the corresponding colour is outside the display's gamut and was clipped; the match is approximate. Reduce chroma or change the "
                                "destination conditions"))
    shift = delta_e_ok(col, clipped)
    report = {"tool": TOOL, "operation": "appearance", "colour": a.colour, "appearance_under_source": {k: float(v) for k, v in cam.items()},
              "corresponding_srgb": [round(float(v), 4) for v in clipped], "corresponding_hex": "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in clipped),
              "unclipped_srgb": [round(float(v), 4) for v in srgb_raw], "in_gamut": in_gamut, "delta_e_ok_from_reusing_the_colour": shift,
              "source": {"white": list(D65), "la": a.src_la, "yb": a.src_yb, "surround": a.src_surround},
              "destination": {"white": list(dw), "la": a.dst_la, "yb": a.dst_yb, "surround": a.dst_surround},
              "findings": findings or [finding("PASS", "corresponding-colour", "the colour that matches in appearance is in gamut")],
              "note": "CAM16 predicts a match under the stated conditions; it does not replace looking at it on the destination"}
    report["status"] = overall(findings)
    return report


def cmd_flash(a):
    from _exp_measure import flash_screen
    seq = load_sequence(a.input, a.fps)
    fl = flash_screen(seq.frames, seq.fps, a.css_scale)
    findings = []
    for kind in ("general", "red"):
        r = fl[kind]
        if r["area_css_px"] > fl["area_limit_css_px"]:
            findings.append(finding("FAIL", kind + "-flash", f"{kind} flashing: {r['max_transitions']} transitions in a second over {r['area_css_px']:.0f} CSS px, above the "
                                    f"{fl['area_limit_css_px']:.0f} px limit. Remove or slow the flicker, shrink its area, or lower its contrast"))
        elif r["max_transitions"] >= 7:
            findings.append(finding("WARN", kind + "-flash-small-area", f"{kind} flashing above three a second in an area under the limit ({r['area_css_px']:.0f} CSS px); avoid it where you can"))
    return {"tool": TOOL, "operation": "flash", "frames": len(seq), "fps": seq.fps, "css_scale": a.css_scale, "screen": fl,
            "findings": findings or [finding("PASS", "no-flash-risk", "no flash pair above the limits found")], "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    import numpy as np
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone)
    from _exp_ops import value_noise
    from _exp_io import stream
    ap = build_parser()
    checks = []
    with tempfile.TemporaryDirectory(prefix="exp_delivery_") as td:
        root = Path(td)
        # palette: blue-ish frames with a rare red highlight in two frames
        rng = stream(1, "p")
        frames = []
        for i in range(30):
            f = np.zeros((40, 60, 3)) + np.array([0.1, 0.2, 0.7]) + value_noise((40, 60), 8.0, rng)[..., None] * 0.04
            if i in (12, 13):
                f[10:30, 20:40] = (0.95, 0.1, 0.1)
            frames.append(np.clip(f, 0, 1))
        write_frames(root / "seq", frames)
        base = ["palette", "--input", str(root / "seq"), "--colours", "8", "--sample", "6"]
        plain = cmd_palette(ap.parse_args(base + ["--dither", "none"]))
        prio = cmd_palette(ap.parse_args(base + ["--dither", "none", "--priority-frames", "12,13", "--detail"]))
        assert prio["error"]["delta_e_ok_priority_max"] < 0.05, prio["error"]
        rows = {r["frame"]: r for r in cmd_palette(ap.parse_args(base + ["--dither", "none", "--detail"]))["frames_detail"]}
        assert rows[12]["delta_e_ok_mean"] > 2 * prio["error"]["delta_e_ok_priority_max"], (rows[12], prio["error"])
        checks.append(f"a rare red highlight is lost from a palette built on a sample (error {rows[12]['delta_e_ok_mean']:.3f}) and kept when its frames carry weight ({prio['error']['delta_e_ok_priority_max']:.3f})")
        # dither shimmer on a gradient with temporal noise
        grad = []
        for i in range(10):
            g = np.tile(np.linspace(0.2, 0.8, 80)[None, :, None], (30, 1, 3)) + stream(i, "n").normals((30, 80, 1)) * 0.002
            grad.append(np.clip(g, 0, 1))
        write_frames(root / "grad", grad)
        d_on = cmd_palette(ap.parse_args(["palette", "--input", str(root / "grad"), "--colours", "6", "--dither", "floyd"]))
        d_off = cmd_palette(ap.parse_args(["palette", "--input", str(root / "grad"), "--colours", "6", "--dither", "none"]))
        assert d_on["dither_shimmer_share"] > d_off["dither_shimmer_share"], (d_on["dither_shimmer_share"], d_off["dither_shimmer_share"])
        checks.append(f"dither shimmer on a noisy gradient: {d_on['dither_shimmer_share']:.1%} with Floyd-Steinberg against {d_off['dither_shimmer_share']:.1%} with none")
        gif_args = ap.parse_args(base + ["--out-gif", str(root / "p.gif")])
        r = cmd_palette(gif_args)
        assert (root / "p.gif").exists() and r["frames"] == 30
        try:
            cmd_palette(gif_args)
        except FileExistsError:
            checks.append("the delivered GIF is read back to measure; an existing file is not overwritten")
        else:
            raise AssertionError("overwrote a GIF")
        # the GIF writer merges identical neighbouring frames; the read-back restores the source frame count
        held = frames[:6] + [frames[6]] * 8 + frames[7:12]
        write_frames(root / "held", held)
        hr = cmd_palette(ap.parse_args(["palette", "--input", str(root / "held"), "--colours", "8", "--sample", "6"]))
        assert hr["status"] != "FAIL" and hr["frames"] == len(held), hr["findings"]
        checks.append("a sequence with an eight-frame hold is delivered and read back frame for frame")
        # ambient: glare lifts blacks, contrast ratio follows the WCAG formula
        dark = [np.tile(np.linspace(0.0, 0.15, 64)[None, :, None], (8, 1, 3)) for _ in range(3)]
        write_frames(root / "dark", dark)
        amb = cmd_ambient(ap.parse_args(["ambient", "--input", str(root / "dark"), "--glare", "0.1", "--brightness", "0.6", "--pair", "#202020=#101010", "--sheet", str(root / "amb.png"),
                                         "--out-dir", str(root / "stressed")]))
        assert amb["dark_levels"]["after"] < amb["dark_levels"]["before"] and any(f["code"] == "dark-detail-merges" for f in amb["findings"]), amb["dark_levels"]
        y1, y2 = rel_luminance((0.2, 0.2, 0.2)), rel_luminance((0.0627, 0.0627, 0.0627))
        assert abs(amb["pairs"][0]["contrast_before"] - contrast_ratio(float(rel_luminance(parse_colour("#202020"))), float(rel_luminance(parse_colour("#101010"))))) < 1e-9
        assert amb["pairs"][0]["contrast_after"] < amb["pairs"][0]["contrast_before"]
        checks.append(f"glare 0.1 on a 0.6 display merges dark levels ({amb['dark_levels']['before']} to {amb['dark_levels']['after']}) and cuts a pair's contrast {amb['pairs'][0]['contrast_before']:.2f} to {amb['pairs'][0]['contrast_after']:.2f}")
        ident = stress_frames(dark, 0.0, 1.0, 1.0, 0.0, 0.0)
        assert max(float(np.abs(x - y).max()) for x, y in zip(ident, dark)) < 1e-9
        checks.append("zero glare, full brightness and full contrast leave the frames unchanged")
        # matched
        m = cmd_matched(ap.parse_args(["matched", "--colour", "#00ff00", "--output", str(root / "m.png")]))
        assert abs(m["relative_luminance"] - 0.7152) < 1e-4 and abs(m["matched_neutral_srgb"][0] - float(linear_to_srgb(0.7152))) < 1e-3
        assert any(f["code"] == "chromatic-draws-the-eye" for f in m["findings"]) and (root / "m.png").exists()
        low = cmd_matched(ap.parse_args(["matched", "--colour", "#808080"]))
        assert low["status"] == "PASS"
        checks.append("a pure green has relative luminance 0.7152 and a matched grey of the same luminance; high chroma is flagged and a grey is not")
        # appearance: same conditions leave the colour alone, a white maps to the destination white, round trip is exact
        same = cmd_appearance(ap.parse_args(["appearance", "--colour", "#3b82f6", "--src-la", "12.7323954", "--dst-white", "95.047,100,108.883", "--dst-la", "12.7323954", "--dst-yb", "20", "--dst-surround", "average"]))
        assert same["delta_e_ok_from_reusing_the_colour"] < 1e-4, same
        src = ViewingConditions(D65, 12.7323954, 20.0, "average")
        xyz = srgb_to_xyz100(np.array([0.3, 0.5, 0.8]))
        cam = cam16_forward(xyz, src)
        assert np.abs(cam16_inverse(cam["J"], cam["C"], cam["h"], src) - xyz).max() < 1e-6
        dst = cmd_appearance(ap.parse_args(["appearance", "--colour", "#3b82f6", "--dst-la", "3", "--dst-yb", "5", "--dst-surround", "dark"]))
        assert dst["delta_e_ok_from_reusing_the_colour"] > 0.02, dst
        checks.append(f"CAM16 forward then inverse round-trips to 1e-6; the same conditions leave a colour alone; a dark surround moves it ({dst['delta_e_ok_from_reusing_the_colour']:.3f} Oklab)")
        # flash
        write_frames(root / "blink", [np.full((120, 200, 3), 0.0 if i % 2 == 0 else 1.0) for i in range(24)])
        fl = cmd_flash(ap.parse_args(["flash", "--input", str(root / "blink")]))
        assert fl["status"] == "FAIL" and fl["screen"]["general"]["max_transitions"] >= 20
        write_frames(root / "calm", [np.full((120, 200, 3), 0.5 + 0.02 * i) for i in range(24)])
        assert cmd_flash(ap.parse_args(["flash", "--input", str(root / "calm")]))["status"] == "PASS"
        checks.append("a full-frame 12 Hz blink fails the flash screen and a slow brightening passes")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("palette")
    p.add_argument("--input", required=True)
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--colours", type=int, default=32)
    p.add_argument("--dither", choices=["none", "floyd"], default="none")
    p.add_argument("--priority-frames")
    p.add_argument("--sample", type=int, default=24, help="frames the palette is built from (evenly spread), plus the priority frames")
    p.add_argument("--max-shimmer", type=float, default=0.005)
    p.add_argument("--out-gif")
    p.add_argument("--out-dir")
    p.add_argument("--detail", action="store_true")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("ambient")
    p.add_argument("--input", required=True)
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--glare", type=float, default=0.05, help="reflected ambient light as a share of the peak display luminance")
    p.add_argument("--brightness", type=float, default=0.7, help="display peak as a share of the one the proof was made on")
    p.add_argument("--angle-contrast", type=float, default=1.0)
    p.add_argument("--dark-smear", type=float, default=0.0, help="0 to 1, how slowly dark pixels rise")
    p.add_argument("--white-shift", type=float, default=0.0)
    p.add_argument("--pair", action="append", help="FG=BG colours whose contrast is checked, repeatable")
    p.add_argument("--min-pair-contrast", type=float, default=3.0)
    p.add_argument("--max-dark-merge", type=float, default=0.3)
    p.add_argument("--min-saturation-kept", type=float, default=0.6)
    p.add_argument("--out-dir")
    p.add_argument("--sheet")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("matched")
    p.add_argument("--colour", required=True)
    p.add_argument("--surround", default="#202020")
    p.add_argument("--max-chroma", type=float, default=0.15)
    p.add_argument("--output", help="PNG swatch of the colour beside its neutral")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("appearance")
    p.add_argument("--colour", required=True)
    p.add_argument("--src-la", type=float, default=64 / math.pi * 0.2)
    p.add_argument("--src-yb", type=float, default=20.0)
    p.add_argument("--src-surround", choices=list(SURROUNDS), default="average")
    p.add_argument("--dst-white", default="96.42,100,82.51")
    p.add_argument("--dst-la", type=float, default=5.0)
    p.add_argument("--dst-yb", type=float, default=10.0)
    p.add_argument("--dst-surround", choices=list(SURROUNDS), default="dark")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("flash")
    p.add_argument("--input", required=True)
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--css-scale", type=float, default=1.0)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose palette, ambient, matched, appearance or flash, or --self-test")
    gone = missing("numpy", "PIL")
    if gone:
        emit_json(not_run(TOOL, gone, a.cmd))
        return 0
    try:
        report = {"palette": cmd_palette, "ambient": cmd_ambient, "matched": cmd_matched, "appearance": cmd_appearance, "flash": cmd_flash}[a.cmd](a)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    out = None if a.cmd == "matched" else getattr(a, "output", None)
    try:
        emit_json(report, out, a.force)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
