# SVG Layers, Reveals and Vector Motion

> **Load when:** you are splitting an SVG logo into animation layers, drawing a mark on, revealing it through a mask, building a self-contained SVG animation from a timeline, animating the parts of a wordmark, hiding a reset, adding a trail or a clone, capturing a browser animation at controlled times, or shrinking an animated SVG.

Keep the artwork intact and move copies of its parts. Verify every operation against the original at pixels.

## 1. Split a mark into layers

`scripts/svg_mark_layers.py split MARK.svg --outdir layers --by drawables --size 256`

Each layer is a complete SVG: the root with its viewBox, size and namespaces, every `<defs>` and `<style>` block, and only the pruned branch of the original tree that leads to the layer. The ancestors that carry transforms, inherited fills, classes, clip and mask references stay as they were, so styling and alignment cannot drift. `layers.json` records each layer's bounds, area and two pivots (`pivot_bbox`, `pivot_optical`).

Choose the unit with `--by`: `drawables` (each path or shape), `groups` (each top-level element) or `ids --ids a,b,c` (the named elements are layers; the drawables between them stay together as residual layers, so paint order is preserved).

Then the tool renders the original and the stacked layers at the same size and compares them. It passes only when no pixel differs by more than `--tolerance` (default 2 of 255). A fail usually means an ancestor effect applies across layers: group opacity over overlapping children, a mask or clip on a group, a blend mode. Split by `groups` so the effect stays inside one layer, or move the effect onto each layer. After editing layer files, run `svg_mark_layers.py verify MARK.svg --manifest layers/layers.json`.

What the check does not see: live `<text>` (not rendered here, so those layers are outside the pixel check and the report says so), `<image>`, filters, patterns and markers.

Choosing text treatment: live text stays editable and searchable but renders with the viewer's font, so it needs the font and a licence for the delivery; outlined geometry looks the same everywhere and loses selection; a raster is a last resort. Never redraw text as a stand-in for the logo's lettering (a different face and wrong spacing appear); extract it from the logo. Shape text with the correct script and language behaviour before choosing the animated unit, preserving joins, marks, reordering and permitted breaks, and have a native reader check it.

## 2. Draw a mark on

`scripts/mark_motion_builder.py stroke-reveal --input MARK.svg --output reveal.svg --route stroke --engine smil --duration 0.8`

Draw-on dashes a path by its real length. The tool normalises each path with `pathLength="1"`, so the recipe is independent of geometry, and offsets the start by half the stroke width so a round cap does not leave a dot before the draw begins. Three routes, because a filled glyph is not a stroke:

| Route | Use for | How |
|---|---|---|
| `stroke` | marks with live strokes | dashes the existing strokes |
| `outline` | filled shapes | traces the outline (`--outline-width`), then fades the fill in over `--fill-after`, then removes the trace |
| `mask` | filled glyph or wordmark | uncovers the artwork with a stroked centreline you supply (`--centreline "M..."`); width defaults to the artwork's thickest part times 1.15, or set `--mask-width` |

A centreline can come from `mark_raster_trace.py analyse --skeleton --centreline-out`. Control traversal (`--order document|reading|length`), start delay, `--stagger` between shapes, and the easing. The tool checks the settled state equals the artwork; a mask that does not uncover everything fails with the reason. Do not draw on a compound path with several subpaths and expect a single sweep: each subpath draws at the same time, so split it.

Direction follows reading direction for text, with exceptions for marks with an intrinsic direction (a media control, an arrow, a logo): do not mirror those for right-to-left layouts.

## 3. Build a sting from a timeline

`scripts/mark_motion_builder.py sting --timeline sting.json --output sting.svg --engine smil` writes the animation; `render --timeline sting.json --frames-dir frames --fps 30 --size 256` writes PNG frames and `frames.json`. The format is `assets/sting-timeline.schema.json`: layers picked by element id, each with tracks of keyframes (`opacity`, `translate`, `scale` as one number or `[x, y]`, `rotate` in degrees, `reveal` 0 to 1) and a pivot (`optical` by default, `bbox`, or `[x, y]`). Easing is a name or four cubic-bezier numbers and belongs to the segment that starts at its keyframe.

