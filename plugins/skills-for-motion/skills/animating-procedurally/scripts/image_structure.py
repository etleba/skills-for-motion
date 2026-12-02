#!/usr/bin/env python3
"""Turn images into procedural structure: convex hulls, skeletons traced into ordered stroke paths,
topology-safe thickening, hit-or-miss pattern points, Sobel gradient and edge-tangent flow fields, and Hough
lines and circles.

The morphology and edge operations are adapted from compositing-and-encoding's mask_morphology.py and
edge_detect.py (copied and retested here against scikit-image, scipy and OpenCV); the procedural outputs
(paths, points, flow fields) are this Skill's.

Subcommands:
  hull      convex hull of the whole mask or of each region: polygon vertices, the filled hull mask, and the
            share of the hull that the shape does not fill (what the envelope bridges).
  skeleton  one-pixel centrelines by Zhang-Suen thinning or distance-ordered medial thinning (keeps the
            local radius as a width), spurs shorter than --prune removed, then traced into ordered polylines
            between end and branch points, optionally simplified, written as JSON and as an SVG whose paths
            carry pathLength="1" for stroke-on animation.
  thicken   grow regions ring by ring adding only pixels that keep topology (no regions merge, no holes
            close), compared with a plain dilation of the same radius.
  hitmiss   3x3 hit-or-miss search (endpoints, branches, isolated, corners or a custom 1/0/x pattern) in all
            four rotations; positions as JSON for emitters, anchors or fixes.
  gradient  3x3 Sobel derivatives with reflected borders (x right, y down), magnitude and orientation, and a
            flow field on a coarse grid: the gradient direction or the edge tangent (gradient turned 90
            degrees), with structure-tensor coherence so flat areas are not given a false direction.
  hough     straight lines (x cos t + y sin t = rho) voted from an edge mask with peak suppression, or circles
            of given radii voted along the gradient; overlay PNG optional.

Usage:
  image_structure.py hull --mask m.png [--per-region] [--out hull.png] --output h.json
  image_structure.py skeleton --mask m.png [--method zhang|medial] [--prune 4] [--simplify 1.0]
      [--out skel.png] [--svg paths.svg] --output s.json
  image_structure.py thicken --mask m.png --radius 3 --out t.png [--output r.json]
  image_structure.py hitmiss --mask m.png --pattern endpoints|branches|isolated|corners|"1x0,111,x0x" [--output p.json]
  image_structure.py gradient --image f.png [--sigma 1] [--grid 16] [--field tangent|gradient] [--out mag.png] --output g.json
  image_structure.py hough --edges e.png [--lines 10] [--min-votes 40] [--circles --radii 10:30 --image f.png]
      [--overlay o.png] [--output l.json]
  image_structure.py --self-test
Masks come from alpha when present, otherwise luminance, thresholded at --threshold (0.5). Needs numpy,
Pillow and scipy.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import (emit_json, finding, finite, grey_of, integer, missing, not_run, overall, read_image,  # noqa: E402
                      write_png, write_text)

TOOL = "image_structure"
OFFSETS = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]      # N NE E SE S SW W NW


def np_():
    import numpy as np
    return np


# ---------------------------------------------------------------- loading
def load_mask(path, threshold=0.5):
    np = np_()
    arr, info = read_image(path)
    plane = arr[..., -1] if arr.shape[-1] in (2, 4) else grey_of(arr)
    return plane >= threshold, dict(info, path=str(path))


def structure(conn):
    np = np_()
    return np.ones((3, 3), bool) if conn == 8 else np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)


def count_holes(mask, fg_conn=8):
    import scipy.ndimage as nd
    bg = ~mask
    lab, n = nd.label(bg, structure(4 if fg_conn == 8 else 8))
    edge = set(lab[0]) | set(lab[-1]) | set(lab[:, 0]) | set(lab[:, -1])
    return len(set(range(1, n + 1)) - edge)


# ---------------------------------------------------------------- hull
def convex_hull(points):
    pts = sorted(set(map(tuple, points)))
    if len(pts) <= 2:
        return pts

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
    return lower[:-1] + upper[:-1]


def hull_mask(region):
    """Hull of the region's pixel squares (corners at +-0.5); a pixel is in when its centre is inside."""
    np = np_()
    ys, xs = np.nonzero(region)
    corners = np.concatenate([np.stack([xs + dx, ys + dy], 1) for dx in (-0.5, 0.5) for dy in (-0.5, 0.5)])
    hull = np.array(convex_hull(corners), dtype=np.float64)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    gy, gx = np.mgrid[y0:y1, x0:x1].astype(np.float64)
    inside = np.ones(gy.shape, bool)
    for (ax, ay), (bx, by) in zip(hull, np.roll(hull, -1, axis=0)):
        inside &= (bx - ax) * (gy - ay) - (by - ay) * (gx - ax) >= -1e-9
    out = region.copy()
    out[y0:y1, x0:x1] |= inside
    return out, hull


