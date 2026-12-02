# Position Based Xpbd and Constraint Solvers

> **Load when:** PBD/XPBD constraints, compliance, iteration/substep behaviour, constraint graphs or relation-based art direction.
## Understand constraint projection

- PBD iteratively projects positional constraints; XPBD introduces compliance/Lagrange multiplier state to improve stiffness control across timestep/iterations.
- Define constraint functions, gradients, masses/inverse masses and compliance with coherent units.
- Iteration count still affects convergence/coupling.

## Build constraint systems

- Distance/stretch, bend, volume, attachment, collision/contact, shape matching and custom constraints should have clear ownership/order/grouping.
- Use warm starting/multiplier state where the formulation supports it.
- Handle fixed/kinematic particles explicitly.

## Tune dt/iterations/compliance

- Test same material across timestep/iteration settings.
- Do not present compliance as a magic aesthetic parameter without scale.
- Check constraint violation and energy/momentum side effects.

## Use for art-directed simulation

- Targets/attachments/shape constraints give useful controllability.
- Blend physical and guide constraints with explicit relative compliance.
- Validate contacts/extremes, not just a hanging rest state.

## XPBD mechanics

For constraint \(C(x)=0\), XPBD introduces compliance \(\alpha\) and a persistent multiplier. A common update uses \(\tilde\alpha=\alpha/\Delta t^2\) and

\[
\Delta\lambda=\frac{-C(x)-\tilde\alpha\lambda}{\sum_i w_i\|\nabla_iC\|^2+\tilde\alpha},
\qquad
\Delta x_i=w_i\nabla_iC\,\Delta\lambda.
\]

This makes compliance more interpretable across timesteps than classic PBD stiffness, but convergence still depends on constraint coupling, ordering and iteration count. Preserve multiplier state according to the formulation and reset it deliberately when topology/constraint identity changes.

## Failure modes to catch

- Raw PBD stiffness expected timestep-independent.
- Compliance copied without unit/scale context.
- Constraint order hides poor convergence.
- All particles constrained so heavily simulation has no natural response.

## Completion checks

- [ ] Constraint equations/compliance/units understood.
- [ ] Material behaviour tested across dt/iterations.
- [ ] Constraint error/contact stress cases measured.

## Run a complete distance-constraint step, not only the coefficient

For a bounded PBD/XPBD solve, keep prediction, projection and velocity reconstruction separate:

1. advance unconstrained velocity from external acceleration;
2. predict positions for the substep;
3. iterate the constraint set on those predicted positions;
4. for each distance constraint, evaluate `C = |x_b - x_a| - rest_length` and its normalised gradients;
5. apply inverse-mass-weighted corrections;
6. after the iterations, reconstruct velocities from corrected versus pre-substep positions;
7. repeat for the requested substeps and inspect residual constraint error through time.

Classic PBD applies a direct projection scaled by an authored stiffness/projection factor. XPBD instead uses the time-scaled compliance term `alpha_tilde = compliance / dt^2` and accumulated multiplier state in the correction. Reset or preserve that multiplier according to the formulation and the lifetime of the constraint identity. In the small-step form the multiplier starts at zero in every substep and accumulates only over that substep's iterations, which is what `scripts/distance_constraint_solver.py` does unless `carry_lambda_across_substeps` is set; carried across substeps, the multiplier keeps growing under a steady load and the stretch grows with it instead of settling. Set compliance once from the calibrated material (the inverse of its stiffness, length per force) and let `alpha_tilde` follow the substep length: `dt` in the formula is the substep, and `scripts/xpbd_compliance_calculator.py` gives `alpha_tilde` from `compliance` and that `dt`. Check that the material does not move with the step by hanging a known mass from a pinned particle on one XPBD constraint, with `velocity_damping_per_s` set so it settles: the final `max_constraint_error` should equal the compliance times mass times gravity at every `substeps` and `iterations` setting, whereas a PBD `stiffness` constraint gives an extension that changes with `substeps`.

Use `scripts/distance_constraint_solver.py` for a bounded network of pairwise distance constraints with inverse masses, external acceleration, PBD or XPBD mode, substeps, iterations and per-step residuals. It includes a remembered constraint direction for the degenerate case where a stretched pair predicts onto the same point. It does not implement bend/volume/contact constraints or replace a production cloth/soft-body solver. When the per-step `max_constraint_error` stays high, or changes when the constraints are listed in a different order (the output's `constraint_order` shows the order used), correct in this order: add substeps first, since a smaller step usually buys more accuracy than the same effort spent on iterations, and XPBD's compliance, rescaled to `alpha_tilde` at each step, keeps the material the same when the step changes; then add iterations; then reorder the constraints so influence travels from pinned or high-mass particles outward. A residual that stays above zero after all three marks conflicting relations, which the graph inspection below finds.

Damp velocity with a rate, not a per-substep factor. A velocity multiplier applied once per substep makes damping depend on the substep count: doubling substeps for stability silently makes the material more damped. Give the solver `velocity_damping_per_s`; it applies `exp(-rate*h)` per substep, so decay over a frame is identical for any substep count. The legacy `velocity_damping` per-substep multiplier still works but returns a warning with the effective rate it implies at the current step. Check production solvers for the same trap, since many expose damping as a per-iteration or per-substep fraction.

Use `scripts/xpbd_compliance_calculator.py` when you need only the `alpha_tilde` coefficient or a one-constraint XPBD multiplier correction. Do not divide compliance by iteration count and call the result a universal material stiffness; coupled constraint convergence depends on the graph and solve order.

## Inspect the relation graph before retuning material values

Use `scripts/constraint_network_lint.py` to detect duplicate constraint IDs, missing endpoints, invalid self-links, contradictory targets for the same relation, disconnected components, high-degree nodes and declared order conflicts. Hyperedges are allowed when the relation genuinely connects more than two nodes.

A cycle is not automatically a defect: rings, closed cloth and structural loops are valid. The useful question is whether the coupled relations are consistent and whether the solver ordering/convergence makes the intended material achievable.

When a constraint network will not converge or behaves differently when constraint order changes, shrink the problem before retuning materials:

1. use the lint's components and order-sensitive clusters to locate the region involved;
2. extract the smallest subgraph that still shows the failure: often one high-degree node, one pinned attachment fighting a stretch chain, or two contradictory targets;
3. run that subgraph alone in `scripts/distance_constraint_solver.py` and watch the per-step residuals for that relation;
4. change one thing: order, iteration count, compliance of one constraint, or removal of a duplicate;
5. put the fixed subgraph back and confirm the full system's residuals improve.

Material values tuned to compensate for a structural conflict will break again when the mesh, step or scale changes. Shrinking the graph is the right first move when the failure depends on order or sits in one region. If the lint is clean and the whole mesh is simply too soft or too stretchy, there is no conflict to find: raise substeps or iterations or lower compliance globally, and verify on the calibration fixture. If a long chain between pinned ends or a high-degree hub still needs ever more iterations after reordering, a formulation that solves the coupled system together (projective dynamics or FEM, in `references/continuum-fem-mpm-and-material-models.md`) is the alternative to adding iterations.
