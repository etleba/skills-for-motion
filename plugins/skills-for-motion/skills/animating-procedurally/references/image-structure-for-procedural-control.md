# Image Structure for Procedural Control

> **Load when:** a procedure needs structure taken from an image, mask or frame: an envelope, a centreline to draw along, a region to grow without merging, anchor points, an orientation field, straight lines or circles; or when the image must be cleaned, toned or aligned first so that structure can be trusted.

Contents: choosing the structure; trustworthy masks; hull; skeleton and stroke paths; topology-safe thickening; hit-or-miss points; gradient and flow fields; lines and circles; clean-up, tone, capture and alignment before measuring; inspecting identity and boundaries; failure signatures; completion checks.

## Choose the structure from what the procedure needs

| The procedure needs | Take | Command |
|---|---|---|
| an envelope for bounds, exclusion or collision | convex hull | `hull` |
| a path to draw on, emit along or stamp around | centreline traced into ordered strokes | `skeleton` |
| a region that grows without merging or closing holes | topology-safe ring growth | `thicken` |
| positions at stroke ends, joins or specks | hit-or-miss points | `hitmiss` |
| an orientation for hatching, grain, stamps or flow | Sobel gradient and edge-tangent field | `gradient` |
| straight guides or circular rings | Hough votes | `hough` |

All six are in `scripts/image_structure.py`. Masks come from the alpha channel when the image has one, otherwise from luminance, thresholded at `--threshold` (default 0.5). Each command writes its report with `--output` (and refuses to replace an existing file without `--force`), and its picture with `--out`. Needs numpy, Pillow and scipy.

## Trust the mask first

A skeleton of a noisy mask grows spurs, a hull of a speckled mask swells, a gradient of a noisy image points everywhere. Before extracting structure, decide what is wrong with the mask and apply the narrowest fix:

- **Opening or closing.** Removing foreground specks calls for opening; bridging narrow background gaps calls for closing. Choose the order by which defect you have, and a size that matches the specks or gaps, not the artwork's strokes.
- **Hole filling.** Fill enclosed holes by a stated connectivity and size, and protect holes that carry meaning (a counter in a letter, a window in a form). `skeleton --fill-holes N` fills holes up to N pixels first.
- **Connected components.** State the connectivity (4 or 8 neighbours), then measure and select meaningful regions and look for merges, fragmentation and unwanted holes.
- **Contours.** Keep contours ordered with their hierarchy (outer boundaries and holes), their orientation, and a simplification tolerance that matches the next use.
- **Fractional coverage.** Where an edge is soft (hair, smoke, motion blur), a hard threshold throws away what the procedure may need. Recover coverage with a trimap that separates definite foreground and background from the uncertain band, and check spill, holes and fine strands over alternate backgrounds.
- **Prompted segmentation.** A model's mask is a candidate: refine the intended region and inspect what it omitted or wrongly included before any local operation uses it.
- **Outlines from alpha.** Build a border by dilating or eroding the alpha mask and subtracting; choose an inner, outer or centred extent, then colour and composite it. Use `thicken` when the border must not merge neighbouring regions.

## Hull

`scripts/image_structure.py hull --mask m.png [--per-region] [--out hull.png] --output hull.json` returns the hull polygon's vertices, the shape's area, the hull area and `bridged_fraction`, the share of the hull the shape does not fill. `--per-region` does it for each connected region. Use the hull as an envelope: bounds, exclusion zones, collision. It bridges every concavity, so it is never the silhouette. Comparing bounding box, hull, filled area and centres across a family of shapes shows which ones are size or balance outliers; use the signal to guide an optical correction, not to dictate one.

## Skeleton and stroke paths

`scripts/image_structure.py skeleton --mask m.png [--method zhang|medial] [--prune 4] [--simplify 1.0] [--fill-holes N] [--out skel.png] [--svg paths.svg] --output s.json`.

