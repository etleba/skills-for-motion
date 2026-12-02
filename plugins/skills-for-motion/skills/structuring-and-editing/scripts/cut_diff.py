#!/usr/bin/env python3
"""Compare two versions of a cut and carry owned motion, graphics and cues onto the new cut.

Commands
  diff     match the shots of an old and a new cut and report what moved, changed length, was retimed or
           replaced, and what is new or gone; optionally write the change list as CSV
  migrate  map cues (each tied to a shot, or to a record range) through the shots' source frames onto the new
           cut's record ranges, so a trim, ripple or retime moves the work with its picture; cues whose source
           frames were cut away, or whose shot was removed or replaced, are reported rather than guessed

Shots are matched by a stable id (a shot_id in the editor's metadata, or a unique clip name) when both cuts
carry one, otherwise by media and overlapping source frames; leftovers that share a record position are
reported as replaced. Both cuts must have the same frame rate. Inputs may be EDL (with --fps), .otio, xmeml
or normalised cut-list JSON, and need not be the same format.
"""
from __future__ import annotations

import argparse
import csv
import json
from fractions import Fraction

from _editorial_formats import load_cut
from _narrative_io import (InputError, emit, exit_code, finding, frames_to_tc, guard_output, load_json, main_guard,
                           parse_rate, status_of, write_text_atomic)
from _schema_check import require_valid

TOOL = "cut_diff"


def media_key(c: dict) -> str:
    """Reel or media name reduced to its base name without folders or extension, so an EDL reel 'A001' and an
    OpenTimelineIO target '/plates/A001.mov' are the same media."""
    raw = (c.get("reel") or c.get("media") or c.get("name") or "").replace("\\", "/").rstrip("/").split("/")[-1].lower()
    return raw.rsplit(".", 1)[0] if "." in raw else raw


def src_seconds(c: dict) -> tuple[Fraction, Fraction]:
    r = parse_rate(c.get("src_fps", "24"))
    return Fraction(c["src_in"]) / r, Fraction(c["src_out"]) / r


def overlap(a: tuple[Fraction, Fraction], b: tuple[Fraction, Fraction]) -> Fraction:
    return max(Fraction(0), min(a[1], b[1]) - max(a[0], b[0]))


def pick_track(cut: dict, name: str | None) -> dict:
    for t in cut["tracks"]:
        if (name and t["name"] == name) or (not name and t["kind"] == "video"):
            return t
    raise InputError(f"track {name!r} not found in {cut['cut_id']}" if name else f"{cut['cut_id']} has no video track")


def clips_of(track: dict) -> list[dict]:
    return sorted((i for i in track["items"] if i["kind"] == "clip"), key=lambda i: (i["rec_in"], i["rec_out"]))


