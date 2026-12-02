# SVG, Raster Format and Export Fidelity

> **Load when:** choosing between vector, raster, video, animated raster and Lottie; rasterising an SVG or a renderer's output; supersampling; converting canvas, depth, colour or alpha; retiming to a coarser clock; encoding APNG, animated WebP or GIF; testing a video codec's effect on the artwork; capturing browser animation; preparing print or constrained-network delivery; assembling a reel.

## Contents

- Choose the representation by required behaviour
- Rasterise at the delivered size
- Strokes, SVG layers and editable masters
- Capture browser animation
- Write the sequence with its timing
- Convert canvas, depth, colour and alpha
- Retime to a coarser clock
- Encode animated formats
- Test the delivery settings
- Print, network and packaging
- Reels
- Failure signatures and corrections
- Completion checks

## Choose the representation by required behaviour

Vector (SVG) is resolution-independent geometry with supported effects; raster is for pixel-specific or complex effects; video is for broad playback; animated raster (APNG, WebP, GIF) is for short loops with alpha; Lottie is for player-driven vector motion. Check the target's support for filters, masks, blend modes, gradients, path animation, fonts, external resources, alpha and colour before committing. Do not keep a vector format at the price of visibly wrong output, and do not trust structural validity of an SVG as visual equivalence: structure checks find broken files, only rendering in the actual host shows appearance. An SVG used as an image behaves differently from the same markup inline (no scripts, no external resources, different media-query behaviour); test the path the asset will take.

## Rasterise at the delivered size

- Set the artboard or viewBox, scale, pixel ratio, antialiasing and transparent background deliberately, and render at the declared output size, not at the editor's zoom.
- **Native pixels.** Render every supported size and density at native scale and inspect stem coverage, diagonals, counters and fringing. Choose size-specific simplification, grid fitting, an antialiasing mode or a fixed-size snap from what the pixels actually show.
- **Supersample when it helps.** `frame_export.py supersample --input big.png --out-dir small/ --size 640x360 --filters box,lanczos,bicubic --sheet compare.png` (or `--factor 4`) reduces a render made at a higher resolution to the delivered size in associated linear light, with several filters side by side. The report gives, per filter, the ringing (the share of pixels that overshoot) and edge sharpness; `--sheet` enlarges crops with nearest neighbour. Box has no ringing and is soft; Lanczos is sharper and rings on hard edges. The big render must scale every spatial quantity (stroke widths, blur radii, offsets, shadows) by the same factor, and an integer factor keeps the box filter exact. Compare filters at the delivered size, on thin lines, high-contrast edges, transparency and moving sub-pixel phases. Supersampling cannot invent detail that was never rendered and cannot repair too few frames in time.
- Keep stroke widths and corner behaviour stable under transforms; a stroke scaled non-uniformly changes shape.

## Strokes, SVG layers and editable masters

- Choose caps, joins and miter limits deliberately, inspect acute-angle geometry, and compare live strokes with expanded outlines in the actual renderer; keep the editable master and expand a copy for deterministic delivery.
- To split an existing SVG into reusable motion layers, keep each element's artwork, inherited styling, transforms, view box and relative alignment. Choose live text, outlined geometry or raster by the editability needed and the target's support, and verify by rendering the layers reassembled and the original and comparing them (`quality_metrics.py diff --before original.png --after assembled.png`).
- A Lottie file maps image or shape layers, geometry, anchors, frame rate, keyframe times, in and out points and asset references to the sequence. Test the actual player for supported properties and for packaged asset resolution; a file that loads is not a file that plays correctly. Linked versus embedded images: choose by the renderer and host, resolve paths consistently, package or inline the dependencies for portable playback, and size raster assets for the largest on-screen sampling footprint (CSS size times device pixel ratio).

## Capture browser animation

Capture at controlled logical times, not at wall-clock times. Wait until assets and layout are ready, fix the viewport and sampling conditions, seed any randomness before the scene initialises, seek through the renderer's time interface, and wait for that frame to finish before capturing it. Use greyscale text antialiasing so subpixel colour fringes do not enter the frames. No browser driver is bundled in this Skill: any harness that produces numbered frames feeds the next step.

