#!/usr/bin/env python3
"""Build a convex-hull collision proxy from an OBJ mesh and compare hull, box and sphere proxies.

Reads vertices/faces from a Wavefront OBJ, computes the 3D convex hull with quickhull, optionally
writes the hull as an OBJ (refusing to replace an existing file unless --force) and reports how much
volume each candidate proxy adds over a closed source mesh. Large added volume means the proxy
bridges concavities the contact will notice; the numbers inform, they do not choose the proxy.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
import time
from pathlib import Path

from _safe_output import emit_json_text


def sub(a, b): return [a[0]-b[0], a[1]-b[1], a[2]-b[2]]
def dot(a, b): return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]
def cross(a, b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def norm(a): return math.sqrt(dot(a, a))


def read_obj(path):
    vertices, faces = [], []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "v":
            if len(parts) < 4:
                raise ValueError(f"line {number}: vertex needs x y z")
            coords = [float(x) for x in parts[1:4]]
            if not all(math.isfinite(x) for x in coords):
                raise ValueError(f"line {number}: non-finite vertex")
            vertices.append(coords)
        elif parts[0] == "f":
            ids = []
            for token in parts[1:]:
                raw = int(token.split("/")[0])
                index = raw - 1 if raw > 0 else len(vertices) + raw
                if not 0 <= index < len(vertices):
                    raise ValueError(f"line {number}: face index {raw} out of range")
                ids.append(index)
            if len(ids) >= 3:
                for k in range(1, len(ids) - 1):
                    faces.append((ids[0], ids[k], ids[k + 1]))
    if len(vertices) < 4:
        raise ValueError("mesh needs at least four vertices")
    return vertices, faces


def mesh_volume(vertices, faces):
    """Signed volume of a closed, consistently wound mesh; None when the surface is open."""
    if not faces:
        return None, "no faces"
    edges = {}
    for a, b, c in faces:
        for u, v in ((a, b), (b, c), (c, a)):
            edges[(u, v)] = edges.get((u, v), 0) + 1
    closed = all(count == 1 and edges.get((v, u)) == 1 for (u, v), count in edges.items())
    if not closed:
        return None, "open, non-manifold or inconsistently wound surface"
    volume = sum(dot(vertices[a], cross(vertices[b], vertices[c])) for a, b, c in faces) / 6.0
    return volume, "closed"


def quickhull(points):
    n = len(points)
    lo = [min(p[k] for p in points) for k in range(3)]
    hi = [max(p[k] for p in points) for k in range(3)]
    scale = max(hi[k] - lo[k] for k in range(3))
    if scale <= 0:
        raise ValueError("all points coincide")
    eps = 1e-10 * scale
    axis = max(range(3), key=lambda k: hi[k] - lo[k])
    i0 = min(range(n), key=lambda i: points[i][axis])
    i1 = max(range(n), key=lambda i: points[i][axis])
    line = sub(points[i1], points[i0])
    i2 = max(range(n), key=lambda i: norm(cross(line, sub(points[i], points[i0]))))
    if norm(cross(line, sub(points[i2], points[i0]))) <= eps * scale:
        raise ValueError("points are colinear; a volumetric hull is undefined")
    normal = cross(line, sub(points[i2], points[i0]))
    i3 = max(range(n), key=lambda i: abs(dot(normal, sub(points[i], points[i0]))))
    if abs(dot(normal, sub(points[i3], points[i0]))) <= eps * norm(normal):
        raise ValueError("points are coplanar; a volumetric hull is undefined")
    simplex = [i0, i1, i2, i3]
    centre = [sum(points[i][k] for i in simplex) / 4.0 for k in range(3)]
    faces, edges, outside = {}, {}, {}
    counter = [0]

    def plane(face):
        a, b, c = (points[i] for i in face)
        nrm = cross(sub(b, a), sub(c, a))
        return nrm, dot(nrm, a)

    def add_face(a, b, c):
        nrm = cross(sub(points[b], points[a]), sub(points[c], points[a]))
        if dot(nrm, sub(centre, points[a])) > 0:
            a, b = b, a
        fid = counter[0]
        counter[0] += 1
        faces[fid] = (a, b, c)
        for u, v in ((a, b), (b, c), (c, a)):
            edges[(u, v)] = fid
        outside[fid] = []
        return fid

    def height(fid, index):
        nrm, offset = plane(faces[fid])
        length = norm(nrm)
        return (dot(nrm, points[index]) - offset) / length if length > 0 else -math.inf

    for a, b, c in ((i0, i1, i2), (i0, i1, i3), (i0, i2, i3), (i1, i2, i3)):
        add_face(a, b, c)
    for index in range(n):
        if index in simplex:
            continue
        for fid in faces:
            if height(fid, index) > eps:
                outside[fid].append(index)
                break
    stack = [fid for fid in faces if outside[fid]]
    while stack:
        fid = stack.pop()
        if fid not in faces or not outside[fid]:
            continue
        eye = max(outside[fid], key=lambda i: height(fid, i))
        visible, frontier = {fid}, [fid]
        while frontier:
            current = frontier.pop()
            a, b, c = faces[current]
            for u, v in ((a, b), (b, c), (c, a)):
                neighbour = edges.get((v, u))
                if neighbour is not None and neighbour not in visible and height(neighbour, eye) > eps:
                    visible.add(neighbour)
                    frontier.append(neighbour)
        horizon = []
        for current in visible:
            a, b, c = faces[current]
            for u, v in ((a, b), (b, c), (c, a)):
                if edges.get((v, u)) not in visible:
                    horizon.append((u, v))
        orphans = []
        for current in visible:
            orphans.extend(i for i in outside[current] if i != eye)
            a, b, c = faces.pop(current)
            for u, v in ((a, b), (b, c), (c, a)):
                if edges.get((u, v)) == current:
                    del edges[(u, v)]
            del outside[current]
        created = []
        for u, v in horizon:
            new = counter[0]
            counter[0] += 1
            faces[new] = (u, v, eye)
            for x, y in ((u, v), (v, eye), (eye, u)):
                edges[(x, y)] = new
            outside[new] = []
            created.append(new)
        for index in orphans:
            for new in created:
                if height(new, index) > eps:
                    outside[new].append(index)
                    break
        stack.extend(new for new in created if outside[new])
    return [faces[fid] for fid in sorted(faces)]


def hull_measure(points, faces):
    volume = sum(dot(points[a], cross(points[b], points[c])) for a, b, c in faces) / 6.0
    area = sum(norm(cross(sub(points[b], points[a]), sub(points[c], points[a]))) for a, b, c in faces) / 2.0
    return volume, area


def bounding_sphere(points):
    """Ritter's approximate bounding sphere: a fast, slightly conservative enclosing sphere."""
    p = points[0]
    q = max(points, key=lambda x: norm(sub(x, p)))
    r = max(points, key=lambda x: norm(sub(x, q)))
    centre = [(q[k] + r[k]) / 2 for k in range(3)]
    radius = norm(sub(r, q)) / 2
    for point in points:
        distance = norm(sub(point, centre))
        if distance > radius:
            grow = (distance - radius) / 2
            radius += grow
            centre = [centre[k] + (point[k] - centre[k]) * grow / distance for k in range(3)]
    return centre, radius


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


