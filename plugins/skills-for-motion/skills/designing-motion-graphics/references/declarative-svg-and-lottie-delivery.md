# Declarative SVG and Lottie delivery

> **Load when:** delivering small vector animation where scripts cannot run, as self-contained SVG with SMIL or as a Lottie file; deciding whether images are linked or embedded; splitting an entrance from an idle loop; checking that a delivered file still plays after it is moved.

## Contents
- Declarative SVG animation
- Lottie assembly
- Linked or embedded resources
- Entrance and idle segments
- Test in the real host
- Failure signatures
- Completion checks

## Declarative SVG animation

SMIL binds an attribute or transform to a duration, a value sequence and an interpolation, inside the file, so a small vector animation survives where JavaScript is not allowed (an SVG shown through an image tag, a README, a sandboxed embed). Author it so the file is true even when nothing animates:

- **Base state is the final state.** The element's own attributes hold the settled values; the animation starts from the earlier values and ends on them. A host that ignores SMIL, a screenshot and the end of the animation then agree.
- **Start at 0 s and hold through keyTimes.** An offset `begin` shows the base value first, then jumps to the start value. Put the delay inside the track instead: values `0;0;1` with keyTimes `0;0.33;1` and `begin="0s"`.
- **Check the counts.** `keyTimes` has one entry per value, starts at 0, ends at 1 and does not decrease; `keySplines` has one entry per interval; every spline value lies in 0 to 1, so an overshoot easing cannot be written as one spline (add an explicit overshoot keyframe, or use CSS where it is allowed).
- **Defaults differ from CSS.** SMIL interpolates linearly unless `calcMode="spline"`, and its splines are cubic-Bezier handles, not the CSS keyword defaults. Give every track an explicit easing, and coordinate separate attribute and transform timelines instead of assuming their defaults match.
- **Choose repetition and ending deliberately.** `fill="freeze"` holds the end; `repeatCount="indefinite"` suits only a process that is truly continuing. A finite animation that settles is safer.
- **One transform animation per element, nested for more.** An `animateTransform` replaces the transform attribute, so combine translate, scale and rotate by nesting groups, each with its own timeline.
- **Keep a still partner** for hosts that cannot stop an embedded animation (see the reduced-motion reference).

`python scripts/motion_graphics_builder.py smil spec.json --output anim.svg` writes this. The spec holds a `viewBox`, a `title` and `description` (the accessible name), and elements, each with a `tag` (rect, circle, ellipse, path, g, text, line, polygon, image, use), `attrs`, optional `text` and `tracks`:

```json
{"viewBox": [0, 0, 200, 100], "title": "Box slides in",
 "elements": [{"id": "box", "tag": "rect", "attrs": {"x": 10, "y": 10, "width": 40, "height": 40, "fill": "#e11d48"},
   "tracks": [{"attribute": "opacity", "values": [0, 1], "dur": 0.4, "begin": 0.2, "ease": "ease-out"},
              {"type": "translate", "values": ["-40 0", "0 0"], "dur": 0.5, "begin": 0.2, "ease": "out-cubic"}]}]}
```

A track has `attribute` or `type` (translate, scale or rotate), `values`, optional `times` (0 to 1), `ease` (one name for every interval or a list with one per interval), `dur`, `begin` and `repeat`. The builder sets each animated attribute to its last value, folds `begin` into keyTimes, nests transform groups, writes the accessible name, reports the total time, and notes any repeat-forever track and any easing that cannot be written as keySplines. `scripts/svg_path_inventory.py` re-checks keyTime and keySpline counts on the written file. `morph`, `reveal` and `clone` in the same script write SMIL by the same rules.

## Lottie assembly

A Lottie file is a JSON description of layers with frame-based keyframes, rendered by a player; JSON that parses is not evidence that a layer, easing or image will render. Assemble it from a readable spec and then check it:

