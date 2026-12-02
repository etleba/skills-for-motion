# Plate, Tracking and Compositing Integration

> **Load when:** 3D motion must match live-action/image plates or deliver render passes, mattes, depth, motion vectors or image sequences into compositing.

This workflow owns the **3D-side contract** with tracking and compositing. It does not replace a compositor or feature tracker. It ensures camera, geometry, render state and delivered pixels remain compatible with those downstream operations.

## Keep lens space explicit

Separate the physical/virtual camera model from image distortion. A common plate workflow is:

1. identify image orientation, frame/timebase and active image area;
2. estimate or obtain camera intrinsics and lens-distortion parameters;
3. undistort the plate into the space used for camera solving and 3D rendering;
4. solve/validate camera and scene scale in that space;
5. render CG through the matching pinhole/off-axis projection;
6. composite in the agreed space;
7. redistort the result to the delivery plate when required.

Do not let an incorrect camera pose compensate for unmodelled lens distortion. Rolling shutter, stabilisation, crop and image rescale can also change the effective observation and need explicit treatment when material.

## Use tracking evidence as a spatial constraint

When a feature or object track drives 3D placement, inspect inliers and residual structure rather than accepting a low aggregate error. A projective camera cannot explain independent non-rigid motion, rolling shutter or strong parallax from a wrong scene model.

Use stable landmarks distributed in depth and image position where possible. Separate camera solve, object solve and deforming-subject tracks. When a track drops out or swaps identity, preserve the last reliable state and re-establish correspondence rather than smoothing through the wrong feature.

A residual is a diagnostic, not a track solve. If the local runtime cannot estimate the track itself, require externally supplied correspondences/solve data and validate how the 3D scene consumes them.

## Deliver explicit render-space data

Choose passes from the downstream decision, not from habit. Useful outputs can include beauty, diffuse/specular components, emission, shadow, normals, world position, depth, object/material IDs, cryptomatte-like IDs, motion vectors and holdouts. Ask for ID mattes (cryptomatte-like) when compositing must isolate many objects or materials after render; check that each keeps anti-aliased edges and the same identity from frame to frame.

For every pass that matters, preserve:

- frame/time identity;
- camera/projection identity;
- colour/encoding interpretation;
- alpha association;
- units/space for depth, normals, position and vectors;
- object/instance identity when mattes or per-object edits depend on it.

Motion vectors must describe the same state transition as the rendered frame and shutter convention. Topology-changing or newly visible geometry can make a simple per-vertex vector insufficient.

## Treat alpha and edge colour as separate state

A straight/unassociated foreground stores colour independently of coverage. A premultiplied/associated foreground stores colour multiplied by alpha. Convert deliberately before filtering, blur, colour operations or compositing and preserve the intended output convention.

A correct matte does not guarantee a clean edge. Hair, smoke, motion blur or semitransparent surfaces may still contain unwanted plate colour. Despill should remove background contamination without neutralising genuine foreground colour. When later blur/filtering would pull an unsuitable transparent-border colour into the visible edge, extend plausible foreground RGB into the transparent region while leaving coverage unchanged.

Do not solve edge contamination by indiscriminately growing alpha. Coverage, edge colour and spill are different problems. When an element must be pulled from a plate, mark definite foreground, definite background and an uncertain band (a trimap), solve fractional coverage only in the band, and check spill, holes and fine strands over alternate backgrounds.

## Protect important form through effects and holdouts

Use 3D IDs, depth, normals, holdouts and effect masks to keep expression, contacts, brand marks or other identity-bearing regions readable when particles, volumes, glow or destruction pass over them.

For ethereal or volumetric subjects, a camera-dependent contour or simplified frontmost representation may be appropriate when self-overlap destroys the intended shape. Treat that as an authored view-dependent construction and test its camera limits.

When a reset or discontinuity must be hidden behind occlusion or darkness, restore every dependent state before it becomes visible again: geometry, shadow, reflection, trail, volume, motion vector and object ID. A hidden transform jump that leaks through a reflection is not hidden.

## Validate the delivered image sequence

Render explicit ordered frames with known canvas, channel depth, colour interpretation, alpha convention and presentation time. If a compositor requires another canvas or precision, convert into separate outputs and inspect the decoded result rather than overwriting the source sequence.

For thin lines, small highlights and high-contrast edges, compare native rendering with controlled higher-resolution sampling and down-filtering at the actual delivery size. Spatial supersampling cannot replace missing temporal samples, and excessive sharpening can create a different edge problem.

Use frame/file-size anomalies only to locate suspicious outputs. A different encoded size can reflect image complexity or keyframe structure, so inspect the decoded frame before declaring it missing or corrupt.

Register/overlay a revised render against its prior approved state where an unintended change is hard to see. The difference image locates change; it does not decide whether the change is an improvement. To hold a model to its design, overlay the posed render on the design drawing from more than one view, mark changes in mass, angle, spacing, asymmetry and gesture, and rebuild only what the correction needs.

## Preserve operation order

Filtering, alpha conversion, colour transforms, distortion, motion blur, denoising, matte operations and resampling do not generally commute. If moving one operation earlier or later might change the result, compare both orders on a representative moving edge or highlight rather than assuming equivalence.

Keep orientation/image metadata consistent with the stored pixels. After an orientation-normalising transform, update or remove stale metadata so another application does not apply the transform twice.

## Completion checks

- [ ] Plate orientation, camera model, distortion and scene scale are consistent.
- [ ] Tracking evidence is consumed in the space in which it was solved.
- [ ] Render passes have explicit colour, alpha, coordinate and time semantics.
- [ ] Matte, spill and transparent-edge colour are handled as distinct operations.
- [ ] The final decoded composite/sequence has been checked at representative moving edges, contacts and occlusions.

## Keep stylised surface and contour treatments attached to 3D causes

When a final look uses projected strokes, cards, rigged curves, hatching or boundary particles, choose the 3D attachment model from what must stay stable through camera and deformation.

- Use surface projection when the mark must travel with a specific material region. Preserve a stable surface coordinate or barycentric/UV-like attachment rather than reprojecting independently each frame.
- Use rigged curves or explicit contour geometry when the stroke must be directly animated, survive silhouette change or bridge regions that do not have a reliable surface parameterisation.
- Use camera-facing cards only when view dependence is intentional. Test edge-on and camera-transition cases so the treatment does not reveal its construction unexpectedly.
- For boundary particles or stamps, derive placement from visible contour/depth state, retain stable IDs where temporal correspondence matters, and separate density changes caused by projection from deliberately animated population changes.

For hatched or brushed shading, keep orientation tied to the intended cause: object/surface flow, curvature, material direction or a deliberately chosen image-space field. Combine that orientation with light/shadow information when the mark is meant to describe illumination. A screen-space hatch that ignores deformation or a world-space hatch that ignores the desired graphic framing are different failures. Build inked shade from solid dark masses into tapered line groups, varying width, spacing, length and direction with the turning form, and keep irregular clusters for texture; check at final size and in motion. For a brushed highlight or reflection, attach oriented stamp data to the surface so normals respond in brush-shaped patches, scaled by camera distance and focal priority.

Inspect these treatments in contour, normal/depth and final-composite views. Swimming, popping and wrong boundary ownership are 3D attachment problems even when the final correction is performed downstream. Where contours are broken for a drawn look, tie gap size, orientation and spacing to brush direction, material and light, and keep enough aligned fragments for the contour to read in motion.
