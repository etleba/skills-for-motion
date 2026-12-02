# Compact Data Displays

> **Load when:** putting data into a badge or micro-widget: a sparkline, tiny bars, a part-to-whole strip, a status matrix, a state timeline, event marks, a calendar field, a threshold marker, a delta, a distribution or an uncertainty band; or animating a change in such a display

A few pixels can show a trend, a share or a pattern of states, but they lose exact values, small differences and anything the reduction hides. Every display here has to stay honest at size.

## Start from the question and the channel

Choose the encoding from what the viewer must judge:

- **magnitude** along a common baseline: position or length (bars, a sparkline);
- **part of a whole**: a segmented strip with a stated whole;
- **order, time or place**: position along an axis or in a grid;
- **category or state**: shape first, colour second;
- **relationship**: a line or an edge, only when the relation is defined.

Keep units, the denominator, the interval and the scale available (on the badge, in its alt text or on the linked page) whenever the viewer needs them, and keep an exact reading somewhere when the mark only shows shape. If the display combines encodings (colour and length), check they can be read apart.

Assign each visual feature to one distinction the viewer must find. Varying an irrelevant feature (random hues on bars) slows the search for the relevant one. Reinforcing one meaning with two cues (red and a cross for failure) helps; using two cues for two independent quantities in a tiny mark usually fails.

Separate the complexity the data needs from the complexity the drawing adds. Remove gridlines, borders and decorative fills before removing data. A small embellishment that helps people remember the display (a recognisable icon at the series end) can stay if it does not distort the data; test the plain and embellished versions for both reading and recall.

`microvisual_lab.py` builds each display below as SVG from a JSON spec, with a `<title>` and a suggested alt text, and reports what the reduction hides.

## Sparkline: trend over time

- Space points by time, not by index, when samples are uneven (give the tool a `times` array of the same length); show the interval ("last 30 days") in text.
- Break the line at missing values; never interpolate across a gap you did not observe.
- When there are more values than pixel columns, plot the minimum and maximum of each column (an envelope) so peaks and dips survive; plotting every Nth value can delete the one spike that matters. The tool switches to an envelope automatically.
- Mark the latest point, and the extremes when they matter. A shaded band can show a normal or target range.
- Keep the vertical scale honest: a sparkline scaled to its own minimum and maximum makes a 1% wobble look dramatic. State or fix the scale when values are compared across badges.

## Bars: small comparisons

- Bars start at zero. Negative values go below the baseline.
- Missing values look different from zero: a hatched stub against a thin baseline tick.
- Bars narrower than about a pixel cannot be compared; use a sparkline or fewer bars.
- When values update, animate from the previous values to the new ones with each bar keeping its identity (`"previous"` and `"animate": true`), not from zero.

## Part-to-whole strip

- Declare the whole. If the parts do not fill it, show the remainder as "unaccounted" rather than stretching the parts.
- Order segments by size or by a meaningful order, and keep that order stable across updates.
- Segments thinner than a couple of pixels disappear; the tool reports them and can merge them into "other". Say how rounding and small categories were handled.
- A part-to-whole strip shows shares of categories; it is not a distribution of a numeric variable (below).

## Status matrix

For support or test results across rows and columns (versions by platform):

- give each state a distinct shape (filled square for supported, cross for failed, dash for unsupported, hollow ring for unknown) so colour is not the only cue;
- keep every cell's position fixed when values change or a subset is shown;
- put row and column labels in adjacent text or on the linked page; they do not fit inside 8 px cells.

## Categorical colours

Build a set of category or state colours one at a time. Add a candidate, then check every pair that will appear together against each background and under protanopia, deuteranopia and tritanopia simulation (`badge_colour_check.py` reports OKLab distances per vision type and flags close pairs). Change or drop colours that collide, and give every category a stable non-colour identifier as well: a shape, a letter, a position. Keep the same colour for the same category everywhere it appears.

## Multi-stage process

Show an ordered process (build, test, publish) as labelled stages with their real states: active, complete, failed, skipped, unavailable. Equal segment lengths imply equal work; use them only when that is true or when the stages are explicitly categorical. A 20 px badge shows only the aggregate state; the staged view needs a micro-widget (48-120 px).

## State over time

For availability or other discrete states over a window:

- keep each interval's length proportional to elapsed time and clip intervals to the stated window;
- show "unknown" or "not observed" as its own pattern, never as up or down;
- preserve brief consequential interruptions: an outage shorter than a pixel would vanish, so widen it to a visible minimum and report that it was widened.

