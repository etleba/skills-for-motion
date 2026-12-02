# Motion Sketches and Animatics

> **Load when:** externalising timing, choreography and transitions with a cheap temporal prototype; building an animatic from real frames; choosing between pose-first and straight-ahead construction; testing an omitted action; or fixing which timings are approved.

Sketch time before fidelity. Block beats, framing, poses and states, camera, text and the major transitions with minimal assets, then see whether the event structure works before any surface exists. Neither a contact sheet nor playback replaces the other: the sheet shows the progression and spacing, playback at target speed shows rhythm, reading time and recurrence.

## The animatic from real frames

`python animatic_strip.py build --input animatic.json --out-dir frames/ --gif a.gif --strip s.png --exposure e.json` (input: `assets/animatic.schema.json`) turns beats into a playable animatic. A beat is a still, a short sequence or animated image, or a text card, with a hold in seconds or frames, an attention `role`, a `locked` flag, an optional `min_hold_s` and a sound `cue`. The outputs are:

- the **frames and GIF** at the stated frame rate;
- the **strip**: one cell per beat with its timecode, length, role and lock state, and a timeline bar with the cues on it, so the structure is visible at a glance;
- the **exposure sheet**: every frame, with the beat and source frame it shows.

The report checks what is mechanical about time:

- **Time base.** Holds are rounded to whole frames at the stated rate; the report gives each rounding error and the cumulative drift, and warns when it exceeds half a frame. Set `editorial_fps` when the downstream edit runs at another rate, and it names the beats that would fall between frames there. Match the animatic's time base to the editorial and render assumptions from the start.
- **Holds** shorter than the beat's own `min_hold_s`, and sequences that are cut or held to fit.
- **Length** against `target_s`.
- **Sound cues** with their offset, in frames, from the beat they belong to.

## Design the sketch around questions

Write the questions the animatic must answer: does the reveal read; is the camera path comprehensible; is the setup clear; does the transition fit the copy. Make the sketch show exactly that. For a disputed beat do not argue: add `alternates` (`{"settle": [{"label": "quick", "hold_s": 0.4}, {"label": "long", "hold_s": 1.6}]}`) and the whole animatic is rendered again with each alternative timing and laid side by side in `alternates.png`. Annotate proxy limits so a rough artefact is not mistaken for intended style.

## Attention roles and onset collisions

Give every beat a role and keep roles honest over time: **focal**, **supporting**, **anchor** (the stable thing that carries continuity), **ambient**, and **reading** (text or a detail that needs time). Roles shift through establishment, pivot, consequence and recovery. When two onsets collide, resolve the ownership of that moment rather than serialising everything: group the elements so they move as one, suppress the lesser, share a cadence, or set them in deliberate counterpoint. Stable anchors can carry continuity without every object moving. Cuts are right where continuous movement would falsely imply identity or causality.

## Construction: pose-first, straight-ahead or both

Choose by what the motion is discovering.

- **Pose-first (pose to pose):** establish storytelling keys, informative breakdowns and spacing first, then in-betweens. Use it when timing and staging are the problem and structure must be controlled.
- **Straight-ahead (sequential):** make frame after frame, letting the action develop. Use it when the movement itself is being discovered (fire, a character's spontaneous act). Monitor accumulated drift.
- **Hybrid:** keys for the structure, straight-ahead for the detail inside it.

For straight-ahead work against keys: `python animatic_strip.py drift --sequence frames/ --key 0=k0.png --key 12=k12.png --key 24=k24.png`. At each key it reports the overlap of the subject, its offset (fraction of the diagonal) and the change of scale, and accumulates the shortfall. A key that is not reached within the thresholds (`--min-overlap 0.85`, `--max-offset 0.03`) means the shape or timing has drifted: redraw toward the key before continuing, or re-time the action.

## Omitting an action

Leaving out the middle of an action and cutting between a before and an after makes the audience infer the transformation, a time jump or a consequence. Choose the before and after views so the subject and framing are held enough to be recognised, then tune how much has to be inferred. `python animatic_strip.py gap --pair before.png=after.png --sheet gap.png` gives the share of the frame that changed, the share held (the anchors the viewer has to hold on to), the edge-structure match, and the subject's shift and scale. With few shared anchors the viewer has nothing to hold: keep the framing, the subject or the light fixed through the cut. Add a cue only where the omission creates the wrong reading, and test by showing the pair to someone who has not seen the action.

## Sound and the edit

Use temporary audio where rhythm or dialogue is structural, and reconform when the final audio changes: move each cut and hit to the new track's beats and lines, then recheck the locked beats. Preserve handles (a few frames of extra action at each end of a shot) so a cut can move when the audio does. Check that the idea still works silent when its meaning should be independent of sound. The drivers reference holds the sound relations.

## What is locked

An animatic can be a contract, selectively. Lock event order and approximate duration only when approved; do not let a crude sketch freeze all micro-timing. The report lists `locked` beats with their frame ranges and the `provisional` ones whose micro-timing must not be copied downstream. Carry key frame or state identifiers into production when it helps traceability, and update the animatic when a major production change invalidates it.

## Review loop

Compare intended movement with the observed effect, adjust through craft, and keep a memory of the previous result and the intended future while judging the new one: the mismatch between them is the information. Review at target speed; use frame stepping and sheets to diagnose, not to replace playback.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| Polishing look before timing works | fidelity ahead of structure | return to blocks |
| A beat is too short to read | hold below need | `min_hold_s`; lengthen or change what it shows |
| Cut lands a frame off downstream | time base mismatch | set `editorial_fps`; whole-frame holds |
| Everything moves at the punchline | onset collision | assign ownership: group, suppress, share a cadence |
| Straight-ahead action wanders | drift | `drift` against keys; redraw toward the key |
| An omission is not understood | too few anchors, or the wrong before and after | `gap`; hold the framing; add a cue |
| Only the best shot was sketched | no causal sequence | sketch the whole sequence |

## Completion checks

- [ ] The animatic answers named questions.
- [ ] Events, holds and edit points read at rough fidelity, at target speed.
- [ ] The time base and its rounding were checked against downstream.
- [ ] Locked and provisional timings are listed.
