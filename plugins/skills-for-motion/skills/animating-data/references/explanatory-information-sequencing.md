# Explanatory Information Sequencing

> **Load when:** building an explanation out of changing information: ordering claims into beats, checking a total against its subgroups before drawing a conclusion, segmenting an animation for viewer control, aligning narration and captions to events, testing whether it teaches, or structuring scroll-driven stories, presentation builds, explorable explanations, process and feedback-loop explanations, reels and edited sequences.

## Contents
- Start from the explanatory question
- Order the claims by dependency
- Check the total against its groups
- Segment for viewer control
- Align words to events
- Test whether it teaches
- Causal scenes from data
- Process and feedback-loop explanations
- Scroll-driven stories
- Presentation builds and explorable explanations
- Reels and edited sequences
- Failure signatures
- Completion checks

## Start from the explanatory question

Write what the viewer should understand at the end: a mechanism, a comparison, a causal chain, a hierarchy, a process, an exception or a trend. Every beat must add, transform or reinterpret information toward that; a beat that changes only decoration does not belong. Keep each beat anchored to the evidence on screen that supports it, and keep observed facts, derived values and inferences visibly distinct (an inference is labelled as one, even when it animates naturally).

## Order the claims by dependency

1. List the claims the explanation makes.
2. For each, list what the viewer must already know to accept it.
3. Order beats so prerequisites come first. Source-document or table order is rarely dependency order.
4. Introduce exceptions after the base pattern is understood, unless the exception is the story.
5. Keep context persistent: labels, the axis and the earlier state stay on screen while the next beat depends on them, so nothing has to be remembered from a frame that has gone.
6. Pause at conceptual pivots and after dense changes.

Smooth transitions imply continuity. When the data do not establish a causal link between two states, cut or label the relation rather than morphing one into the other.

## Check the total against its groups

Before animating an aggregate conclusion ("satisfaction rose"), compare the total with the meaningful subgroups. A total can rise while every group falls, because the mix shifted toward better-performing groups. `scripts/data_summaries.py subgroups --input spec.json`:

```json
{"higher_is_better": true,
 "groups": [{"name": "urban", "before": {"num": 900, "den": 1000}, "after": {"num": 850, "den": 1000}},
            {"name": "rural", "before": {"num": 300, "den": 1000}, "after": {"num": 25, "den": 100}}]}
```

It returns each group's rate before and after, the group weights, the total change split into the change within groups and the change from the mix, and a `recommended_form`:

- **one trajectory** when every group moves with the total;
- **parallel trajectories** when the total reverses the groups (WARN `aggregate-reverses-groups`): show each group's line, with consistent scales, and say the total moved because the mix changed;
- **qualified conclusion** when groups disagree or some groups have no rates: name the group that moved against the total, or the groups the claim cannot cover.

Recover segment definitions, sample sizes and comparable periods first. Unknown segmentation cannot support "every group improved".

## Segment for viewer control

Divide a long animated explanation into segments that follow the content (one process step, one comparison), not equal time slices:

- mark the end of each segment with `pause_after: true` on its last stage; `transition_schedule.py build` returns `segments` with their start and end times, which become the player's stopping points;
- keep a coherent diagram across segments; each segment cues only the change it explains;
- give replay, step back and step forward, and a static or transcript path containing the same claims;
- let a demonstration stop repeating when the viewer starts trying it.

## Align words to events

Narration and captions must arrive with the event they describe, not before it and not while another event competes. Anchor captions to stages: `data_motion_builder.py annotations --input notes.json --plan plan.json --output cues.json`, with records such as `{"id": "n1", "text": "Bristol rose by fourteen points", "after_stage": "values", "duration": 2.5}`. A caption anchored this way enters when that stage ends, whatever the timing becomes. `--reading-rate` (words per second for this audience) warns when a hold is shorter than its words need; lengthen it, shorten the text, or let the viewer advance. Map arrivals, accents, holds and rests across the whole sequence before polishing, so it is not uniformly fast or dense.

