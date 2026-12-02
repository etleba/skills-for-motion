# Raster Animation and Palette

> **Load when:** turning frames into a GIF, APNG, WebP or sprite sheet: rendering or capturing frames, building the exposure schedule, choosing the palette, dither and transparency, resizing, sharpening, handling lossy artefacts, or checking the encoded result against the source

## Keep a lossless master and an explicit timeline

1. Render or capture an ordered frame sequence at the delivered size (or a whole multiple of it), with a known canvas, a known alpha interpretation (straight or premultiplied) and a known colour space. For SVG and browser motion, capture at controlled times after fonts and layout are ready, with greyscale text antialiasing (see the diagnostics reference for capture).
2. Keep these frames as the lossless master. Every format below is a delivery copy.
3. Write the exposure schedule explicitly: each frame's duration in milliseconds, the play count, and which frame is the settled still. `badge_frame_sequence.py inspect DIR` checks numbering (gaps, two files claiming one number, off-step numbers), decoding, size and mode drift, and identical neighbours; `badge_frame_sequence.py manifest DIR --output schedule.json` writes the schedule, which `badge_raster_encode.py --manifest schedule.json` reads. In that schedule `--hold N=MS` sets a frame's exposure and `--extend N=MS` adds to it: different operations, say which you mean.
4. Spend new drawings where the action needs them. Hold or reuse parts that do not change (a static label, the badge body), and give a long exposure to the settled frame instead of repeating it. Identical neighbouring frames are either a deliberate hold (merge them into one longer exposure) or waste.

## Choose the format by what must survive

| Format | Colour | Alpha | Size | Reach and caveats |
|---|---|---|---|---|
| GIF | 256 colours per frame, indexed | binary only | larger | plays almost everywhere; no reduced-motion response; delays are whole 10 ms steps |
| APNG | full colour, lossless | full | medium | broad browser support; per-frame blend and dispose ops; check the target client |
| Animated WebP | full colour, lossy or lossless | full | smallest | broad browser support; check the target client; a lossless container cannot recover colours lost earlier |
| Sprite sheet | as the source | full | one file | for hosts that step frames themselves (CSS `steps()`, a canvas, a game engine) |

`badge_raster_encode.py` writes all three animated formats, merges identical neighbours, and then decodes its own output and compares every frame with the source.

## Build one palette from representative frames (GIF)

Per-frame palettes make colours shimmer from frame to frame. Use one shared palette:

