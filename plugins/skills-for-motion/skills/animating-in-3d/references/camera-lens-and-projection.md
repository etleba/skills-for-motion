# Camera Lens and Projection

> **Load when:** designing 3D cameras, filmback, focal length/FOV, orthographic/isometric projection, camera rigs, focus, clipping, or camera-driven transitions

## Model projection correctly

- Perspective projection depends on focal length/FOV, sensor/gate, aspect and camera pose; orthographic projection uses scale and should not be forced through perspective formulas.
- Keep lens distortion separate from pinhole projection.
- Know near/far clipping and depth precision implications.

## Design screen-space framing

- Author subject anchors, margins, horizon, protected regions and framing changes in screen terms while solving camera in world space.
- Lens choice and camera distance jointly set perspective; changing focal length while preserving framing changes spatial compression.
- Use off-axis/asymmetric frusta where physical display/tracked projection requires them.

## Animate camera robustly

- Maintain orientation/up-vector continuity; avoid look-at singularity/roll flips.
- Parameterise path/time independently.
- Coordinate focus, shutter/motion blur, stabilisation and camera shake with the shot purpose.

## Validate projection

- Project known points/bounds and compare viewport/downstream.
- Check extreme aspect/resolution and target render.
- Keep kinematic smoothness metrics distinct from composition/art direction.

## Projection mechanics

For a pinhole camera, vertical field of view relates to focal length and sensor/gate height by \(\mathrm{FOV}_y = 2\arctan(h/(2f))\). Screen scale therefore depends jointly on focal length and camera-subject distance. Orthographic projection instead uses an explicit view volume/scale and preserves parallel lines; use it for diagrammatic/isometric/graphic scenes when perspective convergence is not desired.

When matching a physical or tracked camera, distinguish lens focal length from post crop, sensor/gate fit, pixel aspect and lens distortion. Evaluate distortion in a separate calibrated stage so camera motion and lens warp do not compensate each other invisibly.

## Failure modes to catch

- Perspective-only tool applied to orthographic scene.
- Lens/gate mismatch after interchange.
- Look-at orientation flips near singular direction.
- Smooth path misses framing objective.

## Completion checks

- [ ] Projection/lens/gate/aspect conventions are explicit.
- [ ] Screen-space framing is reviewed through actual projection.
- [ ] Downstream camera reproduces key frames.

## Set clipping from the visible range and precision need

Choose the near plane from the nearest geometry that must remain visible and the far plane from the farthest required content. Keep the ratio as tight as the shot permits instead of setting an extremely small near plane and enormous far plane by habit.

Perspective depth precision is nonlinear. With conventional perspective depth, much more representable precision lies near the camera than far away, and pushing the near plane toward zero can severely reduce useful far-distance separation. The exact mapping depends on renderer/API conventions, including reversed-Z or floating-point depth.

Test representative surfaces at the difficult depths. Inspect foreground crossings for clipping, distant nearly coplanar surfaces for z-fighting and shadow/auxiliary buffers for different precision assumptions. If a renderer offers reversed-Z or other depth mapping, use its actual convention rather than applying a generic fixed-bit estimate blindly.

When scene scale changes, recompute clipping and related camera/simulation thresholds. Do not preserve old numerical near/far values merely because the composition appears similar.

## Local projection and depth tools

Use `scripts/camera_projection_math.py` to compare perspective or orthographic projected size under explicit lens/gate or view-volume assumptions. Use `scripts/camera_depth_range.py` when conventional fixed-point perspective depth precision is part of the clipping decision.

The depth helper intentionally does not generalise its estimate to floating-point or reversed-Z pipelines. For those renderers, use their actual depth convention and measured precision behaviour. The practical rule remains the same: set the near and far range from the scene that must be visible, then test crossing geometry and the real depth representation rather than widening the interval without evidence.

## Treat focus as part of staging

Choose focus from the intended depth target and the range through which attention must move, not from a default depth-of-field preset. Inspect neighbouring depths as focus changes: a physically plausible shallow focus can still erase essential action, typography, boundaries or contact information.

When focus pull, lens change and camera motion happen together, isolate them in a diagnostic pass before tuning the combined shot. Broaden depth of field, alter the camera path or redirect staging when the chosen focus behaviour fights the required read rather than using sharpening or comp to recover information that the camera never resolved.
