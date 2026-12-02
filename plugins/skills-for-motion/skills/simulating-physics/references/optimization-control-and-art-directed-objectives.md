# Optimisation Control and Art Directed Objectives

> **Load when:** guide forces, target constraints, event-time objectives, black-box search, differentiable control or multi-objective art direction.
## Write objectives around perceptual/physical events

- Examples: hit target at time, preserve silhouette, avoid obstacle, maintain contact, achieve splash shape, minimise jerk/energy, match reference trajectory.
- Separate hard constraints from soft costs.
- Normalise/weight heterogeneous costs carefully; inspect Pareto alternatives.

## Choose control variables

- Forces/impulses, actuator trajectories, initial state, material parameters, guide fields, constraints or timing.
- Use parameterisation that keeps optimisation stable and editably meaningful.
- Bound controls and smoothness where real implementation requires it.

## Optimise robustly

- Gradient methods when differentiable/reliable; derivative-free/evolutionary/search for discontinuous/black-box objectives; MPC/receding horizon for feedback.
- Use multi-start and sensitivity analysis.
- Do not allow optimiser to exploit missing physics or renderer loopholes.

## Review authored result

- Check objective components and actual motion.
- Compare with simpler manual/baseline approach.
- Keep human art direction for qualities not encoded.

## Multi-objective control

Keep hard constraints outside a weighted aesthetic score whenever violating them is unacceptable. For soft objectives \(J_i\), inspect the Pareto frontier or normalised component values; weights should reflect an authored trade-off, not conceal it.

Trajectory/control parameterisation strongly shapes optimisation. Splines, impulses, low-frequency force bases or key controls can make the search tractable and editable compared with optimising every state at every timestep. For black-box/discontinuous simulations, derivative-free search may be more reliable than noisy pseudo-gradients.

## Failure modes to catch

- One arbitrary weighted score hides unacceptable tradeoff.
- Optimiser finds physically invalid loophole.
- Control parameterisation too high-dimensional/noisy.
- Good metric but bad visual causality.

## Completion checks

- [ ] Hard/soft objectives and controls explicit.
- [ ] Tradeoffs/sensitivity reviewed.
- [ ] Final motion satisfies both encoded constraints and perceptual intent.

## Preserve event structure in the objective

When the authored requirement is an event, encode the event rather than only a framewise average. Useful terms include arrival time, first contact, compression peak, splash extent, population maximum, release order, settle interval and silhouette at a decisive time.

Separate hard requirements from soft preferences. A required contact or forbidden penetration should not become merely one more weighted aesthetic term if the optimiser is allowed to violate it for a small gain elsewhere. Gate it in the evaluator instead: measure the relation on every candidate and print `"feasible": false` when it fails, which `scripts/inverse_parameter_search.py` records as infeasible and never lists in `top_candidates`. For soft terms, normalise values into comparable decision ranges and inspect the individual components as well as the aggregate score. Score each event at its own frame (first contact, the compression peak, the population maximum, the settle) as its distance from the authored target divided by the tolerance the beat allows, such as frames of timing error over the frames the beat can move, so that 1 means just acceptable on every term. Keep secondary motion (dust, cloth follow-through, small debris) out of the first search, then add it as separate soft terms reported on their own, so it can be dropped without moving the required relations or the main events. Check the chosen parameter set by reading its measured event frames and extents against their targets in its own cache on the real simulator, not only its loss.

Retain several feasible candidates when their trade-offs differ materially. A single scalar optimum can hide a useful alternative with slightly worse numeric score but cleaner causality, simpler controls or safer robustness.

## Choose the bounded search from cost and response structure

Use the simplest search whose assumptions match the response:

