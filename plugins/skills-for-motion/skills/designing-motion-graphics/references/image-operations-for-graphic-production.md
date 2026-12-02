# Image operations for graphic production

> **Load when:** a designing-motion-graphics job needs a raster operation on its way to the finished frame: an outline from a mask, a matte, mask clean-up, a trace to vector, a blur or edge response, a transform, a composite, a halftone or plate offset, or protecting faces and text from an effect.

## Contents
- What this Skill measures and what it does not
- Masks, outlines and clean-up
- Connected regions, contours and holes
- Edges, gradients and smoothing
- Compositing and edge colour
- Transforms and compression
- Effects that must not damage the focus
- Pattern, plates and transforms of structure
- Failure signatures
- Completion checks

## What this Skill measures and what it does not

The scripts here compare, measure and review images (`scripts/review_sheets.py diff`, `contact`, `thumbs`, `scripts/layout_audit.py edges` and image-mode regions) and render scenes and vector paths (`scripts/scene_render.py`, `scripts/svg_path_morph.py render`). They do not extract mattes or run morphology. When a job needs one of the operations below, do it in the project's image tool, state the parameters, and verify the result with the review tools: diff the output against its input to see exactly where it acted, view an enlarged contact sheet for edges, and check it on a light and a dark background. The rules here are the decisions to make before the operation and the failures to look for after it.

## Masks, outlines and clean-up

- **Outline or border from an alpha mask.** Build it by dilation, erosion and subtraction: dilate minus the mask gives an outer outline, the mask minus its erosion an inner one, dilation minus erosion a centred one. Choose the extent in output pixels, scale it with the render scale, keep the edge antialiased, then colour and composite the result so it can be timed independently of the shape.
- **Matting.** Recover fractional coverage with a trimap: definite foreground, definite background and an uncertain band. Check the result for spill, holes and fine strands over alternate backgrounds, not over the one it was pulled from.
- **Clean-up.** Choose opening (erode then dilate) when unwanted foreground specks are the problem and closing (dilate then erode) when narrow background gaps are, and size the structuring element to the smallest feature you must keep; the wrong order or size erases real detail.
- **Thickening.** Thicken selected structure under a stated neighbourhood or topology rule, not every pixel, so strokes grow where you mean them to.
- **Neighbourhood matches.** To find a specified foreground and background neighbourhood (a corner, an endpoint, a gap), match it with its orientation and scale accounted for; a pattern defined at one orientation misses its rotations.

## Connected regions, contours and holes

- **Components.** Label connected regions with an explicit connectivity (4 or 8), then measure and select the meaningful ones, and inspect merges, fragmentation and holes. `layout_audit.py ... --image` uses 8-connectivity after merging ink within `--merge` pixels, so letters become words; change that distance when words fuse or split.
- **Holes.** Fill enclosed holes only by a deliberate connectivity and boundary rule, and protect holes that carry meaning (a letter counter, a ring, a window in a material). `optical_balance.py spaces` shows enclosed counters, which filling would destroy.
- **Contours.** Extract ordered contours and their hierarchy from a region mask keeping orientation, holes (as inner contours with the opposite winding) and a simplification tolerance set well under half the thinnest feature, then check the traced path against the source with a diff. `svg_path_inventory.py` and `svg_path_morph.py compat` read the winding and subpath roles the trace should produce.
- **Thin forms.** For a centreline or skeleton see the vector construction reference.

## Edges, gradients and smoothing

- **Smoothing.** Suppress high-frequency noise with Gaussian smoothing, choosing the scale against the detail the image must keep; the blur sigma sets what counts as detail, and `review_sheets.py thumbs --blur 0.02` shows what survives it.
- **Gradients.** Sobel gradients give magnitude and orientation at the scale of the image you feed them; interpret them at the intended scale, and downscale to the delivery size first so noise the viewer will not see is not counted. `layout_audit.py edges --target 320x180` does that for the edge-density check (magnitude only).
- **Canny.** When thin, connected contours are needed, use Canny's stages (smoothing, gradient, non-maximum suppression, linked thresholds) and choose the scale and the two thresholds for the feature you are locating; a gradient magnitude map is not a contour.
- **Laplacian.** A Laplacian or smoothed Laplacian marks intensity transitions at a chosen scale; its response is a derivative, not a completed contour, and needs thresholding and linking before it is an outline.
- **Lines and curves.** To detect parameterised lines or curves (grid lines, rules, alignment in a raster composition) with a Hough transform, choose the representation and the support threshold for the actual geometry, and verify the lines against the picture.

