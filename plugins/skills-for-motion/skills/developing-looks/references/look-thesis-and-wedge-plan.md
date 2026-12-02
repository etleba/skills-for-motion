# Look Thesis and Wedge Plan

> **Load when:** turning a brief, references or an existing world into a testable look; deciding which uncertainty to test first; designing a wedge, factorial comparison or parameter search; or choosing between look candidates.

## Contents

Write the look as a proposition that can fail; decompose references by cause; choose the first test by risk and cost; design a controlled wedge; interacting factors; searching larger or expensive spaces; choosing between candidates; failure signatures; completion checks.

## Write the look as a proposition that can fail

A look thesis states what the viewer should perceive and how the image should behave, specifically enough to predict choices and to be disproved.

1. Write one sentence in terms of perception, hierarchy and behaviour, not medium or trend labels. "Cinematic", "premium" and "painterly" predict nothing. A usable form: "The village should feel hand-built and weathered: broad matte colour masses, restrained highlights, high-frequency wear only on handled edges, still legible in low-key winter light."
2. Name the primary emotional or informational job, what must stay recognisable through motion, and what may vary.
3. List three to five outcomes that must not happen (anti-targets): wrong substance, wrong scale, a cue that reads culturally or technically wrong, a look that only survives one light.
4. State the falsifier: the observation that would reject the direction ("if the wood reads as plastic under the hard grazing rig, the roughness model is wrong").
5. If the thesis still contains adjectives that two people would build differently, rewrite them as variables: highlight width, roughness contrast, texture scale, edge regularity, palette separation.

Check: someone who did not write it can say which test would disprove it.

## Decompose references by cause, not by surface

References show an effect, not how it was made. Annotate each reference in layers: geometry and silhouette; value structure; light direction, size and ratio; interface reflection and roughness; body scattering or transmission; surface pattern at macro, meso and micro scale; edge behaviour; depth and atmosphere; image-wide treatment (grain, halation, print); and the temporal behaviour it implies.

- Separate the transferable relationship from the depicted object and its context. "Warm key, cool fill, tight wet highlights on dark wood" transfers; "a Victorian library" does not.
- Keep a cue only if it serves the intended substance, hierarchy or story. Grain, chromatic aberration and a palette copied without the light and material structure under them make a costume, not a look.
- Verify the decomposition: reproduce the reference's dominant effect with a deliberately simplified asset before adding finish. If the simple version misses, a structural cue is missing.

**Which cues carry identity.** When a look must be recognisable across many assets or a new production, build competing variants that change one layer at a time: structural grammar (proportion, construction), primitive vocabulary (the kinds of shapes), surface motif (pattern, mark) and palette or material. Compare which variants still belong, then repeat the comparison in motion, because a cue that carries identity in a still can vanish when it moves.

**Remembered or described places.** When the look must evoke a real or remembered setting described by a person, gather concrete spatial and sensory details with open questions (what was underfoot, where the light came from, what was worn or repaired), keep supplied facts separate from your additions, and choose the details that can become visible material, light, atmosphere or sound.

**Generated reference.** Image generators can widen exploration, but treat their output as reference, never as a material source by default. Write prompts from concrete subject, object-bound attributes, spatial relations, counts and exact lettering, add a short list of exclusions only for failures you have actually seen, and compare each result against those constraints; give every conditioning image one named role (identity, composition, palette or material) and inspect whether that role transferred without importing unwanted content. Check scale, tiling, provenance and rights, and frame-to-frame consistency before anything generated reaches production.

**Adapting an existing look or carrying it to another medium.** Name the essential relationships of the existing character, world or brand, separate them from inherited weaknesses, and rebuild only the essentials in the new context. When the same relationship moves between media (CG to stop motion, 2D to realtime, film to interface), restate it in terms of perception and rebuild it with the new medium's own affordances and constraints, then test the real process: a cut-paper texture must be cut and photographed, not imitated by a filter, if the production is physical.

## Choose the first test by risk and cost

Pick the cheapest test that can disprove the current highest-impact uncertainty: a neutral-rig still for material identity, a short turntable for highlight behaviour, a moving camera for texture attachment, a delivery encode for fine detail. Choose tests by novelty, coupling and cost of failure; the most spectacular shot is rarely the most informative. Compare structurally different options at matched fidelity, and pivot when the core read fails repeatedly rather than polishing a direction that keeps failing.

## Design a controlled wedge

