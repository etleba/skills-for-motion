---
name: compositing-and-encoding
description: "Build, repair, measure and deliver motion imagery as composites: keyed and refined mattes, premultiplied alpha, layer stacks with animated masks and blend modes, light wrap, tracking and corner-pinning, lens and displacement warps, denoising, deblurring and sharpening, mask morphology and edge finding, echoes, trails and loop seams, hatch, halftone, plate-offset and scanline looks, and frame sequences encoded to APNG, WebP, GIF or video with decoded checks, quality metrics and rollback. Use when the job is a shot, frame or sequence to composite, clean, stylise, time, export or verify; do not use for static-only design with no temporal behaviour to design or evaluate, for 3D asset or simulation setup, or for grading operations the colour Skill owns."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, SciPy, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks."
---

# Compositing and Encoding

<identity>
Make composites that hold together frame after frame and survive delivery. Layers carry fractional coverage, so do the arithmetic where it is true: on associated colour in linear light, with edge colour that exists, geometry that is sampled by inverse mapping, repairs in the order the damage happened, and effects that share the plate's camera, blur, grain and light. Measure the real frames with the scripts, look at the result in motion at the delivered size, and ship files that have been decoded and compared with their source.
</identity>

<constraints>
1. Every operation that mixes pixel values (over, filter, resize, warp, defocus, motion blur, deblur, blend) MUST run on associated colour in linear light, and edge colour MUST be extended into empty pixels before any filter, resize or warp. The only exceptions are reproducing a host that blends code values, and the repairs and analyses whose models are defined on code values (denoising, deblocking, burst merging, exposure fusion, sharpening, band edits and edge finding, `--space encoded`); the composite MUST say which steps used code values.
2. The alpha convention, colour space, bit depth, size and frame range of every input MUST be read from the file, never from its name or label. Scene-linear, emissive and wide-gamut values MUST stay in float files until the last write.
3. A matte MUST come from a soft ramp (never a single threshold), MUST be viewed over dark, light, mid and saturated backgrounds, and, for a moving shot, MUST be measured for chatter before it is trusted.
4. Every geometric operation MUST state its origin, order and pivot and MUST resample by inverse mapping. Reductions MUST be filtered or supersampled, displacement MUST be checked for folding, and a lens-distorted plate MUST be composited undistorted and redistorted afterwards.
5. A track MUST be judged by playing its overlay, never by its residual alone; weak and lost frames MUST be handled by hand or keyed, and foreground that crosses a pinned element MUST be held out.
6. A repair MUST be chosen from a measured defect and judged by what it removed. Repairs MUST run geometry, compression artefacts, noise, blur, upscale, then sharpen, with sharpening last after the final resize; learned restoration MUST be compared with its source.
7. Motion blur MUST sample every changing quantity at the shutter's times, a loop seam MUST be measured at its real timing, and a hidden reset MUST pass the whole-frame leak check.
8. Stylised marks MUST declare whether they are anchored to the surface or to the screen, small type, faces and thin features MUST survive the treatment, and the treatment MUST be judged in motion at the delivered size.
9. Every encoded file MUST be decoded and compared with its source: frames, delays, play count and composited result. A conversion MUST change values, not labels, and a size change MUST name its placement; silent crop or stretch is FORBIDDEN.
10. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that ran on the real files, with channels, space, region and reference stated; a metric whose model is absent (NIQE, BRISQUE, LPIPS, DISTS) is NOT RUN. Runtime dependencies MUST stay inside this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Order of work for a shot

