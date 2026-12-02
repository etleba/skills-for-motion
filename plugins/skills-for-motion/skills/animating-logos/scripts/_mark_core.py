#!/usr/bin/env python3
"""Internal engine for the animating-logos scripts. Import only; it has no command line.

It holds what several scripts share:
- atomic, overwrite-protected writes (never over an input, never over an existing file without force);
- an SVG reader: style cascade (presentation attributes, <style> rules, inline style), transforms, <use>,
  basic shapes and full path syntax (arcs become cubics), flattened into contours with fill, stroke and paint;
- a scanline rasteriser with exact horizontal coverage and vertical supersampling, nonzero and even-odd
  fills, strokes (caps, joins, miter limit, dashes), linear and radial gradients, clip paths, masks, group
  opacity, and premultiplied compositing;
- small raster measurements (silhouette, bounds, centroid, IoU) and cubic-bezier easing.

Not rendered, and reported as hazards by the readers: <text> (needs the font), <image>, <foreignObject>,
filters, patterns, markers, blend modes.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

# --------------------------------------------------------------------------------------------- writes


def _target(path, force, sources=()):
    target = Path(path).expanduser().resolve()
    for source in sources:
        if source is not None and target == Path(source).expanduser().resolve():
            raise ValueError(f"output {target} would overwrite an input file")
    if target.exists() and not force:
        raise FileExistsError(f"output exists: {target}; pass --force to replace it")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _replace(temp, target, attempts=6, delay=0.05):
    """os.replace, retried briefly on Windows, where a virus scanner or indexer can hold a file just written."""
    for attempt in range(attempts):
        try:
            os.replace(temp, target)
            return
        except PermissionError:
            if os.name != "nt" or attempt == attempts - 1:
                raise
            time.sleep(delay * (attempt + 1))


def write_bytes(path, data, force=False, sources=()):
    target = _target(path, force, sources)
    handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        _replace(temp_name, target)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return str(target)


def write_text(path, text, force=False, sources=()):
    return write_bytes(path, text.encode("utf-8"), force, sources)


def save_image(image, path, force=False, sources=(), **save_args):
    target = _target(path, force, sources)
    fmt = save_args.pop("format", None) or {".png": "PNG", ".gif": "GIF", ".webp": "WEBP"}.get(target.suffix.lower())
    if fmt is None:
        raise ValueError(f"cannot infer image format from {target.name}; use .png, .gif or .webp")
    handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    os.close(handle)
    try:
        image.save(temp_name, format=fmt, **save_args)
        _replace(temp_name, target)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return str(target)


def emit_json(obj, output=None, force=False, sources=()):
    text = json.dumps(obj, indent=2, sort_keys=True, default=_json_default) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def _json_default(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (set, tuple)):
        return list(value)
    raise TypeError(f"not JSON serialisable: {type(value).__name__}")


def load_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("input JSON root must be an object")
    return data


SEVERITY = {"PASS": 0, "WARN": 1, "FAIL": 2}


def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def overall(findings):
    return max((f["status"] for f in findings), key=lambda s: SEVERITY[s], default="PASS")


def finite(value, name, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}")
    return value


# --------------------------------------------------------------------------------------------- colour

NAMED = {
    "black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
    "yellow": (255, 255, 0), "orange": (255, 165, 0), "purple": (128, 0, 128), "gray": (128, 128, 128),
    "grey": (128, 128, 128), "silver": (192, 192, 192), "cyan": (0, 255, 255), "magenta": (255, 0, 255),
    "lime": (0, 255, 0), "navy": (0, 0, 128), "teal": (0, 128, 128), "maroon": (128, 0, 0), "olive": (128, 128, 0),
    "pink": (255, 192, 203), "brown": (165, 42, 42), "gold": (255, 215, 0), "crimson": (220, 20, 60),
    "tomato": (255, 99, 71), "coral": (255, 127, 80), "indigo": (75, 0, 130), "violet": (238, 130, 238),
    "transparent": None,
}


def parse_colour(text, current=(0.0, 0.0, 0.0, 1.0)):
    """Return (r, g, b, a) floats in 0..1, None for 'none', or the string 'url' for paint servers."""
    t = str(text).strip().lower()
    if t in ("", "none"):
        return None
    if t == "currentcolor":
        return current
    if t.startswith("url("):
        return "url"
    if t in NAMED:
        v = NAMED[t]
        return None if v is None else (v[0] / 255, v[1] / 255, v[2] / 255, 1.0)
    m = re.fullmatch(r"#([0-9a-f]{3,8})", t)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) == 6:
            h += "ff"
        if len(h) == 8:
            return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4, 6))
    m = re.fullmatch(r"rgba?\(([^)]*)\)", t)
    if m:
        parts = [p for p in re.split(r"[ ,/]+", m.group(1).strip()) if p]
        vals = []
        for i, p in enumerate(parts[:4]):
            if p.endswith("%"):
                f = float(p[:-1]) / 100
                vals.append(f if i == 3 else f)
            else:
                f = float(p)
                vals.append(f if i == 3 else f / 255)
        while len(vals) < 3:
            vals.append(0.0)
        a = vals[3] if len(vals) > 3 else 1.0
        return (vals[0], vals[1], vals[2], a)
    raise ValueError(f"unsupported colour: {text!r}")


def to_hex(rgb):
    return "#" + "".join(f"{int(round(max(0, min(1, c)) * 255)):02x}" for c in rgb[:3])


# --------------------------------------------------------------------------------------------- transforms


def identity():
    return np.eye(3)


def translate(tx, ty):
    return np.array([[1, 0, tx], [0, 1, ty], [0, 0, 1.0]])


def scale_m(sx, sy=None):
    sy = sx if sy is None else sy
    return np.array([[sx, 0, 0], [0, sy, 0], [0, 0, 1.0]])


def rotate_m(deg, cx=0.0, cy=0.0):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    r = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
    return translate(cx, cy) @ r @ translate(-cx, -cy)


def parse_transform(text):
    m = identity()
    if not text:
        return m
    for name, args in re.findall(r"([a-zA-Z]+)\s*\(([^)]*)\)", text):
        v = [float(x) for x in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", args)]
        name = name.lower()
        if name == "matrix" and len(v) == 6:
            t = np.array([[v[0], v[2], v[4]], [v[1], v[3], v[5]], [0, 0, 1.0]])
        elif name == "translate":
            t = translate(v[0], v[1] if len(v) > 1 else 0.0)
        elif name == "scale":
            t = scale_m(v[0], v[1] if len(v) > 1 else v[0])
        elif name == "rotate":
            t = rotate_m(v[0], v[1] if len(v) > 2 else 0.0, v[2] if len(v) > 2 else 0.0)
        elif name == "skewx":
            t = np.array([[1, math.tan(math.radians(v[0])), 0], [0, 1, 0], [0, 0, 1.0]])
        elif name == "skewy":
            t = np.array([[1, 0, 0], [math.tan(math.radians(v[0])), 1, 0], [0, 0, 1.0]])
        else:
            raise ValueError(f"unsupported transform {name}({args})")
        m = m @ t
    return m


def apply_m(m, pts):
    pts = np.asarray(pts, dtype=float)
    if pts.size == 0:
        return pts.reshape(0, 2)
    return pts @ m[:2, :2].T + m[:2, 2]


def mat_scale(m):
    return math.sqrt(abs(np.linalg.det(m[:2, :2]))) or 1.0


def matrix_to_svg(m):
    return f"matrix({m[0,0]:.6g} {m[1,0]:.6g} {m[0,1]:.6g} {m[1,1]:.6g} {m[0,2]:.6g} {m[1,2]:.6g})"


# --------------------------------------------------------------------------------------------- path syntax

_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


class Subpath:
    """One subpath: start point, segments [('L', p) | ('C', p1, p2, p3) | ('Q', p1, p2)], closed flag."""

    def __init__(self, start):
        self.start = (float(start[0]), float(start[1]))
        self.segs = []
        self.closed = False


def _arc_to_cubics(p0, rx, ry, phi, large, sweep, p1):
    x1, y1 = p0
    x2, y2 = p1
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [("L", (x2, y2))]
    rx, ry = abs(rx), abs(ry)
    phi_r = math.radians(phi % 360)
    c, s = math.cos(phi_r), math.sin(phi_r)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = c * dx + s * dy, -s * dx + c * dy
    lam = (x1p ** 2) / (rx ** 2) + (y1p ** 2) / (ry ** 2)
    if lam > 1:
        k = math.sqrt(lam)
        rx, ry = rx * k, ry * k
    num = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    den = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    coef = math.sqrt(max(0.0, num / den)) if den else 0.0
    if bool(large) == bool(sweep):
        coef = -coef
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    cx, cy = c * cxp - s * cyp + (x1 + x2) / 2, s * cxp + c * cyp + (y1 + y2) / 2

    def angle(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a

    th1 = angle(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dth = angle((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dth > 0:
        dth -= 2 * math.pi
    elif sweep and dth < 0:
        dth += 2 * math.pi
    n = max(1, int(math.ceil(abs(dth) / (math.pi / 2) - 1e-9)))
    delta = dth / n
    t = 4 / 3 * math.tan(delta / 4)
    out = []
    a = th1
    for _ in range(n):
        ca, sa = math.cos(a), math.sin(a)
        cb, sb = math.cos(a + delta), math.sin(a + delta)
        q1 = (ca - t * sa, sa + t * ca)
        q2 = (cb + t * sb, sb - t * cb)
        q3 = (cb, sb)
        pts = []
        for qx, qy in (q1, q2, q3):
            ex, ey = qx * rx, qy * ry
            pts.append((c * ex - s * ey + cx, s * ex + c * ey + cy))
        out.append(("C", pts[0], pts[1], pts[2]))
        a += delta
    # snap the last point to the exact endpoint
    last = out[-1]
    out[-1] = ("C", last[1], last[2], (x2, y2))
    return out


def parse_path(d):
    """Parse path data into a list of Subpath (absolute coordinates, arcs as cubics)."""
    s = d or ""
    pos = 0
    n = len(s)
    subs = []
    cur = None
    cx = cy = 0.0
    sx = sy = 0.0
    prev_cmd = ""
    last_c2 = None
    last_q = None
    cmd = ""

    def skip():
        nonlocal pos
        while pos < n and s[pos] in " \t\r\n,":
            pos += 1

    def number():
        nonlocal pos
        skip()
        m = _NUM.match(s, pos)
        if not m:
            raise ValueError(f"path data: number expected at {pos}: {s[pos:pos + 12]!r}")
        pos = m.end()
        return float(m.group(0))

    def flag():
        nonlocal pos
        skip()
        if pos < n and s[pos] in "01":
            v = int(s[pos])
            pos += 1
            return v
        raise ValueError(f"path data: arc flag expected at {pos}")

    def more():
        skip()
        return pos < n and (s[pos] in "+-.0123456789")

    while True:
        skip()
        if pos >= n:
            break
        if s[pos].isalpha():
            cmd = s[pos]
            pos += 1
        elif not cmd:
            raise ValueError("path data must start with a command")
        rel = cmd.islower()
        up = cmd.upper()
        if up == "Z":
            if cur is not None:
                cur.closed = True
                cx, cy = sx, sy
                cur = None
            last_c2 = last_q = None
            prev_cmd = "Z"
            cmd = "Z" if not more() else cmd
            if more():
                raise ValueError("path data: numbers after Z")
            continue
        first = True
        while first or more():
            first = False
            if up == "M":
                x, y = number(), number()
                if rel:
                    x, y = x + cx, y + cy
                cur = Subpath((x, y))
                subs.append(cur)
                cx, cy = x, y
                sx, sy = x, y
                cmd = "l" if rel else "L"
                up = "L"
                rel = cmd.islower()
                last_c2 = last_q = None
                prev_cmd = "M"
                continue
            if cur is None:
                cur = Subpath((cx, cy))
                subs.append(cur)
                sx, sy = cx, cy
            if up == "L":
                x, y = number(), number()
                if rel:
                    x, y = x + cx, y + cy
                cur.segs.append(("L", (x, y)))
                cx, cy = x, y
                last_c2 = last_q = None
            elif up == "H":
                x = number()
                x = x + cx if rel else x
                cur.segs.append(("L", (x, cy)))
                cx = x
                last_c2 = last_q = None
            elif up == "V":
                y = number()
                y = y + cy if rel else y
                cur.segs.append(("L", (cx, y)))
                cy = y
                last_c2 = last_q = None
            elif up == "C":
                v = [number() for _ in range(6)]
                if rel:
                    v = [v[0] + cx, v[1] + cy, v[2] + cx, v[3] + cy, v[4] + cx, v[5] + cy]
                cur.segs.append(("C", (v[0], v[1]), (v[2], v[3]), (v[4], v[5])))
                last_c2 = (v[2], v[3])
                cx, cy = v[4], v[5]
                last_q = None
            elif up == "S":
                v = [number() for _ in range(4)]
                if rel:
                    v = [v[0] + cx, v[1] + cy, v[2] + cx, v[3] + cy]
                p1 = (2 * cx - last_c2[0], 2 * cy - last_c2[1]) if last_c2 else (cx, cy)
                cur.segs.append(("C", p1, (v[0], v[1]), (v[2], v[3])))
                last_c2 = (v[0], v[1])
                cx, cy = v[2], v[3]
                last_q = None
            elif up == "Q":
                v = [number() for _ in range(4)]
                if rel:
                    v = [v[0] + cx, v[1] + cy, v[2] + cx, v[3] + cy]
                cur.segs.append(("Q", (v[0], v[1]), (v[2], v[3])))
                last_q = (v[0], v[1])
                cx, cy = v[2], v[3]
                last_c2 = None
            elif up == "T":
                x, y = number(), number()
                if rel:
                    x, y = x + cx, y + cy
                p1 = (2 * cx - last_q[0], 2 * cy - last_q[1]) if last_q else (cx, cy)
                cur.segs.append(("Q", p1, (x, y)))
                last_q = p1
                cx, cy = x, y
                last_c2 = None
            elif up == "A":
                rx, ry, rot = number(), number(), number()
                large, sweep = flag(), flag()
                x, y = number(), number()
                if rel:
                    x, y = x + cx, y + cy
                cur.segs.extend(_arc_to_cubics((cx, cy), rx, ry, rot, large, sweep, (x, y)))
                cx, cy = x, y
                last_c2 = last_q = None
            else:
                raise ValueError(f"unsupported path command {cmd!r}")
            prev_cmd = up
    return [sp for sp in subs if sp.segs or sp.closed]


def flatten_subpath(sp, tol):
    """Flatten to an (N, 2) array. For a closed subpath the closing point is not repeated."""
    pts = [np.array(sp.start, dtype=float)]
    cur = pts[0]
    for seg in sp.segs:
        if seg[0] == "L":
            p = np.array(seg[1], dtype=float)
            pts.append(p)
            cur = p
        elif seg[0] == "C":
            p1, p2, p3 = (np.array(q, dtype=float) for q in seg[1:])
            m = max(np.linalg.norm(cur - 2 * p1 + p2), np.linalg.norm(p1 - 2 * p2 + p3))
            nseg = int(min(256, max(2, math.ceil(math.sqrt(6 * m / (8 * tol)))) if m > 0 else 2))
            t = np.linspace(0, 1, nseg + 1)[1:, None]
            curve = ((1 - t) ** 3) * cur + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3
            pts.extend(curve)
            cur = p3
        else:
            p1, p2 = (np.array(q, dtype=float) for q in seg[1:])
            m = np.linalg.norm(cur - 2 * p1 + p2)
            nseg = int(min(256, max(2, math.ceil(math.sqrt(2 * m / (8 * tol)))) if m > 0 else 2))
            t = np.linspace(0, 1, nseg + 1)[1:, None]
            curve = ((1 - t) ** 2) * cur + 2 * (1 - t) * t * p1 + t * t * p2
            pts.extend(curve)
            cur = p2
    arr = np.array(pts)
    if sp.closed and len(arr) > 1 and np.allclose(arr[0], arr[-1]):
        arr = arr[:-1]
    return arr


def subpath_to_d(sp, precision=3):
    f = lambda v: f"{v:.{precision}f}".rstrip("0").rstrip(".") if "." in f"{v:.{precision}f}" else f"{v:.{precision}f}"
    q = lambda p: f"{f(p[0])} {f(p[1])}"
    out = [f"M{q(sp.start)}"]
    for seg in sp.segs:
        out.append(seg[0] + " ".join(q(p) for p in seg[1:]))
    if sp.closed:
        out.append("Z")
    return "".join(out)


def polygon_d(points, closed=True, precision=3):
    f = lambda v: (f"{v:.{precision}f}".rstrip("0").rstrip(".") or "0")
    pts = list(points)
    if not pts:
        return ""
    d = "M" + f"{f(pts[0][0])} {f(pts[0][1])}" + "".join(f"L{f(p[0])} {f(p[1])}" for p in pts[1:])
    return d + ("Z" if closed else "")


def transform_subpath(sp, m):
    out = Subpath(apply_m(m, [sp.start])[0])
    for seg in sp.segs:
        pts = apply_m(m, seg[1:])
        out.segs.append((seg[0],) + tuple((float(p[0]), float(p[1])) for p in pts))
    out.closed = sp.closed
    return out


# --------------------------------------------------------------------------------------------- polygon measures


def signed_area(pts):
    p = np.asarray(pts, dtype=float)
    if len(p) < 3:
        return 0.0
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def polygon_centroid(pts):
    p = np.asarray(pts, dtype=float)
    a = signed_area(p)
    if abs(a) < 1e-12:
        return p.mean(axis=0) if len(p) else np.zeros(2)
    x, y = p[:, 0], p[:, 1]
    cr = x * np.roll(y, -1) - np.roll(x, -1) * y
    cx = np.sum((x + np.roll(x, -1)) * cr) / (6 * a)
    cy = np.sum((y + np.roll(y, -1)) * cr) / (6 * a)
    return np.array([cx, cy])


def polyline_length(pts, closed=False):
    p = np.asarray(pts, dtype=float)
    if len(p) < 2:
        return 0.0
    d = np.diff(p, axis=0)
    total = float(np.sum(np.hypot(d[:, 0], d[:, 1])))
    if closed:
        total += float(np.hypot(*(p[0] - p[-1])))
    return total


def point_in_polygon(pt, poly):
    x, y = pt
    p = np.asarray(poly, dtype=float)
    x0, y0 = p[:, 0], p[:, 1]
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    cond = (y0 > y) != (y1 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = (x1 - x0) * (y - y0) / (y1 - y0) + x0
    return bool(np.sum(cond & (x < xi)) % 2)


def convex_hull(points):
    pts = sorted(set((float(x), float(y)) for x, y in points))
    if len(pts) <= 2:
        return np.array(pts)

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
    return np.array(lower[:-1] + upper[:-1])


def contour_nesting(contours, rule):
    """Return (innermost containing contour or None, is_hole) per contour, judged by the fill rule.

    A contour is a hole when the area just outside it is filled and the area inside it is not.
    """
    n = len(contours)
    areas = [abs(signed_area(c)) for c in contours]
    signs = [1 if signed_area(c) >= 0 else -1 for c in contours]
    contain = []
    for i in range(n):
        probe = contours[i][len(contours[i]) // 2]
        contain.append([j for j in range(n) if j != i and areas[j] > areas[i] and point_in_polygon(probe, contours[j])])
    parent = [min(c, key=lambda j: areas[j]) if c else None for c in contain]
    hole = []
    for i in range(n):
        if rule == "evenodd":
            before = len(contain[i]) % 2 == 1
            after = not before
        else:
            w = sum(signs[j] for j in contain[i])
            before, after = w != 0, (w + signs[i]) != 0
        hole.append(before and not after)
    return parent, hole


def drawable_components(d, tol):
    """Vector components of one drawable: an outer contour with its counters and analytic features.

    Each component has: area, cx, cy, perimeter, holes (count), bbox, basis ('fill' or 'stroke'),
    outer (points) and counters (list of points), all in root user space.
    """
    out = []
    contours = drawable_contours(d, tol)
    st = d.style
    filled = (st.get("fill", "black") or "black").strip().lower() != "none"
    stroked = (st.get("stroke", "none") or "none").strip().lower() != "none"
    closed = [c["points"] for c in contours if c["closed"] and len(c["points"]) >= 3]
    rule = st.get("fill-rule", "nonzero")
    if filled and closed:
        parent, hole = contour_nesting(closed, rule)
        owner = {}
        for i in range(len(closed)):
            if not hole[i]:
                owner[i] = i
        for i in range(len(closed)):
            if hole[i]:
                k = parent[i]
                while k is not None and hole[k]:
                    k = parent[k]
                owner[i] = k if k is not None else i
        for outer in sorted(set(owner.values())):
            holes = [i for i in owner if owner[i] == outer and i != outer and hole[i]]
            a_out = abs(signed_area(closed[outer]))
            area = a_out - sum(abs(signed_area(closed[h])) for h in holes)
            c_out = polygon_centroid(closed[outer])
            cx, cy = c_out[0] * a_out, c_out[1] * a_out
            for h in holes:
                ah = abs(signed_area(closed[h]))
                ch = polygon_centroid(closed[h])
                cx -= ch[0] * ah
                cy -= ch[1] * ah
            if area <= 1e-12:
                continue
            per = polyline_length(closed[outer], True) + sum(polyline_length(closed[h], True) for h in holes)
            p = closed[outer]
            out.append({"area": area, "cx": cx / area, "cy": cy / area, "perimeter": per, "holes": len(holes),
                        "bbox": [float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max())],
                        "basis": "fill", "closed": True, "outer": p, "counters": [closed[h] for h in holes]})
    elif stroked and contours:
        width = _length(st.get("stroke-width", "1"), 1.0, 1.0) * mat_scale(d.matrix)
        for c in contours:
            p = c["points"]
            length = polyline_length(p, c["closed"])
            if length <= 0:
                continue
            ctr = p.mean(axis=0)
            out.append({"area": length * width, "cx": float(ctr[0]), "cy": float(ctr[1]), "perimeter": 2 * length,
                        "holes": 1 if (c["closed"] and len(p) >= 3) else 0,
                        "bbox": [float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max())],
                        "basis": "stroke", "closed": bool(c["closed"]), "outer": p, "counters": []})
    return out


def vector_components(doc, tol=None):
    """Every vector component of the document in paint order, labelled by its drawable's id."""
    tol = tol or tolerance_for(doc)
    comps = []
    for d in iter_drawables(doc):
        cs = drawable_components(d, tol)
        label = d.id or f"{d.tag}[{d.order}]"
        for k, c in enumerate(cs):
            c["id"] = f"{label}/{k}" if len(cs) > 1 else label
            c["source"] = label
            c["drawable"] = d
            comps.append(c)
    return comps


