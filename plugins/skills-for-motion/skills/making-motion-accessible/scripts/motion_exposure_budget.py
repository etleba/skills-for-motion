#!/usr/bin/env python3
"""Budget the motion exposure of an authored timeline before it is rendered.

Input is a list of motion segments (start, end, how much of the viewport moves, and optionally how fast it
travels, zooms and rotates, and where). The script reports:
- motion_exposure: duration x viewport fraction x (travel speed + zoom rate + rotation/180), the original
  aggregate used to rank contributors, with its per-second rate and the five largest contributors;
- area-time: the integral of the moving screen-area fraction over time (fraction x duration for a constant
  area). Overlapping segments are counted once when every segment gives a rect (exact union of rectangles,
  by coordinate compression). Without rects the overlap is unknown, so the lower bound (the largest segment)
  and the upper bound (the sum, capped at the whole viewport) are both reported, and the plain sum is shown
  next to the union so double counting is visible;
- concurrency: periods when two or more segments move at once, found by sweeping segment starts and ends
  (segments are half-open [start, end), so abutting segments are not concurrent; zero-length and hidden
  segments are not counted);
- continuous motion: the longest run of time with any segment active, with overlapping and abutting segments merged.
Area-time is an authored proxy for how much movement a design adds. It is not a comfort, vestibular or medical
threshold; peak area, travel speed, zoom and repetition stay separate figures.
Input is checked against assets/motion-exposure.schema.json.

Usage:
  motion_exposure_budget.py timeline.json [--output r.json [--force]]
  motion_exposure_budget.py --self-test
Timeline JSON: {"duration_ms": 4000, "autoplay": true, "repeats": 1, "loops_forever": false, "budget_viewport_seconds": 0.5,
  "segments": [{"id": "hero", "start_ms": 0, "end_ms": 1200, "viewport_fraction": 0.6, "rect": [0.2, 0, 0.8, 1],
                "speed_viewports_per_s": 0.4, "zoom_rate_per_s": 0.2, "rotation_deg_per_s": 0, "visible": true}]}
Exit codes: 0 PASS or WARN, 1 FAIL (budget exceeded), 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import emit_json, finding, finite, overall  # noqa: E402
from _schema_check import require_valid  # noqa: E402

AUTOPLAY_LIMIT_MS = 5000.0


def rect_area(rect):
    x0, y0, x1, y1 = rect
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def union_area(rects):
    """Exact area of the union of axis-aligned rectangles (coordinates in viewport fractions)."""
    rects = [r for r in rects if rect_area(r) > 0]
    if not rects:
        return 0.0
    xs = sorted({r[0] for r in rects} | {r[2] for r in rects})
    total = 0.0
    for left, right in zip(xs, xs[1:]):
        spans = sorted((r[1], r[3]) for r in rects if r[0] <= left and r[2] >= right)
        covered, end = 0.0, None
        for a, b in spans:
            if end is None or a > end:
                covered += b - a
                end = b
            elif b > end:
                covered += b - end
                end = b
        total += covered * (right - left)
    return total


def _segments(spec):
    rows, findings = [], []
    for index, seg in enumerate(spec["segments"]):
        start, end = finite(seg["start_ms"], f"segments[{index}].start_ms"), finite(seg["end_ms"], f"segments[{index}].end_ms")
        if end < start:
            raise ValueError(f"segments[{index}] ({seg['id']}): end_ms is before start_ms")
        fraction = min(1.0, max(0.0, float(seg.get("viewport_fraction", 0.0))))
        rect = None
        if seg.get("rect") is not None:
            raw = [finite(v, f"segments[{index}].rect") for v in seg["rect"]]
            if len(raw) != 4 or raw[2] < raw[0] or raw[3] < raw[1]:
                raise ValueError(f"segments[{index}] ({seg['id']}): rect must be [x0, y0, x1, y1] with x1 >= x0 and y1 >= y0")
            rect = [min(1.0, max(0.0, v)) for v in raw]
            if "viewport_fraction" in seg and abs(rect_area(rect) - fraction) > 1e-6:
                findings.append(finding("WARN", "fraction-conflict", f"{seg['id']}: viewport_fraction {fraction} differs from the rect area "
                                        f"{rect_area(rect):.6f}; the rect is used", segment=seg["id"]))
            fraction = rect_area(rect)
        visible = bool(seg.get("visible", True))
        rows.append({"id": str(seg["id"]), "start": start, "end": end, "fraction": fraction, "rect": rect,
                     "speed": max(0.0, float(seg.get("speed_viewports_per_s", 0.0))),
                     "zoom": max(0.0, float(seg.get("zoom_rate_per_s", 0.0))),
                     "rotation": max(0.0, float(seg.get("rotation_deg_per_s", 0.0))) / 180.0, "visible": visible})
    return rows, findings


def audit(spec):
    total_ms = finite(spec["duration_ms"], "duration_ms", minimum=0.001)
    rows, findings = _segments(spec)
    live = [r for r in rows if r["visible"] and r["end"] > r["start"]]
    skipped = [r["id"] for r in rows if r not in live]
    contributors, aggregate = [], 0.0
    for r in live:
        seconds = (r["end"] - r["start"]) / 1000.0
        value = seconds * r["fraction"] * (r["speed"] + r["zoom"] + r["rotation"])
        aggregate += value
        contributors.append({"id": r["id"], "duration_ms": r["end"] - r["start"], "exposure": value})
    contributors.sort(key=lambda x: x["exposure"], reverse=True)
    cuts = sorted({r["start"] for r in live} | {r["end"] for r in live})
    slices, sum_t, union_t, lower_t, upper_t = [], 0.0, 0.0, 0.0, 0.0
    exact = bool(live) and all(r["rect"] is not None for r in live)
    peak_active, periods = 0, []
    moving_ms, longest, run_start, run_end = 0.0, 0.0, None, None
    peak_lower, peak_upper, peak_union = 0.0, 0.0, 0.0
    for a, b in zip(cuts, cuts[1:]):
        active = [r for r in live if r["start"] <= a and r["end"] >= b]
        if not active:
            run_start = None
            continue
        seconds = (b - a) / 1000.0
        fractions = [r["fraction"] for r in active]
        s, lo, hi = sum(fractions), max(fractions), min(1.0, sum(fractions))
        sum_t += s * seconds
        lower_t += lo * seconds
        upper_t += hi * seconds
        peak_lower, peak_upper = max(peak_lower, lo), max(peak_upper, hi)
        if all(r["rect"] is not None for r in active):
            u = union_area([r["rect"] for r in active])
            union_t += u * seconds
            peak_union = max(peak_union, u)
        else:
            union_t += 0.0
        moving_ms += b - a
        if run_start is None:
            run_start = a
        longest = max(longest, b - run_start)
        if len(active) >= 2:
            if periods and periods[-1]["end_ms"] == a and periods[-1]["active"] == [r["id"] for r in active]:
                periods[-1]["end_ms"] = b
            else:
                periods.append({"start_ms": a, "end_ms": b, "active": [r["id"] for r in active]})
        peak_active = max(peak_active, len(active))
    repeats = int(spec.get("repeats", 1))
    loops = bool(spec.get("loops_forever", False))
    area_time = {"sum_of_segments_viewport_seconds": sum_t,
                 "union_viewport_seconds": union_t if exact else None,
                 "union_basis": "exact rectangle union" if exact else "unknown overlap: give every moving segment a rect for an exact union",
                 "lower_bound_viewport_seconds": union_t if exact else lower_t,
                 "upper_bound_viewport_seconds": union_t if exact else upper_t,
                 "peak_concurrent_area_fraction": peak_union if exact else {"lower": peak_lower, "upper": peak_upper},
                 "moving_ms": moving_ms, "longest_continuous_ms": longest}
    best = union_t if exact else upper_t
    if repeats > 1 and not loops:
        area_time["total_over_repeats_viewport_seconds"] = best * repeats
    if loops:
        area_time["per_minute_if_looping_viewport_seconds"] = best * 60000.0 / total_ms
    if exact and sum_t > union_t * 1.1 + 1e-12:
        findings.append(finding("WARN", "overlap-double-count", "adding segment by segment would overstate the moving area; use the union figure",
                                sum_viewport_seconds=sum_t, union_viewport_seconds=union_t))
    if not exact and live and sum_t > lower_t * 1.1 + 1e-12:
        findings.append(finding("WARN", "overlap-unknown", "segments overlap in time and no rects were given, so the moving area is a range; "
                                "add rects to get the exact union", lower=lower_t, upper=upper_t))
    if spec.get("autoplay", True) and (longest > AUTOPLAY_LIMIT_MS or (loops and moving_ms > 0)):
        findings.append(finding("WARN", "autoplay-over-five-seconds", "motion that starts automatically and lasts more than five seconds (or loops "
                                "forever) needs a pause, stop or hide control (WCAG 2.2 SC 2.2.2) unless it is essential", longest_continuous_ms=longest))
    if peak_active >= 3:
        findings.append(finding("WARN", "simultaneous-motion", f"{peak_active} segments move at once; stage them or quieten all but the one that carries the message",
                                periods=periods[:8]))
    budget = spec.get("budget_viewport_seconds")
    if budget is not None:
        value = float(budget)
        if best > value:
            findings.append(finding("FAIL", "exposure-over-budget", f"area-time {best:.3f} viewport-seconds exceeds the budget {value}",
                                    area_time=best, budget=value))
    if skipped:
        findings.append(finding("WARN", "segments-not-counted", "zero-length or hidden segments are not counted", segments=skipped))
    return {"tool": "motion_exposure_budget", "duration_ms": total_ms, "segments": len(rows),
            "motion_exposure": aggregate, "exposure_per_second": aggregate / max(0.001, total_ms / 1000.0),
            "largest_contributors": contributors[:5], "area_time": area_time,
            "concurrency": {"peak_active": peak_active, "periods": periods},
            "continuous_motion_max_ms": longest, "repeats": repeats, "loops_forever": loops,
            "findings": findings, "status": overall(findings),
            "notes": ["an authored proxy for the movement a design adds; not a comfort, vestibular or medical threshold"]}


def _self_test():
    pan = audit({"duration_ms": 1000, "segments": [{"id": "pan", "start_ms": 0, "end_ms": 1000, "viewport_fraction": 1, "speed_viewports_per_s": 1}]})
    assert pan["motion_exposure"] == 1.0 and pan["area_time"]["sum_of_segments_viewport_seconds"] == 1.0
    # two layers share half their area: sum 0.5 x 2 s x 2, union 0.75 x 2 s
    spec = {"duration_ms": 4000, "segments": [
        {"id": "a", "start_ms": 0, "end_ms": 2000, "rect": [0, 0, 0.5, 1]},
        {"id": "b", "start_ms": 0, "end_ms": 2000, "rect": [0.25, 0, 0.75, 1]}]}
    r = audit(spec)
    assert abs(r["area_time"]["sum_of_segments_viewport_seconds"] - 2.0) < 1e-9, r["area_time"]
    assert abs(r["area_time"]["union_viewport_seconds"] - 1.5) < 1e-9, r["area_time"]
    assert any(f["code"] == "overlap-double-count" for f in r["findings"])
    assert r["concurrency"]["peak_active"] == 2 and r["concurrency"]["periods"][0]["active"] == ["a", "b"]
    # abutting segments are not concurrent and form one continuous run
    abut = audit({"duration_ms": 3000, "segments": [{"id": "a", "start_ms": 0, "end_ms": 1000, "viewport_fraction": 0.2},
                                                    {"id": "b", "start_ms": 1000, "end_ms": 2000, "viewport_fraction": 0.2}]})
    assert abut["concurrency"]["peak_active"] == 1 and abut["continuous_motion_max_ms"] == 2000
    # unknown overlap gives a range
    rng = audit({"duration_ms": 2000, "segments": [{"id": "a", "start_ms": 0, "end_ms": 1000, "viewport_fraction": 0.3},
                                                   {"id": "b", "start_ms": 0, "end_ms": 1000, "viewport_fraction": 0.4}]})
    assert abs(rng["area_time"]["lower_bound_viewport_seconds"] - 0.4) < 1e-9 and abs(rng["area_time"]["upper_bound_viewport_seconds"] - 0.7) < 1e-9
    # six seconds of continuous autoplay motion warns; a budget fails
    long = audit({"duration_ms": 7000, "budget_viewport_seconds": 0.5, "segments": [{"id": "drift", "start_ms": 0, "end_ms": 6000, "viewport_fraction": 0.5}]})
    codes = {f["code"] for f in long["findings"]}
    assert {"autoplay-over-five-seconds", "exposure-over-budget"} <= codes and long["status"] == "FAIL", codes
    return {"status": "PASS", "checks": ["single pan exposure 1.0", "union 1.5 vs sum 2.0", "abutting not concurrent", "unknown overlap range",
                                          "autoplay warning and budget FAIL"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?", help="timeline JSON")
    parser.add_argument("--output", help="write the JSON report here")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not args.input:
            parser.error("give a timeline JSON or --self-test")
        spec = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        require_valid(spec, "motion-exposure.schema.json")
        report = audit(spec)
        emit_json(report, args.output, args.force, sources=[args.input])
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError, KeyError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"motion_exposure_budget: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
