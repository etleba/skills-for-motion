#!/usr/bin/env python3
"""Check graphic bounds against the frame and a safe area: static boxes, animated elements and real frames.

Input JSON (any combination):
  {"frame": {"width": 1920, "height": 1080},
   "safe": {"left": 96, "top": 54, "right": 1824, "bottom": 1026},
   "boxes": [{"id": "title", "x": 200, "y": 100, "width": 500, "height": 120, "rotation": 0}],
   "elements": [...], "fps": 30, "duration": 3}
boxes are checked once; rotation (degrees, about the box centre) widens the bounds. elements are scene elements
(see assets/motion-scene.schema.json): their outlines are sampled at every frame through position, scale,
rotation, parent transforms and width and height tracks. An element may carry "settled_from" and "settled_until"
seconds: it may be outside the safe area (or the frame) before and after those times, for entrances and exits.
With --frames DIR the ink (alpha, or distance from the border colour) of each PNG is measured against the same
frame and safe area, which checks what was actually drawn, not what was specified. Exit 0 for PASS or WARN,
1 for FAIL (anything outside the frame while settled), 2 for invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "frame_safe_area"
SELF_TEST = {"frame": {"width": 1920, "height": 1080}, "safe": {"left": 96, "top": 54, "right": 1824, "bottom": 1026},
             "boxes": [{"id": "title", "x": 200, "y": 100, "width": 500, "height": 120},
                       {"id": "tilted", "x": 90, "y": 500, "width": 200, "height": 40, "rotation": 30}],
             "fps": 10, "duration": 2.0,
             "elements": [{"id": "slide", "kind": "rect", "box": [0, 200, 300, 100], "settled_from": 1.0,
                           "tracks": {"x": [{"t": 0, "v": -400, "ease": "out-cubic"}, {"t": 1, "v": 120}]}}]}


def _safe(spec, fw, fh):
    s = spec.get("safe") or {"left": 0, "top": 0, "right": fw, "bottom": fh}
    sl, st = core.finite(s.get("left", 0), "safe.left"), core.finite(s.get("top", 0), "safe.top")
    sr, sb = core.finite(s.get("right", fw), "safe.right"), core.finite(s.get("bottom", fh), "safe.bottom")
    if not (sl < sr and st < sb):
        raise ValueError("safe area needs left < right and top < bottom")
    if sl < 0 or st < 0 or sr > fw or sb > fh:
        raise ValueError("safe area must lie inside the frame")
    return sl, st, sr, sb


def _margins(b, fw, fh, safe):
    sl, st, sr, sb = safe
    x0, y0, x1, y1 = b
    return {"frame": min(x0, y0, fw - x1, fh - y1), "safe": min(x0 - sl, y0 - st, sr - x1, sb - y1)}


def analyze(spec, frames_dir=None, pattern="*.png", safe_margin=None):
    findings = []
    boxes_out, elements_out, measured = [], [], None
    frame = spec.get("frame")
    fw = fh = None
    if frame:
        fw = core.finite(frame.get("width"), "frame.width", minimum=1)
        fh = core.finite(frame.get("height"), "frame.height", minimum=1)
    imgs = []
    if frames_dir:
        from PIL import Image
        paths = sorted((p for p in Path(frames_dir).glob(pattern) if p.is_file()), key=core.natural_key)
        if not paths:
            raise ValueError(f"no frames match {pattern} in {frames_dir}")
        with Image.open(paths[0]) as im0:
            iw, ih = im0.size
        if fw is None:
            fw, fh = float(iw), float(ih)
        elif (iw, ih) != (int(fw), int(fh)):
            findings.append(core.finding("WARN", "frame-size-differs", f"frames are {iw}x{ih} but the spec says {int(fw)}x{int(fh)}; measured against the frames"))
            fw, fh = float(iw), float(ih)
        imgs = paths
    if fw is None:
        raise ValueError("frame.width and frame.height are required (or give --frames)")
    if safe_margin is not None and not spec.get("safe"):
        spec = dict(spec)
        spec["safe"] = {"left": fw * safe_margin, "top": fh * safe_margin, "right": fw * (1 - safe_margin), "bottom": fh * (1 - safe_margin)}
    safe = _safe(spec, fw, fh)
    sl, st, sr, sb = safe
    boxes = spec.get("boxes", [])
    if not isinstance(boxes, list):
        raise ValueError("boxes must be an array")
    for i, b in enumerate(boxes):
        x = core.finite(b.get("x"), f"boxes[{i}].x")
        y = core.finite(b.get("y"), f"boxes[{i}].y")
        w = core.finite(b.get("width"), f"boxes[{i}].width", minimum=0)
        h = core.finite(b.get("height"), f"boxes[{i}].height", minimum=0)
        rot = core.finite(b.get("rotation", 0.0), f"boxes[{i}].rotation")
        corners = np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], dtype=float)
        if rot:
            corners = core.apply_matrix(core.mat_about(core.mat_rotate(rot), x + w / 2, y + h / 2), corners)
        bb = core.bbox(corners)
        inside_frame = bb[0] >= 0 and bb[1] >= 0 and bb[2] <= fw and bb[3] <= fh
        inside_safe = bb[0] >= sl and bb[1] >= st and bb[2] <= sr and bb[3] <= sb
        row = {"id": str(b.get("id", i)), "inside_frame": inside_frame, "inside_safe": inside_safe, "bounds": [round(v, 3) for v in bb],
               "margins": {k: round(v, 3) for k, v in _margins(bb, fw, fh, safe).items()}}
        boxes_out.append(row)
        if not inside_frame:
            findings.append(core.finding("FAIL", "outside-frame", f"box {row['id']} exceeds the frame by {-row['margins']['frame']:.1f}px", id=row["id"]))
        elif not inside_safe:
            findings.append(core.finding("WARN", "outside-safe", f"box {row['id']} is {-row['margins']['safe']:.1f}px outside the safe area", id=row["id"]))
    if spec.get("elements"):
        scene = core.load_scene({"frame": {"width": fw, "height": fh, "fps": spec.get("fps", 30), "duration": spec.get("duration", 1.0)},
                                 "safe": {"left": sl, "top": st, "right": sr, "bottom": sb}, "elements": spec["elements"]})
        times = core.frame_times(scene)
        for el in scene["elements"]:
            lo = core.finite(el.get("settled_from", times[0]), "settled_from")
            hi = core.finite(el.get("settled_until", times[-1] + 1.0 / scene["frame"]["fps"]), "settled_until")
            worst_f = worst_s = math.inf
            tf = ts = None
            out_f, out_s = [], []
            for t in times:
                if t < lo or t > hi:
                    continue
                poly = core.element_polygon(scene, el, t)
                if len(poly) == 0:
                    continue
                m = _margins(core.bbox(poly), fw, fh, safe)
                if m["frame"] < worst_f:
                    worst_f, tf = m["frame"], t
                if m["safe"] < worst_s:
                    worst_s, ts = m["safe"], t
                if m["frame"] < 0:
                    out_f.append(t)
                if m["safe"] < 0:
                    out_s.append(t)
            row = {"id": el["id"], "settled_window": [lo, hi], "worst_frame_margin": None if worst_f == math.inf else round(worst_f, 3),
                   "at_t_frame": tf, "worst_safe_margin": None if worst_s == math.inf else round(worst_s, 3), "at_t_safe": ts,
                   "seconds_outside_frame": len(out_f) / scene["frame"]["fps"], "seconds_outside_safe": len(out_s) / scene["frame"]["fps"],
                   "first_outside_safe": out_s[0] if out_s else None}
            elements_out.append(row)
            if out_f:
                findings.append(core.finding("FAIL", "element-outside-frame", f"{el['id']} is outside the frame while settled, worst {-worst_f:.1f}px at t={tf:.2f}s", id=el["id"]))
            elif out_s:
                findings.append(core.finding("WARN", "element-outside-safe", f"{el['id']} is outside the safe area for {len(out_s) / scene['frame']['fps']:.2f}s while settled (worst {-worst_s:.1f}px at t={ts:.2f}s); set settled_from if this is an entrance", id=el["id"]))
    if imgs:
        from PIL import Image
        rows = []
        for k, p in enumerate(imgs):
            with Image.open(p) as im:
                rgba = np.asarray(im.convert("RGBA"))
            mask = core.ink_mask(rgba)
            if not mask.any():
                rows.append({"frame": k, "file": p.name, "ink": False})
                continue
            ys, xs = np.nonzero(mask)
            bb = [float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)]
            m = _margins(bb, fw, fh, safe)
            rows.append({"frame": k, "file": p.name, "ink": True, "bounds": bb, "frame_margin": m["frame"], "safe_margin": m["safe"]})
        inked = [r for r in rows if r["ink"]]
        outside_s = [r["frame"] for r in inked if r["safe_margin"] < 0]
        touching = [r["frame"] for r in inked if r["frame_margin"] <= 0]
        measured = {"frames": len(rows), "frames_with_ink": len(inked), "frames_outside_safe": outside_s[:50], "frames_touching_or_over_edge": touching[:50],
                    "worst_safe_margin": min((r["safe_margin"] for r in inked), default=None), "per_frame": rows[:400]}
        if touching:
            findings.append(core.finding("WARN", "ink-at-frame-edge", f"ink reaches the frame edge in {len(touching)} of {len(rows)} frames (first {touching[0]}); intended crops are fine, accidental ones are not", frames=touching[:20]))
        if outside_s:
            findings.append(core.finding("WARN", "ink-outside-safe", f"ink is outside the safe area in {len(outside_s)} frames (first {outside_s[0]})", frames=outside_s[:20]))
    return {"tool": TOOL, "status": core.overall(findings), "frame": [fw, fh], "safe": [sl, st, sr, sb], "boxes": boxes_out,
            "elements": elements_out, "measured_frames": measured, "findings": findings,
            "interpretation_boundary": "Geometric containment of outlines or measured ink. Optical balance, legibility and whether an overshoot is acceptable need visual review; text boxes are the box you give, not glyph ink, unless you measure frames."}


def self_test():
    r = analyze(SELF_TEST)
    ids = {b["id"]: b for b in r["boxes"]}
    el = r["elements"][0]
    codes = {f["code"] for f in r["findings"]}
    checks = {"title box is inside safe": ids["title"]["inside_safe"],
              "a rotated box widens its bounds": ids["tilted"]["bounds"][3] - ids["tilted"]["bounds"][1] > 130 and not ids["tilted"]["inside_safe"],
              "entrance is ignored before settling, then inside the frame": el["seconds_outside_frame"] == 0.0,
              "the moving element's settled margin is measured": el["worst_safe_margin"] is not None and el["worst_safe_margin"] >= 20}
    spec = json.loads(json.dumps(SELF_TEST))
    spec["elements"][0].pop("settled_from")
    r2 = analyze(spec)
    checks["without settled_from the off-frame entrance fails"] = r2["status"] == "FAIL"
    try:
        analyze({"frame": {"width": 100, "height": -5}})
        checks["negative frame size rejected"] = False
    except ValueError:
        checks["negative frame size rejected"] = True
    try:
        analyze({"frame": {"width": 100, "height": 100}, "safe": {"left": 50, "right": 40}})
        checks["unordered safe area rejected"] = False
    except ValueError:
        checks["unordered safe area rejected"] = True
    import tempfile
    from PIL import Image
    with tempfile.TemporaryDirectory() as d:
        for k, x in enumerate((20, 5)):
            im = Image.new("RGB", (100, 60), (255, 255, 255))
            im.paste((0, 0, 0), (x, 20, x + 30, 40))
            im.save(Path(d) / f"f{k}.png")
        r3 = analyze({}, frames_dir=d, safe_margin=0.1)
        checks["real frames: ink bounds against the safe area"] = r3["measured_frames"]["frames_outside_safe"] == [1]
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="JSON spec as described above")
    ap.add_argument("--frames", help="folder of PNG frames whose ink is measured")
    ap.add_argument("--pattern", default="*.png", help="frame file pattern (default *.png)")
    ap.add_argument("--safe-margin", type=float, help="with --frames and no safe area in the spec: margin as a fraction of the frame (for example 0.05)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        spec = core.load_json(a.spec) if a.spec else {}
        if not spec and not a.frames:
            ap.error("give a JSON spec, --frames DIR or --self-test")
        report = analyze(spec, a.frames, a.pattern, a.safe_margin)
        core.emit_json(report, a.output, a.force, sources=[a.spec])
        return core.exit_code(report)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
