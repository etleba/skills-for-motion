# Matte, Edge and Premultiplication

> **Load when:** combining layers that have fractional coverage; a cut-out shows a dark or light fringe, a halo or a hard edge; deciding straight or premultiplied alpha; pulling a key or a matte from a plate or a raster logo; removing spill; extending edge colour before filtering, resizing or defocus; a glow, fire or additive layer must not occlude; values above 1 or below 0 are in play.

## Contents

- Coverage and colour are two things
- Establish which convention a file uses
- Combine layers with over
- Give edge pixels a colour before filtering
- Pull a matte
- Remove spill and recover foreground colour
- Raster logos and cut-outs from flat artwork
- Candidate masks from segmentation models
- Edge role decides softness
- Failure signatures and corrections
- Completion checks

## Coverage and colour are two things

A layer pixel holds colour and coverage (alpha, how much of the pixel the object fills). Straight (unassociated) colour is the colour of the object itself, ignoring coverage. Associated (premultiplied) colour is already multiplied by coverage, so it is the light the pixel contributes. Over is simple only on associated colour: the result is Cf + Cb (1 - af) for colour and af + ab (1 - af) for alpha. Every filter, resize and defocus is a weighted average, and an average is only correct on associated colour; run it on straight colour and pixels with no coverage drag their meaningless colour (usually black) into the edge.

Do all of this in linear light unless a host is known to blend code values. Mixing encoded values makes mid coverage too dark and thin light-on-dark lines too thin, and it is the usual reason a composite looks different from the same layers in a browser or a game engine (reproduce the host on purpose with `--space encoded`, see below).

## Establish which convention a file uses

1. Never trust the label. Run `alpha_composite.py check --input in.png --declared straight` (or `premultiplied`). It reports colour under zero alpha, colour above alpha, values outside 0 to 1, and how soft-edge colour compares with the nearest opaque interior: about equal means straight, scaled by alpha means associated.
2. Treat the findings as evidence. Colour above alpha is legal in associated HDR and emissive data, so it is reported, never rejected. Negative values are legal in wide-gamut scene-linear data. Range checks written for 8-bit display images (colour never exceeds alpha, everything within 0 to 1) are wrong for these files.
3. Convert only to cross a boundary: `alpha_composite.py premultiply` and `unpremultiply` keep the file layout. Unpremultiply divides only where alpha exceeds `--floor` (default 1e-4); pixels below it get zero colour and are counted, because dividing a tiny coverage amplifies noise enormously.
4. PNG and JPEG hold 8-bit or 16-bit display values. Keep scene-linear, associated or HDR data in `.npy` (or another float format); a PNG write clips and the report says how much.

## Combine layers with over

- `alpha_composite.py over --fg fg.png --bg plate.png --out comp.png` composites in linear light by default and accepts straight or premultiplied inputs (`--fg-alpha`, `--bg-alpha`), a placement offset, an opacity and a 16-bit output.
- `--space encoded` blends code values the way most browsers do. Use it to check how the delivered asset will look in such a host; do not use it to build the master.
- A glow, flame, spark or light pass adds light without hiding what is behind it. Give it as an emission layer (`--emission glow.npy --emission-gain 1`): associated colour with zero coverage. Putting the same layer in as an ordinary over layer makes it occlude and darkens its own edge.
- A translucent surface written straight into an opaque destination is not the same operation as compositing a separate translucent layer over it. Keep the layer separate and composite it, or the fringes will be wrong and the layer cannot be retimed.
- The same arithmetic on authored samples, for a quick check of a blend before committing: `alpha_composite.py sample spec.json` (over, multiply, screen, add).
- Judge the contrast of text or marks after compositing, from the final pixel pair, not from the layer's own colour: a translucent layer over a changing backdrop changes the pair every frame (measure that final pair on the frames where the backdrop is lightest and darkest with the making-motion-accessible Skill's contrast checks, and where it falls short use the opaque treatment in the layer-order reference's decisions table).

## Give edge pixels a colour before filtering

Pixels outside a cut-out carry no useful colour, so a later blur, resize, warp or defocus mixes edge colour with black or with whatever the exporter wrote. Extend the foreground colour outward first, leaving coverage untouched:

- `alpha_composite.py edge-extend --input cutout.png --out extended.png --method push-pull` fills from progressively coarser averages and is the default; `--method rings --radius 8` extends ring by ring up to a distance and keeps the colour local. The report measures the fringe a test blur (`--test-sigma`) makes before and after; if the "after" fringe is not near zero, enlarge the radius.
- This is colour extension, not alpha dilation. Growing the matte (`composite_effects_builder.py matte --expand`) changes coverage and copies the nearest solid colour into the new ring; the two are separate operations and a cut-out that needs both does them in that order: grow, then extend, then filter.
- Extend before resizing, warping or motion blur, and keep the extended colour until the final over.

## Pull a matte

Choose the method from what the plate allows, cheapest first, and write the result as a 16-bit matte:

