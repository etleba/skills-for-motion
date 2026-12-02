# Light, Colour and Atmosphere

> **Load when:** building diagnostic and narrative light for look development; setting light ratios, exposure and tone curves; deciding where a colour operation belongs; judging colour in context or through transitions; designing atmosphere, volumes, particles and heat distortion; adding dimensional light to drawn work; or letting the look drift over a sequence.

## Two jobs for light

Look-development light has two jobs that must not share one rig:

- **revealing behaviour** (measurement-like, unflattering): rigs that expose what a material does;
- **demonstrating intent** (art-directed): the light the story will use, which may cheat ratios, colour and atmosphere.

Approval needs both. A material that only works in the beauty rig is not approved.

**Diagnostic suite.**

1. **Neutral broad:** broad value and roughness separation without harsh contrast.
2. **Hard grazing:** normal and displacement scale, highlight breakup, edge quality.
3. **Reflection-rich environment:** metals, coats, anisotropy.
4. **Low key:** shadow behaviour, separation and noise.
5. **High key:** highlight clipping, pale materials, translucency.
6. **Backlit and coloured environments:** cue failures that frontal neutral light hides.
7. **Target sequence rig:** the intended narrative use.

Keep scene scale, camera, lens, exposure and display transform versioned; include grey and chrome references, a colour chart and scale objects where relevant; keep backgrounds that do not flatter one material family; label the output transform in the frame or its metadata; no hidden creative grade in a diagnostic view. Render a wedge only to answer a named question (`look-thesis-and-wedge-plan.md`).

## Light hierarchy and ratios

Establish separation first through pose, background masses and values; then assign key, fill, rim and atmosphere by narrative priority. Compare the frame with the rim or finishing light removed: if the subject collapses, the structure depends on a decorative light. Solve mood with light before solving it with a grade, and keep motivated light logic when realism matters, stylising consistently when it does not.

Measure ratios on a grey ball or a matte region: `scripts/lookdev_lab.py light-ratio --image frame.png --lit x,y,w,h --shadow x,y,w,h --rim x,y,w,h --grey x,y,w,h`. It reports median linear luminance per region, key-to-fill as a ratio and in stops, rim over key, and each region in stops relative to a grey card, and warns when a region clips (the ratio is then a lower bound). The scalar form takes `--input` with key and fill values. Record the ratio that the approved look uses so later shots can be lit to it.

## Exposure, tone and the transform chain

Keep five things apart: light colour, material colour, camera exposure, the creative look transform, and the display (output) transform. A material painted while compensating for a display transform, or a render with an output transform baked in, breaks as soon as any other part changes.

- **Coordinates for each operation.** Do light arithmetic (exposure, white balance gains, light mixing) on linear scene values; edit saturation and perceptual colour in a perceptual space that holds lightness (Oklab); apply a grade or LUT to the values it was built for. Never do exposure on encoded values: one stop must double linear light.
- **White balance, exposure and tone are separate controls.** Correct white balance against a neutral, then exposure against a grey, then tonal shape, keeping neutrals, subject colour and highlight and shadow detail.
- **A quick exposure and saturation grid.** To see one still across exposure and saturation at once, `scripts/lookdev_builder.py wedge --input frame.png --exposures -1,0,1 --saturations 0.75,1,1.25 [--tone aces-fit] --output sheet.png [--report r.json]` lays out the grid with exposure applied to linear light and saturation as an Oklab chroma scale, and reports each cell's clipped share and look statistics. For a wedge that must be recorded, recreated and measured against limits, plan it with `look_wedge.py` instead.
- **Power-law and lift, gamma, gain.** State the input range and the encoding the curve operates on, and check shadow detail, highlight compression and colour shifts. `scripts/lookdev_builder.py cube-lut --output look.cube [--size 33]` writes a 3D LUT from `--lift`, `--gamma`, `--gain` and `--saturation` (model `lgg`), or with `--model cdl` from an ASC CDL (`--slope r,g,b --offset r,g,b --power r,g,b --cdl-saturation S`, clamped as the CDL defines); it reads the file back and warns when the grey axis reverses or flattens (crushed or clipped steps). `lookdev_builder.py apply-lut --lut look.cube --input frame.png --output proof.png [--interpolation tetrahedral|trilinear]` proves it on a real frame, reports the mean and largest code change, and warns when more than 0.1% of the frame fell outside the LUT's domain (a sign the frame is in the wrong encoding for it) or when a float image was fed to it. A LUT acts on the code values of the space it was built for; record that space with the file.
- **Tone mapping.** Map scene light to the display with a curve chosen by looking: `scripts/lookdev_lab.py tone --image render.npy --exposure 0 --curves clip,reinhard,aces-fit,hable --sheet tone.png [--outdir tone/]` maps a linear render (`.npy`, `.hdr`, or a linear 16-bit PNG with `--encoding linear`) with each curve and reports where mid grey lands (`mid_grey_code`), how much clips, the 99.9th-percentile highlight and 1st-percentile shadow codes, and how much of the scene, and how many stops, lie above white. The curves place mid grey differently, so a side-by-side at one exposure compares brightness, not roll-off: on a test render at 0 stops ACES-fit put 18% grey at code 0.55, clip at 0.46, Reinhard at 0.43 and Hable at 0.39. Add `--match-grey 0.46` to give each curve the exposure that lands grey on the same code, then compare highlight and shadow shape. A roll-off curve hides its failure: in an exposure wedge under ACES-fit the hero object's contrast range fell from 4.9 stops at -3 to 0.6 at +3 while clipping appeared only at +3, so judge the bright end by lost contrast and highlight separation, not by clipping (`look-thesis-and-wedge-plan.md`). The ACES-fit curve approximates the ACES reference rendering (its author pre-scales input by 0.6) and is not an ACES output transform. Local tone mapping adds local contrast but can halo around strong edges; check edges at delivery size.
- **Colour round trip.** Render known scene-linear values; inspect raw values; apply the documented look; apply the target output transform; view on a calibrated display; move the asset through texturing, lighting and compositing applications; compare values and appearance; record every transform. Looks need a declared process space; treating look and output as one LUT invites double transforms.

