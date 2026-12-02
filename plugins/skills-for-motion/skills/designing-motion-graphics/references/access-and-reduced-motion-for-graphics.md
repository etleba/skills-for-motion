# Access and reduced motion for graphics

> **Load when:** a graphic piece must stay usable for people who cannot or should not take the full motion, colour or sound: reduced-motion equivalents, contrast over moving backgrounds, colour-vision checks, flashing, moving text, captions and descriptions, text alternatives, and how much of the screen moves.

## Contents
- Equivalents, not removal
- Moving text and captions
- Contrast over moving content
- Colour vision
- Forced colours
- Flashing
- How much moves
- Crowding and attention
- Descriptions and alternatives
- Failure signatures
- Completion checks

Essential information must reach the viewer by a path that does not depend on full motion, colour or sound. Decide that path while designing, not after delivery.

## Equivalents, not removal

Replace a motion-dependent information path with a lower-motion or static equivalent that communicates the same state and hierarchy. A meaning available only through rapid or disorienting movement has failed; "reduced motion" is a different presentation of the same meaning, not an empty one. Map travel, zoom, parallax, spin and distortion to a crossfade, an immediate state change, a small opacity or colour change, a shorter mask reveal or a static frame, and check that each carries what the movement carried. Ship the settled still alongside the animation (the settled state is the equivalent for many pieces), and keep a paired stationary asset where the host cannot reliably stop an embedded animation.

## Moving text and captions

Where moving text could obstruct access, give the user pause, stop or a low-motion behaviour, and keep the readable state, the information order and control of duration when motion is disabled or interrupted. When expressive typography cannot carry dialogue and sound information reliably, provide faithful captions or a transcript, and treat the picture, the captions and the titles as separate reading tasks competing for the same attention; stagger them or place them apart rather than layering them.

## Contrast over moving content

Contrast must hold in the delivered, composited frames, not in the layer swatches. Compute the luminance contrast from correctly decoded colour values, apply the criterion that fits the content and its size (4.5:1 for normal text, 3:1 for large text and non-text parts), retest after compositing, transparency and delivery, find the failing pair or time interval, and change an actual colour, a supporting surface or the readable state.

`python scripts/review_sheets.py contrast frames --box 96,560,700,620 --text-colour "#ffffff" --min-ratio 4.5 --fps 24` takes the pixels in the box that are not the text colour (within `--ink-tolerance`), measures their contrast against the text at a low percentile (`--percentile`, default 2), frame by frame, and returns the failing time intervals. Text over video or an animated gradient fails in intervals, not everywhere, so fix the interval: darken or add a scrim only where it fails, move the text, or change its colour when the background crosses its luminance.

## Colour vision

Test whether essential states and encoded values remain distinguishable under protan, deutan and tritan simulation with an identified model and severity, then fix a failed relationship with a redundant cue (shape, value, spacing, timing, a label) or a revised palette, and retest the required task. Replace hue-only distinctions with a diagnostic cue; also check recognition at small output size, reduced contrast and reduced detail or acuity.

`python scripts/review_sheets.py cvd frame.png --type all --out-dir sim --colours "#d62728" "#2ca02c" --min-delta-e 10` writes the image under each simulation (the Machado 2009 model at severity 1, a dichromacy; one model, not a person) and compares each pair of supplied colours in CIELAB before and after, flagging pairs that fall below the minimum. Use real users' evidence where you can; a simulation does not replace it. `python scripts/review_sheets.py thumbs frame.png --out-dir out` gives the greyscale and value-group views, which also show whether value alone separates states.

## Forced colours

Test the graphic under forced system colours at paint time. Use the system colour roles where they apply, and make sure essential boundaries, focus, selected states and meaning survive when shadows and background effects are removed. Author-designed increased-contrast themes are a different mechanism and a different test. For SVG, colours given as presentation values are replaced by the system palette in forced-colours mode unless the page says otherwise, so a shape distinguished only by fill can collapse into one colour: add an outline, a pattern or a label that survives.

## Flashing

Keep flashes to three or fewer in any one second, for general flashes and for saturated red, and keep the flashing area small. Screen every piece with rapid light or colour change, cuts, strobes and loops that could combine. `python scripts/review_sheets.py flash frames --fps 24 --luminance-step 0.1 --area-fraction 0.0278` counts pairs of opposing luminance changes (the darker image below 0.8 relative luminance) that cover the given share of the frame (the default is 21,824 of 1024 by 768 pixels) in any one-second window and fails above three. It is a screening: it does not test red flashes, depends on the display and viewing size, and is not a certification. Treat a saturated-red alternation as a flash at the same rate, and use a recognised tool before regulated or broadcast delivery. Strobed work that is deliberately flashing (some physical or experimental pieces) needs a stated, warned context and the user's acceptance of the risk.

## How much moves

Compare the area occupied by motion over a stated interval by integrating the moving screen-area fraction through time; a constant fraction f for T seconds is f times T. Use it to find long or widespread movement and to compare reductions under the same viewing conditions, keeping peak area, overlaps, displacement or speed, and repetition as separate quantities. It is an authored exposure proxy, not a comfort, vestibular-risk or medical threshold, and it must not double-count overlapping movers.

`python scripts/layout_audit.py exposure --scene scene.json` rasterises the previous and current outline of every element that changed between frames into one mask per frame, so overlaps count once, and reports area-seconds, the peak share and when, the seconds at or above area thresholds and the seconds each element moves; `--frames DIR` measures the rendered frames' changed pixels instead. Use it to compare the full-motion and reduced-motion versions.

## Crowding and attention

- **Crowding.** Compare an identifiable target alone and among neighbouring forms at the actual size, exposure and attention position. Separate visible-but-confused crowding from hidden information, masking or low contrast, then change spacing, flanker similarity or the presentation rather than sharpening detail.
- **Interference.** Compare the task with and without competing animated layers, interruptions or peripheral movement; look at missed information, reading regressions, lost place and extra effort; then quiet, pause or remove the competing motion while keeping the task's own cues.

## Descriptions and alternatives

- **Alternative text.** Write a contextual alternative that gives the motion's essential subject, action and result, or, when the image is a link or control, its destination or function; put a longer explanation beside the graphic when it cannot fit. State, freshness and any change over time belong in it.
- **Audio description.** Make important visual action and state available through description or a text equivalent that says what changes and why it matters. Fit spoken description around essential dialogue and sound, or choose an extended or alternative presentation when the available gaps cannot carry the meaning.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Reduced-motion version loses the message | removal, not equivalence | map each movement to a lower-motion equivalent |
| Text fails over some frames only | contrast checked on one frame | `contrast` over the sequence; fix the interval |
| Two states confuse | hue only | add a shape, value, spacing or timing cue; retest |
| Shape disappears in forced colours | distinction by fill only | outline, pattern or label |
| Strobe-like sequence | cuts and loops combine | `flash`; slow or remove |
| Everything moves at once | no budget for motion | measure `exposure`; stagger and reduce |

## Completion checks

- [ ] Every motion-dependent meaning has a static or lower-motion equivalent that was viewed, and the settled still is delivered.
- [ ] Contrast was measured on composited frames over time, and colour-vision and forced-colour conditions were checked.
- [ ] Flashing was screened and the limits and untested conditions are stated.
- [ ] Moving area over time was measured for the full and reduced versions.
- [ ] Captions or a transcript, and text alternatives and descriptions, exist where sound or visual action carries meaning.
