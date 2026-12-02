#!/usr/bin/env python3
"""Plan, render, lay out and measure controlled look wedges.

A wedge answers one named question: it holds the scene, light, camera and viewing condition fixed and
varies one interpretable parameter (a sweep), two (a pair or grid), or samples a wider space (Latin
hypercube, or a covering subset of candidates). Every cell carries an exact label, so the chosen
result can be recreated.

Subcommands
  plan     build the wedge from a JSON spec: grid (Cartesian product, level-balanced when a limit cuts
           it), sweep (one or two varied axes with everything else held), lhs (Latin hypercube over
           ranges) or select (a farthest-point covering subset of existing candidates).
  apply    render the cells from one real frame when every varied parameter is an image-domain look
           operation (white balance, exposure, contrast, Oklab saturation, ASC CDL, tone curve, grain).
           Material, light and camera axes cannot be faked on a frame: render those upstream.
  sheet    lay out cells rendered elsewhere (renderer, compositor, engine capture) as a labelled contact
           sheet at one scale, rows and columns following the axes. Missing files are named, not dropped.
  measure  measure every cell (exposure, contrast range, clipping, crushing, chroma, hue, detail, and
           CIEDE2000 against a reference cell) and find where authored limits start to fail along each
           varied axis: the useful range and its failure edge.

Usage
  look_wedge.py plan --spec spec.json --output plan.json [--force]
  look_wedge.py apply --plan plan.json --input frame.png [--encoding srgb] --outdir cells/ [--sheet s.png]
                      [--bits 8|16] [--zoom x,y,w,h] [--report r.json] [--force]
  look_wedge.py sheet --plan plan.json --frames cells/ [--pattern "{id}.png"] --output s.png
                      [--allow-missing] [--zoom x,y,w,h] [--report r.json] [--force]
  look_wedge.py measure --plan plan.json --frames cells/ [--pattern "{id}.png"] [--encoding srgb]
                        [--region x,y,w,h] [--reference ID] [--limit "clipped_fraction<=0.01" ...]
                        [--output r.json] [--force]
  look_wedge.py --self-test
Spec keys: question, mode, held {name: value}, axes {name: {values: [...]} | {min, max, steps[, scale:
log]} | {centre, step, steps_each_side} | {min, max} for lhs}, limit (grid), count and seed (lhs),
candidates [{id, params}] and k (select), falsifier (optional). plan checks the spec against the Skill's
assets/look-wedge.schema.json before building. Needs numpy; apply and sheet need Pillow.
Exit 0 completed without FAIL findings, 1 a FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _look_image as li  # noqa: E402
from _look_io import (emit_json, finding, finite, load_json, overall, parse_region, read_image,  # noqa: E402
                      write_bytes, write_image)
from _schema_check import require_valid  # noqa: E402

GRID_CEILING = 200000


# ---------------------------------------------------------------- planning
def cell_id(parameters):
    """First 12 hex digits of the SHA-256 of the canonical parameter record (sorted keys, no spaces)."""
    canonical = json.dumps(parameters, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]


def _fmt(value):
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def axis_values(name, spec):
    """Expand one axis spec to its list of values."""
    if isinstance(spec, list):
        spec = {"values": spec}
    if not isinstance(spec, dict):
        raise ValueError(f"axis {name} must be a list or an object")
    if "values" in spec:
        values = spec["values"]
        if not isinstance(values, list) or not values:
            raise ValueError(f"axis {name}.values must be a non-empty list")
        return values
    if {"centre", "step", "steps_each_side"} <= set(spec):
        c, s = finite(spec["centre"], f"{name}.centre"), finite(spec["step"], f"{name}.step", minimum=1e-12)
        n = int(spec["steps_each_side"])
        if n < 1:
            raise ValueError(f"{name}.steps_each_side must be >= 1")
        return [round(c + k * s, 10) for k in range(-n, n + 1)]
    if {"min", "max", "steps"} <= set(spec):
        lo, hi = finite(spec["min"], f"{name}.min"), finite(spec["max"], f"{name}.max")
        steps = int(spec["steps"])
        if steps < 2 or hi <= lo:
            raise ValueError(f"{name} needs steps >= 2 and max > min")
        if spec.get("scale") == "log":
            if lo <= 0:
                raise ValueError(f"{name}: a log scale needs min > 0")
            return [round(lo * (hi / lo) ** (i / (steps - 1)), 10) for i in range(steps)]
        return [round(lo + (hi - lo) * i / (steps - 1), 10) for i in range(steps)]
    raise ValueError(f"axis {name} needs values, min/max/steps or centre/step/steps_each_side")


def _make_cells(held, axes_names, combos):
    cells = []
    for combo in combos:
        varied = dict(zip(axes_names, combo))
        parameters = dict(held)
        parameters.update(varied)
        label = ", ".join(f"{k}={_fmt(v)}" for k, v in varied.items())
        cells.append({"id": cell_id(parameters), "label": label, "varied": varied, "parameters": parameters})
    return cells


def _farthest(points, k, start=None):
    """Greedy farthest-point selection on rows of `points` (already normalised to comparable units)."""
    n = len(points)
    if start is None:
        centroid = points.mean(axis=0)
        start = int(np.argmax(((points - centroid) ** 2).sum(axis=1)))
    chosen = [start]
    best = ((points - points[start]) ** 2).sum(axis=1)
    while len(chosen) < k:
        nxt = int(np.argmax(np.where(np.isin(np.arange(n), chosen), -1.0, best)))
        chosen.append(nxt)
        best = np.minimum(best, ((points - points[nxt]) ** 2).sum(axis=1))
    return chosen, np.sqrt(best)


def plan_grid(spec, held, axes):
    names = list(axes)
    lists = [axis_values(n, axes[n]) for n in names]
    total = math.prod(len(v) for v in lists)
    limit = int(spec.get("limit", 1000))
    if limit < 1:
        raise ValueError("limit must be >= 1")
    findings, coverage = [], {}
    if total <= limit:
        combos = list(itertools.product(*lists))
    else:
        if total > GRID_CEILING:
            raise ValueError(f"the full grid has {total} cells; use mode lhs for a space this large")
        index_combos = np.array(list(itertools.product(*[range(len(v)) for v in lists])))
        norm = index_combos / np.array([max(len(v) - 1, 1) for v in lists], dtype=float)
        covered = [set() for _ in names]
        chosen, best = [], np.full(len(index_combos), np.inf)
        for _ in range(limit):
            # first cover levels no chosen cell has used yet, then spread by distance
            fresh = sum((~np.isin(index_combos[:, a], list(covered[a]))).astype(int) for a in range(len(names)))
            score = fresh * 10.0 + np.where(np.isinf(best), 0.0, best)
            score[chosen] = -1.0
            pick = int(np.argmax(score))
            chosen.append(pick)
            for a in range(len(names)):
                covered[a].add(int(index_combos[pick, a]))
            best = np.minimum(best, np.sqrt(((norm - norm[pick]) ** 2).sum(axis=1)))
        combos = [tuple(lists[a][index_combos[c][a]] for a in range(len(names))) for c in sorted(chosen)]
        for a, n in enumerate(names):
            coverage[n] = f"{len(covered[a])} of {len(lists[a])} levels"
        findings.append(finding("WARN", "grid-truncated",
                                f"the full grid has {total} cells; {limit} were chosen to use every level of every axis "
                                "first and then to spread apart. Raise limit or split the question to see all.",
                                total=total, limit=limit, level_coverage=coverage))
    return _make_cells(held, names, combos), total, findings, coverage


def plan_sweep(spec, held, axes):
    names = list(axes)
    if len(names) not in (1, 2):
        raise ValueError("a sweep varies one parameter (or two for a pair); use grid or lhs for more")
    overlap = sorted(set(names) & set(held))
    if overlap:
        raise ValueError(f"{overlap} are both held and varied")
    findings = []
    if not held:
        findings.append(finding("WARN", "nothing-held",
                                "name the held scene, light, camera, exposure and display so a cell can be recreated"))
    lists = [axis_values(n, axes[n]) for n in names]
    if len(lists[0]) < 3 and len(names) == 1:
        findings.append(finding("WARN", "short-bracket",
                                "fewer than three values cannot show a useful range and a failure edge on both sides"))
    return _make_cells(held, names, itertools.product(*lists)), math.prod(len(v) for v in lists), findings, {}


def plan_lhs(spec, held, axes):
    count = int(spec.get("count", 0))
    if count < 2:
        raise ValueError("lhs needs count >= 2")
    rng = np.random.default_rng(int(spec.get("seed", 0)))
    names = list(axes)
    unit = np.zeros((count, len(names)))
    for a in range(len(names)):
        unit[:, a] = (rng.permutation(count) + rng.random(count)) / count
    combos = []
    for row in unit:
        combo = []
        for a, n in enumerate(names):
            ax = axes[n]
            lo, hi = finite(ax.get("min"), f"{n}.min"), finite(ax.get("max"), f"{n}.max")
            if hi <= lo:
                raise ValueError(f"{n}: max must exceed min")
            if ax.get("scale") == "log":
                if lo <= 0:
                    raise ValueError(f"{n}: a log scale needs min > 0")
                combo.append(round(lo * (hi / lo) ** row[a], 8))
            else:
                combo.append(round(lo + (hi - lo) * row[a], 8))
        combos.append(tuple(combo))
    diffs = unit[:, None, :] - unit[None, :, :]
    dist = np.sqrt((diffs ** 2).sum(-1)) + np.eye(count) * 9
    coverage = {"min_pairwise_distance_unit": round(float(dist.min()), 4), "seed": int(spec.get("seed", 0))}
    return _make_cells(held, names, combos), count, [], coverage


def plan_select(spec, held, axes):
    """The coverage selector: normalise each candidate onto the axis ranges, seed with the candidate
    farthest from the centroid, then add the candidate farthest from everything chosen."""
    candidates = spec.get("candidates") or []
    k = int(spec.get("k", 0))
    if not candidates or k <= 0 or k > len(candidates):
        raise ValueError("select needs candidates and 1 <= k <= len(candidates)")
    names = list(axes)
    rows = []
    for c in candidates:
        if "id" not in c or not isinstance(c.get("params"), dict):
            raise ValueError("each candidate needs id and params")
        row = []
        for n in names:
            lo, hi = finite(axes[n].get("min"), f"{n}.min"), finite(axes[n].get("max"), f"{n}.max")
            if hi <= lo:
                raise ValueError(f"{n}: max must exceed min")
            row.append((finite(c["params"].get(n), f"{c['id']}.{n}") - lo) / (hi - lo))
        rows.append(row)
    points = np.array(rows)
    chosen, uncovered = _farthest(points, k)
    cells = []
    for i in chosen:
        parameters = dict(held)
        parameters.update(candidates[i]["params"])
        varied = {n: candidates[i]["params"][n] for n in names}
        cells.append({"id": str(candidates[i]["id"]), "label": ", ".join(f"{n}={_fmt(v)}" for n, v in varied.items()),
                      "varied": varied, "parameters": parameters})
    coverage = {"selected": [str(candidates[i]["id"]) for i in chosen],
                "max_uncovered_distance": round(float(uncovered.max()), 6),
                "mean_uncovered_distance": round(float(uncovered.mean()), 6)}
    return cells, len(candidates), [], coverage


PLANNERS = {"grid": plan_grid, "sweep": plan_sweep, "lhs": plan_lhs, "select": plan_select}


def build_plan(spec):
    mode = spec.get("mode", "grid")
    if mode not in PLANNERS:
        raise ValueError(f"mode must be one of {sorted(PLANNERS)}")
    held = spec.get("held", {}) or {}
    axes = spec.get("axes") or spec.get("parameters")       # 'parameters' is the older grid key, still accepted
    if not isinstance(held, dict) or not isinstance(axes, dict) or not axes:
        raise ValueError("spec needs axes as a non-empty object and held as an object")
    findings = []
    if not spec.get("question"):
        findings.append(finding("WARN", "no-question", "state the question this wedge answers; a wedge without one "
                                "invites choosing by overall attractiveness"))
    cells, total, more, coverage = PLANNERS[mode](spec, held, axes)
    findings += more
    ids = [c["id"] for c in cells]
    if len(set(ids)) != len(ids):
        findings.append(finding("FAIL", "duplicate-cells", "two cells have identical parameters; remove the duplicate values"))
    return {"tool": "look_wedge", "operation": "plan", "status": overall(findings), "question": spec.get("question"),
            "falsifier": spec.get("falsifier"), "mode": mode, "held": held, "axes": axes, "theoretical_total": total,
            "emitted": len(cells), "coverage": coverage, "cells": cells, "findings": findings}


# ---------------------------------------------------------------- rendering, layout, measurement
def load_linear(path, encoding):
    array, info = read_image(path)
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    alpha = array[..., 3] if array.shape[-1] == 4 else None
    if info["bits"] == "float" and encoding != "linear":
        encoding = "linear"                          # .hdr and .npy carry linear light already
    return li.decode(array[..., :3], encoding), alpha, info


def _layout(plan):
    """Rows and columns for the sheet: two varied axes become a table, otherwise a near-square grid."""
    names = list(plan.get("axes") or {})
    cells = plan["cells"]
    if plan.get("mode") in ("grid", "sweep") and len(names) == 2:
        rows = list(dict.fromkeys(json.dumps(c["varied"][names[0]]) for c in cells))
        cols = list(dict.fromkeys(json.dumps(c["varied"][names[1]]) for c in cells))
        slots = {(rows.index(json.dumps(c["varied"][names[0]])), cols.index(json.dumps(c["varied"][names[1]]))): c
                 for c in cells}
        return len(cols), [slots.get((r, k)) for r in range(len(rows)) for k in range(len(cols))]
    if len(names) == 1:
        return min(len(cells), 8), list(cells)          # a one-axis bracket reads left to right
    columns = max(1, math.ceil(math.sqrt(len(cells))))
    return columns, list(cells)


def _cell_label(cell):
    return f"{cell['label']}\n{cell['id']}"


def apply_plan(plan, frame, encoding, outdir, bits, force):
    lin, alpha, info = load_linear(frame, encoding)
    varied = sorted({k for c in plan["cells"] for k in c["varied"]})
    _, upstream = li.split_look_params({k: 0 for k in varied})
    if upstream:
        raise ValueError(f"varied parameters {upstream} are not image operations; render those cells upstream "
                         "and lay them out with the sheet subcommand")
    rendered, rows = {}, []
    for cell in plan["cells"]:
        look, _ = li.split_look_params(cell["parameters"])
        codes, report = li.apply_look(lin, look, "srgb")
        out = Path(outdir) / f"{cell['id']}.png"
        written = write_image(out, codes if alpha is None else np.concatenate([codes, alpha[..., None]], -1),
                              bits=bits, force=force, sources=[frame])
        rendered[cell["id"]] = codes
        rows.append({"id": cell["id"], "label": cell["label"], "path": written,
                     "metrics": li.frame_metrics(li.srgb_decode(codes), alpha), **report})
    conditions = {k: v for k, v in plan.get("held", {}).items() if k not in li.LOOK_DEFAULTS}
    return rendered, {"source": str(frame), "source_encoding": encoding, "source_info": info,
                      "held_conditions_of_source": conditions, "cells": rows}


def gather(plan, frames, pattern, encoding, allow_missing):
    """Load each cell's frame. Returns ({id: (linear, alpha)}, missing ids, size problems)."""
    loaded, missing = {}, []
    for index, cell in enumerate(plan["cells"]):
        fields = {"id": cell["id"], "index": index, **{k: v for k, v in cell["parameters"].items()}}
        try:
            name = pattern.format(**fields)
        except (KeyError, IndexError, ValueError) as exc:
            raise ValueError(f"pattern {pattern!r} cannot be filled for cell {cell['id']}: {exc}") from exc
        path = Path(frames) / name
        if not path.is_file():
            missing.append({"id": cell["id"], "expected": str(path)})
            continue
        lin, alpha, _ = load_linear(path, encoding)
        loaded[cell["id"]] = (lin, alpha, str(path))
    if missing and not allow_missing:
        return loaded, missing
    return loaded, missing


