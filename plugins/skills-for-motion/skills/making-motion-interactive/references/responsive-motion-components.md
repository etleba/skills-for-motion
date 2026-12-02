# Responsive Motion Components

> **Load when:** the same animated component must work across sizes, orientations, densities, input modes and containers; when a layout change happens while something is moving; when a pixel grid or canvas has to line up with the display and the pointer; when text direction changes; or when choosing how a component's images and resources travel with it.

A responsive component is not the desktop animation scaled down. It keeps the relationships that carry meaning and lets everything else change.

## 1. Decide what must hold at every size

List the invariants: semantic order, the focal object, edge and baseline anchors, safe areas, interaction targets and the settled state. Everything not on the list may change: composition, trajectory, distance, even which elements move. Write coordinates in component or container terms, not viewport paths, so the motion follows the component when it is placed elsewhere.

## 2. Build a family of variants

Treat the component as a family with a shared anatomy and a few deliberate variants: size, orientation, density, input mode (pointer, touch, keyboard) and function. Make the parts interoperable so variants can be composed, and design the connecting pieces (corners, joins, transitions between sizes) rather than leaving them to fall out of the layout. Vary sequence and context so repetition does not become monotony, and reserve a unique structure for the element that needs emphasis. If a motion only works at one size, it is a variant, not a responsive behaviour.

## 3. Choose what the scaffold does during motion

Define the margins, modules, baselines, alignment families and spans, then decide whether the scaffold stays fixed while content moves, moves with it, deforms, or changes state. A fixed scaffold makes motion readable as content passing through; a moving one needs a reason. Build a spacing vocabulary from the content and type rhythm: one distance for internal padding, another for related items, another between components, another between regions. Compare linear, hybrid and geometric progressions, and keep explicit exceptions where optical alignment or grouping needs them. Re-evaluate the relationships after the layout reflows; a vocabulary tuned at one width can collapse at another.

## 4. Respond when layout changes mid-motion

On resize, a breakpoint, an orientation change, a font load, zoom or dynamic content:

- recompute target geometry from the new layout;
- decide per event whether to retarget smoothly (when the component is visible and moving), snap (when it is hidden or the change is large), or restart (when the sequence no longer makes sense);
- keep the current state valid: do not leave a transform computed from old dimensions.

Observe the container, not the window, for component-level behaviour, and dispose observers, timers and animation handles when the component is torn down.

## 5. Make direction follow the reading direction

Build layout and movement from logical directions (start and end, not left and right), with explicit exceptions for things whose direction is spatial, physical or conventional: a clock hand, a map, a chart's time axis, a media scrubber, a play symbol. Test content that mixes directions, and the real behaviour of back and forward, progress, carousels and panels in a right-to-left locale. Reflecting a finished layout is not enough: content order, entry and exit directions, navigation state and directional symbols must agree, while elements with a fixed meaning keep their direction.

## 6. Line up a pixel grid with the display and the pointer

A canvas or pixel-art surface has four sizes that must be reconciled: the logical grid, the backing store, the size it is displayed at in CSS pixels, and the device pixels that results from the pixel ratio. A pointer arrives in CSS pixels and must be converted with the same origin and scale as the drawing.

Run `python scripts/input_motion_map.py spec.json` with a `raster` block (`logical_w`, `logical_h`, `css_w`, `css_h`, `dpr`, `backing_w`, `backing_h`, `filter`, `origin_css`). It reports device pixels per cell, the widths nearest-neighbour scaling gives each cell, a backing store that the browser would resample, an origin that falls between device pixels, and whether a pointer in a cell maps to that cell.

- Prefer an integer scale and an origin on a whole device pixel. Otherwise the cells are replicated unevenly (some 3 pixels wide, some 4), and the grid shimmers when it moves.
- Size the backing store to the device pixels and scale the drawing by the pixel ratio; do not let the browser stretch a small store.
- Choose the filter from the artwork: nearest for categorical cells and crisp pixel art; smooth for continuous images; and say which was chosen.
- Test a fractional scale, a translated origin and responsive geometry, not only the default.
- Render each supported size and density at its native scale and inspect stems, diagonals, counters and edge colour fringes. Choose the fix per size: simplify, fit to the grid, change the antialiasing, or use a fixed-size raster.
- Move thin features through hard pixel phases, rotations and scales at the native frame rate. Tell coverage shimmer (the line's brightness changes as it crosses pixels) from ghosting (temporal history leaves a trail), and correct width, frequency, contrast, timing, path, blur or sampling, then retest the same move.

## 7. Choose the camera for the depth you want read

In an interactive scene choose perspective or orthographic projection by the depth and scale reading you want, and set field of view, filmback, framing and subject distance together. Moving the camera, changing the focal length and changing the orthographic scale are three different edits with different parallax. When the aspect ratio changes, decide whether the vertical or the horizontal field of view stays fixed from what must remain in frame, and test the extremes.

## 8. Control external media and resources

- For an SVG, image or video that a component embeds, give the host a play, pause, reduced-motion and inactive control when the inner document's own behaviour cannot be relied on, and pause offscreen or hidden media, resuming from a deterministic state.
- Choose linked or embedded resources by the renderer and delivery host, resolve paths the same way everywhere, and inline or package every dependency a portable component needs. Size raster images for the largest on-screen sampling footprint (the biggest layout size times the highest pixel ratio, including zoom).

## 9. Keep list markers honest

A marker earns its place by telling items apart or by signalling a repeated useful action. Test the list with markers removed; where they only add noise, remove them, or change them so they carry the distinction (status, type, change since last visit). Animated marker changes should explain a change, not decorate a row.

## 10. Test a viewport matrix

Exercise narrow and tall, wide and short, high pixel ratio, zoom and representative content variants, then check document overflow and the containment of targets, not only element bounds. Capture each case with `python scripts/browser_frame_capture.py capture --url page.html --out-dir frames --times 0,300,600 --viewport 360x640 --dpr 3` and look at the frames. Measure performance on the real component path.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| A desktop path squeezed into a phone layout | Uniform scaling | Redesign the path for the invariants |
| Motion keeps heading for old coordinates after resize | Stale geometry | Recompute and retarget on resize |
| Pixel grid shimmers while moving | Fractional device scale or origin | Integer scale, whole-pixel origin |
| Click lands one cell off | Pointer converted differently from drawing | Use the same origin and scale |
| Right-to-left layout has arrows pointing the wrong way | Reflection without semantics | Use logical directions with exceptions |
| Embedded animation ignores reduced motion | Relies on inner CSS | Host-level control |
| Observers and loops outlive the component | No teardown | Dispose on removal |

## Completion checks

- [ ] Invariants and the properties allowed to change are listed.
- [ ] Variants share an anatomy and have designed joins; no variant is a scaled copy.
- [ ] Active motion survives resize, breakpoint and orientation changes.
- [ ] Layout and motion use logical directions, with listed exceptions.
- [ ] A raster surface has an integer scale or deliberate resampling, a matching backing store and a correct pointer mapping.
- [ ] External media can be paused and reduced from the host; observers are disposed.
- [ ] A viewport matrix was captured and looked at.
