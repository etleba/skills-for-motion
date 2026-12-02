#!/usr/bin/env python3
"""Build a low-cost animatic from real frames, with an exposure sheet and a labelled strip, and check the
time base, the holds and how far a drawn sequence has drifted from its keys.

Subcommands:
  build  from beats (assets/animatic.schema.json): each beat is a still, a short sequence, an animated image or a
         text card, with a hold in seconds or frames, a role, a locked flag and an optional sound cue. Writes the
         animatic as frames and a GIF at the stated frame rate, a strip (one cell per beat with its timecode,
         length, role and lock state, and a timeline bar with the cues), and an exposure sheet (every frame and
         the beat and source frame it shows). It reports:
           - holds rounded to whole frames, the error per beat and the cumulative drift at the stated rate, and
             beat boundaries that fall between frames at a different editorial rate;
           - beats shorter than their own `min_hold_s`, and sequences cut or held to fit their hold;
           - the total against `target_s`;
           - the contract: locked beats with their frame ranges (event order and approximate duration approved)
             against provisional beats, whose micro-timing is not to be copied downstream;
           - sound cues with their offset from the beat they belong to, in frames.
         `alternates` re-times one beat and renders the whole animatic again for each alternative, so a disputed
         beat is compared as moving pictures side by side (alternates.png) instead of argued.
  gap    for before and after views of a cut-away action: how much of the frame changed, how much is shared
         (the anchors the viewer has to hold on to), how well the edge structure matches, and how far the
         subject moved and scaled. It describes how much the viewer must infer; whether the gap reads is
         decided by showing it to someone.
  drift  for a sequence drawn straight ahead against key drawings placed at known frames: at each key, the
         overlap of the subject, its offset and scale change, accumulated along the sequence, so a drifting
         shape or timing is caught before the next key.

Usage:
  animatic_strip.py build --input animatic.json --out-dir frames/ [--gif a.gif] [--strip s.png] [--exposure e.json] [--force]
  animatic_strip.py gap --pair before.png=after.png [--pair ...] [--sheet g.png] [--output g.json]
  animatic_strip.py drift --sequence frames/ --key 0=k0.png --key 12=k12.png [--max-offset 0.03] [--min-overlap 0.85]
  animatic_strip.py --self-test
Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import (clean, contact_sheet, emit_json, finding, load_json, load_sequence, luma, missing, not_run, overall,  # noqa: E402
                     parse_colour, read_image, sequence_digest, to_uint8, write_frames, write_gif, write_png, write_text)
from _schema_check import require_valid  # noqa: E402

TOOL = "animatic_strip"
ROLE_COLOUR = {"focal": (230, 120, 60), "supporting": (90, 160, 220), "anchor": (120, 200, 120), "ambient": (150, 150, 170),
               "reading": (220, 200, 90), None: (110, 110, 120)}


def timecode(frame, fps):
    f = int(round(fps))
    s, ff = divmod(frame, f)
    return f"{s // 3600:02d}:{(s // 60) % 60:02d}:{s % 60:02d}:{ff:02d}"


def fit_frame(frame, size):
    import numpy as np
    from PIL import Image
    h, w = frame.shape[:2]
    if (w, h) == tuple(size):
        return frame
    scale = min(size[0] / w, size[1] / h)
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    resized = np.asarray(Image.fromarray(to_uint8(frame)).resize((nw, nh), Image.LANCZOS), dtype=np.float64) / 255.0
    out = np.zeros((size[1], size[0], 3))
    y0, x0 = (size[1] - nh) // 2, (size[0] - nw) // 2
    out[y0:y0 + nh, x0:x0 + nw] = resized
    return out


def card_frame(text, colour, size):
    import numpy as np
    from PIL import Image, ImageDraw
    from _exp_io import _font
    img = Image.new("RGB", tuple(size), tuple(int(c * 255) for c in colour))
    d = ImageDraw.Draw(img)
    font = _font(max(10, size[1] // 8))
    lines = str(text).split("\n")
    y = size[1] // 2 - (len(lines) * font.size) // 2 if hasattr(font, "size") else size[1] // 2 - 8
    for line in lines:
        w = d.textlength(line, font=font)
        d.text(((size[0] - w) / 2, y), line, fill=(240, 240, 240), font=font)
        y += (font.size if hasattr(font, "size") else 14) + 2
    return np.asarray(img, dtype=np.float64) / 255.0


def beat_frames(beat, size, fps, base_dir):
    """Source frames for one beat: (list of frames, native frame rate or None for a still, kind)."""
    src = beat["source"]
    if isinstance(src, dict):
        colour = parse_colour(src.get("colour", "#222")) if src.get("colour") else (0.13, 0.13, 0.15)
        return [card_frame(src["card"], colour, size)], None, "card"
    path = Path(src)
    if not path.is_absolute():
        path = base_dir / path
    seq = load_sequence(path, fps)
    frames = [fit_frame(f, size) for f in seq.frames]
    return frames, (seq.fps if len(frames) > 1 else None), ("sequence" if len(frames) > 1 else "still")


def plan(spec, base_dir, hold_override=None):
    """Resolve every beat to frames and build the exposure list. Returns (frames, exposure, rows, findings, size)."""
    fps = float(spec["fps"])
    findings, rows, frames_out, exposure = [], [], [], []
    first = None
    size = tuple(spec["size"]) if spec.get("size") else None
    cum_drift = 0.0
    cursor = 0
    for beat in spec["beats"]:
        if size is None:
            src = beat["source"]
            if isinstance(src, str):
                p = Path(src) if Path(src).is_absolute() else base_dir / src
                seq = load_sequence(p, fps, max_frames=1)
                size = seq.size
        if size is None:
            size = (320, 180)
    for beat in spec["beats"]:
        frames, native, kind = beat_frames(beat, size, fps, base_dir)
        hold = (hold_override or {}).get(beat["id"], beat.get("hold_s"))
        if beat.get("frames") and hold is None:
            n = int(beat["frames"])
            hold_s = n / fps
        elif hold is None:
            n = max(1, int(round(len(frames) / native * fps))) if native else int(round(fps))
            hold_s = n / fps
            if kind in ("still", "card"):
                findings.append(finding("WARN", "default-hold", f"beat {beat['id']} has no hold; one second was assumed", beat=beat["id"]))
        else:
            n = max(1, int(round(hold * fps)))
            hold_s = hold
        err = n / fps - hold_s
        cum_drift += err
        row = {"id": beat["id"], "label": beat.get("label", ""), "role": beat.get("role"), "kind": kind, "start_frame": cursor,
               "end_frame": cursor + n, "frames": n, "start_s": cursor / fps, "length_s": n / fps, "requested_s": hold_s,
               "rounding_error_s": err, "cumulative_drift_s": cum_drift, "locked": bool(beat.get("locked")),
               "start_timecode": timecode(cursor, fps), "end_timecode": timecode(cursor + n, fps)}
        if beat.get("min_hold_s") and n / fps < beat["min_hold_s"] - 1e-9:
            findings.append(finding("WARN", "hold-too-short", f"beat {beat['id']} lasts {n / fps:.2f} s, below its own minimum "
                                    f"{beat['min_hold_s']} s: lengthen it or change what it has to show", beat=beat["id"]))
        if native:
            seq_len = len(frames) / native
            if seq_len > n / fps + 1e-9:
                findings.append(finding("WARN", "sequence-cut", f"beat {beat['id']}: the sequence runs {seq_len:.2f} s and is cut at "
                                        f"{n / fps:.2f} s", beat=beat["id"]))
            elif seq_len < n / fps - 1e-9:
                row["holds_last_frame_s"] = n / fps - seq_len
        for i in range(n):
            if native:
                idx = min(len(frames) - 1, int(math.floor(i / fps * native + 1e-9)))
            else:
                idx = 0
            frames_out.append(frames[idx])
            exposure.append({"frame": cursor + i, "beat": beat["id"], "source_frame": idx})
        row["thumb"] = frames[min(len(frames) - 1, len(frames) // 2)]
        cue = beat.get("cue")
        if cue:
            off = float(cue.get("offset_s", 0.0))
            row["cue"] = {"label": cue["label"], "kind": cue.get("kind"), "at_s": cursor / fps + off,
                          "offset_frames_from_beat_start": round(off * fps, 3)}
        rows.append(row)
        cursor += n
    total = cursor / fps
    if abs(cum_drift) > 0.5 / fps:
        findings.append(finding("WARN", "time-base-drift", f"rounding holds to whole frames at {fps:g} fps drifts the total by {cum_drift:+.3f} s "
                                f"(more than half a frame): choose holds that are whole frames, or let the longest hold absorb it"))
    ed = spec.get("editorial_fps")
    if ed and abs(ed - fps) > 1e-9:
        off = [r["id"] for r in rows if abs(r["start_frame"] / fps * ed - round(r["start_frame"] / fps * ed)) > 1e-6]
        if off:
            findings.append(finding("WARN", "off-grid-at-editorial-rate", f"beats {off} start between frames at the editorial rate "
                                    f"{ed:g} fps; the cut will land on the nearest frame and move", beats=off))
    if spec.get("target_s") and abs(total - spec["target_s"]) > 0.5 / fps:
        findings.append(finding("WARN", "target-length", f"the animatic runs {total:.2f} s against a target of {spec['target_s']} s"))
    return frames_out, exposure, rows, findings, size


def render_strip(rows, fps, total_frames, cell_w=150, cell_h=90):
    import numpy as np
    from PIL import Image, ImageDraw
    from _exp_io import _font
    n = len(rows)
    pad, head, bar_h = 6, 44, 58
    width = pad + n * (cell_w + pad)
    height = head + cell_h + bar_h + pad * 3
    img = Image.new("RGB", (max(width, 300), height), (26, 26, 30))
    d = ImageDraw.Draw(img)
    f1, f2 = _font(11), _font(10)
    for i, r in enumerate(rows):
        x = pad + i * (cell_w + pad)
        colour = ROLE_COLOUR.get(r["role"], ROLE_COLOUR[None])
        d.rectangle([x, 0, x + cell_w, 4], fill=colour)
        d.text((x, 6), f"{r['id']} {r['label']}"[:int(cell_w / 6.2)], fill=(235, 235, 235), font=f1)
        d.text((x, 20), f"{r['start_timecode']}  {r['frames']}f {r['length_s']:.2f}s", fill=(190, 190, 195), font=f2)
        d.text((x, 32), ("LOCKED" if r["locked"] else "provisional") + (f"  {r['role']}" if r["role"] else ""),
               fill=(120, 220, 140) if r["locked"] else (230, 190, 100), font=f2)
        thumb = np.asarray(Image.fromarray(to_uint8(r["thumb"])).resize((cell_w, cell_h), Image.LANCZOS))
        img.paste(Image.fromarray(thumb), (x, head))
    y0 = head + cell_h + pad * 2
    bar_w = max(width, 300) - 2 * pad
    for r in rows:
        x0 = pad + bar_w * r["start_frame"] / total_frames
        x1 = pad + bar_w * r["end_frame"] / total_frames
        d.rectangle([x0, y0, max(x0 + 1, x1 - 1), y0 + 18], fill=ROLE_COLOUR.get(r["role"], ROLE_COLOUR[None]))
        if x1 - x0 > 18:
            d.text((x0 + 3, y0 + 3), r["id"], fill=(20, 20, 20), font=f2)
        if "cue" in r:
            cx = pad + bar_w * (r["cue"]["at_s"] * fps) / total_frames
            d.line([cx, y0 - 4, cx, y0 + 34], fill=(255, 255, 255), width=1)
            d.text((cx + 2, y0 + 22), r["cue"]["label"][:14], fill=(255, 255, 255), font=f2)
    return np.asarray(img, dtype=np.float64) / 255.0


def cmd_build(a):
    spec = load_json(a.input)
    require_valid(spec, "animatic.schema.json")
    base = Path(a.input).resolve().parent
    fps = float(spec["fps"])
    frames, exposure, rows, findings, size = plan(spec, base)
    total = len(frames)
    contract = {"locked": [{"id": r["id"], "start_frame": r["start_frame"], "end_frame": r["end_frame"]} for r in rows if r["locked"]],
                "provisional": [r["id"] for r in rows if not r["locked"]],
                "note": "locked beats fix event order and approximate duration; provisional beats must not have their micro-timing copied downstream"}
    cues = [{"beat": r["id"], **r["cue"]} for r in rows if "cue" in r]
    report = {"tool": TOOL, "operation": "build", "fps": fps, "size": list(size), "frames": total, "duration_s": total / fps,
              "beats": [{k: v for k, v in r.items() if k != "thumb"} for r in rows], "contract": contract, "cues": cues,
              "sequence_sha256": sequence_digest(frames), "findings": findings}
    if a.out_dir:
        write_frames(a.out_dir, frames, "animatic_", a.force)
        report["out_dir"] = str(Path(a.out_dir).resolve())
    if a.gif:
        report["gif"] = write_gif(a.gif, frames, [1000.0 / fps] * total, 0, a.force)
    if a.strip:
        report["strip"] = write_png(a.strip, render_strip(rows, fps, total), a.force)
    if a.exposure:
        report["exposure_sheet"] = write_text(a.exposure, json.dumps(clean({"fps": fps, "frames": exposure}), indent=1) + "\n", a.force)
    alts = spec.get("alternates") or {}
    if alts:
        sheet_rows, labels = [], []
        from _exp_io import pick_indices
        longest = total
        variants = [("as planned", frames)]
        for bid, opts in alts.items():
            if bid not in {b["id"] for b in spec["beats"]}:
                raise ValueError(f"alternates names beat {bid!r}, which is not in the animatic")
            for o in opts:
                f2, _, r2, fi2, _ = plan(spec, base, {bid: o["hold_s"]})
                variants.append((f"{bid}: {o['label']} ({o['hold_s']} s)", f2))
                longest = max(longest, len(f2))
                if a.out_dir:
                    safe = f"{bid}_{o['label']}".replace(" ", "_")
                    write_frames(Path(a.out_dir) / f"alt_{safe}", f2, "animatic_", a.force)
        cols = 8
        times = [j / (cols - 1) * (longest - 1) for j in range(cols)]
        blank = [[0.05] * 3]
        import numpy as np
        for label, fr in variants:
            sheet_rows.append([fr[int(t)] if int(t) < len(fr) else np.full(fr[0].shape, 0.05) for t in times])
            labels.append(f"{label}: {len(fr) / fps:.2f}s")
        report["alternates_sheet"] = write_png(a.alternates_sheet or str(Path(a.strip or "alternates.png").with_name("alternates.png")),
                                               contact_sheet(sheet_rows, labels, [f"{t / fps:.2f}s" for t in times], cell=(130, 80),
                                                             left_w=190), a.force)
        report["alternates"] = [{"label": l, "duration_s": len(f) / fps} for l, f in variants]
    report["status"] = overall(findings)
    return report


def subject(frame, bg):
    import numpy as np
    return np.abs(np.asarray(frame, dtype=np.float64) - bg).max(axis=-1) > 0.08


def cmd_gap(a):
    import numpy as np
    from _exp_measure import centroid, gradient_magnitude
    rows, findings, cells = [], [], []
    for pair in a.pair or []:
        if "=" not in pair:
            raise ValueError(f"--pair expects BEFORE=AFTER, got {pair!r}")
        b_path, a_path = pair.split("=", 1)
        b, c = read_image(b_path), read_image(a_path)
        if b.shape != c.shape:
            raise ValueError(f"{b_path} and {a_path} differ in size")
        d = np.abs(b - c).max(axis=-1)
        edge = np.corrcoef(gradient_magnitude(luma(b)).ravel(), gradient_magnitude(luma(c)).ravel())[0, 1]
        corners = np.concatenate([b[:4, :4].reshape(-1, 3), b[-4:, -4:].reshape(-1, 3)]).mean(axis=0)
        mb, mc = subject(b, corners), subject(c, corners)
        cb, cc = centroid(mb), centroid(mc)
        h, w = d.shape
        shift = None if cb is None or cc is None else math.hypot(cb[0] - cc[0], cb[1] - cc[1]) / math.hypot(w, h)
        scale = None if not mb.any() or not mc.any() else math.sqrt(mc.sum() / mb.sum())
        row = {"before": b_path, "after": a_path, "changed_fraction": float((d > 0.05).mean()),
               "shared_anchor_fraction": float((d < 0.02).mean()), "edge_structure_correlation": float(edge),
               "subject_shift_diag": shift, "subject_scale_ratio": scale}
        rows.append(row)
        if row["shared_anchor_fraction"] < a.min_shared:
            findings.append(finding("WARN", "few-anchors", f"{a_path}: only {row['shared_anchor_fraction']:.0%} of the frame is shared with the "
                                    "before view; the viewer has little to hold on to across the gap. Keep the framing, the subject or the "
                                    "light fixed through the cut", pair=pair))
        cells.append([b, np.clip(d[..., None].repeat(3, axis=-1) * 4, 0, 1), c])
    if not rows:
        raise ValueError("give at least one --pair BEFORE=AFTER")
    report = {"tool": TOOL, "operation": "gap", "pairs": rows, "findings": findings or [finding("PASS", "anchors-kept", "every pair shares enough of the frame")],
              "status": overall(findings), "note": "this measures how much the viewer must infer, not whether they will"}
    if a.sheet:
        report["sheet"] = write_png(a.sheet, contact_sheet(cells, [Path(p.split("=")[1]).name for p in a.pair], ["before", "|difference| x4", "after"],
                                                           cell=(150, 100)), a.force)
    return report


def cmd_drift(a):
    import numpy as np
    from _exp_measure import centroid, foreground_threshold
    seq = load_sequence(a.sequence, a.fps)
    frames = seq.frames
    h, w = frames[0].shape[:2]
    bg = np.median(np.stack([np.asarray(f, dtype=np.float32) for f in frames]), axis=0) if len(frames) >= 3 else frames[0]
    thr = foreground_threshold(frames)
    rows, findings, cum = [], [], 0.0
    for item in sorted(a.key or [], key=lambda s: int(s.split("=")[0])):
        idx_s, path = item.split("=", 1)
        idx = int(idx_s)
        if not 0 <= idx < len(frames):
            raise ValueError(f"key index {idx} is outside the {len(frames)} frames")
        key = read_image(path)
        if key.shape != frames[0].shape:
            raise ValueError(f"key {path} differs in size from the sequence")
        ms = np.abs(frames[idx] - bg).max(axis=-1) > thr
        mk = np.abs(key - bg).max(axis=-1) > thr
        u = (ms | mk).sum()
        iou = 1.0 if u == 0 else float((ms & mk).sum() / u)
        cs, ck = centroid(ms), centroid(mk)
        off = None if cs is None or ck is None else math.hypot(cs[0] - ck[0], cs[1] - ck[1]) / math.hypot(w, h)
        scale = None if not ms.any() or not mk.any() else math.sqrt(ms.sum() / mk.sum())
        cum += 1.0 - iou
        row = {"frame": idx, "key": path, "overlap": iou, "offset_diag": off, "scale_ratio": scale, "cumulative_shortfall": cum}
        rows.append(row)
        if iou < a.min_overlap or (off is not None and off > a.max_offset):
            findings.append(finding("WARN", "drift-at-key", f"frame {idx} reaches key {Path(path).name} with overlap {iou:.2f}"
                                    f"{'' if off is None else f' and offset {off:.3f} of the diagonal'}: re-draw toward the key before continuing, "
                                    "or re-time the action", frame=idx))
    if len(rows) > 1 and rows[-1]["cumulative_shortfall"] > 1.5 * rows[0]["cumulative_shortfall"] + 0.1:
        findings.append(finding("WARN", "drift-accumulates", "the shortfall grows from key to key: shape or timing is drifting as the sequence is drawn straight ahead"))
    return {"tool": TOOL, "operation": "drift", "keys": rows, "thresholds": {"min_overlap": a.min_overlap, "max_offset": a.max_offset},
            "findings": findings or [finding("PASS", "on-key", "every key is reached within the thresholds")], "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    import numpy as np
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone)
    from _exp_ops import render_scene
    ap = build_parser()
    checks = []
    with tempfile.TemporaryDirectory(prefix="exp_animatic_") as td:
        root = Path(td)
        a = render_scene("poke", 24, (96, 96))
        write_frames(root / "poke", a)
        write_png(root / "key1.png", a[0])
        write_png(root / "key2.png", a[10])
        spec = {"fps": 24, "editorial_fps": 25, "target_s": 3.0, "size": [96, 96],
                "beats": [{"id": "b1", "source": {"card": "SETUP"}, "hold_s": 0.5, "role": "anchor", "locked": True, "min_hold_s": 0.75},
                          {"id": "b2", "source": str(root / "poke"), "role": "focal", "locked": True, "cue": {"label": "thud", "offset_s": 0.25, "kind": "diegetic"}},
                          {"id": "b3", "source": str(root / "key1.png"), "hold_s": 0.35, "role": "supporting", "label": "after"},
                          {"id": "b4", "source": str(root / "key2.png"), "frames": 7, "role": "reading"}],
                "alternates": {"b3": [{"label": "short", "hold_s": 0.2}, {"label": "long", "hold_s": 1.0}]}}
        p = root / "animatic.json"
        p.write_text(json.dumps(spec), encoding="utf-8")
        args = ap.parse_args(["build", "--input", str(p), "--out-dir", str(root / "out"), "--gif", str(root / "a.gif"),
                              "--strip", str(root / "strip.png"), "--exposure", str(root / "exp.json")])
        r = cmd_build(args)
        beats = {b["id"]: b for b in r["beats"]}
        assert beats["b1"]["frames"] == 12 and beats["b2"]["frames"] == 24 and beats["b3"]["frames"] == 8 and beats["b4"]["frames"] == 7, beats
        assert r["frames"] == 51 and (root / "out" / "animatic_0050.png").exists() and (root / "a.gif").exists() and (root / "strip.png").exists()
        codes = {f["code"] for f in r["findings"]}
        assert "hold-too-short" in codes and "off-grid-at-editorial-rate" in codes, codes
        assert abs(beats["b3"]["rounding_error_s"] - (8 / 24 - 0.35)) < 1e-9, beats["b3"]
        assert r["contract"]["locked"][0]["id"] == "b1" and r["contract"]["provisional"] == ["b3", "b4"]
        assert r["cues"][0]["offset_frames_from_beat_start"] == 6.0
        ex = json.loads((root / "exp.json").read_text(encoding="utf-8"))
        assert ex["frames"][12]["beat"] == "b2" and ex["frames"][11]["beat"] == "b1"
        checks.append("a four-beat animatic: holds rounded to frames with the error reported, a short hold and an off-grid editorial rate flagged, "
                      "locked and provisional beats separated, the cue placed 6 frames in")
        assert len(r["alternates"]) == 3 and r["alternates"][1]["duration_s"] < r["duration_s"] < r["alternates"][2]["duration_s"]
        assert (root / "alternates.png").exists()
        checks.append("alternate timings of beat b3 are rendered as whole animatics and sheeted side by side")
        try:
            cmd_build(args)
        except FileExistsError:
            checks.append("overwriting an earlier animatic is refused")
        else:
            raise AssertionError("overwrote without --force")
        # gap
        write_png(root / "before.png", a[0])
        write_png(root / "after.png", a[10])
        g = cmd_gap(ap.parse_args(["gap", "--pair", f"{root / 'before.png'}={root / 'after.png'}", "--pair", f"{root / 'before.png'}={root / 'before.png'}",
                                   "--sheet", str(root / "gap.png")]))
        assert g["pairs"][1]["changed_fraction"] == 0.0 and g["pairs"][0]["changed_fraction"] > 0.0 and g["pairs"][0]["subject_scale_ratio"] != 1.0
        checks.append("gap measures changed share, shared anchors and subject scale between before and after views")
        # drift
        seq = [f.copy() for f in render_scene("sketch", 12, (96, 54))]
        write_frames(root / "seq", seq)
        write_png(root / "k0.png", seq[0])
        write_png(root / "k6.png", seq[6])
        write_png(root / "k11.png", seq[3])      # a key that the drawn frame 11 does not reach
        d = cmd_drift(ap.parse_args(["drift", "--sequence", str(root / "seq"), "--key", f"0={root / 'k0.png'}", "--key", f"6={root / 'k6.png'}",
                                     "--key", f"11={root / 'k11.png'}"]))
        by = {x["frame"]: x for x in d["keys"]}
        assert by[0]["overlap"] == 1.0 and by[6]["overlap"] == 1.0 and by[11]["overlap"] < 0.85, by
        assert any(f["code"] == "drift-at-key" and f["details"]["frame"] == 11 for f in d["findings"])
        checks.append("drift passes keys the sequence reaches and flags the one it does not")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("build")
    p.add_argument("--input", required=True)
    p.add_argument("--out-dir")
    p.add_argument("--gif")
    p.add_argument("--strip")
    p.add_argument("--exposure")
    p.add_argument("--alternates-sheet")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("gap")
    p.add_argument("--pair", action="append", help="BEFORE=AFTER image paths, repeatable")
    p.add_argument("--min-shared", type=float, default=0.3)
    p.add_argument("--sheet")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("drift")
    p.add_argument("--sequence", required=True)
    p.add_argument("--key", action="append", help="FRAME=IMAGE of a key drawing, repeatable")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--min-overlap", type=float, default=0.85)
    p.add_argument("--max-offset", type=float, default=0.03)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose build, gap or drift, or --self-test")
    gone = missing("numpy", "PIL")
    if gone:
        emit_json(not_run(TOOL, gone, a.cmd))
        return 0
    try:
        report = {"build": cmd_build, "gap": cmd_gap, "drift": cmd_drift}[a.cmd](a)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, a.output, a.force, sources=[p for p in (getattr(a, "input", None),) if p])
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
