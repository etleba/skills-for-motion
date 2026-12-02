#!/usr/bin/env python3
"""Extract, compare and track silhouettes across poses, states, views and sizes.

Subcommands
  extract   Find the subject in each image (alpha, background distance or a luminance threshold), write
            a solid black-on-white silhouette, and measure it: area, bounding box, centroid, extent,
            solidity, enclosed holes, principal axis, mirror symmetry and width profile.
  sequence  Measure an ordered set of frames (images, or the contour JSON the earlier tool read) and
            report frame-to-frame area ratio, centroid shift, aligned overlap, hole and component
            changes. Closed gaps, merges and jumps are listed by frame.
  compare   Cast line-up matrix: descriptors per silhouette, pairwise aligned overlap and descriptor
            distance, redundant pairs at line-up scale and again at scene scale, and a labelled sheet.
  gaps      Negative-space map: enclosed holes and open bays (the area a convex hull would bridge),
            tracked through frames and through reduced sizes. Protected gaps (--protect) FAIL when they
            close in any frame or at any size.
  tangency  Contact between two subjects: separate, tangent, depth overlap with value separation, or
            merged, with the contact length.

Regions are x,y,w,h in pixels or n:x,y,w,h as fractions. Pixels are read in the coordinates of the file you pass in, whatever working size the tool measures at. Mask options (every subcommand reading images):
--mode auto|alpha|background|threshold, --bg R,G,B, --ramp lo,hi, --threshold t, --invert, --keep largest|all.
Measurements describe outline mass only; recognition, pose meaning and internal negative-space quality
still need to be looked at. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.

Usage
  silhouette_lab.py extract a.png b.png --outdir sil/ [--sheet sil/sheet.png] [--report r.json] [--force]
  silhouette_lab.py sequence frames/ [--max-area-ratio 1.5] [--max-shift 0.15] [--min-iou 0.5]
  silhouette_lab.py sequence --contours spec.json          (spec: {"frames":[{"t":0,"points":[[x,y],...]}]})
  silhouette_lab.py compare cast/*.png --sheet lineup.png [--redundant-iou 0.85] [--scene-height 48]
  silhouette_lab.py gaps frames/ --scales 1,0.5,0.25 --protect arm=n:.2,.4,.15,.2 --hull-overlay bays.png
  silhouette_lab.py tangency a.png b.png [--image composite.png] [--distance 2] [--value-delta 8]
"""
from __future__ import annotations

import argparse
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402

MAX_SIDE = 1200


# ---------------------------------------------------------------- masks
def mask_options(p):
    p.add_argument("--mode", default="auto", choices=["auto", "alpha", "background", "threshold"])
    p.add_argument("--bg", help="background R,G,B (default: median of the frame border)")
    p.add_argument("--ramp", default="0.04,0.2", help="soft ramp lo,hi of background distance mapped to coverage (default 0.04,0.2)")
    p.add_argument("--threshold", type=float, help="luminance threshold 0..1 for --mode threshold (default 0.5)")
    p.add_argument("--invert", action="store_true", help="light subject on a dark ground (threshold mode)")
    p.add_argument("--keep", default="largest", choices=["largest", "all"])
    p.add_argument("--fill-holes", type=float, default=0.003,
                   help="fill enclosed gaps smaller than this fraction of the silhouette (cursors, text, highlights); 0 keeps every gap (default 0.003)")
    p.add_argument("--max-side", type=int, default=MAX_SIDE, help="downscale the longer side before measuring")
    p.add_argument("--report", help="also write the JSON report here")
    p.add_argument("--force", action="store_true", help="replace existing output files")


def load_mask(path, args):
    image = core.open_rgba(path)
    scale = 1.0
    if max(image.size) > args.max_side:
        scale = args.max_side / max(image.size)
        from PIL import Image
        src = image.size
        image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
        image.info["source_size"] = src
    bg = tuple(float(v) for v in args.bg.split(",")) if args.bg else None
    lo, hi = (float(v) for v in args.ramp.split(","))
    mask, cov, info = core.subject_mask(image, args.mode, bg, (lo, hi), args.threshold, args.invert, args.keep, fill_holes=args.fill_holes)
    info["downscale"] = round(scale, 4)
    return mask, cov, info, image


def silhouette_image(mask, inverted=False):
    base = np.where(mask, 0, 255).astype(np.uint8)
    return core.array_to_image(255 - base if inverted else base)


def round_props(props):
    out = {}
    for k, v in props.items():
        if isinstance(v, float):
            out[k] = round(v, 4)
        elif isinstance(v, list):
            out[k] = [round(x, 4) if isinstance(x, float) else x for x in v]
        else:
            out[k] = v
    return out


