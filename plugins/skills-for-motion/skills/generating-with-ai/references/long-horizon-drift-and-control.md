# Long-Horizon Drift and Control

Use this reference when generated video is extended, looped or controlled over enough time that identity, scene geometry, camera or motion can accumulate drift.

## Separate what should stay fixed from what should move

Divide the shot into three sets:
- **static support invariants:** identity-bearing regions, background structures, fixed props, text, material markers or world geometry expected to remain stable;
- **dynamic regions:** subjects, cloth, particles, performance, lighting or other motion intended to change;
- **camera state:** viewpoint, projection and trajectory, which can make static world regions move in image space without being scene drift.

Never measure all frame-to-frame change as one drift score. A model that freezes the intended motion is not successful merely because static regions remain similar.
## Review at temporal checkpoints

Inspect early, middle and late checkpoints plus known hard events. For each checkpoint compare:
- stable anchors against their intended state;
- dynamic motion against the required action/event;
- camera against the authored trajectory;
- counts, topology and relationships;
- accumulated text/logo/material change;
- continuity into the next checkpoint.

`scripts/long_horizon_drift_metrics.py` operates on explicitly labelled static, dynamic and camera tracks. It reports measured displacement/path properties only; interpretation remains tied to the authored role of each track.

A stable feature can disappear through occlusion or leave frame. Mark such visibility changes explicitly rather than converting missing observation into infinite drift.
## Correct the first divergence

When drift appears:
1. find the earliest checkpoint/frame where the protected relation becomes wrong;
2. determine whether the cause is identity/reference weakness, missing geometry, camera ambiguity, accumulated dynamics or an output artefact;
3. re-anchor or add the appropriate track/depth/mask/key state;
4. shorten the regenerated segment when long recursive context is the failure source;
5. composite or reconstruct a stable explicit element when the generator cannot retain it;
6. rerun the difficult boundary and later checkpoints.

Do not continuously strengthen every condition. Overconstraint can freeze desired motion, flatten secondary action or produce abrupt corrections.

## Learned dynamics and hybrid rollouts

When a learned component predicts motion, give it a defined role: surrogate, residual, detail, estimator or controller. Compare multi-step behaviour with the physical baseline/target and actual event requirements, not only one-step error.

Bound which state it may alter. Contact, mass, conserved quantities and discrete identity may need explicit projection or a higher-fidelity simulator. Outside the supported operating region, fall back instead of extrapolating a plausible but structurally invalid rollout.
## Robustness across stochastic conditions

When seed or sampling variation is material, inspect more than one run across the initial conditions or controls that can change the decision. Preserve distributions of failure/event timing and important shape/trajectory spread rather than reporting only an average.

A reproducible seed can recreate one selected run when the backend supports it. It does not prove robustness, and a nondeterministic backend can still vary despite recorded settings.

For retimed cached or learned motion, distinguish sampling the existing state at a new source time from resimulating under changed dynamics. Update velocity/motion-blur interpretation and handle unavailable source state explicitly. Sample the cached state at the new source time when the retime keeps the same events, contacts and topology and states exist at the times needed; resimulate when the retime changes forces, contacts or topology, and where no state exists at a needed time, report the gap instead of filling it with a guess.

Stop long-horizon work when stable and dynamic roles remain distinguishable, the intended action survives the full duration, camera motion is not misdiagnosed as scene drift, and any unsupported extrapolation or stochastic failure range is explicit.