# Generated and Reconstructed Performance

> **Load when:** generative video, motion synthesis, segmentation, face reconstruction, super-resolution or image-conditioned generation is used to create, repair or extend character performance.

## Declare what must remain invariant before generation

Separate static identity, performance identity and intentionally changing state. For character work, invariants can include face/body identity, costume marks, proportions, gaze target, planted contacts, prop ownership, characteristic asymmetry, phrase timing and a specific gesture accent.

Then declare what is allowed to change: pose, camera, expression, material, lighting, background, secondary action or local detail. A generation system cannot be judged for "consistency" until the allowed and forbidden changes are explicit.

## Assign every conditioning input a role

Use reference images, poses, masks, depth, trajectories, keyframes or text prompts for named purposes. One image may be the subject identity anchor, another the composition anchor and another the material reference. Inspect whether unwanted properties leak between roles.

A text prompt should state concrete subject/action relationships, counts and spatial conditions that matter to the performance. Do not expect style adjectives to recover contact, gaze or acting structure that was never specified.

When a prompted segmentation mask selects a performance region, refine omitted or wrongly selected parts before local generation or reconstruction. Hair, hands, props and occluded limbs can be semantically important even when their pixels are uncertain.

## Treat reconstructed detail as a performance hypothesis

Diffusion super-resolution or face-specific reconstruction can invent detail. Compare the result against the source for facial geometry, expression, personal markers, eye direction, mouth closure and temporal consistency. A sharper face that changes the expression is a failed performance reconstruction.

Use face-specific priors only when that degree of alteration is appropriate to the task. Preserve access to the original/source frame so invented identity or expression can be detected rather than normalised into later stages.
## Control long-horizon drift around performance anchors

For a long generated span, separate stable-support regions, intended moving regions, camera motion and performance controls. Inspect early, middle and late checkpoints rather than comparing only the first and last frame.

Measure drift only against things intended to remain stable. Do not reward a frozen character simply because it scores well on consistency. Track the performed action separately from identity/support consistency.

Use authored temporal anchors where meaning or identity needs them:

- start and end performance states;
- contact poses;
- expression or phrase-turn states;
- gaze targets;
- prop handoffs;
- camera-relative silhouette keys;
- stable identity/material references.

When a span cannot hold the required relation, shorten it or add an anchor. Re-anchor with keyframes, identity references, pose/trajectory/depth constraints, stable-support compositing or a separately generated segment. Do not average drift across the shot and accept a local failure at the decisive beat.

## Separate camera drift from body drift

Generated motion can change framing while the character also changes pose. Track the camera/reference frame explicitly so a character is not "corrected" for movement caused by the generated camera. Contacts and gaze should be evaluated in the appropriate world, character or screen space according to the performance requirement.

## Keep generated acting editable

Treat generated motion as a candidate performance, not untouchable output. Convert or reconstruct useful handles when the job requires revision: key poses, masks, trajectories, depth, tracked contacts or a control cage. When reliable editing handles cannot be recovered, use the generated sequence as reference and rebuild the performance in a representation that can be directed safely.

For generated facial motion, compare phrase intention, coarticulation, closures, gaze and broader head/body phrasing. A lip-sync model can align mouth motion while still flattening the performance.
## Repair locally without erasing authored variation

Use masks or region conditioning only around the failed area when the surrounding performance is already useful. Preserve spatial and temporal context at the repair boundary so hands, hair, clothing or facial regions do not pop when the regenerated patch enters and exits.

When super-resolution, face restoration or texture reconstruction is applied to a sequence, compare adjacent frames for stochastic detail changes. Reduce reconstruction strength, increase conditioning, stabilise the input region or return to a deterministic reconstruction path when invented detail competes with expression or identity.

## Failure signatures and recovery

- **Identity drifts while the action remains plausible:** strengthen identity/static-support anchors without freezing the moving regions.
- **Correct face, wrong expression:** reduce reconstruction strength or use a source-preserving path; compare expression geometry and timing, not sharpness.
- **Generated contact floats:** add pose/contact anchors or rebuild the contact in an editable representation.
- **Gaze target wanders:** constrain or key the gaze relation at semantically important states.
- **Long shot degrades late:** split the span, add intermediate anchors or regenerate from a stable checkpoint.
- **Reference style leaks into identity/pose:** separate conditioning roles and weaken/remove the reference that carries the unwanted property.
- **Local repair pops:** expand temporal overlap/context or move the repair boundary away from a high-motion/high-identity event.
- **Sequence is consistent because it barely moves:** separate motion-intent evaluation from invariance/drift metrics.

## Completion checks

- [ ] Static identity, performance identity and intentionally changing attributes are separately declared.
- [ ] Every conditioning input has a specific role and unwanted transfer has been checked.
- [ ] Reconstructed face/body detail preserves expression, personal markers and temporal consistency.
- [ ] Long-horizon generation is inspected at meaningful checkpoints and performance anchors.
- [ ] Camera change is separated from character drift where relevant.
- [ ] Contact, gaze and phrase timing survive generation or are rebuilt explicitly.
- [ ] Generated performance remains editable enough for the required revision, or is treated as reference rather than final control data.
## Preserve persistent performance tracks through reconstruction

When a generated or reconstructed scene exposes tracks, motion groups or control handles, use stable identities for the performers and performance-critical parts across time. Detect dropouts, identity swaps and sudden reassignment before using those tracks to drive edits, retargeting or cleanup.

Separate camera motion from performer motion before fitting a correction. If a tracked hand appears to travel because the generated camera changed, correcting the hand in screen space can break its world-space contact. Where learned tracks remain uncertain, replace the critical relation with an explicit contact, pose, trajectory or control-cage handle instead of treating uncertain identity as authoritative.
