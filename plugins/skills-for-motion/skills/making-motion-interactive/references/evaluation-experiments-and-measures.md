# Evaluation, Experiments and Measures

> **Load when:** judging whether interactive motion works for the people using it: inspecting it, walking through it, watching someone start a task, comparing variants, measuring a threshold or a wait, deciding whether a flourish survives repetition, choosing a measure, or testing a prototype early.

Evaluation answers a question. Pick the cheapest method that can answer it, run it on a real task, and report what the result can and cannot support.

## 1. Match the method to the question

| Question | Method | Tool |
|---|---|---|
| Where might this go wrong? | Inspection against heuristics, then check in use | none |
| Can someone do the task through every state? | Walkthrough (see the state reference) | none |
| Does the design lead to the right first action? | First-action test | none |
| Is variant B better than A? | Controlled comparison with intervals | `experiment_analysis.py compare` |
| How big a difference is noticed? | Forced-choice threshold | `experiment_analysis.py threshold` |
| Does factor A matter only when factor B has a given value? | Factorial design | `experiment_analysis.py factorial` |
| Does it hold up the tenth and hundredth time? | Repeat-use test | none |

## 2. Inspect before you test

Inspect the interactive sequence against a short list of usability principles: status is visible, mappings are familiar, the person has control and can reverse, similar things behave alike, errors are prevented, recognition replaces recall, repeat use is efficient, information is useful, and failures are recoverable. Treat each suspected problem as a testable failure under a concrete task ("on the second step the cancel control moves while the panel settles, so a person who reaches for it misses"), then check it in use. Independent inspectors find more than one does; agreement among them or a clean checklist does not prove usability.

Inspect choice presentation for steering: urgency that resets (a countdown that restarts), hidden information, one option made easier to find than another, a transition that nudges toward an unintended choice. Correct the hierarchy, timing, labels and recovery so the choices and their consequences stay clear. A badge-sized "only 2 left" pulse is an example of what to look for. A countdown must show a real limit that does not reset on reload; a pulse or other motion that runs for more than five seconds needs a way to pause or stop it (WCAG 2.2.2). The alternative to an urgency cue is a plain statement of the real limit (a date, a stock count from the system) with no motion.

## 3. Watch the first action

Give an unfamiliar person a concrete task and watch the first thing they select, the errors they make and how they recover. Do not ask which element looks most prominent; attracting a glance to a control says nothing about whether its meaning or affordance is right.

## 4. Compare variants with a controlled experiment

To decide whether a reveal, an emphasis cue or a timing change helps, compare variants on what people do: task success, errors and time, plus a click measure where relevant. Control assignment, exposure and content, and hold every competing change fixed.

`python scripts/experiment_analysis.py study.json` (with `"mode": "compare"`) takes participants per variant (`success`, `time_ms`, `errors`) and reports success rates with Wilson intervals, the difference with a Newcombe interval, the time medians and a bootstrap interval on their difference (paired when the same people saw both), and the sample size per variant the observed gap would need at the chosen power. It warns when the success interval includes zero, so the result is not attributed to the motion, and when the sample is small. It fails a result in which the variant is faster but fewer people finished: a gain bought with giving up is not an improvement. Report the interval, not only the point.

## 5. Choose a measure that cannot reward a failure

Turn the intended improvement into an observable signal and a meaningful measure, and select only outcomes that bear on it. Pair what people say about the experience with what they actually do on the task. Check that the signal does not reward failure: more viewing time can mean delight or confusion; a shorter time can mean the task was abandoned. Keep the measure bounded to the product question rather than building analytics for its own sake.

## 6. Measure thresholds and perceived waiting

A difference threshold is the smallest change reliably detected, estimated from repeated forced-choice trials: vary the difference, record correct or incorrect, and fit a psychometric function. `"mode": "threshold"` fits guess rate, lapse rate and a logistic by maximum likelihood, reports the level at the criterion (75 percent for two-alternative choices) with a bootstrap interval, and, given each condition's base value, the Weber fraction (threshold over base). Compare conditions with different base durations to see whether the fraction is roughly constant. Test levels on both sides of the criterion; the tool warns when they do not.

For perceived waiting, use repeated timed alternatives under the real task and keep three things apart: actual latency, perceived duration and tolerance. A fixed percentage quoted for a noticeable change is a hypothesis until measured on the task, and a longer animation does not make the operation faster. Detectability is not preference, and neither is the cost of the change. Where repeated trials are not practical, ask people after the task to estimate the wait or rank the versions they met, and treat that as weaker evidence; abandonment at each wait in the logs shows tolerance, not perception.

