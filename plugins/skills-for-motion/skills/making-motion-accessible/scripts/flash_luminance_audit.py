#!/usr/bin/env python3
"""Screen decoded frames, regional luminance series or flash events for photosensitive flashing.

The screen follows the WCAG 2.2 definitions of the general flash and red flash thresholds:
- general flash: a pair of opposing changes in relative luminance of 0.1 or more (10% of the maximum
  relative luminance) where the darker state is below 0.80; transitions are measured between successive
  peaks and valleys, not between neighbouring frames;
- red flash: a pair of opposing transitions where one state has R/(R+G+B) of 0.8 or more and the two
  states differ by more than 0.2 in CIE 1976 u'v' chromaticity. R, G and B are taken in linear light by
  default (--red-basis encoded uses the encoded values, which flags fewer colours);
- more than three flashes (seven or more opposing transitions) in any one-second window is a flash
  violation unless the flashing area is small: the area limit is 25% of a 10-degree field, estimated as
  25% of a 341 x 256 CSS pixel rectangle (21,824 CSS px) placed anywhere on the displayed picture.
Frames are tracked pixel by pixel on each review background, at full resolution unless --analysis-width
asks for less: downscaling blends flashing edges into their surroundings and moves the measured area by
several per cent, so a reduced-resolution result near the limit is reported for a full-resolution rerun.
Full resolution costs roughly 0.1-0.2 s per 1920 x 1080 frame on one core (less where the picture is still).
A looping animation is replayed across its seam. Pixel tracking does not apply the exception for fine balanced patterns (white noise, checkerboards
below 0.1 degree); --smooth applies it by box-filtering first, and that choice needs a person to confirm.
This is a screening tool, not a certified analysis (for example Harding FPA).

Modes (chosen from the input):
  flash_luminance_audit.py frames.gif | video.mp4 | FOLDER [--fps N | --durations 100,100,...]
        [--background "#ffffff,#000000"] [--display-css 1280x720] [--field-css 341x256] [--analysis-width N]
        [--plays N] [--max-flashes 3] [--red-basis linear|encoded] [--smooth PX] [--map worst.png]
        [--warned-context "stated context"] [--output report.json [--force]]
  flash_luminance_audit.py series.json    regions / samples of {t seconds, luminance 0..1, rgb, area_fraction}
  flash_luminance_audit.py events.json    {"events": [{"time": s, "area_fraction": 0..1, "region": id}]}
  flash_luminance_audit.py --self-test
Exit codes: 0 PASS or WARN, 1 FAIL, 2 invalid input or refused overwrite. Needs numpy; Pillow for images;
ffmpeg for video (reported NOT RUN when absent).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import deque
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import (composite_over, emit_json, finding, finite, load_json, open_timeline, overall,  # noqa: E402
                        parse_colour, parse_size, relative_luminance, srgb_to_linear)

FIELD_CSS = (341.0, 256.0)
AREA_FRACTION = 0.25
LIMIT_CSS_PX = AREA_FRACTION * FIELD_CSS[0] * FIELD_CSS[1]  # 21,824
WHITE_UV = (0.1978, 0.4683)
DELTA = 0.1
DARKER_BELOW = 0.8
RED_RATIO = 0.8
RED_UV = 0.2
EPS_MS = 1e-6  # transitions exactly one window apart do not share a window
# Below full resolution the measured area drifted by up to about 10% on Trace Center's pse-test-media area
# sets (mostly downwards); results within this band of the limit are flagged for a full-resolution rerun.
NEAR_LIMIT_BAND = (0.8, 1.2)


# ---------------------------------------------------------------- pixel states

_LUT = []


def _linear_lut():
    """srgb_to_linear for every 8-bit code value, computed once."""
    import numpy as np
    if not _LUT:
        _LUT.append(srgb_to_linear(np.arange(256, dtype=np.float64) / 255.0))
    return _LUT[0]


def pixel_state(rgb, red_basis="linear"):
    """Per pixel: relative luminance, saturated-red flag and CIE 1976 u'v' chromaticity."""
    import numpy as np
    if rgb.dtype == np.uint8:
        lin = _linear_lut()[rgb]  # the same values as srgb_to_linear(rgb / 255.0), looked up
    else:
        lin = srgb_to_linear(rgb.astype(np.float64) / 255.0)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    x = 0.4124564 * r + 0.3575761 * g + 0.1804375 * b
    z = 0.0193339 * r + 0.1191920 * g + 0.9503041 * b
    denom = x + 15.0 * luminance + 3.0 * z
    safe = np.where(denom > 1e-12, denom, 1.0)
    u = np.where(denom > 1e-12, 4.0 * x / safe, WHITE_UV[0])
    v = np.where(denom > 1e-12, 9.0 * luminance / safe, WHITE_UV[1])
    channel = rgb.astype(np.float64) if red_basis == "encoded" else lin
    total = channel.sum(axis=-1)
    red = (total > 0) & (channel[..., 0] / np.where(total > 0, total, 1.0) >= RED_RATIO)
    return luminance, red, u, v


def box_filter(array, size):
    """Mean over a size x size box (reflected at the edges) using an integral image."""
    import numpy as np
    size = int(size)
    if size <= 1:
        return array
    pad = size // 2
    work = np.pad(array.astype(np.float64), ((pad, size - 1 - pad), (pad, size - 1 - pad), (0, 0)), mode="reflect")
    ii = np.pad(work.cumsum(0).cumsum(1), ((1, 0), (1, 0), (0, 0)))
    h, w = array.shape[:2]
    total = ii[size:size + h, size:size + w] - ii[:h, size:size + w] - ii[size:size + h, :w] + ii[:h, :w]
    return total / (size * size)


def window_max(mask, fw, fh):
    """Largest count of True pixels inside any fw x fh window (the window is clipped to the picture)."""
    import numpy as np
    h, w = mask.shape
    fw, fh = max(1, min(int(round(fw)), w)), max(1, min(int(round(fh)), h))
    ii = np.pad(mask.astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    sums = ii[fh:, fw:] - ii[:-fh, fw:] - ii[fh:, :-fw] + ii[:-fh, :-fw]
    return int(sums.max())


class FlashTracker:
    """Track one picture, pixel by pixel, for general and red flash transitions in a sliding window."""

    def __init__(self, scale, field_px, window_ms=1000.0, max_flashes=3, red_basis="linear"):
        self.scale = scale
        self.field_px = field_px
        self.window_ms = window_ms
        self.threshold = 2 * int(max_flashes) + 1
        self.red_basis = red_basis
        self.ext = None
        self.state = {}
        self.worst = {k: {"max_transitions": 0, "max_area_px": 0, "area_time_ms": None, "transitions_time_ms": None,
                          "bbox": None} for k in ("general", "red")}
        self.queues = {k: deque() for k in ("general", "red")}
        self.counts = {}
        self.map = {}
        self.flash_frames = {k: 0 for k in ("general", "red")}

    def _states(self, rgb):
        """pixel_state for this frame, recomputed only where the picture changed (motion graphics are mostly still)."""
        import numpy as np
        prev = getattr(self, "_prev", None)
        if prev is not None and prev[0].shape == rgb.shape:
            changed = np.any(rgb != prev[0], axis=2)
            n = int(np.count_nonzero(changed))
            if n == 0:
                return prev[1]
            if n < changed.size // 2:
                states = tuple(a.copy() for a in prev[1])
                for target, part in zip(states, pixel_state(rgb[changed], self.red_basis)):
                    target[changed] = part
                self._prev = (rgb, states)
                return states
        states = pixel_state(rgb, self.red_basis)
        self._prev = (rgb, states)
        return states

    def feed(self, t, rgb):
        import numpy as np
        lum, red, u, v = self._states(rgb)
        shape = lum.shape
        if self.ext is None:
            self.ext = lum.copy()
            self.dir = np.zeros(shape, np.int8)
            self.ref_u, self.ref_v, self.ref_red = u.copy(), v.copy(), red.copy()
            self.counts = {k: np.zeros(shape, np.int16) for k in self.queues}
            self.map = {k: np.zeros(shape, np.int16) for k in self.queues}
            general = np.zeros(shape, bool)
            red_t = np.zeros(shape, bool)
        else:
            delta = lum - self.ext
            rising = (delta >= DELTA) & (self.dir <= 0)
            falling = (delta <= -DELTA) & (self.dir >= 0)
            darker = np.minimum(lum, self.ext)
            general = (rising | falling) & (darker < DARKER_BELOW)
            continuing = ((self.dir > 0) & (lum > self.ext)) | ((self.dir < 0) & (lum < self.ext))
            self.ext = np.where(general | continuing, lum, self.ext)
            self.dir = np.where(general & rising, 1, np.where(general & falling, -1, self.dir)).astype(np.int8)
            chroma = np.hypot(u - self.ref_u, v - self.ref_v)
            red_t = (chroma > RED_UV) & (red | self.ref_red)
            self.ref_u = np.where(red_t, u, self.ref_u)
            self.ref_v = np.where(red_t, v, self.ref_v)
            self.ref_red = np.where(red_t, red, self.ref_red)
        for kind, mask in (("general", general), ("red", red_t)):
            queue, counts = self.queues[kind], self.counts[kind]
            # a second of full-resolution masks is kept bit-packed: 1/8 of the memory of bool arrays
            queue.append((t, np.packbits(mask, axis=None) if mask.any() else None))
            counts += mask
            while queue and queue[0][0] <= t - self.window_ms + EPS_MS:
                packed = queue.popleft()[1]
                if packed is not None:
                    counts -= np.unpackbits(packed, count=mask.size).reshape(shape).astype(np.int16)
            peak = int(counts.max())
            record = self.worst[kind]
            if peak > record["max_transitions"]:
                record["max_transitions"], record["transitions_time_ms"] = peak, t
            flashing = counts >= self.threshold
            if flashing.any():
                self.flash_frames[kind] += 1
                np.maximum(self.map[kind], counts, out=self.map[kind])
                area = window_max(flashing, *self.field_px)
                if area > record["max_area_px"]:
                    ys, xs = np.nonzero(flashing)
                    record.update(max_area_px=area, area_time_ms=t,
                                  bbox=[int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1])


def _plan_frames(frames, plays, window_ms):
    """Yield (t_ms, rgba) for the first play and, for loops, enough replays to cover the seam."""
    cycle = sum(d for _, d, _ in frames)
    if plays == 1 or cycle <= 0:
        cycles = 1
    else:
        cycles = max(2, int(math.ceil(2 * window_ms / cycle)) + 1)
        if plays and plays > 1:
            cycles = min(cycles, plays)
    t = 0.0
    for _ in range(cycles):
        for _, d, rgba in frames:
            yield t, rgba
            t += d


def screen_frames(timeline, backgrounds, display_css=None, field_css=FIELD_CSS, plays=None, max_flashes=3,
                  red_basis="linear", smooth=0, window_ms=1000.0, warned_context=None, keep_map=False):
    import numpy as np
    info = timeline.info
    analysis_w, analysis_h = info["analysis_size"]
    source_w, source_h = info["source_size"]
    shown_w, shown_h = display_css or (source_w, source_h)
    scale = analysis_w / shown_w  # analysis pixels per CSS pixel
    field_px = (field_css[0] * scale, field_css[1] * scale)
    plays = info.get("plays", 1) if plays is None else plays
    limit_px = LIMIT_CSS_PX * scale * scale
    trackers = {"#%02x%02x%02x" % bg: FlashTracker(scale, field_px, window_ms, max_flashes, red_basis) for bg in backgrounds}
    if plays == 1:
        # one play needs no replay, so frames are streamed rather than held (full-resolution video is large)
        planned = ((t, rgba) for t, _, rgba in timeline)
    else:
        frames = list(timeline)
        if not frames:
            raise ValueError("the input produced no frames")
        planned = _plan_frames(frames, plays, window_ms)
    labels = ["#%02x%02x%02x" % bg for bg in backgrounds]
    first_rgb = {}
    count = 0
    # While every frame so far is opaque, the backgrounds cannot differ, so only the first one is tracked; at the
    # first frame with transparency its state is copied to the others and each is tracked from then on.
    shared = len(backgrounds) > 1
    for t, rgba in planned:
        count += 1
        if shared and int(rgba[..., 3].min()) < 255:
            import copy
            for label in labels[1:]:
                trackers[label] = copy.deepcopy(trackers[labels[0]])
            shared = False
        for bg, label in zip(backgrounds, labels):
            if shared and label != labels[0]:
                first_rgb.setdefault(label, first_rgb[labels[0]])
                continue
            rgb = composite_over(rgba, bg)
            if smooth > 1:
                rgb = np.rint(box_filter(rgb, smooth)).astype(np.uint8)
            if label not in first_rgb:
                first_rgb[label] = rgb
            trackers[label].feed(t, rgb)
    if count == 0:
        raise ValueError("the input produced no frames")
    if shared:
        for label in labels[1:]:
            trackers[label] = trackers[labels[0]]
    findings, results = [], {}
    transitions_needed = 2 * int(max_flashes) + 1
    for label, tracker in trackers.items():
        result = {}
        for kind in ("general", "red"):
            w = tracker.worst[kind]
            area_css = w["max_area_px"] / (scale * scale)
            result[kind] = {"max_transitions_in_window": w["max_transitions"],
                            "max_flashes_per_second": w["max_transitions"] / 2.0,
                            "flashing_area_css_px": round(area_css, 1),
                            "flashing_area_fraction_of_limit": round(area_css / LIMIT_CSS_PX, 3),
                            "worst_area_time_ms": w["area_time_ms"], "worst_area_bbox_px": w["bbox"],
                            "frames_with_flashing_pixels": tracker.flash_frames[kind]}
            if w["max_transitions"] >= transitions_needed:
                if w["max_area_px"] > limit_px:
                    if warned_context:
                        findings.append(finding("WARN", f"{kind}-flash-warned-context",
                                                f"{kind} flashing above the limit in a stated, warned context; confirm the "
                                                "warning reaches the viewer before the work starts",
                                                background=label, context=warned_context, area_css_px=round(area_css, 1),
                                                limit_css_px=LIMIT_CSS_PX, bbox_px=w["bbox"], at_ms=w["area_time_ms"]))
                    else:
                        findings.append(finding("FAIL", f"{kind}-flash",
                                                f"more than {max_flashes} {kind} flashes in one second over more than the area limit; "
                                                "reduce the swing, slow the rate to three a second or fewer, or shrink the area",
                                                background=label, area_css_px=round(area_css, 1), limit_css_px=LIMIT_CSS_PX,
                                                bbox_px=w["bbox"], at_ms=w["area_time_ms"],
                                                flashes_per_second=w["max_transitions"] / 2.0))
                elif w["max_area_px"] > 0:
                    findings.append(finding("WARN", f"{kind}-flash-below-area-limit",
                                            f"{kind} flashing above three a second in an area under the limit; the area exception "
                                            "applies, but avoid it where the same message can be sent another way",
                                            background=label, area_css_px=round(area_css, 1), bbox_px=w["bbox"]))
        results[label] = result
    reduced = analysis_w < source_w
    if reduced:
        near = sorted({kind for label in results for kind in ("general", "red")
                       if results[label][kind]["max_transitions_in_window"] >= transitions_needed
                       and NEAR_LIMIT_BAND[0] <= results[label][kind]["flashing_area_fraction_of_limit"] <= NEAR_LIMIT_BAND[1]})
        if near:
            findings.append(finding("WARN", "near-limit-at-reduced-resolution",
                                    f"{' and '.join(near)} flashing area is within {NEAR_LIMIT_BAND[0]:.0%}-{NEAR_LIMIT_BAND[1]:.0%} "
                                    f"of the limit at {analysis_w} px analysis width (source {source_w} px); rerun without "
                                    "--analysis-width before relying on the verdict", kinds=near))
    notes = list(info.get("notes", []))
    notes.append("screening proxy for the WCAG 2.2 thresholds; not a certified photosensitive-epilepsy analysis")
    report = {"tool": "flash_luminance_audit", "mode": "frames", "source": info["source"], "format": info.get("format"),
              "frames_screened": count, "plays": plays, "analysis_px": [analysis_w, analysis_h],
              "display_css_px": [shown_w, shown_h], "field_css_px": list(field_css), "area_limit_css_px": LIMIT_CSS_PX,
              "analysis_px_per_css_px": round(scale, 4), "window_ms": window_ms, "red_basis": red_basis,
              "smooth_px": smooth, "backgrounds": results, "findings": findings, "status": overall(findings), "notes": notes}
    if keep_map:
        report["_map"] = {label: (tracker.map, first_rgb[label]) for label, tracker in trackers.items()}
    return report


def write_map(report, path, force=False, sources=()):
    """Save a picture of the worst flash counts per pixel (red tint = general, blue tint = red flash) over the first frame."""
    import numpy as np
    from PIL import Image
    from _access_io import save_image
    label, (maps, base) = next(iter(report["_map"].items()))
    peak = max(1, int(max(maps["general"].max(), maps["red"].max())))
    out = base.astype(np.float64) * 0.45 + 255 * 0.1
    heat_g = np.clip(maps["general"] / peak, 0, 1)[..., None]
    heat_r = np.clip(maps["red"] / peak, 0, 1)[..., None]
    out = out * (1 - heat_g) + np.array([255.0, 40.0, 40.0]) * heat_g
    out = out * (1 - heat_r) + np.array([40.0, 90.0, 255.0]) * heat_r
    image = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    scale = max(1, 480 // max(1, image.width))
    if scale > 1:
        image = image.resize((image.width * scale, image.height * scale), Image.NEAREST)
    return save_image(image, path, force, sources)


# ---------------------------------------------------------------- series and events

def general_transition_times(rows, delta=DELTA):
    """Times of general-flash transitions in one region's samples, by peak and valley tracking."""
    rows = sorted(rows, key=lambda r: r["t"])
    times = []
    if len(rows) < 2:
        return times
    extreme, direction = rows[0]["lum"], 0
    for row in rows[1:]:
        lum = row["lum"]
        change = lum - extreme
        up = change >= delta and direction <= 0
        down = change <= -delta and direction >= 0
        if (up or down) and min(lum, extreme) < DARKER_BELOW:
            times.append(row["t"])
            direction, extreme = (1 if up else -1), lum
        elif (direction > 0 and lum > extreme) or (direction < 0 and lum < extreme):
            extreme = lum
    return times


