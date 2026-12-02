#!/usr/bin/env python3
"""Measure colour difference through a timed sequence: step to step, against a reference, and per second.

Samples are timed colours: '#rrggbb' (sRGB), {"space": name, "values": [..]} in any space this Skill
knows, or the older {"lab": [L, a, b]} with the reference white named once in "lab_white" (D65 by
default; CSS lab() values are D50). Choose the metric for the question:
  2000       CIEDE2000 (Sharma, Wu and Dalal 2005), the usual choice for small differences in CIELAB;
  94         CIE94, graphic-arts weights, asymmetric (the earlier sample is the reference);
  76         CIE76, plain Euclidean CIELAB, simple and comparable with older work;
  ok         Euclidean Oklab (L on 0..1); CSS Color 4 takes 0.02 as a just-noticeable step;
  cam16-ucs  Euclidean CAM16-UCS under stated viewing conditions, for appearance-level comparisons.
CIELAB metrics use D65 CIELAB unless "lab_white" says D50. No metric is a universal visibility threshold:
size, surround, time on screen and the viewer change what is noticed.

Reported: each step and its rate per second, the difference from a reference colour when one is given,
total path length, the largest step and rate and where they occur. maximum_step and maximum_rate_per_s
are your own limits; crossing one is a FAIL of that authored limit, nothing more.

Usage:
  deltae_sequence.py spec.json [--output r.json [--force]]
  deltae_sequence.py --self-test
Spec: {"samples": [{"t": 0, "colour": "#3a86ff"}, {"t": 0.5, "colour": "#4d8cff"}], "metric": "2000",
       "reference": "#3a86ff", "maximum_step": 2.0, "maximum_rate_per_s": 12,
       "viewing": {"adapting_luminance": 16, "background_y": 20, "surround": "average"}}
Requires numpy.
"""
from __future__ import annotations

import argparse
import sys

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, load_json, overall

METRICS = ("2000", "94", "76", "ok", "cam16-ucs")


def to_coordinates(colours, metric, lab_white, viewing):
    """Convert XYZ (D65, Y = 1) to the coordinates the metric needs."""
    xyz = np.array(colours)
    if metric in ("2000", "94", "76"):
        return cc.convert(xyz, "xyz-d65", "lab-d50" if lab_white == "D50" else "lab-d65")
    if metric == "ok":
        return cc.convert(xyz, "xyz-d65", "oklab")
    vc = cc.ViewingConditions(adapting_luminance=finite(viewing.get("adapting_luminance", 64 / np.pi * 0.2),
                                                        "viewing.adapting_luminance", 0.0001),
                              background_y=finite(viewing.get("background_y", 20), "viewing.background_y", 0.1, 100),
                              surround=viewing.get("surround", "average"))
    cam = cc.cam16_forward(xyz * 100, vc)
    return cc.cam16_ucs(cam["J"], cam["M"], cam["h"])


def difference(a, b, metric):
    if metric == "2000":
        return cc.delta_e2000(a, b)
    if metric == "94":
        return cc.delta_e94(a, b)
    return np.linalg.norm(np.asarray(a) - np.asarray(b), axis=-1)


def sample_xyz(sample, index, lab_white):
    if "lab" in sample:
        lab = np.asarray([finite(v, f"samples[{index}].lab") for v in sample["lab"]])
        if lab.shape != (3,):
            raise ValueError("Lab samples need three values")
        return cc.to_xyz65(lab, "lab-d50" if lab_white == "D50" else "lab-d65")
    values, space, _ = cc.colour_from_spec(sample.get("colour", sample.get("color")))
    return cc.to_xyz65(values, space)


