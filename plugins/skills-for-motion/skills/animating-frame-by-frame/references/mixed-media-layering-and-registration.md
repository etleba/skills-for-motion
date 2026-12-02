# Mixed-Media Layering and Registration

> **Load when:** combining drawn, photographed, cut-out, painted and rendered elements in one shot: setting the rules for a collage, assigning a change of medium to the story, deciding which layer owns each cue, laying out cut-outs, projecting photographs onto shallow layers, choosing a transition, recovering a mask from a raster, compositing with alpha and removing spill, ordering operations, or testing the comp early

## Give the combination a reason and rules

Elements from different media belong together because of something they say: a photographed place against drawn figures says memory against now; a scanned page against a rendered object says record against invention. Write the reason first. Then set rules on each axis, either compatible (they agree) or deliberately opposed (one axis breaks on purpose, the same one every time).

| Axis | Compatible | Deliberately opposed |
|---|---|---|
| Edge | the same softness or hard cut | a razor cut-out edge against painted soft edges |
| Depth | one perspective and occlusion order | flat stacking against a deep photograph |
| Scale | one scale | scale jumps that mean something (a giant hand) |
| Texture | shared grain or paper | clean vector against rough plate |
| Crop | consistent framing | a torn or cut crop that shows the join |
| Colour | one palette or grade | a single opposing hue that marks the outsider |
| Transition | one way of entering and leaving | a different way for the intruding medium |

A pasted-together look is what you get when nothing states the reason: test by removing an element and asking what is lost.

**Medium changes belong to the story.** Make a map of the beats and the medium of each, and make each change mean something (the photograph becomes a drawing as a memory fades). Test by removing one technique at a time: if the story reads the same and nothing is lost, remove it. Count the techniques showing at any moment; when their complexity hides the progression, simplify.

**Assign each cue to the layer that owns it.** For every stylised cue (grain, a shadow, a glow, a line quality, a colour grade) choose the layer by what it attaches to (the object, the light, the camera), how it depends on the view, what data it needs and how much control the artist needs: the drawing, the plate, an effect layer, the light, the composite. A cue put in the wrong layer slides, crawls or cannot be revised.

## Plan and test the whole early

- **Integrated test.** Build a short test progressively: a rough blockout with timing, then material, light, effects, comp and delivery, choosing the hardest representative interaction in the shot (the drawn figure crossing the photographed surface in raking light). Isolated assets hide translation problems.
- **Test the comp early.** Render a representative downstream treatment (grain, texture overlay, grade, the real encode) on a few frames while the animation is still rough, so decisions are made on an image like the final one.
- **Rebuild a flat target as elements.** When the target is one painted still, separate it into controllable layers (drawn, plate, effect), choose the animation method for each, and note the colour interpretation, the resolution and the extra picture the camera moves need. A paint-over that cannot be reproduced from the layers cannot be animated.
- **Cut-out layout first.** Flatten the subject and the environment into cut-outs, move them along the planned staging with `exposure_sheet.py` columns (`offset` and `move` keys, `render`), and look for contours that merge in context (a silhouette that touches a background edge) before building any detail.
- **Living photograph.** Cut a photograph into foreground, middle and background layers at different depths and apply a small constrained camera move. Keep the parallax small enough that edges and the uncovered areas do not show (paint the area behind each cut-out, with overscan), and add life that suits the picture (a lamp flicker, a drifting cloud, on twos) so a still is not dead and not overactive.
- **A figure's contour as a boundary.** When layered imagery or painted abstraction fills a recognisable figure, tune which interior image shows and what it covers, and test recognition over the whole reveal: a frame where the interior value matches the exterior loses the figure.
- **Reveal across the real boundary.** A page turn, a flap, a cut, a viewport or a slide advance conceals a reveal. Look at what the audience already sees before that boundary, and give the set-up and the reveal their time and space in the delivered format and reading direction (a 9 by 16 crop can cut off the set-up).
- **Adapting a story to a handmade medium.** Keep the intended emotional and causal destination and reconsider chronology, subplot spacing, the extent of action and the visual and sound performance the medium can do: a small-scale puppet shot cannot carry a crowd. Build the new sequence and revise the writing and the pictures together, returning to the script after the objects exist.