def cmd_hull(args):
    import scipy.ndimage as nd
    np = np_()
    mask, info = load_mask(args.mask, args.threshold)
    if not mask.any():
        raise ValueError("the mask is empty")
    rows, out = [], np.zeros_like(mask)
    regions = [mask]
    if args.per_region:
        lab, n = nd.label(mask, structure(8))
        regions = [lab == i for i in range(1, n + 1)]
    for i, region in enumerate(regions):
        filled, hull = hull_mask(region)
        out |= filled
        rows.append({"region": i, "area": int(region.sum()), "hull_area": int(filled.sum()),
                     "bridged_fraction": round(float((filled.sum() - region.sum()) / filled.sum()), 4),
                     "vertices": [[round(float(x), 2), round(float(y), 2)] for x, y in hull]})
    if args.out:
        write_png(args.out, out, force=args.force, sources=[args.mask])
    return {"tool": TOOL, "operation": "hull", "input": info, "hulls": rows[:500], "output": args.out,
            "note": "a hull bridges every concavity: use it as an envelope for exclusion, bounds or collision, "
                    "never as the silhouette", "status": "PASS"}


# ---------------------------------------------------------------- neighbourhoods and simple points
def neighbour_code(mask):
    np = np_()
    padded = np.pad(mask.astype(np.uint8), 1)
    h, w = mask.shape
    code = np.zeros((h, w), np.uint16)
    for k, (dy, dx) in enumerate(OFFSETS):
        code |= padded[1 + dy:1 + dy + h, 1 + dx:1 + dx + w].astype(np.uint16) << k
    return code


def _simple_lut():
    """A pixel is simple (removable or addable without changing topology, 8-connected foreground and
    4-connected background) when its foreground neighbours form one 8-connected group and the background
    neighbours 4-adjacent to it form one 4-connected group within the ring."""
    np = np_()
    lut = np.zeros(256, bool)
    four = {(-1, 0), (0, 1), (1, 0), (0, -1)}
    for code in range(256):
        fg = [OFFSETS[k] for k in range(8) if code >> k & 1]
        bg = [OFFSETS[k] for k in range(8) if not code >> k & 1]

        def groups(cells, adjacent):
            out, unseen = [], set(cells)
            while unseen:
                stack = [unseen.pop()]
                group = set(stack)
                while stack:
                    a = stack.pop()
                    for b in list(unseen):
                        if adjacent(a, b):
                            unseen.discard(b)
                            group.add(b)
                            stack.append(b)
                out.append(group)
            return out
        n8 = len(groups(fg, lambda a, b: max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1))
        n4 = sum(1 for g in groups(bg, lambda a, b: abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1) if g & four)
        lut[code] = n8 == 1 and n4 == 1
    return lut


_SIMPLE = None


def simple():
    global _SIMPLE
    if _SIMPLE is None:
        _SIMPLE = _simple_lut()
    return _SIMPLE


def count_lut():
    return np_().array([bin(i).count("1") for i in range(256)])


# ---------------------------------------------------------------- skeletons
def zhang_suen(mask):
    count = count_lut()
    img = mask.copy()
    while True:
        changed = False
        for step in (0, 1):
            code = neighbour_code(img)
            n = [(code >> k) & 1 for k in range(8)]
            b = count[code]
            seq = n + [n[0]]
            a = sum(((seq[k] == 0) & (seq[k + 1] == 1)).astype(int) for k in range(8))
            p2, p4, p6, p8 = n[0], n[2], n[4], n[6]
            cond = ((p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)) if step == 0 else ((p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0))
            remove = img & (b >= 2) & (b <= 6) & (a == 1) & cond
            if remove.any():
                img &= ~remove
                changed = True
        if not changed:
            return img


