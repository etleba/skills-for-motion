# Changelog

All notable changes to this project are recorded here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Pull requests are reviewed by Claude against the new `REVIEW.md` (`.github/workflows/claude-review.yml`), and a `pr-description` check fails descriptions that drop the template's headings or link private claude.ai pages (`tools/check_pr_body.py`).

## [1.0.0] - 2026-12-04

First public release.

### Added

- 24 Agent Skills for motion design: one coordinator (`coordinate-motion`) and 23 specialists, packaged as the `skills-for-motion` Claude Code plugin with its own marketplace.
- 331 bundled Python entry-point scripts that compute values and check delivered files, each with a self-test.
- `tools/run_self_tests.py` to run every self-test, and `tools/check_skills.py` for the frontmatter limits and manifest versions.
- CI that runs the self-tests on Linux, Windows and macOS under Python 3.10 and 3.13, validates the plugin, and redraws the README status strip.
- The README banner and badges in `assets/`; the 60-second launch film is attached to the GitHub release.

[Unreleased]: https://github.com/etleba/skills-for-motion/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/etleba/skills-for-motion/releases/tag/v1.0.0
