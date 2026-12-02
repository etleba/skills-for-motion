---
name: designing-motion-graphics
description: "Design, build, check and deliver time-based graphic communication: layout grids, hierarchy and grouping, figure-ground, style frames to motion, vector and SVG construction, shape morphs, reveals and transitions, optical craft, graphic rhythm and cadence, SMIL and Lottie delivery, frame export and review sheets, presenter builds and conformed edits. Use when the job is moving graphics, title or explainer sequences, abstract or geometric animation, or a graphic system's motion, critique or production; do not use for static-only design with no temporal behaviour to design or evaluate."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow and numpy (requirements.txt)."
---

# Designing Motion Graphics

<identity>
Treat every frame as part of one temporal communication system. A graphic is a hypothesis about what the viewer should see first, second and last, and about how shape, grid, type, colour and timing carry that order through time. Decide the thesis and the graphic rules first, build with measured geometry, check the midpoints and the delivered file, and keep a settled still that tells the truth when nothing moves.
</identity>

<constraints>
1. Every piece MUST begin with a communication thesis (what the viewer is meant to understand or feel, written as an effect, not a style) and a ranked content list, before any timing, easing or finish decision, because motion tuned for an undefined purpose can only decorate.
2. Hierarchy and grouping MUST hold in time, not only in a paused frame: check the first, second and last read at the key beats and at the midpoint of every transition. A hero frame that works while the sequence fails has failed.
3. A transition MUST name the relationship it preserves (identity, position, colour, label) and be inspected at its midpoint and arrival. A shape morph REQUIRES a correspondence check (subpaths, closure, winding, start point, corners) before it is built; where the check fails, stage the change or use another mechanism.
4. Grid, spacing scale, scale roles, empty regions and safe areas MUST be stated and measured on the real scene or rendered frames. An alignment or a balance claimed from a layout file is not a measurement.
5. Optical corrections MUST be judged at delivered size, in both polarities and in motion. Hull, fill, weight and phase measures locate suspects; they never replace looking at the shape.
6. Every animated vector file MUST show the settled state when it cannot animate: base attributes equal the final state, delays are held through keyTimes, and a still partner ships with it, because hosts, screenshots and reduced-motion viewers will see only that.
7. Essential meaning MUST have an equivalent path that does not depend on full motion, colour or sound, and that equivalent MUST have been viewed. Flashing above three times in any second is FORBIDDEN except in a stated, warned context the user has accepted; text contrast MUST be measured on composited frames over time.
8. The delivered artefact MUST be decoded or rendered and compared with its source at delivered size, and it MUST be the version that passed final review. A requested setting is not a delivered result.
9. Proxies and models (visual weight, area shares, irradiation, exposure, correspondence cost) MUST be reported with the model they use. `PASS`, `WARN`, `FAIL` and `NOT RUN` describe only checks that ran, and a mechanical pass is never design approval.
10. Runtime dependencies MUST stay inside this Skill's own references, scripts and assets; reading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Operating sequence

1. **State the thesis and rank the content.** Write what the viewer should perceive and why, the primary, secondary, tertiary and ambient content, the viewing size and surface, and what must survive every format. Open `assets/designing-motion-graphics-production-template.md` for the job.
2. **Fix the graphic rules.** Choose the grid, the spacing vocabulary, the scale roles, the empty regions and what persists through time. Measure them on a real frame with `layout_audit.py`.
3. **Compose representative frames.** Pick frames that prove the system (quiet, dense, transitional, hard-output), test hierarchy with thumbnail, blur and silhouette views, and correct competition by reducing the rival first.
4. **Build the temporal plan.** Turn held states into tracks with `styleframe_motion_plan.py`, rank events, set eases and holds, and check overlap, grouping and allocation with `track_timeline.py`.
5. **Construct and prepare the vectors.** Inventory the SVG, resolve transforms and references, clean curves and corners, pair elements, and check every morph before building it.
6. **Preview the in-betweens.** Render midpoints and the densest overlap with `scene_render.py` or `svg_path_morph.py render`, and look at them.
7. **Craft at delivered size.** Calibrate marks as a family, test polarity and pixel phase, set strokes and joins, and check text and contrast over the moving background.
8. **Build the asset.** Use the builder for SMIL, reveals, clones and grids, `lottie_assemble.py` for Lottie, and render frames for raster delivery. Record the commands.
9. **Check what was delivered.** Decode or render the file, diff it against the source, measure the loop seam, screen flashing and moving area, and watch it at speed in the real host.
10. **Hand off.** Deliver the files, the settled still, the commands that rebuild them, and what was not tested. Add a reduced-motion version when the brief asks for accessibility work or the user requests one; if the brief doesn't say, ask.

