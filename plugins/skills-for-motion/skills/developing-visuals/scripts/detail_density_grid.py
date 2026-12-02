#!/usr/bin/env python3
"""Map where an image carries detail, check a pass-by-pass density build, and tally authored detail counts.

Subcommands
  map      Measure local detail in three spatial bands (macro structure, meso construction, micro accent),
           local contrast and colour variety, combine them into a density map, and report it by grid cell:
           peaks, protected quiet cells, whether the focal region owns the densest area, whether detail
           sits in fast-moving regions (with --prev), and how density compares with intended importance
           (with --importance).
  passes   Compare successive builds of one design (masses, then construction, then accents). Each pass
           must add a different kind of information; a construction pass that barely differs from the mass
           pass while the accent pass changes a lot is a missing meso layer.
  regions  Authored detail counts per region (the earlier tool's action): detail per area and per unit of
           priority, ranked. Counts are bookkeeping, not measurement of an image.

Bands are set relative to the short side so the map means the same at any size: micro about 0.12 percent,
meso 0.5 percent and macro 2 percent of the short side (override with --sigmas micro,meso,macro in pixels).
Regions are x,y,w,h in pixels or n:x,y,w,h as fractions. Pixels are read in the coordinates of the file you pass in, whatever working size the tool measures at. A density map is a diagnostic overlay, not a
measure of richness or salience. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.

Usage
  detail_density_grid.py map IMAGE [--grid 8x6] [--focal REGION] [--prev PREV.png] [--importance MASK.png]
        [--output heat.png] [--overlay] [--report r.json] [--force]
  detail_density_grid.py passes PASS_A.png PASS_B.png [PASS_C.png ...] [--sheet diff.png]
  detail_density_grid.py regions SPEC.json     (also accepted without the word regions)
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402

MAX_SIDE = 1400
BANDS = ("micro", "meso", "macro")


# ---------------------------------------------------------------- bands
def band_sigmas(short, override=None):
    if override:
        s = [float(v) for v in override.split(",")]
        if len(s) != 3 or not (0 < s[0] < s[1] < s[2]):
            raise ValueError("--sigmas must be three increasing pixel values: micro,meso,macro")
        return tuple(s)
    return (max(0.8, 0.0012 * short), max(2.0, 0.005 * short), max(6.0, 0.02 * short))


def band_responses(lstar, sigmas):
    s1, s2, s3 = sigmas
    g0, g1, g2, g3 = lstar, core.gaussian(lstar, s1), core.gaussian(lstar, s2), core.gaussian(lstar, s3)
    return {"micro": g0 - g1, "meso": g1 - g2, "macro": g2 - g3}


def local_rms(response, window_sigma):
    return np.sqrt(np.maximum(core.gaussian(response ** 2, window_sigma), 0))


def norm01(a, high=99.0):
    top = float(np.percentile(a, high))
    return np.clip(a / top, 0, 1) if top > 1e-9 else np.zeros_like(a)


def cell_means(a, cols, rows):
    h, w = a.shape
    out = np.zeros((rows, cols))
    for r in range(rows):
        for c in range(cols):
            sub = a[r * h // rows:(r + 1) * h // rows, c * w // cols:(c + 1) * w // cols]
            out[r, c] = float(sub.mean()) if sub.size else 0.0
    return out


def parse_grid(text):
    c, r = text.lower().split("x")
    c, r = int(c), int(r)
    if c < 2 or r < 2:
        raise ValueError("--grid needs at least 2x2 cells")
    return c, r


def parse_weights(text):
    w = {"micro": 0.35, "meso": 0.30, "contrast": 0.20, "chroma": 0.15}
    for part in (text.split(",") if text else []):
        k, v = part.split("=")
        if k not in w:
            raise ValueError(f"unknown weight {k!r}; use micro, meso, contrast, chroma")
        w[k] = float(v)
    return w


# ---------------------------------------------------------------- map
def density_map(lstar, rgb, sigmas, weights):
    resp = band_responses(lstar, sigmas)
    win = sigmas[1] * 2
    energy = {k: norm01(local_rms(resp[k], win)) for k in BANDS}
    contrast = norm01(np.sqrt(np.maximum(core.gaussian(lstar ** 2, sigmas[2]) - core.gaussian(lstar, sigmas[2]) ** 2, 0)))
    lab = core.lab_from_rgb(rgb)
    chroma = np.hypot(lab[..., 1], lab[..., 2])
    variety = norm01(np.sqrt(np.maximum(core.gaussian(chroma ** 2, sigmas[2]) - core.gaussian(chroma, sigmas[2]) ** 2, 0)))
    total = sum(weights.values()) or 1.0
    info = (weights["micro"] * energy["micro"] + weights["meso"] * energy["meso"] + weights["contrast"] * contrast + weights["chroma"] * variety) / total
    return info, energy


def cmd_map(args):
    lstar, rgb, image = core.load_lstar(args.image, max_side=args.max_side)
    short = min(lstar.shape)
    sig = band_sigmas(short, args.sigmas)
    weights = parse_weights(args.weights)
    info, energy = density_map(lstar, rgb, sig, weights)
    cols, rows = parse_grid(args.grid)
    grid = cell_means(info, cols, rows)
    findings = []
    mean, sd = float(grid.mean()), float(grid.std())
    cv = sd / max(mean, 1e-9)
    peaks = [{"cell": [int(c), int(r)], "density": round(float(grid[r, c]), 4)}
             for r, c in sorted(np.ndindex(rows, cols), key=lambda rc: -grid[rc])[:5] if grid[r, c] >= mean + 0.5 * sd]
    quiet = [[int(c), int(r)] for r, c in np.ndindex(rows, cols) if grid[r, c] <= np.percentile(grid, 25)]
    if cv < 0.25:
        findings.append(core.finding("WARN", "equal-detail-everywhere", f"density varies by only {cv:.0%} across the grid",
                                     "pick one or two intended peaks, quiet the support areas and keep some protected low-competition cells"))
    report = {"tool": "detail_density_grid", "command": "map", "image": str(args.image), "working_size": [lstar.shape[1], lstar.shape[0]],
              "sigmas_px": {"micro": round(sig[0], 2), "meso": round(sig[1], 2), "macro": round(sig[2], 2)}, "weights": weights,
              "grid": {"columns": cols, "rows": rows, "density": [[round(float(v), 4) for v in row] for row in grid],
                       "micro": [[round(float(v), 4) for v in row] for row in cell_means(energy["micro"], cols, rows)],
                       "meso": [[round(float(v), 4) for v in row] for row in cell_means(energy["meso"], cols, rows)],
                       "macro": [[round(float(v), 4) for v in row] for row in cell_means(energy["macro"], cols, rows)]},
              "mean_density": round(mean, 4), "variation": round(cv, 3), "peaks": peaks, "quiet_cells_bottom_quartile": quiet}
    if args.focal:
        x0, y0, x1, y1 = core.parse_region(args.focal, (lstar.shape[1], lstar.shape[0]), core.source_size(image))
        inner = np.zeros(info.shape, bool)
        inner[y0:y1, x0:x1] = True
        f_in, f_out = float(info[inner].mean()), float(info[~inner].mean()) if (~inner).any() else 0.0
        report["focal"] = {"region": [x0, y0, x1, y1], "mean_density": round(f_in, 4), "elsewhere_mean_density": round(f_out, 4), "ratio": round(f_in / max(f_out, 1e-9), 3)}
        top_cell = np.unravel_index(int(np.argmax(grid)), grid.shape)
        centre = ((top_cell[1] + 0.5) * lstar.shape[1] / cols, (top_cell[0] + 0.5) * lstar.shape[0] / rows)
        in_focal = x0 <= centre[0] <= x1 and y0 <= centre[1] <= y1
        report["focal"]["densest_cell_inside_focal"] = bool(in_focal)
        if f_in < f_out or not in_focal:
            findings.append(core.finding("WARN", "focal-not-densest", "the densest area of the frame lies outside the focal region" if not in_focal else "the focal region is quieter than the rest",
                                         "reduce support detail (group, soften, lower contrast) or move the information peak onto the focal subject"))
        rivals = [p for p in peaks if not (x0 <= (p["cell"][0] + 0.5) * lstar.shape[1] / cols <= x1 and y0 <= (p["cell"][1] + 0.5) * lstar.shape[0] / rows <= y1)
                  and p["density"] >= 0.9 * float(grid[max(0, int(y0 * rows / lstar.shape[0])):int(math.ceil(y1 * rows / lstar.shape[0])),
                                                       max(0, int(x0 * cols / lstar.shape[1])):int(math.ceil(x1 * cols / lstar.shape[1]))].max())]
        if rivals:
            report["focal"]["competing_peaks"] = rivals
    if args.prev:
        plstar, _, _ = core.load_lstar(args.prev, max_side=args.max_side)
        if plstar.shape != lstar.shape:
            raise ValueError("--prev must have the same size as the image")
        motion = norm01(core.gaussian(np.abs(lstar - plstar), sig[1] * 2))
        mgrid = cell_means(motion, cols, rows)
        micro_grid = cell_means(energy["micro"], cols, rows)
        fast = [[int(c), int(r)] for r, c in np.ndindex(rows, cols)
                if mgrid[r, c] >= np.percentile(mgrid, 75) and micro_grid[r, c] >= np.percentile(micro_grid, 75) and mgrid[r, c] > 0.05]
        report["motion"] = {"grid": [[round(float(v), 4) for v in row] for row in mgrid], "fast_and_fine_cells": fast}
        if fast:
            findings.append(core.finding("WARN", "fine-detail-in-fast-region", f"{len(fast)} cells are both fast-moving and carry fine detail",
                                         "reduce or stabilise detail in fast regions, or keep the identity cue in lower-frequency structure"))
    if args.importance:
        from PIL import Image
        imp = np.asarray(Image.open(args.importance).convert("L").resize((lstar.shape[1], lstar.shape[0]), Image.BILINEAR), dtype=np.float64) / 255.0
        igrid = cell_means(imp, cols, rows)
        flat_a, flat_b = grid.ravel(), igrid.ravel()
        ra, rb = flat_a.argsort().argsort().astype(float), flat_b.argsort().argsort().astype(float)
        rho = float(np.corrcoef(ra, rb)[0, 1]) if ra.std() > 0 and rb.std() > 0 else 0.0
        redundant = [[int(c), int(r)] for r, c in np.ndindex(rows, cols) if grid[r, c] >= mean + 0.5 * sd and igrid[r, c] <= np.percentile(igrid, 30)]
        report["importance"] = {"rank_correlation": round(rho, 3), "high_detail_low_importance_cells": redundant}
        if rho < 0.2 or redundant:
            findings.append(core.finding("WARN", "detail-ignores-importance", f"density rank correlation with intended importance is {rho:.2f}; {len(redundant)} busy cells are low-importance",
                                         "suppress the redundant clusters (lower contrast, group, defocus) and move the information to what matters"))
    if args.output:
        heat = core.heat_rgb(info)
        if args.overlay:
            heat = (0.55 * heat + 0.45 * np.asarray(image.convert("RGB"), dtype=np.float64)).astype(np.uint8)
        core.save_image(core.array_to_image(heat), args.output, args.force)
        report["output"] = str(Path(args.output).resolve())
    report["findings"], report["status"] = findings, core.status_of(findings)
    report["interpretation_boundary"] = "Density is a diagnostic overlay of band energy, contrast and colour variety. It does not measure richness, salience or story value."
    return report


# ---------------------------------------------------------------- passes
def cmd_passes(args):
    if len(args.inputs) < 2:
        raise ValueError("passes needs at least two images")
    loaded = [core.load_lstar(p, max_side=args.max_side) for p in args.inputs]
    if any(l[0].shape != loaded[0][0].shape for l in loaded):
        raise ValueError("all passes must have the same size")
    short = min(loaded[0][0].shape)
    sig = band_sigmas(short, args.sigmas)
    resp = [band_responses(l[0], sig) for l in loaded]
    levels, findings = [], []
    for i, r in enumerate(resp):
        levels.append({"pass": i, "file": Path(args.inputs[i]).name, **{b: round(float(np.sqrt((r[b] ** 2).mean())), 3) for b in BANDS},
                       "mean_L": round(float(loaded[i][0].mean()), 2)})
    added = []
    for i in range(1, len(resp)):
        diff = loaded[i][0] - loaded[i - 1][0]
        dr = band_responses(diff, sig)
        row = {"from": i - 1, "to": i, "mean_abs_L_change": round(float(np.abs(diff).mean()), 3),
               **{b: round(float(np.sqrt((dr[b] ** 2).mean())), 3) for b in BANDS}}
        total = sum(row[b] for b in BANDS) or 1e-9
        row["share"] = {b: round(row[b] / total, 3) for b in BANDS}
        added.append(row)
        if row["mean_abs_L_change"] < args.min_change:
            findings.append(core.finding("WARN", "pass-adds-nothing", f"pass {i} differs from pass {i - 1} by {row['mean_abs_L_change']:.2f} L* on average",
                                         "each pass must add a different kind of information; rebuild this pass or remove it"))
    if len(added) >= 2:
        a, b = added[0], added[-1]
        va, vb = np.array([a[x] for x in BANDS]), np.array([b[x] for x in BANDS])
        cos = float(va @ vb / max(np.linalg.norm(va) * np.linalg.norm(vb), 1e-9))
        if a["mean_abs_L_change"] < args.min_change * 2 and b["mean_abs_L_change"] > a["mean_abs_L_change"] * 3:
            findings.append(core.finding("WARN", "missing-meso-layer", "the construction pass barely differs from the mass pass while the accent pass changes a lot",
                                         "add the intermediate divisions (assembly, openings, joints, circulation, layout groups) before restoring finish"))
        if cos > 0.97:
            findings.append(core.finding("WARN", "same-kind-of-information", f"the first and last passes add the same band profile (similarity {cos:.2f})",
                                         "make the passes add different information: masses, then construction, then accents"))
    report = {"tool": "detail_density_grid", "command": "passes", "band_sigmas_px": {"micro": round(sig[0], 2), "meso": round(sig[1], 2), "macro": round(sig[2], 2)},
              "band_energy_per_pass": levels, "information_added": added, "findings": findings, "status": core.status_of(findings),
              "interpretation_boundary": "Band energy shows what kind of structure a pass adds. Ask reviewers to describe how the object is built before they see the accent pass."}
    if args.sheet:
        tiles = [(l[2].convert("RGB"), f"pass {i}") for i, l in enumerate(loaded)]
        for i in range(1, len(loaded)):
            heat = core.heat_rgb(norm01(np.abs(loaded[i][0] - loaded[i - 1][0]), 99))
            tiles.append((core.array_to_image(heat), f"added by pass {i}"))
        sheet, _ = core.contact_sheet(tiles, len(loaded), (300, 225), title="Pass-by-pass build and what each pass added")
        core.save_image(sheet, args.sheet, args.force)
        report["sheet"] = str(Path(args.sheet).resolve())
    return report


# ---------------------------------------------------------------- regions (authored counts)
def cmd_regions(args):
    spec = core.load_json(args.spec)
    regions = spec.get("regions")
    if not isinstance(regions, list) or not regions:
        raise ValueError("regions must be a non-empty array")
    rows, findings = [], []
    for i, r in enumerate(regions):
        area = core.finite(r.get("area"), f"regions[{i}].area", 0)
        count = core.finite(r.get("detail_count"), f"regions[{i}].detail_count", 0)
        priority = core.finite(r.get("priority", 1), f"regions[{i}].priority", 0)
        if area <= 0:
            raise ValueError(f"regions[{i}].area must be positive")
        if priority <= 0:
            raise ValueError(f"regions[{i}].priority must be positive; a zero priority would inflate the weighted density")
        density = count / area
        rows.append({"id": str(r.get("id", i)), "area": area, "detail_count": count, "priority": priority,
                     "detail_per_area": density, "density_per_priority": density / priority})
    by_density = sorted(rows, key=lambda x: x["detail_per_area"], reverse=True)
    by_priority = sorted(rows, key=lambda x: -x["priority"])
    top_priority = by_priority[0]
    if by_density[0]["id"] != top_priority["id"] and top_priority["priority"] > by_density[0]["priority"]:
        findings.append(core.finding("WARN", "density-ignores-priority", f"{by_density[0]['id']} is the densest region but {top_priority['id']} has the highest priority",
                                     "move detail toward the high-priority region or lower the priority declaration on purpose"))
    return {"tool": "detail_density_grid", "command": "regions", "status": core.status_of(findings), "regions": rows,
            "density_order": [x["id"] for x in by_density], "findings": findings,
            "interpretation_boundary": "Declared detail density is a bookkeeping aid. It does not measure visual richness, edge quality or perceptual salience."}


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image, ImageDraw
    checks = 0
    rng = np.random.default_rng(5)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        base = np.full((240, 320), 120.0)
        base[:, 160:] = 150.0
        a = base.copy()
        busy = base.copy()
        busy[60:180, 20:140] += rng.normal(0, 40, (120, 120))
        Image.fromarray(np.clip(busy, 0, 255).astype(np.uint8)).save(td / "busy.png")
        ns = argparse.Namespace(image=str(td / "busy.png"), grid="4x3", focal="n:0.6,0.2,0.3,0.6", prev=None, importance=None, output=str(td / "h.png"),
                                overlay=True, weights=None, sigmas=None, report=None, force=False, max_side=MAX_SIDE)
        rep = cmd_map(ns)
        top = max(rep["peaks"], key=lambda p: p["density"])["cell"]
        assert top[0] <= 1, rep["peaks"]
        assert any(f["code"] == "focal-not-densest" for f in rep["findings"])
        checks += 2
        flat = Image.fromarray(np.full((240, 320), 128, np.uint8))
        flat.save(td / "flat.png")
        rep = cmd_map(argparse.Namespace(**{**vars(ns), "image": str(td / "flat.png"), "output": None, "focal": None}))
        assert any(f["code"] == "equal-detail-everywhere" for f in rep["findings"]) or rep["mean_density"] < 0.05
        checks += 1
        # a design built as masses, construction, accents: each pass adds a different band
        yy, xx = np.mgrid[0:240, 0:320]
        masses = np.where((xx - 160) ** 2 + (yy - 120) ** 2 < 80 ** 2, 70.0, 180.0)
        construction = masses.copy()
        for k in range(8):
            construction[(np.abs(xx - (100 + 15 * k)) < 3) & (masses < 100)] -= 30
        accents = construction + rng.normal(0, 14, masses.shape)
        flatc = masses + rng.normal(0, 0.2, masses.shape)
        for name, arr in (("p0", masses), ("p1", construction), ("p2", accents), ("q1", flatc)):
            Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(td / f"{name}.png")
        good = cmd_passes(argparse.Namespace(inputs=[str(td / f"p{i}.png") for i in range(3)], sigmas=None, min_change=0.5, sheet=str(td / "ps.png"),
                                             report=None, force=False, max_side=MAX_SIDE))
        assert good["information_added"][0]["share"]["meso"] > good["information_added"][1]["share"]["meso"], good["information_added"]
        assert not any(f["code"] == "pass-adds-nothing" for f in good["findings"])
        bad = cmd_passes(argparse.Namespace(inputs=[str(td / "p0.png"), str(td / "q1.png"), str(td / "p2.png")], sigmas=None, min_change=0.5, sheet=None,
                                            report=None, force=False, max_side=MAX_SIDE))
        assert any(f["code"] in ("pass-adds-nothing", "missing-meso-layer") for f in bad["findings"]), bad["findings"]
        checks += 3
        spec = {"regions": [{"id": "face", "area": 20000, "detail_count": 40, "priority": 3}, {"id": "coat", "area": 50000, "detail_count": 25, "priority": 1}]}
        (td / "spec.json").write_text(__import__("json").dumps(spec))
        rep = cmd_regions(argparse.Namespace(spec=str(td / "spec.json")))
        assert rep["density_order"] == ["face", "coat"] and abs(rep["regions"][0]["density_per_priority"] - 0.002 / 3) < 1e-12
        spec["regions"][0]["priority"] = 0
        (td / "bad.json").write_text(__import__("json").dumps(spec))
        try:
            cmd_regions(argparse.Namespace(spec=str(td / "bad.json")))
            raise AssertionError("zero priority accepted")
        except ValueError:
            checks += 2
        try:
            cmd_map(ns)
            raise AssertionError("existing output was overwritten")
        except FileExistsError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--max-side", type=int, default=MAX_SIDE)
        p.add_argument("--sigmas", help="micro,meso,macro band scales in pixels (default relative to the short side)")
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")

    m = sub.add_parser("map", help="density map and grid report")
    m.add_argument("image")
    m.add_argument("--grid", default="8x6")
    m.add_argument("--focal")
    m.add_argument("--prev", help="previous frame, for the fast-and-fine check")
    m.add_argument("--importance", help="grey image where white is high intended importance")
    m.add_argument("--weights", help="micro=.35,meso=.30,contrast=.20,chroma=.15")
    m.add_argument("--output", help="write the density heat map here (PNG)")
    m.add_argument("--overlay", action="store_true", help="blend the heat map over the image")
    common(m)
    p = sub.add_parser("passes", help="what each pass of a build adds")
    p.add_argument("inputs", nargs="+")
    p.add_argument("--min-change", type=float, default=0.5, help="smallest mean L* change between passes")
    p.add_argument("--sheet", help="write the passes and their difference maps here (PNG)")
    common(p)
    r = sub.add_parser("regions", help="authored detail counts per region")
    r.add_argument("spec")
    return ap


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and not argv[0].startswith("-") and argv[0] not in ("map", "passes", "regions"):
        argv = ["regions"] + argv
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose map, passes or regions (or --self-test)")
    try:
        report = {"map": cmd_map, "passes": cmd_passes, "regions": cmd_regions}[args.command](args)
        core.emit_json(report, getattr(args, "report", None), getattr(args, "force", False))
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
