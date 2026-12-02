#!/usr/bin/env python3
"""Check badge colours: text contrast (WCAG 2.x ratio and APCA Lc), state-colour contrast against each
theme background, and whether state colours stay distinguishable for colour-vision deficiencies.

Spec (JSON):
  {"backgrounds": {"light": "#ffffff", "dark": "#0d1117"},
   "pairs": [{"name": "value text", "fg": "#ffffff", "bg": "#2da44e", "fg_alpha": 1.0,
              "size_px": 11, "bold": false, "role": "text"}],          role: text | non-text
   "states": {"pass": "#2da44e", "fail": "#cf222e", "pending": "#bf8700"},
   "state_min_distance": 0.1}

- WCAG ratio: (L1 + 0.05) / (L2 + 0.05) on sRGB decoded with the 0.04045 threshold; text needs
  4.5:1, or 3:1 when large (24 px, or 18.66 px bold); non-text marks that carry meaning need 3:1.
- APCA: APCA-W3 0.0.98G-4g Lc, signed (positive = dark on light). Reported, not graded: its
  size/weight lookup is a separate judgement, and it is not a WCAG 2 conformance test.
- Colour-vision deficiency: Machado et al. (2009) severity-1.0 matrices for protanopia,
  deuteranopia and tritanopia, applied in linear sRGB; state pairs are compared by OKLab distance
  and by luminance difference. A small OKLab distance means the pair needs a second cue
  (shape, icon, label, position); the default 0.1 threshold is a working heuristic for small marks.
Semi-transparent foregrounds are composited over their background before any measurement.

Usage:
  badge_colour_check.py spec.json [--output r.json [--force]]
  badge_colour_check.py --self-test
"""
from __future__ import annotations

import argparse
import itertools
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finding, finite, load_json, overall, parse_colour  # noqa: E402

