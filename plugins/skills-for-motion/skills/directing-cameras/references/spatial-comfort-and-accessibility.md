# Spatial Comfort and Accessibility

> **Load when:** a camera move, large-field motion, scale change, rotation or immersive display may be uncomfortable or inaccessible for some viewers; a reduced or static alternative must be designed and compared; camera controls must work without dragging; or a limit on angular speed, optic flow, looming or moving area has to be set and checked.

## Contents

- What this covers
- The cues worth screening
- Run the screen
- Moving area over time
- Reducing a move
- The reduced alternative
- Scenarios for mismatch
- Controls and reach
- Failure signatures
- Completion checks

## What this covers

Camera and large-field motion can make some viewers uncomfortable, dizzy or disoriented, and can make information unavailable to people who cannot follow it. Sensitivity varies a great deal between people and situations; the tools here screen for the cues most associated with trouble, and a screen is not a medical or comfort threshold. Every limit in this reference is an authored input chosen for the viewing condition and checked with people where the stakes justify it, never a standard.

## The cues worth screening

- **Angular speed**, split into pan, tilt and roll in the camera's own frame. Roll, the horizon tilting, is the rotation viewers tolerate least; fast pans over a large field come next.
- **Optic flow**: how fast the surrounding field sweeps across the viewer's eye, in degrees of visual angle per second. The same pixel motion is many more degrees on a large or close display than on a phone, so the viewing condition belongs in the check.
- **Expansion (looming)**: outward flow from the centre during pushes, zooms and dolly zooms.
- **Extent and duration**: the fraction of the field moving fast, and for how long.
- **Control**: a move the viewer starts and steers is generally easier than one imposed on them; sudden starts, stops and accelerations are worse than eased ones.
- **Timing quality**: low or uneven frame rates and slow input response add to the mismatch between what is seen and felt (`camera-path-and-motion.md` for measuring presented frame times).

## Run the screen

`scripts/spatial_comfort_check.py comfort.json` takes the camera move as poses (a `camera` block as in `assets/camera-blocking.schema.json`, or `camera_samples`), the frames, and the viewing condition:

