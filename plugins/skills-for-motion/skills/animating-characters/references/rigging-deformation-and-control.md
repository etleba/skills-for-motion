# Rigging, Deformation and Control

> **Load when:** rig structure, animator controls, IK/FK, space switching, skinning, corrective deformation, retargeting or interchange determines what performances can be authored safely.

## Design the rig from performance tasks

List the actions the asset must actually perform before designing the control hierarchy. Include locomotion, planted contacts, handoffs, facial ranges, prop interaction, extreme silhouettes, deformation accents and any required view-specific cheats. A technically complete hierarchy that makes the required acting difficult is a failed rig.

Separate three layers:

- **animation intent:** the controls an animator needs to pose, time and revise the performance;
- **mechanical solution:** constraints, IK, drivers, deformation graphs and helper systems;
- **delivery representation:** the subset that can be baked or exported downstream.

Keep animator-facing controls stable and interpretable while allowing the internal solution to change. Do not expose implementation complexity as the control vocabulary.

## Establish coordinate and ownership contracts

Record units, handedness, up axis, rest pose, local axes, joint orientation conventions and frame/timebase before retargeting or interchange. Convert between bases once through an explicit transform rather than correcting individual controls by eye.

Every animated value needs one authoritative owner. A control, constraint and downstream cache must not all attempt to own the same transform simultaneously. Identify where world, character, prop and local spaces become authoritative through the shot.

For quaternion rotations, treat `q` and `-q` as the same orientation. Keep samples in a consistent hemisphere before interpolation when shortest-path behaviour is intended, but retain explicit authored turn direction when a multi-turn or long-arc action is meaningful.

## Build space switches without pops

At a space change, preserve the controlled object's world transform first. Compute the new local transform relative to the incoming parent/space, then switch ownership. A visually matching position with a changed orientation, scale or velocity can still pop one frame later.

For hand-to-prop, prop-to-world or IK/FK transfers:

1. sample the world transform immediately before the switch;
2. establish the new parent or constraint space;
3. solve the local offset that reproduces the sampled world transform;
4. preserve the relevant contact and orientation target;
5. inspect the next frames for velocity or pole-vector discontinuity;
6. bake only after the handoff is visually and mechanically stable.

Use `scripts/space_switch_preserve.py` when the task can be expressed as 4x4 transforms. The tool computes transform preservation; it does not choose the correct performance space.
## Treat skin weights as performance structure

Validate influences against the actual deforming joint set. Reject unknown joints, non-finite weights and invalid negative influence unless the deformation system explicitly supports signed weights. A numerically valid sum does not prove useful deformation.

When the receiver limits influences per point, prune deliberately:

- sort by absolute contribution only after confirming the sign convention;
- preserve influences that control a required fold, twist or contact even when they are not globally large;
- remove the least consequential support first;
- renormalise the remaining weights when the receiver expects a unit sum;
- detect vertices whose support becomes zero;
- compare the changed skin in representative stress poses, not only in bind pose.

If pruning causes visible error, raise the receiver limit, revise the weighting region, add a helper/corrective mechanism, or preserve a richer deformation representation. Do not silently accept a lower influence count as success.

Use `scripts/skin_weight_repair.py` to inspect, optionally prune and renormalise explicit influence maps. It stops with an error on a non-finite weight or a negative weight on a valid joint (there is no signed-weight option), but it removes an unknown joint from the vertex and lists it in `removed_invalid` instead of rejecting the map, so read that list and correct the joint names at the source; `valid_joints`, `max_influences`, `min_weight` and `fallback_joint` in its input set the rules. Its output must still be tested on the actual deformed asset. It prunes by weight size alone and cannot protect a small influence that controls a required fold, twist or contact, so after it runs compare those regions in the stress poses and restore such an influence by hand or raise `max_influences`.

## Design deformation around stress poses

Test shoulders, hips, elbows, knees, wrists, jaw, eyelids and other high-change regions through the extreme poses the performance requires. Inspect silhouette, volume, crease placement, twisting and contact clearance. Classify each poor surface transition in those poses before choosing the fix: a bend too broad or too tight, a crease too sharp or too soft, a pinch inside the joint, a hard break where two forms should blend, or an overlap where one form should slide over the other. Then redistribute the transition (spread or tighten the weights and edge flow, move the crease to where the construction puts it) so it supports the form at the shot scale and in the style.

Choose the correction at the earliest representation that owns the failure:

- topology/edge flow when the surface cannot bend cleanly;
- weight redistribution when support is wrong;
- helper joints or dual-quaternion/linear-blend choice when twist/volume behaviour is wrong;
- corrective shapes or specialised deformers for pose-specific residuals;
- animation correction only when the failure is genuinely shot-specific.

Preserve critical masses, articulation gaps and identity motifs through exaggerated poses. A corrective shape should enter and leave through a deliberate range; inspect the transition, not only the peak pose.

## Respect topology and attribute meaning

Topology reuse is valid only when related assets still support their distinct proportions and performances. Inspect boundary/non-manifold conditions, duplicate or degenerate elements, winding and deformation foldovers when they affect skinning or downstream interchange.

Track the domain of performance-critical attributes. A joint weight, corner normal, vertex colour, face material, curve value or per-instance identity cannot be transferred by the same rule. When geometry changes, decide whether an attribute is copied, interpolated, reconstructed or invalidated. Preserve identity-bearing data separately from smoothly varying values.
## Retarget through contacts and control spaces

