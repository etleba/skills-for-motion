#!/usr/bin/env python3
"""Resolve layered scene-property opinions and time mappings in a renderer-agnostic composition contract."""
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


def lerp(a, b, t):
    if isinstance(a, (int, float)) and not isinstance(a, bool) and isinstance(b, (int, float)) and not isinstance(b, bool):
        return float(a) + (float(b) - float(a)) * t
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in a + b):
            return [float(x) + (float(y) - float(x)) * t for x, y in zip(a, b)]
    return a if t < 1.0 else b


def evaluate_opinion(opinion, source_time):
    if not isinstance(opinion, dict) or "samples" not in opinion:
        return opinion
    samples = opinion.get("samples")
    if not isinstance(samples, list) or not samples:
        return opinion.get("default")
    rows = sorted((finite(row["time"], "sample.time"), row["value"]) for row in samples)
    if any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        raise ValueError("sample times must be unique")
    if source_time <= rows[0][0]:
        return rows[0][1]
    if source_time >= rows[-1][0]:
        return rows[-1][1]
    interpolation = str(opinion.get("interpolation", "linear"))
    for (t0, v0), (t1, v1) in zip(rows, rows[1:]):
        if t0 <= source_time <= t1:
            if interpolation == "step":
                return v0
            if interpolation != "linear":
                raise ValueError("interpolation must be linear or step")
            return lerp(v0, v1, (source_time - t0) / (t1 - t0))
    return opinion.get("default")


def parse_layers(spec):
    layers = spec.get("layers")
    if not isinstance(layers, list) or not layers:
        raise ValueError("layers must be a non-empty array")
    ids = [str(layer.get("id", "")) for layer in layers]
    if any(not ident for ident in ids) or len(ids) != len(set(ids)):
        raise ValueError("layer ids must be unique non-empty strings")
    known = set(ids)
    graph = {ident: [] for ident in ids}
    for layer, ident in zip(layers, ids):
        dependencies = layer.get("depends_on", [])
        if not isinstance(dependencies, list):
            raise ValueError(f"{ident}.depends_on must be an array")
        for dependency in dependencies:
            dependency = str(dependency)
            if dependency not in known:
                raise ValueError(f"{ident}: unresolved dependency {dependency}")
            graph[ident].append(dependency)
    visiting = set()
    done = set()
    def visit(node):
        if node in visiting:
            raise ValueError(f"dependency cycle reaches {node}")
        if node in done:
            return
        visiting.add(node)
        for dependency in graph[node]:
            visit(dependency)
        visiting.remove(node)
        done.add(node)
    for ident in ids:
        visit(ident)
    return layers


def active_layer(layer, selections):
    if layer.get("enabled", True) is False:
        return False
    if layer.get("kind") == "payload" and layer.get("loaded", layer.get("loaded_by_default", False)) is False:
        return False
    variant_set = layer.get("variant_set")
    if variant_set is not None:
        return selections.get(str(variant_set)) == layer.get("variant")
    return True


def resolve(spec):
    layers = parse_layers(spec)
    selections = spec.get("variants", {})
    if not isinstance(selections, dict):
        raise ValueError("variants must be an object")
    times = spec.get("times", [0])
    if not isinstance(times, list) or not times:
        raise ValueError("times must be a non-empty array")
    scene_times = [finite(value, "times") for value in times]
    active = []
    for order, layer in enumerate(layers):
        if not active_layer(layer, selections):
            continue
        strength = finite(layer.get("strength", order), f"{layer.get('id')}.strength")
        scale = finite(layer.get("time_scale", 1), f"{layer.get('id')}.time_scale")
        offset = finite(layer.get("time_offset", 0), f"{layer.get('id')}.time_offset")
        if scale == 0:
            raise ValueError("time_scale cannot be zero")
        opinions = layer.get("opinions", {})
        if not isinstance(opinions, dict):
            raise ValueError(f"{layer.get('id')}.opinions must be an object")
        active.append((strength, order, layer, scale, offset, opinions))

    properties = sorted({name for *_, opinions in active for name in opinions})
    composed = []
    for scene_time in scene_times:
        values = {}
        provenance = {}
        for name in properties:
            candidates = []
            for strength, order, layer, scale, offset, opinions in active:
                if name not in opinions:
                    continue
                source_time = scene_time * scale + offset
                value = evaluate_opinion(opinions[name], source_time)
                if value is not None:
                    candidates.append((strength, order, layer, source_time, value))
            if candidates:
                strength, order, layer, source_time, value = max(candidates, key=lambda item: (item[0], item[1]))
                values[name] = value
                provenance[name] = {"layer": layer["id"], "strength": strength,
                                    "source_time": source_time}
        composed.append({"time": scene_time, "values": values, "provenance": provenance})
    return {
        "active_layers": [item[2]["id"] for item in active],
        "variants": selections,
        "samples": composed,
        "interpretation_boundary": "This resolves the supplied renderer-agnostic opinion model. USD and DCC composition semantics remain authoritative for their native scene formats."
    }


def self_test():
    result = resolve({"times": [0, 1], "variants": {"look": "red"}, "layers": [
        {"id": "asset", "strength": 0, "opinions": {"x": {"samples": [{"time": 0, "value": 0}, {"time": 2, "value": 2}]}}},
        {"id": "shot", "strength": 10, "depends_on": ["asset"], "opinions": {"y": 5}},
        {"id": "red", "kind": "variant", "variant_set": "look", "variant": "red", "strength": 20, "opinions": {"x": 9}},
    ]})
    assert result["samples"][1]["values"]["x"] == 9
    assert result["samples"][1]["values"]["y"] == 5
    return {"status": "PASS", "active_layers": result["active_layers"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON composition specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else resolve(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
