# Domain Change, Uncertainty and Missingness

> **Load when:** the data change in structure as well as value (axis domain, scale type, categories, denominator, sample, aggregation, definition or units); an estimate carries an interval that must stay visible through a transition; or values are missing, suppressed, partial, stale, extreme, redacted or failed to load.

## Contents
- Observed change or data-system change
- Classifying structural change
- Breaks in a series
- Intervals: meaning first
- Carrying intervals through a transition
- Kinds of missing
- Honest data states
- When loading fails
- Failure signatures
- Completion checks

## Observed change or data-system change

A chart can move because the world changed, or because the data system did: wider coverage, a revised definition, a new denominator, reclassified categories, a model update, values withheld. Animation makes both look like events. Separate them before animating, and show a data-system change as what it is.

Carry the metadata that makes two states comparable (unit, population, time window, definition, denominator) on each state of the spec, so `scripts/transition_plan.py` can compare them.

## Classifying structural change

`transition_plan.py spec.json` reports every structural change and stages each one:

| Change | Report field | Staging and treatment |
|---|---|---|
| axis domain grows, shrinks or both | `y_domain_change`, `x_domain_change` | its own rescale stage, before values when growing, after when shrinking, widen-change-tighten when both; marks keep their values while the axis moves |
| categories added or removed | `category_set_changed`, `enters`, `exits` | exits first, relayout, entrances last; a new category is not an event in the world unless it is |
| categories renamed, merged, split | `renames`, `merges`, `splits` | declared mappings; gather or divide stages (see `data-identity-and-correspondence.md`) |
| units differ | FAIL `units-changed` | convert one state first; two units are two quantities |
| definition differs | WARN `definition-changed` | annotate the break at the moment it occurs, or cut |
| denominator differs | WARN `denominator-changed` | annotate the new base; a share can move with no change in the count |
| interval kind or level differs | WARN `interval-definition-changed` | an uncertainty stage that relabels the interval before values move |
| a declared domain hides data | FAIL `domain-clips-values` | widen it, or show extreme values as their own state |

A moving axis moves a fixed value on screen; a new denominator changes a percentage with no comparable change in what was counted. Stage them, or annotate them, so motion is not read as a trend. A log scale suits multiplicative change and has no zero, so bars (which encode length from zero) are refused on it.

## Breaks in a series

When the measure's definition, method or source changes partway through a series:

- do not interpolate smoothly across the break; a confident morph from the old method to the new reads as a real change;
- mark the break where it occurs (a gap, a dashed segment, a labelled rule) and keep the label on screen while the comparison is made;
- if both methods exist for an overlap period, show both briefly so the viewer sees the size of the step;
- when the caveat cannot be carried by motion, give a static explanation beside the chart.

## Intervals: meaning first

An interval drawn without a stated meaning reads as certainty it does not have. Declare it on the chart: `"interval": {"lower": "lo", "upper": "hi", "kind": "confidence", "level": 0.9}` (per-state `interval_kind` and `interval_level` when they differ). `transition_plan.py` FAILs a drawn interval whose kind is not declared.

| Kind | What it says | Not to be confused with |
|---|---|---|
| confidence | where the true parameter (a mean, a rate) plausibly lies, at a level | the spread of individual values |
| prediction | where a new observation will plausibly fall | the uncertainty of the mean (it is wider) |
| credible | a Bayesian posterior interval at a level | a frequentist confidence interval |
| empirical | the observed spread (a percentile range, minimum to maximum) | an inferential interval |
| range, tolerance | a declared acceptable or design range | an estimate's uncertainty |

Say how the interval was computed (method, level, sample) in the caption or the accessible description. A decorative glow, an arbitrary plus-or-minus percentage or a soft envelope is not an interval. Choose the drawing for the form: whiskers on bars and points, a band behind a line, a gradient or several nested bands for a distribution of outcomes, a set of alternative trajectories for an ensemble. Keep the band behind the estimate, separable from it (a lighter tint of the series colour, not the same fill), and do not use opacity for the band when opacity already encodes another variable. For ensembles, keep variability between runs apart from numerical instability.

