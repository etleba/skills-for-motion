# Compact Motion Worksheet

Fill this in for one badge, status mark, micro-widget or compact data display. Leave a line blank rather than guessing; a blank is a question to answer.

## 1. Question and form

- Question the viewer brings:
- Form (badge / micro-badge / micro-widget / card / hero strip) and height:
- Where it sits (README row, docs page, app header, dashboard) and what is next to it:
- Who sees it, how often, at what distance and device:

## 2. Content and sources

| Element | Text or mark | Source field or computation | Unknown / missing state | Freshness shown as |
|---|---|---|---|---|
| Label |  |  |  |  |
| Value |  |  |  |  |
| State colour / symbol |  |  |  |  |
| Qualifier (time, version, source) |  |  |  |  |

- Measured-at, generated-at and update cadence:
- Regeneration route (CI-committed file / live endpoint / static file) and what a failed refresh shows:

## 3. States

| State | Still appearance | Non-colour cue | Contrast checked (light / dark) |
|---|---|---|---|
| e.g. passing |  |  |  |
| failing |  |  |  |
| unknown / unavailable |  |  |  |
| stale |  |  |  |

## 4. Motion

- The one job of the motion (announce change / reveal value / show a check happened / identity / none):
- Settled still (must equal the last frame):
- Plays and total motion time (keep under 5 s for an image badge):
- Emphasis window, if any, tied to the event's age:
- Duration, easing and stagger, with the reason:
- Reduced-motion result:

## 5. Host and medium

| Surface | Embedding | Animates? | Theme handling | Reduced-motion handling | Tested on (browser / app, date) |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

- Medium chosen (SMIL SVG / CSS SVG / GIF / APNG / WebP / widget / static) and why:
- Fallback chain:

## 6. Build

Record the exact commands so the badge can be rebuilt.

- SVG badge: `python scripts/compact_motion_builder.py badge --label ... --value ... --motion ... --engine ... --output ... --static-output ... --report ...`
- Data mark: `python scripts/microvisual_lab.py --input spec.json --output mark.svg`
- Frames captured (renderer, times, pixel ratio, text antialiasing):
- Exposure schedule: `python scripts/badge_frame_sequence.py manifest DIR ... --output frames.json`
- Raster encode: `python scripts/badge_raster_encode.py --manifest frames.json --format ... --plays ... --output ... --report ...`
- Palette frames named for rare states:
- Matte or theme variants:

## 7. Checks run

| Check | Command | Result (PASS / WARN / FAIL / NOT RUN) | What it shows |
|---|---|---|---|
| SVG host lint | `badge_svg_lint.py` |  |  |
| Container | `badge_media_inspect.py` |  |  |
| Loop and stable regions | `badge_loop_audit.py` |  |  |
| Flash and motion exposure | `badge_motion_exposure.py` |  |  |
| Colour | `badge_colour_check.py` |  |  |
| Optical centre / family / snap | `micro_layout_lab.py` |  |  |
| Review sheet viewed | `badge_review_sheet.py` |  |  |
| Bundle from fresh copy | `validate_badge_bundle.py` |  |  |

- Viewed at real size and speed, on: 
- First-read test (who, what they saw first):

## 8. Delivery

- Files (animated, static partner, theme variants, manifest):
- Embed snippet:
- Alt text (subject, state, freshness):
- Outer link (evidence or checked action):
- Known limits and untested hosts:
