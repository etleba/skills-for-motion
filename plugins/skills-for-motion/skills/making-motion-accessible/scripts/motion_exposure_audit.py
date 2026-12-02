#!/usr/bin/env python3
"""Measure how much screen area moves, and for how long, in decoded frames (area-time exposure).

For every pair of successive frames the script marks the pixels that changed by more than a threshold and
converts that area to a fraction of a stated viewport. The change between frames i-1 and i is spread over
the time between their start times. Exposure is the integral of that fraction over time, in
viewport-fraction seconds: a constant 40% of the viewport moving for 2.5 s gives 1.0. Because each pixel is
counted once per interval, layers that overlap are not counted twice (an event-by-event sum would count
them twice; motion_exposure_budget.py reports both for authored timelines).

Reported: exposure, peak fraction, mean fraction while moving, moving time, longest continuous moving run,
time with 25% or more of the viewport changing, the union of every pixel that ever changed, and the same
figures scaled to the play count or to one minute of steady looping. Motion over five seconds that starts
automatically is flagged, because WCAG 2.2 SC 2.2.2 asks for a way to pause, stop or hide it.
Exposure is a measured proxy for how much movement an animation adds to a page. It is not a comfort,
vestibular or medical threshold, and it says nothing about direction, speed or depth (use
camera_motion_profile.py for those).

Usage:
  motion_exposure_audit.py animation.gif|video.mp4|FOLDER [--fps N | --durations ms,ms,...]
        [--viewport 1280x800] [--display-css WxH] [--background "#ffffff"] [--change-threshold 8]
        [--plays N] [--budget VIEWPORT_SECONDS] [--user-started] [--profile] [--map union.png]
        [--output r.json [--force]]
  motion_exposure_audit.py --self-test
Exit codes: 0 PASS or WARN, 1 FAIL (a stated budget exceeded), 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import (Timeline, composite_over, emit_json, finding, finite, open_timeline, overall,  # noqa: E402
                        parse_colour, parse_size, save_image)

LARGE_AREA = 0.25
AUTOPLAY_LIMIT_MS = 5000.0


def measure(timeline, background=(255, 255, 255), threshold=8, viewport=(1280.0, 800.0), display_css=None,
            plays=None, budget=None, user_started=False, profile=False, keep_union=False):
    import numpy as np
    info = timeline.info
    frames = list(timeline)
    if len(frames) < 2:
        raise ValueError("at least two frames are needed to measure change")
    analysis_w, analysis_h = info["analysis_size"]
    shown_w, shown_h = display_css or tuple(info["source_size"])
    scale = analysis_w / shown_w
    viewport_area = viewport[0] * viewport[1]
    plays = info.get("plays", 1) if plays is None else plays
    previous = composite_over(frames[0][2], background).astype(np.int16)
    union = np.zeros(previous.shape[:2], bool)
    counts = np.zeros(previous.shape[:2], np.int32)
    rows = []
    for index in range(1, len(frames)):
        t0, d0, _ = frames[index - 1]
        t1 = frames[index][0]
        current = composite_over(frames[index][2], background).astype(np.int16)
        changed = np.abs(current - previous).max(axis=2) > threshold
        union |= changed
        counts += changed
        css_px = float(changed.sum()) / (scale * scale)
        fraction = min(1.0, css_px / viewport_area)
        rows.append((t0, max(t1 - t0, 0.0), fraction, css_px))
        previous = current
    cycle_ms = frames[-1][0] + frames[-1][1] - frames[0][0]
    exposure = sum(f * d / 1000.0 for _, d, f, _ in rows)
    moving = [(t, d, f) for t, d, f, _ in rows if f > 0]
    moving_ms = sum(d for _, d, _ in moving)
    peak = max((f for _, _, f, _ in rows), default=0.0)
    large_ms = sum(d for _, d, f, _ in rows if f >= LARGE_AREA)
    longest, run = 0.0, 0.0
    for _, d, f, _ in rows:
        run = run + d if f > 0 else 0.0
        longest = max(longest, run)
    union_fraction = min(1.0, float(union.sum()) / (scale * scale) / viewport_area)
    mean_moving = (sum(f * d for _, d, f in moving) / moving_ms) if moving_ms else 0.0
    total = {}
    if plays and plays > 0:
        total = {"plays": plays, "exposure_viewport_seconds": exposure * plays, "moving_ms": moving_ms * plays,
                 "run_ms": cycle_ms * plays}
    loops = plays == 0
    per_minute = exposure * 60000.0 / cycle_ms if loops and cycle_ms > 0 else None
    findings = []
    continuous_ms = longest if not loops else (cycle_ms if moving_ms >= cycle_ms * 0.999 else longest)
    if not user_started and (loops and moving_ms > 0 or continuous_ms > AUTOPLAY_LIMIT_MS or (total and total["moving_ms"] > AUTOPLAY_LIMIT_MS)):
        findings.append(finding("WARN", "autoplay-over-five-seconds",
                                "motion that starts automatically and lasts more than five seconds (or repeats without end) needs a way to "
                                "pause, stop or hide it (WCAG 2.2 SC 2.2.2) unless it is essential",
                                longest_run_ms=longest, loops_forever=loops))
    if budget is not None:
        value = total.get("exposure_viewport_seconds", exposure) if not loops else exposure
        if value > budget:
            findings.append(finding("FAIL", "exposure-over-budget",
                                    f"exposure {value:.3f} viewport-seconds exceeds the stated budget {budget}; shorten, shrink, quieten or stop the motion",
                                    exposure=value, budget=budget))
    if peak >= LARGE_AREA:
        findings.append(finding("WARN", "large-area-change",
                                "a quarter or more of the viewport changes at once; check camera_motion_profile.py for travel, zoom and parallax "
                                "and offer a reduced alternative", peak_fraction=round(peak, 4)))
    report = {"tool": "motion_exposure_audit", "source": info["source"], "format": info.get("format"), "frames": len(frames),
              "analysis_px": [analysis_w, analysis_h], "viewport_css_px": list(viewport), "change_threshold_levels": threshold,
              "cycle_ms": cycle_ms, "plays": plays,
              "per_play": {"exposure_viewport_seconds": round(exposure, 9), "peak_fraction": round(peak, 6),
                           "mean_fraction_while_moving": round(mean_moving, 6), "moving_ms": moving_ms,
                           "longest_run_ms": longest, "large_area_ms": large_ms,
                           "union_of_changed_pixels_fraction": round(union_fraction, 6)},
              "total": total or None, "exposure_per_minute_if_looping": per_minute, "findings": findings,
              "status": overall(findings),
              "notes": ["measured from pixels; overlapping layers are counted once per interval",
                        "a proxy for added movement, not a comfort, vestibular or medical threshold"] + list(info.get("notes", []))}
    if profile:
        step = max(1, len(rows) // 300)
        report["profile"] = [{"t_ms": round(t, 1), "fraction": round(f, 6)} for t, _, f, _ in rows[::step]]
    if keep_union:
        report["_union"] = (counts, composite_over(frames[0][2], background))
    return report


def write_union_map(report, path, force=False, sources=()):
    import numpy as np
    from PIL import Image
    counts, base = report["_union"]
    peak = max(1, int(counts.max()))
    heat = np.clip(counts / peak, 0, 1)[..., None]
    out = base.astype(np.float64) * 0.4 + 255 * 0.15
    out = out * (1 - heat) + np.array([255.0, 90.0, 20.0]) * heat
    image = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    factor = max(1, 480 // max(1, image.width))
    if factor > 1:
        image = image.resize((image.width * factor, image.height * factor), Image.NEAREST)
    return save_image(image, path, force, sources)


def _synthetic(size, boxes, ms, plays=1):
    import numpy as np
    frames = []
    for i, (x, y, w, h) in enumerate(boxes):
        arr = np.full((size[1], size[0], 4), 255, np.uint8)
        arr[y:y + h, x:x + w, :3] = (20, 20, 20)
        frames.append((i * ms, float(ms), arr))
    return Timeline({"source": "synthetic", "format": "synthetic", "source_size": list(size), "analysis_size": list(size), "plays": plays}, iter(frames))


def _self_test():
    # a 20 x 20 square stepping 20 px each frame: each step changes 800 px (the old and new squares), 5 steps of 0.1 s
    boxes = [(10 + 20 * i, 40, 20, 20) for i in range(6)]
    report = measure(_synthetic((200, 100), boxes, 100), viewport=(200.0, 100.0))
    expected = 5 * (800 / 20000) * 0.1
    assert abs(report["per_play"]["exposure_viewport_seconds"] - expected) < 1e-9, report["per_play"]
    assert report["per_play"]["moving_ms"] == 500 and report["per_play"]["longest_run_ms"] == 500
    assert abs(report["per_play"]["union_of_changed_pixels_fraction"] - (6 * 400) / 20000) < 1e-9
    # two layers moving over the same pixels count once per interval
    still = measure(_synthetic((200, 100), [(10, 40, 20, 20)] * 4, 100), viewport=(200.0, 100.0))
    assert still["per_play"]["exposure_viewport_seconds"] == 0 and still["per_play"]["moving_ms"] == 0
    # a whole-frame change for 6 s that loops forever: warning, and the exposure per minute
    long = _synthetic((100, 100), [(0, 0, 100, 100) if i % 2 == 0 else (0, 0, 1, 1) for i in range(61)], 100, plays=0)
    out = measure(long, viewport=(100.0, 100.0))
    assert any(f["code"] == "autoplay-over-five-seconds" for f in out["findings"]), out["findings"]
    assert out["per_play"]["peak_fraction"] >= 0.99 and any(f["code"] == "large-area-change" for f in out["findings"])
    started = measure(_synthetic((100, 100), [(0, 0, 100, 100) if i % 2 == 0 else (0, 0, 1, 1) for i in range(61)], 100, plays=0),
                      viewport=(100.0, 100.0), user_started=True)
    assert not any(f["code"] == "autoplay-over-five-seconds" for f in started["findings"])
    over = measure(_synthetic((200, 100), boxes, 100), viewport=(200.0, 100.0), budget=0.001)
    assert over["status"] == "FAIL"
    return {"status": "PASS", "checks": ["stepping square exposure 0.02 viewport-seconds", "union counted once", "static frames zero",
                                          "autoplay warning", "budget FAIL"], "exposure": expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--input", dest="input_flag")
    parser.add_argument("--fps", type=float)
    parser.add_argument("--durations")
    parser.add_argument("--pattern", default="*.png")
    parser.add_argument("--viewport", default="1280x800", help="viewport in CSS px that the fractions refer to")
    parser.add_argument("--display-css", help="size in CSS px at which the picture is shown (default: its own size)")
    parser.add_argument("--background", default="#ffffff")
    parser.add_argument("--change-threshold", type=int, default=8, help="levels (0-255) a pixel must change by to count (default 8)")
    parser.add_argument("--analysis-width", type=int, default=480)
    parser.add_argument("--plays", type=int, help="override the play count; 0 means loop forever")
    parser.add_argument("--budget", type=float, help="fail when exposure exceeds this many viewport-seconds")
    parser.add_argument("--user-started", action="store_true", help="the motion starts only on user action, so SC 2.2.2 does not apply")
    parser.add_argument("--profile", action="store_true", help="include the changed fraction over time (at most 300 points)")
    parser.add_argument("--map", help="write a PNG showing how often each pixel changed")
    parser.add_argument("--output")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        source = args.input_flag or args.input
        if not source:
            parser.error("give an input or --self-test")
        durations = [float(v) for v in args.durations.split(",")] if args.durations else None
        timeline = open_timeline(source, fps=args.fps, durations=durations, pattern=args.pattern, analysis_width=args.analysis_width)
        display = parse_size(args.display_css, "--display-css") if args.display_css else None
        report = measure(timeline, parse_colour(args.background), args.change_threshold, parse_size(args.viewport, "--viewport"),
                         display, args.plays, args.budget, args.user_started, args.profile, keep_union=bool(args.map))
        if args.map:
            report["map"] = write_union_map(report, args.map, args.force, sources=[source])
        report.pop("_union", None)
        emit_json(report, args.output, args.force, sources=[source])
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError, RuntimeError) as exc:
        sys.stderr.write(f"motion_exposure_audit: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
