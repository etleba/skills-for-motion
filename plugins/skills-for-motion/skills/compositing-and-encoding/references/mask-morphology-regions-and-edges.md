# Mask Morphology, Regions and Edges

> **Load when:** cleaning, growing, shrinking, filling or outlining a mask; counting, keeping or tracking separate regions; getting a contour for vector or geometry use; thinning a shape to a centreline or thickening one without merging; finding line ends, junctions or corners; finding edges, lines or circles in a frame; edge maps that flicker; busy detail competing with the focal read.

## Contents

- Read the mask before operating on it
- Clean, grow and shrink
- Fill holes without losing counters
- Regions: count, keep, track
- Contours, hulls and outlines
- Skeletons, thickening and hit-or-miss
- Edges, lines and circles
- Edge maps in motion
- Where detail piles up
- Failure signatures and corrections
- Completion checks

## Read the mask before operating on it

- Masks are read from alpha when present, otherwise from luminance (`--channel` chooses), and thresholded at `--threshold` (default 0.5) unless `--grey` keeps the soft values. Binary operations discard antialiasing: after a binary clean-up, restore a soft edge by feathering or by guided refinement against the plate (see the matte reference), or work in grey morphology (`--grey`) when the soft edge must survive.
- Connectivity is a choice with consequences. Foreground connectivity 8 pairs with background connectivity 4, and the reverse. A diagonal line is one region under 8 and a chain of separate pixels under 4; a gap is closed or open for the same reason. Every report states the connectivity it used. Pick it by the shape: 8 for strokes and silhouettes, 4 for grids and pixel art.
- Structuring element sizes are in pixels at the mask's resolution; a radius chosen on a half-resolution preview is wrong at full size.

## Clean, grow and shrink

`mask_morphology.py morph --mask m.png --out o.png --op erode|dilate|open|close|gradient|clean --radius 2 --element disc|square|cross|diamond`

- Erode shrinks, dilate grows. Open (erode then dilate) removes specks and thin spurs smaller than the element; close (dilate then erode) fills small gaps and holes. `clean` runs open then close (`--first specks`, the default) or close then open (`--first gaps`). Remove specks first when noise is white dots on black, gaps first when the shape itself is broken.
- A disc is isotropic and the right default; a square favours axes and makes diamonds out of circles when repeated; a cross and a diamond are smaller steps for fine work.
- Size the element from the feature, not the picture: larger than the specks to remove, smaller than the thinnest feature to keep. Open with a radius that eats a one-pixel stroke deletes the stroke. Check the cleaned mask against the original: count regions and holes before and after (`components`) and view both over the plate; a stroke, counter or corner that vanished means the element was too large.
- The gradient (dilation minus erosion) is a band along every boundary and a quick edge-width probe.
- Isolated impulse specks inside a continuous tone are better removed with a median (see the denoising reference); morphology is for binary shapes.

## Fill holes without losing counters

`mask_morphology.py fill --mask m.png --out o.png --connectivity 8 --max-hole-area 0`

A hole is a background region not connected to the frame edge, under the connectivity that complements the foreground's. Filling everything also fills the counters of an O, the eyes of a mask and the gaps that make a mesh a mesh. Give `--max-hole-area` a pixel count to fill only holes smaller than that (scan dropout, key pinholes), and `--keep k.png` to protect holes you must keep.

## Regions: count, keep, track

`mask_morphology.py components --mask m.png --connectivity 8 --min-area 30 --keep-largest 1 --out kept.png --labels labels.png`

- The table gives each region's area, bounding box, centroid, perimeter and hole count. Use it to drop specks by area, to keep the subject (`--keep-largest`), to find where regions touch or split, and to count objects.
- Over a sequence (`--frames dir/`), regions are matched frame to frame and keep a persistent identity, so a blob that moves, merges or splits can be followed. Check the merge and split events: they are where identities swap.

## Contours, hulls and outlines

