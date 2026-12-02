# Renderer Sampling and Supersampling

> **Load when:** a render aliases, crawls, shimmers, flickers, boils or stays noisy; choosing supersampling factors, downsampling filters, sample budgets, motion-blur sampling or a denoiser; exporting frame sequences with alpha; or simulating a screen or scan-line medium that meets the output pixel grid.

## Contents

Name the sampling problem first; supersample with every spatial quantity scaled; thin features through pixel phases; find where the budget stops mattering; diagnose instability across a sequence; motion blur as integration over the shutter; denoisers and what they do to the look; frame sequences and alpha; failure signatures; completion checks.

## Name the sampling problem first

Different artefacts need different samples. More resolution is not a universal fix.

| Artefact | Dimension | Remedy | Wrong remedy |
|---|---|---|---|
| jagged or crawling edges, thin lines that pulse | spatial aliasing | supersample, filter the reconstruction, widen or soften the feature | more light-transport samples |
| fine texture that shimmers or moires | texture aliasing | mip and anisotropic filtering, a coarser band, supersample | denoising |
| stepping or strobing of fast motion | temporal aliasing | motion blur over a shutter interval, more subframes | spatial supersampling |
| grain-like noise that changes every frame | Monte Carlo noise | more samples where it fails, adaptive sampling, a denoiser with a converged reference | resolution |
| noisy shadows and volumes | light-transport and volume sampling | per-light or volume samples, step size | global samples everywhere |
| detail that pumps or smears over time | denoiser history or changing adaptive budgets | stable settings, more input samples, temporal-aware denoising | stronger denoising |

Classify with `scripts/quality_diagnosis.py symptoms --image frame.png` (noise in 8-bit levels, banding, edge width, ringing, near-limit energy) and, on sequences, `scripts/lookdev_lab.py shimmer --frames seq/` (fine change that keeps reversing direction is aliasing, noise or boil; steady change is motion).

## Supersample with every spatial quantity scaled

Render at an integer factor, then filter down to the delivered raster.

1. Plan with `scripts/supersample_proof.py plan --size 1920x1080 --factors 1,2,4 --scale line_width_px=1.5 --scale blur_px=3 --scale grain_px=0.8` (or `--spec plan.json` holding `output` width and height, `factors` and `scale`; `--channels` and `--bytes` set the memory estimate). It gives render size, pixel count, relative pixel work (factor squared) and frame memory, and scales every quantity you list. A line width, blur radius, grain size, glow falloff or texture filter width left in output pixels shrinks when the frame is reduced and changes the look.
2. Render at the chosen factor.
3. Reduce in linear light, premultiplied by alpha: `supersample_proof.py downsample --input hi.png (--factor 4 | --size WxH) --filters lanczos3,mitchell,bicubic,triangle --outdir down/ --sheet down.png --zoom x,y,w,h [--bits 16]`, with `--zoom` in output pixels. Box is always added as the reference. Each candidate is written with a sheet at 1x and an enlarged crop; the report gives the overshoot each filter adds beside isolated strong edges over the box result at the same edges (`added_overshoot_vs_box`, so rims and highlights in the scene cancel), its CIEDE2000 difference from the box result, and, for images with alpha, the edge colour error a non-premultiplied resize would have caused. Reducing a 1920 x 1080 test render by 4, lanczos3 added 11.3 levels of overshoot at the 95th percentile, mitchell 2.1 and triangle 0.8.
4. Choose by looking at the delivered size, including thin features, high-contrast edges, transparency and moving sub-pixel positions.

| Filter | Character | Use |
|---|---|---|
| box (area) | no ringing, softest | reference, high-contrast graphics |
| triangle | soft, no ringing | grain and texture that must not sharpen |
| mitchell (B = C = 1/3) | balanced, mild ringing | general renders |
| bicubic (a = -0.5) | sharper, some ringing | detail-led frames |
| lanczos3 | sharpest, rings at hard edges | soft, low-contrast content; check halos |

Spatial supersampling cures spatial aliasing only; it will not fix temporal aliasing or Monte Carlo noise.

## Thin features through pixel phases

A feature narrower than a delivered pixel covers different amounts of each pixel as it moves, so its brightness and width pulse even when its motion is smooth. Move thin features (lines, hair, wires, text, specular glints) through difficult pixel phases, rotations and scales at native frame rate. Separate coverage shimmer (pulsing tied to position) from temporal-history ghosting (trails behind moving edges from temporal anti-aliasing or denoising), and inspect motion vectors and disocclusions where history is involved. Correct width, frequency, contrast, timing, path, blur or sampling, then retest the same move.

`scripts/supersample_proof.py phase --widths 0.5,1,2 --angle 3 --factors 1,2,4,8 --filters box,triangle,lanczos3 [--frames 16] [--size 64]` renders an analytic thin line point-sampled at each factor, moves it through sub-pixel offsets, reduces it with each filter, and reports how much its total brightness (`energy_cv`) and its peak (`peak_cv`) vary from frame to frame, with the smallest factor that keeps each width and filter under the limit (`--limit`, default 2% energy variation). It shows the trade before rendering the real shot: a 0.5 px line at one sample per pixel varied 7.1% in energy from frame to frame, and two samples per pixel in each direction brought it under 0.2% with box, mitchell or lanczos3; lines of 1 and 2 px stayed under 1% at one sample. Peak brightness still pulsed 0.5 to 1.2% after supersampling, which matters for glints and specular lines.

**Measured on a moving frame.** On a 10-frame camera pan over a checker floor, `lookdev_lab.py shimmer --align --region` with one sample per pixel gave a fine-change 99th percentile of 0.083 code values; nine samples per pixel cut it to 0.035 but did not remove it, and in both the fine change reversed direction about 55% of the time. Samples buy less as they rise (nine times the samples cut the crawl by a little more than half), so where crawl remains after a modest factor, filter or simplify the detail instead; give two runs the same `--map-scale` and compare their heat maps to see where it remains.

