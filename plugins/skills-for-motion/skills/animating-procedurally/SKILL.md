---
name: animating-procedurally
description: "Build, drive, test and render motion from rules instead of hand-keyed animation: parametric rigs and controls, easing curves and springs, oscillators and seamless loops, seeded noise fields and variation, scattered and instanced populations, shape grammars and choreography, data- or audio-driven parameters, parameter studies and stress tests, dependency graphs and caches, reproducible frame output, structure taken from images (hulls, skeletons, flow fields), basis-transform edits and vector animation reduction. Use when the job is a procedural system's design, generation, measurement or delivery; do not use for hand-keyed character animation, physical solver set-up or static-only design with no temporal behaviour."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, SciPy and numpy (requirements.txt)."
---

# Animating Procedurally

<identity>
Make motion from rules that a person can steer and a machine can repeat. A procedural system earns its place only when its controls map to what the viewer should read, when the same seed, parameters and time give the same frames, and when its extremes have been tried. Decide the read first, express it as a few named controls and measured behaviours, generate everything the scripts can generate, and judge the frames at real size and speed.
</identity>

<constraints>
1. Every procedural system MUST start from a stated read (what changes, why, and what the viewer is to understand) before any control, curve or noise is chosen; a control that does not serve the read MUST be removed.
2. Every control MUST carry a unit, a range, a default and the invariant it must not break. Derived values MUST NOT be exposed as controls, and values set at more than one level MUST resolve through one stated precedence.
3. Any result that is cached or delivered MUST be seeded, every random draw MUST be keyed by element and cycle and never by draw order, and the tool and version MUST be recorded beside the seed. Unseeded randomness in such a result is FORBIDDEN.
4. A looping result MUST close on value, speed and acceleration at the wrap, measured on its real samples. A duplicated end frame is FORBIDDEN, and every loop MUST have a play and stop policy for its host.
5. Procedural variation MUST be coherent in time and bounded in amplitude so identity, legibility and the focal subject survive. Uncorrelated per-frame noise is FORBIDDEN unless boil is the stated intent.
6. When control passes between behaviours or representations, position and velocity MUST be carried across in stated units. A restart from rest is FORBIDDEN unless a visible cut is the intent.
7. A system that people will operate MUST be run at its extremes before approval: magnitudes above and below normal, compressed and extended time, and the combinations that interact. Approval at default settings alone is untested.
8. A cached stage MUST carry a key covering its code, parameters, seed, input files, environment and upstream nodes. Stale frames MUST NOT be resumed or mixed with new ones.
9. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, each naming whether it ran on draft frames or on the delivered frames or files. A metric (PSNR, SSIM, a correlation, an effect size) locates a problem and MUST NOT stand in for watching the motion.
10. Essential information MUST keep an equivalent still or reduced-motion path. Content MUST NOT flash more than three times a second over more than the permitted screen area, unless the user has accepted the risk for a stated, warned context such as strobed physical work.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **State the read and choose rule or solver.** Write what changes, why, and what the viewer should read. Decide whether a rule is enough or a solver is needed, phenomenon by phenomenon.
2. **Name the controls.** Give each a unit, range, default and invariant; layer them with one precedence; link controls that only make sense together.
3. **Bind the drivers.** For any data, audio, sensor, input or clock that feeds a control, write the source, mapping, smoothing, missing state and single owner.
4. **Build the temporal behaviour.** Generate curves, tracks, springs, periods and causal timing with the scripts. Close loops at the period, and hand state between behaviours with velocity intact.
5. **Add variation and population.** Render noise fields, scatter and classify instances, expand grammars and choreograph groups, all from keyed seeds.
6. **Take structure from images where the procedure needs it,** after cleaning the mask, and edit in a coefficient domain where scale or frequency is the control.
7. **Study the system.** Design the experiment, run the real model, read effects, trade-offs, robustness and seed spread, and stress the extremes and their combinations.
8. **Wire the graph and caches.** Declare every input a stage depends on, rebuild only what a change reaches, and resume only from a matching key.
9. **Render and deliver frames reproducibly.** Fix the frame contract, run the renderer inside limits, compare renders across seeds and machines, and convert once for delivery.
10. **Check on the frames and hand off.** Watch the result at real size and speed, record the commands, seeds and versions, and mark everything not run as NOT RUN.