def write_obj(path, points, faces, force):
    target = Path(path).expanduser().resolve()
    if target.exists() and not force:
        raise FileExistsError(f"output mesh exists: {target}; pass --force to replace it")
    used = sorted({i for face in faces for i in face})
    remap = {old: new + 1 for new, old in enumerate(used)}
    lines = ["# convex hull collision proxy"] + [f"v {points[i][0]:.9g} {points[i][1]:.9g} {points[i][2]:.9g}" for i in used]
    lines += [f"f {remap[a]} {remap[b]} {remap[c]}" for a, b, c in faces]
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write("\n".join(lines) + "\n")
        _replace(temp, target)
    except Exception:
        Path(temp).unlink(missing_ok=True)
        raise
    return str(target), len(used)


def build(mesh_path, hull_path=None, force=False, concavity_ratio=0.25):
    vertices, faces = read_obj(mesh_path)
    unique, seen = [], {}
    for v in vertices:
        key = tuple(round(x, 12) for x in v)
        if key not in seen:
            seen[key] = len(unique)
            unique.append(v)
    hull_faces = quickhull(unique)
    hull_volume, hull_area = hull_measure(unique, hull_faces)
    lo = [min(v[k] for v in unique) for k in range(3)]
    hi = [max(v[k] for v in unique) for k in range(3)]
    box_volume = (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2])
    centre, radius = bounding_sphere(unique)
    sphere_volume = 4.0 / 3.0 * math.pi * radius ** 3
    source_volume, surface = mesh_volume(vertices, faces)
    warnings = []
    if source_volume is not None and source_volume < 0:
        warnings.append({"code": "inverted-winding", "message": "source faces wind inward; volume sign was flipped"})
        source_volume = -source_volume
    if source_volume is None:
        warnings.append({"code": "source-volume-unknown", "message": f"source surface is {surface}; added-volume ratios not computed"})
    def excess(volume):
        return None if not source_volume else (volume - source_volume) / source_volume
    result = {
        "source": {"vertices": len(vertices), "unique_vertices": len(unique), "triangles": len(faces),
                   "surface": surface, "volume": source_volume},
        "hull": {"faces": len(hull_faces), "volume": hull_volume, "area": hull_area, "added_volume_ratio": excess(hull_volume)},
        "aabb": {"min": lo, "max": hi, "volume": box_volume, "added_volume_ratio": excess(box_volume)},
        "sphere": {"centre": centre, "radius": radius, "volume": sphere_volume, "added_volume_ratio": excess(sphere_volume)},
        "warnings": warnings,
        "interpretation_boundary": "A convex hull fills every concavity; a box or sphere fills more. Use the ratios to judge whether contacts in concave regions (handles, gaps, cavities) will read wrongly, then choose convex decomposition, a mesh/SDF collider or an authored proxy where they matter. Thin walls also need a collision thickness relative to the solver step.",
    }
    ratio = excess(hull_volume)
    if ratio is not None and ratio > concavity_ratio:
        warnings.append({"code": "concave-source", "added_volume_ratio": ratio,
                         "message": "the hull bridges significant concavities; contacts there will happen early or on empty space"})
    if hull_path:
        written, count = write_obj(hull_path, unique, hull_faces, force)
        result["hull"]["written"] = written
        result["hull"]["vertices"] = count
    result["status"] = "WARN" if warnings else "PASS"
    return result


