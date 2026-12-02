# Style Frame and Motion Proof

> **Load when:** turning a style frame or painted target into a producible look; planning an integrated short test; proving that a look survives camera, deformation, blur, reveals, cadence and delivery; checking shot and sequence coherence; matching CG to a plate; capturing physical frame-by-frame work; or holding a generated or stylised look steady across views and time.

## A style frame is a temporal hypothesis

A strong still proposes a look; it does not prove a sequence. Choose frames that show the stable hero appearance and the difficult states: overlap, deformation, a bright highlight, a depth change, dense atmosphere, the smallest delivery size. Record the relationships that must survive across shots (value grouping, material hierarchy, edge states, palette roles). Never lock a look from one favourable camera and light; approve ranges, not one exact frame value.

**Decompose the target.** A painted or generated target hides how it was made. Break it into binding relationships and controllable layers: geometry and silhouette, materials, light passes, atmosphere, linework, image-wide treatment, each with its animation method, colour interpretation, resolution and camera coverage. Anything that exists only as paint-over has no production route until it is rebuilt as an element. Pair the decomposed frame with short timed studies (type, transitions, a camera move) so a still cannot conceal impossible motion.

**Compare the build with the design.** Overlay the evolving render with its target in several views, mark meaningful differences in mass, angles, spacing, asymmetry and gesture, decide which differences matter, and rebuild only what supports the correction. Repeat from more than one view rather than tracing one projection.

## Build an integrated short test

Isolated assets hide how departments interact. Build one short test progressively, blockout, then motion, material, light, effects, compositing and delivery, on the representative interactions most likely to fail: deformation against texture, camera against screen-space marks, volumes against light, effects over faces, fine detail against the encode.

- Choose the test by novelty, coupling, recurrence and cost of failure, not spectacle.
- Use representative renderer settings, not a preview path that cannot show the temporal artefact in question.
- Include held and settling frames so texture and noise can be judged at rest.
- Expose upstream decisions to the downstream treatment: render a representative stylisation or compositing pass during asset and animation work, with the passes and overrides it needs, so modelling, surfacing and animation judge an image like the final one. "We will fix it in comp" is not a review route.

Minimum proof by context:

| Context | Minimum proof |
|---|---|
| feature animation, offline CG | hero turntable, benchmark shot, sequence contact sheet |
| visual effects integration | grey and chrome reference match, plate-context composite, exposure range |
| stylised 3D | animated test, debug passes for marks and anchors, upstream representative preview |
| 2D with dimensional light | key-frame lighting test, tracking test, colour-script match |
| stop motion and miniatures | physical test unit under approximate light and lens |
| motion graphics and brand film | representative stills plus two or three motion tests and a render-cost check |
| game and realtime | in-engine capture on target hardware, distance and lighting sweep |
| installation and projection | on-site or calibrated mock-up at the real throw, surface and ambient light; brightness and contrast measured on the surface, and the look compared with the approved frames there |
| headset | in-headset capture at the target refresh rate, across viewing distances and head movement; watch fine detail and edges for shimmer and swimming |

## Stress the look in motion

A look is not proved until it survives:

- camera translation, rotation and focal-length change;
- object deformation and fast motion;
- the reveal of previously hidden geometry;
- the chosen depth of field and motion blur;
- many frames at delivery cadence, including holds and stops;
- compression and the target display.

Move the properties most likely to break the look (camera, hero object, light, deformation, volume, focus, exposure); a proof that avoids the effect most likely to fail proves nothing.

**Non-hero views.** Rotate and deform the design, look from the views the shots will use, and decide for each problem whether to change the structure or to allow a bounded, camera-dependent cheat; an intentional cheat is fine when its camera limits are written down.

**Characters.** A lookdev handoff for an animated character includes action poses, camera-relative silhouette, deformation and contact needs, appearance states (wet, damaged, lit by effects) and likely failures, so animation and simulation can test against them. Check that the depicted form and its motion agree: a heavy-looking material moving like foam, or a delicate surface moving stiffly, undermines the performance. Test alternative motion or stylisation levels while holding the appearance cues fixed, and repair the mismatch rather than adding realism by default.

