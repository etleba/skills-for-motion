# Parameter Experiments and Sensitivity

> **Load when:** finding out what a procedural control does, bracketing a useful range, comparing alternatives, ranking controls by effect, testing a rig at its extremes, fitting controls to an authored target, or deciding whether a setting survives other seeds.

Contents: frame the experiment; choose the design; run the real model; read the analysis; stress and extremes; fit controls to a target; seeds and ensembles; promote the result; failure signatures; completion checks.

## Frame the experiment

1. State the question as one decision: which control matters, where its useful range ends, whether two controls interact, which of several implementations holds the intended read, or where the rig stops working.
2. Define the observations before generating any point. A metric is something the evaluator measures on the authored event (arrival frame, overshoot, wrap step, seam repetition, instance count, milliseconds per frame), never a general image difference chosen because it was available. Decide which observations are hard requirements and which are preferences; the tool treats the first as constraints and the second as objectives.
3. Freeze comparability. Hold the seed, input scene, camera, duration, render quality and every parameter not under study constant, so a difference can only come from the parameter. When the output is stochastic, compare at the same seeds (a paired comparison), and record each exact parameter vector beside its output.
4. Bracket one uncertain control first, with the scene and viewing condition fixed: step it until it is clearly too small and clearly too large, note the failure edge, and only then test it against other controls.
5. When the question is a cheaper implementation (fewer octaves, a baked field, a smaller instance count), fix the intended perception and preserved constraints, evaluate each candidate with the same evaluator, and judge the survivors in the real sequence. A metric cannot say that the cheaper version reads the same; frames can.

## Choose the design

| Question | Design | Why |
|---|---|---|
| a small structured space, two or three controls | `grid` | every combination, exact ids; exhaustive only at the points tested |
| many controls, a few probably dominant | `random` or `lhs` | covers each range with few points; `lhs` puts one sample in every stratum of every range |
| which of many controls matter at all | `morris` | `trajectories` of single-control steps give each control's mean absolute effect and its nonlinearity or interaction |
| the local effect of each control around the defaults | `oat` | each control at its minimum and maximum, the rest at defaults |
| whether two or three controls interact | `factorial` | every combination of the low and high levels of the named `factors` |
| where the rig stops working | `stress` | defaults multiplied by stress factors, then the extreme corners of declared interacting sets |

Write the space to `assets/parameter-space.schema.json` (checked by `scripts/_schema_check.py`) and run `scripts/parameter_study.py design --input space.json --output design.json`; add `--force` to replace an existing file. Each parameter is a list of explicit values, `{"values": [...], "default", "unit"}`, or a range `{"min", "max", "default", "unit", "steps", "scale": "log", "integer", "stress_factors"}`. Use `scale: "log"` for frequencies and stiffness, whose ratios matter more than their differences. A parameter with one value, or min equal to max, is a constant of the study and is never stepped. Top-level keys: `design`, `seed`, `limit` (grid points kept at most, default 1000), `samples` (random and lhs, default 20), `trajectories` and `levels` (morris, defaults 6 and 4), `factors`, `interacting`.

Every point gets an id: the first twelve hex digits of the SHA-256 of its canonical parameter JSON, so the same vector has the same id in any study and a cached result can be found again. WARN `combination-limit` means the full grid was cut; a grid that large wants `lhs` or `morris`. A grid is a bounded enumeration, not a statistical sample, and its best point is the best of the points tried.

## Run the real model

`scripts/parameter_study.py run --design design.json --output runs.json` with exactly one of:

- `--model spring` (settle and overshoot from `spring_sampler.py`; parameters `frequency_hz`, `damping_ratio`, `initial`, `target`, `velocity`, `duration`, `fps`, `settle_tolerance`, or `mass`, `stiffness`, `damping`) or `--model oscillator-loop` (parameters beginning `frequency`, plus `loop_duration` and `fps`; reports parts that do not close);
- `--command "python evaluate.py"`, an evaluator that reads the parameters as JSON on stdin and prints a JSON object of metrics on stdout. It should call this Skill's scripts to produce its numbers (render with `noise_field_render.py` and read `measure`, sample with `loop_phase.py`, place with `seeded_instancing.py`), and be deterministic for a given parameter set and seed.

A crash, a timeout (`--timeout`, seconds, default 30), output that is not a JSON object or `{"feasible": false, "error": "..."}` records the point as infeasible. An infeasible point is never scored as a good result and never enters an average or a front; the region where the model breaks is a finding in its own right (WARN `infeasible-points`). `--cache runs.json` reuses finished points by id, so an interrupted study resumes and a refined study pays only for new points.

