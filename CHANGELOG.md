# Changelog

All notable changes to this project are recorded here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.1.0] - 2026-12-27

### Fixed

- `flash_luminance_audit.py` now screens frames at full resolution by default. At the old default analysis width of 480 px, downscaling blended flashing edges into their surroundings and moved the measured flashing area by up to about 10% (mostly downwards), so fails near the area limit could read as passes. Against Trace Center's pse-test-media WCAG area sets it agreed with 20 of 36 videos at 480 px, and with all 32 whose labels it can reproduce at full resolution. `--analysis-width` still trades accuracy for speed; results within 80–120% of the limit at reduced width now carry a `near-limit-at-reduced-resolution` warning. `--smooth` is measured in analysis pixels, so a value chosen for the old default covers a quarter of the area at 1920 px. To keep full resolution affordable, single-play inputs are streamed rather than held in memory, opaque frames are tracked once for all backgrounds, the one-second history is bit-packed, sRGB decoding uses a lookup table with identical values, and pixel states are recomputed only where the picture changed: about 0.1–0.2 s per 1920 × 1080 frame on one core.
- `structuring-and-editing`: the OpenTimelineIO reader now follows OTIO's own semantics, checked against the 13 files in OTIO's `tests/sample_data`. A `LinearTimeWarp` changes how fast the media plays, not the clip's length in the timeline (a 0.5 slow-down used to double the record length and shift every later clip). A clip without a `source_range` uses its media's available range instead of being dropped. Bare `Inf` and `NaN` in metadata no longer stop the file loading, and the legacy schema names `Sequence` and `Filler` read as `Track` and `Gap`. A transition hanging past the last clip no longer adds to the cut's duration.
- `coordinate-motion`: `workspace.py` prints UTF-8 on Windows, so the dots in the status line no longer come out garbled. It also reads files saved with a byte-order mark, which Windows PowerShell 5.1 adds.
- `coordinate-motion`: the example delivery spec puts its files in `08-delivery/output/`, the folder `workspace.py check` looks in.

### Changed

- `coordinate-motion`: `SKILL.md` is now a short core of about 100 lines, and each phase has its own file in `references/`. The old file was 643 lines, so a host that shortens skills when it compacts a long conversation cut it off in phase 5 and dropped the later phases. `workspace.py status` now also prints the full path of the file for the current phase. Twelve references that builders kept needing joined the routes, and the project card moved to `assets/project-card.md`.
- `coordinate-motion`: a finished piece is made at showcase level by default, defined by nine tests that can be seen or checked (`references/showcase.md`). Ask for something plainer to turn it off.

### Added

- `coordinate-motion`: builders and receipts. Whoever builds a piece loads the skills itself. `workspace.py brief` writes its brief, `workspace.py run` runs and logs library scripts, and `workspace.py check` fails when a receipt is missing, empty, written by another agent, or names a file, reference or script that doesn't exist. It also fails a stretch of more than 1.5 seconds with nothing new and no reason. A workspace made with an earlier version still opens and is told what to add.
- `tools/pse_benchmark.py` and a `pse-benchmark` CI job that screen the WCAG area and alternating-transition sets of Trace Center's pse-test-media (pinned commit) and fail on any unexpected disagreement. Four videos built on masks `f011` and `f012` in `area_patterns/25pct_341x256` are listed as known disagreements: their largest 341 × 256 window holds 21,282 and 21,402 px, below the 21,824 px limit.
- Pull requests are reviewed by Claude against the new `REVIEW.md` (`.github/workflows/claude-review.yml`), and a `pr-description` check fails descriptions that drop the template's headings or link private claude.ai pages (`tools/check_pr_body.py`).

## [1.0.0] - 2026-12-04

First public release.

### Added

- 24 Agent Skills for motion design: one coordinator (`coordinate-motion`) and 23 specialists, packaged as the `skills-for-motion` Claude Code plugin with its own marketplace.
- 331 bundled Python entry-point scripts that compute values and check delivered files, each with a self-test.
- `tools/run_self_tests.py` to run every self-test, and `tools/check_skills.py` for the frontmatter limits and manifest versions.
- CI that runs the self-tests on Linux, Windows and macOS under Python 3.10 and 3.13, validates the plugin, and redraws the README status strip.
- The README banner and badges in `assets/`; the 60-second launch film is attached to the GitHub release.

[Unreleased]: https://github.com/etleba/skills-for-motion/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/etleba/skills-for-motion/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/etleba/skills-for-motion/releases/tag/v1.0.0
