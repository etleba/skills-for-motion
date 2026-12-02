# Colour, Tone, Light and Material Integration

> **Load when:** an added element looks pasted onto a plate; colour or tone must match between layers, shots or displays; a frame has out-of-gamut colour after compositing; a grade, equalisation, tone mapping or dehaze is being considered inside a composite; deciding light, contact shadow, rim or atmosphere for an element; judging whether a material reads; checking colour in real viewing conditions.

## Contents

- Decide the coordinates of the operation
- Match the element to the plate
- Light, contact and depth cues in a composite
- Grading operations and when they belong in a composite
- Gamut and out-of-range values
- Perception checks
- Material cues and how to test them
- Value structure and sequences
- Viewing conditions
- Failure signatures and corrections
- Completion checks

The colour operations themselves (white balance, histogram and local equalisation, power-law tonal mapping, Retinex and homomorphic correction, tone mapping, dehazing, gamut mapping, appearance models) belong to the grading-colour-and-light Skill; apply that Skill for the operation, and use this reference for the compositing decision around it.

## Decide the coordinates of the operation

Colour numbers mean different things in different spaces, and an operation is only right in the space it was designed for:

- **Encoded display RGB** (sRGB code values): what a PNG or a screen holds; right for display-referred checks and for hosts that blend code values.
- **Scene or light arithmetic** (linear): right for over, blur, resize, defocus, motion blur, glow and exposure changes. Every compositing script here works on associated linear light unless it says otherwise.
- **Perceptual lightness and chroma** (OKLab, CIELAB, CAM16): right for editing how colour looks (adjust lightness without hue shift, interpolate colour, map gamut).
- **Appearance models**: right when the viewing conditions (adaptation, surround) are part of the question.

Convert explicitly between them and keep each coordinate's meaning and range intact. `frame_export.py convert --out-encoding linear --bits float` converts values (it does not relabel them); `sequence_qc.py inspect --input f.png` reads the file's own bit depth, colour type and header chunks so a mismatch is found before the grade.

When two images should match and do not, compare them under the same explicit working and viewing transforms before calling the difference taste: trace it through file interpretation (a profile ignored, a range clipped, limited versus full range, a transfer function applied twice) and display, then through the grade.

## Match the element to the plate

An element looks pasted when it differs from the plate in a measurable way. Match them in this order and look at the composite at speed after each:

1. **Black and white levels.** Where the plate's blacks sit (lifted, crushed, tinted), and where its highlights clip. Sample patches in both and match black and white points before anything else; a wrong black level shows in every dark pixel.
2. **White balance, exposure and contrast** as separate controls: correct source white balance, exposure and tonal relationships distinctly, while preserving intended neutrals, subject colour and highlight and shadow detail.
3. **Saturation and hue relationships**, element against surround.
4. **Edge softness, blur and grain**, matched to the plate (matte reference, loops and effects references).
5. **Light direction, colour and quality**, then contact and atmosphere (next section).

Judge on frames chosen to be hard: the darkest, the brightest, the most saturated and a cut.

## Light, contact and depth cues in a composite

- **Separation.** Establish it first by pose, background mass and value, then assign key, fill, rim and atmosphere by narrative priority. Remove the rim or finishing light to see whether the structure still reads; if it does not, it is carrying too much.
- **Rim and wrap light.** `composite_effects_builder.py light-wrap` spills blurred plate light over the inside of an edge, the cheapest way to tie an element to its background (effects reference).
- **Contact.** Reinforce an intended contact with converging contours, local occlusion and a contact shadow, and remove those cues when separation is the intent. Build a contact shadow as a layer: take the element's matte, blur it (`composite_effects_builder.py filter --mode blur`), offset it (`transform --shift`), darken and multiply it on the surface in a `stack`. Compare the shot at the moment of contact and release.
- **Depth.** Edge contrast and softness should follow depth, haze and volumetrics: distant elements lose contrast, saturation and edge crispness together, with deliberate exceptions for the focal subject or a landmark. After grading, compare every depth layer, because a grade applied to the whole picture undoes depth cues set by layer.
- **Diagnostic versus flattering light.** Check an element under broad, hard grazing and reflective lighting at a stable exposure beside a reference object; this exposes surface and silhouette problems that a flattering key hides. Keep the flattering version for delivery.

## Grading operations and when they belong in a composite

Use these after the composite is built and matched, on the combined image, unless a layer needs one on its own:

| Operation | Use when | Check |
|---|---|---|
| white balance, exposure, tone curve | source colour or tonality is off | neutrals stay neutral; highlight and shadow detail survive |
| global histogram equalisation | a flat, low-contrast image must read clearly (technical or reference imagery) | clipping, amplified noise, colour shifts when applied per channel instead of to lightness |
| local (adaptive) equalisation | uneven local contrast in detail-rich images | tile boundaries, clip limit, noise amplification |
| power-law (gamma) remapping | shadows or highlights need a controlled lift or squeeze | explicit input range and space; shadow detail, highlight compression, colour shift |
| illumination correction (Retinex, homomorphic) | uneven lighting across a plate | halos at strong edges; subject colour; local contrast that still looks plausible |
| tone mapping | a high-range image must fit a display range | local contrast, highlight behaviour, colour and halo control |
| dehazing | atmospheric veil must be reduced | depth relationships, colour cast, unstable recovery in dense haze |

