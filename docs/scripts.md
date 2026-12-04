# Scripts

Version described: 1.0.0. The skills bundle 331 entry-point scripts (324 in the 23 specialists, 7 in `coordinate-motion`) and 52 shared helper modules (files whose names start with `_`). Per-skill counts are in [skills.md](skills.md).

## How the scripts work

- **Two kinds of script.** Most analysis scripts read a JSON input (a path as a positional argument, or `--input`) and print a JSON result with a `status` of `PASS`, `WARN`, `FAIL` or `NOT RUN`, plus findings and the numbers computed. About half are subcommand tools (run one with `--help` to see its subcommands) that read files or options and write frames, SVG or encodes; some scripts also write files to an explicit output path. By their `--help` output, 154 of the 331 are subcommand tools.
- **`--help`** prints the options and describes the input.
- **`--output PATH`** writes the result to a file (250 scripts list it in their top-level `--help`; 81 do not). Where a script writes files, the skills' instructions say it takes an explicit output path and does not overwrite an existing one without `--force`. That rule is stated in the skills; it was not audited script by script.
- **`--pretty`** indents the JSON (32 scripts list it).
- **`--self-test`** runs a built-in deterministic example. 323 entry points use that flag; 8 (3 in `directing-motion`, 5 in `animating-data`) use a `self-test` subcommand instead.
- **Network.** No script opens a connection to an external host itself. The scripts' own connections are to a local browser's DevTools endpoint on localhost. `browser_frame_capture.py` accepts an http(s) `--url`, and the browser it starts loads that page ([SECURITY.md](../SECURITY.md)).

A real example, run from a clone (Linux, Python 3.13):

```bash
echo '{"x1":0.2,"y1":0,"x2":0,"y2":1,"samples":21}' > ease.json
python plugins/skills-for-motion/skills/timing-and-easing/scripts/bezier_profile.py ease.json --pretty
```

