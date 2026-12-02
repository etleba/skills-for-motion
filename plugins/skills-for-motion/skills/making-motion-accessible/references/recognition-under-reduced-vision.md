# Recognition Under Reduced Vision

> **Load when:** a subject, symbol, glyph, state or action has to be recognised at small size, at low contrast, with blur or reduced acuity, off-centre, among neighbouring shapes, in greyscale or under colour-vision simulation; when icons, small type or symbol families are being drawn or animated; or when a hue-only distinction needs a second cue.

## What survives, not what is sharp

The test is whether the person can recognise the intended subject, action or information in the delivered scene under the conditions they will meet. Essential recognition has to survive small output, reduced contrast, colour-vision differences and reduced detail or acuity, and any distinction that rests on hue alone needs a diagnostic shape, value, spacing or timing cue. Retest the required task after each correction: a simulation is a way to find what to look at, never proof that anyone can read the result. Use the real audience and conditions rather than a population average. Fine-detail contrast sensitivity falls with age faster than coarse sensitivity, the lens yellows, and processing and adaptation slow, so thin strokes, blue-yellow distinctions and short exposures are the first to fail for older viewers; do not derive a timing multiplier from averages.

## Build the stress sheet

`scripts/recognition_stress_sheet.py variants frame.png --output sheet.png --target 16,64,192,86 --small-width 96` lays out one or more frames (`--frames 0,10` for an animation or video) as delivered and under each condition:

- small output (`--small-width`), shown enlarged by nearest neighbour so the pixels the viewer actually gets can be inspected;
- contrast reduced to 50% and 25% about mid-grey;
- Gaussian blur at `--blur 1,2,4` pixel sigmas, or one sigma from a stated acuity with `--acuity 20/80 --ppd 40` (pixels per degree at the viewing distance; sigma is taken as half the minimum angle of resolution, a rough model);
- greyscale (luminance only);
- protan, deutan and tritan simulations (Brettel 1997);
- peripheral viewing: blur that grows with distance from `--fixation X,Y`.

With `--target` it also measures, in every variant, the target's median colour against the ring around it: the luminance ratio, the CIEDE2000 distance and the share of the original separation kept (`separation_kept_pct`). A variant keeping under half of the delivered separation raises `separation-lost`; greyscale is exempt because it removes hue by design. `--report` writes the numbers beside the picture. Look at the sheet and then run the real recognition task with someone who has not seen the work.

## Crowding, confusion, masking and low contrast

A target can be hard to recognise for four different reasons, with four different fixes. Compare the target alone and among its neighbours at the actual size, exposure and attention position, and decide which is happening:

- **Low contrast:** the target is weakly separated from its surround. Raise separation.
- **Crowding:** the target is visible but confused with close neighbours, a problem that grows with distance from the point of fixation. Increase spacing, enlarge or move the target toward fixation.
- **Confusion by similarity:** neighbours look like the target. Change their shape, size or colour, not only their spacing.
- **Masking or hiding:** the information is not available at all (overlap, a busy background, an effect on top). Remove or move what hides it.

`scripts/recognition_stress_sheet.py crowding frame.png --target 224,64,192,86 --ecc-deg 6 --ppd 30` reports the target against its surround (`low-contrast` fails when the target is both under 3:1 and under 10 CIEDE2000 from it), the nearest other content in pixels and in target sizes (`tight-spacing` under a quarter of a size), the best match between the target and any similar-sized patch around it by normalised cross-correlation (`similar-flankers` from 0.7), and, when you give the eccentricity and pixels per degree, whether the nearest neighbour sits inside Bouma's rule of thumb, a critical spacing of about half the eccentricity (`inside-crowding-zone`). Bouma's rule is for peripheral viewing and is a rule of thumb, not a clinical measure; viewing off-centre is a practical diagnostic. Do not answer crowding by sharpening detail.

Crowding matters in moving crowds, small graphics, peripheral interface cues, compact badges and brief shots. A thumbnail at one fixed size cannot stand for cinema, installation and compact media alike.

## Draw for the size

- **Render at native scale.** Render every supported size and pixel density at the display scale and inspect stem coverage, diagonals, counters and fringing; choose size-specific simplification, grid fitting or hinting, an antialiasing choice or fixed-size snapping to suit the actual output. Enlarged previews hide what a viewer sees, so read the nearest-neighbour tile of the sheet.
- **Type.** Choose a face from a role-specific specimen at real size, distance and exposure: compare aperture, counters, stroke survival, width, ascender and descender distinction and confusable glyphs (I, l, 1, O, 0, rn and m) with the real language and numerals. Separate glyph recognition from sustained reading and from expressive display use.
- **Polarity.** Dark-on-light and light-on-dark versions of the same form differ in apparent weight, counter openness and edge spread. Compare them and give the reverse its own adjusted form when inversion changes the read.
- **Filled and outlined.** Compare the two for the particular symbol, size, polarity and state, preserving the outer or inner features that identify it (filling can erase a gap that identifies a symbol; a thin outline can disappear). Choose a state contrast that stays understandable throughout a transition, and make sure the selection state is visible when the transition is paused or motion is reduced.
- **Variable symbols.** When an icon animates fill, weight, grade or optical size, take axis names and ranges from the actual resource, test the full interpolation for shape loss, metric drift and polarity changes, and have a static state alternative.
- **State modifiers.** Build a state from a recognisable object base plus a distinguishable modifier. Balance the modifier's position, overlap, separation and apparent weight at each size, keep the base's contour, and do not make the colour the only difference.
- **Families.** Check a family for consistency with repeated, blinded judgements: randomise the unlabelled family, collect judgements of size, weight, sharpness and alignment from several people, test supported mirror and rotation states, correct repeatable outliers and reassess the whole family. One viewer's isolated preference or one hero pose is not evidence.

## Replace hue-only distinctions

Where colour carries a distinction, find what else can: shape, a marker, value difference (lightness), spacing, position, pattern or timing. Test the replacement under the simulations and at the smallest size, and repeat the task. Neither greyscale nor one supposedly safe hue proves that anyone can use the result; see the colour reference for models and palettes.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| target recognisable alone, lost among others | crowding or similarity | measure with `crowding`; change spacing or shape |
| recognisable at design size, not at delivery size | enlarged preview used | render at native scale |
| filled version loses the identifying gap | filling erased a feature | outline or redraw |
| icon morphs through an unreadable middle | axes not tested across range | test the full interpolation |
| state distinguished only by hue | colour is the cue | add shape or value difference |
| judgement came from one hero pose | family not sampled | blind repeated judgements |

## Completion checks

- [ ] The delivered frames were viewed under small output, reduced contrast, blur, greyscale, the three colour-vision simulations and off-centre viewing.
- [ ] Target separation was measured in each, and the cause of any loss (contrast, crowding, similarity, masking) was identified and fixed at that cause.
- [ ] Hue-only distinctions have a diagnostic second cue, retested in the real task.
- [ ] Glyphs, symbols and variable icons were checked at native size, in both polarities and through their transitions.