1. **Name the job and the delivery.** Write what the composite must do, the delivered format, size, frame rate, alpha and colour space, the host that plays it, and what must stay legible (faces, type, contacts, thin lines).
2. **Inspect every input.** Check alpha convention, colour, depth, size, orientation and frame range from the files. Fix what disagrees before building.
3. **Pull and refine mattes.** Key or matte with soft thresholds, remove spill from the foreground colour, extend edge colour, and measure chatter over the shot.
4. **Repair plates in causal order.** Orientation and lens, compression artefacts, noise, blur, upscale; sharpen last.
5. **Track and place.** Track a flat textured region, read the overlay, pin or stabilise, and round-trip the lens.
6. **Build the stack.** Order layers from the picture, give each mask a stated coordinate space, edge and relationship to its content, and test the doubtful orders.
7. **Integrate.** Match black and white levels, balance, grain, blur and edge softness; add wrap, contact and atmosphere; keep float until a deliberate gamut map.
8. **Add effects and treatments.** Specify an effect as a whole, protect what must stay legible, anchor marks, and check the stylisation in motion.
9. **Fix time.** Choose the shutter, cadence and holds; build trails with bounded history; close loop seams or hide resets and measure them.
10. **Export, check, roll back, hand off.** Write the sequence with explicit timing, convert, encode, decode and compare, test the delivery settings through the real codec, check the frame series, keep a manifest of the good render, and report what was not run.

## Failure signatures and where to look

| Signature | Likely cause | First move |
|:---|:---|:---|
| dark or light fringe at a cut-out edge | filtering straight colour, or no edge colour under zero alpha | `alpha_composite.py edge-extend`, then filter |
| mid-coverage edges too dark | blending encoded values | composite in linear light |
| matte crawls or flickers | hard key, noisy plate | soft ramp, refine to plate edges, `matte_extract.py chatter` |
| pinned layer slides | track locked to an outline or drifting | play the overlay, simpler model, key by hand |
| displacement tears or doubles content | field folds | lower amplitude, raise scale |
| ripples or loud noise after deblurring | wrong PSF or no regularisation | Wiener or CLS with the noise estimate |
| blocks become texture after upscaling | artefacts not removed first | `restoration_ops.py deblock` before upscaling |
| blur breaks into copies | too few shutter samples | more samples or subframes |
| hitch at the loop point | doubled endpoint or velocity jump | measure the seam, drop the duplicate |
| hatching or dots slide over the action | screen-anchored pattern | anchor to surface coordinates |
| GIF halo on a dark page or slow playback | binary alpha flattened on white, sub-20 ms delays | matte per background, retime, or APNG or WebP |
| a re-render redoes everything | no manifest or batch keys | `manifest check --against`, `frame_export.py batch` |

## Cross-domain conditions that change a composite

Apply these only when present; the owning reference holds the detail.

- **Colour:** the grading and gamut operations belong to the colour Skill; here you decide coordinates, match the plate and keep float until a deliberate map.
- **Camera and 3D:** lens model, filmback and projection decide whether an element shares the plate's camera; reconstructed scenes are checked on held-out frames, in image space.
- **Simulation and effects:** passes arrive with stated alpha and colour; judge the macro event before detail and protect faces and contacts with holdouts and emission.
- **Type and brand:** letterforms can be masks and mattes; small type must survive plate offsets, scanlines and compression.
- **Delivery hosts:** SVG, Lottie, GIF, APNG, WebP and video differ in alpha, colour and timing; test the real embedding path.
- **Access:** flash screening and reduced-motion variants belong to the colour and accessibility Skills; here the file must decode to the still and the loop it claims.

## Readiness to deliver

A composite is ready when every input was inspected, mattes hold over every backdrop and across the shot, edges carry colour, geometry and tracks were judged by eye, repairs ran in order with the sharpening last, the element shares the plate's light, blur and grain, effects leave faces and contacts legible, loops are measured at their real timing, encoded files were decoded and compared, the delivery settings were tested through the real codec, the series is whole with a manifest of the good render, and every check is reported only as run.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference.
- **Hard gate first:** associated linear light, edge colour, matte quality, track honesty, legibility of faces, type and contacts, decoded delivery and honest status are pass-or-fail conditions applied before any preference or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before choosing the operation, the colour space it runs in and the check that will prove it on decoded frames.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs, and the other reference supplies only the interface detail.
- **Other Skills:** an operation that another Skill owns (grading, gamut mapping, flash screening, simulation, 3D building) is applied through that Skill; never load its internal files.
- **Conflicting sources:** the user's brief comes first, then the delivered file or host behaviour as observed, then the owning reference. Report a contradiction instead of averaging it away.

