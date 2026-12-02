# Light, Material and Atmosphere

> **Load when:** deciding whether a change in appearance comes from light, material, exposure, atmosphere or the display; judging and diagnosing materials under controlled and moving light; putting a stylised cue or a piece of form in the layer that can keep it coherent; animating material properties, emission, fire and smoke; using haze and volumetrics for depth; matching CG light to a plate or reference; diagnosing render noise and instability through a sequence; or lighting physical and screen-based work (miniatures, mixed physical and virtual sets, strobed displays, environment-driven pieces, scanline and phosphor effects, data shown as light or weather).

## Name the cause of every change in appearance

A surface can look different because the light moved, the material changed, the exposure changed, the atmosphere between it and the camera changed, or the display transform changed. Each leaves its own signature; find it before correcting anything.

| The change comes from | It shows as | Correct it in |
|---|---|---|
| light | highlights and shadows move together across every surface the light reaches; terminators shift; materials keep their relative response | the light rig or the light cue |
| material | one surface changes on its own while its neighbours and the light stay put | the shader or its textures |
| exposure | every value scales by the same ratio, so contrast ratios hold | the camera or the grade, as one change |
| atmosphere | contrast and saturation fall with distance toward the colour of the haze | the volume, the haze or a depth grade |
| the display or output transform | highlights clip or roll off differently, darks crush, saturated colour shifts | the view transform (`references/hdr-wide-gamut-and-display-transforms.md`) |

- Give every animated change of appearance a named cause, and keep highlights and shadows answering to the same geometry and light unless a stylised rule says otherwise. Faking a material change with exposure, or a lighting change with a material change, reads wrong in motion even when a still passes.
- Judge a material through the joint effect of geometry, light, viewpoint, surface response and movement, and compare subject and environment under the same light; an asset judged alone looks pasted on.
- Keep high-frequency texture fixed in object or world space: texture computed in screen space crawls over moving objects.
- A large, abrupt change of exposure overpowers the motion it accompanies; keep exposure moves slower or smaller than the action they serve.

### Put each cue and each form in the layer that can hold it

A stylised cue (hatching, rim marks, outlines, painted highlights, a palette shift) belongs in geometry, shader, light, effect or compositing according to four questions: must it stay attached to the surface through deformation (geometry or shader); does it change with the camera's angle (shader or light); what data does it need (normals, depth, light direction, object IDs: put it where those exist); and who must adjust it shot by shot (compositing, for late art direction). A cue stranded in a layer without its data swims or breaks as the shot moves.

Form follows the same logic. Put each piece of form in base geometry, displacement, groom, shader detail, line or compositing by what it does to silhouette, contact, deformation, view and appearance. When a fragile downstream treatment cannot hold (a normal map faking a change of silhouette, groom hiding the contour, displacement moving a contact, a compositing line redefining the shape), move the structure upstream.

## Diagnose materials under controlled light

Light the material with the diagnostic suite in `references/light-shaping-and-separation.md` (broad, grazing, reflection-rich, low and high key, at one exposure, with grey and chrome references), then:

1. **Model it in layers.** Bulk (body colour, subsurface), the reflecting interface (specular, roughness), coatings (clear coat, varnish, dust), fibres or structure (anisotropy, sheen, flakes) and accumulated history (wear, dirt, polished edges). When a cue is wrong, find the layer responsible instead of stacking another node on top.
2. **Check the classification and suspect values.** A material should sit inside its family's plausible range: non-metal albedo rarely below about 0.02 or above about 0.9 in linear light (charcoal near the bottom, fresh snow near the top), reflectance at normal incidence around 2 to 5 per cent for most dielectrics, metals with coloured reflectance and no diffuse. An implausible value hides under beauty light and shows under a hard or reflection-rich rig (`scripts/light_pass_mix.py relight`). A deliberately stylised response is kept, and named as such.
3. **Neutralise colour and read the highlight.** With a grey albedo, compare highlight shape, reflection clarity, response at grazing angles and the separation of layers under broad and hard light. Families that are still confused need the channel that tells them apart: scattering for skin, wax and marble; emission; anisotropy for brushed metal and hair.
4. **Isolate channels, in motion.** View material IDs, roughness, normals, displacement, coat, opacity and wear masks on their own, then the suspect channel in motion and after the final colour processing. What looks like a roughness fault can be the view transform clipping the specular, a mask edge or a mapping seam.
5. **Compare neighbours.** When two materials must read apart, compare them across value, hue, roughness, edges and texture and change the one channel that conflicts; to integrate a subject, bring that channel closer instead.
6. **Bracket one thing at a time.** Hold scene, camera, light and display fixed and bracket one uncertain parameter (roughness, edge softness, line weight, abstraction) to find its useful range and the point where it fails, then test that range against the other choices. A comparison that changes several things at once proves nothing.
7. **Remove cues to find the minimum.** Take material cues away one at a time on the target geometry and ask viewers to name the substance and its scale; an equal-lightness greyscale version shows how much the read depends on colour. Keep the smallest combination that still reads under the intended light and motion: it is also the cheapest to render and the safest to stylise.

