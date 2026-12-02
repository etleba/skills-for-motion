#!/usr/bin/env python3
"""Measure luminance change through time: modulation of sampled values, and flash screening of real frames.

samples mode takes timed luminance values (any source: a light rig's intensity curve, a region's mean,
a measured display) and reports mean, Michelson modulation depth, peak and RMS step between samples and
the dominant modulation frequency (DFT; samples should be roughly even in time). max_step and
max_modulation are your own limits.

frames mode decodes rendered frames (encoded sRGB by default; linear .npy/.hdr with "encoding": "linear")
and reports, per region of a grid, mean relative luminance modulation, steps and dominant frequency, then
screens for flashing the way WCAG 2.2 defines it:
  - general flash: a pair of opposing relative-luminance changes of at least 0.1 where the darker state
    is below 0.80; red flash: a pair of opposing transitions involving a saturated red (R/(R+G+B) >= 0.8)
    whose CIE 1976 u'v' chromaticity differs by more than 0.2;
  - content fails when more than three flashes (seven or more transitions) fall in any one-second window
    and the pixels doing so cover more than the area limit at the same time.
The area limit is either WCAG's (25% of a 10-degree field, taken as 341 x 256 CSS px, i.e. 21,824 CSS px^2,
with css_px_per_frame_px for how big a frame pixel is on screen) or the broadcast form (25% of the
frame). Frames are reduced by block averaging for the screen (max_width), which lowers the amplitude of
fine patterns; the report says by how much it reduced. This is a screening aid, not a certified analysis.

Usage:
  luminance_flicker.py spec.json [--output r.json [--force]]
  luminance_flicker.py --self-test
Samples spec: {"samples": [{"t": 0, "luminance": 0.5}, ...], "max_step": 0.2, "max_modulation": 0.3}
Frames spec: {"frames": "renders/", "pattern": "*.png", "fps": 25, "encoding": "srgb", "grid": [4, 4],
              "area": "wcag" | "broadcast", "css_px_per_frame_px": 1.0, "loops": 1, "max_width": 320}
Requires numpy (Pillow for 8-bit frames).
"""
from __future__ import annotations

import argparse
import math
import statistics
import sys
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, list_frames, load_json, overall, read_image


def modulation(times, values):
    """Mean, Michelson depth, steps and dominant frequency of one series."""
    values = np.asarray(values, float)
    steps = np.abs(np.diff(values))
    mean = float(values.mean())
    depth = float((values.max() - values.min()) / max(values.max() + values.min(), 1e-12))
    dt = float(np.median(np.diff(times))) if len(times) > 1 else 1.0
    centred = values - mean
    spectrum = np.abs(np.fft.rfft(centred))
    k = int(np.argmax(spectrum[1:]) + 1) if len(spectrum) > 1 else 0
    freq = k / (len(values) * dt) if k and spectrum[k] > 1e-12 else 0.0
    return {"mean": round(mean, 6), "modulation_depth_michelson": round(depth, 6),
            "peak_step": round(float(steps.max()), 6) if len(steps) else 0.0,
            "rms_step": round(float(np.sqrt(np.mean(steps ** 2))), 6) if len(steps) else 0.0,
            "dominant_frequency_hz": round(freq, 4)}


def samples_mode(spec):
    raw = spec.get("samples", [])
    if len(raw) < 4:
        raise ValueError("samples mode needs at least four samples")
    rows = [(finite(s.get("t"), f"samples[{i}].t"), finite(s.get("luminance", s.get("value")), f"samples[{i}].luminance"))
            for i, s in enumerate(raw)]
    rows.sort()
    times = [t for t, _ in rows]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("sample times must be distinct")
    gaps = np.diff(times)
    result = {"mode": "samples", **modulation(times, [v for _, v in rows]),
              "uneven_sampling": bool(gaps.max() > 1.5 * gaps.min())}
    findings = []
    if spec.get("max_step") is not None and result["peak_step"] > finite(spec["max_step"], "max_step", 0):
        findings.append(finding("WARN", "luminance-step", "an adjacent step exceeds the authored limit", peak=result["peak_step"]))
    if spec.get("max_modulation") is not None and result["modulation_depth_michelson"] > finite(spec["max_modulation"], "max_modulation", 0):
        findings.append(finding("WARN", "modulation-depth", "modulation depth exceeds the authored limit",
                                depth=result["modulation_depth_michelson"]))
    if result["uneven_sampling"]:
        findings.append(finding("WARN", "uneven-sampling", "samples are unevenly spaced; the frequency estimate is approximate"))
    return result, findings


