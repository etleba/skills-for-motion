# Parallax, Depth and Reveal

> **Load when:** layers or scene elements must move by different amounts to show depth (camera-linked, scroll-linked, pointer-linked or looping parallax), depth order must read consistently, something must be revealed from behind an occluder or across the frame edge, or type must sit in, on or in front of an image at different depths.

## Contents

- What parallax is for
- Depth must read the same way from every cue
- Displacement from depth
- Camera-linked parallax and the reveal budget
- Scroll-linked parallax
- Looping tiled layers
- Reveal across an occluder or the frame edge
- Type and graphics at depth
- Failure signatures
- Completion checks

## What parallax is for

Parallax is the relative shift of near and far things when the viewpoint moves. It earns its place when the viewer needs to feel space, separate a subject from its setting, or discover something that was hidden. Name the job before building layers: depth, separation, discovery, narrative progress through a scroll. A layered shift that does none of these is decoration that costs attention and comfort.

Parallax comes from the viewpoint moving. A pan, a zoom or a rotation about the camera centre moves every layer the same way and shows no depth at all; only translation does. If the shot must show depth, the camera has to translate, however slightly.

## Depth must read the same way from every cue

Viewers combine occlusion, relative size, haze, focus, height in the frame and motion. When these disagree, the stack reads as a flat sheet sliding or as a broken scene.

- Keep the depth order of occlusion, size, haze and speed consistent: the layer in front moves most, is largest for its type, is crispest or blurred consistently with the focus plane, and has the least haze.
- Keep haze as a depth cue on the layer that carries it. Cutting a layered still apart and re-grading each layer flat removes the cue; restore it as a per-layer contrast and colour lift towards the sky colour with distance.
- A layer that must stay readable (type, a face, a data mark) belongs on or near the reference plane, the plane that does not move relative to the frame, so its position stays predictable.
- Where depth of field is used as well (`lenses-depth-of-field-and-shutter.md`), the same depth must drive both the shift and the blur.

## Displacement from depth

For a pinhole camera translating by t sideways, a plane facing the camera at depth d shifts by t x fx / d pixels, where fx is the focal length in pixels. Shifts are therefore reciprocal in depth: halve the depth and the shift doubles. Layer speeds that do not follow this look like something else (a slide, a reflection) rather than depth. For a push of distance p, a layer at depth d is scaled by d / (d - p) about the frame centre: the nearest layers grow fastest, and a layer the push reaches is gone.

`scripts/parallax_layers.py displace` computes this exactly:

```
python scripts/parallax_layers.py displace --focal-mm 35 --resolution 1920 1080 --camera-move 0.6 0 -1.0 --depths 4 8 40 --fill-px 40 --reference-depth 8
```

`--camera-move TX TY TZ` is the camera's translation in its own frame; it looks down -Z, so a push is a negative TZ. The report gives each layer's `dx_px` and `dy_px` (at the depth the layer has after the move), its `scale` for a push or pull, the ratio to a reference depth, and `reveals_behind_px`: the relative shift between a layer and the one behind it at the frame centre, which is the width of newly exposed background the move opens. A push opens more towards the frame edges than at the centre. When the centre value exceeds `--fill-px` (the hidden-region fill each layer carries) it warns `disocclusion-exceeds-fill`.

The relation is exact for planes facing the camera. A tilted surface, such as ground, has a continuous range of depths; do not slice it into steps (the steps show as terraces). Build it as one tilted card in `scripts/layer_camera_render.py`, as described in `multiplane-stills-and-cutouts.md`.

## Camera-linked parallax and the reveal budget

1. Settle the largest camera travel the shot needs. This is the reveal budget.
2. Run `displace` for that travel at the layer depths. Compare `reveals_behind_px` with what each layer can hide.
3. Either shorten the move, give the layers more hidden-region fill, or restage so that the largest reveal falls on something plain. A gradient sky tolerates a long reveal; a face or type does not.
4. Build layers from the plate with `scripts/parallax_layers.py split` (see the multiplane reference) and render the real move with `scripts/layer_camera_render.py`, then watch the reveal at speed. The renderer reports `uncovered_fraction` per frame, the share of the frame no card covers.

Estimated depth (from a depth model, a painted map or a guess) is only as good as its edges. Check the cut edges at the largest shift: a halo of the old background on a foreground edge means the depth boundary sits inside the foreground, so feather or move the boundary.

## Scroll-linked parallax

A scroll-linked effect maps a scroll position to layer offsets through a stated progress interval. `scripts/parallax_layers.py scroll` evaluates it:

```
python scripts/parallax_layers.py scroll --reference-depth 1 --depths 1 2 4 --viewport-heights 600 800 1000 --element-top 1200 --element-height 500 --scroll-positions 0 300 600 900 --layer-overscan-px 120
```

