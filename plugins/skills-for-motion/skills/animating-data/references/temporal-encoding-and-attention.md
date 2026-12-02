# Temporal Encoding and Attention

> **Load when:** time itself carries information (onset, order, duration, speed, repetition, a replayed event stream), when an event pattern must be read before it is animated, or when deciding what moves at once, what holds, and how emphasis decays with an event's age.

## Contents
- Time as a channel
- Mapping data time to screen time
- Read an event pattern at several windows
- Budget attention
- Emphasis that follows the event's age
- Peripheral or focused
- Test the reading order
- Failure signatures
- Completion checks

## Time as a channel

Onset, order, duration, speed, direction and repetition can carry meaning, but they are compared far less precisely than position or length, and they are gone once played. Use them for:

- sequence and causality (this happened, then that);
- status (an ongoing process moves; a finished one rests);
- emphasis (the change worth noticing moves alone).

Do not encode an exact quantity only in speed, blink rate or duration. When people must compare or recall values, keep a persistent visual form (the settled chart, a table) beside the motion. Distinguish a time channel that encodes real data (events replayed at their times) from timing used only to direct attention (a stagger, a hold); the viewer should be able to tell which is which.

## Mapping data time to screen time

When events replay, write the mapping:

- **linear** (one day of data = 0.1 s): equal screen intervals mean equal real intervals;
- **compressed or expanded** (quiet periods skipped, a burst slowed): disclose it with a visible clock or date, a mark at each skip, or a caption;
- **ordinal** (one step per event regardless of time): say so, because equal screen gaps will be read as equal time.

Equal animation intervals for unequal event intervals, without indication, is a false rhythm. Long temporal stories need replay and scrubbing so the viewer can inspect a moment.

## Read an event pattern at several windows

Before turning an event stream into motion or a summary, read it at more than one window. `scripts/data_summaries.py cadence --input spec.json`:

```json
{"end": "2026-10-30", "events": ["2026-01-03", "2026-01-10", "..."],
 "windows": [{"label": "last 7 days", "days": 7}, {"label": "last 90 days", "days": 90},
             {"label": "last 365 days", "days": 365}],
 "gaps": [["2026-06-01", "2026-06-14"]], "width_px": 120, "strip_window_days": 364}
```

List the windows from shortest to longest. For each window it gives the count, the rate over observed time (observation gaps are excluded, not counted as quiet), active days, the longest hold, burst days and the rate relative to the longest window; it warns when the recent rate is under a quarter of the long-run rate, which is the case to check for a seasonal pause before calling something inactive. `end` is required: the tool never reads the clock, so results are reproducible. Separate recurrence (a weekly rhythm), long holds and bursts, and different kinds of participation (people versus automated actors) before translating rhythm into motion. Raw counts do not measure effort, motivation or health.

## Budget attention

- **Limit simultaneous moving groups.** Independent moving marks compete for tracking; one or two groups at a time is a working limit for a chart, and the change that matters moves alone. `transition_schedule.py` reports peak concurrency against `max_concurrency` and names the busiest span.
- **Isolate important changes in time;** keep everything else still.
- **Give ambient motion a different temporal signature** from data events and alerts (slower, smaller, unchanging rhythm), so a real event is never mistaken for decoration or hidden by it.
- **Rank the content** by what must be understood, then allocate weight, entry order, isolation, hold and stillness by that rank; check the ranking during motion, not only in a paused frame.
- **Quiet competitors before boosting the focus:** reduce a busy background, a bright texture or extra moving labels before making the hero larger or brighter, and check across the sequence.
- **Test interference:** compare the task with and without the competing animated layers (an ambient background, a ticker, an auto-advancing panel). Look for missed information, re-reading, lost position and extra effort; quiet, pause or remove the competing motion and keep the task-relevant cue. Slow or small decorative motion can still interfere with reading.

## Emphasis that follows the event's age

A recent change can deserve temporary emphasis; an old one does not. Tie emphasis to the event's real age, not to how long the page has been open:

- keep two clocks apart: when the event happened, and where the viewer is in playback;
- decide the emphasis window (a change in the last hour gets a pulse); after it, show the settled informational state;
- on revisit or resume, compute from the event time: within the window, continue the decay from where it now is; after it, show the settled state with no replay;
- put the age logic where the event time is known; an exported animation cannot know when it is watched.

## Peripheral or focused

Allocate live-data feedback by urgency and the action needed:

- **peripheral** (a quiet change of a tile, a count updating): for awareness, no action required;
- **focused** (motion near the reading position, a sound, a modal): only when the viewer must act;
- **escalation:** a subtle status that becomes important needs a clear path up (it grows, moves into view, or interrupts), and a way to inspect it;
- keep the meaning when a channel is missing: sound off, motion reduced, colour unseen.

## Test the reading order

1. Write the intended order: what should be seen first, second and last.
2. Show the chart briefly (a few seconds, at speed) to an unfamiliar viewer and ask what they saw first and what they concluded.
3. When the first read is wrong, isolate the competing salience (a bright colour, a moving element, a large label) and change the smallest thing.
4. Retest with a new viewer; salience is not comprehension, so also ask the chart's question.

Eye tracking can compare intended and observed viewing order, time to first fixation and dwell, but moving marks need areas of interest that move with them, tracking quality must be checked after calibration, and a fixation is not understanding: pair gaze with the answer to the question.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| Viewers cannot say which value was larger | the quantity was encoded only in speed or duration | persistent visual form |
| A burst looks like steady growth | compressed time not disclosed | visible clock, skip markers |
| A quiet week read as abandonment | one window | `cadence` at several windows |
| Every panel moves and nothing is noticed | too many concurrent groups | stage apart; `max_concurrency` |
| An old change still pulses on every visit | emphasis tied to playback | emphasis by event age |
| The decorative background is watched instead of the data | competing motion | quiet or remove it |

## Completion checks

- [ ] Every time-based variable and its meaning is written; exact values have a persistent form.
- [ ] Data time to screen time is linear, or the compression is disclosed.
- [ ] Event patterns were read at several windows with an explicit reference time.
- [ ] Peak concurrency is within budget; the important change moves alone.
- [ ] Emphasis decays by event age; reduced motion keeps the essential timing information as a still.