## Carrying intervals through a transition

The interval must stay visible in every frame, moving only between real bounds:

1. **Both states have the same kind and level:** the bounds move from the before interval to the after interval with the estimate, in the value stage. The renderer and SVG builder interpolate bounds directly and check that each frame's interval contains its estimate.
2. **The kind or level changes** (a 90% interval becomes 95%): an uncertainty stage before the values relabels the interval on screen, then the bounds move from the real 90% bounds to the real 95% bounds with the values. Holding the old width while the estimate moves would invent bounds that belong to neither state.
3. **The interval disappears:** it fades at the before values, labelled, before values move.
4. **The interval appears:** it fades in at the after values, labelled with its meaning, after values settle.

Test whether the animation changes how certain the result looks: a band that fades out after the reveal, or that is absent while the estimate moves, teaches viewers the estimate is exact. A narrower band from a lower level must not read as better data; the label carries that.

## Kinds of missing

Unknown is not zero, and kinds of unknown differ. Declare each missing value's kind in its row (`"value": null, "missing": "suppressed"`):

| Kind | Meaning | Label drawn |
|---|---|---|
| `not_observed` | no observation was made for this period | no data |
| `unavailable` | the source failed or the value was lost | unavailable |
| `suppressed` | withheld (small sample, disclosure control) | suppressed |
| `redacted` | removed for confidentiality | redacted |
| `not_applicable` | the measure does not apply here | n/a |
| `pending` | not yet reported | pending |

A null with no kind is drawn as "unavailable" with a WARN asking for the real kind. A row that has both a value and a missing kind is drawn as missing, with a WARN.

Through a transition:

- a value that becomes missing fades at its last value while the missing marker comes up; it never shrinks to zero, which would imply a decline;
- a missing value that becomes known fades in at its value; it never grows from zero;
- a mark missing in both states keeps its marker;
- a missing value is never an exit: the entity persists.

Keep missingness cues stable and on screen long enough to be understood, not as a transient flash.

## Honest data states

Design each of these as a still before animating anything:

- **empty**: there is genuinely nothing (no events in the window); say so in words; an empty axis alone looks broken;
- **unavailable**: the data could not be obtained; show the last good values with their date, or say nothing is available; never fabricate current values;
- **partial**: some of the period or population is covered; mark the partial marks (a `partial: true` row draws a hatched overlay on its bar; mark partial points and lines in the caption or with an annotation) and say what is missing;
- **stale**: the data are old for their purpose; print the measured-at date where the reading depends on it;
- **extreme**: a value far beyond the others would crush the scale; show it at the edge with its number and a break marker, or as a separate panel; never clip it silently;
- **redacted**: the value exists but cannot be shown; keep its slot with the redaction label.

Communicate freshness or uncertainty only where it changes the reading; a "stale" badge on data that do not age is noise.

## When loading fails

When a chart cannot load or refresh:

- explain the failure next to the affected chart, not in a distant toast;
- keep the last good output with its date and the viewer's current orientation (filters, scroll, selection);
- say what can happen next (retry, wait, use the table);
- reveal technical detail only when it helps;
- match the visual weight to the severity; a muted style must not hide an urgent condition.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| A definition change reads as a real rise | break animated as continuous | annotate or cut at the break |
| A share jumps with no change in counts | denominator changed | label the new base |
| A band vanishes during the move | interval not carried | it moves between real bounds |
| A 95% band looks like worse data than last year's 90% | level changed silently | uncertainty stage with labels |
| Suppressed cells look like zero | missing as zero | declare the kind; draw the marker |
| An outlier flattens everything else | extreme value on a shared scale | edge marker or separate panel |

## Completion checks

- [ ] Units, definitions and denominators were compared; breaks are annotated or cut.
- [ ] Every drawn interval declares its kind, level and method, and stays visible in every frame.
- [ ] Every missing value has a kind and keeps it through the transition.
- [ ] Empty, unavailable, partial, stale, extreme and redacted states were designed as stills.
- [ ] A failed refresh keeps the last good output with its date.