def match_clips(old: list[dict], new: list[dict], mode: str = "auto") -> tuple[list[tuple[dict, dict, str]], list[dict], list[dict], list[tuple[dict, dict]]]:
    """Return (pairs with how they matched, removed, inserted, replaced pairs)."""
    pairs: list[tuple[dict, dict, str]] = []
    used_old: set[int] = set()
    used_new: set[int] = set()
    replaced: list[tuple[dict, dict]] = []

    def usable_id(c: dict, side: list[dict]) -> bool:
        return c.get("id_source") != "generated" and sum(1 for x in side if x["id"] == c["id"]) == 1

    if mode in ("auto", "id"):
        new_by_id = {c["id"]: (j, c) for j, c in enumerate(new) if usable_id(c, new)}
        for i, o in enumerate(old):
            if usable_id(o, old) and o["id"] in new_by_id:
                j, n = new_by_id[o["id"]]
                if media_key(o) == media_key(n) or mode == "id":
                    pairs.append((o, n, "id"))
                    used_old.add(i)
                    used_new.add(j)
                else:
                    replaced.append((o, n))
                    used_old.add(i)
                    used_new.add(j)
    if mode in ("auto", "media"):
        cands = []
        for i, o in enumerate(old):
            if i in used_old:
                continue
            for j, n in enumerate(new):
                if j in used_new or media_key(o) != media_key(n):
                    continue
                ov = overlap(src_seconds(o), src_seconds(n))
                touch = ov == 0 and (src_seconds(o)[1] == src_seconds(n)[0] or src_seconds(n)[1] == src_seconds(o)[0])
                if ov > 0 or touch:
                    cands.append((-float(ov), abs(o["rec_in"] - n["rec_in"]), i, j))
        for _, _, i, j in sorted(cands):
            if i in used_old or j in used_new:
                continue
            pairs.append((old[i], new[j], "media+source"))
            used_old.add(i)
            used_new.add(j)
    # Leftovers that sit in the same slot between the same matched neighbours are replacements, paired by
    # closest length. Slots follow the matched shots, so a ripple earlier in the cut does not hide them.
    new_idx_of_old = {i: next((j for o, n, _ in pairs if o is old[i] for j, x in enumerate(new) if x is n), None) for i in used_old}
    matched_new_idx = sorted(j for j in range(len(new)) if j in used_new and any(n is new[j] for _, n, _ in pairs))
    slots: dict[tuple[int, int], tuple[list[int], list[int]]] = {}
    for i in range(len(old)):
        if i in used_old:
            continue
        prev = [new_idx_of_old[k] for k in range(i) if k in used_old and new_idx_of_old.get(k) is not None]
        nxt = [new_idx_of_old[k] for k in range(i + 1, len(old)) if k in used_old and new_idx_of_old.get(k) is not None]
        key = (prev[-1] if prev else -1, nxt[0] if nxt else len(new))
        slots.setdefault(key, ([], []))[0].append(i)
    for j in range(len(new)):
        if j in used_new:
            continue
        q = max([m for m in matched_new_idx if m < j], default=-1)
        r = min([m for m in matched_new_idx if m > j], default=len(new))
        if (q, r) in slots:
            slots[(q, r)][1].append(j)
    for (_, _), (oi, nj) in slots.items():
        cands = sorted((abs((old[i]["rec_out"] - old[i]["rec_in"]) - (new[j]["rec_out"] - new[j]["rec_in"])), i, j) for i in oi for j in nj)
        for _, i, j in cands:
            if i in used_old or j in used_new:
                continue
            replaced.append((old[i], new[j]))
            used_old.add(i)
            used_new.add(j)
    removed = [o for i, o in enumerate(old) if i not in used_old]
    inserted = [n for j, n in enumerate(new) if j not in used_new]
    pairs.sort(key=lambda p: p[0]["rec_in"])
    return pairs, removed, inserted, replaced


def lis_positions(seq: list[int]) -> set[int]:
    """Indices of one longest increasing subsequence."""
    import bisect
    tails: list[int] = []
    idx: list[int] = []
    prev = [-1] * len(seq)
    for i, v in enumerate(seq):
        k = bisect.bisect_left(tails, v)
        if k == len(tails):
            tails.append(v)
            idx.append(i)
        else:
            tails[k] = v
            idx[k] = i
        prev[i] = idx[k - 1] if k > 0 else -1
    out: set[int] = set()
    i = idx[-1] if idx else -1
    while i != -1:
        out.add(i)
        i = prev[i]
    return out


def snapshot(c: dict) -> dict:
    return {"rec_in": c["rec_in"], "rec_out": c["rec_out"], "src_in": c["src_in"], "src_out": c["src_out"], "speed": c.get("speed", 1.0)}