| Plate | Method | Command |
|---|---|---|
| a screen of one colour | colour or luma key with an inner and an outer threshold (a soft ramp, never a single threshold) | `matte_extract.py key --input plate.png --out alpha.png --method chroma --key-colour "#00b140" --inner 0.05 --outer 0.25` |
| a background that is brighter or darker than the subject | luma key | `--method luma` |
| a clean plate of the empty background exists | difference key | `--method clean-plate --clean bg.png` |
| fine structure (hair, fur, smoke, motion blur) | three-level map, then closed-form matting | `matte_extract.py trimap --matte rough.png --out trimap.png --fg-erode 3 --bg-erode 6`, then `matte_extract.py matte --input plate.png --trimap trimap.png --out alpha.png` |
| a usable but rough matte | guided refinement to the plate's own edges | `matte_extract.py refine --input plate.png --matte rough.png --out alpha.png --radius 8` |

- Limit a key to where the screen is with `--region x,y,w,h`, exclude known junk with `--garbage g.png`, and protect solid areas the key keeps nibbling with `--core c.png`.
- A trimap's unknown band must be wide enough to contain the real transition: narrow for a crisp edge, wide for hair. Too narrow, and the matte inherits the rough edge's mistakes; too wide, and cost and error rise. The solve is memory-hungry: when the unknown band's bounding box holds more than `--max-pixels` (default 400000) pixels, `matte` stops and suggests a `--scale`, which solves on a reduced copy and then refines at full size.
- For a moving shot, run the same settings over the sequence (`--frames dir/ --out-dir out/`), then `matte_extract.py chatter --frames dir/` to measure frame-to-frame edge instability. A matte that is correct on every frame but chatters needs the settings stabilised or a temporal pass, not another static tweak.
- Inspect the matte as the viewer will: over a dark, a light, a mid and a saturated background (`alpha_composite.py sheet --input cutout.png --out sheet.png --backgrounds "#000000,#ffffff,#808080,#00b140"`) and at speed. A matte that looks clean on one backdrop often fails on another.

## Remove spill and recover foreground colour

Spill is screen colour bounced onto the subject; it makes an edge green or blue even when the matte is right.

- `matte_extract.py despill --input fg.png --out clean.png --screen green --method average` limits the screen channel to the average (gentle), the maximum (stronger) or the minimum (strongest) of the other two. Where spill removal darkens the subject, replace the lost light (`--replace luminance`, `none` or a `#hex`), and keep faces, skin and any hue that really is the screen colour with `--protect m.png`. `--sheet` writes before and after.
- Despill after the matte is pulled and before the cut-out is extended or composited, on the foreground colour, never on the plate you key from.
- `matte_extract.py matte --foreground fg.png` writes the estimated foreground colour for the soft pixels, the colour the object has under the screen, which is different from the plate colour at those pixels. Use it for hair and glass; it is not the same operation as extending edge colour into empty pixels.

## Raster logos and cut-outs from flat artwork

1. Keep the source. Use an existing alpha channel or the original vector when there is one; a recovered matte is a fallback.
2. Choose the key from what separates the mark from its background, brightness or colour, and use a soft ramp between an inner and an outer threshold instead of a single cut.
3. Restrict the region so the key cannot grab similar colours elsewhere, then check the result over contrasting backgrounds, especially thin strokes and any translucent parts.
4. Thresholds and crop boxes tuned on one image do not transfer to another; re-measure per asset.
5. Contaminated edge colour is the usual defect. Extend the colour (above) and, if the mark was antialiased over a known background, estimate the foreground colour instead of reusing the edge pixels.

## Candidate masks from segmentation models

A mask from a prompted segmentation model is a candidate, not a result. Inspect for omitted parts (thin limbs, holes, transparent regions) and wrongly included neighbours, correct with `trimap` and `matte` or `refine` on the real plate, then apply the local operation. Judge across the shot: model masks flicker at boundaries from frame to frame, so run `matte_extract.py chatter` on the sequence before trusting them. No model is bundled; any mask file in 8 or 16 bits enters the same way.

## Edge role decides softness

Do not give every edge the same treatment. Decide what each boundary tells the viewer: silhouette, turning form, contact, material change, depth separation or graphic action. Keep silhouette and contact edges crisp and continuous, soften edges that belong to motion or depth, and remove strong boundaries that compete without adding information. Hair and fur read through their clump hierarchy and gaps together with the silhouette, so compare the outline, the internal structure and the movement, not the outline alone. A hard threshold on such an edge removes exactly what the viewer reads.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| dark fringe around a cut-out after a blur or resize | filtering straight colour, or colour under zero alpha | extend edge colour, then filter on associated colour |
| light halo over a dark background | edge colour from the old background, or despill left too light | extend colour from the solid interior; despill; check on a dark backdrop |
| mid-coverage edges too dark or lines too thin | blending encoded values | composite in linear light unless matching a host on purpose |
| glow occludes what it should light | emission composited as an ordinary layer | use an emission layer |
| matte edge crawls | key thresholds hard or noise in the plate | soft inner and outer thresholds, refine to plate edges, then check chatter |
| subject turns the screen colour at the edge | spill | despill on the foreground colour, protect true hues |
| values clipped after a PNG write | HDR, emissive or negative values in 8-bit or 16-bit PNG | keep `.npy` through the pipeline, clip only at delivery |

## Completion checks

- [ ] The alpha convention of every input was checked, not trusted from its label.
- [ ] Over and every filter ran on associated colour in linear light, or the host-matching exception is stated.
- [ ] Edge colour was extended before any filter, resize, warp or blur.
- [ ] The matte was inspected over contrasting backgrounds and, for a moving shot, measured for chatter.
- [ ] Spill was removed from the foreground colour with true hues protected.
- [ ] Values outside 0 to 1 were kept in float files until delivery.
