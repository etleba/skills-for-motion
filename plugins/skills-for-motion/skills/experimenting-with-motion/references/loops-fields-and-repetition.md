# Loops, Fields and Repetition

> **Load when:** composing a field of recurring actions for open viewing, repeating a unit with controlled change, generating group and phrase choreography, closing a loop on real footage, or building a physical cyclic display.

## A field of recurring actions

A field for exploratory viewing has no compulsory cut sequence and no single focal path. It rewards roaming attention: each local action is clear on its own, neighbouring actions relate in space and phase, and nothing dominates unless you meant it to.

`python loop_field.py field --cols 6 --rows 4 --size 480x320 --frames 72 --periods 24,36,72 --phase random --unit orbit --sheet field.png` renders the field and measures it:

| Measure | Reads | Flag when |
|---|---|---|
| least visible cell | share of a cell that changes in any frame | below 5 per cent: the action will not read |
| dominance against fair share | how many times its fair share the busiest cell takes on average | above 3: a focal point nobody chose |
| beat prominence and modulation depth | whether the total motion pulses as one | prominence above 8 with depth above 0.1: phases have lined up |
| neighbours in unison | adjacent cells with the same period and nearly the same phase | more than 20 per cent: the field reads as one object |
| field repeat | least common multiple of the periods, against frames rendered | a clip that is not a multiple of every period jumps at its loop |

Choices to make before rendering:

- **Unit.** `pulse`, `orbit` or `slide`: the action must be clear at the cell size.
- **Periods.** A set of unrelated periods makes the whole field repeat only after their least common multiple, which keeps it from reading as a pattern, and also means a short clip cannot loop cleanly. Decide: render a multiple of every period, or accept per-cell loops that restart out of step.
- **Phase scheme.** `random` avoids a path; `wave` and `lattice` suggest a direction or a grouping and so bring back a path; `unison` is the control that shows what accidental alignment looks like. A wave is a compulsory path even if it is gentle.
- **Density.** More cells spread attention thinner and make each action less clear; fewer cells make each one a character.

Then inspect the whole field and a few individual loops at real size for intended repetition and for competing distractions, and watch for the minute where cells align by accident.

## A recurring unit with one controlled change

Establish a recognisable unit, then change exactly one thing about it on each return: spacing, scale, orientation, content (colour), speed or duration. Expectation develops because the audience learns the pattern and then the step.

`python loop_field.py series --vary scale --repeats 5 --schedule geometric --step 0.2 --period 24` renders the repeats and reads each back from the frames: the intended feature must move by a noticeable step (default 8 per cent), the others must hold (default under 5 per cent), and with a linear schedule the steps should be even enough to anticipate. Orientation shows only on a bar, so use `--unit slide` for it. The check also catches a render that clips: scale stops growing when the unit reaches the frame.

For a repetition whose changes carry story (effort, disguise, damage, residue, the response of others), change one consequential feature per return and decide when to escalate, reverse or stop. Escalate while each change is noticed and the next is anticipated; reverse when the audience expects escalation and the reversal is the point; stop when a further change no longer adds meaning. The series output tells you whether the change is noticeable and steady; whether it is funny, sinister or tiresome is for watching.

## Groups and phrases

Subdivide space into tagged groups and time into phrases, assign a transformation to each group in each phrase, vary parameters from a seed, and check what the generator cannot judge. `python loop_field.py groups --cols 8 --rows 5 --tags checker --groups 3 --phrases 4 --phrase-frames 18 --seed 3` reports bounding-box collisions per frame and groups that move together (correlated displacement above `--max-sync`). Fix a collision by widening spacing, shrinking the motion, or giving the group a different phrase; fix accidental synchrony by giving the groups different transformations in the same phrase. Tag rules `rows`, `cols`, `checker`, `rings` and `halves` make different spatial structures; choose by what the viewer should group.

## Closing a loop

Choose how the cycle ends before choosing how it joins.

- **Causal reset.** The ending recreates the opening situation through its own cause: emptying, closing, returning, transferring the active state. Keep a readable consequence before the next cycle begins, and watch repeated viewings: a reset can undermine the meaning (the effort is wasted) or strengthen it (it is the point).
- **A frame that returns.** Search the late part of the footage for a frame that matches the opening: `python loop_seam.py search --input clip.gif --from 0.6 --top 5`, or `--window 2.0,3.5` in seconds. Each candidate has its exact presentation time and mismatch (compared after a soft blur, so a small subject that has moved far still counts as far) and a continuation mismatch: does the frame after it match the opening's second frame, so the motion goes on the same way? A picture can match while the motion runs backwards. `--write-loop loop/` writes the cut. Then inspect the neighbouring frames, the exposure through the seam and what the story does there.
- **A cross-dissolve.** `python loop_seam.py dissolve --input frames/ --overlap 8 --out-dir loop/ --space linear` blends the end onto the start; the loop is shorter by the overlap. The report gives the new cycle length, the share of the picture that differs between the two images while they blend (doubled structure), the brightness dip inside the blend, and the new wrap. A dissolve hides a seam under a blend and does not join two different motions: two poses cross-fading leave a ghost, and a longer overlap leaves a longer one. Prefer a cut on a matching pose or a redraw toward the start when the poses differ.
- **An audit.** `python loop_seam.py check --input frames/` classes the wrap: a repeated endpoint (the last frame equals the first and plays twice), a pop (the picture or the subject jumps several times a normal step), a hold that doubles at the seam, or ordinary.

## Physical cyclic displays

A zoetrope, praxinoscope or phenakistoscope shows a loop through a mechanism, so the relation between the phases and the viewing device is the experiment. With N phases arranged around a drum or disc turning at `r` revolutions per second and a slit or strobe that shows each phase once per revolution of the phase pitch, the apparent frame rate is `N x r` per second; the picture is stable and moving when the strobe or slit rate equals that. Registration matters: a phase displaced from its neighbours shows as a jump, in proportion to the angular error divided by the angle between phases. The observer's position decides blur (slit width against viewing distance) and which phases are visible. Prototype at small scale, change one of phase count, speed, slit width and viewing position at a time, and measure what you can: render the preview sequence and run `python delivery_stress.py flash --input preview/`. A strobed physical device is a flashing source in the world; it follows the flashing exception only in a stated, warned context.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| The eye goes to one spot in the field | one cell dominates | equalise amplitude or area; check dominance |
| The whole field pulses | phases aligned by accident | spread phases; vary periods |
| The loop jumps in some cells | clip length not a multiple of the periods | render the common multiple |
| Series feels random | several features change per return | change one; read the report |
| Series change goes unnoticed | step below the noticeable step | enlarge the step |
| Seam hitch every cycle | duplicated end frame, or speed mismatch | `check`; drop the repeated frame; `search` |
| Ghost doubled lines in a dissolve | different poses blending | shorter overlap, cut on a matching pose |
| Groups collide or march together | transformations too similar or spacing too tight | widen, differentiate, change phrase |

## Completion checks

- [ ] The field's dominance, beat and unison measures were read and the loop policy chosen.
- [ ] A series changes one feature by a noticeable, steady step, confirmed on the frames.
- [ ] The loop's closing strategy is chosen, and its wrap was audited on the delivered frames.
- [ ] Any physical display's rate and registration relation were prototyped before scaling.
