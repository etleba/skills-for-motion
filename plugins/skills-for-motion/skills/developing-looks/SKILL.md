---
name: developing-looks
description: "Develop, test, lock and deliver the look of moving images: look theses and controlled wedges, material families and roughness, texture scale, wear and attachment, edges and stylised line, light ratios, exposure, tone curves, LUTs and grain, turntables and motion proofs, sampling, supersampling and render budgets, look drift and regression across shots, and proofing a look through encodes and real displays. Use when a render, style frame, asset or sequence must hold a designed look through camera moves, deformation, motion and delivery; do not use for a single static image with no motion, sequence or delivery to test."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, SciPy, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks."
---

# Developing Looks

<identity>
Make a look that holds while things move. A look is a tested relationship between material, light, texture, edges, sampling, camera, motion and display, not one attractive still. Write what the viewer must perceive as a thesis that can fail, find each uncertain parameter's useful range and failure edge with controlled wedges, approve on the real geometry under revealing and narrative light, prove it in motion and through the real delivery, then lock the relationships with ranges so shots can adapt without drifting.
</identity>

<constraints>
1. The look MUST be written as a thesis before any parameter is tuned: what the viewer perceives, three to five anti-targets and the observation that would reject it. Adjectives that two people would build differently MUST be rewritten as variables, because "premium" or "cinematic" predicts no choice.
2. A wedge MUST hold scene, light rig, camera, exposure, renderer settings and display transform fixed and vary one interpretable parameter, or a declared pair or factorial grid, and MUST extend its bracket until a failure edge is seen; a comparison that changes light, material and camera together teaches nothing.
3. Approval MUST be given on the target geometry, under the diagnostic rigs and the narrative rig, at delivered size, in motion and through the named display transform. Approving from a single still, from the shader ball alone or from the beauty light alone is FORBIDDEN.
4. Exposure, white balance and light mixing MUST act on linear scene values, perceptual saturation on Oklab, and a LUT or CDL only on the encoding it was built for. The look transform and the display transform MUST stay separate, named and versioned.
5. Every texture and mark system MUST have a chosen attachment space, and its attachment MUST be checked from measured patch motion through camera moves, deformation, reveals and stops, because a still cannot show swimming.
6. Supersampling MUST scale every spatial quantity, reduce in linear light premultiplied by alpha, and be judged at delivered size. It is FORBIDDEN as a cure for temporal aliasing or Monte Carlo noise, which need shutter samples or more light-transport samples.
7. Before the look is locked it MUST be proofed through the real delivery chain (resize, sharpening last, bit depth and dither, chroma subsampling, the actual codec) and on the target displays under their viewing conditions.
8. A lock MUST name the locked relationships with ranges, reasons and declared exceptions, and every renderer, denoiser, colour-configuration or asset change after approval MUST be regressed against the reference frames before shots continue.
9. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran on real frames. A measurement locates a cause; it MUST NOT replace looking at the frames at delivered size and speed.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **Frame the look.** Write the thesis, anti-targets and falsifier; list delivery sizes, frame rates, codecs, displays and viewing conditions; decompose each reference by cause (geometry, value, light, roughness, pattern bands, edges, atmosphere, image treatment) and keep only the relationships that transfer.
2. **Choose the first test by risk.** Run the cheapest test that can disprove the highest-impact uncertainty: a neutral-rig still for substance, a turntable for highlights, a moving camera for attachment, a delivery encode for fine detail.
3. **Light to reveal, then to tell.** Build the diagnostic rigs and the narrative rig, measure light ratios, set exposure, choose the tone curve at matched mid grey, and name the look and display transforms.
4. **Build materials broad to fine, as families.** Form before material; dominant response before detail; roughness diagnosed before colour; shader ball beside the target; cues found by removing them one at a time.
5. **Place texture, wear and edges by cause.** Set the macro, meso and micro bands and check what survives delivery; derive wear from use; choose each mark's attachment space; give every strong boundary a job and every stylised cue a home stage.
6. **Wedge what is uncertain.** Plan, render or apply, lay out and measure; choose within the passing range by looking, at delivered size and in motion.
7. **Prove it moving.** Build an integrated short test through to delivery, stress camera, deformation, reveals, blur and holds, measure shimmer and attachment, set supersampling and the sample budget at delivered size, and fit the cost at the worst frame.
8. **Diagnose in causal order.** Name the visible symptom, fix the earliest responsible layer (intent, form, value and material, light, roughness, texture mapping, colour pipeline, stylisation, finish), then retest everything downstream.
9. **Proof and lock.** Proof the delivery chains and the real displays; lock relationships with ranges, controls and exceptions; check shots against the reference frames; regress every pipeline change.
10. **Hand off.** Package rules, lock, reference frames, transforms, renderer settings, proofs and the conditions not tested, so another department reproduces the look without its author.

