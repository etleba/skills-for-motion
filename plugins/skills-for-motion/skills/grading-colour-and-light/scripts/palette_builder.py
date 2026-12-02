#!/usr/bin/env python3
"""Build and check palettes whose roles have to survive motion, themes and colour-vision differences.

Modes (the spec's "mode"):
  tonal        a ramp at the lightness (OkLCh L) or tone (HCT) stops the uses need, with a chroma envelope
               fitted to the gamut: "max" (as much as the gamut allows at each stop), a constant target
               reduced only where the gamut cannot hold it, a fraction of the maximum, or an explicit list.
               Reports achieved chroma, where the gamut limited it, step evenness (deltaEOK between
               neighbours) and the WCAG and APCA contrast of the foreground/background pairs you name.
  material     tonal palettes from a seed colour in HCT and role colours by tone, for a Material-style host.
               The palette constants and role tones are inputs: the "material-2021" preset reproduces the
               TonalSpot scheme of the 2021 colour spec at standard contrast as material-color-utilities
               computes it (checked against a port); the 2025 spec changes chroma by mode and solves many
               tones from contrast targets, so for it give the host's own role table. Reports each role's
               achieved hue, chroma and tone and the contrast of each named pair, per mode.
  categorical  add candidate colours one at a time, keeping each only if it stays apart from every kept
               colour (deltaEOK) under normal vision and simulated protan, deutan and tritan vision, and
               meets a non-text contrast against the backgrounds; rejected colours say which pair failed.
  scale        a sequential or diverging scale from end (and centre) colours with N steps, checked for
               monotonic lightness, balanced arms, distinguishable neighbours under simulation, and the
               lightness of the centre of a diverging scale.
  elevation    surface colours by elevation: the Material 2 overlay (white at alpha (4.5 ln(dp+1) + 2) %),
               the Flutter Material 3 tint table (0, 1, 3, 6, 8, 12 dp -> 0, 5, 8, 11, 12, 14 % of the tint,
               interpolated and clamped), or discrete surface roles; with text contrast on each surface.

Usage:
  palette_builder.py spec.json [--output r.json [--force]] [--css palette.css]
  palette_builder.py --self-test
Requires numpy.
"""
from __future__ import annotations

import argparse
import itertools
import math
import sys

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, load_json, overall, to_hex, write_text

