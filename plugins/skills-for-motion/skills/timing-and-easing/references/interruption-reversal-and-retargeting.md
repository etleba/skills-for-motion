# Interruption, Reversal and Retargeting

> **Load when:** input changes during motion, control passes between motion models, drag exceeds a boundary, scrolling drives progress, or a transition may reverse/cancel.

## Preserve the state that actually continues

At interruption time, capture the state the receiving controller needs: position, velocity, direction, phase, semantic state and any attachment/correspondence carrier. A single normalised progress number is often insufficient.

Retarget from that current state. `../scripts/interruption_simulator.py` demonstrates a velocity-continuous cubic Hermite handoff for scalar motion; a position-only restart is reported separately so the discontinuity is visible.

When the receiving system uses different coordinates or velocity units, convert explicitly before handoff. Decide which continuity matters: position, direction, physical velocity, screen-space velocity, phase or another identifying cue. Test release close to the target as well as a fast mid-flight transfer.

## Separate reversal from undo

A visual reversal does not prove an irreversible action was undone. Define which semantic states can reverse, which may retarget to a third state and which must complete atomically.

A reverse path need not be the original curve played backward. Entry and exit can have different preparation, acceleration and completion cues as long as identity and state meaning remain clear. Ping-pong only when material, causality and one-way effects support reversal. When you do, build the turnaround rather than reversing the frame order: a plain forward-then-backward sequence shows each endpoint image twice, which reads as a stall, so drop one copy at each end unless a hold is meant there (passing the sequence's presentation times and image keys to `../scripts/exposure_schedule.py pacing` lists repeated images under `repeated_state_boundaries`); bring the motion into and out of each endpoint at zero velocity, because a reversal that leaves at speed reads as a bounce off an invisible wall; and keep anything that only runs one way, such as an impact, an emission or spoken action, from playing backward by holding it, hiding it across the turn or authoring the return as its own path. Watch several cycles at real speed; a stall, a snap or a one-way effect running backward means the turnaround still needs building.
## Model released inertia and resistant boundaries honestly

For a released drag/flick, keep the decay convention and time unit explicit. `../scripts/interaction_motion_lab.py inertia` supports a discrete per-step geometric decay with velocity supplied per second and a declared step duration, returning projected rest displacement and a finite sampled trajectory. It does not call the decay “logarithmic” or pretend a vendor-specific constant has universal meaning.

For out-of-bounds drag, choose the response you actually want:

- **bounded rational resistance:** finite limiting displacement and decreasing gain; preserve sign and boundary origin; in `../scripts/interaction_motion_lab.py resistance` with `model` `rational`, the limit is `dimension` times `constant` (reported as `asymptotic_limit`), so choose that product as the furthest the surface may be seen to stretch past its edge, pass `excess` as the signed distance past the boundary in the same unit as `dimension`, and read `gain`, which starts near 1 and falls as `excess` grows;
- **sublinear power resistance:** unbounded but increasingly resistant; define exponent and reference scale so units remain coherent, then inspect the near-boundary join. In `resistance` with `model` `power` the offset is `reference_scale` times (`excess` over `reference_scale`) to the power `exponent`, with `exponent` above 0 and below 1, the sign of `excess` put back and 0 returned at 0. Read `gain` for the join: it is 1 where `excess` equals `reference_scale`, below 1 beyond it, and above 1 under it (the surface would move further than the drag, without limit as `excess` nears 0). A smaller `exponent` resists harder beyond the scale. Set `reference_scale` as the smallest excess you want resisted; if the amplified stretch under it can be seen, use `making-motion-interactive`'s `realtime_motion_builder.py rubber-band --model power`, which takes a knee so the drag tracks one to one under it.

`interaction_motion_lab.py resistance` implements both as inspectable mappings. Neither output is proof of native-platform equivalence or physical energy absorption.

On release from a resisted state, decide whether the object returns, snaps, transfers to inertia or enters a spring. Preserve the displayed state and any required velocity rather than teleporting to the legal boundary.

## Map scroll position separately from dynamic following

A scroll-linked property may directly track a declared geometric interval, or the mapped target may drive a spring/inertial follower. These are different behaviours.

Account for scroller and subject geometry, reverse traversal, resize and clamping. Recompute the mapping when the geometry changes. Do not disguise a clock-driven reveal as scroll progress.

## Diagnose browser/lifecycle failures before retuning the curve

For live browser motion, inspect the trigger, computed property values, whether the property can interpolate, element lifetime, cascade and competing animation/property writers. A correct easing law cannot repair a transition that never became active or was overwritten. Work down the list in order and stop at the first cause: check that the class or style change really happened, once, at the expected time; read the computed values at the start and the end (a value of `auto`, `display: none` or a missing start value cannot interpolate, so give the property a start and an end it can interpolate); list the running animations with `document.getAnimations()` to see whether one was created, ended with no fill so the value reverted (set the end state explicitly) or was cancelled when its element was removed (keep the element in place until it ends); and look for an inline style, a more specific or `!important` rule or a script writing the same property (leave one writer in charge). Two transforms that replace rather than compose need combining into one transform or animating as separate transform properties. Change that one cause, rerun the same trigger, and return to the curve only if it now runs but still feels wrong.

On visibility-triggered or repeated interactions, define first-entry, re-entry, cancellation and settled-state policy explicitly.
## Stress the controller

Test alternating targets, cancellation just before completion, immediate re-entry, release near the destination, large time deltas, visibility changes and reduced-motion state changes. Where stateful motion is expected to be frame-partition independent, compare different timestep partitions.

Use `../scripts/state_machine_lint.py` for graph topology only. Guards, timing, interruption continuity and visual equivalence still require the relevant state/controller review.

## Completion

Interruption handling is resolved when the receiving controller gets correctly converted current state; velocity/phase continuity is preserved or deliberately broken; visual reversal does not misstate semantic commitment; inertia and resistance mappings declare their units/model; scroll mapping is separated from dynamic following; browser lifecycle failures are diagnosed before curve tuning; and cancellation/re-entry ends in a valid stable state.