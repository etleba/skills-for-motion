#!/usr/bin/env python3
"""Variable symbol and icon axes: list a font's real axes, sweep a glyph through an axis for shape loss and metric drift, and interpolate custom symbol masters.

  axes         the variation axes of a variable font (tag, name, range, default) and its metrics, read from the file
  sweep        a glyph rendered at steps along one axis (others fixed): contours, counters, ink area, bounds, advance width,
               overlap between neighbouring steps; flags counters that close, contour counts that change, area that reverses
               direction (a polarity change), advance drift and visible jumps; writes a contact sheet
  interpolate  check that two or three symbol masters (SVG paths) have compatible outlines, then write the interpolated
               weights, and optionally check each against a host font's baseline and cap height

Axis names, ranges and support come from the font; nothing is assumed from a product name. Needs fontTools for axes and
sweep (reported NOT RUN when absent). Writes only to explicit --outdir, never over an input, and not over an existing
file without --force. Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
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
import _mark_core as core  # noqa: E402

TOOL = "symbol_axes"


def need_fonttools():
    try:
        import fontTools  # noqa: F401
        return True
    except Exception:
        return False


def open_font(path):
    import io
    from fontTools.ttLib import TTFont
    return TTFont(io.BytesIO(Path(path).read_bytes()))   # from memory, so no file handle stays open


def axes_of(font):
    if "fvar" not in font:
        return []
    names = font["name"]
    out = []
    for ax in font["fvar"].axes:
        n = names.getDebugName(ax.axisNameID)
        out.append({"tag": ax.axisTag, "name": n, "min": ax.minValue, "default": ax.defaultValue, "max": ax.maxValue})
    return out


def glyph_name_for(font, spec):
    cmap = font.getBestCmap() or {}
    if spec in font.getGlyphOrder():
        return spec
    if len(spec) == 1 and ord(spec) in cmap:
        return cmap[ord(spec)]
    if spec.lower().startswith("u+") and int(spec[2:], 16) in cmap:
        return cmap[int(spec[2:], 16)]
    raise ValueError(f"glyph {spec!r} not found by name or character")


def glyph_subpaths(glyph_set, name):
    """Outline of a glyph as core.Subpath objects in font units, y up."""
    from fontTools.pens.basePen import BasePen

    class P(BasePen):
        def __init__(self, gs):
            super().__init__(gs)
            self.subs, self.cur = [], None

        def _moveTo(self, pt):
            self.cur = core.Subpath(pt)
            self.subs.append(self.cur)

        def _lineTo(self, pt):
            self.cur.segs.append(("L", tuple(pt)))

        def _curveToOne(self, p1, p2, p3):
            self.cur.segs.append(("C", tuple(p1), tuple(p2), tuple(p3)))

        def _qCurveToOne(self, p1, p2):
            self.cur.segs.append(("Q", tuple(p1), tuple(p2)))

        def _closePath(self):
            self.cur.closed = True

        def _endPath(self):
            pass

    pen = P(glyph_set)
    glyph_set[name].draw(pen)
    return pen.subs, glyph_set[name].width


def measure_outline(subs, tol=0.5):
    closed = [core.flatten_subpath(sp, tol) for sp in subs if sp.closed]
    closed = [c for c in closed if len(c) >= 3]
    if not closed:
        return {"contours": 0, "counters": 0, "area": 0.0, "bounds": None}, []
    parent, hole = core.contour_nesting(closed, "nonzero")
    area = sum((-1 if hole[i] else 1) * abs(core.signed_area(c)) for i, c in enumerate(closed))
    allp = np.vstack(closed)
    return {"contours": len(closed), "counters": int(sum(hole)), "area": float(area),
            "bounds": [float(allp[:, 0].min()), float(allp[:, 1].min()), float(allp[:, 0].max()), float(allp[:, 1].max())]}, closed


def raster(contours, box, px=96):
    x0, y0, x1, y1 = box
    s = px / max(x1 - x0, y1 - y0)
    W, H = int(math.ceil((x1 - x0) * s)), int(math.ceil((y1 - y0) * s))
    polys = [np.stack([(c[:, 0] - x0) * s, (y1 - c[:, 1]) * s], axis=1) for c in contours]
    return core.fill_coverage(polys, W, H, "nonzero", 4)


def cmd_axes(a):
    if not need_fonttools():
        raise ValueError("NOT RUN: reading fonts needs fontTools (pip install fonttools)")
    f = open_font(a.font)
    upem = f["head"].unitsPerEm
    os2 = f["OS/2"] if "OS/2" in f else None
    out = {"tool": TOOL, "font": str(a.font), "units_per_em": upem, "variable": "fvar" in f, "axes": axes_of(f),
           "metrics": {"ascender": f["hhea"].ascent, "descender": f["hhea"].descent,
                       "cap_height": getattr(os2, "sCapHeight", None) if os2 else None, "x_height": getattr(os2, "sxHeight", None) if os2 else None},
           "glyphs": len(f.getGlyphOrder()), "named_instances": [f["name"].getDebugName(i.subfamilyNameID) for i in f["fvar"].instances] if "fvar" in f else []}
    findings = []
    if "fvar" not in f:
        findings.append(core.finding("WARN", "not-variable", "the font has no fvar table, so there are no axes to drive; use separate static masters"))
    out["findings"], out["status"] = findings, core.overall(findings)
    return out


def parse_axis_spec(items, axes):
    """['wght=100:700', 'FILL=0:1'] -> list of (tag, lo, hi). Names and ranges are checked against the font."""
    by = {x["tag"]: x for x in axes}
    out = []
    for it in items:
        tag, _, rng = it.partition("=")
        if tag not in by:
            raise ValueError(f"axis {tag!r} is not in the font; axes are {sorted(by)}")
        lo, hi = (float(x) for x in rng.split(":")) if rng else (by[tag]["min"], by[tag]["max"])
        if lo < by[tag]["min"] - 1e-9 or hi > by[tag]["max"] + 1e-9:
            raise ValueError(f"{tag} range {lo}:{hi} is outside the font's {by[tag]['min']}:{by[tag]['max']}")
        out.append((tag, lo, hi))
    return out


def cmd_sweep(a):
    if not need_fonttools():
        raise ValueError("NOT RUN: sweeping a font needs fontTools (pip install fonttools)")
    f = open_font(a.font)
    axes = axes_of(f)
    if not axes:
        raise ValueError("the font has no variation axes")
    sweep = parse_axis_spec(a.axis, axes)
    fixed = {}
    for it in a.fixed or []:
        k, _, v = it.partition("=")
        fixed[k] = float(v)
    name = glyph_name_for(f, a.glyph)
    n = a.steps
    if n < 3:
        raise ValueError("--steps must be at least 3")
    rows, contours_all = [], []
    base = {x["tag"]: x["default"] for x in axes}
    base.update(fixed)
    upem = f["head"].unitsPerEm
    for i in range(n):
        u = i / (n - 1)
        loc = dict(base)
        for tag, lo, hi in sweep:
            loc[tag] = lo + (hi - lo) * u
        gs = f.getGlyphSet(location=loc)
        subs, adv = glyph_subpaths(gs, name)
        m, cons = measure_outline(subs, 0.0015 * upem)
        m.update({"location": {k: round(v, 4) for k, v in loc.items() if k in {t for t, _, _ in sweep}}, "advance": adv})
        rows.append(m)
        contours_all.append(cons)
    allb = [r["bounds"] for r in rows if r["bounds"]]
    if not allb:
        raise ValueError("the glyph has no outline")
    box = (min(b[0] for b in allb) - 0.05 * upem, min(b[1] for b in allb) - 0.05 * upem, max(b[2] for b in allb) + 0.05 * upem, max(b[3] for b in allb) + 0.05 * upem)
    rasters = [raster(c, box) if c else np.zeros((96, 96), dtype=np.float32) for c in contours_all]
    for i, r in enumerate(rows):
        r["iou_with_previous"] = None if i == 0 else round(core.iou(rasters[i] >= 0.5, rasters[i - 1] >= 0.5), 3)
    findings = []
    c0 = rows[0]["counters"]
    for r in rows:
        if r["counters"] != c0:
            findings.append(core.finding("WARN", "counter-count-changes", f"counters go from {c0} to {r['counters']} at {r['location']}: the symbol loses or gains an inner shape", location=r["location"],
                                         fix="limit the axis range to where the counters hold, or supply a size-specific master"))
            break
    cs = [r["contours"] for r in rows]
    if len(set(cs)) > 1:
        findings.append(core.finding("WARN", "contour-count-changes", f"contour count changes along the axis ({sorted(set(cs))}); the glyph is not interpolating cleanly"))
    areas = np.array([r["area"] for r in rows])
    d = np.diff(areas)
    if (d > 1e-9 * max(areas.max(), 1)).any() and (d < -1e-9 * max(areas.max(), 1)).any():
        findings.append(core.finding("WARN", "area-reverses", "ink area rises and then falls along the axis; the axis does not change weight or fill in one direction (a polarity or overlap problem)"))
    advs = [r["advance"] for r in rows]
    drift = (max(advs) - min(advs)) / upem
    if drift > a.advance_tolerance:
        findings.append(core.finding("WARN", "advance-drift", f"the advance width moves by {drift:.3f} em across the axis; neighbouring text or controls will shift as the symbol animates",
                                     advance_range=[min(advs), max(advs)], fix="set a fixed advance, or compensate the neighbours"))
    ious = [r["iou_with_previous"] for r in rows[1:] if r["iou_with_previous"] is not None]
    if ious and min(ious) < a.jump_iou:
        findings.append(core.finding("WARN", "jump", f"two neighbouring steps overlap only {min(ious):.2f}; the axis jumps instead of interpolating", min_iou=min(ious)))
    out = {"tool": TOOL, "glyph": name, "axes_swept": [{"tag": t, "from": lo, "to": hi} for t, lo, hi in sweep], "fixed": fixed, "rows": rows, "findings": findings,
           "status": core.overall(findings)}
    if a.outdir:
        from PIL import Image, ImageDraw
        h, w = rasters[0].shape
        k = 1
        sheet = Image.new("RGB", (n * (w + 4) + 4, h + 20), (230, 230, 230))
        dr = ImageDraw.Draw(sheet)
        for i, rr in enumerate(rasters):
            tile = Image.fromarray(((1 - rr) * 255).astype(np.uint8)).convert("RGB")
            sheet.paste(tile, (4 + i * (w + 4), 16))
            dr.text((4 + i * (w + 4), 2), ",".join(f"{v:g}" for v in rows[i]["location"].values()), fill=(0, 0, 0))
        out["written"] = core.save_image(sheet, Path(a.outdir) / f"sweep-{name}.png", a.force, [a.font])
    return out


# ------------------------------------------------------------------------------------------------ masters

def master_paths(path, pid):
    doc = core.parse_svg(Path(path))
    for d in core.iter_drawables(doc):
        if pid is None or d.id == pid:
            return doc, d, [core.transform_subpath(sp, d.matrix) for sp in d.subpaths]
    raise ValueError(f"no path {pid!r} in {path}")


def compatible(ma, mb):
    problems = []
    if len(ma) != len(mb):
        return [f"subpath count differs ({len(ma)} vs {len(mb)})"]
    for i, (a, b) in enumerate(zip(ma, mb)):
        if len(a.segs) != len(b.segs):
            problems.append(f"subpath {i}: {len(a.segs)} vs {len(b.segs)} segments")
            continue
        for j, (sa, sb) in enumerate(zip(a.segs, b.segs)):
            if sa[0] != sb[0]:
                problems.append(f"subpath {i} segment {j}: {sa[0]} vs {sb[0]}")
        if a.closed != b.closed:
            problems.append(f"subpath {i}: closed flag differs")
        if core.signed_area(core.flatten_subpath(a, 0.05)) * core.signed_area(core.flatten_subpath(b, 0.05)) < 0:
            problems.append(f"subpath {i}: opposite winding")
    return problems


def lerp_subpaths(ma, mb, t):
    out = []
    for a, b in zip(ma, mb):
        sp = core.Subpath((1 - t) * np.array(a.start) + t * np.array(b.start))
        for sa, sb in zip(a.segs, b.segs):
            sp.segs.append((sa[0],) + tuple(tuple(((1 - t) * np.array(p) + t * np.array(q)).tolist()) for p, q in zip(sa[1:], sb[1:])))
        sp.closed = a.closed
        out.append(sp)
    return out


def cmd_interpolate(a):
    pids = a.ids or [None] * len(a.masters)
    loaded = [master_paths(p, i) for p, i in zip(a.masters, pids)]
    subs = [m[2] for m in loaded]
    findings = []
    for k in range(1, len(subs)):
        probs = compatible(subs[0], subs[k])
        if probs:
            findings.append(core.finding("FAIL", "incompatible-masters", f"{Path(a.masters[0]).name} and {Path(a.masters[k]).name} cannot interpolate: " + "; ".join(probs[:4]),
                                         fix="redraw with the same contours, segment types, winding and start points in the same order"))
    outdir = Path(a.outdir)
    written, rows = [], []
    if not findings:
        at = [float(x) for x in a.at.split(",")]
        if len(subs) == 2:
            positions = [0.0, 1.0]
        else:
            positions = [float(x) for x in (a.positions or "0,0.5,1").split(",")]
            if len(positions) != len(subs):
                raise ValueError("--positions needs one value per master")
        vb = loaded[0][0].view_box
        for t in at:
            if not positions[0] - 1e-9 <= t <= positions[-1] + 1e-9:
                findings.append(core.finding("WARN", "extrapolation", f"weight {t} is outside the masters' range {positions[0]}:{positions[-1]}; extrapolated outlines distort"))
            k = max(0, min(len(positions) - 2, int(np.searchsorted(positions, t, side="right") - 1)))
            u = (t - positions[k]) / (positions[k + 1] - positions[k])
            res = lerp_subpaths(subs[k], subs[k + 1], u)
            d = "".join(core.subpath_to_d(sp, 3) for sp in res)
            style = loaded[0][1].style
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{" ".join(f"{x:g}" for x in vb)}"><path d="{d}" fill-rule="{style.get("fill-rule", "nonzero")}" '
                   f'fill="{style.get("fill", "black")}"/></svg>')
            name = f"weight-{t:g}.svg"
            written.append(core.write_text(outdir / name, svg + "\n", a.force, list(a.masters)))
            row = {"weight": t, "file": name}
            if a.baseline_y is not None and a.em is not None:
                allp = np.vstack([core.flatten_subpath(sp, 0.05) for sp in res])
                top, bot = allp[:, 1].min(), allp[:, 1].max()
                row["below_baseline_em"] = round(max(0.0, (bot - a.baseline_y)) / a.em, 3)
                row["height_em"] = round((bot - top) / a.em, 3)
                row["top_above_baseline_em"] = round((a.baseline_y - top) / a.em, 3)
                if a.cap_height_em is not None and abs(row["top_above_baseline_em"] - a.cap_height_em) > 0.05 and row["below_baseline_em"] < 0.02:
                    findings.append(core.finding("WARN", "cap-height", f"weight {t}: the symbol rises {row['top_above_baseline_em']} em against a cap height of {a.cap_height_em} em; it will not align with adjacent text",
                                                 weight=t))
                if row["below_baseline_em"] > 0.1:
                    findings.append(core.finding("WARN", "below-baseline", f"weight {t}: the symbol hangs {row['below_baseline_em']} em below the baseline", weight=t))
            rows.append(row)
    return {"tool": TOOL, "status": core.overall(findings), "masters": list(a.masters), "weights": rows, "written": written, "findings": findings}


# ------------------------------------------------------------------------------------------------ self test

def build_test_font(path):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib.tables.TupleVariation import TupleVariation
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "ring"])
    fb.setupCharacterMap({0x72: "ring"})
    pen = TTGlyphPen(None)
    pen.moveTo((100, 0))
    pen.lineTo((100, 700))
    pen.lineTo((700, 700))
    pen.lineTo((700, 0))
    pen.closePath()
    pen.moveTo((250, 150))
    pen.lineTo((550, 150))
    pen.lineTo((550, 550))
    pen.lineTo((250, 550))
    pen.closePath()
    ring = pen.glyph()
    nd = TTGlyphPen(None)
    nd.moveTo((0, 0))
    nd.lineTo((0, 100))
    nd.lineTo((100, 100))
    nd.lineTo((100, 0))
    nd.closePath()
    fb.setupGlyf({".notdef": nd.glyph(), "ring": ring})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "ring": (800, 100)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "AxisTest", "styleName": "Regular"})
    fb.setupOS2(sTypoAscender=800, usWinAscent=800, usWinDescent=200, sCapHeight=700, sxHeight=500)
    fb.setupPost()
    fb.setupFvar([("wght", 100, 400, 900, "Weight")], [])
    # at the heavy end the outer contour stays and the counter shrinks until it closes, then inverts
    outer = [(0, 0)] * 4
    inner = [(220, 220), (-220, 220), (-220, -220), (220, -220)]
    deltas = outer + inner + [(0, 0)] * 4
    fb.setupGvar({"ring": [TupleVariation({"wght": (0.0, 1.0, 1.0)}, deltas)]})
    fb.save(str(path))


class _A:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def self_test():
    # interpolation of masters needs no font library
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        light = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path id="g" d="M10 10H20V90H10Z"/></svg>'
        heavy = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path id="g" d="M10 10H50V90H10Z"/></svg>'
        odd = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path id="g" d="M10 10L50 10L30 50L50 90H10Z"/></svg>'
        for n, s in (("light", light), ("heavy", heavy), ("odd", odd)):
            (td / f"{n}.svg").write_text(s, encoding="utf-8")
        r = cmd_interpolate(_A(masters=[str(td / "light.svg"), str(td / "heavy.svg")], ids=None, at="0.5", positions=None, outdir=str(td / "o"), force=False, baseline_y=90.0, em=100.0, cap_height_em=0.7))
        text = (td / "o" / "weight-0.5.svg").read_text(encoding="utf-8")
        assert r["status"] in ("PASS", "WARN") and "L3510" in text.replace(" ", ""), text
        assert abs(r["weights"][0]["height_em"] - 0.8) < 0.01, r["weights"]
        bad = cmd_interpolate(_A(masters=[str(td / "light.svg"), str(td / "odd.svg")], ids=None, at="0.5", positions=None, outdir=str(td / "o2"), force=False, baseline_y=None, em=None, cap_height_em=None))
        assert bad["status"] == "FAIL" and not bad["written"]
        try:
            cmd_interpolate(_A(masters=[str(td / "light.svg"), str(td / "heavy.svg")], ids=None, at="0.5", positions=None, outdir=str(td / "o"), force=False, baseline_y=None, em=None, cap_height_em=None))
            raise AssertionError("overwrote")
        except FileExistsError:
            pass
        status = "NOT RUN: fontTools is not installed"
        if need_fonttools():
            build_test_font(td / "t.ttf")
            ax = cmd_axes(_A(font=str(td / "t.ttf")))
            assert ax["axes"][0]["tag"] == "wght" and ax["axes"][0]["max"] == 900 and ax["metrics"]["cap_height"] == 700, ax
            sw = cmd_sweep(_A(font=str(td / "t.ttf"), glyph="r", axis=["wght=400:900"], fixed=None, steps=7, advance_tolerance=0.02, jump_iou=0.85, outdir=str(td / "s"), force=False))
            codes = {f["code"] for f in sw["findings"]}
            assert "counter-count-changes" in codes, (codes, [(r["counters"], r["contours"]) for r in sw["rows"]])
            assert sw["rows"][0]["counters"] == 1 and (td / "s" / "sweep-ring.png").exists()
            try:
                cmd_sweep(_A(font=str(td / "t.ttf"), glyph="r", axis=["opsz=1:2"], fixed=None, steps=3, advance_tolerance=0.02, jump_iou=0.85, outdir=None, force=False))
                raise AssertionError("unknown axis accepted")
            except ValueError as exc:
                assert "not in the font" in str(exc)
            status = "PASS"
    return {"self_test": "PASS", "checks": 8, "font_axes": status}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("axes", help="list a variable font's axes and metrics")
    p.add_argument("font")
    p.set_defaults(fn=cmd_axes)
    p = sp.add_parser("sweep", help="render a glyph along an axis and measure shape loss and metric drift")
    p.add_argument("font")
    p.add_argument("--glyph", required=True, help="glyph name, a single character, or U+XXXX")
    p.add_argument("--axis", nargs="+", required=True, help="TAG=lo:hi to sweep (several axes move together), e.g. wght=100:700")
    p.add_argument("--fixed", nargs="*", help="TAG=value held while sweeping")
    p.add_argument("--steps", type=int, default=9)
    p.add_argument("--advance-tolerance", type=float, default=0.02, help="largest advance change in em before a warning")
    p.add_argument("--jump-iou", type=float, default=0.85, help="smallest overlap between neighbouring steps before a warning")
    p.add_argument("--outdir", help="write sweep-<glyph>.png here")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_sweep)
    p = sp.add_parser("interpolate", help="interpolate symbol masters into intermediate weights")
    p.add_argument("masters", nargs="+", help="two or three SVG masters, lightest first")
    p.add_argument("--ids", nargs="+", help="path id in each master (default the first path)")
    p.add_argument("--positions", help="master positions, e.g. 0,0.5,1 (three masters)")
    p.add_argument("--at", required=True, help="weights to write, comma separated, e.g. 0.25,0.5,0.75")
    p.add_argument("--baseline-y", type=float, help="SVG y of the host font's baseline")
    p.add_argument("--em", type=float, help="SVG units per em of the host font")
    p.add_argument("--cap-height-em", type=float, help="host cap height in em")
    p.add_argument("--outdir", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_interpolate)
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        if not a.cmd:
            ap.error("choose a command or --self-test")
        report = a.fn(a)
        print(json.dumps(report, indent=2, default=core._json_default))
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