MATERIAL_2021 = {
    "palettes": {"primary": {"hue": 0, "chroma": 36}, "secondary": {"hue": 0, "chroma": 16},
                 "tertiary": {"hue": 60, "chroma": 24}, "neutral": {"hue": 0, "chroma": 6},
                 "neutral_variant": {"hue": 0, "chroma": 8}, "error": {"absolute_hue": 25, "chroma": 84}},
    "roles": {
        "light": {"primary": ["primary", 40], "onPrimary": ["primary", 100], "primaryContainer": ["primary", 90],
                  "onPrimaryContainer": ["primary", 30], "secondary": ["secondary", 40], "onSecondary": ["secondary", 100],
                  "secondaryContainer": ["secondary", 90], "onSecondaryContainer": ["secondary", 30],
                  "tertiary": ["tertiary", 40], "onTertiary": ["tertiary", 100], "tertiaryContainer": ["tertiary", 90],
                  "onTertiaryContainer": ["tertiary", 30], "error": ["error", 40], "onError": ["error", 100],
                  "errorContainer": ["error", 90], "onErrorContainer": ["error", 30], "surface": ["neutral", 98],
                  "onSurface": ["neutral", 10], "surfaceVariant": ["neutral_variant", 90],
                  "onSurfaceVariant": ["neutral_variant", 30], "outline": ["neutral_variant", 50],
                  "outlineVariant": ["neutral_variant", 80], "surfaceContainerLowest": ["neutral", 100],
                  "surfaceContainerLow": ["neutral", 96], "surfaceContainer": ["neutral", 94],
                  "surfaceContainerHigh": ["neutral", 92], "surfaceContainerHighest": ["neutral", 90],
                  "inverseSurface": ["neutral", 20], "inverseOnSurface": ["neutral", 95], "inversePrimary": ["primary", 80]},
        "dark": {"primary": ["primary", 80], "onPrimary": ["primary", 20], "primaryContainer": ["primary", 30],
                 "onPrimaryContainer": ["primary", 90], "secondary": ["secondary", 80], "onSecondary": ["secondary", 20],
                 "secondaryContainer": ["secondary", 30], "onSecondaryContainer": ["secondary", 90],
                 "tertiary": ["tertiary", 80], "onTertiary": ["tertiary", 20], "tertiaryContainer": ["tertiary", 30],
                 "onTertiaryContainer": ["tertiary", 90], "error": ["error", 80], "onError": ["error", 20],
                 "errorContainer": ["error", 30], "onErrorContainer": ["error", 90], "surface": ["neutral", 6],
                 "onSurface": ["neutral", 90], "surfaceVariant": ["neutral_variant", 30],
                 "onSurfaceVariant": ["neutral_variant", 80], "outline": ["neutral_variant", 60],
                 "outlineVariant": ["neutral_variant", 30], "surfaceContainerLowest": ["neutral", 4],
                 "surfaceContainerLow": ["neutral", 10], "surfaceContainer": ["neutral", 12],
                 "surfaceContainerHigh": ["neutral", 17], "surfaceContainerHighest": ["neutral", 22],
                 "inverseSurface": ["neutral", 90], "inverseOnSurface": ["neutral", 20], "inversePrimary": ["primary", 40]}},
    "pairs": [["onPrimary", "primary"], ["onPrimaryContainer", "primaryContainer"], ["onSecondary", "secondary"],
              ["onTertiary", "tertiary"], ["onError", "error"], ["onErrorContainer", "errorContainer"],
              ["onSurface", "surface"], ["onSurfaceVariant", "surfaceVariant"], ["onSurface", "surfaceContainerHighest"],
              ["inverseOnSurface", "inverseSurface"], ["outline", "surface"]],
}


def _srgb(colour):
    values, space, _ = cc.colour_from_spec(colour)
    return np.clip(cc.convert(values, space, "srgb"), 0, 1)


def contrast(fg, bg):
    """fg, bg: XYZ D65 (Y = 1). WCAG ratio from Y (equal to the sRGB formula for sRGB colours); APCA from the
    colours clipped to sRGB, since APCA-W3 is defined on sRGB values."""
    yf, yb = float(np.clip(fg[1], 0, 1)), float(np.clip(bg[1], 0, 1))
    srgb_f = np.clip(cc.from_xyz65(fg, "srgb"), 0, 1)
    srgb_b = np.clip(cc.from_xyz65(bg, "srgb"), 0, 1)
    return {"wcag": round((max(yf, yb) + 0.05) / (min(yf, yb) + 0.05), 2),
            "apca_lc": round(float(cc.apca_lc(srgb_f, srgb_b)), 1)}


def _max_chroma(l, h, space="srgb"):
    lo, hi = 0.0, 0.5
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if bool(cc.in_gamut(cc.convert([l, mid, h], "oklch", space), space)) else (lo, mid)
    return lo


def _format(values, space):
    values = np.clip(values, 0, 1)
    return to_hex(values) if space == "srgb" else f"color({space} " + " ".join(f"{v:.5f}" for v in values) + ")"


