# Animating Procedurally Worksheet

Fill this in for one procedural system: a rig, a generated field, a population, a loop, a grammar or a driven sequence. Leave a line blank rather than guessing; a blank is a question to answer.

## 1. The read

- What changes, why, and what the viewer should read:
- Where it is seen (size, distance, device, how long, how often):
- Procedural rule or solver, and why (see the parametric models reference):
- Reproducibility policy: what is seeded and from what key, what is driven by input, what may differ between runs:

## 2. Controls

| Control | Unit | Range | Default | Invariant it must not break | Counterexample just outside | Derived or linked to |
|---|---|---|---|---|---|---|
|  |  |  |  |  |  |  |

- Layers and precedence (defaults, global, group, local), resolved with `python scripts/procedural_motion_builder.py controls --input controls.json --output resolved.json`:
- Spaces and units converted once, at: 
- State handed between controllers (`handoff`), with the velocity jump found:

## 3. Drivers

| Parameter | Source and unit | Time origin | Mapping and out-of-range rule | Smoothing (attack, release, gate) | Missing or stale looks like | Exact reading shown? | Owner |
|---|---|---|---|---|---|---|---|
|  |  |  |  |  |  |  |  |

- Audio envelope settings (`drive`: window, hop, threshold, minimum gap, gate):
- Live or interactive control (states, clock, failure paths rehearsed):

## 4. Structure of the motion

- Curves, tracks and paths (`curve_sampler.py`), springs and retargets (`spring_sampler.py`):
- Loop job, common period, frame count, wrap checked on (position, speed, acceleration) (`loop_phase.py`):
- Noise or fields (scale, octaves, seed, asset anchors, interruptions, loop frames) (`noise_field_render.py`):
- Instances (master seed, scatter spec, classes, focal subject, LOD levels) (`seeded_instancing.py`):
- Grammar or choreography (axiom, rules, zones, stops, seeds, family size) (`variation_grammar.py`):
- Structure taken from images or frames (`image_structure.py`, `basis_transforms.py`) and the clean-up applied first:
- Causal timing (`semantic_motion_compiler.py`): deadline misses and critical chain:

## 5. Experiments

| Question | Design (grid / random / lhs / oat / factorial / morris / stress) | Metrics, constraints and objectives | Seeds | Result and usable range |
|---|---|---|---|---|
|  |  |  |  |  |

- Frozen conditions (scene, camera, duration, quality):
- Seed spread and worst case at the chosen setting:
- Chosen setting, where it sits relative to neighbours that fail:

## 6. Graph and cache

| Node | Code identity | Inputs (files, parameters, seed) | Stateful? checkpoints | Cache pattern |
|---|---|---|---|---|
|  |  |  |  |  |

- Environment recorded (application, library, driver versions):
- Rebuild sequence from `procedural_graph_cache.py plan`; `verify` result before keys were recorded:

## 7. Build

Record the exact commands so the result can be rebuilt.

- Renderer command, seed, canvas, frame count, timeout and limits (`frame_manifest.py run`):
- Frames and exposure schedule (`frame_manifest.py build`, durations in ticks, timebase):
- Delivery conversion (supersample scale, final resample, sharpening, depth, alpha, orientation):
- Reductions applied (`vector_motion_reduce.py`) and the original kept at:

## 8. Checks run

| Check | Command | Result (PASS / WARN / FAIL / NOT RUN) | What it shows |
|---|---|---|---|
| Loop wrap | `loop_phase.py` |  |  |
| Flicker, seams, repetition | `noise_field_render.py measure` |  |  |
| Population synchrony, flankers, LOD | `seeded_instancing.py classes` / `lod` |  |  |
| Collisions, concurrency, synchrony | `variation_grammar.py choreograph` |  |  |
| Step sensitivity, retarget jump | `spring_sampler.py`, `procedural_motion_builder.py handoff` |  |  |
| Frames decode and durations add up | `frame_manifest.py check` |  |  |
| Same seed, second machine or version | `frame_manifest.py compare` |  |  |
| Cache current, nothing partial | `procedural_graph_cache.py verify` |  |  |

- Watched at real size and speed, on:
- Metrics not computed (for example learned image-quality measures):

## 9. Delivery

- Files, manifest and the graph that rebuilds them:
- Chosen seeds and parameter file, with tool versions:
- Known limits, untested conditions and decisions still open:
