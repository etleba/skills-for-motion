#!/usr/bin/env python3
"""Hold a locked look steady across shots and through pipeline changes.

Subcommands
  params     compare the parameters each shot actually uses with the locked values and tolerances
             (numeric and categorical); a shot-specific deviation declared as an exception, with its reason,
             is reported as declared rather than as drift. This is the original consistency check.
  signature  measure a look signature on reference frames and on shot frames, and report drift by
             component: exposure (median, in stops), contrast range (stops), clipping, crushed blacks, chroma
             (Oklab), dominant hue, fine and mid detail (what a denoiser or texture filter changes), and the
             white balance of a neutral region when one is given.
  regress    compare frames rendered before and after a pipeline change (renderer, denoiser, colour config,
             asset update) frame by frame: CIEDE2000 mean, 95th percentile and maximum, the share of pixels
             changed beyond a threshold, detail change, exposure change, optional whole-frame alignment, and a
             heat map per frame. Frames pair by file name (missing counterparts are named) or, with
             --match order, by sorted position when the names carry a version.

Usage
  look_lock.py params --spec lock.json [--output r.json] [--force]
  look_lock.py signature --reference ref.png [--reference ...] --shot NAME=frame.png [--shot ...]
                         [--encoding srgb] [--neutral x,y,w,h] [--tolerance exposure_stops=0.3 ...]
                         [--output r.json] [--force]
  look_lock.py regress --before dir/ --after dir/ [--pattern *.png] [--encoding srgb] [--align]
                       [--threshold 2.0] [--match name|order] [--maps dir/] [--output r.json] [--force]
  look_lock.py --self-test
Lock spec: {"locks": {name: {"value": v, "tolerance": t} | v}, "shots": [{"id", "parameters": {...}}],
"exceptions": [{"shot", "parameter", "reason"}]}. Tolerances are review limits for a look family, not a
verdict: shots that legitimately differ belong in exceptions. Needs numpy (and Pillow for images).
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _look_image as li  # noqa: E402
from _look_io import (emit_json, finding, finite, list_frames, load_json, overall, parse_named,  # noqa: E402
                      parse_region, read_image, write_image)
from _schema_check import require_valid  # noqa: E402

DEFAULT_TOLERANCES = {"exposure_stops": 0.3, "contrast_stops": 0.5, "clipped_fraction": 0.01, "crushed_fraction": 0.02,
                      "chroma_relative": 0.15, "hue_degrees": 10.0, "micro_detail_relative": 0.25,
                      "meso_detail_relative": 0.25, "neutral_ab": 0.008}   # 2.8 to 3.7 CIEDE2000 on an 18% grey


# ---------------------------------------------------------------- params (original behaviour, with exceptions)
def params_check(spec):
    locks = spec.get("locks", {})
    shots = spec.get("shots", spec.get("items", []))
    if not isinstance(locks, dict) or not isinstance(shots, list):
        raise ValueError("locks object and shots array required")
    declared = {}
    findings = []
    for e in spec.get("exceptions", []) or []:
        key = (str(e.get("shot")), str(e.get("parameter")))
        declared[key] = e
        if not str(e.get("reason", "")).strip():
            findings.append(finding("WARN", "exception-without-reason", "a declared exception needs the reason the "
                                    "shot departs from the lock", shot=key[0], parameter=key[1]))
    rows = []
    for i, s in enumerate(shots):
        sid = str(s.get("id", i))
        p = s.get("parameters", {})
        drift, excepted = {}, {}
        for name, lock in locks.items():
            cfg = lock if isinstance(lock, dict) else {"value": lock}
            target, actual = cfg.get("value"), p.get(name)
            if actual is None:
                findings.append(finding("WARN", "missing-parameter", "shot lacks locked look parameter", shot=sid,
                                        parameter=name))
                continue
            if isinstance(target, (int, float)) and isinstance(actual, (int, float)) and not isinstance(target, bool):
                d = abs(float(actual) - float(target))
                tol = finite(cfg.get("tolerance", 0), "tolerance", minimum=0)
                ok = d <= tol
                drift[name] = {"difference": d, "tolerance": tol, "pass": ok}
            else:
                ok = actual == target
                drift[name] = {"pass": ok, "expected": target, "actual": actual}
            if not ok:
                if (sid, name) in declared:
                    excepted[name] = {"actual": actual, "reason": declared[(sid, name)].get("reason")}
                else:
                    findings.append(finding("WARN", "look-drift", "shot drifts from the locked look", shot=sid,
                                            parameter=name, **{k: v for k, v in drift[name].items() if k != "pass"}))
        rows.append({"id": sid, "drift": drift, "declared_exceptions": excepted})
    return {"tool": "look_lock", "operation": "params", "status": overall(findings), "shots": rows, "findings": findings}


# ---------------------------------------------------------------- signatures
def load(path, encoding):
    array, info = read_image(path)
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    alpha = array[..., 3] if array.shape[-1] == 4 else None
    lin = li.decode(array[..., :3], "linear" if info["bits"] == "float" else encoding)
    return np.maximum(lin, 0.0), alpha


def signature(lin, alpha=None, neutral=None):
    m = li.frame_metrics(lin, alpha)
    codes = np.clip(li.srgb_encode(lin), 0, 1)
    low, meso, micro = li.band_split(codes @ li.LUMA, 1.5, 6.0)
    sig = {"exposure_stops": m["exposure_stops"], "contrast_stops": m["contrast_stops"],
           "clipped_fraction": m["clipped_fraction"], "crushed_fraction": m["crushed_fraction"],
           "chroma": m["mean_chroma"], "hue_degrees": m["hue_degrees"],
           "micro_detail": round(float(micro.std()), 6), "meso_detail": round(float(meso.std()), 6)}
    if neutral is not None:
        x, y, w, h = neutral
        ok = li.oklab_from_linear(lin[y:y + h, x:x + w]).reshape(-1, 3).mean(axis=0)
        sig["neutral_ab"] = [round(float(ok[1]), 5), round(float(ok[2]), 5)]
    return sig


def _mean_signature(sigs):
    out = {}
    for key in sigs[0]:
        values = [s[key] for s in sigs if s[key] is not None]
        if not values:
            out[key] = None
        elif key == "hue_degrees":
            a = np.radians(values)
            out[key] = float(np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) % 360)
        elif key == "neutral_ab":
            out[key] = np.mean(values, axis=0).tolist()
        else:
            out[key] = float(np.mean(values))
    return out


def drift_report(ref, sig, tol):
    out, flags = {}, []
    def rel(a, b):
        return (b - a) / a if abs(a) > 1e-9 else (0.0 if abs(b) < 1e-9 else math.inf)
    pairs = [("exposure_stops", sig["exposure_stops"] - ref["exposure_stops"], "exposure_stops", "stops"),
             ("contrast_stops", sig["contrast_stops"] - ref["contrast_stops"], "contrast_stops", "stops"),
             ("clipped_fraction", sig["clipped_fraction"] - ref["clipped_fraction"], "clipped_fraction", ""),
             ("crushed_fraction", sig["crushed_fraction"] - ref["crushed_fraction"], "crushed_fraction", ""),
             ("chroma", rel(ref["chroma"], sig["chroma"]), "chroma_relative", "relative"),
             ("micro_detail", rel(ref["micro_detail"], sig["micro_detail"]), "micro_detail_relative", "relative"),
             ("meso_detail", rel(ref["meso_detail"], sig["meso_detail"]), "meso_detail_relative", "relative")]
    if ref["hue_degrees"] is not None and sig["hue_degrees"] is not None and ref["chroma"] > 0.02:
        pairs.append(("hue_degrees", (sig["hue_degrees"] - ref["hue_degrees"] + 180) % 360 - 180, "hue_degrees", "degrees"))
    if ref.get("neutral_ab") is not None and sig.get("neutral_ab") is not None:
        d = math.hypot(sig["neutral_ab"][0] - ref["neutral_ab"][0], sig["neutral_ab"][1] - ref["neutral_ab"][1])
        pairs.append(("neutral_ab", d, "neutral_ab", "Oklab distance"))
    for name, value, key, unit in pairs:
        out[name] = round(value, 5) if math.isfinite(value) else None
        if value is None or not math.isfinite(value) or abs(value) > tol[key]:
            flags.append(f"{name} {value:+.3f} {unit}".strip() if value is not None and math.isfinite(value) else name)
    return out, flags


def signature_command(args):
    tol = dict(DEFAULT_TOLERANCES)
    for k, v in parse_named(args.tolerance, "tolerance").items():
        if k not in tol:
            raise ValueError(f"unknown tolerance {k}; known: {sorted(tol)}")
        tol[k] = finite(float(v), k, minimum=0)
    refs = []
    neutral = None
    for path in args.reference:
        lin, alpha = load(path, args.encoding)
        if args.neutral:
            neutral = parse_region(args.neutral, lin.shape)
        refs.append(signature(lin, alpha, neutral))
    reference = _mean_signature(refs)
    shots, findings = [], []
    for name, path in parse_named(args.shot, "shot").items():
        lin, alpha = load(path, args.encoding)
        n = parse_region(args.neutral, lin.shape) if args.neutral else None
        sig = signature(lin, alpha, n)
        drift, flags = drift_report(reference, sig, tol)
        shots.append({"shot": name, "path": path, "signature": sig, "drift": drift, "beyond_tolerance": flags})
        if flags:
            findings.append(finding("WARN", "signature-drift", f"{name} departs from the locked look: " + "; ".join(flags),
                                    shot=name))
    if not shots:
        raise ValueError("give at least one --shot NAME=PATH")
    return {"tool": "look_lock", "operation": "signature", "reference_frames": args.reference, "reference": reference,
            "tolerances": tol, "shots": shots, "findings": findings, "status": overall(findings),
            "note": "Signatures compare frames of the same look family. Content changes (a darker set, a new subject) "
                    "move them too, so read drift beside the frames themselves."}


def heat(de, scale):
    t = np.clip(de / max(scale, 1e-9), 0, 1)
    return np.stack([np.clip(2 * t, 0, 1), np.clip(2 * t - 1, 0, 1), np.zeros_like(t)], -1)


def regress_command(args):
    before_list, after_list = list_frames(args.before, args.pattern), list_frames(args.after, args.pattern)
    if args.match == "order":
        # renders whose names carry a version or a pass name: pair them by sorted position, and refuse when the
        # counts differ, since a dropped frame would shift every later pair
        if len(before_list) != len(after_list):
            raise ValueError(f"--match order needs the same number of frames ({len(before_list)} before, "
                             f"{len(after_list)} after); match by name instead to see which are missing")
        before = {f"{i:05d}:{p.name}": p for i, p in enumerate(before_list)}
        after = {f"{i:05d}:{b.name}": p for i, (b, p) in enumerate(zip(before_list, after_list))}
    else:
        before = {p.name: p for p in before_list}
        after = {p.name: p for p in after_list}
    findings, rows = [], []
    for name in sorted(set(before) - set(after)):
        findings.append(finding("FAIL", "missing-after", f"{name} has no counterpart after the change", frame=name))
    for name in sorted(set(after) - set(before)):
        findings.append(finding("WARN", "new-frame", f"{name} exists only after the change", frame=name))
    for name in sorted(set(before) & set(after)):
        a, alpha_a = load(before[name], args.encoding)
        b, alpha_b = load(after[name], args.encoding)
        if a.shape != b.shape:
            findings.append(finding("FAIL", "size-change", f"{name} changed size", frame=name,
                                    before=list(a.shape[1::-1]), after=list(b.shape[1::-1])))
            continue
        valid = np.ones(a.shape[:2], bool)
        shift = None
        if args.align:
            dx, dy, peak = li.phase_shift(li.luminance(a), li.luminance(b))
            if abs(dx) > 0.05 or abs(dy) > 0.05:
                b, valid = li.translate(b, -dx, -dy)
            shift = [round(dx, 3), round(dy, 3)]
        de = li.delta_e2000(li.lab_from_linear(a), li.lab_from_linear(b))
        v = de[valid]
        sa, sb = signature(a, alpha_a), signature(b, alpha_b)
        drift, _ = drift_report(sa, sb, DEFAULT_TOLERANCES)
        row = {"frame": before[name].name, "after_frame": after[name].name,
               "de2000_mean": round(float(v.mean()), 4), "de2000_p95": round(float(np.percentile(v, 95)), 4),
               "de2000_max": round(float(v.max()), 4), "changed_fraction": round(float(np.mean(v > args.threshold)), 6),
               "exposure_change_stops": drift["exposure_stops"], "micro_detail_change": drift["micro_detail"],
               "chroma_change": drift["chroma"], "alignment_shift_px": shift}
        if args.maps:
            row["map"] = write_image(Path(args.maps) / f"{before[name].stem}-de2000.png",
                                     heat(np.where(valid, de, 0), max(args.threshold * 3, 1e-6)), bits=8,
                                     force=args.force)
        rows.append(row)
        if row["changed_fraction"] > 0.001:
            findings.append(finding("WARN", "frame-changed", f"{row['frame']}: {row['changed_fraction']:.2%} of pixels "
                                    f"change by more than {args.threshold} CIEDE2000; look at the map and the frames",
                                    frame=row["frame"]))
    if not rows and not findings:
        raise ValueError("no frames matched between the two folders")
    return {"tool": "look_lock", "operation": "regress", "threshold_de2000": args.threshold, "frames": rows,
            "findings": findings, "status": overall(findings),
            "note": "A changed frame is not necessarily worse: judge the before and after side by side, in motion, "
                    "and decide whether the change is accepted into the lock or reverted."}


# ---------------------------------------------------------------- command line
REFERENCE_FIXTURE = {"locks": {"exposure": {"value": 0, "tolerance": 0.1}, "roughness": {"value": 0.4, "tolerance": 0.05},
                         "palette": {"value": "warm"}},
               "shots": [{"id": "s1", "parameters": {"exposure": 0.02, "roughness": 0.42, "palette": "warm"}},
                         {"id": "s2", "parameters": {"exposure": 0.2, "roughness": 0.41, "palette": "warm"}}]}


def self_test():
    checks = {}
    parser = build_parser()
    r = params_check(REFERENCE_FIXTURE)
    checks["params_reference_behaviour"] = [(f["code"], f["details"]["shot"]) for f in r["findings"]] == [("look-drift", "s2")]
    spec = dict(REFERENCE_FIXTURE, exceptions=[{"shot": "s2", "parameter": "exposure", "reason": "night exterior"}])
    r2 = params_check(spec)
    checks["declared_exception_not_drift"] = not r2["findings"] and r2["shots"][1]["declared_exceptions"]["exposure"]["reason"] == "night exterior"
    import contextlib
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rng = np.random.default_rng(6)
        base = 0.18 * np.exp(li.gaussian_blur(rng.standard_normal((96, 128)), 6.0) * 2.0)
        texture = 1 + 0.25 * rng.standard_normal((96, 128))
        frame = np.clip(base * texture, 0, None)[..., None] * np.array([1.0, 0.9, 0.75])
        frame[70:90, 10:40] = 0.18                                   # a grey card
        write_image(tmp / "ref.png", li.srgb_encode(np.clip(frame, 0, 1)), bits=16)
        write_image(tmp / "bright.png", li.srgb_encode(np.clip(frame * 2 ** 0.5, 0, 1)), bits=16)
        soft = np.stack([li.gaussian_blur(frame[..., c], 1.2) for c in range(3)], -1)
        write_image(tmp / "denoised.png", li.srgb_encode(np.clip(soft, 0, 1)), bits=16)
        warm = frame * np.array([1.08, 1.0, 0.9])
        write_image(tmp / "warm.png", li.srgb_encode(np.clip(warm, 0, 1)), bits=16)
        s = signature_command(parser.parse_args(["signature", "--reference", str(tmp / "ref.png"), "--neutral", "12,72,26,16",
                                                 "--shot", f"bright={tmp / 'bright.png'}", "--shot", f"denoised={tmp / 'denoised.png'}",
                                                 "--shot", f"warm={tmp / 'warm.png'}", "--shot", f"same={tmp / 'ref.png'}"]))
        by = {x["shot"]: x for x in s["shots"]}
        checks["exposure_drift_measured"] = abs(by["bright"]["drift"]["exposure_stops"] - 0.5) < 0.05
        checks["denoiser_detail_loss_found"] = by["denoised"]["drift"]["micro_detail"] < -0.25 and \
            any(f.startswith("micro_detail") for f in by["denoised"]["beyond_tolerance"])
        checks["white_balance_drift_found"] = any(f.startswith("neutral_ab") for f in by["warm"]["beyond_tolerance"])
        checks["identical_shot_clean"] = by["same"]["beyond_tolerance"] == []
        (tmp / "before").mkdir()
        (tmp / "after").mkdir()
        for i in range(3):
            write_image(tmp / "before" / f"f{i}.png", li.srgb_encode(np.clip(frame, 0, 1)), bits=16)
        write_image(tmp / "after" / "f0.png", li.srgb_encode(np.clip(frame, 0, 1)), bits=16)
        changed = frame.copy()
        changed[10:30, 60:100] *= 1.6
        write_image(tmp / "after" / "f1.png", li.srgb_encode(np.clip(changed, 0, 1)), bits=16)
        with contextlib.redirect_stdout(io.StringIO()):
            g = regress_command(parser.parse_args(["regress", "--before", str(tmp / "before"), "--after", str(tmp / "after"),
                                                   "--maps", str(tmp / "maps")]))
        rows = {x["frame"]: x for x in g["frames"]}
        checks["regress_finds_change_and_gap"] = rows["f0.png"]["changed_fraction"] == 0.0 and \
            abs(rows["f1.png"]["changed_fraction"] - 800 / (96 * 128)) < 0.02 and \
            any(f["code"] == "missing-after" for f in g["findings"])
        (tmp / "v2").mkdir()
        for i in range(3):
            write_image(tmp / "v2" / f"shot_v2_{i}.png", li.srgb_encode(np.clip(frame if i != 2 else changed, 0, 1)), bits=16)
        with contextlib.redirect_stdout(io.StringIO()):
            o = regress_command(parser.parse_args(["regress", "--before", str(tmp / "before"), "--after", str(tmp / "v2"),
                                                   "--match", "order"]))
        checks["order_matching_pairs_versions"] = [x["after_frame"] for x in o["frames"]] == \
            ["shot_v2_0.png", "shot_v2_1.png", "shot_v2_2.png"] and o["frames"][2]["changed_fraction"] > 0.05 \
            and o["frames"][0]["changed_fraction"] == 0.0
        try:
            regress_command(parser.parse_args(["regress", "--before", str(tmp / "before"), "--after", str(tmp / "after"),
                                               "--match", "order"]))
            checks["order_matching_refuses_count_mismatch"] = False
        except ValueError:
            checks["order_matching_refuses_count_mismatch"] = True
        try:
            regress_command(parser.parse_args(["regress", "--before", str(tmp / "before"), "--after", str(tmp / "after"),
                                               "--maps", str(tmp / "maps")]))
            checks["refuses_overwrite"] = False
        except FileExistsError:
            checks["refuses_overwrite"] = True
    ok = all(checks.values())
    return {"tool": "look_lock", "self_test": "PASS" if ok else "FAILED", "checks": checks}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("params", help="declared parameters against the lock")
    p.add_argument("--spec", required=True)
    p = sub.add_parser("signature", help="measured look signature drift")
    p.add_argument("--reference", action="append", required=True)
    p.add_argument("--shot", action="append", default=[], help="NAME=PATH (repeatable)")
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
    p.add_argument("--neutral", help="x,y,w,h of a neutral reference (grey card) present in every frame")
    p.add_argument("--tolerance", action="append", default=[], help="NAME=VALUE overriding a default tolerance")
    p = sub.add_parser("regress", help="before and after a pipeline change")
    p.add_argument("--before", required=True)
    p.add_argument("--after", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
    p.add_argument("--align", action="store_true")
    p.add_argument("--threshold", type=float, default=2.0, help="CIEDE2000 above which a pixel counts as changed")
    p.add_argument("--match", default="name", choices=["name", "order"],
                   help="pair frames by file name (default) or by sorted position when names carry a version")
    p.add_argument("--maps")
    for p in sub.choices.values():
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
    return parser


def params_spec(a):
    spec = load_json(a.spec)
    require_valid(spec, "look-lock.schema.json")
    return spec


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["self_test"] == "PASS" else 1
    if not args.command:
        parser.error("choose params, signature or regress, or --self-test")
    try:
        handler = {"params": lambda a: params_check(params_spec(a)), "signature": signature_command,
                   "regress": regress_command}[args.command]
        result = handler(args)
        emit_json(result, args.output, args.force)
        return 1 if result["status"] == "FAIL" else 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"tool": "look_lock", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
