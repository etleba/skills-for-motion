# Finite Vector Motion

> **Load when:** authoring SVG motion with SMIL or CSS for a badge, status mark or micro-widget: timing, easing, staging, reveals, morphs, value changes, layer setup, or making the animation settle and degrade safely

## Make the rest state the truth

Author the badge so its base attributes, the ones a non-animating host draws, are the settled final state. Then four situations agree: a host that never animates, a screenshot, a reduced-motion viewer and the end of the animation.

- **SMIL**: give the element its final value as its attribute, animate from the start value to it with `fill="freeze"`, and do not use `begin="0.2s"` for a delay: before an offset begin the element shows its base value, so the final state flashes on screen and then jumps back. Start at `begin="0s"` and hold the first value through the delay with `keyTimes` (values `"0;0;1"`, keyTimes `"0;0.25;1"`).
- **CSS**: put the final state in the element's normal style and the start in the first keyframe, with `animation-fill-mode: both` so the start state applies during `animation-delay`. A `@media (prefers-reduced-motion: reduce)` rule that sets `animation: none` then leaves the final state.
- **Hidden layers** (an outgoing value, a sweep band) rest invisible through a presentation attribute (`opacity="0"`, or positioned outside a clip path), not only through a stylesheet, because some hosts drop `<style>`.

`compact_motion_builder.py badge` builds label/value badges this way for reveal, change, scan, pulse and progress, in either engine; `badge_svg_lint.py` flags a frozen end value that differs from the base attribute (`base-differs-from-end`).

## Choose SMIL or CSS by the host

- **SMIL** (`<animate>`, `<animateTransform>`, `<set>`) runs inside an SVG shown as an image in the browsers sampled by 2026 research, needs no script, and is compact. It ignores reduced-motion preferences. Pair it with a still copy that a CSS reduced-motion rule swaps in, or ship a static variant through `<picture>`.
- **CSS keyframes** honour `prefers-reduced-motion` and support finite iteration counts and easing, but some image hosts sanitise styles inconsistently. Test the real host.
- **Never script.** Script does not run in an image embed.
- Coordinate separate timelines deliberately: SMIL `calcMode="spline"` needs one `keySplines` entry per interval and the same number of `keyTimes` as `values`, or browsers drop the animation; its default is linear, not CSS's `ease`. Several `<animate>` elements on one shape run independently; give them the same `dur` and `keyTimes` when they must stay in step.

## Time it for the travel and the task

- **Duration from distance and size.** A 4 px nudge inside a badge reads at 150-250 ms; a reveal across a 100 px micro-widget needs 300-500 ms. Exits can be shorter than entrances. Do not import a platform-wide constant; compare entrance, exit and in-place changes at real speed.
- **Easing from the property.** Use ease-out (fast start, gentle arrival) for things arriving, ease-in for things leaving, and a near-linear curve for a progress fill tied to work. Check the curve's ends: a CSS cubic-bezier with a y-value above 1 overshoots, which can push a badge's content outside its clip. When a curve is given as cubic-bezier, the time-to-progress mapping needs the curve inverted for x, not evaluated at t directly.
- **Stagger from meaning.** Offset related parts in the order they should be read (label, then value, then the status dot), from a meaningful origin. Keep the total group time capped: when items multiply, shrink the per-item delay instead of growing the total. Check when useful content becomes readable.
- **Audit presets.** A library "bounce in" or "slide up" brings its own distance, overshoot, blur and implied importance. Check each against the meaning before using it; replace the parts that conflict.

## Prepare, push and settle with restraint

Physical cues work at small size only when they serve the event:

- **Anticipation**: a 1 px dip or a brief hold before a value pops makes the change noticeable; skip it when the change must feel instant.
- **Exaggeration**: push the one feature that must read (the check mark's stroke, the new number's weight) and compare against the plain version at real size; if amplitude does not improve the read, change the hold instead.
- **Squash and stretch** on a dot or chip: decide whether area is preserved and apply it around the contact or pivot, not the box corner.
- **Follow-through**: an attached tick or underline can lag its parent by one or two frames and settle. Inspect stops and reversals for overshoot that leaves the badge wobbling. Nothing should still move after the state has settled.

## Reveal, draw and mask with explicit geometry

