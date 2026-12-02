# Changelog

All notable changes to this project are recorded here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-02

First public release.

### Added

- 24 Agent Skills for motion design: one coordinator (`coordinate-motion`) and 23 specialists, packaged as the `skills-for-motion` Claude Code plugin with its own marketplace.
- 331 bundled Python entry-point scripts that compute values and check delivered files, each with a self-test.
- `tools/run_self_tests.py` to run every self-test, and `tools/check_skills.py` for the frontmatter limits and manifest versions.
- CI that runs the self-tests on Linux, Windows and macOS under Python 3.10 and 3.13, validates the plugin, and redraws the README status strip.
- The README banner, launch-film poster and badges in `assets/`; the two launch films are attached to the GitHub release.

[Unreleased]: https://github.com/etleba/skills-for-motion/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/etleba/skills-for-motion/releases/tag/v1.0.0
