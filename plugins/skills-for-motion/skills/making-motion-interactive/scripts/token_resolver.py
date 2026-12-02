#!/usr/bin/env python3
"""Resolve motion and appearance tokens per context and check what they resolve to: references and units, text contrast on composited colours, colour interpolation, colour-vision confusion, composite translation and parameter migration.

Modes: resolve (aliases through theme, density and reduced-motion overrides, with missing, cyclic and mismatched bindings reported and units
normalised to px and ms), contrast (WCAG ratio and signed APCA Lc for each foreground/background pair in each context, alpha composited),
interpolate (the lowest contrast and the hue drift along a colour transition in sRGB, linear light or OKLab), cvd (Machado 2009 simulation of
protan, deutan and tritan vision and the state pairs that become confusable), translate (shadow, transition, typography and linear-gradient
composites to CSS or SwiftUI with every dropped field listed) and migrate (an old-to-new token mapping applied to found uses, with the reverse
mapping and the cases that need a behaviour check rather than a text swap).
"""
from __future__ import annotations

import math
import re
import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst
from _schema_check import require_valid, validate

TOOL = "token_resolver"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """Input: {"mode": "resolve" | "contrast" | "interpolate" | "cvd" | "translate" | "migrate", "tokens": {...}, "contexts": {...}, "context": ["dark", "reduced-motion"], ...}
tokens   {"color.surface": {"type": "color", "value": "#ffffff"}, "color.text": {"type": "color", "value": "{color.ink}"}, "motion.fast": {"type": "duration", "value": "120ms"}}
contexts {"dark": {"color.surface": "#121212"}, "reduced-motion": {"motion.fast": "0ms"}}   (context entries are token name -> replacement value)
contrast     {"pairs": [{"id": "body", "fg": "color.text", "bg": "color.surface", "min_wcag": 4.5, "min_apca": 60}], "check_contexts": [[], ["dark"]], "backdrop": "#ffffff"}
interpolate  {"from": {"fg": "#fff", "bg": "#0645ad"}, "to": {"fg": "#0645ad", "bg": "#fff"}, "space": "srgb" | "linear" | "oklab", "steps": 33, "min_wcag": 3}
cvd          {"colors": {"error": "#d1242f", "warning": "#bf8700", "success": "#1a7f37"}, "min_distance": 0.04}
translate    {"target": "css" | "swiftui", "composite": {"type": "shadow" | "transition" | "typography" | "gradient", "value": ...}}
migrate      {"mapping": {"old.name": {"to": "new.name", "scale": 0.001, "behaviour_change": false}}, "uses": [{"file": "a.css", "line": 3, "token": "old.name", "text": "..."}]}
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""

REF = re.compile(r"^\{([^{}]+)\}$")


# ---------------- colour maths
def parse_color(text):
    t = str(text).strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3,8})", t)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) not in (6, 8):
            raise ValueError(f"bad hex colour {text!r}")
        r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
        a = int(h[6:8], 16) / 255.0 if len(h) == 8 else 1.0
        return (r, g, b, a)
    m = re.fullmatch(r"rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:\s*[,/]\s*([\d.]+%?))?\s*\)", t)
    if m:
        a = 1.0
        if m.group(4):
            a = float(m.group(4)[:-1]) / 100.0 if m.group(4).endswith("%") else float(m.group(4))
        return (float(m.group(1)) / 255.0, float(m.group(2)) / 255.0, float(m.group(3)) / 255.0, a)
    named = {"white": (1, 1, 1, 1), "black": (0, 0, 0, 1), "transparent": (0, 0, 0, 0)}
    if t in named:
        return tuple(float(v) for v in named[t])
    raise ValueError(f"cannot parse colour {text!r}; use #rgb, #rrggbb, #rrggbbaa or rgb()/rgba()")


def to_hex(rgb):
    return "#" + "".join(f"{int(round(min(1, max(0, c)) * 255)):02x}" for c in rgb[:3])


def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def lin_to_srgb(c):
    c = min(1.0, max(0.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def composite(top, bottom):
    """Source-over of a colour with alpha onto an opaque colour, in encoded sRGB (as browsers blend)."""
    a = top[3]
    return tuple(top[i] * a + bottom[i] * (1 - a) for i in range(3)) + (1.0,)


def rel_luminance(rgb):
    r, g, b = (srgb_to_lin(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag_ratio(fg, bg):
    l1, l2 = rel_luminance(fg), rel_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def apca_lc(fg, bg):
    """APCA-W3 0.0.98G-4g. Positive Lc is dark text on a light background; negative is light text on a dark one."""
    def y(c):
        return 0.2126729 * (c[0] ** 2.4) + 0.7151522 * (c[1] ** 2.4) + 0.0721750 * (c[2] ** 2.4)
    yt, yb = y(fg), y(bg)
    thr, clamp = 0.022, 1.414
    yt = yt if yt > thr else yt + (thr - yt) ** clamp
    yb = yb if yb > thr else yb + (thr - yb) ** clamp
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:
        s = (yb ** 0.56 - yt ** 0.57) * 1.14
        return 0.0 if s < 0.1 else (s - 0.027) * 100.0
    s = (yb ** 0.65 - yt ** 0.62) * 1.14
    return 0.0 if s > -0.1 else (s + 0.027) * 100.0


def srgb_to_oklab(rgb):
    r, g, b = (srgb_to_lin(c) for c in rgb[:3])
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def oklab_to_srgb(lab):
    L, a, b = lab
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return (lin_to_srgb(r), lin_to_srgb(g), lin_to_srgb(bl), 1.0)


def oklab_distance(c1, c2):
    a, b = srgb_to_oklab(c1), srgb_to_oklab(c2)
    return math.dist(a, b)


MACHADO = {"protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
           "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
           "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900))}


def simulate_cvd(rgb, kind):
    lin = [srgb_to_lin(c) for c in rgb[:3]]
    m = MACHADO[kind]
    out = [sum(m[i][j] * lin[j] for j in range(3)) for i in range(3)]
    return tuple(lin_to_srgb(v) for v in out) + (1.0,)


# ---------------- token resolution
def _unit_value(token_type, value, rem_px):
    if token_type == "dimension":
        m = re.fullmatch(r"\s*(-?[\d.]+)\s*(px|rem|em|pt)?\s*", str(value))
        if not m:
            raise ValueError(f"cannot read dimension {value!r}")
        v, u = float(m.group(1)), m.group(2) or "px"
        return v * (rem_px if u in ("rem", "em") else (96 / 72 if u == "pt" else 1.0)), "px"
    if token_type == "duration":
        m = re.fullmatch(r"\s*(-?[\d.]+)\s*(ms|s)?\s*", str(value))
        if not m:
            raise ValueError(f"cannot read duration {value!r}")
        v, u = float(m.group(1)), m.group(2) or "ms"
        return v * (1000.0 if u == "s" else 1.0), "ms"
    return value, None


def resolve_tokens(spec, context=None):
    tokens = spec.get("tokens") or {}
    contexts = spec.get("contexts") or {}
    chosen = context if context is not None else (spec.get("context") or [])
    rem_px = num(spec.get("rem_px", 16), "rem_px", exclusive_min=0)
    for c in chosen:
        if c not in contexts:
            raise ValueError(f"context {c!r} is not defined")
    findings, resolved, used_overrides = [], {}, set()

    def raw(name):
        val, src = tokens[name].get("value"), "base"
        for c in chosen:
            if name in contexts[c]:
                val, src = contexts[c][name], c
                used_overrides.add((c, name))
        return val, src

    def resolve(name, stack):
        if name in resolved:
            return resolved[name]
        if name not in tokens:
            findings.append(finding("FAIL", "missing-token", f"reference to undefined token {name!r}", chain=stack))
            return None
        if name in stack:
            findings.append(finding("FAIL", "cyclic-reference", "tokens refer to each other in a loop", chain=stack + [name]))
            return None
        val, src = raw(name)
        typ = tokens[name].get("type")
        chain = [name]
        if isinstance(val, str) and REF.match(val):
            target = REF.match(val).group(1)
            inner = resolve(target, stack + [name])
            if inner is None:
                return None
            if typ and inner["type"] and typ != inner["type"]:
                findings.append(finding("FAIL", "type-mismatch", f"{name} is a {typ} but refers to {target}, a {inner['type']}", token=name, target=target))
            out = dict(inner, chain=chain + inner["chain"], source=src if src != "base" else inner["source"])
            out["type"] = typ or inner["type"]
            resolved[name] = out
            return out
        try:
            norm, unit = _unit_value(typ, val, rem_px)
        except ValueError as exc:
            findings.append(finding("FAIL", "unreadable-value", f"{name}: {exc}", token=name))
            return None
        out = {"type": typ, "value": val, "normalised": norm, "unit": unit, "chain": chain, "source": src}
        resolved[name] = out
        return out

    for name in tokens:
        resolve(name, [])
    for c in chosen:
        for name in contexts[c]:
            if name not in tokens:
                findings.append(finding("WARN", "override-of-undefined-token", f"context {c} overrides {name!r}, which is not a token"))
    unused = [(c, n) for c, ov in contexts.items() for n in ov if c in chosen and (c, n) not in used_overrides and n in tokens]
    return resolved, findings


def mode_resolve(d):
    resolved, findings = resolve_tokens(d)
    units = {}
    for n, r in resolved.items():
        if r["unit"]:
            units.setdefault(r["type"], set()).add(r["unit"])
    # indirection that enables no variation: an alias nobody overrides and used by one token
    contexts = d.get("contexts") or {}
    overridden = {n for c in contexts.values() for n in c}
    refcount = {}
    for n, t in (d.get("tokens") or {}).items():
        v = t.get("value")
        if isinstance(v, str) and REF.match(v):
            refcount[REF.match(v).group(1)] = refcount.get(REF.match(v).group(1), 0) + 1
    thin = sorted(n for n, c in refcount.items() if c == 1 and n not in overridden and (d.get("tokens") or {}).get(n, {}).get("role") != "primitive")
    if thin and d.get("report_indirection", False):
        findings.append(finding("WARN", "indirection-without-variation", "these tokens are referenced once and never overridden; fold them into their user unless a variation is planned", tokens=thin))
    return {"mode": "resolve", "context": d.get("context") or [], "resolved": resolved, "findings": findings}


def _lookup(resolved, ref, backdrop=None):
    if isinstance(ref, str) and ref in resolved:
        return parse_color(resolved[ref]["value"])
    return parse_color(ref)


def mode_contrast(d):
    findings, rows = [], []
    for ctx in d.get("check_contexts") or [[]]:
        resolved, fnd = resolve_tokens(d, ctx)
        findings += fnd
        backdrop = parse_color(d.get("backdrop", "#ffffff"))
        for p in d.get("pairs") or []:
            bg = _lookup(resolved, p["bg"])
            bg = composite(bg, backdrop) if bg[3] < 1 else bg
            fg = _lookup(resolved, p["fg"])
            fg_c = composite(fg, bg) if fg[3] < 1 else fg
            ratio, lc = wcag_ratio(fg_c, bg), apca_lc(fg_c, bg)
            row = {"id": p.get("id"), "context": ctx, "fg": to_hex(fg_c), "bg": to_hex(bg), "wcag_ratio": round(ratio, 3), "apca_lc": round(lc, 2)}
            if p.get("min_wcag") is not None and ratio < num(p["min_wcag"], "min_wcag"):
                findings.append(finding("FAIL", "wcag-contrast", f"{p.get('id')} in {ctx or 'base'} is {ratio:.2f}:1, below {p['min_wcag']}:1; change the foreground or the surface", pair=p.get("id"), context=ctx, ratio=round(ratio, 3)))
                row["wcag_pass"] = False
            elif p.get("min_wcag") is not None:
                row["wcag_pass"] = True
            if p.get("min_apca") is not None and abs(lc) < num(p["min_apca"], "min_apca"):
                findings.append(finding("WARN", "apca-contrast", f"{p.get('id')} in {ctx or 'base'} has Lc {lc:+.1f}, below {p['min_apca']}; APCA is polarity-sensitive, so judge each theme separately (version 0.0.98G-4g)", pair=p.get("id"), context=ctx, lc=round(lc, 2)))
            rows.append(row)
    return {"mode": "contrast", "apca_version": "0.0.98G-4g", "rows": rows, "findings": findings,
            "note": "Ratios are for colours blended in encoded sRGB, as browsers blend. Check every state and every theme that ships, and the interpolated frames between them."}


def _lerp(a, b, t):
    return a + (b - a) * t


def _mix(c1, c2, t, space):
    if space == "srgb":
        return tuple(_lerp(c1[i], c2[i], t) for i in range(3)) + (1.0,)
    if space == "linear":
        return tuple(lin_to_srgb(_lerp(srgb_to_lin(c1[i]), srgb_to_lin(c2[i]), t)) for i in range(3)) + (1.0,)
    if space == "oklab":
        a, b = srgb_to_oklab(c1), srgb_to_oklab(c2)
        return oklab_to_srgb(tuple(_lerp(a[i], b[i], t) for i in range(3)))
    raise ValueError("space must be srgb, linear or oklab")


def mode_interpolate(d):
    fa, fb = d["from"], d["to"]
    space = d.get("space", "srgb")
    steps = int(num(d.get("steps", 33), "steps", minimum=3))
    min_w = num(d.get("min_wcag", 3.0), "min_wcag", exclusive_min=1)
    f0, b0, f1, b1 = (parse_color(x) for x in (fa["fg"], fa["bg"], fb["fg"], fb["bg"]))
    rows, lowest = [], None
    for i in range(steps):
        t = i / (steps - 1)
        fg, bg = _mix(f0, f1, t, space), _mix(b0, b1, t, space)
        r = wcag_ratio(fg, bg)
        row = {"t": round(t, 4), "fg": to_hex(fg), "bg": to_hex(bg), "wcag_ratio": round(r, 3)}
        rows.append(row)
        if lowest is None or r < lowest["wcag_ratio"]:
            lowest = row
    labs = [srgb_to_oklab(parse_color(r["bg"])) for r in rows]
    hues = [math.degrees(math.atan2(l[2], l[1])) % 360 for l in labs if math.hypot(l[1], l[2]) > 0.02]
    drift = (max(hues) - min(hues)) if len(hues) >= 2 else 0.0
    if drift > 180:
        drift = 360 - drift
    findings = []
    if lowest["wcag_ratio"] < min_w:
        findings.append(finding("FAIL", "transition-contrast-dip", f"text contrast falls to {lowest['wcag_ratio']:.2f}:1 at t={lowest['t']} while the colours change ({lowest['fg']} on {lowest['bg']}); change the foreground earlier or later than the surface, or stage the change so text is hidden or held where it dips", lowest=lowest))
    if drift > 25:
        findings.append(finding("WARN", "hue-drift", f"the surface hue shifts by about {drift:.0f} degrees along the ramp; compare OKLab or choose waypoints if the middle reads as a different colour"))
    return {"mode": "interpolate", "space": space, "lowest_contrast": lowest, "surface_hue_range_deg": drift, "samples": rows[:: max(1, steps // 11)], "findings": findings}


def mode_cvd(d):
    colors = {k: parse_color(v) for k, v in (d.get("colors") or {}).items()}
    if len(colors) < 2:
        raise ValueError("colors needs at least two entries")
    mind = num(d.get("min_distance", 0.04), "min_distance", exclusive_min=0)
    names = sorted(colors)
    findings, table = [], {}
    for kind in ("normal", "protan", "deutan", "tritan"):
        sim = {n: (colors[n] if kind == "normal" else simulate_cvd(colors[n], kind)) for n in names}
        pairs = {}
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                dist = oklab_distance(sim[a], sim[b])
                pairs[f"{a} / {b}"] = round(dist, 4)
                if dist < mind:
                    findings.append(finding("WARN" if kind == "normal" else "FAIL", "confusable-states", f"{a} and {b} are {dist:.3f} apart in OKLab under {kind} vision (limit {mind}); add a shape, word or position cue as well as colour", vision=kind, pair=[a, b], distance=round(dist, 4)))
        table[kind] = pairs
    return {"mode": "cvd", "model": "Machado, Oliveira and Fernandes 2009, severity 1.0, applied in linear sRGB", "oklab_distances": table, "findings": findings,
            "note": "Simulation shows which pairs collapse; it is not a person's experience. Keep a non-colour cue on every state regardless."}


# ---------------- composite translation
def _css_color(c):
    return str(c)


def to_css(kind, v):
    if kind == "shadow":
        layers = v if isinstance(v, list) else [v]
        parts, dropped = [], []
        for L in layers:
            ox, oy, blur, spread = (L.get("offsetX", "0px"), L.get("offsetY", "0px"), L.get("blur", "0px"), L.get("spread", "0px"))
            parts.append(("inset " if L.get("inset") else "") + f"{ox} {oy} {blur} {spread} {_css_color(L['color'])}")
        return "box-shadow: " + ", ".join(parts) + ";", dropped
    if kind == "transition":
        props = v.get("property", "all")
        props = props if isinstance(props, list) else [props]
        timing = v.get("timingFunction", "ease")
        if isinstance(timing, list):
            timing = "cubic-bezier(" + ", ".join(f"{float(x):g}" for x in timing) + ")"
        return "transition: " + ", ".join(f"{p} {v['duration']} {timing} {v.get('delay', '0ms')}" for p in props) + ";", []
    if kind == "typography":
        decl = [f"font-family: {v['fontFamily']};", f"font-size: {v['fontSize']};", f"font-weight: {v.get('fontWeight', 400)};"]
        if v.get("lineHeight") is not None:
            decl.append(f"line-height: {v['lineHeight']};")
        if v.get("letterSpacing") is not None:
            decl.append(f"letter-spacing: {v['letterSpacing']};")
        if v.get("features"):
            decl.append("font-feature-settings: " + ", ".join(f'"{k}" {1 if val is True else val}' for k, val in v["features"].items()) + ";")
        if v.get("variations"):
            decl.append("font-variation-settings: " + ", ".join(f'"{k}" {val}' for k, val in v["variations"].items()) + ";")
        return "\n".join(decl), []
    if kind == "gradient":
        stops = ", ".join(f"{s['color']} {s['position']}" if s.get("position") is not None else s["color"] for s in v["stops"])
        return f"background-image: linear-gradient({v.get('angle', '180deg')}, {stops});", []
    raise ValueError(f"unsupported composite type {kind!r}")


def to_swiftui(kind, v):
    dropped = []
    if kind == "shadow":
        layers = v if isinstance(v, list) else [v]
        lines = []
        for L in layers:
            blur = float(re.sub(r"[^\d.\-]", "", str(L.get("blur", 0))) or 0)
            if float(re.sub(r"[^\d.\-]", "", str(L.get("spread", 0))) or 0) != 0:
                dropped.append({"field": "spread", "layer": layers.index(L), "reason": "SwiftUI shadow has no spread; adjust the blur and opacity or draw an extra shape"})
            if L.get("inset"):
                dropped.append({"field": "inset", "layer": layers.index(L), "reason": "SwiftUI shadow has no inset; use an overlay with an inner stroke or mask"})
            # Computed outside the f-string: a backslash inside an f-string expression is a SyntaxError before Python 3.12.
            off_x = re.sub(r'[^0-9.\\-]', '', str(L.get('offsetX', 0))) or 0
            off_y = re.sub(r'[^0-9.\\-]', '', str(L.get('offsetY', 0))) or 0
            lines.append(f".shadow(color: Color(hex: \"{L['color']}\"), radius: {blur / 2:g}, x: {off_x}, y: {off_y})")
        return "\n".join(lines), dropped
    if kind == "transition":
        tf = v.get("timingFunction", [0.25, 0.1, 0.25, 1])
        if not isinstance(tf, list):
            dropped.append({"field": "timingFunction", "reason": f"named easing {tf!r} has no exact SwiftUI curve; give four cubic-bezier numbers"})
            tf = [0.25, 0.1, 0.25, 1]
        dur = float(re.sub(r"[^\d.\-]", "", str(v["duration"])) or 0) / (1000.0 if str(v["duration"]).endswith("ms") else 1.0)
        if v.get("delay") not in (None, "0ms", "0s", 0):
            dropped.append({"field": "delay", "reason": "add .delay(...) to the animation"})
        if isinstance(v.get("property"), list) and len(v["property"]) > 1:
            dropped.append({"field": "property", "reason": "SwiftUI animates the changed value; per-property timing needs separate animations"})
        return f".animation(.timingCurve({tf[0]:g}, {tf[1]:g}, {tf[2]:g}, {tf[3]:g}, duration: {dur:g}), value: state)", dropped
    raise ValueError(f"{kind} is not supported for swiftui; use css")


def mode_translate(d):
    comp = d["composite"]
    target = d.get("target", "css")
    kind, value = comp["type"], comp["value"]
    code, dropped = to_css(kind, value) if target == "css" else to_swiftui(kind, value)
    findings = [finding("WARN", "field-dropped", f"{x['field']} has no equivalent in {target}: {x['reason']}", **{k: v for k, v in x.items() if k != 'reason'}) for x in dropped]
    return {"mode": "translate", "target": target, "type": kind, "output": code, "dropped": dropped, "findings": findings,
            "next": "Render the output beside the original (scripts/browser_frame_capture.py) and compare; a field kept in the text can still render differently."}


def mode_migrate(d):
    mapping = d.get("mapping") or {}
    plan, unresolved, check, findings = [], [], [], []
    reverse = {}
    for old, m in mapping.items():
        if "to" not in m:
            raise ValueError(f"mapping {old!r} needs a 'to'")
        reverse[m["to"]] = {"from": old, "scale": (1.0 / m["scale"]) if m.get("scale") else None}
    for u in d.get("uses") or []:
        m = mapping.get(u.get("token"))
        if m is None:
            unresolved.append(u)
            continue
        entry = {"file": u.get("file"), "line": u.get("line"), "old": u["token"], "new": m["to"]}
        if m.get("scale") is not None and u.get("value") is not None:
            entry["new_value"] = float(u["value"]) * float(m["scale"])
        if m.get("behaviour_change"):
            entry["needs_rendered_comparison"] = True
            check.append(entry)
        plan.append(entry)
    if unresolved:
        findings.append(finding("WARN", "unmapped-use", f"{len(unresolved)} use(s) name tokens with no mapping; decide each by hand", first=unresolved[0]))
    if check:
        findings.append(finding("WARN", "behaviour-change", f"{len(check)} replacement(s) change timing, units or structure, not just a name; render before and after and compare the states", first=check[0]))
    clashes = {}
    for old, m in mapping.items():
        clashes.setdefault(m["to"], []).append(old)
    many = {k: v for k, v in clashes.items() if len(v) > 1}
    if many:
        findings.append(finding("WARN", "merge-loses-distinction", "several old tokens map to one new token, so the reverse mapping cannot restore them uniquely", merges=many))
    return {"mode": "migrate", "replacements": plan, "reverse_mapping": reverse, "unmapped": unresolved, "needs_rendered_comparison": check, "findings": findings}


MODES = {"resolve": mode_resolve, "contrast": mode_contrast, "interpolate": mode_interpolate, "cvd": mode_cvd, "translate": mode_translate, "migrate": mode_migrate}


def analyse(spec, mode=None):
    mode = mode or spec.get("mode")
    if mode not in MODES:
        raise ValueError("mode must be one of " + ", ".join(MODES))
    res = MODES[mode](spec)
    return {"tool": TOOL, "status": worst(res["findings"]), **res}


def _self_test():
    checks = []
    checks.append(("WCAG ratio of black on white is 21", abs(wcag_ratio(parse_color("#000"), parse_color("#fff")) - 21.0) < 1e-9, ""))
    checks.append(("APCA Lc for black on white is about +106 and white on black about -108", abs(apca_lc((0, 0, 0), (1, 1, 1)) - 106.04) < 0.1 and abs(apca_lc((1, 1, 1), (0, 0, 0)) + 107.88) < 0.1, (apca_lc((0, 0, 0), (1, 1, 1)), apca_lc((1, 1, 1), (0, 0, 0)))))
    lab = srgb_to_oklab(parse_color("#336699"))
    back = oklab_to_srgb(lab)
    checks.append(("OKLab round trip returns the colour", all(abs(a - b) < 1e-6 for a, b in zip(back[:3], parse_color("#336699")[:3])), to_hex(back)))
    checks.append(("OKLab of white is L=1, a=b=0", abs(srgb_to_oklab((1, 1, 1))[0] - 1.0) < 1e-4 and abs(srgb_to_oklab((1, 1, 1))[1]) < 1e-4, srgb_to_oklab((1, 1, 1))))
    tok = {"tokens": {"color.ink": {"type": "color", "value": "#111111", "role": "primitive"}, "color.text": {"type": "color", "value": "{color.ink}"}, "color.surface": {"type": "color", "value": "#ffffff"},
                      "motion.fast": {"type": "duration", "value": "0.12s"}, "space.1": {"type": "dimension", "value": "0.5rem"}, "motion.alias": {"type": "duration", "value": "{space.1}"}, "a": {"type": "color", "value": "{b}"}, "b": {"type": "color", "value": "{a}"},
                      "c": {"type": "color", "value": "{nowhere}"}},
           "contexts": {"dark": {"color.surface": "#121212", "color.ink": "#eeeeee"}}}
    checks.append(("the token set is valid against token-set.schema.json and a token with no value is not", validate(tok, "token-set.schema.json") == [] and validate({"tokens": {"x": {"type": "color"}}}, "token-set.schema.json") != [], validate(tok, "token-set.schema.json")[:3]))
    r = analyse(tok, "resolve")
    codes = sorted({f["code"] for f in r["findings"]})
    checks.append(("missing, cyclic and mismatched bindings are all reported", {"missing-token", "cyclic-reference", "type-mismatch"} <= set(codes), codes))
    checks.append(("units normalise to ms and px", r["resolved"]["motion.fast"]["normalised"] == 120.0 and r["resolved"]["space.1"]["normalised"] == 8.0, ""))
    dark, _ = resolve_tokens(tok, ["dark"])
    checks.append(("a context override reaches an alias through its reference", dark["color.text"]["value"] == "#eeeeee" and dark["color.text"]["chain"][:2] == ["color.text", "color.ink"], dark["color.text"]))
    ct = analyse({"tokens": {"fg": {"type": "color", "value": "rgba(0,0,0,0.5)"}, "bg": {"type": "color", "value": "#ffffff"}}, "pairs": [{"id": "hint", "fg": "fg", "bg": "bg", "min_wcag": 4.5}]}, "contrast")
    checks.append(("a 50 percent black on white is composited to #808080 (3.95:1) and fails 4.5", ct["rows"][0]["fg"] == "#808080" and ct["status"] == "FAIL", ct["rows"][0]))
    it = analyse({"from": {"fg": "#ffffff", "bg": "#0645ad"}, "to": {"fg": "#0645ad", "bg": "#ffffff"}, "space": "srgb", "min_wcag": 3}, "interpolate")
    checks.append(("swapping fg and bg through sRGB passes through near 1:1 (FAIL)", it["status"] == "FAIL" and it["lowest_contrast"]["wcag_ratio"] < 1.5, it["lowest_contrast"]))
    cv = analyse({"colors": {"red": "#d1242f", "green": "#1a7f37", "blue": "#0969da"}, "min_distance": 0.07}, "cvd")
    checks.append(("red and green collapse under deutan vision but not for normal vision", any(f["details"]["vision"] == "deutan" and set(f["details"]["pair"]) == {"red", "green"} for f in cv["findings"]) and not any(f["details"]["vision"] == "normal" for f in cv["findings"]), [(f["details"]["vision"], f["details"]["pair"]) for f in cv["findings"]]))
    tr = analyse({"target": "css", "composite": {"type": "shadow", "value": [{"offsetX": "0px", "offsetY": "2px", "blur": "4px", "spread": "-1px", "color": "rgba(0,0,0,0.2)"}, {"offsetX": "0px", "offsetY": "8px", "blur": "16px", "spread": "0px", "color": "rgba(0,0,0,0.12)"}]}}, "translate")
    checks.append(("a two-layer shadow keeps layer order and all four lengths in CSS", tr["output"] == "box-shadow: 0px 2px 4px -1px rgba(0,0,0,0.2), 0px 8px 16px 0px rgba(0,0,0,0.12);", tr["output"]))
    sw = analyse({"target": "swiftui", "composite": {"type": "shadow", "value": {"offsetX": "0px", "offsetY": "2px", "blur": "4px", "spread": "-1px", "color": "#00000033"}}}, "translate")
    checks.append(("SwiftUI shadow reports the spread it cannot keep", any(x["field"] == "spread" for x in sw["dropped"]) and sw["status"] == "WARN", sw["dropped"]))
    ty = analyse({"target": "css", "composite": {"type": "typography", "value": {"fontFamily": "Inter, sans-serif", "fontSize": "14px", "fontWeight": 500, "features": {"tnum": True, "ss01": 1}, "variations": {"opsz": 14}}}}, "translate")
    checks.append(("typography keeps feature and variation settings", 'font-feature-settings: "tnum" 1, "ss01" 1;' in ty["output"] and 'font-variation-settings: "opsz" 14;' in ty["output"], ""))
    mg = analyse({"mapping": {"duration.short": {"to": "motion.fast", "scale": 1000, "behaviour_change": True}, "color.old": {"to": "color.surface"}}, "uses": [{"file": "a.css", "line": 2, "token": "duration.short", "value": 0.2}, {"file": "a.css", "line": 9, "token": "missing"}]}, "migrate")
    checks.append(("migration scales the value, flags the behaviour check and the unmapped use, and writes the reverse", mg["replacements"][0]["new_value"] == 200.0 and len(mg["needs_rendered_comparison"]) == 1 and len(mg["unmapped"]) == 1 and "motion.fast" in mg["reverse_mapping"], ""))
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
    spec = load_json(path)
    if (ns.mode or spec.get("mode")) in ("resolve", "contrast"):
        require_valid(spec, "token-set.schema.json")
    out = analyse(spec, ns.mode)
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))
