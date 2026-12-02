# Fluids Pyro and Volumes

> **Load when:** simulating liquids, smoke, fire, explosions, gaseous volumes, oceans, viscosity, surface tension or volumetric advection

## Choose solver/discretisation by effect

- Eulerian grids suit smoke/fire/liquid level sets; SPH/particle methods suit free-surface/Lagrangian behaviour; FLIP/APIC/hybrid methods balance dissipation/noise; specialised shallow/height fields suit constrained cases.
- Resolution, timestep/CFL, viscosity, buoyancy, vorticity, combustion/source terms and boundary conditions define behaviour.
- Use 2D/2.5D/procedural alternatives when full simulation is unnecessary. Use a 2D or 2.5D (single slice or height-field) solve when the camera sees the flow from a fixed side-on or top-down view and its depth never reads, such as a pour seen in profile or a flat smoke column; use a procedural or noise-driven volume for background elements that need control more than physical response and do not react to other objects; keep full 3D when the flow wraps an obstacle or the camera moves through it. Prove the cheaper route in the composite first, and keep the simulation only if the cheaper one fails a beat the event needs.

## Maintain scale and conservation intuition

- Cell/particle spacing relative to feature size controls resolvable detail.
- Track mass/volume drift where it matters.
- Numerical dissipation can erase vortices; aggressive confinement can create synthetic turbulence.

## Art-direct sources/fields

- Shape emitters, velocities, temperature/fuel, sinks, guiding fields and obstacles around the intended event.
- Keep causality between source motion and fluid response.
- Use sparse/adaptive domains for performance when supported.

## Render volumes coherently

- Density/temperature/emission, scattering/absorption, shadow step and temporal sampling affect perceived simulation.
- Check temporal noise/flicker/denoise.
- Cache version includes source/obstacle/solver dependencies.

## Fluid stability and resolution

For advection with characteristic speed \(u\) and grid spacing \(\Delta x\), CFL-like reasoning compares \(u\Delta t/\Delta x\) to the method's stable/accurate regime. Semi-Lagrangian schemes are often unconditionally stable in a narrow numerical sense but can become overly dissipative; "stable" does not mean accurate or visually correct.

Track mass/volume and feature scale across resolution. A higher-resolution grid changes the resolved turbulence and may require retuning source/viscosity/confinement, so convergence should be judged on important macroscopic behaviour rather than exact small-scale vortices alone.

## Failure modes to catch

- Grid too coarse for intended thin feature.
- CFL violation causing unstable advection.
- Vorticity confinement overused to create arbitrary swirls.
- Beautiful volume render hiding mass/source causality failure.

## Completion checks

- [ ] Discretisation/resolution/time scale explicit.
- [ ] Mass/feature/CFL behaviour inspected.
- [ ] Render settings preserve temporal simulation read.

## Evolve an Eulerian grid by explicit state stages

For grid smoke, fire or liquid, name the fields before tuning them. Typical state includes velocity plus one or more transported scalars such as density, temperature, fuel, level set or colour. Treat sources, transport and constraints as separate stages so a visually wrong result can be traced to the operation that produced it.

A practical incompressible-grid step is:

1. add sources and authored forces over the current interval;
2. advect velocity and transported scalars through the velocity field;
3. apply viscosity or other diffusion when the model requires it;
4. enforce solid and domain boundary conditions;
5. solve the pressure projection needed to remove inadmissible divergence from the velocity field;
6. apply any deliberately nonphysical shaping term such as bounded vorticity confinement;
7. inspect mass, feature position and large-scale timing before adding detail.

Semi-Lagrangian backtracing can remain numerically stable at large travel ratios while becoming visibly diffusive. Stability therefore does not remove the need for a cell-size and timestep study. Use `scripts/grid_advection_probe.py` for a small scalar-transport probe and `scripts/cfl_advection_budget.py` to expose travel per cell. Neither tool performs pressure projection or a complete fluid solve. Choose the resolution from the macro event: give `scripts/cfl_advection_budget.py` the `cell_size`, the `dt` and the fastest `max_velocity` the event reaches, and step at the `substep_dt` it reports. Then repeat the probe with `cell_size` halved and compare where the feature sits, when it arrives and how much mass it keeps. If its position or timing moves, the grid was too coarse for the event; if the plume only smears, refine the cell size instead of adding substeps, because each semi-Lagrangian step interpolates and more steps can blur more. Keep the event well inside the domain: with the probe's `zero` boundary nothing enters at the edge and what reaches it is lost, with `clamp` the edge value keeps entering, so a mass total that changes as the feature nears the edge means the domain is too small.

## Keep FLIP particle state distinct from the pressure grid

A FLIP-style liquid uses particles as the persistent material samples and a grid as a temporary workspace for force and pressure operations. Preserve that distinction through the solve:

1. transfer particle mass and velocity to nearby grid nodes with a declared kernel;
2. apply body forces and boundary conditions on the grid;
3. solve the pressure projection or other grid constraint;
4. transfer the grid velocity change back to particles;
5. optionally blend toward a PIC-style direct grid velocity to trade FLIP noise for dissipation;
6. advect particles and enforce collision/boundary treatment;
7. reseed only where particle support is inadequate, marking reseeding as an identity change;
8. reconstruct the liquid surface from the particle state at a resolution appropriate to the final camera.

