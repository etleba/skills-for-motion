# Skills for Motion (plugin)

This plugin adds 24 Agent Skills for motion design to a coding agent: one coordinator, `coordinate-motion`, which plans a whole project, and 23 specialists for areas such as timing and easing, kinetic type, logo and data animation, camera, colour, compositing and encoding, sound sync, interaction and accessibility. The skills carry 331 bundled Python scripts, each with a `--self-test` option, that compute values and check delivered files. The plugin has no agents, hooks or MCP servers, so nothing runs when it loads.

## Install

In Claude Code:

```text
/plugin marketplace add etleba/skills-for-motion
/plugin install skills-for-motion@skills-for-motion
```

Skills appear as `/skills-for-motion:<skill>`, for example `/skills-for-motion:timing-and-easing`. You don't need to call them by name: describe the job and the agent picks a skill from its description. About 3.9k tokens of skill descriptions are always loaded; invoking a skill adds roughly 3.2k to 6.3k tokens, and `coordinate-motion` about 20k (estimates from `claude plugin details`).

## Families

- Coordinator: `coordinate-motion`
- Direction and foundations: `directing-motion`, `developing-visuals`, `experimenting-with-motion`, `timing-and-easing`
- Type, logo, graphics and data: `animating-text`, `animating-logos`, `animating-icons-and-badges`, `animating-data`, `designing-motion-graphics`
- Character, frame, 3D and camera: `animating-characters`, `animating-frame-by-frame`, `animating-in-3d`, `directing-cameras`
- Simulation, procedural and AI: `simulating-physics`, `animating-procedurally`, `generating-with-ai`
- Colour, look and compositing: `grading-colour-and-light`, `developing-looks`, `compositing-and-encoding`
- Sound, edit, interaction and access: `syncing-to-sound`, `structuring-and-editing`, `making-motion-interactive`, `making-motion-accessible`

## Requirements

The scripts ship inside the installed plugin, and the agent runs them from there. They need Python 3.10 or newer with numpy, Pillow and SciPy (all required) and, for specific scripts, fontTools and imageio-ffmpeg; `requirements.txt` in this plugin lists them with the lowest versions tried. Some encode and decode scripts need `ffmpeg` and `ffprobe` on `PATH`, and browser capture needs a locally installed Chrome, Edge or Chromium. Each skill's `SKILL.md` declares its own needs in its `compatibility` field, and a skill whose scripts can't run still loads and gives its guidance.

With the packages installed, all 331 scripts pass `--self-test` in the repository's CI on Linux, Windows and macOS under Python 3.10 and 3.13.

The skills follow the open Agent Skills format. The maintainer uses the plugin in Claude Code, claude.ai and Cowork; other hosts that read the format were not run against this pack. Accessibility checks are opt-in in `coordinate-motion`.

## What the scripts run, send and fetch

Scripts run only when the agent or you start one, with your user's permissions. None is run with a shell.

- **Local programs.** Scripts that encode, decode or inspect media start `ffmpeg` and `ffprobe`. `animating-logos/scripts/repository_signal_extract.py` runs `git log` on a repository folder you give it and reads commit dates and author names from the output. `coordinate-motion/scripts/workspace.py` runs other scripts' self-tests with the current Python.
- **A local browser.** `making-motion-interactive/scripts/browser_frame_capture.py`, `making-motion-accessible/scripts/rendered_state_check.py` and `coordinate-motion/scripts/overlay_export.py` start a headless Chrome, Edge or Chromium and drive it over its DevTools port on `127.0.0.1`. `browser_frame_capture.py` takes an http(s) `--url` or a local HTML file, so the browser loads whatever page you give it, and it starts the browser with `--allow-file-access-from-files`.
- **Commands you supply.** Five scripts run a command that you pass them, by design: `simulating-physics/scripts/inverse_parameter_search.py`, `animating-procedurally/scripts/parameter_study.py`, `animating-procedurally/scripts/frame_manifest.py`, `experimenting-with-motion/scripts/experiment_design.py` and `generating-with-ai/scripts/renderer_adapter.py`. Treat their inputs like code.
- **Network.** No script connects to an external host itself; the only connections are the browser scripts' requests to `127.0.0.1`. All 331 self-tests pass with no external network (loopback only). No script downloads code or data or installs packages, and nothing sends usage data. The optional `lpips` and `DISTS_pytorch` packages, which `generating-with-ai/scripts/image_similarity.py` uses if you install them, may fetch their own model weights.
- **Files.** Scripts read the files you point them at and write to the output paths you give them.

Security reports and the full scope are in [SECURITY.md](https://github.com/etleba/skills-for-motion/blob/main/SECURITY.md).

## More

Full documentation, the skill catalogue, other hosts and the limits of the checks are in the [repository README](https://github.com/etleba/skills-for-motion#readme). Help: [SUPPORT.md](https://github.com/etleba/skills-for-motion/blob/main/SUPPORT.md). Licence: MIT, see [LICENSE](LICENSE).
