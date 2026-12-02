#!/usr/bin/env python3
"""Compute cache keys for a procedural node graph, decide what is stale and from which frame, give the
rebuild order, check cached frames on disk, and record new keys after a rebuild.

A node's key is BLAKE2b over its code identity, parameters, seed, the SHA-256 of every external input file
it reads, the environment it runs in, its frame range and statefulness, and the keys of its upstream nodes.
A change anywhere upstream therefore changes every key below it, and the stored key_inputs say which
component changed. Frame-independent nodes rebuild only the frames a change reaches; stateful nodes (each
frame depends on the last) rebuild from the latest restart checkpoint at or before the first invalid frame.
The ordering and checkpoint logic follow simulating-physics's bake planner, copied and retested.

Subcommands:
  plan    keys, staleness with reasons, first invalid frame, restart frame and the rebuild sequence (only the
          ancestors of --target nodes when given). A cycle is refused: feedback must pass through a stateful
          node that reads the previous frame, not loop within one frame.
  verify  for each node with a cache pattern such as "cache/terrain.{frame:04d}.png", list missing, empty and
          size-outlier frames, whether the stored key still matches, and where an interrupted run may resume
          (only when the key matches; a stale partial cache is rebuilt, never resumed).
  record  write a copy of the graph with cache.key and cache.key_inputs set for the named nodes (after you
          rebuilt them), so the next plan sees them as current.

Usage:
  procedural_graph_cache.py plan --input graph.json [--target final_comp] [--output plan.json]
  procedural_graph_cache.py verify --input graph.json [--output v.json]
  procedural_graph_cache.py record --input graph.json --nodes terrain,scatter --output graph.next.json [--force]
  procedural_graph_cache.py --self-test
Paths in the graph are relative to the graph file. Pure Python.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import canonical, emit_json, finding, integer, load_json, overall, sha256_file, write_text  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "procedural_graph_cache"


def parse(graph):
    require_valid(graph, "procedural-graph-cache.schema.json")
    nodes, declared = {}, []
    for item in graph["nodes"]:
        ident = item["id"]
        if ident in nodes:
            raise ValueError(f"duplicate node id {ident!r}")
        fr = item.get("frame_range")
        start, end = (integer(fr[0], "frame start"), integer(fr[1], "frame end")) if fr else (None, None)
        if fr and end < start:
            raise ValueError(f"{ident}: frame_range end precedes start")
        restarts = sorted({integer(f, "restart_frames") for f in item.get("restart_frames", [])})
        if fr and any(f < start or f > end for f in restarts):
            raise ValueError(f"{ident}: restart_frames must lie inside frame_range")
        nodes[ident] = dict(item, start=start, end=end, restarts=restarts, upstream=list(item.get("upstream", [])))
        declared.append(ident)
    return nodes, declared


def topo_order(nodes, declared):
    errors = []
    for n in nodes.values():
        unknown = [u for u in n["upstream"] if u not in nodes]
        if unknown:
            errors.append({"code": "unknown-upstream", "node": n["id"], "upstream": unknown})
        if n["id"] in n["upstream"]:
            errors.append({"code": "self-dependency", "node": n["id"]})
    if errors:
        return None, errors
    indegree = {i: len(set(nodes[i]["upstream"])) for i in declared}
    down = {i: [] for i in declared}
    for i in declared:
        for u in set(nodes[i]["upstream"]):
            down[u].append(i)
    ready = [i for i in declared if indegree[i] == 0]
    order = []
    while ready:
        cur = ready.pop(0)
        order.append(cur)
        for child in down[cur]:
            indegree[child] -= 1
            if indegree[child] == 0:
                ready.append(child)
                ready.sort(key=declared.index)
    if len(order) != len(declared):
        stuck = [i for i in declared if i not in order]
        return None, [{"code": "dependency-cycle", "nodes": stuck,
                       "message": "a same-frame cycle cannot be evaluated; route the feedback through a stateful "
                                  "node that reads the previous frame"}]
    return order, []


def key_inputs(node, base, environment, upstream_keys):
    files = {}
    for rel in node.get("inputs", []):
        path = (base / rel)
        files[rel] = sha256_file(path) if path.exists() else "MISSING"
    code = node.get("code")
    if node.get("code_file"):
        p = base / node["code_file"]
        code = {"file": node["code_file"], "sha256": sha256_file(p) if p.exists() else "MISSING"}
    return {"code": code, "params": node.get("params", {}), "seed": node.get("seed"), "inputs": files,
            "environment": environment, "frame_range": [node["start"], node["end"]] if node["start"] is not None else None,
            "stateful": bool(node.get("stateful", False)), "upstream": {u: upstream_keys[u] for u in sorted(set(node["upstream"]))}}


def key_of(inputs):
    return hashlib.blake2b(canonical(inputs).encode(), digest_size=16).hexdigest()


def plan(graph, base=Path("."), targets=None):
    nodes, declared = parse(graph)
    order, errors = topo_order(nodes, declared)
    if errors:
        return {"tool": TOOL, "operation": "plan", "status": "FAIL", "errors": errors}
    env = graph.get("environment", {})
    keys, state = {}, {}
    for ident in order:
        n = nodes[ident]
        ki = key_inputs(n, base, env, keys)
        keys[ident] = key_of(ki)
        stored = (n.get("cache") or {}).get("key")
        reasons, invalid_from = [], None
        missing_inputs = [k for k, v in ki["inputs"].items() if v == "MISSING"] + \
            (["code_file"] if isinstance(ki["code"], dict) and ki["code"].get("sha256") == "MISSING" else [])
        if missing_inputs:
            reasons.append("input files missing: " + ", ".join(missing_inputs))
        old = (n.get("cache") or {}).get("key_inputs")
        own = []
        if stored is None:
            reasons.append("never cached")
            own = ["never cached"]
        elif stored != keys[ident]:
            if old:
                changed = sorted(k for k in set(old) | set(ki) if canonical(old.get(k)) != canonical(ki.get(k)))
                own = [c for c in changed if c != "upstream"]
                if own:
                    reasons.append("own inputs changed: " + ", ".join(own))
                if "upstream" in changed:
                    ups = sorted(u for u in set(old.get("upstream", {})) | set(ki["upstream"])
                                 if old.get("upstream", {}).get(u) != ki["upstream"].get(u))
                    reasons.append("upstream changed: " + ", ".join(ups))
            else:
                reasons.append("key differs (no stored key_inputs to say which part)")
                own = ["unknown"]
        if missing_inputs:
            own = own + ["missing inputs"]
        candidates = []
        if own:
            if n["start"] is None:
                candidates.append(0)
            elif own == ["params"] and n.get("changed_from_frame") is not None:
                # only an animated parameter changed, and its author says the change starts at this frame
                candidates.append(max(n["start"], integer(n["changed_from_frame"], "changed_from_frame")))
            else:
                candidates.append(n["start"])
        for u in set(n["upstream"]):
            us = state[u]
            if us["stale"]:
                inherited = us["invalid_from"] if us["invalid_from"] is not None else 0
                candidates.append(0 if n["start"] is None else max(n["start"], inherited))
        invalid_from = min(candidates) if candidates else None
        stale = invalid_from is not None
        if stale and n["end"] is not None and invalid_from > n["end"]:
            stale, invalid_from = False, None
            reasons.append("the change lies after this node's frame range")
        restart = None
        if stale and n["start"] is not None:
            if n.get("stateful"):
                usable = [f for f in n["restarts"] if f <= invalid_from]
                restart = usable[-1] if usable else n["start"]
            else:
                restart = invalid_from                 # each frame stands alone: rebuild only what changed
        state[ident] = {"key": keys[ident], "stored_key": stored, "stale": stale, "reasons": reasons,
                        "invalid_from": invalid_from, "rebuild_from": restart,
                        "frames": None if not stale or n["start"] is None else [restart, n["end"]],
                        "stateful": bool(n.get("stateful"))}
    needed = set(declared)
    if targets:
        needed, stack = set(), list(targets)
        for t in targets:
            if t not in nodes:
                raise ValueError(f"unknown target {t}")
        while stack:
            cur = stack.pop()
            if cur not in needed:
                needed.add(cur)
                stack.extend(nodes[cur]["upstream"])
    seq = [{"node": i, "frames": state[i]["frames"], "stateful": state[i]["stateful"]}
           for i in order if i in needed and state[i]["stale"]]
    findings = []
    if seq:
        findings.append(finding("WARN", "rebuild-needed", "stale nodes must be rebuilt in this order before "
                                "downstream renders are trusted", nodes=[s["node"] for s in seq]))
    unseeded = [i for i in order if nodes[i].get("random") and nodes[i].get("seed") is None]
    if unseeded:
        findings.append(finding("FAIL", "unseeded-random", "these nodes draw random numbers without a recorded seed, "
                                "so their cache cannot be reproduced", nodes=unseeded))
    return {"tool": TOOL, "operation": "plan", "graph": graph.get("graph"), "order": order, "nodes": state,
            "rebuild_sequence": seq, "findings": findings, "status": overall(findings),
            "note": "a key proves the declared inputs are unchanged; it cannot see inputs the graph does not "
                    "declare (globals, environment variables, time of day), so declare them"}


def verify(graph, base=Path(".")):
    nodes, declared = parse(graph)
    report, findings = {}, []
    p = plan(graph, base)
    if p["status"] == "FAIL" and "errors" in p:
        return p
    for ident in declared:
        n = nodes[ident]
        pattern = (n.get("cache") or {}).get("pattern")
        if not pattern:
            continue
        frames = range(n["start"], n["end"] + 1) if n["start"] is not None else [None]
        rows, missing, empty, sizes = [], [], [], {}
        for f in frames:
            path = base / (pattern.format(frame=f) if f is not None else pattern)
            if not path.exists():
                missing.append(f)
            elif path.stat().st_size == 0:
                empty.append(f)
            else:
                sizes[f] = path.stat().st_size
        outliers = []
        if len(sizes) >= 3:
            med = statistics.median(sizes.values())
            ratio = float(n.get("cache", {}).get("size_outlier_ratio", 4))
            outliers = [f for f, s in sizes.items() if med > 0 and (s / med > ratio or med / s > ratio)]
        current = not p["nodes"][ident]["stale"]
        resume = None
        if current and missing and not empty:
            resume = min(m for m in missing if m is not None) if missing[0] is not None else None
            if resume is not None and n.get("stateful"):
                # a stateful node can only restart where all hidden state is restored: its latest checkpoint
                usable = [f for f in n["restarts"] if f <= resume]
                resume = usable[-1] if usable else n["start"]
        report[ident] = {"frames_expected": len(list(frames)), "present": len(sizes), "missing": missing[:50],
                         "empty": empty[:50], "size_outliers": outliers[:50], "key_current": current,
                         "resume_from": resume}
        if not current and sizes:
            findings.append(finding("WARN", "stale-cache-on-disk", f"{ident}: cached frames exist but the key changed; "
                                    "rebuild them, do not resume or mix them with new frames", reasons=p["nodes"][ident]["reasons"]))
        if empty:
            findings.append(finding("FAIL", "empty-frames", f"{ident}: zero-byte cache files (an interrupted write)",
                                    frames=empty[:20]))
        if missing and current:
            findings.append(finding("WARN", "partial-cache", f"{ident}: some frames are missing; resume from the "
                                    "first missing frame with the same key, keeping partial output apart from the "
                                    "validated set until it completes", resume_from=resume, missing=len(missing)))
        if outliers:
            findings.append(finding("WARN", "size-outliers", f"{ident}: some frames are far from the median size; "
                                    "decode and look at them", frames=outliers[:20]))
    return {"tool": TOOL, "operation": "verify", "nodes": report, "findings": findings, "status": overall(findings)}


def record(graph, base, names):
    nodes, declared = parse(graph)
    order, errors = topo_order(nodes, declared)
    if errors:
        raise ValueError(f"cannot record keys: {errors}")
    env = graph.get("environment", {})
    keys = {}
    out = json.loads(json.dumps(graph))
    by_id = {n["id"]: n for n in out["nodes"]}
    for ident in order:
        ki = key_inputs(nodes[ident], base, env, keys)
        keys[ident] = key_of(ki)
        if ident in names:
            cache = by_id[ident].setdefault("cache", {})
            cache["key"], cache["key_inputs"] = keys[ident], ki
    unknown = set(names) - set(nodes)
    if unknown:
        raise ValueError(f"unknown nodes: {sorted(unknown)}")
    return out


def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "height.png").write_bytes(b"height-v1")
        (base / "scatter.py").write_text("print('v1')\n")
        graph = {"graph": "test", "environment": {"python": "3.12"}, "nodes": [
            {"id": "terrain", "code": "terrain@1", "params": {"scale": 4}, "inputs": ["height.png"]},
            {"id": "scatter", "code_file": "scatter.py", "params": {"count": 400}, "seed": 7, "random": True,
             "upstream": ["terrain"], "frame_range": [1, 48], "cache": {"pattern": "cache/sc.{frame:04d}.bin"}},
            {"id": "sim", "upstream": ["scatter"], "stateful": True, "frame_range": [1, 48], "restart_frames": [1, 24],
             "code": "sim@3"},
            {"id": "sky", "code": "sky@1", "frame_range": [1, 48]},
            {"id": "comp", "upstream": ["sim", "sky"], "code": "comp@2", "frame_range": [1, 48]}]}
        first = plan(graph, base)
        assert all(first["nodes"][n]["stale"] for n in first["order"])
        current = record(graph, base, ["terrain", "scatter", "sim", "sky", "comp"])
        clean = plan(current, base)
        assert not any(v["stale"] for v in clean["nodes"].values()) and clean["status"] == "PASS"
        # an animated parameter change from frame 30 in scatter: frame-independent scatter rebuilds 30-48,
        # the stateful sim restarts from its checkpoint at 24, comp rebuilds 30-48, terrain and sky stay valid
        edited = json.loads(json.dumps(current))
        edited["nodes"][1]["params"] = {"count": 400, "wind": "gust-after-30"}
        edited["nodes"][1]["changed_from_frame"] = 30
        p = plan(edited, base)
        assert p["nodes"]["scatter"]["reasons"] == ["own inputs changed: params"]
        assert p["nodes"]["scatter"]["frames"] == [30, 48]
        assert p["nodes"]["sim"]["frames"] == [24, 48] and p["nodes"]["comp"]["frames"] == [30, 48]
        assert not p["nodes"]["terrain"]["stale"] and not p["nodes"]["sky"]["stale"]
        (base / "height.png").write_bytes(b"height-v2")
        r = plan(current, base)
        assert r["nodes"]["terrain"]["reasons"] == ["own inputs changed: inputs"]
        assert [s["node"] for s in r["rebuild_sequence"]] == ["terrain", "scatter", "sim", "comp"]
        assert r["nodes"]["sim"]["rebuild_from"] == 1
        late = json.loads(json.dumps(current))
        late["nodes"][2]["code"] = "sim@4"
        late["nodes"][2]["changed_from_frame"] = 30
        s = plan(late, base)
        assert s["nodes"]["sim"]["rebuild_from"] == 1     # a code change invalidates the whole stateful run
        cyc = json.loads(json.dumps(graph))
        cyc["nodes"][0]["upstream"] = ["comp"]
        assert plan(cyc, base)["errors"][0]["code"] == "dependency-cycle"
        (base / "cache").mkdir()
        for f in range(1, 40):
            (base / "cache" / f"sc.{f:04d}.bin").write_bytes(b"x" * 100)
        (base / "cache" / "sc.0005.bin").write_bytes(b"")
        (base / "height.png").write_bytes(b"height-v1")
        v = verify(current, base)
        assert v["nodes"]["scatter"]["empty"] == [5] and v["nodes"]["scatter"]["missing"][0] == 40
        # a stateful node interrupted at frame 30 resumes from its checkpoint at 24, not from the first gap
        sim_run = json.loads(json.dumps(current))
        sim_run["nodes"][2]["cache"]["pattern"] = "cache/sim.{frame:04d}.bin"
        for f in range(1, 30):
            (base / "cache" / f"sim.{f:04d}.bin").write_bytes(b"s" * 100)
        vs = verify(sim_run, base)
        assert vs["nodes"]["sim"]["missing"][0] == 30 and vs["nodes"]["sim"]["resume_from"] == 24
        unseeded = json.loads(json.dumps(graph))
        del unseeded["nodes"][1]["seed"]
        assert plan(unseeded, base)["status"] == "FAIL"
    return {"tool": TOOL, "status": "PASS", "checks": {"rebuild_after_input_change": [s["node"] for s in r["rebuild_sequence"]]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="command")
    for name in ("plan", "verify", "record"):
        p = sub.add_parser(name)
        p.add_argument("--input", required=True, help="graph JSON (assets/procedural-graph-cache.schema.json)")
        p.add_argument("--output", required=(name == "record"))
        p.add_argument("--force", action="store_true")
        if name == "plan":
            p.add_argument("--target", action="append", help="only rebuild what this node needs (repeatable)")
        if name == "record":
            p.add_argument("--nodes", required=True, help="comma-separated nodes that were rebuilt")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            emit_json(self_test())
            return 0
        if not args.command:
            parser.error("choose plan, verify or record, or --self-test")
        graph, base = load_json(args.input), Path(args.input).resolve().parent
        if args.command == "record":
            out = record(graph, base, [n.strip() for n in args.nodes.split(",") if n.strip()])
            path = write_text(args.output, json.dumps(out, indent=2, sort_keys=True) + "\n", args.force, [args.input])
            emit_json({"tool": TOOL, "operation": "record", "output": path, "nodes": args.nodes, "status": "PASS"})
            return 0
        report = plan(graph, base, args.target) if args.command == "plan" else verify(graph, base)
        emit_json(report, args.output, args.force, [args.input])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