**Screens and scan lines.** A simulated display (scan lines, pixel grids, phosphor persistence) carries a periodic structure that moires when it nears the delivered pixel pitch. Coordinate its period with the output sampling, keep the readable core of letters and shapes inside the structure, and proof the resize and encode (`output_proof.py`).

## Find where the budget stops mattering

1. Render the same frame (a difficult one: glossy, shadowed, volumetric, moving) at increasing budgets, for example 16, 64, 256, 1024 samples.
2. Run `supersample_proof.py converge --renders r16.png,r64.png,r256.png,r1024.png --budgets 16,64,256,1024 --deliver 1920x1080 --bits 8 --times 12,45,180,700`. Each render is delivered (resized, quantised) and compared with the highest budget and with the next budget (CIEDE2000 mean and 95th percentile), with an estimate of remaining noise and the render time.
3. The report names the first budget whose further steps all stay under `--threshold` (95th-percentile CIEDE2000, default 1): beyond it, more cost no longer changes the delivered image. The highest budget still contains its own noise, so steps between high budgets never reach zero. The report warns `not-converged` when even the top step exceeds the threshold, and `converged-at-lowest` when the lowest budget already delivers the same image, so the real edge lies lower.
4. Converge at the delivered size, not the render size. Four renders of a test frame at 4, 16, 64 and 256 samples never converged under a threshold of 3 at their own 480 x 270 size (the 256-sample render still carried 4.2 levels of noise); delivered at half size, the image stopped changing at 64 samples.
5. A converged still can still shimmer in motion: run the chosen budget on a short sequence through `lookdev_lab.py shimmer`.

Include motion and the difficult lights and materials in the test; stop when the delivered appearance no longer changes materially.

## Diagnose instability across a sequence

Separate four causes and probe each independently: spatial Monte Carlo noise; missing motion samples; adaptive sampling that spends different budgets on different frames; and denoiser or seed behaviour. Seeds matter: a seed that changes every frame makes noise boil; a fixed seed makes a static noise pattern that sticks to the screen while the image moves under it. Inspect disocclusions and fast edges, where history-based methods fail first, and spend extra work where the failure occurs rather than everywhere.

## Motion blur as integration over the shutter

Render motion blur by integrating the changing scene over an explicit shutter interval: sample camera, transforms, deformation and other changing state at the subframe times needed, with enough subframes that edges move about a pixel or less between them. Choose the shutter angle for the intended readability of the motion. Where topology changes over the interval, do not pretend incompatible vertices interpolate; sample the states or use velocities. Spatial supersampling does not replace shutter samples.

## Denoisers and what they do to the look

A denoiser removes texture and fine material cues along with noise. Judge it against a converged reference: compare the fine band (`scripts/material_cue_lab.py bands`) or the detail terms of `scripts/look_lock.py signature` before and after, on the hero material, in motion. Prefer renderer-aware denoisers that use albedo and normal passes and motion vectors. Denoising a low-sample render until detail pumps between frames is a sampling problem disguised as a finish.

When filtering is done on images (references, captured plates, or a pass the renderer cannot denoise):

| Method | Controls | Keeps | Watch for |
|---|---|---|---|
| Gaussian smoothing | sigma against the detail to keep | nothing finer than sigma | everything softens equally |
| bilateral | spatial sigma and value-difference sigma | strong edges | flattened fine texture, stair-stepped gradients |
| guided filter | guidance image (albedo or normal pass), radius, regularisation | structure present in the guide | halos where the guide lacks an edge |
| non-local means | patch size, search window, strength against the noise level | repeated texture | smeared unique detail at high strength |
| block-matching collaborative filtering | matched patch groups, transform-domain shrinkage, a noise estimate | detail in strongly self-similar images | needs a correct noise level |
| total-variation | fidelity against regularity | flat regions and edges | staircasing, lost fine texture |
| anisotropic diffusion | conductance, step size, number of iterations | edges above the conductance | over-iteration flattens texture |

Estimate the noise level first (`quality_diagnosis.py symptoms` reports it in 8-bit levels).

**Motion estimates.** For CG, use the renderer's motion vectors. Image-estimated optical flow fails at occlusions, weak texture and inconsistent displacement; check it before using it for temporal filtering or alignment. `lookdev_lab.py shimmer --align` removes only a whole-frame translation.

## Frame sequences and alpha

Export renders as an explicitly ordered image sequence with a known canvas, alpha convention (premultiplied, also called associated), colour interpretation and frame timing, and keep the master separate from delivery derivatives. Composite foreground over background with premultiplied colour in linear light; keep zero-coverage pixels and emissive values (light with no coverage) deliberate rather than dividing by zero. Resample and filter premultiplied colour, as `supersample_proof.py downsample` does.

## Failure signatures

- Spatial supersampling used against temporal aliasing.
- Sample counts raised without checking convergence on the delivered image.
- Low-sample renders denoised until detail pumps.
- Supersampling judged zoomed in, in the editor, instead of at the delivered size.
- Line widths and blur radii left in output pixels at a higher render size.
- Straight-alpha resizing leaving dark or coloured fringes.

## Completion checks

- [ ] The artefact's class and sampling dimension were identified before changing settings.
- [ ] Supersampling scaled every spatial quantity, and the filter was chosen at delivered size.
- [ ] Thin features were tested through pixel phases in motion.
- [ ] Convergence was measured on difficult frames after delivery, and in motion.
- [ ] The denoiser was judged against a converged reference on the hero material.
- [ ] Sequences carry their alpha convention and colour interpretation.