def diff_cuts(old_cut: dict, new_cut: dict, track: str | None = None, mode: str = "auto") -> dict:
    ro, rn = parse_rate(old_cut["fps"]), parse_rate(new_cut["fps"])
    if ro != rn:
        raise InputError(f"the cuts have different frame rates ({old_cut['fps']} and {new_cut['fps']}); convert one version first so no frame is rounded twice")
    old_t, new_t = pick_track(old_cut, track), pick_track(new_cut, track)
    old, new = clips_of(old_t), clips_of(new_t)
    pairs, removed, inserted, replaced = match_clips(old, new, mode)
    drop = bool(new_cut.get("drop_frame"))
    findings: list[dict] = []
    order_new = {id(n): k for k, n in enumerate(new)}
    seq = [order_new[id(n)] for _, n, _ in pairs]
    keep = lis_positions(seq)
    rows = []
    inserted_ids = {id(x) for x in inserted}
    removed_ids = {id(x) for x in removed} | {id(o) for o, _ in replaced}
    prev_pair = None
    for k, (o, n, how) in enumerate(pairs):
        flags = []
        detail: dict = {}
        so, sn = src_seconds(o), src_seconds(n)
        rate_o = parse_rate(o.get("src_fps", "24"))
        d_in = int(round((sn[0] - so[0]) * rate_o))
        d_out = int(round((sn[1] - so[1]) * rate_o))
        if abs(n.get("speed", 1.0) - o.get("speed", 1.0)) > 1e-4:
            flags.append("retimed")
            detail["speed"] = {"from": o.get("speed", 1.0), "to": n.get("speed", 1.0)}
        if d_in or d_out:
            if d_in == d_out:
                flags.append("slipped")
                detail["slip_source_frames"] = d_in
            else:
                if d_in:
                    flags.append("head_trimmed" if d_in > 0 else "head_extended")
                    detail["head_source_frames"] = d_in
                if d_out:
                    flags.append("tail_extended" if d_out > 0 else "tail_trimmed")
                    detail["tail_source_frames"] = d_out
        dur_o, dur_n = o["rec_out"] - o["rec_in"], n["rec_out"] - n["rec_in"]
        if dur_n != dur_o:
            detail["length_change_frames"] = dur_n - dur_o
        if n["rec_in"] != o["rec_in"]:
            shift = n["rec_in"] - o["rec_in"]
            detail["rec_in_shift"] = shift
            ripple = False
            if prev_pair is not None:
                po, pn = prev_pair
                between_new = any(po_rec_between(n_i, pn["rec_out"], n["rec_in"]) for n_i in inserted)
                if (o["rec_in"] - po["rec_out"]) == (n["rec_in"] - pn["rec_out"]) and not between_new:
                    ripple = True
            flags.append("rippled" if ripple else "moved")
        if k not in keep:
            flags.append("reordered")
        status = "unchanged" if not flags else flags[0] if len(flags) == 1 else "changed"
        rows.append({"id": n["id"], "old_id": o["id"], "name": n["name"], "matched_by": how, "status": status, "flags": flags, "detail": detail,
                     "old": snapshot(o), "new": snapshot(n),
                     "old_tc": frames_to_tc(old_cut["start_frame"] + o["rec_in"], ro, bool(old_cut.get("drop_frame"))),
                     "new_tc": frames_to_tc(new_cut["start_frame"] + n["rec_in"], rn, drop)})
        prev_pair = (o, n)
    for o, n in replaced:
        rows.append({"id": n["id"], "old_id": o["id"], "name": n["name"], "matched_by": "record position", "status": "replaced", "flags": ["replaced"],
                     "detail": {"old_media": o.get("media"), "new_media": n.get("media")}, "old": snapshot(o), "new": snapshot(n),
                     "old_tc": frames_to_tc(old_cut["start_frame"] + o["rec_in"], ro, bool(old_cut.get("drop_frame"))),
                     "new_tc": frames_to_tc(new_cut["start_frame"] + n["rec_in"], rn, drop)})
        findings.append(finding("WARN", "replaced", f"{o['id']} was replaced by {n['id']} ({o.get('media')} -> {n.get('media')})",
                                "Anything built on the old picture needs review; migrate will report its cues as orphaned."))
    for n in inserted:
        rows.append({"id": n["id"], "old_id": None, "name": n["name"], "matched_by": None, "status": "inserted", "flags": ["inserted"], "detail": {},
                     "old": None, "new": snapshot(n), "old_tc": None, "new_tc": frames_to_tc(new_cut["start_frame"] + n["rec_in"], rn, drop)})
    for o in removed:
        rows.append({"id": o["id"], "old_id": o["id"], "name": o["name"], "matched_by": None, "status": "removed", "flags": ["removed"], "detail": {},
                     "old": snapshot(o), "new": None, "old_tc": frames_to_tc(old_cut["start_frame"] + o["rec_in"], ro, bool(old_cut.get("drop_frame"))), "new_tc": None})
        findings.append(finding("WARN", "removed", f"{o['id']} is no longer in the cut", "Retire or reassign its motion, graphics and cues."))
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    # transitions
    def tkey(t, side): return (t.get("from"), t.get("to"), (t["type"] or "").split()[0])
    ot = {tkey(t, "o"): t for t in old_t["items"] if t["kind"] == "transition"}
    nt = {tkey(t, "n"): t for t in new_t["items"] if t["kind"] == "transition"}
    trans_changes = []
    for key in sorted(set(ot) | set(nt), key=str):
        a, b = ot.get(key), nt.get(key)
        if a and b and (a["rec_out"] - a["rec_in"]) != (b["rec_out"] - b["rec_in"]):
            trans_changes.append({"between": [key[0], key[1]], "change": "length", "from": a["rec_out"] - a["rec_in"], "to": b["rec_out"] - b["rec_in"]})
        elif a and not b:
            trans_changes.append({"between": [key[0], key[1]], "change": "removed", "length": a["rec_out"] - a["rec_in"]})
        elif b and not a:
            trans_changes.append({"between": [key[0], key[1]], "change": "added", "length": b["rec_out"] - b["rec_in"]})
    lines = []
    for r in rows:
        if r["status"] == "unchanged":
            continue
        bits = ", ".join(r["flags"])
        d = r["detail"]
        extra = []
        if "length_change_frames" in d:
            extra.append(f"{d['length_change_frames']:+d} frames")
        if "rec_in_shift" in d:
            extra.append(f"starts {d['rec_in_shift']:+d}")
        if "speed" in d:
            extra.append(f"speed {d['speed']['from']:g}x to {d['speed']['to']:g}x")
        lines.append(f"{r['id']}: {bits}" + (f" ({'; '.join(extra)})" if extra else ""))
    dur_old = old_cut.get("duration") or max((c["rec_out"] for c in old), default=0)
    dur_new = new_cut.get("duration") or max((c["rec_out"] for c in new), default=0)
    if not rows:
        findings.append(finding("WARN", "no-clips", "neither cut has clips on the chosen track"))
    return {"tool": TOOL, "command": "diff", "status": status_of(findings), "old": old_cut["cut_id"], "new": new_cut["cut_id"], "track": new_t["name"],
            "fps": new_cut["fps"], "duration_old": dur_old, "duration_new": dur_new, "duration_change": dur_new - dur_old, "counts": counts,
            "changes": rows, "transitions": trans_changes, "summary_lines": lines, "findings": findings,
            "interpretation_boundary": "Matching by media and source overlap is a proposal for shots without a stable id; check the 'matched_by' column for those before migrating work."}


