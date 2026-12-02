#!/usr/bin/env python3
"""Stress a style frame across scale, defocus, motion travel and compression, and find where each element fails.

Subcommands
  raster    Take a real still or frame and named regions (focal subject, type, thin linework, background cue).
            Render it through a grid of conditions: reduced size, Gaussian blur, linear motion blur,
            JPEG compression and sharpening. For every region and condition report how much of the region's
            structure survives at the region's own feature scale, whether it passes the survival limits, and the
            first condition on each axis where a region fails (the failure edge). Writes a sheet of the
            stressed frames with the regions marked.
  elements  The geometric estimate of the earlier tool: element boxes with a smallest detail in pixels, a
            travel in pixels and a survival threshold, scaled and blurred. A planning aid for elements that
            are not yet drawn; it never reads an image.

Regions are name=x,y,w,h[:role] (role primary, support or ambient; default support), in pixels (read in the coordinates of the file you pass in) or n:x,y,w,h as
fractions. A failed primary region makes the report FAIL; a failed support region is a WARN. Survival is a
measured loss of structure on a pixel grid, not a judgement that the frame still works: view the sheet and the
real playback. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.

Usage
  styleframe_stress.py raster IMAGE --region hero=n:.35,.2,.3,.6:primary --region type=n:.05,.1,.4,.3
        [--scales 1,0.5,0.25] [--blur 0,2,4] [--travel 0,12] [--jpeg 0,35] [--sharpen] [--combine]
        [--min-correlation 0.6] [--min-detail 0.3] [--sheet stress.png] [--report r.json] [--force]
  styleframe_stress.py elements --input elements.json   (elements: id, width, height, min_detail_px, travel_px,
        survival_threshold_px, role; optional scales and blur_px)
"""
from __future__ import annotations

import argparse
import io
import itertools
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402

MAX_SIDE = 1400


# ---------------------------------------------------------------- degradation
def motion_kernel(length, angle_deg):
    n = max(1, int(round(length)))
    size = n if n % 2 == 1 else n + 1
    k = np.zeros((size, size))
    c = size // 2
    dx, dy = math.cos(math.radians(angle_deg)), -math.sin(math.radians(angle_deg))
    for t in np.linspace(-n / 2, n / 2, max(2 * n, 2)):
        x, y = int(round(c + t * dx)), int(round(c + t * dy))
        if 0 <= x < size and 0 <= y < size:
            k[y, x] = 1.0
    return k / k.sum()


def degrade(image, scale=1.0, blur=0.0, travel=0.0, angle=0.0, jpeg=0, sharpen=False):
    """RGB Pillow image through the stress chain; the result has the original size."""
    from PIL import Image, ImageFilter
    from scipy import ndimage
    out = image
    if scale < 1.0:
        small = out.resize((max(1, round(out.width * scale)), max(1, round(out.height * scale))), Image.LANCZOS)
        out = small.resize(out.size, Image.BICUBIC)
    arr = np.asarray(out, dtype=np.float64)
    if travel >= 1.5:
        k = motion_kernel(travel, angle)
        arr = np.stack([ndimage.convolve(arr[..., c], k, mode="reflect") for c in range(3)], axis=-1)
    if blur > 0:
        arr = np.stack([core.gaussian(arr[..., c], blur) for c in range(3)], axis=-1)
    out = Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8))
    if jpeg:
        buf = io.BytesIO()
        out.save(buf, format="JPEG", quality=int(jpeg))
        out = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    if sharpen:
        out = out.filter(ImageFilter.UnsharpMask(radius=max(1.0, min(out.size) / 400), percent=180, threshold=2))
    return out


def region_stats(ref_l, test_l, box, feature_px):
    """Structure at the region's own feature scale: the frame minus its blur at sigma = feature_px, so a large
    mass is judged on its mass and a line of type on its strokes."""
    x0, y0, x1, y1 = box
    a, b = ref_l[y0:y1, x0:x1], test_l[y0:y1, x0:x1]
    ha, hb = (ref_l - core.gaussian(ref_l, feature_px))[y0:y1, x0:x1], (test_l - core.gaussian(test_l, feature_px))[y0:y1, x0:x1]
    sa, sb = ha.std(), hb.std()
    corr = float(np.corrcoef(ha.ravel(), hb.ravel())[0, 1]) if sa > 1e-6 and sb > 1e-6 else (1.0 if sa < 1e-6 and sb < 1e-6 else 0.0)
    ea, eb = float(np.sqrt((ha ** 2).mean())), float(np.sqrt((hb ** 2).mean()))
    return {"feature_px": round(float(feature_px), 2), "structure_correlation": round(corr, 4),
            "contrast_kept": round(float(b.std() / max(a.std(), 1e-6)), 4),
            "feature_energy_kept": round(eb / max(ea, 1e-6), 4) if ea > 0.05 else None}


