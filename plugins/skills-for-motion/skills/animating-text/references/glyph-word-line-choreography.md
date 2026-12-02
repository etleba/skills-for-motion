# Glyph, Word and Line Choreography

> **Load when:** choosing animation units, moving or deforming glyphs, coordinating words/lines, managing optical spacing through motion, or making type participate in masks, depth, paths, imagery or transitions.

## Start from the largest meaningful unit

Read the actual copy and name the relation the motion must carry. Compare phrase, word, shaped cluster and glyph-level treatment before committing to the smallest unit.

1. Block the phrase or line so its reading order and dominant relation work. When the starting point is a still, annotate it first with the path of each moving element, what persists, what is revealed or masked and where attention passes on, then block each as its own layer, so a composition that works only when settled shows up before animation.
2. Split to words only where emphasis, syntax or spatial handoff benefits.
3. Split to shaped clusters or glyph geometry only where local articulation adds useful form or rhythm.
4. Reassemble the whole phrase at speed and remove articulation that fragments the reading. When units are parented (glyphs in a word, words in a line, a line in a block), carry the shared move on the parent and the local articulation on the children, set each pivot on purpose, test by moving only the parent and then only one child, and check the pivots again after any reparenting or reflow.

A word-by-word or glyph-by-glyph treatment is not automatically more kinetic. Small units increase timing, spacing and recognition risk. The largest unit that communicates the intended relation is the default starting point.

## Distinguish text units from shaped visual units

Do not equate Unicode code points with glyphs. Shape the required language, script and direction before deciding what can move independently. Joining scripts, combining marks, conjuncts, ligatures, reordered marks and emoji sequences can make several code points one visual unit or one source character several glyphs.

If the renderer or pipeline cannot expose trustworthy shaped clusters, keep the phrase or larger unit intact rather than inventing a character split. `../scripts/type_motion_lab.py --mode clusters --text "the exact copy"` provides only an approximate grouping diagnostic (without `--text` it returns an empty list with status PASS); it is not a shaping engine or Unicode grapheme implementation.

## Protect the glyph features that carry identity

