# Information, Knowledge and Reveals

> **Load when:** the sequence turns on who knows what and when: dramatic irony, concealment and mistaken belief, a reveal behind a cut, page turn, scroll position or viewport edge, a gap the viewer fills in, a gaze that leads to something, or the order in which the viewer must read things before a payoff makes sense.

## Keep a knowledge table

For any sequence that withholds or stages information, write down, beat by beat, three things: the facts (what is true), what each participant believes, and what the audience knows. Most reveal failures are visible in that table: a payoff that needs a fact nobody has given, a clue shown for a quarter of a second, a character who learns something the audience never saw, a concealed fact whose concealment costs nothing.

`scripts/beat_sheet.py` reads this table from the beat sheet: `reveals` (the facts the audience or the subject learns at a beat), `requires` (facts needed before a beat makes sense), `mystery` (true when withholding is the mechanism) and `clue` (a plant that a later beat must pay off). It reports a required fact the audience never gets or gets too late, a clue nobody uses, a fact the subject never learns, and the interval during which the audience is ahead of the subject. `scripts/reading_time_check.py` then checks that each clue, setup and turn stays legible long enough to be taken in (see below).

## Audience ahead of the subject (dramatic irony)

Let the viewer notice a consequential clue while the person in the scene carries on, then time the recognition and the response.

1. Plant a clue the audience can read: large enough, held long enough, placed where the eye already is. Decide the time it needs, and have the clue stay legible for it before the subject can react (`clues` in the reading check: the audience's time with the clue before `subject_reacts_at` against its need).
2. Make the subject's inattention believable. A delayed reaction with no reason reads as a mistake, not irony.
3. Place the recognition where the information changes the action, and let the response show it.
4. Choose the gap: too short and the audience is not ahead; too long and the tension spends itself or the audience loses patience with the subject. `clue_min_ms` in the beat sheet flags a gap under your minimum. A clue planted in frame keeps the audience doing the noticing; the other ways to put them ahead are an earlier scene, a cutaway the subject does not see, or a caption or narrator. A cutaway is clearer and suits a short piece or a young audience; narration is the least subtle and the most reliable.

### Unequal knowledge, concealment and mistaken belief

For a scene built on concealment (mistaken identity, a hidden object, a secret): specify the concealed fact, each participant's current belief and what the audience knows. Then pick the event that moves one belief while raising the cost of keeping the secret: an entrance, an exit, a prop, an overheard remark or a sightline. Put recognition where it changes what someone does. A late reveal helps only while the audience can still follow the causal chain; a concealment with no rising cost is only waiting. Decide whether the audience shares the secret: if they know it, the scene plays as suspense and the rising cost carries it (as in the section above); if they do not, it plays as surprise, and the recognition must be prepared by clues that make sense on a second look.

## Reveals across a boundary

A reveal is controlled visibility. Place it across the real boundary that conceals it: a page turn, a viewport edge, a cut, a slide advance, a controlled interaction. Then inspect what the audience can already see before the boundary, because anything visible ahead of it gives it away.

- Allocate setup and reveal space and time to the delivery format and reading direction: the next page, the area below the fold, the part of a spread seen together, and right-to-left or vertical reading all change what is hidden. Check the real layout, not a rule about even or odd pages.
- In `reading_time_check.py`, a `reveals` entry names the `boundary` time, the `setup` item (read before it), the `turn` item (the payoff), a minimum hold after, and any `explanation` items. It reports a setup not legible long enough before the boundary, a turn visible before the boundary, a turn that does not stay long enough to register, and an explanation that shows before the turn has landed.
- For a time-based reveal triggered when content crosses a visibility boundary, decide what happens on first entry, re-entry and cancellation, keep the content available when the trigger or the animation cannot run, and test rapid traversal and partial visibility.
- For scrolling, map a declared scroll interval to progress with the geometry of the scroller and the subject, reverse movement, resize and boundaries in mind, and decide whether a property tracks position directly or follows through a dynamic response. Map layers to viewpoint or scroll for controlled relative displacement while the content stays readable and the input relationship predictable, compare a static or reduced-motion version, and test the whole range of real input speeds. Test the hierarchy at successive actual scroll positions so the viewer can always tell where they are. Choose continuous scrolling, bounded pages or a mix by the need for narrative continuity, discovery, finding a known item, progress and return to a place; keep location and meaningful navigation when content is appended or replaced; and show a continuation cue at a viewport edge only if it is truthful.
- Reading direction matters: build layout and movement from logical directions (start and end rather than left and right), with explicit exceptions for spatial or conventional meanings, and test mixed-direction content.

## Leaving a gap on purpose (ellipsis)

Omit an intermediate action and choose the before and after views so the viewer infers the change, the time jump or the consequence. Test the gap for the closure or uncertainty it should leave: show it to someone, ask what happened, and add a cue only where the omission produces the wrong reading. This differs from hiding a technical reset behind cover; here the viewer's construction of the missing event is the effect. Where the gap links unrelated images by association instead of sequence, say so and test that association reads.

## Reading order, anticipation and payoff before capture

When a reveal or a visual joke depends on timing, prototype the reading order, the anticipation and the payoff in the animatic before committing to capture or final animation. Choose a practical or digital way of making the motion by whether it can hit the required reveals at the required times: a physical mechanism that cannot be repeated to the frame, or a camera move that cannot arrive on the beat, makes a mistimed joke however attractive the method.

- **Preparation.** Prepare an action by loading the body, changing the gaze or pose, giving environmental information or holding an expectation. Tune its visibility and length against the action and the payoff. Omission, reversal and repeated false preparation are tools when the reading calls for them.
- **Gaze.** A look toward a meaningful target should be coordinated with the audience's chance to follow it and the reveal there. Check the eyeline, the staging and the shot changes for a misleading destination. For direct versus in-world address, see `transitions-and-continuity-across-cuts.md`.
- **Hidden causes.** When the cause of what the viewer sees lies in a system (a service, a queue, a person off-screen), map the visible stages against the underlying actions, dependencies and handoffs, and decide which changes are observable, which are delayed, which recoverable and which invisible. Show only what the story needs; do not imply a cause that is not there.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| Payoff feels arbitrary | a prerequisite fact is missing or late | `fact-never-given`, `fact-after-use` in the beat sheet |
| Irony does not land | clue too brief or off the eye's path | clue need against exposure before the reaction |
| The reveal is spoiled | something visible before the boundary | `turn-visible-early`; the frame before the cut |
| The turn happens but nobody notices | no time to register, or an explanation lands over it | hold after the boundary; explanation timing |
| Gap leaves the audience lost | the before and after views do not imply the change | show the pair to someone cold |
| Concealment is tedious | concealment costs nothing and nothing changes belief | the belief table; the rising cost |
| Scroll reveal fires wrongly on re-entry | re-entry and cancellation were not decided | rapid traversal test |
| Mystery reads as an error | withheld fact not marked as intended | whether the beat is `mystery` |

## Completion checks

- [ ] A knowledge table exists: facts, each participant's belief, the audience's knowledge, by beat.
- [ ] Every fact a beat needs is given before it, or the withholding is marked as the mechanism.
- [ ] Clues are legible for their need before the subject reacts; recognition falls where it changes action.
- [ ] Each reveal sits across a real boundary in the real layout, and nothing visible gives it away.
- [ ] Setup is read before the boundary; the turn registers; no explanation lands over it.
- [ ] Gaps were tested with a viewer who had not seen the sequence.
