# Choreography and Continuity

> **Load when:** coordinate multiple moving elements while preserving identity, correspondence, and causal continuity.

## Define identities and dependencies

List the entities that persist through the sequence and the properties allowed to change. Continuity may be carried by geometry, position, colour, label, trajectory, material, or an explicit cut.

Represent dependencies before adding decorative movement: which action triggers which response, which object follows another, which elements must remain attached, and which transitions may overlap. Preserve object constancy when the viewer must compare before and after states; if an entity changes identity, stage the handoff clearly.

## Choreograph groups

Move groups as coordinated systems rather than independent layers. Shared acceleration, delayed followers, spatial waves, counter-motion, and call-and-response each imply different relationships. Use spatial origin and direction consistently enough that the viewer can infer cause; a response should not appear to precede its trigger unless anticipation is intentional. To make separated elements read as one group, start them together or at one equal small offset and give them the same direction, speed and easing, because elements that move alike read as a group even when far apart; to stop neighbours that do not belong together reading as one, break the shared cues by starting them apart, moving them at different speeds or directions, or holding one still. Check who actually starts and moves together in the `stagger_start_offsets` and `overlaps` of `../scripts/choreography_timeline.py`, then judge the grouping at playback.

Consider occlusion and crossing order. Trajectories that are individually elegant may become confusing when silhouettes merge. When several entities' actual timed positions are available, `../scripts/kinematics_lab.py` computes speed, acceleration, jerk and curvature per entity from the explicit samples; comparing those diagnostics across the group can reveal one follower moving at an implausibly different rate or curvature from the entity it is supposed to track, before the crossing is judged by eye alone.

## Manage continuity under change

At morphs, substitutions, camera moves, and layout transitions, preserve at least one strong correspondence cue unless discontinuity is the point. When retargeting mid-flight, retain continuous state and velocity where possible; `../scripts/interruption_simulator.py` demonstrates the velocity-continuous cubic-Hermite case and reports the resulting discontinuity explicitly when a linear/discontinuous retarget is chosen instead, since sudden derivative changes are read as impact or control discontinuity. Across cuts, use motion direction, screen position, gaze, shape, colour, or action continuity deliberately rather than accidentally.

## Review the system

Play the sequence with labels hidden to see whether identity remains legible. Test dense concurrency and interruptions; a choreography that works only from a pristine start state is not robust. Use `../scripts/choreography_timeline.py` to expose the actual overlap spans, gaps and per-pair concurrency, then judge the real spatial read visually. The tool locates where events compete for the frame, it does not decide whether that competition is a problem.

## Failure modes to catch

- Treating every layer as an independent animation and discovering collisions only at final comp.
- Using a morph between shapes with no meaningful correspondence and expecting smooth interpolation to create continuity.
- Breaking velocity at retarget boundaries without intending an impact.
- Allowing occlusion or crossing trajectories to swap perceived identities.
- Judging a coordinated group's relationships by eye alone when the actual per-entity speed/curvature diagnostics were available and disagreed with the intended relationship.

## Completion

Choreography and continuity are resolved when persistent entities and their continuity carriers are explicit; causal dependencies remain legible in the densest overlap, checked against the actual computed overlap spans rather than assumed; per-entity kinematic relationships match the intended coordinated system where they were measurable; and interruptions and reversals preserve valid state rather than replaying from the beginning.
