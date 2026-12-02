# Forces Fields and Art Directed Control

> **Load when:** using vector fields, attractors, vortices, drag, turbulence, custom forces, goal fields, guide geometry or blended keyframe/simulation control

## Define field mathematically

- Specify space, falloff, direction/vector/scalar potential, temporal modulation, units and affected entities.
- Use conservative/nonconservative forces intentionally.
- Separate control field from physical forces in diagnostics.

## Compose fields predictably

- Order/add/blend/mask fields with bounded magnitudes.
- Use spatial falloff/regions to preserve unaffected areas.
- Low-frequency guide fields can shape motion while local simulation provides detail.

## Art-direct through objectives

- Prefer forces, target constraints, guide velocities, attractors, rest-shape changes or optimisation objectives over frame-by-frame position overrides.
- Preserve momentum/contact where important.
- Use control strength schedules so guidance does not erase natural response.

## Visualise/test fields

- Render vectors/streamlines/heatmaps/samples.
- Test zero/edge/max field conditions.
- Check timestep sensitivity and energy injection.

## Failure modes to catch

- Hidden field stacks producing unexplained motion.
- Guide force injects unlimited energy.
- Position teleporting called physics art direction.
- Field defined in wrong coordinate space.

## Completion checks

- [ ] Field space/falloff/units explicit.
- [ ] Field composition bounded/visualised.
- [ ] Guidance preserves required physical/causal properties.

## Build the vector field, not only its scalar falloff

A usable force field needs a spatial direction rule as well as a magnitude profile. Define its coordinate space, centre or axis, support region, falloff and time modulation before combining it with other forces.

For common fields:

- a uniform field contributes the same vector everywhere;
- an attractor or repeller uses the normalised direction to or from its centre multiplied by an authored falloff;
- a vortex uses the tangent around a declared axis and radial distance;
- a guide field may come from a curve, flow map or sampled vector volume and therefore needs an interpolation rule and coordinate transform.

Combine fields by evaluating each one at the same point/time and inspecting the vector resultant. A visually simple pair can cancel, reinforce or rotate unexpectedly. Use `scripts/field_falloff_sampler.py` to evaluate uniform, radial and vortex fields and their resultant at explicit samples. It is a field evaluator, not a state integrator. Add the fields one at a time and read each new field's `contributions` against the `resultant` before adding the next. A radial field's weight is `(1 - distance/radius)` raised to its `exponent`, and zero at and beyond `radius`. If a new field cancels or turns the resultant where the existing motion should stay, narrow its `radius`, raise its `exponent` so the force stays near the centre, or move its `centre` or `axis`. The sampler's falloff is radial only; for an angular or box-shaped region, sample points just inside, on and just outside its edge in the solver's own field and confirm the force drops to zero there.

## Ramp a field through the event it serves

A field that is simply on for the whole shot rarely reads as a cause. Give each art-directed field a time envelope tied to the event: off before the cause, a ramp that matches the build-up, a hold for as long as the force should act, and a release that lets natural response take over. The ramp shape changes the read. A fast attack reads as a hit or gust; a slow swell reads as pressure building.

Give the sampler's field an `envelope` of `[time, value]` keys. It multiplies strength piecewise-linearly and holds the first and last values. Sample a `times` list to see the resultant at each point through the ramp, and the reported peak magnitude and when it occurs. Check that the peak lands on the intended beat and that releasing the field does not leave particles or bodies with an energy jump. When a field drives a simulation that is retimed later, keep the envelope in source time so the cause stays attached to its effect. Because the first and last values are held, start on a key of 0 if the field must be off before the cause, and end on a key of 0 if it must release. If the peak lands on the wrong beat, move the keys rather than the strength; if the release leaves an energy jump, lengthen the final ramp to 0 and sample again.

## Use one physical/modulating cause for coupled vibration

When sound-related vibration is meant to drive both particle ornament and letter emergence, derive those behaviours from the same authored oscillator or envelope rather than attaching unrelated audio-reactive amplitudes to several effects.

Specify frequency, phase and amplitude in a physical or graphic control channel, then map that signal into the relevant field strength, emitter rate, target motion or constraint rest value. Different outputs may scale or filter the signal differently, but their timing relationship should remain traceable to the shared cause.

A sinusoidal modulation is useful for controlled vibration tests; real audio can supply an envelope or band-limited control signal. Preserve a readable clustering interval when the same vibration also participates in type emergence, so increased physical coupling does not erase the communication target. Check the coupling before trusting it: sample the field in `scripts/field_falloff_sampler.py` with `modulation` set to the shared `frequency_hz`, `phase_deg` and `amplitude` over a `times` list that spans a few cycles, and confirm that the peaks of the field fall where the emitter rate and the target motion built from the same signal peak, allowing only the delay you declared. Then set the shared amplitude and bias to zero: every coupled output should go quiet together, and one that keeps moving has a hidden signal of its own. Finally play the clustering interval to confirm the word still reads.

## Diagnose recurring behaviour as a signed feedback loop

When a motion defect or control pattern keeps returning, trace a closed chain of influences before calling it feedback. Name each state/control, the sign of each influence, its delay and the quantity passed along the edge. A closed loop with an even number of negative links is reinforcing; an odd number is balancing.

Then test the intervention where it actually enters the cycle. Reducing one gain, increasing a delay, clamping a state or breaking an edge changes the loop differently from editing an unrelated downstream symptom. Use `scripts/feedback_loop_trace.py` to enumerate signed cycles, total declared delay and loop gain, and to compare a simple edge intervention. Declare each edge with a `sign` of 1 or -1, a `gain` (the change in the target per unit change in the source, read from the fixture that shows the defect; it defaults to 1) and a `delay` in the same unit on every edge (seconds or frames); describe each intervention as an `edge_id` and a `gain_scale` (0 breaks the edge, below 1 weakens it) that matches a change you can actually make in the setup. For a reinforcing loop that runs away, lower the gain on a loop edge, clamp its state or break an edge; for a balancing loop that overshoots or hunts, lower the gain or shorten the delay on its edges.

Not every repeating defect is feedback. Give the tracer the observed symptoms (`symptoms`, as node IDs) and it classifies each one:
- **on-loop:** the symptom is a state inside a closed chain, so fix it there;
- **downstream-of-loop:** it repeats because an upstream loop repeats, so editing the symptom only hides it;
- **outside-any-loop:** no declared cycle reaches it, so look for a repeated input, a bottleneck or an unrelated cause.

Typical simulation loops include a guide force correcting an error that the correction itself creates, a controller and a collision response fighting each other, and a cache invalidation that triggers a rebake that changes the input again.

The loop gain in that helper is a local product of declared edge gains, not a general nonlinear stability theorem. For nonlinear, delayed or state-dependent systems, use the traced loop only to identify the mechanism and then test the actual dynamic response around the operating condition. Check the change by applying it in the real setup and rerunning the fixture that showed the defect: the recurrence should disappear or shrink at the operating condition. If it returns at the same interval, the change did not reach the loop, so redeclare the edges from the fixture and trace again.
