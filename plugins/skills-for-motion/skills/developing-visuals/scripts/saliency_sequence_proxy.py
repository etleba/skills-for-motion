#!/usr/bin/env python3
"""Centre-surround saliency proxy, read-order check and attention drift for stills and frame sequences.

For each image it computes (a) the local-contrast energy and attention centroid of the earlier tool
(energy, centroid, attention_drift) and (b) a multi-scale centre-surround saliency map from lightness and
the two colour-opponent channels. The strongest map peaks, taken with inhibition of return, are the proxy's
first, second and third reads. Named regions, given in the order the design intends viewers to read them,
are checked against those peaks, and the first peak is followed from frame to frame so jumps in where the
eye is drawn show up at cuts and transitions.

This is a proxy for bottom-up contrast only. It does not model faces, text, meaning, task or expectation,
and a saliency map is not a model of comprehension. Test the intended order with people who have not seen
the work. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.

Usage
  saliency_sequence_proxy.py INPUT [INPUT ...] [--region title=n:.1,.1,.5,.2 --region hero=n:.5,.3,.4,.5]
        [--peaks 3] [--output-dir maps/] [--report r.json] [--force]
  INPUT is a folder (PNG, JPEG, WebP in natural order), files or a pattern. Regions are listed in intended
  read order; x,y,w,h in pixels or n:x,y,w,h as fractions of the frame. Pixels are read in the coordinates of the file you pass in, whatever working size the tool measures at.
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


def contrast_energy(image_rgba):
    """Local-contrast energy (mean |grey - blurred grey| / 255) and its centroid in 0..1."""
    gray = np.asarray(image_rgba.convert("L"), dtype=np.float64)
    h, w = gray.shape
    s = np.abs(gray - core.gaussian(gray, max(1.0, min(h, w) / 64)))
    total = float(s.sum())
    if total <= 1e-9:
        return 0.0, [0.5, 0.5]
    ys, xs = np.mgrid[0:h, 0:w]
    return total / (w * h * 255), [float((s * xs).sum() / total / max(1, w - 1)), float((s * ys).sum() / total / max(1, h - 1))]


def saliency_map(rgb):
    lab = core.lab_from_rgb(rgb)
    short = min(lab.shape[:2])
    out = np.zeros(lab.shape[:2])
    for ch, weight in ((0, 0.5), (1, 0.25), (2, 0.25)):
        acc = np.zeros(lab.shape[:2])
        for frac in (0.004, 0.008, 0.016):
            c = max(1.0, frac * short)
            acc += np.abs(core.gaussian(lab[..., ch], c) - core.gaussian(lab[..., ch], 4 * c))
        top = np.percentile(acc, 99.5)
        out += weight * np.clip(acc / top, 0, 1) if top > 1e-9 else 0
    return core.gaussian(out, max(1.0, 0.006 * short))


def top_peaks(sal, count, inhibit):
    work = sal.copy()
    yy, xx = np.mgrid[0:sal.shape[0], 0:sal.shape[1]]
    peaks = []
    for _ in range(count):
        y, x = np.unravel_index(int(np.argmax(work)), work.shape)
        v = float(work[y, x])
        if v <= 1e-6:
            break
        peaks.append({"x": int(x), "y": int(y), "value": round(v, 4)})
        work[(xx - x) ** 2 + (yy - y) ** 2 <= inhibit ** 2] = 0
    return peaks


def kendall(order_a, order_b):
    items = [i for i in order_a if i in order_b]
    if len(items) < 2:
        return None
    pos = {k: order_b.index(k) for k in items}
    conc = disc = 0
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            conc += pos[items[i]] < pos[items[j]]
            disc += pos[items[i]] > pos[items[j]]
    return (conc - disc) / (conc + disc)


def analyse(paths, args):
    rows, findings, prev = [], [], None
    for i, p in enumerate(paths):
        rgba = core.open_rgba(p)
        small = core.fit_image(rgba, args.max_side)
        rgb = core.composite_rgb(small)
        energy, centroid = contrast_energy(small)
        sal = saliency_map(rgb)
        h, w = sal.shape
        peaks = top_peaks(sal, args.peaks, 0.08 * min(h, w))
        row = {"file": p.name, "energy": energy, "centroid": centroid, "saliency_peaks": [
            {**pk, "x_fraction": round(pk["x"] / max(w - 1, 1), 4), "y_fraction": round(pk["y"] / max(h - 1, 1), 4)} for pk in peaks]}
        if args.region:
            regs = [core.parse_named_region(r, (w, h), core.source_size(small)) for r in args.region]
            names = [r[0] for r in regs]
            ratios, hits, strongest = {}, {}, {}
            for name, (x0, y0, x1, y1), _role in regs:
                ratios[name] = round(float(sal[y0:y1, x0:x1].mean() / max(sal.mean(), 1e-9)), 3)
                strongest[name] = round(float(sal[y0:y1, x0:x1].max()), 4)
                for rank, pk in enumerate(peaks):
                    if x0 <= pk["x"] < x1 and y0 <= pk["y"] < y1:
                        hits.setdefault(name, rank + 1)
            predicted = sorted(strongest, key=strongest.get, reverse=True)
            row["regions"] = {"saliency_ratio_to_frame_mean": ratios, "strongest_peak_in_region": strongest, "first_peak_rank": hits,
                              "predicted_order": predicted, "intended_order": names, "order_agreement_kendall": kendall(names, predicted)}
            if predicted[0] != names[0]:
                findings.append(core.finding("WARN", "first-read-not-intended", f"{p.name}: the strongest contrast peak is not in '{names[0]}'",
                                             "remove or quiet the competing cue before boosting the intended one; confirm with unfamiliar viewers"))
            for n_ in names:
                if ratios[n_] < 1.0:
                    findings.append(core.finding("WARN", "intended-region-quiet", f"{p.name}: '{n_}' is below the frame's mean saliency ({ratios[n_]:.2f}x)",
                                                 "raise its contrast against its surround or accept that meaning, not contrast, will carry it"))
        if prev is not None and peaks and prev["peaks"]:
            a, b = prev["peaks"][0], peaks[0]
            jump = math.hypot((a["x"] - b["x"]) / max(w - 1, 1), (a["y"] - b["y"]) / max(h - 1, 1)) / math.sqrt(2)
            row["first_peak_jump"] = round(jump, 4)
            if jump > args.max_jump:
                findings.append(core.finding("WARN", "attention-jump", f"{p.name}: the strongest peak moves {jump:.0%} of the frame diagonal from the previous frame",
                                             "check where attention lands before and after the transition; intended at a cut, accidental inside a move"))
        if args.output_dir:
            out = Path(args.output_dir) / (p.stem + ".saliency.png")
            heat = core.heat_rgb(np.clip(sal / max(float(sal.max()), 1e-9), 0, 1))
            core.save_image(core.array_to_image(heat), out, args.force)
            row["map"] = str(out.resolve())
        rows.append(row)
        prev = {"peaks": peaks}
    drift = [math.dist(a["centroid"], b["centroid"]) for a, b in zip(rows, rows[1:])]
    report = {"tool": "saliency_sequence_proxy", "frames": rows,
              "attention_drift": {"mean": sum(drift) / len(drift) if drift else 0, "max": max(drift, default=0)},
              "findings": findings, "status": core.status_of(findings),
              "interpretation_boundary": "Bottom-up contrast proxy only: no faces, text, meaning or task. Not human saliency ground truth."}
    return report


def self_test():
    from PIL import Image, ImageDraw
    checks = 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for i, x in enumerate((2, 8, 12)):
            im = Image.new("L", (16, 16), 0)
            for xx in range(x, min(16, x + 3)):
                for yy in range(6, 9):
                    im.putpixel((xx, yy), 255)
            im.save(td / f"{i}.png")
        ns = argparse.Namespace(inputs=[str(td)], region=None, peaks=3, max_side=720, max_jump=0.35, output_dir=None, report=None, force=False)
        rep = analyse(core.expand_inputs([str(td)]), ns)
        assert rep["attention_drift"]["max"] > 0 and len(rep["frames"]) == 3
        checks += 1
        # a loud blob in the title region against a quiet hero region
        img = Image.new("RGB", (400, 300), (110, 110, 110))
        d = ImageDraw.Draw(img)
        d.rectangle((30, 30, 130, 90), fill=(250, 250, 250))
        d.ellipse((250, 150, 350, 250), fill=(125, 125, 125))
        img.save(td / "frame.png")
        ns2 = argparse.Namespace(**{**vars(ns), "inputs": [str(td / "frame.png")], "region": ["hero=n:.55,.45,.35,.4", "title=n:.05,.05,.4,.25"],
                                    "output_dir": str(td / "maps")})
        rep = analyse([td / "frame.png"], ns2)
        f = rep["frames"][0]
        assert f["regions"]["predicted_order"][0] == "title" and any(x["code"] == "first-read-not-intended" for x in rep["findings"]), f["regions"]
        assert (td / "maps" / "frame.saliency.png").exists()
        checks += 2
        # the same frame with the hero region first in intended order is consistent with the proxy ordering reversed
        ns3 = argparse.Namespace(**{**vars(ns2), "region": ["title=n:.05,.05,.4,.25", "hero=n:.55,.45,.35,.4"], "output_dir": None})
        rep = analyse([td / "frame.png"], ns3)
        assert not any(x["code"] == "first-read-not-intended" for x in rep["findings"])
        checks += 1
        flat = Image.new("RGB", (64, 64), (128, 128, 128))
        flat.save(td / "flat.png")
        e, c = contrast_energy(flat.convert("RGBA"))
        assert e == 0 and c == [0.5, 0.5]
        checks += 1
        try:
            analyse([td / "frame.png"], ns2)
            raise AssertionError("existing map was overwritten")
        except FileExistsError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*", help="folder, files or a pattern")
    ap.add_argument("--region", action="append", help="name=x,y,w,h in intended read order (repeatable)")
    ap.add_argument("--peaks", type=int, default=3, help="number of reads to list per frame (default 3)")
    ap.add_argument("--max-side", type=int, default=720, help="downscale the longer side before analysis (default 720)")
    ap.add_argument("--max-jump", type=float, default=0.35, help="largest first-peak move between frames as a fraction of the diagonal")
    ap.add_argument("--output-dir", help="write a saliency heat map per frame here")
    ap.add_argument("--report", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace existing output files")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.inputs:
        ap.error("give a folder, files or a pattern (or --self-test)")
    try:
        report = analyse(core.expand_inputs(args.inputs), args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
