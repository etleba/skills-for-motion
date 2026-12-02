# Small Data Forms and Their Summaries

> **Load when:** building a compact quantitative form (time-series line, status matrix, staged process, delta against a baseline, part-to-whole strip or ring, threshold marker, event strip, calendar field, distribution, state-over-time trace, rolling ratio, progress indicator) or computing the summary it shows; or animating a change in one.

Every form below is a summary, and every summary hides something. Compute it with `scripts/data_summaries.py`, keep its definition visible, and check what the reduction removed before it moves.

## Contents
- The summary tool
- Time-series line
- Status matrix
- Ordered process stages
- Change against a baseline
- Part of a whole: strip, blocks, ring
- Value against a threshold or band
- Event marks along time
- Calendar field
- Distribution
- State over time
- Rolling ratio
- Progress and activity
- Status glyphs
- Animating these forms
- Failure signatures
- Completion checks

## The summary tool

`data_summaries.py` takes one JSON file per operation and prints a report with PASS, WARN or FAIL findings that say what to do. It never reads the clock: give the reference time. Times are ISO dates, ISO datetimes or numbers, and naive and timezone-aware times are refused if mixed.

| Form | Command |
|---|---|
| rolling ratio | `data_summaries.py rolling --input spec.json` |
| state over time | `data_summaries.py intervals --input spec.json --width-px 120` |
| distribution | `data_summaries.py distribution --input spec.json` |
| events at several windows, event strip | `data_summaries.py cadence --input spec.json` |
| calendar field | `data_summaries.py calendar --input spec.json` |
| part of a whole | `data_summaries.py shares --input spec.json` |
| change against a baseline | `data_summaries.py delta --input spec.json` |
| total against subgroups | `data_summaries.py subgroups --input spec.json` (see `explanatory-information-sequencing.md`) |
| bounded feed, streaks | `data_summaries.py feed --input spec.json` (see `data-feeds-freshness-and-regeneration.md`) |

Add `--output report.json` to keep the report; it refuses to overwrite without `--force`.

## Time-series line

- **Space points by time.** Uneven samples sit at their real times; equal spacing for unequal intervals invents a rhythm. State the interval in text ("last 30 days").
- **Break the line at gaps.** Never draw across a period with no observation.
- **Keep extremes through reduction.** With more points than pixel columns, draw each column's minimum and maximum (an envelope); every-Nth sampling can delete the one spike that matters.
- **Choose the scale on purpose.** A line scaled to its own range makes a 1% wobble dramatic. Fix the scale (or include zero) when lines are compared, and say when it is local.
- **Mark what the question needs:** the latest point, the extremes, a normal band.
- **Animate an update honestly:** new points extend the line from the last real point; revised points move from their old values; a line never redraws from zero on load.

## Status matrix

For support or results across rows and columns (versions by platform):

- give every row and column an identity in adjacent text or an accessible table;
- give each state its own treatment: supported (filled), failed (cross), unsupported (dash), unknown (hollow), so colour is never the only cue;
- keep each cell's position fixed when values change or a subset is shown, so the eye finds the same cell twice;
- animate only the cells that changed, in reading order; then check the matrix in greyscale and at its smallest size, where every state must still be told apart and every cell found from its row and column labels. Two states that merge need a different glyph, not a different colour; a cell that jumps when the subset changes means the grid was rebuilt, so keep the full grid's order and close hidden rows in one step.

## Ordered process stages

Show a process (collect, check, publish) as labelled stages with their real states: active, complete, failed, skipped, unavailable. Use the actual condition that moves a stage forward, not elapsed time. Equal segment lengths say the stages took equal work; use them only when that is true or when the stages are explicitly categorical, otherwise size them by duration or work. A single percentage hides where the work stands; show the stage. Check the states against the process's own record: each stage shown complete has its completing condition logged, a failed or skipped stage shows why, and the active stage is the one the record says is running.

## Change against a baseline

Declare the baseline (last release, the same week last year), the interval, the sign, and whether the change is absolute or relative. `delta` computes all of them:

- a relative change from a zero baseline is undefined; show the absolute change;
- for percentages, the absolute change is in percentage points ("+3 pts"); a relative change of a percentage ("+3.6%") is a different number and must be labelled as such;
- for measures where lower is better (latency, errors), mark favourable direction explicitly rather than colouring "up" green.

