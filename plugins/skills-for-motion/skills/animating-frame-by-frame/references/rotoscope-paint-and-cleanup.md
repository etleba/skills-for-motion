# Rotoscope, Paint and Clean-up

> **Load when:** deriving or repairing frame imagery from live-action or reference footage (tracing guides, keyed shapes, mattes), painting key, bounce, ambient, occlusion and rim light shapes on drawn frames, cleaning masks and line regions, tracking or smoothing shape chatter, making a localised correction, or keeping a way back to the untouched source

## Decide what survives from the source

Rotoscope is a set of decisions before it is a tool. For the footage you start from, write down which facts survive (the timing, the weight shifts, the silhouette, the contacts) and which you will stylise (proportions, line character, detail, colour). Then establish, on the key frames, the joints, silhouettes, contact points, occlusion ownership (what is in front of what) and key contours. Reference supplies the performance; it does not supply the style.

| Route | Use when | Watch for |
|---|---|---|
| Tracing guide (edges over the plate) | you will redraw by hand | tracing every wobble of the live action into the line |
| Keyed shapes with interpolation | flat shapes, shadows, light, mattes | topology changes between keys; chatter |
| Matte by trimap | soft, fine or translucent edges (hair, fur, smoke) | spill, holes, strands lost against a new background |
| Hand redraw on a light table | stylised line, strong character | drift between drawings |

Propagation (interpolation, tracking, optical flow, a segmentation model) assists; it never replaces the keys. Explicitly key every change of topology or ownership, and repair temporal chatter without sterilising the line or the material character you chose.

## Tracing guides

`scan_cleanup.py guide --frames plates/ --out-dir guides/ --sigma 1.5 --low 30 --high 80 --fade 0.35 --temporal-hysteresis` draws Canny edges dark over the plate faded to `--fade`, one frame or a sequence. Canny smooths with a Gaussian (`--sigma`, larger for bigger features and less noise), takes the gradient, thins it to one-pixel ridges and links edges with two thresholds (`--high` starts an edge, `--low` lets it continue; thresholds are in 8-bit gradient units). Choose the sigma for the scale of the feature you want to draw; choose the thresholds by looking, since a lower pair finds shading edges and a higher pair keeps only silhouettes. With `--temporal-hysteresis` an edge that was on in the previous frame stays on, so the guide does not blink, and each frame's edge flicker is reported where the plate held still (edges that follow movement are expected to move).

Other edge tools answer other questions. A Sobel gradient gives magnitude and direction at the scale you smoothed to: use the direction to orient hatching along or across a form. A Laplacian (best on a smoothed image, the Laplacian of Gaussian) responds where intensity changes at the chosen scale and is useful for soft shading boundaries Canny breaks; its zero crossings are transitions, not finished contours, so link them (keep crossings with a strong gradient beside them, join neighbours into chains, drop short chains) and judge them on the frame before using them as lines.

## Keyed shapes, mattes and painted light

`roto_shapes.py` interpolates keyed polygons through time, smooths their chatter, rasterises them to mattes and composites them. Write the shapes to `assets/roto-shapes.schema.json` (closed polygons keyed from frame 1, optional tracked `samples` between keys with the same point count, per-shape `colour`, `opacity`, `blend`, `feather` and `interpolation`).