## Write the sequence with its timing

`frame_export.py sequence --input-dir renders/ --out-dir seq/ --fps 24 [--durations 40,40,80 | --holds 0=400,11=800] [--alpha straight] [--encoding srgb] [--prefix frame_] [--start 1] [--padding 4] [--plays 0] [--bits 8|16]`

- Frames are taken in natural order (frame2 before frame10) from a folder, or from an animated GIF, APNG or WebP, and written as one numbered sequence on one canvas with a timing manifest: path, duration in milliseconds, start time, total time and plays. It declares the alpha convention and encoding, and decodes every file it writes.
- File names do not define timing, colour or alpha. State them: the manifest is the contract the later steps read, so the encoders, retimer and delivery test all start from it. Write a sequence whenever more than one later step or format reads the frames; when a renderer encodes straight to one video format at a constant rate and nothing else reads its frames, its own encoder is enough, provided the decoded result goes through the delivery test below.
- A schedule needs an explicit presentation interval for every state. Preserve deliberate holds and transition boundaries, merge truly unchanged exposures when that suits the format, and check that timing is monotonic and the total is what you meant before exporting. Frames of different sizes are refused: normalise them first.

## Convert canvas, depth, colour and alpha

`frame_export.py convert --frames seq/ --out-dir out/ --canvas 1920x1080 --place fit --out-encoding srgb --out-alpha straight --bits 16`

- **Canvas.** `--place` is `fit` (scale to fit, pad), `fill` (scale to cover, crop, and warn), `pad` (centre without scaling, refusing a larger frame) or `none` (refuse a size change). There is no silent crop or stretch. Resizing is Lanczos in associated linear light.
- **Depth.** 8-bit, 16-bit or float (`.npy`). Linear light in 8 bits bands in the shadows (warned); out-of-range values are clipped by PNG and the report says how much.
- **Colour.** Values are converted between sRGB and linear, not relabelled: tagging a file sRGB without converting is not a conversion.
- **Alpha.** `straight`, `premultiplied`, `matte:#rrggbb` (flattened onto a colour) or `drop`, which only works when alpha is 1 everywhere and refuses to expose premultiplied fringes.
- Each output is written separately, read back and compared with what was intended. Outputs never overwrite inputs.

## Retime to a coarser clock

`frame_export.py retime --manifest seq/sequence.json --out gif.json --tick 10 --min-delay 20 [--keep 12,40]` or `--fps 30`.

- Per-frame rounding drifts. The tick mode rounds each frame's end to the nearest tick of the exact running time (cumulative rounding), so the total stays right, and raises any frame under the floor to the minimum (GIF stores hundredths of a second, and many browsers raise delays under 20 ms). `--keep` lists boundaries that must land on their nearest tick; if raising earlier frames moves one by more than half a tick the tool warns.
- The frame-rate mode samples the source frame on screen at each output frame's centre time and reports source frames that no output frame shows.
- Compare requested with decoded timing afterwards; when a constraint makes exact duration impossible, report the actual discrepancy and resolve it, instead of hiding it in the last frame.

## Encode animated formats

| Format | Colour | Alpha | Delay clock | Choose when |
|---|---|---|---|---|
| APNG | full, lossless | full | milliseconds | alpha and exact pixels matter and the target decodes it |
| animated WebP | full, lossless or lossy | full | milliseconds | smallest files; decoders vary |
| GIF | 256 colours, one palette | on or off | 10 ms ticks, 20 ms floor | the only format that plays everywhere |