## Failure signatures and where to look

| Signature | Likely cause | First move |
|---|---|---|
| everything reads as plastic | similar roughness lobes, a coat everywhere, flattering light | neutralise colour; widen roughness differences between families |
| fine on the shader ball, wrong on the asset | geometry-driven appearance never tested | render ball and target side by side under one rig |
| right only in the beauty light | overfitted roughness and colour | diagnostic rigs on the target |
| the asset looks miniature | texture, bevel or damage scale too large | band ladder against a known-size object |
| texture swims behind the animation | marks pinned to screen or world | patch shift with aligned shimmer on the moving surface |
| fine detail crawls in motion | detail at the pixel limit | phase test, supersample, filter textures, move the cue to a coarser band |
| noise boils from frame to frame | Monte Carlo noise, a seed per frame | converge at delivered size; judge the denoiser against a converged frame |
| the bright end washes out with no clipping | a roll-off curve compressing contrast | wedge contrast on the hero region; compare curves at matched grey |
| the subject loses to a busy background | edge and detail energy outside the focus | edge budget; quiet the competitors |
| halos round edges after delivery | lanczos reduction or sharpening before the resize | added overshoot against box or the unsharpened chain; sharpen last |
| grain turns to blocks on delivery | the codec removes the fine band | proof the encode; larger, weaker grain |
| shots drift from the approved look | no tolerances, undeclared exceptions | signature drift against the reference frames |
| the look changed after an update | renderer, denoiser or colour change never regressed | before and after regression with heat maps |

## Cross-domain conditions that change a look decision

Apply these only when they are present; the owning reference holds the detail.

- **Colour pipeline:** the look sits between scene-linear light and a named display transform; gamut mapping, viewing-surround compensation and display proofs are decided in the output transform, never painted into materials.
- **Compositing:** cues that live in compositing (grain, paper, hatching, rims) need tracked attachment, protection masks for faces and text, premultiplied alpha, and a representative preview for upstream artists.
- **Simulation:** the material read of liquids, granular matter, fracture and cloth depends on solver resolution and surface reconstruction, and texture scale must match the physical scale the simulation was calibrated at.
- **3D construction:** fix silhouettes, turning planes, bevels and topology under clay light before changing a shader, and move fragile structure upstream when a downstream treatment cannot keep it.
- **Realtime and devices:** approve from captures on the target hardware, with level-of-detail and tier switches given hysteresis, and keep the interaction's state readable in every tier.
- **Physical and generated sources:** test real materials under the capture camera and lock capture settings per shot; treat generated images as reference with stated roles, never as a material source by default.

## Readiness to lock

A look is ready to lock when its thesis survives its falsifier; each tuned parameter has a measured range and a seen failure edge; materials read on the target under revealing and narrative light, with micro detail removed and in greyscale; marks stay attached through moves and stops; the motion proof was watched at speed; the delivered chain and the real displays were proofed; and the rules, ranges, exceptions and reference frames let someone else rebuild it.
</methodology>

