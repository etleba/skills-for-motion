# Learned Surrogates and Hybrid Physics

> **Load when:** learned simulation surrogates, residual physics, learned detail, rollout models or hybrid physics+ML execution.
## Choose what learning replaces

- Learned surrogate may approximate expensive solver, closure/subgrid term, residual correction, collision/contact model, parameter mapping or perceptual output.
- Keep physical baseline when it supplies conservation/stability/interpretability worth preserving.
- Do not replace a validated solver with ML solely for novelty.

## Represent state and conditioning

- Inputs should include state/history, geometry/material, controls/boundaries and units required to predict evolution.
- Use equivariant/invariant representations when coordinate symmetries matter.
- Train/validate across the operating parameter domain.

## Hybridise safely

- Physics rollout + learned residual/correction can preserve broad structure while adding detail/speed.
- Project/clamp learned outputs to hard invariants where appropriate.
- Track error accumulation in rollout, not one-step loss only.

## Validate distribution shift

- Test longer horizons, unseen parameter combinations, extreme contacts and perturbations.
- Compare against solver/baseline and monitor conservation/invariants.
- Fallback to physical solver when confidence/domain checks fail. Make the check concrete: record the parameter ranges and horizon the surrogate was tested over, give each contractual channel `min` and `max` bounds under `invariants` in `scripts/hybrid_rollout_audit.py`, and treat the first frame listed in its `invariant_violations`, or the first input outside the tested ranges, as the switch point. From the last frame that passed, continue that stretch with the physical baseline, blend back to the learned term over enough frames to hide the change, and audit the stretch again. For the perturbation test, rerun the baseline and the hybrid from slightly changed initial states or parameters inside the supported range and audit each pair.

## Hybrid rollout design

A common hybrid form is

\[
x_{t+1}=F_{\text{physics}}(x_t,u_t)+g_\phi(x_t,u_t,\mathcal G),
\]

where \(g_\phi\) predicts a residual, closure term or correction. Keep residual magnitude/invariants monitored so the learned term cannot quietly replace the physical model. Projection onto constraints or conservation-aware architecture may be appropriate for hard requirements.

Evaluate one-step error, multi-step rollout error, invariant drift, stability under perturbation and parameter-domain coverage separately. A fast model with low average one-step loss can still be unusable for animation if long rollout explodes.

## Failure modes to catch

- Good one-step error but unstable long rollout.
- Surrogate trained on narrow range used outside it silently.
- Learned residual violates hard constraints.
- No physical/baseline comparison.

## Completion checks

- [ ] Learned component role/operating domain explicit.
- [ ] Long-horizon/invariant tests performed.
- [ ] Fallback/baseline exists for out-of-domain cases.

## Compare hybrid state channel by channel

Before judging a learned residual, declare the state channels it may alter and the units/normalisation used for each. Position, angle, density and energy should not be collapsed into one raw RMSE unless a deliberate normalisation gives that aggregate meaning.

Use `scripts/hybrid_rollout_audit.py` to compare aligned physical-baseline and hybrid state sequences per channel, with optional target sequences and channel bounds. It reports hybrid change relative to the baseline, target error where supplied and invariant violations represented as channel limits.

That audit does not execute the learned model or prove a physical invariant that is absent from the state contract. Contact, topology, conservation and event order need explicit state/measurements if they are contractual.

When the physical baseline is static or nearly static, avoid ratios that divide residual change by baseline travel. The audit does emit one per frame, `state_delta_to_baseline_step_ratio`, and leaves it null only when the baseline step is at or below 1e-15, so a baseline that barely moves still gives a huge, meaningless ratio: read that ratio only where the baseline is clearly moving. Beside it the audit reports `hybrid_state_delta_norm` and `baseline_step_norm`; those frame norms combine every channel, so use them only for channels in compatible units or after normalising, and judge each channel by its `hybrid_vs_baseline_max_abs` and `hybrid_vs_baseline_rmse`. Report the absolute hybrid deviation and the actual target/invariant metrics instead of the ratio. A learned correction may be useful even when the physical baseline has zero motion, but its scale must still be bounded by the authored state semantics.