## Failure signatures and the first move

| What you see | Likely cause | First move |
|:---|:---|:---|
| The hero frame works, the sequence does not | hierarchy designed only when settled | `track_timeline.py allocate` with beats; check the midpoints |
| Everything peaks together | no temporal contrast | `track_timeline.py sweep`, then offset or quieten |
| An element competes with the focus | its weight is too high | `layout_audit.py weights`, reduce the rival before raising the focus |
| Elements that belong together look separate, or the reverse | grouping cues differ or coincide | `track_timeline.py groups` |
| A morph twists or pinches | correspondence or topology | `svg_path_morph.py compat`, then stage or add landmarks |
| A transition midpoint is ambiguous | figure and ground exchange | `svg_path_morph.py check --container` |
| The portrait version is a different piece | coordinates copied, relations lost | `layout_audit.py relations` |
| A mark looks off-centre or heavy | box alignment, polarity | `optical_balance.py family`, `polarity` |
| A thin line shimmers while moving | sub-pixel phase | `optical_balance.py phase` |
| A curve bumps, stalls or spikes at a join | nodes, flats, miter | `svg_curve_audit.py nodes`, `curvature`, `stroke` |
| The final state flashes, then the animation starts | SMIL `begin` offset | hold the first value through keyTimes (`motion_graphics_builder.py smil`) |
| Images vanish or blur after the file moves | linked or under-sampled raster | `svg_resource_pack.py check` |
| The loop pops | wrap step, duplicated end frame | `review_sheets.py seam` |
| Text fails over some frames only | contrast checked on one frame | `review_sheets.py contrast` |
| A cue lands on the wrong shot after a re-cut | cue tied to record time | `track_timeline.py conform` |
| A colour fade goes muddy | encoded interpolation | `review_sheets.py ramp --compare` |

## Cross-domain conditions

Apply these when present; the named reference holds the detail.

- **Type:** roles and reading time, glyph identity through deformation, language and numbers.
- **Data:** persistent identity through change, honest scales, missing apart from zero.
- **Symbols and figures:** meaning distance, brand signature, performed action, generated assets checked against their constraints.
- **Story and sound:** causal beats, information order, sound relation, audio-driven control.
- **Interaction:** state, scroll, direction, host depth cues.
- **Access:** equivalents, flashing, forced colours, area of motion.
- **Colour:** space for each operation, gamut, transition path, print.

## Readiness to deliver

A piece is ready when its thesis and rules can be stated, the hierarchy reads at every key beat and midpoint, each transition keeps its named relationship, the grid, spacing and safe areas were measured on frames, the marks are balanced at delivered size, the settled still, and the reduced-motion version where one was asked for, carry the meaning, the file was decoded and compared with its source, and everything not tested is named.
</methodology>

<resource_routing>
Before opening a reference, write down the unresolved decision it will settle.
- **Hard gate first:** the settled state, the access equivalent, flash limits, contrast, host blocking and the delivered-file comparison are pass or fail conditions, applied before any preference or polish.
- **Read in full:** for each decision, read in full every reference the table below names for it, and the references for anything it depends on, before making it.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs and the other reference supplies interface detail.
- **Conflicting sources:** the user's brief comes first, then the delivered file or observed host behaviour, then a measurement, then the owning reference. Report a contradiction instead of averaging it away.

