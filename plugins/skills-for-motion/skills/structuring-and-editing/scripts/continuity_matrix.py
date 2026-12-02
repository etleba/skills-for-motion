#!/usr/bin/env python3
"""Track what each entity (character, prop, set, light, sound) is like at each beat and flag the changes the
story has not caused: a prop that moves, a pose that jumps, an object that appears from nowhere, a carrier that
drops out of a stretch it was meant to hold together, screen direction that flips without a crossed axis, or
damage and wear that heal. Changes the story allows are listed in allowed_changes; changes made on purpose are
listed in intentional_breaks with a reason, so a deliberate break is recorded rather than flagged.

Also reads the earlier states/transitions form, which only checks that each transition names known states.
Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.
"""
from __future__ import annotations

import argparse
import json

from _narrative_io import InputError, emit, exit_code, finding, load_json, main_guard, status_of, ensure_object
from _schema_check import require_valid

TOOL = "continuity_matrix"


def props(v) -> dict:
    return v if isinstance(v, dict) else {"value": v}


def analyse(spec: dict) -> dict:
    require_valid(spec, "continuity-sheet.schema.json")
    beats = spec.get("beats")
    findings: list[dict] = []
    if beats is None:
        states, edges = spec.get("states", []), spec.get("transitions", [])
        if not states:
            raise InputError("beats array is required (or states and transitions in the earlier form)")
        known = {str(x.get("id", x) if isinstance(x, dict) else x) for x in states}
        for e in edges:
            a, b = str(e.get("from", "")), str(e.get("to", ""))
            if a not in known or b not in known:
                findings.append(finding("FAIL", "unknown-beat", f"transition {a} to {b} names a beat that is not in states", "Fix the id or add the state."))
        return {"tool": TOOL, "status": status_of(findings), "mode": "legacy-structural", "findings": findings}
    ids = [b["id"] for b in beats]
    if len(set(ids)) != len(ids):
        raise InputError("beat ids repeat")
    allowed = spec.get("allowed_changes", {}) or {}
    sev = str(spec.get("unexplained_change_severity", "FAIL")).upper()
    breaks = {(b["beat"], b["entity"], b["property"]): b["reason"] for b in spec.get("intentional_breaks", [])}
    used_breaks: set = set()
    rows: list[dict] = []
    history: dict[str, list[tuple[str, object]]] = {}
    for a, b in zip(beats, beats[1:]):
        aid, bid = a["id"], b["id"]
        ae, be = a.get("entities") or {}, b.get("entities") or {}
        introduces, removes = set(b.get("introduces", [])), set(b.get("removes", []))
        for ent in sorted(set(ae) | set(be)):
            if ent not in ae:
                if ent not in introduces:
                    findings.append(finding("WARN", "entity-appears", f"{ent} appears at {bid} without a prior state", f"Add {ent} to the earlier beats it was in, or list it under introduces for {bid}.", beat=bid))
                continue
            if ent not in be:
                prev = props(ae[ent])
                if prev.get("visible") is not False and ent not in removes:
                    findings.append(finding("WARN", "entity-disappears", f"{ent} is in {aid} and gone from {bid}", f"Keep it in {bid} (hidden or off-screen), or list it under removes for {bid}.", from_beat=aid, to_beat=bid))
                continue
            av, bv = props(ae[ent]), props(be[ent])
            changes = {}
            for k in sorted(set(av) | set(bv)):
                if av.get(k) != bv.get(k):
                    changes[k] = {"from": av.get(k), "to": bv.get(k)}
                    key, token = f"{ent}.{k}", f"{av.get(k)}->{bv.get(k)}"
                    if token in set(map(str, allowed.get(key, []))):
                        continue
                    if (bid, ent, k) in breaks:
                        used_breaks.add((bid, ent, k))
                        continue
                    if sev != "PASS":
                        findings.append(finding(sev, "unexplained-change", f"{key} goes {token} between {aid} and {bid} and nothing in the story causes it",
                                                f"Show the action that changes it, add \"{token}\" to allowed_changes[\"{key}\"], or record a deliberate break for {bid}.", from_beat=aid, to_beat=bid, change=token))
            if changes:
                rows.append({"entity": ent, "from_beat": aid, "to_beat": bid, "changes": changes})
    for key in sorted(set(breaks) - used_breaks):
        findings.append(finding("WARN", "break-not-observed", f"the declared break at {key[0]} on {key[1]}.{key[2]} did not occur", "Remove the entry, or correct the beat."))
    # persistence of residue
    for key in spec.get("persistent", []):
        ent, _, prop = key.partition(".")
        seq = []
        for b in beats:
            e = (b.get("entities") or {}).get(ent)
            if e is not None:
                seq.append((b["id"], props(e).get(prop if prop else "value")))
        seen: list = []
        for bid, val in seq:
            if seen and val != seen[-1] and val in seen[:-1]:
                tok = f"{seen[-1]}->{val}"
                if tok not in set(map(str, allowed.get(key, []))) and (bid, ent, prop) not in breaks:
                    findings.append(finding("FAIL", "residue-lost", f"{key} returns to {val!r} at {bid} after changing to {seen[-1]!r}", "Damage, wear and residue stay; keep the value, or allow the reversal if the story heals it."))
            if not seen or val != seen[-1]:
                seen.append(val)
        history[key] = seq
    # carriers
    present = {b["id"]: set(b.get("carriers", [])) for b in beats}
    for c in spec.get("carriers", []):
        missing = [bid for bid in c["across"] if bid not in present]
        if missing:
            raise InputError(f"carrier {c['id']} names unknown beats: {missing}")
        gone = [bid for bid in c["across"] if c["id"] not in present[bid]]
        if gone:
            findings.append(finding("FAIL", "carrier-missing", f"carrier '{c['id']}' ({c.get('kind', '')}) is absent from {gone} but should hold {c['across'][0]} to {c['across'][-1]} together",
                                    "Keep the carrier through those beats, or shorten the stretch it is meant to hold."))
    # screen direction
    for a, b in zip(beats, beats[1:]):
        if a.get("direction") and b.get("direction") and a["direction"] != b["direction"] and not b.get("cross_axis"):
            findings.append(finding("WARN", "screen-direction-flip", f"direction goes {a['direction']} to {b['direction']} between {a['id']} and {b['id']} without a crossed axis",
                                    "Keep the direction, re-establish the geography with a neutral shot, or mark the beat cross_axis if the flip is the point."))
    # matrix for review
    keys = sorted({f"{e}.{p}" for b in beats for e, v in (b.get("entities") or {}).items() for p in props(v)})
    matrix = {k: [(props((b.get("entities") or {}).get(k.split(".")[0], {})).get(k.split(".", 1)[1]) if k.split(".")[0] in (b.get("entities") or {}) else None) for b in beats] for k in keys}
    return {"tool": TOOL, "status": status_of(findings), "beat_count": len(beats), "beats": ids, "changes": rows, "matrix": matrix,
            "deliberate_breaks": [{"beat": k[0], "entity": k[1], "property": k[2], "reason": breaks[k]} for k in sorted(used_breaks)], "findings": findings,
            "interpretation_boundary": "The sheet is only as complete as the states entered. A pass means no listed state changed without a recorded cause; it does not see what is on screen."}


