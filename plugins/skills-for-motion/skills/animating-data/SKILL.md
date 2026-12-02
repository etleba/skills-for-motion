---
name: animating-data
description: "Animate charts, graphs and information graphics truthfully from real data: keyed transitions between datasets, axis rescales staged apart from value changes, intervals and missing values carried through every frame, explanatory sequences, small data summaries (rolling ratios, distributions, calendars, shares, deltas), colour scales, interactive exploration, live data freshness, and frame-by-frame verification of the delivered pixels. Use when the job is how data or information changes over time on screen, its rendering to frames or SVG, its accessible equivalents or its checking; do not use for static-only charts with no temporal behaviour, or for tiny badges and status marks."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, imageio-ffmpeg and numpy (requirements.txt)."
---

# Animating Data

<identity>
Make data move without lying. Every animated mark is a commitment that this is that entity, at that value, on that scale, at that moment. Join the data before moving anything, stage each kind of change so it can be attributed, carry missing values and uncertainty through every frame, build the result from the real rows with the tools here, and read the delivered pixels back before calling it right.
</identity>

<constraints>
1. Every animated mark MUST be joined to its data entity by a typed key before any geometry is interpolated. Row order, screen position and proximity MUST NOT stand in for identity, because a smooth move between the wrong pairs is read as a real change.
2. An axis domain change MUST run in its own stage while marks keep their data values: before the value stage when the domain grows, after it when it shrinks, widen-change-tighten when one end grows and the other shrinks. No visible value or interval bound may lie outside its axis in any frame.
3. A stage MUST start only after every stage it depends on has ended and held. Overlap is allowed only when declared as a negative lag; an undeclared overlap is a defect.
4. Missing values MUST keep their declared kind in every frame. A missing value is never drawn as zero, never interpolated and never removed as an exit; a value that becomes missing fades at its last value.
5. An interval MUST declare its kind and level and stay visible in every frame, moving only between its real before and after bounds. A decorative envelope MUST NOT stand in for an interval.
6. Values MUST interpolate in their axis's space and their display format and land exactly on the final data. Replaying values from zero, inventing intermediate observations and smoothing that overstates progress are FORBIDDEN.
7. A change of units, definition or denominator MUST be shown as a break. Different units FAIL until one state is converted; a definition or denominator change is annotated at the moment it occurs.
8. Essential information MUST be available without motion: the settled comparison state with the before values, a table of exact values and a text alternative that names the subject, the change and the result. Reading an exact value MUST never require tracking a moving mark.
9. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran. A plan check is not a pixel check, and a claim about comprehension without viewers is `NOT RUN`.
10. Runtime dependencies MUST be limited to this Skill's references, scripts and assets; loading another Skill's internal files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. **Name the question and the form.** Write the viewer's question in one sentence, choose the channel for each quantity, and decide whether one animated view, small multiples or a cut serves it.
2. **Key and profile the data.** Name the unit of observation and the key; join the states with `data_join.py`; declare renames, merges and splits; give every missing value its kind and every interval its kind, level and method.
3. **Compute the summaries the form shows.** Rolling ratios, state intervals, distributions, shares, deltas, calendars, cadence and subgroup checks come from `data_summaries.py`, with their definitions kept visible.
4. **Plan the stages from the data.** Run `transition_plan.py` on the chart-transition spec. Read its changes, its stages and its findings; fix every FAIL in the data or the spec, never by hand-editing frames.
5. **Time and group the stages.** Check or build any hand-timed schedule with `transition_schedule.py`; group property changes with `transition_cost_optimizer.py` when marks change several properties; anchor captions to the stages they explain.
6. **Choose colour and text.** Build and check scales with `data_colour_scales.py`; format numbers and dates for the locale; give each label one role, attached to its mark.
7. **Build.** Render frames, a contact sheet, the settled still and a per-frame report with `chart_transition_render.py`; build web SVG with `data_motion_builder.py chart`.
8. **Read back and review.** Read the delivered pixels with `frame_value_readback.py`, view the contact sheet, and watch the motion at real speed on the real delivery; stress the hardest real case.
9. **Provide the equivalents.** Settled comparison, table, text alternative and controls. Add reduced-motion behaviour when the brief asks for accessibility work or the user requests it; if the brief doesn't say, ask.
10. **Hand off.** Files, commands, data versions, mappings, the plan, the checks with their results, and everything NOT RUN.

