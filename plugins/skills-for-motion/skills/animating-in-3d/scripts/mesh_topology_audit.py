#!/usr/bin/env python3
"""Audit explicit mesh connectivity, winding and vertex neighbourhoods without assuming every open surface is defective."""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


def finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def load(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("root must be an object")
    vertices = data.get("vertices")
    faces = data.get("faces")
    if not isinstance(vertices, list) or not isinstance(faces, list):
        raise ValueError("vertices and faces must be arrays")
    verts = []
    for i, vertex in enumerate(vertices):
        if not isinstance(vertex, list) or len(vertex) != 3:
            raise ValueError(f"vertices[{i}] must be [x,y,z]")
        verts.append([finite(x, f"vertices[{i}]") for x in vertex])
    parsed_faces = []
    for i, face in enumerate(faces):
        if not isinstance(face, list) or len(face) < 3 or any(not isinstance(x, int) or isinstance(x, bool) for x in face):
            raise ValueError(f"faces[{i}] must be an integer index array of length >= 3")
        if any(x < 0 or x >= len(verts) for x in face):
            raise ValueError(f"faces[{i}] has an out-of-range index")
        parsed_faces.append(face[:])
    return verts, parsed_faces, data


def cross(a, b):
    return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def norm(v):
    return math.sqrt(sum(x*x for x in v))


def face_area(vertices, face):
    origin = vertices[face[0]]
    area = 0.0
    for j in range(1, len(face) - 1):
        area += 0.5 * norm(cross(sub(vertices[face[j]], origin), sub(vertices[face[j + 1]], origin)))
    return area


def canonical_cycle(face):
    seq = tuple(face)
    rev = tuple(reversed(face))
    candidates = [seq[i:] + seq[:i] for i in range(len(seq))]
    candidates += [rev[i:] + rev[:i] for i in range(len(rev))]
    return min(candidates)


def vertex_neighbourhood_components(vertex, incident_faces, faces):
    incident = list(incident_faces)
    if len(incident) <= 1:
        return 1 if incident else 0
    graph = {fi: set() for fi in incident}
    edge_to_faces = defaultdict(list)
    for fi in incident:
        face = faces[fi]
        for j, value in enumerate(face):
            if value != vertex:
                continue
            left = face[(j - 1) % len(face)]
            right = face[(j + 1) % len(face)]
            edge_to_faces[tuple(sorted((vertex, left)))].append(fi)
            edge_to_faces[tuple(sorted((vertex, right)))].append(fi)
    for linked in edge_to_faces.values():
        for a in linked:
            graph[a].update(b for b in linked if b != a)
    remaining = set(incident)
    components = 0
    while remaining:
        components += 1
        stack = [remaining.pop()]
        while stack:
            current = stack.pop()
            neighbours = graph[current] & remaining
            remaining -= neighbours
            stack.extend(neighbours)
    return components


def coincident_pairs(vertices, tolerance):
    if tolerance <= 0:
        return []
    pairs = []
    for i, left in enumerate(vertices):
        for j in range(i + 1, len(vertices)):
            if math.dist(left, vertices[j]) <= tolerance:
                pairs.append([i, j])
    return pairs


def audit(vertices, faces, area_epsilon=1e-12, coincident_tolerance=0.0):
    directed_edges = defaultdict(list)
    canonical_faces = Counter()
    degenerate = []
    incident_faces = defaultdict(set)
    for fi, face in enumerate(faces):
        if len(set(face)) < 3 or face_area(vertices, face) <= area_epsilon:
            degenerate.append(fi)
        canonical_faces[canonical_cycle(face)] += 1
        for j, a in enumerate(face):
            b = face[(j + 1) % len(face)]
            directed_edges[tuple(sorted((a, b)))].append((fi, a, b))
            incident_faces[a].add(fi)
    duplicate_faces = [list(face) for face, count in canonical_faces.items() if count > 1]
    boundary = [list(edge) for edge, uses in directed_edges.items() if len(uses) == 1]
    nonmanifold_edges = [list(edge) for edge, uses in directed_edges.items() if len(uses) > 2]
    winding_conflicts = []
    for edge, uses in directed_edges.items():
        if len(uses) == 2 and uses[0][1:] == uses[1][1:]:
            winding_conflicts.append({"edge": list(edge), "faces": [uses[0][0], uses[1][0]]})
    used = {index for face in faces for index in face}
    isolated = sorted(set(range(len(vertices))) - used)
    nonmanifold_vertices = []
    for vertex, incident in incident_faces.items():
        components = vertex_neighbourhood_components(vertex, incident, faces)
        if components > 1:
            nonmanifold_vertices.append({"vertex": vertex, "fan_components": components})
    edge_count = len(directed_edges)
    chi = len(vertices) - edge_count + len(faces)
    coincident = coincident_pairs(vertices, coincident_tolerance)
    closed_candidate = not any([boundary, nonmanifold_edges, nonmanifold_vertices,
                                degenerate, duplicate_faces, winding_conflicts, isolated])
    return {
        "vertices": len(vertices), "faces": len(faces), "unique_edges": edge_count,
        "boundary_edges": boundary, "nonmanifold_edges": nonmanifold_edges,
        "nonmanifold_vertices": nonmanifold_vertices, "winding_conflicts": winding_conflicts,
        "degenerate_faces": sorted(degenerate), "duplicate_faces": duplicate_faces,
        "isolated_vertices": isolated, "coincident_vertex_pairs": coincident,
        "euler_characteristic": chi, "closed_two_manifold_candidate": closed_candidate,
        "interpretation_boundary": "Connectivity and winding diagnostics do not establish shape quality, self-intersection freedom or deformation quality. Coincident vertices are reported only when a deliberate tolerance is supplied."
    }


def self_test():
    vertices = [[0,0,0], [1,0,0], [0,1,0], [0,0,1]]
    faces = [[0,2,1], [0,1,3], [1,2,3], [2,0,3]]
    good = audit(vertices, faces)
    assert good["closed_two_manifold_candidate"] and good["euler_characteristic"] == 2
    duplicate = audit(vertices, faces + [[2,1,0]])
    assert duplicate["duplicate_faces"] and duplicate["nonmanifold_edges"]
    flipped = faces[:]
    flipped[1] = list(reversed(flipped[1]))
    assert audit(vertices, flipped)["winding_conflicts"]
    return {"status": "PASS"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json", nargs="?")
    parser.add_argument("--area-epsilon", type=float, default=1e-12)
    parser.add_argument("--coincident-tolerance", type=float, default=0.0)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        print(json.dumps(self_test(), indent=2))
        return
    if not args.json:
        parser.error("json is required unless --self-test")
    vertices, faces, _ = load(args.json)
    if args.area_epsilon < 0 or args.coincident_tolerance < 0:
        raise ValueError("tolerances must be non-negative")
    print(json.dumps(audit(vertices, faces, args.area_epsilon, args.coincident_tolerance), indent=2))


if __name__ == "__main__":
    main()
