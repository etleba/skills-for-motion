#!/usr/bin/env python3
"""Check reveal and hold timing against reading need: does each text, spoken line, object or clue stay stably
legible long enough for the audience to take it in, do two reading tasks share one interval, is the setup of a
turn (a decisive word, a page-turn or cut reveal) read before the boundary that conceals it, does the turn
register before any explanation lands, and can the audience notice a clue before the subject reacts to it.

The reading rates are the caller's: pass words_per_minute or characters_per_second for the audience, language,
type size and device, or an explicit needs_ms for anything not counted in words. No universal rate is built in.
A shortfall is a candidate for review, not a verdict on comprehension; essential items marked required FAIL
instead of WARN. Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input.
"""
from __future__ import annotations

import argparse
import json

from _narrative_io import InputError, emit, exit_code, finding, load_json, main_guard, status_of, ensure_object
from _schema_check import require_valid

TOOL = "reading_time_check"


def need_ms(item: dict, rates: dict) -> tuple[float | None, str]:
    if item.get("needs_ms") is not None:
        return float(item["needs_ms"]), "explicit needs_ms"
    words = item.get("words")
    chars = item.get("characters")
    text = item.get("text")
    if text is not None:
        words = len(text.split()) if words is None else words
        chars = len("".join(text.split())) if chars is None else chars
    kind, mode = item.get("kind", "text"), item.get("mode", "full")
    full = None
    if kind == "speech":
        wpm = rates.get("speech_words_per_minute")
        if wpm and words is not None:
            full = words / wpm * 60000.0
    else:
        parts = []
        if rates.get("words_per_minute") and words is not None:
            parts.append(words / rates["words_per_minute"] * 60000.0)
        if rates.get("characters_per_second") and chars is not None:
            parts.append(chars / rates["characters_per_second"] * 1000.0)
        full = max(parts) if parts else None
    if full is None:
        return None, "no rate given for this item"
    if mode == "full":
        return full, "full reading at the authored rate"
    frac = (rates.get("mode_fraction") or {}).get(mode)
    if frac is None:
        return None, f"mode '{mode}' needs needs_ms or rates.mode_fraction.{mode}"
    return full * frac, f"{mode} = {frac:g} of full reading"