## Test whether it teaches

Attention, appeal and smooth playback are not learning. Test with the intended learners:

1. Ask them to **predict** what happens next, **explain** the mechanism, **distinguish** two similar cases, or **perform** the step the animation teaches.
2. Find the specific mistaken relation or sequence in their answers.
3. Revise the cue, pacing, wording or representation that caused it (not the whole piece).
4. Test again with new learners.

Expert review can check the structure of an explanation; claims about comprehension need learner evidence, and are reported NOT RUN without it.

## Causal scenes from data

When a data change is told as a story, build the beat from a visible goal or expectation, the resistance (what the data show against it), the consequential turn, and the resulting value change. Connect beats by cause or by contradiction, and check that the action actually shows the relation claimed rather than illustrating an adjective. A dramatic arc is not required; an answer-first structure is often better for information.

## Process and feedback-loop explanations

- **Service and process stages:** put the stages the viewer sees beside the underlying actions, dependencies and handoffs, and mark which changes are observable, delayed, recoverable or invisible at each point. Animate what the viewer would really see; do not show backend success that has not happened.
- **Feedback loops:** trace the closed chain of influences, mark each link as reinforcing or balancing and each delay, and show where an intervention changes the recurrence. Distinguish a real loop from a one-way downstream bottleneck or an unrelated repeated symptom; animating a bottleneck as a loop teaches the wrong fix.

## Scroll-driven stories

- **Triggered reveals** start a timed animation when content crosses a visibility boundary. Decide what happens on first entry, on re-entry and when the viewer scrolls away mid-animation; test rapid scrolling and partial visibility; keep the content readable when the trigger or animation cannot run.
- **Scroll-mapped stages** map a declared scroll interval to a stage's progress: the chart is at a defined state at every reachable scroll position, reverses exactly when scrolling back, and recomputes on resize. Decide whether a property tracks scroll position directly or follows it with lag; use direct tracking for data values, so the frame always matches the scroll position.
- Keep the axis, units and the step's caption in view while its chart changes.

## Presentation builds and explorable explanations

- **Presentation builds:** order diagram parts, labels and emphasis around the spoken explanation; give the presenter control of each advance (click-driven builds are usually better than timed ones); rehearse the real advance sequence on the real display; supply a coherent static version where the delivery cannot play the motion.
- **Explorable explanations:** each beat offers an action, shows its visible consequence, and makes clear what the viewer knows when choosing. Distinguish a real branch from an expressive choice; never promise a consequence the system does not deliver.

## Reels and edited sequences

- **Assembling scenes:** put chart scenes in an ordered sequence with explicit holds and transitions; include the closing transition only when the reel repeats; normalise canvases and frame rates; check both scene boundaries and the final playback timing.
- **Editorial changes:** when the edit changes, data graphics move with their shots. Establish the exact cut version and its frame rate and timecode convention, move each graphic to its shot's new range, and check the boundary frames, handles and any burned-in values against the conformed cut.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| The conclusion depends on a step shown later | source order, not dependency order | reorder by prerequisites |
| "Everyone improved" while every group fell | aggregate reversal | `subgroups`; parallel trajectories |
| Viewers cannot keep up | no segmentation or control | `pause_after` segments; replay |
| The caption describes the previous change | words timed by guesswork | anchor with `after_stage` |
| A morph implies one state caused the next | smoothness read as causality | cut or label the relation |
| A loop diagram for a one-way delay | wrong mechanism | trace the chain; show the bottleneck |

## Completion checks

- [ ] The explanatory question is written; every beat changes the viewer's model.
- [ ] Beats follow dependency order; observed, derived and inferred are distinct.
- [ ] `subgroups` was run before any aggregate claim; its recommended form was followed or argued against.
- [ ] Segments, replay and a static or transcript path exist for long explanations.
- [ ] Captions are anchored to stages and long enough to read.
- [ ] Comprehension was tested with learners, or reported NOT RUN.
