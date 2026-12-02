# Temporal Readability and Cognitive Load

> **Load when:** the question is whether people can read, follow, compare or choose while things move: pace and stable reading windows, kinetic or timed text, several things changing at once, competing or peripheral motion, data that changes, scroll and navigation continuity, instructional animation, or urgency and time pressure.

## Motion costs attention even when it makes nobody ill

Decorative animation near reading adds cost that is separate from, and in addition to, any vestibular effect. Studies of reading beside animated distractors report more fixations, longer saccades, more regressions and longer reading times, and people with less working memory or attention control are more affected. Those findings do not set a safe speed or duration for decoration: the practical position is that moving content is either controllable or absent near what must be read. The goal is not minimalism for its own sake. Visual complexity that serves the task can help; complexity that competes with it does not. When a design depends on people holding several items in mind, remember that for some viewers the working limit is closer to one to three items than the seven often quoted.

## Find out whether motion is in the way

Compare the real task with and without the competing animated layers, interruptions or peripheral motion. Look for missed information, reading regressions, lost place in the task and extra effort, not for opinions about prettiness. Then quiet, pause or remove the competing motion while keeping the cues the task needs, and repeat the comparison.

- Locate the competing moments first. `scripts/motion_exposure_audit.py clip.mp4 --profile` shows when the picture changes most, and `scripts/motion_exposure_budget.py timeline.json` lists the periods where two or more segments move at once and the peak overlap. Peak overlap points at the moment to watch; it does not measure attention.
- First-read test: state the intended order of information, show the real motion briefly to an unfamiliar viewer, note what they read first, isolate the competing saliency cues, and retest the smallest correction. Saliency is not comprehension.
- Test the states likely to fail: longest copy, densest data, smallest view, interrupted attention, silent playback, and the first and the tenth viewing.

## Give essential content a stable window

Identify text, controls, diagrams and spatial relations that need sustained attention and give them a stable interval: still, fully formed, not changing position, scale, blur or background contrast. Let people predict where content will settle; unpredictable movement raises the cost of search.

- **How long.** Reading time depends on the copy, the language, the task and whether people read, glance, recognise or only take in texture. Do not assume a words-per-minute figure. `scripts/caption_text_timing.py text items.json` checks each text item's stable window against a length-based estimate (a base of 400 ms plus characters at 15 a second by default; `--cps` and `--base-ms` change it), reports the shortfall and the hold that would be enough. `scripts/inclusive_motion_builder.py readability --input items.json --output schedule.json` builds enter, stable and exit times from the same estimate, never shorter than `--min-hold` (0.8 s), and writes them in ms with the text as well, so `caption_text_timing.py text` reads the schedule as written and it passes. Dense copy, other languages and divided attention need more.
- **Test whole units across durations.** Show the actual animated text at several durations and with different interpolation, distinguishing full reading from glancing, recognition and texture; include entry and exit competition, silent viewing and real devices.
- **Unit of animation.** Start from the largest meaningful unit (block, phrase, word) and add smaller articulation (letters) only where it helps without breaking reading. Letter-by-letter animation of everything fragments reading.
- **Delayed recognition.** If a word becomes identifiable late or passes through bounded illegibility, plan the recognition moment, give a known recovery point and keep enough supporting information on screen.
- **Blocks.** Set measure, leading, alignment and paragraph separation together and recheck exposure after any reflow; narrow columns, mixed case and large marks change the time needed.
- **Numbers.** A changing figure keeps a stable measure (tabular figures, reserved width, aligned decimals and signs, readable units) so neighbouring content does not jump while it is read.

## Several things at once

Several concurrent changes multiply cost. Reduce unnecessary simultaneous animation around dense reading or decisions, and make what must happen at the same time agree.