<resource_routing>
Name the unresolved decision before opening anything.
- **Hard gate first:** the thesis and falsifier, held wedge conditions, approval on target geometry in motion through the display transform, and the delivery proof are pass-or-fail gates applied before any preference between candidates.
- **Read in full:** for each open decision, read in full every reference the table below names for it before tuning, wedging or choosing; measure and look at whatever the decision depends on as well.
- **Overlapping resources:** the tie-break rules below give precedence to the reference that owns the decision; the other supplies only its interface detail.
- **Conflicting sources:** the user's brief comes first, then what the delivered frames and displays actually show, then the owning reference. Report a contradiction instead of averaging it away.

| Open decision | Load |
|---|---|
| writing the thesis, decomposing references, adapting a look to a new medium, choosing the first test, wedge design and limits, factorial and search designs, seeds, choosing between candidates | `references/look-thesis-and-wedge-plan.md` |
| layered material response, plausible values, broad-to-fine build, roughness diagnosis, shader ball against target, cue removal, families, highlights, neighbouring materials, animated parameters, joins, groom, captured and reconstructed surfaces, physical, interface and simulated materials | `references/material-response-and-families.md` |
| macro, meso and micro bands and their survival at delivery, wear by cause, imperfection by origin, pattern orientation, attachment spaces and measuring attachment, grain, procedural and instanced variation, texture sources | `references/texture-scale-wear-and-attachment.md` |
| boundary roles and hierarchy, edge budget, lost and found edges, outlines and line weight, broken and painterly contours, brush, hatch and print cues, which stage owns a stylised cue, lines in motion | `references/edges-lines-and-stylised-cues.md` |
| diagnostic and narrative rigs, light ratios, exposure and tone curves, LUTs and CDLs, colour in context and through transitions, lighting environments, atmosphere and volumes, dimensional light on drawn work, light through the sequence | `references/light-colour-and-atmosphere.md` |
| decomposing a style frame, the integrated short test, stress conditions in motion, measuring a motion proof, shot and sequence coherence, plates and lenses, physical frame capture, generated looks over time | `references/style-frame-and-motion-proof.md` |
| naming a sampling artefact, supersampling and reduction filters, thin features through pixel phases, sample budgets and convergence, sequence instability, motion blur, denoisers, sequences with alpha | `references/renderer-sampling-and-supersampling.md` |
| naming a visible symptom, causal inspection order, detail and contrast budget, simplification by role, re-render or restore, notes into variables, image-comparison measures | `references/perceived-quality-and-optical-diagnosis.md` |
| render, memory and texture cost at the worst frame, cheaper tiers and routes, practical against simulated, moving materials between renderers, approval on target engines and devices | `references/render-cost-portability-and-targets.md` |
| locked and adjustable relationships, shot controls and override order, scene composition, signature drift, regression after a pipeline change, delivery-chain proofs, palettes, gamut, viewing conditions, handoff | `references/look-lock-display-proof-and-handoff.md` |

### Tie-break rules for overlapping references

- **Substance and surface:** material response owns what a surface is made of and how it reflects; texture owns the scale, placement, orientation and attachment of its pattern and wear.
- **Boundaries:** material response decides how a join between two materials is built; edges decides each boundary's role and weight in the image.
- **Light and lock:** light, colour and atmosphere owns rigs, ratios, exposure, tone and transforms while the look is developed; the look-lock reference owns freezing them, proofing them through delivery and displays, and handing them off.
- **Unknown cause:** perceived quality owns naming the symptom and the inspection order; go to renderer sampling once the cause is a sampling dimension, filter, budget or denoiser.
- **Choosing and proving:** the thesis and wedge reference owns the thesis, wedges and the choice between candidates; style frame and motion proof owns proving the chosen look in motion and across shots.
- **Cost and quality:** render cost owns budgets, tiers, portability and target approval; renderer sampling owns the sampling settings inside a tier.

### Deterministic tools

Run `--help` before first use. Every public script has `--self-test`, writes only to the output paths it is given, refuses to replace an existing file unless `--force` is given and never writes over its own inputs, and prints a JSON report whose findings say PASS, WARN or FAIL and what to do next. They need Python 3.10 or newer and numpy; image work needs Pillow; scipy, when installed, speeds blurring and morphology; encode chains need ffmpeg (found on PATH or through imageio-ffmpeg) and report NOT RUN without it.

