#!/usr/bin/env python3
"""Check screen direction, eyelines and anchor continuity across shots from real camera poses.

  axis     for an action axis (two subjects, or one subject and its motion), find which side of the line
           each shot's camera stands on, which subject is screen-left, which way motion and looks travel
           on screen, and every cut pair that crosses the line without a neutral shot or a marked
           re-establishment.
  gaze     classify a look as direct address, near-lens (an accidental half-address) or in-world, from the
           angle between the gaze and the ray to the camera's centre of projection; report where an
           in-world look points on screen and whether its target is in frame; compare with the intent.
  anchors  persistent anchors across consecutive scenes: appearing, disappearing, world jumps beyond a
           threshold and, when scenes carry a camera, the jump in screen position and size at the cut.

Shots give `camera` with position plus look_at (and up) or rotation [w,x,y,z]; `lens` and `frame` apply
to every shot unless a shot carries its own.
"""
from __future__ import annotations

import argparse
import math
import sys

import _camera_core as cc


def shot_camera(shot, spec, label):
    cam = shot.get("camera") or {}
    lens = cc.Lens({"projection": "perspective", **(shot.get("lens") or spec.get("lens") or {"focal_mm": 35})},
                   shot.get("frame") or spec.get("frame") or {"width": 1920, "height": 1080})
    pos = cc.vec(cam.get("position"), f"{label}.camera.position")
    return pos, cc.pose_rotation(cam, f"{label}.camera"), lens


def screen(p, pos, R, lens):
    u, v, d = cc.project_point(p, pos, R, lens)
    return None if u is None else [u, v, d]


def axis(spec):
    up = cc.unit(cc.vec(spec.get("up", [0, 1, 0]), "up"))
    a = cc.vec(spec["axis"]["from"], "axis.from")
    if "to" in spec["axis"]:
        b = cc.vec(spec["axis"]["to"], "axis.to")
    else:
        b = cc.add(a, cc.vec(spec["axis"]["direction"], "axis.direction"))
    names = spec["axis"].get("names", ["A", "B"])
    motion = spec.get("motion")          # {"subject": [x,y,z], "velocity": [x,y,z]}
    looks = spec.get("looks", [])        # [{"id", "eye": [..], "target": [..]}]
    neutral_deg = cc.num(spec.get("neutral_band_deg", 10.0), "neutral_band_deg", minimum=0)
    direction = cc.sub(b, a)
    rows, findings = [], []
    for i, shot in enumerate(spec["shots"]):
        label = f"shots[{i}]"
        pos, R, lens = shot_camera(shot, spec, label)
        side_val = cc.dot(up, cc.cross(direction, cc.sub(pos, a)))
        # angle of the camera off the line, seen from the line's midpoint in the ground plane
        mid = cc.mul(cc.add(a, b), 0.5)
        to_cam = cc.sub(pos, mid)
        to_cam = cc.sub(to_cam, cc.mul(up, cc.dot(to_cam, up)))
        flat_dir = cc.sub(direction, cc.mul(up, cc.dot(direction, up)))
        off = 90.0                      # a camera square-on to the line is 90 degrees off it
        if cc.norm(to_cam) > 1e-9 and cc.norm(flat_dir) > 1e-9:
            c = abs(cc.dot(cc.unit(to_cam), cc.unit(flat_dir)))
            off = math.degrees(math.acos(min(1.0, c)))
        side = "neutral" if off < neutral_deg else ("left" if side_val > 0 else "right")
        sa, sb = screen(a, pos, R, lens), screen(b, pos, R, lens)
        row = {"shot": shot.get("id", i), "camera_side": side, "angle_off_line_deg": off}
        if sa and sb:
            row["screen_left"] = names[0] if sa[0] < sb[0] else names[1]
        if motion:
            p = cc.vec(motion["subject"], "motion.subject"); v = cc.vec(motion["velocity"], "motion.velocity")
            s0, s1 = screen(p, pos, R, lens), screen(cc.add(p, cc.mul(v, 0.04)), pos, R, lens)
            if s0 and s1:
                dx = s1[0] - s0[0]
                row["motion_screen_direction"] = "towards camera or away" if abs(dx) < 0.05 else ("left-to-right" if dx > 0 else "right-to-left")
        if looks:
            row["looks"] = {}
            for lk in looks:
                e = cc.vec(lk["eye"], "looks.eye"); t = cc.vec(lk["target"], "looks.target")
                s0 = screen(e, pos, R, lens)
                s1 = screen(cc.add(e, cc.mul(cc.unit(cc.sub(t, e)), 0.05)), pos, R, lens)
                if s0 and s1:
                    row["looks"][lk.get("id", "look")] = "screen-right" if s1[0] > s0[0] else "screen-left"
        row["reestablish"] = bool(shot.get("reestablish", False))
        rows.append(row)
    last_side = None
    for prev, cur in zip(rows, rows[1:]):
        if cur["camera_side"] != "neutral":
            ref = prev["camera_side"] if prev["camera_side"] != "neutral" else last_side
            if prev["camera_side"] == "neutral":
                pass
            elif ref and cur["camera_side"] != ref and not cur["reestablish"]:
                findings.append(cc.finding("WARN", "axis-crossed", "this cut crosses the action axis: screen positions and "
                                           "directions reverse. Re-establish the geography (a neutral shot, a visible camera move "
                                           "across the line, or a new wide) or mark the cut as deliberate",
                                           from_shot=prev["shot"], to_shot=cur["shot"]))
        if prev["camera_side"] != "neutral":
            last_side = prev["camera_side"]
        if "motion_screen_direction" in prev and "motion_screen_direction" in cur and \
                {prev["motion_screen_direction"], cur["motion_screen_direction"]} == {"left-to-right", "right-to-left"} and not cur["reestablish"]:
            findings.append(cc.finding("WARN", "screen-direction-reversed", "the subject's screen direction reverses across "
                                       "the cut, which reads as a change of direction", from_shot=prev["shot"], to_shot=cur["shot"]))
    return {"tool": "screen_continuity", "operation": "axis", "status": cc.overall(findings), "shots": rows, "findings": findings}