**Measuring a motion proof.**

- `scripts/lookdev_lab.py shimmer --frames proof/ --map heat.png` reports fine-band and coarse frame-to-frame change, how often the fine change reverses direction (alternating change is aliasing, sampling noise, unstable denoising or boil; steady change is motion), whole-frame exposure steps, the most unstable blocks and a heat map. Add `--align` for camera pans, `--region` for the hero, and the same `--map-scale` to two runs whose heat maps you will compare. Its thresholds (`--fine-limit`, `--flicker-limit`) prompt a look, not a verdict. Whole-frame instability cannot tell attached texture from swimming texture: a turntable with its texture pinned to the object and one with it pinned to the screen gave the same fine-change 99th percentile (0.077). Measure attachment from a surface patch instead (`texture-scale-wear-and-attachment.md`).
- `scripts/look_lock.py signature --reference approved.png --shot name=frame.png` compares exposure, contrast, clipping, chroma, hue, detail and white balance with the approved frame, for frames that should share the look.
- `scripts/output_proof.py proof` takes the proof through the real delivery (resize, bit depth, chroma subsampling, sharpening, encode) and measures what it changes.

When a failure repeats across shots, fix the upstream look rule (material, mapping, light, mark attachment) rather than patching each shot in compositing.

## Shot and sequence coherence

**Shot.** Play at speed, then frame-step. Ask whether texture keeps its scale and attachment, highlights flicker or pop, materials change identity with exposure or angle, deformation exposes mapping, lines track with the intended looseness, depth of field keeps the designed detail hierarchy, and the subject stays legible through the action.

**Sequence.** Lay key frames from across the sequence on one sheet (`scripts/look_wedge.py sheet` with a plan whose single axis is the shot or frame name) and compare palette progression, dominant material families, contrast and atmosphere, hero-detail continuity, exceptional effects and transitions between locations or emotional states. Related dialects should read as one world; an asset that obeys a different image logic stands out here.

## Plates and lenses

For integration with photographed plates, match the lens: estimate or use the plate's distortion model, undistort the plate to place and light CG, and redistort the CG with the same model before compositing, keeping both directions available. Match against grey and chrome references shot on set, the plate's exposure range and its grain.

## Physical frame-by-frame capture

Lock exposure, white balance, focus and lens per shot; shoot a grey card or chart and a registration reference; run calibration, hold and extreme-position tests before the shot. Distinguish intentional boil from accidental camera or artwork drift by measuring declared stable registration points separately from intended movement. Exposure flicker from practical light or camera shows in `lookdev_lab.py shimmer` as whole-frame exposure steps; keep enough physical reference to diagnose flicker, continuity errors and reshoots.

## Generated and learned looks over time

- **Generated motion.** Give it explicit temporal structure: authored start, end and key states, spatial anchors where meaning or identity needs them, and reference inputs with stated roles. Declare which attributes must stay invariant and which may change, inspect the actual sequence for drift or discontinuity, and add, move or split anchors when a span cannot keep the relation.
- **Learned stylisation of volumes.** Constrain a learned style across several views and reuse the stylised volume in the scene; a treatment trained or tuned from one camera falls apart away from it, so test from the shot's other cameras.

## Prepare for production

Translate the approved look into parameters, assets, light setups, display assumptions and known exceptions (`look-lock-display-proof-and-handoff.md`). Keep research boards outside production; production needs the distilled rules and the proof. Revalidate after renderer or pipeline changes.

## Failure signatures

- Look locked from a single static frame.
- A motion proof that avoids the move most likely to break the look.
- Shot-specific grading patches hiding a weak material or light rule.
- A target with paint-over that no department can reproduce.
- Upstream artists approving work against an image unlike the final.

## Completion checks

- [ ] Style frames cover the hero state and the difficult states.
- [ ] An integrated short test exercised the risky interactions through to delivery.
- [ ] The motion proof includes camera moves, deformation, reveals, holds and the delivered encode, and was watched at speed.
- [ ] Shot and sequence coherence were reviewed on matched sheets and in playback.
- [ ] The handoff carries rules, parameters and the proof, not the research.