def _transitions(series, threshold, darker_below, red=None, uv=None):
    """Per pixel, mark frames where luminance (or red state) reverses by a qualifying change.

    series: T x P relative luminance. A transition is counted when the value moves at least `threshold`
    from the last extreme in the direction opposite to the previous transition, with the darker of the two
    states below `darker_below`. For red flashes, `red` (T x P bool, saturated red) and `uv` (T x P x 2)
    replace luminance: a transition is a change into or out of saturated red with u'v' distance > 0.2."""
    t_count, p = series.shape
    marks = np.zeros((t_count, p), dtype=bool)
    extreme = series[0].copy()
    direction = np.zeros(p)
    if red is not None:
        state, anchor = red[0].copy(), uv[0].copy()
        for t in range(1, t_count):
            changed = (red[t] != state) & (np.linalg.norm(uv[t] - anchor, axis=-1) > 0.2) & (red[t] | state)
            marks[t] = changed
            state = np.where(changed, red[t], state)
            anchor = np.where(changed[:, None], uv[t], anchor)
        return marks
    low, high = extreme.copy(), extreme.copy()  # before the first transition, track both extremes
    for t in range(1, t_count):
        y = series[t]
        start = direction == 0
        low, high = np.where(start, np.minimum(low, y), low), np.where(start, np.maximum(high, y), high)
        ref_up = np.where(start, low, extreme)
        ref_down = np.where(start, high, extreme)
        up = (y - ref_up >= threshold) & (direction <= 0) & (np.minimum(y, ref_up) < darker_below)
        down = (ref_down - y >= threshold) & (direction >= 0) & (np.minimum(y, ref_down) < darker_below) & ~up
        hit = up | down
        marks[t] = hit
        direction = np.where(up, 1, np.where(down, -1, direction))
        follow = ((direction > 0) & (y > extreme)) | ((direction < 0) & (y < extreme))
        extreme = np.where(hit | follow, y, extreme)
    return marks


def _windows(marks, window):
    """Count transitions per pixel in every one-second window -> (max area flashing, max count, first time index)."""
    cs = np.concatenate([np.zeros((1, marks.shape[1]), int), np.cumsum(marks, axis=0)])
    best_area, best_count, first = 0, 0, None
    for start in range(0, max(1, marks.shape[0] - window + 1)):
        counts = cs[min(start + window, marks.shape[0])] - cs[start]
        flashing = counts >= 7
        area = int(flashing.sum())
        best_count = max(best_count, int(counts.max()))
        if area > best_area:
            best_area = area
        if area and first is None:
            first = start
    return best_area, best_count, first


