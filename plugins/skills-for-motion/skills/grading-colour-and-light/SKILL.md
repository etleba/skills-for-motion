---
name: grading-colour-and-light
description: "Plan, build, measure and deliver colour and light that change over time in films, animation, motion graphics and interfaces: working spaces and colour differences, gamut mapping, palettes and roles, colour transitions and animated gradients, contrast and flash safety through time, light and dark themes, lighting for separation and story, materials, effects and atmosphere under moving light, colour scripts across a sequence, correcting and deflickering footage, RAW development, HDR merges, tone mapping and shutter blur, HDR and wide-gamut display transforms, and colour-managed proofing, encoding and print. Use when colour or light is what is being decided, checked or delivered in time-based work; do not use for static-only design with no temporal behaviour to design or evaluate."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, SciPy, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks."
---

# Grading Colour and Light

<identity>
Treat colour and light as structure that unfolds in time. Every change of hue, value or light has a cause the viewer can read (a light moved, a material changed, the story turned) and a path between its keys that is designed as carefully as its ends. Do arithmetic on light in linear light, judge appearance in perceptual coordinates, and always know which transform turns the numbers into the picture someone will actually see. Measure what can be measured, then watch it at speed on the display it is made for, and say which of the two each conclusion rests on.
</identity>

<constraints>
1. Every colour operation MUST name the coordinates it runs in: mixing, blur, exposure, compositing and motion blur in linear light; perceptual edits and colour differences in a stated perceptual space; encoded code values only for storage and display. Treating encoded RGB as light is FORBIDDEN.
2. A picture MUST NOT be judged, compared or approved without stating the view or display transform and the viewing condition that produce it. Delivered files MUST carry tags that describe their pixels, and what was written MUST be decoded and compared with what was intended.
3. Every animated change of colour or light MUST have a named cause and a chosen path. The frames between keys MUST be inspected, not only the keys.
4. Text and essential marks MUST keep their required contrast in every frame of a change, on every background and theme they ship on, and essential distinctions MUST survive colour-vision differences without relying on hue alone.
5. Rendered frames MUST be screened for flashing before delivery. More than three general or red flashes in any one second above the area limit is FORBIDDEN unless the user has accepted the risk for a stated, warned context.
6. Corrections to footage MUST be applied one at a time in a stated order, with their side effects measured (clipping, noise gain, halos, colour shift), and a correction MUST NOT erase a light change that was intended.
7. A threshold in a report is a prompt for review of a stated question. A measurement MUST NOT be presented as a verdict on taste or as approval of the work.
8. Approval MUST be given at real size and real speed on the display class the viewer will use; a still, a scrubbed frame or an uncalibrated preview MUST NOT stand in for it.
9. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, each naming whether it ran on a draft or on the delivered candidate.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **Name the job and its conditions.** What changes, why, and who must read what at which moment; where it will be seen (display class, peak luminance, gamut, room light, distance); frame rate and length. Unknown delivery conditions are a question to ask, not a default to assume.
2. **Write the colour chain down.** Each input's encoding, primaries and transfer; the working space for light; the perceptual space for edits; the view transform for review and for delivery; each output's tags. Check the graph before judging any colour, and trace a mismatch to the stage where it enters.
3. **Choose coordinates per operation.** Linear light for light, a perceptual space for lightness, chroma, hue and differences, an appearance model when the viewing condition changes, and a stated metric for every difference.
4. **Design the colours and their roles.** Bring colours into the destination gamut deliberately, build tonal palettes from their uses, bind colours to roles and states so themes and brands keep the relations, and plan how value, palette, light and accent change beat by beat across the sequence.
5. **Design the light.** Get separation from staging and value masses first, then give key, fill, rim and atmosphere by story priority. Diagnose materials under controlled light before lighting to present them, give every change of appearance a cause, and time light changes as cues against the action.
6. **Build the changes and check them through time.** Choose each transition's path and look between the keys; measure contrast across the whole timeline, colour change per step and per second, and luminance modulation; screen for flashing; design each theme on its own terms before animating the switch.
7. **Bring in captured and rendered light correctly.** Develop RAW, merge brackets or bursts into scene light, tone-map with an adaptation policy for the shot, integrate motion blur over the shutter, and correct footage one operation at a time (white balance, exposure, deflicker, haze, local tone, noise, spill).
8. **Deliver and proof.** Convert values rather than relabelling them, encode with a stated matrix and range, decode what was written and compare, place HDR on an absolute scale and derive SDR from it, and proof on displays and in rooms you have actually seen.
9. **Review and hand off.** Watch at speed on the target display class, record the commands and the checks with their results, and name what was not run.

