# Multiplane Stills and Cut-outs

> **Load when:** a photograph, painting, illustration or layout must move through a camera (a living still, a 2.5D move, a Ken Burns with depth), a design is blocked out as flat cut-outs before modelling, a subject is tested as a solid silhouette along its path, or a flat card scene is rendered through a real camera with blur, depth of field or ID passes.

## Contents

- When a card scene is the right tool
- Plan the move on the still
- Cut the layers from depth
- Hidden regions and the reveal budget
- Edges, haze and continuous surfaces
- Render the scene through the camera
- Cut-outs as a blockout
- Reading the passes
- Cards or full 3D
- Failure signatures
- Completion checks

## When a card scene is the right tool

A still gains convincing depth from a few flat layers when the camera travel is small against the scene's depth, nothing needs to turn, and the layers can be cut cleanly. Large moves, turning objects and deep continuous surfaces break the illusion, because a flat card cannot show a side it was never drawn with. The honest limit is the reveal budget (`parallax-depth-and-reveal.md`): how much hidden background each layer can supply before empty card shows.

Constrain the camera to the view the still supports: a small truck, a slow push, a slight orbit. Living elements (smoke, water, a flag, a person breathing) take footage timing on their own cards, so the still does not freeze while the camera moves; keep that motion slow enough to suit the camera's.

## Plan the move on the still

Annotate the still before cutting anything: the camera path, the subject paths, the depth of each element, the order of reveals, the masks and the points where attention transfers. Then block the move with separable layers. A composition that works only when settled is a problem to find now, not after the cut.

## Cut the layers from depth

`scripts/parallax_layers.py split` cuts an image into depth layers and writes a scene the renderer accepts.

```
python scripts/parallax_layers.py split --image still.png --depth depth.npy --layers 4 --method kmeans --fill-px 40 --feather-px 1 --overscan 1.15 --out-dir layers --scene scene.json --focal-mm 35
```

- **Depth:** a `.npy` of metres, or a grayscale image with `--depth-near` and `--depth-far` in metres and `--depth-encoding` `linear-near-black` (the default), `linear-near-white` or `inverse`. Measured or constructed depth is better than estimated; estimated depth has soft, wrong edges, so check cut edges at the largest shift.
- **Where to cut:** `--layers` (default 4) with `--method kmeans` (cuts the log of depth where it clusters, the default) or `quantile` (equal pixel counts), or `--boundaries` in metres to cut exactly where the story separates things. Cut where depth jumps and where the move needs a gap, not evenly. A subject, its foreground and its backdrop are three layers; ten layers of one tree are ten places for an edge to fail.
- **Order and backdrop:** layer 00 is the nearest. The farthest layer is kept solid and fills everywhere, so it can show behind everything.
- **Overscan:** `--overscan` pads every layer so a lateral move does not run off its edge; size it from the largest travel (`parallax_layers.py displace`).
- **Scene:** `--scene` writes cards at their median depths with a lens (`--focal-mm`, `--filmback-mm`) and a starting push of 10 percent of the nearest depth. Replace the camera block with the shot's move.
- The script refuses to overwrite existing layers or scenes unless `--force`, and never writes over the input.

## Hidden regions and the reveal budget

Behind each near layer there is nothing in the photograph. `split` fills each layer's hidden region by diffusion up to `--fill-px` pixels beyond the visible edge, so a small move reveals plausible colour rather than a hole.