def self_test():
    folder = tempfile.mkdtemp(prefix="proxy_selftest_")
    try:
        cube = Path(folder) / "cube.obj"
        cube.write_text("\n".join(
            ["v %d %d %d" % (x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)] +
            ["f 1 2 4 3", "f 5 7 8 6", "f 1 5 6 2", "f 3 4 8 7", "f 1 3 7 5", "f 2 6 8 4"]) + "\n", encoding="utf-8")
        box = build(cube, Path(folder) / "cube_hull.obj")
        assert abs(box["hull"]["volume"] - 1) < 1e-9 and abs(box["source"]["volume"] - 1) < 1e-9
        assert box["hull"]["faces"] == 12 and box["hull"]["vertices"] == 8 and box["status"] == "PASS"
        try:
            build(cube, Path(folder) / "cube_hull.obj")
        except FileExistsError:
            pass
        else:
            raise AssertionError("existing hull was replaced without force")
        # An L-shaped prism: three unit cubes; its hull adds a bridging wedge of 0.5.
        shape = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]
        lines = ["v %d %d %d" % (x, y, z) for z in (0, 1) for (x, y) in shape]
        lines += ["f 1 6 5", "f 1 5 4", "f 1 4 2", "f 2 4 3"]                      # bottom (z=0), facing -z
        lines += ["f 7 8 10", "f 8 9 10", "f 7 10 11", "f 7 11 12"]               # top (z=1), facing +z
        for i in range(6):
            a, b = i + 1, (i + 1) % 6 + 1
            lines += [f"f {a} {b} {b + 6}", f"f {a} {b + 6} {a + 6}"]
        ell = Path(folder) / "ell.obj"
        ell.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = build(ell)
        assert abs(result["source"]["volume"] - 3.0) < 1e-9, result["source"]
        assert abs(result["hull"]["volume"] - 3.5) < 1e-9, result["hull"]
        assert result["status"] == "PASS" and abs(result["hull"]["added_volume_ratio"] - 1 / 6) < 1e-9
        loose = build(ell, concavity_ratio=0.1)
        assert any(w["code"] == "concave-source" for w in loose["warnings"])
    finally:
        for item in Path(folder).iterdir():
            item.unlink()
        Path(folder).rmdir()
    return {"status": "PASS", "cube_hull_volume": box["hull"]["volume"], "ell_hull_added_ratio": result["hull"]["added_volume_ratio"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mesh", nargs="?", help="input Wavefront OBJ")
    parser.add_argument("--hull-out", help="write the convex hull as OBJ; refuses to replace an existing file unless --force")
    parser.add_argument("--concavity-ratio", type=float, default=0.25,
                        help="warn when the hull adds more than this fraction of the source volume (default 0.25)")
    parser.add_argument("--output", help="JSON report path; refuses to replace an existing file unless --force")
    parser.add_argument("--force", action="store_true", help="replace existing report or hull files")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    elif args.mesh:
        if args.concavity_ratio <= 0:
            parser.error("--concavity-ratio must be positive")
        result = build(args.mesh, args.hull_out, args.force, args.concavity_ratio)
    else:
        parser.error("mesh required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.mesh, args.force)


if __name__ == "__main__":
    main()
