#!/usr/bin/env python3
"""Clean, measure and reshape masks: opening and closing, hole filling, connected regions (with identities held
across frames), ordered contours with their hierarchy, outlines from alpha, convex hulls, skeletons, topology-
safe thickening and hit-or-miss pattern search.

Subcommands:
  morph       erode, dilate, open, close, gradient, or `clean` (open then close for specks first, close then open
              for gaps first) with a disc, square, cross or diamond element of a given radius; binary or grey.
              Reports specks removed, gaps filled and thin parts lost.
  fill        fill enclosed background holes (holes are background regions not connected to the frame edge under
              the stated connectivity); --max-hole-area keeps larger holes such as letter counters; --keep marks
              holes that must stay open.
  components  label regions under 4- or 8-connectivity, measure area, box, centroid, perimeter and holes, keep by
              area or count; with --frames, carry identities across frames by greatest overlap (IoU).
  contours    ordered boundary points of every region and hole (Moore tracing), outer boundaries counter-
              clockwise and holes clockwise, the parent of each contour, optional Douglas-Peucker simplification,
              written as JSON and as an SVG path with even-odd filling.
  outline     an inner, outer or centred border of exact width from the matte, by Euclidean distance with a one-
              pixel anti-aliased ramp; written as a coverage mask or a coloured RGBA layer.
  hull        convex hull of each region or of the whole mask, rasterised, with the area it adds.
  skeleton    one-pixel centrelines: Zhang-Suen thinning, or distance-ordered topology-preserving thinning that
              keeps the local radius (a medial axis); optional pruning of spurs shorter than --prune pixels.
  thicken     grow regions ring by ring, adding only pixels whose addition keeps topology (no regions merge and no
              holes close), up to --radius rings.
  hitmiss     find a 3x3 neighbourhood pattern (endpoints, branch points, isolated pixels, corners, or a custom
              pattern of 1, 0 and x) in all rotations.

Usage:
  mask_morphology.py morph --mask m.png --out o.png --op erode|dilate|open|close|gradient|clean
      [--element disc|square|cross|diamond] [--radius 2] [--first specks|gaps] [--grey]
  mask_morphology.py fill --mask m.png --out o.png [--connectivity 4|8] [--max-hole-area 0] [--keep k.png]
  mask_morphology.py components --mask m.png [--connectivity 8] [--min-area 0] [--keep-largest N]
      [--out kept.png] [--labels labels.png] | --frames dir/ [--pattern "*.png"]
  mask_morphology.py contours --mask m.png --json c.json [--svg c.svg] [--simplify 0.75]
  mask_morphology.py outline --mask m.png --out o.png --width 4 [--side outer|inner|centred] [--colour "#ffffff"]
  mask_morphology.py hull --mask m.png --out o.png [--per-region]
  mask_morphology.py skeleton --mask m.png --out o.png [--method zhang|medial] [--prune 0] [--radius-out r.npy]
  mask_morphology.py thicken --mask m.png --out o.png --radius 3
  mask_morphology.py hitmiss --mask m.png --pattern endpoints|branches|isolated|corners|"1x0,111,x0x" [--out o.png]
  mask_morphology.py --self-test
Masks are read from alpha when present, otherwise luminance (--channel to choose) and thresholded at
--threshold (0.5) unless --grey. Foreground connectivity 8 pairs with background connectivity 4 and the
reverse; hole and contour results depend on that choice, so it is always reported.
Requires numpy, Pillow and scipy.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import (emit_json, finding, finite, list_frames, overall, parse_hex, read_image,  # noqa: E402
                      write_image, write_text)

TOOL = "mask_morphology"


# ---------------------------------------------------------------- loading and elements
def load_mask(path, channel="auto", threshold=0.5, grey=False):
    array, info = read_image(path)
    plane = cc.mask_from(array, channel)
    return (plane if grey else plane >= threshold), dict(info, path=str(path), channel=channel)


def save_mask(path, mask, force, sources):
    write_image(path, np.asarray(mask, dtype=np.float64)[..., None], bits=8, force=force, sources=sources)


def element(shape, radius):
    r = int(radius)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    if shape == "disc":
        return xx * xx + yy * yy <= r * r + r            # sqrt(r*r + r) is about r + 0.5: a pixel disc of radius r
    if shape == "square":
        return np.ones((2 * r + 1, 2 * r + 1), bool)
    if shape == "cross":
        return (xx == 0) | (yy == 0)
    if shape == "diamond":
        return np.abs(xx) + np.abs(yy) <= r
    raise ValueError("element must be disc, square, cross or diamond")


def structure(connectivity):
    if connectivity == 4:
        return np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
    if connectivity == 8:
        return np.ones((3, 3), bool)
    raise ValueError("connectivity must be 4 or 8")


# ---------------------------------------------------------------- morph
def morph_op(mask, op, se, grey=False):
    import scipy.ndimage as nd
    if grey:
        ero = lambda a: nd.grey_erosion(a, footprint=se, mode="nearest")  # noqa: E731
        dil = lambda a: nd.grey_dilation(a, footprint=se, mode="nearest")  # noqa: E731
    else:
        # Outside the frame counts as background for dilation and foreground for erosion, so shapes touching
        # the edge are not eaten from outside.
        ero = lambda a: nd.binary_erosion(a, structure=se, border_value=1)  # noqa: E731
        dil = lambda a: nd.binary_dilation(a, structure=se, border_value=0)  # noqa: E731
    if op == "erode":
        return ero(mask)
    if op == "dilate":
        return dil(mask)
    if op == "open":
        return dil(ero(mask))
    if op == "close":
        return ero(dil(mask))
    if op == "gradient":
        return dil(mask).astype(np.float64) - ero(mask).astype(np.float64) if grey else dil(mask) & ~ero(mask)
    raise ValueError("op must be erode, dilate, open, close, gradient or clean")


def cmd_morph(args):
    mask, info = load_mask(args.mask, args.channel, args.threshold, args.grey)
    se = element(args.element, args.radius)
    if args.op == "clean":
        order = ["open", "close"] if args.first == "specks" else ["close", "open"]
        out = morph_op(morph_op(mask, order[0], se, args.grey), order[1], se, args.grey)
    else:
        order = [args.op]
        out = morph_op(mask, args.op, se, args.grey)
    save_mask(args.out, out, args.force, [args.mask])
    report = {"tool": TOOL, "operation": "morph", "op": args.op, "order": order, "element": args.element,
              "radius": int(args.radius), "input": info, "output": str(args.out)}
    findings = []
    if not args.grey:
        import scipy.ndimage as nd
        removed, added = mask & ~out, out & ~mask
        report["pixels_removed"], report["pixels_added"] = int(removed.sum()), int(added.sum())
        report["regions_before"] = int(nd.label(mask, structure(8))[1])
        report["regions_after"] = int(nd.label(out, structure(8))[1])
        report["holes_before"] = count_holes(mask, 8)
        report["holes_after"] = count_holes(out, 8)
        # Thin parts: foreground lost although its region survived (not a whole speck).
        lab, _ = nd.label(mask, structure(8))
        survived = np.unique(lab[out & (lab > 0)])
        thin_loss = removed & np.isin(lab, survived)
        report["thin_parts_lost_px"] = int(thin_loss.sum())
        if thin_loss.sum() > 0.02 * max(mask.sum(), 1):
            findings.append(finding("WARN", "thin-parts-lost", "the operation removed thin parts of regions it kept "
                                    "(strokes, serifs, hair): use a smaller element, or protect those parts and clean "
                                    "only the background", pixels=int(thin_loss.sum())))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- holes and components
def holes_of(mask, fg_connectivity):
    """Background regions not connected to the frame edge, under the dual connectivity of the foreground."""
    import scipy.ndimage as nd
    bg_conn = 4 if fg_connectivity == 8 else 8
    lab, n = nd.label(~mask, structure(bg_conn))
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    hole_ids = [i for i in range(1, n + 1) if i not in set(edge.tolist())]
    return lab, hole_ids


def count_holes(mask, fg_connectivity):
    return len(holes_of(mask, fg_connectivity)[1])


def cmd_fill(args):
    import scipy.ndimage as nd
    mask, info = load_mask(args.mask, args.channel, args.threshold)
    lab, hole_ids = holes_of(mask, args.connectivity)
    keep = load_mask(args.keep, "auto", 0.5)[0] if args.keep else None
    max_area = int(args.max_hole_area)
    out = mask.copy()
    filled, kept = [], []
    areas = nd.sum(np.ones_like(lab), lab, hole_ids) if hole_ids else []
    boxes = nd.find_objects(lab)
    for hid, area in zip(hole_ids, areas):
        region = lab == hid
        sl = boxes[hid - 1]
        box = [int(sl[1].start), int(sl[0].start), int(sl[1].stop - sl[1].start), int(sl[0].stop - sl[0].start)]
        if (max_area and area > max_area) or (keep is not None and (keep & region).any()):
            kept.append({"area": int(area), "box": box})
            continue
        out |= region
        filled.append({"area": int(area), "box": box})
    save_mask(args.out, out, args.force, [args.mask, args.keep])
    return {"tool": TOOL, "operation": "fill", "input": info, "output": str(args.out),
            "foreground_connectivity": args.connectivity, "background_connectivity": 4 if args.connectivity == 8 else 8,
            "holes_found": len(hole_ids), "filled": filled[:200], "kept": kept[:200], "status": "PASS"}


def region_table(mask, connectivity):
    import scipy.ndimage as nd
    lab, n = nd.label(mask, structure(connectivity))
    rows = []
    boxes = nd.find_objects(lab)
    for i in range(1, n + 1):
        sl = boxes[i - 1]
        region = lab[sl] == i
        area = int(region.sum())
        ys, xs = np.nonzero(region)
        # Perimeter estimate: count exposed 4-neighbour edges of the region's pixels.
        padded = np.pad(region, 1)
        exposed = sum(int((padded[1:-1, 1:-1] & ~np.roll(padded, s, axis=a)[1:-1, 1:-1]).sum())
                      for a, s in ((0, 1), (0, -1), (1, 1), (1, -1)))
        rows.append({"label": i, "area": area,
                     "box": [int(sl[1].start), int(sl[0].start), int(sl[1].stop - sl[1].start), int(sl[0].stop - sl[0].start)],
                     "centroid": [round(float(xs.mean() + sl[1].start), 2), round(float(ys.mean() + sl[0].start), 2)],
                     "edge_perimeter_px": exposed,
                     "holes": count_holes(np.pad(region, 1), connectivity)})
    return lab, rows


def match_regions(prev_lab, prev_ids, lab, rows, next_id):
    """Carry identities by greatest overlap (intersection over union) with the previous frame's regions."""
    from scipy.optimize import linear_sum_assignment
    current = [r["label"] for r in rows]
    ids = {}
    if prev_lab is not None and current and prev_ids:
        prev_labels = list(prev_ids)
        iou = np.zeros((len(current), len(prev_labels)))
        for a, c in enumerate(current):
            cm = lab == c
            for b, p in enumerate(prev_labels):
                pm = prev_lab == p
                inter = np.logical_and(cm, pm).sum()
                if inter:
                    iou[a, b] = inter / np.logical_or(cm, pm).sum()
        rr, cols = linear_sum_assignment(-iou)
        for a, b in zip(rr, cols):
            if iou[a, b] > 0.05:
                ids[current[a]] = prev_ids[prev_labels[b]]
    for c in current:
        if c not in ids:
            ids[c] = next_id
            next_id += 1
    return ids, next_id


