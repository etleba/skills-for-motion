# Support

## Status

Skills for Motion is at v1.0.0, its first release. It is maintained by one person, Ethan Barrett, in his own time, on a best-effort basis.

## Who answers and how fast

The maintainer reads Discussions and Issues. There is no guaranteed response time, and security reports come first. See [SECURITY.md](SECURITY.md) for security reports and [CONTRIBUTING.md](CONTRIBUTING.md) for pull requests.

## What is covered

Best effort, in this order:

1. Security problems in the latest 1.x release.
2. Bugs in the scripts and mistakes in the skills that you can show with an input and the output you got. Please include the skill, the script, the command, your operating system and Python version, and the output of `--self-test` if it fails. Known limitations are listed in [docs/known-limitations.md](docs/known-limitations.md); a report of one of them is still welcome but will not be a surprise.
3. Questions about using the skills.

Not covered: requests for new skills or new engine integrations (you can open an issue, but these are not promised), help with a specific project, and problems in a host other than Claude Code, claude.ai or Cowork that cannot be reproduced with the scripts alone.

## What was tested

- CI validates the marketplace and the plugin with Claude Code 2.1.334: the "plugin validate and repository rules" job passed on the v1.0.0 tag's commit, 9b1d30c ([CI run](https://github.com/etleba/skills-for-motion/actions/runs/46999045859)). Three GitHub-hosted install forms were run on 4 December 2026, on Windows 11 only, and are recorded in the v1.0.0 release's [run records](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md). With Claude Code 2.1.334 and a fresh configuration directory, `claude plugin marketplace add etleba/skills-for-motion` and then `claude plugin install skills-for-motion@skills-for-motion` fetched `main` (commit 87b59a6 at the time) and installed plugin 1.0.0 with 24 skills ([run 1](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md)); the same steps with `etleba/skills-for-motion#v1.0.0` fetched the v1.0.0 tag's commit, 9b1d30c ([run 2](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md)). With Node v26.13.1 and npx 11.20.0, `npx --yes skills add etleba/skills-for-motion@v1.0.0 -y -a claude-code` copied the 24 skills into `.claude/skills` in an empty folder and recorded `v1.0.0` and commit 9b1d30c in `skills-lock.json` ([run 3](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md)). The `/plugin` commands inside Claude Code and the interactive `npx skills add` form were not run.
- The maintainer uses the plugin in Claude Code, claude.ai and Cowork.
- Self-tests: Linux, Windows and macOS, Python 3.10 and 3.13, in CI with the dependencies in `requirements.txt` and ffmpeg installed: all 331 entry-point scripts passed on 2 December 2026 ([self-test runs](https://github.com/etleba/skills-for-motion/actions/workflows/self-test.yml)). A clean run on Windows 11 with Python 3.15 also passed all 331. Python 3.10 is the minimum: `requirements.txt` asks for `Pillow>=12.3`, and [Pillow 12.3.0](https://pypi.org/project/pillow/12.3.0/) needs Python 3.10 or newer according to its PyPI metadata; installing on Python 3.9 was not tried. Full account: [docs/scripts.md](docs/scripts.md).
- The browser-capture self-tests sometimes pass only on retry.
- Not run: hosts other than Claude Code, claude.ai and Cowork. Codex, Copilot, Cursor, Gemini CLI and others document support for the Agent Skills format, but this pack has not been run in them. See [docs/installing.md](docs/installing.md).

## Where to ask

- Questions and ideas: GitHub Discussions.
- Bugs: GitHub Issues.
- Security: private vulnerability reporting, not a public issue.

If the project is no longer maintained, this file will say so with a date.
