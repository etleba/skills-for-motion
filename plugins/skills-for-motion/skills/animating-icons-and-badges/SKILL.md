---
name: animating-icons-and-badges
description: "Design, build, check and deliver tiny animated and static badges, status marks, micro-badges, micro-widgets and compact data displays (sparklines, status strips, matrices) for READMEs, docs and app interfaces: honest values and freshness, finite settle-first SVG motion, GIF/APNG/WebP encoding, pixel craft, contrast and colour-vision checks, reduced motion and host compatibility. Use when the job is a compact artefact's content, motion, rendering, validation or delivery; do not use for static-only design with no temporal behaviour to design or evaluate."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, SciPy and numpy (requirements.txt)."
---

# Animating Icons and Badges

<identity>
Make small marks that tell the truth at a glance and keep telling it after the motion stops. A badge is read in under a second, at the edge of attention, many times over, in hosts that may never animate it. Decide the question it answers and the state it settles on first, give motion one finite job, craft every pixel at delivered size, and ship files whose behaviour has been checked on the real host.
</identity>

<constraints>
1. Every displayed value, state, colour and symbol MUST trace to a real source field or computation. Missing, unknown or stale data MUST appear as its own visible state, never as zero, a default colour or success.
2. The settled still MUST carry the complete meaning. Its base attributes MUST equal the final animated state, so non-animating hosts, screenshots, reduced-motion viewers and the end of the animation show the same truth.
3. Motion MUST have one stated job and MUST be finite. Auto-playing motion in an image badge MUST end within 5 seconds on a complete still, and an infinite loop is allowed only while an ongoing process is truly ongoing.
4. Motion MUST NOT imply freshness, measurement or activity that did not happen. Freshness MUST come from a printed measured-at time or version, not from replayed animation.
5. Flashing above three per second is FORBIDDEN. Every state MUST be distinguishable without colour, and badge text MUST meet 4.5:1 contrast on every background it ships on.
6. Judgement MUST be made at delivered size and pixel ratio, at real speed, on the real host. Smoothed enlargements and design-tool previews MUST NOT be used to approve pixels or timing.
7. Image embeds MUST NOT depend on scripts, external fonts, external images or inner links. Every animated asset MUST ship with a same-size static partner holding the settled state.
8. Encoded media MUST be decoded and compared with its source: frames, exposures and play count read back. A requested setting is not a delivered result.
9. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, each naming whether it ran on a draft or on the delivered files. A structural pass is not design approval.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **Name the question and the form.** Write the viewer's question and choose badge, micro-badge, micro-widget, card or hero strip by the capacity it needs. Do not shrink a card into a badge.
2. **Bind the content.** For label, value, state and qualifier, write the source, the unknown state and how freshness is shown. Decide the regeneration route from how fast the data changes.
3. **Design every state as a still.** Passing, failing, pending, unknown and stale each read correctly without motion and without colour, on light and dark backgrounds.
4. **Choose the host and medium.** Inventory how each surface embeds, animates, themes and caches the asset; pick the simplest medium that keeps the behaviour, and plan the fallback chain.
5. **Give motion one job,** or none. Set plays, total time, easing and the emphasis window from the event's real age. Make the base state the settled state.
6. **Craft at size.** Fit and measure text in the expected font, centre optically, snap strokes, and check every delivered size and pixel ratio.
7. **Build.** Use `compact_motion_builder.py` for SVG badges, `microvisual_lab.py` for data marks, and capture plus `badge_raster_encode.py` for raster formats. Record the commands.
8. **Check.** Run the lint, container, loop, flash, colour and bundle tools on drafts while building, and again on the delivered files. Then review key frames at 1x and enlarged, and watch the real thing at speed in context.
9. **Package and embed.** Ship animated and static partners and theme variants with explicit sizes, a snippet that selects them, alt text that carries the state, and an outer link to evidence or a checked action.
10. **Validate from a fresh copy and hand off.** Hand off the files, the commands, what was checked, and what is untested and marked NOT RUN.

## Motion jobs at badge scale

| Job | Typical motion | Settles on |
|---|---|---|
| A state changed | one transition from old to new state or value, values taking turns rather than cross-fading | the new state |
| A check was just performed | one sweep across the badge | the result plus its measured-at time |
| Something is in progress | an activity glyph, looping only while true | the outcome when it finishes |
| A value updated | count or slide from the previous value, tabular figures, reserved width | the exact new value |
| Identity | a short signature derived from the subject's own action, played once | the mark at rest |
| None | static | the badge |

## Failure signatures and where to look