- **Method.** `zhang` (Zhang-Suen thinning) keeps topology only. `medial` is a distance-ordered thinning that also keeps each point's distance to the edge, so every path carries `mean_radius_px` as a width. Use `medial` when stroke thickness should survive, `zhang` when only the line matters.
- **Pruning and simplification.** `--prune` removes spurs shorter than that many pixels, the little whiskers that thinning leaves at corners and rough edges; raise it until whiskers go and real short strokes remain. `--simplify` is a Douglas-Peucker tolerance in pixels for the traced polylines.
- **Output.** `paths` are polylines ordered between end points and branch points, each with `points`, `closed`, `length_px` and `mean_radius_px`; the report also gives `end_points`, `branch_pixels`, `skeleton_pixels` and `path_count`. The `--svg` file carries `pathLength="1"` on every path so a stroke-on animation can be driven with a plain 0 to 1 dash offset.

Read `path_count` against what you expect: far more paths than strokes means a fragmented mask or too little pruning; fewer means joined strokes. Use the paths to draw on, to emit particles or motion lines along, and to place stamps around an object's visible boundary at a density that suits camera, depth and material.

## Topology-safe thickening

`scripts/image_structure.py thicken --mask m.png --radius 3 --out t.png [--output r.json]` grows regions ring by ring and adds only pixels that keep the topology: no two regions merge and no hole closes. The report compares regions and holes before and after with those of a plain dilation of the same radius (`pixels_added`, `rings`). Use it for ink spread, outlines and growth where identity matters; use plain dilation when merging is the intent. If the report shows the plain dilation merging regions that the thickening kept apart, that is the case it exists for.

## Hit-or-miss points

`scripts/image_structure.py hitmiss --mask m.png --pattern endpoints|branches|isolated|corners|"1x0,111,x0x" [--no-rotate] [--output p.json]` searches a 3x3 neighbourhood in all four rotations (unless `--no-rotate`) and returns pixel-centre positions (x right, y down). A custom pattern is three comma-separated rows of `1` (must be foreground), `0` (must be background) and `x` (do not care). Run it on a skeleton, not on a filled mask, for stroke ends and joins; use the points as emitter positions, anchors, or places to fix isolated specks. Check the result before using it: the number of points `--pattern endpoints` returns should match the skeleton report's `end_points`, and the points drawn over the skeleton should sit only at ends and joins; a custom pattern that also fires inside strokes is too loose, so add `0` cells or turn off rotation. When the skeleton has been traced, the first and last points of its `paths` already give the ends and joins, without a separate search.

## Gradient and flow fields

`scripts/image_structure.py gradient --image f.png [--sigma 1] [--grid 16] [--field tangent|gradient] [--out mag.png] --output g.json` computes 3x3 Sobel derivatives with reflected borders, a magnitude image, and a flow field on a coarse grid of `--grid` pixels. `tangent` runs along edges (use it for grain, hatching, brush marks and stamps); `gradient` points across them. Angles are degrees from +x toward +y (y down), modulo 180. Each grid cell carries `angle_deg`, `strength` and `coherence`; where coherence is low there is no dominant direction, so hold or blend the orientation from neighbours instead of trusting the angle. `--sigma` smooths first; raise it until noise stops steering the field, no further.

Hatch orientation should come from the authored flow together with the lighting data, so that hatching follows the form and the illumination instead of the screen axes; let tone set density, and check the result moving. Edge detectors differ in what they give: Sobel gives a field, Canny adds smoothing, thinning and linked thresholds for thin connected edges, and a Laplacian marks transitions at a scale without completing contours, so use it, smoothed first at the feature's scale, when the procedure needs where transitions or blobs of one size sit rather than linked edges. Choose by whether the procedure needs a direction field or an edge map, and set the scale for the feature being located.

## Lines and circles

`scripts/image_structure.py hough --edges e.png [--lines 10] [--min-votes 40] [--theta-step T] [--circles --radii 10:30 --image f.png] [--overlay o.png] [--output l.json]` votes straight lines from an edge mask as x cos t + y sin t = rho (origin at the top-left pixel centre, y down), with peak suppression, returning `rho`, `theta_deg` and `votes` per line; with `--circles` it votes circles of the given radii along the gradient of `--image`. The input is an edge mask (for example the magnitude image from `gradient`, thresholded), not a photograph. Set `--min-votes` from the length of line you want to count, and always look at the overlay: a line with strong support can be the sum of several collinear fragments. When the edges are clean, connected and few, fit a line or circle to each traced `skeleton` path instead of voting; vote when lines are broken, crossed or many.

