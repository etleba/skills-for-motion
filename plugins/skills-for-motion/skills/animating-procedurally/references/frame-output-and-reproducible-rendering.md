# Frame Output and Reproducible Rendering

> **Load when:** a procedural renderer hands frames to anything else (an encoder, a compositor, another machine); when a render must be reproduced or compared across seeds, machines or versions; when durations, canvas, depth, alpha or metadata must be fixed for delivery; or when judging what resampling, upscaling or compression did to rendered frames.

Contents: the frame contract; running a renderer inside limits; reproducing and comparing renders; exposure and timebase; spatial sampling and delivery conversion; subframes and alpha; browser and text capture; measuring quality; interchange and reels; failure signatures; completion checks.

## The frame contract

Whatever renders the frames, the next stage needs the same facts: the order of the frames, the canvas, the alpha convention, the colour interpretation and how long each frame is shown. Write them down once, at the boundary, as a manifest (`assets/frame-manifest.schema.json`, checked by `scripts/_schema_check.py`).

`scripts/frame_manifest.py build --frames-dir out/ --fps 24 --output manifest.json [--pattern "*.png"] [--durations durations.json] [--force]` scans a folder in natural order (`f2` before `f10`), hashes each frame, records its decoded size and mode, and gives each frame a duration in whole ticks of a rational timebase. `--fps` takes a number or a ratio such as `24000/1001`; `--durations` is a JSON list of per-frame ticks for holds and uneven timing. Ticks add up exactly, so a long sequence never drifts the way summed floats do.

`scripts/frame_manifest.py check --input manifest.json [--output report.json]` follows the manifest into the files:

- FAIL `missing-frame-file`, `hash-mismatch`, `container-integrity` (PNG chunk CRCs, zlib stream), `decode-failure`, `canvas-mismatch`, `duplicate-path`, `nonpositive-duration` and `duration-sum`;
- WARN `mode-drift` (frames mixing pixel modes, for example alpha appearing partway) and `blank-frames` (a flat single-value frame, usually a render that failed silently);
- a PASS note `identical-neighbours` lists consecutive identical frames, which may be one longer exposure if the format allows.

Treat a frame sequence as delivered only when `check` passes on the folder the next stage will read.

## Run a renderer inside limits

`scripts/frame_manifest.py run --command "python render.py --out {out_dir} --seed {seed}" --out-dir out/ --fps 24 [--seed 7] [--width W] [--height H] [--frames N] [--timeout S] [--max-files N] [--max-bytes B] [--env NAME] [--output ...] [--force]` fills `{out_dir}`, `{seed}`, `{width}`, `{height}` and `{frames}` into the command, runs it with a minimal environment (the path and system root, plus `PYTHONHASHSEED=0`, `TZ=UTC` and `LC_ALL=C`, and only the variables you name with `--env`), enforces the timeout and the file and byte limits, then builds and checks the manifest, written beside the output folder as `<folder>.manifest.json`. A non-zero exit, a timeout (FAIL `timeout`), output over the limits (FAIL `output-limit`), a wrong frame count (FAIL `frame-count` when `--frames` is given) or a failed check is a FAIL. It refuses a non-empty output folder without `--force`.

Make the renderer's inputs explicit rather than ambient: a seed argument, the canvas, the frame count and the output folder, with nothing read from the clock, the machine or the working directory. Seed any randomness before the scene is built.

## Reproduce and compare renders

`scripts/frame_manifest.py compare --a one.manifest.json --b two.manifest.json [--tolerance 0.5]` (folders also work, with `--fps`) lists per-frame hashes and, for frames that differ, the largest difference in 8-bit levels, PSNR and SSIM. A frame is bit-identical, pixel-identical with a different container, within tolerance, visibly different or a different size. FAIL `renders-differ` means the render is not reproducible under these conditions; WARN `not-bit-identical` means it is equivalent for review but not for reuse by hash.

Use it to answer concrete questions: the same seed on two machines, a Python or numpy upgrade, thread count, a changed library. If hashes differ, check seeds, versions, thread counts and float settings, in that order, and decide whether the difference is acceptable for the delivery. This Skill's seeded commands draw from integer hashes of the seed, so a seed gives the same output wherever the arithmetic is the same; floating-point results from numpy can still differ in the last bits between libraries and CPUs, which is exactly what `compare` and its tolerance are for. A renderer you add is only as reproducible as you make it.

## Exposure and timebase

A frame is a state with a presentation interval. Build the schedule with explicit durations: a hold is one frame shown longer, and a transition boundary stays a boundary. Merge only truly unchanged neighbours (`check` lists them), and validate that times are monotonic and the total is what the brief asked for before export.

Delivery formats count time in coarser units (GIF in hundredths of a second, some players in whole frames). Convert from the master timebase by distributing the rounding error across the sequence, rounding each frame's end time cumulatively rather than each duration alone, so 24 fps does not collect a drift of a second a minute. Respect the target's minimum and maximum delay, keep important boundaries where you can, and compare the requested timing with the timing read back from the delivered file. Encoders and the formats' own limits belong to the delivery work for that format; the manifest is the master they are built from.

## Spatial sampling and delivery conversion

