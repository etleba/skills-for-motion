#!/usr/bin/env python3
"""Screen a camera move for the spatial cues that most often cause discomfort.

From camera poses (a `camera` build block, or `camera_samples`) and the viewing condition, it measures:
- angular speed split into pan, tilt and roll in the camera's own frame, and horizon tilt;
- optic flow: how fast the surrounding field moves across the viewer's eye, in degrees of visual angle
  per second, from a grid of world points at a stated environment depth (or supplied world points);
- expansion (looming) rate, the mean outward flow per unit radius, for pushes and zooms;
- the fraction of the field moving faster than a stated rate, its peak, and its area-time integral
  (fraction x seconds), kept apart from speed and from repetition;
- the same measures for a reduced alternative, with ratios, when `reduced` samples are given.

Limits are authored inputs (`limits`). Every measure is a screening proxy for review, not a comfort,
vestibular or medical threshold; a move can pass every limit and still need a human comfort review.
"""
from __future__ import annotations

import argparse
import math
import sys

import _camera_core as cc
import camera_path


def viewer_deg_per_px(spec, width):
    view = spec.get("viewing") or {}
    if "display_hfov_deg" in view:
        return cc.num(view["display_hfov_deg"], "viewing.display_hfov_deg", exclusive_min=0, maximum=360) / width
    if "display_width_m" in view and "distance_m" in view:
        w = cc.num(view["display_width_m"], "viewing.display_width_m", exclusive_min=0)
        d = cc.num(view["distance_m"], "viewing.distance_m", exclusive_min=0)
        return math.degrees(2 * math.atan(w / (2 * d))) / width
    raise ValueError("viewing needs display_hfov_deg, or display_width_m with distance_m")


def poses_for(spec, key):
    fps = cc.num(spec.get("fps", 24), "fps", exclusive_min=0)
    if key == "reduced":
        block = spec["reduced"]
    else:
        block = spec
    if "frames" in spec:
        f0, f1 = [int(cc.num(x, "frames")) for x in spec["frames"]]
        times = [f / fps for f in range(f0, f1 + 1)]
    elif "camera_samples" in block:
        times = [cc.num(s["time"], "camera_samples.time") for s in block["camera_samples"]]
    else:
        raise ValueError("give frames, or camera_samples whose times are the frames")
    return fps, times, camera_path.poses_at(block, times)


def flow_metrics(spec, times, poses, lens, deg_per_px):
    depth = cc.num(spec.get("environment_depth_m", 5.0), "environment_depth_m", exclusive_min=0)
    grid = int(cc.num(spec.get("grid", 9), "grid", minimum=3))
    fast = cc.num((spec.get("limits") or {}).get("fast_flow_deg_s", 20.0), "limits.fast_flow_deg_s", exclusive_min=0)
    world_points = [cc.vec(p, "world_points") for p in spec["world_points"]] if "world_points" in spec else None
    rows = []
    for (t0, p0), (t1, p1) in zip(zip(times, poses), zip(times[1:], poses[1:])):
        dt = t1 - t0
        R0, R1 = cc.q_to_matrix(p0["rotation"]), cc.q_to_matrix(p1["rotation"])
        if world_points is None:
            pts = []
            fx, fy, cx, cy = lens.focal_pixels()
            for i in range(grid):
                for j in range(grid):
                    u = (i + 0.5) / grid * lens.width; v = (j + 0.5) / grid * lens.height
                    ray = [(u - cx) / fx, -(v - cy) / fy, -1.0]
                    pc = cc.mul(cc.unit(ray), depth)
                    pts.append(cc.add(p0["position"], cc.mat_vec(R0, pc)))
        else:
            pts = world_points
        speeds, radial = [], []
        for w in pts:
            a = cc.project_point(w, p0["position"], R0, lens)
            b = cc.project_point(w, p1["position"], R1, lens)
            if a[0] is None or b[0] is None:
                continue
            if not (0 <= a[0] <= lens.width and 0 <= a[1] <= lens.height):
                continue
            du, dv = b[0] - a[0], b[1] - a[1]
            speeds.append(math.hypot(du, dv) / dt * deg_per_px)
            rx, ry = a[0] - lens.width / 2, a[1] - lens.height / 2
            r = math.hypot(rx, ry)
            if r > 0.05 * lens.width:
                radial.append(((du * rx + dv * ry) / r) / r / dt)
        if not speeds:
            rows.append({"t": (t0 + t1) / 2, "mean_flow_deg_s": 0.0, "peak_flow_deg_s": 0.0, "fast_fraction": 0.0, "expansion_per_s": 0.0})
            continue
        rows.append({"t": (t0 + t1) / 2, "dt": dt, "mean_flow_deg_s": sum(speeds) / len(speeds), "peak_flow_deg_s": max(speeds),
                     "fast_fraction": sum(1 for s in speeds if s > fast) / len(speeds),
                     "expansion_per_s": sum(radial) / len(radial) if radial else 0.0})
    return rows, fast