- `frame_export.py apng --manifest seq.json --out anim.png --plays 0 --blend source`: each frame has an exposure and a blend. `source` replaces the region and decodes exactly; `over` composites onto the previous canvas and cannot make a pixel more transparent, so frames where coverage falls decode wrongly (the tool decodes the file the way a player composites it and fails, reporting the worst code error). Judge the decoded, composited frames and the total time, not the frame list.
- `webp --lossless` or `--quality 90`: the file is decoded and compared (worst error, PSNR per frame). A lossless container cannot restore colours already lost to an earlier palette: encode WebP from the full-colour sequence, never from a GIF or other indexed intermediate, and re-export from the source when only an indexed copy is left. Lossy decoders differ: the same file differed by 0.7 to 2.3 dB PSNR between two decoders, so judge with the decoder the host uses.
- `gif --matte "#202020" --palette-frames all --include-frames 3,17`: one shared palette built from all frames (or a sample plus named frames, so rare but important states are included), dither off (it crawls on flat colour; `--dither` turns it on), binary transparency or a matte (soft edges flattened onto the real background; edges flattened onto white halo on a dark page), disposal to background (no trails), delays by cumulative rounding with the 20 ms floor. Colours are written once, not per frame. The decoded GIF is compared with the source, and a large error on one frame means its colours were missing from the palette sample.
- Judge an animated file by decoding it, not by trusting the encoder: frames, delays, play count, composited result.

## Test the delivery settings

`frame_export.py delivery-test --manifest seq.json --out-dir test/ --codec libx264 --crf 18 --pix-fmt yuv420p --sample 6 --extra "-tune animation" --keep-encoded`

Encodes representative frames with the intended video settings through ffmpeg, decodes them and compares them with the master: PSNR and SSIM, edges lost and spurious edges, blockiness (the 8-pixel grid step relative to the master's own), and colour error on saturated edges (4:2:0 halves colour resolution; try `yuv444p` where the host accepts it). The sheet shows master, decode and a four-times difference at the worst area. Look for lost or thickened lines, closed gaps and blocky grain; fix the artwork (thicker lines, bigger type, simpler colour detail) or the settings, then run again. `--keep-encoded` writes the clip so it can be played on the target device; numbers locate damage, playback approves it. The report names the ffmpeg used; a missing ffmpeg is NOT RUN. Delivery also includes sharpening (frequency reference) and the display transform, so test the real path.

## Print, network and packaging

- **Print.** Choose the intended physical size, enough pixels for it (pixels equal inches times dots per inch), a colour profile and a soft-proof or output check; a motion-derived still printed from a screen-sized frame is not enough.
- **Network and storage.** Provide variants for the observed constraints, bounded downloads, a cached or offline state and graceful replacement when a resource arrives late or fails; use the encoded sizes from the delivery test against the budget, and test on the actual slow connection and device.
- **Stationary variants** where the host cannot control animation, a clear fallback order, and validation of the real file headers, decoding and manifest references (`sequence_qc.py inspect`, `manifest check`), not several formats with unclear ownership.
- Metadata and orientation are part of the file: apply the orientation tag and strip location (geometry reference).

## Reels

Assemble stills or finished scenes into a reel with an ordered sequence, explicit holds and transitions, and a closing transition only when the reel will repeat. Normalise compatible canvases (`convert --canvas --place`), then write the schedule with `sequence --durations` and inspect each scene boundary and the final playback timing.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| halo on a dark page | GIF alpha flattened on white | matte per background, or APNG/WebP |
| trails behind shapes | no disposal | the GIF encoder sets it; check others |
| GIF plays slowly | delays under 20 ms raised by the browser | retime, merge frames, or APNG/WebP |
| edges ring after downscaling | negative-lobe filter on hard edges | box or a softer filter |
| colours differ after conversion | file tagged, not converted | `convert` with explicit encoding |
| thin lines vanish in the video | codec bitrate or subsampling | delivery test, thicker lines, 4:4:4 |
| asset looks wrong in the host only | support or host appearance not checked | test the actual embedding path in each appearance the host applies (light and dark themes, forced colours, a client that inverts colours); a matte flattened for one background shows as a box or halo on another, so ship real alpha or one matte per appearance and retest |

## Completion checks

- [ ] The format was chosen from the host's support and what must survive.
- [ ] Rasterising was done at delivered size, with every spatial quantity scaled when supersampling.
- [ ] The sequence manifest states durations, plays, alpha and encoding.
- [ ] Conversion changed values, not labels, with no silent crop or stretch.
- [ ] Every encoded file was decoded and compared, and timing and play count read back.
- [ ] The delivery settings were tested on representative frames and the clip played on the target.