def medial_thinning(mask):
    np = np_()
    from scipy.ndimage import distance_transform_edt
    lut, count = simple(), count_lut()
    dist = distance_transform_edt(mask)
    padded = np.pad(mask.copy(), 1)
    order = np.argsort(dist[mask], kind="stable")
    ys, xs = np.nonzero(mask)
    ys, xs = ys[order] + 1, xs[order] + 1
    changed = True
    while changed:
        changed = False
        for y, x in zip(ys, xs):
            if not padded[y, x]:
                continue
            code = 0
            for k, (dy, dx) in enumerate(OFFSETS):
                if padded[y + dy, x + dx]:
                    code |= 1 << k
            if count[code] > 1 and lut[code]:
                padded[y, x] = False
                changed = True
    skel = padded[1:-1, 1:-1]
    return skel, np.where(skel, dist, 0.0)


def endpoints(img):
    return img & (count_lut()[neighbour_code(img)] == 1)


def prune(skel, length):
    if length <= 0:
        return skel
    np = np_()
    from scipy.ndimage import binary_dilation
    thin = skel.copy()
    for _ in range(length):
        thin &= ~endpoints(thin)
    grow = endpoints(thin)
    for _ in range(length):
        grow = binary_dilation(grow, structure=np.ones((3, 3), bool)) & skel
    return thin | grow


def trace_paths(skel):
    """Ordered polylines between end and branch points (and closed loops with neither), as (x, y) lists."""
    np = np_()
    pix = set(zip(*np.nonzero(skel)))
    nbrs = {p: [(p[0] + dy, p[1] + dx) for dy, dx in OFFSETS if (p[0] + dy, p[1] + dx) in pix] for p in pix}
    nodes = {p for p, n in nbrs.items() if len(n) != 2}
    # adjacent branch pixels form one junction; every arm meets it at one representative pixel
    cluster, reps = {}, {}
    for p in sorted(nodes):
        if p in cluster:
            continue
        stack, members = [p], []
        cluster[p] = p
        while stack:
            a = stack.pop()
            members.append(a)
            for b in nbrs[a]:
                if b in nodes and b not in cluster:
                    cluster[b] = p
                    stack.append(b)
        cy = sum(m[0] for m in members) / len(members)
        cx = sum(m[1] for m in members) / len(members)
        reps[p] = min(members, key=lambda m: (m[0] - cy) ** 2 + (m[1] - cx) ** 2)
    visited, paths = set(), []
    for start in sorted(nodes):
        for first in nbrs[start]:
            if first in nodes or first in visited:
                continue
            path, prev, cur = [reps[cluster[start]]], start, first
            while True:
                path.append(cur)
                visited.add(cur)
                ahead = [q for q in nbrs[cur] if q != prev and q not in path]
                hit = [q for q in ahead if q in nodes and not (len(path) == 2 and cluster[q] == cluster[start])]
                if hit:
                    path.append(reps[cluster[hit[0]]])
                    break
                step = [q for q in ahead if q not in nodes and q not in visited]
                if not step:
                    break
                prev, cur = cur, step[0]
            paths.append(path)
    for a in sorted(nodes):                                # two junctions that touch directly
        for b in nbrs[a]:
            if b in nodes and cluster[a] != cluster[b] and a < b:
                paths.append([reps[cluster[a]], reps[cluster[b]]])
    rest = pix - visited - nodes
    while rest:
        start = min(rest)
        path, prev, cur = [start], None, start
        while True:
            step = [q for q in nbrs[cur] if q != prev and q in rest and q not in path]
            if not step:
                break
            prev, cur = cur, step[0]
            path.append(cur)
        path.append(start)                                 # a closed loop returns to its start
        rest -= set(path)
        paths.append(path)
    return [[(float(x), float(y)) for y, x in p] for p in paths]