A wedge holds the scene, camera, light rig, exposure, renderer settings and display transform fixed and brackets one uncertain parameter, to find its useful range and the edge where the look fails. Only then retest interactions with a small pair.

Useful single axes: roughness, coat weight, subsurface radius, highlight threshold, texture scale, displacement amplitude, line weight, edge breakup, paper strength, grain size, exposure. Useful pairs: roughness against coat weight, subsurface radius against body saturation, stroke scale against edge breakup, paper texture against pigment pooling, displacement amplitude against camera distance, exposure against the display transform.

Procedure:

1. Write the question and the held conditions in a spec following `assets/look-wedge.schema.json`: `question`, optional `falsifier`, `mode` `sweep`, `held` naming scene, rig, camera, exposure, display transform and renderer settings, and one axis given as `values`, as `min`/`max`/`steps` (add `scale: log` for roughness, sample counts or sizes, which act multiplicatively), or as `centre`/`step`/`steps_each_side`.
2. Run `scripts/look_wedge.py plan --spec spec.json --output plan.json`. The spec is checked against the schema first, and a mismatch (a sweep with nothing held, an `lhs` without `count`) stops with exit 2 and names the problem. Every cell gets an exact label and an id built from its full parameter record, so a chosen cell can be recreated.
3. Render the cells. Material, light, geometry and camera axes must be rendered in the renderer, with files named from the plan: `{id}.png`, or any parameter with a Python format such as `rough_{roughness:.2f}.png`. Image-domain axes can be applied to one real frame with `look_wedge.py apply --plan plan.json --input frame.png --outdir cells/ --sheet wedge.png [--zoom x,y,w,h] [--bits 16]`. They are the parameters `wb_r`, `wb_g`, `wb_b`, `exposure` (stops), `contrast` and `pivot`, `saturation` (Oklab chroma scale), `cdl_slope`, `cdl_offset`, `cdl_power` and `cdl_saturation`, `tone` (`none`, `clip`, `reinhard`, `aces-fit`, `hable`), and `grain`, `grain_size`, `grain_seed`, `grain_colour`; any of these in `held` (a held `tone`, say) is applied to every cell. The input may be an 8- or 16-bit PNG (declare its transfer with `--encoding`) or a linear `.hdr` or `.npy` render. `apply` refuses any other varied axis rather than faking it on a frame.
4. Lay out externally rendered cells with `look_wedge.py sheet --plan plan.json --frames cells/ --pattern "{id}.png" --output sheet.png [--zoom x,y,w,h]`; a missing cell stops the sheet (or is marked with `--allow-missing`), and cells of different sizes are letterboxed, never rescaled.
5. Measure with `look_wedge.py measure --plan plan.json --frames cells/ --reference ID --limit "clipped_fraction<=0.01" --limit "de2000_vs_reference_p95<=6" --output measure.json`. Each cell gets `exposure_stops`, `median_luminance`, `mean_luminance`, `contrast_stops` (5th to 95th percentile), `clipped_fraction`, `crushed_fraction`, `mean_chroma`, `hue_degrees` and `detail_rms`, plus `de2000_vs_reference_mean` and `_p95` with `--reference`; any of them can be a limit. For a one-axis wedge the report gives the passing values and the edges where a limit starts to fail. Add `--region x,y,w,h` to measure the hero material only.
6. Look at the cells at delivery size and, for anything that can shimmer, crawl or flicker, as moving clips: a static wedge cannot judge a temporally unstable effect. Measure each moving cell with `lookdev_lab.py shimmer`.
7. Choose within the passing range by looking, and record the selected value with the range and the reason for rejecting its neighbours.

Decision rules: select the smallest range that still contains meaningfully different alternatives; extend the bracket until one end fails, otherwise the edge is unknown (`measure` warns `no-failure-edge` when nothing fails); never change light, material and camera in one wedge.

**Make the limit say the question.** A limit that measures the wrong failure finds no edge. In an exposure wedge on a test render under the ACES-fit roll-off, limits on clipping and crushed blacks over the whole frame passed every cell from -1.5 to +1.5 stops. Measured on the hero object alone across -3 to +3 stops, its contrast range fell steadily from 4.9 stops to 0.6 while clipping appeared only at +3: under a roll-off curve the bright failure is lost contrast and highlight separation, not clipping. A `contrast_stops>=4` limit on the object's region found the edge between -1.5 and -0.75. Likewise a roughness wedge from 0.08 to 0.8, measured on a 40 x 30 px region round the shader ball's highlight, stayed within a 95th-percentile CIEDE2000 of 3.1 of its middle cell at every value, although the sheet showed the highlight all but gone at 0.8: a small feature hardly moves a region's percentile. Judge highlight shape on the sheet's enlarged crop (`--zoom`), or measure a region no larger than the highlight.

