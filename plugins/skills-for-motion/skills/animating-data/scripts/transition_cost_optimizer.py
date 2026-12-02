#!/usr/bin/env python3
"""Partition the properties that change in a data transition into stages.

Input (assets/transition-cost.schema.json): the properties that may change, and for every item
(mark) its "from" and "to" values. Each property's change is normalised so properties in different
units can be compared: by the declared property_scale, otherwise by that property's largest
absolute change across items (a non-numeric change counts 1). Then:

  * properties listed in "separate" (an axis domain, a chart-type switch) get a stage of their own;
  * the rest are grouped when their per-item change vectors point the same way (cosine similarity
    >= --similarity, default 0.8): x and width that move together in a relayout are one visual
    change, while colour changing on other items is another;
  * a group holds at most max_properties_per_stage properties;
  * stages run in "order_hint" order where given, otherwise smallest total change first, so the
    largest change plays last and alone instead of being masked by smaller ones.

It reports, per stage, the properties, how many items change, the largest number of properties
changing on one item at once, and the normalised cost; and the correspondence problems that make
staging meaningless: duplicate item ids and items missing a from or to state.

Usage:
  transition_cost_optimizer.py SPEC.json [--similarity 0.8] [--output R.json] [--force]
  transition_cost_optimizer.py --self-test
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _data_io import emit_json, finding, overall, run_cli  # noqa: E402
from _schema_check import require_valid  # noqa: E402


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def change_vectors(props, items, scales):
    raw = {p: [] for p in props}
    for it in items:
        a, b = it.get("from", {}), it.get("to", {})
        for p in props:
            av, bv = a.get(p), b.get(p)
            if _num(av) and _num(bv):
                raw[p].append(abs(float(bv) - float(av)))
            else:
                raw[p].append(0.0 if av == bv else None)
    vec = {}
    for p in props:
        numeric = [x for x in raw[p] if x is not None]
        scale = float(scales.get(p) or (max(numeric) if numeric else 1.0)) or 1.0
        vec[p] = [1.0 if x is None else x / scale for x in raw[p]]
    return vec


def _cos(u, v):
    nu, nv = math.sqrt(sum(x * x for x in u)), math.sqrt(sum(x * x for x in v))
    if nu == 0 or nv == 0:
        return 0.0
    return sum(x * y for x, y in zip(u, v)) / (nu * nv)


def solve(d, similarity=0.8):
    props = list(d["properties"])
    items = d["items"]
    max_per = int(d.get("max_properties_per_stage", 2))
    findings = []
    ids = [str(x["id"]) for x in items]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        findings.append(finding("FAIL", "duplicate-id", f"items share ids {dupes}; correspondence is ambiguous"))
    missing = [str(x["id"]) for x in items if not x.get("from") or not x.get("to")]
    if missing:
        findings.append(finding("WARN", "missing-endpoint-state",
                                f"{missing} lack a from or to state: they are entrances or exits, which stage on their "
                                "own, not property changes"))
    vec = change_vectors(props, [x for x in items if x.get("from") and x.get("to")], d.get("property_scale", {}))
    still = [p for p in props if not any(vec[p])]
    active = [p for p in props if p not in still]
    separate = [p for p in d.get("separate", []) if p in active]
    groups = [[p] for p in separate]
    pool = [p for p in active if p not in separate]
    pool.sort(key=lambda p: -sum(vec[p]))
    while pool:
        seed = pool.pop(0)
        group = [seed]
        for p in list(pool):
            if len(group) >= max_per:
                break
            if all(_cos(vec[p], vec[q]) >= similarity for q in group):
                group.append(p)
                pool.remove(p)
        groups.append(group)
    hint = d.get("order_hint", [])
    rank = {p: i for i, p in enumerate(hint)}

    def key(g):
        hinted = [rank[p] for p in g if p in rank]
        return (min(hinted) if hinted else len(hint), sum(sum(vec[p]) for p in g))
    groups.sort(key=key)
    stages = []
    for g in groups:
        per_item = [sum(1 for p in g if vec[p][i] > 0) for i in range(len(next(iter(vec.values()), [])))]
        stages.append({"properties": g, "change_cost": round(sum(sum(vec[p]) for p in g), 6),
                       "items_changing": sum(1 for n in per_item if n), "max_simultaneous_per_item": max(per_item or [0])})
    return {"tool": "transition_cost_optimizer", "status": overall(findings), "stages": stages,
            "unchanged_properties": still, "similarity": similarity,
            "total_normalised_change": round(sum(s["change_cost"] for s in stages), 6),
            "correspondence_issues": findings, "findings": findings}


def checked_input(spec):
    require_valid(spec, "transition-cost.schema.json")
    return spec


def _self_test():
    spec = checked_input({"properties": ["x", "width", "fill", "y_domain", "opacity"], "max_properties_per_stage": 2,
                          "separate": ["y_domain"],
                          "items": [{"id": "a", "from": {"x": 0, "width": 40, "fill": "#111", "y_domain": 50, "opacity": 1},
                                     "to": {"x": 120, "width": 30, "fill": "#111", "y_domain": 80, "opacity": 1}},
                                    {"id": "b", "from": {"x": 50, "width": 40, "fill": "#111", "y_domain": 50, "opacity": 1},
                                     "to": {"x": 50, "width": 40, "fill": "#e33", "y_domain": 80, "opacity": 1}},
                                    {"id": "c", "from": {"x": 100, "width": 40, "fill": "#111", "y_domain": 50, "opacity": 1},
                                     "to": {"x": 10, "width": 33, "fill": "#e33", "y_domain": 80, "opacity": 1}}]})
    r = solve(spec)
    groups = [s["properties"] for s in r["stages"]]
    assert ["y_domain"] in groups, groups
    assert sorted(next(g for g in groups if "x" in g)) == ["width", "x"], groups  # move together on a and c
    assert ["fill"] in groups and r["unchanged_properties"] == ["opacity"]
    # units do not decide: scaling x by 1000 must not change the grouping
    big = json.loads(json.dumps(spec))
    for it in big["items"]:
        for side in ("from", "to"):
            it[side]["x"] *= 1000
    assert [s["properties"] for s in solve(big)["stages"]] == groups
    hinted = solve({**spec, "order_hint": ["y_domain", "x"]})
    assert hinted["stages"][0]["properties"] == ["y_domain"]
    try:
        checked_input({"properties": [], "items": []})
        raise AssertionError("the schema must refuse an empty property list")
    except ValueError:
        pass
    return {"tool": "transition_cost_optimizer", "status": "PASS",
            "checked": ["separate stage", "co-change grouping", "unit independence", "order hint", "unchanged",
                        "schema check"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON matching assets/transition-cost.schema.json")
    ap.add_argument("--similarity", type=float, default=0.8, help="cosine similarity needed to share a stage")
    ap.add_argument("--output", help="also write the report here")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        emit_json(_self_test())
        return 0
    if not a.input:
        ap.error("give an input JSON or --self-test")
    spec = checked_input(json.loads(Path(a.input).read_text(encoding="utf-8-sig")))
    report = solve(spec, a.similarity)
    emit_json(report, a.output, a.force, [a.input])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    run_cli(main)
