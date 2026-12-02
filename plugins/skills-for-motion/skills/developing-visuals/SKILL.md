---
name: developing-visuals
description: "Develop and test what motion work should look like before and during production: visual thesis and world rules, reference analysis, exploration matrices and style wedges, style frames as temporal hypotheses, value structure and read order, shape language, silhouettes and negative space, cast and family tests, form refinement, edge language, detail hierarchy, motion-readiness tests, redlining and handoff, with tools that measure real images and frames. Use when the job is deciding, testing, revising or handing over a visual direction for work that moves; do not use for static-only design with no temporal behaviour, for locking and proofing a final look through a renderer, or for animating the performance itself."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, SciPy, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks."
---

# Developing Visuals

<identity>
Decide what moving work should look like, and prove it holds before it is built. A visual direction is a hypothesis about how the audience will perceive change over time, so write it as a thesis, explore genuinely different structures, build hierarchy in masses and values before finish, and test it on the hardest frame, at the smallest size, in motion. Measure real images and frames with the tools here, and then look at them.
</identity>

<constraints>
1. A direction MUST start as a written thesis that names the experience wanted, the visual behaviour that produces it and what is excluded. A list of adjectives is not a thesis, and nothing is drawn or rendered before one exists.
2. Alternatives MUST differ in a governing idea (proportion, silhouette, construction, causal model, camera logic, timing). A set that varies only colour, trim or surface MUST NOT be offered as options.
3. Hierarchy MUST be settled in masses, values and silhouette at delivered size before finish. Colour, glow, blur or texture MUST NOT carry a read that the values and masses do not, and a read that only hue carries MUST be declared and tested in greyscale, at small size and under colour-vision simulation (`scripts/value_structure.py ladder` renders protan, deutan and tritan views).
4. Every direction MUST be judged on its hardest condition and in motion: the smallest size, an extreme pose, the densest composition, the fastest move, repeated viewing. A still approved alone is not motion-ready.
5. Gaps that carry identity or articulation MUST be protected through poses, contacts, camera moves and reduced sizes. Accidental tangents and mergers MUST be fixed by pose, staging or spacing, never by an outline.
6. Every detail MUST have a parent mass, rhythm or purposeful counterpoint, and density MUST follow the focal hierarchy with quiet areas protected.
7. A revision MUST be the smallest edit that owns the problem, and the actual result MUST be compared with the previous version, including any change outside the region meant to change.
8. A measure, map, saliency peak or distance is a proxy that says where to look and MUST NOT be reported as approval. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, each naming the files it ran on (drafts, frames or the files being delivered), and taste is judged by looking at the images at intended size and speed.
9. A handoff MUST give the next department rules as relationships with ranges, examples and counterexamples, the representative range including the difficult states, and what is fixed, preferred, optional and unresolved. Research notes and process files MUST NOT be handed over as if they were rules.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **Write the thesis.** Fill the thesis worksheet: audience and viewing condition, point of view, the tension, three to seven world invariants, variable axes, exclusions and proof scenes. Test that it predicts choices in six or more domains and in the hardest scene.
2. **Analyse the references by mechanism.** Decompose each into what must and must not transfer, search more than one source family, and build a structural opposite before developing a favourite.
3. **Explore structurally.** Cross design axes with the conditions the work must survive, keep cosmetic axes held, render cells cheaply and compare them at one scale. Use wedges for one uncertain variable, and write the stop or pivot rule before the last round.
4. **Build the frames as temporal hypotheses.** Choose a frame set that covers identity, quiet, peak, type, transition, risk and format. Annotate the implied motion, block it with flat layers and fix the mergers.
5. **Settle structure before finish.** Reduce to three to five masses, protect the silhouette and its gaps, and confirm the read in value groups, in a squint and in greyscale.
6. **Test families and casts.** Line members up at comparable and at scene scale, sort them without colour or names, and separate what carries identity.
7. **Refine large to small.** Proportion and mass, then planes and transitions, then curves and joins, edges and detail passes, each stopped at the fidelity the delivered size shows.
8. **Test in motion.** Run the integrated short test on the hardest interaction: silhouettes through the poses, edges through the frames, stress at the delivered conditions. Feed findings back into the rules.
9. **Revise by the smallest edit.** State the change in observable terms, edit the smallest owner, compare with the previous version and check the neighbours.
10. **Hand off and prove it.** Give rules, frames, range and limits, and check that two people reproduce the look from them.

