# Timing, procedure and dynamics in graphics

> **Load when:** setting the timing of a graphic move (duration, easing, stagger, anticipation, follow-through, holds, and whether to work pose-first or straight-ahead), building a motion path or a loop, handing a moving state from one controller to another, or generating motion by rules, particles or simple physics for a graphic piece.

## Contents
- Presets, duration and easing
- Staggering a group
- Shaping a move
- Paths and orientation
- Loops, reversal and handoff
- Generating by rules
- Simple physical behaviour
- Pose-first or straight-ahead
- Failure signatures
- Completion checks

Keep every number you author in a track you can evaluate: `python scripts/track_timeline.py eval track.json --fps 24` samples a keyframe track with a separate easing on each interval (see below), and `python scripts/scene_render.py scene.json --out-dir frames --sheet` shows what the numbers do.

## Presets, duration and easing

- **Presets.** Inspect a motion preset's unit, path, easing, duration, overshoot, blur and the hierarchy it implies, replace the assumptions that conflict with the meaning or the motion identity, and test the adapted result. A preset carries a personality you did not choose.
- **Duration from the move.** Derive duration from the movement's travel, the area involved, the task and the viewing scale, and compare entry, exit and in-place cases at real speed. A fixed constant for every distance is wrong at both ends. A saturating rule is a better start: t = t0 + k x sqrt(travel / reference), clamped to a floor and a ceiling you choose, tuned by eye on the longest and shortest cases. Exits are usually shorter than entries.
- **Easing as a curve.** An easing is a map from time to progress. A cubic-Bezier timing function is valid when its two control points' x values stay in 0 to 1, so time is a function of progress; the tool inverts it numerically (Newton with a bisection fallback). Evaluate and tune it by its onset (how fast it leaves), its arrival (how it lands), its end slopes and any overshoot beyond the final value, against the property it drives; a position overshoot is fine, an opacity overshoot is clipped. A piecewise curve is needed where one cubic cannot shape a staged acceleration, a hold or a reversal.
- **Per-interval tracks.** `track_timeline.py eval` takes `{"keys": [{"t": 0, "v": 0, "ease": "ease-in-out"}, {"t": 1, "v": 10, "ease": "linear"}, {"t": 2, "v": 10}], "fps": 24}`. The easing on a key shapes the interval to the next key, which makes staged moves, holds and reversals expressible. Decide the policy for gaps and ties up front: with `"missing_t": "even"` undated keys are spread evenly between dated neighbours, two keys at one time make a jump (a warning, or an error with `"repeated_t": "error"`), and before the first or after the last key the value holds.

## Staggering a group

Offset related motions by a meaningful order or origin (reading order, distance from a source, importance) and control the delay, the overlap and the total duration of the group. Test that the group still reads as a group, that the focal element is not buried, and that the useful content is available soon enough; cap the sequence as the number of items grows: per-item delay = min(base delay, cap / (n - 1)), so thirty items do not take six seconds. `track_timeline.py groups` recognises a regular stagger as one wave, and `sweep` shows the overlap that results.

## Shaping a move

- **Anticipation.** Prepare a meaningful action by physical loading, a look or pose change, environmental information or a held expectation; tune how visible and how long the preparation is against the action and the payoff. Omission, reversal or a repeated false preparation are valid when the reading wants them.
- **Exaggeration.** Amplify a selected pose, trajectory, timing contrast or response while the feature that must stay recognisable survives. Compare the original and the pushed version at actual exposure and viewing size; if amplitude alone does not improve the read, reduce competing action or change the hold.
- **Squash and stretch.** Deform relative to the force or travel direction and the contact anchor, and choose what to preserve: projected area (scale x times scale y equals one, so y = 1 / x), 3D volume, or an intentionally changing apparent mass. Recompute the complementary scale through the trajectory, localise the deformation where needed, and apply the actual deformation sequence rather than a single end pose.
- **Follow-through.** Separate the driven or root movement from attached parts' lag and continued motion. Tune the attachment, stiffness, damping, inertia and phase, or settle by hand, and inspect starts, reversals, contacts and stops for detachment, penetration, runaway oscillation and unintended synchrony.
- **Hit-hold.** Interrupt movement briefly at an impact or decisive contact, choosing exactly which subjects, camera, effects and clocks pause and how the scene resumes; compare with and without the hold for perceived force and responsiveness.

## Paths and orientation

Build a motion path from its real pivots, the articulated chain or the intended graphic trajectory. Keep the shape of the path apart from the progress along it, so the path can be adjusted without retiming and the easing without reshaping, and inspect the screen-space track from the final camera for kinks, pivot drift and unreadable projection. `python scripts/vector_motion_metrics.py frames.json` reports speed, acceleration and jerk per point and a frame that departs from its neighbours.

