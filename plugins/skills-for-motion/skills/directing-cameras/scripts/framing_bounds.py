#!/usr/bin/env python3
"""Framing computed from real projections, plus crop variants for other aspect ratios.

  boxes    screen rectangles against the frame and a safe rectangle (2D containment only).
  project  project 3D subjects (point sets, boxes or spheres, optionally moving) through the camera
           every frame: screen convex hull and bounds, how much of each subject is cut off by the frame,
           safe-region and reserved-region (lead room, headroom, text space) violations, projected size
           against a minimum, the smallest gap between subjects (tangencies and merges), how much of
           the frame an occluder covers, headroom and lead room in the direction of screen motion.
           Input follows assets/camera-blocking.schema.json.
  crops    crop windows of other aspect ratios inside a master frame that keep the required subjects,
           with a margin; flags crops that cannot hold them (recompose instead), subjects cut through,
           cuts that fall at joints, and the crop's movement when it follows subjects over frames.

Screen coordinates are pixels, origin top-left, v downwards.
"""
from __future__ import annotations

import argparse
import math
import sys

import _camera_core as cc
import camera_path
from _schema_check import require_valid


# ---------------------------------------------------------------- 2D geometry

def hull(points):
    """Andrew's monotone chain convex hull, counter-clockwise in a y-down frame's maths sense."""
    pts = sorted(set((round(p[0], 9), round(p[1], 9)) for p in points))
    if len(pts) <= 2:
        return [list(p) for p in pts]
    def turn(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return [list(p) for p in lower[:-1] + upper[:-1]]


def area(poly):
    if len(poly) < 3:
        return 0.0
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                   for i in range(len(poly)))) / 2


def clip_rect(poly, rect):
    """Sutherland-Hodgman clip of a convex polygon to [l, t, r, b]."""
    l, t, r, b = rect
    def clip(points, inside, cut):
        out = []
        for i, cur in enumerate(points):
            prev = points[i - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(cut(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cut(prev, cur))
        return out
    def at_x(x):
        return lambda p, q: [x, p[1] + (q[1] - p[1]) * (x - p[0]) / (q[0] - p[0])]
    def at_y(y):
        return lambda p, q: [p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]), y]
    out = poly
    for inside, cut in ((lambda p: p[0] >= l, at_x(l)), (lambda p: p[0] <= r, at_x(r)),
                        (lambda p: p[1] >= t, at_y(t)), (lambda p: p[1] <= b, at_y(b))):
        if not out:
            break
        out = clip(out, inside, cut)
    return out


def seg_point(p, a, b):
    ab = [b[0] - a[0], b[1] - a[1]]
    l2 = ab[0] ** 2 + ab[1] ** 2
    u = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / l2))
    return math.hypot(p[0] - a[0] - u * ab[0], p[1] - a[1] - u * ab[1])


def overlaps(p, q):
    """Separating-axis test for two convex polygons."""
    for poly in (p, q):
        for i in range(len(poly)):
            a, b = poly[i], poly[(i + 1) % len(poly)]
            nx, ny = a[1] - b[1], b[0] - a[0]
            pa = [nx * x + ny * y for x, y in p]
            qa = [nx * x + ny * y for x, y in q]
            if max(pa) < min(qa) or max(qa) < min(pa):
                return False
    return True


def gap(p, q):
    if len(p) >= 3 and len(q) >= 3 and overlaps(p, q):
        return 0.0
    best = math.inf
    for poly, other in ((p, q), (q, p)):
        for pt in poly:
            for i in range(len(other)):
                best = min(best, seg_point(pt, other[i], other[(i + 1) % len(other)]) if len(other) > 1 else math.dist(pt, other[0]))
    return best


# ---------------------------------------------------------------- boxes (2D)