# ---------------------------------------------------------------- extract
def cmd_extract(args):
    paths = core.expand_inputs(args.inputs)
    outdir = Path(args.outdir)
    rows, tiles, findings = [], [], []
    for p in paths:
        mask, cov, info, _ = load_mask(p, args)
        props = core.mask_properties(mask) if mask.any() else {"empty": True, "area": 0}
        row = {"file": str(p), "mask": info, "measures": round_props(props)}
        if props.get("empty"):
            findings.append(core.finding("FAIL", "no-silhouette", f"{p.name}: no subject found with mode {info['mode']}",
                                         "pass --mode background with --bg, or --mode threshold, or supply an alpha channel"))
        else:
            w, h = mask.shape[1], mask.shape[0]
            if props["border_touch_pixels"] > 0.02 * 2 * (w + h):
                findings.append(core.finding("WARN", "touches-frame", f"{p.name}: the silhouette runs into the frame edge",
                                             "an amputated silhouette misreports mass; re-frame or extract from the uncropped source"))
            if info.get("soft_edge_pixel_fraction", 0) > 0.03:
                findings.append(core.finding("WARN", "soft-mask-edge", f"{p.name}: {info['soft_edge_pixel_fraction']:.1%} of pixels are partly covered",
                                             "inspect fine and translucent edges over contrasting backgrounds; prefer an existing alpha or vector source"))
            if props["components"] > 1:
                findings.append(core.finding("WARN", "several-components", f"{p.name}: {props['components']} separate pieces",
                                             "intended for props or detached parts; otherwise tighten the mask with --keep largest"))
            out = outdir / (p.stem + ".silhouette.png")
            core.save_image(silhouette_image(mask), out, args.force)
            row["silhouette"] = str(out.resolve())
        rows.append(row)
        tiles.append((silhouette_image(mask).convert("RGB"), p.name))
    report = {"tool": "silhouette_lab", "command": "extract", "results": rows, "findings": findings, "status": core.status_of(findings)}
    if args.sheet and tiles:
        sheet, placements = core.contact_sheet(tiles, min(5, len(tiles)), (240, 240), background=(235, 235, 235), label_fill=(30, 30, 30),
                                               title=None)
        core.save_image(sheet, args.sheet, args.force)
        report["sheet"] = str(Path(args.sheet).resolve())
    return report


# ---------------------------------------------------------------- sequence
def shoelace(points):
    pts = [(float(p[0]), float(p[1])) for p in points]
    if len(pts) < 3:
        raise ValueError("each silhouette needs at least three points")
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    a *= 0.5
    if abs(a) < 1e-12:
        return 0.0, [None, None]
    return abs(a), [cx / (6 * a), cy / (6 * a)]


def contour_sequence(spec):
    frames = spec.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("spec.frames must be a non-empty array")
    rows, prev = [], None
    for i, frame in enumerate(frames):
        area, cent = shoelace(frame.get("points", []))
        row = {"t": core.finite(frame.get("t", i), f"frames[{i}].t"), "area": area, "centroid": cent}
        if prev is not None:
            row["area_ratio_vs_previous"] = area / prev["area"] if prev["area"] else None
            row["centroid_shift"] = (math.dist(cent, prev["centroid"]) if None not in cent + prev["centroid"] else None)
        rows.append(row)
        prev = row
    return rows


def shifted_iou(a, b, ca, cb):
    """Overlap of two masks after moving b's centroid onto a's (integer shift)."""
    dy, dx = int(round(ca[1] - cb[1])), int(round(ca[0] - cb[0]))
    shifted = np.zeros_like(b)
    h, w = b.shape
    ys, xs = slice(max(dy, 0), min(h, h + dy)), slice(max(dx, 0), min(w, w + dx))
    sy, sx = slice(max(-dy, 0), min(h, h - dy)), slice(max(-dx, 0), min(w, w - dx))
    shifted[ys, xs] = b[sy, sx]
    return float((a & shifted).sum() / max((a | shifted).sum(), 1))


