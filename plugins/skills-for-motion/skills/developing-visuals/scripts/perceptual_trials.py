#!/usr/bin/env python3
"""Build and analyse the small viewer tests that visual development relies on.

Subcommands
  schedule   Randomised, blinded trial lists with a separate key: quick alternation of two forms across sizes
             and polarities, two-alternative detection trials at graded difference levels, and a blind ordering
             of items for family sorting. The viewer-facing list carries only codes.
  threshold  Detection or discrimination threshold from two-alternative trials: proportion correct per level, a
             logistic psychometric fit with a 50 percent guess rate, the 75 percent threshold with a bootstrap interval, and
             warnings when the levels do not bracket the threshold or the trials are too few.
  ratings    Semantic-differential ratings: mean and spread per design and scale, agreement between participants,
             and, only when there are enough designs, a principal-component analysis of the design-by-scale
             means with loadings and design scores. Otherwise the component analysis is reported NOT RUN.
  sorting    Family-sorting results (viewers group unlabelled forms): how often same-family forms were grouped
             together, how often different-family forms were, forms closer to another family than their own, and
             how often same-family forms were told apart (individual distinction).

These are instruments for the person running a test; they do not run the test. A detection threshold says what
can be told apart, not what is preferred or whether it matters to the task, and a small test shows a direction,
not a finding about all viewers. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.

Usage
  perceptual_trials.py schedule --kind alternation --items A,B --sizes 64,128,256 --polarity both --repeats 4 --seed 7 --output trials.json --key key.json
  perceptual_trials.py schedule --kind 2afc --levels 0.02,0.05,0.1,0.2 --repeats 20 --seed 7 --output trials.json --key key.json
  perceptual_trials.py schedule --kind blind-order --items hero1,hero2,minion1 --seed 7 --output order.json --key key.json
  perceptual_trials.py threshold --input trials.json            ({"trials": [{"level": 0.1, "correct": true}, ...]})
  perceptual_trials.py ratings --input ratings.json
  perceptual_trials.py sorting --input sorting.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402


# ---------------------------------------------------------------- schedule
def cmd_schedule(args):
    rng = np.random.default_rng(args.seed)
    trials, key = [], {}
    if args.kind == "alternation":
        items = args.items.split(",")
        if len(items) != 2:
            raise ValueError("alternation compares exactly two items: --items A,B")
        sizes = [int(v) for v in args.sizes.split(",")]
        pols = ["normal", "inverted"] if args.polarity == "both" else [args.polarity]
        for size in sizes:
            for pol in pols:
                for _ in range(args.repeats):
                    first = items[int(rng.integers(0, 2))]
                    trials.append({"size_px": size, "polarity": pol, "first": first, "second": items[1] if first == items[0] else items[0]})
        order = rng.permutation(len(trials))
        trials = [trials[i] for i in order]
        for n, t in enumerate(trials, 1):
            t["trial"] = f"T{n:03d}"
        note = "Alternate the two forms at one position and size and ask the viewer where they see a jump (mass, baseline, centre); order is randomised."
    elif args.kind == "2afc":
        levels = [float(v) for v in args.levels.split(",")]
        for lv in levels:
            for _ in range(args.repeats):
                trials.append({"level": lv, "target_side": "left" if rng.integers(0, 2) == 0 else "right"})
        order = rng.permutation(len(trials))
        trials = [trials[i] for i in order]
        for n, t in enumerate(trials, 1):
            t["trial"] = f"T{n:03d}"
        note = "Show the reference and the variant at the stated level; the viewer says which side differs. Record correct or not and analyse with the threshold command."
    elif args.kind == "blind-order":
        items = args.items.split(",")
        if len(items) < 3:
            raise ValueError("blind-order needs at least three items")
        perm = rng.permutation(len(items))
        for code, idx in enumerate(perm, 1):
            key[f"S{code:02d}"] = items[int(idx)]
            trials.append({"code": f"S{code:02d}"})
        note = "Show the forms stripped of colour, names and surface, in this order, and ask viewers to group them by family. Analyse with the sorting command after translating codes with the key."
    else:
        raise ValueError("--kind must be alternation, 2afc or blind-order")
    report = {"tool": "perceptual_trials", "command": "schedule", "kind": args.kind, "seed": args.seed, "trial_count": len(trials), "trials": trials, "instructions": note,
              "findings": [], "status": "PASS"}
    if args.kind == "alternation":
        key = {"items": args.items.split(",")}
    if args.kind == "2afc":
        key = {"levels": [float(v) for v in args.levels.split(",")]}
    if args.output:
        core.write_text(args.output, json.dumps(report, indent=2) + "\n", args.force)
    if args.key:
        core.write_text(args.key, json.dumps({"seed": args.seed, "kind": args.kind, "key": key}, indent=2) + "\n", args.force)
    return report


# ---------------------------------------------------------------- threshold
def fit_logistic(x, correct):
    """Maximum-likelihood mu, s of P(x) = 0.5 + 0.5 / (1 + exp(-(x - mu) / s)); mu is the 75% point."""
    from scipy.optimize import minimize
    x = np.asarray(x, dtype=np.float64)
    c = np.asarray(correct, dtype=np.float64)
    span = max(float(np.ptp(x)), 1e-9)

    def nll(p):
        mu, ls = p
        z = np.clip((x - mu) / np.exp(ls), -60, 60)
        pr = np.clip(0.5 + 0.5 / (1 + np.exp(-z)), 1e-6, 1 - 1e-6)
        return -float((c * np.log(pr) + (1 - c) * np.log(1 - pr)).sum())
    best = None
    for mu0 in np.linspace(x.min(), x.max(), 5):
        r = minimize(nll, [mu0, math.log(span / 4)], method="Nelder-Mead", options={"xatol": 1e-7, "fatol": 1e-9, "maxiter": 2000})
        if best is None or r.fun < best.fun:
            best = r
    return float(best.x[0]), float(math.exp(best.x[1]))


def cmd_threshold(args):
    data = core.load_json(args.input)
    trials = data.get("trials")
    if not isinstance(trials, list) or len(trials) < 10:
        raise ValueError("trials must list at least 10 results")
    x = np.array([core.finite(t["level"], "level") for t in trials])
    c = np.array([1.0 if t["correct"] is True else 0.0 for t in trials])
    levels = sorted(set(x.tolist()))
    per = [{"level": lv, "trials": int((x == lv).sum()), "proportion_correct": round(float(c[x == lv].mean()), 4)} for lv in levels]
    findings = []
    if len(levels) < 3:
        findings.append(core.finding("WARN", "few-levels", f"{len(levels)} difference level(s)", "test at least four levels spanning chance to near-certain detection"))
    if min(p["trials"] for p in per) < 20:
        findings.append(core.finding("WARN", "few-trials", f"a level has only {min(p['trials'] for p in per)} trials", "use at least 20 trials per level before quoting a threshold"))
    if per[-1]["proportion_correct"] < 0.85 or per[0]["proportion_correct"] > 0.65:
        findings.append(core.finding("WARN", "levels-do-not-bracket", "the levels do not run from near chance to near certain detection", "add easier or harder levels; the threshold is an extrapolation until they do"))
    mu, s = fit_logistic(x, c)
    rng = np.random.default_rng(0)
    boots = []
    for _ in range(args.bootstrap):
        idx = np.concatenate([rng.choice(np.nonzero(x == lv)[0], int((x == lv).sum())) for lv in levels])
        try:
            boots.append(fit_logistic(x[idx], c[idx])[0])
        except Exception:
            continue
    ci = [round(float(np.percentile(boots, 2.5)), 4), round(float(np.percentile(boots, 97.5)), 4)] if len(boots) > 20 else None
    if mu < levels[0] or mu > levels[-1]:
        findings.append(core.finding("WARN", "threshold-outside-range", f"the fitted threshold {mu:.4g} lies outside the tested levels", "extend the levels before relying on it"))
    return {"tool": "perceptual_trials", "command": "threshold", "per_level": per, "model": "P = 0.5 + 0.5 / (1 + exp(-(level - mu) / s)), two-alternative, no lapse",
            "threshold_75_percent": round(mu, 5), "slope_s": round(s, 5), "threshold_95_interval": ci, "bootstrap_resamples": len(boots),
            "findings": findings, "status": core.status_of(findings),
            "interpretation_boundary": "A detection threshold is not a preference and says nothing about whether the difference matters to the task."}


# ---------------------------------------------------------------- ratings
def cmd_ratings(args):
    data = core.load_json(args.input)
    rows = data.get("ratings")
    if not isinstance(rows, list) or not rows:
        raise ValueError("ratings must be a non-empty array of {participant, design, scale, value}")
    designs = sorted({str(r["design"]) for r in rows})
    scales = sorted({str(r["scale"]) for r in rows})
    people = sorted({str(r["participant"]) for r in rows})
    cube = {}
    for r in rows:
        cube.setdefault((str(r["design"]), str(r["scale"])), {})[str(r["participant"])] = core.finite(r["value"], "value")
    means = np.full((len(designs), len(scales)), np.nan)
    table = []
    for i, d in enumerate(designs):
        for j, sc in enumerate(scales):
            v = list(cube.get((d, sc), {}).values())
            if v:
                means[i, j] = float(np.mean(v))
                table.append({"design": d, "scale": sc, "n": len(v), "mean": round(means[i, j], 3), "sd": round(float(np.std(v, ddof=1)), 3) if len(v) > 1 else None})
    findings = []
    agreement = {}
    for j, sc in enumerate(scales):
        mat = np.array([[cube.get((d, sc), {}).get(p, np.nan) for p in people] for d in designs])
        if len(people) >= 2 and not np.isnan(mat).any():
            k = mat.shape[1]
            item_var = mat.var(axis=0, ddof=1).sum()
            total_var = mat.sum(axis=1).var(ddof=1)
            agreement[sc] = round(float(k / (k - 1) * (1 - item_var / total_var)), 3) if total_var > 0 else None
        else:
            agreement[sc] = None
    low = [s_ for s_, a in agreement.items() if a is not None and a < 0.6]
    if low:
        findings.append(core.finding("WARN", "low-agreement", f"participants disagree on scale(s) {', '.join(low)}", "the scale may be ambiguous in this domain; reword it or drop it before reading its scores"))
    if len(people) < 10:
        findings.append(core.finding("WARN", "few-participants", f"{len(people)} participants", "ratings from fewer than ten people describe those people, not an audience"))
    pca = {"status": "NOT RUN"}
    if len(designs) < 8 or len(designs) < len(scales) or np.isnan(means).any():
        why = "fewer than 8 designs" if len(designs) < 8 else ("fewer designs than scales" if len(designs) < len(scales) else "incomplete design-by-scale table")
        pca["reason"] = why + "; a component analysis of so little data would be noise"
    else:
        z = (means - means.mean(axis=0)) / np.where(means.std(axis=0, ddof=1) < 1e-9, 1.0, means.std(axis=0, ddof=1))
        u, sv, vt = np.linalg.svd(z, full_matrices=False)
        eig = sv ** 2 / (len(designs) - 1)
        keep = [i for i in range(len(eig)) if eig[i] >= 1.0][:3] or [0]
        pca = {"status": "RAN", "method": "principal components of the standardised design-by-scale mean ratings (exploratory)",
               "components": [{"component": i + 1, "variance_explained": round(float(eig[i] / eig.sum()), 3),
                               "loadings": {sc: round(float(vt[i, j] * math.sqrt(eig[i])), 3) for j, sc in enumerate(scales)},
                               "design_scores": {d: round(float(u[k, i] * sv[i] / math.sqrt(len(designs) - 1)), 3) for k, d in enumerate(designs)}} for i in keep]}
    return {"tool": "perceptual_trials", "command": "ratings", "designs": designs, "scales": scales, "participants": len(people), "cells": table,
            "agreement_cronbach_alpha": agreement, "principal_components": pca, "findings": findings, "status": core.status_of(findings),
            "interpretation_boundary": "Exploratory. Relate components to design properties by looking at the designs, and treat them as hypotheses about this sample."}


# ---------------------------------------------------------------- sorting
def cmd_sorting(args):
    data = core.load_json(args.input)
    fam = data.get("families")
    resp = data.get("responses")
    if not isinstance(fam, dict) or len(fam) < 4 or not isinstance(resp, list) or not resp:
        raise ValueError("input needs families {item: family} for at least four items, and responses [{participant, groups: [[item, ...], ...]}]")
    items = sorted(fam)
    idx = {k: i for i, k in enumerate(items)}
    n = len(items)
    co = np.zeros((n, n))
    for r in resp:
        seen = set()
        for g in r["groups"]:
            for a in g:
                if a not in idx:
                    raise ValueError(f"response names unknown item {a!r}")
                seen.add(a)
                for b in g:
                    co[idx[a], idx[b]] += 1
        if seen != set(items):
            raise ValueError(f"participant {r.get('participant')!r} did not place every item exactly once")
    co /= len(resp)
    same = [(i, j) for i in range(n) for j in range(i + 1, n) if fam[items[i]] == fam[items[j]]]
    diff = [(i, j) for i in range(n) for j in range(i + 1, n) if fam[items[i]] != fam[items[j]]]
    within = float(np.mean([co[i, j] for i, j in same])) if same else None
    between = float(np.mean([co[i, j] for i, j in diff])) if diff else None
    findings, per_item = [], []
    for i, it in enumerate(items):
        own = [co[i, j] for j in range(n) if j != i and fam[items[j]] == fam[it]]
        others = {}
        for j in range(n):
            if fam[items[j]] != fam[it]:
                others.setdefault(fam[items[j]], []).append(co[i, j])
        best_other = max(others.items(), key=lambda kv: np.mean(kv[1])) if others else (None, [0.0])
        row = {"item": it, "family": fam[it], "grouped_with_own_family": round(float(np.mean(own)), 3) if own else None,
               "closest_other_family": best_other[0], "grouped_with_closest_other": round(float(np.mean(best_other[1])), 3)}
        per_item.append(row)
        if own and np.mean(best_other[1]) > np.mean(own):
            findings.append(core.finding("WARN", "item-closer-to-another-family", f"{it} (family {fam[it]}) was grouped with {best_other[0]} more often than with its own family",
                                         "its invariants are weak, its proportions overlap that family, or a motif or colour is carrying the identity; strengthen the shared structure"))
    recognition = None if within is None or between is None else within - between
    if recognition is not None and recognition < 0.3:
        findings.append(core.finding("WARN", "weak-family-recognition", f"same-family forms were grouped together only {recognition:.0%} more often than different-family forms",
                                     "the family grammar is not visible without colour and surface; make the structural cues carry it"))
    distinction = None if not same else float(np.mean([1 - co[i, j] for i, j in same]))
    if distinction is not None and distinction < 0.15:
        findings.append(core.finding("WARN", "members-indistinct", "viewers almost never separated same-family forms", "add role-appropriate variation so members read as individuals"))
    return {"tool": "perceptual_trials", "command": "sorting", "participants": len(resp), "within_family_grouping": None if within is None else round(within, 3),
            "between_family_grouping": None if between is None else round(between, 3), "family_recognition": None if recognition is None else round(recognition, 3),
            "individual_distinction": None if distinction is None else round(distinction, 3), "per_item": per_item, "findings": findings, "status": core.status_of(findings),
            "interpretation_boundary": "Few viewers show a direction. Repeat at scene scale and with an unfamiliar sample before changing the design on one session."}


# ---------------------------------------------------------------- self-test
def self_test():
    checks = 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        ns = argparse.Namespace(kind="alternation", items="A,B", sizes="64,128", polarity="both", repeats=3, seed=7, levels=None, output=str(td / "t.json"), key=str(td / "k.json"), force=False)
        a = cmd_schedule(ns)
        b = cmd_schedule(argparse.Namespace(**{**vars(ns), "output": None, "key": None}))
        assert a["trials"] == b["trials"] and a["trial_count"] == 12 and {t["first"] for t in a["trials"]} == {"A", "B"}      # seeded, balanced in size and polarity
        assert sum(1 for t in a["trials"] if t["polarity"] == "inverted") == 6
        checks += 2
        bo = cmd_schedule(argparse.Namespace(**{**vars(ns), "kind": "blind-order", "items": "h1,h2,m1,m2", "output": None, "key": None}))
        assert all(set(t) == {"code"} for t in bo["trials"])        # the viewer-facing list carries codes only
        checks += 1
        # threshold: recover a known psychometric function from simulated trials
        rng = np.random.default_rng(11)
        mu, s = 0.5, 0.12
        trials = []
        for lv in (0.1, 0.25, 0.4, 0.5, 0.6, 0.8, 1.0):
            p = 0.5 + 0.5 / (1 + math.exp(-(lv - mu) / s))
            trials += [{"level": lv, "correct": bool(rng.random() < p)} for _ in range(120)]
        (td / "th.json").write_text(json.dumps({"trials": trials}))
        rep = cmd_threshold(argparse.Namespace(input=str(td / "th.json"), bootstrap=120))
        assert abs(rep["threshold_75_percent"] - mu) < 0.07, rep["threshold_75_percent"]
        lo, hi = rep["threshold_95_interval"]
        assert lo < rep["threshold_75_percent"] < hi
        checks += 2
        few = {"trials": [{"level": 0.1, "correct": i % 2 == 0} for i in range(12)]}
        (td / "few.json").write_text(json.dumps(few))
        assert any(f["code"] == "few-trials" for f in cmd_threshold(argparse.Namespace(input=str(td / "few.json"), bootstrap=30))["findings"])
        checks += 1
        # ratings: two latent factors in twelve designs give two components; four designs run no analysis
        rr = np.random.default_rng(2)
        f1, f2 = rr.normal(size=12), rr.normal(size=12)
        scales = {"calm-tense": f1, "soft-hard": f1 * 0.9 + rr.normal(0, .1, 12), "plain-ornate": f2, "old-new": -f2 + rr.normal(0, .1, 12)}
        rows = [{"participant": f"p{p}", "design": f"d{i}", "scale": sc, "value": float(vals[i] + rr.normal(0, 0.15))} for p in range(12) for sc, vals in scales.items() for i in range(12)]
        (td / "r.json").write_text(json.dumps({"ratings": rows}))
        rep = cmd_ratings(argparse.Namespace(input=str(td / "r.json")))
        assert rep["principal_components"]["status"] == "RAN" and len(rep["principal_components"]["components"]) == 2
        assert all(a is not None and a > 0.9 for a in rep["agreement_cronbach_alpha"].values())
        small = [r for r in rows if int(r["design"][1:]) < 4]
        (td / "r2.json").write_text(json.dumps({"ratings": small}))
        assert cmd_ratings(argparse.Namespace(input=str(td / "r2.json")))["principal_components"]["status"] == "NOT RUN"
        checks += 3
        # sorting: viewers recover two families except for one mimic
        fams = {"a1": "A", "a2": "A", "a3": "A", "b1": "B", "b2": "B", "b3": "B"}
        resp = [{"participant": f"p{i}", "groups": [["a1", "a2", "b3"], ["a3"], ["b1", "b2"]] if i % 2 else [["a1", "a2", "b3"], ["a3", "b1", "b2"]]} for i in range(6)]
        (td / "so.json").write_text(json.dumps({"families": fams, "responses": resp}))
        rep = cmd_sorting(argparse.Namespace(input=str(td / "so.json")))
        flagged = {f["message"].split()[0] for f in rep["findings"] if f["code"] == "item-closer-to-another-family"}
        assert "b3" in flagged and rep["family_recognition"] is not None
        checks += 2
        try:
            cmd_schedule(ns)
            raise AssertionError("existing schedule was overwritten")
        except FileExistsError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
    s = sub.add_parser("schedule", help="blinded randomised trial lists")
    s.add_argument("--kind", required=True, choices=["alternation", "2afc", "blind-order"])
    s.add_argument("--items", help="comma-separated items (two for alternation, three or more for blind-order)")
    s.add_argument("--sizes", default="64,128,256", help="alternation sizes in pixels")
    s.add_argument("--polarity", default="both", choices=["normal", "inverted", "both"])
    s.add_argument("--levels", help="2afc difference levels, comma-separated")
    s.add_argument("--repeats", type=int, default=4)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--output", help="viewer-facing schedule JSON")
    s.add_argument("--key", help="answer key JSON, kept apart from the schedule")
    common(s)
    t = sub.add_parser("threshold", help="75%% threshold from two-alternative trials")
    t.add_argument("--input", required=True)
    t.add_argument("--bootstrap", type=int, default=400)
    common(t)
    r = sub.add_parser("ratings", help="semantic-differential ratings")
    r.add_argument("--input", required=True)
    common(r)
    so = sub.add_parser("sorting", help="family-sorting results")
    so.add_argument("--input", required=True)
    common(so)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose schedule, threshold, ratings or sorting (or --self-test)")
    try:
        if args.command == "schedule" and args.kind in ("alternation", "blind-order") and not args.items:
            raise ValueError("--items is required for this kind")
        if args.command == "schedule" and args.kind == "2afc" and not args.levels:
            raise ValueError("--levels is required for 2afc")
        report = {"schedule": cmd_schedule, "threshold": cmd_threshold, "ratings": cmd_ratings, "sorting": cmd_sorting}[args.command](args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