- When planning, applying, laying out or measuring a wedge, run `scripts/look_wedge.py` with `plan`, `apply` (image-domain axes on one real frame), `sheet` or `measure` (limits and failure edges).
- When building a 3D LUT from lift, gamma, gain or an ASC CDL, proving a LUT on a real frame, making grain plates, sequences or overlays, or laying one still out across exposure and saturation, run `scripts/lookdev_builder.py` with `cube-lut`, `apply-lut`, `grain` or `wedge`.
- When comparing tone curves on a linear render, measuring light ratios on regions, or measuring shimmer, flicker and texture attachment on a frame sequence, run `scripts/lookdev_lab.py` with `tone`, `light-ratio` or `shimmer`; each also keeps its form for plain values.
- When separating the cues a material is read by (colour-free and squint views, frequency bands and their survival at delivered size, region-to-region comparisons), run `scripts/material_cue_lab.py` with `views`, `bands` or `regions`.
- When naming what makes a frame look weak, or checking where its edge and detail energy goes against the focus, run `scripts/quality_diagnosis.py` with `symptoms` or `edge-budget`.
- When planning a supersampling factor, comparing reduction filters, testing thin lines through pixel phases or finding the sample budget beyond which the delivered image stops changing, run `scripts/supersample_proof.py` with `plan`, `downsample`, `phase` or `converge`.
- When proofing the look through resize, sharpening, bit depth, chroma subsampling and real codecs, or checking that every required display condition has decodable evidence, run `scripts/output_proof.py` with `proof` or `coverage`.
- When checking shots against the lock or the approved frames, or comparing renders before and after a pipeline change, run `scripts/look_lock.py` with `params`, `signature` or `regress`.
- `scripts/_look_io.py` (file reading and writing, overwrite protection, findings) and `scripts/_look_image.py` (colour, filters, resampling, registration, look operations, contact sheets) are imported by the scripts above; never run them directly.
- `scripts/_schema_check.py` is imported by `look_wedge.py plan`, `look_lock.py params` and `output_proof.py coverage` to check their JSON input against the matching schema in `assets/` before anything runs. When one of them stops with exit 2 and names a schema mismatch, correct the input, not the schema; never run it directly.

### Assets

- When filling in a real job, use `assets/developing-looks-production-template.md`: the worksheet for thesis, materials, light, wedges, texture and edges, motion proof and sampling, lock, delivery proof, commands and handoff.
- When writing a wedge spec for `look_wedge.py plan`, follow `assets/look-wedge.schema.json`.
- When writing a lock spec for `look_lock.py params`, follow `assets/look-lock.schema.json`.
- When listing the delivery and display conditions for `output_proof.py coverage`, follow `assets/proof-coverage.schema.json`.
</resource_routing>

<output_format>
Deliver the look, test, critique, fix or specification first. Then give only what someone needs to rebuild or trust it:

- the thesis, anti-targets and falsifier;
- what is locked, with ranges and reasons, what shots may adjust, and declared exceptions;
- the wedges run, with held conditions, passing ranges and failure edges;
- the motion, delivery and display proofs, each reported as PASS, WARN, FAIL or NOT RUN, and the exact commands;
- the transforms, renderer settings and files handed off, and the conditions not tested.

Do not claim a render, playback, encode, device test or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: the thesis and falsifier are written; every wedge held its conditions and found a failure edge; approval was on target geometry under diagnostic and narrative light, at delivered size, in motion and through the named display transform; light arithmetic ran in linear light and LUTs on their own encoding; attachment was measured on moving frames; supersampling scaled every spatial quantity; the delivery chain and real displays were proofed; the lock names ranges, reasons and exceptions and every pipeline change was regressed; every value a script can produce came from running it, with its inputs set from the references read for that decision; and every check is reported only as run.
</constraints_reminder>
