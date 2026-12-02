# Body Mechanics and Weight

> **Load when:** establish balance, centre of mass, contact, force, momentum, anticipation and follow-through.

## Track centre of mass and support

- Reason about where the body mass is supported before, during, and after movement. A believable pose should have a plausible base of support unless imbalance is intentional.
- Weight shifts precede many locomotor/action events: the body prepares support before lifting a foot or pushing an object.
- Use root/pelvis motion to carry mass; avoid animating limbs around a static centre when the action requires whole-body force.

## Build force chains

- Impulses travel through contacts and joints. Pushes, pulls, jumps, landings, and impacts should show preparation, force transfer, reaction, and recovery.
- Heavy motion can be fast; weight comes from momentum, resistance, contact compression, delayed secondary response, and recovery - not slow duration alone.
- Keep planted contacts stable unless sliding is intended.

## Respect arcs and joint limits

- Use anatomical ranges as constraints while allowing stylised exaggeration.
- Hands, feet, head, and major masses typically follow arcs or purposeful trajectories rather than noisy linear segments.
- Watch knee/elbow direction, foot roll, shoulder/scapula contribution, and spine/pelvis coupling.

## Audit mechanics

- Inspect contact phases, foot/hand drift, centre-of-mass trajectory, and abrupt velocity changes.
- Compare against reference or motion capture for mechanics, then stylise consciously.
- Do not call contact-drift metrics proof of acting quality.

## Failure modes to catch

- Equating weight with slow timing.
- Foot skating caused by root/IK mismatch.
- Lifting a foot before the body has transferred support.
- Animating an impact with contact but no preceding momentum or recovery.

## Deterministic aids

- `scripts/arc_path_audit.py`  -  Measure authored joint/object path curvature, reversals and discontinuities.
- `scripts/spacing_chart.py`  -  Analyse spacing progression and timing accents from key positions.
- `scripts/secondary_overlap.py`  -  Estimate lead/lag and coupling between primary and secondary motion channels using resampling and normalised cross-correlation.

## Completion checks

- [ ] Support/contact phases are explicit.
- [ ] Root/pelvis carries believable mass through major actions.
- [ ] Planted contacts are mechanically stable unless designed to slide.

## Coordinate locomotion as a coupled gait

Treat gait as phase relationships, not independent looping limbs. Establish stance and swing intervals, foot contacts, root travel, vertical body motion, pelvis/shoulder counter-motion, head stabilisation and attached-part response from one coherent cycle.

Build in this order:

1. mark left/right contact and release phases;
2. block root translation and vertical mass transfer so each foot can genuinely support the body;
3. place pelvis and torso response around the support change;
4. solve leg arcs and foot roll without sliding the planted contact;
5. add arm/shoulder counter-motion according to the character and speed;
6. stabilise or intentionally offset the head/gaze;
7. add cloth, hair, props and other followers after the primary gait works;
8. inspect the loop boundary for pose, velocity and contact continuity.

Changing speed is not just retiming the same cycle. Step length, duty factor, vertical excursion, arm response and contact timing may need to change with gait and character.

## Connect free flight to internal performance

For jumps, throws, falls or airborne props, separate the centre/root trajectory from the body's internal pose changes. Establish release position/velocity and the intended gravity/drag model, then place takeoff, apex, impact and recovery acting around that trajectory.

Do not key a new centre path independently for every limb. Internal anticipation, tuck, reach, rotation or brace should react to the same flight event. At impact, preserve the incoming momentum long enough for compression, redirection and recovery to read. When a body or prop squashes or stretches at the impact, deform along the line of force or travel and keep the contact point anchored. Choose what to preserve: volume for a solid body (the other axes grow as one shrinks), projected area for a flat graphic read, or a deliberately changing apparent mass when the character should seem to get heavier or lighter; recompute the complementary scales at every frame of the move, localise the deformation to the part that takes the hit when the whole body should not squash, and carry the same deformation into the final rig or export rather than a separate hand-keyed copy.

## Use contact diagnostics as locators, not acting scores

Centre-of-mass, support margin, foot slide, speed, acceleration and jerk can locate suspect frames. They do not decide whether a stylised imbalance, sharp accent or slip is dramatically correct.

When a metric flags a problem, inspect the corresponding pose and surrounding frames. Correct the earliest causal layer: root/support transfer, IK/contact ownership, timing, collision, joint path or an intentional style decision recorded as such.