# Beats, Pivots and Consequences

> **Load when:** structuring the actions of a sequence so each one changes something: marking beats, staging a pivot, giving actions residue, solving beat timing against constraints, or deciding what the viewer must read first and what can wait.

## A beat is a change

A beat happens when the goal, information, power, emotion, location, state or direction of cause changes. It does not happen at every cut. Mark each beat with its kind: setup, escalation, pivot, consequence, recovery (or hold). Give the important pivots contrast in time or composition, and make sure each beat earns its screen time by changing the story state. `scripts/beat_sheet.py` flags a beat that names no change, so a list of events that never alters the situation is visible at once.

## Stage the pivot

- **Anticipation before, recognition after.** A held breath, a glance, a preparation can create expectation before the pivot; a hold after it gives recognition. Decide both lengths against the pivot's weight and compare alternatives; a pivot with no hold after it, and shorter than the median beat, is flagged.
- **Do not bury it.** Simultaneous type, camera, effects and sound compete for the viewer at the moment that matters. List what else is happening (`concurrent` in the beat sheet; `pivot_max_concurrent` sets the limit, default 2) and move competing events earlier or later. Fast cutting can carry a pivot if direction and action continue across the cuts.
- **Interrupt for impact.** A brief pause at a decisive contact (hit-stop) strengthens force when you choose exactly what pauses: which subjects, the camera, effects, the clocks, and how the scene resumes. A global freeze may stop input, audio or processes that must continue. Compare the event with and without the hold for perceived force and, in interactive work, responsiveness.

## Give actions residue

Let an action leave a trace: a changed pose, a changed environment, a sound, a status, a relationship, a different expectation. Residue makes causality visible and stops motion from reading as disconnected spectacle. Use a secondary response after the main action where the world should feel affected. A persistent surface (sand, dust, a painted wall, a screen) can hold added, moved and erased marks as the image, with retained traces controlled as part of the picture: keep framing and capture conditions stable, plan which changes can be undone, and test exposure and texture at playback speed.

Track residue: `scripts/continuity_matrix.py` takes `persistent: ["hero.damage"]` and fails a value that heals unless the story allows it. Supporting actions (a glance, a breath, a weight shift, a fidget, an environmental reaction) should come from the behaviour and the dramatic beat, not from independent loops; compare the scene with and without each for attention and meaning.

## Solve timing from the beats

When beats have an order and some flexibility, solve the timing instead of typing durations. `scripts/beat_constraint_solver.py FILE [--fps N] [--total-ms MS] [--stretch] [--output PATH]` takes beats with `after` (precedence), `duration_ms` (preferred), `min_ms` and `max_ms`, `earliest_ms` and `latest_ms` (a window for the start), and `hold_ms` (a pause dependants must wait out). It orders the beats, starts each after its predecessors' ends and holds, and with `--total-ms` fits the schedule to a length: it shortens the beats on the critical path that declare a `min_ms` (in proportion to what each can give), or with `--stretch` lengthens those with a `max_ms`; beats with no `min_ms` are rigid. If the target cannot be met it says by how much it misses and which beats are at their minimum. With `--fps` it rounds every start and end once to a frame and checks that rounding has not put a beat before its predecessor. A `latest_ms` that cannot be met stops the solve.

Express the important events (an arrival, a first contact, a peak, a settle, a reveal) as time or shape constraints, and keep hard required relations apart from soft preferences: a required order or window belongs in `after` and `earliest_ms`/`latest_ms`; a preferred length belongs in `duration_ms`. Hold lengths are part of the constraint, not an afterthought.

## Decide what is read first

When several things compete, rank them by what must be understood, then allocate visual weight, entry order, isolation, hold, stillness and sound to match. A hierarchy that is right only in a paused frame fails in motion. Test the first read with an unfamiliar viewer: state the intended order of information, watch a brief first viewing, isolate the competing cues, and retest the smallest correction. Saliency is not comprehension.

To diagnose attention interference, compare the task with and without the competing animated layers, interruptions or peripheral motion; look for missed information, regressions in reading, a lost place, extra effort; then quiet, pause or remove the competition while keeping the cues the task needs.

## Interactive beats

An interactive beat is built from the action available, its visible consequence and what the participant knows when choosing. Vary action intensity and rest deliberately. A branch or an expressive choice is legitimate; a promised consequence that never arrives is not. A passive moment, a reconverging branch or a constrained choice can be intended, provided its role is legible and the choice is labelled honestly.

## Review beat strength

- Hide the text and dialogue for a pass: do the visual beats still register where you expect?
- Compare alternative hold and anticipation lengths around each pivot.
- Ask of every beat what it changed; remove it or justify it if the answer is nothing.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| Every shot called a beat | cuts mistaken for change | `no-state-change` findings |
| Action with no aftermath | no residue | `dead-end`; consequence field |
| The pivot goes unnoticed | buried or too brief | `pivot-buried`, `pivot-short` |
| A long run of events, same situation | beats do not change state | the change from and to |
| Solved timing reads wrong | holds or minimums set wrongly | the report's critical path; hold lengths |
| Damage heals between shots | residue not tracked | `residue-lost` |
| Viewer misses the thing that matters | hierarchy only right when paused | first-read test with a fresh viewer |

## Completion checks

- [ ] Every beat has a named change, or is a recovery or hold with a reason.
- [ ] Each pivot has anticipation and a recognition hold, and nothing else competes with it.
- [ ] Actions leave residue that later shots respect.
- [ ] Beat timing was solved (order, windows, holds, total) and read at frames.
- [ ] A fresh viewer read the intended thing first.