## Choose a transition by the relation it keeps

| Relation kept or changed | Handmade example |
|---|---|
| Shape | a round clay head becomes a moon |
| Position | the thing leaves frame left and the next arrives from the right |
| Colour or value | a dark area fills the frame and opens onto the next scene |
| Transformation | a drawing is folded into the next object |
| Masking | a hand or cut-out wipes the picture away |
| Camera passage | the camera moves through a gap |
| Action | a throw is caught in the next shot |
| Accumulation | marks build until they are the next picture |
| Medium | photograph to drawing through a shared outline |

A transition with no attention logic is decoration; cut it.

## Inspect and recover edges

- **Without beauty shading.** Look at the layers as flat silhouettes or ID colours, a depth order and the final image together, to find popping, swimming, tangencies and wrong boundary ownership. `roto_shapes.py build --mattes` writes a matte per shape; view layers as flat colour.
- **A mask from a raster.** Where a cut-out sits on a background that differs by brightness or colour, select the region, set a threshold with a soft ramp (`scan_cleanup.py lines --input scan.png --output mask.png --levels 0.45,0.85` does this for ink on paper), inspect the result against dark and light backgrounds for fine and translucent edges, and keep the source untouched. Prefer an existing alpha or vector source when there is one. A clean plate shot without the subject gives a difference matte.
- **Alpha-over.** Over is C = C_f alpha_f + C_b (1 - alpha_f) on associated colour, with alpha_out = alpha_f + alpha_b (1 - alpha_f). Keep colour and coverage matched through every operation: blur and resample associated (premultiplied) colour, grade straight colour after unpremultiplying, and treat colour at zero coverage as meaningless. An additive glow has colour and no coverage: keep it as its own layer. `exposure_sheet.py render --space linear` composites in linear light; `--space encoded` composites code values. Say which space a composite used.
- **Spill.** When a keyed foreground carries the old background colour at hair, cloth or translucent edges, limit the spilling channel against the others in the edge band (for green spill, green no higher than the mean of red and blue), apply it through a matte so genuine colours the same hue survive (a green dress), and check over alternate backgrounds and through time.
- **Edge-colour extension.** Before a later blur, defocus or transform draws in the wrong colour from the transparent area, extend plausible edge colour outward by the filter's footprint (each transparent pixel takes the colour of its nearest opaque pixel, for example with a nearest-index distance transform) and leave alpha alone. This is not a dilation of the matte. Inspect moving edges after the downstream operation.

## Order of operations

Two operations that look interchangeable often are not. Sharpening then resizing differs from resizing then sharpening; blurring before flattening alpha leaves fringes; grading before and after a composite gives different edges; anything that quantises (a GIF palette) is irreversible. Test the order by running both and comparing. A usual order for a captured and painted shot: register, level the flicker, clean the line or matte, paint and composite (with alpha handled as above), grade, resize, sharpen last, then quantise and encode, keeping a lossless master before the lossy steps. When a late change forces an earlier operation, rerun everything downstream of it.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Elements feel pasted on | no stated reason or rules | write the reason; set each axis |
| Dark fringes on edges | colour not premultiplied through a blur | filter associated colour |
| A green or blue edge halo | spill left in the edge band | spill-limit through the matte |
| A cut-out edge crawls | mask thresholded per frame | one ramp, one setting for the shot |
| A parallax move shows edges | too much move, no overscan | smaller move, paint behind the cut-out |
| Sharpening halos | sharpened before resizing | sharpen last |

## Completion checks

- The reason for the combination and the rule on each axis are written, and each change of medium has a story job.
- Every cue has an owner layer.
- A short integrated test with the real comp treatment and encode was watched at speed.
- Masks were inspected over dark and light backgrounds; the composite space and the order of operations are stated.