## The staging order

| Order | Stage | What moves | What holds still |
|---:|---|---|---|
| 1 | exit | leaving marks fade where they stand | everything else |
| 2 | merge | parts gather into their whole | axes |
| 3 | rescale (widen) | the axis, when the domain grows or must cover both states | data values |
| 4 | relayout | bars move to new slots; slots open for new categories | values, order |
| 5 | values | data values and their intervals; missing values fade at their last value | axes, layout |
| 6 | uncertainty | an appearing interval fades in after the values; an interval whose definition changes, or that disappears, is relabelled or removed just before step 5 instead | estimates |
| 7 | rescale (tighten) | the axis, when the domain shrinks | data values |
| 8 | reorder | bars sort into the new order | values |
| 9 | split | a whole divides into its parts where they will stand | axes |
| 10 | enter | new marks fade in at their values | everything else |

Pause after a rescale so the new axis is read, and after values so the comparison is made. Stages that the data do not need are left out.

## Failure signatures and where to look

| Signature | Likely cause | First move |
|---|---|---|
| Marks swap places mid-transition | joined by row order or position | `data_join.py` by key |
| Bars poke out of the chart before the axis catches up | values before the rescale on a growing domain | `transition_plan.py`; it FAILs `clipped` |
| Axis and values move together and the change cannot be attributed | rescale merged into the value stage | separate stages |
| A stage begins while its prerequisite is still moving | dependency not respected | `transition_schedule.py check` |
| A suppressed value drops to zero | missing interpolated as a value | declare its kind |
| The interval disappears during the move | interval not carried | it moves between real bounds |
| A definition change reads as a real rise | break animated as continuous | annotate or cut at the break |
| "Everyone improved" while every group fell | aggregate reversal | `data_summaries.py subgroups` |
| Two categories merge for some viewers | hue-only distinction | `data_colour_scales.py categorical`; a second cue |
| The plan passed but the video shows wrong values | delivery changed the frames | `frame_value_readback.py` on the decoded delivery |
| A streak counts two records on one day as two days | streak from successive records | `data_summaries.py feed` |
| Viewers lose a bar during a sort | same-coloured marks crossing | stagger or lanes; `marks-overlap` |

## Cross-domain conditions that change a data animation

Apply these only when they are present; the owning reference holds the detail.

- **Interaction:** a viewer-started filter or sort follows the same staging, retargets from what is on screen, and can be undone to the previous data view.
- **Narrative:** order beats by what each claim depends on, check totals against groups before concluding, and let the viewer step through segments.
- **Type and locale:** changing numbers keep a stable measure and their own domain; formats come from the audience's locale; scripts are shaped before animation.
- **Colour:** scales are built in OKLab, checked under colour-vision simulation and on every theme, with a second cue where colours come close.
- **Access:** the settled comparison, a table and a text alternative carry everything the motion shows.
- **Live data and delivery:** event, measured-at, generation and display times stay apart, feeds are complete before counting, and the delivered copy is fetched and checked.
- **Tiny formats:** at badge size the same honesty rules hold with fewer pixels; summaries still come from `data_summaries.py`.

## Readiness to deliver

A data animation is ready when every mark is keyed, the plan has no FAIL, every stage follows what it depends on, missing values and intervals are visible in every frame, values land exactly, breaks are shown, the delivered pixels were read back, the motion was watched at speed on the real delivery, the static comparison, table and text alternative exist, and every untested condition is listed as NOT RUN.
</methodology>

