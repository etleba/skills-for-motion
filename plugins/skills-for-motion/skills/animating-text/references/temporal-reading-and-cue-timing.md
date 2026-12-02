# Temporal Reading and Cue Timing

> **Load when:** deciding when text becomes identifiable, how long it remains readable, when attention hands off, or how speech, music, sound, captions and picture events affect typographic timing.

## Name the required reading mode

Do not begin with a universal reading-rate number. State what the audience must do with each text unit:

- **full-reading:** understand the wording and order;
- **glance:** acquire a short label, value or state quickly;
- **recognition:** identify a familiar word, name or mark;
- **texture-transition:** sense typographic form without requiring full reading.

Then test the actual copy, typeface, size, background, motion, device, viewing distance and replay/pause conditions. A rate formula can describe exposure, but it cannot establish comprehension across those conditions.

`../scripts/reading_timing.py` reports aggregate word and non-space character exposure. Any threshold is caller-authored. Use the result to find a candidate that needs review, never as a universal readability verdict.

## Separate entrance, recognition, stable exposure and exit

A text event has more than one duration. Mark when it enters, when enough features are present for recognition, when it is stably readable, when transformation begins, and when readable attention recovers or passes onward.

A five-second title does not provide five seconds of reading if four seconds are occupied by occlusion, deformation or travel. Measure the stable interval that serves the declared reading mode.

When bounded illegibility is expressive, define its recovery point. If the audience cannot recover the required word before the next information event, increase the hold, simplify the transformation, move to a larger unit or supply supporting information.

## Choose word, phrase or line reveal from syntax

Phrase or line reveal preserves context and is the default comparison for ordinary reading. Use word-level reveals when order, interruption, accumulation or rhetorical pacing genuinely benefits. Character-level reveals should serve spelling, construction or a deliberate material metaphor, not force every sentence through a typewriter effect. When a reveal depends on a boundary that hides it (a cut, slide advance, page turn or scroll viewport), look at what the audience can already read just before that boundary, keep the setup on screen long enough to read, and place the reveal across the boundary, following the reading direction of the format.

Generate a mechanical starting cue sheet with `../scripts/word_cue_sheet.py` only when even subdivision is useful. Its output is not linguistic timing. Re-time from the actual phrase, speech, emphasis and reading review.

For an explicit authored event schedule, `../scripts/temporal_type_optimizer.py` can compile durations, anchors, overlaps, lanes and optional beat snapping. It must not invent reading duration from text length; reading adequacy is reviewed separately.

## Separate timing sources before synchronising them

Build separate timing evidence for:

- semantic emphasis and phrase structure;
- spoken rhythm and performance;
- musical pulse, phrase and structural accents;
- sound effects or material impacts;
- picture action, cuts, reveals and camera events.

Choose which source governs each typographic event. Use anticipation, coincidence, counterpoint and aftermath deliberately. Do not map every parameter to loudness or every word to a beat.

If audio is optional, preserve a coherent silent timing plan. If picture action already communicates the event, remove redundant animated explanation or let type serve a complementary role instead of competing for the same attention interval.

## Coordinate captions as their own reading channel

Captions, subtitles, titles and expressive type can coexist, but they do not become one timing problem. Keep faithful dialogue/sound information readable even when display typography is deliberately unstable.

Use `../scripts/caption_timing_lint.py` to inspect explicit caption intervals, caller-authored minimum/maximum exposure, gaps and concurrency. Mechanical overlap can be acceptable when roles differ; a formal PASS does not prove that picture, title and caption can all be read together.

When competition is observed, first reduce or retime the unnecessary cue. Where the competition is busy background detail, compare an edge or high-pass view of the frame with the text area: busy detail draws the eye, so it belongs where the viewer is meant to look; where it falls behind the text, quiet it (blur, simplify or darken it, or move the text) before enlarging the type. Making every layer larger, brighter or longer usually increases the attention conflict.

## Tune duration, easing and stagger from the event

