# Curves, corners and strokes

> **Load when:** a curve has a bump, a flat spot or a dent; nodes and handles need cleaning before animation; corners must keep their character across sizes and states; strokes must look the same in every renderer; line weight or line instability is an authored choice.

## Contents
- Nodes and handles
- Continuity at joins
- Flat spots and inflections
- Corners
- Strokes, caps and joins
- Line weight and authored instability
- Stop rules
- Failure signatures
- Completion checks

All four audits read a path from `--d "M0 0 ..."` or `--svg file.svg#id` (ancestor transforms applied) and print a JSON report; they locate suspects for you to look at on the shape at its delivered size.

## Nodes and handles

Keep only the endpoints and curve events a shape needs; extra points add local noise and make edits and morphs less predictable. More Bezier points do not mean more accuracy. For every segment: identify the endpoints and intended inflections, remove points that control no necessary event, align handles where tangency is required, check the curvature (below), inspect the silhouette at target size, and test neighbouring family members. Adjust only the controls that resolve the visible defect.

`python scripts/svg_curve_audit.py nodes --d "..." --tolerance 0.4` classifies every node (G0 corner, G1 tangent-continuous, G2 curvature-continuous), flags zero-length segments, and tries merging adjacent smooth segments by a least-squares refit of one cubic, reporting which merges stay within the tolerance (default 0.4 per cent of the path's diagonal) and returning `simplified_d`. Compare the shape and the editability of the result; do not reward a lower node count for itself, and keep corners the design wants.

## Continuity at joins

Continuity says what matches at a join: G0 position only, G1 position and tangent direction, G2 also curvature. Higher continuity gives smoother reflections and flow, but sharp graphic languages may rightly use G0 or G1, and a mathematically fair curve can still be the wrong design. Curve tension (how quickly a curve leaves, bends and resolves) is a separate quality: two G2 curves can differ in character and speed. Choose the intended relationship at each join, inspect a curvature comb, and keep deliberate lower-continuity corners. `python scripts/svg_curve_audit.py curvature --d "..." --comb-svg comb.svg --comb-scale 1` writes the comb as an overlay SVG (needs `--d`) and gives analytic curvature per segment.

## Flat spots and inflections

- **Flat spot**: a run where curvature stays near zero before a bend, found by highlight sweep, rapid outline alternation or curvature analysis. It reads as a stall in a contour or a moving reflection. Repair by moving the controlling points and redistributing handle lengths; stacking local nodes hides it. `curvature` reports near-straight runs, with curvature under 12 per cent of the median bend curvature (`--flat-ratio`) and lasting at least 4 per cent of the path length (`--min-flat-fraction`), that run into a tight bend.
- **Inflections**: mark every intended change from convex to concave. An unplanned inflection dents or destabilises a form; a missing one swells it. Give `--expect-inflections N` per subpath and compare; keep related forms' inflections aligned where a family rhythm matters, and let character-specific variation stand.

## Corners

Define corner treatment by angle, scale, inside or outside role and animation state, not by one radius: acute, right and shallow angles, external and internal corners, small-size simplification, and what the corner does while the shape deforms. Identical radii on different angles and sizes look unequal. A rounded family may still need sharp or open internal corners, because a universal radius clogs small inside corners.

`python scripts/svg_curve_audit.py corners --d "..." --radius 12` lists each corner with its interior angle and class (acute under 60 degrees, right to 120, obtuse), its role from the winding (outside convex or inside concave), the adjoining segment lengths, the largest fillet radius the geometry permits (half the shorter adjoining segment), and whether a uniform radius fits or nearly fills an inside corner. Choose radii per class from that table, then judge at size.

## Strokes, caps and joins

A consistent stroke width does not give consistent optical weight: diagonals, overlaps and small closed forms look darker. Choose cap (butt, round, square), join (miter, round, bevel) and miter limit deliberately, inspect acute angles, and compare the live stroke with an expanded outline in the renderer that will deliver it. SVG applies a miter when miter length over stroke width, 1 / sin(angle / 2), does not exceed the miter limit (default 4); beyond that the join becomes a bevel, so a spike that appears at one angle can vanish at another.

`python scripts/svg_curve_audit.py stroke --d "..." --width 14 --join miter --cap butt --miterlimit 4 --outline-svg outline.svg` reports every corner join's interior angle, miter ratio, whether the miter applies or falls back to a bevel, the tip length beyond the vertex (warned above two stroke widths), and writes the expanded outline as a filled SVG you can place beside the live stroke. Expand strokes for delivery when renderers differ in joins or when output must be deterministic, and keep the live-stroke master editable.

Test both polarities and small size, because light-on-dark forms spread (see the optical craft reference).

## Line weight and authored instability

- **Line weight follows something**: physical scale, screen size, material or focal importance. Choose which, then define how it responds to distance and level of detail, and test close and far views and camera motion with the line still attached to its object. A weight that follows screen size drifts when the camera moves.
- **Line instability** (boil, wobble) is an authored behaviour: set the amplitude (a fraction of the stroke width), the cadence (change every second or third frame), the spatial coherence (nearby points share a noise seed so the line deforms as one) and which lines keep it, usually the secondary ones, so the focal hierarchy holds. Tell a repeating or hand-redrawn pattern from accidental sliding or frame noise: slow drift is sliding, a single odd frame is noise. `python scripts/vector_motion_metrics.py frames.json` measures per-point speed and flags a frame that departs from its neighbours, which is how a stray frame shows up.

## Stop rules

Micro-refinement has diminishing returns. Stop when the target-size family has no meaningful outliers, unfamiliar reviewers cannot consistently find the alleged defect, further correction trades one condition for another with no priority, the difference disappears under delivery sampling, or what remains belongs to the intended craft.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Curve has a bump | excess nodes or tangent mismatch | `nodes`; merge, align handles |
| Curve stalls before a turn | handle distribution | `curvature`; redistribute handles |
| Form looks dented or swollen | accidental or missing inflection | compare with `--expect-inflections` |
| Corners sprout spikes | acute miter above the limit | `stroke`; reduce limit, bevel or round the join |
| Rounded family clogs inside | one radius for all | per-class radii from `corners` |
| Stroke looks different between renderers | joins and caps differ | expand for delivery, keep the master |

## Completion checks

- [ ] Nodes are only those the shape needs, and corners that remain are intended.
- [ ] Joins have a stated continuity and no flat spot or unplanned inflection remains at target size.
- [ ] Corner radii are set by class and checked on the smallest inside corners.
- [ ] Join, cap and miter limit are chosen, spikes were inspected and the delivery renderer matches the live stroke or an expanded outline is shipped.