def label_preview(lab, ids=None):
    """Colour each label with a stable hue so regions can be told apart at a glance."""
    out = np.zeros(lab.shape + (3,))
    for label in np.unique(lab):
        if label == 0:
            continue
        key = ids.get(int(label), int(label)) if ids else int(label)
        rng = np.random.default_rng(key * 7919)
        out[lab == label] = 0.25 + 0.75 * rng.random(3)
    return out


def cmd_components(args):
    if args.frames:
        paths = list_frames(args.frames, args.pattern)
        prev_lab, prev_ids, next_id, frames = None, {}, 1, []
        for p in paths:
            mask, _ = load_mask(p, args.channel, args.threshold)
            lab, rows = region_table(mask, args.connectivity)
            rows = [r for r in rows if r["area"] >= args.min_area]
            ids, next_id = match_regions(prev_lab, prev_ids, lab, rows, next_id)
            for r in rows:
                r["id"] = ids[r["label"]]
            frames.append({"frame": p.name, "regions": [{k: r[k] for k in ("id", "area", "centroid", "box")} for r in rows]})
            prev_lab, prev_ids = lab, {r["label"]: r["id"] for r in rows}
        births = {}
        for i, f in enumerate(frames):
            for r in f["regions"]:
                births.setdefault(r["id"], i)
        return {"tool": TOOL, "operation": "components (sequence)", "frames": len(paths),
                "connectivity": args.connectivity, "identities": len(births), "per_frame": frames,
                "note": "identities follow the greatest overlap from frame to frame; check merges and splits by eye",
                "status": "PASS"}
    mask, info = load_mask(args.mask, args.channel, args.threshold)
    lab, rows = region_table(mask, args.connectivity)
    keep = [r for r in rows if r["area"] >= args.min_area]
    keep.sort(key=lambda r: -r["area"])
    if args.keep_largest:
        keep = keep[:args.keep_largest]
    kept_labels = [r["label"] for r in keep]
    if args.out:
        save_mask(args.out, np.isin(lab, kept_labels), args.force, [args.mask])
    if args.labels:
        write_image(args.labels, label_preview(np.where(np.isin(lab, kept_labels), lab, 0)), force=args.force,
                    sources=[args.mask])
    return {"tool": TOOL, "operation": "components", "input": info, "connectivity": args.connectivity,
            "regions_found": len(rows), "regions_kept": len(keep), "regions": keep[:500],
            "output": args.out, "labels": args.labels,
            "note": "label numbers are raster order in this frame only; use --frames for identities over time",
            "status": "PASS"}