## Compositing and edge colour

- **Over, with coverage.** Compose foreground over background with fractional alpha, converting correctly between associated (premultiplied) and unassociated colour and keeping the output alpha convention. For foreground F, background B and alphas a_f, a_b: out alpha = a_f + a_b (1 - a_f); with unassociated colours C_f and C_b and premultiplied colours P = C a, the associated output is P_f + P_b (1 - a_f) and the unassociated output is (C_f a_f + C_b a_b (1 - a_f)) / out alpha. Keep RGB and coverage matched through colour operations, filtering and temporal sampling, and handle zero coverage and extended-range or emissive values on purpose (premultiplied inequalities do not hold for them).
- **Edge colour bleed.** Before a blur, defocus or transform draws in the colour of the transparent border, extend plausible foreground edge colour outward, keeping coverage separate and choosing an extension that suits the edge and the filter footprint; check moving edges after the downstream operation. Extending RGB is not dilating the alpha.
- **Display.** `scene_render.py` composites in 8-bit sRGB with source-over on an opaque canvas, which is right for preview but not for premultiplied, linear-light or HDR pipelines.

## Transforms and compression

- **Affine and projective transforms.** Construct them from the right correspondences or geometry, use inverse sampling so every output pixel is defined, and inspect the warped boundary and the resulting scale. A transform built from three points cannot reproduce perspective.
- **Compression artefacts.** Remove block, ringing or mosquito artefacts before a later operation magnifies them, and tell compression structure (a regular 8 by 8 grid, halos beside edges) from real edges and texture; deblocking that eats real edges is worse than the blocks. Compare with `review_sheets.py diff` to see which pixels changed.

## Effects that must not damage the focus

Protect expression, action contacts and identity gaps from effects: control emission, density, masking or compositing adjustments in space and in time, and inspect the final moving composite, not the effect layer alone. A quick test is to diff the frame with and without the effect and look at the changed region over faces, text and contact points (`review_sheets.py diff` and its overlay).

## Pattern, plates and transforms of structure

- **Plate offsets.** Separate colour plates, hatching or related layers and offset them in a controlled relation to depth, motion or print character, protecting small faces, text and diagnostic gaps from destructive separation.
- **Halftone.** Represent tone or material through a controlled halftone integrated with the depicted world, with line or hatch layers controlled independently. Set the dot pitch against the delivered pixel size (a pitch near the pixel grid aliases), keep the screen attached to the surface so it does not swim, and check it at delivered scale and in motion.
- **Walsh-Hadamard coefficients.** When structure is analysed or synthesised in a Walsh-Hadamard basis, remember the size must be a power of two, state the coefficient ordering (natural, sequency or dyadic) and reconstruct after changing coefficients to confirm what the edit did. It suits ordered patterns and blocky structure, not arbitrary images.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Fringe or dark halo at an edge | colour not extended or wrong alpha convention | extend edge colour; check the convention |
| Counters filled | holes filled by a blanket rule | protect meaningful holes |
| Letters merge or split in region finding | wrong merge distance | tune `--merge`; check connectivity |
| Outline too thick at small sizes | extent not scaled with the render | set the extent in output pixels |
| Trace loses a thin feature | tolerance too large | set it under half the thinnest feature |
| Effect lands on the face | unmasked in time or space | mask, then diff with and without |

## Completion checks

- [ ] Each operation's parameters (extent, connectivity, scale, thresholds) are stated and sized for the delivered output.
- [ ] The result was diffed against its input and viewed enlarged on a light and a dark background.
- [ ] Meaningful holes, thin features and protected regions survived.
- [ ] The alpha convention is consistent from the first composite to the delivered file.
