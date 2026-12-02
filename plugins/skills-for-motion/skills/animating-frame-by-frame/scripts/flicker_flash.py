#!/usr/bin/env python3
"""Luminance through a frame sequence: measure exposure flicker, correct it, and screen the result for flashing.

Subcommands:
  measure  each frame's level in stops: a trimmed mean (5-95%) of linear luminance, or of each channel with
           --channel rgb, over pixels unclipped and above black in every frame, or over a static --region such
           as a grey card. Reports frame-to-frame steps, jitter (the RMS second difference over sqrt 6, which
           ignores a steady ramp) and the frames that jump most.
  correct  bring every frame's level to a target taken from a window of neighbours (a straight line through the
           window, so slow changes and ramps are kept; or its mean with --target level) by one gain in linear
           light (or one per channel), write the frames, decode them and measure again. --split starts a new
           run at the given frames, so a lighting cue, a cut or an intended change of exposure is not smoothed
           across. Runs of frames all pushed the same way are reported: that is a real change shorter than the
           window being flattened. A reference region that something passes in front of is reported too.
  flash    screen frames for flashing as WCAG 2.2 defines it: general flashes (opposing changes of relative
           luminance of at least 0.1 where the darker state is below 0.8) and red flashes (transitions into or
           out of saturated red with a u'v' change over 0.2); content fails when more than three flashes (seven
           or more transitions) fall within one second over more than the area limit. The area limit is 21,824
           CSS px^2 (25% of a 10-degree field) scaled by --css-px-per-frame-px, or 25% of the frame with
           --area broadcast. Frames from a manifest are repeated by their durations onto the --fps timeline.

Usage:
  flicker_flash.py measure --frames dir/ [--region x,y,w,h] [--channel luminance|rgb]
  flicker_flash.py correct --frames dir/ --out-dir out/ [--window 9] [--target trend|level] [--region x,y,w,h]
      [--channel luminance|rgb] [--split 20,45] [--bits 8|16] [--force]
  flicker_flash.py flash (--frames dir/ --fps 24 | --manifest m.json --fps 24) [--loops 1] [--area wcag|broadcast]
      [--css-px-per-frame-px 1.0] [--max-width 320]
  flicker_flash.py --self-test
Code values are read as sRGB. A screen is an aid, not a certified analysis: check the delivered file at its
displayed size. Requires numpy (Pillow for 8-bit files).
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _fbf_ops as ops  # noqa: E402
from _fbf_io import (emit_json, fail_report, finding, finite, list_frames, load_json, output_folder, overall,  # noqa: E402
                     parse_region, read_image, write_image)

TOOL = "flicker_flash"
SRGB_TO_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                        [0.0193339, 0.1191920, 0.9503041]])


def _load_linear(path):
    array, info = read_image(path)
    colour, alpha = ops.rgb_of(array)
    return ops.srgb_decode(np.clip(colour, 0, 1)), alpha, info


def _samples(lin, channel, stride, region):
    if region is not None:
        x, y, w, h = region
        lin = lin[y:y + h, x:x + w]
    lin = np.clip(lin[::stride, ::stride], 0, None).reshape(-1, 3)
    values = (lin @ ops.LUMA_709)[:, None] if channel == "luminance" else lin
    low = values[:, 0] if channel == "luminance" else lin.min(axis=-1)
    return values, lin.max(axis=-1), low


def _trimmed_level(values, usable, trim=5.0):
    levels = []
    for c in range(values.shape[-1]):
        v = values[usable, c]
        lo, hi = np.percentile(v, [trim, 100 - trim])
        kept = v[(v >= lo) & (v <= hi)]
        levels.append(math.log2(max(float(kept.mean()), 1e-12)))
    return np.array(levels)


def targets_for(levels, window, target):
    n = len(levels)
    w = min(window, n)
    out = np.empty_like(levels)
    for i in range(n):
        lo = min(max(0, i - w // 2), n - w)
        seg = levels[lo:lo + w]
        if target == "trend" and w >= 3:
            design = np.stack([np.ones(w), np.arange(lo, lo + w) - i], 1)
            out[i] = np.linalg.lstsq(design, seg, rcond=None)[0][0]
        else:
            out[i] = seg.mean(axis=0)
    return out


def sustained_runs(correction, noise, minimum=3):
    limit = max(2 * noise, 0.05)
    sign = np.sign(correction) * (np.abs(correction) > limit)
    runs, start = [], None
    for i in range(len(sign) + 1):
        s = sign[i] if i < len(sign) else 0
        if start is not None and (s == 0 or s != sign[start]):
            if i - start >= minimum:
                runs.append((start, i - 1))
            start = None
        if start is None and s != 0:
            start = i
    return runs


def flicker_summary(level):
    steps, curve = np.diff(level), np.diff(level, 2)
    return {"frame_to_frame_rms": round(float(np.sqrt(np.mean(steps ** 2))), 4) if len(steps) else 0.0,
            "frame_to_frame_max": round(float(np.abs(steps).max()), 4) if len(steps) else 0.0,
            "jitter_rms": round(float(np.sqrt(np.mean(curve ** 2)) / math.sqrt(6)), 4) if len(curve) else 0.0}


def measure_levels(frames, channel, region_text):
    region, samples, highs, lows, shape, stride = None, [], [], [], None, 1
    for path in frames:
        lin, _, _ = _load_linear(path)
        if shape is None:
            shape = lin.shape
            region = parse_region(region_text, shape) if region_text else None
            area = region[2] * region[3] if region else shape[0] * shape[1]
            stride = max(1, int(math.sqrt(area / 40000)))
        elif lin.shape != shape:
            raise ValueError(f"{path.name} is {lin.shape[1]}x{lin.shape[0]}; frames must share a size")
        v, hi, lo = _samples(lin, channel, stride, region)
        samples.append(v)
        highs.append(hi)
        lows.append(lo)
    usable = np.all((np.stack(highs) < 0.98) & (np.stack(lows) > ops.srgb_decode(np.array(0.02))), axis=0)
    if usable.mean() < 0.05:
        raise ValueError(f"only {usable.mean():.1%} of the measured pixels stay unclipped and above black in every frame; "
                         "give --region on a static, well-exposed reference such as a grey card")
    levels = np.stack([_trimmed_level(s, usable) for s in samples])
    return levels, usable, samples, region, stride


def cmd_measure(args):
    frames = list_frames(args.frames, args.pattern)
    if len(frames) < 3:
        raise ValueError("measuring flicker needs at least three frames")
    levels, usable, _, region, _ = measure_levels(frames, args.channel, args.region)
    y = levels @ (np.array([1.0]) if args.channel == "luminance" else ops.LUMA_709)
    steps = np.abs(np.diff(y))
    worst = [frames[i + 1].name for i in np.argsort(steps)[::-1][:5]]
    summary = flicker_summary(y)
    findings = []
    if summary["jitter_rms"] > 0.02:
        findings.append(finding("WARN", "flicker", f"exposure jitters by {summary['jitter_rms']} stops RMS from frame to "
                                "frame; visible as flicker in a held set. Correct it on a grey card region, or fix the "
                                "light and reshoot", worst_steps_into=worst))
    if not region:
        findings.append(finding("WARN", "whole-frame", "measured on the whole frame, which moving subjects also change; "
                                "a static grey card region measures the light alone"))
    findings = findings or [finding("PASS", "steady", "frame-to-frame exposure jitter is below 0.02 stops")]
    return {"tool": TOOL, "operation": "measure", "frames": len(frames), "channel": args.channel,
            "measured_on": f"region {args.region}" if region else "whole frame", "usable_fraction": round(float(usable.mean()), 4),
            "flicker_stops": summary, "levels_stops": [round(float(v), 4) for v in y], "largest_steps_into": worst,
            "findings": findings, "status": overall(findings)}


def cmd_correct(args):
    frames = list_frames(args.frames, args.pattern)
    window = int(args.window)
    if window < 3 or window % 2 == 0:
        raise ValueError("--window must be an odd number of frames, 3 or more")
    if len(frames) < 3:
        raise ValueError("correcting flicker needs at least three frames")
    levels, usable, samples, region, stride = measure_levels(frames, args.channel, args.region)
    cuts = sorted({int(v) for v in args.split.split(",")} if args.split else set())
    if any(not 0 < c < len(frames) for c in cuts):
        raise ValueError("--split frames must lie inside the sequence (indices from 0, not the first frame)")
    bounds = [0] + cuts + [len(frames)]
    targets = np.empty_like(levels)
    for a, b in zip(bounds, bounds[1:]):
        if b - a < 3:
            targets[a:b] = levels[a:b]
        else:
            targets[a:b] = targets_for(levels[a:b], window, args.target)
    gains = targets - levels
    out = output_folder(args.out_dir, args.force)
    rows, after = [], []
    for i, path in enumerate(frames):
        lin, alpha, info = _load_linear(path)
        result = ops.srgb_encode(np.clip(lin * 2.0 ** gains[i], 0, 1))
        if alpha is not None:
            result = np.concatenate([result, alpha[..., None]], -1)
        bits = args.bits or (16 if info["bits"] == 16 else 8)
        target = write_image(out / (path.stem + ".png"), result, bits=bits, force=args.force, sources=frames)
        written, _, _ = _load_linear(target)
        v, _, _ = _samples(written, args.channel, stride, region)
        after.append(_trimmed_level(v, usable))
        rows.append({"frame": path.name, "gain_stops": [round(float(g), 4) for g in gains[i]],
                     "level_stops": [round(float(v), 4) for v in levels[i]],
                     "level_after_stops": [round(float(v), 4) for v in after[-1]], "output": target})
    after = np.stack(after)
    weight = np.array([1.0]) if args.channel == "luminance" else ops.LUMA_709
    ly, ty, ay = levels @ weight, targets @ weight, after @ weight
    st = np.diff(ly)
    noise = 1.4826 * float(np.median(np.abs(st - np.median(st)))) / math.sqrt(2)
    findings = []
    for a, b in zip(bounds, bounds[1:]):
        for first, last in sustained_runs((ty - ly)[a:b], noise):
            findings.append(finding("WARN", "sustained-correction", f"frames {frames[a + first].name} to "
                                    f"{frames[a + last].name} were all pushed the same way, beyond the flicker: a real "
                                    "change (a lighting cue, a cut) is being flattened. Add --split there or narrow "
                                    "the window", first=frames[a + first].name, last=frames[a + last].name))
    large = [frames[i].name for i in np.flatnonzero(np.abs(gains @ weight) > 1.0)]
    if large:
        findings.append(finding("WARN", "large-gain", f"{len(large)} frames moved by more than a stop: check for a misfire, "
                                "a cut or a dropped frame first", frames=large[:20]))
    if region is not None:
        logs = np.stack([np.log2(np.maximum(s[usable], 1e-12)) - lv for s, lv in zip(samples, levels)])
        spread = np.percentile(np.abs(logs - np.median(logs, axis=0)), 90, axis=(1, 2))
        changed = [frames[i].name for i in np.flatnonzero(spread > 0.25)]
        if changed:
            findings.append(finding("WARN", "reference-occluded", f"the reference region looks different in {len(changed)} "
                                    "frames: something passed in front of it or its light changed on its own; those "
                                    "gains are wrong", frames=changed[:20]))
    before, after_s = flicker_summary(ly), flicker_summary(ay)
    if before["jitter_rms"] > 0.01 and after_s["jitter_rms"] > 0.5 * before["jitter_rms"]:
        findings.append(finding("WARN", "flicker-remains", f"jitter only fell from {before['jitter_rms']} to "
                                f"{after_s['jitter_rms']} stops: the flicker may be local (a shadow, a moving light), "
                                "in colour only (try --channel rgb) or clipped"))
    if not any(f["status"] == "WARN" for f in findings):
        findings.append(finding("PASS", "flicker-reduced", f"jitter {before['jitter_rms']} -> {after_s['jitter_rms']} "
                                "stops; slower changes were kept"))
    return {"tool": TOOL, "operation": "correct", "frames": len(frames), "window": window, "target": args.target,
            "channel": args.channel, "splits": cuts, "measured_on": f"region {args.region}" if region else "whole frame",
            "flicker_stops": {"before": before, "after": after_s}, "per_frame": rows, "out_dir": str(out),
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- flash screening
def _transitions(series, threshold, darker_below):
    t_count, p = series.shape
    marks = np.zeros((t_count, p), dtype=bool)
    extreme = series[0].copy()
    direction = np.zeros(p)
    low, high = extreme.copy(), extreme.copy()
    for t in range(1, t_count):
        y = series[t]
        start = direction == 0
        low, high = np.where(start, np.minimum(low, y), low), np.where(start, np.maximum(high, y), high)
        ref_up, ref_down = np.where(start, low, extreme), np.where(start, high, extreme)
        up = (y - ref_up >= threshold) & (direction <= 0) & (np.minimum(y, ref_up) < darker_below)
        down = (ref_down - y >= threshold) & (direction >= 0) & (np.minimum(y, ref_down) < darker_below) & ~up
        hit = up | down
        marks[t] = hit
        direction = np.where(up, 1, np.where(down, -1, direction))
        follow = ((direction > 0) & (y > extreme)) | ((direction < 0) & (y < extreme))
        extreme = np.where(hit | follow, y, extreme)
    return marks


def _red_transitions(red, uv):
    t_count, p = red.shape
    marks = np.zeros((t_count, p), dtype=bool)
    state, anchor = red[0].copy(), uv[0].copy()
    for t in range(1, t_count):
        changed = (red[t] != state) & (np.linalg.norm(uv[t] - anchor, axis=-1) > 0.2) & (red[t] | state)
        marks[t] = changed
        state = np.where(changed, red[t], state)
        anchor = np.where(changed[:, None], uv[t], anchor)
    return marks


def _windows(marks, window):
    cs = np.concatenate([np.zeros((1, marks.shape[1]), int), np.cumsum(marks, axis=0)])
    best_area, best_count, first = 0, 0, None
    for start in range(0, max(1, marks.shape[0] - window + 1)):
        counts = cs[min(start + window, marks.shape[0])] - cs[start]
        area = int((counts >= 7).sum())
        best_count = max(best_count, int(counts.max()))
        if area > best_area:
            best_area = area
        if area and first is None:
            first = start
    return best_area, best_count, first


def cmd_flash(args):
    fps = finite(args.fps, "fps", 1)
    if args.manifest:
        data = load_json(args.manifest)
        root = Path(args.manifest).resolve().parent
        paths, repeats = [], []
        for row in data["frames"]:
            paths.append(root / row["path"])
            repeats.append(max(1, int(round(row["duration_us"] * fps / 1e6))))
    else:
        paths = list_frames(args.frames, args.pattern)
        repeats = [1] * len(paths)
    first, _ = read_image(paths[0])
    factor = max(1, int(math.ceil(first.shape[1] / finite(args.max_width, "max_width", 16))))
    lum, red, uv = [], [], []
    for p, k in zip(paths, repeats):
        image, _ = read_image(p)
        rgb, _ = ops.rgb_of(image)
        if factor > 1:
            h, w = (rgb.shape[0] // factor) * factor, (rgb.shape[1] // factor) * factor
            rgb = rgb[:h, :w].reshape(h // factor, factor, w // factor, factor, 3).mean(axis=(1, 3))
        lin = ops.srgb_decode(np.clip(rgb, 0, 1))
        y = np.clip(lin @ ops.LUMA_709, 0, 1)
        total = rgb.sum(-1)
        r = (rgb[..., 0] / np.where(total > 0, total, 1)) >= 0.8
        xyz = lin @ SRGB_TO_XYZ.T
        den = np.maximum(xyz[..., 0] + 15 * xyz[..., 1] + 3 * xyz[..., 2], 1e-12)
        c = np.stack([4 * xyz[..., 0] / den, 9 * xyz[..., 1] / den], -1)
        lum += [y] * k
        red += [r] * k
        uv += [c] * k
    loops = int(finite(args.loops, "loops", 1, 100))
    lum, red, uv = np.array(lum * loops), np.array(red * loops), np.array(uv * loops)
    t_count, h, w = lum.shape
    window = max(2, int(round(fps)))
    general = _windows(_transitions(lum.reshape(t_count, -1), 0.1, 0.8), window)
    reds = _windows(_red_transitions(red.reshape(t_count, -1), uv.reshape(t_count, -1, 2)), window)
    px_area = (factor * finite(args.css_px_per_frame_px, "css_px_per_frame_px", 0.01)) ** 2
    if args.area == "broadcast":
        limit, note = 0.25 * h * w, "25% of the frame"
    else:
        limit, note = 21824.0 / px_area, "21,824 CSS px^2 (25% of a 10-degree field)"
    result = {"tool": TOOL, "operation": "flash", "timeline_frames": t_count, "fps": fps, "loops": loops,
              "analysis_size": [w, h], "reduction_factor": factor, "area_limit": note,
              "area_limit_analysis_px": round(limit, 1)}
    findings = []
    for name, (area, count, first_i) in (("general-flash", general), ("red-flash", reds)):
        result[name] = {"max_transitions_in_1s": count, "max_flashing_area_analysis_px": area,
                        "max_flashing_fraction_of_frame": round(area / (h * w), 4),
                        "first_flashing_window_s": None if first_i is None else round(first_i / fps, 3)}
        if area > limit:
            findings.append(finding("FAIL", name, f"{name.replace('-', ' ')}es above three per second over more than the "
                                    "area limit: slow the alternation, lower its contrast, shrink the flashing area, or "
                                    "deliver only with the viewer's informed, stated acceptance", **result[name]))
        elif area:
            findings.append(finding("WARN", f"{name}-small-area", f"{name.replace('-', ' ')}es above three per second, "
                                    "below the area limit at this display size; recheck at the largest size it will "
                                    "be shown", **result[name]))
    findings = findings or [finding("PASS", "no-flash", "no general or red flashing above three per second")]
    result.update(findings=findings, status=overall(findings),
                  note="screening aid only; check the delivered file at its displayed size")
    return result


# ---------------------------------------------------------------- self-test
def self_test():
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(5)
    h, w, n = 64, 96, 31
    base = np.clip(gaussian_filter(rng.random((h, w, 3)), (1.5, 1.5, 0)) * 0.5 + 0.25, 0, 1)
    base[4:20, 4:20] = 0.46
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def seq(name, stops, moving=True):
            folder = root / name
            folder.mkdir()
            for i, s in enumerate(stops):
                lin = ops.srgb_decode(base) * 2.0 ** s
                f = ops.srgb_encode(np.clip(lin, 0, 1))
                if moving:
                    f[30:50, 20 + 2 * i:34 + 2 * i] = (0.85, 0.3, 0.25)
                write_image(folder / f"f{i:03d}.png", f, bits=16)
            return folder

        def ns(**kw):
            d = dict(pattern="*.png", region="6,6,12,12", channel="luminance", window=9, target="trend", split=None,
                     bits=None, force=False)
            d.update(kw)
            return argparse.Namespace(**d)

        flicker = rng.normal(0, 0.12, n)
        shaky = seq("shaky", flicker)
        m = cmd_measure(ns(frames=str(shaky)))
        assert m["status"] == "WARN" and m["flicker_stops"]["jitter_rms"] > 0.05, m["flicker_stops"]
        c = cmd_correct(ns(frames=str(shaky), out_dir=str(root / "out")))
        b, a = c["flicker_stops"]["before"]["jitter_rms"], c["flicker_stops"]["after"]["jitter_rms"]
        assert a < 0.2 * b and c["status"] == "PASS", (b, a, c["findings"])
        try:
            cmd_correct(ns(frames=str(shaky), out_dir=str(root / "out")))
            raise AssertionError("a used output folder must not be written without --force")
        except FileExistsError:
            pass
        # a deliberate lighting change at frame 15: without a split it is flagged, with a split it is kept
        cue = seq("cue", np.where(np.arange(n) >= 15, 0.6, 0.0) + rng.normal(0, 0.03, n))
        flat = cmd_correct(ns(frames=str(cue), out_dir=str(root / "cue_flat")))
        assert any(f["code"] == "sustained-correction" for f in flat["findings"]), flat["findings"]
        kept = cmd_correct(ns(frames=str(cue), out_dir=str(root / "cue_split"), split="15"))
        lv = np.array([r["level_after_stops"][0] for r in kept["per_frame"]])
        assert abs((lv[15:].mean() - lv[:15].mean()) - 0.6) < 0.08, lv
        # flash screening: 12 Hz alternation over the whole frame fails, a 1 Hz change passes
        blink = root / "blink"
        blink.mkdir()
        for i in range(26):
            write_image(blink / f"b{i:03d}.png", np.full((200, 200, 3), 0.9 if i % 2 else 0.05))
        fl = cmd_flash(argparse.Namespace(frames=str(blink), pattern="*.png", manifest=None, fps=24, loops=1,
                                          area="wcag", css_px_per_frame_px=1.0, max_width=320))
        assert fl["status"] == "FAIL" and fl["general-flash"]["max_transitions_in_1s"] >= 7
        slow = root / "slow"
        slow.mkdir()
        for i in range(26):
            write_image(slow / f"s{i:03d}.png", np.full((200, 200, 3), 0.9 if (i // 12) % 2 else 0.05))
        ok = cmd_flash(argparse.Namespace(frames=str(slow), pattern="*.png", manifest=None, fps=24, loops=1,
                                          area="wcag", css_px_per_frame_px=1.0, max_width=320))
        assert ok["status"] == "PASS", ok["findings"]
        redd = root / "red"
        redd.mkdir()
        for i in range(26):
            write_image(redd / f"r{i:03d}.png", np.zeros((120, 120, 3)) + ((1.0, 0, 0) if i % 2 else (0, 0, 0)))
        rr = cmd_flash(argparse.Namespace(frames=str(redd), pattern="*.png", manifest=None, fps=24, loops=1,
                                          area="broadcast", css_px_per_frame_px=1.0, max_width=320))
        assert any(f["code"] == "red-flash" for f in rr["findings"])
    return {"tool": TOOL, "self_test": "PASS", "checks": ["measure flicker", "correct on grey card", "refuse used folder",
                                                          "cue flagged", "cue kept by split", "general flash",
                                                          "slow change passes", "red flash"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    for name in ("measure", "correct"):
        p = sub.add_parser(name)
        p.add_argument("--frames", required=True)
        p.add_argument("--pattern", default="*")
        p.add_argument("--region", help="x,y,w,h of a static reference, such as a grey card")
        p.add_argument("--channel", choices=("luminance", "rgb"), default="luminance")
        if name == "correct":
            p.add_argument("--out-dir", required=True)
            p.add_argument("--window", type=int, default=9)
            p.add_argument("--target", choices=("trend", "level"), default="trend")
            p.add_argument("--split", help="frame indices (from 0) where a new run starts")
            p.add_argument("--bits", type=int, choices=(8, 16))
            p.add_argument("--force", action="store_true")
    p = sub.add_parser("flash")
    p.add_argument("--frames")
    p.add_argument("--manifest")
    p.add_argument("--pattern", default="*")
    p.add_argument("--fps", type=float, required=True)
    p.add_argument("--loops", type=int, default=1)
    p.add_argument("--area", choices=("wcag", "broadcast"), default="wcag")
    p.add_argument("--css-px-per-frame-px", type=float, default=1.0)
    p.add_argument("--max-width", type=float, default=320)
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose measure, correct or flash, or --self-test")
    try:
        if args.cmd == "flash" and not (args.frames or args.manifest):
            raise ValueError("give --frames or --manifest")
        report = {"measure": cmd_measure, "correct": cmd_correct, "flash": cmd_flash}[args.cmd](args)
        emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
