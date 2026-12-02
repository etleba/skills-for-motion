#!/usr/bin/env python3
"""Design an experiment on a motion, render and measure every run, and read what the results can and cannot say.

The rules are those of animating-procedurally's parameter_study.py (designs, seeds keyed by purpose, infeasible
runs kept out of averages); the design code is adapted from it, copied and retested here. What this script
adds for creative comparison is the reading of factorial results: main effects, two-factor interactions,
nuisance variation from seeds and blocks, aliasing in a fractional design, and the unit of observation.

Subcommands:
  design   from a space (assets/experiment-space.schema.json) build one of
             grid        every combination of values lists or min/max/steps. A grid larger than --limit is
                         refused, because cutting its first rows leaves the leading factors unexplored; with
                         allow_truncate an evenly spaced subset is kept and a WARN says so.
             random, lhs n draws (Latin hypercube: one point in each of n strata of every range, strata paired
                         at random across factors). `stratified` is lhs with listed values balanced.
             oat         one at a time around the defaults, each factor at its ends
             factorial   every combination of each factor's levels (values lists, or min and max)
             fractional  a two-level half fraction: the last factor equals the product of the others (or a
                         `generator` such as D=A*B*C); reports the defining relation, resolution and aliases
             morris      elementary-effect trajectories for screening many factors
             stress      each factor at multiples of its default, then extreme corners of interacting sets
           `replicates` repeats every point with its own `seed` parameter, which is how seed noise is measured.
  run      evaluate every point and measure real output. --scene renders a built-in rough with the point's
           parameters (the scene's own parameters, plus `frames`, `size` and `fps`) and measures the frames;
           --frames-root reads a folder per point id that you rendered elsewhere; --command runs any program
           that reads the point's parameters as JSON on stdin and prints metrics as JSON. Crashes, timeouts,
           bad output and {"feasible": false} replies are infeasible points, not scores. --cache resumes.
  analyse  for a response metric: main effects, two-factor interactions, the seed or block noise they have to
           beat, and findings for what the design could not separate. With `constraints` and an oat design it
           also brackets each factor: the contiguous range that passes around the default and the first
           failing value on each side.

Effects are differences between means over a balanced design. An effect is called within noise when it is
smaller than the t-quantile times its standard error from the pooled replicate spread; without replicates
no such statement is possible and the report says so. Frames from one render are not independent
observations: declare `unit` as render or viewer, and give each cell at least two independent units.

Usage:
  experiment_design.py design --input space.json --output design.json [--force]
  experiment_design.py run --design design.json --scene sketch --output runs.json [--fps 24] [--cache runs.json]
  experiment_design.py run --design design.json --frames-root renders/ --output runs.json
  experiment_design.py run --design design.json --command "python model.py" --output runs.json
  experiment_design.py analyse --input runs.json --response motion_energy_mean [--block scene] [--noise-floor 0.01]
      [--unit render] [--constraint path_length_diag:max=2.5] [--output a.json]
  experiment_design.py --self-test
Needs numpy and Pillow for --scene and --frames-root; the rest is the standard library.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import emit_json, finding, finite, integer, load_json, missing, not_run, overall, stream  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "experiment_design"
T_CRIT = [(1, 12.706), (2, 4.303), (3, 3.182), (4, 2.776), (5, 2.571), (6, 2.447), (7, 2.365), (8, 2.306), (9, 2.262),
          (10, 2.228), (12, 2.179), (15, 2.131), (20, 2.086), (30, 2.042), (60, 2.0)]


def t_crit(df):
    if df < 1:
        return None
    for d, v in T_CRIT:
        if df <= d:
            return v
    return 1.96


# ---------------------------------------------------------------- design (adapted from parameter_study.py)
def point_id(params):
    return hashlib.sha256(json.dumps(params, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:12]


def params_of(space):
    out = {}
    for name, p in space["parameters"].items():
        if isinstance(p, list):
            out[name] = {"values": p}
            continue
        q = dict(p)
        if "values" not in q:
            q["min"], q["max"] = finite(q["min"], f"{name}.min"), finite(q["max"], f"{name}.max")
            if q["max"] < q["min"]:
                raise ValueError(f"{name}: max is below min")
            if q.get("scale") == "log" and q["min"] <= 0:
                raise ValueError(f"{name}: a log scale needs a positive min")
        out[name] = q
    return out


def unit_to_value(p, u):
    if "values" in p:
        vals = p["values"]
        return vals[min(len(vals) - 1, int(u * len(vals)))]
    if p.get("scale") == "log":
        return math.exp(math.log(p["min"]) + u * (math.log(p["max"]) - math.log(p["min"])))
    value = p["min"] + u * (p["max"] - p["min"])
    return round(value) if p.get("integer") else value


def is_fixed(p):
    return len(p["values"]) == 1 if "values" in p else p["min"] == p["max"]


def default_of(p):
    if "default" in p:
        return p["default"]
    if "values" in p:
        return p["values"][len(p["values"]) // 2]
    return unit_to_value(p, 0.5)


def factor_levels(p):
    if "values" in p:
        return list(p["values"])
    steps = int(p.get("steps", 2))
    return [unit_to_value(p, i / (steps - 1)) for i in range(steps)]


def lhs_points(params, names, n, rng, balanced_values=False):
    strata = {}
    for name in names:
        perm = rng.shuffle(list(range(n)))
        strata[name] = perm
    pts = []
    for i in range(n):
        pt = {}
        for name in names:
            p = params[name]
            if "values" in p and balanced_values:
                pt[name] = p["values"][strata[name][i] % len(p["values"])]
            else:
                pt[name] = unit_to_value(p, (strata[name][i] + rng.random()) / n)
        pts.append(pt)
    return pts, strata


def design(space):
    require_valid(space, "experiment-space.schema.json")
    params = params_of(space)
    names = list(params)
    kind = space.get("design", "grid")
    seed = integer(space.get("seed", 0), "seed", 0)
    limit = integer(space.get("limit", 1000), "limit", 1)
    findings, points, extra, notes = [], [], None, {}
    if kind == "grid":
        lists = [factor_levels(params[n]) if "values" in params[n] else
                 [params[n]["min"] + (params[n]["max"] - params[n]["min"]) * i / (int(params[n].get("steps", 3)) - 1)
                  for i in range(int(params[n].get("steps", 3)))] for n in names]
        total = math.prod(len(v) for v in lists)
        combos = itertools.product(*lists)
        if total > limit:
            if not space.get("allow_truncate"):
                raise ValueError(f"the full grid has {total} points, above the limit {limit}. Cutting its first rows would leave "
                                 "the leading factors unexplored: raise `limit`, use lhs or morris, or set allow_truncate")
            keep = sorted({int(i * (total - 1) / (limit - 1)) for i in range(limit)}) if limit > 1 else [0]
            wanted, pool = set(keep), []
            for k, combo in enumerate(combos):
                if k in wanted:
                    pool.append(dict(zip(names, combo)))
            points = pool
            findings.append(finding("WARN", "grid-subset", f"the full grid ({total} points) was cut to {len(points)} evenly spaced "
                                    "points; interactions between factors may be unobserved", total=total, kept=len(points)))
        else:
            points = [dict(zip(names, c)) for c in combos]
    elif kind in ("random", "lhs", "stratified"):
        n = integer(space.get("samples", 20), "samples", 2, 100000)
        rng = stream(seed, kind)
        if kind == "random":
            points = [{name: unit_to_value(params[name], rng.random()) for name in names} for _ in range(n)]
        else:
            points, _ = lhs_points(params, names, n, rng, balanced_values=(kind == "stratified"))
    elif kind == "oat":
        base = {n: default_of(params[n]) for n in names}
        points, extra = [dict(base)], [{"varied": None}]
        for n in names:
            if is_fixed(params[n]):
                continue
            for u in (0.0, 1.0):
                pt = dict(base)
                pt[n] = unit_to_value(params[n], u)
                points.append(pt)
                extra.append({"varied": n})
    elif kind in ("factorial", "fractional"):
        chosen = space.get("factors", [n for n in names if not is_fixed(params[n])])
        base = {n: default_of(params[n]) for n in names}
        if kind == "factorial":
            levels = [factor_levels(params[n]) for n in chosen]
            for combo in itertools.product(*levels):
                pt = dict(base)
                pt.update(dict(zip(chosen, combo)))
                points.append(pt)
        else:
            if len(chosen) < 3:
                raise ValueError("a fractional design needs at least three factors")
            for n in chosen:
                if len(factor_levels(params[n])) != 2:
                    raise ValueError(f"{n}: a fractional design uses exactly two levels per factor")
            gen = space.get("generator")
            if gen:
                target, rhs = gen.split("=")
                made = rhs.split("*")
                if target not in chosen or any(m not in chosen for m in made) or target in made:
                    raise ValueError(f"generator {gen!r} must name factors from {chosen}")
            else:
                target, made = chosen[-1], chosen[:-1]
            free = [n for n in chosen if n != target]
            extra = []
            for codes in itertools.product((-1, 1), repeat=len(free)):
                code = dict(zip(free, codes))
                code[target] = math.prod(code[m] for m in made)
                pt = dict(base)
                for n in chosen:
                    lo, hi = factor_levels(params[n])
                    pt[n] = hi if code[n] > 0 else lo
                points.append(pt)
                extra.append({"coded": code})
            word = sorted(set(made) | {target})
            resolution = len(word)
            notes["defining_relation"] = "I = " + "".join(word)
            notes["resolution"] = resolution
            notes["aliases"] = {x: "".join(sorted(set(word) - {x})) for x in word}
            if resolution <= 3:
                findings.append(finding("WARN", "main-effects-aliased", f"resolution {resolution}: each main effect in the defining "
                                        "relation is aliased with a two-factor interaction. Read main effects as 'this or its alias'"))
            findings.append(finding("PASS", "aliasing", f"{notes['defining_relation']}; a main effect shares its estimate with "
                                    f"{notes['aliases']}"))
    elif kind == "morris":
        r = integer(space.get("trajectories", 6), "trajectories", 1, 1000)
        p_levels = integer(space.get("levels", 4), "levels", 2, 64)
        delta = p_levels / (2 * (p_levels - 1))
        rng = stream(seed, "morris")
        extra = []
        for t in range(r):
            start = [rng.below(p_levels // 2) / (p_levels - 1) for _ in names]
            order = rng.shuffle([i for i, n in enumerate(names) if not is_fixed(params[n])])
            x = list(start)
            points.append({n: unit_to_value(params[n], x[i]) for i, n in enumerate(names)})
            extra.append({"trajectory": t, "step_of": None, "unit": dict(zip(names, x))})
            for idx in order:
                x[idx] = x[idx] + delta if x[idx] + delta <= 1 + 1e-12 else x[idx] - delta
                points.append({n: unit_to_value(params[n], x[i]) for i, n in enumerate(names)})
                extra.append({"trajectory": t, "step_of": names[idx], "unit": dict(zip(names, x))})
    elif kind == "stress":
        base = {n: default_of(params[n]) for n in names}
        points, extra = [dict(base)], [{"stressed": None, "factor": 1.0}]
        for n in names:
            for f in params[n].get("stress_factors", []):
                pt = dict(base)
                pt[n] = base[n] * finite(f, f"{n}.stress_factors")
                points.append(pt)
                extra.append({"stressed": n, "factor": f})
        for group in space.get("interacting", []):
            ext = [(min(params[n].get("stress_factors", [1])), max(params[n].get("stress_factors", [1]))) for n in group]
            for combo in itertools.product(*ext):
                pt = dict(base)
                for n, f in zip(group, combo):
                    pt[n] = base[n] * f
                points.append(pt)
                extra.append({"stressed": "+".join(group), "factor": list(combo)})
    reps = integer(space.get("replicates", 1), "replicates", 1, 50)
    if reps > 1:
        expanded, extra2 = [], []
        for i, pt in enumerate(points):
            for k in range(reps):
                q = dict(pt)
                q["seed"] = k + 1
                expanded.append(q)
                e = dict(extra[i]) if extra else {}
                e["replicate"] = k + 1
                extra2.append(e)
        points, extra = expanded, extra2
    rows = []
    for i, pt in enumerate(points):
        row = {"id": point_id(pt), "params": pt}
        if extra:
            row.update(extra[i])
        rows.append(row)
    if len({r["id"] for r in rows}) != len(rows):
        findings.append(finding("WARN", "duplicate-points", "two design points are identical; they share an id"))
    return {"tool": TOOL, "operation": "design", "design": kind, "seed": seed, "unit": space.get("unit", "render"),
            "parameters": params, "replicates": reps, "count": len(rows), "points": rows, **notes, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- run
def run_command(command, params, timeout):
    try:
        argv = command if sys.platform == "win32" else __import__("shlex").split(command)
        done = subprocess.run(argv, input=json.dumps(params), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"feasible": False, "error": f"timeout after {timeout}s"}
    except OSError as exc:
        return {"feasible": False, "error": str(exc)}
    if done.returncode != 0:
        return {"feasible": False, "error": f"exit {done.returncode}: {done.stderr.strip()[:300]}"}
    try:
        metrics = json.loads(done.stdout)
    except json.JSONDecodeError:
        return {"feasible": False, "error": "the command did not print JSON"}
    if not isinstance(metrics, dict):
        return {"feasible": False, "error": "the command must print a JSON object"}
    metrics.setdefault("feasible", True)
    return metrics


def metrics_for_frames(frames, fps):
    from _exp_measure import summary_metrics
    return summary_metrics(frames, fps)


def scene_metrics(scene, params, fps):
    from _exp_ops import render_scene
    p = dict(params)
    frames_n = int(p.pop("frames", 24))
    size = p.pop("size", None)
    p.pop("seed", None)
    fps = float(p.pop("fps", fps))
    for k in ("stroke", "dot_fill", "fill", "bg"):
        if isinstance(p.get(k), list):
            p[k] = tuple(p[k])
    frames = render_scene(scene, frames_n, tuple(size) if size else None, **p)
    return metrics_for_frames(frames, fps)


def run(design_doc, scene=None, frames_root=None, command=None, timeout=60.0, cache=None, fps=24.0):
    if sum(bool(x) for x in (scene, frames_root, command)) != 1:
        raise ValueError("give exactly one of --scene, --frames-root or --command")
    done = {}
    if cache and Path(cache).exists():
        for r in load_json(cache).get("runs", []):
            done[r["id"]] = r
    runs, reused = [], 0
    for pt in design_doc["points"]:
        if pt["id"] in done:
            runs.append(done[pt["id"]])
            reused += 1
            continue
        try:
            if scene:
                metrics = scene_metrics(scene, pt["params"], fps)
            elif frames_root:
                from _exp_io import load_sequence
                folder = Path(frames_root) / pt["id"]
                if not folder.exists():
                    metrics = {"feasible": False, "error": f"no render folder {folder}"}
                else:
                    seq = load_sequence(folder, fps)
                    metrics = metrics_for_frames(seq.frames, seq.fps)
            else:
                metrics = run_command(command, pt["params"], timeout)
        except (ValueError, ZeroDivisionError, OSError) as exc:
            metrics = {"feasible": False, "error": str(exc)}
        feasible = bool(metrics.pop("feasible", True))
        error = metrics.pop("error", None)
        row = dict(pt, metrics=metrics, feasible=feasible)
        if error:
            row["error"] = error
        runs.append(row)
    failed = [r["id"] for r in runs if not r["feasible"]]
    findings = []
    if failed:
        findings.append(finding("WARN", "infeasible-points", "some points failed or were infeasible; they are kept out of the "
                                "effects, and their region is a result in itself", count=len(failed)))
    return {"tool": TOOL, "operation": "run", "design": design_doc.get("design"), "unit": design_doc.get("unit", "render"),
            "parameters": design_doc.get("parameters"), "evaluated": len(runs) - reused, "reused_from_cache": reused,
            "source": "scene:" + scene if scene else ("frames:" + str(frames_root) if frames_root else "command"),
            "runs": runs, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- analyse
def mean(xs):
    return sum(xs) / len(xs)


def sd(xs):
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def analyse(spec):
    runs = [r for r in spec["runs"] if r.get("feasible", True)]
    response = spec["response"]
    findings = []
    if len(runs) < 4:
        raise ValueError("at least four feasible runs are needed")
    for r in runs:
        if response not in r.get("metrics", {}):
            raise ValueError(f"run {r['id']} has no metric {response!r}")
    rep_param, block = spec.get("replicate_param", "seed"), spec.get("block")
    all_names = list(runs[0]["params"])
    varying = [n for n in all_names if len({json.dumps(r["params"][n]) for r in runs}) > 1 and n not in (rep_param, block)]
    y = {r["id"]: float(r["metrics"][response]) for r in runs}
    # nuisance by block: remove each block's mean so a difference between blocks is not read as an effect
    block_share = None
    if block:
        groups = {}
        for r in runs:
            groups.setdefault(json.dumps(r["params"].get(block)), []).append(r)
        if len(groups) > 1:
            allv = [y[r["id"]] for r in runs]
            tot = sum((v - mean(allv)) ** 2 for v in allv)
            bsum = sum(len(g) * (mean([y[r["id"]] for r in g]) - mean(allv)) ** 2 for g in groups.values())
            block_share = bsum / tot if tot > 0 else 0.0
            for g in groups.values():
                m = mean([y[r["id"]] for r in g])
                for r in g:
                    y[r["id"]] -= m
        else:
            findings.append(finding("WARN", "single-block", f"{block!r} takes one value; there is no block to remove"))
    # replicate noise
    cells = {}
    for r in runs:
        key = json.dumps({n: r["params"][n] for n in varying} | ({block: r["params"].get(block)} if block else {}), sort_keys=True)
        cells.setdefault(key, []).append(y[r["id"]])
    reps = [v for v in cells.values() if len(v) > 1]
    df = sum(len(v) - 1 for v in reps)
    pooled = math.sqrt(sum((len(v) - 1) * sd(v) ** 2 for v in reps) / df) if df else None
    if pooled is None and spec.get("noise_floor") is not None:
        pooled, df = float(spec["noise_floor"]), 10 ** 6
    noise = {"pooled_sd": pooled, "df": df if pooled is not None else 0,
             "source": "replicates" if reps else ("declared noise_floor" if pooled is not None else None)}
    if pooled is None:
        findings.append(finding("WARN", "no-noise-estimate", "no replicates and no noise floor: an effect cannot be called larger "
                                "than seed noise. Add `replicates` to the design, or render two seeds of one setting"))
    unit = spec.get("unit", "render")
    if unit == "frame":
        findings.append(finding("WARN", "pseudo-replication", "frames from one render are not independent observations; the "
                                "frame count does not add evidence. Count renders (seeds) or viewers instead"))
    if unit in ("render", "viewer") and cells and min(len(v) for v in cells.values()) < 2:
        findings.append(finding("WARN", "one-unit-per-cell", f"some cells hold a single {unit}; effects rest on one observation per "
                                "setting. Add a second independent render or viewer per setting"))
    levels = {n: sorted({json.dumps(r["params"][n]) for r in runs}, key=lambda s: json.loads(s)) for n in varying}
    effects, N = [], len(runs)
    two = all(len(levels[n]) == 2 for n in varying)
    ids = [r["id"] for r in runs]
    tc = t_crit(noise["df"]) if noise["df"] else None

    def stat(effect, se):
        if se is None or tc is None:
            return {"within_noise": None}
        return {"standard_error": se, "t_ratio": abs(effect) / se if se > 0 else None,
                "within_noise": abs(effect) < tc * se}
    if two:
        code = {n: {r["id"]: (1 if json.dumps(r["params"][n]) == levels[n][1] else -1) for r in runs} for n in varying}
        cols = {}
        for n in varying:
            cols[n] = [code[n][i] for i in ids]
        for a, b in itertools.combinations(varying, 2):
            cols[f"{a} x {b}"] = [x * z for x, z in zip(cols[a], cols[b])]
        yy = [y[i] for i in ids]
        se = None if pooled is None else 2.0 * pooled / math.sqrt(N)
        seen = {}
        for name, col in cols.items():
            hi = [v for v, c in zip(yy, col) if c > 0]
            lo = [v for v, c in zip(yy, col) if c < 0]
            if not hi or not lo:
                continue
            eff = mean(hi) - mean(lo)
            row = {"term": name, "effect": eff, "kind": "interaction" if " x " in name else "main", **stat(eff, se)}
            key = tuple(col)
            neg = tuple(-c for c in col)
            alias = seen.get(key) or seen.get(neg)
            if alias:
                row["aliased_with"] = alias
                findings.append(finding("WARN", "aliased-terms", f"{name} cannot be told from {alias} in this design"))
            else:
                seen[key] = name
            effects.append(row)
        orth = max([abs(sum(a * b for a, b in zip(cols[x], cols[z])) / N) for x, z in itertools.combinations(varying, 2)] or [0])
        if orth > 1e-9:
            findings.append(finding("WARN", "unbalanced-design", "the factor columns are not orthogonal, so main effects are "
                                    "partly confounded; the effects are estimates from an unbalanced design"))
    else:
        for n in varying:
            lm = {lv: mean([y[r["id"]] for r in runs if json.dumps(r["params"][n]) == lv]) for lv in levels[n]}
            effects.append({"term": n, "kind": "main", "level_means": {json.loads(k): v for k, v in lm.items()},
                            "effect": max(lm.values()) - min(lm.values()), "within_noise": None})
        for a, b in itertools.combinations(varying, 2):
            cm = {}
            for r in runs:
                cm.setdefault((json.dumps(r["params"][a]), json.dumps(r["params"][b])), []).append(y[r["id"]])
            cmm = {k: mean(v) for k, v in cm.items()}
            if len(cmm) == len(levels[a]) * len(levels[b]):
                grand = mean(list(cmm.values()))
                ra = {x: mean([v for (p, q), v in cmm.items() if p == x]) for x in levels[a]}
                rb = {z: mean([v for (p, q), v in cmm.items() if q == z]) for z in levels[b]}
                resid = [cmm[(p, q)] - ra[p] - rb[q] + grand for (p, q) in cmm]
                effects.append({"term": f"{a} x {b}", "kind": "interaction", "effect": math.sqrt(mean([v * v for v in resid])),
                                "note": "RMS of the cell means left after the additive fit", "within_noise": None})
    effects.sort(key=lambda e: -abs(e["effect"]))
    result = {"tool": TOOL, "operation": "analyse", "response": response, "runs_used": N, "factors": varying,
              "levels": {n: [json.loads(x) for x in levels[n]] for n in varying}, "noise": noise, "effects": effects,
              "block": block, "block_share_of_variance": block_share, "unit": unit, "findings": findings}
    big_inter = [e for e in effects if e["kind"] == "interaction" and e["within_noise"] is False]
    if big_inter:
        findings.append(finding("PASS", "interaction-present", "an interaction beats the noise: "
                                + ", ".join(e["term"] for e in big_inter) + ". Do not read those factors' main effects alone"))
    cons = spec.get("constraints") or {}
    if cons and spec.get("design") == "oat":
        result["brackets"] = bracket(runs, cons, spec.get("parameters") or {})
    result["status"] = overall(findings)
    return result


def passes(r, cons):
    for m, lim in cons.items():
        v = r["metrics"].get(m)
        if v is None or ("max" in lim and v > lim["max"]) or ("min" in lim and v < lim["min"]):
            return False
    return True


def bracket(runs, cons, params):
    """For an oat design: the contiguous passing range around the default and the first failing value each side."""
    base = next((r for r in runs if r.get("varied") is None), runs[0])
    out = {}
    for n in {r.get("varied") for r in runs if r.get("varied")}:
        pts = sorted([(r["params"][n], passes(r, cons)) for r in runs if r.get("varied") == n] + [(base["params"][n], passes(base, cons))])
        d = base["params"][n]
        lo_edge = next(((v, "fails") for v, ok in reversed([p for p in pts if p[0] < d]) if not ok), None)
        hi_edge = next(((v, "fails") for v, ok in [p for p in pts if p[0] > d] if not ok), None)
        out[n] = {"default": d, "default_passes": passes(base, cons),
                  "first_failing_below": None if lo_edge is None else lo_edge[0],
                  "first_failing_above": None if hi_edge is None else hi_edge[0],
                  "tested": [{"value": v, "passes": ok} for v, ok in pts]}
    return out


# ---------------------------------------------------------------- self-test
def self_test():
    ap = build_parser()
    checks = []
    space = {"parameters": {"a": [0, 1], "b": [0, 1], "c": [0, 1]}, "design": "factorial", "replicates": 3, "seed": 4}
    d = design(space)
    assert d["count"] == 24 and len({r["id"] for r in d["points"]}) == 24
    # a model with known effects: y = 3a - 2c + 4ac + seed noise. Main effect a = 3 + 4*0.5 = 5, c = -2 + 4*0.5 = 0, and the
    # ac interaction (half the difference between the effect of a at high and at low c) = 4/2 = 2
    def model(p):
        noise = stream(p["seed"], "noise", p["a"], p["b"], p["c"]).normal(0, 0.3)
        return 3 * p["a"] - 2 * p["c"] + 4 * p["a"] * p["c"] + noise
    runs = [dict(pt, metrics={"y": model(pt["params"])}, feasible=True) for pt in d["points"]]
    rep = analyse({"runs": runs, "response": "y"})
    eff = {e["term"]: e for e in rep["effects"]}
    assert abs(eff["a"]["effect"] - 5) < 0.4 and abs(eff["c"]["effect"]) < 0.4 and abs(eff["a x c"]["effect"] - 2) < 0.4 and abs(eff["b"]["effect"]) < 0.4, eff
    assert eff["a"]["within_noise"] is False and eff["b"]["within_noise"] is True and eff["a x c"]["within_noise"] is False
    assert any(f["code"] == "interaction-present" for f in rep["findings"])
    checks.append("a 2x2x2 factorial with 3 replicates recovers main effects 5, 0, 0 and the a x c interaction 2, and calls b and c within noise")
    # without replicates: no noise statement
    d1 = design({"parameters": {"a": [0, 1], "b": [0, 1], "c": [0, 1]}, "design": "factorial"})
    runs1 = [dict(pt, metrics={"y": 3 * pt["params"]["a"]}, feasible=True) for pt in d1["points"]]
    rep1 = analyse({"runs": runs1, "response": "y"})
    assert any(f["code"] == "no-noise-estimate" for f in rep1["findings"]) and rep1["effects"][0]["within_noise"] is None
    assert any(f["code"] == "one-unit-per-cell" for f in rep1["findings"])
    checks.append("without replicates the report refuses a noise statement and says each cell holds one render")
    rep2 = analyse({"runs": runs1, "response": "y", "unit": "frame", "noise_floor": 0.2})
    assert any(f["code"] == "pseudo-replication" for f in rep2["findings"]) and rep2["effects"][0]["within_noise"] is False
    checks.append("frames declared as the unit are flagged as pseudo-replication; a declared noise floor gives a standard error")
    # fractional 2^(4-1): D = A*B*C, resolution 4, balanced, main effects recovered
    sp = {"parameters": {k: [0, 1] for k in "ABCD"}, "design": "fractional", "generator": "D=A*B*C"}
    fd = design(sp)
    assert fd["count"] == 8 and fd["resolution"] == 4 and fd["aliases"]["A"] == "BCD"
    fr = [dict(pt, metrics={"y": 2 * pt["params"]["A"] + 1 * pt["params"]["D"]}, feasible=True) for pt in fd["points"]]
    fa = analyse({"runs": fr, "response": "y"})
    fe = {e["term"]: e["effect"] for e in fa["effects"]}
    assert abs(fe["A"] - 2) < 1e-9 and abs(fe["D"] - 1) < 1e-9 and abs(fe["B"]) < 1e-9
    assert any(f["code"] == "aliased-terms" for f in fa["findings"]), "2fi aliases not reported"
    checks.append("a 2^(4-1) fractional design is balanced, reports I=ABCD and resolution 4, recovers main effects and flags aliased interactions")
    # a grid above the limit is refused, or subsetted evenly with a warning
    big = {"parameters": {"x": {"min": 0, "max": 1, "steps": 10}, "y": {"min": 0, "max": 1, "steps": 10}}, "design": "grid", "limit": 20}
    try:
        design(big)
    except ValueError:
        pass
    else:
        raise AssertionError("an oversized grid was cut silently")
    sub = design(dict(big, allow_truncate=True))
    ys = sorted({p["params"]["x"] for p in sub["points"]})
    assert sub["count"] == 20 and len(ys) > 5 and sub["status"] == "WARN", (sub["count"], ys)
    checks.append("a grid above the limit is refused; with allow_truncate an evenly spread subset is kept, with a WARN")
    # lhs uses every stratum once per factor and does not pair factors on a diagonal
    n = 20
    ld = design({"parameters": {"p": {"min": 0, "max": 1}, "q": {"min": 0, "max": 1}}, "design": "lhs", "samples": n, "seed": 2})
    for name in ("p", "q"):
        assert sorted(int(pt["params"][name] * n) for pt in ld["points"]) == list(range(n)), name
    xs, zs = [pt["params"]["p"] for pt in ld["points"]], [pt["params"]["q"] for pt in ld["points"]]
    mx, mz = mean(xs), mean(zs)
    corr = sum((x - mx) * (z - mz) for x, z in zip(xs, zs)) / math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((z - mz) ** 2 for z in zs))
    assert abs(corr) < 0.7, corr
    sd_ = design({"parameters": {"p": {"min": 0, "max": 1}, "m": ["soft", "sharp"]}, "design": "stratified", "samples": 10, "seed": 1})
    assert sum(1 for pt in sd_["points"] if pt["params"]["m"] == "soft") == 5
    checks.append(f"lhs fills every stratum once and the factors are not paired on a diagonal (correlation {corr:.2f}); stratified balances listed values")
    # blocks: a nuisance shift between blocks is removed from the effect
    bd = design({"parameters": {"a": [0, 1], "scene": ["s1", "s2"]}, "design": "factorial", "replicates": 2})
    br = [dict(pt, metrics={"y": 2 * pt["params"]["a"] + (10 if pt["params"]["scene"] == "s2" else 0) + 0.1 * pt["params"]["seed"]}, feasible=True) for pt in bd["points"]]
    ba = analyse({"runs": br, "response": "y", "block": "scene"})
    assert abs(ba["effects"][0]["effect"] - 2) < 0.1 and ba["block_share_of_variance"] > 0.8, ba["effects"]
    checks.append("a block shift of 10 is removed from the effect (2.0) and reported as most of the variance")
    # oat bracket
    od = design({"parameters": {"x": {"min": 0, "max": 10, "default": 5}, "y": {"min": 0, "max": 10, "default": 5}}, "design": "oat"})
    orr = [dict(pt, metrics={"m": pt["params"]["x"] + 0 * pt["params"]["y"]}, feasible=True) for pt in od["points"]]
    # bracket() is tested directly: an oat design varies one factor at a time, so it has no balanced effects to analyse
    bk = bracket(orr, {"m": {"max": 7}}, {})
    assert bk["x"]["first_failing_above"] == 10 and bk["x"]["first_failing_below"] is None and bk["y"]["first_failing_above"] is None
    checks.append("bracket finds the first failing value above the default and none below")
    # morris point count and a rendered run
    md = design({"parameters": {"x": [0, 1, 2, 3], "y": [0, 1, 2, 3]}, "design": "morris", "trajectories": 3, "levels": 4, "seed": 1})
    assert md["count"] == 3 * 3
    gone = missing("numpy", "PIL")
    if not gone:
        sd2 = {"parameters": {"ax": {"min": 60.0, "max": 220.0, "steps": 2}, "fx": [1.0, 2.0], "frames": [12], "size": [[96, 54]]},
               "design": "factorial", "replicates": 1}
        rd = design(sd2)
        rr = run(rd, scene="sketch")
        assert not any(not r["feasible"] for r in rr["runs"]), rr["findings"]
        ra = analyse({"runs": rr["runs"], "response": "path_length_diag", "unit": "render"})
        top = ra["effects"][0]
        assert top["term"] in ("ax", "fx") and top["effect"] > 0, top
        checks.append(f"a factorial of real rendered sketches measures path length from the frames (largest effect: {top['term']})")
        # cached resume
        with tempfile.TemporaryDirectory(prefix="exp_design_") as td:
            cache = Path(td) / "runs.json"
            cache.write_text(json.dumps(rr), encoding="utf-8")
            again = run(rd, scene="sketch", cache=str(cache))
            assert again["reused_from_cache"] == len(rd["points"])
        checks.append("a cached run resumes without re-rendering")
    cmd = run({"points": [{"id": "p", "params": {"x": 1}}], "design": "grid"}, command=f'"{sys.executable}" -c "import sys;sys.exit(3)"')
    assert cmd["runs"][0]["feasible"] is False
    checks.append("a crashing command is an infeasible point, not a score")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("design")
    p.add_argument("--input", required=True)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("run")
    p.add_argument("--design", required=True)
    p.add_argument("--scene", choices=["sketch", "phase", "poke", "transform-study"])
    p.add_argument("--frames-root")
    p.add_argument("--command", dest="model_command")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--timeout", type=float, default=60.0)
    p.add_argument("--cache")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("analyse")
    p.add_argument("--input", required=True, help="runs JSON from the run subcommand")
    p.add_argument("--response", required=True)
    p.add_argument("--block")
    p.add_argument("--noise-floor", type=float)
    p.add_argument("--unit", choices=["render", "frame", "viewer"])
    p.add_argument("--constraint", action="append", help="metric:max=VALUE or metric:min=VALUE, for oat brackets")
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
        ap.error("choose design, run or analyse, or --self-test")
    try:
        if a.cmd == "design":
            report = design(load_json(a.input))
        elif a.cmd == "run":
            if a.scene or a.frames_root:
                gone = missing("numpy", "PIL")
                if gone:
                    emit_json(not_run(TOOL, gone, "run"))
                    return 0
            report = run(load_json(a.design), a.scene, a.frames_root, a.model_command, a.timeout, a.cache, a.fps)
        else:
            doc = load_json(a.input)
            spec = {"runs": doc["runs"], "response": a.response, "block": a.block, "noise_floor": a.noise_floor,
                    "unit": a.unit or doc.get("unit", "render"), "design": doc.get("design"), "parameters": doc.get("parameters")}
            cons = {}
            for c in a.constraint or []:
                m, rest = c.split(":", 1)
                k, v = rest.split("=")
                cons.setdefault(m, {})[k] = float(v)
            spec["constraints"] = cons
            report = analyse(spec)
    except (ValueError, FileExistsError, OSError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, a.output, a.force, sources=[p for p in (getattr(a, "input", None), getattr(a, "design", None), getattr(a, "cache", None)) if p])
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