- **Supersampling.** Render at a higher scale, scale every spatial quantity consistently (line widths, offsets, blur radii, noise cell size, particle size), then filter down to the delivered raster. Compare filters and scales at the actual display size, with thin features, high-contrast edges, transparency and subpixel motion in the test.
- **Logical grid.** For a discrete raster, coordinate the logical grid, the backing store, the display size, the device density and any input transform. Choose nearest-neighbour or smooth scaling by the content (categorical cells or continuous tone), and test fractional scales and translation phases.
- **Sharpen last.** Apply limited sharpening after the final resample only, and compare with the unsharpened version for halos, ringing, damaged small glyphs and amplified compression structure. Choose the operation and strength at the display size.
- **Canvas, depth, colour and alpha.** Convert to the declared canvas, channel depth, colour interpretation and alpha representation as a deliberate step, writing the result separately and checking every decoded frame. Decide resampling, profile conversion, straight or premultiplied alpha and unsupported precision explicitly; `check` reports mode drift but does not choose for you.
- **Orientation and metadata.** Normalise orientation so the stored pixels and the orientation tag do not disagree, and decide what technical metadata to keep, change or strip for the delivery. A rotated image with a stale tag is turned twice by some viewers and not at all by others.

## Subframes and alpha

- **Shutter.** Motion blur is integration over an explicit shutter interval: sample every changing state (camera, transforms, deformation, field time) at the needed subframe times within the interval, then average in linear light. Choose the shutter for the motion and its readability. Where topology changes between subframes, do not interpolate vertices that do not correspond; blend rendered images or change the construction. This Skill supplies the subframe times and the sampled states; the averaging of rendered subframes belongs to the compositing and colour tools.
- **Alpha over.** Compose with fractional alpha only on associated (premultiplied) colour, convert between associated and unassociated deliberately, and keep the output's alpha convention. Keep RGB and coverage consistent through colour operations, filtering and temporal sampling, and treat zero coverage and extended-range or emissive values on purpose. Declaring a frame's alpha format is not the same as combining layers.

## Browser and text capture

- **Capture at logical times.** For a browser-rendered animation, wait for assets and layout, fix the viewport and sampling conditions, seed randomness before the scene initialises, seek through the renderer's time interface and wait for that frame's actual completion before capturing. Wall-clock screenshots record the capture speed, not the animation.
- **Fonts.** Map each requested face, style and weight to the actual font resource or variable-axis range, and check which font and metrics the renderer used. Look for missing glyphs, substituted weights and platform metric differences, and supply the right file or change the layout on purpose. Record the font files the render used.
- **Text at low resolution.** For text that must survive a resolution change, re-render it from the text at the target size, or use a text-specific reconstruction, and validate against the intended string by comparing glyph structure and reading it (by eye or OCR), not by photographic sharpness.

## Measure quality

- **PSNR** needs a declared numeric range, channel representation and aligned reference, then a look at where the error sits. **SSIM-family** measures compare local luminance, contrast and structure on compatible images with a stated configuration. `compare` computes both (range 0 to 1, SSIM on luma with a Gaussian window of sigma 1.5). They locate numerical drift and do not say whether a viewer notices it.
- **LPIPS, DISTS, NIQE and BRISQUE** need their trained models and preprocessing; this Skill does not compute them. Use LPIPS and DISTS only against a suitable reference with the required normalisation, and inspect conflicts with local detail. Use NIQE and BRISQUE only as no-reference diagnostics on content they were trained for, and check the suspected damage by eye. If the model is not available, report the check as NOT RUN.
- **Learned and diffusion upscalers** invent detail. Fix the scale, the match between the degradation and the model, tile and overlap handling, and conditioning and reconstruction strength; compare invented detail, required identity and consistency across adjacent frames, and see whether stochastic detail flickers in motion. Prefer a direct re-render at the target size, which this Skill can usually do.

## Interchange and reels

- **Interchange.** Choose the representation from what the receiver must retain. Bake unsupported constraints and procedures at enough temporal samples, keep the editable procedural source, then re-import the bake and compare transforms, deformation, camera and timing against the source.
- **Reels.** Assemble stills or completed scenes in order with explicit holds and transitions, normalise compatible canvases, include a closing transition only when the reel will repeat, and inspect both the scene boundaries and the final playback timing.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Frames play in the wrong order | names sorted as text, not as numbers | `build` sorts naturally; check the order in the manifest |
| Duration drifts over a minute | per-frame rounding to the delivery unit | round cumulative end times |
| The same seed gives different frames on two machines | undeclared input, thread count, version or float setting | `compare`; narrow down by changing one factor |
| A frame is flat | the render failed silently | `blank-frames`; read the renderer's stderr tail |
| Halos on edges after delivery | sharpening before the last resample, or twice | sharpen once, last |
| Fringes on transparent edges | straight and premultiplied alpha mixed | convert deliberately; composite only associated colour |
| Text looks substituted | missing font resource | read the font used; supply the file |
| Metric says fine, shot looks wrong | PSNR or SSIM used as a quality verdict | look at the frames; use the metric to locate change |

## Completion checks

- [ ] The frames are in a manifest with canvas, alpha interpretation and tick-exact durations, and `check` passes on the delivered folder.
- [ ] A renderer run used explicit inputs and limits; reproducibility claims come from `compare`, not from hope.
- [ ] Delivery conversion (scale, sharpen, depth, alpha, orientation, timebase) was applied once, in order, and read back from the delivered file.
- [ ] Metrics that were not computed are marked NOT RUN, and the frames were looked at.
