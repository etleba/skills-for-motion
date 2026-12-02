# Loops Idle and Repetition

> **Load when:** design seamless or intentionally perceptible repetition, idle behaviour, repeated viewing, and loop return.

## Choose the repetition model

Decide whether the behaviour should loop seamlessly, repeat with a perceptible reset, run once and settle, idle with variation, or stop after conveying status. Do not loop simply because the medium permits it.

Separate cycle period from local event timing. A loop can contain asymmetrical beats, holds, and secondary cycles whose least-common-period relationship affects repetition. When a cycle is genuinely a single scalar oscillation, `../scripts/motion_builder.py loop` constructs a periodic sine track from an explicit centre/amplitude/cycle count/phase and reports position, velocity and acceleration closure directly, so seam quality can be checked analytically before any rendering happens. When the cycle instead contains asymmetrical named beats (a fast attack, a held middle and a slow release, for example), author it as a piecewise keyed track with `../scripts/piecewise_track.py` rather than forcing one global period/easing across the whole loop; its boundary-velocity report covers interior keys only, so it shows each mid-loop segment boundary but not the wrap from the last key back to the first. Check the wrap by adding a copy of the first interval after the last key (the old last key takes that interval's easing), which makes the loop point an interior key with its own boundary row, or by passing the track's sampled values as `t` and `value` samples to `../scripts/loop_seam_audit.py`. When components run at different periods, build each with `../scripts/motion_builder.py loop` using the same `--duration` and its own whole-number `--cycles` (the script stops on a fractional count), so every component is back at its start at the seam. A component whose period does not divide the loop length needs a longer loop, at the least common multiple of the periods, or, in a realtime piece, is left deliberately out of step so the combined pattern never exactly repeats.

Repeated-view motion should spend salience carefully. High-amplitude accents that delight once may become exhausting when permanently visible.

## Design closure

For a seamless loop, close position and any derivatives the viewer can perceive: velocity and often acceleration, phase, orientation, deformation, lighting, camera, and particle/state continuity. `../scripts/loop_seam_audit.py` compares the first and last samples of an authored sequence for position, velocity and acceleration closure against explicit tolerances, and can additionally diff two rendered endpoint frames when Pillow is available. Use the rendered-pixel path whenever antialiasing, seed state or compositor history could break a seam that the authored parameters do not reveal.

Rendered closure matters in addition to parameter closure. Antialiasing, random seeds, simulation state, temporal sampling, and compositor history can create visible seams even when nominal values match. For intentional resets, make the reset a beat rather than an accidental pop.

## Build idle variation

Use bounded variation with stable identity. Randomised idle should preserve mean pose, allowable amplitude, event density, and semantic hierarchy. Seed procedural variation when reproducibility matters; avoid short random periods that reveal obvious repetition. Pause or settle motion when offscreen, inactive, hidden, or under reduced-motion conditions as appropriate.

## Review repeated exposure

Watch several cycles, not one. Look for phase coincidences, drifting baselines, accumulating simulation error, repeated attentional grabs, and audio fatigue. Test entry into the loop from arbitrary phase if the runtime can resume rather than restart. At compact sizes, compare exact seam frames and neighbouring frames because tiny raster differences can dominate perception.

## Failure modes to catch

- Checking only first/last position while velocity or lighting jumps at the seam.
- Using unbounded procedural noise and slowly drifting away from the designed state.
- Looping an explanatory transition after the information has already been learned.
- Assuming parameter equality guarantees pixel equality after rendering.
- Forcing an asymmetrical-beat loop through one global easing instead of a piecewise track, then blaming the seam for a mid-cycle timing problem.

## Completion

Loop design is resolved when the repetition model is chosen from communication needs rather than habit; asymmetrical internal beats are authored as an explicit piecewise track rather than one global ease; relevant state and derivative closure is tested at the seam using both the analytic and, where feasible, the rendered-pixel check; and several repeated cycles have been reviewed for fatigue and drift.
