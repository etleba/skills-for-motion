# Interruption, Reversal and Retargeting

> **Load when:** an animation can be interrupted, reversed or given a new destination while it is running (drag then release, toggle during a transition, repeated taps, scroll or resize mid-flight); when choosing between a timed curve and a spring; when advancing a live spring or constraint every frame; or when handing a moving thing from one controller or representation to another.

An interrupted animation has to continue from where the object actually is and how it is actually moving. Restarting from a nominal endpoint, or from the current position at zero speed, shows as a snap or a stall.

## 1. Keep real dynamic state

Store the current value and its velocity (and phase, where there is one) while an interruptible transition runs. Do not rebuild the present state from elapsed percentage: that is wrong for a spring, a clamped value or any curve that is not linear in time. A position that is a vector, an orientation or a deforming shape needs its own velocity per component; a camera needs position, orientation and their rates.

## 2. Choose the policy for each interruption

| Situation | Policy |
|---|---|
| The new input negates the running one (close while opening) | Reverse from the displayed value |
| The new input gives a new destination | Retarget with position and velocity carried |
| A later request makes an earlier async result stale | Supersede: ignore or cancel the earlier result |
| Order carries meaning | Queue, bounded, visible |
| A trigger fires noisily | Debounce or add hysteresis, but do not use either to hide a weak state model |

Keep semantic correctness apart from visual continuity. Reversing the picture of an action does not reverse an irreversible action (see the errors reference), and a stale network result must never commit over newer intent however smooth the motion looks.

## 3. Choose how the new move continues

| Policy | Position continuous | Velocity continuous | Use |
|---|---|---|---|
| `spring` (state carried into a spring) | yes | yes | Natural default for position-like properties; no duration to retime |
| `cubic-hermite` | yes | yes | A timed move that should arrive on a schedule |
| `additive-blend` | yes | yes | Keep the authored curve, let the old velocity die away |
| `linear` | yes | no | Comparison only |
| `restart-zero-velocity` | yes | no | The stale restart: the failure to avoid |
| `restart-from-start` | no | no | A snap: never |