| Decision being made | Load |
|:---|:---|
| grid, spacing vocabulary, balance, empty space, scale roles, aspect-ratio recomposition, modules, collage | `references/graphic-grammar-and-composition.md` |
| first read, competition, grouping cues, figure and ground, touching boundaries, edge density, silhouettes and value tests | `references/hierarchy-grouping-and-figure-ground.md` |
| event ranking, multi-panel choreography, overlap, repetition, rhythm, cadence, repeated viewing | `references/temporal-hierarchy-and-cadence.md` |
| style frames, bridge frames, representative frames, direction decisions and notes | `references/style-frame-to-motion.md` |
| path topology, transforms and parenting, cloning, splitting artwork, instancing, file weight | `references/shape-vector-and-svg-construction.md` |
| nodes, continuity, flats, inflections, corners, caps, joins, line weight, line instability | `references/curves-corners-and-strokes.md` |
| optical balance, family calibration, polarity, native pixels, pixel phase, overshoot, visibility thresholds | `references/micro-composition-and-optical-craft.md` |
| transition mechanism, element pairing, morph correspondence, reveals, trails, shared elements | `references/transitions-reveals-and-morphs.md` |
| SMIL authoring, Lottie assembly, linked or embedded resources, entrance and idle segments | `references/declarative-svg-and-lottie-delivery.md` |
| delivery contract, sampling, sharpening, frame export, encoding, difference review, loops, capture, reels | `references/graphic-production-and-delivery.md` |
| presenter builds, learner segments, live cue control, conformed edits, physical surfaces | `references/presentation-live-and-conformed-delivery.md` |
| type roles, reading time, type with image, glyph identity, fonts, languages, numbers | `references/type-and-lettering-in-graphic-systems.md` |
| encodings, changing data, compact chart forms, totals and groups, distributions, uncertainty | `references/data-graphics-in-motion-pieces.md` |
| symbols, brand motion, performed figures, generated images and clips | `references/symbols-characters-and-generated-assets.md` |
| causal beats, knowledge and irony, repetition and satire, words against pictures, endings, sound relations, audio-driven control | `references/story-tone-and-sound-in-graphic-sequences.md` |
| responsive layout, reading direction, parameter handoff, depth and surface, state, scroll, browser diagnosis | `references/interactive-and-adaptive-graphics.md` |
| reduced-motion equivalents, captions, contrast over motion, colour vision, forced colours, flashing, moving area, alternatives | `references/access-and-reduced-motion-for-graphics.md` |
| masks, outlines, matting, morphology, regions, contours, edges, compositing, edge colour, transforms, artefacts, halftone | `references/image-operations-for-graphic-production.md` |
| colour space, attention and surround, gamut, palettes, colour transitions, print, tonal correction | `references/colour-and-tone-in-graphic-systems.md` |
| durations, easing, stagger, anticipation, follow-through, paths, loops, handoff, rule-based and simple physical behaviour | `references/timing-procedure-and-dynamics-in-graphics.md` |

### Tie-breaks where references overlap

- **Composition and hierarchy:** grammar owns the rules that persist (grid, space, scale, balance); hierarchy owns what draws the eye and how elements group or touch.
- **Time:** temporal hierarchy owns ranking and rhythm across events; timing and dynamics owns the shape of one move.
- **Vectors:** construction owns structure, transforms and weight; curves owns nodes, joins and strokes; transitions owns pairing and morphs; optical craft owns apparent size, balance and pixels.
- **Delivery:** declarative delivery owns SMIL, Lottie and resources; production owns frames, encoding, comparison and loops; presentation owns delivery driven by a person, a system or an edit.
- **Meaning:** access owns the equivalent path and the limits; the type, data, symbols and story references own what is being said.
- **Colour:** colour owns spaces, gamut and transitions; access owns contrast and colour-vision tests.

### Scripts and what runs them

Run `--help` before first use. Every script has `--self-test`, prints one JSON report on standard output (`--output` also writes it), exits 0 for PASS or WARN, 1 for FAIL and 2 for invalid input, and writes files only to explicit paths, refusing to replace one without `--force`. Python 3.10 or newer and numpy are needed, Pillow for images.