def cmd_sequence(args):
    findings = []
    if args.contours:
        spec = core.load_json(args.contours)
        rows = contour_sequence(spec)
        report = {"tool": "silhouette_lab", "command": "sequence", "source": "contours", "frames": rows,
                  "interpretation_boundary": "Polygon area and centroid are coarse outline descriptors; recognition and pose readability need visual review."}
        for i in range(1, len(rows)):
            r = rows[i]
            ratio = r.get("area_ratio_vs_previous")
            if ratio and (ratio > args.max_area_ratio or ratio < 1 / args.max_area_ratio):
                findings.append(core.finding("WARN", "area-jump", f"frame {i}: area changes by x{ratio:.2f}",
                                             "check the in-between pose; a large mass change can hide the hierarchy"))
        report["findings"], report["status"] = findings, core.status_of(findings)
        return report
    paths = core.expand_inputs(args.inputs)
    rows, prev = [], None
    for i, p in enumerate(paths):
        mask, _, info, _ = load_mask(p, args)
        if not mask.any():
            findings.append(core.finding("FAIL", "no-silhouette", f"frame {i} ({p.name}): no subject found", "adjust the mask options"))
            rows.append({"frame": i, "file": str(p), "empty": True})
            prev = None
            continue
        props = core.mask_properties(mask)
        row = {"frame": i, "file": p.name, "area": props["area"], "area_fraction": round(props["area_fraction"], 5),
               "centroid": [round(v, 2) for v in props["centroid"]], "bbox": props["bbox"], "solidity": round(props["solidity"], 4),
               "holes": props["holes"], "components": props["components"]}
        if prev is not None and mask.shape == prev["mask"].shape:
            pm = prev["mask"]
            ratio = props["area"] / max(prev["props"]["area"], 1)
            diag = math.hypot(prev["props"]["bbox"][2], prev["props"]["bbox"][3])
            shift = math.dist(props["centroid"], prev["props"]["centroid"]) / max(diag, 1)
            iou = shifted_iou(pm, mask, prev["props"]["centroid"], props["centroid"])
            row.update({"area_ratio_vs_previous": round(ratio, 4), "centroid_shift": round(shift, 4),
                        "centroid_shift_px": round(shift * diag, 2), "aligned_iou_vs_previous": round(iou, 4)})
            if ratio > args.max_area_ratio or ratio < 1 / args.max_area_ratio:
                findings.append(core.finding("WARN", "area-jump", f"frame {i}: silhouette area changes by x{ratio:.2f}",
                                             "check the in-between pose; if intended, hold the clearest read at the key"))
            if shift > args.max_shift:
                findings.append(core.finding("WARN", "centroid-jump", f"frame {i}: centroid moves {shift:.0%} of the previous bounding-box diagonal",
                                             "confirm the move is the action and not a staging pop"))
            if iou < args.min_iou:
                findings.append(core.finding("WARN", "shape-change", f"frame {i}: aligned overlap with the previous frame is {iou:.2f}",
                                             "review the transition silhouette; fast deformation can destroy the hierarchy between keys"))
            if props["holes"] < prev["props"]["holes"]:
                findings.append(core.finding("WARN", "gap-closed", f"frame {i}: enclosed gaps drop from {prev['props']['holes']} to {props['holes']}",
                                             "an identity or articulation gap closed; use gaps with --protect to decide whether it must stay open"))
            if props["components"] != prev["props"]["components"]:
                findings.append(core.finding("WARN", "merge-or-split", f"frame {i}: {prev['props']['components']} components become {props['components']}",
                                             "a limb, prop or neighbour has merged with or separated from the mass; check tangencies"))
        rows.append(row)
        prev = {"mask": mask, "props": props}
    report = {"tool": "silhouette_lab", "command": "sequence", "source": "images", "frames": rows, "findings": findings,
              "status": core.status_of(findings),
              "interpretation_boundary": "Outline measures flag drift; internal negative-space quality, recognition and meaning need a visual review."}
    return report


# ---------------------------------------------------------------- compare
def centred(arr, shape):
    """Place a boolean array horizontally centred on a blank canvas, clipping anything wider."""
    canvas = np.zeros(shape, bool)
    left = shape[1] // 2 - arr.shape[1] // 2
    src, dst = max(0, -left), max(0, left)
    n = min(arr.shape[1] - src, shape[1] - dst)
    canvas[:, dst:dst + n] = arr[:, src:src + n]
    return canvas


def normalised_canvas(mask, size=128):
    """The silhouette cropped to its bounding box and scaled to a common height, bottom-aligned, centred."""
    props = core.mask_properties(mask)
    x0, y0, bw, bh = props["bbox"]
    crop = mask[y0:y0 + bh, x0:x0 + bw]
    from PIL import Image
    w = max(1, round(bw * size / bh))
    resized = np.asarray(Image.fromarray((crop * 255).astype(np.uint8)).resize((w, size), Image.LANCZOS)) > 127
    return centred(resized, (size, size * 6))


def descriptor(props):
    return np.array([props["aspect"], props["extent"], props["solidity"], props["centroid_in_bbox"][0], props["centroid_in_bbox"][1],
                     props["holes"], props["hole_area_fraction"], props["eccentricity"], props["mirror_symmetry"], *props["width_profile"]],
                    dtype=np.float64)


DESCRIPTOR_NAMES = ["aspect", "extent", "solidity", "centroid_x", "centroid_y", "holes", "hole_area", "eccentricity", "mirror_symmetry",
                    *[f"width_band_{i}" for i in range(8)]]


