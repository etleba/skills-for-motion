#!/usr/bin/env python3
"""Exposure sheets (x-sheets) that drive real frame sequences: check them, render them to frames, read them back
from rendered frames, and retime them without losing holds and accents.

Subcommands:
  check    expand every column to a drawing per frame (frames count from 1) and report its exposure runs,
           cadence (how much is on ones, twos, threes and longer holds), new drawings per second, blank frames
           and overruns against the shot length, how many columns show at once, accents or sync marks that fall
           inside a hold instead of on a new drawing, drawings named but missing or never used, and, where
           cells give a tracked point's position, the step per drawing change against max_step_px (a large
           move on a long exposure strobes).
  render   composite the columns frame by frame, first column at the bottom: each cell's drawing at the column
           offset plus its move (interpolated per frame, stepped on move_on frames), with opacity, normal or
           multiply blending, over the canvas background. Writes frame_0001.png onwards, or with --unique one
           image per distinct composite, and always a motion.frames/v1 manifest.json with each image's duration.
  read     rebuild an exposure sheet from rendered frames by finding runs of frames identical to the first of the
           run (or, with --tolerance, within that many 8-bit levels on its worst 16 px tile, so a small moving part
           still starts a new drawing); with --against SHEET, list every frame where the delivered timing differs
           from the authored one (twos lost to an encoder, a dropped or doubled frame).
  retime   carry a sheet to another frame rate (--fps) or speed (--factor), keeping each exposure's time by
           cumulative rounding so locked marks stay within half a frame of their time; or build a reversed or
           ping-pong cycle (--reverse, --pingpong) without doubling the turnaround drawings.

Usage:
  exposure_sheet.py check SHEET.json [--output report.json] [--force]
  exposure_sheet.py render SHEET.json --out-dir frames/ [--unique] [--space encoded|linear] [--bits 8|16] [--force]
  exposure_sheet.py read --frames frames/ [--fps 24] [--tolerance 0] [--against SHEET.json] [--sheet-out s.json]
  exposure_sheet.py retime SHEET.json --sheet-out new.json (--fps 30 | --factor 1.25 | --reverse | --pingpong)
  exposure_sheet.py --self-test
SHEET follows assets/exposure-sheet.schema.json and is checked against it before use. Requires numpy; render
and read need Pillow (and scipy for fractional moves).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _fbf_ops as ops  # noqa: E402
from _fbf_io import (dumps, emit_json, fail_report, finding, finite, list_frames, load_json, output_folder,  # noqa: E402
                     overall, parse_hex, read_image, sha256, write_image, write_text)
from _schema_check import require_valid  # noqa: E402

TOOL = "exposure_sheet"
FRAMES_CONTRACT = "motion.frames/v1"


# ---------------------------------------------------------------- sheet model
def normalise(sheet):
    """Validate against the schema and return the sheet with drawing_list turned into one column."""
    require_valid(sheet, "exposure-sheet.schema.json")
    sheet = json.loads(json.dumps(sheet))
    if "drawing_list" in sheet:
        hold = int(sheet.get("default_hold", 2))
        cells = [{"drawing": d["id"], "frames": int(d.get("hold", hold)), **({"note": d["note"]} if "note" in d else {})}
                 for d in sheet["drawing_list"]]
        sheet.setdefault("columns", []).insert(0, {"name": "drawings", "cells": cells})
        del sheet["drawing_list"]
    names = [c["name"] for c in sheet["columns"]]
    if len(set(names)) != len(names):
        raise ValueError("column names must be unique")
    return sheet


def expand(column):
    """Drawing id (or None) for every frame of a column, frame 1 first."""
    out = []
    for cell in column["cells"]:
        out += [cell.get("drawing")] * int(cell["frames"])
    return out


def runs_of(per_frame):
    """[(drawing, first frame, last frame, length)] for consecutive equal entries, frames from 1."""
    runs, start = [], 0
    for i in range(1, len(per_frame) + 1):
        if i == len(per_frame) or per_frame[i] != per_frame[start]:
            runs.append((per_frame[start], start + 1, i, i - start))
            start = i
    return runs


def cadence(runs):
    """Frames spent on ones, twos, threes and longer holds, over drawn (non-blank) exposures."""
    tally = Counter()
    for drawing, _, _, length in runs:
        if drawing is None:
            continue
        tally["ones" if length == 1 else "twos" if length == 2 else "threes" if length == 3
              else "fours_to_eights" if length <= 8 else "holds_over_8"] += length
    total = sum(tally.values())
    return {k: {"frames": v, "share": round(v / total, 3)} for k, v in sorted(tally.items())} if total else {}


def move_at(column, frame):
    """Column offset plus move at a frame: linear between keys, held outside them, stepped on move_on."""
    base = column.get("offset", [0, 0])
    keys = sorted(column.get("move", []), key=lambda k: k["frame"])
    if not keys:
        return float(base[0]), float(base[1])
    step = int(column.get("move_on", 1))
    f = keys[0]["frame"] + ((frame - keys[0]["frame"]) // step) * step if frame >= keys[0]["frame"] else frame
    if f <= keys[0]["frame"]:
        x, y = keys[0]["x"], keys[0]["y"]
    elif f >= keys[-1]["frame"]:
        x, y = keys[-1]["x"], keys[-1]["y"]
    else:
        for a, b in zip(keys, keys[1:]):
            if a["frame"] <= f <= b["frame"]:
                t = (f - a["frame"]) / max(b["frame"] - a["frame"], 1)
                x, y = a["x"] + t * (b["x"] - a["x"]), a["y"] + t * (b["y"] - a["y"])
                break
    return float(base[0]) + x, float(base[1]) + y


# ---------------------------------------------------------------- check
def check(sheet, base_dir=None):
    sheet = normalise(sheet)
    fps = float(sheet["fps"])
    declared = sheet.get("frames")
    findings, columns = [], []
    expanded = {c["name"]: expand(c) for c in sheet["columns"]}
    length = declared or max(len(v) for v in expanded.values())
    used = set()
    for column in sheet["columns"]:
        per_frame = expanded[column["name"]]
        runs = runs_of(per_frame)
        drawn = [r for r in runs if r[0] is not None]
        used |= {r[0] for r in drawn}
        blanks = [[r[1], r[2]] for r in runs if r[0] is None]
        row = {"name": column["name"], "frames": len(per_frame), "exposures": len(drawn),
               "distinct_drawings": len({r[0] for r in drawn}),
               "new_drawings_per_second": round(len(drawn) / (len(per_frame) / fps), 3) if per_frame else 0,
               "longest_hold_frames": max((r[3] for r in drawn), default=0),
               "cadence": cadence(runs), "blank_ranges": blanks,
               "runs": [{"drawing": r[0], "from": r[1], "to": r[2], "frames": r[3]} for r in runs]}
        if len(per_frame) < length:
            row["uncovered_ranges"] = [[len(per_frame) + 1, length]]
            findings.append(finding("WARN", "column-short", f"column {column['name']} ends at frame {len(per_frame)} of "
                                    f"{length}: extend its last exposure or add a blank cell on purpose",
                                    column=column["name"], frames=len(per_frame), shot=length))
        if declared and len(per_frame) > declared:
            findings.append(finding("FAIL", "column-overruns", f"column {column['name']} runs to frame {len(per_frame)}, "
                                    f"past the {declared}-frame shot: trim it or change the shot length",
                                    column=column["name"]))
        steps = []
        positioned = [(c, i) for i, c in enumerate(column["cells"]) if c.get("drawing") and "position" in c]
        for (a, _), (b, _) in zip(positioned, positioned[1:]):
            d = math.hypot(b["position"][0] - a["position"][0], b["position"][1] - a["position"][1])
            steps.append({"from": a["drawing"], "to": b["drawing"], "step_px": round(d, 2),
                          "held_frames": int(a["frames"]), "px_per_frame": round(d / int(a["frames"]), 2)})
        if steps:
            row["spacing"] = steps
            limit = sheet.get("max_step_px")
            if limit:
                big = [s for s in steps if s["step_px"] > limit and s["held_frames"] >= 2]
                if big:
                    findings.append(finding("WARN", "strobing-step", f"{len(big)} drawing changes in {column['name']} move "
                                            f"more than {limit} px after an exposure of two or more frames: they will "
                                            "strobe. Add an inbetween, shoot that passage on ones, or add a smear or "
                                            "motion lines", column=column["name"], steps=big[:10]))
        columns.append(row)
    showing = [sum(1 for v in expanded.values() if i < len(v) and v[i] is not None) for i in range(length)]
    drawings = sheet.get("drawings", {})
    missing = sorted(d for d in used if drawings and d not in drawings)
    unused = sorted(d for d in drawings if d not in used)
    if missing:
        findings.append(finding("FAIL", "drawing-not-defined", "cells name drawings with no image in `drawings`: add "
                                "them or correct the ids", drawings=missing[:30]))
    if unused:
        findings.append(finding("WARN", "drawing-unused", "drawings are defined but never exposed; check for a "
                                "forgotten cell", drawings=unused[:30]))
    if base_dir is not None:
        absent = [d for d, p in drawings.items() if d in used and not (Path(base_dir) / p).is_file()]
        if absent:
            findings.append(finding("FAIL", "drawing-file-missing", "drawing files are missing on disk", drawings=absent[:30]))
    mark_rows = []
    for mark in sheet.get("marks", []):
        f = mark["frame"]
        cols = [mark["column"]] if mark.get("column") else list(expanded)
        changes = {c: (f <= len(expanded[c]) and (f == 1 or expanded[c][f - 1] != expanded[c][f - 2]))
                   for c in cols if c in expanded}
        row = {**mark, "time_s": round((f - 1) / fps, 4), "new_drawing_in": [c for c, v in changes.items() if v]}
        mark_rows.append(row)
        if f > length:
            findings.append(finding("FAIL", "mark-outside-shot", f"mark at frame {f} is past the shot", mark=mark))
        elif mark["kind"] in ("accent", "sync", "key") and not row["new_drawing_in"]:
            findings.append(finding("WARN", "mark-inside-hold", f"{mark['kind']} at frame {f} lands inside a hold in "
                                    f"{', '.join(cols)}: the change it marks has no new drawing. Start an exposure there "
                                    "or move the mark", mark=mark))
    report = {"tool": TOOL, "operation": "check", "fps": fps, "frames": length,
              "duration_s": round(length / fps, 4), "columns": columns, "marks": mark_rows,
              "columns_showing": {"peak": max(showing, default=0), "per_frame": showing},
              "findings": findings}
    if not findings:
        findings.append(finding("PASS", "sheet-consistent", "every column covers the shot, every drawing exists and "
                                "every locked or accent mark starts a new drawing"))
    report["status"] = overall(findings)
    return report


# ---------------------------------------------------------------- render
def _load_drawing(path, cache):
    if path not in cache:
        array, _ = read_image(path)
        colour, alpha = ops.rgb_of(array)
        cache[path] = (colour, np.ones(colour.shape[:2]) if alpha is None else alpha)
    return cache[path]


def render(sheet, base_dir, out_dir, unique=False, space="encoded", bits=8, force=False):
    sheet = normalise(sheet)
    rep = check(sheet, base_dir)
    if rep["status"] == "FAIL":
        raise ValueError("the sheet has FAIL findings; run check and fix them first: "
                         + "; ".join(f["message"] for f in rep["findings"] if f["status"] == "FAIL"))
    canvas = sheet.get("canvas", {})
    drawings = sheet.get("drawings", {})
    cache, sources = {}, []
    if "width" in canvas and "height" in canvas:
        h, w = int(canvas["height"]), int(canvas["width"])
    else:
        first = next(p for p in drawings.values())
        hh, ww = _load_drawing(str(Path(base_dir) / first), cache)[1].shape
        h, w = hh, ww
    bg_rgb, bg_a = parse_hex(canvas.get("background", "#ffffff"))
    length = rep["frames"]
    fps = float(sheet["fps"])
    expanded = {c["name"]: expand(c) for c in sheet["columns"]}
    out = output_folder(out_dir, force)
    frames, previous_key, written = [], None, 0
    for f in range(1, length + 1):
        state = []
        for column in sheet["columns"]:
            per = expanded[column["name"]]
            d = per[f - 1] if f <= len(per) else None
            state.append((column["name"], d, move_at(column, f) if d else None))
        key = hashlib.sha256(json.dumps(state).encode()).hexdigest()
        if unique and frames and key == previous_key:
            frames[-1]["frames"] += 1
            continue
        bg = np.ones((h, w, 3)) * np.asarray(bg_rgb)
        colour = ops.srgb_decode(bg) if space == "linear" else bg
        colour, alpha = ops.premultiply(colour, np.full((h, w), bg_a)), np.full((h, w), bg_a)
        for column, (_, d, pos) in zip(sheet["columns"], state):
            if d is None:
                continue
            path = str(Path(base_dir) / drawings[d])
            sources.append(path)
            dc, da = _load_drawing(path, cache)
            lc, la = ops.shift_layer(dc, da, (h, w), pos)
            if space == "linear":
                lc = ops.srgb_decode(lc)
            la = la * float(column.get("opacity", 1.0))
            if column.get("blend", "normal") == "multiply":
                # ink or paint on paper: the layer darkens what is beneath in proportion to its coverage
                base_straight = ops.unpremultiply(colour, alpha)
                mixed = base_straight * (1 - la[..., None] + la[..., None] * lc)
                colour = ops.premultiply(mixed, alpha)
            else:
                colour, alpha = ops.over(ops.premultiply(lc, la), la, colour, alpha)
        straight = ops.unpremultiply(colour, alpha)
        if space == "linear":
            straight = ops.srgb_encode(np.clip(straight, 0, 1))
        image = np.concatenate([straight, alpha[..., None]], -1) if bg_a < 1 else straight
        name = f"frame_{f:04d}.png"
        write_image(out / name, image, bits=bits, force=force)
        written += 1
        frames.append({"path": name, "frames": 1, "first_frame": f})
        previous_key = key
    rows, elapsed = [], 0
    for r in frames:
        # cumulative rounding: each image ends at the microsecond nearest its true end, so the total is exact
        start_us = int(round(elapsed * 1e6 / fps))
        elapsed += r["frames"]
        rows.append({"path": r["path"], "duration_us": int(round(elapsed * 1e6 / fps)) - start_us,
                     "sha256": sha256(out / r["path"]), "bytes": (out / r["path"]).stat().st_size,
                     "sheet_frames": r["frames"], "first_frame": r["first_frame"]})
    manifest = {"contract": FRAMES_CONTRACT,
                "canvas": {"width": w, "height": h, "pixel_format": "rgba8" if bg_a < 1 else "rgb8",
                           "colour_space": "srgb", "alpha": "straight" if bg_a < 1 else "none"},
                "frames": rows, "total_duration_us": sum(r["duration_us"] for r in rows),
                "playback": {"iterations": "infinite"}, "summary": {"frame_count": len(rows),
                                                                    "bytes": sum(r["bytes"] for r in rows)},
                "fps": fps}
    write_text(out / "manifest.json", dumps(manifest), force=force)
    findings = [f for f in rep["findings"] if f["status"] == "WARN"]
    findings.append(finding("PASS", "rendered", f"{written} images for {length} sheet frames written with a manifest; "
                            "watch them at the sheet's frame rate"))
    return {"tool": TOOL, "operation": "render", "out_dir": str(out), "sheet_frames": length, "images_written": written,
            "unique": unique, "space": space, "bits": bits, "manifest": str(out / "manifest.json"),
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- read
def tile_difference(a, b, tile=16):
    """Largest mean absolute difference over tile x tile blocks, in 0..1 code values: a small part that changes
    counts in full, while noise spread over the frame (an encoder's, a scanner's) averages out inside each block."""
    d = np.abs(a - b)
    if d.ndim == 3:
        d = d.mean(axis=-1)
    rows, cols = np.arange(0, d.shape[0], tile), np.arange(0, d.shape[1], tile)
    sums = np.add.reduceat(np.add.reduceat(d, rows, axis=0), cols, axis=1)
    counts = np.outer(np.diff(np.append(rows, d.shape[0])), np.diff(np.append(cols, d.shape[1])))
    return float((sums / counts).max())


def read_frames(folder, pattern="*.png", fps=24.0, tolerance=0.0):
    """Runs of one drawing. Each frame is compared with the first frame of the current run, not its neighbour, so a
    slow change cannot pass from frame to frame into one long hold."""
    paths = list_frames(folder, pattern)
    ids, held, runs, shape = [], None, [], None
    for p in paths:
        array, _ = read_image(p)
        if shape is not None and array.shape != shape:
            raise ValueError(f"{p.name} is {array.shape[1]}x{array.shape[0]}; frames must share a size")
        shape = array.shape
        same = held is not None and tile_difference(array, held) * 255 <= tolerance
        if same:
            runs[-1]["frames"] += 1
        else:
            runs.append({"drawing": p.stem, "frames": 1, "file": p.name})
            held = array
    sheet = {"fps": fps, "frames": len(paths), "drawings": {r["drawing"]: r["file"] for r in runs},
             "columns": [{"name": "read", "cells": [{"drawing": r["drawing"], "frames": r["frames"]} for r in runs]}]}
    return sheet, runs


def compare_timing(authored, read_sheet):
    """Frames where the read-back sheet changes picture and the authored one does not, or the reverse. A column's
    move counts as a change, since a moving layer changes the picture even inside a held drawing."""
    a = normalise(authored)
    flat = [None] * max(len(expand(c)) for c in a["columns"])
    for c in a["columns"]:
        for i, d in enumerate(expand(c)):
            flat[i] = (flat[i] or ()) + ((c["name"], d, move_at(c, i + 1) if d else None),)
    a_changes = {i + 1 for i in range(len(flat)) if i == 0 or flat[i] != flat[i - 1]}
    r = expand(read_sheet["columns"][0])
    r_changes = {i + 1 for i in range(len(r)) if i == 0 or r[i] != r[i - 1]}
    return {"authored_frames": len(flat), "delivered_frames": len(r),
            "changes_missing_in_delivery": sorted(a_changes - r_changes)[:200],
            "changes_added_in_delivery": sorted(r_changes - a_changes)[:200]}


def cmd_read(args):
    sheet, runs = read_frames(args.frames, args.pattern, finite(args.fps, "fps", 1e-6), finite(args.tolerance, "tolerance", 0))
    col = sheet["columns"][0]
    findings = []
    report = {"tool": TOOL, "operation": "read", "frames": sheet["frames"], "exposures": len(runs),
              "cadence": cadence(runs_of(expand(col))), "runs": runs[:500]}
    if args.against:
        diff = compare_timing(load_json(args.against), sheet)
        report["against"] = diff
        if diff["authored_frames"] != diff["delivered_frames"]:
            findings.append(finding("FAIL", "length-changed", f"the delivery has {diff['delivered_frames']} frames, the sheet "
                                    f"{diff['authored_frames']}: a frame was dropped or doubled", **diff))
        elif diff["changes_missing_in_delivery"] or diff["changes_added_in_delivery"]:
            findings.append(finding("FAIL", "timing-changed", "drawing changes moved between the sheet and the delivered "
                                    "frames: the export did not keep the exposures; re-export without frame blending, "
                                    "duplicate removal or frame-rate conversion", **diff))
        else:
            findings.append(finding("PASS", "timing-kept", "every drawing change in the sheet is in the delivered frames"))
    if args.sheet_out:
        write_text(args.sheet_out, dumps(sheet), args.force, [args.against])
        report["sheet_out"] = str(args.sheet_out)
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- retime
def retime(sheet, fps=None, factor=None, reverse=False, pingpong=False, allow_drop=False):
    sheet = normalise(sheet)
    old_fps = float(sheet["fps"])
    changes = []
    if reverse or pingpong:
        if len(sheet["columns"]) != 1:
            raise ValueError("--reverse and --pingpong work on a single-column sheet; build each column's cycle separately")
        cells = sheet["columns"][0]["cells"]
        if pingpong:
            if len(cells) < 3:
                raise ValueError("a ping-pong cycle needs at least three exposures")
            # A B C D -> A B C D C B: the turnaround drawing D and the start A are not doubled, so the cycle
            # plays each extreme once per pass and loops back onto A.
            back = [dict(c) for c in reversed(cells[1:-1])]
            sheet["columns"][0]["cells"] = cells + back
            changes.append(f"ping-pong: {len(cells)} exposures + {len(back)} returning (endpoints not repeated)")
        else:
            sheet["columns"][0]["cells"] = list(reversed(cells))
            changes.append("reversed exposure order")
        sheet.pop("marks", None)
        sheet.pop("frames", None)
        return sheet, changes, []
    if (fps is None) == (factor is None):
        raise ValueError("give exactly one of --fps or --factor")
    new_fps = float(fps) if fps else old_fps
    scale = (new_fps / old_fps) if fps else float(factor)
    shifts = []
    for column in sheet["columns"]:
        t_old, t_new, cells = 0, 0, []
        for cell in column["cells"]:
            t_old += int(cell["frames"])
            target = round(t_old * scale)
            n = target - t_new
            if n < 1:
                if allow_drop:
                    changes.append(f"{column['name']}: dropped {cell.get('drawing')} (exposure shorter than a frame)")
                    continue
                n = 1
            cells.append({**cell, "frames": n})
            t_new += n
        column["cells"] = cells
    for mark in sheet.get("marks", []):
        exact = (mark["frame"] - 1) * scale + 1
        mark["frame"] = int(round(exact))
        shifts.append({"label": mark.get("label", mark["kind"]), "frame": mark["frame"],
                       "error_ms": round((mark["frame"] - exact) / new_fps * 1000, 2)})
    if "frames" in sheet:
        sheet["frames"] = max(len(expand(c)) for c in sheet["columns"])
    sheet["fps"] = new_fps
    return sheet, changes, shifts


def cmd_retime(args):
    src = load_json(args.sheet)
    sheet, changes, shifts = retime(src, args.fps, args.factor, args.reverse, args.pingpong, args.allow_drop)
    rep = check(sheet)
    write_text(args.sheet_out, dumps(sheet), args.force, [args.sheet])
    findings = [f for f in rep["findings"] if f["status"] != "PASS"]
    if any(abs(s["error_ms"]) > 1000 / (2 * sheet["fps"]) + 1e-6 for s in shifts):
        findings.append(finding("WARN", "mark-moved", "a mark moved by more than half a frame; check the hit"))
    if any("dropped" in c for c in changes):
        findings.append(finding("WARN", "drawings-dropped", "some drawings were dropped; watch the passage for a pop"))
    findings = findings or [finding("PASS", "retimed", "holds and marks carried over within half a frame")]
    return {"tool": TOOL, "operation": "retime", "sheet_out": str(args.sheet_out), "fps": sheet["fps"],
            "frames": rep["frames"], "changes": changes, "marks": shifts, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image, ImageDraw
    sheet = {"fps": 24, "frames": 12, "max_step_px": 20,
             "drawings": {"A": "a.png", "B": "b.png", "C": "c.png", "BG": "bg.png"},
             "columns": [
                 {"name": "bg", "cells": [{"drawing": "BG", "frames": 12}], "move": [{"frame": 1, "x": 0, "y": 0},
                                                                                     {"frame": 12, "x": -11, "y": 0}]},
                 {"name": "ball", "cells": [{"drawing": "A", "frames": 2, "position": [10, 20]},
                                            {"drawing": "B", "frames": 2, "position": [18, 20]},
                                            {"drawing": "C", "frames": 4, "position": [50, 20]},
                                            {"drawing": None, "frames": 4}]}],
             "marks": [{"frame": 5, "kind": "accent", "label": "hit"}, {"frame": 6, "kind": "sync", "label": "pop"}]}
    rep = check(sheet)
    codes = {f["code"] for f in rep["findings"]}
    ball = rep["columns"][1]
    assert ball["exposures"] == 3 and ball["cadence"]["twos"]["frames"] == 4, ball
    assert "strobing-step" in codes and "mark-inside-hold" in codes, codes
    assert ball["blank_ranges"] == [[9, 12]] and rep["columns_showing"]["peak"] == 2
    short = check({"fps": 12, "frames": 10, "drawing_list": [{"id": "x"}, {"id": "y", "hold": 3}]})
    assert {f["code"] for f in short["findings"]} == {"column-short"}, short["findings"]
    try:
        check({"fps": 12, "columns": [{"name": "a", "cells": [{"drawing": "x", "frames": 1.5}]}]})
        raise AssertionError("fractional exposure must be refused by the schema")
    except ValueError:
        pass
    over = check({"fps": 24, "frames": 3, "columns": [{"name": "a", "cells": [{"drawing": "x", "frames": 4}]}]})
    assert over["status"] == "FAIL"

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        paper = Image.new("RGB", (64, 48), (240, 235, 220))
        ImageDraw.Draw(paper).line([(0, 40), (63, 30)], fill=(150, 140, 120), width=2)
        paper.save(root / "bg.png")
        for name, x in (("a", 10), ("b", 18), ("c", 50)):
            im = Image.new("RGBA", (64, 48), (0, 0, 0, 0))
            ImageDraw.Draw(im).ellipse([x - 5, 15, x + 5, 25], fill=(20, 20, 30, 255))
            im.save(root / f"{name}.png")
        sheet_path = root / "sheet.json"
        sheet_path.write_text(json.dumps(sheet), encoding="utf-8")
        r = render(sheet, root, root / "out")
        assert r["images_written"] == 12
        manifest = json.loads((root / "out" / "manifest.json").read_text())
        assert len(manifest["frames"]) == 12 and manifest["total_duration_us"] == 500000
        f1 = np.asarray(Image.open(root / "out" / "frame_0001.png"))
        assert f1[20, 10].max() < 60 and f1[5, 5].min() > 200, (f1[20, 10], f1[5, 5])
        f10 = np.asarray(Image.open(root / "out" / "frame_0010.png"))
        assert f10[20, 50].min() > 150, "the ball is blank from frame 9"
        try:
            render(sheet, root, root / "out")
            raise AssertionError("a used output folder must not be written without --force")
        except FileExistsError:
            pass
        still = dict(sheet, columns=[sheet["columns"][1]], canvas={"width": 64, "height": 48, "background": "#ffffff"})
        u = render(still, root, root / "unique", unique=True)
        assert u["images_written"] == 4, u
        mu = json.loads((root / "unique" / "manifest.json").read_text())
        assert [row["sheet_frames"] for row in mu["frames"]] == [2, 2, 4, 4]
        # reading full frames back recovers the exposures; a drawing shown a frame early is caught
        render(still, root, root / "still_full")
        still_path = root / "still.json"
        still_path.write_text(json.dumps(still), encoding="utf-8")
        ns = argparse.Namespace(frames=str(root / "still_full"), pattern="frame_*.png", fps=24, tolerance=0,
                                against=str(still_path), sheet_out=None, force=False)
        back = cmd_read(ns)
        assert back["status"] == "PASS" and back["exposures"] == 4, back
        moving = cmd_read(argparse.Namespace(frames=str(root / "out"), pattern="frame_*.png", fps=24, tolerance=0,
                                             against=str(sheet_path), sheet_out=None, force=False))
        assert moving["status"] == "PASS", moving["findings"]
        bad = root / "bad"
        bad.mkdir()
        for i, p in enumerate(sorted((root / "still_full").glob("frame_*.png"))):
            source = root / "still_full" / "frame_0005.png" if i == 3 else p
            (bad / f"f_{i + 1:04d}.png").write_bytes(source.read_bytes())
        ns.frames, ns.pattern = str(bad), "f_*.png"
        wrong = cmd_read(ns)
        diff = wrong["against"]
        assert wrong["status"] == "FAIL" and diff["changes_added_in_delivery"] == [4], diff
        assert diff["changes_missing_in_delivery"] == [5], diff
        # with a tolerance, a small part moving on every frame still reads on ones and a slow fade does not chain
        (root / "dot").mkdir()
        (root / "fade").mkdir()
        yy, xx = np.mgrid[0:90, 0:160]
        for i in range(12):
            f = np.full((90, 160, 3), 200, np.uint8)
            f[(xx - (20 + 6 * i)) ** 2 + (yy - 45) ** 2 < 36] = 30
            Image.fromarray(f).save(root / "dot" / f"f_{i:04d}.png")
            Image.fromarray(np.full((90, 160, 3), 100 + i, np.uint8)).save(root / "fade" / f"f_{i:04d}.png")
        _, dot_runs = read_frames(root / "dot", "f_*.png", 24, tolerance=2)
        _, fade_runs = read_frames(root / "fade", "f_*.png", 24, tolerance=2)
        assert len(dot_runs) == 12 and max(r["frames"] for r in fade_runs) == 3, (dot_runs, fade_runs)
    # retime 24 -> 30 keeps total time and marks within half a frame; ping-pong does not double ends
    rt, _, shifts = retime(sheet, fps=30)
    assert max(len(expand(c)) for c in rt["columns"]) == 15 and all(abs(s["error_ms"]) <= 16.7 for s in shifts)
    pp, _, _ = retime({"fps": 12, "drawing_list": [{"id": "a"}, {"id": "b"}, {"id": "c"}, {"id": "d"}]}, pingpong=True)
    assert [c["drawing"] for c in pp["columns"][0]["cells"]] == ["a", "b", "c", "d", "c", "b"]
    return {"tool": TOOL, "self_test": "PASS", "checks": ["cadence", "strobing step", "mark in hold", "schema refusal",
                                                          "render with move", "unique holds", "read back", "doubled frame",
                                                          "tolerance keeps small moves and slow fades",
                                                          "retime 24 to 30", "ping-pong"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("check", help="expand and check a sheet")
    p.add_argument("sheet")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("render", help="render a sheet to frames and a manifest")
    p.add_argument("sheet")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--unique", action="store_true", help="one image per distinct composite, durations in the manifest")
    p.add_argument("--space", choices=("encoded", "linear"), default="encoded",
                   help="blend sRGB code values as drawing apps do (default) or linear light")
    p.add_argument("--bits", type=int, choices=(8, 16), default=8)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("read", help="rebuild exposures from rendered frames")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--tolerance", type=float, default=0.0, help="largest mean absolute difference (8-bit levels) over any 16 px tile, against the first frame of the run, still counted as the same drawing; for decoded or scanned frames")
    p.add_argument("--against", help="authored sheet to compare the delivered timing with")
    p.add_argument("--sheet-out")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("retime", help="carry a sheet to another rate or speed, or build a reversed or ping-pong cycle")
    p.add_argument("sheet")
    p.add_argument("--sheet-out", required=True)
    p.add_argument("--fps", type=float)
    p.add_argument("--factor", type=float)
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--pingpong", action="store_true")
    p.add_argument("--allow-drop", action="store_true", help="drop exposures that round to no frames instead of keeping one")
    p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose check, render, read or retime, or --self-test")
    try:
        if args.cmd == "check":
            report = check(load_json(args.sheet), Path(args.sheet).resolve().parent)
            emit_json(report, args.output, args.force, [args.sheet])
        elif args.cmd == "render":
            report = render(load_json(args.sheet), Path(args.sheet).resolve().parent, args.out_dir, args.unique,
                            args.space, args.bits, args.force)
            emit_json(report)
        elif args.cmd == "read":
            report = cmd_read(args)
            emit_json(report)
        else:
            report = cmd_retime(args)
            emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