Across the scene:

- **Distribute reflections.** Give each surface the reflection its substance and focal role call for: clear (glass, wet, polished), broad (satin), interrupted (worn, textured) or suppressed (matte, dusty). A scene where everything responds alike reads as plastic, or as uniformly distressed; correct the differences, not the overall level, under shared light.
- **Build material boundaries.** Where two materials meet, give the join thickness, a bevel, a seam, an overlap, transmission or wear; a change of colour alone looks painted on. Grazing and rim light expose joins, so test under them.
- **Groom.** Organise fur and hair into clumps at more than one scale, with gaps, colour variation and transparency, and a designed response to light; uniform fibres read as noise and a uniform rim as a halo. Judge silhouette, internal hierarchy and movement together.
- **Captured surfaces.** For a real product, capture its surface (colour against a grey card under known light, reflectance, normal detail), bring it into the working space with the capture lighting removed, then add procedural controls for variation and wear. A capture is right for one condition: test it across the shot's range of light and camera.

## Animate material properties and light

- **Drive a change of material state from its cause.** Wetting, drying, frost, scorching and wear spread from something: the direction of the rain, a point of contact, thin edges that dry first. Grow the mask from that cause and change every channel the state touches together: a wet surface darkens in albedo, gains a clear reflection and loses roughness at the same time. One channel changing alone reads as a paint fade.
- **Hold material values when the light changes.** Albedo and roughness stay put while a light moves, dims or changes colour; if the story needs the material itself to change, animate the named channel, not the exposure.
- **Give a practical light its physical behaviour.** A lamp switched on has a rise, a filament that passes through warmer colour as it heats, and bounce on nearby surfaces that follows its intensity. Expand the events with `scripts/colour_light_builder.py light-cues --input cues.json --fps 24 --strip cue.png --output track.json` (colour as `#hex` or kelvin per event, `--rise`, `--hold`, `--fall`, `--ease`, `--combine max|sum`) and drive the light and its bounce from the same track.
- **Plan the path of a moving highlight.** Roughness sets its width and grazing angles reveal texture. Choose where the highlight is at the important moment (off a face, across the product's logo) and check that it does not jump where normals or UVs break.

## Emission, fire, smoke and effects

- **Specify an effect as a whole before building it:** its lifecycle (birth, growth, peak, decay), the forces on it, its shape and edge, its colour over life, its timing against the action, what it interacts with (light it casts, shadows it receives, objects it displaces) and its holdout assumptions (what it sits behind, what passes in front). An effect designed in isolation looks right alone and wrong in the shot.
- **Build smoke and fire as states, then appearance.** Set emission (where and how much), transport (velocity, buoyancy from temperature), the state the look needs (temperature, fuel, density), and dissipation. Solve broad shape and timing with a flat-shaded density preview before adding turbulent detail or complex shading. A fault visible in the preview belongs to the simulation; one that appears only in the final render belongs to the render volume (step size, density scale, shadowing). A fire labelled as fire has no combustion model of its own: state whether its colour follows a physical temperature or a stylised ramp.
- **Set emission in scene light.** Give emitters values in stops above diffuse white and add them in linear light. Map temperature to colour with kelvin, for example `light_pass_mix.py mix --tint fire=1800K` or a kelvin colour on a light cue: black-body colour runs from deep red near 1000 K through orange near 1800 K to warm white above about 3000 K, with hotter cores and cooler edges. Bright orange driven through a view transform that clips each channel turns yellow, then white; check fire through the delivery transform (`references/hdr-wide-gamut-and-display-transforms.md`).
- **Light the scene from the effect.** Interaction light follows the effect's intensity curve, timing and colour; drive both from the same cue events, and screen the result with `scripts/luminance_flicker.py` (samples mode for the light's curve, frames mode for the render) so firelight flicker stays within the shot's limits.