## Clean up, tone, capture and align before measuring

Structure is only as good as the image it comes from. The mechanics of these steps belong to compositing, restoration and colour work; the rules below are about when procedural control needs them and what to check.

- **Noise.** Use the weakest filter that works and check what it erased. A median removes isolated impulse specks (check fine marks and corners). A Gaussian suppresses high-frequency noise at a scale chosen against the detail you must keep. When edges must survive the smoothing, a bilateral filter limits mixing across strong edges (set its value distance below the edge contrast you keep), and a guided filter smooths under a named guidance image and scale when a cleaner image of the same structure exists. When noise is heavy and fine texture matters, non-local means or BM3D compare patches and need a noise estimate, measured in a flat region of the same image. Total-variation denoising suits flat-shaded artwork and stair-steps smooth ramps, so lower its weight or choose another filter if ramps band. Anisotropic diffusion stops at boundaries only when its conductance is set below the edge contrast and its iterations are bounded; stop it when the edges begin to soften. Denoise before gradients, skeletons and Hough, and apply the result to structure, not necessarily to the picture.
- **Tone.** Histogram equalisation, contrast-limited adaptive equalisation, a power-law remap, Retinex and homomorphic filtering can make structure readable. Choose by the defect: a global remap or equalisation when the whole image is flat; contrast-limited adaptive equalisation when contrast varies by region (tiles about the size of the features, a clip limit low enough that noise does not rise, no visible tile boundaries); Retinex or homomorphic filtering when uneven illumination hides the structure (separate the illumination at a scale larger than the features and measure on what remains). Treat them all as measurement aids: state the input range and colour interpretation, check clipping, noise amplification and colour shifts, extract structure from the toned copy, and apply the result to the original.
- **Capture.** Sensor data needs black level, lens shading, noise and demosaicing treatment before ordinary RGB operations. Bracketed exposures combine into radiance (HDR, with alignment and clipped samples handled) when values matter, or fuse into a display image when they do not. A burst merge needs alignment and motion rejection. Captured text for extraction wants deskew, rectification, denoise and thresholding that keep characters and structural marks.
- **Geometry.** Remove lens distortion and keep a route to redistort composited elements; build affine or projective transforms from correspondences with inverse sampling and look at the warped boundary; register by features with a robust estimator and read inliers, residual structure and regions the model cannot align; use optical flow only after checking occlusion, weak texture and inconsistent displacement.

## Inspect identity and boundaries

View moving contours and identity boundaries without beauty shading, and compare normal, depth and final views to locate popping, swimming, tangencies and wrong boundary ownership. When applying a painterly reduction such as a Kuwahara filter, confine it to background or depth regions and compare shape preservation, depth and motion with the unfiltered frame. When separating a scene's canonical appearance from time-varying motion, keep persistent tracks or meaningful motion groups, watch for dropouts, identity swaps and camera-object entanglement, and fit explicit handles or a control cage for the change you want.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Spurs and tiny strokes on the centreline | rough mask edges, no pruning | clean the mask, raise `--prune` |
| Hull far larger than the shape | concave or multi-part artwork | read `bridged_fraction`; use `--per-region` or a skeleton |
| Neighbouring regions merge when grown | plain dilation | `thicken` |
| `hitmiss` finds nothing | run on a filled mask | run on a skeleton |
| Flow field points at noise | no smoothing, no coherence check | raise `--sigma`; hold low-coherence cells |
| Hough returns many near-duplicate lines | fragmented edges, low vote threshold | raise `--min-votes`; look at the overlay |
| Structure shifts when the image is toned | extracted from the original after tone change | extract and apply on the same copy, deliberately |

## Completion checks

- [ ] The structure type was chosen from what the procedure uses it for, and the mask was cleaned for the specific defect it had.
- [ ] Commands ran on the real masks and frames; overlays, stroke paths and fields were looked at, not only counted.
- [ ] Orientation fields hold or blend where coherence is low; envelopes are not used as silhouettes.
- [ ] Any clean-up, tone or alignment step is recorded with what it erased or changed.
