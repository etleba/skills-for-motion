# Secondary Action Emotion and Personality

> **Load when:** layer follow-through, facial/prop/cloth/gesture behaviour without competing with the primary action.

## Let secondary action follow primary intent

- Secondary motion should reinforce state, material, effort, or personality while leaving the primary action readable.
- Identify causal attachment: hair follows head acceleration, cloth follows body/air forces, gaze may lead or lag action, fingers settle after arm contact, breathing modulates posture.
- Different secondary systems need different lag, damping, amplitude, and frequency.

## Use temporal relationship deliberately

- Measure lead/lag when needed using aligned time series or event markers, but interpret it physically/performatively.
- Some performance cues lead the body - eyes/head/gaze can anticipate locomotion - while inertial attachments usually lag.
- Keep lag responsive to movement speed; a fixed frame offset can feel wrong across tempo changes.

## Express personality

- Characterise secondary motion through timing and amplitude relationships: restrained (small amplitude, quick settle), impulsive (short lag, fast onset, visible overshoot), precise (little overshoot, one clean settle), loose (long lag, wide amplitude, slow settle), nervous (small, quick, slightly irregular repeats), confident (unhurried lead, clean settle), heavy (long lag, low frequency, little overshoot) or buoyant (quick lift, soft overshoot, slow float to rest). Play two versions at speed and keep the one that viewers who have not seen the brief describe with the intended word.
- Use asymmetry and micro-recovery to avoid mechanical repetition.
- Do not add endless idle fidgets merely to keep the character 'alive'.

## Review hierarchy

- Temporarily disable secondary layers to ensure the primary performance still works.
- Then restore them and check whether attention moves to the intended place.
- At repeated cycles, look for synchronised loops that reveal procedural repetition.

## Failure modes to catch

- Giving every secondary system the same two-frame delay.
- Using constant fidgeting as personality.
- Letting hair/cloth/fingers steal the primary performance beat.
- Treating lead/lag estimation as a quality score.

## Deterministic aids

- `scripts/secondary_overlap.py`  -  Estimate lead/lag and coupling between primary and secondary motion channels using resampling and normalised cross-correlation.
- `scripts/arc_path_audit.py`  -  Measure authored joint/object path curvature, reversals and discontinuities.
- `scripts/spacing_chart.py`  -  Analyse spacing progression and timing accents from key positions.

## Completion checks

- [ ] Secondary systems have explicit causal/expressive roles.
- [ ] Lead/lag behaviour varies appropriately by system and tempo.
- [ ] Primary action remains readable when secondary action is present.

## Choose the source of secondary motion explicitly

A secondary channel can be hand-authored, derived from a primary track, simulated, audio-reactive or captured. Choose the source according to what relationship must remain legible.

- Hand-author when the secondary action carries a specific thought, joke or character decision.
- Use a damped follower when the relationship is mainly attachment, inertia and settle.
- Simulate when contact/material behaviour matters more than exact pose timing, but protect hero beats with authored constraints.
- Use audio features only when sound is genuinely the cause or useful timing evidence.
- Preserve capture when performer-specific timing/asymmetry is the value; clean technical noise selectively.

Do not mix these sources without deciding which one owns timing and amplitude.

## Separate transient detection from performed emphasis

A detected audio transient is a candidate event, not an instruction to move. Distinguish signed envelope changes from positive onset strength, then use threshold, local peak and minimum-separation logic appropriate to the source when event detection is actually useful.

The performance decision comes afterward: accent only the events that support a gesture, impact, facial response or rhythm. Sustained or noisy material can create many numeric peaks that should not repeatedly retrigger a visible action.

## Tune followers against tempo and attachment

For a damped secondary follower, stiffness and damping determine lag, overshoot and settle together with the update interval. Compare starts, reversals and stops, not only steady travel. If the character changes tempo substantially, a fixed frame delay is usually the wrong model.

When the follower is physically attached, preserve contact/attachment before style. When it is expressive rather than physical, permit anticipation or deliberate counter-motion instead of forcing every channel to lag.

## Additional completion checks

- [ ] Each secondary channel has an explicit source and timing owner.
- [ ] Audio events are selected by performance meaning after detection, not mapped automatically.
- [ ] Follower response has been checked through starts, reversals and stops at the actual update rate.
- [ ] Captured secondary motion preserves performer-specific accents unless a bounded correction is justified.
## Keep surface and groom response attached to the performance

Grain, fibres, hair direction and groom clumps should follow the material's construction and deformation rather than sliding independently over the character. When the body bends or twists, inspect whether surface orientation still supports the form.

Organise hair or fur into useful clump scales, gaps and silhouette breaks before adding micro variation. Tune its secondary motion against head or body acceleration, attachment stiffness and damping. If the groom becomes the strongest moving texture at shot scale, reduce high-frequency response before weakening the primary performance.

For volumetric or ethereal forms, use camera-dependent silhouette support only where the performance loses hands, face or contact. Preserve the soft volume elsewhere. Secondary treatment should clarify the acting, not replace the character's material identity.