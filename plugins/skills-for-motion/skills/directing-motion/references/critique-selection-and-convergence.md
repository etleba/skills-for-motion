# Critique, Experiment, Selection, and Convergence

Use this reference when visible alternatives exist, a critique must become a repair, or a creative trade-off needs more structure than ordinary conversation.

## Critique from cause, not taste

Start with the actual artefact under its intended playback/viewing conditions. Separate:

- **observation:** what is visibly or measurably happening;
- **defect:** what intended relationship or task is failing;
- **hypothesis:** the proposed cause;
- **repair:** the smallest change that tests that cause;
- **result:** what changed after the repair.

Diagnose upstream before polishing downstream:

1. state/product truth and brief premise;
2. subject specificity and causal proposition;
3. hierarchy, composition, type, figure-ground, and focal ownership;
4. state continuity, choreography, timing, and reading holds;
5. physical/material behaviour and camera projection;
6. asset, renderer, delivery, and performance fidelity;
7. surface finish and polish.

Changing easing cannot rescue the wrong proposition. Extra detail cannot rescue a lost focal hierarchy.

When many notes compete, rank only already-authored findings with `scripts/critique_triage.py`. Use it to order investigation, not to convert a severity score into creative truth. Give each finding the `layer` label that matches its place in the causal order above: `strategy` (1), `narrative` (2), `composition` (3), `timing` (4), `motion` (5, physical, material and camera behaviour), `render` (6, asset, renderer and delivery) and `polish` (7). The script weighs earlier layers more, and a label it does not know is weighed like `render`, so a mistyped layer quietly loses its upstream weight.

## Design the cheapest discriminating experiment

Choose a proof that can answer the current uncertainty:

| Unknown | Useful proof |
| --- | --- |
| hierarchy or route distinction | thumbnails / style frames |
| pose, cadence, transition states | contact sheet / frame manifest |
| rhythm and holds | animatic at target size |
| interruption or retargeting | stateful interactive wedge |
| material, force, attachment | isolated material/physics test |
| typography/readability | real-content stress state |
| renderer/format support | minimal actual-output probe |
| frame pacing | representative target measurement |
| emotional/message effect | in-context audience comparison |

Before making the experiment, state the decision, question, baseline, variant, what changes, what stays fixed, known confounds, observation needed, and what result would reject the premise.

Afterward, record observation before interpretation. Keep a plausible competing explanation alive until the result actually discriminates it. If the same first-read or production failure survives a repair aimed at its cause, stop polishing that route: run the cheapest proof on a structurally distinct option that changes a governing relationship, not the finish, and keep the first route only as a fallback.

### Manipulation check

Before attributing an audience response to "more polish", "stronger evidence", "more motion", or another intended treatment, establish that the compared variants are perceived as differing in that intended dimension without teaching the desired answer. If the manipulation fails or introduces another visible change, the causal claim is NOT RUN rather than a negative result for the art direction.

### Factorial branch

When the effect of one design variable may depend on another, define factor levels deliberately and compare their combinations. Distinguish:

- main effects of each factor;
- interactions between factors;
- nuisance variation that must be held or modelled;
- the observational unit, especially when one viewer sees many stimuli.

A grid of combinations is not automatically a statistically valid factorial experiment. If assignment, replication, or analysis cannot support the causal question, use the matrix as exploratory visual development and say so.

## Hard constraints before comparison

A hard constraint is non-compensable. Apply it before any weighted preference:

- factual/subject identity must not be misrepresented;
- required text or state must remain readable/understandable;
- required asset/use rights must permit the intended delivery;
- target format, performance, size, or venue limit must be met;
- an agreed accessible/static alternative must preserve the core message.

Do not let exceptional style compensate for a broken requirement.

## Pareto filtering

Among feasible directions, A dominates B only when A is no worse on every declared criterion and better on at least one. Use explicit criterion directions and, where justified, a declared tolerance for differences too small/noisy to matter.

