#!/usr/bin/env python3
"""Analyse the shape of a sequence of beats: shot-length rhythm and tension progression, setup and payoff
spacing, whether a visual grammar was established before it is broken (and what follows the break), whether a
repeated action changes one consequential feature each time, whether a callback returns in a changed context,
and whether a tonal drift builds gradually and is noticed where intended.

Input: {"beats": [...]} where each beat has a duration in seconds and any of: id, kind, tension, grammar (a
word, or a dict of dimensions such as camera, palette, rhythm), sets_up / pays_off (tags), consequence, action,
variant (dict of features), magnitude, motif, context, explained, drift {"cue": 0-1, "register": 0-1}. Sections
appear when their fields are present. Parameters (min_establish, max_returns, notice_threshold, drift_max_step,
intended_notice, plateau_fraction) are the caller's; the defaults only decide what is flagged. Exit 0 for PASS or
WARN, 1 for FAIL, 2 for unusable input; JSON on stdout, also written with --output (not over an existing file
without --force).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys

from _narrative_io import InputError, emit, exit_code, finding, load_json, main_guard, number, status_of, ensure_object

TOOL = "editorial_rhythm_lab"


def dims(g) -> dict:
    if g is None:
        return {}
    return dict(g) if isinstance(g, dict) else {"grammar": g}


def analyse(spec: dict) -> dict:
    beats = spec.get("beats")
    if not isinstance(beats, list) or not beats:
        raise InputError("beats must be a non-empty array")
    P = {"min_establish": int(spec.get("min_establish", 3)), "max_returns": int(spec.get("max_returns", 4)),
         "notice_threshold": float(spec.get("notice_threshold", 0.5)), "drift_max_step": float(spec.get("drift_max_step", 0.25)),
         "plateau_fraction": float(spec.get("plateau_fraction", 0.6))}
    findings: list[dict] = []
    rows, t, setups, payoff, unpaid = [], 0.0, {}, [], []
    for i, b in enumerate(beats):
        if not isinstance(b, dict) or "duration" not in b:
            raise InputError(f"beats[{i}] needs a duration in seconds")
        dur = number(b["duration"], f"beats[{i}].duration", 0)
        if dur <= 0:
            raise InputError(f"beats[{i}].duration must be positive")
        start, end = t, t + dur
        t = end
        row = {"id": str(b.get("id", i)), "start": start, "end": end, "duration": dur, "tension": float(b.get("tension", 0)), "grammar": b.get("grammar"), "kind": b.get("kind", "beat")}
        rows.append(row)
        for tag in b.get("sets_up", []) or []:
            setups[str(tag)] = row
        for tag in b.get("pays_off", []) or []:
            if str(tag) in setups:
                payoff.append({"tag": str(tag), "setup": setups[str(tag)]["id"], "payoff": row["id"], "elapsed": start - setups[str(tag)]["end"]})
            else:
                findings.append(finding("WARN", "payoff-without-setup", f"{row['id']} pays off '{tag}', which nothing sets up", "Plant it earlier or drop the payoff."))
    paid = {p["tag"] for p in payoff}
    for tag, row in setups.items():
        if tag not in paid:
            unpaid.append({"tag": tag, "setup": row["id"]})
            findings.append(finding("WARN", "setup-unpaid", f"'{tag}' is set up at {row['id']} and never paid off", "Pay it off, or remove the setup."))
    ds = [r["duration"] for r in rows]
    mean = statistics.fmean(ds)
    out = {"tool": TOOL, "duration": t, "beats": rows, "shot_duration_mean": mean, "shot_duration_cv": statistics.pstdev(ds) / mean if len(ds) > 1 and mean else 0,
           "tension_changes": [b["tension"] - a["tension"] for a, b in zip(rows, rows[1:])], "setup_payoff": payoff, "unpaid_setups": unpaid}
    # tension shape
    tens = [r["tension"] for r in rows]
    if any(tens):
        lo, hi = min(tens), max(tens)
        peaks = [rows[i]["id"] for i in range(len(rows)) if tens[i] == hi]
        out["tension"] = {"peak": hi, "peak_beats": peaks, "largest_step": max((abs(x) for x in out["tension_changes"]), default=0)}
        if hi > lo and len(rows) >= 4:
            near = sum(1 for v in tens if v >= hi - 0.1 * (hi - lo)) / len(tens)
            out["tension"]["share_near_peak"] = round(near, 3)
            if near > P["plateau_fraction"]:
                findings.append(finding("WARN", "everything-intense", f"{near:.0%} of the beats sit within 10% of the peak tension", "Lower the intensity of the beats around the peak so it has something to rise from."))
            last_peak_idx = max(i for i, v in enumerate(tens) if v == hi)
            if last_peak_idx < len(tens) - 1 and min(tens[last_peak_idx + 1:]) >= hi:
                findings.append(finding("WARN", "no-release", "tension never drops after its peak", "Give the peak an aftermath or a release."))
    # grammar establishment and break
    g = [dims(b.get("grammar")) for b in beats]
    if any(g):
        breaks = []
        for i in range(1, len(beats)):
            changed = sorted(k for k in set(g[i - 1]) | set(g[i]) if g[i - 1].get(k) != g[i].get(k))
            if not changed:
                continue
            run = 1
            while i - 1 - run >= 0 and all(g[i - 1 - run].get(k) == g[i - 1].get(k) for k in changed):
                run += 1
            run_s = sum(rows[j]["duration"] for j in range(i - run, i))
            before = {k: g[i - 1].get(k) for k in changed}
            after = "unsettled"
            later = [g[j] for j in range(i + 1, len(beats))]
            if any(all(x.get(k) == before[k] for k in changed) for x in later):
                after = "restored"
            else:
                stay = 0
                for x in [g[i]] + later:
                    if all(x.get(k) == g[i].get(k) for k in changed):
                        stay += 1
                    else:
                        break
                if stay >= max(1, min(P["min_establish"], len(beats) - i)):
                    after = "new grammar"
            cons = beats[i].get("consequence") or (beats[i + 1].get("consequence") if i + 1 < len(beats) else None)
            br = {"from": rows[i - 1]["id"], "to": rows[i]["id"], "at": rows[i]["start"], "dimensions_changed": changed, "established_beats": run, "established_s": round(run_s, 3), "afterwards": after, "has_consequence": bool(cons)}
            breaks.append(br)
            if run < P["min_establish"]:
                findings.append(finding("WARN", "break-before-rule", f"at {rows[i]['id']}: the rule was shown for {run} beat(s) before it breaks, fewer than {P['min_establish']}", "Show the grammar longer, or let the break be a first setting rather than a violation."))
            if len(changed) > 1:
                findings.append(finding("WARN", "many-dimensions-break", f"at {rows[i]['id']}: {len(changed)} dimensions change at once ({', '.join(changed)})", "Break one dimension so the audience can tell what changed."))
            if after == "restored" and not cons:
                findings.append(finding("WARN", "restore-without-consequence", f"at {rows[i]['id']}: the grammar returns afterwards but the break leaves no consequence", "Let the break cost something, or keep the new state."))
        out["grammar_breaks"] = [{"from": b["from"], "to": b["to"], "at": b["at"]} for b in breaks]
        out["grammar_analysis"] = breaks
    else:
        out["grammar_breaks"] = []
    # repetition with change
    by_action: dict[str, list[int]] = {}
    for i, b in enumerate(beats):
        if b.get("action"):
            by_action.setdefault(str(b["action"]), []).append(i)
    if by_action:
        rep = {}
        for act, idxs in by_action.items():
            steps, mags = [], []
            for a, c in zip(idxs, idxs[1:]):
                va, vc = beats[a].get("variant") or {}, beats[c].get("variant") or {}
                ch = sorted(k for k in set(va) | set(vc) if va.get(k) != vc.get(k))
                steps.append({"from": rows[a]["id"], "to": rows[c]["id"], "features_changed": ch})
                if not ch:
                    findings.append(finding("WARN", "identical-repeat", f"'{act}' returns at {rows[c]['id']} unchanged", "Change one consequential feature (effort, disguise, damage, residue, response), or cut the repeat."))
                elif len(ch) > 1:
                    findings.append(finding("WARN", "several-features-change", f"'{act}' at {rows[c]['id']} changes {len(ch)} features ({', '.join(ch)})", "Change one so the audience can compare attempts and expect the next."))
            for i in idxs:
                if beats[i].get("magnitude") is not None:
                    mags.append(float(beats[i]["magnitude"]))
            pattern = None
            if len(mags) >= 2:
                inc = all(y > x for x, y in zip(mags, mags[1:]))
                dec = all(y < x for x, y in zip(mags, mags[1:]))
                pattern = "escalating" if inc else "reversing" if dec else "mixed"
            if len(idxs) > P["max_returns"]:
                findings.append(finding("WARN", "repetition-wearing", f"'{act}' occurs {len(idxs)} times, over the authored {P['max_returns']}", "Stop, reverse or break the pattern before it loses its effect."))
            rep[act] = {"occurrences": len(idxs), "beats": [rows[i]["id"] for i in idxs], "steps": steps, "magnitude_pattern": pattern}
        out["repetition"] = rep
    # callbacks
    by_motif: dict[str, list[int]] = {}
    for i, b in enumerate(beats):
        if b.get("motif"):
            by_motif.setdefault(str(b["motif"]), []).append(i)
    if by_motif:
        cb = {}
        for m, idxs in by_motif.items():
            items = []
            for a, c in zip(idxs, idxs[1:]):
                same = (beats[a].get("context") == beats[c].get("context"))
                items.append({"from": rows[a]["id"], "to": rows[c]["id"], "gap_s": round(rows[c]["start"] - rows[a]["end"], 3), "context_changed": not same})
                if same:
                    findings.append(finding("WARN", "callback-unchanged", f"motif '{m}' returns at {rows[c]['id']} in the same context", "A callback changes the relationship, consequence or reading; otherwise it is plain repetition."))
                if beats[c].get("explained"):
                    findings.append(finding("WARN", "callback-explained", f"motif '{m}' at {rows[c]['id']} is explained with text", "Let the audience notice it; explanation spends the recognition."))
            if len(idxs) == 1:
                findings.append(finding("WARN", "motif-never-returns", f"motif '{m}' appears once at {rows[idxs[0]]['id']}", "Return it in a changed context, or remove the plant."))
            cb[m] = {"appearances": [rows[i]["id"] for i in idxs], "returns": items}
        out["callbacks"] = cb
    # tonal drift
    drift_idx = [i for i, b in enumerate(beats) if isinstance(b.get("drift"), dict)]
    if drift_idx:
        disc = [(i, float(beats[i]["drift"].get("cue", 0)) - float(beats[i]["drift"].get("register", 0))) for i in drift_idx]
        noticed = next((rows[i]["id"] for i, d in disc if d >= P["notice_threshold"]), None)
        steps = [(rows[b[0]]["id"], round(b[1] - a[1], 4)) for a, b in zip(disc, disc[1:])]
        out["drift"] = {"discrepancy": [{"beat": rows[i]["id"], "value": round(d, 4)} for i, d in disc], "first_noticed_at": noticed, "notice_threshold": P["notice_threshold"], "largest_step": max((abs(s) for _, s in steps), default=0)}
        for bid, s in steps:
            if abs(s) > P["drift_max_step"]:
                findings.append(finding("WARN", "drift-abrupt", f"the discrepancy jumps {s:+.2f} at {bid}", "That reads as a break. Spread the change over more beats, or call it a break."))
        if noticed is None:
            findings.append(finding("WARN", "drift-never-noticed", "the discrepancy never reaches the notice threshold", "Raise the cue strength or lengthen the drift."))
        want = spec.get("intended_notice")
        if want and noticed and noticed != want:
            ids = [r["id"] for r in rows]
            findings.append(finding("WARN", "drift-noticed-elsewhere", f"the discrepancy is first noticeable at {noticed}, intended at {want}", "Slow or quicken the build" + (" (it shows early)" if ids.index(noticed) < ids.index(want) else " (it shows late)") + "."))
        mono = all(y[1] >= x[1] - 1e-9 for x, y in zip(disc, disc[1:]))
        out["drift"]["monotonic"] = mono
    out["parameters"] = P
    out["findings"] = findings
    out["status"] = status_of(findings)
    out["interpretation_boundary"] = "These are structural counts over authored fields. Whether a grammar break lands, a callback is noticed or a drift unsettles is judged by watching the sequence at speed."
    return out


def self_test() -> int:
    d = [{"id": "a", "duration": 1, "tension": 1, "grammar": "grid", "sets_up": ["x"]}, {"id": "b", "duration": 2, "tension": 3, "grammar": "break", "pays_off": ["x"]}]
    r = analyse({"beats": d})
    assert r["duration"] == 3 and len(r["grammar_breaks"]) == 1 and r["setup_payoff"][0]["tag"] == "x" and r["setup_payoff"][0]["elapsed"] == 0
    g = {"beats": [{"id": f"g{i}", "duration": 1, "grammar": {"camera": "static", "palette": "mono"}} for i in range(4)] +
         [{"id": "brk", "duration": 1, "grammar": {"camera": "move", "palette": "colour"}}, {"id": "after", "duration": 1, "grammar": {"camera": "static", "palette": "mono"}}], "min_establish": 3}
    gr = analyse(g)["grammar_analysis"][0]
    assert gr["established_beats"] == 4 and gr["dimensions_changed"] == ["camera", "palette"] and gr["afterwards"] == "restored", gr
    codes = {f["code"] for f in analyse(g)["findings"]}
    assert {"many-dimensions-break", "restore-without-consequence"} <= codes, codes
    early = analyse({"beats": [{"id": "a", "duration": 1, "grammar": "x"}, {"id": "b", "duration": 1, "grammar": "y"}, {"id": "c", "duration": 1, "grammar": "y"}, {"id": "d", "duration": 1, "grammar": "y"}]})
    assert "break-before-rule" in {f["code"] for f in early["findings"]} and early["grammar_analysis"][0]["afterwards"] == "new grammar"
    rp = analyse({"beats": [{"id": "t1", "duration": 1, "action": "knock", "variant": {"effort": 1, "disguise": 0}, "magnitude": 1}, {"id": "t2", "duration": 1, "action": "knock", "variant": {"effort": 2, "disguise": 0}, "magnitude": 2},
                            {"id": "t3", "duration": 1, "action": "knock", "variant": {"effort": 2, "disguise": 0}, "magnitude": 3}, {"id": "t4", "duration": 1, "action": "knock", "variant": {"effort": 3, "disguise": 1}, "magnitude": 4}], "max_returns": 3})
    c = {f["code"] for f in rp["findings"]}
    assert {"identical-repeat", "several-features-change", "repetition-wearing"} <= c and rp["repetition"]["knock"]["magnitude_pattern"] == "escalating", c
    cb = analyse({"beats": [{"id": "m1", "duration": 1, "motif": "lamp", "context": "kitchen"}, {"id": "m2", "duration": 1}, {"id": "m3", "duration": 1, "motif": "lamp", "context": "kitchen", "explained": True}]})
    assert {"callback-unchanged", "callback-explained"} <= {f["code"] for f in cb["findings"]}
    dr = analyse({"beats": [{"id": f"d{i}", "duration": 1, "drift": {"cue": c, "register": 0}} for i, c in enumerate([0.0, 0.1, 0.25, 0.4, 0.55, 0.9])], "intended_notice": "d3", "drift_max_step": 0.3})
    assert dr["drift"]["first_noticed_at"] == "d4" and {"drift-noticed-elsewhere", "drift-abrupt"} <= {f["code"] for f in dr["findings"]}, dr["findings"]
    flat = analyse({"beats": [{"id": f"f{i}", "duration": 1, "tension": v} for i, v in enumerate([1, 9, 9, 9, 9])]})
    assert "everything-intense" in {f["code"] for f in flat["findings"]}
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["rhythm and setup/payoff", "grammar establishment, many-dimension break and restore", "break before rule", "repetition change count and escalation", "callback unchanged or explained", "drift notice point and abrupt step", "tension plateau"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="JSON with a beats array (stdin if omitted)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)

    def run() -> int:
        data = load_json(a.input) if a.input else json.load(sys.stdin)
        rep = analyse(ensure_object(data))
        emit(rep, a.output, a.force, [a.input] if a.input else [])
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
