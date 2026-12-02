#!/usr/bin/env python3
"""Join data snapshots by a typed key and classify how every entity changes.

Before a chart can animate one state into the next, each mark must be the same entity in both.
This tool answers that from the data, for two or more snapshots in order:

  * keys are typed: 1 and "1" are refused as one key, duplicate keys, missing or empty keys and a
    key list given as a string are input errors (an accidental many-to-many join shows up here
    as duplicates);
  * each snapshot is compared with the PREVIOUS one: persist, enter, exit, and re-entry (a key that
    left and came back, which may be a different entity reusing the key);
  * declared mappings turn exits and entrances into renames, merges and splits, and are checked
    against the keys that exist;
  * for persisting keys every compared field is diffed (old, new, numeric delta, and the delta as a
    share of the largest change in that field, with the keys listed largest change first: a
    diagnostic order, not a staging rule); a change in an identity field (a category, unit or
    definition the entity is defined by) is a reclassification, and a persisting key whose every
    compared field changed is flagged as possible replacement;
  * the object-constancy ratio (persisting / all keys) per transition, and the key sets against
    the first snapshot (common keys, union, added and removed since the first).

Input JSON:
  {"key": "id" | ["region", "year"],
   "snapshots": [{"id": "2023", "rows": [{"id": "a", "value": 3, "category": "x"}, ...]}, ...],
   "compare": ["value"], "identity_fields": ["category"], "tolerance": 0,
   "mapping": [{"kind": "rename", "source": "a", "target": "a2", "between": ["2023", "2024"]},
               {"kind": "merge", "sources": ["n", "s"], "target": "ns"},
               {"kind": "split", "source": "w", "targets": ["w1", "w2"]}]}
"before"/"after" objects with "rows" may replace "snapshots"; a snapshot may give "keys" instead of rows.
A chart-transition spec (assets/chart-transition.schema.json) is accepted as it stands: its chart.key
(or a line chart's series and x) is the key and its mapping is the mapping.

Usage: data_join.py INPUT.json [--output REPORT.json] [--force]  |  data_join.py --self-test
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _chart_model import canonical_key  # noqa: E402
from _data_io import emit_json, finding, load_json, overall, run_cli  # noqa: E402


def _snapshots(spec):
    if "snapshots" in spec:
        snaps = spec["snapshots"]
    elif "before" in spec and "after" in spec:
        snaps = [{"id": spec["before"].get("label", "before"), **spec["before"]},
                 {"id": spec["after"].get("label", "after"), **spec["after"]}]
    else:
        raise ValueError("give snapshots, or before and after")
    if not isinstance(snaps, list) or len(snaps) < 2:
        raise ValueError("at least two snapshots are needed")
    return snaps


def index(snapshot, fields, types, findings):
    sid = str(snapshot.get("id"))
    if "keys" in snapshot and "rows" not in snapshot:
        keys = snapshot["keys"]
        if isinstance(keys, str) or not isinstance(keys, list):
            raise ValueError(f"snapshot {sid}: keys must be an array, not {type(keys).__name__}")
        rows = [{fields[0]: k} for k in keys]
    else:
        rows = snapshot.get("rows")
        if not isinstance(rows, list):
            raise ValueError(f"snapshot {sid}: rows must be an array")
    out, dupes = {}, {}
    for i, row in enumerate(rows):
        parts = []
        for f in fields:
            if f not in row:
                raise ValueError(f"snapshot {sid} row {i} has no key field {f!r}")
            text, kind = canonical_key(row[f], f)
            seen = types.setdefault((f, text), (kind, sid))
            if seen[0] != kind:
                raise ValueError(f"key {text!r} in {f!r} is a {kind} in snapshot {sid} but a {seen[0]} in snapshot "
                                 f"{seen[1]}; make the key type consistent before joining")
            parts.append(text)
        key = "|".join(parts)
        if key in out:
            dupes[key] = dupes.get(key, 1) + 1
        out[key] = row
    for key, n in dupes.items():
        findings.append(finding("FAIL", "duplicate-key",
                                f"snapshot {sid}: key {key!r} appears {n} times; deduplicate or aggregate before "
                                "joining (a many-to-many join creates marks that look like a motion bug)",
                                snapshot=sid, key=key))
    return out


def _mapping_for(mapping, a_id, b_id):
    for m in mapping:
        between = m.get("between")
        if between is None or [str(x) for x in between] == [a_id, b_id]:
            yield m


def _key_fields(spec):
    """The key: the spec's own, else the one a chart-transition spec declares (a line chart's points are keyed
    by series and x), else "id"."""
    if "key" in spec:
        fields = spec["key"]
    else:
        chart = spec.get("chart") or {}
        if chart.get("key"):
            fields = chart["key"]
        elif chart.get("type") == "line" and chart.get("series") and (chart.get("x") or {}).get("field"):
            fields = [chart["series"], chart["x"]["field"]]
        else:
            fields = "id"
    return fields if isinstance(fields, list) else [fields]


def join(spec):
    fields = _key_fields(spec)
    findings, types = [], {}
    snaps = _snapshots(spec)
    ids = [str(s.get("id", i)) for i, s in enumerate(snaps)]
    if len(set(ids)) != len(ids):
        raise ValueError("snapshot ids must be unique")
    indexed = [index(s, fields, types, findings) for s in snaps]
    compare = spec.get("compare")
    identity = set(spec.get("identity_fields", []))
    tol = float(spec.get("tolerance", 0.0))
    mapping = spec.get("mapping", [])
    seen_ever = set(indexed[0])
    transitions = []
    for t, (a, b) in enumerate(zip(indexed, indexed[1:])):
        a_id, b_id = ids[t], ids[t + 1]
        ka, kb = set(a), set(b)
        persist, exits, enters = sorted(ka & kb), sorted(ka - kb), sorted(kb - ka)
        renames, merges, splits = [], [], []
        for m in _mapping_for(mapping, a_id, b_id):
            kind = m.get("kind")
            if kind == "rename":
                src, dst = str(m["source"]), str(m["target"])
                if src not in exits or dst not in enters:
                    findings.append(finding("FAIL", "bad-mapping", f"{a_id}->{b_id}: rename {src}->{dst} must join a key "
                                            "that leaves to one that arrives", mapping=m))
                    continue
                exits.remove(src)
                enters.remove(dst)
                renames.append({"source": src, "target": dst})
            elif kind == "merge":
                srcs, dst = [str(x) for x in m["sources"]], str(m["target"])
                bad = [s for s in srcs if s not in ka] + ([dst] if dst not in kb else [])
                if bad or len(srcs) < 2:
                    findings.append(finding("FAIL", "bad-mapping", f"{a_id}->{b_id}: merge {srcs}->{dst} names keys that "
                                            f"do not exist on the right side: {bad}", mapping=m))
                    continue
                exits = [k for k in exits if k not in srcs]
                enters = [k for k in enters if k != dst]
                merges.append({"sources": srcs, "target": dst})
            elif kind == "split":
                src, dsts = str(m["source"]), [str(x) for x in m["targets"]]
                bad = ([src] if src not in ka else []) + [d for d in dsts if d not in kb]
                if bad or len(dsts) < 2:
                    findings.append(finding("FAIL", "bad-mapping", f"{a_id}->{b_id}: split {src}->{dsts} names keys that "
                                            f"do not exist on the right side: {bad}", mapping=m))
                    continue
                exits = [k for k in exits if k != src]
                enters = [k for k in enters if k not in dsts]
                splits.append({"source": src, "targets": dsts})
            else:
                raise ValueError(f"mapping kind must be rename, merge or split, got {kind!r}")
        claimed = [s for mg in merges for s in mg["sources"]] + [sp["source"] for sp in splits]
        if len(claimed) != len(set(claimed)):
            findings.append(finding("FAIL", "overlapping-mapping", f"{a_id}->{b_id}: a key is both merged and split, "
                                    "or merged twice; one entity can only go one way"))
        reentered = sorted(k for k in enters if k in seen_ever)
        for k in reentered:
            findings.append(finding("WARN", "key-reentered",
                                    f"{b_id}: {k!r} left earlier and is back; a reused key is not proof it is the same "
                                    "entity. Confirm it, or give the newcomer a new key", key=k))
        changed, reclassified, replaced = {}, [], []
        for k in persist:
            ra, rb = a[k], b[k]
            names = compare or sorted((set(ra) | set(rb)) - set(fields))
            diffs = {}
            for f in names:
                va, vb = ra.get(f), rb.get(f)
                num = isinstance(va, (int, float)) and isinstance(vb, (int, float)) and not isinstance(va, bool) \
                    and not isinstance(vb, bool)
                if num and abs(vb - va) <= tol:
                    continue
                if va != vb:
                    diffs[f] = {"before": va, "after": vb}
                    if num:
                        diffs[f]["delta"] = vb - va
            if diffs:
                changed[k] = diffs
            if identity & set(diffs):
                reclassified.append({"key": k, "fields": sorted(identity & set(diffs))})
            if names and len(diffs) == len(names) and len(names) > 1:
                replaced.append(k)
        for r in reclassified:
            findings.append(finding("WARN", "reclassified",
                                    f"{a_id}->{b_id}: {r['key']} changed {r['fields']}, which define what it is; show a "
                                    "reclassification (labelled), not a smooth move, and do not keep its old colour",
                                    key=r["key"]))
        for k in replaced:
            findings.append(finding("WARN", "possible-replacement",
                                    f"{a_id}->{b_id}: every compared field of {k} changed; check the key still names "
                                    "the same entity before animating it as one", key=k))
        # each numeric change as a share of the largest change in that field, and the keys in order of their largest share
        biggest = {}
        for diffs in changed.values():
            for f, d in diffs.items():
                if "delta" in d:
                    biggest[f] = max(biggest.get(f, 0.0), abs(d["delta"]))
        for diffs in changed.values():
            for f, d in diffs.items():
                if "delta" in d and biggest[f] > 0:
                    d["normalised"] = round(abs(d["delta"]) / biggest[f], 6)
        change_order = sorted(sorted(changed), key=lambda k: -max((d.get("normalised", 0.0) for d in changed[k].values()), default=0.0))
        union = ka | kb
        transitions.append({"from": a_id, "to": b_id, "persist": persist, "enter": sorted(enters), "exit": sorted(exits),
                            "reentered": reentered, "renames": renames, "merges": merges, "splits": splits,
                            "changed": changed, "change_order": change_order, "unchanged": sorted(set(persist) - set(changed)),
                            "object_constancy": round(len(persist) / len(union), 6) if union else 1.0})
        seen_ever |= kb
    first = set(indexed[0])
    sets = [{"id": i, "persisting_vs_first": sorted(first & set(s)), "added_vs_first": sorted(set(s) - first),
             "removed_vs_first": sorted(first - set(s))} for i, s in zip(ids, indexed)]
    common = set.intersection(*(set(s) for s in indexed))
    union = set.union(*(set(s) for s in indexed))
    return {"tool": "data_join", "status": overall(findings), "key": fields, "snapshots": ids,
            "transitions": transitions, "versus_first": sets, "common_keys": sorted(common),
            "union_keys": sorted(union), "findings": findings}


def _self_test():
    spec = {"key": "id", "identity_fields": ["category"],
            "snapshots": [{"id": "s1", "rows": [{"id": "a", "v": 1, "category": "x"}, {"id": "b", "v": 2, "category": "x"},
                                                {"id": "c", "v": 5, "category": "y"}]},
                          {"id": "s2", "rows": [{"id": "a", "v": 3, "category": "x"}, {"id": "b", "v": 2, "category": "z"},
                                                {"id": "d", "v": 1, "category": "y"}]},
                          {"id": "s3", "rows": [{"id": "a", "v": 3, "category": "x"}, {"id": "c", "v": 9, "category": "y"}]}],
            "mapping": [{"kind": "rename", "source": "c", "target": "d", "between": ["s1", "s2"]}]}
    r = join(spec)
    t1, t2 = r["transitions"]
    assert t1["persist"] == ["a", "b"] and t1["renames"] == [{"source": "c", "target": "d"}] and not t1["exit"]
    assert t1["changed"]["a"]["v"]["delta"] == 2 and t1["object_constancy"] == 0.5
    assert t1["changed"]["a"]["v"]["normalised"] == 1.0
    ordered = join({"before": {"rows": [{"id": "p", "v": 10}, {"id": "q", "v": 10}, {"id": "r", "v": 10}]},
                    "after": {"rows": [{"id": "p", "v": 12}, {"id": "q", "v": 18}, {"id": "r", "v": 10}]}})["transitions"][0]
    assert ordered["change_order"] == ["q", "p"] and ordered["changed"]["p"]["v"]["normalised"] == 0.25 and ordered["unchanged"] == ["r"]
    # a chart-transition spec is joined by its own key, a line chart by series and x
    cs = join({"chart": {"type": "bar", "key": "city", "y": {"field": "n"}},
               "before": {"rows": [{"city": "a", "n": 1}]}, "after": {"rows": [{"city": "a", "n": 2}, {"city": "b", "n": 1}]}})
    assert cs["key"] == ["city"] and cs["transitions"][0]["enter"] == ["b"]
    ls = join({"chart": {"type": "line", "series": "s", "x": {"field": "t"}, "y": {"field": "v"}},
               "before": {"rows": [{"s": "m", "t": 1, "v": 1}, {"s": "m", "t": 2, "v": 2}]},
               "after": {"rows": [{"s": "m", "t": 1, "v": 1}, {"s": "m", "t": 3, "v": 4}]}})
    assert ls["key"] == ["s", "t"] and ls["transitions"][0]["exit"] == ["m|2"] and ls["transitions"][0]["enter"] == ["m|3"]
    assert t2["reentered"] == ["c"] and t2["exit"] == ["b", "d"]
    codes = {f["code"] for f in r["findings"]}
    assert {"key-reentered", "reclassified"} <= codes and r["status"] == "WARN"
    assert r["versus_first"][2]["removed_vs_first"] == ["b"] and r["common_keys"] == ["a"]
    # the plain key-list form (snapshots that carry only their keys) still works and a string key list is refused
    old = join({"snapshots": [{"id": "A", "keys": ["x", "y", "z"]}, {"id": "B", "keys": ["y", "z", "w"]}]})
    assert old["transitions"][0]["enter"] == ["w"] and old["transitions"][0]["exit"] == ["x"]
    for bad in ({"snapshots": [{"id": "A", "keys": "xyz"}, {"id": "B", "keys": ["x"]}]},
                {"snapshots": [{"id": "A", "rows": [{"id": 1}]}, {"id": "B", "rows": [{"id": "1"}]}]}):
        try:
            join(bad)
            raise AssertionError("accepted a malformed key")
        except ValueError:
            pass
    dup = join({"snapshots": [{"id": "A", "rows": [{"id": "x"}, {"id": "x"}]}, {"id": "B", "rows": [{"id": "x"}]}]})
    assert dup["status"] != "PASS" and dup["findings"][0]["code"] == "duplicate-key"
    composite = join({"key": ["region", "year"], "before": {"rows": [{"region": "N", "year": 2023, "v": 1}]},
                      "after": {"rows": [{"region": "N", "year": 2023, "v": 2}, {"region": "N", "year": 2024, "v": 3}]}})
    assert composite["transitions"][0]["persist"] == ["N|2023"] and composite["transitions"][0]["enter"] == ["N|2024"]
    merged = join({"snapshots": [{"id": "A", "rows": [{"id": "n"}, {"id": "s"}]}, {"id": "B", "rows": [{"id": "ns"}]}],
                   "mapping": [{"kind": "merge", "sources": ["n", "s"], "target": "ns"}]})
    assert merged["transitions"][0]["merges"] and not merged["transitions"][0]["exit"]
    return {"tool": "data_join", "status": "PASS",
            "checked": ["previous-snapshot comparison", "rename", "re-entry", "reclassification", "deltas", "constancy",
                        "versus first", "normalised change and order", "plain key lists", "string key list refused", "1 vs '1' refused", "duplicates",
                        "composite keys", "merge"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?", help="snapshots JSON")
    parser.add_argument("--input", dest="input_flag", help="the same, as a flag")
    parser.add_argument("--output", help="also write the report here")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    source = args.input or args.input_flag
    if not source:
        parser.error("give an input JSON or --self-test")
    report = join(load_json(source))
    emit_json(report, args.output, args.force, [source])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    run_cli(main)
