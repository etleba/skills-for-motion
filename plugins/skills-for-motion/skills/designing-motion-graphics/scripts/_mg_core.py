#!/usr/bin/env python3
"""Internal helpers for the Designing Motion Graphics scripts: safe writes, easing, keyframe tracks, SVG path
parsing and flattening, transforms, polygon geometry, a small rasteriser and the scene model.

Import only; this module has no command line. numpy is required, Pillow only for rasterising.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

# --------------------------------------------------------------------------- output and input

SEVERITY = {"PASS": 0, "WARN": 1, "FAIL": 2}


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
    """Print the report on stdout and, when output is given, write the same text there."""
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


def finite(value, name, minimum=None, maximum=None, allow_none=False):
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    value = float(value)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}")
    return value


def parse_colour(text, default=None):
    if text is None:
        if default is None:
            raise ValueError("colour missing")
        return default
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(text).strip())
    if match:
        v = match.group(1)
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    match = re.fullmatch(r"#?([0-9a-fA-F]{3})", str(text).strip())
    if match:
        v = match.group(1)
        return tuple(int(c * 2, 16) for c in v)
    named = {"black": (0, 0, 0), "white": (255, 255, 255), "red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
             "none": None}
    if str(text).strip().lower() in named:
        return named[str(text).strip().lower()]
    raise ValueError(f"colour must be #rrggbb, got {text!r}")


def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def overall(findings):
    return max((f["status"] for f in findings), key=lambda s: SEVERITY[s], default="PASS")


def exit_code(report):
    return 1 if report.get("status") == "FAIL" else 0


def natural_key(path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", Path(path).name)]


# --------------------------------------------------------------------------- easing

_NAMED = {
    "linear": (0, 0, 1, 1),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0, 1, 1),
    "ease-out": (0, 0, 0.58, 1),
    "ease-in-out": (0.42, 0, 0.58, 1),
    "in-quad": (0.55, 0.085, 0.68, 0.53),
    "out-quad": (0.25, 0.46, 0.45, 0.94),
    "in-out-quad": (0.455, 0.03, 0.515, 0.955),
    "in-cubic": (0.55, 0.055, 0.675, 0.19),
    "out-cubic": (0.215, 0.61, 0.355, 1),
    "in-out-cubic": (0.645, 0.045, 0.355, 1),
    "in-quart": (0.895, 0.03, 0.685, 0.22),
    "out-quart": (0.165, 0.84, 0.44, 1),
    "in-out-quart": (0.77, 0, 0.175, 1),
    "in-expo": (0.95, 0.05, 0.795, 0.035),
    "out-expo": (0.19, 1, 0.22, 1),
    "in-out-expo": (1, 0, 0, 1),
    "in-back": (0.6, -0.28, 0.735, 0.045),
    "out-back": (0.175, 0.885, 0.32, 1.275),
    "in-out-back": (0.68, -0.55, 0.265, 1.55),
    "standard": (0.4, 0.0, 0.2, 1.0),
    "decelerate": (0.0, 0.0, 0.2, 1.0),
    "accelerate": (0.4, 0.0, 1.0, 1.0),
}


def easing_names():
    return sorted(_NAMED) + ["hold", "steps(n)", "cubic-bezier(x1,y1,x2,y2)"]


def parse_ease(spec):
    """Return a callable f(u) for u in [0,1]. Accepts a name, 'cubic-bezier(a,b,c,d)', 'steps(n)', 'hold' or a 4-list."""
    if spec is None:
        spec = "linear"
    if callable(spec):
        return spec
    if isinstance(spec, (list, tuple)) and len(spec) == 4:
        return cubic_bezier(*[float(v) for v in spec])
    text = str(spec).strip().lower()
    if text in _NAMED:
        return cubic_bezier(*_NAMED[text])
    if text == "hold":
        return lambda u: 0.0 if u < 1.0 else 1.0
    m = re.fullmatch(r"steps\(\s*(\d+)\s*\)", text)
    if m:
        n = max(1, int(m.group(1)))
        return lambda u: min(1.0, math.floor(u * n) / n)
    m = re.fullmatch(r"cubic-bezier\(\s*([^)]*)\)", text)
    if m:
        vals = [float(v) for v in m.group(1).split(",")]
        if len(vals) != 4:
            raise ValueError("cubic-bezier needs four numbers")
        return cubic_bezier(*vals)
    raise ValueError(f"unknown easing {spec!r}")


def cubic_bezier(x1, y1, x2, y2):
    """CSS-style timing function. x must stay inside [0,1] so time is a function of progress."""
    if not (0 <= x1 <= 1 and 0 <= x2 <= 1):
        raise ValueError("cubic-bezier x control values must lie in [0, 1]")
    cx, bx = 3 * x1, 3 * (x2 - x1) - 3 * x1
    ax = 1 - cx - bx
    cy, by = 3 * y1, 3 * (y2 - y1) - 3 * y1
    ay = 1 - cy - by

    def sx(t):
        return ((ax * t + bx) * t + cx) * t

    def sdx(t):
        return (3 * ax * t + 2 * bx) * t + cx

    def sy(t):
        return ((ay * t + by) * t + cy) * t

    def f(u):
        if u <= 0:
            return 0.0
        if u >= 1:
            return 1.0
        t = u
        for _ in range(8):  # Newton
            err = sx(t) - u
            if abs(err) < 1e-9:
                return sy(t)
            d = sdx(t)
            if abs(d) < 1e-7:
                break
            t -= err / d
        lo, hi = 0.0, 1.0  # bisection fallback
        t = u
        for _ in range(60):
            err = sx(t) - u
            if abs(err) < 1e-10:
                break
            if err > 0:
                hi = t
            else:
                lo = t
            t = (lo + hi) / 2
        return sy(t)

    return f


# --------------------------------------------------------------------------- keyframe tracks

def validate_keys(keys, name="track"):
    if not isinstance(keys, list) or not keys:
        raise ValueError(f"{name} must be a non-empty list of keys")
    out = []
    last = -math.inf
    for i, k in enumerate(keys):
        if not isinstance(k, dict) or "t" not in k or "v" not in k:
            raise ValueError(f"{name}[{i}] needs t and v")
        t = finite(k["t"], f"{name}[{i}].t")
        if t < last:
            raise ValueError(f"{name}[{i}].t={t} is earlier than the previous key; keys must be in time order")
        v = k["v"]
        if isinstance(v, list):
            v = [finite(x, f"{name}[{i}].v") for x in v]
        else:
            v = finite(v, f"{name}[{i}].v")
        out.append({"t": t, "v": v, "ease": k.get("ease", "linear")})
        last = t
    return out


def eval_track(keys, t):
    """Evaluate a validated key list. The ease on key i shapes the interval from key i to key i+1.
    Before the first key the first value holds; after the last the last holds. Two keys at one time make a jump."""
    if t <= keys[0]["t"]:
        return keys[0]["v"]
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if t < b["t"] or (t == b["t"] and i == len(keys) - 2):
            span = b["t"] - a["t"]
            if span <= 0:
                continue
            u = (t - a["t"]) / span
            e = parse_ease(a["ease"])(u)
            if isinstance(a["v"], list):
                return [x + (y - x) * e for x, y in zip(a["v"], b["v"])]
            return a["v"] + (b["v"] - a["v"]) * e
    return keys[-1]["v"]


# --------------------------------------------------------------------------- transforms

def mat_identity():
    return np.eye(3)


def mat_translate(tx, ty):
    return np.array([[1, 0, tx], [0, 1, ty], [0, 0, 1]], dtype=float)


def mat_scale(sx, sy=None):
    sy = sx if sy is None else sy
    return np.array([[sx, 0, 0], [0, sy, 0], [0, 0, 1]], dtype=float)


def mat_rotate(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=float)


def mat_about(m, cx, cy):
    return mat_translate(cx, cy) @ m @ mat_translate(-cx, -cy)


def parse_transform(text):
    """Parse an SVG transform list into a 3x3 matrix (applied right to left, as SVG does)."""
    m = mat_identity()
    if not text:
        return m
    for name, args in re.findall(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)", text):
        a = [float(v) for v in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", args)]
        if name == "matrix":
            if len(a) != 6:
                raise ValueError("matrix() needs six numbers")
            t = np.array([[a[0], a[2], a[4]], [a[1], a[3], a[5]], [0, 0, 1]], dtype=float)
        elif name == "translate":
            t = mat_translate(a[0], a[1] if len(a) > 1 else 0.0)
        elif name == "scale":
            t = mat_scale(a[0], a[1] if len(a) > 1 else a[0])
        elif name == "rotate":
            t = mat_rotate(a[0])
            if len(a) == 3:
                t = mat_about(t, a[1], a[2])
        elif name == "skewX":
            t = np.array([[1, math.tan(math.radians(a[0])), 0], [0, 1, 0], [0, 0, 1]], dtype=float)
        else:
            t = np.array([[1, 0, 0], [math.tan(math.radians(a[0])), 1, 0], [0, 0, 1]], dtype=float)
        m = m @ t
    return m


def apply_matrix(m, pts):
    pts = np.asarray(pts, dtype=float).reshape(-1, 2)
    if len(pts) == 0:
        return pts
    ones = np.ones((len(pts), 1))
    out = np.hstack([pts, ones]) @ np.asarray(m).T
    return out[:, :2]


def matrix_parts(m):
    """Decompose into translation, scale x, scale y, rotation (degrees) and determinant sign (flip)."""
    a, b, c, d = m[0, 0], m[1, 0], m[0, 1], m[1, 1]
    sx = math.hypot(a, b)
    det = a * d - b * c
    sy = det / sx if sx else 0.0
    return {"tx": float(m[0, 2]), "ty": float(m[1, 2]), "sx": float(sx), "sy": float(sy),
            "rotation": float(math.degrees(math.atan2(b, a))), "flip": bool(det < 0)}


# --------------------------------------------------------------------------- SVG path data

class PathError(ValueError):
    pass


_NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


class _Scanner:
    def __init__(self, text):
        self.s = text
        self.i = 0

    def skip(self):
        while self.i < len(self.s) and (self.s[self.i].isspace() or self.s[self.i] == ","):
            self.i += 1

    def eof(self):
        self.skip()
        return self.i >= len(self.s)

    def peek_command(self):
        self.skip()
        if self.i < len(self.s) and self.s[self.i].isalpha():
            return self.s[self.i]
        return None

    def number(self):
        self.skip()
        m = _NUM.match(self.s, self.i)
        if not m:
            raise PathError(f"number expected at offset {self.i}: {self.s[self.i:self.i + 12]!r}")
        self.i = m.end()
        return float(m.group(0))

    def flag(self):
        self.skip()
        if self.i < len(self.s) and self.s[self.i] in "01":
            v = int(self.s[self.i])
            self.i += 1
            return v
        raise PathError(f"arc flag 0 or 1 expected at offset {self.i}")

    def has_number(self):
        self.skip()
        return self.i < len(self.s) and _NUM.match(self.s, self.i) is not None


def _arc_to_cubics(p0, rx, ry, phi_deg, large, sweep, p1):
    """SVG endpoint arc to a list of cubic segments ((p0, c1, c2, p1), ...). Zero radii give a line (empty list)."""
    x1, y1 = p0
    x2, y2 = p1
    if (x1, y1) == (x2, y2):
        return []
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0:
        return None
    phi = math.radians(phi_deg % 360)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p = cp * dx + sp * dy
    y1p = -sp * dx + cp * dy
    lam = (x1p ** 2) / (rx ** 2) + (y1p ** 2) / (ry ** 2)
    if lam > 1:
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s
    num = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    den = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    coef = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        coef = -coef
    cxp = coef * rx * y1p / ry
    cyp = -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2

    def ang(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a

    th1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dth = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dth > 0:
        dth -= 2 * math.pi
    elif sweep and dth < 0:
        dth += 2 * math.pi
    n = max(1, int(math.ceil(abs(dth) / (math.pi / 2) - 1e-9)))
    step = dth / n
    k = 4.0 / 3.0 * math.tan(step / 4)
    out = []
    t = th1
    for _ in range(n):
        c1, s1 = math.cos(t), math.sin(t)
        c2, s2 = math.cos(t + step), math.sin(t + step)
        e1 = (c1 - k * s1, s1 + k * c1)
        e2 = (c2 + k * s2, s2 - k * c2)
        e3 = (c2, s2)
        pts = []
        for ex, ey in (e1, e2, e3):
            xr, yr = rx * ex, ry * ey
            pts.append((cp * xr - sp * yr + cx, sp * xr + cp * yr + cy))
        a0 = (cp * rx * c1 - sp * ry * s1 + cx, sp * rx * c1 + cp * ry * s1 + cy)
        out.append((a0, pts[0], pts[1], pts[2]))
        t += step
    out[-1] = (out[-1][0], out[-1][1], out[-1][2], (x2, y2))
    return out


def parse_path(d):
    """Parse SVG path data into subpaths.

    Returns a list of {"segments": [("L", p0, p1) | ("C", p0, c1, c2, p1) | ("Q", p0, c, p1)], "closed": bool,
    "start": (x, y), "commands": [letters in source order], "arc_count": n, "implicit_close": bool}.
    Arcs are converted to cubic segments. Absolute and relative commands, implicit repeats, shorthand S and T,
    and flags written without separators are handled.
    """
    sc = _Scanner(d or "")
    subs = []
    cur = None
    cx = cy = 0.0
    sx0 = sy0 = 0.0
    last_cmd = None
    last_ctrl = None
    cmd = None
    while not sc.eof():
        c = sc.peek_command()
        if c is not None:
            sc.i += 1
            cmd = c
            if cmd not in "MmZzLlHhVvCcSsQqTtAa":
                raise PathError(f"unknown path command {cmd!r}")
        elif cmd is None:
            raise PathError("path data must start with a command")
        elif cmd in "Zz":
            raise PathError("numbers after Z without a new command")
        rel = cmd.islower()
        up = cmd.upper()
        if up == "Z":
            if cur is not None:
                implicit = (cx, cy) != (sx0, sy0)
                if implicit:
                    cur["segments"].append(("L", (cx, cy), (sx0, sy0)))
                cur["closed"] = True
                cur["implicit_close"] = implicit
                cur["commands"].append("Z")
                cx, cy = sx0, sy0
            last_ctrl = None
            cmd = None  # only a command letter may follow Z; a drawing command then restarts at the subpath start
            cur = None
            if sc.eof():
                break
            if sc.peek_command() is None:
                raise PathError("numbers after Z without a new command")
            continue
        if up == "M":
            x, y = sc.number(), sc.number()
            if rel:
                x, y = cx + x, cy + y
            cur = {"segments": [], "closed": False, "start": (x, y), "commands": ["M"], "arc_count": 0,
                   "implicit_close": False}
            subs.append(cur)
            cx, cy = x, y
            sx0, sy0 = x, y
            cmd = "l" if rel else "L"
            last_ctrl = None
            last_cmd = "M"
            continue
        if cur is None:  # drawing command after Z starts at the previous start point
            cur = {"segments": [], "closed": False, "start": (sx0, sy0), "commands": ["M"], "arc_count": 0,
                   "implicit_close": False}
            subs.append(cur)
        cur["commands"].append(up)
        if up == "L":
            x, y = sc.number(), sc.number()
            if rel:
                x, y = cx + x, cy + y
            cur["segments"].append(("L", (cx, cy), (x, y)))
            cx, cy = x, y
            last_ctrl = None
        elif up == "H":
            x = sc.number()
            x = cx + x if rel else x
            cur["segments"].append(("L", (cx, cy), (x, cy)))
            cx = x
            last_ctrl = None
        elif up == "V":
            y = sc.number()
            y = cy + y if rel else y
            cur["segments"].append(("L", (cx, cy), (cx, y)))
            cy = y
            last_ctrl = None
        elif up == "C":
            v = [sc.number() for _ in range(6)]
            if rel:
                v = [v[0] + cx, v[1] + cy, v[2] + cx, v[3] + cy, v[4] + cx, v[5] + cy]
            cur["segments"].append(("C", (cx, cy), (v[0], v[1]), (v[2], v[3]), (v[4], v[5])))
            last_ctrl = ("C", (v[2], v[3]))
            cx, cy = v[4], v[5]
        elif up == "S":
            v = [sc.number() for _ in range(4)]
            if rel:
                v = [v[0] + cx, v[1] + cy, v[2] + cx, v[3] + cy]
            if last_ctrl and last_ctrl[0] == "C":
                c1 = (2 * cx - last_ctrl[1][0], 2 * cy - last_ctrl[1][1])
            else:
                c1 = (cx, cy)
            cur["segments"].append(("C", (cx, cy), c1, (v[0], v[1]), (v[2], v[3])))
            last_ctrl = ("C", (v[0], v[1]))
            cx, cy = v[2], v[3]
        elif up == "Q":
            v = [sc.number() for _ in range(4)]
            if rel:
                v = [v[0] + cx, v[1] + cy, v[2] + cx, v[3] + cy]
            cur["segments"].append(("Q", (cx, cy), (v[0], v[1]), (v[2], v[3])))
            last_ctrl = ("Q", (v[0], v[1]))
            cx, cy = v[2], v[3]
        elif up == "T":
            v = [sc.number() for _ in range(2)]
            if rel:
                v = [v[0] + cx, v[1] + cy]
            if last_ctrl and last_ctrl[0] == "Q":
                c = (2 * cx - last_ctrl[1][0], 2 * cy - last_ctrl[1][1])
            else:
                c = (cx, cy)
            cur["segments"].append(("Q", (cx, cy), c, (v[0], v[1])))
            last_ctrl = ("Q", c)
            cx, cy = v[0], v[1]
        elif up == "A":
            rx, ry, rot = sc.number(), sc.number(), sc.number()
            large, sweep = sc.flag(), sc.flag()
            x, y = sc.number(), sc.number()
            if rel:
                x, y = cx + x, cy + y
            cubics = _arc_to_cubics((cx, cy), rx, ry, rot, large, sweep, (x, y))
            cur["arc_count"] += 1
            if cubics is None:
                cur["segments"].append(("L", (cx, cy), (x, y)))
            else:
                for p0, c1, c2, p1 in cubics:
                    cur["segments"].append(("C", p0, c1, c2, p1))
            cx, cy = x, y
            last_ctrl = None
        last_cmd = up
    return subs


def _bez_point(seg, t):
    kind = seg[0]
    if kind == "L":
        a, b = np.array(seg[1]), np.array(seg[2])
        return a + (b - a) * t
    if kind == "Q":
        a, c, b = np.array(seg[1]), np.array(seg[2]), np.array(seg[3])
        return (1 - t) ** 2 * a + 2 * (1 - t) * t * c + t ** 2 * b
    a, c1, c2, b = (np.array(p) for p in seg[1:])
    return (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * c1 + 3 * (1 - t) * t ** 2 * c2 + t ** 3 * b


def sample_segment(seg, n):
    ts = np.linspace(0, 1, n + 1)
    return np.array([_bez_point(seg, t) for t in ts])


def _flat_cubic(p0, c1, c2, p1, tol, out, depth=0):
    chord = p1 - p0
    cl = float(np.hypot(*chord))
    if cl < 1e-12:
        d = max(float(np.hypot(*(c1 - p0))), float(np.hypot(*(c2 - p0))))
    else:
        d = max(abs(chord[0] * (c1[1] - p0[1]) - chord[1] * (c1[0] - p0[0])),
                abs(chord[0] * (c2[1] - p0[1]) - chord[1] * (c2[0] - p0[0]))) / cl
    if d <= tol or depth >= 18:
        out.append(p1)
        return
    m01, m12, m23 = (p0 + c1) / 2, (c1 + c2) / 2, (c2 + p1) / 2
    m012, m123 = (m01 + m12) / 2, (m12 + m23) / 2
    mid = (m012 + m123) / 2
    _flat_cubic(p0, m01, m012, mid, tol, out, depth + 1)
    _flat_cubic(mid, m123, m23, p1, tol, out, depth + 1)


def flatten_subpath(sub, tol=0.05):
    """Flatten one subpath to an (N, 2) point array. A closed subpath does not repeat its first point."""
    pts = [np.array(sub["start"], dtype=float)]
    for seg in sub["segments"]:
        if seg[0] == "L":
            pts.append(np.array(seg[2], dtype=float))
        elif seg[0] == "Q":
            a, c, b = (np.array(p, dtype=float) for p in seg[1:])
            _flat_cubic(a, a + 2 / 3 * (c - a), b + 2 / 3 * (c - b), b, tol, pts)
        else:
            a, c1, c2, b = (np.array(p, dtype=float) for p in seg[1:])
            _flat_cubic(a, c1, c2, b, tol, pts)
    arr = np.array(pts)
    if sub["closed"] and len(arr) > 1 and np.allclose(arr[0], arr[-1]):
        arr = arr[:-1]
    return arr


def segment_length(seg, n=64):
    pts = sample_segment(seg, n)
    return float(np.sum(np.hypot(*np.diff(pts, axis=0).T)))


def transform_subpath(sub, m):
    """Apply a 3x3 matrix to a parsed subpath (works for lines, quads and cubics, which are affine-invariant)."""
    def tp(p):
        v = m @ np.array([p[0], p[1], 1.0])
        return (float(v[0]), float(v[1]))
    segs = [(seg[0],) + tuple(tp(p) for p in seg[1:]) for seg in sub["segments"]]
    out = dict(sub)
    out["segments"] = segs
    out["start"] = tp(sub["start"])
    return out


# --------------------------------------------------------------------------- polygon geometry

def signed_area(pts):
    p = np.asarray(pts, dtype=float)
    if len(p) < 3:
        return 0.0
    x, y = p[:, 0], p[:, 1]
    return float(0.5 * np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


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
    q = np.vstack([p, p[:1]]) if closed else p
    return float(np.sum(np.hypot(*np.diff(q, axis=0).T)))


def bbox(pts):
    p = np.asarray(pts, dtype=float).reshape(-1, 2)
    return [float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max())]


def convex_hull(pts):
    """Andrew's monotone chain; returns hull points counter-clockwise (y down is treated as plain coordinates)."""
    p = sorted(set((round(float(x), 9), round(float(y), 9)) for x, y in np.asarray(pts).reshape(-1, 2)))
    if len(p) <= 2:
        return np.array(p, dtype=float)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for q in p:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    upper = []
    for q in reversed(p):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    return np.array(lower[:-1] + upper[:-1], dtype=float)


