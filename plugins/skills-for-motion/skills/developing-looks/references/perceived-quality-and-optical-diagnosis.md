# Perceived Quality and Optical Diagnosis

> **Load when:** a technically correct render still looks weak, cheap, noisy, brittle, soft or "too CG"; deciding the order to investigate a failing look; allocating detail and contrast to the focus; simplifying by role and distance; deciding whether to re-render or restore a soft image; turning review notes into variables; or choosing image-comparison measures.

## Contents

Name the visible symptom first; inspect in causal order; spend detail and contrast where the eye should go; simplify by role, depth and behaviour; soft images, re-render or restore; turn notes into variables; image-comparison measures; failure signatures; completion checks.

## Name the visible symptom first

Before changing a setting, say what is wrong in the picture: softness, aliasing, noise, banding, compression blocks, temporal shimmer, edge halo, flat form, weak contrast, texture swim, material ambiguity, or a part that obeys a different image logic. Then trace it to geometry, material, light, sampling, compositing or display.

`scripts/quality_diagnosis.py symptoms --image frame.png [--region x,y,w,h] [--encoding srgb] --output symptoms.json` measures what can be measured: noise (in 8-bit levels), banding (the longest plateaus of identical levels in smooth gradients, per channel, and whether dither is present), clipping and crushed blacks, the median width of strong edges in pixels, ringing candidates, and the share of energy at the finest frequencies the pixels can hold (an aliasing and noise pointer). Each finding carries a `next` hint naming where to look. The numbers locate causes; they do not grade beauty. Their warning levels are starting points: noise above 2 levels, banding plateaus of 8 px or more without dither, more than 1% clipped or 5% crushed, strong edges wider than 3 px, more than 5% of the energy near the pixel limit. On the same test frame rendered at 4 and 256 samples, noise fell from 7.3 to 4.2 levels and the near-limit share from 11% to 4.4%: on renders that share is mostly a noise pointer, and it drops as the render converges.

Ringing is the one symptom a single frame cannot prove. The tool profiles only isolated steps (plateaus at least 8 levels apart, each flat to within a quarter of the step), counts an overshoot only when it reaches 2 levels or three times the frame's noise, whichever is larger, and reports a `ringing-candidate` only when at least half of those steps overshoot and the 95th percentile reaches 4 levels (or the count floor, if higher). The noisy 4- and 256-sample renders above were not flagged: noise lifted only 30% and 21% of their isolated steps past the floor. A real rim light or a highlight beside an edge looks the same, so confirm against a version without the suspect process, measured at the same edge positions so scene content cancels: `scripts/supersample_proof.py downsample` reports the overshoot each kernel adds over the box result (`added_overshoot_vs_box`), and `scripts/output_proof.py proof` reports what a delivery chain adds over the master resized to the same size without it (`ringing_added_vs_reference`). On a clean 480x270 test render, overshoot measured without a reference read 33 to 39 levels for every filter, the box filter included; measured against the box result, lanczos3 added 11 levels at the 95th percentile, mitchell 2 and triangle under 1, and a delivery chain that sharpened before a VP9 encode added 30. Measure the edge budget on a converged frame too: render noise counts as detail, and the tool warns when noise exceeds 2 levels.

| Symptom | First test | Why first | Defer |
|---|---|---|---|
| material identity unclear | greyscale value and roughness under broad and hard light | removes colour and flattering light | grunge, decals, micro detail |
| surface looks miniature | texture and bevel scale against a known-size object | scale cues dominate perceived size | grading |
| good in one shot only | neutral plus two contrasting environments on the target | exposes overfitting | more beauty polish |
| stylised texture swims | camera and deformation test with anchors visible | stills cannot show mapping in time | more texture variation |
| character looks pasted on | value, edge, atmosphere and shadow integration | usually a cross-department problem | isolated skin tweaks |
| "too CG" | name the cue: perfect edges, uniform detail, smooth gradients, regular highlights | turns a vague note into variables | noise overlays |
| colours differ between applications | raw values and the transform chain | stops compensating in content | creative grade changes |

## Inspect in causal order

When a look fails, inspect in this order and fix the earliest responsible layer, then retest everything downstream of it:

1. intent and narrative target;
2. geometry, silhouette and physical scale;
3. value structure and material-family separation;
4. lighting and exposure;
5. dominant roughness and reflection response;
6. texture frequency and mapping;
7. the colour-management chain;
8. stylisation tracking and compositing;
9. micro detail and polish.

**Structural failures** (wrong silhouette, material family, scale, value hierarchy, light-response model, temporal mapping or colour pipeline) survive the removal of micro detail and need upstream correction. **Finish failures** (local masks, subtle breakup, small seams, grain balance, minor colour, edge cleanup) come after structure passes. Calling a structural failure "not polished enough" adds detail that makes the wrong structure harder to change. Mesh defects cause their own shading failures: faceted or banded highlights, black patches and seams can come from flipped normals, duplicate or degenerate faces, non-manifold edges or deformation fold-overs; inspect connectivity and repair only defects that affect the surface or the shading.

## Spend detail and contrast where the eye should go

Look development changes what the viewer notices by allocating contrast, reflectance, texture and detail. Identify the focal subject; give it the strongest local contrast and material articulation; reduce competing reflection, texture and colour contrast elsewhere; keep exceptional material behaviour for exceptional beats; test at final viewing time and size.