Duration depends on what moves, how far, at what scale, for which task and under which viewing conditions. Reason about it from the travel, the area, the task and the viewing scale, and compare an entry, an exit and an in-place change at real speed, because they need different durations; do not carry one platform-wide constant across all moves. Easing describes how progress unfolds, not whether the phrase has enough time to be read. When starting from a preset, inspect what it assumes (the unit it moves, its path, easing, duration, overshoot, blur and the hierarchy it implies), replace the assumptions that conflict with this phrase, and test the adapted result at speed.

Use stagger to express grouping, order or origin. Keep total group duration visible as item count grows; cap or restructure a sequence that turns one phrase into a long queue. For piecewise motion, preserve explicit holds, reversals and interval boundaries rather than forcing one global easing curve. Read an easing as progress against time: check its onset, its arrival, its slope at both ends and any overshoot past the end value against the property driven (overshoot can suit a position and not an axis value past its declared range); a cubic-Bézier is evaluated by solving for its curve parameter at the requested time, not by stepping the parameter evenly. For keyed values give each interval its own easing: find the interval containing the time, measure progress inside it, apply its easing and interpolate between its two end values, and decide beforehand what a missing easing, two keys at one time (a deliberate jump) or a discontinuity at a boundary means.

Review start, recognition point, difficult midpoint, stable hold, handoff and end state at real speed. Frame stepping is diagnostic, not a substitute for playback. For trailing or attached type (follow-through after a move, letters trailing a driven word), watch starts, reversals and stops for letters that detach from the word, overlap their neighbours, keep oscillating or all settle at once, and retime or reduce the lag until none does.

Checking where people look is a separate test from tuning duration, easing and stagger: when actual eye-tracking observations are available, compare intended and observed viewing order, time to relevant fixation and dwell for the defined task and areas of interest. Check calibration/tracking quality and interpret gaze beside comprehension or action. Looking at a word does not prove that it was understood, and absence of fixation can be a capture or task-design problem rather than a typography failure.

## Stress the timing where it is most likely to fail

Test the longest and most difficult real copy, the smallest supported type, the busiest picture interval, optional/silent audio, translated text, first and repeated playback, interruption/restart, and the reduced-motion state where relevant. Also push copy length, type size and timing speed past their normal range in both directions (shortest and longest copy, smallest and largest size, faster and slower timing), combine the ones that interact (long copy at small size with slow motion), note the first thing that stops working and the range in which the type still serves, and change the construction when that failure falls inside the intended range.

For changing values or editorial revisions, preserve the exact prior/current value or cut identity so cues remain attached to the correct content rather than merely retaining old timestamps. When a data state changes, keep each item's identity: an added item enters, a removed one exits, a reordered one moves, a rescaled axis changes its labels and an updated value changes in place, and keep the previous value or the comparison visible until the new one settles instead of replaying every value from zero. When the cut changes, record for each cue the shot or clip it belongs to and the frame rate and timebase (drop-frame or not) it was set in, compare the old and new cut to see which segments were trimmed, moved, replaced or retimed, move each cue with its content, and check the first and last frames of each shot, handles and any burned-in text on the conformed cut; no script here reads edit lists, so record that in the project's notes.

## Diagnose timing failures

| Symptom | Inspect first | Repair |
| --- | --- | --- |
| title duration looks long but reading feels rushed | stable exposure vs moving/occluded time | create a genuine readable hold |
| every word lands on music but sentence feels mechanical | semantic phrase structure vs beat map | choose the governing timing source per event |
| character reveal drags | required reading unit | move to word/phrase reveal |
| localised version misses emphasis | inherited English cue indices | map semantic cues and retime the translation |
| captions and title are individually valid but unreadable together | concurrent attention tasks | retime, relocate or quiet the expressive layer |
| stagger loses the phrase | total group duration and item count | shorten, cap or regroup the sequence |

## Completion

Timing is resolved when the reading mode is explicit; recognition, stable exposure and recovery are distinguishable; cue sources are separated before they are combined; word/phrase/line timing follows syntax rather than habit; captions remain an independent informational channel; reduced and silent conditions remain coherent; and any numeric timing diagnostic is interpreted as evidence about an authored contract rather than a general reading law.

For glyph/word mechanics, use `glyph-word-line-choreography.md`. For translation and script adaptation, use `localisation-script-and-accessibility.md`.
