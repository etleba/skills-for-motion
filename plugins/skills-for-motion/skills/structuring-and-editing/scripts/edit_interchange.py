#!/usr/bin/env python3
"""Read a real edit (CMX 3600 EDL, OpenTimelineIO .otio, Final Cut Pro 7 xmeml) into one frame-exact cut list,
convert it, and convert timecode exactly.

Commands
  inspect   summarise a cut: timebase, start timecode, tracks, clips, transitions, retimes, handles, notes
  convert   write the normalised cut list as JSON, a CSV table or a CMX 3600 EDL
  timecode  convert frames, timecode and seconds at an exact rational rate, with drop-frame

An EDL carries no frame rate, so --fps is required for one; the tool never guesses a timebase. AAF and
fcpxml are detected and refused with the export route. Output files are never written over an existing file
without --force, and never over the input.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from fractions import Fraction
from pathlib import Path

from _editorial_formats import detect_format, load_cut, load_otio_json, parse_edl, parse_otio, parse_xmeml, write_edl
from _narrative_io import (InputError, drop_count, emit, exit_code, finding, frames_to_tc, guard_output, main_guard,
                           parse_rate, rate_text, status_of, tc_to_frames, write_text_atomic)


def drop_ok(rate) -> bool:
    return drop_count(rate) > 0
from _schema_check import require_valid

TOOL = "edit_interchange"


def summarise(cut: dict) -> dict:
    rate = parse_rate(cut["fps"])
    drop = bool(cut.get("drop_frame"))
    findings = []
    tracks = []
    for tr in cut["tracks"]:
        clips = [i for i in tr["items"] if i["kind"] == "clip"]
        trans = [i for i in tr["items"] if i["kind"] == "transition"]
        retimed = [c["id"] for c in clips if abs(c.get("speed", 1.0) - 1.0) > 1e-6]
        head_tail = []
        for c in clips:
            if c.get("available_in") is not None and c.get("available_out") is not None:
                head_tail.append({"id": c["id"], "head_handle": c["src_in"] - c["available_in"], "tail_handle": c["available_out"] - c["src_out"]})
        tracks.append({"name": tr["name"], "kind": tr["kind"], "clips": len(clips), "transitions": len(trans),
                       "first_rec_tc": frames_to_tc(cut["start_frame"] + min((c["rec_in"] for c in clips), default=0), rate, drop) if clips else None,
                       "last_rec_tc": frames_to_tc(cut["start_frame"] + max((c["rec_out"] for c in clips), default=0), rate, drop) if clips else None,
                       "retimed": retimed, "handles": head_tail})
    for n in cut.get("notes", []):
        findings.append(finding("WARN", "reader-note", n, "Check this against the editor's own view of the timeline."))
    dup = sorted({i["id"] for tr in cut["tracks"] for i in tr["items"] if i["kind"] == "clip" and i.get("id_source") == "generated"})
    if dup:
        findings.append(finding("WARN", "repeated-clip-names", f"{len(dup)} clip name(s) repeat, so identities were suffixed (#2, #3): {dup[:6]}",
                                "Give every shot a unique name or a shot_id in metadata before relying on identity across versions."))
    return {"tool": TOOL, "command": "inspect", "status": status_of(findings), "cut_id": cut["cut_id"], "title": cut.get("title", ""),
            "source_format": cut["source_format"], "fps": cut["fps"], "fps_decimal": round(float(rate), 6), "drop_frame": drop,
            "start_tc": cut["start_tc"], "start_frame": cut["start_frame"],
            "duration_frames": cut["duration"], "duration_tc": frames_to_tc(cut["duration"], rate, drop),
            "duration_seconds": round(float(Fraction(cut["duration"]) / rate), 6),
            "tracks": tracks, "markers": len(cut.get("markers", [])), "findings": findings}


def to_csv(cut: dict) -> str:
    rate = parse_rate(cut["fps"])
    drop = bool(cut.get("drop_frame"))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["track", "kind", "id", "name", "media", "rec_in_frames", "rec_out_frames", "duration_frames", "rec_in_tc", "rec_out_tc",
                "src_in_frames", "src_out_frames", "src_fps", "speed"])
    for tr in cut["tracks"]:
        for it in tr["items"]:
            if it["kind"] == "clip":
                w.writerow([tr["name"], "clip", it["id"], it["name"], it["media"], it["rec_in"], it["rec_out"], it["rec_out"] - it["rec_in"],
                            frames_to_tc(cut["start_frame"] + it["rec_in"], rate, drop), frames_to_tc(cut["start_frame"] + it["rec_out"], rate, drop),
                            it["src_in"], it["src_out"], it["src_fps"], it["speed"]])
            elif it["kind"] == "transition":
                w.writerow([tr["name"], "transition:" + it["type"], f"{it.get('from')}>{it.get('to')}", "", "", it["rec_in"], it["rec_out"],
                            it["rec_out"] - it["rec_in"], frames_to_tc(cut["start_frame"] + it["rec_in"], rate, drop),
                            frames_to_tc(cut["start_frame"] + it["rec_out"], rate, drop), "", "", "", ""])
    return buf.getvalue()


def timecode_report(args) -> dict:
    rate = parse_rate(args.fps)
    drop = bool(args.drop)
    out: dict = {"tool": TOOL, "command": "timecode", "fps": rate_text(rate), "fps_decimal": round(float(rate), 6), "drop_frame": drop}
    findings = []
    if args.frames is not None:
        frames = args.frames
    elif args.tc is not None:
        frames = tc_to_frames(args.tc, rate, drop)
    elif args.seconds is not None:
        exact = Fraction(args.seconds).limit_denominator(1_000_000) * rate
        frames = int(exact + Fraction(1, 2))
        if exact.denominator != 1:
            findings.append(finding("WARN", "not-a-whole-frame", f"{args.seconds} s is {float(exact):.4f} frames at {rate_text(rate)} fps; rounded to {frames}",
                                    "Choose the cut on a frame boundary instead of rounding repeatedly across conversions."))
    else:
        raise InputError("give one of --frames, --tc or --seconds")
    out["frames"] = frames
    out["timecode"] = frames_to_tc(frames, rate, drop)
    if drop and drop_ok(rate):
        out["timecode_non_drop"] = frames_to_tc(frames, rate, False)
    seconds = Fraction(frames) / rate
    out["seconds_exact"] = f"{seconds.numerator}/{seconds.denominator}"
    out["seconds"] = round(float(seconds), 9)
    if args.to_fps:
        to = parse_rate(args.to_fps)
        exact = seconds * to
        out["to_fps"] = rate_text(to)
        out["to_frames_exact"] = f"{exact.numerator}/{exact.denominator}"
        out["to_frames"] = int(exact + Fraction(1, 2))
        out["to_frames_is_whole"] = exact.denominator == 1
        if exact.denominator != 1:
            findings.append(finding("WARN", "rate-change-not-whole", f"{frames} frames at {rate_text(rate)} fps is {float(exact):.4f} frames at {rate_text(to)} fps",
                                    "Decide the rounding rule once, at the boundary, and apply it to the whole sequence rather than clip by clip."))
    if drop and rate.denominator == 1:
        findings.append(finding("WARN", "drop-frame-ignored", "drop-frame was requested for an integer rate; non-drop used", "Use 29.97 (30000/1001) for drop-frame timecode."))
    out["findings"] = findings
    out["status"] = status_of(findings)
    return out


def self_test() -> int:
    from fractions import Fraction as F
    # drop-frame facts that anyone can check by hand (SMPTE 12M)
    r = F(30000, 1001)
    assert frames_to_tc(1800, r, True) == "00:01:00;02", frames_to_tc(1800, r, True)
    assert frames_to_tc(17982, r, True) == "00:10:00;00"
    assert frames_to_tc(107892, r, True) == "01:00:00;00"
    assert tc_to_frames("01:00:00;00", r, True) == 107892
    try:
        tc_to_frames("00:01:00;00", r, True)
        raise AssertionError("00:01:00;00 does not exist in drop-frame")
    except InputError:
        pass
    assert tc_to_frames("00:00:00:23", F(24)) == 23
    edl = """TITLE: SELFTEST_V1
