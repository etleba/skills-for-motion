# Transitions, Presence and Shared Elements

> **Load when:** an element or view enters, exits or is replaced; an object becomes a detail view or moves between containers; a navigation changes the screen; elements stagger, group, are parented or cloned; a reveal uses a mask; or an entrance has to hand over to an idle loop (including Lottie and SVG sources).

A transition is a change in what exists, where it is and who can use it. The picture is one of four things that have to change together: what is drawn, what space it takes, whether it can be used, and whether it is exposed to assistive technology.

## 1. Tie entrances and exits to real presence

Keep four states distinct for an element: drawn, occupying layout space, interactive (focusable and clickable), and in the accessibility tree. A removed visual, a collapsed box and an inert element are not the same thing.

**Entrance.** Insert the element, reserve or create its space deliberately, animate it in, and make it interactive when it can be used, which is usually immediately.

**Exit.** Keep the element in place, with the representation the person needs, until its exit has finished; then collapse the space and reflow deliberately; then remove it. During the exit, make it inert if it must not be used, and move focus somewhere sensible first. Define what happens if the exit is cancelled partway (a toast the user hovers, a list item they undo) so the element returns from its displayed state. Provide a no-motion path that changes state instantly.

Drive removal from the animation's own completion, with a fallback timer, not from a fixed delay that races it. A toast that disappears before its exit ends, or leaves a gap that snaps shut, looks broken; an exiting control that is still focusable strands a hidden interactive element. Check it by triggering an exit, cancelling one partway and running one with motion reduced, stepping through the frames (`browser_frame_capture.py capture`) and inspecting the element during and after for its space, focus and place in the accessibility tree.

## 2. Choose duration from travel and size, and stagger within a cap

Duration should grow with the distance and area a thing travels, but less than proportionally (a long move is faster per pixel than a short one). A workable model is `duration = d0 + k * sqrt(distance)` with `d0` and `k` fitted to the product's feel at one short and one long travel; compare entries, exits and in-place changes at real speed, and make exits shorter than entries. Do not apply one platform-wide constant to everything.

When several items enter, stagger by a meaningful order (reading order, spatial origin, priority) and control the delay, the overlap and the total span. Cap the total, `step = min(step, cap / (n - 1))`, so a list of 40 does not take seconds. Test the time until useful content is available and the focal item's priority, and shorten or drop the stagger as the count grows.

Establish groups with timing as well as position: synchrony, shared speed and direction, shared easing, a common origin, a constant offset and persistence. Combine them with spatial grouping to join scattered elements, or oppose them to separate adjacent ones that would otherwise read as a group.

## 3. Transform a shared element between states

When an object becomes a detail view, or moves between containers, use the real source and destination geometry and the real correspondence of their content.

1. Measure the first state (the rectangle and clip of the source) and the last state (the destination).
2. Compute the transform that carries the destination onto the source: translate by the difference of the origins and scale by the ratio of sizes (`scaleX = first.width / last.width`).
3. Play it back to the identity. Counter-scale content that must not stretch, and animate the container's clip separately from its content.
4. Coordinate the container, the clip and the content through the midpoint, including their stacking order and what is visible at the half-way frame.
5. Support interruption and return: the same transform must be reversible from any point, and starting from the displayed state.

A change of aspect ratio needs a decision (crop, letterbox or re-flow) rather than a stretch. A declarative description of the transition still needs correct identity, bounds and output behaviour; check the half-way frames. For reduced motion, use a quick cross-fade or a cut that keeps the new state in the right place.

## 4. Replace a view as a whole

Coordinate a navigation or view replacement around what persists (header, navigation, the object that carries over), the identity of source and destination, and whether the new content is actually ready: animating into an empty view is worse than waiting. Synchronise changing titles, active indicators, scroll position and focus with the transition: focus moves to the new view's heading or primary region, scroll is restored for back navigation, and a change of route is announced. Test forward, back, cancellation (the user navigates away mid-transition) and reduced motion. Where a built-in view-transition facility exists, check its support in the target and its lifecycle before depending on it.