| Signature | Likely cause | First move |
|---|---|---|
| A host shows a different state from the animation's end | base attributes are not the settled state | rebuild settle-first; lint for base-differs-from-end |
| The final value flashes, then the animation starts | SMIL begin offset | start at 0 s and hold the first value through keyTimes |
| Badge text overflows or clips on some machines | viewer's fonts differ; no fallback | measure in the expected font, pin textLength, add a generic family |
| GIF looks slow | delays under 20 ms raised by browsers | merge frames or use APNG or WebP |
| Light halo on dark pages | GIF binary alpha flattened on white | matte per theme, or APNG or WebP |
| Trails behind moving shapes | missing frame disposal | dispose to background; audit the decoded loop |
| A hitch each loop | last frame duplicates the first | drop the duplicate; check the wrap step |
| Colours shimmer between frames | per-frame palettes or temporal dither | one shared palette, dither off on flat colour |
| Image stays old after an update | stale origin, cache headers or proxy | find the layer before choosing a remedy |
| Red and green states confused | colour-only distinction | add shape or word; check simulated colour vision |
| Value text fails contrast | bright fill with white text at 11 px | darken the fill or change the text colour; recheck both themes |
| Row feels busy | several animated badges or decorative detail | let at most one thing move; quiet the competitor |

## Cross-domain conditions that change a compact artefact

Apply these only when they are present; the owning reference holds the detail.

- **Data:** keep missing apart from zero, keep peaks through downsampling, state the interval and denominator, and check totals against subgroups.
- **Type and language:** use tabular figures for changing values, shape scripts before animating them, design from logical directions for right-to-left, and plan for translation length and user font scaling.
- **Brand and story:** derive motion from the subject's own actions, keep a long identity's smallest recognisable relation in short forms, and stage a story only where the size can hold cause, change and consequence.
- **Interaction:** feedback matches what the system knows, errors recover in place, exits follow layout presence, and focus and targets stay usable.
- **Access:** reduced motion yields the complete still, forced colours keep state boundaries, flashing is screened, and moving area is measured.
- **Raster pipelines:** keep a lossless master, an explicit exposure schedule, and one palette from representative frames.

## Readiness to deliver

A compact artefact is ready when an unfamiliar viewer reads the intended state first, every value traces to its source with freshness visible, the still and the final frame match, the motion is finite and has one job, text and states pass contrast and colour-vision checks on every theme, the delivered files were decoded and audited, and the bundle validates from a fresh copy with its snippet viewed on the real host.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference.
- **Hard gate first:** honesty of values, the settled still, flash limits, contrast and host blocking are pass-or-fail conditions applied before any preference or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before settling the value, its freshness, the settled frame, the host's rendering or the motion.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs, and the other reference supplies only the interface detail.
- **Conflicting sources:** the user's brief comes first, then the delivered file or host behaviour as observed, then the owning reference. Report a contradiction instead of averaging it away.

| Open decision | Load |
|---|---|
| what the badge says, form and capacity, reading order, text versus symbol versus chart, binding values to sources, signals worth showing, rows and lists, first-read testing | `references/badge-information-architecture.md` |
| padding, optical centring, symbol-family balance, spacing vocabulary, curves, corners, strokes, polarity, pixel snapping, raster grids, rendering at each size and pixel ratio | `references/micro-composition-and-pixel-craft.md` |
| typeface and size, figures, measuring text, fonts in image embeds, font licences, animated text, shaping, right-to-left, translation, locale formats, user font scaling | `references/labels-type-and-localisation.md` |
| text contrast, APCA, state colours by theme, colour-vision simulation, light and dark design, forced colours and host display settings, flashing, motion exposure, reduced-motion equivalence | `references/colour-contrast-and-access.md` |
| SMIL or CSS authoring, settle-first base state, timing and easing, stagger, reveals, draw-on, masks, morphs, value and data transitions, layer setup, file size | `references/finite-vector-motion.md` |
| play policy, plays and total time, emphasis tied to event age, relative versus absolute time, seams, loop diagnosis, return-frame search, repetition cost, entrance and idle | `references/loops-settling-and-repeated-viewing.md` |
| host capability, GitHub README path, choosing a medium, Lottie, fallback chains, network limits, QR and other machine-readable codes | `references/medium-capability-and-compatibility.md` |
| frame masters, exposure schedules, GIF, APNG, WebP, palettes, dither, transparency and mattes, disposal, resampling, sharpening, lossy artefacts, timebase quantisation | `references/raster-animation-and-palette.md` |
| sparklines, bars, part-to-whole strips, status matrices, processes, state timelines, events, calendars, thresholds, deltas, distributions, uncertainty, rolling ratios, subgroups, feeds | `references/compact-data-displays.md` |
| interactive or live widget states, progress and skeletons, field feedback, attention level, recovery and undo, entrances and exits, focus, hover and targets, persuasive tricks, motion tokens, sound and haptics | `references/micro-widget-states-and-feedback.md` |
| symbol choice and testing, state modifiers, symbol families, motion from the subject, subject research and vocabulary, brand signatures and theme variants, micro-stories | `references/symbols-signatures-and-micro-stories.md` |
| alternatives to compare, stress cases, alternation and family tests, task-based reading tests, choosing among candidates | `references/prototype-comparison-and-stress.md` |
| key-frame review sheets, matched comparisons, silhouette, value, difference and alpha views, asset contact sheets, reels | `references/review-sheets-and-contact-sheets.md` |
| which check sees which layer, capturing browser motion, transition and performance diagnosis, concurrent motion, PSNR and SSIM, size outliers, text survival, stale embedded images, reporting | `references/diagnostics-and-validation.md` |
| regeneration and freshness architecture, packaging the file family, the embed snippet, alt text, the outer link and action badges, format and crop variants, bundle validation | `references/embedding-packaging-and-delivery.md` |

