#!/usr/bin/env python3
"""Check a pull request's description and commit messages against the repository's rules.

Standard library only; works on Linux, macOS and Windows.

    python tools/check_pr_body.py --body-file body.md [--commits-file commits.txt]
    python tools/check_pr_body.py --self-test

The body can also come from the PR_BODY environment variable, which is how CI passes it
(an `env:` value is never parsed by the shell). The commits file holds every commit message
of the pull request, separated by lines that are exactly "---commit---".

Errors (exit 1):
- a link to a private claude.ai page (a project, session, chat or share link) in the
  description or a commit message: they lead nowhere for readers and name private work;
- a `Claude-Session:` commit trailer, which carries such a link;
- an empty description, or one that is missing a `## ` heading of
  .github/PULL_REQUEST_TEMPLATE.md.

Judgement calls (whether an unticked box is explained, whether the description is accurate)
are left to the reviewer; see REVIEW.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md"
COMMIT_SEPARATOR = "---commit---"

# Private claude.ai pages: projects, sessions, chats, shares. Docs on code.claude.com and
# the bare claude.ai home page are fine.
PRIVATE_LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?claude\.ai/"
    r"(?:code/(?:project|session)[^\s)>\]]*|chat/[^\s)>\]]+|project/[^\s)>\]]+|share/[^\s)>\]]+)",
    re.IGNORECASE,
)
SESSION_TRAILER_RE = re.compile(r"^Claude-Session:", re.IGNORECASE | re.MULTILINE)
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def template_headings(template_text: str) -> list[str]:
    return HEADING_RE.findall(COMMENT_RE.sub("", template_text))


def check(body: str, commits: list[str], headings: list[str]) -> list[str]:
    errors: list[str] = []
    visible = COMMENT_RE.sub("", body or "").strip()
    if not visible:
        errors.append("The description is empty: fill in .github/PULL_REQUEST_TEMPLATE.md.")
    else:
        present = {h.strip().lower() for h in HEADING_RE.findall(visible)}
        missing = [h for h in headings if h.strip().lower() not in present]
        if missing:
            errors.append(
                "The description is missing the template's headings: "
                + ", ".join(f"'## {h}'" for h in missing)
                + ". Keep every heading of .github/PULL_REQUEST_TEMPLATE.md."
            )
    for link in sorted(set(m.group(0) for m in PRIVATE_LINK_RE.finditer(body or ""))):
        errors.append(f"The description links a private claude.ai page: {link}")
    for i, message in enumerate(commits, 1):
        subject = message.strip().splitlines()[0] if message.strip() else "(empty)"
        for link in sorted(set(m.group(0) for m in PRIVATE_LINK_RE.finditer(message))):
            errors.append(f"Commit {i} ('{subject}') links a private claude.ai page: {link}")
        if SESSION_TRAILER_RE.search(message):
            errors.append(f"Commit {i} ('{subject}') carries a Claude-Session trailer.")
    return errors


def split_commits(text: str) -> list[str]:
    parts = re.split(rf"^{re.escape(COMMIT_SEPARATOR)}$", text, flags=re.MULTILINE)
    return [p.strip("\n") for p in parts if p.strip()]


def self_test() -> int:
    headings = template_headings(TEMPLATE.read_text(encoding="utf-8"))
    assert headings[:2] == ["What this changes and why", "Checks"], headings
    good = "\n\n".join(f"## {h}\n\ntext" for h in headings)
    cases = [
        ("template followed", good, [], 0),
        ("empty body", "", [], 1),
        ("comment-only body", "<!-- nothing -->", [], 1),
        ("missing heading", good.replace("## Checks", "## Tests"), [], 1),
        ("headings case-insensitive", good.upper().replace("## ", "## "), [], 0),
        ("project link", good + "\nhttps://claude.ai/code/project/chan_01AB?thread=cmsg_1", [], 1),
        ("session link", good + "\n[s](https://claude.ai/code/session_01XYZ)", [], 1),
        ("chat link", good + "\nclaude.ai/chat/0f6e-11", [], 1),
        ("docs link is fine", good + "\nhttps://code.claude.com/docs/en/code-review", [], 0),
        ("home page is fine", good + "\nhttps://claude.ai/", [], 0),
        ("link inside HTML comment still counts", good + "\n<!-- https://claude.ai/code/session_1 -->", [], 1),
        ("session trailer", good, ["Fix\n\nClaude-Session: https://claude.ai/code/session_01"], 2),
        ("co-author trailer is fine", good, ["Fix\n\nCo-Authored-By: Claude <noreply@anthropic.com>"], 0),
    ]
    failed = 0
    for name, body, commits, want in cases:
        got = len(check(body, commits, headings))
        ok = got == want
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {got} error(s), expected {want}")
    joined = f"one\n{COMMIT_SEPARATOR}\ntwo\nlines\n{COMMIT_SEPARATOR}\n"
    ok = split_commits(joined) == ["one", "two\nlines"]
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  commit separator")
    print(f"self-test: {len(cases) + 1 - failed} passed, {failed} failed")
    return 1 if failed else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--body-file", type=Path, help="pull request description (default: $PR_BODY)")
    ap.add_argument("--commits-file", type=Path, help="commit messages separated by ---commit--- lines")
    ap.add_argument("--json", type=Path, help="also write the errors as JSON here")
    ap.add_argument("--self-test", action="store_true", help="run the built-in tests and exit")
    args = ap.parse_args()
    if args.self_test:
        return self_test()

    body = args.body_file.read_text(encoding="utf-8") if args.body_file else os.environ.get("PR_BODY", "")
    commits = split_commits(args.commits_file.read_text(encoding="utf-8")) if args.commits_file else []
    errors = check(body, commits, template_headings(TEMPLATE.read_text(encoding="utf-8")))
    if args.json:
        args.json.write_text(json.dumps({"errors": errors}, indent=2) + "\n", encoding="utf-8")
    for e in errors:
        # GitHub Actions shows ::error lines as annotations on the run.
        print(f"::error::{e}" if os.environ.get("GITHUB_ACTIONS") else f"error: {e}")
    print(f"{len(errors)} error(s) in the description and {len(commits)} commit message(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
