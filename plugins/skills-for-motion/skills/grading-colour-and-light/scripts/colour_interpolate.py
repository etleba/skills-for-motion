#!/usr/bin/env python3
"""Interpolate a colour transition through time in a chosen space and show what happens between the keys.

A transition is a list of keys (time and colour, optional alpha). Colours are '#rrggbb[aa]' (sRGB) or
{"space": name, "values": [..]} in any space this Skill knows (srgb, srgb-linear, display-p3, rec2020,
lab-d50, lab-d65, lch-d50, lch-d65, oklab, oklch, xyz-d65, acescg ...). The path is computed in
`space` with CSS Color 4 rules: hue interpolation shorter | longer | increasing | decreasing in polar
spaces, a hue taken from the other key when one key is achromatic, and premultiplied alpha by default.
Each segment's local progress is shaped by `easing` (a CSS keyword or cubic-bezier [x1, y1, x2, y2]).

For every sample it reports the colour in the output space, whether that space can show it (and the
mapped value when it cannot), Oklab lightness, chroma and hue, WCAG relative luminance, and contrast
against an optional background. For the whole path it reports lightness dips or bulges against the
straight line between the keys, intervals that pass near grey, total hue travel, step evenness and
the lowest contrast. `compare` runs the same keys through other spaces so the path can be chosen by
what it does, not by habit.

Usage:
  colour_interpolate.py spec.json [--output r.json [--force]]
  colour_interpolate.py --start "#ff0000" --end "#0000ff" [--space oklch] [--steps 9] [--hue shorter]
  colour_interpolate.py --self-test
Spec: {"keys": [{"t": 0, "colour": "#e63946"}, {"t": 1, "colour": "#1d3557"}], "space": "oklch",
       "hue": "shorter", "premultiplied": true, "easing": "ease-in-out", "samples": 17 | "times": [...],
       "output_space": "srgb", "gamut_method": "css4", "background": "#ffffff",
       "compare": ["srgb", "srgb-linear", "oklab"]}
Requires numpy.
"""
from __future__ import annotations

import argparse
import math
import sys

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, load_json, overall, to_hex

POLAR = {"oklch": 1e-4, "lch-d50": 1e-2, "lch-d65": 1e-2}


def _hue_delta(h0, h1, method):
    d = (h1 - h0) % 360.0
    if method == "shorter":
        return d - 360 if d > 180 else d
    if method == "longer":
        return d - 360 if 0 < d <= 180 else (d if d > 180 else 360.0 if d == 0 else d)
    if method == "increasing":
        return d
    if method == "decreasing":
        return d - 360 if d > 0 else 0.0
    raise ValueError("hue must be shorter, longer, increasing or decreasing")


def parse_keys(spec):
    keys = spec.get("keys")
    if keys is None and "start" in spec and "end" in spec:
        keys = [{"t": 0, "colour": spec["start"]}, {"t": 1, "colour": spec["end"]}]
    if not isinstance(keys, list) or len(keys) < 2:
        raise ValueError("give at least two keys, or start and end")
    out = []
    for i, key in enumerate(keys):
        values, space, alpha = cc.colour_from_spec(key.get("colour", key.get("color")))
        alpha = finite(key.get("alpha", alpha), f"keys[{i}].alpha", 0, 1)
        out.append({"t": finite(key.get("t", i), f"keys[{i}].t"), "values": values, "space": space, "alpha": alpha})
    times = [k["t"] for k in out]
    if any(b < a for a, b in zip(times, times[1:])):
        raise ValueError("key times must not decrease")
    if times[-1] == times[0]:
        raise ValueError("keys span no time")
    return out


