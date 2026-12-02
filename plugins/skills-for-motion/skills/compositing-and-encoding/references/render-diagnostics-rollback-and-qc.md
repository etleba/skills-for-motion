# Render Diagnostics, Rollback and QC

> **Load when:** a sequence has popping, swimming, shimmer, noise or glitches and the cause is unknown; comparing a revised render with the previous one; measuring quality with PSNR, SSIM, NIQE or BRISQUE; checking that a frame series is whole; rendering only what changed or resuming a long job; rolling back to a known-good render; checking a conform; running a controlled experiment or choosing between alternatives.

## Contents

- Diagnose by layer, in causal order
- Compare two versions
- Measure quality, and know what the measure means
- Check a frame series
- Manifests, rollback and resumable jobs
- Specific diagnoses
- Experiments and choices
- Failure signatures and corrections
- Completion checks

## Diagnose by layer, in causal order

Change one system at a time, and find the layer that fails before touching others: intent and timing, major masses and silhouette, light and material, effects, then finish. Correct the earliest responsible layer and retest everything downstream, so polish never hides a structural fault.

- Keep diagnostic views where the pipeline can give them: alpha, mattes, IDs, normals, depth, motion vectors, lighting components, difference images. Inspect moving contours and identity boundaries without beauty shading, then compare normal, depth and final views to find popping, swimming, tangencies and wrong boundary ownership; this separates a stylisation failure from material and compositing effects, so the attachment or threshold can be fixed. Where the pipeline cannot give them (a flattened render, a delivered file), make substitutes from the frames: an edge map (`edge_detect.py sobel`), a difference between neighbouring frames (`quality_metrics.py diff`) and a luma matte, and read them the same way.
- Isolate material contributions (identity, roughness, normals, displacement, coat, opacity, wear) in diagnostic views, then compare the channel in motion and through the final colour processing.
- Keep a known-good render to compare against. Describe what the moving image currently communicates, keep the relationships that work, isolate the most consequential discrepancy and give a bounded correction with a perceptual retest; an art note that is vague or over-prescriptive cannot be checked.

## Compare two versions

`quality_metrics.py diff --before v1.png --after v2.png --register translation --threshold 0.008 --min-area 16 --sheet sheet.png --mask changed.png`

- Registers the revised image to the previous one by phase correlation (optional), lists the regions that changed by more than the threshold with their boxes (ignoring specks under `--min-area`), and writes a heat map and a review sheet of before, after, heat and a checkerboard interleave. Use it to confirm the scope of a correction and to find collateral changes you did not intend.
- Then judge the two images themselves for improvement. Pixel similarity is not quality: a correct fix changes pixels, a regression may change few.

## Measure quality, and know what the measure means

| Measure | Command | Meaning and limits |
|---|---|---|
| PSNR | `quality_metrics.py psnr --a ref.png --b test.png --channels luma --space encoded [--region x,y,w,h] [--mask m.png] [--map err.png]`, or `--a-dir ref/ --b-dir test/` | the error energy against a reference, in dB, with per-channel values, the worst 32 x 32 block and an error map; state the channels, space and data range with every number; high PSNR can still look wrong and low PSNR can look fine |
| SSIM | `quality_metrics.py ssim --a ref.png --b test.png --window gaussian [--ms] [--map ssim.png]` (or `--window uniform --size 7`) | local structure, contrast and luminance agreement against a reference, with an 11-tap Gaussian window by default; `--ms` is multi-scale; read the map to find where it drops. A high mean can hide a local drop, on luma (the default) it misses colour errors, and a shift of one pixel lowers it on an image that looks the same: align first, use `--channels rgb` or a colour difference for colour, and fix the region where the map drops |
| NIQE | `quality_metrics.py niqe --input f.png --pristine-dir clean/ --model-out niqe.json`, then `--model niqe.json` | a no-reference score from how far a frame's statistics sit from pristine frames; no model is bundled, so you fit it from your own clean frames; lower is closer to pristine; it rises with blur and noise |
| BRISQUE | `quality_metrics.py brisque --input f.png [--model brisque.json]` | reports its 36 natural-scene features; gives a score only with a regression model supplied as JSON (a support-vector regressor with its feature range, trained on human quality ratings); none is bundled and, unlike NIQE, it cannot be fitted from clean frames alone, so name the model and the ratings behind it, or compare the features between frames of one shot and mark the score NOT RUN; without a model it says so |
| LPIPS, DISTS | not bundled | perceptual learned metrics; run them only with their required image normalisation (LPIPS takes RGB scaled to -1 to 1 and names its backbone; DISTS takes 0 to 1) and the actual feature model, and mark NOT RUN otherwise; inspect conflicts with local semantic detail |

