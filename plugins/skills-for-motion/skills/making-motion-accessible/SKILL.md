---
name: making-motion-accessible
description: "Design, measure, build and review motion so people with different sensitivities, senses, languages, devices and viewing conditions can use it: flash and photosensitive screening of delivered frames, motion exposure and vestibular comfort (camera, zoom, parallax, scroll-linked effects), reduced-motion and equivalent channels, pause and bounded repetition, reading time and cognitive load, captions and audio description, alt text, contrast (WCAG and APCA) and colour-vision simulation through time, forced colours and host display settings, targets, focus and text scaling in rendered pages, recognition at small size, localisation, right-to-left motion and cultural meaning, review conditions and handoff. Use when the job is whether motion can be seen, read, operated or tolerated, or building its accessible form; do not use for static-only design with no temporal behaviour to design or evaluate."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks and a local Chrome, Edge or Chromium for browser capture."
---

# Making Motion Accessible

<identity>
Make motion that keeps its meaning when the viewer cannot see it, hear it, tolerate it, read it at that speed, hold the pointer steady or share the designer's language and screen. Decide what must reach everyone first, screen the delivered frames for what can harm, build the equivalent rather than assuming it, measure with real operations on real files, and say exactly which checks ran and which people and devices were not tested.
</identity>

<constraints>
1. Rendered frames MUST be screened for flashing before delivery. More than three general or red flashes in any one second above the area limit is FORBIDDEN unless the user has accepted the risk for a stated, warned context (strobed physical work such as a zoetrope): the rate, area and duration are written down, the warning reaches the viewer before the work starts, and a non-flashing route is offered where one is possible.
2. Essential facts, actions, outcomes and completion MUST reach people through a carrier that does not depend on motion, sound, colour or a transient effect. A reduced, static, text or audio path MUST keep every one of them.
3. A reduced-motion equivalent MUST be built and compared with the original wherever motion carries meaning, never assumed. End states, hierarchy and actions MUST survive, and a change of preference in the middle of a task MUST be honoured from the current state.
4. Motion that starts on its own and runs over five seconds, or repeats without end, MUST have a working pause, stop or hide control, or be bounded and settle on an informative still, unless it is essential.
5. Contrast, colour-vision and recognition checks MUST run on the delivered frames or composited colours at the size shown. The WCAG ratio is the conformance test, APCA and simulations are reported apart from it, and colour MUST NOT be the only cue for a state.
6. Targets, focus, text scaling and host preferences MUST be exercised in rendered states: targets at 24 CSS px or the spacing exception, focus visible and not obscured, resize to 200%, reflow at 320 CSS px and the four text-spacing overrides.
7. Direction, language and culture MUST be handled by meaning: logical directions with stated exceptions, text shaped for its script before animating, and interpretation tested with relevant people; nationality is never a proxy for a viewer.
8. Exposure, flash and camera figures MUST be reported as screening measures with the quantity named (area-time counts overlapping layers once); no figure is a comfort certificate or a medical threshold.
9. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, each naming whether it ran on a draft or on the delivered file. Screen-reader, keyboard, device, other-engine and participant testing is `NOT RUN` unless it was done.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Sequence for an accessible build

1. **Say who and what.** Write what the motion must communicate, who will meet it, on which devices and in which conditions. List the essential facts, actions and outcomes and what carries each.
2. **Find the risks.** Mark flashes and bright-dark cuts, large-field motion (camera, zoom, parallax, scroll-linked), autoplay and loops, text over moving backgrounds, colour-coded states, small or moving targets, text that must scale, and other languages or directions.
3. **Screen the harmful first.** Run the flash screen on draft renders while building and again on the delivered file, then measure exposure and camera motion. Fix at the source and screen the re-encoded file again.
4. **Build the equivalent.** Write the motion as tracks, build a reduced variant, compare it, audit the declared states, and give animated images and SVG a reduced source.
5. **Time what is read.** Check stable windows for on-screen text, caption speed and sync, and description gaps against the real copy and audience.
6. **Check colour and recognition.** Measure contrast through time, simulate colour vision on palettes and frames, and view the stress sheet at delivered size.
7. **Check the host and the page.** Lint the source for preference handling, render the page with each preference emulated, and check targets, focus, reflow and text spacing.
8. **Check language and direction.** Mirror by meaning, shape scripts, retime translations.
9. **Review with the right evidence.** Choose conditions from the risks, observe real tasks, and keep automated, expert and participant evidence apart.
10. **Hand off.** Give the delivered files, the commands run and their results, the reduced behaviour and everything not run.

## What to do first, by risk

| Risk | First move |
| --- | --- |
| flashing, strobing, bright-dark cuts, red alternation | flash screen on the encoded file, every background, real display size |
| big moving area, camera, zoom, spin, parallax | camera profile and exposure on frames; plan with the timeline budget |
| autoplay, endless loop, repeated flourish | bound it, settle on a still, add a control; test at real frequency |
| essential message only in motion, sound or colour | second carrier; coverage table; real channel-off test |
| text over a changing background | contrast through time over the background region |
| status or categories by colour | simulate three deficiencies; add shape or label |
| animated GIF, APNG, WebP, SMIL or video | paired still through `picture`; reduced path for SVG; paused video |
| tiny, moving or crowded controls | targets in every state; hit area apart from drawing |
| translated or right-to-left layout | mirror by meaning; recompute timing; shape scripts |
| a claim of "accessible" | name the evidence kind and what was not run |

