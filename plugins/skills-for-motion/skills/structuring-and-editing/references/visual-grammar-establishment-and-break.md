# Visual Grammar: Establishment and Break

> **Load when:** a sequence repeats a visual or temporal rule (framing, transition, type, direction, colour, material, rhythm, exposure cadence) and a change to that rule has to mean something; a repeated unit needs developing; a medium or technique changes mid-piece; or an ornamental pattern has to carry a hidden story.

## Teach the grammar, then break it for a reason

A break has force only because the audience learned a rule first. A rule can be small: a fixed camera, a horizontal system, a monochrome field, a smooth motion, a grid, a steady beat.

1. **Choose few, distinctive rules.** Every rule you add is one more the viewer must learn before a break can register. Pick the dimensions that matter to this story: camera, rhythm, palette, shape, edit, sound, type, direction, medium, exposure cadence.
2. **Establish early enough and long enough to recognise.** Show the rule repeatedly with variation so it is visible without being monotonous. There is no fixed ratio of establishment to break: a short work can establish a rule in a few beats or rely on what the audience already knows, and a very long setup can lose attention. Test whether a viewer could state the rule.
3. **Break one dimension.** If camera, palette, rhythm and shape all change together, no specific break reads. Keep enough of the established context to perceive the violation. A break is stronger when something stays the same: a horizontal system turning vertical only at the title; a monochrome field accepting one colour at the moment of verification; smooth motion becoming stepped at the failure.
4. **Break at a pivot,** a revelation, a rupture or a change of viewpoint, not for spectacle.
5. **Decide the aftermath.** After a break the grammar can restore, change for good, or absorb the exception. The aftermath is where the consequence shows: a return to the old grammar with no residue makes the break decoration. A gradual drift is a different device (see `tone-emotion-and-defining-tension.md`).
6. **Distinguish a temporary accent from a lasting state change.** A motivated departure placed beside its baseline, with orientation tested through the transition, can be an accent that returns or a new default. An exception that accidentally becomes the default is a failure to say which.

`scripts/editorial_rhythm_lab.py` checks this on a beat list whose `grammar` is a word or a dict of dimensions: how many beats the rule was established for before each break (`min_establish`, default 3), how many dimensions changed together, and whether the grammar afterwards restored, changed for good or stayed unsettled, flagging a restore with no consequence.

## Develop a repeated unit

Establish a recurring visual unit (a shape, a spacing, a card, a type treatment), then change a controlled dimension of it (spacing, scale, orientation, content, speed or duration) to build expectation without losing the pattern. To make rhythm transferable, reduce a repeated design to an ordered sequence of relative sizes and intervals, then vary the sequence by omission, reversal or scaling; the rhythm stays recognisable without repeating the outlines.

## An ornament that tells a story

A repeating decorative field can carry a contradiction: build it so controlled secondary clues, small differences inside the pattern, appear across the opening, the progression and the ending and reveal what the surface hides. Design the clues so the field reads as pure ornament at first, and so each later appearance changes how the earlier ones are read. Ornament with no narrative function is only decoration; a clue that cannot be found is a defect. Show the piece twice to someone who has not seen it: if no clue is found on the second viewing, enlarge the difference or hold one instance where the eye already is; if the contradiction is read on the first pass, before the ending needs it, make the early clues smaller. When a field cannot carry clues (too small, too busy, seen only once), put the contradiction in one object or one sound instead.

## Cadence and medium as grammar

Exposure cadence is a grammar dimension: drawing on ones, twos or holds is a choice relative to the output frame rate, tested framewise and at speed. A change of cadence at a pivot (from twos to ones, held to fresh pose) can be the break, but drawing exposure and output rate are different quantities, and a single still does not demonstrate either.

When mixed media or collage is the grammar, set compatible or deliberately opposed rules for edge, depth, scale, texture, crop, colour and transition, and tie the juxtaposition to a reason; unrelated media pasted together is not a grammar. Assign changes of medium to narrative development (this is where the drawing turns to live action because the character crosses a threshold) and remove a technique when its complexity hides the progression.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| The break goes unnoticed | rule was not established, or too many things changed | `break-before-rule`, `many-dimensions-break` |
| It reads as a mistake | no motive; no established baseline | what pivot the break belongs to |
| Everything returns to normal | no consequence | `restore-without-consequence` |
| Pattern feels like filler | repetition without development | which dimension changes between repeats |
| Clues in the ornament never found | too subtle or not repeated | whether a fresh viewer finds them on second viewing |
| Collage looks pasted | no reason for the juxtaposition | the rule each medium follows |
| A new default appears by accident | an accent was not marked as temporary | whether the exception was meant to last |

## Completion checks

- [ ] The base grammar can be stated by a fresh viewer.
- [ ] Each break changes one dimension, at a pivot, after the rule was established.
- [ ] The aftermath (restore, change, absorb) is decided and shows a consequence.
- [ ] Repeated units develop through one controlled dimension.
- [ ] Changes of medium or cadence are tied to narrative development.
