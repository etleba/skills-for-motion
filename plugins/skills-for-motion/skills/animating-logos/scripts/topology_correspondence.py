#!/usr/bin/env python3
"""Match the connected components of a source mark to those of a target mark for a topology-aware morph.

Each component carries area, centroid, perimeter and a count of counters (holes). The tool solves the best
one-to-one assignment over all components at once (Hungarian algorithm), with an explicit price for leaving a
component unmatched so that a split, a merge, a growth or a dissolve is staged on purpose instead of being
hidden inside an arbitrary interpolation. Pairs whose counters differ are reported as counter changes.

Input, either:
  a JSON file with "source" and "target" component lists (assets/topology-correspondence.schema.json), as written
  by svg_mark_inspect.py --features-out; the features may be hand-written, only "id" is required
  or two SVG files: --svg-source A.svg --svg-target B.svg (components are read from the artwork)
Optional JSON keys: weights {area, position, shape, holes}, unmatched_cost, pins [{source, target}], space, high_cost.
Exit: 0 PASS or WARN, 1 FAIL finding, 2 invalid input.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _mark_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "topology_correspondence"
DEFAULT_WEIGHTS = {"area": 1.5, "position": 2.0, "shape": 0.5, "holes": 0.4}
DEFAULT_UNMATCHED = 0.8


def _prepare(comps, space, scale_hint=None):
    total = sum(float(c.get("area", 0) or 0) for c in comps) or 1.0
    xs = [float(c["cx"]) for c in comps if "cx" in c]
    ys = [float(c["cy"]) for c in comps if "cy" in c]
    rows = []
    for c in comps:
        a = float(c.get("area", 0) or 0)
        per = float(c.get("perimeter", 0) or 0)
        rows.append({"id": str(c["id"]), "a": math.sqrt(max(a, 0) / total),
                     "x": float(c.get("cx", 0.0)), "y": float(c.get("cy", 0.0)),
                     "compact": (4 * math.pi * a / (per * per)) if per > 0 and a > 0 else None,
                     "holes": int(c.get("holes", 0) or 0)})
    if space == "ink" and xs and ys:
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        span = max(x1 - x0, y1 - y0, 1e-9)
        for r in rows:
            r["x"], r["y"] = (r["x"] - x0) / span, (r["y"] - y0) / span
    return rows


def _scale_positions(src, tgt):
    allp = [v for r in src + tgt for v in (r["x"], r["y"])]
    if allp and (min(allp) < -0.001 or max(allp) > 1.001):
        # raw units: divide by the diagonal of everything so distances are fractions
        xs = [r["x"] for r in src + tgt]
        ys = [r["y"] for r in src + tgt]
        d = math.hypot(max(xs) - min(xs), max(ys) - min(ys)) or 1.0
        for r in src + tgt:
            r["x"] /= d
            r["y"] /= d


def pair_cost(s, t, w):
    terms = {"area": w["area"] * abs(s["a"] - t["a"]),
             "position": w["position"] * math.hypot(s["x"] - t["x"], s["y"] - t["y"]),
             "shape": w["shape"] * (abs(s["compact"] - t["compact"]) if s["compact"] is not None and t["compact"] is not None else 0.0),
             "holes": w["holes"] * min(abs(s["holes"] - t["holes"]), 2)}
    return sum(terms.values()), terms


def solve(source, target, weights=None, unmatched_cost=DEFAULT_UNMATCHED, pins=(), space="canvas", high_cost=0.5):
    if not source or not target:
        raise ValueError("source and target need at least one component each")
    w = dict(DEFAULT_WEIGHTS)
    w.update(weights or {})
    src, tgt = _prepare(source, space), _prepare(target, space)
    _scale_positions(src, tgt)
    sid = {r["id"]: i for i, r in enumerate(src)}
    tid = {r["id"]: i for i, r in enumerate(tgt)}
    findings = []
    if len(sid) != len(src) or len(tid) != len(tgt):
        raise ValueError("component ids must be unique within each side")
    pinned = []
    for p in pins:
        if p["source"] not in sid or p["target"] not in tid:
            raise ValueError(f"pin {p} names an unknown component")
        pinned.append((sid[p["source"]], tid[p["target"]]))
    if len({i for i, _ in pinned}) != len(pinned) or len({j for _, j in pinned}) != len(pinned):
        raise ValueError("a component may be pinned only once")
    free_s = [i for i in range(len(src)) if i not in {a for a, _ in pinned}]
    free_t = [j for j in range(len(tgt)) if j not in {b for _, b in pinned}]
    pairs_idx = list(pinned)
    un_s, un_t = [], []
    if free_s and free_t:
        C = [[pair_cost(src[i], tgt[j], w)[0] for j in free_t] for i in free_s]
        pr, us, ut, _ = core.assign_rectangular(C, unmatched_cost)
        pairs_idx += [(free_s[a], free_t[b]) for a, b in pr]
        un_s = [free_s[a] for a in us]
        un_t = [free_t[b] for b in ut]
    else:
        un_s, un_t = free_s, free_t
    pairs = []
    for i, j in sorted(pairs_idx):
        cost, terms = pair_cost(src[i], tgt[j], w)
        row = {"source": src[i]["id"], "target": tgt[j]["id"], "cost": round(cost, 6),
               "terms": {k: round(v, 6) for k, v in terms.items()}, "pinned": (i, j) in pinned}
        if src[i]["holes"] != tgt[j]["holes"]:
            row["counter_change"] = {"from": src[i]["holes"], "to": tgt[j]["holes"],
                                     "stage": "open a counter" if tgt[j]["holes"] > src[i]["holes"] else "close a counter"}
        pairs.append(row)
    matched_t = [tgt[j] for _, j in pairs_idx]
    matched_s = [src[i] for i, _ in pairs_idx]
    stages = []
    for i in un_s:
        near = min(matched_t, key=lambda r: math.hypot(r["x"] - src[i]["x"], r["y"] - src[i]["y"])) if matched_t else None
        stages.append({"component": src[i]["id"], "side": "source",
                       "stage": f"merge into {near['id']}" if near else "dissolve in place",
                       "toward": near["id"] if near else None})
    for j in un_t:
        near = min(matched_s, key=lambda r: math.hypot(r["x"] - tgt[j]["x"], r["y"] - tgt[j]["y"])) if matched_s else None
        stages.append({"component": tgt[j]["id"], "side": "target",
                       "stage": f"grow from {near['id']}" if near else "appear in place",
                       "from": near["id"] if near else None})
    changed = len(src) != len(tgt) or any(p["cost"] > high_cost for p in pairs) or any("counter_change" in p for p in pairs)
    if stages:
        findings.append(core.finding("WARN", "split-merge", "components without a partner need a designed stage; do not leave them to interpolation",
                                     stages=[s["stage"] + f" ({s['component']})" for s in stages]))
    for p in pairs:
        if p["cost"] > high_cost and not p["pinned"]:
            findings.append(core.finding("WARN", "weak-pair", f"{p['source']} -> {p['target']} costs {p['cost']:.2f}; check that they are the same part",
                                         cost=p["cost"], terms=p["terms"]))
        if "counter_change" in p:
            findings.append(core.finding("WARN", "counter-change", f"{p['source']} -> {p['target']}: {p['counter_change']['stage']}", **p["counter_change"]))
    total = sum(p["cost"] for p in pairs) + unmatched_cost * (len(un_s) + len(un_t))
    return {"tool": TOOL, "status": core.overall(findings), "assignment": "optimal over all components",
            "pairs": pairs, "unmatched_source": len(un_s), "unmatched_target": len(un_t),
            "unmatched_source_ids": [src[i]["id"] for i in un_s], "unmatched_target_ids": [tgt[j]["id"] for j in un_t],
            "stages": stages, "total_cost": round(total, 6), "topology_change": bool(changed), "findings": findings}


def from_svgs(a_path, b_path):
    out = []
    for p in (a_path, b_path):
        doc = core.parse_svg(Path(p))
        comps = core.vector_components(doc)
        vb = doc.view_box
        out.append([{"id": c["id"], "area": c["area"], "cx": (c["cx"] - vb[0]) / vb[2], "cy": (c["cy"] - vb[1]) / vb[3],
                     "perimeter": c["perimeter"], "holes": c["holes"]} for c in comps])
    return out


def self_test():
    r = solve([{"id": "a", "area": 1, "holes": 0}], [{"id": "b", "area": 1.1, "holes": 0}])
    assert r["pairs"] and r["pairs"][0]["target"] == "b" and not r["topology_change"], r
    # the optimal assignment beats a greedy one: greedy would take (0,0) at 0.1 and pay 0.9 for the rest
    pr, us, ut, total = core.assign_rectangular([[0.1, 0.3], [0.3, 0.9]], 5.0)
    assert sorted(pr) == [(0, 1), (1, 0)] and abs(total - 0.6) < 1e-9, (pr, total)
    # three source parts, two target parts: the smallest part is staged, not forced into a pair
    src = [{"id": "ring", "area": 70, "cx": 0.5, "cy": 0.5, "perimeter": 60, "holes": 1},
           {"id": "wing", "area": 20, "cx": 0.5, "cy": 0.55, "perimeter": 40, "holes": 0},
           {"id": "dot", "area": 2, "cx": 0.7, "cy": 0.3, "perimeter": 5, "holes": 0}]
    tgt = [{"id": "ring2", "area": 66, "cx": 0.5, "cy": 0.5, "perimeter": 62, "holes": 1},
           {"id": "wing2", "area": 22, "cx": 0.52, "cy": 0.56, "perimeter": 42, "holes": 0}]
    r2 = solve(src, tgt)
    assert {(p["source"], p["target"]) for p in r2["pairs"]} == {("ring", "ring2"), ("wing", "wing2")}, r2["pairs"]
    assert r2["unmatched_source"] == 1 and r2["unmatched_source_ids"] == ["dot"] and r2["topology_change"], r2
    assert r2["stages"][0]["stage"].startswith("merge into")
    # a counter appearing is reported, and a pin overrides the cost
    r3 = solve([{"id": "disc", "area": 10, "cx": 0.5, "cy": 0.5, "perimeter": 12, "holes": 0}],
               [{"id": "ring", "area": 10, "cx": 0.5, "cy": 0.5, "perimeter": 13, "holes": 1}])
    assert r3["pairs"][0]["counter_change"]["stage"] == "open a counter", r3
    r4 = solve(src, tgt, pins=[{"source": "dot", "target": "wing2"}])
    assert any(p["pinned"] for p in r4["pairs"])
    try:
        solve(src, tgt, pins=[{"source": "nope", "target": "ring2"}])
        raise AssertionError("unknown pin accepted")
    except ValueError:
        pass
    return {"self_test": "PASS", "checks": 7}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON with source and target component lists")
    ap.add_argument("--svg-source", help="read the source components from this SVG instead of JSON")
    ap.add_argument("--svg-target", help="read the target components from this SVG instead of JSON")
    ap.add_argument("--unmatched-cost", type=float, help="override the price of leaving a component unmatched")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace an existing --output file")
    ap.add_argument("--self-test", action="store_true", help="run the built-in checks and print one summary line")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            print(json.dumps(self_test()))
            return 0
        extra = {}
        if a.svg_source or a.svg_target:
            if not (a.svg_source and a.svg_target):
                raise ValueError("give both --svg-source and --svg-target")
            src, tgt = from_svgs(a.svg_source, a.svg_target)
            sources = [a.svg_source, a.svg_target]
        else:
            if not a.input:
                ap.error("provide a JSON input, two SVG files, or --self-test")
            d = core.load_json(a.input)
            require_valid(d, "topology-correspondence.schema.json")
            src, tgt = d["source"], d["target"]
            extra = {k: d[k] for k in ("weights", "unmatched_cost", "pins", "space", "high_cost") if k in d}
            sources = [a.input]
        if a.unmatched_cost is not None:
            extra["unmatched_cost"] = a.unmatched_cost
        if "pins" in extra:
            extra["pins"] = tuple(extra["pins"])
        report = solve(src, tgt, **extra)
        if a.output:
            core.write_text(a.output, json.dumps(report, indent=2) + "\n", a.force, sources)
        print(json.dumps(report, indent=2))
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(json.dumps({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
