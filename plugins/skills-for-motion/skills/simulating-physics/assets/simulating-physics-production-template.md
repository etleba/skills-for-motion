# Simulation & Dynamics Workbench

Use this sheet to keep the physical model, numerical model, art direction and cache state compatible. Omit sections that do not affect the job.

## Authored event

- Shot / system:
- Cause of the event:
- Required event order:
- Required arrival / impact / release / settle times:
- Broad shape or trajectory that must read:
- Hard physical or graphic invariants:
- Intentional nonphysical behaviour:

## Units, time and scale

- World length unit:
- Mass unit:
- Time unit / frame rate:
- Gravity / acceleration convention:
- Characteristic object/domain size:
- Smallest collision / cell / particle / element scale:
- Solver timestep / substeps / iterations:
- Presentation sampling versus solver sampling:

## State and representation

- Persistent state variables:
- Derived / temporary solver state:
- Coordinate space for state and forces:
- Static / kinematic / dynamic ownership:
- Stable body / particle / constraint IDs:
- Topology or birth/death events:
- Render representation:
- Collision representation:
- State needed for restart:

## Initial and boundary conditions

- Initial positions / velocities / material state:
- Fixed / driven / attached regions:
- Domain boundary conditions:
- Colliders and thickness:
- Contact / friction / restitution assumptions:
- Sources / sinks / emitters:
- External fields / controls:
- Random seed / stochastic inputs:

## Geometry and collision preparation

- Actions and contacts the asset must survive:
- Simulation mesh resolution / topology source:
- Mesh validity issues found and repaired:
- Collision representation per part (primitive / hull / decomposition / mesh / SDF):
- Hull or proxy added-volume ratio where contact matters:
- Collision thickness versus travel per substep:
- Unit / axis / handedness conversion at the boundary:
- Identity attributes carried through fracture or remesh:

## Calibration fixture

- Small representative test:
- Observable being matched:
- Parameter family under test:
- Known or authored target:
- Failure signature:
- Scale/resolution variants to compare:

## Particles, fields and rigid bodies

- Emission rate segments / bursts:
- Lifetime / recycling policy:
- Particle identity requirement:
- Initial velocity distribution:
- Force-field types, space and falloff:
- Shared modulation / vibration signal:
- Rigid mass / centre of mass / inertia:
- Collision detection / CCD route:
- Fracture connectivity / release rule:

## Flexible and continuum material

- Representation: PBD / XPBD / FEM / MPM / SPH / projective / other
- Rest configuration:
- Stretch / bend / shear / volume controls:
- Constitutive model and units:
- Compliance / multiplier lifetime if XPBD:
- Element / particle / grid resolution:
- Attachment / support conditions:
- Self-collision / boundary handling:
- Render-transfer method:
- Stress fixtures:

## Fluid, pyro and wet-media state

- Representation: Eulerian / FLIP / SPH / shallow / painterly / other
- Grid / particle spacing:
- Velocity and transported fields:
- Pressure / incompressibility treatment:
- Sources / fuel / temperature / density:
- Dissipation / viscosity / turbulence:
- Surface reconstruction or volume shading boundary:

## Numerical behaviour

- Integrator / solver formulation:
- Convergence criterion:
- Energy / momentum / volume / density invariant to inspect:
- CFL / wave / travel-per-step limit:
- Continuous-collision or event boundary:
- Parameter perturbations:
- Fine-step / fine-resolution reference:
- Acceptable numerical error for the shot:

## Art-directed control and inverse search

- Controls allowed to change:
- Hard event constraints:
- Soft objective terms:
- Bounds / priors / regularisation:
- Search route and evaluation budget:
- Feasibility failures:
- Useful alternative candidates to retain:
- Held-out time / condition for validation:

## Learned / hybrid dynamics

- Physical baseline:
- Learned component role:
- State channels it may alter:
- Invariant envelope:
- Supported parameter/domain range:
- Perturbation / long-horizon checks:
- Fallback route:

## Cache, restart and retime

- Cache ID / solver / version:
- Dependency snapshot:
- Per-frame or container layout:
- Frame / time coverage:
- Restart checkpoint and required hidden state:
- Cache invalidators:
- Source-time function for retime:
- Interpolation ownership by state type:
- Velocity / motion-blur change after retime:
- Condition requiring resimulation:
- Upstream caches this cache reads:
- First invalid frame after an upstream change / restart checkpoint used:
- Bake order for the chain:

## Ensemble / robustness

- Variables / seeds varied:
- Distribution or stratification:
- Aligned observation times:
- Channels / event times compared:
- Failure definition:
- Tail / worst acceptable case:
- Robust control region:
- Selected production state:

## Live / interactive dynamics

- Fixed physics step / step clamp per display frame:
- Inputs or drivers and their mapping, range and dropout fallback:
- Release projection convention and rest-target rule:
- Overscroll map (bounded rational / power) and parameters:
- Action windows in physics steps (startup / active / recovery):
- Show cues, authoritative clock, retrigger behaviour, safe reset:
- Reduced-motion treatment:

## Shot integration

- Animation-to-simulation handoffs and the continuity each keeps:
- Non-destructive cache corrections (region, frames, camera scope):
- Motion-blur source (velocity attribute / subframes) and time base:
- Contact cues synchronised with simulated contact:
- Volume / particle alpha convention and holdouts:
- Simulation-derived look masks exported:
- Order of operations where it changes the result:

## Final simulation boundary

List the editable scene/state, exact selected cache or parameters, required solver/backend, restart information and unresolved simulation limitations needed to continue the work. Leave out anything the next artist or a rebake does not need (review notes, sign-off messages, abandoned versions) unless a simulation operation reads it directly.
