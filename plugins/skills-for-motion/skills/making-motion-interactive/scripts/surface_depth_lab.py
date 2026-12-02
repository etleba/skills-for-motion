#!/usr/bin/env python3
"""Compute elevation-dependent surface tints and test a translucent or blurred surface against the backdrop frames it will sit on.

elevation-overlay turns elevations into overlay alpha with the logarithmic Material 2 relationship, the Material 3 tint table (clamped,
piecewise-linear between its levels) or a table you supply, composites the tint over the base surface and reports each result with text
contrast and whether the steps rise monotonically. translucency blurs and tints real backdrop frames under a text region and reports
the lowest and fifth-percentile contrast of the text over the result, the worst frame, the opacity that reaches a target ratio and the
opaque colour that is the fallback when transparency is unavailable. Needs numpy and Pillow for translucency.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst
from token_resolver import parse_color, to_hex, wcag_ratio

TOOL = "surface_depth_lab"
PURPOSE = __doc__.strip().splitlines()[0]
M3_TABLE = [(0.0, 0.0), (1.0, 0.05), (3.0, 0.08), (6.0, 0.11), (8.0, 0.12), (12.0, 0.14)]
EPILOG = """Input: {"mode": "elevation-overlay" | "translucency", ...}.
elevation-overlay {"model": "m2-log" | "m3-table" | "table", "table": [[elevation, alpha], ...], "elevations": [0, 1, 2, 3, 4, 6, 8, 12, 16, 24],
                   "surface": "#121212", "tint": "#ffffff", "text": "#ffffff", "min_wcag": 4.5}
                  m2-log: alpha = (4.5 ln(e + 1) + 2) / 100 for e > 0, capped at 1. m3-table: alpha from the level table (0, 1, 3, 6, 8, 12 dp -> 0, 5, 8, 11, 12, 14 percent), clamped at the ends.
                  Check the framework and version you ship on; the two models and discrete surface-container roles give different values.