def clean_graph(paths, min_branch):
    """Treat traced paths as a graph between junctions and ends: remove spurs (a short path ending in a free
    end) and tiny loops, then join paths that meet at a node with only two arms left, so one stroke is one
    path. Repeats until nothing changes."""
    def length(p):
        return sum(math.dist(a, b) for a, b in zip(p, p[1:]))
    paths = [list(p) for p in paths if len(p) > 1]
    changed = True
    while changed:
        changed = False
        degree = {}
        for p in paths:
            if p[0] != p[-1]:
                for end in (p[0], p[-1]):
                    degree[end] = degree.get(end, 0) + 1
        pairs = {}
        for p in paths:
            if p[0] != p[-1]:
                pairs.setdefault(frozenset((p[0], p[-1])), []).append(p)
        for twins in pairs.values():                  # a small bubble: two short paths between the same nodes
            if len(twins) >= 2:
                twins.sort(key=length)
                if length(twins[0]) + length(twins[1]) < 4 * min_branch:
                    paths = [p for p in paths if p is not twins[1]]
                    changed = True
        keep = []
        for p in paths:
            closed = p[0] == p[-1]
            free = 0 if closed else (degree[p[0]] == 1) + (degree[p[-1]] == 1)
            short = length(p) < min_branch
            if (free == 1 and short) or (free == 2 and short) or (closed and len(paths) > 1 and length(p) < 4 * min_branch):
                changed = True                    # a spur, a crumb, or a small loop hanging off a junction
                continue
            keep.append(p)
        paths = keep
        degree = {}
        for p in paths:
            if p[0] != p[-1]:
                for end in (p[0], p[-1]):
                    degree.setdefault(end, []).append(p)
        for node, members in degree.items():
            if len(members) == 2 and members[0] is not members[1]:
                a, b = members
                a = a if a[-1] == node else a[::-1]
                b = b if b[0] == node else b[::-1]
                paths = [p for p in paths if p is not members[0] and p is not members[1]] + [a + b[1:]]
                changed = True
                break
    return paths


def rdp(points, tol):
    if tol <= 0 or len(points) < 3:
        return points
    (ax, ay), (bx, by) = points[0], points[-1]
    dx, dy = bx - ax, by - ay
    norm = math.hypot(dx, dy) or 1e-12
    dists = [abs(dy * (px - ax) - dx * (py - ay)) / norm for px, py in points[1:-1]]
    k = max(range(len(dists)), key=dists.__getitem__)
    if dists[k] <= tol:
        return [points[0], points[-1]]
    return rdp(points[:k + 2], tol)[:-1] + rdp(points[k + 1:], tol)


def fill_small_holes(mask, max_area):
    """Fill enclosed background holes (4-connected background, so 8-connected foreground) up to max_area."""
    import scipy.ndimage as nd
    np = np_()
    lab, n = nd.label(~mask, structure(4))
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    fill = np.zeros(n + 1, bool)
    for i in range(1, n + 1):
        fill[i] = i not in edge and sizes[i] <= max_area
    return mask | fill[lab], int(fill.sum())


def cmd_skeleton(args):
    import scipy.ndimage as nd
    mask, info = load_mask(args.mask, args.threshold)
    filled = 0
    if args.fill_holes:
        mask, filled = fill_small_holes(mask, integer(args.fill_holes, "fill-holes", 1))
    skel, radius = (zhang_suen(mask), None) if args.method == "zhang" else medial_thinning(mask)
    skel = prune(skel, integer(args.prune, "prune", 0))
    if args.out:
        write_png(args.out, skel, force=args.force, sources=[args.mask])
    raw = trace_paths(skel)
    paths = clean_graph(raw, max(3, integer(args.prune, "prune", 0)))
    tol = finite(args.simplify, "simplify", 0)
    out_paths = []
    for p in sorted(paths, key=lambda q: -len(q)):
        q = rdp(p, tol)
        length = sum(math.dist(a, b) for a, b in zip(p, p[1:]))
        row = {"points": [[round(x, 2), round(y, 2)] for x, y in q], "length_px": round(length, 2),
               "closed": p[0] == p[-1] and len(p) > 2}
        if radius is not None:
            row["mean_radius_px"] = round(float(sum(radius[int(y), int(x)] for x, y in p) / len(p)), 3)
        out_paths.append(row)
    before, after = int(nd.label(mask, structure(8))[1]), int(nd.label(skel, structure(8))[1])
    findings = []
    if before != after:
        findings.append(finding("WARN", "connectivity-changed", "the skeleton has a different number of pieces "
                                "than the mask (pruning can drop short isolated pieces)", before=before, after=after))
    branch = skel & (count_lut()[neighbour_code(skel)] >= 3)
    if args.svg:
        h, w = mask.shape
        body = "".join(f'<path d="M {" L ".join(f"{x:.2f},{y:.2f}" for x, y in r["points"])}" pathLength="1" '
                       f'fill="none" stroke="#f2c14e" stroke-width="1.5" stroke-linecap="round"/>' for r in out_paths)
        write_text(args.svg, f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" '
                   f'height="{h}"><rect width="100%" height="100%" fill="#16181d"/>{body}</svg>\n', args.force, [args.mask])
    if raw and len(raw) > 3 * max(1, len(out_paths)):
        findings.append(finding("WARN", "fragmented-skeleton", "tracing found many more pieces than strokes: the mask "
                                "has small holes or ragged edges; pass --fill-holes and a larger --prune",
                                traced=len(raw), kept=len(out_paths)))
    return {"tool": TOOL, "operation": "skeleton", "method": args.method, "input": info, "prune": args.prune,
            "holes_filled": filled,
            "skeleton_pixels": int(skel.sum()), "end_points": int(endpoints(skel).sum()),
            "branch_pixels": int(branch.sum()), "paths": out_paths[:500], "path_count": len(out_paths),
            "output": args.out, "svg": args.svg, "findings": findings, "status": overall(findings),
            "note": "Zhang-Suen keeps topology only; medial thinning also keeps the centre and its radius"}