| Unresolved question | Reference to load |
|:---|:---|
| alpha conventions, over, edge colour, keys, trimaps, matting, despill, raster logos, model masks | `references/matte-edge-and-premultiplication.md` |
| layer order, stack files, animated masks, track mattes, blend modes and space, order tests, pigment mixing, double exposure, surface and transition decisions | `references/layer-order-masks-and-mattes.md` |
| cleaning, growing, filling, outlining masks, regions, contours, skeletons, edges, lines, circles, detail density | `references/mask-morphology-regions-and-edges.md` |
| noise, grain, impulse and speckle, filter choice, authored line boil | `references/denoise-and-edge-preserving-filters.md` |
| bands, sharpening, spectra and periodic contamination, pyramid blends, transforms, perceived scale, focus transitions | `references/frequency-scale-and-sharpening.md` |
| deblurring, compression artefacts, exposure fusion, bursts, text captures, upscaling and learned restoration, sensor data | `references/restoration-upscale-and-compression.md` |
| matrices, fit, warps, corner-pins, displacement, lens distortion, registration, orientation metadata, coordinate conversions | `references/geometry-registration-and-transforms.md` |
| tracking, stabilising, flow, plate integration, reconstructed scenes, drift in captured and generated sequences | `references/tracking-matchmove-and-integration.md` |
| working and viewing coordinates, plate matching, contact and depth cues, grading in a composite, gamut, perception, materials, viewing conditions | `references/colour-tone-light-and-material-integration.md` |
| hatching, halftone, plate offsets, painterly smoothing, stamps, highlights, scanlines, camera-dependent lines | `references/stylised-image-treatments.md` |
| effect specification, where a cue lives, passes, holdouts, material failure, type from particles, medium and cost | `references/effects-design-and-integration.md` |
| shutter and motion blur, cadence, echoes, loop seams, hidden resets, return frames, reversal, retiming | `references/loops-trails-and-temporal-effects.md` |
| vector or raster choice, rasterising, supersampling, sequences and timing, conversion, retiming, APNG, WebP, GIF, delivery tests, print, reels | `references/svg-raster-format-and-export-fidelity.md` |
| diagnosing a render, comparing versions, metrics, frame-series checks, manifests, rollback, resumable jobs, experiments and choices | `references/render-diagnostics-rollback-and-qc.md` |

### Which reference governs when two overlap

- **Matte and layer:** the matte reference owns coverage, edges and keys; the layer reference owns how layers combine, mask and order.
- **Mask and filter:** morphology owns binary shapes and edge maps; denoise and frequency own tone and texture bands.
- **Repair and delivery:** restoration owns undoing damage; export owns what the codec and the host do to the result.
- **Geometry and tracking:** geometry owns the maths of a map; tracking owns measuring motion and using it.
- **Colour and integration:** the colour reference owns the decision around colour in a composite; the colour Skill owns the colour operations.
- **Treatment and effect:** the stylised reference owns image looks; the effects reference owns an effect as an element of the shot.
- **Time and delivery:** the temporal reference owns how motion is sampled and closed; export owns how the timeline is written and encoded.
- **Checking:** diagnostics owns which tool checks which layer; the owning reference owns the fix.

### Scripts that build and measure

Run `--help` before first use. Each script builds or measures a bounded thing and has `--self-test`; every script that writes a file refuses to replace it unless `--force` is given and never writes over its input. Numpy, Pillow and scipy are required; `frame_export.py delivery-test` also needs ffmpeg and `denoise_filters.py bm3d` needs the `bm3d` package, and each reports NOT RUN without it.

