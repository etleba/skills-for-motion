# Framing, Crops and Eyelines

> **Load when:** deciding what the frame holds and where (subject placement, headroom, lead room, space kept for type, balance, scale roles), checking framing through a moving camera, building crop or recomposed variants for other aspect ratios, keeping essential gaps and contacts readable on screen, or choosing whether a look addresses the viewer or someone in the scene.

## Contents

- Frame in screen terms, solve in world terms
- Check framing through the real projection
- Placement, room and balance
- Scale roles and pushes
- Gaps, tangencies and contact on screen
- Recognition at size and among neighbours
- Framing action that leaves the ground
- Crop variants and recomposition
- Eyelines and direct address
- Testing where people actually look
- Failure signatures
- Completion checks

## Frame in screen terms, solve in world terms

Write framing goals in the frame's own terms: the subject's eyes on the upper third, the title inside the safe area, room ahead of a runner, the horizon low, the doorway kept clear for the reveal. Then solve the camera in the world to meet them. A smooth world path with poor screen framing is a failed move, and a 3D scene that looks balanced in a plan view can still be crowded through the lens.

## Check framing through the real projection

`scripts/framing_bounds.py project blocking.json` projects each subject's real geometry through the camera every frame (blocking file: `assets/camera-blocking.schema.json`). Subjects are point sets, boxes or spheres, optionally moving with `position_keys`; each has a role (`subject`, `text`, `landmark`, `occluder`). For each frame it reports the subject's screen convex hull and bounds, its projected height and width, how much of it the frame cuts off, and its headroom; parts behind the camera are clipped at the near plane rather than dropped.

It flags:

- `cut-by-frame`: the frame cuts a subject not marked `continuation`;
- `outside-safe`: a subject with `keep_in: safe` leaves `regions.safe`;
- `enters-reserved`: a subject enters a reserved region (`regions.reserved`, optionally `applies_to` some subjects), such as lead room, headroom or space kept for type;
- `too-small`: a subject projects below `min_height_px`;
- `short-lead-room`: a subject moving across the screen (above `checks.lead_min_speed_px_s`) has less room ahead than behind;
- `tangency` and `overlap`: two silhouettes nearly touch (within `checks.tangency_px`, default 6) or overlap on screen. A tangency is a WARN; an overlap is reported as information (PASS), because overlap is often depth, so look at the frames it names and confirm they read as depth rather than a merge. Silhouettes are convex hulls, so a gap inside one subject (between an arm and a body) is invisible to the check: give each part that must stay separate its own subject, and set `separate: false` on subjects that should not be compared;
- `not-visible` and `crosses-camera`: a subject is wholly or partly behind the camera;
- for occluders, the frames where an occluder covers the whole frame (`occluder_full_cover_frames`), which is where a hidden cut can go.

Under `project`, `outside-safe` is a FAIL and the other flags are WARN (`boxes`, below, reports a box beyond the safe region as WARN and one beyond the frame as FAIL).

For flat layouts already in screen space, `scripts/framing_bounds.py boxes spec.json` checks rectangles against the frame and a safe rectangle.

## Placement, room and balance

- **Headroom and lead room:** give a looking or moving subject space in the direction of attention or travel; trailing room reads as being chased or leaving. Reserve that space as a region so the check holds it.
- **Empty regions with a job:** keep space empty for an entrance, a reading rest, a direction to continue into, or an image made by absence. Reserve those regions too; space filled before it can serve a beat is wasted.
- **Balance:** visual weight comes from size, contrast, faces, type and movement, not from geometric centring. Balance a dominant subject with counterweight, direction or continuation, and test an element's role by removing it. Check balance at every key of the move, because a camera move redistributes weight continuously.
- **Axes:** a camera's tilt and roll can reinforce the main force or gesture line of a pose or fight it; a canted frame that aligns with a fall adds to it, one that opposes a balanced pose destabilises it. Use the cant on purpose.
- **The scarce form:** when the staging uses a contrasting shape or colour for focus, put it where the camera's attention lands.

## Scale roles and pushes

Give each element a scale role (dominant, supporting, background) and change roles only when the story's hierarchy changes. A push-in is a promotion and a pull-out a demotion; constant creeping zooms tell the viewer everything is becoming more important, which means nothing is.

## Gaps, tangencies and contact on screen

- The camera decides whether shapes merge. Essential gaps (between arms and body, between two characters, around a prop being handed over) can close from one angle and open from another. Protect them through the move: run `project` and look for `tangency` and `overlap`.
- A tangency (two edges just touching on screen) reads as an accident or a false connection. Either separate the shapes clearly or overlap them clearly so the overlap reads as depth.
- Contact must look like contact: converging contours, a contact shadow or slight occlusion. From the wrong angle, a hand near a cup looks like it holds it, or a held cup looks like it floats. Choose the angle that tells the truth, and frame the contact itself when it carries the action, including fast impacts, where shutter and blur also decide whether the contact reads.
- Silhouette test: flatten subjects to solid colour and run the move (`scripts/layer_camera_render.py` with flat-colour cards, or the ID pass) to see merges directly.

## Recognition at size and among neighbours