FCM: NON-DROP FRAME
001  REELA    V     C        01:00:10:00 01:00:12:00 01:00:00:00 01:00:02:00
* FROM CLIP NAME: sh010_hero
002  REELA    V     C        01:00:12:00 01:00:12:00 01:00:02:00 01:00:02:00
002  REELB    V     D    012 02:00:00:00 02:00:03:00 01:00:02:00 01:00:05:00
* FROM CLIP NAME: sh010_hero
* TO CLIP NAME: sh020_street
003  REELA    V     C        01:00:20:00 01:00:21:00 01:00:05:00 01:00:07:00
M2   REELA    012.0        01:00:20:00
* FROM CLIP NAME: sh030_slow
* LOC: 01:00:06:00 RED  hit the lamp
"""
    cut = parse_edl(edl, 24)
    vt = cut["tracks"][0]["items"]
    clips = [i for i in vt if i["kind"] == "clip"]
    assert [c["id"] for c in clips] == ["sh010_hero", "sh020_street", "sh030_slow"], [c["id"] for c in clips]
    assert (clips[0]["rec_in"], clips[0]["rec_out"], clips[0]["src_in"]) == (0, 48, 86640)
    assert (clips[1]["rec_in"], clips[1]["rec_out"], clips[1]["src_in"], clips[1]["src_out"]) == (48, 120, 172800, 172872)
    assert abs(clips[2]["speed"] - 0.5) < 1e-9 and clips[2]["speed_declared"] == 0.5
    tr = [i for i in vt if i["kind"] == "transition"][0]
    assert (tr["rec_in"], tr["rec_out"], tr["from"], tr["to"]) == (48, 60, "sh010_hero", "sh020_street")
    assert cut["start_tc"] == "01:00:00:00" and cut["duration"] == 168
    assert cut["markers"][0]["rec"] == 144, cut["markers"]
    again = parse_edl(write_edl(cut), 24)
    a = [(c["id"], c["rec_in"], c["rec_out"], c["src_in"], c["src_out"]) for c in again["tracks"][0]["items"] if c["kind"] == "clip"]
    b = [(c["id"], c["rec_in"], c["rec_out"], c["src_in"], c["src_out"]) for c in vt if c["kind"] == "clip"]
    assert a == b, (a, b)
    require_valid(cut, "cut-list.schema.json")
    otio = {"OTIO_SCHEMA": "Timeline.1", "name": "SELFTEST_V1", "global_start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 86400.0},
            "tracks": {"OTIO_SCHEMA": "Stack.1", "children": [{"OTIO_SCHEMA": "Track.1", "kind": "Video", "name": "V1", "children": [
                {"OTIO_SCHEMA": "Clip.1", "name": "sh010_hero", "metadata": {"shot_id": "S010"},
                 "source_range": {"OTIO_SCHEMA": "TimeRange.1", "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 86640.0}, "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 48.0}},
                 "media_reference": {"OTIO_SCHEMA": "ExternalReference.1", "target_url": "A.mov", "available_range": {"OTIO_SCHEMA": "TimeRange.1", "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 86400.0}, "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 1000.0}}}},
                {"OTIO_SCHEMA": "Transition.1", "name": "x", "transition_type": "SMPTE_Dissolve",
                 "in_offset": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 6.0}, "out_offset": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 6.0}},
                {"OTIO_SCHEMA": "Clip.1", "name": "sh030_slow", "effects": [{"OTIO_SCHEMA": "LinearTimeWarp.1", "time_scalar": 0.5}],
                 "source_range": {"OTIO_SCHEMA": "TimeRange.1", "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 87120.0}, "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 48.0}}}]}]}}
    oc = parse_otio(otio)
    oi = oc["tracks"][0]["items"]
    assert oi[0]["id"] == "S010" and oi[0]["available_in"] == 86400
    assert [i["kind"] for i in oi] == ["clip", "transition", "clip"], [i["kind"] for i in oi]
    assert (oi[1]["rec_in"], oi[1]["rec_out"]) == (42, 54)
    # OTIO: time_scalar changes the media speed, not the item's duration (Item::duration() is the trimmed range)
    assert (oi[2]["rec_in"], oi[2]["rec_out"], oi[2]["src_in"], oi[2]["src_out"], oi[2]["speed"]) == (48, 96, 87120, 87144, 0.5), oi[2]
    rt = lambda v: {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": v}
    tr24 = lambda st, d: {"OTIO_SCHEMA": "TimeRange.1", "start_time": rt(st), "duration": rt(d)}
    legacy = load_otio_json("""{"OTIO_SCHEMA": "Timeline.1", "name": "legacy", "metadata": {"a": Inf, "b": -Inf, "c": NaN, "d": "Inf, NaN"},
      "tracks": {"OTIO_SCHEMA": "Stack.1", "children": [{"OTIO_SCHEMA": "Sequence.1", "kind": "Video", "children": []}]}}""")
    assert legacy["metadata"]["a"] == float("inf") and legacy["metadata"]["b"] == float("-inf") and legacy["metadata"]["d"] == "Inf, NaN"
    legacy["tracks"]["children"][0]["children"] = [
        {"OTIO_SCHEMA": "Clip.1", "name": "trimmed", "source_range": tr24(10, 12)},
        {"OTIO_SCHEMA": "Filler.1", "source_range": tr24(0, 6)},
        {"OTIO_SCHEMA": "Clip.1", "name": "untrimmed", "media_reference": {"OTIO_SCHEMA": "ExternalReference.1", "target_url": "B.mov", "available_range": tr24(100, 8)}},
        {"OTIO_SCHEMA": "Clip.1", "name": "held", "effects": [{"OTIO_SCHEMA": "FreezeFrame.1", "time_scalar": 0}], "source_range": tr24(40, 5)}]
    lc = parse_otio(legacy)
    li = lc["tracks"][0]["items"]
    assert [i["kind"] for i in li] == ["clip", "gap", "clip", "clip"], li
    assert (li[2]["rec_in"], li[2]["rec_out"], li[2]["src_in"], li[2]["src_out"]) == (18, 26, 100, 108), li[2]
    assert (li[3]["rec_in"], li[3]["rec_out"], li[3]["src_in"], li[3]["src_out"], li[3]["speed"]) == (26, 31, 40, 41, 0.0), li[3]
    assert lc["duration"] == 31, lc["duration"]
    xml = """<?xml version="1.0"?><xmeml version="4"><sequence><name>SELFTEST_V1</name><rate><timebase>24</timebase><ntsc>FALSE</ntsc></rate>