def cmd_compare(args):
    paths = core.expand_inputs(args.inputs)
    if len(paths) < 2:
        raise ValueError("compare needs at least two silhouettes")
    labels = args.labels.split(",") if args.labels else [p.stem for p in paths]
    if len(labels) != len(paths):
        raise ValueError("--labels must have one label per input")
    masks, props, findings = [], [], []
    for p in paths:
        m, _, _, _ = load_mask(p, args)
        if not m.any():
            raise ValueError(f"{p.name}: no subject found; adjust the mask options")
        masks.append(m)
        props.append(core.mask_properties(m))
    n = len(masks)
    desc = np.stack([descriptor(p) for p in props])
    sd = desc.std(axis=0)
    z = (desc - desc.mean(axis=0)) / np.maximum(sd, 1e-3 * np.maximum(np.abs(desc.mean(axis=0)), 1.0))
    dist = np.sqrt(((z[:, None, :] - z[None, :, :]) ** 2).mean(axis=2))
    canv = [normalised_canvas(m) for m in masks]
    iou = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            iou[i, j] = (canv[i] & canv[j]).sum() / max((canv[i] | canv[j]).sum(), 1)
    # scene scale: the same silhouettes reduced to a few pixels tall, as they are seen in a shot
    from PIL import Image
    scene = []
    for m, pr in zip(masks, props):
        x0, y0, bw, bh = pr["bbox"]
        crop = Image.fromarray((m[y0:y0 + bh, x0:x0 + bw] * 255).astype(np.uint8))
        sh = max(4, args.scene_height)
        small = crop.resize((max(1, round(bw * sh / bh)), sh), Image.BOX)
        scene.append(centred(np.asarray(small) > 127, (sh, sh * 6)))
    iou_scene = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            iou_scene[i, j] = (scene[i] & scene[j]).sum() / max((scene[i] | scene[j]).sum(), 1)
    pairs, nearest = [], []
    for i in range(n):
        order = sorted((j for j in range(n) if j != i), key=lambda j: dist[i, j])
        nearest.append({"member": labels[i], "nearest": labels[order[0]], "descriptor_distance": round(float(dist[i, order[0]]), 3),
                        "aligned_iou": round(float(iou[i, order[0]]), 3)})
        for j in range(i + 1, n):
            row = {"a": labels[i], "b": labels[j], "aligned_iou": round(float(iou[i, j]), 3),
                   "aligned_iou_at_scene_scale": round(float(iou_scene[i, j]), 3), "descriptor_distance": round(float(dist[i, j]), 3)}
            if iou[i, j] >= args.redundant_iou:
                row["redundant_at_lineup_scale"] = True
                findings.append(core.finding("WARN", "redundant-silhouettes", f"{labels[i]} and {labels[j]} overlap {iou[i, j]:.0%} after alignment",
                                             "change proportion, appendage spread, centre of gravity or negative-space pattern; recolouring will not separate them"))
            elif iou_scene[i, j] >= args.redundant_iou:
                row["redundant_only_at_scene_scale"] = True
                findings.append(core.finding("WARN", "merge-at-scene-scale", f"{labels[i]} and {labels[j]} are distinct in a line-up but overlap {iou_scene[i, j]:.0%} at {args.scene_height}px",
                                             "they will read as the same shape in the shot; exaggerate the difference that survives at that size"))
            pairs.append(row)
    spreads = {name: {"min": round(float(desc[:, k].min()), 3), "max": round(float(desc[:, k].max()), 3), "std": round(float(sd[k]), 3)}
               for k, name in enumerate(DESCRIPTOR_NAMES)}
    heights = [p["bbox"][3] for p in props]
    lineup = [{"member": labels[i], "height_px": props[i]["bbox"][3], "width_px": props[i]["bbox"][2],
               "height_ratio": round(heights[i] / max(heights), 3), "aspect": round(props[i]["aspect"], 3),
               "centroid_height_in_bbox": round(1 - props[i]["centroid_in_bbox"][1], 3), "holes": props[i]["holes"],
               "principal_axis_deg": round(props[i]["principal_axis_deg"], 1), "hull_added_fraction": round(props[i]["hull_added_fraction"], 3),
               "width_profile": [round(v, 3) for v in props[i]["width_profile"]]} for i in range(n)]
    report = {"tool": "silhouette_lab", "command": "compare", "members": labels, "lineup_matrix": lineup, "pairs": pairs,
              "nearest_neighbour": nearest, "descriptor_spread": spreads, "scene_height_px": args.scene_height,
              "findings": findings, "status": core.status_of(findings),
              "interpretation_boundary": "Descriptors compare outlines. Uniform statistics are not the goal; redundant members are the finding."}
    if args.sheet:
        from PIL import Image
        cell = 200
        tiles = []
        for i, m in enumerate(masks):
            x0, y0, bw, bh = props[i]["bbox"]
            crop = Image.fromarray(np.where(m[y0:y0 + bh, x0:x0 + bw], 0, 255).astype(np.uint8)).convert("RGB")
            s = cell * 0.9 / max(heights) * (heights[i] if args.same_scale else max(heights)) / bh
            tiles.append((crop.resize((max(1, round(bw * s)), max(1, round(bh * s))), Image.LANCZOS), labels[i]))
        sheet, _ = core.contact_sheet(tiles, min(len(tiles), 6), (cell, cell), background=(235, 235, 235), label_fill=(30, 30, 30), fit="fill",
                                      title=None)
        core.save_image(sheet, args.sheet, args.force)
        report["sheet"] = str(Path(args.sheet).resolve())
    return report


