# Physical Model Scale and Units

> **Load when:** choosing physical scale, units, gravity, mass/density, collision thickness, viscosity, stiffness or other parameters whose meaning depends on dimensional assumptions

## Choose a physical scale before tuning

- Define length, mass, time, gravity, density, stiffness, viscosity and other units consistently. Solver behaviour and collision tolerances depend on scale.
- Map stylised scene units to a coherent physical model even when values are intentionally non-realistic.
- Keep render scale and simulation scale conversion explicit.

## Derive dimensionally coherent parameters

- Forces, impulses, velocities, accelerations, stiffness/damping and material constants must use compatible dimensions.
- Do not copy solver parameter numbers from another scene with different unit scale.
- Use nondimensional/normalised quantities when comparing regimes across scale.

## Set geometric feature scales

- Identify smallest collision thickness, particle spacing, element size, rod radius, cloth edge length or fluid cell size relevant to timestep/solver tolerances.
- Keep collision margin below meaningful visible geometry but large enough for robust detection.
- Scale-dependent damping/drag may need retuning when the model changes size.

## Validate scale assumptions

- Run simple gravity/free-fall/oscillation/contact fixtures and compare expected magnitudes.
- Check scene bounds and velocities for absurd values before expensive simulation.
- Record stylised deviations as authored rules.

## Failure modes to catch

- Centimetre model simulated with metre-scale gravity/tolerances copied blindly.
- Collision margin larger than thin geometry.
- Stiffness values copied across scale and producing different behaviour.
- Render scale changed without updating simulation assumptions.

## Completion checks

- [ ] Units/scale/gravity/density conventions are explicit.
- [ ] Minimum feature scale informs solver/collision settings.
- [ ] Simple fixtures validate magnitude assumptions.

## Calibrate one observable behaviour before the hero solve

Choose a characteristic length, mass and time from the event the viewer will actually see. Then make the smallest fixture that exposes the parameter family you intend to tune.

Examples:

- free fall or a pendulum for gravity and timing scale;
- drop/stack/impact for contact, restitution and friction;
- stretch/bend for flexible stiffness and damping;
- source-and-obstacle flow for fluid scale and transport;
- compression or shear for a continuum material law.

Change one causally relevant group at a time and compare the observable trajectory, period, penetration, deformation or flow feature against the authored target.

Real reference makes the target concrete. Film a real drop, pour, tear or swing at a known frame rate with a scale reference in shot, or act out a physical movement and note load, support, resistance and the order of effort. Measure the timing from the footage. Keep what was observed separate from the exaggeration the shot will ask for, so the stylisation is a deliberate departure rather than an accident of guessed parameters.

Use `scripts/rigid_body_scale_check.py` for simple free-fall and mass-per-size-cubed scale cues, and its `rescale` operation when the scene scale changes (see below). It does not infer density for arbitrary geometry or validate a complete rigid-body model.

When the scene scale changes, derive which dimensional parameters must change rather than multiplying every solver number by the same factor. Poisson ratio and other dimensionless quantities do not scale like modulus, density, viscosity, collision thickness or gravity.

## Build free flight from declared acceleration and drag

For an airborne segment, separate centre-of-mass flight from the body's internal pose or rotation. With constant acceleration and no drag, the translational state is analytic: position is quadratic in time and velocity is linear. Apex and plane-crossing times can therefore be checked directly.

When linear velocity drag is required, set `linear_drag_per_s` in the script's spec (speed stops growing at the terminal speed, the acceleration divided by that drag). The script evaluates drag in closed form, so it has no timestep to refine; a flight that needs a force it does not model (quadratic drag, wind) is integrated outside it with a timestep fine enough for the damping and time scale, compared across step refinement and noted in the project notes as something the script could not produce. Use `scripts/ballistic_trajectory.py` for constant acceleration with optional linear drag. It reads `initial_velocity` (required), `initial_position`, `acceleration` (default [0, -9.81, 0]), `linear_drag_per_s`, `duration`, `sample_fps`, `vertical_axis` and `impact_plane`, and returns sampled position and velocity plus the apex and the first crossing of the impact plane, in either direction. An event is absent when it falls outside `duration`, so run `duration` past the landing.

