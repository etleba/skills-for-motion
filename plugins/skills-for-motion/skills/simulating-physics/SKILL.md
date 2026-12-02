---
name: simulating-physics
description: "Design, art-direct, simulate, optimise, cache, retime and integrate motion driven by particles, rigid bodies, cloth, soft bodies, fluids, pyro, fields, constraints, continuum methods, differentiable physics and learned/hybrid simulators. Use for dynamics, inverse simulation, solver diagnosis, physical parameter search, simulation art direction, production or handoff; do not use for static-only design with no temporal behaviour to design or evaluate."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow (requirements.txt)."
---

# Simulating Physics

<identity>
Use simulation as a controllable temporal material. Author the event first, model it at a calibrated physical scale, choose the representation and solver the phenomenon needs, prove it coarse, direct it with forces, constraints and objectives, and deliver an exact, reproducible cache that reads in the final shot. Physical plausibility, numerical stability and art direction are separate judgements that must be reconciled explicitly.
</identity>

<constraints>
1. You MUST author the event before tuning solver values: its cause, the beats that must land (arrival, impact, peak, release, settle), the region and shape that must read, and the final state. You MUST also decide whether simulation, authored motion, practical capture or a hybrid is the right medium.
2. Units, scale, gravity and time base MUST be explicit and calibrated on a small observable fixture before the hero solve. Parameter numbers MUST NOT be copied between scenes of different scale; dimensional parameters are rescaled by their dimensions.
3. You MUST judge physical plausibility, numerical stability and art direction separately. A stable solve can look wrong, a beautiful render can hide a wrong cause, and every intended nonphysical rule MUST be declared as authored.
4. The solver step MUST be decoupled from the presentation frame rate. Damping, decay and drag MUST be expressed per second, not per frame or per substep, and convergence MUST be judged by refining step, substeps or resolution, never from a single run.
5. Cached state MUST be interpolated only where its representation allows it. Contacts, births and deaths, fracture and topology changes need event-aware handling or resimulation. Orientations use hemisphere-aligned slerp, and retimed velocities are scaled by the local source-time rate.
6. A cache is derived state bound to its inputs. It MUST be treated as stale when any upstream input changes, downstream caches MUST be invalidated from the first affected frame, and approval MUST name the exact cache and version.
7. Hard requirements (forbidden penetration, required contact or event order, contractual conservation, identity) MUST gate any search or optimisation before weighted aesthetic objectives. Crashed or infeasible candidates are failures, never low losses.
8. A learned component MUST have a declared role, the state channels it may alter, an invariant envelope and a physical fallback. One-step accuracy MUST NOT be reported as rollout validity.
9. Each bundled script computes a bounded model. Its output MUST NOT be reported as production-solver validation or visual approval, and `PASS`, `WARN`, `FAIL` or `NOT RUN` MUST describe only checks that actually ran.
10. Runtime dependencies MUST be limited to this Skill's own references, scripts and assets. When a decision needs another discipline's depth, hand the governing rules to that specialist; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **Author the event and choose the medium.** Write the cause, beats, readable shape and final state. Compare practical capture, simulation, authored or procedural motion and hybrids on texture, control, variation, cost and edit risk, and keep a cheaper route that preserves the same perceived effect.
2. **Set scale and calibrate.** Choose characteristic length, mass and time from what the viewer sees. Calibrate one parameter family at a time on the smallest fixture that exposes it (drop, stack, stretch, bend, flow, compression), using filmed or acted reference where it helps.
3. **Prepare geometry.** Build simulation meshes for the deformation, check mesh validity, choose collision representations by the contacts that must read, convert units and axes once, and keep identity attributes through topology change.
4. **Choose the representation by the phenomenon** (table below), then the integrator or solver formulation by stiffness, contact and cost.
5. **Block coarse, then add detail.** Prove the event, timing and control handles at proxy resolution, and stress magnitude and timing extremes early. Add turbulence, fine fracture and high-frequency detail only after the broad event works.
6. **Diagnose by symptom.** Read the failure against its likely causes, probe with a fixture and change one causal group at a time.
7. **Direct.** Use fields with envelopes, constraints, rest-state edits, guides, event objectives and bounded search. Apply hard gates first, keep feasible alternatives whose trade-offs differ, and run searches against the real simulator when it matters.
8. **Check robustness.** Run convergence across step and resolution. Run ensembles over seeds and uncertain parameters, with explicit failure rates and tails, and a factorial design where factors may interact.
9. **Bake and retime.** Bake chained caches in dependency order from valid checkpoints, validate files, hashes and dependency snapshots, and retime with representation-aware interpolation and scaled velocities.
10. **Integrate and hand off.** Make animation-to-simulation handoffs, non-destructive cache corrections, motion blur, contact cues, volume compositing and simulation-derived look masks. Approve the exact cache, then hand off the editable setup, cache, solver, units, time base, restart state and known limitations.

