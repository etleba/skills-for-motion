#!/usr/bin/env python3
"""Check the repository rules that `claude plugin validate` does not.

Standard library only; works on Linux, macOS and Windows.

    python tools/check_skills.py            # errors exit 1, warnings do not
    python tools/check_skills.py --strict   # warnings also exit 1
    python tools/check_skills.py --json report.json

Errors: the two manifests disagree on `version`; a SKILL.md has no valid frontmatter;
`name` is not lowercase-hyphen, is over 64 characters or differs from its folder;
`description` is empty, over 1024 characters or has no "use when" or "not for" part;
`license` is missing; an entry-point script has no self-test spelling at all; a SKILL.md
is nested below skills/<name>/ (it never loads but ships); a plugin's requirements.txt is
missing or differs from the repository's.
Warnings: SKILL.md over 500 lines; a file in references/ or assets/ that SKILL.md
(or another reference) never mentions.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def parse_frontmatter(text: str) -> dict[str, str] | None:
    m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return None
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        k = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if not k:
            continue
        v = k.group(2).strip()
        if v[:1] == '"' and v[-1:] == '"' and len(v) >= 2:
            try:
                v = json.loads(v)
            except ValueError:
                v = v[1:-1]
        elif v[:1] == "'" and v[-1:] == "'" and len(v) >= 2:
            v = v[1:-1].replace("''", "'")
        out[k.group(1)] = v
    return out


def check(root: Path) -> tuple[list[str], list[str], dict]:
    errors: list[str] = []
    warnings: list[str] = []
    info: dict = {"skills": 0, "scripts": 0}

    versions = {}
    for rel in [".claude-plugin/marketplace.json"] + [p.relative_to(root).as_posix() for p in sorted(root.glob("plugins/*/.claude-plugin/plugin.json"))]:
        try:
            d = json.loads((root / rel).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"{rel}: cannot read ({exc})")
            continue
        if rel.endswith("marketplace.json"):
            for pl in d.get("plugins", []):
                versions[f"{rel} ({pl.get('name')})"] = pl.get("version")
        else:
            versions[rel] = d.get("version")
    if len({str(v) for v in versions.values()}) > 1 or None in versions.values():
        errors.append("versions differ or are missing: " + ", ".join(f"{k}={v}" for k, v in versions.items()))
    info["versions"] = versions

    for skill_md in sorted(root.glob("plugins/*/skills/*/SKILL.md")):
        skill_dir = skill_md.parent
        rel = skill_md.relative_to(root).as_posix()
        info["skills"] += 1
        text = skill_md.read_text(encoding="utf-8")
        fm = parse_frontmatter(text)
        if fm is None:
            errors.append(f"{rel}: no frontmatter between --- lines")
            continue
        name, desc = fm.get("name", ""), fm.get("description", "")
        if not NAME_RE.match(name) or len(name) > 64:
            errors.append(f"{rel}: name {name!r} must be lowercase letters, digits and single hyphens, at most 64 characters")
        if name != skill_dir.name:
            errors.append(f"{rel}: name {name!r} does not match its folder {skill_dir.name!r}")
        if not desc.strip():
            errors.append(f"{rel}: description is empty")
        elif len(desc) > 1024:
            errors.append(f"{rel}: description is {len(desc)} characters (limit 1024)")
        else:
            low = desc.lower()
            if not re.search(r"\buse (when|for|this|to)\b|\bwhen\b", low):
                errors.append(f"{rel}: description does not say when to use the skill")
            if not re.search(r"\bnot for\b|\bdo not use\b|\bnot use\b|\bnot to be used\b|\bnot (a|the) skill for\b", low):
                errors.append(f"{rel}: description does not say when not to use the skill")
        if not fm.get("license", "").strip():
            errors.append(f"{rel}: license is missing")
        lines = len(text.splitlines())
        if lines > 500:
            warnings.append(f"{rel}: {lines} lines (aim for under 500)")

        corpus = text
        for ref in skill_dir.glob("references/**/*.md"):
            corpus += "\n" + ref.read_text(encoding="utf-8", errors="replace")
        for sub in ("references", "assets"):
            for f in sorted((skill_dir / sub).rglob("*")):
                if f.is_file() and f.name not in corpus and f.stem not in corpus:
                    warnings.append(f"{f.relative_to(root).as_posix()}: not mentioned in SKILL.md or its references")

        for script in sorted((skill_dir / "scripts").glob("*.py")):
            if script.name.startswith("_"):
                continue
            info["scripts"] += 1
            src = script.read_text(encoding="utf-8", errors="replace")
            for helper in re.findall(r"^\s*(?:from|import)\s+(_\w+)", src, re.M):  # shared helpers may define the flag
                hp = script.parent / f"{helper}.py"
                if hp.exists():
                    src += "\n" + hp.read_text(encoding="utf-8", errors="replace")
            if not re.search(r"""["']--?self-test["']|add_parser\(\s*["']self-test["']""", src):
                errors.append(f"{script.relative_to(root).as_posix()}: no self-test (--self-test flag or self-test subcommand)")
    if not info["skills"]:
        errors.append("no SKILL.md found under plugins/*/skills/*/")

    # A SKILL.md below skills/<name>/ never loads as a skill, but it still ships with the plugin.
    for stray in sorted(root.glob("plugins/*/skills/*/*/**/SKILL.md")):
        errors.append(f"{stray.relative_to(root).as_posix()}: nested SKILL.md does not load as a skill but ships with the plugin")

    # Installers get only the plugin folder, so each plugin carries its own copy of requirements.txt.
    root_req = root / "requirements.txt"
    if root_req.is_file():
        for plugin in sorted(root.glob("plugins/*/.claude-plugin/plugin.json")):
            req = plugin.parent.parent / "requirements.txt"
            rel = req.relative_to(root).as_posix()
            if not req.is_file():
                errors.append(f"{rel}: missing (copy requirements.txt into the plugin)")
            elif req.read_bytes() != root_req.read_bytes():
                errors.append(f"{rel}: differs from requirements.txt (copy it again)")
    return errors, warnings, info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    ap.add_argument("--strict", action="store_true", help="warnings also fail")
    ap.add_argument("--json", type=Path, metavar="FILE", help="write the report as JSON")
    a = ap.parse_args(argv)
    errors, warnings, info = check(a.root.resolve())
    for w in warnings:
        print(f"warning: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"{info['skills']} skills, {info['scripts']} entry-point scripts: {len(errors)} error(s), {len(warnings)} warning(s)")
    if a.json:
        a.json.write_text(json.dumps({"errors": errors, "warnings": warnings, **info}, indent=1), encoding="utf-8")
    return 1 if errors or (a.strict and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
