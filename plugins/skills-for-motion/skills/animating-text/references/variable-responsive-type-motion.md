# Variable and Responsive Type Motion

> **Load when:** actual font axes, optical size, responsive measure/reflow, viewport changes, font fallback or typographic state transitions determine how kinetic type can move.

## Inspect the actual font before designing the axis motion

Do not assume that a variable font exposes `wght`, `wdth`, `slnt`, `ital`, `opsz`, grade or any custom axis, or that two fonts use the same numeric range or interpolation behaviour.

Use `../scripts/font_probe.py` on the actual font file to inspect registered axes, min/default/max values, names, metrics, encoded glyphs and OpenType features. If exact font bytes matter, record their hash. A probe report does not prove interpolation quality or the renderer's final shaping.

Build specimens at the default, both extremes and useful intermediate values. Inspect real words, punctuation and numerals at the intended size. Animate one axis first so its typographic and layout effects are understandable, then test combinations.

## Keep axis meanings distinct

- **weight** changes stroke distribution and can change spacing or counters;
- **width** changes horizontal proportions and can trigger reflow;
- **grade**, where present, can change colour with less layout change than weight but is still font-specific;
- **slant/italic** may be different mechanisms and should not be treated as generic rotation;
- **optical size** changes drawings for rendered-size conditions, not merely apparent scale;
- **custom axes** require the font's own definition and specimen evidence.

Do not assign emotional meaning to an axis before seeing what the actual font does. If a numerical curve produces clogged counters, accidental weight jumps, broken spacing or lost identity, repair the typography rather than preserving the curve.

## Treat optical size as a size-conditioned design decision

Compare geometric scaling with the font's actual optical-size behaviour at the target rendered sizes. Inspect apertures, joins, spacing, stroke weight and fine detail. If the font has no suitable `opsz` axis, use a static optical master where available or compensate deliberately and proof the affected features.

Do not animate `opsz` as a substitute for zoom unless the font, renderer and intended design support that relationship. When actual rendered size changes, decide whether `opsz` should follow it, remain fixed for a stylistic reason, or switch/stage at a known state. Decide in the same way what sets stroke weight for each role: physical scale (a letter keeps its real proportion at any distance), screen size (it holds one weight on screen), material, or importance (key words heavier); say how that responds to distance, and check close and far views and camera moves for strokes that thicken, thin or shimmer as the distance changes.

## Design responsive layout and motion together

Define supported layout states from actual content and formats: viewport or frame width, line count, measure, type size, tracking, axes, alignment, motion amplitude and stable anchor. Recompose materially different aspect ratios instead of cropping or uniformly shrinking the original. Where a crop is the design (type bleeding off the frame), make it deliberately for each aspect ratio: enough of each word, or the part that carries its identity, stays inside the safe area, the cut edge reads as continuing past the frame and not as a mistake, and the full word has appeared in a stable state; check each variant through the motion and in each alternate format.

Use semantic anchors such as baseline, cap line, start/end edge or block centre where they survive reflow better than a fixed pixel trajectory. Re-evaluate the spacing hierarchy after every layout change. Build that hierarchy from the content and the type's own rhythm: give space inside a block, between related items, between components and between larger regions distances that step up visibly, compare linear, stepped and geometric progressions on the real layout, and record the exceptions where optical alignment or grouping needs a different gap.

Stress longest/localised copy, numeric magnitude changes, user text scaling and fallback fonts. A one-line motion cannot simply be replayed after it becomes three lines. For a table of figures or labelled rows in a narrow frame, choose the columns that matter, keep the identifying header or label with each row or stack each record with its labels, check which comparisons still work, and give a way to reach what was left out. Set density from the task: open for first-time or glance reading, tighter for scanning and comparison; change text height, inner spacing and the gap between regions separately, compare a compact and a spacious version on the real task (finding, reading, selecting), and where type is a control keep its hit area usable as the visible size shrinks.

## Inspect reflow rather than guessing it

Width, tracking, size and font substitution can move line breaks during animation. Decide whether the change is allowed to reflow, must occur outside the main reading interval, or requires isolated display text with controlled measure.

Use actual source and destination word/glyph boxes when continuity matters. `../scripts/type_motion_lab.py --mode reflow` is only a pressure estimate when given an average advance: give `average_advance` in the input JSON, in the same units as `width`, because if it is omitted the script silently uses 1 per cluster and the pressure is then relative only to a width counted in clusters. `../scripts/kinetic_type_builder.py reflow` can compile motion tracks from measured source/target boxes; it does not calculate font layout.

When a word changes line or container, choose the required continuity explicitly: preserve semantic identity, screen position, baseline relation, direction/velocity, or the settled layout. Not all can remain fixed simultaneously. For a word moving between lines or containers, use the real source and destination boxes (`../scripts/kinetic_type_builder.py reflow` compiles tracks from them), decide who clips the word at the midpoint (the source line, the destination line or neither), hand the content over only where both containers show it, and decide what an interruption does, so a stopped move returns cleanly to the source or lands at the destination and never rests half-moved.

## Use numeric axis helpers within their boundary

`../scripts/variable_axis_sequence.py` interpolates values inside caller-declared axis ranges. `../scripts/type_motion_lab.py --mode axis` can normalise an authored keyframe plan. These tools do not interrogate the font. Validate ranges with `font_probe.py` first when the actual resource is available, then render intermediate states in the target environment.

If the host substitutes a font, synthesises a weight or ignores an axis, treat that as a different typographic result. Check the actual resolved resource and metrics instead of assuming the CSS or project setting was honoured.

## Stress rendering and delivery states

Review the default, extrema, difficult intermediates, smallest/largest supported layouts, font-loading failure, zoom or user scaling, reduced motion and final delivered pixels. Variable changes can alter hinting, antialiasing, stroke survival and line breaks even when the axis values are valid.

## Diagnose variable/responsive failures

| Symptom | Inspect first | Repair |
| --- | --- | --- |
| axis value is valid but glyph looks wrong | actual intermediate specimen | constrain range, choose another axis or hand off to another state |
| width animation causes mid-read wrap | line measure and reflow policy | limit width, isolate display text or stage outside reading |
| weight change shifts layout unexpectedly | font metrics and actual resolved face | use grade if suitable, reserve measure or redesign hierarchy |
| zoom and `opsz` feel doubled | geometric size vs optical-size behaviour | decide which relation should drive `opsz` |
| fallback destroys timing | substituted metrics and line breaks | supply resource, choose compatible fallback or retime/recompose |
| same curve feels inconsistent across fonts | font-specific design spaces | inspect each actual font instead of reusing numbers as meaning |

## Completion

Variable/responsive type is resolved when actual axes and resources are known; default, extrema and intermediate specimens have been considered; optical size follows an explicit rendered-size policy; responsive states are composed with real copy; reflow is measured or explicitly bounded; host fallback is treated as a changed typographic result; and numeric interpolation is not mistaken for font or perceptual validation.

For static face/role/metric decisions use `message-hierarchy-and-motion-ready-type.md`. For renderer/resource/delivery verification use `type-production-render-and-delivery.md`.
