#!/usr/bin/env python3
"""Turn a beat sheet into frame timing and check that it works as a story: each beat changes something, its
causal links point backwards in time and say therefore/but rather than 'and then', pivots are not buried and
leave a consequence, the audience has the facts it needs before they are used, and an audience-only clue stays
available long enough to be noticed before the subject recognises it.

Also keeps the timed-interval sweep (overlaps, gaps, peak concurrency, missing purpose) for beats given as
start and end. Times are seconds; with fps every beat edge is rounded once from the exact time, so no rounding
error accumulates across beats. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.
"""
from __future__ import annotations

import argparse
import json
import statistics
from fractions import Fraction

from _narrative_io import (InputError, emit, exit_code, finding, frames_to_tc, load_json, main_guard, number, parse_rate,
                           snap, status_of, tc_to_frames, ensure_object)
from _schema_check import require_valid

TOOL = "beat_sheet"
KINDS = {"opening", "setup", "escalation", "pivot", "consequence", "recovery", "hold", "ending"}


def place_beats(beats: list[dict], fps: Fraction | None) -> list[dict]:
    """Resolve start/end from start+end, start+duration, duration alone (after the previous beat) or frames."""
    out, cursor = [], 0.0
    for i, b in enumerate(beats):
        label = f"beats[{i}] ({b['id']})"
        if "frames" in b:
            if fps is None:
                raise InputError(f"{label}: frames needs fps")
            start = b["start"] if "start" in b else cursor
            end = start + float(Fraction(b["frames"]) / fps)
        elif "start" in b and "end" in b:
            start, end = float(b["start"]), float(b["end"])
        elif "duration" in b:
            start = float(b["start"]) if "start" in b else cursor
            end = start + float(b["duration"])
        else:
            raise InputError(f"{label}: give start and end, a duration, or frames with fps")
        out.append({**b, "_start": start, "_end": end})
        cursor = end
    return out


