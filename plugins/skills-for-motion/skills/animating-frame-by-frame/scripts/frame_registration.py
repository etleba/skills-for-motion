#!/usr/bin/env python3
"""Registration and drift measured on real frames, and frames re-registered from that measurement.

Declare what should stay still (a peg bar, registration crosses, a corner of the set, the table edge) and the
tool measures how it moved in every frame, so camera or artwork drift can be told apart from the intended
movement of the subject, which lies outside those regions.

Subcommands:
  measure  phase correlation of each --region against the reference frame, refined below a pixel. One region
           gives a translation; two or more give rotation and scale too (a similarity fitted to the regions'
           centres). The coarse shift is refined by a gradient (Lucas-Kanade) fit on brightness-normalised
           samples, so exposure flicker does not bias it. Each motion channel is split into a slow trend (a
           straight line fitted over --window frames: creep, sag, an intended camera move) and jitter (what is
           left: a loose peg, a knock, a handheld camera), and sudden lasting jumps are reported as bumps. A
           frame whose match score falls well below the shot's typical score means something crossed the region
           or its light changed, and is flagged rather than trusted; a low typical score means the region has
           little texture against the noise.
  marks    the centroid of the largest dark (or --polarity bright) blob inside each --region, per frame: peg
           holes, drawn crosses, a pin. Same trend, jitter and bump analysis, and a similarity fit for two or
           more marks.
  points   supplied positions instead of pixels: {"frames": [{"frame": 1, "anchors": {"peg": [x, y]}}]} or
           {"points": [[x, y], ...]}, each compared with the first frame; max_drift must not be negative.
  align    resample every frame by the measured motion (from --transforms, the JSON written by measure or
           marks, or measured now from --region): --mode full registers everything to the reference, --mode
           jitter removes only the jitter and keeps the trend, so an intended move or a deliberate handmade
           wobble survives. Writes the frames, the per-frame matrix it applied (to undo or redo the step) and
           the border each frame needs cropped or filled.

Usage:
  frame_registration.py measure --frames dir/ --region x,y,w,h [--region ...] [--reference 0] [--window 9]
      [--bump-px 1.0] [--max-drift 0.5] [--output report.json] [--force]
  frame_registration.py marks --frames dir/ --region x,y,w,h [--region ...] [--polarity dark|bright] [...]
  frame_registration.py points SPEC.json [--max-drift 0.5]
  frame_registration.py align --frames dir/ --out-dir out/ (--transforms report.json | --region x,y,w,h ...)
      [--mode full|jitter] [--fill edge|black|transparent] [--order 3] [--bits 8|16] [--force]
  frame_registration.py --self-test
Positions are pixels, x right and y down; rotation is degrees, positive clockwise on screen. Requires numpy and
scipy (Pillow for 8-bit files).
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _fbf_ops as ops  # noqa: E402
from _fbf_io import (dumps, emit_json, fail_report, finding, finite, list_frames, load_json, output_folder,  # noqa: E402
                     overall, parse_region, read_image, write_image, write_text)

TOOL = "frame_registration"
WEAK_MATCH = 0.9


# ---------------------------------------------------------------- trend, jitter and bumps
def local_trend(series, window):
    """Straight line fitted through `window` neighbours and read at each frame (the window is shifted, not
    shortened, at the ends, so a steady ramp is followed to the first and last frames)."""
    s = np.asarray(series, float)
    n = len(s)
    w = min(int(window), n)
    out = np.empty(n)
    for i in range(n):
        lo = min(max(0, i - w // 2), n - w)
        seg = s[lo:lo + w]
        if w >= 3:
            design = np.stack([np.ones(w), np.arange(lo, lo + w) - i], 1)
            out[i] = np.linalg.lstsq(design, seg, rcond=None)[0][0]
        else:
            out[i] = seg.mean()
    return out


def bumps(series, threshold, k=3):
    """Frames where the mean of the next k samples differs from the mean of the previous k by more than the
    threshold and the frame-to-frame step there is the largest nearby: a knock that stays."""
    s = np.asarray(series, float)
    hits = []
    for i in range(k, len(s) - k + 1):
        before, after = s[i - k:i].mean(), s[i:i + k].mean()
        step = abs(s[i] - s[i - 1])
        if abs(after - before) > threshold and step > 0.6 * abs(after - before):
            if not hits or i - hits[-1] > k:
                hits.append(i)
    return hits


def analyse_motion(names, channels, window, bump_px, max_drift, weak):
    """channels: {name: per-frame values}. Returns (summary, findings)."""
    if window < 3 or window % 2 == 0:
        raise ValueError("--window must be an odd number of frames, 3 or more")
    findings, summary = [], {}
    for name, values in channels.items():
        v = np.asarray(values, float)
        trend = local_trend(v, window)
        jitter = v - trend
        summary[name] = {"trend_start": round(float(trend[0]), 4), "trend_end": round(float(trend[-1]), 4),
                         "drift": round(float(trend[-1] - trend[0]), 4),
                         "jitter_rms": round(float(np.sqrt(np.mean(jitter ** 2))), 4),
                         "jitter_max": round(float(np.abs(jitter).max()), 4),
                         "largest": round(float(np.abs(v).max()), 4)}
        unit_px = name in ("dx", "dy")
        if unit_px:
            hit = bumps(v, bump_px)
            if hit:
                summary[name]["bumps_at"] = [names[i] for i in hit]
                findings.append(finding("WARN", "bump", f"{name} jumps and stays at {', '.join(names[i] for i in hit[:5])}: "
                                        "the camera, stage or artwork was knocked. Re-shoot from there, or align the "
                                        "frames after it as a separate run", channel=name, frames=[names[i] for i in hit]))
            if summary[name]["jitter_rms"] > 0.35:
                findings.append(finding("WARN", "jitter", f"{name} jitters by {summary[name]['jitter_rms']} px RMS around "
                                        "its trend: loose pegs, a moving tripod or capture shake. Align with --mode "
                                        "jitter if the wobble is not part of the look", channel=name))
            if abs(summary[name]["drift"]) > 0.5:
                findings.append(finding("WARN", "drift", f"{name} creeps {summary[name]['drift']} px over the shot: sag, "
                                        "material creep, thermal movement or a slow intended move. Decide which, then "
                                        "align fully or keep the trend", channel=name))
            if max_drift is not None and summary[name]["largest"] > max_drift:
                findings.append(finding("FAIL", "drift-over-limit", f"{name} reaches {summary[name]['largest']} px, over the "
                                        f"stated {max_drift} px limit", channel=name))
    return summary, findings


# ---------------------------------------------------------------- measuring
def _load_grey(path):
    array, info = read_image(path)
    return ops.grey(array), info


def region_motion(paths, regions, reference=0, upsample=20):
    ref, _ = _load_grey(paths[reference])
    centres = np.array([[x + w / 2, y + h / 2] for x, y, w, h in regions])
    rows = []
    for p in paths:
        g, _ = _load_grey(p)
        if g.shape != ref.shape:
            raise ValueError(f"{p.name} is {g.shape[1]}x{g.shape[0]}; frames must share a size")
        shifts = [ops.register_region(ref, g, r, upsample) for r in regions]
        rows.append(_row(p.name, centres, [(s[0], s[1]) for s in shifts], [s[2] for s in shifts], ref.shape))
    return rows


def mark_motion(paths, regions, polarity="dark"):
    rows, base = [], None
    for p in paths:
        g, _ = _load_grey(p)
        found = []
        for x, y, w, h in regions:
            c = ops.blob_centroid(g[y:y + h, x:x + w], polarity)
            found.append(None if c is None else (c[0] + x, c[1] + y))
        if base is None:
            if any(f is None for f in found):
                raise ValueError(f"no {polarity} mark stands out in a region of the reference frame {p.name}")
            base = np.array(found)
        shifts = [(np.nan, np.nan) if f is None else (f[0] - b[0], f[1] - b[1]) for f, b in zip(found, base)]
        row = _row(p.name, base, shifts, [0.0 if f is None else 1.0 for f in found], g.shape)
        row["marks"] = [None if f is None else [round(f[0], 3), round(f[1], 3)] for f in found]
        rows.append(row)
    return rows


def _row(name, centres, shifts, peaks, shape):
    shifts = np.asarray(shifts, float)
    good = ~np.isnan(shifts).any(1)
    src, dst = centres[good], centres[good] + shifts[good]
    if len(src) == 0:
        m, angle, scale = np.array([[1, 0, 0], [0, 1, 0]], float), 0.0, 1.0
    else:
        m, angle, scale = ops.fit_similarity(src, dst, allow_scale=len(src) >= 2)
    cx, cy = shape[1] / 2, shape[0] / 2
    centre_shift = m @ np.array([cx, cy, 1.0]) - np.array([cx, cy])
    residual = float(np.abs((np.hstack([src, np.ones((len(src), 1))]) @ m.T) - dst).max()) if len(src) else 0.0
    return {"frame": name, "dx": round(float(centre_shift[0]), 4), "dy": round(float(centre_shift[1]), 4),
            "rotation_deg": round(angle, 5), "scale": round(scale, 6), "matrix": np.round(m, 6).tolist(),
            "region_shifts": [[round(float(a), 4), round(float(b), 4)] for a, b in shifts],
            "match_min": round(float(min(peaks)), 4), "fit_residual_px": round(residual, 4)}


def run_measure(args, kind):
    paths = list_frames(args.frames, args.pattern)
    first, _ = _load_grey(paths[0])
    regions = [parse_region(r, first.shape) for r in args.region]
    if not 0 <= args.reference < len(paths):
        raise ValueError("--reference is outside the frame list")
    if kind == "measure":
        rows = region_motion(paths, regions, args.reference, args.upsample)
    else:
        rows = mark_motion(paths, regions, args.polarity)
    names = [r["frame"] for r in rows]
    channels = {"dx": [r["dx"] for r in rows], "dy": [r["dy"] for r in rows]}
    if len(regions) >= 2:
        channels.update(rotation_deg=[r["rotation_deg"] for r in rows], scale=[r["scale"] for r in rows])
    max_drift = None if args.max_drift is None else finite(args.max_drift, "max_drift", 0)
    summary, findings = analyse_motion(names, channels, args.window, finite(args.bump_px, "bump_px", 0), max_drift, WEAK_MATCH)
    if kind == "measure":
        # A low-texture region under sensor or compression noise scores low in every frame and still measures
        # well; what matters is a frame scoring well below the shot's own typical match (something crossed it).
        scores = [r["match_min"] for r in rows if r["frame"] != names[args.reference]]
        typical = float(np.median(scores)) if scores else 1.0
        summary["match_median"] = round(typical, 4)
        weak = [r["frame"] for r in rows if r["match_min"] < min(typical - 0.15, WEAK_MATCH) or r["match_min"] < 0.4]
        if weak:
            findings.append(finding("WARN", "weak-match", f"{len(weak)} frames match the reference region much worse than "
                                    "the rest of the shot: something crossed it or its light changed. Those values are "
                                    "not reliable; choose a region nothing passes through", frames=weak[:30]))
        if typical < 0.6:
            findings.append(finding("WARN", "low-texture-region", f"the regions match at only {typical:.2f} on average: "
                                    "too little texture against the noise. Shifts are still estimated, less precisely; "
                                    "add registration marks or choose a textured, static region"))
    if kind == "marks":
        lost = [r["frame"] for r in rows if r["marks"] and any(m is None for m in r["marks"])]
        if lost:
            findings.append(finding("WARN", "mark-lost", "a mark was not found in some frames", frames=lost[:30]))
    if len(regions) >= 2:
        rot = summary["rotation_deg"]
        if abs(rot["largest"]) > 0.05:
            findings.append(finding("WARN", "rotation", f"the frame turns up to {rot['largest']} degrees: a loose peg or "
                                    "a twisting rig; align fully or fix the physical registration"))
    findings = findings or [finding("PASS", "registered", "the declared regions stay put within the limits")]
    report = {"tool": TOOL, "operation": kind, "frames": len(rows), "regions": [list(r) for r in regions],
              "reference": names[args.reference], "window": args.window, "summary": summary, "per_frame": rows,
              "findings": findings, "status": overall(findings),
              "note": "only the declared regions are measured; the subject's own movement is not a registration error"}
    return report


def run_points(spec, max_drift=None):
    limit = spec.get("max_drift", max_drift)
    if limit is not None:
        limit = finite(limit, "max_drift", 0)
    if "points" in spec:
        raw = spec["points"]
        if not isinstance(raw, list) or len(raw) < 2:
            raise ValueError("points must hold at least two [x, y] samples")
        frames = [{"frame": i, "anchors": {"point": p}} for i, p in enumerate(raw)]
    else:
        frames = spec.get("frames")
        if not isinstance(frames, list) or len(frames) < 2:
            raise ValueError("frames must hold at least two entries with anchors")
    base = frames[0]["anchors"]
    rows, peak = [], 0.0
    for f in frames:
        values = {}
        for name, b in base.items():
            if name in f.get("anchors", {}):
                p = [finite(v, f"{name} coordinate") for v in f["anchors"][name]]
                if len(p) != 2:
                    raise ValueError("anchors are [x, y]")
                values[name] = round(math.hypot(p[0] - b[0], p[1] - b[1]), 4)
        rows.append({"frame": f.get("frame"), "anchor_drift": values,
                     "mean": round(float(np.mean(list(values.values()))), 4) if values else None,
                     "max": max(values.values()) if values else None})
        peak = max(peak, max(values.values(), default=0.0))
    findings = []
    if limit is not None and peak > limit:
        findings.append(finding("FAIL", "drift-over-limit", f"an anchor drifts {peak} px, over the {limit} px limit"))
    findings = findings or [finding("PASS", "within-limit" if limit is not None else "measured",
                                    f"largest anchor drift {peak} px")]
    return {"tool": TOOL, "operation": "points", "frames": rows, "peak_drift": peak, "max_drift": limit,
            "findings": findings, "status": overall(findings),
            "note": "supplied positions only; measure the frames themselves with measure or marks"}


# ---------------------------------------------------------------- aligning
def _params(m):
    m = np.asarray(m, float)
    scale = math.hypot(m[0, 0], m[1, 0])
    return math.atan2(m[1, 0], m[0, 0]), math.log(max(scale, 1e-9)), m[0, 2], m[1, 2]


def _matrix(angle, log_scale, tx, ty):
    s = math.exp(log_scale)
    return np.array([[s * math.cos(angle), -s * math.sin(angle), tx], [s * math.sin(angle), s * math.cos(angle), ty]])


def _compose(a, b):
    """(a o b)(p) = a(b(p)) for 2x3 matrices."""
    A, B = np.vstack([a, [0, 0, 1]]), np.vstack([b, [0, 0, 1]])
    return (A @ B)[:2]


def _invert(m):
    return np.linalg.inv(np.vstack([m, [0, 0, 1]]))[:2]


def run_align(args):
    paths = list_frames(args.frames, args.pattern)
    if args.transforms:
        data = load_json(args.transforms)
        rows = data["per_frame"]
        if len(rows) != len(paths) or [r["frame"] for r in rows] != [p.name for p in paths]:
            raise ValueError("--transforms lists different frames from --frames")
    elif args.region:
        first, _ = _load_grey(paths[0])
        rows = region_motion(paths, [parse_region(r, first.shape) for r in args.region], 0, 20)
    else:
        raise ValueError("give --transforms or at least one --region")
    measured = [np.asarray(r["matrix"], float) for r in rows]
    if args.mode == "jitter":
        params = np.array([_params(m) for m in measured])
        smooth = np.stack([local_trend(params[:, k], args.window) for k in range(4)], 1)
        intended = [_matrix(*p) for p in smooth]
    elif args.mode == "full":
        intended = [np.array([[1, 0, 0], [0, 1, 0]], float)] * len(measured)
    else:
        raise ValueError("--mode is full or jitter")
    out = output_folder(args.out_dir, args.force)
    applied, margins = [], []
    first_array, info = read_image(paths[0])
    bits = args.bits or (16 if info.get("bits") == 16 else 8)
    h, w = first_array.shape[:2]
    corners = np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], float)
    for p, m, s in zip(paths, measured, intended):
        sample = _compose(m, _invert(s))
        array, _ = read_image(p)
        result = ops.warp_frame(array, sample, order=args.order, fill=args.fill)
        write_image(out / (p.stem + ".png"), result, bits=bits, force=args.force, sources=paths)
        moved = corners @ sample.T - corners[:, :2]
        margins.append(float(np.abs(moved).max()))
        applied.append({"frame": p.name, "sample_matrix": np.round(sample, 6).tolist(),
                        "border_px": round(margins[-1], 3)})
    write_text(out / "registration.json", dumps({"mode": args.mode, "window": args.window, "order": args.order,
                                                 "fill": args.fill, "frames": applied,
                                                 "note": "output(x, y) = input(sample_matrix @ [x, y, 1])"}), args.force)
    findings = []
    worst = max(margins)
    if worst > 0.01 * min(h, w):
        findings.append(finding("WARN", "border", f"the correction moves the picture up to {worst:.1f} px, so edges show "
                                f"the {args.fill} fill: crop or overscan by at least {math.ceil(worst)} px"))
    if args.order == 1:
        findings.append(finding("WARN", "bilinear-softening", "bilinear resampling softens each frame by a different "
                                "amount with its sub-pixel offset, which can read as sharpness flicker; use --order 3"))
    findings = findings or [finding("PASS", "aligned", f"{len(paths)} frames resampled; review them at speed for "
                                    "remaining jitter and for any wobble that was meant to stay")]
    return {"tool": TOOL, "operation": "align", "mode": args.mode, "frames": len(paths), "out_dir": str(out),
            "largest_border_px": round(worst, 3), "bits": bits, "transforms_written": str(out / "registration.json"),
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def _scene(rng, h=120, w=160):
    from scipy.ndimage import gaussian_filter
    base = gaussian_filter(rng.random((h, w)), 1.5)
    base = 0.25 + 0.5 * (base - base.min()) / np.ptp(base)
    base[10:16, 20:26] = 0.02          # a dark registration mark, top left
    base[10:16, 130:136] = 0.02        # and top right
    return base


def self_test():
    from scipy.ndimage import shift as nd_shift
    rng = np.random.default_rng(7)
    base = _scene(rng)
    n = 21
    drift = np.linspace(0, 1.2, n)                 # slow creep to the right
    shake = rng.normal(0, 0.6, n)                  # vertical jitter
    shake[0] = 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        frames = root / "frames"
        frames.mkdir()
        for i in range(n):
            f = nd_shift(base, (shake[i], drift[i]), order=3, mode="nearest")
            f[60:100, 40 + 3 * i:60 + 3 * i] = 0.95       # the subject moves through the middle, outside the regions
            write_image(frames / f"f{i:03d}.png", np.clip(f, 0, 1)[..., None], bits=16)
        ns = argparse.Namespace(frames=str(frames), pattern="*.png", region=["5,5,40,30", "115,5,40,30"], reference=0,
                                upsample=20, window=9, bump_px=1.0, max_drift=None, polarity="dark")
        rep = run_measure(ns, "measure")
        dx = np.array([r["dx"] for r in rep["per_frame"]])
        dy = np.array([r["dy"] for r in rep["per_frame"]])
        assert np.abs(dx - drift).max() < 0.12 and np.abs(dy - shake).max() < 0.12, (dx - drift, dy - shake)
        codes = {f["code"] for f in rep["findings"]}
        assert {"jitter", "drift"} <= codes and "weak-match" not in codes, rep["findings"]
        mk = run_measure(argparse.Namespace(**{**vars(ns), "region": ["14,4,18,18", "124,4,18,18"]}), "marks")
        mdx = np.array([r["dx"] for r in mk["per_frame"]])
        assert np.abs(mdx - drift).max() < 0.2, mdx - drift
        ns.max_drift = 0.5
        assert run_measure(ns, "measure")["status"] == "FAIL"
        # align: jitter mode keeps the creep, full mode removes it
        aligned = run_align(argparse.Namespace(frames=str(frames), pattern="*.png", transforms=None,
                                               region=["5,5,40,30", "115,5,40,30"], mode="jitter", window=9,
                                               out_dir=str(root / "jit"), fill="edge", order=3, bits=None, force=False))
        assert aligned["bits"] == 16
        ns2 = argparse.Namespace(**{**vars(ns), "frames": str(root / "jit"), "max_drift": None})
        after = run_measure(ns2, "measure")
        assert after["summary"]["dy"]["jitter_rms"] < 0.1 and abs(after["summary"]["dx"]["drift"] - 1.2) < 0.15, after["summary"]
        full = run_align(argparse.Namespace(frames=str(frames), pattern="*.png", transforms=None, region=["5,5,40,30"],
                                            mode="full", window=9, out_dir=str(root / "full"), fill="edge", order=3,
                                            bits=None, force=False))
        after_full = run_measure(argparse.Namespace(**{**vars(ns2), "frames": str(root / "full")}), "measure")
        assert after_full["summary"]["dx"]["largest"] < 0.12, after_full["summary"]
        try:
            run_align(argparse.Namespace(frames=str(frames), pattern="*.png", transforms=None, region=["5,5,40,30"],
                                         mode="full", window=9, out_dir=str(root / "full"), fill="edge", order=3,
                                         bits=None, force=False))
            raise AssertionError("a used output folder must not be written without --force")
        except FileExistsError:
            pass
        assert full["status"] in ("PASS", "WARN")
        # a knock at frame 12 that stays
        bumped = root / "bumped"
        bumped.mkdir()
        for i in range(n):
            f = nd_shift(base, (0, 2.0 if i >= 12 else 0.0), order=3, mode="nearest")
            write_image(bumped / f"b{i:03d}.png", np.clip(f, 0, 1)[..., None], bits=16)
        b = run_measure(argparse.Namespace(**{**vars(ns2), "frames": str(bumped), "region": ["5,5,40,30"]}), "measure")
        assert b["summary"]["dx"].get("bumps_at") == ["b012.png"], b["summary"]["dx"]
    pts = run_points({"points": [[100, 100], [100.2, 99.9], [100.1, 100.1]], "max_drift": 0.5})
    assert pts["status"] == "PASS" and abs(pts["peak_drift"] - 0.2236) < 1e-3
    try:
        run_points({"points": [[0, 0], [0, 0]], "max_drift": -1})
        raise AssertionError("a negative tolerance must be refused")
    except ValueError:
        pass
    anchors = run_points({"frames": [{"frame": 1, "anchors": {"a": [0, 0], "b": [10, 0]}},
                                     {"frame": 2, "anchors": {"a": [0.3, 0], "b": [10, 0.4]}}]})
    assert anchors["frames"][1]["max"] == 0.4
    return {"tool": TOOL, "self_test": "PASS", "checks": ["sub-pixel drift and jitter", "subject outside regions",
                                                          "mark centroids", "drift limit", "align jitter keeps creep",
                                                          "align full", "refuse used folder", "bump", "points",
                                                          "negative tolerance refused", "anchors"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    for name in ("measure", "marks"):
        p = sub.add_parser(name)
        p.add_argument("--frames", required=True)
        p.add_argument("--pattern", default="*")
        p.add_argument("--region", action="append", required=True, help="x,y,w,h of a region that should stay still")
        p.add_argument("--reference", type=int, default=0, help="index of the reference frame (from 0)")
        p.add_argument("--window", type=int, default=9, help="odd number of frames for the trend")
        p.add_argument("--bump-px", type=float, default=1.0)
        p.add_argument("--max-drift", type=float, help="largest allowed movement in pixels")
        p.add_argument("--upsample", type=int, default=20, help="sub-pixel refinement factor")
        p.add_argument("--polarity", choices=("dark", "bright"), default="dark")
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
    p = sub.add_parser("points")
    p.add_argument("spec")
    p.add_argument("--max-drift", type=float)
    p = sub.add_parser("align")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--transforms")
    p.add_argument("--region", action="append")
    p.add_argument("--mode", choices=("full", "jitter"), default="jitter")
    p.add_argument("--window", type=int, default=9)
    p.add_argument("--fill", choices=("edge", "black", "transparent"), default="edge")
    p.add_argument("--order", type=int, choices=(1, 3), default=3)
    p.add_argument("--bits", type=int, choices=(8, 16))
    p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose measure, marks, points or align, or --self-test")
    try:
        if args.cmd in ("measure", "marks"):
            report = run_measure(args, args.cmd)
            emit_json(report, args.output, args.force)
        elif args.cmd == "points":
            report = run_points(load_json(args.spec), args.max_drift)
            emit_json(report)
        else:
            report = run_align(args)
            emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
