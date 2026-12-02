# Camera Path and Motion

> **Load when:** authoring, timing or diagnosing a camera move (pan, tilt, push, pull, truck, crane, orbit, follow, flythrough), building or smoothing a path, orienting the camera along it, measuring its speed and rotation, searching for a path around obstacles, driving an interactive camera (follow, fling, bounds), or handing a camera to generated or simulated motion.

## Contents

- Give the move a job
- What each move does to space
- Build the path: shape apart from progress
- Time the move
- Orient the camera
- Camera rigs and hierarchies
- Measure the move
- Smooth a sampled path
- Search for a path
- Interactive cameras
- Camera reactions to events
- Cameras for generated motion
- Notes on a camera move
- Failure signatures
- Completion checks

## Give the move a job

A camera move must do something a cut or a hold cannot: reveal what lies beyond, follow an action, relate two things by travelling between them, change scale to change importance, or let the viewer inhabit a space. Write the job before the path. Decide the camera's role: it follows the subject, leads it, observes from a fixed relation, or counter-moves against it. A move without a job adds optic flow and costs attention.

Framing (what must be where in the frame, and when) is a separate goal from the world-space path; settle it with `framing-crops-and-eyelines.md`, then build the path that achieves it.

## What each move does to space

- **Pan and tilt** rotate the camera in place. Nothing changes depth order and there is no parallax; the move reveals by sweeping. A nodal pan (rotation about the lens's entrance pupil) is required when plates must stitch or match.
- **Truck, dolly and crane** translate the camera. Near things slide faster than far ones, so the space reveals its depth (see `parallax-depth-and-reveal.md`).
- **Push and pull** move towards or away from a subject; they promote or demote its importance. Use one when the story's hierarchy changes, not as a default energiser.
- **Orbit** keeps a distance while moving round a subject, revealing its volume; foreground and background swing in opposite directions.
- **Follow** keeps a relation to a moving subject; the background carries the speed.
- **Handheld or shake** adds deliberate noise; it reads as presence or instability. Author it as a layer on top of a clean path so it can be removed for a reduced version.

## Build the path: shape apart from progress

Separate where the camera goes (the path's shape) from how fast it goes along it (progress over time). Mixing them is why a spline with unevenly spaced keys speeds up and slows down on its own.

Write the move as the `camera` block of a blocking file (`assets/camera-blocking.schema.json`) and run `scripts/camera_path.py build blocking.json` (or a file holding only the camera block). It samples the camera per frame and reports position, orientation, progress, focal length, the path's arc length and its kinematics.

Path types (`path.type`):

- `catmull-rom`: passes through every key. The default centripetal form (`alpha` 0.5) avoids loops and cusps between unevenly spaced keys; `closed` makes a loop.
- `bezier`: cubic segments with explicit handles. The build reports joins that do not meet (the camera jumps), joins whose tangent direction changes (an abrupt change of direction) and joins with unequal handle lengths (a speed step that only arc-length sampling hides).
- `linear`: a polyline, with corners at the keys; use for deliberate mechanical moves.
- `orbit`: a circle about a centre with start and end angles and heights.

Progress runs from 0 (path start) to 1 (path end). With `progress.parameter` set to `arc-length` (the default), equal progress steps are equal distances, so the easing you write is the speed you get. Setting `spline` uses the curve's raw parameter and reproduces the uneven speed; use it only to diagnose.

## Time the move

- Set duration from how far things travel across the screen and how long the viewer needs at the destination, not from a house constant. A move that crosses half the frame needs more time than one that drifts a tenth of it; a long lens or close subject means more screen travel for the same world move.
- Write progress as keys with an easing per interval (`progress.keys`, each key's `easing` governs the interval it starts). This allows holds (`hold`), a slow start then a fast middle, a stop and a restart, or a reversal, which a single start-to-end ease cannot express.
- Easings: `linear`, `smoothstep`, the CSS-style named curves (`ease`, `ease-in`, `ease-out`, `ease-in-out`) or any `[x1, y1, x2, y2]` timing curve, evaluated by solving the curve's time exactly. Look at the onset and arrival: a steep arrival lands hard; a long flat arrival creeps.
- Two keys at the same time make a jump (a cut in progress); set `repeated_key_policy` to `error` to forbid it. Before the first and after the last key the value holds. Progress outside 0 to 1 is held at the path end and reported.

## Orient the camera

- **Look-at** (`orientation.mode: look-at`) keeps a target (fixed `target` or moving `target_keys`) on the optical axis, with `up` defining the horizon. When the view looks straight along the up vector (straight down at a floor, straight up a stairwell) the horizon is undefined; the build carries the previous frame's up through and reports those frames. Bank the move, offset the target, or switch to tangent mode for that stretch.
- **Tangent** (`mode: tangent`) looks along the path, as in a flythrough. The up vector is carried along by parallel transport, so the camera does not twist where the path turns; this is the stable frame for paths that loop or climb.
- **Fixed** keeps one orientation (`rotation`), for trucks and cranes that do not turn.
- **Roll** (`roll_keys`, degrees) is added deliberately; positive roll makes the horizon fall to the right of frame. Roll is the rotation viewers tolerate least; use it for meaning.
- Orientations are output as quaternions kept on one hemisphere, so interpolation in the receiving application does not take the long way round. A turn of more than 180 degrees cannot be expressed by two quaternion keys (the shortest arc wins); author it as intermediate look-at targets or yaw keys.

## Camera rigs and hierarchies

Real and virtual camera rigs are hierarchies: dolly or track, then arm or jib, then pan-tilt head, then camera. Parent moves so each stays separable: a crane rise lives on the arm, a pan on the head, a correction on the camera. When reparenting (handing the camera from a vehicle to a crane), keep the world transform at the handoff frame so the image does not jump, and check nested transforms after the change.

## Measure the move

`scripts/camera_path.py measure samples.json` takes pose samples (`time`, `position`, and `rotation`, `look_at` or `orientation_euler_deg` with `euler_order`) and reports:

- speed, acceleration and jerk from the real sample times, and path curvature;
- angular speed from the relative rotation between samples, split into pan, tilt and roll in the camera's own frame (Euler inputs are converted to real rotations first, so wrapping from 350 to 10 degrees counts as 20);
- zoom rate as a log-rate of focal length;
- sample intervals that differ from their mean by more than a quarter, and poses repeated between moving frames, which read as hitches;
- with `loop: true`, a velocity change across the wrap;
- `limits` crossings (speed, acceleration, jerk, angular speed, roll rate).

Judge smoothness on the frame times actually presented: a smooth path played with uneven frame intervals still stutters. Low jerk does not make a good shot; composition and timing still decide.

Inspect the path where the viewer sees it, too. A clean world path can still give a kinked or unreadable track on screen, and a pivot that drifts shows only in the picture. Take the screen-space track of a key point through the final lens (the `centroid` per frame that `scripts/framing_bounds.py project` reports for each subject) and look for kinks, sudden direction changes and projection that squeezes the point against an edge.

## Smooth a sampled path

For a tracked, captured or hand-keyed path with jitter, `scripts/camera_path.py smooth spec.json` takes `positions` (four or more xyz samples) with their spacing `dt` and applies bounded Laplacian smoothing: each free sample moves a fraction (`smoothness`, default 0.3) towards the midpoint of its neighbours for `iterations` passes, `locked_indices` (default first and last) stay put, and no sample moves more than `max_displacement` from where it was. It reports speed, acceleration and jerk before and after. Lock the samples that carry framing (a landing on a face). Do not smooth deliberate handheld.

## Search for a path

When a move must thread obstacles, keep sight of a target and keep other things in frame, `scripts/shot_path_solver.py search.json` searches keyframe positions between a start and end (input: `assets/shot-path-search.schema.json`).

- Hard constraints are never traded for preferences: no path sample inside an obstacle, a clear line of sight from every sample to the target (`line_of_sight`), and every `keep_in_frame` point inside the frame with a margin when the camera looks at the target through the given `lens` and `frame`. Feasible candidates always beat infeasible ones.
- Preferences are weighted (`weights`): smoothness of the keyframe polyline and holding `desired_distance` from the target.
- The search is seeded (`seed`) and annealed over `iterations` with `search_radius`. An `infeasible` failure means widen the search, add keyframes, move the start or end, or relax a constraint deliberately.
- The report includes a `camera` block that `camera_path.py build` and `layer_camera_render.py` accept directly. Frame the result through the lens and judge the shot; the search optimises only the terms it was given.

## Interactive cameras

- **Follow:** `scripts/camera_path.py follow spec.json` drives the camera towards a moving target (`target_keys`, a position or a single value) with a damped spring, stepped exactly for each of `substeps` per frame. Put the spring in a `spring` block: `frequency_hz` and `damping_ratio` (default 1 Hz, ratio 1), or `mass`, `stiffness` and `damping`. Critically damped (ratio 1) arrives fastest without overshoot and suits most camera follows; underdamped adds life and overshoot; overdamped lags. It reports the regime, the settle time (WARN `not-settled` when the shot ends first) and the peak overshoot.
- **Retarget from the current state:** when the target changes mid-move, keep the camera's current position and velocity and steer to the new target; restarting from a stale endpoint jumps. `follow` does this by construction; `initial_position` and `initial_velocity` hand a moving camera over from a keyed path or another controller.
- **Fling:** `scripts/camera_path.py fling spec.json` projects where a released camera (an orbit angle, a pan offset) would come to rest: rest = position + velocity / decay rate. Give decay per second (`decay_per_second`) or per frame (`decay_per_frame` with `decay_reference_fps`; they are not interchangeable across frame rates). With `snap_targets`, it chooses the nearest admissible rest and hands the motion to a spring that settles there.
- **Bounds:** give `bounds` as `[low, high]`. Past a bound, `fling` reports a `displayed` position by the rational map (1 - 1 / (over x c / extent + 1)) x extent, with `c` the `overscroll_coefficient` (default 0.55) and `extent` the `overscroll_extent`; the displayed overshoot approaches the extent but never reaches it. The chosen rest is clamped inside the bounds, so the spring returns the camera from where inertia carried it.
- Give every drag-driven camera an equivalent without dragging (buttons or keys for orbit, pan and zoom); see `spatial-comfort-and-accessibility.md`.

## Camera reactions to events

- **Hit-stop:** when action freezes for impact, decide whether the camera freezes with it (the world stops) or keeps drifting (the observer is outside the moment). A shake belongs on the resume, not during the hold.
- **Interactive actions:** keep the tell, the contact and the recovery visible; time shakes and pushes in simulation time so they land on the same contact at any display rate.
- **Free flight:** frame a jump so takeoff, apex and landing all read; include the apex, which leaves the frame first when the camera follows the body too tightly.
- **Reversal:** play a camera move backwards or ping-pong it only when nothing in the shot is one-way (falling objects, smoke, speech, impacts); build the turnaround so the camera does not stop dead or repeat a frame.

## Cameras for generated motion

Generated video drifts. Give the generator an explicit camera (a built path, or key camera states at the anchor times) rather than letting it invent one, and measure drift only on things meant to stay still, projected through that camera. Intended camera motion is not drift; a check that rewards frozen frames is the wrong check.

## Notes on a camera move

Write notes as bounded corrections with a retest: "land the push 6 frames later so the reaction reads", "lower the crane 30 cm so the horizon clears the head". Keep what works and change one thing at a time.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Camera speeds up and slows down by itself | progress follows the spline parameter | arc-length progress |
| Sudden kink in direction | Bezier join not G1, or polyline corner | fix handles; Catmull-Rom |
| Horizon flips when looking down | look-at parallel to up | bank, offset target, or tangent mode |
| Flythrough twists in turns | up vector not transported | tangent mode |
| Camera spins the long way | shortest-arc interpolation over 180 degrees | intermediate keys |
| Smooth path stutters on screen | uneven presented frame times or repeated frames | `measure` intervals; fix playback |
| Move feels rushed or sluggish | duration not tied to screen travel | retime from screen travel and reading time |
| Interactive camera jumps on new input | restarted from a stale endpoint | retarget from current state |
| Camera overshoots and wobbles | underdamped follow | raise damping ratio towards 1 |
| Optimised path looks wrong | objective weaker than the shot's intent | restate constraints; judge through the lens |

## Completion checks

- [ ] The move has a job, and the camera's role is chosen.
- [ ] Path shape and progress are separate; progress runs by arc length with per-interval easing.
- [ ] Orientation has no unintended flips, twists or long-way turns; roll is deliberate.
- [ ] Measured speed, rotation and intervals suit the shot and its limits; low jerk was not mistaken for quality.
- [ ] Interactive cameras retarget from their current state and settle without unintended overshoot.
- [ ] The move was watched through the lens at real speed.
