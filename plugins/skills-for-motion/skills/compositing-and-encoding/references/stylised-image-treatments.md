# Stylised Image Treatments

> **Load when:** giving footage or renders a drawn, printed, painted or screen look: hatching or inked shade, halftone, colour-plate misregistration, painterly smoothing, broken contours and stamped edges, CRT scanlines and phosphor, pigment-like layer mixing; making stylised marks stay on moving surfaces; deciding what a stylised edge, highlight or shadow should do.

## Contents

- Choose the treatment by the problem
- Keep marks on the surface
- Hatching and inked shade
- Halftone
- Colour plates and misregistration
- Painterly smoothing
- Broken contours, stamps and highlights
- Scanlines, pixel structure and phosphor
- Camera-dependent lines and volumetric forms
- Judge in motion
- Failure signatures and corrections
- Completion checks

## Choose the treatment by the problem

| Look | Tool | What carries the look |
|---|---|---|
| inked or engraved shade that follows form and light | `stylise_treatments.py hatch` | line direction from a flow field, number of layers from tone |
| printed tone with visible dots or lines | `halftone` | dot area equals ink amount, screen angle and period |
| comic or screen-print misregistration | `separate` | plate offsets, depth scaling, protected small features |
| painterly background that stays out of the way | `kuwahara` | selective four-window smoothing |
| ragged, painted or sketched contours | `stamps` | stamps on the matte contour |
| old monitor, LED or phosphor type | `scanlines` | beam profile, pixel structure, persistence |
| paint or ink that mixes like pigment | `pigment` (layer reference) | subtractive mixing |

Prototype the treatment on representative frames at the start (a hard one, a moving one) and look at it in the real viewing size, because a stylisation chosen on a still often fails in motion. Render the downstream treatment during asset and animation decisions, with the data it needs and the controls that override it, so choices are made on an image like the final one.

## Keep marks on the surface

A fixed-screen pattern slides over moving action (the screen-door effect). Decide how marks are attached:

- **Screen anchored**: the pattern stays put on the frame. Right for a screen, a print overlay on the whole frame or a deliberate camera-facing grain.
- **Surface anchored**: the pattern travels with the surface. Give the tool a coordinate map: `hatch --coords uv.png --coords-scale 64` draws the pattern in the supplied surface coordinates (u in red, v in green, pattern pixels per unit), so lines and dots move with the object, stay stable through occlusion and deformation, and are exactly the screen result translated when the surface only translates. Get the map from a renderer's UV or position pass, or a track.
- Choose by what the marks should do: surface projection for marks that belong to the object, contour-breaking cards or rigged curves for marks that must extend beyond the geometry, with persistent identities so a mark that appears on one frame is the same mark on the next. Anchor camera-facing texture to stable points at several densities, blend the scale levels and inspect attachment and ghosting through moves and stops.

## Hatching and inked shade

`stylise_treatments.py hatch --input shaded.png --out hatch.png --spacing 5 --width 1.3 --layers 3 --flow-from structure --flow-bins 16 --ink "#222222" --paper "#f4efe6"`

- **Tone to layers.** Encoded tone sets how many layers are active: with three layers, the first appears below tone 0.75, the second below 0.5, the third below 0.25, with soft transitions. Cross-hatching comes from rotating each added layer by `--cross` degrees (60 by default). `--tone-gamma` moves where those thresholds fall.
- **Direction.** `--flow-from structure` runs lines along the picture's own isophotes (the structure tensor of the image), `--flow-from gradient` across them, `--flow angle.png` takes authored angles (black 0, white 180 degrees), and the default is a constant `--angle`. A weak-flow warning means the picture has no structure to follow; give an authored flow or a constant angle. Quantising the direction (`--flow-bins`) leaves seams between bins; raise it until they are invisible at size.
- **Authored flow plus light.** For shading that follows both form and light, give the flow from the surface (a direction pass) and let the picture's tone, which carries the lighting, set the density. A hatch that ignores form or light looks like a texture overlay.
- **Width and spacing.** Coverage of one active layer is width divided by spacing. `--vary-width` thickens lines as tone darkens.
- **Inked shade.** Move from deliberate solid dark masses to tapered groups of lines, varying stroke width, spacing, length and direction to suggest turning form and material; reserve irregular mark clusters for purposeful texture. Look at the tonal gradient at the delivered size, and at how the marks attach frame to frame.
- Assign marks and edges to form, light, object or camera relationships, expose scale and intensity as controls and test their temporal behaviour; a uniform filter is not a surface language.

## Halftone

`stylise_treatments.py halftone --input image.png --out ht.png --period 8 --angle 45 --shape round --mode lum`

