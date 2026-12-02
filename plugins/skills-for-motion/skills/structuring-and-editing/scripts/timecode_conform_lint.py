#!/usr/bin/env python3
"""Lint a real cut for conform problems: gaps and overlaps per track, impossible or out-of-media ranges,
mixed timebases, retime consistency, transition and handle sufficiency, marker and track-length mismatches,
and (optionally) the delivered media against the cut.

Input is an EDL (--fps required), an OpenTimelineIO .otio, Final Cut Pro 7 xmeml, a normalised cut-list JSON
(assets/cut-list.schema.json) or the earlier flat contract {"fps": 24, "clips": [{"id", "start_frame",
"end_frame"}]} whose end frame is inclusive. Ranges are whole frames with the end exclusive after reading.

Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input. With --output the JSON is also written to the file
(never over an existing file without --force, never over the input).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from fractions import Fraction

from _editorial_formats import load_cut, normalise_json_cut
from _narrative_io import (InputError, emit, exit_code, finding, frames_to_tc, main_guard, parse_rate, rate_text,
                           status_of, tc_to_frames, load_json)
from _schema_check import require_valid

TOOL = "timecode_conform_lint"
PURPOSE = "Lint a cut's timebase, ranges, gaps, overlaps, retimes, handles and delivered media."


def find_ffprobe(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit if shutil.which(explicit) or __import__("os").path.exists(explicit) else None
    found = shutil.which("ffprobe")
    if found:
        return found
    ff = shutil.which("ffmpeg")
    if ff:
        import os
        cand = os.path.join(os.path.dirname(ff), "ffprobe.exe" if os.name == "nt" else "ffprobe")
        if os.path.exists(cand):
            return cand
    return None


def probe_media(path: str, ffprobe: str, count_frames: bool) -> dict:
    cmd = [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
           "stream=r_frame_rate,avg_frame_rate,nb_frames,nb_read_frames,duration,codec_name:stream_tags=timecode:format=duration:format_tags=timecode",
           "-of", "json"]
    if count_frames:
        cmd.insert(1, "-count_frames")
    cmd.append(path)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise InputError(f"ffprobe failed on {path}: {r.stderr.strip()[:200]}")
    d = json.loads(r.stdout)
    st = (d.get("streams") or [{}])[0]
    tags = {**(d.get("format", {}).get("tags") or {}), **(st.get("tags") or {})}
    frames = st.get("nb_read_frames") or st.get("nb_frames")
    return {"r_frame_rate": st.get("r_frame_rate"), "frames": int(frames) if frames and str(frames).isdigit() else None,
            "duration_s": float(st.get("duration") or d.get("format", {}).get("duration") or 0) or None,
            "timecode": tags.get("timecode"), "codec": st.get("codec_name")}


def check_cut(cut: dict, min_handle: int = 0, media: dict | None = None, ffprobe_missing: bool = False) -> dict:
    rate = parse_rate(cut["fps"])
    drop = bool(cut.get("drop_frame"))
    start = cut["start_frame"]
    findings: list[dict] = []
    tracks_report = []
    not_run: list[str] = []
    for tr in cut["tracks"]:
        items = sorted(tr["items"], key=lambda it: (it["rec_in"], it["rec_out"]))
        clips = [i for i in items if i["kind"] == "clip"]
        gaps_explicit = [i for i in items if i["kind"] == "gap"]
        trans = [i for i in items if i["kind"] == "transition"]
        by_id = {c["id"]: c for c in clips}
        label = f"{tr['name']}"
        # ranges
        for c in clips:
            if c["rec_out"] <= c["rec_in"]:
                findings.append(finding("FAIL", "empty-record-range", f"{label}/{c['id']}: record range {c['rec_in']}..{c['rec_out']} has no frames",
                                        "Fix the event's record in and out; a clip needs at least one frame."))
            if c["src_out"] <= c["src_in"] and c.get("speed", 1.0) != 0:
                findings.append(finding("FAIL", "empty-source-range", f"{label}/{c['id']}: source range {c['src_in']}..{c['src_out']} has no frames",
                                        "Fix the source in and out."))
            if c["src_in"] < 0:
                findings.append(finding("FAIL", "negative-source", f"{label}/{c['id']}: source in is negative"))
            if c.get("available_in") is not None and c["src_in"] < c["available_in"]:
                findings.append(finding("FAIL", "source-before-media", f"{label}/{c['id']}: source starts {c['available_in'] - c['src_in']} frame(s) before the media begins",
                                        "Trim the head or relink the media."))
            if c.get("available_out") is not None and c["src_out"] > c["available_out"]:
                findings.append(finding("FAIL", "source-after-media", f"{label}/{c['id']}: source runs {c['src_out'] - c['available_out']} frame(s) past the end of the media",
                                        "Trim the tail or relink longer media."))
            src_rate = parse_rate(c.get("src_fps", cut["fps"]))
            if src_rate != rate:
                findings.append(finding("WARN", "mixed-timebase", f"{label}/{c['id']}: media is {rate_text(src_rate)} fps in a {rate_text(rate)} fps sequence, so it plays at {c['speed']:.4f}x unless conformed",
                                        "Decide whether the shot is retimed or frame-rate converted, and carry that decision into the turnover."))
            elif abs(c.get("speed", 1.0) - 1.0) > 1e-6:
                findings.append(finding("WARN", "retimed", f"{label}/{c['id']}: plays at {c['speed']:.4f}x",
                                        "Interchange formats approximate speed ramps; confirm the constant speed against the editor and keep handles for the slowest part."))
            sd, rd = c["src_out"] - c["src_in"], c["rec_out"] - c["rec_in"]
            if c.get("speed", 1.0) and rd > 0:
                expect = rd * c["speed"] * float(parse_rate(c.get("src_fps", cut["fps"])) / rate)
                if abs(expect - sd) > 1.01:
                    findings.append(finding("WARN", "speed-inconsistent", f"{label}/{c['id']}: {rd} record frames at {c['speed']}x imply {expect:.1f} source frames but the source range has {sd}",
                                            "Re-export from the editor; the speed field and the ranges disagree."))
        # gaps and overlaps with a running maximum so nested clips are not misread
        run_end = None
        run_id = None
        for c in clips:
            if run_end is not None:
                if c["rec_in"] < run_end:
                    findings.append(finding("FAIL", "overlap", f"{label}: {run_id} and {c['id']} overlap by {run_end - c['rec_in']} frame(s) at {frames_to_tc(start + c['rec_in'], rate, drop)}",
                                            "Two clips cannot occupy one frame on a track; move one to another track or trim."))
                elif c["rec_in"] > run_end and tr["kind"] == "video":
                    covered = any(g["rec_in"] <= run_end and g["rec_out"] >= c["rec_in"] for g in gaps_explicit)
                    if not covered:
                        findings.append(finding("WARN", "gap", f"{label}: {c['rec_in'] - run_end} frame gap between {run_id} and {c['id']} at {frames_to_tc(start + run_end, rate, drop)}",
                                                "Fill the gap, or add an explicit gap item so the conform knows it is intended."))
            if run_end is None or c["rec_out"] > run_end:
                run_end, run_id = c["rec_out"], c["id"]
        if clips and tr["kind"] == "video" and clips[0]["rec_in"] > 0:
            findings.append(finding("WARN", "head-gap", f"{label}: first clip starts {clips[0]['rec_in']} frame(s) after the sequence start",
                                    "Confirm the start timecode, or add leader."))
        # transitions and handles
        for t in trans:
            a, b = by_id.get(t.get("from")), by_id.get(t.get("to"))
            cutp = a["rec_out"] if a else (b["rec_in"] if b else t["rec_in"])
            need_tail = max(0, t["rec_out"] - cutp)
            need_head = max(0, cutp - t["rec_in"])
            for clip, need, side in ((a, need_tail, "tail"), (b, need_head, "head")):
                if clip is None or need == 0:
                    continue
                spf = clip.get("speed", 1.0) * float(parse_rate(clip.get("src_fps", cut["fps"])) / rate)
                src_need = need * spf
                have = None
                if side == "tail" and clip.get("available_out") is not None:
                    have = clip["available_out"] - clip["src_out"]
                if side == "head" and clip.get("available_in") is not None:
                    have = clip["src_in"] - clip["available_in"]
                if have is not None and have < src_need - 1e-6:
                    findings.append(finding("FAIL", "transition-handle", f"{label}/{clip['id']}: the {t['type']} needs {src_need:.0f} source frame(s) of {side} handle, the media has {have}",
                                            "Shorten the transition, trim the clip earlier, or use a cut."))
                elif have is None:
                    not_run.append(f"{label}/{clip['id']}: {side} handle for the {t['type']} (media length not in the file)")
            for clip in (a, b):
                if clip and (clip["rec_out"] - clip["rec_in"]) < (t["rec_out"] - t["rec_in"]):
                    findings.append(finding("FAIL", "transition-longer-than-clip", f"{label}/{clip['id']}: shorter than the {t['rec_out'] - t['rec_in']} frame {t['type']}",
                                            "Shorten the transition or lengthen the clip."))
        if min_handle > 0:
            for c in clips:
                for side, have in (("head", None if c.get("available_in") is None else c["src_in"] - c["available_in"]),
                                   ("tail", None if c.get("available_out") is None else c["available_out"] - c["src_out"])):
                    if have is None:
                        not_run.append(f"{label}/{c['id']}: {side} handle (media length not in the file)")
                    elif have < min_handle:
                        findings.append(finding("WARN", "short-handle", f"{label}/{c['id']}: {side} handle is {have} frame(s), {min_handle} required",
                                                "Ask for longer media in the turnover, or accept a tighter retime/transition margin."))
        tracks_report.append({"name": tr["name"], "kind": tr["kind"], "clips": len(clips), "transitions": len(trans),
                              "in_tc": frames_to_tc(start + (clips[0]["rec_in"] if clips else 0), rate, drop),
                              "out_tc": frames_to_tc(start + (max(c["rec_out"] for c in clips) if clips else 0), rate, drop)})
    # identities
    for tr in cut["tracks"]:
        gen = [c["id"] for c in tr["items"] if c["kind"] == "clip" and c.get("id_source") == "generated"]
        if gen:
            findings.append(finding("WARN", "ambiguous-identity", f"{tr['name']}: {len(gen)} clip(s) share a name with an earlier clip ({gen[:4]})",
                                    "Give each shot a unique name or shot_id so a later version can find it."))
    ends = {t["name"]: max((i["rec_out"] for i in t["items"] if i["kind"] == "clip"), default=0) for t in cut["tracks"]}
    vend = [e for t, e in ends.items() if next(x for x in cut["tracks"] if x["name"] == t)["kind"] == "video"]
    aend = [e for t, e in ends.items() if next(x for x in cut["tracks"] if x["name"] == t)["kind"] == "audio"]
    if vend and aend and abs(max(vend) - max(aend)) > 0:
        findings.append(finding("WARN", "track-length-mismatch", f"video ends at {max(vend)} frames and audio at {max(aend)} ({max(aend) - max(vend):+d})",
                                "Check the tail: audio tails are deliberate, but a mismatch of a few frames is usually a conform error."))
    dur = cut.get("duration") or max(ends.values(), default=0)
    for mk in cut.get("markers", []):
        if mk["rec"] < 0 or mk["rec"] > dur:
            findings.append(finding("WARN", "marker-outside", f"marker '{mk.get('name', '')}' at frame {mk['rec']} is outside the {dur} frame sequence",
                                    "A marker outside the cut belongs to a trimmed shot; reattach or drop it."))
    # start timecode consistency
    try:
        if tc_to_frames(cut["start_tc"], rate, drop) != start:
            findings.append(finding("FAIL", "start-tc-mismatch", f"start_tc {cut['start_tc']} is frame {tc_to_frames(cut['start_tc'], rate, drop)} but start_frame is {start}",
                                    "Correct whichever field is stale."))
    except InputError as exc:
        findings.append(finding("FAIL", "start-tc-invalid", str(exc)))
    media_report = None
    if media is not None:
        media_report = dict(media)
        if media.get("r_frame_rate"):
            try:
                if parse_rate(media["r_frame_rate"]) != rate:
                    findings.append(finding("FAIL", "media-rate", f"delivered media is {media['r_frame_rate']} but the cut is {rate_text(rate)} fps",
                                            "Re-render at the cut's rate; do not conform by relabelling."))
            except InputError:
                pass
        if media.get("frames") is not None and media["frames"] != dur:
            findings.append(finding("FAIL", "media-length", f"delivered media has {media['frames']} frames, the cut has {dur} ({media['frames'] - dur:+d})",
                                    "Re-render the exact cut; a one-frame difference is usually inclusive versus exclusive end or a dropped handle."))
        elif media.get("frames") is None and media.get("duration_s"):
            exp = float(Fraction(dur) / rate)
            if abs(media["duration_s"] - exp) > 0.5 / float(rate):
                findings.append(finding("WARN", "media-duration", f"delivered duration {media['duration_s']:.4f}s, cut {exp:.4f}s",
                                        "Re-run with --count-frames for an exact frame count."))
        if media.get("timecode") and media["timecode"].replace(";", ":") != cut["start_tc"].replace(";", ":"):
            findings.append(finding("WARN", "media-start-tc", f"delivered start timecode {media['timecode']} differs from the cut's {cut['start_tc']}",
                                    "Re-render with the cut's start timecode burned or tagged, or record the offset."))
    elif ffprobe_missing:
        not_run.append("delivered media check (ffprobe not found; pass --ffprobe PATH)")
    return {"tool": TOOL, "status": status_of(findings), "cut_id": cut["cut_id"], "source_format": cut["source_format"],
            "fps": cut["fps"], "drop_frame": drop, "start_tc": cut["start_tc"], "duration_frames": dur,
            "duration_tc": frames_to_tc(dur, rate, drop), "tracks": tracks_report, "media": media_report,
            "findings": findings, "not_run": sorted(set(not_run)),
            "interpretation_boundary": "A PASS means these range, timebase and handle contracts hold. It does not show that the conformed picture matches the approved edit; compare the boundary frames."}


def self_test() -> int:
    flat = {"fps": 24, "clips": [{"id": "A", "start_frame": 100, "end_frame": 123}, {"id": "B", "start_frame": 124, "end_frame": 147}]}
    rep = check_cut(normalise_json_cut(flat))
    assert rep["status"] == "PASS" and rep["findings"] == [], rep
    gap = {"fps": 24, "clips": [{"id": "A", "start_frame": 0, "end_frame": 23}, {"id": "B", "start_frame": 30, "end_frame": 40}]}
    assert any(f["code"] == "gap" for f in check_cut(normalise_json_cut(gap))["findings"])
    nested = {"fps": 24, "clips": [{"id": "A", "start_frame": 0, "end_frame": 99}, {"id": "B", "start_frame": 10, "end_frame": 20}, {"id": "C", "start_frame": 50, "end_frame": 120}]}
    codes = [f["code"] for f in check_cut(normalise_json_cut(nested))["findings"]]
    assert codes.count("overlap") == 2, codes  # B inside A, and C against A's running end, not C against B
    try:
        normalise_json_cut({"fps": 24, "clips": [{"id": "A", "start_frame": 0.5, "end_frame": 10}]})
        raise AssertionError("fractional frame must be refused")
    except InputError:
        pass
    cut = {"cut_id": "t", "fps": "24", "start_tc": "01:00:00:00", "start_frame": 86400, "drop_frame": False, "tracks": [
        {"name": "V1", "kind": "video", "items": [
            {"kind": "clip", "id": "a", "name": "a", "media": "a", "rec_in": 0, "rec_out": 48, "src_in": 100, "src_out": 148, "src_fps": "24", "speed": 1.0, "available_in": 90, "available_out": 160},
            {"kind": "transition", "type": "dissolve", "rec_in": 48, "rec_out": 72, "from": "a", "to": "b"},
            {"kind": "clip", "id": "b", "name": "b", "media": "b", "rec_in": 48, "rec_out": 120, "src_in": 0, "src_out": 72, "src_fps": "24", "speed": 1.0, "available_in": 0, "available_out": 200}]}]}
    r2 = check_cut(normalise_json_cut(cut))
    assert any(f["code"] == "transition-handle" for f in r2["findings"]) and r2["status"] == "FAIL", r2["findings"]  # a has 12 tail frames, 24 needed
    cut["tracks"][0]["items"][0]["available_out"] = 200
    r3 = check_cut(normalise_json_cut(cut))
    assert r3["status"] == "PASS", r3["findings"]
    cut["tracks"][0]["items"][2]["src_fps"] = "25"
    assert any(f["code"] == "mixed-timebase" for f in check_cut(normalise_json_cut(cut))["findings"])
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["flat contract", "gap", "nested overlap with running end", "fractional frame refused", "transition handles", "mixed timebase"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="EDL, .otio, xmeml, cut-list JSON or the flat contract")
    ap.add_argument("--input", dest="input_flag", help="same as the positional input")
    ap.add_argument("--fps", help="sequence rate; required for an EDL")
    ap.add_argument("--start-tc", help="EDL start timecode (default: earliest record-in)")
    ap.add_argument("--drop", action="store_true", help="drop-frame timecode (an EDL's FCM line overrides)")
    ap.add_argument("--min-handle", type=int, default=0, help="warn when a clip has fewer than this many frames of head or tail handle")
    ap.add_argument("--media", help="delivered media file to check against the cut (needs ffprobe)")
    ap.add_argument("--count-frames", action="store_true", help="decode to count frames exactly (slower)")
    ap.add_argument("--ffprobe", help="path to ffprobe")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    src = a.input_flag or a.input
    if not src:
        ap.error("provide an input file or --self-test")

    def run() -> int:
        cut = load_cut(src, a.fps, a.start_tc, a.drop or None)
        require_valid(cut, "cut-list.schema.json")
        media = None
        missing = False
        if a.media:
            fp = find_ffprobe(a.ffprobe)
            if fp:
                media = probe_media(a.media, fp, a.count_frames)
            else:
                missing = True
        rep = check_cut(cut, a.min_handle, media, missing)
        emit(rep, a.output, a.force, [src])
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
