# Edges, Lines and Stylised Cues

> **Load when:** deciding what each boundary in the image does; losing or finding edges; designing outlines, line weight, broken or painterly contours, rims, hatching, halftone, print offsets, brush shadows or stamped highlights; choosing where a stylised cue lives (geometry, shader, light, effect or compositing); or keeping lines and marks stable in motion.

## Contents

Classify every boundary by its job; lose and find edges on purpose; outlines that belong to the surface and light; broken and painterly contours; protect what must stay readable; choose where each stylised cue lives; lines in motion; failure signatures; completion checks.

## Classify every boundary by its job

A boundary is not neutral: the eye assigns it to the nearer or figural region, and its contrast steers attention. Before styling edges, trace the strong boundaries of a frame (or render an edge-only pass) and colour-code each by what it communicates:

| Job | Typical treatment |
|---|---|
| silhouette | stable, clearest where identity and action live |
| turning form | soft or drawn, following light |
| contact | strengthened at feet, hands, props and intersections (contact shadow, occlusion, converging lines) |
| material change | built from the join's thickness, bevel and seam, not only colour |
| depth | contrast and sharpness falling with distance and haze |
| graphic action | deliberate, scoped, often temporary |

Then set a hierarchy: hero (clearest or most distinctive, around faces, hands, text and story objects), structural (stable silhouette, contact and material edges), support (softer, thinner, intermittent), ambient (lost into atmosphere or texture) and exceptional (a deliberate rupture for a beat). Remove strong boundaries that repeat information or compete without adding any; dense similar contours crowd one another and hurt recognition. Fix figure-ground, contact and hierarchy before adding brush character: those are structural edge failures, the rest is finish.

**Measure where the edge budget goes.** Run `scripts/quality_diagnosis.py edge-budget --image frame.png --focus x,y,w,h [--focus ...] [--mask focus.png] [--block 32] --overlay edges.png`. It compares the share of edge and fine-detail energy inside the focal region with the region's share of the frame (`concentration`) and lists the blocks outside it that are as busy as the focus. A concentration below 1 means the support areas are louder than the subject: quiet them before sharpening the subject. Budget a converged frame; the report warns `noise-counts-as-detail` above 2 levels of noise. On a test frame the wooden torus held 7.1% of the edge energy in 6.9% of the area (concentration 1.02), and 59 blocks of checker floor and noisy shader ball were as busy as it: the floor needed quieting, not the torus sharpening. `scripts/material_cue_lab.py views` writes an `edge-strength` view and a `fine-detail` view that show where high-frequency transitions cluster, and a `squint` view that blurs them away so the masses can be compared without them.

Edge detection on its own finds transitions, not contours: a Laplacian or Laplacian-of-Gaussian response at a chosen scale marks where intensity changes, and its zero crossings must still be linked and judged before they become lines. Generated outline passes need the same hierarchy as drawn ones.

## Lose and find edges on purpose

Let selected contours merge into neighbouring values, atmosphere or painterly marks, and keep the edges and internal groups that hold focus and identity. For every lost edge, state what preserves recognition while it is absent (value, colour, motion, context, texture or prior knowledge) and where it must return. Compare edge-present and edge-removed versions in context and in motion; muddy form means too many edges were lost or the values are too close. To correct, restore the lost edges nearest the focus and those that carry identity, or separate the values across them, one at a time, until the edge-removed version reads in motion. Lost and found edges can be animated through tracked light and shadow shapes rather than by drawing.

## Outlines that belong to the surface and light

A constant black border detaches drawn contours from lit forms. Derive outline colour, width or visibility from the surface beneath and from light and shadow (darker and thicker in shadow, thinner or absent in light, coloured by the surface), with local overrides for expressive exceptions. Test with a rotating light and changing views; a line that ignores the light is the failure.

