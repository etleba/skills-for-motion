# Colour System and Working Space

> **Load when:** choosing which coordinates an operation runs in, converting between them, measuring a colour difference, predicting how a colour looks under other viewing conditions, or diagnosing why a colour looks brighter, shifted or different in hue than its numbers say.

## Choose coordinates for the operation, not for the project

Every colour operation has a space where its arithmetic means what it should. Name the operation first, then the coordinates:

| Operation | Coordinates | Why |
|---|---|---|
| adding or scaling light: exposure, light passes, glows, motion blur, defocus, resampling, alpha compositing | scene-linear RGB with stated primaries (linear sRGB/Rec. 709, ACEScg, linear Rec. 2020) | light adds linearly; encoded values do not |
| storing or sending to a display | the display's encoding: sRGB, Display P3, Rec. 2020 with PQ or HLG, gamma 2.4 for video | what the device expects |
| editing lightness, chroma and hue independently; palettes, ramps, perceptual interpolation | Oklab/OkLCh, or CIELAB/LCh with an explicit reference white | lightness is roughly uniform and separable from colour |
| a colour difference | Oklab distance, CIEDE2000 in CIELAB, or CAM16-UCS | see "Measure a difference" below |
| how a colour looks under a different light level, surround or white | CAM16 (or its Hellwig-Fairchild revision) with viewing conditions | adaptation and surround change appearance |
| matching a host that already uses one | HCT for Material-style colour, the host's own space otherwise | the host's numbers are the contract |

Rules that keep the numbers honest:

- Record primaries, white point, transfer function, range (full or legal) and alpha convention for every image and colour. "RGB" alone is not a colour specification; an identical hex string means different colours in an sRGB file and a P3 file.
- Decode before light arithmetic and encode after it. Blur, scale, composite and expose in linear light; do not run them on encoded sRGB values (dark halos, muddy blends and wrong motion blur are the signature).
- HSL "lightness" and YCbCr luma are not perceived lightness or linear luminance. Pure yellow and pure blue share HSL L = 50% yet differ by a factor of almost 13 in luminance.
- A perceptual space is not a light space: interpolating in Oklab is a design choice about how a change looks, not a model of mixing two lights. Choose by what the transition must do (`references/temporal-colour-interpolation.md`).
- Convert assets into the working space once, at a controlled boundary, and keep the original. Repeated round trips through clipped or quantised spaces accumulate loss.
- Keep each coordinate's range and meaning: L in Oklab runs 0 to 1, in CIELAB 0 to 100; CAM16 J and HCT tone are on different scales; CIELAB D50 (CSS `lab()`) and D65 values differ for the same colour.
- Decide operation order where order changes the result: grading before or after compositing, tone mapping before or after a glow, premultiplying before or after a colour change. When unsure, run both orders on a real frame and compare; a non-commuting pair needs a fixed order written into the pipeline (`references/colour-management-proof-and-delivery.md`).

`scripts/colour_light_lab.py convert` moves one colour between sRGB, linear sRGB, Display P3, Rec. 2020, ACEScg, XYZ (D65 and D50), CIELAB and LCh (D50 and D65), Oklab, OkLCh, CAM16 under stated viewing conditions, and HCT, and says whether the colour is inside each RGB gamut. The arithmetic lives in `scripts/_colour_core.py`, which every colour script imports.

## Measure a difference with a stated metric and reference

A difference value means something only with its metric, its reference colour and the conditions it answers for.

- **Oklab distance (deltaEOK):** quick and hue-even enough for design work; CSS Color 4 treats 0.02 as a just-noticeable step for gamut mapping.
- **CIEDE2000:** the usual metric for small differences in CIELAB; state D65 or D50.
- **CIE94 / CIE76:** CIE94 is asymmetric (the first colour is the reference); CIE76 is plain Euclidean CIELAB, kept for comparison with older work.
- **CAM16-UCS:** when the question is about appearance under specified viewing conditions.

No metric is a universal visibility threshold: size, surround, time on screen, motion and the viewer change what is noticed. Inspect problem hues (blues, where CIELAB bends) and large differences by eye rather than trusting a single number. Use `scripts/deltae_sequence.py` for timed sequences (steps, rates per second, distance from a reference, path length, your own limits) and the same metrics for one-off comparisons.

## Check apparent brightness, not only luminance

Two colours of equal luminance do not look equally bright when one is saturated: the Helmholtz-Kohlrausch effect makes saturated reds, blues and magentas look brighter than a grey of the same luminance. In motion this shows as a saturated accent that dominates attention, a coloured glow that reads hotter than its neutral neighbour, or a data colour that pulls focus from a larger value.