def resample_polyline(pts, n, closed=False):
    """Equal arc-length resampling. Closed: n points around the loop without repeating the first. Open: n points
    including both ends."""
    p = np.asarray(pts, dtype=float)
    if closed:
        q = np.vstack([p, p[:1]])
    else:
        q = p
    seg = np.hypot(*np.diff(q, axis=0).T)
    total = float(seg.sum())
    if total <= 0 or len(q) < 2:
        return np.repeat(q[:1], n, axis=0)
    cum = np.concatenate([[0], np.cumsum(seg)])
    targets = np.linspace(0, total, n, endpoint=not closed) if not closed else np.arange(n) * total / n
    x = np.interp(targets, cum, q[:, 0])
    y = np.interp(targets, cum, q[:, 1])
    return np.column_stack([x, y])


def self_intersections(pts, closed=True):
    """Proper crossings between non-adjacent segments of a polyline. Returns a list of (i, j) segment indices."""
    p = np.asarray(pts, dtype=float)
    n = len(p)
    if n < 4:
        return []
    a = p
    b = np.roll(p, -1, axis=0) if closed else np.vstack([p[1:], p[-1:]])
    m = n if closed else n - 1
    a, b = a[:m], b[:m]

    def orient(p1, p2, p3):
        return (p2[..., 0] - p1[..., 0]) * (p3[..., 1] - p1[..., 1]) - (p2[..., 1] - p1[..., 1]) * (p3[..., 0] - p1[..., 0])

    A1, B1 = a[:, None, :], b[:, None, :]
    A2, B2 = a[None, :, :], b[None, :, :]
    d1 = orient(A1, B1, A2)
    d2 = orient(A1, B1, B2)
    d3 = orient(A2, B2, A1)
    d4 = orient(A2, B2, B1)
    cross = (d1 * d2 < 0) & (d3 * d4 < 0)
    idx = np.arange(m)
    gap = np.abs(idx[:, None] - idx[None, :])
    adjacent = (gap <= 1) | ((gap == m - 1) if closed else False)
    cross &= ~adjacent
    ii, jj = np.nonzero(np.triu(cross, 1))
    return [(int(i), int(j)) for i, j in zip(ii, jj)]


