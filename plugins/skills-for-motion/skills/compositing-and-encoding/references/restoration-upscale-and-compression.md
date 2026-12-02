# Restoration, Upscale and Compression

> **Load when:** a frame is blurred (defocus, motion, lens) and should be sharper; JPEG or video blocks, ringing or mosquito noise will be magnified by a later step; deciding what a codec setting actually changes; fusing exposures into a display image; merging a burst of captures; preparing a photographed page or sign for text extraction; upscaling or restoring with a learned model; developing sensor data before ordinary RGB work.

## Contents

- Order the repairs
- Deblur with a model
- Compression artefacts and codec stages
- Exposure fusion and burst merging
- Text-bearing captures
- Upscaling and learned restoration
- Sensor data and bracketed capture
- Failure signatures and corrections
- Completion checks

## Order the repairs

Repair in the order the damage happened, in reverse: undo geometry and capture problems (orientation, lens, alignment), then compression structure, then noise, then blur, then upscale, and sharpen last (see the frequency reference). Each step magnifies the damage the earlier ones left: sharpening or upscaling a blocky frame turns blocks into texture, deblurring a noisy frame turns noise into ripples. Judge each step on the hardest detail at the delivered size and keep the unrepaired source.

## Deblur with a model

Deblurring is inverse filtering: you must know or estimate how the picture was blurred (the point-spread function, PSF), and how much noise there is, or the result is amplified noise and ringing. Run it in light (`--space linear`, constraint 1): the blur happened in light, while the scripts default to code values, which suit the noise and block repairs below.

1. Build or estimate the PSF. `restoration_ops.py psf --kind gaussian --size 15 --sigma 2 --out psf.npy --preview psf.png` builds one (`disk` for defocus with `--radius`, `motion` with `--length` and `--angle`, `box`). To estimate from a frame, `restoration_ops.py psf --estimate --input f.png --edge-region x,y,w,h` estimates a Gaussian blur sigma from a straight, clean edge (edge spread to line spread); choose a region with a single edge and no texture.
2. Choose the restoration from what you trust:

| Method | Command | Use when |
|---|---|---|
| inverse filter | `restoration_ops.py inverse --input b.png --psf psf.npy --out r.png --threshold 0.05` | the model is exact and noise is negligible; frequencies where the PSF is weaker than `--threshold` are left alone instead of divided |
| Wiener | `wiener --k 0.01` or `--noise-sigma auto` | you can estimate the noise; it balances inversion against noise instead of amplifying every weak frequency |
| constrained least squares | `cls --gamma auto --noise-sigma auto` | noise is unknown; a smoothness penalty is chosen so the residual lands on the noise level (`--gamma auto` does that and warns when the noise level is unreachable) |
| Richardson-Lucy | `richardson-lucy --iterations 30 --stop-at-noise --noise-sigma auto` | noise is photon-like and non-negative values matter; `--stop-at-noise` stops when the residual reaches the noise level, with `--iterations` as the ceiling; without it, stop early |

3. `--pad reflect` (default) avoids ringing at the frame border; `--pad none` shows the border artefacts you would otherwise inherit.
4. Judge by the result: the residual (blur the restored picture with the PSF and subtract it from the input) should look like noise, ringing around edges means too strong or too long, and noise amplified in flat areas means too little regularisation. Compare with a plain, lightly sharpened version; if the restoration cannot beat it, the model is wrong.
5. Know the limits: detail erased by the blur is not recoverable, and motion blur varies with the move, so a single PSF works only for a uniform move.

## Compression artefacts and codec stages

A lossy codec has three stages: a transform (blocks of cosine coefficients), irreversible quantisation of those coefficients, and lossless symbol coding. Only quantisation (and chroma subsampling) changes pixels; the rest changes how many bytes the same pixels take.

- `frequency_ops.py codec-stages --input f.png --quality 75 --subsampling 420 --out decoded.png` takes a block codec apart: Y'CbCr with chroma subsampling, the 8 x 8 DCT (reversible), quantisation with the JPEG tables at a quality (irreversible) and run-length symbols with their entropy and compressed size (lossless). It shows which stage changes pixels and which only changes size, so quality and subsampling choices can be made against measured loss. The quality tables match libjpeg's; `--subsampling 444` removes the chroma loss.
- Small text and thin coloured lines lose most: sharp edges need high-frequency coefficients, which quantisation drops, and 4:2:0 halves colour resolution.
- `restoration_ops.py deblock --input f.jpg --out o.png --alpha 0.06 --beta 0.02 --dering 0.6` finds the 8 x 8 block grid wherever it sits (including after a crop), smooths steps on the grid only where they are small enough to be quantisation steps between smooth sides (`--alpha`, the largest boundary step treated as an artefact; `--beta`, the largest step allowed beside the boundary on a smooth side), and reduces ringing next to strong edges with an edge-preserving filter (`--dering`). Strong real edges that happen to share a row with the grid are not smoothed, so genuine detail is spared. `--reference clean.png` measures the PSNR gain when a clean source exists.
- Deblock before any later step that magnifies, and tell compression structure from real texture by whether it sits on the 8-pixel grid.
- For delivery, test the settings on representative frames through the real codec and compare with the master (see the export reference).