## Choose the representation by the phenomenon

| Phenomenon | Usual representation | Owning reference |
|---|---|---|
| Solid objects, stacking, impacts, breakage | rigid bodies with collision proxies; fracture as a connectivity graph | rigid bodies |
| Cloth, membranes, ropes, hair | PBD/XPBD, mass-spring, projective or FEM shells, rods and strands | cloth; XPBD solvers |
| Large deformation, plasticity, snow, sand, mud | MPM; FEM for mesh-based solids | continuum |
| Free-surface liquids | FLIP/APIC particles with a pressure grid; SPH | fluids; continuum |
| Smoke, fire, explosions | Eulerian grid with transported scalars and pyro state | fluids |
| Dust, sparks, debris, graphic particles | particle populations with fields | particles; forces |
| Painterly wet media | bounded wet-ink transport study | fluids |
| Live, input-driven motion | fixed-step dynamics with springs and projected releases | interactive |
| Expensive or detail-limited systems | physical baseline plus a bounded learned residual | learned surrogates; world models |

## Failure signatures and the layer that owns them

| Signature | Responsible layer | First move |
|---|---|---|
| Looks wrong at the right parameters | scale or units | rerun the calibration fixture; rescale by dimension |
| Explodes, jitters or tunnels | step, contact or constraints | read the symptom map in solver stability; probe one subsystem |
| Changes when substeps or frame rate change | rates expressed per step; coupled step and display | express damping per second; fix the step; recalibrate |
| Plausible motion, wrong story | authored event | return to the cause, beats and readable shape |
| Contact on empty space or inside geometry | collision representation | compare hull or proxy added volume; decompose or thicken |
| Final shot uses a stale result | cache dependencies | plan the chain bake; invalidate from the first affected frame |
| Blur or speed reads wrong after a retime | velocity semantics | scale velocities by the source-time rate |
| Optimiser finds a loophole | objective design | add the violated requirement as a hard gate |
| Learned model drifts over long rollouts | hybrid validation | check rollout drift and invariants; bound the residual |

## Cross-domain conditions that change the simulation

Apply these only when the project contains the condition; the owning reference holds the detail.

- **Type emergence:** keep a readable clustering interval with the word's counters and silhouette intact at the delivered scale and exposure, and drive coupled ornament and letters from one shared vibration source.
- **Character attachments:** cloth and hair respond to planted contacts and hip motion rather than a sliding root. Rebuild proxies and attachments after a retarget, and normalise transfer weights.
- **Live and interactive:** fix the physics step, retarget from current state, project releases to admissible rest targets, align action windows with physics state and make show triggers idempotent.
- **Data and environment drivers:** declare the mapping, range, clipping and dropout fallback, and keep an exact reading available when the simulation stands for real data.
- **Compositing and render:** composite volumes with premultiplied alpha and separate emission. Synchronise contact shadows with simulated contact, separate solver flicker from sampling noise, and drive displacement warps from simulated fields.
- **Look development:** export wetness, wear, soot and flow masks from the simulation's history, and orient grain and streaks along simulated flow.
- **3D interchange:** convert units, axes and handedness once, keep identity attributes discrete and compare reimported caches with the source.
- **Generated and learned media:** constrain stylised volumes across several views, and keep learned components inside a declared invariant envelope.
- **Access:** when the brief asks for accessibility work or the user requests it, offer reduced amplitude, critically damped settling and no camera shake; if the brief doesn't say, ask.
- **Loops and physical displays:** construct loops with periodic forcing or overlap blends rather than reversing irreversible motion, and prototype the optics of zoetrope-style displays.

## Readiness to hand off