1. `python scripts/lottie_assemble.py build spec.json --output title.json [--assets-dir out]` converts a spec in seconds and pixels (checked against `assets/lottie-spec.schema.json`) into Lottie: layers (shape, image, solid, null) listed bottom to top and written top first, parents, anchor, position, scale (as a multiplier), rotation, opacity, in and out points, per-interval easing converted to keyframe handles (`hold` becomes a hold keyframe), shape items (rect, ellipse, path from SVG path data, polystar) with fill, stroke and trim, and image assets linked or embedded. Times become frames at the frame rate, and the report says when a time falls between frames.
2. `lottie_assemble.py check title.json [--loop]` checks required fields, layer and keyframe times against the composition, easing handles in range, image assets and parents (missing, cyclic), linked asset files that do not resolve from the JSON's folder, embedded images that are very large, and features players support unevenly (expressions, effects, masks, mattes, text, 3D, precompositions, blend modes). `--loop` flags a property that ends away from where it started.
3. `lottie_assemble.py render title.json --out-dir frames --times 0,0.4,1.0` draws shape layers with rect, ellipse, path, fill, stroke and trim, layer and group transforms, parents and opacity, so you can see what was assembled. It is not a player and draws no image layers, expressions, effects, mattes, masks or text; a render that looks right does not clear the player test.

Map geometry carefully: anchor points set the pivot of scale and rotation, position is the anchor's place in the parent, scale and opacity are percentages in the file, and a child's transform is relative to its parent. Use shape layers for simple geometric logos, text as shapes, draw-on (trim path), and to avoid image dependencies and large files; use image layers for photographs, complex gradients and artwork that must stay exact. A background shape with a foreground image is a common mix. Keep layers few, reuse assets, round values to two or three decimals, and make a perfect loop by matching the first and last keyframe values.

## Linked or embedded resources

Choose by the renderer and the delivery host. Link images while developing and rendering: files stay small, errors are clearer, and renderers with limits on embedded images (large base64 can crash or stall some of them) keep working. Embed for distribution when the artwork must travel alone, accepting about a third more bytes, duplication when an image is used twice, and decoder behaviour. A valid animation can still show missing or soft imagery after relocation, so resolve paths consistently and package or inline every dependency the target needs.

`python scripts/svg_resource_pack.py check anim.svg --output-size 300x200 --dpr 2` lists every image, external `use`, stylesheet `url()` and font; whether each is embedded, linked, remote or missing from the file's folder; and for rasters the pixels available against the pixels the display needs (size on screen after the viewBox scale and ancestor transforms, times the device pixel ratio). Size raster assets for the largest on-screen footprint they must cover: under 0.9 of that is soft, over 3 times is waste. `svg_resource_pack.py inline anim.svg --output packed.svg --format webp --quality 80 --max-bytes 500000` writes a self-contained copy with each linked raster downscaled (never enlarged) to that footprint and re-encoded, and reports bytes before and after. Where one image repeats, place it once inside `defs` and `use` it. A font loaded by URL will not load in an image-embedded SVG; convert text to outlines or embed a subset. For Lottie, the same rule applies to `assets`: link while developing, and embed small images for distribution.

## Entrance and idle segments

Repeating a whole animation replays its entrance. Separate a one-time entrance from a repeatable idle segment: define each segment's bounds and the position, velocity and visual state at the handoff, so the idle starts exactly where the entrance ended, with no jump and no sudden change of speed. Then either configure the player's segment behaviour (play the entrance once, loop the idle range) or deliver the parts as separate files or compositions the host can play as intended. Check the idle's own seam (`lottie_assemble.py check --loop`) and keep the handoff state equal in both.

## Test in the real host

Render or play the delivered file where it will live, at fixed times: pause SMIL and seek (`setCurrentTime`) in a browser to step through, and step a Lottie in the actual player. Check the settled still, the first frame, the end, a delayed track at its delay, and the behaviour when the host does not animate. State which hosts, players and devices were not tested.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Final state flashes, then the animation starts | offset `begin` | hold the first value through keyTimes |
| Different state in a host that ignores SMIL | base attributes not the final state | set base to the end |
| Easing looks different from the design | CSS defaults assumed | set `calcMode="spline"` and keySplines per interval |
| Overshoot easing ignored | handle outside 0 to 1 | explicit overshoot keyframe |
| Imagery missing or blurred after moving the file | linked path or under-sampled raster | `svg_resource_pack.py check`, then inline or ship together |
| Lottie renders in one player not another | unsupported feature or large embedded image | `check`; remove the feature or test the target |
| Idle loop jumps | seam or handoff mismatch | match first and last values and the handoff state |

## Completion checks

- [ ] The base state equals the final state, and delays are held through keyTimes.
- [ ] Every track has an explicit easing; keyTimes and keySplines counts were checked.
- [ ] Each image is linked or embedded on purpose and sized for its largest on-screen use.
- [ ] Entrance and idle share a handoff state; the loop seam was checked.
- [ ] The file was played in the real host, and untested hosts are named.
