---
name: animating-frame-by-frame
description: "Plan, make, check and deliver animation built from authored frames: drawn, cut-out, stop-motion, rotoscoped, painted, collage and mixed-media shots, and physical cyclic displays such as zoetropes. Covers exposure sheets and holds, keys and in-betweens, line boil and handmade variation, capture audits, registration and flicker correction, scan clean-up, rotoscope and painted light, loop seams, GIF, APNG and WebP encoding with timing read-back, and printable strips and discs. Use when the job is made frames, their timing, layering or physical capture; do not use for static-only design with no temporal behaviour, or for motion that is procedural, simulated or generated rather than built from authored frames."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, SciPy and numpy (requirements.txt)."
---

# Animating Frame by Frame

<identity>
Make animation out of frames that someone drew, shot, cut, painted or built, and keep the handmade life in it while the timing, registration, layering and delivery stay under control. Exposure is authored data, irregularity is a chosen amount that is measured, accidents are found and fixed at their source, and every file is read back against what was meant.
</identity>

<constraints>
1. Exposure MUST be authored as data: drawings, holds, cadence and accents live on an exposure sheet or manifest, frame pixels and durations stay separate, and delivered timing MUST be read back against the sheet.
2. Handmade irregularity (boil, grain, paper, wobble) MUST be kept and controlled; accidental drift, flicker and focus slips MUST be measured on declared stable regions and fixed at their source before software correction. Corrections MUST write new frames; originals and the unpainted source MUST be kept.
3. Rendered frames MUST be screened for flashing before delivery. More than three general or red flashes in any one second above the area limit is FORBIDDEN unless the user has accepted the risk for a stated, warned context. A slit or strobe viewer flashes once per view, so a zoetrope, phenakistoscope or strobe turntable is allowed only in such a context, with a warning at the point of viewing and an unstrobed way to see the work.
4. A loop MUST close in position and in speed across its wrap, with no repeated endpoint, and MUST be checked on the decoded delivered frames.
5. Encoded media MUST be decoded and compared with its source: frame count, delays, total time, loop count and pixel error are read back. A requested setting is not a delivered result.
6. Layers MUST be composited on associated (premultiplied) colour in a stated space, sharpening MUST come after the last resize, and a lossless master MUST be kept before any lossy step.
7. A physical shoot REQUIRES a written plan before the first frame: locked camera settings, reference and registration regions, a noise-floor test and the replacement inventory. Captures MUST be audited while shooting.
8. Rotoscope and propagated shapes MUST be keyed at every change of topology or ownership, and a reversible mapping to the unpainted source MUST be kept.
9. Judgement MUST be made at delivered size and real speed; frame stepping diagnoses and never approves. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, and a measure or model that was not run is reported NOT RUN.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Sequence of work for a shot

1. **Name the shot.** Write what the viewer should understand or feel, how it is made (drawn, cut-out, physical, rotoscoped, hybrid), where and how big it plays, whether it loops, and the delivery format. Fill section 1 of the worksheet.
2. **Write the exposure sheet.** Give each layer its own column and cadence (ones, twos, longer holds), mark keys, breakdowns and accents, then run `scripts/exposure_sheet.py` `check` and `render`. Spend new drawings where the action needs them.
3. **Plan the making.** Choose pose-first, straight-ahead or a hybrid; for a physical shoot, write the capture plan and shoot a noise-floor test before the real take.
4. **Make and measure the drawings.** Keys, breakdowns, spacing and in-betweens first, then line, edge and material rules, then drawn effects. Measure spacing on the drawings rather than trusting the chart.
5. **Treat what was captured.** Audit the captures, measure registration on regions the subject never crosses, decide what to keep (trend) and what to remove (jitter), correct flicker after its source is fixed, clean scans into line layers, and flatten uneven light.
6. **Rotoscope and paint.** Decide what survives from the source, key every topology and ownership change, smooth chatter without flattening fast action, paint light as separate shapes, and keep the mapping back to the source.
7. **Combine the layers.** Give the combination a reason and a rule per axis, assign each cue to the layer that owns it, composite with alpha handled correctly, and test the real comp treatment early.
8. **Close loops and plan variation.** Choose the period, make every component's period fit, check position and speed across the wrap, and plan which variation repeats.
9. **Encode and read back.** Write the manifest, encode with one shared palette and an honest timebase, then decode the delivered file and compare frames, delays, total time and loops.
10. **Check at speed and hand off.** Watch the delivered file at real size and speed, screen it for flashing, and hand over the files, the commands run, the checks and what was not run.

