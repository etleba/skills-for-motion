# Frame Sequences, Palette and Delivery

> **Load when:** exporting or converting a frame sequence, writing and checking its timing manifest, choosing a delivery format, building a GIF palette, encoding GIF, APNG or WebP, converting canvas, depth, colour, alpha or orientation, resampling and sharpening, comparing the delivered file with the master, enlarging frames, assembling a reel, or making a long frame job resumable

## Keep a lossless master and a manifest

1. Export an ordered image sequence from whatever made it (a scanner, a camera, a renderer, a drawing tool) as PNG with fixed-width numbering, a declared canvas size, a declared alpha form (straight, not premultiplied, unless you say otherwise) and a declared colour space (sRGB code values unless stated). Nothing about this needs a particular scene format.
2. `frame_manifest.py scan --frames dir/` checks the numbering (gaps against `--step`, two files claiming one number such as `shot_0003.png` and `shot_003.png`, mixed padding, names that match no sequence). `frame_manifest.py collect --frames dir/ --output manifest.json --default-ms 40` writes the manifest: each row names a PNG beside the manifest, its duration in microseconds, its SHA-256 and its size; mixed sizes or modes are refused. `validate`, `inspect` (identical frames, blank frames, alpha coverage, duration spread, change between neighbours), `hold --manifest manifest.json --frame 4 --duration-ms 500 --output held.json` (the manifest index counts from 0) and `normalise --manifest manifest.json --out-dir out/` (8-bit RGBA PNG, `frame-000000.png` onward) complete the set.
3. Keep pixels and durations apart: a long hold is one image with a long duration. The master stays lossless; every file below is a delivery copy.

## Convert on purpose

Convert to the declared output canvas, channel depth, colour interpretation and alpha form, writing new files and checking each decoded frame. Decide resampling (a good filter, not nearest unless the art is pixel art), profile conversion (tag the result), straight or premultiplied alpha, and what to do when the target cannot hold the precision (a 16-bit master to 8-bit: round, and dither only if banding shows). Normalise orientation into the pixels and remove or reset the orientation tag, so stored pixels and metadata do not contradict one another (an already-rotated picture with a rotate tag rotates twice). Decide what technical metadata the delivery keeps (colour profile, dpi) and what it drops (capture time, location, camera serial).

Compare images only under the same stated transform: code values read as sRGB or as linear, the same profile, the same viewer. When two renderings differ, trace the difference through file interpretation (tags, ranges, profiles) before calling it taste.

## Sample, resample and sharpen

- **Supersample** thin or small geometry: draw, scan or render at two or four times the delivered size with every spatial quantity scaled (line width, offsets, blur), then filter down with an area or Lanczos filter. Compare candidate filters and scales at the delivered size on thin lines, high-contrast edges, transparency and lines that move a fraction of a pixel per frame, which change thickness from frame to frame when sampled badly.
- **Sharpen last, lightly,** after the final resize. Compare with the unsharpened version for halos, ringing, damaged small lettering and amplified compression structure.
- **Test the delivery early.** Encode and resize a representative stretch of the real motion with the intended settings and look for lost or thickened lines, closed gaps and blocky grain against the master. Change the source treatment or the settings and run the real export again.
- **Pixel art and categorical grids.** Relate the logical pixel grid, the backing store, the display size, the device density and the input coordinates; scale by whole numbers with no smoothing, and test fractional scales and half-pixel phases, which give uneven pixel widths.

## Fit time to the format's clock

GIF stores delays in hundredths of a second, and many browsers raise delays under 20 ms. `frame_manifest.py quantize 16667 16667 16667 50000` converts microsecond durations to centiseconds by cumulative rounding, so the total stays right and no frame is under 10 ms, and reports the per-frame and total error. Keep important boundaries on their intended frames, then read the delays back from the file. If the cadence cannot survive, merge frames or use APNG or WebP, whose delays are in milliseconds. Compare the requested and the decoded timing, not the setting you passed.

## Encode and read it back

`sequence_encode.py encode (--manifest m.json | --frames dir/ --fps 12) --output anim.gif|.png|.webp` writes the file and then decodes it: the frame count, delays, total time, loop field and, for every source image, the decoded frame showing at the midpoint of its exposure, compared pixel by pixel. `--loops 0` plays forever.

| Format | Colour and alpha | Use when | Watch for |
|---|---|---|---|
| GIF | 256 indexed colours, binary transparency | reach matters most | a halo from soft edges: use `--matte "#ffffff"` with the real background; banding; 10 ms delays |
| APNG | lossless RGBA, each frame replacing the last | lossless alpha, simple loops | support in the target decoder; delta-over frames depend on every earlier dispose and blend, so judge the decoded, composited frames and their total time |
| Animated WebP | lossless, or lossy with `--quality` | small files with alpha | a lossless container cannot restore colours already lost in an indexed intermediate; judge the decoded error, alpha and playback support against the encoder cost |

