#!/usr/bin/env python3
"""Screen a compact animation for flashing and measure how much moving area it puts on screen over time.

Flash screening follows the WCAG 2.2 general flash and red flash definitions:
- general flash: a pair of opposing relative-luminance changes of at least 0.1 where the darker
  state is below 0.80; red flash: a pair of opposing transitions to or from a saturated red
  (R/(R+G+B) >= 0.8 on encoded sRGB) whose CIE 1976 u'v' chromaticity difference exceeds 0.2;
- content fails when more than three flashes (seven or more transitions) fall in any one-second
  window AND the flashing pixels in that window cover more than 25% of a 10-degree field,
  estimated as 25% of a 341 x 256 CSS-pixel rectangle (21,824 CSS px^2).
Pixels are tracked one by one on each review background; a repeating animation is played for
enough cycles to cover the seam. This is a screening proxy, not a certified flash analysis.

Motion exposure integrates the area that changes in each frame interval over its duration:
area-seconds as a fraction of a stated viewport, plus peak changed fraction and moving time.
It describes how much movement the artwork adds to a page; it is not a comfort or medical limit.

Usage:
  badge_motion_exposure.py --media badge.gif [--background "#ffffff,#0d1117"] [--css-scale 1]
                           [--viewport 1280x800] [--plays N] [--output r.json [--force]]
  badge_motion_exposure.py --frames DIR --durations 100,100,... [...]
  badge_motion_exposure.py --self-test
Requires Pillow and numpy.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finding, load_frames, overall, parse_colour  # noqa: E402

FIELD_AREA_CSS_PX = 341 * 256
FLASH_AREA_LIMIT = 0.25 * FIELD_AREA_CSS_PX
WHITE_UV = (0.1978, 0.4683)


def _linear(encoded):
    import numpy as np
    c = encoded / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _states(rgb):
    """Return relative luminance, saturated-red flag and u'v' chromaticity per pixel."""
    import numpy as np
    lin = _linear(rgb.astype(np.float64))
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    denominator = x + 15 * luminance + 3 * z
    safe = np.where(denominator > 1e-9, denominator, 1.0)
    u = np.where(denominator > 1e-9, 4 * x / safe, WHITE_UV[0])
    v = np.where(denominator > 1e-9, 9 * luminance / safe, WHITE_UV[1])
    encoded = rgb.astype(np.float64)
    total = encoded.sum(axis=2)
    red = (total > 0) & (encoded[..., 0] / np.where(total > 0, total, 1) >= 0.8)
    return luminance, red, u, v


def _timeline(frames, plays):
    durations = [d for _, d in frames]
    cycle = sum(durations)
    cycles = 1 if plays == 1 else max(2, int(2000 // max(cycle, 1)) + 2)
    if plays and plays > 1:
        cycles = min(cycles, plays)
    order = list(range(len(frames))) * cycles
    starts, t = [], 0.0
    for index in order:
        starts.append(t)
        t += durations[index]
    return order, starts, t


def screen(frames, info, backgrounds, css_scale=1.0, viewport=(1280, 800), plays=None):
    import numpy as np
    from PIL import Image
    plays = info.get("plays", 1) if plays is None else plays
    order, starts, total = _timeline(frames, plays)
    findings, results = [], {}
    width, height = frames[0][0].size
    for background in backgrounds:
        label = "#%02x%02x%02x" % background
        composites = []
        for image, _ in frames:
            base = Image.new("RGBA", image.size, background + (255,))
            composites.append(np.asarray(Image.alpha_composite(base, image).convert("RGB"), dtype=np.int16))
        states = [_states(c) for c in composites]
        shape = composites[0].shape[:2]
        extreme = states[order[0]][0].copy()
        direction = np.zeros(shape, np.int8)
        red_ref_u, red_ref_v = states[order[0]][2].copy(), states[order[0]][3].copy()
        red_ref_flag = states[order[0]][1].copy()
        general_marks, red_marks = [], []
        for step, index in enumerate(order[1:], start=1):
            lum, red, u, v = states[index]
            delta = lum - extreme
            rising = (delta >= 0.1) & (direction <= 0)
            falling = (delta <= -0.1) & (direction >= 0)
            darker = np.minimum(lum, extreme)
            transition = (rising | falling) & (darker < 0.8)
            continuing = ((direction > 0) & (lum > extreme)) | ((direction < 0) & (lum < extreme))
            extreme = np.where(transition | continuing, lum, extreme)
            direction = np.where(rising & transition, 1, np.where(falling & transition, -1, direction)).astype(np.int8)
            chroma = np.hypot(u - red_ref_u, v - red_ref_v)
            red_transition = (chroma > 0.2) & (red | red_ref_flag)
            red_ref_u = np.where(red_transition, u, red_ref_u)
            red_ref_v = np.where(red_transition, v, red_ref_v)
            red_ref_flag = np.where(red_transition, red, red_ref_flag)
            general_marks.append((starts[step], transition))
            red_marks.append((starts[step], red_transition))

        def worst_window(marks):
            worst = {"max_transitions": 0, "flashing_area_css_px": 0.0, "window_start_ms": None}
            for i, (t0, _) in enumerate(marks):
                counts = np.zeros(shape, np.int32)
                for t, mark in marks[i:]:
                    if t >= t0 + 1000:
                        break
                    counts += mark
                area = float((counts >= 7).sum()) * css_scale ** 2
                if counts.max() > worst["max_transitions"] or area > worst["flashing_area_css_px"]:
                    worst = {"max_transitions": int(max(worst["max_transitions"], counts.max())),
                             "flashing_area_css_px": max(worst["flashing_area_css_px"], area),
                             "window_start_ms": t0}
            return worst

        general = worst_window(general_marks)
        red_result = worst_window(red_marks)
        for kind, result in (("general", general), ("red", red_result)):
            result["flashes_per_second_max"] = result["max_transitions"] / 2.0
            if result["flashing_area_css_px"] > FLASH_AREA_LIMIT:
                findings.append(finding("FAIL", f"{kind}-flash", f"{kind} flashing above three per second over more than the area limit",
                                        background=label, area_css_px=result["flashing_area_css_px"], limit_css_px=FLASH_AREA_LIMIT))
            elif result["max_transitions"] >= 7:
                findings.append(finding("WARN", f"{kind}-flash-small-area",
                                        f"{kind} flashing above three per second in an area below the limit; avoid it in a badge anyway",
                                        background=label, area_css_px=result["flashing_area_css_px"]))
        viewport_area = viewport[0] * viewport[1]
        area_seconds, peak, moving_ms = 0.0, 0.0, 0.0
        cycle_durations = [d for _, d in frames]
        for i in range(len(frames)):
            previous = composites[i - 1] if i > 0 else composites[-1]
            if i == 0 and plays == 1:
                continue
            changed = float((np.abs(composites[i] - previous).max(axis=2) > 8).sum()) * css_scale ** 2
            if changed:
                fraction = changed / viewport_area
                area_seconds += fraction * cycle_durations[i] / 1000.0
                peak = max(peak, changed / (width * height * css_scale ** 2))
                moving_ms += cycle_durations[i]
        cycles_counted = None if plays == 0 else plays
        results[label] = {"general_flash": general, "red_flash": red_result,
                          "exposure_per_cycle": {"viewport_area_seconds": round(area_seconds, 9),
                                                 "peak_changed_fraction_of_artwork": round(peak, 4),
                                                 "moving_ms": moving_ms},
                          "exposure_total": None if cycles_counted is None else {
                              "viewport_area_seconds": round(area_seconds * cycles_counted, 9),
                              "moving_ms": moving_ms * cycles_counted}}
    report = {"tool": "badge_motion_exposure", "artwork_px": [width, height], "css_scale": css_scale,
              "viewport_css_px": list(viewport), "plays": plays, "flash_area_limit_css_px": FLASH_AREA_LIMIT,
              "backgrounds": results, "findings": findings, "status": overall(findings),
              "note": "screening proxy following the WCAG 2.2 definitions; not a certified flash test"}
    return report


def _self_test():
    try:
        from PIL import Image
    except ImportError:
        return {"status": "NOT RUN", "reason": "Pillow absent"}

    def blink(size, a, b, count, ms):
        return [(Image.new("RGBA", size, (a if i % 2 == 0 else b) + (255,)), ms) for i in range(count)]

    white = [(255, 255, 255)]
    big = screen(blink((200, 150), (0, 0, 0), (255, 255, 255), 10, 100), {"plays": 1}, white)
    assert big["status"] == "FAIL" and big["backgrounds"]["#ffffff"]["general_flash"]["max_transitions"] >= 7, big
    small = screen(blink((100, 100), (0, 0, 0), (255, 255, 255), 10, 100), {"plays": 1}, white)
    assert small["status"] == "WARN" and any(f["code"] == "general-flash-small-area" for f in small["findings"])
    fade = [(Image.new("RGBA", (200, 150), (v, v, v, 255)), 100) for v in range(0, 256, 25)]
    assert screen(fade, {"plays": 1}, white)["status"] == "PASS"
    red = screen(blink((200, 150), (255, 0, 0), (127, 127, 127), 10, 100), {"plays": 1}, white)
    codes = {f["code"] for f in red["findings"]}
    assert "red-flash" in codes and "general-flash" not in codes, red["findings"]
    slow_loop = screen(blink((200, 150), (0, 0, 0), (255, 255, 255), 2, 400), {"plays": 0}, white)
    assert slow_loop["status"] == "PASS", slow_loop["findings"]
    pulse = []
    for i in range(6):
        image = Image.new("RGBA", (120, 20), (0, 0, 0, 0))
        for x in range(10 + i * 10, 20 + i * 10):
            for y in range(5, 15):
                image.putpixel((x, y), (20, 120, 220, 255))
        pulse.append((image, 100))
    exposure = screen(pulse, {"plays": 1}, white, viewport=(1200, 800))
    per_cycle = exposure["backgrounds"]["#ffffff"]["exposure_per_cycle"]
    assert per_cycle["moving_ms"] == 500 and abs(per_cycle["viewport_area_seconds"] - 5 * 200 / 960000 * 0.1) < 1e-9, per_cycle
    return {"status": "PASS", "large_blink": "FAIL as expected", "small_blink": "WARN as expected",
            "red_flash": "detected", "slow_loop": "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--media")
    parser.add_argument("--frames")
    parser.add_argument("--pattern", default="*.png")
    parser.add_argument("--durations")
    parser.add_argument("--duration-ms", type=float)
    parser.add_argument("--manifest")
    parser.add_argument("--background", default="#ffffff,#0d1117")
    parser.add_argument("--css-scale", type=float, default=1.0, help="CSS pixels per artwork pixel as displayed")
    parser.add_argument("--viewport", default="1280x800", help="viewport in CSS px for exposure fractions")
    parser.add_argument("--plays", type=int)
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = _self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    durations = [float(v) for v in args.durations.split(",")] if args.durations else None
    frames, info = load_frames(args.media, args.frames, args.pattern, durations, args.duration_ms, args.manifest)
    viewport = tuple(int(v) for v in args.viewport.lower().split("x"))
    report = screen(frames, info, [parse_colour(c) for c in args.background.split(",")], args.css_scale, viewport, args.plays)
    report["source"] = info.get("source")
    emit_json(report, args.output, args.force, sources=[s for s in (args.media, args.manifest) if s])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
