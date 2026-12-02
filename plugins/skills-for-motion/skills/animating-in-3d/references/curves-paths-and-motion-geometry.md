# Curves Paths and Motion Geometry

> **Load when:** animating along splines, rails, paths, motion paths, orientation frames, banking, arc length, or procedurally defined trajectories in 3D

## Separate path geometry from time

- Bezier/NURBS/splines define a locus; a temporal profile defines traversal. Raw parameter t rarely equals arc length.
- Use arc-length reparameterisation when spatial speed/spacing must be controlled.
- Keep tangent/normal/binormal or parallel-transport frame rules explicit for oriented objects.

## Design features and continuity

- Use C0/C1/C2 or geometric continuity according to visible requirement.
- Control corners/cusps intentionally; smoothing every join erases graphic accents. Set corner treatment by angle, scale, inside or outside role and animation state, and open or sharpen small inside corners that one universal radius would fill.
- Preserve path landmarks/attachments under procedural edits.

## Handle orientation along paths

- Frenet frames can become unstable near zero curvature; parallel transport/reference-up methods may be more robust.
- Resolve banking/roll as authored control rather than accidental frame twist.
- Closed paths need orientation-frame closure as well as position.

## Inspect motion geometry

- Measure arc length, curvature, tangent changes and spacing.
- Check collisions/clearance and camera projection.
- Review actual motion; mathematically smooth paths can feel bland or stage poorly.

## Path mechanics

Arc length of a parametric curve \(C(u)\) is \(s(u)=\int_0^u\|C'(v)\|\,dv\). Constant increments of \(u\) do not imply constant increments of \(s\). Build a monotonic \(u\leftrightarrow s\) lookup/inverse when uniform spatial speed or equal spacing is required: sample the curve densely in \(u\), accumulate segment lengths into \(s\), and interpolate the inverse to find \(u\) for each wanted \(s\) (no local tool resamples a spline; `scripts/curve_arclength_profile.py` checks the spacing of the result).

Curvature in 3D can be monitored as \(\kappa=\|C'\times C''\|/\|C'\|^3\). High curvature combined with high speed demands larger centripetal acceleration and may need retiming. For orientation, parallel-transport frames avoid many Frenet-frame flips near low-curvature or inflection regions; explicitly correct accumulated twist on closed paths.

## Failure modes to catch

- Constant t increments assumed constant speed.
- Frenet frame flips on straight/inflection regions.
- Closed position path with orientation twist at seam.
- Over-smoothing intentional corners.

## Completion checks

- [ ] Path/time parameterisation are separate.
- [ ] Orientation frame rule is robust and loop-aware.
- [ ] Curvature/spacing/collision tested where relevant.

## Construct a stable transported orientation frame

For a sampled 3D path, estimate a usable tangent at each sample and choose an initial reference/up vector that is not parallel to the first tangent. Project that reference into the plane normal to the tangent, normalise it, and derive the third axis by cross product.

As the tangent changes, transport the prior normal by the smallest rotation that carries the old tangent to the new tangent. Re-orthogonalise the frame at every sample. When consecutive tangents are nearly identical, retain the previous normal rather than constructing an unstable rotation axis. When they are nearly opposite, choose an explicit fallback axis and treat the reversal as a deliberate path event.

Apply authored bank/roll after the transport frame has been established. This separates intended roll from frame construction.

For a closed path, compare the final transported normal with the starting normal after returning to the same tangent. If a residual twist remains, distribute a corrective roll gradually around the loop or place the correction in a chosen low-salience interval. Position closure alone is not orientation closure.

Inspect the resulting frames on a visible asymmetric object. A mathematically continuous frame may still create an undesirable bank through a camera-critical turn, so preserve a local roll override when the shot needs it.

## Diagnose joins by the continuity the design actually needs

At a cubic or spline join, separate positional continuity from tangent direction, derivative magnitude and curvature. A deliberate graphic corner can be correct at C0 while a reflective product rail may need much stronger tangent/curvature continuity.

Use `scripts/bezier_join_continuity.py` for cubic Bezier endpoints. Pair its numeric result with curvature-comb, zebra/reflection or rendered highlight inspection when surface flow matters. Do not force C2 simply because it is a higher label. When simplifying a curve, keep the endpoints and curve events the shape needs, remove redundant controls and move only the handles that fix the visible defect; compare shape and editability, not node count.

## Local tools

- `scripts/path_frame_builder.py` constructs parallel-transport orientation frames with authored roll and optional closed-loop twist correction.
- `scripts/bezier_join_continuity.py` separates C0, G1, C1 and curvature matching at cubic joins.
- `scripts/curve_arclength_profile.py` diagnoses polyline length and sample spacing; it is not a spline resampler.
