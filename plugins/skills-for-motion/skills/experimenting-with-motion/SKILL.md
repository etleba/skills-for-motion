---
name: experimenting-with-motion
description: "Explore new motion languages by making and measuring visible experiments: defixation and idea mutation, divergent roughs and animatics from real frames, controlled instability and perturbation (boiling edges, misregistration, glitch, scan lines, transform-domain edits, warps, trails) with measured safe ranges, variation and mutation series on contact sheets, designed experiments and factorial comparison, loops, fields and seams, audio-, sensor- and input-driven coupling, palette and viewing-condition stress, flash screening, and convergence by requirements, Pareto filtering and sensitivity. Use when the job is exploring, comparing or choosing between motion directions through experiments; do not use to finish or polish a chosen direction, or for static-only design with no temporal behaviour."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks."
---

# Experimenting with Motion

<identity>
Learn by making visible hypotheses. An experiment earns its place when it asks one question, keeps what must not change fixed, runs on real frames or real signals, and is read from what the pictures and the measurements show. Protect a useful anomaly until you understand it, destabilise only what you have declared and bounded, and converge by evidence and a stated decision, never by averaging. Generate everything the scripts can generate, and judge the result at real size and speed.
</identity>

<constraints>
1. Every experiment MUST state its question, what would make the direction fail, and the invariants that stay fixed, before anything is varied; a variation that does not serve the question MUST be dropped.
2. Alternatives MUST differ in governing mechanism, and the difference MUST be confirmed on rendered frames; a colour, texture or easing swap presented as a concept is FORBIDDEN.
3. Instability MUST be declared by axis and anchor, applied inside a window measured on the real frames over at least three seeds, and recorded with its seeds and parameters. Unseeded or unbounded randomness in a delivered result is FORBIDDEN.
4. Anything that changes luminance quickly MUST pass the flash screen before it is promoted. More than three general or red flashes a second over more than the permitted screen area is FORBIDDEN, unless the user has accepted the risk for a stated, warned context such as strobed physical work.
5. A comparison MUST change one variable, or use a design that separates interactions; effects MUST be read against replicate noise; frames from one render MUST NOT be counted as independent observations.
6. Scores MUST be measured on the rendered frames or labelled authored. A requirement MUST eliminate an alternative before any score can compensate, and a ranking MUST be reported with its sensitivity and MUST NOT be presented as the decision.
7. An animatic, loop or driven response MUST state its time base, and a driver its window, hop and origin. The wrap of a loop MUST be audited on the delivered frames; a duplicated end frame is FORBIDDEN.
8. A look MUST be judged on the delivered form (the decoded palette file, the stressed conditions, the target size); a sample on the proof screen alone MUST NOT promote a fragile look.
9. Essential information MUST keep an equivalent still, textual or reduced-motion path, and an experiment MUST NOT make motion the only carrier of a meaning that has no equivalent.
10. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, each naming whether it ran on draft frames or on the delivered frames or files. A measurement locates a problem and MUST NOT stand in for watching the work at real size and speed, and the delivered candidate MUST be the one that was reviewed.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **Ask one question.** Write what you want to learn, what result would count against the direction, and the invariants. Choose the cheapest test that could disprove the riskiest assumption.
2. **Break the first answer.** Name the assumptions of the obvious direction, mutate one or two with defixation devices, and keep opposites of a favoured example before applying it.
3. **Make visible roughs.** Build three or more that differ in mechanism, at the cheapest fidelity that answers the question, as frames, sheets and animatics, not descriptions.
4. **Compare on measurements.** Measure timing, speed, path, size and flash on each rough, tell cosmetic variants from different mechanisms, and lay them side by side at one duration and scale.
5. **Destabilise on purpose.** Pick one axis, hold the anchors, sweep the amplitude over several seeds, read the visibility floor and the failure edge, and choose from the window.
6. **Design the experiment.** When factors may interact, use a design that separates them, replicate, block what you cannot remove, state the unit of observation, and read effects against noise.
7. **Build the temporal structure.** Fields of recurring actions, controlled repetition, groups and phrases, loops closed by a cause, a returning frame or a dissolve, and an animatic with its time base and locked beats.
8. **Couple to drivers.** Sound, sensors and inputs through a stated chain; test range, disturbance and loss of drive; shape the control; choose the relation between each sound and its picture.
9. **Stress the delivery.** The decoded palette, ambient light and weaker screens, a saturated accent against a matched neutral, appearance under other conditions, and the flash screen.
10. **Converge and hand off.** Requirements first, then Pareto, then a weighted model with its sensitivity, then a written decision. Deliver the exact reviewed candidate with the seeds, commands and checks that were run, and mark what was not run.