def po_rec_between(item: dict, lo: int, hi: int) -> bool:
    return item["rec_in"] >= lo and item["rec_out"] <= hi


def write_change_csv(rep: dict, path) -> None:
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["id", "old_id", "status", "flags", "old_rec_in", "old_rec_out", "new_rec_in", "new_rec_out", "old_tc", "new_tc", "length_change", "rec_in_shift", "head_source_frames", "tail_source_frames", "speed_from", "speed_to", "matched_by"])
    for r in rep["changes"]:
        d = r["detail"]
        w.writerow([r["id"], r["old_id"], r["status"], "|".join(r["flags"]),
                    r["old"]["rec_in"] if r["old"] else "", r["old"]["rec_out"] if r["old"] else "",
                    r["new"]["rec_in"] if r["new"] else "", r["new"]["rec_out"] if r["new"] else "", r["old_tc"] or "", r["new_tc"] or "",
                    d.get("length_change_frames", ""), d.get("rec_in_shift", ""), d.get("head_source_frames", ""), d.get("tail_source_frames", ""),
                    d.get("speed", {}).get("from", ""), d.get("speed", {}).get("to", ""), r["matched_by"] or ""])
    write_text_atomic(path, buf.getvalue())


# ---------------------------------------------------------------------------------------------
# Cue migration
# ---------------------------------------------------------------------------------------------

def rec_to_src(c: dict, f: Fraction, rate: Fraction) -> Fraction:
    return c["src_in"] + (f - c["rec_in"]) * Fraction(c.get("speed", 1.0)).limit_denominator(100000) * parse_rate(c.get("src_fps", "24")) / rate


def src_to_rec(c: dict, s: Fraction, rate: Fraction) -> Fraction:
    sp = Fraction(c.get("speed", 1.0)).limit_denominator(100000)
    if sp == 0:
        return Fraction(c["rec_in"])
    return c["rec_in"] + (s - c["src_in"]) * rate / (sp * parse_rate(c.get("src_fps", "24")))


