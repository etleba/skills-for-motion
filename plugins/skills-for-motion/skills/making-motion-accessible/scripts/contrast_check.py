#!/usr/bin/env python3
"""Measure text and mark contrast: for listed colour pairs, and through time over a changing background.

pairs mode (JSON spec) checks every pair on the colours as displayed (semi-transparent foregrounds are
composited over the background first, in encoded sRGB as browsers do):
- WCAG 2.x ratio on sRGB decoded with the 0.04045 threshold: 4.5:1 for text, 3:1 for large text (24 CSS px, or
  18.66 px bold) and for marks that carry meaning (SC 1.4.11); --enhanced asks for 7:1 and 4.5:1 (SC 1.4.6).
- APCA-W3 0.0.98G-4g signed Lc, graded against the use you name: body 75, content 60, headline 45, spot 30,
  non-text 15 (published guidance levels, not a WCAG 2 conformance test). A pair that passes WCAG but falls under
  its APCA level is flagged as a possible false pass; dark pairs (the lighter colour darker than #a0a0a0) are
  marked, because the WCAG 2 formula over-reports legibility there.
frames mode measures a text colour against the pixels behind it in every frame of a video, animated image or
frame folder, lists the intervals that fail, and gives the background luminance range that would pass.
The background for each frame is the worst pixel in the region for the text colour (the 95th percentile when the
text is lighter than the background, the 5th when darker; --bg-stat mean|p5|p95 changes this).

Usage:
  contrast_check.py pairs.json [--enhanced] [--output r.json [--force]]
  contrast_check.py frames SOURCE --fg "#ffffff" --bg-region X,Y,W,H [--fg-region X,Y,W,H] [--bg-stat worst]
        [--size-px 16] [--bold] [--non-text] [--fps N | --durations ...] [--profile] [--output r.json [--force]]
  contrast_check.py --self-test
Pairs JSON: {"backgrounds": {"light": "#ffffff"}, "pairs": [{"name": "label", "fg": "#ffffff", "bg": "#555555",
  "fg_alpha": 1.0, "size_px": 11, "bold": false, "role": "text", "use": "body"}], "states": {"pass": "#2da44e"}}
Regions are in source pixels. Exit codes: 0 PASS or WARN, 1 FAIL, 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_colour import (APCA_LEVELS, APCA_USE_MINIMUM, APCA_VERSION, apca_lc, composite, hex_to_rgb, luminance,  # noqa: E402
                            rgb_to_hex, wcag_ratio, wcag_ratio_from_luminance)
from _access_io import composite_over, emit_json, finding, finite, load_json, open_timeline, overall, SEVERITY  # noqa: E402

DARK_RANGE_LUMINANCE = float(luminance((0xA0, 0xA0, 0xA0)))


def needed_ratio(role, size_px, bold, enhanced=False):
    large = size_px >= 24 or (bold and size_px >= 18.66)
    if role == "non-text":
        return 3.0
    if enhanced:
        return 4.5 if large else 7.0
    return 3.0 if large else 4.5


def default_use(role, size_px, bold):
    if role == "non-text":
        return "non-text"
    return "headline" if size_px >= 24 or (bold and size_px >= 18.66) else "body"


def apca_level(lc):
    for name, minimum in APCA_LEVELS:
        if abs(lc) >= minimum:
            return name
    return "below every published level"


def check_pairs(spec, enhanced=False):
    findings, rows = [], []
    for index, pair in enumerate(spec.get("pairs", [])):
        for key in ("fg", "bg"):
            if key not in pair:
                raise ValueError(f"pairs[{index}] needs '{key}'")
        fg, bg = hex_to_rgb(pair["fg"]), hex_to_rgb(pair["bg"])
        alpha = finite(pair.get("fg_alpha", 1.0), "fg_alpha", 0, 1)
        shown = composite(fg, bg, alpha)
        role = pair.get("role", "text")
        if role not in ("text", "non-text"):
            raise ValueError(f"pairs[{index}].role must be 'text' or 'non-text'")
        size = finite(pair.get("size_px", 11 if role == "text" else 24), "size_px", minimum=1)
        bold = bool(pair.get("bold", False))
        use = pair.get("use") or default_use(role, size, bold)
        if use not in APCA_USE_MINIMUM:
            raise ValueError(f"pairs[{index}].use must be one of {sorted(APCA_USE_MINIMUM)}")
        ratio = wcag_ratio(shown, bg)
        need = needed_ratio(role, size, bold, enhanced)
        lc = apca_lc(shown, bg)
        lighter = max(luminance(shown), luminance(bg))
        row = {"name": pair.get("name", f"pair {index + 1}"), "shown_fg": rgb_to_hex(shown), "bg": rgb_to_hex(bg),
               "wcag_ratio": round(ratio, 2), "wcag_needed": need, "wcag_pass": ratio >= need,
               "apca_lc": round(lc, 1), "apca_version": APCA_VERSION, "apca_use": use, "apca_use_minimum": APCA_USE_MINIMUM[use],
               "apca_level_reached": apca_level(lc), "dark_range": lighter < DARK_RANGE_LUMINANCE}
        rows.append(row)
        name = row["name"]
        if ratio < need:
            findings.append(finding("FAIL", "contrast", f"{name}: {ratio:.2f}:1 is below {need}:1; change the foreground, the surface behind it or the size",
                                    pair=name, ratio=round(ratio, 3), needed=need))
            if abs(lc) >= APCA_USE_MINIMUM[use]:
                row["note"] = "APCA reaches its level for this use but WCAG 2 is the conformance test: change a colour"
        elif abs(lc) < APCA_USE_MINIMUM[use]:
            findings.append(finding("WARN", "apca-below-use-level",
                                    f"{name}: passes WCAG ({ratio:.2f}:1) but Lc {lc:.1f} is under {APCA_USE_MINIMUM[use]:.0f} for {use}; "
                                    "look at it at size, and lighten or darken the text"
                                    + (" (dark pair: WCAG 2 over-reports legibility here)" if row["dark_range"] else ""),
                                    pair=name, apca_lc=round(lc, 1)))
    themes = {}
    states = {k: hex_to_rgb(v) for k, v in spec.get("states", {}).items()}
    for theme, background in spec.get("backgrounds", {}).items():
        bg = hex_to_rgb(background)
        themes[theme] = {}
        for state, colour in states.items():
            ratio = wcag_ratio(colour, bg)
            themes[theme][state] = round(ratio, 2)
            if ratio < 3.0:
                findings.append(finding("FAIL", "state-vs-background", f"{state} is {ratio:.2f}:1 against the {theme} background; a mark that "
                                        "carries meaning needs 3:1 or an outline", theme=theme, state=state))
    return {"tool": "contrast_check", "mode": "pairs", "enhanced": enhanced, "pairs": rows, "state_contrast_by_theme": themes,
            "findings": findings, "status": overall(findings),
            "notes": ["APCA Lc is a different model from the WCAG ratio and its level is a judgement aid, not a conformance test",
                      "contrast is measured on composited colours; re-measure after encoding, theming and scaling"]}


def allowed_background_luminance(fg_luminance, needed):
    """Background relative luminances that meet `needed`: (max for a lighter text, min for a darker text)."""
    upper = (fg_luminance + 0.05) / needed - 0.05
    lower = needed * (fg_luminance + 0.05) - 0.05
    return {"if_background_is_darker": [0.0, max(0.0, upper)] if upper >= 0 else None,
            "if_background_is_lighter": [min(1.0, lower), 1.0] if lower <= 1 else None}


def lum_to_srgb_level(lum):
    import numpy as np
    from _access_colour import encode
    return float(encode(np.array(lum)))


def parse_region(text, name):
    parts = [int(float(v)) for v in str(text).replace("x", ",").split(",")]
    if len(parts) != 4 or parts[2] <= 0 or parts[3] <= 0:
        raise ValueError(f"{name} must be X,Y,W,H with positive width and height")
    return tuple(parts)


def measure_frames(timeline, fg, bg_region, fg_region=None, bg_stat="worst", size_px=16.0, bold=False, non_text=False,
                   enhanced=False, profile=False, background=(128, 128, 128)):
    import numpy as np
    from _access_colour import decode
    role = "non-text" if non_text else "text"
    need = needed_ratio(role, size_px, bold, enhanced)
    x, y, w, h = bg_region
    series, info = [], timeline.info
    sw, sh = info["source_size"]
    if x < 0 or y < 0 or x + w > sw or y + h > sh:
        raise ValueError(f"--bg-region {bg_region} is outside the {sw}x{sh} picture")
    for t, d, rgba in timeline:
        rgb = composite_over(rgba, background)
        patch = rgb[y:y + h, x:x + w].reshape(-1, 3).astype(np.float64)
        lum = decode(patch) @ np.array([0.2126, 0.7152, 0.0722])
        if fg_region:
            fx, fy, fw, fh = fg_region
            fpatch = rgb[fy:fy + fh, fx:fx + fw].reshape(-1, 3)
            fg_now = tuple(int(v) for v in np.median(fpatch, axis=0))
        else:
            fg_now = fg
        fl = luminance(fg_now)
        stat = bg_stat
        if stat == "worst":
            stat = "p95" if fl >= float(np.median(lum)) else "p5"
        value = {"mean": float(lum.mean()), "p95": float(np.percentile(lum, 95)), "p5": float(np.percentile(lum, 5))}[stat]
        ratio = wcag_ratio_from_luminance(fl, value)
        series.append({"t_ms": t, "duration_ms": d, "ratio": ratio, "bg_luminance": value, "fg_luminance": fl, "fg": rgb_to_hex(fg_now)})
    if not series:
        raise ValueError("the input produced no frames")
    intervals, current = [], None
    for row in series:
        failing = row["ratio"] < need
        if failing and current is None:
            current = {"start_ms": row["t_ms"], "end_ms": row["t_ms"] + row["duration_ms"], "min_ratio": row["ratio"]}
        elif failing:
            current["end_ms"] = row["t_ms"] + row["duration_ms"]
            current["min_ratio"] = min(current["min_ratio"], row["ratio"])
        elif current is not None:
            intervals.append(current)
            current = None
    if current:
        intervals.append(current)
    total = sum(r["duration_ms"] for r in series)
    failing_ms = sum(i["end_ms"] - i["start_ms"] for i in intervals)
    worst = min(series, key=lambda r: r["ratio"])
    fg_l = worst["fg_luminance"]
    lc_worst = None
    try:
        gray = lambda lum: lum_to_srgb_level(lum)  # noqa: E731
        lc_worst = round(apca_lc(hex_to_rgb(worst["fg"]), (round(gray(worst["bg_luminance"])),) * 3), 1)
    except Exception:
        pass
    findings = []
    if intervals:
        findings.append(finding("FAIL", "contrast-through-time",
                                f"contrast falls below {need}:1 for {failing_ms:.0f} ms of {total:.0f} ms ({len(intervals)} interval(s)); the worst is "
                                f"{worst['ratio']:.2f}:1 at {worst['t_ms']:.0f} ms. Change the text colour, add a supporting surface, or keep the "
                                "background inside the allowed luminance range", intervals=intervals[:10],
                                allowed_background_luminance=allowed_background_luminance(fg_l, need)))
    report = {"tool": "contrast_check", "mode": "frames", "source": info["source"], "frames": len(series), "needed_ratio": need,
              "bg_statistic": bg_stat, "bg_region": list(bg_region), "min_ratio": round(worst["ratio"], 3),
              "min_ratio_at_ms": worst["t_ms"], "apca_lc_at_worst_frame": lc_worst, "apca_version": APCA_VERSION,
              "failing_ms": failing_ms, "total_ms": total, "failing_intervals": intervals,
              "allowed_background_luminance": allowed_background_luminance(fg_l, need),
              "findings": findings, "status": overall(findings),
              "notes": ["the background is read from the region you name: keep it clear of the text itself",
                        "a whole-frame average would hide a local failure; choose the region the text sits on"]}
    if profile:
        step = max(1, len(series) // 300)
        report["profile"] = [{"t_ms": round(r["t_ms"], 1), "ratio": round(r["ratio"], 3)} for r in series[::step]]
    return report


def _self_test():
    import numpy as np
    from _access_io import Timeline
    r = check_pairs({"backgrounds": {"light": "#ffffff", "dark": "#0d1117"},
                     "pairs": [{"name": "value", "fg": "#ffffff", "bg": "#2da44e"}, {"name": "label", "fg": "#ffffff", "bg": "#555555"},
                               {"name": "faint", "fg": "#ffffff", "bg": "#555555", "fg_alpha": 0.4},
                               {"name": "dark pair", "fg": "#797979", "bg": "#110402"},
                               {"name": "orange", "fg": "#ffffff", "bg": "#e8780a", "use": "content"}],
                     "states": {"pass": "#2da44e", "faint": "#444444"}})
    by = {row["name"]: row for row in r["pairs"]}
    assert by["value"]["wcag_pass"] is False and abs(by["value"]["wcag_ratio"] - 3.22) < 0.02, by["value"]
    assert by["label"]["wcag_pass"] is True and by["faint"]["wcag_pass"] is False
    assert by["dark pair"]["wcag_pass"] is True and by["dark pair"]["apca_lc"] < -30 and by["dark pair"]["dark_range"]
    assert any(f["code"] == "apca-below-use-level" and f["details"]["pair"] == "dark pair" for f in r["findings"]), r["findings"]
    assert by["orange"]["wcag_pass"] is False and abs(by["orange"]["apca_lc"] + 60.7) < 0.2
    assert any(f["code"] == "state-vs-background" and f["details"]["theme"] == "dark" for f in r["findings"])
    frames = []
    for i in range(20):
        arr = np.zeros((40, 80, 4), np.uint8)
        arr[..., :3] = int(255 * i / 19)
        arr[..., 3] = 255
        frames.append((i * 100.0, 100.0, arr))
    tl = Timeline({"source": "synthetic", "source_size": [80, 40], "analysis_size": [80, 40]}, iter(frames))
    out = measure_frames(tl, (255, 255, 255), (0, 0, 80, 40))
    interval = out["failing_intervals"][0]
    assert out["status"] == "FAIL" and out["failing_intervals"] and interval["end_ms"] == 2000.0, out["failing_intervals"]
    first_fail = next(i for i in range(20) if wcag_ratio((255, 255, 255), (int(255 * i / 19),) * 3) < 4.5)
    assert interval["start_ms"] == first_fail * 100.0, (interval, first_fail)
    return {"status": "PASS", "checks": ["orange button WCAG fail, APCA Lc -60.7", "dark pair passes WCAG with Lc -31", "pair state contrast per theme",
                                          f"through-time fail from {interval['start_ms']:.0f} ms"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode_or_input", nargs="?", help="a pairs JSON file, or the word 'frames' followed by SOURCE")
    parser.add_argument("source", nargs="?")
    parser.add_argument("--fg", help="text colour #rrggbb (frames mode)")
    parser.add_argument("--fg-region", help="X,Y,W,H whose median colour is the text colour in each frame")
    parser.add_argument("--bg-region", help="X,Y,W,H of the background behind the text (frames mode)")
    parser.add_argument("--bg-stat", choices=["worst", "mean", "p5", "p95"], default="worst")
    parser.add_argument("--size-px", type=float, default=16.0, help="text size in CSS px (24 or more, or 18.66 bold, counts as large)")
    parser.add_argument("--bold", action="store_true")
    parser.add_argument("--non-text", action="store_true", help="a mark that carries meaning (3:1)")
    parser.add_argument("--enhanced", action="store_true", help="7:1 and 4.5:1 (SC 1.4.6)")
    parser.add_argument("--fps", type=float)
    parser.add_argument("--durations")
    parser.add_argument("--pattern", default="*.png")
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--output")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not args.mode_or_input:
            parser.error("give a pairs JSON, 'frames SOURCE', or --self-test")
        if args.mode_or_input == "frames":
            if not (args.source and args.bg_region and (args.fg or args.fg_region)):
                parser.error("frames mode needs SOURCE, --bg-region and --fg (or --fg-region)")
            durations = [float(v) for v in args.durations.split(",")] if args.durations else None
            timeline = open_timeline(args.source, fps=args.fps, durations=durations, pattern=args.pattern, analysis_width=None)
            fg = hex_to_rgb(args.fg) if args.fg else (255, 255, 255)
            report = measure_frames(timeline, fg, parse_region(args.bg_region, "--bg-region"),
                                    parse_region(args.fg_region, "--fg-region") if args.fg_region else None, args.bg_stat,
                                    args.size_px, args.bold, args.non_text, args.enhanced, args.profile)
            sources = [args.source]
        else:
            spec = load_json(args.mode_or_input)
            if not isinstance(spec, dict):
                raise ValueError("the pairs JSON root must be an object")
            report = check_pairs(spec, args.enhanced)
            sources = [args.mode_or_input]
        emit_json(report, args.output, args.force, sources=sources)
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError, RuntimeError) as exc:
        sys.stderr.write(f"contrast_check: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
