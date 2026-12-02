# Layer Order, Masks and Mattes

> **Load when:** building a layered composite; animating a reveal or a mask; borrowing one layer's shape or brightness for another (a track matte); choosing blend modes; asking whether moving a layer or an operation earlier or later changes the result; mixing ink or paint layers; making a double exposure or a figure-contoured image; deciding between a translucent, blurred and opaque surface.

## Contents

- What a stack is
- The stack file
- Animated masks
- Mattes borrowed from other layers
- Blend modes and the space they run in
- Does the order matter
- Pigment, ink and light
- Figure contours and double exposure
- Decisions that arrive as layer questions
- Failure signatures and corrections
- Completion checks

## What a stack is

A composite is an ordered list of layers, each with a source, a placement, a coverage (alpha, mask, matte, opacity) and a way of combining with what is under it. Order is a creative decision and a mathematical one: normal blending of partial coverage is not commutative, so the same layers in another order are a different picture. Decide the order from what is in front of what in the story, set every other property from that, and test the order when it is in doubt (below).

## The stack file

`composite_effects_builder.py stack stack.json --out-dir comp/ --frames 1-24` composites a stack frame by frame. The file lists layers bottom first:

```json
{"canvas": [1920, 1080], "space": "linear", "background": {"colour": "#101010"},
 "layers": [
  {"name": "plate", "path": "plate_{frame:04d}.png"},
  {"name": "figure", "path": "figure_{frame:04d}.png", "alpha": "straight",
   "offset": [[1, [0, 0], "smooth"], [24, [40, -12]]], "opacity": [[1, 0], [12, 1]]},
  {"name": "texture", "path": "paper.png", "blend": "multiply",
   "mask": {"kind": "wipe", "angle": 0, "progress": [[1, 0, "smooth"], [24, 1]], "feather": 24},
   "matte": {"layer": "figure", "use": "alpha"}}]}
```

- A path containing `{frame}` is a numbered sequence (`time_offset` shifts it, `on_missing` is `error`, `hold` or `transparent`); any other path is read once and reused. Coordinates are continuous with pixel centres at integers. A canvas is optional: the first layer sets it.
- Offset, opacity, mask parameters and feather take either a constant or keyframes `[[frame, value(, ease)], ...]`, with ease `linear`, `smooth`, `ease-in`, `ease-out` or `hold` applied from that key to the next. Fractional offsets resample bilinearly; whole offsets move pixels exactly.
- `--save-masks` writes every evaluated mask per frame so the intermediate states can be inspected. `--bits 16` keeps precision for later grading; `--bits float` writes the associated linear result as `.npy`.
- `visible: false` keeps a layer available as a matte source without drawing it.
- The input contract is `assets/layer-render-manifest.schema.json`. The files that feed a stack are ordinary frames from any renderer (see the export reference for sequences with known alpha and timing).

## Animated masks

A mask is a coverage plane that moves. State four things before animating it, because each can fail separately:

1. **Coordinate space.** `"space": "canvas"` fixes the mask to the frame; `"layer"` carries it with the layer, so a mask on a moving layer follows it. Mixing the two up is the commonest reason a reveal slides off its subject.
2. **Shape.** `rect` (box `[x0, y0, x1, y1]`), `ellipse` (`centre`, `radii`), `wipe` (`angle`, `progress`, a directional edge that travels the canvas) or `image` (any image or numbered sequence, with a `channel`), each with `invert` and an `amount`.
3. **Edge behaviour.** The feather is the ramp width across the edge in pixels, at least one so an unfeathered edge is antialiased; a rectangle's corners are exact area coverage. A hard edge that moves slower than a pixel a frame shimmers as it crosses pixels; either feather it or move it faster.
4. **Relationship to content.** Say what the mask reveals or hides, and whether the content moves under it. A mask on a clip that scales needs the same scale on its edge.

