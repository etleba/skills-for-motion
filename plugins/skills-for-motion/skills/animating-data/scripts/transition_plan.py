#!/usr/bin/env python3
"""Plan a staged chart transition from real before and after datasets.

Reads a chart-transition spec (assets/chart-transition.schema.json): the chart (bar, point or
line; key; x and y scales; optional interval with its kind and level) and the before and after
rows. It then:

  1. joins marks by their typed key and classifies every change: exits, entrances, value updates,
     values that become or stop being missing, reorders, category-set changes, merges, splits,
     renames, and how each axis domain changes (none, grow, shrink, or both ends);
  2. flags definitional breaks: units (FAIL), definition, denominator and interval kind or level
     (WARN, with what to annotate), and intervals drawn without a declared meaning (FAIL);
  3. orders the stages so axes rescale in their own stage, before values when the domain grows
     and after them when it shrinks (both when one end grows and the other shrinks), exits come
     first and entrances last, and a reorder follows the values that justify it;
  4. schedules them with transition_schedule's rules (each stage starts after its dependency
     ends and holds), with an optional per-item stagger in layout order and a capped spread;
  5. samples the whole transition and FAILs any frame where a visible value lies outside its
     axis, an interval excludes its estimate, a value moves outside a value stage or a domain
     moves outside a rescale stage.

If the spec carries an authored "schedule" (stage ids with start and end), steps 3 and 4 are
replaced by checking that schedule, so a hand-timed transition is held to the same rules.

Usage:
  transition_plan.py SPEC.json [--output PLAN.json] [--force] [--fps 60]
  transition_plan.py --self-test
The plan's "schedule" list is what chart_transition_render.py and data_motion_builder.py chart use.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _chart_model as cm  # noqa: E402
from _data_io import emit_json, finding, load_json, overall, run_cli  # noqa: E402
from _schema_check import require_valid  # noqa: E402
from transition_schedule import build_schedule, check_schedule  # noqa: E402


def make_plan(spec, fps=60.0):
    model = cm.load(spec)
    findings = list(model.findings)
    if spec.get("schedule"):
        authored = []
        for s in spec["schedule"]:
            item = {k: s[k] for k in ("id", "start", "end") if k in s}
            item.update({k: s[k] for k in ("depends_on", "lag", "hold_after", "items", "operation", "keys") if k in s})
            item.setdefault("duration", s["end"] - s["start"])
            authored.append(item)
        sched = check_schedule({"stages": authored})
        known = set(cm.STAGE_ORDER)
        for s in authored:
            if str(s["id"]) not in known:
                findings.append(finding("WARN", "unknown-stage-id",
                                        f"stage {s['id']!r} is not a stage the renderer animates; known ids: "
                                        f"{', '.join(cm.STAGE_ORDER)}"))
        needed = [s["id"] for s in cm.plan(model)]
        missing = [sid for sid in needed if sid not in {str(s["id"]) for s in authored}]
        if missing:
            findings.append(finding("FAIL", "stage-missing",
                                    f"the data need these stages but the authored schedule has none: {missing}"))
        mode = "checked authored schedule"
    else:
        stages = cm.plan(model, spec.get("timing"), spec.get("holds"), spec.get("stagger"))
        sched = build_schedule({"stages": stages, "max_concurrency": spec.get("max_concurrency")})
        mode = "planned"
    findings += [f for f in sched["findings"] if f["status"] != "PASS" or f["code"] == "fitted"]
    schedule = sched["stages"]
    for s in schedule:
        src = next((x for x in (spec.get("schedule") or []) if str(x["id"]) == s["id"]), None)
        if src and "keys" in src:
            s["keys"] = src["keys"]
    if not spec.get("schedule"):
        planned = {s["id"]: s for s in cm.plan(model, spec.get("timing"), spec.get("holds"), spec.get("stagger"))}
        for s in schedule:
            s["keys"] = planned[s["id"]]["keys"]
    cm.prepare_layouts(model)
    total = max([s["end"] + s.get("hold_after", 0.0) for s in schedule] + [0.0])
    n = max(2, int(total * fps) + 2)
    states = [cm.frame_state(model, schedule, total * i / (n - 1)) for i in range(n)]
    findings += cm.check_frames(model, schedule, states)
    end = states[-1]
    final = {mk["key"]: (None if mk["opacity"] < 1e-6 else mk["value"]) for mk in end["marks"]}
    for key, row in model.after.items():
        shown = final.get(key)
        expected = row["value"]
        if expected is None:
            if shown is not None:
                findings.append(finding("FAIL", "final-shows-missing-as-value",
                                        f"{key} is missing in the after data but the last frame shows {shown}"))
        elif shown is None or abs(shown - expected) > 1e-9 * max(1.0, abs(expected)):
            findings.append(finding("FAIL", "final-value-mismatch",
                                    f"{key}: the last frame shows {shown}, the after data say {expected}"))
    return model, {"tool": "transition_plan", "mode": mode, "status": overall(findings),
                   "chart": model.chart["type"], "changes": model.changes, "schedule": schedule,
                   "total": round(total, 6), "critical_path": sched.get("critical_path"),
                   "peak_concurrency": sched.get("peak_concurrency"), "frames_checked": n,
                   "findings": findings}


def _self_test():
    bar = {"chart": {"type": "bar", "key": "id", "y": {"field": "v"}, "format": {"integer": True}},
           "before": {"rows": [{"id": "a", "v": 10}, {"id": "b", "v": 20}, {"id": "c", "v": 30}], "label": "2023"},
           "after": {"rows": [{"id": "a", "v": 55}, {"id": "b", "v": None, "missing": "suppressed"},
                              {"id": "d", "v": 15}], "label": "2024"}}
    _, r = make_plan(bar)
    ops = [s["id"] for s in r["schedule"]]
    assert ops == ["exit", "rescale", "relayout", "values", "enter"], ops
    assert r["changes"]["y_domain_change"] == "grow" and r["status"] in ("PASS", "WARN"), r["findings"]
    times = {s["id"]: s for s in r["schedule"]}
    assert times["values"]["start"] >= times["rescale"]["end"] + times["rescale"]["hold_after"] - 1e-9
    # shrinking domain: values first, then rescale
    shrink = {**bar, "after": {"rows": [{"id": "a", "v": 4}, {"id": "b", "v": 6}, {"id": "c", "v": 8}]}}
    _, r2 = make_plan(shrink)
    assert [s["id"] for s in r2["schedule"]] == ["values", "rescale"], r2["schedule"]
    # one end grows, the other shrinks: widen, change, tighten
    both = {"chart": {"type": "point", "key": "id", "x": {"field": "x"}, "y": {"field": "y", "zero": False}},
            "before": {"rows": [{"id": "p", "x": 1, "y": 50}, {"id": "q", "x": 2, "y": 60}]},
            "after": {"rows": [{"id": "p", "x": 1, "y": 70}, {"id": "q", "x": 2, "y": 90}]}}
    _, r3 = make_plan(both)
    assert [s["id"] for s in r3["schedule"]] == ["rescale-out", "values", "rescale-in"], r3["schedule"]
    assert r3["status"] in ("PASS", "WARN")
    # an authored schedule that moves values before the axis has room is caught
    bad = {**bar, "schedule": [{"id": "exit", "start": 0, "end": 0.4}, {"id": "values", "start": 0.4, "end": 1.2},
                               {"id": "rescale", "start": 1.2, "end": 1.8}, {"id": "relayout", "start": 1.8, "end": 2.4},
                               {"id": "enter", "start": 2.4, "end": 2.8}]}
    _, r4 = make_plan(bad)
    assert r4["status"] == "FAIL" and any(f["code"] == "clipped" for f in r4["findings"])
    # units change is a break, interval without meaning is refused, intervals contain their estimates
    units = {**shrink, "after": {**shrink["after"], "units": "kg"}, "before": {**shrink["before"], "units": "lb"}}
    assert make_plan(units)[1]["status"] == "FAIL"
    band = {"chart": {"type": "line", "series": "s", "x": {"field": "t"}, "y": {"field": "e", "zero": False},
                      "interval": {"lower": "lo", "upper": "hi"}},
            "before": {"rows": [{"s": "m", "t": i, "e": 10 + i, "lo": 8 + i, "hi": 12 + i} for i in range(5)]},
            "after": {"rows": [{"s": "m", "t": i, "e": 11 + i, "lo": 10 + i, "hi": 12 + i} for i in range(5)]}}
    assert any(f["code"] == "interval-kind-undeclared" for f in make_plan(band)[1]["findings"])
    band["chart"]["interval"].update(kind="confidence", level=0.9)
    band["after"]["interval_level"] = 0.95
    _, r5 = make_plan(band)
    assert "uncertainty" in [s["id"] for s in r5["schedule"]] and not [f for f in r5["findings"] if f["status"] == "FAIL"]
    # key typing and duplicates are input errors
    for broken in ({**bar, "after": {"rows": [{"id": 1, "v": 1}, {"id": "1", "v": 2}]}},
                   {**bar, "after": {"rows": [{"id": "a", "v": 1}, {"id": "a", "v": 2}]}}):
        try:
            make_plan(broken)
            raise AssertionError("accepted a key conflict")
        except ValueError:
            pass
    # merges gather parts (sum) before the layout changes
    merge = {"chart": {"type": "bar", "key": "id", "y": {"field": "v"}, "aggregation": "sum"},
             "before": {"rows": [{"id": "n", "v": 4}, {"id": "s", "v": 6}, {"id": "w", "v": 5}]},
             "after": {"rows": [{"id": "ns", "v": 11}, {"id": "w", "v": 5}]},
             "mapping": [{"kind": "merge", "sources": ["n", "s"], "target": "ns"}]}
    m6, r6 = make_plan(merge)
    assert [s["id"] for s in r6["schedule"]] == ["merge", "rescale", "relayout", "values"], r6["schedule"]
    assert m6.derived_before["ns"] == 10  # the whole starts as the sum of its parts, then moves to its new value
    assert r6["status"] in ("PASS", "WARN"), r6["findings"]
    return {"tool": "transition_plan", "status": "PASS",
            "checked": ["grow order", "shrink order", "both-ends order", "authored clipping caught", "units break",
                        "interval meaning", "interval definition stage", "key typing", "duplicates", "merge"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", nargs="?", help="chart-transition JSON")
    parser.add_argument("--input", dest="input_flag", help="the same, as a flag")
    parser.add_argument("--output", help="also write the plan JSON here")
    parser.add_argument("--force", action="store_true", help="replace an existing --output")
    parser.add_argument("--fps", type=float, default=60.0, help="sampling rate for the frame checks (default 60)")
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    source = args.spec or args.input_flag
    if not source:
        parser.error("give a spec or --self-test")
    spec = load_json(source)
    require_valid(spec, "chart-transition.schema.json")
    _, report = make_plan(spec, args.fps)
    emit_json(report, args.output, args.force, sources=[source])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    run_cli(main)
