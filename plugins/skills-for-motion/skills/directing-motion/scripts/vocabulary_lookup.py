#!/usr/bin/env python3
"""Retrieve bounded creative-vocabulary candidates for supplied subject terms.

The index is caller-supplied JSON. Results are grouped by category and preserve
source/context fields so the art director can inspect them. Retrieval is lexical
navigation only and never decides creative relevance.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path
from typing import Any

TOKEN_RE = re.compile(r"[A-Za-z0-9]+")

class LookupError(ValueError):
    pass


def tokens(text: str) -> list[str]:
    return [match.group(0).lower() for match in TOKEN_RE.finditer(text)]


def load(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LookupError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise LookupError("index root must be an object")
    return value

def query(index: dict[str, Any], terms: list[str], per_category: int) -> dict[str, Any]:
    entries = index.get("entries")
    if not isinstance(entries, list) or not entries:
        raise LookupError("index.entries must be a non-empty array")
    if not terms or not all(isinstance(term, str) and term.strip() for term in terms):
        raise LookupError("at least one non-empty query term is required")
    if per_category < 1 or per_category > 50:
        raise LookupError("per_category must be between 1 and 50")

    query_tokens = list(dict.fromkeys(token for term in terms for token in tokens(term)))
    if not query_tokens:
        raise LookupError("query contains no usable ASCII alphanumeric tokens")

    grouped: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    seen: set[str] = set()
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise LookupError(f"entries[{i}] must be an object")
        ident = entry.get("id")
        category = entry.get("category")
        text = entry.get("text")
        keywords = entry.get("keywords", [])
        if not isinstance(ident, str) or not ident or ident in seen:
            raise LookupError(f"entries[{i}].id must be unique and non-empty")
        if not isinstance(category, str) or not category:
            raise LookupError(f"entries[{i}].category must be non-empty")
        if not isinstance(text, str) or not text.strip():
            raise LookupError(f"entries[{i}].text must be non-empty")
        if not isinstance(keywords, list) or not all(isinstance(item, str) for item in keywords):
            raise LookupError(f"entries[{i}].keywords must be a string array")
        seen.add(ident)
        text_tokens = tokens(text)
        keyword_tokens = [token for keyword in keywords for token in tokens(keyword)]
        overlap = sum(text_tokens.count(term) for term in query_tokens)
        keyword_overlap = sum(keyword_tokens.count(term) for term in query_tokens)
        phrase = " ".join(query_tokens)
        phrase_bonus = 2 if len(query_tokens) > 1 and phrase in " ".join(text_tokens) else 0
        score = overlap + 2 * keyword_overlap + phrase_bonus
        if score <= 0:
            continue
        grouped[category].append({
            "id": ident,
            "score": score,
            "text": text,
            "keywords": keywords,
            "source": entry.get("source"),
            "relationship": entry.get("relationship"),
        })

    for rows in grouped.values():
        rows.sort(key=lambda row: (-row["score"], row["id"]))
        del rows[per_category:]

    return {
        "status": "PASS",
        "operation": "query",
        "query_tokens": query_tokens,
        "categories": {category: grouped[category] for category in sorted(grouped)},
        "limitations": [
            "Lexical retrieval proposes candidates; it does not decide creative relevance.",
            "Inspect returned text/source context before converting a candidate into a direction.",
            "ASCII tokenisation can miss language-specific morphology and non-Latin scripts."
        ]
    }

def self_test() -> dict[str, Any]:
    fixture = {"entries": [
        {"id": "m1", "category": "motion", "text": "A delayed signal blooms after impact.", "keywords": ["signal", "response"], "source": "motion-note"},
        {"id": "m2", "category": "material", "text": "Surface bloom under grazing light.", "keywords": ["surface"], "source": "material-note"},
        {"id": "m3", "category": "narrative", "text": "A warning signal returns as a consequence.", "keywords": ["warning"], "source": "story-note"}
    ]}
    result = query(fixture, ["signal"], 2)
    checks = {
        "groups": sorted(result["categories"]) == ["motion", "narrative"],
        "source_preserved": result["categories"]["motion"][0]["source"] == "motion-note",
        "unmatched_excluded": "material" not in result["categories"],
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("query", help="retrieve related vocabulary candidates")
    p.add_argument("index", type=Path, help="JSON file with an entries array")
    p.add_argument("--term", action="append", required=True, help="subject term or phrase; repeat as needed")
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument("--output", type=Path)
    sub.add_parser("self-test", help="run deterministic built-in fixtures")
    return parser

def main() -> int:
    args = build_parser().parse_args()
    try:
        result = self_test() if args.command == "self-test" else query(load(args.index), args.term, args.per_category)
        payload = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        output = getattr(args, "output", None)
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(payload, encoding="utf-8")
        print(payload, end="")
        return 1 if result["status"] == "FAIL" else 0
    except LookupError as exc:
        print(json.dumps({"status": "FAIL", "operation": getattr(args, "command", None), "error": str(exc)}, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())