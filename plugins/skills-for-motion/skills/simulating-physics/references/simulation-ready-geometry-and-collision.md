# Simulation-Ready Geometry and Collision

> **Load when:** preparing assets for simulation: collision proxies, simulation meshes, mesh validity, coordinate and unit conversion, attribute and identity transfer through topology change, strand or rope centrelines, colliders from captured or reconstructed scenes, or interchange and layering of simulation data

This reference owns the geometry a simulation reads. The rigid-body, cloth, fluid and continuum references own how the solver uses it.

## Specify the asset for what the simulation will do

A turnaround model is not a simulation asset. Before building, list what the asset must survive:

- the actions it takes part in: holding, striking, dragging, being dropped, tearing, being worn;
- where contact happens and what must read at contact: a gap, a grip, a seam, a thin edge;
- the deformation range it needs and how it recovers;
- real-world dimensions and mass, or the authored stylised equivalents;
- which parts are rigid, which deform, which break, and which attach to something else. Also note the silhouette each action must keep from the shot camera, the appearance states the asset passes through (clean and worn, dry and wet, intact and broken) so the simulation carries each, and the failures to expect for each action (clipping, popping, tunnelling), which become the checks on the test version below.

Then build a small test version of the uncertain part, such as a hinge, a grip, a fold, a seam or a hanging strap. Run it through the real action and change the design from what it shows: when it fails, trace the failure to its cause before editing, whether that is the lever arm between the grip and the load, the joint position or axis, how widely the contact is spread, the collision proxy or the reach of an appendage. Then change the geometry that causes it (move the joint, widen the contact, shorten the lever, extend the reach) or, when only the shot camera sees the part, build it for that view and say so, and keep the silhouette that identifies the design. Retest the full asset afterwards; a fix that works in isolation can fail in the assembled object.

## Build the simulation mesh for its deformation

Simulation geometry and render geometry have different jobs:

- **Resolution follows the shape of the deformation.** Edge length should resolve the smallest fold, bend or wave the shot needs, not the render detail. Too fine is slow and unstable; too coarse cannot fold.
- **Topology follows the deformation.** Use even, well-shaped triangles or quads where the material bends. Avoid long thin elements and poles at stress points, and give the mesh edge flow along creases and seams. Run the mesh through the stress poses or the extreme frames of the action and look for pinching, volume loss and a broken silhouette (after subdivision too, if the render surface is subdivided from it); where they appear, move the poles off the stress point, add edge density across the bend and rerun the same frames.
- **Put detail where it can survive.** Silhouette-critical shape and anything that touches something must be in the simulated geometry. Surface detail (wrinkles below the simulated resolution, weave, pores) belongs in displacement, normal maps or the shader, transferred onto the simulated surface. If a fragile downstream detail keeps breaking, move it upstream into the simulated shape.
- **Reuse compatible topology** across related assets, such as a family of garments or a set of debris pieces, so calibration fixtures and transfer maps carry over. Keep each asset's distinct proportions, then run each one through its own action and check that it keeps its own silhouette and performs as required; where the shared topology cannot (a different fold, a different contact), give that asset its own mesh and keep the shared fixture for the parts that still match.

## Check mesh validity before the solver does

Many explosions and leaks are geometry defects. Inspect simulation and collision meshes for:

- duplicate or zero-area faces;
- non-manifold edges and boundary edges where the surface should be closed;
- inconsistent winding, meaning flipped normals;
- isolated vertices;
- self-intersections and foldovers, including in the deformed state.

Repair only what breaks the intended surface or the next operation. A deliberately open cloth edge is fine; an accidental hole in a collider is not. `scripts/collision_proxy_builder.py` reports whether a mesh is closed and consistently wound, because its volume comparison depends on that.

## Choose the collision representation by the contact that must read

| Representation | Strength | Cost or risk |
|---|---|---|
| Primitive (sphere, capsule, box) | fast; stable stacking and rolling | fills concavities and corners |
| Convex hull | follows the outer shape; stable | bridges every concavity, so contact in a cup, handle or gap happens on empty space |
| Convex decomposition | keeps the main concavities | more pieces to solve; seams between pieces can catch |
| Triangle mesh | follows detail | slower; needs thickness for thin parts; weak for dynamic-dynamic contact in many solvers |
| Signed distance field or level set | smooth inside/outside queries; good for deforming objects against static colliders and for liquids | resolution sets the smallest feature; memory grows with detail |

`scripts/collision_proxy_builder.py` builds the convex hull of an OBJ (optionally writing it) and reports how much volume the hull, the bounding box and the bounding sphere add over a closed source mesh. Run it on the OBJ of the part that makes the contact, because it hulls every vertex in the file and a whole assembly would get one hull around all its parts. It raises a `concave-source` warning when the hull adds more than `--concavity-ratio` of the source volume (0.25 by default), so let that warning say when the added fraction is large, then check where the concavities are and whether the shot shows contact there. Where the shot shows contact inside a concavity, use convex decomposition instead of the hull. For a signed distance field, choose resolution from the thinnest feature that must collide, and keep an explicit mesh proxy when the next step needs real geometry.

