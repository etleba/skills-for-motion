# Image Comparison and Semantic Fidelity

Use this reference when comparing generated/restored frames with a reference, choosing a learned image metric, or deciding whether an apparently improved image changed something semantically important.

## Choose the metric from the failure question

No scalar measures all image quality. Distinguish:
- colour difference in a declared colour space/metric when palette or colour matching is the question (state the reference and the viewing conditions, measure Oklab distance or a CIELAB formula such as CIEDE2000 on the same aligned regions of reference and candidate, and inspect the largest differences and the hues that look most off rather than trusting one mean, since no colour space is perfectly even);
- aligned pixel distortion, where PSNR can summarise squared error under a declared range (on aligned images of the same size and colour interpretation, stating the peak value that matches the stored range, such as 255 for 8-bit or 1.0 for float, whether it ran on RGB or on luminance and which image is the reference, then viewing a difference image to see where the error sits, because one decibel figure hides a concentrated defect and a small shift can lower it sharply);
- local luminance/contrast/structure change, where an explicitly configured SSIM-family measure may help (on aligned images of the same size and colour interpretation, recording the window, the stabilising constants, the data range and whether it ran on luminance or on each channel, and reading the score as a place to look rather than a verdict);
- learned perceptual distance, where LPIPS or DISTS can reveal feature-space differences;
- no-reference photographic-quality diagnostics such as NIQE or BRISQUE;
- task gates such as exact text, object count, identity, product shape or UI state.

Task and semantic gates outrank a pretty-image metric when they conflict.
## LPIPS

Use LPIPS only with the real implementation and feature network you intend to rely on. Record the package/model/version and input normalisation.

The commonly used official implementation expects RGB tensors with shape `N x 3 x H x W`. Inputs are normally scaled to `[-1, 1]`; its normalisation option can convert `[0, 1]` inputs when that API is used. Lower distance means more similar under that model.

Do not interpret LPIPS as text correctness, identity preservation or temporal coherence. Crop/alignment, resizing and the chosen feature backbone can materially change the result.

## DISTS

DISTS compares learned structure and texture features. Use the exact implementation/weights and preprocessing being evaluated. The official PyTorch implementation consumes RGB image tensors in `[0, 1]` and performs its feature normalisation internally.

A low DISTS distance can tolerate texture or mild geometric variation that remains unacceptable for a logo, face, glyph or measured object. Always pair it with the invariant that matters locally. Prefer DISTS to LPIPS when the two frames may legitimately differ in resampled texture (grain, foliage, water, fabric) and the question is whether their structure and texture character is kept, because it is built to tolerate that; when the arrangement of fine detail itself must match, compare that detail directly, because DISTS will not catch a change there.

`scripts/image_similarity.py` is an optional adapter for installed LPIPS/DISTS packages. It reports dependency availability and configuration explicitly; it never substitutes a different metric when the requested package is absent. Call it with `--metric dists --reference <image> --candidate <image>` on two images of the same size (it refuses a size mismatch instead of resizing); read `distance` together with the reported `implementation`, and a `NOT RUN` status lists the missing packages.
## Compare sequences, not just favourite frames

Use the same crop, scale, colour interpretation and alignment for a metric comparison unless the tested variable is one of those transformations. Sample first, middle, last and known difficult frames, then add the first divergence or transition boundary.

A per-frame score can miss flicker, identity swaps and inconsistent invented detail. Compare the trajectory of the metric as well as local visual/state checks. When the reference itself legitimately changes, compare against the corresponding reference state rather than frame zero forever.

For no-reference metrics, treat a suspicious score as a location to inspect. Stylised motion can intentionally violate the photographic statistics such metrics were trained to prefer. Use NIQE or BRISQUE only when no reference exists and the content is photographic; record the implementation, its trained model and its preprocessing, and mark the check NOT RUN if the package is absent rather than substituting another score.

## Semantic fidelity gates

Before accepting learned restoration or generation, explicitly inspect the protected content:
- text and numerals against the authoritative string/value;
- face or character identity against stable markers and expression;
- logo/symbol geometry and negative space;
- product dimensions, labels and material-defining features;
- object counts and region ownership;
- contact and causal event ordering.

A perceptually smooth invented correction is not recovered evidence. If a generated result may be mistaken for a factual depiction of the external world, describe it as generated or reconstructed rather than as proof of an unobserved fact.