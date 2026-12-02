# Directing Cameras worksheet

Copy this sheet for one shot, sequence or venue. Fill only the sections the job uses; write NOT RUN beside any check that did not run. Keep the JSON inputs named here beside the sheet so every number can be rebuilt.

## 1. The shot's spatial idea

- What the move reveals, relates or makes the viewer feel about the space:
- Where the viewer stands (observer, participant, addressed directly):
- First, second and final things the viewer should see:
- Why the camera moves rather than cuts or holds:

## 2. Space and staging

- Units, up axis, handedness, camera axis convention (default: metres, +Y up, right-handed, camera looks down -Z):
- Landmarks that keep orientation, and where they sit:
- Camera zones (where the camera may stand) and what each must see:
- Subjects, their screen roles (subject, text, landmark, occluder) and essential gaps:
- Action axis and eyeline targets:
- Blocking file: `blocking.json` (follows `assets/camera-blocking.schema.json`)

## 3. Camera move

- Move type (push, pull, truck, crane, orbit, follow, reframe, handheld):
- Path shape and keys; progress keys and easing per interval:
- Orientation (look-at target, path tangent or fixed) and any deliberate roll:
- Duration, set from screen travel and reading time:
- Interactive behaviour (follow spring, fling and snap, bounds), if any:

## 4. Lens, focus and shutter

- Projection; filmback (mm) and gate fit; frame size and pixel aspect:
- Focal length and why (perspective, compression, a dolly instead of a zoom):
- Focus target per beat; focus keys; f-number; readable blur limit (px):
- Frame rate; shutter angle and phase; blur length on the fastest element; judder or aliasing risk:
- Lens distortion model and overscan, when matching a plate:
- Focus plan file: `focus.json` (follows `assets/lens-and-shutter.schema.json`)

## 5. Framing and formats

- Delivery frame and safe region; reserved regions (lead room, headroom, type space):
- Subjects allowed to cross the frame edge on purpose:
- Other aspect ratios and whether each is a crop or a recomposition:

## 6. Depth layers and 2.5D (when used)

- Source still and depth source (estimated, painted, measured), depth encoding and range:
- Layer boundaries, hidden-region fill (px), feather (px), overscan:
- Largest camera travel the fill supports (from `parallax_layers.py displace`):
- Continuous surfaces kept as one tilted card rather than sliced:
- Scene file: `scene.json` (follows `assets/layer-scene.schema.json`)

## 7. Continuity across cuts and transitions

- Continuity carrier (object, landmark, direction, action, gaze, shape, sound) or a deliberate break:
- Screen direction per shot; where the line is crossed and how it is re-established:
- Direct address or in-world look, per shot:

## 8. Comfort and alternatives

- Viewing condition (screen width and distance, field of view, headset, venue):
- Authored limits (angular speed, roll, mean flow, expansion, fast area-time):
- Reduced or static alternative, and what information it keeps:

## 9. Projection, immersive and multiscreen (when relevant)

- Venue file: `venue.json` (follows `assets/projection-venue.schema.json`); calibration version and date:
- Surfaces measured (method, accuracy) and their content rectangles:
- Outputs: device, resolution, response, black level, mounting; correspondences or mesh, and how they were measured:
- Blend exponent; overlaps; protected content kept clear of blends and surface edges:
- Viewing zones and the elements read from each; ambient light and surround:
- Tracked or fixed viewpoint; off-axis frustum source:
- Clock, sync, show control and recovery owner; rehearsal on the real output system:

## 10. Plate camera (when matching live action)

- Plate, frame range, on-set lens and filmback data:
- Survey points (fitted and held out), lines used for vanishing points:
- Solve result: focal, position, residual (fit and held out); distortion and ST-map direction:

## 11. Interchange and delivery

- Receiving application; basis, units and camera axes; lens mapping across filmbacks:
- Bake rate, frame range, handles, time offset, timecode (drop-frame or not):
- Check points used to verify the round trip; worst pixel difference; frame offset found:
- Files delivered (frames, camera data, warp and blend maps, worksheet):

## 12. Commands run

| Command and inputs | Status | What it showed |
|---|---|---|
| | | |

## 13. Review

- Watched at real speed, on the target display or venue, from which positions:
- Checks that did not run, and why (NOT RUN):
- Open questions for the next pass:
