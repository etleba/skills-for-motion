#!/usr/bin/env python3
"""Transfer explicit mesh attributes between point, face and corner domains using a declared semantic policy."""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from _safe_output import emit_json_text

DOMAINS = {"point", "face", "corner"}


def mesh(spec):
    count = int(spec.get("point_count", -1))
    faces = spec.get("faces")
    if count < 0 or not isinstance(faces, list):
        raise ValueError("point_count and faces are required")
    for i, face in enumerate(faces):
        if not isinstance(face, list) or len(face) < 3 or any(not isinstance(v, int) or v < 0 or v >= count for v in face):
            raise ValueError(f"faces[{i}] contains invalid point indices")
    return count, faces


def numeric(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    return isinstance(value, list) and value and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x)) for x in value)


def mean(values):
    if not values:
        raise ValueError("cannot aggregate empty values")
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
        return sum(float(v) for v in values) / len(values)
    if all(isinstance(v, list) for v in values):
        n = len(values[0])
        if n == 0 or any(len(v) != n or not numeric(v) for v in values):
            raise ValueError("continuous vector values must have equal finite dimensions")
        return [sum(float(v[i]) for v in values) / len(values) for i in range(n)]
    raise ValueError("mean policy requires numeric scalar or vector values")


def aggregate(values, policy):
    if policy == "mean":
        return mean(values)
    if policy == "first":
        return values[0]
    if policy == "majority":
        encoded = [json.dumps(v, sort_keys=True, ensure_ascii=False) for v in values]
        counts = Counter(encoded)
        best = min(counts, key=lambda x: (-counts[x], x))
        return json.loads(best)
    raise ValueError("policy must be mean, first or majority")


def domain_size(domain, point_count, faces):
    if domain == "point": return point_count
    if domain == "face": return len(faces)
    if domain == "corner": return sum(len(face) for face in faces)
    raise ValueError(f"unsupported domain {domain}")


def corner_records(faces):
    rows = []
    for fi, face in enumerate(faces):
        for ci, point in enumerate(face):
            rows.append((fi, ci, point))
    return rows


def sources_for_target(source, target, target_index, point_count, faces, corners):
    if source == target:
        return [target_index]
    if target == "face":
        face = faces[target_index]
        if source == "point": return list(face)
        if source == "corner":
            return [i for i, row in enumerate(corners) if row[0] == target_index]
    if target == "corner":
        fi, _, point = corners[target_index]
        if source == "point": return [point]
        if source == "face": return [fi]
    if target == "point":
        point = target_index
        if source == "face": return [fi for fi, face in enumerate(faces) if point in face]
        if source == "corner": return [i for i, row in enumerate(corners) if row[2] == point]
    raise ValueError(f"unsupported transfer {source} -> {target}")


def transfer(spec):
    point_count, faces = mesh(spec)
    source = str(spec.get("source_domain", ""))
    target = str(spec.get("target_domain", ""))
    if source not in DOMAINS or target not in DOMAINS:
        raise ValueError("source_domain and target_domain must be point, face or corner")
    values = spec.get("values")
    if not isinstance(values, list):
        raise ValueError("values must be an array")
    expected = domain_size(source, point_count, faces)
    if len(values) != expected:
        raise ValueError(f"source values length {len(values)} does not match {source} domain size {expected}")
    kind = str(spec.get("kind", "continuous"))
    if kind not in {"continuous", "categorical"}:
        raise ValueError("kind must be continuous or categorical")
    policy = str(spec.get("policy", "mean" if kind == "continuous" else "majority"))
    if kind == "categorical" and policy == "mean":
        raise ValueError("categorical attributes cannot use mean policy")
    corners = corner_records(faces)
    target_count = domain_size(target, point_count, faces)
    result = []
    missing = []
    for index in range(target_count):
        source_indices = sources_for_target(source, target, index, point_count, faces, corners)
        if not source_indices:
            if "default" not in spec:
                missing.append(index)
                result.append(None)
                continue
            result.append(spec["default"])
        else:
            result.append(aggregate([values[i] for i in source_indices], policy))
    return {"source_domain": source, "target_domain": target, "kind": kind, "policy": policy,
            "values": result, "unreferenced_targets": missing,
            "interpretation_boundary": "The transfer applies the declared topology and aggregation policy. Whether interpolation preserves the attribute's meaning remains a domain decision."}


def self_test():
    spec = {
        "point_count": 4,
        "faces": [[0, 1, 2], [0, 2, 3]],
        "source_domain": "point",
        "target_domain": "face",
        "kind": "continuous",
        "policy": "mean",
        "values": [0.0, 3.0, 6.0, 9.0],
    }
    result = transfer(spec)
    assert result["values"] == [3.0, 5.0]
    categorical = dict(spec)
    categorical.update({"target_domain": "corner", "kind": "categorical",
                        "policy": "first", "values": ["a", "b", "c", "d"]})
    second = transfer(categorical)
    assert second["values"] == ["a", "b", "c", "a", "c", "d"]
    return {"status": "PASS", "continuous": result["values"],
            "categorical_count": len(second["values"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON transfer specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else transfer(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
