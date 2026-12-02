# Cloners Instancing and Effectors

> **Load when:** building repeated 3D systems, cloners, instancers, arrays, scatter, effectors, fields or indexed variations for motion graphics

## Separate prototype from instances

- Use instancing when many elements share geometry/material while transforms/attributes vary.
- Maintain stable instance IDs if motion/state/correspondence depends on identity.
- Know when per-instance edits force de-instancing.

## Design distributions

- Grid/radial/path/surface/volume/scatter distributions need units, orientation, spacing and seed rules.
- Prevent collisions/overdensity where the visual system requires clearance.
- Use importance/hierarchy rather than uniform population when composition needs focal structure.

## Apply effectors as fields

- Define falloff, space, order and combination of effectors/fields.
- Separate transform, colour/material, time offset, visibility and deformation channels.
- Bound cumulative effects; multiple fields can produce extreme transforms.

## Optimise/validate

- Estimate instance/attribute/memory/draw costs and culling/LOD. For a first estimate from authored counts, `scripts/instance_population_budget.py --input groups.json` (`groups` with `count`, `triangles` and `bytes_per_instance`, optional `max_instances`) totals instances, expanded triangles and declared bytes and fails over the limit; profile the real renderer before trusting it.
- Check ID/seed stability after population changes.
- Inspect dense/extreme field overlaps and final raster alias.

## Failure modes to catch

- Population reorder changes instance identity unexpectedly.
- Effectors combine without bounds and explode scale/rotation.
- Instancing used although every object requires unique topology/material.
- Uniform scatter destroys composition hierarchy.

## Completion checks

- [ ] Instance identity/seed policy is stable.
- [ ] Distribution/effectors have bounded parameters.
- [ ] Performance/culling reviewed at representative population.

## Preserve prototype sharing and instance identity separately

An instanced system has at least two kinds of state: prototype state shared by many elements, and per-instance state such as transform, colour, seed, age, semantic ID or local override. Keep those layers separate so one edit does not accidentally realise every instance into unique geometry.

Assign stable instance IDs from persistent source identity or an explicit ID field, not from current array position. Inserting or deleting one instance should not silently rename every later element when downstream animation, data binding, simulation or compositing depends on identity.

When an instance requires a unique edit, first ask whether the change can remain a per-instance transform/attribute or prototype variant. Realise or duplicate geometry only when the edit genuinely changes topology or another property the instancing system cannot represent.

## Transfer instance attributes deliberately when realising

Before converting instances to explicit geometry, list which attributes must follow each copy and what domain they become on the realised result. Preserve categorical IDs and material assignments discretely. Interpolate only quantities whose meaning supports interpolation.

After realisation, verify object count, transforms, orientation, scale, material assignment and any downstream IDs used by simulation or mattes. Treat realisation as a representation change with memory and editability consequences, not as a neutral export step.

## Keep variation correlated with the intended system

Use deterministic seeds when reproducibility matters, but do not assume a seed preserves identity after generation order changes. Where variation is tied to a specific element, derive it from that element's stable ID.

Correlate scale, orientation, timing or material variation when the phenomenon requires it. Independent random channels often create noise rather than plausible or designed variation. To judge a seeded system, run it over a spread of seeds, initial conditions and parameters, look at the distribution of event times, failures and shape spread, and choose a control region where the result holds across them, or keep the variation deliberately. Preserve deliberate local overrides for focal elements instead of forcing every exception back through a global distribution.

## Local instance construction

Use `scripts/instance_system_builder.py` when a grid, radial or explicit-point system can be represented as prototype-linked transforms plus per-instance attributes. Supply stable IDs when later insertion, deletion, simulation state or correspondence depends on identity. Generated ordinal IDs are only stable while generation order remains stable.

Keep the prototype shared until a required edit actually changes unique geometry. Per-instance transform, phase, colour, material selection or other attributes should remain instance state where the target system supports them. Realise/de-instance only the affected members when possible, then preserve a mapping from the unique result back to its original instance identity.