MACHADO = {
    "protanopia": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deuteranopia": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritanopia": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def _decode(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _encode(v):
    v = min(1.0, max(0.0, v))
    return 255.0 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)


def composite(fg, bg, alpha):
    return tuple(alpha * f + (1 - alpha) * b for f, b in zip(fg, bg))


def luminance(rgb):
    r, g, b = (_decode(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag_ratio(fg, bg):
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def apca_lc(text, background):
    """APCA-W3 0.0.98G-4g contrast, Lc. Positive for dark text on a light background."""
    def y(rgb):
        r, g, b = (c / 255.0 for c in rgb)
        value = 0.2126729 * r ** 2.4 + 0.7151522 * g ** 2.4 + 0.0721750 * b ** 2.4
        return value if value > 0.022 else value + (0.022 - value) ** 1.414
    yt, yb = y(text), y(background)
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:
        sapc = (yb ** 0.56 - yt ** 0.57) * 1.14
        return 0.0 if sapc < 0.1 else (sapc - 0.027) * 100
    sapc = (yb ** 0.65 - yt ** 0.62) * 1.14
    return 0.0 if sapc > -0.1 else (sapc + 0.027) * 100


def simulate(rgb, kind):
    lin = [_decode(c) for c in rgb]
    out = [sum(m * v for m, v in zip(row, lin)) for row in MACHADO[kind]]
    return tuple(_encode(v) for v in out)


def oklab(rgb):
    r, g, b = (_decode(c) for c in rgb)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def check(spec):
    findings, pairs = [], []
    for pair in spec.get("pairs", []):
        fg, bg = parse_colour(pair["fg"]), parse_colour(pair["bg"])
        alpha = finite(pair.get("fg_alpha", 1.0), "fg_alpha", 0, 1)
        shown = composite(fg, bg, alpha)
        ratio = wcag_ratio(shown, bg)
        role = pair.get("role", "text")
        size = finite(pair.get("size_px", 11), "size_px", minimum=1)
        large = size >= 24 or (pair.get("bold") and size >= 18.66)
        needed = 3.0 if role == "non-text" or large else 4.5
        row = {"name": pair.get("name"), "shown_fg": "#%02x%02x%02x" % tuple(round(c) for c in shown), "bg": pair["bg"],
               "wcag_ratio": round(ratio, 2), "wcag_needed": needed, "apca_lc": round(apca_lc(shown, bg), 1)}
        pairs.append(row)
        if ratio < needed:
            findings.append(finding("FAIL", "contrast", f"{row['name']}: {ratio:.2f}:1 is below {needed}:1", pair=row["name"]))
    states = {k: parse_colour(v) for k, v in spec.get("states", {}).items()}
    themes = {}
    for theme, background in spec.get("backgrounds", {}).items():
        bg = parse_colour(background)
        rows = {}
        for name, colour in states.items():
            ratio = wcag_ratio(colour, bg)
            rows[name] = round(ratio, 2)
            if ratio < 3.0:
                findings.append(finding("WARN", "state-vs-background",
                                        f"{name} is {ratio:.2f}:1 against the {theme} background; a coloured mark needs 3:1 or an outline",
                                        theme=theme, state=name))
        themes[theme] = rows
    threshold = finite(spec.get("state_min_distance", 0.1), "state_min_distance", minimum=0)
    vision = {}
    for kind in ("normal",) + tuple(MACHADO):
        seen = {k: (v if kind == "normal" else simulate(v, kind)) for k, v in states.items()}
        rows = []
        for a, b in itertools.combinations(sorted(seen), 2):
            la, lb = oklab(seen[a]), oklab(seen[b])
            distance = math.dist(la, lb)
            rows.append({"pair": [a, b], "oklab_distance": round(distance, 4),
                         "luminance_difference": round(abs(luminance(seen[a]) - luminance(seen[b])), 4)})
            if distance < threshold:
                findings.append(finding("WARN", "states-confusable",
                                        f"{a} and {b} are close under {kind} vision; add a non-colour cue",
                                        vision=kind, distance=round(distance, 4)))
        vision[kind] = rows
    return {"tool": "badge_colour_check", "pairs": pairs, "state_contrast_by_theme": themes, "state_distinction": vision,
            "findings": findings, "status": overall(findings),
            "notes": ["APCA Lc is reported for judgement, not graded", "CVD simulation is a model; it does not replace redundant cues"]}


def _self_test():
    assert abs(wcag_ratio((0, 0, 0), (255, 255, 255)) - 21.0) < 1e-9
    assert abs(apca_lc((0, 0, 0), (255, 255, 255)) - 106.04) < 0.05, apca_lc((0, 0, 0), (255, 255, 255))
    assert abs(apca_lc((255, 255, 255), (0, 0, 0)) + 107.88) < 0.05, apca_lc((255, 255, 255), (0, 0, 0))
    for matrix in MACHADO.values():
        assert all(abs(sum(row) - 1.0) < 1e-5 for row in matrix)
    white = oklab((255, 255, 255))
    assert abs(white[0] - 1.0) < 1e-4 and abs(white[1]) < 1e-4
    spec = {"backgrounds": {"light": "#ffffff", "dark": "#0d1117"},
            "pairs": [{"name": "value", "fg": "#ffffff", "bg": "#2da44e"},
                      {"name": "label", "fg": "#ffffff", "bg": "#555555"},
                      {"name": "faint", "fg": "#ffffff", "bg": "#555555", "fg_alpha": 0.4}],
            "states": {"pass": "#2da44e", "fail": "#cf222e"}}
    result = check(spec)
    codes = [(f["code"], f.get("details", {}).get("pair") or f.get("details", {}).get("vision")) for f in result["findings"]]
    assert ("contrast", "faint") in codes and ("contrast", "label") not in codes, codes
    assert any(c == "states-confusable" and v == "deuteranopia" for c, v in codes), codes
    assert not any(c == "states-confusable" and v == "normal" for c, v in codes)
    return {"status": "PASS", "pass_vs_fail_deutan": [r for r in result["state_distinction"]["deuteranopia"]][0],
            "value_text_ratio": result["pairs"][0]["wcag_ratio"]}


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
    result = check(load_json(args.spec))
    emit_json(result, args.output, args.force, sources=[args.spec])
    return 1 if result["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