**Line weight across distance.** Decide whether line weight follows physical size (thinner far away), screen size (constant), material or focal importance, then define how it responds to distance and level of detail. Test close and far views and camera moves with attachment intact: distant lines must not take over, thin features must not vanish. A line under about one delivered pixel shimmers as it crosses pixel phases; `scripts/supersample_proof.py phase --widths 0.5,1,2` shows which width, supersampling factor and filter keep a line's brightness stable as it moves. Where an edge or level-of-detail switch is triggered by a threshold (curvature, projected size, depth discontinuity), use separate switch-on and switch-off thresholds (hysteresis), persistent attachment or smoothing, and test camera and deformation paths that cross the threshold repeatedly, or the line will pop.

**Corners and transitions.** Choose corner treatment by angle, scale, inside or outside role and animation state; open or sharpen small inside corners when one universal radius clogs them. Classify each surface transition by breadth, compression, sharpness, pinch or blend: bevel width decides whether an edge catches a highlight, and a uniformly sharp model reads as CG while a uniformly soft one reads as rubber.

**Drawn detail instead of geometry.** Small details can become drawn surface information (lines, texture) when the viewing distance and the animation favour it. Keep the form-critical geometry and test the drawn version through movement, because drawn detail slides if it is not attached.

## Broken and painterly contours

Break a contour with gaps whose size, orientation, density and spacing come from a cause: brush direction, material clumps (fur gaps align to clumps), light, or plate registration in print. Keep enough aligned fragments for the eye to complete the contour. Random erosion reads as a filter and makes noisy halos. Test over motion: a broken contour whose gaps regenerate each frame will crawl.

Related treatments and their rules:

- **Painterly rim.** Shape and colour rim highlights as selective, irregular marks with shot control over extent and breakup; keep the primary mass readable and compare with the unaccented frame.
- **Brush-shaped shadow.** Give moving shadows a brush-like, light-responsive edge, with controls for how irregular it is in each world or shot, so the handmade look is not left on contours only. Where the shadow is small or fast, a plain soft or hard edge is cheaper and reads the same. Play it at speed: if the breakup crawls or flickers across a still surface, tie it to the surface or the light instead of the screen.
- **Stamped normals and reflections.** Attach oriented stamp data to the surface so normals or reflections respond in brush-shaped patches, scaled by camera distance and focal hierarchy. This builds painterly lighting, unlike a brush texture laid over the finished image. Test with a rotating light and a turntable: patches that slide over the surface mean the stamp data is not attached to it, and patches that pop as the camera moves mean the distance scaling jumps, so attach the data to the surface and blend between scales. Patches that read as noise at the delivery size are too small for their place in the focal hierarchy.
- **Hatching.** Drive hatch orientation from an authored flow direction on the surface and its density from lighting passes, then apply it in compositing; hatching that ignores form or light reads as a pattern on glass.
- **Halftone and print.** Represent tonal response by a halftone pattern integrated with the world, with lines and hatching controlled separately. Offset colour plates or hatch layers for depth, motion or print character, but protect small faces, text and diagnostic gaps from the separation.
- **Particles around the silhouette.** Place controllable particles or stamps around an object's visible boundary, with camera, depth and material-aware density, and an adjustment path downstream.
- **Selective simplification.** A Kuwahara-type or other painterly frequency-reduction filter on background and depth regions can simplify without blurring; compare shape preservation, depth and motion against the unfiltered frame, and choose the mechanism per scene rather than blurring everything.
- **Ink and wet media.** Ink and paint layers mix subtractively; plain additive compositing of overlapping marks gives the wrong colour, so use a pigment-like mixing operation where marks overlap. Bleeding wet ink is an evolving effect: drive it from a simulation or a controllable spread rather than a static edge texture when the spread itself is seen.
- **Inked shade.** Build shade from deliberate solid dark masses into tapered line groups whose width, spacing, length and direction suggest the turning form and material; keep irregular mark clusters for purposeful texture, and inspect both the tone at final size and the attachment frame to frame.
- **Ethereal volumetric characters.** Soften surface-normal structure away from expressive regions and add camera-dependent silhouette lines where hands or features would vanish; where overlapping volume data hides the intended form, project or cull it relative to the shot camera, then verify the features that remain and the camera limits.

## Protect what must stay readable

Faces, hands, eyes, text, identity gaps and contact points must be protected from grain, particles, hatching, breakup and offsets with spatial and temporal exclusion masks. Check the final moving composite, not the effect pass alone.