Simulate before committing. `python scripts/interruption_sim.py spec.json` takes the first move on smoothstep, linear, a cubic-bezier (with the browser's time inversion) or a spring, applies one or several interrupts (`interrupts` list, absolute times) with any policy, and reports position, velocity and acceleration just before and after each handoff, the peak speed, overshoot against `bounds`, the landing error, and a FAIL for runaway speed when repeated retargets pump energy into the track (`runaway_factor`). Compare policies on the same interruption sequence, including the worst one: an interrupt just after the start, just before the end, eight alternating targets in under half a second.

Scale a retargeted duration with the distance left; a long move that is interrupted a few pixels from its end should not take the full time again. Bound the energy a controller can accumulate under repeated retargets, by clamping carried velocity or by damping.

## 4. Pick a curve or a spring for the job

- **Timed curve** when the move has to finish by a time, or has to be identical on every run: choose duration and easing, and inspect onset, arrival and the endpoint slopes. An easing curve is a function from time to progress. For a cubic-bezier the horizontal control values are time, so evaluating it means first solving the curve for the parameter whose time equals the requested time, then reading progress; `interruption_sim.py` and `realtime_motion_builder.py` do this. A curve with a control value above 1 overshoots; check the overshoot against the property (opacity must not exceed 1, a panel must not leave its clip).
- **Keyed track** when one easing cannot shape the whole move: find the interval that contains the time, normalise within it, apply that interval's easing, and interpolate between its two values. Decide up front what a missing time means (space evenly or refuse), what repeated times mean (a deliberate jump, reported, or an error) and what happens at an interval boundary where the end value of one interval does not equal the start of the next. `python scripts/realtime_motion_builder.py track --input keys.json --fps 60 --output track.json [--missing-offsets even] [--allow-step]` samples such a track, and prints keyframes whose easing applies to the interval that starts at each key.
- **Spring** when the move should respond to disturbance, carry velocity, or need no fixed duration. Parameters are mass, stiffness and damping, or an equivalent pair (response and damping fraction); convert correctly between them and keep the position and velocity state. The natural frequency is `omega = sqrt(k / m)` and the damping ratio `zeta = c / (2 * sqrt(k * m))`. Below 1 the spring overshoots and rings, at 1 it settles fastest without overshoot, above 1 it creeps. A spring settles to within 0.5 percent in about `5.3 / (zeta * omega)` seconds when under-damped. Choose the regime for the property (a panel or a toggle: near 1; a playful emphasis: 0.5 to 0.7; opacity and anything bounded: at or above 1), define the settling condition (position and speed both under a small threshold), and test it under interruption.
- Export a spring to CSS as a `linear()` easing when the host cannot run one: `python scripts/realtime_motion_builder.py spring --start 0 --target 1 --stiffness 170 --damping 18 --format css-linear --output spring.css` (the easing starts at rest; a CSS easing cannot carry an initial velocity).

## 5. Advance live controllers each frame

A controller that is stepped every frame can diverge, gain energy or change character with the frame rate, even if its equation is right.

| Method | Behaviour |
|---|---|
| Explicit Euler | Adds energy for an oscillator at any step; diverges when stiffness times step squared grows |
| Semi-implicit Euler (velocity first, then position) | Stable up to a step of about `2 / omega`; keeps energy bounded, with some phase error |
| Velocity Verlet | Second order; re-evaluate acceleration at the new position; better phase than semi-implicit |
| RK4 | Fourth order, accurate at normal steps; does not cure a stiff system |
| Backward Euler | Unconditionally stable and over-damps; the change is numerical, not a design choice |
| Exact solution | For a linear spring: one exponential and a sine and cosine per frame, no frame-rate dependence |

Use the exact solution for a linear spring. For forces that are not linear, step at a fixed timestep with an accumulator (clamp the largest frame time so a stall does not explode the step), use semi-implicit Euler, velocity Verlet when phase must stay accurate over a long oscillation at the same cost per step, or RK4, and substep when the step is too coarse. `python scripts/spring_integrator_audit.py spec.json` builds each method's one-step matrix for your spring, reports its spectral radius (stable or not, and whether it adds energy), its error against the exact track at each frame rate in `fps_list` or from a measured `frame_trace_ms`, overshoot, settling time, how much the track differs between frame rates, the substeps needed to stay inside `error_limit`, and the largest stable frame time. Compare step, substeps, iterations and resolution on the same model and measure phase, energy, residual and contact error, keeping the intended motion in view.

Handle discrete events (contact, a limit, a reset) at their boundary: integrate to the event, apply the response, then integrate the rest of the step.

For constraint-based bodies (cloth, ropes, soft UI) solved by projection each frame: predict, project the constraints for a chosen number of iterations in a chosen order, then update velocities. Stiffness set per iteration changes with the iteration count and the step; use time-scaled compliance (compliance divided by the substep squared) so the physical stiffness does not move when the step or iterations change, and keep damping as a rate per second. `spring_integrator_audit.py` computes the scaled compliance and the compounded per-iteration stiffness from a `constraint` block. A body dragged fast by a pointer can pass through a thin one between frames: test contact over the swept interval, move to the time of impact, respond, and spend the rest of the step.

## 6. Hand motion from one controller to another

When a moving thing changes owner (drag to spring, keyframes to physics, a DOM element to a canvas, a gesture to a coast), decide which continuity is required (position always; velocity usually; direction and the identifying cues of the motion often) and carry exactly that. Convert coordinate spaces and units explicitly (pixels per second, normalised units per second and per-frame values differ), start the new controller from the converted state, and read the first frames for a kink. A follower attached to the driven part (a tail, a label, a shadow) has its own lag: tune its stiffness, damping and phase, and inspect the start, the reversal and the stop for detachment, penetration, excess ringing or accidental synchrony with its driver.

## 7. Test adversarial sequences

- Alternate targets as fast as the input allows; interrupt immediately after the start and a frame before the end; cancel async work; hide and show; resize; change the motion preference mid-flight.
- Compare state and velocity around the exact interruption instant with `interruption_sim.py`.
- Confirm that stale asynchronous completions cannot overwrite newer intent (`scripts/progress_truth_audit.py` checks a request list for this).
- For a spring controller, confirm that speed after many retargets stays bounded.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Object snaps back then moves | Retarget from nominal start | Retarget from the displayed value |
| Object stalls at the interruption | Velocity reset to zero | Carry velocity (spring or hermite) |
| Rapid taps make the motion swing wildly | Energy accumulates | Bound carried velocity; add damping |
| Spring is lively at 144 Hz and sluggish at 30 Hz | Explicit stepping | Exact solution or smaller substeps |
| A thin item is passed through | Endpoint-only contact test | Swept contact and time of impact |
| An old result replaces a new one | No supersession | Ignore results whose request is no longer current |
| Handoff shows a kink | Units or coordinate space differ | Convert and carry velocity |

## Completion checks

- [ ] Value and velocity are stored; no state is rebuilt from elapsed percentage.
- [ ] Each event has a policy (reverse, retarget, supersede, queue), with semantic correctness stated apart from the visuals.
- [ ] The retarget policy keeps position and velocity, and a simulated worst-case sequence shows bounded speed.
- [ ] The integrator is stable at every target frame rate, or the exact solution is used.
- [ ] Controller handoffs convert units and carry the required continuity.
- [ ] Stale asynchronous work cannot win over newer intent.