def make_sheet(plan, images, title, zoom_region):
    """images: {id: code values}. Cells of different sizes are letterboxed to the largest, never rescaled."""
    columns, slots = _layout(plan)
    sizes = {v.shape[:2] for v in images.values()}
    findings = []
    height = max(s[0] for s in sizes) if sizes else 16
    width = max(s[1] for s in sizes) if sizes else 16
    if len(sizes) > 1:
        findings.append(finding("WARN", "mixed-sizes", "cells differ in size; they are letterboxed, not rescaled. "
                                "Render every cell at one size before judging scale-dependent detail.",
                                sizes=[f"{w}x{h}" for h, w in sorted(sizes)]))
    cells = []
    for slot in slots:
        if slot is None:
            cells.append((np.full((height, width, 3), 0.11), "(no cell)"))
        elif slot["id"] in images:
            cells.append((li.letterbox(images[slot["id"]][..., :3], width, height, 0.11), _cell_label(slot)))
        else:
            tile = np.full((height, width, 3), 0.11)
            tile[:: 6, :] = 0.35
            cells.append((tile, f"MISSING\n{slot['id']}"))
    return li.contact_sheet(cells, columns, title=title, zoom_region=zoom_region), findings


def _save_sheet(sheet, path, force, sources):
    import io
    buffer = io.BytesIO()
    sheet.save(buffer, format="PNG")
    return write_bytes(path, buffer.getvalue(), force, sources)