## Which script makes which value

| Job | Script | What it returns |
|---|---|---|
| layered controls, handoffs, oscillators, loop-noise, particles, audio-driven tracks | `procedural_motion_builder.py` | resolved values, jump reports, tracks, frames |
| easing, keyed tracks, arc-length paths with frames | `curve_sampler.py` | samples with slopes, ranges, curvature, join grades |
| springs and retargets | `spring_sampler.py` | exact response, retarget state, step sensitivity |
| periods, wrap closure, tiled layers | `loop_phase.py` | common period, wrap steps, closing frequencies |
| causal timing | `semantic_motion_compiler.py` | start times, critical chain, deadline misses |
| noise, warps, flow, flicker and seam measures | `noise_field_render.py` | frames, displaced frames, curl vectors, measurements |
| seeds, scatter, classes, level of detail | `seeded_instancing.py` | instances, class assignments, switch reports |
| grammars and choreography | `variation_grammar.py` | shapes, family audit, tracks, collision and synchrony reports |
| experiments and stress tests | `parameter_study.py` | designs, runs, effects, fronts, usable ranges |
| cache keys and rebuild order | `procedural_graph_cache.py` | keys, stale nodes, rebuild sequence, resume points |
| frame manifests, renderer runs, render comparison | `frame_manifest.py` | manifests, checks, comparisons |
| structure from images | `image_structure.py` | hulls, stroke paths, points, flow fields, lines |
| coefficient-domain edits | `basis_transforms.py` | edited frames, sweeps, atlases, compaction |
| vector animation reduction | `vector_motion_reduce.py` | reduced tracks and SVG with measured change |

## Failure signatures and where to look

| Signature | Likely cause | First move |
|---|---|---|
| Same seed, different result | draws keyed by order, an undeclared input or a version change | key by id; declare inputs; `frame_manifest.py compare` |
| A hitch every cycle | duplicated end frame, or speed mismatch at the wrap | open sampling; `loop_phase.py` |
| Motion lurches when control changes hands | velocity dropped or units mixed | `procedural_motion_builder.py handoff` |
| Texture boils or strobes | a new field every frame, or fine octave near pixel size | coherent time axis; `noise_field_render.py measure` |
| Visible tiling across a set | one period, one seed, no anchors | per-asset anchors, lower octave, authored breaks |
| The hero is lost in the crowd | similar flankers, no clearing | `seeded_instancing.py scatter` focal areas and `classes` |
| Detail pops in and out | one threshold | `seeded_instancing.py lod` with a band and dwell |
| Generation explodes on some seeds | no depth or size stop | `variation_grammar.py expand` stops and `--family` |
| The best setting fails on another seed | one seed treated as representative | `parameter_study.py analyse` with `replicate_over` |
| New code, old pictures | cache reused on names, not keys | `procedural_graph_cache.py plan`, rebuild, `verify` |
| A rig works at default and breaks in use | extremes untested | `parameter_study.py` stress design |
| Metric agrees, shot looks wrong | proxy chosen for convenience | measure the authored event; watch the frames |

## Cross-domain conditions

Apply these only when they are present; the owning reference holds the detail.

- **Physical behaviour:** contact, stacking, breakage, cloth, fluids and soft bodies belong to a solver. Decide rule or solver per phenomenon, and feed solvers with fields, emitters and targets.
- **Curves and springs shared with timing work:** the curve and spring samplers agree sample for sample with the foundations samplers; keep them in step.
- **Delivery and encoding:** this Skill delivers a checked frame sequence with exact durations; format encoders and their limits belong to the delivery work for that format.
- **Colour and image operations:** vary colour in a perceptual space, composite on associated alpha, and leave resampling, sharpening and profile conversion to one deliberate delivery step.
- **Access:** keep a still equivalent for essential information. No script here measures flashing, so where a field or noise could flash, screen the delivered frames with the delivery work's flash analysis, or report the check as NOT RUN.

