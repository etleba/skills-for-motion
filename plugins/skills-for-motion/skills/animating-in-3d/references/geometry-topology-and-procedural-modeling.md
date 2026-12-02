# Geometry, Topology, and Procedural Modelling

> **Load when:** mesh/curve/point/volume representation choice, topology stability, procedural geometry, attributes, manifoldness or topology-sensitive deformation.

Use this workflow when motion depends on mesh/curve/point topology, generated geometry, procedural operators, remeshing, boolean construction, or topology-sensitive deformation.

## Model the representation before the surface

Choose representation by the operations the motion requires.

- **Mesh:** explicit surface connectivity, deformation, subdivision, shading normals.
- **Curve:** paths, sweeps, strands, rails, typography strokes, compact procedural control.
- **Point cloud / instances:** large populations, sparse samples, distribution-driven graphics.
- **Volume/SDF:** topology-changing forms, booleans, fog/fields, remeshing sources.
- **Implicit/procedural field:** continuously defined shape, optimisation-friendly constraints.
- **Hybrid:** one representation for authoring/control, another for rendering or delivery.

Do not convert everything to polygons at the beginning. Preserve the representation that keeps the intended edits cheap and stable.

## Topology invariants

For deformation and correspondence, determine which invariants must survive:

- vertex/point identity;
- face connectivity;
- winding/orientation;
- manifoldness;
- boundary loops;
- UV/material assignment;
- subdivision creases;
- named groups/attributes;
- skin or deformation weights;
- per-point procedural IDs.

A topology-changing operation can be visually acceptable but destructive to downstream motion. Make topology stability an authored requirement when correspondence matters.

## Procedural graphs as programs

Treat Geometry Nodes, Houdini-style SOP graphs, modifiers and custom procedural systems as programs with inputs, outputs and state.

Define:

- exposed parameters with units/ranges;
- deterministic seed policy;
- attribute domains and ownership;
- expensive fan-out/iteration points;
- topology-changing nodes;
- cache boundaries;
- version compatibility;
- what may be baked without losing required editability.

Avoid procedural opacity. If a graph's output cannot be explained from its controls and invariants, an agent cannot safely optimise it.

## Attribute semantics

Attributes are not interchangeable arrays. Track their domain and meaning: point, edge, face, corner, instance, curve, spline, voxel, or primitive. Explicitly convert when moving between domains. Silent domain interpolation can create visually plausible but semantically wrong masks, weights or orientations.

For instanced systems, distinguish **prototype attributes** from **per-instance attributes**. Realising instances destroys some of the computational advantages and may alter ownership of attributes.

## Surface quality and shading continuity

Geometry quality is partly perceptual. Inspect:

- degenerate/zero-area faces;
- duplicate vertices;
- non-manifold edges;
- inconsistent winding;
- extreme aspect ratios;
- unintended hard normals;
- self-intersections where they matter;
- silhouette faceting at delivery distance;
- deformation-induced foldovers.

Do not "fix" a stylised low-poly surface merely because a metric prefers regular triangles. Metrics are diagnostics against an authored target.

## AI-native use

Agents can search geometry-program parameter spaces, but search should occur over meaningful controls rather than raw vertex soup whenever possible. Useful machine representations include:

- graph/program parameters;
- SDF/implicit functions;
- sparse point/instance sets;
- mesh connectivity plus semantic groups;
- differentiable geometry parameters;
- latent or neural scene representations when an editable explicit surface is not required.

Use coarse-to-fine search: topology/structure first, then dimensions, then surface detail. This reduces expensive evaluations and avoids polishing the wrong representation.

## Validation

Use `scripts/mesh_topology_audit.py` for deterministic connectivity checks. Pair it with representative silhouette, deformation and render review. A clean manifold mesh can still be the wrong shape, and a deliberately open/non-manifold graphic object can still be correct.

## Study turning planes before adding surface noise

When a form feels lumpy or unreadable, temporarily replace detailed shading with a few flat plane colours. Rotate the model under broad and grazing light and identify the major structural turns that should control the read.

Classify important transitions by what they need to do: broad turn, compression, sharp corner, discontinuity, pinch, blend, overlap or intentional graphic break. Redistribute the geometry that creates those transitions before adding local bumps or shader detail. A normal map cannot repair a missing silhouette or a badly placed structural plane. Each added detail should follow a parent mass, subdivision or flow line, or be a deliberate focal accent; remove or move details that are neither.

Use reflection/zebra or curvature inspection when smooth surface flow matters. Decide whether a join needs positional, tangent or curvature continuity, and preserve deliberate lower-continuity corners rather than smoothing every feature to C2. Mark the intended changes from convex to concave along each profile, remove accidental inflections and restore missing ones, comparing related forms where they share a rhythm.

## Locate structural and articulation landmarks

Before building dense geometry, mark the features that determine support and motion: joint axes, skeleton landmarks, soft-tissue changes, hinges, load paths, contact pads, fasteners, access gaps and deformation boundaries.

Build the smallest temporary rig or procedural subsystem that exercises the uncertain relationship. Test the actual grip, fold, hinge, contact or stress pose. Revise the structure from that result before extending the construction across the whole asset. Skip the separate build when the relationship is already proven (a standard joint, a reused mechanism) and test it in the stress pose on the full asset instead; when the part will be made physically, test a printed or card mock-up of the joint by hand through its range.

For an articulated form, geometry should support the action rather than merely resemble a neutral turnaround. Check leverage, clearances, collision, joint travel and the negative spaces needed for the performance.

## Design topology for the deformation it must survive