- **Grouping.** Synchrony, shared speed or direction, easing, origin and persistence tell the viewer what belongs together. Make them agree with the grouping the content has, or oppose them deliberately: scattered elements that move alike will group, and adjacent elements that move differently will split.
- **Ranking.** Rank content by what people must understand and give it visual weight, entry order, isolation, hold, stillness and sound to match. A hierarchy that is right only in a paused frame is wrong.
- **Panels and streams.** Concurrent panels need a priority, an entry order, a decision on shared or independent motion, a reading direction, convergence and resets. Equal panels with equal motion force uncontrolled scanning.
- **Independent cues.** Several strong cues can make parsing hard even when each is clear: reinforce one meaning through several cues, but do not encode independent quantities in competing channels, and test feature conjunctions as well as single-cue pop-out.
- **Complexity the content needs versus complexity the presentation adds.** Reduce the second without removing structure, and test comprehension after regrouping, reordering or removing competing signals. Simultaneous text, audio and imagery can consume attention without teaching the relation.
- **Choices.** Choice time rises with the alternatives that must be told apart, not with the number of visible items alone. Keep the alternatives few and steady while anything moves.

## Pace, sequence and memory

- Stage complex information into meaningful chunks when animation reveals dependencies; do not serialise what the viewer would rather scan. Offer pause, replay, scrubbing or a persistent end state for instructional or complex sequences.
- **Data that changes.** Keep object identity, compatible scales and coordinated marks, labels and axes; distinguish addition, removal, reorder, rescale and value update, and do not replay every value from zero. Keep the prior context visible, or show a persistent correspondence, and end in a complete comparison state. If animated transitions make people remember vanished values, compare with small multiples that show the states side by side with shared scales, units, order and labels.
- **Noticing.** More in-between frames do not guarantee comprehension, and simultaneous changes can hide the important one. Compare a cut, an animated correspondence and a non-motion cue for whether the change is noticed and related to what came before; keep identity when it is the same object and signal replacement when it is not.
- **Instruction.** Divide an explanation into segments the learner controls, keep the diagram coherent across segments, cue the change that matters in each, provide replay and a static or transcript path, and align narration with the event it names. Cueing helps learning only when its timing and meaning support the content; expressive movement can distract. Test with the learner: ask them to predict, explain or perform the concept, use the mistaken relationship to revise, and test again.

## Scroll, navigation and layout continuity

- At successive scroll positions keep enough local context to identify where the viewer is and what is next to it (heading, scale, selected state).
- Choose hierarchy by task: comparable navigation choices coherent, scanning supported by structure, actions distinguished where roles differ. Motion in navigation must not favour one destination or make an informational state look like a demand.
- Choose rows, cards or a grid by whether people compare fields, inspect mixed items or recognise images; keep information in predictable positions while items enter, reorder or expand.
- Choose continuous scrolling or pages by the need for continuity, discovery, finding a known item and returning to a place; keep location when content is appended or replaced.
- A continuation cue at a viewport edge must not promise content that is not there or vanish unexpectedly.
- List markers that add competing noise are removed; a marker that signals a repeated action stays.

## Time pressure and urgency

A countdown, a pulsing button or a celebratory flourish can distort a decision. Inspect visual and temporal presentation of choices for urgency that is not real, hidden information and unequal discoverability, and correct the hierarchy, timing and labels so the choices and their consequences are clear. Where a time limit is real, let people extend or switch it off; real urgency is a persistent cue, not a flash.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| people re-read or lose their place near an animation | competing motion beside reading | quiet or stop it while text is up; compare with and without |
| text fully formed for under a second | hold set by taste | check against `caption_text_timing.py text` and lengthen or cut |
| hierarchy fine in the still, wrong in motion | entry order and hold fight the ranking | re-rank weight, order and stillness over time |
| the transition replays all values from zero | identity not kept | animate from the previous state with matching scales |
| viewer cannot say what changed | change blindness | add a cue that is not motion, or compare with a cut |
| a pulse pushes a choice | urgency motion | remove it; state any real limit in text |

## Completion checks

- [ ] Essential text, controls and diagrams have stable, measured windows.
- [ ] Concurrency was reduced around dense reading or decision tasks.
- [ ] The task was compared with and without competing motion, using real content and a real task.
- [ ] Changing data keeps identity and prior context, and complex sequences offer replay, pause or a persistent end state.
- [ ] Mechanical timing figures are reported as estimates; comprehension was checked with people or marked NOT RUN.
