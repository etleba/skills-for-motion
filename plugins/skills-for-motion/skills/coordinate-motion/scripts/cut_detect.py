#!/usr/bin/env python3
"""Find the cuts, holds and motion hits in a render or in supplied footage from its pixels, and, given
the project's lock, measure in frames where each locked event actually landed.

It reads every frame (video through ffmpeg, animated GIF/APNG/WebP and image sequences through Pillow),
scaled down for analysis, and measures two things between neighbouring frames: the change in the
luminance histogram (which jumps at a cut) and the mean absolute pixel change (motion energy). From them:
  - cuts: frames where the histogram jumps well above its local level;
  - flash frames: a shot only one frame long between two cuts;
  - gradual transitions: a large change over several frames with no single cut (a dissolve or wipe);
  - holds: runs where nothing moves anywhere in frame (the busiest 10x10 block of the 160 px analysis
    frame changes by less than --hold-level), at least --min-hold frames long;
  - shots: the spans between cuts, with timecode at the media's exact rate.

With --lock FILE it checks the render against the locked timing. The lock is JSON:
  {"rate": "25", "tolerance_frames": 1, "offset_s": 0,
   "events": [{"id": "turn", "time_s": 4.0, "kind": "cut"},
              {"id": "logo-hit", "frame": 132, "kind": "hit"},
              {"id": "logo-hold", "time_s": 5.2, "kind": "hold_start"}]}
kind is cut (default), hit (the strongest motion peak near the time), hold_start or hold_end.
offset_s is where the render starts on the lock's timeline. Each event is PASS within the tolerance,
WARN within twice it, FAIL beyond or when nothing is found within --search frames. With
"exhaustive": true, cuts the lock does not name are reported as unplanned.

Usage:
  cut_detect.py MEDIA [--rate R] [--lock lock.json] [--threshold 0.35] [--min-hold 6]
                [--hold-level 2.0] [--output cuts.json] [--force]
  cut_detect.py --self-test
Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input. Needs numpy and Pillow; ffmpeg for video.
Detection reads pixels, so a cut between two near-identical shots, or a match cut, can be missed:
look at the review sheet before trusting a missing cut.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _cm_core as core  # noqa: E402

TOOL = "cut_detect"


def analyse(path, rate=None, threshold=0.35, min_hold=6, hold_level=2.0, gradual_window=8, min_cut_change=10.0):
    import collections
    import numpy as np
    s = core.media_summary(path)
    rate = core.frac(rate) if rate else s["rate"]
    k = gradual_window
    hd, mad, win, local = [0.0], [0.0], [0.0], [0.0]
    ring = collections.deque(maxlen=k)  # the k frames before this one: ring[0] is frame i-k
    prev_h = None
    for i, g in core.iter_gray(path, width=160):
        g16 = g.astype(np.int16)
        h = np.bincount((g >> 3).ravel(), minlength=32).astype(np.float64)
        h /= h.sum()
        if ring:
            hd.append(float(np.abs(h - prev_h).sum()))           # histogram change, 0..2
            d = np.abs(g16 - ring[-1])
            mad.append(float(d.mean()))                          # pixel change between neighbours
            bh, bw = d.shape[0] // 10 * 10, d.shape[1] // 10 * 10
            local.append(float(d[:bh, :bw].reshape(bh // 10, 10, bw // 10, 10).mean(axis=(1, 3)).max()))  # busiest 10x10 block
            win.append(float(np.abs(g16 - ring[0]).mean()) if len(ring) == k else 0.0)  # change across k frames
        ring.append(g16)
        prev_h = h
    n = len(mad) if ring else 0
    if n == 0:
        raise ValueError(f"no frames decoded from {path}")
    hd, mad, win, local = np.array(hd), np.array(mad), np.array(win), np.array(local)
    cuts = []
    for i in range(1, n):
        lo, hi = max(1, i - 12), min(n, i + 13)
        level = float(np.median(np.delete(mad[lo:hi], i - lo))) if hi - lo > 1 else 0.0
        if mad[i] >= max(min_cut_change, 4 * level) and (hd[i] >= threshold or mad[i] >= 4 * min_cut_change):
            cuts.append(i)
    # gradual transitions: the change across k frames is large and coherent (about the sum of the steps), with no cut inside
    windows = []
    for i in range(k, n):
        steps = float(mad[i - k + 1:i + 1].sum())
        spread = steps > 0 and float(mad[i - k + 1:i + 1].max()) <= 0.5 * steps  # no single step dominates
        if win[i] >= 1.8 * min_cut_change and spread and win[i] / steps >= 0.6 and not any(i - k < c <= i for c in cuts):
            windows.append([i - k, i])
    gradual = []
    for a, b in windows:
        if gradual and a <= gradual[-1]["end_frame"]:
            gradual[-1]["end_frame"] = b
        else:
            gradual.append({"start_frame": a, "end_frame": b})
    holds, run = [], None
    for i in range(1, n):
        if local[i] < hold_level:  # nothing moves anywhere, not merely little on average
            run = run if run is not None else i - 1
        else:
            if run is not None and i - run >= min_hold:
                holds.append({"start_frame": run, "end_frame": i - 1})
            run = None
    if run is not None and n - run >= min_hold:
        holds.append({"start_frame": run, "end_frame": n - 1})
    bounds = [0] + cuts + [n]
    shots = [{"start_frame": a, "end_frame": b - 1, "frames": b - a} for a, b in zip(bounds, bounds[1:])]
    flashes = [sh for sh in shots[1:-1] if sh["frames"] == 1]

    def tc(f):
        return core.timecode(f, rate) if rate else f"f{f}"

    def secs(f):
        return round(core.frame_to_time(f, rate), 4) if rate else None

    for sh in shots:
        sh.update({"start_tc": tc(sh["start_frame"]), "start_s": secs(sh["start_frame"])})
    for lst in (holds, gradual):
        for x in lst:
            x.update({"start_tc": tc(x["start_frame"]), "end_tc": tc(x["end_frame"])})
    return {"frames": n, "rate": core.rate_label(rate), "rate_exact": f"{rate.numerator}/{rate.denominator}" if rate else None,
            "cuts": [{"frame": c, "tc": tc(c), "time_s": secs(c), "change": round(float(mad[c]), 2),
                      "histogram_change": round(float(hd[c]), 3)} for c in cuts],
            "shots": shots, "holds": holds, "gradual": gradual, "flash_frames": [sh["start_frame"] for sh in flashes],
            "_mad": mad, "_rate": rate}


def check_lock(result, lock, search=12):
    import numpy as np
    rate = core.frac(lock.get("rate")) or result["_rate"]
    if not rate:
        raise ValueError("the lock or --rate must give a frame rate for an image sequence")
    if result["_rate"] and rate != result["_rate"]:
        raise ValueError(f"the lock is at {core.rate_label(rate)} but the media is {core.rate_label(result['_rate'])}: conform first")
    tol = int(lock.get("tolerance_frames", 1))
    offset = core.time_to_frame(lock.get("offset_s", 0), rate)
    cut_frames = [c["frame"] for c in result["cuts"]]
    mad = result["_mad"]
    rows, findings, matched = [], [], set()
    for k, ev in enumerate(lock.get("events", [])):
        eid = ev.get("id", f"event-{k}")
        kind = ev.get("kind", "cut")
        exp = (int(ev["frame"]) if "frame" in ev else core.time_to_frame(ev["time_s"], rate)) - offset
        if kind == "cut":
            cands = cut_frames
        elif kind == "hold_start":
            cands = [h["start_frame"] for h in result["holds"]]
        elif kind == "hold_end":
            cands = [h["end_frame"] + 1 for h in result["holds"]]
        elif kind == "hit":
            lo, hi = max(1, exp - search), min(len(mad) - 1, exp + search)
            cands = [lo + int(np.argmax(mad[lo:hi + 1]))] if hi >= lo else []
        else:
            raise ValueError(f"event {eid}: unknown kind {kind!r}")
        near = [c for c in cands if abs(c - exp) <= search]
        if not near:
            rows.append({"id": eid, "kind": kind, "expected_frame": exp, "found_frame": None, "drift_frames": None, "status": "FAIL"})
            findings.append(core.finding("FAIL", "event-missing", f"{eid}: no {kind} within {search} frames of "
                                         f"{core.timecode(exp + offset, rate)}", event=eid))
            continue
        found = min(near, key=lambda c: abs(c - exp))
        if kind == "cut":
            matched.add(found)
        drift = found - exp
        st = "PASS" if abs(drift) <= tol else ("WARN" if abs(drift) <= 2 * tol else "FAIL")
        rows.append({"id": eid, "kind": kind, "expected_frame": exp, "found_frame": found, "drift_frames": drift,
                     "drift_ms": round(1000 * drift / float(rate), 1), "status": st})
        if st != "PASS":
            findings.append(core.finding(st, "event-drift", f"{eid}: {kind} lands {drift:+d} frames "
                                         f"({1000 * drift / float(rate):+.0f} ms) from the lock", event=eid, drift_frames=drift))
    if lock.get("exhaustive"):
        extra = [c for c in cut_frames if c not in matched]
        if extra:
            findings.append(core.finding("WARN", "unplanned-cuts", f"{len(extra)} cut(s) the lock does not name",
                                         frames=extra[:30]))
    return rows, findings


def run(path, rate=None, lock=None, threshold=0.35, min_hold=6, search=12, hold_level=2.0):
    res = analyse(path, rate, threshold, min_hold, hold_level)
    findings = []
    if res["flash_frames"]:
        findings.append(core.finding("WARN", "flash-frames", f"{len(res['flash_frames'])} one-frame shot(s): usually a "
                                     "stray frame left by an edit or a render fault", frames=res["flash_frames"][:30]))
    lock_rows = None
    if lock:
        lock_rows, lf = check_lock(res, lock, search)
        findings += lf
        if not lf:
            findings.append(core.finding("PASS", "lock-honoured", f"all {len(lock_rows)} locked events land within "
                                         f"{lock.get('tolerance_frames', 1)} frame(s)"))
    if not findings:
        findings.append(core.finding("PASS", "detected", f"{len(res['cuts'])} cut(s), {len(res['holds'])} hold(s), "
                                     f"{len(res['gradual'])} gradual transition(s)"))
    res.pop("_mad")
    res.pop("_rate")
    out = {"tool": TOOL, "media": str(path), **res, "findings": findings, "status": core.overall(findings)}
    if lock_rows is not None:
        out["lock"] = lock_rows
    return out


# ---------------------------------------------------------------- self-test
def _synthetic(folder):
    """60 frames: shot A (moving square) 0-19, flash frame 20, shot B 21-39 with a hold 25-34, dissolve 40-49 to C."""
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(1)
    folder.mkdir(parents=True, exist_ok=True)

    def base(level):
        return np.clip(rng.normal(level, 3, (90, 160)), 0, 255)

    A, B, C = base(60), base(170), base(110)
    for f in range(60):
        if f < 20:
            img = A.copy()
            x = 10 + f * 5
            img[30:60, x:x + 20] = 240
        elif f == 20:
            img = np.full((90, 160), 250.0)
        elif f < 40:
            img = B.copy()
            if not 25 <= f <= 34:
                x = 20 + (f - 21) * 4
                img[20:50, x:x + 25] = 30
            else:
                img[20:50, 36:61] = 30
        elif f < 50:
            a = (f - 40) / 10
            img = (1 - a) * B + a * C
            img[20:50, 92:117] = 30 * (1 - a) + C[20:50, 92:117] * a
        else:
            img = C.copy()
        Image.fromarray(img.astype(np.uint8)).convert("RGB").save(folder / f"f_{f:04d}.png")


def self_test():
    checks = []
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        seq = t / "seq"
        _synthetic(seq)
        lock = {"rate": "25", "tolerance_frames": 1, "events": [
            {"id": "flash-in", "frame": 20}, {"id": "b-start", "frame": 21}, {"id": "hold", "frame": 25, "kind": "hold_start"},
            {"id": "late", "frame": 18}]}
        rep = run(seq, rate="25", lock=lock)
        cuts = [c["frame"] for c in rep["cuts"]]
        assert 20 in cuts and 21 in cuts, cuts
        assert rep["flash_frames"] == [20], rep["flash_frames"]
        assert any(h["start_frame"] <= 26 and h["end_frame"] >= 33 for h in rep["holds"]), rep["holds"]
        assert rep["gradual"] and rep["gradual"][0]["start_frame"] <= 44 <= rep["gradual"][0]["end_frame"], rep["gradual"]
        by = {r["id"]: r for r in rep["lock"]}
        assert by["flash-in"]["status"] == "PASS" and by["b-start"]["status"] == "PASS", by
        assert by["late"]["drift_frames"] == 2 and by["late"]["status"] == "WARN", by["late"]
        assert abs(by["hold"]["drift_frames"]) <= 1, by["hold"]
        checks += ["cuts", "flash frame", "hold", "dissolve", "lock pass", "lock drift reported in frames"]
        ff = core.tool_path("ffmpeg")
        missing = core.missing_tools("ffmpeg", "ffprobe")
        if not missing:
            core.run([ff, "-v", "error", "-framerate", "30000/1001", "-i", str(seq / "f_%04d.png"), "-c:v", "libx264",
                      "-crf", "14", "-pix_fmt", "yuv420p", str(t / "seq.mp4")])
            rv = run(t / "seq.mp4", lock={"rate": "30000/1001", "events": [{"id": "b", "time_s": float(21 * 1001 / 30000)}]})
            assert rv["rate_exact"] == "30000/1001" and rv["lock"][0]["status"] == "PASS", rv["lock"]
            assert any(c["frame"] == 21 and c["tc"] == "00:00:00;21" for c in rv["cuts"]), rv["cuts"]
            try:
                run(t / "seq.mp4", lock={"rate": "25", "events": []})
                raise AssertionError("a rate mismatch must be refused")
            except ValueError:
                pass
            checks += ["video at 30000/1001 with drop-frame timecode", "rate mismatch refused"]
        else:
            checks.append(f"video path NOT RUN (no {' or '.join(missing)})")
    return {"tool": TOOL, "self_test": "PASS", "checks": checks}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media", nargs="?")
    ap.add_argument("--rate", help="frame rate for an image sequence, e.g. 25 or 30000/1001")
    ap.add_argument("--lock", help="lock JSON to check the render against")
    ap.add_argument("--threshold", type=float, default=0.35, help="histogram change for a cut, 0-2 (default 0.35)")
    ap.add_argument("--min-hold", type=int, default=6, help="frames of near-stillness that count as a hold")
    ap.add_argument("--search", type=int, default=12, help="frames either side to look for a locked event")
    ap.add_argument("--hold-level", type=float, default=2.0, help="largest local change still counted as held (0-255)")
    ap.add_argument("--output")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        core.emit(self_test())
        return 0
    if not a.media:
        ap.error("give a media file or folder, or --self-test")
    try:
        lock = json.loads(Path(a.lock).read_text()) if a.lock else None
        rep = run(a.media, a.rate, lock, a.threshold, a.min_hold, a.search, a.hold_level)
        core.emit(rep, a.output, a.force, [a.media, a.lock])
    except Exception as exc:
        core.emit(core.fail_report(TOOL, exc))
        return 2
    return 1 if rep["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
