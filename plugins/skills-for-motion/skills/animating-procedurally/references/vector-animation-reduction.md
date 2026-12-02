# Vector Animation Reduction

> **Load when:** making a vector animation smaller or cheaper without changing what it shows (fewer keyframes, rounder numbers, simpler paths, unused definitions removed, shapes reused); cleaning curves and strokes before animating them; building a shape morph; translating a described appearance or transition into SVG; or authoring a self-contained declarative SVG animation.

Contents: reduce against an original; keyframe tracks; SVG files; curve and stroke hygiene; morph correspondence; translating a description; declarative SVG animation; failure signatures; completion checks.

## Reduce against an original

Keep the untouched original and measure every reduction against it. The tools bound the geometric and timing change; they do not prove the picture reads the same. After reducing, render the original and the reduced version at the delivered size and play them side by side, on the real host if the host matters. A smaller file that reads differently is a failed reduction, however small the measured error.

## Keyframe tracks

`scripts/vector_motion_reduce.py keys --input tracks.json --output reduced.json [--tolerance 0.25] [--fps 60] [--force]` reads `{"tracks": {name: [{"t", "value", "ease"?}]}}`, where a value is a number or a list. A key is removed only when the track without it stays within `--tolerance` at every sample (taken at `--fps`) and the key is none of: a local extreme, the edge of a hold, a jump, or the end of an eased interval. The report gives the keys before and after and the worst sampled error.

The tolerance is in the track's own units, and one run has one tolerance. A position in pixels, a rotation in degrees and an opacity from 0 to 1 want different values, so reduce them in separate files, each with a tolerance set to the smallest change that could be seen at the delivered size. Sample at the playback rate or higher. Check that holds, overshoots and the final value survived by playing the reduced file.

## SVG files

`scripts/vector_motion_reduce.py svg --input art.svg --output art.min.svg [--precision 2] [--tolerance 0.25] [--force]`:

- removes the children of `<defs>` that nothing references;
- rounds numbers in geometry, transforms and animation values to `--precision` decimal places, and reports the largest coordinate change;
- simplifies paths made only of straight segments (`M`, `L`, `H`, `V`, `Z`) with the Douglas-Peucker algorithm at `--tolerance` in user units; curved segments (`C`, `S`, `Q`, `A`) are rounded but not simplified;
- checks that every SMIL animation still has as many `keyTimes` as values;
- lists identical path data that could be one shape reused with `<use>`.

Choose the precision from the largest size the artwork will be shown at: the rounding error, in display pixels at that size, should stay far below a pixel. Fewer decimals on a small viewBox that is shown large visibly moves a thin feature. Do the reuse by hand where the listed paths really are the same shape: a reused shape keeps its identity, but a transform on the `<use>` must not break an animation that targeted the original.

## Curve and stroke hygiene

These are edits made by judgement before or instead of automatic reduction.

- **Controls.** Identify the necessary endpoints and curve events (extrema, inflections, corners), remove redundant Bezier controls, set tangent handles where continuity needs them, and adjust only the controls that fix a visible defect. Compare shape and editability; a lower node count is not the goal.
- **Inflections.** Mark where the curve is meant to change from convex to concave, remove accidental inflections and restore missing ones, and for a family of forms compare them for a common rhythm.
- **Corners.** Define the treatment by angle, scale, inside or outside role and animation state. A single radius on every corner clogs small internal corners; open or sharpen those instead.
- **Caps, joins and miter limits.** Choose them deliberately, inspect acute-angle geometry, and compare live strokes with expanded outlines in the real renderer. When delivery needs expanded outlines for deterministic output, keep the editable stroked master.

## Morph correspondence

A morph is a promise that part A becomes part B. Decide the correspondence first: which contour matches which, which holes and landmarks persist, and what identity cue must stay readable in the middle. Then make the point sets correspond: sample both outlines at the same number of points by arc length (`curve_sampler.py` in path mode, equal-distance resampling), match direction, and choose the start point that minimises the total distance between corresponding points. Look at several in-between frames, not only the ends. Where a continuous correspondence produces an unusable middle, change the transition (a cross-fade, a cut, a staged change of topology) instead of forcing the morph.

## Translate a description into a target

When a typed description of an appearance or transition (layers, units, timing, effects) has to become SVG, SMIL, CSS or another target, translate it field by field: keep the units, keep the layers in order, carry every field the target supports, and handle each unsupported property explicitly (drop it with a note, or substitute something and say so). Render the result and compare it with the intended appearance; a translation that parses is not one that looks right.

## Declarative SVG animation

Where scripts cannot run (an image embed, an email, a README), animate with SMIL: bind an attribute or transform to an explicit duration, a value sequence and a temporal interpolation.

- Make the base geometry the readable still, so a host that never animates shows the settled state; the animation should start at 0 s and end on that state (`fill="freeze"` or values that end at the base).
- Give `values` and `keyTimes` the same count (`vector_motion_reduce.py svg` checks this), and set `calcMode="spline"` with `keySplines` when the easing matters; the default is linear, not a CSS ease.
- Coordinate separate attribute and transform timelines with the same durations and begins; their defaults do not match each other or CSS.
- Choose repeat count and end state on purpose; an indefinite loop in an image is a permanent cost to attention.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| A reduced animation overshoots or stops early | a key removed at a hold or extreme, or tolerance too loose | tighten `--tolerance`; reduce per property |
| Thin features move after rounding | precision too low for the display size | raise `--precision` |
| A morph twists or collapses in the middle | no purposeful correspondence, wrong start point or direction | resample, align start and direction; or change the transition |
| Corners clog at small sizes | one universal radius | treat small internal corners separately |
| An animation breaks after reuse with `<use>` | the animated element was the original | animate the instance, or keep the original |
| A host shows the wrong state when still | base attributes are not the settled state | set base geometry to the end state |

## Completion checks

- [ ] An untouched original was kept, and the reduced version was rendered and compared with it at delivered size.
- [ ] Track tolerances are in each property's units, and holds, extremes and the final value survived.
- [ ] Morphs have a stated correspondence and were inspected at intermediate frames.
- [ ] Declarative animation starts at 0 s, settles on its base state, and has matching `values` and `keyTimes`.
