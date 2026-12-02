# Personality, Recognition and Testing

> **Load when:** you need to know whether a brand motion reads as intended: the perceived personality of a whole combination of form, colour, type and behaviour; whether marks or motion are recognisable and distinguishable; how a first impression differs from repeated use; whether a change helped; or how to set up a measure.

Measured numbers order candidates; people decide whether the identity reads. Choose the test that answers the open question and keep it small enough to run.

## 1. Personality belongs to the whole combination

Translate the intended personality into several coherent combinations of form, colour, type and behaviour, each built on a different governing idea, not a different colour on the same idea. Aaker-style dimensions (sincerity, excitement, competence, sophistication, ruggedness) help structure the alternatives, but neither a colour nor an asymmetry independently produces sincerity or competence. Test each whole combination with the intended audience, using the same copy and content across alternatives so differences in the answers come from the combination.

A coherent route changes several choices together, so a comparison of routes does not show the effect of any single choice. To learn one choice's effect, build a pair that differs in only that choice.

## 2. Choose the question, then the test

| Question | Test |
|---|---|
| Does it feel as intended before use? | first-impression ratings with controlled exposure |
| Does it feel right after doing the real task? | the same ratings after task completion |
| Does it wear well? | ratings after repeated use, at the real repeat frequency |
| Does it support the task, excite, or express identity? | separate judgements of pragmatic quality (task support), hedonic quality (stimulation) and identity, then locate each strength before deciding what to change |
| Is the clarity or the originality carrying it? | rate order and clarity separately from originality and expressive treatment, and judge the balance against the task and audience |
| Familiar or novel? | compare coherent alternatives in context, varying one expressive property while task behaviour stays reliable |
| Do looks, actions and meaning agree? | examine appearance, successful action and interpreted meaning as three connected aspects; look for an attractive surface over awkward behaviour or a working sequence that says the wrong thing |
| Does the feeling have a cause? | relate the moment to the viewer's concern, expectation and appraisal of what happened; change the event, framing or response until the intended feeling has a plausible cause for that audience |

Keep emotional ratings separate from task performance, and sample the moments you intend: first, after the task, after repetition.

## 3. Build a vocabulary only with data to support it

To turn "reassuring but lively" into something testable, elicit the audience's own words for the domain, have participants rate representative designs on semantic differentials built from those words, and see which design properties go with the resulting dimensions. Factor or principal-component analysis needs a suitable design and enough interpretable responses; with fewer, read the ratings directly. Do not claim that a feature causes a rating from a small set of whole designs.

## 4. Recognition and distinctiveness

- **Cue ablation.** Build competing variants that deliberately separate structural grammar, primitive stereotype, surface motif and palette or material. See which variants still belong to the identity, then repeat during motion. The cues that survive removal carry the identity. Removing names and logos is the simplest version: compare several events side by side and ask whether the motion voice is still recognisable.
- **Partial views.** Show crops and fragments. A project-specific opposition (rounded against faceted, dense against open, fast against slow) should still be recognisable from a part, with common ancestry between the sides.
- **Alternation.** `scripts/mark_size_ladder.py compare A.svg B.svg --alternate ab.gif --repeats 6 --seed 1` writes an A/B GIF at one size and position with shuffled order. Watch it at several sizes and in both polarities; the jump you see locates a difference in mass, baseline or centre.
- **Family sorting.** Randomise an unlabelled family, without colour or labels, and ask people to sort into the intended families and to tell members apart at the scale of use. Misclassifications point to weak shared traits, overlapping proportions or one motif overpowering the rest. Collect repeated judgements of size, weight, sharpness and alignment, test any supported mirror or rotation state, correct the repeatable outliers and reassess the whole family.
- **Difference thresholds.** To learn how much of a controlled parameter people can tell apart, present defined alternatives over repeated trials, vary the difference and measure detection or discrimination at the target viewing conditions. Detectability is not preference and not consequence for the task.
- **Distance between marks.** Compare outputs on the representation the study used (layout, colour, learned features) with a defined comparison set and normalisation. `compare` reports silhouette overlap, an 8 by 8 layout distance and an OKLab colour distance; the learned-feature distance is NOT RUN because no model is bundled. A high overlap with small layout and colour distance means easy confusion. Interpret each distance against whether you want similarity or distinctiveness, and look at the marks.

## 5. Measures that cannot reward a failure

Translate the intended improvement into an observable signal and a meaningful measure. Pair the people's own assessment with what they actually did, and check that the signal could not rise while the task fails (a faster response that is the wrong response is not an improvement). Choose only the outcomes that bear on the change.

## 6. Limits to respect

- Historical thresholds (two thirds correct, sample sizes, effect criteria) are proposals from the studies they came from. State the protocol you actually ran and what it can and cannot show.
- A smooth or preferred animation does not establish comprehension, trust or emotional success.
- Stated personality words describe the brief; a test describes a response.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Alternatives that differ only in colour | no governing idea | rebuild each on a different idea |
| Ratings that favour the prettiest frame | judged from stills | test in motion and after the task |
| Early delight, later irritation | no repeated-use sample | sample at the real frequency |
| A number that improves while people fail | measure rewards the wrong thing | pair it with task observation |
| Two marks confused in the family | overlapping silhouettes | compare, then separate by mass or layout |

## Completion checks

- [ ] The question is stated and the test matches it.
- [ ] Alternatives are whole combinations, built on different ideas, with matched content.
- [ ] First impression, post-task and repeated-use responses were not mixed.
- [ ] Limits of the protocol are stated, and no threshold is quoted as universal.