### Tie-break rules for overlapping references

- **Content and data:** information architecture decides what the badge says and whether a chart belongs; compact data displays decides how the chart encodes the data.
- **Pixels and type:** micro-composition owns geometry and pixel fitting; labels and type owns the choice, measurement and behaviour of text.
- **Motion and repetition:** finite vector motion owns how one play is built; loops owns how often it plays, how it ends and how it repeats.
- **Medium and delivery:** medium capability decides what the host can show; embedding decides how the chosen files are packaged, linked and refreshed.
- **Colour:** colour and access owns contrast, colour-vision and host display settings; data displays and symbols own what the colours mean.
- **Checking:** diagnostics owns which tool checks what; review sheets owns how people look at frames; prototype comparison owns choosing between candidates.

### Deterministic tools

Run `--help` before first use. Each script checks or builds a bounded thing and has `--self-test`; every script that writes a file refuses to replace it unless `--force` is given. Pillow is needed for raster work, numpy for frame analysis, and jsonschema (optional) for manifest schema checks.

- When building an SVG badge, run `scripts/compact_motion_builder.py` with `badge` for settle-first reveal, change, scan, pulse or progress motion in SMIL or CSS with a static partner, or with `spritesheet` when packing frames for a host that steps them itself.
- When a badge carries data, run `scripts/microvisual_lab.py` to build sparklines, bars, strips, state timelines, event marks, bullets, matrices or calendars that keep missing data and peaks honest.
- When fitting text, checking optical centre, balancing a symbol family or checking pixel phase, run `scripts/micro_layout_lab.py` (text-fit, centre, family, snap).
- When checking an SVG for an image host, run `scripts/badge_svg_lint.py` for blocked features, timing, infinite runs, the settled state, fonts and the accessible name.
- When inspecting delivered media, run `scripts/badge_media_inspect.py` for format, size, frames, delays, play count and decode.
- When preparing raster frames, run `scripts/badge_frame_sequence.py` with `inspect` on the folder, then with `manifest DIR --output schedule.json` to write the exposure schedule that `badge_raster_encode.py --manifest` reads.
- When encoding GIF, APNG or WebP, run `scripts/badge_raster_encode.py`; it builds a shared palette, quantises timing, merges identical frames and compares the decoded result with the source.
- When an animation repeats or settles, run `scripts/badge_loop_audit.py` for the seam, holds, focal events, stable regions, total run and return-frame candidates.
- When anything flashes or moves over a large area, run `scripts/badge_motion_exposure.py` for flash screening and area-time motion exposure.
- When choosing or checking colours, run `scripts/badge_colour_check.py` for WCAG and APCA contrast, state colours per theme and colour-vision confusions.
- When reviewing variants, run `scripts/badge_review_sheet.py` for key frames at 1x and enlarged on each background.
- When releasing a bundle, run `scripts/validate_badge_bundle.py` on its manifest from a fresh copy.
- `scripts/_compact_io.py` is imported by the other scripts for atomic, overwrite-protected writes and frame loading; never run it directly.
- `scripts/_schema_check.py` is imported by `validate_badge_bundle.py` to check a bundle manifest against `assets/badge-manifest.schema.json` before any media is decoded; never run it directly.

### Assets

- When filling in a real job, use `assets/animating-icons-and-badges-production-template.md`: the worksheet for question, sources, states, motion, host, build commands, checks and delivery.
- When writing a bundle manifest, follow `assets/badge-manifest.schema.json`, the input contract that `validate_badge_bundle.py` checks.
</resource_routing>

<output_format>
Deliver the badge, files, specification, critique or fix first. Then give only what someone needs to rebuild or trust it:

- the question it answers, its form, and the source and freshness of each value;
- the motion's job, plays and total time, and the settled still;
- the build commands and the checks run with their results (PASS, WARN, FAIL or NOT RUN), and whether each ran on a draft or on the delivered files;
- the embed snippet with alt text and link;
- hosts, devices or conditions not tested.

Do not claim a render, playback, host test or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: every value traces to a source and unknown looks unknown; the still and the final frame match; motion is finite with one job and under 5 s in image embeds; nothing flashes; states differ without colour and text meets contrast on every theme; the media were decoded and checked on the delivered files; the bundle validates from a fresh copy; and every check is reported only as run.
</constraints_reminder>
