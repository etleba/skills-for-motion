#!/usr/bin/env python3
"""Audit how a delivered compact animation repeats: seam, holds, focal events, stable regions, run length.

Decodes an animated GIF/APNG/WebP (or a frame folder/manifest with exposures), composites every
frame on each review background, and measures the change across each step including the wrap
step from the last frame back to the first when the animation repeats. It reports:

- the seam: a repeated endpoint (the opening state is shown twice, a hitch), a pop (the wrap
  step changes far more than ordinary steps) or an ordinary step;
- holds: runs of unchanged frames, their duration, and moving versus held time;
- focal events: the largest changes per cycle and when they happen;
- stable regions: boxes that must not change (a label, a value), with any frames where they do;
- total auto-playing motion against the 5-second WCAG 2.2.2 boundary;
- optionally, return-frame candidates: frames in a late time window closest to the opening
  state, for cutting a loop out of a longer capture.

Numeric mode audits sampled channels instead: {"samples": [{"t": 0, "value": [x, y]}, ...],
"includes_endpoint": true|false}. With the endpoint included, first and last values must match;
without it, the wrap step is compared with ordinary steps for both position and speed.

Usage:
  badge_loop_audit.py --media badge.gif [--background "#ffffff,#0d1117"] [--stable "x,y,w,h" ...]
                      [--return-window "late:0.35" | --return-window "1200,2400"] [--plays N]
  badge_loop_audit.py --frames DIR --durations 80,80,600 [...]
  badge_loop_audit.py --samples samples.json
  badge_loop_audit.py --self-test
Add --output report.json [--force] to save the report. Requires Pillow and numpy for media.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finding, finite, load_frames, load_json, overall, parse_colour  # noqa: E402

EPSILON = 0.5          # mean absolute code-value difference treated as "unchanged"
POP_RATIO = 3.0        # wrap step this many times the median moving step is a pop
WCAG_222_MS = 5000


def _composites(frames, background):
    import numpy as np
    from PIL import Image
    out = []
    for image, _ in frames:
        base = Image.new("RGBA", image.size, background + (255,))
        out.append(np.asarray(Image.alpha_composite(base, image).convert("RGB"), dtype=np.int16))
    return out


def _step(a, b, threshold=8):
    import numpy as np
    diff = np.abs(a - b)
    return float(diff.mean()), float((diff.max(axis=2) > threshold).mean())


def audit_frames(frames, info, backgrounds, stable_regions=(), return_window=None, plays=None):
    import numpy as np
    durations = [d for _, d in frames]
    cycle = sum(durations)
    plays = info.get("plays", 1) if plays is None else plays
    repeats = plays != 1 and len(frames) > 1
    starts = [sum(durations[:i]) for i in range(len(frames))]
    findings, per_background = [], {}
    for background in backgrounds:
        images = _composites(frames, background)
        steps = [_step(images[i], images[i + 1]) for i in range(len(images) - 1)]
        wrap = _step(images[-1], images[0]) if len(images) > 1 else (0.0, 0.0)
        moving = [s[0] for s in steps if s[0] > EPSILON]
        median_moving = statistics.median(moving) if moving else 0.0
        seam = "not-repeating"
        if repeats:
            if wrap[0] <= EPSILON and median_moving > EPSILON:
                seam = "repeated-endpoint"
            elif median_moving > 0 and wrap[0] > POP_RATIO * median_moving:
                seam = "pop"
            elif wrap[0] <= EPSILON:
                seam = "static"
            else:
                seam = "ordinary-step"
        holds, run_start = [], 0
        for i in range(1, len(images) + 1):
            if i == len(images) or steps[i - 1][0] > EPSILON:
                run = list(range(run_start, i))
                total = sum(durations[j] for j in run)
                holds.append({"frames": [run[0], run[-1]], "start_ms": starts[run[0]], "duration_ms": total})
                run_start = i
        if repeats and seam in ("repeated-endpoint", "static") and len(holds) > 1:
            first, last = holds[0], holds[-1]
            joined = {"frames": [last["frames"][0], first["frames"][1]], "start_ms": last["start_ms"],
                      "duration_ms": last["duration_ms"] + first["duration_ms"], "wraps": True}
            holds = [joined] + holds[1:-1]
        longest = max(holds, key=lambda h: h["duration_ms"]) if holds else None
        moving_ms = sum(durations[i] for i in range(len(steps)) if steps[i][0] > EPSILON)
        events = sorted(({"step": f"{i}->{i + 1}", "at_ms": starts[i + 1], "mean_change": round(s[0], 3),
                          "changed_fraction": round(s[1], 4)} for i, s in enumerate(steps)),
                        key=lambda e: -e["changed_fraction"])[:5]
        stable_hits = []
        for region in stable_regions:
            x, y, w, h = region
            for i in range(len(images)):
                ref = images[0][y:y + h, x:x + w]
                cur = images[i][y:y + h, x:x + w]
                if ref.size and float(np.abs(cur - ref).max()) > 8:
                    stable_hits.append({"region": list(region), "frame": i, "at_ms": starts[i]})
        per_background["#%02x%02x%02x" % background] = {
            "step_mean_change": [round(s[0], 3) for s in steps], "wrap_mean_change": round(wrap[0], 3),
            "median_moving_step": round(median_moving, 3), "seam": seam, "holds": holds,
            "longest_hold": longest, "moving_ms": moving_ms, "focal_events": events, "stable_region_changes": stable_hits}
        label = "#%02x%02x%02x" % background
        if seam == "repeated-endpoint":
            findings.append(finding("WARN", "repeated-endpoint",
                                    "the last frame equals the first, so the opening state is shown twice at every repeat (a hitch)",
                                    background=label, extra_hold_ms=durations[-1]))
        elif seam == "pop":
            findings.append(finding("WARN", "seam-pop", "the wrap step changes far more than ordinary steps",
                                    background=label, wrap=round(wrap[0], 3), median=round(median_moving, 3)))
        if stable_hits:
            findings.append(finding("FAIL", "stable-region-changed", "a region declared stable changes during playback",
                                    background=label, first=stable_hits[0], count=len(stable_hits)))
    exposure = None if plays == 0 else cycle * plays
    if len(frames) > 1 and (exposure is None or exposure > WCAG_222_MS):
        findings.append(finding("WARN", "motion-over-5s",
                                "auto-playing motion runs longer than 5 s; give the host a pause/stop/hide control or shorten to a finite run",
                                exposure_ms=exposure))
    report = {"frames": len(frames), "durations_ms": durations, "cycle_ms": cycle, "plays": plays,
              "motion_exposure_ms": exposure, "backgrounds": per_background}
    if return_window:
        images = _composites(frames, backgrounds[0])
        lo, hi = return_window
        candidates = []
        for i in range(1, len(images)):
            if lo <= starts[i] <= hi:
                candidates.append({"frame": i, "at_ms": starts[i], "mismatch_to_opening": round(_step(images[i], images[0])[0], 3)})
        candidates.sort(key=lambda c: c["mismatch_to_opening"])
        report["return_candidates"] = candidates[:5]
        if not candidates:
            findings.append(finding("WARN", "no-return-candidates", "no frame starts inside the requested window", window=[lo, hi]))
    report["findings"] = findings
    report["status"] = overall(findings)
    return report


def audit_samples(spec):
    rows = sorted(spec["samples"], key=lambda s: finite(s.get("t"), "t"))
    if len(rows) < 3:
        raise ValueError("need at least three samples")
    times = [finite(r["t"], "t") for r in rows]
    values = [r["value"] if isinstance(r["value"], list) else [r["value"]] for r in rows]
    values = [[finite(v, "value") for v in vec] for vec in values]

    def distance(a, b):
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))

    steps = [distance(values[i], values[i + 1]) for i in range(len(values) - 1)]
    speeds = [steps[i] / (times[i + 1] - times[i]) for i in range(len(steps))]
    findings = []
    tolerance = finite(spec.get("position_tolerance", 1e-6), "position_tolerance", minimum=0)
    if spec.get("includes_endpoint", True):
        gap = distance(values[0], values[-1])
        if gap > tolerance:
            findings.append(finding("FAIL", "endpoint-mismatch", "first and last samples should be the same state",
                                    gap=gap, tolerance=tolerance))
        seam_speed_ratio = speeds[-1] / speeds[0] if speeds[0] else None
        result = {"endpoint_gap": gap}
    else:
        dt = finite(spec.get("period"), "period", minimum=0) - (times[-1] - times[0])
        if dt <= 0:
            raise ValueError("period must exceed the sampled span when the endpoint is not included")
        wrap = distance(values[-1], values[0])
        wrap_speed = wrap / dt
        median_step = statistics.median(steps)
        if median_step and wrap > POP_RATIO * median_step:
            findings.append(finding("FAIL", "wrap-jump", "the wrap step is much larger than ordinary steps",
                                    wrap=wrap, median_step=median_step))
        seam_speed_ratio = wrap_speed / statistics.median(speeds) if statistics.median(speeds) else None
        result = {"wrap_step": wrap, "wrap_speed": wrap_speed}
    if seam_speed_ratio is not None and not 0.5 <= seam_speed_ratio <= 2.0:
        findings.append(finding("WARN", "speed-seam", "speed across the seam differs from the surrounding motion by over 2x",
                                ratio=round(seam_speed_ratio, 3)))
    result.update({"steps": steps, "seam_speed_ratio": seam_speed_ratio, "findings": findings, "status": overall(findings)})
    return result


def _self_test():
    out = {}
    circle = [{"t": i / 8, "value": [math.cos(2 * math.pi * i / 8), math.sin(2 * math.pi * i / 8)]} for i in range(9)]
    assert audit_samples({"samples": circle})["status"] == "PASS"
    open_cycle = {"samples": circle[:-1], "includes_endpoint": False, "period": 1.0}
    assert audit_samples(open_cycle)["status"] == "PASS"
    broken = {"samples": circle[:-1] + [{"t": 1.0, "value": [0.5, 0.0]}]}
    assert audit_samples(broken)["status"] == "FAIL"
    out["numeric"] = "PASS"
    try:
        from PIL import Image
    except ImportError:
        out["media"] = "NOT RUN (Pillow absent)"
        return {"status": "PASS", **out}
    with tempfile.TemporaryDirectory() as tmp:
        def frame(x, label=True):
            image = Image.new("RGBA", (40, 12), (0, 0, 0, 0))
            for yy in range(2, 10):
                for xx in range(x, x + 8):
                    image.putpixel((xx, yy), (240, 80, 30, 255))
            if label:
                for xx in range(30, 38):
                    image.putpixel((xx, 6), (20, 20, 20, 255))
            return image
        positions = [0, 4, 8, 12, 8, 4, 0]
        path = Path(tmp) / "loop.gif"
        images = [frame(x) for x in positions]
        images[0].save(path, save_all=True, append_images=images[1:], duration=[80] * 6 + [500], loop=0, disposal=2)
        frames, info = load_frames(media=path)
        report = audit_frames(frames, info, [(255, 255, 255)], stable_regions=[(28, 4, 12, 6)])
        bg = report["backgrounds"]["#ffffff"]
        assert bg["seam"] == "repeated-endpoint" and report["plays"] == 0, bg
        assert any(f["code"] == "motion-over-5s" for f in report["findings"])
        assert report["status"] == "WARN" and not bg["stable_region_changes"]
        fixed = Path(tmp) / "fixed.gif"
        images[0].save(fixed, save_all=True, append_images=images[1:-1], duration=[80] * 5 + [500], loop=2, disposal=2)
        frames, info = load_frames(media=fixed)
        report = audit_frames(frames, info, [(255, 255, 255), (13, 17, 23)], return_window=(200, 600))
        assert report["backgrounds"]["#ffffff"]["seam"] == "ordinary-step", report["backgrounds"]["#ffffff"]
        assert report["plays"] == 3 and report["motion_exposure_ms"] == 3 * 900
        assert report["return_candidates"][0]["frame"] == 5, report["return_candidates"]
        moving_label = [frame(x, label=(i % 2 == 0)) for i, x in enumerate(positions[:-1])]
        bad = Path(tmp) / "bad.gif"
        moving_label[0].save(bad, save_all=True, append_images=moving_label[1:], duration=[80] * 6, loop=1, disposal=2)
        frames, info = load_frames(media=bad)
        report = audit_frames(frames, info, [(255, 255, 255)], stable_regions=[(28, 4, 12, 6)])
        assert report["status"] == "FAIL" and report["plays"] == 2
    out["media"] = "PASS"
    return {"status": "PASS", **out}


def _window(text, frames):
    if text.startswith("late:"):
        fraction = finite(float(text[5:]), "late fraction", minimum=0, maximum=1)
        total = sum(d for _, d in frames)
        return (total * (1 - fraction), total)
    lo, hi = (finite(float(v), "window") for v in text.split(","))
    return (lo, hi)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--media")
    parser.add_argument("--frames")
    parser.add_argument("--pattern", default="*.png")
    parser.add_argument("--durations", help="comma-separated exposures in ms for --frames")
    parser.add_argument("--duration-ms", type=float)
    parser.add_argument("--manifest")
    parser.add_argument("--samples", help="JSON numeric samples specification")
    parser.add_argument("--background", default="#ffffff,#0d1117", help="comma-separated review backgrounds")
    parser.add_argument("--stable", action="append", default=[], help="x,y,w,h region that must not change")
    parser.add_argument("--return-window", help="'late:0.35' or 'start_ms,end_ms'")
    parser.add_argument("--plays", type=int, help="override the play count (0 = forever)")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if args.samples:
        report = {"tool": "badge_loop_audit", "mode": "numeric", **audit_samples(load_json(args.samples))}
    else:
        durations = [float(v) for v in args.durations.split(",")] if args.durations else None
        frames, info = load_frames(args.media, args.frames, args.pattern, durations, args.duration_ms, args.manifest)
        backgrounds = [parse_colour(c) for c in args.background.split(",")]
        stable = [tuple(int(v) for v in s.split(",")) for s in args.stable]
        window = _window(args.return_window, frames) if args.return_window else None
        report = {"tool": "badge_loop_audit", "mode": "media", "source": info.get("source"),
                  **audit_frames(frames, info, backgrounds, stable, window, args.plays)}
    sources = [s for s in (args.media, args.samples, args.manifest) if s]
    emit_json(report, args.output, args.force, sources=sources)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
