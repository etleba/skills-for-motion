# Edge Language

> **Load when:** setting or diagnosing how boundaries behave: hard, soft, lost, broken, outlined or luminous edges; which region owns a boundary; how edges survive motion, blur, compositing, compression and scaling; how edge treatment changes with depth.

## Contents
- Classify boundaries by job
- Measure the edges
- Lost and found
- Ownership of a boundary
- Edges, depth and focus
- Line, breakup and misregistration
- Edges through time
- Delivery
- Failure signatures
- Completion checks

## Classify boundaries by job

The question is not whether to use outlines but **which edges appear, disappear, break, track form, respond to light or face the camera, and who controls them**. Classify each visible boundary by what it communicates (silhouette, turning form, contact, material, depth or graphic action) and give it clarity, continuity and contrast to match. Primary silhouette edges deserve different treatment from internal detail edges. Remove strong boundaries that compete without adding information, and define where edges may vanish into light or ground.

Make an **edge map**: trace the strong boundaries, colour-code them by type, strip the final colour and material, and check whether edge density follows the hierarchy. Mechanical forms, soft organic volumes, paper cut-outs, paint, glow, smoke and vector graphics imply different edge behaviour, and a material boundary specified only as a colour change looks painted on: give it thickness, bevel, seam, overlap, translucency and wear as the material requires.

## Measure the edges

`scripts/edge_figure_ground.py map IMAGE --focal REGION --output edges.png` finds edge ridges in CIE L* (gradient maxima across a local contrast floor, `--min-contrast`, 6 L* by default) and estimates each edge's width from its local contrast over its peak slope, correcting for the filter's own blur. For a Gaussian-blurred step the width is sigma times the square root of two pi, which is how the estimate was checked. Edges are classed **hard** (up to 0.15 percent of the short side, at least 1.5 px), **soft** (up to 1.2 percent, at least 4 px) or **diffuse** (a gradient wider than that: shading, glow or haze, not an outline); override with `--hard-px` and `--soft-px`. The report gives class fractions, the hard share of outline edges, edge density by grid cell and, with `--focal`, the ratio of focal to elsewhere. It warns when one treatment is more than 90 percent of the edges (a cut-out or a filter look) and when the focal region is quieter than the rest. The map is a diagnostic to read beside the image; it does not replace looking.

## Lost and found

Decide where a boundary disappears and reappears, and what carries recognition across the loss: value, motion, context, colour, texture or prior knowledge. Lose selected contours into neighbouring values or painterly marks while keeping the edges and internal groups that focus and identity need, and compare edge-present and edge-removed variants in context, with the outline and with the rim off. Muddy form usually means too many lost edges on a weak value structure; a cut-out character means one uniform hard outline.

`scripts/edge_figure_ground.py lost-found IMAGE --mode background --output overlay.png` (or `--mask mask.png`) walks the outline of the subject and measures the CIE76 colour difference across it, between the local means inside and outside within `--band` of the short side. Runs below `--lost-delta` (6) are lost; the report lists the longest, the lost fraction, the value-only lost fraction, how much of the outline has the figure lighter or darker than its ground, and the variation of contrast and edge width along the outline. It warns for a uniform outline (nothing lost, same contrast and width everywhere), a mostly lost outline, and a boundary carried by hue with almost no value difference (check it in greyscale and under colour-vision simulation). An outline lost into its ground is a fault only when value, motion or context fail to carry the recognition.

## Ownership of a boundary

When figure and ground exchange roles (through masks, letters or negative space), decide which region owns each boundary and check it at the transition midpoint, where ownership is most likely to be ambiguous by accident. Measure the outline at the midpoint frame with `lost-found`: a high share of the outline with no value or colour difference, or polarity that flips along it, signals ambiguity. Where two forms touch or align through motion, decide whether it is an intended connection, a clear depth overlap or an ambiguous contact (`silhouette-hierarchy.md`, tangency audit), and change pose, camera, separation or contour where ownership is unclear.

## Edges, depth and focus

- **Atmospheric ladder.** Set edge contrast and softness by depth tier and test against haze, volumetrics and the colour grade. Keep focal and landmark exceptions that are justified, and compare all depth layers after grading, since a grade can flatten the ladder.
- **Focus.** Let focus follow narrative priority and keep readable transition zones. A very narrow focus can create edge glitter or hide text and action.
- **Contact edges.** Strengthen contact shadow, occlusion or converging lines at feet, hands, props and intersections; remove them where floating or magical separation is intended.
- **Protect important regions.** Define edge exclusion masks around faces, hands, text, identity gaps and contact points so grain, particles, hatching and breakup do not destroy them.