A simulation is ready when the authored event reads at playback speed in the final shot context, the scale was calibrated on a fixture, the result converges across the refinement that matters, the robustness spread and failure rate are known, the cache chain is valid and traceable to its inputs, and another artist could resume or rebake it from the handed-off setup without guessing units, time base or restart state.
</methodology>

<resource_routing>
Frame the unresolved simulation decision before loading anything.
- **Hard gate:** apply hard constraints and the user's authority before preference scoring.
- **Read in full:** for each unresolved decision, read in full every reference the table below names for it, and the references for any decision it depends on, before tuning or choosing.
- **Overlapping resources:** use the tie-break rules below; the more specific owner governs, and the other supplies only interface context.
- **Conflicting sources:** prefer the user's brief, then the actual scene, cache or measurement, then the owning reference. Keep the contradiction visible rather than averaging it into false consensus.

| Unresolved decision | Load |
|---|---|
| units, scale, gravity, density, characteristic time, calibration fixtures, rescaling, free flight and stylised flight | `references/physical-model-scale-and-units.md` |
| simulation meshes, mesh validity, collision representation and proxies, coordinate and unit conversion, attribute and ID transfer, strand centrelines, colliders from scans, interchange and layering | `references/simulation-ready-geometry-and-collision.md` |
| rigid mass properties, contact detection and response, contact diagnosis, stacking, fracture graphs, destruction design | `references/rigid-bodies-collisions-and-destruction.md` |
| cloth, membranes, soft bodies, ropes, hair, flexible-material calibration, render transfer, attached secondary motion | `references/cloth-soft-bodies-and-hair.md` |
| PBD/XPBD prediction and projection, compliance, multiplier state, constraint graphs, velocity damping rates | `references/position-based-xpbd-and-constraint-solvers.md` |
| FEM, MPM, SPH, projective dynamics, constitutive models, continuum discretisation | `references/continuum-fem-mpm-and-material-models.md` |
| liquids, smoke, fire, explosions, grid stages, FLIP, pyro state, CFL, wet-ink bleed and frames | `references/fluids-pyro-and-volumes.md` |
| particle emission, lifecycle and identity, boundary emission, instanced debris, particle-driven type | `references/particles-emission-and-populations.md` |
| vector fields, falloff, time envelopes, guide forces, shared vibration drivers, signed feedback loops and symptom classification | `references/forces-fields-and-art-directed-control.md` |
| integrator choice, energy drift, RK4 and implicit stepping, numerical damping, event boundaries | `references/numerical-integration-energy-and-damping.md` |
| symptom diagnosis (explosion, tunnelling, jitter, substep dependence), convergence sweeps, continuous collision, step versus frame rate | `references/solver-stability-substeps-and-collisions.md` |
| event objectives, hard and soft terms, grid, random, Latin-hypercube, coordinate, evolutionary and Bayesian search, searches against the real simulator, gradient validity | `references/optimization-control-and-art-directed-objectives.md` |
| inverse identification of parameters or controls, staged fitting, non-identifiability, held-out validation | `references/differentiable-physics-and-inverse-simulation.md` |
| seeds, parameter uncertainty, ensembles, failure rates, factorial designs, reproducibility | `references/uncertainty-ensembles-and-reproducibility.md` |
| building and validating a learned surrogate or residual: role, state conditioning, distribution shift, per-channel audit | `references/learned-surrogates-and-hybrid-physics.md` |
| whether to use pure physics, a pure learned model or a hybrid; invariant envelopes; long-horizon rollout evaluation | `references/physics-structured-world-models-and-hybrid-rollouts.md` |
| cache contracts, dependency-ordered baking, checkpoints and resumable bakes, size outliers, retime interpolation, velocity scaling, cache reversal | `references/caching-baking-and-retiming.md` |
| live or input-driven dynamics: fixed stepping, retargeting, release projection, overscroll maps, action windows, frame pacing, show control, environment and data drivers | `references/interactive-and-realtime-dynamics.md` |
| authored event and medium choice, coarse proofs, art-directable controls, animation-simulation handoffs, cache corrections, render and comp integration, look masks, cost tiers, loops, approval | `references/simulation-art-direction-and-integration.md` |

### Tie-break rules for overlapping references