## Read the analysis

`scripts/parameter_study.py analyse --input analysis.json --output analysis_out.json`. The input is the `run` output with the keys you need added: `objectives` (metric to `min` or `max`), `constraints` (metric to `{"min", "max"}`), `weights`, and for `morris` and `oat` studies the `design` and `parameters` the run already carries. Constraints are applied first; everything after works on the points that pass.

- **Pareto front** (`pareto_ids`, `pareto_runs`). A point is dominated when another is at least as good on every objective and better on one. Remove an alternative only for failing a requirement that cannot be traded off, or for being dominated; declare each objective's direction and how uncertain results are treated before eliminating anything. What remains is a set of trade-offs to look at, not a winner.
- **Weighted choice** (`weights`, `weight_change`, default 0.5). Reports the weighted-sum winner and which single weight change, by that share, would change it. WARN `fragile-weighted-choice` means the result is a matter of taste; present the trade-off. Tests only the changes stated, so say which range was tried.
- **Elementary effects** (`morris`, `oat`). `mu_star` is the mean absolute change of a metric per unit of the control's normalised range; `sigma` is the spread of those changes. A large `sigma` against `mu_star` means the effect depends on the other controls or is nonlinear. Controls labelled negligible beside the others are candidates to remove from the rig; a control with a large effect and narrow useful range wants a log scale or a reparameterisation.
- **Main effects and interactions** (`factorial`, `grid`). The main effect is the mean metric with the control in its upper half minus its lower half; an interaction is how much that difference changes with a second control. Clean for balanced two-level factorials; for a multi-level grid treat the numbers as a guide and read the cells.
- **Regression** (`random`, `lhs`). Standardised coefficients, `r_squared` and rank correlations per metric. WARN `nonlinear-response` (r squared under 0.5) says to trust the rank correlations and inspect points, or screen with `morris`.
- **Robustness** (`robust_radius`, default 0.15 of each normalised range). For each passing point, the share of neighbours within that radius that also pass. A good point whose neighbours fail is a spike; prefer a plateau when production variability exists.

Keep visual review for the perceptual and creative dimensions. Metrics narrow the field; they do not choose the shot.

## Stress and extremes

A rig tested only at its normal settings is untested. Declare for each control the multipliers to try, below and above normal, and include compressed and extended time as factors on duration or rate:

```json
{"design": "stress", "parameters": {
  "stiffness": {"min": 50, "max": 400, "default": 120, "stress_factors": [0.1, 0.5, 2, 10, 100]},
  "damping": {"min": 2, "max": 40, "default": 16, "stress_factors": [0.05, 0.5, 2, 4]},
  "duration": {"min": 1, "max": 3, "default": 2, "stress_factors": [0.25, 4]}},
 "interacting": [["stiffness", "damping"]]}
```

Magnitudes above and below normal go beyond the declared range on purpose. `interacting` combines the lowest and highest factor of each named control, because failures cluster where two stresses meet (a long trail at a high count, a tall wobble at a short duration). Run the points, then analyse with `constraints` for each function that must survive, including cost metrics such as milliseconds per frame or instance count so a newly dominant cost counts as a loss:

- `stress.per_parameter` gives, for each control, `first_lost_below` and `first_lost_above` (the factor at which a requirement first failed), `usable_range_factors`, and `what_failed` (which constraints broke, or the model's own error);
- `stress.combined_corners` says whether each combined extreme passes;
- FAIL `normal-point-fails` means the defaults already fail, so fix the defaults or the constraints before reading anything else.

Then decide with the failures in hand: widen the construction where the usable range is too narrow for the brief, clamp or link controls where a corner is reachable by a person, and record the usable range as the control's documented range. Combined corners are samples of the interaction, not all of it.

## Fit controls to a target

Use this when controls must reproduce a measured or authored outcome (a reference trajectory, an arrival time, a silhouette at the decisive frame, a loop that closes).

1. Express the target as events and shapes: arrival time, peak, settle interval, population maximum, contact. Keep hard requirements as constraints; do not let an optimiser buy a small gain elsewhere by breaking one. Normalise soft terms to comparable ranges and look at each term, not only the sum. Keep several feasible candidates when their trade-offs differ.
2. Bound every variable, fix every known quantity, and start from sensible values. Prefer a handful of editable controls (a spline's keys, a few impulses) to every sample.
3. Test whether the data pins the controls down. Run a space-filling `lhs` study, then analyse with `"fit": {"loss": "metric", "near_optimal": 0.02}`, where `near_optimal` is the loss above the best that you cannot tell apart (measurement noise, or the visual tolerance). The report lists each control's range among near-optimal points and WARN `parameter-not-identified` where a control spans over half its range: the target does not determine it, so fix it from a known value, add a measurement that separates it, or accept that any value in the span is as good as another. A single near-optimal point means the design was too sparse near the optimum to say; refine inside the region and repeat.
4. Hold some cases back. A fit that matches the frames it was fitted on and fails on held-out frames or another seed has memorised them.
5. Match the search to the response:

| Response | Search | Limits |
|---|---|---|
| two or three controls, cheap model | grid | exhaustive only over tested points; cost grows with dimension |
| many controls, few matter | random or `lhs` | even coverage of marginal ranges; says little about interactions |
| smooth, a good start, cheap | coordinate search: one control at a time, revisit | stalls on coupled directions and local minima |
| expensive evaluation, two to six controls | a surrogate chooses each next point from real results | the surrogate's uncertainty is a sampling device, not physical truth; check predicted against observed |
| rough, discontinuous or mixed controls | an evolutionary population with feasibility checked on the real response | many evaluations; no proof of a global optimum |
| a differentiable model in a smooth regime | gradients, checked against finite perturbations | contacts, discrete events and topology changes invalidate them; change strategy there |

For a cheap procedural model this Skill's own loop is enough: a coarse `lhs`, `analyse` with `fit` to find the near-optimal region, a tighter `lhs` inside it, repeated until the spans are narrow or the budget ends. The iterative optimisers (coordinate, surrogate, evolutionary, adjoint) belong to simulation and dynamics work and are warranted when the evaluator is a solver or each evaluation is expensive.

## Seeds and ensembles

One seed is one sample. Make the seed a parameter (`"seed": [1, 2, 3, 4, 5, 6, 7, 8]`), run every setting at every seed, and analyse with `"replicate_over": ["seed"]`. Each setting then reports its `failure_rate`, the minimum, median, maximum and range of every metric across seeds, and the `worst_case` for each objective. Add `"tolerances": {"metric": widest acceptable range}` to get WARN `seed-spread` where a setting varies too much, and read WARN `seed-dependent-failure` as a setting that works on some seeds and not others: look at the failing ids rather than the mean. Seed parameters are excluded from the effect and robustness readings so they are not mistaken for a control.

Choose by the worst credible case rather than the mean trajectory or the mean parameter; a mean can look excellent while two per cent of seeds clip or collide. When variation is part of the design, preserve its intended distribution while excluding invalid outcomes. A seed reproduces a result only with the same generator and order of draws, so record the tool and its version with the chosen seed, and distinguish a reproducible selected state from a claim that every run is bitwise repeatable.

## Promote the result

Prefer ranges that stay good under small perturbation. Retest the chosen setting at boundary scenes and states, not only at the sampled optimum. Keep what the study taught: the control rules, the usable ranges, the chosen seed and the file that produced them. Discard the experiment clutter once those are recorded.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Nine grid cells presented as evidence | enumeration mistaken for sampling | `lhs` or `random` with a stated budget and seed |
| A difference that vanishes on re-render | seed or scene changed between runs | freeze them; compare at paired seeds |
| One weighted score decides | trade-offs hidden | read `pareto_ids` and `fragile-weighted-choice` |
| The best point is a spike | optimum chosen without neighbours | read `robustness`; choose a plateau |
| A fit that matches only its own frames | no held-out cases | hold cases back and refit |
| A control keeps changing between fits | not identified | `fit` spans; fix it or add a measurement |
| The model never fails in the study | extremes untested | `stress` design with combined corners |
| All metrics agree but the shot looks wrong | proxy does not match the intent | choose the metric from the authored event; watch the frames |

## Completion checks

- [ ] The question, metrics, hard requirements and frozen conditions were written before the first point was generated.
- [ ] The design came from `parameter_study.py design`, and the points came from `run` against the real model or evaluator, with infeasible points kept visible.
- [ ] Constraints, the Pareto set and the sensitivity or effect readings were produced by `analyse`, and the chosen setting was tested beyond its own sample.
- [ ] Extremes and combined corners were run for any rig that people will operate, and the usable range is recorded.
- [ ] Seed spread and failure rate were read for the chosen setting, and the tool, version and seed are recorded beside it.
