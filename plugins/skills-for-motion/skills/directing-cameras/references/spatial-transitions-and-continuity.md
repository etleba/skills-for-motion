# Spatial Transitions and Continuity

> **Load when:** moving between places, scales or views; cutting between camera setups; keeping or deliberately breaking screen direction and the action axis; matching a position or framing across a cut; hiding a cut or a reset; ending, looping or returning a camera sequence; or replacing one view with another in an interface or game.

## Contents

- Choose the transition by what it preserves
- Screen direction and the action axis
- Anchors across scenes and match cuts
- Leaving out the middle of a move
- Hiding a cut or reset
- Sound across a spatial change
- Navigation and view replacement
- Consequence and branches
- Endings, loops and returns
- Failure signatures
- Completion checks

## Choose the transition by what it preserves

A transition is the relation the viewer should carry from one view to the next. Name the relation first, then choose the device that preserves it:

- **Position:** a match cut or a camera move that keeps an object where the eye already is.
- **Shape or form:** a graphic match, a morph or a shared element whose outline carries across.
- **Direction or action:** the same movement continues through a cut; screen direction holds.
- **Colour or value:** a dissolve or a wipe that moves between related tones.
- **Space:** a camera passage through a doorway, behind an occluder or along a continuous path.
- **Gaze or sound:** a look or a sound that leads into the next view.

Several properties may change while one strong anchor stays; one anchor is enough to read as continuous. A camera move between two states needs coherent depth, and should not become the default glue: if the move exists only to connect, a cut would do. A deliberate departure from the sequence's established grammar (a camera style used once) should sit beside the established look it departs from, so the viewer can tell a temporary accent from a lasting change, and the viewer's orientation should survive the transition.

## Screen direction and the action axis

Two subjects (or one subject and its movement) define an axis. Cameras on one side of the line keep the same screen order and direction across cuts; a camera that crosses the line reverses them, and the viewer may read a reversal of the action or a change of places.

`scripts/screen_continuity.py axis axis.json` works this out from real camera poses. Give it:

- `axis`: `from` and `to` points (or `from` and `direction`), and `names` for the two ends;
- `shots`: each with an `id` and a `camera` (`position` with `look_at` and `up`, or a `rotation` quaternion [w, x, y, z]), optionally its own `lens` and `frame`; mark a deliberate crossing with `reestablish: true`;
- optionally `motion` (`subject` position and `velocity`) and `looks` (a list of `id`, `eye` and `target`);
- `lens`, `frame`, `up` (default +Y) and `neutral_band_deg` (default 10).

For each shot it reports the camera's side of the line (`left`, `right` or `neutral` when it stands within the band on the line), the angle off the line, which end is screen-left, which way the motion moves on screen and which way each look points. It warns when:

- `axis-crossed`: a cut goes from one side of the line to the other without a neutral shot or a marked re-establishment;
- `screen-direction-reversed`: the subject's screen direction reverses across the cut.

A cut from a neutral shot (on the line) to either side is not flagged: that is the standard way to cross. Other ways to cross: a visible camera move across the line within a shot, a new establishing wide, a subject who changes direction on screen, or a cut away and back that resets expectations. Crossing can be motivated, as in a disorienting chase; then mark it, and check the reversal reads as intended in the final images.

The `looks` entries answer the usual dialogue question: if one person looks screen-right in one shot, the person they address must look screen-left in the reverse. For direct address versus in-world looks and eyeline height, see `framing-crops-and-eyelines.md` (`screen_continuity.py gaze`).

Check the cut pairs in the final images as well as the numbers: the viewer's inferred geography (who is where, which way is the door) is what matters, and it can fail with every flag clear.

## Anchors across scenes and match cuts

When two views must read as the same place or object, name what persists (an object, a landmark, a direction, an action, a gaze, a shape, a sound) and check it directly. `scripts/screen_continuity.py anchors anchors.json` takes consecutive `scenes`, each with an `id`, an optional `camera` and `lens`, and `anchors` mapping a name to a world `position` (and optionally a `size`).

- It reports anchors that appear without a predecessor (`anchor-appears`) or vanish (`anchor-disappears`), and world jumps beyond `max_anchor_jump` (`anchor-jump`).
- With cameras on both scenes it also projects each anchor and reports the jump in screen position as a fraction of the frame, and the change in on-screen scale. With `match_cut: true`, a jump above `max_screen_jump_fraction` (default 0.1) is a `match-cut-jump`: a match cut needs the anchor to hold its place on screen.
- A list of states with no positions cannot show spatial continuity; the script says so rather than passing.