def analyse(spec: dict) -> dict:
    require_valid(spec, "reading-check.schema.json")
    rates = spec.get("rates", {})
    margin_min = float(spec.get("min_margin_ms", 0))
    findings: list[dict] = []
    rows, by_id = [], {}
    for it in spec["items"]:
        if it["id"] in by_id:
            raise InputError(f"item id repeats: {it['id']}")
        show, hide = float(it["show"]), float(it["hide"])
        settled = float(it.get("settled", show))
        exit_s = float(it.get("exit_s", 0))
        if hide <= show:
            findings.append(finding("FAIL", "nonpositive-exposure", f"{it['id']}: hidden at {hide} s, not after it shows at {show} s", "Fix the times."))
        if settled < show:
            raise InputError(f"{it['id']}: settled is before show")
        stable_a, stable_b = max(settled, show), hide - exit_s
        stable_ms = max(0.0, (stable_b - stable_a) * 1000.0)
        need, how = need_ms(it, rates)
        row = {"id": it["id"], "kind": it.get("kind", "text"), "mode": it.get("mode", "full"), "show": show, "stable_from": stable_a, "stable_to": stable_b,
               "exposure_ms": round((hide - show) * 1000, 1), "stable_ms": round(stable_ms, 1), "need_ms": None if need is None else round(need, 1), "need_basis": how}
        by_id[it["id"]] = {**it, "_a": stable_a, "_b": stable_b, "_stable": stable_ms, "_need": need}
        if need is None:
            if it.get("mode", "full") != "texture":
                findings.append(finding("WARN", "need-unknown", f"{it['id']}: {how}", "Pass the audience's reading rate in rates, or an explicit needs_ms."))
        else:
            margin = stable_ms - need
            row["margin_ms"] = round(margin, 1)
            if margin < 0:
                lvl = "FAIL" if it.get("required") else "WARN"
                findings.append(finding(lvl, "too-brief", f"{it['id']}: stably legible for {stable_ms:.0f} ms but needs about {need:.0f} ms ({how})",
                                        "Lengthen the hold, shorten the entrance or exit, cut words, or move the information to a larger unit. Then check with a real viewer."))
            elif margin < margin_min:
                findings.append(finding("WARN", "thin-margin", f"{it['id']}: only {margin:.0f} ms spare, {margin_min:g} ms wanted", "Add a few frames of hold."))
        if stable_ms < (hide - show) * 1000.0 * 0.5 and hide > show:
            findings.append(finding("WARN", "mostly-in-motion", f"{it['id']}: only {stable_ms / ((hide - show) * 10):.0f}% of its {hide - show:.2f} s exposure is stably legible",
                                    "Time spent entering or leaving is not reading time; check the settled and exit_s fields."))
        rows.append(row)
    # competing reading tasks
    texts = [v for v in by_id.values() if v.get("kind", "text") in ("text", "speech", "explanation") and v.get("mode", "full") in ("full", "glance") and v["_need"] is not None]
    pairs = []
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            a, b = texts[i], texts[j]
            if a.get("kind") == "speech" and b.get("kind") == "speech":
                continue
            lo, hi = max(a["_a"], b["_a"]), min(a["_b"], b["_b"])
            if hi > lo:
                span = (max(a["_b"], b["_b"]) - min(a["_a"], b["_a"])) * 1000.0
                total = a["_need"] + b["_need"]
                pairs.append({"a": a["id"], "b": b["id"], "shared_s": round(hi - lo, 3), "combined_need_ms": round(total, 1), "available_ms": round(span, 1)})
                if total > span:
                    findings.append(finding("WARN", "competing-reading", f"{a['id']} and {b['id']} overlap for {hi - lo:.2f} s and together need {total:.0f} ms of a {span:.0f} ms window",
                                            "Stagger them, drop one, or give the second a different channel (voice, picture). Making both larger or brighter does not help."))
    # reveals
    reveal_rows = []
    for rv in spec.get("reveals", []):
        s, t = by_id.get(rv["setup"]), by_id.get(rv["turn"])
        if s is None or t is None:
            raise InputError(f"reveal {rv['id']}: setup or turn item not found")
        b = float(rv["boundary"])
        before_ms = max(0.0, (min(s["_b"], b) - s["_a"]) * 1000.0)
        row = {"id": rv["id"], "boundary": b, "setup_read_before_boundary_ms": round(before_ms, 1), "setup_need_ms": None if s["_need"] is None else round(s["_need"], 1)}
        if s["_need"] is not None and before_ms < s["_need"]:
            findings.append(finding("FAIL" if s.get("required") else "WARN", "setup-unread", f"{rv['id']}: the setup '{s['id']}' is stably legible for {before_ms:.0f} ms before the boundary but needs {s['_need']:.0f} ms",
                                    "Show the setup earlier or hold it longer so the first meaning is taken in before the turn."))
        if t["_a"] < b - 1e-9:
            findings.append(finding("WARN", "turn-visible-early", f"{rv['id']}: '{t['id']}' is legible from {t['_a']:.2f} s, before the boundary at {b:.2f} s",
                                    "What is visible ahead of the boundary gives the reveal away; hide it until the boundary passes."))
        after_ms = max(0.0, (t["_b"] - max(t["_a"], b)) * 1000.0)
        want = max(float(rv.get("min_hold_after_ms", 0)), t["_need"] or 0.0)
        row.update({"turn_legible_after_boundary_ms": round(after_ms, 1), "turn_needs_ms": round(want, 1)})
        if after_ms < want:
            findings.append(finding("FAIL" if t.get("required") else "WARN", "turn-too-brief", f"{rv['id']}: '{t['id']}' is legible for {after_ms:.0f} ms after the boundary and needs {want:.0f} ms",
                                    "Hold the turn longer before anything else happens."))
        for ex in rv.get("explanation", []):
            e = by_id.get(ex)
            if e is None:
                raise InputError(f"reveal {rv['id']}: explanation item {ex} not found")
            registers = max(t["_a"], b) + (t["_need"] or 0.0) / 1000.0
            if e["show"] < registers - 1e-9:
                findings.append(finding("WARN", "explanation-early", f"{rv['id']}: '{ex}' shows at {e['show']:.2f} s, before the turn can register at {registers:.2f} s",
                                        "Cut the explanation, or move it after the turn has landed; explaining a turn usually ends it."))
        reveal_rows.append(row)
    # clues
    clue_rows = []
    for cl in spec.get("clues", []):
        it = by_id.get(cl["item"])
        if it is None:
            raise InputError(f"clue {cl['id']}: item {cl['item']} not found")
        react = float(cl["subject_reacts_at"])
        avail = max(0.0, (min(it["_b"], react) - it["_a"]) * 1000.0)
        row = {"id": cl["id"], "available_before_reaction_ms": round(avail, 1), "need_ms": None if it["_need"] is None else round(it["_need"], 1)}
        if react <= it["_a"]:
            findings.append(finding("FAIL", "subject-reacts-first", f"{cl['id']}: the subject reacts at {react:.2f} s, before the clue is legible at {it['_a']:.2f} s", "Move the clue earlier or the reaction later; otherwise the audience is not ahead."))
        elif it["_need"] is not None and avail < it["_need"]:
            findings.append(finding("WARN", "clue-unnoticed", f"{cl['id']}: the audience has {avail:.0f} ms with the clue before the subject reacts and needs about {it['_need']:.0f} ms",
                                    "Lengthen the interval, simplify the clue, or move it where the eye already is."))
        clue_rows.append(row)
    return {"tool": TOOL, "status": status_of(findings), "items": rows, "competing_pairs": pairs, "reveals": reveal_rows, "clues": clue_rows, "rates": rates,
            "findings": findings,
            "interpretation_boundary": "A rate formula describes exposure. It does not show comprehension; test the actual copy, size, background, device and replay conditions with a viewer."}


