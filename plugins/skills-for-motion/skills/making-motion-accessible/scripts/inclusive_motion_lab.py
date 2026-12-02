#!/usr/bin/env python3
"""Triage authored motion events for the ones that need an alternative, and check reading windows of timed cues.

motion mode reads a list of events (what the design intends to do) and flags the ones that match a pattern which commonly needs
a reduced or paused alternative, with the transforms to try first:
  large-field-travel   area 0.35+ of the viewport and travel 0.25+ viewports      -> crossfade at the destination, short opacity change
  large-field-zoom     scale change 0.5+ over 0.25+ of the viewport                -> cut between scales, opacity with local emphasis
  multi-layer-parallax 3+ parallax layers moving 0.2+ viewports                    -> freeze the background layers, single-plane state change
  high-repeat          12+ repeats a minute                                         -> run once then settle, replay on request
  autoplay-over-5s     starts on its own and lasts over 5 s (SC 2.2.2)              -> pause control, or end within 5 s on the settled state
  flash-rate           more than 3 luminance swings of 0.1+ a second               -> run flash_luminance_audit.py on the rendered frames
  behind-reading       moves behind or beside text that must be read                -> stop it while the text is up
The numbers are screening defaults for triage, not published limits; override any of them under "thresholds" in the input. Flags say
"look here"; measure the rendered result with motion_exposure_audit.py, camera_motion_profile.py and flash_luminance_audit.py.
reading mode reads timed cues {id, start, end, text} (seconds) and reports duration and characters a second against a limit.

Input JSON:
  motion:  {"thresholds": {"area": 0.35}, "events": [{"id": "hero", "area_fraction": 0.8, "travel_viewports": 1, "scale_ratio": 2,
            "parallax_layers": 4, "repeats_per_minute": 0, "duration_ms": 1200, "autoplay": true, "flashes_per_second": 0,
            "behind_text": false}]}
  reading: {"max_cps": 20, "cues": [{"id": "c1", "start": 1.0, "end": 3.5, "text": "..."}]}
Usage:
  inclusive_motion_lab.py --mode motion|reading --input FILE [--output r.json [--force]]
  inclusive_motion_lab.py --self-test
Exit codes: 0 always for a completed triage (flags are WARN), 1 FAIL for a reading cue that cannot be read in its time, 2 invalid input.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import emit_json, finding, finite, load_json, overall  # noqa: E402

DEFAULTS = {"area": 0.35, "travel": 0.25, "zoom": 0.5, "zoom_area": 0.25, "parallax_layers": 3, "parallax_travel": 0.2, "repeats_per_minute": 12.0,
            "autoplay_ms": 5000.0, "flashes_per_second": 3.0}


def classify(events, thresholds=None):
    th = dict(DEFAULTS, **(thresholds or {}))
    rows, findings = [], []
    for i, e in enumerate(events):
        if "id" not in e:
            raise ValueError(f"events[{i}] needs an id")
        area = finite(e.get("area_fraction", 0), "area_fraction", 0, 1)
        travel = finite(e.get("travel_viewports", 0), "travel_viewports", 0)
        zoom = abs(finite(e.get("scale_ratio", 1), "scale_ratio", 0) - 1)
        layers = int(e.get("parallax_layers", 0))
        repeats = finite(e.get("repeats_per_minute", 0), "repeats_per_minute", 0)
        duration = finite(e.get("duration_ms", 0), "duration_ms", 0)
        flags, candidates = [], []

        def flag(name, options):
            flags.append(name)
            candidates.extend(options)
        if area >= th["area"] and travel >= th["travel"]:
            flag("large-field-travel", ["crossfade at the destination", "short opacity transition with a static end state"])
        if zoom >= th["zoom"] and area >= th["zoom_area"]:
            flag("large-field-zoom", ["cut between scales", "opacity plus local emphasis"])
        if layers >= th["parallax_layers"] and travel >= th["parallax_travel"]:
            flag("multi-layer-parallax", ["freeze the background layers", "single-plane state change"])
        if repeats >= th["repeats_per_minute"]:
            flag("high-repeat", ["run once then settle", "replay on request"])
        if e.get("autoplay") and duration > th["autoplay_ms"]:
            flag("autoplay-over-5s", ["pause, stop and hide control", "end within 5 s on the settled state"])
        if finite(e.get("flashes_per_second", 0), "flashes_per_second", 0) > th["flashes_per_second"]:
            flag("flash-rate", ["slow below three a second, shrink the area or replace with one change"])
        if e.get("behind_text"):
            flag("behind-reading", ["stop or hide the motion while the text is up"])
        rows.append({"id": e["id"], "flags": flags, "candidate_transforms": list(dict.fromkeys(candidates))})
        if flags:
            findings.append(finding("WARN", "needs-alternative", f"{e['id']}: {', '.join(flags)}", event=e["id"], flags=flags))
    return {"tool": "inclusive_motion_lab", "mode": "motion", "events": rows, "flagged": [r["id"] for r in rows if r["flags"]], "thresholds": th,
            "findings": findings, "status": overall(findings),
            "notes": ["screening defaults for triage, not published limits; measure the rendered result before and after"]}


def reading_windows(cues, max_cps=20.0):
    rows, findings = [], []
    for i, c in enumerate(cues):
        for key in ("id", "start", "end", "text"):
            if key not in c:
                raise ValueError(f"cues[{i}] needs '{key}'")
        start, end = finite(c["start"], "start", 0), finite(c["end"], "end", 0)
        chars = len(" ".join(str(c["text"]).split()))
        dur = end - start
        cps = chars / dur if dur > 0 else None
        rows.append({"id": c["id"], "duration": round(dur, 3), "characters_per_second": round(cps, 1) if cps is not None else None})
        if dur <= 0:
            findings.append(finding("FAIL", "cue-not-positive", f"{c['id']} ends before it starts", cue=c["id"]))
        elif cps > max_cps:
            findings.append(finding("WARN", "reading-speed", f"{c['id']}: {cps:.1f} characters a second is over {max_cps:g}; it needs about {chars / max_cps:.2f} s", cue=c["id"]))
    return {"tool": "inclusive_motion_lab", "mode": "reading", "max_cps": max_cps, "cues": rows, "findings": findings, "status": overall(findings),
            "notes": ["a length-based estimate; caption_text_timing.py also checks layout, gaps and sync"]}


def _self_test():
    r = classify([{"id": "hero", "area_fraction": 0.8, "travel_viewports": 1, "scale_ratio": 2, "parallax_layers": 4},
                  {"id": "badge", "area_fraction": 0.02, "travel_viewports": 0.05},
                  {"id": "drift", "area_fraction": 0.1, "autoplay": True, "duration_ms": 9000, "behind_text": True, "repeats_per_minute": 30}])
    by = {x["id"]: x["flags"] for x in r["events"]}
    assert by["hero"] == ["large-field-travel", "large-field-zoom", "multi-layer-parallax"], by
    assert by["badge"] == [] and by["drift"] == ["high-repeat", "autoplay-over-5s", "behind-reading"], by
    loose = classify([{"id": "hero", "area_fraction": 0.8, "travel_viewports": 1}], {"area": 0.9})
    assert loose["flagged"] == []
    w = reading_windows([{"id": "a", "start": 0, "end": 1, "text": "x" * 30}, {"id": "b", "start": 0, "end": 3, "text": "short"}])
    assert [f["details"]["cue"] for f in w["findings"]] == ["a"]
    return {"status": "PASS", "checks": ["hero event raises three flags", "small badge unflagged", "autoplay, repeat and behind-text flags",
                                          "threshold override", "reading speed"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["motion", "reading"], default="motion")
    parser.add_argument("--input")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not args.input:
            parser.error("give --input or --self-test")
        data = load_json(args.input)
        if not isinstance(data, dict):
            raise ValueError("the input root must be an object")
        report = classify(data["events"], data.get("thresholds")) if args.mode == "motion" else reading_windows(data["cues"], finite(data.get("max_cps", 20.0), "max_cps", 1))
        emit_json(report, args.output, args.force, sources=[args.input])
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError, KeyError) as exc:
        sys.stderr.write(f"inclusive_motion_lab: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