## Line, breakup and misregistration

- **Broken edges.** Define gap size, orientation, density and relation to light and material, and avoid random erosion. Align the gaps to something real: fur gaps to clumps, paint breaks to brush direction, print offsets to colour plates. Keep enough aligned fragments for the eye to continue the contour, and test over motion.
- **Light-responsive lines.** Let line colour, width or visibility respond to light and the underlying surface, not one uniform black stroke.
- **Line ownership.** Attach lines to rigs, reference surfaces, curves or tracked features, and separate acting lines from form-description lines. Define whether line width stays constant on screen, scales with depth, follows focal importance or varies by material, and test it through camera moves and level-of-detail changes. Marks that need a consistent perceived size need camera-aware or screen-space control with temporal anchors.
- **Boil.** For intentional hand-drawn instability, set the cadence, amplitude, coherence and hierarchy; background boil is usually subtler than focal acting lines unless the story says otherwise.
- **Misregistration.** Offset colour plates or hatch layers by a controlled amount, and make sure the offset does not destroy small faces or type.
- **Painterly rims.** Use irregular rim shapes where physically uniform highlights would look like a filter.
- **Collage.** Decide the edge, depth, scale, texture, crop, colour and transition rules for each pair of pasted elements as either compatible or deliberately opposed, with a reason for the juxtaposition. Unrelated media pasted together without a rule is the failure.

## Edges through time

Render contours and ID boundaries without shading and watch them: popping, swimming, tangencies and hierarchy changes show up here. `scripts/edge_figure_ground.py temporal frames/ --tolerance 1.5 --compensate` measures, between frames, the share of strong edges that persist within the tolerance after removing the global shift by phase correlation, and the median displacement. Persistence below `--min-persistence` (0.6) warns of popping; displacement above the tolerance warns of swimming. Declare an intentional boil with `--expect-boil PX` so the limit becomes 1.5 times that amplitude, and give `--focal` to check that background edges do not move more than the focal ones. Procedural edge noise must be temporally coherent, and identity-defining contours must be protected through transformations. Edges can reveal, erode, smear, sharpen or dissolve, but the cause should be understandable.

## Delivery

Inspect native pixels after antialiasing, compression, colour transform and transparency, and look for halos and fringes on high-contrast backgrounds. When thin lines or fine edge texture must survive, test them, and do not use blur to hide poor geometry or mattes.

- **Supersampling.** Render at a higher spatial sampling scale, scale every spatial quantity consistently (line widths, offsets, noise scales), then filter down to the delivered size. Compare candidate filters and scales at the actual display size on thin features, high-contrast edges, transparency and moving subpixel phases.
- **Stress tests.** `scripts/styleframe_stress.py raster IMAGE --region line=REGION@1 --scales 1,0.5,0.25 --jpeg 0,30 --sharpen` (`@1` sets the smallest feature to keep at 1 pixel, for a thin line) shows where fine edges fail under reduction, compression and sharpening, and `scripts/exploration_matrix.py wedge --param unsharp` or `--param scale` renders a labelled sweep. Fine edge texture that collapses at delivery should move to a coarser scale or be simplified, not boosted.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Cut-out character | one uniform hard outline | soften or lose selected regions; integrate light and material |
| Muddy form | too many lost edges, weak value | restore structural and form edges |
| Painterly filter look | random uniform breakup | tie gaps to brush, material and light |
| Swimming lines | unstable screen or object mapping | anchors, reference space or rig attachment |
| Noisy background | too many high-frequency edges | simplify and soften by depth and importance |
| Floating object | weak contact edge | strengthen contact shadow or occlusion |
| Edge pops in motion | threshold or LOD instability | hysteresis, smoothing, tracked marks |
| Comp destroys the design | grade, sharpening or bloom changes contrast | check final-output edges against the master |

## Completion checks

- [ ] Edge roles follow hierarchy, depth and material.
- [ ] Lost edges are supported by value or context, and ownership is clear at transition midpoints.
- [ ] Temporal edge behaviour is coherent, or the boil is declared with its amplitude.
- [ ] Faces, hands, text and identity gaps are protected from breakup.
- [ ] Edges were inspected at delivered pixels after compression and scaling.