def horizon_tilt_deg(rotation, up):
    R = cc.q_to_matrix(rotation)
    right = [R[0][0], R[1][0], R[2][0]]
    cam_up = [R[0][1], R[1][1], R[2][1]]
    return math.degrees(math.atan2(cc.dot(right, up), cc.dot(cam_up, up)))


def screen(spec, which="main"):
    frame = spec["frame"]
    lens = cc.Lens({"projection": "perspective", **(spec.get("lens") or {"focal_mm": 35})}, frame)
    deg_per_px = viewer_deg_per_px(spec, lens.width)
    fps, times, poses = poses_for(spec, which)
    up = cc.unit(cc.vec(spec.get("up", [0, 1, 0]), "up"))
    samples = [{"time": t, "position": p["position"], "rotation": p["rotation"]} for t, p in zip(times, poses)]
    kin = camera_path.measure({"samples": samples})
    flow, fast = flow_metrics(spec, times, poses, lens, deg_per_px)
    tilts = [horizon_tilt_deg(p["rotation"], up) for p in poses]
    area_time = sum(r["fast_fraction"] * r.get("dt", 0.0) for r in flow)
    fast_seconds = sum(r.get("dt", 0.0) for r in flow if r["fast_fraction"] > 0)
    summary = {"duration_s": times[-1] - times[0],
               "peak_angular_speed_deg_s": kin["summary"]["peak_angular_speed_deg_s"],
               "peak_pan_deg_s": max((abs(r.get("pan_deg_s", 0)) for r in kin["velocity"]), default=0.0),
               "peak_tilt_deg_s": max((abs(r.get("tilt_deg_s", 0)) for r in kin["velocity"]), default=0.0),
               "peak_roll_deg_s": kin["summary"]["peak_roll_deg_s"],
               "peak_horizon_tilt_deg": max(abs(t) for t in tilts),
               "peak_mean_flow_deg_s": max((r["mean_flow_deg_s"] for r in flow), default=0.0),
               "peak_flow_deg_s": max((r["peak_flow_deg_s"] for r in flow), default=0.0),
               "peak_expansion_per_s": max((abs(r["expansion_per_s"]) for r in flow), default=0.0),
               "peak_fast_fraction": max((r["fast_fraction"] for r in flow), default=0.0),
               "fast_area_time_s": area_time, "seconds_with_fast_flow": fast_seconds,
               "fast_flow_threshold_deg_s": fast, "viewer_deg_per_px": deg_per_px}
    return summary, kin, flow, tilts