Where the cut is a return to the same camera position and framing with changed content, keep position, lens and framing identical and change only the relation or the consequence; compare the two frames to confirm what the viewer is meant to notice.

## Leaving out the middle of a move

An intermediate action can be omitted on purpose (a time jump, a spatial ellipsis): choose the before and after views so the viewer can infer what happened, and keep the geography across the gap (the same landmark, the same side of the line). Test the gap for how much closure or uncertainty it leaves, and add a cue (a sound, a prop, a changed light) only where the omission would otherwise give the wrong reading.

## Hiding a cut or reset

A cut, a reset or a construction change can hide behind real occlusion, darkness or a covering transition, but only while the cover is complete.

- For an occluder passing the lens, `scripts/framing_bounds.py project` reports the frames where it covers the whole frame (`occluder_full_cover_frames`); hide the change only inside that interval.
- Restore every dependent state before the cover ends: shadows, reflections, trails, labels, particles. Check the whole frame at the first uncovered frame for leaked discontinuity.
- A cover that leaves a corner open, even a few pixels, shows the cut.

## Sound across a spatial change

Decide for each sound whether it belongs to the depicted world, to an external layer (music, narration) or to an intentional absence, and control its entry, continuation and departure relative to the picture. A sound from the destination that begins before the cut prepares the viewer for the move; a sound that cuts exactly with the picture reads as part of the edit. World sounds follow the camera's position (distance, direction, occlusion); an external layer does not.

## Navigation and view replacement

In an interface, game or app the transition replaces one view with another:

- Keep persistent context (a frame, a header, a map) steady and animate only what changes, so the viewer knows where they are.
- Keep identity between source and destination: the element that was tapped becomes the one that is shown larger or in its new place.
- Time the transition to the real readiness of the new content; a transition that waits on nothing and then shows a blank is worse than none.
- Synchronise titles, indicators, scroll position and focus with the motion.
- Test forward, back, cancellation midway and the reduced alternative (a cross-fade or a cut that keeps the same persistent context).

## Consequence and branches

In an interactive or branching sequence, let the camera show the consequence of a choice, and keep the viewer oriented through the branch (where they are, what changed, which way is back). Vary action and observation on purpose. A consequence that the framing promises but the system never delivers breaks trust; a choice that only changes a look is an expressive choice, and should not be presented as a consequence.

## Endings, loops and returns

- **Unresolved ending:** when continuation is intended, end on an open movement or changed relation but keep enough orientation (where the camera is, who is where) for the next scene to make sense. A resolved ending releases attention; choose by the work's purpose.
- **Looping camera:** the end must recreate the start in position, framing and velocity. `scripts/camera_path.py measure` with `loop: true` reports `loop-velocity-step` when position closes but velocity changes across the wrap, which pops on repeat. Beyond the numbers, recreate the start causally (emptying, closing, returning, handing over the active state) and leave a readable consequence before the next cycle; compare repeated viewings for whether the reset undermines or strengthens the meaning.
- **Returns and callbacks:** returning a motif in a changed context needs enough of the original form to recall the earlier moment, and a changed relation or consequence to give it a new reading. Check that the callback is noticed without being explained.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Characters seem to swap places after a cut | the camera crossed the axis | `axis`; add a neutral shot or mark and stage the crossing |
| A runner appears to turn round | screen direction reversed | keep the side, or show the turn |
| A match cut jumps | the anchor moves on screen | `anchors` with `match_cut`; reframe so it holds its place |
| A hidden cut shows | the cover was not complete, or state not restored | `occluder_full_cover_frames`; restore state |
| A time jump confuses | geography lost across the gap | keep a landmark and the side; add one cue |
| A loop hitches | velocity not closed | `measure` with `loop: true`; shape the ends |
| The viewer is lost after a view change | context not kept steady | persistent frame; identity across the change |
| The camera promises a payoff that never comes | consequence not delivered | show it, or change the framing |

## Completion checks

- [ ] Each transition names the relation it preserves, and the device matches it.
- [ ] Every cut pair was checked for side of the line and screen direction, and each crossing is neutral, re-established or marked as deliberate.
- [ ] Match cuts and anchors hold their place on screen, or the jump is intended.
- [ ] Covered cuts hide inside the occluder's full-cover frames with dependent state restored.
- [ ] Sound is placed for the destination as well as the picture.
- [ ] Navigation transitions keep context, identity and readiness, and work forward, back, cancelled and reduced.
- [ ] Loops close position and velocity; endings and returns keep orientation.
