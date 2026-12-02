#!/usr/bin/env python3
"""Audit how a piece ends or repeats, either from declared states or from the delivered frames.

State mode (JSON): compares the first and last state of a sequence, property by property, with tolerances and
optional velocities, against an intent: seamless-loop, causal-loop (the ending recreates the start after a
visible consequence), closure or settle (comes to rest), cliff or hand-off (ends in motion on purpose).

Frames mode (--frames FILE_OR_FOLDER): reads an animated GIF, APNG or WebP, a folder of numbered images
(with --fps) or, when ffmpeg is found, a video, and measures real pixels: the step between every pair of
frames including the wrap from the last to the first, the wrap step against the steps either side of it, speed across the
wrap, how long the start and the end hold still, the longest hold (the payoff state), and whether the first
frame, which is what a static fallback usually shows, matches the settled state.

Thresholds are the caller's; the defaults only decide what is flagged. Exit 0 for PASS or WARN, 1 for FAIL, 2
for unusable input.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import statistics
import subprocess
import tempfile
from pathlib import Path

from _narrative_io import InputError, emit, exit_code, finding, load_json, main_guard, number, status_of, ensure_object

TOOL = "loop_ending_audit"
MODES = ("seamless-loop", "causal-loop", "closure", "settle", "cliff", "hand-off")


def vec_dist(a, b) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def audit_states(spec: dict) -> dict:
    first, last = spec.get("first", {}), spec.get("last", {})
    mode = str(spec.get("mode", "closure"))
    if mode not in MODES:
        raise InputError(f"mode must be one of {MODES}")
    tol = spec.get("tolerances", {}) or {}
    for k, v in tol.items():
        if number(v, f"tolerances.{k}") < 0:
            raise InputError(f"tolerances.{k} must not be negative")
    findings, diff = [], {}
    strict = mode in ("seamless-loop", "causal-loop")
    for key in sorted(set(first) | set(last)):
        a, b = first.get(key), last.get(key)
        lim = float(tol.get(key, 0))
        if isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in a + b):
            d = vec_dist(a, b)
        elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
            d = abs(float(a) - float(b))
        else:
            d = 0.0 if a == b else 1.0
            lim = 0.0
        diff[key] = d
        if strict and d > lim:
            findings.append(finding("WARN", "loop-mismatch", f"{key} differs across the boundary by {d:g} (tolerance {lim:g})",
                                    "Make the ending recreate the start, or record that the difference is the consequence of the loop.", first=a, last=b))
    vel = spec.get("velocity") or {}
    for key in sorted(set(vel.get("first", {})) | set(vel.get("last", {}))):
        va, vb = vel.get("first", {}).get(key), vel.get("last", {}).get(key)
        if va is None or vb is None:
            findings.append(finding("WARN", "velocity-missing", f"{key}: velocity given on one side only", "Give both the velocity entering the wrap and leaving it."))
            continue
        d = vec_dist(va, vb) if isinstance(va, list) else abs(float(va) - float(vb))
        lim = float((vel.get("tolerance") or {}).get(key, 0))
        diff[f"{key}.velocity"] = d
        if mode == "seamless-loop" and d > lim:
            findings.append(finding("WARN", "speed-jump-at-wrap", f"{key}: speed changes by {d:g} across the wrap (tolerance {lim:g}) even though the position matches",
                                    "Match the speed as well as the position at the seam, or put a stop or an eased turn there."))
    if mode == "causal-loop" and not spec.get("consequence"):
        findings.append(finding("WARN", "no-consequence", "a causal loop needs a readable consequence before the reset, and none is described", "Say what the viewer sees (emptied, closed, transferred) and hold it before the cycle restarts."))
    if mode in ("closure", "settle", "hand-off", "cliff") and not strict and all(d == 0 for d in diff.values()) and diff:
        findings.append(finding("WARN", "ending-equals-start", "the last state equals the first although the intent is not a loop",
                                "If the story ends where it began, say causal-loop and name the consequence; otherwise let the ending show what changed."))
    return {"tool": TOOL, "mode_of_input": "state", "intent": mode, "status": status_of(findings), "differences": diff, "findings": findings,
            "interpretation_boundary": "Equal endpoints can support a seamless loop. Speed, phase and the meaning of the return still need playback over several cycles."}


# ---------------------------------------------------------------------------------------------
# Frames mode
# ---------------------------------------------------------------------------------------------

def _np():
    try:
        import numpy as np
        from PIL import Image
        return np, Image
    except Exception as exc:
        raise InputError("frames mode needs numpy and Pillow") from exc


def _gray(np, Image, im, bg=(255, 255, 255), width=192):
    im = im.convert("RGBA")
    base = Image.new("RGBA", im.size, bg + (255,))
    base.alpha_composite(im)
    g = base.convert("L")
    if g.width > width:
        g = g.resize((width, max(1, round(g.height * width / g.width))), Image.BILINEAR)
    return np.asarray(g, dtype=np.float32)


def find_ffmpeg() -> str | None:
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def load_frames(path: str, fps: float | None, bg=(255, 255, 255)):
    np, Image = _np()
    p = Path(path)
    frames, delays = [], []
    if p.is_dir():
        files = sorted(f for f in p.iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"))
        if not files:
            raise InputError(f"no images in {p}")
        if not fps:
            raise InputError("a folder of frames needs --fps")
        for f in files:
            with Image.open(f) as im:
                frames.append(_gray(np, Image, im, bg))
            delays.append(1000.0 / fps)
        return frames, delays, "folder"
    if p.suffix.lower() in (".gif", ".png", ".apng", ".webp"):
        from PIL import ImageSequence
        with Image.open(p) as im:
            for fr in ImageSequence.Iterator(im):
                frames.append(_gray(np, Image, fr, bg))
                delays.append(float(fr.info.get("duration", 0) or (1000.0 / fps if fps else 100.0)))
        return frames, delays, "animated image"
    ff = find_ffmpeg()
    if not ff:
        raise InputError("reading a video needs ffmpeg (not found); export a GIF, APNG or a folder of frames instead")
    probe = subprocess.run([ff, "-hide_banner", "-i", str(p)], capture_output=True, text=True)
    import re
    m = re.search(r"(\d+(?:\.\d+)?) fps", probe.stderr)
    rate = fps or (float(m.group(1)) if m else None)
    if not rate:
        raise InputError("could not read the video's frame rate; pass --fps")
    w = 192
    r = subprocess.run([ff, "-v", "error", "-i", str(p), "-vf", f"scale={w}:-2", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise InputError("ffmpeg could not decode the video")
    sz = re.search(r"Stream.*Video.* (\d{2,5})x(\d{2,5})", probe.stderr)
    h = max(2, round(int(sz.group(2)) * w / int(sz.group(1)))) // 2 * 2 if sz else None
    if not h:
        raise InputError("could not read the video size")
    arr = np.frombuffer(r.stdout, dtype=np.uint8)
    n = arr.size // (w * h)
    for i in range(n):
        frames.append(arr[i * w * h:(i + 1) * w * h].reshape(h, w).astype(np.float32))
        delays.append(1000.0 / rate)
    return frames, delays, "video"


def audit_frames(frames, delays, intent: str, params: dict) -> dict:
    np, _ = _np()
    n = len(frames)
    if n < 2:
        raise InputError("need at least two frames")
    eps = float(params.get("hold_eps", 0.5))
    steps = [float(np.abs(frames[i + 1] - frames[i]).mean()) for i in range(n - 1)]
    wrap = float(np.abs(frames[0] - frames[-1]).mean())
    total_ms = float(sum(delays))
    findings: list[dict] = []
    moving = [s for s in steps if s > eps]
    typical = statistics.median(moving) if moving else 0.0
    # The wrap is judged against the steps either side of it: motion with a changing speed (a sine, an ease)
    # is fastest or slowest at the seam, so the median step over the whole loop is the wrong yardstick.
    neighbour = (steps[-1] + steps[0]) / 2.0
    ratio = (wrap / neighbour) if neighbour > eps else (0.0 if wrap <= eps else math.inf)
    # holds
    lead = 0
    while lead < n - 1 and steps[lead] <= eps:
        lead += 1
    trail = 0
    while trail < n - 1 and steps[n - 2 - trail] <= eps:
        trail += 1
    # Dwell of the first and last image, counting a single frame that is simply given a long delay.
    start_hold = sum(delays[: lead + 1])
    end_hold = sum(delays[n - 1 - trail:])
    med_delay = statistics.median(delays)
    ends_in_motion = trail == 0 and delays[-1] <= 1.5 * med_delay
    extra_hold = max(0.0, start_hold - med_delay) + max(0.0, end_hold - med_delay)
    # longest still run (a lone frame with a long delay counts)
    best, cur_start = (0.0, 0, 0), 0
    for i in range(n):
        if i == n - 1 or steps[i] > eps:
            dur = sum(delays[cur_start:i + 1])
            if dur > best[0]:
                best = (dur, cur_start, i)
            cur_start = i + 1
    payoff_idx = (best[1] + best[2]) // 2 if best[0] else n - 1
    first_vs_payoff = float(np.abs(frames[0] - frames[payoff_idx]).mean())
    first_vs_last = wrap
    # speed across the wrap, per second
    rate_before = steps[-1] / max(delays[-1], 1e-9) * 1000.0
    rate_after = steps[0] / max(delays[0], 1e-9) * 1000.0
    out = {"frames": n, "total_ms": round(total_ms, 1), "wrap_step": round(wrap, 3), "typical_step": round(typical, 3), "neighbour_step": round(neighbour, 3),
           "wrap_to_neighbours": None if math.isinf(ratio) else round(ratio, 3),
           "start_hold_ms": round(start_hold, 1), "end_hold_ms": round(end_hold, 1), "ends_in_motion": ends_in_motion, "longest_hold_ms": round(best[0], 1), "longest_hold_frames": [best[1], best[2]] if best[0] else None,
           "first_vs_last": round(first_vs_last, 3), "first_vs_longest_hold": round(first_vs_payoff, 3),
           "speed_before_wrap_per_s": round(rate_before, 3), "speed_after_wrap_per_s": round(rate_after, 3),
           "moving_ms": round(sum(d for s, d in zip(steps, delays) if s > eps), 1)}
    seam_ratio = float(params.get("seam_ratio", 1.5))
    if intent == "seamless-loop":
        if math.isinf(ratio) or ratio > seam_ratio:
            findings.append(finding("WARN", "seam-pop", f"the wrap step is {out['wrap_to_neighbours']}x the steps either side of it (flag above {seam_ratio})", "Match the end to the start, or hide the reset behind cover (see the loops reference)."))
        if neighbour > eps and wrap <= eps:
            findings.append(finding("WARN", "repeated-endpoint", "the last frame equals the first, so the wrap shows one frame twice and the loop hitches", "Drop the duplicate end frame, or hold deliberately."))
        if typical:
            hi, lo = max(rate_before, rate_after), min(rate_before, rate_after)
            if hi > 0 and (hi - lo) / hi > float(params.get("speed_tol", 0.5)):
                findings.append(finding("WARN", "speed-jump-at-wrap", f"speed changes from {rate_before:.2f} to {rate_after:.2f} per second across the wrap", "Match speed as well as position at the seam."))
        if extra_hold > float(params.get("dead_ms", 500)):
            findings.append(finding("WARN", "dead-time-at-seam", f"{extra_hold:.0f} ms of extra stillness around the seam", "Trim the holds if the loop should flow, or keep them if the pause is the beat."))
        if not moving:
            findings.append(finding("WARN", "static", "no frame-to-frame change above the hold threshold", "Check the frames; a loop that does not move is a still."))
    elif intent in ("closure", "settle"):
        if ends_in_motion:
            findings.append(finding("WARN", "ends-in-motion", "the last frames are still changing", "Let the motion settle and hold the final state, or call the ending a cliff."))
        need = params.get("min_end_hold_ms")
        if need is not None and end_hold < float(need):
            findings.append(finding("WARN", "end-hold-short", f"the ending holds {end_hold:.0f} ms, under the authored {need} ms", "Hold the final state long enough to be read."))
        if first_vs_last > float(params.get("poster_eps", 3.0)) and first_vs_payoff > float(params.get("poster_eps", 3.0)):
            findings.append(finding("WARN", "poster-differs", f"the first frame (a static fallback) differs from the settled state by {first_vs_payoff:.1f}", "Choose or export the fallback from the settled frame, not from the first frame."))
    elif intent == "causal-loop":
        if wrap > float(params.get("loop_eps", 3.0)):
            findings.append(finding("WARN", "ending-does-not-recreate-start", f"the last frame differs from the first by {wrap:.1f}", "A causal loop's ending recreates the starting situation; check what is still different."))
        if best[0] < float(params.get("min_payoff_ms", 400)) or first_vs_payoff < float(params.get("payoff_eps", 3.0)):
            findings.append(finding("WARN", "no-readable-consequence", f"the longest still moment ({best[0]:.0f} ms) is {'absent' if not best[0] else 'not distinct from the start'} (difference {first_vs_payoff:.1f})",
                                    "Hold the payoff state, which should differ from the start, before the return begins."))
    elif intent in ("cliff", "hand-off"):
        if not ends_in_motion and end_hold > float(params.get("rest_ms", 600)):
            findings.append(finding("WARN", "comes-to-rest", f"the ending holds still for {end_hold:.0f} ms, which reads as closure", "If continuation is intended, end on an unresolved movement, question or changed relationship."))
    out["findings"] = findings
    out["status"] = status_of(findings)
    return out


def self_test() -> int:
    assert audit_states({"first": {"position": [0, 0], "opacity": 1, "state": "idle"}, "last": {"position": [0, 0], "opacity": 1, "state": "idle"}, "mode": "seamless-loop", "tolerances": {"position": 0.01, "opacity": 0.01}})["status"] == "PASS"
    bad = audit_states({"first": {"x": 0, "state": "idle"}, "last": {"x": 5, "state": "done"}, "mode": "seamless-loop", "velocity": {"first": {"x": 2}, "last": {"x": -2}, "tolerance": {"x": 0.1}}})
    assert {"loop-mismatch", "speed-jump-at-wrap"} <= {f["code"] for f in bad["findings"]}
    try:
        audit_states({"first": {"x": 0}, "last": {"x": 0}, "tolerances": {"x": -1}})
        raise AssertionError("negative tolerance must be refused")
    except InputError:
        pass
    assert "no-consequence" in {f["code"] for f in audit_states({"first": {"a": 1}, "last": {"a": 1}, "mode": "causal-loop"})["findings"]}
    try:
        np, Image = _np()
    except InputError:
        print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["state mode"], "not_run": ["frames mode (numpy or Pillow missing)"]}))
        return 0
    def cycle(n, hold_end=0, pop=False, hold_start=0):
        out = []
        for i in range(n):
            ph = (i / n) * 2 * math.pi if not pop else (i / (n - 1)) * 1.5 * math.pi
            im = np.full((48, 96), 255, np.uint8)
            x = int(48 + 30 * math.sin(ph))
            im[16:32, max(0, x - 8):x + 8] = 0
            out.append(im.astype(np.float32))
        return [out[0]] * hold_start + out + [out[-1]] * hold_end
    f = cycle(24)
    ok = audit_frames(f, [50.0] * len(f), "seamless-loop", {})
    assert ok["status"] == "PASS" and ok["wrap_to_neighbours"] < 1.5, ok
    dup = audit_frames(f + [f[0]], [50.0] * (len(f) + 1), "seamless-loop", {})
    assert "repeated-endpoint" in {x["code"] for x in dup["findings"]}, dup
    p = cycle(24, pop=True)
    assert "seam-pop" in {x["code"] for x in audit_frames(p, [50.0] * len(p), "seamless-loop", {})["findings"]}
    h = cycle(24, hold_end=10)
    hr = audit_frames(h, [50.0] * len(h), "closure", {"min_end_hold_ms": 300})
    assert hr["end_hold_ms"] >= 500 and "ends-in-motion" not in {x["code"] for x in hr["findings"]}, hr
    mid = audit_frames(f, [50.0] * len(f), "closure", {})
    assert "ends-in-motion" in {x["code"] for x in mid["findings"]}
    d = tempfile.mkdtemp(prefix="loopaudit_")
    try:
        ims = [Image.fromarray(a.astype(np.uint8)).convert("P") for a in cycle(12, hold_end=6, pop=True)]
        gif = os.path.join(d, "t.gif")
        ims[0].save(gif, save_all=True, append_images=ims[1:], duration=[60] * 12 + [60] * 6, loop=0)
        fr, dl, how = load_frames(gif, None)
        assert how == "animated image" and len(fr) >= 12 and abs(sum(dl) - 18 * 60) < 400, (len(fr), sum(dl))
        rep = audit_frames(fr, dl, "closure", {})
        assert rep["end_hold_ms"] > 0
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["state mode, velocity, negative tolerance", "seamless loop passes, pop and repeated endpoint flagged", "closure hold and mid-motion ending", "GIF read with real delays"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="state-mode JSON: {first, last, mode, tolerances, velocity, consequence}")
    ap.add_argument("--frames", help="frames mode: animated GIF/APNG/WebP, folder of images (with --fps) or video")
    ap.add_argument("--fps", type=float, help="frame rate for a folder of frames or a video")
    ap.add_argument("--intent", choices=MODES, default="closure", help="what the ending is meant to be (frames mode)")
    ap.add_argument("--background", default="255,255,255", help="RGB to composite transparent frames on, default 255,255,255")
    ap.add_argument("--hold-eps", type=float, default=0.5, help="mean 8-bit difference at or under which two frames count as still (default 0.5)")
    ap.add_argument("--seam-ratio", type=float, default=1.5, help="flag a wrap step above this multiple of the mean of the two steps either side of it (default 1.5)")
    ap.add_argument("--min-end-hold-ms", type=float, help="closure: shortest acceptable final hold")
    ap.add_argument("--min-payoff-ms", type=float, default=400, help="causal-loop: shortest acceptable payoff hold (default 400)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    if not a.spec and not a.frames:
        ap.error("give a state file, --frames, or --self-test")

    def run() -> int:
        if a.frames:
            bg = tuple(int(x) for x in a.background.split(","))
            frames, delays, how = load_frames(a.frames, a.fps, bg)
            params = {"hold_eps": a.hold_eps, "seam_ratio": a.seam_ratio, "min_payoff_ms": a.min_payoff_ms}
            if a.min_end_hold_ms is not None:
                params["min_end_hold_ms"] = a.min_end_hold_ms
            rep = {"tool": TOOL, "mode_of_input": "frames", "source": how, "intent": a.intent, **audit_frames(frames, delays, a.intent, params),
                   "interpretation_boundary": "Pixel steps locate seams, holds and unfinished endings. Whether the return makes sense is judged by watching several cycles in context."}
            src = [a.frames]
        else:
            rep = audit_states(ensure_object(load_json(a.spec)))
            src = [a.spec]
        emit(rep, a.output, a.force, src)
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
