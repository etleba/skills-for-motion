#!/usr/bin/env python3
"""Recover a mark's structure from a raster: components, counters, contours, hull, centreline, edges and primitives, and trace it to SVG.

Use when the only source of a logo or symbol is a PNG, JPG or GIF frame: before it can be morphed, drawn on or split into
layers it needs real shapes. Every command starts from an ink mask (alpha, luminance or colour distance, with cleaning that
protects counters) and reports in pixels.

  trace     marching-squares contours at sub-pixel positions with Douglas-Peucker simplification, written as one compound
            SVG path per component (counters kept), then rendered back and compared with the source mask
  analyse   connected components (stated connectivity), counters per component, convex hull and added area, skeleton
            (centreline), end points and branch points, local stroke width; writes a centreline path for draw-on masks
  edges     Canny edges (smoothing, gradient, non-maximum suppression, linked thresholds) and optional Hough lines and circles
  outline   an outline ring by distance from the mask edge: outer, inner or centred, in a colour
  thicken   add rings of pixels without merging regions or closing counters (simple-pixel rule)

Writes only to explicit --output / --outdir, never over an input, and not over an existing file without --force. Needs numpy,
Pillow and scipy. Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402

TOOL = "mark_raster_trace"
OFFSETS = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]      # N NE E SE S SW W NW


def scipy_nd():
    nd = core.ndimage()
    if nd is None:
        raise ValueError("NOT RUN: this command needs scipy")
    return nd


def structure(connectivity):
    if connectivity == 4:
        return np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)
    if connectivity == 8:
        return np.ones((3, 3), bool)
    raise ValueError("connectivity must be 4 or 8")


def disc(r):
    r = int(r)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return xx * xx + yy * yy <= r * r + r


# ------------------------------------------------------------------------------------------------ ink mask

def load_ink(path, mode="auto", threshold=0.5, bg=None, invert=False):
    """Return (soft plane 0..1 of ink, description). The plane keeps antialiasing so contours land between pixels."""
    from PIL import Image
    with Image.open(path) as im:
        rgba = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255
    alpha = rgba[..., 3]
    if mode == "auto":
        mode = "alpha" if float(alpha.min()) < 0.98 else "luma"
    if mode == "alpha":
        plane, how = alpha, "alpha channel"
    else:
        flat = rgba[..., :3] * alpha[..., None] + (1 - alpha[..., None])
        if mode == "colour":
            c = core.parse_colour(bg) if bg else None
            ref = np.array(c[:3]) if c else np.median(np.stack([flat[0, 0], flat[0, -1], flat[-1, 0], flat[-1, -1]]), axis=0)
            plane = np.clip(np.abs(flat - ref).max(axis=2) / max(float(np.abs(flat - ref).max()), 1e-6), 0, 1)
            how = f"distance from background colour {core.to_hex(ref)}"
        else:
            lum = flat @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
            border = np.median(np.concatenate([lum[0], lum[-1], lum[:, 0], lum[:, -1]]))
            plane = (1 - lum) if border > 0.5 else lum
            plane = np.clip((plane - plane.min()) / max(plane.max() - plane.min(), 1e-6), 0, 1)
            how = "luminance against the border colour"
    if invert:
        plane = 1 - plane
    return plane.astype(np.float32), how


def clean_mask(plane, threshold, open_r, close_r, min_area, fill_holes, connectivity):
    nd = scipy_nd()
    mask = plane >= threshold
    log = []
    if open_r:
        mask = nd.binary_dilation(nd.binary_erosion(mask, disc(open_r), border_value=1), disc(open_r))
        log.append(f"opened by radius {open_r} (removes specks and thin bridges)")
    if close_r:
        mask = nd.binary_erosion(nd.binary_dilation(mask, disc(close_r)), disc(close_r), border_value=1)
        log.append(f"closed by radius {close_r} (bridges narrow gaps)")
    if min_area:
        lab, n = nd.label(mask, structure(connectivity))
        sizes = nd.sum(mask, lab, range(1, n + 1))
        keep = np.zeros(n + 1, bool)
        keep[1:] = np.asarray(sizes) >= min_area
        dropped = int((~keep[1:]).sum())
        mask = keep[lab]
        if dropped:
            log.append(f"dropped {dropped} component(s) under {min_area}px")
    if fill_holes != "none":
        bg, n = nd.label(~mask, structure(4 if connectivity == 8 else 8))
        border = set(np.unique(np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]]))) - {0}
        limit = None if fill_holes == "all" else int(fill_holes.split(":")[1])
        filled = 0
        for i in range(1, n + 1):
            if i in border:
                continue
            region = bg == i
            if limit is None or region.sum() <= limit:
                mask |= region
                filled += 1
        if filled:
            log.append(f"filled {filled} enclosed hole(s)" + ("" if limit is None else f" up to {limit}px"))
    return mask, log


def parse_fill(text):
    if text in ("none", "all") or (text.startswith("small:") and text[6:].isdigit()):
        return text
    raise ValueError("--fill-holes must be none, all or small:N (pixels)")


# ------------------------------------------------------------------------------------------------ contours (marching squares)
# Adapted from the compositing Skill's verified implementation and rechecked against OpenCV by this Skill's oracle.

def marching_squares(plane, level, fg_connectivity=8):
    p = np.pad(np.asarray(plane, dtype=np.float64), 1, constant_values=min(float(np.min(plane)), level) - 1.0)
    inside = p >= level
    point = {}

    def edge_point(key):
        if key not in point:
            kind, y, x = key
            a, b = (p[y, x], p[y, x + 1]) if kind == "h" else (p[y, x], p[y + 1, x])
            t = 0.5 if a == b else float(np.clip((level - a) / (b - a), 1e-6, 1 - 1e-6))
            point[key] = (x + t - 1.0, float(y) - 1.0) if kind == "h" else (float(x) - 1.0, y + t - 1.0)
        return key

    nxt = {}
    corners = lambda y, x: [(y, x), (y, x + 1), (y + 1, x + 1), (y + 1, x)]  # noqa: E731
    case = (inside[:-1, :-1].astype(int) + 2 * inside[:-1, 1:] + 4 * inside[1:, 1:] + 8 * inside[1:, :-1])
    for y, x in np.argwhere((case > 0) & (case < 15)):
        y, x = int(y), int(x)
        c = [bool(inside[q]) for q in corners(y, x)]
        edges = {"top": ("h", y, x), "right": ("v", y, x + 1), "bottom": ("h", y + 1, x), "left": ("v", y, x)}
        crossing = [name for name, (i, j) in (("top", (0, 1)), ("right", (1, 2)), ("bottom", (2, 3)), ("left", (3, 0))) if c[i] != c[j]]
        if len(crossing) == 4:
            diag_tl_br = c[0] and c[2]
            cut_tr_bl = diag_tl_br if fg_connectivity == 8 else not diag_tl_br
            pairs = [("top", "right"), ("bottom", "left")] if cut_tr_bl else [("left", "top"), ("right", "bottom")]
        else:
            pairs = [tuple(crossing)]
        for a_name, b_name in pairs:
            ka, kb = edge_point(edges[a_name]), edge_point(edges[b_name])
            ax, ay = point[ka]
            bx, by = point[kb]
            fg_corners = [corners(y, x)[i] for i in range(4) if c[i]]
            cx, cy = (fg_corners[0][1] - 1.0, fg_corners[0][0] - 1.0)
            if len(pairs) == 2:
                near = {("top", "right"): 1, ("bottom", "left"): 3, ("left", "top"): 0, ("right", "bottom"): 2}[(a_name, b_name)]
                q = corners(y, x)[near]
                qx, qy = q[1] - 1.0, q[0] - 1.0
                cross = (bx - ax) * (qy - ay) - (by - ay) * (qx - ax)
                if (cross < 0) != c[near]:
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


def screen_area(poly):
    """Positive for counter-clockwise on screen (y down): outer boundaries; counters come out negative."""
    x, y = poly[:, 0], poly[:, 1]
    return -0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def simplify(poly, tolerance):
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
    far = int(np.argmax(np.hypot(*(poly - poly[0]).T)))
    first = dp(poly[:far + 1])
    second = dp(np.vstack([poly[far:], poly[:1]]))
    return np.vstack([first[:-1], second[:-1]])


def contour_tree(plane, level, connectivity, tolerance):
    items = []
    for poly in marching_squares(plane, level, connectivity):
        a = screen_area(poly)
        items.append({"poly": poly, "area": a, "kind": "outer" if a > 0 else "counter"})
    order = sorted(range(len(items)), key=lambda i: abs(items[i]["area"]))
    for i, it in enumerate(items):
        it["parent"] = None
        probe = it["poly"][0]
        for j in order:
            if j == i or abs(items[j]["area"]) <= abs(it["area"]) or items[j]["kind"] == it["kind"]:
                continue
            if core.point_in_polygon(probe, items[j]["poly"]):
                it["parent"] = j
                break
        it["simple"] = simplify(it["poly"], tolerance)
    return items


def components_from_tree(items):
    comps = []
    for i, it in enumerate(items):
        if it["kind"] != "outer":
            continue
        counters = [j for j, o in enumerate(items) if o["kind"] == "counter" and o["parent"] == i]
        comps.append({"outer": i, "counters": counters})
    return comps


# ------------------------------------------------------------------------------------------------ thinning (adapted likewise)

def neighbour_code(mask):
    padded = np.pad(mask.astype(np.uint8), 1)
    h, w = mask.shape
    code = np.zeros((h, w), np.uint16)
    for k, (dy, dx) in enumerate(OFFSETS):
        code |= padded[1 + dy:1 + dy + h, 1 + dx:1 + dx + w].astype(np.uint16) << k
    return code


def _count_groups(cells, adjacent):
    unseen, count = set(cells), 0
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
    lut = np.zeros(256, bool)
    for code in range(256):
        fg = [OFFSETS[k] for k in range(8) if code >> k & 1]
        bg = [OFFSETS[k] for k in range(8) if not code >> k & 1]
        n8 = _count_groups(fg, lambda a, b: max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1)
        four = {(-1, 0), (0, 1), (1, 0), (0, -1)}
        groups, unseen = [], set(bg)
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
        lut[code] = n8 == 1 and sum(1 for g in groups if g & four) == 1
    return lut


SIMPLE = _simple_lut()
COUNT = np.array([bin(i).count("1") for i in range(256)])


def medial_thinning(mask):
    """Topology-preserving thinning in order of distance to the background, so thin parts go first and the skeleton
    runs along the middle; returns the skeleton and the distance (local radius) at its pixels."""
    nd = scipy_nd()
    dist = nd.distance_transform_edt(mask)
    padded = np.pad(mask.copy(), 1)
    ys, xs = np.nonzero(mask)
    order = np.argsort(dist[mask], kind="stable")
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
            if COUNT[code] > 1 and SIMPLE[code]:
                padded[y, x] = False
                changed = True
    sk = padded[1:-1, 1:-1]
    return sk, np.where(sk, dist, 0.0)


def prune(skeleton, length):
    if length <= 0:
        return skeleton
    nd = scipy_nd()
    thin = skeleton.copy()
    for _ in range(length):
        thin &= ~(thin & (COUNT[neighbour_code(thin)] == 1))
    ends = thin & (COUNT[neighbour_code(thin)] == 1)
    grow = ends.copy()
    for _ in range(length):
        grow = nd.binary_dilation(grow, structure=np.ones((3, 3), bool)) & skeleton
    return thin | grow


def skeleton_chains(sk):
    """Ordered pixel chains of a skeleton, from end points and junctions, as lists of (x, y)."""
    code = neighbour_code(sk)
    deg = np.where(sk, COUNT[code], 0)
    nodes = {(int(y), int(x)) for y, x in np.argwhere(sk & ((deg == 1) | (deg >= 3)))}
    pix = {(int(y), int(x)) for y, x in np.argwhere(sk)}
    used = set()
    chains = []

    def neighbours(p):
        return [(p[0] + dy, p[1] + dx) for dy, dx in OFFSETS if (p[0] + dy, p[1] + dx) in pix]

    starts = list(nodes) or ([next(iter(pix))] if pix else [])
    for s in starts:
        for n in neighbours(s):
            if (s, n) in used or (n, s) in used:
                continue
            chain = [s, n]
            used.add((s, n))
            prev, cur = s, n
            while cur not in nodes:
                nxts = [q for q in neighbours(cur) if q != prev and (cur, q) not in used and (q, cur) not in used]
                if not nxts:
                    break
                # prefer 4-neighbours so chains do not cut corners
                nxts.sort(key=lambda q: abs(q[0] - cur[0]) + abs(q[1] - cur[1]))
                q = nxts[0]
                used.add((cur, q))
                chain.append(q)
                prev, cur = cur, q
            chains.append([(x, y) for y, x in chain])
    return chains


def thicken(mask, rings):
    img = mask.copy()
    yy, xx = np.mgrid[0:mask.shape[0], 0:mask.shape[1]]
    parity = [(yy % 2 == a) & (xx % 2 == b) for a in (0, 1) for b in (0, 1)]
    for _ in range(rings):
        frontier = ~img & (neighbour_code(img) > 0)
        if not frontier.any():
            break
        for part in parity:
            img |= frontier & part & SIMPLE[neighbour_code(img)] & ~img
    return img


# ------------------------------------------------------------------------------------------------ edges

SOBEL_X = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float64)
TAN_22_5 = math.tan(math.radians(22.5))


def canny(grey, low, high, sigma=1.0):
    nd = scipy_nd()
    g = nd.gaussian_filter(grey.astype(np.float64), sigma, mode="reflect") if sigma > 0 else grey.astype(np.float64)
    dx = nd.correlate(g, SOBEL_X, mode="nearest")
    dy = nd.correlate(g, SOBEL_X.T, mode="nearest")
    mag = np.abs(dx) + np.abs(dy)
    h, w = mag.shape
    p = np.pad(mag, 1)
    c = p[1:-1, 1:-1]
    ax, ay = np.abs(dx), np.abs(dy)
    horizontal = ay < ax * TAN_22_5
    vertical = ay > ax * (TAN_22_5 + 2)
    diagonal = ~horizontal & ~vertical
    same = (dx * dy) >= 0
    keep = (horizontal & (c > p[1:-1, :-2]) & (c >= p[1:-1, 2:])) | (vertical & (c > p[:-2, 1:-1]) & (c >= p[2:, 1:-1]))
    keep |= diagonal & same & (c > p[:-2, :-2]) & (c > p[2:, 2:])
    keep |= diagonal & ~same & (c > p[:-2, 2:]) & (c > p[2:, :-2])
    cand = keep & (mag > low)
    strong = cand & (mag > high)
    lab, n = nd.label(cand, structure=np.ones((3, 3), bool))
    ok = np.zeros(n + 1, bool)
    ok[np.unique(lab[strong])] = True
    ok[0] = False
    return ok[lab], mag


def hough_lines(edges, count, theta_step=1.0, min_votes=20):
    nd = scipy_nd()
    ys, xs = np.nonzero(edges)
    h, w = edges.shape
    thetas = np.deg2rad(np.arange(0, 180, theta_step))
    diag = math.hypot(h, w)
    nrho = int(2 * math.ceil(diag) + 1)
    off = (nrho - 1) // 2
    acc = np.zeros((len(thetas), nrho), np.int64)
    for i, t in enumerate(thetas):
        r = np.round(xs * math.cos(t) + ys * math.sin(t)).astype(np.int64) + off
        np.add.at(acc[i], r, 1)
    local = acc == nd.maximum_filter(acc, size=(3, 3), mode="nearest")
    cand = np.argwhere(local & (acc >= min_votes))
    order = np.argsort(-acc[cand[:, 0], cand[:, 1]], kind="stable")
    chosen = []
    for k in order:
        ti, ri = int(cand[k][0]), int(cand[k][1])
        th, rho = math.degrees(thetas[ti]), ri - off
        if any((abs(th - t2) <= 3 and abs(rho - r2) <= 4) or (abs(abs(th - t2) - 180) <= 3 and abs(rho + r2) <= 4) for t2, r2, _ in chosen):
            continue
        chosen.append((th, rho, int(acc[ti, ri])))
        if len(chosen) == count:
            break
    return [{"theta_deg": round(t, 1), "rho_px": float(r), "votes": v} for t, r, v in chosen]


def hough_circles(grey, edges, rmin, rmax, count, sigma=1.0):
    nd = scipy_nd()
    g = nd.gaussian_filter(grey.astype(np.float64), sigma, mode="reflect")
    dx, dy = nd.correlate(g, SOBEL_X, mode="nearest"), nd.correlate(g, SOBEL_X.T, mode="nearest")
    ys, xs = np.nonzero(edges)
    mag = np.hypot(dx[ys, xs], dy[ys, xs])
    ok = mag > 1e-9
    ys, xs = ys[ok], xs[ok]
    ux, uy = dx[ys, xs] / mag[ok], dy[ys, xs] / mag[ok]
    h, w = edges.shape
    radii = list(range(int(rmin), int(rmax) + 1))
    acc = np.zeros((len(radii), h, w), np.int64)
    for k, r in enumerate(radii):
        for sign in (1, -1):
            cx, cy = np.round(xs + sign * r * ux).astype(int), np.round(ys + sign * r * uy).astype(int)
            inside = (cx >= 0) & (cx < w) & (cy >= 0) & (cy < h)
            np.add.at(acc[k], (cy[inside], cx[inside]), 1)
    out = []
    # votes from one circle spread over neighbouring cells by rounding, so pool each 3 x 3 neighbourhood before picking peaks
    flat = nd.uniform_filter(acc.astype(np.float64), size=(1, 3, 3)) * 9
    for _ in range(count):
        k, y, x = np.unravel_index(np.argmax(flat), flat.shape)
        votes = int(round(flat[k, y, x]))
        if votes < 12:
            break
        out.append({"centre_px": [int(x), int(y)], "radius_px": radii[k], "votes": votes})
        # suppress only this circle (nearby centre, nearby radius): concentric circles, as in a ring, are separate answers
        flat[max(0, k - 2):k + 3, max(0, y - 4):y + 5, max(0, x - 4):x + 5] = 0
    return out


# ------------------------------------------------------------------------------------------------ commands

def common_mask(a):
    plane, how = load_ink(a.input, a.mask_from, a.threshold, a.bg, a.invert)
    mask, log = clean_mask(plane, a.threshold, a.open, a.close, a.min_area, parse_fill(a.fill_holes), a.connectivity)
    return plane, mask, how, log


def cmd_trace(a):
    plane, mask, how, log = common_mask(a)
    H, W = mask.shape
    items = contour_tree(np.where(mask, np.maximum(plane, a.threshold), np.minimum(plane, a.threshold - 1e-3)) if a.clean_contours else plane, a.threshold, a.connectivity, a.tolerance)
    comps = components_from_tree(items)
    if not comps:
        raise ValueError("no ink found; check --mask-from, --threshold and --invert")
    paths, rows = [], []
    for k, c in enumerate(comps):
        # marching squares places samples at integer positions; SVG pixel i spans i..i+1, so shift by half a pixel
        polys = [items[c["outer"]]["simple"] + 0.5] + [items[j]["simple"] + 0.5 for j in c["counters"]]
        d = "".join(core.polygon_d(p, True, 2) for p in polys)
        paths.append(f'<path id="c{k}" fill-rule="evenodd" d="{d}"/>')
        rows.append({"id": f"c{k}", "area_px": round(abs(items[c["outer"]]["area"]) - sum(abs(items[j]["area"]) for j in c["counters"]), 1), "counters": len(c["counters"]),
                     "vertices": int(sum(len(p) for p in polys)), "bbox": [round(float(items[c["outer"]]["poly"][:, 0].min()), 1), round(float(items[c["outer"]]["poly"][:, 1].min()), 1),
                                                                         round(float(items[c["outer"]]["poly"][:, 0].max()), 1), round(float(items[c["outer"]]["poly"][:, 1].max()), 1)]})
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}"><g fill="{a.fill}">{"".join(paths)}</g></svg>'
    out = core.write_text(a.output, svg + "\n", a.force, [a.input])
    back = core.render_svg(Path(a.output), W, H)
    iou = core.iou(core.alpha_of(back) >= 0.5, mask)
    findings = [core.finding("PASS" if iou >= 0.97 else "WARN", "trace-fidelity", f"the traced SVG overlaps the source mask {iou:.3f}", iou=round(iou, 4),
                             **({} if iou >= 0.97 else {"fix": "lower --tolerance, or check the threshold"}))]
    verts = sum(r["vertices"] for r in rows)
    findings.append(core.finding("PASS", "simplified", f"{verts} vertices at tolerance {a.tolerance}px; a polygon trace is a recovery of shape, not an editable redraw"))
    return {"tool": TOOL, "status": core.overall(findings), "output": out, "mask": how, "cleaning": log, "components": rows, "findings": findings}


def cmd_analyse(a):
    nd = scipy_nd()
    plane, mask, how, log = common_mask(a)
    lab, n = nd.label(mask, structure(a.connectivity))
    if n == 0:
        raise ValueError("no ink found; check --mask-from, --threshold and --invert")
    bg, nb = nd.label(~mask, structure(4 if a.connectivity == 8 else 8))
    border = set(np.unique(np.concatenate([bg[0], bg[-1], bg[:, 0], bg[:, -1]]))) - {0}
    comps = []
    for i in range(1, n + 1):
        region = lab == i
        ys, xs = np.nonzero(region)
        pts = np.stack([xs + 0.5, ys + 0.5], axis=1)
        hull = core.convex_hull(pts[::max(1, len(pts) // 4000)])
        harea = abs(core.signed_area(hull)) if len(hull) >= 3 else float(region.sum())
        inner = nd.binary_fill_holes(region)
        counters = int(len({int(v) for v in np.unique(bg[inner & ~region])} - {0} - border)) if (inner & ~region).any() else 0
        comps.append({"id": f"c{i - 1}", "area_px": int(region.sum()), "bbox": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1],
                      "centroid": [round(float(xs.mean() + 0.5), 2), round(float(ys.mean() + 0.5), 2)], "counters": counters,
                      "hull_area_px": round(harea, 1), "added_by_hull_px": round(harea - region.sum(), 1), "solidity": round(float(region.sum() / harea), 3) if harea else None})
    findings = []
    out = {"tool": TOOL, "mask": how, "cleaning": log, "connectivity": a.connectivity, "components": comps, "enclosed_background_regions": int(nb - len(border))}
    if a.skeleton:
        sk, radius = medial_thinning(mask)
        sk = prune(sk, a.prune)
        code = neighbour_code(sk)
        deg = np.where(sk, COUNT[code], 0)
        ends = int(((deg == 1) & sk).sum())
        branches = int(((deg >= 3) & sk).sum())
        widths = 2 * radius[sk] + 1
        out["skeleton"] = {"pixels": int(sk.sum()), "end_points": ends, "branch_pixels": branches, "width_px": {"min": round(float(widths.min()), 1) if len(widths) else None,
                           "median": round(float(np.median(widths)), 1) if len(widths) else None, "max": round(float(widths.max()), 1) if len(widths) else None},
                           "pruned_spurs_shorter_than_px": a.prune}
        chains = skeleton_chains(sk)
        out["skeleton"]["chains"] = len(chains)
        if a.centreline_out:
            d = "".join(core.polygon_d(simplify(np.array(c, dtype=float) + 0.5, a.tolerance), False, 2) for c in chains if len(c) > 1)
            out["centreline_written"] = core.write_text(a.centreline_out, d + "\n", a.force, [a.input])
            out["centreline_note"] = "path data in the image's pixel space: give it to mark_motion_builder.py as --centreline together with this image's viewBox"
        if a.skeleton_png:
            from PIL import Image
            img = np.stack([np.where(mask, 210, 255)] * 3, axis=2).astype(np.uint8)
            img[sk] = (220, 30, 30)
            out["skeleton_png"] = core.save_image(Image.fromarray(img), a.skeleton_png, a.force, [a.input])
    if a.hitmiss:
        names = {"endpoints": ["000", "010", "010"], "isolated": ["000", "010", "000"], "corners": ["x00", "110", "x1x"]}
        if a.hitmiss not in names:
            raise ValueError(f"--hitmiss must be one of {sorted(names)}")
        rows = names[a.hitmiss]
        hits = np.array([[c == "1" for c in r] for r in rows])
        misses = np.array([[c == "0" for c in r] for r in rows])
        found = np.zeros_like(mask)
        for k in range(4):
            found |= nd.binary_hit_or_miss(mask, structure1=np.rot90(hits, k), structure2=np.rot90(misses, k))
        ys, xs = np.nonzero(found)
        out["hit_or_miss"] = {"pattern": a.hitmiss, "matches": int(found.sum()), "positions": [[int(x), int(y)] for y, x in zip(ys[:60], xs[:60])]}
    if any(c["added_by_hull_px"] > 0.25 * c["area_px"] for c in comps):
        findings.append(core.finding("WARN", "concave", "a component's hull adds over a quarter of its area; a hull-based collision, mask or box would swallow its concavities"))
    out["findings"], out["status"] = findings, core.overall(findings)
    return out


def cmd_edges(a):
    nd = scipy_nd()
    from PIL import Image
    with Image.open(a.input) as im:
        rgba = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255
    flat = rgba[..., :3] * rgba[..., 3:4] + (1 - rgba[..., 3:4])
    grey = (flat @ np.array([0.299, 0.587, 0.114], dtype=np.float32)) * 255.0
    edges, mag = canny(grey, a.low, a.high, a.sigma)
    out = {"tool": TOOL, "edge_pixels": int(edges.sum()), "thresholds": {"low": a.low, "high": a.high, "sigma": a.sigma, "gradient": "L1 (|dx| + |dy|) on a 0-255 scale"}}
    findings = []
    if a.lines:
        out["lines"] = hough_lines(edges, a.lines, 1.0, a.min_votes)
    if a.circles:
        lo, hi = (int(v) for v in a.circles.split(":"))
        out["circles"] = hough_circles(grey, edges, lo, hi, a.circle_count, a.sigma)
    if a.output:
        out["written"] = core.save_image(Image.fromarray((edges * 255).astype(np.uint8)), a.output, a.force, [a.input])
    if edges.sum() == 0:
        findings.append(core.finding("WARN", "no-edges", "no edge survived the thresholds; lower --high or --low, or reduce --sigma"))
    out["findings"], out["status"] = findings, core.overall(findings)
    return out


def cmd_outline(a):
    nd = scipy_nd()
    from PIL import Image
    plane, mask, how, log = common_mask(a)
    w = core.finite(a.width, "--width", 0.1)
    d_out = nd.distance_transform_edt(~mask)
    d_in = nd.distance_transform_edt(mask)
    if a.side == "outer":
        ring = (~mask) & (d_out <= w)
    elif a.side == "inner":
        ring = mask & (d_in <= w)
    else:
        ring = ((~mask) & (d_out <= w / 2)) | (mask & (d_in <= w / 2))
    col = core.parse_colour(a.colour)
    rgba = np.zeros(mask.shape + (4,), dtype=np.uint8)
    rgba[ring] = [int(round(c * 255)) for c in col[:3]] + [255]
    out = core.save_image(Image.fromarray(rgba), a.output, a.force, [a.input])
    return {"tool": TOOL, "status": "PASS", "output": out, "side": a.side, "width_px": w, "ring_pixels": int(ring.sum()), "mask": how, "cleaning": log, "findings": []}


def cmd_thicken(a):
    nd = scipy_nd()
    from PIL import Image
    plane, mask, how, log = common_mask(a)
    out_mask = thicken(mask, a.rings)
    plain = nd.binary_dilation(mask, structure=np.ones((3, 3), bool), iterations=a.rings)
    n0, n1, n2 = (int(nd.label(m, structure(8))[1]) for m in (mask, out_mask, plain))
    holes = lambda m: int(nd.label(~m, structure(4))[1] - 1)   # background regions less the outside
    rgba = np.zeros(mask.shape + (4,), dtype=np.uint8)
    rgba[out_mask] = [0, 0, 0, 255]
    out = core.save_image(Image.fromarray(rgba), a.output, a.force, [a.input])
    findings = []
    if n1 != n0:
        findings.append(core.finding("FAIL", "regions-merged", f"thickening changed the region count from {n0} to {n1}"))
    return {"tool": TOOL, "status": core.overall(findings), "output": out, "rings": a.rings, "pixels_added": int((out_mask & ~mask).sum()),
            "regions": {"before": n0, "after": n1, "plain_dilation": n2}, "background_regions": {"before": holes(mask), "after": holes(out_mask), "plain_dilation": holes(plain)},
            "mask": how, "cleaning": log, "findings": findings}


# ------------------------------------------------------------------------------------------------ self test

class _A:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def draw_fixture(path):
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (120, 90), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([10, 10, 70, 70], fill=(10, 60, 150, 255))
    d.ellipse([28, 28, 52, 52], fill=(0, 0, 0, 0))
    d.rectangle([85, 15, 105, 35], fill=(200, 50, 40, 255))
    d.line([(85, 60), (110, 80)], fill=(10, 60, 150, 255), width=5)
    im.save(path)


def self_test():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        draw_fixture(td / "m.png")
        base = dict(input=str(td / "m.png"), mask_from="auto", threshold=0.5, bg=None, invert=False, open=0, close=0, min_area=0, fill_holes="none", connectivity=8, force=False)
        r = cmd_analyse(_A(**base, skeleton=True, prune=2, centreline_out=str(td / "c.txt"), skeleton_png=str(td / "sk.png"), hitmiss="corners", tolerance=0.8))
        comps = {c["id"]: c for c in r["components"]}
        assert len(comps) == 3, comps
        ring = max(r["components"], key=lambda c: c["area_px"])
        assert ring["counters"] == 1 and r["enclosed_background_regions"] == 1, r
        assert r["skeleton"]["end_points"] >= 2 and (td / "c.txt").read_text().startswith("M"), r["skeleton"]
        assert r["hit_or_miss"]["matches"] >= 4, r["hit_or_miss"]   # the four convex corners of the square
        r = cmd_analyse(_A(**dict(base, fill_holes="small:100"), skeleton=False, prune=0, centreline_out=None, skeleton_png=None, hitmiss=None, tolerance=0.8))
        assert max(r["components"], key=lambda c: c["area_px"])["counters"] == 1      # the counter is larger than 100 px and is protected
        r = cmd_analyse(_A(**dict(base, fill_holes="small:600"), skeleton=False, prune=0, centreline_out=None, skeleton_png=None, hitmiss=None, tolerance=0.8))
        assert max(r["components"], key=lambda c: c["area_px"])["counters"] == 0
        r = cmd_analyse(_A(**dict(base, fill_holes="small:100", min_area=50), skeleton=False, prune=0, centreline_out=None, skeleton_png=None, hitmiss=None, tolerance=0.8))
        r = cmd_analyse(_A(**dict(base, fill_holes="none", min_area=1000), skeleton=False, prune=0, centreline_out=None, skeleton_png=None, hitmiss=None, tolerance=0.8))
        assert len(r["components"]) == 1 and any("dropped" in x for x in r["cleaning"]), r["cleaning"]
        t = cmd_trace(_A(**base, output=str(td / "t.svg"), tolerance=0.6, fill="#0a3c96", clean_contours=False))
        assert t["status"] in ("PASS", "WARN") and any(f["code"] == "trace-fidelity" and f["details"]["iou"] > 0.97 for f in t["findings"]), t["findings"]
        assert sorted(c["counters"] for c in t["components"]) == [0, 0, 1], t["components"]
        try:
            cmd_trace(_A(**base, output=str(td / "t.svg"), tolerance=0.6, fill="#000", clean_contours=False))
            raise AssertionError("overwrote")
        except FileExistsError:
            pass
        e = cmd_edges(_A(input=str(td / "m.png"), low=40, high=100, sigma=1.0, lines=2, min_votes=15, circles="22:36", circle_count=2, output=str(td / "e.png"), force=False))
        assert e["edge_pixels"] > 100 and e["circles"] and abs(e["circles"][0]["centre_px"][0] - 40) <= 3, e
        o = cmd_outline(_A(**base, output=str(td / "o.png"), side="outer", width=2.0, colour="#ff0000"))
        assert o["ring_pixels"] > 100
        th = cmd_thicken(_A(**base, output=str(td / "th.png"), rings=3))
        assert th["status"] == "PASS" and th["regions"]["after"] == th["regions"]["before"], th
    return {"self_test": "PASS", "checks": 11}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    sp = ap.add_subparsers(dest="cmd")

    def mask_args(p):
        p.add_argument("input", help="PNG, JPG or GIF (first frame)")
        p.add_argument("--mask-from", choices=["auto", "alpha", "luma", "colour"], default="auto", help="auto uses alpha when the image has transparency, else luminance")
        p.add_argument("--threshold", type=float, default=0.5, help="level of the 0..1 ink plane that separates ink from background")
        p.add_argument("--bg", help="background colour for --mask-from colour (default the corners)")
        p.add_argument("--invert", action="store_true")
        p.add_argument("--open", type=int, default=0, help="opening radius: removes specks and thin bridges (foreground)")
        p.add_argument("--close", type=int, default=0, help="closing radius: bridges narrow gaps and fills pinholes")
        p.add_argument("--min-area", type=int, default=0, help="drop components smaller than this many pixels")
        p.add_argument("--fill-holes", default="none", help="none, all, or small:N to fill only counters of at most N pixels (protect the real counters)")
        p.add_argument("--connectivity", type=int, choices=[4, 8], default=8, help="foreground connectivity; the background uses the complementary one")
        p.add_argument("--force", action="store_true")

    p = sp.add_parser("trace", help="trace the mark to an SVG of compound paths and verify it")
    mask_args(p)
    p.add_argument("--output", required=True)
    p.add_argument("--tolerance", type=float, default=0.6, help="Douglas-Peucker tolerance in pixels")
    p.add_argument("--fill", default="#000000")
    p.add_argument("--clean-contours", action="store_true", help="trace the cleaned mask instead of the raw antialiased plane")
    p.set_defaults(fn=cmd_trace)
    p = sp.add_parser("analyse", help="components, counters, hull, skeleton and centreline")
    mask_args(p)
    p.add_argument("--skeleton", action="store_true")
    p.add_argument("--prune", type=int, default=3, help="remove skeleton spurs shorter than this many pixels")
    p.add_argument("--centreline-out", help="write the skeleton as path data for a draw-on mask")
    p.add_argument("--skeleton-png", help="write the skeleton over the mask as a PNG")
    p.add_argument("--hitmiss", help="find end points, isolated pixels or corners with a hit-or-miss match")
    p.add_argument("--tolerance", type=float, default=0.8, help="simplification of the centreline in pixels")
    p.set_defaults(fn=cmd_analyse)
    p = sp.add_parser("edges", help="Canny edges, optional Hough lines and circles")
    p.add_argument("input")
    p.add_argument("--low", type=float, default=40.0, help="low threshold on |dx|+|dy| of a 0-255 image")
    p.add_argument("--high", type=float, default=100.0)
    p.add_argument("--sigma", type=float, default=1.0)
    p.add_argument("--lines", type=int, default=0, help="report the N strongest Hough lines")
    p.add_argument("--min-votes", type=int, default=20)
    p.add_argument("--circles", help="radius range rmin:rmax in pixels for Hough circles")
    p.add_argument("--circle-count", type=int, default=3)
    p.add_argument("--output", help="write the edge map as a PNG")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_edges)
    p = sp.add_parser("outline", help="an outline ring by distance from the mask edge")
    mask_args(p)
    p.add_argument("--output", required=True)
    p.add_argument("--width", type=float, default=2.0, help="ring width in pixels")
    p.add_argument("--side", choices=["outer", "inner", "centred"], default="outer")
    p.add_argument("--colour", default="#000000")
    p.set_defaults(fn=cmd_outline)
    p = sp.add_parser("thicken", help="add rings of pixels without merging regions or closing counters")
    mask_args(p)
    p.add_argument("--output", required=True)
    p.add_argument("--rings", type=int, default=2)
    p.set_defaults(fn=cmd_thicken)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        if not a.cmd:
            ap.error("choose a command or --self-test")
        report = a.fn(a)
        print(json.dumps(report, indent=2, default=core._json_default))
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
