#!/usr/bin/env python3
"""Render a 2.5D multiplane scene through a moving camera.

Cards (image layers, cut-outs or flat colour) are placed in 3D and rendered through a pinhole or
orthographic camera by exact plane-to-image homographies, so parallax, perspective and occlusion come
from real geometry. Fragments are depth-sorted per pixel and composited in premultiplied linear light.

Optional:
  shutter   temporal integration of whole composited subframes over the open interval
            (angle, samples, centred/open/close phase), so camera and card motion blur together;
  dof       per-card disc blur from the thin-lens model at the card's depth (f-number, focus keys);
  passes    an ID pass (each card a flat colour) and a 16-bit depth pass, to find popping or merging layers.

The scene follows assets/layer-scene.schema.json. The camera is either a `camera` block (the
`camera_path.py build` specification) or explicit `camera_samples`. The report lists each card's
projected bounds per frame and the fraction of the frame left uncovered (holes the move opens).
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

import _camera_core as cc
import _camera_image as ci
import camera_path
from _schema_check import require_valid

ID_COLOURS = [(0.90, 0.30, 0.25), (0.25, 0.60, 0.90), (0.30, 0.80, 0.40), (0.95, 0.80, 0.25), (0.70, 0.40, 0.85),
              (0.95, 0.55, 0.20), (0.35, 0.85, 0.85), (0.85, 0.45, 0.65), (0.55, 0.55, 0.55), (0.60, 0.75, 0.30)]


def subframe_offsets(shutter):
    angle = cc.num(shutter.get("angle_deg", 180.0), "shutter.angle_deg", exclusive_min=0, maximum=360.0)
    n = int(cc.num(shutter.get("samples", 1), "shutter.samples", minimum=1))
    phase = shutter.get("phase", "centred")
    open_f = angle / 360.0
    start = {"centred": -open_f / 2, "open": 0.0, "close": -open_f}.get(phase)
    if start is None:
        raise ValueError("shutter.phase must be centred, open or close")
    return [start + (k + 0.5) / n * open_f for k in range(n)], angle


def camera_poses(scene, times):
    return camera_path.poses_at(scene, times)


def load_card(card, base, label, aspect):
    if "image" in card:
        path = Path(card["image"])
        path = path if path.is_absolute() else base / path
        tex = ci.load_rgba(path)
        return tex, str(path)
    rgba = card.get("color", [1, 1, 1, 1])
    rgb, a = rgba[:3], rgba[3] if len(rgba) > 3 else 1.0
    # a flat card's texture is large enough that its transparent border ramp is under a pixel on screen
    tw, th = (256, max(1, round(256 / aspect))) if aspect >= 1 else (max(1, round(256 * aspect)), 256)
    return ci.solid_rgba(tw, th, rgb, a), None


def card_frame(card, start_pose, lens, label):
    """Card centre, axes and size. `fit: start-frame` sets them from the start camera at `depth`."""
    if card.get("fit") == "start-frame":
        d = cc.num(card["depth"], f"{label}.depth", exclusive_min=0)
        over = cc.num(card.get("overscan", 1.0), f"{label}.overscan", minimum=1.0)
        R = cc.q_to_matrix(start_pose["rotation"])
        right = [R[0][0], R[1][0], R[2][0]]; up = [R[0][1], R[1][1], R[2][1]]; back = [R[0][2], R[1][2], R[2][2]]
        ppu = lens.pixels_per_world_unit(d)
        w = lens.display_width / ppu * over
        h = lens.height / ppu * over
        if lens.projection == "perspective":
            fx, fy, cx, cy = lens.focal_pixels()
            # centre the card on the principal point (honours film offset)
            dx = (lens.width / 2 - cx) / fx * d; dy = (cy - lens.height / 2) / fy * d
        else:
            dx = dy = 0.0
        centre = cc.add(cc.add(cc.add(start_pose["position"], cc.mul(back, -d)), cc.mul(right, dx)), cc.mul(up, dy))
        return centre, right, up, w, h
    centre = cc.vec(card["position"], f"{label}.position")
    R = cc.q_to_matrix(cc.vec(card.get("rotation", [1, 0, 0, 0]), f"{label}.rotation", 4))
    w, h = cc.vec(card["size"], f"{label}.size", 2)
    return centre, [R[0][0], R[1][0], R[2][0]], [R[0][1], R[1][1], R[2][1]], w, h


def card_homography(centre, right, up, w, h, tex_w, tex_h, pose, lens):
    """3x3 map from texture pixel coordinates to output pixels, third row = camera depth."""
    Rc = cc.q_to_matrix(pose["rotation"])
    Rt = cc.mat_t(Rc)
    m = np.column_stack([cc.mat_vec(Rt, right), cc.mat_vec(Rt, up), cc.mat_vec(Rt, cc.sub(centre, pose["position"]))])
    a = np.array([[w / tex_w, 0, -w / 2], [0, -h / tex_h, h / 2], [0, 0, 1.0]])
    if lens.projection == "perspective":
        fx, fy, cx, cy = lens.focal_pixels()
        k = np.array([[fx, 0, -cx], [0, -fy, -cy], [0, 0, -1.0]])
        return k @ m @ a, m @ a
    s = lens.ortho_scale
    mm = m @ a
    hmat = np.array([[s / lens.pixel_aspect * mm[0, 0], s / lens.pixel_aspect * mm[0, 1], s / lens.pixel_aspect * mm[0, 2] + lens.width / 2],
                     [-s * mm[1, 0], -s * mm[1, 1], -s * mm[1, 2] + lens.height / 2],
                     [0, 0, 1.0]])
    return hmat, mm


def render_card(tex, hmat, plane_map, lens, near):
    """Warp one card; returns (premultiplied layer, depth per pixel with inf where empty, bbox)."""
    out_w, out_h = lens.width, lens.height
    th, tw = tex.shape[:2]
    corners = np.array([[0, 0, 1], [tw, 0, 1], [tw, th, 1], [0, th, 1]], dtype=float) @ hmat.T
    region = None
    if np.all(corners[:, 2] > 1e-9):
        uv = corners[:, :2] / corners[:, 2:3]
        region = (uv[:, 0].min() - 2, uv[:, 1].min() - 2, uv[:, 0].max() + 2, uv[:, 1].max() + 2)
    layer, coords, _ = ci.warp_homography(tex, hmat, out_w, out_h, region)
    # camera depth at each pixel from the texture coordinate it came from
    tx, ty = coords[..., 0], coords[..., 1]
    depth = -(plane_map[2, 0] * tx + plane_map[2, 1] * ty + plane_map[2, 2])
    cover = (layer[..., 3] > 1e-6) & (depth > near)
    layer[~cover] = 0.0
    depth = np.where(cover, depth, np.inf)
    ys, xs = np.nonzero(cover)
    bbox = None if xs.size == 0 else [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
    return layer, depth, bbox


def composite(layers, depths):
    """Per-pixel depth sort (far first) and premultiplied over."""
    stack = np.stack(layers)            # K, H, W, 4
    dstack = np.stack(depths)           # K, H, W
    order = np.argsort(-np.where(np.isfinite(dstack), dstack, -1.0), axis=0)
    out = np.zeros(stack.shape[1:], dtype=np.float32)
    for k in range(stack.shape[0]):
        idx = order[k]
        frag = np.take_along_axis(stack, idx[None, ..., None], axis=0)[0]
        out = ci.over(frag, out)
    nearest = np.min(dstack, axis=0)
    return out, nearest


def render(scene, base, frames_dir=None, force=False, id_pass=False, depth_pass=False, sheet=None, sheet_columns=6,
           written=None):
    frame = scene["frame"]
    lens_spec = dict(scene.get("lens") or {"focal_mm": 35})
    fps = cc.num(scene.get("fps", 24), "fps", exclusive_min=0)
    f0, f1 = [int(cc.num(x, "frames")) for x in scene.get("frames", [0, 0])]
    offsets, angle = subframe_offsets(scene.get("shutter") or {"angle_deg": 180, "samples": 1})
    # `fit: start-frame` cards face the camera as it is at the start of the move: the first frame of the camera block
    # (or the first camera sample), not the first frame rendered, so rendering frames 30 to 35 alone gives the same
    # picture those frames have in a full render
    camera_block = scene.get("camera") or {}
    if camera_block.get("frames"):
        start_t = int(cc.num(camera_block["frames"][0], "camera.frames")) / cc.num(camera_block.get("fps", fps), "camera.fps", exclusive_min=0)
    elif scene.get("camera_samples"):
        start_t = min(cc.num(s["time"], "camera_samples.time") for s in scene["camera_samples"])
    else:
        start_t = f0 / fps
    times = sorted({(f + o) / fps for f in range(f0, f1 + 1) for o in offsets} | {start_t})
    poses = dict(zip(times, camera_poses(scene, times)))
    base_lens = cc.Lens({"projection": "perspective", **lens_spec} if "ortho_width" not in lens_spec and "ortho_height" not in lens_spec
                        else lens_spec, frame)
    near = base_lens.near
    dof = scene.get("dof")
    start_pose = poses[start_t]
    cards = []
    for i, c in enumerate(scene["cards"]):
        label = f"cards[{i}]"
        geometry = card_frame(c, start_pose, base_lens, label)
        tex, path = load_card(c, base, label, geometry[3] / geometry[4])
        pkeys = camera_path.parse_keys(c["position_keys"], f"{label}.position_keys", 3) if "position_keys" in c else None
        cards.append({"id": str(c.get("id", i)), "tex": tex, "path": path, "geometry": geometry, "keys": pkeys,
                      "base_centre": geometry[0]})
    bg = scene.get("background")
    background = ci.solid_rgba(frame["width"], frame["height"], bg[:3], 1.0) if bg else None
    report_frames, findings, frames_out, sheet_frames, sheet_labels = [], [], [], [], []
    hole_frames = []
    for f in range(f0, f1 + 1):
        acc = np.zeros((frame["height"], frame["width"], 4), dtype=np.float32)
        id_acc = np.zeros_like(acc) if id_pass else None
        depth_min = np.full((frame["height"], frame["width"]), np.inf)
        bounds = {}
        for o in offsets:
            t = (f + o) / fps
            pose = poses[t]
            lens = base_lens
            if pose.get("focal_mm") is not None and lens.projection == "perspective":
                lens = cc.Lens({**lens_spec, "projection": "perspective", "focal_mm": pose["focal_mm"]}, frame)
            layers, depths, id_layers = [], [], []
            for ci_index, card in enumerate(cards):
                centre, right, up, w, h = card["geometry"]
                if card["keys"]:
                    centre = cc.add(card["base_centre"], cc.sub(camera_path.eval_keys(card["keys"], t), card["keys"][0][1]))
                hmat, plane = card_homography(centre, right, up, w, h, card["tex"].shape[1], card["tex"].shape[0], pose, lens)
                layer, depth, bbox = render_card(card["tex"], hmat, plane, lens, near)
                if dof and lens.projection == "perspective" and np.isfinite(depth).any():
                    from focus_and_shutter import blur_radius_px
                    focus = dof.get("focus_m")
                    if "focus_keys" in dof:
                        focus = camera_path.eval_keys(camera_path.parse_keys(dof["focus_keys"], "dof.focus_keys"), t)
                    d_med = float(np.median(depth[np.isfinite(depth)]))
                    r = float(blur_radius_px(d_med, lens.focal, cc.num(dof["f_number"], "dof.f_number", exclusive_min=0),
                                             cc.num(focus, "dof.focus_m", exclusive_min=lens.focal / 1000.0), lens.ppm))
                    layer = ci.disc_blur(layer, min(r, 64.0))
                    depth = np.where(layer[..., 3] > 1e-6, np.where(np.isfinite(depth), depth, d_med), np.inf)
                layers.append(layer); depths.append(depth)
                if id_pass:
                    flat = layer.copy()
                    col = ci.srgb_to_linear(np.array(ID_COLOURS[ci_index % len(ID_COLOURS)]))
                    flat[..., :3] = col * flat[..., 3:4]
                    id_layers.append(flat)
                if bbox and o == offsets[len(offsets) // 2]:
                    bounds[card["id"]] = bbox
            img, nearest = composite(layers, depths)
            acc += img
            depth_min = np.minimum(depth_min, nearest)
            if id_pass:
                id_acc += composite(id_layers, depths)[0]
        acc /= len(offsets)
        holes = float((acc[..., 3] < 0.999).mean())
        if background is not None:
            acc = ci.over(acc, background)
        if id_pass:
            id_acc /= len(offsets)
        row = {"frame": f, "time": f / fps, "card_bounds_px": bounds, "uncovered_fraction": holes}
        if frames_dir:
            p = Path(frames_dir) / f"frame_{f:04d}.png"
            row["image"] = ci.save_rgba(acc, p, (), force)
            if id_pass:
                row["id_pass"] = ci.save_rgba(id_acc, Path(frames_dir) / f"id_{f:04d}.png", (), force)
            if depth_pass:
                finite = np.isfinite(depth_min)
                dmax = float(depth_min[finite].max()) if finite.any() else 1.0
                row["depth_pass"] = ci.save_gray(np.where(finite, depth_min / dmax, 1.0), Path(frames_dir) / f"depth_{f:04d}.png",
                                                 (), force, bits=16)
                row["depth_pass_scale_m"] = dmax
        if holes > 0 and bg is None:
            hole_frames.append(f)
        report_frames.append(row)
        if sheet:
            sheet_frames.append(acc); sheet_labels.append(f"f{f}")
        if written is not None:
            written.append(acc)
    if hole_frames:
        findings.append(cc.finding("WARN", "uncovered-frame", "the move reveals parts of the frame no card covers (edges or "
                                   "disocclusions); extend the layers, add overscan or shorten the move",
                                   frames=hole_frames[:60], worst=max(r["uncovered_fraction"] for r in report_frames)))
    out = {"tool": "layer_camera_render", "status": cc.overall(findings), "frames": report_frames,
           "lens": base_lens.summary(), "shutter_angle_deg": angle, "shutter_samples": len(offsets), "findings": findings}
    if sheet:
        step = max(1, len(sheet_frames) // (sheet_columns * 2))
        pick = list(range(0, len(sheet_frames), step))[: sheet_columns * 2]
        if pick[-1] != len(sheet_frames) - 1:
            pick.append(len(sheet_frames) - 1)
        out["contact_sheet"] = ci.contact_sheet([sheet_frames[i] for i in pick], [sheet_labels[i] for i in pick],
                                                sheet_columns, sheet, (), force)
    return out


def self_test():
    # a near card and a far card; a lateral camera move must shift the near card more (parallax)
    scene = {"frame": {"width": 96, "height": 54}, "fps": 10, "frames": [0, 4],
             "lens": {"focal_mm": 35, "filmback_mm": [36, 24]},
             "camera": {"fps": 10, "frames": [0, 4], "path": {"type": "linear", "points": [[0, 0, 0], [0.5, 0, 0]]},
                        "progress": {"keys": [{"time": 0, "value": 0}, {"time": 0.4, "value": 1}]},
                        "orientation": {"mode": "fixed", "rotation": [1, 0, 0, 0]}},
             "cards": [{"id": "far", "color": [0.2, 0.4, 0.8, 1], "position": [0, 0, -10], "size": [4, 4]},
                       {"id": "near", "color": [0.9, 0.3, 0.2, 1], "position": [0, 0, -2], "size": [0.5, 0.5]}]}
    r = render(scene, Path("."))
    b0, b4 = r["frames"][0]["card_bounds_px"], r["frames"][-1]["card_bounds_px"]
    near_shift = b0["near"][0] - b4["near"][0]
    far_shift = b0["far"][0] - b4["far"][0]
    assert near_shift > 3 * far_shift > 0, (near_shift, far_shift)
    # exact projection: the near card's width in pixels equals focal*ppm*size/depth
    lens = cc.Lens({"focal_mm": 35, "filmback_mm": [36, 24]}, scene["frame"])
    expected = 35 * lens.ppm * 0.5 / 2
    width = b0["near"][2] - b0["near"][0]
    assert abs(width - expected) <= 2, (width, expected)
    # a card crossing behind the camera renders only its front part, without wrapping
    scene2 = {**scene, "frames": [0, 0], "cards": [{"id": "floor", "color": [0.5, 0.5, 0.5, 1], "position": [0, -1, 0],
                                                     "rotation": cc.q_from_axis_angle([1, 0, 0], -math.pi / 2), "size": [10, 100]}]}
    r2 = render(scene2, Path("."))
    bb = r2["frames"][0]["card_bounds_px"]["floor"]
    # the far edge at depth 50 sits 1.9 px below the horizon (row 27); nothing behind the camera wraps above it
    assert 27 <= bb[1] <= 30 and bb[3] == 54, bb
    # shutter integration blurs a moving card's edge into a ramp
    scene3 = {**scene, "frames": [2, 2], "shutter": {"angle_deg": 180, "samples": 6}, "background": [0, 0, 0],
              "cards": [scene["cards"][1]]}
    out = []
    render(scene3, Path("."), written=out)
    row = out[0][27, :, 0]
    ramp = int(((row > 0.02) & (row < 0.95 * row.max())).sum())
    assert ramp >= 3, ramp
    # a start-frame card keeps its place when only later frames are rendered
    fit = {**scene, "cards": [{"id": "plate", "color": [0.4, 0.6, 0.3, 1], "fit": "start-frame", "depth": 6.0, "overscan": 1.2}]}
    full = render({**fit, "frames": [0, 4]}, Path("."))["frames"][4]["card_bounds_px"]["plate"]
    late = render({**fit, "frames": [3, 4]}, Path("."))["frames"][1]["card_bounds_px"]["plate"]
    assert full == late, (full, late)
    return {"tool": "layer_camera_render", "status": "PASS", "checks": 5}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene", nargs="?", help="scene JSON (assets/layer-scene.schema.json); image paths are relative to it")
    ap.add_argument("--frames-dir", help="write frame_NNNN.png (and passes) here")
    ap.add_argument("--sheet", help="write a contact sheet PNG of sampled frames here")
    ap.add_argument("--sheet-columns", type=int, default=6)
    ap.add_argument("--id-pass", action="store_true", help="also write id_NNNN.png with one flat colour per card")
    ap.add_argument("--depth-pass", action="store_true", help="also write depth_NNNN.png (16-bit, nearest depth / scale)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace existing frames, sheet and report")
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.scene:
        ap.error("scene is required unless --self-test")
    def handler(a):
        scene = cc.load_json(a.scene)
        require_valid(scene, "layer-scene.schema.json")
        if not (a.frames_dir or a.sheet):
            raise ValueError("give --frames-dir and/or --sheet; a render without an image output checks bounds only")
        return render(scene, Path(a.scene).resolve().parent, a.frames_dir, a.force, a.id_pass, a.depth_pass, a.sheet, a.sheet_columns)
    return cc.run_cli(handler, args, (args.scene,))


if __name__ == "__main__":
    sys.exit(main())
