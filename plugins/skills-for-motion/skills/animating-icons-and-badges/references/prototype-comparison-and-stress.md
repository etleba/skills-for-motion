# Prototype Comparison and Stress

> **Load when:** comparing badge approaches (formats, motion mechanisms, loop or settle, static), stress-testing a candidate, testing whether people read it as intended, or choosing between alternatives with conflicting criteria

## Build alternatives that differ in mechanism

Compare only approaches that could really ship on the target: static SVG, SMIL, CSS, a raster format, a scripted widget, settle versus loop. Hold the content, size and context constant so the comparison isolates the mechanism. Build enough real behaviour that the comparison is not hypothetical: a mockup of an animated GIF is not a GIF on the host.

When two good demands collide ("the badge must catch the eye" against "a badge row must stay calm"), state the specific collision and test its hidden assumptions before compromising. Often the difference is context, scale or sequence (catch the eye once on first visit, stay calm afterwards) rather than a true trade-off. Keep both demands alive long enough to look for a third construction; if they really cannot both be met, choose the priority openly and inspect the consequence instead of averaging.

## Stress the real conditions

Push each candidate through the cases most likely to break it:

- smallest delivered size and highest pixel ratio;
- light, dark and high-contrast backgrounds, and forced colours;
- the longest real value (a 12-character version, "unavailable", a translated label) and the shortest;
- first view and the tenth view; reload and revisit;
- reduced motion, the host's fallback, offscreen and paused;
- the byte budget and a slow connection.

Push magnitude and time too: twice and half the travel, a faster and a slower run, more and fewer items in a micro-widget, then combinations of the dimensions that interact. Note the first function lost (the value becomes unreadable, the row starts to flicker), the cost that becomes dominant, and the usable range; change the construction where those failures fall inside real use.

Use native rendering on the real host (screenshots, screen recordings), not the design tool's preview.

## Tell apart forms by alternation and repetition

- **Alternation**: flip quickly between two candidates at the same position and size, in random order, repeated across sizes and both polarities. A perceived jump shows a difference in mass, baseline or centre that side-by-side viewing hides.
- **Family judgements**: shuffle the members of a symbol family with labels removed and collect repeated judgements of size, weight, sharpness and alignment, including mirrored or rotated states the family supports. Correct the outliers that keep being picked, then re-judge the whole family.
- **Difference thresholds**: when choosing a parameter (a pulse amplitude, a colour step), present pairs that differ by controlled amounts over repeated trials under the real viewing conditions, and find the smallest difference people detect. Detectable is not the same as preferred or useful; keep those questions separate.

## Test reading with people, not with ratings

- **First action**: give an unfamiliar person a concrete task ("find whether the latest release passed its tests") and watch the first thing they look at or click, their errors and recovery. Do not ask which element looks most prominent.
- **Controlled comparison**: when a decision depends on whether motion helps, compare variants with task success, errors and time, holding content, exposure and other changes equal, assigning variants fairly and counterbalancing order. Look at the uncertainty before crediting the motion; more trials from the same people are not more people.
- **Impression over time**: a first impression, the reaction after doing the real task, and the reaction after repeated use differ; animated badges often charm on first sight and annoy on the twentieth. Sample those moments separately and keep emotional ratings apart from task performance.
- **Measure what the change is for**: translate the intended improvement ("people notice a failed build sooner") into an observable signal (time to first click on the failing badge) and pair it with a direct question about the experience. Check the measure cannot reward a failure, such as clicks caused by confusion.

## Choose among alternatives without hiding failures

1. **Apply hard requirements first.** Remove any candidate that fails a non-negotiable requirement: unreadable at size, no static fallback, flashing, breaks the host.
2. **Remove dominated candidates.** Drop a candidate only when another is at least as good on every criterion and better on one, with each criterion's direction (minimise bytes, maximise legibility) declared. Keep candidates that are better on different criteria; that is a real trade-off.
3. **Weigh what remains, if compensation is meaningful.** Score each criterion with its own value function, anchored at the credible worst and best levels, and combine with explicit weights. Set the weights by asking how much moving each criterion from worst to best is worth compared with the others, not by importance in the abstract; revisit them if a range changes. Do not count one property twice under two names.
4. **Test the conclusion.** Vary the weights and uncertain scores over plausible ranges, and drop criteria or candidates one at a time, to see whether the ranking holds. Report the range tested, not universal robustness.

Record subjective weights as judgements, and keep the decision rule and the chosen fallback in the production record, not every experiment's output.

## Failure modes to catch

- Mockups compared instead of working prototypes on the host.
- A file-size win that breaks meaning or access.
- One weighted score hiding an incompatibility or a hard failure.
- No repeated-view or embed test.
- Preference ratings presented as comprehension.

## Completion checks

- [ ] Alternatives differ in mechanism and hold content constant.
- [ ] Stress cases match the real target, including size, theme, long values, repetition and fallback.
- [ ] Reading was tested with a task, not with a prominence question.
- [ ] Hard requirements were applied before any weighting, and the ranking was tested for sensitivity.