<resource_routing>
Name the unresolved decision before opening a reference.
- **Hard gate first:** keyed identity, axis containment, dependency order, missing and interval honesty, and definitional breaks are pass-or-fail conditions applied before any preference or polish.
- **Read in full:** for each open decision, read in full every reference the table below names for it before settling the keyed data, the scale at each stage or the encoding.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs, and the other reference supplies only the interface detail.
- **Conflicting sources:** the user's brief comes first, then the data and the delivered frames as observed, then the owning reference. Report a contradiction instead of averaging it away.

| Open decision | Load |
|---|---|
| which channel carries each quantity, chart versus icon or text, interference between features, imposed complexity, embellishment, density, expressive scene mappings, small multiples, tables on small screens, category symbols and legends, recomposing per format | `references/encoding-channels-and-form.md` |
| time-series lines, status matrices, process stages, deltas, part-to-whole strips and rings, thresholds, event strips, calendar fields, distributions, state-over-time traces, rolling ratios, progress and activity indicators, status glyphs | `references/small-data-forms-and-summaries.md` |
| categorical, sequential and diverging scales, value-to-colour mapping, mark and label contrast, colour-vision simulation, surround and saturation, themes, host settings, forced colours, colour through a transition | `references/colour-scales-for-data.md` |
| keys, joins, persist, enter, exit, re-entry, renames, merges, splits, reclassification, aggregates versus individuals, crossing marks, cut versus animated correspondence | `references/data-identity-and-correspondence.md` |
| stage order, the chart-transition spec, planning, timing and dependencies, grouping property changes, value interpolation, rendering frames and SVG, filters, aggregation, chart-type changes, stacked charts, zoom versus rescale | `references/staged-statistical-transitions.md` |
| domain, scale, category, denominator, definition and unit changes, series breaks, interval kinds and how intervals travel, kinds of missing, empty, unavailable, partial, stale, extreme and redacted states, load failures | `references/domain-change-uncertainty-and-missingness.md` |
| time as an information channel, data time versus screen time, event patterns at several windows, attention budget and concurrency, emphasis by event age, peripheral versus focused feedback, reading-order tests | `references/temporal-encoding-and-attention.md` |
| explanatory beats and their order, totals against subgroups, viewer-controlled segments, captions anchored to events, teaching tests, causal scenes, process and feedback-loop explanations, scroll-driven stories, presentation builds, explorable explanations, reels and edited sequences | `references/explanatory-information-sequencing.md` |
| label roles, typefaces and type scale, changing numbers, locale formats, annotation timing, shaping, translation and direction, text stress tests, weighted word fields | `references/labels-numbers-and-localisation.md` |
| filtering, brushing, sorting and zooming by the viewer, interruption and undo, hit areas, non-drag alternatives, focus, tooltips, scrolling, paging, tabs, loading, drill-down, honest choices, raster pointer mapping, measuring whether interaction helps | `references/interactive-data-exploration.md` |
| bounded feeds, pagination, deduplication, streaks, event versus measured-at versus generation versus display time, regeneration triggers, stale delivered images, codes linking to the data | `references/data-feeds-freshness-and-regeneration.md` |
| checking data and plan, reading the delivered pixels back, contact sheets and representative frames, stress tests, recovering values from a captured chart image, static, text and audio equivalents, handoff | `references/verification-accessibility-and-handoff.md` |

### Tie-break rules for overlapping references

- **Form and summary:** encoding decides whether a summary form belongs; small data forms decides how it is computed and what it must show.
- **Identity and staging:** identity decides which marks correspond; staging decides when each change happens.
- **Staging and domain:** staging owns stage order and timing; domain change owns what a structural change, interval or missing value means and how it is shown.
- **Time and story:** temporal encoding owns time as a data channel and attention; explanatory sequencing owns the order of claims and the viewer's control.
- **Colour and text:** colour scales owns colour meaning, contrast and simulation; labels owns the text itself.
- **Checking:** verification owns pixel readback and equivalents; each other reference owns its own completion checks.

### Deterministic tools

