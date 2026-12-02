#!/usr/bin/env python3
"""Value grouping, squint tests and the value-first composition ladder for a still or frame.

Subcommands
  groups  Compress an image into N tones (natural breaks, quantile or equal-interval groups of CIE L*),
          write the N-tone image, and report each group's range and coverage. With --focal and --plane
          regions it also reports whether the focal region separates from its surround and whether
          depth planes merge into one group.
  squint  Blur the image by a fraction of its short side (so the test means the same at any size),
          write the squinted views, and report how many dominant masses remain and how much of the
          focal contrast survives.
  ladder  Build the value-first ladder: 2 tones, 3 tones, N tones, greyscale, finished. Report the
          first rung at which the intended read exists and whether it depends on hue or finish alone.
          It also renders protan, deutan and tritan simulations of the finished frame (Machado, Oliveira
          and Fernandes 2009, severity 1.0, in linear sRGB) and reports the focal colour difference in each.

Regions are x,y,w,h in pixels, or n:x,y,w,h as fractions of the frame. Pixels are read in the coordinates of the file you pass in, whatever working size the tool measures at. Results are diagnostic
simplifications of an image, not a model of human vision; greyscale is not a colour-vision simulation,
which is why ladder renders the three simulated views as well.
Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.

Usage
  value_structure.py groups IMAGE --levels 4 [--method natural|quantile|interval] [--focal n:.4,.3,.2,.3]
        [--plane sky=n:0,0,1,.3 --plane ground=n:0,.7,1,.3] [--output groups.png] [--report r.json] [--force]
  value_structure.py squint IMAGE --blurs 0.01,0.02,0.04 --focal REGION --sheet squint.png [--report r.json]
  value_structure.py ladder IMAGE --focal REGION --levels 5 --sheet ladder.png [--report r.json]
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402

MAX_SIDE = 1400


# ---------------------------------------------------------------- grouping
def group_edges(lstar, levels, method):
    flat = lstar.ravel()
    if levels < 2:
        raise ValueError("levels must be at least 2")
    if method == "interval":
        lo, hi = float(flat.min()), float(flat.max())
        return np.linspace(lo, hi, levels + 1)
    if method == "quantile":
        e = np.quantile(flat, np.linspace(0, 1, levels + 1))
        return np.maximum.accumulate(e)
    if method == "natural":
        hist, bins = np.histogram(flat, bins=400, range=(0, 100))
        mid = (bins[:-1] + bins[1:]) / 2
        centres = np.quantile(flat, (np.arange(levels) + 0.5) / levels)
        for _ in range(200):
            cuts = (centres[:-1] + centres[1:]) / 2
            idx = np.digitize(mid, cuts)
            new = np.array([(mid[idx == k] * hist[idx == k]).sum() / max(hist[idx == k].sum(), 1) if hist[idx == k].sum() else centres[k]
                            for k in range(levels)])
            if np.allclose(new, centres, atol=1e-4):
                break
            centres = new
        cuts = (centres[:-1] + centres[1:]) / 2
        return np.concatenate([[0.0], cuts, [100.0]])
    raise ValueError(f"unknown method {method!r}; use natural, quantile or interval")


def assign_groups(lstar, edges):
    return np.clip(np.digitize(lstar, edges[1:-1]), 0, len(edges) - 2)


def group_image(lstar, labels, levels):
    means = np.array([lstar[labels == k].mean() if (labels == k).any() else np.nan for k in range(levels)])
    tone = np.where(np.isnan(means), 50.0, means)
    return core.lstar_to_gray(tone[labels]), means


# Machado, Oliveira and Fernandes (2009), severity 1.0, applied in linear sRGB
CVD = {"protan": np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]),
       "deutan": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]),
       "tritan": np.array([[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]])}


def simulate_cvd(rgb, kind):
    """Encoded sRGB (h, w, 3) in 0..1 -> the same frame as seen with full protan, deutan or tritan colour vision."""
    return core.linear_to_srgb(core.srgb_to_linear(rgb) @ CVD[kind].T)


def ring_mask(shape, box, margin_scale=0.5):
    x0, y0, x1, y1 = box
    mw, mh = int(round((x1 - x0) * margin_scale)), int(round((y1 - y0) * margin_scale))
    outer = np.zeros(shape, bool)
    outer[max(0, y0 - mh): min(shape[0], y1 + mh), max(0, x0 - mw): min(shape[1], x1 + mw)] = True
    inner = np.zeros(shape, bool)
    inner[y0:y1, x0:x1] = True
    return inner, outer & ~inner


def focal_metrics(lstar, labels, box, min_delta):
    inner, ring = ring_mask(lstar.shape, box)
    if not ring.any():
        ring = ~inner
    fm, sm = float(lstar[inner].mean()), float(lstar[ring].mean())
    fmode = int(np.bincount(labels[inner]).argmax())
    smode = int(np.bincount(labels[ring]).argmax())
    delta = fm - sm
    return {"focal_mean_L": round(fm, 2), "surround_mean_L": round(sm, 2), "delta_L": round(delta, 2),
            "focal_modal_group": fmode, "surround_modal_group": smode,
            "separated": bool(fmode != smode and abs(delta) >= min_delta)}


def dominant_masses(lstar, min_fraction=0.015):
    from scipy import ndimage
    threshold = float(np.median(lstar))
    out = []
    for polarity, m in (("light", lstar > threshold), ("dark", lstar <= threshold)):
        labels, n = ndimage.label(m, structure=np.ones((3, 3)))
        if n:
            sizes = ndimage.sum(m, labels, index=np.arange(1, n + 1)) / m.size
            out.extend({"polarity": polarity, "area_fraction": round(float(s), 4)} for s in sizes if s >= min_fraction)
    return sorted(out, key=lambda r: -r["area_fraction"])


def load(args):
    bg = tuple(int(v) for v in args.background.split(","))
    lstar, rgb, image = core.load_lstar(args.image, bg, max_side=args.max_side)
    return lstar, rgb, image


def regions(args, size, image):
    src = core.source_size(image)
    focal = core.parse_region(args.focal, size, src) if getattr(args, "focal", None) else None
    planes = [core.parse_named_region(p, size, src) for p in (getattr(args, "plane", None) or [])]
    return focal, planes


# ---------------------------------------------------------------- commands
def cmd_groups(args):
    lstar, _, image = load(args)
    edges = group_edges(lstar, args.levels, args.method)
    labels = assign_groups(lstar, edges)
    gray, means = group_image(lstar, labels, args.levels)
    findings = []
    groups = []
    for k in range(args.levels):
        cover = float((labels == k).mean())
        groups.append({"group": k, "L_low": round(float(edges[k]), 2), "L_high": round(float(edges[k + 1]), 2),
                       "mean_L": None if np.isnan(means[k]) else round(float(means[k]), 2), "coverage": round(cover, 4)})
        if cover < 0.01:
            findings.append(core.finding("WARN", "sparse-group", f"group {k} covers {cover:.1%} of the frame",
                                         "merge it with a neighbour or accept it as a deliberate accent"))
    if max(g["coverage"] for g in groups) > 0.7:
        findings.append(core.finding("WARN", "one-group-dominates", "one value group covers more than 70% of the frame",
                                     "check the frame is not a single flat tone; widen the value range or accept a deliberately quiet image"))
    focal, planes = regions(args, (lstar.shape[1], lstar.shape[0]), image)
    report = {"tool": "value_structure", "command": "groups", "image": str(args.image), "levels": args.levels,
              "method": args.method, "size": [lstar.shape[1], lstar.shape[0]], "groups": groups,
              "L_range": [round(float(lstar.min()), 2), round(float(lstar.max()), 2)]}
    if focal:
        fm = focal_metrics(lstar, labels, focal, args.min_delta)
        report["focal"] = {"region": list(focal), **fm}
        if not fm["separated"]:
            findings.append(core.finding("FAIL" if args.require_focal else "WARN", "focal-not-separated",
                                         f"the focal region sits in the same group as its surround or differs by only {abs(fm['delta_L']):.1f} L*",
                                         "repair the value structure (darken or lighten the focal mass or its ground) before adding finish"))
    pl = []
    for name, box, role in planes:
        inner, _ = ring_mask(lstar.shape, box, 0.0)
        pl.append({"plane": name, "role": role, "region": list(box), "mean_L": round(float(lstar[inner].mean()), 2),
                   "modal_group": int(np.bincount(labels[inner]).argmax())})
    for i in range(len(pl)):
        for j in range(i + 1, len(pl)):
            if pl[i]["modal_group"] == pl[j]["modal_group"] and abs(pl[i]["mean_L"] - pl[j]["mean_L"]) < args.min_delta:
                findings.append(core.finding("WARN", "planes-merge", f"planes {pl[i]['plane']} and {pl[j]['plane']} fall in the same value group",
                                             "separate the depth planes by value (atmosphere, light or local tone) before relying on colour"))
    if pl:
        report["planes"] = pl
    if args.output:
        core.save_image(core.array_to_image(gray), args.output, args.force)
        report["output"] = str(Path(args.output).resolve())
    report["findings"] = findings
    report["status"] = core.status_of(findings)
    return report


def cmd_squint(args):
    lstar, _, image = load(args)
    blurs = [core.finite(float(v), "blur", 0.0, 0.5) for v in args.blurs.split(",")]
    short = min(lstar.shape)
    focal, _ = regions(args, (lstar.shape[1], lstar.shape[0]), image)
    rows, tiles, findings = [], [], []
    base_delta = None
    for frac in [0.0] + blurs:
        blurred = core.gaussian(lstar, frac * short) if frac else lstar
        labels = (blurred > np.median(blurred)).astype(int)
        row = {"blur_fraction": frac, "sigma_px": round(frac * short, 2), "masses": dominant_masses(blurred)}
        row["mass_count"] = len(row["masses"])
        if focal:
            inner, ring = ring_mask(lstar.shape, focal)
            row["focal_delta_L"] = round(float(blurred[inner].mean() - blurred[ring].mean()), 2)
            if frac == 0.0:
                base_delta = row["focal_delta_L"]
            elif base_delta:
                row["focal_contrast_kept"] = round(abs(row["focal_delta_L"]) / max(abs(base_delta), 1e-6), 3)
        rows.append(row)
        tiles.append((core.array_to_image(core.lstar_to_gray(blurred)), f"blur {frac:.3f} (sigma {frac * short:.1f}px)"))
    if focal and base_delta is not None:
        worst = min((r.get("focal_contrast_kept", 1.0) for r in rows), default=1.0)
        if worst < 0.35:
            findings.append(core.finding("WARN", "focal-lost-when-squinting", f"only {worst:.0%} of the focal contrast survives the strongest blur",
                                         "the hierarchy lives in fine detail; strengthen the focal mass or value gap and repeat"))
    if any(r["mass_count"] == 0 for r in rows):
        findings.append(core.finding("WARN", "no-dominant-mass", "a blurred view has no mass covering 1.5% of the frame",
                                     "the image is noise at this scale; group the detail into larger masses"))
    report = {"tool": "value_structure", "command": "squint", "image": str(args.image), "short_side_px": short, "results": rows,
              "findings": findings, "status": core.status_of(findings)}
    if args.sheet:
        sheet, _ = core.contact_sheet(tiles, min(4, len(tiles)), (320, 240), title="Squint test: blur as a fraction of the short side")
        core.save_image(sheet, args.sheet, args.force)
        report["sheet"] = str(Path(args.sheet).resolve())
    return report


def cmd_ladder(args):
    lstar, rgb, image = load(args)
    focal, _ = regions(args, (lstar.shape[1], lstar.shape[0]), image)
    rungs, tiles, findings = [], [], []
    for name, n in (("2-tone mass", 2), ("3-tone", 3), (f"{args.levels}-tone", args.levels)):
        labels = assign_groups(lstar, group_edges(lstar, n, "natural"))
        gray, _ = group_image(lstar, labels, n)
        row = {"rung": name}
        if focal:
            row.update(focal_metrics(lstar, labels, focal, args.min_delta))
        rungs.append(row)
        tiles.append((core.array_to_image(gray), name))
    labels = assign_groups(lstar, group_edges(lstar, 8, "natural"))
    row = {"rung": "greyscale"}
    if focal:
        row.update(focal_metrics(lstar, labels, focal, args.min_delta))
    rungs.append(row)
    tiles.append((core.array_to_image(core.lstar_to_gray(lstar)), "greyscale"))
    finished = {"rung": "finished"}
    if focal:
        lab = core.lab_from_rgb(rgb)
        inner, ring = ring_mask(lstar.shape, focal)
        de = float(np.linalg.norm(lab[inner].mean(axis=0) - lab[ring].mean(axis=0)))
        finished.update({"delta_E76": round(de, 2), "delta_L": rungs[-1]["delta_L"]})
    rungs.append(finished)
    tiles.append((image.convert("RGB"), "finished"))
    vision = []
    for kind in CVD:
        sim = simulate_cvd(rgb, kind)
        row = {"view": kind}
        if focal:
            slab = core.lab_from_rgb(sim)
            row["delta_E76"] = round(float(np.linalg.norm(slab[inner].mean(axis=0) - slab[ring].mean(axis=0))), 2)
        vision.append(row)
        tiles.append((core.array_to_image(np.round(sim * 255).astype(np.uint8)), f"{kind} simulation"))
    if focal:
        carried = [r["rung"] for r in rungs[:4] if r.get("separated")]
        first = carried[0] if carried else None
        report_first = first or "none"
        if not carried:
            colour_only = finished["delta_E76"] >= 20 and abs(finished["delta_L"]) < args.min_delta
            findings.append(core.finding("WARN" if not args.require_focal else "FAIL", "read-depends-on-finish",
                                         "the focal region does not separate from its surround at any value rung"
                                         + (" and is carried by hue alone" if colour_only else ""),
                                         "give the focal mass its own value or restructure the masses; do not rely on colour, bloom or detail to carry the read"))
        elif first not in ("2-tone mass", "3-tone"):
            findings.append(core.finding("WARN", "read-arrives-late", f"the read first appears at the {first} rung",
                                         "simplify the value masses so the first two rungs already carry the intended first read"))
        lost = [v["view"] for v in vision if v["delta_E76"] < args.min_delta]
        if not carried and lost:
            findings.append(core.finding("WARN", "read-lost-under-colour-vision-simulation",
                                         f"with no value gap, the focal colour difference falls below {args.min_delta:g} under the {' and '.join(lost)} simulation{'s' if len(lost) > 1 else ''}",
                                         "give the focal region a value gap, or a shape, spacing or timing cue that does not depend on hue, and run ladder again"))
    else:
        report_first = None
        findings.append(core.finding("WARN", "no-focal-region", "no focal region given; rung separation was not measured",
                                     "pass --focal with the region that must own the first read"))
    report = {"tool": "value_structure", "command": "ladder", "image": str(args.image), "rungs": rungs,
              "colour_vision": vision, "colour_vision_model": "Machado, Oliveira and Fernandes 2009, severity 1.0, linear sRGB",
              "first_rung_that_carries_the_read": report_first, "findings": findings, "status": core.status_of(findings)}
    if args.sheet:
        sheet, _ = core.contact_sheet(tiles, min(3, len(tiles)), (360, 270), title="Value-first ladder")
        core.save_image(sheet, args.sheet, args.force)
        report["sheet"] = str(Path(args.sheet).resolve())
    return report


# ---------------------------------------------------------------- self-test
def _fixture(path):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (400, 300), (120, 120, 120))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 400, 100), fill=(70, 70, 70))
    d.ellipse((150, 110, 250, 210), fill=(225, 225, 225))
    rng = np.random.default_rng(3)
    arr = np.asarray(img, dtype=np.float64) + rng.normal(0, 6, (300, 400, 1))
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(path)
    hue = Image.new("RGB", (400, 300), (150, 120, 60))
    ImageDraw.Draw(hue).ellipse((150, 110, 250, 210), fill=(60, 128, 190))
    hue.save(str(path) + ".hue.png")
    # red against green at nearly the same lightness: separate in colour, lost under protan and deutan
    rg = Image.new("RGB", (400, 300), (170, 110, 90))
    ImageDraw.Draw(rg).ellipse((150, 110, 250, 210), fill=(105, 140, 95))
    rg.save(str(path) + ".rg.png")


def self_test():
    checks = 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        _fixture(td / "f.png")
        ns = argparse.Namespace(image=str(td / "f.png"), levels=3, method="natural", background="255,255,255", max_side=MAX_SIDE,
                                focal="150,110,100,100", plane=["sky=0,0,400,90", "floor=0,220,400,80"], output=str(td / "g.png"),
                                force=False, min_delta=10.0, require_focal=False)
        rep = cmd_groups(ns)
        assert rep["focal"]["separated"], rep
        assert abs(sum(g["coverage"] for g in rep["groups"]) - 1) < 1e-6
        assert (td / "g.png").exists()
        checks += 3
        # equal-population groups really split the data evenly
        from PIL import Image
        Image.fromarray(np.tile(np.linspace(0, 255, 600).astype(np.uint8), (40, 1))).save(td / "grad.png")
        rep = cmd_groups(argparse.Namespace(**{**vars(ns), "image": str(td / "grad.png"), "method": "quantile", "output": None,
                                               "focal": None, "plane": None}))
        assert all(abs(g["coverage"] - 1 / 3) < 0.01 for g in rep["groups"]), rep["groups"]
        checks += 1
        ns.method, ns.output = "natural", None
        rep = cmd_squint(argparse.Namespace(image=str(td / "f.png"), blurs="0.02,0.08", background="255,255,255", max_side=MAX_SIDE,
                                            focal="150,110,100,100", sheet=str(td / "s.png"), force=False))
        assert rep["results"][1]["focal_contrast_kept"] > 0.3 and (td / "s.png").exists()
        checks += 2
        rep = cmd_ladder(argparse.Namespace(image=str(td / "f.png"), levels=5, background="255,255,255", max_side=MAX_SIDE,
                                            focal="150,110,100,100", sheet=str(td / "l.png"), force=False, min_delta=10.0, require_focal=False))
        assert rep["first_rung_that_carries_the_read"] in ("2-tone mass", "3-tone"), rep["first_rung_that_carries_the_read"]
        assert not any(f["code"] == "read-arrives-late" for f in rep["findings"])
        checks += 1
        rep = cmd_ladder(argparse.Namespace(image=str(td / "f.png.hue.png"), levels=5, background="255,255,255", max_side=MAX_SIDE,
                                            focal="150,110,100,100", sheet=None, force=False, min_delta=10.0, require_focal=False))
        assert any(f["code"] == "read-depends-on-finish" for f in rep["findings"]), rep["findings"]
        # orange against blue survives every simulation, so only the finish warning fires
        assert not any(f["code"] == "read-lost-under-colour-vision-simulation" for f in rep["findings"]), rep["findings"]
        checks += 2
        rep = cmd_ladder(argparse.Namespace(image=str(td / "f.png.rg.png"), levels=5, background="255,255,255", max_side=MAX_SIDE,
                                            focal="150,110,100,100", sheet=str(td / "rg.png"), force=False, min_delta=10.0, require_focal=False))
        lost = [f for f in rep["findings"] if f["code"] == "read-lost-under-colour-vision-simulation"]
        assert lost and "deutan" in lost[0]["message"] and "tritan" not in lost[0]["message"], rep["findings"]
        assert {v["view"] for v in rep["colour_vision"]} == {"protan", "deutan", "tritan"} and (td / "rg.png").exists()
        checks += 2
        try:
            cmd_groups(argparse.Namespace(**{**vars(ns), "output": str(td / "g.png"), "method": "natural"}))
            raise AssertionError("existing output was overwritten")
        except FileExistsError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def common(p):
        p.add_argument("image")
        p.add_argument("--background", default="255,255,255", help="R,G,B composited under transparency (default 255,255,255)")
        p.add_argument("--max-side", type=int, default=MAX_SIDE, help="downscale the longer side to this many pixels before measuring")
        p.add_argument("--focal", help="region that must own the first read: x,y,w,h or n:x,y,w,h")
        p.add_argument("--min-delta", type=float, default=10.0, help="smallest focal-to-surround difference in L* that counts as separated")
        p.add_argument("--require-focal", action="store_true", help="make a missing focal separation a FAIL instead of a WARN")
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")

    g = sub.add_parser("groups", help="compress to N tones and report coverage")
    common(g)
    g.add_argument("--levels", type=int, default=4)
    g.add_argument("--method", default="natural", choices=["natural", "quantile", "interval"])
    g.add_argument("--plane", action="append", help="depth plane as name=x,y,w,h (repeatable)")
    g.add_argument("--output", help="write the N-tone image here (PNG)")
    s = sub.add_parser("squint", help="blur as a fraction of the short side")
    common(s)
    s.add_argument("--blurs", default="0.01,0.02,0.04")
    s.add_argument("--sheet", help="write the squint sheet here (PNG)")
    ld = sub.add_parser("ladder", help="2-tone, 3-tone, N-tone, greyscale, finished, and colour-vision simulations")
    common(ld)
    ld.add_argument("--levels", type=int, default=5)
    ld.add_argument("--sheet", help="write the ladder sheet here (PNG)")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose groups, squint or ladder (or --self-test)")
    try:
        report = {"groups": cmd_groups, "squint": cmd_squint, "ladder": cmd_ladder}[args.command](args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
