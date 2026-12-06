# Contributing to Skills for Motion

Thank you for wanting to help. Skills for Motion is a Claude Code marketplace and plugin of 24 motion-design Agent Skills, written and maintained by one person, Ethan Barrett ([@etleba](https://github.com/etleba)). That shapes everything below: the checks are automatic so that review time goes on judgement, and the promises are small so that they can be kept.

If you only want to **use** the skills or have a question, you do not need this file; see [SUPPORT.md](SUPPORT.md). To report a **security problem**, do not open an issue; see [SECURITY.md](SECURITY.md). Everyone taking part is expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## What helps most

- Reproducible bug reports for a script or a skill's instructions (use the bug report form; it asks for exactly what is needed).
- Fixes for a script that fails on your operating system or Python version. CI runs the self-tests on Linux, Windows and macOS under Python 3.10 and 3.13, so a failure you can reproduce on another version, distribution or setup is worth more than a guess.
- Corrections to references: a wrong figure, a broken link, a specification that has changed. Please link the source.
- Improvements to a skill's instructions that you have tried on real work, with before-and-after output.
- New scripts or new skills, after an issue (see [Proposing a new skill](#proposing-a-new-skill)).

## Set up

You need Python 3.10 or newer and Git. For the scripts that read or write video you also want `ffmpeg` on your path (the `imageio-ffmpeg` package supplies a binary for some scripts; which ones was not checked). A locally installed Chrome, Edge or Chromium is needed only by the browser-capture scripts (such as `making-motion-interactive/scripts/browser_frame_capture.py`); they find it automatically; `browser_frame_capture.py` also takes `--browser` or the `BROWSER_EXE` environment variable, and `rendered_state_check.py` reads a browser path from `BROWSER`. The capture self-test says "NOT RUN" without one. Neither the bundled scripts nor the demo banner's build use Playwright. Chrome 153 headless sometimes leaves the first screenshot after a seek unanswered (seen in this project's Linux test container), so `browser_frame_capture.py` waits 3 s for each answer and asks up to three times in all; see [docs/scripts.md](docs/scripts.md).

```bash
git clone https://github.com/etleba/skills-for-motion.git
cd skills-for-motion

python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

[`requirements.txt`](requirements.txt) lists the third-party packages the scripts use and their lower bounds, which are the lowest versions tried. numpy, Pillow and SciPy are required (19 scripts crash without SciPy); fontTools and imageio-ffmpeg are needed by specific scripts. Everything else the scripts import is in the Python standard library.

Run the checks:

```bash
# Every script's self-test (a few minutes; use --workers to go faster on a bigger machine)
python tools/run_self_tests.py

# Only the skill you are changing
python tools/run_self_tests.py --skill animating-text

# Frontmatter, versions and self-test coverage
python tools/check_skills.py

# Manifest and skill validation (needs the Claude Code CLI: npm install -g @anthropic-ai/claude-code)
claude plugin validate .
claude plugin validate plugins/skills-for-motion
```

The runner exits non-zero if any self-test fails, retries a failure once and reports a pass on retry as `FLAKY`, prints a summary, and says plainly when a self-test could only partly run (`PARTIAL`, some checks NOT RUN) or was skipped for a missing requirement (`--skip-known`). Its main options are `--skill`, `--workers`, `--timeout` and `--json results.json` (which keeps the full detail); there are also `--retries`, `--skip-known`, `--strict`, `--list` and `--quiet` (see `--help`). The full suite takes about 3 minutes on 2 cores. Pull requests are checked by [the same commands in CI](.github/workflows/self-test.yml) on Ubuntu, Windows and macOS with Python 3.10 and 3.13.

## Where to start

1. Pick a skill whose subject you know. Read its `SKILL.md`, run one of its scripts with `--help`, and run its self-tests.
2. Look for issues labelled `good first issue`. An issue carrying that label should say what "done" looks like and point to the files; if one does not, comment and say so, and it will be fixed or the label removed.
3. If there is no suitable issue, open a discussion describing what you would like to do. For a typo, a broken link or a one-line fix, just open a pull request.

Small, single-purpose pull requests are reviewed faster than large ones, and are easier to decline kindly if they do not fit.

## How a skill is organised

Skills live in `plugins/skills-for-motion/skills/<skill-name>/`:

```text
<skill-name>/
  SKILL.md        instructions and frontmatter (name, description, license, compatibility)
  scripts/        Python entry points and _helper modules
  references/     longer reference material, read on demand
  assets/         templates and fixtures the scripts or instructions use
```

### Rules a change must meet

`python tools/check_skills.py` and CI enforce the first group; the second group is checked in review.

**SKILL.md**

- `name`: at most 64 characters, lowercase letters, digits and single hyphens, and identical to the folder name (the [Agent Skills specification](https://agentskills.io/specification) requires this).
- `description`: at most 1024 characters, and it must say **when to use** the skill and **when not to** (name the neighbouring skill that owns the excluded work, where one exists; `tools/check_skills.py` checks only that a "not for" part is present). The description is what an agent reads to decide whether to load the skill, so it is the most important text in the folder.
- `license` is present, and `compatibility` states the Python version, packages and binaries the skill's scripts need (the tool does not check this one; it is checked in review).
- Keep `SKILL.md` under 500 lines where possible; move detail into `references/` and link it. (One skill is currently over: `coordinate-motion/SKILL.md` is 643 lines; shortening it is a welcome contribution.)
- Every file in `references/` and `assets/` is linked from `SKILL.md` or from another reference, so that it can be found.

**Scripts**

- Every entry-point script (every `.py` in `scripts/` whose name does not start with `_`) has a self-test: a `--self-test` flag, or a `self-test` subcommand. The self-test runs offline, needs no files outside the repository, finishes in well under a minute, and fails with a non-zero exit status when a check fails. Files that start with `_` are helpers and are not run.
- Scripts read and write JSON (or a clearly named file format) and give the same result for the same input. Pass the output path explicitly; do not write into the current directory by surprise.
- Third-party imports are declared: listed in the script's docstring or `--help` text, and in `requirements.txt` if they are new. A script that needs an optional package or binary says so and reports `NOT RUN` for the checks it could not make, rather than passing silently.
- No network access unless the script says so in its `--help` text and in the skill's instructions. Self-tests never use the network.
- Standard library paths and `sys.executable`, not shell commands that exist on only one operating system. Python 3.10 is the minimum; avoid newer syntax and modules.

**Prose**

- British English in prose (colour, behaviour, organise, analyse). Code, identifiers, file formats, CSS and quoted tool output keep their own spelling.
- Say what a skill does and does not do. Do not claim a result that no check backs up.

## Proposing a new skill

New skills are the changes most likely to be declined, because every skill adds to what an agent has to choose between. Open an issue with the **Skill change or new skill** form before writing anything large. It asks for:

- three realistic requests no existing skill handles, and why the nearest one does not;
- the proposed `name` and draft `description` (including the "not for" sentence);
- what the scripts would measure, how each self-test would check it, and what they would need installed;
- who will write it.

The maintainer will say yes, no or "start smaller" in the issue. A "yes" is not a promise to merge the finished work, but it is a promise not to waste your time on something that was never going to fit.

## Making a change

1. Fork the repository and create a branch from `main`.
2. Make the change, keeping to one purpose.
3. Run the checks above for what you touched.
4. Open a pull request and fill in the template. It asks you to paste the runner's summary line.
5. Respond to review. Pushing further commits to the same branch is fine; there is no need to squash them.

By contributing you agree that your contribution is licensed under the project's [MIT licence](LICENSE).

### What to expect from review

There is one maintainer, working on this in their own time. One maintainer answers on a best-effort basis; there is no guaranteed response time, and security reports come first. Small pull requests that pass the checks are easier to review than large ones; larger changes and new skills take longer.

Nothing here is a service level. A polite comment on a pull request that has had no reply is welcome and will be read. A change may be declined because it does not fit the project, even if it is good work; the reason will be given. Reviews comment on the work, never the person.

Two automated checks help. The `pr-description` check fails when the description drops a heading of the template, or when the description or a commit message links a private claude.ai page (a project, session, chat or share link) or carries a `Claude-Session:` trailer: those name private work and lead nowhere for readers. Run it yourself with `python tools/check_pr_body.py --body-file description.md`. Claude then reviews the pull request against [REVIEW.md](REVIEW.md) and leaves inline comments and one summary; it runs by itself on pull requests from branches of this repository, and on a pull request from a fork once the maintainer comments `@claude review`. Its comments are suggestions for the maintainer as much as for you, and the maintainer decides. If your change touches security, do not describe the problem in the pull request: use the private route in [SECURITY.md](SECURITY.md).

### Setting up the Claude review (maintainer)

`.github/workflows/claude-review.yml` needs one way to reach Claude; the Claude GitHub App is not needed, because the workflow uses its own short-lived token. Set exactly one of these.

- **Claude subscription** (what this repository uses): in a terminal on your own machine, run `claude setup-token`, sign in in the browser it opens, then run `gh secret set CLAUDE_CODE_OAUTH_TOKEN --repo etleba/skills-for-motion` and paste the token when it asks. Reviews then count against your Claude plan's usage rather than an API bill. The token lasts about a year; repeat both commands when reviews start failing to authenticate.
- **API key:** add a repository secret named `ANTHROPIC_API_KEY` (a key that starts `sk-ant-api`), ideally from a Claude Console workspace with a spend limit.
- **Workload identity federation** (no stored key): in the Claude Console, register the issuer `https://token.actions.githubusercontent.com`, create a service account and a federation rule whose subject starts with `repo:etleba/skills-for-motion:`, then add repository variables (not secrets) `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID` and `ANTHROPIC_SERVICE_ACCOUNT_ID`.

Under Settings, Actions, General, "Approval for running fork pull request workflows from contributors", choose "Require approval for all external contributors", so a fork's other workflow runs wait for you; the review itself never runs a fork's code.

## Versioning and releases

Claude Code and other hosts cache a plugin by its `version`. Users receive an update **only when the version number changes** in the marketplace entry and the plugin manifest, so a merged change reaches no one until the next release. For that reason contributors do not bump the version in a pull request; the maintainer does it at release time.

Release steps (maintainer):

1. `main` is green in CI, and the changes are listed under "Unreleased" in [CHANGELOG.md](CHANGELOG.md).
2. Choose the version number ([Semantic Versioning](https://semver.org/)): a patch for fixes to instructions, references or scripts that change no behaviour users rely on; a minor for new skills, scripts or options; a major for removing or renaming a skill or script, or changing a script's command line or JSON output incompatibly.
3. Set the same `version` in `.claude-plugin/marketplace.json` (the plugin entry) and `plugins/skills-for-motion/.claude-plugin/plugin.json`. `python tools/check_skills.py` fails if they differ.
4. Rename "Unreleased" in the changelog to the version and date.
5. Run `python tools/run_self_tests.py`, `python tools/check_skills.py`, and the three `claude plugin validate` commands in `.github/workflows/self-test.yml` (the last is the directory's own check).
6. Commit, tag `vX.Y.Z`, push, and publish a GitHub release using the changelog entry. Attach rendered films to the release rather than committing them; CI fails if the repository archive reaches 45 MiB.

## Who decides

The maintainer decides what is merged, what is released and what the project does not do, and says why when the answer is no. There is no committee, no voting and no paid support. If you disagree with a decision, say so in the issue with your reasons; you may well be right, and the maintainer will change their mind when they are. If the project grows to have more than one maintainer, this section and a `GOVERNANCE.md` will say who decides what.
