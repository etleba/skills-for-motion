# Frame Restoration and Frequency Tools

> **Load when:** removing capture noise, specks, blur, compression blocks or periodic patterns from scanned and photographed frames, choosing a denoiser or a deblurring method, separating a frame into tone and texture bands, or working in a transform domain (cosine, sine, Hartley, Walsh-Hadamard, slant, wavelet, Gaussian and Laplacian pyramids) for analysis, blending or cleanup

No script in this Skill performs the operations below; the recipes use numpy and scipy (or a library you already have), and the checks that matter are the ones named here. Hand-made frames carry their look in grain, paper and wobble, so restore only what the capture did.

## Before any filter

1. **Measure the noise** instead of guessing. The ten unchanged captures of the noise-floor test (see the stop-motion reference) give it directly: the standard deviation of each pixel across those frames is the sensor noise. A flat region of a grey card gives a similar figure from a single frame.
2. **Fix the source first.** Light, a lower ISO, a cleaner scan, and averaging several captures of a held pose (see the scan and plate reference) beat any filter.
3. **Use one setting set for the whole shot.** A filter applied per frame with a different noise estimate or adaptation makes the detail flicker. Treat a shot with identical parameters, and compare the removed part (the original minus the treated frame): it should look like noise, not like your drawing. If lines show in the difference, the filter is too strong.

## Choosing a denoiser

| Noise or defect | Use | Parameters | Failure |
|---|---|---|---|
| Isolated specks, dust, hot pixels (impulse noise) | median filter, on the detected defect pixels where possible | window of 3 by 3 or 5 by 5 | erases fine marks, line ends and dots; rounds corners |
| Fine random noise on soft imagery | Gaussian smoothing | sigma at most about half the thinnest feature you must keep | blurs lines and edges; apply before thresholding only |
| Noise on flat colour with strong edges | bilateral filter | a spatial sigma for the neighbourhood and a range sigma above the noise and below the edge contrast | posterised, cartoon-like patches; gradient reversal |
| A rough mask or local smoothing guided by a picture | guided filter | the guidance image (often the frame itself), a radius, a regulariser that sets edge sensitivity | halos when the regulariser is too small |
| Textured or repetitive areas | non-local means | patch size, search window, a strength near the noise level | smears unique fine detail; strength that varies per frame flickers |
| Photographic noise at a known level | block-matching and 3D filtering (BM3D) | the noise estimate | can change the character of drawn lines; slow |
| Flat cel-like areas | total-variation denoising | the penalty weight against fidelity | staircasing; loses fine texture |
| Scans with ink lines on noisy paper | anisotropic diffusion | a conductance constant relative to the line contrast, a step of at most 0.25, few iterations | lines soften if it runs too long; stop early |

Choose by looking at the difference image and at a crop at delivered size; keep the strength as low as the noise allows.

## Deblurring

Deblurring only works when the blur is credible and the noise is controlled; for a stop-motion shot a re-shoot is usually better. Sharpening is not restoration.

- **Inverse filtering** divides by the blur's transfer function and amplifies noise without limit where that function is near zero. Use it only with an exact blur model and almost no noise, and handle the frequencies that cannot be safely inverted explicitly (limit the gain).
- **Wiener restoration** balances inversion against the signal-to-noise ratio: the inverse is damped by a noise-to-signal term, which you take from the measured noise. A smaller term is sharper, with more ringing and noise.
- **Constrained least squares** minimises the fit to the blurred image plus a smoothness penalty. Choose the penalty so the residual is about the noise level, and look at what detail is lost for what residual.
- **Richardson-Lucy** iterates a positive, noise-aware update with a point-spread model. Bound the iterations (often 10 to 30), stop early, and look for ringing and amplified noise on every pass.

Model the blur honestly (a Gaussian of a measured width for defocus, a line of a measured length and angle for motion) and check line edges for ringing.

## Compression and periodic patterns

