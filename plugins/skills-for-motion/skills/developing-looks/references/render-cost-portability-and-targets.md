# Render Cost, Portability and Targets

> **Load when:** a look must fit a render, memory or frame-time budget; building cheaper quality tiers or a cheaper route to the same effect; choosing between practical, simulated and hybrid production; moving a material between renderers or applications; or approving a look on a real-time engine, platform or device.

## Measure the cost envelope

A look that cannot finish or run is not production-ready, however good it looks. For each hero material or system, record:

- render time and peak memory on representative frames, including the worst case (closest camera, most instances, heaviest volume, deepest reflection or refraction chain);
- texture footprint and streaming behaviour;
- shader compilation or engine cost;
- the extra passes (AOVs) it needs downstream;
- denoising and stability problems at the planned budget;
- fallback levels.

Profile the real renderer or engine on the real scene; triangle counts and a single average frame time do not establish cost or improvement. Budget projected geometry, materials, textures, volumes, caches, acceleration structures and temporary working memory at their peak. On emissive or OLED displays in interactive work, content brightness can matter for power: measure representative content on the target hardware rather than inferring it from colour values.

Planning aids: `scripts/supersample_proof.py plan --size WxH --factors 1,2,4` gives pixel work (factor squared) and frame memory per supersampling factor; `supersample_proof.py converge ... --times t1,t2,...` reports render time against the delivered difference for each sample budget, which is where cost and quality meet.

## Build cheaper tiers that keep the cues

1. Find the cues that carry the look by removal tests (`material-response-and-families.md`).
2. Build tiers (for example full, about 60 per cent and about 25 per cent of the cost) by baking, caching, culling, instancing, simplifying shading, reducing texture resolution and dropping passes, keeping that cue set in every tier.
3. Assign tiers by camera distance, screen time, narrative role, reuse and how sensitive the material is to light.
4. Compare every tier at delivered size, in motion, in the actual shot, and judge perceptual retention per unit of cost.
5. Where a projected-size or distance threshold switches tiers or levels of detail, use separate switch-in and switch-out thresholds or a blend so the change does not pop, and test camera paths that cross it repeatedly.
6. Different representations may serve visible, shadow, reflection and collision use; keep each one's look consequence in view.

In interactive work a lower-quality mode must not change what the user's action does or hides: simplify secondary detail, keep the state and character the interaction depends on.

**The same effect, cheaper.** When an art-direction demand seems to require one expensive technique, fix the intended perception and the constraints, include at least one cheaper candidate (baked instead of live light, cards instead of a volume, 2.5D instead of full 3D, a painted map instead of displacement), and judge them in the actual composite or sequence. Choose by the perception, not the technique.

**Practical, simulated or hybrid.** Compare practical capture, simulation and a hybrid on what defines the shot: the defining texture, control, variability, setup, clean-up, rendering and edit needs. Test the defining texture in each route before committing; habit is not a reason.

## Carry a material between tools

A file loading in another application does not mean it looks the same there.

1. Express the material through a portable core where one fits (a layered surface model of base, specular, coat, sheen or fuzz, subsurface, transmission and emission, exchanged as a graph), and keep the specialist extensions that the core cannot express (skin, hair, cloth and volume models are often renderer-specific), versioned beside it.
2. Record each texture's colour interpretation (colour textures encoded, data textures such as roughness and normals linear) and every parameter whose meaning differs between implementations (coat and sheen parameterisation, subsurface radius units, normal-map conventions).
3. Render one reference suite in every target: the shader ball and the target geometry under the diagnostic rigs, at matched camera and exposure, through the same display transform.
4. Compare matching frames with `scripts/look_lock.py regress --before suite_renderer_a/ --after suite_renderer_b/ --maps maps/` (CIEDE2000 mean, 95th percentile and maximum, the share of pixels changed beyond the threshold, exposure, chroma and detail change, with a heat map per frame), and `look_lock.py signature` for exposure, contrast, chroma and detail drift.
5. Set tolerances per material and fix the parameter mapping, not the texture, when a difference exceeds them. Record what could not be matched.

## Approve on the real target

For game, real-time and interactive work, final approval happens in the target engine, on the target platform, under representative gameplay and camera conditions. An offline or look-development viewer render shows intent but is not evidence. Validate:

- dynamic and baked light, shadow quality, reflection probes and screen-space effects;
- texture streaming, level-of-detail and mip transitions;
- temporal anti-aliasing and motion;
- the performance budget;
- display and HDR modes;
- readability of characters against the actual environments.

Sweep light, camera distance, streaming state, temporal sampling and display mode, capture frames from the device, and compare them with the approved frames (`look_lock.py signature`), then watch the capture at speed. Mark target paths that were not available as NOT RUN.

## Failure signatures

- Cost measured on an easy frame; the worst shot cannot finish.
- A cheaper tier that drops the one cue the material depends on.
- Tier or level-of-detail switches that pop on screen.
- "Portable" materials approved because the file loaded.
- Real-time looks approved from offline renders.

## Completion checks

- [ ] Time, memory, textures, compilation and passes are measured at the worst case.
- [ ] Each tier keeps the identifying cue set and was judged in the shot.
- [ ] A cheaper route was compared against the same perceived effect.
- [ ] Each target renderer reproduced the reference suite within stated tolerances.
- [ ] Real-time looks were approved from target-device captures.