For morphing, rotation, warping or outline deformation, first identify which features distinguish the actual letters: counters, apertures, stems, joins, terminals, bowls, crossbars, diagonals and characteristic proportions. For a squash or stretch (impact, pressure, release), anchor the deformation at the contact point or baseline, decide what stays constant (the shape's apparent area, its stroke weight, or deliberately neither when mass is meant to change), scale the complementary direction to match through the whole move, and check the extremes for stems that thicken or counters that close.

Create explicit correspondences only where the source and destination forms have a useful structural relationship. Inspect intermediate outlines, not only endpoints. Watch for closed counters, inverted winding, unwanted inflections, flat spots, self-intersections and landmarks that migrate into another letter.

If continuous correspondence produces an unusable intermediate, redesign the point/part mapping, stage the topology change, use a mask or cut, or match through a shared form instead. Continuous interpolation is a technique, not a requirement.

At curve joins, decide whether the intended result is a corner, tangent-continuous join or smoother curvature transition. Inspect outline alternation, curvature combs or reflection movement where useful, and remove accidental flats or inflections rather than adding points indiscriminately. Mark where the outline should change from convex to concave and where it should not, remove inflections that appear by accident and restore ones that are missing, and compare related letters so their curvature rhythm matches. Lower continuity is valid when it is the intended letter character. Set corners by role and size, not with one radius: treat outside corners, inside corners and acute angles differently, round or sharpen each on purpose, and open small inside corners that a uniform radius would clog; compare at the delivered size and through the move.

For custom lettering or scale-specific symbols, build from the actual host/font template and the masters needed by the requested weights or sizes, then inspect interpolated or exported instances against neighbouring glyph metrics. For a symbol made of a recognisable base plus a state modifier, keep the base contour intact and balance the modifier's position, overlap, gap and apparent weight against it at each size shown. Compare round, pointed, open and asymmetric forms at the delivered size against shared bounds and keylines and a set of reference shapes spanning filled, open, round, pointed and asymmetric forms: correct apparent size first, then weight, then optical position, and check each member against every reference in each supported state. For a custom family, also show the members unlabelled in shuffled order and ask several people which looks too big, heavy, sharp or off the line; fix the outliers that repeat, then recheck the whole set, and include mirrored or rotated states if the motion shows them. Preserve a recoverable text source when converting live type to geometry.

## Control apparent spacing through every state

Tracking values and advance widths do not describe every visible gap once letters scale, rotate, blur, change depth, change width or move along a curve. Inspect the negative-space shapes between neighbouring forms throughout the transition.

- correct collisions before they become tangencies;
- correct holes that split a word into false groups;
- keep sidebearings and counters visually related where the design depends on rhythm;
- inspect punctuation and narrow/wide letters, not only regular capitals;
- retest light-on-dark and dark-on-light states when edge spread changes apparent weight, comparing weight, counter openness and edge spread in both, and make a separately adjusted reverse form when inversion changes the read.

Use measured glyph or word boxes when available. `../scripts/type_box_audit.py` can prove geometric containment, but it cannot judge optical spacing.

## Make type part of the spatial construction

Typography can own a boundary instead of sitting on top of it. Use letterforms or text blocks as masks, apertures, depth planes, image frames, camera passages, transition edges or negative-space structures when that relationship serves the message. To build one, take the mask from the shaped outlines of the actual font at the delivered size and keep it as vector for as long as the host allows, then decide what moves: the image inside a fixed mask, the mask over a fixed image, or both. A heavier weight, looser spacing and a larger size are the first parameters for type that must act as a window, because thin strokes and small counters fill with image detail. It has failed when counters close, thin strokes vanish, busy image detail makes the shape read as a blob and not the word, or the edge shimmers in motion; correct it with heavier or more open letters, a calmer image behind the thin parts, or a softer move. Cover the image and play the move at the delivered size: the word must still read from the mask alone, and if it cannot, use the overlay relation below instead.

Choose the type-image relationship deliberately:

- **overlay:** type and image remain visually separable; protect contrast and reading order;
- **embedding:** type belongs to a surface or world; preserve perspective, lighting, material attachment and scale;
- **interlock:** type and image share boundaries or occlusion; make figure-ground ownership readable at intermediate states;
- **transformation:** one becomes the other; define the contour, hole, landmark or material relationship that carries continuity.

When the camera passes through or behind type, inspect the screen-space word shape, focus, crop and boundary at actual viewing size. If depth, blur or occlusion removes essential language before the planned recovery point, change staging rather than relying on the endpoint. Put the focus on the word the viewer has to read and sweep it through the neighbouring depths: if essential words, edges or counters vanish or shimmer in between, widen the in-focus range or move the focus so it follows the reading, then check again at the delivered size.

Physical, projected or fabricated type needs the same check from real or representative viewing positions. Before fabricating, make a sample in the actual material, scale and process (cut, printed, built or projected) and light it as it will be lit, because thin joins, small counters and tight gaps tend to fail first; adjust the artwork to the process instead of expecting the process to match the file. Surface warp, ambient light, focus, line weight and scale can change which features survive. For type fitted to a plane in the picture, derive the transform from the surface's known corner points and not by eye, sample the source through it so no gaps open, and check the warped edges and the thinnest strokes at the delivered size.

## Choreograph paths and handoffs

A path is both geometry and reading order. Keep path shape separate from progress along it. Inspect tangent rotation, curvature, spacing and word orientation through the whole path, especially at tight bends and entry/exit edges. To reveal a word by drawing it along a stroke path, use the centreline of each stroke (from a single-line source or built by hand) and reveal along it by start and end offsets, so the drawn length is what grows; keep the filled glyph as the settled state and check that the join between the drawn stroke and the filled letter does not jump. If a centreline has to be derived from a filled glyph, expect spurious branches at serifs, joins and terminals: inspect it, prune it to one route per stroke, and compare the reveal with the real letter at the delivered size.

Prefer a phrase on one shaped path when the words belong to one continuous reading unit. Per-word offsets are appropriate only when the spacing is authored from measured layout or a deliberate rhythmic construction; arbitrary percentage stepping is not typography. Write a repeated rhythm as an ordered list of relative sizes and gaps, not literal positions, so it carries to other lines, languages and formats; vary it by leaving a step out, reversing the order or scaling the whole list, and check that the phrase still reads in order.

At handoffs, decide what preserves continuity: baseline, position, silhouette, counter, colour/value, material, mask edge or another explicit relationship. Do not preserve every property at once. A readable cut can be stronger than a morph whose only virtue is continuity. When the handoff or reveal is an animated mask or clip, state its coordinate space (glyph, word, line or frame), whether its edge is hard or feathered and how far it travels so the last glyph is fully uncovered, then inspect the middle frames for clipped ascenders and descenders, half-covered glyphs that read as another letter and fringes in the delivered alpha.

For repeated words or panels, use meaningful order, grouping and origin. Cap long staggers so the last item does not arrive after the phrase has stopped functioning as one event. For equal panels shown together, rank which reads first and enter them in that order or from one origin, say which move together and which independently, bring them to one resolved state, and reset them in an order that does not make the viewer scan again; tie any audio to the panel it belongs to. When a word is cloned to show multiplication or distribution, keep every copy traceable to the source (one origin, an ordered path out) and resolve the copies into an end state the phrase needs, such as a line, grid or pattern, instead of a scatter that stops arbitrarily.

## Use image operations only when they solve a type problem

Raster masks, dilation/erosion, connected regions, contours, edge finding, displacement, trails, supersampling or sharpening can support kinetic type, especially when text is treated as image or material. They are conditional production operations, not the default way to design lettering. No script here performs them: run them in the project's image tool and record that in the project's notes.

Apply them from the typographic failure:

- recover or clean an alpha mask without filling intentional counters (to recover one from a raster whose background differs by brightness or colour, select the region, set a threshold or ramp, keep the source and inspect fine and soft edges against light and dark backgrounds, or use an existing alpha or vector source where it keeps the artwork better; remove specks with an opening and close narrow gaps with a closing, sized below the thinnest stroke and ordered by which defect dominates; fill a hole only by a stated connectivity rule, telling it from a counter by its place and size in the known glyph);
- build an outline while preserving holes and inside/outside relationships (dilate or erode the alpha mask and subtract one result from the other, choosing an inner, outer or centred band, then colour and composite it; thicken along a stated neighbourhood rule and not every pixel, so counters stay open and neighbouring letters do not fuse; to get paths, trace the mask's ordered contours with holes and orientation kept, and simplify only to a tolerance below the thinnest feature);
- extend edge RGB before blur or transformation without changing coverage;
- supersample and downfilter thin or high-contrast type when native sampling is unstable;
- use displacement or trails only while the required word landmarks and identities remain recoverable; the same holds for colour-plate splits, hatching and halftone fills: keep the plate offset smaller than the gaps and counters of the smallest type on screen, tie its size and direction to the move and not to constant jitter, keep the pattern pitch fine enough that the thinnest stroke and the smallest counter are still drawn, and compare with the merged, unpatterned version at the delivered size.

Inspect the actual delivered frames after downstream filtering or compression. A mathematically clean mask can still make the word worse. Check a raster word by counting its connected regions under a stated connectivity: the count should match the letter parts expected, dots and accents included (fewer means letters have merged, more means strokes broke or specks remain). Find edges with a smoothing scale smaller than the thinnest stroke and a threshold that keeps hairline joins but not noise, and lay the found edge over the glyph at the delivered size to confirm that it follows the stroke.

## Diagnose choreography failures

| Symptom | Inspect | Repair |
| --- | --- | --- |
| phrase reads as isolated letters | animation unit and stagger | move up to word/phrase units or shorten local articulation |
| morph becomes another letter | distinguishing landmarks and correspondence | remap, stage, mask or cut |
| word develops gaps/collisions | visible inter-letter spaces at intermediate states | correct spacing/path, not only endpoint tracking |
| path text tumbles or bunches | tangents, curvature and measured placement | reduce rotation/curvature or use a continuous phrase path |
| type and image fight for ownership | overlay/embed/interlock/transform role | choose one relation and restore its separation/depth/material rules |
| beautiful endpoint, broken transition | midpoint topology, occlusion or figure-ground | redesign the handoff and review the entire range |

## Completion

Choreography is resolved when the chosen unit follows the syntax and intended relation; shaped clusters are not falsely split; glyph identity features survive or hand off deliberately; apparent spacing remains coherent through the difficult states; spatial/type-image ownership is clear; and the viewer can recover the required phrase after transformation.

For language shaping and localisation, use `localisation-script-and-accessibility.md`. For exposure and recognition windows, use `temporal-reading-and-cue-timing.md`. For actual font geometry and axes, use `message-hierarchy-and-motion-ready-type.md` or `variable-responsive-type-motion.md` according to the decision.
