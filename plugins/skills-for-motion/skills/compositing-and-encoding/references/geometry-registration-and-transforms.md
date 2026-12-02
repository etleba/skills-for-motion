# Geometry, Registration and Transforms

> **Load when:** scaling, rotating, cropping or fitting a picture to a new canvas; applying or inverting a matrix; warping from point pairs; corner-pinning a layer; distorting with a displacement field (heat, water, signal glitch); correcting or reapplying lens distortion; lining two frames up; correcting orientation metadata; converting coordinate systems; mapping content onto a measured surface.

## Contents

- One convention, stated
- Matrices
- Fit a picture to a canvas
- Warp by inverse sampling
- Displacement fields
- Lens distortion round trip
- Register two pictures
- Orientation and metadata
- Surfaces, grids and conversions
- Failure signatures and corrections
- Completion checks

## One convention, stated

Pixel centres sit at integer coordinates, x to the right, y down. A matrix maps the source picture (or the reference frame) to the destination. Operations in a list apply in the order listed. A positive rotation turns clockwise on the screen. Every warp samples by the inverse map (for each output pixel, where in the source does it come from) in associated linear light, so no holes appear and edge colour is not darkened. When two tools disagree, the cause is nearly always a different origin (corner or centre of the pixel) or a different rotation sign; check those first.

## Matrices

`geometry_transform.py matrix spec.json` composes operations into one 3 x 3 matrix and reports it, its inverse, its determinant and its decomposition into rotation, scale, shear and translation:

```json
{"operations": [{"type": "scale", "x": 1.2, "about": [960, 540]},
                {"type": "rotate", "degrees": 15, "about": [960, 540]},
                {"type": "translate", "x": 40, "y": -10}],
 "points": [[0, 0], [1920, 1080]]}
```

Operation types are `translate`, `scale`, `rotate`, `shear`, `flip` (axis x or y) and `matrix` (a 2 x 3 or 3 x 3). `about` sets the pivot for the operation; rotation and scale about the wrong pivot is the commonest transform bug. `points` are mapped and reported, which proves the matrix does what you meant before any image is touched; `"invert": true` returns the inverse map. A zero determinant means the matrix collapses the plane and cannot be inverted (reported as FAIL); a negative one flips handedness.

## Fit a picture to a canvas

`geometry_transform.py fit --source 1920x1080 --target 1080x1350 --mode fill --focal 1210,430 [--input in.png --out out.png --filter lanczos]`

- Modes decide what to give up: `fit` (the default) keeps everything and pads, `fill` covers the canvas and crops, `width` and `height` match one dimension, `integer` scales by a whole factor (pixel art), `none` keeps the size, and `stretch` changes the aspect ratio. Never stretch by default; a changed aspect ratio is a decision. With `fill`, set `--focal` to the point that must survive the crop so the subject, not the middle, decides what is cut.
- Without `--input` it reports the crop and scale plan (the numbers to feed an editor); with it, it performs the crop and resample. Reductions are filtered (`lanczos` by default), not point-sampled.
- Check the cropped result at the delivery size for tangents, cut-off heads and text too near the edge, and for each aspect ratio you deliver, not once.

## Warp by inverse sampling

`geometry_transform.py warp --input in.png --out out.png (--matrix m.json | --values a,b,c,d,e,f | --pairs pairs.json --model homography) --size 1920x1080 --filter bilinear --boundary transparent --supersample auto --aux matte.png=matte_warped.png`