# ---------------------------------------------------------------- contours (marching squares)
def marching_squares(plane, level, fg_connectivity=8):
    """Closed contours of plane >= level, with fg on the left of travel (outer boundaries counter-clockwise as
    seen on screen, holes clockwise). Crossings are linearly interpolated, so soft mattes give sub-pixel
    positions. Saddle cells join the foreground diagonals for 8-connectivity and the background ones for 4."""
    p = np.pad(np.asarray(plane, dtype=np.float64), 1, constant_values=min(float(np.min(plane)), level) - 1.0)
    inside = p >= level
    h, w = p.shape
    point = {}

    def edge_point(key):
        if key not in point:
            kind, y, x = key
            a, b = (p[y, x], p[y, x + 1]) if kind == "h" else (p[y, x], p[y + 1, x])
            # Keep the crossing strictly between the two corners so orientation tests never meet a corner.
            t = 0.5 if a == b else float(np.clip((level - a) / (b - a), 1e-6, 1 - 1e-6))
            point[key] = (x + t - 1.0, float(y) - 1.0) if kind == "h" else (float(x) - 1.0, y + t - 1.0)
        return key

    nxt = {}
    corners = lambda y, x: [(y, x), (y, x + 1), (y + 1, x + 1), (y + 1, x)]  # noqa: E731  tl, tr, br, bl
    case = (inside[:-1, :-1].astype(int) + 2 * inside[:-1, 1:] + 4 * inside[1:, 1:] + 8 * inside[1:, :-1])
    for y, x in np.argwhere((case > 0) & (case < 15)):
        y, x = int(y), int(x)
        c = [bool(inside[q]) for q in corners(y, x)]
        edges = {"top": ("h", y, x), "right": ("v", y, x + 1), "bottom": ("h", y + 1, x), "left": ("v", y, x)}
        crossing = [name for name, (i, j) in (("top", (0, 1)), ("right", (1, 2)), ("bottom", (2, 3)), ("left", (3, 0)))
                    if c[i] != c[j]]
        if len(crossing) == 4:
            diag_tl_br = c[0] and c[2]
            # 8-connected foreground joins its diagonal, so the background corners are cut off; 4-connected
            # foreground keeps the diagonal apart, so the foreground corners are cut off.
            cut_tr_bl = diag_tl_br if fg_connectivity == 8 else not diag_tl_br
            pairs = [("top", "right"), ("bottom", "left")] if cut_tr_bl else [("left", "top"), ("right", "bottom")]
        else:
            pairs = [tuple(crossing)]
        for a_name, b_name in pairs:
            ka, kb = edge_point(edges[a_name]), edge_point(edges[b_name])
            ax, ay = point[ka]
            bx, by = point[kb]
            # Orient so a foreground corner of this pair lies on the left (cross product < 0, y down).
            fg_corners = [corners(y, x)[i] for i in range(4) if c[i]]
            cx, cy = (fg_corners[0][1] - 1.0, fg_corners[0][0] - 1.0)
            if len(pairs) == 2:
                near = {("top", "right"): 1, ("bottom", "left"): 3, ("left", "top"): 0, ("right", "bottom"): 2}[(a_name, b_name)]
                q = corners(y, x)[near]
                qx, qy = q[1] - 1.0, q[0] - 1.0
                is_fg = c[near]
                cross = (bx - ax) * (qy - ay) - (by - ay) * (qx - ax)
                if (cross < 0) != is_fg:
                    ka, kb = kb, ka
            else:
                cross = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
                if cross > 0:
                    ka, kb = kb, ka
            nxt[ka] = kb
    loops, seen = [], set()
    for start in list(nxt):
        if start in seen:
            continue
        loop, key = [], start
        while key not in seen:
            seen.add(key)
            loop.append(point[key])
            key = nxt.get(key)
            if key is None:
                break
        if len(loop) >= 3:
            loops.append(np.array(loop))
    return loops