# ---------------------------------------------------------------- thicken
def thicken(mask, rings):
    np = np_()
    lut = simple()
    img = mask.copy()
    yy, xx = np.mgrid[0:mask.shape[0], 0:mask.shape[1]]
    parity = [(yy % 2 == a) & (xx % 2 == b) for a in (0, 1) for b in (0, 1)]
    for _ in range(rings):
        frontier = ~img & (neighbour_code(img) > 0)
        if not frontier.any():
            break
        for part in parity:
            img |= frontier & part & lut[neighbour_code(img)] & ~img
    return img


def cmd_thicken(args):
    import scipy.ndimage as nd
    np = np_()
    mask, info = load_mask(args.mask, args.threshold)
    r = integer(args.radius, "radius", 1, 256)
    out = thicken(mask, r)
    plain = nd.binary_dilation(mask, structure=np.ones((3, 3), bool), iterations=r)
    write_png(args.out, out, force=args.force, sources=[args.mask])
    return {"tool": TOOL, "operation": "thicken", "input": info, "output": args.out, "rings": r,
            "pixels_added": int((out & ~mask).sum()),
            "regions_before_after": [int(nd.label(mask, structure(8))[1]), int(nd.label(out, structure(8))[1])],
            "holes_before_after": [count_holes(mask), count_holes(out)],
            "plain_dilation_regions_and_holes": [int(nd.label(plain, structure(8))[1]), count_holes(plain)],
            "status": "PASS"}


# ---------------------------------------------------------------- hit-or-miss
PATTERNS = {"isolated": ["000", "010", "000"], "endpoints": ["000", "010", "010"],
            "endpoints-diagonal": ["000", "010", "001"], "branches": ["010", "111", "000"],
            "branches-y": ["101", "010", "010"], "branches-diagonal": ["101", "010", "100"],
            "corners": ["x00", "110", "x1x"]}


def parse_pattern(text):
    np = np_()
    rows = PATTERNS.get(text) or [r.strip() for r in text.split(",")]
    if len(rows) != 3 or any(len(r) != 3 or set(r) - set("01x") for r in rows):
        raise ValueError("pattern must be a known name or three rows of 1, 0 and x, such as 1x0,111,x0x")
    return np.array([[c == "1" for c in r] for r in rows]), np.array([[c == "0" for c in r] for r in rows])


def hit_or_miss(mask, hits, misses, rotations=4):
    np = np_()
    import scipy.ndimage as nd
    out, seen = np.zeros_like(mask), set()
    for k in range(rotations):
        h, m = np.rot90(hits, k), np.rot90(misses, k)
        key = (h.tobytes(), m.tobytes())
        if key in seen:
            continue
        seen.add(key)
        out |= nd.binary_hit_or_miss(mask, structure1=h, structure2=m)
    return out


def find_pattern(mask, name, rotate=True):
    np = np_()
    names = {"endpoints": ["endpoints", "endpoints-diagonal"],
             "branches": ["branches", "branches-y", "branches-diagonal"]}.get(name, [name])
    found = np.zeros_like(mask)
    for n in names:
        h, m = parse_pattern(n)
        found |= hit_or_miss(mask, h, m, 4 if rotate else 1)
    return found


def cmd_hitmiss(args):
    np = np_()
    mask, info = load_mask(args.mask, args.threshold)
    found = find_pattern(mask, args.pattern, not args.no_rotate)
    ys, xs = np.nonzero(found)
    return {"tool": TOOL, "operation": "hitmiss", "input": info, "pattern": args.pattern,
            "rotations": 1 if args.no_rotate else 4, "matches": int(found.sum()),
            "points": [[int(x), int(y)] for y, x in zip(ys[:2000], xs[:2000])],
            "note": "points are pixel centres, x right and y down; run on a skeleton for stroke ends and joins",
            "status": "PASS"}


