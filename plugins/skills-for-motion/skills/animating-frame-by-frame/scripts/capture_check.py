#!/usr/bin/env python3
"""Check a physical frame-by-frame capture (stop motion, pixilation, drawing under camera) before anyone cleans,
paints or composites it: numbering, camera settings, exposure, focus, misfires and accidental repeats.

Subcommands:
  audit  read every capture in a folder and report:
         - numbering: gaps against the plan's step, numbers claimed by two files, the expected count;
         - camera settings from EXIF (exposure time, aperture, ISO, white balance mode, exposure mode, focal
           length, body, lens): any that change between captures, and automatic exposure or white balance left
           on, the usual cause of frame-to-frame flicker;
         - size: every capture must match the first;
         - exposure: each frame's level in stops (trimmed mean of linear luminance, over the plan's reference
           region, ideally a grey card, else the whole frame), its steps between frames, and per-channel drift
           of the reference (white balance creeping with daylight or warming lamps);
         - focus: variance of the Laplacian over the focus region against the shot's median, which falls
           when focus slips, the lens is knocked or something moved during the exposure;
         - misfires: black or blown captures;
         - repeats: neighbours that are near-identical (a double trigger, or a pose not moved) unless the plan
           lists them as intended.
  list   the older check of a list of frame numbers alone: duplicates and missing numbers. Fractional numbers
         are refused instead of being silently truncated.

Usage:
  capture_check.py audit --frames captures/ [--pattern "*.jpg"] [--plan plan.json] [--output r.json] [--force]
  capture_check.py list FRAMES.json            (FRAMES.json: {"frames": [1, 2, 3, 5]})
  capture_check.py --self-test
The plan follows assets/capture-registration.schema.json and is checked against it. Requires numpy and Pillow;
EXIF is read when the files carry it (JPEG, TIFF and most camera files converted to them).
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _fbf_ops as ops  # noqa: E402
from _fbf_io import (emit_json, fail_report, finding, finite, list_frames, load_json, overall, read_image,  # noqa: E402
                     whole)
from _schema_check import require_valid  # noqa: E402
from frame_manifest import scan_names  # noqa: E402

TOOL = "capture_check"
EXIF_TAGS = {"ExposureTime": 33434, "FNumber": 33437, "ISO": 34855, "WhiteBalance": 41987, "ExposureMode": 41986,
             "FocalLength": 37386, "LensModel": 42036}


def read_settings(path):
    """Camera settings from EXIF, as plain values; missing tags are left out."""
    from PIL import Image
    out = {}
    try:
        with Image.open(path) as im:
            exif = im.getexif()
            if not exif:
                return out
            if 272 in exif:
                out["Model"] = str(exif[272]).strip()
            sub = exif.get_ifd(0x8769)
            for name, tag in EXIF_TAGS.items():
                if tag in sub:
                    value = sub[tag]
                    try:
                        value = round(float(value), 6)
                    except (TypeError, ValueError):
                        value = str(value).strip()
                    out[name] = value
    except OSError:
        return out
    return out


def _level(lin_y, usable=None):
    v = lin_y[usable] if usable is not None else lin_y.ravel()
    lo, hi = np.percentile(v, [5, 95])
    kept = v[(v >= lo) & (v <= hi)]
    return math.log2(max(float(kept.mean()) if kept.size else float(v.mean()), 1e-6))


def audit(folder, pattern="*", plan=None):
    plan = plan or {}
    if plan:
        require_valid(plan, "capture-registration.schema.json")
    paths = list_frames(folder, pattern)
    step = int(plan.get("step", 1))
    numbering = scan_names([p.name for p in paths], step)
    findings = [f for f in numbering["findings"] if f["status"] != "PASS"]
    if plan.get("expected_frames") and len(paths) != plan["expected_frames"]:
        findings.append(finding("WARN", "frame-count", f"{len(paths)} captures, the plan expects {plan['expected_frames']}: "
                                "find or reshoot the missing ones before cleanup", captures=len(paths)))
    ref_region = plan.get("reference_region")
    focus_region = plan.get("focus_region")
    rows, shape, previous = [], None, None
    settings_seen = {}
    repeats_ok = set(plan.get("intended_repeats", []))
    for i, p in enumerate(paths):
        array, info = read_image(p)
        if shape is None:
            shape = array.shape[:2]
            for name, region in (("reference_region", ref_region), ("focus_region", focus_region)):
                if region and (region[0] + region[2] > shape[1] or region[1] + region[3] > shape[0]):
                    raise ValueError(f"{name} {region} does not fit inside {shape[1]}x{shape[0]} captures")
        elif array.shape[:2] != shape:
            findings.append(finding("FAIL", "size-changed", f"{p.name} is {array.shape[1]}x{array.shape[0]}, not "
                                    f"{shape[1]}x{shape[0]}: the camera crop, orientation or resolution changed",
                                    frame=p.name))
            continue
        colour, _ = ops.rgb_of(array)
        lin = ops.srgb_decode(np.clip(colour, 0, 1))
        y = lin @ ops.LUMA_709
        row = {"frame": p.name, "bits": info["bits"]}
        row["level_stops"] = round(_level(y), 4)
        if ref_region:
            x0, y0, w, h = ref_region
            patch = lin[y0:y0 + h, x0:x0 + w].reshape(-1, 3)
            means = patch.mean(0)
            row["reference_stops"] = round(math.log2(max(float(means @ ops.LUMA_709), 1e-6)), 4)
            row["reference_rgb_ratio_stops"] = [round(math.log2(max(means[0], 1e-6) / max(means[1], 1e-6)), 4),
                                                round(math.log2(max(means[2], 1e-6) / max(means[1], 1e-6)), 4)]
            row["reference_clipped"] = round(float((patch.max(1) > 0.98).mean()), 4)
        g = ops.grey(array)
        if focus_region:
            x0, y0, w, h = focus_region
            g_focus = g[y0:y0 + h, x0:x0 + w]
        else:
            g_focus = g
        row["sharpness"] = round(ops.sharpness(g_focus), 3)
        mean = float(y.mean())
        if mean < 0.003 or float((y > 0.98).mean()) > 0.9:
            findings.append(finding("FAIL", "misfire", f"{p.name} is black or blown out: a misfire, a lamp failure "
                                    "or the wrong exposure; reshoot it", frame=p.name))
        if previous is not None:
            # A small puppet hardly moves the frame's mean, so count the pixels that changed by more than the
            # sensor noise (estimated from the median difference) instead.
            d = np.abs(g - previous) * 255
            threshold = max(6.0, 4.0 * float(np.median(d)))
            changed = float((d > threshold).mean())
            row["changed_fraction"] = round(changed, 5)
            number = numbering_number(p.name)
            if changed < 0.0005 and number not in repeats_ok:
                findings.append(finding("WARN", "repeat", f"{p.name} repeats the previous capture: a double trigger, "
                                        "or the pose was not moved. Delete it, or list it in intended_repeats",
                                        frame=p.name, changed_fraction=round(changed, 5)))
        previous = g
        s = read_settings(p)
        row["settings"] = s
        for k, v in s.items():
            settings_seen.setdefault(k, []).append((p.name, v))
        rows.append(row)
    # camera settings
    locked = set(plan.get("locked_settings", EXIF_TAGS.keys() | {"Model"}))
    changed = {}
    for k, values in settings_seen.items():
        distinct = sorted({str(v) for _, v in values})
        if len(distinct) > 1 and k in locked:
            first = values[0][1]
            changed[k] = {"values": distinct[:10], "first_change": next(n for n, v in values if v != first)}
    if changed:
        findings.append(finding("FAIL", "settings-changed", "camera settings changed between captures: "
                                + ", ".join(f"{k} at {v['first_change']}" for k, v in changed.items())
                                + ". Lock them (manual mode) and reshoot or match the affected frames", settings=changed))
    autos = []
    if any(v == 0 for _, v in settings_seen.get("ExposureMode", [])):
        autos.append("exposure")
    if any(v == 0 for _, v in settings_seen.get("WhiteBalance", [])):
        autos.append("white balance")
    if autos:
        findings.append(finding("WARN", "auto-left-on", f"automatic {' and '.join(autos)} recorded in EXIF: each capture "
                                "can meter differently and the sequence flickers. Use manual settings"))
    if not settings_seen:
        findings.append(finding("WARN", "no-exif", "no camera settings in these files: check the capture software's "
                                "settings log, or keep EXIF when converting"))
    # exposure steps and colour drift
    key = "reference_stops" if ref_region else "level_stops"
    levels = np.array([r[key] for r in rows if key in r])
    limit = float(plan.get("max_exposure_step_stops", 0.1 if ref_region else 0.2))
    if len(levels) > 1:
        steps = np.diff(levels)
        jumps = [rows[i + 1]["frame"] for i in np.flatnonzero(np.abs(steps) > limit)]
        exposure = {"measured_on": "reference region" if ref_region else "whole frame",
                    "range_stops": round(float(np.ptp(levels)), 4),
                    "step_rms_stops": round(float(np.sqrt(np.mean(steps ** 2))), 4), "jumps_at": jumps[:50]}
        if jumps:
            findings.append(finding("WARN", "exposure-jump", f"{len(jumps)} frame-to-frame steps exceed {limit} stops "
                                    f"on the {exposure['measured_on']}: lamp or daylight flicker, auto exposure, or a "
                                    "shadow from the animator. Deflicker on the grey card, or reshoot",
                                    frames=jumps[:30]))
        if not ref_region:
            findings.append(finding("WARN", "no-reference-region", "exposure was measured on the whole frame, which the "
                                    "moving subject changes too; add a grey card and give reference_region"))
    else:
        exposure = {}
    if ref_region and len(rows) > 1:
        ratios = np.array([r["reference_rgb_ratio_stops"] for r in rows])
        drift = np.ptp(ratios, axis=0)
        exposure["reference_colour_range_stops"] = [round(float(d), 4) for d in drift]
        if drift.max() > 0.08:
            findings.append(finding("WARN", "colour-drift", "the reference changes colour across the shot (red or blue "
                                    "against green): daylight, warming lamps or auto white balance. Fix the light, or "
                                    "deflicker per channel"))
        clipped = [r["frame"] for r in rows if r.get("reference_clipped", 0) > 0.05]
        if clipped:
            findings.append(finding("WARN", "reference-clipped", "the reference region clips in some frames; use a "
                                    "darker card or less exposure", frames=clipped[:20]))
    sharp = np.array([r["sharpness"] for r in rows])
    if len(sharp) > 2:
        median = float(np.median(sharp))
        drop = float(plan.get("max_sharpness_drop", 0.3))
        soft = [r["frame"] for r in rows if median > 0 and r["sharpness"] < (1 - drop) * median]
        exposure["sharpness_median"] = round(median, 3)
        if soft:
            findings.append(finding("WARN", "soft-frames", f"{len(soft)} captures are much softer than the shot's median "
                                    "on the focus region: focus slipped, the lens was touched, or something moved during "
                                    "the exposure. Inspect and reshoot", frames=soft[:30]))
    findings = findings or [finding("PASS", "capture-consistent", "numbering, settings, exposure, focus and misfires "
                                    "all within the plan; review the frames at speed before cleanup")]
    return {"tool": TOOL, "operation": "audit", "captures": len(paths), "numbering": numbering["sequences"],
            "exposure": exposure, "per_frame": rows, "findings": findings, "status": overall(findings)}


def numbering_number(name):
    import re
    m = re.match(r"^.*?(\d+)\.[^.]+$", name)
    return int(m.group(1)) if m else None


def list_mode(spec):
    frames = spec.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("frames must be a non-empty list of capture numbers")
    values = [whole(v, f"frames[{i}]") for i, v in enumerate(frames)]
    duplicates = sorted({v for v in values if values.count(v) > 1})
    missing = [n for n in range(min(values), max(values) + 1) if n not in set(values)]
    findings = []
    if duplicates:
        findings.append(finding("FAIL", "duplicates", "capture numbers appear twice", numbers=duplicates[:50]))
    if missing:
        findings.append(finding("WARN", "missing", "capture numbers are missing", numbers=missing[:50]))
    findings = findings or [finding("PASS", "continuous", "numbers run without gaps or repeats")]
    return {"tool": TOOL, "operation": "list", "first": min(values), "last": max(values), "count": len(values),
            "duplicates": duplicates, "missing": missing, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def _jpeg(path, array, exposure=0.008, wb=1, mode=1, iso=200):
    from PIL import Image
    im = Image.fromarray(np.round(np.clip(array, 0, 1) * 255).astype(np.uint8))
    exif = Image.Exif()
    exif[272] = "TestCam"
    ifd = exif.get_ifd(0x8769)
    ifd[33434] = exposure
    ifd[33437] = 5.6
    ifd[34855] = iso
    ifd[41987] = wb
    ifd[41986] = mode
    im.save(path, quality=95, exif=exif.tobytes())


def self_test():
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(3)
    h, w = 96, 128
    set_ = gaussian_filter(rng.random((h, w, 3)), (1.2, 1.2, 0)) * 0.6 + 0.2
    set_[8:24, 8:24] = 0.46                                # mid-grey card (code value)
    plan = {"shot": "t", "fps": 12, "expected_frames": 9, "reference_region": [10, 10, 12, 12],
            "focus_region": [40, 30, 60, 50], "max_exposure_step_stops": 0.1}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        good = root / "good"
        good.mkdir()
        for i in range(9):
            f = set_.copy()
            f[50:70, 30 + 6 * i:44 + 6 * i] = (0.8, 0.3, 0.2)   # the puppet moves
            _jpeg(good / f"cap_{i + 1:04d}.jpg", f)
        rep = audit(good, "*.jpg", plan)
        assert rep["status"] == "PASS", rep["findings"]
        bad = root / "bad"
        bad.mkdir()
        for i in range(9):
            f = set_.copy()
            f[50:70, 30 + 6 * i:44 + 6 * i] = (0.8, 0.3, 0.2)
            if i == 4:
                f = f * 1.25                                 # a lamp flickers up
            if i == 6:
                f = gaussian_filter(f, (2.5, 2.5, 0))        # focus slipped
            if i == 8:
                f = np.zeros_like(f)                         # misfire
            name = f"cap_{i + 1:04d}.jpg" if i != 7 else "cap_0010.jpg"
            _jpeg(bad / name, f, exposure=0.008 if i < 5 else 0.01, mode=0 if i == 3 else 1)
        _jpeg(bad / "cap_0011.jpg", np.zeros((h, w, 3)) + 0.0)
        (bad / "cap_0012.jpg").write_bytes((bad / "cap_0011.jpg").read_bytes())
        rep = audit(bad, "*.jpg", plan)
        codes = {f["code"] for f in rep["findings"]}
        expected = {"frame-gap", "frame-count", "settings-changed", "auto-left-on", "exposure-jump", "soft-frames",
                    "misfire", "repeat"}
        assert expected <= codes, (expected - codes, codes)
        try:
            audit(good, "*.jpg", {"shot": "t"})
            raise AssertionError("a plan without fps must be refused by the schema")
        except ValueError:
            pass
    lm = list_mode({"frames": [1, 2, 2, 5]})
    assert lm["duplicates"] == [2] and lm["missing"] == [3, 4] and lm["status"] == "FAIL"
    try:
        list_mode({"frames": [1, 1.9]})
        raise AssertionError("a fractional capture number must be refused")
    except ValueError:
        pass
    return {"tool": TOOL, "self_test": "PASS", "checks": ["clean capture", "gap", "count", "settings changed",
                                                          "auto exposure", "lamp flicker", "soft frame", "misfire",
                                                          "repeat", "plan schema", "number list", "fraction refused"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("audit")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*")
    p.add_argument("--plan")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("list")
    p.add_argument("spec")
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose audit or list, or --self-test")
    try:
        if args.cmd == "audit":
            report = audit(args.frames, args.pattern, load_json(args.plan) if args.plan else None)
            emit_json(report, args.output, args.force, [args.plan])
        else:
            report = list_mode(load_json(args.spec))
            emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
