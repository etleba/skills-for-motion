# Plate Camera Matching

> **Load when:** rendered or drawn elements must share the projection and movement of filmed footage (a plate): recovering a camera from surveyed points or lines, applying on-set lens data, handling lens distortion, registering images, deciding between a 2D attachment and a 3D camera, or checking whether a reconstructed or learned scene can support the shot's camera path.

## Contents

- Pick the level of match
- Gather the on-set data first
- Solve a camera from surveyed points
- Solve focal length and horizon from lines
- Lens distortion
- Registering images and tracking
- Reconstructed and learned scenes
- Apply the camera and prove the match
- Failure signatures
- Completion checks

## Pick the level of match

Name what the inserted element needs from the plate:

- **A 2D attachment:** a graphic that follows a point, a plane or the frame (a tracked label, a stabilised crop). Optical flow, point tracking and planar registration give this. They describe image motion; they cannot tell a camera translating from one rotating, so they cannot place a 3D object in depth or give correct parallax.
- **A planar registration:** a flat surface or a distant scene related by a homography; a robust fit from matched points aligns plates, bursts or tracked graphics.
- **A 3D camera:** rendered elements with real perspective and parallax. This needs a camera solved from the plate's geometry (surveyed points, lines, or a tracker and structure solve), and the on-set lens data.

Choose the lowest level that meets the shot. A 3D camera asked of a plate that only supports a 2D track slips; a 2D attachment on a shot that parallaxes slides.

## Gather the on-set data first

Record before solving: focal length and whether it was a zoom or a prime, the filmback (sensor size and any crop), plate resolution and pixel aspect, camera height and tilt, the focus distance (lenses breathe), frame rate and shutter, any stabilisation or reframing applied after capture, and anything surveyed (a measured set, a checker or a known object in frame). Known quantities are fixed in the solve; leaving them free spends the plate's information on things you already know.

## Solve a camera from surveyed points

`scripts/camera_solve.py resect survey.json` recovers the camera from points with known 3D positions and their positions in the image.

```
python scripts/camera_solve.py resect survey.json --output solve.json
```

The input has `image_size`, `points` (each with `world` metres, `image` pixels and optionally `holdout: true`), and the lens: `focal_mm` with `filmback_mm` (or `fx` in pixels) when it is known, nothing when it is not. Optional `distortion` coefficients (removed from the image points first) and `max_residual_px` (default 2).

- **Known lens:** a pose-only solve from four or more fitted points. Coplanar points are fine here (a measured floor grid, a wall, a card in frame): the solve starts from the plane's homography and is refined on reprojection error.
- **Unknown lens:** a linear solve, then a decomposition into focal length, principal point and pose, refined by least squares on reprojection error. It needs six or more fitted points that are not all in one plane; coplanar points cannot fix the focal length and the script refuses them. Add off-plane points or give the lens.
- **Held-out points:** mark some points `holdout`; they are left out of the fit and reported as `rms_holdout_px`. A fit that reprojects the fitted points but not the held-out ones has memorised its survey (`holdout-residual-high`).
- **Bounded fit:** fix what is known (filmback, on-set focal), start from the linear solution, compare residuals in pixels across all points rather than reading one total, and look at which parameters moved. Focal length and camera distance trade off in a narrow field: a solve that moves both a lot is ambiguous; constrain one with on-set data.
- **Where the points sit matters:** spread them over the frame and through depth, and include points near where the element will be inserted. A low average residual that comes from points elsewhere can hide visible slipping at the insertion.

