# Continuum Fem Mpm and Material Models

> **Load when:** FEM, MPM, SPH, projective dynamics, constitutive models, large deformation or continuum material discretisation.
## Choose continuum method by deformation/material

- FEM suits mesh-based solids/shells with constitutive models; MPM handles large deformation/contact/topology changes well; grid/particle hybrids trade cost/robustness.
- Select dimension/model: linear/nonlinear elasticity, hyperelasticity, plasticity, viscoelasticity, incompressibility, anisotropy.
- Mesh/particle resolution must capture desired deformation modes.

## Specify constitutive behaviour

- Use physically coherent parameters such as density, Young/shear/bulk moduli, Poisson ratio, yield/hardening or stylised equivalents.
- Near-incompressibility creates numerical challenges; choose formulation accordingly.
- Material parameters depend on unit scale.

## Manage discretisation/stability

- Element quality, inversion, quadrature, timestep, implicit solve conditioning, grid transfer and boundary conditions affect robustness.
- Monitor energy, volume, constraint/residuals and convergence.
- Use adaptive/refinement only when validation covers transitions.

## Art-direct and validate

- Use boundary/target forces/rest-shape/optimisation to control broad behaviour.
- Compare simple canonical tests (stretch, bend, compression, impact) before the hero scene.
- Distinguish solver failure from intentionally stylised constitutive response.

## Continuum mechanics

Small-strain linear elasticity is inappropriate for many large deformations. Hyperelastic models define strain energy \(\Psi(F)\) from deformation gradient \(F\) and derive stress from it; plastic models additionally evolve a permanent state. Near-incompressible materials require care because naive formulations can lock or become ill-conditioned.

For MPM, particle-to-grid/grid-solve/grid-to-particle transfer is part of the numerical model. PIC is dissipative; FLIP preserves motion but can be noisy; APIC-style affine state reduces dissipation while controlling noise. Resolution, transfer kernel, timestep and constitutive law must be validated together.

## Failure modes to catch

- Material constants with undefined units.
- Near-incompressible linear formulation locking.
- Bad/inverted elements blamed on renderer.
- Hero scene tuned with no canonical material fixtures.

## Completion checks

- [ ] Method/material law matches deformation regime.
- [ ] Discretisation/solver stability monitored.
- [ ] Canonical tests characterise material before production.

## Operationalise SPH as a neighbourhood material solve

For an SPH-style particle fluid or soft continuum, the persistent state is carried by particles rather than a background grid. At minimum keep position, velocity, mass and the material state needed by the chosen pressure/constitutive model.

A practical update is:

1. find neighbours inside the support radius `h` using a spatial search structure;
2. estimate density from neighbour masses and the chosen smoothing kernel;
3. derive pressure or another constraint response from the declared material/incompressibility model;
4. accumulate symmetric pressure, viscosity and external-force contributions;
5. apply a boundary treatment that compensates for missing kernel support near solids;
6. integrate velocity and position with a timestep compatible with wave speed, acceleration and neighbour spacing;
7. inspect density error, clumping, free-surface support and particle penetration before increasing visual detail.

Kernel choice, support radius, particle spacing and boundary sampling are one coupled discretisation. Changing particle count while leaving `h` and material parameters untouched does not preserve the same numerical material. To change resolution, scale `h` with the particle spacing so the neighbour count inside the support stays about the same, recompute particle mass from density and spacing, take the new timestep (step 6) from `scripts/cfl_advection_budget.py` with the new spacing as `cell_size`, the fastest flow speed plus the pressure-wave speed of the equation of state as `max_velocity` and a `target_cfl` well below 1 (0.4 is a common start for SPH), stepping at its `substep_dt`, and repeat step 7 against the coarse run. When density error or clumping appears at fixed resolution, correct in this order: shorten the timestep (a lower `target_cfl` in the same budget), strengthen the pressure response (a stiffer equation of state or more pressure-solve iterations), then raise the neighbour count; a particle passing through a wall needs denser or thicker boundary sampling, not a stronger pressure.

## Build FEM from rest geometry, material law and boundary conditions

For finite-element deformation, define the rest mesh and element type before tuning a modulus. Each element must carry enough information to recover deformation relative to its rest configuration and evaluate the chosen constitutive response.

Operationally:

1. establish rest positions, element connectivity, density and material regions;
2. compute deformation measures from the current element state, using a formulation valid for the expected strain/rotation regime;
3. evaluate stress or strain-energy derivatives from the constitutive law;
4. assemble internal forces and any tangent/system terms required by the chosen explicit or implicit solver;
5. apply external loads, attachments and boundary conditions in consistent units;
6. advance or solve the nodal state, then handle collision/contact with a compatible method;
7. transfer the deformation to the render representation through an explicit embedding or correspondence when the render mesh differs.