def segments_self_intersections(poly, closed=True):
    """Count proper crossings between non-adjacent segments of a polyline or polygon."""
    p = np.asarray(poly, dtype=float)
    n = len(p)
    if n < 4:
        return 0
    a = p[:-1] if not closed else p
    b = p[1:] if not closed else np.roll(p, -1, axis=0)
    m = len(a)
    ax, ay, bx, by = a[:, 0], a[:, 1], b[:, 0], b[:, 1]

    def orient(px, py, qx, qy, rx, ry):
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)

    i, j = np.triu_indices(m, 2)
    if closed:
        keep = ~((i == 0) & (j == m - 1))
        i, j = i[keep], j[keep]
    o1 = orient(ax[i], ay[i], bx[i], by[i], ax[j], ay[j])
    o2 = orient(ax[i], ay[i], bx[i], by[i], bx[j], by[j])
    o3 = orient(ax[j], ay[j], bx[j], by[j], ax[i], ay[i])
    o4 = orient(ax[j], ay[j], bx[j], by[j], bx[i], by[i])
    return int(np.sum((o1 * o2 < 0) & (o3 * o4 < 0)))


def assign_rectangular(cost, unmatched_cost):
    """Optimal assignment of n sources to m targets where any item may stay unmatched at a fixed cost.

    Returns (pairs [(i, j)], unmatched sources, unmatched targets, total cost). Hungarian algorithm on the
    (n+m) square matrix [[C, diag(u)], [diag(u), 0]].
    """
    C = np.asarray(cost, dtype=float)
    n, m = C.shape
    N = n + m
    big = 1e6
    M = np.zeros((N, N))
    M[:n, :m] = C
    M[:n, m:] = big
    M[n:, :m] = big
    for i in range(n):
        M[i, m + i] = unmatched_cost
    for j in range(m):
        M[n + j, j] = unmatched_cost
    # Hungarian algorithm with potentials (rows 1..N)
    INF = float("inf")
    u = np.zeros(N + 1)
    v = np.zeros(N + 1)
    p = np.zeros(N + 1, dtype=int)
    way = np.zeros(N + 1, dtype=int)
    for i in range(1, N + 1):
        p[0] = i
        j0 = 0
        minv = np.full(N + 1, INF)
        used = np.zeros(N + 1, dtype=bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            for j in range(1, N + 1):
                if not used[j]:
                    cur = M[i0 - 1, j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(N + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    pairs, un_s, un_t = [], [], []
    col_of_row = {p[j] - 1: j - 1 for j in range(1, N + 1)}
    total = 0.0
    for i in range(n):
        j = col_of_row[i]
        if j < m:
            pairs.append((i, j))
            total += C[i, j]
        else:
            un_s.append(i)
            total += unmatched_cost
    matched_t = {j for _, j in pairs}
    un_t = [j for j in range(m) if j not in matched_t]
    total += unmatched_cost * len(un_t)
    return pairs, un_s, un_t, float(total)


# --------------------------------------------------------------------------------------------- stroke geometry


def _circle(c, r, n=14):
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a)], axis=1)


