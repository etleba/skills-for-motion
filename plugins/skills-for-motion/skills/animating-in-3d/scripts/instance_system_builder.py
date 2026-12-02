#!/usr/bin/env python3
"""Build deterministic instance transforms and stable IDs for grid, radial or explicit-point layouts."""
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


def whole(value, label, minimum=0):
    number = finite(value, label)
    if not number.is_integer() or number < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return int(number)

def vec3(value, label, default=None):
    if value is None and default is not None:
        return list(default)
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    return [finite(x, label) for x in value]


def translation_matrix(position):
    x, y, z = position
    return [[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]]


def grid_positions(rule):
    counts = rule.get("counts", [1, 1, 1])
    if not isinstance(counts, list) or len(counts) != 3:
        raise ValueError("grid counts must be [x,y,z]")
    counts = [whole(x, f"counts[{i}]", 1) for i, x in enumerate(counts)]
    spacing = vec3(rule.get("spacing"), "spacing", [1, 1, 1])
    origin = vec3(rule.get("origin"), "origin", [0, 0, 0])
    positions = []
    for z in range(counts[2]):
        for y in range(counts[1]):
            for x in range(counts[0]):
                positions.append([origin[0] + x * spacing[0],
                                  origin[1] + y * spacing[1],
                                  origin[2] + z * spacing[2]])
    return positions


def radial_positions(rule):
    count = whole(rule.get("count", 0), "count", 1)
    radius = finite(rule.get("radius", 0), "radius")
    if radius < 0:
        raise ValueError("radial radius must be non-negative")
    center = vec3(rule.get("center"), "center", [0, 0, 0])
    phase = math.radians(finite(rule.get("phase_deg", 0), "phase_deg"))
    return [[center[0] + radius * math.cos(phase + 2 * math.pi * i / count),
             center[1] + radius * math.sin(phase + 2 * math.pi * i / count), center[2]]
            for i in range(count)]


def positions(rule):
    mode = str(rule.get("mode", "grid"))
    if mode == "grid":
        return grid_positions(rule)
    if mode == "radial":
        return radial_positions(rule)
    if mode == "points":
        raw = rule.get("points")
        if not isinstance(raw, list) or not raw:
            raise ValueError("points mode needs a non-empty points array")
        return [vec3(point, f"points[{i}]") for i, point in enumerate(raw)]
    raise ValueError("placement mode must be grid, radial or points")


def build(spec):
    require_valid(spec, "instance-system-record.schema.json")
    prototype = str(spec.get("prototype", "")).strip()
    if not prototype:
        raise ValueError("prototype is required")
    rule = spec.get("placement")
    if not isinstance(rule, dict):
        raise ValueError("placement must be an object")
    points = positions(rule)
    supplied_ids = spec.get("ids")
    if supplied_ids is not None:
        if not isinstance(supplied_ids, list) or len(supplied_ids) != len(points):
            raise ValueError("ids must match the instance count")
        ids = [str(x) for x in supplied_ids]
        if any(not x for x in ids) or len(ids) != len(set(ids)):
            raise ValueError("instance ids must be unique non-empty strings")
    else:
        prefix = str(spec.get("id_prefix", prototype)).strip()
        if not prefix:
            raise ValueError("id_prefix must be non-empty when IDs are generated")
        ids = [f"{prefix}:{i:04d}" for i in range(len(points))]
    attributes = spec.get("attributes", {})
    if not isinstance(attributes, dict):
        raise ValueError("attributes must be an object")
    for name, values in attributes.items():
        if not isinstance(values, list) or len(values) != len(points):
            raise ValueError(f"attribute {name} must contain one value per instance")
    rows = []
    for i, (ident, point) in enumerate(zip(ids, points)):
        rows.append({"id": ident, "prototype": prototype, "position": point,
                     "transform": translation_matrix(point),
                     "attributes": {name: values[i] for name, values in attributes.items()}})
    return {
        "prototype": prototype,
        "count": len(rows),
        "instances": rows,
        "generated_ids": supplied_ids is None,
        "identity_note": "Generated ordinal IDs are deterministic only while placement order is stable. Supply explicit ids when identity must survive insertion, deletion or reordered generation.",
    }


def self_test():
    result = build({"prototype": "cube", "placement": {"mode": "grid", "counts": [2, 2, 1],
                     "spacing": [2, 3, 1]}, "ids": ["a", "b", "c", "d"],
                    "attributes": {"phase": [0, 0.25, 0.5, 0.75]}})
    assert result["count"] == 4
    assert result["instances"][3]["position"] == [2.0, 3.0, 0.0]
    assert result["instances"][2]["attributes"]["phase"] == 0.5
    return {"status": "PASS", "count": result["count"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON instance specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else build(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
