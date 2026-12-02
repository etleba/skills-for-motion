# Contrast, Luminance and Flicker

> **Load when:** text, marks or states must stay readable while colours, backgrounds, opacity or light change; when colour-vision differences, reduced acuity or host visibility settings could hide a distinction; when a translucent or blurred surface sits over moving content; or when anything flashes or changes brightness quickly.

## Measure contrast where it renders

A ratio means something only for the colours actually displayed.

1. Decode correctly and composite first: translucent backgrounds over the page, translucent text over the result. Browsers composite in encoded sRGB (source-over); a video or compositing pipeline may composite in linear light, which gives different midtones. Measure the result your host produces.
2. Pick the criterion by role and size: WCAG 2 ratio 4.5:1 for text, 3:1 for large text (24 px, or 18.66 px bold) and for marks needed to understand content, none for incidental decoration and logotypes.
3. Measure through time, not at keys. `scripts/contrast_timeline.py` interpolates each foreground and background track the way `colour_interpolate.py` does, composites them, samples the whole timeline and reports failing intervals with start, end, duration and the worst moment. A failure that exists only between passing keys is reported as `intermediate-only-failure`; a key that itself fails is `contrast-below-threshold`. Text faded almost to nothing (alpha under 0.05) is treated as hidden, not judged.
4. Measure the delivered pixels when the background moves. Frame mode takes a text mask and compares the glyph pixels with a ring around them (or a given background mask), and adds a worst case that pairs the text with the ring's 90th percentile in the unfavourable direction, which is what a busy moving background does to a thin stroke.
5. When a pair fails, change something real: the colour, the surface behind it, its opacity, or the state's timing. Then retest after compositing, transparency and encoding.

A ratio is one necessary check. Glyph size, weight, blur, how long the text is on screen and the viewer still decide readability.

## Use APCA as a second, polarity-aware view

APCA-W3 (version 0.0.98G-4g) gives a signed Lc value: dark text on light and light text on dark score differently, which matches the behaviour of thin bright strokes on dark backgrounds better than the WCAG 2 ratio. `contrast_timeline.py` always reports it, signed, beside the ratio. The APCA project's simple-mode levels are Lc 90 preferred and Lc 75 minimum for body text, Lc 60 for other content text, Lc 45 for large headlines and fine pictograms, Lc 30 for spot-readable text such as placeholders, and Lc 15 for non-semantic marks; check the current published lookup, which also ties levels to font size and weight. APCA is not a WCAG 2 conformance test; report it as a separate measure and keep the version.

## Keep distinctions visible across colour vision

Simulate with a named model, inspect all three kinds, and fix with a second cue.

| Model | What it simulates | Notes |
|---|---|---|
| Brettel, Viénot and Mollon 1997 | complete dichromacy, protan, deutan and tritan | projects linear-light LMS onto one of two half-planes, chosen by which side of the neutral axis the colour lies; anchors at 475 and 575 nm (protan, deutan) and 485 and 660 nm (tritan) |
| Viénot, Brettel and Mollon 1999 | protanopia and deuteranopia only | one matrix; never use it for tritan |
| Machado, Oliveira and Fernandes 2009 | anomalous trichromacy by severity 0..1 | interpolated between the published 0.1 steps; severity 1.0 approximates dichromacy but is not identical to Brettel |

Every model expects correctly decoded linear RGB and clips the result into gamut; a model is a description of one kind of colour vision, not a viewer, and a severity is not a diagnosis. Choose the model by the question: the default `--model brettel` is the full projection and covers all three kinds, including tritan, so use it as the worst case; `--model vienot` is a one-matrix simplification for protan and deutan that usually lands close to it, so compare the two once on the palette and keep Brettel for any pair where they disagree; `--model machado --severity 0.6` (or the severity you are designing for) shows the commoner anomalous forms.

1. Run `scripts/colour_light_lab.py cvd "#c1,#c2,..."` for the colours that must stay distinct: it reports each colour simulated and the Oklab distance of every pair, normal and under each simulation. Pairs near or below about 0.05 deltaEOK need another cue. For whole frames use `cvd --image frame.png --out sim.png --kind deutan`.
2. Check the moments that matter in motion: a status changing from green to red, two data series crossing, a highlight colour moving over a similar background.
3. Fix the relationship, not the simulation: add shape, label, position, pattern or timing; change lightness as well as hue; or revise the palette (`references/gamut-palettes-and-roles.md`). Then retest the real task.
4. Where real viewers with colour-vision differences are available, their reading outranks any model.