def tonal_mode(spec):
    model = spec.get("model", "oklch")
    if model not in ("oklch", "hct"):
        raise ValueError("model must be oklch or hct")
    if "seed" in spec:
        values, space, _ = cc.colour_from_spec(spec["seed"])
        seed_hue = cc.convert(values, space, "oklch")[2] if model == "oklch" else cc.srgb_to_hct(
            np.clip(cc.convert(values, space, "srgb"), 0, 1))[0]
    hue = finite(spec.get("hue", seed_hue if "seed" in spec else None), "hue")
    default = [0.98, 0.94, 0.88, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2] if model == "oklch" else \
              [99, 95, 90, 80, 70, 60, 50, 40, 30, 20, 10]
    stops = spec.get("stops") or default
    names = [str(n) for n in spec.get("names", stops)]
    if len(names) != len(stops):
        raise ValueError("names must match stops")
    envelope = spec.get("chroma", "max")
    gamut = "srgb" if model == "hct" else cc.space_name(spec.get("gamut", "srgb"))
    rows, xyz = [], []
    for i, (stop, name) in enumerate(zip(stops, names)):
        wanted = envelope[i] if isinstance(envelope, list) else envelope
        if model == "hct":
            target = 200.0 if wanted == "max" else finite(wanted, "chroma")
            rgb, reduced, lost = cc.hct_to_srgb(hue, target, finite(stop, "stop", 0, 100))
            achieved = cc.srgb_to_hct(rgb)
            rows.append({"name": name, "stop": stop, "colour": to_hex(rgb), "requested_chroma": target,
                         "achieved_hct": [round(float(v), 2) for v in achieved], "gamut_limited": bool(reduced),
                         "hue_unreachable": bool(lost)})
            xyz.append(cc.to_xyz65(np.round(rgb * 255) / 255, "srgb"))
            continue
        lightness = finite(stop, "stop", 0, 1)
        cmax = _max_chroma(lightness, hue, gamut)
        if wanted == "max":
            c = cmax
        elif isinstance(wanted, str) and wanted.endswith("%"):
            c = cmax * finite(float(wanted[:-1]), "chroma %", 0, 100) / 100
        else:
            c = finite(wanted, "chroma", 0)
        limited = c > cmax + 1e-9
        c = min(c, cmax)
        values = cc.convert([lightness, c, hue], "oklch", gamut)
        rows.append({"name": name, "stop": stop, "oklch": [round(lightness, 4), round(c, 4), round(hue, 2)],
                     "colour": _format(values, gamut), "max_chroma_here": round(cmax, 4), "gamut_limited": bool(limited)})
        xyz.append(cc.to_xyz65(np.clip(values, 0, 1), gamut))
    ok = cc.convert(np.array(xyz), "xyz-d65", "oklab")
    steps = np.linalg.norm(np.diff(ok, axis=0), axis=-1)
    result = {"model": model, "hue": round(hue, 3), "gamut": gamut, "stops": rows,
              "neighbour_steps_deltaEOK": [round(float(s), 4) for s in steps],
              "step_ratio_max_min": round(float(steps.max() / max(steps.min(), 1e-9)), 3) if len(steps) else None}
    findings = check_pairs(spec.get("pairs", []), dict(zip(names, xyz)), result)
    if any(r["gamut_limited"] for r in rows) and envelope != "max":
        findings.append(finding("WARN", "gamut-limited", "the gamut could not hold the requested chroma at some stops",
                                stops=[r["name"] for r in rows if r["gamut_limited"]]))
    return result, findings


def check_pairs(pairs, colours, result, label=""):
    findings, rows = [], []
    for pair in pairs:
        fg, bg = pair[0], pair[1]
        need = finite(pair[2], "pair minimum", 1, 21) if len(pair) > 2 else None
        if colours.get(fg) is None or colours.get(bg) is None:
            raise ValueError(f"pair {pair} names a colour that is not in the palette")
        c = contrast(colours[fg], colours[bg])
        rows.append({"fg": fg, "bg": bg, **c, "required": need})
        if need is not None and c["wcag"] < need:
            findings.append(finding("FAIL", "pair-contrast", f"{label}{fg} on {bg} is {c['wcag']}:1, below {need}:1"))
    result[f"{label}pairs" if label else "pairs"] = rows
    return findings