## Failure signatures and where to look

| Signature | Likely cause | First move |
| --- | --- | --- |
| passes in the project, fails on the file | encode or scaling added flicker | screen the delivered file |
| reduced version loses an end state | attenuation applied to a position that is the message | crossfade or cut that track and compare |
| spinner removed, nothing says work is happening | motion removed with no pending sign | add text and a status role |
| text readable in the still, unreadable at speed | hold set by taste | check stable window against copy length |
| controls disappear under forced colours | state shown by background or shadow | add border, outline, underline or text |
| focus hidden behind a sticky bar | no scroll padding | change the bar and recheck |
| status colours merge in simulation | colour is the only cue | shape or label, then retest |
| exposure falls but the screen still sweeps | layers summed, not unioned | use the union figure |
| captions lag by a constant | track offset | shift the track; verify with audio sync |
| claims of support outrun the tests | evidence stretched | list what ran and mark the rest NOT RUN |

## How other motion work meets this Skill

Apply these only where they are present; the owning reference holds the detail, and the Skill that builds the work keeps its own mechanics.

- **Colour and light work** meets the flash limit, contrast through time and colour-vision checks here. **Frame-by-frame and physical work** meets the flash context rule here, including zoetropes.
- **Data and information work** needs text equivalents that carry values, units, denominators and unknowns, and honest unknown states.
- **Type and caption work** needs stable reading windows, shaped scripts and faithful captions.
- **Camera, spatial and 3D work** meets exposure, parallax and scroll-linked comfort here.
- **Interactive work** meets targets, focus, hover content, undo and preference handling here.
- **Compact and image work** meets paired stills, alt text and delivered-asset checks here.

## Readiness to deliver

The work is ready when the delivered file was screened for flashing, exposure was measured and compared with its reduced version, every essential fact has a second carrier, long or repeating motion can be stopped, text and states pass contrast and colour-vision checks through time, the page was rendered under each preference with targets, focus and reflow checked, languages and directions were handled by meaning, and the report names the people, devices and tools that were not tested.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference.
- **Hard gate first:** flashing, essential information, controls for long or repeating motion and contrast are pass-or-fail conditions; settle them before taste or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before measuring, building or presenting the accessible form.
- **Overlapping references:** follow the tie-breaks below; the owner of the decision governs, and the other supplies only the interface detail.
- **Conflicting sources:** the user's brief comes first, then the delivered file as measured, then the owning reference. Report a contradiction instead of averaging it away, and never override a hard gate for taste.

| Decision to settle | Reference to open |
| --- | --- |
| flash and flicker rules, general and red flashes, area limit, loop seams, encoder flicker, strobed physical work, hit flashes, stated and warned context | `references/photosensitive-flicker-and-flash-safety.md` |
| how much screen moves, area-time exposure, camera, zoom, rotation, parallax, scroll-linked motion, installations and large surfaces | `references/vestibular-spatial-comfort.md` |
| replacing or reducing motion, preference handling, reduced variants and their comparison, loaders, view changes, animated images and SVG, expression against reduction | `references/reduced-motion-equivalence.md` |
| pause, stop and hide, bounded loops, restart, repeat frequency, emphasis that decays, presentation and live controls | `references/user-control-pause-and-repetition.md` |
| reading time, stable windows, concurrent motion, competing animation, changing data, instruction, scroll continuity, urgency | `references/temporal-readability-and-cognitive-load.md` |
| essential information, captions, description, alt text, text equivalents of data forms, action parity, feedback channels | `references/essential-information-captions-and-actions.md` |
| contrast ratios and APCA, contrast over video, colour-vision models, palettes, scales, roles and themes | `references/colour-contrast-and-vision-simulation.md` |
| forced colours, increased contrast, reduced transparency, blur, dark mode, bold text, re-themed assets, theme variants | `references/host-display-preferences-and-forced-colours.md` |
| target size and spacing, focus, hover content, drag alternatives, text resize, reflow, spacing overrides, density, aspect ratios | `references/targets-focus-and-text-scaling.md` |
| recognition at small size, crowding, blur, greyscale, symbols, polarity, variable icons, type choice, hue-only distinctions | `references/recognition-under-reduced-vision.md` |
| right-to-left and logical direction, shaped scripts, translation timing, pseudolocalisation, locale formats, cultural meaning, symbol interpretation | `references/localisation-directionality-and-culture.md` |
| planning a review, choosing conditions, scenarios, task observation, comparisons, evidence kinds, reporting findings | `references/representative-conditions-and-inclusive-review.md` |
| handoff, proving the delivered file, fallbacks, constrained networks, image links | `references/implementation-handoff-and-proof.md` |

