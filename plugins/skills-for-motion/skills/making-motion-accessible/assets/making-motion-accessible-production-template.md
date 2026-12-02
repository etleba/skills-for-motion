# Making Motion Accessible: production worksheet

Fill this in for a real job. Replace each prompt with the answer; delete a section that does not apply and say why in one line.

## 1. The job

- What moves, where it is shown (page, app, film, installation, social), at what size and for how long:
- Who watches and in what conditions (devices, light, sound, language, input):
- Files or pages under review (names, sizes):

## 2. What must reach everyone

| Essential fact, action or outcome | Carried today by | Second carrier (text, shape, programmatic state, audio, haptic) |
|---|---|---|
| | | |

Checked with `equivalence_manifest.py`: result and what was missing:

## 3. Flashing and exposure

- Delivered file screened: `flash_luminance_audit.py <file> --display-css <WxH>` result (general, red, worst area, background):
- Flashing above the limit? If yes, the stated, warned context and who accepted it:
- Exposure and camera: `motion_exposure_audit.py` and `camera_motion_profile.py` results (peak area, longest run, zoom, rotation, parallax):
- Timeline budget, if planned before rendering: `motion_exposure_budget.py` result:

## 4. Reduced version

- Motion spec path and the strategy used (`inclusive_motion_builder.py reduce`):
- `compare` result: motion removed per class, end states kept, anything still moving and why:
- States audited (`reduced_motion_audit.py`): facts, actions, pending sign, focus, error paths:
- Still or reduced source for animated images and SVG (`snippet` output path), alt text:
- Pause, stop or hide control for anything over five seconds or repeating:

## 5. Reading, colour and recognition

- Text timing (`caption_text_timing.py text` or `captions` result), caption and description files:
- Contrast pairs and frames (`contrast_check.py`), APCA read apart from WCAG:
- Colour-vision simulation of states and palettes (`cvd_simulate.py`), second cues added:
- Recognition at delivered size and under blur, greyscale and crowding (`recognition_stress_sheet.py`):

## 6. Host settings, targets and language

- `host_preference_lint.py` result, and `rendered_state_check.py page` modes and viewports run (default, reduced-motion, forced-colors, dark, 320 px):
- Targets, focus, reflow and text spacing findings and fixes:
- Directions and languages checked (`inclusive_motion_builder.py directionality`), locale formats, translated timing:

## 7. People and platforms

| Condition | Done by | Result |
|---|---|---|
| keyboard only | | |
| screen reader (name it) | | |
| real device or physical installation | | |
| participants (who, what task) | | |

## 8. Delivery

- Exact files delivered and the commands run on them, with PASS, WARN, FAIL or NOT RUN for each:
- Handoff notes (preference rules, mid-task change, fallbacks):
- Known limits and everything NOT RUN:
