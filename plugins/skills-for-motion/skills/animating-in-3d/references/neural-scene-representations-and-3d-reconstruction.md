# Neural Scene Representations and 3d Reconstruction

> **Load when:** reconstructing or manipulating spatial scenes from imagery/video using radiance fields, Gaussian splats, learned surfaces or other neural representations.
## Choose representation by task

- NeRF/radiance-field methods suit view synthesis/continuous fields; Gaussian splats provide explicit primitives and fast rasterisation; meshes remain strong for topology/editing/simulation; point/depth/implicit representations serve other constraints.
- Do not route to a neural representation when exact topology/rigging/physics is the primary deliverable.
- Consider capture density, camera calibration, dynamic content and target editability.

## Build reliable reconstruction inputs

- Calibrate camera poses/intrinsics/distortion; consistent exposure/white balance helps appearance optimisation.
- Mask/segment moving distractors when reconstructing static scenes.
- Scale/coordinate registration matters if combining with authored 3D.

## Evaluate beyond training views

- Use held-out views/trajectories and inspect floaters, holes, view-dependent artefacts, thin geometry and distant regions.
- Metrics such as PSNR/SSIM/LPIPS are diagnostics; motion-design usability includes editability/stability.
- Check rendering at intended camera speed for popping/splat alias.

## Convert/hybridise when needed

- Extract mesh/depth/points or keep neural background while inserting deterministic geometry.
- Separate camera and dynamic object representation for controlled motion.
- Preserve capture/model version and coordinate transform in production handoff.

## Representation trade-offs

Radiance fields represent a continuous function of position/direction and excel at novel-view appearance, but topology and direct editing are implicit. Gaussian splatting uses explicit anisotropic primitives with position, covariance, opacity and appearance coefficients, enabling fast rasterisation and more direct primitive editing. Meshes remain preferable when exact surfaces, UVs, rigging, collisions or downstream DCC interoperability dominate.

Evaluate reconstruction on a held-out camera trajectory, not random training-adjacent images only. Monitor temporal popping, floaters, thin structures and scale drift. When combining reconstructed and authored assets, solve one transform into a known world coordinate system and retain the transform with the asset.

## Failure modes to catch

- NeRF chosen for a task requiring clean deformable mesh.
- Training-view quality mistaken for novel-view robustness.
- Bad camera calibration compensated by blurry geometry.
- Neural scene used as factual geometric measurement without validated scale/accuracy.

## Completion checks

- [ ] Representation matches edit/render/control requirements.
- [ ] Held-out camera path inspected.
- [ ] Coordinate/calibration and conversion/hybrid plan are explicit.

## Operate a radiance-field route deliberately

A radiance-field workflow requires calibrated observations and a viewing region, not merely a model name. Prepare camera intrinsics/poses, image orientation and exposure assumptions; define train/held-out views; optimise the field using an external backend suited to the representation; then render the camera path the motion actually needs.

Inspect held-out views, thin structures, transparency, specular regions, floaters and areas outside observation coverage. Treat the field as an appearance/view-synthesis representation unless an explicit geometry extraction or proxy step supplies the surface needed for collision, rigging or conventional interchange.

When the intended edit is local geometry rather than camera motion, compare extracting a proxy/mesh with rebuilding the element explicitly. Do not keep a neural field as the production representation simply because it was used to reconstruct the source.

## Operate a Gaussian-splat route deliberately

A Gaussian scene represents explicit anisotropic primitives with position, scale/covariance, orientation, opacity and appearance. Preserve which primitive attributes are editable and whether primitive identity remains stable through the intended operation.

After fitting with an external reconstruction backend, inspect splat coverage and behaviour through the target camera path. Look for holes, overgrown primitives, unstable thin regions, view-dependent colour and popping. Primitive persistence is not automatically semantic object correspondence; group or anchor meaningful objects explicitly before retiming or local edits.

If the next stage needs surface collision, UVs or watertight geometry, build an explicit proxy rather than pretending the splat cloud supplies those properties.

## Use SDF or implicit surfaces when continuous shape operations matter

Define the field convention and scale before extracting a surface. Choose the isovalue, spatial resolution and bounds deliberately; sample densely enough to preserve the shape features needed by the motion, then extract a mesh or other explicit proxy when the receiving operation requires one.

Inspect topology, thin features and surface position after extraction. Re-run the relevant collision, deformation and shading checks on the explicit result because a smooth field does not guarantee a usable production mesh.

## Keep learned volume stylisation spatially coherent

When a learned volume or reconstructed scene is stylised, apply or fit the treatment over the range of views the shot will actually use and preserve the resulting spatial representation for reuse. Independent per-view image stylisation can look convincing frame by frame while failing to define one coherent 3D treatment.

Use a prompted or learned segmentation mask only as a candidate region for local reconstruction/stylisation. Refine omitted thin parts, occlusions and wrongly selected neighbours before modifying the spatial representation, then inspect the edited region from views that were not used to define the mask. Keep the original observation available so invented volume or identity changes remain detectable.