LIMIT_RE = re.compile(r"^\s*([a-z_0-9]+)\s*(<=|>=|<|>)\s*(-?[0-9.]+(?:e-?\d+)?)\s*$")


def parse_limit(text):
    match = LIMIT_RE.match(text)
    if not match:
        raise ValueError(f"limit must look like metric<=value, got {text!r}")
    return match.group(1), match.group(2), float(match.group(3))


def _check(value, op, bound):
    return {"<=": value <= bound, ">=": value >= bound, "<": value < bound, ">": value > bound}[op]


def measure_plan(plan, loaded, region, reference, limits):
    rows, findings = [], []
    ref = None
    if reference is not None:
        if reference not in loaded:
            raise ValueError(f"reference cell {reference} has no frame")
        ref = li.lab_from_linear(np.maximum(loaded[reference][0], 0.0))
    for cell in plan["cells"]:
        if cell["id"] not in loaded:
            continue
        lin, alpha, path = loaded[cell["id"]]
        metrics = li.frame_metrics(lin, alpha, region)
        if ref is not None:
            lab = li.lab_from_linear(np.maximum(lin, 0.0))
            if lab.shape != ref.shape:
                raise ValueError(f"cell {cell['id']} and the reference differ in size")
            de = li.delta_e2000(ref, lab)
            if region is not None:
                x, y, w, h = region
                de = de[y:y + h, x:x + w]
            metrics["de2000_vs_reference_mean"] = round(float(de.mean()), 4)
            metrics["de2000_vs_reference_p95"] = round(float(np.percentile(de, 95)), 4)
        checks = {}
        for metric, op, bound in limits:
            if metric not in metrics or metrics[metric] is None:
                raise ValueError(f"unknown or unavailable metric {metric!r}; known: {sorted(metrics)}")
            checks[f"{metric}{op}{bound:g}"] = bool(_check(metrics[metric], op, bound))
        rows.append({"id": cell["id"], "label": cell["label"], "varied": cell["varied"], "path": path,
                     "metrics": metrics, "limits": checks, "passes": all(checks.values()) if checks else None})
    edges = []
    names = list(plan.get("axes") or {})
    if limits and len(names) == 1:
        axis = names[0]
        ordered = sorted((r for r in rows if isinstance(r["varied"].get(axis), (int, float))),
                         key=lambda r: r["varied"][axis])
        passing = [r["varied"][axis] for r in ordered if r["passes"]]
        changes = [{"between": [a["varied"][axis], b["varied"][axis]], "from": "pass" if a["passes"] else "fail",
                    "failing_limits": [k for k, ok in (b if a["passes"] else a)["limits"].items() if not ok]}
                   for a, b in zip(ordered, ordered[1:]) if a["passes"] != b["passes"]]
        edges.append({"axis": axis, "passing_values": passing, "edges": changes,
                      "range": [min(passing), max(passing)] if passing else None})
        if not passing:
            findings.append(finding("WARN", "no-passing-cell", f"no value of {axis} meets every limit; widen the bracket "
                                    "or revisit the limits"))
        elif not changes:
            findings.append(finding("WARN", "no-failure-edge", f"every tested {axis} passes; extend the bracket until a "
                                    "limit fails, so the edge of the useful range is known"))
    elif limits:
        edges.append({"passing_cells": [r["id"] for r in rows if r["passes"]],
                      "failing_cells": [r["id"] for r in rows if r["passes"] is False]})
    return rows, edges, findings