def apply_dash(pts, closed, dashes, offset=0.0):
    """Split a polyline into 'on' pieces of a dash pattern; returns a list of open polylines."""
    p = np.asarray(pts, dtype=float)
    if closed and len(p) > 1:
        p = np.vstack([p, p[:1]])
    pattern = [d for d in dashes]
    if len(pattern) % 2:
        pattern = pattern * 2
    total_pat = sum(pattern)
    if total_pat <= 0 or len(p) < 2:
        return [p]
    seglen = np.hypot(*np.diff(p, axis=0).T)
    # position within the pattern
    idx, phase = 0, offset % total_pat
    while phase >= pattern[idx]:
        phase -= pattern[idx]
        idx = (idx + 1) % len(pattern)
    remain = pattern[idx] - phase
    on = idx % 2 == 0
    pieces = []
    current = [p[0]] if on else None
    for i, L in enumerate(seglen):
        a, b = p[i], p[i + 1]
        pos = 0.0
        while L - pos > remain + 1e-12:
            pos += remain
            q = a + (b - a) * (pos / L if L else 0)
            if on and current is not None:
                current.append(q)
                pieces.append(np.array(current))
                current = None
            else:
                current = [q]
            idx = (idx + 1) % len(pattern)
            on = idx % 2 == 0
            remain = pattern[idx]
            if remain <= 0:
                remain = 1e-9
        remain -= (L - pos)
        if on and current is not None:
            current.append(b)
    if on and current is not None and len(current) > 1:
        pieces.append(np.array(current))
    return pieces