It printed `"status": "PASS"` and `"mode": "css-cubic-bezier"`, with `peak_velocity` 3.75 and 21 samples; the sample at input progress 0.25 has output progress 0.6072 (see the [README](../README.md#first-use) for an excerpt of the output). `peak_velocity` is the largest sampled value, in output progress per unit of normalised time, so it depends on `samples`: 101 samples give 4.04. Some systems call the interpreter `python3`.

Agents run the scripts for you: each skill tells the agent which script to use for which decision. You do not need to run them by hand.

## Dependencies by skill

Declared in [`requirements.txt`](../requirements.txt): numpy, Pillow, SciPy, fontTools and imageio-ffmpeg, with lower bounds that pass the whole suite (numpy 1.26, Pillow 12.3, SciPy 1.11, fontTools 4.60.2, imageio-ffmpeg 0.4.9: a lowest-version install on Python 3.10 passed 331 of 331 on 2 December 2026; Pillow below 12 fails at least one script, and fontTools below 4.60.2 and Pillow below 13 have known advisories, see [SECURITY.md](../SECURITY.md)). Python 3.10 or newer is required. numpy, Pillow and SciPy are required, not optional: 19 scripts crash without SciPy (`animating-frame-by-frame`: `capture_check`, `flicker_flash`, `frame_registration`, `line_boil`, `roto_shapes` and `scan_cleanup`; `developing-visuals`: 13 scripts). fontTools and imageio-ffmpeg are needed by specific scripts.

The table is taken from the `compatibility` field in each skill's `SKILL.md`, which is the authority if the two ever differ. It names what a skill's scripts need, not that every script of that skill needs every package.

| Skill | Packages (besides Python 3.10 or newer) | On `PATH` or installed |
|---|---|---|
| animating-characters | standard library only | |
| animating-data | Pillow, imageio-ffmpeg, numpy | |
| animating-frame-by-frame | Pillow, SciPy, numpy | |
| animating-icons-and-badges | Pillow, SciPy, numpy | |
| animating-in-3d | standard library only | |
| animating-logos | Pillow, SciPy, fontTools, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks |
| animating-procedurally | Pillow, SciPy, numpy | |
| animating-text | `font_probe.py` and measured word positions need fontTools; the other scripts use the standard library only | |
| compositing-and-encoding | Pillow, SciPy, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks |
| coordinate-motion | Pillow, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks; a local Chrome, Edge or Chromium for browser capture; Blender if you hand off 3D work |
| designing-motion-graphics | Pillow, numpy | |
| developing-looks | Pillow, SciPy, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks |
| developing-visuals | Pillow, SciPy, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks |
| directing-cameras | Pillow, numpy | |
| directing-motion | Pillow | |
| experimenting-with-motion | Pillow, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks |
| generating-with-ai | Pillow | |
| grading-colour-and-light | Pillow, SciPy, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks |
| making-motion-accessible | Pillow, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks; a local Chrome, Edge or Chromium for browser capture |
| making-motion-interactive | Pillow, numpy | a local Chrome, Edge or Chromium for browser capture |
| simulating-physics | Pillow | |
| structuring-and-editing | Pillow, imageio-ffmpeg, numpy | `ffmpeg` for some encode and decode checks |
| syncing-to-sound | standard library only | |
| timing-and-easing | standard library only (`loop_seam_audit.py` imports Pillow for rendered endpoint comparison and reports an error without it) | |

Not installed by `pip install -r requirements.txt`:

- **ffmpeg and ffprobe**: some encode, decode and check scripts call them. Put `ffmpeg` on your `PATH`. Without them, four `coordinate-motion` self-tests (`cut_detect`, `delivery_spec`, `overlay_export`, `review_sheet`) exit 1 with a "NOT RUN" error; the runner lists them as needs-optional-dep, and only `--strict` fails the run. Some other scripts report checks as NOT RUN. Which scripts can fall back to the binary shipped by imageio-ffmpeg was not checked.
- **A browser**: browser capture (`making-motion-interactive/scripts/browser_frame_capture.py`, `making-motion-accessible/scripts/rendered_state_check.py`) drives any locally installed Chrome, Edge or Chromium over the DevTools protocol on localhost. It finds the browser automatically; `browser_frame_capture.py` also takes `--browser` or `BROWSER_EXE`, and `rendered_state_check.py` reads `BROWSER`. No bundled skill script uses Playwright.
- **torch, lpips, DISTS**: optional and never installed. They are used only by `generating-with-ai/scripts/image_similarity.py`, which reports those checks as NOT RUN without them. `jsonschema` is likewise optional (`animating-icons-and-badges`, 1 script).

## Running the suite

From the repository root, with the dependencies installed:

```bash
python -m pip install -r requirements.txt
python tools/run_self_tests.py                       # all entry points (workers default to min(4, CPUs))
python tools/run_self_tests.py --skill animating-text
python tools/run_self_tests.py --workers 4 --json results.json
```

The runner (main options `--skill`, `--workers`, `--timeout` and `--json`; also `--retries`, `--skip-known`, `--strict`, `--list` and `--quiet`, see `--help`) uses only the standard library and runs each self-test from a fresh temporary directory. It sorts results into `pass`, `fail`, `timeout`, `error-on-import`, `needs-optional-dep`, `needs-binary` and `no-self-test`. It retries a failure once, serially, and reports a script that passes on retry as FLAKY; it reports PARTIAL when a script passes but some of its checks were NOT RUN. The first four failure classes make it exit with status 1; the other classes fail the run only with `--strict`. The full suite took about 3 minutes on 2 cores (178 to 183 seconds in the final runs, of which the browser-capture timeout is about 61). `python tools/check_skills.py` is separate: it checks the frontmatter limits and that both manifests carry the same version.

Result on one machine (Linux, 2 workers), identical on Python 3.10 and 3.13:

| Environment | Pass | Not pass |
|---|---|---|
| numpy, Pillow, SciPy, fontTools, imageio-ffmpeg installed, and a local Chrome | 331 of 331 | 0 (`image_similarity.py` reports two optional checks as NOT RUN) |
| numpy and Pillow only | 305 | 26 (19 import errors, all SciPy; 3 needing an optional dependency; 4 failures, 3 of them SciPy-dependent self-tests that do not skip) |
| standard library only | 196 | 135 (130 import errors, 5 needing an optional dependency) |

`making-motion-interactive/scripts/browser_frame_capture.py` works around a Chrome 153 headless hang: the first `Page.captureScreenshot` after seeking an animation that has been running is sometimes never answered, so the script re-asks after 3 s (up to three times) and bounds every DevTools read by its deadline. Before this workaround its live-capture self-test failed in this project's Linux test container; after it, the self-test passed 25 of 25 standalone runs (15 on Python 3.13, 10 on 3.10) and in both full runs. Whether the hang occurs with a headed browser on a desktop was not checked. With `ffmpeg`, `ffprobe` and `git` removed from `PATH`, 326 passed and four `coordinate-motion` self-tests failed for want of `ffmpeg` or `ffprobe` (see above), in a run before the browser-capture workaround; some passes reported checks as NOT RUN. Python 3.10 is the minimum: `requirements.txt` asks for `Pillow>=12.3`, and Pillow 12.3.0 requires Python 3.10 or newer according to its PyPI metadata; installing on 3.9 was not tried. CI now runs the self-tests on Windows and macOS as well: all 331 passed there under Python 3.10 and 3.13 on 2 December 2026.

## Known limitations

- `making-motion-accessible/scripts/inclusive_motion_builder.py snippet` rejects SVG input; give it raster files, such as a GIF and a PNG.
- `animating-icons-and-badges/scripts/compact_motion_builder.py` uses a fixed 3 px rise, so at small sizes its motion is close to a fade.
- `making-motion-interactive/scripts/browser_frame_capture.py` works around a Chrome 153 headless hang: the first `Page.captureScreenshot` after seeking an animation that has been running is sometimes never answered, so the script re-asks after 3 s (up to three times) and bounds every DevTools read by its deadline. Before this workaround its live-capture self-test failed in this project's Linux test container; after it, the self-test passed 25 of 25 standalone runs (15 on Python 3.13, 10 on 3.10) and in both full runs.
- Three self-tests depend on SciPy and do not skip without it: `animating-logos/scripts/mark_size_ladder.py`, `developing-looks/scripts/lookdev_builder.py` and `developing-looks/scripts/quality_diagnosis.py`.
- `coordinate-motion/SKILL.md` is 643 lines, about 20k tokens when invoked.

## What a self-test proves, and what it does not

A passing self-test shows that, in that environment, the script starts, accepts its built-in example input, and produces the result its author wrote the example to produce. It therefore catches a missing dependency, an import error or a regression in that example.

It does not show that:

- the script is correct on your inputs, or that its numbers match another tool. Several checks (contrast, flash screening, colour conversion, loudness) have not been compared with an independent reference in this repository;
- the output is good motion design. The scripts measure; they do not judge;
- the script behaves the same on another Python version or operating system;
- a script that prints `NOT RUN` for some checks ran those checks (the runner counts them but still reports the script as passing).

Where a skill reports results, it uses `PASS`, `WARN`, `FAIL` or `NOT RUN` according to what actually ran. If you rely on a result, rerun the script on your real input and read its findings.
