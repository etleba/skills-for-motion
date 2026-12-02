#!/usr/bin/env python3
"""Search camera keyframe positions for a move from start to end around a target.

Interior keyframes are perturbed by a seeded, annealed random search. Each candidate is scored on the
centripetal Catmull-Rom path through its keyframes, sampled densely, not only at the keys:
  preferences (weighted): smoothness of the keyframe polyline, deviation from the desired distance to
                          the target;
  constraints (hard):     no sample inside an obstacle sphere, a clear line of sight from every sample to
                          the target, and every `keep_in_frame` point inside the frame (with margin) when
                          the camera looks at the target through the given lens.
A hard constraint is never traded against a preference: feasible candidates always beat infeasible ones,
and infeasible candidates are ranked by how badly they violate. The result includes a `camera` block that
`camera_path.py build` and `layer_camera_render.py` accept directly.

Input follows assets/shot-path-search.schema.json.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

import _camera_core as cc
import camera_path
from _schema_check import require_valid


def lerp(a, b, t): return [a[i] + (b[i] - a[i]) * t for i in range(3)]


def smoothness(points):
    if len(points) < 3:
        return 0.0
    return sum(math.dist([points[i][j] - points[i - 1][j] for j in range(3)], [points[i + 1][j] - points[i][j] for j in range(3)])
               for i in range(1, len(points) - 1))


def obstacle_penalty(points, obs):
    pen = 0.0
    for p in points:
        for o in obs:
            d = math.dist(p, o["center"]); r = float(o["radius"])
            if d < r:
                pen += (r - d) ** 2 * 100
    return pen


def target_penalty(points, target, desired):
    return sum((math.dist(p, target) - desired) ** 2 for p in points) / max(1, len(points))


def segment_sphere_depth(a, b, centre, radius):
    """How deeply the segment a-b passes inside a sphere (0 when it stays outside)."""
    ab = cc.sub(b, a)
    l2 = cc.dot(ab, ab)
    u = 0.0 if l2 == 0 else max(0.0, min(1.0, cc.dot(cc.sub(centre, a), ab) / l2))
    closest = cc.add(a, cc.mul(ab, u))
    return max(0.0, radius - cc.norm(cc.sub(centre, closest)))


def sample_path(keys, samples):
    seg, n = camera_path.catmull_rom(keys, False, 0.5)
    out = []
    for k in range(samples):
        x = k / (samples - 1) * n
        i = min(int(x), n - 1)
        out.append(seg(i, x - i))
    return out


def evaluate(keys, d, lens):
    target = list(map(float, d["target"]))
    desired = float(d.get("desired_distance", 3))
    obs = d.get("obstacles", [])
    samples = sample_path(keys, int(d.get("path_samples", 48)))
    weights = d.get("weights", {})
    w_smooth, w_dist = float(weights.get("smoothness", 1.0)), float(weights.get("distance", 5.0))
    pref = w_smooth * smoothness(keys) + w_dist * target_penalty(keys, target, desired)
    violation = obstacle_penalty(samples, obs) / 100.0
    occluded = 0
    if d.get("line_of_sight", True):
        for p in samples:
            depth = max((segment_sphere_depth(p, target, o["center"], float(o["radius"])) for o in obs), default=0.0)
            if depth > 0:
                occluded += 1
                violation += depth
    out_of_frame = 0
    if lens and d.get("keep_in_frame"):
        margin = float(d.get("frame_margin_px", 0))
        for p in samples:
            try:
                R, _ = cc.look_at_matrix(p, target, [0, 1, 0])
            except ValueError:
                continue
            for q in d["keep_in_frame"]:
                u, v, depth = cc.project_point(list(map(float, q)), p, R, lens)
                if u is None:
                    out_of_frame += 1; violation += 1.0; continue
                over = max(margin - u, u - (lens.width - margin), margin - v, v - (lens.height - margin), 0.0)
                if over > 0:
                    out_of_frame += 1
                    violation += over / lens.width
    return {"preference": pref, "violation": violation, "feasible": violation <= 1e-12,
            "components": {"smoothness": smoothness(keys), "target_distance_penalty": target_penalty(keys, target, desired),
                           "obstacle_penalty": obstacle_penalty(samples, obs), "occluded_samples": occluded,
                           "out_of_frame_samples": out_of_frame}}


def better(a, b):
    """Feasible beats infeasible; then lower violation; then lower preference."""
    if a["feasible"] != b["feasible"]:
        return a["feasible"]
    if not a["feasible"] and abs(a["violation"] - b["violation"]) > 1e-12:
        return a["violation"] < b["violation"]
    return a["preference"] < b["preference"]


def solve(d):
    start = list(map(float, d["start"])); end = list(map(float, d["end"])); n = int(d.get("keyframes", 8))
    target = list(map(float, d["target"]))
    it = int(d.get("iterations", 1500)); seed = int(d.get("seed", 7))
    lens = None
    if "lens" in d and "frame" in d:
        lens = cc.Lens({"projection": "perspective", **d["lens"]}, d["frame"])
    rng = random.Random(seed)
    best = [lerp(start, end, i / (n - 1)) for i in range(n)]
    bs = evaluate(best, d, lens)
    initial = bs
    amp = float(d.get("search_radius", 1))
    for k in range(it):
        cand = [p[:] for p in best]
        i = rng.randrange(1, n - 1)
        scale = amp * (1 - k / max(1, it))
        cand[i] = [cand[i][j] + rng.gauss(0, scale) for j in range(3)]
        s = evaluate(cand, d, lens)
        if better(s, bs):
            best, bs = cand, s
    findings = []
    if not bs["feasible"]:
        findings.append(cc.finding("FAIL", "infeasible", "no candidate met the hard constraints; widen the search radius, add "
                                   "keyframes, move start/end or relax a constraint deliberately", violation=bs["violation"],
                                   components=bs["components"]))
    camera = {"fps": 24, "duration": float(d.get("duration", 4.0)),
              "path": {"type": "catmull-rom", "points": [[round(x, 6) for x in p] for p in best]},
              "orientation": {"mode": "look-at", "target": target}}
    if "lens" in d:
        camera["lens"] = {"focal_keys": [{"time": 0, "value": d["lens"].get("focal_mm", 35)}]}
    return {"tool": "shot_path_solver", "status": cc.overall(findings), "feasible": bs["feasible"],
            "score": bs["preference"] + 1e6 * bs["violation"], "preference": bs["preference"], "violation": bs["violation"],
            "keyframes": [{"index": i, "position": [round(x, 6) for x in p]} for i, p in enumerate(best)],
            "components": bs["components"], "initial_components": initial["components"], "camera": camera,
            "findings": findings,
            "boundary": "the search optimises the stated terms only; frame the result through the lens and judge the shot"}


def checked_input(spec):
    try:
        require_valid(spec, "shot-path-search.schema.json")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr); raise SystemExit(2)
    return spec


def self_test():
    # original fixture: the straight line already holds distance poorly; the search must not make it worse
    r = solve({"start": [-3, 0, 0], "end": [3, 0, 0], "target": [0, 0, 0], "desired_distance": 3, "keyframes": 6, "iterations": 200})
    assert len(r["keyframes"]) == 6 and r["feasible"]
    # an obstacle sits on the straight line between start and end, and blocks the view of the target
    spec = {"start": [-4, 1, 4], "end": [4, 1, 4], "target": [0, 1, 0], "desired_distance": 4.5, "keyframes": 5,
            "iterations": 2500, "search_radius": 2.0, "seed": 3,
            "obstacles": [{"center": [0, 1, 4], "radius": 1.0}, {"center": [0, 1, 2], "radius": 0.5}],
            "lens": {"focal_mm": 35}, "frame": {"width": 960, "height": 540},
            "keep_in_frame": [[0.8, 1, 0]], "frame_margin_px": 20}
    straight = evaluate([lerp(spec["start"], spec["end"], i / 4) for i in range(5)], spec, cc.Lens({"focal_mm": 35}, spec["frame"]))
    assert not straight["feasible"]
    r2 = solve(spec)
    assert r2["feasible"] and r2["components"]["occluded_samples"] == 0 and r2["components"]["obstacle_penalty"] == 0
    built = camera_path.build(r2["camera"])
    assert built["samples"][0]["position"] == r2["keyframes"][0]["position"]
    return {"tool": "shot_path_solver", "status": "PASS", "checks": 5}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON search specification (assets/shot-path-search.schema.json)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace an existing output file")
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    a = ap.parse_args()
    if a.self_test:
        cc.emit(self_test())
        return 0
    if not a.input:
        ap.error("input is required unless --self-test")
    spec = checked_input(cc.load_json(a.input))
    return cc.run_cli(lambda _: solve(spec), a, (a.input,))


if __name__ == "__main__":
    sys.exit(main())
