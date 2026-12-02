# Raster Mark Recovery and Export

> **Load when:** the only source of a mark is a raster; you need its components, counters, outline, centreline, hull or edges; you are tracing it to vector; preparing raster or alpha exports; supersampling, sharpening or warping a mark; or recovering lettering from a low-resolution image.

Prefer the vector master. Recover from a raster only when nothing better exists, and say so in the handoff. Every operation below starts from an ink mask and reports in pixels.

## 1. Decide whether to recover

Use an existing alpha channel or vector source if one exists: it preserves the intended artwork better than any threshold. When you must recover a foreground mask from a raster whose background differs by brightness or colour, select the region, choose a threshold or ramp, inspect bounds, and keep the source untouched. Check fine and translucent edges against contrasting backgrounds. Matting with a trimap (separating definite foreground, definite background and an uncertain boundary) earns its cost only for photographic sources with soft edges and fine strands; check spill, holes and strands over alternate backgrounds. A flat logo does not need it.

## 2. Make the mask, then describe it

Every command of `scripts/mark_raster_trace.py` takes the same mask options: `--mask-from auto|alpha|luma|colour` (auto uses alpha when the image has transparency), `--threshold`, `--invert`, `--bg`, `--open R`, `--close R`, `--min-area N`, `--fill-holes none|all|small:N` and `--connectivity 4|8`.

- **Opening and closing.** Opening (erode then dilate) removes specks and thin bridges; closing (dilate then erode) bridges narrow gaps and fills pinholes. Choose by the problem: unwanted foreground specks call for opening, narrow background gaps for closing. Pick a radius smaller than the feature you must keep.
- **Holes.** Fill enclosed holes by an explicit rule, never blindly: a counter is identity. `--fill-holes small:N` fills only holes of at most N pixels and protects the real counters.
- **Components.** State the connectivity: 8-connected foreground joins pieces that touch diagonally, and the background then uses 4. Check merges, fragmentation and holes, and drop true specks with `--min-area`.
- **Contours and hierarchy.** Outer boundaries and counters come out of `trace` with a parent relation, orientation and a simplification tolerance (Douglas-Peucker, in pixels).

`scripts/mark_raster_trace.py analyse MARK.png --skeleton --centreline-out centre.txt --skeleton-png sk.png` reports components (area, bounds, centroid, counters, hull area, area the hull adds, solidity), and with `--skeleton` the thin centreline (thinning in order of distance to the background, spurs shorter than `--prune` removed), its end points, branch pixels and local stroke width. The centreline is written as path data in the image's pixel space, ready for the mask route of a stroke reveal. `--hitmiss endpoints|isolated|corners` matches a 3 by 3 pixel pattern in all four rotations on the ink mask: `isolated` counts stray single pixels (open the mask or raise `--min-area` when there are any), `endpoints` finds the tips of one-pixel lines and `corners` the convex corners. It does not scale, so for a thick mark use the skeleton's end points from `--skeleton` instead.

- **Hull.** A convex hull that adds a large share of a component's area (`concave` warning above a quarter) would swallow its concavities if used as a mask, box or collision shape.
- **Thickening.** `thicken MARK.png --rings 3 --output out.png` adds pixels ring by ring without merging regions or closing counters. Plain dilation does both.
- **Outline.** `outline MARK.png --width 2 --side outer|inner|centred --colour "#ff0000" --output ring.png` makes a border from the mask by distance from its edge, then you colour and composite it.

## 3. Trace to SVG

`scripts/mark_raster_trace.py trace MARK.png --output mark.svg --tolerance 0.6 --fill "#0b3d91"`

Contours are found by marching squares at the 0.5 level of the antialiased plane, so edges land between pixels, then simplified, and written as one compound path per component with its counters (even-odd). The command renders the trace back at the source size and reports its overlap with the source mask (`trace-fidelity`, warning below 0.97). A polygon trace recovers shape; it is not an editable redraw. Use it to morph, split and reveal, then redraw by hand if the mark is to be maintained.

`scripts/mark_raster_trace.py edges MARK.png --low 40 --high 100 --sigma 1 --lines 4 --circles 20:60` runs Canny (smoothing, gradient, non-maximum suppression, linked thresholds) and optional Hough lines and circles. Hough primitives recover the construction of a geometric mark (a circle's centre and radius, the angle of a bar) so it can be redrawn exactly. Choose sigma and thresholds for the feature you want located: too little smoothing finds noise, too much loses fine detail.

## 4. Recovering lettering

A generic upscaler improves photographic sharpness, not letters. Treat a low-resolution wordmark with a text-specific path and validate it against the intended string: compare glyph structure, and use OCR or a person to read it. Better, rebuild the wordmark from a vector source or the outlined original. A plain pixel crop does not blur an image by itself; resampling, low source resolution, palette conversion and an earlier lossy step do.

## 5. Exports and fidelity

- **Production geometry.** Normalise the viewBox, artboard and crop and the transform stacks, remove hidden junk without changing visible geometry, and keep the point count economical for animation without simplifying across identity-defining corners or curves. Expand live strokes, effects and fonts only for the delivery copy, and keep the editable master.
- **Supersampling.** To render finely, render at a higher spatial scale, scale every spatial quantity (stroke width, blur radius, offsets) consistently, then filter down to the delivered size. Compare candidate filters and scales at the display size, including thin features, high-contrast edges, transparency and moving sub-pixel phases.
- **Sharpening comes last.** Apply limited output sharpening after the final resample, compare with the unsharpened result for halos, ringing, damaged small glyphs and amplified compression structure, and choose strength from the actual image and display size.
- **Alpha.** Compose foreground over background with associated colour (premultiplied by coverage), keep the output alpha convention, treat zero coverage and extended-range or emissive values deliberately, and match RGB and coverage through filtering and resampling. When later filtering, blur or a transform would draw in an unsuitable edge colour, extend plausible edge colour outward into the transparent region and keep coverage separate; extending RGB is different from dilating alpha. Inspect moving edges after the downstream operation. Check for matte fringes on transparent exports against the intended backgrounds.
- **Placement.** To fit a mark on a surface, construct an affine or projective transform from real correspondences or geometry, sample by the inverse mapping, and inspect the warped boundary and scale.
- **Verify.** Compare the settled frame or asset with the authoritative source at the target size, check dimensions and hashes where a manifest exists, and test the actual target renderer for SVG, filter and stroke differences.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| The counter vanished | holes filled blindly | use `small:N` or none |
| Two parts merged | closing radius too large or plain dilation | reduce, or use thickening |
| Trace overlap below 0.97 | threshold or tolerance | lower tolerance, check the plane |
| Fringe on dark backgrounds | unassociated colour or no edge extension | composite associated, extend edge colour |
| Soft, haloed small glyphs | sharpened before the final resample | sharpen last, lighter |

## Completion checks

- [ ] A vector source was sought first; the handoff says if the mark was recovered.
- [ ] Mask options and connectivity are stated; counters are protected.
- [ ] A trace was verified by overlap, and primitives were recovered where the construction is geometric.
- [ ] Exports were verified against the authoritative source at the target size and renderer.