def parse_region_spec(text, size, source=None):
    """name=x,y,w,h[:role][@feature_px] -> (name, box, role, feature_px); pixels are in the source file's coordinates."""
    feature = None
    if "@" in text:
        text, f = text.rsplit("@", 1)
        feature = float(f)
        if feature <= 0:
            raise ValueError("the @feature size must be positive")
    name, box, role = core.parse_named_region(text, size, source)
    if feature is None:
        feature = max(1.0, min(box[2] - box[0], box[3] - box[1]) / 20.0)
    return name, box, role, feature


def conditions(args):
    scales = [float(v) for v in args.scales.split(",")]
    blurs = [float(v) for v in args.blur.split(",")]
    travels = [float(v) for v in args.travel.split(",")]
    jpegs = [int(v) for v in args.jpeg.split(",")]
    conds = []
    # one-at-a-time sweeps from the baseline, so each axis has its own failure edge
    base = {"scale": 1.0, "blur": 0.0, "travel": 0.0, "jpeg": 0, "sharpen": False}
    conds.append(("baseline", dict(base)))
    for key, vals in (("scale", scales), ("blur", blurs), ("travel", travels), ("jpeg", jpegs)):
        for v in vals:
            if v != base[key]:
                conds.append((f"{key} {v:g}", {**base, key: v}))
    if args.sharpen:
        conds.append(("sharpen", {**base, "sharpen": True}))
    if args.combine:
        for s, b, t, j in itertools.product(scales, blurs, travels, jpegs):
            c = {**base, "scale": s, "blur": b, "travel": t, "jpeg": j}
            if sum(1 for k in ("scale", "blur", "travel", "jpeg") if c[k] != base[k]) >= 2:
                conds.append((f"scale {s:g} blur {b:g} travel {t:g} jpeg {j}", c))
    if len(conds) > args.max_conditions:
        raise ValueError(f"{len(conds)} conditions exceed --max-conditions {args.max_conditions}; shorten the lists or raise the limit")
    return conds


