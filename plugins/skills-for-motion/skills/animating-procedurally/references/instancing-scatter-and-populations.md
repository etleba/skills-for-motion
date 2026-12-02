# Instancing, Scatter and Populations

> **Load when:** placing many copies of things (props, foliage, crowds, particles, marks, interface items), giving them stable identities and seeds, assigning classes, switching their level of detail, budgeting their cost, or animating populations that are born, live and die.

Contents: prototypes and instances; seeds and identity; scatter; classes and the focal subject; population statistics; level of detail; cost; particles and emergence; instances on boundaries and paths; data-bound populations; failure signatures; completion checks.

## Prototypes and instances

Share a prototype's geometry and store per instance only its transform, stable id and the attributes it needs (variant seed, colour shift, phase). Make an instance unique only when a required local edit cannot stay an instance operation; realising every copy multiplies memory and breaks later global edits. Reuse compatible topology across related variants when their proportions, silhouettes and performance needs still differ visibly.

Track what domain each generated attribute lives on (point, face, corner, curve, instance) and choose how it transfers when generation changes that domain. Identity-bearing attributes (ids, class, seed) are copied, never interpolated; smooth quantities (colour, weight) may be interpolated.

## Seeds and identity

Derive a seed for each variant from a master seed and the variant's id, never from its position in a list: `scripts/seeded_instancing.py seeds --input variants.json` takes `{"master_seed", "variants": [ids]}` and returns `seed32` and the full SHA-256 of "master::id" for each, refusing empty or duplicate ids. A seed reproduces a variant only with the same generator and the same order of draws, so record the tool and its version beside it. A fixed master seed does not keep identities stable if insertion or generation order changes; key every draw by id.

## Scatter

Write the placement as a specification (`assets/scatter-spec.schema.json`, checked by `scripts/_schema_check.py` before use) and run `scripts/seeded_instancing.py scatter --input spec.json --output instances.json --preview preview.png`. Fields:

- `canvas`, `count`, `seed`, `min_distance` (centre spacing in pixels);
- `density_mask` (grey PNG, white dense) with `density_gamma` to sharpen or soften it, and `clusters` (count, radius, strength) for clumping;
- `exclusions` (circle, rect, polygon) and `exclusion_mask` for paths, faces and silhouettes that must stay clear; `allow` (a grey mask of height, slope or wetness with a min and max) for environmental conditions;
- `focal` areas kept `clear` or `sparse` by a factor, so the hero reads;
- `scale_range`, `rotation_range`, weighted `prototypes`;
- `overrides` by id (move, rescale, rotate, swap prototype, remove) for hand fixes;
- `sparse_fraction` for the nested comparison subset.

Each grid cell draws from its own seeded stream, so editing one region leaves instances elsewhere where they were, and overrides stay attached. WARN `override-unknown-id` means the scatter changed under an override (seed, count, density or spacing); WARN `under-filled` means spacing, exclusions and density leave too little room for the count asked. Read `nearest_neighbour` for real spacing.

Compare three versions before choosing: the scatter, its nested sparse subset (`sparse_subset`, the same instances thinned, so the comparison changes density only), and a hand-placed focal area. Dense uniform coverage is rarely the best read.

## Classes and the focal subject

A background reads as a world when it uses a few silhouette and motion classes with variation of spacing and rhythm inside each class. Too many classes reads as noise; one class reads as wallpaper. Keep the focal subject from being surrounded by similar flankers, which hide it.

Run `scripts/seeded_instancing.py classes --input classes.json --output classed.json --preview preview.png` with the scattered `instances`, two to eight `classes` (name, weight, `frequency_hz`, `phase_rhythm`: `spread` for independent phases, `wave` for a travelling phase across x, `unison` for deliberate lockstep) and a `focal_subject` (x, y, class, `neighbours`, `max_same_share`, `reassign`). It reports phase synchrony per class (mean resultant length: near 0 spread, near 1 in step; flagged above 0.6 unless unison was asked) and the share of the focal subject's nearest neighbours in its own class; with `reassign` it moves those flankers into other classes.

## Population statistics

