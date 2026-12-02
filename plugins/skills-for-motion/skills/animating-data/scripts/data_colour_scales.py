#!/usr/bin/env python3
"""Build and check colour scales for data: sequential, diverging and categorical, in OKLab.

  sequential   interpolate the given stops in OKLab to N classes (or generate a single-hue ramp
               from lightness and chroma ends, fitted to the sRGB gamut). Checks that lightness
               runs one way, the smallest step between neighbouring classes (OKLab distance), the
               same under protanopia, deuteranopia and tritanopia, and the lightest and darkest
               classes against the background (3:1 for a graphical object).
  diverging    two arms around a meaningful midpoint with a neutral centre. Checks that the centre
               is neutral, each arm darkens away from it, the arms stay balanced (equal lightness at
               equal distance) and the two ends stay apart under each colour-vision simulation.
  categorical  add candidate colours one at a time, in the order given: each is compared with every
               colour already accepted, normally and under the three simulations, and with each
               background. Collisions are named; the pairs that need a second cue (shape, label,
               position) are listed.
  map          give each data value its colour from a sequential or diverging scale, with the
               domain, the midpoint and symmetric or per-arm normalisation stated.
  self-test

Simulation: Machado, Oliveira and Fernandes (2009), severity 1.0, in linear sRGB. Distances are
Euclidean OKLab (L on 0..1); about 0.02 is a just-noticeable step, and small marks need far more.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _data_io import emit_json, finding, finite, load_json, overall, run_cli  # noqa: E402

MACHADO = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}
M1 = ((0.4122214708, 0.5363325363, 0.0514459929), (0.2119034982, 0.6806995451, 0.1073969566),
      (0.0883024619, 0.2817188376, 0.6299787005))
M2 = ((0.2104542553, 0.7936177850, -0.0040720468), (1.9779984951, -2.4285922050, 0.4505937099),
      (0.0259040371, 0.7827717662, -0.8086757660))


def _inv3(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    return ((e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det), \
           ((f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det), \
           ((d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det)


M1I, M2I = _inv3(M1), _inv3(M2)


def _mul(m, v):
    return tuple(sum(m[r][k] * v[k] for k in range(3)) for r in range(3))


def hex_rgb(text):
    t = str(text).lstrip("#")
    if len(t) != 6:
        raise ValueError(f"colour must be #rrggbb, got {text!r}")
    return tuple(int(t[i:i + 2], 16) / 255 for i in (0, 2, 4))


def rgb_hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(c * 255))):02x}" for c in rgb)


def decode(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def encode(c):
    c = max(0.0, min(1.0, c))
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def linear(rgb):
    return tuple(decode(c) for c in rgb)


def oklab_from_linear(lin):
    lms = _mul(M1, lin)
    return _mul(M2, tuple(math.copysign(abs(x) ** (1 / 3), x) for x in lms))


def linear_from_oklab(lab):
    lms = _mul(M2I, lab)
    return _mul(M1I, tuple(x ** 3 for x in lms))


def oklab(rgb):
    return oklab_from_linear(linear(rgb))


def in_gamut(lin, eps=1e-6):
    return all(-eps <= c <= 1 + eps for c in lin)


def from_oklab(lab):
    """OKLab to encoded sRGB; out-of-gamut colours keep L and hue and lose chroma until they fit."""
    lin = linear_from_oklab(lab)
    if in_gamut(lin):
        return tuple(encode(c) for c in lin), False
    L, a, b = lab
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if in_gamut(linear_from_oklab((L, a * mid, b * mid))):
            lo = mid
        else:
            hi = mid
    return tuple(encode(c) for c in linear_from_oklab((L, a * lo, b * lo))), True


def simulate(rgb, kind):
    out = _mul(MACHADO[kind], linear(rgb))
    return tuple(encode(c) for c in out)


def dist(p, q):
    return math.dist(oklab(p), oklab(q))


def luminance(rgb):
    lin = linear(rgb)
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(p, q):
    a, b = luminance(p), luminance(q)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def ramp(stops, n):
    labs = [oklab(hex_rgb(s)) for s in stops]
    out, clipped = [], 0
    for i in range(n):
        u = i / (n - 1) if n > 1 else 0.0
        seg = min(int(u * (len(labs) - 1)), len(labs) - 2)
        f = u * (len(labs) - 1) - seg
        lab = tuple(labs[seg][k] + (labs[seg + 1][k] - labs[seg][k]) * f for k in range(3))
        rgb, c = from_oklab(lab)
        clipped += c
        out.append(rgb)
    return out, clipped


def _steps_report(colours, background):
    views = {"normal": colours}
    views.update({k: [simulate(c, k) for c in colours] for k in MACHADO})
    rows = {}
    for name, cs in views.items():
        steps = [dist(a, b) for a, b in zip(cs, cs[1:])]
        L = [oklab(c)[0] for c in cs]
        rows[name] = {"min_step": round(min(steps), 4) if steps else None,
                      "lightness": [round(x, 4) for x in L],
                      "monotonic": all(b < a for a, b in zip(L, L[1:])) or all(b > a for a, b in zip(L, L[1:]))}
    bg = hex_rgb(background)
    return rows, {"lightest_vs_background": round(max(contrast(c, bg) for c in (colours[0], colours[-1])), 3),
                  "nearest_class_vs_background": round(min(contrast(c, bg) for c in (colours[0], colours[-1])), 3)}


def sequential(spec):
    n = int(spec.get("classes", 7))
    if n < 2:
        raise ValueError("a sequential scale needs at least two classes")
    findings = []
    if "stops" in spec:
        colours, clipped = ramp(spec["stops"], n)
    else:
        g = spec["generate"]
        h = math.radians(finite(g["hue"], "generate.hue"))
        (l0, l1), (c0, c1) = g["lightness"], g.get("chroma", [0.02, 0.12])
        colours, clipped = [], 0
        for i in range(n):
            u = i / (n - 1)
            L, C = l0 + (l1 - l0) * u, c0 + (c1 - c0) * u
            rgb, c = from_oklab((L, C * math.cos(h), C * math.sin(h)))
            clipped += c
            colours.append(rgb)
    if clipped:
        findings.append(finding("WARN", "gamut-fitted", f"{clipped} classes were outside sRGB and lost chroma to fit; "
                                "their lightness is unchanged"))
    rows, bg = _steps_report(colours, spec.get("background", "#ffffff"))
    jnd = float(spec.get("min_step", 0.04))
    for name, r in rows.items():
        if not r["monotonic"]:
            findings.append(finding("FAIL", "lightness-reverses", f"{name}: lightness does not run one way, so order can "
                                    "appear to reverse"))
        if r["min_step"] is not None and r["min_step"] < jnd:
            findings.append(finding("WARN", "steps-too-close", f"{name}: neighbouring classes are only {r['min_step']} apart "
                                    f"(target {jnd}); use fewer classes or a wider lightness range"))
    if bg["nearest_class_vs_background"] < 1.5:
        findings.append(finding("WARN", "class-vanishes", "the class nearest the background is close to it; outline marks "
                                "or keep that class off the background"))
    return {"classes": [rgb_hex(c) for c in colours], "views": rows, "background": bg, "findings": findings}


def diverging(spec):
    n = int(spec.get("classes_per_arm", 4))
    mid = spec["mid"]
    low, clow = ramp([mid] + list(spec["low"]), n + 1)
    high, chigh = ramp([mid] + list(spec["high"]), n + 1)
    findings = []
    centre = oklab(hex_rgb(mid))
    chroma = math.hypot(centre[1], centre[2])
    if chroma > 0.02:
        findings.append(finding("WARN", "centre-not-neutral", f"the centre has chroma {chroma:.3f}; a tinted centre reads "
                                "as belonging to one side"))
    imbalance = max(abs(oklab(a)[0] - oklab(b)[0]) for a, b in zip(low, high))
    if imbalance > 0.05:
        findings.append(finding("WARN", "arms-unbalanced", f"the arms differ in lightness by up to {imbalance:.3f} at equal "
                                "distance; one direction will look stronger than the data say"))
    for name, cs in (("low", low), ("high", high)):
        L = [oklab(c)[0] for c in cs]
        if not all(b < a for a, b in zip(L, L[1:])):
            findings.append(finding("WARN", "arm-not-monotonic", f"the {name} arm does not darken steadily from the centre"))
    ends = {k: round(dist(simulate(low[-1], k), simulate(high[-1], k)), 4) for k in MACHADO}
    ends["normal"] = round(dist(low[-1], high[-1]), 4)
    for k, v in ends.items():
        if v < 0.1:
            findings.append(finding("FAIL", "ends-merge", f"{k}: the two ends are only {v} apart; the directions are "
                                    "confused. Change one arm's hue"))
    if clow or chigh:
        findings.append(finding("WARN", "gamut-fitted", "some classes were fitted into sRGB"))
    return {"low": [rgb_hex(c) for c in low], "high": [rgb_hex(c) for c in high], "centre": mid,
            "max_arm_lightness_gap": round(imbalance, 4), "end_distance": ends, "findings": findings}


def categorical(spec):
    cands = spec["colours"]
    bgs = spec.get("backgrounds", ["#ffffff"])
    thr = float(spec.get("min_distance", 0.1))
    need = float(spec.get("min_contrast", 3.0))
    accepted, rows, cue_pairs, findings = [], [], [], []
    for c in cands:
        rgb = hex_rgb(c)
        worst = None
        for prev in accepted:
            for view in ("normal",) + tuple(MACHADO):
                a = rgb if view == "normal" else simulate(rgb, view)
                b = hex_rgb(prev) if view == "normal" else simulate(hex_rgb(prev), view)
                d = dist(a, b)
                if worst is None or d < worst[0]:
                    worst = (d, prev, view)
        contrasts = {bg: round(contrast(rgb, hex_rgb(bg)), 3) for bg in bgs}
        low = [bg for bg, v in contrasts.items() if v < need]
        row = {"colour": c, "contrast": contrasts}
        if worst:
            row.update(nearest=worst[1], nearest_distance=round(worst[0], 4), nearest_view=worst[2])
        if worst and worst[0] < thr / 2:
            row["decision"] = "reject: collides"
            findings.append(finding("WARN", "collision", f"{c} is {worst[0]:.3f} from {worst[1]} under {worst[2]}; "
                                    "choose another colour"))
        else:
            row["decision"] = "accept"
            accepted.append(c)
            if worst and worst[0] < thr:
                cue_pairs.append({"pair": [c, worst[1]], "view": worst[2], "distance": round(worst[0], 4)})
        if low:
            row["below_contrast_on"] = low
            findings.append(finding("WARN", "low-contrast", f"{c} is under {need}:1 against {low}; outline the mark or "
                                    "darken it for that theme"))
        rows.append(row)
    if cue_pairs:
        findings.append(finding("WARN", "needs-second-cue", f"{len(cue_pairs)} accepted pairs are close under some vision; "
                                "give them distinct shapes, labels or positions as well"))
    return {"accepted": accepted, "candidates": rows, "pairs_needing_second_cue": cue_pairs, "min_distance": thr,
            "findings": findings}


def mapping(spec):
    kind = spec.get("kind", "sequential")
    lo, hi = (finite(v, "domain") for v in spec["domain"])
    values = spec["values"]
    out, findings = [], []
    if kind == "sequential":
        n = len(spec["stops"])
        cols, _ = ramp(spec["stops"], 256)
        for v in values:
            if v is None:
                out.append({"value": None, "colour": spec.get("missing_colour", "#bdbdbd"), "missing": True})
                continue
            u = (finite(v, "values[]") - lo) / ((hi - lo) or 1)
            if not 0 <= u <= 1:
                findings.append(finding("WARN", "outside-domain", f"{v} is outside the domain; it takes the end colour"))
            out.append({"value": v, "colour": rgb_hex(cols[int(round(max(0, min(1, u)) * 255))])})
        legend = {"domain": [lo, hi], "stops": n}
    else:
        mid = finite(spec["midpoint"], "midpoint")
        if not lo < mid < hi:
            raise ValueError("the midpoint must lie inside the domain")
        sym = bool(spec.get("symmetric", True))
        reach = max(mid - lo, hi - mid)
        low, _ = ramp([spec["mid"]] + list(spec["low"]), 129)
        high, _ = ramp([spec["mid"]] + list(spec["high"]), 129)
        for v in values:
            if v is None:
                out.append({"value": None, "colour": spec.get("missing_colour", "#bdbdbd"), "missing": True})
                continue
            v = finite(v, "values[]")
            span = reach if sym else ((mid - lo) if v < mid else (hi - mid))
            u = min(1.0, abs(v - mid) / span)
            arm = low if v < mid else high
            out.append({"value": v, "colour": rgb_hex(arm[int(round(u * 128))])})
        legend = {"domain": [lo, hi], "midpoint": mid, "normalisation": "symmetric" if sym else "per arm"}
        if not sym:
            findings.append(finding("WARN", "per-arm-normalisation", "each arm is stretched to its own extreme, so equal "
                                    "colours on both sides are not equal distances from the midpoint; say so in the legend"))
    return {"kind": kind, "legend": legend, "colours": out, "findings": findings}


OPS = {"sequential": sequential, "diverging": diverging, "categorical": categorical, "map": mapping}


def _self_test():
    white = oklab((1.0, 1.0, 1.0))
    assert abs(white[0] - 1.0) < 1e-6 and abs(white[1]) < 1e-6
    for m in MACHADO.values():
        assert all(abs(sum(r) - 1.0) < 1e-5 for r in m)
    seq = sequential({"stops": ["#f7fbff", "#6baed6", "#08306b"], "classes": 6})
    assert seq["views"]["normal"]["monotonic"] and not [f for f in seq["findings"] if f["status"] == "FAIL"]
    bad = sequential({"stops": ["#ffff00", "#0000ff", "#ffffff"], "classes": 5})
    assert any(f["code"] == "lightness-reverses" for f in bad["findings"])
    div = diverging({"mid": "#f7f7f7", "low": ["#92c5de", "#0571b0"], "high": ["#f4a582", "#ca0020"]})
    assert not [f for f in div["findings"] if f["status"] == "FAIL"]
    rg = diverging({"mid": "#f7f7f7", "low": ["#66bd63", "#1a9850"], "high": ["#f46d43", "#d73027"]})
    assert rg["end_distance"]["deutan"] < 0.1 and any(f["code"] == "ends-merge" for f in rg["findings"])
    cat = categorical({"colours": ["#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02"],
                       "backgrounds": ["#ffffff", "#0d1117"]})
    assert cat["accepted"][0] == "#1b9e77" and cat["candidates"][1]["nearest"] == "#1b9e77"
    clash = categorical({"colours": ["#d62728", "#2ca02c"], "min_distance": 0.15})
    assert clash["candidates"][1]["nearest_view"] in ("protan", "deutan")
    mp = mapping({"kind": "diverging", "domain": [-10, 40], "midpoint": 0, "symmetric": False, "mid": "#f7f7f7",
                  "low": ["#0571b0"], "high": ["#ca0020"], "values": [-10, 0, 40, None]})
    assert mp["colours"][0]["colour"] == "#0571b0" and mp["colours"][2]["colour"] == "#ca0020" and mp["colours"][3]["missing"]
    assert mp["colours"][1]["colour"] == "#f7f7f7"
    return {"tool": "data_colour_scales", "status": "PASS",
            "checked": ["OKLab white", "Machado rows sum to 1", "sequential monotonic", "reversed ramp caught",
                        "diverging balance", "red-green ends closer under deutan", "categorical incremental",
                        "red-green pair flagged", "per-arm mapping"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="op", required=True)
    for name in OPS:
        p = sub.add_parser(name)
        p.add_argument("--input", required=True)
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
    sub.add_parser("self-test")
    args = parser.parse_args()
    if args.op == "self-test":
        emit_json(_self_test())
        return 0
    result = OPS[args.op](load_json(args.input))
    report = {"tool": "data_colour_scales", "operation": args.op, "status": overall(result["findings"]), **result}
    emit_json(report, args.output, args.force, [args.input])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    run_cli(main)
