#!/usr/bin/env python3
"""Track text and mark contrast through time: keyframed colours, or the actual rendered frames.

Keyframe mode interpolates each pair's foreground and background keys in a chosen space (the same rules
as colour_interpolate.py), composites translucent layers (background over the page, foreground over
the result, source-over in encoded sRGB as browsers do), and samples the whole timeline, so an interval
that fails between two passing keys is found. Each pair gets a criterion: WCAG 2 ratio 4.5 for text,
3.0 for large text (24 px, or 18.66 px bold) and for meaningful non-text marks, none for incidental
content; or an explicit {"wcag": r} or {"apca": Lc}. APCA-W3 0.0.98G-4g Lc is always reported, signed.

Frame mode measures the delivered pixels: for each frame it takes the median relative luminance of the
glyph pixels in a text mask and of a ring around them (or a given background mask), and also a
worst case that pairs the text with the ring's 90th percentile in the unfavourable direction, which is
what a moving, busy background does to a thin stroke.

Both modes report failing intervals with start, end, duration and the worst moment.

Usage:
  contrast_timeline.py spec.json [--output r.json [--force]]
  contrast_timeline.py --self-test
Keyframe spec: {"pairs": [{"name": "title", "fg": [{"t": 0, "colour": "#ffffff"}, ...],
                 "bg": [{"t": 0, "colour": "#1d3557"}, ...], "size_px": 24, "bold": false,
                 "role": "text" | "non-text" | "incidental", "criterion": {"wcag": 4.5}}],
                "space": "oklab", "easing": "linear", "fps": 30 | "samples": 121, "page": "#ffffff"}
  (the older form {"samples": [{"t", "fg", "bg"}], "minimum": 4.5} is still accepted)
Frame spec: {"frames": "renders/", "pattern": "*.png", "fps": 24, "text_mask": "mask.png",
             "background_mask": "ring.png" | "ring_px": 4, "criterion": {"wcag": 4.5}}
Requires numpy (and Pillow for frame mode).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, list_frames, load_json, overall, read_image
from colour_interpolate import parse_keys, path


def criterion_for(pair):
    explicit = pair.get("criterion")
    if explicit:
        if "wcag" in explicit:
            return "wcag", finite(explicit["wcag"], "criterion.wcag", 1, 21)
        if "apca" in explicit:
            return "apca", finite(explicit["apca"], "criterion.apca", 0, 110)
        raise ValueError("criterion must be {'wcag': ratio} or {'apca': Lc}")
    role = pair.get("role", "text")
    if role == "incidental":
        return None, None
    if role == "non-text":
        return "wcag", 3.0
    size = finite(pair.get("size_px", 16), "size_px", 1)
    large = size >= 24 or (bool(pair.get("bold")) and size >= 18.66)
    return "wcag", 3.0 if large else 4.5


def intervals(times, values, passed):
    """Contiguous failing runs -> [{start, end, duration, worst, at}]."""
    runs, start = [], None
    for i, ok in enumerate(passed + [True]):
        if not ok and start is None:
            start = i
        if ok and start is not None:
            seg = range(start, i)
            worst = min(seg, key=lambda k: values[k])
            runs.append({"start": float(times[start]), "end": float(times[i - 1]),
                         "duration": round(float(times[i - 1] - times[start]), 6),
                         "worst": round(float(values[worst]), 3), "at": float(times[worst])})
            start = None
    return runs


def _track(keys_spec, space, ease, times, name):
    if not keys_spec:
        raise ValueError(f"{name}: a colour track needs at least one key")
    if len(keys_spec) == 1:  # a constant colour
        only = dict(keys_spec[0])
        keys_spec = [dict(only, t=float(only.get("t", 0))), dict(only, t=float(only.get("t", 0)) + 1.0)]
    keys = parse_keys({"keys": keys_spec})
    values, alpha = path(keys, space, "shorter", True, ease, times)
    srgb = np.clip(cc.convert(values, space, "srgb"), 0, 1)
    return srgb, alpha


def keyframe_mode(spec):
    pairs = spec.get("pairs")
    if pairs is None and "samples" in spec and isinstance(spec["samples"], list):
        rows = spec["samples"]  # older form: explicit samples, each a full fg/bg pair
        if not rows:
            raise ValueError("samples is empty")
        pairs = [{"name": "samples", "fg": [{"t": r.get("t", i), "colour": r["fg"]} for i, r in enumerate(rows)],
                  "bg": [{"t": r.get("t", i), "colour": r["bg"]} for i, r in enumerate(rows)],
                  "criterion": {"wcag": spec.get("minimum", 4.5)}}]
        explicit_times = np.array([float(r.get("t", i)) for i, r in enumerate(rows)])
    else:
        explicit_times = None
    if not pairs:
        raise ValueError("give pairs (keyframe mode) or frames (frame mode)")
    space = cc.space_name(spec.get("space", "oklab"))
    ease = cc.easing(spec.get("easing"))
    page_v, page_s, _ = cc.colour_from_spec(spec.get("page", "#ffffff"))
    page = np.clip(cc.convert(page_v, page_s, "srgb"), 0, 1)
    results, findings = [], []
    for pair in pairs:
        name = pair.get("name", f"pair{len(results)}")
        all_t = [float(k.get("t", 0)) for k in pair["fg"] + pair["bg"]]
        t0, t1 = min(all_t), max(all_t)
        if explicit_times is not None:
            times = explicit_times
        elif spec.get("fps"):
            fps = finite(spec["fps"], "fps", 1)
            times = np.arange(t0, t1 + 0.5 / fps, 1 / fps)
        else:
            times = np.linspace(t0, t1, int(spec.get("samples", 121)))
        fg, fg_a = _track(pair["fg"], space, ease, times, name)
        bg, bg_a = _track(pair["bg"], space, ease, times, name)
        bg_shown = cc.composite_over(bg, bg_a, page)
        fg_shown = cc.composite_over(fg, fg_a, bg_shown)
        ratio = cc.wcag_ratio(fg_shown, bg_shown)
        lc = cc.apca_lc(fg_shown, bg_shown)
        kind, threshold = criterion_for(pair)
        measure = ratio if kind == "wcag" else np.abs(lc)
        # A foreground faded (almost) out is hidden on purpose, not unreadable; it is reported, not judged.
        visible = fg_a >= finite(pair.get("hidden_below_alpha", 0.05), "hidden_below_alpha", 0, 1)
        passed = [True] * len(times) if kind is None else [bool(v >= threshold or not s) for v, s in zip(measure, visible)]
        runs = intervals(times, list(measure), passed)
        hidden = intervals(times, list(fg_a), [bool(s) for s in visible])
        # Judge the authored keys themselves: a failure that exists only between passing keys is the case
        # a key-by-key check misses, and is named differently from a key that already fails.
        key_times = np.array(sorted(set(all_t)))
        kfg, kfg_a = _track(pair["fg"], space, ease, key_times, name)
        kbg, kbg_a = _track(pair["bg"], space, ease, key_times, name)
        kbg_shown = cc.composite_over(kbg, kbg_a, page)
        kfg_shown = cc.composite_over(kfg, kfg_a, kbg_shown)
        kmeasure = cc.wcag_ratio(kfg_shown, kbg_shown) if kind == "wcag" else np.abs(cc.apca_lc(kfg_shown, kbg_shown))
        kvisible = kfg_a >= finite(pair.get("hidden_below_alpha", 0.05), "hidden_below_alpha", 0, 1)
        keys_pass = kind is None or all(bool(v >= threshold or not s) for v, s in zip(np.atleast_1d(kmeasure), kvisible))
        worst = int(np.argmin(np.where(visible, measure, np.inf))) if visible.any() else 0
        result = {"name": name, "criterion": kind, "threshold": threshold, "samples": len(times),
                  "hidden_intervals": [{"start": h["start"], "end": h["end"]} for h in hidden],
                  "min_wcag_ratio": round(float(np.where(visible, ratio, np.inf).min()), 3) if visible.any() else None,
                  "min_wcag_at": float(times[int(np.argmin(np.where(visible, ratio, np.inf)))]) if visible.any() else None,
                  "min_abs_apca_lc": round(float(np.where(visible, np.abs(lc), np.inf).min()), 1) if visible.any() else None,
                  "worst_at": float(times[worst]),
                  "endpoints_pass": bool(passed[0] and passed[-1]), "keys_pass": bool(keys_pass),
                  "failing_intervals": runs}
        results.append(result)
        if runs:
            code = "intermediate-only-failure" if keys_pass else "contrast-below-threshold"
            findings.append(finding("FAIL", code, f"{name}: contrast falls below {kind} {threshold}",
                                    intervals=runs))
    return {"mode": "keyframes", "space": space, "pairs": results}, findings


def _dilate(mask, radius):
    """Binary dilation by a disc, without wrapping at the frame edges."""
    h, w = mask.shape
    padded = np.pad(mask, radius)
    out = np.zeros_like(mask)
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dy * dy + dx * dx <= radius * radius:
                out |= padded[radius + dy:radius + dy + h, radius + dx:radius + dx + w]
    return out


def _mask(path, shape):
    image, _ = read_image(path)
    mask = image[..., 0] > 0.5
    if mask.shape != shape:
        raise ValueError(f"{path} is {mask.shape[::-1]}, frames are {shape[::-1]}")
    return mask


def frame_mode(spec, base):
    folder = Path(spec["frames"])
    folder = folder if folder.is_absolute() else base / folder
    paths = list_frames(folder, spec.get("pattern", "*.png"))
    fps = finite(spec.get("fps", 24), "fps", 1)
    first, _ = read_image(paths[0])
    shape = first.shape[:2]
    text = _mask(base / spec["text_mask"] if not Path(spec["text_mask"]).is_absolute() else spec["text_mask"], shape)
    if not text.any():
        raise ValueError("text mask selects no pixels")
    if spec.get("background_mask"):
        p = spec["background_mask"]
        ring = _mask(base / p if not Path(p).is_absolute() else p, shape)
    else:
        r = int(finite(spec.get("ring_px", 4), "ring_px", 1, 64))
        ring = _dilate(text, r + 2) & ~_dilate(text, 2)
    if not ring.any():
        raise ValueError("background region selects no pixels")
    kind, threshold = criterion_for({"criterion": spec.get("criterion"), "role": spec.get("role", "text"),
                                     "size_px": spec.get("size_px", 16), "bold": spec.get("bold")})
    times, typical, worst_case, lcs = [], [], [], []
    for index, p in enumerate(paths):
        image, info = read_image(p)
        rgb = np.clip(image[..., :3], 0, 1)
        y = cc.relative_luminance(rgb)
        yt, yb = float(np.median(y[text])), float(np.median(y[ring]))
        hostile = float(np.percentile(y[ring], 90 if yt > yb else 10))
        typical.append((max(yt, yb) + 0.05) / (min(yt, yb) + 0.05))
        worst_case.append((max(yt, hostile) + 0.05) / (min(yt, hostile) + 0.05))
        t_rgb = np.median(rgb[text], axis=0)
        b_rgb = np.median(rgb[ring], axis=0)
        lcs.append(float(cc.apca_lc(t_rgb, b_rgb)))
        times.append(index / fps)
    measure = typical if kind != "apca" else [abs(v) for v in lcs]
    passed = [True] * len(times) if kind is None else [v >= threshold for v in measure]
    runs = intervals(np.array(times), measure, passed)
    hostile_runs = intervals(np.array(times), worst_case, [v >= threshold for v in worst_case]) if kind == "wcag" else []
    result = {"mode": "frames", "frames": len(paths), "fps": fps, "criterion": kind, "threshold": threshold,
              "text_pixels": int(text.sum()), "background_pixels": int(ring.sum()),
              "min_typical_ratio": round(min(typical), 3), "min_worst_case_ratio": round(min(worst_case), 3),
              "min_abs_apca_lc": round(min(abs(v) for v in lcs), 1),
              "failing_intervals": runs, "worst_case_failing_intervals": hostile_runs,
              "note": "frames are read as encoded sRGB; masks must match the frames' pixel grid"}
    findings = []
    if runs:
        findings.append(finding("FAIL", "contrast-below-threshold", "rendered contrast falls below the criterion",
                                intervals=runs))
    elif hostile_runs:
        findings.append(finding("WARN", "busy-background", "the brightest (or darkest) tenth of the surrounding "
                                "background drops below the criterion", intervals=hostile_runs))
    return result, findings


def analyse(spec, base=Path(".")):
    if spec.get("frames"):
        result, findings = frame_mode(spec, base)
    else:
        result, findings = keyframe_mode(spec)
    return {"tool": "contrast_timeline", **result, "findings": findings, "status": overall(findings),
            "note": "A ratio is one necessary check; size, weight, blur, exposure time and the viewer still decide readability."}


def _self_test():
    import tempfile
    from _colour_io import write_image
    legacy = analyse({"samples": [{"t": 0, "fg": "#ffffff", "bg": "#000000"}, {"t": 1, "fg": "#777777", "bg": "#ffffff"}],
                      "minimum": 4.5})
    assert legacy["status"] == "FAIL" and abs(legacy["pairs"][0]["min_wcag_ratio"] - 4.478) < 2e-3, legacy
    swap = analyse({"pairs": [{"name": "swap", "fg": [{"t": 0, "colour": "#000000"}, {"t": 1, "colour": "#ffffff"}],
                               "bg": [{"t": 0, "colour": "#ffffff"}, {"t": 1, "colour": "#000000"}]}], "samples": 41})
    run = swap["findings"][0]
    assert run["code"] == "intermediate-only-failure", swap["findings"]
    assert run["details"]["intervals"][0]["start"] < 0.5 < run["details"]["intervals"][0]["end"]
    middle = analyse({"pairs": [{"name": "mid", "fg": [{"t": 0, "colour": "#ffffff"}, {"t": 2, "colour": "#ffffff"}],
                                 "bg": [{"t": 0, "colour": "#000000"}, {"t": 1, "colour": "#eeeeee"},
                                        {"t": 2, "colour": "#000000"}]}], "samples": 41})
    assert middle["findings"][0]["code"] == "contrast-below-threshold", middle["findings"]   # a key itself fails
    staged = analyse({"pairs": [{"name": "staged",
                                 "fg": [{"t": 0, "colour": "#000000"}, {"t": 0.3, "colour": "#00000000"},
                                        {"t": 0.7, "colour": "#ffffff00"}, {"t": 1, "colour": "#ffffff"}],
                                 "bg": [{"t": 0, "colour": "#ffffff"}, {"t": 0.3, "colour": "#ffffff"},
                                        {"t": 0.7, "colour": "#000000"}, {"t": 1, "colour": "#000000"}]}],
                      "space": "oklab", "samples": 101})
    # Fading text is briefly low in contrast at each end of its fade; the background change itself, staged
    # while the text is hidden, never fails.
    staged_runs = staged["pairs"][0]["failing_intervals"]
    assert staged["pairs"][0]["hidden_intervals"] and staged_runs, staged
    assert all(r["end"] <= 0.3 or r["start"] >= 0.7 for r in staged_runs), staged_runs
    large = analyse({"pairs": [{"fg": [{"t": 0, "colour": "#767676"}], "bg": [{"t": 0, "colour": "#ffffff"}],
                                "size_px": 24}], "samples": 3})
    assert large["pairs"][0]["threshold"] == 3.0 and large["status"] == "PASS", large
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "f").mkdir()
        mask = np.zeros((20, 40, 1))
        mask[8:12, 15:25] = 1
        write_image(tmp / "mask.png", mask)
        for i, level in enumerate([0.0, 0.2, 0.6, 0.9, 0.95, 0.2]):
            frame = np.full((20, 40, 3), level)
            frame[8:12, 15:25] = 1.0
            write_image(tmp / "f" / f"f{i:02d}.png", frame)
        frames = analyse({"frames": "f", "fps": 10, "text_mask": "mask.png", "ring_px": 3}, tmp)
        runs = frames["failing_intervals"]
        assert frames["status"] == "FAIL" and runs[0]["start"] == 0.2 and runs[0]["end"] == 0.4, frames
    try:
        analyse({"pairs": []})
        raise AssertionError("empty pairs accepted")
    except ValueError:
        pass
    return {"status": "PASS", "legacy_ratio": legacy["pairs"][0]["min_wcag_ratio"],
            "swap_interval": run["details"]["intervals"][0], "frame_runs": runs}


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
        emit_json({"tool": "contrast_timeline", "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.output, args.force, sources=[args.spec])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
