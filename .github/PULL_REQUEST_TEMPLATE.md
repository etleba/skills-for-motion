<!-- Thanks for the pull request. Delete any line that does not apply, and say why in the description if you leave a box unticked. -->

## What this changes and why

<!-- One or two sentences. Link the issue if there is one (Fixes #123). For a new skill or a large change, the issue should already exist: see CONTRIBUTING.md. -->

## Checks

Run these from the repository root. CI runs the same checks, but a green run on your machine saves a round trip.

- [ ] Self-tests pass for every skill I touched: `python tools/run_self_tests.py --skill <skill-name>` (paste the summary line below). If I could not run one, I say which and why.
- [ ] `claude plugin validate .` and `claude plugin validate plugins/skills-for-motion` pass (or I do not have the Claude Code CLI and CI will run them).
- [ ] Each `SKILL.md` I touched keeps its frontmatter valid: `name` is at most 64 characters, lowercase letters, digits and hyphens, and matches its folder; `description` is at most 1024 characters and says when to use the skill and when not to; `license` is present.
- [ ] Every script I added or changed has a self-test (`--self-test`, or a `self-test` subcommand), reads and writes JSON, declares any third-party import, and makes no network request unless the script says so in its help text and docs.
- [ ] Every new reference or asset is linked from the `SKILL.md` that needs it, and no link I touched is broken.
- [ ] `SKILL.md` is under 500 lines, or I explain below why it cannot be.
- [ ] New third-party dependencies are added to `requirements.txt` with a tested lower bound (or I added none).
- [ ] Prose is in British English (colour, behaviour, organise); code, identifiers, file formats and quoted tool output keep their own spelling.
- [ ] Version: this change does **not** need a release yet, or I have noted below that it needs a bump of `version` in both `.claude-plugin/marketplace.json` and `plugins/skills-for-motion/.claude-plugin/plugin.json` (the maintainer does the bump at release time, so do not bump it in your pull request unless asked).
- [ ] I added a line under "Unreleased" in `CHANGELOG.md` if users would notice the change.

## Self-test summary

```text
(paste the last lines of the runner output here)
```

## Notes for the reviewer

<!-- Anything you are unsure about, what you did not test, and anything that needs a decision from the maintainer. -->
