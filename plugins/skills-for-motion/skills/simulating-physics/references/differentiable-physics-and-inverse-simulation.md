# Differentiable Physics and Inverse Simulation

> **Load when:** inverse simulation, differentiable physics, parameter estimation or optimisation of forces/materials/controls against target trajectories or events.
## Define inverse objective

- Choose parameters/controls θ (material constants, forces, initial state, geometry, actuator/trajectory) and observations/targets.
- Objective can combine state/trajectory/image/perceptual terms plus physical/regularisation constraints.
- Identify non-identifiability; multiple parameter sets may explain one observation.

## Differentiate the simulator

- Adjoint/autodiff/implicit differentiation/fd gradients have different memory/stability/discontinuity tradeoffs.
- Contact, fracture, topology changes and discrete events can make gradients discontinuous/unstable.
- Verify gradients on small fixtures.

## Optimise with constraints

- Bound/transform parameters to physical/stable ranges.
- Use multi-start/coarse-to-fine when nonconvex.
- Keep hard invariants/contacts as constraints when a soft loss would accept invalid solutions.

## Validate recovered solution

- Run forward simulation on held-out times/conditions.
- Check recovered parameter plausibility and sensitivity.
- Do not claim unique physical inference from visual fit alone.

## Inverse-simulation mechanics

For rollout \(x_{t+1}=F(x_t,u_t,\theta)\) and objective \(J=\sum_t L(x_t,u_t)\), gradients may be obtained by reverse-mode differentiation/adjoints through the rollout or implicit differentiation through converged solves. Long horizons can produce exploding/vanishing sensitivities; checkpointing, truncated horizons, multiple shooting or receding-horizon optimisation may help.

Contact/fracture/discrete events are nonsmooth. Do not silently replace the real problem with smooth physics unless the approximation is acceptable. Validate optimised controls/parameters in the original forward simulator and under small perturbations.

## Failure modes to catch

- Single image used to uniquely infer many material/force parameters.
- Autodiff gradients trusted through discontinuous contact without checks.
- Optimiser exploits invalid negative/stiffness values.
- Training/objective interval fits but held-out rollout diverges.

## Completion checks

- [ ] Inverse variables/objectives/priors explicit.
- [ ] Gradients sanity-checked.
- [ ] Recovered parameters/rollout validated beyond fitted observations.

## Fit in stages so identifiability remains visible

Do not release every parameter at once. Start with the smallest set that can causally explain the observed difference, fit it against the most informative observations, then unlock additional parameters only when the residual structure shows they are needed.

A practical inverse pass is:

1. declare the forward simulator, initial/boundary conditions and observations;
2. fix every quantity that is already measured or set by the shot (scale, camera, gravity, a known mass), then choose bounded variables for the rest, with units and priors or regularisation where appropriate;
3. decompose the objective into trajectory, event, contact, image/perceptual and regularisation terms, and normalise each term by a tolerance or reference magnitude so a change of units cannot let one term swamp the others;
4. identify hard constraints that cannot be traded against the objective;
5. choose a gradient, grid/random/LHS, coordinate, evolutionary or surrogate-guided route from response smoothness and evaluation cost;
6. run multiple starts or deliberately different initial hypotheses when non-identifiability is plausible;
7. inspect each objective component and the actual motion, not only total loss;
8. validate the selected parameters on held-out times, initial states or forcing conditions;
9. perturb the result to determine whether the claimed parameter is actually constrained by the observations.

If several parameter sets produce materially equivalent observed motion, preserve that ambiguity. The inverse operation has found an equivalence class for the available evidence, not a unique physical truth. When step 9 shows a parameter the observations barely constrain (the loss hardly moves when it is perturbed), fix it at its measured or authored value and refit the rest, or report its range instead of one value. When the held-out times or conditions diverge while the fitted interval matches, the fit has absorbed another cause: take the compensating parameter out of the free set (step 2), add the failing condition to the fitting observations, refit, and validate again on a new held-out condition.

For derivative-free inverse fitting, `scripts/inverse_parameter_search.py` runs grid, random, Latin-hypercube, coordinate, evolutionary or surrogate-guided (`bayesian`) search. It can use a local polynomial stand-in, or a command objective that runs the production simulator for each candidate and reads back its loss, recording crashes and infeasible results as such. Run several seeds or starting points when non-identifiability is plausible, and compare the top candidates' motion, not only their losses. It is not a differentiable simulator: gradient-based or adjoint fitting needs an external backend that differentiates the actual dynamics.