def migrate_cues(old_cut: dict, new_cut: dict, cues: list[dict], track: str | None = None, mode: str = "auto") -> dict:
    d = diff_cuts(old_cut, new_cut, track, mode)
    rate = parse_rate(new_cut["fps"])
    drop = bool(new_cut.get("drop_frame"))
    old_t, new_t = pick_track(old_cut, track), pick_track(new_cut, track)
    old, new = clips_of(old_t), clips_of(new_t)
    pairs, removed, inserted, replaced = match_clips(old, new, mode)
    to_new = {id(o): n for o, n, _ in pairs}
    replaced_old = {id(o) for o, _ in replaced}
    findings: list[dict] = []
    out = []
    for cue in cues:
        cid = cue["id"]
        if "rec_in" in cue:
            a, b = Fraction(cue["rec_in"]), Fraction(cue["rec_out"])
        else:
            from _narrative_io import tc_to_frames
            a = Fraction(tc_to_frames(cue["tc_in"], rate, drop) - old_cut["start_frame"])
            b = Fraction(tc_to_frames(cue["tc_out"], rate, drop) - old_cut["start_frame"])
        if b <= a:
            raise InputError(f"cue {cid}: out must be after in")
        # which old clips does the cue sit on
        covering = [c for c in old if c["rec_in"] < b and c["rec_out"] > a]
        if cue.get("shot"):
            named = [c for c in old if c["id"] == cue["shot"]]
            if not named:
                out.append({"id": cid, "status": "orphaned", "old": [int(a), int(b)], "new": None, "note": f"shot {cue['shot']} is not in the old cut"})
                findings.append(finding("FAIL", "cue-unknown-shot", f"cue {cid}: shot {cue['shot']} is not in the old cut", "Correct the shot id."))
                continue
            covering = [c for c in covering if c["id"] == cue["shot"]] or named
        if not covering:
            out.append({"id": cid, "status": "orphaned", "old": [int(a), int(b)], "new": None, "note": "the cue sits on no clip of the old track"})
            findings.append(finding("FAIL", "cue-on-nothing", f"cue {cid} sits on a gap in the old cut", "Attach it to a shot or give it a record range on a clip."))
            continue
        segments = []
        notes = []
        statuses = set()
        for c in covering:
            lo, hi = max(a, Fraction(c["rec_in"])), min(b, Fraction(c["rec_out"]))
            if id(c) in replaced_old or id(c) not in to_new:
                statuses.add("orphaned")
                notes.append(f"shot {c['id']} was {'replaced' if id(c) in replaced_old else 'removed'}")
                continue
            n = to_new[id(c)]
            s_lo, s_hi = rec_to_src(c, lo, rate), rec_to_src(c, hi, rate)
            keep_lo, keep_hi = max(s_lo, Fraction(n["src_in"])), min(s_hi, Fraction(n["src_out"]))
            if keep_hi <= keep_lo:
                statuses.add("lost")
                notes.append(f"its source frames {float(s_lo):.0f}..{float(s_hi):.0f} of {c['id']} are no longer in the shot")
                continue
            if keep_lo > s_lo or keep_hi < s_hi:
                statuses.add("clipped")
                notes.append(f"{float(keep_lo - s_lo):.0f} source frame(s) cut from the head and {float(s_hi - keep_hi):.0f} from the tail")
            nlo, nhi = src_to_rec(n, keep_lo, rate), src_to_rec(n, keep_hi, rate)
            if abs(n.get("speed", 1.0) - c.get("speed", 1.0)) > 1e-4:
                statuses.add("rescaled")
                notes.append(f"shot {c['id']} was retimed {c.get('speed', 1.0):g}x to {n.get('speed', 1.0):g}x; the cue's length scales with it")
            segments.append((nlo, nhi, n["id"]))
        if not segments:
            status = "orphaned" if "orphaned" in statuses else "lost"
            out.append({"id": cid, "status": status, "old": [int(a), int(b)], "new": None, "note": "; ".join(notes)})
            findings.append(finding("FAIL", f"cue-{status}", f"cue {cid}: {'; '.join(notes)}", "Reassign, rebuild or retire this cue by hand."))
            continue
        segments.sort()
        merged = [list(segments[0])]
        for s in segments[1:]:
            if s[0] <= merged[-1][1] + 0:
                merged[-1][1] = max(merged[-1][1], s[1])
            else:
                merged.append(list(s))
        exact = all(x[0].denominator == 1 and x[1].denominator == 1 for x in merged)
        if not exact:
            notes.append("range rounded to whole frames")
        new_ranges = [[int((x[0] + Fraction(1, 2)).__floor__()), int((x[1] + Fraction(1, 2)).__floor__())] for x in merged]
        if len(new_ranges) > 1:
            statuses.add("split")
            notes.append(f"the cue now spans {len(new_ranges)} separate ranges")
        if not statuses:
            statuses.add("kept" if new_ranges == [[int(a), int(b)]] else "moved")
        rank = ["orphaned", "lost", "split", "clipped", "rescaled", "moved", "kept"]
        status = next(s for s in rank if s in statuses)
        out.append({"id": cid, "kind": cue.get("kind", ""), "shot": [x[2] for x in merged], "status": status, "old": [int(a), int(b)], "new": new_ranges,
                    "new_tc": [[frames_to_tc(new_cut["start_frame"] + r[0], rate, drop), frames_to_tc(new_cut["start_frame"] + r[1], rate, drop)] for r in new_ranges],
                    "shift_frames": new_ranges[0][0] - int(a), "note": "; ".join(notes)})
        if status in ("clipped", "split"):
            findings.append(finding("WARN", f"cue-{status}", f"cue {cid}: {'; '.join(notes)}", "Check the cue against the new picture; its motion may need reshaping."))
        elif status == "rescaled":
            findings.append(finding("WARN", "cue-rescaled", f"cue {cid}: {'; '.join(notes)}", "Re-time any motion inside the cue by hand; only its range was rescaled."))
    counts: dict[str, int] = {}
    for r in out:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"tool": TOOL, "command": "migrate", "status": status_of(findings), "old": old_cut["cut_id"], "new": new_cut["cut_id"], "fps": new_cut["fps"],
            "counts": counts, "cues": out, "findings": findings,
            "interpretation_boundary": "Cue ranges follow the picture's source frames. The motion inside a cue is not retimed or reshaped; review each moved, clipped, split or rescaled cue against the new cut."}


