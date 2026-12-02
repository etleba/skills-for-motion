#!/usr/bin/env python3
"""Compare rendered alternatives across competing criteria: eliminate by requirement, filter by dominance, weigh
the rest in an additive model, and test how stable the outcome is.

The scores are meant to be measured on the rendered frames (variant_sheet.py measure writes them in the format
read here, with the content digest of each sequence). A criterion that a person rated, such as elegance or
humour, is allowed but declared `"source": "authored"`; the report keeps measured and authored apart and says
whether the outcome survives without the authored ones. The numbers organise a decision. They do not make it.

Order of work, and why:
  1. Non-compensable requirements (`require`): an alternative outside one is eliminated, however well it scores
     elsewhere. Compensation between criteria is only meaningful among alternatives that are acceptable.
  2. Pareto filter on the survivors: an alternative is dominated when another is no worse on every criterion
     (within `epsilon`) and better on at least one. Incomparable alternatives stay; they are the real trade-off.
  3. Additive value model: each score becomes a 0..1 value by a straight line between the criterion's credible
     `min` and `max`, or by its `anchors`; weights are the `weight`s, or the `swing`s (the worth of moving that
     criterion across its credible range) normalised. The report lists each alternative's contributions so the
     criteria that drive the ranking are visible.
  4. Sensitivity: every one of the three largest weights moved by +-delta, each criterion left out, each
     alternative left out, the outcome with the authored criteria left out, and a Monte Carlo over random
     weights. A ranking that changes under these is preference-sensitive and is reported as such.

Usage:
  candidate_pareto.py alternatives.json criteria.json [--samples 2000] [--seed 7] [--delta 0.05]
      [--verify-digests] [--output report.json] [--force]
  candidate_pareto.py both_keys_in_one_file.json
  candidate_pareto.py --self-test
`--verify-digests` re-reads each alternative's `source` and compares its content digest with `sequence_sha256`, so a
score cannot outlive the render it was measured on (needs Pillow).
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import clean, emit_json, finding, overall, stream  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "candidate_pareto"


def _load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return data


def load_inputs(alternatives_path: Path, criteria_path: Path | None = None) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    alternatives_data = _load(alternatives_path.expanduser().resolve())
    criteria_data = alternatives_data if criteria_path is None else _load(criteria_path.expanduser().resolve())
    alternatives = alternatives_data.get("alternatives")
    criteria = criteria_data.get("criteria")
    # The schema describes one object, but this CLI reads its two keys from two files: validate the combined view.
    view: dict[str, Any] = {}
    if "alternatives" in alternatives_data:
        view["alternatives"] = alternatives_data["alternatives"]
    if "criteria" in criteria_data:
        view["criteria"] = criteria_data["criteria"]
    require_valid(view, "candidate-criteria.schema.json")
    if not isinstance(alternatives, list) or not alternatives:
        raise ValueError("alternatives must be a non-empty list")
    if not isinstance(criteria, dict) or not criteria:
        raise ValueError("criteria must be a non-empty object")
    ids: set[str] = set()
    for alt in alternatives:
        if not isinstance(alt, dict) or not isinstance(alt.get("id"), str) or not isinstance(alt.get("scores"), dict):
            raise ValueError("Each alternative needs string id and scores object")
        if alt["id"] in ids:
            raise ValueError(f"Duplicate alternative id: {alt['id']}")
        ids.add(alt["id"])
        for key in criteria:
            value = alt["scores"].get(key)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                raise ValueError(f"Alternative {alt['id']} is missing numeric score {key}")
    for key, spec in criteria.items():
        if not isinstance(spec, dict) or spec.get("direction") not in {"min", "max"}:
            raise ValueError(f"Criterion {key} needs direction min or max")
        if "weight" in spec and "swing" in spec:
            raise ValueError(f"Criterion {key} has both weight and swing; give one")
        spec.setdefault("epsilon", 0.0)
        if "anchors" in spec:
            xs = [a[0] for a in spec["anchors"]]
            if xs != sorted(xs) or len(set(xs)) != len(xs):
                raise ValueError(f"Criterion {key}: anchors must be ordered by score, with no repeats")
            if any(not 0.0 <= a[1] <= 1.0 for a in spec["anchors"]):
                raise ValueError(f"Criterion {key}: anchor values must lie in 0..1")
        elif spec.get("max", 1.0) <= spec.get("min", 0.0):
            raise ValueError(f"Criterion {key}: max must be greater than min")
    return alternatives, criteria


def provenance(alternatives: list[dict[str, Any]], criteria: dict[str, dict[str, Any]]) -> dict[str, str]:
    """measured or authored for each criterion: declared, else measured when the alternatives carry content digests."""
    default = "measured" if all("sequence_sha256" in a for a in alternatives) else "authored"
    return {k: spec.get("source", default) for k, spec in criteria.items()}


def eliminate(alternatives: list[dict[str, Any]], criteria: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    keep, out = [], []
    for alt in alternatives:
        broken = []
        for key, spec in criteria.items():
            req = spec.get("require") or {}
            v = alt["scores"][key]
            if "min" in req and v < req["min"]:
                broken.append({"criterion": key, "score": v, "requires_at_least": req["min"]})
            if "max" in req and v > req["max"]:
                broken.append({"criterion": key, "score": v, "requires_at_most": req["max"]})
        (out if broken else keep).append({"id": alt["id"], "broken": broken} if broken else alt)
    return keep, out


def dominates(a: dict[str, float], b: dict[str, float], criteria: dict[str, dict[str, Any]]) -> tuple[bool, list[str]]:
    no_worse = True
    better: list[str] = []
    for key, spec in criteria.items():
        av, bv = float(a[key]), float(b[key])
        epsilon = float(spec.get("epsilon", 0.0))
        if spec["direction"] == "max":
            if av < bv - epsilon:
                no_worse = False
            if av > bv + epsilon:
                better.append(key)
        else:
            if av > bv + epsilon:
                no_worse = False
            if av < bv - epsilon:
                better.append(key)
    return no_worse and bool(better), better


def pareto_report(alternatives: list[dict[str, Any]], criteria: dict[str, dict[str, Any]]) -> dict[str, Any]:
    dominated: dict[str, list[dict[str, Any]]] = {alt["id"]: [] for alt in alternatives}
    for candidate in alternatives:
        for other in alternatives:
            if candidate is other:
                continue
            is_dominated, better = dominates(other["scores"], candidate["scores"], criteria)
            if is_dominated:
                dominated[candidate["id"]].append({"by": other["id"], "better_on": better})
    frontier = [alt["id"] for alt in alternatives if not dominated[alt["id"]]]
    return {"frontier": frontier, "dominated": {key: value for key, value in dominated.items() if value}, "criteria": criteria}


def _normalised(value: float, spec: dict[str, Any]) -> float:
    if "anchors" in spec:
        pts = spec["anchors"]
        if value <= pts[0][0]:
            return float(pts[0][1])
        if value >= pts[-1][0]:
            return float(pts[-1][1])
        for (x0, v0), (x1, v1) in zip(pts, pts[1:]):
            if x0 <= value <= x1:
                return float(v0 + (v1 - v0) * (value - x0) / (x1 - x0))
    minimum = float(spec.get("min", 0.0))
    maximum = float(spec.get("max", 1.0))
    if maximum <= minimum:
        raise ValueError("Criterion max must be greater than min")
    bounded = min(max(value, minimum), maximum)
    result = (bounded - minimum) / (maximum - minimum)
    return result if spec["direction"] == "max" else 1.0 - result


def _normalise_weights(criteria: dict[str, dict[str, Any]]) -> dict[str, float]:
    raw = {key: float(spec.get("swing", spec.get("weight", 0.0))) for key, spec in criteria.items()}
    if any(weight < 0 for weight in raw.values()) or sum(raw.values()) <= 0:
        raise ValueError("Criterion weights (or swings) must be non-negative with a positive total")
    total = sum(raw.values())
    return {key: value / total for key, value in raw.items()}


def _rank(alternatives: list[dict[str, Any]], criteria: dict[str, dict[str, Any]], weights: dict[str, float] | None = None) -> list[dict[str, Any]]:
    weights = weights or _normalise_weights(criteria)
    total_w = sum(weights[k] for k in criteria)
    rows = []
    for alt in alternatives:
        contributions = {}
        total = 0.0
        for key, spec in criteria.items():
            value = _normalised(float(alt["scores"][key]), spec)
            contribution = weights[key] / total_w * value
            contributions[key] = contribution
            total += contribution
        rows.append({"id": alt["id"], "score": total, "contributions": contributions})
    rows.sort(key=lambda row: (-row["score"], row["id"]))
    return rows


def score_report(alternatives: list[dict[str, Any]], criteria: dict[str, dict[str, Any]], *, delta: float = 0.05,
                 authored: set[str] | None = None) -> dict[str, Any]:
    weights = _normalise_weights(criteria)
    baseline = _rank(alternatives, criteria, weights)
    baseline_winner = baseline[0]["id"]
    scenarios: list[dict[str, Any]] = []
    largest = sorted(weights, key=weights.get, reverse=True)[:3]
    for key in largest:
        for direction in (-1, 1):
            modified = copy.deepcopy(weights)
            target = max(0.0, min(1.0, modified[key] + direction * delta))
            other_total = sum(value for name, value in modified.items() if name != key)
            remaining = 1.0 - target
            if other_total <= 0:
                continue
            for name in modified:
                if name != key:
                    modified[name] = modified[name] / other_total * remaining
            modified[key] = target
            ranking = _rank(alternatives, criteria, modified)
            scenarios.append({"type": "weight-perturbation", "criterion": key, "delta": direction * delta,
                              "winner": ranking[0]["id"], "ranking": [row["id"] for row in ranking]})
    for omitted in criteria:
        remaining_criteria = {key: spec for key, spec in criteria.items() if key != omitted}
        if not remaining_criteria or sum(float(s.get("swing", s.get("weight", 0.0))) for s in remaining_criteria.values()) <= 0:
            continue
        ranking = _rank(alternatives, remaining_criteria, _normalise_weights(remaining_criteria))
        scenarios.append({"type": "leave-one-criterion-out", "criterion": omitted, "winner": ranking[0]["id"],
                          "ranking": [row["id"] for row in ranking]})
    if len(alternatives) > 2:
        for alt in alternatives:
            rest = [a for a in alternatives if a is not alt]
            ranking = _rank(rest, criteria, weights)
            scenarios.append({"type": "leave-one-alternative-out", "alternative": alt["id"], "winner": ranking[0]["id"],
                              "ranking": [row["id"] for row in ranking],
                              "winner_changes": alt["id"] != baseline_winner and ranking[0]["id"] != baseline_winner})
    measured_only = None
    if authored:
        measured_criteria = {k: s for k, s in criteria.items() if k not in authored}
        if measured_criteria and sum(float(s.get("swing", s.get("weight", 0.0))) for s in measured_criteria.values()) > 0:
            ranking = _rank(alternatives, measured_criteria, _normalise_weights(measured_criteria))
            measured_only = {"winner": ranking[0]["id"], "ranking": [row["id"] for row in ranking],
                             "same_winner_as_full_model": ranking[0]["id"] == baseline_winner}
    winners = {s["winner"] for s in scenarios if s["type"] != "leave-one-alternative-out" or s.get("winner_changes") is not None}
    changed = [s for s in scenarios if s["winner"] != baseline_winner and not (s["type"] == "leave-one-alternative-out" and s["alternative"] == baseline_winner)]
    return {"baseline": baseline, "weights": weights,
            "weights_from": "swing" if any("swing" in s for s in criteria.values()) else "weight",
            "sensitivity": {"delta": delta, "status": "stable" if not changed else "sensitive", "baseline_winner": baseline_winner,
                            "alternative_winners": sorted({s["winner"] for s in changed}),
                            "scenarios_that_change_the_winner": [{k: v for k, v in s.items() if k != "ranking"} for s in changed],
                            "scenarios": scenarios, "measured_criteria_only": measured_only},
            "advisory_only": True}


def monte_carlo_robustness(alternatives, criteria, samples=2000, seed=7):
    rng = stream(seed, "weights")
    ids = [a["id"] for a in alternatives]
    wins = {i: 0 for i in ids}
    ranks: dict[str, list[int]] = {i: [] for i in ids}
    keys = list(criteria)
    base = _normalise_weights(criteria)
    for _ in range(samples):
        raw = {k: -math.log(max(rng.random(), 1e-300)) * max(1e-6, base[k]) for k in keys}   # exponential around each weight
        z = sum(raw.values())
        ranking = _rank(alternatives, criteria, {k: v / z for k, v in raw.items()})
        wins[ranking[0]["id"]] += 1
        for rank, row in enumerate(ranking, 1):
            ranks[row["id"]].append(rank)
    return {i: {"win_rate": wins[i] / samples, "mean_rank": statistics.fmean(ranks[i]), "rank_sd": statistics.pstdev(ranks[i])} for i in ids}


def verify_digests(alternatives: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from _exp_io import load_sequence, sequence_digest
    out = []
    for alt in alternatives:
        if "source" not in alt or "sequence_sha256" not in alt:
            continue
        try:
            seq = load_sequence(alt["source"])
            now = sequence_digest(seq.frames)
        except (ValueError, OSError) as exc:
            out.append({"id": alt["id"], "status": "FAIL", "reason": f"cannot read {alt['source']}: {exc}"})
            continue
        out.append({"id": alt["id"], "status": "PASS" if now == alt["sequence_sha256"] else "FAIL",
                    "reason": None if now == alt["sequence_sha256"] else "the sequence has changed since its scores were measured"})
    return out


def full_report(alternatives, criteria, samples=2000, seed=7, delta=0.05, check_digests=False):
    findings = []
    prov = provenance(alternatives, criteria)
    authored = {k for k, v in prov.items() if v == "authored"}
    survivors, eliminated = eliminate(alternatives, criteria)
    for e in eliminated:
        findings.append(finding("WARN", "eliminated-by-requirement", f"{e['id']} is outside a non-compensable requirement and is not scored: "
                                + "; ".join(f"{b['criterion']}={b['score']}" for b in e["broken"]), alternative=e["id"]))
    if not survivors:
        findings.append(finding("FAIL", "none-acceptable", "every alternative breaks a requirement: relax a requirement or make another alternative"))
        return {"tool": TOOL, "criteria_provenance": prov, "eliminated": eliminated, "findings": findings, "status": "FAIL"}
    if len(authored) == len(criteria):
        findings.append(finding("WARN", "all-authored", "every criterion is an authored rating, none measured on the frames: this ranking "
                                "organises judgement and is not a measurement. Measure what can be measured with variant_sheet.py measure"))
    elif authored:
        findings.append(finding("PASS", "mixed-provenance", f"authored criteria: {sorted(authored)}; the report shows the outcome without them"))
    pareto = pareto_report(survivors, criteria)
    score = score_report(survivors, criteria, delta=delta, authored=authored)
    robustness = monte_carlo_robustness(survivors, criteria, samples, seed)
    if score["sensitivity"]["status"] == "sensitive":
        findings.append(finding("WARN", "preference-sensitive", "the winner changes under: " + ", ".join(
            f"{s['type']} {s.get('criterion') or s.get('alternative')}" for s in score["sensitivity"]["scenarios_that_change_the_winner"][:6])
            + ". Treat the ranking as a preference to decide, not a result", alternatives=score["sensitivity"]["alternative_winners"]))
    mo = score["sensitivity"]["measured_criteria_only"]
    if mo and not mo["same_winner_as_full_model"]:
        findings.append(finding("WARN", "winner-depends-on-authored-scores", f"without the authored criteria the winner is {mo['winner']}, not "
                                f"{score['sensitivity']['baseline_winner']}: the outcome rests on ratings, so make them with the variants side by side"))
    if len(pareto["frontier"]) > 1:
        findings.append(finding("PASS", "real-trade-off", f"{len(pareto['frontier'])} alternatives are incomparable on the frontier: "
                                f"{pareto['frontier']}. The weighted rank orders them; the choice between them is the trade-off to decide"))
    report = {"tool": TOOL, "criteria_provenance": prov, "eliminated": eliminated, "pareto": pareto, "score": score,
              "robustness": robustness, "findings": findings}
    if check_digests:
        d = verify_digests(alternatives)
        report["digest_check"] = d
        for row in d:
            if row["status"] == "FAIL":
                findings.append(finding("FAIL", "stale-scores", f"{row['id']}: {row['reason']}", alternative=row["id"]))
    report["status"] = overall(findings)
    return report


def _self_test():
    import tempfile
    base_alts = [{"id": "a", "scores": {"read": 9, "nov": 4}}, {"id": "b", "scores": {"read": 6, "nov": 8}}, {"id": "c", "scores": {"read": 5, "nov": 3}}]
    crit = {"read": {"direction": "max", "min": 0, "max": 10, "weight": 1}, "nov": {"direction": "max", "min": 0, "max": 10, "weight": 1}}
    with tempfile.TemporaryDirectory(prefix="exp_pareto_") as td:
        root = Path(td)
        pa, pc = root / "a.json", root / "c.json"
        pa.write_text(json.dumps({"alternatives": base_alts}), encoding="utf-8")
        pc.write_text(json.dumps({"criteria": crit}), encoding="utf-8")
        alts, cr = load_inputs(pa, pc)
        pr = pareto_report(alts, cr)
        assert set(pr["frontier"]) == {"a", "b"} and pr["dominated"]["c"][0]["by"] in ("a", "b")
        rep = full_report(alts, cr, 200, 7)
        assert rep["status"] == "WARN" and any(f["code"] == "all-authored" for f in rep["findings"]), rep["findings"]
        checks = ["frontier a and b, c dominated; an all-authored ranking is labelled as organised judgement"]
        # the 27 Oct schema check still rejects a criterion with no direction, and a bad score type
        for bad_c in ({"read": {"min": 0, "max": 10}}, {"read": {"direction": "up"}}):
            pc.write_text(json.dumps({"criteria": bad_c}), encoding="utf-8")
            try:
                load_inputs(pa, pc)
            except ValueError:
                pass
            else:
                raise AssertionError("a criterion without a valid direction was accepted")
        pa.write_text(json.dumps({"alternatives": [{"id": "a", "scores": {"read": "high"}}]}), encoding="utf-8")
        pc.write_text(json.dumps({"criteria": crit}), encoding="utf-8")
        try:
            load_inputs(pa, pc)
        except ValueError:
            checks.append("input is checked against candidate-criteria.schema.json: a missing direction and a text score are refused")
        else:
            raise AssertionError("a text score was accepted")
        # requirements eliminate before scoring, and the frontier is computed on survivors
        crit2 = {"read": {"direction": "max", "min": 0, "max": 10, "swing": 100, "require": {"min": 5.5}, "source": "measured"},
                 "nov": {"direction": "max", "min": 0, "max": 10, "swing": 50, "source": "measured"}}
        alts2 = [dict(a, sequence_sha256="x") for a in base_alts]
        rep2 = full_report(alts2, crit2, 100, 1)
        assert [e["id"] for e in rep2["eliminated"]] == ["c"] and "c" not in rep2["pareto"]["frontier"]
        assert abs(rep2["score"]["weights"]["read"] - 2 / 3) < 1e-9 and rep2["score"]["weights_from"] == "swing"
        checks.append("a requirement eliminates c before scoring; swings 100 and 50 become weights 2/3 and 1/3")
        # anchors replace the straight line
        v = _normalised(5, {"direction": "max", "anchors": [[0, 0.0], [4, 0.9], [10, 1.0]]})
        assert abs(v - (0.9 + 0.1 / 6)) < 1e-12
        assert _normalised(12, {"direction": "min", "min": 0, "max": 10}) == 0.0
        checks.append("a piecewise-linear value function is read between its anchors; a score beyond its range is held at the end")
        # provenance: a measured criterion and an authored one; the winner can depend on the authored one
        alts3 = [{"id": "x", "sequence_sha256": "1", "scores": {"energy": 0.9, "elegance": 2}},
                 {"id": "y", "sequence_sha256": "2", "scores": {"energy": 0.5, "elegance": 9}}]
        crit3 = {"energy": {"direction": "max", "min": 0, "max": 1, "weight": 1, "source": "measured"},
                 "elegance": {"direction": "max", "min": 0, "max": 10, "weight": 1.5, "source": "authored"}}
        rep3 = full_report(alts3, crit3, 100, 1)
        assert any(f["code"] == "winner-depends-on-authored-scores" for f in rep3["findings"]), rep3["findings"]
        assert rep3["score"]["sensitivity"]["measured_criteria_only"]["winner"] == "x"
        checks.append("the winner without the authored criterion is reported, and flagged when it differs")
        # sensitivity: a near-tie flips under a weight change
        alts4 = [{"id": "p", "sequence_sha256": "1", "scores": {"m": 0.52, "n": 0.40}}, {"id": "q", "sequence_sha256": "2", "scores": {"m": 0.40, "n": 0.52}}]
        crit4 = {"m": {"direction": "max", "min": 0, "max": 1, "weight": 0.51, "source": "measured"},
                 "n": {"direction": "max", "min": 0, "max": 1, "weight": 0.49, "source": "measured"}}
        rep4 = full_report(alts4, crit4, 200, 3)
        assert rep4["score"]["sensitivity"]["status"] == "sensitive" and any(f["code"] == "preference-sensitive" for f in rep4["findings"])
        rep5 = full_report([{"id": "p", "sequence_sha256": "1", "scores": {"m": 0.9, "n": 0.9}}, {"id": "q", "sequence_sha256": "2", "scores": {"m": 0.1, "n": 0.1}}],
                           crit4, 200, 3)
        assert rep5["score"]["sensitivity"]["status"] == "stable"
        checks.append("a near tie is reported as preference-sensitive; a clear winner as stable")
        # every requirement broken
        rep6 = full_report(alts4, {"m": {"direction": "max", "min": 0, "max": 1, "weight": 1, "require": {"min": 0.9}}, "n": crit4["n"]}, 50, 1)
        assert rep6["status"] == "FAIL"
        checks.append("when every alternative breaks a requirement the result is FAIL, not an empty ranking")
        # digest check: scores tied to a render
        from _exp_io import missing
        gone = missing("numpy", "PIL")
        if not gone:
            import numpy as np
            from _exp_io import sequence_digest, write_frames
            frames = [np.full((20, 30, 3), 0.1 * i) for i in range(5)]
            write_frames(root / "r1", frames)
            alt = [{"id": "r1", "source": str(root / "r1"), "sequence_sha256": sequence_digest(frames), "scores": {"m": 0.5, "n": 0.5}}]
            assert verify_digests(alt)[0]["status"] == "PASS"
            write_frames(root / "r1", [f * 0.5 for f in frames], force=True)
            assert verify_digests(alt)[0]["status"] == "FAIL"
            checks.append("a changed render invalidates the scores measured on it")
        # one file holding both keys
        both = root / "both.json"
        both.write_text(json.dumps({"alternatives": base_alts, "criteria": crit}), encoding="utf-8")
        alts_b, cr_b = load_inputs(both, None)
        assert len(alts_b) == 3
        out = root / "out.json"
        from _exp_io import write_text
        write_text(out, json.dumps(clean(full_report(alts_b, cr_b, 100, 1)), indent=2))
        assert out.exists() and json.loads(out.read_text(encoding="utf-8"))["tool"] == TOOL
        checks.append("alternatives and criteria can sit in one file; the report can be written to a path")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def _cli(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("alternatives", nargs="?", type=Path)
    ap.add_argument("criteria", nargs="?", type=Path)
    ap.add_argument("--samples", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--delta", type=float, default=0.05)
    ap.add_argument("--verify-digests", action="store_true")
    ap.add_argument("--output")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        sys.stdout.write(json.dumps(_self_test(), indent=2) + "\n")
        return 0
    if not a.alternatives:
        ap.error("an alternatives file is required (and a criteria file, unless both keys are in one file)")
    try:
        alts, crit = load_inputs(a.alternatives, a.criteria)
        report = full_report(alts, crit, a.samples, a.seed, a.delta, a.verify_digests)
        emit_json(report, a.output, a.force, sources=[a.alternatives] + ([a.criteria] if a.criteria else []))
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(_cli())
