# Camera, Transition and Transformation Tests

> **Load when:** probing spatial movement, reveals, transformations and continuity as creative variables; choosing between a cut and an elaborate transition; or checking a transition's midpoint and its effect on comfort.

## Separate camera change from object transformation

Decide whether the viewer moves, the world moves, the object changes, or several systems couple on purpose. Keep one stable reference when testing the other variable, otherwise a transition that feels wrong cannot be diagnosed: if camera, object and form all change at once, you do not know which created the effect. Use an impossible or non-Euclidean camera change only with a clear perceptual or narrative purpose.

## Choose the continuity mechanism

| Mechanism | Carries continuity by | Use when | Check |
|---|---|---|---|
| Cut | the content before and after | a continuous move would falsely imply identity or causality | screen direction, framing, the cut on action |
| Match cut | a shared shape, position or motion across the cut | two things should read as the same relation | position and scale of the match at the cut |
| Portal or occlusion handoff | something passing across the lens or a surface | continuity through a change of space | the occluder covers the swap fully for a frame |
| Camera and object counter-motion | the viewer's anchor | the object must stay while the world changes | the focal anchor stays on target |
| Morphing space | continuous change of the scene | the change is the point | every in-between frame still reads |
| Slide, push or scale | geometry and direction | ordinary navigation | direction consistent with the space |

Test framing, screen direction, parallax, focal anchor, occlusion and scale through the transition, and the midpoint composition: clever endpoints can pass through unusable frames.

## Make the test visible

`python experimental_motion_builder.py transform-study --travel 24 --rotation 24 --scale 1.18 --skew 18 --frames-dir t/ --sheet t.png` renders translate, rotate, scale and skew alternatives side by side, each easing out and back, as SVG and frames, so the effect of each transformation on the same shape is compared directly. For a real transition, render the frames and look at a sheet of the whole span: `python variant_sheet.py sheet --variant cut=c/ --variant move=m/ --columns 12`, then at the middle frames at full size. To judge a cut as an omission of the movement between two views, use `python animatic_strip.py gap --pair before.png=after.png`.

## Stress perception

Test the largest field motion, the fastest rotation or zoom, the smallest display, and the reduced-motion alternative. Large-field camera moves, strong parallax, rotation and zoom can cause discomfort for some viewers, independent of taste: treat spatial comfort and aesthetic preference as separate questions. Check repeated playback for transitions that occur often. Measure what can be measured (`python variant_sheet.py measure` gives motion energy and flash transitions per version); the comfort of a large-field move is judged by people, and the alternative for those who need less motion is designed, not assumed.

## Choose the simplest convincing mechanism

If a cut communicates better than an elaborate camera move, use the cut. Promote a complex transformation only when its spatial logic stays understandable at every frame. Keep the production representation consistent enough to reproduce the chosen test: record the camera path, the transforms and the timing that produced it.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| Cannot tell what made it feel wrong | camera, object and form changed together | change one at a time |
| Spectacular transition with an unreadable midpoint | only the endpoints were checked | review the middle frames |
| Discomfort reported | large-field motion with no alternative | smaller travel, anchors, an equivalent calmer version |
| An elaborate move where a cut would do | mechanism kept for its own sake | cut |
| The match does not match | position or scale off at the cut | align on the cut frame |

## Completion checks

- [ ] Camera, object and world responsibilities are explicit.
- [ ] Midpoint and high-motion conditions were reviewed at full size.
- [ ] A reduced or spatially calmer alternative exists where it is needed.
- [ ] The simplest mechanism that serves the idea was chosen.