### Tie-break between overlapping references

- **Flash and exposure:** flash safety owns flash counts and the area limit; vestibular comfort owns area-time, camera and parallax.
- **Reduced and control:** reduced motion owns what replaces motion; user control owns pausing, bounds and repetition.
- **Timing and carriers:** temporal readability owns how long things must stay readable; essential information owns what carries the message and the captions that time it.
- **Colour and recognition:** the colour reference owns measurement and models; recognition owns drawing and testing the form at size.
- **Host and page:** host preferences own forced colours, contrast and transparency settings; targets and text scaling own size, focus and reflow in the rendered page.
- **Review and handoff:** the review reference owns choosing and reporting conditions; handoff owns proving the delivered artefact and what is passed on.

### Scripts to run

Run `--help` before first use. Each script is bounded and has `--self-test`; every script that writes a file refuses to replace it unless `--force` is given and never overwrites an input. Python 3.10 or newer with numpy and Pillow; ffmpeg is needed for video, and Chrome or Edge for rendered pages, and a missing one is reported as `NOT RUN`.

- When screening decoded frames, a video, an animated image or a frame folder for flashing, run `scripts/flash_luminance_audit.py`; it also reads regional luminance series and flash event lists before frames exist.
- When measuring how much screen area moves over time in frames, or the longest autoplay run, run `scripts/motion_exposure_audit.py`.
- When budgeting an authored timeline before rendering (overlap, concurrency, continuous motion, area-time), run `scripts/motion_exposure_budget.py`.
- When measuring camera translation, zoom, rotation and parallax in a shot, run `scripts/camera_motion_profile.py`.
- When building a reduced variant, comparing it with the original, scheduling readable text, mirroring motion for right-to-left, or writing the picture element for a still, run `scripts/inclusive_motion_builder.py` (`reduce`, `compare`, `readability`, `directionality`, `snippet`).
- When triaging authored events for which need an alternative, or checking cue reading speed, run `scripts/inclusive_motion_lab.py`.
- When comparing declared full and reduced states for lost information, actions, outcome, focus and error paths, run `scripts/reduced_motion_audit.py`.
- When checking that each essential requirement reaches every required channel and more than one kind, run `scripts/equivalence_manifest.py`.
- When checking source for motion with no reduced-motion rule, and for focus, hover, blur, zoom and forced-colours problems, run `scripts/host_preference_lint.py`.
- When loading a page with preferences emulated, checking targets, focus, reflow and text spacing, or checking target geometry from a list, run `scripts/rendered_state_check.py` (`page`, `targets`).
- When timing captions, on-screen text or audio description, run `scripts/caption_text_timing.py` (`captions`, `text`, `description`).
- When measuring WCAG and APCA contrast of colour pairs or of text over changing frames, run `scripts/contrast_check.py`.
- When simulating colour-vision deficiencies on palettes, stills or frames and finding colour collisions, run `scripts/cvd_simulate.py`.
- When viewing a frame at small size, low contrast, blur, greyscale, colour-vision and peripheral conditions, or testing a target for crowding, run `scripts/recognition_stress_sheet.py`.
- `scripts/_access_io.py` and `scripts/_access_colour.py` are imported by the other scripts for atomic writes, frame reading and colour maths; never run them.
- `scripts/_schema_check.py` is imported by the scripts that read JSON with a schema (`motion_exposure_budget.py`, `inclusive_motion_builder.py`, `reduced_motion_audit.py`) to check their input against `assets/`; never run it directly.

### Production assets

- When filling in a real job, use `assets/making-motion-accessible-production-template.md`: the worksheet for the job, essential carriers, screening, reduced version, reading, colour, host settings, people and delivery.
- When writing a timeline for the budget, follow `assets/motion-exposure.schema.json`.
- When writing a motion spec for the builder, follow `assets/motion-spec.schema.json`.
- When writing states for the audit, follow `assets/state-equivalence.schema.json`.
</resource_routing>

<output_format>
Deliver the motion, specification, reduced version, critique or fix first. Then give only what someone needs to rebuild or trust it:

- what must reach everyone and what carries it;
- the screens that ran, whether each ran on a draft or on the delivered files, and their results (PASS, WARN, FAIL or NOT RUN): flash, exposure and camera, contrast, colour vision, rendered page conditions;
- the reduced behaviour, its comparison with the original and the pause or stop control;
- the commands run and the files they ran on;
- the people, devices, assistive technologies and engines not tested.

Do not claim a render, a playback, a screen-reader pass, a participant result or a validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: the delivered frames were screened for flashing and any context above the limit is stated, warned and accepted; essential information has a second carrier; the reduced version was built and compared and keeps its end states; long or repeating motion can be stopped; contrast and colour-vision checks ran on delivered frames and colour is never the only cue; targets, focus, resize, reflow and spacing were exercised in rendered states; exposure and comfort figures are named screening measures; and every check is reported only as run, with the untested people and devices marked NOT RUN.
</constraints_reminder>