Inspect edge flow and density in the poses and operations that stress the surface. Preserve loops or support where they carry silhouette, articulation, a crease, material boundary or stable deformation. Move density away from regions where it contributes neither form nor downstream control. Keep poles (vertices where more or fewer than four edges meet) out of regions that bend or carry a moving highlight, on flat or hidden areas.

Test subdivision, twist, bend, compression and the final camera. Diagnose pinching, volume loss, foldover and shading changes before adding corrective detail: correct pinching by adding or rerouting loops across the bend and moving poles out of it, and volume loss by adding support loops where the joint folds, then retest the same pose; use corrective shapes only once the topology holds. Equal vertex counts do not establish correspondence, and a technically manifold mesh can still deform badly.

Reuse compatible topology across related assets only when their proportions, silhouette and required deformation remain distinct. If a shared base forces the family toward one body shape or creates repeated corrective work, branch the topology deliberately.

## Put form in the cheapest representation that preserves the motion

Choose whether a feature belongs in base geometry, displacement, groom, shader, line work or compositing according to what it changes:

- silhouette/contact/deformation usually pushes the feature upstream into geometry;
- view-dependent microstructure may live in shading;
- small graphic detail that would be wasteful or unstable as geometry can be drawn into a surface representation;
- camera-dependent accents may belong in line/comp when that dependence is intentional.

Test the alternative during actual motion. A drawn detail that swims or a geometric detail that aliases at final size is in the wrong representation even if both look acceptable in a still.

## Build modular geometry as a system

Create interoperable modules with intentional size, orientation, curvature and function variants. Include corners, ends and transition pieces rather than assuming a repeated middle module will solve every boundary. Reserve unique pieces for focal or exceptional structure. Vary module order and context (neighbours, rotation, attached details) so repetition does not read as a pattern, and check the assembled set from the shot cameras in motion for visible repeats and gaps at the joins.

For trim-sheet or strip-based surface construction, keep scale, orientation and join placement consistent with the receiving geometry. Inspect seams under deformation and camera motion. Reuse is valuable only while the repeated construction still supports the material and form hierarchy. Stretching, a jump in texel density or a strip that ends mid-feature means the trim does not fit the receiving geometry: rescale or re-lay the UV strip, or move the join to a natural break such as a corner or groove.

## Transfer attributes by meaning, not array shape

When topology or representation changes, name each attribute's domain and transfer rule before moving values. Smooth quantities such as colour or scalar masks may be averaged or interpolated when that preserves their meaning; IDs, material assignments, categorical labels and other identity-bearing attributes generally require discrete ownership rather than averaging.

For common mesh transfers, make the policy explicit: point-to-face may aggregate the face's vertices; face-to-point may aggregate incident faces; point-to-corner copies the corner's referenced point value; face-to-corner copies the owning face. Choose mean, weighted mean, nearest, majority or another rule from the attribute's semantics, not convenience.

After transfer, inspect seams, boundaries and regions whose connectivity changed. A numerically filled destination array can still be semantically wrong if a mask crossed a material boundary or an instance ID was interpolated.

## Repair only topology defects that matter

After diagnosis, separate safe structural cleanup from ambiguous geometry surgery. Duplicate faces, repeated indices, zero-area faces and truly isolated unused vertices can often be removed with explicit index remapping. Non-manifold junctions, self-intersections, reversed regions and coincident surfaces may encode an intentional open/graphic construction, so do not auto-heal them without knowing the downstream requirement.

When cleanup changes vertex numbering, propagate the remap into weights, attributes, morphs and any external correspondence that uses those indices. Re-run the deformation, silhouette and export tests that depended on the old topology.

## Apply shot-specific corrections with bounded scope

Use a local geometry/deformation correction when the defect exists only in a particular pose, camera or short temporal interval. Define what may move, spatial falloff, temporal entry and exit, and the camera range in which the correction is valid. Test before, during and after the correction, including neighbouring poses and downstream deformation.

If the same patch recurs across shots or poses, move the fix upstream into topology, rigging, procedural rules or the source animation. Repeated shot patches are evidence that the underlying representation no longer owns the real problem.

## Local geometry tools

- `scripts/attribute_domain_transfer.py` performs explicit point/face/corner transfer under a declared continuous or categorical aggregation policy.
- `scripts/mesh_topology_audit.py` locates basic connectivity defects without changing the mesh.
- `scripts/mesh_topology_repair.py` performs conservative cleanup: optional coincident-vertex welding, degenerate/duplicate-face removal, consistent manifold winding and unused-vertex compaction. It reports ambiguous boundary/non-manifold structure instead of inventing a repair.
- `scripts/bezier_join_continuity.py` is useful where procedural geometry depends on cubic curve continuity.

When any repair changes indices or topology, propagate the returned mapping into every dependent attribute before declaring the asset usable.

## Treat typography and symbols as spatial geometry when they define the scene

When letterforms or symbols act as apertures, masks, depth planes, frames, tunnels or camera passages, preserve the counters, joins, terminals and surrounding negative space that make the form recognisable. Extrusion or depth does not excuse a clogged counter or ambiguous gap in the delivered projection.

Choose whether a typographic feature is actual geometry, an alpha/material cutout, projected surface information or a camera-space construction from the way it must occlude, receive light, deform and survive camera motion. Test the word or symbol through intermediate rotations and scale changes, not only in a front-facing hero view.

## Stress procedural geometry beyond its normal operating point

Before declaring a procedural construction robust, probe important controls above and below their expected magnitude and through compressed/extended timing where motion drives the graph. Inspect the first lost silhouette, collision, correspondence, material scale, editability or render-budget constraint.

When two controls plausibly interact, test them together rather than extrapolating from isolated one-factor sweeps. Use the observed failure boundary to restrict the generator, change topology/representation or create a deliberate exception; do not merely clamp visible output after the underlying construction has become invalid.