# ---------------------------------------------------------------- command line
def run(args):
    if args.command == "plan":
        spec = load_json(args.spec)
        require_valid(spec, "look-wedge.schema.json")      # the spec is the Skill's assets/look-wedge.schema.json
        result = build_plan(spec)
        emit_json(result, args.output, args.force, sources=[args.spec])
        return 1 if result["status"] == "FAIL" else 0
    plan = load_json(args.plan)
    if not isinstance(plan.get("cells"), list):
        raise ValueError("plan has no cells; build it with the plan subcommand")
    zoom = parse_region(args.zoom) if getattr(args, "zoom", None) else None
    if args.command == "apply":
        rendered, report = apply_plan(plan, args.input, args.encoding, args.outdir, args.bits, args.force)
        findings = []
        for row in report["cells"]:
            if row["clipped_code_fraction"] > 0.01:
                findings.append(finding("WARN", "cell-clips", f"{row['label']} clips {row['clipped_code_fraction']:.1%} "
                                        "of pixels; that may be the failure edge you are looking for", cell=row["id"]))
        if args.sheet:
            sheet, more = make_sheet(plan, rendered, plan.get("question") or "wedge", zoom)
            findings += more
            report["sheet"] = _save_sheet(sheet, args.sheet, args.force, [args.input])
        result = {"tool": "look_wedge", "operation": "apply", "status": overall(findings), **report, "findings": findings}
        emit_json(result, args.report, args.force, sources=[args.input])
        return 1 if result["status"] == "FAIL" else 0
    loaded, missing = gather(plan, args.frames, args.pattern, args.encoding, getattr(args, "allow_missing", False))
    findings = []
    if missing:
        allow = getattr(args, "allow_missing", False)
        findings.append(finding("WARN" if allow else "FAIL", "missing-cells",
                                f"{len(missing)} cell frame(s) are missing; render them or fix the pattern",
                                missing=missing))
    if args.command == "sheet":
        if missing and not args.allow_missing:
            result = {"tool": "look_wedge", "operation": "sheet", "status": "FAIL", "findings": findings}
            emit_json(result, args.report, args.force)
            return 1
        codes = {k: np.clip(li.srgb_encode(np.clip(v[0], 0, None)), 0, 1) for k, v in loaded.items()}
        sheet, more = make_sheet(plan, codes, plan.get("question") or "wedge", zoom)
        findings += more
        written = _save_sheet(sheet, args.output, args.force, [v[2] for v in loaded.values()])
        result = {"tool": "look_wedge", "operation": "sheet", "status": overall(findings), "output": written,
                  "cells": len(plan["cells"]), "laid_out": len(loaded), "findings": findings}
        emit_json(result, args.report, args.force)
        return 1 if result["status"] == "FAIL" else 0
    region = parse_region(args.region) if args.region else None
    limits = [parse_limit(t) for t in args.limit]
    rows, edges, more = measure_plan(plan, loaded, region, args.reference, limits)
    findings += more
    result = {"tool": "look_wedge", "operation": "measure", "status": overall(findings), "question": plan.get("question"),
              "region": region, "limits": args.limit, "cells": rows, "edges": edges, "findings": findings,
              "note": "Measurements locate ranges and failure edges; choosing within the passing range is a judgement "
                      "made by looking at the cells at delivery size and in motion."}
    emit_json(result, args.output, args.force)
    return 1 if result["status"] == "FAIL" else 0


