#!/usr/bin/env python3
"""Measure the rhythm of an edit: shot lengths, cutting rate, pace trend, the phrase map of arrivals, accents
and rests, density and contrast, transitions and total running time. Works on shots written in JSON
(assets/animatic-shots.schema.json) or on a real EDL / OTIO / xmeml file with --cut.

Kept from the earlier timing sweep: overlaps, gaps and peak concurrency of shots and of authored motion tracks
(boundary rule: start counts, end does not; zero-length tracks are reported, not counted), missing purposes
and a caller-set concurrency limit. With fps every edge is rounded once from exact time.

Thresholds are the caller's; the ones with defaults only decide what is flagged for review, are echoed in the
report, and say nothing about whether the rhythm is right. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable
input.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
from fractions import Fraction

from _editorial_formats import load_cut
from _narrative_io import (InputError, emit, exit_code, finding, frames_to_tc, load_json, main_guard, parse_rate, snap,
                           status_of, ensure_object)
from _schema_check import require_valid

TOOL = "animatic_timing"


def shots_from_cut(cut: dict, track: str | None) -> tuple[dict, Fraction]:
    rate = parse_rate(cut["fps"])
    tr = next((t for t in cut["tracks"] if (t["name"] == track if track else t["kind"] == "video")), None)
    if tr is None:
        raise InputError("no such video track in the cut")
    trans = {t.get("to"): t for t in tr["items"] if t["kind"] == "transition"}
    shots = []
    for c in sorted((i for i in tr["items"] if i["kind"] == "clip"), key=lambda i: i["rec_in"]):
        s = {"id": c["id"], "start": float(Fraction(c["rec_in"]) / rate), "end": float(Fraction(c["rec_out"]) / rate), "purpose": c.get("name", "")}
        t = trans.get(c["id"])
        if t:
            s["transition_in"] = {"type": (t["type"] or "dissolve").split()[0], "duration": float(Fraction(t["rec_out"] - t["rec_in"]) / rate)}
        shots.append(s)
    return {"fps": cut["fps"], "shots": shots}, rate


def place(shots: list[dict], rate: Fraction | None) -> list[dict]:
    out, cursor = [], 0.0
    for i, s in enumerate(shots):
        sid = str(s.get("id", i))
        if "start" in s and "end" in s:
            a, b = float(s["start"]), float(s["end"])
        elif "frames" in s:
            if rate is None:
                raise InputError(f"shots[{i}]: frames needs fps")
            a = float(s["start"]) if "start" in s else cursor
            b = a + float(Fraction(s["frames"]) / rate)
        elif "duration" in s:
            a = float(s["start"]) if "start" in s else cursor
            b = a + float(s["duration"])
        else:
            raise InputError(f"shots[{i}]: give start and end, a duration, or frames with fps")
        out.append({**s, "id": sid, "_a": a, "_b": b})
        cursor = b
    return out


def sweep(items: list[tuple[str, float, float]]) -> tuple[list[dict], int, list[str]]:
    """Active sets between all edges. An interval is [start, end): the start counts, the end does not."""
    zero = [i for i, a, b in items if b <= a]
    live = [(i, a, b) for i, a, b in items if b > a]
    pts = sorted({a for _, a, _ in live} | {b for _, _, b in live})
    spans, peak = [], 0
    for lo, hi in zip(pts, pts[1:]):
        active = [i for i, a, b in live if a <= lo and hi <= b]
        peak = max(peak, len(active))
        if len(active) >= 2:
            spans.append({"start": round(lo, 6), "end": round(hi, 6), "active": active, "count": len(active)})
    return spans, peak, zero


def analyse(spec: dict) -> dict:
    require_valid(spec, "animatic-shots.schema.json")
    rate = parse_rate(spec["fps"]) if spec.get("fps") is not None else None
    shots = place(spec["shots"], rate)
    findings: list[dict] = []
    rows = []
    for s in shots:
        a, b = s["_a"], s["_b"]
        if b <= a:
            findings.append(finding("FAIL", "nonpositive-duration", f"{s['id']}: ends at {b} s, not after its start {a} s", "Give the shot a positive length."))
        rows.append({"id": s["id"], "start": a, "end": b, "duration": round(b - a, 6), "purpose": s.get("purpose", ""), "group": s.get("group", "")})
    rows.sort(key=lambda r: (r["start"], r["end"], r["id"]))
    if rate is not None:
        edges = [snap(r["start"], rate) for r in rows] + [snap(r["end"], rate) for r in rows]
        minf = int(spec.get("min_shot_frames", 1))
        for r in rows:
            sf, ef = snap(r["start"], rate), snap(r["end"], rate)
            r.update({"start_frame": sf, "end_frame": ef, "frames": ef - sf, "start_tc": frames_to_tc(sf, rate)})
            if r["duration"] > 0 and ef - sf < minf:
                findings.append(finding("WARN", "shot-too-short", f"{r['id']}: {ef - sf} frame(s) at {rate} fps, under the authored minimum {minf}", "Lengthen the shot, or merge it with a neighbour."))
    spans, peak, zero = sweep([(r["id"], r["start"], r["end"]) for r in rows])
    gaps, run_end, prev = [], None, None
    for r in rows:
        if r["duration"] <= 0:
            continue
        if run_end is not None and r["start"] > run_end + 1e-9:
            gaps.append({"after": prev, "before": r["id"], "duration": round(r["start"] - run_end, 6)})
        if run_end is None or r["end"] > run_end:
            run_end, prev = r["end"], r["id"]
    limit = spec.get("max_concurrency")
    if limit is not None and peak > int(limit):
        findings.append(finding("WARN", "concurrency-budget", f"peak concurrency {peak} exceeds the authored limit {limit}", "Stagger or merge the overlapping shots."))
    for r in rows:
        if not r["purpose"]:
            findings.append(finding("WARN", "missing-purpose", f"{r['id']}: no purpose recorded", "Say what the shot is for, or cut it."))
    # motion tracks
    motion_report = None
    if spec.get("motion"):
        mspans, mpeak, mzero = sweep([(m["id"], float(m["start"]), float(m["end"])) for m in spec["motion"]])
        motion_report = {"peak_concurrency": mpeak, "overlap_periods": mspans, "zero_length": mzero}
        if mzero:
            findings.append(finding("WARN", "zero-length-track", f"motion track(s) {mzero} have no duration and are not counted", "Give them a duration or remove them."))
    # shot length statistics (sequential shots only)
    d = [r["duration"] for r in rows if r["duration"] > 0]
    total_run = (max(r["end"] for r in rows) - min(r["start"] for r in rows)) if rows else 0.0
    stats = None
    if d:
        mean = statistics.fmean(d)
        cv = statistics.pstdev(d) / mean if mean and len(d) > 1 else 0.0
        srt = sorted(d)
        def pct(p): return srt[min(len(srt) - 1, int(round(p * (len(srt) - 1))))]
        stats = {"count": len(d), "average_shot_length_s": round(mean, 4), "median_s": round(statistics.median(d), 4), "shortest_s": round(min(d), 4),
                 "longest_s": round(max(d), 4), "cv": round(cv, 4), "p25_s": round(pct(0.25), 4), "p75_s": round(pct(0.75), 4),
                 "running_time_s": round(total_run, 4)}
        uniform = float(spec.get("uniform_cv", 0.2))
        if len(d) >= 5 and cv < uniform:
            findings.append(finding("WARN", "uniform-rhythm", f"shot lengths vary little (coefficient of variation {cv:.2f}, flag below {uniform})",
                                    "Check that the sameness is intended; otherwise vary the phrasing with a held beat, a quick run or a rest."))
        fast = spec.get("fast_median_s")
        if fast is not None and statistics.median(d) < float(fast):
            findings.append(finding("WARN", "fast-throughout", f"median shot {statistics.median(d):.2f} s is under the authored {fast} s", "Confirm the whole piece should run this fast, or give the key beats longer."))
        if len(d) >= 4:
            seq = [r for r in rows if r["duration"] > 0]
            xs = [i / (len(seq) - 1) for i in range(len(seq))]
            ys = [math.log(r["duration"]) for r in seq]
            mx, my = statistics.fmean(xs), statistics.fmean(ys)
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
            thr = float(spec.get("trend_threshold", 0.35))
            trend = "decelerating" if slope > thr else "accelerating" if slope < -thr else "steady"
            stats["pace_trend"] = {"log_length_change_start_to_end": round(slope, 4), "end_shot_vs_start_shot": round(math.exp(slope), 3), "reads_as": trend, "threshold": thr}
            want = spec.get("intended_pace")
            if want and want != trend:
                findings.append(finding("WARN", "pace-trend-differs", f"intended {want}, the shot lengths read as {trend} (ratio {math.exp(slope):.2f}x from start to end)",
                                        "Retime the cuts toward the intended build, or change the intent."))
    # cutting rate
    rate_report = None
    if len(rows) >= 2 and total_run > 0:
        w = float(spec.get("window_s", 10))
        t0 = min(r["start"] for r in rows)
        wins, t = [], t0
        starts = [r["start"] for r in rows]
        while t < t0 + total_run - 1e-9:
            hi = min(t + w, t0 + total_run)
            n = sum(1 for s in starts if t <= s < hi)
            wins.append({"from": round(t, 3), "to": round(hi, 3), "cuts_per_minute": round(n / ((hi - t) / 60.0), 2)})
            t += w / 2
        rate_report = {"window_s": w, "windows": wins, "max_cuts_per_minute": max(x["cuts_per_minute"] for x in wins), "min_cuts_per_minute": min(x["cuts_per_minute"] for x in wins)}
    # transitions
    tcount: dict[str, int] = {}
    prev_d = None
    for i, s in enumerate(shots):
        tr = s.get("transition_in")
        dur_i = s["_b"] - s["_a"]
        if tr:
            ty = (tr.get("type") or "cut").lower()
            tcount[ty] = tcount.get(ty, 0) + 1
            td = float(tr.get("duration", 0))
            if ty != "cut" and prev_d is not None and td > min(prev_d, dur_i):
                findings.append(finding("FAIL", "transition-longer-than-shot", f"{s['id']}: a {td:.2f} s {ty} between shots of {prev_d:.2f} s and {dur_i:.2f} s", "Shorten the transition or lengthen the shots."))
            if ty != "cut" and not tr.get("relation"):
                findings.append(finding("WARN", "transition-without-relation", f"{s['id']}: a {ty} that names no relation it preserves or changes",
                                        "Name the shape, position, colour, action, masking, camera, accumulation, type or medium relation it keeps, or use a cut."))
        prev_d = dur_i
    nonc = {k: v for k, v in tcount.items() if k != "cut"}
    n_tr = sum(nonc.values())
    if n_tr >= 4 and len(nonc) / n_tr > 0.6:
        findings.append(finding("WARN", "transition-variety", f"{n_tr} transitions use {len(nonc)} different types: {sorted(nonc)}",
                                "A different transition for every cut is a menu, not a language. Keep the family the story's relations need."))
    # phrase map
    events = [(float(e["t"]), e.get("channel", "event"), float(e.get("weight", 1))) for e in spec.get("events", [])]
    events += [(r["start"], "cut", 1.0) for r in rows]
    phrase_report = None
    if len(events) >= 2:
        events.sort()
        rest_s = float(spec.get("rest_s", 0.8))
        phrases, cur = [], [events[0]]
        rests = []
        for e in events[1:]:
            if e[0] - cur[-1][0] >= rest_s:
                phrases.append(cur)
                rests.append({"from": round(cur[-1][0], 4), "to": round(e[0], 4), "duration": round(e[0] - cur[-1][0], 4)})
                cur = [e]
            else:
                cur.append(e)
        phrases.append(cur)
        longest = max(((p[-1][0] - p[0][0]), p[0][0]) for p in phrases)
        by_ch: dict[str, int] = {}
        for _, ch, _ in events:
            by_ch[ch] = by_ch.get(ch, 0) + 1
        phrase_report = {"rest_threshold_s": rest_s, "phrases": [{"start": round(p[0][0], 4), "end": round(p[-1][0], 4), "events": len(p)} for p in phrases],
                         "rests": rests, "events_by_channel": by_ch, "longest_run_without_rest_s": round(longest[0], 4), "longest_run_starts_at_s": round(longest[1], 4),
                         "time_in_rests_s": round(sum(r["duration"] for r in rests), 4)}
        mr = spec.get("max_run_s")
        if mr is not None and longest[0] > float(mr):
            findings.append(finding("WARN", "no-rest", f"{longest[0]:.1f} s from {longest[1]:.1f} s without a rest of {rest_s} s", "Open a rest in this stretch: drop an accent, hold a shot, or let the sound breathe."))
        if len(events) >= 6 and not rests:
            findings.append(finding("WARN", "no-rests-at-all", f"{len(events)} events and no gap of {rest_s} s anywhere", "Phrase the sequence: rests are where arrivals register."))
    # density and contrast
    density_report = None
    inten = [(r, next((s for s in shots if s["id"] == r["id"]), {}).get("intensity")) for r in rows]
    inten = [(r, v) for r, v in inten if v is not None]
    if inten:
        hi_thr = float(spec.get("dense_intensity", 0.7))
        run_lim = float(spec.get("dense_run_s", 6))
        runs, cur = [], None
        for r, v in inten:
            if v >= hi_thr:
                cur = [r["start"], r["end"]] if cur is None else [cur[0], r["end"]]
            elif cur:
                runs.append(cur)
                cur = None
        if cur:
            runs.append(cur)
        long_runs = [x for x in runs if x[1] - x[0] > run_lim]
        for x in long_runs:
            findings.append(finding("WARN", "dense-run", f"{x[1] - x[0]:.1f} s at intensity {hi_thr} or above from {x[0]:.1f} s with no lower-density interval",
                                    "Reduce accents and effects here, or insert a quieter interval so the strongest event regains contrast."))
        cw = float(spec.get("contrast_window_s", 3.0))
        mc = float(spec.get("min_contrast", 0.25))
        peaks = []
        for r, v in inten:
            before = [u for q, u in inten if q["end"] <= r["start"] + 1e-9 and q["end"] > r["start"] - cw]
            if before and v >= hi_thr:
                c = v - statistics.fmean(before)
                peaks.append({"id": r["id"], "intensity": v, "contrast_with_preceding": round(c, 3)})
                if c < mc:
                    findings.append(finding("WARN", "peak-lacks-contrast", f"{r['id']}: intensity {v} is only {c:.2f} above the {cw:g} s before it", "Quiet what comes before, or lift the event."))
        density_report = {"dense_threshold": hi_thr, "dense_runs": [{"from": x[0], "to": x[1]} for x in runs], "peaks": peaks}
    # total running time
    tgt = spec.get("target_duration")
    if tgt is not None and rows:
        tol = float(spec.get("tolerance", 0.05))
        if abs(total_run - float(tgt)) > tol * float(tgt):
            findings.append(finding("WARN", "off-target", f"running time {total_run:.2f} s against a target of {tgt} s (tolerance {tol:.0%})", "Retime the beats on the critical path or change the target."))
    return {"tool": TOOL, "status": status_of(findings), "fps": str(rate) if rate else None, "shot_count": len(rows),
            "running_time_s": round(total_run, 4), "shots": rows, "overlap_periods": spans, "peak_concurrency": peak, "gaps": gaps,
            "shot_length": stats, "cutting_rate": rate_report, "transitions": tcount, "phrase_map": phrase_report, "density": density_report,
            "motion_tracks": motion_report, "findings": findings,
            "interpretation_boundary": "Lengths, rates, gaps and overlaps are measured. Whether the rhythm is right is judged by watching the animatic at speed."}


def self_test() -> int:
    ok = {"fps": 24, "target_duration": 11.5, "shots": [{"id": f"s{i}", "duration": d, "purpose": "p"} for i, d in enumerate([3.0, 2.5, 2.0, 1.5, 1.0, 0.8, 0.7])],
          "intended_pace": "accelerating", "uniform_cv": 0.2}
    r = analyse(ok)
    assert r["shot_length"]["pace_trend"]["reads_as"] == "accelerating", r["shot_length"]["pace_trend"]
    assert abs(r["running_time_s"] - 11.5) < 1e-9 and r["status"] == "PASS", r["findings"]
    flat = analyse({"shots": [{"id": f"s{i}", "duration": 2.0, "purpose": "p"} for i in range(6)]})
    assert "uniform-rhythm" in {f["code"] for f in flat["findings"]}
    ov = analyse({"shots": [{"id": "A", "start": 0, "end": 10, "purpose": "p"}, {"id": "B", "start": 2, "end": 3, "purpose": "p"}, {"id": "C", "start": 12, "end": 14, "purpose": "p"}],
                  "motion": [{"id": "m1", "start": 0, "end": 2}, {"id": "m2", "start": 2, "end": 4}, {"id": "m3", "start": 1, "end": 3}, {"id": "m4", "start": 5, "end": 5}]})
    assert ov["peak_concurrency"] == 2 and ov["gaps"] == [{"after": "A", "before": "C", "duration": 2.0}], ov["gaps"]
    assert ov["motion_tracks"]["peak_concurrency"] == 2 and ov["motion_tracks"]["zero_length"] == ["m4"], ov["motion_tracks"]
    assert [p["active"] for p in ov["motion_tracks"]["overlap_periods"]] == [["m1", "m3"], ["m2", "m3"]], ov["motion_tracks"]["overlap_periods"]
    tr = analyse({"shots": [{"id": "a", "duration": 1, "purpose": "p"}, {"id": "b", "duration": 1, "purpose": "p", "transition_in": {"type": "dissolve", "duration": 1.5}}]})
    assert "transition-longer-than-shot" in {f["code"] for f in tr["findings"]} and tr["status"] == "FAIL"
    ph = analyse({"shots": [{"id": "a", "duration": 1, "purpose": "p"}, {"id": "b", "duration": 1, "purpose": "p"}], "events": [{"t": 0.2, "channel": "accent"}, {"t": 4.0, "channel": "information"}], "rest_s": 1.0, "max_run_s": 0.5})
    assert len(ph["phrase_map"]["phrases"]) >= 2 and ph["phrase_map"]["rests"], ph["phrase_map"]
    dn = analyse({"shots": [{"id": f"s{i}", "duration": 2, "purpose": "p", "intensity": v} for i, v in enumerate([0.2, 0.9, 0.9, 0.9, 0.9, 0.3])], "dense_run_s": 5})
    assert "dense-run" in {f["code"] for f in dn["findings"]}
    cut = {"cut_id": "t", "fps": "24", "start_tc": "01:00:00:00", "start_frame": 86400, "drop_frame": False, "tracks": [{"name": "V1", "kind": "video", "items": [
        {"kind": "clip", "id": "a", "rec_in": 0, "rec_out": 48, "name": "a"}, {"kind": "transition", "type": "dissolve", "rec_in": 48, "rec_out": 60, "from": "a", "to": "b"},
        {"kind": "clip", "id": "b", "rec_in": 48, "rec_out": 120, "name": "b"}]}]}
    spec, _ = shots_from_cut(cut, None)
    cr = analyse(spec)
    assert cr["transitions"] == {"dissolve": 1} and cr["shots"][1]["frames"] == 72
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["pace trend", "uniform rhythm", "nested overlap and gap", "motion tracks incl. zero length", "transition longer than shot", "phrase map rests", "dense run", "read from a cut"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="shots JSON (assets/animatic-shots.schema.json)")
    ap.add_argument("--cut", help="read shots from an EDL, .otio, xmeml or cut-list JSON instead")
    ap.add_argument("--fps", help="sequence rate (required for an EDL)")
    ap.add_argument("--start-tc")
    ap.add_argument("--drop", action="store_true")
    ap.add_argument("--track", help="track name for --cut (default: first video track)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    if not a.spec and not a.cut:
        ap.error("give a shots file, --cut, or --self-test")

    def run() -> int:
        if a.cut:
            cut = load_cut(a.cut, a.fps, a.start_tc, a.drop or None)
            spec, _ = shots_from_cut(cut, a.track)
            if a.spec:
                extra = ensure_object(load_json(a.spec))
                extra.pop("shots", None)
                spec.update(extra)
            src = [a.cut]
        else:
            spec = ensure_object(load_json(a.spec))
            if a.fps and "fps" not in spec:
                spec["fps"] = a.fps
            src = [a.spec]
        rep = analyse(spec)
        emit(rep, a.output, a.force, src)
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