def red_transition_times(rows):
    """Times of red-flash transitions: a u'v' change over 0.2 with a saturated red at either end."""
    rows = sorted(rows, key=lambda r: r["t"])
    times = []
    if len(rows) < 2 or rows[0].get("uv") is None:
        return times
    ref_uv, ref_red = rows[0]["uv"], rows[0].get("red", False)
    for row in rows[1:]:
        if row.get("uv") is None:
            continue
        if math.hypot(row["uv"][0] - ref_uv[0], row["uv"][1] - ref_uv[1]) > RED_UV and (row.get("red") or ref_red):
            times.append(row["t"])
            ref_uv, ref_red = row["uv"], row.get("red", False)
    return times

def _normalise_samples(raw, red_basis):
    import numpy as np
    rows = []
    for i, sample in enumerate(raw):
        if not isinstance(sample, dict) or "t" not in sample:
            raise ValueError(f"sample {i} needs a 't' (seconds)")
        t = finite(sample["t"], f"sample[{i}].t", minimum=0)
        row = {"t": t}
        if "rgb" in sample:
            rgb = np.array([[sample["rgb"][:3]]], dtype=np.float64)
            lum, red, u, v = pixel_state(rgb, red_basis)
            row.update(lum=float(lum[0, 0]) if "luminance" not in sample else finite(sample["luminance"], "luminance", 0, 1),
                       red=bool(red[0, 0]), uv=(float(u[0, 0]), float(v[0, 0])))
        elif "luminance" in sample:
            row["lum"] = finite(sample["luminance"], f"sample[{i}].luminance", 0, 1)
        else:
            raise ValueError(f"sample {i} needs 'luminance' (0..1) or 'rgb' (0..255)")
        rows.append(row)
    times = [r["t"] for r in rows]
    if len(set(times)) != len(times):
        raise ValueError("sample times must be unique")
    return rows


