# Texture Scale, Wear and Attachment

> **Load when:** setting texture scale and frequency bands; placing wear, damage and imperfection by cause; orienting grain, weave and marks; keeping textures and marks attached through camera moves and deformation; varying procedural or instanced surfaces; or preparing texture sources (scans, cut-outs, keyed samples, upscaled images, alpha-tested cards).

## Contents

Texture scale is material identity; place wear by cause; locate imperfection where it comes from; orient pattern by cause; keep textures and marks attached; vary procedural and instanced surfaces; prepare texture sources; failure signatures; completion checks.

## Texture scale is material identity

Characteristic scales of luminance variation tell the viewer how rough, thick, fine or large a surface is. Grain that is too large makes an object look like a miniature; pores that are too small vanish or alias. Work with three bands, each with an intended relationship to the object's real size and the camera distance:

- **macro:** structural changes visible at whole-object scale (panels, folds, broad stains, silhouette breakup);
- **meso:** weave, grain, cracks, brush groups, pores, clumps, manufacturing marks, visible in medium shots;
- **micro:** fine roughness, fibres, dust, sparkle, visible only near camera.

A credible surface relates all three, not at equal strength. Distance and output resolution decide which bands survive, so build detail where it will be perceived and where it supports hierarchy. Every detail should belong to a parent mass, subdivision, flow or rhythm, or be a deliberate focal counterpoint; move or remove detail that has neither.

**The band ladder.**

1. Render the hero frame at final output size and at each expected viewing distance, converged or cleanly denoised: in a noisy render the micro band is mostly sampling noise, and its strength says nothing about texture.
2. Split it into bands with `scripts/material_cue_lab.py bands --image frame.png --micro 1.5 --macro 8 --outdir bands/ --sheet bands.png`. The split is additive and exact (macro + meso + micro = the frame), and it writes `no-micro`, `no-meso`, `macro-only` and each band made visible. Set `--micro` and `--macro` (Gaussian sigmas in pixels) to the sizes that separate the bands in this shot. Removing a band also removes part of every strong silhouette, so `no-meso` shows a halo around high-contrast shapes; judge it inside the forms, not at their edges.
3. Add `--deliver WIDTHxHEIGHT` (with `--filter`, default lanczos3) to measure how much of each band survives the delivered size: the report gives each band's strength (`band_rms_code`) and `survival` ratio, writes `delivered.png`, and warns `band-lost` when less than half survives. A cue carried in a band that does not survive will not read at delivery. On a 480 x 270 test render split at 1.2 and 6 px, the wood's rings sat in the meso band and the shader ball's sampling noise in the micro band; delivered at half size, macro and meso survived whole and micro only 52%.
4. Toggle the bands in the renderer itself (separate texture layers or parameter groups) and compare. If removing a band changes nothing visible, it is cost without benefit. If it changes perceived size or substance, its scale needs correcting.
5. Check motion, mipmapping and level of detail, depth of field and compression, because fine bands shimmer and alias first.

| Failure | Signature | Correction |
|---|---|---|
| miniature effect | micro detail too large for the object | shrink the feature size, keep its contrast |
| procedural sameness | every asset uses the same frequency | vary scale by family and asset, add authored interruptions |
| shimmer or crawl | high-frequency detail beside the pixel limit | filter textures, move the cue to a coarser band, supersample (see `renderer-sampling-and-supersampling.md`) |
| visible tiling | broad stains repeating at one phase | break the repeat with per-asset anchors and macro variation |

When the coarse tone and fine texture of a source image must be edited separately (lift the tone without flattening grain), split the image into a smooth base and a residual, edit the band intended, and recombine, checking boundaries and texture continuity. Gaussian and Laplacian pyramids do the same over several octaves and reconstruct exactly when the same expansion filter is used; a Haar wavelet split adds orientation (horizontal, vertical, diagonal detail), which helps find directional grain or scan lines before deciding what to suppress.

**Simulation and capture scale.** Texture scale must agree with the physical scale a simulation was calibrated at: a cloth or liquid calibrated as a 2 m object needs weave, droplets and foam sized for 2 m, or the motion and the surface contradict each other.

## Place wear by cause

Do not distribute scratches uniformly. Build a causal map before distressing:

