# Basis Transforms and Coefficient Fields

> **Load when:** analysing, editing or animating an image in a coefficient domain (cosine, sine, Hartley, Walsh-Hadamard, slant or Haar); choosing which basis suits the content; previewing what lossy coding removes; building a reveal, dissolve or shimmer from coefficients; or deciding how to restore, de-pattern or split an image into scales before procedural work.

Contents: why work on coefficients; the six bases and their boundaries; choosing a basis; seeing a basis; editing coefficients; animating coefficients; coding stages and blocking; restoration and de-patterning; scale pyramids; failure signatures; completion checks.

## Why work on coefficients

A coefficient domain splits an image into parts that can be kept, cut, scaled or animated one by one: broad shape against fine detail, smooth ramps against sharp steps, one periodic pattern against everything else. Procedurally that gives three uses: compact representations (fewer numbers carry the picture), edits that act on scale or frequency (a low-pass, a band boost, a quantisation), and animation made in the coefficient domain (a picture that builds itself coarse to fine).

## The six bases and their boundaries

`scripts/basis_transforms.py` implements six orthonormal bases, so an unedited round trip rebuilds the image to rounding error and the reported energy shares are comparable between bases.

| Basis | Convention and boundary | Suits |
|---|---|---|
| `dct` | type-II cosine, orthonormal; assumes an even (mirrored) extension, so image edges add no false frequencies | natural images, blocks, compaction, previewing lossy coding |
| `dst` | type-II sine; assumes an odd extension, pulling edges toward zero | problems with values held at zero on the border |
| `hartley` | real-valued, self-inverse; assumes the image repeats, so unequal opposite edges leak energy into every frequency | periodic or tiled content, a real-valued stand-in for the Fourier transform |
| `walsh` | Walsh-Hadamard, plus and minus one square waves, sequency order; sizes must be a power of two | blocky and binary structure, cheap transforms |
| `slant` | a ramp basis; power-of-two sizes | smooth intensity ramps |
| `haar` | multilevel two-dimensional wavelet with horizontal, vertical and diagonal detail bands | scale-local edits, coarse-to-fine reveals |

Walsh, slant and Haar mirror-pad to a power of two and crop back. State the convention you used with every result: a coefficient means nothing without its transform type, normalisation and ordering, and the inverse must match.

## Choose a basis for the content

`scripts/basis_transforms.py compare --image f.png [--levels L] [--output c.json]` transforms the image with every basis and reports, for each, the share of energy in the top 1, 5 and 10 per cent of coefficients (`top_1pct`, `top_5pct`, `top_10pct`), the `round_trip_max_error` and the `most_compact` basis. A higher share means fewer numbers carry the picture. Much of the difference between bases comes from how they treat the image border, so compare on the content you will really use; a basis that wins on a photograph can lose on flat graphics. If an edit in the chosen basis rings, leaks or darkens at the border, its boundary assumption does not fit the content: change the basis (see the failure signatures) and compare again.

## See what a coefficient is

`scripts/basis_transforms.py atlas --basis walsh --size 8 --out atlas.png [--cell 16]` draws the two-dimensional basis functions as a labelled grid. Look at it before editing, so that "remove coefficient 5" is a known pattern and not a number.

## Edit coefficients

`scripts/basis_transforms.py edit --image f.png --basis dct --out e.png [--keep 0.05] [--cutoff 0.5] [--quantise 0.02] [--block 8] [--levels 3 --level-gains 1:0,2:0.5 --orientations h,v,d] [--output r.json]`:

- `--keep` keeps the strongest share (0 to 1) of coefficients and zeroes the rest;
- `--cutoff` zeroes coefficients above a frequency, 0 to 1 of the spectrum (a low-pass);
- `--quantise` rounds coefficients to a step in coefficient units;
- `--level-gains` (Haar only) scales chosen levels, level 1 being the finest, for example `1:0,2:0.5` removes the finest detail and halves the next; `--orientations` limits which detail bands the gains touch; `--levels` sets the depth;
- `--block N` works in N by N blocks instead of on the whole image.

The report gives `psnr_db` of the result against the source, the energy compaction, and WARN `block-edges` when per-block edits leave seams at block borders. Look at the result at the delivered size and in motion; PSNR says how far the pixels moved, not whether anyone minds.

## Animate coefficients

`scripts/basis_transforms.py sweep --image f.png --basis haar --out-dir frames/ --frames 24 [--mode reveal|dissolve|shimmer] [--band 2] [--amplitude A] [--levels 4]` writes PNG frames:

- `reveal` rebuilds the image from a growing set of coefficients ordered by frequency or sequency, coarse to fine; the first frame is a coarse approximation and the last equals the source;
- `dissolve` runs the same sequence backward, so the first frame is the source;
- `shimmer` oscillates the gain of one band (a Haar level counted from coarse as 1, or an eighth of the spectrum for the other bases) by `--amplitude`. It is an open loop: frame N would equal frame 0, so pair it with `loop_phase.py` before cutting it into a loop.

A reveal made this way reads as focusing; a dissolve reads as losing resolution; a shimmer reads as a band breathing. Choose the basis for the look: Haar for blocky, scale-wise builds, DCT for smoother global ones. Check the in-between frames, since the energy does not rise evenly (the report's `energy_per_frame` shows the steps).

## Coding stages and blocking

Image coding has three stages that change different things. A reversible mapping or transform (colour transform, cosine transform) changes the representation and loses nothing beyond rounding. Quantisation is the irreversible stage; it is where pixels actually change. Symbol coding is lossless and changes only the size. To diagnose an artefact, find which stage produced it: blocking and ringing come from quantising block transforms, and no amount of different entropy coding changes them.

To preview what lossy coding does to a glyph edge or a flat graphic, run `edit --basis dct --block 8 --quantise` on a block and compare with the source at delivered size. Block artefacts, ringing near edges and mosquito noise should be reduced before a later operation magnifies them (upscaling, sharpening, a threshold), and the cleaning must tell compression structure (block-grid periodicity, halos at edges) from genuine edges and texture, so it does not erase real detail. Cleaning after magnification is too late.

## Restoration and de-patterning

When a known blur or periodic contamination has to be removed before procedural use, choose the method from how credible the model is and how noisy the image is. The mechanics belong to the compositing and restoration tools; the rules here are about the decision.

- **Inverse filter.** Invert an estimated blur transfer function only when the model is credible and noise is well controlled; frequencies where the transfer function is near zero cannot be inverted safely and must be limited, or they explode into noise.
- **Wiener restoration.** Balances the inversion against estimated signal and noise, so weak frequencies are not amplified without limit. Prefer it to a plain inverse whenever noise exists.
- **Constrained least squares.** Solves with an explicit blur model and a stabilising penalty; choose the trade-off against the residual and the detail lost.
- **Richardson-Lucy.** Iterative, with a point-spread model; bound the iterations and stop when ringing or noise starts to grow.
- **Fourier notch.** Inspect the power spectrum to separate periodic contamination (scan lines, moire, halftone) from image structure. Peaks away from the origin, in symmetric pairs, mark the pattern. Reject only justified components, with a tapered notch placed on them, then reconstruct and look for ringing and lost texture.

## Scale pyramids

A Gaussian pyramid low-pass filters and reduces repeatedly; its levels serve analysis and multiscale operations. A Laplacian pyramid stores the residual between neighbouring levels, so the image is rebuilt by expanding and adding; modify or blend chosen bands, with expansion filters and boundaries compatible with the reduction. The Haar levels in `edit` and `sweep` are the critically sampled alternative: no redundancy, three oriented detail bands per level. Use pyramids when a blend or edit must act on one scale without visible seams, and Haar when you want a compact representation to animate.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Round trip does not rebuild the image | mismatched transform and inverse, or non-power-of-two size handled differently | use the same basis both ways; read `round_trip_max_error` |
| Seams at block borders after an edit | per-block edit | edit the whole image, or smooth the borders |
| Energy leaks into every coefficient, or a `dst` edit darkens the borders | opposite edges unequal in a periodic basis (`hartley`); border values far from zero under the odd extension (`dst`) | use `dct` or taper the borders |
| A restoration shows ringing or noisy texture | model too sharp, noise ignored, too many iterations | Wiener or regularised solution; fewer iterations |
| A notch removes real detail | rejected components that were structure | reject only identified pairs, taper the notch |
| Sharpening makes blocks stand out | compression structure magnified | reduce blocking first |

## Completion checks

- [ ] The basis, normalisation and ordering are stated, and the round trip of the unedited image was checked.
- [ ] The basis was chosen by compaction on the real content, and the basis functions were looked at before editing.
- [ ] Edits and sweeps were rendered and the frames inspected at delivered size and in motion.
- [ ] Artefact cleaning happened before magnification, with compression structure told apart from detail.
