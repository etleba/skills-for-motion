# Correspondence, Morph and Transformation

> **Load when:** you are morphing one mark or state into another, substituting symbols, revealing one through another, moving a shared element between containers, building a hand-made transformation, constraining a generated one, or deforming a mark with squash and stretch.

A morph is a claim that two shapes are the same thing changing. Make the claim only when it is true, and build it from actual geometry: parts, contours, landmarks and counters, not vertex order.

## 1. Choose the relation first

Pick the transformation by what it preserves or changes:

| Relation kept | Transformation |
|---|---|
| the shape | a morph |
| the position | a slide |
| colour or value | a fade |
| the identity of an object across containers | a shared-element transition |
| nothing | a cut, a substitution or a reveal |
| a point of view | a camera passage |

If the two marks are not one entity changing state, a cut, reveal or substitution is clearer than a smooth interpolation that is merely possible. Ornamental transitions that preserve no relation only add time. Derive the transformation from the relationship inside the symbol where there is one.

## 2. Components first

`scripts/topology_correspondence.py --svg-source A.svg --svg-target B.svg` (or two component lists in JSON, as `svg_mark_inspect.py --features-out` writes them; see `assets/topology-correspondence.schema.json`) matches the connected components of the two marks. Each component carries area, centroid, perimeter and a count of counters. The tool solves the best one-to-one assignment over all components at once (Hungarian algorithm), so one early greedy choice cannot spoil the rest.

Cost is a weighted sum of size (square root of area share), position, shape (compactness) and counter difference (`weights` in the JSON). Leaving a component unmatched costs `unmatched_cost` (default 0.8); a pair costing more than `high_cost` is flagged. The report gives:

- `pairs`, with the cost terms, and `pinned` for pairs you fixed by hand (`pins`) such as a dot to a dot;
- `unmatched_source` and `unmatched_target` (counts) and their ids, with a staging suggestion: a source part with no partner shrinks into its nearest matched part (a merge), a target part with no partner grows from its nearest matched part (a split). Do not leave these to interpolation. They are designed stages;
- `counter_change` on a pair whose counter counts differ: open or close a counter on purpose;
- `topology_change`.

## 3. Contours and landmarks

`scripts/path_correspondence.py INPUT.json --aligned-out aligned.json` solves one contour pair. A contour is explicit points, an SVG path string, or a drawable in an SVG (`{"svg": "a.svg", "id": "ring", "contour": "outer"}`). It detects corners (turning angle at least `corner_angle`, default 30 degrees), matches the corners that should correspond, allocates samples between matched corners in proportion to both arc lengths so each landmark lands on the same index, and for closed contours fixes the winding before it solves the cyclic start. With no corners it aligns by arc length over every start and both directions. Equal vertex counts do not make a correspondence.

It then interpolates at a quarter, half and three quarters and reports self-intersections (`self-intersection` fails) and the smallest area against expectation (`area-collapse` warns below half): that is where a counter shuts or a limb pinches. A corner on one contour and none on the other (`corner-count`) means the corner slides along the curve; accept it or add a landmark. Closure mismatch (one open, one closed) fails.

## 4. Build the morph

`scripts/mark_motion_builder.py morph --from-svg A.svg --to-svg B.svg --output morph.svg --points 96 --duration 0.7 --hold-start 0.1 --hold-end 0.2 --frames-dir frames --fps 30 --size 256`

The builder matches components, solves each outer contour and each counter pair, and writes SVG whose base `d` is the target (settled first) with SMIL animating from the source. Counters pair by nearest centroid; a counter with no partner closes to, or opens from, its own centroid. Fills interpolate when both are solid; a gradient is averaged while it is not the settled paint, and the target's own gradient is written at the end. It also reports a continuity figure (the smallest silhouette overlap between 24 adjacent steps) and whether the last step matches the target silhouette. Contours are resampled to polylines, so choose `--points` for the size: more points follow curves better and weigh more.

For an explicit polygon pair the point-list form works: `morph --from-points "0,0;10,0;10,10;0,10" --to-points "5,0;10,10;0,10" --output poly.svg`.

Look at the frames (`--frames-dir`), at the real size and speed, and in reverse if the change is reversible. A low correspondence error can still be a strange morph. Provide a simpler reduced version when large deformation is unnecessary for understanding. Blur and masks do not repair an incoherent mapping; use them only where they support the logic.

## 5. What must survive the middle

- **Counters, joins, terminals and gaps.** For letter and symbol shapes, map the features that distinguish them and keep or hand them off deliberately through the morph. When an interpolated outline cannot remain useful, redesign the correspondence or use a cut or match.
- **Gaps between shapes.** Track apparent gaps through scale, rotation, depth, blur and metric changes; adjust spacing or paths at intermediate states so letters do not collide or open holes while the word keeps its rhythm.
- **Figure and ground.** When masks, letters or negative space swap roles, decide which region owns each boundary at the midpoint and avoid an accidental ambiguous frame.
- **Touching boundaries.** Where shapes touch or align during motion, tell intended connection and a clear depth overlap from ambiguous contact; change pose, camera, separation or contour where ownership is unclear.
- **Deformation range.** Set how far a mark may deform and still keep its critical masses, articulation gaps and motifs, and the time and path by which an exaggerated shape recovers. Check the extremes as silhouettes.

## 6. Squash and stretch

Deform relative to the force or travel direction and a contact anchor, and decide whether projected area, volume or an intentionally changing apparent mass is preserved. `mark_motion_builder.py transform --sequence anticipate,compress,turn,arrive,settle --rotation 12 --travel-x 30 --squash x --mark MARK.svg --output-svg sig.svg --output sig.json --duration 0.8` writes the signature track (`squash x` gives each stage a complementary pair so the area stays constant: stretch one way, narrow the other), pivots about the mark's optical centre and ends on the artwork's own state. Recompute complementary scales through the trajectory and localise the deformation where the whole mark should not move.

## 7. Shared elements

Move a shared element or container between states from actual source and destination geometry and content correspondence. Coordinate container, clipping and content through the midpoint, and decide interruption and return: what happens if the user reverses at the midpoint.

## 8. By hand, and by model

- **Hand-made.** Choose pose-first, sequential or a hybrid from the timing constraints and what the movement is discovering. In a pose-first pass, set the storytelling keys, the informative breakdowns and the spacing before the in-betweens; in a sequential pass, watch for accumulated drift in shape and timing; combine them where structured action needs evolving detail.
- **Generated.** Give a generated transformation explicit temporal structure: authored start, end and key states, spatial anchors where meaning or identity needs them, and role-specific references. State what is invariant and what may change, generate or interpolate between the anchors, inspect the real sequence for drift and discontinuity, and add, reposition or split anchors when one span cannot hold the required relation. Generated key states are the approved marks, not look-alikes.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| The middle twists | order-based point matching | match landmarks, fix windings |
| A counter vanishes mid-way | counter pairing missing | pair counters, close on purpose |
| A part pops in | unmatched component not staged | grow it from a partner |
| A morph between unrelated marks | interpolation possible, relation false | use a cut or reveal |
| Blur hides every problem | incoherent mapping | fix the correspondence |

## Completion checks

- [ ] The relation justifies a morph; otherwise another transformation was chosen.
- [ ] Components, landmarks and counters are matched explicitly, with stages for split and merge.
- [ ] Self-intersection and area checks pass; the midpoint and the reverse were viewed.
- [ ] The settled state is the target mark.
