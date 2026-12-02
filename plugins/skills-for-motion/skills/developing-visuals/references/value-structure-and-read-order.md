# Value Structure and Read Order

> **Load when:** judging whether a frame or sequence carries its intended first, second and third read; finish may be hiding a weak hierarchy; competing cues need ranking and quieting; or value, colour and accessibility relationships are being set.

## Contents
- Define the read before looking
- Compress the values
- Squint and blur
- Build value first
- Check where attention goes
- Quiet the competitor, then lift the focus
- Balance, colour and surround
- Access and gaze
- Failure signatures
- Completion checks

## Define the read before looking

State the required order of information before looking at the finished image: what must be recognised in about a second, what relationship or action becomes clear next, and what detail rewards a longer look. Then test it.

1. View the frame for one second at intended size; write down the actual first read.
2. Repeat in greyscale, and with sound off.
3. Track moving elements and cuts: where does attention land before and after each transition?
4. List the competing cues: brightness, colour, a face, text, motion, detail, edge, centrality.
5. Remove or redirect the cheapest competing cue first.
6. Retest with people who have not seen the work, and ask what they saw, not whether they liked it.

Do not use every hierarchy cue at full strength on every frame; reserve contrast, motion, detail and saturation so the sequence can escalate. A saliency model or blurred view is evidence of where contrast sits, not of comprehension: meaning, expectation and task also direct attention.

## Compress the values

Reduce the frame to three to five value groups and check that the intended focus separates from its surround, depth planes separate from each other and the major masses hold. Repair the structure before adding finish, because texture and colour can hide a hierarchy that is not there.

`scripts/value_structure.py groups IMAGE --levels 4 --focal REGION --plane sky=REGION --plane ground=REGION --output groups.png` groups CIE L* by natural breaks (a one-dimensional k-means; `--method quantile` for equal populations, `interval` for equal ranges), writes the N-tone image with each group's mean tone, and reports each group's range and coverage. With `--focal` it reports the focal region's mean difference from its surround and whether its modal group differs (separated needs both, with `--min-delta` 10 L* by default); each `--plane` lists its modal group, and planes that share a group and a tone are reported as merging. A group covering over 70 percent of the frame, or under 1 percent, is flagged. When the focus does not separate, change the value of its surround or of the focal mass until their modal groups differ and the gap reaches `--min-delta`; when two planes merge, push one toward the next group (atmosphere lifting the far plane, shadow dropping the near one) or put a band of contrasting value between them, then run `groups` again. Regions are in the pixels of the file you pass in.

## Squint and blur

A squint or blur reveals the dominant masses and exposes noise mistaken for structure. A blur radius means little on its own: it must be read against image size. `scripts/value_structure.py squint IMAGE --blurs 0.01,0.02,0.04 --focal REGION --sheet squint.png` blurs by a fraction of the short side, writes the views, counts the dominant masses (at least 1.5 percent of the frame) at each blur and reports how much of the focal contrast survives. If the focal contrast falls away quickly, the hierarchy lives in fine detail; strengthen the mass or the value gap. If no mass remains at moderate blur, the image is texture at that scale and needs grouping.

Blur and greyscale expose different dependencies, and neither proves internal balance or reading. Greyscale is not a colour-vision simulation; `ladder` (below) renders those views.

## Build value first

Make the composition in rungs: black-and-white masses, a three-value study, the real type and content, a colour block-in, then finish. Do not advance a rung until the previous two carry the intended first and second read. The signature of skipping this is a frame that only works when bloom, shallow depth of field or saturation is on. When the frame already exists (key art, a generated image, a frame from footage), work the other way: run `ladder` on it and repair from the first rung that fails, rather than redrawing from the masses.

`scripts/value_structure.py ladder IMAGE --focal REGION --levels 5 --sheet ladder.png` builds the rungs (2 tones, 3 tones, N tones, greyscale, finished) and reports the first rung at which the focal region separates, warning when it arrives late and when it never separates in value (`read-depends-on-finish`). It also reports the finished frame's CIE76 colour difference between the focal region and its ring, and says so when the separation is carried by hue alone: a saturated subject on a pale ground of the same lightness reads in colour and vanishes in greyscale, under colour-vision differences and on a low-contrast display. It also renders the finished frame under protan, deutan and tritan simulation (Machado, Oliveira and Fernandes 2009, full severity, in linear sRGB), reports the focal colour difference in each, and, when no value rung separates the focus, warns where that difference falls below `--min-delta` (`read-lost-under-colour-vision-simulation`).