- contact zones and repeated handling (handles, edges, feet, thresholds);
- friction direction;
- exposed versus sheltered regions (sun, rain, dust paths);
- water, dust and oil paths under gravity;
- load paths and articulation landmarks: hinges, fasteners, joints, access panels, where use concentrates (locate them on the model, its rig or a real example before distressing, so wear and material joins follow how the object is built and moves);
- age, maintenance and repair history, and narrative events.

Derive masks from these causes (curvature, cavity, contact, height, direction maps exported from the asset) and apply related but unequal changes across channels: colour, roughness, coating, displacement and accumulation each change by a different amount for the same cause. Physical plausibility is the starting point; narrative priority can override it, and the override is written down. Where a story accumulates damage or dirt over successive shots, keep the state consistent and growing.

Failure signature: grunge everywhere, so every object looks equally old and material separation drops. Verification: another person can infer how the object was used without being told.

## Locate imperfection where it comes from

Perfect geometry, gradients and repeats read as synthetic, but random noise is not a cure. Classify each imperfection and give it the stage that can keep it coherent through time:

| Origin | Examples | Where it lives |
|---|---|---|
| construction | asymmetry, warped planes, uneven seams | geometry |
| application | brush marks, print misregistration, uneven coating | texture or shader |
| use | wear, dents, polish, residue | causal masks |
| medium | paper grain, line boil, pigment pooling | shader or compositing with tracked attachment |
| capture | lens character, exposure, film grain, optical artefacts | compositing or the camera model |

Model irregular forms before adding drawn outlines: perfect edges make handmade linework harder to place.

**Grain as capture imperfection.** Make grain with `scripts/lookdev_builder.py grain`. `--sigma` sets strength as a standard deviation in 8-bit levels around mid grey, `--size` the grain size as a Gaussian sigma in pixels (the report gives the size implied by the measured autocorrelation, so the two can be checked against each other), `--colour` independent grain per channel, `--seed` the starting seed. A single plate needs `--output plate.png`. For a sequence give `--frames N --outdir seq/` and choose its behaviour in time on purpose: `--temporal static` keeps one field (it sticks to the screen and reads as a dirty lens), `fresh` changes every frame (film-like), `boil` repeats a short cycle of seeds (`--boil-cycle`, `--boil-hold`) for a handmade rhythm; the report gives the frame-to-frame correlation of each pair. `--overlay frames/ --outdir out/` adds it to a folder of frames with a mid-tone response (strongest at mid grey, fading to black and white). A plate asked for 10 levels at size 0.7 measured 10.0 levels and an implied size of 0.67 px. Judge grain moving, at delivery size, after the encode: compression turns fine grain into blocks (`scripts/output_proof.py proof`, micro survival).

## Orient pattern by cause

Grain, weave, scratches, brush marks and fibres follow manufacture, growth, flow and deformation. Wood grain runs along the board, scratches along the direction of use, brush marks along the stroke, fibres along the weave. Correct mappings that stretch, slide or rotate against those causes. Topology and mapping must hold up under the actual deformation: inspect edge flow and density in the extreme poses, because texture stretches where the mesh pinches. Where deformation comes from a finite-element or other physical solve, drive wrinkle and stretch maps from its strain so the texture changes with the material, not against it.

## Keep textures and marks attached

Screen-scale marks (paper, grain, brush texture) give a graphic look, but a fixed screen-space texture makes animation slide behind it like a shower door. Object or UV space tracks geometry but lets the mark size change with distance. Choose the space by the behaviour required:

| Space | Holds | Risk |
|---|---|---|
| object or UV | attachment to the surface | marks grow and shrink with distance |
| triplanar in object space | attachment without UVs, even scale over the form | ghosted blend zones where a surface faces between two projection axes |
| world, including world triplanar | position in the set | marks swim on moving or deforming objects |
| fixed screen | constant mark size | shower-door sliding |
| anchored screen space | screen-scale marks that follow the surface | ghosting, sliding or breakup when anchors are too sparse |
| hand-drawn per frame | authored life | labour, intended boil |

**Anchored screen-space texture.** Pick stable points on the rigid or deforming surface at several densities, project camera-facing texture instances from them, keep their screen scale as distance changes, and blend between anchor densities so the texture neither swims nor pops. Visualise anchor density and ghosting. Test with loops of camera translation, rotation and focal change, object deformation and fast motion, the reveal of occluded geometry, and moving-then-stopping: the texture should feel attached in motion and medium-like at rest.

