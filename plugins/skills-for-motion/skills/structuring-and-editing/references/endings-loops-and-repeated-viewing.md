# Endings, Loops and Repeated Viewing

> **Load when:** deciding how a piece ends, returns or repeats: resolving, ending on an open question, returning to the start causally, looping, handing over to interaction, closing a version that will play many times, choosing the poster or fallback frame, or checking what the delivered ending actually does.

## Choose what the ending is for

An ending is a decision, not the point where the duration ran out. Choose its function: resolve the story question, reveal a new frame on what came before, return to the origin, leave productive ambiguity, hand over to the viewer. The final image, sound and motion should show the consequence of what happened.

| Class | Behaviour | Fits | Watch for |
|---|---|---|---|
| one-shot with a permanent final hold | plays once and the complete state stays | titles, introductions, many web uses | the held frame must be a complete, readable state |
| closure or settle | comes to rest on the consequence | most stories | ends in motion by accident |
| causal return | the ending recreates the start by a cause that is shown | episodic loops with meaning | the reset undoing the payoff |
| seamless loop | first and last states are continuous | abstract or material cycles | speed, phase and hidden state across the seam |
| episodic loop | event, resolution, hold, reset repeats | demonstrations, identity | noticeable; needs a real hold |
| ambient loop | small continuing movement, no drama | atmosphere, one per view | competing loops |
| continuous process | ongoing by nature | scanning, flow, measurement | looking unfinished instead of ongoing |
| cliff or hand-off | ends in an unresolved movement, question or changed relationship | a continuation exists | resting so long it reads as closure |
| ping-pong | forward then backward | pendular things | one-way effects (impacts, emission, speech) cannot reverse |

### Return causally

A loop whose ending recreates its start by a cause (emptying, closing, returning, handing the active state on) has meaning; a loop that merely resets hides a technical cut. Design the ending so the viewer reads a consequence before the next cycle begins: the payoff state should be held and differ from the start. Then watch several cycles to see whether the reset undermines or strengthens the meaning. Seed the beginning with elements that make the return feel motivated. A perfect pixel match that makes no story sense is still a failed loop; a deliberately changed ending can be right.

### End unresolved on purpose

When continuation is intended (another scene, an interaction, a series), end on an unresolved movement, question or changed relationship, and keep enough orientation for the next scene to mean something. This is a choice against closure and release; it is not permission to hide a broken interaction, withhold a result the viewer needs, or trap them in an endless loop. When a truthful cue is needed that more exists (a viewport edge, a next screen), show it only if the content is there. If a test viewer takes the open ending for a fault (the piece seems to have stopped), add orientation: a final pose with a clear direction, a cue that more exists, or one more beat of the changed relationship. If they take it as closed, cut before the movement settles; the loop audit's `cliff` intent warns `comes-to-rest` when the ending holds still long enough to read as closure.

### Hide a reset behind real cover

A reset or construction cut can be hidden behind occlusion, darkness or a transition that truly conceals it. Restore all dependent state before it shows again, and check the whole frame for leaked discontinuity: shadows, reflections, trails, labels. Where an end needs a return frame, search a constrained late interval for the frame closest to the intended opening state, keep its exact time and mismatch, choose a defensible loop cut from the candidates, and inspect neighbouring motion, exposure and story continuity before building the cycle.

### Segments and fields

Separate a one-time entrance from a repeatable idle segment: define the bounds, and the position, velocity and visual state at the handoff, and configure the player or deliver the parts so the host plays them as intended. A field of recurring actions for roaming attention (an installation, a tableau) has no single focal path: give each loop local clarity, vary phases so the whole does not pulse in unison, and inspect the field and each loop for deliberate repetition and distractions.

## Measure what was delivered

`scripts/loop_ending_audit.py` has two modes.

**State mode** (JSON `{first, last, mode, tolerances, velocity, consequence}`) compares first and last states property by property against an intent: `seamless-loop`, `causal-loop`, `closure`, `settle`, `cliff` or `hand-off`. Negative tolerances are refused. With `velocity` it also checks speed across the wrap (a position can match while speed jumps), and a causal loop without a described `consequence` is flagged.

**Frames mode** reads what was delivered: `--frames FILE_OR_FOLDER` (animated GIF, APNG or WebP, a folder of numbered images with `--fps`, or a video if ffmpeg is found) with `--intent`, and optionally `--background R,G,B` for transparent frames, `--hold-eps`, `--seam-ratio`, `--min-end-hold-ms`, `--min-payoff-ms`. It measures the difference between every pair of frames including the wrap, and reports: the wrap step against the steps either side of it (a pop, or a repeated end frame that makes the loop hitch); speed before and after the wrap; the dwell on the first and last images; the longest hold and the frame it is on; whether the first frame, which is what a static fallback usually shows, matches the settled state; and whether a closure ends in motion. Its thresholds are yours (the defaults only flag), and its measure is pixel difference, so it finds seams and unfinished endings; it cannot say whether the return makes sense.

Use the results to choose: shorten, quieten, re-phase, stop or replace the loop. Then check the delivered file in its real surroundings for several consecutive cycles.

## Repeated viewing

- **Reduce novelty dependence** where content repeats often. The first viewing may be theatrical; the hundredth must not demand attention. Persistent installations and interfaces need fatigue-aware motion: a lower amplitude, a long hold, or a stop after a few plays.
- **Compare first impression, response after the task and response after repeated use,** controlling exposure and presentation, sampling the moments that matter, and keeping emotional ratings apart from task performance.
- **Layer rewards for rewatching** (a clue that pays off, a detail that changes meaning) without hiding anything the first reading needs.
- **Vary on purpose.** For procedural or randomised content, evaluate over relevant seeds, starting conditions and parameters: inspect the distribution of event times and failures and the spread of outcomes, and choose either a robust region of settings or the deliberate variation you want to keep.

## Finish cleanly

Check final holds, audio tails, handles, loop derivatives, encoding, and the static or reduced-motion ending. Make sure no transient state becomes the poster or fallback by accident; choose it from the settled frame. Play several consecutive repetitions.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| The loop hitches | repeated end frame or speed jump at the seam | `repeated-endpoint`, `speed-jump-at-wrap` |
| The loop pops | wrap step much larger than its neighbours | `seam-pop`; the frames either side |
| The ending just stops | no consequence, or ends mid-motion | `ends-in-motion`, `end-hold-short` |
| Reset undoes the payoff | payoff not held before return | `no-readable-consequence` |
| Poster shows a half-built state | fallback taken from frame 0 | `poster-differs` |
| An intro repeats endlessly in a persistent place | no repeat policy | plays and holds |
| A cliff reads as closure | rests too long | `comes-to-rest` |

## Completion checks

- [ ] The ending has a stated function; a cliff or loop is a choice.
- [ ] A causal return shows its consequence before the reset and was watched over several cycles.
- [ ] Seams were measured on the delivered frames; speed, not only position, matches.
- [ ] The poster or fallback comes from the settled state.
- [ ] Repeated playback was reviewed for fatigue and false emphasis.