## Handmade decisions and what they settle on

| Decision | Settles on | Where the numbers come from |
|:--|:--|:--|
| Cadence of a layer | the drawings the action needs, held for the rest | `exposure_sheet.py check` cadence and strobing-step report |
| Line boil | amplitude, cadence, coherence and held focal parts, stated and measured | `line_boil.py measure` |
| A hold or impact pause | which things pause and for how long, compared with and without | two rendered sheets watched at speed |
| Registration | what stays still, what is trend, what is jitter | `frame_registration.py measure` on declared regions |
| A loop | a cycle length every component divides, closing in position and speed | `loop_seam.py check --region` |
| A delivery format | what must survive (alpha, colours, reach, size) | the decoded read-back of `sequence_encode.py` |

## Failure signatures and where to look

| Signature | Likely cause | First move |
|:--|:--|:--|
| Movement stutters | a long move held on twos, or mismatched layer cadences | check the step against `max_step_px`; add a drawing or shorten the hold |
| An accent lands late | the accent sits inside a hold | put a new drawing under it |
| Brightness pulses frame to frame | automatic exposure or white balance, unsteady lamps | audit the captures; fix the source; then level |
| The whole drawing shifts on a boil cycle | registration error read as boil | measure; register the frames |
| A texture swims over a moving subject | overlay fixed to the frame | draw it with the subject, or keep it off the subject |
| A shape stretches across a pass-behind | topology change interpolated | add a break key |
| A hitch each loop | repeated endpoint or hold across the seam | check the seam; drop the duplicate |
| The delivered file plays slow or short | delays under 20 ms raised, or an encoder retimed it | read timing back against the sheet; merge frames or change format |
| A light halo on a dark page | GIF alpha flattened on white | matte with the real background, or APNG or WebP |
| Elements look pasted together | no stated reason or rules | write the reason; set each axis |
| Dark fringes at edges | colour not premultiplied through a blur | filter associated colour |

## Cross-domain conditions

Apply these only when present; the owning reference holds the detail.

- **Colour and grade:** correct white balance once per set-up, never per frame, and state the composite space.
- **Compositing and plates:** composite with alpha handled as stated, check masks over dark and light backgrounds, and put a camera or lens record with every plate that will take added elements.
- **Performance and acting:** an internal state must read from the posed drawing; act it out and film it before drawing when it is unclear.
- **Accessibility:** a still or reduced-motion equivalent carries the meaning, flashing is screened, and boil or grain over large areas is checked for flicker.
- **Delivery hosts:** GIF, APNG and WebP differ in alpha, colour and timing clocks; decode what was delivered.

## Readiness to deliver

A shot is ready when its sheet, manifest and delivered timing agree, registration and flicker were measured and fixed at their source, boil and grain are a stated amount, every topology change is keyed, loops close in position and speed on the decoded file, layers composite with alpha handled correctly, the encoded file was decoded and compared with the master, the flash screen ran, the result was watched at speed, and every check is reported as run or NOT RUN.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference.
- **Hard gate first:** flashing, loop closure, delivered timing, kept originals and the stated composite space are pass-or-fail conditions applied before any preference or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before fixing the exposure plan, the drawing or capture method or the delivery format.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs, and the other reference supplies only the interface detail.
- **Conflicting sources:** the user's brief comes first, then the delivered file and what was measured on it, then the owning reference. Report a contradiction instead of averaging it away.