translucency      {"frames": ["a.png", ...] or "frames_dir": "dir", "region": [x, y, w, h], "text": "#ffffff", "tint": "#101010", "alpha": 0.4, "blur_px": 20, "target_ratio": 4.5, "opaque_fallback": "#202020"}
                  blur_px is the Gaussian standard deviation, as in CSS blur().
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input; translucency without numpy or Pillow reports NOT RUN."""


def m2_alpha(e):
    return 0.0 if e <= 0 else min(1.0, (4.5 * math.log(e + 1.0) + 2.0) / 100.0)


def table_alpha(e, table):
    pts = sorted((float(a), float(b)) for a, b in table)
    if e <= pts[0][0]:
        return pts[0][1]
    if e >= pts[-1][0]:
        return pts[-1][1]
    for (e0, a0), (e1, a1) in zip(pts, pts[1:]):
        if e0 <= e <= e1:
            return a0 + (a1 - a0) * (e - e0) / (e1 - e0)
    return pts[-1][1]


def composite_over(tint, alpha, base):
    return tuple(tint[i] * alpha + base[i] * (1 - alpha) for i in range(3)) + (1.0,)


def mode_elevation(d):
    model = d.get("model", "m2-log")
    elevations = [num(e, "elevations", minimum=0) for e in d.get("elevations", [0, 1, 2, 3, 4, 6, 8, 12, 16, 24])]
    surface, tint, text = parse_color(d.get("surface", "#121212")), parse_color(d.get("tint", "#ffffff")), parse_color(d.get("text", "#ffffff"))
    min_w = num(d.get("min_wcag", 4.5), "min_wcag", exclusive_min=1)
    if model == "table" and not d.get("table"):
        raise ValueError("model 'table' needs a table of [elevation, alpha] pairs")
    rows, findings, last_l = [], [], None
    monotone = True
    for e in elevations:
        a = m2_alpha(e) if model == "m2-log" else table_alpha(e, M3_TABLE if model == "m3-table" else d["table"])
        if model not in ("m2-log", "m3-table", "table"):
            raise ValueError("model must be m2-log, m3-table or table")
        col = composite_over(tint, a, surface)
        ratio = wcag_ratio(text, col)
        lum = sum(col[:3]) / 3.0
        if last_l is not None and abs(lum - last_l) > 1e-12 and ((lum < last_l) != (parse_color(to_hex(tint))[0] < parse_color(to_hex(surface))[0])):
            monotone = False
        last_l = lum
        rows.append({"elevation": e, "alpha": round(a, 4), "surface": to_hex(col), "text_contrast": round(ratio, 3)})
        if ratio < min_w:
            findings.append(finding("FAIL", "text-contrast", f"text on the {e:g} elevation surface is {ratio:.2f}:1, below {min_w:g}:1", elevation=e))
    if not monotone:
        findings.append(finding("WARN", "non-monotone-steps", "surface tone does not move in one direction with elevation; check the tint and surface colours"))
    steps = [parse_color(r["surface"]) for r in rows]
    distinct = len({r["surface"] for r in rows})
    if distinct < len(rows):
        findings.append(finding("WARN", "indistinct-steps", f"{len(rows) - distinct} elevation(s) round to the same 8-bit colour as another; tonal elevation alone will not separate them, so add a shadow, outline or use fewer levels"))
    return {"mode": "elevation-overlay", "model": model, "rows": rows, "findings": findings,
            "note": "Overlay tint, shadow distance and surface role are separate things; a continuously lifting surface can animate the alpha with elevation, a role-based system should switch roles instead."}


def _load_frames(d, np, Image):
    paths = []
    if d.get("frames"):
        paths = [Path(p) for p in d["frames"]]
    elif d.get("frames_dir"):
        paths = sorted(Path(d["frames_dir"]).glob("*.png")) + sorted(Path(d["frames_dir"]).glob("*.jpg"))
    if not paths:
        raise ValueError("provide frames or frames_dir with PNG or JPEG backdrop frames")
    out = []
    for p in paths:
        with Image.open(p) as im:
            out.append((p.name, np.asarray(im.convert("RGB"), dtype=np.float64) / 255.0))
    return out


def _contrast_field(np, region_rgb, text):
    lin = np.where(region_rgb <= 0.04045, region_rgb / 12.92, ((region_rgb + 0.055) / 1.055) ** 2.4)
    y = lin @ np.array([0.2126, 0.7152, 0.0722])
    tl = parse_text_lum(text)
    hi, lo = np.maximum(y, tl), np.minimum(y, tl)
    return (hi + 0.05) / (lo + 0.05)


def parse_text_lum(text):
    from token_resolver import rel_luminance
    return rel_luminance(text)


def mode_translucency(d):
    try:
        import numpy as np
        from PIL import Image, ImageFilter
    except ImportError as exc:
        return {"mode": "translucency", "status": "NOT RUN", "findings": [finding("WARN", "not-run", f"numpy and Pillow are needed for the translucency check ({exc})")]}
    frames = _load_frames(d, np, Image)
    x, y, w, h = [int(num(v, "region", minimum=0)) for v in d["region"]]
    text, tint = parse_color(d.get("text", "#ffffff")), parse_color(d.get("tint", "#101010"))
    sigma = num(d.get("blur_px", 20), "blur_px", minimum=0)
    target = num(d.get("target_ratio", 4.5), "target_ratio", exclusive_min=1)
    alpha = num(d.get("alpha", 0.4), "alpha", minimum=0, maximum=1)
    pad = int(math.ceil(3 * sigma))
    blurred = []
    for name, arr in frames:
        H, W, _ = arr.shape
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(W, x + w + pad), min(H, y + h + pad)
        if x + w > W or y + h > H:
            raise ValueError(f"region {x},{y},{w},{h} lies outside frame {name} ({W}x{H})")
        crop = Image.fromarray((arr[y0:y1, x0:x1] * 255 + 0.5).astype("uint8"))
        if sigma > 0:
            crop = crop.filter(ImageFilter.GaussianBlur(sigma))
        b = np.asarray(crop, dtype=np.float64) / 255.0
        blurred.append((name, b[y - y0:y - y0 + h, x - x0:x - x0 + w]))

    def stats(a):
        worst_min, worst_p5, worst_name, per = 1e9, 1e9, None, []
        tintv = np.array(tint[:3])
        for name, b in blurred:
            surf = b * (1 - a) + tintv * a
            c = _contrast_field(np, surf, text)
            mn, p5 = float(c.min()), float(np.percentile(c, 5))
            per.append({"frame": name, "min_contrast": round(mn, 3), "p5_contrast": round(p5, 3)})
            if p5 < worst_p5:
                worst_min, worst_p5, worst_name = mn, p5, name
        return worst_min, worst_p5, worst_name, per

    mn, p5, wname, per = stats(alpha)
    needed = None
    for a in [i / 100.0 for i in range(0, 101)]:
        if stats(a)[1] >= target:
            needed = a
            break
    findings = []
    if p5 < target:
        findings.append(finding("FAIL", "translucent-contrast", f"over the worst frame ({wname}) the text reaches {p5:.2f}:1 at its fifth-percentile pixel and {mn:.2f}:1 at its worst, below {target:g}:1 at alpha {alpha:g}; raise the tint opacity" + (f" to at least {needed:.2f}" if needed is not None else ", or use an opaque surface (more blur alone does not create luminance separation)"),
                                worst_frame=wname, alpha=alpha, needed_alpha=needed))
    out = {"mode": "translucency", "frames": len(frames), "region": [x, y, w, h], "alpha": alpha, "blur_px": sigma, "worst_frame": wname, "worst_min_contrast": round(mn, 3), "worst_p5_contrast": round(p5, 3),
           "alpha_needed_for_target": needed, "per_frame": per, "findings": findings}
    if d.get("opaque_fallback"):
        fb = parse_color(d["opaque_fallback"])
        out["opaque_fallback"] = {"colour": to_hex(fb), "text_contrast": round(wcag_ratio(text, fb), 3)}
        if wcag_ratio(text, fb) < target:
            findings.append(finding("FAIL", "fallback-contrast", f"the opaque fallback gives {wcag_ratio(text, fb):.2f}:1; transparency can be turned off by the user or the host, so the fallback must pass on its own"))
    return out


MODES = {"elevation-overlay": mode_elevation, "translucency": mode_translucency}


def analyse(spec, mode=None):
    mode = mode or spec.get("mode")
    if mode not in MODES:
        raise ValueError("mode must be one of " + ", ".join(MODES))
    res = MODES[mode](spec)
    status = res.pop("status", None) or worst(res["findings"])
    return {"tool": TOOL, "status": worst(res["findings"]) if status != "NOT RUN" else "NOT RUN", **res}


def _self_test():
    checks = []
    checks.append(("M2 overlay at 1 dp is 5.1 percent and at 24 dp 16.5 percent", abs(m2_alpha(1) - 0.0512) < 5e-4 and abs(m2_alpha(24) - 0.1648) < 5e-4 and m2_alpha(0) == 0.0, (m2_alpha(1), m2_alpha(24))))
    checks.append(("M2 overlay is capped at 1", m2_alpha(1e12) == 1.0, ""))
    checks.append(("M3 table interpolates between 3 dp and 6 dp and clamps above 12 dp", abs(table_alpha(4.5, M3_TABLE) - 0.095) < 1e-12 and table_alpha(40, M3_TABLE) == 0.14 and table_alpha(-1, M3_TABLE) == 0.0, ""))
    r = analyse({"model": "m2-log", "elevations": [0, 1, 4, 24], "surface": "#121212", "tint": "#ffffff"}, "elevation-overlay")
    hexes = [x["surface"] for x in r["rows"]]
    checks.append(("a dark surface lightens with elevation: 0 dp is #121212 and 24 dp is lighter", hexes[0] == "#121212" and hexes[-1] > hexes[0] and r["status"] == "PASS", hexes))
    r2 = analyse({"model": "m3-table", "elevations": [0, 1, 3, 6, 8, 12], "surface": "#1c1b1f", "tint": "#d0bcff", "text": "#e6e1e5"}, "elevation-overlay")
    checks.append(("M3 table tint of #d0bcff at 12 dp composites at 14 percent", r2["rows"][-1]["alpha"] == 0.14, r2["rows"][-1]))
    try:
        import numpy as np
        from PIL import Image
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            W, H = 160, 90
            xs = np.linspace(0, 1, W)[None, :, None] * np.ones((H, 1, 3))
            checker = ((np.indices((H, W)).sum(axis=0) // 10) % 2)[:, :, None] * np.ones((1, 1, 3))
            paths = []
            for i, arr in enumerate((xs, checker, np.ones((H, W, 3)) * 0.9)):
                p = Path(tmp) / f"f{i}.png"
                Image.fromarray((arr * 255).astype("uint8")).save(p)
                paths.append(str(p))
            spec = {"mode": "translucency", "frames": paths, "region": [40, 20, 60, 30], "text": "#ffffff", "tint": "#000000", "alpha": 0.1, "blur_px": 0, "target_ratio": 4.5, "opaque_fallback": "#202020"}
            t = analyse(spec)
            checks.append(("a 10 percent black tint over a checker and a bright frame leaves white text below 4.5:1 (FAIL) and names the opacity needed", t["status"] == "FAIL" and t["alpha_needed_for_target"] is not None and t["alpha_needed_for_target"] > 0.1, (t["worst_p5_contrast"], t["alpha_needed_for_target"])))
            t2 = analyse(dict(spec, alpha=t["alpha_needed_for_target"]))
            checks.append(("at the opacity it names, the same frames pass", t2["worst_p5_contrast"] >= 4.5 and not any(f["code"] == "translucent-contrast" for f in t2["findings"]), t2["worst_p5_contrast"]))
            b = analyse(dict(spec, blur_px=6))
            checks.append(("blurring the checker lowers local variation so the lowest-pixel contrast moves toward the p5 value", b["worst_min_contrast"] >= t["worst_min_contrast"] - 1e-9, (t["worst_min_contrast"], b["worst_min_contrast"])))
    except ImportError:
        checks.append(("translucency self-test skipped: numpy or Pillow missing (NOT RUN)", True, ""))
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
