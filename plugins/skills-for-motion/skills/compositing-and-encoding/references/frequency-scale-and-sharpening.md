# Frequency, Scale and Sharpening

> **Load when:** sharpening a delivered frame; editing coarse tone and fine texture separately; periodic contamination (scan lines, halftone screens, moire, a sensor pattern); blending two images without a visible seam; transform coding, coefficient editing or choosing a transform basis; tuning how large or small a texture reads; squinting at a frame to find its masses; setting a focus transition.

## Contents

- Pictures have bands
- Split and edit bands
- Sharpen last, lightly
- Read the spectrum, reject what is justified
- Pyramids and seamless blends
- Transform bases
- Perceived scale and the squint test
- Focus transitions
- Failure signatures and corrections
- Completion checks

## Pictures have bands

Coarse structure (shapes, light, tone) lives at low spatial frequencies; texture and edge detail at high ones. Operations that change only one band are far more precise than global ones: a contrast change that spares texture, a texture change that spares tone, a sharpen that spares noise. Everything below is a way to separate bands, change one on purpose, and recombine without a visible join.

## Split and edit bands

`frequency_ops.py bands --input f.png --out o.png --split guided --sigma 4 --detail-gain 0.6 --base-gain 1.0 --mask m.png`

- The split is a base (the low band) and a residual (base subtracted from the image). Gain the residual to calm or add texture, gain the base to change tone, and recombine. A mask limits the edit to a region.
- Gaussian splits are linear and simple but put a halo beside strong edges when the detail is changed (the report warns `halos`). The guided split follows the picture's own edges, so detail near them stays attached; it is the default.
- Choose sigma from the scale you mean: larger puts more into the detail layer. Check the join along the mask edge, where one band changes and the other does not, for visible steps.
- Check boundaries, identity and texture continuity after the edit: a face whose pores were halved but whose edges were not looks wrong, and so does texture that changes character where the mask ends.

## Sharpen last, lightly

`frequency_ops.py sharpen --input f.png --out o.png --radius 1.0 --amount 0.6 --threshold 0.01 --channel luma --resize 1280x720`

1. Sharpening restores the impression of edge definition after the final resample; it does not recover missing information. Do it after the final resize, so everything earlier works on unsharpened data. `--resize WxH` resamples with premultiplied Lanczos first so the sharpen is the last spatial operation; it resizes in the working space, so on the default code values resize with `frame_export.py convert` instead (linear light, constraint 1) and sharpen its output.
2. Work on luma (`--channel luma`) unless colour edges are the problem; sharpening RGB separately paints coloured fringes.
3. Pick the radius from the delivered size: about the width of the edge you want to firm up, one or two pixels for most HD frames. Larger radii add local contrast, not crispness.
4. `--threshold` (code values) ignores detail below it, so noise and compression mush are not amplified. Denoise first if noise is visible.
5. Compare with the unsharpened frame at 1x and 4x for halos, ringing, damaged small glyphs and amplified block structure. If any appears, lower the amount before the radius.
6. Judge on the delivery display and in motion: over-sharp frames shimmer on moving edges.

## Read the spectrum, reject what is justified

`frequency_ops.py spectrum --input f.png --out spectrum.png --min-db 12 --exclude 4` writes the log power spectrum and lists peaks that stand out by at least 12 dB (`--min-db`) beyond `--exclude` bins from zero frequency. Periodic contamination shows as paired bright points: scan lines, a halftone screen, interlace, a mains-frequency pattern or moire. The detector asks that a peak stand out in eight directions, because the straight edges of artwork draw bright lines through the spectrum that are structure, not noise.

`frequency_ops.py notch --input f.png --out o.png --auto --radius 3 --shape gaussian` (or `--peaks "0.125,0;0,0.25"` as cycles per pixel) zeroes the listed components with a tapered mask. Rules:

- Reject only peaks you can explain, and look at the before and after pictures and spectra; a notch placed on real texture removes it.
- Taper: `gaussian` or `butterworth` shapes avoid the ringing a sharp cut makes. Keep the radius as small as the peak allows.
- Reconstruct and compare. Moire that comes from a screen in the artwork may be better fixed at the source or by resampling the screen, not by a notch.

## Pyramids and seamless blends

`frequency_ops.py pyramid --input f.png --out-dir pyr/ --levels 5 --kind laplacian` writes the levels (`--kind gaussian` for the low-passed, reduced stack); a Laplacian level is the detail lost between two Gaussian levels, and the stack plus the coarsest residual reconstructs the image exactly with the matching expansion filter.