- **Settled first.** The last keyframe of every track must be the artwork's own state (opacity 1, translate 0, scale 1, rotate 0, reveal 1). The base attributes of the SVG are the final state, so a host that does not animate, a screenshot and the end of the animation agree. The tool warns when a track ends elsewhere and `render` fails if the last frame differs from the artwork.
- **SMIL or CSS.** SMIL runs in an SVG used as an image and needs no script, but ignores reduced-motion preferences and cannot overshoot in `keySplines` (the tool samples an overshoot into short linear steps and clamps a zero scale to 0.001, which some engines drop). CSS keyframes honour `prefers-reduced-motion` (the output carries the rule) and keep exact curves, but some hosts sanitise styles. Test the real host.
- **Check against the browser.** The Skill's frames come from its own renderer. For a browser check seek the animation at fixed times after load: for SMIL call `svg.pauseAnimations()` then `svg.setCurrentTime(t)`; for CSS pause the animation with a negative `animation-delay` of `t`. Use a fixed viewport, seed any randomness before the scene starts, and wait for the frame to complete before capturing.
- **Another aspect.** `--svg variant.svg` points the same timeline at another SVG with the same element ids, for example a recomposed aspect-ratio variant.

Craft decisions inside the timeline:

- **Stagger.** Offset related parts by a meaningful order or origin; cap the total by shrinking the per-item delay as the count grows; check when content becomes readable.
- **Paths.** Build motion from real pivots, articulated chains or an intended graphic trajectory. Keep the path shape separate from progress along it, and inspect the screen track for kinks, pivot drift or unreadable projection.
- **Groups.** Parts that move with shared speed, direction, easing, origin and offset read as a group; give separate groups different values, and do not let adjacent parts group by accident.
- **Wordmark.** Decide the wordmark's semantic, graphic, temporal, construction and delivery roles together, and compose mark and type around the intended dominant event so the type is not pasted on afterwards. Start from the largest meaningful unit (the word, then the syllable or letter) and add smaller articulation only where it improves the performance without breaking reading. Plan when the word becomes identifiable and where reading recovers, and while the word is illegible keep the name available another way (the symbol, a sound, a caption). Letterforms can act as masks, depth planes, image frames or transition boundaries rather than only sitting over imagery: use one when the word must hold the footage or lead into the next shot, keep the counters and joins that identify each letter open in every frame, and check the word still reads at the frame where the imagery inside it is busiest. Choose one dominant relationship (grammatical or conceptual) and express it through the type's behaviour. Keep icon and text timing coordinated by intent: together reads as one unit, a staggered arrival lets the symbol act before the name.
- **Masks and clips.** An animated mask or clip needs an explicit coordinate space, edge behaviour and relation to the content; inspect intermediate frames and boundaries.

## 4. Echoes, clones and resets

- **Trails.** Build an echo from prior states of the subject, controlling sample age, count, spacing and decay; keep the history and output cost bounded. A few decaying copies read as speed; many read as duplicate identities.
- **Clones** that multiply or distribute a mark need clear source and destination identities and must resolve into meaningful end states.
- **Resets.** Hide a needed reset behind real cover and restore every dependent state before it becomes visible again; check the whole frame, including shadows, reflections, trails and labels.
- **Entrance and idle.** Separate a one-time entrance from a repeatable idle segment, define the bounds of each and the position, velocity and visual state at the handoff, and deliver them in a form the host can play as segments.

## 5. Self-contained and diagnosable

A declarative SVG animation needs no script: bind attributes or transforms to an explicit duration, value list and interpolation, set base geometry and readable content for hosts that do not animate, choose repetition and end-state behaviour, and remember that SMIL defaults to linear interpolation, not CSS's ease. Choose linked or embedded images for the real renderer and host, resolve paths consistently, inline what must travel, and size any raster for its greatest on-screen footprint.

When a browser transition misbehaves, trace it through the trigger, the resolved property values, the animatable interpolation, the element's lifetime and any competing property writers, using the actual timeline and computed styles. Correct the responsible trigger, cascade, transform composition, visibility or fill behaviour.

## 6. Shrink without changing the result

`scripts/svg_mark_inspect.py MARK.svg` reports node counts and removable nodes. Remove unused definitions and metadata, reuse shapes, round coordinates to the precision the size needs, simplify paths where the silhouette does not change, and drop redundant keyframes. Compare the render of the optimised file against the retained original (`render` on both, or `svg_mark_layers.py verify`) and check timing is unchanged.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| The stack differs from the original | group opacity, mask or blend crossing layers | split by groups |
| A dot appears before the draw starts | round cap at a zero-length dash | use the tool's offset, or a butt cap |
| The mask leaves part of the glyph unrevealed | centreline too far or width too small | widen or add centreline |
| Animation ignored by a host | keySplines overshoot or zero scale in SMIL | use the timeline output or CSS |
| Final frame differs from the artwork | a track ends off the settled value | end every track on identity |

## Completion checks

- [ ] Layers were split without changing styles or alignment and the stack was verified.
- [ ] Draw-on uses real path lengths, and the settled state equals the artwork.
- [ ] The timeline ends on the artwork's own values and was checked against a browser at fixed times.
- [ ] Resets, trails and clones are bounded and covered.
