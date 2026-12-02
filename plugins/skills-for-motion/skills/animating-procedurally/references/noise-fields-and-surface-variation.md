# Noise Fields and Surface Variation

> **Load when:** making controlled variation with noise or fields: drifting values, textures, flow, displacement, line boil, procedural marks and procedural colour; or diagnosing flicker, shimmer, tiling and cloned repetition in procedural imagery.

Contents: choosing the variation; how the noise is built; rendering and measuring; scale, anchors and interruptions; sampling and shimmer; surface variation from causes; warps and flow; procedural colour; failure signatures; completion checks.

## Choose the variation by scale and time

| Need | Use |
|---|---|
| rhythm | periodic structure (oscillators, repeated units) |
| broad drift | low-frequency coherent noise, slow in time |
| surface texture | higher octaves, anchored to the surface |
| discrete differences between elements | keyed per-element random draws (see the instancing reference) |
| flow without bunching | curl noise (divergence-free) |

Coherence in time decides whether variation feels alive or flickers: a new random field every frame is boil at best and strobing at worst. Variation should modulate a stable primary structure, never replace it. Bound its amplitude so identity, legibility, spacing and focal hierarchy survive, and vary related elements together (correlated group variation) when they belong together.

## How the noise is built

`scripts/noise_field_render.py` uses gradient noise on an integer lattice with a quintic fade, so value, slope and curvature are continuous across cell edges. Gradients come from a fixed integer hash of the cell and seed, so a seed renders the same field on every machine. The controls:

- `--scale`: lattice cells across the width (the size of the largest features);
- `--octaves`, integer `--lacunarity` (frequency ratio, 2 by default) and `--gain` (amplitude ratio): fractal detail. Integer lacunarity keeps tiled and looped fields periodic in every octave;
- `--warp`: domain warp strength in cells, folding the field into itself for marbled, smoky shapes;
- `--tile`: wraps space (needs whole cells across both axes; an even count with `--warp`);
- `--loop-frames N` and `--time-cells`: time is a third lattice axis that wraps every N frames, so frame N equals frame 0 in value and slope; without a loop, `--time-cells` is the lattice distance travelled per second (the speed of change);
- `--seed`, `--asset-id`, `--interrupt`, `--ramp`, `--contrast`, `--bits`.

Normalisation is fixed by the octave amplitudes, never per frame, so brightness does not pump as the field moves.

## Render and measure

Render frames: `scripts/noise_field_render.py render --out-dir frames/ --width 512 --height 512 --frames 48 --fps 24 --scale 4 --octaves 4 --seed 7 --loop-frames 48 --tile --strip strip.png`. Look at the strip and at the moving frames before judging.

Measure any frame sequence, from this tool or another: `scripts/noise_field_render.py measure --frames-dir frames/`. It reports:

- `lag1_correlation`: correlation between consecutive frames; under 0.5 is flagged as flicker. `render --temporal independent` produces the flicker case on purpose, for comparison;
- `loop_wrap_to_median`: change across the wrap against the typical frame change (over 2 fails; an exact duplicate end frame fails);
- `tile_seam_x` and `tile_seam_y`: opposite-edge steps against inner steps;
- `repetition_peak` and its offset: the strongest off-centre autocorrelation of the first frame; above 0.85 is flagged as cloned repetition.

## Scale, anchors and interruptions

Vary procedural surfaces at several spatial scales, not one. When many assets share a material, give each a stable anchor so they do not clone each other: `--asset-id rock_03` offsets the lattice by a hash of the id (by whole cells when tiling). Add authored interruptions where the eye expects causes (a worn edge, a stain, a seam): `--interrupt mask.png` holds the base value where the mask is black. Then inspect at environment scale: render a wide view with many instances and read `repetition_peak`; a seed change alone does not guarantee useful diversity, and a low-frequency octave or per-asset anchor usually breaks visible tiling better than more seeds.

Separate texture into broad, intermediate and fine bands and toggle each at the final size, distance and cadence: bands the viewer cannot see in motion cost render time and shimmer; bands that carry scale (pores, weave, grain) must survive.

## Sampling and shimmer

- The finest octave needs at least three pixels per cell at the delivered size; `render` warns `octave-near-pixel-scale` below that. Drop an octave or render larger and filter down.
- Thin procedural lines, scan lines and pixel patterns crawl as they move through pixel phases. Move them through difficult phases, rotations and scales at native frame rate; tell coverage shimmer (aliasing) from temporal ghosting; fix width, frequency, contrast, speed or sampling and retest the same move.
- When a procedural pattern imitates a display (scan lines, pixel grids, phosphor persistence), lock its period to the output raster or render it supersampled, and keep the readable letter or shape core intact.

## Surface variation from causes

Uniform noise reads as dirt sprayed on. Derive masks from causes:

