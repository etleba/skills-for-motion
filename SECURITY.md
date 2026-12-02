# Security policy

## Supported versions

Security fixes go to the latest 1.x release.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private vulnerability reporting: open the repository's Security tab and choose "Report a vulnerability".

Reports about security are looked at before other issues. One maintainer answers on a best-effort basis; there is no guaranteed response time, and security reports come first. The maintainer will agree a disclosure date with you.

For anything that is not a vulnerability, see [SUPPORT.md](SUPPORT.md) (questions go to GitHub Discussions, bugs to GitHub Issues) and [CONTRIBUTING.md](CONTRIBUTING.md).

## What this project is, for scoping a report

Skills for Motion is a set of Markdown instructions for coding agents plus Python scripts. It is not a service and has no server component. As of v1.0.0, from reading the code and running its self-tests:

- The scripts run locally, in whatever process your agent or you start. They read files you point them at and write output files to paths you give them. Scripts that write files take an explicit output path and, according to the skill instructions, do not overwrite without `--force`; this was not audited across all 331 scripts.
- 27 Python files in the skills use `subprocess` (24 entry points and 3 helper modules). `tools/run_self_tests.py` does too, and so does `tools/widget/build_widget.py`, which starts `tools/run_self_tests.py`. No call uses `shell=True`. They start these local programs: `ffmpeg` and `ffprobe` (19 of the 27 files); `git` (`animating-logos/scripts/repository_signal_extract.py`); the Python interpreter (for example `coordinate-motion/scripts/workspace.py`, which runs other scripts' self-tests); and a locally installed Chrome, Edge or Chromium (`making-motion-interactive/scripts/browser_frame_capture.py`, `making-motion-accessible/scripts/rendered_state_check.py` and `coordinate-motion/scripts/overlay_export.py`), driven over its DevTools protocol. File paths and options you supply are passed to those programs.
- Five scripts run a command that you give them, by design, without a shell: `simulating-physics/scripts/inverse_parameter_search.py` (the `argv` of its JSON input), `animating-procedurally/scripts/parameter_study.py` and `experimenting-with-motion/scripts/experiment_design.py` (`run --command`), `animating-procedurally/scripts/frame_manifest.py` (`--command`) and `generating-with-ai/scripts/renderer_adapter.py` (the command given after its options). Treat the input files and arguments of these five like code: do not feed them input you do not trust.
- Network access: no script opens a connection to an external host itself. A search of the scripts found two that call `urllib.request.urlopen`, both against `127.0.0.1` (the local browser's debugging port): `making-motion-accessible/scripts/rendered_state_check.py` and `making-motion-interactive/scripts/browser_frame_capture.py`. `browser_frame_capture.py` accepts an http(s) `--url`, or a local HTML file, and the browser it starts loads that page, so it fetches whatever URL you give it (it also starts the browser with `--allow-file-access-from-files`). The scripts make no other network connections: none downloads code or data, and none uses `curl`, `wget` or `pip install`. This is a static search, not a network capture; in addition, all 331 self-tests pass in a network namespace with loopback only and no external route (2 December 2026), so no self-test needs the network. Real inputs and modes other than the self-tests were not run that way. The demo banner's build opens no network connections either; it is not part of the plugin. The agent that runs the skills may of course use the network on its own.
- No telemetry: no script or plugin component sends usage data. The plugin has no hooks, agents or MCP servers. (The third-party `npx skills add` installer documents its own anonymous telemetry, which you can disable with `DISABLE_TELEMETRY=1`; that is not part of this project.)
- No credentials, tokens or secrets are needed or stored. A scan of the repository and its history before release found none.

## What is in scope

Reports are welcome about: a script that can be made to execute unintended commands (other than the command you deliberately give the five scripts above) or write outside the output path from crafted input; an instruction in a `SKILL.md` or reference that would lead an agent to do something unsafe; a committed secret.

## What is out of scope

- Behaviour of your agent host, ffmpeg, a browser or Python packages the scripts call. Report those upstream.
- Commands you pass to the five command-running scripts, and pages you open with `browser_frame_capture.py --url`.
- Content produced by running the skills (for example a flash-screening result): see the limits stated in the README. These are correctness questions, so open a normal issue.

Dependency advisories, checked with pip-audit 2.10.1 on 2 December 2026: the newest versions `requirements.txt` resolves to on Python 3.13 (numpy 2.5.5, Pillow 13.0.0, SciPy 1.18.1, fontTools 4.69.1, imageio-ffmpeg 0.8.2) have no known advisories, and neither do the lower bounds of numpy, SciPy, fontTools and imageio-ffmpeg. Pillow 12.3, the newest Pillow that installs on Python 3.10, has 42 known advisories, all fixed in Pillow 13.0, which needs Python 3.11; Python 3.10 itself reached end of life on 1 October 2026. The scripts open images you point them at, so use Python 3.11 or newer with Pillow 13 for images you did not make. To check again: `pip-audit -r requirements.txt`.
