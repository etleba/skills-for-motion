#!/usr/bin/env python3
"""Compare rendered variants on what can be measured, and lay them side by side at the same time scale.

A variant is a rendered sequence: a folder of numbered images, an animated GIF, APNG or WebP, or a video (with
ffmpeg). Nothing here reads an authored score; every number comes from the frames.

Subcommands:
  measure  per variant: timing events (first change, peak, settle, holds), motion energy, path length, flash
           screen, and the structure distance to the nearest other variant. Writes the variants in the
           `alternatives` format that candidate_pareto.py reads, with the measured values as scores.
  compare  every pair: structure distance (timing, speed, path and size profiles) and appearance distance
           (colour and edge statistics). A pair whose structure distance is no larger than the noise floor but
           whose appearance differs is a cosmetic variant, which is how a palette swap is told from a
           different mechanism. With --reference, also reports how far each variant's event times, as shares of
           its duration, sit from the reference medium: the check that one relation survived translation.
  sheet    a labelled contact sheet, one row per variant, every column at the same time, so two variants are
           judged side by side at one duration and scale. --diff-against ID adds an amplified difference row.

Thresholds are authored and echoed: --structure-tolerance (default 0.08), --appearance-tolerance (0.03) and
--noise-floor, or --replicate A:B to measure the floor from two renders of one variant made with different
seeds. A distance is a measurement of the pictures, not a verdict on which variant is better.

Usage:
  variant_sheet.py measure --variant A=a_frames/ --variant B=b.gif [--fps 24] --output measures.json [--force]
  variant_sheet.py measure --spec variants.json --output measures.json
  variant_sheet.py compare --variant A=... --variant B=... [--reference A] [--replicate A:A2] [--output c.json]
  variant_sheet.py sheet --variant A=... --variant B=... --output sheet.png [--columns 8] [--cell 160x100]
      [--diff-against A] [--normalise-time]
  variant_sheet.py --self-test
`variants.json` follows assets/variant-set.schema.json. Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import (contact_sheet, emit_json, finding, load_json, load_sequence, missing, not_run, overall, parse_colour, read_image,  # noqa: E402
                     sequence_digest, write_png)
from _exp_measure import appearance_distance, flash_screen, signature, structure_distance  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "variant_sheet"
ADJECTIVES = {"cool", "nice", "premium", "dynamic", "clean", "modern", "fun", "better", "good", "fresh", "slick", "sleek",
              "bold", "playful", "elegant", "energetic", "cute", "pretty"}


def parse_variants(a):
    """List of {id, label, mechanism, fps, source} from --spec and --variant."""
    out = []
    if a.spec:
        spec = load_json(a.spec)
        require_valid(spec, "variant-set.schema.json")
        for v in spec["variants"]:
            out.append({"id": v["id"], "source": v["source"], "fps": v.get("fps", a.fps), "mechanism": v.get("mechanism", ""),
                        "pattern": v.get("pattern", "*")})
        a.reference = a.reference or spec.get("reference")
        if spec.get("noise_floor") is not None and a.noise_floor is None:
            a.noise_floor = spec["noise_floor"]
    for item in a.variant or []:
        if "=" not in item:
            raise ValueError(f"--variant expects ID=PATH, got {item!r}")
        vid, path = item.split("=", 1)
        out.append({"id": vid, "source": path, "fps": a.fps, "mechanism": "", "pattern": "*"})
    if len(out) < 1:
        raise ValueError("give --spec or at least one --variant ID=PATH")
    if len({v["id"] for v in out}) != len(out):
        raise ValueError("variant ids must be unique")
    return out


def load_all(variants, max_frames=None, background=None):
    for v in variants:
        seq = load_sequence(v["source"], v["fps"], v.get("pattern", "*"), max_frames)
        v["seq"] = seq
        v["sig"] = signature(seq.frames, seq.fps, background=background)
    sizes = {v["seq"].size for v in variants}
    return len(sizes) == 1


def background_of(a):
    if not getattr(a, "background", None):
        return None
    try:
        return parse_colour(a.background)
    except ValueError:
        return read_image(a.background)


def pair_table(variants, st, at, floor):
    pairs = []
    for i, a in enumerate(variants):
        for b in variants[i + 1:]:
            s = structure_distance(a["sig"], b["sig"])
            ad = appearance_distance(a["seq"].frames, a["sig"], b["seq"].frames, b["sig"])
            if s["distance"] <= max(st, 2 * floor):
                kind = "cosmetic" if ad > at else "same"
            else:
                kind = "distinct"
            pairs.append({"a": a["id"], "b": b["id"], "structure_distance": s["distance"], "appearance_distance": ad,
                          "parts": s["parts"], "duration_log_ratio": s["duration_log_ratio"], "classification": kind})
    return pairs


def event_shares(sig):
    ev, dur = sig["events"], sig["events"]["duration_s"]
    pick = lambda k: None if ev[k] is None else ev[k] / dur
    return {"first_change": pick("first_change_s"), "energy_centroid": pick("energy_centroid_s"), "settle": pick("settle_s"),
            "holds": [h["length_s"] / dur for h in ev["holds"]]}


def floor_from(variants, replicate):
    if not replicate:
        return 0.0, None
    ids = replicate.split(":")
    if len(ids) != 2:
        raise ValueError("--replicate expects A:B, two variant ids rendered from one variant with different seeds")
    by = {v["id"]: v for v in variants}
    for i in ids:
        if i not in by:
            raise ValueError(f"--replicate names {i!r}, which is not a variant")
    d = structure_distance(by[ids[0]]["sig"], by[ids[1]]["sig"])["distance"]
    return d, ids


def cmd_compare(a, variants):
    findings = []
    same_size = load_all(variants, None, background_of(a))
    floor = a.noise_floor or 0.0
    rep_floor, rep = floor_from(variants, a.replicate)
    floor = max(floor, rep_floor)
    scored = [v for v in variants if not (rep and v["id"] in rep[1:])]
    pairs = pair_table(variants, a.structure_tolerance, a.appearance_tolerance, floor)
    for p in pairs:
        if rep and {p["a"], p["b"]} == set(rep):
            continue
        if p["classification"] == "cosmetic":
            findings.append(finding("WARN", "cosmetic-variant", f"{p['a']} and {p['b']} differ in appearance only: their timing, "
                                    "speed, path and size profiles match within the noise floor. Change a governing mechanism, "
                                    "not a colour or a texture", structure_distance=round(p["structure_distance"], 4)))
        elif p["classification"] == "same":
            findings.append(finding("WARN", "identical-variant", f"{p['a']} and {p['b']} are the same in structure and appearance"))
    for v in variants:
        words = {w.strip(".,;:").lower() for w in v["mechanism"].split()}
        if not v["mechanism"]:
            findings.append(finding("WARN", "no-mechanism-label", f"{v['id']} has no mechanism label; name the governing "
                                    "idea it changes (causal model, path, rhythm, material response), not an adjective"))
        elif words & ADJECTIVES:
            findings.append(finding("WARN", "adjective-label", f"{v['id']} is labelled with {sorted(words & ADJECTIVES)}; "
                                    "label by mechanism"))
    if not same_size:
        findings.append(finding("WARN", "sizes-differ", "variants have different frame sizes; the sheet scales each to one cell"))
    report = {"tool": TOOL, "operation": "compare", "variants": [{"id": v["id"], "mechanism": v["mechanism"], **v["seq"].info(),
                                                               "events": {k: v["sig"]["events"][k] for k in
                                                                          ("first_change_s", "peak_s", "settle_s", "moving_s")}}
                                                              for v in variants],
              "pairs": pairs, "thresholds": {"structure_tolerance": a.structure_tolerance,
                                             "appearance_tolerance": a.appearance_tolerance, "noise_floor": floor,
                                             "noise_floor_from": rep},
              "note": "distances describe the pictures; they do not say which variant is better"}
    if a.reference:
        by = {v["id"]: v for v in variants}
        if a.reference not in by:
            raise ValueError(f"--reference {a.reference!r} is not a variant")
        ref = by[a.reference]
        rows = []
        for v in variants:
            if v is ref:
                continue
            s = structure_distance(ref["sig"], v["sig"])
            shares_r, shares_v = event_shares(ref["sig"]), event_shares(v["sig"])
            dev = {k: (None if shares_r[k] is None or shares_v[k] is None else abs(shares_v[k] - shares_r[k]))
                   for k in ("first_change", "energy_centroid", "settle")}
            worst = max([d for d in dev.values() if d is not None] or [0.0])
            kept = s["distance"] <= max(a.structure_tolerance, 2 * floor) and worst <= a.event_tolerance
            rows.append({"variant": v["id"], "structure_distance": s["distance"], "event_share_deviation": dev,
                         "worst_event_deviation": worst, "relation_preserved": kept})
            if not kept:
                findings.append(finding("WARN", "relation-not-preserved", f"{v['id']} departs from {a.reference} in "
                                        f"{'structure' if s['distance'] > a.structure_tolerance else 'event timing'}: the intended "
                                        "relation did not survive the change of medium. Compare the parts and rebuild the weakest",
                                        parts=s["parts"], worst_event_deviation=round(worst, 3)))
        report["against_reference"] = {"reference": a.reference, "event_tolerance": a.event_tolerance, "rows": rows}
    report.update(findings=findings, status=overall(findings))
    return report


def cmd_measure(a, variants):
    findings = []
    load_all(variants, None, background_of(a))
    floor = a.noise_floor or 0.0
    alts = []
    for v in variants:
        seq, sig = v["seq"], v["sig"]
        fl = flash_screen(seq.frames, seq.fps)
        path = 0.0
        pts = [c for c in sig["fg_centroid"] if c is not None]
        for p, q in zip(pts, pts[1:]):
            path += math.hypot((q[0] - p[0]) * sig["size"][0], (q[1] - p[1]) * sig["size"][1]) / sig["diag_px"]
        nearest, nearest_app = None, None
        for w in variants:
            if w is v:
                continue
            d = structure_distance(sig, w["sig"])["distance"]
            nearest = d if nearest is None else min(nearest, d)
            ad = appearance_distance(seq.frames, sig, w["seq"].frames, w["sig"])
            nearest_app = ad if nearest_app is None else min(nearest_app, ad)
        ev = sig["events"]
        scores = {"motion_energy_mean": sum(sig["energy"]) / len(sig["energy"]), "moving_s": ev["moving_s"],
                  "duration_s": ev["duration_s"], "peak_speed_diag_per_s": max(sig["speed_diag_per_s"]),
                  "path_length_diag": path, "hold_s_total": sum(h["length_s"] for h in ev["holds"]),
                  "flash_transitions_max": float(max(fl["general"]["max_transitions"], fl["red"]["max_transitions"])),
                  "flash_area_css_px": float(max(fl["general"]["area_css_px"], fl["red"]["area_css_px"]))}
        if nearest is not None:
            scores["nearest_structure_distance"] = nearest
            scores["nearest_appearance_distance"] = nearest_app
        if fl["status"] != "PASS":
            findings.append(finding("FAIL" if fl["status"] == "FAIL" else "WARN", "flash-" + fl["status"].lower(),
                                    f"{v['id']}: flash screen {fl['status']} (up to {fl['general']['max_transitions']} general "
                                    f"and {fl['red']['max_transitions']} red transitions in a second)", variant=v["id"]))
        alts.append({"id": v["id"], "source": str(Path(v["source"]).resolve()), "sequence_sha256": sequence_digest(seq.frames),
                     "mechanism": v["mechanism"], "scores": {k: round(x, 6) for k, x in scores.items()},
                     "measured": {**seq.info(), "events": {k: ev[k] for k in ("first_change_s", "peak_s", "peak_speed_s",
                                                                              "settle_s", "moving_s", "duration_s")},
                                  "holds": ev["holds"], "flash": {"status": fl["status"], "general": fl["general"], "red": fl["red"]}}})
    report = {"tool": TOOL, "operation": "measure", "alternatives": alts, "findings": findings, "status": overall(findings),
              "note": "every score is measured on the frames; pair these with criteria in candidate_pareto.py. "
                      "A judgement of elegance, humour or fit stays a human rating and is labelled authored there."}
    return report


def sample_columns(seq, times, fps):
    out = []
    for t in times:
        i = int(round(t * fps))
        out.append(seq.frames[i] if 0 <= i < len(seq.frames) else None)
    return out


def cmd_sheet(a, variants):
    import numpy as np
    load_all(variants)
    cols = max(2, a.columns)
    cw, ch = (int(v) for v in a.cell.lower().split("x"))
    longest = max(len(v["seq"]) / v["seq"].fps for v in variants)
    rows, labels, findings = [], [], []
    col_labels = None
    blank = np.full((ch, cw, 3), 0.05)
    by = {v["id"]: v for v in variants}
    for v in variants:
        seq = v["seq"]
        dur = len(seq) / seq.fps
        if a.normalise_time:
            times = [j / (cols - 1) * (dur - 1 / seq.fps) for j in range(cols)]
            col_labels = col_labels or [f"{j / (cols - 1):.0%}" for j in range(cols)]
        else:
            times = [j / (cols - 1) * (longest - 1 / seq.fps) for j in range(cols)]
            col_labels = col_labels or [f"{t:.2f}s" for t in times]
        picks = sample_columns(seq, times, seq.fps)
        rows.append([p if p is not None else blank for p in picks])
        labels.append(f"{v['id']} ({v['mechanism'] or 'no label'})")
        if a.diff_against and v["id"] != a.diff_against:
            if a.diff_against not in by:
                raise ValueError(f"--diff-against {a.diff_against!r} is not a variant")
            ref = by[a.diff_against]["seq"]
            if ref.size != seq.size:
                findings.append(finding("WARN", "diff-size-mismatch", f"{v['id']} and {a.diff_against} differ in size; no difference row"))
                continue
            rp = sample_columns(ref, times if not a.normalise_time else [j / (cols - 1) * (len(ref) / ref.fps - 1 / ref.fps) for j in range(cols)],
                                ref.fps)
            diffs = []
            for p, q in zip(picks, rp):
                diffs.append(blank if p is None or q is None else np.clip(np.abs(p - q) * a.gain, 0, 1))
            rows.append(diffs)
            labels.append(f"|{v['id']} - {a.diff_against}| x{a.gain:g}")
    sheet = contact_sheet(rows, labels, col_labels, cell=(cw, ch))
    path = write_png(a.output, sheet, a.force)
    findings.append(finding("PASS", "sheet-written", f"{len(rows)} rows x {cols} columns, every column at the same "
                            f"{'normalised' if a.normalise_time else 'absolute'} time"))
    return {"tool": TOOL, "operation": "sheet", "sheet": path, "rows": labels, "columns": cols,
            "column_labels": col_labels, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    import numpy as np
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone)
    from _exp_io import write_frames
    from _exp_ops import render_scene
    checks = []
    with tempfile.TemporaryDirectory(prefix="exp_variant_") as td:
        root = Path(td)
        size = (120, 68)
        a = render_scene("sketch", 24, size)
        a_swap = render_scene("sketch", 24, size, dot_fill=(0.8, 0.1, 0.1), stroke=(0.2, 0.5, 0.9), bg=(0.95, 0.95, 0.8))
        b = render_scene("sketch", 24, size, fx=2.0, fy=3.0, ax=180.0)
        slow = render_scene("sketch", 24, size)
        for name, fr in (("A", a), ("A2", a_swap), ("B", b), ("A3", slow)):
            write_frames(root / name, fr)
        ap = build_parser()
        base = ["compare", "--variant", f"A={root / 'A'}", "--variant", f"A2={root / 'A2'}", "--variant", f"B={root / 'B'}"]
        r = cmd_compare(ap.parse_args(base), parse_variants(ap.parse_args(base)))
        pairs = {(p["a"], p["b"]): p for p in r["pairs"]}
        assert pairs[("A", "A2")]["classification"] == "cosmetic", pairs[("A", "A2")]
        assert pairs[("A", "B")]["classification"] == "distinct", pairs[("A", "B")]
        assert pairs[("A", "A2")]["structure_distance"] < pairs[("A", "B")]["structure_distance"] / 3
        assert any(f["code"] == "cosmetic-variant" for f in r["findings"])
        checks.append(f"palette swap is cosmetic (structure {pairs[('A', 'A2')]['structure_distance']:.3f}), new path is distinct "
                      f"({pairs[('A', 'B')]['structure_distance']:.3f})")
        # replicate floor: two renders of one variant
        args = ap.parse_args(base + ["--variant", f"A3={root / 'A3'}", "--replicate", "A:A3"])
        r = cmd_compare(args, parse_variants(args))
        assert r["thresholds"]["noise_floor_from"] == ["A", "A3"] and r["thresholds"]["noise_floor"] < 1e-9
        checks.append("noise floor measured from two renders of one variant")
        # relation across media: the same mechanism rendered as a different medium keeps its event shares
        args = ap.parse_args(base + ["--reference", "A"])
        r = cmd_compare(args, parse_variants(args))
        rows = {x["variant"]: x for x in r["against_reference"]["rows"]}
        assert rows["A2"]["relation_preserved"] is True and rows["B"]["relation_preserved"] is False, rows
        checks.append("relation preserved by the palette swap, not by the new path")
        # labels
        args = ap.parse_args(["compare", "--variant", f"A={root / 'A'}"])
        v = parse_variants(args)
        v[0]["mechanism"] = "premium and clean"
        r = cmd_compare(args, v)
        assert any(f["code"] == "adjective-label" for f in r["findings"])
        checks.append("adjective labels are flagged")
        # measure: the alternatives format that candidate_pareto reads
        args = ap.parse_args(["measure"] + base[1:])
        r = cmd_measure(args, parse_variants(args))
        assert [x["id"] for x in r["alternatives"]] == ["A", "A2", "B"] and "nearest_structure_distance" in r["alternatives"][0]["scores"]
        assert r["alternatives"][0]["sequence_sha256"] != r["alternatives"][2]["sequence_sha256"]
        checks.append("measure returns scores and a content digest per variant")
        # flash screening: a hard blink fails the measure
        blink = [np.full((120, 200, 3), 0.0 if i % 2 == 0 else 1.0) for i in range(24)]  # 24,000 px, above the area limit
        write_frames(root / "blink", blink)
        args = ap.parse_args(["measure", "--variant", f"blink={root / 'blink'}", "--variant", f"A={root / 'A'}"])
        r = cmd_measure(args, parse_variants(args))
        assert r["status"] == "FAIL" and r["alternatives"][0]["measured"]["flash"]["status"] == "FAIL"
        checks.append("a full-frame blink at 12 Hz fails the flash screen")
        # sheet
        sheet_base = ["sheet"] + base[1:]
        args = ap.parse_args(sheet_base + ["--diff-against", "A", "--output", str(root / "sheet.png"), "--columns", "5"])
        args.reference = None
        r = cmd_sheet(args, parse_variants(args))
        assert (root / "sheet.png").exists() and len(r["rows"]) == 5, r["rows"]
        try:
            cmd_sheet(args, parse_variants(args))
        except FileExistsError:
            checks.append("sheet written; overwrite refused")
        else:
            raise AssertionError("sheet overwritten without --force")
        # schema check rejects a malformed spec
        bad = root / "bad.json"
        bad.write_text('{"variants": [{"id": "A"}]}', encoding="utf-8")
        try:
            parse_variants(ap.parse_args(["compare", "--spec", str(bad)]))
        except ValueError:
            checks.append("a spec without a source is rejected by the schema")
        else:
            raise AssertionError("bad spec accepted")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    for name in ("measure", "compare", "sheet"):
        p = sp.add_parser(name)
        p.add_argument("--variant", action="append", help="ID=PATH, repeatable")
        p.add_argument("--spec", help="variant set JSON (assets/variant-set.schema.json)")
        p.add_argument("--fps", type=float, default=24.0)
        p.add_argument("--noise-floor", type=float)
        p.add_argument("--background", help="background for the subject mask: a colour (#rrggbb) or an image the size of the frames; default the temporal median")
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
        if name == "compare":
            p.add_argument("--reference")
            p.add_argument("--replicate", help="A:B, two renders of one variant with different seeds, to measure the floor")
            p.add_argument("--structure-tolerance", type=float, default=0.08)
            p.add_argument("--appearance-tolerance", type=float, default=0.03)
            p.add_argument("--event-tolerance", type=float, default=0.1, help="largest accepted shift of an event, as a share of duration")
        if name == "sheet":
            p.add_argument("--columns", type=int, default=8)
            p.add_argument("--cell", default="160x100")
            p.add_argument("--diff-against")
            p.add_argument("--gain", type=float, default=4.0)
            p.add_argument("--normalise-time", action="store_true")
        if name in ("measure",):
            p.set_defaults(reference=None)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose measure, compare or sheet, or --self-test")
    gone = missing("numpy", "PIL")
    if gone:
        emit_json(not_run(TOOL, gone, a.cmd))
        return 0
    try:
        a.reference = getattr(a, "reference", None)
        variants = parse_variants(a)
        if a.cmd == "sheet":
            if not a.output:
                raise ValueError("sheet needs --output")
            report = cmd_sheet(a, variants)
        else:
            report = cmd_measure(a, variants) if a.cmd == "measure" else cmd_compare(a, variants)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, a.output if a.cmd != "sheet" else None, a.force, sources=[a.spec] if a.spec else [])
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