def material_mode(spec):
    preset = spec.get("preset")
    if preset not in (None, "material-2021"):
        raise ValueError("the only built-in preset is material-2021; give palettes and roles for other schemes")
    base = MATERIAL_2021 if preset else {}
    palettes_spec = spec.get("palettes", base.get("palettes"))
    roles_spec = spec.get("roles", base.get("roles"))
    pairs = spec.get("pairs", base.get("pairs", []))
    if not palettes_spec or not roles_spec:
        raise ValueError("give a preset, or palettes and roles")
    seed_rgb = _srgb(spec["seed"])
    seed_hct = cc.srgb_to_hct(seed_rgb)
    palettes = {}
    for name, p in palettes_spec.items():
        hue = finite(p["absolute_hue"], "absolute_hue") % 360 if "absolute_hue" in p else \
            (seed_hct[0] + finite(p.get("hue", 0), "hue")) % 360
        chroma = seed_hct[1] if p.get("chroma") == "seed" else finite(p.get("chroma"), "chroma", 0)
        palettes[name] = (hue, chroma)
    tone_table = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 99, 100]
    out = {"seed": to_hex(seed_rgb), "seed_hct": [round(float(v), 3) for v in seed_hct], "preset": preset,
           "palettes": {}, "modes": {}}
    for name, (hue, chroma) in palettes.items():
        rgb, _, _ = cc.hct_to_srgb(np.full(len(tone_table), hue), np.full(len(tone_table), chroma), np.array(tone_table, float))
        out["palettes"][name] = {"hue": round(hue, 3), "chroma": round(chroma, 3),
                                 "tones": {str(t): to_hex(c) for t, c in zip(tone_table, rgb)}}
    findings = []
    for mode, roles in roles_spec.items():
        names = list(roles)
        hues = np.array([palettes[roles[n][0]][0] for n in names])
        chromas = np.array([palettes[roles[n][0]][1] for n in names])
        tones = np.array([finite(roles[n][1], f"{mode}.{n} tone", 0, 100) for n in names])
        rgb, _, _ = cc.hct_to_srgb(hues, chromas, tones)
        rgb8 = np.round(rgb * 255) / 255
        achieved = cc.srgb_to_hct(rgb8)
        table = {n: {"colour": to_hex(c), "palette": roles[n][0], "tone": float(t),
                     "achieved_hct": [round(float(v), 2) for v in a]} for n, c, t, a in zip(names, rgb8, tones, achieved)}
        result = {"roles": table}
        findings += check_pairs([[p[0], p[1], p[2]] if len(p) > 2 else p for p in pairs],
                                {n: cc.to_xyz65(c, "srgb") for n, c in zip(names, rgb8)}, result)
        out["modes"][mode] = result
    out["note"] = ("Role tones and palette constants come from the scheme you name; check them against the host's "
                   "own output, since Material's 2021 and 2025 specs differ in chroma, hue rotation and solved tones.")
    return out, findings


VISIONS = ("normal", "protan", "deutan", "tritan")


def _views(srgb, model):
    out = {"normal": cc.convert(srgb, "srgb", "oklab")}
    for kind in VISIONS[1:]:
        out[kind] = cc.convert(cc.simulate_cvd(srgb, kind, model), "srgb", "oklab")
    return out


def categorical_mode(spec):
    candidates = spec.get("candidates") or []
    if len(candidates) < 2:
        raise ValueError("give at least two candidates, in the order you would like to keep them")
    min_distance = finite(spec.get("min_distance", 0.08), "min_distance", 0)
    min_contrast = finite(spec.get("min_contrast", 3.0), "min_contrast", 1, 21) if spec.get("min_contrast", 3.0) else None
    backgrounds = {str(b): _srgb(b) for b in spec.get("backgrounds", ["#ffffff"])}
    model = spec.get("cvd_model", "brettel")
    kept, rows = [], []
    for candidate in candidates:
        rgb = _srgb(candidate)
        views = _views(rgb[None, :], model)
        reasons = []
        if min_contrast:
            for name, bg in backgrounds.items():
                ratio = float(cc.wcag_ratio(rgb, bg))
                if ratio < min_contrast:
                    reasons.append(f"{ratio:.2f}:1 on {name}")
        for other in kept:
            for vision in VISIONS:
                d = float(cc.delta_eok(views[vision][0], other["views"][vision][0]))
                if d < min_distance:
                    reasons.append(f"{d:.3f} deltaEOK from {other['colour']} ({vision})")
        row = {"colour": candidate, "kept": not reasons, "reasons": reasons}
        rows.append(row)
        if not reasons:
            kept.append({"colour": candidate, "views": views})
    identifiers = spec.get("identifiers")
    kept_colours = [k["colour"] for k in kept]
    if identifiers:
        if len(identifiers) < len(kept_colours):
            raise ValueError("give a non-colour identifier for every kept colour")
        assignment = dict(zip(kept_colours, identifiers))
    else:
        assignment = None
    result = {"cvd_model": model, "min_distance": min_distance, "min_contrast": min_contrast, "decisions": rows,
              "kept": kept_colours, "identifiers": assignment}
    findings = []
    if not assignment:
        findings.append(finding("WARN", "no-identifiers", "categories rely on colour alone; give each a shape, letter, "
                                "pattern or position as well"))
    if len(kept_colours) < int(spec.get("needed", len(kept_colours))):
        findings.append(finding("FAIL", "too-few-categories", "fewer colours survive than the categories need",
                                kept=len(kept_colours), needed=int(spec["needed"])))
    return result, findings


