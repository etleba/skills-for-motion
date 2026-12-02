#!/usr/bin/env python3
"""Bake sparse TRS animation to an explicit receiver frame rate with quaternion SLERP."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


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

def vector(value, size, label):
    if not isinstance(value, list) or len(value) != size:
        raise ValueError(f"{label} must contain {size} values")
    return [finite(x, label) for x in value]


def dot(a, b): return sum(x * y for x, y in zip(a, b))
def normalize(q):
    length = math.sqrt(dot(q, q))
    if length <= 1e-12: raise ValueError("zero quaternion")
    return [x / length for x in q]


def slerp(a, b, t):
    a, b = normalize(a), normalize(b)
    cosine = dot(a, b)
    if cosine < 0:
        b = [-x for x in b]
        cosine = -cosine
    cosine = max(-1.0, min(1.0, cosine))
    if cosine > 0.9995:
        return normalize([x + (y - x) * t for x, y in zip(a, b)])
    theta = math.acos(cosine)
    scale = math.sin(theta)
    left = math.sin((1 - t) * theta) / scale
    right = math.sin(t * theta) / scale
    return [left * x + right * y for x, y in zip(a, b)]


def parse_keys(raw, size, label, quaternion=False):
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{label} must be a non-empty key array")
    rows = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict): raise ValueError(f"{label}[{i}] must be an object")
        time = finite(item.get("time"), f"{label}[{i}].time")
        value = vector(item.get("value"), size, f"{label}[{i}].value")
        rows.append((time, normalize(value) if quaternion else value))
    rows.sort(key=lambda row: row[0])
    if any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError(f"{label} times must be unique")
    return rows


def sample(keys, time, quaternion=False):
    if time <= keys[0][0]: return keys[0][1][:]
    if time >= keys[-1][0]: return keys[-1][1][:]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t0 <= time <= t1:
            u = (time - t0) / (t1 - t0)
            if quaternion: return slerp(v0, v1, u)
            return [a + (b - a) * u for a, b in zip(v0, v1)]
    return keys[-1][1][:]


def bake(spec):
    fps = finite(spec.get("fps"), "fps")
    start_frame = integer(spec.get("start_frame"), "start_frame")
    end_frame = integer(spec.get("end_frame"), "end_frame")
    if fps <= 0 or end_frame < start_frame:
        raise ValueError("fps/frame range invalid")
    objects = spec.get("objects")
    if not isinstance(objects, dict) or not objects:
        raise ValueError("objects must be a non-empty object")
    parsed = {}
    for object_id, tracks in objects.items():
        if not isinstance(tracks, dict): raise ValueError(f"{object_id} tracks must be an object")
        parsed[object_id] = {
            "translation": parse_keys(tracks.get("translation", [{"time": 0, "value": [0, 0, 0]}]), 3, f"{object_id}.translation"),
            "rotation_quat": parse_keys(tracks.get("rotation_quat", [{"time": 0, "value": [1, 0, 0, 0]}]), 4, f"{object_id}.rotation_quat", True),
            "scale": parse_keys(tracks.get("scale", [{"time": 0, "value": [1, 1, 1]}]), 3, f"{object_id}.scale"),
        }
    frames = []
    for frame in range(start_frame, end_frame + 1):
        time = frame / fps
        rows = {}
        for object_id, tracks in parsed.items():
            rows[object_id] = {
                "translation": sample(tracks["translation"], time),
                "rotation_quat": sample(tracks["rotation_quat"], time, True),
                "scale": sample(tracks["scale"], time),
            }
        frames.append({"frame": frame, "time": time, "objects": rows})
    return {"fps": fps, "frame_range": [start_frame, end_frame], "frames": frames,
            "interpretation_boundary": "This bakes explicit TRS tracks only. Deformation, constraints, topology-changing caches, materials and DCC-specific semantics need their own export path."}


def self_test():
    result = bake({"fps": 2, "start_frame": 0, "end_frame": 2, "objects": {"cube": {
        "translation": [{"time": 0, "value": [0, 0, 0]}, {"time": 1, "value": [2, 0, 0]}],
        "rotation_quat": [{"time": 0, "value": [1, 0, 0, 0]}, {"time": 1, "value": [0, 0, 0, 1]}],
    }}})
    assert result["frames"][1]["objects"]["cube"]["translation"] == [1.0, 0.0, 0.0]
    q = result["frames"][1]["objects"]["cube"]["rotation_quat"]
    assert abs(math.sqrt(dot(q, q)) - 1) < 1e-12
    return {"status": "PASS", "frames": len(result["frames"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON TRS bake specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else bake(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
