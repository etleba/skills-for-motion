# Colour and tone in graphic systems

> **Load when:** colour decisions affect a graphic system's hierarchy, transitions or delivery: an accent that dominates, a colour that changes in its surround, choosing the space for an edit or a blend, bringing a colour into gamut, building a palette, fading between colours, preparing for print, or correcting exposure and white balance.

## Contents
- Colour as structure first
- Attention and surround
- Choosing the space for the operation
- Gamut
- Palettes from required uses
- Colour transitions
- Print and tonal correction
- Failure signatures
- Completion checks

Use colour first to organise separation, grouping, depth, emphasis and continuity, and only then for symbolism, whose effects depend on context. Ask which elements belong together, which layer advances or recedes, where the sequence turns, which value relations survive with colour removed, and whether the palette survives delivery, accessibility and ambient conditions. Contrast and colour-vision checks are in the access reference.

## Attention and surround

- **Saturated against neutral.** Compare saturated and neutral elements for brightness and attention at the same measured luminance; a saturated accent can dominate unexpectedly. Adjust hue, chroma, area or the surrounding values rather than just making the intended element bigger. `scripts/layout_audit.py weights` carries saturation as one term of an element's weight, and the greyscale and value-group panels of `scripts/review_sheets.py thumbs` show what the colour was adding.
- **Surround induction.** A colour changes with what surrounds it. Compare an element in its real surround, against a neutral surround and at the size ratios that matter; if the intended relation is lost, separate the elements, quieten the surround, change the sizes or adjust the colour for its context, measuring the adjustment. Never approve a colour from a swatch on white.

## Choosing the space for the operation

Choose coordinates for the operation and convert explicitly, keeping the meaning and range of each. Encoded display RGB suits storing and displaying colour. Arithmetic that models light (blending, blurring, anti-aliasing, mixing light sources) belongs in linear light. Editing lightness, chroma or hue in a way that looks even needs a perceptual space (Oklab or Oklch here), and judgements that depend on viewing conditions need an appearance model. Doing a perceptual edit in encoded RGB, or light arithmetic on encoded values, is the usual source of dark fringes, muddy gradients and hue shifts.

## Gamut

When a colour falls outside the destination gamut, reduce chroma while holding the intended lightness and hue as far as the algorithm allows: bracket and search the feasible chroma, handle the endpoints and tolerances, and check the encoded output. Where holding lightness, hue and chroma together is impossible, map by projecting toward an adaptive lightness anchor on the grey axis, and compare the resulting lightness change against plain chroma reduction before choosing. `python scripts/review_sheets.py ramp "#00ffff" "#ff00ff" --space oklch --gamut chroma|anchor|clip` reports how many steps left the gamut and were mapped back, and writes the strip; a hard clip shifts hue and flattens detail near the boundary.

## Palettes from required uses

Build a tonal palette from the uses it must serve and the lightness stops they need, then shape the chroma envelope to the gamut's actual limits and the intended accent strength. Inspect the perceptual spacing of the steps, and validate the foreground and background pairs the palette will really use (text on surface, state on state) at the contrast they need: `python scripts/review_sheets.py contrast frame.png --box ... --text-colour "#..."` measures them on a delivered frame. A palette is finished when its used pairs pass, not when its swatches look even.

## Colour transitions

Choose the interpolation path by looking at the intermediate hue, lightness and chroma, not only the endpoints, and compare a perceptual path with the light or pigment operation you actually mean. Encoded-RGB interpolation between strong complements passes through a grey, darker middle; linear light mixes the way light adds but brightens the middle; a perceptual path keeps lightness and chroma steps even; pigment mixing is a different model again.

`python scripts/review_sheets.py ramp "#ff0000" "#00ffff" --compare --steps 11 --out-dir out` writes all four paths on one sheet and, for each, the Oklab lightness and chroma of every step, the lightness dip below both endpoints (flagged beyond 0.04), the midpoint chroma over the end chroma (flagged below 0.5) and the steps mapped back into gamut. Pick the path whose middle you would accept, then tune the endpoints, not the interpolation code, when the middle still looks wrong.

## Print and tonal correction

- **Print.** To prepare a motion-derived image for physical print, fix the dimensions, supply enough raster sampling (pixels = print size in inches x output resolution), use the appropriate colour profile, and soft-proof and check the output; a screen preview does not predict ink.
- **Exposure, white balance and tone.** Correct them as separate controls: exposure as a scale in linear light, white balance as per-channel gains in linear light chosen from a known neutral, tone as a curve applied last. Preserve the intended neutrals, the subject colour and the available highlight and shadow detail, and check that the neutrals measure neutral and nothing clipped that was not clipped before (`review_sheets.py diff` against the original shows what moved).

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| An accent dominates | saturation outweighs its role | quieten the accent or its surround |
| Colour looks different in context | surround induction | test in the real surround |
| Gradient goes muddy | encoded interpolation between complements | change the path; compare with `ramp` |
| Dark fringes at edges | blending encoded values | blend in linear light |
| Hue shifts after clipping | hard gamut clip | map chroma at constant lightness and hue |
| Palette fails in use | swatches checked, pairs not | measure the pairs on frames |

## Completion checks

- [ ] Each colour operation states its space, and conversions are explicit.
- [ ] Accent dominance and surround effects were checked in the real context.
- [ ] Out-of-gamut colours are mapped by a chosen rule and the encoded result was checked.
- [ ] Palette pairs in use pass at their required contrast; transitions were previewed step by step.