- **Grid search:** enumerate a small low-dimensional Cartesian grid. It is exhaustive only over the tested points and becomes expensive exponentially with dimension. The script spaces each parameter's `steps` values evenly from `min` to `max`, ends included, and refuses a grid whose product of `steps` exceeds `max_evaluations` rather than cutting it short, so keep it to two or three parameters, with steps no wider than the smallest parameter change that visibly changes the result. Keep the `top_candidates` (up to ten feasible results with their parameters) as the alternatives. If the best sits on an edge of the grid, the optimum may lie outside it: widen that bound where the physics allows and rerun; if the best and the next candidates are neighbours with similar losses, rerun a finer grid over the cells around them; if the good candidates are scattered, the response is rough at this spacing, so move to random or Latin-hypercube sampling. Check the winner by evaluating it and its immediate grid neighbours on the real simulator through the command objective: a winner whose neighbours are much worse sits on a narrow peak that small changes in the shot will knock off.
- **Random search:** sample the declared distributions under a fixed budget/seed. It can cover important dimensions better than a dense grid when only some variables matter, but untested regions remain unknown. The script draws each parameter uniformly between its `min` and `max` (`evaluations`, `seed`); for any other distribution, build the samples elsewhere. Read the best sample as a lead, not a result: sort the samples per parameter and look for empty stretches of a range, compare `feasible_evaluations` with `infeasible_evaluations` (a large infeasible share means the bounds include crashing regions), and if the best sits near a bound or in a thinly sampled region, add samples there or switch to Latin hypercube, which guarantees each range is covered, then refine around the best with coordinate search. A second seed that lands on a different best means the budget is too small to name an optimum.
- **Latin hypercube:** stratify each continuous marginal range into equal-probability bins and sample one value from each bin. It improves marginal coverage but does not enumerate all interactions. Keep the design intact when reading results: run every one of the `evaluations` points (a `max_evaluations` below that cuts the design, and `budget_exhausted: true` in the result says it happened), and keep a crashed point as an infeasible cell of the design rather than dropping it, because a design with holes no longer covers each range evenly. Because it does not enumerate combinations, follow it with a small factorial on the two or three parameters that matter (see `references/uncertainty-ensembles-and-reproducibility.md`) or with coordinate search from the best point when the best candidates line up along a diagonal or the response seems to depend on a pair of parameters.
- **Coordinate search:** vary one coordinate around the current candidate, accept an improvement and revisit coordinates while shrinking the local step. It is cheap and editable but can stall on coupled directions/local minima. The script takes `passes` (default 10) and `step_fraction` (default 0.25 of each range, halved after a pass with no improvement), starts from each parameter's `initial` and visits the parameters in the order listed. If it stalls, correct in this order: rerun from a different `initial` or list the parameters in a different order; combine two coupled parameters into one (for example their ratio or sum); then switch to evolutionary or `bayesian` search. Validate a win or a stall the same way: run from at least two different starting points, and if they finish at different places or at different losses the response has coupled directions or several minima, so compare with a random or Latin-hypercube run of equal budget and keep the better.
- **Evolutionary search:** maintain a population, retain strong feasible candidates and generate bounded mutations/crossovers. It handles rough/mixed responses but uses many evaluations and does not prove global optimality. The script takes `population` (default 20, at least 4), `generations` (default 10) and `mutation_fraction` (default 0.1, the spread of a Gaussian mutation as a fraction of each parameter's range), starts from random points within the bounds and keeps the best quarter of each generation (at least two) as parents, so it spends at most `population` times `generations` evaluations; set `max_evaluations` to match. If the `top_candidates` are all nearly the same, diversity has collapsed: raise the population or the mutation fraction; if the best loss swings from generation to generation, lower the mutation fraction. The script ranks one scalar loss, so to keep alternatives that trade objectives differently, rerun with a different weighting and keep the best feasible candidate from each run. Validate with two seeds: runs that end in different places show several basins, to be reported as alternatives, and the winner still has to be checked on the real simulator and held-out conditions.

Use `scripts/inverse_parameter_search.py` for these five bounded strategies, plus the surrogate-guided `bayesian` mode described below. It provides seeded runs and hard evaluation budgets. Each candidate is evaluated either by a local polynomial response model, useful for search mechanics and small studies, or by a command objective that runs the real simulator, described below. The script does not measure trajectory, contact or silhouette objectives itself; the evaluator program does.

## Use surrogate-guided search only when evaluations are genuinely expensive

For Bayesian or other surrogate-guided optimisation, fit a surrogate to the real evaluated parameter/response pairs, use its uncertainty and predicted objective to choose the next candidate, evaluate that candidate on the actual solver, then update the surrogate. Encode infeasible/crashed regions explicitly rather than treating them as ordinary high-loss observations.

The acquisition rule is a sampling decision, not physical uncertainty. Validate the final candidate on the real simulator and inspect nearby perturbations. `scripts/inverse_parameter_search.py` runs this loop in its `bayesian` mode (see "Operate surrogate-guided (Bayesian) search" below). A result counts as a production search only when its command objective ran the real simulator.

## Use gradients only in a valid differentiable regime

When the simulator supplies reliable derivatives or an adjoint, use the gradient of the actual trajectory objective with respect to bounded controls or parameters. Check at least a small subset against finite perturbations. For each component checked, take a central finite difference of the same objective at two step sizes, the second half the first, and trust the derivative only where it agrees with both in sign and size and the difference settles as the step shrinks. A derivative that disagrees, flips sign between the two steps, changes with the step or reads zero where the objective visibly moves sits on a contact, fracture or activation switch. Long horizons can require checkpointing, multiple shooting or receding-horizon control to keep memory and sensitivity manageable.

Contact mode changes, fracture, discrete activation and topology transitions can invalidate a smooth gradient. Switch to a nonsmooth/derivative-free strategy or reformulate the event rather than trusting a numerically available but physically meaningless derivative. Where the check fails, hand those parameters to derivative-free search with `scripts/inverse_parameter_search.py` (coordinate, evolutionary or `bayesian` mode), or replace the hard event with a smooth term (a softened contact or a blended switch), and repeat the check. The overall inverse problem belongs here and in `references/differentiable-physics-and-inverse-simulation.md`; the gradient backend itself must come from the solver that owns the differentiable dynamics.

## Run the search against the real simulator

A search over a stand-in polynomial teaches the mechanics; production needs each candidate evaluated by the actual solver. `scripts/inverse_parameter_search.py` accepts a command objective:

```json
"objective": {"type": "command", "argv": ["python", "eval_splash.py"], "timeout_s": 900, "cwd": "shot/sim"}
```

For each new candidate it runs that program (no shell) and sends `{"parameters": {...}, "evaluation_index": n}` as JSON on stdin. The program runs the simulation, measures the objective and prints one JSON object such as `{"loss": 0.042, "peak_height": 1.8}`. Extra fields are kept as metrics. A non-zero exit, a timeout, non-JSON output, a missing loss or `"feasible": false` record the candidate as infeasible. It never counts as a good score. Repeated candidates are evaluated once. `max_evaluations` is a hard budget, and when it runs out the search stops and reports what it has.

Write the evaluator so it is deterministic for a given parameter set and seed. Make it measure the authored event (arrival frame, peak height, contact count, silhouette overlap at the decisive frame), not a generic image difference. Keep each evaluation's cache on disk under a name derived from its parameters, so the chosen candidate can be inspected without rerunning it.

## Operate surrogate-guided (Bayesian) search

Use `mode: "bayesian"` when each evaluation is expensive (minutes per simulation) and the parameter count is small, roughly two to six. The loop is:

1. **initial design:** Latin-hypercube samples spread over the bounds (`initial_samples`, default `max(5, 2d+1)`);
2. **fit:** a Gaussian-process surrogate over the feasible results, in parameters normalised to the unit cube, with the kernel length scale chosen by marginal likelihood. Non-negative losses are modelled as `log(loss)` by default (`loss_transform: "auto"`), because losses spanning orders of magnitude otherwise flatten the bottom of the bowl the search is trying to find;
3. **choose:** the candidate with the highest expected improvement over the incumbent, drawn from a space-filling pool plus perturbations around the current best at three scales. Expected improvement is down-weighted near infeasible results, so crashing regions are avoided rather than reported as low losses;
4. **evaluate** on the real objective, add the result and repeat for `iterations`.

`exploration` (default 0.01) raises or lowers the appetite for uncertain regions. `noise` (default 1e-6) must be raised to about 0.01 to 0.1 when repeated runs at the same parameters give different losses, or the surrogate will chase noise. The surrogate is limited to 200 evaluations in this pure-Python implementation. On smooth test objectives in this Skill's validation it reached losses several orders of magnitude below random or Latin-hypercube search on the same budget, but that does not guarantee the same on a rough, discontinuous production objective. Check the `surrogate_history`: when the predicted and observed losses keep disagreeing, the surrogate is not modelling the response, and coordinate or evolutionary search may be more honest.