Inspect element inversion, aspect/conditioning, volume change and stress concentration. More elements cannot rescue an inappropriate small-strain law for a large-deformation material, and a plausible render shape does not prove the element solve remained valid. Corrections: elements that invert or collapse need remeshing or refinement of the badly shaped ones (long, thin or flat first) before any change to the modulus, together with a formulation that stays valid when an element is pushed through its rest shape, or a shorter step; a near-incompressible material that locks (too stiff, refuses to bend, wrong volume) is changed by formulation, not refinement, with a mixed or reduced-integration element, or a Poisson ratio held below the incompressible limit and declared as an authored rule; a large-deformation material on a small-strain law is moved to a corotated law (large rotation, modest strain) or a hyperelastic law (large strain). Repeat the stretch, bend and compression fixtures after each change.

## Treat MPM particles and grid as different parts of one update

In MPM, material state persists on particles while a background grid provides a temporary place to exchange momentum, apply forces and enforce boundaries. Preserve particle mass, position, velocity and any constitutive history such as deformation gradient or plastic state required by the material model.

A bounded MPM step follows this ownership pattern:

1. clear the background grid and transfer particle mass and momentum to nearby nodes;
2. transfer or reconstruct the additional affine/deformation information required by the chosen PIC, FLIP or APIC-style update;
3. evaluate constitutive stress from particle material state and accumulate its force contribution on the grid;
4. add external forces and enforce grid collisions/boundaries;
5. advance grid velocity;
6. interpolate the updated grid motion back to particles;
7. advect particles and update their deformation/material history;
8. rebuild or discard the temporary grid state for the next step.

PIC-like transfer is more dissipative, FLIP-like transfer preserves more motion and can become noisy, and APIC-style affine state changes the transfer model again. Validate transfer, grid spacing, timestep and constitutive response together. Do not call the transient grid the material identity and do not drop deformation history when plasticity or anisotropy needs it. Choose the transfer from what the event must keep: APIC-style when swirl and energy must survive large deformation (splashing liquid, flowing sand or snow) without FLIP's noise, a mostly FLIP blend with enough PIC to quiet its noise where lively motion matters more than exact energy, PIC-like only where motion should die away. Choose the constitutive law from how the material yields: elastic for rubber or jelly, plastic with a yield limit and hardening for sand, snow and mud. Take the step from `scripts/cfl_advection_budget.py` with the grid spacing as `cell_size`, the fastest particle speed plus the elastic wave speed as `max_velocity` and a `target_cfl` below 1, and step at its `substep_dt`. Before the full run, check the grid's total mass and momentum after the particle-to-grid transfer against the particle totals. If the material breaks into clumps or sprays, refine the grid or add particles per cell before touching the material; if motion dies too fast, move from PIC toward APIC; if particles pass a collider, shorten the step (a lower `target_cfl` in the same budget) or thicken the collider; if a pile will not yield, check that the yield limit and plastic history reach the stress evaluation.

## Keep projective dynamics distinct from PBD

Projective dynamics solves a structured energy-minimisation problem rather than sequentially projecting positions in the classic PBD sense. For supported quadratic or projectable energies, alternate between:

1. a **local step** that projects each element/constraint onto its admissible target state;
2. a **global step** that solves the coupled position system balancing inertia and all projected targets.

When masses, timestep, topology and quadratic weights remain fixed, the global system matrix can often be prefactored and reused, which is a major reason the method is efficient. Contact, topology change, changing constraint structure or strongly nonlinear terms can invalidate that convenience and require a different solve or refactorisation. Validate the solve by its own descent: with the weights and targets fixed, the total energy (inertial term plus every constraint energy) should not rise from one local-global iteration to the next, so log it per iteration together with the largest change in positions, and stop on a stated tolerance on that change rather than an iteration count chosen by eye. Compare the result on a swatch fixture with the same swatch run for many more iterations, and keep the iteration count at which the visible shape and the energy stop moving. A rising energy, or a change in positions that stalls above the tolerance, means a projector and the prefactored global matrix disagree (a changed weight or constraint set with a stale factorisation): refactorise and rerun the fixture.

Use projective dynamics when the available projectors and global coupling match the desired deformable model. Do not describe it as XPBD with a different iteration order: compliance/multiplier state and a local-global energy solve are different mechanisms with different parameter meanings.
