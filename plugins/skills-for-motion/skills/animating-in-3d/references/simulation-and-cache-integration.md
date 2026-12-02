# Simulation and Cache Integration

> **Load when:** a 3D scene consumes or produces particles, rigid bodies, cloth, soft bodies, fluids, volumes, constraint solves, learned dynamics or simulation caches.

This workflow owns the **3D-side interface** to simulation. It does not duplicate a solver manual. Its job is to make scene scale, geometry, identity, caches, render sampling and authored controls compatible with the simulated state.

## Establish physical scale before tuning

Declare world units and the characteristic size of the event before changing solver parameters. A gravity value, collision margin, cloth thickness, viscosity or stiffness only has useful meaning relative to scale and time. For an authored jump or throw, compute the free-flight arc from take-off position and velocity under the declared gravity (and drag, if assumed), place take-off, apex, impact and recovery on it, and compare the visible trajectory and timing with that arc.

Build a small representative calibration case before the full shot:

- drop or impact for rigid/contact behaviour;
- bend or stretch for flexible material;
- strand or swatch for hair/cloth;
- source-and-obstacle test for fluid or smoke;
- contact pair for collision thickness and friction.

Keep the render representation separate from the collision/simulation representation where that improves stability. A detailed render mesh may need a simpler watertight collision proxy; a volume render may be driven by a lower-resolution solve.

## Preserve event and object identity

Particles, fragments, constraint points and simulated bodies need stable identity whenever later animation, shading, comp or retiming refers to them. Record births, deaths, fracture events and topology-changing boundaries explicitly rather than treating every frame as corresponding geometry.

For particles, distinguish lifecycle state from storage slots. Recycling an array index must not silently change the semantic identity of a tracked hero particle or instance. Build the birth and death schedule from bursts, rates and lifetimes, derive the live count over time from it (births so far minus deaths so far), and choose velocity and appearance distributions that make the visible event read.

For fracture, define the intact structure, connectivity, release condition and the state that persists after breakage. Do not let pre-overlapping fragments or stored constraint error create an unintended explosive first frame.

## Integrate forces and constraints in scene space

Make the coordinate frame of every force, field, collider and constraint explicit. A radial falloff in world space, a wind field attached to an object and a local-space procedural deformation are different systems even when their numeric vectors look similar.

When several fields combine, inspect the resultant rather than each field in isolation. Ramp field influence through the intended event and protect authored contacts or landmarks when those are more important than unconstrained physical response.

Constraint solvers also expose scene-design choices. Identify fixed/support nodes, equality versus unilateral constraints, connectivity and high-degree conflict regions. If changing timestep or solver iterations changes the perceived material, determine whether the representation uses compliance or another time-scaled material model before compensating by eye. A position-based solver predicts positions, projects each constraint in turn and updates velocity from the corrected positions: order constraints from the supports outward, and raise iterations only where the connected system still stretches.

## Treat numerical behaviour as part of the 3D result

A solver method changes phase, energy, damping and contact behaviour. 3D does not need to reimplement every integrator locally, but it must preserve the solver's state and sample it correctly.

- Explicit schemes need sufficiently small steps for the active stiffness and speed.
- Semi-implicit/symplectic or Verlet-family updates can improve some energy behaviour but are not interchangeable with implicit integration.
- Implicit solves may trade stability for numerical damping or phase change. Switch to an implicit step when the stiffness would need an explicit step far smaller than the substep budget allows; set its convergence tolerance against the visible error, and compare with a small-step explicit reference for lost bounce and phase lag.
- Continuous collision or time-of-impact handling matters when fast/thin geometry can cross between endpoint samples.

Before accepting a cache, compare smaller timesteps, more substeps or solver iterations on the representative failure case. Look at event timing, penetration, residual, phase and visible shape, not only whether the solver completed.

## Cache from a known state

A simulation cache is derived state. Record the inputs that invalidate it: source geometry/topology, collision proxies, initial state, forces, solver parameters, frame/time range and dependencies.

Bake in dependency order from a known initial or checkpoint state. Validate that every required frame/sample exists and that restart/checkpoint state contains enough information for the solver to continue correctly.

Do not use file existence as proof that a cache is current. If an upstream dependency changes, invalidate or rebuild the affected downstream cache rather than silently mixing versions.

## Retime caches without inventing correspondence

Define source time as a function of output time. Before interpolating cached state, decide what can legitimately correspond between samples:

- fixed-topology vertices may interpolate when the deformation model supports it;
- rigid transforms can interpolate with suitable position/orientation rules;
- particles may require persistent IDs and birth/death handling;
- contacts, fracture and topology changes often need event-aware treatment or resimulation;
- sparse volume caches need a representation-specific interpolation policy.

Update velocity and motion-blur semantics after retiming. Slowing position samples without changing velocity data can produce physically contradictory blur. When required source time lies outside the cache, hold, extrapolate, rebuild or fail explicitly according to the actual motion requirement.

## Art-direct simulation through bounded controls

Translate the desired visible event into controls the simulation can own: release time, target region, impact time, deformation amount, population peak, source intensity, field strength or contact constraint. Separate hard event requirements from softer shape/style preferences. When particles or fluid form or dissolve a word, make a readable cluster held long enough to read, and a stable final state, hard requirements, and test the motion against the actual word outline at delivered size and shutter. When sound drives the event (a vibration pattern shaping particles into ornament, then letters), feed the audio features in as source intensity or field strength, and set the moment the pattern gives way to readable letters as a hard requirement.

Explore bounded controls with the search method suited to cost and smoothness. A grid or random/LHS sample is useful for low-dimensional exploration; coordinate search, surrogate-guided search, evolutionary methods or gradients have different assumptions. Preserve feasible alternatives when several objectives conflict instead of reducing every decision to one scalar score. A Latin-hypercube sample splits each parameter range into as many equal strata as there are runs and takes one value from each, so a small budget covers every range; read the results by that design, without dropping runs or resampling one parameter alone. Choose among the search methods by parameter count, cost and smoothness as `differentiable-rendering-and-inverse-graphics.md` ("Choose the search route from the objective surface") sets out.

For learned or hybrid dynamics, state exactly what the learned component may alter: residual force, detail, surrogate response, state estimate or controller. Compare multi-step rollout against the physical baseline or target, test perturbations and fall back when the state leaves the supported operating region.

## Render simulated motion correctly

Simulation state may need subframe evaluation for shuttered rendering. Do not interpolate incompatible topology merely because the renderer requests another time sample. Where only frame caches exist, decide whether transform interpolation, deformation interpolation, nearest-state sampling or resimulation is valid for that representation.

Coordinate render geometry, velocities, motion vectors, volumes and caches so they refer to the same retimed state. Inspect disocclusions, fast contacts, thin geometry and topology-changing events in the final rendered sequence.

## Completion checks

- [ ] Scene units and simulation scale are explicit.
- [ ] Collision/render representations and identity assumptions are deliberate.
- [ ] Cache dependencies, restart state and required frame coverage are known.
- [ ] Retime policy preserves valid correspondence and velocity/blur meaning.
- [ ] Solver/search/learned-system limitations are reflected in the 3D result rather than hidden by rendering.

## Preserve the solver representation at the 3D boundary

Different simulation families expose different state to the scene. Do not reduce every cache to positions plus a frame number.

- **Eulerian grid flow:** preserve grid transform, cell size, active bounds, scalar/vector field meaning, boundary conditions and the source/obstacle relationship. Resampling a density or velocity grid is a physical as well as visual change when downstream advection or relighting consumes it.
- **FLIP-style liquid:** distinguish persistent particles from the transient pressure/projection grid. Preserve particle position and velocity when retiming or meshing depends on them, and treat reseeding as an identity change rather than pretending particle indices remain stable.
- **Smoke/fire volumes:** retain density plus the temperature, fuel, emission or velocity fields that the requested render or continuation actually consumes. A beauty volume alone cannot restart or meaningfully redirect the event.
- **SPH:** record particle mass/volume assumptions, support radius and boundary representation when resolution changes. A denser point cache with the old kernel scale is not the same material state.
- **FEM:** preserve element connectivity, rest configuration, material region/constitutive assignment, boundary conditions and nodal state needed for the requested edit. Transfer nodal deformation to the render mesh through an explicit cage/embedding rather than assuming matching vertex numbers.
- **MPM:** retain material-particle state needed by the constitutive update, including deformation/history state where required. The background grid is a solve workspace, not usually the persistent material identity.
- **Projective dynamics:** preserve mesh/constraint topology, rest targets and the local/global formulation assumptions when a retake must remain editable. A position-only cache is sufficient only when no later solve or parameter change is required.

For every representation, decide separately what must survive for **rendering**, **retiming**, **restart**, **collision**, **art direction** and **interchange**. Those consumers often require different subsets of the solver state.
