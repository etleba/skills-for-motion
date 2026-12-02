#!/usr/bin/env python3
"""Fit explicit rigid 4x4 motion handles to persistent 3D point tracks."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text
from _schema_check import require_valid


def finite(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def integer(value, label):
    number = finite(value, label)
    if not number.is_integer():
        raise ValueError(f"{label} must be an integer frame")
    return int(number)

def vec3(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    return [finite(x, label) for x in value]


def add(a, b): return [a[i] + b[i] for i in range(3)]
def sub(a, b): return [a[i] - b[i] for i in range(3)]
def mul(a, s): return [x * s for x in a]
def dot(a, b): return sum(a[i] * b[i] for i in range(3))
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def norm(a): return math.sqrt(dot(a, a))


def centroid(points):
    return [sum(p[i] for p in points) / len(points) for i in range(3)]


def noncollinear(points, eps=1e-10):
    if len(points) < 3:
        return False
    origin = points[0]
    rays = [sub(p, origin) for p in points[1:]]
    return any(norm(cross(a, b)) > eps for i, a in enumerate(rays) for b in rays[i + 1:])


def covariance(source, target):
    s = [[0.0] * 3 for _ in range(3)]
    for p, q in zip(source, target):
        for i in range(3):
            for j in range(3):
                s[i][j] += p[i] * q[j]
    return s


def horn_matrix(s):
    sxx, sxy, sxz = s[0]
    syx, syy, syz = s[1]
    szx, szy, szz = s[2]
    return [[sxx + syy + szz, syz - szy, szx - sxz, sxy - syx],
            [syz - szy, sxx - syy - szz, sxy + syx, szx + sxz],
            [szx - sxz, sxy + syx, -sxx + syy - szz, syz + szy],
            [sxy - syx, szx + sxz, syz + szy, -sxx - syy + szz]]


def dominant_eigenvector(matrix, iterations=80):
    shift = max(sum(abs(x) for x in row) for row in matrix) + 1.0
    shifted = [[matrix[i][j] + (shift if i == j else 0.0) for j in range(4)] for i in range(4)]
    v = [1.0, 0.0, 0.0, 0.0]
    for _ in range(iterations):
        w = [sum(shifted[i][j] * v[j] for j in range(4)) for i in range(4)]
        length = math.sqrt(sum(x * x for x in w))
        if length <= 1e-15:
            raise ValueError("rigid fit is numerically degenerate")
        v = [x / length for x in w]
    return v


def quat_rotation(q):
    w, x, y, z = q
    return [[1 - 2*y*y - 2*z*z, 2*x*y - 2*z*w, 2*x*z + 2*y*w],
            [2*x*y + 2*z*w, 1 - 2*x*x - 2*z*z, 2*y*z - 2*x*w],
            [2*x*z - 2*y*w, 2*y*z + 2*x*w, 1 - 2*x*x - 2*y*y]]


def mvec(matrix, vector):
    return [sum(matrix[i][j] * vector[j] for j in range(3)) for i in range(3)]


def fit_rigid(source, target):
    if len(source) != len(target) or len(source) < 3:
        raise ValueError("rigid fit needs at least three paired points")
    if not noncollinear(source):
        raise ValueError("source points are collinear; rotation about the line is underdetermined")
    cs, ct = centroid(source), centroid(target)
    ps = [sub(p, cs) for p in source]
    pt = [sub(q, ct) for q in target]
    q = dominant_eigenvector(horn_matrix(covariance(ps, pt)))
    if q[0] < 0:
        q = [-x for x in q]
    rotation = quat_rotation(q)
    translation = sub(ct, mvec(rotation, cs))
    predicted = [add(mvec(rotation, p), translation) for p in source]
    errors = [math.dist(a, b) for a, b in zip(predicted, target)]
    rms = math.sqrt(sum(e * e for e in errors) / len(errors))
    matrix = [[rotation[r][c] for c in range(3)] + [translation[r]] for r in range(3)]
    matrix.append([0.0, 0.0, 0.0, 1.0])
    return {"matrix": matrix, "quaternion_wxyz": q, "translation": translation,
            "rms_residual": rms, "max_residual": max(errors), "residuals": errors}


def parse_tracks(spec):
    tracks = spec.get("tracks")
    if not isinstance(tracks, dict) or len(tracks) < 3:
        raise ValueError("tracks must contain at least three point tracks")
    parsed = {}
    for ident, samples in tracks.items():
        if not isinstance(ident, str) or not ident or not isinstance(samples, list) or not samples:
            raise ValueError("track ids and sample arrays must be non-empty")
        values = {}
        for i, sample in enumerate(samples):
            frame = integer(sample["frame"], f"{ident}[{i}].frame")
            if frame in values:
                raise ValueError(f"{ident}: duplicate frame {frame}")
            values[frame] = vec3(sample["position"], f"{ident}[{i}].position")
        parsed[ident] = values
    return parsed


def fit(spec):
    require_valid(spec, "rigid-track-fit.schema.json")
    tracks = parse_tracks(spec)
    ids = spec.get("group_ids", list(tracks))
    if not isinstance(ids, list) or len(ids) < 3 or any(str(i) not in tracks for i in ids):
        raise ValueError("group_ids must name at least three supplied tracks")
    ids = [str(i) for i in ids]
    reference_frame = integer(spec.get("reference_frame", min(min(v) for v in tracks.values())), "reference_frame")
    if any(reference_frame not in tracks[i] for i in ids):
        raise ValueError("every group track needs a sample at reference_frame")
    source = [tracks[i][reference_frame] for i in ids]
    frames = spec.get("frames")
    if frames is None:
        frames = sorted(set.intersection(*(set(tracks[i]) for i in ids)))
    if not isinstance(frames, list) or not frames:
        raise ValueError("frames must be a non-empty array")
    threshold = spec.get("max_rms_residual")
    threshold = None if threshold is None else finite(threshold, "max_rms_residual")
    if threshold is not None and threshold < 0:
        raise ValueError("max_rms_residual must be non-negative")
    rows = []
    for frame_value in frames:
        frame = integer(frame_value, "frames")
        present = [i for i in ids if frame in tracks[i]]
        if len(present) < 3:
            rows.append({"frame": frame, "status": "INSUFFICIENT_TRACKS", "used_ids": present})
            continue
        src = [tracks[i][reference_frame] for i in present]
        dst = [tracks[i][frame] for i in present]
        try:
            result = fit_rigid(src, dst)
        except ValueError as exc:
            rows.append({"frame": frame, "status": "UNDERDETERMINED", "used_ids": present, "reason": str(exc)})
            continue
        result.update({"frame": frame, "used_ids": present})
        result["status"] = "WARN" if threshold is not None and result["rms_residual"] > threshold else "PASS"
        rows.append(result)
    return {"reference_frame": reference_frame, "group_ids": ids, "fits": rows,
            "interpretation_boundary": "The fitted transform is a best rigid handle for the declared corresponding tracks. High residual means the group is non-rigid, mistracked or too weakly constrained; split the group or use a deformable control representation rather than forcing the rigid fit."}


def self_test():
    source = {"a": [0,0,0], "b": [1,0,0], "c": [0,1,0], "d": [0,0,1]}
    target = {k: [-v[1] + 1, v[0] + 2, v[2] + 3] for k, v in source.items()}
    tracks = {k: [{"frame": 0, "position": v}, {"frame": 1, "position": target[k]}] for k, v in source.items()}
    result = fit({"tracks": tracks, "reference_frame": 0, "frames": [1], "max_rms_residual": 1e-7})
    row = result["fits"][0]
    assert row["status"] == "PASS" and row["rms_residual"] < 1e-7
    assert math.dist(row["translation"], [1,2,3]) < 1e-7
    return {"status": "PASS", "rms": row["rms_residual"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON tracked-point specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else fit(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