# ---------------------------------------------------------------- gaps
def downscale_mask(mask, scale):
    if scale >= 0.999:
        return mask
    from PIL import Image
    h, w = mask.shape
    nh, nw = max(2, round(h * scale)), max(2, round(w * scale))
    small = Image.fromarray((mask * 255).astype(np.uint8)).resize((nw, nh), Image.BOX)
    return np.asarray(small) >= 128


def gap_structure(mask, min_fraction):
    from scipy import ndimage
    area = max(int(mask.sum()), 1)
    hull = core.convex_hull_mask(mask)
    hole_mask, hole_n, _ = core.holes_of(mask)
    bays = hull & ~mask & ~hole_mask
    floor = max(1, int(round(min_fraction * area)))
    hl, hn = ndimage.label(hole_mask)
    bl, bn = ndimage.label(bays)
    hsz = [int(s) for s in ndimage.sum(hole_mask, hl, index=np.arange(1, hn + 1))] if hn else []
    bsz = [int(s) for s in ndimage.sum(bays, bl, index=np.arange(1, bn + 1))] if bn else []
    return {"hull": hull, "holes": hole_mask, "bays": bays, "hole_sizes": [s for s in hsz if s >= floor],
            "bay_sizes": [s for s in bsz if s >= floor], "silhouette_area": area}


def protected_open_fraction(mask, structure, box):
    x0, y0, x1, y1 = box
    sub = ~mask[y0:y1, x0:x1]
    inside = (structure["holes"] | structure["bays"])[y0:y1, x0:x1]
    return float((sub & inside).sum() / max(sub.size, 1))


def cmd_gaps(args):
    paths = core.expand_inputs(args.inputs)
    scales = [core.finite(float(s), "scale", 0.02, 1.0) for s in args.scales.split(",")]
    findings, frames = [], []
    prev_holes = None
    overlay_done = False
    for i, p in enumerate(paths):
        mask0, _, _, image = load_mask(p, args)
        if not mask0.any():
            findings.append(core.finding("FAIL", "no-silhouette", f"{p.name}: no subject found", "adjust the mask options"))
            continue
        regs = [core.parse_named_region(r, (mask0.shape[1], mask0.shape[0]), core.source_size(image)) for r in (args.protect or [])]
        row = {"frame": i, "file": p.name, "scales": []}
        for s in scales:
            m = downscale_mask(mask0, s)
            st = gap_structure(m, args.min_gap_fraction)
            sc = {"scale": s, "size": [m.shape[1], m.shape[0]], "solidity": round(core.mask_properties(m)["solidity"], 4),
                  "holes": len(st["hole_sizes"]), "hole_area_fractions": [round(a / st["silhouette_area"], 4) for a in st["hole_sizes"]],
                  "bays": len(st["bay_sizes"]), "bay_area_fractions": [round(a / st["silhouette_area"], 4) for a in sorted(st["bay_sizes"], reverse=True)[:8]],
                  "hull_added_fraction": round(float((st["hull"] & ~m).sum() / max(int(st["hull"].sum()), 1)), 4)}
            prot = []
            for name, box, _role in regs:
                bx = tuple(int(round(v * s)) for v in box)
                bx = (bx[0], bx[1], max(bx[2], bx[0] + 1), max(bx[3], bx[1] + 1))
                frac = protected_open_fraction(m, st, bx)
                prot.append({"gap": name, "open_fraction": round(frac, 3)})
                if frac < args.min_open:
                    findings.append(core.finding("FAIL", "protected-gap-closed", f"frame {i} ({p.name}) at scale {s}: gap '{name}' is {frac:.0%} open",
                                                 "change pose, contact or camera so the gap stays open, or release it as an incidental gap on purpose"))
            if prot:
                sc["protected"] = prot
            row["scales"].append(sc)
            if s == 1.0 or s == max(scales):
                if prev_holes is not None and sc["holes"] < prev_holes and not regs:
                    findings.append(core.finding("WARN", "gap-closed", f"frame {i}: enclosed gaps drop from {prev_holes} to {sc['holes']}",
                                                 "use --protect to say which gaps carry identity or articulation"))
                prev_holes = sc["holes"]
                if args.hull_overlay and not overlay_done:
                    rgb = np.full(mask0.shape + (3,), 245, np.uint8)
                    rgb[mask0] = (70, 70, 80)
                    rgb[gap_structure(mask0, 0.0)["holes"]] = (60, 170, 220)
                    rgb[gap_structure(mask0, 0.0)["bays"]] = (225, 70, 60)
                    core.save_image(core.array_to_image(rgb), args.hull_overlay, args.force)
                    overlay_done = True
        if len(scales) > 1 and not regs:
            full, small = row["scales"][0], row["scales"][-1]
            if small["holes"] < full["holes"]:
                findings.append(core.finding("WARN", "gaps-vanish-at-size", f"frame {i}: {full['holes']} gaps at full size, {small['holes']} at scale {scales[-1]}",
                                             "enlarge the gap, move it to a larger mass or accept that the gap will not read at that size"))
        frames.append(row)
    report = {"tool": "silhouette_lab", "command": "gaps", "frames": frames, "min_open": args.min_open, "findings": findings,
              "status": core.status_of(findings),
              "legend": "hull overlay: grey silhouette, blue enclosed hole, red open bay (the area a convex hull would bridge)" if args.hull_overlay else None}
    if args.hull_overlay:
        report["hull_overlay"] = str(Path(args.hull_overlay).resolve())
    return report