| Open decision | Load |
|---|---|
| exposure sheets, cadence, limited animation, holds, impact pauses, reverse or ping-pong, reading time, omitted action, flash screening of drawn frames, carrying a shot to a new cut or rate | `references/exposure-timing-and-holds.md` |
| pose-first or straight-ahead, keys, breakdowns, spacing, frame budgets, pushing a pose, squash and stretch, paths, morphs, reading a performance, overlays against a design | `references/keys-breakdowns-and-inbetweens.md` |
| line roles and weight, lost and broken edges, contact, rim and highlight marks, texture bands, grain direction, imperfection, which layer owns a cue | `references/line-edge-and-material-language.md` |
| speed lines, inked shade, ink and paint mixing, wet-ink spread, colour plates, halftone, painterly reduction, write-on, material breaks, displacement warps | `references/drawn-effects-and-inked-form.md` |
| tracing from footage, keyed and interpolated shapes, mattes, painted light, chatter, mask and region cleanup, centrelines, smallest edit, mapping to the source | `references/rotoscope-paint-and-cleanup.md` |
| why media are combined, medium changes in a story, cut-out layout, living photographs, transitions, masks, alpha-over, spill, order of operations | `references/mixed-media-layering-and-registration.md` |
| line boil, handmade variation, cycle closure, gait cycles, return frames, cross-dissolved seams, repeating fields, diagnosing a delivered loop | `references/loops-repetition-and-handmade-variation.md` |
| planning and auditing a physical shoot, camera and light, registration, flicker, lens and geometry records, handing plates on | `references/stop-motion-capture-and-registration.md` |
| testing designs in real materials, practical versus simulated, replacement plates, puppets and replaceable parts, marks on a persistent surface | `references/physical-construction-and-capture-media.md` |
| zoetrope, phenakistoscope, praxinoscope, strobe turntable, slit and pulse timing, printable strips and discs, environment-driven works, strobing context | `references/zoetrope-and-physical-cyclic-displays.md` |
| scan and plate light, white balance, tone curves, equalisation, RAW, brackets, fusion, haze, merging captures of a pose, lettering clean-up | `references/scan-and-plate-treatment.md` |
| denoising, deblurring, compression artefacts, periodic patterns, band-separated edits, transforms and pyramids | `references/frame-restoration-and-frequency-tools.md` |
| manifests, conversion, resampling, sharpening, timebase, palettes, GIF, APNG, WebP, measures against the master, enlargement, reels, resumable jobs | `references/frame-sequence-palette-and-delivery.md` |

### Tie-break rules for overlapping references

- **Timing:** exposure owns the sheet, cadence and holds; keys owns how drawings are made and spaced; loops owns whether a cycle closes.
- **Capture and plates:** stop-motion capture owns the shoot, registration and flicker; scan and plate treatment owns tone and light after capture; restoration owns noise, blur and frequency work.
- **Marks and layers:** line and edge owns what marks mean and follow; drawn effects owns building effects; rotoscope owns shapes through time; mixed media owns how media combine and composite.
- **Delivery:** delivery owns files and what was delivered; exposure owns the schedule it must match; loops owns the seam of the decoded file.
- **Physical works:** physical construction owns making and testing objects; zoetrope owns cyclic displays and their flashing context.

### Deterministic tools

Run `--help` before first use. Every script has `--self-test`, writes only to an explicit output, refuses to replace a file or a used folder without `--force`, never writes over an input, and prints a JSON report with PASS, WARN or FAIL findings that say what to do. Numpy is needed throughout, Pillow for images, scipy for tracking, warping and smoothing, and jsonschema is not required.