def boxes(spec):
    frame = spec.get("frame") or {}
    fw = cc.num(frame.get("width"), "frame.width", exclusive_min=0); fh = cc.num(frame.get("height"), "frame.height", exclusive_min=0)
    safe = spec.get("safe") or {"left": 0, "top": 0, "right": fw, "bottom": fh}
    sl, st, sr, sb = (cc.num(safe.get(k, d), f"safe.{k}") for k, d in (("left", 0), ("top", 0), ("right", fw), ("bottom", fh)))
    rows, findings = [], []
    for i, b in enumerate(spec.get("boxes", [])):
        x, y = cc.num(b.get("x"), f"boxes[{i}].x"), cc.num(b.get("y"), f"boxes[{i}].y")
        w, h = cc.num(b.get("width"), f"boxes[{i}].width", minimum=0), cc.num(b.get("height"), f"boxes[{i}].height", minimum=0)
        in_frame = x >= 0 and y >= 0 and x + w <= fw and y + h <= fh
        in_safe = x >= sl and y >= st and x + w <= sr and y + h <= sb
        bid = str(b.get("id", i))
        rows.append({"id": bid, "inside_frame": in_frame, "inside_safe": in_safe, "bounds": [x, y, x + w, y + h]})
        if not in_frame:
            findings.append(cc.finding("FAIL", "outside-frame", f"{bid} extends beyond the frame"))
        elif not in_safe:
            findings.append(cc.finding("WARN", "outside-safe", f"{bid} extends beyond the safe region"))
    return {"tool": "framing_bounds", "operation": "boxes", "status": cc.overall(findings), "frame": [fw, fh],
            "safe": [sl, st, sr, sb], "boxes": rows, "findings": findings}


# ---------------------------------------------------------------- project (3D)

