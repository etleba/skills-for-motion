# Animation Principles and Physicality

> **Load when:** anticipation, exaggeration, paths, squash/stretch, follow-through, gait/contact or felt physical scale determine how motion should behave.

## Use principles for a perceptual function

Animation principles are tools, not obligations. For each one, name the job it performs in this event: clarify direction, prepare force, preserve momentum, expose contact, keep a body coherent, strengthen a silhouette, create contrast or deliberately violate expectation.

Physical plausibility and felt plausibility are different. Graphic or stylised motion may break literal mechanics while preserving enough support, inertia, resistance, reaction and consequence to remain coherent.

## Read the force and support axes before adding motion

For a posed or illustrated subject, mark the principal force/gesture axis, support or base, gaze direction and any counterbalancing axis. Ask which direction should dominate once the pose moves and which secondary direction is pulling attention away. Redirect or subordinate a competing axis before adding timing polish.

These axes are staging evidence, not a promise that the motion must follow a straight line. They establish load, intention and balance that later path, anticipation and follow-through should respect.

## Construct preparation and expectation

Anticipation can be physical loading, a gaze or pose change, environmental information, a held expectation or another readable preparation. Tune its visibility and duration against the action and payoff.

Compare at least these branches when the reading warrants them:

- ordinary preparation before the action;
- deliberate omission for surprise, immediacy or mechanical response;
- reversed preparation that misdirects before the actual action;
- repeated false preparation when suspense or comedy depends on expectation.

Do not add a counter-move to every interaction. Compare the action with and without preparation and retain the branch that improves the intended reading without adding false delay.
## Exaggerate the relationship, not an imaginary percentage

Choose the pose, trajectory, timing contrast, expression or physical response that needs to read more clearly. Compare the original and pushed versions at actual exposure and viewing size. The push has failed when the pushed version is no quicker or clearer to read than the original at that exposure and size, when the feature that must stay recognisable (a silhouette, a contact, the direction of travel) is lost or crowded by the larger move, or when viewers name a different action or intent from the one meant. Return to the last version that kept the feature, then try the other controls in the next paragraph one at a time against the original.

Amplitude is only one control. Stronger silhouette, cleaner contact, reduced competing action, a longer recognition hold or a more decisive timing contrast may communicate more than simply moving farther. Deliberate restraint is a valid outcome.

## Build paths from the real mechanism

Construct the trajectory from the intended pivot, articulated chain, contact or graphic path, then treat progress along it as a separate timing problem. Straight motion is valid when it fits the mechanism; arcs are not mandatory decoration.

Inspect projected or screen-space motion when camera/viewpoint changes the path. A world-space curve can flatten, reverse or kink perceptually after projection. To correct it, export the screen-space positions from the final camera as timed samples (`t` and `p`) and run `../scripts/kinematics_lab.py --input samples.json` in its trajectory mode: a spike in curvature or acceleration, or speed falling to zero partway along the path, marks the kink or reversal. Reshape the path, move the camera or viewpoint, or change the depth of the path at that point, instead of smoothing the curve afterwards. If the path has drifted off its pivot or chain, re-anchor it to that pivot or chain and rebuild the track from there, so the mechanism, not the screen curve, drives it.

For free flight, distinguish a ballistic segment from an eased endpoint interpolation. Start from position, velocity and the declared gravity/drag assumptions, then locate takeoff, apex, impact and recovery. `simulating-physics` owns a full physical solver; foundations owns the requirement that those physical events and the internal/body motion agree.

When the path itself must be found rather than authored by hand (a cubic route between two points that should stay smooth, avoid obstacles and respect a speed/acceleration/jerk budget), use `../scripts/trajectory_search.py` with `../assets/trajectory-search.schema.json` to validate the input. Its scalar score and obstacle penalty are caller-authored proxies over the searched control points; time-normalised speed/acceleration/jerk depend on the supplied duration, so treat the result as a bounded candidate to inspect at real timing, not a certified-optimal path.

## Construct directional deformation

Tie squash, stretch or smear to force/travel direction and a meaningful anchor or contact. Decide whether the design preserves 2D projected area, 3D volume or intentionally changes apparent mass.

