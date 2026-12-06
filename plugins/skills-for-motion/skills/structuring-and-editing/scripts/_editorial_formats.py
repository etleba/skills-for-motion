"""Editorial interchange readers and the EDL writer (import only; never run directly).

Reads CMX 3600 EDL, OpenTimelineIO JSON (.otio) and Final Cut Pro 7 XML (xmeml) into one normalised cut
list: integer frames at the sequence rate, record ranges relative to the sequence start (end exclusive)
and source ranges as absolute frame counts at the source rate. AAF is a binary container and Final Cut
Pro X is fcpxml; both are detected and refused with the export route instead of being guessed at.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from typing import Any

from _narrative_io import (InputError, drop_count, frames_to_tc, nominal_base, parse_rate, rate_text,
                           tc_to_frames)

AAF_MAGIC = bytes.fromhex("d0cf11e0a1b11ae1")


def detect_format(path: str | Path) -> str:
    p = Path(path)
    head = p.read_bytes()[:4096]
    if head.startswith(AAF_MAGIC):
        return "aaf"
    text = head.decode("utf-8", "ignore").lstrip("﻿ \t\r\n")
    if text.startswith("{") and "OTIO_SCHEMA" in p.read_text(encoding="utf-8-sig", errors="ignore")[:200000]:
        return "otio"
    if text.startswith("{"):
        return "json"
    if "<xmeml" in text:
        return "xmeml"
    if "<fcpxml" in text:
        return "fcpxml"
    if text.startswith("<"):
        return "xml"
    if re.search(r"^(TITLE:|FCM:|\d{3,6}\s+\S+\s+\S+\s+\S+)", text, re.M):
        return "edl"
    return "unknown"


UNSUPPORTED_HELP = {
    "aaf": "AAF is a binary structured-storage container. Export OpenTimelineIO (.otio) or a CMX 3600 EDL from the editing application (or run otioconvert with the AAF adapter) and read that.",
    "fcpxml": "fcpxml (Final Cut Pro X) is not read here. Export a CMX 3600 EDL or .otio from the editing application.",
    "xml": "This XML is not Final Cut Pro 7 xmeml. Export xmeml, a CMX 3600 EDL or .otio.",
    "unknown": "The file is not a recognised EDL, OpenTimelineIO JSON or xmeml document.",
}


# ---------------------------------------------------------------------------------------------
# Helpers shared by the readers
# ---------------------------------------------------------------------------------------------

def _unique(ids_seen: dict[str, int], base: str) -> tuple[str, bool]:
    n = ids_seen.get(base, 0) + 1
    ids_seen[base] = n
    return (base if n == 1 else f"{base}#{n}"), n > 1


def _new_cut(fmt: str, rate: Fraction, drop: bool, start_frame: int, cut_id: str, title: str) -> dict[str, Any]:
    return {"cut_id": cut_id, "title": title, "source_format": fmt, "fps": rate_text(rate), "drop_frame": drop,
            "start_tc": frames_to_tc(start_frame, rate, drop), "start_frame": start_frame, "duration": 0,
            "tracks": [], "markers": [], "notes": []}


def _finish(cut: dict[str, Any]) -> dict[str, Any]:
    end = 0
    for tr in cut["tracks"]:
        for it in tr["items"]:
            # a transition overlaps its neighbours and takes no time of its own (OTIO Track duration); one
            # hanging past the last clip reaches into handles, not into the programme
            if it["kind"] != "transition":
                end = max(end, it["rec_out"])
    cut["duration"] = end
    for tr in cut["tracks"]:
        tr["items"].sort(key=lambda it: (it["rec_in"], it["rec_out"], it["kind"] != "transition"))
    return cut


def _clip(kind: str, ident: str, id_source: str, name: str, media: str, reel: str, rec_in: int, rec_out: int,
          src_in: int, src_out: int, src_fps: Fraction, rate: Fraction, avail: tuple[int | None, int | None] = (None, None)) -> dict[str, Any]:
    rec_dur = rec_out - rec_in
    speed = 1.0
    if rec_dur > 0 and src_fps > 0:
        speed = float(Fraction(src_out - src_in, 1) / src_fps / (Fraction(rec_dur) / rate))
    return {"kind": kind, "id": ident, "id_source": id_source, "name": name, "media": media, "reel": reel,
            "rec_in": rec_in, "rec_out": rec_out, "src_in": src_in, "src_out": src_out,
            "src_fps": rate_text(src_fps), "speed": round(speed, 6),
            "available_in": avail[0], "available_out": avail[1]}


# ---------------------------------------------------------------------------------------------
# CMX 3600 EDL
# ---------------------------------------------------------------------------------------------

_EVENT = re.compile(r"^(\d{1,6})\s+(\S+)\s+(\S+)\s+(\S+)\s+(?:(\d{1,4})\s+)?"
                    r"(\d{1,2}:\d{2}:\d{2}[:;.]\d{2,3})\s+(\d{1,2}:\d{2}:\d{2}[:;.]\d{2,3})\s+"
                    r"(\d{1,2}:\d{2}:\d{2}[:;.]\d{2,3})\s+(\d{1,2}:\d{2}:\d{2}[:;.]\d{2,3})\s*$")


def parse_edl(text: str, fps: Any, start_tc: str | None = None, drop: bool | None = None, title: str | None = None) -> dict[str, Any]:
    if fps is None:
        raise InputError("an EDL carries no frame rate; pass --fps (for example 24, 25 or 29.97) and --drop for drop-frame")
    rate = parse_rate(fps)
    notes: list[str] = []
    cur_drop = bool(drop)
    file_title = title
    events: list[dict[str, Any]] = []
    last_event: dict[str, Any] | None = None
    markers_raw: list[tuple[str, str, str]] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if not line.strip():
            continue
        s = line.strip()
        if s.upper().startswith("TITLE:"):
            file_title = file_title or s.split(":", 1)[1].strip()
            continue
        if s.upper().startswith("FCM:"):
            mode = s.split(":", 1)[1].strip().upper()
            cur_drop = mode.startswith("DROP")
            if drop is not None and bool(drop) != cur_drop:
                notes.append(f"line {lineno}: FCM says {mode} but --drop was {'set' if drop else 'not set'}; the EDL's FCM line governs from here")
            continue
        m = _EVENT.match(s)
        if m:
            tcs = [m[i] for i in range(6, 10)]
            try:
                vals = [tc_to_frames(t, rate, cur_drop) for t in tcs]
            except InputError as exc:
                raise InputError(f"line {lineno}: {exc}") from exc
            last_event = {"event": int(m[1]), "reel": m[2], "track": m[3], "ttype": m[4].upper(),
                          "tdur": int(m[5]) if m[5] else None, "src_in": vals[0], "src_out": vals[1],
                          "rec_in": vals[2], "rec_out": vals[3], "name": None, "to_name": None,
                          "source_file": None, "speed_fps": None, "lineno": lineno}
            events.append(last_event)
            continue
        if s.startswith("*"):
            body = s.lstrip("*").strip()
            up = body.upper()
            if last_event is None:
                continue
            if up.startswith("FROM CLIP NAME:"):
                last_event["name"] = body.split(":", 1)[1].strip()
            elif up.startswith("TO CLIP NAME:"):
                last_event["to_name"] = body.split(":", 1)[1].strip()
            elif up.startswith("SOURCE FILE:"):
                last_event["source_file"] = body.split(":", 1)[1].strip()
            elif up.startswith("LOC:"):
                mm = re.match(r"LOC:\s*(\S+)\s+(\S+)\s*(.*)$", body, re.I)
                if mm:
                    markers_raw.append((mm[1], mm[2], mm[3].strip()))
            continue
        if s.upper().startswith("M2"):
            parts = s.split()
            if len(parts) >= 3 and last_event is not None:
                try:
                    last_event["speed_fps"] = float(parts[2])
                except ValueError:
                    notes.append(f"line {lineno}: unreadable M2 speed {parts[2]!r}")
            continue
        if s.upper().startswith(("AUD", "SPLIT", "EFFECTS NAME", "KEY", "SYM")):
            notes.append(f"line {lineno}: {s.split()[0]} line is not interpreted")
            continue
        notes.append(f"line {lineno}: not recognised: {s[:60]}")
    if not events:
        raise InputError("no EDL events found")
    abs_starts = [e["rec_in"] for e in events]
    start_frame = tc_to_frames(start_tc, rate, cur_drop) if start_tc else min(abs_starts)
    cut = _new_cut("edl", rate, bool(cur_drop), start_frame, "", file_title or "")
    cut["notes"] = notes
    tracks: dict[str, dict[str, Any]] = {}
    seen: dict[str, int] = {}
    i = 0
    prev_clip_by_track: dict[str, dict[str, Any]] = {}
    while i < len(events):
        e = events[i]
        nxt = events[i + 1] if i + 1 < len(events) else None
        is_pair = (nxt is not None and nxt["event"] == e["event"] and e["ttype"] == "C"
                   and e["src_in"] == e["src_out"] and e["rec_in"] == e["rec_out"] and nxt["ttype"][0] in "DWK")
        if e["track"].upper() == "NONE":
            i += 1
            continue
        tname = e["track"]
        kind = "video" if tname.upper().startswith(("V", "B")) else "audio"
        tr = tracks.setdefault(tname, {"name": tname, "kind": kind, "items": []})
        use = nxt if is_pair else e
        if is_pair:
            i += 1
        name = use["to_name"] or use["name"] or use["reel"]
        media = use["source_file"] or name
        ident, dup = _unique(seen, name)
        rec_in = use["rec_in"] - start_frame
        rec_out = use["rec_out"] - start_frame
        if use["ttype"][0] in "DWK" and use["tdur"] is not None:
            tr["items"].append({"kind": "transition", "type": {"D": "dissolve", "W": "wipe", "K": "key"}[use["ttype"][0]] + (use["ttype"][1:] if use["ttype"][0] == "W" else ""),
                                "rec_in": rec_in, "rec_out": rec_in + use["tdur"],
                                "from": prev_clip_by_track.get(tname, {}).get("id"), "to": ident})
        c = _clip("clip", ident, "generated" if dup else "name", name, media, use["reel"], rec_in, rec_out, use["src_in"], use["src_out"], rate, rate)
        if use["speed_fps"] is not None:
            declared = use["speed_fps"] / float(rate)
            c["speed_declared"] = round(declared, 6)
            if abs(declared - c["speed"]) > 0.02 * max(declared, 1e-9):
                cut["notes"].append(f"event {use['event']}: M2 speed {use['speed_fps']} fps implies {declared:.4g}x but source/record lengths imply {c['speed']:.4g}x")
        tr["items"].append(c)
        prev_clip_by_track[tname] = c
        i += 1
    cut["tracks"] = list(tracks.values())
    for tc_text, color, label in markers_raw:
        try:
            cut["markers"].append({"name": label, "rec": tc_to_frames(tc_text, rate, cur_drop) - start_frame, "duration": 0, "color": color, "note": ""})
        except InputError:
            cut["notes"].append(f"marker timecode {tc_text!r} unreadable")
    cut["cut_id"] = file_title or "edl"
    return _finish(cut)


def write_edl(cut: dict[str, Any], track_name: str | None = None) -> str:
    """CMX 3600 text for the first video track (or the named track). Lossy: single track, 8-character reels,
    constant speed only (M2). The caller is told what was dropped through the returned header comments."""
    rate = parse_rate(cut["fps"])
    drop = bool(cut.get("drop_frame"))
    tracks = [t for t in cut["tracks"] if (t["name"] == track_name if track_name else t["kind"] == "video")]
    if not tracks:
        raise InputError("no video track to write (use --track NAME)")
    tr = tracks[0]
    base = cut["start_frame"]
    out = [f"TITLE: {cut.get('title') or cut['cut_id']}", f"FCM: {'DROP FRAME' if drop else 'NON-DROP FRAME'}"]
    n = 0
    clips = [it for it in tr["items"] if it["kind"] == "clip"]
    trans = {it["to"]: it for it in tr["items"] if it["kind"] == "transition"}
    for c in clips:
        n += 1
        reel = re.sub(r"[^A-Za-z0-9]", "", c.get("reel") or c["name"])[:8].upper() or "AX"
        src_rate = parse_rate(c.get("src_fps", cut["fps"]))
        def stc(fr): return frames_to_tc(fr, src_rate, drop and src_rate == rate)
        def rtc(fr): return frames_to_tc(base + fr, rate, drop)
        t = trans.get(c["id"])
        if t is not None:
            out.append(f"{n:03d}  {reel:<8} {'V':<4} C        {stc(c['src_in'])} {stc(c['src_in'])} {rtc(c['rec_in'])} {rtc(c['rec_in'])}")
            code = "D" if t["type"].startswith("dissolve") else t["type"].upper()
            out.append(f"{n:03d}  {reel:<8} {'V':<4} {code:<4} {t['rec_out'] - t['rec_in']:03d} {stc(c['src_in'])} {stc(c['src_out'])} {rtc(c['rec_in'])} {rtc(c['rec_out'])}")
        else:
            out.append(f"{n:03d}  {reel:<8} {'V':<4} C        {stc(c['src_in'])} {stc(c['src_out'])} {rtc(c['rec_in'])} {rtc(c['rec_out'])}")
        if abs(c.get("speed", 1.0) - 1.0) > 1e-6:
            out.append(f"M2   {reel:<8} {c['speed'] * float(rate):05.1f}        {stc(c['src_in'])}")
        out.append(f"* FROM CLIP NAME: {c['name']}")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------------------------
# OpenTimelineIO JSON
# ---------------------------------------------------------------------------------------------

def _rt(obj: Any, label: str) -> tuple[Fraction, Fraction]:
    """RationalTime -> (value, rate). Accepts the OTIO object form."""
    if not isinstance(obj, dict) or "value" not in obj or "rate" not in obj:
        raise InputError(f"{label}: expected a RationalTime object with value and rate")
    return Fraction(str(obj["value"])), Fraction(str(obj["rate"]))


def _range(obj: Any, label: str) -> tuple[Fraction, Fraction, Fraction] | None:
    if not obj:
        return None
    start, rate = _rt(obj.get("start_time"), label + ".start_time")
    dur, drate = _rt(obj.get("duration"), label + ".duration")
    if drate != rate:
        start = start * drate / rate
    return start, dur, drate


def _meta_id(meta: Any) -> str | None:
    if not isinstance(meta, dict):
        return None
    for key in ("shot_id", "shot", "clip_id", "id"):
        v = meta.get(key)
        if isinstance(v, (str, int)) and str(v):
            return str(v)
    for sub in meta.values():
        if isinstance(sub, dict):
            for key in ("shot_id", "shot", "clip_id", "id"):
                v = sub.get(key)
                if isinstance(v, (str, int)) and str(v):
                    return str(v)
    return None


def _otio_media(clip: dict[str, Any]) -> tuple[str, tuple[Fraction, Fraction] | None, Fraction | None]:
    ref = clip.get("media_reference")
    if ref is None and clip.get("media_references"):
        key = clip.get("active_media_reference_key") or next(iter(clip["media_references"]))
        ref = clip["media_references"].get(key)
    if not isinstance(ref, dict):
        return "", None, None
    target = ref.get("target_url") or ref.get("name") or ""
    avail = _range(ref.get("available_range"), "available_range")
    return str(target), ((avail[0], avail[0] + avail[1]) if avail else None), (avail[2] if avail else None)


# Legacy schema names OpenTimelineIO still reads (src/opentimelineio/typeRegistry.cpp).
_OTIO_ALIASES = {"Sequence": "Track", "Filler": "Gap", "SerializeableCollection": "SerializableCollection"}


def _schema(obj: Any) -> str:
    """OTIO_SCHEMA with a legacy name mapped to its current one, version kept: 'Sequence.1' -> 'Track.1'."""
    raw = str((obj or {}).get("OTIO_SCHEMA", "")) if isinstance(obj, dict) else ""
    name, _, version = raw.partition(".")
    name = _OTIO_ALIASES.get(name, name)
    return f"{name}.{version}" if version else name


def _otio_duration(item: dict[str, Any]) -> tuple[Fraction, Fraction] | None:
    """An item's duration as (value, rate), as OTIO's Item.duration() gives it: the trimmed range, which is the
    source_range when set and otherwise the available range (item.h). Time effects do not change it."""
    sr = _range(item.get("source_range"), _schema(item) + ".source_range")
    if sr:
        return sr[1], sr[2]
    return _otio_available(item)


def _otio_available(item: dict[str, Any]) -> tuple[Fraction, Fraction] | None:
    schema = _schema(item)
    if schema.startswith("Clip"):
        _, avail, avail_rate = _otio_media(item)
        return (avail[1] - avail[0], avail_rate) if avail and avail_rate else None
    if schema.startswith("Track") or schema.startswith("Stack"):
        total, rate = Fraction(0), None
        for ch in item.get("children", []) or []:
            if _schema(ch).startswith("Transition"):
                continue
            d = _otio_duration(ch)
            if d is None:
                return None
            rate = rate or d[1]
            seconds = d[0] / d[1]
            total = total + seconds if schema.startswith("Track") else max(total, seconds)
        return (total * rate, rate) if rate else None
    return None


def parse_otio(obj: Any, fps: Any = None) -> dict[str, Any]:
    if not isinstance(obj, dict) or not str(obj.get("OTIO_SCHEMA", "")).startswith("Timeline"):
        raise InputError("expected an OpenTimelineIO Timeline.1 document (OTIO_SCHEMA Timeline.1)")
    notes: list[str] = []
    gst = obj.get("global_start_time")
    stack = obj.get("tracks") or {}
    tracks_raw = [t for t in stack.get("children", []) if _schema(t).startswith("Track")]
    if not tracks_raw:
        raise InputError("the OTIO timeline has no tracks")
    rate: Fraction | None = parse_rate(fps) if fps is not None else None
    if rate is None and gst:
        rate = _rt(gst, "global_start_time")[1]
    if rate is None:
        for tr in tracks_raw:
            for ch in tr.get("children", []):
                r = _range(ch.get("source_range"), "source_range")
                if r:
                    rate = r[2]
                    break
            if rate:
                break
    if rate is None:
        raise InputError("cannot infer the sequence rate; pass --fps")
    drop = rate in (Fraction(30000, 1001), Fraction(60000, 1001)) and bool((obj.get("metadata") or {}).get("drop_frame"))
    start_frame = 0
    if gst:
        v, r = _rt(gst, "global_start_time")
        start_frame = _to_frames(v / r * rate, "global_start_time", notes)
    cut = _new_cut("otio", rate, drop, start_frame, str(obj.get("name") or "timeline"), str(obj.get("name") or ""))
    cut["notes"] = notes
    seen: dict[str, int] = {}
    for tr in tracks_raw:
        kind = str(tr.get("kind", "Video")).lower()
        out_items: list[dict[str, Any]] = []
        pos = Fraction(0)
        children = tr.get("children", [])
        placed: list[dict[str, Any]] = []
        for idx, ch in enumerate(children):
            schema = _schema(ch)
            if schema.startswith("Transition"):
                tin, trate = _rt(ch.get("in_offset"), "Transition.in_offset")
                tout, _ = _rt(ch.get("out_offset"), "Transition.out_offset")
                cutp = pos
                out_items.append({"kind": "transition", "type": str(ch.get("transition_type") or "dissolve").lower(),
                                  "rec_in": _to_frames(cutp - tin / trate * rate, "transition", notes),
                                  "rec_out": _to_frames(cutp + tout / trate * rate, "transition", notes),
                                  "from": placed[-1]["id"] if placed else None, "to": None, "_index": idx})
                continue
            if schema.startswith("Stack") or schema.startswith("Track"):
                notes.append(f"nested {schema.split('.')[0]} '{ch.get('name', '')}' at {float(pos):.0f} frames is not flattened; render or flatten it in the editor before conform")
            sr = _range(ch.get("source_range"), schema + ".source_range")
            if sr is None:
                # OTIO's trimmed range falls back to the available range when source_range is unset
                fallback = _otio_available(ch)
                if fallback is None:
                    notes.append(f"{schema} '{ch.get('name', '')}' has neither a source_range nor an available range; skipped")
                    continue
                start = Fraction(0)
                if schema.startswith("Clip"):
                    _, avail, _ = _otio_media(ch)
                    start = avail[0] if avail else Fraction(0)
                sr = (start, fallback[0], fallback[1])
                notes.append(f"{schema} '{ch.get('name', '')}' has no source_range; used its available range ({float(fallback[0]):g} frames), as OTIO does")
            src_start, src_dur, src_rate = sr
            speed = Fraction(1)
            for eff in ch.get("effects", []) or []:
                es = str(eff.get("OTIO_SCHEMA", ""))
                if es.startswith("LinearTimeWarp") or es.startswith("FreezeFrame"):
                    speed = Fraction(str(eff.get("time_scalar", 1))) if not es.startswith("FreezeFrame") else Fraction(0)
                elif es.startswith("TimeEffect") or "TimeWarp" in es:
                    notes.append(f"clip '{ch.get('name', '')}' has a non-linear time effect ({es}); its speed ramp is not represented")
            # OTIO: a time warp changes the speed of the media, not the item's duration in its parent
            # (Item::duration() is the trimmed range). time_scalar 2.0 keeps the length and uses twice the media.
            dur_tl = src_dur / src_rate * rate
            rec_in = _to_frames(pos, "clip position", notes)
            rec_out = _to_frames(pos + dur_tl, "clip duration", notes)
            if schema.startswith("Gap"):
                out_items.append({"kind": "gap", "rec_in": rec_in, "rec_out": rec_out})
                pos += dur_tl
                continue
            name = str(ch.get("name") or f"clip{idx}")
            mid = _meta_id(ch.get("metadata"))
            media, avail, avail_rate = _otio_media(ch)
            ident, dup = _unique(seen, mid or name)
            si = _to_frames(src_start, "source_range.start_time", notes)
            # media consumed: duration x time_scalar; a freeze frame holds one source frame
            so = _to_frames(src_start + src_dur * speed, "source_range end", notes) if speed > 0 else si + 1
            av = (None, None)
            if avail and avail_rate:
                k = src_rate / avail_rate
                av = (_to_frames(avail[0] * k, "available_range start", notes), _to_frames(avail[1] * k, "available_range end", notes))
            c = _clip("clip", ident, "generated" if dup else ("metadata" if mid else "name"), name, media, "", rec_in, rec_out, si, so, src_rate, rate, av)
            if speed > 0 and abs(c["speed"] - float(speed)) > 1e-3:
                notes.append(f"clip '{name}': computed speed {c['speed']} differs from declared time_scalar {float(speed)} after frame rounding")
            c["speed"] = float(speed) if speed > 0 else 0.0
            for mk in ch.get("markers", []) or []:
                mr = _range(mk.get("marked_range"), "marker")
                if mr:
                    frame = rec_in + _to_frames((mr[0] - src_start) / src_rate * rate, "marker", notes)
                    cut["markers"].append({"name": str(mk.get("name", "")), "rec": frame, "duration": 0, "color": str(mk.get("color", "")), "note": str(((mk.get("metadata") or {}).get("note", "")))})
            out_items.append(c)
            placed.append(c)
            pos += dur_tl
        # link transitions to the following clip
        clip_ids = [it["id"] for it in out_items if it["kind"] == "clip"]
        for it in out_items:
            if it["kind"] == "transition" and it.get("to") is None:
                after = [c for c in out_items if c["kind"] == "clip" and c["rec_in"] >= it["rec_in"] and c["id"] != it.get("from")]
                it["to"] = after[0]["id"] if after else None
            it.pop("_index", None)
        cut["tracks"].append({"name": str(tr.get("name") or f"{kind[0].upper()}{len(cut['tracks']) + 1}"), "kind": kind, "items": out_items})
    for mk in obj.get("markers", []) or []:
        mr = _range(mk.get("marked_range"), "marker")
        if mr:
            cut["markers"].append({"name": str(mk.get("name", "")), "rec": _to_frames(mr[0] / mr[2] * rate, "marker", notes), "duration": 0, "color": str(mk.get("color", "")), "note": ""})
    return _finish(cut)


def _to_frames(x: Fraction, label: str, notes: list[str]) -> int:
    r = int((x + Fraction(1, 2)).__floor__())
    if x.denominator != 1:
        notes.append(f"{label}: {float(x):.4f} frames is not a whole frame; rounded to {r}")
    return r


# ---------------------------------------------------------------------------------------------
# Final Cut Pro 7 xmeml
# ---------------------------------------------------------------------------------------------

def _t(node: ET.Element | None, tag: str, default: str | None = None) -> str | None:
    if node is None:
        return default
    el = node.find(tag)
    return el.text.strip() if el is not None and el.text is not None else default


def _xrate(node: ET.Element | None) -> Fraction | None:
    if node is None:
        return None
    r = node.find("rate")
    if r is None:
        return None
    tb = _t(r, "timebase")
    if not tb:
        return None
    ntsc = (_t(r, "ntsc") or "FALSE").upper() == "TRUE"
    base = Fraction(int(float(tb)))
    return base * 1000 / 1001 if ntsc else base


def parse_xmeml(text: str, fps: Any = None) -> dict[str, Any]:
    if "<!ENTITY" in text or "<!DOCTYPE" in text and "[" in text.split("<!DOCTYPE", 1)[1][:400]:
        raise InputError("the XML declares entities; refusing to parse it")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise InputError(f"invalid XML: {exc}") from exc
    seq = root if root.tag == "sequence" else root.find(".//sequence")
    if seq is None:
        raise InputError("no <sequence> found in the xmeml document")
    rate = parse_rate(fps) if fps is not None else _xrate(seq)
    if rate is None:
        raise InputError("the sequence has no <rate>; pass --fps")
    tcnode = seq.find("timecode")
    drop = (_t(tcnode, "displayformat") or "NDF").upper() == "DF"
    start_frame = 0
    if tcnode is not None:
        frame = _t(tcnode, "frame")
        string = _t(tcnode, "string")
        if string:
            start_frame = tc_to_frames(string, rate, drop)
        elif frame:
            start_frame = int(frame)
    name = _t(seq, "name") or "sequence"
    cut = _new_cut("xmeml", rate, drop, start_frame, name, name)
    notes = cut["notes"]
    seen: dict[str, int] = {}
    media = seq.find("media")
    if media is None:
        raise InputError("the sequence has no <media>")
    files: dict[str, ET.Element] = {}
    for f in seq.iter("file"):
        fid = f.get("id")
        if fid and (len(list(f)) > 0 or fid not in files):
            files[fid] = f
    for kind in ("video", "audio"):
        k = media.find(kind)
        if k is None:
            continue
        for ti, track in enumerate(k.findall("track"), 1):
            raw_items: list[tuple[str, ET.Element]] = []
            for child in track:
                if child.tag in ("clipitem", "generatoritem", "transitionitem"):
                    raw_items.append((child.tag, child))
            items: list[dict[str, Any]] = []
            transitions = [(el, idx) for idx, (tag, el) in enumerate(raw_items) if tag == "transitionitem"]
            def cut_point(tr_el: ET.Element) -> int:
                s, e = int(_t(tr_el, "start") or 0), int(_t(tr_el, "end") or 0)
                al = (_t(tr_el, "alignment") or "center").lower()
                return s if al.startswith("start") else e if al.startswith("end") else (s + e) // 2
            for idx, (tag, el) in enumerate(raw_items):
                if tag == "transitionitem":
                    s, e = int(_t(el, "start") or 0), int(_t(el, "end") or 0)
                    eff = el.find("effect")
                    items.append({"kind": "transition", "type": (_t(eff, "name") or "dissolve").lower(), "rec_in": s, "rec_out": e,
                                  "from": None, "to": None, "_cut": cut_point(el), "_idx": idx})
                    continue
                s_raw, e_raw = int(_t(el, "start") or 0), int(_t(el, "end") or 0)
                if s_raw == -1:
                    prev = [t for t, i in transitions if i < idx]
                    s_raw = cut_point(prev[-1]) if prev else 0
                if e_raw == -1:
                    nxt = [t for t, i in transitions if i > idx]
                    e_raw = cut_point(nxt[0]) if nxt else s_raw
                clip_rate = _xrate(el) or rate
                fid = el.find("file")
                fnode = files.get(fid.get("id"), fid) if fid is not None and fid.get("id") else fid
                fname = _t(fnode, "name") or _t(el, "name") or f"item{idx}"
                url = _t(fnode, "pathurl") or fname
                nm = _t(el, "name") or fname
                src_in, src_out = int(_t(el, "in") or 0), int(_t(el, "out") or 0)
                # xmeml 'in'/'out' are in the clip's own rate; file timecode offsets are not applied here.
                avail = (None, None)
                fdur = _t(fnode, "duration")
                if fdur:
                    avail = (0, int(fdur))
                ftc = fnode.find("timecode") if fnode is not None else None
                if ftc is not None:
                    frate = _xrate(ftc) or clip_rate
                    fstring = _t(ftc, "string")
                    if fstring:
                        off = tc_to_frames(fstring, frate, (_t(ftc, "displayformat") or "NDF").upper() == "DF")
                        src_in, src_out = src_in + off, src_out + off
                        if avail[1] is not None:
                            avail = (off, off + avail[1])
                ident, dup = _unique(seen, nm)
                c = _clip("clip", ident, "generated" if dup else "name", nm, url, "", s_raw, e_raw, src_in, src_out, clip_rate, rate, avail)
                for filt in el.findall("filter"):
                    eff = filt.find("effect")
                    if eff is not None and (_t(eff, "effectid") or "").lower() in ("timeremap", "speed"):
                        for par in eff.findall("parameter"):
                            if (_t(par, "parameterid") or "").lower() == "speed":
                                val = _t(par, "value")
                                if val:
                                    declared = float(val) / 100.0
                                    c["speed_declared"] = declared
                                    if abs(declared - c["speed"]) > 0.02 * max(declared, 1e-9):
                                        notes.append(f"clip '{nm}': Time Remap speed {declared:.4g}x differs from in/out and start/end lengths ({c['speed']:.4g}x); check for a speed ramp")
                for mk in el.findall("marker"):
                    mi = _t(mk, "in")
                    if mi is not None:
                        cut["markers"].append({"name": _t(mk, "name") or "", "rec": s_raw + int(mi) - int(_t(el, "in") or 0), "duration": 0, "color": "", "note": _t(mk, "comment") or ""})
                items.append(c)
            # resolve transition endpoints
            for it in items:
                if it["kind"] == "transition":
                    cp = it.pop("_cut")
                    it.pop("_idx", None)
                    before = [c for c in items if c["kind"] == "clip" and c["rec_out"] <= cp + 0 and c["rec_in"] < cp]
                    after = [c for c in items if c["kind"] == "clip" and c["rec_in"] >= cp]
                    it["from"] = before[-1]["id"] if before else None
                    it["to"] = after[0]["id"] if after else None
            cut["tracks"].append({"name": f"{kind[0].upper()}{ti}", "kind": kind, "items": items})
    for mk in seq.findall("marker"):
        mi = _t(mk, "in")
        if mi is not None:
            cut["markers"].append({"name": _t(mk, "name") or "", "rec": int(mi), "duration": 0, "color": "", "note": _t(mk, "comment") or ""})
    return _finish(cut)


_OTIO_NONFINITE = re.compile(r'"(?:\\.|[^"\\])*"|(-?)\b(Inf|Infinity|NaN)\b')


def load_otio_json(text: str) -> Any:
    """Parse .otio JSON as OTIO does (RapidJSON kParseNanAndInfFlag): bare Inf, Infinity and NaN, signed, are
    numbers. Python's json takes Infinity and NaN but not Inf; tokens inside strings are left alone."""
    def fix(m: re.Match[str]) -> str:
        if m.group(2) is None:
            return m.group(0)
        word = "NaN" if m.group(2) == "NaN" else "Infinity"
        return ("-" if m.group(1) else "") + word
    return json.loads(_OTIO_NONFINITE.sub(fix, text))