- **Blocks and ringing.** JPEG-style coding leaves blocks on an 8 by 8 grid, ghost edges near strong edges and mosquito noise. Reduce them before anything magnifies them (upscaling, sharpening, thresholding): smooth only across block borders where the difference is small compared with the quantisation step, so real edges survive. Tell compression structure from drawing: blocks sit on a regular grid, real lines do not. Start again from a lossless capture where you can.
- **Periodic contamination** (scanner banding, a screen door, moiré from a halftone, a mesh) shows in the log power spectrum as isolated bright spikes away from the centre, while picture structure forms broad streaks through the centre. Reject only the spikes that correspond to the pattern, with a smooth, tapered notch (a Gaussian or Butterworth shape, in symmetric pairs) rather than a hard cut, reconstruct, and check that lines and texture are unchanged.
- **Separate tone from texture.** Split a frame into a smooth band (a Gaussian-smoothed copy) and the residual (the original minus it); edit one band; add them back. Check first that with no edit the sum equals the original. Choose the smoothing radius at the size where texture begins. Check boundaries, identity and texture continuity.

## Transform domains

For every transform, declare its type, size and normalisation (use the orthonormal form so energy is preserved), run the forward and then the inverse before editing and confirm the round trip reproduces the frame, change only the coefficients you mean to, and look at the result at delivered size.

- **Discrete cosine transform.** Use the type-II orthonormal form on blocks (8 by 8 for JPEG, 4 by 4 for lossy WebP) or a whole frame (`scipy.fft.dctn(x, norm="ortho")` and `idctn`). Zeroing high-frequency coefficients low-passes the block, which previews what a codec will remove at glyph edges and drawn lines.
- **Discrete sine transform.** It assumes the signal goes to zero at the borders, so it suits patches that do. The cosine transform, which does not force that, is usual for image blocks. Keep the type and the inverse normalisation matched (`scipy.fft.dstn`).
- **Hartley transform.** A real transform equal to the real part minus the imaginary part of the Fourier transform of real data, so no complex numbers; periodic components appear as in the Fourier case. State whether you use the separable or the non-separable form, and apply the inverse (the same transform divided by the number of samples).
- **Walsh-Hadamard transform.** A basis of plus and minus ones on sizes that are powers of two (pad or crop), computed with additions only. Declare the ordering (natural or sequency) and invert with the same transform scaled by one over the size. Dropping coefficients gives blocky errors, so it suits analysis more than visual filtering.
- **Slant transform.** An orthonormal transform whose lowest basis vector is a linear ramp, so it compacts smooth intensity ramps. Use it when a frame's structure is mostly gradients, and verify the round trip; most work is better served by the cosine transform.
- **Wavelets.** Decompose a frame into a coarse approximation and detail at several scales and orientations. Start with the Haar case (the average and the difference of neighbouring pairs, applied along rows then columns, repeated on the approximation). To reduce noise, soft-threshold the finest detail band; to sharpen, gain one band; reconstruct with the compatible inverse and boundary rule (symmetric). Haar is blocky; use a smoother wavelet for continuous tone.
- **Gaussian pyramid.** Low-pass with a small binomial kernel (1, 4, 6, 4, 1 over 16) and drop every second row and column. Use the levels for coarse-to-fine alignment of large shifts and for analysis at several scales.
- **Laplacian pyramid.** At each level keep the residual between the level and the expanded next level (with a matching expansion kernel and care for odd sizes). Modify or blend selected bands, then reconstruct; with no edit it rebuilds the frame exactly. Blending two images through the pyramid with a mask hides the join, which is how to settle a painted element into a plate without a visible seam. Use identical parameters on every frame.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Lines soften after denoising | strength too high | look at the difference image; reduce |
| Detail flickers between frames | per-frame parameters | one setting set per shot |
| Ringing after deblurring | model too sharp or noise ignored | damp the inverse; stop earlier |
| A checker pattern after notch filtering | hard-edged notch | taper it |
| A seam where two images meet | single-band blend | blend through a Laplacian pyramid |

## Completion checks

- The noise was measured, the source was fixed first, and one setting set was applied to the whole shot.
- The difference between the original and the treated frame looks like noise.
- Each transform round-tripped before any edit, with its type and normalisation stated.
- The treated sequence was watched at speed against the untreated one.