def gaze(spec):
    direct = cc.num(spec.get("direct_tolerance_deg", 2.0), "direct_tolerance_deg", minimum=0)
    near_band = cc.num(spec.get("near_lens_band_deg", 10.0), "near_lens_band_deg", minimum=0)
    rows, findings = [], []
    for i, shot in enumerate(spec["shots"]):
        label = f"shots[{i}]"
        pos, R, lens = shot_camera(shot, spec, label)
        eye = cc.vec(shot["eye"], f"{label}.eye")
        if "target" in shot:
            target = cc.vec(shot["target"], f"{label}.target")
            g = cc.unit(cc.sub(target, eye), f"{label} gaze")
        else:
            target = None
            g = cc.unit(cc.vec(shot["gaze"], f"{label}.gaze"), f"{label}.gaze")
        to_lens = cc.unit(cc.sub(pos, eye), "eye to camera")
        angle = math.degrees(math.acos(max(-1.0, min(1.0, cc.dot(g, to_lens)))))
        kind = "direct address" if angle <= direct else "near-lens" if angle <= near_band else "in-world"
        row = {"shot": shot.get("id", i), "angle_to_lens_deg": angle, "reads_as": kind}
        se = screen(eye, pos, R, lens)
        s1 = screen(cc.add(eye, cc.mul(g, 0.05)), pos, R, lens)
        if se and s1 and kind == "in-world":
            row["look_points"] = "screen-right" if s1[0] > se[0] else "screen-left"
        if target is not None:
            st = screen(target, pos, R, lens)
            row["target_in_frame"] = bool(st and 0 <= st[0] <= lens.width and 0 <= st[1] <= lens.height)
        intent = shot.get("intent")
        if intent == "address" and kind != "direct address":
            findings.append(cc.finding("WARN", "address-missed", "the look is meant to address the viewer but misses the lens; "
                                       "put the eyeline on the camera's centre of projection", shot=row["shot"], angle_deg=angle))
        if intent == "in-world" and kind != "in-world":
            findings.append(cc.finding("WARN", "accidental-address", "an in-world look passes so close to the lens that it reads "
                                       "as half-addressing the viewer; move the eyeline target further off the lens",
                                       shot=row["shot"], angle_deg=angle, band_deg=near_band))
        rows.append(row)
    sides = [r.get("look_points") for r in rows]
    for prev, cur, sp, sc in zip(rows, rows[1:], spec["shots"], spec["shots"][1:]):
        if sp.get("pair_with") == sc.get("id") and prev.get("look_points") and prev.get("look_points") == cur.get("look_points"):
            findings.append(cc.finding("WARN", "eyelines-do-not-meet", "two people meant to look at each other both look the same "
                                       "way on screen", shots=[prev["shot"], cur["shot"]]))
    return {"tool": "screen_continuity", "operation": "gaze", "status": cc.overall(findings), "shots": rows, "findings": findings}