Do these on the rendered frames, check the sequence for flicker when the correction adapts per frame (whole-shot parameters are steadier), and keep the ungraded version.

## Gamut and out-of-range values

Compositing creates colours the destination cannot show: saturated glows, wide-gamut sources, additive sums above 1. Writing them to an 8-bit file clips each channel separately, which changes hue. Keep float data until the last step (`.npy`; every report here gives a `clipped_fraction` where a write clips), then map into the destination gamut by reducing chroma while holding lightness and hue (searching the feasible chroma and treating endpoints and the final encoded output explicitly). Where that cannot hold all three, project toward an adaptive lightness anchor and compare the lightness change against plain chroma reduction. Test the result on the saturated frames.

## Perception checks

- **Saturated against neutral.** Compare at matched measured luminance: a saturated accent often draws more attention than intended. Adjust hue, chroma, area or surrounding values.
- **Surround.** A colour looks different on different surrounds. View the element in its real surround, on a neutral surround and at the relevant size ratios (`alpha_composite.py sheet` lays a cut-out over several backgrounds); if the relationship is lost, separate the element, quieten the surround, change size or apply a measured contextual correction.
- **Hue shift with luminance.** A brightness ramp does not preserve perceived hue. Check endpoints and the intermediate values on the target display, not on the sliders.
- **Interpolating colour.** Inspect intermediate hue, lightness and chroma in a transition, and compare the perceptual path with the light or pigment operation you actually mean.
- **Appearance under conditions.** When adaptation, background or surround change, model the appearance and compare a reproduction for the destination conditions.

## Material cues and how to test them

An element reads as a material through the joint effect of geometry, light, viewpoint, surface response and movement, not through texture detail alone.

- **Share the conditions.** Compare the subject and its environment under the same light; a pasted-on look is nearly always a mismatch there.
- **Find the layer responsible.** Model appearance as bulk material, reflecting interface, coating, fibres, structure and history; isolate which layer carries the wrong cue instead of stacking more.
- **Base before detail.** Build from geometry and dominant optical response, then meso and micro structure and causal wear. Check identity with detail turned off: dense texture can mask a wrong base.
- **Neutralise colour.** Inspect highlight shape, reflection clarity, grazing response and layer separation under broad and hard lights; add the channels the material needs (scattering, emission, anisotropy).
- **Imperfection must be causal.** Place wear and flaws where construction, use, medium or capture would put them; random noise is not a cure for a synthetic look.
- **Boundaries.** Build a material boundary with thickness, bevel, seam, overlap, transmission and wear, not a colour change alone, and test it under light that exposes the join.
- **Reflections.** Distribute clear, broad, interrupted and suppressed reflections by substance and by focal role, and compare under shared light.
- **Neighbours.** Compare neighbouring materials on value, hue, roughness, edges and texture, and adjust the conflicting channel to strengthen a needed distinction or to integrate a subject.
- **Cue removal test.** Remove cues one at a time and ask viewers to name the substance and the scale on the target geometry; use equal-value greyscale variants to expose dependence on colour. Keep the smallest effective set under the intended light and motion.
- **Interchange.** Moving a look between renderers or tools through a portable core keeps the common semantics; keep specialist extensions where needed and compare a reference render in each target, because a file that loads is not a look that matches.

## Value structure and sequences

- Compress a frame into a few value groups and repair mass, focal point and depth separation before finishing: `stylise_treatments.py separate --input frame.png --out-dir values/ --plates luma:4` writes four value bands so hierarchy hidden by texture shows.
- Across a strip or reel, arrange value, palette, light and focal colour changes by the beat, keep neutral passages, and check context-dependent associations; `sequence_qc.py inspect --input anim.gif --contact sheet.png` lays out evenly spaced frames to read the colour sequence at a glance.

## Viewing conditions

Test colour and dark tones under representative ambient light, display brightness, viewing angle and display mode, and keep the controlled proof apart from ordinary use. Look for lost saturation, veiling glare, white-point adaptation, dark smearing and altered apparent depth before you change the palette. Design light and dark arrangements separately around the same hierarchy: choose foreground tones, background layers, accent strength and depth cues for each polarity, then compare real content and the transition between them.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| element's blacks differ from the plate's | black levels not matched | sample and match black point first |
| hue shifts when a glow brightens | per-channel clipping | keep float, gamut-map at the end |
| depth flattens after a grade | whole-picture grade over layer cues | regrade per layer, compare depth layers |
| element looks pasted despite matched colour | light, contact or grain differ | contact shadow, wrap, grain |
| equalisation amplifies noise | clip limit too high, tile too small | lower the limit, enlarge tiles, denoise first |
| colour differs between two tools | file interpretation or double transfer | compare under explicit transforms |

## Completion checks

- [ ] Each operation ran in the right coordinates, converted explicitly.
- [ ] Black and white levels, white balance, exposure and contrast were matched before saturation and look.
- [ ] Out-of-gamut values were kept until a deliberate gamut map.
- [ ] Contact, edge softness and depth cues were checked on every layer after grading.
- [ ] Colour was checked on a neutral surround, the real surround and in real viewing conditions.
- [ ] A material that did not read was diagnosed by removing cues, not by adding texture.
