#!/usr/bin/env python3
"""Compare the declared states of a full-motion experience with its reduced-motion version.

This is a check of declared content: for each state it compares what the person can know (facts), what they can do (actions),
the outcome, label, focus target and error or cancel paths, and the transitions between states. It does not run the interface,
reduce any motion or show that anyone can use the result. Where a state names the file that holds its reduced rendering
(reduced_content, an HTML, SVG or text file) and lists text_facts, the script also checks that those strings are present in the
text of that file, so a declared fact is tied to something that exists.

Spec JSON:
  {"full":    [{"id": "error", "facts": ["upload failed"], "actions": ["retry", "cancel"], "outcome": "failed", "label": "Upload failed",
                "focus": "retry", "pending": false, "transitions": ["idle"]}],
   "reduced": [{"id": "error", "facts": ["upload failed"], "actions": ["retry", "cancel"], "outcome": "failed", "label": "Upload failed",
                "focus": "retry", "reduced_content": "reduced/error.html", "text_facts": ["Upload failed"]}]}
A state that is pending in the full version needs a pending_indicator in the reduced one: removing a spinner must not hide that work is
under way. Duplicate or missing ids, facts given as a bare string, and states that declare no facts or actions are reported, not
silently accepted. Facts may be given as "facts" or "communicates".

Usage:
  reduced_motion_audit.py spec.json [--output r.json [--force]]
  reduced_motion_audit.py --self-test
Exit codes: 0 PASS or WARN, 1 FAIL (information, action or outcome lost), 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import emit_json, finding, load_json, overall  # noqa: E402
from _schema_check import require_valid  # noqa: E402

MUST_MATCH = ("outcome", "label", "focus", "status")


def _strings(value, where):
    if value is None:
        return []
    if isinstance(value, str) or not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{where} must be an array of strings, not {type(value).__name__}")
    return value


def _normalise(raw, label):
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"'{label}' must be a non-empty array of states")
    states, findings = {}, []
    for i, state in enumerate(raw):
        if not isinstance(state, dict):
            raise ValueError(f"{label}[{i}] must be an object")
        sid = state.get("id")
        if not isinstance(sid, str) or not sid.strip():
            raise ValueError(f"{label}[{i}] needs a non-empty string id")
        if sid in states:
            findings.append(finding("FAIL", "duplicate-state-id", f"{label} declares '{sid}' more than once", state=sid, side=label))
            continue
        facts = _strings(state.get("facts", state.get("communicates")), f"{label}[{sid}].facts")
        actions = _strings(state.get("actions"), f"{label}[{sid}].actions")
        states[sid] = {"facts": set(facts), "actions": set(actions), "transitions": set(_strings(state.get("transitions"), f"{label}[{sid}].transitions")),
                       "error_paths": set(_strings(state.get("error_paths"), f"{label}[{sid}].error_paths")),
                       "raw": state, **{k: state.get(k) for k in MUST_MATCH}}
        if label == "full" and not facts and not actions:
            findings.append(finding("WARN", "state-declares-nothing", f"full state '{sid}' lists no facts and no actions, so there is nothing to preserve", state=sid))
    return states, findings


def _text_of(path):
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    attrs = " ".join(re.findall(r'(?i)\b(?:alt|aria-label|title)="([^"]*)"', raw))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw) + " " + attrs).lower()


def audit(spec, base=Path(".")):
    full, findings = _normalise(spec.get("full"), "full")
    reduced, more = _normalise(spec.get("reduced"), "reduced")
    findings += more
    rows = []
    for sid in sorted(full):
        a = full[sid]
        if sid not in reduced:
            findings.append(finding("FAIL", "missing-state", f"'{sid}' exists in the full version but not in the reduced version", state=sid))
            continue
        b = reduced[sid]
        row = {"id": sid, "missing_facts": sorted(a["facts"] - b["facts"]), "missing_actions": sorted(a["actions"] - b["actions"]),
               "missing_transitions": sorted(a["transitions"] - b["transitions"]), "missing_error_paths": sorted(a["error_paths"] - b["error_paths"])}
        rows.append(row)
        if row["missing_facts"]:
            findings.append(finding("FAIL", "information-loss", f"'{sid}' no longer communicates: {', '.join(row['missing_facts'])}", state=sid, missing=row["missing_facts"]))
        if row["missing_actions"]:
            findings.append(finding("FAIL", "action-loss", f"'{sid}' no longer offers: {', '.join(row['missing_actions'])}", state=sid, missing=row["missing_actions"]))
        if row["missing_error_paths"]:
            findings.append(finding("FAIL", "error-path-loss", f"'{sid}' loses its error or cancel path: {', '.join(row['missing_error_paths'])}", state=sid))
        if row["missing_transitions"]:
            findings.append(finding("WARN", "transition-loss", f"'{sid}' loses declared transitions: {', '.join(row['missing_transitions'])}", state=sid))
        for key in MUST_MATCH:
            if a[key] is not None and a[key] != b[key]:
                findings.append(finding("FAIL" if key in ("outcome", "status") else "WARN", f"{key}-changed",
                                        f"'{sid}': {key} was {a[key]!r}, now {b[key]!r}", state=sid))
        if a["raw"].get("pending") and not b["raw"].get("pending_indicator"):
            findings.append(finding("FAIL", "pending-indicator-missing", f"'{sid}' shows work in progress in the full version; the reduced version needs a visible, "
                                    "programmatic indication of it (pending_indicator)", state=sid))
        content = b["raw"].get("reduced_content")
        wanted = _strings(b["raw"].get("text_facts"), f"reduced[{sid}].text_facts")
        if content or wanted:
            if not content:
                findings.append(finding("WARN", "text-facts-without-content", f"'{sid}' lists text_facts but no reduced_content file to check them in", state=sid))
            else:
                path = Path(content) if Path(content).is_absolute() else base / content
                if not path.exists():
                    findings.append(finding("FAIL", "reduced-content-missing", f"'{sid}': {content} does not exist", state=sid))
                else:
                    text = _text_of(path)
                    absent = [t for t in wanted if t.lower() not in text]
                    row["text_facts_checked"] = len(wanted)
                    if absent:
                        findings.append(finding("FAIL", "declared-text-not-found", f"'{sid}': {', '.join(repr(t) for t in absent)} not found in the text of {content}",
                                                state=sid, missing=absent))
    for sid in sorted(set(reduced) - set(full)):
        findings.append(finding("WARN", "state-only-in-reduced", f"'{sid}' exists only in the reduced version; confirm it is reachable and not a second product", state=sid))
    return {"tool": "reduced_motion_audit", "mode": "declared states", "states_compared": len(rows), "comparisons": rows, "findings": findings,
            "status": overall(findings),
            "notes": ["compares declared content only; it does not run the interface or show that anyone can use the result",
                      "exercise the reduced path with real input, including a preference change in the middle of a task"]}


def _self_test():
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="rma_"))
    try:
        (d / "err.html").write_text('<html><body><p>Upload failed</p><button aria-label="Retry upload">r</button><script>var x="ghost"</script></body></html>', encoding="utf-8")
        spec = {"full": [{"id": "open", "facts": ["expanded"], "actions": ["close"], "outcome": "ok", "transitions": ["closed"]},
                         {"id": "error", "communicates": ["failure"], "actions": ["retry", "cancel"], "pending": True, "focus": "retry", "error_paths": ["cancel"]}],
                "reduced": [{"id": "open", "facts": ["expanded"], "actions": ["close"], "outcome": "ok"},
                            {"id": "error", "facts": ["failure"], "actions": ["retry"], "focus": "cancel", "reduced_content": "err.html",
                             "text_facts": ["upload failed", "retry upload", "ghost"]}]}
        out = audit(spec, d)
        codes = {f["code"] for f in out["findings"]}
        assert {"action-loss", "pending-indicator-missing", "error-path-loss", "focus-changed", "declared-text-not-found", "transition-loss"} <= codes, codes
        missing = next(f for f in out["findings"] if f["code"] == "declared-text-not-found")["details"]["missing"]
        assert missing == ["ghost"], missing
        clean = audit({"full": spec["full"][:1], "reduced": [{"id": "open", "facts": ["expanded"], "actions": ["close"], "outcome": "ok", "transitions": ["closed"]}]})
        assert clean["status"] == "PASS", clean["findings"]
        dup = audit({"full": [{"id": "a", "facts": ["x"]}, {"id": "a", "facts": ["y"]}], "reduced": [{"id": "a", "facts": ["x"]}]})
        assert any(f["code"] == "duplicate-state-id" for f in dup["findings"])
        try:
            audit({"full": [{"id": "a", "communicates": "expanded"}], "reduced": [{"id": "a"}]})
            raise AssertionError("a bare string should be refused")
        except ValueError:
            pass
        empty = audit({"full": [{"id": "a", "facts": []}], "reduced": [{"id": "a"}]})
        assert any(f["code"] == "state-declares-nothing" for f in empty["findings"])
    finally:
        for p in d.glob("*"):
            p.unlink()
        d.rmdir()
    return {"status": "PASS", "checks": ["lost action, error path, focus, pending indicator, transition", "declared text missing from the reduced file (script text ignored)",
                                          "clean pair passes", "duplicate ids reported", "bare-string facts refused", "empty state warned"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?", help="spec JSON")
    parser.add_argument("--input", dest="input_flag", help="same as the positional input")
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
        require_valid(spec, "state-equivalence.schema.json")
        report = audit(spec, Path(source).resolve().parent)
        emit_json(report, args.output, args.force, sources=[source])
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError) as exc:
        sys.stderr.write(f"reduced_motion_audit: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