## Which script makes which value

| Job | Script | What it returns |
|---|---|---|
| motion sketches, interference studies, transform and poke-loop roughs, glitch | `scripts/experimental_motion_builder.py` | SVG, numbered frames, GIF and sheets |
| measuring variants, cosmetic against real difference, relation across media, side-by-side sheets | `scripts/variant_sheet.py` | events, energy, path, flash, distances, sheet, scores for ranking |
| controlled instability, its operators and safe window, clustering anomalies | `scripts/instability_probe.py` | perturbed frames, invariants, visibility floor, failure edge, window |
| mutation and lineages of a concept | `scripts/mutation_series.py` | mutants, rendered frames, verdicts against the parent, lineage sheet |
| designs, runs on real output, effects, interactions, noise, brackets | `scripts/experiment_design.py` | design points, measured runs, effects with their noise |
| checking an experiment record against its runs; comparing two records | `scripts/experiment_log.py` | findings on held and moved variables, evidence, decisions |
| requirements, Pareto, weighted ranking and its sensitivity | `scripts/candidate_pareto.py` | frontier, eliminated, ranking with contributions, sensitivity |
| animatics, exposure sheets, omitted-action gaps, drift against keys | `scripts/animatic_strip.py` | frames, GIF, strip, exposure sheet, contract, gap and drift measures |
| fields of loops, controlled repetition, groups and phrases | `scripts/loop_field.py` | rendered frames and measures of the composition |
| return-frame search, cross-dissolve closure, wrap audit | `scripts/loop_seam.py` | candidates with times and mismatch, closed loop, seam class |
| audio envelope, shaping, driver sweeps, doubling, picture and sound relations | `scripts/driver_response.py` | envelope, shaped control, operating range, relations |
| palette, ambient, matched luminance, appearance, flash | `scripts/delivery_stress.py` | decoded comparison, stressed frames, swatches, flash screen |

## Failure signatures and where to look

| Signature | Likely cause | First move |
|---|---|---|
| Five options, one idea | surface variation | `variant_sheet.py compare`; change the mechanism |
| The instability reads as interference | fresh pattern every frame, no recurrence | `instability_probe.py` cadence and period |
| The subject melts under the effect | above the failure edge, no protection | `envelope` with `--protect-auto` |
| A "best" setting fails on another seed | one seed trusted | replicates in `experiment_design.py` |
| Two factors do nothing alone | interaction | factorial; read the interaction row |
| A ranking flips when a weight moves | preference-sensitive | read sensitivity; decide in writing |
| An illegible option scores best | no requirement | `require` in the criteria |
| The loop hitches every cycle | repeated end frame or a pop | `loop_seam.py check`, then `search` |
| The field pulses as one | phases lined up | `loop_field.py field` beat measure |
| The visual twitches with the sound | raw envelope | `driver_response.py shape` |
| A highlight vanishes from the GIF | palette missed it | `delivery_stress.py palette --priority-frames` |
| It looked right on the proof screen only | conditions untested | `delivery_stress.py ambient`, `appearance` |
| Complaints of flicker | luminance change unscreened | `delivery_stress.py flash` |

## Cross-domain conditions

Apply these only when they are present; the owning reference holds the detail.

- **Physical behaviour, rendering and compositing:** this Skill rehearses effects on real frames to find ranges; the finished image operations, solvers and delivery encodings belong to the specialist work for them. Carry the chosen amplitude and seed into it.
- **Colour:** the viewing-condition tests are simple models for deciding what to test on a real screen; colour management and final conversions are a deliberate delivery step.
- **Access:** a flashing or large-field experiment needs its still or calmer equivalent designed at the same time, not afterwards.
- **People:** a result about perception or use needs viewers or users. Measurements on frames do not replace them.

## Readiness to deliver

