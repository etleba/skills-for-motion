# Skills for Motion

24 Agent Skills that help motion designers and developers plan, make and check motion design with a coding agent such as Claude Code: kinetic type, logo and data animation, camera, colour, sound sync and encoding, with bundled Python scripts that compute values and check delivered files.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/banner-still.png">
  <img src="assets/banner.webp" alt="Skills for Motion: the italic serif wordmark holds its place while each of the 24 skills rebuilds the world around it, then all 24 at once." width="1200" height="400">
</picture>

<p>
  <a href="docs/skills.md"><img src="assets/badges/skills.svg" alt="Skills: 24. Opens the skill list." width="107" height="28"></a>
  <a href="docs/scripts.md"><img src="assets/badges/scripts.svg" alt="Scripts: 331 entry points. Opens the scripts guide." width="124" height="28"></a>
  <a href="https://github.com/etleba/skills-for-motion/actions/runs/46945113046"><img src="assets/badges/self-tests.svg" alt="Self-tests: 331 of 331 pass on Linux, Windows and macOS, Python 3.10 and 3.13, observed 2 December 2026. Opens the CI run." width="289" height="28"></a>
  <a href="#install"><img src="assets/badges/python.svg" alt="Python: 3.10 or newer; the self-tests pass on 3.10 and 3.13. Opens the requirements." width="137" height="28"></a>
  <a href="CHANGELOG.md"><img src="assets/badges/version.svg" alt="Version: 1.0.0, as declared in the plugin manifests. Opens the changelog." width="142" height="28"></a>
</p>