## Choose where each stylised cue lives

Assign each cue to the stage that keeps it coherent and controllable:

| Cue | Usual home | Why | Risk |
|---|---|---|---|
| silhouette exaggeration | modelling and rig | stable in every pass | restricts deformation |
| surface breakup | geometry, displacement or shader | follows the object and light | over-detail |
| painterly highlights | shader, light or compositing | needs light response and shot control | split ownership |
| graphic linework | geometry, effects and compositing | different line types need different data | temporal instability |
| paper and grain | shader or compositing with tracked attachment | unifies the image at screen scale | shower-door sliding |
| hatch shadows | flow maps, lighting passes and compositing | follows form and light | handoff complexity |
| limited palette | shader, light or look transform | central control | gamut and display surprises |
| edge simplification | modelling, light filters or compositing | keeps hierarchy | undercooked look |

Decide by attachment (does it follow the surface, the light or the screen?), view dependence, the data it needs (IDs, normals, depth, motion vectors, point positions) and who must control it. Place geometry-level decisions upstream when a downstream treatment cannot preserve them. Expose scale and intensity controls for every mark system, and give upstream departments a representative preview of the downstream treatment (see `style-frame-and-motion-proof.md`).

**Choosing a brush representation.** Projection patches give stable coverage that follows the surface but cannot break the contour; camera-facing cards break contours but need stable point identities or they crawl and pop; hand-authored curves rigged to the surface carry hero strokes and complex paths. Match the representation to the behaviour each stroke needs, keep identities persistent through deformation and occlusion, and decide how gaps are covered when new surface is revealed.

**Lines from live-action reference.** When frames are drawn or derived from live action, decide first which source facts survive and which are stylised; establish joints, silhouettes, contacts, occlusion ownership and key contours; use propagation only as assistance, key topology changes explicitly, and repair temporal chatter without sterilising the intended line character.

## Lines in motion

**Intended instability.** Boiling lines, misregistration and hand-drawn flicker add energy when their amplitude, cadence, spatial coherence and hierarchy are designed: background boil usually quieter than focal acting lines. The difference between style and error is pattern. `scripts/lookdev_lab.py shimmer --frames lines/ --region x,y,w,h` reports the fine-band frame-to-frame change and how often it reverses: a boil should sit at its intended level and rhythm in its intended regions; accidental sliding shows as steady change where nothing should move.

**Edge-only loop.** Render contours and ID boundaries without shading for the sequence and play it at speed: popping, swimming, tangencies and wrong boundary ownership show there first. Compare with normal and depth views to locate the cause.

**Compression.** Review edges after the intended codec, resolution and sharpening (`scripts/output_proof.py proof`): thin lines disappear, grain becomes blocks, broken edges close.

## Failure signatures

| Symptom | Likely cause | Correction | Check |
|---|---|---|---|
| cut-out character | uniform hard outline | lose edges selectively, integrate light and material | outline-off comparison |
| painterly filter look | random uniform breakup | tie gaps to brush, material and light | motion test |
| swimming lines | unstable screen or object mapping | anchors, reference positions or rig attachment | edge-only loop |
| noisy background | high-frequency edges everywhere | simplify by depth and importance | edge budget, squint view |
| floating object | weak contact edge | strengthen contact shadow and occlusion | contact close-up |
| line ignores light | fixed black contour | light-responsive colour and width | rotating light |
| fur becomes a halo | uniform rim, uniform clumps | vary gaps, reduce rim, keep the mass | turntable |
| edge pops in motion | threshold or level-of-detail switch | hysteresis, smoothing, tracked marks | camera and deformation pass |

## Completion checks

- [ ] Every strong boundary has a job and a level in the hierarchy; edge energy concentrates where attention should go.
- [ ] Lost edges have a stated substitute cue and a return point.
- [ ] Line colour, width and visibility respond to light and distance as designed, without popping at thresholds.
- [ ] Each stylised cue has a home, controls and a preview upstream.
- [ ] Faces, hands, text and contacts are protected in the final composite.
- [ ] Lines were watched in motion and after the delivery encode.
