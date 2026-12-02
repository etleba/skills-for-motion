# Critique, Learning and Convergence

> **Load when:** recording what each rough taught, critiquing against a hypothesis, comparing alternatives across competing criteria, deciding when to stop exploring, or choosing among directions without averaging them.

## Critique the hypothesis

State what the candidate is trying to prove and what observation would make it fail. Describe what happens in specific temporal and spatial terms before assigning preference ("the second element arrives six frames after the first and sits in its shadow" before "feels slow"). Keep four things apart: a contract defect (a requirement not met), a perceptual failure (it does not read), a production risk, and taste. Vague critique ("more dynamic") with no causal diagnosis is not an instruction.

## The learning loop

1. **Begin with the decision**, not the method: what will this experiment let you decide?
2. **Make the smallest useful experiment** that can change the decision, and predeclare just enough: the question, what you will measure, and what result would count against the direction. Do not move the goal after seeing the result.
3. **Separate the kinds of evidence:** mechanical (measured on the frames), workflow (what was made and when) and human judgement (what a viewer or reviewer said and did). Do not let a mechanical number stand in for a judgement, or a judgement for a number.
4. **Run sequential experiments:** each one's outcome sets the next question. Change one variable after a review note, not several.
5. **Treat rough work as instrument.** A rough teaches only what it was built to test.
6. **Take a person's poke as new knowledge.** Translate the comment into the smallest suitable change to a region, layer, path, pose, timing rule or relation; show the artefact appropriate to the question; preserve what was working.
7. **Record what was learned,** the mechanism behind a useful accident and the cause of a failure, and let the rest of the history go. Promote recurring findings into rules.

`python experiment_log.py audit --input record.json` checks a record against the runs: held variables constant, moved variables varied, evidence present, a decision and a next step. `python experiment_log.py diff --before a.json --after b.json --independent speed` compares two parameter records recursively and reports when something other than the intended variable also changed.

Measures follow the question. Translate an intended improvement into an observable signal and a meaningful measure: pair direct experience with what people actually did, select only outcomes that bear on the improvement, and check that the signal cannot reward a failure (a task that is abandoned, a clip that has stopped moving, a click made out of confusion). Do not test a proxy in place of the real question. Do not treat frames as independent votes. Do not keep only the successful runs. A good static frame says little about an animation's quality.

## Accent or lasting change

A motivated departure from an established baseline can be a temporary accent or a lasting change of state, and the audience must be able to tell which. Place the departure beside the baseline, test whether orientation survives the transition into and out of it, and check the return: an exception that never returns becomes the new default by accident. Compare the departure with the baseline using `python variant_sheet.py sheet --diff-against baseline`.

## Order and originality as separate dimensions

Order and clarity and originality and expressive treatment are different dimensions. Judge their balance against the viewing task and audience rather than letting one pay for the other. Familiar structure and perceptual ease serve reliable tasks; purposeful novelty serves memory and character. Compare coherent alternatives in the intended context, keep task behaviour reliable, and vary an expressive property that belongs to the direction. Novelty that makes the task worse is a defect.

## Convergence

Do not converge before invention. The order is: diverge, make visible, apply hard constraints, set clearly dominated options aside (reported, not deleted), compare the remaining trade-offs, test how sensitive the preference is, then decide.

**Hard constraints first.** A hard constraint is a condition an option must meet, not compensate for: it renders correctly on the target, the title is legible at the agreed width, the output is within budget, the static alternative keeps the core message. Put them in the criteria as `require` (a minimum or maximum). An option outside one is eliminated before scoring; a high score elsewhere cannot rescue an illegible title.

**Pareto filter.** Option A dominates B when A is no worse on every criterion (within `epsilon`) and better on at least one. Dominated options are reported with what dominates them, not deleted: a later preference change or discovery may still want them. Options that are incomparable stay: they are the real trade-off. Use `epsilon` so a 2.01 MB file does not "dominate" a 2.03 MB one.

**Additive model, advisory.** Each score becomes a 0..1 value by a straight line between the criterion's credible `min` and `max`, or by `anchors` (a piecewise-linear value function). Define each criterion by an observable difference ("hold readability at 420 px", not "quality"), avoid counting one strength three times, and anchor the scale so a disagreement is about the picture: for example hold readability 1 is "the key state cannot be read", 3 "readable with attention", 5 "immediately legible at the delivery width".

**Swing weights.** A weight is the worth of moving the criterion from its worst credible level to its best, not an abstract importance. Ask: how much do we value moving from an unacceptable 7 MB output to a dependable 2 MB one, compared with moving from a generic treatment to one that belongs to this subject? Give each criterion a `swing`; the weights are the swings normalised. Revisit them if the range or meaning of a criterion changes.

**Measured and authored.** `python variant_sheet.py measure` writes scores measured on the frames. A criterion a person rated (elegance, humour, fit) is declared `"source": "authored"`. `python candidate_pareto.py alternatives.json criteria.json --verify-digests` ranks, keeps the two kinds apart, reports the outcome without the authored criteria, and fails the run (`stale-scores`) when a score's render has changed since it was measured; the ranking is still written, so do not use it until those scores are measured again.

**Sensitivity is mandatory.** The report moves each of the three largest weights by plus and minus five points, drops each criterion once, drops each alternative once, drops the authored criteria, and runs a random-weights simulation. It states `stable` or `sensitive` and names the scenarios that change the winner. A sensitive result is a preference to decide, written plainly: "A and C exchange first place when static quality changes by six points; A is stronger visually, C is easier to deliver." Never hide instability behind more decimals.

**The decision is human.** The report supports a sentence such as "we chose B because its still frame is much stronger, accepting a larger render cost within budget." That rationale is worth more than an arithmetic result.

**When not to score:** one direction is plainly loved; the alternatives are still paragraphs, not visible work; the criteria cannot be defined without circular language; one option contains a singular insight a model cannot represent; the apparent precision would intimidate; or there are two options and the trade-off is already clear. Talk instead.

## Knowing when to stop

Stop against explicit adequacy conditions: list the perceptual, functional and production conditions a candidate must meet, make a concrete candidate, test it, and continue only where a condition fails or a better question has emerged. Converge when further variants stop changing the governing mechanism or the meaningful risks. Do not average incompatible directions. Reopen a settled choice when a new constraint invalidates it. Keep unresolved uncertainty explicit when no test can currently separate the options.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| "More dynamic" | no causal diagnosis | describe the event in time and space |
| Several variables changed after one note | change not isolated | one variable at a time |
| A ranking treated as truth | weights and ratings are authored | read sensitivity; decide |
| An illegible option wins | requirement not set | use `require` |
| Scores outlive the render | file changed after measurement | `--verify-digests` |
| Every experiment kept | no promotion of rules | keep mechanisms and failure causes only |
| Weights tuned until a favourite wins | post-hoc weights | fix criteria and swings first |

## Completion checks

- [ ] Each critique traces to a hypothesis or an observable issue.
- [ ] Comparisons isolate the disputed variable.
- [ ] Hard requirements were applied before scoring; measured and authored criteria are labelled.
- [ ] Sensitivity was read and the decision, with its rationale, is written.
- [ ] Reusable rules record what was learned without needing the superseded history.