## Exposure fusion and burst merging

- **Fusion:** `restoration_ops.py fuse --inputs dark.png mid.png bright.png --out fused.png --align` blends aligned differently exposed frames with weights for contrast, saturation and well-exposedness through a multiscale blend. The result is a good display image, not recovered radiance; to estimate scene radiance use the capture merging in the colour Skill's tools. Check the fused frame at the delivered size: halos along high-contrast edges mean misaligned inputs, and an overshoot warning means a lower `--contrast-weight`; compare the brightest and darkest regions with the input that exposed each best, which should keep its detail there.
- **Burst:** `restoration_ops.py burst --inputs f1.png f2.png f3.png --out merged.png --reference-index 0 --reject 3.0` aligns related captures to a reference by phase correlation to sub-pixel precision, then merges them with per-pixel weights that fall where a frame disagrees with the reference by more than `--reject` noise deviations, so moving subjects are not ghosted. Expect the signal-to-noise ratio to rise by about the square root of the number of frames for static content, and look at where the weights fell: that is where the subject moved.

## Text-bearing captures

`restoration_ops.py text-prep --input page.png --out binary.png --method sauvola --max-skew 15 [--corners "x,y;x,y;x,y;x,y" --size 1240x1754] [--faithful clean.png] [--light-text]`

The sequence is: flatten uneven lighting, find and remove skew (up to `--max-skew` degrees), optionally rectify perspective from the four page corners, denoise, then threshold (`otsu` for even lighting, `sauvola` for uneven lighting or shadows). It writes the binary for text extraction and, with `--faithful`, a flattened greyscale that keeps the tones for use as artwork. Keep characters and structural marks (accents, dots, thin strokes) intact: a threshold that heals a letter or breaks a stroke changes the text. Read a sample of the binary by eye and with extraction software, and re-measure the threshold per image.

## Upscaling and learned restoration

No learned model is bundled; the rules below apply to any you run.

- Restore and clean first, upscale once, to the delivered size, and sharpen after (frequency reference).
- A learned upscaler invents detail. Check it as invention: downscale the result to the source size and compare it with the source (`quality_metrics.py diff`); a faithful upscale returns the source. Compare textures, edges and any marks that carry meaning against the source at the real size.
- **Sequences:** invented detail differs from frame to frame, which is flicker. Compare adjacent frames (`quality_metrics.py diff` on neighbours, or `sequence_qc.py frames`) and look for identity drift in faces and logos.
- **Tiles:** large frames are processed in overlapping tiles; check tile seams and give the overlap enough width to hide them.
- **Diffusion upscalers** are stochastic: fix the seed where you can, set conditioning and strength deliberately, and check for extra detail, changed identity or changed text.
- **Face priors** change geometry and expression; use one only when that kind of alteration suits the work, and compare geometry, expression and personal markers with whatever the source holds.
- **Text:** use a text-specific path and validate against the intended string, by glyph shape and by reading (software and by eye), not by photographic sharpness. A sharp wrong letter is worse than a soft right one.

## Sensor data and bracketed capture

Develop sensor (RAW) data properly before ordinary RGB operations: subtract the black level, correct lens shading, treat sensor noise, demosaic, then convert to working colour. Merging bracketed exposures into radiance needs the exposure relationships, alignment and a rule for moving and clipped samples; both belong to the capture side of the pipeline and the colour Skill's tools, and enter here as already developed frames.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| ripples or ringing around edges after deblurring | inverse too strong, wrong PSF, or iterating too long | Wiener or CLS, correct the PSF, stop earlier |
| noise much louder after deblurring | no regularisation | Wiener with the noise estimate, or CLS |
| blocks become texture after upscaling | artefacts not removed first | deblock first |
| halos after fusion | misaligned inputs | `--align`, or reduce movement |
| ghosts in a burst | moving subject | lower `--reject`, check the rejected map |
| letters broken or healed after thresholding | threshold wrong for the lighting | `sauvola`, per-image tuning |
| upscaled sequence shimmers | invented detail differs by frame | consistent model and seed, temporal check, or a plain resample |

## Completion checks

- [ ] Repairs ran in the order geometry, compression, noise, blur, upscale, sharpen, on the source's hardest detail.
- [ ] A deblur used a measured or justified PSF and a noise-aware method, and its residual looks like noise.
- [ ] Compression artefacts were reduced before anything magnified them.
- [ ] Upscaled results were compared with the source and, for a sequence, between neighbouring frames.
- [ ] Text recovery was checked against the intended text.