- **Dot area is the ink amount.** Reflectance is the area-weighted mix of paper and ink, so the dot area is the linear darkness of the picture (Murray-Davies), and the displayed light of the screen matches the picture's light. `--gain` (a curve on the ink amount) models dot gain.
- **Shapes** are `round` (soft), `ellipse`, `line` and `square`; the screen is defined by `--period` pixels per cell and `--angle`. A period under 3 pixels cannot hold a round dot and aliases. At the delivered size the screen must be visible as a screen: too fine and it becomes grey.
- **Colour.** `--mode cmyk` makes four plates and screens them at 15, 75, 0 and 45 degrees (cyan, magenta, yellow, black) to avoid strong moire; line shapes at those angles moire badly, use round dots.
- **In motion.** A screen fixed to the frame over moving content shows the screen door; a screen carried with the surface (the surface-anchored coordinates above, or a per-layer screen) shows the tone. Tone integrated with the depicted world, with line or hatch layers controlled separately, keeps forms readable while the tone changes with light, depth and motion.
- Edges are antialiased by supersampling (`--supersample`, 4 by default): raise it for fine dots.

## Colour plates and misregistration

`stylise_treatments.py separate --input art.png --out-dir plates/ --plates cmyk --offsets "c:3,-2;m:-3,2;y:0,3" --depth depth.png --depth-gain 2 --protect-thin 3 --recombine out.png`

- Plates are `cmyk` (black extracted first), `rgb` or `luma:N` (N value groups, useful for reading hierarchy). Offsets are per plate in pixels; with a depth map the offset scales as 1 + gain x (depth - focus), so nearer things misregister more, the print-character cue for depth.
- Protect what must stay readable: `--protect-thin N` keeps dark features narrower than N pixels registered (small type, fine lines, faces' details) and `--protect mask.png` keeps painted regions; `--protect-feather` softens the join.
- Read the report: the protected share, the paper-gap share (light gaps that open where shapes move off each other; over about 2 percent the picture falls apart; reduce the offset or overprint) and whether thin features survived. Separation can destroy small faces, text and diagnostic gaps; check each at the delivered size.
- The plates are written separately so they can be animated independently; recombine only to preview.

## Painterly smoothing

`stylise_treatments.py kuwahara --input image.png --out out.png --radius 4 --region mask.png --feather 3 [--depth depth.png --near 0.3 --far 0.7] --sheet compare.png`

- The Kuwahara filter picks, for each pixel, the least-varying of four windows and outputs its mean: texture flattens, edges stay. Use it selectively on background or by depth, not globally, so the focal area keeps its detail and the background stops competing.
- The report gives the share of strong edges that survive inside and outside the region (below about 0.85 inside means the radius is too large), the texture reduction and whether anything outside changed (the feather reaching too far). The sheet shows original, filtered and a four-times difference.
- Compare shape preservation, depth and motion with the unfiltered sequence. Kuwahara regions change shape with small input changes, so filtered areas can shimmer; check at speed, and smooth or hold the region masks over time if they do.
- Simplify according to focal role, depth and behaviour, while keeping the form and material cues that make the reduction believable; indiscriminate removal reads as flat. Deliberately lose selected contours into neighbouring values or marks, keeping the edges and internal groups that carry focus and identity, and compare edge-present and edge-removed versions in context.

## Broken contours, stamps and highlights

`stylise_treatments.py stamps --matte alpha.png --out stamps.png --list stamps.json --density 0.6 --spread 6 --size 1.5,3.5 --shape blob --inside 0.25 --seed 4 --colour "#333333"`

- Stamps are placed along the matte's contour at a density per pixel of contour length (the true length, reported), displaced outward (or inward by the `--inside` share) by a normal distribution with `--spread`, with random size and rotation. The seed makes the result repeatable. `--density-map map.png` scales density by an image value at each contour point (depth, material, importance); `--colour-from image.png` samples each stamp's colour from the image.
- The list (`--list`) is the downstream adjustment path: edit counts, sizes or opacity in the JSON, or scale them with `--from-list stamps.json --scale 1.2 --opacity 0.8`, and re-render without regenerating.
- Break a contour with gap size, orientation, density and spacing tied to brush direction, material clumps, light and focal role, and keep enough aligned fragments for the eye to continue the contour. Test over motion: stamps regenerated per frame crawl, so keep them attached (fixed seed, tracked positions). Stamps suit an edge that should look hand-made and vary along its length; where the break should follow a few deliberate gaps or a drawn stroke, cut the gaps into an outline instead (`mask_morphology.py outline`, then erase through a painted mask), because stamps spread evenly by density.
- Outline colour, width or visibility follows the surface and the light and shadow (a darker line in shade, a thinner one in light), with local exceptions for expression; test with a rotating light and changing views. Decide whether line weight follows physical scale, screen size, material or focal importance, and how it responds to distance and level of detail, with attachment intact in close and far views.
- Stylised highlights: design shape, colour, threshold, breakup and motion, deciding what to retain, simplify, paint or suppress while the relation to form holds; rim highlights are selective, irregular graphic marks with shot control over extent and breakup, compared against the unaccented frame. Shadows get brush shape and light response with a control for the degree of painted irregularity.
- Orient grain, weave, scratches, brush marks and fibres by manufacture, growth, flow and deformation; stretching or sliding marks against those causes reads as wrong (use the hatch flow or an authored angle image). When a highlight or reflection should look brushed rather than smooth, oriented stamp information can give the normal or reflection a brush-shaped response, scaled by camera distance and focal hierarchy (stronger near the camera and at the focus, quieter away).
- Replace small geometric detail with drawn surface information when the viewing distance and animation control favour it, keeping the form-critical geometry, and test the drawn version in movement. Paint lighting shapes (key, bounce, ambient, occlusion, rim) on drawn characters, track and interpolate them while keeping the authored volume and background agreement.

## Scanlines, pixel structure and phosphor

`stylise_treatments.py scanlines --input image.png --out out.png --pitch 3 --beam 0.3 --floor 0.15 --mask grille --bloom 0.15` and `--frames dir/ --out-dir crt/ --persistence 1.5 --interlace --fps 30`

- **Beam profile.** Each line is a Gaussian in the position within its pitch (`--beam` is its sigma as a fraction of the pitch), never darker than `--floor`, scaled so overall brightness is preserved. `--lines N` sets the pitch from a line count and frame height.
- **Pitch must fit the output.** A non-integer pitch makes lines alias into moire, and a line count that does not divide the height gives uneven lines; the report warns and suggests counts that divide. Choose whole pixels per line at the delivered size.
- **Pixel structure.** `--mask grille` (colour stripes, `--mask-pitch` pixels per triad) and `shadow` (offset triads on alternate rows) keep each channel's mean brightness. A pitch under 3 pixels cannot hold three colour stripes.
- **Bloom** adds a soft glow around bright areas. **Persistence** (`--persistence` is the phosphor decay time in frames) makes a bright pixel fade by exp(-1/tau) per frame instead of vanishing. **Interlace** alternates fields: at 30 frames a second the fields flicker at 15 Hz, which is visible; the report warns unless persistence hides it.
- **Keep the letter core.** The report's core retention is the share of light that bright strokes keep; below about 0.55 the thin parts of letters fall between lines. Raise the floor or the beam, or thicken the type, rather than accepting lost letter features.
- Coordinate scanlines, pixel structure, flicker and persistence with the output sampling so the result does not alias in time or space.

## Camera-dependent lines and volumetric forms

- **Soft volumetric characters** (ethereal or translucent forms): soften surface-normal structure away from expressive regions, and add camera-dependent silhouette lines (selectively, with controls) where hands or features would disappear, so the face, hands and pose stay recognisable while the form stays soft. Build the lines from the matte or depth edge (`mask_morphology.py outline`) and weight them by view. Where the style allows a firmer form, raise opacity or density inside a matte of the face and hands instead; lines keep the whole body equally soft, so prefer them when the softness is the point.
- **Overlapping volume data**: where physical overlap obscures an intended form, project or cull the overlapping volume with respect to the shot camera (cull when the overlapping part carries nothing the shot needs, project when its density must still show), then verify the remaining features and the camera limits. A fix tied to one camera is invalid if the camera is free: rebuild it for the whole range of views the camera takes and check the features at the extremes of that range.

## Judge in motion

Every treatment above can look right on a still and fail in motion: dots that crawl, hatching that slides, stamps that re-roll, a smoothed region that shimmers. Review a short clip at the delivered size, hunting for crawling and popping at moves and stops, and for the places where a threshold is crossed repeatedly. Compare with the untreated version for lost shape, lost depth and lost legibility.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| marks slide over moving action | screen-anchored pattern | surface coordinates, tracked positions |
| hatching looks like a texture overlay | direction ignores form or light | flow from structure or an authored pass; tone-driven layers |
| halftone aliases | period under 3 px or non-integer scaling later | larger period, keep the screen at delivery size |
| small type disappears after plate offsets | no protection | `--protect-thin`, mask |
| filtered background shimmers | region mask flips with the picture | smooth the mask over time, lower the radius |
| stamps crawl | regenerated per frame | fixed seed, attached positions |
| letter cores vanish between scanlines | floor and beam too small | raise them, or thicken the type |

## Completion checks

- [ ] The treatment was prototyped on a hard frame and a moving clip at the delivered size.
- [ ] Marks are attached to the surface or deliberately to the screen.
- [ ] Small type, faces and thin features survived the treatment.
- [ ] Screens, pitches and periods fit the output size without aliasing.
- [ ] The treated sequence was compared with the untreated one for shape, depth and shimmer.
