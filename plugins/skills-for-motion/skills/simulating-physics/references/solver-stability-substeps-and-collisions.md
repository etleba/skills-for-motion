# Solver Stability Substeps and Collisions

> **Load when:** diagnosing exploding simulations, tunnelling, jitter, penetration, unstable constraints, timestep sensitivity or solver iteration issues

## Tie timestep to dynamics and geometry

- Estimate fastest velocities, smallest collision/element scales, stiffness/frequency and wave/CFL constraints relevant to the solver.
- Substeps reduce integration distance per solve but do not automatically fix poor collision models or ill-conditioned constraints.
- Use adaptive substepping only with deterministic bounds/termination when reproducibility matters.

## Test collision robustness

- Use continuous collision detection/TOI for fast thin interactions when discrete detection can tunnel.
- Check resting contacts, stacks, grazing contacts, high-speed impacts and moving colliders.
- Separate broadphase misses, narrowphase geometry failure, solver penetration and friction instability.

## Stress solver parameters

- Vary dt, iterations, compliance/tolerances and contact settings around production values.
- Look for divergence, jitter, penetration, energy growth and topology/constraint failure.
- Keep warnings rather than silently clamping impossible scenes.

## Use reproducible fixtures

- Small deterministic scenes expose mechanics better than full hero scene.
- Then validate full production with actual caches/geometry.
- Record hardware/solver nondeterminism where parallel ordering changes results.

## Stability experiments

A useful convergence sweep runs the identical initial state and controls at \(\Delta t,\Delta t/2,\Delta t/4,\dots\), samples each result onto common observation times, and computes state/trajectory error against a fine/reference solution. Report error and qualitative failure modes rather than a single "stable" boolean. Repeat the ladder for one other setting at a time, with the rest held at their finest: solver iterations (doubling per rung) and, where the model has a grid or particle spacing, cell size or spacing (halving per rung). Record at each rung the time of a peak or contact, total energy, the constraint residual and the penetration depth, whichever the shot depends on. Give the measured runs to `scripts/timestep_stability_sweep.py` as `runs` (`dt`, `samples` of `t` and `value`, and `energy_drift` where the system should conserve energy) with `max_rms_error`, and `max_abs_energy_drift` for those runs, set to the smallest change the shot can show; it takes the smallest `dt` as the reference and reports `rms_vs_finest`, `observed_orders` and any `convergence-error` or `energy-drift` finding. For an iteration or resolution ladder, give the runs in order at one `dt` with the reference last; no order is computed then. If the error stops falling above the limit, the cause is not that setting: look at scale, per-step rates and conflicting constraints. If the error is small but the motion changes character (settles sooner, bounces lower), a rate depends on the step: express it per second and recalibrate.

For fast collision, continuous methods solve or bound the time of impact over the interval rather than only testing overlap at endpoints. Discrete collision can tunnel even when the integrator itself is stable. Keep collision tolerances, minimum feature size and maximum relative velocity in the same unit system.

## Failure modes to catch

- More substeps used as universal repair.
- Discrete collision tunneling at high speed.
- Increasing constraint iterations indefinitely to hide bad scale.
- Tiny deterministic fixture passes while production collision geometry differs.

## Completion checks

- [ ] Timestep/substeps tied to dynamic/feature scales.
- [ ] Fast/resting collision fixtures tested.
- [ ] Parameter perturbation does not reveal fragile instability.

## Read the symptom before changing settings

| Symptom | Likely cause | First probe | Repair direction |
|---|---|---|---|
| Energy grows until the sim explodes | explicit step too large for the stiffest mode; positive feedback between a guide and the response | `integrator_energy_drift.py` at the production step on the stiffest mode; trace the guide with `feedback_loop_trace.py` | shorten the step for that subsystem, use a semi-implicit or implicit update, bound the guide gain |
| Results change when substeps change | damping or forces applied per substep rather than per second; constraint stiffness without compliance | compare one fixture at 1, 2 and 4 substeps | express damping as a rate; use XPBD compliance; recalibrate |
| Fast objects tunnel | travel per substep exceeds collider thickness; discrete detection | `contact_toi_sweep.py` or travel-per-thickness check | continuous detection, thicker proxy, more substeps only for the fast object |
| Jitter at rest | too few iterations for the coupling depth; sleep threshold below solver noise; conflicting constraints | run the resting configuration alone and log residuals | raise iterations, warm-start, remove conflicts with `constraint_network_lint.py` |
| Fluid gains or loses volume | dissipative advection; pressure solve not converged; particle loss at boundaries | `grid_advection_probe.py`, `cfl_advection_budget.py`; track mass per frame | lower travel per cell, tighten the pressure tolerance, fix boundary sampling |
| Different machines give different results | parallel reduction order, GPU nondeterminism, unseeded randomness | run the same scene twice on one machine, then across machines | pin seeds and thread counts where the solver allows; ship the exact cache rather than resimulating downstream |
| Looks right at preview resolution, wrong at full | resolution-dependent parameters (viscosity, vorticity, constraint stiffness) not rescaled | run the calibration fixture at both resolutions | recalibrate per resolution or use resolution-independent formulations |

Use the table to choose the first probe, not to skip it. Several symptoms often share one cause: a scale error, for example, produces tunnelling, jitter and wrong damping at once. Fix the cause and recheck every symptom.

## Separate frame rate, solver step and presentation

The simulation step, the cache sample rate and the delivery frame rate are three different clocks. Keep solver time in seconds, choose substeps from the dynamics, and sample caches at the delivery rate or finer. When delivery changes from 24 to 60 frames per second, resample or rebake. Do not change the solver's physical step to match. For interactive and realtime use, the step must be fixed and decoupled from the display rate; the interactive-dynamics reference covers the accumulator pattern.
