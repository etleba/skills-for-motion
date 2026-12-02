#!/usr/bin/env python3
"""Loop seams in frame sequences: how the last frame meets the first, and where a cycle could close.

Subcommands:
  check   every step between neighbouring frames, the wrap (last back to first) included: mean difference
          and share of pixels changed. The wrap is classed as a repeated endpoint (the last frame equals the
          first, which plays one frame twice and hitches), a pop (a much larger change than the cycle's
          typical step), or ordinary. Holds are counted as runs of identical frames, and a hold that runs
          across the seam (frames held at the end and at the start) is reported when it is longer than any hold
          inside the cycle. With --region on the moving subject, its displacement per frame shows whether the
          speed or direction breaks at the wrap.
  return  search a late window of the sequence for frames that return to the opening picture, ranked by
          difference from the first frame and by whether the following step matches the opening step (so the
          motion continues the same way). Cutting before the best candidate closes the cycle.
  dissolve close a cycle that does not return: the last --overlap frames are cross-dissolved into the first
          --overlap frames, so the new cycle is that many frames shorter and its seam joins two consecutive
          original frames. Mixes colour premultiplied by alpha, on code values or in linear light (--space).
          Reports how far apart the two pictures are while they cross-fade (a drawn line shows twice where the
          drawings differ) and checks the new wrap.
  pair    the older endpoint check: mean and peak difference of two images.
  metrics the older check of two numeric summaries ({"first": {"metrics": [...]}, "last": {...}, "tolerance"}).

Usage:
  loop_seam.py check --frames dir/ [--region x,y,w,h] [--pop-ratio 2.5] [--output r.json] [--force]
  loop_seam.py return --frames dir/ [--from 0.6] [--top 5]
  loop_seam.py dissolve --frames dir/ --overlap 6 --out-dir loop/ [--space encoded|linear] [--bits 8|16] [--force]
  loop_seam.py pair --first a.png --last b.png [--tolerance 0]
  loop_seam.py metrics SPEC.json
  loop_seam.py --self-test
Check the encoded file as delivered too: decode it to frames first, because an encoder can add, drop or merge
the frames that make the seam. Requires numpy and Pillow (scipy for --region).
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
from _fbf_io import (emit_json, fail_report, finding, finite, list_frames, load_json, output_folder, overall,  # noqa: E402
                     parse_region, read_image, whole, write_image)

TOOL = "loop_seam"


def _load(paths):
    frames = [read_image(p)[0] for p in paths]
    if len({f.shape for f in frames}) != 1:
        raise ValueError("frames must share one size and channel count")
    return frames


def _diff(a, b):
    d = np.abs(a - b)[..., :3] * 255 if a.shape[-1] >= 3 else np.abs(a - b) * 255
    per = d.max(axis=-1)
    return float(d.mean()), float((per > 8).mean())


def check(paths, region=None, pop_ratio=2.5):
    frames = _load(paths)
    n = len(frames)
    if n < 3:
        raise ValueError("a loop needs at least three frames")
    steps = []
    for i in range(n):
        j = (i + 1) % n
        mean, changed = _diff(frames[i], frames[j])
        steps.append({"from": paths[i].name, "to": paths[j].name, "mean_diff": round(mean, 4),
                      "changed_fraction": round(changed, 5), "wrap": j == 0})
    inner = [s["mean_diff"] for s in steps[:-1]]
    moving = [v for v in inner if v > 0.05]
    typical = float(np.median(moving)) if moving else 0.0
    wrap = steps[-1]
    findings = []
    # holds as runs of identical frames inside the cycle
    same = [s["mean_diff"] < 0.05 for s in steps]
    runs, run = [], 1
    for i in range(n - 1):
        if same[i]:
            run += 1
        else:
            runs.append(run)
            run = 1
    runs.append(run)
    end_hold, start_hold = runs[-1], runs[0]
    longest_inner = max(runs[1:-1], default=1)
    if same[-1]:
        # the last picture equals the first: the two end runs play as one hold at the seam
        across = end_hold + start_hold
        if across <= longest_inner:
            seam = "ordinary"
        elif end_hold == 1 and start_hold == 1:
            seam = "repeated-endpoint"
            findings.append(finding("WARN", "repeated-endpoint", f"{paths[-1].name} is the same picture as "
                                    f"{paths[0].name}: the loop shows it twice and hitches. Drop the last frame"))
        else:
            seam = "hold-across-seam"
            findings.append(finding("WARN", "hold-across-seam", f"{end_hold} held frames at the end join {start_hold} at "
                                    f"the start into a {across}-frame hold at the seam, longer than any hold inside the "
                                    f"cycle ({longest_inner}); trim one side"))
    elif typical > 0 and wrap["mean_diff"] > pop_ratio * typical:
        seam = "pop"
        findings.append(finding("WARN", "seam-pop", f"the wrap changes the picture {wrap['mean_diff'] / typical:.1f} times "
                                "more than a typical step: the cycle does not close. Redraw the last drawings toward the "
                                "first, cut at a return frame (loop_seam.py return), or cover the join with a hold or a "
                                "cross-dissolve", wrap=wrap["mean_diff"], typical=round(typical, 4)))
    else:
        seam = "ordinary"
    report = {"tool": TOOL, "operation": "check", "frames": n, "seam": seam, "wrap_step": wrap,
              "typical_step_mean_diff": round(typical, 4), "holds": runs, "steps": steps}
    if region:
        g = [ops.grey(f) for f in frames]
        r = parse_region(region, g[0].shape)
        vel = []
        for i in range(n):
            dx, dy, score = ops.register_region(g[i], g[(i + 1) % n], r)
            vel.append((dx, dy))
        v = np.array(vel)
        speeds = np.linalg.norm(v, axis=1)
        accel = np.linalg.norm(np.diff(np.vstack([v, v[:1]]), axis=0), axis=1)
        wrap_change = float(accel[-2]) if n > 2 else 0.0
        inner_change = float(np.median(accel[:-2])) if n > 3 else 0.0
        report["region_motion"] = {"velocity_px_per_frame": np.round(v, 3).tolist(),
                                   "speed_change_at_wrap": round(wrap_change, 3),
                                   "typical_speed_change": round(inner_change, 3)}
        if wrap_change > max(0.5, 3 * inner_change):
            findings.append(finding("WARN", "velocity-break", "the subject's speed or direction changes sharply across "
                                    "the wrap: positions match but the motion does not continue. Match the spacing of "
                                    "the last and first steps"))
    findings = findings or [finding("PASS", "seam-closes", "the wrap step is like the others and no hold doubles at the "
                                    "seam; watch several cycles at speed")]
    report.update(findings=findings, status=overall(findings))
    return report


def return_search(paths, start_fraction=0.6, top=5):
    frames = _load(paths)
    n = len(frames)
    lo = max(2, int(n * finite(start_fraction, "from", 0, 1)))
    if lo >= n:
        raise ValueError("the search window is empty; lower --from")
    first_step = _diff(frames[0], frames[1])[0]
    cands = []
    for k in range(lo, n):
        d = _diff(frames[k], frames[0])[0]
        nxt = _diff(frames[k], frames[(k + 1) % n])[0] if k + 1 < n else None
        cands.append({"frame": paths[k].name, "index": k, "difference_to_first": round(d, 4),
                      "next_step": None if nxt is None else round(nxt, 4),
                      "next_step_vs_opening_step": None if nxt is None else round(nxt - first_step, 4)})
    cands.sort(key=lambda c: c["difference_to_first"])
    best = cands[0]
    findings = []
    if best["difference_to_first"] > 3 * max(first_step, 0.05):
        findings.append(finding("WARN", "no-return", "no late frame comes close to the opening picture; the action does "
                                "not return here. Extend the action, redraw toward the start, or cover the seam"))
    findings = findings or [finding("PASS", "return-found", f"cut before {best['frame']}: the loop is frames 1 to "
                                    f"{best['index']} and {best['frame']} is where the opening returns")]
    return {"tool": TOOL, "operation": "return", "frames": n, "searched_from_index": lo, "opening_step": round(first_step, 4),
            "candidates": cands[:top], "findings": findings, "status": overall(findings)}


def blend_frames(a, b, w, space="encoded"):
    """(1 - w) * a + w * b with colour weighted by alpha where the frames have alpha, so a transparent pixel adds
    no colour, in linear light when space is "linear" (code values are sRGB)."""
    ca, aa = ops.split_alpha(a)
    cb, ab = ops.split_alpha(b)
    if space == "linear":
        ca, cb = ops.srgb_decode(np.clip(ca, 0, 1)), ops.srgb_decode(np.clip(cb, 0, 1))
    elif space != "encoded":
        raise ValueError("--space is encoded or linear")
    if aa is None:
        mixed = (1 - w) * ca + w * cb
        alpha = None
    else:
        pre = (1 - w) * ca * aa[..., None] + w * cb * ab[..., None]
        alpha = (1 - w) * aa + w * ab
        mixed = np.where(alpha[..., None] > 1e-9, pre / np.maximum(alpha[..., None], 1e-9), 0.0)
    if space == "linear":
        mixed = ops.srgb_encode(mixed)
    return mixed if alpha is None else np.concatenate([mixed, alpha[..., None]], -1)


def dissolve(paths, overlap, out_dir, space="encoded", bits=None, force=False):
    frames = _load(paths)
    n = len(frames)
    overlap = whole(overlap, "overlap", 1)
    if 2 * overlap >= n or n - overlap < 3:
        raise ValueError(f"--overlap {overlap} is too long for {n} frames; it must be under half of them and leave "
                         "at least three")
    if bits is None:
        bits = 8 if read_image(paths[0])[1].get("bits") == 8 else 16
    out = output_folder(out_dir, force)
    ghost, mapping = [], []
    for i in range(n - overlap):
        if i < overlap:
            w = i / overlap
            a, b = frames[n - overlap + i], frames[i]
            array = a if i == 0 else blend_frames(a, b, w, space)
            if i:
                ghost.append(_diff(a, b)[1])
            mapping.append({"frame": i + 1, "tail": paths[n - overlap + i].name, "head": paths[i].name,
                            "head_weight": round(w, 4)})
        else:
            array = frames[i]
            mapping.append({"frame": i + 1, "source": paths[i].name})
        write_image(out / f"loop_{i + 1:04d}.png", array, bits=bits, force=force, sources=paths)
    wrap = check(list_frames(out, "loop_*.png"))
    spread = float(np.mean(ghost)) if ghost else 0.0
    findings = []
    if spread > 0.05:
        findings.append(finding("WARN", "doubled-structure", f"the two pictures differ over {100 * spread:.1f} per cent of "
                                "the frame while they cross-fade, so drawn lines and edges show twice. Use a longer hold, "
                                "a cut on matching poses, or redraw the last drawings toward the first", share=round(spread, 4)))
    if wrap["seam"] != "ordinary":
        findings.append(finding("WARN", "seam-" + wrap["seam"], "the new wrap is still not ordinary: " + wrap["seam"]))
    findings = findings or [finding("PASS", "dissolved", f"{n - overlap} frames; the wrap now joins consecutive original "
                                    "frames. Watch several cycles at speed, then look at the dissolve for double lines "
                                    "and luminance dips")]
    return {"tool": TOOL, "operation": "dissolve", "frames_in": n, "frames_out": n - overlap, "overlap": overlap,
            "space": space, "bits": bits, "out_dir": str(out), "crossfade_changed_share": round(spread, 4),
            "new_wrap_seam": wrap["seam"], "frames": mapping, "findings": findings, "status": overall(findings)}


def pair(first, last, tolerance=0.0):
    a, _ = read_image(first)
    b, _ = read_image(last)
    findings = []
    if a.shape[:2] != b.shape[:2]:
        findings.append(finding("FAIL", "dimension-mismatch", "the endpoint frames differ in size"))
        return {"tool": TOOL, "operation": "pair", "same_dimensions": False, "findings": findings, "status": "FAIL"}
    k = min(a.shape[-1], b.shape[-1])
    d = np.abs(a[..., :k] - b[..., :k]) * 255
    mean, peak = float(d.mean()), float(d.max())
    if mean > tolerance:
        findings.append(finding("WARN", "pixel-seam", "endpoint difference exceeds the tolerance", mean=round(mean, 4),
                                tolerance=tolerance))
    findings = findings or [finding("PASS", "endpoints-match", "the endpoints differ by no more than the tolerance")]
    return {"tool": TOOL, "operation": "pair", "same_dimensions": True, "size": [a.shape[1], a.shape[0]],
            "mean_abs_channel_difference": round(mean, 4), "peak_channel_difference": round(peak, 2),
            "findings": findings, "status": overall(findings),
            "note": "two frames only; check the whole cycle with check"}


def metrics(spec):
    a = (spec.get("first") or {}).get("metrics")
    b = (spec.get("last") or {}).get("metrics")
    if a is None or b is None:
        raise ValueError("give first.metrics and last.metrics")
    aa = [finite(v, "first.metrics") for v in a]
    bb = [finite(v, "last.metrics") for v in b]
    if len(aa) != len(bb):
        raise ValueError("metric vectors differ in length")
    diffs = [abs(x - y) for x, y in zip(aa, bb)]
    tol = finite(spec.get("tolerance", 0), "tolerance", 0)
    findings = [finding("WARN", "metric-seam", "an endpoint metric differs beyond the tolerance", peak=max(diffs))] \
        if max(diffs, default=0) > tol else [finding("PASS", "metrics-match", "endpoint metrics within tolerance")]
    return {"tool": TOOL, "operation": "metrics", "metric_differences": diffs, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def _cycle(root, name, xs, size=(48, 64)):
    folder = root / name
    folder.mkdir()
    for i, x in enumerate(xs):
        f = np.full(size + (3,), 0.95)
        f[20:30, int(x):int(x) + 8] = (0.1, 0.2, 0.6)
        f[40:44, 4:60] = 0.3
        write_image(folder / f"c{i:03d}.png", f)
    return list_frames(folder, "*.png")


def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        good = check(_cycle(root, "good", [10, 14, 18, 22, 26, 22, 18, 14]))
        assert good["seam"] == "ordinary" and good["status"] == "PASS", good["findings"]
        doubled = check(_cycle(root, "doubled", [10, 14, 18, 22, 18, 14, 10]))
        assert doubled["seam"] == "repeated-endpoint"
        popped = check(_cycle(root, "pop", [10, 12, 14, 16, 18, 20, 22, 40]))
        assert popped["seam"] == "pop", popped["wrap_step"]
        held = check(_cycle(root, "held", [10, 10, 14, 18, 22, 18, 14, 10, 10]))
        assert held["seam"] == "hold-across-seam", held["findings"]
        twos = check(_cycle(root, "twos", [10, 10, 14, 14, 18, 18, 14, 14]))
        assert twos["seam"] == "ordinary" and twos["holds"] == [2, 2, 2, 2], twos
        paths = _cycle(root, "long", [10, 14, 18, 22, 26, 22, 18, 14, 10, 14, 18])
        ret = return_search(paths, 0.5)
        assert ret["candidates"][0]["index"] == 8 and ret["status"] == "PASS", ret["candidates"]
        p = pair(paths[0], paths[8])
        assert p["status"] == "PASS" and p["mean_abs_channel_difference"] == 0
        assert pair(paths[0], paths[2], 0.1)["status"] == "WARN"
        m = metrics({"first": {"metrics": [0.1, 0.2, 0.3]}, "last": {"metrics": [0.1, 0.2, 0.31]}, "tolerance": 0.02})
        assert m["status"] == "PASS"
        try:
            metrics({"first": {"metrics": [1]}, "last": {"metrics": [1, 2]}})
            raise AssertionError("vectors of different length must be refused")
        except ValueError:
            pass
        # dissolve: a one-way move becomes a cycle whose wrap joins consecutive original frames
        way = _cycle(root, "way", [10, 14, 18, 22, 26, 30, 34, 38, 42, 46])
        d = dissolve(way, 3, root / "looped")
        assert d["frames_out"] == 7 and d["new_wrap_seam"] == "ordinary", d
        new = list_frames(root / "looped", "loop_*.png")
        first, _ = read_image(new[0])
        original7, _ = read_image(way[7])
        assert np.abs(first - original7).max() < 1 / 255, "frame 1 is the original frame that follows the new last one"
        fourth, _ = read_image(new[3])
        original3, _ = read_image(way[3])
        assert np.abs(fourth - original3).max() < 1 / 255, "frames after the dissolve are untouched"
        mid, _ = read_image(new[1])
        assert abs(mid[24, 16, 0] - (2 / 3 * 0.95 + 1 / 3 * 0.1)) < 0.01, mid[24, 16]   # one third of the head frame
        try:
            dissolve(way, 3, root / "looped")
            raise AssertionError("a used output folder must not be written without --force")
        except FileExistsError:
            pass
        try:
            dissolve(way, 5, root / "other")
            raise AssertionError("an overlap of half the frames or more must be refused")
        except ValueError:
            pass
    # premultiplied, linear-light mixing
    red_opaque = np.zeros((1, 1, 4))
    red_opaque[..., 0], red_opaque[..., 3] = 1.0, 1.0
    gone = np.zeros((1, 1, 4))
    half = blend_frames(red_opaque, gone, 0.5)
    assert abs(half[0, 0, 0] - 1.0) < 1e-9 and abs(half[0, 0, 3] - 0.5) < 1e-9, half
    black, white = np.zeros((1, 1, 3)), np.ones((1, 1, 3))
    assert abs(blend_frames(black, white, 0.5, "linear")[0, 0, 0] - 0.7354) < 1e-3
    assert abs(blend_frames(black, white, 0.5)[0, 0, 0] - 0.5) < 1e-9
    return {"tool": TOOL, "self_test": "PASS", "checks": ["closing cycle", "repeated endpoint", "pop",
                                                          "hold across seam", "return search", "dissolve", "pair",
                                                          "metrics"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("check")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*")
    p.add_argument("--region", help="x,y,w,h around the moving subject, to compare its motion across the wrap")
    p.add_argument("--pop-ratio", type=float, default=2.5)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("return")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*")
    p.add_argument("--from", dest="start", type=float, default=0.6, help="search from this fraction of the sequence")
    p.add_argument("--top", type=int, default=5)
    p = sub.add_parser("dissolve")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*")
    p.add_argument("--overlap", type=int, required=True, help="frames cross-dissolved at the seam")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--space", choices=("encoded", "linear"), default="encoded")
    p.add_argument("--bits", type=int, choices=(8, 16))
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("pair")
    p.add_argument("--first", required=True)
    p.add_argument("--last", required=True)
    p.add_argument("--tolerance", type=float, default=0.0, help="mean difference in 8-bit levels")
    p = sub.add_parser("metrics")
    p.add_argument("spec")
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose check, return, dissolve, pair or metrics, or --self-test")
    try:
        if args.cmd == "check":
            report = check(list_frames(args.frames, args.pattern), args.region, finite(args.pop_ratio, "pop_ratio", 1))
            emit_json(report, args.output, args.force)
        elif args.cmd == "return":
            report = return_search(list_frames(args.frames, args.pattern), args.start, args.top)
            emit_json(report)
        elif args.cmd == "dissolve":
            report = dissolve(list_frames(args.frames, args.pattern), args.overlap, args.out_dir, args.space, args.bits,
                              args.force)
            emit_json(report)
        elif args.cmd == "pair":
            report = pair(args.first, args.last, finite(args.tolerance, "tolerance", 0))
            emit_json(report)
        else:
            report = metrics(load_json(args.spec))
            emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
