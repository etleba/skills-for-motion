# Image Tone and Illumination Correction

> **Load when:** correcting or reshaping existing pictures and footage: white balance, exposure, exposure flicker through a sequence, tonal remapping, histogram equalisation, adaptive local contrast, uneven illumination (Retinex, homomorphic filtering), haze, tone and texture edited by scale, blending two plates seamlessly, measuring and removing noise, removing screen spill from a keyed foreground, or keeping colour steady in imagery painted or traced from live action.

## Choose the operation from the symptom

All operations are subcommands of `scripts/image_tone_ops.py`; each works in a stated domain and reports its side effects (clipping, hue shift, detail gain, gamut excursions).

| Symptom | Operation | What it changes, and what it leaves alone |
|---|---|---|
| neutrals are not neutral | `white-balance` | channel gains in linear light, green fixed so exposure stays; from a known neutral region (`--method reference --region x,y,w,h`, the most reliable), the scene average (`grey-world`), the brightest percentile (`white-patch`) or explicit `--gains` |
| everything too dark or too bright | `exposure --stops` | linear-light scale; reports new clipping |
| mid-tones or contrast misplaced | `power --gamma` with input and output ranges | a power curve on encoded or linear values; `--channel luminance` keeps hue, `rgb` shifts it |
| a narrow range must be spread for reading | `equalise` | the whole histogram flattened; strong, posterises and lifts noise; for inspection more than for a final look |
| local detail hidden in flat regions | `clahe --tiles --clip` | per-tile equalisation of Oklab lightness with a slope limit, blended between tiles |
| light falls off across the frame over detail that must stay | `retinex` or `homomorphic` | broad illumination compressed, reflectance detail kept |
| haze or atmospheric veil | `dehaze` | the dark-channel haze model inverted, with some haze kept on request |
| tone and texture need different treatment | `bands` | contrast by spatial scale in Oklab; optional multiband blend of a second picture |
| grain or sensor noise | `noise`, then a denoiser | measured per channel, luma against chroma and by brightness |
| a keyed foreground carries the screen's colour | `despill` | the screen channel limited by the others, light put back, real screen colours protected |
| exposure or colour jumps from frame to frame in captured frames (stop motion, timelapse, flickering lamps) | `deflicker` (sequences only) | one gain per frame, or per channel, in linear light toward a target taken from neighbouring frames or a grey card; slower changes kept; how to shoot and measure it is in `references/capture-merge-and-tone-mapping.md` |

## Keep corrections separate and in order

1. Decode first: `--encoding srgb` (default) or `linear` says how file codes are read; `.hdr` is always linear. Light arithmetic happens in linear light, perceptual edits in Oklab.
2. Measure noise before anything that raises local contrast (`equalise`, `clahe`, `retinex`, `homomorphic`, `bands` detail gains, `dehaze`), and denoise first when it is visible: all of these amplify it.
3. White balance, then exposure, then tone shape, then local operations, then the grade. Each is a separate control with its own record, so a later change to one does not silently redo another.
4. Protect what must survive: balance on a region known to be neutral rather than the frame average when the scene has a dominant colour; check skin and brand colours; prefer luminance-only variants when hue must hold. Each report gives clipping before and after and the mean hue shift; `power` also reports the share of pixels below 2% luminance before and after (`shadows_below_2pct`), and every operation warns `shadows-crushed` when more pixels reach black. Then use a gamma nearer 1, or keep the low end off black with `--out-low`, and check the darkest areas at full size.
5. For a sequence, pass `--frames dir/ --out-dir out/ --window N` (odd): gains, histograms, airlight and stretch limits are pooled over a sliding window so the correction does not pump. The report's `added_mean_lightness_flicker_max` says how much frame-to-frame lightness change the operation itself added; widen the window when it warns.

## Global and adaptive contrast