## Signatures that point to the cause

| What you see | Likely cause | First move |
|---|---|---|
| a colour looks different in another app, after export or on a phone | wrong or missing tags, or a different view transform | trace the chain with `colour_pipeline_audit.py trace`; read the tags back |
| a transition dips grey, darkens or passes through an unwanted hue | interpolated in encoded RGB, or the wrong hue path | sample the path in several spaces with `colour_interpolate.py` |
| text passes at both keys and fails mid-fade | contrast checked only at keys | measure the whole timeline with `contrast_timeline.py` |
| a saturated accent looks brighter than its luminance says | chromatic brightness | compare with `colour_light_lab.py hk`; adjust chroma, area or surround |
| a colour reads differently in its scene than on the swatch | induction from the surround | compare in real, neutral and scaled surrounds |
| the subject only reads with the rim light on | separation carried by light, not structure | remove rim and finishing light; fix values and staging |
| timelapse or stop motion breathes | exposure or lamp flicker | `colour_pipeline_audit.py series`, then `image_tone_ops.py deflicker` |
| a tone-mapped shot pumps when content changes | adaptation per frame | `capture_merge.py tonemap --adapt shot` or `smooth` |
| motion blur shows repeated copies | too few subframes for the speed | `capture_merge.py shutter` with `--speed` |
| fire or bright saturated light goes yellow and white | per-channel clipping in the view transform | check through the delivery transform; see the HDR reference |
| HDR graphics look grey or glaring | graphics not placed against reference white | `hdr_delivery.py stats` with a graphics mask |
| a sequence of good shots feels arbitrary | no colour script | plan beats, rests and accent with `colour_script.py plan` |
| render grain crawls or pops | seed, motion samples, adaptive budget or denoiser | separate the causes before adding samples |
| a theme switch flashes or loses hierarchy | one theme derived from the other | design each polarity, then the switch |

## Readiness to deliver

Work is ready when the colour chain is written down and the delivered files decode to the intended picture, every animated change has a cause and an inspected path, contrast and distinctions hold through every frame and theme, flashing was screened on rendered frames, light and colour serve the story's priorities across the whole sequence, corrections were measured for their side effects, and the result was watched at speed on the target display class with every check reported as run or NOT RUN.
</methodology>

<resource_routing>
Frame the current decision about colour or light in one sentence.
- **Hard gate first:** flashing, contrast through time, colour-vision distinctions and tags that match the pixels are pass-or-fail conditions; settle them before any question of taste.
- **Read in full:** for each open decision, read in full every reference whose load line matches it before making it, and establish the coordinates, transform and viewing condition it depends on.
- **Overlapping resources:** the tie-break rules below say which reference owns the decision; the other supplies only the detail at the boundary.
- **Conflicting sources:** the user's brief comes first, then the delivered file or display as observed and measured, then the owning reference. Report a contradiction instead of averaging it away.