1. Run `roto_shapes.py build SHAPES.json --out-dir out/ --smooth 10 --mattes --over plates/ --pattern "*.png" --points-out points.json`. Between keys the points are interpolated linearly, or with `"interpolation": "smooth"` by a Catmull-Rom curve through the keys over time; a tracked sample replaces the interpolation on its frame. A key marked `break` starts a new topology or ownership (a limb passing behind, a hole opening): nothing is interpolated into it and the previous shape holds until it.
2. `--smooth L` removes chatter with a Whittaker smoother (each point's path fitted with a penalty `L` on its second difference), with the keys held exactly and no smoothing across a break. The report gives each shape's chatter before and after (the distance of unkeyed frames from a smooth local curve) and the largest move the smoothing made. `roto_shapes.py chatter SHAPES.json` measures only. If smoothing moves a shape more than a few pixels, fast action between keys is being flattened: key it instead.
3. Each shape is drawn anti-aliased (4 by 4 supersampling, optional feather) as a 16-bit matte per frame, and with `--over` composited over the source frames with its colour, opacity and blend (normal; multiply for painted shadow; screen for painted light or rim), into separate output frames.
4. `mapping.json` lists, for every output frame, the source frame and its hash and the keys in force, so the painted result can be traced back to and rebuilt from the unpainted source. The source frames are never changed. Keep the shapes file, the mattes and the mapping with the shot.

**Painted light on drawn characters.** Paint the light as separate named shapes: a key shape (the shadow core or terminator), bounce (warm light thrown back from the ground onto lower edges), ambient occlusion (darks at contact and in crevices) and rim (a screen-blended edge light). Take the direction and colour of each from the background plate, so the drawn figure agrees with its world and with the other characters. Key at extremes and wherever the pose changes the form; use the smooth interpolation for curved movement; shapes should wrap the volume the animator drew rather than flatten it. Review with the shapes off, and over the target background rather than only over the plate. Keep them separate so a note on the light is a change to one shape.

## Mattes, masks and regions

- **Trimap matting** is for edges a polygon cannot hold: mark definite foreground, definite background and an uncertain band, solve fractional coverage in the band, and check spill, holes and fine strands over several alternate backgrounds. Keep the stable core and the difficult edge as separate treatments instead of forcing one threshold to solve both. No script here solves a matte; use a matting library on the keyed frames and bring the result back as frames.
- **A segmentation model** can propose a candidate mask from a prompt. Treat it as a first key: refine the region you meant, look for parts it dropped or wrongly took (a prop merged with a hand, a thin limb lost, a shadow included) before any local operation, and record which frames came from the model and which you corrected.
- **Optical flow** can move a key's points to the next frame as `samples`. Check forward and backward consistency, and do not trust it at occlusions, on texture-free areas or where the displacement is inconsistent; the result is a suggestion to correct by hand.
- **Opening and closing.** Opening (erode, then dilate) removes foreground specks smaller than the structuring element; closing (dilate, then erode) fills narrow background gaps. Choose by the defect. A framewise morphological operation can erase a brief intended detail or make a contour chatter, so keep the size below the narrowest feature you must keep and check the frames with the finest detail. `scan_cleanup.py lines --input scan.png --output clean.png --min-area 12` removes specks smaller than that many pixels.
- **Hole filling** needs a connectivity rule (4 or 8 neighbours; pair 8 for foreground with 4 for background) and a boundary rule (only holes not connected to the frame edge). Fill holes below an area limit and protect the ones that carry meaning: an eye, a letter counter, a loop in a drawing.
- **Connected regions.** Label regions with an explicit connectivity, measure them (area, bounding box) and select the meaningful ones, then look for merges (a leak through a gap) and fragmentation (specks or a broken line). `scan_cleanup.py lines --input scan.png --output clean.png --close 3 --regions-out regions.png` bridges line breaks up to about twice the radius so regions close for paint fills, reports how many enclosed regions that made, and writes each region in a different colour as a paint map; a lower count than the drawing has means a leak, a higher count means specks or an unclosed line.
- **Contours.** Extract ordered contours with their hierarchy from a region mask (the outer boundary and its holes, with orientation) and simplify to a tolerance of around one pixel, keeping corners; this is how a cleaned drawing becomes the polygon keys `roto_shapes.py` interpolates. Keep the point count equal across keys for one shape.
- **Centrelines.** A skeleton (medial axis) gives the thin core of a stroke, for write-on, width changes or restroking. Control connectivity and spurious branches (prune spurs shorter than the stroke width) and choose the definition for the job: thinning for a one-pixel line, the medial axis with its radius to recover width.
- **Endpoints and junctions.** A hit-or-miss match with a pair of structuring elements finds a specified foreground and background neighbourhood: a line end (to find the gaps to close), a junction, an isolated pixel. Rotate the templates for orientation and allow for the line width.

## Make the smallest edit

Turn a note into the smallest edit that answers it: a colour change on one paint shape, one exposure moved on the sheet, one key redrawn, one region masked. Choose the representation that carries the edit (a matte from `--mattes` makes a clean localised mask), compare the actual result against the previous version, and propagate to other frames only where a visual or temporal dependency demands it. Preserve the surrounding decisions the reviewer did not ask to change.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Edges blink in the tracing guide | no temporal hysteresis | `--temporal-hysteresis`; check reported flicker |
| A shape swims between keys | tracked samples noisy | `chatter`, then `--smooth`, or add keys |
| A shape stretches across a pass-behind | topology change interpolated | add a `break` key |
| A drawing loses its character after clean-up | over-smoothing or over-closing | reduce `--smooth`; key fast action |
| Paint fills leak | a gap wider than `--close` bridges | close the line or raise `--close`; check region count |
| A painted shadow disagrees with the plate | direction or colour taken from elsewhere | re-derive from the background |

## Completion checks

- The surviving and stylised source facts are written down; every topology and ownership change has a key.
- Chatter was measured before and after smoothing and no fast action was flattened.
- Painted shapes were reviewed with and without, over the target background.
- `mapping.json` and the source frames are kept, and the output can be rebuilt from them.
