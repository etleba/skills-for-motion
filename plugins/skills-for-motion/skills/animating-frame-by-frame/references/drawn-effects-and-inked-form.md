# Drawn Effects and Inked Form

> **Load when:** drawing speed or motion lines, building inked shade from solid masses into tapered line groups, mixing ink or paint layers, simulating wet-ink spread, separating colour plates or hatching, halftone, painterly reduction, write-on of a mark along a path, a visible material break, or a displacement warp such as heat shimmer, liquid or a shockwave

No script here draws these marks. They are made by hand, procedurally or in a compositor, and judged with the exposure sheet (`exposure_sheet.py`, which gives each effect its own column and cadence), the light table (`onion_sheet.py onion`) and the spacing measurement (`onion_sheet.py spacing`).

## Motion lines

Motion lines follow the path of the action and lead the eye to where it is going. Control six things.

1. **Path.** Take the path from the keys' arc or measure it from the drawings (`onion_sheet.py spacing --frames drawings/ --track-colour "#d64830"` gives the position and step per frame). The lines lie along the path's tangent, parallel or converging gently on the destination or impact.
2. **Length.** Set it from the speed: start with a line about two to three steps long behind the leading edge, longest on the fastest step, and test. A line longer than the action explains reads as a streak.
3. **Attachment.** Either anchor the lines to the moving edge so they travel with it (draw them on the subject's cadence, or they shake against it), or leave them hanging in space where the object was, to fade (a trail). Choose one per effect.
4. **Density.** Few, uneven in length and spacing; more for a larger or faster mass. An even comb reads as a texture.
5. **Life.** Each line lives a few frames: it appears on the fastest step, shortens and goes within two to four drawings. A line that outlives its action points the wrong way.
6. **Contrast and occlusion.** Keep them lighter or thinner than the subject, behind it, and out of the face or the focal point. They express speed; they must not replace the subject or point against its travel.

Test by freezing one frame: a viewer should say which way it moves. Then watch at speed: the lines should be one effect, on one cadence, registered to the subject.

## Inked shade

Build shade from the form, in this order.

1. **Solid dark masses first.** Decide the shadow shape from the light direction as one or two deliberate solid blacks. They carry the read at a glance and the cheapest first pass is only these.
2. **Taper into line groups.** Between the mass and the light, let tapered lines feather the tone: thick where they leave the mass, thinning, spaced wider and shorter as they reach the light. Vary stroke width, spacing, length and direction.
3. **Direction by form and material.** Lines that wrap the surface suggest the turn of the form; parallel lines suit a smooth surface, crossed lines a rough one, broken lines a fibrous one. Use groups of a few lines with uneven gaps; uniform spacing reads as a mechanical screen.
4. **Reserve irregular clusters** (stipple, scribble, scratch) for purposeful texture: bark, stone, fur. Do not use them to model a form.
5. **Check at final size.** Squint, or blur a copy by about the line spacing: the lines should merge into a smooth, monotone tonal gradient from the mass to the light. At 1x the lines should not alias or beat against the pixel grid; spacing under about 2 px shimmers.
6. **Check attachment.** The groups must travel with the form. Draw each new frame over the previous one (`onion_sheet.py onion`), keep the group structure, and adjust. Re-randomised hatching reads as crawl unless it is a deliberate boil; if it is, measure it (`line_boil.py measure`).

## Mixing ink and paint layers

Additive RGB mixing is wrong for ink. Overlapping translucent inks multiply their transmittances, so two layers darken and shift hue the way pigment does; a normal-blend average of cyan over yellow gives a washed-out grey-green, a multiply gives green. Use `blend: multiply` for ink layers (a shape's `blend` in `roto_shapes.py`, a column's `blend` in `exposure_sheet.py`) and do it in linear light when the layers are photographic. For opaque paint mixed on the surface, the result of two colours is not the RGB average either (blue and yellow make green, not grey): mix in a pigment-like model or choose the mixed colour by eye and test the overlap areas. Check every place two marks overlap.

## Wet ink and bleed

For an ink that spreads on paper, shoot a real plate when the look depends on the paper's fibre (see the physical reference), or build a controlled spread. A simple one: the ink coverage diffuses over time (a Gaussian blur of the coverage whose width grows with the square root of time), a paper-absorbency noise map breaks the edge, and a threshold with a soft ramp gives the ragged boundary. Control the final spread radius, the rate, when it stops (drying: the rate falls to zero), and keep the dark core. Composite as a multiply layer. Judge it over the paper and at speed; a bleed that never stops reads as a blur.

## Colour plates, halftone and painterly reduction

- **Plates and offsets.** Separate colour plates, hatching layers or other image layers, then offset them by a rule: for depth, offsets that grow with distance from the focal plane; for motion, along the movement and in proportion to speed; for print character, a small constant misregistration. Protect small faces, lettering and the gaps that carry detail from separation: mask them out of the offset.
- **Halftone.** Let dot size follow the tone (or the material response), at a pitch large enough to survive delivery (about 4 px or more), and put the screens for different plates at different angles (for example 45, 15 and 75 degrees) to avoid moiré. Decide whether the screen is attached to the object (it moves with the surface) or to the frame (it stays and the object slides under it). Render at the delivered size or an integer multiple: resampling a halftone creates moiré. A fine screen is hard on compression, so test the encode. Keep line and hatch layers independent of the screen.
- **Painterly reduction.** A Kuwahara-type filter replaces each pixel with the mean of the calmest nearby region, flattening texture into painterly patches while keeping edges; the radius sets the stroke size. Apply it selectively (a background or a depth band), not to the figure you must keep sharp, and compare shape preservation, depth and motion with the unfiltered version. Apply the same parameters to every frame and watch for patch boundaries that jump from frame to frame.

## Write-on along a path

To reveal a mark or letter as if drawn, control the traversal (progress along the path, eased in drawings), the length of the revealed stroke, the offsets at the start and end (a head that leads and a tail that follows), and the relationship between the revealed stroke and the filled artwork. When the visible filled letter is not itself a stroke, reveal it with a mask that follows the centreline (a skeleton, see the rotoscope reference) and is at least as wide as the letter, so the fill appears to be drawn. Hand-drawn, each drawing adds a segment: set the number of drawings by the path length and the cadence, and ease the progress with `onion_sheet.py chart` spacing (`slow-in-out`). Check the first and last frames, and that no stray stroke shows before the head arrives.

## A visible material break

Separate three things: the outer surface, the internal structure that the break exposes, and the matter expelled. Match the break to the material and the action: glass shards radiate from the impact, ceramic cracks branch, paper tears with a fibrous edge, wood splinters along its grain; the direction follows the applied force; larger pieces move slower. Give the exposed interior its own texture and colour and the fragments the surface or interior of the piece they came from, in a few large and many small pieces rather than undifferentiated scatter. Keep the damage through the aftermath: the crack stays, the gap stays. Build the timeline on the sheet: the contact (a hold), the first cracks (one or two drawings), separation, debris flight, rest. Simplify the anatomy to what the shot needs to read.

## Displacement warps

Heat shimmer, liquid refraction, a signal glitch and a shockwave are displacement fields applied to an image or layer. Define the field's scale (wavelength), amplitude (a small fraction of the smallest feature that must stay readable), time behaviour (scroll speed and cadence, on twos to match drawn work), and its boundary and occlusion rules: clamp or reflect at the frame edge rather than wrapping, and mask the field so a foreground object in front of the effect is not warped. Sample by inverse mapping with a smooth filter. `line_boil.py make --input plate.png --out-dir shimmer/ --frames 24 --drawings 6 --hold 1 --amplitude 3 --scale 80 --anchor keep.png` applies smooth random displacement fields to one picture, which suits heat or water over a plate; the anchor mask protects landmarks and readable states.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Speed lines look like a comb | even spacing and length | vary both; fewer lines |
| Lines point the wrong way | life longer than the action, or anchored to the wrong edge | shorten life; anchor to the trailing edge |
| Hatch crawls | groups redrawn from scratch each frame | draw over the previous frame; keep group structure |
| Overlapping inks look grey | normal blend used | switch to multiply; check overlaps |
| Halftone beats against the screen | resampled after halftoning | render at final size |
| Debris looks like confetti | no separation of surface, interior and matter | build the three layers; vary piece sizes |

## Completion checks

- Each effect has its own column, cadence and life, and was watched at speed and as a frozen frame.
- Inked shade reads as a smooth gradient at final size and travels with the form.
- Overlapping ink layers were checked in the overlap; halftone and reduction were checked after delivery encoding.
- Displacement warps leave landmarks readable and foreground unwarped.
