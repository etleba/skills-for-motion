#!/usr/bin/env python3
"""Generate placeholder-safe pseudolocalised strings for layout and direction stress tests."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

TOOL = "pseudolocalise"
TOKEN_RE = re.compile(r"(\{\{.*?\}\}|\{[^{}]+\}|\$\{[^{}]+\}|%\d*\$?[A-Za-z]|<[^<>]+>)")
ACCENTS = str.maketrans({
    "a": "á", "b": "ƀ", "c": "ç", "d": "ď", "e": "ë", "f": "ƒ", "g": "ğ",
    "h": "ħ", "i": "ï", "j": "ĵ", "k": "ķ", "l": "ľ", "m": "ɱ", "n": "ñ",
    "o": "ô", "p": "þ", "q": "ɋ", "r": "ř", "s": "š", "t": "ţ", "u": "ü",
    "v": "ṽ", "w": "ŵ", "x": "ẋ", "y": "ÿ", "z": "ž",
    "A": "Á", "B": "Ƀ", "C": "Ç", "D": "Ď", "E": "Ë", "F": "Ƒ", "G": "Ğ",
    "H": "Ħ", "I": "Ï", "J": "Ĵ", "K": "Ķ", "L": "Ľ", "M": "Ṁ", "N": "Ñ",
    "O": "Ô", "P": "Þ", "Q": "Ɋ", "R": "Ř", "S": "Š", "T": "Ţ", "U": "Ü",
    "V": "Ṽ", "W": "Ŵ", "X": "Ẋ", "Y": "Ÿ", "Z": "Ž",
})


def transform_text(text: str) -> tuple[str, list[str]]:
    parts = TOKEN_RE.split(text)
    protected: list[str] = []
    out: list[str] = []
    for part in parts:
        if not part:
            continue
        if TOKEN_RE.fullmatch(part):
            protected.append(part)
            out.append(part)
        else:
            out.append(part.translate(ACCENTS))
    return "".join(out), protected


def generate(text: str, expansion: float, direction: str) -> dict[str, Any]:
    if not math.isfinite(expansion) or expansion < 0 or expansion > 2:
        raise ValueError("expansion must be between 0 and 2")
    transformed, protected = transform_text(text)
    target_extra = math.ceil(len(text) * expansion)
    filler = (" ·" * math.ceil(target_extra / 2))[:target_extra]
    body = f"⟦{transformed}{filler}⟧"
    if direction == "rtl":
        body = "\u2067" + body + "\u2069"
    elif direction != "ltr":
        raise ValueError("direction must be ltr or rtl")
    actual = (len(body) - len(text)) / max(1, len(text))
    return {
        "tool": TOOL,
        "status": "PASS",
        "source": text,
        "pseudolocalised": body,
        "direction": direction,
        "requested_expansion": expansion,
        "actual_character_expansion": round(actual, 4),
        "protected_tokens": protected,
        "interpretation_boundary": (
            "Pseudolocalisation stresses expansion, placeholder handling and directional "
            "containers. It is not translation, script shaping or cultural validation."
        ),
    }


def emit(obj: dict[str, Any], output: str | None, force: bool = False) -> None:
    payload = json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if output:
        p = Path(output).expanduser().resolve()
        if p.exists() and not force:
            raise ValueError(f"output exists; pass --force to replace it: {p}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)


def self_test() -> dict[str, Any]:
    report = generate("Hello {name}, total %1$s", 0.35, "rtl")
    checks = {
        "placeholder": "{name}" in report["pseudolocalised"],
        "printf": "%1$s" in report["pseudolocalised"],
        "expanded": len(report["pseudolocalised"]) > len(report["source"]),
        "rtl_isolate": report["pseudolocalised"].startswith("\u2067"),
    }
    return {"tool": TOOL, "status": "PASS" if all(checks.values()) else "FAIL", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", nargs="?", help="source string")
    parser.add_argument("--expansion", type=float, default=0.35, help="requested extra character fraction, 0..2")
    parser.add_argument("--direction", choices=("ltr", "rtl"), default="ltr", help="wrap output in an LTR or RTL stress container")
    parser.add_argument("--output", help="optional JSON output path")
    parser.add_argument("--force", action="store_true", help="replace an existing output path")
    parser.add_argument("--self-test", action="store_true", help="run deterministic fixtures")
    args = parser.parse_args()
    try:
        if args.self_test:
            report = self_test()
        else:
            if args.text is None:
                parser.error("text is required unless --self-test is used")
            report = generate(args.text, args.expansion, args.direction)
        emit(report, args.output, args.force)
        return 0 if report.get("status") == "PASS" else 1
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
