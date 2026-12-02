# Uncertainty Ensembles and Reproducibility

> **Load when:** random seeds, parameter uncertainty, chaotic sensitivity, ensemble robustness or reproducibility policy.
## Identify uncertainty sources

- Initial condition, material parameters, stochastic forces, random seeds, measurement uncertainty, numerical nondeterminism and learned-model uncertainty are distinct.
- Do not call deterministic solver discrepancy stochastic uncertainty.
- Define which uncertainty is part of design vs nuisance.

## Run meaningful ensembles

- Sample parameter distributions/strata intentionally; record seeds/configs.
- Use enough runs to expose spread relevant to the decision rather than decorative variety.
- Keep common random numbers/seeds when paired comparisons benefit.

## Summarise without hiding failures

- Report ranges/distributions/quantiles and failure rates where applicable.
- Inspect extreme/outlier trajectories visually/physically.
- Do not average away collision/constraint violations.

## Make production reproducible

- Pin solver/runtime/config/seed/hardware details where determinism matters.
- Record known GPU/parallel nondeterminism.
- Choose/select production cache explicitly rather than whichever stochastic run looked best without traceability.

## Ensemble reasoning

Define a joint distribution only for genuinely uncertain variables and preserve units/correlations. Stratified/Latin-hypercube designs can cover continuous parameter ranges more efficiently than naive random draws; paired comparisons benefit from reusing corresponding seeds.

Summaries should include failure probability and tail behaviour, not only mean/variance. If 2% of runs tunnel through a collider or explode, the mean trajectory may look excellent while the production risk is unacceptable. The run count sets what you can see: with n runs and no failures the failure rate is only known to be below about 3 in n (the rule of three, 95 percent confidence), so 30 clean runs cannot rule out a 2% failure. Add runs until that bound is below the risk the shot can accept. `scripts/ensemble_divergence_report.py` gives each named event's minimum, maximum, mean and range, and counts as failures only the runs you mark `failed`; for quantiles or a histogram of event times, work from the per-run values you supplied.

## Failure modes to catch

- One seed treated as representative stochastic behaviour.
- Ensemble variation caused by changing unrelated settings.
- Mean trajectory hides catastrophic minority failures.
- Claiming bitwise reproducibility on nondeterministic GPU path.

## Completion checks

- [ ] Uncertainty sources/distributions are explicit.
- [ ] Ensemble summary includes failures/extremes.
- [ ] Selected production run/config is traceable.

## Align ensemble observations before summarising spread

An ensemble comparison is meaningful only when corresponding samples describe the same quantity at the same observation time in the same units. Preserve channel names and sample times explicitly; equal array length is not enough.

For each decision-relevant channel, report spread separately rather than combining unrelated units into one norm. Also record discrete outcomes such as collision failure, missed target, solver crash or topology violation as failures rather than hiding them inside a mean trajectory.

Use `scripts/ensemble_divergence_report.py` for aligned scalar/vector trajectories. It reports per-channel spread through time, explicit failure rate and optional named event-time ranges. Inspect the runs producing the tails and failures themselves before choosing a robust control region.

A robust production choice is not necessarily the mean parameter or mean trajectory. Prefer a region where the required event survives expected perturbations and the worst credible cases remain acceptable. If variation is part of the design, preserve the intended distribution while still excluding physically/numerically invalid outcomes. Take the acceptance rule from the authored requirement (for example, the event within a stated number of frames of its beat in a stated share of runs, with no failures), choose the control value in the middle of the passing region rather than beside the cell where failures begin, and if no region passes, change the cause of the failures (a parameter bound, a hard gate, or a step taken from `scripts/timestep_stability_sweep.py`) and rerun the ensemble. Confirm the chosen value on a fresh set of seeds before approving it.

## Use a factorial design when parameters may interact

Varying one parameter at a time hides interactions. The best viscosity may depend on the source velocity; the friction that stops a slide may depend on the restitution. When the question is how two or three settings combine, run every combination of a few chosen levels:

1. pick the factors and two or three levels each, spanning the plausible production range;
2. hold the seed fixed across the combinations, or use the same seed set for every cell, so differences come from the factors rather than from noise;
3. measure the event that matters (arrival frame, splash height, failure or not) for each cell;
4. compare main effects, meaning how the average outcome moves with one factor, with interactions, meaning whether that movement depends on another factor's level;
5. inspect the cells that fail, not only the averages.

Name the unit of observation. Five seeds of one combination are replicates of that cell, not five independent experiments. A full grid grows quickly: four factors at three levels is 81 runs per seed. When that is too many, screen with a Latin-hypercube ensemble first, then run a small factorial on the two or three factors that matter. Treat a grid without replication as exploratory evidence.
