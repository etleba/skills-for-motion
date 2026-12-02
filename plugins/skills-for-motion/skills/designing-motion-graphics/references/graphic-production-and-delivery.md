# Graphic production and delivery

> **Load when:** preparing vectors, frames, crops and formats for final output; setting the delivery contract; rendering, resampling or encoding a sequence; comparing versions or a decoded file with its source; judging a loop, a seam or a reel.

## Contents
- The delivery contract
- Order of operations and sampling
- Frames and exposure schedules
- Encoding and decoding
- Comparing versions and measuring error
- Loops and seams
- Capturing browser and pixel-grid output
- Packaging and long jobs
- Failure signatures
- Completion checks

## The delivery contract

Before final polish, record: frame size, frame rate or timebase, colour encoding, alpha convention (straight or premultiplied), vector or raster requirements, compression limits, loop behaviour, naming, and any renderer or runtime limits. Separate authoring space from delivery space: working at high resolution, wide gamut, floating point or vector precision pays off only when the conversion to the target is controlled. Keep a master that preserves reuse (lossless frames or the vector source) and derive each constrained variant from it; never let a social or web derivative become the only surviving master. Keep an explicit fallback where the target cannot reproduce the master's behaviour.

## Order of operations and sampling

Know which operations preserve geometry, change colour, resample, quantise, premultiply or lose data, because order matters: resize before sharpening, deal with alpha before compositing, convert colour before encoding.

- **Supersample deliberately.** Render at a higher spatial scale, scale every spatial quantity with it (line weights, blur radii, offsets, texture frequency, displacement), then filter down to the delivered size. Compare candidate filters and scales at the actual display size, looking at thin features, high-contrast edges, transparency and moving subpixel phases. Inspect the final target, not the high-resolution source: line weights, small type, grain and motion blur that read at master size can alias or vanish.
- **Sharpen last.** Apply limited sharpening after the final resampling, choosing the operation and its scale and strength from the actual image and display size, and compare with the unsharpened version for halos, ringing, damaged small glyphs and amplified compression structure.
- **Separate topology from appearance.** Strokes, joins, masks, gradients, text shaping and unsupported effects diverge across runtimes. For vector delivery verify filters, blend modes, clipping, stroke behaviour and animation features against the real target.
- **State the invariant.** Exact pixel identity across renderers is rarely the right test. Name the semantic, geometric and perceptual properties that must survive, and keep a renderer-independent frame and timing contract where several backends must agree.

Convert a sequence to a declared canvas, channel depth, colour interpretation and alpha representation deliberately: handle resampling, profile conversion, straight or premultiplied alpha and unsupported precision, write separate outputs for separate targets, and decode and check each. Normalise orientation and decide what happens to technical metadata (keep, transform or remove) so the stored pixels and the metadata do not contradict one another.

## Frames and exposure schedules

Export a renderer's result as an explicitly ordered image sequence with a known canvas, alpha interpretation and frame durations, so later media operations do not depend on the scene that produced it. `python scripts/scene_render.py scene.json --out-dir frames --fps 24 --sheet` writes numbered frames from a scene (it refuses to overwrite an existing frame; pass `--force` only on purpose); `python scripts/frame_safe_area.py --frames frames --safe-margin 0.05` measures the ink of the real frames against the frame and safe area (0.05 is the title-safe inset; 0.035 checks action-safe).

Build and edit an exposure schedule in which every rendered state has an explicit presentation interval: preserve intended holds and transition boundaries, merge truly unchanged neighbouring exposures, and validate that timing is monotonic and the total duration is right before export. When high-resolution durations go to a coarser timebase (for example the hundredths of a second in GIF), distribute the rounding error: round the running total, not each duration, respect the target's minimum and maximum delays, keep important boundaries where possible, and compare requested and decoded timing.

## Encoding and decoding

A successful export dialog proves nothing: decode or render the output, then check dimensions, duration, frame count, alpha, colour tags, loop behaviour, and representative detailed frames, especially at high motion and high frequency.

- **Diagnose coding by stage.** Image and video coding separates a transform or mapping, an irreversible quantisation and symbol coding. Trace which stage changes pixels (quantisation) and which only changes the size (symbol coding), so you change the right setting.
- **Palettes.** Build one limited palette from representative frames, including rare but important states; allocate colours where the eye is and choose dithering by visible texture and temporal stability; then decode and compare. A container labelled lossless cannot restore colours lost in an earlier indexed step.
- **APNG** takes explicit frame exposures, alpha, blend and disposal, and a play count. Full-canvas replacement and delta-over compositing need different choices; reconstruct the decoded, composited sequence and its total time to verify the export. It is a lossless-alpha option where the decoder supports animation.
- **Animated WebP**: choose lossless or lossy, alpha, frame exposure and repetition; decode and inspect. Compression settings, visible error, alpha fidelity, playback support and encoder cost decide the branch.
- **Encode and resize with the real settings.** Encode and resize a representative stretch of the motion with the intended delivery settings, then compare it with the master for lost or thickened lines, closed gaps and blocky grain. Adjust the source treatment (line weight, grain, contrast) or the output settings, and rerun the actual export; do not infer the result from the settings.
- **Check the decode against the source**: `python scripts/review_sheets.py diff source_frames decoded_frames --out-dir diff --threshold 8` compares same-named frames across two folders and reports per frame the changed share, PSNR and SSIM and the worst frame's heatmap, overlay and side-by-side. Name the settings you passed; a requested setting is not a delivered result.