**Measuring attachment.** Pick a patch that lies wholly on the moving surface in every frame and run `scripts/lookdev_lab.py shimmer --frames move/ --align --region x,y,w,h`. The alignment reports how the patch's texture moved (`median_step_shift_px`, `cumulative_shift_px`). An attached texture moves with the surface. With the camera still, a texture pinned to the screen or to the world reports a shift near zero while the form visibly turns, and what fine change remains reverses direction most of the time, because it is only noise; with a moving camera, a world-pinned texture moves with the set rather than with the object, so compare the patch's shift with the object's own motion. On a turning torus the wood pinned to the object moved 3 to 5 px per frame with a reversal rate of 0.23; the same wood pinned to the screen moved 0.01 to 0.04 px with a reversal rate of 0.96 to 0.98. When the texture travels further than the patch is wide over the run, too few pixels stay in common: the tool then reports `content-left-region` with the shifts it found, which still answers the attachment question; use a larger patch or fewer frames to measure the instability as well. For a camera pan, align the whole frame (`--align` without a region, or a large region) so what remains is texture behaviour rather than the pan.

## Vary procedural and instanced surfaces

- Vary procedural surfaces over several spatial scales with stable per-asset anchors (seed or offset tied to the asset, not to its position in the scene) and authored interruptions, then inspect repetition at environment scale, where shared seeds, phases and frequencies show.
- Distribute scattered detail (debris, leaves, moss) with authored density masks, exclusions, clusters, scale and orientation ranges and contact rules, with local overrides for the focal area. Compare a sparse version and a hand-placed hero area; uniform scatter competes with the subject.
- Instances share geometry but each needs a stable identity and the attributes that vary its look (tint, wear amount, seed). Make an instance unique only when a local edit cannot stay an attribute.
- Know each attribute's domain (point, face, corner, instance) and how it transfers when topology changes; keep identity attributes (IDs, seeds) exact and let only smooth values interpolate, or a wear mask will smear or jump when the mesh is edited.
- Trim sheets reuse strips of detail across compatible geometry; check that their scale matches the object and that joins and terminations are hidden.

## Prepare texture sources

- **Cut-outs from photographs.** Recover a mask from a background that differs by brightness or colour with a soft threshold over a selected region, then inspect fine and translucent edges over contrasting backgrounds. For hair, foliage and fabric fringes, use a trimap (definite foreground, definite background, uncertain band) and matte the uncertain band for fractional coverage, then check spill, holes and fine strands. Prefer an existing alpha or vector source when there is one.
- **Keyed samples.** Remove background spill from keyed material samples while protecting genuinely similar colours; check the result over alternative backgrounds.
- **Periodic contamination.** Scanned prints and screens carry halftone or moire patterns. Look at the Fourier power spectrum: isolated off-centre peaks are the pattern. Remove only those components with a tapered notch, then compare the image so real structure is not removed.
- **Alpha-tested cards.** Colour stored under transparent texels is drawn into the edge by mipmapping and filtering. Extend plausible foreground colour into the transparent area by the filter's footprint (several pixels, more for distant mip levels), keeping alpha unchanged; extending colour is not dilating alpha. Check the moving edge at distance after filtering.
- **Upscaled textures.** Learned upscalers invent detail. Use them only when the invented detail suits the material: state the scale factor, choose a model whose training degradation matches the source (compression, blur, noise), process large images in overlapping tiles, and check scale against the object, tiling seams, consistency between adjacent frames or tiles, and identity. Diffusion-based upscalers add more invented detail as their conditioning weakens: set the reconstruction strength deliberately and compare neighbouring frames, because each run invents differently. Never send faces or identity-critical patterns through a face or generic prior without comparing geometry, expression and marks with the source.

## Failure signatures

- Detail at one frequency on every asset.
- Wear with no cause, or the same wear on everything.
- Texture swimming behind animation, or marks popping as the camera moves.
- Grain chosen without deciding whether it is static, fresh or boiling.
- Fine bands carrying identity that do not survive the delivered size.
- Dark or coloured fringes around alpha-tested cards at distance.

## Completion checks

- [ ] Each band has a purpose, survives the delivered size where it carries identity, and was toggled to prove its value.
- [ ] Wear, damage and imperfection each have a stated cause and stage.
- [ ] Pattern direction follows manufacture, growth or deformation, and holds in extreme poses.
- [ ] Attachment was tested with camera moves, deformation, reveals and stops.
- [ ] Procedural and instanced variation was inspected at environment scale.
- [ ] Texture sources were cleaned without destroying real structure, and alpha edges carry extended colour.
