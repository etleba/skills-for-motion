# Silhouette and Form Readability

> **Load when:** protect pose readability, overlap, contour and form at intended scale and motion blur.

## Protect the first read

- At important poses, major body masses, limbs, hands, props, and face direction should be distinguishable at intended scale.
- Use line of action and negative space to prevent tangencies and merged limbs.
- Readability does not require flat side-on poses; depth can remain strong if overlap and perspective clearly separate forms.

## Preserve form in motion

- Foreshortening, camera changes, deformation, motion blur, and overlapping secondary action can destroy a clean key silhouette between keys.
- Review transitional silhouettes and contact moments, not only hero poses. Trace the outline of each transitional silhouette and mark where it turns from bulging out to curving in: keep the turns the design intends (at the waist, wrist or neck, say), remove one a pose has introduced by accident (a limb folding into a notch), and restore one that a pose has flattened; for a family of characters compare outlines so the rhythm of bulge and curve stays shared.
- Use staging/camera adjustments before resorting to unnatural limb separation.

## Use lighting and costume support

- Value/colour separation can clarify overlapping forms but should not be the only cue when silhouette matters.
- Costume/hair shapes should support character identity and motion, not continuously merge into the body.
- Keep facial features readable relative to shot scale; tiny detailed facial motion may be wasted in wide shots.

## Diagnose objectively and perceptually

- Silhouette masks/convex-hull metrics can detect changes in envelope but cannot evaluate internal negative spaces fully.
- Compare thumbnail/squint views and actual playback.
- Test mirrored or greyscale views to reveal compositional bias without treating those views as final aesthetics.

## Failure modes to catch

- Checking silhouette only on key poses.
- Separating every limb unnaturally instead of improving staging.
- Assuming a convex-hull metric captures internal gaps/limb readability.
- Relying on colour alone to distinguish overlapping body parts.

## Deterministic aids

- `scripts/secondary_overlap.py`  -  Estimate lead/lag and coupling between primary and secondary motion channels using resampling and normalised cross-correlation.
- `scripts/arc_path_audit.py`  -  Measure authored joint/object path curvature, reversals and discontinuities.
- `scripts/spacing_chart.py`  -  Analyse spacing progression and timing accents from key positions.

## Completion checks

- [ ] Key and transition silhouettes have been reviewed.
- [ ] Negative spaces support limb/prop identity.
- [ ] Shot scale supports the level of performance detail being animated.

## Diagnose crowding separately from hiding

When an important hand, face, prop or limb becomes hard to identify, distinguish three failures:

- **occlusion:** the feature is physically hidden;
- **low separation:** value, colour, edge or depth cues are insufficient;
- **crowding:** the feature is visible but confused by nearby similar structure at the available size/exposure.

Crowding is not fixed reliably by sharpening. Test the target alone and among its actual neighbours, then change spacing, flanker similarity, pose, camera or exposure according to the cause.

## Protect expression through effects and compositing

Effects, mattes, volumetrics, depth treatment and spill can destroy performance information after animation is approved. Protect expression, contacts and identity gaps with spatially and temporally controlled masks, density, emission or comp adjustments, then review the final moving composite.

For translucent hair, cloth and keyed edges, a mathematically valid matte may still carry background spill or damaged edge colour. Inspect the character over alternate backgrounds through time. Correct despill or edge treatment without erasing genuine costume/skin colour or fine performance contours. Where the key loses fine strands or translucent edges, pull the matte from a trimap: mark the body as definite foreground, the plate as definite background and only a narrow band along the hair, cloth or blurred edge as uncertain, and solve fractional coverage inside that band alone; then look for holes in thin strands and for spill over a light, a dark and a saturated background, widening the band only where a strand is missing. The compositing-and-encoding Skill owns the matting method.

When an ethereal/volumetric character loses hands or facial structure, use camera-aware silhouette support or controlled volume culling only around the regions needed for expression. Do not turn the whole character into a hard outlined object if the soft volume is part of its identity.

## Review blur and exposure at the action scale

Motion blur, smears and short exposures can merge negative spaces that are clean in key poses. Inspect contact frames, direction changes and high-speed passages at the delivered resolution. Adjust staging, exposure, blur/shutter treatment or the pose before adding arbitrary contour separation.

## Additional completion checks

- [ ] Readability failures have been classified as occlusion, separation or crowding before correction.
- [ ] Final effects/compositing preserve expression, contacts and identifying gaps.
- [ ] Keyed/translucent edges have been checked over alternate backgrounds through motion.
- [ ] Blur/exposure does not destroy the performance information the key poses were designed to carry.
## Preserve the action when vision or motion channels change

When the character communicates essential state or instruction, the information cannot depend only on a subtle gesture, motion direction or fleeting pose. Provide an equivalent readable state, label, narration/audio description or other appropriate channel when the delivery context requires it.

For audio description or textual equivalents, identify the action and consequence that matter rather than cataloguing every movement. If a gesture changes who acted, what changed or what the viewer must do next, that relation belongs in the alternative.

Test important poses at reduced detail/acuity and realistic output scale. If a feature is visible alone but confused among neighbouring limbs, props or characters, treat that as a crowding/readability problem rather than assuming more contrast will solve it.
## Run an actual silhouette comparison

Flatten the performer, important props and relevant environment masses into simple filled shapes. Compare key poses, transition poses and difficult camera views at the same display scale. Ignore internal texture while checking line of action, limb separation, hand/prop ownership, contact gaps and whether neighbouring characters merge into one mass.

Then restore value, colour and lighting. If the pose reads only after surface information returns, decide whether that dependence is acceptable at the intended shot scale or whether staging/form needs correction.

## Use contact and lighting cues without hiding structural problems

Local occlusion, contact shadow and controlled value separation can reinforce a planted hand, foot or body intersection. Let those cues strengthen an already plausible relation rather than create a false contact that the geometry and motion contradict. Remove or relax the cue at release so the contact does not appear to persist after separation.

For drawn or frame-by-frame characters, track broad key, bounce, ambient and rim shapes with the turning form and performance. Keep the authored volume readable through pose changes; do not let an interpolated lighting patch slide independently across the body or close an important silhouette gap.