Look at the population as a distribution, not as instances: proportions, centres of gravity, axes, symmetry and motif density. Where accidental clusters make members redundant, add variation that fits each member's role. Uniform statistics are not the goal; a crowd with every member at the mean has no character.

## Level of detail and threshold switching

Any switch driven by a measured value (projected size, distance, edge strength, an LOD or a line on or off) pops when the value hovers near the threshold. Use separate switch-in and switch-out thresholds and a minimum dwell.

Run `scripts/seeded_instancing.py lod --input lod.json` with `levels` (finest first, each with `enter_px` and `exit_px`, exit at or below enter), `min_dwell_frames` and `series` (per-instance projected size per frame). It reports each instance's level per frame, switches and flip-backs with and without hysteresis. Test camera and deformation paths that cross the boundary repeatedly, and decide whether line weight follows physical size, screen size, material or focus, and how it changes with distance and LOD. When a switch would still show (a hero close to camera, a slow push along the boundary), keep that instance at the finer level or cross-fade the two levels over a few frames instead of switching, then compare switches and flip-backs in the report again.

## Cost

Measure render, memory and update cost at the worst moment (most instances, closest camera, every effect on), then build cheaper tiers that keep the needed cues: baked, cached, culled, simplified. Spend expensive updates on perceptually significant instances and reduce distant or minor ones, without abrupt visible changes. In real time, inspect individual frame intervals and input-to-feedback latency, not average frame rate, and trace which per-instance attributes trigger layout, paint or compositing work; a lower tier must not change what an interaction does.

## Particles and emergence

- Schedule births from bursts, rates and lifetimes with a fractional accumulator, keep each particle's lifecycle id through slot recycling, and derive the live population over time so peaks are designed, not discovered.
- `scripts/procedural_motion_builder.py particles --count 120 --frames 96 --field-scale 0.02 --field-force 0.12 --seed 3 --output particles.json --frames-dir frames/` advects seeded particles through curl noise with stable ids and writes tracks and, optionally, frames with trails (`--trail`).
- When particles form or dissolve a word or shape, give it a defined interval of readable clustering and a stable reading or deliberate terminal state, and test against the actual word silhouette at playback speed.

## Instances on boundaries and paths

- Place stamps or particles around an object's visible boundary (take points from `image_structure.py skeleton`, contours or `hull`), with density aware of camera, depth and material, and a way to adjust them later.
- Generate motion lines along the real action path, attached to the subject, pointing toward its destination or impact, with controlled length, density, contrast and life of a few frames.
- Keep persistent identities for procedural strokes through deformation and occlusion, choosing surface projection, contour cards or rigged curves by the stroke's needed behaviour.
- Cull or project overlapping volume instances relative to the shot camera when overlap hides a character's intended form, then check what remains.

## Data-bound populations

When instances encode records, key identity by record id, so additions, removals, reorders and value updates are told apart and nothing is replayed from zero. Keep each element present until its exit has finished, then collapse its space deliberately; give every entrance and exit an interruption and a no-motion path. For weighted words or labels, set size from weight with an explicit relation, measure each shaped word's real bounds, search positions that reject overlap and boundary violations, and report the words that did not fit.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Instances jump after an unrelated edit | draws keyed by order | per-cell or per-id streams; `seeds` |
| A hand fix vanishes | override id no longer exists | read `override-unknown-id`; reapply |
| The hero is lost in the crowd | similar flankers, no clearing | `focal` clearing; `classes` reassign |
| Background pulses together | shared phases | `spread` or `wave` rhythm; check synchrony |
| Detail pops in and out | single threshold | `lod` with a band and dwell |
| Particles pop at the loop or on recycle | ids not persistent; births not on the cycle | lifecycle ids; schedule on the period |

## Completion checks

- [ ] Instances share prototypes, carry stable ids and keyed seeds, and identity attributes are never interpolated.
- [ ] Scatter came from `seeded_instancing.py scatter` with the spec checked; sparse and focal comparisons were looked at.
- [ ] Classes and flankers were checked around the focal subject, and synchrony is intended.
- [ ] Threshold switches use hysteresis, and cost was measured at the worst moment.
