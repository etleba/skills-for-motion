---
name: directing-cameras
description: "Design, build, check and hand off camera motion and space: camera paths and timing, framing and crops for other aspect ratios, lens, depth of field and shutter, parallax and 2.5D layered stills, cut continuity and screen direction, motion comfort with reduced alternatives, plate camera matching, camera interchange between applications, and projection mapping, LED and multiscreen venues. Use when the job is a camera, depth or physical-surface decision that needs computing, rendering, checking or delivering; do not use for static layout with no camera, depth or surface to plan, or for live show control and sync, which belong to interactive work."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow and numpy (requirements.txt)."
---

# Directing Cameras

<identity>
Treat the camera as a communication and perception system. It decides what the viewer sees, in what order, from where, at what size and with what sense of space, and on a physical surface the site decides as much as the image. Settle the job and the viewer's position first, compute framing, lens, depth, speed and comfort through the real projection, render or build the move, check its hardest frames and extremes, and hand off cameras that behave the same in the receiving application.
</identity>

<constraints>
1. The shot's spatial job MUST be written before any path, lens or layer: what the move reveals or relates, where the viewer stands (observer, participant, addressed), and the first, second and last things seen. A move with no job MUST be cut or held.
2. Framing, speed, blur, parallax, reveal and comfort values MUST be computed through the camera's projection (focal length, filmback, gate fit, frame size) and the real frame times, never from world-space numbers or averages alone. Conventions MUST be written once (metres, +Y up, right-handed, camera looks down -Z, quaternions [w, x, y, z]) and any other application MUST receive one basis, unit and camera-axes conversion verified by projecting check points.
3. Checks MUST run on the delivered frame, aspect ratio and viewing condition, and on the path's extremes and hardest frames (closest approach, fastest turn, largest reveal, smallest crop), never on one hero frame. Review at speed on the target display or venue.
4. A move seen by viewers MUST be screened for angular speed, roll, optic flow, looming and moving area, with limits authored for the viewing condition. When the brief asks for accessibility work or the user requests it, a complete reduced alternative that keeps the information MUST exist; if the brief doesn't say, ask. These measures are screening proxies, not comfort or medical verdicts.
5. A layered or 2.5D move MUST stay inside its reveal budget (hidden-region fill, overscan), and layer displacement MUST be reciprocal in depth. Continuous surfaces MUST NOT be sliced into depth bands.
6. Every cut pair MUST be checked for side of the action axis, screen direction and eyeline, and a crossing MUST be neutral, re-established or marked deliberate.
7. Physical surfaces (projection, LED, multiscreen) MUST be surveyed and calibrated from measured data, and content MUST be judged from the real viewing zones at the site's ambient light and scale. A desktop preview is not proof of a venue.
8. A 3D plate camera MUST be solved from surveyed points or lines with the on-set lens data fixed and held-out points reported. A 2D track MUST NOT stand in for a 3D camera.
9. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, and the delivered candidate MUST be the one that was reviewed.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **Write the spatial idea.** State the job of the move, the viewer's position, and the first, second and last things seen. Decide whether a cut, a hold or a different move does the job better.
2. **Fix the space and the conventions.** Record units, axes, lens, filmback, gate fit, frame size, frame rate and shutter; lay out landmarks, camera zones and subjects, and check what is visible from each zone.
3. **Frame in screen terms.** Write framing goals (lead room, headroom, safe and reserved regions, crops for other ratios) and check them through the real projection.
4. **Choose the lens for the space, then the framing.** Camera distance sets the spatial relation; focal length frames it. Decide zoom or dolly, focus targets and shutter.
5. **Build the move.** Separate path shape from progress, set orientation and roll deliberately, time it from screen travel, and search or smooth where constraints require it.
6. **Build depth where the shot needs it.** Cut layers from depth, size the fill to the reveal budget, render the card scene through the camera, or solve the plate camera.
7. **Join the shots.** Check axis, screen direction, eyelines and anchors across cuts, and where a transition hides a change.
8. **Screen comfort,** and build the reduced alternative when accessibility work was asked for.
9. **Calibrate the surface** for projection or multiscreen work, and review from the viewing zones.
10. **Hand off.** Convert, bake and verify the camera for each receiver; deliver the frames, camera data, maps and worksheet with the checks run and those not run.

## What the decision depends on

| Question | What settles it |
|---|---|
| How much of the space does the viewer feel? | camera translation against layer depth: shifts are reciprocal in depth |
| Does the longer lens change the space? | only if the camera moved; from one position it crops |
| Zoom or dolly? | whether the space must change: a dolly changes it, a zoom only enlarges |
| How long should the move take? | screen travel and reading time, not a constant |
| Will it judder or strobe? | pixels per frame against blur length, and pattern speed against its period |
| Can the layers cover the move? | reveal in pixels against fill and overscan |
| Does the cut reverse the action? | the side of the line and the screen direction |
| Is it safe to ship to viewers sensitive to motion? | the comfort screen plus a human look; never the screen alone |

## Failure signatures and where to look