1. Match measured luminance first (WCAG relative luminance or Y).
2. Compare the saturated element and a neutral at that luminance side by side, at delivered size, on the real background.
3. Estimate the effect with `colour_light_lab.py hk`, which reports Nayatani's (1997) L*_HK for object colours and the Hellwig-Fairchild (2022) J_HK under stated viewing conditions. The models disagree on some hues (Nayatani's variable-chromatic-colour weighting lowers some yellows; Hellwig-Fairchild raises them slightly); treat both as estimates and decide by eye.
4. When the accent dominates unexpectedly, reduce its chroma, shift its hue toward one with a smaller effect, shrink its area, or raise the surrounding values; then recheck hierarchy over the whole sequence.

The effect is not a multiplier to apply blindly, and it never replaces a readable-contrast check (contrast is computed from luminance, `references/contrast-luminance-and-flicker.md`).

## Check a colour in its surround

A colour's appearance depends on what surrounds it. A grey on a saturated field takes on the complementary tint; a thin line or fine pattern takes on its neighbours' colour instead (assimilation, Bezold spreading); a small swatch reads differently from a large field. In motion, an object crossing backgrounds can change apparent colour mid-shot, and a fixed brand grey can look pink on green.

1. View the element in its real surround, then against a neutral mid-grey, then at the size ratio it has on screen. Fine patterns and larger regions need separate tests, at the real viewing distance.
2. If the intended relation is lost, separate the element (outline, gap, backplate), quieten the surround, change its size, or adjust its colour for that context and record the adjustment as contextual, not as a palette change.
3. Recheck at the moments it crosses different backgrounds, not only at a hero frame.

## Check hue while luminance changes

A colour's hue appears to shift as its intensity changes (the Bezold-Brücke effect): a dimming orange can drift toward red, a brightening one toward yellow; a pulsing emissive or a hover glow can change hue perceptually though its chromaticity is fixed. Compare the endpoints and several intermediate intensities on the target display. If the drift matters, hold perceived hue by adjusting OkLCh hue slightly along the ramp (Oklab hue is more constant across lightness than HSL or CIELAB hue, but not perfectly), and judge by eye; no numerical correction from this effect is reliable enough to apply blind. Sample at least five intensities (both ends, the midpoint and the quarters), correct in steps of one or two degrees of OkLCh hue at the samples that drift, interpolate between them, and stop when every sample reads as the same hue at its real size and duration.

## Predict appearance under other viewing conditions

When a piece moves between a bright office monitor, a dim grading suite, a dark cinema, a projection or an installation, the same numbers can look different: adaptation, adapting luminance, background and surround change perceived lightness, colourfulness and contrast (Hunt effect: colourfulness rises with luminance; Stevens effect: contrast rises with luminance; Bartleson-Breneman: dark surrounds lower apparent contrast).

1. Write both viewing conditions: white, adapting luminance L_A in cd/m^2 (often 20% of the white's luminance), background Y_b (0-100), surround (average, dim, dark) and whether the illuminant is discounted.
2. Run `colour_light_lab.py appearance COLOUR --source-viewing a.json --destination-viewing b.json`. It holds CAM16 J, C and h from the source conditions and solves the corresponding colour under the destination, reporting whether it fits the destination gamut. When it does not fit, map it with the procedure in `references/gamut-palettes-and-roles.md` (keep lightness for text and fine detail, chroma for saturated accents) and read what the mapping gave up from `colour_light_lab.py gamut`.
3. Treat the result as a starting point for the destination grade and check it on the real destination. CAM16 is a uniform appearance model, not a guarantee; very dark surrounds, very high luminances and HDR fall outside its well-tested range.
4. Keep "make it look the same" (appearance matching) distinct from "make the numbers the same" (colorimetric matching) in the handoff.

## Failure modes to catch

- Blurring, scaling or compositing encoded sRGB.
- Calling a triplet "linear" without primaries, or a hex value a complete colour.
- Reading HSL lightness or YCbCr luma as brightness.
- Quoting a deltaE without its metric, reference or white.
- A saturated accent that steals focus at "equal" luminance.
- Judging a colour as a swatch and not where it moves.
- Assuming a palette that works in the office works in the cinema.

## Completion checks

- [ ] Each operation runs in coordinates where its arithmetic is meaningful, and every image's encoding is written down.
- [ ] Colour differences name the metric, the reference and the white.
- [ ] Saturated accents, surround effects and hue under intensity change were checked on the real background and display.
- [ ] Cross-venue work states both viewing conditions and was checked on the destination.
