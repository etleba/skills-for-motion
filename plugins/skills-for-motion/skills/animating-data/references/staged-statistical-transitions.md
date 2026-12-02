# Staged Statistical Transitions

> **Load when:** animating a chart from one data state to another: ordering exits, axis rescales, layout changes, value updates, reorders, merges, splits and entrances; timing the stages so each dependency finishes before what depends on it starts; and building the transition as frames or as an SVG.

## Contents
- Why stage at all
- The staging rules
- The chart-transition spec
- Plan the stages
- Time the stages
- Group property changes
- Values change in their own domain
- Render frames and an SVG
- Other structural changes
- Choosing the transition by what it keeps
- Failure signatures
- Completion checks

## Why stage at all

When a chart changes its data, scale, layout and order at once, the viewer cannot tell what changed. Staging changes one frame of reference at a time so each change can be attributed: hold the axis still while values move, hold the values still while the axis rescales, hold the layout while bars grow. A stage exists only when it corresponds to a real analytical change.

## The staging rules

These are what `scripts/transition_plan.py` applies; they also judge any hand-timed schedule.

1. **Exits first, at their own values.** Marks that end fade where they stand before anything moves, so their space is free and they never pass through a false value. Shrinking an exit to zero tells the viewer the value fell to zero.
2. **An axis rescales in its own stage, with every mark keeping its data value.** Marks move only because the scale under them moves.
3. **Rescale before values when the domain grows; after values when it shrinks.** The new values need room before they arrive; the old values need room until they have left. When one end grows and the other shrinks, widen to cover both states, change the values, then tighten. No visible value is ever outside its axis.
4. **The layout opens before values move** (bar slots for new categories, remaining bars to their new places), keeping the old order.
5. **Values change with every axis still.** Intervals move between their real before and after bounds; missing values fade at their last value.
6. **A reorder follows the values that justify it.** Sorting before the new values are shown makes the order look arbitrary.
7. **Entrances last, at their values.** A new mark appearing next to marks still showing old values mixes two times in one frame.
8. **Each stage starts after what it depends on has finished and held.** Overlap is allowed only where declared.
9. **Pause where the analysis turns:** after a rescale (so the new axis is read) and after the values settle (so the comparison is made).

The merge (parts gather into the whole) runs before the layout changes and the split (a whole divides into its parts) after the reorder. Parts and whole converge on one place, so their bars cross-fade while their category and value labels take turns: the old labels are gone by the half-way point and the new ones arrive after it, so two labels never share a spot (frames and SVG both do this). An interval whose definition changes is relabelled in its own stage before the values move (see `domain-change-uncertainty-and-missingness.md`).

## The chart-transition spec

All the chart tools read one JSON spec, checked against `assets/chart-transition.schema.json`:

```json
{"chart": {"type": "bar", "key": "city", "label": "city", "y": {"field": "share", "label": "weekly users (%)"},
           "interval": {"lower": "lo", "upper": "hi", "kind": "confidence", "level": 0.9},
           "order": "value-desc", "labels": true, "format": {"decimals": 0, "suffix": "%"},
           "comparison": "ghost", "title": "Weekly public transport use", "width": 640, "height": 360},
 "before": {"label": "2023", "units": "% of adults", "definition": "used bus, tram or train at least weekly",
            "rows": [{"city": "Leeds", "share": 31, "lo": 28, "hi": 34}]},
 "after":  {"label": "2024", "units": "% of adults", "definition": "used bus, tram or train at least weekly",
            "rows": [{"city": "Leeds", "share": 33, "lo": 30, "hi": 36},
                     {"city": "Cardiff", "share": null, "missing": "suppressed"}]},
 "mapping": [], "timing": {"values": 0.9}, "holds": {"values": 0.5},
 "stagger": {"per_item_delay": 0.04, "max_spread": 0.3}}
```

- `chart.type` is `bar` (band x, zero baseline), `point` (two linear, log or time axes) or `line` (series over a linear or time x).
- `chart.key` is the identity (a field or a list of fields); `line` charts key points by `series` and x.
- `order` sorts bars (`data`, `key`, `value-desc`, `value-asc`); a state's `order` list overrides it.
- `comparison: "ghost"` leaves a thin mark at each bar's before value once values move, so the final frame is a complete comparison.
- `units`, `definition` and `denominator` on each state are compared; a difference is a break (see the domain reference).
- `timing` and `holds` override the default seconds per stage (exit 0.4, merge 0.7, rescale 0.6, relayout 0.6, values 0.8, reorder 0.7, uncertainty 0.5, split 0.7, enter 0.45; holds after rescale 0.2, values 0.4, uncertainty 0.3).
- `stagger` delays items within a stage in layout order (left to right), and `max_spread` caps the total so many items do not drag.

