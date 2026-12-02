# Detail Hierarchy

> **Load when:** detail must be allocated by focal role, scale, motion and expected visibility; a frame or asset feels generic, empty, noisy or equally busy everywhere; detail has to survive blur, compression or small size; or modules, scatter and material scale are being set.

## Contents
- Build detail in three passes
- Every detail needs a parent
- Map where the detail is
- Tiers and the cost of detail
- Detail in motion and at distance
- Reduce what competes
- Modules, scatter and procedural variation
- Material scale and cues
- Marks and ornament
- Failure signatures
- Completion checks

## Build detail in three passes

When a frame or asset feels generic, either too flat or decorated without order, build it in three separate passes and compare each at final size:

- **Pass A:** primary masses and value groups only.
- **Pass B:** construction: modules, openings, joints, secondary silhouettes, circulation, layout groups.
- **Pass C:** selected surface or prop accents.

Each pass must add a **different kind** of information, not merely more marks. The signature of a missing construction layer is a pass B almost identical to pass A while pass C changes a great deal; the object is a primary silhouette covered in finish. Painterly or improvised work can interleave the passes, but the distinction should stay reviewable. Ask reviewers to describe how the object or place is built before they see the accent pass.

To find the **meso structure**, strip colour and fine texture and trace only the secondary divisions that explain assembly: bays, floors, entrances, supports and circulation for architecture; the torso-to-pelvis relation, costume blocks, hair masses and joint landmarks for a character; grid zones, type blocks, dividers and repeated modules for graphics. If few meaningful lines remain, add the missing construction before restoring finish.

`scripts/detail_density_grid.py passes pass_a.png pass_b.png pass_c.png --sheet passes.png` measures each pass in three spatial bands (macro, meso, micro, set relative to the short side) and the information each pass **adds** in each band. It warns when a pass changes almost nothing, when the construction pass barely differs from the mass pass while the accent pass changes a lot (`missing-meso-layer`), and when the first and last passes add the same band profile.

## Every detail needs a parent

Make each detail inherit a specific parent mass, subdivision, flow or rhythm, or justify it as a deliberate counterpoint to the focus. A window inherits the façade's subdivision, a scale inherits the body's flow, a button inherits the prop's rhythm. Remove or reposition details that have neither a parent nor a purpose: they fragment the form and accumulate noise, and they are the first things to swim, alias or flicker as the object moves, deforms or changes scale.

## Map where the detail is

A density map is a greyscale overlay where white is high local information and black is rest, built from edge density, contrast variety, object count and semantic variety, not only texture. It should show one or a few intended peaks, supporting gradients and **protected low-competition areas**. A four-map set explains an expensive image that still reads badly: edge map, semantic map (distinct objects or symbols), motion map (moving regions) and labour map (production investment). Misalignment between them is the finding.

`scripts/detail_density_grid.py map IMAGE --grid 8x6 --focal REGION --output heat.png --overlay` computes band energy, local contrast and colour variety and combines them (weights adjustable with `--weights`), then reports density by grid cell, the strongest peaks, the bottom quartile of quiet cells and the variation across the grid. It warns when density is nearly equal everywhere, when the densest cell lies outside the focal region (and lists competing peaks), and, with `--prev PREVIOUS.png`, when cells are both fast-moving and fine-grained. With `--importance mask.png` (white where importance is high) it reports the rank correlation between density and intended importance and lists busy, low-importance cells: the redundant clusters to suppress. The map is a diagnostic overlay, not a measure of richness or salience. Regions are in the pixels of the file you pass in.

## Tiers and the cost of detail

Assign each asset or region a **tier** from narrative use, screen-space exposure, duration, reuse and camera proximity, and set a quality bar per tier. A hero is not "maximum everything"; it is bespoke decisions where the audience can perceive them and the story gains. Background tiers keep silhouette, scale, palette and motion function and simplify the internal structure nobody sees. For each expensive task, state the viewer-facing benefit ("this improves recognition", "this is a story clue in a three-second close-up"); if no final-size comparison shows it, lower the tier. That is not an argument for minimalism, it is an argument for visible value.

`scripts/detail_density_grid.py regions SPEC.json` tallies authored detail counts per region (`{"regions":[{"id","area","detail_count","priority"}]}`): detail per area and per unit of priority, ranked, with a warning when the densest region is not the highest-priority one. It rejects zero priority and negative counts. It is bookkeeping for planning, not a measurement of an image.

## Detail in motion and at distance

- **Motion.** Fine detail disappears or aliases under motion blur, scaling, compression and small size. Reduce or stabilise detail in fast-moving regions, and keep important cues in lower-frequency structure.
- **Time.** Density can change over time: introduce information in stages, hold a quiet beat before a dense reveal, or use camera movement to expose detail in sequence. Build a sequence contact sheet and mark each shot's macro complexity, focal count, edge density and micro concentration; stage crescendos and pauses, and give the viewer perceptual rest. `scripts/contact_sheet.py profile` charts detail, contrast, colour and change per frame and warns when every frame is a climax.
- **Final-size sweep.** Preview at the large working view, the delivery size, a likely reduced view and a worst-case compressed view, toggling fine texture, line, sharpening and grain. Note which cues vanish, merge or flicker. A cue that disappears may belong at a coarser scale; one that turns noisy may need lower contrast or a simpler rhythm. `scripts/styleframe_stress.py raster` runs reduction, blur, travel, compression and sharpening and reports each region's failure edge.
- **Screen-space swimming.** Fine texture that crawls usually exceeds the sampling rate; lower its frequency or contrast, filter it, or simplify it, and judge it in a camera move at delivery resolution. Do not sharpen everything to recover a lost hierarchy.

