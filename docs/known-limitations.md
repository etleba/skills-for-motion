# Known limitations

Version described: 1.0.0. A report of any of these is still welcome, but it won't be a surprise.

## Testing and platforms

- Self-test counts with fewer dependencies were measured earlier on Linux and not re-run for 1.0.0: 305 passed with numpy and Pillow only, and 196 with the standard library only. `requirements.txt` asks for `Pillow>=12.3`, and Pillow 12.3.0 needs Python 3.10 or newer according to its PyPI metadata, so Python 3.10 is the minimum; installing on Python 3.9 was not tried.
- CI runs the self-tests on Linux, Windows and macOS under Python 3.10 and 3.13; all 331 passed on 2 December 2026 ([self-test runs](https://github.com/etleba/skills-for-motion/actions/workflows/self-test.yml)), with ffmpeg 8 on the Linux runners. A clean run on Windows 11 with Python 3.15 and ffmpeg 9.1 also passed. The browser-capture self-tests sometimes pass only on retry.
- ffmpeg 8 and later drop `-color_primaries` and `-color_trc` when the input frames carry no colour tags (observed with 9.1). A few scripts still tag their encodes with those flags only, so check the primaries and transfer of their outputs with ffprobe when you use a recent ffmpeg.
- The maintainer uses the plugin in Claude Code, claude.ai and Cowork. Other hosts that read the Agent Skills format were not run against this pack ([installing.md](installing.md)).

## Scripts

- `making-motion-interactive/scripts/browser_frame_capture.py` works around a Chrome 153 headless hang: the first `Page.captureScreenshot` after seeking an animation that has been running is sometimes never answered, so the script re-asks after 3 s (up to three times) and bounds every DevTools read by its deadline. Before this workaround its live-capture self-test failed in this project's Linux test container; after it, the self-test passed 25 of 25 standalone runs (15 on Python 3.13, 10 on 3.10) and in both full runs. It needs a locally installed Chrome, Edge or Chromium; the bundled scripts do not use Playwright.
- `coordinate-motion`'s frame-reading helper passes `-fps_mode`, an option ffmpeg gained in June 2022 and that 4.4 does not have. With ffmpeg 4.4 (Ubuntu 22.04's), `delivery_spec.py --self-test` fails with "Unrecognized option 'fps_mode'"; other scripts that use the same helper are likely affected but were not each run.
- Without `ffmpeg` and `ffprobe` on `PATH`, four `coordinate-motion` self-tests (`cut_detect`, `delivery_spec`, `overlay_export`, `review_sheet`) exit 1 with a "NOT RUN" error; the runner lists them as needs-optional-dep, and only `--strict` fails the run.
- SciPy is required, not optional: 19 scripts crash without it, and three self-tests (`animating-logos/scripts/mark_size_ladder.py`, `developing-looks/scripts/lookdev_builder.py` and `developing-looks/scripts/quality_diagnosis.py`) depend on it and fail instead of skipping.
- `making-motion-accessible/scripts/inclusive_motion_builder.py snippet` rejects SVG input.
- `animating-icons-and-badges/scripts/compact_motion_builder.py` uses a fixed 3 px rise.

## Skills

- Only 3 of the 24 skill descriptions (`animating-characters`, `generating-with-ai`, `syncing-to-sound`) name a neighbouring skill for the work they exclude; the others exclude only static-only design with no temporal behaviour.
- `coordinate-motion`'s receipts are written by the agent they describe. `workspace.py check` tests what they claim (names, quotations, files, logged runs), but no host tells a script which agent is running, so the agent's name is taken on trust, and copying a line from a reference shows that it was opened, not that all of it was read.

## Checks

- Flash screening is a screening proxy for the WCAG 2.2 thresholds, not a certified photosensitive-epilepsy analysis. The contrast checks and the colour and HDR conversions have not been compared with an independent reference tool (see the README's accessibility section).