1. Build it from frames that contain every colour state that matters, including rare ones: the red failure frame that appears for 80 ms, the flash of a highlight, the dark-theme edge. By default `badge_raster_encode.py` builds it from all frames; with `--palette-frames sample:N`, add the rare frames with `--include-frames`.
2. Allocate colours where the eye is: flat badge colours need few entries, gradients and antialiased type need more. A badge often needs well under 256.
3. Dither only where texture hides it. On flat badge colours, ordered or error-diffusion dither crawls from frame to frame because each frame dithers differently; leave dither off (the encoder's default) and accept a little banding.
4. Decode the delivered GIF and compare it frame by frame with the master. The encoder reports the worst pixel error per frame; a large error on one frame usually means its colours were missing from the palette sample.

## Handle transparency and edges deliberately

- **GIF has binary transparency.** Antialiased edges and soft shadows must be flattened onto the colour they will sit on. Pass `--matte` with the real background, or deliver separate light and dark variants; edges flattened onto white show as a light halo on a dark page.
- **Disposal matters.** For frames with transparency, each frame must clear the previous one (disposal "restore to background"), or earlier frames show through transparent pixels and moving shapes leave trails. The encoder sets this; check other tools' output with `badge_loop_audit.py`.
- **APNG frames carry their own blend and dispose ops.** A frame either replaces its region (source) or composites over the canvas left by the previous frame (over), and each frame's dispose op says what that canvas is. Full-canvas frames with source blend are the simplest and need nothing from history; cropped delta frames over the previous canvas are smaller but depend on every earlier op, so a wrong dispose shows only when the sequence plays. Judge the decoded, composited frames and their total time, not the frame list in the file: `badge_raster_encode.py` decodes its APNG the way a player does and compares each composited frame with the master.
- **Compose with the right alpha.** Layering a semi-transparent element over a badge is an over operation on associated (premultiplied) colour; writing a translucent pixel straight into the destination is not the same thing and gives darker or lighter fringes. Keep premultiplication consistent through resizing and filtering, handle zero-alpha pixels (their colour is meaningless), and keep additive glows separate rather than unpremultiplying them.
- **Recover a mask from a raster** with a background that differs by brightness or colour: select the region, use a threshold with a soft ramp, check fine and translucent edges on contrasting backgrounds, and prefer the original vector or alpha when it exists.
- **Outline from alpha.** A border around a raster mark comes from dilating (outer), eroding (inner) or both (centred) the alpha mask and subtracting; choose the extent, then colour and composite it.

## Resample, sharpen and convert in the right order

- **Supersample** small geometry: render at 2x or 4x with every spatial quantity scaled (stroke widths, offsets, blur), then filter down to the delivered size with a good filter (area averaging or Lanczos). Compare filters at real size for thin lines, high-contrast edges, transparency and moving sub-pixel phases.
- **Sharpen last, and lightly**, after the final resize. Compare with the unsharpened version for halos, ringing and damaged small glyphs; at badge size, oversharpened text looks broken.
- **Convert deliberately** to the output canvas, channel depth, colour interpretation and alpha form. Write new files, decode each one, and handle profile conversion, straight versus premultiplied alpha and unsupported precision on purpose rather than by default.
- **Test the delivery settings on representative frames**: encode and resize as production will, then look for lost or thickened lines, closed gaps and blocky texture against the master; adjust the artwork or the settings and re-encode.

## Fit timing to the format's clock

GIF stores delays in hundredths of a second, and many browsers raise delays under 20 ms to about 100 ms, so a "60 fps" GIF plays slowly. Convert a precise schedule to a coarser timebase by carrying the rounding error forward (cumulative rounding) so the total stays right, keep important boundaries (the moment the value changes) on their intended frame, and read the encoded delays back. `badge_raster_encode.py` does this for GIF, raises any delay under 20 ms to 20 ms, and reports the raised frames and the total drift. If the cadence cannot survive, merge frames or use APNG or WebP, whose delays are in milliseconds.

## Understand lossy artefacts at small size

Lossy WebP (and JPEG fallbacks) code an image in three stages: a transform (blocks of cosine-basis coefficients), irreversible quantisation of those coefficients, and lossless symbol coding. Only quantisation changes pixels. Small text suffers because sharp glyph edges need high-frequency coefficients that quantisation discards: you see ringing (ghost edges) and mosquito noise around letters and blockiness in flat colour.

- To preview what a quality setting will remove, take a block from a glyph edge at the codec's transform size (8 x 8 for JPEG, 4 x 4 for lossy WebP), transform it with a type-II DCT (`scipy.fft.dctn(block, norm="ortho")`), zero or coarsely round the high-frequency coefficients, and reconstruct with the matching inverse (`idctn`, same norm). The reconstruction shows the ringing before you encode anything.
- Prefer lossless for anything with text at badge size.
- If lossy is required, raise quality until glyphs are clean, compare decoded frames with the master, and look at the error map, not just the file size.
- Reduce existing block or ringing artefacts before any later operation magnifies them (upscaling, sharpening), and tell compression structure from real edges.
- For isolated speckles (impulse noise) a small median filter removes them; check it has not erased fine marks or rounded corners.

## Make long frame jobs resumable

When a batch transforms many frames (rendering, resizing, encoding variants), key each output on its input and parameters, write to temporary names and rename when complete, skip outputs whose inputs and parameters are unchanged, and never overwrite the source frames. After an interruption, check the last output before continuing.

## Failure modes to catch

- Per-frame palettes that flicker, or a palette sampled without the rare states.
- GIF chosen for soft alpha, giving halos on the other theme.
- Missing disposal leaving trails behind moving shapes.
- An encoder that silently merges, drops or retimes frames, with nobody reading the result back.
- Sub-20 ms GIF delays slowed by browsers.
- Lossy coding that rings around small text.

## Completion checks

- [ ] A lossless master and an explicit exposure schedule exist.
- [ ] The format matches the host and what must survive (colour, alpha, timing).
- [ ] The palette came from representative frames; dither and matte are deliberate.
- [ ] The encoded file was decoded and compared frame by frame; timing and play count were read back.