def path(keys, space, hue="shorter", premultiplied=True, ease=None, times=None):
    """Sample the transition at the given times -> (array N x 3 in `space`, alpha N)."""
    ease = ease or cc.easing(None)
    coords = [cc.convert(k["values"], k["space"], space) for k in keys]
    alphas = [k["alpha"] for k in keys]
    eps = POLAR.get(space)
    samples, out_alpha = [], []
    for t in times:
        j = max(0, min(len(keys) - 2, int(np.searchsorted([k["t"] for k in keys], t, side="right")) - 1))
        t0, t1 = keys[j]["t"], keys[j + 1]["t"]
        u = 0.0 if t1 == t0 else ease((t - t0) / (t1 - t0))
        a0, a1 = alphas[j], alphas[j + 1]
        a = a0 + (a1 - a0) * u
        c0, c1 = coords[j].copy(), coords[j + 1].copy()
        if eps is not None:
            # An achromatic key has no meaningful hue: take the other key's, so the path does not swing.
            if c0[1] < eps:
                c0[2] = c1[2]
            if c1[1] < eps:
                c1[2] = c0[2]
            c1[2] = c0[2] + _hue_delta(c0[2], c1[2], hue)
            premult_axes = (0, 1)
        else:
            premult_axes = (0, 1, 2)
        if premultiplied and a > 0:
            for axis in premult_axes:
                c0[axis] *= a0
                c1[axis] *= a1
        value = c0 + (c1 - c0) * u
        if premultiplied and a > 0:
            for axis in premult_axes:
                value[axis] /= a
        if eps is not None:
            value[2] %= 360.0
        samples.append(value)
        out_alpha.append(a)
    return np.array(samples), np.array(out_alpha)


def _format(values, space):
    if space == "srgb":
        return to_hex(values)
    return f"color({space} " + " ".join(f"{v:.5f}" for v in values) + ")"


def describe(keys, space, spec, times):
    hue = spec.get("hue", "shorter")
    ease = cc.easing(spec.get("easing"))
    out_space = cc.space_name(spec.get("output_space", "srgb"))
    method = spec.get("gamut_method", "css4")
    values, alpha = path(keys, space, hue, bool(spec.get("premultiplied", True)), ease, times)
    ok = cc.convert(values, space, "oklch")
    rows, outside = [], 0
    for t, v, a, lch in zip(times, values, alpha, ok):
        out = cc.convert(v, space, out_space)
        fits = bool(cc.in_gamut(out, out_space)) if out_space in cc.RGB_SPACES else True
        row = {"t": round(float(t), 6), "alpha": round(float(a), 6),
               "oklch": [round(float(lch[0]), 5), round(float(lch[1]), 5), round(float(lch[2]), 3)],
               "colour": _format(out, out_space), "in_gamut": fits}
        if not fits:
            outside += 1
            mapped, note = cc.gamut_map(lch, out_space, method)
            row["mapped"] = _format(np.clip(cc.convert(mapped, "oklch", out_space), 0, 1), out_space)
            row["mapping"] = note
            out = cc.convert(mapped, "oklch", out_space)
        # Relative luminance is CIE Y (white = 1); for sRGB it equals the WCAG formula.
        y = float(np.clip(cc.to_xyz65(out, out_space)[1], 0, 1))
        row["relative_luminance"] = round(y, 5)
        rows.append((row, y, np.clip(cc.convert(out, out_space, "srgb"), 0, 1)))
    report = {"space": space, "hue": hue if space in POLAR else None, "output_space": out_space,
              "samples": [r[0] for r in rows], "out_of_gamut_samples": outside}
    # The reference is the same keys and easing interpolated in Oklab, whose L is straight in progress, so
    # easing alone never shows up as a dip.
    line_l = path(keys, "oklab", "shorter", bool(spec.get("premultiplied", True)), ease, times)[0][:, 0]
    report["diagnostics"] = diagnose(keys, ok, line_l, times, [r[1] for r in rows], [r[2] for r in rows], spec, alpha)
    return report


