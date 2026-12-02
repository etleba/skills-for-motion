# Calibration, Production and Delivery

> **Load when:** a camera, lens or framing must leave this Skill intact: moving a camera between applications, baking it for a receiver, following an edit that changes shot ranges, retiming cached motion, reviewing on the target engine or display, planning a physical stop-motion camera lock, or writing the lens, coordinate and format assumptions every later step depends on.

## Contents

- Write down the contract
- Convert once: basis, units and camera axes
- Bake at the receiver's rate
- Verify the camera that arrived
- Which camera wins
- Follow the edit
- After a retime
- Review on the target
- Realtime cameras
- Physical stop-motion camera
- Delivery
- Failure signatures
- Completion checks

## Write down the contract

Before delivery work, record what every later step will assume. These are the sections of the worksheet (`assets/directing-cameras-production-template.md`):

- units, up axis, handedness and the camera's axes (this Skill: metres, +Y up, right-handed, a camera that looks down -Z);
- projection, focal length, filmback, gate fit, film offset, frame size and pixel aspect;
- frame rate, shutter angle and phase;
- delivery frame, safe regions, reserved regions, crops for other aspect ratios and output sizes;
- the representative conditions to review under (display, distance, venue, engine).

A lens recorded as only a focal length is not recorded: the filmback and the gate fit decide the field of view, and an application that fits the filmback differently changes the framing. Say which dimension fills which.

## Convert once: basis, units and camera axes

Convert between applications by one deliberate transformation of the world, not by fixing objects by eye. `scripts/camera_interchange.py convert convert.json` applies a basis change, a unit scale and a camera-axes change to camera samples, and carries the lens across filmbacks.

```
python scripts/camera_interchange.py convert convert.json --output converted.json
```

Input: `samples` (each with `time`, `position`, `rotation` as a camera-to-world quaternion [w, x, y, z], optionally `focal_mm`), `basis` (a 3x3 orthonormal matrix: axis swaps and sign flips; unit changes go in `unit_scale`), `source_axes` and `target_axes` (`opengl`: looks down -Z with +Y up; `opencv`: looks down +Z with +Y down), `source_lens` and `target_lens` (the field of view is kept on the fitted dimension, so a different filmback gets the focal length that frames the same view), `frame`, and `check_points`.

- A basis with a negative determinant flips handedness; the camera's own axes flip with it, and the report names the resulting convention (for example, a left-handed engine). A conversion that does not give a proper rotation is refused.
- `check_points` (world points) are projected through the source camera and the converted camera; any difference above `tolerance_px` (default 0.01) is a FAIL `projection-changed`. Always include check points, including ones near the frame edges and at different depths.
- Check orientation, scale and nested motion after conversion. Pivots, normals and parent-child relationships carry meaning that a position-only conversion does not preserve.

## Bake at the receiver's rate

When the receiver cannot evaluate the source's procedures (constraints, expressions, look-at, a spline type it lacks), sample the camera at the receiver's frame rate and keep the editable source.

```
python scripts/camera_interchange.py bake bake.json --output baked.json
```

Input: `fps`, `frame_range`, `handles` (frames added at each end), `time_offset_s` (source time of frame f is f / fps + offset), `position_keys`, `rotation_keys` and optional `focal_keys` (each `{time, value}`), `drop_frame` (only at 29.97 and 59.94), and `max_rotation_step_deg`. Position and focal interpolate linearly, rotation by shortest-arc slerp on one quaternion hemisphere.

- The report lists every frame with its timecode, whether it is a handle, and the pose; the largest per-frame position and rotation steps; and `max_key_error_deg`, how closely the baked frames reproduce the original keys. A turn per frame above `max_rotation_step_deg` warns `fast-rotation-per-frame`: the receiver's interpolation can cut corners, so bake at a higher rate or with subframes.
- Keep the editable source beside the bake and say which is authoritative. Reimport the bake and compare, below.

## Verify the camera that arrived

`scripts/camera_interchange.py verify verify.json` compares two camera sample sets (the source and the reimport) by projecting check points through each, frame by frame.

Input: `lens_a` (and `lens_b` if it differs), `frame`, `samples_a` and `samples_b` (position and rotation per frame, optionally `focal_mm`), `check_points`, `tolerance_px` (default 0.5) and `max_offset_frames` (default 3).

- FAIL `projection-differs`: the cameras project the points differently by more than the tolerance; the report gives the worst frame.
- FAIL `frame-offset`: the second camera matches best when shifted by whole frames. The offset means `samples_a[i]` matches `samples_b[i + offset]`. This is the signature of an off-by-one reconform, a handle counted twice or a start-frame convention (0 or 1) that differs.
- Run it at the end of any hand-off, on the frames the shot uses, and attach the result to the delivery.