- A full-reference measure needs a reference that is actually the intended result; a no-reference score is a screening aid, never approval.
- Report which measure, on which channels and space, over which region, with the reference named. Compare like with like (same crop, same scale, same colour processing). Align the two images first: a shift of one pixel lowers PSNR and SSIM on frames that look the same, so register them (`registration_flow.py estimate` writes the aligned frame) and measure the aligned pair.
- Measure a colour difference in the space the question needs (an Oklab distance, a CIELAB formula, an appearance-space distance) with the reference and conditions stated, and look at the large and the problematic hues instead of assuming perfect uniformity.

## Check a frame series

`sequence_qc.py frames --frames dir/ --pattern "*.png" --expect 1001-1100 --size-ratio 3 --static-mask m.png --fps 24`

Checks the folder as a series: numbering against the expected range (gaps, two files claiming one number, mixed padding), whether every file decodes and has the same size, channels and bit depth, black, empty or non-finite frames, identical neighbours, and three kinds of instability: encoded file size, alpha edges and luminance.

- **Size outliers.** Frames whose encoded size is more than `--size-ratio` times the series median, or less than its reciprocal, are listed. A much larger file is noise, a flash, a glitch or lost compression; a much smaller one is a blank, black or repeated frame. Size is a cheap screen that points at frames to open; it does not say what is wrong, and size alone never establishes quality. Content complexity, keyframes in a video encode and duration legitimately change size, so compare like with like (the same codec, settings and content class), then open and look at the decoded frames that were flagged.
- **Alpha edge instability and luminance pumping.** Frame-to-frame changes in matte edges and in average luminance that a still would not show.
- **Static regions.** `--static-mask` is a mask of areas that must not change; changes there are reported.

## Manifests, rollback and resumable jobs

- `sequence_qc.py manifest build --frames dir/ --out manifest.json --pattern "*.exr"` hashes every frame (size, SHA-256, picture size) and writes a manifest. `manifest check manifest.json` verifies range, gaps, duplicates, files and hashes; with `--against good.json` it lists exactly which frames differ from a known-good render. Roll back, or re-render, only those frames. Keep the manifest with the render it describes.
- `frame_export.py batch --frames in/ --out-dir out/ --command "python tool.py op --input {in} --out {out}" --suffix .png` runs a per-frame command over a folder, writing each result to a temporary name and renaming it, keyed on the input's hash and the command text, so an interrupted job resumes without redoing finished frames, a changed input or command redoes only what depends on it, and nothing is ever written over a source. Failures are listed and the rest are kept. The command template must contain `{in}` and `{out}` (the tool refuses one without them), and `--suffix` sets the output file type; afterwards run `sequence_qc.py frames` on the output folder to confirm the range is whole.
- Bake a stateful simulation in dependency order from a known initial state or checkpoint, keep what a restart needs, and treat a cache as invalid when a model input has changed. Check that every frame and state downstream stages need actually exists before rendering.
- A stale or wrong delivered image: inspect the origin asset, the response and cache information, and the proxy or client copy separately; find the layer serving old content before choosing a regeneration, revalidation or cache remedy.

## Specific diagnoses