def signed_area(poly):
    """Positive for counter-clockwise on screen (y down), which is how outer boundaries are traced."""
    x, y = poly[:, 0], poly[:, 1]
    return -0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def point_in_polygon(px, py, poly):
    x, y = poly[:, 0], poly[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    crosses = ((y > py) != (y2 > py)) & (px < (x2 - x) * (py - y) / np.where(y2 != y, y2 - y, 1e-12) + x)
    return bool(np.count_nonzero(crosses) % 2)


def simplify(poly, tolerance):
    """Douglas-Peucker on a closed polygon: split at the two most distant vertices, simplify both halves."""
    if tolerance <= 0 or len(poly) < 5:
        return poly

    def dp(points):
        keep = np.zeros(len(points), bool)
        keep[0] = keep[-1] = True
        stack = [(0, len(points) - 1)]
        while stack:
            i, j = stack.pop()
            if j <= i + 1:
                continue
            a, b = points[i], points[j]
            seg = b - a
            length = np.hypot(*seg)
            rel = points[i + 1:j] - a
            d = np.abs(seg[0] * rel[:, 1] - seg[1] * rel[:, 0]) / length if length > 0 else np.hypot(rel[:, 0], rel[:, 1])
            k = int(np.argmax(d))
            if d[k] > tolerance:
                keep[i + 1 + k] = True
                stack += [(i, i + 1 + k), (i + 1 + k, j)]
        return points[keep]
    d0 = np.hypot(*(poly - poly[0]).T)
    far = int(np.argmax(d0))
    first = dp(np.vstack([poly[:far + 1]]))
    second = dp(np.vstack([poly[far:], poly[:1]]))
    return np.vstack([first[:-1], second[:-1]])


def contour_tree(plane, level, connectivity, tolerance):
    loops = marching_squares(plane, level, connectivity)
    items = []
    for poly in loops:
        area = signed_area(poly)
        items.append({"poly": poly, "area": area, "kind": "outer" if area > 0 else "hole"})
    order = sorted(range(len(items)), key=lambda i: abs(items[i]["area"]))
    for i in range(len(items)):
        items[i]["parent"] = None
        px, py = items[i]["poly"][0]
        for j in order:
            if j == i or abs(items[j]["area"]) <= abs(items[i]["area"]) or items[j]["kind"] == items[i]["kind"]:
                continue
            if point_in_polygon(px, py, items[j]["poly"]):
                items[i]["parent"] = j
                break
    for item in items:
        item["simple"] = simplify(item["poly"], tolerance)
    return items


def cmd_contours(args):
    if args.grey:
        plane, info = load_mask(args.mask, args.channel, grey=True)
    else:
        mask, info = load_mask(args.mask, args.channel, args.threshold)
        plane = mask.astype(np.float64)
    level = finite(args.level, "level", 0, 1) if args.grey else 0.5
    items = contour_tree(plane, level, args.connectivity, finite(args.simplify, "simplify", 0))
    out = []
    for i, item in enumerate(items):
        out.append({"index": i, "kind": item["kind"], "parent": item["parent"], "area": round(abs(item["area"]), 3),
                    "points": len(item["poly"]), "simplified_points": len(item["simple"]),
                    "path": [[round(float(x), 3), round(float(y), 3)] for x, y in item["simple"]]})
    report = {"tool": TOOL, "operation": "contours", "input": info, "level": level,
              "foreground_connectivity": args.connectivity, "simplify_tolerance_px": args.simplify,
              "outer": sum(1 for i in items if i["kind"] == "outer"), "holes": sum(1 for i in items if i["kind"] == "hole"),
              "orientation": "outer counter-clockwise and holes clockwise as seen on screen; points are pixel-centre "
                             "coordinates (x right, y down)", "contours": out}
    write_text_json = json.dumps(report, indent=2)
    if args.json:
        write_text(args.json, write_text_json + "\n", args.force, [args.mask])
    if args.svg:
        h, w = plane.shape
        parts = []
        for i, item in enumerate(items):
            if item["kind"] != "outer":
                continue
            rings = [item["simple"]] + [it["simple"] for it in items if it["parent"] == i]
            d = " ".join("M " + " L ".join(f"{x + 0.5:.3f} {y + 0.5:.3f}" for x, y in ring) + " Z" for ring in rings)
            parts.append(f'  <path d="{d}"/>')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">\n'
               f'<g fill="#000" fill-rule="evenodd">\n' + "\n".join(parts) + "\n</g>\n</svg>\n")
        write_text(args.svg, svg, args.force, [args.mask])
        report["svg"] = str(args.svg)
    report["status"] = "PASS"
    report["contours"] = report["contours"][:200]
    return report


# ---------------------------------------------------------------- outline
def outline_coverage(plane, width, side, supersample=4, level=0.5):
    """Coverage of a band of `width` pixels along the matte's `level` contour. The contour is traced with
    sub-pixel crossings (so the matte's own anti-aliasing places it), then every pixel near it is sampled on
    a supersample x supersample grid: a sample's distance is to the nearest point of the contour, its side
    comes from the bilinearly interpolated matte, and the pixel's coverage is the share of samples in the band.
    Measuring to the smooth contour, not to the pixel staircase, keeps the width true on curves."""
    from scipy.ndimage import distance_transform_edt
    from scipy.spatial import cKDTree
    plane = np.asarray(plane, dtype=np.float64)
    if side not in ("outer", "inner", "centred"):
        raise ValueError("side must be outer, inner or centred")
    ss = max(1, int(supersample))
    lo, hi = {"outer": (0.0, width), "inner": (-width, 0.0), "centred": (-width / 2, width / 2)}[side]
    out = np.zeros(plane.shape)
    loops = marching_squares(plane, level, 8)
    if not loops:
        return out
    dense = []
    for poly in loops:
        nxt = np.roll(poly, -1, axis=0)
        for a, b in zip(poly, nxt):
            n = max(1, int(np.ceil(np.hypot(*(b - a)) / 0.05)))
            dense.append(a + (b - a) * (np.arange(n)[:, None] / n))
    tree = cKDTree(np.concatenate(dense))
    inside_px = plane >= level
    reach = max(abs(lo), abs(hi)) + 1.5
    if inside_px.any() and (~inside_px).any():
        # Each transform is zero on its own complement, so the product keeps pixels within reach of the edge
        # on either side.
        near = (distance_transform_edt(~inside_px) <= reach) & (distance_transform_edt(inside_px) <= reach)
    else:
        near = np.ones(plane.shape, bool)
    ys, xs = np.nonzero(near)
    offsets = (np.arange(ss) + 0.5) / ss - 0.5
    oy, ox = np.meshgrid(offsets, offsets, indexing="ij")
    sy = (ys[:, None] + oy.reshape(1, -1)).reshape(-1)
    sx = (xs[:, None] + ox.reshape(1, -1)).reshape(-1)
    dist, _ = tree.query(np.stack([sx, sy], 1))
    side_value = cc.sample(plane, sx, sy, order=1, boundary="edge")
    signed = np.where(side_value >= level, -dist, dist)
    in_band = (signed >= lo) & (signed <= hi) if side != "outer" else (signed > lo) & (signed <= hi)
    out[ys, xs] = in_band.reshape(-1, ss * ss).mean(axis=1)
    return out


