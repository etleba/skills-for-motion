#!/usr/bin/env python3
"""Rank subject-specific language from supplied text records.

The scorer uses caller-declared field weights, diminishing frequency and
cross-document recurrence. Identifier compounds are split for matching while
their original form is preserved for display. Results support creative research;
they do not establish meaning or brand authority without context inspection.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import re
from pathlib import Path
from typing import Any

WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)*")
CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

class LanguageError(ValueError):
    pass


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LanguageError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise LanguageError("top-level JSON must be an object")
    return value


def split_identifier(token: str) -> list[str]:
    pieces: list[str] = []
    for chunk in re.split(r"[_-]+", token):
        pieces.extend(CAMEL_RE.sub(" ", chunk).split())
    return [piece.lower() for piece in pieces if len(piece) > 1]


def normal_phrase(parts: list[str]) -> str:
    return " ".join(part.lower() for part in parts)


def parse_input(data: dict[str, Any]) -> tuple[list[dict[str, str]], dict[str, float], set[str]]:
    docs = data.get("documents")
    if not isinstance(docs, list) or not docs:
        raise LanguageError("documents must be a non-empty array")
    field_weights = data.get("field_weights", {})
    if not isinstance(field_weights, dict):
        raise LanguageError("field_weights must be an object")
    weights: dict[str, float] = {}
    for key, value in field_weights.items():
        if not isinstance(key, str) or not key:
            raise LanguageError("field_weights keys must be non-empty strings")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise LanguageError(f"field weight for {key!r} must be > 0")
        weights[key] = float(value)
    generic = data.get("generic_terms", [])
    if not isinstance(generic, list) or not all(isinstance(x, str) for x in generic):
        raise LanguageError("generic_terms must be a string array")
    generic_set = {x.strip().lower() for x in generic if x.strip()}
    parsed: list[dict[str, str]] = []
    seen: set[str] = set()
    for i, row in enumerate(docs):
        if not isinstance(row, dict):
            raise LanguageError(f"documents[{i}] must be an object")
        did = row.get("id")
        field = row.get("field", "body")
        text = row.get("text")
        if not isinstance(did, str) or not did or did in seen:
            raise LanguageError(f"documents[{i}].id must be unique and non-empty")
        if not isinstance(field, str) or not field:
            raise LanguageError(f"documents[{i}].field must be non-empty")
        if not isinstance(text, str) or not text.strip():
            raise LanguageError(f"documents[{i}].text must be non-empty")
        seen.add(did)
        parsed.append({"id": did, "field": field, "text": text})
    return parsed, weights, generic_set


def document_candidates(text: str) -> tuple[list[str], dict[str, list[str]]]:
    originals: dict[str, list[str]] = collections.defaultdict(list)
    stream: list[str] = []
    for found in WORD_RE.finditer(text):
        original = found.group(0)
        parts = split_identifier(original)
        if not parts:
            continue
        stream.extend(parts)
        for part in parts:
            originals[part].append(original if original.lower() != part else part)
        if len(parts) > 1:
            compound = normal_phrase(parts)
            originals[compound].append(original)
    candidates = list(stream)
    for size in (2, 3):
        for index in range(len(stream) - size + 1):
            phrase = normal_phrase(stream[index:index + size])
            candidates.append(phrase)
            originals[phrase].append(" ".join(stream[index:index + size]))
    return candidates, originals


def choose_display(forms: collections.Counter[str], fallback: str) -> str:
    if not forms:
        return fallback
    distinctive = [form for form in forms if "_" in form or "-" in form or any(ch.isupper() for ch in form[1:])]
    pool = distinctive or list(forms)
    return sorted(pool, key=lambda form: (-forms[form], len(form), form.lower()))[0]


def extract(data: dict[str, Any], top_k: int) -> dict[str, Any]:
    docs, field_weights, generic = parse_input(data)
    if top_k < 1 or top_k > 500:
        raise LanguageError("top_k must be between 1 and 500")
    occurrences: dict[str, list[tuple[str, str, int, float]]] = collections.defaultdict(list)
    displays: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for doc in docs:
        candidates, originals = document_candidates(doc["text"])
        counts = collections.Counter(candidates)
        weight = field_weights.get(doc["field"], 1.0)
        for term, count in counts.items():
            if term in generic or all(piece in generic for piece in term.split()):
                continue
            occurrences[term].append((doc["id"], doc["field"], count, weight))
            for form in originals.get(term, []):
                displays[term][form] += 1

    rows: list[dict[str, Any]] = []
    for term, records in occurrences.items():
        weighted_frequency = sum(weight * math.log1p(count) for _, _, count, weight in records)
        documents = len({doc_id for doc_id, _, _, _ in records})
        cross_document_bonus = 1.0 + math.log1p(max(0, documents - 1))
        compound_bonus = 1.15 if " " in term else 1.0
        score = weighted_frequency * cross_document_bonus * compound_bonus
        rows.append({
            "term": term,
            "display": choose_display(displays[term], term),
            "score": round(score, 6),
            "documents": documents,
            "occurrences": sum(count for _, _, count, _ in records),
            "fields": sorted({field for _, field, _, _ in records}),
            "source_documents": sorted({doc_id for doc_id, _, _, _ in records}),
        })
    rows.sort(key=lambda row: (-row["score"], -row["documents"], row["term"]))
    return {
        "status": "PASS",
        "operation": "extract",
        "documents": len(docs),
        "field_weights": field_weights,
        "ranking": rows[:top_k],
        "limitations": [
            "Ranking is a deterministic navigation aid, not a semantic or brand-authority judgement.",
            "High-ranked terms must be inspected in their original context before creative use.",
            "N-gram extraction is lexical and does not infer linguistic phrase boundaries."
        ]
    }


def query_tokens(value: str) -> list[str]:
    tokens: list[str] = []
    for found in WORD_RE.finditer(value):
        tokens.extend(split_identifier(found.group(0)))
    return tokens


def self_test() -> dict[str, Any]:
    fixture = {
        "field_weights": {"name": 4, "body": 1},
        "generic_terms": ["project", "system"],
        "documents": [
            {"id": "a", "field": "name", "text": "SignalBloom project"},
            {"id": "b", "field": "body", "text": "Signal bloom wakes; project system system system."},
            {"id": "c", "field": "body", "text": "The signal bloom returns after an error."}
        ]
    }
    result = extract(fixture, 20)
    terms = [row["term"] for row in result["ranking"]]
    checks = {
        "generic_removed": "project" not in terms and "system" not in terms,
        "compound_present": "signal bloom" in terms,
        "cross_document": next(row for row in result["ranking"] if row["term"] == "signal")["documents"] == 3,
        "display_preserved": any(row["display"] == "SignalBloom" for row in result["ranking"] if row["term"] == "signal bloom"),
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("extract", help="rank distinctive language from supplied document records")
    p.add_argument("input", type=Path, help="JSON input containing documents, field_weights and optional generic_terms")
    p.add_argument("--top-k", type=int, default=50)
    p.add_argument("--output", type=Path)
    sub.add_parser("self-test", help="run deterministic built-in fixtures")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        payload = self_test() if args.command == "self-test" else extract(load_json(args.input), args.top_k)
        text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if getattr(args, "output", None):
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 1 if payload["status"] == "FAIL" else 0
    except LanguageError as exc:
        print(json.dumps({"status": "FAIL", "operation": getattr(args, "command", None), "error": str(exc)}, indent=2))
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
