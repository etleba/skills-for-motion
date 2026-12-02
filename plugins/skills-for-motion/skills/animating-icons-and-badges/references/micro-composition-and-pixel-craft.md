# Micro-Composition and Pixel Craft

> **Load when:** setting padding, baselines, optical centring, stroke, corners, icon and value balance, spacing, depth cues, symbol-family geometry or pixel alignment, or judging any badge at its delivered size and pixel density

At 12-32 px a one-pixel error can be the most visible thing in the artwork. Judge delivered pixels, not the construction grid.

## Render at every delivered size and density

1. List every size and device-pixel ratio the badge will be shown at: 1x, 1.25x, 1.5x and 2x are common, plus browser zoom.
2. Render each one at its real size (no scaling in the preview). `badge_review_sheet.py` puts 1x and a nearest-neighbour enlargement side by side, which shows real pixels instead of a smoothed blow-up.
3. Inspect, at each size: stem coverage (does a 1 px stroke land on one pixel or smear over two?), diagonals (stair-stepping or fuzz), counters (do the holes in a, e, 8, 0 stay open?), and colour fringes.
4. Choose the fix per size rather than one fix for all:
   - **size-specific simplification**: drop a detail, thicken a stroke, open a counter, for the smallest size only;
   - **grid fitting**: place horizontal and vertical stems on whole device pixels (`micro_layout_lab.py snap` reports the fractional phase of positions and strokes at each ratio);
   - **antialiasing choice**: smooth edges for curves and type, crisp edges (`shape-rendering="crispEdges"`) for rules and pixel-art cells;
   - **a fixed-size raster** when one size matters most and must be exact.

Colour fringes on text usually come from LCD subpixel antialiasing in the capture, not from the artwork. Capture frames for GIF or APNG with greyscale text antialiasing (headless Chrome's `--disable-lcd-text`), or the fringes are baked in and look wrong on other screens and when enlarged.

An odd-width stroke centred on a whole pixel straddles two device pixels and blurs; centre it on a half pixel. An even-width stroke wants a whole pixel. At 1.5x neither works for every stroke, so check that ratio by eye.

## Centre by mass, not by box

Bounding-box centring aligns boxes, not visible weight. A triangle, a play symbol or a check mark has most of its mass away from its box centre.

- `micro_layout_lab.py centre mark.png` compares the alpha-weighted centroid with the box centre and canvas centre. The difference is a candidate offset; small icons often want 0.5-1.5 px.
- Confirm by eye: alternate the corrected and uncorrected versions quickly, squint, view them as black silhouettes, and judge inside the whole badge rather than in isolation.
- Keep the smallest correction that makes the mark look centred. Record intentional exceptions so nobody "fixes" them back to geometric centre.

Text and icon side by side: flexbox and `text-anchor` centre metric boxes, not ink. Compare cap height or x-height with the icon's live area and tune the baseline by eye; top and bottom padding may need to differ by a pixel. Check digits separately from letters: they sit differently.

## Balance a symbol family

Marks shown together (status icons, a family of badges) must look equal in size and weight, which rarely means equal in geometry.

1. Set a shared canvas, live area and keylines (a square, a circle, a wide and a tall rectangle) that every mark is drawn against.
2. Choose reference shapes that span the family: filled and open, round and pointed, symmetric and lopsided.
3. Correct apparent size and weight first, then optical position. Circles, diamonds and triangles usually need to be drawn larger than a square to look the same size.
4. `micro_layout_lab.py family a.png b.png ...` reports each mark's filled area, how much of its box and convex hull it fills, its centroid offset, and the scale that would equalise filled area. Use these to find outliers; do not apply them blindly, because round and pointed shapes rarely want exact area parity.
5. Check each member against all the references at real size, in every state (default, active, disabled) and in both polarities.
6. Build size-specific versions when scaling loses recognition: a 12 px version is often a different drawing.

## Space with a vocabulary

Use a few distances with distinct jobs rather than one gap everywhere:

- **inside an element**: the padding between text and badge edge;
- **between related items**: icon to label, label to value;
- **between components**: badge to badge in a group;
- **between groups**: a larger gap that separates meaning.

Derive them from the type size (padding about a third to half the font size is a common start), compare linear and geometric steps, and allow named exceptions where optical alignment or grouping needs them. Look at the shapes of the gaps, not only their minimum widths: the space beside a round "o" looks bigger than beside a straight "l", so equal numbers can look unequal. Re-check spacing after anything reflows: a longer translated value, a wider digit.

Set density for the task. A dense row suits experts scanning many signals; a sparse one suits a first-time reader. Keep touch and click targets at least 24 x 24 CSS px even when the drawn badge is smaller, by enlarging the hit area rather than the artwork.

## Keep composition legible at three scales

- **Macro**: the badge silhouette and the quiet zone around it. Leave empty space where a reading pause or the eye's next move needs it; do not fill it because it is there.
- **Meso**: icon, label, value and qualifier groups. A perfectly aligned badge still feels crowded when these groups lack separation.
- **Micro**: glyph spacing, stroke gaps, tiny dividers. A 1 px divider is a structural element at this size.

Balance unequal weights deliberately: a heavy icon on the left wants more space or a heavier value on the right. Test the role of each element by removing it: if nothing is lost, leave it out.

Use a simple scaffold (margins, a baseline, a shared height) and decide whether it stays fixed while content animates. A badge whose padding changes as a value counts up looks unstable; reserve the widest value's width.

Protect the gaps that carry identity or reading: the space between label and value, the counter of a digit, the gap between a check mark and its circle. Where shapes touch or align by accident, decide whether they should connect or clearly separate; an ambiguous touch reads as a mistake.

When a mark sits among similar marks, test it there: a target that is clear alone can be lost among look-alike neighbours (crowding). Increase spacing or make neighbours less similar rather than only sharpening the target.

## Draw clean curves, corners and strokes

- **Nodes**: keep only the points the shape needs (extremes, inflections, corners), with handles horizontal or vertical at extremes. Remove redundant nodes; extra points make tiny curves lumpy and animations wobble.
- **Flats**: look for unintended flat spots before a bend by flipping between two outlines or sweeping a highlight; fix them by redistributing handle lengths, not by adding points.
- **Corners**: choose radius by angle, size and inside or outside role. A universal radius clogs small inside corners; open or sharpen them.
- **Caps and joins**: choose cap, join and miter limit on purpose and inspect acute angles. Live strokes and expanded outlines render differently; keep the editable stroke master and expand only a delivery copy if a host needs it.
- **Polarity**: light marks on dark grounds look heavier and their counters close; dark on light looks lighter. Make a separately adjusted reverse form when inverting changes the read.
- **Adjacent fills**: lay the segments of a badge edge to edge, with the seam on a whole pixel, instead of stacking a full-width fill under a narrower one. Under a rounded clip both stacked fills are antialiased into the same corner pixels, so the lower colour tints the upper segment's corners (a green value fill showing in a grey label's corners). A seam on a fractional pixel leaks the page through instead.
- **Round and pointed overshoot**: round and pointed shapes must cross the reference lines slightly (a few percent of the height) to look as tall as flat ones. Check across weights and sizes.