## Atmosphere and depth

- **Let distance take contrast, crispness and chroma toward the airlight.** The airlight takes its colour from what lights the medium: cool under open sky, warm at sunset, the colour of the practicals at night. Set haze per depth layer (foreground, middle, background) so the layers separate; a far layer with more contrast, crispness or chroma than a nearer one breaks recession unless it is a deliberate landmark. Measure the layers with `scripts/light_pass_mix.py depth-edges --input frame.png --depth depth.npy --layers 4 --report depth.json` (larger depth is farther unless `--near-is-high`); it warns `recession-break-edge-contrast`, `-edge-crispness` or `-mean-chroma`.
- **Apply atmosphere in linear light, from depth.** Use a volume, or a depth-driven mix toward the airlight colour on scene-linear values; a fog applied to display code values shifts hue and crushes the mid-tones it should lift.
- **Volumetric shafts need an occluder, a medium and a dark background.** Shafts read where the light passes through gaps and the space behind them is darker than the beam; against a bright sky they vanish. Animate their density slowly, since a change in haze reads as a change of weather.
- **Remove haze from a plate only partly.** `scripts/image_tone_ops.py dehaze --input plate.png --out clear.png --keep 0.2 --transmission-out t.png` leaves a fraction of the estimated haze (0.1 to 0.3 keeps depth) and writes the transmission map. The map should follow distance, not object colour: white walls and sky read as haze to this estimate. It warns where transmission falls under 0.2, because recovery there amplifies noise and invents colour. On a sequence, use `--frames --out-dir --window 5` so the estimate is pooled over neighbouring frames and does not flicker.

## Match CG light to a plate or a reference

1. **Fix what is known before solving anything.** Camera from the matchmove, the plate decoded to scene-linear in the working space, exposure, light positions from set notes or the chrome ball, and the grey ball's albedo. Every quantity left free makes the fit more ambiguous.
2. **Render one pass per light** at unit gain, scene-linear, at the plate's exposure (`.hdr` or `.npy`).
3. **Fit the gains on known material.** `scripts/light_pass_mix.py match --pass key=key.hdr --pass fill=fill.hdr --pass rim=rim.hdr --target plate.hdr --mask ball.png --check-mask wall.png --out fit.hdr --report fit.json`. Add `--per-channel` to solve each light's colour as well, `--gain name=stops` to hold a light whose level is known, and `--tint name=3200K` to give a pass a known colour before solving.
4. **Read the report, not only the fit.** `condition_number` and `most_similar_passes` show whether two lights light the region alike; `ambiguous-lights` means the mask cannot tell them apart, so add a region they light differently or hold one with `--gain`. `unused-pass` names a light the target does not need, `poor-fit` a model missing a light or bounce, and `holdout-worse` a solution that learned the mask instead of the light.
5. **Check plausibility and other frames.** A fill brighter than the key, or a `light_colour` far from any source on set, says the model is missing something. Apply the solved gains to frames the fit never saw.
6. **Apply with `light_pass_mix.py mix`** using the solved gains and tints, and judge the result in the comp.

For fits that need repeated renders (light position, roughness, a motion parameter against a trajectory), the same rules hold: fix known quantities, normalise each loss term so none dominates, start from measured values, constrain parameters that trade off against each other, and inspect held-out frames and how the parameters moved rather than the total loss alone.

## Render noise and instability through a sequence

Separate the causes before spending more render time; each has its own signature and its own fix.

| Symptom | Likely cause | Probe | Fix |
|---|---|---|---|
| grain that changes every frame, strongest in dark and indirect areas | spatial sampling noise with a changing seed | render one frame at two sample counts; `image_tone_ops.py noise --frames renders --report noise.json` for luma, chroma and noise by brightness | more samples where the noise is, or a denoiser with albedo and normal inputs |
| a noise pattern fixed to the screen while things move through it | a constant seed | play the sequence; the pattern does not travel with surfaces | vary the seed per frame, then denoise temporally |
| stepping or broken streaks on fast edges | too few motion samples | compare the edge at double motion steps | raise motion steps or time samples on the moving object |
| patches that pop between frames | adaptive sampling stopping at different budgets | render with fixed samples and compare | lock thresholds, or set a minimum sample count |
| smears, blotches or ghosting at disocclusions and fast edges | the denoiser | compare raw and denoised at disocclusions | temporal denoising with motion vectors, more samples where surfaces are revealed |

