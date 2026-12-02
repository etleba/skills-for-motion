# Generation, Iteration and Structure Recovery

Use this reference when variants diverge, a generated sequence loses structure, or several feasible candidates need comparison.

## Diagnose before rerolling

Locate the earliest material failure:
- prompt/brief ambiguity;
- reference-role conflict;
- wrong representation or model route;
- identity, geometry, count or text drift;
- camera or motion-path error;
- missing temporal anchor;
- long-horizon accumulation;
- local edit leakage;
- output/encoding or compositor integration.

Do not answer an identifiable failure by changing several prompt clauses, seed, model and camera simultaneously. Preserve the current useful state and change the smallest mechanism that can test the diagnosis.
## Apply hard gates before preference ranking

Separate non-compensable requirements from preferences. Examples of hard gates include authoritative text, required count, preserved identity, legal crop, delivery dimensions, required event order or a contact that must remain planted.

Reject a candidate that fails a hard gate even if it is attractive elsewhere. Among remaining candidates, keep alternatives that express genuinely different trade-offs. When two demands seem to collide (for example exact text against a painterly look, or locked identity against a large camera move), write the collision in one sentence and ask whether both apply to the same region, scale and moment: often one can own a region, layer or part of the sequence and the other the rest, or a third construction meets both (deterministic type over a generated plate, an explicit proxy for the moving element). Keep both demands alive until that has been tried. Only if no construction meets both, decide which is the hard gate, reject any version that breaks it, and inspect what the other demand lost; do not accept a blend that meets neither.

`scripts/generation_review_matrix.py` performs hard-gate filtering and Pareto non-dominance over caller-authored criteria. Give every criterion a `direction` of `max` or `min` (the script assumes `max` when it is left out, so a lower-is-better score such as drift must say `min`), and set `hard_min` or `hard_max` only for limits that no other score can make up. A candidate is dropped as dominated only when another feasible candidate is no worse on every criterion and better on at least one, so one that wins some criteria and loses others stays; the script treats scores as exact, so read `dominated_by` and keep a dropped candidate that trails by less than the error of the measurement behind its score. Its optional weighted score is an advisory view of already-feasible candidates, not a universal aesthetic rank. The script scales each criterion between the lowest and highest score among the feasible candidates, not between a credible worst and best, so a weight chosen against a wider credible range is only roughly honoured: use the weighted view to order candidates for a closer look, and run the weight and range checks below before relying on it.

## Keep task support separate from stimulation and identity

When comparing generated directions, assess whether the result supports the actual task separately from whether it is stimulating/novel and whether it expresses the intended identity. More visual excitement cannot compensate for a pragmatic failure, and brand familiarity cannot compensate for wrong content.

For an additive weighted comparison, define each criterion's credible worst-to-best range before eliciting its weight. Ask how valuable movement across that range is, normalise the expressed trade-offs, then test plausible weight/range changes. If rankings flip easily, retain the affected alternatives instead of reporting false robustness.

When two generation/render factors may interact, use a factorial or otherwise crossed comparison so the effect of one level can be inspected under the other. When the factors are look, prompt or reference choices, cross them with the camera move, the beat and the delivery size the shot will use rather than judging each on a neutral still; explore cheaply on stills or short clips, then carry only the combinations that hold up to a representative stretch of the real shot at delivery settings. A variant that changes only a detail (a prop, a tint) and leaves the read of the shot the same is an accessory, not a separate alternative. Distinguish main effects, interactions and nuisance variation before attributing a result to one prompt/control.

## Use bounded search deliberately

For a small control space, a labelled grid or one-factor comparison can reveal useful ranges. Random sampling can broaden continuous exploration when its distribution and budget are explicit. Latin-hypercube designs can spread a small budget over marginal ranges; coordinate search can refine a local candidate; Bayesian or evolutionary search can be appropriate when evaluations are expensive or non-smooth.

These are search strategies, not proof of an optimum. Preserve the tested bounds, actual evaluated response and any infeasible region. Do not infer that untested controls are poor.
## Recover structure rather than polishing around drift

When a sequence fails between otherwise convincing frames:
1. identify the first divergent frame or event;
2. classify what changed that should not have changed;
3. choose the control closest to that variable;
4. insert or reposition an anchor, mask, track, depth/camera constraint or explicit proxy;
5. regenerate only the affected temporal/visual range when the backend permits;
6. inspect the repaired boundary and later frames for a displaced failure.

For characters, protect phrase intention, contacts, gaze and deliberate asymmetry before smoothing inferred motion. For generated spatial scenes, protect camera/scale and the representation needed by the downstream edit. For simulations or learned dynamics, protect event timing and supported state rather than fitting each frame independently.

## Compare variants at the right level

A candidate may dominate on one perceptual metric and lose authoritative text, identity or causality. Keep metric families separate and inspect the actual task. When weighted comparison is meaningful, use stable criterion definitions and inspect sensitivity to plausible weights rather than declaring one score objective.

Stop iteration when the candidate passes hard constraints, remaining differences are preference trade-offs or known unsupported behaviour, and another generation would not answer a new production question.