def cmd_outline(args):
    plane, info = load_mask(args.mask, args.channel, grey=True)
    mask = plane >= args.threshold
    width = finite(args.width, "width", 0.25)
    cov = np.clip(outline_coverage(plane, width, args.side, args.supersample, args.threshold), 0, 1)
    if args.colour:
        rgb, a = parse_hex(args.colour)
        layer = np.concatenate([np.broadcast_to(np.asarray(rgb), cov.shape + (3,)), (cov * a)[..., None]], -1)
        write_image(args.out, layer, bits=16, force=args.force, sources=[args.mask])
    else:
        save_mask(args.out, cov, args.force, [args.mask])
    findings = []
    if args.side in ("inner", "centred") and mask.any():
        from scipy.ndimage import distance_transform_edt
        reach = width / (2 if args.side == "centred" else 1)
        if distance_transform_edt(mask).max() - 0.5 <= reach:
            findings.append(finding("WARN", "fill-consumed", "the inner outline is as wide as the shape: no fill is left "
                                    "inside it; use outer or a narrower width"))
    holes = count_holes(mask, 8)
    return {"tool": TOOL, "operation": "outline", "input": info, "output": str(args.out), "side": args.side,
            "width_px": width, "holes_in_mask": holes, "coverage_area_px": round(float(cov.sum()), 2),
            "note": "an outer outline also rings every hole of the mask; fill holes first if they should not be outlined",
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- hull
def convex_hull(points):
    """Andrew's monotone chain; hull vertices turning positively in the (x, y) plane as given."""
    pts = sorted(set(map(tuple, points)))
    if len(pts) <= 2:
        return np.array(pts, dtype=np.float64)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return np.array(lower[:-1] + upper[:-1], dtype=np.float64)


def hull_mask(region):
    """Hull of a region's pixel squares (corners at +-0.5 around each centre); a pixel belongs to it when its
    centre lies inside or on the hull, tested against every hull edge."""
    ys, xs = np.nonzero(region)
    corners = np.concatenate([np.stack([xs + dx, ys + dy], 1) for dx in (-0.5, 0.5) for dy in (-0.5, 0.5)])
    hull = convex_hull(corners)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    gy, gx = np.mgrid[y0:y1, x0:x1].astype(np.float64)
    inside = np.ones(gy.shape, bool)
    for (ax, ay), (bx, by) in zip(hull, np.roll(hull, -1, axis=0)):
        # The monotone chain turns positively in the (x, y) plane as given, so the interior has cross >= 0.
        inside &= (bx - ax) * (gy - ay) - (by - ay) * (gx - ax) >= -1e-9
    out = region.copy()
    out[y0:y1, x0:x1] |= inside
    return out, hull


def cmd_hull(args):
    import scipy.ndimage as nd
    mask, info = load_mask(args.mask, args.channel, args.threshold)
    if not mask.any():
        raise ValueError("the mask is empty")
    out = np.zeros_like(mask)
    rows = []
    if args.per_region:
        lab, n = nd.label(mask, structure(8))
        for i in range(1, n + 1):
            region = lab == i
            filled, hull = hull_mask(region)
            out |= filled
            rows.append({"label": i, "area": int(region.sum()), "hull_area": int(filled.sum()),
                         "added_fraction": round(float((filled.sum() - region.sum()) / filled.sum()), 4)})
    else:
        out, hull = hull_mask(mask)
        rows.append({"area": int(mask.sum()), "hull_area": int(out.sum()),
                     "added_fraction": round(float((out.sum() - mask.sum()) / out.sum()), 4),
                     "vertices": [[round(float(x), 2), round(float(y), 2)] for x, y in hull]})
    save_mask(args.out, out, args.force, [args.mask])
    return {"tool": TOOL, "operation": "hull", "input": info, "output": str(args.out), "per_region": bool(args.per_region),
            "hulls": rows[:300], "note": "a hull bridges every concavity; it is an envelope, not a silhouette",
            "status": "PASS"}


# ---------------------------------------------------------------- neighbourhood codes and simple points
OFFSETS = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]      # N NE E SE S SW W NW


def neighbour_code(mask):
    """8-bit code of each pixel's neighbours, bit k set when neighbour OFFSETS[k] is foreground (outside = 0)."""
    padded = np.pad(mask.astype(np.uint8), 1)
    h, w = mask.shape
    code = np.zeros((h, w), np.uint16)
    for k, (dy, dx) in enumerate(OFFSETS):
        code |= padded[1 + dy:1 + dy + h, 1 + dx:1 + dx + w].astype(np.uint16) << k
    return code


def _components(cells, adjacent):
    cells, count = list(cells), 0
    unseen = set(cells)
    while unseen:
        count += 1
        stack = [unseen.pop()]
        while stack:
            a = stack.pop()
            for b in list(unseen):
                if adjacent(a, b):
                    unseen.discard(b)
                    stack.append(b)
    return count


def _simple_lut():
    """A pixel is simple (changing it keeps topology for 8-connected foreground and 4-connected background) when
    its foreground neighbours form exactly one 8-connected group and the background neighbours 4-adjacent to
    it belong to exactly one 4-connected group within the ring."""
    lut = np.zeros(256, bool)
    for code in range(256):
        fg = [OFFSETS[k] for k in range(8) if code >> k & 1]
        bg = [OFFSETS[k] for k in range(8) if not code >> k & 1]
        n8 = _components(fg, lambda a, b: max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1)
        four = {(-1, 0), (0, 1), (1, 0), (0, -1)}
        groups = []
        unseen = set(bg)
        while unseen:
            stack = [unseen.pop()]
            group = set(stack)
            while stack:
                a = stack.pop()
                for b in list(unseen):
                    if abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1:
                        unseen.discard(b)
                        group.add(b)
                        stack.append(b)
            groups.append(group)
        n4 = sum(1 for g in groups if g & four)
        lut[code] = n8 == 1 and n4 == 1
    return lut


SIMPLE = _simple_lut()
COUNT = np.array([bin(i).count("1") for i in range(256)])