def scale_mode(spec):
    from colour_interpolate import path
    kind = spec.get("kind", "sequential")
    steps = int(finite(spec.get("steps", 7), "steps", 3, 64))
    space = cc.space_name(spec.get("space", "oklab"))
    ends = [spec["from"], spec["centre"], spec["to"]] if kind == "diverging" else [spec["from"], spec["to"]]
    keys = []
    for i, colour in enumerate(ends):
        values, sp, alpha = cc.colour_from_spec(colour)
        keys.append({"t": i / (len(ends) - 1), "values": values, "space": sp, "alpha": alpha})
    values, _ = path(keys, space, spec.get("hue", "shorter"), True, None, np.linspace(0, 1, steps))
    srgb = cc.convert(values, space, "srgb")
    outside = int((~cc.in_gamut(srgb, "srgb")).sum())
    srgb = np.clip(srgb, 0, 1)
    views = _views(srgb, spec.get("cvd_model", "brettel"))
    lightness = views["normal"][:, 0]
    neighbour = {v: [round(float(d), 4) for d in np.linalg.norm(np.diff(views[v], axis=0), axis=-1)] for v in VISIONS}
    result = {"kind": kind, "space": space, "colours": [to_hex(c) for c in srgb],
              "oklab_lightness": [round(float(v), 4) for v in lightness], "neighbour_deltaEOK": neighbour,
              "out_of_gamut_before_clipping": outside}
    findings = []
    floor = finite(spec.get("min_neighbour_distance", 0.03), "min_neighbour_distance", 0)
    for vision, ds in neighbour.items():
        if min(ds) < floor:
            findings.append(finding("WARN", "neighbours-merge", f"neighbouring steps fall within {floor} deltaEOK ({vision})",
                                    smallest=min(ds)))
    diffs = np.diff(lightness)
    if kind == "sequential":
        if not (np.all(diffs > 0) or np.all(diffs < 0)):
            findings.append(finding("FAIL", "lightness-not-monotonic", "lightness does not change in one direction, so "
                                    "order cannot be read from it"))
    else:
        mid = steps // 2
        left, right = lightness[:mid + 1], lightness[mid:]
        centre_extreme = lightness[mid] >= lightness.max() - 1e-6 or lightness[mid] <= lightness.min() + 1e-6
        result["arm_lightness_ranges"] = [round(float(abs(left[-1] - left[0])), 4), round(float(abs(right[-1] - right[0])), 4)]
        if not centre_extreme:
            findings.append(finding("WARN", "centre-not-extreme", "the centre is neither the lightest nor the darkest step"))
        if abs(result["arm_lightness_ranges"][0] - result["arm_lightness_ranges"][1]) > 0.05:
            findings.append(finding("WARN", "unbalanced-arms", "the two arms cover different lightness ranges",
                                    ranges=result["arm_lightness_ranges"]))
        for vision in VISIONS[1:]:
            d = float(cc.delta_eok(views[vision][0], views[vision][-1]))
            if d < 0.1:
                findings.append(finding("WARN", "arms-confused", f"the two ends look alike under {vision} simulation",
                                        deltaEOK=round(d, 4)))
    if spec.get("background"):
        bg = _srgb(spec["background"])
        result["contrast_against_background"] = [round(float(cc.wcag_ratio(c, bg)), 2) for c in srgb]
    return result, findings