## Which camera wins

A reusable scene can carry several opinions about a camera: a base, a shot override, a variant, a referenced asset, a deferred payload. Keep stable object identities, decide which opinion wins before the override is applied, and reconcile time samples and offsets (a layer with its own time offset moves the camera's keys). Then verify the camera that results, by reprojection, not by reading the layer stack.

## Follow the edit

When the editorial cut changes, camera shots must follow:

- keep the camera ranges tied to shot identities, not to absolute frames;
- read the cut's exact frame and timebase semantics (frame rate as a rational, drop or non-drop, whether the range end is inclusive, the first frame number);
- compare the old and new cuts as trims, moves, replacements and retimes, and migrate each shot's camera range accordingly;
- bake with handles that cover the new range, set `time_offset_s` for the new start, and run `verify` against the previous bake across the boundary frames.

Check the first and last frames of every changed shot at the new range, where an off-by-one hides.

## After a retime

Retiming cached or simulated motion changes more than speed. Revalidate every camera beat (an impact the camera hits, a reveal) and the motion blur: blur length follows the shutter and the speed, so a slowed shot needs a different shutter or more samples (`lenses-depth-of-field-and-shutter.md`), and velocity-dependent effects must be recomputed. Run `scripts/camera_path.py measure` on the retimed samples, and compare the speeds with the original.

## Review on the target

Judge appearance on the engine, platform and display the work will play on, because field of view, aspect, temporal sampling, level of detail, streaming and display modes all differ from an offline preview. Sweep the conditions that change the picture (light, distance, resolution scale, frame rate) and look at the real result. A preview in the authoring tool shows geometry and timing roughly; it does not show how the target presents them.

## Realtime cameras

In a realtime or interface camera, move it with compositor-friendly transforms (translation, scale, rotation, opacity of whole layers) rather than properties that force layout or repainting; trace the animated property through the target's pipeline, check where the cost lands and choose an equivalent implementation if it drops frames. Measure frame intervals on the real device (`camera_path.py measure` reports uneven intervals), not an average.

## Physical stop-motion camera

For a frame-by-frame shot filmed under a physical camera:

- lock the camera and lens: focal length, focus, aperture, exposure and white balance fixed, the camera mounted so it cannot drift;
- shoot a registration chart or fixed marks at the start and at the end (and when the setup is touched);
- shoot calibration, hold and extreme-position tests before the real take;
- measure drift on declared stable points separately from intended object movement: fit each frame's stable points to the first frame with the robust planar fit (`projection_mapping.py homography`, with `ransac_px`, the marks' positions in the first frame as `content` and in the later frame as `output`) and read translation, rotation and scale separately from the fitted matrix, so deliberate boil or movement is not mistaken for the camera moving;
- keep enough physical reference (the chart frames, the notes, the settings) to diagnose flicker, continuity errors and reshoots.

## Delivery

State what is delivered and how it was produced: the frames or camera data (with the frame range, rate and timecode), the warp and blend maps for a venue, the worksheet, the commands run and which checks did not run (NOT RUN). Deliver exactly the candidate that was reviewed.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| The framing changed in the other application | filmback or gate fit differs | `convert` with the target filmback; check points |
| Everything is mirrored | handedness not handled with the camera axes | `convert`, read the convention it reports |
| The camera is a frame early or late | reconform or start-frame convention | `verify`; fix the offset |
| The camera cuts a corner in the receiver | rotation per frame too large | bake at a higher rate, or with subframes |
| Camera jumps after the cut changed | ranges tied to frame numbers | tie to shot identities; rebake with handles |
| Blur wrong after a retime | shutter and speed not reconsidered | `shutter`; revalidate |
| It looked right in the editor, wrong on the device | review on the wrong target | review on the target |
| Stop-motion shot seems to wobble | camera or rig drift | measure drift on stable marks; relock |

## Completion checks

- [ ] Units, axes, handedness, lens, filmback, gate fit, frame size, rate and shutter are written down.
- [ ] Every conversion was one basis, unit and axes change with check points projected before and after.
- [ ] Baked cameras are at the receiver's rate with handles, timecode and a reimport that passed `verify`.
- [ ] Shot camera ranges follow the conformed cut and were rechecked at the boundary frames.
- [ ] A retime was followed by revalidation of camera beats and blur.
- [ ] Review happened on the target engine or display, and anything not tested is reported NOT RUN.
- [ ] A physical camera lock has a chart at the start and end, and drift is measured apart from intended motion.