- When combining layers, converting alpha, diagnosing a file's alpha convention, extending edge colour or laying a cut-out over test backgrounds, run `scripts/alpha_composite.py` (`over`, `premultiply`, `unpremultiply`, `check`, `edge-extend`, `sheet`, `sample`).
- When pulling a matte, building a trimap, refining, removing spill or measuring matte chatter, run `scripts/matte_extract.py` (`key`, `trimap`, `matte`, `refine`, `despill`, `chatter`).
- When cleaning, growing, filling, outlining, labelling, tracing, hulling, thinning or pattern-matching a mask, run `scripts/mask_morphology.py`.
- When finding gradients, edges, lines or circles, mapping edge density, or stabilising edges over a sequence, run `scripts/edge_detect.py`.
- When removing noise or choosing a filter by measurement, run `scripts/denoise_filters.py` (`estimate`, `gaussian`, `median`, `bilateral`, `guided`, `nlm`, `bm3d`, `tv`, `diffusion`).
- When editing bands, sharpening, reading a spectrum, notching periodic noise, building or blending pyramids, applying a transform basis or taking a codec apart, run `scripts/frequency_ops.py`.
- When deblurring, deblocking, fusing exposures, merging a burst or preparing text captures, run `scripts/restoration_ops.py`.
- When transforming, fitting to a canvas, warping, corner-pinning, displacing, correcting a lens or normalising orientation, run `scripts/geometry_transform.py`.
- When aligning frames, tracking a region, estimating flow, stabilising or summarising a track's residuals, run `scripts/registration_flow.py`.
- When comparing two versions or scoring quality, run `scripts/quality_metrics.py` (`diff`, `psnr`, `ssim`, `niqe`, `brisque`).
- When inspecting a file's real header, checking a frame series, building or checking a manifest or searching for a loop's return frame, run `scripts/sequence_qc.py`.
- When writing a sequence with timing, converting canvas, depth, colour or alpha, supersampling, retiming, encoding APNG, WebP or GIF, testing a codec's effect or running a resumable batch, run `scripts/frame_export.py`.
- When stacking layers with animated masks and mattes, testing order, wrapping light, growing a matte, transforming or filtering a layer, blurring along a path, building echoes, closing a loop seam or checking a hidden reset, run `scripts/composite_effects_builder.py`.
- When hatching, mixing pigment, separating plates, stamping a contour, screening a halftone, smoothing selectively or imitating scanlines, run `scripts/stylise_treatments.py`.
- `scripts/_comp_io.py` and `scripts/_comp_core.py` are imported by the other scripts for file reading and writing, transfer functions, filters and resampling; never run them directly.
- `scripts/_schema_check.py` is imported by `scripts/composite_effects_builder.py` (stack) and `scripts/geometry_transform.py` (pin) to validate the stack and track files against their schemas; never run it directly.

### Assets and the contracts they carry

- When filling in a real job, use `assets/compositing-and-encoding-production-template.md`: the worksheet for inputs, mattes, geometry, stack, integration, effects, time, repair, export, quality and delivery.
- When writing a layer stack, follow `assets/layer-render-manifest.schema.json`, the input contract of `composite_effects_builder.py stack`.
- When recording or reading a tracked plane, follow `assets/tracking-and-matte-handoff.schema.json`, the track file written by `registration_flow.py track` and read by `geometry_transform.py pin`.
</resource_routing>

<output_format>
Deliver the composite, files, specification, critique or fix first. Then give only what someone needs to rebuild or trust it:

- the job: delivery format, size, rate, alpha and colour space, and what had to stay legible;
- the build commands, in order, with inputs and outputs;
- the checks run with their results (PASS, WARN, FAIL or NOT RUN) on the real files, each with the receipt or file;
- what was changed between the previous and the revised version, and what was not intended;
- hosts, devices, models and conditions not tested.

Do not claim a render, playback, host test, metric or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: mixing ran on associated linear colour with edge colour extended; inputs were inspected from the files and float stayed float; mattes were viewed over several backdrops and measured for chatter; geometry stated its pivot and was sampled by inverse mapping; tracks were judged by their overlay; repairs ran in order with sharpening last; shutter samples, loop seams and hidden resets were measured; stylised marks are anchored on purpose and small features survive; every encoded file was decoded and compared; and every check is reported only as run.
</constraints_reminder>