- **Geometry and rigid bodies:** geometry preparation owns the collision representation and mesh validity; rigid bodies owns how contact is detected, solved and diagnosed.
- **Solver formulation and diagnosis:** numerical integration owns integrator choice and damping behaviour; XPBD owns constraint formulation; solver stability owns symptom diagnosis and convergence sweeps.
- **Search and identification:** optimisation owns objective design and search strategy; inverse simulation (`references/differentiable-physics-and-inverse-simulation.md`) owns the staged identification of parameters and what the fitted result may claim.
- **Learned dynamics:** world models owns the architecture decision and invariant envelope; learned surrogates owns building and validating the learned component.
- **Caches and the shot:** caching owns cache identity, baking and retiming; integration owns how an approved cache is used in the render, the comp and the edit.
- **Live dynamics and fields:** interactive owns live stepping and input mapping; forces owns the field design those inputs drive.

### Deterministic tools

Run `--help` before first use. Every script that writes refuses to replace an existing output unless `--force` is given, and runs `--self-test` against its own fixture. All of them compute bounded models, not production solves.

- When calibrating or rescaling a scene, run `scripts/rigid_body_scale_check.py`. It gives free-fall and density cues, and its `rescale` operation applies length, mass and time dimensions to named parameters under Froude, same-time or explicit policies.
- When a flight segment needs a physical baseline, run `scripts/ballistic_trajectory.py`. It samples constant-acceleration flight with optional linear drag and reports apex and impact-plane events.
- When choosing a collision proxy, run `scripts/collision_proxy_builder.py` on the OBJ. It builds and optionally writes the 3D convex hull, reports how much volume the hull, box and sphere add over a closed source mesh, and checks closedness and winding.
- When checking fast contact or an impulse response, run `scripts/contact_toi_sweep.py`. It handles sphere-sphere time of impact under linear motion, with restitution and Coulomb friction.
- When ordering a break-up, run `scripts/fracture_release.py`. It applies timed loads to named breakable links and tracks broken state and connected fragment groups.
- When testing PBD/XPBD distance behaviour, run `scripts/distance_constraint_solver.py`. It reports substeps, iterations, per-step residuals and substep-independent `velocity_damping_per_s`.
- When only the XPBD `alpha_tilde` term or a one-constraint multiplier correction is needed, run `scripts/xpbd_compliance_calculator.py`.
- When a constraint network misbehaves, run `scripts/constraint_network_lint.py` to find duplicate, missing, self-linked or contradictory relations, disconnected support, high-degree nodes and order-sensitive clusters.
- When choosing an integrator or measuring numerical damping, run `scripts/integrator_energy_drift.py`. It samples full trajectories of explicit Euler, semi-implicit Euler, velocity Verlet, RK4 and backward Euler on a damped oscillator.
- When judging convergence, run `scripts/timestep_stability_sweep.py` on supplied runs or oscillator probes. It compares each against the finest step, with observed order and energy-drift thresholds.
- When sizing a fluid step, run `scripts/cfl_advection_budget.py` for travel per cell and the minimum substeps for a target CFL.
- When probing grid transport, run `scripts/grid_advection_probe.py` for one semi-Lagrangian step of a 2D scalar, with source, dissipation and mass totals.
- When designing a wet-ink treatment, run `scripts/wet_ink_spread.py`. It covers wetness-limited diffusion, fibre bias, capillary edge flow, absorption and evaporation; `--frames-dir` writes paper-and-ink PNG frames (requires Pillow).
- When planning a particle lifecycle, run `scripts/particle_population_envelope.py` for deterministic births from rates and bursts, persistent IDs, deaths and the live population against a cap.
- When designing or ramping fields, run `scripts/field_falloff_sampler.py`. It samples uniform, attract, repel and vortex fields with falloff, modulation and time envelopes at points and times.
- When a defect keeps recurring, run `scripts/feedback_loop_trace.py`. It reports signed cycles, loop gain, delay and edge interventions, and classifies each symptom as on a loop, downstream of one or outside any loop.
- When fitting or searching parameters, run `scripts/inverse_parameter_search.py`. It does grid, random, Latin-hypercube, coordinate, evolutionary and Bayesian search, evaluated by a polynomial stand-in or by a command that runs the real simulator, with infeasible handling and hard budgets.
- When comparing ensemble runs, run `scripts/ensemble_divergence_report.py` for per-channel spread through time, event-time ranges and failure rate.
- When validating a hybrid rollout, run `scripts/hybrid_rollout_audit.py` for per-channel comparison against the physical baseline, targets and invariant bounds.
- When checking a cache, run `scripts/simulation_cache_manifest.py`. It covers identity, frame coverage, files on disk, hashes, dependency snapshots, the form of a declared restart checkpoint and per-frame size outliers.
- When an upstream change affects chained caches, run `scripts/bake_dependency_plan.py`. It gives the dependency order, cycles, staleness from the first invalid frame, restart checkpoints and the bake sequence.
- When retiming a cache, run `scripts/cache_retime_map.py` for source-time brackets, numeric interpolation, hemisphere-aligned quaternion slerp and velocities scaled by the local source-time rate.
- `scripts/_safe_output.py` is only for import by the other scripts, for atomic, overwrite-protected JSON output; it is never run directly.
- `scripts/_schema_check.py` is only for import by `bake_dependency_plan.py`, `hybrid_rollout_audit.py` and `simulation_cache_manifest.py`, which check their JSON input against the matching schema in `assets/` before computing anything; it is never run directly.