M3_TINT_TABLE = [(0, 0.0), (1, 0.05), (3, 0.08), (6, 0.11), (8, 0.12), (12, 0.14)]


def elevation_mode(spec):
    model = spec.get("model", "m2-overlay")
    surface = _srgb(spec.get("surface", "#121212"))
    text = _srgb(spec.get("text", "#ffffff"))
    rows = []
    if model == "roles":
        for name, colour in spec["roles"].items():
            rgb = _srgb(colour)
            rows.append({"name": name, "colour": to_hex(rgb), **contrast(cc.to_xyz65(text, "srgb"), cc.to_xyz65(rgb, "srgb"))})
    else:
        tint = _srgb(spec.get("overlay", "#ffffff") if model == "m2-overlay" else spec["tint"])
        for dp in spec.get("elevations", [0, 1, 2, 3, 4, 6, 8, 12, 16, 24]):
            dp = finite(dp, "elevation", 0)
            if model == "m2-overlay":
                alpha = 0.0 if dp == 0 else (4.5 * math.log(dp + 1) + 2) / 100
            elif model == "m3-tint-table":
                xs, ys = zip(*M3_TINT_TABLE)
                alpha = float(np.interp(dp, xs, ys))
            else:
                raise ValueError("model must be m2-overlay, m3-tint-table or roles")
            rgb = cc.composite_over(tint, alpha, surface)
            rows.append({"elevation_dp": dp, "alpha": round(alpha, 4), "colour": to_hex(rgb),
                         **contrast(cc.to_xyz65(text, "srgb"), cc.to_xyz65(rgb, "srgb"))})
    findings = []
    ok = cc.convert(np.array([_srgb(r["colour"]) for r in rows]), "srgb", "oklab")
    steps = np.linalg.norm(np.diff(ok, axis=0), axis=-1)
    close = [rows[i + 1].get("elevation_dp", rows[i + 1].get("name")) for i, d in enumerate(steps) if d < 0.005]
    if close:
        findings.append(finding("WARN", "levels-indistinct", "neighbouring levels are almost the same colour", at=close))
    need = spec.get("min_text_contrast")
    if need:
        low = [r for r in rows if r["wcag"] < finite(need, "min_text_contrast", 1, 21)]
        if low:
            findings.append(finding("FAIL", "text-contrast", "text falls below the required contrast on some surfaces",
                                    surfaces=[r.get("elevation_dp", r.get("name")) for r in low]))
    return {"model": model, "surfaces": rows}, findings


MODES = {"tonal": tonal_mode, "material": material_mode, "categorical": categorical_mode, "scale": scale_mode,
         "elevation": elevation_mode}


def analyse(spec):
    mode = spec.get("mode")
    if mode not in MODES:
        raise ValueError(f"mode must be one of {sorted(MODES)}")
    result, findings = MODES[mode](spec)
    return {"tool": "palette_builder", "mode": mode, **result, "findings": findings, "status": overall(findings)}


def css(report):
    """Custom properties for tonal stops or Material roles (dark roles under prefers-color-scheme)."""
    lines = []
    if report["mode"] == "tonal":
        lines.append(":root {")
        lines += [f"  --tone-{r['name'].replace('.', '_')}: {r['colour']};" for r in report["stops"]]
        lines.append("}")
    elif report["mode"] == "material":
        for mode, block in report["modes"].items():
            if mode == "dark":
                lines.append("@media (prefers-color-scheme: dark) {")
            lines.append(f"{'  ' if mode == 'dark' else ''}:root {{")
            for name, role in block["roles"].items():
                dashed = "".join("-" + c.lower() if c.isupper() else c for c in name)
                lines.append(f"{'    ' if mode == 'dark' else '  '}--md-{dashed}: {role['colour']};")
            lines.append(f"{'  ' if mode == 'dark' else ''}}}")
            if mode == "dark":
                lines.append("}")
    else:
        raise ValueError("CSS export covers tonal and material palettes")
    return "\n".join(lines) + "\n"