To orient along a path, use the tangent angle atan2(dy, dx) and unwrap it so it never jumps 360 degrees; at a cusp or reversal the tangent flips by 180 degrees, so choose the reference deliberately there. In 3D, choose an up or reference frame, add roll or banking on purpose, detect tangent and reference degeneracy (a path running along the up vector), use a transported frame or an alternate reference through the difficult region, and inspect orientation around a closed loop as well as position.

## Loops, reversal and handoff

- **Periodic motion.** Build a genuinely periodic motion or field with an explicit period, phase and sampling, and check the visual state and the velocity and acceleration across the wrap, not position alone. Several component periods close together only at their least common multiple, in frames; incommensurate periods never close, which is right for a long realtime behaviour and wrong for a rendered loop. `python scripts/review_sheets.py seam frames` measures the wrap step and finds return frames.
- **Reversal.** Reverse or ping-pong a move only when its material, causality and temporal cues support it, build the turnaround and the exposure schedule deliberately, and check for a repeated endpoint frame, a velocity discontinuity at the turn and one-way effects (impacts, emission, spoken action) that cannot run backwards.
- **Handing a moving state to another controller or representation.** Preserve the chosen position, direction, velocity and the identifying visual cues through a readable handoff. Convert coordinate spaces and units explicitly, decide which continuity matters (position only, or velocity too), and initialise the new behaviour with the old one's state: a spring started from the current position and velocity continues the move, one started at rest stops it dead.

## Generating by rules

- **Hierarchical generation.** Generate forms from primitives with explicit transforms, ranges, context conditions, subdivision and stopping rules. Context restricts operations near joints, faces, the ground, deformation zones and background tiers, which is what keeps coherent-looking output usable. Fix the random seed and keep it with the result, and check outputs for contacts and gaps with `layout_audit.py contact`.
- **Spatial and temporal groups.** Subdivide space into tagged groups and time into phrases, assign transformations to group and phrase combinations, vary parameters across the generated sequences, and check collisions and unwanted emergent synchrony (`track_timeline.py groups` and `sweep`).

## Simple physical behaviour

Graphic motion borrows physics; keep the borrowed part small and checkable.

- **Free flight.** From initial position and velocity, acceleration and the gravity and drag you assume, model takeoff, apex, impact and recovery, and connect them to the body's internal movement. Without drag y(t) = y0 + v0 t - g t squared / 2, apex at v0 / g. Compare the visible trajectory and timing with the intended weight or the stylised departure (more hang time at the apex, faster fall).
- **Particles.** Build the birth and death schedule from bursts, rates and lifetimes, keep each particle's lifecycle identity through slot recycling, derive the live population as births in the last lifetime, and choose velocity and appearance distributions that support the visible event rather than uniform spray.
- **Force fields.** Build a field from an explicit spatial frame, a direction rule and a radial, angular or volume falloff, combine fields incrementally, inspect the resultant, and ramp its influence in and out through the event it serves.
- **Events as constraints.** Express the important impact, compression, arrival, reveal, population peak and settle as time or shape constraints or penalties, and separate the hard required relations (it must arrive at 1.2 s) from softer preferences (a small overshoot) and secondary motion.
- **Spring-like settling.** A semi-implicit update is v = v + (-k (x - target) - c v) dt / m, then x = x + v dt; it is stable when dt is small against the period (dt below about 2 over omega), and critically damped when c = 2 sqrt(k m). Use it for follow-through, then bake the result to a track you can inspect.

## Pose-first or straight-ahead

Choose pose-first, sequential or a hybrid by the timing constraints and what the movement is still discovering. Pose-first sets the storytelling keys, informative breakdowns and spacing before the in-betweens; sequential frame creation needs a watch on accumulated drift in shape and timing; a hybrid fits structured action that needs evolving detail.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Everything feels the same speed | one duration for every distance | derive duration from travel |
| Landing feels abrupt or floaty | arrival slope of the easing | tune the end slope; evaluate the curve |
| Long list takes forever | uncapped stagger | cap the total |
| Loop has a visible turn or hitch | speed not matched across the wrap | check velocity; `seam` |
| Handoff stops the motion | new controller started at rest | start it from current position and velocity |
| Attached part detaches or rings | stiffness and damping out of balance | retune; inspect starts and stops |
| Generated variation looks coordinated | emergent synchrony | change phrase offsets; check with `groups` |

## Completion checks

- [ ] Durations follow the move and were compared in, out and in place at real speed.
- [ ] Each easing was evaluated for onset, arrival and overshoot against its property.
- [ ] Staggers are capped, loops close in position and speed, and handoffs carry velocity.
- [ ] Generated or simulated behaviour records its seed, parameters and the hard constraints it must meet.