## Use depth cues sparingly

A badge rarely needs depth. When a micro-widget does (a raised button, a pressed state), pair cues deliberately: surface tone plus a short key shadow, or an inset for pressed. Check every state over every background it sits on; shadows disappear on dark themes and under forced colours, so depth must not be the only cue for state.

## Keep motion stable at pixel scale

- Choose pivots at the visual centre so small rotations and scales do not wobble.
- Fractional translation of crisp edges shimmers: a 1 px line moving 0.3 px per frame alternates between sharp and soft. Move thin features in whole device pixels, or soften them deliberately, or slow them so the change is not read as flicker.
- Move thin features through the difficult phases and angles at the real frame rate and size, and tell coverage shimmer (the edge changing pixel coverage) from ghosting (a renderer blending history).
- Watch counters and gaps during deformation: they close first.

## Map the raster grid to the display

For pixel-art or canvas badges, keep the artwork's logical grid, the backing store, the CSS size and the device-pixel ratio consistent. Scale pixel art by whole multiples with nearest-neighbour filtering (`image-rendering: pixelated`); scale continuous artwork with smooth filtering. Test fractional ratios (1.25x, 1.5x) and fractional page positions, where whole-pixel art turns uneven; if the badge takes input, map pointer coordinates through the same transform.

## Failure modes to catch

- Approving from a smoothed enlargement or a design-tool preview.
- Bounding-box centring taken as optical truth; one correction reused at every size and theme.
- Odd strokes on whole pixels, or crisp edges moving by fractions of a pixel.
- Counters that close at the smallest size or during motion.
- A layout that jumps when a value's width changes.
- Colour fringes baked into raster frames from subpixel text.

## Completion checks

- [ ] Every delivered size and pixel ratio was viewed at real size, and size-specific fixes are recorded.
- [ ] Marks are optically centred and the family is balanced by eye, with tool numbers as guides.
- [ ] Spacing uses a small vocabulary and survives reflow; hit areas are large enough.
- [ ] Curves, corners, strokes and reverse forms are clean at size.
- [ ] Motion keeps pivots, edges and counters stable.
