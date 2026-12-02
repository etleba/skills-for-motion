# Denoise and Edge-Preserving Filters

> **Load when:** removing noise, grain, speckle, dropouts or compression mush from frames; choosing between a blur, a median, a bilateral, a guided, a non-local, a block-matching or a variation filter; smoothing without eating edges; estimating how noisy a frame is; deciding whether noise should be removed at all; adding line boil or other deliberate instability.

## Contents

- Measure the noise first
- Choose the filter by noise and structure
- Parameters that matter
- Judge the result by what was removed
- Frames in sequence
- Order of operations
- Authored instability
- Failure signatures and corrections
- Completion checks

## Measure the noise first

`denoise_filters.py estimate --input f.png` reports the noise level per channel, and for luma and chroma, in code values, from two robust estimators (the median absolute value of the finest diagonal wavelet detail divided by 0.6745, and Immerkaer's operator away from edges), which edges and texture barely disturb. Use it to set every strength below from the image instead of from habit, to confirm a filter lowered the noise level, and to refuse to filter a clean frame. A frame whose estimate is near zero needs nothing.

Know what the noise is before choosing:

- **Impulse noise**: isolated pixels at extreme values (dropouts, hot pixels, dust). A mean or Gaussian smears each outlier into its neighbours; a median removes it.
- **Gaussian-like sensor or render noise**: every pixel moves a little. It needs averaging that spares edges.
- **Signal-dependent noise** (photon noise, path-traced render noise): stronger in bright areas. A single sigma is an average; judge dark and bright regions separately.
- **Grain that is part of the look**: do not remove it. Denoise only what is damage, and add a consistent grain at the end if the delivery needs it.
- **Compression artefacts** (blocks, ringing) are structured, not random: use the restoration reference, not these filters.

## Choose the filter by noise and structure

| Filter | Command | Use when | Cost and risk |
|---|---|---|---|
| Gaussian | `denoise_filters.py gaussian --input f.png --out o.png --sigma 1.2` | noise only in flat areas, or as a deliberate soft base; choose `--sigma` in pixels below half the width of the finest detail to keep (a 2-pixel line survives about 1), and raise it only while the difference image still shows noise | blurs every edge equally |
| Median | `median --radius 1` (`--switching --threshold 0.1` to touch only outliers) | impulse noise, dust, dropouts | rounds corners and erases lines thinner than the window; the switching form leaves good pixels alone |
| Bilateral | `bilateral --radius 4 --sigma-space 3 --sigma-colour 25` | moderate noise with strong edges to keep; sigma-colour is in code values 0 to 255 and is the edge threshold | halos and a posterised, "painted" look when pushed |
| Guided | `guided --radius 4 --eps 0.002 [--guide g.png]` | fast edge-aware smoothing; a clean guide (a luma, a depth, a sharper pass) steers where edges are | the guide's edges can leak in if it is wrong |
| Non-local means | `nlm --sigma auto --h 0.8 --patch 3 --search 10` | texture that repeats (fabric, foliage, grain you want gone but structure kept) | slow; too high `--h` smooths texture away |
| Block matching (BM3D) | `bm3d --sigma auto --profile normal` (or `fast`) | best result on Gaussian-like noise when time allows | slowest; needs the `bm3d` package, reported NOT RUN without it |
| Total variation | `tv --weight 0.08 --iterations 200` | flat-colour or cel-style images; removes noise and keeps hard edges | staircasing and a cartoon look on gradients |
| Anisotropic diffusion | `diffusion --kappa 0.05 --step 0.2 --iterations 15 --conductance exp` (or `rational`) | smoothing inside regions while edges stay; `kappa` is the edge threshold | iterations that never stop soften everything |

Start with the cheapest filter that fits the noise, compare it with the next on a crop that includes the hardest detail (small text, hair, a fine line), and keep the lighter one if they look alike.

## Parameters that matter

- **Strength tracks the estimate.** `--sigma auto` (NLM, BM3D) uses the measured noise; a value much above it removes signal, much below leaves noise. NLM's `--h` is a multiple of that sigma (default 0.8).
- **Colour noise.** `--split ycbcr --chroma-scale 2` filters chroma harder than luma, which suits colour speckle that the eye forgives less in luminance.
- **Edge threshold, not strength, is the key setting** of bilateral, guided and diffusion. Set sigma-colour, `eps` or `kappa` just above the noise amplitude and below the faintest edge you want to keep.
- **Window and search sizes** trade quality for time. Patch 3 to 5 and a search window of 10 to 20 pixels is the useful range for NLM.
- **Iterations** (TV, diffusion) set how far smoothing goes; more is not better. Stop when the method noise (the difference between input and output, below) first shows structure.

## Judge the result by what was removed

1. Compute the difference between the input and the output (`quality_metrics.py diff --before in.png --after out.png --sheet sheet.png`, or subtract and amplify). A good filter removes something that looks like noise. If the difference shows edges, outlines or texture, the filter took signal.
2. Re-run `denoise_filters.py estimate` on the output: the level should fall toward the floor, not to zero.
3. When a clean reference exists (a synthetic test, a higher-sample render), measure `quality_metrics.py psnr` and `ssim` against it; PSNR rises with removed noise and SSIM warns about lost structure.
4. Look at the hardest region at 1x and at 4x, and at the real frame size, moving.

## Frames in sequence

- Filter a whole shot with one setting, in one run: every filter takes `--frames dir/ --out-dir out/` and applies the same settings to each frame. A setting per frame changes the look as it plays.
- Noise differs from frame to frame, so the filtered residue still flickers. For a static or slowly moving shot, average aligned frames before filtering (`restoration_ops.py burst`); for render noise, more samples beat any filter.
- Treat edge-preserving filters on moving edges with care: a threshold that flips between frames makes edges pop. Check the filtered sequence at speed, not only on stills.
- Denoise before compressing for delivery: noise costs bitrate and invites blocking.

## Order of operations

Denoise before sharpening, upscaling or detail enhancement, because each of those amplifies noise. Denoise after any step that adds noise (a grade lifting shadows, a gain). The filters work on code values by default (`--space encoded`), where sensor and codec noise is closest to uniform; `--space linear` suits render noise in linear data. Decide once for the pipeline, keep it and record it (constraint 1): a filter tuned on one behaves differently on the other.

## Authored instability

The opposite of denoising is a drawing that wobbles on purpose: line boil, a hand-redrawn shimmer, a wobbly outline. It is a designed behaviour with four settings: amplitude (pixels of displacement), cadence (how many frames each variation holds, often two or three), spatial coherence (the size of the wobble feature) and hierarchy (where it is strong and where the focal subject stays still). Produce it with `geometry_transform.py displace --input line.png --procedural noise --amplitude 1.5 --scale 40 --frames 24 --out-dir boil/ --falloff focal.png`, then hold frames at the cadence (`frame_export.py sequence --holds` or `retime`) so it reads as redrawn, not as sliding. Accidental instability looks different: it has the wrong cadence (every frame, or irregular), no spatial coherence (single pixels jitter) and no hierarchy. If a line crawls by accident, find its cause (sampling, a threshold, an unstable matte) rather than adding a filter.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| outlines look smeared | Gaussian on an edge-heavy frame | edge-preserving filter, with edge threshold above the noise |
| plastic, waxy skin or "painted" texture | bilateral, NLM `--h` or TV too strong | lower strength, compare against a lighter filter |
| dust vanishes but thin lines go too | median window too large | `--radius 1`, or `--switching` |
| noise returns as flicker in motion | per-frame filtering of independent noise | aligned frame average, consistent settings, or more render samples |
| halos around contrasty edges | bilateral or guided with a poor guide | lower sigma-colour or `eps`, correct the guide |
| noise removed but compression blocks remain | structured artefacts | use deblocking in the restoration reference |

## Completion checks

- [ ] The noise type and level were measured and the filter chosen for them.
- [ ] The difference image shows noise, not structure.
- [ ] The hardest detail (small text, hair, thin lines) survived at the real size.
- [ ] One setting covers the whole shot and was checked in motion.
- [ ] Denoising came before any sharpening or upscaling.