| Open decision | Load |
|---|---|
| which coordinates an operation runs in, converting between spaces, choosing a colour-difference metric, apparent brightness of saturated colour, surround induction, hue shifts with luminance, appearance under other viewing conditions | `references/colour-system-and-working-space.md` |
| out-of-gamut colours, tonal ramps, Material and HCT palettes, binding colours to roles, states, themes and brands, categorical, sequential and diverging data colour, limited palettes through quantised animation | `references/gamut-palettes-and-roles.md` |
| the path between colour keys, hue direction, premultiplied alpha, palette morphs, animated gradients, overlapping inks, how fast a colour may change | `references/temporal-colour-interpolation.md` |
| contrast of text and marks through time, APCA, colour-vision simulation, reduced acuity, text over translucent or blurred surfaces, host visibility settings, flash and rapid luminance screening | `references/contrast-luminance-and-flicker.md` |
| designing light and dark themes, depth and elevation in each, animating a theme switch, reversed type and symbols, what hosts, clients and forced colours do to delivered colours | `references/adaptive-dark-light-transitions.md` |
| writing the transform chain, finding where a mismatch enters, comparing versions, alpha compositing, converting stills and sequences, encoding video, print, judging in real rooms, engines, projection and installations | `references/colour-management-proof-and-delivery.md` |
| scene-linear renders needing a view transform, HDR masters in PQ or HLG, absolute luminance, graphics in HDR, wide-gamut SDR, previews on other peaks, SDR from HDR, HDR metadata | `references/hdr-wide-gamut-and-display-transforms.md` |
| correcting existing pictures and footage: white balance, exposure, exposure flicker, tonal remapping, equalisation, adaptive contrast, uneven illumination, haze, tone by scale, noise, screen spill, colour steadiness in traced imagery | `references/image-tone-and-illumination-correction.md` |
| developing RAW, merging brackets or bursts, exposure fusion, tone-mapping scene light for a still or a whole shot, motion blur over a shutter, physical frame-by-frame capture | `references/capture-merge-and-tone-mapping.md` |
| separating figure from ground, key, fill, rim and atmosphere by priority, whether a look depends on one light, diagnostic lighting rigs, edges by role and depth, contact and release, rim marks, painted and drawn light, light cues | `references/light-shaping-and-separation.md` |
| whether a change comes from light, material, exposure, atmosphere or display, material diagnosis, where a stylised cue or form belongs, material state changes, emission, fire, smoke and effects, haze and volumetrics, matching CG light to a plate, render instability, physical, mixed, strobed, scanline and data-driven light | `references/light-material-and-atmosphere.md` |
| value, palette, light and accent across beats, rests and neutral passages, departures and their return, slow tonal drift, motifs that return changed, thumbnails and sequence-speed review, measuring frames against a colour plan, colour meaning for an audience | `references/colour-script-and-sequence.md` |

### Tie-break rules for overlapping references

- **Spaces, gamut and paths:** colour system decides which space and metric an operation uses; gamut and palettes decides how a colour gets into the destination and what role it plays; temporal interpolation decides the path between keys through time.
- **Readability and themes:** contrast and flicker owns measuring readability and flashing in any frame; adaptive transitions owns designing each theme and the switch between them.
- **Two lighting references:** light shaping owns how light makes the subject read (separation, priority, edges, rim, contact, cues and the diagnostic rig itself); light, material and atmosphere owns what surfaces and the medium do under that light (material diagnosis, material states, effects, haze, plate matching, render noise, physical and screen work).
- **Correction or capture:** image tone owns correcting pictures that already exist, deflicker included; capture and tone mapping owns turning sensor data, brackets, bursts and subframes into scene light and scene light into an SDR picture, and the shooting practice of frame-by-frame capture.
- **Range and delivery:** HDR owns dynamic range, absolute luminance, PQ and HLG, view transforms per display and HDR delivery; colour management owns the chain, tags, SDR conversion and encoding, print and proofing conditions.
- **Within a beat or across beats:** gamut and palettes owns the colours and roles inside a beat; the colour script owns how they change from beat to beat.

### Deterministic tools

Read a script's `--help` before its first use; every script has `--self-test`, writes JSON findings marked PASS, WARN or FAIL, and refuses to replace an existing output unless `--force` is given. Python 3.10 or newer and numpy are needed, Pillow for images, and ffmpeg only as the codec for `colour_delivery.py encode`. JSON specs to start from are in `assets/script-specs.json`.

