#!/usr/bin/env python3
"""Clean sampled performance-capture channels while protecting authored events and channel authority."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _schema_check import require_valid


def vector(value, label):
    if isinstance(value, bool):
        raise ValueError(f"{label} must be numeric or a numeric vector")
    raw = value if isinstance(value, list) else [value]
    out = []
    for i, item in enumerate(raw):
        try:
            number = float(item)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label}[{i}] must be numeric") from exc
        if not math.isfinite(number):
            raise ValueError(f"{label}[{i}] must be finite")
        out.append(number)
    return out, isinstance(value, list)


def restore_shape(values, as_vector):
    return values if as_vector else values[0]


def blend(a, b, amount):
    return [x + (y - x) * amount for x, y in zip(a, b)]


def distance(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def protected(frame: int, windows: list, fps: float) -> bool:
    t = frame / fps
    return any(float(w[0]) <= t <= float(w[1]) for w in windows)

def smooth_series(values: list[list[float]], radius: int) -> list[list[float]]:
    out = []
    for i in range(len(values)):
        lo = max(0, i - radius)
        hi = min(len(values), i + radius + 1)
        weighted = []
        weights = []
        for j in range(lo, hi):
            weight = radius + 1 - abs(j - i)
            weighted.append(values[j])
            weights.append(weight)
        total = sum(weights)
        dims = len(values[i])
        out.append([sum(row[d] * w for row, w in zip(weighted, weights)) / total for d in range(dims)])
    return out


def clean_channel(name: str, spec: dict, fps: float) -> tuple[dict, dict]:
    raw = spec.get("samples")
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"channel {name} needs samples")
    values = []
    shape = None
    dims = None
    for i, item in enumerate(raw):
        vec, as_vector = vector(item, f"{name}.samples[{i}]")
        if dims is None:
            dims, shape = len(vec), as_vector
        if len(vec) != dims or as_vector != shape:
            raise ValueError(f"channel {name} sample shape changes")
        values.append(vec)

    authority = str(spec.get("authority", "smooth"))
    if authority not in {"capture", "smooth"}:
        raise ValueError(f"channel {name} authority must be capture or smooth")
    radius = int(spec.get("radius", 2))
    strength = float(spec.get("strength", 0.5))
    if radius < 0 or not 0 <= strength <= 1:
        raise ValueError(f"channel {name} radius/strength out of range")
    windows = spec.get("protected_windows", [])
    for i, item in enumerate(windows):
        if not isinstance(item, list) or len(item) != 2 or float(item[1]) < float(item[0]):
            raise ValueError(f"channel {name} protected_windows[{i}] must be [start,end]")
    protected_frames = {i for i in range(len(values)) if protected(i, windows, fps)}
    smoothed = smooth_series(values, radius) if radius else [v[:] for v in values]
    blend_frames = max(0, int(spec.get("boundary_blend_frames", max(1, radius))))
    cleaned = []
    for i, original in enumerate(values):
        amount = 0.0 if authority == "capture" or i in protected_frames else strength
        if amount and protected_frames and blend_frames:
            nearest = min(abs(i - j) for j in protected_frames)
            amount *= min(1.0, nearest / blend_frames)
        cleaned.append(blend(original, smoothed[i], amount))

    overrides = spec.get("overrides", [])
    for item in overrides:
        frame = int(item["frame"])
        if not 0 <= frame < len(cleaned):
            raise ValueError(f"channel {name} override frame out of range: {frame}")
        value, override_shape = vector(item["value"], f"{name}.override")
        if len(value) != dims or override_shape != shape:
            raise ValueError(f"channel {name} override shape mismatch")
        cleaned[frame] = value

    deltas = [distance(a, b) for a, b in zip(values, cleaned)]
    report = {"authority": authority, "radius": radius, "strength": strength,
              "protected_frame_count": len(protected_frames), "override_count": len(overrides),
              "changed_frame_count": sum(d > 1e-12 for d in deltas),
              "max_change": max(deltas, default=0.0)}
    payload = {"samples": [restore_shape(v, shape) for v in cleaned], "report": report}
    return payload, report

def run(spec: dict) -> dict:
    fps = float(spec.get("fps", 60))
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("fps must be positive")
    channels = spec.get("channels")
    if not isinstance(channels, dict) or not channels:
        raise ValueError("channels must be a non-empty object")
    cleaned = {}
    reports = {}
    lengths = set()
    for name, channel in channels.items():
        result, report = clean_channel(str(name), channel, fps)
        cleaned[str(name)] = result["samples"]
        reports[str(name)] = report
        lengths.add(len(result["samples"]))
    if len(lengths) != 1:
        raise ValueError("all channels must contain the same number of samples")
    return {"tool": "capture_cleanup", "fps": fps, "channels": cleaned,
            "reports": reports,
            "note": "Protected windows preserve authored events; compare the cleaned performance with source playback."}


def self_test() -> dict:
    spec = {"fps": 10, "channels": {"head": {"samples": [0, 0.1, 4, 0.2, 0],
            "radius": 1, "strength": 1, "protected_windows": [[0.2, 0.2]]}}}
    out = run(spec)
    assert out["channels"]["head"][2] == 4
    assert out["reports"]["head"]["changed_frame_count"] > 0
    return {"status": "PASS"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?"); ap.add_argument("--output"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        obj = self_test()
    elif a.input:
        spec = json.loads(Path(a.input).read_text(encoding="utf-8"))
        require_valid(spec, "capture-cleanup.schema.json")
        obj = run(spec)
    else:
        ap.error("input required")
    text = json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    if a.output:
        target = Path(a.output); target.parent.mkdir(parents=True, exist_ok=True); target.write_text(text, encoding="utf-8")
    else: print(text, end="")
    return 0

if __name__ == "__main__": raise SystemExit(main())