def anchors(spec):
    scenes = spec.get("scenes")
    if scenes is None:
        if spec.get("states"):
            return {"tool": "screen_continuity", "operation": "anchors", "status": "WARN", "findings": [cc.finding(
                "WARN", "no-spatial-data", "a list of states without positions cannot show spatial continuity; give scenes with "
                "anchor positions (and cameras for screen positions)")]}
        raise ValueError("scenes are required")
    if len(scenes) < 2:
        raise ValueError("scenes needs at least two scenes")
    limit = cc.num(spec["max_anchor_jump"], "max_anchor_jump", minimum=0) if "max_anchor_jump" in spec else math.inf
    screen_limit = cc.num(spec.get("max_screen_jump_fraction", 0.1), "max_screen_jump_fraction", minimum=0)
    rows, findings = [], []
    for a, b in zip(scenes, scenes[1:]):
        aa, bb = a.get("anchors", {}), b.get("anchors", {})
        cams = None
        if "camera" in a and "camera" in b:
            cams = (shot_camera(a, spec, f"scene {a.get('id')}"), shot_camera(b, spec, f"scene {b.get('id')}"))
        for aid in sorted(set(aa) | set(bb)):
            if aid not in aa:
                findings.append(cc.finding("WARN", "anchor-appears", "anchor appears without a predecessor", anchor=aid, to_scene=b.get("id")))
                continue
            if aid not in bb:
                findings.append(cc.finding("WARN", "anchor-disappears", "anchor disappears across the transition", anchor=aid, from_scene=a.get("id")))
                continue
            pa, pb = cc.vec(aa[aid]["position"], f"{aid}.position"), cc.vec(bb[aid]["position"], f"{aid}.position")
            jump = cc.norm(cc.sub(pa, pb))
            row = {"anchor": aid, "from_scene": a.get("id"), "to_scene": b.get("id"), "world_jump": jump}
            if jump > limit:
                findings.append(cc.finding("WARN", "anchor-jump", "a persistent anchor moves beyond the continuity threshold",
                                           anchor=aid, jump=jump, threshold=limit))
            if cams:
                (p0, r0, l0), (p1, r1, l1) = cams
                s0, s1 = screen(pa, p0, r0, l0), screen(pb, p1, r1, l1)
                if s0 and s1:
                    frac = math.hypot((s1[0] / l1.width) - (s0[0] / l0.width), (s1[1] / l1.height) - (s0[1] / l0.height))
                    row.update({"screen_from": s0[:2], "screen_to": s1[:2], "screen_jump_fraction": frac})
                    size = aa[aid].get("size")
                    if size:
                        row["screen_scale_ratio"] = (l1.pixels_per_world_unit(s1[2]) / l1.width) / (l0.pixels_per_world_unit(s0[2]) / l0.width)
                    if frac > screen_limit and bool(spec.get("match_cut", False)):
                        findings.append(cc.finding("WARN", "match-cut-jump", "a match cut needs the anchor to hold its screen "
                                                   "place; it jumps across the cut", anchor=aid, jump_fraction=frac))
            rows.append(row)
    return {"tool": "screen_continuity", "operation": "anchors", "status": cc.overall(findings), "transitions": rows, "findings": findings}