## 7. Test a flourish at its real repeat frequency

A flourish that delights once can delay every use after. Test at the realistic repeat rate and context (the tenth and the hundredth occurrence, inside a task), and watch time to the next action. When repetition delays the action or loses the effect, shorten it, suppress it after the first, make it optional, or vary non-essential detail, while stable interaction and semantic feedback stay. Variable detail and hidden surprises are creative choices, not proven remedies for habituation, and they are not a licence for unpredictable rewards.

Compare three moments: the first impression, the response after finishing the real task, and the response after repeated use. Control exposure and presentation, sample the intended moments, and keep emotional ratings apart from task performance.

## 8. Factorial designs for interacting choices

When one choice may matter only given another (a bounce that helps in one layout and hurts in another), vary the factors together. `"mode": "factorial"` takes two-level factors (`levels` as `[low, high]`, so each effect is mean(high) minus mean(low)) and cells with replicates, and returns main effects, interactions and their standard errors. The interaction effect is half the difference between simple effects. Name the unit of observation: replicates from the same person measure that person's consistency, not the audience, and the tool warns of that pseudo-replication. When an interaction is large, read the cell means, not the main effects alone.

## 9. Subjective instruments and what they measure

- Separate task support (pragmatic) from stimulation and identity (hedonic) in respondents' judgements; locate each candidate's strengths before deciding what to change.
- Judge visual quality along simplicity, variety, colour treatment and execution quality rather than one attractiveness score.
- Treat order and clarity, and originality and expressive treatment, as separate dimensions, and judge their balance against the task and the audience.
- For emotional design, examine appearance, successful action and interpreted meaning as three connected aspects: an attractive surface can hide awkward behaviour, and a functional sequence can say the wrong thing. Relate a proposed emotional moment to the viewer's concern, expectation and appraisal of what happened; change the event, the framing or the response so the feeling has a plausible cause.
- To learn a domain's emotional vocabulary, elicit it from the audience, have participants rate representative designs on semantic differentials built from it, and relate design properties to the resulting dimensions. Use factor-style analysis only with a design and enough data that the dimensions can be interpreted.
- Balance familiar structure and perceptual ease against deliberate novelty: compare coherent alternatives in context, keep the task behaviour reliable, and vary one expressive property.
- When two demands conflict, reframe the tension: name the outcome wanted and the assumptions in conflict, propose another mechanism for the same outcome, build a small visual or interactive trial, and revise from what it shows.
- For eye tracking, define the task and the areas of interest, calibrate and check tracking quality, and compare the intended viewing order, the time to the relevant fixation and the dwell with what was observed. Read gaze beside comprehension and action, never alone.

## 10. Test early and on the hardest case

Build the smallest working version of the riskiest interaction first (a rig that exercises the one uncertain mechanism), use what it shows to revise the design, then retest the integrated result. Prototype coupled systems together, for example the real camera, the parallax, the lighting and the boundary between physical and virtual, rather than judging each alone. Choose representative states, not a hero frame: a quiet one, a dense one, a transitional one, and the harshest output; capture each with `python scripts/browser_frame_capture.py capture` and look at them.

An instructional animation is tested by asking the intended learner to predict, explain, distinguish or perform what it teaches. Use the mistaken relationship or sequence to revise cues, pacing, wording or representation, then test again.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| "B won" with overlapping intervals | Too few participants | Report the interval; collect more |
| Faster variant, lower completion | Speed bought by failure | Compare completers; report both |
| Weber fraction varies widely | Different mechanisms at different bases | Report per base; do not average |
| Interaction ignored | Main effects read alone | Compare cell means |
| Test says people liked it, behaviour says otherwise | Opinion without task | Pair both |
| Flourish tests well once and annoys in use | Repeat not tested | Test at real frequency |

## Completion checks

- [ ] The method matches the question, and what it cannot show is stated.
- [ ] Inspection findings are testable failures under a concrete task.
- [ ] Comparisons report intervals and sample size; speed is not accepted at the price of success.
- [ ] Measures were checked against rewarding failure.
- [ ] Thresholds were fitted from trials that bracket the criterion.
- [ ] Repeated use and the hardest state were tested.
- [ ] Anything not run is marked NOT RUN.