**Lighting environments.** An environment image used for light must hold radiance: merge bracketed exposures into one linear image using the exposure relationship, align the brackets, reject clipped and ghosted samples, and check that the sun or brightest source is not clipped. Exposure fusion, which blends brackets with quality weights and multiscale blending, makes a viewable display image but not radiance; never light with it.

**Captured reference.** To see a reference photograph's material under its light, a Retinex-type separation estimates illumination at chosen scales and leaves reflectance-like detail; a haze model estimates airlight and transmission to reveal what fog hides. Both help analysis and de-lighting; both halo or shift colour when pushed, and neither should remove atmosphere the look actually wants.

## Colour judged where it will be seen

- **Brightness of saturated colour.** At equal measured luminance, a saturated accent looks brighter and pulls more attention than a neutral; when one dominates unexpectedly, adjust its chroma, area or surround rather than its luminance alone.
- **Surround.** A colour changes with its surround. Judge a material colour in its real surround, against a neutral one, and at the size ratio it will have; correct with separation, a quieter surround or a measured adjustment when the intended relationship is lost.
- **Hue while brightness changes.** A brightness ramp of one chromaticity does not keep one apparent hue; check ramps (light falloff on a coloured surface, glows) at their ends and middle on the target display.
- **Transitions between colour states.** For a look that changes state over time (day to night, calm to alarm), choose the interpolation by inspecting the intermediate colours: mixing lights is linear-light arithmetic; a perceptual transition in Oklab avoids grey or muddy midpoints. Judge the middle, not only the ends.
- **Light and dark versions.** When a look exists in a light and a dark arrangement, design each polarity's foreground tones, background layers, accent strength and depth cues for itself around the same hierarchy; inverting one does not make the other.

## Atmosphere as spatial material

Fog, haze and volumes change depth, colour, silhouette and parallax. Use density to separate planes, not to wash the frame. Relate edge contrast and softness to depth and haze through a ladder of depth tiers, with justified focal and landmark exceptions, and compare all tiers after the grade. Keep volume sampling and noise temporally stable.

**Volumes and effects.**

- **Smoke and fire.** Appearance follows the simulated state: emission from temperature or fuel, scattering from density. Solve the broad shape and timing first, then shading detail; grid resolution sets the scale of the detail that can exist, so judge the look at the resolution that will be rendered.
- **Particles.** Give sparks, dust and embers appearance that changes over their life (size, brightness, colour by age), keep each particle's identity so it does not pop when slots are recycled, and judge the population at playback speed.
- **Heat haze and liquid distortion.** A displacement warp has a coordinate scale, an amplitude, a time behaviour and boundary handling; tie its strength to the source (hot air above the exhaust, not everywhere) and keep landmarks and text readable through it.

## Dimensional light on drawn work

For drawn characters, paint key, bounce, ambient, occlusion and rim shapes as layers, then track and interpolate them with the animation while keeping the authored volume and agreement with the painted background. Automate tracking and in-betweening, not the lighting decision; restraint matters, because modelling-like light can erase the drawn contour.

## Light and colour through the sequence

A look bible describes change over narrative time, not one final state. For a slow drift (a story turning ominous), change a small set of light or colour cues gradually while another channel keeps its original register, and control strength and accumulation so the audience notices the discrepancy when intended. Reserve exceptional treatments (monochrome bursts, stepped looks) for specific beats and record the rule, the break, its duration and its return.

## Temporal light checks

Check shadow and highlight continuity, flicker, volumetric noise and denoiser behaviour on moving frames. Large-field brightness changes dominate attention and comfort, so animate exposure deliberately. `scripts/lookdev_lab.py shimmer --frames seq/` reports whole-frame exposure steps in stops and the fine and coarse frame-to-frame change; run it with `--region` on the volume, where flicker shows as coarse change and noisy sampling as fine change that keeps reversing direction.

## Failure signatures

- Every mood problem solved with a grade.
- A "neutral" rig with a flattering colour or contrast baked in.
- Exposure animation hiding a weak light hierarchy.
- Atmosphere flattening every depth plane equally.
- A LUT applied to the wrong encoding.
- An environment image with a clipped sun used for lighting.

## Completion checks

- [ ] Diagnostic rigs and the narrative rig both exist, versioned, with references and labelled transforms.
- [ ] Light ratios of the approved look are measured and recorded.
- [ ] Exposure, white balance and saturation act in the right coordinates; the transform chain round-trips.
- [ ] Colours were judged in their surround, through their transitions, and in each polarity used.
- [ ] Atmosphere separates depth and stays stable in motion.
- [ ] The final display transform is part of every look review.
