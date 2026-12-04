# Installing on other hosts

Version described: 1.0.0. Host details were read on 21 November 2026 from the sources linked below. Hosts change; check the host's own documentation if a step fails.

Every route is marked with one of three labels:

- **Validated here**: run against this pack by the maintainer's tooling.
- **Used by the maintainer**: the maintainer uses the plugin there day to day; no automated check runs there.
- **Documented by the host, not tested with this pack**: the host's documentation says it loads `SKILL.md` folders or installs from a repository. The commands are taken from those pages, not run against this pack.

Only Claude Code has anything validated, and only the following:

- `claude plugin validate` passes on the marketplace and on the plugin in CI with Claude Code 2.1.334, including `--profile directory --strict` (job "plugin validate and repository rules" in the [CI run on the release commit `9b1d30c`](https://github.com/etleba/skills-for-motion/actions/runs/46999045859)).
- The terminal commands `claude plugin marketplace add` and then `claude plugin install skills-for-motion@skills-for-motion` installed plugin 1.0.0 with 24 skills from GitHub on 4 December 2026, on Windows 11 with Claude Code 2.1.334 and a fresh configuration folder each time, both unpinned (`etleba/skills-for-motion`, which follows `main`: it fetched `main` at `87b59a6`, one commit after the v1.0.0 tag) and pinned (`etleba/skills-for-motion#v1.0.0`, which fetched the tag's commit `9b1d30c`).
- The `skills` CLI installed the 24 skills for Claude Code once on Windows 11 (see its section below).

The 4 December runs are recorded in [run-records-2026-12-04.md](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md) (runs 1 to 3). The `/plugin` slash-command form was not run, and the GitHub-hosted form was not run on Linux or macOS. The maintainer also uses the plugin in claude.ai and Cowork (**used by the maintainer**).

The skills follow the open Agent Skills format ([specification](https://agentskills.io/specification)): a `SKILL.md` with `name` and `description` front matter, plus optional `scripts/`, `references/` and `assets/`. The pack also sets `license` and `compatibility` in each `SKILL.md`; `compatibility` declares the Python version, packages and binaries that skill's scripts need.

**Platforms.** CI runs the self-tests on Linux, Windows and macOS under Python 3.10 and 3.13; all 331 passed on 2 December 2026 ([self-test runs](https://github.com/etleba/skills-for-motion/actions/workflows/self-test.yml)). A static scan found no unguarded POSIX-only code, so the scripts are written to be portable. No script opens a connection to an external host itself ([SECURITY.md](../SECURITY.md)).

## The layout you need to know

The skills live at `plugins/skills-for-motion/skills/<name>/`, not at the repository root. Hosts that scan fixed folders (such as `.agents/skills`) need the 24 folders copied there, or a path given. Install all 24 side by side: `coordinate-motion` finds the other skills by taking the parent of its own folder as the library root, and that has not been tested when skills load one at a time (for example single-skill uploads).

## Claude Code

Status: **validated here** for the terminal `claude plugin marketplace add` and `claude plugin install` lines (from GitHub, unpinned and `#v1.0.0`, on Windows only), see above. The `/plugin` lines, `--scope project`, `update` and `--plugin-dir` were not run.

```text
/plugin marketplace add etleba/skills-for-motion
/plugin install skills-for-motion@skills-for-motion
```

```bash
claude plugin marketplace add etleba/skills-for-motion
claude plugin install skills-for-motion@skills-for-motion
claude plugin install skills-for-motion@skills-for-motion --scope project    # prompts collaborators; untested
claude plugin marketplace add etleba/skills-for-motion#v1.0.0                # pin a tag
claude plugin update skills-for-motion@skills-for-motion                     # third-party marketplaces do not auto-update by default; untested
claude --plugin-dir ./skills-for-motion/plugins/skills-for-motion            # one session only; untested
```

The one-step form `claude plugin install skills-for-motion --marketplace etleba/skills-for-motion` is documented for Claude Code 2.1.292 and later. Sources: [discover plugins](https://code.claude.com/docs/en/discover-plugins), [skills](https://code.claude.com/docs/en/skills), [plugin marketplaces](https://code.claude.com/docs/en/plugin-marketplaces). Read 2026-11-21.

### Without the plugin system (plain copy)

Works in any host that reads a skills folder. Skill names are then not namespaced: invoke `/<name>`.

```bash
git clone https://github.com/etleba/skills-for-motion
mkdir -p ~/.claude/skills            # or .claude/skills inside a project
cp -R skills-for-motion/plugins/skills-for-motion/skills/* ~/.claude/skills/
```

Status: **documented by the host, not tested with this pack** (copying into `~/.claude/skills` is described in the Claude Code skills page above). For other hosts replace the destination with the folder in the table below.

## Cross-host: the `skills` CLI

Status: **validated here** for the first command below only, on Windows only ([run records](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md), run 3); the other commands are **documented by the tool, not tested with this pack**. On 4 December 2026 that command, run in an empty directory on Windows 11 (Node.js v26.13.1, npx 11.20.0), wrote the 24 skills into `.claude/skills` in that directory and a `skills-lock.json` recording ref `v1.0.0` and commit `9b1d30c`. The version of the `skills` package that `npx` fetched in that run was not recorded. `-y -a claude-code` skips the interactive prompts; the interactive form, other agents, Linux and macOS were not run. Its discovery logic was read from its source (vercel-labs/skills at commit 57217cf, package 1.9.0, needs Node.js 22.20 or later). By that reading it finds this pack through the marketplace entry's local `source` and lists 24 skills.

```bash
# Run on 4 December 2026, Windows 11 (cmd), in an empty directory: installs the 24 skills for Claude Code
npx --yes skills add etleba/skills-for-motion@v1.0.0 -y -a claude-code
# Untested with this pack:
npx skills add etleba/skills-for-motion --list
npx skills add etleba/skills-for-motion --skill '*' -a claude-code -a codex -a cursor -a github-copilot -a gemini-cli -a opencode
npx skills add etleba/skills-for-motion@v1.0.0 --skill '*'      # pinned; untested
```

By default it symlinks each agent's folder to one copy; add `--copy` to copy. It sends anonymous telemetry unless `DISABLE_TELEMETRY=1` or `DO_NOT_TRACK=1` is set; that is the tool's behaviour, not this pack's. Source: [github.com/vercel-labs/skills](https://github.com/vercel-labs/skills), read 2026-11-21.

`gh skill install etleba/skills-for-motion --all --agent github-copilot --scope user` (GitHub CLI 2.90.0 or later, public preview) is a second cross-host route; whether it finds skills under `plugins/skills-for-motion/skills/` was not tested.

## Per-host notes

All rows except Claude.ai, desktop and Cowork: **documented by the host, not tested with this pack**, read 2026-11-21.

| Host | Where the skills go, or the command | Source |
|---|---|---|
| Claude.ai, desktop, Cowork (**used by the maintainer**) | Customize > Plugins > Add marketplace, enter `etleba/skills-for-motion`; or zip one skill folder and upload under Customize > Skills. Code execution must be on. | [how-to](https://claude.com/docs/skills/how-to), [support](https://support.claude.com/en/articles/12512180-using-skills-in-claude) |
| Claude API | Upload each skill through the Skills API, then reference by `skill_id`. See limits below. | [skills guide](https://platform.claude.com/docs/en/build-with-claude/skills-guide) |
| Claude Agent SDK | `.claude/skills`, or the `plugins` option with the plugin folder. | [SDK skills](https://code.claude.com/docs/en/agent-sdk/skills) |
| OpenAI Codex | `.agents/skills` (or `~/.agents/skills`), for example via `npx skills add ... -a codex`; invoke with `$<skill-name>`. | [Codex skills](https://learn.chatgpt.com/docs/build-skills) |
| GitHub Copilot | `gh skill install` (above), or `.github/skills`, `.claude/skills`, `.agents/skills`. Copilot CLI documents a marketplace route (`copilot plugin marketplace add etleba/skills-for-motion`); whether it accepts this repository's plugin manifest is unconfirmed. | [about skills](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) |
| Cursor | `.cursor/skills` or `.agents/skills`; also reads `.claude/skills`. No Cursor plugin manifest is included. | [Cursor skills](https://cursor.com/docs/context/skills) |
| Gemini CLI | `gemini skills install https://github.com/etleba/skills-for-motion.git --path plugins/skills-for-motion/skills --scope user --consent`. The documentation describes `--path` as the folder of one skill, so installing all 24 this way is inferred from source, not documented. | [Gemini CLI skills](https://geminicli.com/docs/cli/skills/) |
| Antigravity | `.agents/skills` then `/skills reload`. | [skills](https://antigravity.google/docs/skills.md) |
| OpenCode | `.opencode/skills`, `.claude/skills` or `.agents/skills`. | [OpenCode skills](https://opencode.ai/docs/skills/) |
| Amp | `amp skill add etleba/skills-for-motion`; handling of the nested `plugins/` folder is unconfirmed. | [Amp skills](https://ampcode.com/docs/customize/skills) |
| Goose | `~/.agents/skills` or `.agents/skills`. | [Goose skills](https://goose-docs.ai/docs/guides/context-engineering/using-skills) |
| Windsurf / Devin Local | `.devin/skills`, `.agents/skills` or `.windsurf/skills`. | [customizations](https://docs.devin.ai/desktop/devin-local/customizations.md) |
| Kiro | IDE import from a GitHub URL pointing at one skill folder, one at a time. | [Kiro skills](https://kiro.dev/docs/skills/) |
| Roo Code | `.roo/skills` or `.agents/skills`. | [Roo Code skills](https://roocodeinc.github.io/Roo-Code/features/skills/) |
| Cline | `.cline/skills` or `.claude/skills`. | [Cline skills](https://docs.cline.bot/customization/skills) |

## Limits that matter for this pack

- **Claude API: at most 20 skills per request.** The pack has 24, so you must choose which to attach. The API's code execution sandbox has no network access and no package installs, and only its listed libraries; scripts needing fontTools, imageio-ffmpeg, `ffmpeg` or a browser cannot run there. Scripts that need only numpy, Pillow or SciPy are expected to run; this was not tested. The scripts need Python 3.10 or newer, which that sandbox may not provide.
- **OpenAI Codex: catalogue length.** Codex limits the initial skill list to about 2% of context, or 8,000 characters when the context size is unknown, and shortens descriptions first. The 24 descriptions total 14,853 characters, so some may be shortened. Claude Code has a similar listing budget (1% of context).
- **Sandboxed hosts and dependencies.** Hosts that run scripts in a sandbox may lack numpy, Pillow, SciPy (required, not optional: 19 scripts crash without it), fontTools, `ffmpeg`, a local Chrome, Edge or Chromium (for browser capture; the bundled scripts do not use Playwright) or network access to install them. In that case the agent can read the skills' instructions and references but cannot run those scripts. See [scripts.md](scripts.md) for which skills need what.
- **claude.ai description length.** One help article gives 200 characters as the limit for a custom skill's description; other Anthropic documentation gives 1,024. This pack's descriptions run from 404 to 901 characters, and an upload to claude.ai was not tried.
- **Updates.** Hosts cache by `version`: changes reach you only when the maintainer raises `version` in both manifests.