- **Progress:** 0 when the element's top enters the bottom of the viewport, 1 when its bottom leaves the top. Progress is clamped outside [0, 1], so the effect holds at its ends rather than running on.
- **Offsets:** each layer at depth d moves at the rate reference depth / d relative to the page, so the reference plane gets no offset and nearer layers get more. The report gives the offsets per viewport height and scroll position, because the same page must work on a short phone and a tall monitor; progress and offsets differ for each, and the largest viewport can ask for an offset the layer's margin does not cover (`offset-exceeds-overscan`).
- **Predictable input relation:** the mapping depends on position only, not on history or velocity, so scrolling back retraces it exactly. Keep it that way for anything the viewer reads. Where a property should follow through with inertia instead, make that a deliberate second dynamic response, and test reverse and rapid reversal.
- **Input speed range:** layer speed is its rate times scroll speed. Take the fastest scroll you expect (a flick), multiply by the nearest layer's rate, and compare the result with the comfort limits in `spatial-comfort-and-accessibility.md`. Test slow drags, steady wheel scrolling and flicks, because the effect that looks right at one speed can smear or stutter at another.
- **Readable content:** text and controls stay on the reference plane or a layer whose offset keeps them inside their container throughout; check every scroll position the report lists, not the middle one.
- **Reduced alternative:** `scroll` also reports `reduced_motion_offsets_px` (all zero: a static layout with the layers in their settled positions). Confirm the static version still shows the same information and the same layer order, so the viewer who turns motion off loses the effect but nothing else. Offer it when the system asks for reduced motion and as a control where the page allows one.

## Looping tiled layers

Horizontal parallax loops (a scrolling landscape, a ticker with several depths) must close on one common period.

- A layer's travel per loop must be a whole number of its tile widths, at least one; otherwise it jumps at the wrap. Rounding each layer's speed to the nearest closing speed independently breaks the depth ratios, and a nearest value of zero stops the layer.
- `scripts/parallax_layers.py loop --depths 1 2 4 --tile-widths 512 512 1024 --cycle-s 8 --base-speed 200 --reference-depth 1` chooses whole tile counts per layer for the cycle, keeps nearer layers at least as fast as farther ones, and reports the largest ratio error and an overall speed factor. Above 5 percent ratio error it warns `depth-ratio-drift`: lengthen the cycle or change the tile widths.
- Each tile must also match its own left and right edges. Render the wrap frame and its neighbours and look for a seam; the speed check cannot see the picture.
- A loop that must run indefinitely in a realtime engine can instead use a deliberately long or quasi-periodic combination; say which you chose.

## Reveal across an occluder or the frame edge

A reveal is controlled visibility. Place it across the boundary that actually hides the thing: a page turn, a viewport edge, a cut, a foreground object, a doorway.

- Inspect what the viewer can already see before the boundary: a reveal that is half visible earlier is spoiled, and one with nothing prepared lands with no meaning.
- Give setup and reveal time and space in the delivery format and reading direction: left to right in a language read that way, down a long vertical page.
- When a foreground occluder moves across the lens, `scripts/framing_bounds.py project` reports the frames in which an occluder covers the whole frame (`occluder_full_cover_frames`). That interval is where a cut or a change of state can hide; anything shown before or after must match.
- A reveal by camera travel needs the revealed region to exist: it is the hidden-region fill, a painted extension or a real second layer. Check the move against `reveals_behind_px`.

## Type and graphics at depth

Choose the relationship between type or graphic and image, then keep the geometry that relationship needs.

- **Overlay:** locked to the screen. It does not take part in the parallax; keep it clear of the reveal and of busy edges, and check contrast against every layer that passes behind it.
- **Embedded:** a world card at a depth. It gets the same parallax as anything at that depth, perspective foreshortening if the card is not square to the camera, and the same focus and haze. Check its projected size against the frame at the smallest moment (`framing_bounds.py project` with a `text` subject), so it stays legible.
- **Interlock:** type woven through the image, passing in front of some layers and behind others. Order the masks by depth, and keep the interlock stable through the move; a letter that flips in front of then behind a layer as the camera moves reads as an error.
- A word placed as a depth plane or camera passage should be storyboarded with its camera: legible frontage, foreshortening, occlusion and blur limits at the moment it must be read; a temporary turn to face the camera must preserve the intended spatial relation.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Looks like a slide, not a space | layer speeds not reciprocal in depth, or depth cues disagree | `displace` and set speeds from depth; align size, haze, blur |
| Halo of old background at a moving edge | depth boundary inside the foreground, or fill too narrow | feather or move the boundary; widen the fill |
| Empty card revealed | move exceeds the hidden-region fill | shorten the move; fill more; paint the reveal |
| Ground looks terraced | continuous surface sliced into depth bands | one tilted card |
| Content slides out of its container on a tall screen | offset not checked at every viewport height | rerun `scroll` per viewport height; add margin or clamp |
| Effect jerks when scrolling fast | layer speed beyond what the render sustains | limit the rate or the layer count; check at flick speed |
| Loop jumps at the wrap | travel per cycle not a whole number of tiles, or tile edges differ | `loop`; make the tile seamless |
| Type flips in front of then behind a layer | interlock order not fixed | order the masks by depth |
| The reveal is spoiled | the hidden thing was visible earlier | move the boundary or change what is visible before it |

## Completion checks

- [ ] The parallax has a stated job, and the camera translates enough to show it.
- [ ] Layer displacement follows depth (reciprocal), and the size, haze, blur and occlusion order agree.
- [ ] The reveal budget was computed for the largest move and covered by fill, restaging or a shorter move.
- [ ] Scroll-linked work was checked at several viewport heights, at slow and fast scrolling and in reverse, and the reduced alternative keeps every piece of information.
- [ ] Loops close on one period, with seamless tiles and preserved depth order.
- [ ] Reveals sit across a real boundary, and what is visible before it was inspected.
- [ ] Type at depth is embedded, overlaid or interlocked on purpose and stays legible through the move.