def self_test():
    # two people facing along +X; cameras on the +Z side, then one crosses to -Z
    base = {"lens": {"focal_mm": 35}, "frame": {"width": 960, "height": 540},
            "axis": {"from": [-1, 1.6, 0], "to": [1, 1.6, 0], "names": ["Ana", "Ben"]},
            "looks": [{"id": "ana", "eye": [-1, 1.6, 0], "target": [1, 1.6, 0]}]}
    shots = [{"id": "wide", "camera": {"position": [0, 1.6, 6], "look_at": [0, 1.6, 0]}},
             {"id": "ana-single", "camera": {"position": [0.8, 1.6, 2.5], "look_at": [-1, 1.6, 0]}},
             {"id": "reverse", "camera": {"position": [0, 1.6, -6], "look_at": [0, 1.6, 0]}}]
    r = axis({**base, "shots": shots})
    assert r["shots"][0]["screen_left"] == "Ana" and r["shots"][2]["screen_left"] == "Ben"
    assert r["shots"][0]["looks"]["ana"] == "screen-right" and r["shots"][2]["looks"]["ana"] == "screen-left"
    assert [f["code"] for f in r["findings"]] == ["axis-crossed"]
    shots[2]["reestablish"] = True
    assert axis({**base, "shots": shots})["status"] == "PASS"
    g = gaze({"lens": {"focal_mm": 50}, "frame": {"width": 960, "height": 540}, "shots": [
        {"id": "to-lens", "camera": {"position": [0, 1.6, 3], "look_at": [0, 1.6, 0]}, "eye": [0, 1.6, 0], "target": [0, 1.6, 3], "intent": "address"},
        {"id": "almost", "camera": {"position": [0, 1.6, 3], "look_at": [0, 1.6, 0]}, "eye": [0, 1.6, 0], "target": [0.3, 1.6, 3], "intent": "in-world"},
        {"id": "off", "camera": {"position": [0, 1.6, 3], "look_at": [0, 1.6, 0]}, "eye": [0, 1.6, 0], "target": [-2, 1.6, 1]}]})
    kinds = [s["reads_as"] for s in g["shots"]]
    assert kinds == ["direct address", "near-lens", "in-world"] and g["shots"][2]["look_points"] == "screen-left"
    assert [f["code"] for f in g["findings"]] == ["accidental-address"]
    an = anchors({"lens": {"focal_mm": 35}, "frame": {"width": 960, "height": 540}, "match_cut": True,
                  "scenes": [{"id": "a", "camera": {"position": [0, 0, 5], "look_at": [0, 0, 0]}, "anchors": {"door": {"position": [0, 0, 0]}}},
                             {"id": "b", "camera": {"position": [0, 0, 5], "look_at": [0, 0, 0]}, "anchors": {"door": {"position": [1.5, 0, 0]}, "lamp": {"position": [0, 1, 0]}}}]})
    assert {f["code"] for f in an["findings"]} == {"anchor-appears", "match-cut-jump"}
    return {"tool": "screen_continuity", "status": "PASS", "checks": 7}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    for name, fn, help_text in (("axis", axis, "action axis, camera side, screen order and direction across cuts"),
                                ("gaze", gaze, "direct address, near-lens and in-world looks"),
                                ("anchors", anchors, "anchor continuity across scenes in world and screen space")):
        p = sp.add_parser(name, help=help_text)
        p.add_argument("spec", help="JSON specification")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace an existing output file")
        p.set_defaults(fn=fn)
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.cmd:
        ap.error("choose a subcommand or --self-test")
    return cc.run_cli(lambda a: a.fn(cc.load_json(a.spec)), args, (args.spec,))


if __name__ == "__main__":
    sys.exit(main())