The flight operation stops at the contact event. Impact response, bounce, rolling and articulated recovery belong to the contact/body model. Connect those stages explicitly so a plausible parabola is not mistaken for the full perceived weight of the action.

## Rescale a scene by dimension, not by one factor

When an asset or set is rebuilt at a different size, every parameter changes according to its dimension. Length-like settings (collision margin, particle spacing, cell size, rod radius) follow the length factor `s`. Density stays fixed when material is unchanged, so mass follows `s^3`. Moduli, stresses and pressures carry `M L^-1 T^-2`. Kinematic viscosity carries `L^2 T^-1`. XPBD distance compliance carries `M^-1 T^2`. Poisson ratio, restitution, friction coefficient, damping ratio and CFL are dimensionless and do not change.

Then choose what time does:

- **Froude-consistent time** keeps real gravity and stretches event time by `sqrt(s)`. A model shot at 1/10 scale must play back about 3.16 times slower to read at full size. Miniature effects work this way, and it is why an unscaled miniature reads as small and quick.
- **Same time** keeps the shot's durations. Gravity and every acceleration must then scale by `s` to keep the same look, which most solvers allow through a gravity override.
- **Explicit** time and mass factors are for stylised worlds that deliberately break similarity. Record them as authored rules.

Use `scripts/rigid_body_scale_check.py` with a `rescale` object to apply these factors to named parameters, by `quantity` name or by explicit `L`/`M`/`T` exponents. It reports each rescaled value, the time and mass factors, and the gravity factor needed for the same look. Solver resolution settings (substeps, iterations, grid counts) are not dimensional; after rescaling, rerun the calibration fixture rather than assuming they still converge.

Similarity is rarely exact. Viscous, surface-tension and fracture behaviour scale differently from gravity-driven motion, so a rescaled liquid or crack pattern can still read at the wrong size. Recheck the observable that defines the effect (drop pinch-off, crack spacing, splash crown) against the target scale. If it misses, keep the rescaled values the script reports for everything else and fit only the parameter that carries that effect (viscosity or surface tension for pinch-off and crown, breaking strength for crack spacing) with `scripts/inverse_parameter_search.py`, bounded around its rescaled value, with a command objective that runs the calibration fixture and returns the observable's error as `loss`; record the result as an authored departure from similarity.

## Author stylised departures from ballistic flight deliberately

A parabola gives correct translational timing for the declared gravity, but stylised motion often departs from it on purpose: a longer hang at the apex, a faster fall to sell weight, or an anticipation that changes the take-off velocity. Treat each departure as an authored rule tied to the flight segment:

1. compute the physical baseline first (take-off velocity, apex time and height, impact time) so the departure is measured against something;
2. choose the mechanism: a time warp around the apex, a different effective gravity on the way down, or a changed launch velocity. Each changes different cues. Retiming the apex keeps the path and changes the speed; a stronger descent gravity changes both path and impact speed;
3. keep take-off and landing consistent with the body's internal action. The crouch, push and impact compression must match the velocities the flight actually uses, the take-off velocity you gave the script and the landing velocity in its impact event; if the jump reads weightless, or the landing is softer than that impact speed implies, deepen or lengthen the crouch and the impact compression, or shorten the flight, until the body's effort agrees with those velocities;
4. compare the stylised and physical versions at playback speed and ask which one sells the intended weight;
5. record the departure in the scene, so downstream simulation (cloth, hair, debris) is driven by the same authored motion rather than a physical baseline nobody sees.

`scripts/ballistic_trajectory.py` supplies the physical baseline and its apex and impact events. The stylised curve is authored on top of it.
