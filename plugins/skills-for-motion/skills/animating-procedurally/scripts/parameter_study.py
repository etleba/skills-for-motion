#!/usr/bin/env python3
"""Design a parameter study, run the procedural model on every point, and analyse what the results show:
effects, interactions, sensitivity, trade-offs, robust regions and where the system stops working.

Subcommands:
  design   from a parameter space (assets/parameter-space.schema.json) build one of:
             grid       every combination; values lists or min/max/steps. Ids are the first 12 hex digits of
                        SHA-256 over the canonical parameter JSON, as the earlier sweep tool made them.
             random     n uniform draws (log scale where declared) from a seeded generator
             lhs        Latin hypercube: each range cut into n strata, one sample per stratum per parameter
             oat        one at a time around the defaults: each parameter at its min and max
             factorial  two-level full factorial over the named parameters (main effects and interactions)
             morris     r elementary-effect trajectories on a p-level grid (screening many parameters)
             stress     each parameter's normal value times stress factors (below and above normal, including
                        time compression and extension), then the extreme corners of declared interacting sets
  run      evaluate every design point with the real model: a built-in model (spring, oscillator-loop) or any
           command that reads parameters as JSON on stdin and prints metrics as JSON on stdout. Crashes,
           timeouts, bad JSON and {"feasible": false} replies count as infeasible, not as scores. --cache reuses
           finished points (resume after interruption).
  analyse  given runs (from run, or the earlier {"runs", "objectives"} format) apply hard constraints first,
           then the Pareto frontier on the declared objectives; main effects and two-factor interactions
           (factorial/grid), elementary effects mu* and sigma (morris/oat), standardised regression and rank
           correlation (random/lhs), the first lost function and usable range per stressed parameter, a
           robustness score for feasible points, and how a weighted ranking's winner changes when each weight
           moves by the stated share. Optional keys of the analysis input:
             "replicate_over": ["seed"]   group runs that differ only in these parameters and report failure
                                          rate, min/median/max and the worst case per setting ("tolerances":
                                          {"metric": widest acceptable range} warns on seed spread)
             "fit": {"loss": "metric", "near_optimal": 0.02}   list the parameter ranges of every point within
                                          that loss of the best, and warn where a parameter is not identified
             "robust_radius", "weights", "weight_change", "constraints", "objectives", "parameters"

Usage:
  parameter_study.py design --input space.json --output design.json [--force]
  parameter_study.py run --design design.json --output runs.json [--model spring | --command "python m.py"]
      [--timeout 30] [--cache runs.json] [--force]
  parameter_study.py analyse --input analysis.json [--output a.json]
  parameter_study.py --self-test
Pure Python, plus numpy for regression when present.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import shlex
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import emit_json, finding, finite, integer, load_json, overall, stream  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "parameter_study"


# ---------------------------------------------------------------- design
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
    """A parameter with one value (or min equal to max) is a constant of the study, never stepped or varied."""
    return len(p["values"]) == 1 if "values" in p else p["min"] == p["max"]


def default_of(p):
    if "default" in p:
        return p["default"]
    if "values" in p:
        return p["values"][len(p["values"]) // 2]
    return unit_to_value(p, 0.5)


def rows(points, extra=None):
    out = []
    for i, pt in enumerate(points):
        row = {"id": point_id(pt), "params": pt}
        if extra:
            row.update(extra[i])
        out.append(row)
    return out


def design(space):
    require_valid(space, "parameter-space.schema.json")
    params = params_of(space)
    names = list(params)
    kind = space.get("design", "grid")
    seed = integer(space.get("seed", 0), "seed", 0)
    limit = integer(space.get("limit", 1000), "limit", 1)
    findings, points, extra = [], [], None
    if kind == "grid":
        lists = []
        for n in names:
            p = params[n]
            if "values" in p:
                lists.append(p["values"])
            else:
                steps = integer(p.get("steps", 3), f"{n}.steps", 2)
                lists.append([p["min"] + (p["max"] - p["min"]) * i / (steps - 1) for i in range(steps)])
        total = math.prod(len(v) for v in lists)
        if total > limit:
            findings.append(finding("WARN", "combination-limit", "the full grid exceeds the limit and was cut; a grid "
                                    "this size wants lhs or morris instead", total=total, limit=limit))
        for k, combo in enumerate(itertools.product(*lists)):
            if k >= limit:
                break
            points.append(dict(zip(names, combo)))
    elif kind in ("random", "lhs"):
        n = integer(space.get("samples", 20), "samples", 2, 100000)
        rng = stream(seed, kind)
        if kind == "random":
            for _ in range(n):
                points.append({name: unit_to_value(params[name], rng.random()) for name in names})
        else:
            strata = {}
            for name in names:
                perm = list(range(n))
                for i in range(n - 1, 0, -1):
                    j = rng.below(i + 1)
                    perm[i], perm[j] = perm[j], perm[i]
                strata[name] = perm
            for i in range(n):
                points.append({name: unit_to_value(params[name], (strata[name][i] + rng.random()) / n) for name in names})
    elif kind == "oat":
        base = {n: default_of(params[n]) for n in names}
        points.append(dict(base))
        extra = [{"varied": None}]
        for n in names:
            if is_fixed(params[n]):
                continue
            for u in (0.0, 1.0):
                pt = dict(base)
                pt[n] = unit_to_value(params[n], u)
                points.append(pt)
                extra.append({"varied": n})
    elif kind == "factorial":
        chosen = space.get("factors", [n for n in names if not is_fixed(params[n])])
        base = {n: default_of(params[n]) for n in names}
        for levels in itertools.product((0.0, 1.0), repeat=len(chosen)):
            pt = dict(base)
            for n, u in zip(chosen, levels):
                pt[n] = unit_to_value(params[n], u)
            points.append(pt)
    elif kind == "morris":
        r = integer(space.get("trajectories", 6), "trajectories", 1, 1000)
        p_levels = integer(space.get("levels", 4), "levels", 2, 64)
        delta = p_levels / (2 * (p_levels - 1))
        rng = stream(seed, "morris")
        extra = []
        for t in range(r):
            start = [rng.below(p_levels // 2) / (p_levels - 1) for _ in names]
            order = [i for i, n in enumerate(names) if not is_fixed(params[n])]
            for i in range(len(order) - 1, 0, -1):
                j = rng.below(i + 1)
                order[i], order[j] = order[j], order[i]
            x = list(start)
            points.append({n: unit_to_value(params[n], x[i]) for i, n in enumerate(names)})
            extra.append({"trajectory": t, "step_of": None, "unit": dict(zip(names, x))})
            for idx in order:
                x[idx] = x[idx] + delta if x[idx] + delta <= 1 + 1e-12 else x[idx] - delta
                points.append({n: unit_to_value(params[n], x[i]) for i, n in enumerate(names)})
                extra.append({"trajectory": t, "step_of": names[idx], "unit": dict(zip(names, x))})
    elif kind == "stress":
        base = {n: default_of(params[n]) for n in names}
        points.append(dict(base))
        extra = [{"stressed": None, "factor": 1.0}]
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
    else:
        raise ValueError("design must be grid, random, lhs, oat, factorial, morris or stress")
    return {"tool": TOOL, "operation": "design", "design": kind, "seed": seed, "parameters": params,
            "count": len(points), "points": rows(points, extra), "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- run
def model_spring(params):
    from spring_sampler import analyse
    spec = {k: v for k, v in params.items() if k in ("mass", "stiffness", "damping", "frequency_hz",
                                                         "damping_ratio", "initial", "target", "velocity", "duration",
                                                         "fps", "settle_tolerance")}
    r = analyse(spec)
    return {"overshoot": r["overshoot"], "settling_time": r["settling_time"], "damping_ratio": r["damping_ratio"],
            "feasible": r["settling_time"] is not None}


def model_oscillator_loop(params):
    from loop_phase import analyse
    comps = [{"frequency_hz": repr(float(v))} for k, v in sorted(params.items()) if k.startswith("frequency")]
    r = analyse({"mode": "components", "components": comps, "loop_duration": repr(float(params.get("loop_duration", 2))),
                 "fps": params.get("fps", 30)})
    misses = sum(0 if c["closes"] else 1 for c in r.get("closure", []))
    return {"parts_not_closing": misses, "common_period_s": r["common_period_s"], "feasible": misses == 0}


MODELS = {"spring": model_spring, "oscillator-loop": model_oscillator_loop}


def run_command(command, params, timeout):
    try:
        # Windows hands the command line to CreateProcess as written; POSIX needs it split into arguments.
        argv = command if sys.platform == "win32" else shlex.split(command)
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


def run(design_doc, model=None, command=None, timeout=30.0, cache=None):
    if bool(model) == bool(command):
        raise ValueError("give exactly one of --model or --command")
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
        if model:
            if model not in MODELS:
                raise ValueError("built-in models are " + ", ".join(MODELS))
            try:
                metrics = MODELS[model](pt["params"])
            except (ValueError, ZeroDivisionError) as exc:
                metrics = {"feasible": False, "error": str(exc)}
        else:
            metrics = run_command(command, pt["params"], timeout)
        feasible = bool(metrics.pop("feasible", True))
        error = metrics.pop("error", None)
        row = dict(pt, metrics=metrics, feasible=feasible)
        if error:
            row["error"] = error
        runs.append(row)
    failed = [r["id"] for r in runs if not r["feasible"]]
    findings = []
    if failed:
        findings.append(finding("WARN", "infeasible-points", "some points failed or were infeasible; they are kept "
                                "out of averages and fronts, and their region is a result in itself",
                                count=len(failed)))
    return {"tool": TOOL, "operation": "run", "design": design_doc.get("design"), "model": model or command,
            "parameters": design_doc.get("parameters"),
            "evaluated": len(runs) - reused, "reused_from_cache": reused, "runs": runs, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- analyse
def dominates(a, b, objectives):
    better_or_equal, strictly = True, False
    for k, direction in objectives.items():
        av, bv = float(a["metrics"][k]), float(b["metrics"][k])
        if direction == "max":
            av, bv = -av, -bv
        if av > bv:
            better_or_equal = False
        if av < bv:
            strictly = True
    return better_or_equal and strictly


def unit_params(runs, space_params):
    names = sorted(set.intersection(*(set(r["params"]) for r in runs)))
    numeric = [n for n in names if all(isinstance(r["params"][n], (int, float)) and not isinstance(r["params"][n], bool)
                                       for r in runs)]
    out = []
    for r in runs:
        row = {}
        for n in numeric:
            p = (space_params or {}).get(n)
            if p and "min" in p and p["max"] > p["min"]:
                row[n] = (r["params"][n] - p["min"]) / (p["max"] - p["min"])
            else:
                vals = [q["params"][n] for q in runs]
                lo, hi = min(vals), max(vals)
                row[n] = (r["params"][n] - lo) / (hi - lo) if hi > lo else 0.0
        out.append(row)
    return numeric, out


def spearman(xs, ys):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0


def analyse(spec):
    runs = spec.get("runs")
    if not isinstance(runs, list) or len(runs) < 2:
        raise ValueError("at least two runs required")
    objectives = spec.get("objectives", {})
    for k, d in objectives.items():
        if d not in ("min", "max"):
            raise ValueError(f"objective {k} must be min or max")
    for r in runs:
        r.setdefault("feasible", True)
        for m in objectives:
            if r["feasible"] and m not in r.get("metrics", {}):
                raise ValueError(f"run {r['id']} missing metric {m}")
    constraints = spec.get("constraints", {})

    def passes(r):
        if not r["feasible"]:
            return False
        for m, lim in constraints.items():
            v = r["metrics"].get(m)
            if v is None:
                return False
            if "max" in lim and v > lim["max"]:
                return False
            if "min" in lim and v < lim["min"]:
                return False
        return True

    ok = [r for r in runs if passes(r)]
    findings = []
    report = {"tool": TOOL, "operation": "analyse", "runs": len(runs), "passing_constraints": len(ok),
              "failed_constraints": [r["id"] for r in runs if not passes(r)]}
    if objectives and ok:
        front = [r for r in ok if not any(dominates(o, r, objectives) for o in ok if o is not r)]
        report["pareto_ids"] = [r["id"] for r in front]
        report["pareto_runs"] = front
    design_kind = spec.get("design")
    metrics = sorted({m for r in ok for m, v in r.get("metrics", {}).items() if isinstance(v, (int, float))})
    names, units = unit_params(ok, spec.get("parameters")) if ok else ([], [])
    names = [n for n in names if n not in spec.get("replicate_over", [])]   # replicates are not a control
    sens = {}
    if design_kind in ("morris", "oat") and ok:
        pnames = list(spec["parameters"]) if spec.get("parameters") else names
        effects = {n: {m: [] for m in metrics} for n in pnames}
        if design_kind == "morris":
            for prev, cur in zip(runs, runs[1:]):          # runs keep the design's trajectory order
                n = cur.get("step_of")
                if not n or cur.get("trajectory") != prev.get("trajectory") or not (passes(prev) and passes(cur)):
                    continue
                du = cur["unit"][n] - prev["unit"][n]
                if du == 0:
                    continue
                for m in metrics:
                    effects[n][m].append((cur["metrics"][m] - prev["metrics"][m]) / du)
        else:
            base = next((r for r in ok if r.get("varied") is None), ok[0])
            ubase = units[ok.index(base)]
            for r, u in zip(ok, units):
                n = r.get("varied")
                if not n or n not in u or u[n] == ubase[n]:
                    continue
                for m in metrics:
                    effects[n][m].append((r["metrics"][m] - base["metrics"][m]) / (u[n] - ubase[n]))
        for n in pnames:
            sens[n] = {}
            for m in metrics:
                ee = effects[n][m]
                if ee:
                    mean_abs = sum(abs(e) for e in ee) / len(ee)
                    mean = sum(ee) / len(ee)
                    sd = math.sqrt(sum((e - mean) ** 2 for e in ee) / max(1, len(ee) - 1)) if len(ee) > 1 else 0.0
                    reading = ("no effect" if mean_abs < 1e-9 else
                               "interacting or non-linear" if sd > 0.5 * mean_abs and len(ee) > 1 else "mostly linear")
                    sens[n][m] = {"mu_star": mean_abs, "sigma": sd, "n": len(ee), "reading": reading}
            if not sens[n]:
                del sens[n]
        for m in metrics:
            top = max((sens[n][m]["mu_star"] for n in sens if m in sens[n]), default=0.0)
            for n in sens:
                if m in sens[n] and top > 0 and 1e-9 <= sens[n][m]["mu_star"] < 0.02 * top:
                    sens[n][m]["reading"] = "negligible beside the other controls"
        report["elementary_effects"] = sens
    elif design_kind in ("factorial", "grid") and ok and names:
        effects = {}
        for m in metrics:
            effects[m] = {}
            for n in names:
                hi = [r["metrics"][m] for r, u in zip(ok, units) if u[n] >= 0.5]
                lo = [r["metrics"][m] for r, u in zip(ok, units) if u[n] < 0.5]
                if hi and lo:
                    effects[m][n] = sum(hi) / len(hi) - sum(lo) / len(lo)
            for a, b in itertools.combinations(names, 2):
                cells = {}
                for r, u in zip(ok, units):
                    cells.setdefault((u[a] >= 0.5, u[b] >= 0.5), []).append(r["metrics"][m])
                if len(cells) == 4:
                    mean = {k: sum(v) / len(v) for k, v in cells.items()}
                    inter = ((mean[(True, True)] - mean[(False, True)]) - (mean[(True, False)] - mean[(False, False)])) / 2
                    effects[m][f"{a} x {b}"] = inter
        report["main_effects_and_interactions"] = effects
    elif design_kind in ("random", "lhs") and len(ok) > len(names) + 1 and names:
        reg = {}
        try:
            import numpy as np
            X = np.array([[u[n] for n in names] for u in units])
            Xs = (X - X.mean(0)) / np.where(X.std(0) > 0, X.std(0), 1)
            for m in metrics:
                y = np.array([float(r["metrics"][m]) for r in ok])
                ys = (y - y.mean()) / (y.std() or 1)
                coef, *_ = np.linalg.lstsq(np.c_[np.ones(len(ys)), Xs], ys, rcond=None)
                fit = np.c_[np.ones(len(ys)), Xs] @ coef
                r2 = 1 - float(((ys - fit) ** 2).sum()) / max(float((ys ** 2).sum()), 1e-12)
                reg[m] = {"standardised_coefficients": dict(zip(names, map(float, coef[1:]))), "r_squared": r2,
                          "rank_correlation": {n: spearman([u[n] for u in units], list(y)) for n in names}}
                if r2 < 0.5:
                    findings.append(finding("WARN", "nonlinear-response", f"{m}: a linear fit explains little; read "
                                            "the rank correlations and inspect the points, or use a morris design",
                                            r_squared=r2))
        except ImportError:
            reg = {m: {"rank_correlation": {n: spearman([u[n] for u in units], [r["metrics"][m] for r in ok])
                                            for n in names}} for m in metrics}
        report["regression"] = reg
    if design_kind == "stress":
        normal = [r for r in runs if r.get("stressed") is None]
        if normal and not passes(normal[0]):
            findings.append(finding("FAIL", "normal-point-fails", "the unstressed defaults already fail the constraints, "
                                    "so 'first lost' readings below mean nothing; fix the defaults or the constraints "
                                    "first", metrics=normal[0].get("metrics"), error=normal[0].get("error")))
        lost = {}
        for r in runs:
            n, f = r.get("stressed"), r.get("factor")
            if not n or isinstance(f, list):
                continue
            row = lost.setdefault(n, {"passing_factors": [], "failing_factors": []})
            row["passing_factors" if passes(r) else "failing_factors"].append(f)
        for n, row in lost.items():
            below = sorted([f for f in row["failing_factors"] if f < 1], reverse=True)
            above = sorted([f for f in row["failing_factors"] if f > 1])
            row["first_lost_below"] = below[0] if below else None
            row["first_lost_above"] = above[0] if above else None
            ok_below = [f for f in row["passing_factors"] if f < 1 and (not below or f > below[0])]
            ok_above = [f for f in row["passing_factors"] if f > 1 and (not above or f < above[0])]
            row["usable_range_factors"] = [min(ok_below, default=1.0), max(ok_above, default=1.0)]
            for r in runs:
                if r.get("stressed") == n and r.get("factor") in (row["first_lost_below"], row["first_lost_above"]):
                    broken = ["infeasible: " + str(r.get("error", "model reported infeasible"))] if not r["feasible"] else \
                        [m for m, lim in constraints.items()
                         if r["metrics"].get(m) is None or r["metrics"][m] > lim.get("max", math.inf)
                         or r["metrics"][m] < lim.get("min", -math.inf)]
                    row.setdefault("what_failed", {})[str(r["factor"])] = broken
        combos = [r for r in runs if isinstance(r.get("factor"), list)]
        report["stress"] = {"per_parameter": lost,
                            "combined_corners": [{"stressed": r["stressed"], "factor": r["factor"], "passes": passes(r)}
                                                 for r in combos]}
    radius = finite(spec.get("robust_radius", 0.15), "robust_radius", 0, 1)
    if ok and names:
        scores = {}
        all_units = unit_params(runs, spec.get("parameters"))[1]
        for r, u in zip(ok, units):
            near = [q for q, v in zip(runs, all_units)
                    if q is not r and all(abs(v.get(n, 0) - u[n]) <= radius for n in names)]
            if near:
                scores[r["id"]] = sum(1 for q in near if passes(q)) / len(near)
        report["robustness"] = {"radius": radius, "share_of_neighbours_passing": scores}
    replicate = spec.get("replicate_over")
    if replicate:
        groups = {}
        for r in runs:
            key = json.dumps({k: v for k, v in r["params"].items() if k not in replicate}, sort_keys=True)
            groups.setdefault(key, []).append(r)
        tolerances = spec.get("tolerances", {})
        ensemble = []
        for key, rs in groups.items():
            good = [r for r in rs if r["feasible"]]
            row = {"params": json.loads(key), "runs": len(rs),
                   "failure_rate": sum(1 for r in rs if not passes(r)) / len(rs), "metrics": {}}
            for m in sorted({m for r in good for m, v in r["metrics"].items() if isinstance(v, (int, float))}):
                vals = sorted(float(r["metrics"][m]) for r in good if m in r["metrics"])
                mid = len(vals) // 2
                row["metrics"][m] = {"min": vals[0], "median": vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2,
                                     "max": vals[-1], "range": vals[-1] - vals[0]}
                if m in tolerances and vals[-1] - vals[0] > tolerances[m]:
                    findings.append(finding("WARN", "seed-spread", f"{m} varies by more than {tolerances[m]} across "
                                            f"{'/'.join(replicate)} at one setting; the mean hides the spread",
                                            params=row["params"], range=vals[-1] - vals[0]))
            row["worst_case"] = {m: (row["metrics"][m]["max"] if d == "min" else row["metrics"][m]["min"])
                                 for m, d in objectives.items() if m in row["metrics"]}
            if 0 < row["failure_rate"] < 1:
                findings.append(finding("WARN", "seed-dependent-failure", "some replicates fail where others pass at "
                                        "the same setting; the setting is not robust, and the failing ids show how",
                                        params=row["params"], failure_rate=row["failure_rate"]))
            ensemble.append(row)
        report["ensemble"] = {"replicate_over": replicate, "groups": ensemble}
    fit = spec.get("fit")
    if fit and ok and names:
        loss = fit["loss"]
        for r in ok:
            if loss not in r["metrics"]:
                raise ValueError(f"run {r['id']} has no metric {loss} for the fit")
        if "near_optimal" not in fit:
            raise ValueError("fit needs near_optimal: the loss above the best that the data cannot tell apart "
                             "(measurement noise or the visual tolerance), in the loss's own units")
        tol = finite(fit["near_optimal"], "fit.near_optimal", 0)
        best_loss = min(float(r["metrics"][loss]) for r in ok)
        cut = best_loss + tol
        near = [(r, u) for r, u in zip(ok, units) if float(r["metrics"][loss]) <= cut]
        spans = {}
        for n in names:
            span = max(u[n] for _, u in near) - min(u[n] for _, u in near)
            spans[n] = {"range": [min(r["params"][n] for r, _ in near), max(r["params"][n] for r, _ in near)],
                        "share_of_declared_range": span}
            if len(near) > 1 and span > 0.5:
                findings.append(finding("WARN", "parameter-not-identified", f"{n} spans over half its range among "
                                        "near-optimal fits, so the data does not pin it down; fix it from a known "
                                        "value or add a measurement that separates it", parameter=n, span=span))
        report["fit"] = {"loss": loss, "best_loss": best_loss, "near_optimal_within": tol,
                         "near_optimal_points": len(near), "parameter_spans": spans,
                         "note": "a single near-optimal point means the design was too sparse near the optimum to say"}
    weights = spec.get("weights")
    if weights and ok:
        def score(r, w):
            return sum(wt * float(r["metrics"][m]) * (1 if objectives.get(m, "min") == "min" else -1)
                       for m, wt in w.items())
        best = min(ok, key=lambda r: score(r, weights))
        share = finite(spec.get("weight_change", 0.5), "weight_change", 0, 10)
        flips = {}
        for m in weights:
            for sign in (-1, 1):
                w2 = dict(weights)
                w2[m] = weights[m] * (1 + sign * share)
                winner = min(ok, key=lambda r: score(r, w2))
                if winner["id"] != best["id"]:
                    flips[f"{m} {'-' if sign < 0 else '+'}{share:.0%}"] = winner["id"]
        report["weighted_choice"] = {"winner": best["id"], "changes_when": flips,
                                     "note": "tested only over the stated weight changes"}
        if flips:
            findings.append(finding("WARN", "fragile-weighted-choice", "the weighted winner changes within the tested "
                                    "weight range; present the trade-off rather than one score", changes=flips))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    grid = design({"design": "grid", "parameters": {"duration": [0.4, 0.6], "scale": [0.9, 1.0, 1.1]}, "limit": 100})
    assert grid["count"] == 6 and grid["points"][0]["id"] == point_id({"duration": 0.4, "scale": 0.9})
    lhs = design({"design": "lhs", "samples": 10, "seed": 3,
                  "parameters": {"a": {"min": 0, "max": 1}, "b": {"min": 10, "max": 20}}})
    strata = sorted(int(p["params"]["a"] * 10) for p in lhs["points"])
    assert strata == list(range(10))
    # Declared out of alphabetical order, then round-tripped through sorted-key JSON as a design file is, and
    # analysed without the parameters block: the elementary effects must still be attributed by name.
    space = {"design": "morris", "trajectories": 8, "levels": 4, "seed": 2,
             "parameters": {"x3": {"min": 0, "max": 1}, "x1": {"min": 0, "max": 1}, "x2": {"min": 0, "max": 1}}}
    d = json.loads(json.dumps(design(space), sort_keys=True))
    runs = []
    for pt in d["points"]:
        x = pt["params"]
        runs.append(dict(pt, metrics={"y": 4 * x["x1"] + 0.5 * x["x2"] + 3 * x["x1"] * x["x3"]}, feasible=True))
    ee = analyse({"design": "morris", "runs": runs})["elementary_effects"]
    assert ee["x1"]["y"]["mu_star"] > ee["x3"]["y"]["mu_star"] > ee["x2"]["y"]["mu_star"]
    assert abs(ee["x2"]["y"]["mu_star"] - 0.5) < 1e-9 and ee["x2"]["y"]["sigma"] < 1e-9
    stress = design({"design": "stress", "parameters": {
        "stiffness": {"min": 50, "max": 400, "default": 120, "stress_factors": [0.1, 0.5, 2, 10, 100]},
        "damping": {"min": 2, "max": 40, "default": 16, "stress_factors": [0.05, 0.5, 2, 4]},
        "duration": {"min": 1, "max": 3, "default": 2, "stress_factors": [0.25, 4]}},
        "interacting": [["stiffness", "damping"]]})
    sr = run(stress, model="spring")
    an = analyse({"design": "stress", "runs": sr["runs"], "constraints": {"overshoot": {"max": 0.15}}})
    st = an["stress"]["per_parameter"]
    assert st["damping"]["first_lost_below"] == 0.5 and st["stiffness"]["usable_range_factors"][0] <= 1
    pareto = analyse({"runs": [{"id": "a", "params": {"x": 0, "y": 0}, "metrics": {"seam": 2, "jerk": 1}},
                               {"id": "b", "params": {"x": 1, "y": 0}, "metrics": {"seam": 1, "jerk": 2}},
                               {"id": "c", "params": {"x": 0.5, "y": 1}, "metrics": {"seam": 3, "jerk": 3}}],
                      "objectives": {"seam": "min", "jerk": "min"}, "weights": {"seam": 1, "jerk": 1.05}})
    assert set(pareto["pareto_ids"]) == {"a", "b"} and pareto["weighted_choice"]["changes_when"]
    # Replicates over seeds: one setting fails on one seed, another varies widely, a third is steady.
    reps = []
    for a in (1, 2, 3):
        for s in range(1, 6):
            bad = a == 2 and s == 3
            reps.append({"id": f"a{a}s{s}", "params": {"a": a, "seed": s}, "feasible": not bad,
                         "metrics": {} if bad else {"y": a * 10 + (s * 0.4 if a == 1 else s * 0.01)}})
    en = analyse({"runs": reps, "objectives": {"y": "min"}, "replicate_over": ["seed"], "tolerances": {"y": 0.5}})
    groups = {g["params"]["a"]: g for g in en["ensemble"]["groups"]}
    assert groups[2]["failure_rate"] == 0.2 and groups[1]["metrics"]["y"]["range"] > 0.5
    assert abs(groups[3]["worst_case"]["y"] - 30.05) < 1e-9
    assert {f["code"] for f in en["findings"]} == {"seed-spread", "seed-dependent-failure"}
    # Fit: the loss depends on a only, so b is not identified; a is pinned down.
    d = design({"design": "lhs", "samples": 200, "seed": 4, "parameters": {"a": {"min": 0, "max": 1}, "b": {"min": 0, "max": 1}}})
    fruns = [dict(pt, metrics={"loss": (pt["params"]["a"] - 0.3) ** 2}, feasible=True) for pt in d["points"]]
    fit = analyse({"design": "lhs", "runs": fruns, "parameters": d["parameters"],
                   "fit": {"loss": "loss", "near_optimal": 0.01}})
    spans = fit["fit"]["parameter_spans"]
    assert spans["a"]["share_of_declared_range"] < 0.3 < 0.5 < spans["b"]["share_of_declared_range"]
    assert [f["details"]["parameter"] for f in fit["findings"] if f["code"] == "parameter-not-identified"] == ["b"]
    cmd = f'"{sys.executable}" -c "import json,sys; p=json.load(sys.stdin); print(json.dumps({{\'y\': p[\'a\']**2}}) if p[\'a\']<0.9 else 1/0)"'
    cr = run(design({"design": "grid", "parameters": {"a": [0.5, 0.95]}}), command=cmd, timeout=30)
    assert cr["runs"][0]["metrics"]["y"] == 0.25 and not cr["runs"][1]["feasible"]
    return {"tool": TOOL, "status": "PASS", "checks": {"x1_mu_star": ee["x1"]["y"]["mu_star"],
                                                       "damping_first_lost_below": st["damping"]["first_lost_below"]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("design")
    p.add_argument("--input", required=True, help="parameter space JSON")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("run")
    p.add_argument("--design", required=True, help="design JSON from the design subcommand")
    p.add_argument("--model", choices=sorted(MODELS))
    p.add_argument("--command", dest="model_command", help="command reading params JSON on stdin, printing metrics JSON")
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--cache", help="earlier run output whose finished points are reused")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("analyse")
    p.add_argument("--input", required=True, help='runs JSON, with "objectives", "constraints", "weights" as needed')
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            emit_json(self_test())
            return 0
        if not args.command:
            parser.error("choose design, run or analyse, or --self-test")
        if args.command == "design":
            report, src = design(load_json(args.input)), args.input
        elif args.command == "run":
            report, src = run(load_json(args.design), args.model, args.model_command, args.timeout, args.cache), args.design
        else:
            report, src = analyse(load_json(args.input)), args.input
        emit_json(report, args.output, args.force, [src])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