def _self_test():
    def near(a, b):
        return max(abs(int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) for i in (1, 3, 5)) <= 1

    blue = analyse({"mode": "tonal", "hue": 255, "names": ["50", "500", "900"], "stops": [0.97, 0.6, 0.25],
                    "pairs": [["900", "50", 4.5]]})
    assert blue["status"] == "PASS" and all(not s["gamut_limited"] for s in blue["stops"]), blue
    capped = analyse({"mode": "tonal", "hue": 145, "stops": [0.95, 0.5], "chroma": 0.3})
    assert capped["stops"][0]["gamut_limited"] and any(f["code"] == "gamut-limited" for f in capped["findings"])
    m = analyse({"mode": "material", "seed": "#6750a4", "preset": "material-2021"})
    light, dark = m["modes"]["light"]["roles"], m["modes"]["dark"]["roles"]
    expected = {"light": {"primary": "#65558f", "primaryContainer": "#e9ddff", "onPrimaryContainer": "#4d3d75",
                          "tertiary": "#7e5260", "surface": "#fdf7ff", "onSurface": "#1d1b20", "error": "#ba1a1a"},
                "dark": {"primary": "#cfbdfe", "onPrimary": "#36275d", "tertiary": "#efb8c8", "surface": "#141218",
                         "surfaceContainerHighest": "#36343a", "error": "#ffb4ab"}}
    for mode, roles in (("light", light), ("dark", dark)):
        for name, hexcode in expected[mode].items():
            assert near(roles[name]["colour"], hexcode), (mode, name, roles[name]["colour"], hexcode)
    cat = analyse({"mode": "categorical", "candidates": ["#d62728", "#2ca02c", "#1f77b4", "#ff7f0e", "#9467bd"],
                   "min_distance": 0.08, "min_contrast": 2.0, "identifiers": ["circle", "square", "triangle", "diamond"]})
    green = next(r for r in cat["decisions"] if r["colour"] == "#2ca02c")
    assert not green["kept"] and any("protan" in r or "deutan" in r for r in green["reasons"]), cat["decisions"]
    seq = analyse({"mode": "scale", "kind": "sequential", "from": "#f7fbff", "to": "#08306b", "steps": 7})
    assert not any(f["code"] == "lightness-not-monotonic" for f in seq["findings"])
    div = analyse({"mode": "scale", "kind": "diverging", "from": "#b2182b", "centre": "#f7f7f7", "to": "#2166ac", "steps": 9})
    assert not any(f["code"] in ("centre-not-extreme", "unbalanced-arms") for f in div["findings"]), div["findings"]
    m2 = analyse({"mode": "elevation", "model": "m2-overlay", "surface": "#121212", "elevations": [0, 1, 24]})
    assert m2["surfaces"][0]["colour"] == "#121212" and abs(m2["surfaces"][1]["alpha"] - 0.0512) < 1e-3
    assert abs(m2["surfaces"][2]["alpha"] - 0.1648) < 1e-3
    m3 = analyse({"mode": "elevation", "model": "m3-tint-table", "surface": "#141218", "tint": "#cfbdfe",
                  "elevations": [2, 20]})
    assert abs(m3["surfaces"][0]["alpha"] - 0.065) < 1e-9 and m3["surfaces"][1]["alpha"] == 0.14
    sheet = css(m)
    assert "--md-on-primary-container:" in sheet and "prefers-color-scheme: dark" in sheet
    return {"status": "PASS", "material_primary_light": light["primary"]["colour"], "categorical_kept": cat["kept"],
            "m2_alpha_24dp": m2["surfaces"][2]["alpha"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--css")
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
        if args.css:
            report["css"] = write_text(args.css, css(report), args.force, sources=[args.spec])
    except (ValueError, KeyError, TypeError, FileExistsError) as exc:
        emit_json({"tool": "palette_builder", "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.output, args.force, sources=[args.spec])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