def stroke_polygons(pts, closed, width, cap="butt", join="miter", miter_limit=4.0, circle_n=14):
    """Polygons whose nonzero union is the stroke of a polyline, in the polyline's own space."""
    P = np.asarray(pts, dtype=float)
    if len(P) > 1:
        keep = [0] + [i for i in range(1, len(P)) if np.hypot(*(P[i] - P[i - 1])) > 1e-12]
        P = P[keep]
        if closed and len(P) > 1 and np.hypot(*(P[0] - P[-1])) < 1e-12:
            P = P[:-1]
    hw = width / 2.0
    polys = []
    if len(P) == 1:
        if cap == "round":
            polys.append(_circle(P[0], hw, circle_n))
        return polys
    if len(P) < 2:
        return polys
    n = len(P)
    seg_count = n if closed else n - 1
    dirs = []
    for i in range(seg_count):
        a, b = P[i], P[(i + 1) % n]
        d = b - a
        L = np.hypot(*d)
        dirs.append(d / L)
    for i in range(seg_count):
        a, b = P[i].copy(), P[(i + 1) % n].copy()
        d = dirs[i]
        if not closed and cap == "square":
            if i == 0:
                a = a - d * hw
            if i == seg_count - 1:
                b = b + d * hw
        nr = np.array([-d[1], d[0]]) * hw
        polys.append(np.array([a + nr, b + nr, b - nr, a - nr]))
    verts = range(n) if closed else range(1, n - 1)
    for i in verts:
        d0, d1 = dirs[(i - 1) % seg_count], dirs[i % seg_count]
        v = P[i]
        cross = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(cross) < 1e-9 and np.dot(d0, d1) > 0:
            continue
        if join == "round":
            polys.append(_circle(v, hw, circle_n))
            continue
        side = -1.0 if cross > 0 else 1.0
        n0 = np.array([-d0[1], d0[0]]) * side
        n1 = np.array([-d1[1], d1[0]]) * side
        o0, o1 = v + n0 * hw, v + n1 * hw
        tri = [v, o0, o1]
        if join == "miter":
            cos_t = float(np.clip(np.dot(n0, n1), -1, 1))
            denom = 1 + cos_t
            if denom > 1e-9:
                ratio = math.sqrt(2.0 / denom)   # miter length over stroke width = 1 / sin(half the joint angle)
                if ratio <= miter_limit:
                    tip = v + (n0 + n1) * hw / denom
                    tri = [v, o0, tip, o1]
        polys.append(np.array(tri))
    if not closed and cap == "round":
        polys.append(_circle(P[0], hw, circle_n))
        polys.append(_circle(P[-1], hw, circle_n))
    return polys


# --------------------------------------------------------------------------------------------- rasteriser


def fill_coverage(polys, width, height, rule="nonzero", ss=4):
    """Coverage in [0,1] (float32, height x width) of polygons given in pixel coordinates."""
    W, H = int(width), int(height)
    edges = []
    for poly in polys:
        p = np.asarray(poly, dtype=float)
        if len(p) < 3:
            continue
        q = np.roll(p, -1, axis=0)
        edges.append(np.concatenate([p, q], axis=1))
    if not edges:
        return np.zeros((H, W), dtype=np.float32)
    E = np.concatenate(edges, axis=0)
    x0, y0, x1, y1 = E[:, 0], E[:, 1], E[:, 2], E[:, 3]
    keep = y0 != y1
    x0, y0, x1, y1 = x0[keep], y0[keep], x1[keep], y1[keep]
    if len(x0) == 0:
        return np.zeros((H, W), dtype=np.float32)
    wind = np.where(y1 > y0, 1, -1)
    ylo, yhi = np.minimum(y0, y1), np.maximum(y0, y1)
    kmin = np.ceil(ylo * ss - 0.5).astype(np.int64)
    kmax = np.ceil(yhi * ss - 0.5).astype(np.int64) - 1
    kmin = np.maximum(kmin, 0)
    kmax = np.minimum(kmax, H * ss - 1)
    cnt = np.maximum(kmax - kmin + 1, 0)
    total = int(cnt.sum())
    if total == 0:
        return np.zeros((H, W), dtype=np.float32)
    eidx = np.repeat(np.arange(len(cnt)), cnt)
    start = np.cumsum(cnt) - cnt
    k = np.arange(total) - np.repeat(start, cnt) + np.repeat(kmin, cnt)
    ys = (k + 0.5) / ss
    xs = x0[eidx] + (ys - y0[eidx]) * (x1[eidx] - x0[eidx]) / (y1[eidx] - y0[eidx])
    w = wind[eidx]
    order = np.lexsort((xs, k))
    k, xs, w = k[order], xs[order], w[order]
    cw = np.cumsum(w)
    group_start = np.r_[True, k[1:] != k[:-1]]
    gs_idx = np.flatnonzero(group_start)
    base = np.repeat(cw[gs_idx] - w[gs_idx], np.diff(np.r_[gs_idx, len(k)]))
    wn = cw - base
    if rule == "evenodd":
        pos = np.arange(len(k)) - np.repeat(gs_idx, np.diff(np.r_[gs_idx, len(k)]))
        inside = (pos % 2) == 0
    else:
        inside = wn != 0
    same = np.r_[k[1:] == k[:-1], False]
    sel = inside & same
    a = np.clip(xs[sel], 0, W)
    b = np.clip(xs[np.flatnonzero(sel) + 1], 0, W)
    row = k[sel] // ss
    ok = b > a
    a, b, row = a[ok], b[ok], row[ok]
    ia, ib = np.floor(a).astype(np.int64), np.floor(b).astype(np.int64)
    stride = W + 2
    acc = np.zeros(H * stride, dtype=np.float64)
    diff = np.zeros(H * stride, dtype=np.float64)
    inv = 1.0 / ss
    same_px = ia == ib
    # spans inside one pixel
    idx = row[same_px] * stride + ia[same_px]
    acc += np.bincount(idx, weights=(b - a)[same_px] * inv, minlength=H * stride)
    multi = ~same_px
    r2, a2, b2, ia2, ib2 = row[multi], a[multi], b[multi], ia[multi], ib[multi]
    acc += np.bincount(r2 * stride + ia2, weights=(ia2 + 1 - a2) * inv, minlength=H * stride)
    acc += np.bincount(r2 * stride + ib2, weights=(b2 - ib2) * inv, minlength=H * stride)
    diff += np.bincount(r2 * stride + ia2 + 1, weights=np.full(len(r2), inv), minlength=H * stride)
    diff -= np.bincount(r2 * stride + ib2, weights=np.full(len(r2), inv), minlength=H * stride)
    acc = acc.reshape(H, stride)
    diff = np.cumsum(diff.reshape(H, stride), axis=1)
    cov = (acc + diff)[:, :W]
    return np.clip(cov, 0, 1).astype(np.float32)