1. Compute the largest reveal with `displace` (it compares neighbouring layers' shifts with `--fill-px`).
2. Set `--fill-px` at least that large, and check the report: `hidden-region-unfilled` means some hidden pixels lie beyond the fill, so a big move would show empty card.
3. The fill is a smooth blend of the colours at the edge, with no texture. It is right for sky, haze and soft backdrops. On grain, pattern, type or architecture it shows as a flat patch the moment it is revealed: paint or synthesise the missing part, or shorten the move so it stays hidden.
4. Where the reveal must be seen (a doorway opening, a character stepping out), the revealed region is content, not fill: make it a real layer.

## Edges, haze and continuous surfaces

- **Edge classes:** classify each cut edge by what it says. A silhouette that separates a figure from its background stays crisp. An edge where depth changes smoothly (a hill into haze, a defocused shape) is feathered with `--feather-px` (default 1). A crisp cut on a soft edge makes a cardboard rim; a feathered cut on a silhouette makes a halo.
- **Haze:** distant things lose contrast and move towards the sky colour; that is itself a depth cue, so keep it on the layer that carries it when you cut the still apart, and do not flatten each layer to the same contrast. When haze has to be reduced to separate layers, estimate transmission from depth (transmission falls as exp(-k x depth)), clamp it to a floor so the far layers are not divided by tiny numbers, and check that recovered colour and depth order stay stable in dense haze, where noise is amplified.
- **Continuous surfaces:** a ground plane, a wall running away from the camera or a road is a continuous range of depths. Slicing it into layers makes terraces: flat bands with visible steps between them when the camera moves. Build it as one card tilted to lie on the surface in the scene file (for ground facing up, `rotation` [0.7071, -0.7071, 0, 0], a quarter turn about X, with a `position` and a `size` that cover the visible extent). Make the card larger than the frame's reach: the finite sides and far edge cut the picture where they cross the view, and a card 80 m wide against a 35 mm lens gives a curved apparent horizon from about 78 m out, which is the card's edge and not the world's.

## Render the scene through the camera

`scripts/layer_camera_render.py scene.json` renders every card through a real pinhole or orthographic camera (`assets/layer-scene.schema.json`).

```
python scripts/layer_camera_render.py scene.json --frames-dir frames --sheet sheet.png --sheet-columns 4 --id-pass
```

- **Cards:** each has an `id`, an `image` (path relative to the scene file) or a flat `color`, and a placement: `position`, `size` and `rotation` in the world, or `fit: start-frame` with a `depth` (the card faces the starting camera, sized to fill the frame times `overscan`). A card can move with `position_keys` (offsets from its first key), which is how a subject travels along its staging path.
- **Camera:** a `camera` block (the same specification `camera_path.py build` reads, so a built or searched move drops in) or explicit `camera_samples`; `lens` and `frame` are as in the blocking file.
- **Blur and depth of field:** `shutter` (`angle_deg`, `samples`, `phase`) integrates whole composited subframes, so the camera and the cards blur together. `dof` blurs each card once at its median depth, which is right for a card facing the camera and wrong for a deep tilted card, so slice or post-process that one (`lenses-depth-of-field-and-shutter.md`).
- **Background:** `background` is sRGB 0 to 1; omit it and uncovered pixels stay transparent. Leave it out while testing a move, because a background hides the holes the report is looking for.
- **Compositing:** per pixel, nearest fragment on top, premultiplied, in linear light, so a feathered cut edge blends correctly.
- **Report:** each card's projected bounds per frame and `uncovered_fraction`, the share of the frame no card covers. With no `background`, `uncovered-frame` lists the frames where the move opens holes: extend the layers, add overscan or shorten the move.
- The renderer refuses to replace existing frames, sheet or report unless `--force`. Render time grows with pixels, cards and shutter samples (roughly 0.4 to 0.8 s per subframe at 960 x 540 with a few cards on a desktop PC), so test the extremes first: set the scene's `frames` to a short range at the end of the move, or at the largest shift (the camera block keeps its own `frames`, and cards fitted to the start frame stay where they are), look at those and the sheet, then render the whole sequence.

## Cut-outs as a blockout

Flatten the subject and the setting into independent flat cards (`color` fills are enough) and move the subject along its planned path with `position_keys` under the real camera. A layout problem that exists in the finished scene shows here, long before modelling or finishing is spent.

- Flatten subjects to solid silhouettes and look at them through the whole path, not at one favourable pose: do the limbs, props and gaps still read, and does the contour of one subject merge into the next at some point on the path?
- Find mergers numerically: describe the subjects as boxes or point sets in a blocking file and run `scripts/framing_bounds.py project` for each frame's gaps (`framing-crops-and-eyelines.md`). `tangency` and `overlap` flags are the frames to look at. Set `checks.tangency_px` (default 6) to the smallest gap that still reads as separate at the delivered size, and give each part that must stay apart (a limb, a prop) its own subject, since silhouettes are compared as convex hulls.
- Compare the cut-out blockout with the final through the same camera, so you separate what staging does from what finish does. If the blockout reads, the finish may add; if it does not, no finish will rescue it.

## Reading the passes

`--id-pass` writes `id_NNNN.png` with one flat colour per card; `--depth-pass` writes 16-bit `depth_NNNN.png` (nearest depth divided by the scale the report states as `depth_pass_scale_m`).

- Look at the ID pass at the moments of largest shift: a card edge that belongs to the wrong card, a sliver of the wrong layer, two cards fighting at a boundary, or an order that flips mid-move.
- Compare ID, depth and beauty frames to locate popping (a card appearing or disappearing at its fill limit), swimming (an edge that moves with the wrong layer) and incorrect boundary ownership.

## Cards or full 3D

Build the card version first, because it is cheap, and compare it with a full 3D (or projected) version in the composite at delivery size and speed, not in isolation. Choose by the perception that must survive: if the camera stays within the view limits and the layers read at the delivered size, the card version is right and cheaper; if the move turns an object, needs a side that was never drawn, or crosses a deep surface, build the geometry.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Empty card shown at an edge | move beyond overscan or fill | `displace`; add overscan or fill; shorten |
| Flat colour patch revealed on grain or type | smooth fill on a textured area | paint the reveal or keep it hidden |
| Ground in steps | continuous surface sliced by depth | one tilted card |
| Halo round a foreground | depth edge inside the foreground, or feather too wide | move the boundary; narrow the feather |
| Cardboard rim on a soft shape | crisp cut on a soft edge | feather it |
| Everything looks flat despite parallax | haze and contrast flattened per layer | restore per-layer haze |
| Curved horizon on a ground card | the card's finite sides and far edge are in view | enlarge the card |
| Two subjects merge mid-move | contour merger on this camera path | `project`, then move the camera or the subject |
| Layers pop in or out | fill limit reached or card clipped at the near plane | ID pass; extend or restage |
| Blur ignores the ground's depth | one blur per card | slice it or blur the plate |

## Completion checks

- [ ] The move was planned on the still, and the camera stays inside the view the layers support.
- [ ] Cuts follow depth jumps and story separation; continuous surfaces are single cards.
- [ ] Fill and overscan cover the largest reveal, or the reveal is a real layer or is painted.
- [ ] Edges are classified (crisp silhouette, feathered depth edge), and haze stays on its layers.
- [ ] The rendered sequence has no `uncovered-frame` finding at its extremes; the ID pass shows no wrong ownership.
- [ ] The card version was compared with a full 3D alternative where the move is large, and watched at delivery size and speed.