- When building or checking an exposure sheet, rendering it to frames, reading delivered timing back, or retiming it, run `scripts/exposure_sheet.py` (`check`, `render`, `read`, `retime`).
- When numbering a frame folder, writing or validating a timing manifest, setting a hold or quantising durations for GIF, run `scripts/frame_manifest.py` (`scan`, `collect`, `validate`, `inspect`, `normalise`, `hold`, `quantize`).
- When encoding GIF, APNG or WebP, checking the palette or reading an encode back, run `scripts/sequence_encode.py` (`encode`, `palette`).
- When auditing physical captures for numbering, camera settings, exposure, focus, misfires and repeats, run `scripts/capture_check.py` (`audit`, `list`).
- When measuring registration or drift on declared regions or marks, or aligning frames by the measurement, run `scripts/frame_registration.py` (`measure`, `marks`, `points`, `align`).
- When measuring or correcting exposure flicker, or screening frames for flashing, run `scripts/flicker_flash.py` (`measure`, `correct`, `flash`).
- When making light-table composites, labelled frame sheets, in-between charts or spacing measurements, run `scripts/onion_sheet.py` (`onion`, `sheet`, `chart`, `spacing`).
- When spending a frame budget across segments, run `scripts/inbetween_optimizer.py` with a plan checked against `assets/inbetween-budget.schema.json`.
- When making or measuring line boil, run `scripts/line_boil.py` (`make`, `measure`, `series`).
- When checking a loop seam, finding a return frame or closing a cycle by cross-dissolve, run `scripts/loop_seam.py` (`check`, `return`, `dissolve`, `pair`, `metrics`).
- When cleaning scans into line layers, flattening paper light, or making a tracing guide from footage, run `scripts/scan_cleanup.py` (`lines`, `guide`).
- When keying, smoothing and compositing rotoscope or painted-light shapes, run `scripts/roto_shapes.py` (`build`, `chatter`) with shapes checked against `assets/roto-shapes.schema.json`.
- When planning a zoetrope, phenakistoscope, praxinoscope or strobe turntable, or laying out a printable strip or disc, run `scripts/zoetrope_layout.py` (`plan`, `strip`, `disc`).
- `scripts/_fbf_io.py` and `scripts/_fbf_ops.py` are imported by the other scripts for atomic, overwrite-protected writes, 16-bit PNG access, registration and image operations; `scripts/_schema_check.py` is imported by the scripts that read JSON (`exposure_sheet.py`, `capture_check.py`, `roto_shapes.py`, `inbetween_optimizer.py`) to validate their input against the schemas below. Never run them directly.

### Assets

- When planning a real job, use `assets/animating-frame-by-frame-worksheet.md`: the worksheet for the shot, cadence, making, line and material, layers, loops, delivery and checks.
- When writing an exposure sheet, follow `assets/exposure-sheet.schema.json`, the input contract of `exposure_sheet.py`.
- When writing a capture plan, follow `assets/capture-registration.schema.json`, the input contract of `capture_check.py audit --plan`.
- When writing rotoscope or painted-light shapes, follow `assets/roto-shapes.schema.json`, the input contract of `roto_shapes.py`.
- When writing a frame budget, follow `assets/inbetween-budget.schema.json`, the input contract of `inbetween_optimizer.py`.
</resource_routing>

<output_format>
Deliver the sheet, frames, plan, files, critique or fix first. Then give only what someone needs to rebuild or trust it:

- the shot's purpose, medium, cadence and loop decision;
- the exposure sheet or manifest, and for physical work the capture plan and audit;
- the commands run, with their reports reduced to PASS, WARN, FAIL or NOT RUN;
- the delivered files with their decoded read-back (frames, delays, total time, loops);
- what was watched at speed, and what was not tested (devices, hosts, venues, people).

Do not claim a render, a playback, a shoot, a venue test or a measure that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: the sheet, the manifest and the delivered timing agree; originals and the unpainted source are kept; registration and flicker were measured and fixed at their source; the flash screen ran and any strobed context is stated and warned; loops close in position and speed on the decoded file; layers composite on associated colour in a stated space; the encoded file was decoded and compared; and every check is reported only as run.
</constraints_reminder>
