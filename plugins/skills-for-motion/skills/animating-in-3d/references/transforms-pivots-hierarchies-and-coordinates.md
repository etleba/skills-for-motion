# Transforms Pivots Hierarchies and Coordinates

> **Load when:** animating translation, rotation, scale, parenting, constraints, coordinate spaces, pivots, nulls, assemblies or nested transforms

## Keep coordinate spaces explicit

- Distinguish object/local, parent, world, camera/view, clip/NDC, screen and texture spaces. State which space each authored constraint or trajectory lives in.
- Matrix multiplication order, handedness, axis-up convention and row/column-vector convention must be known at interchange boundaries.
- Do not bake transforms early if editable hierarchy is still useful; do not leave hidden transform stacks unresolved when deterministic export matters.

## Build stable hierarchies

- Parent only when the child should inherit the parent's transform. Use constraints/spaces when inheritance needs to be selective.
- Keep scale, especially non-uniform/negative scale, from contaminating rotations/deformation unexpectedly.
- Separate scene organisation from transform inheritance when a scene graph/layer system supports it. Before baking or handing off a hierarchy, run `scripts/hierarchy_cycle_lint.py --input nodes.json` (a `nodes` list of `id` and `parent`) to catch duplicate IDs, cycles and missing parents.

## Choose pivots from motion intent

- Pivot/origin determines apparent mechanics for rotate/scale/deform. Use structural hinges, contact points, centre of mass, optical centres or authored handles according to the event.
- Changing pivot should preserve the current world pose when done mid-production. After moving a pivot, check that points meant to orbit it stay at one radius with `scripts/pivot_orbit_audit.py --input orbit.json` (`pivot`, sampled `points` and a `tolerance`; it fails when the radius varies by more).
- Multiple behaviours may require multiple control spaces/pivots rather than one destructive origin edit.

## Represent orientation robustly

- Euler angles are readable but order-dependent and susceptible to gimbal singularities; quaternions are useful for interpolation/composition; matrices capture full transforms.
- Maintain quaternion sign continuity before interpolation because q and -q encode the same rotation.
- For camera/rig controls, use swing-twist or constrained axes where that better matches the physical/control semantics.

## Transform mechanics

For a homogeneous local point \(p\), a hierarchy composes transforms as \(p_w = M_0 M_1 \dots M_n p\) under the chosen column-vector convention; reverse the written order for row vectors. Translation, rotation, scale and shear are not generally commutative. Decompose/recompose matrices only when the decomposition model is valid; negative scale, shear and near-singular matrices make "TRS" decomposition ambiguous.

For quaternions, normalise before composition/interpolation and flip one endpoint when the dot product is negative before shortest-path SLERP. For repeated incremental rotations, multiply quaternions rather than accumulating Euler angles unless the Euler control itself is the authored representation. A pivoted transform can be expressed as \(T(c)\,R\,S\,T(-c)\); changing \(c\) while preserving world pose requires compensating the surrounding transform.

## Failure modes to catch

- World/local space confused during retarget/export.
- Non-uniform parent scale producing skewed child rotations.
- Pivot moved without compensating transform, causing a visible jump.
- Quaternion sign flips causing long interpolation or discontinuity.

## Completion checks

- [ ] Coordinate/handedness/up-axis conventions are explicit.
- [ ] Hierarchy inheritance matches intended mechanics.
- [ ] Orientation representation/interpolation avoids unintended discontinuities.

## Convert a whole scene through one explicit basis change

When moving between scene conventions, define a basis transform `B` from the source coordinate basis into the destination basis and a separate positive unit scale `s`. Apply the conversion once at the interchange boundary rather than fixing individual objects by eye.

Under a column-vector convention:

- point positions convert as `p_dst = s B p_src`;
- direction vectors convert as `v_dst = B v_src` unless their magnitude carries a unit that must also scale;
- an affine object transform converts by conjugation as `M_dst = B4 M_src B4^-1`, with the translation expressed in destination units;
- normals follow the inverse transpose of the linear geometry transform and are renormalised after conversion.

`B4` is the homogeneous 4x4 form of the basis change. If the basis change reverses handedness, the determinant sign changes; inspect face winding, tangent frames, cross-product conventions and any renderer setting that assumes a handedness.

Do not apply both a basis conversion to vertices and an equivalent conversion again to their parent transform unless the pipeline explicitly requires that representation. Double conversion is a common source of mirrored or rotated motion.

## Verify converted motion, not only a neutral frame

Check known basis vectors, one asymmetric object, a nested hierarchy, a rotating object, a camera and a surface normal after conversion. Compare world-space distances and orientation, then inspect actual motion through several frames.

For rigs or constraints, convert rest/bind state and animated/control state consistently. A joint chain that looks correct at rest can still twist or translate incorrectly if only one representation was converted.

## Local conversion tools

Use `scripts/coordinate_basis_convert.py` when explicit point, vector, normal or nested transform data must cross a known basis/unit boundary. Supply the source-to-target basis directly and apply it once. For affine transforms the tool performs the corresponding similarity transform; normals use the inverse-transpose linear map.

Use `scripts/quaternion_continuity_audit.py` to normalise quaternion samples, repair accidental hemisphere discontinuities and measure angular change against real sample time. Mark representation-sign preservation only when the interpolation representation deliberately carries a non-shortest path.

`transform_stack_audit.py` remains useful for checking a declared matrix stack, but composition output is not the same operation as converting a complete scene between coordinate conventions.
