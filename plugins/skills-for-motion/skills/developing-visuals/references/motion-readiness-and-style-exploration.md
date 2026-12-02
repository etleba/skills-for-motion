# Motion Readiness and Style Exploration

> **Load when:** a visual direction is about to be locked and must first be tested under movement, camera, deformation, material, sound and time; the motion mechanism has to be chosen; a physical or mixed-media process must be proved; or a design that works as a still must be shown to survive in motion.

## Contents
- Test the temporal extremes
- Build an integrated short test
- Choose the motion mechanism
- Protect identity under transformation
- Judge the whole, not the part
- Physical and mixed-media tests
- Other channels and fields
- Feed findings upstream
- Tools
- Failure signatures
- Completion checks

## Test the temporal extremes

A style that only works on a static frame is not motion-ready. Explore the still, anticipation, fastest motion, overlap, deformation, blur, settle and loop states, and check whether the line, detail and material rules adapt under speed (line weight, grain frequency, texture scale, edge softness). Challenge the design with **non-hero views, rotation and deformation**, and choose between structural changes and bounded camera-dependent cheats based on what those tests show; a design resolved from one view is usually a cheat that has not been named.

Evaluate each decision at four nested scales: the frame (what is noticed and grouped now), the shot (how camera, performance and change direct attention), the sequence (how composition, value, colour, density and motion progress) and the world (whether repeated decisions teach a stable visual logic). Follow which cues enter, develop and retire. A shot can be locally polished and still weaken the whole.

## Build an integrated short test

Build a short test progressively on the hardest representative interaction: blockout, then motion, then material, light, effects, composite and delivery simulation. At each pass write down what was learned, not only whether it is approved. A useful test set holds close-up acting, a full-body silhouette, environment depth, a challenging material, an effects overlap, camera movement, a lighting transition and at least one extreme or exception. The test succeeds when it reduces an uncertainty and creates a reusable rule; a failed test is valuable when it shows why the hypothesis does not survive motion, scale or cost. Show the failures to the people who must build the look.

For the difficult case, make the block with `scripts/layer_block.py block` (`style-frames-as-temporal-hypotheses.md`), review the silhouette with `scripts/silhouette_lab.py sequence` and `gaps`, watch the edges with `scripts/edge_figure_ground.py temporal`, and run the delivery conditions with `scripts/styleframe_stress.py raster`.

## Choose the motion mechanism

Try the plausible mechanisms: rigid transform, deformation, replacement, procedural variation, camera, lighting or material change, and frame-by-frame. Choose the mechanism that reveals the visual thesis and do not force the style into a preferred tool, and keep rough tests cheap. A rigid transform chosen where deformation is the core potential, or the reverse, is the typical mistake.

Where the work builds on a reconstructed scene (a scan, a learned reconstruction, a stitched capture), choose and validate the representation against the actual edit: view synthesis, geometry editing, relighting, collision, occlusion or interchange. Calibrate camera and scale, separate scene motion from camera motion, test unseen views, and replace uncertain learned structure with an explicit proxy or a 2.5D construction where that is safer.

## Protect identity under transformation

Identify the stable landmarks, proportions and edge rules; decide how much exaggeration, smear or deformation is allowed; test at the smallest delivery size and with the strongest overlap. The stable elements are the ones the thesis depends on (`visual-thesis-and-world-rules.md`); everything else may bend. `shape-language.md` holds the deformation envelope and permitted cheats.

## Judge the whole, not the part

- **Materials.** Judge a material through the joint effects of geometry, illumination, viewpoint, surface response and movement, and compare subject and environment under shared conditions. A material approved on a swatch or one view produces pasted-on assets and ambiguous surfaces.
- **Appearance, action and meaning.** Look at an emotional design as three connected aspects: how it looks, whether its behaviour works, and what it is read to mean. An attractive impression can conceal awkward behaviour, and a functional sequence can communicate the wrong identity.
- **Tone with and without sound.** Compare the tone of image and motion with and without the proposed sound, and revise whichever channel lacks the intended emotional balance. A visually convincing sequence can still be tonally incomplete.

## Physical and mixed-media tests

- **Real process first.** Translate a graphic idea into material, scale, fabrication and lighting tests using the actual physical process before committing the design; concepts that work as drawings often fail at miniature scale.
- **Replaceable parts.** Design replaceable components, seams and access around the animated form, and test assembly, manipulation and visibility under the capture camera and light. Change the split or the concealment where replacement damages continuity.
- **Marks on a persistent surface.** When animation is made by adding, moving and erasing marks between captured frames, keep framing and capture conditions stable, plan which changes can be undone, control the retained traces as part of the image, and test exposure and texture at playback speed.
- **Controlled capture.** Fix the playback cadence, camera, lens, focus and exposure, stage geometry, registration and lighting references; plan exposure and replacement states; shoot calibration, hold and extreme-position tests; and separate intentional boil from accidental camera or artwork drift by measuring declared stable registration points apart from intended movement. `scripts/edge_figure_ground.py temporal --focal REGION` gives the displacement inside and outside a region, so the region meant to be still can be checked on its own; keep enough physical reference to diagnose flicker, continuity errors and reshoots.
- **Changes of medium.** Assign each change of medium to a narrative development, and remove a technique whose complexity obscures the intended progression.

## Other channels and fields

A composition of many recurring actions meant for exploratory viewing (no compulsory cut sequence, no single focal path) is tested differently: check each action's local clarity, the spatial relationships and the phase differences that reward roaming attention. Inspect both the whole field and each individual loop for intended repetition and for competing distractions.

## Feed findings upstream

If motion exposes weak topology, silhouette, texture coordinates or hierarchy, repair the style system upstream: change the rule, the construction or the asset, and record the reusable motion-ready rules. Patching temporal failures in compositing leaves the design flaw in place and adds a fragile layer. Animation is not downstream polish; it is the test that tells you whether the visual development is finished.

## Tools

`scripts/layer_block.py` (block, mergers), `scripts/silhouette_lab.py` (sequence, gaps), `scripts/edge_figure_ground.py temporal`, `scripts/styleframe_stress.py raster`, `scripts/contact_sheet.py profile`.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Approved from stills, fails in the first move | no temporal stress | build the integrated short test |
| Forced rigid transform on a deformable idea | tool preference | try the other mechanisms cheaply |
| Detail and edge rules unchanged under speed | rules written for stills | adapt line, grain and texture for fast regions |
| A shot looks great and the sequence is flat | local polish | evaluate at sequence and world scale |
| Reconstruction fails from a new view | representation not validated | test unseen views, add a proxy or 2.5D construction |
| Flicker nobody can explain in a physical shot | registration not measured | calibrate and measure the declared stable points |
| Composite fixes pile up | upstream defect | repair the asset or the rule |

## Completion checks

- [ ] Still, fastest motion, deformation, blur, settle and loop states were tried.
- [ ] Non-hero views and the hardest interaction were in the test.
- [ ] The motion mechanism was chosen by what shows the thesis.
- [ ] Identity landmarks and allowed deformation are written.
- [ ] Physical or reconstructed routes were proved in their own process.
- [ ] Findings updated the upstream rules and assets.