def check(spec):
    summary, kin, flow, tilts = screen(spec)
    limits = spec.get("limits") or {}
    findings = []
    for key, value in (("max_angular_speed_deg_s", summary["peak_angular_speed_deg_s"]),
                       ("max_roll_deg_s", summary["peak_roll_deg_s"]),
                       ("max_horizon_tilt_deg", summary["peak_horizon_tilt_deg"]),
                       ("max_mean_flow_deg_s", summary["peak_mean_flow_deg_s"]),
                       ("max_expansion_per_s", summary["peak_expansion_per_s"]),
                       ("max_fast_area_time_s", summary["fast_area_time_s"])):
        if limits.get(key) is not None and value > cc.num(limits[key], f"limits.{key}"):
            findings.append(cc.finding("WARN", key.replace("max_", "") + "-over-limit", f"{key} exceeded the authored limit",
                                       value=value, limit=limits[key]))
    if summary["peak_roll_deg_s"] > 0.25 * max(1e-9, summary["peak_angular_speed_deg_s"]) and summary["peak_roll_deg_s"] > 5:
        findings.append(cc.finding("WARN", "roll-present", "the move rolls the horizon; roll is the rotation viewers tolerate least, "
                                   "so keep it only where it carries meaning", peak_roll_deg_s=summary["peak_roll_deg_s"]))
    out = {"tool": "spatial_comfort_check", "summary": summary, "flow": flow, "horizon_tilt_deg": tilts,
           "angular": [{k: r[k] for k in ("t", "angular_speed_deg_s", "pan_deg_s", "tilt_deg_s", "roll_deg_s") if k in r}
                       for r in kin["velocity"]],
           "boundary": "screening proxies for review, not comfort or medical thresholds"}
    if "reduced" in spec:
        red, _, _, _ = screen({**spec, **{k: v for k, v in spec["reduced"].items() if k in ("lens",)}}, "reduced")
        ratios = {k: (red[k] / summary[k] if summary[k] else None) for k in
                  ("peak_angular_speed_deg_s", "peak_roll_deg_s", "peak_mean_flow_deg_s", "peak_expansion_per_s", "fast_area_time_s")}
        out["reduced"] = {"summary": red, "ratio_to_full": ratios}
        if red["seconds_with_fast_flow"] > summary["seconds_with_fast_flow"]:
            findings.append(cc.finding("WARN", "reduced-runs-longer", "the reduced version keeps fast flow on screen for longer; a "
                                       "slower but longer move is not a reduction. Cut, shorten or hold the camera instead",
                                       full_s=summary["seconds_with_fast_flow"], reduced_s=red["seconds_with_fast_flow"]))
    out["findings"] = findings
    out["status"] = cc.overall(findings)
    return out


def self_test():
    frame = {"width": 1920, "height": 1080}
    # a 2-second 90-degree pan, viewed on a screen that spans 40 degrees of the viewer's vision
    pan = {"frame": frame, "lens": {"focal_mm": 35}, "fps": 24,
           "camera_samples": [{"time": t / 24, "position": [0, 0, 0], "rotation": cc.q_from_axis_angle([0, 1, 0], math.radians(45 * t / 24))}
                              for t in range(49)],
           "viewing": {"display_hfov_deg": 40}, "environment_depth_m": 10, "limits": {"max_angular_speed_deg_s": 30}}
    r = check(pan)
    s = r["summary"]
    assert abs(s["peak_pan_deg_s"] - 45) < 1e-6 and s["peak_roll_deg_s"] < 1e-6
    lens = cc.Lens({"focal_mm": 35}, frame)
    expect = lens.focal_pixels()[0] * math.radians(45) * (40 / 1920)    # flow at the centre for a pan
    assert abs(s["peak_mean_flow_deg_s"] - expect) < 0.25 * expect, (s["peak_mean_flow_deg_s"], expect)
    assert any(f["code"] == "angular_speed_deg_s-over-limit" for f in r["findings"])
    # a push in gives positive expansion; pure pan gives none
    push = {**pan, "camera_samples": [{"time": t / 24, "position": [0, 0, -t * 0.1], "rotation": [1, 0, 0, 0]} for t in range(25)]}
    assert check(push)["summary"]["peak_expansion_per_s"] > 0.1 and abs(s["peak_expansion_per_s"]) < 0.05
    # rolling camera warns; a slower, longer version of the same pan is flagged as not a reduction
    roll = {**pan, "camera_samples": [{"time": t / 24, "position": [0, 0, 0], "rotation": cc.q_from_axis_angle([0, 0, 1], math.radians(20 * t / 24))} for t in range(25)]}
    assert any(f["code"] == "roll-present" for f in check(roll)["findings"])
    slow = {**pan, "reduced": {"camera_samples": [{"time": t / 24, "position": [0, 0, 0], "rotation": cc.q_from_axis_angle([0, 1, 0], math.radians(30 * t / 24))} for t in range(73)]}}
    rr = check(slow)
    assert rr["reduced"]["ratio_to_full"]["peak_angular_speed_deg_s"] < 0.7
    return {"tool": "spatial_comfort_check", "status": "PASS", "checks": 6}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="JSON: frame, lens, fps, camera or camera_samples, viewing, limits, optional reduced")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace an existing output file")
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.spec:
        ap.error("spec is required unless --self-test")
    return cc.run_cli(lambda a: check(cc.load_json(a.spec)), args, (args.spec,))


if __name__ == "__main__":
    sys.exit(main())