# ---------------------------------------------------------------- skeletons
def zhang_suen(mask):
    """Zhang and Suen (1984) parallel thinning with its two sub-iterations."""
    img = mask.copy()
    while True:
        changed = False
        for step in (0, 1):
            code = neighbour_code(img)
            n = [(code >> k) & 1 for k in range(8)]          # P2=N, P3=NE, P4=E, P5=SE, P6=S, P7=SW, P8=W, P9=NW
            b = COUNT[code]
            seq = n + [n[0]]
            a = sum(((seq[k] == 0) & (seq[k + 1] == 1)).astype(int) for k in range(8))
            p2, p4, p6, p8 = n[0], n[2], n[4], n[6]
            if step == 0:
                cond = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                cond = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            remove = img & (b >= 2) & (b <= 6) & (a == 1) & cond
            if remove.any():
                img &= ~remove
                changed = True
        if not changed:
            return img


def medial_thinning(mask):
    """Topology-preserving thinning in order of distance to the background: thin parts go first, so what is
    left runs along the middle and keeps each pixel's distance (the local radius) as a width."""
    from scipy.ndimage import distance_transform_edt
    dist = distance_transform_edt(mask)
    img = mask.copy()
    h, w = img.shape
    padded = np.pad(img, 1)
    order = np.argsort(dist[img], kind="stable")
    ys, xs = np.nonzero(img)
    ys, xs = ys[order] + 1, xs[order] + 1
    weights = [1 << k for k in range(8)]
    changed = True
    while changed:
        changed = False
        for y, x in zip(ys, xs):
            if not padded[y, x]:
                continue
            code = 0
            for k, (dy, dx) in enumerate(OFFSETS):
                if padded[y + dy, x + dx]:
                    code |= weights[k]
            if COUNT[code] > 1 and SIMPLE[code]:
                padded[y, x] = False
                changed = True
    skeleton = padded[1:-1, 1:-1]
    return skeleton, np.where(skeleton, dist, 0.0)


def endpoints(img):
    return img & (COUNT[neighbour_code(img)] == 1)


def prune(skeleton, length):
    """Remove spurs shorter than `length`: strip end points `length` times, then regrow the surviving ends
    along the original skeleton by the same number of steps."""
    if length <= 0:
        return skeleton
    from scipy.ndimage import binary_dilation
    thin = skeleton.copy()
    for _ in range(length):
        thin &= ~endpoints(thin)
    ends = endpoints(thin)
    grow = ends.copy()
    for _ in range(length):
        grow = binary_dilation(grow, structure=np.ones((3, 3), bool)) & skeleton
    return thin | grow


