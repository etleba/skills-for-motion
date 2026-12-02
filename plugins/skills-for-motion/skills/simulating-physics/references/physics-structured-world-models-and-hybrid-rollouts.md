# Physics-Structured World Models and Hybrid Rollouts

> **Load when:** learned residual dynamics, physics-corrected world models, neural scene dynamics, hybrid solver+model rollouts or invariant-aware evaluation of learned simulation.

Use this when learned dynamics, neural residuals, Gaussian-scene motion models, surrogate simulators, or world models are proposed as part of a motion-design simulation pipeline.

## Decision boundary

A learned rollout is not a substitute for a solver merely because it predicts plausible next frames.

Choose among three architectures:

### 1. Pure physical solver

Use when conservation, contact, constitutive behaviour, scale, reproducibility, or extrapolation outside the training distribution is central.

### 2. Pure learned model

Use when the task is deliberately perceptual/stylised, the operating distribution is narrow and well covered, and physical invariants are not contractual.

### 3. Physics + learned residual / controller

Use when a physical baseline supplies state structure and invariants while a learned model supplies unresolved detail, model-error correction, control, or acceleration.

For most production motion-design problems that need both editability and learned richness, the hybrid route is the safest default to investigate.

## State-transition decomposition

Write the rollout explicitly:

`x[t+1] = F_phys(x[t], u[t], p) + R_theta(x[t], u[t], context)`

where:

- `F_phys` is the known or approximate physical update;
- `u` is authored control;
- `p` is interpretable physical parameter state;
- `R_theta` is a learned residual.

This decomposition makes it possible to ask whether the learned component is correcting model error or replacing the governing dynamics entirely.

For object-level neural animation, the same idea can be applied to reconstructed scene primitives: maintain explicit object/motion state, then let a learned residual model appearance-scale or unresolved deformation.

## What the residual is allowed to change

Define an invariant envelope before training or inference. Examples:

- total mass is unchanged;
- collision separation may not become negative beyond tolerance;
- planted contact stays within a drift threshold;
- object identity cannot swap;
- joint limits remain valid;
- material parameters remain within calibrated bounds;
- momentum/energy error stays within a task-specific envelope;
- authored event order remains fixed.

A residual that violates the invariant envelope is a failed candidate even when it lowers an image or trajectory loss.

## Teacher-forced accuracy is not rollout stability

One-step prediction quality can hide compounding error.

Evaluate:

1. one-step residual magnitude;
2. multi-step state drift;
3. invariant drift;
4. sensitivity to perturbations;
5. out-of-distribution parameter behaviour;
6. event timing and contact correctness;
7. perceptual fidelity at the final viewing condition.

Use long enough horizons to expose accumulating error. For chaotic systems, report distributions or ensembles rather than pretending one trajectory is authoritative.

## Physics-corrected learned models

Recent work on physics-corrected residual world models and physics-structured neural dynamics reinforces a useful design pattern: let the model learn what the coarse solver does not explain, while retaining explicit state structure. This is an engineering pattern, not a blanket claim that hybrid models always outperform either component.

The benefits are strongest when:

- a reasonably good baseline solver exists;
- observations expose systematic model error;
- the residual operates in a bounded regime;
- invariants can be checked;
- rollout error can be measured against withheld sequences or higher-fidelity simulation.

## Art direction

The control objective may intentionally violate real-world physics. Keep that visible.

A useful hierarchy is:

1. **hard invariant**: cannot be violated;
2. **authored event**: desired beat/contact/arrival/shape;
3. **physical preference**: plausibility/energy/contact quality;
4. **learned prior**: distributional naturalness/detail;
5. **surface polish**: render-specific appearance.

Optimisation can then trade lower tiers without silently sacrificing higher ones.

## Deterministic audit

Use `scripts/hybrid_rollout_audit.py` on explicit baseline, hybrid and optional target state sequences. It reports:

- RMSE to target when target exists;
- hybrid change relative to the physical baseline;
- accumulated state drift;
- per-channel maximum error;
- invariant-bound violations supplied in the input contract.

The audit does not prove model quality. It reveals whether the learned residual improved the declared objective without hiding structural damage.

## Failure modes

**Residual takeover**  
The learned term becomes larger than the physical update and effectively replaces the model. Measure residual-to-baseline scale and constrain it if necessary.

**Short-horizon deception**  
One-step metrics improve while long rollouts diverge. Evaluate the real production horizon.

**Invariant leakage**  
A visual loss rewards results that violate contact, mass, topology, or event constraints. Gate invariants before aggregate scoring.

**Training-distribution lock-in**  
The model fails after parameter, scale, camera, material or forcing changes. Test deliberate perturbations.

**Non-reproducible stochastic detail**  
A generative residual changes important events between runs. Freeze seeds where reproducibility matters and evaluate ensemble behaviour separately.