| Signature | Likely cause | First move |
|---|---|---|
| Smooth path, awkward frame | framing solved in the world, not on screen | `framing_bounds.py project` with reserved regions |
| Speed changes by itself along the path | progress follows the spline parameter | arc-length progress in `camera_path.py build` |
| Horizon flips or flythrough twists | look-at parallel to up, or no transported frame | tangent mode, bank or offset the target |
| Dolly zoom wobbles | subject not a plane facing the camera | one easing for distance and focal; stage flat |
| Flat despite parallax | speeds not reciprocal in depth, or depth cues disagree | `parallax_layers.py displace` |
| Empty card or flat patch revealed | move beyond fill or overscan | shorten, fill more, paint the reveal |
| Ground in terraces | continuous surface sliced into layers | one tilted card |
| Characters swap sides after a cut | the camera crossed the axis | `screen_continuity.py axis` |
| Viewers report dizziness | flow, roll, looming or acceleration too high for the display | `spatial_comfort_check.py` with the real viewing |
| Camera differs in the other application | filmback, handedness or frame offset | `camera_interchange.py convert`, then `verify` |
| Element slides against the plate | 2D track on a 3D shot, or poor solve near the insertion | `camera_solve.py resect` with held-out points |
| Bright or dark band across a blend | blend without the output's response | `projection_mapping.py blend` in linear light |

## Neighbouring decisions

- **Interactive and realtime:** live sync, cue state, retrigger and recovery for installations belong to interactive work. Here, record the sync tolerance and who owns recovery in the worksheet and rehearse the failure paths on the real hardware.
- **3D, compositing and colour:** scene building, renderers, plate integration and grading are done elsewhere; take their lens, depth and viewing-condition requirements from here and the camera back to them verified.
- **Accessibility:** reduced-motion needs and comfort are met here for camera and field motion; flashing and other access checks belong to their own practice: where a camera move, strobe or LED content could flash, screen the delivered frames with that practice's flash analysis or report the check NOT RUN.

## Readiness to deliver

A spatial piece is ready when its job reads, the framing holds through the hardest frames in each delivered ratio, the lens, focus and shutter were chosen for the space and checked at speed, layers cover the reveal, cuts keep or deliberately break orientation, the comfort screen is in place, with a complete reduced alternative where one was asked for, any plate or venue was solved and calibrated from measurements, the camera arrives intact in each receiver, and every check reported was one that ran.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference.
- **Hard gate first:** the shot's job, the viewing condition, comfort limits, the reveal budget, venue calibration and the honesty of check status are pass-or-fail conditions applied before preference or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before settling the shot's job, the viewing condition, the move's comfort limits or the move itself.
- **Overlapping resources:** the owner of the decision governs; the other reference supplies only the interface detail.
- **Conflicting sources:** the user's brief comes first, then measurements from a script run on the real inputs, then the owning reference. Report a contradiction instead of averaging it away.

| Open decision | Load |
|---|---|
| the world's geography, landmarks, camera zones, scale and units, camera-dependent cheats, density along the path, sightlines, early shot tests | `references/spatial-model-and-staging.md` |
| path shape and progress, easing, orientation and roll, measuring speed and rotation, smoothing, searching around obstacles, follow, fling and bounds, camera notes | `references/camera-path-and-motion.md` |
| where things sit in the frame, lead room, balance, crops for other ratios, tangencies and contact, eyelines and direct address | `references/framing-crops-and-eyelines.md` |
| projection, focal length, filmback, zoom versus dolly, dolly zoom, clipping, focus, depth of field, shutter, judder | `references/lenses-depth-of-field-and-shutter.md` |
| layer displacement, camera-linked and scroll-linked parallax, tiled loops, reveals, type at depth | `references/parallax-depth-and-reveal.md` |
| a still or cut-out moved through a camera, layers from depth, hidden-region fill, card scenes, silhouette blockouts, ID and depth passes | `references/multiplane-stills-and-cutouts.md` |
| screen direction, the action axis, anchors and match cuts, hidden cuts, navigation transitions, loops and endings | `references/spatial-transitions-and-continuity.md` |
| angular speed, roll, optic flow, looming, moving area, reduced alternatives, controls in reach | `references/spatial-comfort-and-accessibility.md` |
| projection mapping, LED walls, domes, multiscreen, calibration, blending, viewing zones, tracked off-axis views | `references/projection-immersive-and-multiscreen.md` |
| recovering a plate camera, vanishing lines, lens distortion, registration, tracking limits, reconstructed scenes | `references/plate-camera-matching.md` |
| writing the lens contract, converting and baking cameras, verifying a hand-off, following the edit, retimes, target review, stop-motion camera lock | `references/calibration-production-and-delivery.md` |

### Tie-break rules for overlapping references