def analyse(spec: dict) -> dict:
    require_valid(spec, "beat-sheet.schema.json")
    fps = parse_rate(spec["fps"]) if spec.get("fps") is not None else None
    start_tc = spec.get("start_tc")
    base = tc_to_frames(start_tc, fps, False) if (start_tc and fps) else 0
    beats = place_beats(spec["beats"], fps)
    ids = [b["id"] for b in beats]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    findings: list[dict] = []
    if dup:
        raise InputError(f"beat ids repeat: {dup}")
    by_id = {b["id"]: b for b in beats}
    rows = []
    for b in beats:
        s, e = b["_start"], b["_end"]
        if e <= s:
            findings.append(finding("FAIL", "nonpositive-duration", f"{b['id']}: ends at {e} s, not after its start {s} s", "Give the beat a positive duration."))
        row = {"id": b["id"], "kind": b.get("kind", ""), "start": s, "end": e, "duration": round(e - s, 6), "purpose": b.get("purpose", ""), "group": b.get("group", "")}
        if fps is not None:
            sf, ef = snap(s, fps), snap(e, fps)
            row.update({"start_frame": sf, "end_frame": ef, "frames": ef - sf, "start_tc": frames_to_tc(base + sf, fps), "end_tc": frames_to_tc(base + ef, fps),
                        "edge_error_ms": round(max(abs(sf / float(fps) - s), abs(ef / float(fps) - e)) * 1000, 3)})
            if ef - sf < 1 and e > s:
                findings.append(finding("FAIL", "beat-collapses", f"{b['id']}: {e - s:.4f} s is less than a frame at {fps} fps", "Lengthen the beat to at least one frame, or merge it into its neighbour."))
        rows.append(row)
    rows.sort(key=lambda r: (r["start"], r["end"], r["id"]))
    # timed-interval sweep: active sets between all edges, so nested beats are reported correctly
    pts = sorted({r["start"] for r in rows if r["end"] > r["start"]} | {r["end"] for r in rows if r["end"] > r["start"]})
    spans, peak = [], 0
    for a, c in zip(pts, pts[1:]):
        mid = (a + c) / 2
        active = [r["id"] for r in rows if r["start"] <= mid < r["end"]]
        peak = max(peak, len(active))
        if active:
            spans.append({"start": a, "end": c, "active": active, "count": len(active)})
    overlaps = [{"a": s["active"][0], "b": s["active"][1:], "start": s["start"], "end": s["end"]} for s in spans if s["count"] > 1]
    gaps = []
    run_end = None
    for r in rows:
        if r["end"] <= r["start"]:
            continue
        if run_end is not None and r["start"] > run_end + 1e-9:
            gaps.append({"after": prev_id, "before": r["id"], "duration": round(r["start"] - run_end, 6)})
        if run_end is None or r["end"] > run_end:
            run_end, prev_id = r["end"], r["id"]
    limit = spec.get("max_concurrency")
    if limit is not None and peak > int(limit):
        findings.append(finding("WARN", "concurrency-budget", f"peak concurrency {peak} exceeds the authored limit {limit}", "Stagger the beats or merge simultaneous ones."))
    for r in rows:
        if not r["purpose"]:
            findings.append(finding("WARN", "missing-purpose", f"{r['id']}: no purpose recorded", "Say what the beat is for, or cut it."))
    # change
    for b in beats:
        if not b.get("change") and b.get("kind", "") not in ("hold", "recovery", "opening"):
            findings.append(finding("WARN", "no-state-change", f"{b['id']}: names no change of goal, information, power, emotion, location, state or direction",
                                    "A shot is not a beat. Name what changes here, merge the beat into a neighbour, or remove it."))
    # causal links
    graph: dict[str, list[str]] = {}
    for idx, b in enumerate(beats):
        causes = b.get("causes", [])
        graph[b["id"]] = causes
        for c in causes:
            if c not in by_id:
                findings.append(finding("FAIL", "unknown-cause", f"{b['id']}: cause '{c}' is not a beat", "Fix the id or add the beat."))
            elif by_id[c]["_start"] > b["_start"] + 1e-9 and not b.get("flashback"):
                findings.append(finding("FAIL", "effect-before-cause", f"{b['id']} starts at {b['_start']} s, before its cause {c} at {by_id[c]['_start']} s",
                                        "Reorder the beats, or mark the beat as a flashback if the order is deliberate."))
        if b.get("link") == "and then":
            findings.append(finding("WARN", "chronology-only", f"{b['id']}: follows by 'and then', which is chronology, not cause",
                                    "Find the 'therefore' or 'but' that links it, or let the audience see the gap on purpose."))
        if idx > 0 and not causes and b.get("kind") not in ("opening", "setup") and not b.get("flashback"):
            findings.append(finding("WARN", "no-cause", f"{b['id']}: follows from nothing", "Name the beat it answers, or mark it as a new setup."))
    # cycles
    colour: dict[str, int] = {}
    def visit(n: str, path: list[str]) -> None:
        colour[n] = 1
        for c in graph.get(n, []):
            if c in by_id:
                if colour.get(c) == 1:
                    findings.append(finding("FAIL", "causal-cycle", f"causes form a cycle: {' > '.join(path + [n, c])}", "A beat cannot be its own ancestor."))
                elif colour.get(c) is None:
                    visit(c, path + [n])
        colour[n] = 2
    for n in graph:
        if colour.get(n) is None:
            visit(n, [])
    caused = {c for b in beats for c in b.get("causes", [])}
    last_id = max(beats, key=lambda b: b["_start"])["id"]
    for b in beats:
        if b["id"] not in caused and not b.get("consequence") and b["id"] != last_id and b.get("kind") not in ("hold",):
            findings.append(finding("WARN", "dead-end", f"{b['id']}: causes nothing and leaves no consequence", "Let it change something later (pose, environment, sound, status, expectation) or remove it."))
    # pivots
    kinds = [b.get("kind", "") for b in beats]
    durs = [b["_end"] - b["_start"] for b in beats if b["_end"] > b["_start"]]
    med = statistics.median(durs) if durs else 0
    pivot_limit = int(spec.get("pivot_max_concurrent", 2))
    if len(beats) >= 3 and "pivot" not in kinds:
        findings.append(finding("WARN", "no-pivot", "no beat is marked as a pivot", "Mark the moment the sequence changes interpretation or direction, or say there is none."))
    ordered = sorted(beats, key=lambda b: b["_start"])
    for i, b in enumerate(ordered):
        if b.get("kind") != "pivot":
            continue
        if len(b.get("concurrent", [])) > pivot_limit:
            findings.append(finding("WARN", "pivot-buried", f"{b['id']}: {len(b['concurrent'])} simultaneous events ({', '.join(b['concurrent'])}) share the pivot",
                                    "Stage the competing events earlier or later so the pivot has the viewer's attention."))
        nxt = ordered[i + 1] if i + 1 < len(ordered) else None
        if not b.get("consequence") and not (nxt and nxt.get("kind") == "consequence"):
            findings.append(finding("WARN", "pivot-without-consequence", f"{b['id']}: a pivot with no consequence beat or residue", "Show what is different afterwards."))
        if med and (b["_end"] - b["_start"]) < 0.5 * med and not (nxt and nxt["_start"] - b["_end"] > 0):
            findings.append(finding("WARN", "pivot-short", f"{b['id']}: {b['_end'] - b['_start']:.2f} s against a median beat of {med:.2f} s and no hold after it",
                                    "Give the pivot an anticipation or a recognition hold, or confirm that speed is the contrast."))
    # knowledge
    learned: dict[str, dict[str, float]] = {}
    for b in beats:
        for who, facts in (b.get("reveals") or {}).items():
            for f in facts:
                learned.setdefault(f, {}).setdefault(who, b["_end"] if who == "audience" else b["_start"])
    for b in beats:
        for f in b.get("requires", []):
            t = learned.get(f, {}).get("audience")
            if t is None:
                lvl = "WARN" if b.get("mystery") else "FAIL"
                findings.append(finding(lvl, "fact-never-given", f"{b['id']} needs '{f}', which no beat gives the audience",
                                        "Reveal it earlier, or mark the beat as mystery if withholding is the mechanism."))
            elif t > b["_start"] + 1e-9 and not b.get("mystery"):
                findings.append(finding("FAIL", "fact-after-use", f"{b['id']} needs '{f}' at {b['_start']} s, but the audience learns it at {t} s",
                                        "Reveal the prerequisite before the conclusion, or mark the beat as mystery."))
    used = {f for b in beats for f in b.get("requires", [])}
    for b in beats:
        if b.get("clue"):
            for f in (b.get("reveals") or {}).get("audience", []):
                if f not in used:
                    findings.append(finding("WARN", "clue-unpaid", f"{b['id']}: clue '{f}' is never required by a later beat", "Pay it off, or remove the plant."))
    irony = []
    clue_min = spec.get("clue_min_ms")
    for f, who in learned.items():
        if "audience" in who:
            a = who["audience"]
            sub = who.get("subject")
            if sub is None or sub > a:
                gap = None if sub is None else round(sub - a, 6)
                irony.append({"fact": f, "audience_from": a, "subject_from": sub, "audience_ahead_s": gap})
                if gap is not None and clue_min is not None and gap * 1000 < float(clue_min):
                    findings.append(finding("WARN", "clue-too-brief", f"'{f}': the audience is ahead of the subject by {gap * 1000:.0f} ms, under the authored {clue_min} ms",
                                            "Lengthen the interval between the clue and the subject's recognition, or move the clue earlier."))
                if sub is None:
                    findings.append(finding("WARN", "never-recognised", f"'{f}': the subject never learns it", "Say so in the sheet if that is intended, or add the recognition beat."))
    counts = {}
    for k in kinds:
        counts[k or "unspecified"] = counts.get(k or "unspecified", 0) + 1
    unknown = sorted({k for k in kinds if k and k not in KINDS})
    result = {"tool": TOOL, "status": status_of(findings), "fps": str(fps) if fps else None, "beat_count": len(beats),
              "duration": round(max(r["end"] for r in rows) - min(r["start"] for r in rows), 6), "beats": rows,
              "kinds": counts, "spans": spans, "overlaps": overlaps, "gaps": gaps, "peak_concurrency": peak,
              "audience_ahead_of_subject": irony, "findings": findings,
              "interpretation_boundary": "Causal links, state changes and fact order are checked as authored. Whether the story works is judged by watching the animatic."}
    if fps is not None:
        result["duration_frames"] = max(r["end_frame"] for r in rows) - min(r["start_frame"] for r in rows)
    if unknown:
        result["unrecognised_kinds"] = unknown
    return result


def self_test() -> int:
    good = {"fps": 24, "clue_min_ms": 500, "beats": [
        {"id": "b1", "duration": 1.5, "kind": "opening", "purpose": "show the lamp", "reveals": {"audience": ["lamp flickers"]}, "clue": True},
        {"id": "b2", "duration": 1.0, "kind": "escalation", "purpose": "hero reaches", "change": {"what": "goal", "to": "reach the switch"}, "causes": ["b1"], "link": "therefore"},
        {"id": "b3", "duration": 1.0, "kind": "pivot", "purpose": "lamp dies", "change": {"what": "state", "from": "lit", "to": "dark"}, "causes": ["b2"], "link": "but",
         "requires": ["lamp flickers"], "concurrent": ["camera"], "consequence": "room goes dark", "reveals": {"subject": ["lamp flickers"]}},
        {"id": "b4", "duration": 2.0, "kind": "consequence", "purpose": "hero in the dark", "change": {"what": "emotion", "to": "afraid"}, "causes": ["b3"], "link": "therefore"}]}
    rep = analyse(good)
    assert rep["status"] == "PASS", rep["findings"]
    assert rep["beats"][0]["frames"] == 36 and rep["beats"][3]["end_frame"] == 132, rep["beats"]
    assert rep["audience_ahead_of_subject"][0]["audience_ahead_s"] == 1.0, rep["audience_ahead_of_subject"]
    bad = json.loads(json.dumps(good))
    bad["beats"][2]["causes"] = ["b9"]
    bad["beats"][1]["start"] = 5.0
    bad["beats"][3]["link"] = "and then"
    bad["beats"][3]["requires"] = ["the key"]
    codes = {f["code"] for f in analyse(bad)["findings"]}
    assert {"unknown-cause", "chronology-only", "fact-never-given"} <= codes, codes
    cyc = {"beats": [{"id": "x", "start": 0, "end": 1, "causes": ["y"], "purpose": "p", "change": {"what": "goal"}}, {"id": "y", "start": 1, "end": 2, "causes": ["x"], "purpose": "p", "change": {"what": "goal"}}]}
    assert "causal-cycle" in {f["code"] for f in analyse(cyc)["findings"]}
    nested = {"beats": [{"id": "A", "start": 0, "end": 10, "purpose": "p", "change": {"what": "state"}}, {"id": "B", "start": 2, "end": 3, "purpose": "p", "change": {"what": "state"}},
                        {"id": "C", "start": 12, "end": 14, "purpose": "p", "change": {"what": "state"}}]}
    n = analyse(nested)
    assert n["peak_concurrency"] == 2 and n["gaps"] == [{"after": "A", "before": "C", "duration": 2.0}], n["gaps"]
    short = analyse({"fps": 24, "beats": [{"id": "z", "start": 0, "end": 0.01, "purpose": "p", "change": {"what": "state"}}]})
    assert "beat-collapses" in {f["code"] for f in short["findings"]}
    legacy = analyse({"beats": [{"id": "a", "start": 0, "end": 0.4}, {"id": "b", "start": 0.3, "end": 0.8}, {"id": "c", "start": 1.0, "end": 1.4}], "max_concurrency": 1})
    assert "concurrency-budget" in {f["code"] for f in legacy["findings"]} and legacy["gaps"][0]["duration"] == 0.2
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["frame timing", "causal order and cycle", "fact order and mystery", "audience-ahead interval", "nested sweep", "collapsed beat", "earlier interval contract"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="beat sheet JSON (assets/beat-sheet.schema.json)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    if not a.spec:
        ap.error("spec is required unless --self-test is used")

    def run() -> int:
        rep = analyse(ensure_object(load_json(a.spec)))
        emit(rep, a.output, a.force, [a.spec])
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
