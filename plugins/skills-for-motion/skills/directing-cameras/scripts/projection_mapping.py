#!/usr/bin/env python3
"""Map content onto measured output surfaces: calibration, warp, blend, checks and site viewing.

  pattern     write a calibration test pattern at an output's resolution: grid, numbered markers with
              their pixel coordinates in the report, centre cross and edge ticks.
  homography  solve each output's content-to-output map from measured correspondences: a planar
              homography by normalised DLT (optionally RANSAC with an inlier threshold), or a measured
              mesh of output points over a regular content grid for curved surfaces. Reports residuals,
              conditioning and mesh fold-overs.
  warp        render each output's image from the content image through its map, multiplied by its
              blend mask, and save a content-coordinate map (.npy) for media servers or later checks.
  blend       edge-blend weights where outputs overlap: w_i = e_i^p / sum_j e_j^p, with e the distance to
              each output's raster edge, applied in linear light and encoded for the projector's response.
              Warns where overlapping black levels add up.
  check       coverage of the content canvas, overlap zones, protected content (critical type) that
              crosses a blend or a surface seam, local pixel scale and keystone stretch per output, and a
              reconstruction: the warped, blended outputs summed back into content space in linear light.
  viewzones   from measured surface corners and viewing positions, the visual angle of each content
              element (arcminutes), the off-axis viewing angle and distance per zone, against limits.
  offaxis     the generalised (off-axis) perspective frustum for a tracked eye and a physical screen:
              frustum extents, projection matrix, view rotation and an equivalent focal length and film offset.

Content and output coordinates are continuous pixels, origin top-left: pixel (i, j) has centre (i+0.5, j+0.5).
The venue file follows assets/projection-venue.schema.json; image paths are relative to it.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import random
import sys
from pathlib import Path

import numpy as np

import _camera_core as cc
import _camera_image as ci
from _schema_check import require_valid


# ---------------------------------------------------------------- output maps

class Map:
    """Content -> output mapping for one output: a homography or a triangulated measured mesh."""

    def __init__(self, out, content_size, label):
        self.label = label
        self.width = int(cc.num(out["width"], f"{label}.width", exclusive_min=0))
        self.height = int(cc.num(out["height"], f"{label}.height", exclusive_min=0))
        self.kind = None
        self.report = {}
        if "mesh" in out:
            self._mesh(out["mesh"], content_size)
        elif "homography" in out:
            self.h = np.asarray(out["homography"], dtype=float)
            self.kind = "homography"
        elif "correspondences" in out:
            self._fit(out)
        else:
            raise ValueError(f"{label} needs correspondences, a homography or a mesh")

    def _fit(self, out):
        corr = out["correspondences"]
        src = np.array([cc.vec(c["content"], f"{self.label}.content", 2) for c in corr])
        dst = np.array([cc.vec(c["output"], f"{self.label}.output", 2) for c in corr])
        if len(src) < 4:
            raise ValueError(f"{self.label}: a homography needs four or more correspondences")
        inliers = np.ones(len(src), dtype=bool)
        thr = out.get("ransac_px")
        if thr is not None and len(src) > 4:
            thr = cc.num(thr, f"{self.label}.ransac_px", exclusive_min=0)
            rng = random.Random(int(out.get("seed", 1)))
            best = None
            for _ in range(int(out.get("ransac_iterations", 500))):
                pick = rng.sample(range(len(src)), 4)
                try:
                    h, gap = cc.homography_dlt(src[pick], dst[pick])
                except (np.linalg.LinAlgError, ValueError):
                    continue
                if gap < 1e-10:
                    continue
                err = np.linalg.norm(cc.apply_homography(h, src) - dst, axis=1)
                mask = err < thr
                if best is None or mask.sum() > best.sum():
                    best = mask
            if best is not None and best.sum() >= 4:
                inliers = best
        self.h, gap = cc.homography_dlt(src[inliers], dst[inliers])
        if inliers.sum() > 4:
            # minimise the error measured on the output, not the algebraic error of the linear solve
            self.h = cc.refine_homography(self.h, src[inliers], dst[inliers])
        err = np.linalg.norm(cc.apply_homography(self.h, src) - dst, axis=1)
        self.kind = "homography"
        self.report = {"points": int(len(src)), "inliers": int(inliers.sum()), "outliers": [int(i) for i in np.nonzero(~inliers)[0]],
                       "residual_px": [float(e) for e in err], "rms_inlier_px": float(np.sqrt((err[inliers] ** 2).mean())),
                       "max_inlier_px": float(err[inliers].max()), "conditioning": gap}

    def _mesh(self, mesh, content_size):
        rows, cols = int(mesh["rows"]), int(mesh["cols"])
        pts = np.array([cc.vec(p, f"{self.label}.mesh.output_points", 2) for p in mesh["output_points"]], dtype=float)
        if rows < 2 or cols < 2 or len(pts) != rows * cols:
            raise ValueError(f"{self.label}.mesh needs rows x cols output points (row-major, top row first)")
        l, t, r, b = mesh.get("content_rect", [0, 0, content_size[0], content_size[1]])
        xs, ys = np.linspace(l, r, cols), np.linspace(t, b, rows)
        self.grid_x, self.grid_y, self.out_pts = xs, ys, pts.reshape(rows, cols, 2)
        self.kind = "mesh"
        folds = []
        for i in range(rows - 1):
            for j in range(cols - 1):
                for tri in self._tris(i, j):
                    (u0, v0), (u1, v1), (u2, v2) = [p[1] for p in tri]
                    if (u1 - u0) * (v2 - v0) - (u2 - u0) * (v1 - v0) <= 0:
                        folds.append([i, j])
        self.report = {"mesh": [rows, cols], "fold_over_cells": folds}

    def _tris(self, i, j):
        c = [((self.grid_x[j], self.grid_y[i]), self.out_pts[i, j]), ((self.grid_x[j + 1], self.grid_y[i]), self.out_pts[i, j + 1]),
             ((self.grid_x[j + 1], self.grid_y[i + 1]), self.out_pts[i + 1, j + 1]), ((self.grid_x[j], self.grid_y[i + 1]), self.out_pts[i + 1, j])]
        return [(c[0], c[1], c[2]), (c[0], c[2], c[3])]

    def forward(self, pts):
        """Content points (N, 2) -> output points (N, 2) and validity."""
        pts = np.asarray(pts, dtype=float)
        if self.kind == "homography":
            ph = np.c_[pts, np.ones(len(pts))] @ self.h.T
            ok = ph[:, 2] > 1e-12
            out = np.where(ok[:, None], ph[:, :2] / np.where(ok, ph[:, 2], 1)[:, None], np.nan)
            return out, ok
        out = np.full(pts.shape, np.nan); ok = np.zeros(len(pts), dtype=bool)
        xs, ys = self.grid_x, self.grid_y
        j = np.clip(np.searchsorted(xs, pts[:, 0]) - 1, 0, len(xs) - 2)
        i = np.clip(np.searchsorted(ys, pts[:, 1]) - 1, 0, len(ys) - 2)
        inside = (pts[:, 0] >= xs[0]) & (pts[:, 0] <= xs[-1]) & (pts[:, 1] >= ys[0]) & (pts[:, 1] <= ys[-1])
        fx = (pts[:, 0] - xs[j]) / (xs[j + 1] - xs[j]); fy = (pts[:, 1] - ys[i]) / (ys[i + 1] - ys[i])
        upper = fx >= fy                                   # triangle (0,1,2) holds fx >= fy
        p00, p10 = self.out_pts[i, j], self.out_pts[i, j + 1]
        p11, p01 = self.out_pts[i + 1, j + 1], self.out_pts[i + 1, j]
        a = np.where(upper[:, None], p00 + fx[:, None] * (p10 - p00) + fy[:, None] * (p11 - p10),
                     p00 + fy[:, None] * (p01 - p00) + fx[:, None] * (p11 - p01))
        out[inside] = a[inside]; ok[inside] = True
        return out, ok

    def inverse_raster(self):
        """Content coordinates for every output pixel centre, and validity."""
        if self.kind == "homography":
            hinv = np.linalg.inv(self.h)
            us, vs = np.meshgrid(np.arange(self.width) + 0.5, np.arange(self.height) + 0.5)
            p = np.stack([us, vs, np.ones_like(us)], -1) @ hinv.T
            ok = p[..., 2] > 1e-12
            xy = np.where(ok[..., None], p[..., :2] / np.where(ok, p[..., 2], 1)[..., None], np.nan)
            return xy, ok
        xy = np.full((self.height, self.width, 2), np.nan); ok = np.zeros((self.height, self.width), dtype=bool)
        rows, cols = self.out_pts.shape[:2]
        for i in range(rows - 1):
            for j in range(cols - 1):
                for tri in self._tris(i, j):
                    cxy = np.array([p[0] for p in tri]); uv = np.array([p[1] for p in tri])
                    u0, v0 = np.floor(uv.min(0)).astype(int); u1, v1 = np.ceil(uv.max(0)).astype(int)
                    u0, v0 = max(u0, 0), max(v0, 0); u1, v1 = min(u1, self.width), min(v1, self.height)
                    if u1 <= u0 or v1 <= v0:
                        continue
                    us, vs = np.meshgrid(np.arange(u0, u1) + 0.5, np.arange(v0, v1) + 0.5)
                    m = np.array([[uv[1, 0] - uv[0, 0], uv[2, 0] - uv[0, 0]], [uv[1, 1] - uv[0, 1], uv[2, 1] - uv[0, 1]]])
                    if abs(np.linalg.det(m)) < 1e-12:
                        continue
                    minv = np.linalg.inv(m)
                    d = np.stack([us - uv[0, 0], vs - uv[0, 1]], -1) @ minv.T
                    b1, b2 = d[..., 0], d[..., 1]
                    inside = (b1 >= -1e-9) & (b2 >= -1e-9) & (b1 + b2 <= 1 + 1e-9)
                    val = cxy[0] + b1[..., None] * (cxy[1] - cxy[0]) + b2[..., None] * (cxy[2] - cxy[0])
                    sub_xy = xy[v0:v1, u0:u1]; sub_ok = ok[v0:v1, u0:u1]
                    sub_xy[inside] = val[inside]; sub_ok[inside] = True
        return xy, ok


def load_venue(path):
    venue = cc.load_json(path)
    require_valid(venue, "projection-venue.schema.json")
    return venue, Path(path).resolve().parent


def content_size(venue):
    c = venue["content"]
    return int(cc.num(c["width"], "content.width", exclusive_min=0)), int(cc.num(c["height"], "content.height", exclusive_min=0))


def maps_for(venue):
    size = content_size(venue)
    return [(o.get("id", f"output{i}"), o, Map(o, size, f"outputs[{i}]")) for i, o in enumerate(venue["outputs"])]


# ---------------------------------------------------------------- blend weights

def edge_distance(uv, w, h):
    d = np.minimum.reduce([uv[..., 0], w - uv[..., 0], uv[..., 1], h - uv[..., 1]])
    return np.where(np.isfinite(d), np.maximum(d, 0.0), 0.0)


def blend_weights(maps, content_xy, exponent):
    """Linear-light weight of every output at the given content points (N, 2)."""
    es = []
    for _, _, m in maps:
        uv, ok = m.forward(content_xy)
        e = edge_distance(uv, m.width, m.height) * ok
        es.append(e ** exponent)
    es = np.array(es)
    total = es.sum(axis=0)
    return np.where(total > 0, es / np.where(total > 0, total, 1), 0.0), (es > 0).sum(axis=0)


def encode(linear, response):
    if response == "srgb":
        return ci.linear_to_srgb(linear)
    g = float(response)
    return np.power(np.clip(linear, 0, 1), 1.0 / g)


def decode(signal, response):
    if response == "srgb":
        return ci.srgb_to_linear(signal)
    return np.power(np.clip(signal, 0, 1), float(response))


# ---------------------------------------------------------------- subcommands

def cmd_pattern(args):
    from PIL import Image, ImageDraw
    w, h, step = args.width, args.height, args.step
    im = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(im)
    for x in range(0, w + 1, step):
        d.line([(min(x, w - 1), 0), (min(x, w - 1), h - 1)], fill=(90, 90, 90))
    for y in range(0, h + 1, step):
        d.line([(0, min(y, h - 1)), (w - 1, min(y, h - 1))], fill=(90, 90, 90))
    markers = []
    k = 0
    for y in range(step, h, step):
        for x in range(step, w, step):
            d.line([(x - 6, y), (x + 6, y)], fill=(255, 255, 255)); d.line([(x, y - 6), (x, y + 6)], fill=(255, 255, 255))
            d.text((x + 4, y + 4), str(k), fill=(255, 200, 60))
            markers.append({"id": k, "output": [x + 0.5, y + 0.5]})
            k += 1
    d.line([(w // 2 - 40, h // 2), (w // 2 + 40, h // 2)], fill=(255, 60, 60), width=3)
    d.line([(w // 2, h // 2 - 40), (w // 2, h // 2 + 40)], fill=(255, 60, 60), width=3)
    d.rectangle([0, 0, w - 1, h - 1], outline=(60, 220, 255), width=2)
    buf = io.BytesIO(); im.save(buf, format="PNG")
    path = cc.write_bytes(buf.getvalue(), args.image_out, (), args.force)
    return {"tool": "projection_mapping", "operation": "pattern", "status": "PASS", "image": path, "size": [w, h],
            "markers": markers, "use": "project this, then record where each numbered marker lands in content coordinates "
                                    "(or the content point you aligned to it) as correspondences"}


def cmd_homography(args):
    venue, _ = load_venue(args.venue)
    limits = venue.get("limits") or {}
    max_res = limits.get("max_residual_px")
    rows, findings = [], []
    for oid, _, m in maps_for(venue):
        row = {"id": oid, "kind": m.kind, **m.report}
        if m.kind == "homography":
            row["homography"] = m.h.tolist()
            if m.report.get("conditioning") is not None and m.report["conditioning"] < 1e-8:
                findings.append(cc.finding("FAIL", "degenerate-points", "the correspondences are nearly collinear or repeated; spread "
                                           "the measured points across the surface", output=oid))
            if max_res is not None and m.report.get("max_inlier_px", 0) > max_res:
                findings.append(cc.finding("WARN", "residual-high", "measured points disagree with a planar map; remeasure, or use a "
                                           "mesh warp if the surface is not flat", output=oid, max_px=m.report["max_inlier_px"]))
            if m.report.get("outliers"):
                findings.append(cc.finding("WARN", "outliers", "RANSAC rejected some measured points; remeasure them before trusting "
                                           "the map", output=oid, indices=m.report["outliers"]))
        if m.report.get("fold_over_cells"):
            findings.append(cc.finding("FAIL", "mesh-fold", "mesh cells fold over (content would be mirrored); fix those mesh points",
                                       output=oid, cells=m.report["fold_over_cells"][:20]))
        rows.append(row)
    return {"tool": "projection_mapping", "operation": "homography", "status": cc.overall(findings), "venue_id": venue["venue_id"],
            "calibration": venue.get("calibration"), "outputs": rows, "findings": findings}


def output_masks(venue, maps):
    exponent = cc.num((venue.get("blend") or {}).get("exponent", 2.0), "blend.exponent", exclusive_min=0)
    out = []
    for k, (oid, o, m) in enumerate(maps):
        xy, ok = m.inverse_raster()
        flat = np.where(ok[..., None], xy, -1.0).reshape(-1, 2)
        weights, count = blend_weights(maps, flat, exponent)
        W, H = content_size(venue)
        inside = (flat[:, 0] >= 0) & (flat[:, 0] <= W) & (flat[:, 1] >= 0) & (flat[:, 1] <= H) & ok.ravel()
        wk = np.where(inside, weights[k], 0.0).reshape(m.height, m.width)
        out.append((oid, o, m, xy, ok & inside.reshape(ok.shape), wk, count.reshape(m.height, m.width)))
    return out, exponent


def cmd_blend(args):
    venue, _ = load_venue(args.venue)
    maps = maps_for(venue)
    masks, exponent = output_masks(venue, maps)
    rows, findings = [], []
    out_dir = Path(args.out_dir)
    for oid, o, m, xy, valid, wk, count in masks:
        response = o.get("response", "srgb")
        path = ci.save_gray(encode(wk, response), out_dir / f"blend_{oid}.png", (args.venue,), args.force)
        overlap = (count >= 2) & valid
        black = float(o.get("black_level", 0.0))
        row = {"id": oid, "mask": path, "overlap_fraction": float(overlap.mean()), "max_overlap": int(count.max())}
        if black > 0 and overlap.any():
            row["black_level_in_overlap"] = black * int(count[overlap].max())
            findings.append(cc.finding("WARN", "black-level-uplift", "projector black adds up where outputs overlap, so dark content "
                                       "shows a lighter band; add black-level compensation outside the overlap or keep dark scenes "
                                       "away from blends", output=oid, ratio=int(count[overlap].max())))
        rows.append(row)
    return {"tool": "projection_mapping", "operation": "blend", "status": cc.overall(findings), "exponent": exponent,
            "outputs": rows, "findings": findings,
            "note": "weights sum to one in linear light; each mask is stored encoded for its output's response"}


def cmd_warp(args):
    venue, base = load_venue(args.venue)
    img_path = Path(venue["content"]["image"]); img_path = img_path if img_path.is_absolute() else base / img_path
    content = ci.load_rgba(img_path)
    W, H = content_size(venue)
    if content.shape[1] != W or content.shape[0] != H:
        raise ValueError(f"content image is {content.shape[1]}x{content.shape[0]}, venue says {W}x{H}")
    maps = maps_for(venue)
    masks, _ = output_masks(venue, maps)
    out_dir = Path(args.out_dir)
    rows = []
    for oid, o, m, xy, valid, wk, _ in masks:
        sample = ci.sample_bilinear(content, np.where(valid, xy[..., 0], -1e9), np.where(valid, xy[..., 1], -1e9))
        lin = sample[..., :3]                              # premultiplied linear, opaque content
        lin = lin * wk[..., None]
        signal = encode(lin, o.get("response", "srgb"))
        rgb8 = np.round(np.clip(signal, 0, 1) * 255).astype(np.uint8)
        from PIL import Image
        buf = io.BytesIO(); Image.fromarray(rgb8).save(buf, format="PNG")
        p = cc.write_bytes(buf.getvalue(), out_dir / f"output_{oid}.png", (args.venue, str(img_path)), args.force)
        uv_path = out_dir / f"content_map_{oid}.npy"
        bio = io.BytesIO(); np.save(bio, np.where(valid[..., None], xy, np.nan).astype(np.float32))
        cc.write_bytes(bio.getvalue(), uv_path, (), args.force)
        rows.append({"id": oid, "image": p, "content_map": str(uv_path.resolve()), "valid_fraction": float(valid.mean())})
    return {"tool": "projection_mapping", "operation": "warp", "status": "PASS", "calibration": venue.get("calibration"),
            "outputs": rows}


def cmd_check(args):
    venue, base = load_venue(args.venue)
    W, H = content_size(venue)
    maps = maps_for(venue)
    step = max(1, int(args.sample_step))
    xs, ys = np.meshgrid(np.arange(0, W, step) + 0.5, np.arange(0, H, step) + 0.5)
    pts = np.stack([xs.ravel(), ys.ravel()], -1)
    exponent = cc.num((venue.get("blend") or {}).get("exponent", 2.0), "blend.exponent", exclusive_min=0)
    weights, count = blend_weights(maps, pts, exponent)
    covered = count >= 1
    findings = []
    gap_fraction = float((~covered).mean())
    if gap_fraction > 0:
        findings.append(cc.finding("FAIL", "coverage-gap", "parts of the content canvas reach no output", fraction=gap_fraction))
    overlap = count >= 2
    blend_zone = overlap & (weights.max(axis=0) < 0.98)
    protected = []
    for r in (venue["content"].get("protected") or []):
        l, t, rr, b = cc.vec(r["rect"], "content.protected.rect", 4)
        inside = (pts[:, 0] >= l) & (pts[:, 0] <= rr) & (pts[:, 1] >= t) & (pts[:, 1] <= b)
        crosses_blend = bool((inside & blend_zone).any())
        crosses_gap = bool((inside & ~covered).any())
        seam = []
        for s in venue.get("surfaces") or []:
            if "content_rect" in s:
                sl, st, sr, sb = s["content_rect"]
                for edge in (sl, sr):
                    if l < edge < rr and not (b <= st or t >= sb):
                        seam.append(s.get("id"))
        protected.append({"id": r.get("id"), "crosses_blend": crosses_blend, "crosses_gap": crosses_gap, "crosses_surface_edge": seam})
        if crosses_blend or seam:
            findings.append(cc.finding("WARN", "protected-crosses-seam", "protected content (critical type) crosses a blend zone or a "
                                       "surface edge; move it, or move the blend or seam", region=r.get("id"),
                                       blend=crosses_blend, surfaces=seam))
        if crosses_gap:
            findings.append(cc.finding("FAIL", "protected-uncovered", "protected content falls where no output reaches", region=r.get("id")))
    outputs = []
    for k, (oid, o, m) in enumerate(maps):
        uv, ok = m.forward(pts)
        mine = ok & (edge_distance(uv, m.width, m.height) > 0)
        row = {"id": oid, "kind": m.kind, "covers_fraction": float(mine.mean())}
        if mine.sum() > 8:
            # local scale: output pixels per content pixel, from a one-pixel offset
            uvx, _ = m.forward(pts[mine] + [1.0, 0.0]); uvy, _ = m.forward(pts[mine] + [0.0, 1.0])
            sx = np.linalg.norm(uvx - uv[mine], axis=1); sy = np.linalg.norm(uvy - uv[mine], axis=1)
            area = sx * sy
            row.update({"output_px_per_content_px": [float(np.median(sx)), float(np.median(sy))],
                        "keystone_stretch": float(np.nanmax(area) / max(np.nanmin(area), 1e-12))})
            if row["keystone_stretch"] > float((venue.get("limits") or {}).get("max_keystone_stretch", 2.0)):
                findings.append(cc.finding("WARN", "keystone-stretch", "pixel area varies strongly across this output, so brightness and "
                                           "detail vary with it; move the projector squarer to the surface or split the surface",
                                           output=oid, stretch=row["keystone_stretch"]))
        outputs.append(row)
    recon = None
    if args.outputs_dir:
        # sum the delivered output images back into content space in linear light
        total = np.zeros((len(pts), 3))
        for oid, o, m in maps:
            p = Path(args.outputs_dir) / f"output_{oid}.png"
            img = ci.load_rgba(p)
            uv, ok = m.forward(pts)
            got = ci.sample_bilinear(img, np.where(ok, uv[:, 0], -1e9), np.where(ok, uv[:, 1], -1e9))[:, :3]
            if o.get("response", "srgb") != "srgb":
                got = decode(ci.linear_to_srgb(got), o["response"])
            total += got
        img_path = Path(venue["content"]["image"]); img_path = img_path if img_path.is_absolute() else base / img_path
        content = ci.load_rgba(img_path)
        want = ci.sample_bilinear(content, pts[:, 0], pts[:, 1])[:, :3]
        inner = covered.copy()
        for oid, o, m in maps:
            uv, ok = m.forward(pts)
            inner &= ~(ok & (edge_distance(uv, m.width, m.height) > 0) & (edge_distance(uv, m.width, m.height) < 1.5))
        err = np.abs(total - want)[inner]
        ov = (overlap & inner)
        recon = {"mean_abs_error_linear": float(err.mean()) if err.size else None,
                 "p99_abs_error_linear": float(np.quantile(err, 0.99)) if err.size else None,
                 "overlap_mean_abs_error_linear": float(np.abs(total - want)[ov].mean()) if ov.any() else None}
        if recon["p99_abs_error_linear"] is not None and recon["p99_abs_error_linear"] > float(args.recon_tolerance):
            findings.append(cc.finding("WARN", "reconstruction-error", "the summed outputs do not reproduce the content; check the warp "
                                       "maps, the blend masks and each output's response", **recon))
    return {"tool": "projection_mapping", "operation": "check", "status": cc.overall(findings), "venue_id": venue["venue_id"],
            "calibration": venue.get("calibration"), "coverage_gap_fraction": gap_fraction,
            "overlap_fraction": float(overlap.mean()), "protected": protected, "outputs": outputs, "reconstruction": recon,
            "findings": findings}


def surface_frame(s, label):
    c = s["corners"]
    pa, pb, pc = (cc.vec(c[k], f"{label}.corners.{k}") for k in ("lower_left", "lower_right", "upper_left"))
    vr = cc.sub(pb, pa); vu = cc.sub(pc, pa)
    return pa, pb, pc, vr, vu, cc.unit(cc.cross(vr, vu), f"{label} normal")


def cmd_viewzones(args):
    venue, _ = load_venue(args.venue)
    limits = venue.get("limits") or {}
    min_arcmin = limits.get("min_cap_height_arcmin")
    max_off = limits.get("max_off_axis_deg")
    surfaces = {s["id"]: (s, surface_frame(s, f"surfaces.{s['id']}")) for s in venue.get("surfaces") or []}
    rows, findings = [], []
    for e in venue.get("elements") or []:
        sid = e["surface"]
        if sid not in surfaces:
            raise ValueError(f"element {e.get('id')} names an unknown surface {sid}")
        s, (pa, pb, pc, vr, vu, vn) = surfaces[sid]
        cl, ct, cr, cb = s["content_rect"]
        l, t, r, b = cc.vec(e["content_rect"], f"elements.{e.get('id')}.content_rect", 4)
        def world(x, y):
            u = (x - cl) / (cr - cl); v = (cb - y) / (cb - ct)
            return cc.add(pa, cc.add(cc.mul(vr, u), cc.mul(vu, v)))
        centre = world((l + r) / 2, (t + b) / 2)
        cap = cc.num(e.get("cap_height_px", b - t), "cap_height_px", exclusive_min=0)
        top = world((l + r) / 2, (t + b) / 2 - cap / 2); bottom = world((l + r) / 2, (t + b) / 2 + cap / 2)
        for z in venue.get("viewing_zones") or []:
            for k, p in enumerate(z["points"]):
                eye = cc.vec(p, f"viewing_zones.{z.get('id')}.points")
                a, bvec = cc.sub(top, eye), cc.sub(bottom, eye)
                ang = math.degrees(math.acos(max(-1, min(1, cc.dot(a, bvec) / (cc.norm(a) * cc.norm(bvec)))))) * 60
                to_eye = cc.unit(cc.sub(eye, centre))
                facing = cc.dot(to_eye, vn)
                off = math.degrees(math.acos(max(-1, min(1, abs(facing)))))
                row = {"element": e.get("id"), "zone": z.get("id"), "point": k, "distance_m": cc.norm(cc.sub(eye, centre)),
                       "cap_height_arcmin": ang, "off_axis_deg": off, "front_side": facing > 0}
                rows.append(row)
                if min_arcmin is not None and ang < float(min_arcmin):
                    findings.append(cc.finding("WARN", "too-small-from-zone", "the element subtends less than the minimum visual angle "
                                               "from this viewing position; enlarge it, move it or accept that this zone does not read it",
                                               element=e.get("id"), zone=z.get("id"), point=k, arcmin=ang))
                if max_off is not None and off > float(max_off):
                    findings.append(cc.finding("WARN", "off-axis", "this position sees the surface at a steep angle (foreshortening, "
                                               "screen gain and LED colour shift)", element=e.get("id"), zone=z.get("id"), point=k, deg=off))
                if facing <= 0:
                    findings.append(cc.finding("WARN", "behind-surface", "the position is behind the surface", zone=z.get("id"), point=k))
    return {"tool": "projection_mapping", "operation": "viewzones", "status": cc.overall(findings), "samples": rows,
            "findings": findings, "ambient": venue.get("ambient")}


def offaxis_frustum(pa, pb, pc, eye, near, far):
    """Generalised perspective projection (Kooima): screen corners, eye -> frustum, matrix, rotation."""
    vr = cc.unit(cc.sub(pb, pa)); vu = cc.unit(cc.sub(pc, pa)); vn = cc.unit(cc.cross(vr, vu))
    va, vb, vc = cc.sub(pa, eye), cc.sub(pb, eye), cc.sub(pc, eye)
    d = -cc.dot(va, vn)
    if d <= 0:
        raise ValueError("the eye is behind the screen plane")
    l = cc.dot(vr, va) * near / d; r = cc.dot(vr, vb) * near / d
    b = cc.dot(vu, va) * near / d; t = cc.dot(vu, vc) * near / d
    P = [[2 * near / (r - l), 0, (r + l) / (r - l), 0], [0, 2 * near / (t - b), (t + b) / (t - b), 0],
         [0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)], [0, 0, -1, 0]]
    R = [[vr[0], vu[0], vn[0]], [vr[1], vu[1], vn[1]], [vr[2], vu[2], vn[2]]]   # camera-to-world, looking down -vn
    return {"left": l, "right": r, "bottom": b, "top": t, "screen_distance": d, "projection_matrix": P,
            "rotation": cc.q_from_matrix(R), "asymmetry_x": (r + l) / (r - l), "asymmetry_y": (t + b) / (t - b)}


def cmd_offaxis(args):
    venue, _ = load_venue(args.venue)
    s = next((x for x in venue.get("surfaces") or [] if x["id"] == args.surface), None)
    if s is None:
        raise ValueError(f"surface {args.surface} not found")
    pa, pb, pc, *_ = surface_frame(s, f"surfaces.{args.surface}")
    eyes = venue.get("tracked_eye") or []
    if not eyes:
        raise ValueError("tracked_eye samples are required")
    film_w = args.filmback_mm
    rows = []
    for k, e in enumerate(eyes):
        eye = cc.vec(e["position"], f"tracked_eye[{k}].position")
        f = offaxis_frustum(pa, pb, pc, eye, args.near, args.far)
        # equivalent physical camera: focal so the frustum width fills the filmback width, plus film offset
        focal = film_w * args.near / (f["right"] - f["left"])
        film_h = film_w * (f["top"] - f["bottom"]) / (f["right"] - f["left"])
        off_x = (f["right"] + f["left"]) / 2 * focal / args.near
        off_y = (f["top"] + f["bottom"]) / 2 * focal / args.near
        rows.append({"time": e.get("time", k), "eye": eye, **f, "position": eye,
                     "equivalent_lens": {"focal_mm": focal, "filmback_mm": [film_w, film_h], "film_offset_mm": [off_x, off_y],
                                         "gate_fit": "horizontal"}})
    return {"tool": "projection_mapping", "operation": "offaxis", "status": "PASS", "surface": args.surface, "samples": rows,
            "use": "render each eye sample with this rotation and frustum (or the equivalent lens); a centred camera at the same "
                   "position shows the wrong perspective on the physical screen"}


# ---------------------------------------------------------------- self-test

def self_test():
    import tempfile
    rng = np.random.default_rng(4)
    true_h = np.array([[0.9, 0.08, 40.0], [-0.05, 1.1, 30.0], [1e-4, 2e-4, 1.0]])
    src = rng.uniform(0, 800, (12, 2))
    dst = cc.apply_homography(true_h, src)
    dst[3] += [25, -30]                                    # one bad measurement
    corr = [{"content": s.tolist(), "output": d.tolist()} for s, d in zip(src, dst)]
    m = Map({"width": 1024, "height": 768, "correspondences": corr, "ransac_px": 2.0}, (800, 800), "o")
    assert m.report["outliers"] == [3] and m.report["rms_inlier_px"] < 1e-6
    # mesh forward/inverse agree, and a fold is found
    pts = [[x * 100 + 10 * (y % 2), y * 100] for y in range(3) for x in range(3)]
    mesh = Map({"width": 300, "height": 300, "mesh": {"rows": 3, "cols": 3, "output_points": pts, "content_rect": [0, 0, 200, 200]}}, (200, 200), "m")
    xy, ok = mesh.inverse_raster()
    back, okb = mesh.forward(xy[ok][:200])
    us, vs = np.meshgrid(np.arange(300) + 0.5, np.arange(300) + 0.5)
    assert np.allclose(back, np.stack([us[ok][:200], vs[ok][:200]], -1), atol=1e-6) and not mesh.report["fold_over_cells"]
    bad = [p[:] for p in pts]; bad[4] = [250, 250]
    assert Map({"width": 300, "height": 300, "mesh": {"rows": 3, "cols": 3, "output_points": bad}}, (200, 200), "b").report["fold_over_cells"]
    # two projectors side by side with a 200 px overlap on a 3640 x 1080 canvas: blend, warp, reconstruct
    tmp = Path(tempfile.mkdtemp(prefix="pmap_"))
    try:
        from PIL import Image
        W, H = 3640, 1080
        grad = np.zeros((H // 4, W // 4, 3), dtype=np.uint8)
        grad[..., 0] = np.linspace(30, 220, W // 4)[None, :]; grad[..., 1] = 120; grad[..., 2] = 200
        Image.fromarray(grad).resize((W, H)).save(tmp / "content.png")
        def corners(x0):
            return [{"content": [x0, 0], "output": [0, 0]}, {"content": [x0 + 1920, 0], "output": [1920, 0]},
                    {"content": [x0 + 1920, 1080], "output": [1920, 1080]}, {"content": [x0, 1080], "output": [0, 1080]}]
        venue = {"venue_id": "test", "content": {"width": W, "height": H, "image": "content.png",
                                                  "protected": [{"id": "title", "rect": [1700, 400, 2000, 600]}]},
                 "outputs": [{"id": "L", "width": 1920, "height": 1080, "correspondences": corners(0), "black_level": 0.002},
                             {"id": "R", "width": 1920, "height": 1080, "correspondences": corners(1720), "black_level": 0.002}],
                 "blend": {"exponent": 1.0}}
        (tmp / "venue.json").write_text(json.dumps(venue), encoding="utf-8")
        args = argparse.Namespace(venue=str(tmp / "venue.json"), out_dir=str(tmp / "out"), force=False, sample_step=8,
                                  outputs_dir=None, recon_tolerance=0.02)
        bl = cmd_blend(args)
        assert {f["code"] for f in bl["findings"]} == {"black-level-uplift"}
        cmd_warp(args)
        chk = cmd_check(argparse.Namespace(**{**vars(args), "outputs_dir": str(tmp / "out")}))
        assert chk["coverage_gap_fraction"] == 0 and chk["protected"][0]["crosses_blend"]
        assert chk["reconstruction"]["p99_abs_error_linear"] < 0.02, chk["reconstruction"]
    finally:
        for p in sorted(tmp.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
        tmp.rmdir()
    # off-axis: an eye straight in front of the screen centre gives a symmetric frustum
    f = offaxis_frustum([-1, 0, 0], [1, 0, 0], [-1, 1, 0], [0, 0.5, 2], 0.1, 100)
    assert abs(f["left"] + f["right"]) < 1e-12 and abs(f["right"] - 0.05) < 1e-12
    g = offaxis_frustum([-1, 0, 0], [1, 0, 0], [-1, 1, 0], [0.8, 0.5, 2], 0.1, 100)
    assert g["asymmetry_x"] < -0.5
    return {"tool": "projection_mapping", "status": "PASS", "checks": 9}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and exit")
    sp = ap.add_subparsers(dest="cmd")
    def common(p, venue=True):
        if venue:
            p.add_argument("venue", help="venue JSON (assets/projection-venue.schema.json)")
        p.add_argument("--output", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
    p = sp.add_parser("pattern", help="write a calibration test pattern"); common(p, venue=False)
    p.add_argument("--width", type=int, required=True); p.add_argument("--height", type=int, required=True)
    p.add_argument("--step", type=int, default=120); p.add_argument("--image-out", required=True); p.set_defaults(fn=cmd_pattern)
    p = sp.add_parser("homography", help="solve and inspect each output's map"); common(p); p.set_defaults(fn=cmd_homography)
    p = sp.add_parser("warp", help="render each output's image and content map"); common(p)
    p.add_argument("--out-dir", required=True); p.set_defaults(fn=cmd_warp)
    p = sp.add_parser("blend", help="write edge-blend masks for overlapping outputs"); common(p)
    p.add_argument("--out-dir", required=True); p.set_defaults(fn=cmd_blend)
    p = sp.add_parser("check", help="coverage, seams, scale, keystone and reconstruction"); common(p)
    p.add_argument("--outputs-dir", help="folder holding output_<id>.png from warp, for the reconstruction")
    p.add_argument("--sample-step", type=int, default=4, help="content pixels between check samples")
    p.add_argument("--recon-tolerance", type=float, default=0.02, help="99th-percentile linear error allowed")
    p.set_defaults(fn=cmd_check)
    p = sp.add_parser("viewzones", help="visual angle and off-axis angle of elements from viewing positions"); common(p)
    p.set_defaults(fn=cmd_viewzones)
    p = sp.add_parser("offaxis", help="off-axis frustum for a tracked eye and a physical screen"); common(p)
    p.add_argument("--surface", required=True); p.add_argument("--near", type=float, default=0.1)
    p.add_argument("--far", type=float, default=1000.0); p.add_argument("--filmback-mm", type=float, default=36.0)
    p.set_defaults(fn=cmd_offaxis)
    args = ap.parse_args()
    if args.self_test:
        cc.emit(self_test())
        return 0
    if not args.cmd:
        ap.error("choose a subcommand or --self-test")
    sources = (args.venue,) if hasattr(args, "venue") else ()
    return cc.run_cli(args.fn, args, sources)


if __name__ == "__main__":
    sys.exit(main())
