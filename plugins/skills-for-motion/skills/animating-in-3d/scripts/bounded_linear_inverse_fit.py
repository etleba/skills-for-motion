#!/usr/bin/env python3
"""Fit bounded scene parameters to decomposed weighted linearised objectives by coordinate descent."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


def finite(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def parse_parameters(raw):
    if not isinstance(raw, dict) or not raw:
        raise ValueError("parameters must be a non-empty object")
    params = {}
    for name, spec in raw.items():
        if not isinstance(spec, dict): raise ValueError(f"parameter {name} must be an object")
        low = finite(spec.get("min"), f"{name}.min")
        high = finite(spec.get("max"), f"{name}.max")
        value = finite(spec.get("initial"), f"{name}.initial")
        if high < low or not low <= value <= high:
            raise ValueError(f"parameter {name} has invalid bounds/initial value")
        prior = finite(spec.get("prior", value), f"{name}.prior")
        regularization = finite(spec.get("regularization", 0), f"{name}.regularization")
        if regularization < 0:
            raise ValueError(f"{name}.regularization must be non-negative")
        params[str(name)] = {"min": low, "max": high, "value": value,
                             "prior": prior, "regularization": regularization}
    return params


def parse_terms(raw, names):
    if not isinstance(raw, list) or not raw:
        raise ValueError("terms must be a non-empty array")
    terms = []
    for i, term in enumerate(raw):
        if not isinstance(term, dict) or not isinstance(term.get("coefficients"), dict):
            raise ValueError(f"terms[{i}] needs coefficients")
        coeff = {str(name): finite(value, f"terms[{i}].{name}") for name, value in term["coefficients"].items()}
        unknown = set(coeff) - set(names)
        if unknown: raise ValueError(f"terms[{i}] has unknown parameters {sorted(unknown)}")
        weight = finite(term.get("weight", 1), f"terms[{i}].weight")
        if weight < 0: raise ValueError("term weights must be non-negative")
        terms.append({"name": str(term.get("name", i)), "coefficients": coeff,
                      "bias": finite(term.get("bias", 0), f"terms[{i}].bias"),
                      "target": finite(term.get("target"), f"terms[{i}].target"),
                      "weight": weight})
    return terms


def prediction(term, values):
    return term["bias"] + sum(coef * values[name] for name, coef in term["coefficients"].items())


def total_loss(terms, params):
    values = {name: data["value"] for name, data in params.items()}
    data_loss = sum(term["weight"] * (prediction(term, values) - term["target"]) ** 2 for term in terms)
    regularization = sum(data["regularization"] * (data["value"] - data["prior"]) ** 2 for data in params.values())
    return data_loss + regularization


def fit(spec):
    params = parse_parameters(spec.get("parameters"))
    terms = parse_terms(spec.get("terms"), params)
    iterations_value = finite(spec.get("iterations", 100), "iterations")
    if not iterations_value.is_integer():
        raise ValueError("iterations must be an integer")
    iterations = int(iterations_value)
    tolerance = finite(spec.get("tolerance", 1e-8), "tolerance")
    if iterations < 1 or tolerance < 0:
        raise ValueError("iterations/tolerance invalid")
    history = [total_loss(terms, params)]
    for _ in range(iterations):
        largest_change = 0.0
        for name, data in params.items():
            a_total = data["regularization"]
            b_total = -data["regularization"] * data["prior"]
            values = {key: row["value"] for key, row in params.items()}
            for term in terms:
                coefficient = term["coefficients"].get(name, 0.0)
                if coefficient == 0 or term["weight"] == 0:
                    continue
                residual_without = term["bias"] - term["target"] + sum(
                    coef * values[key] for key, coef in term["coefficients"].items() if key != name)
                a_total += term["weight"] * coefficient * coefficient
                b_total += term["weight"] * coefficient * residual_without
            if a_total > 0:
                candidate = max(data["min"], min(data["max"], -b_total / a_total))
                largest_change = max(largest_change, abs(candidate - data["value"]))
                data["value"] = candidate
        history.append(total_loss(terms, params))
        if largest_change <= tolerance:
            break
    values = {name: data["value"] for name, data in params.items()}
    term_report = []
    for term in terms:
        predicted = prediction(term, values)
        residual = predicted - term["target"]
        term_report.append({"name": term["name"], "prediction": predicted,
                            "target": term["target"], "residual": residual,
                            "weighted_loss": term["weight"] * residual * residual})
    return {
        "parameters": {name: data["value"] for name, data in params.items()},
        "terms": term_report,
        "loss_history": history,
        "iterations_run": len(history) - 1,
        "interpretation_boundary": "This solves only the declared linearised objective. Visibility changes, nonlinear rendering, contact and ambiguous scene explanations require an appropriate forward model and held-out validation."
    }


def self_test():
    result = fit({"parameters": {"x": {"initial": 0, "min": -10, "max": 10},
                                  "y": {"initial": 0, "min": -10, "max": 10}},
                  "terms": [{"name": "sum", "coefficients": {"x": 1, "y": 1}, "target": 3},
                            {"name": "x", "coefficients": {"x": 1}, "target": 1}]})
    assert abs(result["parameters"]["x"] - 1) < 1e-6
    assert abs(result["parameters"]["y"] - 2) < 1e-6
    return {"status": "PASS", "parameters": result["parameters"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON inverse-fit specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else fit(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