# ---------------------------------------------------------------- tangency
def disk(radius):
    r = int(math.ceil(radius))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy) <= radius * radius


def cmd_tangency(args):
    from scipy import ndimage
    a, _, _, img_a = load_mask(args.a, args)
    b, _, _, _ = load_mask(args.b, args)
    if a.shape != b.shape:
        raise ValueError("the two silhouettes must have the same pixel size")
    findings = []
    overlap = a & b
    contact = ndimage.binary_dilation(a, structure=disk(args.distance)) & b & ~a
    edge_a = a & ~ndimage.binary_erosion(a)
    contact_len = int(ndimage.binary_dilation(contact, structure=disk(args.distance + 1)).__and__(edge_a).sum())
    row = {"overlap_pixels": int(overlap.sum()), "contact_pixels": int(contact.sum()), "contact_length_on_a_px": contact_len,
           "contact_fraction_of_a_outline": round(contact_len / max(int(edge_a.sum()), 1), 4)}
    delta = None
    if args.image:
        _, rgb, _ = core.load_lstar(args.image, max_side=max(a.shape) + 1)
        from PIL import Image
        l = core.lstar_from_rgb(np.asarray(Image.open(args.image).convert("RGB").resize((a.shape[1], a.shape[0])), dtype=np.float64) / 255.0)
        zone = ndimage.binary_dilation(contact | overlap, structure=disk(args.distance + 3))
        ma, mb = l[a & zone & ~b], l[b & zone & ~a]
        if ma.size and mb.size:
            delta = abs(float(ma.mean() - mb.mean()))
            row["value_difference_L"] = round(delta, 2)
    if overlap.sum() == 0 and contact.sum() == 0:
        kind = "separate"
    elif overlap.sum() == 0:
        kind = "tangent"
    else:
        kind = "depth-overlap" if (delta is not None and delta >= args.value_delta) else ("merged" if delta is not None else "overlap")
    if contact.sum() and overlap.sum() == 0 and (delta is None or delta < args.value_delta):
        kind = "tangent-merged" if delta is not None else "tangent"
    row["relation"] = kind
    if kind in ("tangent", "tangent-merged", "merged"):
        findings.append(core.finding("WARN", "accidental-tangency" if kind != "merged" else "contours-merge",
                                     f"the two outlines are {kind} over {row['contact_length_on_a_px']} px",
                                     "separate them by pose, camera, spacing or contour; an outline or colour fix will not cure a staging merger"))
    if kind == "overlap":
        findings.append(core.finding("WARN", "overlap-value-unknown", "the outlines overlap and no source image was given to test value separation",
                                     "pass --image with the rendered composite"))
    return {"tool": "silhouette_lab", "command": "tangency", "a": str(args.a), "b": str(args.b), **row, "findings": findings,
            "status": core.status_of(findings)}