def _reduce(image, factor):
    if factor == 1:
        return image
    h, w = (image.shape[0] // factor) * factor, (image.shape[1] // factor) * factor
    return image[:h, :w].reshape(h // factor, factor, w // factor, factor, -1).mean(axis=(1, 3))


def frames_mode(spec, base):
    folder = Path(spec["frames"])
    folder = folder if folder.is_absolute() else base / folder
    paths = list_frames(folder, spec.get("pattern", "*.png"))
    fps = finite(spec.get("fps", 24), "fps", 1)
    loops = int(finite(spec.get("loops", 1), "loops", 1, 100))
    encoding = spec.get("encoding", "srgb")
    first, _ = read_image(paths[0])
    factor = max(1, int(math.ceil(first.shape[1] / finite(spec.get("max_width", 320), "max_width", 16))))
    lum, red, uv = [], [], []
    for p in paths:
        image, _ = read_image(p)
        rgb = _reduce(image[..., :3], factor)
        lin = cc.srgb_decode(np.clip(rgb, 0, 1)) if encoding == "srgb" else np.maximum(rgb, 0)
        y = np.clip(lin @ np.array([0.2126, 0.7152, 0.0722]), 0, None)
        enc = np.clip(rgb, 0, 1) if encoding == "srgb" else cc.srgb_encode(np.clip(lin, 0, 1))
        total = enc.sum(axis=-1)
        red.append((enc[..., 0] / np.where(total > 0, total, 1)) >= 0.8)
        xyz = cc.apply_matrix(cc.rgb_matrices("srgb-linear")[0], lin)
        u, v = cc.uv_prime(xyz)
        uv.append(np.stack([u, v], axis=-1))
        lum.append(np.minimum(y, 1.0))
    lum = np.array(lum * loops)
    red = np.array(red * loops)
    uv = np.array(uv * loops)
    t_count, h, w = lum.shape
    times = np.arange(t_count) / fps
    grid = spec.get("grid", [4, 4])
    gy, gx = int(grid[0]), int(grid[1])
    regions = []
    for r in range(gy):
        for c in range(gx):
            block = lum[:, r * h // gy:(r + 1) * h // gy, c * w // gx:(c + 1) * w // gx].mean(axis=(1, 2))
            regions.append({"row": r, "col": c, **modulation(times, block)})
    whole = modulation(times, lum.mean(axis=(1, 2)))
    window = max(2, int(round(fps)))
    flat = lum.reshape(t_count, -1)
    general = _windows(_transitions(flat, 0.1, 0.8), window)
    red_marks = _transitions(flat, 0.1, 0.8, red=red.reshape(t_count, -1), uv=uv.reshape(t_count, -1, 2))
    red_flash = _windows(red_marks, window)
    px_area = (factor * finite(spec.get("css_px_per_frame_px", 1.0), "css_px_per_frame_px", 0.01)) ** 2
    if spec.get("area", "wcag") == "broadcast":
        limit = 0.25 * h * w
        limit_note = "25% of the frame"
    else:
        limit = 21824.0 / px_area
        limit_note = "21,824 CSS px^2 (25% of a 10-degree field)"
    result = {"mode": "frames", "frames": len(paths), "loops": loops, "fps": fps, "analysis_size": [w, h],
              "reduction_factor": factor, "whole_frame": whole, "regions": regions,
              "area_limit": limit_note, "area_limit_analysis_px": round(limit, 1)}
    findings = []
    for name, (area, count, first_i) in (("general-flash", general), ("red-flash", red_flash)):
        result[name] = {"max_transitions_in_1s": count, "max_flashing_area_analysis_px": area,
                        "max_flashing_fraction_of_frame": round(area / (h * w), 4),
                        "first_flashing_window_s": None if first_i is None else round(first_i / fps, 3)}
        if area > limit:
            findings.append(finding("FAIL", name, f"{name.replace('-', ' ')} above three per second over more than the area "
                                    "limit", **result[name]))
        elif area:
            findings.append(finding("WARN", f"{name}-small-area", f"{name.replace('-', ' ')} above three per second, below "
                                    "the area limit; check the displayed size", **result[name]))
    return result, findings


def analyse(spec, base=Path(".")):
    if spec.get("frames"):
        result, findings = frames_mode(spec, base)
    else:
        result, findings = samples_mode(spec)
    return {"tool": "luminance_flicker", **result, "findings": findings, "status": overall(findings),
            "note": "Screening aid: check the delivered file at its displayed size; it does not certify flash safety."}


def _self_test():
    import tempfile
    from _colour_io import write_image
    legacy = analyse({"samples": [{"t": 0, "luminance": 0.5}, {"t": 0.1, "luminance": 0.7}, {"t": 0.2, "luminance": 0.5},
                                  {"t": 0.3, "luminance": 0.3}, {"t": 0.4, "luminance": 0.5}], "max_modulation": 0.3})
    assert abs(legacy["modulation_depth_michelson"] - 0.4) < 1e-9 and legacy["status"] == "WARN"
    assert abs(legacy["peak_step"] - 0.2) < 1e-9
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        def frames(name, size, values, red=False):
            folder = tmp / name
            folder.mkdir()
            for i, v in enumerate(values):
                colour = (v, 0.0, 0.0) if red else (v, v, v)
                write_image(folder / f"{i:03d}.png", np.ones((size, size, 3)) * np.array(colour))
            return name

        blink = [0.05, 0.9] * 13
        big = analyse({"frames": frames("big", 200, blink), "fps": 25}, tmp)
        assert big["status"] == "FAIL" and big["general-flash"]["max_transitions_in_1s"] >= 7, big["general-flash"]
        small = analyse({"frames": frames("small", 100, blink), "fps": 25}, tmp)
        assert small["status"] == "WARN" and any(f["code"] == "general-flash-small-area" for f in small["findings"])
        slow = analyse({"frames": frames("slow", 200, [0.05] * 6 + [0.9] * 6 + [0.05] * 6 + [0.9] * 7), "fps": 25}, tmp)
        assert slow["status"] == "PASS", slow["findings"]
        reds = analyse({"frames": frames("red", 200, [1.0, 0.0] * 13, red=True), "fps": 25, "area": "broadcast"}, tmp)
        assert any(f["code"] == "red-flash" for f in reds["findings"]), reds["findings"]
        ramp = analyse({"frames": frames("ramp", 64, list(np.linspace(0, 1, 25))), "fps": 25}, tmp)
        assert ramp["status"] == "PASS" and ramp["whole_frame"]["peak_step"] < 0.1
    return {"status": "PASS", "legacy_depth": legacy["modulation_depth_michelson"],
            "big_blink": big["general-flash"], "small_blink_area": small["general-flash"]["max_flashing_area_analysis_px"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.spec:
        parser.error("give a spec JSON or --self-test")
    try:
        report = analyse(load_json(args.spec), Path(args.spec).resolve().parent)
    except (ValueError, KeyError, TypeError, FileNotFoundError) as exc:
        emit_json({"tool": "luminance_flicker", "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.output, args.force, sources=[args.spec])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