Compare particle count, transfer kernel, PIC/FLIP blend, grid spacing and surface reconstruction together. A quiet surface produced by excessive PIC blending may have lost the energetic motion the event needs; pure FLIP can preserve energy while accumulating particle noise. Do not treat particle array slots as stable semantic IDs after reseeding.

## Build pyro from transported state before shading

For smoke or fire, separate the simulation state from the final volume shader. Declare which fields drive the event, such as velocity, density, temperature, fuel and emission. Shape source timing and velocity first, then buoyancy, expansion, dissipation and turbulence. If combustion is stylised rather than physically modelled, state the authored source-to-emission rule instead of implying a chemical model that is not present.

Inspect the raw state before lighting. A beautiful blackbody or emissive treatment can hide a source that expands at the wrong time, a velocity field that ignores the emitter, or density that disappears because of transport/dissipation rather than intended combustion. Add higher-frequency turbulence only after the broad plume, roll or explosion timing is established. If the plume starts or swells off the beat, retime the source emission before touching anything else; if the flow ignores the emitter, give the source its own injected velocity; if density thins out before the plume reaches its authored height or width, lower the dissipation or cooling rate; if it rises too slowly or too fast, change the buoyancy and the temperature or density difference that drives it together. Step through the raw density, temperature and velocity at the beats of the authored event (start, peak, release) and confirm each lands before lighting.

## Treat wet ink as a bounded painterly transport problem

**Controllable wet-ink bleeding** is the look to hit, not a known numerical formulation, so keep that distinction. A local engineering model may represent mobile pigment, paper wetness and deposited stain with diffusion, absorption and evaporation, provided it is described as a controllable approximation of the look and not as a physical ink or porous-media solver.

Use `scripts/wet_ink_spread.py` for that bounded study. It moves mobile pigment through a wetness-dependent conservative edge flux, optionally biased by paper-fibre direction and drifted toward the drying rim. It transfers absorbed pigment into a fixed stain field and applies no-flux paper boundaries. Its internal substepping is chosen from the declared diffusion, drift and reaction rates so pigment stays non-negative and conserved. The operation is useful for timing, bleed-shape exploration and rendered animatic frames, not for claiming a production fluid or porous-media model.

For a shot, compare edge expansion, stain mass, local pooling and drying timing against the intended graphic treatment. If brush direction, paper fibre, gravity, capillary anisotropy or multilayer pigment interaction materially drives the look, extend the physical representation rather than hiding those missing causes in arbitrary diffusion values.

The study model reads `ink` (the starting pigment) and `wetness` as 2D arrays of the same shape, plus `cell_size`, `dt` and `steps`. Each step becomes one frame of the `--frames-dir` output, so `steps` sets the frame count (after the initial frame) and `dt` sets how much bleeding happens between frames. Start from the script's defaults and change one control at a time, re-running after each change. The controls that shape a bleed:

| Control | Visible effect |
|---|---|
| `wetness` field | where ink can travel. Dry paper (low wetness) stops the bleed, so paint the wet area as the shape you want the bloom to fill |
| `ink_diffusion` | how far and fast pigment spreads through wet paper |
| `fibre_bias` (`vertical`, `horizontal`) | directional wicking along paper fibres, which stretches blooms along the stronger direction |
| `edge_flow` with `edge_wetness_threshold` | capillary drift of pigment toward the drying rim of the wet area, giving edge darkening and ring-shaped blooms |
| `absorption_rate` | how quickly mobile pigment becomes a fixed stain, so higher values freeze the bleed early |
| `evaporation_rate`, `wetness_diffusion` | how the wet area shrinks or spreads over time |

Two behaviours of the study model matter. Edge darkening only reads when `ink_diffusion` is modest relative to `edge_flow` and the wetness tapers toward the rim; strong diffusion smears the rim into a soft blot. A hard wet/dry boundary confines the bleed but produces no rim drift, because pigment never drifts into cells below the wetness threshold. If the rim smears into a soft blot, lower `ink_diffusion` or raise `edge_flow`; if no rim forms, replace the hard step with a taper whose outer cells stay above `edge_wetness_threshold` (the script's self-test raises the rim-to-centre pigment ratio by more than half with `edge_flow` 2.0 against 0.0, at `ink_diffusion` 0.05, on a disc whose wetness falls by 0.1 per cell from the centre). If the bleed freezes before it fills the shape, lower `absorption_rate` or enlarge the wet area; if it keeps spreading past the beat, raise `evaporation_rate`.

Run with `--frames-dir` to write one paper-and-ink PNG per state (the initial frame plus every step). The `render` object sets `paper_rgb`, `ink_rgb`, `density_scale`, `mobile_weight` (how strongly still-wet pigment shows) and `pixels_per_cell`. Existing frames are not replaced unless `--force` is given. Review the frames as a sequence at playback speed: the timing of the bloom is the treatment, not any single frame.