def cmd_skeleton(args):
    mask, info = load_mask(args.mask, args.channel, args.threshold)
    if args.method == "zhang":
        skel, radius = zhang_suen(mask), None
    elif args.method == "medial":
        skel, radius = medial_thinning(mask)
    else:
        raise ValueError("method must be zhang or medial")
    skel = prune(skel, int(args.prune))
    save_mask(args.out, skel, args.force, [args.mask])
    if args.radius_out:
        if radius is None:
            raise ValueError("--radius-out needs --method medial")
        from _comp_io import write_bytes
        import io as _io
        buffer = _io.BytesIO()
        np.save(buffer, np.where(skel, radius, 0.0).astype(np.float32), allow_pickle=False)
        write_bytes(args.radius_out, buffer.getvalue(), args.force, [args.mask])
    import scipy.ndimage as nd
    before = int(nd.label(mask, structure(8))[1])
    after = int(nd.label(skel, structure(8))[1])
    findings = []
    if before != after:
        findings.append(finding("WARN", "connectivity-changed", "the skeleton has a different number of pieces than "
                                "the mask (pruning can drop isolated short pieces)", before=before, after=after))
    branch = skel & (COUNT[neighbour_code(skel)] >= 3)
    return {"tool": TOOL, "operation": "skeleton", "method": args.method, "input": info, "output": str(args.out),
            "skeleton_pixels": int(skel.sum()), "end_points": int(endpoints(skel).sum()),
            "branch_pixels": int(branch.sum()), "prune": int(args.prune), "regions_before": before, "regions_after": after,
            "mean_radius_px": round(float(radius[skel].mean()), 3) if radius is not None and skel.any() else None,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- thickening
def thicken(mask, rings):
    """Add background pixels next to the foreground ring by ring, in four interleaved sub-passes (pixels of one
    sub-pass are never neighbours), accepting only simple pixels so no regions merge and no holes close."""
    img = mask.copy()
    yy, xx = np.mgrid[0:mask.shape[0], 0:mask.shape[1]]
    parity = [(yy % 2 == a) & (xx % 2 == b) for a in (0, 1) for b in (0, 1)]
    for _ in range(rings):
        code = neighbour_code(img)
        frontier = ~img & (code > 0)
        if not frontier.any():
            break
        for part in parity:
            code = neighbour_code(img)
            add = frontier & part & SIMPLE[code] & ~img
            img |= add
    return img


def cmd_thicken(args):
    import scipy.ndimage as nd
    mask, info = load_mask(args.mask, args.channel, args.threshold)
    out = thicken(mask, int(args.radius))
    plain = nd.binary_dilation(mask, structure=np.ones((3, 3), bool), iterations=int(args.radius))
    save_mask(args.out, out, args.force, [args.mask])
    return {"tool": TOOL, "operation": "thicken", "input": info, "output": str(args.out), "rings": int(args.radius),
            "pixels_added": int((out & ~mask).sum()),
            "regions": [int(nd.label(mask, structure(8))[1]), int(nd.label(out, structure(8))[1])],
            "holes": [count_holes(mask, 8), count_holes(out, 8)],
            "plain_dilation_regions_and_holes": [int(nd.label(plain, structure(8))[1]), count_holes(plain, 8)],
            "status": "PASS"}


# ---------------------------------------------------------------- hit-or-miss
PATTERNS = {
    "isolated": ["000", "010", "000"],
    "endpoints": ["000", "010", "010"],
    "endpoints-diagonal": ["000", "010", "001"],
    "branches": ["010", "111", "000"],
    "branches-y": ["101", "010", "010"],
    "branches-diagonal": ["101", "010", "100"],
    "corners": ["x00", "110", "x1x"],
}


def parse_pattern(text):
    rows = PATTERNS.get(text, None)
    rows = rows or [r.strip() for r in text.split(",")]
    if len(rows) != 3 or any(len(r) != 3 or set(r) - set("01x") for r in rows):
        raise ValueError("pattern must be a known name or three rows of 1, 0 and x, such as 1x0,111,x0x")
    hits = np.array([[c == "1" for c in r] for r in rows])
    misses = np.array([[c == "0" for c in r] for r in rows])
    return hits, misses


def hit_or_miss(mask, hits, misses, rotations=4):
    import scipy.ndimage as nd
    out = np.zeros_like(mask)
    seen = set()
    for k in range(rotations):
        h, m = np.rot90(hits, k), np.rot90(misses, k)
        key = (h.tobytes(), m.tobytes())
        if key in seen:
            continue
        seen.add(key)
        out |= nd.binary_hit_or_miss(mask, structure1=h, structure2=m)
    return out


def cmd_hitmiss(args):
    mask, info = load_mask(args.mask, args.channel, args.threshold)
    names = [args.pattern]
    if args.pattern == "endpoints":
        names = ["endpoints", "endpoints-diagonal"]
    elif args.pattern == "branches":
        names = ["branches", "branches-y", "branches-diagonal"]
    found = np.zeros_like(mask)
    for name in names:
        hits, misses = parse_pattern(name)
        found |= hit_or_miss(mask, hits, misses, 1 if args.no_rotate else 4)
    if args.out:
        save_mask(args.out, found, args.force, [args.mask])
    ys, xs = np.nonzero(found)
    return {"tool": TOOL, "operation": "hitmiss", "input": info, "pattern": args.pattern, "rotations": 1 if args.no_rotate else 4,
            "matches": int(found.sum()), "positions": [[int(x), int(y)] for y, x in zip(ys[:500], xs[:500])],
            "output": args.out, "status": "PASS"}


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    import scipy.ndimage as nd
    results = {}
    ns = argparse.Namespace
    common = dict(channel="auto", threshold=0.5, force=False, grey=False)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # Specks outside and pinholes inside a square: open removes specks, close fills pinholes.
        m = np.zeros((60, 60), bool)
        m[15:45, 15:45] = True
        for y, x in ((5, 5), (8, 50), (52, 10)):
            m[y, x] = True
        for y, x in ((25, 25), (30, 37)):
            m[y, x] = False
        save_mask(tmp / "noisy.png", m, False, [])
        r = cmd_morph(ns(mask=tmp / "noisy.png", out=tmp / "clean.png", op="clean", element="disc", radius=1,
                         first="specks", **common))
        clean, _ = load_mask(tmp / "clean.png")
        assert r["regions_after"] == 1 and r["holes_after"] == 0 and clean[20:40, 20:40].all(), r
        results["morph_clean"] = "PASS"
        # Holes: a ring (one large hole) and a block with two small holes; the large one is protected by area.
        f = np.zeros((40, 80), bool)
        f[5:35, 5:35] = True
        f[10:30, 10:30] = False
        f[5:35, 45:75] = True
        f[12:15, 50:53] = False
        f[25:28, 60:63] = False
        save_mask(tmp / "holes.png", f, False, [])
        fr = cmd_fill(ns(mask=tmp / "holes.png", out=tmp / "filled.png", connectivity=8, max_hole_area=50, keep=None,
                         channel="auto", threshold=0.5, force=False))
        assert fr["holes_found"] == 3 and len(fr["filled"]) == 2 and len(fr["kept"]) == 1, fr
        results["fill_protects_large_hole"] = "PASS"
        # Contours of the ring: one outer, one hole whose parent is the outer, opposite orientation.
        items = contour_tree(f[:, :40].astype(float), 0.5, 8, 0.0)
        kinds = sorted(i["kind"] for i in items)
        hole = [i for i in items if i["kind"] == "hole"][0]
        outer = [i for i in items if i["kind"] == "outer"][0]
        assert kinds == ["hole", "outer"] and items[hole["parent"]] is outer, kinds
        # Crossings sit half-way between pixel centres, so a 30 x 30 block traces a 30 x 30 square less its four
        # cut corners (0.5 px^2), and the 20 x 20 hole likewise; the hole's signed area is negative.
        assert outer["area"] == 899.5 and hole["area"] == -399.5, (outer["area"], hole["area"])
        results["contours_hierarchy"] = "PASS"
        # Components and identities: two blobs cross over; identities follow overlap, not raster order.
        frames = tmp / "frames"
        frames.mkdir()
        for i in range(12):                                     # 4 px per frame, so each step overlaps
            g = np.zeros((40, 80), bool)
            g[10:20, 5 + i * 4:15 + i * 4] = True                # moves right
            g[22:32, 60 - i * 4:70 - i * 4] = True               # moves left, ending left of the other
            save_mask(frames / f"f{i:02d}.png", g, False, [])
        seq = cmd_components(ns(frames=frames, pattern="*.png", connectivity=8, min_area=0, channel="auto",
                                threshold=0.5, mask=None))
        first = {tuple(r["centroid"]): r["id"] for r in seq["per_frame"][0]["regions"]}
        last = seq["per_frame"][-1]["regions"]
        right_mover = [r for r in last if r["centroid"][1] < 20][0]
        assert seq["identities"] == 2 and right_mover["id"] == [v for k, v in first.items() if k[1] < 20][0], seq
        results["components_identity"] = "PASS"
        # Outline: an anti-aliased disc of radius 10; the outer ring of width 3 has area close to
        # pi(13^2 - 10^2), and the inner ring of width 3 close to pi(10^2 - 7^2).
        yy, xx = np.mgrid[0:64, 0:64]
        soft_disc = np.clip(10.5 - np.hypot(xx - 32, yy - 32), 0, 1)
        outer_area = float(np.clip(outline_coverage(soft_disc, 3, "outer"), 0, 1).sum())
        inner_area = float(np.clip(outline_coverage(soft_disc, 3, "inner"), 0, 1).sum())
        assert abs(outer_area / (np.pi * (13 ** 2 - 10 ** 2)) - 1) < 0.03, outer_area
        assert abs(inner_area / (np.pi * (10 ** 2 - 7 ** 2)) - 1) < 0.03, inner_area
        results["outline_width"] = {"outer_area": round(outer_area, 2), "outer_ideal": round(np.pi * 69, 2),
                                    "inner_area": round(inner_area, 2), "inner_ideal": round(np.pi * 51, 2)}
        # Hull of an L adds the missing corner and contains the L.
        L = np.zeros((40, 40), bool)
        L[5:35, 5:12] = True
        L[28:35, 5:35] = True
        hull, _ = hull_mask(L)
        assert (hull & L).sum() == L.sum() and hull.sum() > 1.5 * L.sum()
        results["hull"] = "PASS"
        # Skeletons: a thick bar thins to one connected line; the medial radius is half its height.
        bar = np.zeros((30, 60), bool)
        bar[10:21, 5:55] = True
        zs = zhang_suen(bar)
        ms, radius = medial_thinning(bar)
        assert nd.label(zs, structure(8))[1] == 1 and zs.sum() < 70 and np.max(COUNT[neighbour_code(zs)][zs]) <= 3
        assert nd.label(ms, structure(8))[1] == 1 and 5 <= np.median(radius[ms]) <= 6.5, np.median(radius[ms])
        results["skeletons"] = "PASS"
        # Thickening keeps two close squares apart and an open ring open; plain dilation merges them.
        t = np.zeros((40, 40), bool)
        t[10:20, 5:15] = True
        t[10:20, 18:28] = True
        thick = thicken(t, 5)
        plain = nd.binary_dilation(t, structure=np.ones((3, 3), bool), iterations=5)
        assert nd.label(thick, structure(8))[1] == 2 and nd.label(plain, structure(8))[1] == 1
        assert thick.sum() > t.sum() + 100
        results["thicken_topology"] = "PASS"
        # Hit-or-miss: a one-pixel line has exactly two end points.
        line = np.zeros((20, 30), bool)
        line[10, 5:25] = True
        ends = np.zeros_like(line)
        for name in ("endpoints", "endpoints-diagonal"):
            ends |= hit_or_miss(line, *parse_pattern(name))
        assert ends.sum() == 2 and ends[10, 5] and ends[10, 24]
        results["hitmiss_endpoints"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--channel", default="auto", choices=["auto", "alpha", "luma", "red", "green", "blue"])
    common.add_argument("--threshold", type=float, default=0.5)
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    p = sub.add_parser("morph", parents=[common])
    p.add_argument("--mask", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--op", required=True, choices=["erode", "dilate", "open", "close", "gradient", "clean"])
    p.add_argument("--element", default="disc", choices=["disc", "square", "cross", "diamond"])
    p.add_argument("--radius", type=int, default=1)
    p.add_argument("--first", default="specks", choices=["specks", "gaps"], help="clean: which problem to remove first")
    p.add_argument("--grey", action="store_true", help="grey (min/max) morphology on the soft matte")
    p = sub.add_parser("fill", parents=[common])
    p.add_argument("--mask", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--connectivity", type=int, default=8, choices=[4, 8], help="foreground connectivity")
    p.add_argument("--max-hole-area", type=int, default=0, help="keep holes larger than this (0 = fill all)")
    p.add_argument("--keep", help="mask touching holes that must stay open")
    p = sub.add_parser("components", parents=[common])
    p.add_argument("--mask")
    p.add_argument("--frames", help="folder of masks: carry identities across frames")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--connectivity", type=int, default=8, choices=[4, 8])
    p.add_argument("--min-area", type=int, default=0)
    p.add_argument("--keep-largest", type=int, default=0)
    p.add_argument("--out", help="mask of the kept regions")
    p.add_argument("--labels", help="colour-coded preview of the kept regions")
    p = sub.add_parser("contours", parents=[common])
    p.add_argument("--mask", required=True)
    p.add_argument("--json", help="contours as JSON")
    p.add_argument("--svg", help="contours as an even-odd SVG path")
    p.add_argument("--connectivity", type=int, default=8, choices=[4, 8])
    p.add_argument("--simplify", type=float, default=0.0, help="Douglas-Peucker tolerance in pixels")
    p.add_argument("--grey", action="store_true", help="trace the soft matte at --level with sub-pixel crossings")
    p.add_argument("--level", type=float, default=0.5)
    p = sub.add_parser("outline", parents=[common])
    p.add_argument("--mask", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--width", type=float, required=True)
    p.add_argument("--side", default="outer", choices=["outer", "inner", "centred"])
    p.add_argument("--colour", help="write an RGBA layer in this colour instead of a coverage mask")
    p.add_argument("--supersample", type=int, default=4, help="fine grid factor for placing the boundary")
    p = sub.add_parser("hull", parents=[common])
    p.add_argument("--mask", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--per-region", action="store_true")
    p = sub.add_parser("skeleton", parents=[common])
    p.add_argument("--mask", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--method", default="zhang", choices=["zhang", "medial"])
    p.add_argument("--prune", type=int, default=0, help="remove spurs shorter than this many pixels")
    p.add_argument("--radius-out", help="medial: local radius on the skeleton as .npy")
    p = sub.add_parser("thicken", parents=[common])
    p.add_argument("--mask", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--radius", type=int, required=True, help="rings to add")
    p = sub.add_parser("hitmiss", parents=[common])
    p.add_argument("--mask", required=True)
    p.add_argument("--pattern", required=True, help="isolated, endpoints, branches, corners, or rows like 1x0,111,x0x")
    p.add_argument("--no-rotate", action="store_true", help="match the pattern as given only")
    p.add_argument("--out")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    if not args.command:
        parser.error("choose a subcommand or --self-test")
    gone = cc.missing("PIL", "scipy")
    if gone:
        emit_json(cc.not_run(TOOL, gone, {"operation": args.command}))
        return 0
    if args.command == "components" and not (args.mask or args.frames):
        parser.error("components needs --mask or --frames")
    if args.command == "contours" and not (args.json or args.svg):
        parser.error("contours needs --json or --svg (or both)")
    try:
        report = {"morph": cmd_morph, "fill": cmd_fill, "components": cmd_components, "contours": cmd_contours,
                  "outline": cmd_outline, "hull": cmd_hull, "skeleton": cmd_skeleton, "thicken": cmd_thicken,
                  "hitmiss": cmd_hitmiss}[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.report, args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