def self_test():
    checks = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ref = build_plan({"parameters": {"duration": [0.4, 0.6], "scale": [0.9, 1.0, 1.1]}, "limit": 100,
                          "question": "reference fixture"})
        expected = [hashlib.sha256(json.dumps(dict(zip(("duration", "scale"), c)), sort_keys=True,
                                              separators=(",", ":")).encode()).hexdigest()[:12]
                    for c in itertools.product([0.4, 0.6], [0.9, 1.0, 1.1])]
        checks["grid_matches_reference_ids"] = [c["id"] for c in ref["cells"]] == expected
        cut = build_plan({"mode": "grid", "axes": {"a": {"min": 0, "max": 1, "steps": 5}, "b": [1, 2, 3, 4]},
                          "limit": 6, "question": "q"})
        level_cover = cut["findings"][0]["details"]["level_coverage"]
        checks["truncated_grid_spreads_levels"] = cut["emitted"] == 6 and level_cover["b"] == "4 of 4 levels"
        corners = {"mode": "select", "axes": {"x": {"min": 0, "max": 1}, "y": {"min": 0, "max": 1}}, "k": 2,
                   "question": "q", "candidates": [{"id": str(i), "params": {"x": i % 2, "y": i // 2}} for i in range(4)]}
        sel = build_plan(corners)
        checks["select_matches_reference"] = sel["coverage"]["selected"] == ["0", "3"] and sel["coverage"]["max_uncovered_distance"] == 1.0
        lhs = build_plan({"mode": "lhs", "axes": {"r": {"min": 0.05, "max": 0.8}, "s": {"min": 1, "max": 64, "scale": "log"}},
                          "count": 8, "seed": 3, "question": "q"})
        strata = sorted(int((c["varied"]["r"] - 0.05) / 0.75 * 8) for c in lhs["cells"])
        checks["lhs_one_sample_per_stratum"] = strata == list(range(8))
        # a real frame: grey ramp, a saturated patch and a highlight at 4x white, in linear light
        h, w = 48, 96
        lin = np.zeros((h, w, 3))
        lin[:, :, :] = np.linspace(0.005, 0.6, w)[None, :, None]
        lin[8:20, 10:30] = [0.6, 0.05, 0.03]
        lin[30:40, 70:86] = 4.0
        frame = tmp / "frame.png"
        write_image(frame, li.srgb_encode(np.clip(lin, 0, 1)), bits=16)
        spec = tmp / "spec.json"
        spec.write_text(json.dumps({"mode": "sweep", "question": "how far can exposure move before the ramp clips?",
                                    "held": {"camera": "A", "tone": "clip"},
                                    "axes": {"exposure": {"centre": 0, "step": 1, "steps_each_side": 2}}}))
        plan_path = tmp / "plan.json"
        args = build_parser().parse_args(["plan", "--spec", str(spec), "--output", str(plan_path)])
        import io
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            checks["plan_exit_0"] = run(args) == 0
            plan = load_json(plan_path)
            run(build_parser().parse_args(["apply", "--plan", str(plan_path), "--input", str(frame), "--outdir",
                                           str(tmp / "cells"), "--sheet", str(tmp / "sheet.png"), "--bits", "16"]))
            rc = run(build_parser().parse_args(["measure", "--plan", str(plan_path), "--frames", str(tmp / "cells"),
                                                "--limit", "clipped_fraction<=0.05", "--output", str(tmp / "m.json"),
                                                "--reference", plan["cells"][2]["id"]]))
        m = load_json(tmp / "m.json")
        med = {r["varied"]["exposure"]: r["metrics"]["median_luminance"] for r in m["cells"]}
        checks["exposure_one_stop_doubles_median"] = abs(med[-1] / med[-2] - 2.0) < 0.02 and abs(med[0] / med[-1] - 2.0) < 0.02
        edge = m["edges"][0]
        checks["failure_edge_found"] = rc == 0 and edge["range"] is not None and edge["range"][1] < 2 and len(edge["edges"]) >= 1
        checks["reference_cell_zero_difference"] = [r for r in m["cells"] if r["varied"]["exposure"] == 0][0]["metrics"]["de2000_vs_reference_mean"] == 0.0
        from PIL import Image
        with Image.open(tmp / "sheet.png") as im:
            checks["sheet_written"] = im.size[0] > 5 * w
        (tmp / "cells" / f"{plan['cells'][1]['id']}.png").unlink()
        with contextlib.redirect_stdout(io.StringIO()):
            missing_rc = run(build_parser().parse_args(["sheet", "--plan", str(plan_path), "--frames", str(tmp / "cells"),
                                                        "--output", str(tmp / "s2.png")]))
            allowed_rc = run(build_parser().parse_args(["sheet", "--plan", str(plan_path), "--frames", str(tmp / "cells"),
                                                        "--output", str(tmp / "s2.png"), "--allow-missing"]))
        checks["missing_cell_blocks_sheet"] = missing_rc == 1 and allowed_rc == 0
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                run(build_parser().parse_args(["sheet", "--plan", str(plan_path), "--frames", str(tmp / "cells"),
                                               "--output", str(tmp / "s2.png"), "--allow-missing"]))
            checks["refuses_overwrite"] = False
        except FileExistsError:
            checks["refuses_overwrite"] = True
        invalid = tmp / "invalid.json"
        invalid.write_text(json.dumps({"mode": "lhs", "question": "q", "axes": {"r": {"min": 0, "max": 1}}}))   # no count
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                run(build_parser().parse_args(["plan", "--spec", str(invalid), "--output", str(tmp / "invalid-plan.json")]))
            checks["spec_checked_against_schema"] = False
        except ValueError as exc:
            checks["spec_checked_against_schema"] = "look-wedge.schema.json" in str(exc) and \
                not (tmp / "invalid-plan.json").exists()
        bad = tmp / "bad.json"
        bad.write_text(json.dumps({"mode": "sweep", "held": {}, "axes": {"roughness": [0.2, 0.4, 0.6]}, "question": "q"}))
        rough = build_plan(load_json(bad))
        (tmp / "rough.json").write_text(json.dumps(rough))
        try:
            apply_plan(rough, frame, "srgb", tmp / "r", 8, False)
            checks["refuses_material_axis_on_frame"] = False
        except ValueError:
            checks["refuses_material_axis_on_frame"] = True
    ok = all(checks.values())
    return {"tool": "look_wedge", "self_test": "PASS" if ok else "FAILED", "checks": checks}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("plan", help="build a wedge plan from a JSON spec")
    p.add_argument("--spec", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("apply", help="render image-domain wedge cells from one real frame")
    p.add_argument("--plan", required=True)
    p.add_argument("--input", required=True, help="the frame to grade (PNG 8/16-bit, .hdr or .npy)")
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS, help="transfer of integer input files")
    p.add_argument("--outdir", required=True)
    p.add_argument("--sheet", help="also write a labelled contact sheet here")
    p.add_argument("--bits", type=int, choices=(8, 16), default=8)
    p.add_argument("--zoom", help="x,y,w,h crop shown enlarged beside each cell")
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")
    for name, helptext in (("sheet", "lay out cells rendered elsewhere"), ("measure", "measure cells and find failure edges")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--plan", required=True)
        p.add_argument("--frames", required=True, help="folder holding one frame per cell")
        p.add_argument("--pattern", default="{id}.png", help="file name per cell; fields: id, index, any parameter")
        p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
        p.add_argument("--force", action="store_true")
        if name == "sheet":
            p.add_argument("--output", required=True)
            p.add_argument("--allow-missing", action="store_true", help="lay out a marked placeholder for missing cells")
            p.add_argument("--zoom", help="x,y,w,h crop shown enlarged beside each cell")
            p.add_argument("--report")
        else:
            p.add_argument("--region", help="x,y,w,h to measure instead of the whole frame")
            p.add_argument("--reference", help="cell id to compare every cell against (CIEDE2000)")
            p.add_argument("--limit", action="append", default=[], help="metric<=value (repeatable)")
            p.add_argument("--output")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["self_test"] == "PASS" else 1
    if not args.command:
        parser.error("choose plan, apply, sheet or measure, or --self-test")
    try:
        return run(args)
    except FileExistsError as exc:
        print(json.dumps({"tool": "look_wedge", "error": str(exc)}), file=sys.stderr)
        return 2
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({"tool": "look_wedge", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
