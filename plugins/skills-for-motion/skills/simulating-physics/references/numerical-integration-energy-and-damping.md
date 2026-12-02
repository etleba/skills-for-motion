# Numerical Integration Energy and Damping

> **Load when:** choosing or diagnosing numerical integration, timestep convergence, energy drift, stiffness, damping or frame-rate independence.
## Choose integrator from system properties

- Explicit/semi-implicit Euler, Verlet, RK methods, implicit methods, symplectic schemes and specialised solvers trade stability, accuracy, cost and energy behaviour differently.
- Stiff systems often require smaller explicit steps or implicit/constraint formulations.
- Do not infer integration stability from visual smoothness at one timestep.

## Track energy and invariants

- For conservative fixtures monitor kinetic+potential energy; for damped systems compare expected decay; for momentum-conserving systems monitor momentum where appropriate.
- Numerical damping/growth should be distinguished from authored physical damping.
- Constraint projection can alter energy; quantify when it affects the design.

## Compare step refinement

- Run same initial state at multiple dt/substeps and compare trajectory/state/energy against a finer/reference solution.
- Estimate convergence/error over meaningful duration, not one step.
- Presentation frame rate should be decoupled from solver timestep where possible.

## Tune damping physically or stylistically

- Use damping coefficients/ratios tied to modes/constraints rather than global arbitrary velocity scaling when accuracy matters.
- Stylised damping is allowed but should remain timestep-consistent.
- Check retarget/impulse response for excessive numerical dissipation.

## Integration mechanics

For \( \dot x=v,\; \dot v=a(x,v,t)\), explicit Euler updates \(x_{n+1}=x_n+\Delta t\,v_n\), \(v_{n+1}=v_n+\Delta t\,a_n\); semi-implicit Euler updates velocity before position and often behaves better for mechanical systems. Higher-order Runge–Kutta improves local accuracy but does not magically solve stiffness. Implicit methods trade nonlinear/linear solves for larger stable steps.

For an undamped oscillator, monitor \(E=\tfrac12 m v^2+\tfrac12 k x^2\). A symplectic method may bound energy error while explicit Euler grows it. With physical damping \(c\), compare the simulated decay envelope to the intended damping ratio \(\zeta=c/(2\sqrt{km})\) so numerical loss is not mistaken for material damping.

## Failure modes to catch

- One travel-per-feature ratio called solver stability proof.
- Global per-frame velocity multiply causing frame-rate-dependent damping.
- Energy explosion hidden by clamps.
- Presentation frame rate changing physical trajectory.

## Completion checks

- [ ] Integrator choice is justified by stiffness/accuracy needs.
- [ ] Step-refinement and energy/invariant diagnostics run on representative fixtures.
- [ ] Authored damping separated from numerical artefacts.

## Use each integrator for the update it actually defines

For transparent mechanical probes, keep the update ordering explicit:

- **Explicit Euler:** evaluate the derivative at the old state and advance position/velocity directly. Use it as a baseline because its instability and phase error are easy to expose.
- **Semi-implicit Euler:** update velocity from the old force, then position from the new velocity. The ordering changes oscillator energy behaviour even with identical physical parameters. For the stiffest mode of angular frequency `omega`, its energy error stays bounded while `omega*dt` is below 2 but is already large well before that, so keep `omega*dt` well below 1 where energy must read as conserved; at 2 or above the amplitude grows every step and the run blows up. A damping or drag term read from the old velocity adds its own limit: `c*dt/m` above 1 flips the velocity sign every step and above 2 grows it. In `scripts/integrator_energy_drift.py` the signature is `max_relative_energy_deviation` that grows with the number of steps instead of staying bounded, or a period that drifts from a finer-step run. Correct by choosing that subsystem's step from `scripts/timestep_stability_sweep.py` rather than by hand: give it the stiffest mode as `oscillator` (its `mass`, `stiffness` and `damping`, and a `duration` as long as the shot), `integrator` `semi-implicit`, a halving ladder of `dts` starting at the production step, and `max_rms_error` set to the smallest change the shot can show, then take the largest step that raises no `convergence-error` finding (extend the ladder down if only the finest run is left, since it has nothing to be compared with); where energy must read as conserved, run the same ladder again with `damping` 0 and `max_abs_energy_drift` set to the smallest change the shot can show, because the script counts every loss of energy as drift and a damped probe raises `energy-drift` at every step, and take the largest step that passes both runs. The other corrections are to move a stiff damping or drag term to an implicit update (see the implicit step below) or to give the stiff subsystem its own formulation.
- **Velocity Verlet:** advance position using current velocity/acceleration, re-evaluate acceleration at the new position and finish the velocity update. Velocity-dependent forces require an adapted formulation. Use it for undamped or lightly damped mechanical fixtures where energy should stay bounded: its step limit is the same as semi-implicit Euler's, `omega*dt` below 2 for the stiffest mode, and in the script's undamped oscillator its `max_relative_energy_deviation` is several times smaller than semi-implicit Euler's at the same step. Keep the step fixed for the whole run and start from a consistent state: the first acceleration comes from the initial position and velocity at the same instant (for the staggered leapfrog form, start the velocity half a step ahead with `v0 + a0*dt/2`). Keep damping out of the force and apply it afterwards as the factor `exp(-rate*dt)` on the velocity, so decay per second does not change with the step; `scripts/integrator_energy_drift.py` refuses `velocity_verlet` when `damping` is above 0. Check it with `methods` limited to `velocity_verlet` and `damping` 0: `max_relative_energy_deviation` should stay bounded as `steps` grows. If it grows with the step count, or the period drifts from a finer-step run, choose the step for that subsystem from `scripts/timestep_stability_sweep.py` as for semi-implicit Euler above, with `integrator` `velocity-verlet` and `damping` 0.
- **RK4:** evaluate four derivative stages inside the interval and combine them with the classical 1:2:2:1 weights. It improves local accuracy for smooth derivatives but does not remove stiffness or event discontinuities. To choose its step, run `scripts/integrator_energy_drift.py` with `methods` set to `rk4` at a halving ladder of `dt`, setting `steps` so that `steps` times `dt` is the shot's duration at every rung, and give `scripts/timestep_stability_sweep.py` those runs in its `runs` form (each run's `dt`, with the sampled `time` as `t` and `x` as `value`), because its `oscillator` mode does not accept `rk4`. Take the largest `dt` that raises no `convergence-error` at a `max_rms_error` set to the smallest change the shot can show (extend the ladder down if only the finest run is left), and repeat at the stiffest and the most damped values the shot uses. Its `median_observed_order` should sit near 4 while the derivative is smooth; a clearly lower order means a clamp, contact or other event sits inside the step, so handle it at its boundary (see the event section below).
- **Backward Euler:** solve the derivative at the new state. For a linear damped oscillator this becomes a small linear solve; for nonlinear mechanics it generally requires a converged nonlinear/linear solve and a declared tolerance.