`../scripts/deformation_sequence.py` can generate bounded scale transforms from authored primary scales. In 2D area-preserving mode it computes the reciprocal transverse scale. In 3D volume-preserving mode it requires one secondary scale and solves the third, avoiding an invented distribution rule. It outputs transform parameters, not deformed artwork; the producing tool must apply and inspect the actual geometry. Check `scale_product` on every sample: it is 1.0 when `conservation` is `area-2d` or `volume-3d`, and with `none` it shows the apparent-mass change you chose. If the applied form still reads larger or smaller through the move, the stretch lies off the force or travel axis, the form slides off its contact, or a squash reads as a bend, the producing tool is not applying the scales along `direction` about `anchor`: fix the axis and place `anchor` at the contact. Where only the contact end should deform, pass each sample's `influence` (0 to 1, which the script carries through unchanged) to the tool as the weight for that region.
## Separate driven motion from attached response

Primary/root motion establishes the event. Attached parts can lag, lead, continue or settle according to coupling, stiffness, damping, inertia and authored phase. Distance from the root is not itself a dynamics law.

Inspect starts, reversals, contacts and stops. Correct each with the setting that causes it: detachment (a part trails far behind or leaves its joint) with stiffer coupling or less lag, penetration (a part swings through the body or surface at a stop or reversal) with more damping or less lead or lag at that stop, endless wobble with more damping, and accidental synchrony (parts peaking and settling together) with a different phase, stiffness or inertia for each part; then replay the same starts, reversals, contacts and stops. A deliberate held stop may temporarily suppress follow-through when the impact or graphic statement needs it.

Secondary performed action is different from attached physical response. Breathing, glances, fidgets or contextual reactions should clarify intention or situation and may be removed when stillness carries the stronger read. Time each one from what the subject is doing and the beat of the scene (a glance when attention shifts, a breath at a hold) rather than on its own loop, and compare the shot with and without it for what the viewer notices first and what they take from the moment; keep it only if the version with it reads better.

For locomotion, preserve the foundation relationships even when Character owns the full gait: gait phase, grounded contacts, root travel, body height, counter-motion, head stabilisation and attached response must agree. Foot sliding is a contact/root-travel failure, not something a decorative bob can hide. To check, follow a planted foot through its contact frames from the final camera: it should stay put, or move only with the ground it stands on. If it slides, correct root travel and stride first, matching the root's travel to the distance the planted foot moves relative to the body during the contact by changing root speed, stride length or the timing of the contact, and only then tune body height and counter-motion. `animating-characters` owns the full gait, and its `contact_phase_audit.py` reports the drift within each contact phase.

## Choose how timing will be discovered

Use **pose-first** construction when storytelling keys, contact poses and explicit breakdowns must establish the action before in-betweens. Use **sequential/straight-ahead** construction when the evolving motion, material trace or performance is part of what must be discovered. Combine them when structured keys need locally evolving detail.

In pose-first work, inspect whether spacing between good keys creates the intended path and force. In sequential work, monitor accumulated shape, contact and timing drift instead of assuming continuity emerges automatically. The construction method is a way to discover and revise timing, not a style hierarchy.

## Observe real movement before stylising it

When a physical metaphor or performed action matters, act it out or record a reference. Observe support, load, resistance, breath, contact order and effort. Separate those observations from the exaggerations chosen for the final style.

Calibrate simulated physicality at a declared scale. A small drop, bend, collision or flow test can reveal whether gravity, mass/density, stiffness, viscosity, thickness and characteristic time agree before a hero shot is tuned by eye.

## Directional accents and motion lines

If drawn or generated motion lines are used, attach them to the intended trajectory and destination/impact. Control length, density, contrast, lifetime and occlusion. They may clarify speed, but must not point against the action or replace the subject's readable path.

## Completion

Physicality is resolved when preparation/exaggeration branches are intentional; path and progress are separate; deformation follows force/contact and an explicit conservation choice; primary, attached and performed secondary actions remain distinct; contact/gait/scale relationships survive the difficult states; and any stylisation can be explained as a deliberate departure from observed or modelled behaviour.