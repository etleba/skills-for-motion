# Phase 5: experiment

Prove the timing, physicality and loop behaviour with a moving test, then lock them. It ends at the `experiment` stop.

Answer the cheapest important temporal question before production: one question, declared invariants, real frames, judged at target playback speed and size. When this phase runs before `lookdev`, use a declared greybox or neutral look and never present it as the look. Make at least one moving prototype in `motion/`, build `temporal-sheet.png`, and record the question, invariants, observation and resulting design change in `experiment.md`.

In the route table, **When** is `always` or the trigger that makes the route a live decision. **Raise** is the decision to put to the skill, with the reference to read for it. **Run** lists the scripts that decision drives, on real project inputs. An `always` reference is read in full; every other reference is read, or skipped with a reason in the receipt. Record every conditional route below in `project.md` as loaded or skipped, with a reason.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `timing-and-easing` | the motion's job and continuity carrier → `purpose-and-state-change`; duration, easing, keyed track or spring → `timing-easing-and-spacing`; anticipation, force, path, deformation and follow-through → `animation-principles-and-physicality` | `motion_builder.py`, `bezier_profile.py` or `spring_response.py`, `deformation_sequence.py`, `kinematics_lab.py` |
| always | `timing-and-easing` | phrase, holds, impact and stagger → `temporal-composition-and-rhythm`; which elements answer the shared cause, and in what order → `choreography-and-continuity`; first read, competition and stillness → `attention-hierarchy-and-stillness` | `choreography_timeline.py`, `attention_budget.py` |
| always | `experimenting-with-motion` | the question, the factor under test, seeds → `experiment-design-and-factorial-comparison` | `experiment_design.py design`, `variant_sheet.py measure`, `variant_sheet.py sheet` for the temporal sheet |
| physical behaviour is the open question | `simulating-physics` | simulated, authored, captured or hybrid, and coarse proofs → `simulation-art-direction-and-integration`; units and scale → `physical-model-scale-and-units`; liquids, smoke or fire → `fluids-pyro-and-volumes` | `rigid_body_scale_check.py` for rigid and free-fall motion, `cfl_advection_budget.py` for grids, `timestep_stability_sweep.py` |
| a performer's weight or mechanics is the risk | `animating-characters` | balance, contact, weight transfer → `body-mechanics-and-weight`; spacing and holds → `timing-rhythm-and-appeal` | `body_mechanics_lab.py`, `spacing_chart.py` |
| authored drawn, cut-out or captured frames | `animating-frame-by-frame` | keys, breakdowns, spacing → `keys-breakdowns-and-inbetweens`; cadence and holds → `exposure-timing-and-holds` | `exposure_sheet.py check`, `exposure_sheet.py render`, `onion_sheet.py spacing` |
| a rule-driven system is the risk | `animating-procedurally` | which control matters, ranges, interactions → `parameter-experiments-and-sensitivity` | `parameter_study.py` |
| the medium is generated | `generating-with-ai` | whether a generator should own the operation → `capability-preflight-and-model-routing`; anchors → `keyframe-structure-and-conditioning`; drift → `long-horizon-drift-and-control` | `prompt_contract_lint.py`, `keyframe_anchor_planner.py`, `long_horizon_drift_metrics.py` |
| drawn or rendered elements must sit in moving footage | `directing-cameras` | recovering the plate's camera → `plate-camera-matching` | `camera_solve.py` |
| 3D elements must sit in moving footage | `animating-in-3d` | tracking, scale, light and hold-outs → `plate-tracking-and-compositing-integration` | — |
| plates must be keyed, tracked or cleaned | `compositing-and-encoding` | the hardest matte → `matte-edge-and-premultiplication`; tracking → `tracking-matchmove-and-integration` | `matte_extract.py chatter`, `registration_flow.py track` |
| always | `developing-looks` | the integrated short test and motion proof → `style-frame-and-motion-proof`; delivery-chain proof → `look-lock-display-proof-and-handoff` | `lookdev_lab.py shimmer`, `output_proof.py proof` on a test encode |
| timing locks to sound | `syncing-to-sound` | the common clock and offsets → `audiovisual-synchrony-and-offset`; beat hierarchy and cue density → `rhythm-beat-and-cue-mapping` | `beat_grid.py` for constant tempo, `audio_motion_lab.py` onsets when tempo drifts, `cue_map.py` |
| input or state can arrive mid-flight | `making-motion-interactive` | interruption policy, retarget continuity → `interruption-reversal-and-retargeting` | `interruption_sim.py` |
| the camera moves | `directing-cameras` | path shape and progress, easing, orientation and roll → `camera-path-and-motion` | `camera_path.py` |
| accessibility is requested and covers camera comfort or motion exposure | `directing-cameras` | angular speed, optic flow, reduced alternatives → `spatial-comfort-and-accessibility` | `spatial_comfort_check.py` |

## The change list

For anything with a timeline, write `changes.md` before the lock: one row for each thing that is new for the viewer.

```markdown
## Changes
| At (s) | New for the viewer | Word, beat or state it belongs to | Hold reason |
|---|---|---|---|
| 0.0 | the lid is already lifting | "Still boiling it dry?" | |
| 1.3 | steam finds the crack | "It starts small" | |
| 2.6 | the lid lifts clear and the steam stops | "Fixed in a morning" | |
| 3.9 | the finished piece, held | the ask | time to read the ask |
| 7.0 | end | | |
```

Write what a stranger would say has changed. A slow push, more of the same event, or captions advancing over an unchanged picture isn't a change. `check` fails a gap over 1.5 seconds unless the row it starts from gives a hold reason ([showcase](showcase.md), tests 3 to 5). Finish the list with the time the piece ends and the word `end`, so the last hold is measured too. Give each change time to land as well: a new picture shown for under about two thirds of a second usually isn't taken in, unless it is meant as a flash.

This list is written by hand because pixels can't answer the question. A frame-difference test finds an end hold, but it misses most of the stalls viewers name in the middle, since a slow camera move alters every pixel and says nothing new.

## The lock

End the phase by locking what every specialist will depend on, in `lock.md` plus the locked file. State the one cause and the elements that answer it, and give the showpiece's frame range. For a linear piece, also write the locked cuts, hits and holds as `lock.json` (rate, tolerance in frames, events; the format is in `cut_detect.py --help`), so the render can be measured against the lock rather than eyeballed. Show it and record approval. The locked file is the first task in `handoff.json`. With a scratch voice-over the lock is provisional; when the final voice-over lands, reconform with `structuring-and-editing`'s `cut_diff.py` rather than re-timing by hand.

| When | Skill | Raise | Run |
|---|---|---|---|
| a linear piece | `structuring-and-editing` | the animatic, lengths and phrasing → `animatic-editorial-rhythm-and-transitions` | `editorial_motion_builder.py animatic`, `animatic_timing.py`, `beat_constraint_solver.py` |
| a linear piece timed to sound | `syncing-to-sound` | the common clock and offsets → `audiovisual-synchrony-and-offset` | `cue_map.py`, `av_sync_audit.py` |
| a loop | `timing-and-easing` | period, phase and seam → `loops-idle-and-repetition` | `loop_seam_audit.py` |
| interactive or stateful work | `making-motion-interactive` | the state graph → `state-model-and-feedback`; motion tokens → `tokens-roles-and-host-appearance` | `state_machine_lint.py`, `token_resolver.py` |
| always | `timing-and-easing` | the motion language the piece shares → `motion-personality-and-coherence` | — |
