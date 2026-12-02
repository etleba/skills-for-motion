# Particles Emission and Populations

> **Load when:** designing particle emission, lifetime, birth/death, velocity, forces, collisions, trails, sprites/instances or point-based motion systems

## Define particle semantics

- Particles may represent dust, sparks, bubbles, debris, abstract glyphs, crowds, trails or sampling primitives; choose emission/motion/lifetime rules accordingly.
- Use rates in particles/time or density/area/volume with explicit units.
- Separate emitter shape/motion from particle forces.

## Control population lifecycle

- Birth, lifetime, death, pooling, collision and culling determine population bounds.
- Seed randomness when reproducible caches are required.
- Use distributions appropriate to physical or graphic intent rather than uniform random defaults.

## Build force hierarchy

- Global fields, turbulence, attractors, drag, collisions and inherited emitter velocity should combine in interpretable order.
- Bound noise frequencies/amplitudes relative to timestep/scale.
- Keep hero streams distinct from background density.

## Budget and render

- Estimate peak alive count, memory, sorting/blending, overdraw and motion blur.
- LOD/cull distant or tiny populations.
- Review temporal alias/flicker and clumping at final frame rate.

## Failure modes to catch

- Unbounded lifetime/population growth.
- Random seed changes every render.
- Noise frequency above temporal/spatial sampling and flickers.
- Millions of particles where a textured/instanced proxy would suffice.

## Completion checks

- [ ] Emission/lifetime/population bounds explicit.
- [ ] Random/force rules reproducible and scaled.
- [ ] Peak performance/visual density reviewed.

## Construct births and deaths before adding particle motion

For a deterministic population, define the birth schedule explicitly rather than rounding an expected count independently at every frame. A useful constant or piecewise-rate emitter maintains a fractional accumulator: add `rate * dt`, emit the integer part, and carry the remainder forward. Add bursts as separate birth events at their authored times.

Assign every birth a persistent lifecycle ID even when storage slots are recycled. Death occurs from that particle's own birth time and lifetime, not from the index currently occupying a buffer. This distinction matters whenever trails, mattes, attributes, correspondence or retiming refer to a particle across samples.

Use `scripts/particle_population_envelope.py` to construct piecewise-rate and burst births, persistent IDs and deaths, then derive the sampled live population. Its population is a lifecycle calculation, not projected screen density or a particle trajectory solver.

When lifetime or emission is stochastic, record the distribution and seed and inspect the resulting event distribution rather than replacing the stochastic process with one rounded mean schedule. Choose the velocity, size and lifetime distributions from what the viewer must see: a narrow spread of speed and direction reads as a jet or stream and a wide one as a burst or cloud, and a spread of lifetimes lets a cloud thin out instead of vanishing on one frame. The script takes one `lifetime` per rate segment or burst, so give a lifetime spread as several segments or bursts with different `lifetime` values. Review the simulated particles at the final frame rate: if they read as an even fog with no hero stream, narrow the distribution for the hero particles and give them their own emitter; if every particle ends on the same frame, widen the lifetimes. If the script reports `FAIL` because `peak_sampled_population` is above `max_population`, shorten the lifetime, lower the rate or split the burst into smaller ones at different times, then run it again.

## Preserve a readable interval in particle-driven type

When particles assemble into or dissolve from a word or symbol, treat recognisability as an authored temporal state rather than an accidental frame during a scatter effect.

Define at least three phases: an abstract material state, a clustering/transition interval, and a readable state or deliberate terminal dissolution. Use a target region or correspondence rule that preserves counters, gaps, terminals and the word silhouette long enough to read at the delivered scale. Then release or perturb the population according to the intended cause.

Review the actual word at playback speed. If every particle reaches its nearest target efficiently but the counters close, the cluster flickers or the readable exposure is too short, the simulation has failed the typographic event even though the point objective is numerically small. Nearest-target pulls are fine for a loose cloud that only has to suggest the word; where the letterforms must read from their parts (thin strokes, counters), give each particle its own target point sampled along the strokes, assigned once at the start of the clustering interval and held, at the price of longer, crossing paths. Correct by symptom: if counters close, take target samples out of the counters and gaps and size the particles below the narrowest gap; if the cluster flickers, stop re-choosing targets each frame and hold the assignment; if the readable exposure is too short, lengthen the hold of the readable state before adding force or speed. Review the word at playback speed again after each change.

## Emit around a visible boundary, not the whole surface

Effects such as wisps, sparks off an edge, dust from a silhouette or painterly breakup along a contour should emit from the boundary the camera actually sees, not uniformly from every polygon:

1. find the visible silhouette or chosen boundary band from the shot camera: facing ratio, depth discontinuity or a matte edge;
2. weight density by camera distance, so the projected density stays even; by depth, so near edges are sparser per unit area; and by material, so fur emits wisps and metal emits glints;
3. keep a separate, adjustable density and lifetime control for the boundary emitter, so compositing and art direction can change the breakup without resimulating the body;
4. store each particle's source position and normal, so later treatments can follow the boundary as it moves.

Check the result in motion: a boundary emitter that flickers as the silhouette changes needs temporal smoothing of the emission mask or persistent emission points.

When boundary particles or stamps break up a contour, as in painterly or dissolving edges, vary gap size, fragment length and spacing with the material, brush or flow direction, and keep enough aligned fragments that the eye still continues the contour. Breakup that is uniform in every direction reads as noise rather than as a material edge.

## Keep debris and repeated elements instanced with identity

Debris, leaves, sparks with geometry and other repeated elements should share prototype geometry and store per-instance transform, scale, prototype choice, age and a stable ID. Make an element unique only when it needs an edit the instancing system cannot hold. Derive per-instance variation from the stable ID rather than the current array order, so inserting a new burst does not reshuffle the look of existing debris. When instances must become real geometry for a renderer or interchange, carry the IDs and the needed attributes across and verify the count and transforms afterwards.