def point_in_polygon(pt, poly):
    x, y = pt
    p = np.asarray(poly, dtype=float)
    inside = False
    j = len(p) - 1
    for i in range(len(p)):
        xi, yi = p[i]
        xj, yj = p[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-300) + xi:
            inside = not inside
        j = i
    return inside


def min_polygon_gap(a, b):
    """Smallest distance between two polylines' edges (0 if they cross). Brute force on vertices and segments."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if len(a) == 0 or len(b) == 0:
        return float("inf")

    def pt_seg(pts, s0, s1):
        d = s1 - s0
        l2 = (d ** 2).sum(axis=-1)
        t = np.clip(((pts[:, None, :] - s0[None]) * d[None]).sum(-1) / np.where(l2 == 0, 1, l2)[None], 0, 1)
        proj = s0[None] + t[..., None] * d[None]
        return np.sqrt(((pts[:, None, :] - proj) ** 2).sum(-1))

    a1, b1 = np.roll(a, -1, axis=0), np.roll(b, -1, axis=0)
    best = min(float(pt_seg(a, b, b1).min()), float(pt_seg(b, a, a1).min()))
    if self_intersections_between(a, b):
        return 0.0
    return best


def self_intersections_between(a, b):
    a0, a1 = a, np.roll(a, -1, axis=0)
    b0, b1 = b, np.roll(b, -1, axis=0)

    def orient(p1, p2, p3):
        return (p2[..., 0] - p1[..., 0]) * (p3[..., 1] - p1[..., 1]) - (p2[..., 1] - p1[..., 1]) * (p3[..., 0] - p1[..., 0])

    A0, A1 = a0[:, None, :], a1[:, None, :]
    B0, B1 = b0[None, :, :], b1[None, :, :]
    d1, d2 = orient(A0, A1, B0), orient(A0, A1, B1)
    d3, d4 = orient(B0, B1, A0), orient(B0, B1, A1)
    return bool(np.any((d1 * d2 < 0) & (d3 * d4 < 0)))


def hausdorff(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    d = np.sqrt(((a[:, None, :] - b[None, :, :]) ** 2).sum(-1))
    return float(max(d.min(axis=1).max(), d.min(axis=0).max()))


# --------------------------------------------------------------------------- stroke geometry

def miter_ratio(angle_deg):
    """Miter length divided by stroke width for an interior angle between two segments (SVG definition)."""
    s = math.sin(math.radians(angle_deg) / 2)
    return float("inf") if s <= 0 else 1.0 / s


def stroke_polygons(points, width, closed=False, join="miter", cap="butt", miterlimit=4.0):
    """Polygons whose union is the stroked outline of a polyline: segment quads, join shapes and caps."""
    p = np.asarray(points, dtype=float)
    keep = [0] + [i for i in range(1, len(p)) if np.hypot(*(p[i] - p[i - 1])) > 1e-9]
    p = p[keep]
    if closed and len(p) > 1 and np.hypot(*(p[0] - p[-1])) < 1e-9:
        p = p[:-1]
    n = len(p)
    h = width / 2.0
    polys = []
    if n < 2:
        if n == 1 and cap == "round":
            t = np.linspace(0, 2 * math.pi, 32, endpoint=False)
            polys.append(np.column_stack([p[0, 0] + h * np.cos(t), p[0, 1] + h * np.sin(t)]))
        elif n == 1 and cap == "square":
            polys.append(np.array([[p[0, 0] - h, p[0, 1] - h], [p[0, 0] + h, p[0, 1] - h],
                                   [p[0, 0] + h, p[0, 1] + h], [p[0, 0] - h, p[0, 1] + h]]))
        return polys
    m = n if closed else n - 1
    dirs = []
    for i in range(m):
        a, b = p[i], p[(i + 1) % n]
        d = b - a
        d = d / np.hypot(*d)
        dirs.append(d)
    for i in range(m):
        a, b = p[i], p[(i + 1) % n]
        d = dirs[i]
        nrm = np.array([-d[1], d[0]]) * h
        polys.append(np.array([a + nrm, b + nrm, b - nrm, a - nrm]))
    joints = range(m) if closed else range(1, m)
    for i in joints:
        d0 = dirs[(i - 1) % m]
        d1 = dirs[i % m]
        c = p[i % n]
        cross = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(cross) < 1e-9 and np.dot(d0, d1) > 0:
            continue
        if join == "round":
            t = np.linspace(0, 2 * math.pi, 32, endpoint=False)
            polys.append(np.column_stack([c[0] + h * np.cos(t), c[1] + h * np.sin(t)]))
            continue
        sign = -1.0 if cross > 0 else 1.0  # outer side is opposite the turn
        n0 = np.array([-d0[1], d0[0]]) * h * sign
        n1 = np.array([-d1[1], d1[0]]) * h * sign
        o0, o1 = c + n0, c + n1
        tri = np.array([c, o0, o1])
        if join == "bevel":
            polys.append(tri)
            continue
        cos_t = float(np.clip(np.dot(-d0, d1), -1, 1))
        theta = math.degrees(math.acos(cos_t))  # interior angle
        if miter_ratio(theta) <= miterlimit and theta > 1e-6:
            bis = n0 + n1
            bl2 = float(np.dot(bis, bis))
            if bl2 > 1e-12:
                tip = c + bis * (2 * h * h / bl2)
                polys.append(np.array([c, o0, tip, o1]))
                continue
        polys.append(tri)
    if not closed:
        for end, d in ((p[0], -dirs[0]), (p[-1], dirs[-1])):
            if cap == "square":
                nrm = np.array([-d[1], d[0]]) * h
                polys.append(np.array([end + nrm, end + nrm + d * h, end - nrm + d * h, end - nrm]))
            elif cap == "round":
                t = np.linspace(0, 2 * math.pi, 32, endpoint=False)
                polys.append(np.column_stack([end[0] + h * np.cos(t), end[1] + h * np.sin(t)]))
    return polys


# --------------------------------------------------------------------------- rasteriser

def coverage_from_polys(size, polys, fill_rule="nonzero", supersample=4):
    """Anti-aliased coverage (H, W) in [0, 1] for closed polygons in pixel coordinates (pixel (i, j) covers
    [i, i+1) x [j, j+1)). Coverage is the fraction of ss x ss sample centres inside the shape, found with an exact
    scanline crossing test. fill_rule: 'nonzero', 'evenodd', or 'union' (every polygon counts as solid, used for
    stroke outlines)."""
    w, h = int(size[0]), int(size[1])
    ss = max(1, int(supersample))
    sw, sh = w * ss, h * ss
    rows_l, xs_l, dir_l = [], [], []
    for poly in polys:
        p = np.asarray(poly, dtype=float).reshape(-1, 2)
        if len(p) < 3:
            continue
        if fill_rule == "union" and signed_area(p) < 0:
            p = p[::-1]
        p = p * ss
        q = np.roll(p, -1, axis=0)
        x0, y0, x1, y1 = p[:, 0], p[:, 1], q[:, 0], q[:, 1]
        ylo, yhi = np.minimum(y0, y1), np.maximum(y0, y1)
        k0 = np.clip(np.ceil(ylo - 0.5).astype(np.int64), 0, sh)
        k1 = np.clip(np.ceil(yhi - 0.5).astype(np.int64), 0, sh)
        cnt = np.maximum(k1 - k0, 0)
        total = int(cnt.sum())
        if total == 0:
            continue
        e = np.repeat(np.arange(len(p)), cnt)
        offs = np.arange(total) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        rows = k0[e] + offs
        dy = (y1 - y0)[e]
        x = x0[e] + (rows + 0.5 - y0[e]) * (x1 - x0)[e] / np.where(dy == 0, 1, dy)
        rows_l.append(rows)
        xs_l.append(x)
        dir_l.append(np.where(dy > 0, 1, -1))
    if not rows_l:
        return np.zeros((h, w), dtype=np.float32)
    rows = np.concatenate(rows_l)
    xs = np.concatenate(xs_l)
    dirs = np.concatenate(dir_l)
    order = np.lexsort((xs, rows))
    rows, xs, dirs = rows[order], xs[order], dirs[order]
    n = len(rows)
    starts = np.flatnonzero(np.diff(rows, prepend=-1) != 0)
    counts = np.diff(np.append(starts, n))
    if fill_rule == "evenodd":
        idx_in_row = np.arange(n) - np.repeat(starts, counts)
        inside = (idx_in_row % 2) == 0
    else:
        csum = np.cumsum(dirs)
        base = np.where(starts > 0, csum[np.maximum(starts - 1, 0)], 0)
        wind = csum - np.repeat(base, counts)
        inside = wind != 0
    same_next = np.append(rows[1:] == rows[:-1], False)
    sel = inside & same_next
    ia = np.flatnonzero(sel)
    diff = np.zeros((sh, sw + 1), dtype=np.int32)
    if len(ia):
        ja = np.clip(np.ceil(xs[ia] - 0.5).astype(np.int64), 0, sw)
        jb = np.clip(np.ceil(xs[ia + 1] - 0.5).astype(np.int64), 0, sw)
        np.add.at(diff, (rows[ia], ja), 1)
        np.add.at(diff, (rows[ia], jb), -1)
    mask = (np.cumsum(diff, axis=1)[:, :sw] > 0).astype(np.float32)
    return mask.reshape(h, ss, w, ss).mean(axis=(1, 3))

def composite_over(canvas, coverage, colour, opacity=1.0):
    """Source-over of a flat colour with the given coverage onto an RGB float canvas (H, W, 3) in 0-255."""
    a = (coverage * opacity)[..., None]
    col = np.array(colour, dtype=np.float32)[None, None, :]
    return canvas * (1 - a) + col * a


def to_image(canvas):
    from PIL import Image
    return Image.fromarray(np.clip(np.rint(canvas), 0, 255).astype(np.uint8))


# --------------------------------------------------------------------------- image measurements

def gaussian_kernel(sigma):
    r = max(1, int(math.ceil(3 * sigma)))
    x = np.arange(-r, r + 1, dtype=np.float64)
    k = np.exp(-(x ** 2) / (2 * sigma ** 2))
    return (k / k.sum()).astype(np.float32)


def gaussian_blur(arr, sigma):
    """Separable Gaussian with edge replication; arr is (H, W) or (H, W, C)."""
    if sigma <= 0:
        return arr.astype(np.float32)
    k = gaussian_kernel(sigma)
    r = len(k) // 2
    a = arr.astype(np.float32)
    pad = [(r, r), (0, 0)] + [(0, 0)] * (a.ndim - 2)
    p = np.pad(a, pad, mode="edge")
    out = np.zeros_like(a)
    for i, kv in enumerate(k):
        out += kv * p[i:i + a.shape[0]]
    pad = [(0, 0), (r, r)] + [(0, 0)] * (a.ndim - 2)
    p = np.pad(out, pad, mode="edge")
    out2 = np.zeros_like(a)
    for i, kv in enumerate(k):
        out2 += kv * p[:, i:i + a.shape[1]]
    return out2


def luminance(rgb):
    a = np.asarray(rgb, dtype=np.float32)
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def sobel(gray):
    g = np.pad(gray.astype(np.float32), 1, mode="edge")
    gx = (g[:-2, 2:] + 2 * g[1:-1, 2:] + g[2:, 2:]) - (g[:-2, :-2] + 2 * g[1:-1, :-2] + g[2:, :-2])
    gy = (g[2:, :-2] + 2 * g[2:, 1:-1] + g[2:, 2:]) - (g[:-2, :-2] + 2 * g[:-2, 1:-1] + g[:-2, 2:])
    return gx, gy


def label_components(mask, connectivity=8):
    """Connected-component labelling by union-find on runs. Returns (labels, count); labels are 1..count."""
    m = np.asarray(mask, dtype=bool)
    h, w = m.shape
    labels = np.zeros((h, w), dtype=np.int32)
    parent = [0]

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    nxt = 1
    for y in range(h):
        row = m[y]
        x = 0
        while x < w:
            if not row[x]:
                x += 1
                continue
            x0 = x
            while x < w and row[x]:
                x += 1
            neigh = set()
            if y > 0:
                lo = max(0, x0 - (1 if connectivity == 8 else 0))
                hi = min(w, x + (1 if connectivity == 8 else 0))
                for v in np.unique(labels[y - 1, lo:hi]):
                    if v:
                        neigh.add(int(v))
            if neigh:
                base = min(neigh)
                labels[y, x0:x] = base
                for v in neigh:
                    union(base, v)
            else:
                parent.append(nxt)
                labels[y, x0:x] = nxt
                nxt += 1
    if nxt == 1:
        return labels, 0
    roots = np.array([find(i) for i in range(nxt)])
    uniq = np.unique(roots[1:])
    remap = np.zeros(nxt, dtype=np.int32)
    for new, r in enumerate(uniq, start=1):
        remap[roots == r] = new
    remap[0] = 0
    return remap[labels], len(uniq)


def load_rgba(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.convert("RGBA")


def rgba_array(img):
    return np.asarray(img, dtype=np.float32)


def ink_mask(rgba, background=None, tol=24.0):
    """Mask of 'drawn' pixels: alpha above a quarter where the image has transparency, otherwise colour distance
    from the background (default: the most common border colour)."""
    a = np.asarray(rgba, dtype=np.float32)
    alpha = a[..., 3]
    if alpha.min() < 250:
        return alpha > 64
    rgb = a[..., :3]
    if background is None:
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        vals, counts = np.unique(border.astype(np.int16), axis=0, return_counts=True)
        background = vals[counts.argmax()]
    dist = np.sqrt(((rgb - np.asarray(background, dtype=np.float32)) ** 2).sum(-1))
    return dist > tol


# --------------------------------------------------------------------------- scene model

KIND_DEFAULT = "rect"


def load_scene(spec):
    """Validate and normalise a scene spec. Returns a dict with frame, safe, elements (ordered by z, then source)."""
    if not isinstance(spec, dict):
        raise ValueError("scene must be an object")
    frame = spec.get("frame")
    if not isinstance(frame, dict):
        raise ValueError("scene.frame is required")
    fw = finite(frame.get("width"), "frame.width", minimum=1)
    fh = finite(frame.get("height"), "frame.height", minimum=1)
    fps = finite(frame.get("fps", 30), "frame.fps", minimum=0.001)
    dur = finite(frame.get("duration", 1.0), "frame.duration", minimum=0)
    safe = spec.get("safe")
    if safe is None:
        safe = {"left": 0, "top": 0, "right": fw, "bottom": fh}
    sl = finite(safe.get("left", 0), "safe.left")
    st = finite(safe.get("top", 0), "safe.top")
    sr = finite(safe.get("right", fw), "safe.right")
    sb = finite(safe.get("bottom", fh), "safe.bottom")
    if not (sl < sr and st < sb):
        raise ValueError("safe area must have left < right and top < bottom")
    elements = spec.get("elements")
    if not isinstance(elements, list):
        raise ValueError("scene.elements must be a list")
    seen = set()
    norm = []
    for i, el in enumerate(elements):
        if not isinstance(el, dict):
            raise ValueError(f"elements[{i}] must be an object")
        eid = str(el.get("id", f"el{i}"))
        if eid in seen:
            raise ValueError(f"duplicate element id {eid!r}")
        seen.add(eid)
        kind = el.get("kind", KIND_DEFAULT)
        if kind not in ("rect", "ellipse", "polygon", "path", "text"):
            raise ValueError(f"{eid}: kind must be rect, ellipse, polygon, path or text")
        item = dict(el)
        item["id"] = eid
        item["kind"] = kind
        item["z"] = float(el.get("z", 0))
        item["_order"] = i
        if kind in ("rect", "ellipse", "text"):
            box = el.get("box")
            if not (isinstance(box, list) and len(box) == 4):
                raise ValueError(f"{eid}: box [x, y, w, h] is required for {kind}")
            bx, by, bw, bh = (finite(v, f"{eid}.box") for v in box)
            if bw < 0 or bh < 0:
                raise ValueError(f"{eid}: box width and height must not be negative")
            item["box"] = [bx, by, bw, bh]
        elif kind == "polygon":
            pts = el.get("points")
            if not (isinstance(pts, list) and len(pts) >= 3):
                raise ValueError(f"{eid}: polygon needs at least three points")
            item["points"] = [[finite(p[0], f"{eid}.points"), finite(p[1], f"{eid}.points")] for p in pts]
        else:
            if not isinstance(el.get("d"), str):
                raise ValueError(f"{eid}: path needs d")
        tracks = {}
        for name, keys in (el.get("tracks") or {}).items():
            if name not in ("x", "y", "w", "h", "scale", "scale_x", "scale_y", "rotation", "opacity"):
                raise ValueError(f"{eid}: unknown track {name!r}")
            if isinstance(keys, dict) and "series" in keys:
                series = [finite(v, f"{eid}.tracks.{name}.series") for v in keys["series"]]
                tracks[name] = {"series": series, "fps": finite(keys.get("fps", fps), "series.fps", minimum=0.001),
                                "t0": finite(keys.get("t0", 0.0), "series.t0")}
            else:
                tracks[name] = validate_keys(keys, f"{eid}.tracks.{name}")
        item["tracks"] = tracks
        norm.append(item)
    ids = {e["id"] for e in norm}
    for e in norm:
        if e.get("parent") is not None and e["parent"] not in ids:
            raise ValueError(f"{e['id']}: parent {e['parent']!r} is not an element")
    # cycle check
    for e in norm:
        seen_p = set()
        cur = e
        while cur.get("parent") is not None:
            if cur["id"] in seen_p:
                raise ValueError(f"parent cycle through {cur['id']!r}")
            seen_p.add(cur["id"])
            cur = next(x for x in norm if x["id"] == cur["parent"])
    return {"frame": {"width": fw, "height": fh, "fps": fps, "duration": dur,
                      "background": frame.get("background", "#ffffff")},
            "safe": {"left": sl, "top": st, "right": sr, "bottom": sb},
            "elements": sorted(norm, key=lambda e: (e["z"], e["_order"])), "meta": spec.get("meta", {})}


def _track_value(tr, t):
    if isinstance(tr, dict):
        idx = (t - tr["t0"]) * tr["fps"]
        s = tr["series"]
        if not s:
            return 0.0
        if idx <= 0:
            return s[0]
        if idx >= len(s) - 1:
            return s[-1]
        i = int(math.floor(idx))
        return s[i] + (s[i + 1] - s[i]) * (idx - i)
    return eval_track(tr, t)


def rest_polygon(el, text_measure=None):
    """Rest-pose outline of an element in frame coordinates (rest values of box, points or path)."""
    kind = el["kind"]
    if kind in ("rect", "text"):
        x, y, w, h = el["box"]
        return np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], dtype=float)
    if kind == "ellipse":
        x, y, w, h = el["box"]
        t = np.linspace(0, 2 * math.pi, 96, endpoint=False)
        return np.column_stack([x + w / 2 + w / 2 * np.cos(t), y + h / 2 + h / 2 * np.sin(t)])
    if kind == "polygon":
        return np.array(el["points"], dtype=float)
    subs = parse_path(el["d"])
    pts = [flatten_subpath(s, 0.1) for s in subs]
    return np.vstack(pts) if pts else np.zeros((0, 2))


def element_rest_box(el):
    if "box" in el:
        return el["box"]
    b = bbox(rest_polygon(el))
    return [b[0], b[1], b[2] - b[0], b[3] - b[1]]


def local_matrix(el, t):
    """Local transform at time t: move to the animated position, then rotate and scale about the anchor."""
    box = element_rest_box(el)
    rx, ry, rw, rh = box
    tr = el["tracks"]
    x = _track_value(tr["x"], t) if "x" in tr else rx
    y = _track_value(tr["y"], t) if "y" in tr else ry
    s = _track_value(tr["scale"], t) if "scale" in tr else 1.0
    sx = s * (_track_value(tr["scale_x"], t) if "scale_x" in tr else 1.0)
    sy = s * (_track_value(tr["scale_y"], t) if "scale_y" in tr else 1.0)
    rot = _track_value(tr["rotation"], t) if "rotation" in tr else 0.0
    anchor = el.get("anchor", [0.5, 0.5])
    ax = rx + anchor[0] * rw
    ay = ry + anchor[1] * rh
    m = mat_translate(x - rx, y - ry) @ mat_about(mat_rotate(rot) @ mat_scale(sx, sy), ax, ay)
    return m


def world_matrix(scene, el, t, _cache=None):
    m = local_matrix(el, t)
    if el.get("parent") is not None:
        parent = next(e for e in scene["elements"] if e["id"] == el["parent"])
        m = world_matrix(scene, parent, t) @ m
    return m


def element_polygon(scene, el, t):
    """Outline of an element at time t in frame coordinates, with width/height tracks applied to rect, ellipse
    and text boxes."""
    tr = el["tracks"]
    if el["kind"] in ("rect", "ellipse", "text") and ("w" in tr or "h" in tr):
        x, y, w, h = el["box"]
        nw = _track_value(tr["w"], t) if "w" in tr else w
        nh = _track_value(tr["h"], t) if "h" in tr else h
        tmp = dict(el)
        tmp["box"] = [x, y, nw, nh]
        base = rest_polygon(tmp)
    else:
        base = rest_polygon(el)
    return apply_matrix(world_matrix(scene, el, t), base)


def element_opacity(scene, el, t):
    o = _track_value(el["tracks"]["opacity"], t) if "opacity" in el["tracks"] else 1.0
    o = float(el.get("opacity", 1.0)) * o
    if el.get("parent") is not None:
        parent = next(e for e in scene["elements"] if e["id"] == el["parent"])
        o *= element_opacity(scene, parent, t)
    return max(0.0, min(1.0, o))


def frame_times(scene):
    fps = scene["frame"]["fps"]
    dur = scene["frame"]["duration"]
    n = max(1, int(round(dur * fps)))
    return [i / fps for i in range(n)] if dur > 0 else [0.0]


# --------------------------------------------------------------------------- morph correspondence

def corner_indices(pts, closed=True, threshold_deg=35.0, min_gap_fraction=0.01):
    """Indices of vertices where the path turns by more than threshold_deg (landmarks: corners and cusps)."""
    p = np.asarray(pts, dtype=float)
    n = len(p)
    if n < 3:
        return []
    prev = p - np.roll(p, 1, axis=0)
    nxt = np.roll(p, -1, axis=0) - p
    a1 = np.arctan2(prev[:, 1], prev[:, 0])
    a2 = np.arctan2(nxt[:, 1], nxt[:, 0])
    turn = np.degrees(np.abs((a2 - a1 + np.pi) % (2 * np.pi) - np.pi))
    if not closed:
        turn[0] = turn[-1] = 0.0
    idx = [int(i) for i in np.flatnonzero(turn > threshold_deg)]
    seg = np.hypot(*np.diff(np.vstack([p, p[:1]]) if closed else p, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(cum[-1]) or 1.0
    kept = []
    for i in idx:
        if kept and (cum[i] - cum[kept[-1]]) / total < min_gap_fraction:
            if turn[i] > turn[kept[-1]]:
                kept[-1] = i
            continue
        kept.append(i)
    if closed and len(kept) > 1 and (total - cum[kept[-1]] + cum[kept[0]]) / total < min_gap_fraction:
        kept.pop()
    return kept


def _span_resample(pts, i0, i1, m, closed):
    """m points along the path from vertex i0 to vertex i1 (exclusive of the end), arc-length spaced."""
    p = np.asarray(pts, dtype=float)
    n = len(p)
    if i1 <= i0:
        i1 += n
    idx = np.arange(i0, i1 + 1) % n
    chain = p[idx]
    seg = np.hypot(*np.diff(chain, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    if cum[-1] <= 0:
        return np.repeat(chain[:1], m, axis=0)
    t = np.arange(m) * cum[-1] / m
    return np.column_stack([np.interp(t, cum, chain[:, 0]), np.interp(t, cum, chain[:, 1])])


def _normalise(p):
    c = p.mean(axis=0)
    q = p - c
    s = math.sqrt(float((q ** 2).sum(axis=1).mean())) or 1.0
    return q / s, c, s


def best_cyclic_shift(a, b, allow_reverse=True):
    """Shift (and direction) of closed point set b that minimises squared distance to a after centring and
    scaling both. Returns (shift, reversed, rms) where b_aligned = roll(b[::-1] if reversed else b, -shift)."""
    an, _, _ = _normalise(np.asarray(a, dtype=float))
    best = (0, False, float("inf"))
    for rev in ([False, True] if allow_reverse else [False]):
        bb = np.asarray(b, dtype=float)
        bb = bb[::-1] if rev else bb
        bn, _, _ = _normalise(bb)
        n = len(an)
        # cost for every shift via the cross-correlation identity: |a-b_s|^2 = |a|^2+|b|^2-2 a.b_s
        fa = np.fft.rfft(an[:, 0]), np.fft.rfft(an[:, 1])
        fb = np.fft.rfft(bn[:, 0]), np.fft.rfft(bn[:, 1])
        corr = np.fft.irfft(np.conj(fa[0]) * fb[0], n) + np.fft.irfft(np.conj(fa[1]) * fb[1], n)
        cost = (an ** 2).sum() + (bn ** 2).sum() - 2 * corr  # corr[s] = sum a_i . b_{i+s}
        s = int(np.argmin(cost))
        rms = math.sqrt(max(0.0, float(cost[s])) / n)
        if rms < best[2]:
            best = (s, rev, rms)
    return best


def _arc_fractions(pts, idxs):
    q = np.vstack([pts, pts[:1]])
    seg = np.hypot(*np.diff(q, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    tot = cum[-1] or 1.0
    out = []
    for a, b in zip(idxs, idxs[1:] + idxs[:1]):
        length = cum[b] - cum[a] if b > a else cum[-1] - cum[a] + cum[b]
        out.append(length / tot)
    return np.array(out)


def resample_keeping_corners(pts, n, closed=True, threshold_deg=35.0):
    """Arc-length resampling that keeps the outline's own corners as sample points, so the first and last frame
    of a morph reproduce the drawn shape instead of rounding its corners."""
    p = np.asarray(pts, dtype=float)
    ci = corner_indices(p, closed, threshold_deg) if closed else []
    if len(ci) < 2 or n < 2 * len(ci):
        return resample_polyline(p, n, closed)
    frac = _arc_fractions(p, ci)
    counts = np.maximum(1, np.floor(frac * n + 1e-9).astype(int))
    while counts.sum() < n:
        counts[int(np.argmax(frac * n - counts))] += 1
    while counts.sum() > n:
        counts[int(np.argmax(counts))] -= 1
    k = len(ci)
    return np.vstack([_span_resample(p, ci[i], ci[(i + 1) % k], int(counts[i]), True) for i in range(k)])

def align_closed(src, dst, n=64, landmarks=True, threshold_deg=35.0):
    """Equal-count correspondence between two closed outlines.

    Landmark mode needs the same number (>= 2) of corners on both; each corner then maps to a corner and the spans
    between corners are resampled with the same number of points. Otherwise both are resampled by arc length and
    dst is rotated (and reversed if needed) to the best start point. Returns (A, B, info)."""
    s = np.asarray(src, dtype=float)
    d = np.asarray(dst, dtype=float)
    cs = corner_indices(s, True, threshold_deg) if landmarks else []
    cd = corner_indices(d, True, threshold_deg) if landmarks else []
    info = {"mode": "arc-length", "corners_source": len(cs), "corners_target": len(cd), "points": n}
    if landmarks and len(cs) == len(cd) and len(cs) >= 2 and n >= 2 * len(cs):
        k = len(cs)
        best = None
        sn, _, _ = _normalise(s[cs])
        for rev in (False, True):
            dd_ = d[::-1] if rev else d
            ci = corner_indices(dd_, True, threshold_deg)
            if len(ci) != k:
                continue
            for sh in range(k):
                rolled_ = [ci[(i + sh) % k] for i in range(k)]
                dn, _, _ = _normalise(dd_[rolled_])
                cost = float(((sn - dn) ** 2).sum())
                if best is None or cost < best[0]:
                    best = (cost, rev, sh, rolled_, dd_)
        if best is not None:
            _, rev, sh, rolled, dd = best
            frac = (_arc_fractions(s, cs) + _arc_fractions(dd, rolled)) / 2
            counts = np.maximum(1, np.floor(frac * n + 1e-9).astype(int))
            while counts.sum() < n:
                counts[int(np.argmax(frac * n - counts))] += 1
            while counts.sum() > n:
                counts[int(np.argmax(counts))] -= 1
            A = np.vstack([_span_resample(s, cs[i], cs[(i + 1) % k], int(counts[i]), True) for i in range(k)])
            B = np.vstack([_span_resample(dd, rolled[i], rolled[(i + 1) % k], int(counts[i]), True) for i in range(k)])
            info.update({"mode": "landmarks", "reversed": bool(rev), "corner_shift": int(sh), "span_points": counts.tolist()})
            info["rms"] = float(math.sqrt(((_normalise(A)[0] - _normalise(B)[0]) ** 2).sum(axis=1).mean()))
            return A, B, info
    A = resample_keeping_corners(s, n, True, threshold_deg)
    B = resample_keeping_corners(d, n, True, threshold_deg)
    shift, rev, rms = best_cyclic_shift(A, B)
    B = B[::-1] if rev else B
    B = np.roll(B, -shift, axis=0)
    info.update({"shift": int(shift), "reversed": bool(rev), "rms": float(rms)})
    return A, B, info

def align_open(src, dst, n=64):
    """Equal-count correspondence for open paths; the better of forward and reversed direction by end distance."""
    A = resample_polyline(src, n, False)
    B = resample_polyline(dst, n, False)
    fwd = float(((A - B) ** 2).sum())
    rev = float(((A - B[::-1]) ** 2).sum())
    if rev < fwd:
        B = B[::-1]
    return A, B, {"mode": "arc-length-open", "reversed": bool(rev < fwd), "points": n,
                  "rms": float(math.sqrt(min(fwd, rev) / n))}


def chord_crossings(a, b):
    """Number of crossing pairs among the connector chords a_i -> b_i; a high count means a twisted correspondence."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)

    def orient(p1, p2, p3):
        return (p2[..., 0] - p1[..., 0]) * (p3[..., 1] - p1[..., 1]) - (p2[..., 1] - p1[..., 1]) * (p3[..., 0] - p1[..., 0])
    A0, A1 = a[:, None, :], b[:, None, :]
    B0, B1 = a[None, :, :], b[None, :, :]
    c = (orient(A0, A1, B0) * orient(A0, A1, B1) < 0) & (orient(B0, B1, A0) * orient(B0, B1, A1) < 0)
    return int(np.triu(c, 1).sum())