- **History.** Contact, handling, friction, exposure, flow and maintenance leave different marks in different places; apply related but unequal changes to colour, roughness and relief.
- **Origin.** Decide whether an imperfection comes from construction, application, use, the medium or the capture, and generate it where that origin would put it.
- **Form and light.** Tie marks and edges to form, light, object or camera relations, with scale and intensity controls, and test them moving.
- **Captured and procedural together.** Keep a captured product surface for fidelity and add procedural controls for range across shots; test the material through the camera range.
- **Drawn detail or geometry.** Replace small geometric detail with drawn surface information when the viewing distance and animation control favour it; keep form-critical geometry and test the drawing in motion.
- **Stylised highlights.** Shape, threshold and break up a highlight as a design decision, keeping its relation to form; a threshold on moving shading flickers unless its breakup is attached to the surface.
- **Orientation.** Orient grain, weave, scratches and brush marks along manufacture, growth, flow and deformation; derive the direction from a flow field (curl noise, or `image_structure.py gradient --field tangent`) rather than from screen axes.
- **Stamps, halftone and hatching.** Give stamps an orientation from the same field; drive halftone dot size and inked hatch density, width and length from tone, with solid darks built into tapered line groups, and decide whether the screen sticks to the surface or to the screen. Where brush stamps shape a normal or reflection response, scale their size and strength with camera distance so they keep their intended screen size, and check the response moving under the shot's light.
- **Soft volumes.** For ethereal volumetric characters, soften surface structure away from expressive regions and add selective, camera-dependent silhouette lines where features would vanish.
- **Line boil.** Author instability with amplitude, cadence and spatial coherence: hold each drawing for two frames for a hand-drawn cadence, keep coherence along the line, and keep the focal subject calmer than the background. Boil from uncorrelated per-frame noise reads as error.
- **Screen-facing texture.** Anchor camera-facing texture to stable points on rigid or deforming geometry at several densities, blend the scales, and inspect attachment and ghosting through moves and stops; texture fixed to the screen slides over action.

## Warps and flow

- **Displacement.** `scripts/noise_field_render.py warp --image in.png --out-dir frames/ --frames 48 --loop-frames 48 --amplitude 6 --scale 3 --border clamp --protect mask.png` displaces an image by two noise channels over time. `--amplitude` is a scale; the report gives the largest displacement actually applied. White areas of `--protect` stay put, so text, faces and landmarks keep their read; a missing protect mask is flagged. Choose `--border` for what lies outside the frame (clamp, wrap, mirror). Use the warp to communicate heat, liquid, signal or force, not as generic wobble.
- **Flow.** `scripts/noise_field_render.py vectors --input points.json` returns curl-noise velocity at points; particles advected through it neither bunch nor thin from the flow itself (`procedural_motion_builder.py particles` uses the same field). To combine with authored forces, define each force field's frame, direction rule and falloff, add their resultants, and ramp the influence through the event it serves.

## Procedural colour

- Vary colour in a perceptual space (Oklab lightness, chroma, hue) around a base, not in encoded RGB; do light arithmetic (mixing emission, exposure) in linear light. Keep each coordinate's meaning and range.
- Measure how far variants sit apart with a perceptual difference (Oklab distance, or CIEDE2000 in CIELAB) so a family stays recognisable while its members remain distinguishable; check problem hues.
- Bring out-of-gamut variants back by reducing chroma while holding lightness and hue; where that fails, project toward an adaptive lightness anchor and compare the lightness change.
- Build palettes from the lightness stops the uses need, fit chroma to the gamut, and validate the real foreground and background pairs.
- `--ramp "#0b1d3a,#3c6e8f,#f2c14e"` maps the field through stops interpolated in Oklab, which keeps steps even; inspect midpoints for muddy or overshooting hues. Ordered magnitudes need a ramp with monotonic lightness; a field centred on a meaningful reference needs a diverging ramp with balanced arms. Check the ramp in a colour-vision simulation where one is available, or report that check NOT RUN: lightness must still carry the order, and a diverging ramp's arms must stay apart (blue against orange holds; red against green does not).
- For interfaces themed from a seed colour, generate the palette with the actual scheme's tone and chroma rules (HCT for Material) and check the achieved tones and contrast; a hue rotation is not equivalent.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Flicker or boil nobody asked for | new field per frame | coherent time axis; check `lag1_correlation` |
| Brightness pumps | per-frame normalisation | fixed normalisation (as rendered here) |
| Visible tiling across a set | one period, one seed, no anchors | lower octave, `--asset-id`, authored breaks |
| Fine detail crawls when moving | finest octave under 3 px per cell | drop an octave or supersample |
| Variation swamps the design | amplitude unbounded | bound it against identity and legibility |
| Texture slides over moving forms | screen-anchored | attach to surface points |
| Warp breaks the type | no protected regions | `--protect` mask |

## Completion checks

- [ ] Noise was rendered and measured with `noise_field_render.py`; flicker, wrap, tile seams and repetition were read and the moving frames watched.
- [ ] Variation uses several scales, per-asset anchors and authored interruptions where repetition could show.
- [ ] The finest octave and thin patterns survive the delivered sampling in motion.
- [ ] Surface masks come from causes; procedural colour varies in a perceptual space and is checked for distinctness and gamut.