Preserve non-dominated alternatives. A Pareto frontier is a trade-space, not an automatic winner. Keep a dominated route when a later discovery or preference change could make it useful; domination is evidence about the current declared criteria. A route is wrongly dropped when a criterion that matters was never declared (a reviewer can still name a reason to prefer it), when the tolerance is smaller than the scoring noise (the route is dominated only by margins that would not survive a second rating), or when scores were given as rank within the current set, so that adding or removing a route changes who dominates. Read the `dominated` list in the script output, which names who dropped each route, and correct by declaring the missing criterion, setting `epsilon` on the criterion from the noise you saw, or scoring every route against fixed worst and best levels (`value_scale`, with `anchors` saying what each level means); then rerun and keep the route in play until the rerun still drops it. A hard constraint with no brief, rights, access or venue limit behind it is a preference: move it into the weights.

## Define criteria with stable meaning

Do not score "quality", "coolness", or "professionalism" without saying what visible difference the number represents. Prefer criteria such as:

- subject specificity;
- first-read narrative clarity;
- static-frame art direction;
- motion personality;
- identity preservation;
- hold readability at the delivery size;
- render/iteration effort;
- output-size or runtime risk.

Give each scored criterion an explicit worst and best credible anchor. Intermediate numbers should mean a position between those anchors, not relative rank inside the current candidate set. Candidate-relative min/max normalisation is allowed only as a diagnostic fallback because adding or removing an alternative can change every normalised value.

Avoid double counting. If specificity, identity fidelity, and recognisability all describe the same underlying success for this task, either combine them or explain the distinct observation for each.

## Elicit preferences by swing range

A weight should express the value of moving a criterion from its declared worst credible level to its best credible level.

Do not ask only "how important is render cost?" Compare the actual swings, for example:

> How much do we value moving from an unacceptable delivery cost to a dependable one, compared with moving from a generic treatment to one inseparable from this subject?

Record relative swing values, then normalise them. Do not change weights after seeing which route wins unless the preference itself genuinely changed; if it did, rerun the sensitivity analysis and expose the consequence.

## Sensitivity is part of the decision

Every weighted comparison should answer whether the conclusion survives plausible changes.

At minimum, use caller-declared perturbations to:

1. increase and decrease influential weights, renormalising the rest;
2. omit each criterion once;
3. remove alternatives where current-set normalisation or option composition could matter;
4. report changes in the winner or top cluster;
5. label the result **stable**, **sensitive**, or **indeterminate**.

Fixed value anchors make alternative-set sensitivity easier to interpret. Do not hide an unstable ranking behind extra decimal places. `direction_matrix.py` moves every weight up and down by one `weight_delta` (set in the input's `sensitivity` block, default 0.05), so size it from the real disagreement, such as the spread of weights the reviewers would each defend, rather than keeping the default. Report the tested range beside the label: the delta used, which criteria and alternatives were omitted, and which runs changed the top cluster (`changed_runs`, `runs`). A **stable** label holds only inside that range; if the top cluster changes inside a plausible range, report **sensitive** and give the choice to the decision-maker with the trade-off named, rather than adding precision.

Run `scripts/direction_matrix.py analyse` with an instance of `assets/creative-direction-decision.schema.json` when this arithmetic would clarify a real trade-off. The script applies hard gates, Pareto filtering, anchored utility, direct or swing weights, score contributions, and sensitivity. Its output is comparison evidence, never a `decide` command. The schema also accepts `kind` (`mechanical`, `human-judgement` or `mixed`) and `anchors` on a criterion as labels for the reader; the script checks them against the schema but uses neither in any calculation, so say beside the result which criteria were scored by eye.

## Convergence and stopping

Stop broad exploration when:

- the causal proposition is clear enough to make;
- remaining routes are visibly redundant or dominated under accepted criteria;
- a hard constraint eliminates a route;
- a discriminating experiment resolves the live uncertainty;
- the remaining trade-off is genuinely preference-sensitive and the responsible creative decision-maker chooses.

Do not keep generating directions merely to satisfy a quota. Do not score paragraph-only concepts before they have enough visible form to compare fairly.

After selection, retain the rejected route only when it contains a useful fragment, counterexample, or fallback. Then deepen the chosen territory through style frames, motion tests, production probes, and downstream specialist handoff.