<timecode><rate><timebase>24</timebase><ntsc>FALSE</ntsc></rate><string>01:00:00:00</string><displayformat>NDF</displayformat></timecode>
<media><video><track>
<clipitem id="c1"><name>sh010_hero</name><rate><timebase>24</timebase></rate><start>0</start><end>48</end><in>240</in><out>288</out><file id="f1"><name>A.mov</name><pathurl>file:///A.mov</pathurl><duration>1000</duration></file></clipitem>
<clipitem id="c2"><name>sh030_slow</name><rate><timebase>24</timebase></rate><start>48</start><end>96</end><in>720</in><out>744</out><file id="f2"><name>A.mov</name><duration>1000</duration></file>
<filter><effect><name>Time Remap</name><effectid>timeremap</effectid><parameter><parameterid>speed</parameterid><value>50</value></parameter></effect></filter></clipitem>
</track></video></media></sequence></xmeml>"""
    xc = parse_xmeml(xml)
    xi = xc["tracks"][0]["items"]
    assert xc["start_frame"] == 86400 and xi[1]["rec_in"] == 48 and abs(xi[1]["speed"] - 0.5) < 1e-9 and xi[0]["available_out"] == 1000
    assert detect_format.__name__ == "detect_format"
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["drop-frame facts", "EDL dissolve and M2", "EDL round trip", "OTIO transition and time warp", "OTIO legacy names, non-finite JSON, available-range fallback, freeze frame",
                                                                  "xmeml retime", "cut-list schema"]}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures (EDL, OTIO, xmeml, drop-frame facts)")
    sub = ap.add_subparsers(dest="cmd")
    p = sub.add_parser("inspect", help="summarise a cut")
    p.add_argument("input")
    for q in (p,):
        q.add_argument("--fps", help="sequence rate (required for an EDL), for example 24, 25, 29.97 or 24000/1001")
        q.add_argument("--start-tc", help="start timecode of the sequence (EDL: defaults to the earliest record-in)")
        q.add_argument("--drop", action="store_true", help="drop-frame timecode (EDL: the FCM line overrides)")
    p.add_argument("--output", help="also write the JSON report here")
    p.add_argument("--force", action="store_true", help="replace --output if it exists")
    p = sub.add_parser("convert", help="write the cut as normalised JSON, CSV or CMX 3600 EDL")
    p.add_argument("input")
    p.add_argument("--to", choices=["json", "csv", "edl"], required=True)
    p.add_argument("--fps")
    p.add_argument("--start-tc")
    p.add_argument("--drop", action="store_true")
    p.add_argument("--track", help="EDL output: track name to write (default: first video track)")
    p.add_argument("--output", required=True, help="file to write")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("timecode", help="convert frames, timecode and seconds exactly")
    p.add_argument("--fps", required=True)
    p.add_argument("--drop", action="store_true")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--frames", type=int)
    g.add_argument("--tc")
    g.add_argument("--seconds", type=float)
    p.add_argument("--to-fps", help="also express the same instant at another rate and say whether it lands on a whole frame")
    return ap


def main() -> int:
    ap = build_parser()
    args = ap.parse_args()
    if args.self_test:
        return main_guard(self_test)
    if not args.cmd:
        ap.error("choose a command or --self-test")

    def run() -> int:
        if args.cmd == "timecode":
            rep = timecode_report(args)
            emit(rep)
            return exit_code(rep)
        cut = load_cut(args.input, args.fps, args.start_tc, args.drop or None)
        if args.cmd == "inspect":
            rep = summarise(cut)
            emit(rep, args.output, args.force, [args.input])
            return exit_code(rep)
        out = guard_output(args.output, args.force, [args.input])
        if args.to == "json":
            require_valid(cut, "cut-list.schema.json")
            text = json.dumps(cut, indent=2, ensure_ascii=False) + "\n"
        elif args.to == "csv":
            text = to_csv(cut)
        else:
            text = write_edl(cut, args.track)
        write_text_atomic(out, text)
        lossy = ["single track, 8-character reel names, constant speed only (M2)"] if args.to == "edl" else []
        rep = {"tool": TOOL, "command": "convert", "status": "PASS", "output": str(out), "format": args.to, "clips": sum(1 for t in cut["tracks"] for i in t["items"] if i["kind"] == "clip"), "lossy": lossy, "findings": []}
        sys.stdout.write(json.dumps(rep, indent=2) + "\n")
        return 0

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