This is different from point events (below) and from a single uptime percentage, which hides when failures happened.

## Event marks

Place events along a stated window to show cadence, bursts and gaps. When several events fall in one pixel column, aggregate them visibly (a taller or darker mark) and say so. Mark windows with no observation (a collector outage) differently from windows with no events.

Look at the pattern at more than one window before turning it into motion or a summary. A repository with no commits in the last week may be seasonal, not abandoned; compare the recent window with longer history, and separate recurrences, long holds and bursts.

## Calendar field

Lay dated values in week columns and day rows with a declared start of week. Declare the intensity thresholds. Missing days look different from zero days. Keep positions stable when new days arrive; show the covered interval.

## Threshold and band

Place a current value against a labelled threshold or acceptable band on a common scale. Keep the threshold visually distinct from the value and from any target or estimate. Show values beyond the scale with an edge arrow rather than clipping them silently, and show an unknown value as a hollow marker.

## Change against a baseline

When showing a change, state the baseline (last release, last week), the interval, the sign and whether the change is absolute (+3 points) or relative (+3%). Decide whether the badge shows the pair, the delta or both; the settled state must be unambiguous ("87% (+3 vs v2.1)").

## Distribution and uncertainty

- **Distribution**: when the question is about spread, show a compact histogram, a quantile strip or a density, chosen for the comparison and the available pixels, and keep the sample size. Check that the simplification does not hide a second mode, a tail or outliers. One mean hides all of these.
- **Uncertainty**: show an estimate with its interval and say what the interval is (a confidence interval, a prediction interval, an observed range) and how it was computed. Keep the band visible but behind the estimate. Animation must not make the estimate look more certain (a band that fades away after the reveal) or hide the interval. A decorative glow is not an interval.

## Rolling ratios

A rolling success rate needs a declared window (the last 30 days or the last 50 runs), a clear denominator (which runs count), and a rule for empty or partial windows ("not enough runs"). Equal-weight runs and time-weighted exposure give different numbers; say which. Do not animate the ratio as if it were a continuously measured quantity.

## Totals and subgroups

Before showing an aggregate improvement, compare it with the meaningful subgroups. An overall pass rate can rise while one platform gets worse, or because the mix of runs changed. Recover segment definitions, sizes and comparable periods; show parallel subgroup marks or a qualified statement when they disagree. Unknown segmentation cannot justify claiming every group improved.

## Small multiples

When a viewer needs to compare several series at once (each platform's trend), a row of small multiples with shared scale, units and order is usually better than one animated chart that cycles through them. Animation is good at showing what changed between two states; it is weak for comparison and overview.

## Data-state changes and honest states

- Animate a data change with persistent identity: the same mark stays the same item; additions, removals, reorders, rescales and value updates are shown as what they are. Keep prior context visible until the new state settles.
- Design distinct empty, unavailable, partial, stale, extreme and redacted states. Keep the last good values with their date when a refresh fails; never fabricate current values.
- Mapping data into an expressive property (density, light, growth) needs a stated mapping and its limits, plus an exact reading available elsewhere.

## Feeding the display

Collect a bounded window of the source, page through it completely, normalise and deduplicate records, and make aggregation choices explicit. Pass the values with their window, their time of collection and which parts were unavailable. Check for pagination limits, missing dates and partial fetches before computing totals, ranks or streaks; a streak computed from a truncated page is wrong, not approximate.

## Weighted words

For a compact word field (tags, topics), choose an explicit weight-to-size rule, measure each word's real drawn bounds in the actual font, place words by searching positions and rejecting overlaps and edge violations, and report the words that did not fit. Word size reads poorly as a quantity; prefer a sorted list when exact comparison matters.

## Failure modes to catch

- Interpolating across missing data, or zero shown for unknown.
- A spike lost to downsampling.
- A strip whose parts are stretched to fill a whole they do not fill.
- A brief outage erased by the pixel grid.
- An aggregate improvement that hides a worsening subgroup.
- An uncertainty band that animation hides or that has no stated meaning.

## Completion checks

- [ ] The encoding matches the question; units, interval, denominator and scale are available.
- [ ] Missing, unknown and zero are visibly different; extremes and brief events survive reduction.
- [ ] Data changes animate from the previous state with identity kept.
- [ ] Totals were checked against subgroups; intervals and ratios state their definitions.