- `equalise` maps the cumulative histogram onto the full range. It suits revealing what is in a dim plate or a reference for tracking; as a look it flattens hierarchy and exaggerates noise. `--channel luminance` (default) keeps colour ratios; `rgb` equalises each channel and moves hue. `--bins` (256) sets how finely the histogram is divided, and fewer bins posterise. Compare `highlights_clipped`, `shadows_crushed` and the hue shift in the report; when the result is wanted as a look, use `clahe` with a low `--clip` or a `power` curve instead.
- `clahe` (Zuiderveld) equalises lightness per tile with each tile's histogram clipped at `--clip` times the mean bin count (1 leaves the mapping near identity; 2 to 3 is moderate), the excess redistributed, and neighbouring tile mappings blended bilinearly. More tiles act more locally. `max_local_gain` reports the steepest slope any tile applies (noise grows by that factor) and `regional_mapping_spread` how differently regions map the same input tone (high values show as blotches and halos around large shapes). In motion, a mapping that changes with content makes flat areas breathe: pool with `--window`. The defaults are `--tiles 8,8` and `--clip 2`. When `regional-spread` warns, use more tiles with a lower `--clip`; when `local-gain` warns, lower `--clip`. Look for blotches first in flat gradients at full size, across the tile boundaries.

## Separate illumination from reflectance

Both methods assume the picture is reflectance times a slowly varying illumination, and compress the slow part.

- `retinex` subtracts log-luminance surrounds at `--scales` (Gaussian sigmas in pixels; one value is single-scale). Choose scales larger than the detail you keep and smaller than the light variation you remove; `15,80,250` suits frames around 1000 pixels wide. Luminance mode keeps colour ratios; `--channel rgb` also equalises colour casts but moves hue. The result is mapped back onto the source's own percentiles (`--stretch`) so the overall key holds, and `--strength` blends it with the original. `broad_tone_change` and `broad_tone_range_5_95` show how much the illumination was flattened.
- `homomorphic` filters log luminance in frequency: variation longer than `--cutoff` pixels of wavelength is scaled by `--gamma-low` (under 1 compresses illumination), shorter by `--gamma-high` (over 1 lifts detail). It is a single, predictable split; Retinex mixes several. Set `--cutoff` (60 pixels by default) between the size of the largest detail to keep and the width of the light fall-off to remove, as for the Retinex scales; `--sharpness` (1) sets how abruptly the filter passes from one gain to the other. `illumination_range_stops_5_95` reports the light range before and after.
- Both put halos beside strong edges when compression is strong. When an edge must stay clean, use the guided split of `bands` below, which keeps edges in the base.

## Remove haze, keep depth

`dehaze` inverts I = J·t + A·(1 − t) with the dark-channel prior (He, Sun and Tang 2009): in haze-free outdoor patches one channel is near zero, so the dark channel estimates haze. The transmission t is refined by a guided filter and floored at `--t-min`; airlight A is the mean colour of the haziest 0.1% of pixels, pooled over a sequence.

- Keep some haze (`--keep 0.1` to `0.3`): haze is a depth cue, and removing all of it flattens space (`references/light-material-and-atmosphere.md`).
- `dense-haze`: transmission under 0.2 over much of the frame; recovery there amplifies noise and invents colour. `sky-violates-prior`: large bright smooth areas (sky, pale walls) break the prior and get over-corrected; raise `--keep`, or composite the original back over them with a matte after the run (dehaze takes no mask). `airlight-too-bright`: recovery went negative, because the airlight estimate (the mean of the 0.1% of pixels with the highest dark channel) is brighter than parts of the scene, usually when white or lit objects outrank the haze. For `dense-haze`, raise `--t-min` (0.1) or `--keep` so the thickest haze is lightened rather than recovered, or composite the original back there with a matte; for `airlight-too-bright`, crop the bright objects out and run again, or lower `--omega` so less haze is removed. `--patch` (15 pixels) is the dark-channel window (larger is more robust, coarser before refinement), `--omega` (0.95) the share of the estimated haze removed, and `--radius` (40) and `--eps` (0.001) the guided filter that refines transmission to the edges.
- `--transmission-out` writes the refined transmission, which doubles as a rough depth matte for grading or fog.

## Edit tone and texture by scale

`bands` works in Oklab lightness (or L, a and b with `--channel lab`):

