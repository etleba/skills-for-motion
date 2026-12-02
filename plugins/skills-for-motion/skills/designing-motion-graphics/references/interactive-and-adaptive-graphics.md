# Interactive and adaptive graphics

> **Load when:** a graphic piece must respond to its host: scroll position, viewport size, input, state, theme or direction of reading; mapping motion to scroll; building depth and surface cues; handing motion parameters to another system; or tracing why a browser animation misbehaves.

## Contents
- Layout that responds
- Reading direction
- Parameters and handoffs
- Depth and surface
- State, entry, exit and visibility
- Scroll mapping and parallax
- Diagnosing browser motion
- Failure signatures
- Completion checks

The transition mechanisms (shared element, view replacement, change detection) are in the transitions reference; capture and pixel-grid handling are in the production reference; entrance and idle segments are in the declarative delivery reference.

## Layout that responds

- **Hierarchy through scroll.** Test the hierarchy at successive real scroll viewports and during movement, keeping enough local context to identify the current content and its relation to its neighbours; a heading, a selection or a scale cue that scrolls away takes the reading with it.
- **Rows, cards or grid.** Choose by what people do: aligned rows when they compare common fields, bounded cards when they inspect heterogeneous items, an image grid when they recognise images. Keep information in predictable positions and keep the relationships that support the task while items enter, reorder or expand.
- **Reading direction.** Build layout and movement from logical start and end, not left and right, with explicit exceptions where meaning is spatial, physical or conventional (a clock, a timeline, a map, a media control). Test mixed-direction content and the real back and forward, progress, carousel and panel behaviour in both directions.
- **Variants.** Compare the same scene at each viewport or aspect ratio with `python scripts/layout_audit.py relations --scenes wide.json narrow.json`, and confirm the safe regions with `python scripts/frame_safe_area.py scene.json`.

## Parameters and handoffs

- **Bound parameters.** Bind reusable motion and appearance parameters to their role and to the component that uses them, keeping the underlying values and units inspectable. Resolve the chosen context explicitly and diagnose missing, cyclic, mismatched and unintended bindings. Add a level of indirection only when it allows a real variation; an alias with one use is clutter.
- **Translation to another representation.** When a typed composite appearance or transition description is translated to a target, retain units, ordered layers and every supported field, handle unsupported properties explicitly (drop, approximate or fail, as chosen), and render the result to check fidelity against the source.
- **Remapping existing uses.** To move existing parameter uses to a new mapping, keep a reversible source, identify the cases that need a real behavioural or structural change rather than a rename, and compare rendered states before accepting each replacement.

## Depth and surface

- **Perceived depth.** Combine surface tone, key and ambient shadow, inset or bevel cues and translucent material response deliberately, in pairs that agree, and test with the surface and background conditions changing and with overlapping states.
- **Translucent or blurred surfaces.** Build them against the real changing backdrop and adjust blur, tint or opacity and foreground treatment to keep useful depth and readable content; test adverse frames (bright, busy, high-contrast) and overlapping states, and provide an opaque alternative where transparency is unavailable or unsuitable.
- **Elevation overlay.** Choose the model: the logarithmic relation, overlay alpha = (4.5 ln(elevation + 1) + 2) / 100 for an elevation in density-independent pixels, used by the earlier Material dark theme, or a clamped, piecewise-interpolated table of tint levels as in the later tonal-surface system (about 5, 8, 11, 12 and 14 per cent for the five levels). Composite the tint over the right base surface, or use discrete surface roles when the target system defines them. The numbers come from those published systems, so confirm them for the version you target.

## State, entry, exit and visibility

- **State machine.** For a complex interactive animation, write the states, the guarded transitions and any nested or concurrent regions, map the real inputs and events to the motion, say who owns the visual values and side effects, and define cancellation, re-entry and completion. Independent animations that each invent state eventually disagree.
- **Entrance and exit.** Tie them to the element's real presence, layout space and interaction state. For removal, keep the required representation until the exit finishes, collapse or reflow on purpose, then remove it; define interruption, cancellation and a no-motion path.
- **Visibility-triggered reveals.** Trigger at the visibility boundary with an explicit decision about first entry, re-entry and cancellation; keep the content available when the trigger or animation cannot run; and test rapid traversal and partial visibility.
- **Service stages.** Map the user-visible stages beside the underlying service actions, dependencies and handoffs, and mark which changes are observable, delayed, recoverable or invisible at each touchpoint; this decides where a state needs a visible confirmation.

## Scroll mapping and parallax

Map a declared scroll interval to animation progress, accounting for the geometry of the scroller and the subject, reverse movement, resizing and the boundaries, and decide whether a property tracks position directly or follows it through another dynamic response (a spring behind the scroll). To author the mapping, key a track by scroll offset and evaluate it where you need it: `python scripts/track_timeline.py eval track.json --times 0,120,240,360` treats the key times as scroll positions.

For parallax, map layers or scene elements to viewpoint or scroll movement for controlled relative displacement, keep content readable and the input relationship predictable, offer a static or reduced-motion alternative, and test the range of real input speeds, including a fast flick and a stop mid-way.

## Diagnosing browser motion

Trace a transition that misbehaves through its trigger, the resolved property values, the animatable interpolation, the element's lifetime and any competing writers of the same property. Inspect the real timeline and computed styles; then correct the responsible trigger, cascade, transform composition, visibility or fill behaviour. For cost, trace the animated property through the target's pipeline (layout, paint, compositing, allocation, frame presentation) to see which stage the work lands in, and choose an equivalent implementation or reduce the work where the observed cost harms the motion. Layout-triggering properties on large areas, repeated allocation and forced synchronous reads are the usual culprits.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Content loses its place in a scroll | local context not kept | test viewports through the scroll |
| Positions jump as items reorder | information not anchored | keep predictable positions |
| Wrong direction in a right-to-left layout | physical left and right | logical directions with named exceptions |
| Overlay too heavy or too faint on dark surfaces | one flat alpha for every elevation | use an elevation model |
| Frosted panel unreadable on a busy frame | blur and tint tuned on an easy backdrop | test adverse frames; opaque fallback |
| Element flickers on exit | removed before the exit ended | keep it until the exit is complete |
| Animation never starts | competing writer or fill, not the keyframes | inspect computed styles over time |
| Janky scroll animation | animating a layout property | move work to compositing properties |

## Completion checks

- [ ] Hierarchy and layout were tested at each viewport and scroll state, and logical directions have named exceptions.
- [ ] Parameter bindings resolve, units are visible, and translations were rendered and compared.
- [ ] Depth cues are paired and tested over changing backdrops, with an opaque fallback.
- [ ] State, entry, exit, cancellation and no-motion paths are defined.
- [ ] Scroll mappings and parallax were tested at real input speeds with a reduced-motion alternative.