- Choose shot size from the cue that must read: a facial change needs the face large; a posture can read wide; a hand gesture somewhere between. Use the projected height from `project` against the cue, and `min_height_px` to hold it.
- A target that is visible can still be lost among similar neighbours (crowding). Compare the target alone and among its flankers at the delivered size; fix it with spacing, a camera position that separates it, or a difference in the flankers, rather than by sharpening.
- For interactive targets reached during a camera approach, the effective difficulty changes as projected size and distance change; check the projected size at the moment people must hit it.

## Framing action that leaves the ground

For jumps, throws and falls, frame the takeoff, the apex and the landing. The apex leaves the frame first when the camera follows the body tightly; plan the headroom for it, or let the camera rise with it.

## Crop variants and recomposition

The same shot often ships in several aspect ratios. Decide per ratio whether a crop keeps the meaning or the layout must be recomposed.

1. Mark subjects in the master frame as screen rectangles (`rect`, or `frames` mapping frame numbers to rectangles when they move): which are `required`, which may be cut on purpose (`continuation`, for example a branch entering frame), and where their `joints` are (neck, wrist, knee, ankle).
2. Run `scripts/framing_bounds.py crops crops.json` with the `master` size, `aspects` (such as `9:16`, `1:1`, `4:5`), `margin_px`, `placement` (`centre` or `thirds`), optional `zoom` (at least 1; a larger value shrinks the crop window) and `smoothing_frames`.
3. Read the flags:
   - `recompose` (FAIL): the required subjects do not fit this ratio with the margin. Recompose for the ratio (move elements, change the staging or the shot) instead of cropping; holding identity relationships matters more than holding coordinates.
   - `amputated` (WARN): the crop cuts through a subject that is not deliberate continuation.
   - `cut-at-joint` (WARN): a crop edge falls within `joint_tolerance_px` (default 12) of a joint, which reads as an amputation; move the edge to mid-limb or clear of the body.
   - `required-cut` (FAIL): smoothing let a required subject leave the crop; shorten the smoothing window.
4. When subjects move, the crop moves with them; `max_move_px_per_frame` shows how fast. A crop that pans to follow is a new camera move: check it for comfort and judder like any other.
5. Watch every variant at speed. Off-frame continuation must read as deliberate in each ratio; a cut that was intentional in 16:9 can become an accident in 9:16.

## Eyelines and direct address

Whether a look addresses the viewer or someone in the scene changes the viewer's role: addressed, they become a participant; watching an in-world look, they are an observer.

- **Direct address:** the performer looks into the lens (the camera's centre of projection), not at the camera body or the operator.
- **In-world look:** the performer looks at a counterpart or a mark placed clearly off the lens. A look that passes just beside the lens reads as half-addressing the viewer, an uneasy near-miss.
- `scripts/screen_continuity.py gaze gaze.json` takes, per shot, the camera, the eye position, and a gaze target or direction, with an optional `intent` (`address` or `in-world`). It reports the angle between the gaze and the ray to the lens, classifies the look as direct address (within `direct_tolerance_deg`, default 2), near-lens (within `near_lens_band_deg`, default 10) or in-world, reports which side of the screen an in-world look points to, and whether its target is in frame. It flags `address-missed` and `accidental-address`, and `eyelines-do-not-meet` when two shots paired by `pair_with` have both people looking the same way on screen.
- A look should lead the viewer to its target. Give the audience time to follow it, and make sure what the cut or pan reveals is what the look promised; a look at one thing followed by a reveal of another misleads unless that is the joke or the twist.
- Keep the target of a look readable across cuts: the same eyeline height and side, with the screen direction rules in `spatial-transitions-and-continuity.md`.

## Testing where people actually look

When a camera reveal must direct attention and the stakes justify it, test with eye tracking: define the task and areas of interest, calibrate and check tracking quality, and compare the intended viewing order with the measured order, time to first fixation and dwell. Read gaze together with what viewers understood and did; a fixation does not prove comprehension. Lighter tests (asking viewers what they noticed first, at real speed) are cheaper and catch the plain failures of order, so run them first.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Smooth move, awkward frame | path solved in world, not framed on screen | `project`; reserve regions; retime or reposition |
| Subject cramped against the frame edge it moves towards | no lead room | reserve lead room; reframe |
| Shapes merge mid-move | tangency or closed gap from this angle | `project` gaps; move camera or subject |
| Hand seems to hold what it does not | angle fakes contact | change the angle; show the contact |
| Feet or hands cut at the joint | crop edge at a joint | `crops`; move the edge |
| Vertical version loses the story | crop where recomposition was needed | recompose for the ratio |
| Target missed among similar shapes | crowding at delivered size | spacing, separation, different flankers |
| Interview look reads as staring at the viewer | eyeline too close to the lens | `gaze`; move the eyeline mark |
| Address shot feels evasive | look aimed at the camera body | eyes to the lens |

## Completion checks

- [ ] Framing goals are written in screen terms and were checked through the real projection at every key and the hardest frames.
- [ ] Lead room, headroom and reserved regions hold where needed; cuts by the frame are deliberate.
- [ ] Essential gaps and contacts read; tangencies are resolved.
- [ ] Each delivery ratio is a checked crop or a recomposition, watched at speed.
- [ ] Every look is clearly direct address or clearly in-world, and leads to what it promises.