def self_test() -> int:
    def clip(i, rec_in, rec_out, src_in, src_out, media=None, speed=1.0):
        return {"kind": "clip", "id": i, "id_source": "name", "name": i, "media": media or i, "reel": "", "rec_in": rec_in, "rec_out": rec_out, "src_in": src_in, "src_out": src_out,
                "src_fps": "24", "speed": speed, "available_in": None, "available_out": None}
    def cut(cid, items):
        return {"cut_id": cid, "title": "", "source_format": "json", "fps": "24", "drop_frame": False, "start_tc": "01:00:00:00", "start_frame": 86400,
                "duration": max(c["rec_out"] for c in items), "tracks": [{"name": "V1", "kind": "video", "items": items}], "markers": [], "notes": []}
    old = cut("v1", [clip("A", 0, 48, 100, 148), clip("B", 48, 120, 0, 72), clip("C", 120, 168, 500, 548), clip("D", 168, 216, 900, 948),
                     clip("F", 216, 240, 3000, 3024), clip("G", 240, 288, 7000, 7048, media="g1")])
    new = cut("v2", [clip("A", 0, 40, 100, 140), clip("N", 40, 60, 40, 60), clip("B", 60, 126, 6, 72), clip("C", 126, 150, 500, 548, speed=2.0),
                     clip("D", 150, 198, 900, 948), clip("G2", 198, 246, 7000, 7048, media="g2")])
    d = diff_cuts(old, new)
    by = {r["id"]: r for r in d["changes"]}
    assert by["A"]["flags"] == ["tail_trimmed"], by["A"]
    assert by["N"]["status"] == "inserted" and by["F"]["status"] == "removed" and by["G2"]["status"] == "replaced"
    assert set(by["B"]["flags"]) == {"head_trimmed", "moved"}, by["B"]["flags"]
    assert set(by["C"]["flags"]) == {"retimed", "rippled"}, by["C"]["flags"]
    assert by["D"]["flags"] == ["rippled"] and by["D"]["detail"]["rec_in_shift"] == -18, by["D"]
    assert d["duration_change"] == 246 - 288
    cues = [{"id": "K1", "shot": "B", "rec_in": 60, "rec_out": 72}, {"id": "K2", "shot": "B", "rec_in": 48, "rec_out": 54},
            {"id": "K3", "rec_in": 132, "rec_out": 144}, {"id": "K4", "shot": "F", "rec_in": 220, "rec_out": 230},
            {"id": "K5", "shot": "A", "rec_in": 40, "rec_out": 48}, {"id": "K6", "shot": "A", "rec_in": 30, "rec_out": 44},
            {"id": "K7", "shot": "D", "rec_in": 170, "rec_out": 180}]
    m = migrate_cues(old, new, cues)
    r = {c["id"]: c for c in m["cues"]}
    assert r["K1"]["new"] == [[66, 78]] and r["K1"]["status"] == "moved", r["K1"]
    assert r["K2"]["status"] == "lost" and r["K5"]["status"] == "lost" and r["K4"]["status"] == "orphaned"
    assert r["K3"]["new"] == [[132, 138]] and r["K3"]["status"] == "rescaled", r["K3"]
    assert r["K6"]["new"] == [[30, 40]] and r["K6"]["status"] == "clipped", r["K6"]
    assert r["K7"]["new"] == [[152, 162]], r["K7"]
    assert m["status"] == "FAIL"
    # identical cuts: nothing changes and every cue keeps its range
    same = migrate_cues(old, json.loads(json.dumps(old)), cues[:1] + cues[5:])
    assert all(c["status"] == "kept" for c in same["cues"]), same["cues"]
    assert diff_cuts(old, json.loads(json.dumps(old)))["counts"] == {"unchanged": 6}
    # id match beats media match: a shot with the same id but new media is a replacement, not a trim
    new2 = json.loads(json.dumps(old))
    new2["tracks"][0]["items"][0]["media"] = "other"
    assert {r["id"]: r["status"] for r in diff_cuts(old, new2)["changes"]}["A"] == "replaced"
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["trim, move, ripple, retime, insert, remove, replace", "cue clip, lose, orphan, rescale, split",
                                                                  "identity on identical cuts", "same id new media is a replacement"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the embedded old/new cut and cue fixtures")
    sub = ap.add_subparsers(dest="cmd")
    for name, helptext in (("diff", "report what changed between two cuts"), ("migrate", "map cues onto the new cut")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("old")
        p.add_argument("new")
        p.add_argument("--fps", help="sequence rate for EDL inputs")
        p.add_argument("--start-tc", help="EDL start timecode (default: earliest record-in of each file)")
        p.add_argument("--drop", action="store_true")
        p.add_argument("--track", help="track name to compare (default: first video track)")
        p.add_argument("--match", choices=["auto", "id", "media"], default="auto", help="auto: ids when both cuts have unique ids, then media and source overlap")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true")
        if name == "diff":
            p.add_argument("--csv", help="write the change list as CSV")
        else:
            p.add_argument("--cues", required=True, help="JSON file: {\"cues\": [{\"id\", \"shot\", \"rec_in\", \"rec_out\"}]}; tc_in and tc_out may replace the frame fields")
            p.add_argument("--write-cues", help="write the migrated cues (new ranges) as JSON in the same shape")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    if not a.cmd:
        ap.error("choose diff or migrate, or --self-test")

    def run() -> int:
        old = load_cut(a.old, a.fps, a.start_tc, a.drop or None)
        new = load_cut(a.new, a.fps, a.start_tc, a.drop or None)
        require_valid(old, "cut-list.schema.json")
        require_valid(new, "cut-list.schema.json")
        if a.cmd == "diff":
            rep = diff_cuts(old, new, a.track, a.match)
            if a.csv:
                guard_output(a.csv, a.force, [a.old, a.new])
                write_change_csv(rep, guard_output(a.csv, a.force, [a.old, a.new]))
        else:
            data = load_json(a.cues)
            require_valid(data, "owned-cues.schema.json")
            rep = migrate_cues(old, new, data["cues"], a.track, a.match)
            if a.write_cues:
                outp = guard_output(a.write_cues, a.force, [a.old, a.new, a.cues])
                moved = []
                for c in rep["cues"]:
                    if c.get("new"):
                        for k, rng in enumerate(c["new"]):
                            moved.append({"id": c["id"] if k == 0 else f"{c['id']}.{k + 1}", "kind": c.get("kind", ""), "shot": c["shot"][min(k, len(c["shot"]) - 1)],
                                          "rec_in": rng[0], "rec_out": rng[1]})
                write_text_atomic(outp, json.dumps({"cues": moved}, indent=2) + "\n")
        emit(rep, a.output, a.force, [a.old, a.new])
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