def analyse(spec):
    raw = spec.get("samples")
    if not isinstance(raw, list) or len(raw) < 2:
        raise ValueError("give at least two samples")
    metric = str(spec.get("metric", "2000")).lower()
    if metric not in METRICS:
        raise ValueError(f"metric must be one of {METRICS}")
    lab_white = str(spec.get("lab_white", "D65")).upper()
    if lab_white not in ("D65", "D50"):
        raise ValueError("lab_white must be D65 or D50")
    times = [finite(s.get("t", i), f"samples[{i}].t") for i, s in enumerate(raw)]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("sample times must strictly increase")
    viewing = spec.get("viewing", {})
    coords = to_coordinates([sample_xyz(s, i, lab_white) for i, s in enumerate(raw)], metric, lab_white, viewing)
    steps = difference(coords[:-1], coords[1:], metric)
    rates = steps / np.diff(times)
    rows = [{"t": times[0]}]
    for i in range(1, len(raw)):
        rows.append({"t": times[i], "step": round(float(steps[i - 1]), 4), "rate_per_s": round(float(rates[i - 1]), 4)})
    if spec.get("reference") is not None:
        values, space, _ = cc.colour_from_spec(spec["reference"])
        ref = to_coordinates([cc.to_xyz65(values, space)], metric, lab_white, viewing)[0]
        for row, c in zip(rows, coords):
            row["from_reference"] = round(float(difference(ref, c, metric)), 4)
    findings = []
    largest = int(np.argmax(steps))
    fastest = int(np.argmax(rates))
    for key, values, label in (("maximum_step", steps, "step"), ("maximum_rate_per_s", rates, "rate per second")):
        if spec.get(key) is not None:
            limit = finite(spec[key], key, 0)
            over = [rows[i + 1]["t"] for i, v in enumerate(values) if v > limit]
            if over:
                findings.append(finding("FAIL", key.replace("_", "-"), f"{label} exceeds the authored limit {limit}",
                                        at=over, limit=limit))
    return {"tool": "deltae_sequence", "metric": metric, "lab_white": lab_white if metric in ("2000", "94", "76") else None,
            "samples": rows, "path_length": round(float(steps.sum()), 4),
            "largest_step": {"value": round(float(steps[largest]), 4), "at": times[largest + 1]},
            "fastest_change": {"rate_per_s": round(float(rates[fastest]), 4), "at": times[fastest + 1]},
            "findings": findings, "status": overall(findings),
            "note": "A colour-difference number is a diagnostic; whether a change is seen depends on size, surround and time."}


def _self_test():
    legacy = analyse({"samples": [{"t": 0, "lab": [50, 20, 10]}, {"t": 1, "lab": [55, 25, 12]}, {"t": 2, "lab": [70, 5, -10]}],
                      "metric": "76", "maximum_step": 20})
    assert abs(legacy["samples"][1]["step"] - (25 + 25 + 4) ** 0.5) < 1e-3 and legacy["status"] == "FAIL", legacy
    sharma = analyse({"samples": [{"t": 0, "lab": [50.0, 2.6772, -79.7751]}, {"t": 1, "lab": [50.0, 0.0, -82.7485]}],
                      "metric": "2000"})
    assert abs(sharma["samples"][1]["step"] - 2.0425) < 1e-3, sharma
    ok = analyse({"samples": [{"t": 0, "colour": "#808080"}, {"t": 0.1, "colour": "#858585"}], "metric": "ok",
                  "reference": "#808080", "maximum_rate_per_s": 0.1})
    assert ok["status"] == "FAIL" and ok["samples"][1]["rate_per_s"] > 0.1 and ok["samples"][0]["from_reference"] == 0
    cam = analyse({"samples": [{"t": 0, "colour": "#3a86ff"}, {"t": 1, "colour": "#3a86ff"}], "metric": "cam16-ucs"})
    assert cam["path_length"] == 0.0
    for bad in ({"samples": [{"t": 0, "colour": "#000"}]}, {"samples": [{"t": 1, "colour": "#000"}, {"t": 1, "colour": "#fff"}]},
                {"samples": [{"t": 0, "colour": "#000"}, {"t": 1, "colour": "#fff"}], "maximum_step": -1}):
        try:
            analyse(bad)
            raise AssertionError(f"accepted {bad}")
        except ValueError:
            pass
    return {"status": "PASS", "cie76_step": legacy["samples"][1]["step"], "ciede2000_sharma_pair": sharma["samples"][1]["step"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.spec:
        parser.error("give a spec JSON or --self-test")
    try:
        report = analyse(load_json(args.spec))
    except (ValueError, KeyError, TypeError) as exc:
        emit_json({"tool": "deltae_sequence", "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.output, args.force, sources=[args.spec])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
