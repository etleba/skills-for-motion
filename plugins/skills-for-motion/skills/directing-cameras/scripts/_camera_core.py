"""Import-only camera maths for the Directing Cameras scripts. Never run directly.

Conventions (identical to the `animating-in-3d` skill; adapted and retested here, never imported):
- right-handed world, column vectors, metres unless a spec states otherwise;
- a camera looks down its local -Z axis with +Y up and +X right (OpenGL, USD, Blender);
- quaternions are [w, x, y, z]; q and -q are the same orientation and are kept on one hemisphere;
- image pixels have their origin at the top-left corner, u to the right and v downwards;
- focal length and filmback share millimetres; depth is distance along the viewing axis.

Lens gate fit decides which filmback dimension maps to which image dimension:
`horizontal` maps filmback width to image width, `vertical` maps height to height, `fill` covers the
image with the filmback (the larger pixels-per-mm), `overscan` fits the whole filmback inside the image
(the smaller), and `auto` applies the filmback width to the larger image dimension as Blender does.
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

EPS = 1e-12
SEVERITY = {"PASS": 0, "WARN": 1, "FAIL": 2}


# ---------------------------------------------------------------- findings and input

def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def overall(findings):
    return max((f["status"] for f in findings), key=lambda s: SEVERITY.get(s, 0), default="PASS")


def num(value, label, minimum=None, maximum=None, exclusive_min=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a number")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    if minimum is not None and out < minimum:
        raise ValueError(f"{label} must be >= {minimum}")
    if maximum is not None and out > maximum:
        raise ValueError(f"{label} must be <= {maximum}")
    if exclusive_min is not None and out <= exclusive_min:
        raise ValueError(f"{label} must be > {exclusive_min}")
    return out


def vec(value, label, size=3):
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError(f"{label} must be a list of {size} numbers")
    return [num(x, f"{label}[{i}]") for i, x in enumerate(value)]


def load_json(path):
    raw = Path(path).read_bytes()
    for bom, codec in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if raw.startswith(bom):
            text = raw.decode(codec)
            break
    else:
        text = raw.decode("utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the JSON root must be an object")
    return data


# ---------------------------------------------------------------- safe output

def _target(output, sources, force):
    target = Path(output).expanduser().resolve()
    for source in sources or ():
        if source and target == Path(source).expanduser().resolve():
            raise ValueError(f"refusing to overwrite an input file: {target}")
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


def write_bytes(data, output, sources=(), force=False):
    """Write atomically, refusing to replace an existing file without force or to overwrite an input."""
    target = _target(output, sources, force)
    handle, temp = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        _replace(temp, target)
    except Exception:
        Path(temp).unlink(missing_ok=True)
        raise
    return str(target)


def emit(report, output=None, sources=(), force=False):
    """Print the JSON report; with an output path, also write the same document there."""
    text = json.dumps(report, indent=2, sort_keys=True, default=_json_default) + "\n"
    if output:
        report_path = write_bytes(text.encode("utf-8"), output, sources, force)
        sys.stdout.write(text)
        return report_path
    sys.stdout.write(text)
    return None


def _json_default(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    raise TypeError(f"not JSON serialisable: {type(value).__name__}")


def run_cli(handler, args, sources=()):
    """Run one subcommand handler and turn errors into a JSON error on stderr with exit 2."""
    try:
        report = handler(args)
        emit(report, getattr(args, "output", None), sources, getattr(args, "force", False))
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, KeyError, TypeError, FileExistsError, FileNotFoundError, OSError) as exc:
        sys.stderr.write(json.dumps({"status": "ERROR", "error": str(exc), "error_type": type(exc).__name__}) + "\n")
        return 2


# ---------------------------------------------------------------- vectors

def add(a, b): return [x + y for x, y in zip(a, b)]
def sub(a, b): return [x - y for x, y in zip(a, b)]
def mul(a, s): return [x * s for x in a]
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
def norm(a): return math.sqrt(dot(a, a))
def lerp(a, b, t): return [x + (y - x) * t for x, y in zip(a, b)]


def unit(a, label="vector"):
    n = norm(a)
    if n <= EPS:
        raise ValueError(f"{label} has zero length")
    return [x / n for x in a]


def rodrigues(v, axis, angle):
    k = unit(axis, "rotation axis")
    c, s = math.cos(angle), math.sin(angle)
    return add(add(mul(v, c), mul(cross(k, v), s)), mul(k, dot(k, v) * (1 - c)))


def any_perpendicular(v):
    basis = min(([1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]), key=lambda a: abs(dot(a, v)))
    return unit(cross(v, basis), "perpendicular")


# ---------------------------------------------------------------- quaternions [w, x, y, z]

def q_normalize(q, label="quaternion"):
    q = [float(x) for x in q]
    n = math.sqrt(sum(x * x for x in q))
    if n <= EPS:
        raise ValueError(f"{label} is a zero quaternion")
    return [x / n for x in q]


def q_mul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return [w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
            w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2]


def q_conj(q): return [q[0], -q[1], -q[2], -q[3]]


def q_from_axis_angle(axis, angle):
    k = unit(axis, "axis")
    s = math.sin(angle / 2)
    return [math.cos(angle / 2), k[0] * s, k[1] * s, k[2] * s]


def q_to_matrix(q):
    w, x, y, z = q_normalize(q)
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
            [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
            [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]


def q_from_matrix(m):
    """Shepperd's method; returns a unit quaternion with w >= 0."""
    t = m[0][0] + m[1][1] + m[2][2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [0.25 * s, (m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s]
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        s = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2
        q = [(m[2][1] - m[1][2]) / s, 0.25 * s, (m[0][1] + m[1][0]) / s, (m[0][2] + m[2][0]) / s]
    elif m[1][1] > m[2][2]:
        s = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2
        q = [(m[0][2] - m[2][0]) / s, (m[0][1] + m[1][0]) / s, 0.25 * s, (m[1][2] + m[2][1]) / s]
    else:
        s = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2
        q = [(m[1][0] - m[0][1]) / s, (m[0][2] + m[2][0]) / s, (m[1][2] + m[2][1]) / s, 0.25 * s]
    q = q_normalize(q)
    return q if q[0] >= 0 else [-x for x in q]


def q_angle_deg(a, b):
    d = max(-1.0, min(1.0, abs(dot(q_normalize(a), q_normalize(b)))))
    return math.degrees(2.0 * math.acos(d))


def q_slerp(a, b, t):
    a, b = q_normalize(a), q_normalize(b)
    c = dot(a, b)
    if c < 0:
        b, c = [-x for x in b], -c
    c = min(1.0, c)
    if c > 0.9995:
        return q_normalize([x + (y - x) * t for x, y in zip(a, b)])
    theta = math.acos(c)
    s = math.sin(theta)
    return [math.sin((1 - t) * theta) / s * x + math.sin(t * theta) / s * y for x, y in zip(a, b)]


def q_hemisphere(sequence):
    """Flip signs so consecutive quaternions share a hemisphere; returns (list, flipped indices)."""
    out, flips = [], []
    for i, q in enumerate(sequence):
        q = q_normalize(q)
        if out and dot(out[-1], q) < 0:
            q = [-x for x in q]
            flips.append(i)
        out.append(q)
    return out, flips


def mat_vec(m, v): return [sum(m[r][c] * v[c] for c in range(3)) for r in range(3)]
def mat_t(m): return [list(row) for row in zip(*m)]
def mat_mul(a, b): return [[sum(a[r][k] * b[k][c] for k in range(3)) for c in range(3)] for r in range(3)]


# ---------------------------------------------------------------- camera orientation

def look_at_matrix(eye, target, up=(0.0, 1.0, 0.0), roll_deg=0.0, fallback_up=None):
    """Camera-to-world rotation whose -Z looks from eye to target.

    Returns (matrix, degenerate). When the view direction is parallel to `up`, `fallback_up`
    (for example the previous frame's camera up) is used, then any perpendicular axis.
    Positive roll turns the camera about its local +Z by the right-hand rule, so the horizon
    falls towards the right of frame.
    """
    forward = unit(sub(target, eye), "view direction (eye equals target)")
    right = cross(forward, list(up))
    degenerate = norm(right) <= 1e-6 * max(1.0, norm(list(up)))
    if degenerate:
        candidate = list(fallback_up) if fallback_up is not None else any_perpendicular(forward)
        right = cross(forward, candidate)
        if norm(right) <= 1e-9:
            right = cross(forward, any_perpendicular(forward))
    right = unit(right, "camera right")
    true_up = cross(right, forward)
    if abs(roll_deg) > 0:
        a = math.radians(roll_deg)
        back = mul(forward, -1.0)
        right = rodrigues(right, back, a)
        true_up = rodrigues(true_up, back, a)
    back = mul(forward, -1.0)
    m = [[right[0], true_up[0], back[0]], [right[1], true_up[1], back[1]], [right[2], true_up[2], back[2]]]
    return m, degenerate


def pose_rotation(sample, label="pose"):
    """Rotation matrix from a pose given as `rotation` [w,x,y,z] or `look_at` (+ `up`, `roll_deg`)."""
    if "rotation" in sample:
        return q_to_matrix(q_normalize(vec(sample["rotation"], f"{label}.rotation", 4), f"{label}.rotation"))
    if "look_at" in sample:
        m, _ = look_at_matrix(vec(sample["position"], f"{label}.position"), vec(sample["look_at"], f"{label}.look_at"),
                              vec(sample.get("up", [0, 1, 0]), f"{label}.up"), num(sample.get("roll_deg", 0.0), f"{label}.roll_deg"))
        return m
    raise ValueError(f"{label} needs `rotation` [w,x,y,z] or `look_at`")


def world_to_camera(point, position, rotation):
    return mat_vec(mat_t(rotation), sub(point, position))


# ---------------------------------------------------------------- lens and projection

class Lens:
    """Perspective (focal + filmback + gate fit) or orthographic (width/height in world units)."""

    def __init__(self, spec, frame, label="lens"):
        self.width = int(num(frame.get("width"), "frame.width", exclusive_min=0))
        self.height = int(num(frame.get("height"), "frame.height", exclusive_min=0))
        self.pixel_aspect = num(frame.get("pixel_aspect", 1.0), "frame.pixel_aspect", exclusive_min=0)
        self.display_width = self.width * self.pixel_aspect
        self.projection = str(spec.get("projection", "perspective"))
        if self.projection == "perspective":
            self.focal = num(spec.get("focal_mm"), f"{label}.focal_mm", exclusive_min=0)
            film = spec.get("filmback_mm", [36.0, 24.0])
            self.film_w, self.film_h = vec(film, f"{label}.filmback_mm", 2)
            if min(self.film_w, self.film_h) <= 0:
                raise ValueError(f"{label}.filmback_mm must be positive")
            self.fit = str(spec.get("gate_fit", "horizontal"))
            self.offset = vec(spec.get("film_offset_mm", [0.0, 0.0]), f"{label}.film_offset_mm", 2)
            if self.fit == "horizontal":
                self.ppm = self.display_width / self.film_w
            elif self.fit == "vertical":
                self.ppm = self.height / self.film_h
            elif self.fit == "fill":
                self.ppm = max(self.display_width / self.film_w, self.height / self.film_h)
            elif self.fit == "overscan":
                self.ppm = min(self.display_width / self.film_w, self.height / self.film_h)
            elif self.fit == "auto":
                self.ppm = (self.display_width if self.display_width >= self.height else self.height) / self.film_w
            else:
                raise ValueError(f"{label}.gate_fit must be horizontal, vertical, fill, overscan or auto")
        elif self.projection == "orthographic":
            if spec.get("ortho_width") is not None:
                self.ortho_scale = self.display_width / num(spec["ortho_width"], f"{label}.ortho_width", exclusive_min=0)
            elif spec.get("ortho_height") is not None:
                self.ortho_scale = self.height / num(spec["ortho_height"], f"{label}.ortho_height", exclusive_min=0)
            else:
                raise ValueError(f"{label}: orthographic projection needs ortho_width or ortho_height")
        else:
            raise ValueError(f"{label}.projection must be perspective or orthographic")
        self.near = num(spec.get("near", 0.01), f"{label}.near", exclusive_min=0)

    # effective image extent on the filmback, in mm
    def image_film_mm(self):
        return self.display_width / self.ppm, self.height / self.ppm

    def fov_deg(self):
        if self.projection != "perspective":
            return None, None
        w, h = self.image_film_mm()
        return (math.degrees(2 * math.atan(w / (2 * self.focal))), math.degrees(2 * math.atan(h / (2 * self.focal))))

    def focal_pixels(self):
        """(fx, fy, cx, cy) of the equivalent pinhole intrinsics in pixels."""
        if self.projection != "perspective":
            raise ValueError("focal pixels exist only for perspective projection")
        fy = self.focal * self.ppm
        fx = fy / self.pixel_aspect
        cx = self.width / 2 - self.offset[0] * self.ppm / self.pixel_aspect
        cy = self.height / 2 + self.offset[1] * self.ppm
        return fx, fy, cx, cy

    def project_camera(self, pc):
        """Camera-space point -> (u, v, depth). depth <= 0 means behind the camera."""
        depth = -pc[2]
        if self.projection == "perspective":
            if depth <= EPS:
                return None, None, depth
            fx, fy, cx, cy = self.focal_pixels()
            return cx + fx * pc[0] / depth, cy - fy * pc[1] / depth, depth
        s = self.ortho_scale
        return self.width / 2 + pc[0] * s / self.pixel_aspect, self.height / 2 - pc[1] * s, depth

    def pixels_per_world_unit(self, depth):
        if self.projection == "perspective":
            return self.focal * self.ppm / depth
        return self.ortho_scale

    def summary(self):
        if self.projection == "perspective":
            hfov, vfov = self.fov_deg()
            fx, fy, cx, cy = self.focal_pixels()
            w, h = self.image_film_mm()
            return {"projection": "perspective", "focal_mm": self.focal, "filmback_mm": [self.film_w, self.film_h],
                    "gate_fit": self.fit, "image_on_film_mm": [w, h], "horizontal_fov_deg": hfov,
                    "vertical_fov_deg": vfov, "fx_px": fx, "fy_px": fy, "principal_point_px": [cx, cy],
                    "frame": [self.width, self.height], "pixel_aspect": self.pixel_aspect}
        return {"projection": "orthographic", "pixels_per_unit": self.ortho_scale,
                "frame": [self.width, self.height], "pixel_aspect": self.pixel_aspect}


def project_point(point, position, rotation, lens):
    return lens.project_camera(world_to_camera(point, position, rotation))


# ---------------------------------------------------------------- homography (numpy)

def _normalising_transform(pts):
    pts = np.asarray(pts, dtype=float)
    centre = pts.mean(axis=0)
    mean_dist = np.sqrt(((pts - centre) ** 2).sum(axis=1)).mean()
    s = math.sqrt(2) / mean_dist if mean_dist > EPS else 1.0
    return np.array([[s, 0, -s * centre[0]], [0, s, -s * centre[1]], [0, 0, 1.0]])


def homography_dlt(src, dst):
    """Normalised direct linear transform: dst ~ H @ src for four or more 2D correspondences."""
    src = np.asarray(src, dtype=float)
    dst = np.asarray(dst, dtype=float)
    if src.shape != dst.shape or src.ndim != 2 or src.shape[1] != 2 or len(src) < 4:
        raise ValueError("homography needs four or more matching [x, y] pairs")
    ts, td = _normalising_transform(src), _normalising_transform(dst)
    sh = np.c_[src, np.ones(len(src))] @ ts.T
    dh = np.c_[dst, np.ones(len(dst))] @ td.T
    rows = []
    for (x, y, w), (u, v, z) in zip(sh, dh):
        rows.append([0, 0, 0, -z * x, -z * y, -z * w, v * x, v * y, v * w])
        rows.append([z * x, z * y, z * w, 0, 0, 0, -u * x, -u * y, -u * w])
    _, singular, vt = np.linalg.svd(np.asarray(rows))
    hn = vt[-1].reshape(3, 3)
    h = np.linalg.inv(td) @ hn @ ts
    if abs(h[2, 2]) > EPS:
        h = h / h[2, 2]
    rank_gap = float(singular[-2] / singular[0]) if singular[0] > EPS else 0.0
    return h, rank_gap


def apply_homography(h, pts):
    pts = np.asarray(pts, dtype=float)
    ph = np.c_[pts, np.ones(len(pts))] @ np.asarray(h).T
    return ph[:, :2] / ph[:, 2:3]


def refine_homography(h, src, dst, iterations=50):
    """Levenberg-Marquardt on the forward transfer error sum |H(src) - dst|^2, starting from the DLT."""
    src = np.asarray(src, dtype=float); dst = np.asarray(dst, dtype=float)
    p = (np.asarray(h, dtype=float) / h[2, 2]).ravel()[:8]
    def resid(q):
        return (apply_homography(np.r_[q, 1.0].reshape(3, 3), src) - dst).ravel()
    r = resid(p); cost = float(r @ r); lam = 1e-3
    for _ in range(iterations):
        J = np.empty((len(r), 8))
        for j in range(8):
            step = 1e-7 * max(1.0, abs(p[j]))
            q = p.copy(); q[j] += step
            J[:, j] = (resid(q) - r) / step
        A = J.T @ J; g = J.T @ r
        improved = False
        for _ in range(10):
            delta = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-18), -g)
            rt = resid(p + delta); ct = float(rt @ rt)
            if ct < cost:
                p, r, cost, lam, improved = p + delta, rt, ct, max(lam / 10, 1e-15), True
                break
            lam *= 10
        if not improved or float(np.abs(delta).max()) < 1e-14:
            break
    return np.r_[p, 1.0].reshape(3, 3)
