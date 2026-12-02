#!/usr/bin/env python3
"""Pair the elements of two states for a transition and say which mechanism each pair supports.

Input JSON:
  {"source": [{"id": "logo", "role": "mark", "d": "M0 0 ...", "fill": "#111", "parent": null, "text": null}, ...],
   "target": [{"id": "logo2", "role": "mark", "points": [[x, y], ...]}, ...],
   "mapping": [{"source": "logo", "target": "logo2"}, {"source": "a", "target": ["b", "c"]}],
   "diagonal": 1000, "max_cost": 1.0}
An element carries an outline (path data d, polygon points, or a box [x, y, w, h]), an optional role, fill, text and
parent. Explicit mapping entries come first (one to many is a split, many to one a merge); then equal ids; then the
remaining elements are paired by an optimal assignment on a cost of normalised centroid distance, area change, shape
difference (circularity, solidity, aspect, holes), role and fill, and a pair costlier than max_cost is left
unmatched (it enters or leaves). Each pair gets the cost parts, a confidence margin, the identity carriers that
persist (position, shape, colour, label), a parent check, a geometry check for outlines (corner match, midpoint
validity) and a mechanism: hold, move, morph, crossfade or staged.

Pairing is a proposal from geometry. Whether two things are the same object is a design decision: state it in
mapping. Exit 0 for PASS or WARN, 1 for FAIL, 2 for invalid input. --output also writes the report.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "transition_correspondence"


def hungarian(cost):
    """Minimum-cost assignment (Kuhn-Munkres with potentials). Rectangular matrices are padded. Returns [(row, col)]."""
    c = np.asarray(cost, dtype=float)
    n, m = c.shape
    size = max(n, m)
    pad = float(c.max() if c.size else 0.0) * 10 + 1.0
    a = np.full((size + 1, size + 1), pad)
    a[1:n + 1, 1:m + 1] = c
    u = np.zeros(size + 1)
    v = np.zeros(size + 1)
    p = np.zeros(size + 1, dtype=int)
    way = np.zeros(size + 1, dtype=int)
    for i in range(1, size + 1):
        p[0] = i
        j0 = 0
        minv = np.full(size + 1, np.inf)
        used = np.zeros(size + 1, dtype=bool)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = np.inf
            j1 = 0
            for j in range(1, size + 1):
                if not used[j]:
                    cur = a[i0, j] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(size + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    out = []
    for j in range(1, size + 1):
        if p[j] and p[j] <= n and j <= m:
            out.append((int(p[j]) - 1, j - 1))
    return out


def describe(el):
    """Outline-derived descriptor of an element."""
    if el.get("d"):
        subs = core.shapes_from_subpaths(core.parse_path(el["d"]))
        closed = [s for s in subs if s["closed"]]
        outer = [s for s in closed if s["role"] == "outer"]
        holes = [s for s in closed if s["role"] == "hole"]
        main = (outer or closed or subs)[0]
        pts = main["points"]
        n_holes, n_sub = len(holes), len(subs)
        closed_main = main["closed"]
    elif el.get("points"):
        pts = np.array([[float(v) for v in p[:2]] for p in el["points"]], dtype=float)
        n_holes, n_sub, closed_main = 0, 1, True
    elif el.get("box"):
        x, y, w, h = (float(v) for v in el["box"])
        pts = np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], dtype=float)
        n_holes, n_sub, closed_main = 0, 1, True
    else:
        raise ValueError(f"element {el.get('id')!r} needs d, points or box")
    area = abs(core.signed_area(pts)) if closed_main and len(pts) >= 3 else 0.0
    per = core.polyline_length(pts, closed_main)
    hull = core.convex_hull(pts)
    hull_area = abs(core.signed_area(hull)) if len(hull) >= 3 else area
    bb = core.bbox(pts)
    cen = core.polygon_centroid(pts) if area > 1e-12 else pts.mean(axis=0)
    return {"points": pts, "closed": closed_main, "area": area, "perimeter": per, "centroid": cen, "bbox": bb,
            "circularity": 4 * math.pi * area / per ** 2 if per and area else 0.0, "solidity": area / hull_area if hull_area else 1.0,
            "aspect": max(bb[2] - bb[0], 1e-9) / max(bb[3] - bb[1], 1e-9), "holes": n_holes, "subpaths": n_sub,
            "fill": core.parse_colour(el.get("fill"), (128, 128, 128)) if el.get("fill") else None}


def pair_cost(a, b, ea, eb, diag, weights):
    pos = float(np.hypot(*(a["centroid"] - b["centroid"]))) / diag
    size = abs(math.log((a["area"] + 1e-9) / (b["area"] + 1e-9))) / math.log(8.0)
    shape = (abs(a["circularity"] - b["circularity"]) + abs(a["solidity"] - b["solidity"]) + 0.5 * abs(math.log(a["aspect"] / b["aspect"])) / math.log(4.0) + 0.3 * abs(a["holes"] - b["holes"]))
    role = 0.0 if (ea.get("role") == eb.get("role")) else (1.0 if ea.get("role") and eb.get("role") else 0.3)
    col = 0.0
    if a["fill"] and b["fill"]:
        col = float(np.sqrt(sum((x - y) ** 2 for x, y in zip(a["fill"], b["fill"])))) / 441.7
    parts = {"position": pos, "size": min(size, 1.5), "shape": min(shape, 1.5), "role": role, "fill": col}
    total = sum(weights[k] * v for k, v in parts.items())
    return total, parts


WEIGHTS = {"position": 0.5, "size": 0.6, "shape": 0.8, "role": 0.8, "fill": 0.3}


def geometry_check(a, b, n=48):
    if not (a["closed"] and b["closed"]):
        return {"checked": False, "reason": "an open outline cannot be morphed into a closed one"} if a["closed"] != b["closed"] else {"checked": False, "reason": "open paths: use draw-on or trim, then morph"}
    A, B, info = core.align_closed(a["points"], b["points"], n, True)
    mids = {u: len(core.self_intersections(core.interpolate_shapes(A, B, u), True)) for u in (0.25, 0.5, 0.75)}
    return {"checked": True, "alignment": info["mode"], "corners": [info["corners_source"], info["corners_target"]], "rms": round(info["rms"], 4),
            "holes": [a["holes"], b["holes"]], "midpoint_self_intersections": mids}


def analyze(spec, max_cost=None, diagonal=None):
    src, dst = spec.get("source"), spec.get("target")
    if not isinstance(src, list) or not isinstance(dst, list):
        raise ValueError("source and target must be arrays")
    if not src and not dst:
        raise ValueError("source and target are both empty")
    findings = []
    ids_s = [str(e["id"]) for e in src]
    ids_d = [str(e["id"]) for e in dst]
    for kind, ids in (("source", ids_s), ("target", ids_d)):
        if len(set(ids)) != len(ids):
            raise ValueError(f"duplicate ids in {kind}")
    S = {str(e["id"]): e for e in src}
    D = {str(e["id"]): e for e in dst}
    desc_s = {k: describe(v) for k, v in S.items()}
    desc_d = {k: describe(v) for k, v in D.items()}
    allb = [d["bbox"] for d in list(desc_s.values()) + list(desc_d.values())]
    diag = float(diagonal or spec.get("diagonal") or (math.hypot(max(b[2] for b in allb) - min(b[0] for b in allb), max(b[3] for b in allb) - min(b[1] for b in allb)) or 1.0))
    max_cost = float(max_cost if max_cost is not None else spec.get("max_cost", 1.0))
    pairs, used_s, used_d = [], set(), set()
    splits, merges = [], []
    for m in spec.get("mapping", []):
        s_ids = m["source"] if isinstance(m["source"], list) else [m["source"]]
        d_ids = m["target"] if isinstance(m["target"], list) else [m["target"]]
        for i in s_ids:
            if str(i) not in S:
                findings.append(core.finding("FAIL", "unknown-source", f"mapping names source {i!r}, which does not exist", id=i))
        for i in d_ids:
            if str(i) not in D:
                findings.append(core.finding("FAIL", "unknown-target", f"mapping names target {i!r}, which does not exist", id=i))
        s_ids, d_ids = [str(i) for i in s_ids if str(i) in S], [str(i) for i in d_ids if str(i) in D]
        if len(s_ids) == 1 and len(d_ids) > 1:
            tot = sum(desc_d[i]["area"] for i in d_ids)
            splits.append({"source": s_ids[0], "targets": d_ids, "area_ratio_targets_to_source": tot / desc_s[s_ids[0]]["area"] if desc_s[s_ids[0]]["area"] else None})
            used_s |= set(s_ids)
            used_d |= set(d_ids)
        elif len(d_ids) == 1 and len(s_ids) > 1:
            tot = sum(desc_s[i]["area"] for i in s_ids)
            merges.append({"sources": s_ids, "target": d_ids[0], "area_ratio_target_to_sources": desc_d[d_ids[0]]["area"] / tot if tot else None})
            used_s |= set(s_ids)
            used_d |= set(d_ids)
        elif len(s_ids) == 1 and len(d_ids) == 1:
            pairs.append((s_ids[0], d_ids[0], "mapping"))
            used_s.add(s_ids[0])
            used_d.add(d_ids[0])
    for i in ids_s:
        if i not in used_s and i in D and i not in used_d:
            pairs.append((i, i, "same-id"))
            used_s.add(i)
            used_d.add(i)
    rest_s = [i for i in ids_s if i not in used_s]
    rest_d = [i for i in ids_d if i not in used_d]
    costs = {}
    if rest_s and rest_d:
        C = np.zeros((len(rest_s), len(rest_d)))
        for r, i in enumerate(rest_s):
            for c, j in enumerate(rest_d):
                tot, parts = pair_cost(desc_s[i], desc_d[j], S[i], D[j], diag, WEIGHTS)
                C[r, c] = tot
                costs[(i, j)] = parts
        for r, c in hungarian(C):
            if C[r, c] <= max_cost:
                second = np.partition(C[r], 1)[1] if C.shape[1] > 1 else np.inf
                pairs.append((rest_s[r], rest_d[c], "assignment"))
                used_s.add(rest_s[r])
                used_d.add(rest_d[c])
                costs[(rest_s[r], rest_d[c])]["_margin"] = float(second - C[r, c]) if np.isfinite(second) else None
                costs[(rest_s[r], rest_d[c])]["_total"] = float(C[r, c])
    rows = []
    mapped = {}
    for i, j, how in pairs:
        a, b = desc_s[i], desc_d[j]
        tot, parts = pair_cost(a, b, S[i], D[j], diag, WEIGHTS)
        parts = dict(parts)
        parts["_total"] = tot
        mapped[i] = j
        carriers = []
        if parts["position"] < 0.03:
            carriers.append("position")
        if parts["shape"] < 0.12 and parts["size"] < 0.25:
            carriers.append("shape")
        if parts["fill"] < 0.08 and a["fill"] and b["fill"]:
            carriers.append("colour")
        if S[i].get("text") and S[i].get("text") == D[j].get("text"):
            carriers.append("label")
        geom = geometry_check(a, b)
        role_same = S[i].get("role") == D[j].get("role") or not (S[i].get("role") and D[j].get("role"))
        if not role_same:
            findings.append(core.finding("WARN", "role-change", f"{i!r} ({S[i].get('role')}) maps to {j!r} ({D[j].get('role')}): the meaning changes with the shape; confirm it is the same entity or use a replacement transition", source=i, target=j))
        if parts["position"] < 0.005 and parts["shape"] < 0.02 and parts["size"] < 0.05 and parts["fill"] < 0.02:
            mech = "hold"
        elif geom.get("checked") and not any(geom["midpoint_self_intersections"].values()) and role_same and parts["shape"] < 0.6:
            mech = "morph" if parts["shape"] > 0.12 else "move"
        elif parts["shape"] < 0.12 and parts["size"] < 0.5:
            mech = "move"
        elif not role_same or parts["shape"] >= 0.6:
            mech = "crossfade or staged replacement"
        else:
            mech = "staged"
        if geom.get("checked") and any(geom["midpoint_self_intersections"].values()):
            findings.append(core.finding("WARN", "invalid-midpoints", f"{i!r} to {j!r}: the morph crosses its own outline at {[u for u, v in geom['midpoint_self_intersections'].items() if v]}; stage the move, add landmarks or change the mechanism", source=i, target=j))
        if geom.get("checked") and geom["corners"][0] != geom["corners"][1] and mech == "morph":
            findings.append(core.finding("WARN", "corner-counts-differ", f"{i!r} to {j!r}: {geom['corners'][0]} corners against {geom['corners'][1]}; corners will slide along the other outline", source=i, target=j))
        rows.append({"source": i, "target": j, "how": how, "cost": {k: round(v, 4) for k, v in parts.items() if isinstance(v, float)}, "identity_carriers": carriers, "geometry": geom, "mechanism": mech})
    # parent check
    for i, j in mapped.items():
        ps, pd = S[i].get("parent"), D[j].get("parent")
        if ps is not None and str(ps) in mapped and pd is not None and mapped[str(ps)] != str(pd):
            findings.append(core.finding("WARN", "hierarchy-broken", f"{i!r} keeps its mapping but its parent {ps!r} maps to {mapped[str(ps)]!r}, not to the target's parent {pd!r}; the grouping changes during the transition", source=i))
        elif ps is not None and str(ps) not in mapped and pd is not None:
            findings.append(core.finding("WARN", "parent-unmapped", f"{i!r}'s parent {ps!r} is unmatched while the target parent {pd!r} exists", source=i))
    unmatched_s = [i for i in ids_s if i not in used_s]
    unmatched_d = [i for i in ids_d if i not in used_d]
    if unmatched_s:
        findings.append(core.finding("PASS", "leaves", f"{unmatched_s} have no counterpart and leave (or are replaced)", ids=unmatched_s))
    if unmatched_d:
        findings.append(core.finding("PASS", "enters", f"{unmatched_d} have no counterpart and enter", ids=unmatched_d))
    for s in splits:
        r = s["area_ratio_targets_to_source"]
        if r is not None and (r < 0.6 or r > 1.6):
            findings.append(core.finding("WARN", "split-area", f"{s['source']!r} splits into {s['targets']} with {r:.2f}x its area; the pieces will look larger or smaller than the whole they came from", source=s["source"]))
    for m_ in merges:
        r = m_["area_ratio_target_to_sources"]
        if r is not None and (r < 0.6 or r > 1.6):
            findings.append(core.finding("WARN", "merge-area", f"{m_['sources']} merge into {m_['target']!r} with {r:.2f}x their area", target=m_["target"]))
    return {"tool": TOOL, "status": core.overall(findings), "mode": "element-correspondence", "pairs": rows, "splits": splits, "merges": merges,
            "unmatched_source": unmatched_s, "unmatched_target": unmatched_d, "diagonal": diag, "max_cost": max_cost, "weights": WEIGHTS, "findings": findings,
            "interpretation_boundary": "A geometric proposal. Cost parts are position and size changes, shape difference, role and fill; confirm identity in mapping where it matters."}


def legacy_reference_check(spec):
    states = spec.get("states", [])
    edges = spec.get("transitions", spec.get("mappings", []))
    ids = {str(s.get("id", s) if isinstance(s, dict) else s) for s in states}
    findings = [core.finding("WARN", "not-correspondence", "states and transitions are checked only for known endpoints; this is a reference check, not element correspondence. Give source and target element lists for a real pairing")]
    pairs = []
    for e in edges:
        a, b = str(e.get("from", e.get("source", ""))), str(e.get("to", e.get("target", "")))
        if a not in ids or b not in ids:
            findings.append(core.finding("FAIL", "unknown-endpoint", f"mapping references an unknown element {a!r} or {b!r}", source=a, target=b))
        pairs.append({"source": a, "target": b})
    return {"tool": TOOL, "status": core.overall(findings), "mode": "id-reference-check", "pairs": pairs, "findings": findings}


def self_test():
    # Hungarian against a brute-force optimum
    rng = np.random.default_rng(5)
    ok = True
    from itertools import permutations
    for _ in range(25):
        n, m = int(rng.integers(2, 6)), int(rng.integers(2, 6))
        C = rng.random((n, m))
        got = sum(C[r, c] for r, c in hungarian(C))
        k = min(n, m)
        best = min((sum(C[r, c] for r, c in zip(rows, cols)) for rows in __import__("itertools").combinations(range(n), k) for cols in permutations(range(m), k)))
        ok &= abs(got - best) < 1e-9
    spec = {"source": [{"id": "dot", "role": "mark", "d": "M60 50 A10 10 0 1 1 40 50 A10 10 0 1 1 60 50 Z", "fill": "#e11d48"},
                       {"id": "bar", "role": "bar", "box": [100, 40, 80, 20], "fill": "#111111"},
                       {"id": "old", "role": "label", "box": [10, 90, 30, 8]}],
            "target": [{"id": "ball", "role": "mark", "d": "M260 150 A22 22 0 1 1 216 150 A22 22 0 1 1 260 150 Z", "fill": "#e11d48"},
                       {"id": "bar2", "role": "bar", "box": [100, 140, 80, 20], "fill": "#111111"},
                       {"id": "new", "role": "caption", "box": [300, 10, 40, 10]}]}
    r = analyze(spec)
    pm = {(p["source"], p["target"]): p for p in r["pairs"]}
    checks = {"hungarian matches brute force": bool(ok),
              "circle pairs with circle, bar with bar, by geometry": ("dot", "ball") in pm and ("bar", "bar2") in pm,
              "a mover keeping shape and colour is a move": pm[("bar", "bar2")]["mechanism"] == "move" and "colour" in pm[("bar", "bar2")]["identity_carriers"],
              "unmatched elements enter and leave": r["unmatched_source"] == ["old"] and r["unmatched_target"] == ["new"]}
    spec2 = json.loads(json.dumps(spec))
    spec2["mapping"] = [{"source": "dot", "target": ["ball", "bar2"]}, {"source": "ghost", "target": "new"}]
    r2 = analyze(spec2)
    codes = {f["code"] for f in r2["findings"]}
    checks["one-to-many is a split with an area ratio"] = bool(r2["splits"]) and "unknown-source" in codes and r2["status"] == "FAIL"
    spec3 = {"source": [{"id": "g", "role": "a", "box": [0, 0, 10, 10]}, {"id": "c", "role": "a", "box": [0, 0, 5, 5], "parent": "g"}],
             "target": [{"id": "g", "role": "a", "box": [0, 0, 10, 10]}, {"id": "c", "role": "a", "box": [0, 0, 5, 5], "parent": "other"}, {"id": "other", "role": "a", "box": [50, 50, 10, 10]}]}
    r3 = analyze(spec3)
    checks["a child whose parent is re-parented is flagged"] = any(f["code"] == "hierarchy-broken" for f in r3["findings"])
    spec4 = {"source": [{"id": "x", "role": "mark", "d": "M0 0 L10 0 L10 10 L0 10 Z", "fill": "#000000"}], "target": [{"id": "x", "role": "button", "d": "M0 0 L10 0 L10 10 L0 10 Z", "fill": "#000000"}]}
    checks["a role change is flagged and not morphed"] = any(f["code"] == "role-change" for f in analyze(spec4)["findings"])
    leg = legacy_reference_check({"states": ["a", "b"], "transitions": [{"from": "a", "to": "c"}]})
    checks["the old state-graph form is labelled a reference check"] = leg["mode"] == "id-reference-check" and leg["status"] == "FAIL"
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON file (positional form)")
    ap.add_argument("--input", dest="input_flag", help="JSON file (flag form)")
    ap.add_argument("--max-cost", type=float, help="leave pairs costlier than this unmatched (default 1.0)")
    ap.add_argument("--diagonal", type=float, help="frame diagonal in the units of the outlines (default: from the elements)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--pretty", action="store_true", help="accepted for compatibility; output is always indented")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        ip = a.input_flag or a.input
        if not ip:
            ap.error("give a JSON file or --self-test")
        spec = core.load_json(ip)
        if "source" not in spec and ("states" in spec or "transitions" in spec or "mappings" in spec):
            rep = legacy_reference_check(spec)
        else:
            require_valid(spec, "transition-pairs.schema.json")
            rep = analyze(spec, a.max_cost, a.diagonal)
        core.emit_json(rep, a.output, a.force, sources=[ip])
        return core.exit_code(rep)
    except (ValueError, OSError, KeyError, TypeError, core.PathError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