An experiment is ready when its question and invariants are written, its alternatives differ in mechanism on the rendered frames, its instability sits inside a measured window with seeds recorded, its comparison separates what it claims to, its loops close on the delivered frames, its drivers are tested at their extremes, its look survived the stress tests, its criteria and their sensitivity are reported with the decision, and someone has watched the exact candidate at real size and speed.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference. Every file named here is in this Skill; nothing requires another Skill.
- **Hard gate first:** the stated question and invariants, mechanism-level difference, a measured instability window with seeds, the flash screen, one-variable or interaction-aware comparison, requirements before scores, a stated time base and audited loop wraps, delivered-form checks, an equivalent path for essential meaning, and honest check results are pass-or-fail conditions applied before any preference or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before fixing the question, the variable under test and the measurement that will compare the variants; then run the experiment.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs and the other reference supplies interface detail.
- **Conflicting sources:** the user's brief comes first, then measurements from the scripts on the real input, then the owning reference. Report a contradiction rather than averaging it away.

| Open decision | Load |
|---|---|
| the first answer is too easy; mutating a concept; independent territories; combining routes; two demands colliding | `references/defixation-and-idea-mutation.md` |
| making several visibly different roughs; the cheapest test; whether variants differ in mechanism | `references/divergent-visible-roughs.md` |
| animatics from real frames; time base; pose-first or straight-ahead; omitted actions; locked and provisional timing | `references/motion-sketches-and-animatics.md` |
| roughness, boil, misregistration, timing wobble or glitch on purpose; how much; plate separation; imperfection at its cause; long generated sequences; diversity of anomalies | `references/controlled-instability-and-perturbation.md` |
| a transform-domain edit, scale band, diffusion, displacement field, trail, speed lines, scan lines or contour as the variable | `references/image-operator-experiments.md` |
| the same idea in several media; capture, simulation or hybrid; replacement plates; collage; change of medium as story; persistent surfaces | `references/cross-media-translation-and-collage.md` |
| material, composition and style wedges; tonal drift; surface variation across scale | `references/material-composition-and-style-experiments.md` |
| palette-limited delivery, ambient light, weaker screens, a saturated accent, colour under other conditions, flash limits | `references/viewing-conditions-and-delivery-stress.md` |
| a field of loops, controlled repetition, groups and phrases, loop closure, physical cyclic displays | `references/loops-fields-and-repetition.md` |
| a sound, sensor or input driving motion or light; shaping a control; relating sound to picture; doubling a voice | `references/drivers-sound-and-reactive-experiments.md` |
| which factors matter, interactions, seeds and blocks, bracketing a range, comparisons with people | `references/experiment-design-and-factorial-comparison.md` |
| critique against a hypothesis, requirements, Pareto, weights and sensitivity, stopping, accents against lasting change | `references/critique-learning-and-convergence.md` |
| characters, machines and gags; preparation, exaggeration and supporting action | `references/characters-machines-and-physical-gags.md` |
| playful input and response, abuse cases, reviewer feedback loops | `references/interactive-poke-loops.md` |
| camera against object, cuts and transitions, midpoint frames, comfort | `references/camera-transition-and-transformation-tests.md` |

### Tie-break rules for overlapping references

- **Instability:** the instability reference owns whether, how much and where to destabilise; the image-operator reference owns which operation and its parameters.
- **Comparison and choice:** roughs own making and measuring alternatives; experiment design owns attributing a difference to a factor; critique owns requirements, ranking and the decision.
- **Time:** animatics own the time base, holds and locked timing; loops own periods, fields, repetition and closure; drivers own anything driven by a signal.
- **Look and delivery:** material owns what a surface implies and how it varies; viewing conditions own whether it survives the screen, the palette and the room.
- **Media:** cross-media owns translating a relation between media; camera and transition owns spatial continuity within one.

### Deterministic tools

Run `--help` before first use. Each script builds, measures or checks a bounded thing and has `--self-test`; every script that writes a file refuses to replace it unless `--force` is given and never writes over its input. Python 3 with numpy and Pillow covers the frame work; the audio and statistics paths use numpy only; a missing module is reported as NOT RUN.

