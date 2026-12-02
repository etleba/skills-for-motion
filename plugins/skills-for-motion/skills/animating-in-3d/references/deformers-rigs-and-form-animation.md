# Deformers Rigs and Form Animation

> **Load when:** using lattices, bend/twist/taper, bones, shape keys, morph targets, cages, procedural deformers, or non-character form animation in 3D motion design

## Choose deformation model by structure

- Rigid hierarchies for rigid pieces; skinning for articulated bodies; lattice/cage for broad form change; blend shapes for authored deltas; curve/path deformers for elongated forms; simulation for physically coupled response.
- Combine models in dependency order rather than stacking arbitrary modifiers.
- Define which deformations preserve volume, length, attachment or topology. For squash and stretch, deform along the travel or force direction about the contact point, choose whether projected area, volume or a deliberately changing mass is kept, and recompute the cross scales through the move from that choice.

## Build animator/agent-facing controls

- Expose semantic controls/targets and useful spaces, not raw implementation channels.
- IK/FK or space switching should preserve pose at switch boundaries.
- Keep deformation and transform controls separable enough to diagnose.

## Maintain form quality

- Check joints/twist, volume loss, pinching, normal/tangent behaviour, UV/texture distortion and self-intersection.
- Use corrective shapes/helper joints/dual-quaternion or custom deformation where the failure warrants it.
- Preserve identity landmarks under extreme forms.

## Bake/export intentionally

- Know which constraints/deformers survive downstream; bake animation/geometry caches when required.
- Keep source rig for revision and a clean downstream representation.
- Validate exported poses/time samples rather than assuming viewport equivalence.

## Failure modes to catch

- Modifier stack order creates unexpected deformation.
- Space/IK switch pops.
- Skinning collapses volume at hero joint.
- Exporter silently drops custom deformer/constraint.

## Completion checks

- [ ] Deformation model matches structural/material intent.
- [ ] Extreme poses and switching are continuity-safe.
- [ ] Downstream bake/export reproduces approved form.

## Preserve deformation influence under receiver limits

When skin or weighted deformation enters a 3D handoff, validate joint identity, finite/non-negative weights, normalisation and the receiver's influence limit separately from deformation quality. A numerically valid influence set can still collapse a bend or move the wrong mass.

If influences must be pruned, preserve the ones that support the required stress pose, renormalise the surviving set and then re-evaluate the deformation. Do not use influence count as a quality target by itself. `scripts/skin_weight_audit.py` locates numerical violations; performance-specific weighting choices remain outside this 3D-side diagnostic, while this workflow owns whether the resulting deformation survives the target scene/interchange representation.

## Test correction scope through time

For a shot-specific cage, lattice, sculpt or cache correction, declare the spatial region, time interval and camera scope. Inspect entry/exit frames and neighbouring poses so a local repair does not create a new transition defect. Promote recurring failures back into topology, weights, rig or deformer order instead of accumulating shot patches.

## Preserve correspondence through morphing

When one 3D form must become another, establish correspondence from meaningful parts before interpolating raw vertices. Protect outer contour, holes/counters, articulation landmarks, attachment points and other identity-bearing features through the intermediate states.

Choose compatible topology only when that correspondence remains useful. If a continuous vertex mapping creates folded, collapsed or semantically wrong intermediates, use staged topology change, multiple morph targets, a cage/implicit intermediate or an explicit cut/transition instead of forcing one blend.

For extruded or volumetric letterforms and graphic shapes, track the counters, joins, strokes and terminals that distinguish the source glyph or symbol. Apparent spacing and negative space must be checked through depth rotation and deformation, not only in the start and end projections.

## Preserve contacts and control meaning across retargeted 3D rigs

When performance is transferred to a rig with different proportions or control spaces, do not copy joint angles as though the skeletons shared the same geometry. Preserve the source rest/basis relation, identify planted contacts and important gaze/prop targets, solve target root and limb placement around those constraints, then restore the readable pose line and timing. For locomotion, keep the gait phase, the planted foot contacts, root travel and vertical motion, pelvis and shoulder counter-rotation and head stabilisation from the source, and check foot sliding and contact timing on the target at playback speed.

Performance-specific acting choices remain outside this 3D-side contract; this workflow owns the scene requirements that make the retarget geometrically valid: compatible rest transforms, target segment lengths, control-space definitions, contact coordinates and downstream hierarchy/bake conventions. Test unreachable targets explicitly rather than allowing the solver to stretch or drift silently. Before retargeting captured motion, remove capture noise channel by channel without smoothing away intended timing, asymmetry or accents; decide which channels stay authoritative (usually root and contacts) and where keys take over, and compare the cleaned motion with the source at speed.

## Separate driven motion from attached response

When secondary 3D parts follow a driven root or rigid control, decide which state is inherited directly and which should lag, oscillate or settle. Attachment position, stiffness, damping, inertia and authored phase are different controls; tune them at starts, reversals, contacts and stops where accidental synchrony or detachment is easiest to see.

Use a physical/simulated follower only when its response supports the required form and contact. If the attached part penetrates, overshoots a protected silhouette or settles on the wrong beat, change the attachment/response model or take over the critical interval rather than hiding the failure with motion blur.