# --------------------------------------------------------------------------------------------- SVG document

NON_RENDERED = {"defs", "symbol", "clippath", "mask", "marker", "pattern", "lineargradient", "radialgradient",
                "style", "title", "desc", "metadata", "script", "filter", "font", "namedview"}
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
INHERITED = {"fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-linecap",
             "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray", "stroke-dashoffset", "color",
             "visibility", "clip-rule", "font-family", "font-size", "font-weight", "text-anchor"}
PRESENTATION = INHERITED | {"opacity", "display", "mask", "clip-path", "filter", "mix-blend-mode", "transform",
                            "stop-color", "stop-opacity", "vector-effect", "paint-order"}
UNSUPPORTED_TAGS = {"image": "raster image element", "foreignobject": "foreignObject", "text": "live text",
                    "pattern": "pattern paint", "filter": "filter", "marker": "marker", "switch": "switch"}


def local(tag):
    return tag.split("}")[-1].lower() if isinstance(tag, str) else ""


def _num(text, default=0.0):
    if text is None:
        return default
    m = _NUM.search(str(text))
    return float(m.group(0)) if m else default


def _length(text, ref, default=0.0):
    if text is None:
        return default
    t = str(text).strip()
    v = _num(t, default)
    if t.endswith("%"):
        return v / 100 * ref
    if t.endswith("pt"):
        return v * 4 / 3
    if t.endswith("em"):
        return v * 16
    if t.endswith("in"):
        return v * 96
    if t.endswith("cm"):
        return v * 96 / 2.54
    if t.endswith("mm"):
        return v * 96 / 25.4
    return v


def _selector_match(sel, elem):
    sel = sel.strip()
    if sel == "*":
        return 0
    m = re.fullmatch(r"([a-zA-Z0-9_-]*)((?:[.#][a-zA-Z0-9_-]+)*)", sel)
    if not m:
        return None
    tag, rest = m.group(1), m.group(2)
    spec = 0
    if tag:
        if tag.lower() != local(elem.tag):
            return None
        spec += 1
    for kind, name in re.findall(r"([.#])([a-zA-Z0-9_-]+)", rest):
        if kind == "#":
            if elem.get("id") != name:
                return None
            spec += 100
        else:
            if name not in (elem.get("class") or "").split():
                return None
            spec += 10
    return spec


class Doc:
    """A parsed SVG with helpers; elements keep their ElementTree identity."""

    def __init__(self, root, source=None):
        self.root = root
        self.source = source
        self.ids = {}
        self.rules = []
        self.hazards = []
        self.warnings = []
        for el in root.iter():
            i = el.get("id")
            if i:
                self.ids.setdefault(i, el)
        for el in root.iter():
            if local(el.tag) == "style":
                self._parse_css("".join(el.itertext()))
        vb = root.get("viewBox")
        self.view_box = None
        if vb:
            v = [float(x) for x in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", vb)]
            if len(v) == 4 and v[2] > 0 and v[3] > 0:
                self.view_box = tuple(v)
        w, h = root.get("width"), root.get("height")
        self.width = _length(w, self.view_box[2] if self.view_box else 100.0, 0.0) if w and not str(w).endswith("%") else None
        self.height = _length(h, self.view_box[3] if self.view_box else 100.0, 0.0) if h and not str(h).endswith("%") else None
        if self.view_box is None:
            self.view_box = (0.0, 0.0, self.width or 100.0, self.height or 100.0)
            self.view_box_declared = False
        else:
            self.view_box_declared = True
        if not self.width and not self.height:
            self.width, self.height = self.view_box[2], self.view_box[3]
        elif not self.width:
            self.width = self.height * self.view_box[2] / self.view_box[3]
        elif not self.height:
            self.height = self.width * self.view_box[3] / self.view_box[2]
        for el in root.iter():
            name = local(el.tag)
            if name in UNSUPPORTED_TAGS and name not in ("marker", "pattern", "filter", "switch"):
                self.hazards.append({"tag": name, "id": el.get("id"), "what": UNSUPPORTED_TAGS[name]})
            elif name in ("marker", "pattern", "filter"):
                self.hazards.append({"tag": name, "id": el.get("id"), "what": UNSUPPORTED_TAGS[name]})

    def _parse_css(self, css):
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        for sels, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            decl = parse_declarations(body)
            for sel in sels.split(","):
                self.rules.append((sel.strip(), decl))

    def href(self, el):
        h = el.get("{%s}href" % XLINK_NS) or el.get("href")
        if h and h.startswith("#"):
            return self.ids.get(h[1:])
        return None

    def style_of(self, el, parent_style):
        st = {k: v for k, v in (parent_style or {}).items() if k in INHERITED}
        matches = []
        for sel, decl in self.rules:
            spec = _selector_match(sel, el)
            if spec is not None:
                matches.append((spec, decl))
        own = {}
        for k in PRESENTATION:
            v = el.get(k)
            if v is not None and k != "transform":
                own[k] = v.strip()
        for _, decl in sorted(matches, key=lambda t: t[0]):
            own.update(decl)
        inline = el.get("style")
        if inline:
            own.update(parse_declarations(inline))
        st.update(own)
        return st

    def viewport_matrix(self, width, height):
        vx, vy, vw, vh = self.view_box
        par = (self.root.get("preserveAspectRatio") or "xMidYMid meet").split()
        if par and par[0] == "none":
            return scale_m(width / vw, height / vh) @ translate(-vx, -vy)
        s = min(width / vw, height / vh)
        if len(par) > 1 and par[1] == "slice":
            s = max(width / vw, height / vh)
        ax = par[0] if par else "xMidYMid"
        fx = 0.0 if "xMin" in ax else 1.0 if "xMax" in ax else 0.5
        fy = 0.0 if "YMin" in ax else 1.0 if "YMax" in ax else 0.5
        ox = (width - vw * s) * fx
        oy = (height - vh * s) * fy
        return translate(ox, oy) @ scale_m(s) @ translate(-vx, -vy)


def parse_declarations(body):
    out = {}
    for part in body.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip().replace("!important", "").strip()
    return out


def parse_svg(source):
    """Parse an SVG from a path or markup text. Raises ValueError on invalid XML or a non-SVG root."""
    text = source
    path = None
    if isinstance(source, (str, Path)) and not str(source).lstrip().startswith("<"):
        path = Path(source)
        text = path.read_bytes()
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"invalid SVG XML: {exc}") from exc
    if local(root.tag) != "svg":
        raise ValueError(f"root element is <{local(root.tag)}>, not <svg>")
    return Doc(root, str(path) if path else None)