## Interacting factors

When one choice may change the effect of another (grain strength may matter only at low exposure; edge breakup only at small stroke scale), use a factorial grid of two or three levels per factor (`mode` `grid`). Read main effects by comparing row and column means of the measured or judged result, and interactions by asking whether the difference between levels of one factor changes across levels of the other. Decide the unit of observation before looking (a frame, a shot, a viewer's reading) and keep nuisance variation (random seeds, noise) separate from the factors, or it will masquerade as an interaction. When a grid is too large, `plan` keeps every level of every axis before spreading the rest, and says how many levels survived.

## Searching larger or expensive spaces

| Situation | Approach | Rule |
|---|---|---|
| two or three parameters, cheap renders | full grid (`mode grid`) | keep feasible alternatives with their settings, not only the best |
| wide space, limited budget, no model of the response | random sampling with a stated distribution | regions never sampled are not evidence of anything |
| several continuous parameters, a fixed small budget | Latin hypercube (`mode lhs`, `count`, `seed`) | each range is stratified; keep the design when reading results |
| a large existing set of candidates to review | covering subset (`mode select`, `k`) | reports the largest distance from any candidate to the chosen set |
| parameters nearly independent | change one parameter at a time and revisit | stop on a stated budget or when a full pass changes nothing |
| each render costs minutes and the objective is measurable (match a reference within a CIEDE2000 limit) | surrogate-guided search | fit a model to real render results, pick the next render by expected improvement, mark failed renders infeasible |
| several conflicting objectives | population search with selection | keep diverse candidates; judge feasibility on the real render |

Coordinate, surrogate and population searches are run in the renderer's own scripting or a small driver; keep every evaluated setting and its render. A measured objective chooses only within what the thesis already allows: a lower difference score can still remove an accent or change identity.

**Seeds.** Procedural textures, scatter, volumes and simulations depend on seeds. Treat the seed as a nuisance factor: render the chosen setting with several seeds, compare the spread of the cue that matters (break-up, clumping, edge position), and lock a setting that reads in all of them, or keep the variation deliberately and say so.

## Choosing between candidates

1. Apply hard requirements first: a candidate that fails a non-negotiable requirement (substance misread, brand colour lost after encode, budget exceeded) is out regardless of beauty.
2. Remove only candidates that are no better than another on every relevant criterion and worse on at least one. Keep incomparable candidates for the real trade-off, with each criterion's direction (more or less is better) and how uncertainty is treated.
3. When compensating trade-offs are meaningful, score each criterion with its own value function over a stated range, weight them by swing (how much moving each criterion from its worst to its best credible level matters, compared with the others), and use a weighted sum. Avoid counting one property twice under two names.
4. Vary the weights and the uncertain scores over plausible ranges, and drop one criterion or candidate at a time; report which rankings change and the range actually tested.
5. When two good demands collide (painterly breakup and readable faces; dense detail and calm motion), state the collision exactly, test the assumption behind it, and look for a third construction (separate them in time, in depth or by region) before choosing a priority. If both cannot be met, choose and inspect the consequence instead of averaging.

## Failure signatures

- A thesis made of adjectives, so every candidate "fits".
- Light, material and camera changed together; the wedge teaches nothing.
- Dozens of near-identical cells in the middle of the range and no failure edge.
- A limit that measures a different failure from the one in question (clipping under a roll-off curve, a whole-region score for a small highlight), so every cell passes.
- A static wedge used to approve an effect that shimmers or swims in motion.
- Cells rendered at different sizes or through different display transforms, compared as if alike.
- The chosen cell cannot be recreated because its label is incomplete.
- A reference's grain and palette copied while its light and material structure are missed.

## Completion checks

- [ ] The thesis names perceptions, behaviours, anti-targets and a falsifier.
- [ ] Each wedge answers one written question with named held conditions.
- [ ] The bracket shows a useful range and at least one failure edge, judged at delivery size and in motion where relevant.
- [ ] Interacting factors were tested together, with nuisance variation kept apart.
- [ ] The selection records the chosen value, the range, the rejected neighbours and why.