def self_test() -> int:
    base = {"rates": {"words_per_minute": 180, "speech_words_per_minute": 150, "mode_fraction": {"glance": 0.4}}, "items": [
        {"id": "title", "text": "one two three four five six", "show": 1.0, "settled": 1.4, "hide": 5.0, "exit_s": 0.4},
        {"id": "label", "text": "ready", "mode": "glance", "show": 0.0, "hide": 1.0}]}
    r = analyse(base)
    t = r["items"][0]
    assert t["stable_ms"] == 3200.0 and abs(t["need_ms"] - 2000.0) < 1e-6 and r["status"] == "PASS", r["findings"]
    assert abs(r["items"][1]["need_ms"] - 0.4 * 1 / 180 * 60000) < 0.1
    short = json.loads(json.dumps(base))
    short["items"][0]["hide"] = 3.0
    short["items"][0]["required"] = True
    assert analyse(short)["status"] == "FAIL"
    both = {"rates": {"words_per_minute": 120}, "items": [{"id": "a", "text": "a b c d e f", "show": 0, "hide": 4}, {"id": "b", "text": "g h i j k l", "show": 1, "hide": 4}]}
    assert "competing-reading" in {f["code"] for f in analyse(both)["findings"]}
    rev = {"rates": {"words_per_minute": 120}, "items": [
        {"id": "set", "text": "Out of order", "show": 0.0, "hide": 2.0},
        {"id": "turn", "text": "Of order", "show": 1.5, "hide": 2.6},
        {"id": "expl", "kind": "explanation", "text": "He meant the lift", "show": 2.0, "hide": 4.0}],
        "reveals": [{"id": "r1", "boundary": 2.0, "setup": "set", "turn": "turn", "explanation": ["expl"], "min_hold_after_ms": 700}],
        "clues": [{"id": "c1", "item": "set", "subject_reacts_at": 0.4}]}
    codes = {f["code"] for f in analyse(rev)["findings"]}
    assert {"turn-visible-early", "turn-too-brief", "explanation-early", "clue-unnoticed"} <= codes, codes
    nr = analyse({"items": [{"id": "x", "text": "no rate given here", "show": 0, "hide": 3}]})
    assert "need-unknown" in {f["code"] for f in nr["findings"]} and nr["items"][0]["need_ms"] is None
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["stable window against need", "glance fraction", "required shortfall fails", "competing reading", "turn visible early", "turn hold", "explanation before turn", "clue noticed before reaction"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?", help="reading check JSON (assets/reading-check.schema.json)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    if not a.spec:
        ap.error("spec is required unless --self-test is used")

    def run() -> int:
        rep = analyse(ensure_object(load_json(a.spec)))
        emit(rep, a.output, a.force, [a.spec])
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())
