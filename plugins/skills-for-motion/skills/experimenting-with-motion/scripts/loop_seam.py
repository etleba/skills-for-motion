#!/usr/bin/env python3
"""Close a loop on real footage: search the late part of a clip for a frame that returns to the opening, join
the end to the start with a controlled cross-dissolve, and audit the seam.

Subcommands:
  search    compare every frame in a late window with the opening state (frame 0, or --target-frame) and keep
            the candidates with the smallest mismatch, each with its exact presentation time and mismatch, and
            whether the motion continues (the step into the next frame against the opening step). The window
            is a share of the clip (--from, default 0.6) or explicit seconds (--window START,END). A cut before
            the best candidate gives the loop; --write-loop writes those frames. Then look at the neighbouring
            frames, the exposure and the story before accepting the cut.
  dissolve  overlap the last `--overlap` frames onto the first with a cross-dissolve, in encoded or linear
            light. The loop is shorter by the overlap. Reports the cycle length in frames and seconds, the share
            of the picture that differs between the two images while they blend (doubled structure), the dip in
            mean luma inside the blend, the motion inside the blend against the clip, and the new wrap. Writes
            the frames and a GIF.
  check     audit the wrap of a clip as it plays: the step across the wrap against the steps inside the cycle,
            repeated endpoints (the last frame equals the first, which plays twice), and holds that double at
            the seam.

A cross-dissolve hides a seam under a blend; it does not make two different motions one. Where the two ends
show different poses, a cut on a matching pose or a redraw toward the start closes the loop; a dissolve
leaves a ghost, and a long overlap leaves a long one. Every number here is measured on the decoded frames.

Usage:
  loop_seam.py search --input clip.gif|frames/ [--fps 24] [--from 0.6 | --window 2.0,3.5] [--target-frame 0] [--top 5]
      [--write-loop loop/] [--force]
  loop_seam.py dissolve --input frames/ --overlap 8 --out-dir loop/ [--space encoded|linear] [--gif loop.gif] [--force]
  loop_seam.py check --input frames/ [--fps 24]
  loop_seam.py --self-test
Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import (emit_json, finding, load_sequence, luma, missing, not_run, overall, sequence_digest, write_frames,  # noqa: E402
                     write_gif)

TOOL = "loop_seam"


def mismatch(a, b):
    import numpy as np
    d = np.abs(np.asarray(a) - np.asarray(b))
    return float(d.mean()), float((d.max(axis=-1) > 0.03).mean())


def soft_frames(frames):
    """Frames box-blurred by about 4 per cent of the short side, for comparing pictures. A small subject that has moved
    further than its own width differs from itself by the same amount as one that has moved far; the blur keeps the
    distance graded."""
    import numpy as np
    from _exp_ops import box_blur
    h, w = frames[0].shape[:2]
    r = max(2, int(round(0.04 * min(h, w))))
    return [np.stack([box_blur(f[..., c], r) for c in range(3)], axis=-1) for f in frames]


def presentation_times(seq):
    t, out = 0.0, []
    for d in seq.durations_ms:
        out.append(t / 1000.0)
        t += d
    return out


def run_lengths(flags):
    out, start = [], None
    for i, f in enumerate(list(flags) + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            out.append((start, i - start))
            start = None
    return out


def cmd_search(a):
    import numpy as np
    seq = load_sequence(a.input, a.fps)
    n = len(seq)
    times = presentation_times(seq)
    ref_i = a.target_frame
    if not 0 <= ref_i < n:
        raise ValueError("--target-frame is outside the clip")
    if a.window:
        lo_s, hi_s = (float(v) for v in a.window.split(","))
        idx = [i for i, t in enumerate(times) if lo_s <= t <= hi_s and i > ref_i + 1]
    else:
        lo = max(ref_i + 2, int(n * a.from_fraction))
        idx = list(range(lo, n))
    if not idx:
        raise ValueError("the search window holds no frames; widen it")
    sf = soft_frames(seq.frames)
    ref = sf[ref_i]
    opening_step = mismatch(ref, sf[ref_i + 1])[0] if ref_i + 1 < n else 0.0
    typical = float(np.median([mismatch(sf[i], sf[i + 1])[0] for i in range(0, n - 1)]))
    cands = []
    for k in idx:
        mm, share = mismatch(sf[k], ref)
        nxt = mismatch(sf[k], sf[k + 1])[0] if k + 1 < n else None
        cont = mismatch(sf[k + 1], sf[ref_i + 1])[0] if k + 1 < n and ref_i + 1 < n else None
        lum_gap = float(abs(luma(seq.frames[k]).mean() - luma(seq.frames[ref_i]).mean()))
        cands.append({"frame": k, "presentation_time_s": times[k], "mismatch_mean_abs": mm, "changed_share": share,
                      "luma_gap": lum_gap, "next_step": nxt, "next_step_minus_opening_step": None if nxt is None else nxt - opening_step,
                      "continuation_mismatch": cont,
                      "loop_length_frames": k - ref_i, "loop_length_s": times[k] - times[ref_i]})
    # the picture must match first; among equal pictures the one whose next frame also matches the opening's next frame continues the motion
    cands.sort(key=lambda c: (round(c["mismatch_mean_abs"], 6), c["continuation_mismatch"] if c["continuation_mismatch"] is not None else 1.0, c["frame"]))
    best = cands[0]
    findings = []
    floor = max(typical, 1e-4)
    gap = max(2, n // 4)
    far_pairs = [(i, j) for i in range(0, n - gap, max(1, n // 24)) for j in range(i + gap, n, max(1, n // 12))]
    far = float(np.median([mismatch(sf[i], sf[j])[0] for i, j in far_pairs])) if far_pairs else 0.0
    limit = min(3 * max(opening_step, floor), 0.35 * far) if far > 0 else 3 * max(opening_step, floor)
    if best["mismatch_mean_abs"] > limit:
        findings.append(finding("WARN", "no-return", f"no frame in the window is close to the opening picture (best {best['mismatch_mean_abs']:.4f} at frame "
                                f"{best['frame']}, {best['presentation_time_s']:.2f} s, against {far:.4f} between typical distant frames): the action does not "
                                "return there. Extend the action, redraw toward the start, or cover the seam with a cross-dissolve (dissolve)"))
    else:
        findings.append(finding("PASS", "return-found", f"cut before frame {best['frame']} ({best['presentation_time_s']:.3f} s): the loop is "
                                f"{best['loop_length_frames']} frames, {best['loop_length_s']:.3f} s, with mismatch {best['mismatch_mean_abs']:.5f}"))
    if best["continuation_mismatch"] is not None and best["continuation_mismatch"] > 3 * max(opening_step, floor):
        findings.append(finding("WARN", "motion-does-not-continue", f"the picture matches but the frame after it ({best['continuation_mismatch']:.4f} from the "
                                "opening's second frame) does not: the motion there goes a different way, so the loop will change direction or pace at the seam. "
                                "Compare the other candidates", frame=best["frame"]))
    near = [c for c in cands[1:4] if c["mismatch_mean_abs"] <= best["mismatch_mean_abs"] * 1.5 + 1e-6]
    report = {"tool": TOOL, "operation": "search", "frames": n, "target_frame": ref_i, "window_frames": [idx[0], idx[-1]],
              "opening_step": opening_step, "typical_step": typical, "typical_distant_mismatch": far, "candidates": cands[:a.top], "equivalent_candidates": [c["frame"] for c in near],
              "findings": findings, "status": overall(findings),
              "note": "a match of pictures is not a loop: inspect the frames either side, the exposure through the seam and what the story does there"}
    if a.write_loop:
        write_frames(a.write_loop, seq.frames[ref_i:best["frame"]], "loop_", a.force)
        report["loop_written"] = {"dir": str(Path(a.write_loop).resolve()), "frames": best["frame"] - ref_i, "sequence_sha256": sequence_digest(seq.frames[ref_i:best["frame"]])}
    return report


def srgb_to_linear(c):
    import numpy as np
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    import numpy as np
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def blend(a, b, w, space):
    if space == "linear":
        return linear_to_srgb((1 - w) * srgb_to_linear(a) + w * srgb_to_linear(b))
    return (1 - w) * a + w * b


def path_steps(frames):
    """Distance moved by the foreground centroid between consecutive frames, with the wrap as the last entry; None
    when there is no distinct subject."""
    import math
    from _exp_measure import centroid, foreground
    masks, _ = foreground(frames)
    cs = [centroid(m) for m in masks]
    if sum(c is not None for c in cs) < len(cs) * 0.8:
        return None
    out = []
    for i in range(len(cs)):
        p, q = cs[i], cs[(i + 1) % len(cs)]
        out.append(0.0 if p is None or q is None else math.hypot(q[0] - p[0], q[1] - p[1]))
    return out


def wrap_audit(frames, fps, pop_ratio):
    import numpy as np
    n = len(frames)
    steps = [mismatch(frames[i], frames[(i + 1) % n])[0] for i in range(n)]
    inner = steps[:-1]
    moving = [s for s in inner if s > 5e-4]
    typical = float(np.median(moving)) if moving else 0.0
    wrap = steps[-1]
    same = [s < 5e-4 for s in steps]
    runs_ = run_lengths(same[:-1])
    longest_inner = max([l for s, l in runs_ if s > 0] or [1])
    start_hold = next((l for s, l in runs_ if s == 0), 0) + 1 if same[0] else 1
    end_hold = next((l for s, l in runs_ if s + l == n - 1), 0) + 1 if same[-2] else 1
    findings = []
    if same[-1]:
        across = end_hold + start_hold
        if end_hold == 1 and start_hold == 1:
            seam = "repeated-endpoint"
            findings.append(finding("WARN", "repeated-endpoint", "the last frame is the same picture as the first, so the loop shows it twice and hitches. Drop the last frame"))
        elif across > longest_inner:
            seam = "hold-across-seam"
            findings.append(finding("WARN", "hold-across-seam", f"holds at the end and the start join into {across} frames at the seam, longer than any hold inside the cycle ({longest_inner}); trim one side"))
        else:
            seam = "ordinary"
    elif typical > 0 and wrap > pop_ratio * typical:
        seam = "pop"
        findings.append(finding("WARN", "seam-pop", f"the wrap changes the picture {wrap / typical:.1f} times more than a typical step: the cycle does not close. Search for a return frame, cut on a matching pose, or cover the join with a hold or a cross-dissolve"))
    else:
        seam = "ordinary"
    ps = path_steps(frames) if not same[-1] else None
    if ps and seam == "ordinary":
        inner_p = [s_ for s_ in ps[:-1] if s_ > 0]
        mp = float(np.median(inner_p)) if inner_p else 0.0
        if mp > 0 and ps[-1] > pop_ratio * mp:
            seam = "pop"
            findings.append(finding("WARN", "seam-pop", f"the subject jumps {ps[-1] / mp:.1f} times its usual step across the wrap: the motion does not close. "
                                    "Search for a return frame, cut on a matching pose, or cover the join with a hold or a cross-dissolve"))
    return {"seam": seam, "wrap_step": wrap, "typical_step": typical, "longest_inner_hold": longest_inner, "steps": steps}, findings


def cmd_check(a):
    seq = load_sequence(a.input, a.fps)
    if len(seq) < 3:
        raise ValueError("a loop needs at least three frames")
    audit, findings = wrap_audit(soft_frames(seq.frames), seq.fps, a.pop_ratio)
    if not findings:
        findings = [finding("PASS", "seam-closes", "the wrap step is like the others and no hold doubles at the seam; watch several cycles at speed")]
    return {"tool": TOOL, "operation": "check", "frames": len(seq), "seam": audit["seam"], "wrap_step": audit["wrap_step"],
            "typical_step": audit["typical_step"], "pop_ratio": a.pop_ratio, "findings": findings, "status": overall(findings)}


def cmd_dissolve(a):
    import numpy as np
    seq = load_sequence(a.input, a.fps)
    n, ov = len(seq), a.overlap
    if ov < 1 or 2 * ov >= n or n - ov < 3:
        raise ValueError(f"--overlap {ov} is too long for {n} frames: it must be under half of them and leave at least three")
    out, ghost, blend_lum, blend_energy = [], [], [], []
    sf = soft_frames(seq.frames)
    for i in range(n - ov):
        if i < ov:
            w = i / ov
            tail, head = seq.frames[n - ov + i], seq.frames[i]
            f = tail if i == 0 else blend(tail, head, w, a.space)
            if i:
                ghost.append(mismatch(sf[n - ov + i], sf[i])[1])
                blend_lum.append(float(luma(f).mean()))
        else:
            f = seq.frames[i]
        out.append(f)
    for i in range(1, ov):
        blend_energy.append(mismatch(out[i], out[i - 1])[0])
    inner = [mismatch(out[i], out[i - 1])[0] for i in range(ov + 1, len(out))]
    typical = float(np.median(inner)) if inner else 0.0
    ends = [float(luma(seq.frames[n - ov]).mean()), float(luma(seq.frames[ov - 1]).mean())]
    dip = max(0.0, min(ends) - min(blend_lum)) if blend_lum else 0.0
    spread = float(np.mean(ghost)) if ghost else 0.0
    audit, wrap_findings = wrap_audit(soft_frames(out), seq.fps, a.pop_ratio)
    findings = list(wrap_findings)
    if spread > a.max_ghost:
        findings.append(finding("WARN", "doubled-structure", f"the two pictures differ over {spread:.1%} of the frame while they cross-fade, so edges and shapes show twice. "
                                "Use a shorter overlap, a cut on matching poses, or redraw the last frames toward the first", share=spread))
    if dip > a.max_dip:
        findings.append(finding("WARN", "luma-dip", f"mean luma dips by {dip:.3f} inside the blend: two different pictures cross-fading in encoded light lose brightness. "
                                "Try --space linear, or change what is under the blend", dip=dip))
    if typical > 0 and blend_energy and max(blend_energy) > 3 * typical:
        findings.append(finding("WARN", "blend-motion-spike", "the blend moves much more than the rest of the loop; the dissolve reads as an event"))
    if not findings:
        findings = [finding("PASS", "dissolved", f"{len(out)} frames; the wrap now joins consecutive original frames. Look at the blend for doubled lines and brightness")]
    times = seq.durations_ms[:len(out)]
    report = {"tool": TOOL, "operation": "dissolve", "frames_in": n, "frames_out": len(out), "overlap_frames": ov,
              "cycle_length_s": sum(times) / 1000.0, "space": a.space, "doubled_structure_share": spread, "luma_dip": dip,
              "new_wrap": {"seam": audit["seam"], "wrap_step": audit["wrap_step"], "typical_step": audit["typical_step"]},
              "sequence_sha256": sequence_digest(out), "findings": findings, "status": overall(findings)}
    if a.out_dir:
        write_frames(a.out_dir, out, "loop_", a.force)
        report["out_dir"] = str(Path(a.out_dir).resolve())
    if a.gif:
        report["gif"] = write_gif(a.gif, out, times, 0, a.force)
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    import numpy as np
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone)
    from _exp_ops import render_scene
    ap = build_parser()
    checks = []
    with tempfile.TemporaryDirectory(prefix="exp_seam_") as td:
        root = Path(td)
        loop = render_scene("sketch", 24, (96, 54), fy=3.0)
        clip = loop + loop[:12] + [loop[12]]          # 1.5 cycles: frame 24 returns to frame 0
        write_frames(root / "clip", clip)
        r = cmd_search(ap.parse_args(["search", "--input", str(root / "clip"), "--from", "0.6", "--write-loop", str(root / "wl")]))
        best = r["candidates"][0]
        assert best["frame"] == 24 and best["mismatch_mean_abs"] < 1e-6 and abs(best["presentation_time_s"] - 1.0) < 1e-9, best
        assert r["loop_written"]["frames"] == 24 and r["status"] == "PASS"
        checks.append("a 1.5-cycle clip: the search finds frame 24 at 1.000 s with zero mismatch and writes the 24-frame loop")
        w = cmd_search(ap.parse_args(["search", "--input", str(root / "clip"), "--window", "0.2,0.6"]))
        assert w["status"] == "WARN" and any(f["code"] == "no-return" for f in w["findings"]), w["findings"]
        checks.append("a window that excludes the return reports that no frame returns")
        # a clip that stops at 80 per cent of the cycle has a pop at the wrap; a dissolve closes it
        part = [render_scene("sketch", 30, (96, 54))[i] for i in range(24)]
        write_frames(root / "part", part)
        c = cmd_check(ap.parse_args(["check", "--input", str(root / "part")]))
        assert c["seam"] == "pop" and c["status"] == "WARN", c
        d = cmd_dissolve(ap.parse_args(["dissolve", "--input", str(root / "part"), "--overlap", "6", "--out-dir", str(root / "dis"), "--gif", str(root / "dis.gif")]))
        assert d["frames_out"] == 18 and abs(d["cycle_length_s"] - 18 / 24) < 1e-9 and d["new_wrap"]["seam"] == "ordinary", d
        assert d["doubled_structure_share"] > 0.0 and (root / "dis.gif").exists()
        checks.append(f"a clip cut at 80 per cent of its cycle pops at the wrap; a 6-frame dissolve leaves 18 frames, an ordinary wrap and a measured ghost ({d['doubled_structure_share']:.1%})")
        try:
            cmd_dissolve(ap.parse_args(["dissolve", "--input", str(root / "part"), "--overlap", "6", "--out-dir", str(root / "dis")]))
        except FileExistsError:
            checks.append("an existing loop folder is not overwritten")
        else:
            raise AssertionError("overwrote without --force")
        try:
            cmd_dissolve(ap.parse_args(["dissolve", "--input", str(root / "part"), "--overlap", "20", "--out-dir", str(root / "x")]))
        except ValueError:
            checks.append("an overlap longer than half the clip is refused")
        else:
            raise AssertionError("long overlap accepted")
        # linear light keeps the brightness of a cross-fade between two flat greys
        grey = [np.full((20, 20, 3), 0.9)] * 6 + [np.full((20, 20, 3), 0.1)] * 6
        write_frames(root / "grey", grey)
        e = cmd_dissolve(ap.parse_args(["dissolve", "--input", str(root / "grey"), "--overlap", "5", "--out-dir", str(root / "g1"), "--space", "encoded"]))
        l = cmd_dissolve(ap.parse_args(["dissolve", "--input", str(root / "grey"), "--overlap", "5", "--out-dir", str(root / "g2"), "--space", "linear"]))
        from _exp_io import read_image
        enc, lin = float(read_image(root / "g1" / "loop_0002.png").mean()), float(read_image(root / "g2" / "loop_0002.png").mean())
        assert abs(enc - 0.42) < 0.01 and abs(lin - 0.603) < 0.01, (enc, lin)
        checks.append(f"a 40 per cent blend of grey 0.1 into 0.9 is {enc:.2f} in encoded light and {lin:.2f} in linear light, as computed by hand (0.42 and 0.60)")
        # repeated endpoint
        rep = loop + [loop[0]]
        write_frames(root / "rep", rep)
        assert cmd_check(ap.parse_args(["check", "--input", str(root / "rep")]))["seam"] == "repeated-endpoint"
        write_frames(root / "ok", loop)
        assert cmd_check(ap.parse_args(["check", "--input", str(root / "ok")]))["seam"] == "ordinary"
        checks.append("a repeated endpoint is found, and a closed loop is ordinary")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("search")
    p.add_argument("--input", required=True)
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--from", dest="from_fraction", type=float, default=0.6)
    p.add_argument("--window", help="START,END in seconds")
    p.add_argument("--target-frame", type=int, default=0)
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--write-loop")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("dissolve")
    p.add_argument("--input", required=True)
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--overlap", type=int, required=True)
    p.add_argument("--space", choices=["encoded", "linear"], default="encoded")
    p.add_argument("--out-dir")
    p.add_argument("--gif")
    p.add_argument("--max-ghost", type=float, default=0.05)
    p.add_argument("--max-dip", type=float, default=0.03)
    p.add_argument("--pop-ratio", type=float, default=3.0)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("check")
    p.add_argument("--input", required=True)
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--pop-ratio", type=float, default=3.0)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose search, dissolve or check, or --self-test")
    gone = missing("numpy", "PIL")
    if gone:
        emit_json(not_run(TOOL, gone, a.cmd))
        return 0
    try:
        report = {"search": cmd_search, "dissolve": cmd_dissolve, "check": cmd_check}[a.cmd](a)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, a.output, a.force)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
