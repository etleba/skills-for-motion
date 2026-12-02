# Differentiable Rendering and Inverse Graphics

> **Load when:** optimising bounded scene parameters from target images, silhouettes, landmarks, trajectories or render-space objectives.
## Formulate an inverse problem

- Define scene parameters θ (geometry, pose, camera, material, light, texture) and image/feature observations with an objective L(render(θ), target).
- Choose differentiable parameters and priors/regularisers; many inverse problems are underdetermined.
- Use multi-view/temporal/geometry constraints where one image cannot identify a unique solution.

## Choose renderer/gradient strategy

- Rasterisation-based differentiable renderers are efficient for mesh visibility/shading objectives; differentiable path tracers support richer light transport at greater cost/variance; analytic/custom differentiable projections can solve narrow tasks.
- Handle discontinuous visibility/occlusion gradients carefully.
- Verify gradients numerically on small fixtures when implementing custom objectives.

## Optimise robustly

- Initialise near plausible solution when the landscape is highly nonconvex.
- Use parameter transforms/bounds and multi-scale losses.
- Separate perceptual/image losses from geometric/physical regularisation so a visually similar but invalid scene is not accepted silently.

## Use inverse graphics as a design tool

- Fit camera/path/material/shape to desired rendered constraints, then keep the recovered editable parameters.
- Do not substitute differentiable optimisation for art direction; objectives encode only what was written.
- Validate recovered scene from views/times not used in fitting.

## Objective design

A typical inverse-rendering problem minimises

\[
\theta^\*=\arg\min_\theta \sum_k w_k L_k(R(\theta), y_k)+\lambda\,\Omega(\theta),
\]

where \(R\) is the differentiable renderer, \(y_k\) are observations or target features, and \(\Omega\) encodes priors such as smooth geometry, bounded material values or camera plausibility. Pixel losses alone often permit compensation: light can explain material, geometry can explain camera error, and texture can hide geometry. Use multi-view/temporal losses and explicit parameter priors to reduce these degeneracies.

Check custom gradients with finite differences on small scenes. Visibility boundaries, hard rasterisation, discrete topology changes and contact-like events can make gradients sparse/discontinuous; use softened visibility, alternative parameterisation, coarse-to-fine fitting or derivative-free stages where justified.

## Failure modes to catch

- One image objective used to infer unconstrained full 3D truth.
- No regularisation, allowing degenerate geometry/material compensation.
- Gradient trusted without finite-difference sanity check.
- Optimised render score accepted despite unusable editable scene.

## Completion checks

- [ ] Variables/objectives/priors are explicit.
- [ ] Gradient/optimisation stability is validated.
- [ ] Recovered scene generalises to held-out view/time/constraint.

## Bound the solve before optimising

Turn the desired visual change into a small parameter vector whose members have explicit units, bounds and ownership. Freeze camera, geometry, light or material values that are already known rather than allowing one subsystem to compensate for another.

Define objective terms separately. Examples include silhouette overlap, landmark distance, projected size, depth order, edge alignment, material/light residual, temporal trajectory error and collision or identity constraints. Normalise terms to comparable scales before weighting them, and keep hard constraints outside a compensating weighted score where violating them would invalidate the solution.

Use several structurally different initialisations when the problem has scale-depth, light-material or visibility ambiguity. A single converged solution is weak evidence when another parameter combination can explain the same pixels.

## Choose the search route from the objective surface

Use gradients when the active parameter-to-image path is sufficiently differentiable and the backend supplies trustworthy derivatives. Visibility changes, discrete topology, contact and hard thresholds can make gradients absent, biased or misleading.

When gradients are unreliable, use bounded repeated evaluation: coarse grids or stochastic samples for low-dimensional exploration, coordinate or derivative-free search for irregular objectives, and surrogate-guided search when each render is expensive. Preserve multiple non-dominated candidates when competing objective terms encode real trade-offs.

Do not infer that one optimiser is universally superior. Search strategy follows parameter count, render cost, discontinuity, noise and the required evidence about alternatives.

## Fit trajectories rather than independent frames

For motion, optimise a compact temporal representation such as spline controls, camera-rig parameters, key poses, deformation coefficients or a physical control vector. Independent per-frame fitting can lower image error while creating drift, jitter or impossible transitions.

Add velocity, acceleration, control-change or smoothness terms only where the intended motion needs them. Protect authored impacts, holds and direction changes from a regulariser that would erase them.

Validate on held-out frames or viewpoints and inspect the recovered parameter changes themselves. If a lower image loss requires implausible focal length, inverted geometry, impossible material values or identity drift, reject the solution rather than celebrating the objective.

## Use a bounded local fit when the forward model can be linearised

For a small inverse problem whose measured terms can be expressed as weighted linear functions of bounded scene parameters, `scripts/bounded_linear_inverse_fit.py` performs coordinate-descent fitting with per-parameter bounds, priors and regularisation. Inspect every term residual rather than only the summed loss.

This is useful for calibration-like subproblems, local trajectory fitting or a linearised step inside a larger solver. It is not a substitute for a renderer when visibility, projection, material/light transport, collision or other nonlinear relationships determine the objective. In those cases use the actual forward backend, retain the same decomposition/bounds discipline, and validate held-out views or times.
