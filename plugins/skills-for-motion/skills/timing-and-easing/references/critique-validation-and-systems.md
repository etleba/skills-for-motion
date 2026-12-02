# Critique, Validation and Motion Systems

> **Load when:** motion fails for an unclear reason, evidence classes are being confused, a parameter difference needs testing, or a repeated system/solver behaviour needs diagnosis.

## Diagnose from the earliest responsible layer

Inspect in causal order: purpose/state meaning, staging/attention, continuity, timing/spacing, physicality/path, domain-specific form/material/sound, then production finish. Correct the earliest layer that can explain the defect and replay downstream consequences.

A blur or compositing fix should not hide a bad path; a smoother curve should not hide the wrong state relation.

Use observations that identify an event and condition rather than “feels off”. Preserve a prior comparison when memory would otherwise substitute for evidence.

## Keep evidence classes separate

- deterministic contract: fields, ranges, topology, timing arithmetic;
- mechanical measurement: interval, velocity, energy, overlap, error;
- perceptual review: what the motion looks or feels like at real playback;
- user/learner evidence: what people notice, understand, tolerate or can perform.

A `PASS` in one class never certifies another. Use `NOT RUN` when the required evidence was not obtained.

## Test differences rather than arguing about them

When a small parameter change matters, vary one controlled quantity across repeated alternatives under the target conditions. Randomise/order trials appropriately, record detection/discrimination and distinguish a detectable difference from a preferred or useful one.

For waiting-time changes, keep actual latency and animation duration separate. A lower measured duration is not automatically perceived as shorter or better.
## Test whether instructional motion teaches the mechanism

When motion is meant to explain, ask the intended learner to predict, explain, distinguish or perform the concept. Use the mistaken relationship or sequence to revise cue order, path, pacing, wording or representation, then test comprehension again.

Attention, smooth playback and appeal are not learning measures.

## Resolve competing requirements explicitly

When two useful demands appear incompatible, state the collision and challenge hidden assumptions. Separate conflicts caused by context, scale or sequence from a true trade-off. Try a third construction that preserves both before averaging them away.

If both cannot be satisfied, choose the priority and inspect the consequence. “Compromise” is not a diagnosis.

## Trace recurring behaviour as a feedback system when appropriate

For a recurring change, map the closed chain of influences. Mark direction, delays and whether each link reinforces or corrects the next state. Distinguish a real feedback loop from a downstream bottleneck or several unrelated repeated symptoms.

Change one intervention point and observe whether the recurrence changes. A dependency graph alone does not reveal feedback sign or delayed dynamics.

## Separate model error from numerical error

When a simulation or physical controller supplies motion, changing the discrete integrator can alter phase, energy and apparent damping without changing the authored physical parameters.

Use `../scripts/integrator_comparison.py` for a transparent one-dimensional oscillator probe across explicit Euler, semi-implicit Euler, velocity Verlet and RK4, with one limit: velocity Verlet runs only at zero damping, because velocity-dependent forces need an adapted scheme, so when damping is set list the other three in `methods` or the run stops with an error. Verlet's split update moves position on the current acceleration, re-evaluates acceleration at the new position, then updates velocity on the mean of the two accelerations; start every method from the same state and `dt`, with `duration` a whole number of steps. Compare smaller timesteps and measure phase/state/energy disagreement; energy change is a conservation check only at zero damping. It is a numerical model probe, not proof of a production solver's implementation. The `convergence` block runs each method at `dt` and at `dt/2` and gives `final_position_difference` and `final_velocity_difference`: halve `dt` again and rerun until those differences are below the error the driven property can show, and repeat at the stiffest `stiffness` and the lowest and highest `damping` the motion uses, because a step that converges for a soft spring can fail for a stiff one. Each method's `samples` list `time`, `x`, `v` and `energy` for you to inspect as a trajectory.

In a production solver, vary the discretisation that actually governs error: timestep, substeps, solver iterations and relevant spatial resolution. Compare phase, energy, residual/contact error and the visible motion. If a discrete event such as contact, fracture, clamping or reset occurs inside a step, locate or bracket that boundary, update the state there, then continue; a higher-order integrator does not make an unmodelled discontinuity smooth or correct.

Calibrate physical scale before interpreting solver numbers. Compare a small drop, bend, collision or flow at defined units and characteristic time; arbitrary damping should not be used to conceal timestep instability or an inconsistent model.

## Stress representative conditions

Use the boundaries that can actually invalidate the rule: smallest/longest content, largest displacement, strongest interruption, repeated viewing, altered timestep, reduced motion, final timebase and delivered render.

For stochastic or simulated work, preserve enough seed/state/configuration to reproduce the inspected behaviour. For live or interactive work, reproduce the triggering task rather than validating a detached animation clip. Before testing, state the improvement you expect as one observable signal (what a viewer names first, time to finish the task, errors made, the smallest difference detected) and keep only the outcomes that bear on it. Pair what people say about the experience with what they do in the task, and check that the signal cannot be met by a failure, such as a task time that falls because the step was skipped or a correct first look with a wrong understanding; if it can, add the outcome that failure would break.

## Completion

Critique is resolved when the earliest responsible layer is corrected; deterministic, mechanical, perceptual and user evidence remain distinct; small differences are tested rather than asserted; instructional success is tied to learner understanding; true requirement conflicts are explicit; feedback loops include sign/delay/intervention; and numerical convergence is checked before solver artefacts are mistaken for motion style.