def subject_points(s, label):
    if "points" in s:
        return [cc.vec(p, f"{label}.points") for p in s["points"]]
    if "box" in s:
        c = cc.vec(s["box"]["centre"], f"{label}.box.centre"); w, h, d = cc.vec(s["box"]["size"], f"{label}.box.size")
        return [[c[0] + sx * w / 2, c[1] + sy * h / 2, c[2] + sz * d / 2] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    if "sphere" in s:
        c = cc.vec(s["sphere"]["centre"], f"{label}.sphere.centre"); r = cc.num(s["sphere"]["radius"], f"{label}.sphere.radius", exclusive_min=0)
        pts = []
        for i in range(12):
            for j in range(1, 6):
                th, ph = 2 * math.pi * i / 12, math.pi * j / 6
                pts.append([c[0] + r * math.sin(ph) * math.cos(th), c[1] + r * math.cos(ph), c[2] + r * math.sin(ph) * math.sin(th)])
        return pts + [[c[0], c[1] + r, c[2]], [c[0], c[1] - r, c[2]]]
    raise ValueError(f"{label} needs points, box or sphere")


def rect_of(value, label):
    l, t, r, b = cc.vec(value, label, 4)
    if r <= l or b <= t:
        raise ValueError(f"{label} must be [left, top, right, bottom] with right > left and bottom > top")
    return [l, t, r, b]


def project(spec):
    frame = spec["frame"]
    lens_spec = dict(spec.get("lens") or {"focal_mm": 35})
    fps = cc.num(spec.get("fps", 24), "fps", exclusive_min=0)
    f0, f1 = [int(cc.num(x, "frames")) for x in spec.get("frames", [0, 0])]
    times = [f / fps for f in range(f0, f1 + 1)]
    poses = camera_path.poses_at(spec, times)
    base_lens = cc.Lens(lens_spec if lens_spec.get("projection") == "orthographic" else {"projection": "perspective", **lens_spec}, frame)
    W, H = base_lens.width, base_lens.height
    frame_rect = [0, 0, W, H]
    regions = spec.get("regions") or {}
    safe = rect_of(regions["safe"], "regions.safe") if "safe" in regions else None
    reserved = [(str(r.get("id", i)), rect_of(r["rect"], f"regions.reserved[{i}].rect"), r.get("applies_to"))
                for i, r in enumerate(regions.get("reserved", []))]
    checks = spec.get("checks") or {}
    tangency_px = cc.num(checks.get("tangency_px", 6.0), "checks.tangency_px", minimum=0)
    lead_speed = cc.num(checks.get("lead_min_speed_px_s", 60.0), "checks.lead_min_speed_px_s", minimum=0)
    subjects = []
    for i, s in enumerate(spec.get("subjects", [])):
        label = f"subjects[{i}]"
        keys = camera_path.parse_keys(s["position_keys"], f"{label}.position_keys", 3) if "position_keys" in s else None
        subjects.append({"id": str(s.get("id", i)), "role": s.get("role", "subject"), "points": subject_points(s, label),
                         "keys": keys, "keep_in": s.get("keep_in", "frame"), "min_height_px": s.get("min_height_px"),
                         "continuation": bool(s.get("continuation", False)), "separate": s.get("separate", True)})
    if not subjects:
        raise ValueError("subjects are required")
    rows, issues = [], {}
    def note(code, sid, frame_no, **extra):
        issues.setdefault((code, sid), {"frames": [], **extra})["frames"].append(frame_no)
    prev_centroid = {}
    for (f, t), pose in zip(zip(range(f0, f1 + 1), times), poses):
        lens = base_lens
        if pose.get("focal_mm") is not None and base_lens.projection == "perspective":
            lens = cc.Lens({**lens_spec, "projection": "perspective", "focal_mm": pose["focal_mm"]}, frame)
        R = cc.q_to_matrix(pose["rotation"])
        row = {"frame": f, "time": t, "subjects": {}}
        hulls = {}
        for s in subjects:
            offset = cc.sub(camera_path.eval_keys(s["keys"], t), s["keys"][0][1]) if s["keys"] else [0, 0, 0]
            cam = [cc.world_to_camera(cc.add(p, offset), pose["position"], R) for p in s["points"]]
            ahead = [p for p in cam if -p[2] > lens.near]
            back = [p for p in cam if -p[2] <= lens.near]
            # the hull clipped by the near plane is the hull of the points in front plus the near-plane
            # crossings of every segment from a front point to a behind point
            crossings = []
            for a_pt in ahead:
                for b_pt in back:
                    da, db = -a_pt[2], -b_pt[2]
                    u_cut = (da - lens.near * 1.0001) / (da - db)
                    crossings.append(cc.add(a_pt, cc.mul(cc.sub(b_pt, a_pt), u_cut)))
            front = [lens.project_camera(p)[:2] for p in ahead + crossings]
            front = [(u, v) for u, v in front if u is not None]
            behind = len(back)
            if not front:
                row["subjects"][s["id"]] = {"visible": False, "behind_camera_points": behind}
                if s["role"] != "occluder":
                    note("not-visible", s["id"], f)
                continue
            hp = hull(front)
            full = area(hp)
            inside = area(clip_rect(hp, frame_rect)) if len(hp) >= 3 else (1.0 if all(0 <= u <= W and 0 <= v <= H for u, v in hp) else 0.0)
            in_frac = inside / full if full > 1e-9 else (1.0 if inside else 0.0)
            xs, ys = [p[0] for p in hp], [p[1] for p in hp]
            bbox = [min(xs), min(ys), max(xs), max(ys)]
            cen = [sum(xs) / len(xs), sum(ys) / len(ys)]
            entry = {"visible": True, "hull": [[round(x, 2), round(y, 2)] for x, y in hp], "bounds": bbox,
                     "height_px": bbox[3] - bbox[1], "width_px": bbox[2] - bbox[0], "inside_frame_fraction": in_frac,
                     "headroom_px": bbox[1], "centroid": cen}
            if behind:
                entry["behind_camera_points"] = behind
                note("crosses-camera", s["id"], f)
            if s["role"] == "occluder":
                entry["frame_coverage"] = (area(clip_rect(hp, frame_rect)) / (W * H)) if len(hp) >= 3 else 0.0
            elif in_frac < 0.999 and not s["continuation"]:
                note("cut-by-frame", s["id"], f)
            if s["keep_in"] == "safe" and safe and not (bbox[0] >= safe[0] and bbox[1] >= safe[1] and bbox[2] <= safe[2] and bbox[3] <= safe[3]):
                note("outside-safe", s["id"], f)
            if s["min_height_px"] is not None and entry["height_px"] < s["min_height_px"]:
                note("too-small", s["id"], f, minimum=s["min_height_px"])
            for rid, rect, applies in reserved:
                if applies and s["id"] not in applies:
                    continue
                if s["role"] != "occluder" and len(hp) >= 3 and area(clip_rect(hp, rect)) > 0.5:
                    note("enters-reserved", s["id"], f, region=rid)
            if s["id"] in prev_centroid:
                vx = (cen[0] - prev_centroid[s["id"]][0]) * fps
                vy = (cen[1] - prev_centroid[s["id"]][1]) * fps
                speed = math.hypot(vx, vy)
                entry["screen_speed_px_s"] = speed
                if speed >= lead_speed and abs(vx) >= abs(vy):
                    ahead = (W - bbox[2]) if vx > 0 else bbox[0]
                    behind_room = bbox[0] if vx > 0 else (W - bbox[2])
                    entry["lead_room_px"], entry["trailing_room_px"] = ahead, behind_room
                    if ahead < behind_room and s["role"] == "subject":
                        note("short-lead-room", s["id"], f)
            prev_centroid[s["id"]] = cen
            row["subjects"][s["id"]] = entry
            if s["role"] != "occluder":
                hulls[s["id"]] = (hp, s["separate"])
        pairs = []
        ids = sorted(hulls)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if not (hulls[a][1] and hulls[b][1]):
                    continue
                g = gap(hulls[a][0], hulls[b][0])
                pairs.append({"pair": [a, b], "gap_px": g})
                if 0 < g < tangency_px:
                    note("tangency", f"{a}|{b}", f)
                elif g == 0:
                    note("overlap", f"{a}|{b}", f)
        row["gaps"] = pairs
        rows.append(row)
    messages = {"not-visible": ("WARN", "the subject is behind the camera or outside the projection"),
                "crosses-camera": ("WARN", "part of the subject is behind the camera plane; framing uses the visible part"),
                "cut-by-frame": ("WARN", "the frame cuts the subject; mark it as deliberate continuation or reframe"),
                "outside-safe": ("FAIL", "the subject leaves the safe region it must stay in"),
                "too-small": ("WARN", "the subject projects smaller than its minimum height"),
                "enters-reserved": ("WARN", "the subject enters a reserved region (lead room, headroom or text space)"),
                "short-lead-room": ("WARN", "the subject moves towards the nearer frame edge; there is less room ahead than behind"),
                "tangency": ("WARN", "two silhouettes nearly touch on screen; separate them or overlap them clearly"),
                "overlap": ("PASS", "silhouettes overlap on screen; confirm the overlap reads as depth, not a merge")}
    findings = []
    for (code, sid), info in sorted(issues.items()):
        status, msg = messages[code]
        frs = info.pop("frames")
        findings.append(cc.finding(status, code, msg, subject=sid, frames=frs[:40], count=len(frs), **info))
    occluders = [s["id"] for s in subjects if s["role"] == "occluder"]
    cover = {}
    for oid in occluders:
        full = [r["frame"] for r in rows if r["subjects"].get(oid, {}).get("frame_coverage", 0) >= 0.999]
        cover[oid] = full
    return {"tool": "framing_bounds", "operation": "project", "status": cc.overall(findings), "lens": base_lens.summary(),
            "frames": rows, "occluder_full_cover_frames": cover, "findings": findings}


# ---------------------------------------------------------------- crops

def parse_aspect(text):
    if isinstance(text, (int, float)):
        return float(text)
    a, b = str(text).split(":")
    return float(a) / float(b)


def crops(spec):
    W, H = cc.vec(spec["master"], "master", 2)
    margin = cc.num(spec.get("margin_px", 0), "margin_px", minimum=0)
    joint_tol = cc.num(spec.get("joint_tolerance_px", 12), "joint_tolerance_px", minimum=0)
    placement = spec.get("placement", "centre")
    frames = sorted({int(k) for s in spec["subjects"] for k in (s.get("frames") or {"0": None})})
    def rect_at(s, f):
        if "frames" in s:
            fr = s["frames"]
            key = str(f) if str(f) in fr else str(max([int(k) for k in fr if int(k) <= f], default=min(int(k) for k in fr)))
            return rect_of(fr[key], f"{s['id']}.frames[{key}]")
        return rect_of(s["rect"], f"{s['id']}.rect")
    out, findings = [], []
    for aspect_text in spec["aspects"]:
        a = parse_aspect(aspect_text)
        scale = cc.num(spec.get("zoom", 1.0), "zoom", minimum=1.0)
        cw, ch = (H * a, H) if a <= W / H else (W, W / a)
        cw, ch = cw / scale, ch / scale
        per_frame, recompose = [], []
        for f in frames:
            req = [rect_at(s, f) for s in spec["subjects"] if s.get("required", False)]
            if not req:
                raise ValueError("mark at least one subject as required")
            u = [min(r[0] for r in req) - margin, min(r[1] for r in req) - margin,
                 max(r[2] for r in req) + margin, max(r[3] for r in req) + margin]
            if u[2] - u[0] > cw + 1e-9 or u[3] - u[1] > ch + 1e-9:
                recompose.append(f)
            cx, cy = (u[0] + u[2]) / 2, (u[1] + u[3]) / 2
            if placement == "thirds":
                cx = u[0] + (u[2] - u[0]) / 2 + (cw / 6 if cx < W / 2 else -cw / 6)
            x = min(max(cx - cw / 2, 0.0), W - cw); y = min(max(cy - ch / 2, 0.0), H - ch)
            per_frame.append([f, x, y])
        window = int(cc.num(spec.get("smoothing_frames", 1), "smoothing_frames", minimum=1))
        smoothed = []
        for i, (f, x, y) in enumerate(per_frame):
            lo, hi = max(0, i - window // 2), min(len(per_frame), i + window // 2 + 1)
            sx = sum(p[1] for p in per_frame[lo:hi]) / (hi - lo); sy = sum(p[2] for p in per_frame[lo:hi]) / (hi - lo)
            smoothed.append([f, sx, sy])
        crops_out, amputated, joints_cut, escaped = [], [], [], []
        for f, x, y in smoothed:
            crop = [x, y, x + cw, y + ch]
            for s in spec["subjects"]:
                r = rect_at(s, f)
                inside = not (r[2] <= crop[0] or r[0] >= crop[2] or r[3] <= crop[1] or r[1] >= crop[3])
                whole = r[0] >= crop[0] and r[1] >= crop[1] and r[2] <= crop[2] and r[3] <= crop[3]
                if s.get("required") and not whole and f not in recompose:
                    escaped.append((f, s["id"]))
                if inside and not whole and not s.get("continuation", False):
                    amputated.append((f, s["id"]))
                for j in s.get("joints", []):
                    jx, jy = cc.vec(j, f"{s['id']}.joints", 2)
                    if inside and not whole and (min(abs(jx - crop[0]), abs(jx - crop[2])) < joint_tol or
                                                 min(abs(jy - crop[1]), abs(jy - crop[3])) < joint_tol):
                        joints_cut.append((f, s["id"]))
            crops_out.append({"frame": f, "crop": [round(v, 3) for v in crop]})
        moves = [math.hypot(b["crop"][0] - a["crop"][0], b["crop"][1] - a["crop"][1]) for a, b in zip(crops_out, crops_out[1:])]
        if recompose:
            findings.append(cc.finding("FAIL", "recompose", "the required subjects do not fit this aspect with the margin; "
                                       "recompose the layout for it instead of cropping", aspect=str(aspect_text), frames=recompose[:40]))
        if escaped:
            findings.append(cc.finding("FAIL", "required-cut", "smoothing lets a required subject leave the crop; shorten the "
                                       "smoothing window", aspect=str(aspect_text), cases=escaped[:20]))
        if amputated:
            findings.append(cc.finding("WARN", "amputated", "the crop cuts through a subject that is not marked as deliberate "
                                       "continuation", aspect=str(aspect_text), cases=sorted(set(s for _, s in amputated))))
        if joints_cut:
            findings.append(cc.finding("WARN", "cut-at-joint", "a crop edge falls at a joint (neck, wrist, knee, ankle); move it "
                                       "to mid-limb or outside", aspect=str(aspect_text), cases=sorted(set(s for _, s in joints_cut))))
        out.append({"aspect": str(aspect_text), "crop_size": [cw, ch], "crops": crops_out,
                    "max_move_px_per_frame": max(moves, default=0.0)})
    return {"tool": "framing_bounds", "operation": "crops", "status": cc.overall(findings), "master": [W, H],
            "variants": out, "findings": findings}


def self_test():
    b = boxes({"frame": {"width": 1920, "height": 1080}, "safe": {"left": 96, "top": 54, "right": 1824, "bottom": 1026},
               "boxes": [{"id": "title", "x": 200, "y": 100, "width": 500, "height": 120}, {"id": "edge", "x": 1800, "y": 10, "width": 200, "height": 50}]})
    assert b["boxes"][0]["inside_safe"] and b["status"] == "FAIL"
    assert area(hull([[0, 0], [4, 0], [4, 3], [0, 3], [2, 1]])) == 12.0
    assert abs(area(clip_rect([[-2, 0], [2, 0], [2, 2], [-2, 2]], [0, 0, 10, 10])) - 4.0) < 1e-12
    assert abs(gap([[0, 0], [1, 0], [1, 1], [0, 1]], [[3, 0], [4, 0], [4, 1], [3, 1]]) - 2.0) < 1e-12
    spec = {"frame": {"width": 960, "height": 540}, "fps": 12, "frames": [0, 12], "lens": {"focal_mm": 35},
            "camera_samples": [{"time": 0, "position": [0, 1.5, 6], "look_at": [0, 1, 0]},
                               {"time": 1, "position": [3, 1.5, 6], "look_at": [3, 1, 0]}],
            "regions": {"safe": [48, 27, 912, 513]},
            "subjects": [{"id": "hero", "box": {"centre": [0, 1, 0], "size": [0.6, 1.8, 0.4]}, "keep_in": "safe", "min_height_px": 100},
                         {"id": "post", "box": {"centre": [0.95, 1, 0], "size": [0.2, 2.0, 0.2]}},
                         {"id": "wall", "role": "occluder", "box": {"centre": [0, 1, 4], "size": [50, 50, 0.1]}}]}
    r = project(spec)
    hero0 = r["frames"][0]["subjects"]["hero"]
    lens = cc.Lens({"focal_mm": 35}, spec["frame"])
    expect = 35 * lens.ppm * 1.8 / 6.0
    assert abs(hero0["height_px"] - expect) < 0.25 * expect, (hero0["height_px"], expect)
    codes = {f["code"] for f in r["findings"]}
    assert "cut-by-frame" in codes or "outside-safe" in codes      # the hero is left behind as the camera trucks right
    assert r["occluder_full_cover_frames"]["wall"] == list(range(0, 13))
    c = crops({"master": [1920, 1080], "aspects": ["9:16", "1:1", "4:1"], "margin_px": 20,
               "subjects": [{"id": "hero", "rect": [800, 200, 1100, 1000], "required": True, "joints": [[950, 260]]},
                            {"id": "dog", "rect": [1150, 700, 1500, 1000]}]})
    assert {f["code"] for f in c["findings"]} >= {"amputated", "recompose"}
    return {"tool": "framing_bounds", "status": "PASS", "checks": 8}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    for name, fn, help_text in (("boxes", boxes, "screen rectangles against frame and safe region"),
                                ("project", project, "project 3D subjects through the camera (assets/camera-blocking.schema.json)"),
                                ("crops", crops, "crop windows for other aspect ratios")):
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
    def handler(a):
        spec = cc.load_json(a.spec)
        if a.cmd == "project":
            require_valid(spec, "camera-blocking.schema.json")
        return a.fn(spec)
    return cc.run_cli(handler, args, (args.spec,))


if __name__ == "__main__":
    sys.exit(main())