- From correspondences: `--pairs` holds source and destination points, and `--model` is `similarity` (rotation, uniform scale, translation: two points), `affine` (three points: adds shear and non-uniform scale) or `homography` (four points: perspective). More points than the model needs are fitted by least squares, and the report gives the residual at every point, so a wrong correspondence shows up as one large residual. Use the simplest model that fits; a homography on points that are not coplanar fits the points and nothing else.
- Resampling: `bilinear` is the default, `cubic` is sharper with slight overshoot, `nearest` is for categorical data (IDs, masks you will threshold, pixel art). `--supersample auto` raises the sampling when the map reduces the picture below about three quarters of its size, so thin lines do not alias; the report says what was chosen.
- Inspect the warped boundary and scale: the report lists the minimum and maximum local scale and how much of the output reads the source. A very small scale means aliasing risk; a large one means blur; a partly empty output means the transform moved the picture off-canvas.
- `--aux matte.png=matte_warped.png` warps a matte, depth or ID pass alongside with the same map, so layer and matte stay together. `--aux-filter` chooses the resampling for these passes: `nearest` (the default) for IDs, `bilinear` for mattes.
- `geometry_transform.py pin --layer logo.png --corners "x,y;x,y;x,y;x,y" --plate p.png --out comp.png` is the same projective map with the corners given directly (clockwise from top-left, in plate pixels); `--holdout m.png` keeps a foreground matte in front of the pinned layer. Corners listed out of order fold the layer and are reported. Along a tracked shot, give the corners in the reference frame and `--track track.json`, see the tracking reference.

## Displacement fields

A displacement field moves each pixel by a vector. It communicates heat shimmer, liquid, signal glitch, shockwave or a bend, and it is controlled by four decisions you should state: the coordinate scale (how large the features of the field are), the amplitude (how far pixels move), the time behaviour (how it evolves) and the boundary behaviour (what happens at edges and at occlusions).

`geometry_transform.py displace --input in.png --out out.png --procedural ripple --amplitude 6 --scale 40 [--frames 24 --out-dir d/ --speed 1.5] [--protect m.png] [--falloff m.png] [--envelope "0:0,6:1"]`