# ---------------------------------------------------------------- gradient and flow
SOBEL_X = [[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]]


def sobel(grey):
    np = np_()
    import scipy.ndimage as nd
    k = np.array(SOBEL_X, dtype=np.float64)
    return nd.correlate(grey, k, mode="mirror"), nd.correlate(grey, k.T, mode="mirror")


def cmd_gradient(args):
    np = np_()
    import scipy.ndimage as nd
    arr, info = read_image(args.image)
    grey = grey_of(arr) * 255.0
    sigma = finite(args.sigma, "sigma", 0)
    if sigma > 0:
        grey = nd.gaussian_filter(grey, sigma, mode="reflect")
    dx, dy = sobel(grey)
    mag = np.hypot(dx, dy)
    cell = integer(args.grid, "grid", 2, 512)
    # structure tensor averaged per cell: dominant orientation and coherence
    jxx, jyy, jxy = (nd.uniform_filter(a, cell) for a in (dx * dx, dy * dy, dx * dy))
    h, w = grey.shape
    field = []
    for cy in range(cell // 2, h, cell):
        for cx in range(cell // 2, w, cell):
            a, b, c = jxx[cy, cx], jyy[cy, cx], jxy[cy, cx]
            theta = 0.5 * math.atan2(2 * c, a - b)                   # gradient orientation (mod 180)
            l1 = 0.5 * (a + b + math.sqrt((a - b) ** 2 + 4 * c * c))
            l2 = 0.5 * (a + b - math.sqrt((a - b) ** 2 + 4 * c * c))
            coherence = (l1 - l2) / (l1 + l2) if l1 + l2 > 1e-12 else 0.0
            angle = theta + (math.pi / 2 if args.field == "tangent" else 0.0)
            field.append({"x": cx, "y": cy, "angle_deg": round(math.degrees(angle) % 180, 3),
                          "coherence": round(coherence, 4), "strength": round(float(math.sqrt(max(l1, 0))), 4)})
    report = {"tool": TOOL, "operation": "gradient", "input": info, "sigma": sigma, "grid": cell, "field_kind": args.field,
              "magnitude_p50": float(np.percentile(mag, 50)), "magnitude_p99": float(np.percentile(mag, 99)),
              "field": field,
              "convention": "angles in degrees from +x toward +y (y down), modulo 180; tangent runs along edges",
              "note": "low coherence means no dominant direction there; hold or blend orientation rather than "
                      "trusting the angle"}
    if args.out:
        write_png(args.out, np.clip(mag / max(float(mag.max()), 1e-9), 0, 1), bits=16, force=args.force,
                  sources=[args.image])
        report["output"] = args.out
    report["status"] = "PASS"
    return report


# ---------------------------------------------------------------- Hough
def hough_lines(edges, theta_step_deg=1.0):
    np = np_()
    ys, xs = np.nonzero(edges)
    h, w = edges.shape
    thetas = np.deg2rad(np.arange(0, 180, theta_step_deg))
    nrho = int(2 * math.ceil(math.hypot(h, w)) + 1)
    offset = (nrho - 1) // 2
    acc = np.zeros((len(thetas), nrho), np.int64)
    for i, t in enumerate(thetas):
        r = np.round(xs * math.cos(t) + ys * math.sin(t)).astype(np.int64) + offset
        np.add.at(acc[i], r, 1)
    return acc, thetas, offset


def line_peaks(acc, thetas, offset, count, min_votes, theta_gap=3.0, rho_gap=4.0):
    np = np_()
    from scipy.ndimage import maximum_filter
    local = acc == maximum_filter(acc, size=(3, 3), mode="nearest")
    cand = np.argwhere(local & (acc >= min_votes))
    order = np.argsort(-acc[cand[:, 0], cand[:, 1]], kind="stable")
    chosen = []
    for k in order:
        ti, ri = int(cand[k][0]), int(cand[k][1])
        th, rho = math.degrees(thetas[ti]), ri - offset
        if any((abs(th - t2) <= theta_gap and abs(rho - r2) <= rho_gap) or
               (abs(abs(th - t2) - 180) <= theta_gap and abs(rho + r2) <= rho_gap) for t2, r2, _ in chosen):
            continue
        chosen.append((th, rho, int(acc[ti, ri])))
        if len(chosen) == count:
            break
    return chosen


def cmd_hough(args):
    np = np_()
    edges, info = load_mask(args.edges, args.threshold)
    report = {"tool": TOOL, "operation": "hough", "edges": info, "edge_pixels": int(edges.sum())}
    lines, circles = [], []
    if args.circles:
        if not args.image:
            raise ValueError("--circles needs --image for gradient directions")
        arr, _ = read_image(args.image)
        dx, dy = sobel(grey_of(arr) * 255.0)
        lo, hi = (int(v) for v in args.radii.split(":"))
        radii = list(range(lo, hi + 1))
        ys, xs = np.nonzero(edges)
        m = np.hypot(dx[ys, xs], dy[ys, xs])
        ok = m > 1e-9
        ys, xs, ux, uy = ys[ok], xs[ok], dx[ys, xs][ok] / m[ok], dy[ys, xs][ok] / m[ok]
        h, w = edges.shape
        acc = np.zeros((len(radii), h, w), np.int64)
        for k, r in enumerate(radii):
            for sign in (1, -1):
                cx = np.round(xs + sign * r * ux).astype(int)
                cy = np.round(ys + sign * r * uy).astype(int)
                inside = (cx >= 0) & (cx < w) & (cy >= 0) & (cy < h)
                np.add.at(acc[k], (cy[inside], cx[inside]), 1)
        from scipy.ndimage import maximum_filter
        cand = np.argwhere((acc == maximum_filter(acc, size=(3, 7, 7))) & (acc >= args.min_votes))
        cand = cand[np.argsort(-acc[cand[:, 0], cand[:, 1], cand[:, 2]])][:args.lines]
        for k, cy, cx in cand:
            votes = int(acc[k, cy, cx])
            circles.append({"centre": [int(cx), int(cy)], "radius": radii[k], "votes": votes,
                            "support": round(votes / (2 * math.pi * radii[k]), 3)})
        report["circles"] = circles
    else:
        acc, thetas, offset = hough_lines(edges, finite(args.theta_step, "theta-step", 0.05, 10))
        for th, rho, votes in line_peaks(acc, thetas, offset, args.lines, args.min_votes):
            lines.append({"rho": rho, "theta_deg": round(th, 2), "votes": votes})
        report["lines"] = lines
        report["convention"] = "x cos(theta) + y sin(theta) = rho, origin at the top-left pixel centre, y down"
    if args.overlay:
        from PIL import Image, ImageDraw
        base = (np.repeat(edges[..., None], 3, -1) * 120).astype(np.uint8)
        img = Image.fromarray(base)
        d = ImageDraw.Draw(img)
        h, w = edges.shape
        for ln in lines:
            t = math.radians(ln["theta_deg"])
            c, s = math.cos(t), math.sin(t)
            x0, y0 = c * ln["rho"], s * ln["rho"]
            d.line([(x0 - 2 * (h + w) * s, y0 + 2 * (h + w) * c), (x0 + 2 * (h + w) * s, y0 - 2 * (h + w) * c)], fill=(255, 60, 60))
        for ci in circles:
            (cx, cy), r = ci["centre"], ci["radius"]
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(60, 255, 60))
        write_png(args.overlay, np.asarray(img) / 255.0, force=args.force, sources=[args.edges])
        report["overlay"] = args.overlay
    findings = [] if (lines or circles) else [finding("WARN", "nothing-found", "no peak reached --min-votes; lower it "
                                                      "or clean the edge mask first")]
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    gone = missing("numpy", "PIL", "scipy")
    if gone:
        return not_run(TOOL, gone, "self-test")
    np = np_()
    import scipy.ndimage as nd
    # an L shape: hull bridges the corner
    m = np.zeros((40, 40), bool)
    m[5:35, 5:12] = True
    m[28:35, 5:35] = True
    filled, hull = hull_mask(m)
    assert filled.sum() > m.sum() and filled[m].all()
    # a ring's skeleton is one closed loop
    yy, xx = np.mgrid[0:61, 0:61]
    rr = np.hypot(yy - 30, xx - 30)
    ring = (rr >= 14) & (rr <= 20)
    sk = zhang_suen(ring)
    assert count_holes(sk) == 1 and int(nd.label(sk, structure(8))[1]) == 1
    paths = trace_paths(sk)
    assert len(paths) == 1 and paths[0][0] == paths[0][-1]
    pinhole = ring.copy()
    pinhole[30, 47] = False                                   # a one-pixel hole inside the band
    fixed, n_filled = fill_small_holes(pinhole, 10)
    assert n_filled == 1 and count_holes(fixed) == 1          # the pinhole goes, the ring's own hole stays
    bubbly = trace_paths(zhang_suen(pinhole))
    assert len(clean_graph(bubbly, 4)) == 1
    # a plus sign: four arms meeting at a branch
    plus = np.zeros((41, 41), bool)
    plus[18:23, 4:37] = True
    plus[4:37, 18:23] = True
    skel, radius = medial_thinning(plus)
    ends = find_pattern(skel, "endpoints")
    assert int(ends.sum()) == 4 and len(trace_paths(skel)) == 4
    # thickening two nearby dots must not merge them; plain dilation does
    two = np.zeros((20, 30), bool)
    two[9:11, 8:11] = True
    two[9:11, 15:18] = True
    th = thicken(two, 3)
    assert int(nd.label(th, structure(8))[1]) == 2
    assert int(nd.label(nd.binary_dilation(two, structure=np.ones((3, 3)), iterations=3), structure(8))[1]) == 1
    # Sobel on a vertical edge points along +x
    img = np.zeros((20, 20))
    img[:, 10:] = 255.0
    dx, dy = sobel(img)
    assert dx[10, 10] > 0 and abs(dy[10, 10]) < 1e-9
    # Hough finds a 30-degree line
    e = np.zeros((100, 100), bool)
    t = math.radians(30)
    for s in range(-80, 80):
        x, y = 50 + s * -math.sin(t), 50 + s * math.cos(t)
        if 0 <= int(round(x)) < 100 and 0 <= int(round(y)) < 100:
            e[int(round(y)), int(round(x))] = True
    acc, thetas, offset = hough_lines(e)
    best = line_peaks(acc, thetas, offset, 1, 10)[0]
    assert abs(best[0] - 30) <= 1
    return {"tool": TOOL, "status": "PASS", "checks": {"hull_added_px": int(filled.sum() - m.sum()),
                                                       "hough_theta_deg": best[0]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("hull")
    p.add_argument("--mask", required=True)
    p.add_argument("--per-region", action="store_true")
    p.add_argument("--out")
    p = sub.add_parser("skeleton")
    p.add_argument("--mask", required=True)
    p.add_argument("--method", choices=["zhang", "medial"], default="medial")
    p.add_argument("--prune", type=int, default=0)
    p.add_argument("--simplify", type=float, default=0.0, help="Douglas-Peucker tolerance in pixels")
    p.add_argument("--fill-holes", type=int, default=0, help="fill enclosed holes up to this many pixels first")
    p.add_argument("--out")
    p.add_argument("--svg")
    p = sub.add_parser("thicken")
    p.add_argument("--mask", required=True)
    p.add_argument("--radius", type=int, default=2)
    p.add_argument("--out", required=True)
    p = sub.add_parser("hitmiss")
    p.add_argument("--mask", required=True)
    p.add_argument("--pattern", default="endpoints")
    p.add_argument("--no-rotate", action="store_true")
    p = sub.add_parser("gradient")
    p.add_argument("--image", required=True)
    p.add_argument("--sigma", type=float, default=0.0)
    p.add_argument("--grid", type=int, default=16)
    p.add_argument("--field", choices=["tangent", "gradient"], default="tangent")
    p.add_argument("--out")
    p = sub.add_parser("hough")
    p.add_argument("--edges", required=True)
    p.add_argument("--lines", type=int, default=10)
    p.add_argument("--min-votes", type=int, default=40)
    p.add_argument("--theta-step", type=float, default=1.0)
    p.add_argument("--circles", action="store_true")
    p.add_argument("--radii", default="10:30")
    p.add_argument("--image")
    p.add_argument("--overlay")
    for sp in sub.choices.values():
        sp.add_argument("--threshold", type=float, default=0.5)
        sp.add_argument("--output", help="JSON report path")
        sp.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            emit_json(self_test())
            return 0
        if not args.cmd:
            parser.error("choose a subcommand or --self-test")
        gone = missing("numpy", "PIL", "scipy")
        if gone:
            emit_json(not_run(TOOL, gone, args.cmd))
            return 0
        handler = {"hull": cmd_hull, "skeleton": cmd_skeleton, "thicken": cmd_thicken, "hitmiss": cmd_hitmiss,
                   "gradient": cmd_gradient, "hough": cmd_hough}[args.cmd]
        report = handler(args)
        src = [getattr(args, k, None) for k in ("mask", "image", "edges")]
        emit_json(report, args.output, args.force, src)
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