- Use a Gaussian pyramid for analysis at several scales (find a structure's size, build a coarse-to-fine search); use a Laplacian pyramid to edit or blend selected bands. For analysis, choose the level count so the coarsest level still holds the largest structure you look for (each level halves the size), and scale every position or size read at level n by 2 to the power n; a search that starts at a level smaller than its target finds noise. Check by enlarging a level back to full size over the frame: the structure should sit where it sits in the picture.
- `frequency_ops.py blend --a a.png --b b.png --mask m.png --out o.png --levels 6` blends two images level by level with the mask reduced to each level: low frequencies mix over a wide region and fine detail over a narrow one, so there is no visible seam and no ghosting. More levels give a wider low-frequency overlap; choose the count from the size of the largest feature that must match across the join (about log2 of that size). Pass `--space linear` (constraint 1): a blend mixes two pictures, while the scripts default to code values, which suit sharpening and band edits.
- Edge handling matters at the borders; check the frame edges after a blend.

## Transform bases

`frequency_ops.py transform --input f.png --out o.png --basis dct --block 8 --keep 0.1` decomposes the picture (or each block) into coefficients, optionally edits them, and reconstructs with the matching inverse. State the convention (orthonormal here) and expect a lossless round trip when nothing is changed.

| Basis | Behaviour and use |
|---|---|
| DCT | real, even extension at the boundary, compacts the energy of natural images into few coefficients; the basis of JPEG-style block coding (8 x 8) and of lossy WebP (4 x 4); use it to preview what quantisation removes |
| DST | real, odd extension; suits data that goes to zero at the boundary; use it for a field that must stay zero at the frame edge (a displacement or difference map pinned at the border), so an edit leaves no step there |
| Hartley | a real transform of periodic structure with the information of the Fourier transform; use it to read and edit periodic components without complex numbers |
| Walsh-Hadamard | square-wave basis; needs power-of-two sizes and an ordering convention (sequency order here); cheap, good for blocky and binary-like data; `--basis walsh` on a mask, pixel art or a hard-edged graphic, then read the reconstruction error map after any coefficient edit |
| Slant | piecewise-linear basis; compacts smooth intensity ramps; `--basis slant` for a gradient (a sky, a vignette) that must survive coefficient cuts, compared with DCT for banding |
| Haar wavelet | scale and orientation coefficients; `--levels 3 --level-gains "1:0,2:0.5" --orientations h,v,d` scales selected scales and orientations; the simplest filter bank |

`--keep 0.1` retains the strongest 10 percent of coefficients (compression); `--cutoff 0.5` zeroes frequencies above half the maximum. Look at the reconstruction error map, not only a metric.

## Perceived scale and the squint test

- Separate a texture into broad, intermediate and fine bands (`bands` with different sigmas, or the pyramid levels), toggle each at the final size, viewing distance and playback cadence, and keep those that read. A fine band below one pixel at the delivered size is invisible cost; a band that sits near the pixel pitch shimmers and tiles.
- Before changing small detail, look at the frame with high frequencies removed: `denoise_filters.py gaussian --input f.png --out blur.png --sigma 6` (or squint). The dominant masses and the value structure show, and noise that was mistaken for structure disappears. Fix composition and value at this scale first.

## Focus transitions

Set focus on the story's target, then step the focus through the neighbouring depths and view every state. Broaden or move the focus when essential action, text or boundaries vanish, and when a boundary shimmers as depth changes it crosses a blur step. Build defocus as a blur of layers or a depth-driven blend with a continuous map (`composite_effects_builder.py filter --mode blur` per depth, combined through a matte or `stack` masks), not a few coarse steps; steps pop. The lens physics (circle of confusion, bokeh) belong to the camera Skill; here the check is what the viewer can still read.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| halos beside edges after a detail edit | linear band split | `--split guided`, lower the gain |
| coloured fringes after sharpening | RGB sharpen | `--channel luma` |
| noise and compression blocks look sharper | no threshold, or noise present | raise `--threshold`, denoise first |
| texture changes character along a mask | band edit with a hard mask | feather the mask, check continuity |
| seam visible in a blend | single-scale mix | multi-band blend, more levels |
| real texture vanishes after a notch | peak not periodic contamination | restrict to explained peaks, smaller radius |
| texture shimmers in motion | band near the pixel pitch | drop or soften it |

## Completion checks

- [ ] Sharpening was the last spatial operation and was compared with the unsharpened frame at 1x and 4x.
- [ ] Notched peaks were explained, tapered and checked in the picture.
- [ ] Band edits and blends were checked at the join for steps, halos and character change.
- [ ] Bands that cannot be seen at the delivered size were dropped.
- [ ] The frame's masses were read at low frequency before detail decisions.
