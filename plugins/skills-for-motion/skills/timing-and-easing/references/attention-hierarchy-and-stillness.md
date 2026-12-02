# Attention, Hierarchy and Stillness

> **Load when:** motion onset, concurrency, scale, stillness or competing cues determine what the viewer notices first and what they miss.

## Define the intended read before measuring salience

State the required first, second and third information events. Motion is one hierarchy cue among contrast, scale, faces, text, detail, position, sound and expectation. Salience can attract a look without creating comprehension.

### Brief first-read test

1. Write the intended information order before showing the candidate.
2. Present the motion or key beat briefly at the intended size and speed to someone unfamiliar with it.
3. Ask what they noticed or understood first; do not ask whether they liked it.
4. Repeat useful variants such as sound-off, greyscale or the densest/smallest delivery condition when those channels can hide the cause.
5. Identify the cheapest competing cue that could explain the wrong first read: motion onset, brightness, colour, face, text, scale, detail, edge or centrality.
6. Reduce or redirect that cue before escalating the target.
7. Re-test the same question with unfamiliar viewers.

The method is correction-and-retest, not a saliency score. Formal eye tracking can add fixation timing/dwell evidence when justified, but gaze alone still does not prove understanding. Use it when the question is where and when gaze lands (whether the first fixation reached the target before the competing cue, and how long it stayed) and the unfamiliar viewers' answers cannot separate the causes, and read the fixation beside each viewer's answer, since a look without the right answer is attention without understanding. Without a tracker, the first-read answers in steps 3 to 7 stand on their own.
## Budget concurrent motion without pretending to measure attention

Use `../scripts/attention_budget.py` only when authored events have explicit weights and a caller-defined budget. The result is a concurrency proxy. It is useful for locating crowded intervals, not for certifying human attention.

Use `../scripts/choreography_timeline.py` to locate actual overlap spans. Inspect the specific competing events at those spans and decide whether coupling, stagger, stillness or removal improves the intended read.

Scale promotion, synchronised movement and camera motion are powerful hierarchy changes. Reserve them for real state or priority shifts rather than constant animation.

## Use stillness as an active state

Stable regions provide orientation, reading time and contrast. A held pose or settled interface can carry more authority than another flourish. Background ambience should not repeatedly recapture attention from essential content.

For repeated or idle motion, re-evaluate accents after novelty has worn off. Shorten, quiet, rephase, stop or replace motion that no longer conveys new information.

## Separate detectability from preference and task success

When the question is whether a small timing, spacing or amplitude change is actually detectable, use a controlled repeated-trial comparison rather than designer intuition. Vary one defined parameter, randomise/order alternatives appropriately, record detection or discrimination, and estimate a threshold under the target conditions. That threshold does not establish preference or task benefit.

For waiting-time changes, distinguish measured latency, animation duration, perceived wait and tolerance. Compare timed alternatives in the real task rather than assuming a fixed percentage improvement will be noticed or valued.

## Completion

Attention hierarchy is resolved when intended order is explicit; wrong first reads can be reproduced and corrected with the smallest responsible cue; concurrency metrics stay within their proxy boundary; stillness and scale serve hierarchy deliberately; and detectability, preference, comprehension and task performance are not treated as the same evidence.