## Readiness to deliver

A procedural system is ready when its read is stated, its controls are named with units and ranges, its loops close on real samples, its seeds and versions are recorded, its extremes and seed spread have been run, its caches are current, its frames decode with durations that add up, and someone has watched it at real size and speed.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference.
- **Hard gate first:** the stated read, seeded reproducibility, loop closure, handoff continuity, extremes tested, cache keys, flash limits and honest check results are pass-or-fail conditions applied before any preference or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before fixing the rule, its parameters and ranges or the seed policy.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs and the other reference supplies interface detail.
- **Conflicting sources:** the user's brief comes first, then measured output from the scripts on the real input, then the owning reference. Report a contradiction rather than averaging it away.

| Open decision | Load |
|---|---|
| the read, controls, units, precedence, state handoff, causal timing, rule or solver | `references/parametric-motion-models.md` |
| parameters fed by data, audio, sensors, input, clocks, states, live cues or long generated sequences | `references/driving-parameters-from-data-signals-and-input.md` |
| easing, keyed tracks, paths and frames, springs and retargets, releases, integrators, orientation | `references/curves-easing-springs-and-dynamics.md` |
| periods, phase, wrap closure, tiled layers, seam treatments, many loops, delivered repetition | `references/loops-phase-and-seam-structure.md` |
| noise, flow, warps, surface variation from causes, flicker, tiling, procedural colour | `references/noise-fields-and-surface-variation.md` |
| prototypes, seeds, scatter, classes and focal subject, level of detail, cost, particles, data-bound populations | `references/instancing-scatter-and-populations.md` |
| grammars, family audits, choreography from groups and phrases, rhythm, stagger, procedural type | `references/rule-grammars-and-generated-choreography.md` |
| which control matters, ranges, interactions, stress tests, fitting to a target, seed spread | `references/parameter-experiments-and-sensitivity.md` |
| cache keys, rebuild order, resuming, regenerating from a source, retiming caches, feedback and order | `references/dependency-graphs-caching-and-versioning.md` |
| frame manifests, renderer runs, reproducing renders, timebase, delivery conversion, quality measures | `references/frame-output-and-reproducible-rendering.md` |
| hulls, centrelines, thickening, anchor points, orientation fields, lines and circles; mask clean-up | `references/image-structure-for-procedural-control.md` |
| coefficient-domain edits and animation, choosing a basis, coding artefacts, restoration, pyramids | `references/basis-transforms-and-coefficient-fields.md` |
| smaller vector animation, curve and stroke hygiene, morph correspondence, declarative SVG animation | `references/vector-animation-reduction.md` |

### Tie-break rules for overlapping references

- **Controls and drivers:** parametric models define the control and its handoff; driving parameters defines what feeds it.
- **Time:** curves and springs own the shape of one move; loops own period, phase and the wrap; the models reference owns causal ordering.
- **Variation:** noise owns continuous fields and surfaces; instancing owns discrete copies, seeds and levels of detail; grammars own rule-generated forms and group choreography.
- **Experiments and graphs:** experiments decide which values to use; dependency graphs decide what rebuilds when a value changes.
- **Frames:** dependency graphs own whether a cached frame is current; frame output owns whether a delivered sequence is valid and reproducible.
- **Images:** image structure owns geometry taken from masks and frames; basis transforms own edits in a coefficient domain; vector reduction owns vector files.

### Deterministic tools

Run `--help` before first use. Each script builds or checks a bounded thing and has `--self-test`; every script that writes a file refuses to replace it unless `--force` is given. Python 3 with numpy and Pillow covers the image and frame work; scipy is needed for `image_structure.py`.