- **Masks and clips** reveal or conceal with a coordinate space, edge and relation to the content you choose. Inspect intermediate frames: half-revealed text must not form a misleading partial word.
- **Figure and ground**: when a mask or a letter makes figure and ground swap roles, decide which region owns each boundary at the midpoint; an accidental ambiguous frame looks like a glitch.
- **Draw-on** a stroke with `stroke-dasharray` and `stroke-dashoffset` set from the real path length (`getTotalLength()`, or compute it); a guessed length leaves a visible tail before the draw starts or a gap at the end. A filled glyph is not a stroke: reveal it through a mask drawn along a centreline.
- **Motion lines and trails** follow the actual path toward the destination, attach to the subject, and fade within a few frames; a bounded number of echoes with decaying opacity reads as speed, more reads as duplicates.
- **Clones** that multiply or distribute a mark need clear source and destination identities and must resolve into meaningful end states. Give each copy a visible origin on the source mark and stagger the copies so the split reads; if at 1x on the review sheet they blur into one shape or do not land on distinct end states, reduce the count or the travel.

## Morph and transform with correspondence

- **Morph** only between shapes with matching structure: the same number of path commands in compatible order, so landmarks (corners, holes, the check mark's elbow) travel to their counterparts. When correspondence fails, cross-fade, cut, or stage the topology change; a twisting morph at 16 px reads as noise.
- **Glyph and digit changes**: keep counters, joins and terminals recognisable through any morph. For changing numbers, a turn-taking cross-fade (old out, then new in) or a short vertical slide inside a clip reads better than a simultaneous cross-fade, which overlaps glyphs into a double exposure.
- **Shared element** transitions (a chip expanding into a panel) take source and destination geometry from the real layout, move container, clip and content together through the midpoint, and define interruption and return.
- **Variable icon axes** (fill, weight, grade, optical size) can animate a state change; test the whole interpolation range for shape loss, metric drift and the reversed polarity.

## Animate values honestly

- Interpolate a changing number in its own domain (counts as integers, percentages with fixed decimals, dates by day), always land on the exact final value, and do not animate through values that would mislead: counting up from zero on every page load implies a change that did not happen.
- For data marks, animate what changed. Keep object identity (the same bar is the same item), keep scales compatible, and distinguish addition, removal, reordering, rescaling and value updates. Start from the previous values, not from zero; `microvisual_lab.py` bars take `previous` values for this, and when the previous values needed a wider scale they change values on the shared scale first and then rescale to the current one.
- Unknown or missing values do not animate into place as if measured.

## Choose transitions by the relation they keep

Pick a transition for what it preserves: shape (morph), position (slide), colour or value (fade), identity (shared element), or nothing (a cut). An ornamental wipe that preserves no relation only adds time.

## Set up SVG layers for animation

- Separate animated parts into groups with their own transform origin while preserving the original artwork, inherited styles, transforms, `viewBox` and alignment; check the assembled result against the original before animating.
- Choose live `<text>`, outlined paths or raster by editability and host: live text stays crisp and searchable but renders with the viewer's fonts; outlined text looks the same everywhere but loses selection; pin live text width with `textLength` when a fallback font would overflow.
- In SVG, CSS `transform-origin` resolves in the user coordinate system (`transform-box: view-box`) unless you set `transform-box: fill-box`; place pivots explicitly.

## Keep files small without changing the result

Remove unused definitions and metadata, reuse shapes with `<use>`, round coordinates to the precision the size needs (two decimals at badge size), simplify paths, and drop keyframes that do not change the curve. Compare the optimised render with the original at real size and check timing is unchanged.

## Failure modes to catch

- Endless animation for a finite state change.
- A begin offset that flashes the final state before the animation starts.
- Base attributes that differ from the frozen end value, so non-animating hosts show a different state.
- Stroke-dash used on forms with no drawing metaphor, or with a guessed path length.
- Morphs that twist at tiny size; simultaneous cross-fades of digits.
- Residual wobble after the state has settled.

## Completion checks

- [ ] The base state is the settled truth; a still render and the final frame match.
- [ ] Engine chosen for the host; reduced motion yields the settled state.
- [ ] Duration, easing and stagger are justified by travel, size and reading order.
- [ ] Reveals, draws and morphs use real geometry and correspondence.
- [ ] `badge_svg_lint.py` reports no failures in image-embed context.