## What each question settles

| Question | Settled by | Reads as |
|---|---|---|
| Is the direction an argument or a mood? | thesis worksheet and its tests | predicts choices in six or more domains and in the hardest scene |
| Are the options really different? | `scripts/exploration_matrix.py plan`, `scripts/variant_board_manifest.py` | a structural axis varies and the proofs differ in layout and colour |
| Does the hierarchy hold? | `scripts/value_structure.py`, `scripts/saliency_sequence_proxy.py`, people | focus separates in value and the intended read comes first |
| Does the form survive pose and size? | `scripts/silhouette_lab.py`, `scripts/shape_language_lab.py` | gaps and masses hold at reduced size and through the move |
| Are edges and detail doing their jobs? | `scripts/edge_figure_ground.py`, `scripts/detail_density_grid.py` | edge roles follow hierarchy; detail peaks sit on the focus |
| Does it survive delivery? | `scripts/styleframe_stress.py` | primary regions pass at the delivered size, blur, travel and compression |
| Did the revision do only what was meant? | `scripts/design_drift_overlay.py` | change falls inside the intended region |

## Failure signatures and where to look

| Signature | Likely cause | First move |
|---|---|---|
| The direction is a list of adjectives | no causal tension or exclusions | rewrite the thesis with the because-through-like sentence |
| Twelve options, one idea | only cosmetic axes vary | re-plan with structural axes |
| The frame works only when settled | no motion affordances | annotate and block it with layers |
| The read disappears in greyscale | hue-only separation | add a value gap, or declare and test the hue-led read |
| Detail added to cover weak proportion | structure unresolved | return to masses and the invariants |
| Black shape is a blob | closed or weak gaps | open identity gaps, separate appendages |
| Characters confuse in the shot | similar proportion, axis and spread | line them up at scene scale and change the spread |
| Outline used to fix a merger | staging problem | change pose, camera or spacing |
| Edges swim or pop | unstable mapping | anchor to reference space; check persistence |
| Everything equally busy | uniform detail | map density; quiet support, protect rest cells |
| The fix changed other things | edit wider than the problem | redo with a mask; check change outside the region |
| Only one person can reproduce the look | rules written as coordinates | rewrite as relationships; run the reproduction test |

## Cross-domain conditions

Apply these only when present; the owning reference holds the detail.

- **Character and performance:** performed pose, timing and weight belong to the animation of the performance; here the design must supply protected gaps, a deformation envelope and permitted cheats.
- **Look and render:** material development, light, look locking and render proofing follow from the direction written here; this Skill decides how much material detail the hierarchy can afford.
- **Direction and graphics:** the decision about which route to take and the graphic system it sets sit above this work; this Skill supplies the tests that show whether a route survives (the integrated short test in `references/motion-readiness-and-style-exploration.md` and the hardest-condition matrix in `references/exploration-matrices-and-style-wedges.md`).
- **Access:** test every essential read in greyscale, at reduced contrast, under colour-vision simulation, at small size and with reduced acuity, and replace a hue-only distinction with a value, shape, spacing or timing cue; `references/value-structure-and-read-order.md` holds the checks.
- **Generated imagery:** check the generator's default first, give each conditioning image one role and compare output with the brief.
- **Physical production:** prove replaceable parts, seams and registration under the capture camera before building the full asset.

## Readiness

A direction is ready when the thesis predicts concrete choices, the options differ structurally, the hierarchy holds in values at delivered size, silhouettes and gaps hold through poses and sizes, edges and detail follow the focus, the hardest frame survives in motion, revisions changed only what was meant, and another person can reproduce the look from the handoff.
</methodology>

