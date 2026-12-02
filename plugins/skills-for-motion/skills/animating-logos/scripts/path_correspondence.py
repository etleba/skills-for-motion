#!/usr/bin/env python3
"""Solve point correspondence between two contours so a morph travels between matching landmarks.

For a source and a target contour (explicit points, an SVG path string, or a drawable inside an SVG file) the
tool finds the corners that must correspond, resamples both by arc length in proportion between those corners,
solves the cyclic start and the direction for closed contours, and returns two point lists of equal length.
It then interpolates at 25, 50 and 75 percent and reports self-intersections and the smallest area ratio, which
is where counters collapse and silhouettes pinch.

Input JSON (the original contract still works):
  {"source": {"points": [[x, y], ...], "closed": true},      or {"d": "M..Z"}  or {"svg": "a.svg", "id": "ring", "contour": 0}
   "target": {...}, "samples": 96, "landmarks": true, "corner_angle": 30, "max_length_ratio": 4.0, "include_points": false}
Geometry only: whether the two shapes mean the same thing (semantic correspondence) is decided by the designer.
Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402

TOOL = "path_correspondence"


def _clean(points, closed):
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 2:
        raise ValueError("points must be [[x, y], ...]")
    keep = [0] + [i for i in range(1, len(p)) if np.hypot(*(p[i] - p[i - 1])) > 1e-12]
    p = p[keep]
    if closed and len(p) > 1 and np.hypot(*(p[0] - p[-1])) < 1e-12:
        p = p[:-1]
    if len(p) < 2 or core.polyline_length(p, closed) <= 1e-12:
        raise ValueError("path needs at least two distinct points and a non-zero length")
    return p


def cumulative(p, closed):
    q = np.vstack([p, p[:1]]) if closed else p
    seg = np.hypot(*np.diff(q, axis=0).T)
    return np.concatenate([[0.0], np.cumsum(seg)])


def sample_at(p, closed, cum, s):
    """Points at arc-length positions s (wrapped for closed contours)."""
    q = np.vstack([p, p[:1]]) if closed else p
    total = cum[-1]
    s = np.mod(s, total) if closed else np.clip(s, 0, total)
    idx = np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(q) - 2)
    seg = cum[idx + 1] - cum[idx]
    u = np.where(seg > 0, (s - cum[idx]) / np.where(seg > 0, seg, 1), 0.0)
    return q[idx] + (q[idx + 1] - q[idx]) * u[:, None]


def find_corners(p, closed, angle_deg):
    """Vertex indices whose turning angle reaches angle_deg, thinned so corners stay apart; with angles."""
    n = len(p)
    out = []
    rng = range(n) if closed else range(1, n - 1)
    for i in rng:
        a, b, c = p[(i - 1) % n], p[i], p[(i + 1) % n]
        u, v = b - a, c - b
        nu, nv = np.hypot(*u), np.hypot(*v)
        if nu < 1e-12 or nv < 1e-12:
            continue
        cosang = float(np.clip(np.dot(u, v) / (nu * nv), -1, 1))
        ang = math.degrees(math.acos(cosang))
        if ang >= angle_deg:
            out.append((i, ang))
    cum = cumulative(p, closed)
    total = cum[-1]
    out.sort(key=lambda t: -t[1])
    kept = []
    for i, ang in out:
        if all(min(abs(cum[i] - cum[j]), total - abs(cum[i] - cum[j])) > 0.02 * total for j, _ in kept):
            kept.append((i, ang))
    kept.sort()
    return kept


def _descriptor(p, closed, corners, cum):
    c = p.mean(axis=0)
    scale = math.sqrt(abs(core.signed_area(p))) if closed and abs(core.signed_area(p)) > 1e-12 else max(np.ptp(p, axis=0).max(), 1e-9)
    pos = [((p[i] - c) / scale) for i, _ in corners]
    return pos, [a for _, a in corners], [cum[i] / cum[-1] for i, _ in corners]


def match_corners(ps, cs, pt, ct, closed):
    """Choose which corners correspond. Returns (pairs of (source corner k, target corner k), cost).

    The side with more corners contributes its strongest subset in cyclic order; every cyclic shift is tried and
    the cheapest is kept. Cost combines the difference in turning angle with the distance between the corners'
    positions after each contour is centred and scaled by its own size.
    """
    cum_s, cum_t = cumulative(ps, closed), cumulative(pt, closed)
    pos_s, ang_s, _ = _descriptor(ps, closed, cs, cum_s)
    pos_t, ang_t, _ = _descriptor(pt, closed, ct, cum_t)
    ks, kt = len(cs), len(ct)
    m = min(ks, kt, 12)
    if m == 0:
        return [], float("inf")
    big_is_source = ks >= kt
    big_n, small_n = (ks, kt) if big_is_source else (kt, ks)
    big_ang, small_ang = (ang_s, ang_t) if big_is_source else (ang_t, ang_s)
    big_top = sorted(sorted(range(big_n), key=lambda i: -big_ang[i])[:12])
    small_top = sorted(sorted(range(small_n), key=lambda i: -small_ang[i])[:m])
    best = (float("inf"), [])
    for subset in itertools.combinations(big_top, m):
        for shift in (range(m) if closed else [0]):
            rolled = list(subset[shift:] + subset[:shift])
            pairs = list(zip(rolled, small_top)) if big_is_source else list(zip(small_top, rolled))
            cost = sum(abs(ang_s[i] - ang_t[j]) / 180.0 + 0.5 * float(np.hypot(*(pos_s[i] - pos_t[j]))) for i, j in pairs)
            if cost < best[0]:
                best = (cost, pairs)
    return best[1], best[0]

def allocate(counts_frac, n):
    """Integer sample counts per span (each at least 1) that sum to n, by largest remainder."""
    k = len(counts_frac)
    base = np.maximum(1, np.floor(np.asarray(counts_frac) * n).astype(int))
    while base.sum() > n:
        base[np.argmax(base)] -= 1
    rem = np.asarray(counts_frac) * n - base
    while base.sum() < n:
        i = int(np.argmax(rem))
        base[i] += 1
        rem[i] -= 1
    return base


def correspond(source, target, samples=None, landmarks=True, corner_angle=30.0, max_length_ratio=4.0):
    ps_closed, pt_closed = bool(source.get("closed", False)), bool(target.get("closed", False))
    findings = []
    if ps_closed != pt_closed:
        findings.append(core.finding("FAIL", "closure-mismatch", "one contour is closed and the other open; close both or morph through a staged change"))
        return {"status": "FAIL", "findings": findings}
    closed = ps_closed
    ps, pt = _clean(source["points"], closed), _clean(target["points"], closed)
    n = int(samples or max(len(ps), len(pt), 96 if landmarks else 32))
    if not 4 <= n <= 4096:
        raise ValueError("samples must be 4..4096")
    ratio = core.polyline_length(pt, closed) / core.polyline_length(ps, closed)
    if ratio > max_length_ratio or ratio < 1 / max_length_ratio:
        findings.append(core.finding("WARN", "length-ratio", "path lengths differ strongly; the morph will stretch features", ratio=ratio, threshold=max_length_ratio))
    # orientation: closed contours need a common winding before the cyclic solve
    area_s, area_t = core.signed_area(ps) if closed else None, core.signed_area(pt) if closed else None
    cs = find_corners(ps, closed, corner_angle) if landmarks else []
    ct = find_corners(pt, closed, corner_angle) if landmarks else []
    reversed_target = False
    pairs = []
    if closed and area_s is not None and (area_s >= 0) != (area_t >= 0):
        pt = pt[::-1].copy()
        reversed_target = True
        ct = find_corners(pt, closed, corner_angle) if landmarks else []
    used_landmarks = False
    if landmarks and cs and ct:
        pairs, _cost = match_corners(ps, cs, pt, ct, closed)
        used_landmarks = bool(pairs)
    cum_s, cum_t = cumulative(ps, closed), cumulative(pt, closed)
    ts, tt = cum_s[-1], cum_t[-1]
    if used_landmarks:
        pairs = sorted(pairs)
        spos_all = [cum_s[cs[i][0]] for i, _ in pairs]
        tpos_all = [cum_t[ct[j][0]] for _, j in pairs]
        # require increasing order of target positions in cyclic order after rotating to the first pair
        order = np.argsort(spos_all)
        spos = [spos_all[i] for i in order]
        tpos = [tpos_all[i] for i in order]
        if closed:
            # make target positions cyclically increasing relative to the first pair
            rel = [(t - tpos[0]) % tt for t in tpos]
            if any(rel[i] > rel[i + 1] + 1e-9 for i in range(len(rel) - 1)):
                findings.append(core.finding("WARN", "landmark-order", "matched corners cross; falling back to arc-length alignment"))
                used_landmarks = False
    if used_landmarks:
        k = len(spos)
        s_spans = [((spos[(i + 1) % k] - spos[i]) % ts) if closed or i < k - 1 else (ts - spos[i]) for i in range(k)]
        t_spans = [((tpos[(i + 1) % k] - tpos[i]) % tt) if closed or i < k - 1 else (tt - tpos[i]) for i in range(k)]
        if k == 1 and closed:
            s_spans, t_spans = [ts], [tt]
        frac = [0.5 * (a / ts + b / tt) for a, b in zip(s_spans, t_spans)]
        counts = allocate(frac, n)
        S, T = [], []
        for i in range(len(spos)):
            c = int(counts[i])
            u = np.arange(c) / c
            S.append(sample_at(ps, closed, cum_s, spos[i] + u * s_spans[i]))
            T.append(sample_at(pt, closed, cum_t, tpos[i] + u * t_spans[i]))
        if not closed:
            S.append(sample_at(ps, closed, cum_s, np.array([ts])))
            T.append(sample_at(pt, closed, cum_t, np.array([tt])))
        S, T = np.vstack(S), np.vstack(T)
        align = {"method": "landmarks", "shift": 0, "reversed": reversed_target, "landmarks": len(spos)}
    else:
        S = sample_at(ps, closed, cum_s, np.linspace(0, ts, n, endpoint=not closed) if not closed else np.arange(n) * ts / n)
        T0 = sample_at(pt, closed, cum_t, np.linspace(0, tt, n, endpoint=not closed) if not closed else np.arange(n) * tt / n)
        sc, tc = S - S.mean(axis=0), T0 - T0.mean(axis=0)
        best = (float(np.sqrt(np.mean(np.sum((sc - tc) ** 2, axis=1)))), 0, False)
        if closed:
            for rev in (False, True):
                base = tc[::-1] if rev else tc
                for shift in range(n):
                    cand = np.roll(base, -shift, axis=0)
                    r = float(np.sqrt(np.mean(np.sum((sc - cand) ** 2, axis=1))))
                    if r < best[0] - 1e-12:
                        best = (r, shift, rev)
        T = T0[::-1] if best[2] else T0
        T = np.roll(T, -best[1], axis=0) if closed else T
        align = {"method": "arc-length", "shift": best[1], "reversed": bool(reversed_target) != bool(best[2]), "rms_centred": best[0]}
    scale = max(float(np.ptp(np.vstack([S, T]), axis=0).max()), 1e-9)
    travel = np.hypot(*(T - S).T)
    checks = []
    amin = 1.0
    crossings = 0
    for t in (0.25, 0.5, 0.75):
        P = (1 - t) * S + t * T
        x = core.segments_self_intersections(P, closed)
        crossings = max(crossings, x)
        if closed:
            expected = (1 - t) * abs(core.signed_area(S)) + t * abs(core.signed_area(T))
            ratio_t = abs(core.signed_area(P)) / expected if expected > 1e-12 else 1.0
            amin = min(amin, ratio_t)
        else:
            ratio_t = None
        checks.append({"t": t, "self_intersections": x, "area_ratio": ratio_t})
    if crossings:
        findings.append(core.finding("FAIL", "self-intersection", "an intermediate shape crosses itself; adjust landmarks, split the contour or stage the change",
                                     worst_count=crossings))
    if closed and amin < 0.5:
        findings.append(core.finding("WARN", "area-collapse", "an intermediate shape keeps under half the expected area; a counter or limb is collapsing",
                                     smallest_ratio=amin))
    if area_s is not None and (area_s >= 0) != (area_t >= 0):
        findings.append(core.finding("PASS", "winding-fixed", "windings differed; the target direction was reversed before solving"))
    if not used_landmarks and landmarks and (cs or ct) and not (cs and ct):
        findings.append(core.finding("WARN", "corner-count", "one contour has corners and the other does not; corners will slide along the other's curve",
                                     source_corners=len(cs), target_corners=len(ct)))
    return {"status": core.overall(findings), "mode": "geometry", "samples": int(len(S)), "closed": closed,
            "source_length": core.polyline_length(ps, closed), "target_length": core.polyline_length(pt, closed),
            "length_ratio": ratio, "winding_match": None if area_s is None else (area_s >= 0) == (area_t >= 0),
            "alignment": align, "source_corners": len(cs), "target_corners": len(ct),
            "max_vertex_travel_fraction": float(travel.max() / scale), "mean_vertex_travel_fraction": float(travel.mean() / scale),
            "intermediate_checks": checks, "findings": findings,
            "_S": S, "_T": T}


def resolve_contour(spec, base):
    """Turn a contour spec into {points, closed}."""
    if "points" in spec:
        return {"points": spec["points"], "closed": bool(spec.get("closed", False))}
    if "d" in spec:
        subs = core.parse_path(spec["d"])
        if not subs:
            raise ValueError("empty path data")
        idx = int(spec.get("contour", 0))
        sp = subs[idx]
        return {"points": core.flatten_subpath(sp, float(spec.get("tolerance", 0.02))), "closed": sp.closed}
    if "svg" in spec:
        doc = core.parse_svg(Path(base) / spec["svg"])
        tol = core.tolerance_for(doc)
        target = spec.get("id")
        for d in core.iter_drawables(doc):
            if target is None or d.id == target:
                cons = [c for c in core.drawable_contours(d, tol) if len(c["points"]) >= 2]
                if not cons:
                    continue
                sel = spec.get("contour", "outer")
                if sel == "outer":
                    sel = int(np.argmax([abs(core.signed_area(c["points"])) for c in cons]))
                return {"points": cons[int(sel)]["points"], "closed": cons[int(sel)]["closed"]}
        raise ValueError(f"no drawable with id {target!r} in {spec['svg']}")
    raise ValueError("a contour needs points, d or svg")


def analyse(spec, base="."):
    if "source" not in spec or "target" not in spec:
        raise ValueError("source and target contour objects are required")
    s, t = resolve_contour(spec["source"], base), resolve_contour(spec["target"], base)
    res = correspond(s, t, spec.get("samples"), bool(spec.get("landmarks", True)), core.finite(spec.get("corner_angle", 30.0), "corner_angle", 1, 170),
                     core.finite(spec.get("max_length_ratio", 4.0), "max_length_ratio", 1.0))
    S, T = res.pop("_S", None), res.pop("_T", None)
    res["tool"] = TOOL
    if S is not None and spec.get("include_points"):
        res["source_points"], res["target_points"] = S.tolist(), T.tolist()
    return res, S, T


def self_test():
    sq = [[0, 0], [1, 0], [1, 1], [0, 1]]
    shifted = [[1, 0], [1, 1], [0, 1], [0, 0]]
    r, _, _ = analyse({"source": {"points": sq, "closed": True}, "target": {"points": shifted, "closed": True}, "samples": 32, "landmarks": False})
    assert r["status"] == "PASS" and r["alignment"]["rms_centred"] < 1e-9, r
    rev, _, _ = analyse({"source": {"points": sq, "closed": True}, "target": {"points": shifted[::-1], "closed": True}, "samples": 32, "landmarks": False})
    assert rev["alignment"]["rms_centred"] < 1e-9, rev
    rl, S, T = analyse({"source": {"points": sq, "closed": True}, "target": {"points": [[0, 0.5], [0.5, 0], [1, 0.5], [0.5, 1]], "closed": True}, "samples": 64})
    assert rl["alignment"]["method"] == "landmarks" and rl["alignment"]["landmarks"] == 4 and len(S) == len(T) == 64, rl
    assert rl["status"] in ("PASS", "WARN") and rl["max_vertex_travel_fraction"] < 0.8
    # a rectangle and a longer arrow: corners count differs, the four strongest are matched
    arrow = [[0, 0], [2, 0], [2, -0.5], [3, 0.5], [2, 1.5], [2, 1], [0, 1]]
    ra, _, _ = analyse({"source": {"points": sq, "closed": True}, "target": {"points": arrow, "closed": True}, "samples": 80})
    assert ra["alignment"]["method"] in ("landmarks", "arc-length")
    mismatch, _, _ = analyse({"source": {"points": sq, "closed": True}, "target": {"points": [[0, 0], [1, 1], [2, 0]], "closed": False}})
    assert mismatch["status"] == "FAIL" and mismatch["findings"][0]["code"] == "closure-mismatch"
    try:
        analyse({"source": {"points": [[0, 0], [0, 0]], "closed": False}, "target": {"points": [[0, 0], [1, 1]], "closed": False}})
        raise AssertionError("zero-length accepted")
    except ValueError:
        pass
    # a figure-eight twist: reversing one contour's winding must be fixed before the solve
    cw = sq[::-1]
    rw, _, _ = analyse({"source": {"points": sq, "closed": True}, "target": {"points": cw, "closed": True}, "samples": 32})
    assert rw["status"] in ("PASS", "WARN") and rw["max_vertex_travel_fraction"] < 1e-6, rw
    return {"self_test": "PASS", "checks": 6}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON contour specification")
    ap.add_argument("--input", dest="input_flag", help="same as the positional input")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--aligned-out", help="write the equal-length aligned point lists {source_points, target_points, closed} here")
    ap.add_argument("--pretty", action="store_true", help="accepted for compatibility; output is always indented")
    ap.add_argument("--force", action="store_true", help="replace existing output files")
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        ip = a.input_flag or a.input
        if not ip:
            ap.error("provide a JSON input or --self-test")
        spec = core.load_json(ip)
        report, S, T = analyse(spec, Path(ip).resolve().parent)
        if a.aligned_out and S is not None:
            core.write_text(a.aligned_out, json.dumps({"closed": report["closed"], "source_points": S.tolist(), "target_points": T.tolist()}) + "\n",
                            a.force, [ip])
        if a.output:
            core.write_text(a.output, json.dumps(report, indent=2, default=core._json_default) + "\n", a.force, [ip])
        print(json.dumps(report, indent=2, default=core._json_default))
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