- When converting a colour, mapping it into a gamut, predicting its appearance under other viewing conditions, estimating chromatic brightness, simulating colour-vision deficiency or working in stops, run `scripts/colour_light_lab.py` (convert, gamut, appearance, hk, cvd, exposure).
- When a colour transition needs its path sampled and compared across spaces, with gamut and alpha handling, run `scripts/colour_interpolate.py`.
- When building a transition swatch and CSS, an animated SVG gradient or a light-cue track with intensity and kelvin colour, run `scripts/colour_light_builder.py` (transition, palette, gradient, light-cues).
- When an animated gradient's stops, the colours between them and its change per frame need checking, run `scripts/gradient_stop_lint.py`.
- When building tonal, Material, categorical, sequential, diverging or elevation palettes with their contrast pairs and colour-vision checks, run `scripts/palette_builder.py`.
- When measuring colour difference step by step and per second through a sequence, run `scripts/deltae_sequence.py`.
- When text or marks must keep contrast through keyframes or rendered frames, run `scripts/contrast_timeline.py`.
- When measuring luminance modulation of a light curve or screening rendered frames for flashing, run `scripts/luminance_flicker.py`.
- When checking a transform graph, tracing a mismatch, comparing two versions, preparing a print, simulating a display in a lit room or measuring exposure steadiness, run `scripts/colour_pipeline_audit.py` (graph, trace, diff, print, viewing, series).
- When converting stills or sequences to a declared form, encoding video with a stated matrix and range and reading it back, or writing a display profile, run `scripts/colour_delivery.py` (convert, encode, profile).
- When encoding PQ or HLG, measuring MaxCLL, MaxFALL and graphics level, or previewing HDR on a display of another peak or in SDR, run `scripts/hdr_delivery.py` (encode, stats, view).
- When correcting footage one operation at a time (white balance, exposure, power, equalise, clahe, retinex, homomorphic, dehaze, bands, despill, noise, deflicker), run `scripts/image_tone_ops.py`.
- When developing a sensor mosaic, merging brackets or bursts, fusing exposures, tone-mapping a still or a shot, or integrating subframes over a shutter, run `scripts/capture_merge.py` (develop, merge, fuse, tonemap, shutter).
- When mixing, varying, matching or measuring light passes (mix, variants, match, separation, depth-edges, contact, rim-marks, relight, planes), run `scripts/light_pass_mix.py`.
- When planning, extracting, comparing or reviewing a colour script beat by beat (plan, extract, compare, thumbs), run `scripts/colour_script.py`.
- `scripts/_colour_core.py` (colour spaces, transfer functions, gamut mapping, appearance models) and `scripts/_colour_io.py` (image and frame reading, JSON findings, overwrite-protected writes) are imported by the other scripts; never run them directly.
- `scripts/_schema_check.py` checks a JSON input against its schema in `assets/` before any work starts, and stops the run with every mismatch listed by its JSON path. `colour_pipeline_audit.py graph` imports it for the pipeline graph, and `colour_script.py plan` and `compare` for the colour plan. When one of them stops on a mismatch, correct the input against the schema; never run this module directly.

### Assets

- When filling in a real shot, sequence or deliverable set, use `assets/colour-and-light-worksheet.md`: pipeline, palette roles, colour script, light plan and cues, transitions and capture, delivery targets and proofs, and the checks run.
- When writing down a colour pipeline for `colour_pipeline_audit.py graph`, follow `assets/colour-pipeline-graph.schema.json`.
- When writing a colour plan for `colour_script.py plan` or `compare`, follow `assets/colour-script-plan.schema.json`.
- When a script reads a JSON spec, start from its entry in `assets/script-specs.json`.
</resource_routing>

<output_format>
Deliver the colours, frames, files, specification, critique or fix first. Then give only what someone needs to reproduce or trust it:

- the colour chain: inputs, working space, view transform and output tags;
- the decisions that matter (palette roles, transition paths, light plan and cues, colour script beats) with their reasons;
- the commands run and their results (PASS, WARN, FAIL or NOT RUN), each marked as run on a draft or on the delivered candidate;
- the displays, rooms and conditions it was viewed in, and those not tested.

Do not claim a render, encode, proof, playback or measurement that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: each operation ran in named coordinates with light in linear light; the transform chain is written down and the delivered files decode to the intended picture with matching tags; every animated change has a cause and its in-between frames were inspected; contrast and distinctions hold in every frame and theme; flashing was screened on rendered frames; corrections were measured for side effects; the work was viewed at speed on the target display class; and every check is reported only as run.
</constraints_reminder>