## Comparing versions and measuring error

`python scripts/review_sheets.py diff a.png b.png --out-dir diff` overlays two versions and reports the changed share and its bounding box, mean and peak error, PSNR, SSIM and a per-region table (`--grid`), with `--register` to remove an integer shift first (`--max-shift`). Use it to confirm exactly what changed and catch collateral edits, not to decide whether the change is better: judge the images separately. Define the measure before quoting it: PSNR needs a stated range (0 to 255 here), channel treatment and reference; SSIM needs a stated window and constants (default uniform 7 by 7 with sample covariance; `--gaussian` uses the 11 by 11 Gaussian recipe) and compatible images. Inspect where the error occurs, because a low average can hide one visible defect, and a high score can hide a ruined thin feature. Sizes must match; resample one deliberately first.

## Loops and seams

Inspect a repeating sequence at its real timing: active and held intervals, the difference at the seam, recurring focal events, changes inside regions meant to stay stable, and several cycles in the real surrounding page or scene. Use what you see to shorten, quieten, rephase, stop or replace the loop.

- `python scripts/review_sheets.py seam frames --fps 24 --from-fraction 0.6 --top 5` measures every step between frames, the wrap step from the last frame to the first, and ranks the frames in the late part of the sequence by how closely each matches the opening frame, with their times. A wrap step several times the ordinary step pops; a wrap of zero means the last frame repeats the first and the loop holds for two frames.
- **Return-frame search**: search only a constrained late interval, keep the exact presentation time and mismatch of each candidate, choose a defensible cut from the candidates, then inspect neighbouring motion, exposure and narrative continuity before building the cycle. A low mismatch does not guarantee continuity of velocity.
- **Crossfaded seam**: join the end and beginning with a controlled overlap and cross-dissolve, choosing the blend length and the resulting cycle length, and inspect the seam for doubled structure, alpha, luminance and texture motion.
- A cycle built from component periods closes only if all of them do: check position and speed at the wrap, not position alone.

## Capturing browser and pixel-grid output

To capture a browser-rendered animation, wait for assets and layout, fix the viewport and sampling conditions, seed any randomness before the scene initialises, seek through the supported time interface (pause SMIL and set the current time; set the Web Animations current time), and wait for that frame to complete before capturing. A wall-clock screenshot is not a frame at a time.

For a discrete raster (pixel art, a dot grid) coordinate the logical grid, the backing store, the display size, the device density and the input-coordinate transform, and choose the scaling policy by the content: nearest-neighbour for categorical or pixel-art content, smoother filtering for continuous tone. Test fractional scales, translation phase and responsive geometry.

## Packaging and long jobs

Include only what the delivered artefact or its integrator needs, with short integration instructions, and record the tool, version and parameters needed to rebuild. Validate the packaged artefact after packaging, because path changes and recompression introduce failures. For a reel of stills or completed scenes, give an ordered sequence with explicit holds and transitions, add a closing transition only when the reel repeats, normalise compatible canvases, and inspect both the scene boundaries and the final playback timing (`review_sheets.py contact`).

Make a long frame job resumable: derive each output's name from a stable identity of its inputs and parameters, keep completed outputs and useful intermediate caches, and on interruption reuse only outputs whose identity still matches, never overwriting source media or silently reusing stale results.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Export looks fine, file is wrong | settings approved, not output | decode and diff against the source |
| Fringes or dark edges | straight alpha into a premultiplied path, or the reverse | convert at the boundary; test on a light and a dark background |
| Small type or line disappears | features scaled with the image | scale line weights and blur radii with the render scale |
| Banding or shimmering colours | per-frame palettes | one palette from representative frames |
| Timing drifts after encoding | each duration rounded alone | round the running total; compare decoded delays |
| Loop pops | wrap step large, or duplicated end frame | `seam`; drop or blend |
| Result differs by renderer | exact identity assumed | state which properties must survive |

## Completion checks

- [ ] Frame size, timebase, colour, alpha and loop behaviour are written down, and a master exists.
- [ ] The actual delivered file was decoded or rendered and compared with its source at delivered size.
- [ ] Timing was checked decoded, not only requested; fallbacks are supplied.
- [ ] Loop seams, return frames and the wrap step were measured where the piece repeats.
- [ ] The packaged artefact was validated after packaging.