- Sources: `--field f.png` (a vector field, or `--field-mode gradient` to displace along an image's gradient), `--procedural noise|waves|ripple|heat`, or `--mesh mesh.json`.
- `--protect` is a matte where nothing moves (the face, the text, the landmark that must stay readable); `--falloff` is a matte that scales the displacement softly; `--envelope "0:0,6:1"` sets amplitude by time (frame:gain pairs), so an effect enters and leaves smoothly.
- Watch the folding warning. A field folds the picture over itself when its gradient exceeds about one pixel per pixel (amplitude times frequency too high): content doubles and tears. Reduce amplitude or increase scale. Waves that displace transversely fold sooner than a ripple of the same amplitude.
- Edges: boundary pixels pull in the edge colour (`edge`) or empty space (`transparent`); occluders that must stay in front go in a protect matte, or the effect is composited behind them.
- Sequence output moves the field over time at `--speed`; animate at the same frame rate as the rest of the shot and judge it in motion. A stepped (held) cadence reads as a different effect from a continuous one.

## Lens distortion round trip

Composite in rectilinear space, then put the lens back, so added elements share the plate's distortion, grain and edge softness.

1. Get the lens model (Brown-Conrady: radial k1 to k3, tangential p1 and p2, principal point and focal length in pixels): from calibration (`--params lens.json` or `--k1 -0.1 --k2 ...`) or estimate it from lines that should be straight: `geometry_transform.py lens estimate --lines lines.json --params-out lens.json [--fit-k2] [--tangential]` (the more lines across the frame, the better; a lens with only `k1` needs very few).
2. `geometry_transform.py lens undistort --input plate.png --out flat.png --params lens.json --overscan 1.1` remaps to rectilinear. Overscan keeps the corners that straightening pulls inward; add `--params-out flat.json`, which records the model with the plate size for the redistort.
3. Do the composite (track, pin, effects) on the flat frames.
4. `geometry_transform.py lens redistort --input comp.png --out final.png --params flat.json` reapplies the same model and crops back to the plate size stored there (`--original-size WxH` gives it when the parameters lack it). If you must keep the plate untouched, redistort only the elements and composite them over the original plate.

The inverse of the polynomial is solved numerically and the report warns when a radius has no valid inverse: beyond it the distortion folds, so crop inside it.

## Register two pictures

- Without features, `registration_flow.py estimate --a a.png --b b.png --model translation` finds a shift by phase correlation to sub-pixel precision; `--model similarity` adds rotation and scale (Fourier-Mellin). It writes a matrix that `geometry_transform.py warp` reads, the aligned frame and a difference picture. Use `--region x,y,w,h` to align on a part of the frame.
- With features, `registration_flow.py register --a a.png --b b.png --model homography --threshold 1.5` tracks corners from A into B, checks them forward and backward, fits the model robustly (RANSAC) and refits on the inliers. Read the inliers, the residuals and the tile grid (`--tiles 6`): tiles the model leaves misaligned are parallax, moving subjects or a model that is too simple. Do not accept a registration only because the average residual is small; look where it is large.
- Registration is a measurement. Warp with its matrix and check the difference picture; an alignment that leaves structured residue (edges ghosting in one direction) has the wrong model.

## Orientation and metadata

`geometry_transform.py orient --input photo.jpg --out upright.jpg --policy strip-location`. Cameras store a rotation tag instead of rotating the pixels, and tools disagree about honouring it. `orient` applies it to the pixels and resets the tag, so pixels and metadata cannot contradict each other. The policy sets what else travels: `keep` (all metadata, with a warning if it holds a location), `strip-location` (the default: drops GPS and XMP, keeps the colour profile), `profile-only` (the colour profile alone) or `strip-all` (nothing). Pick the policy for the delivery, and never publish a photograph with location metadata by accident. Check the written file, not the report: view it in the tool that showed it sideways and in the delivery host, and read its header back (`sequence_qc.py inspect --input upright.jpg`) to confirm which metadata travelled.

## Surfaces, grids and conversions

- **Corrections that must not break the take.** Apply a correction non-destructively on a layer with a defined falloff in space and time (`displace --falloff`, `--envelope`) and a limited scope (a camera, a shot), then test its entry and exit, neighbouring poses and anything downstream. If the same correction keeps being needed, move it into the asset or the rig.
- **Coordinate conversions.** Between units, handedness and axis conventions, apply one deliberate basis change once (a `flip` or a matrix in a `matrix` spec), not a series of per-object fixes by eye, and check orientation, scale and nested motion afterwards.
- **Discrete raster grids.** A logical grid, its backing store, the display size, the device density and the input coordinates are separate things. Choose the scaling by the content: nearest for categorical or pixel art, filtered for continuous tone; test fractional scales and translation phase (`warp --filter nearest` against `bilinear`), and responsive sizes.
- **Shape morphs and glyphs.** Make the correspondence purposeful: map counters, joins, strokes and terminals so important contours, holes and landmarks stay readable through the in-between states. Where no continuous correspondence is usable, use a cut or a match, or a staged change.
- **Projected and installed content.** Inspect from the real viewing positions on the real surface under the expected light, and revise scale, contrast or placement where the physical presentation removes cues. To map moving content onto a measured surface, survey the geometry, the outputs, the viewing zones and the occlusions, establish the content-to-surface mapping as a matrix or four-point homography (`warp --pairs`, `pin`), calibrate and version the warp and blend and the seam treatment, and keep the calibration assumptions (the JSON matrices and the measurements) with the output so it can be rebuilt.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| picture rotates about the wrong point | pivot omitted | set `about` |
| rotation turns the wrong way | clockwise convention mismatch | check with `points` |
| aliased thin lines after a reduction | no supersampling | `--supersample auto`, a good filter |
| displacement tears or doubles content | field folds | lower amplitude, raise scale |
| composite does not share the plate's distortion | composited in rectilinear space, not redistorted | redistort the composite |
| aligned frames ghost at one side | model too simple, or parallax | homography or per-region registration |
| photo appears sideways in one tool | orientation tag left on | `orient` |

## Completion checks

- [ ] Origin, order and rotation direction are stated and verified on known points.
- [ ] Reductions used a filter, and the warped boundary and scale were inspected.
- [ ] A displacement stated its scale, amplitude, time and boundary behaviour, and shows no folding.
- [ ] Lens work round-tripped: undistort, composite, redistort.
- [ ] Registration residuals were read as a map, not only as an average.
- [ ] Metadata and stored pixels agree.