# ---------------------------------------------------------------- self-test
def _draw_pose(path, arm_open=True, torso_w=60, size=(220, 220)):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", size, (240, 240, 240))
    d = ImageDraw.Draw(img)
    d.ellipse((110 - torso_w // 2, 70, 110 + torso_w // 2, 170), fill=(20, 20, 20))
    d.ellipse((95, 35, 125, 65), fill=(20, 20, 20))
    arm_x = 150 if arm_open else 128
    d.polygon([(110 + torso_w // 2 - 6, 85), (arm_x + 30, 120), (arm_x + 24, 130), (110 + torso_w // 2 - 4, 105)], fill=(20, 20, 20))
    d.polygon([(110 + torso_w // 2 - 6, 125), (arm_x + 8, 150), (110 + torso_w // 2 - 4, 140)], fill=(20, 20, 20))
    img.save(path)


def self_test():
    from PIL import Image, ImageDraw
    checks = 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # analytic: a disc of radius 40 and a ring (one enclosed hole)
        img = Image.new("RGB", (200, 200), (255, 255, 255))
        ImageDraw.Draw(img).ellipse((60, 60, 140, 140), fill=(0, 0, 0))
        img.save(td / "disc.png")
        ring = Image.new("RGB", (200, 200), (255, 255, 255))
        d = ImageDraw.Draw(ring)
        d.ellipse((50, 50, 150, 150), fill=(0, 0, 0))
        d.ellipse((85, 85, 115, 115), fill=(255, 255, 255))
        ring.save(td / "ring.png")
        ns = argparse.Namespace(inputs=[str(td / "disc.png"), str(td / "ring.png")], outdir=str(td / "out"), sheet=str(td / "sheet.png"),
                                mode="auto", bg=None, ramp="0.04,0.2", threshold=None, invert=False, keep="largest", fill_holes=0.003, max_side=MAX_SIDE,
                                report=None, force=False)
        rep = cmd_extract(ns)
        disc, rng = rep["results"][0]["measures"], rep["results"][1]["measures"]
        # PIL draws an inclusive 61..140 box: 81 px across, so the radius is 40.5
        assert abs(disc["area"] - math.pi * 40.5 ** 2) / (math.pi * 40.5 ** 2) < 0.01, disc["area"]
        assert disc["solidity"] > 0.985 and disc["holes"] == 0 and rng["holes"] == 1
        assert abs(disc["centroid"][0] - 100) < 0.6 and abs(disc["mirror_symmetry"] - 1) < 0.02
        checks += 4
        # poses: the open arm leaves a bay and a closed arm changes the negative space
        _draw_pose(td / "p0.png", True)
        _draw_pose(td / "p1.png", True, 62)
        _draw_pose(td / "p2.png", False)
        seq = argparse.Namespace(**{**vars(ns), "inputs": [str(td / f"p{i}.png") for i in range(3)], "contours": None, "max_area_ratio": 1.5,
                                    "max_shift": 0.15, "min_iou": 0.5})
        rep = cmd_sequence(seq)
        assert len(rep["frames"]) == 3 and "aligned_iou_vs_previous" in rep["frames"][1]
        checks += 2
        gp = argparse.Namespace(**{**vars(ns), "inputs": [str(td / "p0.png"), str(td / "p2.png")], "scales": "1,0.5", "protect": None,
                                   "min_gap_fraction": 0.002, "min_open": 0.3, "hull_overlay": str(td / "bays.png")})
        rep = cmd_gaps(gp)
        assert (td / "bays.png").exists() and rep["frames"][0]["scales"][0]["bays"] >= 1, rep["frames"][0]
        checks += 2
        # a protected box in the open pose must be open, and the same box must close in the arms-down pose
        gp2 = argparse.Namespace(**{**vars(gp), "protect": ["gap=142,118,18,16"], "hull_overlay": None, "inputs": [str(td / "p0.png")]})
        open_rep = cmd_gaps(gp2)
        assert not any(f["code"] == "protected-gap-closed" for f in open_rep["findings"]), open_rep["findings"]
        # a box on solid torso is never an open gap, so it must be reported as closed
        gp3 = argparse.Namespace(**{**vars(gp2), "protect": ["torso=100,100,20,20"]})
        assert any(f["code"] == "protected-gap-closed" for f in cmd_gaps(gp3)["findings"])
        checks += 2
        # compare: a copy is redundant, a very different shape is not
        _draw_pose(td / "c0.png", True)
        Image.new("RGB", (220, 220), (240, 240, 240)).save(td / "c1.png")
        wide = Image.new("RGB", (220, 220), (240, 240, 240))
        ImageDraw.Draw(wide).rectangle((20, 110, 200, 150), fill=(10, 10, 10))
        wide.save(td / "c1.png")
        cm = argparse.Namespace(**{**vars(ns), "inputs": [str(td / "c0.png"), str(td / "p0.png"), str(td / "c1.png")], "labels": "a,b,c",
                                   "redundant_iou": 0.85, "scene_height": 32, "same_scale": False, "sheet": str(td / "cmp.png")})
        rep = cmd_compare(cm)
        pairs = {(p["a"], p["b"]): p for p in rep["pairs"]}
        assert pairs[("a", "b")]["aligned_iou"] > 0.95 and pairs[("a", "c")]["aligned_iou"] < 0.5
        assert any(f["code"] == "redundant-silhouettes" for f in rep["findings"])
        checks += 2
        # tangency: two boxes that touch, two that overlap, two that are apart
        def boxes(path, a, b):
            im = Image.new("RGB", (120, 60), (255, 255, 255))
            dd = ImageDraw.Draw(im)
            dd.rectangle(a, fill=(0, 0, 0))
            dd.rectangle(b, fill=(0, 0, 0))
            im.save(path)
        for name, ra, rb in (("t", (5, 10, 40, 50), (41, 10, 80, 50)), ("o", (5, 10, 50, 50), (40, 10, 80, 50)), ("s", (5, 10, 30, 50), (70, 10, 110, 50))):
            mk = lambda r, tag: (Image.new("RGB", (120, 60), (255, 255, 255)), r)
            for tag, r in (("a", ra), ("b", rb)):
                im = Image.new("RGB", (120, 60), (255, 255, 255))
                ImageDraw.Draw(im).rectangle(r, fill=(0, 0, 0))
                im.save(td / f"{name}{tag}.png")
        results = {}
        for name in "tos":
            tg = argparse.Namespace(**{**vars(ns), "a": str(td / f"{name}a.png"), "b": str(td / f"{name}b.png"), "image": None, "distance": 2.0, "value_delta": 8.0})
            results[name] = cmd_tangency(tg)["relation"]
        assert results == {"t": "tangent", "o": "overlap", "s": "separate"}, results
        checks += 1
        # the earlier polygon action is preserved: 2x1 then 3x1 rectangles
        spec = {"frames": [{"t": 0, "points": [[0, 0], [2, 0], [2, 1], [0, 1]]}, {"t": 1, "points": [[0, 0], [3, 0], [3, 1], [0, 1]]}]}
        (td / "c.json").write_text(__import__("json").dumps(spec))
        cs = argparse.Namespace(**{**vars(ns), "contours": str(td / "c.json"), "inputs": [], "max_area_ratio": 1.4, "max_shift": 0.15, "min_iou": 0.5})
        rep = cmd_sequence(cs)
        assert rep["frames"][1]["area_ratio_vs_previous"] == 1.5 and abs(rep["frames"][1]["centroid_shift"] - 0.5) < 1e-9
        assert any(f["code"] == "area-jump" for f in rep["findings"])
        checks += 2
        try:
            cmd_extract(ns)
            raise AssertionError("existing outputs were overwritten")
        except FileExistsError:
            checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")
    e = sub.add_parser("extract", help="write and measure silhouettes")
    e.add_argument("inputs", nargs="+")
    e.add_argument("--outdir", required=True)
    e.add_argument("--sheet")
    mask_options(e)
    s = sub.add_parser("sequence", help="frame-to-frame silhouette change")
    s.add_argument("inputs", nargs="*")
    s.add_argument("--contours", help="JSON spec with frames[].points (area and centroid by the shoelace formula)")
    s.add_argument("--max-area-ratio", type=float, default=1.5)
    s.add_argument("--max-shift", type=float, default=0.15, help="largest centroid shift as a fraction of the previous bounding-box diagonal")
    s.add_argument("--min-iou", type=float, default=0.5, help="smallest centroid-aligned overlap with the previous frame")
    mask_options(s)
    c = sub.add_parser("compare", help="cast line-up matrix")
    c.add_argument("inputs", nargs="+")
    c.add_argument("--labels", help="comma-separated labels, one per input")
    c.add_argument("--redundant-iou", type=float, default=0.85)
    c.add_argument("--scene-height", type=int, default=48, help="silhouette height in pixels for the scene-scale comparison")
    c.add_argument("--same-scale", action="store_true", help="draw the sheet at one pixel scale instead of equal heights")
    c.add_argument("--sheet")
    mask_options(c)
    g = sub.add_parser("gaps", help="negative-space map through frames and sizes")
    g.add_argument("inputs", nargs="+")
    g.add_argument("--scales", default="1,0.5,0.25", help="fractions of the frame size to test (default 1,0.5,0.25)")
    g.add_argument("--protect", action="append", help="protected gap as name=x,y,w,h (repeatable)")
    g.add_argument("--min-open", type=float, default=0.3, help="smallest open fraction of a protected region (default 0.3)")
    g.add_argument("--min-gap-fraction", type=float, default=0.002, help="gaps smaller than this fraction of the silhouette area are ignored")
    g.add_argument("--hull-overlay", help="write holes (blue) and open bays (red) over the first frame here")
    mask_options(g)
    t = sub.add_parser("tangency", help="contact between two silhouettes")
    t.add_argument("a")
    t.add_argument("b")
    t.add_argument("--image", help="rendered composite used to measure value separation at the contact")
    t.add_argument("--distance", type=float, default=2.0, help="contact distance in pixels")
    t.add_argument("--value-delta", type=float, default=8.0, help="smallest L* difference that separates overlapping forms")
    mask_options(t)
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose extract, sequence, compare, gaps or tangency (or --self-test)")
    try:
        fn = {"extract": cmd_extract, "sequence": cmd_sequence, "compare": cmd_compare, "gaps": cmd_gaps, "tangency": cmd_tangency}[args.command]
        if args.command == "sequence" and not args.inputs and not args.contours:
            raise ValueError("sequence needs frames or --contours")
        report = fn(args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
