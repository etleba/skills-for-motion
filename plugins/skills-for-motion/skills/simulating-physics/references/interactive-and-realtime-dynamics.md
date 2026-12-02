# Interactive and Realtime Dynamics

> **Load when:** a simulation runs live: driven by input, gestures, sensors or data; running at display rate in an app, game, installation or show; or handing moving state between user input, physics and authored motion

Offline simulation can take as long as it needs per frame. Live dynamics must keep physical behaviour independent of the display rate, respond to input mid-motion without jumping, and degrade predictably when the machine falls behind.

## Fix the physics step and interpolate for display

Never tie the physics step to the frame rate. A 120 Hz display would then simulate a different material from a 60 Hz one, and a dropped frame would launch objects. Use a fixed step with an accumulator:

1. each display frame, add the real elapsed time to an accumulator;
2. while the accumulator holds at least one fixed step `dt`, advance the simulation by `dt` and subtract it;
3. render a blend of the previous and current physics states with `alpha = accumulator / dt`, so motion stays smooth between steps;
4. clamp the number of steps per frame (for example, five). When the machine cannot keep up, let the simulation fall behind real time, which reads as slow motion, rather than entering a spiral where each frame needs more steps than the last.

Express all rates (damping, decay, spring frequency) per second, never per frame or per step.

## Retarget from the current state

When input changes the goal mid-motion, start the new motion from the current position and velocity, not from the old target or from rest. With a damped spring, keep position and velocity as state and change only the target. Choose the damping regime for the property: critically damped for UI that should settle without overshoot, underdamped for playful or physical objects. Define the spring by `mass`, `stiffness` and `damping`, with rates per second, or, when the brief gives a natural frequency `omega` and a damping ratio `zeta`, convert with `stiffness = mass * omega^2` and `damping = 2 * zeta * sqrt(stiffness * mass)`. Call it settled when both the distance to the target and the speed are below what the property can show (for a UI offset, a fraction of a pixel and of a pixel per second), then snap to the target and stop stepping it. Choose the fixed step from `scripts/timestep_stability_sweep.py`, giving it the spring as `oscillator` (`x0` the distance to the new target, `v0` the velocity at the interruption, `duration` as long as the settle), the runtime's `integrator` (`explicit`, `semi-implicit` or `velocity-verlet`) and a halving ladder of `dts` from the production step; take the largest step that raises no `convergence-error` when `max_rms_error` is the smallest change the property can show. Test interruption, reversal and rapid repeated input. A spring that restarts from zero velocity on every input stutters; a tween that ignores the current velocity kinks.

## Project a released object's coast and choose where it stops

When a dragged or thrown object is released, its velocity predicts where it would coast to. Project that before choosing where it stops:

- **continuous exponential decay** `v(t) = v0 * exp(-lambda * t)` coasts a total distance of `v0 / lambda`;
- **per-step retention** `r` (velocity multiplied by `r` each step of length `dt`) coasts `v0 * dt * r / (1 - r)`.

The two conventions give different results for the same nominal number, so state the time unit and the convention. Use the projection to pick an admissible rest target, such as the nearest snap point, page boundary or slot in the throw direction, within bounds. Then hand the moving state (current position and velocity) to a settling spring aimed at that target, so the object arrives without a speed jump.

## Resist overscroll with a bounded or growing map

When a drag pushes past a boundary, map the excess distance `x` beyond the boundary to a displayed offset that resists more as it grows. Two forms behave differently:

- **Bounded rational map:** `f(x) = (c * x * d) / (d + c * x)` for `x >= 0`, mirrored for negative `x`. It starts with gain `c` at the boundary and approaches the limit `d` (often a fraction of the viewport) however far the finger goes. Use it when the content must never travel more than a fixed distance past the edge.
- **Power map:** `f(x) = sign(x) * k * |x|^p` with `0 < p < 1`. It keeps growing without bound but ever more slowly. Its slope at the boundary is very steep, so check the join with normal tracking and choose `k` for the units in use (`k` carries length to the power `1 - p`).

Measure `x` from the boundary, preserve its sign and keep units consistent. On release, return to the boundary from the displayed position and velocity, not from the finger position, using the same settling spring as any other release.

## Align startup, active and recovery windows with the physics

For interactive actions such as a hit, a jump, a grab or a button with physical feedback, split the action into startup (the tell), active (when contact can happen) and recovery. Align the visible anticipation, the collision or hit region, the input response and secondary feedback (shake, flash, haptics, sound) with the actual physics state. Feedback must not signal contact that did not happen or hide contact that did. Count these windows in fixed physics steps, not display frames, so they hold at every frame rate. Hit-stop and slow-motion effects pause or scale simulation time explicitly, and must resume from the same state.

## Watch frame intervals, not average frame rate

Average frames per second hides the hitches people notice. Record each frame's interval and the physics cost per step. Look for long gaps, repeated frames and bursts of multiple physics steps in one frame. Find what causes each gap: a collision spike, an allocation, a cache load, a shader compile. Reduce that work, or move it off the frame, rather than lowering every quality setting. Measure input-to-response latency on the target hardware when the interaction depends on it. When the simulation drives a property on screen, trace that property through the target's pipeline for the late frame: whether changing it forces layout or repaint or only compositing, whether each step allocates, and when the frame is presented. Drive properties that the target composites without layout or repaint (transform and opacity in a browser), reuse buffers instead of allocating per step, and recheck the frame intervals on the target device; if the gap remains with the physics cost ruled out, hand the pipeline trace to the making-motion-interactive Skill.

## Run simulation playback in a live show

When simulation or cached dynamics play back live (a stage show, projection, installation or broadcast):

- define the cue states, transitions and guards, and which clock is authoritative: timecode, a show controller or audio;
- make triggers idempotent, so an early, late or doubled cue does not restart or double the effect, and decide what a retrigger means;
- give the operator visible state, a manual override and a safe reset to a known checkpoint;
- decide what happens on reconnection after a dropout;
- rehearse normal and failure paths on the real playback and display hardware, measuring latency and jitter.

Prefer playing validated caches over live solving when the show cannot tolerate a different result each night.

## Drive simulation from the environment or from data

When a sensor, the weather, audio or a dataset drives the simulation:

1. state the mapping from driver to simulation parameter, with units, the useful input range, and what happens outside it (clip, saturate or hold);
2. test the operating range, noisy input and loss of the driver, and decide the fallback state when the driver drops out;
3. smooth or rate-limit inputs that would inject energy discontinuously;
4. decide which behaviour must stay controllable and which may vary with the driver;
5. when the simulation stands for real data, keep an exact reading available. An expressive storm cannot be the only display of a wind measurement, and missing data must not become zero.

## Offer reduced motion

Physics-driven interfaces and installations still need a calmer path. Offer reduced amplitude, critically damped settling instead of bounces, and no camera shake, while keeping the state change the motion communicated.

## Failure modes to catch

- Physics advanced once per display frame, so behaviour changes with frame rate.
- Damping expressed per frame.
- Released objects stop dead or jump to a target without carrying their velocity.
- Overscroll mapped linearly, or returning from the finger position rather than the displayed position.
- Hit feedback firing on a different frame from the physics contact.
- A show trigger that restarts an effect when fired twice.

## Completion checks

- [ ] Physics uses a fixed step with display interpolation and a step clamp.
- [ ] Mid-motion input retargets from current position and velocity.
- [ ] Release projection, rest target and settling handoff are defined with their units.
- [ ] Action windows and feedback are aligned with physics state in fixed steps.
- [ ] Live triggers are idempotent with a safe reset; driver loss has a fallback.