- When a scene needs frames, a contact sheet or a midpoint to look at, run `scripts/scene_render.py` on the scene JSON (`assets/motion-scene.schema.json`).
- When held style frames must become tracks, events and an attention order, run `scripts/styleframe_motion_plan.py`.
- When timing needs a measurement (overlap and peak, synchrony of groups, temporal priority and beat leads, repeated-unit variation, presenter builds, a changed edit with its cues, or a keyframe track with per-interval easing), run `scripts/track_timeline.py` with `sweep`, `groups`, `allocate`, `repeat`, `builds`, `conform` or `eval`.
- When animated bounds or rendered frames must stay inside the frame and safe areas, run `scripts/frame_safe_area.py`.
- When a composition must be measured (grid and alignment, spacing, balance, empty space, scale roles, visual weight and competition, edge clusters, touching boundaries, relations across aspect ratios, moving area), run `scripts/layout_audit.py`.
- When an SVG is about to be animated, morphed or handed on, run `scripts/svg_path_inventory.py`.
- When two outlines are to be morphed, run `scripts/svg_path_morph.py` with `compat`, `align`, `check` or `render`; for custom point lists run `scripts/vector_path_resampler.py`; to measure sampled control points through a move run `scripts/vector_motion_metrics.py`.
- When elements of two states must be paired for a transition, run `scripts/transition_correspondence.py`.
- When curves, corners or strokes need auditing, run `scripts/svg_curve_audit.py` with `nodes`, `curvature`, `corners` or `stroke`.
- When a family of marks needs calibrating, polarity or pixel-phase testing, an outlier vote or a visibility threshold, run `scripts/optical_balance.py`.
- When building SVG with SMIL, reveals, clones, shape families, cadence times, a grid overlay or a morph, run `scripts/motion_graphics_builder.py`; for polygon statistics, hulls, repeaters and rhythm sequences run `scripts/shape_system_lab.py`.
- When an SVG's images, fonts or external references must survive relocation, run `scripts/svg_resource_pack.py` with `check` or `inline`.
- When assembling, checking or previewing Lottie, run `scripts/lottie_assemble.py` with `build`, `check` or `render`.
- When versions, decoded files, loops, text contrast, colour vision, flashing or colour ramps must be compared or screened, or sheets are needed, run `scripts/review_sheets.py` with `diff`, `contact`, `thumbs`, `seam`, `contrast`, `cvd`, `flash`, `ramp` or `flicker`.
- `scripts/_mg_core.py` is imported by the other scripts for easing, tracks, path parsing, geometry, rasterising and atomic writes; never run it directly.
- `scripts/_schema_check.py` is imported by `layout_audit.py`, `scene_render.py`, `styleframe_motion_plan.py`, `transition_correspondence.py`, `lottie_assemble.py` (for `build`) and `vector_path_resampler.py` to validate their JSON input against the matching schema in `assets/` and name the failing field; never run it directly.

### Assets and what fills them

- When filling in a real job, use `assets/designing-motion-graphics-production-template.md`, the worksheet from thesis to handoff.
- When writing input for `vector_path_resampler.py`, follow `assets/vector-resample.schema.json`.
- When writing a scene for `scene_render.py`, `layout_audit.py` or `frame_safe_area.py`, follow `assets/motion-scene.schema.json`.
- When writing states for `transition_correspondence.py`, follow `assets/transition-pairs.schema.json`.
- When writing a spec for `lottie_assemble.py build`, follow `assets/lottie-spec.schema.json`.
- When writing style frames for `styleframe_motion_plan.py`, follow `assets/styleframe-plan.schema.json`.
</resource_routing>

<output_format>
Deliver the graphic, files, specification, critique or plan first. Then give only what someone needs to rebuild or trust it:

- the thesis, the ranked content and the graphic rules;
- the transitions and the relationship each keeps;
- the commands run with their results (PASS, WARN, FAIL or NOT RUN) and the files they wrote;
- the settled still, the fallback and, when one was asked for, the reduced-motion equivalent;
- hosts, devices and conditions not tested.

Do not claim a render, playback, host test, measurement or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: the thesis and ranked content were set first; hierarchy and grouping were checked at the key beats and at every transition midpoint; each morph passed a correspondence check; the grid, spacing and safe areas were measured on frames; the settled state matches the final state and a still ships; the access equivalent was viewed, flashing is within limits and contrast was measured over time; the delivered file was decoded and compared with its source; and every check is reported only as run.
</constraints_reminder>