**Palette (GIF).** One shared palette keeps colours from shimmering. `sequence_encode.py palette --manifest m.json --colours 256` counts the colours each frame really uses, the union over the sequence, and the error each frame would take from one shared palette; the frames that lose most hold the states the palette must be built from. Encode with `--palette-sample 8 --palette-include 0,14` to build from a sample plus the rare but important frames. Dither is off unless `--dither`: on flat colour, dither crawls from frame to frame. With paper grain, test both. `palette --authored colours.json` keeps the older check of declared colour lists.

**What a codec changes.** A lossy codec transforms blocks of pixels into coefficients, quantises them (irreversibly) and codes the symbols losslessly. Only quantisation changes pixels; the other stages change the representation and size. Ringing and blockiness are the quantisation showing. Reduce existing block artefacts before anything magnifies them (see the restoration reference).

## Measure the delivered file against the master

| Measure | Settings to state | What it is for | Limit |
|---|---|---|---|
| PSNR | the peak value (255 for 8-bit code values), the channel representation (luma or RGB), the reference (the aligned lossless master at the same size) | locating where error occurs: always draw the error map | does not say whether the error is visible |
| SSIM | window, data range, grey or colour, compatible images | local luminance, contrast and structure loss | a score, not a verdict; look at the map |
| LPIPS, DISTS | the trained network, the input normalisation | perceptual distance against a reference | needs the model; NOT RUN if unavailable |
| NIQE, BRISQUE | the trained model and its preprocessing | no-reference hints at damage | tuned to natural photographs and unreliable on flat drawn art: on drawn frames report NOT RUN, and wherever a score suggests damage, find it on the frames by eye |

None of these is computed by a script here; compute them with a library you have, state the settings, and then look at the frames. A score never replaces watching the file at speed.

**File-size outliers.** The encoded size of each frame, compared with the median of a comparable series, can point to a blank or missing frame, a changed encoding or a scene change. Compare like with like (same encoder, same kind of frame), inspect the flagged decoded frames, and remember that complexity, keyframes and duration change size legitimately: size alone never establishes quality.

## Enlarge only with a plan

Re-drawing, re-scanning or re-rendering at the larger size gives the most truth; ordinary interpolation gives none that was not there; learned enlargers invent detail. Use a model (a Real-ESRGAN-family restorer, a diffusion super-resolver) only when the invented detail is acceptable, with its scale, strength and degradation fit stated and tiles overlapped to hide seams, and compare against ordinary resampling. Look for invented texture that shimmers from frame to frame, and for changed identity. A face-specific prior alters expression and personal marks, so use it only when that alteration is wanted and compare geometry with the source. For lettering use a text-specific path and validate the result against the intended string by eye and by OCR. Running a 2x model several times in a row to reach a larger scale is an experiment, not a proof of fidelity. No model is installed with this Skill: report enlargement by model as NOT RUN unless one was run.

## Reels and long jobs

- **Reel.** Assemble scenes in order with explicit holds and transitions; normalise compatible canvases (`frame_manifest.py normalise`); add a closing transition only when the reel is meant to repeat; inspect the scene boundaries and the playback timing of the whole.
- **Resumable jobs.** Key each output on its input and parameters (the manifest's SHA-256 does this for frames), write to a temporary name and rename when complete, skip an output whose inputs and parameters are unchanged, never overwrite the source, and never reuse an output whose key has changed. After an interruption, inspect the last output before continuing. The scripts here refuse to overwrite without `--force` and never write over an input.
- **Flashing.** Screen the delivered frames (`flicker_flash.py flash`) and check the delivered loop (`loop_seam.py check`) on the decoded file.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Colours shimmer between frames | per-frame palettes or temporal dither | one shared palette; dither off on flat colour |
| A light halo on a dark page | GIF alpha flattened on white | `--matte` with the real background, or APNG/WebP |
| The file plays slow | delays under 20 ms raised by browsers | merge frames or use APNG/WebP |
| Lines thickened or gaps closed after delivery | resize or palette applied to unprepared art | supersample; test the delivery early |
| Sequence timing differs from the sheet | encoder retimed it | `exposure_sheet.py read --against`, then fix |
| A picture is rotated twice | orientation tag left on rotated pixels | apply the orientation and clear the tag |

## Completion checks

- The master is lossless, the manifest validates, and its total equals the exposure sheet.
- The encoded file was decoded: frame count, delays, total time, loop count and per-frame error were read back.
- The delivery settings were tested on real frames, and sharpening happened last.
- Measures that were not computed are marked NOT RUN, with the reason.
