#!/usr/bin/env python3
"""Plan dependency-ordered baking for chained simulation caches.

Each cache declares its upstream caches, the input snapshot it was baked from and the current
inputs. The plan orders caches so every upstream bakes first, rejects cycles and unknown links,
propagates staleness downstream, finds the first invalid frame and picks the latest checkpoint at
or before it to restart from. It plans; it does not run any solver.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from _safe_output import emit_json_text
from _schema_check import require_valid


def finite(value, label):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def integer(value, label):
    number = finite(value, label)
    if not number.is_integer():
        raise ValueError(f"{label} must be an integer")
    return int(number)


def parse(spec):
    caches = spec.get("caches")
    if not isinstance(caches, list) or not caches:
        raise ValueError("caches must be a non-empty array")
    rows = {}
    order = []
    for index, item in enumerate(caches):
        if not isinstance(item, dict):
            raise ValueError(f"caches[{index}] must be an object")
        ident = str(item.get("id", "")).strip()
        if not ident or ident in rows:
            raise ValueError("cache IDs must be unique non-empty strings")
        upstream = item.get("upstream", [])
        if not isinstance(upstream, list):
            raise ValueError(f"{ident}.upstream must be an array")
        frame_range = item.get("frame_range")
        if not isinstance(frame_range, list) or len(frame_range) != 2:
            raise ValueError(f"{ident}.frame_range must be [start, end]")
        start, end = integer(frame_range[0], f"{ident}.frame_start"), integer(frame_range[1], f"{ident}.frame_end")
        if end < start:
            raise ValueError(f"{ident}.frame_range end precedes start")
        restarts = sorted({integer(f, f"{ident}.restart_frames") for f in item.get("restart_frames", [])})
        if any(f < start or f > end for f in restarts):
            raise ValueError(f"{ident}.restart_frames must lie inside its frame_range")
        baked = item.get("baked_inputs")
        current = item.get("current_inputs")
        if (baked is None) != (current is None):
            raise ValueError(f"{ident}: give both baked_inputs and current_inputs, or neither")
        if baked is not None and (not isinstance(baked, dict) or not isinstance(current, dict)):
            raise ValueError(f"{ident}: input snapshots must be objects")
        change_frame = item.get("changed_from_frame")
        change_frame = None if change_frame is None else integer(change_frame, f"{ident}.changed_from_frame")
        fps = item.get("fps")
        rows[ident] = {"id": ident, "upstream": [str(u).strip() for u in upstream], "start": start, "end": end,
                       "restarts": restarts, "baked": baked, "current": current, "change_frame": change_frame,
                       "missing": bool(item.get("missing", False)),
                       "fps": None if fps is None else finite(fps, f"{ident}.fps")}
        order.append(ident)
    return rows, order


def plan(spec):
    rows, declared = parse(spec)
    errors = []
    for row in rows.values():
        unknown = [u for u in row["upstream"] if u not in rows]
        if unknown:
            errors.append({"code": "unknown-upstream", "cache": row["id"], "upstream": unknown})
        if row["id"] in row["upstream"]:
            errors.append({"code": "self-dependency", "cache": row["id"]})
    rates = {row["fps"] for row in rows.values() if row["fps"] is not None}
    if len(rates) > 1:
        errors.append({"code": "mixed-timebase", "fps": sorted(rates),
                       "message": "frame-based invalidation assumes one timebase; convert frames before planning"})
    if errors:
        return {"status": "FAIL", "errors": errors}
    # Kahn ordering, stable in declared order.
    indegree = {ident: len(set(rows[ident]["upstream"])) for ident in declared}
    downstream = {ident: [] for ident in declared}
    for ident in declared:
        for up in set(rows[ident]["upstream"]):
            downstream[up].append(ident)
    ready = [ident for ident in declared if indegree[ident] == 0]
    topo = []
    while ready:
        current = ready.pop(0)
        topo.append(current)
        for child in downstream[current]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
                ready.sort(key=declared.index)
    if len(topo) != len(declared):
        stuck = [ident for ident in declared if ident not in topo]
        return {"status": "FAIL", "errors": [{"code": "dependency-cycle", "caches": stuck}]}
    state = {}
    for ident in topo:
        row = rows[ident]
        reasons = []
        invalid_from = None
        if row["missing"]:
            reasons.append("cache files missing")
            invalid_from = row["start"]
        if row["baked"] is not None:
            changed = sorted(k for k in set(row["baked"]) | set(row["current"]) if row["baked"].get(k) != row["current"].get(k))
            if changed:
                reasons.append(f"own inputs changed: {', '.join(changed)}")
                own = row["change_frame"] if row["change_frame"] is not None else row["start"]
                invalid_from = own if invalid_from is None else min(invalid_from, own)
        stale_up = [up for up in row["upstream"] if state[up]["stale"]]
        for up in stale_up:
            reasons.append(f"upstream {up} is stale")
            inherited = max(row["start"], state[up]["invalid_from"])
            invalid_from = inherited if invalid_from is None else min(invalid_from, inherited)
        stale = invalid_from is not None
        if stale and invalid_from > row["end"]:
            stale = False
            reasons.append("upstream change lies after this cache's frame range")
            invalid_from = None
        restart = None
        if stale:
            usable = [f for f in row["restarts"] if f <= invalid_from]
            restart = usable[-1] if usable else row["start"]
        state[ident] = {"stale": stale, "invalid_from": invalid_from, "restart_from": restart,
                        "reasons": reasons, "frames_to_rebake": None if not stale else [restart, row["end"]],
                        "full_rebake": bool(stale and restart == row["start"])}
    targets = spec.get("targets")
    if targets is not None:
        if not isinstance(targets, list) or any(str(t) not in rows for t in targets):
            raise ValueError("targets must list declared cache IDs")
        needed = set()
        stack = [str(t) for t in targets]
        while stack:
            current = stack.pop()
            if current not in needed:
                needed.add(current)
                stack.extend(rows[current]["upstream"])
    else:
        needed = set(declared)
    bake = [ident for ident in topo if ident in needed and state[ident]["stale"]]
    return {"status": "WARN" if bake else "PASS", "order": topo, "caches": state,
            "bake_sequence": [{"cache": ident, "from_frame": state[ident]["restart_from"],
                               "to_frame": rows[ident]["end"], "full_rebake": state[ident]["full_rebake"]}
                              for ident in bake],
            "interpretation_boundary": "The plan follows declared dependencies, input snapshots and checkpoints. A checkpoint is only usable if the solver actually restores its hidden state; a cache marked valid can still be visually wrong."}


def self_test():
    chain = {"caches": [
        {"id": "rbd", "frame_range": [1, 120], "restart_frames": [1, 40, 80],
         "baked_inputs": {"collider": "v3"}, "current_inputs": {"collider": "v4"}, "changed_from_frame": 61},
        {"id": "debris", "upstream": ["rbd"], "frame_range": [1, 120], "restart_frames": [1, 50]},
        {"id": "smoke", "upstream": ["debris"], "frame_range": [20, 120]},
        {"id": "ocean", "frame_range": [1, 120], "baked_inputs": {"wind": "a"}, "current_inputs": {"wind": "a"}},
        {"id": "late_fx", "upstream": ["rbd"], "frame_range": [1, 50]}]}
    result = plan(chain)
    assert result["order"].index("rbd") < result["order"].index("debris") < result["order"].index("smoke")
    caches = result["caches"]
    assert caches["rbd"]["restart_from"] == 40 and caches["debris"]["restart_from"] == 50
    assert caches["smoke"]["full_rebake"] and not caches["ocean"]["stale"] and not caches["late_fx"]["stale"]
    assert [row["cache"] for row in result["bake_sequence"]] == ["rbd", "debris", "smoke"]
    cyclic = plan({"caches": [{"id": "a", "upstream": ["b"], "frame_range": [1, 2]},
                              {"id": "b", "upstream": ["a"], "frame_range": [1, 2]}]})
    assert cyclic["status"] == "FAIL" and cyclic["errors"][0]["code"] == "dependency-cycle"
    return {"status": "PASS", "bake_sequence": [row["cache"] for row in result["bake_sequence"]]}


def checked_input(spec):
    try:
        require_valid(spec, "bake-plan.schema.json")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
    return spec


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?", help="JSON cache-chain specification")
    parser.add_argument("--output", help="JSON plan path; refuses to replace an existing file unless --force")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else plan(checked_input(json.loads(Path(args.input).read_text(encoding="utf-8")))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)
    return 1 if result.get("status") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