- `--split pyramid`: a Laplacian pyramid. `--detail-gains` gives one gain per band from finest (2-pixel wavelength) to coarsest (2^levels pixels); `--base-gain` scales the contrast of the coarse residual around its mean. Unit gains rebuild the picture exactly (`reconstruction_error`). Use it to lift or soften texture at a chosen scale, for example `--detail-gains 0.7,0.85,1,1,1` softens fine skin texture while keeping pores and features.
- `--split guided`: one edge-aware base from a guided filter (`--radius`, `--eps`) and the detail left over. Strong edges stay in the base, so `--base-gain 0.7` compresses large-scale contrast without halos, where the pyramid's coarse bands would spread every edge into a ramp.
- `--blend other.png --mask mask.png` merges a second picture band by band (Burt and Adelson): each band crosses over at its own scale, so a join is wide where the pictures differ broadly and tight where detail differs. Use it to join two plates or patches whose tone does not match.
- Read `halo_fraction`: the share of the ring beside strong edges where the result gained slope the source did not have. Above 0.05 it warns: switch to the guided split or soften the base, coarse or finest gains. In sequences, keep gains constant across a shot; a texture gain that varies reads as texture crawling.

## Measure noise, then denoise

1. `image_tone_ops.py noise --input frame.png` (no `--out`; `--frames` for a sequence) estimates sigma with Immerkaer's Laplacian-difference operator away from edges: per channel, as Y'CbCr luma and chroma, in 8-bit code units, and by brightness. `chroma-noise` means colour noise dominates; `shadow-noise` means lifted or under-exposed shadows.
2. Choose the denoiser. BM3D-family collaborative filtering (grouping matched patches and shrinking them in a transform domain; the colour form works in a luma-chroma space and groups on luma; VBM3D and VBM4D match through time) gives the strongest classical results when given an accurate sigma. Non-local means (OpenCV `fastNlMeansDenoisingColored`, and its multi-frame form) is widely available and weaker: use it when no BM3D implementation is available or licensed, starting its filter strength near the measured sigma and checking fine texture for smearing. Check each implementation's licence before production use.
3. Give the denoiser the measured sigma in its own units, chroma stronger than luma, and denoise before lifting shadows or raising local contrast.
4. In motion, denoise with neighbouring frames: a still-image denoiser run frame by frame leaves residual texture that boils. Check a static region over time (`scripts/deltae_sequence.py` on sampled colours, `scripts/luminance_flicker.py` samples for brightness) and inspect edges, fine texture and skin for a waxy look. Measure again afterwards; where the look needs grain, remove the noise and add back matched grain deliberately.

## Remove screen spill from a keyed foreground

The matte can be right while hair, cloth and translucent edges still carry the green or blue of the screen. `despill` works on the straight colour of a keyed RGBA foreground in linear light:

- `--method average` limits the screen channel to the mean of the other two (the usual choice); `max` limits it only where it exceeds both (gentle: keeps yellows and cyans); `min` is strongest.
- `--replace luminance` (default) puts the removed light back as neutral so edges keep their brightness; `--replace "#rrggbb"` puts it back as the new background's light, so edges take on the environment they are composited into; `none` leaves them darker.
- `--protect mask.png` keeps real screen-coloured objects (a green shirt, foliage); `solid-areas-changed` warns when much of the solid foreground lost colour, a sign that something real was hit.
- `--check-backgrounds "#000000,#ffffff,#rrggbb" --check-out sheet.png` composites before and after over each background; judge edges there and through the shot, not over the original screen. `--spill-out` writes the removed amount as a map.

## Keep colour steady in imagery derived from live action

When frames are traced, rotoscoped or painted over live action, decide first which colour facts survive (local colour, light direction, shadow colour, highlight placement) and which are stylised (a flat palette, a graphic shadow colour). Then:

1. Sample colours from the plate at key frames and fix them as named palette roles (`references/gamut-palettes-and-roles.md`), so fills come from roles rather than fresh picks every frame.
2. Propagate colour only within a region's ownership; key it again where ownership or topology changes (a hand passing in front of a face), rather than letting interpolation smear one region's colour into another.
3. Measure chatter: sample each painted region's colour per frame and run `deltae_sequence.py` (step size and rate) and `luminance_flicker.py` samples. Repair by holding the key colours, not by blurring the whole frame, which also removes the authored line and texture character.
4. Keep the plate, the per-region colour map and the keys, so the mapping back to the source can be checked and redone; judge the result composited over its real background.

## Completion checks

- [ ] Each correction is a separate, recorded operation in its stated domain, in a sensible order.
- [ ] Clipping, hue shift, detail gain and halos were read from the reports, not assumed.
- [ ] Sequences were processed with pooled statistics and added flicker checked.
- [ ] Noise was measured before contrast-raising work and denoising was checked over time.
- [ ] Despilled foregrounds were judged over several backgrounds with real screen colours protected.
- [ ] Derived imagery holds its key colours through time.