def shape_subpaths(el, doc=None):
    """Subpaths of a basic shape or path element in its own coordinate system."""
    name = local(el.tag)
    g = lambda k, d=0.0: _num(el.get(k), d)
    if name == "path":
        return parse_path(el.get("d", ""))
    if name == "rect":
        x, y, w, h = g("x"), g("y"), g("width"), g("height")
        if w <= 0 or h <= 0:
            return []
        rx, ry = el.get("rx"), el.get("ry")
        rxv = _num(rx) if rx is not None else (_num(ry) if ry is not None else 0.0)
        ryv = _num(ry) if ry is not None else rxv
        rxv, ryv = min(rxv, w / 2), min(ryv, h / 2)
        if rxv <= 0 or ryv <= 0:
            return parse_path(f"M{x} {y}H{x + w}V{y + h}H{x}Z")
        return parse_path(f"M{x + rxv} {y}H{x + w - rxv}A{rxv} {ryv} 0 0 1 {x + w} {y + ryv}V{y + h - ryv}"
                          f"A{rxv} {ryv} 0 0 1 {x + w - rxv} {y + h}H{x + rxv}A{rxv} {ryv} 0 0 1 {x} {y + h - ryv}"
                          f"V{y + ryv}A{rxv} {ryv} 0 0 1 {x + rxv} {y}Z")
    if name in ("circle", "ellipse"):
        cx, cy = g("cx"), g("cy")
        rx = g("r") if name == "circle" else g("rx")
        ry = rx if name == "circle" else g("ry")
        if rx <= 0 or ry <= 0:
            return []
        # the SVG specification starts a circle or ellipse at its rightmost point and runs clockwise on screen
        return parse_path(f"M{cx + rx} {cy}A{rx} {ry} 0 1 1 {cx - rx} {cy}A{rx} {ry} 0 1 1 {cx + rx} {cy}Z")
    if name == "line":
        return parse_path(f"M{g('x1')} {g('y1')}L{g('x2')} {g('y2')}")
    if name in ("polyline", "polygon"):
        v = [float(x) for x in _NUM.findall(el.get("points", ""))]
        if len(v) < 4:
            return []
        pts = list(zip(v[0::2], v[1::2]))
        d = "M" + " L".join(f"{x} {y}" for x, y in pts) + ("Z" if name == "polygon" else "")
        return parse_path(d)
    return []


def own_matrix(el):
    t = el.get("transform")
    try:
        return parse_transform(t)
    except ValueError:
        return identity()


def children(doc, el):
    """Children to paint, with <use> instances expanded as (child, extra_matrix, use_element)."""
    for ch in list(el):
        name = local(ch.tag)
        if not isinstance(ch.tag, str):
            continue
        yield ch


class Drawable:
    def __init__(self):
        self.el = None
        self.tag = ""
        self.id = None
        self.chain = []          # ids of ancestors, outermost first
        self.style = {}
        self.matrix = identity()   # element local space -> root user space
        self.subpaths = []        # local space
        self.order = 0


def iter_drawables(doc, only_visible=True):
    """Yield Drawable objects in paint order with resolved style and matrix (root user space)."""
    out = []
    counter = [0]

    def walk(el, pstyle, M, chain, depth):
        name = local(el.tag)
        if name in NON_RENDERED:
            return
        st = doc.style_of(el, pstyle)
        if st.get("display", "").strip() == "none":
            return
        Mo = M @ own_matrix(el)
        ch = chain + ([el.get("id")] if el.get("id") else [])
        if name == "use":
            ref = doc.href(el)
            if ref is None or depth > 8:
                return
            Mu = Mo @ translate(_num(el.get("x")), _num(el.get("y")))
            if local(ref.tag) == "symbol":
                for c in list(ref):
                    if isinstance(c.tag, str):
                        walk(c, st, Mu, ch, depth + 1)
            else:
                walk(ref, st, Mu, ch, depth + 1)
            return
        if name in SHAPES:
            if only_visible and st.get("visibility", "visible") in ("hidden", "collapse"):
                return
            d = Drawable()
            d.el, d.tag, d.id = el, name, el.get("id")
            d.chain, d.style, d.matrix = ch, st, Mo
            d.subpaths = shape_subpaths(el, doc)
            d.order = counter[0]
            counter[0] += 1
            out.append(d)
            return
        for c in list(el):
            if isinstance(c.tag, str):
                walk(c, st, Mo, ch, depth)

    walk(doc.root, {}, identity(), [], 0)
    return out


def tolerance_for(doc, px_size=None):
    vb = doc.view_box
    diag = math.hypot(vb[2], vb[3])
    return max(diag * 2e-4, 1e-4) if px_size is None else max(0.05 * diag / px_size, 1e-5)


def drawable_contours(d, tol):
    """Flattened contours in root user space: list of dict(points, closed)."""
    out = []
    for sp in d.subpaths:
        pts = flatten_subpath(sp, tol / max(mat_scale(d.matrix), 1e-9))
        if len(pts) == 0:
            continue
        out.append({"points": apply_m(d.matrix, pts), "closed": sp.closed})
    return out


# --------------------------------------------------------------------------------------------- painting


def _stops(doc, grad):
    node = grad
    seen = 0
    while node is not None and not [c for c in node if local(c.tag) == "stop"] and seen < 8:
        node = doc.href(node)
        seen += 1
    out = []
    for c in (list(node) if node is not None else []):
        if local(c.tag) != "stop":
            continue
        st = doc.style_of(c, {})
        off = c.get("offset", "0")
        o = float(off[:-1]) / 100 if off.strip().endswith("%") else _num(off)
        col = parse_colour(st.get("stop-color", "black")) or (0, 0, 0, 0)
        op = _num(st.get("stop-opacity", "1"), 1.0)
        out.append((min(max(o, 0), 1), (col[0], col[1], col[2], col[3] * op)))
    out.sort(key=lambda t: t[0])
    return out


def _gradient_pixels(doc, grad_el, bbox, M, W, H):
    """Straight RGBA (H,W,4) for a gradient fill; bbox is the local bounding box (x0,y0,x1,y1)."""
    name = local(grad_el.tag)
    attr = lambda k, dflt=None: _inherit_attr(doc, grad_el, k, dflt)
    units = attr("gradientUnits", "objectBoundingBox")
    gt = parse_transform(attr("gradientTransform", "") or "")
    stops = _stops(doc, grad_el)
    if not stops:
        return None
    if units == "objectBoundingBox":
        bw, bh = max(bbox[2] - bbox[0], 1e-9), max(bbox[3] - bbox[1], 1e-9)
        U = M @ translate(bbox[0], bbox[1]) @ scale_m(bw, bh) @ gt
        pct = lambda v, dflt: (float(v[:-1]) / 100 if str(v).endswith("%") else _num(v, dflt))
        ref = 1.0
    else:
        U = M @ gt
        pct = lambda v, dflt: _length(v, 1.0, dflt)
    try:
        Ui = np.linalg.inv(U)
    except np.linalg.LinAlgError:
        return None
    ys, xs = np.mgrid[0:H, 0:W]
    pts = np.stack([xs + 0.5, ys + 0.5, np.ones_like(xs, dtype=float)], axis=-1) @ Ui.T
    gx, gy = pts[..., 0], pts[..., 1]
    if name == "lineargradient":
        x1, y1 = pct(attr("x1", "0%"), 0.0), pct(attr("y1", "0%"), 0.0)
        x2, y2 = pct(attr("x2", "100%"), 1.0), pct(attr("y2", "0%"), 0.0)
        dx, dy = x2 - x1, y2 - y1
        den = dx * dx + dy * dy
        t = ((gx - x1) * dx + (gy - y1) * dy) / den if den else np.zeros_like(gx)
    else:
        cx, cy = pct(attr("cx", "50%"), 0.5), pct(attr("cy", "50%"), 0.5)
        r = pct(attr("r", "50%"), 0.5)
        t = np.hypot(gx - cx, gy - cy) / r if r else np.zeros_like(gx)
    spread = attr("spreadMethod", "pad")
    if spread == "repeat":
        t = t - np.floor(t)
    elif spread == "reflect":
        t = np.abs(((t + 1) % 2) - 1)
    t = np.clip(t, 0, 1)
    offs = np.array([s[0] for s in stops])
    cols = np.array([s[1] for s in stops])
    out = np.empty(t.shape + (4,), dtype=np.float32)
    for c in range(4):
        out[..., c] = np.interp(t, offs, cols[:, c])
    return out