| Level | Function | Treatment |
|---|---|---|
| primary | carries story or emotion | controlled high-value cues, deliberate highlights, readable texture scale |
| secondary | supports subject and setting | clear family identity, lower frequency and contrast |
| tertiary | establishes the world | broad masses, simplified response, clustered variation |
| atmospheric | depth and mood | reduced contrast, integrated haze, little detail |

This is differential allocation, not a rule that heroes are glossy: in a noisy world, matte silence can mark the hero.

**Measure the budget.** `scripts/quality_diagnosis.py edge-budget --image frame.png --focus x,y,w,h --overlay budget.png` computes edge and fine-detail energy (Sobel gradient of lightness plus high-pass detail), the focus's share of it against its share of the area, and the outside blocks as busy as the focus. A 3x3 Sobel pair gives each pixel's gradient magnitude and orientation at the finest scale; blur the frame first to read edges at a coarser scale, and use the orientation when a texture's direction (grain, scan lines, hatching) is the question. When high-frequency edges cluster where nothing important is, suppress the redundant clusters.

**Squint.** Blur the frame (or squint) to suppress high spatial frequencies and see the dominant masses before adjusting small detail; choose the blur scale by the size of the detail that must disappear. `scripts/material_cue_lab.py views --image frame.png --sheet views.png [--squint 0.01] [--groups 5]` writes `squint` (a blur whose sigma is a fraction of the longer side) and `value-groups-5` views.

**Whole-frame coherence test.** Blur heavily and inspect value and colour grouping; convert to greyscale and inspect focal separation; inspect reflection-only and roughness views; inspect edge density and texture frequency; compare with the visual target; view through the output transform and display; find any asset that obeys a different image logic.

## Simplify by role, depth and behaviour

Reduce detail according to focal role, depth and how the object moves, while keeping the form and material cues that make the reduction convincing (silhouette, the dominant material cue, the construction that explains the mass). For a detail that is lost at distance, choose removal, close-up-only use or selective enlargement; enlarging everything destroys hierarchy. Compare three versions of the design: primary masses only, with construction (assembly, openings, joints), and with fine accents. If removing fine texture leaves an unexplained mass, add meaningful intermediate divisions before restoring finish. Painterly simplification looks cheap when detail is removed without designed shapes and strokes: concentrate craft in strokes, edges and focal zones.

## Soft images: re-render or restore

In look development, softness is fixed at its source: focus, motion blur, the reconstruction or downsampling filter, texture filtering or sampling. Restoration is for captured references and plates that cannot be re-rendered, and only when the blur model is credible:

- **inverse filtering** divides out a known blur; it amplifies noise wherever the blur suppressed a frequency, so those frequencies must be excluded;
- **Wiener restoration** balances inversion against the estimated signal-to-noise ratio instead of amplifying every weak frequency;
- **regularised least squares** solves for the image with an explicit blur model and a smoothness penalty, tuned against residuals and lost detail;
- **Richardson-Lucy** iterates towards the image under a point-spread model and needs a stopping rule, because late iterations amplify noise and ring.

Compare restored and source images on the detail that matters and stop when the correction destroys it. Never restore a weak render to fake detail it never had. Output sharpening is a delivery decision (`look-lock-display-proof-and-handoff.md`).

## Turn notes into variables

Translate subjective notes ("more premium", "less CG", "richer") into variables: highlight width, roughness contrast, texture scale, edge regularity, palette separation, light ratio. Describe what the image communicates now, keep what works, isolate the most consequential discrepancy, and write a bounded correction with the test that will show whether it worked. Separate factual defects, contract violations, perceptual observations and taste; a taste disagreement must not masquerade as a defect.

Make the smallest edit that answers the note: one region, layer, parameter, light or rule, chosen so surrounding decisions survive. Compare the actual result, and propagate the change only where visual or temporal dependencies require it.

**Review rubric.** Score intent, material identity, scale, hierarchy, lighting robustness, temporal stability, colour consistency, production usability, cost, portability, exception control and delivery robustness, each with an evidence note. Do not average away a critical failure.

**Questions to ask a look.** What breaks when the hero light is removed? Which cue makes the material read, and can it be shown? Is imperfection being added because the story needs it or because "too CG" was never defined? Does the texture imply the right size at delivery resolution? Is a shot fix compensating for an asset failure? Does the look survive deformation, reveals and a fast camera?

## Image-comparison measures

- **CIEDE2000 maps** on registered frames (`scripts/look_lock.py regress`) show where and how much an image changed; band strength (`material_cue_lab.py bands`) shows what kind of detail changed.
- **Learned perceptual distances** (LPIPS, DISTS) weight differences by learned features and can rank compression or denoising variants against a registered reference; they need their model weights and input normalisation, and are not part of this Skill's tools. When one is available, keep its disagreements with local detail and identity visible; it is never a quality verdict on its own.
- A full-reference measure needs a registered, compatible reference: same size, transform and alignment. Do not average incompatible scores into one number.

## Failure signatures

- Every issue fixed by more samples or more resolution.
- Only stills reviewed for a moving look.
- Detail budget spent uniformly instead of on the focus.
- Compression blocks mistaken for render noise, or the reverse.
- Restoration used to manufacture detail in a weak render.
- Notes applied literally ("more contrast everywhere") instead of as variables.

## Completion checks

- [ ] The visible symptom was named and measured before repair.
- [ ] The earliest responsible layer was fixed and downstream layers retested.
- [ ] Edge and detail energy concentrate on the focus at delivery size.
- [ ] Simplification kept the cues that make it convincing.
- [ ] Notes became variables with a bounded correction and a retest.
- [ ] Temporal stability and the target delivery are part of the quality review.