- `mask_morphology.py contours --mask m.png --json c.json --svg c.svg --simplify 0.75` returns ordered boundary points for every region and hole, outer boundaries one way round and holes the other, with a hierarchy. `--simplify` is a tolerance in pixels; raise it for clean vector output, lower it to keep detail. Use contours when a mask must become a path, a collision shape or a geometry cap. Check the output: overlay the SVG on the mask at full size, where its edges should sit on the boundary within the tolerance, and read the hierarchy, where every hole should sit inside its outer boundary and run the other way round.
- `mask_morphology.py outline --mask m.png --out o.png --width 4 --side outer|inner|centred --colour "#ffffff"` makes a border of exact width. The distance is measured to the sub-pixel contour, not to the pixel staircase, so the width stays true on curves. Choose the side by where the line should sit relative to the shape (outer keeps the mark's size, centred straddles it, inner stays inside). Width, holes, joins and thin features decide whether the result keeps the mark: a border wider than a thin feature's width fills it in.
- The outline is a separate layer, so it can be retimed, recoloured and composited independently (silhouette outline, ghost wordmark, edge treatment).
- `mask_morphology.py hull --mask m.png --out o.png --per-region` rasterises the convex hull of the whole mask or of each region and reports the area it adds. The added area is the bridged concavities; compare it with the use (label placement, a crude collision proxy, a quick garbage matte) before accepting it.

## Skeletons, thickening and hit-or-miss

- `mask_morphology.py skeleton --mask m.png --out o.png --method zhang|medial --prune 4 --radius-out r.npy` thins a shape to one-pixel centrelines. Zhang-Suen is the classic fast two-pass thinning; `medial` is a distance-ordered, topology-preserving thinning that can also write the local radius, which is the stroke width along the path. Spurs from rough edges are normal; `--prune` removes branches shorter than a length. Pick the definition for the task: a centreline path for a stroke reveal, a graph for branching analysis.
- `mask_morphology.py thicken --mask m.png --out o.png --radius 3` grows a shape ring by ring and only adds a pixel when it keeps the topology: separate regions never merge and holes never close, which dilation does not promise.
- `mask_morphology.py hitmiss --mask m.png --pattern endpoints|branches|isolated|corners|"1x0,111,x0x"` finds a 3x3 neighbourhood pattern: `1` must be foreground, `0` background, `x` anything, rows separated by commas, matched in four rotations. Run it on a skeleton to locate stroke ends and junctions. The pattern is local: apply it at the scale where strokes are one pixel wide, thin first, and it does not know about size.

## Edges, lines and circles

The picture is reduced to luminance of its code values (0 to 255) before edge finding, an analysis that constraint 1 allows on code values; record it with the thresholds.

| Need | Command | Notes |
|---|---|---|
| gradient magnitude and direction at a chosen scale | `edge_detect.py sobel --input f.png --out mag.png --npy dxdy.npy --sigma 1.5` | `--sigma` smooths first, which sets the scale of the edges you see; the .npy holds the components for orientation work |
| thin, connected edges | `edge_detect.py canny --input f.png --out edges.png --sigma 1.0 --low 50 --high 150` | thresholds are on the 0 to 255 gradient scale; hysteresis keeps weak edges only when they connect to strong ones; `--l2` uses the true Euclidean norm |
| edges as zero crossings of a second derivative | `edge_detect.py laplacian --input f.png --out log.npy --crossings zc.png --sigma 2 --min-slope 2` | closed contours; `--min-slope` rejects crossings with weak slope, which are noise |
| straight lines or circles | `edge_detect.py hough --edges edges.png --lines 10 --min-votes 50` or `--circles --radii 20:40` | feed it an edge map; the vote threshold is relative to the geometry's length; `--overlay over.png --input f.png` draws what was found |

Raise the scale (sigma) until the edges you want are the ones that survive; lower thresholds find more and more noise. Canny's two thresholds are a ratio of about 1 to 2 or 3.

## Edge maps in motion

An edge map computed per frame flickers where a gradient sits near a threshold. For sequences use `edge_detect.py canny --frames dir/ --out-dir edges/ --temporal-hysteresis`, which carries an edge across frames while the previous frame supports it. In a stylisation or level-of-detail switch driven by edges, give the switch-in and switch-out thresholds different values, attach to a persistent feature where one exists, or smooth the driving value, and test the camera and deformation paths that repeatedly cross the threshold.

## Where detail piles up

`edge_detect.py density --input f.png --out heat.png --window 15 --focus mask.png` maps how much edge energy each neighbourhood holds. Compare it with what should be important: a hot spot away from the focus is a competitor. Reduce it by simplifying that region (a local median or edge-preserving smooth from the denoising reference), lowering its contrast, or suppressing a redundant cluster of lines, and recheck that the focal read wins.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| a thin stroke vanishes after cleaning | element larger than the stroke | smaller element, or clean at the feature's scale |
| two shapes fuse after growing | dilation does not respect topology | `thicken` |
| every counter and gap fills | filling all holes | `--max-hole-area` or `--keep` |
| outline width varies on curves | measured to the pixel staircase | use `outline` (sub-pixel contour) |
| edges flicker | thresholds near a gradient | `--temporal-hysteresis`, separate in and out thresholds |
| contour has jagged detail | no simplification | raise `--simplify` |
| diagonal strokes break into fragments | connectivity 4 | connectivity 8 |

## Completion checks

- [ ] The threshold and the connectivity used are recorded.
- [ ] Element sizes were chosen from the feature scale at full resolution.
- [ ] Holes and counters that carry meaning survived filling.
- [ ] Regions were counted or tracked with their merge and split events checked.
- [ ] Edge scale and thresholds were set by looking at the result on representative frames, and sequences use temporal hysteresis.