Decide whether the settled display shows the pair, the delta or both, and make it unambiguous: `delta` returns a settled text such as "87% (+3 pts vs v2.1)". A count-up animation from zero implies a change that did not happen; animate from the baseline to the current value, or show the delta beside a still value.

## Part of a whole: strip, blocks, ring

1. **State the whole.** If the parts do not fill it, show the remainder ("unaccounted") instead of stretching the parts. `shares` refuses parts that exceed the stated whole and refuses negative parts.
2. **Order the segments** by size or by a meaningful order, and keep that order across updates.
3. **Round so the labels add up.** Rounding each share independently can sum to 99% or 101%; `shares` uses largest-remainder rounding and reports the naive sum beside it.
4. **Handle small and missing parts.** Parts below a minimum share (a couple of pixels) are merged into a named "other" or labelled outside; missing categories are listed as missing, not as zero.
5. **Check the form helps.** If the viewer needs exact values, a sorted list or bars may beat any part-to-whole shape.

**Ring or pie** is the angular branch of the same method: angles from twelve o'clock clockwise, constant radius, the same order and treatment of small and missing parts; `shares` returns `start_deg` and `end_deg` for each part. Angles are compared less accurately than lengths, so use a ring when the question is "about what share", not "which of two similar parts is bigger". Animate arcs by their angles within a fixed whole; never change the whole while arcs move, and never invent a total by growing all arcs from zero on load.

A part-to-whole form shows shares of categories. The spread of a numeric variable is a distribution (below).

## Value against a threshold or band

Place the value and the threshold (or acceptable band) on one common scale. Keep the boundary visibly distinct from the value and from any target or estimate. Show both sides honestly: a barely passing value is not an unqualified success. Values beyond the scale get an edge marker with their number, not a silent clip; an unknown value gets a hollow marker. When only pass or fail matters, a labelled state (glyph and word) can replace the scale; keep the scale when the distance from the boundary matters. Check the settled frame from its pixels (`frame_value_readback.py image` for the marker, `lines` for the boundary): the value must sit on its true side, and an out-of-range or unknown input must show its edge or hollow marker.

## Event marks along time

Place events along a declared interval to show cadence, clusters and gaps. Aggregate only when individual events cannot be resolved: `cadence` with `width_px` and `strip_window_days` bins events per pixel column, counts the columns holding several events, and lists the columns with no observation so "no observation" (a collector outage) is drawn differently from "no event". Motion can announce a new event; periodic animation must never invent occurrences: key each mark to its event record so a mark appears once per event, and remove any loop or pulse that adds marks with no record behind them. Read the pattern at more than one window first (see `temporal-encoding-and-attention.md`).

## Calendar field

`calendar` lays dated values into week columns and weekday rows:

- **Declare the week start** (Monday, Sunday or Saturday) and the covered interval; the first and last weeks are usually partial and the report says how many days each holds.
- **Bin events to dates in the audience's timezone** before building the field; a UTC date can put an evening event on the wrong day.
- **Keep zero and missing apart:** an explicit zero is a value; a day with no record, or a declared missing kind, is missing and is drawn differently.
- **Fix the scale when periods are compared.** Thresholds from the current period's maximum (`"thresholds": "local"`) make the same count look different next month; the report warns. Give fixed thresholds instead. Negative counts are refused.
- **Keep positions stable** when revealing or updating: a new day appears in its slot; existing cells never shift.

## Distribution

When the question is about spread, show it instead of one mean or one share. `distribution` returns n, missing, range, quantiles (linear interpolation between order statistics), a histogram by Freedman-Diaconis, Sturges, square-root, a bin count or explicit edges, kernel-density modes, skewness and Tukey outliers.

- Choose bins from the comparison and the pixels available; report the rule.
- Keep n and the range visible.
- Read the findings before simplifying: two modes, a long tail or outliers mean a single number would mislead.
- Values outside explicit bin edges are counted and reported, never dropped.

## State over time

`intervals` turns availability or other discrete states into a clean trace:

- intervals are sorted, clipped to the window, and same-state overlaps merged; conflicting overlaps (up and down at once) FAIL until the source is resolved;
- gaps become "unknown", drawn as their own pattern, never as up or down;
- an open current interval (no end yet) closes at the window end and is reported as open; update it in place without rewriting history;
- the report gives uptime over observed time and over the whole window: when they differ, say which one is shown;
- with `--width-px`, interruptions narrower than one pixel are listed: widen them to a visible minimum and say that they were widened.

This differs from event marks (points in time) and from a single uptime percentage (which hides when failures happened).

## Rolling ratio

A rolling success rate needs, and `rolling` reports:

- the window: time-based (`{"type": "time", "days": 30}`) or event-count (`{"type": "count", "n": 50}`);
- the eligible denominator (which events count; mark others `"eligible": false`);
- empty windows, windows with fewer than `min_events`, and windows that began before observation (partial);
- the weighted ratio beside the equal-weight one when events carry weights (exposure, duration).

The ratio is recomputed at each event; animate it in steps at those events, never as a smooth continuous quantity, and print the window and denominator beside it.

## Progress and activity

Choose by what the system actually knows:

| The system knows | Show |
|---|---|
| the fraction of work done | determinate progress bound to completed work |
| only that work is happening | an indeterminate activity indicator |
| that an action finished | an inline confirmation in place |
| nothing yet, briefly | nothing (a flash of a spinner is worse than a short wait) |

Bind a determinate bar to real completed work. Smoothing irregular progress must not overstate completion; a stall shows as a stall; failure replaces the bar with the failure and a way forward; work that runs past its estimate says so rather than sitting at 99%. Check it by logging the bar's value beside the completed work at every update: the bar never runs ahead of the work, a stall holds flat, and the failure and overrun states each appear when forced in a test run.

A moving texture inside a progress bar (ribs, a sheen) can change how the wait feels without touching the amount. Animate the texture independently of the fill, test direction and speed (a texture moving against the fill direction can make waiting feel shorter), keep the fill honest, and stop the texture under reduced motion. If viewers read the texture's speed as progress, slow it or make it uniform; if it keeps moving through a stall and hides it, stop the texture when progress stops.

Bound every repeating activity indicator by time, iterations or visibility, and let it settle into an informative state: "still working", "stopped", "failed". Stopping the motion must not imply success.

## Status glyphs

Build status marks for matrices and strips from a recognisable base plus a state modifier (a document plus a tick, a server plus a cross), balanced in position, overlap and weight at every size used. Draw a family of glyphs against shared keylines and reference shapes, correcting apparent size and weight before position, and check each at its real size in every state.

## Animating these forms

- Start from the previous values, never from zero; keep each mark's identity.
- Keep missing as missing through the move: a value that becomes missing fades where it stands.
- Do not let animation make an estimate look more certain or hide an interval.
- Land on the exact final value; label numbers in their own domain (integers as integers).
- Rebuild with `chart_transition_render.py` or `data_motion_builder.py` when the form is a bar, point or line chart (see `staged-statistical-transitions.md`).

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| Labels add to 101% | independent rounding | `shares` largest-remainder percentages |
| A spike disappears in the sparkline | every-Nth sampling | per-column min-max envelope |
| A brief outage vanishes | sub-pixel interval | `intervals --width-px`, widen and say so |
| "Unknown" drawn as up | gaps not filled | `intervals` fills them as unknown |
| A streak or total from a truncated page | partial feed | `feed` pagination findings |
| A quiet week read as abandonment | one window | `cadence` at several windows |
| Calendar intensities not comparable across months | local thresholds | fixed thresholds |
| "+3%" for a three-point change | percentage points confused with percent | `delta` with `units: "%"` |
| A bimodal population summarised by its mean | one number for a spread | `distribution` modes, show the shape |

## Completion checks

- [ ] The summary was computed by `data_summaries.py` and its definition (window, denominator, baseline, bins, week start, whole) is visible.
- [ ] Missing, unknown and zero are visibly different; brief events and extremes survive reduction.
- [ ] Percentages add up, ring angles come from the stated whole, deltas name their baseline and units.
- [ ] Progress is bound to real work; activity indicators are bounded and settle.
- [ ] Changes animate from previous values with identity kept and land exactly.
