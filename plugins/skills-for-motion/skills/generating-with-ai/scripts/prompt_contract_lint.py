#!/usr/bin/env python3
"""Validate a model-facing prompt contract, reference roles and invariant/change separation."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

REFERENCE_ROLES = {"identity", "composition", "palette", "material", "pose", "depth", "temporal-state", "other"}


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value.strip()


def string_list(value, label, nonempty=True):
    if not isinstance(value, list) or (nonempty and not value):
        raise ValueError(f"{label} must be {'a non-empty' if nonempty else 'an'} array")
    out = [text(item, f"{label}[{i}]") for i, item in enumerate(value)]
    if len(set(out)) != len(out):
        raise ValueError(f"{label} must contain unique strings")
    return out


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    subject = text(spec.get("subject"), "subject")
    action = text(spec.get("action"), "action")
    camera = text(spec.get("camera"), "camera")
    invariants = string_list(spec.get("invariants"), "invariants")
    allowed = string_list(spec.get("allowed_changes", []), "allowed_changes", nonempty=False)
    overlap = sorted(set(x.lower() for x in invariants) & set(x.lower() for x in allowed))
    if overlap:
        raise ValueError(f"invariants and allowed_changes overlap: {overlap}")
    negatives = string_list(spec.get("negative_constraints", []), "negative_constraints", nonempty=False)
    findings = []
    for invariant in invariants:
        for negative in negatives:
            if invariant.lower() in negative.lower() or negative.lower() in invariant.lower():
                findings.append({"level": "WARN", "code": "invariant-negative-tension",
                                 "invariant": invariant, "negative": negative})
    references = spec.get("references", [])
    if not isinstance(references, list):
        raise ValueError("references must be an array")
    parsed_refs, seen = [], set()
    for i, ref in enumerate(references):
        if not isinstance(ref, dict):
            raise ValueError(f"references[{i}] must be an object")
        ident = text(ref.get("id"), f"references[{i}].id")
        if ident in seen:
            raise ValueError(f"duplicate reference id: {ident}")
        seen.add(ident)
        role = ref.get("role")
        if role not in REFERENCE_ROLES:
            raise ValueError(f"references[{i}].role must be one of {sorted(REFERENCE_ROLES)}")
        parsed_refs.append({"id": ident, "role": role})
    duration = spec.get("duration_s")
    if duration is not None:
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(float(duration)) or duration <= 0:
            raise ValueError("duration_s must be finite and > 0")
    exact_text = spec.get("exact_text", [])
    if exact_text:
        exact_text = string_list(exact_text, "exact_text")
    return {"status": "WARN" if findings else "PASS", "operation": "prompt-contract-lint",
            "subject": subject, "action": action, "camera": camera,
            "invariants": invariants, "allowed_changes": allowed,
            "references": parsed_refs, "exact_text": exact_text,
            "findings": findings,
            "interpretation": "This checks the declared contract for structural contradictions; it does not predict backend compliance."}


def self_test() -> dict:
    result = analyse({"subject": "red paper bird", "action": "opens its wings", "camera": "locked medium shot",
        "invariants": ["one bird", "red paper material"], "allowed_changes": ["wing angle"],
        "references": [{"id": "hero", "role": "identity"}], "exact_text": [], "duration_s": 2.0})
    checks = {"status": result["status"] == "PASS", "reference_role": result["references"][0]["role"] == "identity"}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else None
        if result is None:
            parser.error("input JSON is required unless --self-test is used")
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 1 if result.get("status") == "FAIL" else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "prompt-contract-lint", "error": str(exc)},
                         indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