def _inherit_attr(doc, el, key, dflt=None):
    node, hops = el, 0
    while node is not None and hops < 8:
        v = node.get(key)
        if v is not None:
            return v
        node = doc.href(node)
        hops += 1
    return dflt


def _paint_ref(spec):
    m = re.match(r"url\(\s*#([^)\s]+)\s*\)\s*(.*)", spec.strip())
    return (m.group(1), m.group(2).strip()) if m else (None, "")


def _poly_bbox(contours):
    allp = [c["points"] for c in contours if len(c["points"])]
    if not allp:
        return (0, 0, 0, 0)
    p = np.vstack(allp)
    return (float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max()))


class Canvas:
    def __init__(self, width, height):
        self.w, self.h = int(width), int(height)
        self.px = np.zeros((self.h, self.w, 4), dtype=np.float32)   # premultiplied RGBA

    def over(self, coverage, rgba):
        """Composite a straight colour (4-tuple or HxWx4 array) through coverage onto the canvas."""
        if isinstance(rgba, tuple):
            a = coverage * rgba[3]
            src = np.empty_like(self.px)
            src[..., 0] = rgba[0] * a
            src[..., 1] = rgba[1] * a
            src[..., 2] = rgba[2] * a
            src[..., 3] = a
        else:
            a = coverage * rgba[..., 3]
            src = np.empty_like(self.px)
            src[..., :3] = rgba[..., :3] * a[..., None]
            src[..., 3] = a
        self.px = src + self.px * (1 - src[..., 3:4])

    def composite(self, layer, opacity=1.0, mask=None):
        src = layer.px
        if mask is not None:
            src = src * mask[..., None]
        if opacity != 1.0:
            src = src * opacity
        self.px = src + self.px * (1 - src[..., 3:4])


class Renderer:
    def __init__(self, doc, width, height, ss=4, fonts=None):
        self.doc, self.W, self.H, self.ss = doc, int(width), int(height), ss
        self.base = doc.viewport_matrix(self.W, self.H)
        self.notes = []

    # ------------------------------------------------------------------ coverage helpers
    def shape_coverage(self, el, st, M, stroke=False):
        doc = self.doc
        polys_rule = []
        subs = shape_subpaths(el, doc)
        sc = mat_scale(M)
        tol = 0.08 / max(sc, 1e-9)
        contours_local = [(flatten_subpath(sp, tol), sp.closed) for sp in subs]
        if not stroke:
            polys = []
            for pts, closed in contours_local:
                if len(pts) >= 2:
                    polys.append(apply_m(M, pts))
            rule = st.get("fill-rule", "nonzero")
            return fill_coverage(polys, self.W, self.H, rule, self.ss), contours_local
        width = _length(st.get("stroke-width", "1"), 1.0, 1.0)
        cap = st.get("stroke-linecap", "butt")
        join = st.get("stroke-linejoin", "miter")
        ml = _num(st.get("stroke-miterlimit", "4"), 4.0)
        dash = st.get("stroke-dasharray", "none")
        dashes = None
        if dash and dash != "none":
            dashes = [abs(float(x)) for x in _NUM.findall(dash)]
            if not dashes or sum(dashes) <= 0:
                dashes = None
        offset = _num(st.get("stroke-dashoffset", "0"), 0.0)
        pl = el.get("pathLength")
        pl_scale = 1.0
        if pl and dashes:
            total = sum(polyline_length(p, c) for p, c in contours_local)
            pl_scale = total / float(pl) if float(pl) > 0 and total > 0 else 1.0
        polys = []
        circ = int(min(48, max(10, 4 * math.sqrt(max(width * sc / 2, 1)) + 8)))
        for pts, closed in contours_local:
            if len(pts) == 0:
                continue
            pieces = [(pts, closed)]
            if dashes:
                pieces = [(p, False) for p in apply_dash(pts, closed, [d * pl_scale for d in dashes], offset * pl_scale)]
            for p, cl in pieces:
                for poly in stroke_polygons(p, cl, width, cap, join, ml, circ):
                    q = apply_m(M, poly)
                    if signed_area(q) < 0:
                        q = q[::-1]
                    polys.append(q)
        return fill_coverage(polys, self.W, self.H, "nonzero", self.ss), contours_local

    def clip_coverage(self, ref_el, M, host_bbox):
        cov = np.zeros((self.H, self.W), dtype=np.float32)
        Mc = M @ own_matrix(ref_el)
        for ch in list(ref_el):
            name = local(ch.tag)
            if name == "use":
                tgt = self.doc.href(ch)
                if tgt is None:
                    continue
                ch2, Mch = tgt, Mc @ own_matrix(ch) @ translate(_num(ch.get("x")), _num(ch.get("y")))
            else:
                ch2, Mch = ch, Mc
            if local(ch2.tag) not in SHAPES:
                continue
            st = self.doc.style_of(ch2, {})
            if st.get("display") == "none":
                continue
            part, _ = self.shape_coverage(ch2, {"fill-rule": st.get("clip-rule", st.get("fill-rule", "nonzero"))},
                                          Mch @ own_matrix(ch2))
            cov = np.maximum(cov, part)
        nested = ref_el.get("clip-path")
        if nested:
            rid, _ = _paint_ref(nested)
            tgt = self.doc.ids.get(rid) if rid else None
            if tgt is not None:
                cov = cov * self.clip_coverage(tgt, M, host_bbox)
        return cov

    def mask_alpha(self, ref_el, M):
        sub = Canvas(self.W, self.H)
        Mm = M @ own_matrix(ref_el)
        st = self.doc.style_of(ref_el, {})
        for ch in list(ref_el):
            if isinstance(ch.tag, str):
                self.paint(ch, st, Mm, sub, 0)
        px = sub.px
        a = px[..., 3]
        with np.errstate(divide="ignore", invalid="ignore"):
            lum = np.where(a > 1e-9, 0.2126 * px[..., 0] + 0.7152 * px[..., 1] + 0.0722 * px[..., 2], 0.0)
        return np.clip(lum, 0, 1).astype(np.float32)

    # ------------------------------------------------------------------ painting
    def paint(self, el, pstyle, M, canvas, depth):
        doc = self.doc
        name = local(el.tag)
        if name in NON_RENDERED or depth > 12:
            return
        st = doc.style_of(el, pstyle)
        if st.get("display", "").strip() == "none":
            return
        Mo = M @ own_matrix(el)
        opacity = _num(st.get("opacity", "1"), 1.0)
        clip_ref, mask_ref = st.get("clip-path"), st.get("mask")
        grouped = opacity < 0.999 or (clip_ref and clip_ref != "none") or (mask_ref and mask_ref != "none")
        target = canvas
        if grouped:
            target = Canvas(self.W, self.H)
        if name == "use":
            ref = doc.href(el)
            if ref is not None:
                Mu = Mo @ translate(_num(el.get("x")), _num(el.get("y")))
                if local(ref.tag) == "symbol":
                    for c in list(ref):
                        if isinstance(c.tag, str):
                            self.paint(c, st, Mu, target, depth + 1)
                else:
                    self.paint(ref, st, Mu, target, depth + 1)
        elif name in SHAPES:
            if st.get("visibility", "visible") not in ("hidden", "collapse"):
                self.paint_shape(el, st, Mo, target)
        else:
            for c in list(el):
                if isinstance(c.tag, str):
                    self.paint(c, st, Mo, target, depth + 1)
        if grouped:
            mask = None
            if clip_ref and clip_ref != "none":
                rid, _ = _paint_ref(clip_ref)
                tgt = doc.ids.get(rid) if rid else None
                if tgt is not None:
                    mask = self.clip_coverage(tgt, M, None)
            if mask_ref and mask_ref != "none":
                rid, _ = _paint_ref(mask_ref)
                tgt = doc.ids.get(rid) if rid else None
                if tgt is not None:
                    ma = self.mask_alpha(tgt, M)
                    mask = ma if mask is None else mask * ma
            canvas.composite(target, opacity if opacity < 0.999 else 1.0, mask)

    def paint_shape(self, el, st, M, canvas):
        doc = self.doc
        current = parse_colour(st.get("color", "black")) or (0, 0, 0, 1)
        fill_spec = st.get("fill", "black")
        stroke_spec = st.get("stroke", "none")
        fop = _num(st.get("fill-opacity", "1"), 1.0)
        sop = _num(st.get("stroke-opacity", "1"), 1.0)
        order = ["fill", "stroke"]
        if "stroke" in st.get("paint-order", "").split()[:1]:
            order = ["stroke", "fill"]
        bbox = None
        for which in order:
            spec = fill_spec if which == "fill" else stroke_spec
            if which == "stroke":
                width = _length(st.get("stroke-width", "1"), 1.0, 1.0)
                if width <= 0:
                    continue
            try:
                col = parse_colour(spec, current)
            except ValueError:
                self.notes.append(f"unsupported paint {spec!r}")
                col = None
            gradient = None
            if col == "url":
                rid, fallback = _paint_ref(spec)
                tgt = doc.ids.get(rid)
                if tgt is not None and local(tgt.tag) in ("lineargradient", "radialgradient"):
                    gradient = tgt
                    col = (0, 0, 0, 1)
                else:
                    self.notes.append(f"paint server #{rid} not rendered")
                    col = parse_colour(fallback, current) if fallback else None
                    if col == "url":
                        col = None
            if col is None:
                continue
            cov, contours_local = self.shape_coverage(el, st, M, stroke=(which == "stroke"))
            if not cov.any():
                continue
            op = fop if which == "fill" else sop
            if gradient is not None:
                if bbox is None:
                    pts = [p for p, _ in contours_local if len(p)]
                    allp = np.vstack(pts) if pts else np.zeros((1, 2))
                    bbox = (allp[:, 0].min(), allp[:, 1].min(), allp[:, 0].max(), allp[:, 1].max())
                px = _gradient_pixels(doc, gradient, bbox, M, self.W, self.H)
                if px is None:
                    continue
                px = px.copy()
                px[..., 3] *= op
                canvas.over(cov, px)
            else:
                canvas.over(cov, (col[0], col[1], col[2], col[3] * op))


