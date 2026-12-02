# Material Response and Families

> **Load when:** building or diagnosing how a surface reads as a substance: layered response, material families, roughness and highlight behaviour, target geometry versus a shader ball, cue removal tests, neighbouring materials, groom, material joins, captured or reconstructed surfaces, physical test units, interface surfaces, or the appearance of simulated matter.

## Contents

Material appearance is relational; build from a layered model; build broad to fine; diagnose roughness first; pair a shader ball with the target geometry; remove cues to find the ones that matter; design families; reflections and highlights across the scene; neighbouring materials; isolate channels to find a fault; animated material parameters; material joins; groom and fibre; captured, fitted and reconstructed surfaces; physical and mixed-media materials; interface surfaces; simulated matter; failure signatures; completion checks.

## Material appearance is relational

A viewer infers hardness, wetness, roughness and weight from image cues produced by geometry, illumination, viewpoint, surface response and movement together. The same shader reads differently on a sphere and on a folded cloth, under a softbox and under a hard sun, still and moving. So every material decision is tested on three classes of variation at once:

- **geometry:** the real target shape, convex and concave zones, thin parts, folds, silhouettes;
- **illumination:** a broad soft source, a small hard grazing source, a reflection-rich environment, a low-key stress light (see `light-colour-and-atmosphere.md` for the rigs);
- **view and output:** camera distance, exposure, the display transform, motion and the delivered encode.

A material that works only in its author's favourite environment light is overfitted, not approved. Judge the subject and its environment under shared conditions: a character lit by a different rig from the set will look pasted on however good each is alone. A single rig, or the shader ball alone, is enough only to compare versions of one material with each other, or for a shot whose light is locked; approval still happens under the shared conditions.

## Build from a layered model

Ask which physical or designed layers produce the intended image instead of stacking nodes until a beauty render looks right. Separate:

1. **body:** the dominant bulk material and its colour (metal or dielectric, diffuse, subsurface, translucent);
2. **interface:** the primary reflection, its roughness and Fresnel behaviour;
3. **coating:** varnish, oil, moisture, laminate or clear coat over the body;
4. **fibre or particulate layer:** fuzz, nap, dust, hair;
5. **structure:** macro form, displacement, seams, pores, damage;
6. **history:** wear, contamination, handling, weather (see `texture-scale-wear-and-attachment.md`).

When a cue is wrong, isolate the layer responsible. If plastic reads as wax, test subsurface amount and radius, roughness shape, highlight scale, body colour and the light in turn, rather than adding grunge. Transmission, subsurface, emission and anisotropy need their own channels; do not force them through roughness. Give each its own map and judge it in its own diagnostic view (isolate channels, below) under moving light: anisotropy by the stretch of the highlight along the grain as the object turns, emission by its level against the lit surfaces at the target exposure, transmission and subsurface by backlight through thin and thick parts.

**Plausible values as guardrails.** Physically plausible parameters give stable behaviour under changing light. Check for near-black or near-white albedo, metallic values with dielectric colours, and implausible metal and roughness combinations, using the renderer's validation overlay where one exists. Correct an accidental value; keep an intentional stylised one but make it predictable across lights. Beauty lighting can hide an implausible value that a hard light exposes.

## Build broad to fine

1. **Structure:** correct silhouette, thickness, bevels, seam placement and displacement scale.
2. **Dominant response:** body colour, metal or dielectric class, broad roughness, transmission or subsurface.
3. **Meso variation:** grain, weave, clumping, paint application, manufacturing pattern.
4. **Micro response:** fine roughness, fibres, breakup, only where it will be seen.
5. **History:** wear where handling, weather, friction, gravity and maintenance justify it.
6. **Shot support:** masks and controls lighting and compositing will need.

Review each pass at thumbnail and close-up scale. The identity must survive with micro detail removed: write the frame through `scripts/material_cue_lab.py bands --image frame.png --micro 1.5 --macro 8 --outdir bands/` and look at `no-micro.png`. If the substance disappears without micro detail, the base is wrong and texture density was masking it: go back to the dominant response (step 2) and correct class, body colour or broad roughness until the substance reads in `no-micro.png`, then restore meso and micro detail. For a background asset never seen close, stop after the dominant response and meso variation.