- When making a motion sketch, an interference study, transform alternatives, a poke-loop response or a seeded glitch, run `scripts/experimental_motion_builder.py` with `sketch`, `phase`, `transform-study`, `poke-loop` or `glitch`.
- When measuring variants, comparing them pair by pair, checking that a relation survived a change of medium, or laying variants side by side, run `scripts/variant_sheet.py` with `measure`, `compare` or `sheet`.
- When applying an instability, sweeping its amplitude, or grouping near-identical results, run `scripts/instability_probe.py` with `operators`, `apply`, `envelope` or `cluster`.
- When mutating a concept or growing a lineage of mutants, run `scripts/mutation_series.py` with `mutate`, `series`, `novelty`, `invert` or `phases`.
- When designing, running or analysing an experiment, run `scripts/experiment_design.py` with `design`, `run` or `analyse`.
- When checking an experiment's plan against its runs, or comparing two parameter records, run `scripts/experiment_log.py` with `audit` or `diff`.
- When eliminating by requirement, filtering by dominance, ranking and testing sensitivity, run `scripts/candidate_pareto.py` on an alternatives file and a criteria file.
- When building an animatic, measuring how much a cut leaves to infer, or checking a drawn sequence against its keys, run `scripts/animatic_strip.py` with `build`, `gap` or `drift`.
- When composing a field of loops, a repeated unit with one change, or groups and phrases, run `scripts/loop_field.py` with `field`, `series` or `groups`.
- When searching for a returning frame, closing a loop with a dissolve, or auditing a wrap, run `scripts/loop_seam.py` with `search`, `dissolve` or `check`.
- When measuring an audio envelope, shaping a control, sweeping a driven element, doubling a voice, or classifying picture and sound pairings, run `scripts/driver_response.py` with `envelope`, `shape`, `sweep`, `double` or `relations`.
- When stressing a palette, ambient conditions, an accent against a neutral, a colour's appearance under other conditions, or flashing, run `scripts/delivery_stress.py` with `palette`, `ambient`, `matched`, `appearance` or `flash`.
- `scripts/_schema_check.py` is imported by the scripts that read JSON; it validates their input against the schemas in `assets/` and stops with the offending path before any value is computed. Never run it directly.
- `scripts/_exp_io.py` is imported by the other scripts for overwrite-protected writes, JSON reports, frame sequences, contact sheets and the portable seeded generator; never run it directly.
- `scripts/_exp_measure.py` is imported for measurements on frame sequences (foreground, signatures, distances, invariants, flash screen); never run it directly.
- `scripts/_exp_ops.py` is imported for the perturbation operators, the transform bases and the rough scenes; never run it directly.

### Assets

- When filling in a real job, use `assets/experimenting-with-motion-production-template.md`: the worksheet for the question, variants, instability, experiments, time and loops, drivers, viewing conditions, decision and handoff.
- When writing the criteria and alternatives for ranking, follow `assets/candidate-criteria.schema.json`, the input contract of `candidate_pareto.py`.
- When listing variants to measure or compare, follow `assets/variant-set.schema.json`, the input contract of `variant_sheet.py --spec`.
- When writing a concept to mutate, follow `assets/mutation-concept.schema.json`, the input contract of `mutation_series.py`.
- When writing the factors of an experiment, follow `assets/experiment-space.schema.json`, the input contract of `experiment_design.py design`.
- When recording experiments, follow `assets/experiment-record.schema.json`, the input contract of `experiment_log.py audit`.
- When writing an animatic, follow `assets/animatic.schema.json`, the input contract of `animatic_strip.py build`.
</resource_routing>

<output_format>
Deliver the artefact, frames, sheets, specification or decision first. Then give only what someone needs to reproduce or trust it:

- the question, the invariants and the alternatives, labelled by mechanism;
- the instability axis, its measured window and the seeds and parameters that reproduce the chosen setting;
- the design, replicates and the effects with the noise they had to beat;
- the criteria with their provenance (measured or authored), the requirements, the ranking and its sensitivity, and the decision with its reason;
- the commands, seeds and versions that rebuild the result, and the checks run with their results (PASS, WARN, FAIL or NOT RUN), and whether each ran on draft frames or on the delivered frames or files;
- the conditions, viewers and hosts not tested.

Do not claim a render, playback, flash test or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: the question and invariants are stated; alternatives differ in mechanism on the rendered frames; every instability sits in a measured window with its seeds recorded; anything that flickers passed the flash screen or has a stated, warned context; effects were read against replicate noise; requirements came before scores and the sensitivity is reported; time bases, driver windows and loop wraps are stated and audited; the look was judged on the delivered form; essential meaning has an equivalent path; every value a script can make came from the script, with its inputs set from the references read for that decision; and every check is reported only as run.
</constraints_reminder>
