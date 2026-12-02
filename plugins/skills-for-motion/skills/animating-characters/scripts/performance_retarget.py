#!/usr/bin/env python3
"""Retarget declared kinematic chains to target proportions while preserving marked contacts."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _schema_check import require_valid


def vec(v, label):
    if not isinstance(v, list) or len(v) not in (2, 3):
        raise ValueError(f"{label} must be a 2D or 3D vector")
    out = [float(x) for x in v]
    if any(not math.isfinite(x) for x in out):
        raise ValueError(f"{label} must be finite")
    return out


def add(a, b): return [x + y for x, y in zip(a, b)]
def sub(a, b): return [x - y for x, y in zip(a, b)]
def mul(a, s): return [x * s for x in a]
def norm(a): return math.sqrt(sum(x * x for x in a))
def unit(a, fallback=None):
    length = norm(a)
    if length <= 1e-12:
        if fallback is None: raise ValueError("zero-length direction")
        return unit(fallback)
    return [x / length for x in a]


def segment_lengths(rest: dict, joints: list[str]) -> list[float]:
    lengths = []
    for a, b in zip(joints, joints[1:]):
        length = norm(sub(vec(rest[b], b), vec(rest[a], a)))
        if length <= 1e-12: raise ValueError(f"zero rest length: {a}->{b}")
        lengths.append(length)
    return lengths

def directional_chain(source: dict, rest: dict, joints: list[str], base: list[float], lengths: list[float]) -> list[list[float]]:
    points = [base]
    for i, (a, b) in enumerate(zip(joints, joints[1:])):
        source_dir = sub(vec(source[b], b), vec(source[a], a))
        rest_dir = sub(vec(rest[b], b), vec(rest[a], a))
        direction = unit(source_dir, rest_dir)
        points.append(add(points[-1], mul(direction, lengths[i])))
    return points


def fabrik(points: list[list[float]], lengths: list[float], target: list[float], iterations: int, tolerance: float) -> tuple[list[list[float]], float]:
    base = points[0][:]
    total = sum(lengths)
    distance = norm(sub(target, base))
    if distance > total + tolerance:
        direction = unit(sub(target, base))
        out = [base]
        for length in lengths:
            out.append(add(out[-1], mul(direction, length)))
        return out, distance - total
    out = [p[:] for p in points]
    for _ in range(iterations):
        out[-1] = target[:]
        for i in range(len(out) - 2, -1, -1):
            direction = unit(sub(out[i], out[i + 1]))
            out[i] = add(out[i + 1], mul(direction, lengths[i]))
        out[0] = base[:]
        for i in range(len(out) - 1):
            direction = unit(sub(out[i + 1], out[i]))
            out[i + 1] = add(out[i], mul(direction, lengths[i]))
        if norm(sub(out[-1], target)) <= tolerance:
            break
    return out, norm(sub(out[-1], target))


def solve_chain(source: dict, rest: dict, chain: dict, base: list[float], contact_target, iterations, tolerance):
    joints = [str(x) for x in chain["joints"]]
    if len(joints) < 2: raise ValueError("chain needs at least two joints")
    lengths = segment_lengths(rest, joints)
    points = directional_chain(source, rest, joints, base, lengths)
    residual = None
    if contact_target is not None:
        target = vec(contact_target, f"contact {joints[-1]}")
        points, residual = fabrik(points, lengths, target, iterations, tolerance)
    return joints, points, residual

def infer_scale(source_rest: dict, target_rest: dict, chains: list[dict]) -> float:
    ratios = []
    for chain in chains:
        joints = [str(x) for x in chain["joints"]]
        src = segment_lengths(source_rest, joints)
        dst = segment_lengths(target_rest, joints)
        ratios.extend(b / a for a, b in zip(src, dst) if a > 1e-12)
    if not ratios:
        return 1.0
    ratios.sort()
    return ratios[len(ratios) // 2]


def initial_mapping(source_pose: dict, source_rest: dict, target_rest: dict, scale: float) -> dict:
    out = {}
    for joint, target in target_rest.items():
        target_v = vec(target, f"target_rest.{joint}")
        if joint in source_pose and joint in source_rest:
            delta = sub(vec(source_pose[joint], f"source_pose.{joint}"), vec(source_rest[joint], f"source_rest.{joint}"))
            out[joint] = add(target_v, mul(delta, scale))
        else:
            out[joint] = target_v
    return out


def contact_position(spec, endpoint, source_pose, source_rest, target_rest, scale):
    if spec is None or spec is False:
        return None
    if isinstance(spec, list):
        return vec(spec, f"contacts.{endpoint}")
    if not isinstance(spec, dict):
        raise ValueError(f"contacts.{endpoint} must be a vector or object")
    if spec.get("active", True) is False:
        return None
    if "position" in spec:
        return vec(spec["position"], f"contacts.{endpoint}.position")
    if endpoint not in source_pose or endpoint not in source_rest or endpoint not in target_rest:
        raise ValueError(f"cannot derive contact target for {endpoint}")
    delta = sub(vec(source_pose[endpoint], endpoint), vec(source_rest[endpoint], endpoint))
    return add(vec(target_rest[endpoint], endpoint), mul(delta, scale))


def solve(spec: dict) -> dict:
    source_rest = spec.get("source_rest")
    target_rest = spec.get("target_rest")
    source_pose = spec.get("source_pose")
    chains = spec.get("chains", [])
    if not all(isinstance(x, dict) for x in (source_rest, target_rest, source_pose)):
        raise ValueError("source_rest, target_rest and source_pose must be objects")
    if not isinstance(chains, list) or not chains:
        raise ValueError("chains must be a non-empty array")

    dimensions = {len(vec(v, k)) for d in (source_rest, target_rest, source_pose) for k, v in d.items()}
    if len(dimensions) != 1:
        raise ValueError("all joint vectors must use the same dimension")
    scale = float(spec.get("global_scale", infer_scale(source_rest, target_rest, chains)))
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("global_scale must be positive and finite")

    pose = initial_mapping(source_pose, source_rest, target_rest, scale)
    contacts = spec.get("contacts", {})
    if not isinstance(contacts, dict):
        raise ValueError("contacts must be an object")
    iterations = int(spec.get("iterations", 24))
    tolerance = float(spec.get("tolerance", 1e-4))
    if iterations < 1 or tolerance < 0:
        raise ValueError("iterations must be >= 1 and tolerance must be non-negative")

    reports = []
    claimed = set()
    for index, chain in enumerate(chains):
        if not isinstance(chain, dict) or "joints" not in chain:
            raise ValueError(f"chains[{index}] must define joints")
        joints = [str(x) for x in chain["joints"]]
        missing = [j for j in joints if j not in source_pose or j not in target_rest]
        if missing:
            raise ValueError(f"chain {index} missing joints: {missing}")
        base_joint = joints[0]
        base = pose[base_joint][:]
        endpoint = joints[-1]
        target = contact_position(contacts.get(endpoint), endpoint, source_pose, source_rest, target_rest, scale)
        solved_joints, points, residual = solve_chain(source_pose, target_rest, chain, base, target, iterations, tolerance)
        conflicts = sorted(set(solved_joints[1:]) & claimed)
        if conflicts:
            raise ValueError(f"chains write the same non-base joints: {conflicts}")
        for joint, point in zip(solved_joints, points):
            pose[joint] = point
        claimed.update(solved_joints[1:])
        reports.append({
            "id": str(chain.get("id", index)),
            "joints": solved_joints,
            "contact_endpoint": endpoint if target is not None else None,
            "contact_target": target,
            "contact_residual": residual,
            "contact_reachable": None if target is None else residual <= tolerance,
            "target_segment_lengths": segment_lengths(target_rest, solved_joints),
        })

    return {
        "retargeted_pose": pose,
        "global_scale": scale,
        "chains": reports,
        "interpretation_boundary": "The solver preserves declared end contacts and target segment lengths. Gaze, twist, joint limits, collision and acting quality still require authored constraints and performance review."
    }


def self_test():
    spec = {
        "source_rest": {"hip": [0, 0], "knee": [0, 1], "ankle": [0, 2]},
        "target_rest": {"hip": [0, 0], "knee": [0, 1.5], "ankle": [0, 3]},
        "source_pose": {"hip": [0.2, 0], "knee": [0.6, 0.8], "ankle": [1.0, 1.4]},
        "chains": [{"id": "leg", "joints": ["hip", "knee", "ankle"]}],
        "contacts": {"ankle": {"position": [1.0, 2.5]}},
        "tolerance": 1e-5,
    }
    result = solve(spec)
    chain = result["chains"][0]
    assert chain["contact_reachable"]
    assert norm(sub(result["retargeted_pose"]["ankle"], [1.0, 2.5])) <= 1e-5
    assert abs(norm(sub(result["retargeted_pose"]["knee"], result["retargeted_pose"]["hip"])) - 1.5) <= 1e-4
    return {"status": "PASS", "contact_residual": chain["contact_residual"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON retarget specification")
    parser.add_argument("--output", help="optional JSON output path")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    else:
        if not args.input:
            parser.error("input JSON is required unless --self-test is used")
        spec = json.loads(Path(args.input).read_text(encoding="utf-8"))
        require_valid(spec, "performance-retarget.schema.json")
        result = solve(spec)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