**Form before material.** Before changing a material, check the form in a neutral clay pass under broad and grazing light. Flat-coloured turning planes rotated under a grazing light separate arbitrary bumps from missing structural turns; fix the planes, not the shader. Reflection-based checks (a highlight sweep across the surface, stripe or zebra reflections) expose unintended flat spots before a bend and breaks in curvature continuity; redistribute the controlling geometry instead of patching the highlight, and keep deliberately sharp, lower-continuity corners where the design needs them.

## Diagnose roughness first

Roughness usually carries more identity than colour. Neutralise base colour and inspect: highlight width and falloff, reflection clarity and distortion, variation frequency, coat versus base separation, grazing response, and behaviour on convex, concave and flat zones, under both broad and hard light. Use `scripts/material_cue_lab.py views --image frame.png --outdir views/ --sheet views.png`: the `luminance` and `value-groups-5` views remove colour (`--groups N` sets the number of lightness steps), `colour-at-equal-lightness` shows what colour alone contributes, and the report warns `colour-carries-structure` when hue and chroma edges outweigh lightness edges.

| Symptom | Likely cause | First test | Correction |
|---|---|---|---|
| everything reads as plastic | similar roughness lobes, a coat everywhere, flattering light | reflection-only and roughness views, coat versus base | widen roughness differences between families, remove the coat where it has no cause |
| metal reads as painted plastic | dielectric reflectance, roughness too broad, nothing to reflect | rotate under a reflection-rich environment, check metallic and base colour | correct the class and reflectance; give it a meaningful environment |
| cloth reads as rubber | no fibre or fuzz layer, wrong highlight scale, smooth normals | close-up grazing light | add fibre response, weave scale, directional roughness |
| skin reads as wax | too much or wrong subsurface, broad specular, weak pore scale | diffuse, specular and subsurface passes | reduce radius or weight, separate an oily coat, correct micro structure |
| asset looks miniature | texture, bevel or damage too large; shallow depth of field | known-size comparison, frequency ladder | rescale the cue, not the object |
| good only in the beauty light | overfitted roughness and colour | neutral, hard and environment rigs on the target | rebuild the dominant response |

Wedge roughness when the class is right but the read is not: `look_wedge.py` sweep on roughness (log spacing), rendered on the target geometry under the hard rig.

## Pair a shader ball with the target geometry

Standard diagnostic shapes make versions comparable; target geometry decides approval, because shape changes how a material is discriminated. Always render both under identical shader, rig, camera distance class and exposure, and lay them out side by side: a `grid` plan with axes `object` (`["ball", "target"]`) and `rig`, rendered as `{object}_{rig}.png` and laid out with `look_wedge.py sheet --pattern "{object}_{rig}.png"`, puts objects in rows and rigs in columns. Use the shader ball to compare versions; use the target for sign-off. Any difference must be explained by geometry (thin parts, concavities, silhouette, bevels), not by an accidental setup change. Include actual planes, curves, bevels, cavities and silhouette edges in a swatch, not only a sphere.

## Remove cues to find the ones that matter

1. List the cues the material uses: base colour variation, roughness pattern, highlight shape, normal detail, displacement, edge wear, transmission.
2. Remove one at a time on the target geometry under the intended light and motion.
3. Ask viewers who have not seen the labels to name the substance and its size, and note confusions; crop to the material so context does not answer for it. Without fresh viewers, judge the cropped variants in shuffled order on one contact sheet (`look_wedge.py sheet`, a plan whose axis is the removed cue), and confirm with one fresh viewer before approval. A substance or size named wrongly once a cue is removed is the failure signature: that cue carries the identity.
4. Make an equal-value greyscale variant to expose dependence on colour (`material_cue_lab.py views`, `luminance`).
5. Restore the smallest set of cues that keeps the substance and scale readable. That minimum set is what a stylised version, a background tier or a cheaper representation must keep.

## Design families, not one-off shaders

