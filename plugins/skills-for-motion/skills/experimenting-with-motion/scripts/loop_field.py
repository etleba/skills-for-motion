#!/usr/bin/env python3
"""Compose fields and series of recurring actions, render them, and measure what the composition does.

Subcommands:
  field   a grid of local loops for exploratory viewing, with no compulsory path: every cell repeats its own
          action with its own period and phase. Frames, a GIF and a sheet are written, and the rendered field is
          measured: whether each local loop is visible, whether any cell takes far more than its share of the
          motion (a focal point the composition did not intend), whether the field pulses as a whole (a
          dominant beat in the total motion), adjacent cells in unison, and the length after which the whole
          field repeats (the least common multiple of the periods) against the frames rendered.
  series  one recognisable action repeated while exactly one feature changes on each return (scale, speed,
          duration, hue or orientation) along a linear, geometric or accelerating schedule. Each repeat is
          measured back from the frames, to confirm that the intended feature moved by a noticeable step and the
          others did not, and to show whether the change is steady enough to anticipate.
  groups  space cut into tagged groups and time into phrases, a transformation assigned to each group and phrase,
          parameters varied from a seed. Reports bounding-box collisions per frame and groups moving in step by
          accident (correlated displacement), the two failures of generated choreography.

Thresholds are authored and echoed. The measurements describe the pictures; whether a field rewards roaming
attention, or a series builds expectation, is judged by watching it at real size and speed.

Usage:
  loop_field.py field --cols 6 --rows 4 --size 480x320 --frames 72 [--periods 24,36,72] [--phase random|wave|lattice|unison]
      [--unit pulse|orbit|slide] [--seed 1] [--out-dir f/] [--gif g.gif] [--sheet s.png] [--force]
  loop_field.py series --vary scale --repeats 5 [--schedule linear|geometric|accelerating] [--step 0.2] [--period 24]
  loop_field.py groups --cols 8 --rows 6 --tags rows|cols|checker|rings|halves --phrases 4 --phrase-frames 18 [--seed 3]
  loop_field.py --self-test
Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from functools import reduce
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import (clean, contact_sheet, emit_json, finding, luma, missing, not_run, overall, pick_indices, sequence_digest,  # noqa: E402
                     stream, write_frames, write_gif, write_png)

TOOL = "loop_field"
UNITS = ("pulse", "orbit", "slide")


def lcm(values):
    return reduce(lambda a, b: a * b // math.gcd(a, b), [int(v) for v in values], 1)


# ---------------------------------------------------------------- drawing
def draw_unit(draw, cx, cy, r, kind, phase, colour, ss, angle=0.0):
    """One action at progress `phase` (0..1 of its cycle) in a cell of half-size r."""
    s = math.sin(2 * math.pi * phase)
    if kind == "pulse":
        rr = r * 0.55 * (1 + 0.45 * s)
        draw.ellipse([(cx - rr) * ss, (cy - rr) * ss, (cx + rr) * ss, (cy + rr) * ss], fill=colour)
    elif kind == "orbit":
        a = 2 * math.pi * phase + angle
        px, py = cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a)
        rr = r * 0.16
        draw.ellipse([(px - rr) * ss, (py - rr) * ss, (px + rr) * ss, (py + rr) * ss], fill=colour)
        draw.ellipse([(cx - r * 0.55) * ss, (cy - r * 0.55) * ss, (cx + r * 0.55) * ss, (cy + r * 0.55) * ss], outline=tuple(int(c * 0.35) for c in colour), width=ss)
    else:
        half = r * 0.55
        bx = cx + r * 0.35 * s
        ca, sa = math.cos(angle), math.sin(angle)
        pts = []
        for dx, dy in ((-half, -r * 0.16), (half, -r * 0.16), (half, r * 0.16), (-half, r * 0.16)):
            pts.append(((bx - cx + dx) * ca - dy * sa + cx, (bx - cx + dx) * sa + dy * ca + cy))
        draw.polygon([(x * ss, y * ss) for x, y in pts], fill=colour)


def hsv(h, s=0.75, v=0.95):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return tuple(int(255 * c) for c in (r, g, b))


def render(frames_n, size, draw_frame, bg=(18, 18, 24), ss=2):
    import numpy as np
    from PIL import Image, ImageDraw
    out = []
    for t in range(frames_n):
        img = Image.new("RGB", (size[0] * ss, size[1] * ss), bg)
        draw = ImageDraw.Draw(img)
        draw_frame(draw, t, ss)
        out.append(np.asarray(img.resize(size, Image.LANCZOS), dtype=np.float64) / 255.0)
    return out


# ---------------------------------------------------------------- field
def field_layout(a):
    n = a.cols * a.rows
    periods = [int(p) for p in a.periods.split(",")]
    cells = []
    for i in range(n):
        r, c = divmod(i, a.cols)
        if a.phase == "random":
            ph = stream(a.seed, "phase", i).random()
        elif a.phase == "wave":
            ph = (c / a.cols + 0.5 * r / a.rows) % 1.0
        elif a.phase == "lattice":
            ph = (i % 4) / 4.0
        elif a.phase == "unison":
            ph = 0.0
        else:
            raise ValueError("phase must be random, wave, lattice or unison")
        per = periods[stream(a.seed, "period", i).below(len(periods))] if a.phase != "unison" else periods[0]
        cells.append({"index": i, "row": r, "col": c, "period": per, "phase": ph})
    return cells


def cmd_field(a):
    import numpy as np
    w, h = (int(v) for v in a.size.lower().split("x"))
    cells = field_layout(a)
    cw, ch = w / a.cols, h / a.rows
    hue_stream = [stream(a.seed, "hue", c["index"]).random() * 0.25 + 0.5 for c in cells]
    unit = a.unit

    def draw_frame(draw, t, ss):
        for c, hu in zip(cells, hue_stream):
            cx, cy = (c["col"] + 0.5) * cw, (c["row"] + 0.5) * ch
            draw_unit(draw, cx, cy, min(cw, ch) / 2, unit, (t / c["period"] + c["phase"]) % 1.0, hsv(hu), ss)

    frames = render(a.frames, (w, h), draw_frame)
    lum = [luma(f) for f in frames]
    T = len(frames)
    energy = np.zeros((len(cells), T - 1))
    changed = np.zeros(len(cells))
    for i, c in enumerate(cells):
        y0, y1 = int(c["row"] * ch + 1), int((c["row"] + 1) * ch - 1)
        x0, x1 = int(c["col"] * cw + 1), int((c["col"] + 1) * cw - 1)
        for t in range(1, T):
            d = np.abs(lum[t][y0:y1, x0:x1] - lum[t - 1][y0:y1, x0:x1])
            energy[i, t - 1] = d.mean()
            changed[i] = max(changed[i], float((d > 0.02).mean()))
    total = energy.sum(axis=0)
    fair = 1.0 / len(cells)
    share = energy.max(axis=0) / np.maximum(total, 1e-12)
    dominance = float(share.mean() / fair)
    spec = np.abs(np.fft.rfft(total - total.mean()))[1:]
    prom = float(spec.max() / max(np.median(spec), 1e-12)) if len(spec) else 0.0
    depth = float(np.std(total) / max(np.mean(total), 1e-12))
    findings = []
    dim = [c["index"] for c, ch_ in zip(cells, changed) if ch_ < a.min_changed]
    if dim:
        findings.append(finding("WARN", "local-loop-invisible", f"cells {dim[:8]} change under {a.min_changed:.0%} of their area in any frame; "
                                "their action will not read. Make the action larger or slower, or drop the cell", cells=dim))
    if dominance > a.max_dominance:
        findings.append(finding("WARN", "competing-focal-point", f"one cell takes {dominance:.1f} times its fair share of the motion on average "
                                f"(limit {a.max_dominance:g}): the eye is pulled to a single spot, which a field without a compulsory path should avoid"))
    if prom > a.max_beat_prominence and depth > a.max_beat_depth:
        k = int(np.argmax(spec)) + 1
        findings.append(finding("WARN", "accidental-beat", f"the whole field pulses {k} times in {T} frames (prominence {prom:.1f}, modulation depth {depth:.2f}): "
                                "phases have lined up. Spread the phases, or vary the periods"))
    pairs = 0
    adj = 0
    for c in cells:
        for dr, dc in ((0, 1), (1, 0)):
            r2, c2 = c["row"] + dr, c["col"] + dc
            if r2 < a.rows and c2 < a.cols:
                o = cells[r2 * a.cols + c2]
                adj += 1
                d = abs(c["phase"] - o["phase"]) % 1.0
                if o["period"] == c["period"] and min(d, 1 - d) < 0.05:
                    pairs += 1
    if adj and pairs / adj > 0.2:
        findings.append(finding("WARN", "neighbours-in-unison", f"{pairs} of {adj} neighbouring pairs repeat the same action in step; the field reads as one object"))
    repeat = lcm(c["period"] for c in cells)
    seam = [c["index"] for c in cells if T % c["period"]]
    if seam:
        findings.append(finding("WARN", "seam-in-loop", f"{len(seam)} of {len(cells)} cells have a period that does not divide the {T} frames, so looping the "
                                f"clip jumps in them. Render a multiple of every period (the whole field repeats after {repeat} frames), or accept per-cell loops "
                                "that restart out of step", cells=seam[:12]))
    report = {"tool": TOOL, "operation": "field", "cells": len(cells), "size": [w, h], "frames": T, "fps": a.fps, "unit": unit, "phase": a.phase,
              "seed": a.seed, "periods": sorted({c["period"] for c in cells}), "field_repeat_frames": repeat,
              "measured": {"dominance_vs_fair_share": dominance, "beat_prominence": prom, "modulation_depth": depth,
                           "least_visible_cell_changed_fraction": float(changed.min()), "adjacent_pairs_in_unison": f"{pairs}/{adj}"},
              "thresholds": {"min_changed": a.min_changed, "max_dominance": a.max_dominance, "max_beat_prominence": a.max_beat_prominence,
                             "max_beat_depth": a.max_beat_depth},
              "sequence_sha256": sequence_digest(frames), "findings": findings}
    deliver(frames, a, report)
    report["status"] = overall(findings)
    return report


def deliver(frames, a, report):
    if getattr(a, "out_dir", None):
        report["frames_written"] = len(write_frames(a.out_dir, frames, "loop_", a.force))
    if getattr(a, "gif", None):
        report["gif"] = write_gif(a.gif, frames, [1000.0 / a.fps] * len(frames), 0, a.force)
    if getattr(a, "sheet", None):
        idx = pick_indices(len(frames), 8)
        report["sheet"] = write_png(a.sheet, contact_sheet([[frames[i] for i in idx]], None, [f"{i / a.fps:.2f}s" for i in idx], cell=(160, 106)), a.force)


# ---------------------------------------------------------------- series
def schedule(kind, step, k):
    """Multiplier of the varied feature on repeat k (0-based)."""
    if kind == "linear":
        return 1.0 + step * k
    if kind == "geometric":
        return (1.0 + step) ** k
    if kind == "accelerating":
        return 1.0 + step * k * (k + 1) / 2.0
    raise ValueError("schedule must be linear, geometric or accelerating")


def cmd_series(a):
    import colorsys
    import numpy as np
    from _exp_measure import centroid, foreground
    if a.vary == "orientation" and a.unit != "slide":
        raise ValueError("orientation shows only on a bar: use --unit slide")
    w, h = 160, 160
    R = a.repeats
    plan = []
    for k in range(R):
        m = schedule(a.schedule, a.step, k)
        n = (m - 1.0) / a.step if a.step else 0.0          # how many steps along the schedule
        plan.append({"scale": m if a.vary == "scale" else 1.0, "speed": m if a.vary == "speed" else 1.0,
                     "duration": m if a.vary == "duration" else 1.0,
                     "hue": (0.58 + 0.12 * n * a.step) if a.vary == "hue" else 0.58,
                     "orientation": (math.radians(30) * n * a.step) if a.vary == "orientation" else 0.0})
    lengths = [max(4, int(round(a.period * p["duration"]))) for p in plan]
    bounds = np.cumsum([0] + lengths)
    bg = (18, 18, 24)

    def draw_frame(draw, t, ss):
        k = min(int(np.searchsorted(bounds, t, side="right") - 1), R - 1)
        p = plan[k]
        u = (t - bounds[k]) / max(1, lengths[k])
        draw_unit(draw, w / 2, h / 2, (w / 2) * 0.4 * p["scale"], a.unit, (u * p["speed"]) % 1.0, hsv(p["hue"]), ss, p["orientation"])

    frames = render(int(bounds[-1]), (w, h), draw_frame, bg=bg)
    bgc = tuple(c / 255.0 for c in bg)
    rows = []
    for k in range(R):
        seg = frames[bounds[k]:bounds[k + 1]]
        masks, _ = foreground(seg, 0.08, bgc)
        area = float(np.mean([m.mean() for m in masks]))
        lum = [luma(f) for f in seg]
        energy = float(np.mean([np.abs(lum[i] - lum[i - 1]).mean() for i in range(1, len(lum))]))
        live = [(f, m) for f, m in zip(seg, masks) if m.any()]
        mean_rgb = np.mean([f[m].mean(axis=0) for f, m in live], axis=0) if live else np.zeros(3)
        hue = colorsys.rgb_to_hsv(*[float(x) for x in mean_rgb])[0]
        ang = 0.0
        mid = masks[len(masks) // 2]
        if mid.sum() > 4:
            ys, xs = np.nonzero(mid)
            vals, vecs = np.linalg.eigh(np.cov(np.vstack([xs, ys])))
            ang = math.atan2(vecs[1, -1], vecs[0, -1]) % math.pi
        rows.append({"repeat": k + 1, "frames": len(seg), "area": area, "change_rate_per_area": energy / max(area, 1e-9),
                     "duration_frames": float(len(seg)), "hue": hue, "orientation_rad": ang})
    key = {"scale": "area", "speed": "change_rate_per_area", "duration": "duration_frames", "hue": "hue", "orientation": "orientation_rad"}
    span = {"hue": 1.0, "orientation": math.pi}
    changes = []
    for k in range(1, R):
        rec = {"repeat": k + 1}
        for dim, col in key.items():
            p_, q = rows[k - 1][col], rows[k][col]
            if dim in span:
                d = abs(q - p_)
                rec[dim] = min(d, span[dim] - d) / span[dim]          # circular, as a share of the full turn
            else:
                rec[dim] = abs(q - p_) / max(abs(p_), 1e-9)
        changes.append(rec)
    findings = []
    target = a.vary
    for rec in changes:
        if rec[target] < a.min_step:
            findings.append(finding("WARN", "step-too-small", f"repeat {rec['repeat']}: {target} changed by {rec[target]:.1%}, below the noticeable step "
                                    f"{a.min_step:.0%}; the audience will not compare attempts", repeat=rec["repeat"]))
        others = [d for d in key if d != target and rec[d] > a.max_other]
        if others:
            findings.append(finding("WARN", "other-feature-changed", f"repeat {rec['repeat']}: {others} changed as well as {target} "
                                    f"({', '.join(f'{d} {rec[d]:.1%}' for d in others)}); the change cannot be attributed to one feature",
                                    repeat=rec["repeat"], also=others))
    ts = [rec[target] for rec in changes]
    if len(ts) > 2 and a.schedule != "accelerating" and max(ts) > 1.6 * max(min(ts), 1e-9) and a.schedule == "linear":
        findings.append(finding("WARN", "uneven-steps", "the step size is not steady, so a viewer cannot anticipate the next change"))
    report = {"tool": TOOL, "operation": "series", "vary": target, "unit": a.unit, "schedule": a.schedule, "step": a.step, "repeats": R,
              "per_repeat": rows, "relative_change_between_repeats": changes, "sequence_sha256": sequence_digest(frames),
              "thresholds": {"min_step": a.min_step, "max_other": a.max_other}, "frames": len(frames), "findings": findings,
              "note": "the report says whether one feature moved by a noticeable step and the others held; deciding when to escalate, "
                      "reverse or stop is a design call made by watching the series"}
    deliver(frames, a, report)
    report["status"] = overall(findings)
    return report

# ---------------------------------------------------------------- groups
def tag_of(rule, r, c, rows, cols, groups):
    if rule == "rows":
        return r % groups
    if rule == "cols":
        return c % groups
    if rule == "checker":
        return (r + c) % groups
    if rule == "rings":
        d = max(abs(r - (rows - 1) / 2) / (rows / 2), abs(c - (cols - 1) / 2) / (cols / 2))
        return min(groups - 1, int(d * groups))
    if rule == "halves":
        return (0 if c < cols / 2 else 1) % groups
    raise ValueError("tags must be rows, cols, checker, rings or halves")


def cmd_groups(a):
    import numpy as np
    w, h = (int(v) for v in a.size.lower().split("x"))
    G = a.groups
    cells = [(r, c) for r in range(a.rows) for c in range(a.cols)]
    tags = [tag_of(a.tags, r, c, a.rows, a.cols, G) for r, c in cells]
    cw, ch = w / a.cols, h / a.rows
    kinds = ("slide-x", "slide-y", "grow", "shrink", "rest")
    table = {}
    for g in range(G):
        for ph in range(a.phrases):
            rng = stream(a.seed, "table", g, ph)
            table[(g, ph)] = {"kind": kinds[rng.below(len(kinds))], "amount": 0.3 + 0.9 * rng.random()}
    T = a.phrases * a.phrase_frames

    def pose(i, t):
        g, ph, u = tags[i], min(a.phrases - 1, t // a.phrase_frames), (t % a.phrase_frames) / a.phrase_frames
        spec = table[(g, ph)]
        e = 0.5 - 0.5 * math.cos(math.pi * u)
        dx = dy = 0.0
        s = 1.0
        if spec["kind"] == "slide-x":
            dx = spec["amount"] * cw * 0.9 * e
        elif spec["kind"] == "slide-y":
            dy = spec["amount"] * ch * 0.9 * e
        elif spec["kind"] == "grow":
            s = 1.0 + spec["amount"] * 0.9 * e
        elif spec["kind"] == "shrink":
            s = 1.0 - min(0.8, spec["amount"] * 0.7 * e)
        return dx, dy, s

    base = min(cw, ch) * a.element / 2
    collisions, disp = [], np.zeros((G, T, 3))
    counts = np.zeros(G)
    for i in range(len(cells)):
        counts[tags[i]] += 1

    def boxes(t):
        out = []
        for i, (r, c) in enumerate(cells):
            dx, dy, s = pose(i, t)
            cx, cy = (c + 0.5) * cw + dx, (r + 0.5) * ch + dy
            out.append((cx - base * s, cy - base * s, cx + base * s, cy + base * s))
        return out
    for t in range(T):
        bx = boxes(t)
        n = 0
        for i in range(len(bx)):
            for j in range(i + 1, len(bx)):
                if bx[i][0] < bx[j][2] and bx[j][0] < bx[i][2] and bx[i][1] < bx[j][3] and bx[j][1] < bx[i][3]:
                    n += 1
        collisions.append(n)
        for i, (r, c) in enumerate(cells):
            dx, dy, s = pose(i, t)
            disp[tags[i], t] += (dx, dy, (s - 1) * base)
    disp /= np.maximum(counts, 1)[:, None, None]

    def draw_frame(draw, t, ss):
        bx = boxes(t)
        for i, b in enumerate(bx):
            draw.rectangle([b[0] * ss, b[1] * ss, b[2] * ss, b[3] * ss], fill=hsv(0.08 + 0.7 * tags[i] / max(1, G)))

    frames = render(T, (w, h), draw_frame)
    findings = []
    cmax = max(collisions)
    if cmax > 0:
        bad = [t for t, n in enumerate(collisions) if n > 0]
        findings.append(finding("WARN", "collisions", f"elements overlap on {len(bad)} frames (up to {cmax} pairs at once, first at frame {bad[0]}): shrink the motion, widen the "
                                "spacing, or give the overlapping group a different phrase", frames=len(bad), worst_pairs=cmax))
    sync = []
    for g1 in range(G):
        for g2 in range(g1 + 1, G):
            x, y = disp[g1].ravel(), disp[g2].ravel()
            if x.std() > 1e-9 and y.std() > 1e-9:
                r_ = float(np.corrcoef(x, y)[0, 1])
                sync.append({"groups": [g1, g2], "correlation": r_})
                if r_ > a.max_sync:
                    findings.append(finding("WARN", "groups-in-step", f"groups {g1} and {g2} move together (correlation {r_:.2f}) without that being authored; "
                                            "give them different transformations in the same phrase", groups=[g1, g2]))
    report = {"tool": TOOL, "operation": "groups", "elements": len(cells), "groups": G, "tag_rule": a.tags, "phrases": a.phrases,
              "phrase_frames": a.phrase_frames, "seed": a.seed,
              "table": [{"group": g, "phrase": ph, **v} for (g, ph), v in sorted(table.items())],
              "collisions_per_frame_max": cmax, "collision_frames": sum(1 for n in collisions if n),
              "group_displacement_correlation": sync, "sequence_sha256": sequence_digest(frames),
              "findings": findings or [finding("PASS", "clean", "no overlaps and no groups moving together by accident")]}
    deliver(frames, a, report)
    report["status"] = overall(findings)
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone)
    ap = build_parser()
    checks = []
    base = ["field", "--cols", "6", "--rows", "4", "--size", "240x160", "--frames", "72", "--periods", "24,36,72", "--seed", "2"]
    ok = cmd_field(ap.parse_args(base + ["--phase", "random"]))
    unison = cmd_field(ap.parse_args(base + ["--phase", "unison"]))
    codes_ok = {f["code"] for f in ok["findings"]}
    codes_u = {f["code"] for f in unison["findings"]}
    assert "accidental-beat" not in codes_ok and "neighbours-in-unison" not in codes_ok, codes_ok
    assert "accidental-beat" in codes_u and "neighbours-in-unison" in codes_u, codes_u
    assert ok["field_repeat_frames"] == 72 and ok["frames"] == 72 and "seam-in-loop" not in codes_ok
    checks.append(f"random phases give no accidental beat or unison pairs; unison phases give both (beat prominence {unison['measured']['beat_prominence']:.0f} against {ok['measured']['beat_prominence']:.0f})")
    short = cmd_field(ap.parse_args(["field", "--cols", "3", "--rows", "2", "--size", "120x80", "--frames", "50", "--periods", "24,36", "--seed", "1"]))
    assert any(f["code"] == "seam-in-loop" for f in short["findings"]), short["findings"]
    checks.append("a clip length that is not a multiple of the periods is flagged as a loop seam")
    again = cmd_field(ap.parse_args(base + ["--phase", "random"]))
    assert again["sequence_sha256"] == ok["sequence_sha256"]
    checks.append("the same seed renders the same field")
    # series
    s = cmd_series(ap.parse_args(["series", "--vary", "scale", "--repeats", "4", "--schedule", "geometric", "--step", "0.25", "--period", "16"]))
    ch = s["relative_change_between_repeats"]
    assert all(rec["scale"] > 0.08 for rec in ch), ch
    assert all(rec["hue"] < 0.03 and rec["duration"] < 0.03 for rec in ch), ch
    checks.append("a scale series changes only the scale, by a noticeable step each time (changes " + ", ".join(f"{rec['scale']:.0%}" for rec in ch) + ")")
    s2 = cmd_series(ap.parse_args(["series", "--vary", "duration", "--repeats", "4", "--step", "0.5", "--period", "12", "--min-step", "0.2"]))
    assert all(rec["duration"] > 0.2 for rec in s2["relative_change_between_repeats"]), s2["relative_change_between_repeats"]
    s3 = cmd_series(ap.parse_args(["series", "--vary", "hue", "--repeats", "3", "--step", "0.5", "--period", "12", "--min-step", "0.05"]))
    assert all(rec["hue"] > 0.05 for rec in s3["relative_change_between_repeats"])
    flat = cmd_series(ap.parse_args(["series", "--vary", "scale", "--repeats", "3", "--step", "0.01", "--period", "12"]))
    assert any(f["code"] == "step-too-small" for f in flat["findings"])
    checks.append("duration and hue series are read back from the frames; a 1% step is flagged as too small to notice")
    # groups
    g = cmd_groups(ap.parse_args(["groups", "--cols", "6", "--rows", "4", "--size", "240x160", "--tags", "rows", "--groups", "3", "--phrases", "3", "--phrase-frames", "12", "--seed", "4"]))
    assert g["elements"] == 24 and len(g["table"]) == 9
    tight = cmd_groups(ap.parse_args(["groups", "--cols", "6", "--rows", "4", "--size", "240x160", "--tags", "rows", "--groups", "3", "--phrases", "3",
                                      "--phrase-frames", "12", "--seed", "4", "--element", "0.98"]))
    assert tight["collisions_per_frame_max"] >= g["collisions_per_frame_max"]
    g2 = cmd_groups(ap.parse_args(["groups", "--cols", "6", "--rows", "4", "--size", "240x160", "--tags", "rows", "--groups", "3", "--phrases", "3", "--phrase-frames", "12", "--seed", "4"]))
    assert g2["sequence_sha256"] == g["sequence_sha256"]
    checks.append("groups: tagged elements get a transformation per phrase from the seed; collisions and group correlation are reported; the seed repeats exactly")
    with tempfile.TemporaryDirectory(prefix="exp_loop_") as td:
        a = ap.parse_args(base + ["--out-dir", str(Path(td) / "f"), "--gif", str(Path(td) / "g.gif"), "--sheet", str(Path(td) / "s.png")])
        cmd_field(a)
        try:
            cmd_field(a)
        except FileExistsError:
            checks.append("outputs are written and an existing set is refused without --force")
        else:
            raise AssertionError("overwrote without --force")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")

    def common(p):
        p.add_argument("--seed", type=int, default=1)
        p.add_argument("--fps", type=float, default=24.0)
        p.add_argument("--out-dir")
        p.add_argument("--gif")
        p.add_argument("--sheet")
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
    p = sp.add_parser("field")
    p.add_argument("--cols", type=int, default=6)
    p.add_argument("--rows", type=int, default=4)
    p.add_argument("--size", default="480x320")
    p.add_argument("--frames", type=int, default=72)
    p.add_argument("--periods", default="24,36,72")
    p.add_argument("--phase", default="random", choices=["random", "wave", "lattice", "unison"])
    p.add_argument("--unit", default="pulse", choices=UNITS)
    p.add_argument("--min-changed", type=float, default=0.05)
    p.add_argument("--max-dominance", type=float, default=3.0)
    p.add_argument("--max-beat-prominence", type=float, default=8.0)
    p.add_argument("--max-beat-depth", type=float, default=0.1)
    common(p)
    p = sp.add_parser("series")
    p.add_argument("--vary", required=True, choices=["scale", "speed", "duration", "hue", "orientation"])
    p.add_argument("--repeats", type=int, default=5)
    p.add_argument("--schedule", default="linear", choices=["linear", "geometric", "accelerating"])
    p.add_argument("--step", type=float, default=0.2)
    p.add_argument("--period", type=int, default=24)
    p.add_argument("--unit", default="pulse", choices=UNITS)
    p.add_argument("--min-step", type=float, default=0.08)
    p.add_argument("--max-other", type=float, default=0.05)
    common(p)
    p = sp.add_parser("groups")
    p.add_argument("--cols", type=int, default=8)
    p.add_argument("--rows", type=int, default=6)
    p.add_argument("--size", default="480x320")
    p.add_argument("--tags", default="rows", choices=["rows", "cols", "checker", "rings", "halves"])
    p.add_argument("--groups", type=int, default=3)
    p.add_argument("--phrases", type=int, default=4)
    p.add_argument("--phrase-frames", type=int, default=18)
    p.add_argument("--max-sync", type=float, default=0.9)
    p.add_argument("--element", type=float, default=0.64, help="element width as a share of its cell")
    common(p)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose field, series or groups, or --self-test")
    gone = missing("numpy", "PIL")
    if gone:
        emit_json(not_run(TOOL, gone, a.cmd))
        return 0
    try:
        report = {"field": cmd_field, "series": cmd_series, "groups": cmd_groups}[a.cmd](a)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, a.output, a.force)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