- `frame`, `lens`, `fps` and `frames` (or the times in `camera_samples`);
- `viewing`: `display_hfov_deg` (the angle the picture spans at the viewer's eye), or `display_width_m` with `distance_m`;
- `environment_depth_m` (default 5): the depth of the surrounding field, or `world_points` for real points; `grid` (default 9) sets how finely the field is sampled;
- `limits`: `max_angular_speed_deg_s`, `max_roll_deg_s`, `max_horizon_tilt_deg`, `max_mean_flow_deg_s`, `max_expansion_per_s`, `max_fast_area_time_s`, and `fast_flow_deg_s` (the rate that counts as fast, default 20);
- optionally `reduced`: the alternative move, as its own `camera` or `camera_samples`.

It reports peak pan, tilt and roll rates, peak horizon tilt, mean and peak flow, peak expansion, the fraction of the field moving faster than `fast_flow_deg_s`, and its area-time. Each exceeded limit is a WARN named after the measure (for example `angular_speed_deg_s-over-limit`, `mean_flow_deg_s-over-limit`); `roll-present` warns when roll is a large part of the rotation.

Set the environment depth from the scene. For a camera that translates, flow scales with 1/depth, so a camera skimming a nearby wall produces far more flow than the same move over a distant landscape (a pure pan sweeps the field at the same rate at any depth). Run near and far cases for scenes that have both. Set the limits from the viewing condition (headset, cinema, phone, venue) and the audience, and say so in the worksheet. A move that passes every limit still needs a human look at the display it will be seen on.

## Moving area over time

Peak speed says how fast; it does not say how much of the view moves or for how long. Integrate the area: the fraction of the field moving faster than the stated rate, multiplied by the time it does so. For a constant-area event that is fraction times duration. The screen reports it as `fast_area_time_s` and `seconds_with_fast_flow`.

- Use it to locate long or widespread movement and to compare a reduction with the original under the same viewing condition.
- Keep it separate from peak speed, from concurrent overlapping layers (count the field once, not once per layer) and from repetition (the same move played over and over is a different exposure).
- It is an authored exposure proxy, not a comfort, vestibular or medical threshold.

## Reducing a move

In rough order of how much each helps, and always with the shot's job in mind:

1. Remove the move: cut, or hold the camera, when the move is decoration.
2. Shorten the travel and the rotation; move less, not more slowly over a longer time.
3. Keep roll out unless it carries meaning; keep the horizon level.
4. Ease starts and stops; avoid sudden accelerations.
5. Reduce the field's extent and detail during fast moves: calmer, lower-contrast surroundings produce less provocative flow, and a stable frame or foreground gives the eye a fixed reference. Narrowing the visible field during a fast move is a common technique in immersive work; test it with viewers before relying on it.
6. Give the viewer the camera where the form allows it.

## The reduced alternative

Provide a stable alternative whenever motion sensitivity or access needs are relevant, and keep the information: a cut, a cross-fade, a static frame, or a much gentler move that delivers the same destination and the same content.

- Describe the alternative as a complete version, not a deleted one: what the viewer learns from the full move must still reach them.
- `spatial_comfort_check.py` with a `reduced` block reports the ratio of each measure to the full version. It warns `reduced-runs-longer` when the alternative keeps fast flow on screen for longer than the original: a slower but longer move is not a reduction. Cut, shorten or hold the camera instead.
- Offer it where the platform asks for reduced motion, and as a visible control where the form allows a choice.
- Check the alternative against the same viewing conditions as the original and watch it at full size.

## Scenarios for mismatch

A viewer may be mismatched with a camera move permanently (a vestibular or visual condition), temporarily (an illness, a migraine, a medication) or situationally (on a moving train, in bright sun, with one hand free). Write a concrete scenario for each mismatch the work could meet, prototype the stable alternative, and test it under those conditions: the same information, the same control, a comparable effort. If a scenario fails the alternative, the alternative is not finished.

## Controls and reach

- **Reach:** in an interactive or immersive camera, place controls in the zones the viewer can reach from where the camera puts them (one-handed grip, arm's length, a head-fixed position) and have them stay put when the camera moves. Controls that drift with the view are hard to find and, in a headset, uncomfortable.
- **Equivalent without dragging:** give every drag-driven control (orbit, pan, zoom) an equivalent: buttons, keys or a menu, with the same destination feedback, a visible intermediate state and a way to reverse.
- **Predictable response:** the camera answers input the same way each time, with inertia and snap targets (`camera_path.py fling`) that the viewer can anticipate.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Viewers report dizziness in a headset or large screen | high flow, roll, looming or acceleration for the field of view | `comfort.json` with the real viewing; cut roll and flow; give control |
| The reduced version is just the original, slower | the reduction runs longer at the same flow | `reduced` block; cut or hold instead |
| Peak looks fine but the shot tires | long or wide fast movement | area-time; shorten or interrupt it |
| Pan feels worse on the big screen | viewing angle differs | use the real display angle |
| Alternative loses information | a deleted version, not an equivalent | compare content; restore it |
| Controls are hard to find | they move with the camera | fix them in the viewer's reach |
| Only drag works | no non-drag equivalent | add buttons or keys with feedback |

## Completion checks

- [ ] The viewing condition (display angle or width and distance, headset or venue) is written down and used in the screen.
- [ ] Angular speed, roll, flow, expansion and area-time were measured, with limits authored for the audience and checked against the move.
- [ ] Reductions were compared with the original under the same conditions, and none runs longer at the same flow.
- [ ] A complete stable alternative exists, keeps the information, and was tested for permanent, temporary and situational mismatch.
- [ ] Controls sit in reach and stay put; every drag has a non-drag equivalent with the same feedback.
- [ ] The result was also looked at on the real display by a person; the screen is not a verdict.