Group materials by shared optical response and controls, not by real-world noun: painted wood, raw wood, oxidised metal, polished metal, woven cloth, skin, stone, paper, an emissive magical material. For each family write: dominant optical model, base colour range, roughness profile and variation scale, coat, fuzz or subsurface behaviour, macro, meso and micro detail, wear logic and contamination sources, expected light response, hero and background variants, and known exceptions. Two assets share a family when their dominant response and controls are shared.

Too broad a family looks generic; too narrow prevents reuse. Verify by rendering representative members together under neutral and sequence lighting: they must differentiate without breaking the world. Vary age, wear, scale and finish within a family while keeping its core cue set; changing a seed alone does not make useful variety. Related families for different parts of a world (maintained and repaired, human and machine) are dialects: share some cues and differ deliberately in others.

## Reflections and highlights across the scene

**Distribution.** Decide where reflections are clear, broad, broken or absent according to substance and focal role, and compare the whole scene under shared lighting. A uniformly glossy or uniformly distressed scene loses hierarchy; correct it by changing the differences in response, not the global level.

**Stylised highlights.** Design a stylised highlight's shape, colour, threshold, breakup and motion: choose what to keep, simplify, paint or suppress while its position still follows the form and the light. A highlight that slides independently of the form reads as a sticker; test it with a rotating light and a turntable.

## Neighbouring materials

Isolated swatches cannot show scene-level confusion. Compare adjacent materials across value, hue, roughness, edges and texture, then change the channel that conflicts: strengthen a needed distinction, or integrate a subject with shared grain, edge or light cues while keeping a focal contrast. Measure with `material_cue_lab.py regions --image frame.png --region wood=x,y,w,h --region metal=x,y,w,h [--mask cloth=mask.png]`: for each pair it names the channels that carry the difference (lightness, chroma, hue, texture, edges, highlights) and warns `colour-only` when two materials differ by colour alone (they will merge in greyscale, low light and some colour-vision types) or `indistinct` when they differ in nothing measured. Its starting thresholds (8 L* of lightness, 0.03 Oklab chroma, 20 degrees of hue, a 1.5 ratio of texture or edge density, 5% of highlight pixels) are printed in the report; they prompt a look, not a verdict. On a test frame the shader ball and the wooden torus differed in lightness, chroma, texture and highlights, while the ball and the grey floor were separated only by texture, edges and highlights, at nearly equal lightness (0.6 L*): in a soft, low-key shot that pair would merge first.

## Isolate channels to find a fault

When a material fails, render diagnostic views of identity (material ID), roughness, normals, displacement, coat, opacity and wear masks, and compare the suspect channel in motion and through the final display transform. This locates whether the failure starts in geometry, mapping, optical response, mask composition or output treatment. Correct it at that stage: geometry or mapping in the model or its UVs (stretched, seamed or swimming texture), optical response in the shader lobes (wrong highlight size or edge brightness), mask composition in the mask stack (wear in the wrong place, masks that slide), output in the display transform or encode (right in every pass, wrong only in the final). Without separate passes, swap one channel at a time for a flat or grey value and watch which swap removes the fault. Lay the passes out with `look_wedge.py sheet` (a plan whose axis is the pass name) so every view is at one scale.

## Animated material parameters

Animate a material parameter only from a cause: wetness that dries, emission that answers a power source, roughness polished by repeated contact, frost or rust that spreads over a shot. Drive it from the source of that cause (a simulation field, a contact mask, an event in the edit, time of day) so it starts, spreads and settles with it, and change the related channels together: drying lightens the body colour, widens and dims the highlight and removes the coat in one movement. Random or looping parameter animation added as generic life reads as a malfunction. Judge it in motion, under the shot's light.

## Material joins

A colour change alone looks painted on. Specify each boundary between materials by thickness, bevel, seam, overlap, fasteners, transmission and wear, drawing a cross-section where needed (glue, stitching, compression, folds). Test under a light that rakes across the join, because moving highlights reveal it. A colour-only join is right for printed or painted boundaries on one surface, and for joins too far away or too small to catch light at the delivery size.

## Groom and fibre

