# Depth, Surfaces and Translucency

> **Load when:** conveying that one surface sits above another (a raised panel, an inset control, an overlay); computing an elevation-dependent tint; building a translucent or blurred surface over changing content; or providing the opaque version for people and hosts that cannot use transparency.

Depth in an interface is a set of cues that must agree: how light the surface is, what shadow it casts, whether it looks inset or raised, and whether you can see through it. Each cue has a different cost in legibility, compositing and performance, so choose them together and test them where they will be seen.

## 1. Choose the depth cues as a set

| Cue | Strength | Weakness |
|---|---|---|
| Surface tone (lighter or darker with elevation) | Survives where shadows are faint, as on dark themes; cheap | Steps can round to the same colour; needs a rule per theme |
| Key and ambient shadow | Reads as light and distance | Weak on dark surfaces; clipped by overflow; costs to render |
| Inset or bevel | Reads as a pressable or recessed control | Reads as decoration when overused; fiddly at small sizes |
| Translucency with blur | Relates a surface to what is behind it | Contrast depends on the backdrop; compositing cost; unavailable in some hosts |

Pair cues deliberately (tone plus a soft shadow is common), and test them with the surface and background conditions that will actually occur, including overlapping states, a surface over a surface, and the change as one rises or settles. State the order: the higher the surface, the stronger the cues, consistently.

## 2. Compute an elevation tint with the model you ship

A tonal elevation overlay composites a tint colour over the base surface with an opacity that grows with elevation. Models differ, and they are not interchangeable:

- **Logarithmic overlay.** Opacity is `(4.5 * ln(elevation + 1) + 2) / 100` for elevations above zero, capped at 1. At 1 dp it is 5.1 percent and at 24 dp 16.5 percent.
- **Tint table.** A clamped, piecewise-linear table of elevation to opacity (for example 0, 1, 3, 6, 8 and 12 dp mapping to 0, 5, 8, 11, 12 and 14 percent), interpolated between its levels and held at its ends.
- **Role-based surfaces.** Discrete container roles chosen by level, with no continuous overlay at all.

Read the framework and version you ship on and use its model, its tint colour and its endpoint handling. Keep three things separate: the shadow distance, the tint opacity and the surface tone. For a surface that lifts and settles continuously, animate the opacity with the elevation; for a role-based system, switch roles instead of tweening between them.

`python scripts/surface_depth_lab.py spec.json` with `"mode": "elevation-overlay"` (`model`: `m2-log`, `m3-table` or `table` with your own pairs; `surface`, `tint`, `text`, `min_wcag`) returns the opacity, the composited colour and the text contrast at each elevation, and warns if steps are not monotonic or round to the same 8-bit colour, in which case tone alone will not separate them and a shadow or outline is needed.

## 3. Build a translucent surface against the real backdrop

A frame of the backdrop you tested on is not the backdrop you will meet. Moving, bright or high-frequency content changes the contrast under the text from frame to frame. Test against several real frames, including the worst you can find (a bright area, a fine checker or text, a photograph with a hard edge).

The levers are blur, tint opacity and the treatment of the foreground. They do not substitute for each other: more blur averages a busy backdrop towards its mean, which often leaves a mid-grey that white text cannot read, so blur alone does not create luminance separation.

`"mode": "translucency"` takes backdrop frames (`frames` or `frames_dir`), the text `region`, the text colour, the tint, `alpha`, and `blur_px` (a Gaussian standard deviation, as in CSS `backdrop-filter: blur()`), and reports for each frame the lowest contrast and the fifth-percentile contrast of the text region over the blurred, tinted surface, the worst frame, the smallest opacity that reaches the target ratio, and the contrast of the opaque fallback. Judge by the lower percentile, not the mean, because a patch of text on a bright spot is unreadable even if the average is fine. Check the prediction against the browser when it matters (capture the panel with `browser_frame_capture.py`; on a gradient-and-checker test the prediction matched Chrome's `backdrop-filter` to within 1 percent).

Keep the cost in mind: backdrop filters are expensive, so keep them to small areas, do not animate the blur radius, and stack as few translucent layers as you can; several layers obscure the very content the effect is meant to relate.

## 4. Provide an opaque version

Switch to an opaque surface when the person or the host asks for reduced transparency, when the capability is missing, and when the backdrop destroys legibility. The opaque version keeps the layer order and the depth cues (tone and shadow, not transparency) through the transition, so the stacking still reads. Its colour is chosen on its own: it must pass the same text contrast, which the translucency check verifies from `opaque_fallback`. Test the switch itself, because a surface that changes from translucent to opaque abruptly in the middle of a transition looks like a flash.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Text unreadable over some frames | Tested on a flattering frame | Test the worst frames; read the 5th percentile |
| More blur made it worse | Blur averaged to mid-grey | Raise tint opacity; check contrast |
| Dark-theme panels do not look raised | Shadow only | Add tonal elevation |
| Several steps look identical | Rounded to the same colour | Fewer levels or add shadow or outline |
| Elevation animation steps between tones | Role switch tweened | Switch roles; do not tween |
| Panel gets a hard edge when transparency is off | No matching opaque version | Design the opaque surface |

## Completion checks

- [ ] A coherent set of depth cues is chosen, with a stated order, and tested over overlapping states.
- [ ] The elevation model, tint and endpoints match the framework and version shipped.
- [ ] Translucent surfaces meet the contrast target at the fifth percentile over the worst real frames.
- [ ] An opaque version exists, passes contrast by itself, and keeps depth cues through the switch.
- [ ] The cost of blur and stacked layers was checked on the target device.