def render_doc(doc, width, height=None, background=None, ss=4, return_notes=False, offset=(0.0, 0.0)):
    """Render to uint8 straight RGBA (H, W, 4). height defaults to the viewBox aspect ratio.

    offset shifts the artwork by (dx, dy) device pixels, to test how a mark samples at fractional positions.
    """
    if height is None:
        vb = doc.view_box
        height = max(1, int(round(width * vb[3] / vb[2])))
    r = Renderer(doc, width, height, ss)
    if offset != (0.0, 0.0):
        r.base = translate(offset[0], offset[1]) @ r.base
    canvas = Canvas(width, height)
    for ch in list(doc.root):
        if isinstance(ch.tag, str):
            r.paint(ch, doc.style_of(doc.root, {}), r.base, canvas, 0)
    px = canvas.px
    if background is not None:
        bg = np.array(parse_colour(background) or (0, 0, 0, 0), dtype=np.float32)
        bgp = np.concatenate([bg[:3] * bg[3], [bg[3]]])
        px = px + bgp * (1 - px[..., 3:4])
    a = px[..., 3:4]
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(a > 1e-9, px[..., :3] / np.maximum(a, 1e-9), 0.0)
    out = np.concatenate([rgb, a], axis=-1)
    out = np.clip(np.round(out * 255), 0, 255).astype(np.uint8)
    return (out, r.notes) if return_notes else out


def render_svg(source, width, height=None, background=None, ss=4):
    doc = source if isinstance(source, Doc) else parse_svg(source)
    return render_doc(doc, width, height, background, ss)


# --------------------------------------------------------------------------------------------- raster measures


def alpha_of(rgba):
    a = np.asarray(rgba)
    return (a[..., 3].astype(np.float32) / 255.0) if a.dtype == np.uint8 else a[..., 3].astype(np.float32)


def silhouette(rgba, threshold=0.5):
    return alpha_of(rgba) >= threshold


def mask_bounds(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


def mask_centroid(weights):
    w = np.asarray(weights, dtype=np.float64)
    total = w.sum()
    if total <= 0:
        return None
    ys, xs = np.mgrid[0:w.shape[0], 0:w.shape[1]]
    return (float(((xs + 0.5) * w).sum() / total), float(((ys + 0.5) * w).sum() / total))


def iou(a, b):
    a, b = np.asarray(a, dtype=bool), np.asarray(b, dtype=bool)
    union = np.logical_or(a, b).sum()
    return 1.0 if union == 0 else float(np.logical_and(a, b).sum() / union)


def ndimage():
    """scipy.ndimage, or None when scipy is not installed (callers then report NOT RUN)."""
    try:
        from scipy import ndimage as nd
        return nd
    except Exception:
        return None


def distance_transform(mask):
    """Euclidean distance (pixels) from each foreground pixel to the nearest background pixel."""
    try:
        from scipy import ndimage
        return ndimage.distance_transform_edt(mask)
    except Exception:
        d = np.where(mask, 1e9, 0.0)
        H, W = d.shape
        for y in range(H):
            for x in range(W):
                if d[y, x]:
                    best = d[y, x]
                    if y > 0:
                        best = min(best, d[y - 1, x] + 1)
                    if x > 0:
                        best = min(best, d[y, x - 1] + 1)
                    d[y, x] = best
        for y in range(H - 1, -1, -1):
            for x in range(W - 1, -1, -1):
                if d[y, x]:
                    best = d[y, x]
                    if y < H - 1:
                        best = min(best, d[y + 1, x] + 1)
                    if x < W - 1:
                        best = min(best, d[y, x + 1] + 1)
                    d[y, x] = best
        return np.minimum(d, 1e8)


def box_downscale(rgba_float, factor):
    """Area average of a premultiplied-or-scalar array by an integer factor."""
    a = np.asarray(rgba_float, dtype=np.float32)
    H, W = a.shape[:2]
    H2, W2 = H // factor, W // factor
    a = a[:H2 * factor, :W2 * factor]
    return a.reshape(H2, factor, W2, factor, *a.shape[2:]).mean(axis=(1, 3))


def cubic_bezier_ease(x1, y1, x2, y2):
    """CSS-style cubic-bezier easing: returns f(x) solved by inverting the x polynomial."""
    def bx(t):
        return 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3

    def by(t):
        return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3

    def f(x):
        if x <= 0:
            return 0.0
        if x >= 1:
            return 1.0
        lo, hi = 0.0, 1.0
        t = x
        for _ in range(40):
            t = 0.5 * (lo + hi)
            v = bx(t)
            if abs(v - x) < 1e-9:
                break
            if v < x:
                lo = t
            else:
                hi = t
        return by(t)
    return f


NAMED_EASES = {
    "linear": (0, 0, 1, 1), "ease": (0.25, 0.1, 0.25, 1), "ease-in": (0.42, 0, 1, 1),
    "ease-out": (0, 0, 0.58, 1), "ease-in-out": (0.42, 0, 0.58, 1),
}


def ease_params(spec):
    if spec is None:
        return NAMED_EASES["linear"]
    if isinstance(spec, str):
        if spec not in NAMED_EASES:
            raise ValueError(f"unknown easing {spec!r}; use {sorted(NAMED_EASES)} or [x1, y1, x2, y2]")
        return NAMED_EASES[spec]
    if isinstance(spec, (list, tuple)) and len(spec) == 4:
        v = [finite(x, "easing") for x in spec]
        if not (0 <= v[0] <= 1 and 0 <= v[2] <= 1):
            raise ValueError("cubic-bezier x values must be within 0..1")
        return tuple(v)
    raise ValueError("easing must be a name or four numbers")


def find_ffmpeg():
    """Return (path, source) of an ffmpeg executable, or (None, reason)."""
    import shutil
    p = shutil.which("ffmpeg")
    if p:
        return p, "PATH"
    cand = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe"
    if cand.exists():
        return str(cand), "WinGet link"
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe(), "imageio-ffmpeg"
    except Exception as exc:
        return None, f"no ffmpeg on PATH, in WinGet links or in imageio-ffmpeg ({type(exc).__name__})"
