#!/usr/bin/env python3
"""Measure a brand animation's timing signature from its frames, compare long and short forms, retime a short form around the signature, and check measured values against brand rules.

  measure  read an animation (PNG folder, GIF/APNG/WebP, or MP4/MOV/WebM through ffmpeg) and report when ink first appears,
           when the mark becomes identifiable (overlap with its settled frame, also at a small size), when motion peaks and
           stops, the rhythm of its motion pulses, an easing fit, overshoot and anticipation, and the loop seam
  compare  two measurements (or two animations): do the identity moment, order of events, rhythm and easing survive?
  retime   build a shorter (or longer) variant around the signature: the lead-in and the hold give way first, the signature
           window keeps its internal proportions, and the tool refuses a duration below the shortest faithful one
  check    evaluate rules (field, operator, value, with named exceptions) against a measurement or an authored motion record

Frames are measured as ink masks: alpha when the frames have it, otherwise difference from the background colour.
Writes only to explicit --output / --outdir, never over an input, and refuses to replace files without --force.
Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402

TOOL = "signature_timing"
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}


# ------------------------------------------------------------------------------------------------ frames

def natural(p):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def load_frames(src, fps=None, max_frames=3000):
    """Return (list of float RGBA arrays 0..1, list of durations in ms, info)."""
    from PIL import Image
    p = Path(src)
    info = {"source": str(p)}
    frames, durs = [], []
    if p.is_dir():
        files = sorted([f for f in p.iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")], key=natural)
        if not files:
            raise ValueError(f"no frames in {p}")
        meta = p / "frames.json"
        rows = json.loads(meta.read_text(encoding="utf-8-sig")).get("frames", []) if meta.exists() else []
        by_name = {r["file"]: r["duration_ms"] for r in rows}
        default = 1000.0 / (fps or 30.0)
        for f in files:
            with Image.open(f) as im:
                frames.append(np.asarray(im.convert("RGBA"), dtype=np.float32) / 255)
            durs.append(float(by_name.get(f.name, default)))
        info["timing"] = "frames.json" if by_name else f"constant {fps or 30} fps"
    elif p.suffix.lower() in VIDEO:
        ff, why = core.find_ffmpeg()
        if ff is None:
            raise ValueError(f"NOT RUN: reading {p.suffix} needs ffmpeg ({why})")
        tmp = Path(tempfile.mkdtemp(prefix="sig_frames_"))
        rate = fps or 30.0
        subprocess.run([ff, "-v", "error", "-i", str(p), "-vf", f"fps={rate}", str(tmp / "f%05d.png")], check=True, capture_output=True, timeout=600)
        files = sorted(tmp.glob("f*.png"), key=natural)
        for f in files:
            with Image.open(f) as im:
                frames.append(np.asarray(im.convert("RGBA"), dtype=np.float32) / 255)
            durs.append(1000.0 / rate)
        info["timing"] = f"video resampled at {rate} fps through ffmpeg"
    else:
        with Image.open(p) as im:
            n = getattr(im, "n_frames", 1)
            for i in range(n):
                im.seek(i)
                frames.append(np.asarray(im.convert("RGBA"), dtype=np.float32) / 255)
                durs.append(float(im.info.get("duration", 100) or 100))
            info["loop"] = im.info.get("loop")
        info["timing"] = "container delays"
    if len(frames) > max_frames:
        raise ValueError(f"{len(frames)} frames; raise --max-frames or pass a shorter clip")
    shape = frames[0].shape
    if any(f.shape != shape for f in frames):
        raise ValueError("frames differ in size")
    return frames, durs, info


def ink_masks(frames, background="auto", threshold=0.08):
    """Soft ink masks (float 0..1) per frame and the description of how they were found."""
    has_alpha = any(float(f[..., 3].min()) < 0.99 for f in frames)
    if has_alpha:
        return [f[..., 3] for f in frames], "alpha channel"
    if background == "auto":
        bg = np.median(np.stack([frames[0][0, 0], frames[0][0, -1], frames[0][-1, 0], frames[0][-1, -1]]), axis=0)[:3]
    else:
        c = core.parse_colour(background)
        bg = np.array(c[:3])
    masks = [(np.abs(f[..., :3] - bg).max(axis=2) > threshold).astype(np.float32) for f in frames]
    return masks, f"difference from background colour {core.to_hex(bg)}"


def shrink(mask, size):
    from PIL import Image
    h, w = mask.shape
    s = size / max(h, w)
    if s >= 1:
        return mask
    im = Image.fromarray((mask * 255).astype(np.uint8)).resize((max(1, round(w * s)), max(1, round(h * s))), Image.BOX)
    return np.asarray(im, dtype=np.float32) / 255


# ------------------------------------------------------------------------------------------------ measure

def pulses(delta, times, eps, gap_tol):
    """Contiguous runs where delta exceeds eps, bridging gaps shorter than gap_tol seconds."""
    on = delta > eps
    runs = []
    i = 0
    n = len(on)
    while i < n:
        if on[i]:
            j = i
            while j + 1 < n and on[j + 1]:
                j += 1
            runs.append([i, j])
            i = j + 1
        else:
            i += 1
    merged = []
    for r in runs:
        if merged and times[r[0]] - times[merged[-1][1]] <= gap_tol:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    out = []
    for a, b in merged:
        seg = delta[a:b + 1]
        pk = a + int(np.argmax(seg))
        out.append({"start_s": round(float(times[a]), 4), "end_s": round(float(times[b]), 4), "peak_s": round(float(times[pk]), 4)})
    return out


def fit_easing(t, progress):
    """Least-squares match of a 0..1 progress curve to the named CSS easings."""
    best = None
    for name, p in core.NAMED_EASES.items():
        fn = core.cubic_bezier_ease(*p)
        err = float(np.sqrt(np.mean([(fn(x) - y) ** 2 for x, y in zip(t, progress)])))
        if best is None or err < best[1]:
            best = (name, err)
    return {"name": best[0], "rms": round(best[1], 4)}


def measure(frames, durs, size_small=None, iou_theta=0.9, eps=0.0002, gap_tol=0.12, background="auto", fps=None):
    masks, basis = ink_masks(frames, background)
    n = len(masks)
    times = np.concatenate([[0.0], np.cumsum(durs[:-1])]) / 1000.0
    total = float(sum(durs) / 1000.0)
    final = masks[-1] >= 0.5
    areas = np.array([float((m >= 0.5).sum()) for m in masks])
    final_area = max(float(final.sum()), 1.0)
    H, W = masks[0].shape
    cent, boxes = [], []
    for m in masks:
        b = core.mask_bounds(m >= 0.5)
        boxes.append(b)
        c = core.mask_centroid(m) if m.sum() > 0 else None
        cent.append(c)
    fc = cent[-1] or (W / 2, H / 2)
    ious = np.array([core.iou(m >= 0.5, final) for m in masks])
    delta = np.zeros(n)
    for i in range(1, n):
        delta[i] = float(np.abs(masks[i] - masks[i - 1]).mean())
    scale = np.sqrt(areas / final_area)
    diag = math.hypot(W, H)
    offset = np.array([math.hypot((c[0] - fc[0]), (c[1] - fc[1])) / diag if c else np.nan for c in cent])

    def first(cond):
        idx = np.flatnonzero(cond)
        return None if len(idx) == 0 else float(times[idx[0]])

    def sustained(series, theta):
        ok = series >= theta
        for i in range(n):
            if ok[i:].all():
                return float(times[i])
        return None

    first_ink = first(areas >= 0.02 * final_area)
    moving = np.flatnonzero(delta > eps)
    onset = float(times[moving[0]]) if len(moving) else None
    settle = float(times[moving[-1]]) if len(moving) else None
    sig = {"frames": n, "duration_s": round(total, 4), "fps_effective": round(n / total, 2) if total else None, "size_px": [W, H], "ink_basis": basis,
           "first_ink_s": first_ink, "onset_s": onset, "identity_s": sustained(ious, iou_theta), "half_identity_s": sustained(ious, 0.5),
           "peak_motion_s": float(times[int(np.argmax(delta))]) if n > 1 else None, "settle_s": settle,
           "hold_s": None if settle is None else round(total - settle, 4), "identity_iou_threshold": iou_theta}
    if sig["identity_s"] is not None and total:
        sig["identity_fraction_of_duration"] = round(sig["identity_s"] / total, 4)
    sig["pulses"] = pulses(delta, times, eps, gap_tol)
    pl = sig["pulses"]
    sig["rhythm"] = {"pulse_count": len(pl),
                     "intervals_fraction": [round((pl[i + 1]["start_s"] - pl[i]["end_s"]) / total, 4) for i in range(len(pl) - 1)] if total else [],
                     "pulse_lengths_fraction": [round((p["end_s"] - p["start_s"]) / total, 4) for p in pl] if total else []}
    if sig["identity_s"] is not None and onset is not None and sig["identity_s"] > onset + 1e-6:
        w = (times >= onset) & (times <= sig["identity_s"])
        t = (times[w] - onset) / max(sig["identity_s"] - onset, 1e-9)
        pr = np.clip(ious[w], 0, 1)
        pr = (pr - pr.min()) / max(pr.max() - pr.min(), 1e-9)
        if len(t) >= 4:
            sig["build_easing_fit"] = fit_easing(t, pr)
    over = float(scale.max() - 1.0)
    before = scale[:max(int(np.argmax(scale)), 1)]
    sig["overshoot_pct"] = round(100 * max(over, 0.0), 2)
    sig["anticipation_dip_pct"] = round(100 * max(0.0, float(1 - before[before > 0.05].min())) if (before > 0.05).any() and np.argmax(scale) > 0 and onset is not None and before[before > 0.05].min() < scale[int(np.argmax(delta <= eps)):].min() else 0.0, 2)
    sig["position_travel_fraction_of_diagonal"] = round(float(np.nanmax(offset)), 4)
    sig["loop_seam"] = {"last_vs_first_mask_difference": round(float(np.abs(masks[-1] - masks[0]).mean()), 5),
                        "typical_step_difference": round(float(np.median(delta[1:])) if n > 2 else 0.0, 5)}
    if size_small:
        small = [shrink(m, size_small) for m in masks]
        fin = small[-1] >= 0.5
        ious_s = np.array([core.iou(m >= 0.5, fin) for m in small])
        sig["small"] = {"size_px": size_small, "identity_s": sustained(ious_s, iou_theta), "half_identity_s": sustained(ious_s, 0.5),
                        "final_ink_fraction": round(float(fin.mean()), 4)}
        if sig["small"]["identity_s"] is not None and sig["identity_s"] is not None and sig["small"]["identity_s"] > sig["identity_s"] + 0.05:
            sig["small"]["later_than_full_size_by_s"] = round(sig["small"]["identity_s"] - sig["identity_s"], 4)
    sig["series"] = {"t": [round(float(x), 4) for x in times], "identity_iou": [round(float(x), 4) for x in ious], "scale": [round(float(x), 4) for x in scale]}
    return sig


def flat_motion(sig):
    """Fields rules may reference, flattened from a measurement."""
    out = {k: v for k, v in sig.items() if k != "series"}
    out["duration"] = sig.get("duration_s")
    out["overshoot"] = sig.get("overshoot_pct", 0) / 100.0
    out["pulse_count"] = sig.get("rhythm", {}).get("pulse_count")
    out["easing"] = (sig.get("build_easing_fit") or {}).get("name")
    return out


# ------------------------------------------------------------------------------------------------ compare

def compare_sig(a, b, tol):
    findings = []
    rows = []
    for key in ("identity_s", "settle_s", "onset_s"):
        va, vb = a.get(key), b.get(key)
        if va is None or vb is None:
            continue
        fa, fb = va / a["duration_s"], vb / b["duration_s"]
        rows.append({"event": key, "A_fraction": round(fa, 3), "B_fraction": round(fb, 3), "difference": round(fb - fa, 3)})
        if abs(fb - fa) > tol:
            later = "later" if fb > fa else "earlier"
            findings.append(core.finding("WARN", f"{key}-moved", f"{key} falls {abs(fb - fa):.0%} of the duration {later} in B than in A",
                                         A=round(fa, 3), B=round(fb, 3), fix="move the signature earlier in the short form, or protect its window when retiming" if key == "identity_s" and fb > fa else None))
    order = lambda s: [k for k, _ in sorted(((k, s.get(k)) for k in ("onset_s", "peak_motion_s", "identity_s", "settle_s") if s.get(k) is not None), key=lambda t: t[1])]
    if order(a) != order(b):
        findings.append(core.finding("WARN", "order-changed", "events occur in a different order", A=order(a), B=order(b)))
    pa, pb = a["rhythm"]["pulse_count"], b["rhythm"]["pulse_count"]
    if pa != pb:
        findings.append(core.finding("WARN", "pulse-count", f"{pa} motion pulses in A, {pb} in B; a pulse of the rhythm was dropped or added"))
    else:
        d = float(np.mean(np.abs(np.array(a["rhythm"]["intervals_fraction"] + a["rhythm"]["pulse_lengths_fraction"]) - np.array(b["rhythm"]["intervals_fraction"] + b["rhythm"]["pulse_lengths_fraction"])))) if pa else 0.0
        rows.append({"event": "rhythm_distance", "value": round(d, 4)})
        if d > tol / 2:
            findings.append(core.finding("WARN", "rhythm-changed", f"pulse lengths and gaps differ by {d:.3f} of the duration on average"))
    ea, eb = (a.get("build_easing_fit") or {}).get("name"), (b.get("build_easing_fit") or {}).get("name")
    if ea and eb and ea != eb:
        findings.append(core.finding("WARN", "easing-changed", f"the build eases as {ea} in A and {eb} in B"))
    if abs(a.get("overshoot_pct", 0) - b.get("overshoot_pct", 0)) > 5:
        findings.append(core.finding("WARN", "overshoot-changed", f"overshoot {a.get('overshoot_pct')}% in A and {b.get('overshoot_pct')}% in B"))
    if b.get("small") and b["small"].get("later_than_full_size_by_s"):
        findings.append(core.finding("WARN", "small-size-late", f"at {b['small']['size_px']}px the mark is identifiable {b['small']['later_than_full_size_by_s']}s later than at full size"))
    return {"rows": rows, "findings": findings}


# ------------------------------------------------------------------------------------------------ retime

def retime_map(sig, T, mode, lead_max_fraction, hold_min, min_speed_ratio):
    D = sig["duration_s"]
    if mode == "uniform":
        return (lambda t: t * D / T), None, []
    onset = sig.get("onset_s") or 0.0
    ident = sig.get("identity_s")
    settle = sig.get("settle_s") or D
    if ident is None:
        raise ValueError("the animation never becomes identifiable at the chosen threshold; lower --iou-theta or measure first")
    win_end = max(ident, min(settle, D))
    window = max(win_end - onset, 1e-6)
    lead_new = min(onset, lead_max_fraction * T)
    k_max = 1.0 / min_speed_ratio
    minimum = lead_new + window / k_max + hold_min
    findings = []
    avail = T - lead_new - hold_min
    if avail < window / k_max - 1e-9:
        raise ValueError(f"the signature cannot be kept at {T}s: the shortest faithful duration is {minimum:.2f}s "
                         f"(lead {lead_new:.2f}s + signature window {window:.2f}s at no more than {k_max:.2f}x speed + hold {hold_min}s)")
    win_new = min(window, avail)
    hold_new = T - lead_new - win_new
    if win_new < window - 1e-9:
        findings.append(core.finding("WARN", "window-speed-up", f"the signature window runs {window / win_new:.2f}x faster than in the original", factor=round(window / win_new, 3)))
    src_keys = [0.0, onset, win_end, D]
    out_keys = [0.0, lead_new, lead_new + win_new, T]
    return (lambda t: float(np.interp(t, out_keys, src_keys))), {"lead_s": round(lead_new, 4), "window_s": round(win_new, 4), "hold_s": round(hold_new, 4),
                                                                  "minimum_faithful_duration_s": round(minimum, 4)}, findings


def cmd_retime(a):
    frames, durs, info = load_frames(a.input, a.fps, a.max_frames)
    sig = measure(frames, durs, a.small, a.iou_theta, background=a.background)
    T = core.finite(a.duration, "--duration", 0.1)
    mp, parts, findings = retime_map(sig, T, a.mode, a.lead_max, a.hold_min, a.min_speed_ratio)
    fps = a.out_fps or (1000.0 / np.median(durs) if len(durs) else 30.0)
    n = max(1, int(round(T * fps)))
    src_t = np.concatenate([[0.0], np.cumsum(durs)]) / 1000.0
    from PIL import Image
    outdir = Path(a.outdir)
    rows, new_frames, written = [], [], []
    for i in range(n):
        t_out = (i + 0.5) / fps if a.mode == "uniform" else min(i / fps, T)
        ts = min(max(mp(t_out), 0.0), src_t[-1] - 1e-6)
        k = int(np.searchsorted(src_t, ts, side="right") - 1)
        k = min(max(k, 0), len(frames) - 1)
        arr = frames[k]
        new_frames.append(arr)
        name = f"frame-{i:05d}.png"
        written.append(core.save_image(Image.fromarray((arr * 255).round().astype(np.uint8)), outdir / name, a.force, [a.input]))
        rows.append({"file": name, "t": round(i / fps, 5), "source_frame": k, "source_t": round(float(ts), 4), "duration_ms": round(1000.0 / fps, 4)})
    written.append(core.write_text(outdir / "frames.json", json.dumps({"fps": fps, "frames": rows, "mode": a.mode, "source": str(a.input)}, indent=2) + "\n", a.force, [a.input]))
    new_sig = measure(new_frames, [1000.0 / fps] * n, a.small, a.iou_theta, background=a.background)
    cmp = compare_sig(sig, new_sig, a.tolerance)
    findings = list(findings) + cmp["findings"]
    return {"tool": TOOL, "status": core.overall(findings), "mode": a.mode, "target_duration_s": T, "frames": n, "fps": round(fps, 3), "plan": parts,
            "original": {k: sig.get(k) for k in ("duration_s", "onset_s", "identity_s", "settle_s", "hold_s", "identity_fraction_of_duration")},
            "retimed": {k: new_sig.get(k) for k in ("duration_s", "onset_s", "identity_s", "settle_s", "hold_s", "identity_fraction_of_duration")},
            "comparison": cmp["rows"], "findings": findings, "written": len(written), "outdir": str(outdir)}


# ------------------------------------------------------------------------------------------------ check (brand rules)

def get_path(obj, path):
    cur = obj
    for part in str(path).split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None, False
        cur = cur[part]
    return cur, True


def test_rule(actual, op, expected):
    if op == "exists":
        return (actual is not None) == bool(expected)
    if op == "==":
        return actual == expected
    if op == "!=":
        return actual != expected
    if op == "in":
        return actual in expected
    if op == "not-in":
        return actual not in expected
    a, e = core.finite(actual, "actual"), core.finite(expected, "expected")
    return {"<=": a <= e, ">=": a >= e, "<": a < e, ">": a > e}[op]


def run_rules(motion, rules, exceptions):
    findings, rows = [], []
    ex = {}
    for e in exceptions:
        if isinstance(e, dict):
            ex[str(e["id"])] = e.get("reason", "")
        else:
            ex[str(e)] = ""
    for i, r in enumerate(rules):
        rid = str(r.get("id", i))
        op = r.get("op", "==")
        if op not in ("==", "!=", "<=", ">=", "<", ">", "in", "not-in", "exists"):
            raise ValueError(f"rule {rid}: unsupported operator {op!r}")
        actual, present = get_path(motion, r["field"])
        if not present and op != "exists":
            findings.append(core.finding("WARN", "field-missing", f"rule {rid}: {r['field']} is not in the measurement or record, so the rule was not evaluated"))
            rows.append({"id": rid, "field": r["field"], "evaluated": False})
            continue
        ok = test_rule(actual, op, r.get("value"))
        used = rid in ex and not ok
        if not ok and not used:
            findings.append(core.finding("FAIL", "brand-rule", f"rule {rid}: {r['field']} is {actual!r}, which breaks {op} {r.get('value')!r}", field=r["field"]))
        if used:
            findings.append(core.finding("WARN", "exception-used", f"rule {rid} is waived" + (f": {ex[rid]}" if ex[rid] else "; give the exception a reason"), id=rid))
        rows.append({"id": rid, "field": r["field"], "actual": actual, "operator": op, "expected": r.get("value"), "pass": ok, "exception_used": used})
    unknown = sorted(set(ex) - {str(r.get("id", i)) for i, r in enumerate(rules)})
    if unknown:
        findings.append(core.finding("WARN", "unknown-exception", f"exceptions name rules that do not exist: {unknown}"))
    return rows, findings


def cmd_check(a):
    spec = core.load_json(a.rules)
    rules = spec.get("rules", spec.get("items"))
    if not isinstance(rules, list):
        raise ValueError("the rules file needs a 'rules' list")
    motion = dict(spec.get("motion", {}))
    if a.measurement:
        m = core.load_json(a.measurement)
        motion.update(flat_motion(m) if "frames" in m else m)
    if not motion:
        raise ValueError("no motion values: give --measurement from 'measure', or a 'motion' object in the rules file")
    exceptions = list(spec.get("active_exceptions", [])) + [e for e in (a.exceptions or "").split(",") if e]
    rows, findings = run_rules(motion, rules, exceptions)
    return {"tool": TOOL, "status": core.overall(findings), "rules": rows, "findings": findings}


# ------------------------------------------------------------------------------------------------ commands

def sig_from_args(src, a):
    p = Path(src)
    if p.suffix.lower() == ".json" and not p.is_dir():
        d = core.load_json(p)
        if "frames" in d and "duration_s" in d:
            return d
    frames, durs, info = load_frames(p, a.fps, a.max_frames)
    s = measure(frames, durs, a.small, a.iou_theta, background=a.background)
    s["input"] = info
    return s


def cmd_measure(a):
    sig = sig_from_args(a.input, a)
    findings = []
    if sig.get("identity_s") is None:
        findings.append(core.finding("WARN", "never-identifiable", f"no moment from which the animation stays within {a.iou_theta} overlap of its settled frame"))
    elif sig.get("identity_fraction_of_duration", 0) > 0.7:
        findings.append(core.finding("WARN", "late-identity", f"the mark is identifiable only at {sig['identity_fraction_of_duration']:.0%} of the duration; a short form may be gone before it arrives"))
    if sig["loop_seam"]["last_vs_first_mask_difference"] <= 1e-4 and sig["frames"] > 2:
        findings.append(core.finding("WARN", "repeated-endpoint", "the last frame equals the first; looping will hold that frame twice"))
    out = dict(sig)
    if not a.series:
        out.pop("series", None)
    out.update({"tool": TOOL, "status": core.overall(findings), "findings": findings})
    if a.output:
        core.write_text(a.output, json.dumps(out, indent=2, default=core._json_default) + "\n", a.force, [a.input])
    return out


def cmd_compare(a):
    sa, sb = sig_from_args(a.a, a), sig_from_args(a.b, a)
    res = compare_sig(sa, sb, a.tolerance)
    return {"tool": TOOL, "status": core.overall(res["findings"]), "A": {k: sa.get(k) for k in ("duration_s", "onset_s", "identity_s", "settle_s", "hold_s")},
            "B": {k: sb.get(k) for k in ("duration_s", "onset_s", "identity_s", "settle_s", "hold_s")}, "comparison": res["rows"], "findings": res["findings"]}


# ------------------------------------------------------------------------------------------------ self test

def synth_frames(duration=1.2, fps=20, size=64, delay=0.3, build=0.5, hold=True):
    """A ring that grows from 30% to its full size with overshoot, then holds: known onset and identity."""
    from PIL import Image, ImageDraw
    n = int(duration * fps)
    frames, durs = [], []
    for i in range(n):
        t = i / fps
        u = min(max((t - delay) / build, 0), 1)
        e = 1 - (1 - u) ** 3
        s = 0.3 + 0.7 * e + 0.5 * math.sin(math.pi * u) * (1 - u)
        im = Image.new("RGBA", (size, size), (255, 255, 255, 255))
        d = ImageDraw.Draw(im)
        r = size * 0.4 * s
        d.ellipse([size / 2 - r, size / 2 - r, size / 2 + r, size / 2 + r], outline=(10, 60, 150, 255), width=max(2, int(size * 0.08)))
        d.ellipse([size / 2 - r * 0.2, size / 2 - r * 0.2, size / 2 + r * 0.2, size / 2 + r * 0.2], fill=(240, 90, 40, 255))
        frames.append(np.asarray(im, dtype=np.float32) / 255)
        durs.append(1000 / fps)
    return frames, durs


def write_frames(frames, durs, folder):
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, f in enumerate(frames):
        Image.fromarray((f * 255).round().astype(np.uint8)).save(folder / f"frame-{i:05d}.png")
        rows.append({"file": f"frame-{i:05d}.png", "duration_ms": durs[i]})
    (folder / "frames.json").write_text(json.dumps({"frames": rows}), encoding="utf-8")


class _A:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def self_test():
    frames, durs = synth_frames()
    sig = measure(frames, durs, 16)
    assert abs(sig["duration_s"] - 1.2) < 1e-6 and sig["frames"] == 24
    assert 0.25 <= sig["onset_s"] <= 0.40 and sig["identity_s"] is not None and sig["onset_s"] < sig["identity_s"] <= 0.85, sig
    assert sig["overshoot_pct"] > 1, sig["overshoot_pct"]
    assert sig["rhythm"]["pulse_count"] >= 1, sig["rhythm"]
    assert sig["small"]["identity_s"] is not None, sig["small"]
    rows, findings = run_rules(flat_motion(sig), [{"id": "d", "field": "duration", "op": "<=", "value": 2.0}, {"id": "o", "field": "overshoot", "op": "<=", "value": 0.01},
                                                  {"id": "missing", "field": "nope.x", "op": "==", "value": 1}], [])
    assert [f["code"] for f in findings] == ["brand-rule", "field-missing"], findings
    rows, findings = run_rules(flat_motion(sig), [{"id": "o", "field": "overshoot", "op": "<=", "value": 0.01}], [{"id": "o", "reason": "hero open only"}])
    assert findings[0]["code"] == "exception-used" and "hero open only" in findings[0]["message"]
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        write_frames(frames, durs, td / "long")
        base = dict(input=str(td / "long"), fps=None, max_frames=3000, small=16, iou_theta=0.9, background="auto", force=False, tolerance=0.15, hold_min=0.3,
                    lead_max=0.1, min_speed_ratio=0.6, out_fps=20, mode="signature", duration=0.8)
        r = cmd_retime(_A(**base, outdir=str(td / "short")))
        assert r["status"] in ("PASS", "WARN") and r["plan"]["window_s"] > 0 and (td / "short" / "frames.json").exists(), r
        short_frac = r["retimed"]["identity_s"] / r["retimed"]["duration_s"]
        base_u = dict(base, mode="uniform")
        ru = cmd_retime(_A(**base_u, outdir=str(td / "uni")))
        # refuses a duration below the shortest faithful one
        try:
            cmd_retime(_A(**dict(base, duration=0.3), outdir=str(td / "tiny")))
            raise AssertionError("accepted an unfaithful duration")
        except ValueError as exc:
            assert "shortest faithful duration" in str(exc)
        try:
            cmd_retime(_A(**base, outdir=str(td / "short")))
            raise AssertionError("overwrote frames")
        except FileExistsError:
            pass
        m = cmd_measure(_A(input=str(td / "long"), fps=None, max_frames=3000, small=None, iou_theta=0.9, background="auto", series=False, output=str(td / "sig.json"), force=False))
        assert "series" not in m and (td / "sig.json").exists()
        rules = {"rules": [{"id": "dur", "field": "duration", "op": "<=", "value": 2}, {"id": "ident", "field": "identity_s", "op": "<=", "value": 0.9}]}
        (td / "rules.json").write_text(json.dumps(rules), encoding="utf-8")
        c = cmd_check(_A(rules=str(td / "rules.json"), measurement=str(td / "sig.json"), exceptions=None))
        assert c["status"] == "PASS", c
        c = cmd_compare(_A(a=str(td / "long"), b=str(td / "short"), fps=20, max_frames=3000, small=None, iou_theta=0.9, background="auto", tolerance=0.15))
        assert "comparison" in c and c["B"]["duration_s"] < c["A"]["duration_s"]
        assert short_frac > 0 and ru["retimed"]["identity_s"] is not None
    return {"self_test": "PASS", "checks": 10}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    sp = ap.add_subparsers(dest="cmd")

    def common(p, frames=True):
        if frames:
            p.add_argument("--fps", type=float, help="frame rate for folders without frames.json and for video")
            p.add_argument("--max-frames", type=int, default=3000)
            p.add_argument("--small", type=int, help="also measure identity at this size in pixels (long side)")
            p.add_argument("--iou-theta", type=float, default=0.9, help="overlap with the settled frame that counts as identifiable")
            p.add_argument("--background", default="auto", help="background colour for opaque frames (auto reads the corners)")

    p = sp.add_parser("measure", help="measure the timing signature of an animation")
    p.add_argument("input", help="PNG folder, GIF/APNG/WebP, or MP4/MOV/WebM")
    common(p)
    p.add_argument("--series", action="store_true", help="include the per-frame series in the report")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_measure)
    p = sp.add_parser("compare", help="compare two animations or two saved measurements")
    p.add_argument("a")
    p.add_argument("b")
    common(p)
    p.add_argument("--tolerance", type=float, default=0.15, help="largest shift of an event, as a fraction of the duration")
    p.set_defaults(fn=cmd_compare)
    p = sp.add_parser("retime", help="build a variant at another duration around the signature window")
    p.add_argument("input")
    common(p)
    p.add_argument("--duration", type=float, required=True, help="target length in seconds")
    p.add_argument("--mode", choices=["signature", "uniform"], default="signature", help="uniform is the plain speed change, for comparison")
    p.add_argument("--hold-min", type=float, default=0.4, help="shortest final hold in seconds")
    p.add_argument("--lead-max", type=float, default=0.1, help="largest share of the new duration spent before the first motion")
    p.add_argument("--min-speed-ratio", type=float, default=0.6, help="slowest the window may run relative to a speed-up limit: 0.6 allows 1.67x faster")
    p.add_argument("--tolerance", type=float, default=0.15)
    p.add_argument("--out-fps", type=float)
    p.add_argument("--outdir", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_retime)
    p = sp.add_parser("check", help="evaluate brand-motion rules against a measurement or an authored record")
    p.add_argument("--rules", required=True, help='JSON {"rules": [{"id", "field", "op", "value"}], "active_exceptions": [...], "motion": {...}}')
    p.add_argument("--measurement", help="JSON written by 'measure --output'")
    p.add_argument("--exceptions", help="comma-separated rule ids to waive")
    p.set_defaults(fn=cmd_check)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        if not a.cmd:
            ap.error("choose a command or --self-test")
        report = a.fn(a)
        print(json.dumps(report, indent=2, default=core._json_default))
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