Retargeting is not a skeleton-name copy. Before transfer, reconcile source and target rest pose, scale, basis, hierarchy and control semantics. Then identify the relationships the performance cannot lose: planted feet/hands, gaze target, root travel, weight shift, prop attachment and major silhouette.

Solve target contacts in world space during their active phases. Root translation and limb configuration may need to change because target proportions differ. Preserve the contact relation first, then restore the source pose's readable direction and rhythm as far as the target permits.

When a target limb cannot reach the source contact without an implausible pose, choose explicitly among root adjustment, contact relocation, timing change, reach exaggeration or a different staging solution. Do not hide an impossible reach in joint-angle copying.

Use `scripts/performance_retarget.py` for declared kinematic-chain retargeting with protected contact targets. Inspect the solved result for pole direction, joint limits, weight transfer and silhouette.

## Bake and interchange according to what must survive

Choose the exchange representation from the features the receiver actually needs. Custom constraints, procedural deformers, drivers and animator controls may not survive interchange even when transforms do.

Before baking, list what downstream requires: world transforms, local transforms, joint animation, blend shapes, deformed geometry, contact events, camera relation, time samples and edit handles. Bake unsupported behaviour at sufficient temporal resolution while preserving the editable source rig separately.

After export, reimport or inspect the receiving representation and compare:

- rest orientation and scale;
- world-space contacts and prop attachments;
- rotation continuity, including quaternion sign handling;
- deformation through stress poses;
- facial and shape-key ranges;
- frame rate, sample timing and first/last visible states.

Do not infer successful interchange from file creation. The receiver's reconstructed performance is the thing that must match.

## Failure signatures and recovery

- **Control works only in bind pose:** redesign from the required performance task and stress poses.
- **Space-switch pop:** preserve the complete world transform at the ownership change, then inspect the following velocity/orientation.
- **Foot or hand drift after retarget:** solve contact/root relationships before local joint matching.
- **Collapsed bend after export:** inspect influence pruning, topology and unsupported deformers rather than compensating with animation keys.
- **Unexpected long rotation:** normalise quaternion hemisphere or preserve an explicit authored turn representation.
- **Correct numbers, poor deformation:** move from scalar validation to stress-pose comparison and repair the owning deformation layer.
- **Bake cannot be revised:** return to the editable source, correct upstream, then rebake rather than sculpting an accumulating downstream patch.
## Deterministic aids

- `scripts/rig_hierarchy_lint.py` checks a hand-written JSON description of the rig (see `assets/rig-control-graph.schema.json`) for missing parents, parent cycles, control nodes missing a field you list in `required_control_fields`, constraint endpoints that name no node, and space switches that lack a from or to space, a frame or time, or `preserve_transform: true`. It reads no scene file, pose or transform, so it cannot see a pop; judge that on the frames after the switch (step 5 of the space-switch procedure) and with `scripts/space_switch_preserve.py` and `scripts/pose_motion_metrics.py`.
- `scripts/space_switch_preserve.py` computes local transforms that preserve a world transform across a declared parent-space change.
- `scripts/skin_weight_repair.py` validates influence maps and can prune/renormalise them under an explicit receiver limit.
- `scripts/performance_retarget.py` solves declared kinematic chains around protected contacts for performance retargeting.
- `scripts/contact_phase_audit.py` finds the stretches where each sampled hand or foot point is at contact height and measures its planar drift inside them, so run it on retargeted or baked tracks and compare with the source; it infers contacts from height and does not know which are required.
- `scripts/pose_motion_metrics.py` measures kinematic discontinuities and declared contact sliding in sampled 3D joint data.

## Completion checks

- [ ] Rig controls are derived from actual performance tasks.
- [ ] Units, basis, rest pose, local axes and transform ownership are explicit.
- [ ] IK/FK and space switches preserve the intended world-space state without a visible pop.
- [ ] Skin influences satisfy receiver constraints without sacrificing stress-pose deformation.
- [ ] Critical masses, gaps and joint folds survive the required pose range.
- [ ] Retargeted performance preserves contacts, gaze, weight transfer and readable pose relationships.
- [ ] Quaternion interpolation does not introduce accidental long rotations or sign jumps.
- [ ] Baked/exported performance has been checked in the receiving representation, not inferred from successful file creation.
## Keep path-oriented controls stable through difficult tangents

When a prop, gaze frame, appendage control or body orientation follows a path, choose an explicit forward/tangent direction and a stable up/reference frame. Detect places where tangent and reference become nearly parallel, then transport the previous orientation or change reference deliberately instead of allowing an uncontrolled flip.

Treat roll/bank as an authored performance dimension. On closed paths, inspect orientation closure as well as position closure so a loop does not return to the same point with an unexpected twist. Keep path shape separate from progress along it: fix the path first, then time the movement along it, so retiming does not bend the path. Check the path as the final camera sees it: run `scripts/arc_path_audit.py` on the projected screen positions (a `max_step` value in its input flags steps longer than that distance, and it reports curvature and turn reversals), and correct a kink, a drifting pivot or a path that flattens into a line by moving the pivot or control, or by restaging.

## Use shot-specific corrections with bounded falloff

A non-destructive pose or cache correction is appropriate when the failure is genuinely local to a shot, camera or small temporal range. Define its spatial influence, temporal entry/exit and the controls or geometry it may change. Inspect the correction before, during and after its peak and through neighbouring poses.

If the same correction is required repeatedly, move it upstream into topology, weights, rig controls, a corrective deformer or the source performance. Do not accumulate downstream patches that silently redefine the character.