Probe spatial and temporal settings independently: hold one, vary the other. Measure the result with `scripts/luminance_flicker.py` in frames mode (a `grid` gives per-region modulation and the dominant frequency, so a static set that modulates is caught) and `scripts/deltae_sequence.py` for a sampled region's colour through time. Then put the extra work where the failure is (disocclusions, fast edges, dark corners) instead of raising samples everywhere.

## Light in physical, mixed and screen-based work

- **Test graphic ideas in the real process first.** Translate the design into material, scale, fabrication and lighting tests with the actual paper, clay, resin or miniature before committing. Scale changes light: shadow softness relative to the object, depth of field and texture scale all betray a miniature, so light and shoot the test at the scale it will be built, through the production lens.
- **Prototype the coupled physical and virtual set.** For an LED wall, projection or composited set extension, test camera, parallax, light and the boundary between physical and virtual together in a representative space, not the virtual environment alone. Check that virtual light falls convincingly on physical props, that the wall's light agrees with the set's key, and that the join holds as the camera moves.
- **Strobed and cyclic displays.** For a zoetrope or a strobed sculpture, the flash rate equals rotations per second times the number of phases; a short flash freezes each phase, and registration, cycle rate and the viewer's position must agree for a stable illusion. Prototype the optical and mechanical relationship small before scaling. Rates around 15 to 25 flashes per second fall where photosensitive seizures are most often provoked, which is also where a twelve-phase zoetrope runs smoothly: screen any recording with `luminance_flicker.py` frames mode, warn audiences, keep the flashing area small in the visual field, and consider slit viewing under continuous light instead.
- **Environment-driven light.** When wind, sun, temperature or the audience drives the work, name how the driver changes movement, illumination and what the audience experiences. Test the operating range, disturbances (gusts, passing cloud, sensor noise) and loss of drive, and design the state the work falls back to; decide what stays controllable and what is allowed to vary. Log the driver and run it through `luminance_flicker.py` samples mode to see modulation depth and the largest step.
- **Scanlines and phosphor.** Set the scanline pitch to a whole number of output pixels or it beats into moiré when scaled; keep simulated flicker in step with the output frame rate so it does not alias; model persistence as decay in linear light, with green phosphor lasting longest. Put the effect on glow and edges and keep the core of letters crisp enough to read.
- **Data shown as light or weather.** Map the variable to the scene property (density, brightness, warmth, weather, growth) with a stated mapping and limits: intensity in stops, warmth in kelvin, a missing-data state that looks different from zero. Keep the exact value readable through a label or legend wherever the scene alone cannot carry the quantity.

## Failure modes to catch

- An exposure change standing in for a material change, or a material change standing in for a light change.
- A stylised cue placed in compositing that swims when the surface deforms, or a normal map asked to change a silhouette.
- A material judged alone under beauty light, with an implausible albedo or reflectance that a hard rig would expose.
- Wet, burnt or worn states where one channel changes and the others stay put.
- Fire that turns yellow and white through per-channel clipping, or emission added in display code values.
- An effect that works alone and ignores the shot's light, shadows and holdouts.
- Haze removed completely so depth flattens, or a transmission map that follows object colour.
- A plate match that fits its mask and fails on the held-out region or the next frames.
- Extra samples spent over the whole frame when the fault is missing motion samples or the denoiser.
- A strobe or flashing light at a provocative rate with no screening and no warning.
- Data-driven light with no missing-data state, so a gap reads as a real zero.

## Completion checks

- [ ] Every animated change of appearance has a named cause and was corrected in the layer the cause table names.
- [ ] Materials were checked under the diagnostic rig; values sit in plausible ranges or are named as stylised, and neighbours were compared under shared light.
- [ ] Effects carry a lifecycle, interactions and holdout assumptions; smoke and fire shape and timing were approved in a flat preview before detail.
- [ ] Emission and atmosphere were set in scene-linear light; `depth-edges` shows recession, or each exception is deliberate; any dehaze kept some haze and its transmission map was inspected.
- [ ] A plate match report was read for `ambiguous-lights`, `poor-fit` and `holdout-worse`, and the solution was checked on frames the fit never saw.
- [ ] Render instability was probed with spatial and temporal settings varied separately, and the failing cause was named before more samples were spent.
- [ ] Physical, mixed or strobed work was tested at true scale with the real process; flash screening was run and the warning decision recorded.
- [ ] Every command above was checked against the script's `--help`.
