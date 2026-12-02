#!/usr/bin/env python3
"""Annotate a still's implied motion, block it with flat separable layers, and audit contour mergers per frame.

A style frame is a temporal hypothesis. These commands test it cheaply before finish:

  annotate  Draw the camera path, subject paths, depth planes, persistent elements, reveals, masks and attention
            transfers over a still, numbered and colour-coded, and list what the annotations leave undescribed.
  block     Render a flat-layer block of the motion from separable RGBA layers with keyframed position, scale,
            rotation and opacity, an optional camera move with per-layer parallax, and easing. Writes numbered
            PNG frames, optionally a contact strip, a GIF with exact frame timing (cumulative rounding to GIF
            centiseconds) and an MP4 (needs ffmpeg; otherwise NOT RUN). Layers are resampled premultiplied so
            soft edges do not darken.
  mergers   For a subject layer and its neighbours, classify every frame as separate, tangent, depth overlap with
            enough value separation, or merged, and list the frames where contours merge or touch by accident.

Input is JSON (see assets/layer-block.schema.json). Image paths are relative to the spec. Layers are listed back
to front; keyframe t is in seconds, positions in canvas pixels, rotation in degrees clockwise. A block shows
whether a composition can move and where it merges; it does not judge timing quality or finish. Exit 0 for PASS or
WARN, 1 for FAIL, 2 for unusable input.

Usage
  layer_block.py annotate STILL --spec annotations.json --output overlay.png [--force]
  layer_block.py block --spec block.json --outdir frames/ [--strip strip.png] [--gif block.gif] [--video block.mp4] [--force]
  layer_block.py mergers --spec block.json [--report merge.json]
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402

EASES = {"linear": lambda u: u, "ease-in": lambda u: u * u, "ease-out": lambda u: 1 - (1 - u) ** 2,
         "ease-in-out": lambda u: u * u * (3 - 2 * u), "hold": lambda u: 0.0}


# ---------------------------------------------------------------- interpolation
def sample_keys(keys, t, fields, defaults):
    """Value of each field at time t: held before the first key and after the last, eased between keys."""
    if not keys:
        return dict(defaults)
    keys = sorted(keys, key=lambda k: k["t"])
    out = {}
    for f in fields:
        series = [(k["t"], k.get(f, defaults[f]), k.get("ease", "linear")) for k in keys]
        if t <= series[0][0]:
            out[f] = series[0][1]
        elif t >= series[-1][0]:
            out[f] = series[-1][1]
        else:
            for (t0, v0, e0), (t1, v1, _e1) in zip(series, series[1:]):
                if t0 <= t <= t1:
                    u = (t - t0) / max(t1 - t0, 1e-12)
                    out[f] = v0 + (v1 - v0) * EASES[e0](u)
                    break
    return out


LAYER_DEFAULTS = {"x": 0.0, "y": 0.0, "scale": 1.0, "rotation": 0.0, "opacity": 1.0}
CAMERA_DEFAULTS = {"x": 0.0, "y": 0.0, "zoom": 1.0}


def load_scene(spec_path):
    from PIL import Image
    spec = core.load_json(spec_path)
    require_valid(spec, "layer-block.schema.json")
    base = Path(spec_path).resolve().parent
    layers = spec.get("layers")
    if not layers:
        raise ValueError("the spec needs layers")
    seen = set()
    for lay in layers:
        if lay["id"] in seen:
            raise ValueError(f"layer id {lay['id']!r} repeats")
        seen.add(lay["id"])
        p = Path(lay["image"])
        p = p if p.is_absolute() else base / p
        if not p.exists():
            raise FileNotFoundError(f"layer image missing: {p}")
        lay["_rgba"] = Image.open(p).convert("RGBA")
    canvas = tuple(spec.get("canvas") or (layers[0]["_rgba"].width, layers[0]["_rgba"].height))
    return spec, canvas


def layer_state(lay, camera, t, canvas):
    st = sample_keys(lay.get("keys", []), t, list(LAYER_DEFAULTS), LAYER_DEFAULTS)
    cam = sample_keys((camera or {}).get("keys", []), t, list(CAMERA_DEFAULTS), CAMERA_DEFAULTS)
    p = float(lay.get("parallax", 1.0))
    pos = lay.get("position") or [canvas[0] / 2, canvas[1] / 2]
    zoom = 1.0 + (cam["zoom"] - 1.0) * p
    cx, cy = canvas[0] / 2, canvas[1] / 2
    px, py = pos[0] + st["x"] - cam["x"] * p, pos[1] + st["y"] - cam["y"] * p
    px, py = cx + (px - cx) * zoom, cy + (py - cy) * zoom
    return {"x": px, "y": py, "scale": st["scale"] * zoom, "rotation": st["rotation"], "opacity": st["opacity"]}


def render_layer(lay, state, canvas):
    """RGBA Pillow canvas with the layer placed by an inverse affine map, resampled premultiplied."""
    from PIL import Image
    img = lay["_rgba"]
    w, h = img.size
    ax, ay = (lay.get("anchor") or [0.5, 0.5])
    ax, ay = ax * w, ay * h
    s, th = max(state["scale"], 1e-6), math.radians(state["rotation"])
    cos, sin = math.cos(th), math.sin(th)
    # out = P + R(th) * s * (in - A)  ->  in = A + R(-th) * (out - P) / s
    a, b = cos / s, sin / s
    c, d = -sin / s, cos / s
    e = ax - (a * state["x"] + b * state["y"])
    f = ay - (c * state["x"] + d * state["y"])
    pre = img.convert("RGBa")
    out = pre.transform(canvas, Image.AFFINE, (a, b, e, c, d, f), resample=Image.BICUBIC).convert("RGBA")
    if state["opacity"] < 1.0:
        al = out.getchannel("A").point(lambda v: int(round(v * state["opacity"])))
        out.putalpha(al)
    return out


def render_frame(spec, canvas, t, only=None):
    from PIL import Image
    bg = tuple(spec.get("background") or (255, 255, 255))
    frame = Image.new("RGBA", canvas, bg + (255,))
    for lay in spec["layers"]:
        if only and lay["id"] not in only:
            continue
        frame = Image.alpha_composite(frame, render_layer(lay, layer_state(lay, spec.get("camera"), t, canvas), canvas))
    return frame


def gif_durations(n, fps):
    """Per-frame GIF durations in ms (multiples of 10) whose running total tracks n/fps to within 10 ms."""
    out, prev = [], 0
    for i in range(1, n + 1):
        cum = int(round(i * 1000.0 / fps / 10.0)) * 10
        out.append(max(10, cum - prev))
        prev += out[-1]
    return out


# ---------------------------------------------------------------- block
def cmd_block(args):
    spec, canvas = load_scene(args.spec)
    fps = float(spec.get("fps", 12))
    dur = float(spec.get("duration_s", 2.0))
    n = max(1, int(round(fps * dur)))
    outdir = Path(args.outdir)
    frames, written = [], []
    for i in range(n):
        fr = render_frame(spec, canvas, i / fps)
        frames.append(fr)
        written.append(core.save_image(fr.convert("RGB"), outdir / f"f{i:05d}.png", args.force))
    report = {"tool": "layer_block", "command": "block", "canvas": list(canvas), "fps": fps, "frames": n, "duration_s": round(n / fps, 4), "outdir": str(outdir.resolve()),
              "layers": [{"id": l["id"], "parallax": l.get("parallax", 1.0), "keys": len(l.get("keys", []))} for l in spec["layers"]],
              "camera_keys": len((spec.get("camera") or {}).get("keys", [])), "findings": [], "status": "PASS"}
    findings = report["findings"]
    if not any(l.get("keys") for l in spec["layers"]) and not (spec.get("camera") or {}).get("keys"):
        findings.append(core.finding("WARN", "nothing-moves", "no layer or camera has keyframes", "block the implied motion: give each separable element an origin and a destination"))
    moving = [l["id"] for l in spec["layers"] if len(l.get("keys", [])) > 1]
    if (spec.get("camera") or {}).get("keys") and not any(l.get("parallax", 1.0) != 1.0 for l in spec["layers"]):
        findings.append(core.finding("WARN", "camera-without-depth", "the camera moves but every layer has the same parallax", "assign parallax by depth, or the camera move reads as a flat slide"))
    if args.strip:
        pick = sorted({0, n // 4, n // 2, (3 * n) // 4, n - 1})
        sheet, _ = core.contact_sheet([(frames[i].convert("RGB"), f"frame {i}  t={i / fps:.2f}s") for i in pick], min(5, len(pick)), (240, int(240 * canvas[1] / canvas[0]) + 1), title="Flat-layer block")
        core.save_image(sheet, args.strip, args.force)
        report["strip"] = str(Path(args.strip).resolve())
    if args.gif:
        d = gif_durations(n, fps)
        rgb = [f.convert("RGB") for f in frames]
        core.save_image(rgb[0], args.gif, args.force, save_all=True, append_images=rgb[1:], duration=d, loop=0, optimize=False)
        report["gif"] = {"file": str(Path(args.gif).resolve()), "total_ms": sum(d), "intended_ms": round(n * 1000 / fps, 1), "durations_ms": sorted(set(d))}
    if args.video:
        ffmpeg = core.find_ffmpeg()
        if not ffmpeg:
            report["video"] = {"status": "NOT RUN", "reason": "ffmpeg was not found on PATH or in imageio-ffmpeg"}
        else:
            target = Path(args.video)
            if target.exists() and not args.force:
                raise FileExistsError(f"output exists: {target}; pass --force to replace it")
            target.parent.mkdir(parents=True, exist_ok=True)
            cmd = [ffmpeg, "-v", "error", "-y", "-framerate", f"{fps:g}", "-i", str(outdir / "f%05d.png"), "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(target)]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            report["video"] = {"status": "PASS" if r.returncode == 0 else "FAIL", "file": str(target.resolve()), "ffmpeg": ffmpeg} if r.returncode == 0 else {"status": "FAIL", "error": r.stderr.strip()[:300]}
            if r.returncode != 0:
                findings.append(core.finding("FAIL", "video-encode-failed", r.stderr.strip()[:200], "check the frame folder and ffmpeg build"))
    report["status"] = core.status_of(findings)
    report["interpretation_boundary"] = "A flat-layer block shows whether the composition can move and where it merges. It does not judge timing quality or finish."
    return report


# ---------------------------------------------------------------- mergers
def disk(radius):
    r = int(math.ceil(radius))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy) <= radius * radius


def relation(a_rgba, b_rgba, dist, delta):
    from scipy import ndimage
    a = np.asarray(a_rgba.getchannel("A")) > 127
    b = np.asarray(b_rgba.getchannel("A")) > 127
    if not a.any() or not b.any():
        return "absent", None
    overlap = a & b
    contact = ndimage.binary_dilation(a, structure=disk(max(dist, 0.5))) & b & ~a
    if not overlap.any() and not contact.any():
        return "separate", None
    la = core.lstar_from_rgb(np.asarray(a_rgba.convert("RGB"), dtype=np.float64) / 255)
    lb = core.lstar_from_rgb(np.asarray(b_rgba.convert("RGB"), dtype=np.float64) / 255)
    zone = ndimage.binary_dilation(overlap | contact, structure=disk(dist + 3))
    ma, mb = la[a & zone], lb[b & zone & ~a]
    if not mb.size:                       # the subject covers the neighbour near the contact: compare with the neighbour there
        mb = lb[b & zone]
    d = abs(float(ma.mean() - mb.mean())) if ma.size and mb.size else 0.0
    if not overlap.any():
        return ("tangent" if d >= delta else "tangent-merged"), d
    return ("depth-overlap" if d >= delta else "merged"), d


def cmd_mergers(args):
    spec, canvas = load_scene(args.spec)
    cfg = spec.get("mergers")
    if not cfg:
        raise ValueError("the spec needs a mergers block: {subject, neighbours}")
    ids = {l["id"]: l for l in spec["layers"]}
    for name in [cfg["subject"], *cfg["neighbours"]]:
        if name not in ids:
            raise ValueError(f"mergers names unknown layer {name!r}")
    fps = float(spec.get("fps", 12))
    n = max(1, int(round(fps * float(spec.get("duration_s", 2.0)))))
    dist, delta = float(cfg.get("distance_px", 2.0)), float(cfg.get("value_delta", 8.0))
    rows, bad, findings = [], {}, []
    for i in range(n):
        t = i / fps
        sub = render_layer(ids[cfg["subject"]], layer_state(ids[cfg["subject"]], spec.get("camera"), t, canvas), canvas)
        row = {"frame": i, "t": round(t, 4), "relations": {}}
        for nb in cfg["neighbours"]:
            nlay = render_layer(ids[nb], layer_state(ids[nb], spec.get("camera"), t, canvas), canvas)
            rel, d = relation(sub, nlay, dist, delta)
            row["relations"][nb] = rel if d is None else {"relation": rel, "value_difference_L": round(d, 2)}
            if rel in ("tangent", "tangent-merged", "merged"):
                bad.setdefault(nb, []).append(i)
        rows.append(row)
    runs = {}
    for nb, fr in bad.items():
        out, start, prev = [], fr[0], fr[0]
        for f in fr[1:]:
            if f != prev + 1:
                out.append([start, prev])
                start = f
            prev = f
        out.append([start, prev])
        runs[nb] = out
        findings.append(core.finding("WARN", "contour-merger", f"subject and '{nb}' merge or touch in frames {', '.join(f'{a}-{b}' if a != b else str(a) for a, b in out)}",
                                     "change the pose, staging, spacing or camera in those frames; a merger is a layout failure, so do not repair it with an outline"))
    return {"tool": "layer_block", "command": "mergers", "subject": cfg["subject"], "neighbours": cfg["neighbours"], "frames": n, "fps": fps, "contact_distance_px": dist,
            "value_delta_L": delta, "frames_to_fix": runs, "per_frame": rows if args.verbose else None, "findings": findings, "status": core.status_of(findings),
            "interpretation_boundary": "Layer alpha defines the contours. Check the result in the finished composite, where light, edge and effects can also merge forms."}


# ---------------------------------------------------------------- annotate
PALETTE = {"camera": (230, 60, 60), "subject": (40, 120, 230), "plane": (40, 170, 90), "persistent": (150, 100, 200), "reveal": (240, 160, 30), "mask": (20, 20, 20), "attention": (255, 0, 140)}


def cmd_annotate(args):
    from PIL import Image, ImageDraw
    spec = core.load_json(args.spec)
    require_valid(spec, "layer-block.schema.json")
    ann = spec.get("annotations") or spec
    img = core.open_rgba(args.still)
    over = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    font = core.get_font(max(12, img.width // 80))
    lw = max(2, img.width // 400)
    counts = {}

    def arrow(p, q, colour):
        d.line([tuple(p), tuple(q)], fill=colour + (255,), width=lw)
        ang = math.atan2(q[1] - p[1], q[0] - p[0])
        for s in (-0.5, 0.5):
            d.line([tuple(q), (q[0] - 14 * math.cos(ang + s), q[1] - 14 * math.sin(ang + s))], fill=colour + (255,), width=lw)

    def path(points, colour, label):
        for a, b in zip(points, points[1:]):
            arrow(a, b, colour)
        d.text((points[0][0] + 6, points[0][1] + 6), label, fill=colour + (255,), font=font)

    if ann.get("camera_path"):
        path(ann["camera_path"], PALETTE["camera"], "camera")
        counts["camera_path_points"] = len(ann["camera_path"])
    for sp in ann.get("subject_paths", []):
        path(sp["points"], PALETTE["subject"], sp["id"])
    counts["subject_paths"] = len(ann.get("subject_paths", []))
    for key, colour in (("depth_planes", "plane"), ("persistent", "persistent"), ("reveals", "reveal")):
        for i, item in enumerate(ann.get(key, [])):
            x, y, w, h = item["box"]
            d.rectangle((x, y, x + w, y + h), outline=PALETTE[colour] + (255,), width=lw)
            d.text((x + 4, y + 4), f"{colour} {i + 1}: {item['name']}", fill=PALETTE[colour] + (255,), font=font)
        counts[key] = len(ann.get(key, []))
    for m in ann.get("masks", []):
        d.polygon([tuple(p) for p in m["polygon"]], outline=PALETTE["mask"] + (255,))
        d.text(tuple(m["polygon"][0]), "mask: " + m["name"], fill=PALETTE["mask"] + (255,), font=font)
    counts["masks"] = len(ann.get("masks", []))
    for i, a in enumerate(ann.get("attention", []), 1):
        arrow(a["from"], a["to"], PALETTE["attention"])
        d.ellipse((a["from"][0] - 12, a["from"][1] - 12, a["from"][0] + 12, a["from"][1] + 12), outline=PALETTE["attention"] + (255,), width=lw)
        d.text((a["from"][0] - 5, a["from"][1] - 8), a.get("label", str(i)), fill=PALETTE["attention"] + (255,), font=font)
    counts["attention_transfers"] = len(ann.get("attention", []))
    findings = []
    if not ann.get("camera_path") and not ann.get("subject_paths"):
        findings.append(core.finding("WARN", "no-motion-described", "neither a camera path nor a subject path is drawn", "name the origin and destination of the move; 'parallax', 'push in' and 'make it dynamic' are not a plan"))
    elif ann.get("camera_path") and len(ann["camera_path"]) < 2:
        findings.append(core.finding("WARN", "camera-path-short", "the camera path has one point", "give an origin and a destination"))
    if not ann.get("depth_planes") or len(ann["depth_planes"]) < 2:
        findings.append(core.finding("WARN", "few-depth-planes", "fewer than two separable depth planes are marked", "a still with no separable planes cannot carry parallax; mark them or plan the extra construction"))
    for key in ("depth_planes", "persistent", "reveals"):
        for item in ann.get(key, []):
            x, y, w, h = item["box"]
            if x < 0 or y < 0 or x + w > img.width or y + h > img.height:
                findings.append(core.finding("WARN", "annotation-outside-frame", f"{key} '{item['name']}' extends outside the frame", "an element that enters from off-frame needs room to travel; confirm it is intended"))
    if len(ann.get("attention", [])) < 2:
        findings.append(core.finding("WARN", "attention-order-undescribed", "fewer than two attention transfers are drawn", "mark the first, second and third read and the cue that creates each"))
    out = Image.alpha_composite(img, over)
    core.save_image(out.convert("RGB"), args.output, args.force)
    return {"tool": "layer_block", "command": "annotate", "output": str(Path(args.output).resolve()), "counts": counts, "findings": findings, "status": core.status_of(findings),
            "legend": {k: "rgb%s" % (v,) for k, v in PALETTE.items()}}


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image, ImageDraw
    checks = 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # a white card with a soft alpha edge and transparent black outside: straight-alpha resampling would darken it
        card = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
        px = card.load()
        for y in range(60):
            for x in range(60):
                edge = min(x, y, 59 - x, 59 - y)
                if edge >= 0:
                    px[x, y] = (255, 255, 255, int(255 * min(1.0, edge / 6)))
        card.save(td / "card.png")
        hero = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        ImageDraw.Draw(hero).rectangle((0, 0, 39, 39), fill=(30, 30, 30, 255))
        hero.save(td / "hero.png")
        post = Image.new("RGBA", (30, 120), (0, 0, 0, 0))
        ImageDraw.Draw(post).rectangle((0, 0, 29, 119), fill=(35, 35, 35, 255))
        post.save(td / "post.png")
        spec = {"canvas": [200, 120], "fps": 10, "duration_s": 2.0, "background": [255, 255, 255],
                "layers": [{"id": "card", "image": "card.png", "position": [100, 60], "keys": [{"t": 0, "rotation": 0}, {"t": 2, "rotation": 10}]},
                           {"id": "post", "image": "post.png", "position": [120, 60], "parallax": 1.0},
                           {"id": "hero", "image": "hero.png", "position": [30, 60],
                            "keys": [{"t": 0, "x": 0, "ease": "linear"}, {"t": 2, "x": 120}]}],
                "mergers": {"subject": "hero", "neighbours": ["post"], "distance_px": 2, "value_delta": 8}}
        (td / "spec.json").write_text(json.dumps(spec))
        ns = argparse.Namespace(spec=str(td / "spec.json"), outdir=str(td / "frames"), strip=str(td / "strip.png"), gif=str(td / "b.gif"), video=None, force=False)
        rep = cmd_block(ns)
        assert rep["frames"] == 20 and len(list((td / "frames").glob("*.png"))) == 20 and rep["gif"]["total_ms"] == 2000
        f10 = np.asarray(Image.open(td / "frames" / "f00010.png").convert("L"), dtype=np.float64)
        # hero centre moves x by 120 over 2 s: at t = 1 s it is at 30 + 60 = 90
        ys, xs = np.nonzero(f10 < 60)
        hero_cols = xs[(ys > 45) & (ys < 75) & (xs < 110)]
        assert abs(hero_cols.mean() - 90) < 1.5, hero_cols.mean()
        checks += 3
        # premultiplied resampling: the rotated white card leaves no dark fringe on a white background
        f19 = np.asarray(Image.open(td / "frames" / "f00019.png").convert("L"), dtype=np.float64)
        fringe = f19[:, :60]                       # left of the post and hero path, where only the card edge can darken things
        assert fringe.min() > 240, fringe.min()
        checks += 1
        assert gif_durations(10, 12) == [80, 90, 80, 80, 90, 80, 80, 90, 80, 80] or sum(gif_durations(10, 12)) in (830, 840), gif_durations(10, 12)
        assert abs(sum(gif_durations(36, 24)) - 1500) <= 10
        checks += 1
        mg = cmd_mergers(argparse.Namespace(spec=str(td / "spec.json"), verbose=True))
        assert mg["status"] == "WARN" and mg["frames_to_fix"]["post"], mg["frames_to_fix"]
        first_bad = mg["frames_to_fix"]["post"][0][0]
        # the hero (40 wide, centre 30 + 6 per frame) first touches the post (x from 105) when its right edge reaches 105
        assert 7 <= first_bad <= 9, first_bad
        assert mg["per_frame"][0]["relations"]["post"] == "separate"
        checks += 2
        try:
            cmd_block(ns)
            raise AssertionError("existing frames were overwritten")
        except FileExistsError:
            checks += 1
        # camera with parallax: a far layer moves less than a near one
        spec2 = {**{k: v for k, v in spec.items() if k != "mergers"}, "camera": {"keys": [{"t": 0, "x": 0}, {"t": 2, "x": 40}]},
                 "layers": [{"id": "far", "image": "hero.png", "position": [100, 60], "parallax": 0.25}, {"id": "near", "image": "hero.png", "position": [100, 60], "parallax": 1.0}]}
        sc, canvas = load_scene(_write(td / "spec2.json", spec2))
        far = layer_state(sc["layers"][0], sc["camera"], 2.0, canvas)["x"]
        near = layer_state(sc["layers"][1], sc["camera"], 2.0, canvas)["x"]
        assert abs(far - 90) < 1e-9 and abs(near - 60) < 1e-9
        checks += 1
        still = Image.new("RGB", (320, 200), (200, 210, 220))
        still.save(td / "still.png")
        ann = {"annotations": {"camera_path": [[40, 100], [280, 100]], "subject_paths": [{"id": "hero", "points": [[60, 150], [200, 120]]}],
                               "depth_planes": [{"name": "back", "box": [0, 0, 320, 80]}, {"name": "front", "box": [0, 120, 320, 80]}],
                               "attention": [{"from": [80, 60], "to": [200, 120]}, {"from": [200, 120], "to": [260, 60]}]}}
        (td / "ann.json").write_text(json.dumps(ann))
        ar = cmd_annotate(argparse.Namespace(still=str(td / "still.png"), spec=str(td / "ann.json"), output=str(td / "ann.png"), force=False))
        assert ar["status"] == "PASS" and (td / "ann.png").exists() and ar["counts"]["attention_transfers"] == 2
        empty = cmd_annotate(argparse.Namespace(still=str(td / "still.png"), spec=str(_write(td / "empty.json", {"annotations": {}})), output=str(td / "e.png"), force=False))
        assert any(f["code"] == "no-motion-described" for f in empty["findings"])
        checks += 2
        try:
            cmd_mergers(argparse.Namespace(spec=str(_write(td / "bad.json", {**spec, "layers": spec["layers"][:1]})), verbose=False))
            raise AssertionError("unknown layer accepted")
        except ValueError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def _write(path, obj):
    Path(path).write_text(json.dumps(obj))
    return path


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
    a = sub.add_parser("annotate", help="draw the implied motion over a still")
    a.add_argument("still")
    a.add_argument("--spec", required=True)
    a.add_argument("--output", required=True)
    common(a)
    b = sub.add_parser("block", help="render a flat-layer block")
    b.add_argument("--spec", required=True)
    b.add_argument("--outdir", required=True, help="folder for numbered PNG frames")
    b.add_argument("--strip", help="contact strip of key frames (PNG)")
    b.add_argument("--gif", help="GIF with exact frame timing")
    b.add_argument("--video", help="H.264 MP4 (needs ffmpeg)")
    common(b)
    m = sub.add_parser("mergers", help="contour mergers per frame")
    m.add_argument("--spec", required=True)
    m.add_argument("--verbose", action="store_true", help="include the relation of every neighbour in every frame")
    common(m)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose annotate, block or mergers (or --self-test)")
    try:
        report = {"annotate": cmd_annotate, "block": cmd_block, "mergers": cmd_mergers}[args.command](args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