## Plan the stages

`transition_plan.py spec.json --output plan.json` returns:

- `changes`: exits, entrances, persisting keys, value changes, missingness changes, merges, splits, renames, whether the category set changed, whether a reorder is needed, and how each axis domain changes (`none`, `grow`, `shrink`, `both`) with the before, union and after domains;
- `schedule`: each stage with its operation, keys, purpose, dependencies, start, end and hold;
- `findings`: definitional breaks, undeclared missing kinds or interval meanings, and the results of sampling the whole transition (60 states a second by default; `--fps` changes it): FAIL when a visible value or interval bound leaves its axis (`clipped`), an interval excludes its estimate, a value moves outside a value stage, an axis moves outside a rescale stage, or the last frame does not show exactly the after data.

To check a hand-timed transition, put a `schedule` (stage ids from the plan with `start` and `end`) in the spec and run the same command; it is held to the same rules and FAILs, for example, when values grow before the axis has room. Typical durations: a rescale 0.5 to 0.8 s, value changes 0.6 to 1.0 s, a reorder of many bars 0.6 to 0.9 s with a capped stagger. Give large reorderings enough time for the eye to follow, and keep travel short when the task is direct comparison.

## Time the stages

`transition_schedule.py` builds or checks a schedule for any staged sequence, chart or not:

- `transition_schedule.py build schedule.json --output timed.json [--fit-total 4.0]` computes the earliest start of each stage from its duration, dependencies, `lag` and `hold_after`; `items` (`count`, `item_duration`, `per_item_delay`, `max_spread`) expand a staggered stage and cap its spread; `--fit-total` scales every time so the whole fits a slot while keeping every relationship.
- `transition_schedule.py check schedule.json` takes authored `start` and `end` and FAILs every stage that starts before a dependency has ended and held (`starts-before-dependency-ends`, with the time it may start), as well as cycles, unknown or duplicate ids and negative durations.

The rule is `start ≥ end(dependency) + hold_after(dependency) + lag`. A negative `lag` declares a deliberate overlap of that many seconds (a value change may begin while a rescale eases out); undeclared overlap is a defect. A duration of 0 is an instant cut. Both commands report the critical path, the total, every span with the stages active in it, gaps, overlaps, peak concurrency against `max_concurrency`, and the segments that `pause_after` creates for viewer-controlled stepping.

## Group property changes

When marks change several properties (x, width, colour, size) and the question is which to change together, `transition_cost_optimizer.py costs.json` partitions them. Input (`assets/transition-cost.schema.json`): the `properties`, each item's `from` and `to`, optional `property_scale`, `separate` (properties that must stand alone, such as an axis domain), `order_hint` and `max_properties_per_stage`. It normalises each property's change so units do not decide, groups properties that change on the same items (cosine similarity of their per-item change, `--similarity 0.8`), runs the largest change last and alone, and reports items missing a from or to state (entrances and exits, which stage on their own) and duplicate ids.

Marks that move together in one stage are read as a group (common fate). Use that on purpose: move a group together when it belongs together; never move unrelated marks in step by accident.

## Values change in their own domain

Interpolate a value in the space its axis uses and land exactly on the final value:

- linear axes interpolate linearly; log axes interpolate geometrically, so a change from 10 to 1000 passes 100 halfway;
- displayed numbers keep their type: counts show whole numbers, percentages fixed decimals, dates whole days (`format.integer`, `format.decimals`);
- the last frame shows the after value exactly, not a rounding of it;
- an unknown value never tweens: it fades out at its last value, or fades in at its new one;
- intermediate states must not imply impossible values (a negative count, a category between two categories) or a measurement that was never taken; when the intermediate frames are illustrative rather than observed, say so;
- never replay all values from zero: start from the previous state.

## Render frames and an SVG

**Frames** for review, video and reading back:

`chart_transition_render.py spec.json --frames-dir out/frames --sheet out/sheet.png --final out/final.png --report out/report.json [--fps 30] [--scale 2] [--video out/chart.mp4] [--plan plan.json]`

It draws every frame with Pillow from the real rows: bars, points or lines; ticks that fade between the old and new sets at positions the moving scale gives them; intervals (whiskers, or a band on lines); missing markers labelled by kind; value labels in their own format; ghost ticks; and the before and after state labels crossing over with the values. The contact sheet shows the first frame, every stage start and end, and the settled frame. The report holds the plan, the findings and every frame's mark values with pixel geometry and the axis domains, which `frame_value_readback.py` uses to check the delivered pixels. `--video` encodes H.264 through imageio-ffmpeg's bundled ffmpeg, reported NOT RUN when it is absent. Mark colours should differ from the interval, ghost and missing colours so frames can be read back by colour.

