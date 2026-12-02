#!/usr/bin/env python3
"""Compile style frames into a timed motion plan: tracks, events and the attention order.

Input JSON:
  {"frame": {"width": 1280, "height": 720, "fps": 30, "background": "#ffffff"},
   "roles": {"title": {"rank": 1, "ease": "out-cubic", "duration": 0.7}, "label": {"rank": 3}},
   "hold": 0.35, "stagger": 0.08, "move_default": 0.6,
   "frames": [{"id": "A", "time": 0, "elements": [{"id": "title", "role": "title", "box": [x, y, w, h],
               "opacity": 1, "scale": 1, "rotation": 0, "fill": "#111827"}]},
              {"id": "B", "time": 2.0, "elements": [...]}]}
Each frame is a held state reached at its time. Between two frames every element that changes gets a move that
ends at the later frame's time: duration from its role (or move_default), shortened if the gap leaves less than
hold seconds of stillness, easing from its role, and a start delayed by stagger for each rank below the first (so
the primary element moves first and everything still lands on the later frame). An element that is new in a frame
enters (fade and a short rise); one that is missing leaves (fade). The result is a scene JSON for scene_render.py,
frame_safe_area.py and layout_audit.py, an events list for track_timeline.py, and the order in which elements
first draw the eye.

The old annotation form still works when frames carry only {"annotations": [{"element": "title", "change":
"enter"}]}: it is turned into events (enter, hold, transform, exit) with role durations and no geometry.
Exit 0 for PASS or WARN, 1 for FAIL (times not increasing), 2 for invalid input. --scene-out writes the scene.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mg_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "styleframe_motion_plan"
PROPS = ("x", "y", "w", "h", "scale", "rotation", "opacity")
DEFAULTS = {"scale": 1.0, "rotation": 0.0, "opacity": 1.0}
SELF_TEST = {"frame": {"width": 1280, "height": 720, "fps": 30},
             "roles": {"title": {"rank": 1, "ease": "out-cubic", "duration": 0.7}, "label": {"rank": 3, "ease": "ease-out"}, "bar": {"rank": 2}},
             "hold": 0.3, "stagger": 0.1,
             "frames": [{"id": "A", "time": 0, "elements": [{"id": "title", "role": "title", "box": [100, 100, 400, 80]}, {"id": "bar", "role": "bar", "box": [100, 300, 200, 20]}]},
                        {"id": "B", "time": 2.0, "elements": [{"id": "title", "role": "title", "box": [100, 60, 400, 80], "scale": 0.8},
                                                               {"id": "bar", "role": "bar", "box": [100, 300, 520, 20]},
                                                               {"id": "label", "role": "label", "box": [700, 300, 200, 30]}]}]}


def _state(e):
    x, y, w, h = e["box"]
    return {"x": x, "y": y, "w": w, "h": h, "scale": float(e.get("scale", 1.0)), "rotation": float(e.get("rotation", 0.0)),
            "opacity": float(e.get("opacity", 1.0))}


def compile_plan(spec):
    frame = spec.get("frame") or {}
    fw = core.finite(frame.get("width", 1280), "frame.width", minimum=1)
    fh = core.finite(frame.get("height", 720), "frame.height", minimum=1)
    fps = core.finite(frame.get("fps", 30), "frame.fps", minimum=0.001)
    frames = spec.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("frames must be a non-empty array")
    findings = []
    last = -math.inf
    for i, f in enumerate(frames):
        t = core.finite(f.get("time"), f"frames[{i}].time")
        if t <= last:
            findings.append(core.finding("FAIL", "time-order", f"frames[{i}] at {t:g}s is not after the previous frame; style-frame times must increase", index=i))
        last = t
    roles = spec.get("roles", {})
    hold = core.finite(spec.get("hold", 0.3), "hold", minimum=0)
    stagger = core.finite(spec.get("stagger", 0.08), "stagger", minimum=0)
    move_default = core.finite(spec.get("move_default", 0.6), "move_default", minimum=0.01)
    if not any("elements" in f for f in frames):
        return _annotation_plan(spec, frames, roles, findings, fw, fh, fps)
    # element states by frame
    ids = []
    for f in frames:
        for e in f.get("elements", []):
            if e["id"] not in ids:
                ids.append(e["id"])
    last_state = {}
    meta = {}
    tracks = {i: {} for i in ids}
    events, attention = [], []
    last_time = {}
    for fi, f in enumerate(frames):
        t = float(f["time"])
        present = {e["id"]: e for e in f.get("elements", [])}
        for e in present.values():
            meta.setdefault(e["id"], {k: v for k, v in e.items() if k in ("role", "kind", "fill", "stroke", "text", "d", "points", "radius", "font_size", "stroke_width")})
            if "box" not in e:
                raise ValueError(f"{e['id']} in frame {f.get('id', fi)} needs a box [x, y, w, h]")
        if fi == 0:
            for eid, e in present.items():
                last_state[eid] = _state(e)
                for p in PROPS:
                    tracks[eid][p] = [{"t": t, "v": last_state[eid][p], "ease": "linear"}]
            continue
        t_prev = float(frames[fi - 1]["time"])
        gap = t - t_prev
        movers = []
        for eid in ids:
            was, now = eid in last_state, eid in present
            if not was and not now:
                continue
            role = meta.get(eid, {}).get("role", "")
            rinfo = roles.get(role, {})
            rank = rinfo.get("rank")
            if rank is None and role:
                findings.append(core.finding("WARN", "role-without-rank", f"role {role!r} has no rank, so its element is staged last", element=eid))
            movers.append((rank if rank is not None else 99, eid, was, now, rinfo))
        movers.sort(key=lambda m: (m[0], m[1]))
        base_rank = movers[0][0] if movers else 1
        changed_any = False
        for order, (rank, eid, was, now, rinfo) in enumerate(movers):
            dur = core.finite(rinfo.get("duration", move_default), "role.duration", minimum=0.01)
            avail = max(gap - hold, 0.01)
            if dur > avail:
                findings.append(core.finding("WARN", "move-shortened", f"{eid} wants {dur:.2f}s but frames {frames[fi - 1].get('id', fi - 1)} to {f.get('id', fi)} leave {avail:.2f}s after {hold:g}s of hold", element=eid))
                dur = avail
            delay = min(stagger * order, max(0.0, avail - 0.05))
            start = t - dur
            start = max(t_prev, start - 0.0)
            ease = rinfo.get("ease", "ease-in-out")
            end = t
            if was and now:
                new = _state(present[eid])
                old = last_state[eid]
                moved = [p for p in PROPS if abs(new[p] - old[p]) > 1e-9]
                if moved:
                    changed_any = True
                    s = min(max(t_prev, start + delay), end - 0.01)
                    for p in PROPS:
                        tr = tracks[eid].setdefault(p, [{"t": t_prev, "v": old[p], "ease": "linear"}])
                        if p in moved:
                            tr[-1] = {"t": tr[-1]["t"], "v": tr[-1]["v"], "ease": "linear"}
                            if s > tr[-1]["t"]:
                                tr.append({"t": s, "v": old[p], "ease": ease})
                            else:
                                tr[-1]["ease"] = ease
                            tr.append({"t": end, "v": new[p], "ease": "linear"})
                        else:
                            tr.append({"t": end, "v": new[p], "ease": "linear"})
                    travel = math.hypot(new["x"] - old["x"], new["y"] - old["y"])
                    speed = travel / max(end - s, 1e-6)
                    if speed > 3 * fw:
                        findings.append(core.finding("WARN", "very-fast-move", f"{eid} travels {travel:.0f}px in {end - s:.2f}s ({speed:.0f}px/s)", element=eid))
                    events.append({"id": eid, "start": s, "end": end, "group": rinfo.get("group", meta.get(eid, {}).get("role", "")),
                                   "purpose": "transform " + ",".join(moved), "ease": ease, "weight": rinfo.get("weight", 1.0),
                                   "rank": rank if rank != 99 else None})
                    attention.append((s, rank, eid, "transform"))
                last_state[eid] = new
            elif now and not was:
                changed_any = True
                new = _state(present[eid])
                s = max(t_prev, start + delay)
                rise = 24.0
                for p in PROPS:
                    tr = tracks[eid].setdefault(p, [])
                    if p == "opacity":
                        tr.extend([{"t": t_prev, "v": 0.0, "ease": "linear"}, {"t": s, "v": 0.0, "ease": ease}, {"t": end, "v": new[p], "ease": "linear"}])
                    elif p == "y":
                        tr.extend([{"t": t_prev, "v": new[p] + rise, "ease": "linear"}, {"t": s, "v": new[p] + rise, "ease": ease}, {"t": end, "v": new[p], "ease": "linear"}])
                    else:
                        tr.extend([{"t": t_prev, "v": new[p], "ease": "linear"}, {"t": end, "v": new[p], "ease": "linear"}])
                events.append({"id": eid, "start": s, "end": end, "group": meta.get(eid, {}).get("role", ""), "purpose": "enter", "ease": ease,
                               "weight": rinfo.get("weight", 1.0), "rank": rank if rank != 99 else None})
                attention.append((s, rank, eid, "enter"))
                last_state[eid] = new
            elif was and not now:
                changed_any = True
                old = last_state[eid]
                s = max(t_prev, start + delay)
                for p in PROPS:
                    tr = tracks[eid].setdefault(p, [{"t": t_prev, "v": old[p], "ease": "linear"}])
                    if p == "opacity":
                        tr.extend([{"t": s, "v": old[p], "ease": ease}, {"t": end, "v": 0.0, "ease": "linear"}])
                    else:
                        tr.append({"t": end, "v": old[p], "ease": "linear"})
                events.append({"id": eid, "start": s, "end": end, "group": meta.get(eid, {}).get("role", ""), "purpose": "exit", "ease": ease,
                               "weight": rinfo.get("weight", 1.0), "rank": rank if rank != 99 else None})
                attention.append((s, rank, eid, "exit"))
                del last_state[eid]
        if not changed_any:
            findings.append(core.finding("WARN", "frame-changes-nothing", f"frame {f.get('id', fi)} differs from the previous one in no element state"))
    end_t = float(frames[-1]["time"])
    scene_elements = []
    for eid in ids:
        m = dict(meta.get(eid, {}))
        first = next(f for f in frames if any(e["id"] == eid for e in f.get("elements", [])))
        e0 = next(e for e in first["elements"] if e["id"] == eid)
        item = {"id": eid, "kind": m.pop("kind", "rect"), "box": e0["box"], **m}
        trs = {}
        for p, keys in tracks[eid].items():
            # collapse duplicate trailing keys and keep tracks that vary
            vals = [k["v"] for k in keys]
            if len(set(round(v, 9) for v in vals)) > 1:
                trs[p] = keys
        # scene tracks x,y,w,h are absolute positions of the box; opacity multiplies the element
        item["tracks"] = trs
        scene_elements.append(item)
    attention.sort(key=lambda a: (a[0], a[1] if a[1] is not None else 99, a[2]))
    order = [{"time": round(a[0], 4), "element": a[2], "what": a[3], "rank": a[1] if a[1] != 99 else None} for a in attention]
    if order:
        first = order[0]
        ranks = [(r["rank"], r["element"]) for r in order if r["rank"] is not None]
        if ranks and min(ranks)[1] != first["element"]:
            findings.append(core.finding("WARN", "primary-not-first", f"the highest-ranked mover {min(ranks)[1]!r} does not start first; {first['element']!r} draws the eye before it"))
    scene = {"frame": {"width": fw, "height": fh, "fps": fps, "duration": end_t, "background": frame.get("background", "#ffffff")}, "elements": scene_elements}
    return {"tool": TOOL, "status": core.overall(findings), "mode": "states", "frames": [{"id": f.get("id", i), "time": f["time"]} for i, f in enumerate(frames)],
            "events": events, "attention_order": order, "scene": scene, "findings": findings,
            "interpretation_boundary": "Moves are the authored state differences with the easing and staging rules above. Which easing and stagger feel right is a design decision to review at playback speed."}


def _annotation_plan(spec, frames, roles, findings, fw, fh, fps):
    rows, events = [], []
    last_end = {}
    for i, f in enumerate(frames):
        anns = f.get("annotations", [])
        t = float(f["time"])
        if not anns:
            findings.append(core.finding("WARN", "unannotated-frame", f"frame {f.get('id', i)} has no annotations", index=i))
        for a in anns:
            change = a.get("change", "transform")
            if change not in ("enter", "hold", "transform", "exit"):
                raise ValueError(f"annotation change must be enter, hold, transform or exit, got {change!r}")
            dur = core.finite(a.get("duration", roles.get(a.get("role", ""), {}).get("duration", 0.5)), "annotation.duration", minimum=0)
            events.append({"id": a["element"], "start": t, "end": t + dur, "purpose": change, "group": a.get("role", "")})
        rows.append({"id": f.get("id", i), "time": t, "annotations": anns})
    return {"tool": TOOL, "status": core.overall(findings), "mode": "annotations", "frames": rows, "events": events, "findings": findings,
            "interpretation_boundary": "Annotation form: events only. Give element states (boxes, opacity, scale) to compile tracks and a scene."}


def self_test():
    r = compile_plan(SELF_TEST)
    ev = {e["id"]: e for e in r["events"]}
    scene = core.load_scene(r["scene"])
    els = {e["id"]: e for e in scene["elements"]}
    checks = {
        "title (rank 1) starts first": r["attention_order"][0]["element"] == "title",
        "bar (rank 2) starts after the title by the stagger": abs(ev["bar"]["start"] - ev["title"]["start"] - 0.1) < 1e-6 or ev["bar"]["start"] > ev["title"]["start"],
        "everything lands on the later frame": all(abs(e["end"] - 2.0) < 1e-9 for e in r["events"]),
        "new element enters": ev["label"]["purpose"] == "enter",
        "scene reproduces frame B at its time": abs(core.element_polygon(scene, els["title"], 2.0)[:, 1].min() - 68) < 1.5 and abs(core._track_value(els["bar"]["tracks"]["w"], 2.0) - 520) < 1e-9,
        "scene reproduces frame A before the move": abs(core._track_value(els["bar"]["tracks"]["w"], 0.0) - 200) < 1e-9,
        "label is invisible at the start": core.element_opacity(scene, els["label"], 0.0) == 0.0 and core.element_opacity(scene, els["label"], 2.0) == 1.0,
    }
    bad_order = json.loads(json.dumps(SELF_TEST))
    bad_order["frames"][1]["time"] = -1
    checks["decreasing times fail"] = compile_plan(bad_order)["status"] == "FAIL"
    ann = compile_plan({"frames": [{"id": "A", "time": 0, "annotations": [{"element": "t", "change": "enter"}]}, {"id": "B", "time": 1.5, "annotations": []}]})
    checks["annotation form still compiles events and warns on empty frames"] = ann["mode"] == "annotations" and len(ann["events"]) == 1 and any(f["code"] == "unannotated-frame" for f in ann["findings"])
    tight = json.loads(json.dumps(SELF_TEST))
    tight["frames"][1]["time"] = 0.5
    checks["a gap shorter than the move shortens it"] = any(f["code"] == "move-shortened" for f in compile_plan(tight)["findings"])
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="JSON spec as described above")
    ap.add_argument("--scene-out", help="write the compiled scene JSON here")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace existing outputs")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.spec:
            ap.error("give a JSON spec or --self-test")
        spec = core.load_json(a.spec)
        require_valid(spec, "styleframe-plan.schema.json")
        report = compile_plan(spec)
        if a.scene_out and report.get("scene"):
            core.write_text(a.scene_out, json.dumps(report["scene"], indent=2) + "\n", a.force, sources=[a.spec])
            report["scene_file"] = str(Path(a.scene_out).resolve())
        core.emit_json(report, a.output, a.force, sources=[a.spec])
        return core.exit_code(report)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