def analyse_series(spec):
    regions = spec.get("regions")
    if regions is None:
        regions = {"global": spec.get("samples", [])}
    if not isinstance(regions, dict) or not regions:
        raise ValueError("provide 'regions' (name -> samples) or 'samples'")
    window = finite(spec.get("window_seconds", 1.0), "window_seconds", minimum=0.001)
    max_flashes = int(finite(spec.get("max_flashes", 3), "max_flashes", minimum=0))
    delta = finite(spec.get("general_flash_delta", DELTA), "general_flash_delta", 0.001, 1)
    red_basis = spec.get("red_basis", "linear")
    display = spec.get("display_css")
    display_area = float(display[0]) * float(display[1]) if display else None
    findings, reports, flash_events = [], [], {}
    for name, raw in regions.items():
        if len(raw) < 3:
            findings.append(finding("WARN", "too-few-samples", f"region {name} has fewer than three samples; not screened"))
            continue
        rows = _normalise_samples(raw, red_basis)
        area_fraction = max((finite(s.get("area_fraction", 1.0), "area_fraction", 0, 1) for s in raw), default=1.0)
        flash_events.setdefault("general", {})[name] = (general_transition_times(rows, delta), area_fraction)
        flash_events.setdefault("red", {})[name] = (red_transition_times(rows), area_fraction)
        reports.append({"region": name, "area_fraction": area_fraction,
                        "general_transitions": len(flash_events["general"][name][0]),
                        "red_transitions": len(flash_events["red"][name][0])})
    need = 2 * max_flashes + 1
    worst = {}
    for kind in ("general", "red"):
        entries = flash_events.get(kind, {})
        all_times = sorted({t for times, _ in entries.values() for t in times})
        best = {"max_transitions": 0, "concurrent_area_fraction": 0.0, "window_end_s": None, "regions": []}
        for end in all_times:
            peak, active = 0, []
            for name, (times, area) in entries.items():
                n = sum(1 for t in times if end - window + 1e-9 < t <= end)
                peak = max(peak, n)
                if n >= need:
                    active.append((name, area))
            area_sum = min(1.0, sum(a for _, a in active))
            key = (peak >= need, area_sum, peak)
            if key > (best["max_transitions"] >= need, best["concurrent_area_fraction"], best["max_transitions"]):
                best = {"max_transitions": peak, "concurrent_area_fraction": area_sum, "window_end_s": end,
                        "regions": [n for n, _ in active]}
        worst[kind] = best
        if best["max_transitions"] >= need:
            area_css = best["concurrent_area_fraction"] * display_area if display_area else None
            exceeds = (area_css > LIMIT_CSS_PX) if area_css is not None else best["concurrent_area_fraction"] > AREA_FRACTION
            basis = "css px" if area_css is not None else "fraction of the screen (no display_css given; 25% used as the limit)"
            if exceeds:
                findings.append(finding("FAIL", f"{kind}-flash", f"{kind} flashing above {max_flashes} a second over the area limit ({basis})",
                                        window_end_s=best["window_end_s"], regions=best["regions"],
                                        concurrent_area_fraction=best["concurrent_area_fraction"], area_css_px=area_css))
            else:
                findings.append(finding("WARN", f"{kind}-flash-below-area-limit", f"{kind} flashing above {max_flashes} a second below the area limit",
                                        window_end_s=best["window_end_s"], regions=best["regions"]))
    return {"tool": "flash_luminance_audit", "mode": "series", "window_seconds": window, "max_flashes": max_flashes,
            "regions": reports, "worst": worst, "findings": findings, "status": overall(findings),
            "notes": ["region series are only as good as the regions: a whole-frame mean can hide a hazardous local patch"]}


