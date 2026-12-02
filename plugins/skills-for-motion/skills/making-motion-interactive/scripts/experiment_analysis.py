#!/usr/bin/env python3
"""Analyse small interaction experiments: a difference threshold from forced-choice trials, an A/B comparison of success, errors and time with intervals, and a two-level factorial with effects and interactions.

threshold fits a psychometric function (guess rate, lapse rate, logistic) to trials at several differences by maximum likelihood and
reports the level reached at the criterion with a parametric-bootstrap interval, and the Weber fraction when a base value is given.
compare reports success rates with Wilson intervals and the Newcombe difference interval, medians and a bootstrap interval for time
(paired or not), a guardrail that speed has not been bought with failure, and the sample size that the observed difference would need.
factorial estimates the main effects and interactions of 2-level factors from cells with replicates, with standard errors.
"""
from __future__ import annotations

import math
import random
import statistics
import sys
from statistics import NormalDist

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst

TOOL = "experiment_analysis"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """Input: {"mode": "threshold" | "compare" | "factorial", ...}.
threshold  {"conditions": [{"name": "base 400 ms", "base": 400, "trials": [{"level": 20, "n": 20, "correct": 11}, ...]}], "guess": 0.5, "lapse": 0.02, "criterion": 0.75, "bootstrap": 300, "seed": 1}
           (trials may also be single presentations: {"level": 20, "correct": true})
compare    {"a": {"name": "control", "participants": [{"id": "p1", "success": 1, "time_ms": 4200, "errors": 0}, ...]}, "b": {...}, "paired": false, "alpha": 0.05, "power": 0.8, "seed": 1}
factorial  {"factors": ["motion", "layout"], "levels": {"motion": ["off", "on"], "layout": ["a", "b"]}, "cells": [{"motion": "off", "layout": "a", "y": [3.1, 2.9]}, ...],
           "unit": "participant", "replicates_are": "different-participants"}   (levels lists [low, high]; each effect is mean(high) - mean(low))
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


# ---------- threshold
def _logistic(z):
    return 1.0 / (1.0 + math.exp(-z)) if z > -700 else 0.0


def psi(x, alpha, beta, guess, lapse):
    return guess + (1.0 - guess - lapse) * _logistic((x - alpha) / beta)


def _nll(params, data, guess, lapse):
    alpha, lb = params
    beta = math.exp(lb)
    total = 0.0
    for x, n, k in data:
        p = min(1 - 1e-9, max(1e-9, psi(x, alpha, beta, guess, lapse)))
        total -= k * math.log(p) + (n - k) * math.log(1 - p)
    return total


def nelder_mead(f, x0, steps, iters=400, tol=1e-9):
    n = len(x0)
    pts = [list(x0)] + [[x0[j] + (steps[j] if j == i else 0.0) for j in range(n)] for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = sorted(range(n + 1), key=lambda i: vals[i])
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < tol:
            break
        cen = [sum(p[j] for p in pts[:-1]) / n for j in range(n)]
        refl = [cen[j] + (cen[j] - pts[-1][j]) for j in range(n)]
        fr = f(refl)
        if fr < vals[0]:
            exp = [cen[j] + 2 * (cen[j] - pts[-1][j]) for j in range(n)]
            fe = f(exp)
            pts[-1], vals[-1] = (exp, fe) if fe < fr else (refl, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = refl, fr
        else:
            con = [cen[j] + 0.5 * (pts[-1][j] - cen[j]) for j in range(n)]
            fc = f(con)
            if fc < vals[-1]:
                pts[-1], vals[-1] = con, fc
            else:
                for i in range(1, n + 1):
                    pts[i] = [pts[0][j] + 0.5 * (pts[i][j] - pts[0][j]) for j in range(n)]
                    vals[i] = f(pts[i])
    i = min(range(n + 1), key=lambda i: vals[i])
    return pts[i], vals[i]


def fit_psychometric(data, guess, lapse):
    xs = [x for x, _, _ in data]
    span = max(xs) - min(xs) or 1.0
    best = None
    for a0 in (min(xs) + span * q for q in (0.25, 0.5, 0.75)):
        p, v = nelder_mead(lambda q: _nll(q, data, guess, lapse), [a0, math.log(span / 4)], [span / 4, 0.5])
        if best is None or v < best[1]:
            best = (p, v)
    return best[0][0], math.exp(best[0][1]), best[1]


def level_at(criterion, alpha, beta, guess, lapse):
    q = (criterion - guess) / (1.0 - guess - lapse)
    if not 0 < q < 1:
        raise ValueError("criterion must lie between the guess rate and 1 minus the lapse rate")
    return alpha + beta * math.log(q / (1 - q))


def _aggregate(trials):
    agg = {}
    for t in trials:
        x = num(t["level"], "level")
        n = int(t.get("n", 1))
        k = int(t["correct"]) if not isinstance(t["correct"], bool) else int(t["correct"])
        a = agg.setdefault(x, [0, 0])
        a[0] += n
        a[1] += k if "n" in t else int(bool(t["correct"]))
    return sorted((x, n, k) for x, (n, k) in agg.items())


def mode_threshold(d):
    guess, lapse = num(d.get("guess", 0.5), "guess", minimum=0, maximum=0.99), num(d.get("lapse", 0.02), "lapse", minimum=0, maximum=0.2)
    crit = num(d.get("criterion", 0.75), "criterion", exclusive_min=0, maximum=1)
    boots = int(num(d.get("bootstrap", 300), "bootstrap", minimum=0))
    rng = random.Random(int(d.get("seed", 1)))
    findings, out = [], []
    for c in d.get("conditions") or []:
        data = _aggregate(c["trials"])
        if len(data) < 3:
            raise ValueError(f"condition {c.get('name')!r} needs trials at three or more levels")
        alpha, beta, nll = fit_psychometric(data, guess, lapse)
        thr = level_at(crit, alpha, beta, guess, lapse)
        row = {"name": c.get("name"), "levels": len(data), "trials": sum(n for _, n, _ in data), "alpha": alpha, "beta": beta, "threshold": thr, "neg_log_likelihood": nll}
        lo, hi = min(x for x, _, _ in data), max(x for x, _, _ in data)
        if not lo <= thr <= hi:
            findings.append(finding("WARN", "threshold-outside-tested-range", f"{c.get('name')}: the fitted threshold {thr:.3g} lies outside the tested levels {lo:g} to {hi:g}; test closer to it before trusting the number", condition=c.get("name")))
        rates = [k / n for _, n, k in data]
        if min(rates) > crit or max(rates) < crit:
            findings.append(finding("WARN", "levels-do-not-bracket-criterion", f"{c.get('name')}: no tested level falls on each side of the criterion", condition=c.get("name")))
        if boots:
            ests = []
            for _ in range(boots):
                sim = [(x, n, sum(1 for _ in range(n) if rng.random() < psi(x, alpha, beta, guess, lapse))) for x, n, _ in data]
                try:
                    a2, b2, _ = fit_psychometric(sim, guess, lapse)
                    ests.append(level_at(crit, a2, b2, guess, lapse))
                except ValueError:
                    continue
            ests.sort()
            if len(ests) >= 20:
                row["threshold_ci95"] = [ests[int(0.025 * (len(ests) - 1))], ests[int(0.975 * (len(ests) - 1))]]
        if c.get("base") is not None:
            row["base"] = num(c["base"], "base", exclusive_min=0)
            row["weber_fraction"] = thr / row["base"]
        out.append(row)
    if len([r for r in out if "weber_fraction" in r]) >= 2:
        fr = [r["weber_fraction"] for r in out if "weber_fraction" in r]
        spread = (max(fr) - min(fr)) / statistics.fmean(fr)
        weber = {"fractions": fr, "relative_spread": spread, "constant_fraction": spread < 0.25}
    else:
        weber = None
    return {"mode": "threshold", "criterion": crit, "guess": guess, "lapse": lapse, "conditions": out, "weber_check": weber, "findings": findings,
            "note": "A threshold says what difference is detected, not what is preferred or worth the cost. Fixed percentages quoted for a duration change are hypotheses until measured on the real task."}


# ---------- compare
def wilson(k, n, z=1.959964):
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def newcombe(k1, n1, k2, n2, z=1.959964):
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1, z)
    l2, u2 = wilson(k2, n2, z)
    d = p1 - p2
    return (d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2))


def n_per_group(p1, p2, alpha, power):
    if abs(p1 - p2) < 1e-9:
        return None
    nd = NormalDist()
    za, zb = nd.inv_cdf(1 - alpha / 2), nd.inv_cdf(power)
    pbar = (p1 + p2) / 2
    return math.ceil((za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / (p1 - p2) ** 2)


def _boot_diff_median(a, b, paired, rng, reps=2000):
    if paired:
        diffs = [y - x for x, y in zip(a, b)]
        stats = [statistics.median([diffs[rng.randrange(len(diffs))] for _ in diffs]) for _ in range(reps)]
        point = statistics.median(diffs)
    else:
        stats = [statistics.median([b[rng.randrange(len(b))] for _ in b]) - statistics.median([a[rng.randrange(len(a))] for _ in a]) for _ in range(reps)]
        point = statistics.median(b) - statistics.median(a)
    stats.sort()
    return point, (stats[int(0.025 * (reps - 1))], stats[int(0.975 * (reps - 1))])


def mode_compare(d):
    rng = random.Random(int(d.get("seed", 1)))
    alpha, power = num(d.get("alpha", 0.05), "alpha", exclusive_min=0, maximum=0.5), num(d.get("power", 0.8), "power", exclusive_min=0.5, maximum=0.999)
    paired = bool(d.get("paired", False))
    A, B = d["a"], d["b"]
    pa, pb = A.get("participants") or [], B.get("participants") or []
    if len(pa) < 3 or len(pb) < 3:
        raise ValueError("each variant needs at least three participants")
    if paired and len(pa) != len(pb):
        raise ValueError("a paired comparison needs the same participants in both variants, in the same order")
    findings, out = [], {"mode": "compare", "paired": paired}
    ka, kb = sum(int(p.get("success", 0)) for p in pa), sum(int(p.get("success", 0)) for p in pb)
    na, nb = len(pa), len(pb)
    la, ua = wilson(ka, na)
    lb, ub = wilson(kb, nb)
    dl, du = newcombe(kb, nb, ka, na)
    out["success"] = {"a": {"k": ka, "n": na, "rate": ka / na, "ci95": [la, ua]}, "b": {"k": kb, "n": nb, "rate": kb / nb, "ci95": [lb, ub]},
                      "difference_b_minus_a": kb / nb - ka / na, "difference_ci95": [dl, du]}
    nreq = n_per_group(ka / na, kb / nb, alpha, power)
    out["success"]["n_per_group_needed_for_observed_difference"] = nreq
    ta = [float(p["time_ms"]) for p in pa if p.get("time_ms") is not None]
    tb = [float(p["time_ms"]) for p in pb if p.get("time_ms") is not None]
    if len(ta) >= 3 and len(tb) >= 3:
        if paired and len(ta) != len(tb):
            raise ValueError("paired times need a time for every participant in both variants")
        pt, ci = _boot_diff_median(ta, tb, paired, rng)
        out["time_ms"] = {"median_a": statistics.median(ta), "median_b": statistics.median(tb), "median_difference_b_minus_a": pt, "difference_ci95": list(ci)}
        if ci[0] > 0 or ci[1] < 0:
            out["time_ms"]["verdict"] = "b is " + ("slower" if pt > 0 else "faster") + " and the interval excludes zero"
        else:
            out["time_ms"]["verdict"] = "no reliable difference in time at this sample size"
    ea = [float(p["errors"]) for p in pa if p.get("errors") is not None]
    eb = [float(p["errors"]) for p in pb if p.get("errors") is not None]
    if len(ea) >= 3 and len(eb) >= 3:
        pe, cie = _boot_diff_median(ea, eb, paired, rng, 1000)
        out["errors"] = {"mean_a": statistics.fmean(ea), "mean_b": statistics.fmean(eb), "median_difference_b_minus_a": pe, "difference_ci95": list(cie)}
    if dl <= 0 <= du:
        findings.append(finding("WARN", "success-difference-uncertain", f"the success difference ({kb / nb - ka / na:+.2f}) has an interval {dl:+.2f} to {du:+.2f} that includes zero; do not attribute it to the motion change" + (f"; about {nreq} participants per variant would be needed to resolve the observed gap" if nreq else "")))
    if "time_ms" in out and "faster" in out["time_ms"]["verdict"] and kb / nb < ka / na - 0.05:
        findings.append(finding("FAIL", "speed-bought-with-failure", "variant b is faster but fewer participants completed the task; a time gain that comes from giving up is not an improvement. Compare time among completers and report the completion drop beside it"))
    if min(na, nb) < 15:
        findings.append(finding("WARN", "small-sample", f"{min(na, nb)} participants in the smaller group; these intervals are wide and describe a small study, not the audience"))
    out["findings"] = findings
    return out


# ---------- factorial
def mode_factorial(d):
    factors = [str(f) for f in d.get("factors") or []]
    if not 1 <= len(factors) <= 4:
        raise ValueError("factors must list one to four factors")
    cells = d.get("cells") or []
    given = d.get("levels") or {}
    levels = {f: [str(v) for v in given[f]] if f in given else sorted({str(c[f]) for c in cells}) for f in factors}
    for f, lv in levels.items():
        if len(lv) != 2 or {str(c[f]) for c in cells} != set(lv):
            raise ValueError(f"factor {f!r} must have exactly two levels, found {sorted({str(c[f]) for c in cells})}" + (f"; levels says {lv}" if f in given else ""))
    code ={f: {levels[f][0]: -1.0, levels[f][1]: 1.0} for f in factors}
    grid = {}
    for c in cells:
        key = tuple(str(c[f]) for f in factors)
        ys = [num(v, "y") for v in (c["y"] if isinstance(c["y"], list) else [c["y"]])]
        grid.setdefault(key, []).extend(ys)
    if len(grid) != 2 ** len(factors):
        raise ValueError(f"a full factorial needs {2 ** len(factors)} cells; {len(grid)} were given")
    means = {k: statistics.fmean(v) for k, v in grid.items()}
    reps = [len(v) for v in grid.values()]
    N = sum(reps)
    resid = [(y - means[k]) for k, v in grid.items() for y in v]
    df = N - len(grid)
    s2 = sum(r * r for r in resid) / df if df > 0 else None
    findings, effects = [], []
    from itertools import combinations
    for r in range(1, len(factors) + 1):
        for subset in combinations(range(len(factors)), r):
            contrast = 0.0
            for key, m in means.items():
                sign = 1.0
                for i in subset:
                    sign *= code[factors[i]][key[i]]
                contrast += sign * m
            eff = contrast / (len(grid) / 2.0)
            row = {"term": " x ".join(factors[i] for i in subset), "order": r, "effect": eff, "levels": "high minus low = " + " / ".join(f"{levels[factors[i]][1]} - {levels[factors[i]][0]}" for i in subset)}
            if s2 is not None:
                se = math.sqrt(4.0 * s2 / N) if len(set(reps)) == 1 else math.sqrt(s2 * sum((2.0 / len(grid)) ** 2 / n for n in reps))
                row.update({"standard_error": se, "t": eff / se if se > 0 else None, "df": df})
            effects.append(row)
    effects.sort(key=lambda e: -abs(e["effect"]))
    out = {"mode": "factorial", "cells": len(grid), "observations": N, "residual_df": df, "residual_sd": math.sqrt(s2) if s2 is not None else None, "effects": effects, "unit": d.get("unit")}
    if s2 is None:
        findings.append(finding("WARN", "no-replicates", "no cell has replicates, so effects have no error estimate; repeat cells (new participants or new runs), or judge only effects that dwarf the nuisance variation you know about"))
    else:
        big = [e for e in effects if e["order"] > 1 and e.get("t") is not None and abs(e["t"]) > 2.0]
        if big:
            findings.append(finding("WARN", "interaction-present", f"interaction {big[0]['term']!r} is large relative to its error (t={big[0]['t']:.1f}); do not read the main effects of those factors alone, compare the cell means", terms=[b["term"] for b in big]))
    if d.get("replicates_are") == "same-participant":
        findings.append(finding("WARN", "pseudo-replication", "replicates come from the same participants, so they measure that person's consistency, not the population; the error estimate is too small. Analyse per participant or use participants as the unit"))
    if not given:
        findings.append(finding("WARN", "level-order-by-name", "the low and high levels were taken in alphabetical order; give levels as {\"factor\": [low, high]} so each effect has the sign you mean",
                                order={f: levels[f] for f in factors}))
    out["findings"] = findings
    out["cell_means"] = {" | ".join(k): v for k, v in means.items()}
    return out


MODES = {"threshold": mode_threshold, "compare": mode_compare, "factorial": mode_factorial}


def analyse(spec, mode=None):
    mode = mode or spec.get("mode")
    if mode not in MODES:
        raise ValueError("mode must be one of " + ", ".join(MODES))
    res = MODES[mode](spec)
    return {"tool": TOOL, "status": worst(res["findings"]), **res}


def _self_test():
    checks = []
    nd = NormalDist()
    checks.append(("Wilson interval for 8 of 10 matches the textbook 0.490 to 0.943", abs(wilson(8, 10)[0] - 0.4902) < 5e-4 and abs(wilson(8, 10)[1] - 0.9433) < 5e-4, wilson(8, 10)))
    lo, hi = newcombe(40, 50, 25, 50)
    checks.append(("Newcombe interval for 0.8 vs 0.5 excludes zero and contains the point 0.30", 0.08 < lo < 0.30 < hi < 0.50, (lo, hi)))
    checks.append(("sample size for 0.5 vs 0.7 at 80 percent power is about 93 per group", abs(n_per_group(0.5, 0.7, 0.05, 0.8) - 93) <= 2, n_per_group(0.5, 0.7, 0.05, 0.8)))
    rng = random.Random(11)
    true_a, true_b = 60.0, 12.0
    levels = [10, 20, 30, 45, 60, 80, 100, 130]
    trials = []
    for x in levels:
        n = 400
        trials.append({"level": x, "n": n, "correct": sum(1 for _ in range(n) if rng.random() < psi(x, true_a, true_b, 0.5, 0.02))})
    true_thr = level_at(0.75, true_a, true_b, 0.5, 0.02)
    r = mode_threshold({"conditions": [{"name": "sim", "base": 400, "trials": trials}], "bootstrap": 0})
    fit = r["conditions"][0]["threshold"]
    checks.append(("a simulated psychometric function is recovered within 3 units", abs(fit - true_thr) < 3.0, (fit, true_thr)))
    checks.append(("the Weber fraction is threshold over base", abs(r["conditions"][0]["weber_fraction"] - fit / 400) < 1e-12, ""))
    few = mode_threshold({"conditions": [{"name": "narrow", "trials": [{"level": 1, "n": 50, "correct": 25}, {"level": 2, "n": 50, "correct": 26}, {"level": 3, "n": 50, "correct": 27}]}], "bootstrap": 0})
    checks.append(("levels that never reach the criterion are flagged", any(f["code"] == "levels-do-not-bracket-criterion" for f in few["findings"]), ""))
    A = {"participants": [{"success": 1 if i < 16 else 0, "time_ms": 5000 + 40 * i, "errors": 1} for i in range(20)]}
    B = {"participants": [{"success": 1 if i < 12 else 0, "time_ms": 3800 + 40 * i, "errors": 2} for i in range(20)]}
    c = mode_compare({"a": A, "b": B})
    checks.append(("a faster variant with fewer completions is a FAIL", any(f["code"] == "speed-bought-with-failure" for f in c["findings"]), [f["code"] for f in c["findings"]]))
    same = mode_compare({"a": A, "b": {"participants": [dict(p, time_ms=p["time_ms"] + 5) for p in A["participants"]]}})
    checks.append(("an identical variant has an uncertain success difference", any(f["code"] == "success-difference-uncertain" for f in same["findings"]), ""))
    cells = []
    for m in ("off", "on"):
        for lay in ("a", "b"):
            base = 3.0 + (0.5 if m == "on" else 0.0) + (1.0 if lay == "b" else 0.0) + (0.8 if (m == "on" and lay == "b") else 0.0)
            cells.append({"motion": m, "layout": lay, "y": [base - 0.1, base + 0.1, base - 0.05, base + 0.05]})
    fa = mode_factorial({"factors": ["motion", "layout"], "cells": cells, "levels": {"motion": ["off", "on"], "layout": ["a", "b"]}})
    flipped = mode_factorial({"factors": ["motion", "layout"], "cells": cells, "levels": {"motion": ["on", "off"], "layout": ["a", "b"]}})
    checks.append(("reversing a factor's declared level order flips the sign of its effect", abs({e["term"]: e["effect"] for e in flipped["effects"]}["motion"] + 0.9) < 1e-9, ""))
    eff = {e["term"]: e["effect"] for e in fa["effects"]}
    checks.append(("effects are mean(high) - mean(low): motion 0.9, layout 1.4; interaction is half the difference of simple effects, 0.4", abs(eff["motion"] - 0.9) < 1e-9 and abs(eff["layout"] - 1.4) < 1e-9 and abs(eff["motion x layout"] - 0.4) < 1e-9, eff))
    checks.append(("a large interaction is reported", any(f["code"] == "interaction-present" for f in fa["findings"]), [f["code"] for f in fa["findings"]]))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ap.add_argument("--mode", choices=list(MODES), help="overrides the mode in the input file")
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    out = analyse(load_json(path), ns.mode)
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