def cmd_raster(args):
    from PIL import Image, ImageDraw
    image = core.fit_image(core.open_rgba(args.image), args.max_side)
    rgb_img = Image.fromarray((core.composite_rgb(image) * 255 + 0.5).astype(np.uint8))
    ref_l = core.lstar_from_rgb(np.asarray(rgb_img, dtype=np.float64) / 255)
    if not args.region:
        raise ValueError("give at least one --region")
    regs = [parse_region_spec(r, rgb_img.size, core.source_size(image)) for r in args.region]
    conds = conditions(args)
    rows, findings, tiles, edges = [], [], [], {}
    for label, c in conds:
        deg = degrade(rgb_img, c["scale"], c["blur"], c["travel"], args.angle, c["jpeg"], c["sharpen"])
        l = core.lstar_from_rgb(np.asarray(deg, dtype=np.float64) / 255)
        row = {"condition": label, "settings": c, "regions": []}
        marked = deg.copy()
        d = ImageDraw.Draw(marked)
        for name, box, role, feature in regs:
            st = region_stats(ref_l, l, box, feature)
            ok = st["structure_correlation"] >= args.min_correlation and (st["feature_energy_kept"] is None or st["feature_energy_kept"] >= args.min_detail)
            st.update({"region": name, "role": role, "survives": bool(ok)})
            row["regions"].append(st)
            d.rectangle(box, outline=(60, 200, 90) if ok else (235, 60, 60), width=max(2, rgb_img.width // 300))
            if not ok and label != "baseline" and (name, label.split()[0]) not in edges:
                edges[(name, label.split()[0])] = label
        rows.append(row)
        tiles.append((marked, label))
    failure_edges = {}
    for (name, axis), label in edges.items():
        failure_edges.setdefault(name, {})[axis] = label
    critical = sorted({(r["region"], row["condition"]) for row in rows for r in row["regions"] if not r["survives"] and r["role"] == "primary"})
    for name, label in critical:
        findings.append(core.finding("FAIL", "primary-region-fails", f"primary region '{name}' fails under {label}",
                                     "move the identity cue to lower-frequency structure, enlarge it, raise its contrast or simplify; do not sharpen the whole frame"))
    for row in rows:
        for r in row["regions"]:
            if not r["survives"] and r["role"] != "primary" and row["condition"] != "baseline":
                findings.append(core.finding("WARN", "support-region-fails", f"{r['role']} region '{r['region']}' fails under {row['condition']}",
                                             "decide whether it may vanish at that condition; if not, enlarge it or move it to a coarser scale"))
    if any(not r["survives"] for r in rows[0]["regions"]):
        findings.append(core.finding("FAIL", "baseline-fails", "a region fails the survival limits with no stress applied",
                                     "the limits or the region box are wrong for this frame; fix them before reading the other conditions"))
    seen, uniq = set(), []
    for f in findings:
        key = (f["code"], f["message"])
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    report = {"tool": "styleframe_stress", "command": "raster", "image": str(args.image), "working_size": list(rgb_img.size),
              "limits": {"min_structure_correlation": args.min_correlation, "min_feature_energy_kept": args.min_detail}, "results": rows,
              "failure_edges": failure_edges, "findings": uniq, "status": core.status_of(uniq),
              "interpretation_boundary": "Measured loss of structure on a pixel grid. It does not say the frame still works; look at the sheet and at real playback."}
    if args.sheet:
        sheet, _ = core.contact_sheet(tiles, min(4, len(tiles)), (320, 240), title="Style-frame stress: green region survives, red fails")
        core.save_image(sheet, args.sheet, args.force)
        report["sheet"] = str(Path(args.sheet).resolve())
    return report


# ---------------------------------------------------------------- geometric estimate
def assess(elements, scales, blur_px=0):
    out = []
    for s in scales:
        rows = []
        for e in elements:
            w, h, detail, travel = float(e["width"]) * s, float(e["height"]) * s, float(e.get("min_detail_px", 1)) * s, float(e.get("travel_px", 0)) * s
            effective = min(w, h, detail) - blur_px - 0.15 * travel
            rows.append({"id": e["id"], "scaled_box": [w, h], "effective_detail_px": effective,
                         "survives": effective >= float(e.get("survival_threshold_px", 1.0)), "role": e.get("role", "support")})
        out.append({"scale": s, "elements": rows, "critical_failures": [r["id"] for r in rows if not r["survives"] and r["role"] == "primary"]})
    return {"conditions": out}


def cmd_elements(args):
    data = core.load_json(args.input)
    elements = data.get("elements")
    if not isinstance(elements, list) or not elements:
        raise ValueError("elements must be a non-empty array")
    for i, e in enumerate(elements):
        for k in ("id", "width", "height"):
            if k not in e:
                raise ValueError(f"elements[{i}] needs {k}")
    res = assess(elements, [float(s) for s in data.get("scales", [1, .5, .25])], float(data.get("blur_px", 0)))
    findings = [core.finding("FAIL", "primary-element-fails", f"{eid} fails at scale {c['scale']}", "enlarge it, give it more contrast or move the cue to a coarser structure")
                for c in res["conditions"] for eid in c["critical_failures"]]
    return {"tool": "styleframe_stress", "command": "elements", **res, "findings": findings, "status": core.status_of(findings),
            "interpretation_boundary": "A geometric planning estimate: smallest detail minus blur minus 0.15 of the travel. It reads no image."}


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image, ImageDraw
    checks = 0
    r = assess([{"id": "eye", "width": 20, "height": 10, "min_detail_px": 3, "role": "primary"}], [1, .25], 1)
    assert len(r["conditions"]) == 2 and r["conditions"][0]["critical_failures"] == [] and r["conditions"][1]["critical_failures"] == ["eye"]
    checks += 1
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        img = Image.new("RGB", (640, 360), (200, 200, 200))
        d = ImageDraw.Draw(img)
        d.ellipse((220, 60, 420, 300), fill=(40, 40, 60))                 # large primary mass
        for i in range(24):                                               # thin one-pixel linework
            d.line((40, 40 + 3 * i, 180, 40 + 3 * i), fill=(30, 30, 30), width=1)
        img.save(td / "frame.png")
        ns = argparse.Namespace(image=str(td / "frame.png"), region=["hero=220,60,200,240:primary", "lines=40,40,140,72:support"], scales="1,0.5,0.2",
                                blur="0,3", travel="0", jpeg="0", sharpen=False, combine=False, max_conditions=24, angle=0.0, min_correlation=0.6,
                                min_detail=0.3, sheet=str(td / "s.png"), report=None, force=False, max_side=MAX_SIDE)
        rep = cmd_raster(ns)
        by = {(row["condition"], reg["region"]): reg["survives"] for row in rep["results"] for reg in row["regions"]}
        assert by[("baseline", "hero")] and by[("baseline", "lines")]
        assert by[("scale 0.2", "hero")] and not by[("scale 0.2", "lines")], by
        assert rep["failure_edges"]["lines"]["scale"] in ("scale 0.5", "scale 0.2") and "hero" not in rep["failure_edges"], rep["failure_edges"]
        assert rep["status"] == "WARN" and (td / "s.png").exists()
        checks += 4
        # a primary region that is only fine lines must turn the report into a FAIL
        ns2 = argparse.Namespace(**{**vars(ns), "region": ["lines=40,40,140,72:primary"], "sheet": None})
        assert cmd_raster(ns2)["status"] == "FAIL"
        checks += 1
        # the conditions really degrade: blur lowers fine detail, jpeg keeps size
        a = degrade(img, blur=3.0)
        assert a.size == img.size
        l0, l1 = core.lstar_from_rgb(np.asarray(img, dtype=np.float64) / 255), core.lstar_from_rgb(np.asarray(a, dtype=np.float64) / 255)
        assert region_stats(l0, l1, (40, 40, 180, 112), 1.0)["feature_energy_kept"] < 0.5
        assert degrade(img, jpeg=20).size == img.size
        checks += 2
        try:
            cmd_raster(ns)
            raise AssertionError("existing sheet was overwritten")
        except FileExistsError:
            checks += 1
        (td / "e.json").write_text(json.dumps({"elements": [{"id": "eye", "width": 20, "height": 10, "min_detail_px": 3, "role": "primary"}], "scales": [1, 0.25], "blur_px": 1}))
        rep = cmd_elements(argparse.Namespace(input=str(td / "e.json")))
        assert rep["status"] == "FAIL"
        checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")
    r = sub.add_parser("raster", help="stress a real frame")
    r.add_argument("image")
    r.add_argument("--region", action="append", help="name=x,y,w,h[:role][@feature_px] (repeatable); feature_px is the smallest feature to keep "
                   "(default one twentieth of the region's short side)")
    r.add_argument("--scales", default="1,0.5,0.25", help="fractions of the frame size, viewed back at full size")
    r.add_argument("--blur", default="0,2,4", help="Gaussian blur sigmas in pixels at the working size")
    r.add_argument("--travel", default="0,12", help="linear motion-blur lengths in pixels")
    r.add_argument("--angle", type=float, default=0.0, help="motion direction in degrees (0 is rightward)")
    r.add_argument("--jpeg", default="0,35", help="JPEG qualities (0 means none)")
    r.add_argument("--sharpen", action="store_true", help="add a sharpened condition")
    r.add_argument("--combine", action="store_true", help="also test combinations of two or more stresses")
    r.add_argument("--max-conditions", type=int, default=24)
    r.add_argument("--min-correlation", type=float, default=0.6, help="smallest correlation of a region's structure with the unstressed frame")
    r.add_argument("--min-detail", type=float, default=0.3, help="smallest fraction of the region's feature-scale energy that must remain")
    r.add_argument("--max-side", type=int, default=MAX_SIDE)
    r.add_argument("--sheet", help="write the stressed frames with regions marked here (PNG)")
    r.add_argument("--report", help="also write the JSON report here")
    r.add_argument("--force", action="store_true", help="replace existing output files")
    e = sub.add_parser("elements", help="geometric estimate from element boxes")
    e.add_argument("--input", required=True)
    e.add_argument("--report", help="also write the JSON report here")
    e.add_argument("--force", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose raster or elements (or --self-test)")
    try:
        report = {"raster": cmd_raster, "elements": cmd_elements}[args.command](args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