Give thin parts a collision thickness relative to the travel per substep. Too thin tunnels; too thick floats visibly off the surface.

## Place breaks and constraints on the object's real structure

Find where the object carries load and where it articulates before deciding where it breaks or bends:

- for bodies, the skeleton, joint axes and the soft tissue that changes shape around them;
- for built objects, load paths, hinges, fasteners, welds, glue lines and access panels.

Breaks happen first at fasteners, thin sections and stress concentrations. Bends happen at hinges and joints. Constraints that hold fractured pieces together should follow those structures, with strengths that order the failure believably. Uniform fracture across a beam reads as procedural noise; a break at a bolted joint reads as this object failing.

## Convert coordinates and units once

Simulation data crosses applications with different units (centimetres, metres), up axes (Y or Z), and handedness. Convert deliberately:

1. declare the source and target units, up axis and handedness;
2. apply one basis change and one scale at the boundary, not separate fixes per object by eye;
3. check that transforms, pivots, normals and nested motion survive: a mirrored handedness flips winding and normals, and a scale applied to parents and children twice doubles it;
4. remember that solver parameters carry units too: gravity, collision margins, densities and stiffness change when units change. The scale reference covers dimensional rescaling.

Verify with a known object: a one-metre cube at a known position should land at the same place, size and orientation after conversion.

## Keep attributes and identities through topology change

Fracture, remeshing, particle reseeding and surface reconstruction change the geometry's elements. Attributes attached to those elements must be carried across deliberately:

- know each attribute's domain: point, face, face-corner, curve, voxel or instance;
- **identity-bearing attributes** (piece ID, particle ID, material ID, UV island) must be copied discretely, never blended;
- **smooth quantities** (velocity, temperature, wetness) may be interpolated, using a rule that suits their meaning;
- after the change, check counts, the ID range and a few known elements, so downstream mattes, retimes and look development still find the same pieces.

Instanced debris and repeated elements keep prototype geometry shared and identity per instance; the particles reference covers instancing.

## Derive centrelines and skeletons for strands and ropes

Ropes, cables, vines, tentacles and hair clumps often simulate as a centreline with a radius, even when the render shape is a full surface. Derive the centreline from the shape's medial axis or skeleton. Choose a definition that suits the task, control spurious short branches with a pruning length, and keep the topology the motion needs: one strand, a branching tree or a loop. Check that the radius along the centreline reproduces the silhouette, then transfer the simulated centreline back to the render surface with an explicit mapping.

## Use captured or reconstructed scenes as colliders carefully

Scans, photogrammetry and neural reconstructions can be excellent reference but poor colliders. They are noisy, open, oversized in triangle count, and their scale and position depend on camera calibration. Before simulating against them:

1. calibrate scale and placement against something measured in the scene;
2. build an explicit, simplified collision proxy (primitives, hull pieces, a cleaned mesh or a signed distance field) rather than colliding with the raw reconstruction;
3. separate camera motion from scene motion when the capture is moving;
4. for captured moving objects, track persistent identities over time and watch for drop-outs and identity swaps before driving a simulation with them. Then fit a few explicit handles to the tracked motion, such as rigid bodies or a coarse cage with a handful of control points, and drive the collider from those handles instead of the raw reconstructed surface; check the fitted handles against the capture at the frames where a track dropped out or swapped.

Test the collider from more than one view: a reconstruction that looks right from the capture camera can be wrong from the shot camera.

## Exchange and layer simulation data deliberately

Choose an interchange format by what the receiver must keep: topology changes, per-point velocity for motion blur, instancing, IDs, volumes, or the solver's own state for a restart. Bake procedural or solver-only features the receiver cannot evaluate, at enough samples per frame for blur. Keep the editable source alongside.

After exporting, reimport and compare transforms, point counts, velocities, timing and orientation against the original. In a layered scene, keep simulation caches as referenced or deferred layers rather than copying them into the shot. Know which layer's opinion wins when a shot override and an asset layer both set the same attribute. Reconcile time offsets before overriding.

## Failure modes to catch

- Render mesh used directly as a simulation mesh, giving slow, unstable folds and pinches.
- Collider with holes or flipped normals, so objects leak through or are pushed the wrong way.
- Convex hull used where contact happens inside a concavity.
- Double unit conversion or mixed handedness in a chain of tools.
- Piece IDs blended or renumbered after fracture, breaking mattes and look development.
- Raw scan used as a collider.

## Completion checks

- [ ] The asset's simulation actions, contacts and deformation range are specified and prototyped.
- [ ] Simulation mesh resolution and topology follow the needed deformation; render detail is transferred.
- [ ] Collision representation is chosen by the contacts that must read, with thickness set against the step.
- [ ] Units, axes and handedness are converted once and verified with a known object.
- [ ] Identity-bearing attributes survive topology changes discretely.
