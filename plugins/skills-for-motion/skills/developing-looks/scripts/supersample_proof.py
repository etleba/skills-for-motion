#!/usr/bin/env python3
"""Plan, perform and prove supersampling and render-budget choices on real frames.

Subcommands
  plan        render size, pixel count, relative pixel work (factor squared) and frame memory for each
              supersampling factor, plus every spatial quantity scaled to the render size (line widths,
              blur radii, grain size, texture filter widths), because a quantity left in output pixels
              shrinks when the frame is reduced. Accepts the original JSON spec form too.
  downsample  reduce a high-resolution render to the delivered size with several filters (box is always
              added as the reference), in linear light and premultiplied by alpha, write each candidate and a
              comparison sheet (1x plus an enlarged crop), and measure each: the overshoot it adds beside
              isolated strong edges compared with the box result at the same edges (scene content cancels),
              its CIEDE2000 difference from the box (area) result, and the colour error that a
              non-premultiplied resize would have put into partly transparent edges.
  phase       move an analytic thin line through sub-pixel positions, render it point-sampled at each
              factor, reduce it with each filter, and measure how much its total energy and its peak pulse
              from frame to frame: the coverage shimmer a supersampling factor and filter must remove.
  converge    compare renders of one frame at increasing sample budgets after delivering them (resize and
              optional 8-bit quantisation): difference from the highest budget, step to the next budget,
              noise, and the first budget whose further steps stop changing the delivered image.

Usage
  supersample_proof.py plan --size 1920x1080 [--factors 1,2,4] [--channels 4] [--bytes 2]
                            [--scale line_width_px=1.5 ...] | --spec spec.json  [--output r.json] [--force]
  supersample_proof.py downsample --input hi.png [--encoding srgb] (--size WxH | --factor 2)
                                  [--filters lanczos3,bicubic,mitchell,triangle,box] --outdir dir/
                                  [--bits 8|16] [--sheet s.png] [--zoom x,y,w,h] [--output r.json] [--force]
  supersample_proof.py phase [--widths 0.5,1,2] [--angle 3] [--factors 1,2,4,8] [--filters box,triangle,lanczos3]
                             [--frames 16] [--size 64] [--limit 0.02] [--output r.json] [--force]
  supersample_proof.py converge --renders r16.png,r64.png,r256.png --budgets 16,64,256 [--encoding srgb]
                                [--times 1.1,4.2,16.5] [--deliver WxH] [--filter lanczos3] [--bits 8]
                                [--threshold 1.0] [--output r.json] [--force]
  supersample_proof.py --self-test
Needs numpy and Pillow. Spatial supersampling cures spatial aliasing only: temporal aliasing needs shutter
samples, and Monte Carlo noise needs more light-transport samples or a denoiser.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _look_image as li  # noqa: E402
from _look_io import (emit_json, finding, finite, load_json, overall, parse_named, parse_region,  # noqa: E402
                      parse_size, read_image, write_bytes, write_image)


def plan(width, height, factors, channels=4, nbytes=2, scaled=None):
    if width < 1 or height < 1:
        raise ValueError("output width and height must be positive")
    rows = []
    for f in factors:
        if f <= 0 or int(f) != f:
            raise ValueError("factors must be positive integers")
        f = int(f)
        row = {"factor": f, "render_width": width * f, "render_height": height * f,
               "pixel_count": width * height * f * f, "relative_pixel_work": f * f,
               "frame_memory_mib": round(width * height * f * f * channels * nbytes / 2 ** 20, 2)}
        if scaled:
            row["scaled_quantities"] = {k: round(v * f, 4) for k, v in scaled.items()}
        rows.append(row)
    return rows


def plan_command(args):
    if args.spec:
        spec = load_json(args.spec)
        out = spec.get("output", {})
        width = int(finite(out.get("width"), "output.width"))
        height = int(finite(out.get("height"), "output.height"))
        factors = [finite(f, "factor") for f in spec.get("factors", [1, 2, 4])]
        scaled = {k: finite(v, k) for k, v in (spec.get("scale") or {}).items()}
    else:
        if not args.size:
            raise ValueError("plan needs --size or --spec")
        width, height = parse_size(args.size)
        factors = [float(v) for v in args.factors.split(",")]
        scaled = {k: finite(float(v), k) for k, v in parse_named(args.scale, "scale").items()}
    rows = plan(width, height, factors, args.channels, args.bytes, scaled)
    return {"tool": "supersample_proof", "operation": "plan", "status": "PASS", "output": [width, height],
            "plans": rows, "note": "Pixel work grows with the factor squared; real render time depends on the renderer, "
                                   "scene and filter. Scale every spatial quantity, or detail will change size."}


# ---------------------------------------------------------------- downsample
def load(path, encoding):
    array, info = read_image(path)
    if array.shape[-1] == 1:
        array = np.repeat(array, 3, axis=-1)
    alpha = array[..., 3] if array.shape[-1] == 4 else None
    lin = li.decode(array[..., :3], "linear" if info["bits"] == "float" else encoding)
    return lin, alpha, info


def _save(image, path, force, sources):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return write_bytes(path, buffer.getvalue(), force, sources)


def _measures(lin):
    codes = np.clip(li.srgb_encode(np.clip(lin, 0, None)), 0, 1)
    levels = (codes @ li.LUMA) * 255.0
    strong = li.strong_edges(levels / 255.0)
    grad = li.gradient_magnitude(levels) / 8.0
    return codes, levels, strong, grad


def downsample_command(args):
    lin, alpha, info = load(args.input, args.encoding)
    h, w = lin.shape[:2]
    if args.size:
        tw, th = parse_size(args.size)
    elif args.factor:
        tw, th = round(w / args.factor), round(h / args.factor)
    else:
        raise ValueError("give --size or --factor")
    if tw > w or th > h:
        raise ValueError("downsample reduces; the target is larger than the input")
    filters = [f.strip() for f in args.filters.split(",") if f.strip()]
    if "box" not in filters:
        filters.append("box")
    results, cells, outputs = {}, [], {}
    for name in filters:
        small, a = li.resize_premultiplied(lin, alpha, tw, th, name)
        _, levels, strong, grad = _measures(small if a is None else small * a[..., None])   # as seen over black
        codes = np.clip(li.srgb_encode(np.clip(small, 0, None)), 0, 1)
        results[name] = {"lin": small, "alpha": a, "codes": codes, "levels": levels,
                         "strong": li.strong_edges(levels / 255.0, percentile=90.0)}
        out = codes if a is None else np.concatenate([codes, a[..., None]], -1)
        outputs[name] = write_image(Path(args.outdir) / f"{name}.png", out, bits=args.bits, force=args.force,
                                    sources=[args.input])
    box = results["box"]
    box_lab = li.lab_from_linear(np.maximum(box["lin"], 0))
    rows, findings = [], []
    for name in filters:
        r = results[name]
        de = li.delta_e2000(box_lab, li.lab_from_linear(np.maximum(r["lin"], 0)))
        # overshoot this kernel adds beyond the box result, profile by profile at the box result's isolated
        # edges: scene content (rims, highlights, nearby edges) is in both and cancels
        added = li.added_overshoot(box["levels"], r["levels"], box["strong"])
        row = {"filter": name, "output": outputs[name], "added_overshoot_vs_box": added,
               "de2000_vs_box_mean": round(float(de.mean()), 4), "de2000_vs_box_p99": round(float(np.percentile(de, 99)), 4)}
        rows.append(row)
        p95 = added["overshoot_p95_levels"]
        cells.append((r["codes"], f"{name}: added overshoot p95 " + ("n/a" if p95 is None else f"{p95:.1f}")))
        if added["overshoot_share"] is not None and added["overshoot_share"] > 0.25 and p95 >= 4:
            findings.append(finding("WARN", "ringing", f"{name} adds overshoot beside strong edges (p95 {p95:.1f} levels "
                                    "over the box result); check thin lines, text and high-contrast silhouettes at "
                                    "delivery size", filter=name))
    if box["strong"].any() and rows[0]["added_overshoot_vs_box"]["overshoot_share"] is None:
        findings.append(finding("WARN", "few-isolated-edges", "too few isolated edges to compare ringing; zoom the sheet "
                                "on silhouettes and lines and judge by eye"))
    fringe = None
    if alpha is not None:
        kernel = filters[0]
        naive = li.resize(lin, tw, th, kernel)            # colour filtered without premultiplying
        a2 = results[kernel]["alpha"]
        edge = (a2 > 0.05) & (a2 < 0.95)
        if edge.any():
            de = li.delta_e2000(li.lab_from_linear(np.maximum(results[kernel]["lin"], 0)),
                                li.lab_from_linear(np.maximum(naive, 0)))
            fringe = round(float(de[edge].mean()), 3)
            if fringe > 2.0:
                findings.append(finding("WARN", "straight-alpha-fringe", "resizing colour without premultiplying would "
                                        "change partly transparent edges by this much; keep premultiplied resampling "
                                        "and check the colour stored under transparent pixels", mean_de2000=fringe))
    result = {"tool": "supersample_proof", "operation": "downsample", "input": str(args.input),
              "input_size": [w, h], "output_size": [tw, th], "scale": round(w / tw, 4),
              "linear_light": True, "premultiplied": alpha is not None, "candidates": rows,
              "edge_fringe_if_not_premultiplied_de2000": fringe, "findings": findings, "status": overall(findings)}
    if args.sheet:
        zoom = parse_region(args.zoom, (th, tw)) if args.zoom else None
        result["sheet"] = _save(li.contact_sheet(cells, min(len(cells), 3), title=f"{w}x{h} -> {tw}x{th}",
                                                 zoom_region=zoom), args.sheet, args.force, [args.input])
    return result


# ---------------------------------------------------------------- phase test
def render_line(n, factor, width, angle_deg, offset):
    """Point-sample a straight line (width in output pixels, tilted angle_deg from vertical, centre shifted
    `offset` output pixels) on an (n*factor)^2 grid: one sample per render pixel, as an unfiltered render."""
    m = n * factor
    coords = (np.arange(m) + 0.5) / factor
    x, y = np.meshgrid(coords, coords)
    theta = math.radians(angle_deg)
    distance = (x - (n / 2 + offset)) * math.cos(theta) - (y - n / 2) * math.sin(theta)
    return (np.abs(distance) <= width / 2).astype(np.float64)


def phase_test(widths, angle, factors, filters, frames, size, limit):
    rows = []
    for width in widths:
        for name in filters:
            for factor in factors:
                energy, peak = [], []
                for k in range(frames):
                    hi = render_line(size, factor, width, angle, k / frames)
                    out = np.clip(li.resize(hi, size, size, name) if factor > 1 else hi, 0, 1)
                    inner = out[2:-2, 2:-2]
                    energy.append(float(inner.sum()))
                    peak.append(float(inner.max(axis=1).mean()))
                e, p = np.array(energy), np.array(peak)
                rows.append({"width_px": width, "filter": name, "factor": factor,
                             "energy_cv": round(float(e.std() / max(e.mean(), 1e-9)), 5),
                             "peak_cv": round(float(p.std() / max(p.mean(), 1e-9)), 5),
                             "mean_energy_per_row": round(float(e.mean() / (size - 4)), 4)})
    advice = []
    for width in widths:
        for name in filters:
            ok = [r["factor"] for r in rows if r["width_px"] == width and r["filter"] == name and r["energy_cv"] <= limit]
            advice.append({"width_px": width, "filter": name, "smallest_stable_factor": min(ok) if ok else None})
    return rows, advice


def phase_command(args):
    widths = [finite(float(v), "width", minimum=0.05) for v in args.widths.split(",")]
    factors = [int(v) for v in args.factors.split(",")]
    if any(f < 1 for f in factors):
        raise ValueError("factors must be >= 1")
    filters = [f.strip() for f in args.filters.split(",")]
    for f in filters:
        if f not in li.FILTERS:
            raise ValueError(f"unknown filter {f}")
    rows, advice = phase_test(widths, args.angle, factors, filters, args.frames, args.size, args.limit)
    findings = [finding("WARN", "unstable-line", f"a {a['width_px']} px line still pulses with {a['filter']} at every "
                        "tested factor; widen the line, raise the factor or change the filter", **a)
                for a in advice if a["smallest_stable_factor"] is None]
    return {"tool": "supersample_proof", "operation": "phase", "angle_degrees": args.angle, "frames": args.frames,
            "energy_cv_limit": args.limit, "rows": rows, "advice": advice, "findings": findings,
            "status": overall(findings),
            "note": "energy_cv is the frame-to-frame variation of the line's total brightness as it crosses pixel "
                    "phases (coverage shimmer); peak_cv is the pulsing of its brightest value. Real content adds texture, "
                    "motion blur and compression; confirm on the actual move."}


# ---------------------------------------------------------------- convergence
def converge_command(args):
    paths = [p.strip() for p in args.renders.split(",") if p.strip()]
    budgets = [finite(float(b), "budget", minimum=0) for b in args.budgets.split(",")]
    if len(paths) < 2 or len(paths) != len(budgets):
        raise ValueError("give at least two renders and one budget per render")
    if any(b2 <= b1 for b1, b2 in zip(budgets, budgets[1:])):
        raise ValueError("budgets must increase")
    times = [finite(float(t), "time", minimum=0) for t in args.times.split(",")] if args.times else None
    if times and len(times) != len(paths):
        raise ValueError("give one time per render")
    delivered = []
    for p in paths:
        lin, alpha, _ = load(p, args.encoding)
        if args.deliver:
            tw, th = parse_size(args.deliver)
            lin, alpha = li.resize_premultiplied(lin, alpha, tw, th, args.filter)
        codes = np.clip(li.srgb_encode(np.clip(lin, 0, None)), 0, 1)
        if args.bits == 8:
            codes = np.round(codes * 255) / 255
        delivered.append(codes)
    if len({d.shape for d in delivered}) != 1:
        raise ValueError("renders differ in size; deliver them to one size with --deliver")
    labs = [li.lab_from_linear(li.srgb_decode(c)) for c in delivered]
    rows = []
    for i, (budget, lab, codes) in enumerate(zip(budgets, labs, delivered)):
        ref = li.delta_e2000(labs[-1], lab)
        row = {"budget": budget, "render": paths[i], "de2000_vs_highest_mean": round(float(ref.mean()), 4),
               "de2000_vs_highest_p95": round(float(np.percentile(ref, 95)), 4),
               "noise_sigma_levels": li.noise_sigma((codes @ li.LUMA) * 255.0)}
        if i + 1 < len(labs):
            nxt = li.delta_e2000(lab, labs[i + 1])
            row["de2000_to_next_mean"] = round(float(nxt.mean()), 4)
            row["de2000_to_next_p95"] = round(float(np.percentile(nxt, 95)), 4)
        if times:
            row["seconds"] = times[i]
        rows.append(row)
    converged = None
    for i in range(len(rows) - 1):
        if all(r["de2000_to_next_p95"] <= args.threshold for r in rows[i:-1]):
            converged = rows[i]["budget"]
            break
    findings = []
    if converged is None:
        findings.append(finding("WARN", "not-converged", "the delivered image still changes between the two highest "
                                "budgets; render a higher budget or look for noise that more samples will not fix "
                                "(fireflies, volume or caustic paths, denoiser history)"))
    elif converged == budgets[0]:
        findings.append(finding("WARN", "converged-at-lowest", "even the lowest budget delivers the same image; test a "
                                "lower budget to find the real edge"))
    return {"tool": "supersample_proof", "operation": "converge", "delivered_size": args.deliver, "bits": args.bits,
            "threshold_de2000_p95": args.threshold, "rows": rows, "converged_at_budget": converged,
            "findings": findings, "status": overall(findings),
            "note": "Convergence is judged on the delivered image. A converged still can still shimmer in motion: run "
                    "lookdev_lab.py shimmer on a sequence at the chosen budget."}


# ---------------------------------------------------------------- command line
def self_test():
    checks = {}
    parser = build_parser()
    import contextlib
    ref = plan(480, 270, [1, 2, 4])
    checks["plan_matches_reference"] = [r["pixel_count"] for r in ref] == [129600, 518400, 2073600] and \
        [r["relative_pixel_work"] for r in ref] == [1, 4, 16]
    try:
        plan(0, 270, [1])
        checks["zero_size_refused"] = False
    except ValueError:
        checks["zero_size_refused"] = True
    scaled = plan(100, 100, [3], scaled={"line_width_px": 1.5})[0]["scaled_quantities"]["line_width_px"]
    checks["quantities_scaled"] = scaled == 4.5
    rows, advice = phase_test([0.5], 3.0, [1, 8], ["box"], 8, 32, 0.02)
    cv = {r["factor"]: r["energy_cv"] for r in rows}
    checks["phase_shimmer_drops_with_factor"] = cv[1] > 5 * cv[8] and advice[0]["smallest_stable_factor"] == 8
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        hi = np.full((128, 128, 3), 0.02)            # an opaque light square on a dark ground, edges off the grid
        hi[30:94, 30:94] = [0.9, 0.85, 0.8]
        write_image(tmp / "hi.png", li.srgb_encode(hi), bits=16)
        cut = np.zeros((128, 128, 4))                # the same square on fully transparent black
        cut[30:94, 30:94] = [0.9, 0.85, 0.8, 1.0]
        write_image(tmp / "cut.png", np.concatenate([li.srgb_encode(cut[..., :3]), cut[..., 3:]], -1), bits=16)
        with contextlib.redirect_stdout(io.StringIO()):
            d = downsample_command(parser.parse_args(["downsample", "--input", str(tmp / "hi.png"), "--factor", "4",
                                                      "--filters", "lanczos3,box", "--outdir", str(tmp / "d"),
                                                      "--sheet", str(tmp / "d.png"), "--zoom", "4,4,16,16"]))
            a = downsample_command(parser.parse_args(["downsample", "--input", str(tmp / "cut.png"), "--factor", "4",
                                                      "--filters", "lanczos3", "--outdir", str(tmp / "a")]))
        by = {r["filter"]: r for r in d["candidates"]}
        checks["lanczos_rings_box_does_not"] = (by["lanczos3"]["added_overshoot_vs_box"]["overshoot_p95_levels"] > 2.0
                                                and by["box"]["added_overshoot_vs_box"]["overshoot_p95_levels"] == 0.0)
        checks["premultiplied_fringe_measured"] = a["edge_fringe_if_not_premultiplied_de2000"] > 5.0
        rng = np.random.default_rng(3)
        clean = np.tile(np.linspace(0.05, 0.6, 96)[None, :, None], (64, 1, 3))
        clean[20:40, 30:60] = [0.5, 0.2, 0.1]
        names = []
        for spp in (4, 16, 64, 256, 1024):
            noisy = np.clip(clean + rng.normal(0, 0.08 / math.sqrt(spp), clean.shape), 0, None)
            p = tmp / f"r{spp}.png"
            write_image(p, li.srgb_encode(np.clip(noisy, 0, 1)), bits=16)
            names.append(str(p))
        c = converge_command(parser.parse_args(["converge", "--renders", ",".join(names), "--budgets",
                                                "4,16,64,256,1024", "--threshold", "5.0"]))
        means = [r["de2000_vs_highest_mean"] for r in c["rows"]]
        checks["convergence_monotonic_and_found"] = all(a > b for a, b in zip(means, means[1:])) and \
            c["converged_at_budget"] in (64.0, 256.0)
        try:
            downsample_command(parser.parse_args(["downsample", "--input", str(tmp / "hi.png"), "--factor", "4",
                                                  "--filters", "box", "--outdir", str(tmp / "d")]))
            checks["refuses_overwrite"] = False
        except FileExistsError:
            checks["refuses_overwrite"] = True
    ok = all(checks.values())
    return {"tool": "supersample_proof", "self_test": "PASS" if ok else "FAILED", "checks": checks}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("plan", help="render sizes, work and scaled quantities per factor")
    p.add_argument("--size", help="delivered WIDTHxHEIGHT")
    p.add_argument("--spec", help="JSON {output: {width, height}, factors, scale}")
    p.add_argument("--factors", default="1,2,4")
    p.add_argument("--channels", type=int, default=4)
    p.add_argument("--bytes", type=int, default=2, help="bytes per channel (2 for half float or 16-bit)")
    p.add_argument("--scale", action="append", default=[], help="NAME=VALUE spatial quantity in output pixels")
    p = sub.add_parser("downsample", help="reduce a render with several filters and compare")
    p.add_argument("--input", required=True)
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
    p.add_argument("--size")
    p.add_argument("--factor", type=float)
    p.add_argument("--filters", default="lanczos3,bicubic,mitchell,triangle,box")
    p.add_argument("--outdir", required=True)
    p.add_argument("--bits", type=int, choices=(8, 16), default=8)
    p.add_argument("--sheet")
    p.add_argument("--zoom", help="x,y,w,h in output pixels, shown enlarged")
    p = sub.add_parser("phase", help="coverage shimmer of a thin line by factor and filter")
    p.add_argument("--widths", default="0.5,1,2")
    p.add_argument("--angle", type=float, default=3.0)
    p.add_argument("--factors", default="1,2,4,8")
    p.add_argument("--filters", default="box,triangle,lanczos3")
    p.add_argument("--frames", type=int, default=16)
    p.add_argument("--size", type=int, default=64)
    p.add_argument("--limit", type=float, default=0.02)
    p = sub.add_parser("converge", help="delivered difference across sample budgets")
    p.add_argument("--renders", required=True, help="comma-separated, lowest budget first")
    p.add_argument("--budgets", required=True)
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
    p.add_argument("--times", help="render seconds per budget")
    p.add_argument("--deliver", help="WIDTHxHEIGHT")
    p.add_argument("--filter", default="lanczos3", choices=sorted(li.FILTERS))
    p.add_argument("--bits", type=int, choices=(8, 16), default=8)
    p.add_argument("--threshold", type=float, default=1.0, help="CIEDE2000 p95 step that counts as no visible change")
    for p in sub.choices.values():
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["self_test"] == "PASS" else 1
    if not args.command:
        parser.error("choose plan, downsample, phase or converge, or --self-test")
    try:
        handler = {"plan": plan_command, "downsample": downsample_command, "phase": phase_command,
                   "converge": converge_command}[args.command]
        result = handler(args)
        emit_json(result, args.output, args.force)
        return 1 if result["status"] == "FAIL" else 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"tool": "supersample_proof", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