- **Render instability across a sequence.** Separate spatial sampling noise, missing motion samples, changing adaptive budgets and denoiser or seed behaviour. Probe spatial and temporal settings independently (the same frame with two seeds, then different frames with the same seed), look at disocclusions and fast edges, and allocate more work where the failure actually is. `quality_metrics.py diff` between seeds measures noise; `denoise_filters.py estimate` gives its level.
- **Thin features in motion.** Move a thin feature through hard pixel phases, rotations and scales at the native frame rate. Tell coverage shimmer (the same frame moving sub-pixel positions) from temporal-history ghosting (a lag that persists after the feature stops), look at motion vectors and disocclusions (`registration_flow.py flow`), then correct width, frequency, contrast, timing, path, blur or sampling and retest the same move. Prefer changing the feature (width, contrast, frequency) when its design allows; when it must stay as drawn, change sampling, blur or timing instead.
- **Recognition survives reduction?** Test small output (`frame_export.py supersample` to the real size), reduced contrast, colour-vision simulation and reduced acuity (a blur, see the frequency reference); replace hue-only distinctions with shape, value, spacing or timing cues and retest the task.
- **Flashes.** Rapid luminance or colour changes are assessed with the applicable flash criteria (in general, no more than three flashes in any one second over an area large enough to count, with a separate limit for saturated red) over the actual displayed area and frame timing; correct the sequence that triggers and retest. The colour Skill's flash screening does the measurement.
- **Pacing.** Inspect individual presentation intervals, repeated frames and long gaps rather than average frame rate (`sequence_qc.py inspect` lists the delays of an animated file); reproduce the triggering action and fix the work that causes the interruption. To find the cost of an animated property, trace it through layout, paint, compositing, allocation and presentation in the target pipeline and change or reduce what is expensive.
- **Generated motion.** Give it explicit temporal structure: authored start, end and key states, spatial anchors, reference or conditioning inputs by role, and a statement of what must stay invariant and what may change. Inspect the sequence for drift or discontinuity between anchors (track the regions that must stay still and read the residuals, tracking reference), and add, move or split conditioning where one span cannot hold the relation. When a generated element (a plate, a texture, a prop) is asked for, write the prompt from the concrete subject, action, attributes bound to their objects and placement, state counts and exact lettering, keep exclusions to failures actually seen, and check the result against them before compositing; the generating-with-ai Skill owns the generation itself.
- **Editorial conform.** When a cut changes, establish exact cut and version identity, the timebase (rational frame rates, drop or non-drop, range inclusivity), referenced media, handles and which shot owns which motion. Diff the old and new cuts into trims, moves, replacements, retimes, inserts and removals, migrate owned motion and cues to the right ranges, then check boundary frames, handles, burn-ins and colour and audio assumptions against the exact conformed cut. `sequence_qc.py manifest check --against` gives the frame-level difference between two renders.
- **Many assets.** A labelled contact sheet at a useful preview scale, with a way to find each original, is how you compare identity, variants and reusable parts before choosing or editing (`sequence_qc.py inspect --contact sheet.png --sample 8` for the frames of one file).

## Experiments and choices

- **One parameter at a time.** Hold the scene and viewing condition fixed and bracket one uncertain style parameter to find a useful range and its failure edge before testing interactions; unrelated changes confound the comparison.
- **Factors that interact.** When one choice may depend on another, design the comparison over combinations of levels, distinguish main effects, interactions, nuisance variation and the unit of observation before reading the result.
- **Stress the system.** Probe above and below normal magnitude and across compressed and extended time, combine dimensions that plausibly interact, and record the first function lost, the cost that becomes dominant and the usable range; change the construction where those limits touch intended use.
- **Choosing among alternatives.** Drop an alternative only when it fails a real requirement that cannot be traded off, or is no better on every criterion and worse on at least one; keep incomparable alternatives for the actual trade-off. Compare the rest with separately defined value functions and an explicitly weighted additive model only when trade-offs are meaningful, with stable anchors, no duplicate measures and hard constraints applied first. Test the conclusion by varying plausible weights, omitting criteria or alternatives and seeing which rankings change, and state the range you tested instead of claiming robustness.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| a fix changes other parts of the frame | collateral change | `diff` before and after, find regions |
| good PSNR, bad look | metric blind to the defect | look at the frames, use a structural or perceptual measure |
| one frame in a render is huge | noise or glitch | open it, rerender it |
| a re-render redoes everything | no manifest or batch keys | manifest against the good render, `batch` |
| shimmer on thin lines | pixel-phase coverage | change width, blur or sampling, retest the same move |
| quality score without a model | NIQE or BRISQUE without a fit | fit on clean frames or mark NOT RUN |

## Completion checks

- [ ] The failing layer was found before changes, and the earliest cause was corrected and downstream retested.
- [ ] Before and after were compared, and the images were judged separately from the numbers.
- [ ] Every metric states channels, space, region and reference; metrics that could not run say NOT RUN.
- [ ] The frame series was checked for range, gaps, size outliers and static regions.
- [ ] A manifest of the good render exists, and reruns touch only what changed.