def interpolate_shapes(A, B, u_move, u_shape=None):
    """Blend aligned point sets. With one parameter this is straight point interpolation; with two, position and
    size follow u_move while the size-normalised shape follows u_shape."""
    if u_shape is None or u_shape == u_move:
        return (1 - u_move) * A + u_move * B
    an, ca, sa = _normalise(A)
    bn, cb, sb = _normalise(B)
    c = ca + (cb - ca) * u_move
    s = sa * (sb / sa) ** u_move
    shape = (1 - u_shape) * an + u_shape * bn
    return c + shape * s


def shapes_from_subpaths(subs, tol=0.05):
    """Closed/open flattened outlines with role (outer or hole by containment parity) and area, sorted by area."""
    outs = []
    for k, s in enumerate(subs):
        pts = flatten_subpath(s, tol)
        if len(pts) < 2:
            continue
        outs.append({"index": k, "points": pts, "closed": bool(s["closed"]), "area": abs(signed_area(pts)) if s["closed"] else 0.0,
                     "signed_area": signed_area(pts) if s["closed"] else 0.0})
    for o in outs:
        depth = 0
        if o["closed"]:
            probe = o["points"][0]
            for other in outs:
                if other is not o and other["closed"] and other["area"] > o["area"] and point_in_polygon(probe, other["points"]):
                    depth += 1
        o["role"] = "hole" if depth % 2 == 1 else "outer"
    return sorted(outs, key=lambda o: -o["area"])