## Test recognition under reduced conditions

Essential recognition (a face, an icon's meaning, a state, an action) must survive the conditions of delivery: small output, reduced contrast, simulated colour vision and reduced acuity. Downscale to the smallest delivered size, lower contrast, simulate, and blur slightly to stand in for distance or age-related acuity; then ask whether the required task still succeeds. Older viewers also lose blue-yellow discrimination and adapt more slowly to light changes; use the real audience's conditions rather than a population average. Replace hue-only distinctions with shape, value, spacing or timing, then retest the task.

## Keep text readable over translucent and blurred surfaces

A frosted panel or tinted overlay over moving content changes its contrast every frame.

1. Measure the composited result over adverse frames (the brightest and busiest backdrop moments), not one still: frame mode with a text mask and its worst-case ring.
2. Blur does not create luminance separation; it only removes detail. Separation comes from tint, opacity, a darker or lighter scrim, or a stronger foreground.
3. Adjust blur, tint and opacity together and give the foreground its own treatment (weight, a subtle shadow or outline) where needed. Several stacked translucent layers can hide what the effect was meant to relate.
4. Provide an opaque alternative, keeping layer order and depth cues, when the user asks for reduced transparency, when the host cannot render the effect, or when no adjustment keeps the text readable.

## Prefer compositional remedies

Backplates, local gradients, outlines, shadows, repositioning text into a calmer region, or a protected zone usually solve a local contrast problem better than darkening the whole picture. Keep a stable text region rather than chasing the background frame by frame, and keep a backplate quiet so it does not become the next distraction.

## Respect host visibility settings

Test the actual platform result for increased contrast, bold text, button shapes, reduced transparency and forced colours. Forced colours (Windows high contrast and similar) replace author colours with system colours at paint time; backgrounds, shadows and many fills disappear, so boundaries, focus rings and selected states must be carried by strokes and system colour keywords (`currentColor`, `CanvasText`, `Highlight`). An author's own high-contrast theme is a different mechanism and needs its own test (`references/adaptive-dark-light-transitions.md`).

## Screen flashes and rapid luminance change

Flashing can trigger seizures. WCAG 2.2 defines a general flash as a pair of opposing changes in relative luminance of 0.1 or more where the darker state is below 0.80, and a red flash as a pair of opposing transitions involving a saturated red (R/(R+G+B) of 0.8 or more) whose CIE 1976 u'v' chromaticity changes by more than 0.2. Content fails when more than three flashes (seven or more transitions) fall within any one second and the flashing area exceeds the limit: 25% of a 10-degree field (the field taken as 341 x 256 CSS px at typical viewing, so the limit is 21,824 CSS px^2), or, in the broadcast form, 25% of the screen.

1. Run `scripts/luminance_flicker.py` in frames mode on the rendered frames at their real rate. It decodes them, reduces them for the screen (fine patterns lose amplitude in the reduction, and the report says by how much), measures modulation per grid region, counts transitions in every one-second window, checks the area limit (`css_px_per_frame_px` relates frame pixels to CSS pixels on the real display) and plays loops across the seam.
2. For a light rig or a measured region, samples mode reports modulation depth, steps and the dominant frequency.
3. Correct the source of the flash: reduce the luminance swing, slow it below three per second, shrink the flashing area, avoid alternating saturated red, or replace a strobe with a single change. Cuts, strobes, colour pulses and loops add up; screen the edit, not the effect alone.
4. This is a screening aid, not a certified analysis; broadcast deliveries may require a certified tool.

Separate intentional accents from accidental flicker: noise, temporal antialiasing, alpha edges, unstable exposure and encoder pumping all flicker too, and essential meaning should never depend on flicker.

## Failure modes to catch

- Contrast checked at keys only, or on uncomposited colours.
- A whole-frame average standing in for local text contrast or a local flash.
- Viénot's matrix used for tritan, or a simulation treated as a viewer.
- More blur expected to fix a translucent panel's contrast.
- Strobing status marks, or a flash test run on a single clip instead of the edit.

## Completion checks

- [ ] Essential text and marks pass their criterion through the whole timeline, on the delivered composite.
- [ ] APCA is reported with its version beside the ratio where text matters.
- [ ] Distinctions survive protan, deutan and tritan simulation and carry a non-colour cue.
- [ ] Translucent surfaces were checked over adverse frames and have an opaque alternative.
- [ ] Rendered frames were screened for general and red flashes over the real area and rate.