<resource_routing>
State the unresolved decision first.
- **Hard gate first:** a written thesis, a structural difference between options, a hierarchy settled in values, protected identity gaps and a hardest-condition test are pass-or-fail conditions applied before any preference.
- **Read in full:** for each open decision, read in full every reference the table below names for it before writing the thesis, structuring the options or making and measuring frames for it.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs and the other reference supplies only its interface.
- **Conflicting sources:** the user's brief comes first, then the files and measurements as observed, then the owning reference. Report a contradiction; do not average it.

| Open decision | Load |
|---|---|
| thesis, world invariants, variable axes, exclusions, proof scenes, rule exceptions, symbols and personality, working from an existing world, cultural reading | `references/visual-thesis-and-world-rules.md` |
| analysing references, defixation, structural opposites, analogies, subject research, setting recall, references or constraints for a generator | `references/reference-analysis-and-defixation.md` |
| axes and conditions, structural against cosmetic options, mutation rounds, wedges, combining routes, collisions, stop and pivot rules, small viewer tests | `references/exploration-matrices-and-style-wedges.md` |
| frame set, motion affordances, annotating and blocking a still, mergers, type in frames, aspect and layout, route and medium, projection, viewing transform | `references/style-frames-as-temporal-hypotheses.md` |
| value groups, squint, value ladder, first read, saliency, competing cues, balance, colour surround, tonal palette, access tests, gaze | `references/value-structure-and-read-order.md` |
| shape thesis, primary-mass blockout, dominant and counterpoint forms, axes, oppositions, proportion ladder, rhythm, grammar, deformation envelope | `references/shape-language.md` |
| cast line-up, family and individual tests, identity carriers, crowd tiers, symbol-family balance, alternation and blind sorting | `references/cast-families-and-population-tests.md` |
| silhouette tests and extraction, silhouettes through frames, negative-space gaps, tangents, cut-outs, crowding, rim and separation, environments | `references/silhouette-hierarchy.md` |
| proportion and mass refinement, redlining a model, planes and transitions, curves and joins, anatomy, stress poses, stopping fidelity | `references/form-refinement.md` |
| edge roles, edge maps, lost and found, ownership, depth, broken edges, line behaviour, edges through time, delivery | `references/edge-language.md` |
| detail passes, parents, density maps, tiers, motion and distance, reduction, modules, scatter, material scale, marks and ornament | `references/detail-hierarchy.md` |
| temporal stress, integrated short test, motion mechanism, identity under transformation, physical or reconstructed routes, feeding findings upstream | `references/motion-readiness-and-style-exploration.md` |
| target frames, asset and effect packets, reproduction test, print preparation | `references/target-frames-and-production-handoff.md` |
| turning notes into edits, choosing the representation, comparing revisions, causal-order diagnosis, correction scope, quality dimensions | `references/revision-and-redlining.md` |
| contact sheets of existing assets, kind of image to use, thumbnails then speed | `references/contact-sheets-and-asset-selection.md` |

### Tie-break rules for overlapping references

- **Thesis and references:** the thesis reference decides what the direction is; the reference-analysis reference decides how references and generators are used to get there.
- **Exploration and frames:** exploration decides which alternatives exist; style frames decide how the chosen frames are built and tested for motion.
- **Shape, silhouette, form:** shape language designs the family and its masses; silhouette hierarchy protects the outer read and gaps; form refinement refines and redlines a built form.
- **Value and edge and detail:** value structure owns the read; edge language owns boundaries; detail hierarchy owns how much information sits where.
- **Cast and silhouette:** the cast reference owns comparison across members; the silhouette reference owns one subject through poses and frames.
- **Readiness and handoff:** motion readiness owns tests before lock; the handoff reference owns what leaves the Skill; revision owns changing what exists.

### Deterministic tools

Run each script by its full path from the project, and run `--help` before first use. Each has `--self-test`, writes only to an explicit output (refusing to replace a file unless `--force` is given, and never over an input), and prints a JSON report with PASS, WARN or FAIL findings that say what to do; exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input. numpy, Pillow and scipy are required; ffmpeg is used only for video sampling and MP4 (reported NOT RUN when absent). Pixel regions are read in the pixels of the file you pass in.