The banner is a 24-second loop in which each skill rebuilds the same wordmark in turn, from hanging cloth, milled alloy and an oscilloscope trace to a marionette, one dot for each of the 331 scripts and the repository's own badges. Readers who ask for reduced motion see a still frame instead. Each badge's value matches the repository or a CI run, and each links to the page or CI run that backs it. There is also a 60-second launch film with English captions, [on ethanleebarrett.com](https://ethanleebarrett.com/#/skills-for-motion/readme) (desktop browsers) and attached to the [v1.0.0 release](https://github.com/etleba/skills-for-motion/releases/tag/v1.0.0).

**Status:** v1.0.0, a first release by one maintainer, who uses it in Claude Code, claude.ai and Cowork. CI runs every script's self-test on Linux, Windows and macOS under Python 3.10 and 3.13: all 331 passed on 2 December 2026 ([self-test runs](https://github.com/etleba/skills-for-motion/actions/workflows/self-test.yml)), and the strip under [Status and versions](#status-and-versions) shows the latest run. CI also validates the plugin with Claude Code 2.1.334. No third-party use is recorded yet.

## Install

In Claude Code (untested):

```text
/plugin marketplace add etleba/skills-for-motion
/plugin install skills-for-motion@skills-for-motion
```

or from a terminal:

```bash
claude plugin marketplace add etleba/skills-for-motion
claude plugin install skills-for-motion@skills-for-motion
```

The skills then appear as `/skills-for-motion:<skill>`, for example `/skills-for-motion:timing-and-easing`. Updates arrive only when the maintainer raises `version` in both manifests; run `claude plugin update skills-for-motion@skills-for-motion` to fetch them.

CI validates the marketplace and the plugin with Claude Code 2.1.334, including the checks Anthropic's plugin directory runs ([CI run on the v1.0.0 commit](https://github.com/etleba/skills-for-motion/actions/runs/46999045859)).

On 4 December 2026 the terminal commands above were run from an empty Claude Code configuration with Claude Code 2.1.334 on Windows 11, and installed plugin 1.0.0 with 24 skills; the `/plugin` form has not been run ([run records](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md), run 1). They follow `main`, which can move ahead of the release: that day they fetched commit [87b59a6](https://github.com/etleba/skills-for-motion/commit/87b59a6e65493d74b69bbdc0c0dad92a320bfab4), one commit after v1.0.0. To get exactly the v1.0.0 release, add the marketplace with `claude plugin marketplace add etleba/skills-for-motion#v1.0.0` instead; in a separate run that day, from its own empty configuration, it fetched the release commit, [9b1d30c](https://github.com/etleba/skills-for-motion/commit/9b1d30c9b3ac9fa790ac5aa83e5b6905b256aa61), and installed plugin 1.0.0 with 24 skills ([run records](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md), run 2). In a third run, in an empty directory, `npx --yes skills add etleba/skills-for-motion@v1.0.0 -y -a claude-code` wrote the 24 skills under `.claude/skills` in the current directory and recorded v1.0.0 (commit 9b1d30c) in its `skills-lock.json` ([run records](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md), run 3).

The scripts ship inside the installed plugin, and the agent runs them from there. To run a script yourself, use a clone of this repository (see [First use](#first-use)).

**Requirements** (for the bundled scripts; the skills themselves are Markdown and need nothing):

- Python 3.10 or newer: `requirements.txt` asks for `Pillow>=12.3`, and Pillow 12.3.0 needs Python 3.10 or newer according to its PyPI metadata; installing on 3.9 was not tried. Some systems call the interpreter `python3`; use that name wherever this README says `python`.
- The packages in [`requirements.txt`](requirements.txt): numpy, Pillow and SciPy are required (19 scripts crash without SciPy); fontTools and imageio-ffmpeg are needed only by specific scripts. The lower bounds in the file (numpy 1.26, Pillow 12.3, SciPy 1.11, fontTools 4.60.2, imageio-ffmpeg 0.4.9) pass every self-test on Python 3.10 and have no known advisories, except Pillow 12.3, the newest Pillow for Python 3.10: its known advisories are fixed in Pillow 13, which needs Python 3.11 (see [SECURITY.md](SECURITY.md)).
- `ffmpeg` and `ffprobe` on your `PATH` for some encode and decode scripts. Without them, four `coordinate-motion` self-tests (`cut_detect`, `delivery_spec`, `overlay_export`, `review_sheet`) exit 1 with a "NOT RUN" error; the runner lists them as needs-optional-dep, and only `--strict` fails the run.
- A locally installed Chrome, Edge or Chromium for browser capture, found automatically; `browser_frame_capture.py` also takes `--browser` or `BROWSER_EXE`, and `rendered_state_check.py` reads `BROWSER`. The bundled scripts do not use Playwright. `lpips`, `torch` and `DISTS` are optional and not installed by default; `image_similarity.py` reports those checks as NOT RUN without them.

Each skill's `SKILL.md` declares its own needs in its `compatibility` field, and [docs/scripts.md](docs/scripts.md) tabulates them and what still runs without the packages.

**Platforms.** CI runs the self-tests on Linux, Windows and macOS under Python 3.10 and 3.13, and a clean run on Windows 11 with Python 3.15 also passed all 331. The browser-capture self-tests sometimes pass only on retry. A static scan found no unguarded POSIX-only code, so the scripts are written to be portable, but that is not a test.

**Network.** No script opens a connection to an external host itself. `browser_frame_capture.py` accepts an http(s) `--url`, and the browser it starts loads that page. Some scripts start local programs, and five run a command that you give them: see [SECURITY.md](SECURITY.md).

Other agents (Codex, Copilot, Cursor, Gemini CLI and others), copying the folders by hand, and the `npx skills add` route: see [docs/installing.md](docs/installing.md).

## First use

You do not call the skills by name. Describe the job and the agent picks a skill from its description. Two examples:

- "Plan a 5-second logo sting for this SVG, with a reduced-motion version." The agent should reach for `coordinate-motion`, which plans the project across the specialists.
- "Is `cubic-bezier(0.2, 0, 0, 1)` a good reveal easing? Show me how it starts and settles." The agent should reach for `timing-and-easing` and run one of its scripts.

You can also run a script yourself, from a clone of this repository. Many scripts read a JSON file and print JSON; others are subcommand tools that take files, frame folders or options and write SVG, frames or encodes. Every script has `--help` and a self-test (`--self-test`; eight use a `self-test` subcommand instead).

These commands were run on Windows 11 in Cygwin's bash (GNU bash 5.3.15, x86_64-pc-cygwin) with the Windows build of Python 3.15.2, whose virtual environments keep their activation script in `.venv/Scripts` ([run records](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md), run 5); other bash builds on Windows, including Git for Windows' bash, are untested. On Linux and macOS, use `source .venv/bin/activate` as the fourth line instead; that route has not been run from a clean environment.

If the activation line does not match your system, bash cannot find the script: on Windows, `source .venv/bin/activate` reported `.venv/bin/activate: No such file or directory` ([run records](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md), run 4). Before you run the `pip` line, run the activation line again with the path for your system, `source .venv/bin/activate` on Linux and macOS or `source .venv/Scripts/activate` in bash on Windows. If pip has already run, activate the environment and run the `pip` line again.

```bash
git clone https://github.com/etleba/skills-for-motion.git
cd skills-for-motion
python -m venv .venv
source .venv/Scripts/activate          # Linux/macOS (untested): source .venv/bin/activate; Windows PowerShell (untested): .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

This script uses only the standard library, so it also runs before the packages are installed:

```bash
echo '{"x1":0.2,"y1":0,"x2":0,"y2":1,"samples":21}' > ease.json
python plugins/skills-for-motion/skills/timing-and-easing/scripts/bezier_profile.py ease.json --pretty
```

On Windows, write the file with `Set-Content` instead: Windows PowerShell 5.1's `echo ... >` saves UTF-16, which the scripts cannot read, and `cmd` keeps the single quotes.

```powershell
Set-Content -Encoding ascii ease.json '{"x1":0.2,"y1":0,"x2":0,"y2":1,"samples":21}'
python plugins/skills-for-motion/skills/timing-and-easing/scripts/bezier_profile.py ease.json --pretty
```

Output, an excerpt of the real JSON (192 lines; `...` marks what is trimmed), from the bash commands above in a fresh clone on Windows 11 with Python 3.15.2 on 4 December 2026, at commit 87b59a6, one commit after v1.0.0 ([run records](https://github.com/etleba/skills-for-motion/releases/download/v1.0.0/run-records-2026-12-04.md), run 6):

```json
{
  ...
  "findings": [],
  "mode": "css-cubic-bezier",
  "output_range": [
    0.0,
    1.0
  ],
  "peak_acceleration": 40.55722494411133,
  "peak_velocity": 3.7499999999999996,
  "samples": [
    ...
    {
      "acceleration": -10.305460993047696,
      "derivative_method": "analytic",
      "input_progress": 0.25,
      "output_progress": 0.6072203620726822,
      "parameter_t": 0.5719774376760318,
      "velocity": 1.841638297914309
    },
    ...
  ],
  "status": "PASS",
  "tool": "bezier_profile"
}
```

Read it as: by a quarter of the way through the time (`input_progress` 0.25), this curve has done about 61% of the change (`output_progress` 0.6072), and it then settles. `peak_velocity` is the largest of the sampled velocities (here 3.75, at progress 0.1), in output progress per unit of normalised time, not pixels per second. A peak between two samples is missed, so more samples give a closer figure: `"samples":101` gives 4.04. How the scripts work: [docs/scripts.md](docs/scripts.md).

## The 24 skills

One coordinator plans a whole project; 23 specialists each own one area. Details, scripts per skill and when not to use each: [docs/skills.md](docs/skills.md).

| Family | Skill | In one line |
|---|---|---|
| Coordinator | `coordinate-motion` | Runs a whole motion project from brief to delivery by routing work across the 23 specialists. |
| Direction and foundations | `directing-motion` | Sets and carries the concept, visual territories and temporal hierarchy. |
| | `developing-visuals` | Decides and tests what the work should look like: style frames, shape language, handoff. |
| | `experimenting-with-motion` | Compares motion directions through measured experiments. |
| | `timing-and-easing` | Durations, easing, springs, paths and a reusable motion language. |
| Type, logo, graphics and data | `animating-text` | Kinetic type: reading order, glyph form, variable fonts, localisation. |
| | `animating-logos` | Logo reveals, morphs, size ladders and delivery encodes. |
| | `animating-icons-and-badges` | Tiny animated badges, status marks and sparklines for READMEs and interfaces. |
| | `animating-data` | Charts and information graphics animated from real data, with pixel read-back checks. |
| | `designing-motion-graphics` | Titles, explainers and abstract animation: grid, vector, SMIL (SVG's declarative animation) and Lottie craft. |
| Character, frame, 3D and camera | `animating-characters` | Posing, weight, gaze, dialogue, rigging and capture. |
| | `animating-frame-by-frame` | Drawn, cut-out, stop-motion and rotoscoped frames, loops and GIF, APNG and WebP encodes. |
| | `animating-in-3d` | Geometry, cameras, deformers, materials and 3D handoff. |
| | `directing-cameras` | Camera paths, framing, lens, parallax, continuity and venue mapping. |
| Simulation, procedural and AI | `simulating-physics` | Particles, cloth, fluids and rigid bodies as art-directed motion. |
| | `animating-procedurally` | Motion from rules: noise, seeded populations, loops, reproducible frames. |
| | `generating-with-ai` | Conditioning, anchors, drift control and handoff for generated image and video. |
| Colour, look and compositing | `grading-colour-and-light` | Palettes, gradients, grading, HDR transforms and colour-managed output. |
| | `developing-looks` | Locking a look so it survives camera moves, motion and encodes. |
| | `compositing-and-encoding` | Mattes, alpha, tracking, clean-up and decoded encode checks. |
| Sound, edit, interaction and access | `syncing-to-sound` | Motion timed to speech, music or haptics; cue-based playback. |
| | `structuring-and-editing` | Beats, rhythm, transitions, animatics and EDL (edit decision list) or OTIO (OpenTimelineIO) interchange. |
| | `making-motion-interactive` | UI states, scroll effects, runtime budgets and live show control. |
| | `making-motion-accessible` | Flash and vestibular screening, reduced-motion variants, captions and contrast. |

## Why this pack, and what it does not do

The aim is to give the agent a motion designer's decisions to follow (what is the motion for, what must the viewer notice) and scripts that compute values and check delivered files, so it does not have to guess them. Each skill's scripts, references and templates are plain files you can read and change.

It does not:

- include an animation engine, renderer or editor. It builds SVG, frame sequences, JSON, encodes and handoff files; you or the agent bring After Effects, Blender, a browser or ffmpeg for the rest.
- bundle an OCIO (OpenColorIO) or ACES configuration, fonts, LUTs, footage or models. The plugin ships none.
- replace your judgement. The scripts measure; they do not decide whether motion is good, and the skills' guidance has not yet been evaluated by independent users.
- run accessibility checks in `coordinate-motion` unless asked: there they are opt-in, so ask for them in the brief. Used without the coordinator, several specialists apply some limits as rules of their own, for example `animating-icons-and-badges` (no flashing above three per second; badge text at 4.5:1 contrast), `grading-colour-and-light` (text keeps its required contrast in every frame) and `making-motion-interactive` (captured frames are screened for flashing when an effect can flash).

Alternatives you may already know: your host's built-in design or animation skills, engine documentation, and hand work in a motion tool. This pack is not a substitute for them; it is a set of instructions and measurements for the agent to use alongside them.

## Accessibility and the limits of the checks

- The flash check is a screening proxy for WCAG 2.2 success criterion 2.3.1 (three flashes, general and red, in a 10-degree field) on delivered frames. It is not a certified photosensitive-epilepsy analysis and does not make a piece "safe".
- The contrast checks compute the WCAG 2 contrast ratio and APCA-W3 0.0.98G-4g lightness contrast (APCA, the Accessible Perceptual Contrast Algorithm). For WCAG 2.2 conformance claims, use the WCAG ratio; APCA Lc is advisory (a draft candidate for WCAG 3), and the pack reports it for judgement. The checks have not been compared with an independent reference tool in this repository.
- Colour conversion and HDR delivery are implemented in Python and have not been validated against a reference colour tool.
- A passing self-test shows that a script runs and reproduces its own built-in example. It does not show that the script is right for your project. See [docs/scripts.md](docs/scripts.md).

## Status and versions

This is 1.0.0. Security fixes go to the latest 1.x release ([SECURITY.md](SECURITY.md)). Changes are listed in [CHANGELOG.md](CHANGELOG.md) and known limitations in [docs/known-limitations.md](docs/known-limitations.md). New versions are published as [GitHub releases](https://github.com/etleba/skills-for-motion/releases); you can choose to hear about them from the **Watch** menu at the top right of this repository's GitHub page ([GitHub's guide to repository watch settings](https://docs.github.com/en/subscriptions-and-notifications/get-started/configuring-notifications#configuring-your-watch-settings-for-an-individual-repository)).

Self-tests, run by CI on Linux, Windows and macOS under Python 3.10 and 3.13 with the packages in `requirements.txt` and ffmpeg installed: all 331 entry-point scripts passed `--self-test` (one, `image_similarity.py`, reports two optional checks as NOT RUN). Measured earlier on Linux: with the standard library only, 196 passed; with numpy and Pillow only, 305. The full account is in [docs/scripts.md](docs/scripts.md).

The strip below is redrawn by CI after every self-test run on `main` and weekly, from that run's results on Linux, Windows and macOS. A platform with no result is drawn as a hollow dot, never as a pass; the values and their date are in [VALUES.md](assets/widget/VALUES.md). How it works: [tools/widget/README.md](tools/widget/README.md).

<a href="assets/widget/VALUES.md"><picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/widget/widget-still.png">
  <img src="assets/widget/widget.webp" alt="Skills for Motion review strip: the mark lands six frames after the beat; the six stalled frames are cut out one at a time and kept beside the strip, and the replay presses the mark onto paper exactly on the beat. The strip's edge prints the latest observed skill and script counts, self-test results per platform, version and date. Opens the values as text." width="800" height="260">
</picture></a>

To rerun: `python tools/run_self_tests.py` (main options `--skill`, `--workers`, `--timeout` and `--json`; also `--retries`, `--skip-known`, `--strict`, `--list` and `--quiet`, see `--help`). It retries a failure once, reports a pass on retry as FLAKY, and reports PARTIAL when some checks are NOT RUN. The full suite took about 3 minutes on 2 cores (178 to 183 seconds in the final runs). `python tools/check_skills.py` checks the frontmatter limits and that both manifests carry the same version.

## Help and contributing

- Questions: GitHub Discussions. Bugs and requests: GitHub Issues. Details and what to expect: [SUPPORT.md](SUPPORT.md). One maintainer answers on a best-effort basis; there is no guaranteed response time, and security reports come first.
- Security reports: privately, as described in [SECURITY.md](SECURITY.md). Please do not open a public issue.
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT. See [LICENSE](LICENSE). Copyright (c) 2026 Ethan Barrett. The status strip's fonts in `tools/widget/fonts` (Saira and JetBrains Mono) are under the SIL Open Font License 1.1, with each licence beside its font; they are not part of the plugin.