Inspect rather than assume: write the masks, open the frames at the start, the middle and the end of the move, look at the alpha and the boundary in the delivered output (not only the layer's own preview), and look at the frame where the mask edge crosses the busiest area. To reveal along a drawn path (a signature, a stroke, a letter), the visible filled shape is rarely a stroke you can draw on: take its centreline (`mask_morphology.py skeleton --method medial --radius-out r.npy`), draw a stroke of the local radius along the first fraction of the path length for each frame, and feed that sequence as an `image` mask, with the start and end offsets and the traversal timing decided as keyframes.

## Mattes borrowed from other layers

`"matte": {"layer": "figure", "use": "alpha"}` multiplies a layer by another layer's coverage; `"use": "luma"` takes that layer's encoded luminance times its alpha, which is what most editors call a luma matte; `"invert": true` flips either. The source layer is evaluated where it is placed, with its own offset.

- Use a matte when one layer's shape must drive another's visibility (an image inside letters, a texture only on a figure) and the shape already exists as a layer; use a mask when the shape is simple geometry or comes from a file.
- Letterforms can be masks, depth planes, image frames or transition boundaries rather than only sitting over imagery: render the text as a layer, and use it as the matte or the `image` mask for the picture.
- When a layer that carries identities (an object-ID or material pass) is used as a matte or filtered, do not average or interpolate its values: an in-between value is the wrong ID. Resample such passes with nearest sampling, and keep identity-bearing attributes apart from smoothly varying ones.

## Blend modes and the space they run in

`normal`, `add`, `multiply`, `screen`, `overlay`, `darken`, `lighten` and `difference` follow the standard compositing formulas on straight colour, with the result built back into associated colour. `"space": "linear"` (default) runs them on light; `"encoded"` runs them on code values to reproduce a host that blends that way, and it also changes `normal`. The same multiply or screen looks different in the two; when a composite must match a host, test in the host's space, and when it must match physical light, stay linear. A mode is a look, not a fix: when a layer needs a mode to hide a seam, the seam is usually a matte or an edge-colour problem (see the matte reference).

## Does the order matter

Test it, do not assume. `composite_effects_builder.py stack stack.json --frames 12 --compare-order adjacent --sheet order.png` composites the same frame with each adjacent pair swapped; `--compare-order reverse` reverses the stack; `--compare-order "plate,b,a;b,plate,a"` tries named orders. The report gives the maximum and share of pixels that change (in 8-bit display codes) and warns `order-matters` above one code. The sheet shows the reference, one alternative and the amplified difference.

- Normal blending of partial coverage, masks and mattes, and any non-normal blend against a partly transparent backdrop do not commute. Add, screen and multiply over an opaque backdrop do commute with each other.
- The same question applies outside layers: transform then filter, filter then resample, resample then sharpen, grade then clip, retime then blur. Run both orders with the real tools, then compare with `quality_metrics.py diff --before a.png --after b.png`. Look for the dependent state (a mask that must be warped with its layer, a clip that destroys information a later step needs) and the irreversible boundary (clipping, quantisation, resampling to a smaller grid), and choose the order so information is kept as late as possible.

## Pigment, ink and light

Light adds; pigment subtracts. Layered ink or paint multiplies what is left after absorption, so yellow over blue goes green where additive RGB goes grey. Choose the mixing space for the medium:

- `stylise_treatments.py pigment --layers yellow.png blue.png --space km` composites with single-constant Kubelka-Munk mixing, right for opaque paint.
- `--space ink` multiplies transmittance, right for transparent inks and printed overprint.
- `--space rgb` is ordinary light, right for light.
- `--mix "#ffd400:0.5,#0033cc:0.5"` mixes solid colours and prints all three results with the largest channel difference, a quick way to see how wrong additive mixing would be. The KM model divides by zero reflectance, so black clips to a tiny floor; real pigments never reach it.

Interpolating a colour between two states is a related choice: inspect the intermediate hue, lightness and chroma of a transition, not only its endpoints, and compare the perceptual path with the light or pigment operation you actually mean (see the colour reference).

## Figure contours and double exposure

To lay imagery inside a recognisable figure: pull the figure's matte (matte reference), use it as the boundary, and decide which image has priority inside (a screen or lighten for light on dark, a multiply for ink on paper) and how much the figure is obscured. Test recognition over the real reveal: animate the mask's progress, write the masks, and find the frames where the figure first reads and where it stops reading. A figure that never reads (the inner image's detail and contrast break its silhouette), or reads before the reveal means it to, is the failure: change priority, opacity or the matte softness until that window is the intended length. Place collage rules deliberately: choose compatible or deliberately opposed edge, depth, scale, texture and crop rules and tie them to a reason for the juxtaposition.

## Decisions that arrive as layer questions

| Question | Rule |
|---|---|
| a surface in front of a changing backdrop (blur, tint, opacity) | blur the backdrop (`composite_effects_builder.py filter --mode blur`), set tint and opacity on the layer, then test the worst frames and overlapping states; provide an opaque version for hosts without transparency |
| transparency or blur makes text unreadable, or a user asks for solid surfaces | replace it with an opaque treatment and keep layer order and depth cues through the change (key the opacity to 1 over the transition) |
| an elevation overlay (a tint that grows with elevation) | build it as a layer whose opacity comes from a clamped, piecewise-interpolated elevation table; or give discrete surface roles when the target model calls for them |
| near and far clipping of depth-driven layers | set them from the visible range actually used, then inspect crossing geometry and depth precision; widening the range blindly costs precision |
| type and image relationship | choose overlay (a layer over), embedding (type behind a holdout matte), interlock (order swapped per region by a matte) or transformation (displace or warp, see the geometry reference), and keep the matching separation, perspective or material |
| which region owns a boundary while figure and ground trade places | write the masks and read the middle of the exchange, where ownership is ambiguous by accident; find touching boundaries (`mask_morphology.py components`) and change pose, camera, separation or contour where ownership is unclear |
| captions beside expressive type | keep captions a separate layer in their own region, so picture, caption and title are read as separate tasks |
| choosing a transition | choose by the relationship it keeps or changes (shape, position, colour or value, transformation, masking, camera passage, action, accumulation, type substitution, medium), then build it as a mask or a layer move |
| a layout built from cut-outs | flatten subject and environment into independently movable layers, move the subject along planned staging, and test contour mergers in context before refining |
| annotating a still for motion | list camera and subject paths, depth, persistence, reveals and attention transfers, then block it with separable layers so it works before it settles |
| a requested change | choose the smallest edit that does it (a region, a layer, a path, a timing parameter), keep surrounding decisions, re-render only the frames its dependencies touch, and compare the real result |

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| reveal slides off its subject | mask in canvas space on a moving layer | set `"space": "layer"` or key the mask with the move |
| reveal edge shimmers | hard edge crossing pixels slowly | feather it or move it faster |
| result differs after swapping two layers | partial coverage does not commute | decide the order from the picture, then test with `--compare-order` |
| overlap colour wrong in ink or paint | additive mixing of a subtractive medium | `pigment` with `km` or `ink` |
| ID or material pass edges bleed | averaged values | nearest sampling for identity data |
| matte layer shows through | the matte layer was left visible | `visible: false` |

## Completion checks

- [ ] Layer order was chosen from the picture and the doubtful pairs were tested for commutation.
- [ ] Every mask states its coordinate space, edge behaviour and content relationship, and its masks were written and viewed across the move.
- [ ] Blend mode and space match the target (light or host).
- [ ] Ink and paint layers used a subtractive mix.
- [ ] The composite was reviewed in motion at delivery size, not only as single frames.