def self_test() -> int:
    sheet = {"beats": [
        {"id": "b0", "direction": "left-to-right", "carriers": ["hum"], "entities": {"cup": {"location": "table", "visible": True}, "hero": {"pose": "stand", "visible": True, "scratches": 0}}},
        {"id": "b1", "direction": "left-to-right", "carriers": ["hum"], "entities": {"cup": {"location": "hand", "visible": True}, "hero": {"pose": "sit", "visible": True, "scratches": 1}}},
        {"id": "b2", "direction": "left-to-right", "carriers": ["hum"], "entities": {"cup": {"location": "hand", "visible": True}, "hero": {"pose": "sit", "visible": True, "scratches": 1}}}],
        "allowed_changes": {"cup.location": ["table->hand"], "hero.pose": ["stand->sit"], "hero.scratches": ["0->1"]},
        "carriers": [{"id": "hum", "kind": "sound", "across": ["b0", "b1", "b2"]}], "persistent": ["hero.scratches"]}
    r = analyse(sheet)
    assert r["status"] == "PASS" and len(r["changes"]) == 2, r["findings"]
    bad = json.loads(json.dumps(sheet))
    bad["beats"][2]["entities"]["cup"]["location"] = "shelf"
    bad["beats"][2]["entities"]["hero"]["scratches"] = 0
    bad["beats"][1]["carriers"] = []
    bad["beats"][2]["direction"] = "right-to-left"
    bad["allowed_changes"]["hero.scratches"] = ["0->1"]
    codes = {f["code"] for f in analyse(bad)["findings"]}
    assert {"unexplained-change", "carrier-missing", "screen-direction-flip", "residue-lost"} <= codes, codes
    deliberate = json.loads(json.dumps(bad))
    deliberate["intentional_breaks"] = [{"beat": "b2", "entity": "cup", "property": "location", "reason": "the cut jumps a minute"}, {"beat": "b2", "entity": "hero", "property": "scratches", "reason": "dream"}]
    d = analyse(deliberate)
    assert not [f for f in d["findings"] if f["code"] in ("unexplained-change", "residue-lost")] and len(d["deliberate_breaks"]) == 2, d["findings"]
    gone = analyse({"beats": [{"id": "x", "entities": {"lamp": {"on": True}}}, {"id": "y", "entities": {}}]})
    assert "entity-disappears" in {f["code"] for f in gone["findings"]}
    legacy = analyse({"states": ["a", "b"], "transitions": [{"from": "a", "to": "z"}]})
    assert legacy["status"] == "FAIL" and legacy["mode"] == "legacy-structural"
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["allowed changes", "unexplained change", "carrier gap", "screen direction", "residue healed", "recorded breaks", "disappearance", "earlier states form"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="continuity sheet JSON (assets/continuity-sheet.schema.json)")
    ap.add_argument("--input", dest="input_flag", help="same as the positional input")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    src = a.input_flag or a.input
    if not src:
        ap.error("provide INPUT or --input, or --self-test")

    def run() -> int:
        rep = analyse(ensure_object(load_json(src)))
        emit(rep, a.output, a.force, [src])
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
