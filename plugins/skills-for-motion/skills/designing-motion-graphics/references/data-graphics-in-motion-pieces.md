# Data graphics in motion pieces

> **Load when:** a designing-motion-graphics piece carries real data: choosing the encoding, animating a change between states, building a compact chart, or deciding how much a graphic may embellish what the numbers say.

## Contents
- Before drawing
- Animating a change of data
- Compact forms and what each must keep honest
- Totals, groups, uncertainty and distributions
- Expressive mappings and word layouts
- Failure signatures
- Completion checks

The data itself (freshness, source, units, denominators) is the job's responsibility; the rules here are the ones that change how the graphic is built and moved. Lay charts out with the composition tools (`scripts/layout_audit.py grid`, `spacing`, `space`) and drive value changes with `python scripts/track_timeline.py eval` (a keyframe track with a separate easing per interval, sampled per frame).

## Before drawing

- **Complexity.** Separate the complexity needed to understand the content from the complexity the presentation imposes, and reduce only the second. After regrouping, reordering or removing competing signals, test comprehension rather than assuming it improved.
- **Embellishment.** Test a meaningful embellishment against a plain presentation for immediate reading and for later recall. Keep a decorative or narrative cue when it helps memory without distorting the information; remove it when it changes what the marks say.
- **Density.** Calibrate density to the task, the expertise, the content and the input condition. Adjust local component height, internal spacing and spacing between regions separately, compare compact and spacious versions on the real search, reading and selection tasks, and keep hit regions usable when visible controls get denser.
- **Channels.** Choose by the question: common-baseline position or length for magnitude; an explicit whole for composition; meaningful order, time or space for sequence; colour for category or state; edges or connectors for defined relationships. Keep units, denominators, scale and legible exact values where they matter, and check that combined encodings can be told apart.

## Animating a change of data

Animate a change with persistent object identity, compatible scales and coordinated marks, labels and axes, and keep the prior context and an eventual complete comparison state visible. Say what kind of change it is (addition, removal, reorder, rescale or value update) and animate that, rather than replaying every value from zero. Value change and axis rescale are separate events: if both happen, stage them, or the bars appear to change when only the scale did. Interpolate a number in its own domain (a count, a percentage, a duration) and land exactly on the final value; a counter is not a text morph. Pair the transition tool (`transition_correspondence.py`) with stable ids for the marks, so each bar or point keeps its identity.

Compare related views by small multiples when simultaneous inspection beats a sequential reveal: coordinate scale, units, ordering and local labels across the set, and do not let motion make the viewer hold one panel in memory while another plays.

A bounded feed supplies the numbers: collect it, normalise records, state the aggregation and de-duplication choices, and hand the graphic usable values plus availability and the time window. Check pagination, missing dates and partial fetches before computing totals, rankings or streaks; an unnoticed partial fetch becomes a confident wrong number.

## Compact forms and what each must keep honest

- **Time series line.** Spacing in time, value scale, gaps and the labelled interval must preserve the trend asked about; keep enough context for comparison and check that the reduction neither hides extremes nor invents continuity across a gap.
- **Calendar field.** Place dated values by explicit day and week positions with a declared colour or intensity mapping, keep missing dates distinct from zero, show the interval and the scale, and hold positions stable when revealing or updating.
- **Matrix or strip of states.** Use explicit row and column identities and distinct treatments for supported, unsupported, failed and unknown; keep positional correspondence when values update or the visible subset changes.
- **Staged process.** Label the stages and their real transition conditions, and separate active, complete, failed, skipped and unavailable. Equal segment lengths imply equal work; use them only when it is true.
- **Change against a baseline.** Declare the prior value or comparison baseline, retain units, interval and sign, say whether the change is absolute or relative, decide whether to show the pair, the delta or both, and keep the settled result unambiguous.
- **Part to whole.** A segmented strip needs a stated denominator, an ordering, and a policy for rounding, small parts and missing categories; check that the marks support the comparison better than text would.
- **Threshold.** Put the current value on a labelled common scale against the boundary or band, keep the boundary distinct from a target, an estimate and an observed value, show both sides, and handle out-of-range and unknown input.
- **Event marks along an interval.** Show cadence, clustering and gaps; aggregate only when individual marks cannot be resolved; keep no event separate from no observation.
- **State over time.** Keep interval length proportional to elapsed time, show unknown observation as itself and not as success, clip intervals to the window, and preserve brief consequential interruptions when reducing resolution. This differs from the event strip and from a single uptime figure.
- **Rolling ratio.** Declare the window (time-based or event-count) and the eligible-event denominator, handle empty and incomplete windows, tell equal-weight events from weighted exposure, and animate the changing summary without implying a continuously observed quantity.

## Totals, groups, uncertainty and distributions

- **Total against subgroups.** Before animating an aggregate conclusion, compare the total with meaningful subgroups. A favourable total can hide a group's decline or a changed mix. Recover segment definitions, sample sizes and comparable periods; examine within-group results and group weights; show the contrast on consistent scales with missing information explicit. That decides whether the sequence shows one trajectory, parallel group trajectories or a qualified conclusion. Unknown segmentation never justifies saying every group improved.
- **Distribution.** Show a numeric distribution, not only a mean or a share: choose bins or a quantile or density summary from the comparison task and the resolution, keep the sample size and the meaning of the range, and check that a small-scale simplification does not hide several modes, tails or outliers.
- **Uncertainty.** Show an estimate with a band whose meaning and calculation are stated (confidence, prediction or empirical spread are different things), control overlap and opacity, and test whether animation changes the apparent certainty or hides the interval. A decorative envelope or an arbitrary percentage is not an interval.

## Expressive mappings and word layouts

- **Scene mappings.** Map a real variable to an expressive scene property (density, terrain, light, weather, growth, physical passage) with a defined mapping and stated limits, and keep an exact reading or explanation where the scene alone cannot carry the quantity.
- **Weighted words.** Choose an explicit weight-to-size relation, measure each shaped word's actual drawn bounds, search candidate positions and reject overlaps and boundary violations (`layout_audit.py contact` finds overlapping boxes among the placed words), keep the accepted positions, and report the words omitted when a finite canvas cannot hold them.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Bars seem to change when the axis rescaled | value change and rescale animated together | stage them |
| Everything counts up from zero | change type ignored | animate the real change with persistent ids |
| A confident total is wrong | partial or paginated feed | check completeness before aggregating |
| Missing looks like zero | no distinct unknown state | give unknown its own mark |
| The average improved, a group worsened | subgroups not compared | show group contrast or qualify the claim |
| Decoration changes the reading | embellishment untested | compare against the plain version |

## Completion checks

- [ ] The channel, scale, units and denominator are chosen for the question, and exact values stay available where needed.
- [ ] Each change is animated as the kind of change it is, with persistent identity.
- [ ] Missing, unknown and zero are distinct; totals were checked against subgroups.
- [ ] Intervals, bands and windows are declared, and embellishment was tested against a plain version.
