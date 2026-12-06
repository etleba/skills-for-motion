<!--
Instructions for coding agents working in this repository (Claude Code reads it through CLAUDE.md).
Admission test for each line: an agent could not learn it by reading the repo, or would not go and look;
it changes what the agent does; and it holds for every task. CONTRIBUTING.md stays the full human guide.
-->

# Skills for Motion: notes for coding agents

A Claude Code marketplace (`.claude-plugin/marketplace.json`) holding one plugin, `plugins/skills-for-motion/`, of 24 Agent Skills with Python scripts. There is no build step: the checks are the build. [CONTRIBUTING.md](CONTRIBUTING.md) is the full guide for people; this file is what an agent tends to get wrong.

## Checks

Run from the repository root with Python 3.10 or newer and `pip install -r requirements.txt` done; ffmpeg on `PATH` for the video scripts.

- One skill's self-tests: `python tools/run_self_tests.py --skill <skill-name>`. The whole suite takes a few minutes; run it when you touch `tools/`, `requirements.txt` or a helper shared across skills.
- Repository rules: `python tools/check_skills.py`. The one warning about `coordinate-motion/SKILL.md` being over 500 lines is known; any error is yours.
- Manifests: `claude plugin validate .`, `claude plugin validate plugins/skills-for-motion` and `claude plugin validate plugins/skills-for-motion --profile directory --strict`. CI pins Claude Code 2.1.334 (`CLAUDE_CODE_VERSION` in `.github/workflows/self-test.yml`); if you have no CLI, say so and leave these to CI.
- A runner line reading `NOT RUN`, `PARTIAL`, `needs-optional-dep` or `FLAKY` is not a pass. Report it as it is, because the PR template asks for the summary line verbatim.

## Writing scripts and skills

- Code must run on Python 3.10 on Linux, Windows and macOS, because CI tests that matrix: no 3.11+ syntax or modules (`tomllib`, `except*`, `typing.Self`), `pathlib` and `sys.executable` rather than shell commands.
- Every entry-point script (a `.py` in `scripts/` not starting with `_`) needs a `--self-test` flag or `self-test` subcommand that is offline, needs nothing outside the repo, finishes well under a minute and exits non-zero on failure. The runner calls it from a fresh temporary directory, so resolve fixtures relative to `__file__`.
- When a check cannot run because a package or binary is missing, report `NOT RUN` for that check rather than passing silently. Analysis scripts report a `status` of `PASS`, `WARN`, `FAIL` or `NOT RUN`.
- A new third-party dependency goes in **both** `requirements.txt` and `plugins/skills-for-motion/requirements.txt`, kept byte-identical, because installers receive only the plugin folder; `check_skills.py` fails if they differ. Give it a lower bound you actually tested.
- A `SKILL.md` `description` is what an agent reads to choose the skill: at most 1024 characters, saying when to use it and what it is not for, naming the neighbouring skill that owns the excluded work. Its `name` must equal the folder name.
- Every file added to `references/` or `assets/` must be linked from `SKILL.md` or another reference, or no agent will find it.

## Where the repo misleads

- `assets/widget/` is regenerated and committed to `main` by `.github/workflows/widget.yml` after every self-test run. Do not edit it by hand; change `tools/widget/build_widget.py` instead. Those bot commits land on `main` often, so fetch and rebase before pushing.
- Figures in the docs (331 scripts, 24 skills, "331 of 331 pass", tested versions and platforms) are dated observations linked to a CI run or a recorded run, and also appear in the badges under `assets/badges/` and in both manifests. If your change alters one, find every copy with `git grep`, and list them in the PR notes rather than inventing a new observed result.
- Do not change `version` in either manifest; the maintainer bumps both at release time, and users receive an update only when it changes.
- Do not commit rendered films or large binaries: CI fails when the repository archive reaches 45 MiB or any plugin file exceeds 5 MiB. Films are attached to GitHub releases.

## Writing prose

- British English in all prose (colour, behaviour, organise, analyse); code, identifiers, file formats, CSS and quoted tool output keep their own spelling.
- Claim only what a run or check backs, and name the run. The maintainer narrows claims that weren't tested (see the history of `README.md` and `docs/installing.md`), so an unverified "works on Windows" or "faster" will be sent back.
- Add a line under "Unreleased" in `CHANGELOG.md` when users would notice the change.

## Commits and pull requests

- One purpose per pull request, on a branch from `main`. Commit subjects are imperative sentences; the body says why.
- The pull request body follows [.github/PULL_REQUEST_TEMPLATE.md](.github/PULL_REQUEST_TEMPLATE.md) and contains what that template asks for: tick or explain each box and paste the runner's summary line.
- A new skill needs an accepted issue (the "Skill change or new skill" form) before any large work, because new skills are the changes most often declined.
- Security problems go through [SECURITY.md](SECURITY.md), never a public issue or pull request.
- If a self-test looks wrong or the task can't be done as specified, say so in the pull request instead of special-casing the test.