## 5. Parent, clone and mask

**Parenting.** Link related elements so a meaningful transform propagates through the intended coordinate relationship while each keeps its own local motion. Inspect nested transforms and reparenting: moving an element to a new parent should preserve its world transform (local = inverse of the parent's world, times its own world), and not every child should inherit every change.

**Cloning.** Use clones to show multiplication, distribution or a relationship between regions. Keep the identity of source and destination clear, resolve each copy into a meaningful end state, and remove the extras when they are done.

**Masks and clips.** Reveal or hide content with an animated mask or clip whose coordinate space (element box, viewport, user units), edge behaviour (hard or feathered) and relationship to its content (content moves with the mask, or stays while the mask moves) are explicit. Inspect intermediate states, alpha and the boundaries in the target output, not only the end frames.

## 6. Separate the entrance from the idle loop

A file that plays an entrance and then loops only its later part is different from a file that loops everything. Define the segments (entrance, idle, exit), the bounds of each, and the position, velocity and visual state at each handoff; then set the player to play the entrance once and loop only the idle range, or deliver the parts in a form the host can play as intended. Decide what interruption, restart and exit do (finish the loop cycle, cut, play the exit from here).

A loop needs an explicit period and phase, with the sampling stated. Check the visual state and the relevant velocity and acceleration across the wrap, not only the position. When several components have their own periods, choose them so the whole cycle closes (a common multiple within the loop length), or use a longer, deliberately non-repeating behaviour in real time. Inspect the delivered loop at its real timing: seam differences, holds, recurring focal events and changes inside regions meant to stay still; watch several cycles in the real page. Use what you see to shorten, quieten, rephase, stop or replace the loop. Reduced motion shows the settled frame, not a paused mid-loop frame.

`python scripts/realtime_motion_builder.py waapi --input states.json --from-state closed --to-state open --duration 0.28 --output goto.js` writes interruptible Web Animations code: a retarget starts from the computed value, the settled state belongs to the element, and reduced motion applies it at once. `track` builds a keyed track with a separate easing per interval for sequences. Check the result by capturing frames (`python scripts/browser_frame_capture.py capture --url page.html --out-dir frames --times 0,100,200,300`) and, when changing an implementation, `compare` the frames before and after.

## 7. Vector sources

**Lottie and similar players.** Assemble the animation from image or shape layers with the geometry, anchors, frame rate, keyframe times, in and out points and asset references mapped to the intended sequence. Test in the actual player: unsupported properties are dropped silently, and packaged assets may fail to resolve. Drive entrance and idle through the player's segments or markers.

**Self-contained SVG animation.** Bind attribute or transform values to an explicit duration, value sequence and interpolation, with no script. Set the base geometry to the readable settled state, so hosts that do not animate it show the right thing. Choose repetition and end state deliberately (freeze or reset). Coordinate separate attribute and transform timelines; their defaults are not CSS easing, and a spline needs key splines. Check it in the host that will show it.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Toast vanishes before its exit finishes | Removed on a timer | Remove on animation completion |
| Hidden element still takes Tab | Exit without inert | Make inert, move focus |
| Layout jumps after an exit | Space collapsed at the wrong time | Collapse after the exit, deliberately |
| Detail view looks cross-faded, not transformed | No shared geometry | Measure source and destination |
| New screen animates in empty | Not waiting for content | Gate on readiness |
| Focus lost after navigation | Not managed | Move focus with the transition |
| Loop pops at the wrap | Velocity or phase mismatch | Check wrap in position and velocity |
| Intro replays on every loop | Whole file looped | Separate entrance and idle |

## Completion checks

- [ ] Drawn, space, interactive and accessible states are managed together for entrances and exits.
- [ ] Removal follows animation completion; cancel and no-motion paths exist.
- [ ] Durations scale with travel; staggers are capped.
- [ ] Shared-element transforms use measured geometry and survive interruption.
- [ ] View changes sync title, scroll and focus, and wait for ready content.
- [ ] Entrance and idle are separate segments, and the loop's wrap was checked.
- [ ] The vector source was tested in the actual player or host.
