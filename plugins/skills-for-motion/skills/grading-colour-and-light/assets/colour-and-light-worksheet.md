# Colour and Light Worksheet

Fill this in for one shot, sequence or deliverable set. Leave a line blank rather than guessing; a blank is a question to answer. Keep the exact commands, so every measurement can be repeated.

## 1. Piece and viewing

- What it is (shot, sequence, loop, interface motion, print still) and its length and frame rate:
- Where it will be seen (cinema, broadcast, phone, laptop, LED wall, print) and in what light:
- Who must read what, and at what moment:

## 2. Colour pipeline

| Input | File and encoding | Primaries | Transfer | Range and matrix (video) | Read as |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

- Working space for light arithmetic (scene-linear primaries):
- Space for perceptual edits and transitions (Oklab, OkLCh, CAM16):
- View transform used for review, and the one used for delivery:
- Pipeline graph file (`assets/colour-pipeline-graph.schema.json`) and `colour_pipeline_audit.py graph` result:

## 3. Palette and roles

| Role | Colour | Oklab L | Pairs it must hold against | Contrast (WCAG / APCA) | Colour-vision check | Light and dark variant |
|---|---|---|---|---|---|---|
| background |  |  |  |  |  |  |
| foreground / text |  |  |  |  |  |  |
| accent (reserved) |  |  |  |  |  |  |
| state colours |  |  |  |  |  |  |

- Palette spec and `palette_builder.py` command:
- Gamut-mapping choice for colours outside the delivery gamut:

## 4. Colour script

- Plan file (`assets/colour-script-plan.schema.json`) and strip:
- Accent and the beats allowed to use it:
- Rests and neutral passages:
- Departures (temporary or lasting) and drift (channel, direction, beats):
- Motifs tracked:

## 5. Light plan and cues

| Light | Role (key, fill, rim, practical, bounce) | Colour (kelvin or hex) | Level (stops) | Why it is there |
|---|---|---|---|---|
|  |  |  |  |  |

| Time | Cue event | Intensity (stops) | Colour | Rise / hold / fall | Motivated by |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

- Diagnostic rig used for materials, and what it exposed:
- Separation checked with rim and finishing light removed:
- Plate or reference match (passes, fit mask, held-out mask, report):

## 6. Transitions, themes and capture

- Colour transitions: space and hue path, and what happens between the keys:
- Light and dark arrangements, and the transition between them:
- Captured material: develop, merge or fuse route; tone-mapping operator and adaptation policy (`shot`, `smooth`, `frame`):
- Motion blur: shutter angle, subframes, measured travel per subframe:
- Corrections in order (white balance, exposure, deflicker, dehaze, local tone), each with its side effects:

## 7. Delivery targets and proofs

| Deliverable | Container and codec | Primaries / transfer / matrix / range tags | Peak and reference white (HDR) | Proofed on (device, mode, light, date) | Result |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

- Written files decoded and compared with the intended picture (`colour_delivery.py`, `hdr_delivery.py`):
- Print: size, resolution, profile, soft proof:

## 8. Checks run

| Check | Command | Result (PASS / WARN / FAIL / NOT RUN) | What it shows |
|---|---|---|---|
| Pipeline graph and tags | `colour_pipeline_audit.py graph`, `trace` |  |  |
| Exposure and colour steadiness | `colour_pipeline_audit.py series` |  |  |
| Palette roles and pairs | `palette_builder.py` |  |  |
| Contrast through time | `contrast_timeline.py` |  |  |
| Colour change per step | `deltae_sequence.py` |  |  |
| Gradient stops | `gradient_stop_lint.py` |  |  |
| Flicker and flash screening | `luminance_flicker.py` |  |  |
| Colour script against plan | `colour_script.py plan`, `compare` |  |  |
| Light separation, depth, contact | `light_pass_mix.py separation`, `depth-edges`, `contact` |  |  |
| Shutter sampling | `capture_merge.py shutter` |  |  |
| Delivered files decoded | `colour_delivery.py`, `hdr_delivery.py` |  |  |

- Viewed at real size and speed, on (display, mode, room light):
- NOT RUN, with the reason for each:
- Known limits and untested displays:
