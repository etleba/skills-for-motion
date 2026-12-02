#!/usr/bin/env python3
"""Apply explicit conservative mesh repairs and report unresolved topology."""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

from _safe_output import emit_json_text


def vec3(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    out = [float(x) for x in value]
    if any(not math.isfinite(x) for x in out):
        raise ValueError(f"{label} must contain finite numbers")
    return out


def triangle_area(a, b, c):
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    cross = [u[1] * v[2] - u[2] * v[1],
             u[2] * v[0] - u[0] * v[2],
             u[0] * v[1] - u[1] * v[0]]
    return 0.5 * math.sqrt(sum(x * x for x in cross))


def face_area(vertices, face):
    return sum(triangle_area(vertices[face[0]], vertices[face[i]], vertices[face[i + 1]])
               for i in range(1, len(face) - 1))


def canonical_cycle(face):
    seq = tuple(face)
    rev = tuple(reversed(face))
    variants = []
    for base in (seq, rev):
        variants.extend(base[i:] + base[:i] for i in range(len(base)))
    return min(variants)


def parse(spec):
    raw_vertices = spec.get("vertices")
    raw_faces = spec.get("faces")
    if not isinstance(raw_vertices, list) or not isinstance(raw_faces, list):
        raise ValueError("vertices and faces must be arrays")
    vertices = [vec3(v, f"vertices[{i}]") for i, v in enumerate(raw_vertices)]
    faces = []
    for i, face in enumerate(raw_faces):
        if not isinstance(face, list) or len(face) < 3:
            raise ValueError(f"faces[{i}] must contain at least three indices")
        if any(not isinstance(x, int) or isinstance(x, bool) or x < 0 or x >= len(vertices) for x in face):
            raise ValueError(f"faces[{i}] contains invalid indices")
        faces.append(list(face))
    return vertices, faces


def weld_vertices(vertices, faces, tolerance):
    if tolerance <= 0:
        return vertices, faces, [], list(range(len(vertices)))
    representatives = []
    remap = []
    welded = []
    for old_index, point in enumerate(vertices):
        match = None
        for new_index, existing in enumerate(representatives):
            if math.dist(point, existing) <= tolerance:
                match = new_index
                break
        if match is None:
            match = len(representatives)
            representatives.append(point)
        else:
            welded.append({"vertex": old_index, "into": match})
        remap.append(match)
    mapped_faces = [[remap[index] for index in face] for face in faces]
    return representatives, mapped_faces, welded, remap


def remove_bad_faces(vertices, faces, epsilon):
    kept = []
    removed = []
    seen = {}
    for index, face in enumerate(faces):
        reason = None
        if len(set(face)) < 3 or face_area(vertices, face) <= epsilon:
            reason = "degenerate"
        else:
            key = canonical_cycle(face)
            if key in seen:
                reason = f"duplicate-of-{seen[key]}"
            else:
                seen[key] = index
        if reason: removed.append({"face": index, "reason": reason})
        else: kept.append(face)
    return kept, removed


def orient_manifold_faces(faces):
    edge_uses = defaultdict(list)
    for fi, face in enumerate(faces):
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            edge_uses[tuple(sorted((a, b)))].append((fi, a, b))
    adjacency = defaultdict(list)
    nonmanifold = []
    for edge, uses in edge_uses.items():
        if len(uses) > 2:
            nonmanifold.append(list(edge))
        if len(uses) == 2:
            (fa, a0, b0), (fb, a1, b1) = uses
            parity = 1 if (a0, b0) == (a1, b1) else 0
            adjacency[fa].append((fb, parity))
            adjacency[fb].append((fa, parity))
    flips = {}
    conflicts = []
    for start in range(len(faces)):
        if start in flips:
            continue
        flips[start] = 0
        stack = [start]
        while stack:
            current = stack.pop()
            for other, parity in adjacency[current]:
                wanted = flips[current] ^ parity
                if other in flips and flips[other] != wanted:
                    conflicts.append([current, other])
                elif other not in flips:
                    flips[other] = wanted
                    stack.append(other)
    oriented = [list(reversed(face)) if flips.get(i, 0) else face[:] for i, face in enumerate(faces)]
    return oriented, sorted(i for i, value in flips.items() if value), nonmanifold, conflicts


def compact_vertices(vertices, faces):
    used = sorted({index for face in faces for index in face})
    mapping = {old: new for new, old in enumerate(used)}
    compacted = [vertices[old] for old in used]
    mapped_faces = [[mapping[index] for index in face] for face in faces]
    removed = sorted(set(range(len(vertices))) - set(used))
    return compacted, mapped_faces, removed, mapping


def topology_summary(vertices, faces):
    edge_count = defaultdict(int)
    for face in faces:
        for i, a in enumerate(face):
            b = face[(i + 1) % len(face)]
            edge_count[tuple(sorted((a, b)))] += 1
    return {
        "vertices": len(vertices),
        "faces": len(faces),
        "boundary_edges": [list(e) for e, count in edge_count.items() if count == 1],
        "nonmanifold_edges": [list(e) for e, count in edge_count.items() if count > 2],
        "euler_characteristic": len(vertices) - len(edge_count) + len(faces),
    }


def repair(spec):
    vertices, faces = parse(spec)
    epsilon = float(spec.get("area_epsilon", 1e-12))
    weld_tolerance = float(spec.get("weld_tolerance", 0.0))
    if not math.isfinite(epsilon) or epsilon < 0 or not math.isfinite(weld_tolerance) or weld_tolerance < 0:
        raise ValueError("area_epsilon and weld_tolerance must be finite and non-negative")
    vertices, faces, welded, weld_map = weld_vertices(vertices, faces, weld_tolerance)
    faces, removed_faces = remove_bad_faces(vertices, faces, epsilon)
    flipped_faces = []
    orientation_conflicts = []
    nonmanifold_before = []
    if bool(spec.get("orient_manifold_faces", True)):
        faces, flipped_faces, nonmanifold_before, orientation_conflicts = orient_manifold_faces(faces)
    removed_vertices = []
    compact_map = {}
    if bool(spec.get("compact_vertices", True)):
        vertices, faces, removed_vertices, compact_map = compact_vertices(vertices, faces)
    summary = topology_summary(vertices, faces)
    return {
        "vertices": vertices,
        "faces": faces,
        "repairs": {
            "welded_vertices": welded,
            "removed_faces": removed_faces,
            "flipped_faces": flipped_faces,
            "removed_unused_vertices": removed_vertices,
        },
        "unresolved": {
            "nonmanifold_edges_before_compaction": nonmanifold_before,
            "orientation_conflicts": orientation_conflicts,
            "nonmanifold_edges": summary["nonmanifold_edges"],
            "boundary_edges": summary["boundary_edges"],
        },
        "summary": summary,
        "index_maps": {"weld": weld_map, "compact": compact_map},
        "interpretation_boundary": "Automatic repair is intentionally conservative. Boundaries and non-manifold structure may be deliberate and require an authored topology decision."
    }


def self_test():
    spec = {
        "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [9, 9, 9]],
        "faces": [[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3], [1, 2, 3], [0, 0, 1]],
    }
    result = repair(spec)
    assert len(result["faces"]) == 4
    assert len(result["vertices"]) == 4
    assert len(result["repairs"]["removed_faces"]) == 2
    assert result["summary"]["nonmanifold_edges"] == []
    return {"status": "PASS", "repairs": result["repairs"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON mesh specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else repair(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()