def diagnose(keys, ok, line_l, times, ys, srgb, spec, alphas):
    """Lightness against the straight line between keys, near-grey passages, hue travel, step evenness."""
    key_ok = np.array([cc.convert(k["values"], k["space"], "oklch") for k in keys])
    dl = ok[:, 0] - line_l
    min_key_c = float(key_ok[:, 1].min())
    grey = [float(t) for t, c in zip(times, ok[:, 1]) if min_key_c > 0.04 and c < 0.25 * min_key_c]
    travel = float(np.abs(((np.diff(ok[:, 2]) + 180) % 360) - 180)[ok[1:, 1] > 1e-3].sum()) if len(ok) > 1 else 0.0
    lab = cc.from_polar(ok)
    steps = np.linalg.norm(np.diff(lab, axis=0), axis=-1)
    moving = steps[steps > 1e-9]
    out = {"lightness_dip_below_line": round(max(0.0, float(-dl.min())), 5),
           "lightness_bulge_above_line": round(max(0.0, float(dl.max())), 5),
           "near_grey_times": grey, "hue_travel_degrees": round(travel, 2),
           "step_deltaEOK_max": round(float(steps.max()), 5) if len(steps) else 0.0,
           "step_unevenness": round(float(moving.max() / moving.min()), 3) if len(moving) else 1.0}
    if spec.get("background"):
        values, space, _ = cc.colour_from_spec(spec["background"])
        bg_y = float(np.clip(cc.to_xyz65(values, space)[1], 0, 1))
        bg = np.clip(cc.convert(values, space, "srgb"), 0, 1)
        # Translucent samples are composited over the background first (source-over in encoded sRGB).
        shown = [cc.composite_over(s, a, bg) if a < 1 else s for s, a in zip(srgb, alphas)]
        ratios = [(max(y if a >= 1 else float(cc.relative_luminance(s)), bg_y) + 0.05)
                  / (min(y if a >= 1 else float(cc.relative_luminance(s)), bg_y) + 0.05)
                  for y, s, a in zip(ys, shown, alphas)]
        lcs = [float(cc.apca_lc(s, bg)) for s in shown]  # APCA here is computed on sRGB-clipped values
        worst = int(np.argmin(ratios))
        out["contrast_against_background"] = {"min_wcag_ratio": round(ratios[worst], 3), "at_t": float(times[worst]),
                                              "min_abs_apca_lc": round(min(abs(v) for v in lcs), 1)}
    return out


def sample_times(spec, keys):
    if spec.get("times") is not None:
        times = [finite(t, "times[]") for t in spec["times"]]
        if not times:
            raise ValueError("times is empty")
        return np.array(times)
    n = int(spec.get("samples", spec.get("steps", 17)))
    if not 2 <= n <= 4096:
        raise ValueError("samples must be 2..4096")
    return np.linspace(keys[0]["t"], keys[-1]["t"], n)


