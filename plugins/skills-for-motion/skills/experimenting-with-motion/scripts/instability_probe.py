#!/usr/bin/env python3
"""Controlled instability on real frames: destabilise one axis of a sequence by a measured amount, render it,
and find the range where the instability is visible and the things that must hold still still hold.

The method: choose the axis that may destabilise (edge, timing, registration, texture, scan structure, a
transform-domain coefficient, a scale band, diffusion, a displacement field, trails, glitch, contour, motion
lines), keep the rest of the picture as the anchor, and sweep the amplitude. At each amplitude, over several
seeds, measure what survives: silhouette overlap, path drift, event timing, luma drift, optionally edge
structure, and the WCAG flash screen as a hard limit. Also measure how the instability behaves: its size, how
long a pattern is held (cadence), how smooth it is across the frame, how it splits between a protected area
and the rest, and whether it recurs when a loop is required. The result is a usable window, from the
amplitude at which the instability first shows to the largest amplitude at which every invariant holds.

Subcommands:
  operators  list the axes, their amplitude meaning and their parameters
  apply      one operator at one amplitude and seed: writes frames, GIF or sheet, reports invariants
  envelope   sweep amplitudes (and seeds): per-level invariants, visibility floor, failure edge, usable
             window, a reproduce record (operator, amplitude, seed, parameters, content digest) per level, and
             an optional sheet with one row per level
  cluster    given a base and several perturbed renders, apply the hard invariants, then group near-identical
             anomalies so one of each kind, the most distinct, is kept

Thresholds are authored and echoed. Defaults: silhouette overlap at least 0.80, path drift at most 0.02 of the
frame diagonal, event shift at most 1 frame, luma drift at most 0.03, visible when the mean absolute change
reaches 0.004 (about one 8-bit level). Edge correlation is checked only when --min-edge-correlation is given.
Measurements describe the pictures; whether an unstable result reads as authorship rather than error is a
judgement made by watching it at real size and speed, and where the brief needs legibility, a reader test.

Usage:
  instability_probe.py apply --input seq/ --operator boil --amplitude 1.5 [--seed 1] [--param cadence=3 ...]
      [--protect mask.png | --protect-auto] [--background "#10141c"] [--frames-dir out/] [--gif o.gif] [--sheet s.png] [--force]
  instability_probe.py envelope --input seq/ --operator boil --amplitudes 0.25,0.5,1,2,4,8 [--seeds 1,2,3]
      [--sheet env.png] [--gifs-dir g/] [--output env.json] [--force]
  instability_probe.py cluster --input base/ --candidate A=a/ --candidate B=b/ [--min-distance 0.15]
  instability_probe.py --self-test
`--scene sketch|phase|poke|transform-study` replaces --input with a generated rough. Needs numpy and Pillow.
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

from _exp_io import (Sequence, contact_sheet, emit_json, finding, load_sequence, missing, not_run, overall, parse_colour, pick_indices,  # noqa: E402
                     read_image, sequence_digest, to_rgb, write_frames, write_gif, write_png)
from _exp_measure import dilate, flash_screen, foreground, invariant_report, prepare_base, signature, structure_distance  # noqa: E402
from _exp_ops import DEFAULTS, ORDER, apply_operator  # noqa: E402

TOOL = "instability_probe"
AMPLITUDE_MEANING = {
    "boil": "RMS displacement in px", "jitter-time": "largest timing offset in frames", "registration": "plate offset in px",
    "scanline": "darkness of scan lines, 0..1", "spectral": "coefficient edit strength", "pyramid": "gain change of one band",
    "diffuse": "iterations at the last frame", "warp": "peak displacement in px", "echo": "opacity of the first echo, 0..1",
    "glitch": "largest band shift in px", "contour": "share of the figure hidden, 0..1", "motion-lines": "line length in per-frame travels"}


LADDERS = {"boil": (0.25, 16, 6), "jitter-time": (0.5, 8, 5), "registration": (0.5, 16, 6), "scanline": (0.05, 1.0, 6), "spectral": (0.02, 1.0, 6),
           "pyramid": (0.1, 3.0, 6), "diffuse": (1, 40, 6), "warp": (0.25, 16, 6), "echo": (0.1, 1.0, 6), "glitch": (2, 60, 6),
           "contour": (0.05, 0.9, 6), "motion-lines": (0.5, 8, 6)}


def parse_params(items):
    out = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"--param expects key=value, got {item!r}")
        k, v = item.split("=", 1)
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


PX_PARAMS = {"boil": ("lattice",), "registration": (), "warp": ("wavelength", "sigma"), "glitch": ("max_band", "channel_shift")}


def at_scale(op, amplitude, params, scale):
    """Amplitude and parameters for a probe run at `scale` of the frame size: operators with pixel units (boil,
    registration, warp, glitch) keep the same share of the frame; the rest are unchanged."""
    if scale == 1.0 or op not in PX_PARAMS:
        return amplitude, params
    p = dict(params)
    for k in PX_PARAMS[op]:
        base = p.get(k, DEFAULTS[op][k])
        p[k] = max(1, int(round(base * scale))) if isinstance(base, int) else base * scale
    return (max(1, int(round(amplitude * scale))) if op == "glitch" else amplitude * scale), p


def downscale(seq, scale):
    import numpy as np
    from PIL import Image
    from _exp_io import to_uint8
    h, w = seq.frames[0].shape[:2]
    size = (max(16, int(round(w * scale))), max(16, int(round(h * scale))))
    frames = [np.asarray(Image.fromarray(to_uint8(f)).resize(size, Image.LANCZOS), dtype=np.float64) / 255.0 for f in seq.frames]
    return Sequence(frames, seq.fps, seq.durations_ms, seq.source)


def load_base(a):
    seq = load_base_full(a)
    if getattr(a, "probe_scale", 1.0) < 1.0:
        seq = downscale(seq, a.probe_scale)
    return seq


def load_base_full(a):
    if a.scene:
        from _exp_ops import render_scene
        size = tuple(int(v) for v in a.size.lower().split("x")) if a.size else None
        frames = render_scene(a.scene, a.frames, size)
        return Sequence(frames, a.fps, source=f"scene:{a.scene}")
    if not a.input:
        raise ValueError("give --input or --scene")
    return load_sequence(a.input, a.fps, "*", a.max_frames)


def load_background(a):
    """A background for the subject mask: a colour (#rrggbb) or an image the size of the frames; None uses the temporal median."""
    if not getattr(a, "background", None):
        return None
    try:
        return parse_colour(a.background)
    except ValueError:
        return read_image(a.background)


def load_protect(a, seq):
    import numpy as np
    if a.protect:
        m = read_image(a.protect).mean(axis=-1) > 0.5
        if m.shape != seq.frames[0].shape[:2]:
            raise ValueError(f"--protect mask is {m.shape[::-1]} but the frames are {seq.frames[0].shape[1::-1]}")
        return m
    if a.protect_auto:
        masks, _ = foreground(seq.frames)
        return dilate(np.any(np.stack(masks), axis=0), max(2, int(0.02 * min(seq.frames[0].shape[:2]))))
    return None


def thresholds(a):
    return {"silhouette_iou_min": a.min_silhouette_iou, "path_drift_max_diag": a.max_path_drift,
            "event_shift_frames": a.max_event_shift, "luma_drift_mean": a.max_luma_drift,
            "edge_correlation_min": a.min_edge_correlation, "visible_mean_abs": a.visible_mean_abs, "visible_share": a.visible_share}


def evaluate(metrics, flash, th):
    checks = {}
    checks["silhouette"] = metrics["silhouette_iou_min"] >= th["silhouette_iou_min"]
    checks["path"] = metrics["path_drift_max_diag"] <= th["path_drift_max_diag"]
    shift = metrics["event_shift_frames"]
    checks["event_timing"] = True if shift is None else shift <= th["event_shift_frames"]
    checks["luma"] = metrics["luma_drift_mean"] <= th["luma_drift_mean"]
    if th["edge_correlation_min"] is not None:
        checks["edge_structure"] = metrics["edge_correlation_min"] >= th["edge_correlation_min"]
    checks["flash"] = flash["status"] != "FAIL"
    return checks


def run_level(seq, op, amplitude, seeds, params, protect, th, with_flash=True, prep=None, background=None):
    """Apply the operator at one amplitude for each seed; return the worst case and the first seed's frames."""
    worst, first_frames, rows, notes = None, None, [], None
    flash_worst = None
    for s in seeds:
        out, notes = apply_operator(op, seq.frames, amplitude, s, params, protect, seq.fps, background=background)
        m = invariant_report(seq.frames, out, seq.fps, protect, prep=prep, background=background)
        fl = flash_screen(out, seq.fps) if with_flash else {"status": "PASS", "general": {"max_transitions": 0}, "red": {"max_transitions": 0}}
        rows.append({"seed": s, "sequence_sha256": sequence_digest(out), "metrics": m, "flash": fl["status"]})
        if first_frames is None:
            first_frames = out
        if worst is None:
            worst = dict(m)
        else:
            for k in ("silhouette_iou_min", "edge_correlation_min", "perturbation_mean_abs", "changed_share_max"):
                worst[k] = min(worst[k], m[k])
            for k in ("path_drift_max_diag", "luma_drift_mean"):
                worst[k] = max(worst[k], m[k])
            if m["event_shift_frames"] is not None:
                worst["event_shift_frames"] = max(worst["event_shift_frames"] or 0, m["event_shift_frames"])
        if flash_worst is None or {"PASS": 0, "WARN": 1, "FAIL": 2}[fl["status"]] > {"PASS": 0, "WARN": 1, "FAIL": 2}[flash_worst["status"]]:
            flash_worst = fl
    checks = evaluate(worst, flash_worst, th)
    return {"amplitude": amplitude, "metrics_worst_case": worst, "flash": flash_worst["status"], "checks": checks,
            "visible": bool(worst["perturbation_mean_abs"] >= th["visible_mean_abs"] or worst["changed_share_max"] >= th["visible_share"]),
            "per_seed": rows, "notes": notes}, first_frames


def build_levels(a):
    if a.amplitudes:
        return [float(x) for x in a.amplitudes.split(",")]
    lo, hi, n = a.geometric.split(",") if a.geometric else LADDERS[a.operator]
    lo, hi, n = float(lo), float(hi), int(n)
    return [lo * (hi / lo) ** (i / (n - 1)) for i in range(n)] if n > 1 else [lo]


def cmd_operators(a):
    return {"tool": TOOL, "operation": "operators",
            "operators": [{"name": n, "amplitude": AMPLITUDE_MEANING[n], "default_ladder": list(LADDERS[n]), "parameters": DEFAULTS[n]} for n in ORDER],
            "status": "PASS", "findings": []}


def sheet_rows(seq, levels_frames, labels, cols, diff, gain):
    import numpy as np
    idx = pick_indices(len(seq), cols)
    rows, rl = [[seq.frames[i] for i in idx]], ["base"]
    for frames, label in zip(levels_frames, labels):
        rows.append([frames[i] for i in idx])
        rl.append(label)
        if diff:
            rows.append([np.clip(np.abs(frames[i] - seq.frames[i]) * gain, 0, 1) for i in idx])
            rl.append(f"|diff| x{gain:g}")
    return rows, rl, [f"{i / seq.fps:.2f}s" for i in idx]


def cmd_apply(a):
    seq = load_base(a)
    protect = load_protect(a, seq)
    params = parse_params(a.param)
    th = thresholds(a)
    amp_run, params_run = at_scale(a.operator, a.amplitude, params, a.probe_scale)
    bgm = load_background(a)
    level, frames = run_level(seq, a.operator, amp_run, [a.seed], params_run, protect, th, background=bgm)
    report = {"tool": TOOL, "operation": "apply", "base": seq.info(), "probe_scale": a.probe_scale, "operator": a.operator, "amplitude": a.amplitude,
              "amplitude_means": AMPLITUDE_MEANING[a.operator], "seed": a.seed, "parameters": params,
              "thresholds": th, "result": level, "findings": []}
    f = report["findings"]
    for name, ok in level["checks"].items():
        if not ok:
            f.append(finding("FAIL" if name == "flash" else "WARN", "invariant-" + name,
                             f"the {name.replace('_', ' ')} invariant does not hold at amplitude {a.amplitude:g}"))
    if not level["visible"]:
        f.append(finding("WARN", "not-visible", f"the instability changes the picture by {level['metrics_worst_case']['perturbation_mean_abs']:.4f} "
                         f"on average, below the visibility threshold {th['visible_mean_abs']}: raise the amplitude or choose another axis"))
    if frames is not None:
        if a.frames_dir:
            report["frames_written"] = len(write_frames(a.frames_dir, frames, "inst_", a.force))
        if a.gif:
            report["gif"] = write_gif(a.gif, frames, seq.durations_ms, 0, a.force)
        if a.sheet:
            rows, rl, cl = sheet_rows(seq, [frames], [f"{a.operator} {a.amplitude:g}"], 8, True, 4.0)
            report["sheet"] = write_png(a.sheet, contact_sheet(rows, rl, cl, cell=(130, 85)), a.force)
    report["sequence_sha256"] = level["per_seed"][0]["sequence_sha256"]
    report["status"] = overall(f)
    return report


def cmd_envelope(a):
    seq = load_base(a)
    protect = load_protect(a, seq)
    params = parse_params(a.param)
    th = thresholds(a)
    seeds = [int(s) for s in a.seeds.split(",")]
    amps = build_levels(a)
    levels, frames_by_level, findings = [], [], []
    bgm = load_background(a)
    prep = prepare_base(seq.frames, None, bgm)
    for amp in amps:
        amp_run, params_run = at_scale(a.operator, amp, params, a.probe_scale)
        lv, fr = run_level(seq, a.operator, amp_run, seeds, params_run, protect, th, prep=prep, background=bgm)
        lv["amplitude"] = amp
        lv["status"] = "PASS" if all(lv["checks"].values()) else ("FAIL" if not lv["checks"]["flash"] else "WARN")
        lv["reproduce"] = {"operator": a.operator, "amplitude": amp, "seeds": seeds, "parameters": params,
                           "base_sequence_sha256": sequence_digest(seq.frames)}
        levels.append(lv)
        frames_by_level.append(fr)
    holds = [all(l["checks"].values()) for l in levels]
    visible = [l["visible"] for l in levels]
    floor = next((l["amplitude"] for l in levels if l["visible"]), None)
    lowest_pass_run = None
    largest_ok = None
    for l, ok in zip(levels, holds):
        if ok:
            largest_ok = l["amplitude"]
        else:
            break
    edge = next((l for l in levels if not all(l["checks"].values())), None)
    edge_info = None if edge is None else {"amplitude": edge["amplitude"],
                                          "broken": [k for k, ok in edge["checks"].items() if not ok]}
    usable = [l["amplitude"] for l, ok, v in zip(levels, holds, visible) if ok and v]
    window = None if not usable else [usable[0], usable[-1]]
    non_mono = any(holds[i] and not holds[i - 1] for i in range(1, len(holds)))
    if floor is None:
        findings.append(finding("WARN", "never-visible", "no level reaches the visibility threshold; the instability is not "
                                "perceptible on these frames. Raise the amplitudes or choose another axis"))
    elif window is None:
        findings.append(finding("WARN", "no-usable-window", "the instability only becomes visible once an invariant has broken. "
                                "Spare the focal area with --protect, choose a gentler axis, or accept the broken invariant "
                                "explicitly and say so in the brief", visibility_floor=floor, failure_edge=edge_info))
    if non_mono:
        findings.append(finding("WARN", "non-monotonic", "an invariant holds again at a larger amplitude than one that failed; "
                                "treat the window as bounded by the first failure and check the intermediate levels by eye"))
    for l in levels:
        if not l["checks"]["flash"]:
            findings.append(finding("FAIL", "flash", f"amplitude {l['amplitude']:g} fails the flash screen: remove it from the range",
                                    amplitude=l["amplitude"]))
            break
    report = {"tool": TOOL, "operation": "envelope", "base": seq.info(), "probe_scale": a.probe_scale, "operator": a.operator,
              "amplitude_means": AMPLITUDE_MEANING[a.operator], "parameters": params, "seeds": seeds, "thresholds": th,
              "levels": levels,
              "envelope": {"visibility_floor": floor, "largest_amplitude_all_invariants_hold": largest_ok,
                           "failure_edge": edge_info, "usable_window": window},
              "findings": findings,
              "note": "the window is a measurement of these frames, seeds and thresholds; judge the result by watching it at "
                      "real size and speed, and test legibility with a reader where the brief needs it"}
    if a.sheet or a.gifs_dir:
        labels = [f"{a.operator} {l['amplitude']:.3g} [{l['status']}]" for l in levels]
        if a.sheet:
            rows, rl, cl = sheet_rows(seq, frames_by_level, labels, 8, a.diff, 4.0)
            report["sheet"] = write_png(a.sheet, contact_sheet(rows, rl, cl, cell=(120, 80)), a.force)
        if a.gifs_dir:
            report["gifs"] = []
            for l, fr in zip(levels, frames_by_level):
                report["gifs"].append(write_gif(Path(a.gifs_dir) / f"{a.operator}_a{l['amplitude']:.3g}.gif", fr, seq.durations_ms, 0, a.force))
    report["status"] = overall(findings)
    return report


def feature_vector(m, base_iou=None):
    cad = m["cadence_frames"] if m["cadence_frames"] is not None else 1.0
    coh = m["temporal_coherence_mean"] if m["temporal_coherence_mean"] is not None else 0.0
    lf = m["spatial_low_frequency_share"] if m["spatial_low_frequency_share"] is not None else 0.0
    return [min(1.0, m["perturbation_rms_mean"] * 10), coh, lf, min(1.0, math.log2(cad + 1) / 4), m["silhouette_iou_mean"],
            m["edge_correlation_mean"], min(1.0, m["path_drift_max_diag"] * 20)]


def cmd_cluster(a):
    import numpy as np
    base = load_base(a)
    protect = load_protect(a, base)
    th = thresholds(a)
    cands = []
    for item in a.candidate or []:
        if "=" not in item:
            raise ValueError(f"--candidate expects ID=PATH, got {item!r}")
        cid, path = item.split("=", 1)
        seq = load_sequence(path, a.fps)
        if len(seq) != len(base) or seq.size != base.size:
            raise ValueError(f"candidate {cid} must match the base in frame count and size")
        m = invariant_report(base.frames, seq.frames, base.fps, protect)
        fl = flash_screen(seq.frames, seq.fps)
        checks = evaluate(m, fl, th)
        cands.append({"id": cid, "metrics": m, "checks": checks, "flash": fl["status"], "features": feature_vector(m),
                      "frames": seq.frames})
    if len(cands) < 2:
        raise ValueError("give at least two --candidate ID=PATH")
    findings = []
    passing = [c for c in cands if all(c["checks"].values())]
    rejected = [{"id": c["id"], "broken": [k for k, ok in c["checks"].items() if not ok]} for c in cands if c not in passing]
    for r in rejected:
        findings.append(finding("WARN", "rejected-by-invariant", f"{r['id']} breaks {r['broken']}: a catastrophic failure is "
                                "rejected; irregularity that keeps every invariant is not", candidate=r["id"]))
    dist = {}
    for i, c in enumerate(passing):
        for d in passing[i + 1:]:
            dist[(c["id"], d["id"])] = float(np.sqrt(np.mean((np.array(c["features"]) - np.array(d["features"])) ** 2)))
    parent = {c["id"]: c["id"] for c in passing}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for (x, y), d in dist.items():
        if d < a.min_distance:
            parent[find(x)] = find(y)
    groups = {}
    for c in passing:
        groups.setdefault(find(c["id"]), []).append(c["id"])
    def isolation(cid):
        ds = [d for (x, y), d in dist.items() if cid in (x, y)]
        return min(ds) if ds else 0.0
    clusters = []
    for members in groups.values():
        keep = max(members, key=lambda cid: (isolation(cid), cid))
        clusters.append({"members": sorted(members), "kept": keep, "near_duplicates_dropped": sorted(set(members) - {keep})})
        if len(members) > 1:
            findings.append(finding("PASS", "near-duplicates", f"{sorted(members)} are one kind of anomaly; {keep} is kept"))
    return {"tool": TOOL, "operation": "cluster", "base": base.info(), "thresholds": th, "min_distance": a.min_distance,
            "clusters": sorted(clusters, key=lambda c: c["kept"]), "rejected": rejected,
            "pair_distances": {f"{x}|{y}": round(d, 4) for (x, y), d in dist.items()},
            "findings": findings or [finding("PASS", "all-distinct", "every candidate that passes is its own kind")],
            "status": overall(findings), "note": "distance compares the behaviour of the instability in each candidate (size, "
            "temporal coherence, smoothness, cadence, what survives); two seeds of one axis and amplitude are one kind"}


# ---------------------------------------------------------------- self-test
def textured_base(n=30, w=96, h=72):
    import numpy as np
    from _exp_io import stream
    from _exp_ops import value_noise
    tex = value_noise((h, w), 5.0, stream(1, "tex")) * 0.08
    yy, xx = np.mgrid[0:h, 0:w]
    frames = []
    for t in range(n):
        cx, cy = 20 + 56 * (t / (n - 1)), 36 + 12 * math.sin(2 * math.pi * t / n)
        f = np.full((h, w, 3), 0.25) + tex[..., None]
        f[(xx - cx) ** 2 + (yy - cy) ** 2 < 100] = (0.9, 0.8, 0.2)
        frames.append(np.clip(f, 0, 1))
    return frames


def self_test():
    import numpy as np
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone)
    ap = build_parser()
    checks = []
    frames = textured_base()
    seq = Sequence(frames, 24.0, source="synthetic")
    th = thresholds(ap.parse_args(["envelope", "--scene", "sketch", "--operator", "boil", "--amplitudes", "1"]))
    # 1. a boil ladder: visible from some amplitude, invariants fail from a larger one, window between
    amps = [0.05, 0.2, 0.5, 1.0, 2.0, 4.0, 8.0]
    levels = [run_level(seq, "boil", x, [1, 2], {"cadence": 3}, None, th)[0] for x in amps]
    ious = [l["metrics_worst_case"]["silhouette_iou_min"] for l in levels]
    assert all(ious[i] >= ious[i + 1] - 0.03 for i in range(len(ious) - 1)), ious
    vis = [l["visible"] for l in levels]
    assert not vis[0] and vis[-1], vis
    ok = [all(l["checks"].values()) for l in levels]
    assert ok[0] and not ok[-1], ok
    cad = [l["metrics_worst_case"]["cadence_frames"] for l in levels if l["visible"] and l["metrics_worst_case"]["cadence_frames"]]
    assert all(abs(c - 3.0) < 0.2 for c in cad), cad
    checks.append(f"boil ladder: silhouette overlap falls {ious[0]:.2f} to {ious[-1]:.2f}; invisible at 0.05, broken at 8; cadence read back as 3")
    # 2. recurrence: with a period the pattern returns exactly
    out, _ = apply_operator("boil", frames, 1.5, 2, {"cadence": 2, "period": 8})
    d = [(o - f)[:24, :24].ravel() for o, f in zip(out, frames)]
    assert float(np.corrcoef(d[0], d[8])[0, 1]) > 0.999 and abs(float(np.corrcoef(d[0], d[4])[0, 1])) < 0.5
    checks.append("bounded noise recurs at the stated period")
    # 3. protection spares the subject
    masks, _ = foreground(frames)
    protect = dilate(np.any(np.stack(masks), axis=0), 4)
    out, _ = apply_operator("boil", frames, 2.0, 3, {}, protect)
    prot = invariant_report(frames, out, 24.0, protect)
    free = invariant_report(frames, apply_operator("boil", frames, 2.0, 3, {})[0], 24.0, protect)
    assert prot["silhouette_iou_min"] > free["silhouette_iou_min"] + 0.1, (prot["silhouette_iou_min"], free["silhouette_iou_min"])
    assert prot["protected_to_outside_ratio"] < 0.25, prot["protected_to_outside_ratio"]
    checks.append(f"a protected focal area keeps the silhouette ({prot['silhouette_iou_min']:.2f} against {free['silhouette_iou_min']:.2f})")
    # 4. every operator runs, keeps size and count, and is deterministic for a seed
    amp = {"boil": 1.0, "jitter-time": 2.0, "registration": 1.5, "scanline": 0.4, "spectral": 0.2, "pyramid": 0.4, "diffuse": 3,
           "warp": 1.5, "echo": 0.5, "glitch": 4, "contour": 0.3, "motion-lines": 2.0}
    for name in ORDER:
        a1, _ = apply_operator(name, frames[:10], amp[name], 5)
        a2, _ = apply_operator(name, frames[:10], amp[name], 5)
        assert len(a1) == 10 and a1[0].shape == frames[0].shape, name
        assert all(np.array_equal(x, y) for x, y in zip(a1, a2)), name + " is not deterministic"
        assert all(np.isfinite(x).all() and x.min() >= 0 and x.max() <= 1 for x in a1), name
    checks.append(f"all {len(ORDER)} operators run, keep size and count, and repeat exactly for a seed")
    # 5. operators do what they say
    sp0, _ = apply_operator("spectral", frames[:4], 0.0, 1, {"mode": "noise"})
    assert max(float(np.abs(x - y).max()) for x, y in zip(sp0, frames)) < 1e-9, "zero-amplitude spectral edit is not identity"
    pr0, _ = apply_operator("pyramid", frames[:4], 0.0, 1, {})
    assert max(float(np.abs(x - y).max()) for x, y in zip(pr0, frames)) < 1e-9, "zero-gain pyramid edit is not identity"
    jt, notes = apply_operator("jitter-time", frames, 3.0, 4, {})
    assert max(abs(i - s) for i, s in enumerate(notes["source_index"])) <= 3 and notes["source_index"] == sorted(notes["source_index"])
    reg, _ = apply_operator("registration", frames[:3], 3.0, 1, {})
    assert np.allclose(reg[0][..., 1], frames[0][..., 1]), "green plate moved"
    checks.append("identity at zero amplitude for spectral and pyramid edits; time jitter bounded and monotonic; green plate fixed")
    # 6. the CLI paths: envelope on a generated rough, outputs refuse to overwrite, flash is a hard limit
    with tempfile.TemporaryDirectory(prefix="exp_probe_") as td:
        root = Path(td)
        args = ap.parse_args(["envelope", "--scene", "sketch", "--size", "128x72", "--frames", "16", "--operator", "warp",
                              "--amplitudes", "0.2,1,3,9", "--sheet", str(root / "env.png"), "--gifs-dir", str(root / "g")])
        r = cmd_envelope(args)
        assert r["envelope"]["visibility_floor"] is not None and (root / "env.png").exists() and len(list((root / "g").glob("*.gif"))) == 4
        try:
            cmd_envelope(args)
        except FileExistsError:
            checks.append("envelope on a generated rough writes a sheet and GIFs; a second run refuses to overwrite")
        else:
            raise AssertionError("overwrote without --force")
        write_frames(root / "base", frames)
        write_frames(root / "bad", [np.full(frames[0].shape, 0.0 if i % 2 == 0 else 1.0) for i in range(len(frames))])
        args = ap.parse_args(["apply", "--input", str(root / "base"), "--operator", "boil", "--amplitude", "1", "--sheet", str(root / "a.png")])
        rep = cmd_apply(args)
        assert rep["status"] in ("PASS", "WARN") and rep["sequence_sha256"]
        fl = flash_screen([np.full((150, 200, 3), 0.0 if i % 2 == 0 else 1.0) for i in range(24)], 24.0)
        assert fl["status"] == "FAIL"
        # 7. cluster: two seeds of one axis are one kind, a different axis is another, a broken one is rejected
        for name, op, amplitude, seed in (("b1", "boil", 1.0, 1), ("b2", "boil", 1.0, 2), ("w1", "warp", 1.0, 1), ("g1", "glitch", 14.0, 1)):
            out, _ = apply_operator(op, frames, amplitude, seed, {"cadence": 3} if op == "boil" else {})
            write_frames(root / name, out)
        args = ap.parse_args(["cluster", "--input", str(root / "base"), "--candidate", f"b1={root / 'b1'}", "--candidate", f"b2={root / 'b2'}",
                              "--candidate", f"w1={root / 'w1'}", "--candidate", f"g1={root / 'g1'}", "--min-distance", "0.1",
                              "--min-silhouette-iou", "0.6", "--max-path-drift", "0.05", "--max-event-shift", "6"])
        rc = cmd_cluster(args)
        kept = {c["kept"] for c in rc["clusters"]}
        grouped = [c["members"] for c in rc["clusters"] if len(c["members"]) > 1]
        assert ["b1", "b2"] in grouped, rc["clusters"]
        assert any(x["id"] == "g1" for x in rc["rejected"]), rc["rejected"]
        assert "w1" in kept
        checks.append("cluster keeps one of two seeds of the same axis, keeps the other axis, and rejects the glitch that breaks the silhouette")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    sp.add_parser("operators")
    def common(p, op=True):
        p.add_argument("--input")
        p.add_argument("--scene", choices=["sketch", "phase", "poke", "transform-study"])
        p.add_argument("--size")
        p.add_argument("--frames", type=int, default=48)
        p.add_argument("--fps", type=float, default=24.0)
        p.add_argument("--max-frames", type=int)
        p.add_argument("--probe-scale", type=float, default=1.0, help="analyse at this share of the frame size (for example 0.5 is four times faster); pixel amplitudes are scaled to match")
        p.add_argument("--protect", help="image mask, white = spared where the operator supports it (at the probe size)")
        p.add_argument("--protect-auto", action="store_true", help="spare the moving foreground")
        p.add_argument("--background", help="background for the subject mask: a colour (#rrggbb) or an image; default the temporal median, which loses a subject that rests for most of the clip")
        p.add_argument("--min-silhouette-iou", type=float, default=0.80)
        p.add_argument("--max-path-drift", type=float, default=0.02)
        p.add_argument("--max-event-shift", type=float, default=1.0)
        p.add_argument("--max-luma-drift", type=float, default=0.03)
        p.add_argument("--min-edge-correlation", type=float)
        p.add_argument("--visible-mean-abs", type=float, default=0.004, help="visible when the mean absolute change reaches this (about one 8-bit level) ...")
        p.add_argument("--visible-share", type=float, default=0.005, help="... or when this share of the frame changes by 0.08 (about 20 levels) or more in some frame")
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
    p = sp.add_parser("apply")
    common(p)
    p.add_argument("--operator", required=True, choices=ORDER)
    p.add_argument("--amplitude", type=float, required=True)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--param", action="append", help="operator parameter key=value (JSON values), repeatable")
    p.add_argument("--frames-dir")
    p.add_argument("--gif")
    p.add_argument("--sheet")
    p = sp.add_parser("envelope")
    common(p)
    p.add_argument("--operator", required=True, choices=ORDER)
    p.add_argument("--amplitudes", help="comma-separated amplitudes, ascending")
    p.add_argument("--geometric", help="low,high,count amplitudes spaced geometrically; default is a ladder chosen for the operator (see `operators`)")
    p.add_argument("--seeds", default="1")
    p.add_argument("--param", action="append")
    p.add_argument("--sheet")
    p.add_argument("--gifs-dir")
    p.add_argument("--diff", action="store_true", help="add an amplified difference row per level to the sheet")
    p = sp.add_parser("cluster")
    common(p)
    p.add_argument("--candidate", action="append", help="ID=PATH of a perturbed render of the base, repeatable")
    p.add_argument("--min-distance", type=float, default=0.15)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose operators, apply, envelope or cluster, or --self-test")
    gone = missing("numpy", "PIL")
    if gone:
        emit_json(not_run(TOOL, gone, a.cmd))
        return 0
    try:
        report = {"operators": cmd_operators, "apply": cmd_apply, "envelope": cmd_envelope, "cluster": cmd_cluster}[a.cmd](a)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, getattr(a, "output", None), getattr(a, "force", False))
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
