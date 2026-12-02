#!/usr/bin/env python3
"""Rotoscope, matte and painted-light shapes through time: interpolate keyed shapes, smooth their chatter while
holding the keys, rasterise them to mattes and composite them, keeping a mapping back to the untouched source.

Subcommands:
  build    per shape, for every frame: keyed points where a key is, tracked samples where they are given, and
           interpolation between (linear, or smooth: Catmull-Rom through the keys over time). A key marked
           break starts a new topology or ownership (a limb passing behind, a hole opening), so nothing is
           interpolated into it and the previous shape holds until it. --smooth L removes temporal chatter by
           a Whittaker smoother (each point's path fitted with a penalty L on its second difference) with the
           keys held exactly and no smoothing across a break. Then each shape is drawn anti-aliased (4x4
           supersampling, optional feather) as a 16-bit matte per frame, and, with --over FRAMES, composited
           over the source frames with its colour, opacity and blend (normal; multiply for painted shadow;
           screen for painted light or rim) into separate output frames. mapping.json lists, per output frame,
           the source frame and its hash and the keys in force, so the painted result can be traced back to
           and rebuilt from the unpainted source.
  chatter  measure only: each shape's chatter (how far its unkeyed frames sit from a smooth local curve through
           their neighbours, never across a key or a break), the frames with the largest, and what --smooth
           would change.

Usage:
  roto_shapes.py build SHAPES.json --out-dir out/ [--smooth 10] [--mattes] [--over plates/ --pattern "*.png"]
      [--points-out points.json] [--force]
  roto_shapes.py chatter SHAPES.json [--smooth 10]
  roto_shapes.py --self-test
SHAPES follows assets/roto-shapes.schema.json and is checked against it. Requires numpy, scipy and Pillow.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _fbf_ops as ops  # noqa: E402
from _fbf_io import (dumps, emit_json, fail_report, finding, list_frames, load_json, output_folder, overall,  # noqa: E402
                     parse_hex, read_image, sha256, write_image, write_text)
from _schema_check import require_valid  # noqa: E402

TOOL = "roto_shapes"


def _segments(keys):
    """Split sorted keys into runs that may be interpolated: a break key starts a new run."""
    runs = [[keys[0]]]
    for k in keys[1:]:
        if k.get("break") or len(k["points"]) != len(runs[-1][-1]["points"]):
            runs.append([k])
        else:
            runs[-1].append(k)
    return runs


def _catmull(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)


def shape_track(shape, frames):
    """{frame: (points array, run index, keyed?)} for frames 1..frames."""
    keys = sorted(shape["keys"], key=lambda k: k["frame"])
    if len({k["frame"] for k in keys}) != len(keys):
        raise ValueError(f"shape {shape['name']} has two keys on one frame")
    samples = {s["frame"]: np.asarray(s["points"], float) for s in shape.get("samples", [])}
    runs = _segments(keys)
    out = {}
    for ri, run in enumerate(runs):
        start = run[0]["frame"]
        end = runs[ri + 1][0]["frame"] - 1 if ri + 1 < len(runs) else frames
        pts = [np.asarray(k["points"], float) for k in run]
        fr = [k["frame"] for k in run]
        for f in range(start, end + 1):
            if f in fr:
                out[f] = (pts[fr.index(f)], ri, True)
                continue
            if f in samples and samples[f].shape == pts[0].shape:
                out[f] = (samples[f], ri, False)
                continue
            if f > fr[-1] or len(fr) == 1:
                out[f] = (pts[-1] if f > fr[-1] else pts[0], ri, False)       # hold the last key of the run
                continue
            j = max(i for i, k in enumerate(fr) if k <= f)
            t = (f - fr[j]) / (fr[j + 1] - fr[j])
            if shape.get("interpolation", "linear") == "smooth":
                p0 = pts[j - 1] if j > 0 else pts[j]
                p3 = pts[j + 2] if j + 2 < len(pts) else pts[j + 1]
                out[f] = (_catmull(p0, pts[j], pts[j + 1], p3, t), ri, False)
            else:
                out[f] = (pts[j] + (pts[j + 1] - pts[j]) * t, ri, False)
    first = keys[0]["frame"]
    for f in range(1, first):
        out[f] = (np.asarray(keys[0]["points"], float), 0, False)            # hold the first key before it
    return out


def chatter_of(track, frames, half=2):
    """How far each unkeyed frame's points sit from a smooth curve: the distance, per frame, from a quadratic
    fitted to the 2*half+1 frames around it. The window never crosses a key (a change of direction at a key is
    the animator's choice) or a break, so a deliberate curve between keys scores near zero and tracked noise
    scores about its own size."""
    per, by_run = {}, {}
    for f in sorted(track):
        by_run.setdefault(track[f][1], []).append(f)
    size = 2 * half + 1
    for fs in by_run.values():
        edges = sorted({fs[0], fs[-1], *(f for f in fs if track[f][2])})
        for a, b in zip(edges[:-1], edges[1:]):
            seg = [f for f in fs if a <= f <= b]
            if len(seg) < size:
                continue
            pts = np.stack([np.asarray(track[f][0], float).reshape(-1) for f in seg])
            for i, f in enumerate(seg):
                if track[f][2]:
                    continue
                lo = min(max(0, i - half), len(seg) - size)
                tt = np.arange(lo, lo + size) - i
                design = np.stack([np.ones(size), tt, tt ** 2], 1)
                fit = np.linalg.lstsq(design, pts[lo:lo + size], rcond=None)[0][0]
                miss = (pts[i] - fit).reshape(-1, 2)
                per[f] = float(np.sqrt(np.mean(np.sum(miss ** 2, axis=1))))
    return per


def whittaker(track, frames, lam):
    """Smooth each run's point paths: minimise sum w (q - p)^2 + lam * sum (second difference of q)^2, with
    keys weighted so heavily that they stay exact."""
    out = dict(track)
    runs = {}
    for f in range(1, frames + 1):
        if f in track:
            runs.setdefault(track[f][1], []).append(f)
    for ri, fs in runs.items():
        n = len(fs)
        if n < 3:
            continue
        p = np.stack([track[f][0] for f in fs])                               # n x points x 2
        w = np.array([1e6 if track[f][2] else 1.0 for f in fs])
        d = np.diff(np.eye(n), 2, axis=0)
        system = np.diag(w) + lam * d.T @ d
        q = np.linalg.solve(system, (w[:, None] * p.reshape(n, -1))).reshape(p.shape)
        for i, f in enumerate(fs):
            out[f] = (q[i], ri, track[f][2])
    return out


def rasterise(points, w, h, feather=0.0, ss=4):
    """Coverage of a closed polygon (even-odd rule) by sampling ss x ss sub-pixel centres per pixel, filled one
    sub-pixel row at a time between sorted edge crossings, so a pixel's value is the share of it inside."""
    p = np.asarray(points, float) * ss
    q = np.roll(p, -1, axis=0)
    big = np.zeros((h * ss, w * ss), bool)
    ys = np.arange(h * ss) + 0.5
    y0, y1 = p[:, 1], q[:, 1]
    for r, y in enumerate(ys):
        crossing = ((y0 <= y) & (y1 > y)) | ((y1 <= y) & (y0 > y))
        if not crossing.any():
            continue
        xs = np.sort(p[crossing, 0] + (y - y0[crossing]) * (q[crossing, 0] - p[crossing, 0]) / (y1[crossing] - y0[crossing]))
        for a, b in zip(xs[0::2], xs[1::2]):
            lo, hi = int(np.ceil(a - 0.5)), int(np.floor(b - 0.5))
            if hi >= lo:
                big[r, max(lo, 0):min(hi, w * ss - 1) + 1] = True
    a = big.reshape(h, ss, w, ss).mean(axis=(1, 3))
    if feather > 0:
        from scipy.ndimage import gaussian_filter
        a = gaussian_filter(a, feather)
    return np.clip(a, 0, 1)


def blend(base, colour, alpha, mode):
    a = alpha[..., None]
    c = np.asarray(colour)
    if mode == "multiply":
        return base * (1 - a + a * c)
    if mode == "screen":
        return 1 - (1 - base) * (1 - a * c)
    return base * (1 - a) + c * a


def build(spec, smooth=0.0):
    require_valid(spec, "roto-shapes.schema.json")
    frames = spec.get("frames") or max(k["frame"] for s in spec["shapes"] for k in s["keys"])
    names = [s["name"] for s in spec["shapes"]]
    if len(set(names)) != len(names):
        raise ValueError("shape names must be unique")
    tracks, report = {}, []
    for shape in spec["shapes"]:
        raw = shape_track(shape, frames)
        before = chatter_of(raw, frames)
        track = whittaker(raw, frames, smooth) if smooth > 0 else raw
        after = chatter_of(track, frames)
        moved = {f: float(np.abs(track[f][0] - raw[f][0]).max()) for f in raw}
        tracks[shape["name"]] = track
        worst = sorted(before, key=lambda f: -before[f])[:5]
        report.append({"shape": shape["name"], "runs": len({v[1] for v in raw.values()}),
                       "breaks_at": [k["frame"] for k in shape["keys"] if k.get("break")],
                       "chatter_rms_px": round(float(np.sqrt(np.mean(np.square(list(before.values()))))), 4) if before else 0.0,
                       "chatter_after_rms_px": round(float(np.sqrt(np.mean(np.square(list(after.values()))))), 4) if after else 0.0,
                       "worst_chatter_frames": worst, "largest_smoothing_move_px": round(max(moved.values()), 3)})
    return frames, tracks, report


def cmd_build(args):
    spec = load_json(args.spec)
    frames, tracks, report = build(spec, args.smooth)
    w, h = spec["width"], spec["height"]
    out = output_folder(args.out_dir, args.force)
    sources = None
    if args.over:
        sources = list_frames(args.over, args.pattern)
        if len(sources) < frames:
            raise ValueError(f"--over has {len(sources)} frames; the shapes run to frame {frames}")
    mapping = []
    for f in range(1, frames + 1):
        entry = {"frame": f, "shapes": {}}
        mattes = {}
        for shape in spec["shapes"]:
            pts, run, keyed = tracks[shape["name"]][f]
            mattes[shape["name"]] = rasterise(pts, w, h, float(shape.get("feather", 0)))
            entry["shapes"][shape["name"]] = {"run": run, "keyed": keyed}
            if args.mattes:
                write_image(out / "mattes" / shape["name"] / f"{shape['name']}_{f:04d}.png",
                            mattes[shape["name"]][..., None], bits=16, force=args.force)
        if sources is not None:
            src = sources[f - 1]
            array, _ = read_image(src)
            rgb, alpha = ops.rgb_of(array)
            if rgb.shape[:2] != (h, w):
                raise ValueError(f"{src.name} is {rgb.shape[1]}x{rgb.shape[0]}; the shapes are {w}x{h}")
            img = rgb.copy()
            for shape in spec["shapes"]:
                colour = parse_hex(shape.get("colour", "#000000"))[0]
                img = blend(img, colour, mattes[shape["name"]] * float(shape.get("opacity", 1.0)),
                            shape.get("blend", "normal"))
            if alpha is not None:
                img = np.concatenate([img, alpha[..., None]], -1)
            write_image(out / "composite" / f"comp_{f:04d}.png", img, force=args.force, sources=sources)
            entry.update(source=src.name, source_sha256=sha256(src))
        mapping.append(entry)
    write_text(out / "mapping.json", dumps({"shapes_file": str(Path(args.spec).resolve()), "smooth": args.smooth,
                                            "frames": mapping,
                                            "note": "source frames are never changed; rebuild from them and the shapes"}),
               args.force)
    if args.points_out:
        pts = {name: {str(f): np.round(v[0], 3).tolist() for f, v in sorted(t.items())} for name, t in tracks.items()}
        write_text(args.points_out, dumps(pts), args.force, [args.spec])
    findings = []
    for r in report:
        if r["chatter_after_rms_px"] > 0.5:
            findings.append(finding("WARN", "chatter", f"{r['shape']} still chatters {r['chatter_after_rms_px']} px RMS "
                                    "between keys: add keys where the shape changes, or raise --smooth",
                                    frames=r["worst_chatter_frames"]))
        if args.smooth and r["largest_smoothing_move_px"] > 3:
            findings.append(finding("WARN", "smoothing-moves-shape", f"smoothing moved {r['shape']} up to "
                                    f"{r['largest_smoothing_move_px']} px: fast action between keys may be getting "
                                    "flattened; key it instead"))
    findings = findings or [finding("PASS", "shapes-built", "shapes built; review them over the plate and over the target "
                                    "background at speed")]
    return {"tool": TOOL, "operation": "build", "frames": frames, "out_dir": str(out), "shapes": report,
            "composited": sources is not None, "findings": findings, "status": overall(findings)}


def cmd_chatter(args):
    frames, _, report = build(load_json(args.spec), args.smooth)
    findings = [finding("WARN", "chatter", f"{r['shape']} chatters {r['chatter_rms_px']} px RMS between keys",
                        frames=r["worst_chatter_frames"]) for r in report if r["chatter_rms_px"] > 0.5]
    findings = findings or [finding("PASS", "steady", "no shape chatters more than 0.5 px RMS between keys")]
    return {"tool": TOOL, "operation": "chatter", "frames": frames, "shapes": report, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    rng = np.random.default_rng(9)
    square = [[20, 20], [40, 20], [40, 40], [20, 40]]
    moved = [[60, 22], [80, 22], [80, 42], [60, 42]]
    tri = [[60, 60], [80, 70], [60, 80]]
    samples = []
    for f in range(2, 12):
        t = (f - 1) / 11
        base = np.array(square) + (np.array(moved) - np.array(square)) * t
        samples.append({"frame": f, "points": (base + rng.normal(0, 1.2, base.shape)).tolist()})
    spec = {"width": 100, "height": 90, "frames": 16,
            "shapes": [{"name": "hand", "colour": "#203040", "opacity": 0.8, "blend": "multiply", "feather": 0.5,
                        "keys": [{"frame": 1, "points": square}, {"frame": 12, "points": moved},
                                 {"frame": 14, "points": tri, "break": True}], "samples": samples},
                       {"name": "rim", "colour": "#ffe0a0", "opacity": 0.7, "blend": "screen", "interpolation": "smooth",
                        "keys": [{"frame": 1, "points": [[5, 5], [15, 5], [10, 15]]},
                                 {"frame": 8, "points": [[5, 25], [15, 25], [10, 35]]},
                                 {"frame": 16, "points": [[5, 5], [15, 5], [10, 15]]}]}]}
    frames, raw, rep = build(spec)
    hand = raw["hand"]
    assert np.allclose(hand[12][0], moved) and np.allclose(hand[13][0], moved) and np.allclose(hand[14][0], tri)
    assert hand[13][1] != hand[14][1], "the break starts a new run"
    _, smooth, rep2 = build(spec, smooth=20)
    h_raw, h_s = rep[0]["chatter_rms_px"], rep2[0]["chatter_after_rms_px"]
    assert h_s < 0.35 * h_raw, (h_raw, h_s)
    assert h_raw > 0.6 and rep[1]["chatter_rms_px"] < 0.2, (h_raw, rep[1]["chatter_rms_px"])   # noise yes, a smooth curve no
    assert np.allclose(smooth["hand"][1][0], square, atol=1e-3) and np.allclose(smooth["hand"][12][0], moved, atol=1e-3)
    a = rasterise(square, 100, 90)
    assert abs(a.sum() - 400) < 2 and a[30, 30] == 1 and a[10, 10] == 0, a.sum()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        plates = root / "plates"
        plates.mkdir()
        for f in range(16):
            write_image(plates / f"p{f + 1:03d}.png", np.full((90, 100, 3), 0.7))
        (root / "shapes.json").write_text(json.dumps(spec), encoding="utf-8")
        r = cmd_build(argparse.Namespace(spec=str(root / "shapes.json"), out_dir=str(root / "out"), smooth=20.0,
                                         mattes=True, over=str(plates), pattern="*.png",
                                         points_out=str(root / "pts.json"), force=False))
        assert r["status"] in ("PASS", "WARN") and r["composited"], r
        comp, _ = read_image(root / "out" / "composite" / "comp_0001.png")
        assert comp[30, 30, 0] < 0.4 and comp[10, 10, 0] > 0.75, (comp[30, 30], comp[10, 10])   # shadow, then rim light
        mapping = json.loads((root / "out" / "mapping.json").read_text())
        assert mapping["frames"][13]["shapes"]["hand"]["keyed"] and mapping["frames"][0]["source"] == "p001.png"
        bad = dict(spec, shapes=[{"name": "x", "keys": [{"frame": 1, "points": [[0, 0], [1, 1]]}]}])
        try:
            build(bad)
            raise AssertionError("a two-point shape must be refused by the schema")
        except ValueError:
            pass
    return {"tool": TOOL, "self_test": "PASS", "checks": ["keys exact", "break holds then switches", "chatter smoothed",
                                                          "keys held while smoothing", "anti-aliased area",
                                                          "multiply and screen composite", "mapping", "schema refusal"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("build")
    p.add_argument("spec")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--smooth", type=float, default=0.0, help="chatter smoothing strength (0 keeps every sample)")
    p.add_argument("--mattes", action="store_true", help="write a 16-bit matte per shape per frame")
    p.add_argument("--over", help="folder of source frames to composite over")
    p.add_argument("--pattern", default="*")
    p.add_argument("--points-out")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("chatter")
    p.add_argument("spec")
    p.add_argument("--smooth", type=float, default=0.0)
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose build or chatter, or --self-test")
    try:
        if args.smooth < 0:
            raise ValueError("--smooth must be 0 or more")
        report = cmd_build(args) if args.cmd == "build" else cmd_chatter(args)
        emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