Organise fur or hair into clump scales, gaps, colour variation and transparency with a designed light response. Compare silhouette, internal fibre hierarchy and movement together: uniform fibres read as noise, and a uniform rim light turns fur into a halo. Keep clump structure through simulation and deformation. When the fur reads as noise, strengthen the clump scales before adding fibres; when the rim reads as a halo, vary it with clump depth and gaps. Where single fibres cannot resolve at the delivery size, shells or cards with the same clump colour and light response are enough.

## Captured, fitted and reconstructed surfaces

- **Captured plus procedural.** For a real product or material, use scanned or photographed surface information for the cues that make it specific, and procedural controls for variation and shot adaptation; test the combined material across the camera and light range of every shot. Use capture alone for one hero product seen in a few fixed shots; use procedural alone when no real reference must be matched, or when many variants or changes of scale are needed.
- **Developing captures.** Develop raw captures before deriving albedo: black level, lens shading, sensor noise and demosaicing first, in linear light, with exposure and white balance from a grey card or chart, before any rendered-RGB edits. Remove light from captured textures (de-lighting) before using them as albedo, or the capture's light is baked into every shot.
- **Fitting parameters to a reference.** When matching material parameters to photographs, fix known quantities (scale, light, camera), normalise each term of the objective, start from several initial values, constrain ambiguous pairs (roughness against light size), and judge held-out views, not only the total error.
- **Reconstructed scenes.** Radiance fields and Gaussian splats reproduce appearance for view synthesis within their captured viewing region; they do not give editable materials or relightable surfaces. Check coverage from the target viewpoints first. If the look needs relighting, material edits, collision or occlusion, replace the uncertain learned structure with an explicit proxy, a signed-distance surface with a chosen resolution and isovalue, or a 2.5D construction.

## Physical and mixed-media materials

For stop motion, miniatures and practical elements, test the real material, fabrication and print process under the capture camera, lens and approximate light: miniature grain, fabric weave and paint thickness read at camera scale, not at arm's length. Design replaceable parts, seams and access around the animated form and check that splits and concealment survive the capture light; move a split when replacement damages continuity.

## Interface surfaces

Depth in an interface is built from surface tone, key and ambient shadow, insets or bevels, and translucent material response. Pair cues deliberately (a shadow and a tone shift, not four depth cues at once) and test changing backgrounds and overlapping states. A translucent, blurred surface must keep its content readable over the real, changing backdrop: adjust blur, tint and opacity on adverse frames, and keep an opaque alternative for when transparency is unavailable or unsuitable.

## Simulated matter

- **Liquids.** A particle-and-grid liquid's surface reconstruction controls its material read: smoothing radius, thin sheets and droplets decide whether it looks like water, syrup or gel. Judge the shaded surface at render resolution as the simulation resolution changes. Particle-kernel fluids have the same dependence on support radius and boundary sampling.
- **Granular and plastic matter.** Snow, sand and mud from material-point simulations need shading that follows the simulated density and breakup: a uniform shader on a granular surface reads as foam.
- **Breaking objects.** Fracture exposes interior surfaces that need their own material: separate the outer finish, the internal structure and expelled matter, relate break shape and texture to the substance, and keep the damage through the aftermath. Fragments that are all the outer material read as a hollow shell. Ask the simulation for fragment geometry with the interior faces marked, so the interior material is assigned to them, and check one fragment close up from the side that was inside.
- **Cloth.** Calibrate drape and sheen together on a swatch: stretch, bend and damping change how the highlight travels across folds, so a sheen approved on a still cloth can be wrong in motion.

## Failure signatures

- A material approved on a sphere fails on the target's thin parts and concavities.
- Grunge and decals added to a material whose roughness class is wrong.
- Every surface equally glossy or equally aged.
- A highlight that slides off the form as the light or camera moves.
- Two neighbouring materials that differ only in hue.
- Captured textures with baked-in lighting reused under new light.

## Completion checks

- [ ] The material reads on the target geometry under broad, hard, environment and low-key light, and in motion.
- [ ] Its identity survives with micro detail removed and in greyscale.
- [ ] The cues that carry the substance are known from removal tests.
- [ ] Its family, variants and exceptions are written down.
- [ ] Neighbouring materials differ in a channel other than colour where they must read apart.
- [ ] Joins, groom and simulated surfaces were checked in motion.
