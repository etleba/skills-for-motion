#!/usr/bin/env python3
"""Check that every essential fact, action and outcome is carried by more than one channel.

This is a coverage check on a declared table: requirements down the side, representations (full motion, reduced motion,
static, text alternative, audio description, haptic, programmatic name or state) across the top. It reports each requirement
that is missing from a required channel, and each essential requirement that depends on a single kind of channel. A table
with the same labels in every column is necessary and not sufficient: it does not show that a person receives the same
communication, so pair it with reduced_motion_audit.py (states), caption_text_timing.py (timing) and a real pass with the
channel switched off.

Spec JSON:
  {"requirements": [{"id": "waiting", "type": "fact", "essential": true}, {"id": "cancel", "type": "action"}, {"id": "done", "type": "outcome"}],
   "representations": {"full":    {"class": "visual",  "facts": ["waiting"], "actions": ["cancel"], "outcomes": ["done"]},
                       "reduced": {"class": "visual",  "facts": ["waiting"], "actions": ["cancel"], "outcomes": ["done"]},
                       "text":    {"class": "text",    "facts": ["waiting"], "actions": [],         "outcomes": ["done"]}},
   "required_channels": ["full", "reduced"], "min_classes": 2}
class groups channels by the sense or mechanism they use (visual, auditory, haptic, text, programmatic); a requirement should reach
at least min_classes (default 2) distinct classes. Without a class, each representation counts as its own class.
A legacy table {"items": [{"id", "channels": [...], "evidence": "..."}]} is still read: it reports items with no evidence or only one channel.

Usage:
  equivalence_manifest.py spec.json [--output r.json [--force]]
  equivalence_manifest.py --self-test
Exit codes: 0 PASS or WARN, 1 FAIL (a requirement is missing from a required channel), 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import emit_json, finding, load_json, overall  # noqa: E402

KEYS = {"fact": ("facts", "communicates"), "action": ("actions",), "outcome": ("outcomes",)}


def _list(rep, type_, where):
    for key in KEYS[type_]:
        if key in rep:
            value = rep[key]
            if value is None:
                return set()
            if isinstance(value, str) or not isinstance(value, list):
                raise ValueError(f"{where}.{key} must be an array of strings")
            return set(map(str, value))
    return set()


def analyse(spec):
    findings = []
    if "requirements" not in spec:
        items = spec.get("items", [])
        if not isinstance(items, list) or not items:
            raise ValueError("give 'requirements' and 'representations', or the legacy 'items'")
        cov = []
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                raise ValueError(f"items[{i}] must be an object")
            ident = str(item.get("id", i))
            channels = set(map(str, item.get("channels", []) or []))
            if not item.get("evidence"):
                findings.append(finding("WARN", "missing-evidence", f"{ident}: the equivalence claim names no evidence", id=ident))
            if len(channels) < 2:
                findings.append(finding("WARN", "single-channel", f"{ident}: carried by fewer than two declared channels", id=ident))
            cov.append({"id": ident, "channels": sorted(channels), "has_evidence": bool(item.get("evidence"))})
        return {"tool": "equivalence_manifest", "mode": "legacy claims", "coverage": cov, "findings": findings, "status": overall(findings)}
    reqs, reps = spec["requirements"], spec.get("representations")
    if not isinstance(reqs, list) or not reqs or not isinstance(reps, dict) or not reps:
        raise ValueError("'requirements' must be a non-empty array and 'representations' a non-empty object")
    table = {}
    for name, rep in reps.items():
        if not isinstance(rep, dict):
            raise ValueError(f"representation {name!r} must be an object")
        table[name] = {t: _list(rep, t, f"representations.{name}") for t in KEYS}
        table[name]["class"] = str(rep.get("class", name))
    required = spec.get("required_channels", list(table))
    unknown = [c for c in required if c not in table]
    if unknown:
        raise ValueError(f"required_channels names unknown representations: {unknown}")
    min_classes = int(spec.get("min_classes", 2))
    seen_ids, matrix = set(), []
    for i, r in enumerate(reqs):
        rid, typ = str(r.get("id")), str(r.get("type", "fact"))
        if not r.get("id"):
            raise ValueError(f"requirements[{i}] needs an id")
        if typ not in KEYS:
            raise ValueError(f"requirements[{i}].type must be fact, action or outcome")
        if (rid, typ) in seen_ids:
            findings.append(finding("FAIL", "duplicate-requirement", f"{typ} '{rid}' is listed twice", requirement=rid))
            continue
        seen_ids.add((rid, typ))
        row = {"id": rid, "type": typ, "channels": {}}
        for ch in required:
            present = rid in table[ch][typ]
            row["channels"][ch] = present
            if not present:
                findings.append(finding("FAIL", "missing-equivalent", f"{typ} '{rid}' is missing from the '{ch}' channel", requirement=rid, channel=ch, type=typ))
        classes = {table[ch]["class"] for ch in table if rid in table[ch][typ]}
        row["classes"] = sorted(classes)
        if not classes:
            findings.append(finding("FAIL", "not-carried", f"{typ} '{rid}' is not carried by any representation", requirement=rid))
        elif r.get("essential", True) and len(classes) < min_classes:
            findings.append(finding("WARN", "single-class", f"essential {typ} '{rid}' reaches only {', '.join(sorted(classes))}; add a second kind of channel "
                                    f"(text, programmatic state, audio or haptic as fits) so losing one does not lose it", requirement=rid))
        matrix.append(row)
    return {"tool": "equivalence_manifest", "mode": "requirements by channel", "channels": list(table), "required_channels": required, "min_classes": min_classes,
            "coverage": matrix, "findings": findings, "status": overall(findings),
            "notes": ["a coverage table is not evidence that a person receives the same communication: switch the channel off and do the task"]}


def _self_test():
    spec = {"requirements": [{"id": "waiting", "type": "fact"}, {"id": "cancel", "type": "action"}, {"id": "complete", "type": "outcome"}],
            "representations": {"full": {"class": "visual", "facts": ["waiting"], "actions": ["cancel"], "outcomes": ["complete"]},
                                "reduced": {"class": "visual", "facts": ["waiting"], "actions": ["cancel"], "outcomes": ["complete"]}}}
    out = analyse(spec)
    assert out["status"] == "WARN" and {f["code"] for f in out["findings"]} == {"single-class"}, out["findings"]
    spec["representations"]["text"] = {"class": "text", "facts": ["waiting"], "actions": [], "outcomes": ["complete"]}
    spec["required_channels"] = ["full", "reduced"]
    out = analyse(spec)
    assert [f["details"]["requirement"] for f in out["findings"]] == ["cancel"], out["findings"]
    spec["required_channels"] = ["full", "reduced", "text"]
    out = analyse(spec)
    assert out["status"] == "FAIL" and any(f["code"] == "missing-equivalent" and f["details"]["channel"] == "text" for f in out["findings"])
    legacy = analyse({"items": [{"id": "a", "channels": ["visual"]}]})
    assert {f["code"] for f in legacy["findings"]} == {"missing-evidence", "single-channel"}
    try:
        analyse({"requirements": [{"id": "x"}], "representations": {"full": {"facts": "x"}}})
        raise AssertionError("bare string refused")
    except ValueError:
        pass
    return {"status": "PASS", "checks": ["same-class pair warns", "text channel resolves it, missing action reported", "required channel gap FAIL",
                                          "legacy items", "bare string refused"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--input", dest="input_flag")
    parser.add_argument("--output")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        source = args.input_flag or args.input
        if not source:
            parser.error("give a spec JSON or --self-test")
        spec = load_json(source)
        if not isinstance(spec, dict):
            raise ValueError("the spec root must be an object")
        report = analyse(spec)
        emit_json(report, args.output, args.force, sources=[source])
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        sys.stderr.write(f"equivalence_manifest: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
