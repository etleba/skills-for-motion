# Symbol Construction and Optical Craft

> **Load when:** you are building or auditing a symbol family on a canvas and keylines; correcting apparent size, weight, centre, gaps or curves; making size-specific drawings; checking recognition at small size; aligning a symbol with a wordmark or type; or deciding which geometry may be animated without damage.

Geometry is a starting point; optical judgement at the delivered size finishes the work. The scripts measure signals and show what a size does to a drawing. They do not decide taste.

## 1. A family on a real canvas

Build the family around the actual canvas and live area, with representative silhouette keylines and reference shapes that span filled, open, round, pointed and asymmetric forms. Draw and balance strokes, terminals, corners and proportions against the neighbouring symbols and against the type they sit with. A grid stabilises relationships; it does not replace optical proof, and not every contour needs to fit identical bounds.

Run `scripts/mark_geometry_lab.py --mode family --svgs a.svg b.svg c.svg --live-area 0.08,0.08,0.92,0.92 --outdir out`. Members must share a canvas size. The report gives, per member, ink area against the family median (`size-outlier` above `--tolerance`, default 0.15), bounds, hull solidity, the optical centre against the box centre and the canvas centre, whether it stays inside the live area, and a suggested scale that would equalise apparent size. The sheet overlays the live area (red) and each member's bounds (blue).

Use these as signals. Compare the bounding box, convex hull, filled area and the relevant centres to find size and balance outliers, then judge by eye. Correct apparent size and weight first, then optical position, and check each member against every reference at the shipped size and in each supported state. A deliberate exception stays. Do not apply a family's built-in size compensation and then a second blanket overshoot multiplier.

## 2. Size-specific drawings

Render every supported size and density at native scale before judging:

`scripts/mark_size_ladder.py ladder MARK.svg --sizes 16,24,32,48 --dpr 1,2 --blur 0.8 --outdir out`

The sheet shows each size on light and dark and as a solid silhouette, at 1x beside a nearest-neighbour enlargement. The report measures, per size:

- the real width of the thinnest tenth of the ink in device pixels (from the high-resolution drawing), and how faintly it renders (`thinnest_tenth_rendered_alpha`). Below about one pixel a stroke greys out or shimmers;
- counters against the drawing (`counter-closed`, and `spurious-counters` where slivers have closed off);
- silhouette overlap with the true shape when the small render is enlarged (`silhouette-drift`);
- ink area change across sub-pixel positions (`subpixel-shimmer`), which predicts flicker when the mark moves;
- what survives a low-acuity blur, with `--blur`;
- contrast of each part against white and black (3:1 for graphical objects) and colour-vision confusions between parts.

Choose the remedy per size: simplify the drawing, fit strokes to the pixel grid, change the antialiasing, or supply a fixed-size raster. Move thin features through difficult pixel phases, rotations and scales at the native frame rate: coverage shimmer (a thin line changing between one solid pixel and two faint ones) is different from temporal ghosting, and each has its own correction (width, contrast, path, blur or sampling). Retest the same move after the change. Recognition must survive small output, reduced contrast, simulated colour vision and reduced acuity; where it does not, replace hue-only distinctions with value, shape, spacing or timing, then retest the task.

## 3. Centre, balance, masses and gaps

- **Perceived centre.** Compare the box centre, the ink centroid and the visual centre (`svg_mark_inspect.py` reports the optical offset as a percentage). Balance unequal weights with a counterweight, direction, alignment or continuation, and remove an element to test its role. Choose animation pivots from structure and optical centre, not the box.
- **Gaps.** `scripts/mark_geometry_lab.py --mode gaps --svg MARK.svg --outdir out` finds the counters and open channels, their areas, widths and positions, and writes a coloured map. Judge gaps by the area they read as, not only the shortest distance across; adjust perceived area and sequence together. Protect the gaps that carry identity (an opening, a counter, a space between parts) through contact, pose and camera changes; do not open incidental ones or let an important one close during action.
- **Masses.** Strip the design to its dominant masses and essential gaps (the solid silhouette column of the ladder), compare weight, overlap, axis and identity across views and states. Allocate a dominant family of forms, subordinate forms that support it, and a scarce contrasting form for focus.

## 4. Curve quality

- **Nodes.** Keep the endpoints and curve events you need. `svg_mark_inspect.py` reports collinear joins, zero-length segments and degenerate handles; remove redundant controls, set tangent handles where required, and change only the controls that resolve the visible defect. Judge shape and editability, not node count.
- **Joins.** `scripts/mark_geometry_lab.py --mode curvature --svg MARK.svg --id PATHID --comb-out comb.svg` classifies every join: G0 (a corner), G1 (tangent continuous, curvature jumps) or G2 (curvature continuous), and draws a curvature comb. A step in the comb is a G1 join and reads as a flat followed by a snap. Keep deliberate lower-continuity corners where the design wants them (`--allow-g1`).
- **Flats and inflections.** Find unintended low-curvature runs before a bend and redistribute handle lengths and controlling points instead of patching locally. Mark where the curve should change from convex to concave, remove accidental inflections and restore missing ones, and compare related forms where a common rhythm matters.
- **Corners.** Define corner treatment by angle, scale, inside or outside role and animation state. A universal radius clogs small internal corners; open or sharpen them.
- **Caps, joins and miters.** Choose them deliberately, inspect acute angles, and compare a live stroke with its expanded outline in the actual renderer. A stroke reveal needs the live stroke; keep an editable master and expand only the delivery copy.
- **Round, pointed and flat forms** carry different overshoot against common reference lines. Type designers' rules of thumb (about 3 percent for a circle against a square, larger at display sizes) are starting hypotheses; test across weight, size and polarity.

## 5. Type beside the symbol

- Align text from visible glyph metrics, not the font's line box: examine cap height, baseline, ascenders, descenders and leading, trim or compensate unused metric space where the system supports it, and test the real strings and fallback fonts for clipped marks.
- Choose a face through a role-specific specimen at the real size, distance and rendering: aperture, counters, stroke survival, width, ascender and descender distinction, confusable glyphs, and your actual language and numerals.
- Pair faces by giving each a different job, choosing an anchor and comparing structural compatibility and deliberate contrast where they meet; try variation within one family first. Discard a pairing whose difference reads as an accident.
- Choose or adjust the optical-size design for the rendered size. If the font has no suitable axis, use a static optical master or compensate and proof the affected features. A wordmark that is a distinctive drawing is not replaced by a similar font.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| One symbol looks bigger | equal bounds, unequal ink | check `size-outlier`, scale by area then position |
| A counter closes at 16 px | thin gap, uniform scaling | open it or draw a size-specific master |
| The mark shimmers when it moves | sub-pixel phase, thin parts | snap at rest, widen the part |
| A flat before a bend | uneven handle lengths | rebalance the handles |
| Text and symbol do not align | line box used as ink | align from cap height and baseline |

## Completion checks

- [ ] Family members were compared on one canvas and judged at the shipped size.
- [ ] A ladder ran at every delivered size and ratio, and its warnings were resolved or accepted.
- [ ] Gaps that carry identity are protected; joins and nodes are clean.
- [ ] Type alignment was checked from ink and with fallback fonts.