def analyse(spec):
    keys = parse_keys(spec)
    space = cc.space_name(spec.get("space", "oklch"))
    times = sample_times(spec, keys)
    report = {"tool": "colour_interpolate", **describe(keys, space, spec, times)}
    findings = []
    d = report["diagnostics"]
    if report["out_of_gamut_samples"]:
        findings.append(finding("WARN", "out-of-gamut", f"{report['out_of_gamut_samples']} samples fall outside "
                                f"{report['output_space']}; mapped values are given", method=spec.get("gamut_method", "css4")))
    if d["near_grey_times"]:
        findings.append(finding("WARN", "near-grey-passage", "the path loses most of its chroma between the keys",
                                times=d["near_grey_times"]))
    max_dip = finite(spec.get("max_lightness_dip", 0.05), "max_lightness_dip", 0)
    if d["lightness_dip_below_line"] > max_dip or d["lightness_bulge_above_line"] > max_dip:
        findings.append(finding("WARN", "lightness-detour", "lightness leaves the straight line between the keys",
                                dip=d["lightness_dip_below_line"], bulge=d["lightness_bulge_above_line"], allowed=max_dip))
    if "contrast_against_background" in d and spec.get("min_contrast") is not None:
        need = finite(spec["min_contrast"], "min_contrast", 1, 21)
        got = d["contrast_against_background"]["min_wcag_ratio"]
        if got < need:
            findings.append(finding("FAIL", "contrast-interval", "contrast drops below the required ratio during the path",
                                    min_ratio=got, at_t=d["contrast_against_background"]["at_t"], required=need))
    if spec.get("compare"):
        report["comparison"] = {}
        for other in spec["compare"]:
            other = cc.space_name(other)
            r = describe(keys, other, spec, times)
            report["comparison"][other] = {"out_of_gamut_samples": r["out_of_gamut_samples"], **r["diagnostics"],
                                           "midpoint": r["samples"][len(times) // 2]["colour"]}
    report["findings"] = findings
    report["status"] = overall(findings)
    report["note"] = "Path diagnostics describe the interpolation itself; judge the rendered transition at speed."
    return report


def _self_test():
    two = {"start": "#ff0000", "end": "#0000ff", "samples": 3}
    srgb = analyse({**two, "space": "srgb"})
    linear = analyse({**two, "space": "srgb-linear"})
    assert srgb["samples"][1]["colour"] == "#800080" and linear["samples"][1]["colour"] == "#bc00bc", \
        (srgb["samples"][1], linear["samples"][1])
    assert any(f["code"] == "lightness-detour" for f in srgb["findings"])
    keys = [{"t": 0, "colour": {"space": "oklch", "values": [0.7, 0.1, 350]}},
            {"t": 1, "colour": {"space": "oklch", "values": [0.7, 0.1, 10]}}]
    short = analyse({"keys": keys, "space": "oklch", "hue": "shorter", "samples": 9})
    long = analyse({"keys": keys, "space": "oklch", "hue": "longer", "samples": 9})
    assert abs(short["diagnostics"]["hue_travel_degrees"] - 20) < 0.5, short["diagnostics"]
    assert abs(long["diagnostics"]["hue_travel_degrees"] - 340) < 0.5, long["diagnostics"]
    grey_key = analyse({"start": "#ffffff", "end": "#3050ff", "space": "oklch", "samples": 9})
    assert grey_key["diagnostics"]["hue_travel_degrees"] < 1.0, grey_key["diagnostics"]
    vivid = analyse({"start": "#00ff00", "end": "#ff00ff", "space": "oklch", "hue": "longer", "samples": 21})
    assert vivid["out_of_gamut_samples"] > 0 and all("mapped" in s for s in vivid["samples"] if not s["in_gamut"])
    fade = analyse({"start": "#000000", "end": "#ffffff", "space": "oklab", "background": "#ffffff",
                    "min_contrast": 4.5, "samples": 11})
    fail = [f for f in fade["findings"] if f["code"] == "contrast-interval"]
    assert fail and fail[0]["details"]["at_t"] == 1.0, fade["findings"]
    premult = analyse({"keys": [{"t": 0, "colour": "#ff000000"}, {"t": 1, "colour": "#0000ff"}],
                       "space": "srgb", "samples": 3})
    assert premult["samples"][1]["colour"] == "#0000ff" and premult["samples"][1]["alpha"] == 0.5, premult["samples"][1]
    eased = analyse({"start": "#000000", "end": "#ffffff", "space": "oklab", "easing": "ease-in-out",
                     "times": [0.25, 0.5]})
    quarter, half = (s["oklch"][0] for s in eased["samples"])
    assert quarter < 0.2 and abs(half - 0.5) < 1e-3, eased["samples"]  # ease-in-out is ~0.13 at a quarter
    assert eased["diagnostics"]["lightness_dip_below_line"] < 1e-6, eased["diagnostics"]
    try:
        analyse({"keys": [{"t": 1, "colour": "#000"}, {"t": 0, "colour": "#fff"}]})
        raise AssertionError("decreasing times accepted")
    except ValueError:
        pass
    return {"status": "PASS", "srgb_mid": srgb["samples"][1]["colour"], "linear_mid": linear["samples"][1]["colour"],
            "hue_travel_short_long": [short["diagnostics"]["hue_travel_degrees"], long["diagnostics"]["hue_travel_degrees"]]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--space", default="oklch")
    parser.add_argument("--hue", default="shorter", choices=["shorter", "longer", "increasing", "decreasing"])
    parser.add_argument("--steps", type=int, default=9)
    parser.add_argument("--background")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    try:
        if args.spec:
            spec = load_json(args.spec)
        elif args.start and args.end:
            spec = {"start": args.start, "end": args.end, "space": args.space, "hue": args.hue, "samples": args.steps}
            if args.background:
                spec["background"] = args.background
        else:
            parser.error("give a spec JSON, or --start and --end")
        report = analyse(spec)
    except (ValueError, KeyError, TypeError) as exc:
        emit_json({"tool": "colour_interpolate", "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.output, args.force, sources=[args.spec])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