- When resolving controls, handing state between behaviours, building oscillators, loop-noise, particles or paths, or driving tracks from a WAV file, run `scripts/procedural_motion_builder.py` with `controls`, `handoff`, `oscillator`, `loop-noise`, `particles`, `path` or `drive`.
- When sampling an easing, a keyed track or an arc-length path, run `scripts/curve_sampler.py` on a JSON spec.
- When sampling a spring, retargeting it or testing an integrator's step, run `scripts/spring_sampler.py` on a JSON spec.
- When choosing a loop length, checking a wrap or snapping tiled layers, run `scripts/loop_phase.py` in `components`, `channels` or `tiles` mode.
- When compiling causal relations into start times, run `scripts/semantic_motion_compiler.py` on a graph JSON.
- When rendering noise frames, warping an image, sampling flow or measuring a frame sequence for flicker, seams and repetition, run `scripts/noise_field_render.py` with `render`, `warp`, `vectors` or `measure`.
- When deriving seeds, scattering instances, classing a population or testing level-of-detail switching, run `scripts/seeded_instancing.py` with `seeds`, `scatter`, `classes` or `lod`.
- When expanding a grammar or choreographing groups and phrases, run `scripts/variation_grammar.py` with `expand` or `choreograph`.
- When designing, running or analysing a parameter study, run `scripts/parameter_study.py` with `design`, `run` or `analyse`.
- When planning a rebuild, verifying or resuming caches, or recording keys, run `scripts/procedural_graph_cache.py` with `plan`, `verify` or `record`.
- When making, checking or comparing frame sequences, or running a renderer inside limits, run `scripts/frame_manifest.py` with `build`, `check`, `run` or `compare`.
- When extracting hulls, centrelines, thickened masks, points, flow fields or lines from images, run `scripts/image_structure.py`.
- When editing or animating an image in a coefficient domain, run `scripts/basis_transforms.py` with `compare`, `edit`, `sweep` or `atlas`.
- When reducing keyframes or an SVG, run `scripts/vector_motion_reduce.py` with `keys` or `svg`.
- `scripts/_schema_check.py` is imported by the scripts that read JSON; it validates their input against the schemas in `assets/` and stops with the offending path before any value is computed. Never run it directly.
- `scripts/_proc_io.py` is imported by the other scripts for overwrite-protected writes, JSON reports, number checks, PNG reading and the portable seeded generator; never run it directly.

### Assets

- When filling in a real job, use `assets/animating-procedurally-production-template.md`: the worksheet for the read, controls, drivers, structure, experiments, graph, build, checks and delivery.
- When writing a parameter study, follow `assets/parameter-space.schema.json`, the input contract of `parameter_study.py design`.
- When writing a scatter, follow `assets/scatter-spec.schema.json`, the input contract of `seeded_instancing.py scatter`.
- When writing a grammar, follow `assets/variation-grammar.schema.json`, the input contract of `variation_grammar.py expand`.
- When writing a causal timing graph, follow `assets/semantic-motion-graph.schema.json`, the input contract of `semantic_motion_compiler.py`.
- When writing a cache graph, follow `assets/procedural-graph-cache.schema.json`, the input contract of `procedural_graph_cache.py`.
- When reading or writing a frame manifest, follow `assets/frame-manifest.schema.json`, the format `frame_manifest.py` writes and reads.
</resource_routing>

<output_format>
Deliver the system, frames, specification, critique or fix first. Then give only what someone needs to rebuild or trust it:

- the read, the controls with units and ranges, and the drivers;
- the seeds, tool versions and commands that rebuild the result;
- the studies run (design, constraints, extremes, seed spread) and the setting chosen;
- the checks run with their results (PASS, WARN, FAIL or NOT RUN), and whether each ran on draft frames or on the delivered frames or files;
- the conditions, hosts or metrics not tested.

Do not claim a render, playback or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: the read is stated and every control has a unit, range and default; every value a script can make came from the script, with its inputs set from the references read for that decision; the result is seeded with draws keyed by id; loops close on value, speed and acceleration with no duplicated end frame; handoffs keep velocity; extremes and seed spread were run; cache keys cover every input; essential information has a still path; and every check is reported only as run.
</constraints_reminder>