The report gives `position`, `rotation` (this Skill's convention: the camera looks down -Z, +Y up, quaternion [w, x, y, z], camera to world), `fx_px`, `principal_point_px`, per-point `residual_px`, `rms_fit_px`, `rms_holdout_px` and, when you give `filmback_mm`, `focal_mm_horizontal_fit`. Warnings: `residual-high`, `holdout-residual-high`, `skew` (the linear solve found pixel skew, so the measurements are inconsistent) and FAIL `points-behind`.

## Solve focal length and horizon from lines

With no survey but straight lines along known directions (the edges of a building, a floor grid), `scripts/camera_solve.py vanishing lines.json` finds the vanishing point of each group by least squares and, from two orthogonal directions, the focal length (the principal point is taken as the image centre, or from three directions with `principal_from_three`), the horizon's roll and the camera's tilt.

- Group segments by world direction (`groups`, each with `id` and `segments` of two points), at least two segments each, and name the orthogonal pair (`orthogonal_pair`) when more than two groups exist.
- Detect lines with a support threshold chosen for the geometry: enough length or votes that a line is a real edge, few enough that short real edges survive. Remove lens curvature first or the lines are not straight, and discard lines that are not along a world axis.
- FAIL `not-orthogonal` means those two directions cannot be orthogonal for any focal length, so the grouping is wrong. WARN `need-two-directions` means the grouping did not give two finite vanishing points.

## Lens distortion

A solve assumes straight lines stay straight. `scripts/camera_solve.py distortion distort.json` applies the radial-and-tangential model (`k1`, `k2`, `k3`, `p1`, `p2`) to points in either direction (`distort` and `undistort` lists), reports the displacement at the corners and the overscan that undistortion needs to keep the corners (`overscan_to_keep_corners`), and with `--stmap-dir` writes an ST-map: a `.npy` of the source pixel for every output pixel, plus 16-bit S and T PNGs (S = x / width, T = 1 - y / height, bottom-up). The spec key `stmap` is `undistort` (the default: for each clean pixel, where to read in the distorted plate) or `redistort` (for each distorted pixel, where to read in the clean render).

Route: undistort the plate (or solve with the distortion given), render and composite the elements on the undistorted plate, then redistort the composited result, or redistort only the elements, so the plate's own grain and sharpness are not resampled twice. Match the overscan, the lens-distortion model and the resampling between the solve and the render, because mismatched distortion makes straight edges bow and elements slip toward the corners.

## Registering images and tracking

- **Robust registration from matched points:** a homography fitted with RANSAC, then inspecting the inliers, the residual structure and the regions the model cannot align (anything not planar or not distant). `scripts/projection_mapping.py homography` is this fit: put the matches as an output's `correspondences` with `ransac_px` and a `venue_id`, `content` and `outputs` size; the report lists inliers, outliers and residuals.
- **Optical flow:** estimates local image motion. Check occlusion, weak texture and inconsistent displacement before using the field to align or stabilise; its output is 2D.
- **Coarse to fine:** when the camera moves a long way between frames or images, match on a pyramid: low-pass and reduce, find the large displacement on the coarse level, then refine on finer ones. Matching only at full resolution loses large motions and finds false ones.
- **Separate camera motion from scene motion:** before planning a 3D solve, decide which features are static and which move on their own. Track only static features, mask the movers, handle occlusion, and check where tracks drop out along the shot path; a track that disappears where the element will sit is the one that slips.
- **Other motion in the plate:** rolling-shutter skew, exposure changes and stabilisation alter the geometry; inspect intrinsics, distortion, pose, metric scale, shutter and stabilisation before assigning motion to the scene.

A tracker or optical-flow tool is outside this Skill's scripts. Use one from your compositing application, and bring its output back here as pose samples to check and convert.

## Reconstructed and learned scenes

When a scene is rebuilt from images (photogrammetry, a radiance field, Gaussian splats), choose the representation by the edit the shot needs: new views, geometry editing, relighting, collisions, occlusion or interchange. They differ; a representation that renders new views well may not give clean geometry.

- Calibrate camera and scale, and separate scene motion from camera motion, before anything else.
- **The captured region is the limit.** A radiance field synthesises views near the calibrated observations; far from them it invents. Plan the camera path inside the region the capture covers, and test views that were not in the capture.
- For splats, inspect coverage along the actual camera path, at its extremes first: holes, floaters and thin regions show where the path leaves the capture.
- Where the learned structure is uncertain, replace it with an explicit proxy or a 2.5D construction (`multiplane-stills-and-cutouts.md`).
- No script here measures capture coverage. Take the built pose samples (`scripts/camera_path.py build`), compute the distance and viewing angle from each to the nearest capture pose in a few lines of numpy, and record what you measured.
- Fitting physical parameters to trajectories visible in the camera needs a calibrated projection and views held out of the fit; otherwise the fit absorbs the camera's error.

## Apply the camera and prove the match

1. Build the camera block from the solve: a fixed pose is a `camera` with `orientation.mode: fixed` and the solved `rotation`; a moving shot is a set of per-frame solved poses given as `camera_samples`.
2. Check smoothness with `scripts/camera_path.py measure` (a per-frame solve jitters; smooth with locked anchors where needed, `smooth`).
3. Convert for the receiving application and verify the round trip with `scripts/camera_interchange.py` (`convert`, `bake`, `verify`; see `calibration-production-and-delivery.md`).
4. Project witness geometry (a known box, a ground grid) through the final camera, composite it on the plate, and step through the shot: at the near and far depths, at the insertion region and on the hardest frames (fast moves, motion blur, the edge of the frame). Look for slip, scale drift and edges that bow.
5. Match the plate's blur, grain, exposure and shutter in the render; geometry that matches with the wrong blur still looks inserted.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Element slides against the plate | 2D track used for a 3D shot, or solve poor where it sits | 3D solve; add points near the insertion |
| Element floats, wrong scale | focal and distance traded off, or zoom treated as dolly | fix the lens from on-set data; re-solve |
| Fit is tight but wrong away from the points | no held-out points | hold out; spread the points |
| Focal length absurd | coplanar or clustered points | off-plane points, or give the lens |
| Straight edges bow near the corners | distortion not removed or redistorted | undistort and redistort with the same model and overscan |
| Elements sharper than the plate | plate resampled twice, or no matched blur | redistort the elements; match grain and blur |
| Track jumps where an actor passes | movers contaminate the solve | mask them; re-solve |
| A tracker output drifts | rolling shutter or stabilisation in the plate | account for it or solve on a stable section |
| Splat view breaks at the extremes | path leaves the captured region | bring the path in; add a proxy |

## Completion checks

- [ ] The level of match (2D, planar or 3D) was chosen for what the element needs.
- [ ] On-set lens, filmback, height, tilt and stabilisation are recorded; known values are fixed in the solve.
- [ ] Held-out points reproject well, and the residual is small near the insertion region, not only on average.
- [ ] Distortion is undistorted and redistorted with one model and the overscan it needs.
- [ ] The solved camera is converted and verified round trip, and witness geometry holds through the hardest frames.
- [ ] Reconstructed scenes are used only inside their captured view region, with a proxy beyond.