Run `--help` before first use. Each public script has a self-test (`--self-test`, or `self-test` for scripts with subcommands), prints one JSON report with PASS, WARN or FAIL findings that say what to do, and refuses to replace an existing output unless `--force` is given. numpy and Pillow are needed for frames and pixel work; imageio-ffmpeg is optional (video is NOT RUN without it).

- When joining data states by key, run `scripts/data_join.py` for persist, enter, exit, re-entry, renames, merges, splits, field deltas, reclassification and key errors, compared with the previous and the first state.
- When a chart's data change, run `scripts/transition_plan.py` on the chart-transition spec for the change classification, the staged schedule and the frame-by-frame checks (clipping, intervals, value and axis movement, the final frame); it checks an authored schedule instead when the spec carries one.
- When timing any staged sequence, run `scripts/transition_schedule.py` with `build` to compute start times from durations, dependencies, lags, holds and capped staggers, or `check` to FAIL stages that start before their dependencies end.
- When marks change several properties at once, run `scripts/transition_cost_optimizer.py` to group the properties that change together and separate those that must stand alone.
- When building a chart transition as frames, run `scripts/chart_transition_render.py` for PNG frames, a contact sheet, the settled still, a per-frame value report and optional H.264 video.
- When building web SVG or cue times, run `scripts/data_motion_builder.py` with `chart` for a settle-first SMIL chart transition, `marks` for a keyed transition between screen-space mark sets, `axis` for a static axis, or `annotations` for caption cue times anchored to stages.
- When checking delivered or captured frames, run `scripts/frame_value_readback.py` with `render` to read rendered frames back against their report, `image` to digitise a chart image from an axis calibration, or `lines` to find axis and grid lines.
- When a form shows a summary, run `scripts/data_summaries.py` with `rolling`, `intervals`, `distribution`, `subgroups`, `cadence`, `feed`, `calendar`, `shares` or `delta`.
- When choosing or checking colours for data, run `scripts/data_colour_scales.py` with `sequential`, `diverging`, `categorical` or `map`.
- When laying out a weighted word field, run `scripts/word_field_layout.py` for the rendered field and a layout that keeps positions on the next update.
- `scripts/_chart_model.py` is imported by the planning, rendering and SVG scripts for keys, scales, staging and frame states; never run it directly.
- `scripts/_data_io.py` is imported by every script for overwrite-protected writes, JSON reports and findings; never run it directly.
- `scripts/_schema_check.py` is imported by the scripts that read JSON specs to check them against this Skill's schemas before use; never run it directly.

### Assets

- When filling in a real job, use `assets/animating-data-production-template.md`: the worksheet for question, data, stages, encoding, build commands, checks and delivery.
- When writing a chart transition spec, follow `assets/chart-transition.schema.json`, the input contract for `transition_plan.py`, `chart_transition_render.py` and `data_motion_builder.py chart`.
- When writing a schedule, follow `assets/transition-schedule.schema.json`, the input contract for `transition_schedule.py`.
- When writing property changes to group, follow `assets/transition-cost.schema.json`, the input contract for `transition_cost_optimizer.py`.
</resource_routing>

<output_format>
Deliver the animation, frames, SVG, specification, critique or fix first. Then give only what someone needs to rebuild or trust it:

- the question, the form, and the data states with their keys, units, definitions and measured-at dates;
- the mappings, missing kinds and interval definitions;
- the stages in order with their times, and any declared overlap;
- the build commands and the checks run with their results (PASS, WARN, FAIL or NOT RUN), including the pixel readback of the delivered files;
- the static comparison, table and text alternative;
- delivery conditions, hosts and viewers not tested.

Do not claim a render, playback, readback, host test or comprehension result that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: every mark is joined by key; axis rescales are their own stages and nothing is clipped in any frame; every stage starts after its dependencies end; missing values keep their kind and intervals stay visible in every frame; values land exactly on the data; breaks are shown; the delivered pixels were read back; the settled comparison, table and text alternative exist; and every check is reported only as run.
</constraints_reminder>