Use `scripts/integrator_energy_drift.py` for full sampled trajectories of these five branches on a damped linear oscillator. It reports energy behaviour and state through time. The oscillator is a diagnostic model, not evidence that the same method will behave identically with contact, fracture or a nonlinear constitutive law.

## Handle events at their actual boundary

A high-order integrator assumes a sufficiently smooth derivative over the step. Contact onset, fracture, clamping, state reset and other discrete events break that assumption. Detect or bracket the event, advance to the event time when necessary, apply the state transition, then continue the remaining interval from the updated state.

Do not let an RK4 stage sample through an unhandled collision and then interpret the smooth-looking result as extra accuracy. Likewise, an implicit solve that converges to the wrong contact branch is not rescued by its nominal stability.

## Know the damping an implicit step adds

Use an implicit update when a material's stiffness forces an explicit step so small that the shot cannot afford it. The price is numerical damping and phase error that grow with the step.

For an undamped oscillator with natural frequency `omega`, backward Euler multiplies the amplitude by `1 / sqrt(1 + (omega*dt)^2)` every step. At `omega*dt = 0.1` that is about 0.5% amplitude loss per step, or roughly 11% per second at 24 steps per second, on top of any authored damping. At `omega*dt = 1` each step keeps about 71% of the amplitude, so a wobble is down to a quarter within four steps. The method is stable, but the material looks stiffer and deader than its parameters say.

To keep the cost visible:

1. run `scripts/integrator_energy_drift.py` with `backward_euler` and `semi_implicit_euler` at the production `dt` on an oscillator matched to the stiffest visible mode;
2. compare the decay with the intended physical damping ratio `zeta = c / (2*sqrt(k*m))`. If the numerical decay already exceeds the authored damping, reduce authored damping, shorten the step for that subsystem, or choose a less dissipative implicit scheme (implicit midpoint or trapezoidal rules conserve the oscillator's energy but can ring at large steps);
3. check the period. Implicit Euler also lengthens the apparent period, which reads as slower, heavier material;
4. state a convergence tolerance for nonlinear implicit solves. An implicit step that stops after one Newton iteration on a stiff nonlinear material is no longer the method its name suggests. Solve the step with Newton iterations: start from the old state (or an explicit prediction), build the residual of the implicit equations and its Jacobian, solve the linear system for the correction and repeat until the residual norm falls below the declared tolerance, which should be small against the smallest displacement the shot can show in one step. Cap the iterations; if the cap is reached without meeting the tolerance, halve the step and retry rather than accepting the result, and log the iterations per step, since a count that climbs marks a step that is too long or a wrong Jacobian. `scripts/integrator_energy_drift.py` solves its `backward_euler` branch in closed form on a linear oscillator, so it shows the damping and phase cost in steps 1 to 3 but cannot check the tolerance in step 4: check that on the real model.

A stiff secondary detail (a tight hair strand, a taut cable) often belongs in a separate subsystem with its own step or constraint formulation, rather than forcing the whole scene onto one implicit setting.