def analyse_events(spec):
    events = spec.get("events", [])
    if not isinstance(events, list) or not events:
        raise ValueError("'events' must be a non-empty array of {time, area_fraction[, region]}")
    window = finite(spec.get("window_seconds", 1.0), "window_seconds", minimum=0.001)
    max_flashes = int(finite(spec.get("max_flashes", 3), "max_flashes", minimum=0))
    min_area = finite(spec.get("min_area_fraction", AREA_FRACTION), "min_area_fraction", 0, 1)
    rows = []
    for i, e in enumerate(events):
        rows.append((finite(e.get("time"), f"events[{i}].time", minimum=0), finite(e.get("area_fraction", 0), f"events[{i}].area_fraction", 0, 1),
                     str(e.get("region", "_"))))
    rows.sort()
    worst = {"count": 0, "concurrent_area_fraction": 0.0, "window_end_s": None}
    violations = []
    for end, _, _ in rows:
        inside = [r for r in rows if end - window + 1e-9 < r[0] <= end]
        per_region = {}
        for _, area, region in inside:
            per_region[region] = max(per_region.get(region, 0.0), area)
        area_sum = min(1.0, sum(per_region.values()))
        if len(inside) > worst["count"]:
            worst = {"count": len(inside), "concurrent_area_fraction": area_sum, "window_end_s": end}
        if len(inside) > max_flashes and area_sum >= min_area:
            violations.append({"window_end_s": end, "flashes": len(inside), "concurrent_area_fraction": round(area_sum, 4)})
    findings = []
    if violations:
        findings.append(finding("FAIL", "flash-count", f"more than {max_flashes} flashes in {window} s over {min_area:.0%} of the field",
                                windows=violations[:10], windows_total=len(violations)))
    elif worst["count"] > max_flashes:
        findings.append(finding("WARN", "flash-count-small-area", "more than the allowed flash count, but below the area threshold", **worst))
    return {"tool": "flash_luminance_audit", "mode": "events", "events": len(rows), "worst": worst, "findings": findings,
            "status": overall(findings),
            "notes": ["events carry no luminance: use frames mode to decide whether an event is a flash at all",
                      "area of events in different regions is added; area of events in one region is its largest member"]}


