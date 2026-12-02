# Performance Polish and Review

> **Load when:** review arcs, spacing, contacts, twinning, drift, continuity and emotional clarity under real playback.

## Polish in dependency order

- Fix intent, pose readability, balance/contacts, timing, arcs, and overlap before micro facial/finger polish.
- Do not hide a weak acting beat with secondary detail.
- Preserve successful rough timing when smoothing curves; polish should clarify, not sterilise.

## Inspect trajectories and contacts

- Trace hands/feet/head/root arcs, planted contacts, spacing, and intersection with props/environment.
- Look for tiny reversals, hitches, IK pops, gimbal/space-switch jumps, and foot skating.
- Use metrics to locate suspicious frames, then review visually.

## Review performance at multiple scales

- Watch the shot repeatedly at speed, then frame-step only to diagnose.
- Check silhouette/pose at thumbnail scale and facial nuance at delivery scale.
- Review with audio muted and image hidden/audio-only for dependency diagnosis.

## Finish with continuity and handoff

- Check shot boundaries, preceding/following action, camera cuts, and edit handles.
- Ensure rig/cache/bake output matches the approved take.
- Record unresolved creative choices separately from mechanical defects.

## Failure modes to catch

- Smoothing curves until all accents disappear.
- Polishing fingers before fixing body intent.
- Approving contacts from keyframes without checking in-between drift.
- Changing timing after cache/bake without reconforming downstream work.

## Deterministic aids

- `scripts/spacing_chart.py`  -  Analyse spacing progression and timing accents from key positions.
- `scripts/arc_path_audit.py`  -  Measure authored joint/object path curvature, reversals and discontinuities.
- `scripts/secondary_overlap.py`  -  Estimate lead/lag and coupling between primary and secondary motion channels using resampling and normalised cross-correlation.

## Completion checks

- [ ] Intent/timing/mechanics are approved before fine polish.
- [ ] Contacts/arcs are reviewed over full playback.
- [ ] Delivered cache/bake matches the approved take.

## Diagnose by representation before polishing

A visible hitch can originate in animation keys, rig/space switching, simulation, capture cleanup, generated interpolation, rotoscope, compositing or editorial timing. Identify the representation that first introduces the defect before smoothing the final curve.

Use this order when the cause is unclear:

1. compare the approved blocking/performance intent;
2. inspect root/contact/gaze and major pose timing;
3. isolate rig, capture, simulation or generated layers;
4. inspect frame-level drawing/rotoscope changes where applicable;
5. inspect comp/matte/edge treatment;
6. verify the exact edit/timebase and delivery result.

A downstream patch can hide one frame while leaving the causal defect available to recur.

## Review frame-by-frame and rotoscoped performance as authored motion

When drawing sequentially, distinguish intentional boil from accumulated pose/shape drift. Preserve the contact, silhouette and acting landmarks that define the performance, while allowing line/material character to remain alive.

For rotoscope or paint cleanup, decide which source facts survive and which are stylised. Establish joints, silhouettes, contact points, occlusion ownership and key contours before propagation. Explicitly key topology/ownership changes rather than forcing interpolation through a crossing or reveal.

If temporal cleanup removes authored line energy or acting accents, restore the local variation instead of applying uniform stabilisation. Keep a reversible link to the unpainted/source reference when further correction is likely.

## Review generated or reconstructed performance through time

Inspect early, middle and late states plus decisive performance anchors. Separate intended motion from identity drift. Check gaze, contact, expression, proportions and characteristic asymmetry, and do not accept a coherent single frame as evidence of coherent acting.

When a generated span fails locally, repair or re-anchor the smallest useful region/span. If the system cannot maintain the required relationship, shorten the generated section or rebuild the performance in an editable representation.
## Review the final composite, not only the animation layer

Effects, masks, depth treatment, colour spill, texture reconstruction and output sampling can erase or distort performance after the motion is technically unchanged. Review the delivered composite for contact visibility, facial readability, silhouette, edge colour and motion blur. Start this on blocking, not only on approved animation: render the hardest contact, close-up and fast passage through the real comp, or a stand-in with the same mattes, blur and edge treatment, so a lost contact or muddied face is found while the pose can still change; keep the comp adjustments as controls (masks, density, despill) rather than baking them in.

If a character edge becomes contaminated after keying, separate matte quality from despill and transparent-edge colour. A clean alpha does not guarantee clean hair, cloth or translucent boundaries. Correct the comp operation without changing the underlying acting unless the final image still requires a staging adjustment.

## Recheck acting after editorial change

A changed cut can move the visible setup, anticipation, reaction or settle. Compare the exact new range with the previous performance intent. Retimes require rechecking spacing, lip sync, secondary dynamics and contact duration rather than merely remapping frame numbers.

At each edit boundary inspect the incoming/outgoing action, gaze, pose, audio relation and handles. A performance that was coherent in the old cut can become causally reversed when a reaction appears before its trigger.

## Additional completion checks

- [ ] The earliest representation responsible for each defect was identified before correction.
- [ ] Frame-by-frame or rotoscope cleanup preserves intentional line/performance variation.
- [ ] Generated/reconstructed performance is reviewed at meaningful temporal anchors.
- [ ] The final composite preserves contact, face, silhouette and edge treatment.
- [ ] Editorial trims/retimes have been rechecked for causal order, lip sync, spacing and secondary response.
- [ ] Final polish retains the distinctive timing and asymmetry approved in blocking.
## Treat physical frame-by-frame capture as a performance system

For replacement, puppet or object performance, establish camera/lens/focus/exposure, stage geometry, registration marks, lighting references and exposure cadence before the take. Shoot stable holds and extreme-position tests so camera/artwork drift can be distinguished from intentional movement.

Plan which components are replaced or held on each frame. Preserve registration where a part is meant to stay fixed, but do not stabilise away deliberate boil or handmade variation. Check seams, replacement access and contact under the actual capture camera and light.

Directional motion lines or drawn effects should follow the action path and reinforce its destination or impact. Control their attachment, lifetime, density and occlusion so they do not point against the performance or become a separate focal action.

## Protect performance when detail is reconstructed

When coarse/fine decomposition or local texture reconstruction is used on a character, keep expression geometry and identity-bearing boundaries separate from surface detail. Edit the intended frequency/detail band, then reconstruct and compare the moving face/body so texture cleanup does not alter the perceived expression or contact.
## Choose pose-first, sequential or hybrid construction deliberately

Use pose-first animation when storytelling keys, contacts and timing constraints must be fixed early. Use sequential drawing when evolving shape, texture or physical discovery is part of the performance. Combine them when structured action needs locally discovered frame-to-frame detail.

In sequential work, monitor accumulated proportion, contact and timing drift. In pose-first work, do not let interpolation erase useful asymmetry or line energy. The choice is about what must remain controlled versus what is valuable to discover while making the motion.