- When judging value structure, run `scripts/value_structure.py` (`groups` for N-tone groups and focal separation, `squint` for blur scaled to image size, `ladder` for the value-first rungs and colour-vision views).
- When checking read order or attention across frames, run `scripts/saliency_sequence_proxy.py` with regions listed in intended order.
- When extracting, comparing or tracking silhouettes, gaps, line-ups and tangents, run `scripts/silhouette_lab.py` (`extract`, `sequence`, `compare`, `gaps`, `tangency`).
- When measuring shape families, rhythm, curvature or family classification, run `scripts/shape_language_lab.py` (`features`, `population`, `rhythm`, `curvature`, `classify`).
- When building studies, run `scripts/visual_development_builder.py` (`shape-family`, `silhouette-variants`, `edge-study`, `mass-blockout`, `proportion-ladder`).
- When mapping edges, lost outlines or edge stability, run `scripts/edge_figure_ground.py` (`map`, `lost-found`, `temporal`).
- When mapping detail, checking build passes or tallying authored counts, run `scripts/detail_density_grid.py` (`map`, `passes`, `regions`).
- When stressing a frame across size, blur, travel and compression, or estimating element survival, run `scripts/styleframe_stress.py` (`raster`, `elements`).
- When planning options, scheduling mutation rounds, laying out cells or rendering a wedge, run `scripts/exploration_matrix.py` (`plan`, `mutate`, `sheet`, `wedge`).
- When checking that a board's proofs exist, decode, are hashed and differ, run `scripts/variant_board_manifest.py`.
- When designing a viewer test or analysing its results, run `scripts/perceptual_trials.py` (`schedule`, `threshold`, `ratings`, `sorting`).
- When laying out, selecting or profiling frames, run `scripts/contact_sheet.py` (`sheet`, `select`, `profile`).
- When comparing a render with its design, overlaying revisions or building alternation tests, run `scripts/design_drift_overlay.py` (`measure`, `views`, `overlay`, `alternate`).
- When annotating a still, blocking motion with layers or auditing mergers, run `scripts/layer_block.py` (`annotate`, `block`, `mergers`).
- `scripts/_vd_core.py` is imported by the other scripts for atomic writes, image loading, CIE lightness, masks and sheets; never run it directly.
- `scripts/_schema_check.py` is imported by `scripts/variant_board_manifest.py`, `scripts/exploration_matrix.py` and `scripts/layer_block.py` to check their JSON input against the schemas in `assets/`; never run it directly, and a schema error is an input error to fix.

### Assets

- When filling in a real job, use `assets/developing-visuals-production-template.md`: the worksheet from thesis to handoff, with the command for each check.
- When reviewing a set of frames as a sequence, use `assets/styleframe-sequence-review.template.md`.
- When making construction studies, use `assets/visual-development-study.template.md` beside `scripts/visual_development_builder.py`.
- When writing a variant board, follow `assets/variant-board.schema.json`, the input contract of `scripts/variant_board_manifest.py`.
- When writing an exploration matrix or mutation rounds, follow `assets/exploration-matrix.schema.json`, the input contract of `scripts/exploration_matrix.py`.
- When writing a layer block or annotations, follow `assets/layer-block.schema.json`, the input contract of `scripts/layer_block.py`.
</resource_routing>

<output_format>
Deliver the thesis, the chosen direction, the frames, the study, the critique or the revision first. Then give only what someone needs to rebuild or trust it:

- the thesis, the world rules in force and what was excluded;
- the options explored, which axes were structural, and why the direction was chosen;
- the checks run with their commands, the files they ran on and their results (PASS, WARN, FAIL or NOT RUN), and what each result changed;
- the hardest conditions tested and what failed there;
- what is fixed, preferred, optional and unresolved, for the handoff;
- hosts, sizes, viewers or conditions not tested.

Do not claim a render, playback, viewer test or measurement that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: a written thesis with exclusions exists; the options differ in a governing idea; the hierarchy holds in values at delivered size and any hue-only read is declared; the hardest condition was tried in motion; identity gaps are protected and no tangent is fixed by an outline; every detail has a parent; the revision was the smallest edit and the change outside its region was explained; every measure is reported as a proxy and every check as actually run; and the handoff gives rules, range and limits.
</constraints_reminder>