**SVG** for the web:

`data_motion_builder.py chart spec.json --output chart.svg [--report r.json] [--samples-per-stage 8]`

It samples the same model at every stage boundary and inside each stage and writes SMIL animations that begin at 0 s and freeze on the final state. The base attributes are the final state, so a host that never animates, a screenshot and a reduced-motion viewer all see the settled comparison; a still copy hidden by a presentation attribute is swapped in under `prefers-reduced-motion`. Bars and points carry animated interval whiskers; value labels appear once values have settled; point and line charts carry animated x ticks and labels (dates on a time axis); line charts are drawn as keyed segments (their bands and missing markers appear in frames only, and the report says so).

`data_motion_builder.py` keeps three simpler builders:

- `marks --source a.json --target b.json --output m.svg [--engine css|smil] [--duration 0.7] [--stagger 0.05] [--max-spread 0.3] [--easing ease-in-out]`: a keyed transition between two mark sets already in screen coordinates (`{"marks": [{"id", "x", "y", "r", "opacity", "fill"}]}`); entering marks fade in where they land, exiting marks fade out where they stood, the base state is the target, and the CSS engine honours reduced motion;
- `axis --domain 0,47 --count 5 --output axis.svg` or `--ticks 0,10,20`: a static axis with nice ticks (`--orient bottom|left`);
- `annotations --input notes.json --plan plan.json --output cues.json [--reading-rate 3.5]`: enter, hold and exit times, with `"after_stage": "values"` anchoring a caption to the end of the change it explains (see `labels-numbers-and-localisation.md`).

## Other structural changes

- **Filtering** is an exit (or entrance) of the filtered marks, then a relayout, then a rescale if the domain changes. Keep a ghost or a count of what was filtered when the viewer may need it.
- **Aggregation** is a merge (parts gather into wholes, with the aggregation stated); disaggregation is a split. A clone that multiplies one mark into its units must give each copy a destination and resolve into meaningful end states.
- **Chart-type changes** (bars to dots, a bar chart to a stacked bar) run through a shared intermediate: change one geometric property per stage (bar width shrinks to a dot at the same value; the axis keeps its scale), and never morph through shapes that mean nothing. When no shared intermediate exists, cut with the before state available.
- **Stacked and area charts**: decide at every midpoint which layer owns each boundary; when a layer's value changes, the layers above it move with it, and a reader can mistake that movement for their own change. Stage the changed layer, or move to small multiples.
- **Zooming is not rescaling.** A camera zoom enlarges marks and labels together and changes their apparent importance; an axis rescale keeps marks the same size and changes only positions. Use a zoom only when the hierarchy itself changes.
- **Keep the scaffold fixed:** plot area, margins, axis positions and title stay put while the data move, unless the layout change is itself the stage.

## Choosing the transition by what it keeps

Pick a transition for the relation it preserves: position (a mark moves), value (a bar grows), identity (a shared element), shape (a morph between corresponding forms), or nothing (a cut). An ornamental wipe that keeps no relation only adds time.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| Bars poke through the top of the chart, then the axis catches up | values before the rescale on a growing domain | `transition_plan.py`; it FAILs `clipped` on an authored schedule |
| The axis moves and so do values, and nobody can say which changed | rescale and values in one stage | separate stages |
| A stage starts while its prerequisite is still moving | dependency not respected | `transition_schedule.py check` |
| New bars appear next to old values | entrances before values | entrances last |
| A sort looks arbitrary | reorder before the values that justify it | reorder after values |
| A missing value drops to zero | missing interpolated as zero | declare its kind; it fades at its last value |
| Thousands of marks travel as spaghetti | long travel with no trackable correspondence | fewer marks, aggregate, or cut |
| A log-scale value overshoots halfway | linear interpolation on a log axis | interpolate in log space |

## Completion checks

- [ ] `transition_plan.py` ran on the real states with no FAIL; every stage corresponds to a real analytical change.
- [ ] Rescales are their own stages and on the right side of the values; nothing is clipped at any frame.
- [ ] Every dependency finishes (and holds) before its dependant starts; overlaps are declared.
- [ ] Values interpolate in their axis's space and land exactly; missing values never tween.
- [ ] Frames or the SVG were produced by the tools, viewed at speed and read back (see `verification-accessibility-and-handoff.md`).
