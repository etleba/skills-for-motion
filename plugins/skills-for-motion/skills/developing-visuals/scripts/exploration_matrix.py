#!/usr/bin/env python3
"""Plan an exploration matrix, schedule mutation rounds, lay out real candidate frames, and render style wedges.

Subcommands
  plan    Cross design axes (each marked structural or cosmetic) with the narrative and delivery conditions
          every candidate must meet. Colour, trim and surface stay at their base level unless asked for, so
          the variants differ in governing ideas. When the full set is larger than --limit, a covering subset
          is kept that uses every level of every structural axis and spreads the rest apart. Writes the plan,
          the cell file names to render, and a FAIL when no structural axis varies (twelve jackets).
  mutate  Schedule serial mutation rounds for independent territories: each round every branch receives a
          different operation, no operation repeats on a branch, and no two branches share one in a round.
          A schedule for one author, not a claim of independent participants.
  sheet   Lay out rendered cells (variants down, conditions across) at one scale with exact labels. Missing
          cells are named, never dropped. The sheet compares; it does not choose.
  wedge   Hold one real still fixed and render controlled variants of one image-domain structural parameter
          (blur, levels, detail, unsharp, grain, scale, contrast), or a grid of two. Each cell is labelled with its
          exact value and measured (focal contrast, change from the baseline); the first value whose focal
          contrast falls below the limit is reported as the failure edge.

A combined proof is still required: wedges isolate variables that interact in production. Exit 0 for PASS or
WARN, 1 for FAIL, 2 for unusable input.

Usage
  exploration_matrix.py plan --spec exploration.json --output plan.json [--force]
  exploration_matrix.py mutate --spec exploration.json --output rounds.json
  exploration_matrix.py sheet --plan plan.json --frames cells/ [--pattern "{variant}__{condition}.png"] --output sheet.png [--allow-missing]
  exploration_matrix.py wedge --input still.png --param blur --values 0,1,2,4,8 [--param2 levels --values2 3,5,8]
        [--focal REGION] [--min-focal-delta 8] --outdir cells/ --sheet wedge.png [--force]
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(text)).strip("-").lower() or "x"


# ---------------------------------------------------------------- plan
def cover_subset(combos, base, limit, axis_names):
    """Greedy selection: first the base, then whichever combination covers the most unused levels, then the
    one farthest (Hamming) from what is already chosen."""
    chosen = [base]
    used = {(n, base[n]) for n in axis_names}
    pool = [c for c in combos if c != base]
    while len(chosen) < limit and pool:
        def score(c):
            new = sum(1 for n in axis_names if (n, c[n]) not in used)
            far = min(sum(1 for n in axis_names if c[n] != o[n]) for o in chosen)
            return (new, far)
        best = max(pool, key=score)
        chosen.append(best)
        used |= {(n, best[n]) for n in axis_names}
        pool.remove(best)
    return chosen


def cmd_plan(args):
    spec = core.load_json(args.spec)
    require_valid(spec, "exploration-matrix.schema.json")
    axes = spec.get("axes")
    if not axes:
        raise ValueError("the spec needs axes")
    cls = {a["name"]: a.get("class", "structural") for a in axes}
    levels = {a["name"]: list(a["levels"]) for a in axes}
    base = {a["name"]: (spec.get("base") or {}).get(a["name"], a["levels"][0]) for a in axes}
    for k, v in base.items():
        if v not in levels[k]:
            raise ValueError(f"base level {v!r} is not a level of axis {k}")
    structural = [n for n in levels if cls[n] == "structural"]
    cosmetic = [n for n in levels if cls[n] == "cosmetic"]
    varying = [n for n in structural if len(levels[n]) >= 2]
    findings = []
    if not varying:
        findings.append(core.finding("FAIL", "no-structural-axis", "no structural axis has two or more levels",
                                     "an exploration that varies only colour, trim or surface is one direction in several costumes; add proportion, silhouette, causal model, camera logic or timing"))
    for n in structural:
        if len(levels[n]) < 2:
            findings.append(core.finding("WARN", "constant-axis", f"structural axis '{n}' has one level", "add a contrasting level or move the axis out of the comparison"))
    if len(cosmetic) > len(structural) and structural:
        findings.append(core.finding("WARN", "cosmetic-heavy", f"{len(cosmetic)} cosmetic axes against {len(structural)} structural", "hold the cosmetic axes and spend the effort on governing ideas"))
    expand = structural + (cosmetic if spec.get("include_cosmetic") else [])
    combos = [dict(base, **dict(zip(expand, vals))) for vals in itertools.product(*[levels[n] for n in expand])] if expand else [dict(base)]
    full = len(combos)
    limit = int(spec.get("limit") or full)
    base_combo = dict(base)
    if base_combo not in combos:
        combos.insert(0, base_combo)
    if full > limit:
        combos = cover_subset(combos, base_combo, limit, expand)
        needed = max((len(levels[n]) for n in varying), default=1)
        if limit < needed:
            findings.append(core.finding("WARN", "cannot-cover-levels", f"--limit {limit} is below the {needed} levels of the widest axis", "raise the limit or cut levels"))
    conditions = spec.get("conditions") or []
    if len(conditions) < 2:
        findings.append(core.finding("WARN", "few-conditions", f"{len(conditions)} condition(s) listed",
                                     "include a quiet or neutral condition and the hardest one (action, crowd, extreme camera, smallest size) so alternatives are tested where they fail"))
    variants = []
    for i, c in enumerate(combos, 1):
        changed = [n for n in structural if c[n] != base[n]]
        variants.append({"id": f"V{i:02d}", "parameters": c, "structural_axes_changed_from_base": changed,
                         "cells": [{"condition": cond, "file": f"V{i:02d}__{slug(cond)}.png"} for cond in conditions]})
    report = {"tool": "exploration_matrix", "command": "plan", "subject": spec.get("subject"), "axes": [{"name": n, "class": cls[n], "levels": levels[n]} for n in levels],
              "base": base, "full_set_size": full, "kept": len(variants), "conditions": conditions, "variants": variants,
              "cells_to_render": len(variants) * len(conditions), "findings": findings, "status": core.status_of(findings),
              "note": "Explore cheaply (thumbnails, blockouts), then constrain promising families through representative production tests."}
    if args.output:
        core.write_text(args.output, json.dumps(report, indent=2) + "\n", args.force, sources=[args.spec])
    return report


# ---------------------------------------------------------------- mutate
def cmd_mutate(args):
    spec = core.load_json(args.spec)
    require_valid(spec, "exploration-matrix.schema.json")
    terr = spec.get("territories") or []
    ops = spec.get("operations") or []
    rounds = int(spec.get("rounds") or 3)
    if len(terr) < 2:
        raise ValueError("mutate needs at least two territories")
    if len(ops) < len(terr):
        raise ValueError(f"mutate needs at least as many operations ({len(ops)}) as territories ({len(terr)}) so no operation repeats in a round")
    if rounds > len(ops):
        raise ValueError(f"rounds ({rounds}) cannot exceed operations ({len(ops)}): an operation would repeat on a branch")
    schedule = []
    for r in range(rounds):
        schedule.append({"round": r + 1, "assignments": [
            {"branch": t["id"], "operation": ops[(i + r) % len(ops)],
             "work_from": "the strongest fragment of this branch" if r else "; ".join(t.get("fragments") or []) or "the territory's promising fragment",
             "keep_of_parent": "only enough to know what changed"} for i, t in enumerate(terr)]})
    ok = all(len({a["operation"] for a in rd["assignments"]}) == len(terr) for rd in schedule) and all(
        len({rd["assignments"][i]["operation"] for rd in schedule}) == rounds for i in range(len(terr)))
    findings = []
    if not ok:
        findings.append(core.finding("FAIL", "schedule-repeats", "an operation repeats inside a round or on a branch", "add operations or reduce rounds"))
    report = {"tool": "exploration_matrix", "command": "mutate", "territories": [t["id"] for t in terr], "operations": ops, "schedule": schedule,
              "after_the_rounds": "Regroup the results by the concept they now express, transfer discoveries between branches, and turn the strongest result into a visible rough.",
              "note": "One author running these rounds does not reproduce independent participants; keep the territories genuinely independent at the start.",
              "findings": findings, "status": core.status_of(findings)}
    if args.output:
        core.write_text(args.output, json.dumps(report, indent=2) + "\n", args.force, sources=[args.spec])
    return report


# ---------------------------------------------------------------- sheet
def cmd_sheet(args):
    from PIL import Image, ImageDraw
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    variants, conditions = plan["variants"], plan["conditions"]
    pattern = args.pattern
    frames = Path(args.frames)
    cw, ch = args.cell
    head_h, side_w, margin = 26, 190, 6
    sheet = Image.new("RGB", (side_w + len(conditions) * (cw + margin) + margin, head_h + len(variants) * (ch + margin) + margin), (24, 24, 28))
    d = ImageDraw.Draw(sheet)
    f = core.get_font(12)
    missing, native, cells, findings = [], set(), [], []
    for ci, cond in enumerate(conditions):
        d.text((side_w + ci * (cw + margin) + margin, 6), str(cond)[:int(cw / 7)], fill=(235, 235, 235), font=f)
    for ri, v in enumerate(variants):
        y = head_h + ri * (ch + margin)
        label = v["id"] + "\n" + "\n".join(f"{k}: {val}" for k, val in v["parameters"].items() if k in (plan.get("axes") and [a["name"] for a in plan["axes"] if a["class"] == "structural"] or v["parameters"]))
        d.text((margin, y), label[:200], fill=(235, 235, 235), font=f)
        for ci, cond in enumerate(conditions):
            x = side_w + ci * (cw + margin)
            name = pattern.format(variant=v["id"], condition=slug(cond), condition_slug=slug(cond), id=f"{v['id']}__{slug(cond)}")
            path = frames / name
            if not path.exists():
                missing.append(str(path))
                d.rectangle((x, y, x + cw, y + ch), outline=(200, 90, 90))
                d.text((x + 6, y + 6), "missing", fill=(200, 90, 90), font=f)
                continue
            im = core.open_rgba(path)
            native.add(im.size)
            scale = min(cw / im.width, ch / im.height, 1.0)
            shown = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS) if scale < 1 else im
            tile = Image.new("RGB", (cw, ch), (44, 44, 50))
            tile.paste(shown, ((cw - shown.width) // 2, (ch - shown.height) // 2), shown)
            sheet.paste(tile, (x, y))
            cells.append({"cell": f"{v['id']}@{cond}", "file": str(path), "native_size": list(im.size), "scale": round(scale, 3)})
    if missing and not args.allow_missing:
        findings.append(core.finding("FAIL", "missing-cells", f"{len(missing)} cell image(s) are missing", "render them, or pass --allow-missing to lay out what exists"))
    elif missing:
        findings.append(core.finding("WARN", "missing-cells", f"{len(missing)} cell image(s) are missing", "the sheet shows them as empty frames; render them before comparing"))
    if len(native) > 1:
        findings.append(core.finding("WARN", "mixed-native-sizes", f"cells have {len(native)} different native sizes", "render at one size so every cell is previewed at the same scale"))
    report = {"tool": "exploration_matrix", "command": "sheet", "rows": len(variants), "columns": len(conditions), "cells": cells, "missing": missing,
              "findings": findings, "status": core.status_of(findings)}
    if report["status"] != "FAIL" or args.allow_missing:
        core.save_image(sheet, args.output, args.force)
        report["output"] = str(Path(args.output).resolve())
    return report


# ---------------------------------------------------------------- wedge
PARAMS = {"blur": "Gaussian blur sigma in pixels", "levels": "greyscale value groups (N tones)", "detail": "detail gain above the feature scale (0 removes it, 1 keeps it, above 1 boosts it)",
          "unsharp": "unsharp-mask amount", "grain": "luminance grain standard deviation (0..255 units)", "scale": "reduction fraction, viewed back at full size",
          "contrast": "contrast about mid grey in encoded sRGB"}


def apply_param(rgb, name, value, seed, short):
    """rgb float 0..1 array -> processed float array."""
    if name == "blur":
        return np.stack([core.gaussian(rgb[..., c], value) for c in range(3)], axis=-1)
    if name == "levels":
        n = int(round(value))
        if n < 2:
            raise ValueError("levels must be at least 2")
        l = core.lstar_from_rgb(rgb)
        edges = np.quantile(l, np.linspace(0, 1, n + 1))
        idx = np.clip(np.digitize(l, edges[1:-1]), 0, n - 1)
        means = np.array([l[idx == k].mean() if (idx == k).any() else 50 for k in range(n)])
        grey = core.lstar_to_gray(means[idx]) / 255.0
        return np.repeat(grey[..., None], 3, axis=-1)
    if name == "detail":
        sigma = max(1.0, 0.004 * short)
        low = np.stack([core.gaussian(rgb[..., c], sigma) for c in range(3)], axis=-1)
        return low + value * (rgb - low)
    if name == "unsharp":
        sigma = max(0.8, 0.003 * short)
        low = np.stack([core.gaussian(rgb[..., c], sigma) for c in range(3)], axis=-1)
        return rgb + value * (rgb - low)
    if name == "grain":
        rng = np.random.default_rng(seed)
        return rgb + rng.normal(0, value / 255.0, rgb.shape[:2])[..., None]
    if name == "scale":
        from PIL import Image
        img = Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8))
        small = img.resize((max(1, round(img.width * value)), max(1, round(img.height * value))), Image.LANCZOS)
        return np.asarray(small.resize(img.size, Image.BICUBIC), dtype=np.float64) / 255
    if name == "contrast":
        return 0.5 + value * (rgb - 0.5)
    raise ValueError(f"unknown parameter {name!r}; use {', '.join(PARAMS)}")


def focal_delta(l, box):
    x0, y0, x1, y1 = box
    mw, mh = (x1 - x0) // 2, (y1 - y0) // 2
    outer = np.zeros(l.shape, bool)
    outer[max(0, y0 - mh):y1 + mh, max(0, x0 - mw):x1 + mw] = True
    inner = np.zeros(l.shape, bool)
    inner[y0:y1, x0:x1] = True
    ring = outer & ~inner
    return float(abs(l[inner].mean() - l[ring].mean())) if ring.any() else 0.0


def cmd_wedge(args):
    from PIL import Image
    image = core.fit_image(core.open_rgba(args.input), args.max_side)
    rgb = core.composite_rgb(image)
    short = min(rgb.shape[:2])
    v1 = [float(v) for v in args.values.split(",")]
    v2 = [float(v) for v in args.values2.split(",")] if args.param2 else [None]
    box = core.parse_region(args.focal, (rgb.shape[1], rgb.shape[0]), core.source_size(image)) if args.focal else None
    base_l = core.lstar_from_rgb(rgb)
    base_delta = focal_delta(base_l, box) if box else None
    outdir = Path(args.outdir)
    rows, tiles, findings, edge = [], [], [], {}
    for b in v2:
        for a in v1:
            out = apply_param(rgb, args.param, a, args.seed, short)
            if args.param2:
                out = apply_param(np.clip(out, 0, 1), args.param2, b, args.seed, short)
            out = np.clip(out, 0, 1)
            l = core.lstar_from_rgb(out)
            label = f"{args.param} {a:g}" + (f", {args.param2} {b:g}" if args.param2 else "")
            name = f"wedge_{args.param}_{slug(a)}" + (f"_{args.param2}_{slug(b)}" if args.param2 else "") + ".png"
            img = Image.fromarray((out * 255 + 0.5).astype(np.uint8))
            core.save_image(img, outdir / name, args.force)
            row = {"label": label, "file": str(Path(outdir / name).resolve()), "mean_abs_L_change_from_original": round(float(np.abs(l - base_l).mean()), 3)}
            if box:
                row["focal_delta_L"] = round(focal_delta(l, box), 2)
                if row["focal_delta_L"] < args.min_focal_delta:
                    findings.append(core.finding("WARN", "focal-contrast-below-limit", f"{label}: focal contrast {row['focal_delta_L']:.1f} L* is below {args.min_focal_delta}",
                                                 "this is past the useful range for the hierarchy; keep the setting inside the last passing value"))
                    edge.setdefault(f"{args.param2} {b:g}" if args.param2 else "first failing value", label)
            rows.append(row)
            tiles.append((img, label + (f"  dL {row['focal_delta_L']}" if box else "")))
    report = {"tool": "exploration_matrix", "command": "wedge", "input": str(args.input), "parameter": {args.param: PARAMS[args.param]},
              "second_parameter": ({args.param2: PARAMS[args.param2]} if args.param2 else None), "original_focal_delta_L": None if base_delta is None else round(base_delta, 2),
              "cells": rows, "failure_edge": edge or None, "findings": findings, "status": core.status_of(findings),
              "note": "A wedge isolates one variable. A combined proof under production conditions is still required."}
    if args.sheet:
        cols = len(v1)
        sheet, _ = core.contact_sheet(tiles, min(cols, 5), (300, 200), title=f"Wedge: {args.param}" + (f" x {args.param2}" if args.param2 else ""))
        core.save_image(sheet, args.sheet, args.force)
        report["sheet"] = str(Path(args.sheet).resolve())
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    import contextlib
    import io
    from PIL import Image, ImageDraw
    checks = 0
    spec = {"subject": "cast", "axes": [{"name": "silhouette", "class": "structural", "levels": ["tall", "wide", "asym"]},
                                        {"name": "edge", "class": "structural", "levels": ["hard", "lost"]},
                                        {"name": "palette", "class": "cosmetic", "levels": ["warm", "cool", "mono"]}],
            "conditions": ["neutral", "action", "crowd"], "limit": 4}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "s.json").write_text(json.dumps(spec))
        ns = argparse.Namespace(spec=str(td / "s.json"), output=str(td / "plan.json"), force=False)
        rep = cmd_plan(ns)
        assert rep["full_set_size"] == 6 and rep["kept"] == 4 and rep["cells_to_render"] == 12
        used = {(k, v["parameters"][k]) for v in rep["variants"] for k in ("silhouette", "edge")}
        assert len(used) == 5, used                                     # every level of both structural axes is used
        assert all(v["parameters"]["palette"] == "warm" for v in rep["variants"])
        checks += 3
        cos = {**spec, "axes": [{"name": "palette", "class": "cosmetic", "levels": ["a", "b", "c"]}], "limit": None}
        (td / "c.json").write_text(json.dumps({k: v for k, v in cos.items() if v is not None}))
        bad = cmd_plan(argparse.Namespace(spec=str(td / "c.json"), output=None, force=False))
        assert bad["status"] == "FAIL" and bad["findings"][0]["code"] == "no-structural-axis"
        checks += 1
        try:
            cmd_plan(ns)
            raise AssertionError("existing plan was overwritten")
        except FileExistsError:
            checks += 1
        m = {"territories": [{"id": "A", "fragments": ["a1"]}, {"id": "B"}, {"id": "C"}], "operations": ["scale", "invert", "remove", "exaggerate"], "rounds": 3}
        (td / "m.json").write_text(json.dumps(m))
        rep = cmd_mutate(argparse.Namespace(spec=str(td / "m.json"), output=None, force=False))
        assert rep["status"] == "PASS" and len(rep["schedule"]) == 3
        m["rounds"] = 5
        (td / "m2.json").write_text(json.dumps(m))
        try:
            cmd_mutate(argparse.Namespace(spec=str(td / "m2.json"), output=None, force=False))
            raise AssertionError("repeating rounds accepted")
        except ValueError:
            checks += 2
        # sheet: render the planned cells, drop one, and check the missing cell is named
        (td / "cells").mkdir()
        for v in rep_plan_variants(td / "plan.json"):
            for c in v["cells"]:
                if v["id"] == "V02" and c["condition"] == "action":
                    continue
                Image.new("RGB", (120, 80), (40 + 20 * int(v["id"][1:]), 90, 120)).save(td / "cells" / c["file"])
        sh = argparse.Namespace(plan=str(td / "plan.json"), frames=str(td / "cells"), pattern="{variant}__{condition}.png", cell=(160, 110), output=str(td / "sheet.png"),
                                allow_missing=True, force=False)
        rep = cmd_sheet(sh)
        assert len(rep["missing"]) == 1 and rep["status"] == "WARN" and (td / "sheet.png").exists() and len(rep["cells"]) == 11
        strict = cmd_sheet(argparse.Namespace(**{**vars(sh), "allow_missing": False, "output": str(td / "sheet2.png")}))
        assert strict["status"] == "FAIL" and not (td / "sheet2.png").exists()
        checks += 2
        # wedge: blur lowers focal contrast monotonically and the failure edge is found
        img = Image.new("RGB", (300, 200), (80, 80, 80))
        ImageDraw.Draw(img).ellipse((115, 65, 155, 105), fill=(240, 240, 240))
        img.save(td / "still.png")
        wg = argparse.Namespace(input=str(td / "still.png"), param="contrast", values="1,0.5,0.2,0.05", param2=None, values2=None, focal="110,60,50,50", min_focal_delta=8.0,
                                outdir=str(td / "w"), sheet=str(td / "w.png"), seed=1, max_side=1400, force=False)
        rep = cmd_wedge(wg)
        d = [c["focal_delta_L"] for c in rep["cells"]]
        assert d == sorted(d, reverse=True) and rep["failure_edge"] == {"first failing value": "contrast 0.2"}, (d, rep["failure_edge"])
        assert len(list((td / "w").glob("*.png"))) == 4
        blur = cmd_wedge(argparse.Namespace(**{**vars(wg), "param": "blur", "values": "0,3,9", "outdir": str(td / "w2"), "sheet": None}))
        ch = [c["mean_abs_L_change_from_original"] for c in blur["cells"]]
        assert ch[0] == 0 and ch == sorted(ch), ch
        checks += 3
        for p, v in (("levels", 3), ("detail", 0), ("unsharp", 1.5), ("grain", 8), ("scale", 0.25), ("contrast", 0.5)):
            out = apply_param(np.asarray(img, dtype=np.float64) / 255, p, v, 1, 200)
            assert out.shape == (200, 300, 3)
        a = apply_param(np.full((20, 20, 3), 0.5), "grain", 8, 7, 20)
        b = apply_param(np.full((20, 20, 3), 0.5), "grain", 8, 7, 20)
        assert np.array_equal(a, b)                                    # seeded, so a wedge can be recreated
        checks += 2
        try:
            cmd_wedge(wg)
            raise AssertionError("existing wedge cells were overwritten")
        except FileExistsError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def rep_plan_variants(path):
    return json.loads(Path(path).read_text())["variants"]


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
    p = sub.add_parser("plan", help="axes x conditions matrix")
    p.add_argument("--spec", required=True)
    p.add_argument("--output", help="write the plan JSON here")
    common(p)
    m = sub.add_parser("mutate", help="serial mutation schedule")
    m.add_argument("--spec", required=True)
    m.add_argument("--output")
    common(m)
    s = sub.add_parser("sheet", help="matrix sheet from rendered cells")
    s.add_argument("--plan", required=True)
    s.add_argument("--frames", required=True, help="folder of rendered cells")
    s.add_argument("--pattern", default="{variant}__{condition}.png", help="cell file name; {variant}, {condition} (slug) and {id} are filled")
    s.add_argument("--cell", type=lambda t: core.parse_size(t), default=(240, 160), help="cell size WxH")
    s.add_argument("--allow-missing", action="store_true")
    s.add_argument("--output", required=True)
    common(s)
    w = sub.add_parser("wedge", help="controlled parameter variants of one still")
    w.add_argument("--input", required=True)
    w.add_argument("--param", required=True, choices=list(PARAMS))
    w.add_argument("--values", required=True, help="comma-separated values")
    w.add_argument("--param2", choices=list(PARAMS))
    w.add_argument("--values2")
    w.add_argument("--focal", help="region whose contrast with its surround is measured")
    w.add_argument("--min-focal-delta", type=float, default=8.0, help="smallest focal contrast in L* that still counts as inside the useful range")
    w.add_argument("--seed", type=int, default=1, help="grain seed")
    w.add_argument("--max-side", type=int, default=1400)
    w.add_argument("--outdir", required=True)
    w.add_argument("--sheet")
    common(w)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose plan, mutate, sheet or wedge (or --self-test)")
    try:
        if args.command == "wedge" and bool(args.param2) != bool(args.values2):
            raise ValueError("--param2 and --values2 go together")
        report = {"plan": cmd_plan, "mutate": cmd_mutate, "sheet": cmd_sheet, "wedge": cmd_wedge}[args.command](args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