# ---------------------------------------------------------------- self test

def _blink_frames(size, a, b, count, ms):
    import numpy as np
    from _access_io import Timeline
    frames = []
    for i in range(count):
        colour = a if i % 2 == 0 else b
        arr = np.zeros((size[1], size[0], 4), np.uint8)
        arr[..., :3] = colour
        arr[..., 3] = 255
        frames.append((i * ms, ms, arr))
    return Timeline({"source": "synthetic", "format": "synthetic", "source_size": list(size), "analysis_size": list(size), "plays": 1}, iter(frames))


def _self_test():
    import numpy as np
    white = [(255, 255, 255)]
    big = screen_frames(_blink_frames((200, 150), (0, 0, 0), (255, 255, 255), 12, 100), white)
    assert big["status"] == "FAIL" and big["backgrounds"]["#ffffff"]["general"]["max_flashes_per_second"] >= 3.5, big["backgrounds"]
    warned = screen_frames(_blink_frames((200, 150), (0, 0, 0), (255, 255, 255), 12, 100), white, warned_context="strobed zoetrope, warned")
    assert warned["status"] == "WARN" and any(f["code"] == "general-flash-warned-context" for f in warned["findings"])
    small = screen_frames(_blink_frames((100, 100), (0, 0, 0), (255, 255, 255), 12, 100), white)
    assert small["status"] == "WARN" and any(f["code"] == "general-flash-below-area-limit" for f in small["findings"]), small["findings"]
    # exactly three flashes in a second: six transitions at 1000/6 ms spacing passes; a faster rate fails
    three = screen_frames(_blink_frames((200, 150), (0, 0, 0), (255, 255, 255), 8, 1000 / 6.0), white)
    assert three["backgrounds"]["#ffffff"]["general"]["max_transitions_in_window"] == 6 and three["status"] == "PASS", three["backgrounds"]
    four = screen_frames(_blink_frames((200, 150), (0, 0, 0), (255, 255, 255), 10, 1000 / 7.0), white)
    assert four["status"] == "FAIL", four["backgrounds"]
    red = screen_frames(_blink_frames((200, 150), (255, 0, 0), (128, 128, 128), 12, 100), white)
    codes = {f["code"] for f in red["findings"]}
    assert "red-flash" in codes, codes
    bright = screen_frames(_blink_frames((200, 150), (240, 240, 240), (255, 255, 255), 12, 100), white)
    assert bright["status"] == "PASS", bright["findings"]
    fade = np.linspace(0, 255, 12).astype(int)
    from _access_io import Timeline
    frames = []
    for i, v in enumerate(fade):
        arr = np.full((150, 200, 4), 255, np.uint8)
        arr[..., :3] = v
        frames.append((i * 100.0, 100.0, arr))
    ramp = screen_frames(Timeline({"source": "synthetic", "format": "synthetic", "source_size": [200, 150], "analysis_size": [200, 150], "plays": 1}, iter(frames)), white)
    assert ramp["status"] == "PASS", ramp["findings"]
    loop = _blink_frames((200, 150), (0, 0, 0), (255, 255, 255), 2, 400)
    loop.info["plays"] = 0
    assert screen_frames(loop, white)["status"] == "PASS"
    fast_loop = _blink_frames((200, 150), (0, 0, 0), (255, 255, 255), 2, 100)
    fast_loop.info["plays"] = 0
    assert screen_frames(fast_loop, white)["status"] == "FAIL"
    checker = np.indices((150, 200)).sum(axis=0) % 2
    frames = []
    for i in range(12):
        arr = np.zeros((150, 200, 4), np.uint8)
        arr[..., 3] = 255
        arr[..., :3] = (255 * ((checker + i) % 2))[..., None]
        frames.append((i * 100.0, 100.0, arr))
    plain = screen_frames(Timeline({"source": "synthetic", "format": "synthetic", "source_size": [200, 150], "analysis_size": [200, 150], "plays": 1}, iter(frames)), white)
    frames = [(t, d, a) for t, d, a in frames]
    smooth = screen_frames(Timeline({"source": "synthetic", "format": "synthetic", "source_size": [200, 150], "analysis_size": [200, 150], "plays": 1}, iter(frames)), white, smooth=2)
    assert plain["status"] == "FAIL" and smooth["status"] == "PASS", (plain["status"], smooth["status"])
    # the area is exact at full resolution: 21,900 flashing px fails and 21,750 passes against 21,824
    def rect_blink(w, h, size=(200, 150), source=None, count=12):
        frames = []
        for i in range(count):
            arr = np.zeros((size[1], size[0], 4), np.uint8)
            arr[..., 3] = 255
            if i % 2:
                arr[:h, :w, :3] = 255
            frames.append((i * 100.0, 100.0, arr))
        return Timeline({"source": "synthetic", "format": "synthetic", "source_size": list(source or size),
                         "analysis_size": list(size), "plays": 1}, iter(frames))
    over = screen_frames(rect_blink(150, 146), white)
    under = screen_frames(rect_blink(150, 145), white)
    assert over["status"] == "FAIL" and under["status"] == "WARN", (over["findings"], under["findings"])
    assert over["backgrounds"]["#ffffff"]["general"]["flashing_area_css_px"] == 21900.0
    # below full resolution, a result near the limit asks for a full-resolution rerun
    near = screen_frames(rect_blink(74, 74, source=(400, 300)), white)
    assert any(f["code"] == "near-limit-at-reduced-resolution" for f in near["findings"]), near["findings"]
    assert not any(f["code"] == "near-limit-at-reduced-resolution" for f in over["findings"])
    # opaque frames are tracked once; transparency arriving later still splits the backgrounds correctly
    frames = []
    for i in range(14):
        arr = np.full((150, 200, 4), 255, np.uint8)
        if i >= 2:
            arr[..., 3] = 0 if i % 2 else 255
        frames.append((i * 100.0, 100.0, arr))
    mixed = screen_frames(Timeline({"source": "synthetic", "format": "synthetic", "source_size": [200, 150],
                                    "analysis_size": [200, 150], "plays": 1}, iter(frames)), [(255, 255, 255), (0, 0, 0)])
    assert mixed["backgrounds"]["#000000"]["general"]["max_flashes_per_second"] >= 3.5, mixed["backgrounds"]
    assert mixed["backgrounds"]["#ffffff"]["general"]["max_transitions_in_window"] == 0, mixed["backgrounds"]
    series = analyse_series({"regions": {"main": [{"t": i * 0.1, "luminance": 0.1 if i % 2 == 0 else 0.9} for i in range(12)]},
                             "display_css": [1024, 768]})
    assert series["status"] == "FAIL", series
    events = analyse_events({"events": [{"time": 0.1 * i, "area_fraction": 0.2, "region": f"r{i % 2}"} for i in range(5)]})
    assert events["status"] == "FAIL", events
    return {"status": "PASS", "checks": ["large blink FAIL", "warned context WARN", "small blink WARN", "3 flashes PASS", "3.5 flashes FAIL",
                                          "red flash FAIL", "bright pair PASS", "ramp PASS", "slow loop PASS", "fast loop seam FAIL",
                                          "checkerboard FAIL, smoothed PASS", "exact area at the limit", "near-limit flag below full resolution",
                                          "opaque-then-transparent backgrounds", "series FAIL", "events FAIL"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?", help="animated image, video, frame folder, or JSON (series or events)")
    parser.add_argument("--input", dest="input_flag", help="same as the positional input")
    parser.add_argument("--fps", type=float, help="frame rate for a folder of stills or to override a video")
    parser.add_argument("--durations", help="comma-separated frame durations in ms for a folder of stills")
    parser.add_argument("--pattern", default="*.png", help="glob for a frame folder (default *.png)")
    parser.add_argument("--background", default="#ffffff,#000000", help="review backgrounds that transparent pixels are composited over")
    parser.add_argument("--display-css", help="size in CSS px at which the picture is shown, e.g. 1280x720 (default: its own size)")
    parser.add_argument("--field-css", default="341x256", help="10-degree field in CSS px (default 341x256)")
    parser.add_argument("--analysis-width", type=int, default=None,
                        help="scale frames to this width before analysis (default: full resolution); faster, but the "
                             "measured area moves by several per cent, and results near the limit are flagged")
    parser.add_argument("--plays", type=int, help="override the play count; 0 means loop forever")
    parser.add_argument("--max-flashes", type=int, default=3, help="flashes allowed in one second (default 3)")
    parser.add_argument("--red-basis", choices=["linear", "encoded"], default="linear")
    parser.add_argument("--smooth", type=int, default=0, help="box-filter size in analysis px to apply the fine-pattern exception")
    parser.add_argument("--warned-context", help="the stated, warned context in which flashing above the limit is accepted")
    parser.add_argument("--map", help="write a PNG of the worst per-pixel flash counts")
    parser.add_argument("--output", help="write the JSON report here")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--force", action="store_true", help="replace existing output files")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = _self_test()
            emit_json(result)
            return 0
        source = args.input_flag or args.input
        if not source:
            parser.error("give an input or --self-test")
        path = Path(source)
        if path.suffix.lower() == ".json":
            spec = load_json(path)
            if not isinstance(spec, dict):
                raise ValueError("the JSON root must be an object")
            if "events" in spec:
                report = analyse_events(spec)
            elif "frame_paths" in spec:
                timeline = open_timeline(Path(spec["frame_paths"][0]).parent, fps=spec.get("fps"), pattern="*" + Path(spec["frame_paths"][0]).suffix,
                                         analysis_width=args.analysis_width)
                report = screen_frames(timeline, [parse_colour(c) for c in args.background.split(",")])
            else:
                report = analyse_series(spec)
        else:
            if args.warned_context is not None and len(args.warned_context.strip()) < 10:
                raise ValueError("--warned-context needs a real statement of the context (at least 10 characters)")
            durations = [float(v) for v in args.durations.split(",")] if args.durations else None
            timeline = open_timeline(path, fps=args.fps, durations=durations, pattern=args.pattern, analysis_width=args.analysis_width)
            display = parse_size(args.display_css, "--display-css") if args.display_css else None
            report = screen_frames(timeline, [parse_colour(c) for c in args.background.split(",")], display,
                                   parse_size(args.field_css, "--field-css"), args.plays, args.max_flashes, args.red_basis,
                                   args.smooth, warned_context=args.warned_context, keep_map=bool(args.map))
            if args.map:
                report["map"] = write_map(report, args.map, args.force, sources=[source])
            report.pop("_map", None)
        emit_json(report, args.output, args.force, sources=[source])
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError, KeyError, RuntimeError) as exc:
        sys.stderr.write(f"flash_luminance_audit: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