## Check where attention goes

`scripts/saliency_sequence_proxy.py frames... --region title=REGION --region hero=REGION` computes a multi-scale centre-surround map from lightness and two colour-opponent channels, lists the strongest peaks with inhibition of return (the first, second and third reads the proxy would give), reports each region's strongest peak, orders regions by it, and warns when the strongest peak is not in the region you listed first. Across frames it follows the first peak and reports jumps, which are intended at a cut and accidental inside a move; the earlier energy, centroid and `attention_drift` are kept. It models bottom-up contrast only: faces, text, meaning and task are absent, so treat a disagreement as a reason to test with people.

For sequences, `scripts/contact_sheet.py profile` charts lightness, contrast, colour, detail and change per frame and warns when every frame is a climax or no frame is neutral (below).

## Quiet the competitor, then lift the focus

When two cues compete, reduce the unnecessary prominence of the competitor first: its size, contrast, colour, isolation or timing. Only then escalate the focal cue. Compare each change, keep supporting information legible and accessible, and stop when the intended read is regained. Raising the focus alone leaves a louder, flatter frame.

## Balance, colour and surround

- **Balance.** Map the perceived centres of attraction, not the geometric centre. Balance unequal weights with counterweight, direction, alignment and continuation, and remove an element to test its role. Mathematical centring and random asymmetry both miss it.
- **Saturation against neutral.** Compare saturated and neutral elements at matched measured luminance. If the saturated accent dominates unexpectedly, adjust its hue, chroma, area or the surrounding values.
- **Surround.** A colour is read against what surrounds it. Compare the element in its real surround, against a neutral surround and at the relevant size ratios. Use separation, a quieter surround, a size change or a measured contextual adjustment when the intended relationship is lost.
- **Tonal palette.** Build a palette from the required uses and lightness stops, fit the chroma envelope to the gamut and the intended accent strength, inspect the perceptual spacing of the steps, and validate the foreground and background pairs the design will actually use.
- **Colour over time.** Plan value, palette, light and focal colour per beat and review them as a strip or a timed reel, not as separate full-screen paintings. Keep neutral recovery passages so peaks mean something, and check any association in its context. `scripts/contact_sheet.py profile FRAMES --strip colour-strip.png` draws the mean colour of every frame as a strip and warns when no frame is near neutral.

## Access and gaze

- **Reduced reading.** Essential recognition must survive small output, reduced contrast, colour-vision simulation (the three views from `ladder`) and reduced acuity. Replace hue-only distinctions with a diagnostic shape, value, spacing or timing cue, and retest the required task after the correction.
- **Where figures look.** A look or orientation toward a target is a staged event: coordinate the look, the audience's chance to follow it and the reveal or action at the target, and inspect eyelines, staging and shot changes for a misleading destination. `scripts/layer_block.py annotate` draws the attention transfers over the still so the order is visible.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Lovely image, unclear read | style cues compete, no priority | rank the cues, quiet the competitor |
| Works only with glow, blur or saturation | finish carrying hierarchy | return to the value rungs |
| Focus vanishes in greyscale | hue-only separation | add a value gap or accept and test the consequences |
| Everything equally important | uniform contrast, edge, motion | strengthen one task-relevant cue, suppress support |
| Strong peak in the wrong place | decorative element out-contrasts the subject | lower its contrast or move it |
| Accent colour overpowers | matched-luminance comparison skipped | adjust chroma, area or surround |

## Completion checks

- [ ] The intended read order was written before testing, and the actual first read was recorded.
- [ ] Three to five value groups carry the focus and the depth planes.
- [ ] The read survives a squint scaled to the image size and greyscale; hue-only separation is declared.
- [ ] Competing cues were quieted before the focal cue was lifted.
- [ ] Unfamiliar viewers confirmed the order, or the test is marked NOT RUN.