## Reduce what competes

Reduce competing background information by value grouping, atmospheric perspective, simpler edge structure, lower texture contrast, controlled blur or painterly filtering. A global filter can flatten depth or read as a post-process layer, so reduce by depth and importance. Simplify according to focal role, depth and behaviour while keeping the form and material cues that make the reduction convincing; removing detail indiscriminately gives flat, cheap-looking results. Inspect the distribution of high-frequency edges against intended importance and suppress redundant clusters (`map --importance`). Where lighting or transparency would erase critical structure, add targeted line or contour support, camera-aware, with artist control over visibility and density.

Separate the complexity the viewer needs to understand the content from complexity imposed by its presentation. Reduce the second without removing meaningful structure, and test comprehension after regrouping, reordering or removing competing signals; a plainer layout can be easier to read at the same information content.

## Modules, scatter and procedural variation

- **Modules.** Build a small vocabulary of interoperable parts with meaningful size, orientation, curvature and function variants, including corners and transition pieces. Reuse the structure, vary the context and sequence, and reserve unique pieces for emphasis. Obvious reuse comes from an identical module sequence, orientation and wear; vary transition pieces and add a few unique anchors.
- **Scatter.** Expose density masks, exclusion zones, clustering, scale and orientation ranges, contact and environmental response, and explicit local overrides. Compare against a deliberately simplified distribution and against a hand-placed hero area. Failure signatures: homogeneous spacing, objects on paths or through focal silhouettes, one scale distribution everywhere, random objects with no ecological or narrative relation.
- **Procedural detail.** Seed and bound noise and variation when reproducibility matters, and coordinate texture scale with object or world space. Equal detail everywhere makes every region compete.

## Material scale and cues

Describe each material at three scales: macro deformation, meso construction and micro surface. Remove colour and specular response temporarily: form and structural texture should still imply a plausible scale, and the micro layer must not describe the wrong physical scale.

- **Build from the base.** Build appearance from geometry and the dominant optical response, then meso and micro structure, causal wear and shot controls, and check identity with the detail disabled. Texture density cannot repair an incorrect base.
- **Families.** Group materials by shared optical response and controls, then define scale, wear, role and lighting variants, so you avoid both one-off drift and overbroad presets. Combine captured product surface information with procedural controls and test material and camera range across shots: fidelity to a real product against reusable variation. Let the captured data win where the viewer must recognise a real product (its finish, label and wear as sold), and the procedural controls win where the material repeats across many assets or shots and must vary.
- **Surface history.** Derive wear masks from contact, handling, friction, exposure, flow and maintenance, and apply related but unequal changes across surface channels. Uniform grunge has no cause and reads as a filter.
- **Reflection.** Distribute clear, broad, interrupted and suppressed reflections across the scene by substance and focal role, then compare under shared lighting. A scene that looks uniformly plastic or uniformly distressed needs more variety in the useful response, not more of the same.
- **Neighbours.** Compare neighbouring materials across value, hue, roughness, edges and texture and adjust the channel that conflicts, to strengthen a required distinction or to integrate a subject while keeping focus.
- **Cue removal.** Remove material cues one at a time and ask viewers to identify substance and scale on the target geometry; use equal-value greyscale variants to expose dependence on colour; restore the smallest effective cue combination under the intended light and motion. Material shader development, look locking and render proofing belong to a look-development workflow; this reference decides how much material detail the hierarchy can afford.

## Marks and ornament

- **Inked shade.** Build shade from deliberate solid dark masses into tapered line groups, varying stroke width, spacing, length and direction to suggest the turning form and material. Reserve irregular mark clusters for purposeful texture, and inspect both the final-size tonal gradient and the frame-to-frame attachment of the marks.
- **A decorative field with a job.** Build a repeating field with controlled secondary clues that reveal an underlying contradiction across the opening, progression and ending, so the ornament does narrative work.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Everything feels equally important | uniform contrast, edge density, motion | quiet support, strengthen one cue |
| Scene feels empty despite texture | missing meso construction | add structural divisions, circulation, functional props |
| Hero asset does not read | weak separation, active support | repair value and mass before detail |
| Identity exists only in tiny texture | cue at micro scale | move it to meso or macro structure |
| Fine texture flickers or crawls | frequencies exceed sampling | lower frequency or contrast, filter |
| High cost, low visible gain | hero treatment on low-significance assets | re-tier and set final-size quality bars |
| Reuse is obvious | identical module sequence and wear | vary transitions and add unique anchors |
| Polished frame still generic | borrowed motifs, no causal detail | trace each detail to its parent |

## Completion checks

- [ ] A construction layer exists between the masses and the accents, and each pass adds a new kind of information.
- [ ] Every detail has a parent or a justified counterpoint role.
- [ ] Density peaks sit on the intended focus and quiet areas are protected.
- [ ] Important cues survive the final-size sweep and the motion conditions.
- [ ] Tiers, modules, scatter and material scale follow rules with exceptions and hero overrides.