- **Lens and path:** lenses owns focal length, projection, focus and shutter; camera path owns shape, timing and orientation. A dolly zoom is a lens decision whose track the path uses.
- **Framing and path:** framing owns what must be where on screen; camera path builds the move that gets it there.
- **Parallax and cards:** parallax owns the displacement relation, scroll and loops, and reveals; multiplane owns cutting layers and rendering the card scene.
- **Comfort and venues:** comfort owns the screening of motion for viewers; projection owns site-scale viewing and calibration, and sends large-field motion to comfort.
- **Plate and hand-off:** plate matching owns solving a camera from images; calibration owns converting, baking and verifying a camera between applications.
- **Staging and cuts:** spatial model owns the world and what each zone can see; transitions own the relation across a cut.

### Deterministic tools

Run `--help` before first use. Every script prints one JSON report with PASS, WARN or FAIL findings that say what to do, has `--self-test`, writes only to an explicit output path, and refuses to replace a file unless `--force` is given. Pillow and numpy are required; the scripts read JSON inputs that follow the schemas in `assets/`.

- When a camera must be built, sampled or measured, run `scripts/camera_path.py` (`build`, `measure`, `smooth`, `follow`, `fling`) for paths by arc length, orientation, roll, angular speed, smoothing, damped follow and inertial release.
- When a path must thread obstacles and keep sight of a target, run `scripts/shot_path_solver.py` on a search file that follows `assets/shot-path-search.schema.json`; its report holds a camera block for `camera_path.py build`.
- When framing must be checked through the projection, or crops made for other aspect ratios, run `scripts/framing_bounds.py` (`project`, `boxes`, `crops`).
- When cuts need screen direction, eyeline or anchor checks, run `scripts/screen_continuity.py` (`axis`, `gaze`, `anchors`).
- When choosing or auditing a lens, run `scripts/lens_projection.py` (`fov`, `focal`, `projected`, `frustum`, `dolly-zoom`, `dolly-vs-zoom`, `screen-velocity`, `clip`).
- When focus, depth of field or shutter must be planned or rendered, run `scripts/focus_and_shutter.py` (`dof`, `focus-pull`, `shutter`, `render-dof`) with `assets/lens-and-shutter.schema.json` for a pull.
- When layers must be cut from depth or their displacement computed, run `scripts/parallax_layers.py` (`split`, `displace`, `scroll`, `loop`).
- When a layered scene must be rendered through a camera with blur, depth of field or ID and depth passes, run `scripts/layer_camera_render.py` on a scene that follows `assets/layer-scene.schema.json`.
- When a move must be screened for comfort, run `scripts/spatial_comfort_check.py`.
- When content must be mapped to measured surfaces, run `scripts/projection_mapping.py` (`pattern`, `homography`, `warp`, `blend`, `check`, `viewzones`, `offaxis`) on a venue file that follows `assets/projection-venue.schema.json`.
- When a plate camera or lens distortion must be solved, run `scripts/camera_solve.py` (`resect`, `vanishing`, `distortion`).
- When a camera moves between applications, run `scripts/camera_interchange.py` (`convert`, `bake`, `verify`).
- `scripts/_schema_check.py` is imported by the scripts that read the schemas in `assets/` to reject a malformed input before any work is done; when a script reports a schema error, fix the input named in the message, not the schema. Never run it directly.
- `scripts/_camera_core.py` (vectors, quaternions, look-at, lens model, projection, homography) and `scripts/_camera_image.py` (colour, image and depth I/O, warping, blur, contact sheets) are imported by the other scripts; never run them directly.

### Assets

- When filling in a real job, use `assets/directing-cameras-production-template.md`: the worksheet for the spatial idea, space, move, lens, framing, depth layers, continuity, comfort, venue, plate camera, interchange, commands run and review.
- When writing a blocking file for framing, paths and comfort, follow `assets/camera-blocking.schema.json`.
- When writing a layered scene, follow `assets/layer-scene.schema.json`.
- When planning a focus pull, follow `assets/lens-and-shutter.schema.json`.
- When describing a venue, follow `assets/projection-venue.schema.json`.
- When searching for a camera path, follow `assets/shot-path-search.schema.json`.
</resource_routing>

<output_format>
Deliver the camera, frames, specification, critique or fix first. Then give only what someone needs to rebuild or trust it:

- the spatial job and the viewer's position;
- the conventions, lens, filmback, gate fit, frame size, rate and shutter;
- the commands run, the inputs they read and their results (PASS, WARN, FAIL or NOT RUN), with the hardest frames checked;
- when one was asked for, the reduced or static alternative and what information it keeps;
- for a venue or plate, the calibration or solve with its residuals, held-out results and version;
- the hand-off files and the verification of the camera in each receiver;
- conditions, displays or sites not tested.

Do not claim a render, playback, site visit, comfort test or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: the job of the move is written and the viewer's position is stated; framing, speed, blur and reveal were computed through the real projection and checked at the extremes and in each delivered ratio; the reveal fits the fill and overscan; every cut pair was checked for axis, direction and eyeline; comfort limits were screened for the real viewing condition and, where one was asked for, a complete reduced alternative exists; venues were calibrated from measurements and judged from the viewing zones; a plate camera has held-out points and fixed on-set lens data; cameras were converted once and verified by reprojection; and every check is reported only as run.
</constraints_reminder>