def load_cut(path: str | Path, fps: Any = None, start_tc: str | None = None, drop: bool | None = None) -> dict[str, Any]:
    """Read any supported editorial file, or a normalised cut-list JSON, into a cut dict."""
    fmt = detect_format(path)
    if fmt in UNSUPPORTED_HELP:
        raise InputError(UNSUPPORTED_HELP[fmt])
    if fmt == "edl":
        return parse_edl(Path(path).read_text(encoding="utf-8-sig", errors="replace"), fps, start_tc, drop)
    if fmt == "otio":
        return parse_otio(load_otio_json(Path(path).read_text(encoding="utf-8-sig")), fps)
    if fmt == "xmeml":
        return parse_xmeml(Path(path).read_text(encoding="utf-8-sig"), fps)
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return normalise_json_cut(data)


def normalise_json_cut(data: Any) -> dict[str, Any]:
    """Accept a normalised cut-list, or the earlier flat contract {fps, clips:[{id, start_frame, end_frame}]}
    whose end frame is inclusive."""
    if not isinstance(data, dict):
        raise InputError("cut JSON root must be an object")
    if "tracks" in data:
        rate = parse_rate(data.get("fps"))
        cut = dict(data)
        cut.setdefault("source_format", "json")
        cut.setdefault("title", "")
        cut["fps"] = rate_text(rate)
        cut.setdefault("drop_frame", False)
        cut.setdefault("start_frame", 0)
        cut.setdefault("start_tc", frames_to_tc(cut["start_frame"], rate, cut["drop_frame"]))
        cut.setdefault("markers", [])
        cut.setdefault("notes", [])
        for tr in cut["tracks"]:
            for it in tr.get("items", []):
                if it.get("kind", "clip") == "clip":
                    it.setdefault("kind", "clip")
                    it.setdefault("name", it.get("id", ""))
                    it.setdefault("media", it["name"])
                    it.setdefault("reel", "")
                    it.setdefault("src_fps", cut["fps"])
                    it.setdefault("id_source", "metadata")
                    if "speed" not in it:
                        rd = it["rec_out"] - it["rec_in"]
                        it["speed"] = round(((it["src_out"] - it["src_in"]) / float(parse_rate(it["src_fps"]))) / (rd / float(rate)), 6) if rd > 0 else 1.0
                    it.setdefault("available_in", None)
                    it.setdefault("available_out", None)
        cut.setdefault("duration", max((it["rec_out"] for tr in cut["tracks"] for it in tr.get("items", [])), default=0))
        return cut
    if "clips" in data and "fps" in data:
        rate = parse_rate(data["fps"])
        items = []
        for i, c in enumerate(data["clips"]):
            if not isinstance(c, dict):
                raise InputError(f"clips[{i}] must be an object")
            s = c.get("start_frame")
            e = c.get("end_frame")
            if isinstance(s, bool) or isinstance(e, bool) or not isinstance(s, (int, float)) or not isinstance(e, (int, float)):
                raise InputError(f"clips[{i}] needs numeric start_frame and end_frame")
            if s != int(s) or e != int(e):
                raise InputError(f"clips[{i}] frames must be whole numbers (got {s}, {e}); fractional frames are not silently truncated")
            ident = str(c.get("id", i))
            items.append({"kind": "clip", "id": ident, "id_source": "metadata", "name": ident, "media": str(c.get("media", ident)),
                          "reel": "", "rec_in": int(s), "rec_out": int(e) + 1, "src_in": int(c.get("src_in", s)),
                          "src_out": int(c.get("src_out", int(e) + 1)), "src_fps": rate_text(rate), "speed": 1.0,
                          "available_in": None, "available_out": None})
        base = min((i["rec_in"] for i in items), default=0)
        for i in items:
            i["rec_in"] -= base
            i["rec_out"] -= base
        return {"cut_id": str(data.get("cut_id", "flat-clips")), "title": "", "source_format": "json", "fps": rate_text(rate),
                "drop_frame": False, "start_tc": frames_to_tc(base, rate, False), "start_frame": base,
                "duration": max((i["rec_out"] for i in items), default=0),
                "tracks": [{"name": "V1", "kind": "video", "items": items}], "markers": [],
                "notes": ["flat contract: end_frame treated as inclusive; the first clip's start is the sequence start"]}
    raise InputError("not a cut list: expected 'tracks' (normalised) or 'fps' with 'clips' (flat inclusive-frame contract)")
