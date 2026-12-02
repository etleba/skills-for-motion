# 3d Interchange Baking and Handoff

> **Load when:** moving 3D motion among DCCs, engines, renderers, compositors or archives using glTF, USD, Alembic, FBX or baked caches

## Choose interchange representation

- Use native scene/USD for layered editable production, Alembic/geometry caches for baked deformation, FBX/glTF or other formats according to rig/material/runtime needs.
- Know what each format carries: hierarchy, transforms, skinning, morphs, cameras, materials, animation, custom attributes.
- Do not assume full semantic parity across DCCs.

## Normalise conventions

- Axis/up, handedness, unit scale, timebase, frame range, transform order, colour/material interpretation and texture paths.
- Apply conversion once at a controlled boundary.
- Preserve stable names/IDs.

## Bake only what must be baked

- Bake constraints/procedural/simulation when downstream cannot evaluate them.
- Retain editable source separately.
- Sample sufficiently for fast nonlinear motion; inspect interpolation downstream.

## Validate fresh handoff

- Open/import from a clean location.
- Compare bounds, key transforms/poses/camera, frame range and materials. Lint the declared conventions first with `scripts/interchange_manifest_lint.py --input manifest.json` (`format`, `units`, `up_axis`, `handedness`, `frame_rate`, `start_frame`, `end_frame`, `source_version`): it fails when one is missing and refuses a non-positive rate or a reversed range, but cannot confirm the exported file matches them.
- Check relative paths/assets/caches and no hidden build/research dependencies.

## Failure modes to catch

- Unit/axis conversion applied twice.
- Custom rig/deformer silently lost.
- Sparse bake changes fast action.
- Absolute local texture/cache paths.

## Completion checks

- [ ] Format selected from required semantics.
- [ ] Conventions/timebase documented.
- [ ] Fresh-import comparison passes representative frames.

## Choose what to bake from receiver capability

List the scene features the receiving application must reproduce: hierarchy, object transforms, camera, skeleton, shape keys, deformation, constraints, procedural motion, topology changes, materials, lights, instances, custom attributes and simulation caches. Compare that list with the interchange format and actual receiver rather than relying on a format name.

Keep supported editable controls live. Bake a constraint, procedural graph or unsupported deformer only when the receiver cannot evaluate it and the sampled result is sufficient for the intended revision path. Preserve the editable source separately.

Choose sample times from the motion, not simply one key per presentation frame. Fast transform changes, subframe shutter sampling or nonlinear deformation may require denser baking; stepped animation may require preserving holds rather than interpolating through them. A topology-changing sequence may need a cache or per-frame geometry representation instead of one fixed-topology animation track.

## Round-trip the result

A successful export is not established by writing a file. Reimport the interchange result into the intended receiver or an equivalent parser and compare:

- object and hierarchy identity;
- units, handedness, up axis and origin;
- transforms and camera projection;
- animation times and interpolation;
- deformation at stress poses;
- topology/material assignments where required;
- instance and custom-attribute semantics;
- start/end range and frame-rate interpretation.

Test at least one nontrivial animated state in addition to the neutral frame. If the receiver changes a supported representation, decide whether to adapt the export, bake more state or document a genuine receiver limitation.

## Keep source time and topology semantics explicit

State whether frame ranges are inclusive, what a time sample means and whether missing samples interpolate or hold. If topology changes, record the change boundary and do not imply vertex correspondence across incompatible states.

An interchange manifest is useful for declaring conventions, but it cannot substitute for the actual bake/export and round-trip comparison.

## Local TRS baking

When the receiver needs sampled transforms rather than the source controller, use `scripts/transform_bake_sampler.py` for explicit translation, quaternion rotation and scale tracks. Choose the receiver frame rate/range from the actual handoff and inspect whether nonlinear or fast motion needs denser source keys before baking.

The tool uses linear translation/scale interpolation and shortest-path quaternion SLERP. It does not bake constraints, blend shapes, vertex caches, topology changes, materials or a DCC file. Those require the actual source/receiver backend. Use this local operation to make the transform-sampling part concrete without confusing it with a full exporter.

Pair transform baking with `scripts/quaternion_continuity_audit.py` when source quaternion signs or sample timing are suspect, and with `scripts/coordinate_basis_convert.py` when the receiver uses a different scene basis or unit scale.

## Reconform 3D state when the editorial cut changes

When a shot is trimmed, moved, replaced or retimed, identify the exact old and new cut ranges before shifting 3D keys or caches. Preserve shot/clip identity, source handles, camera relation and the timebase used by any simulation or baked deformation.

A trim may expose previously unseen handles; a retime can invalidate simulation velocity, shutter sampling or a frame-indexed cache even when transforms still line up. Re-evaluate the first/last visible 3D state, camera motion, contact/effect events and any source-time mapping at the new boundaries.

Do not blindly offset every 3D channel by the edit delta. Distinguish shot-relative animation, source-media-relative tracks, world/event timing and stateful caches. Turn over the revised 3D only against the exact conformed cut that will consume it.