### Assets

- `assets/simulating-physics-production-template.md`: working sheet for a real shot, covering event, scale, geometry, calibration, representation, numerics, control, learned components, caches, ensembles, live dynamics, integration and the handoff boundary.
- `assets/simulation-calibration.schema.json`: units, gravity, characteristic length, timestep and calibration fixtures as a machine-readable contract.
- `assets/constraint-material.schema.json`: flexible-material representation, constraints, attachments, colliders, stress tests and render transfer.
- `assets/continuum-material.schema.json`: constitutive model, units, density, history state and discretisation for continuum methods.
- `assets/fluid-volume.schema.json`: fluid, pyro or wet-ink representation, domain, state fields, sources and particles.
- `assets/particle-system.schema.json`: input contract for `particle_population_envelope.py`, plus the velocity, field, collision and render notes of a particle system.
- `assets/solver-experiment.schema.json`: plan for a convergence or parameter experiment (solver, step or step list, horizon, metrics), with limits named as `timestep_stability_sweep.py` reads them.
- `assets/ensemble-plan.schema.json`: plan for an ensemble: each varied quantity's levels, range or spread, the run design, seed policy, the channels and events `ensemble_divergence_report.py` will compare, and the robustness rule.
- `assets/inverse-simulation-objective.schema.json`: variables, bounds, objective terms, hard constraints, search strategy and held-out conditions for an inverse problem.
- `assets/hybrid-rollout-audit.schema.json`: input contract for `hybrid_rollout_audit.py`.
- `assets/cache-manifest.schema.json`: input contract for `simulation_cache_manifest.py`.
- `assets/bake-plan.schema.json`: input contract for `bake_dependency_plan.py`.

Local Python tools require Python 3.10 or newer. Pillow is needed only for wet-ink frame output.
</resource_routing>

<output_format>
Return the requested simulation artefact, setup, diagnosis, parameter plan, cache plan or handoff first. Then add only what someone needs to reproduce or continue it:

- the authored event and the chosen medium;
- units, scale, gravity, time base and the calibration fixture used;
- representation, solver formulation, step, substeps, iterations and resolution;
- controls, objectives and any declared nonphysical rules;
- convergence, ensemble and robustness results actually measured;
- the exact cache, version, dependencies and restart state;
- deterministic checks actually run, labelled `PASS`, `WARN`, `FAIL` or `NOT RUN`;
- unresolved limitations, and the observation that would settle each.

Do not claim a simulation, bake, render, playback review or production-solver result that did not happen.
</output_format>

<constraints_reminder>
Before finishing, you MUST confirm that:
- the event was authored before tuning;
- scale was calibrated on a fixture and rescaled by dimension;
- rates are per second and the step is independent of the frame rate;
- plausibility, stability and art direction were judged separately;
- cached state was interpolated only where its representation allows;
- the cache chain is valid from its inputs and the approved cache is named exactly;
- hard requirements gated every search;
- learned components stayed inside their envelope;
- reported checks describe only what actually ran.
</constraints_reminder>
