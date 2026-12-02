# Repetition, Routine and Satire

> **Load when:** building a sequence on cumulative or comic structure: an action that returns with a change, a motif that comes back in a new context, a ritual or routine that something disrupts, or a parody that mocks a subject by taking its own logic seriously.

## Repeat with one consequential change

Repeat a recognisable action and change one consequential feature on each return: effort, disguise, damage, residue, response. The audience compares attempts and starts to anticipate the next change, which is where the pleasure and the tension are. Repetition differs from a mechanical loop because state persists and the final consequence matters.

1. Name the action and the features that can vary (the knock gets louder; the disguise gets worse; the dent stays).
2. Change one per return. If nothing changes, the repeat is padding. If several change, the audience cannot tell which one mattered or what to expect next.
3. Order the returns so a pattern is learned (usually three or four returns), then decide: escalate, reverse, or stop. Escalation is a monotonic rise in the feature that changes; reversal sets the pattern against itself; stopping early can be funnier than completing the count. Beyond the point the pattern is clear, each extra return costs attention.
4. Keep the damage or residue between returns, so the sequence has a memory.

`scripts/editorial_rhythm_lab.py` reads `action`, `variant` (the features) and `magnitude` on beats: it lists the features changed at each return, flags an identical return or one that changes several features, gives the magnitude pattern (escalating, reversing, mixed) and warns when an action recurs more often than `max_returns` (default 4).

## Call back a motif

Return a recognisable visual or sensory motif (a light, an object, a framing, a gesture, a sound) in a changed context, keeping enough of its first form to recall the earlier moment while changing its relationship, consequence or emotional reading. Test whether the callback is noticed without any explanatory text. A callback that returns in the same context is repetition; one that is explained spends its recognition. A motif seen once and never again was a plant with no payoff. The lab's `motif` and `context` fields flag a return in an unchanged context, a returned motif marked `explained`, and a motif that never comes back. Choose a callback when the motif's meaning should change; choose the embellishment below when the pleasure is in recognising the pattern itself; and use a spoken or written callback only where the phrase survives translation.

A related device is a persistent, meaningful embellishment. Test a decorative or narrative cue against a plain version for both immediate reading and later recall; keep it if it helps memory without distorting what the sequence says.

## Establish a routine, then break it

A routine (a ceremony, a machine cycle, a daily habit, a public performance) has visible roles, repeated actions and a promised result. Make the routine intelligible before disrupting it, so the audience knows what a deviation means.

1. Show the roles and the repeated action clearly enough to predict the next step.
2. Promise a result (the cake will be cut; the shutters will close; the show will start).
3. Introduce a specific desire or physical obstruction the routine cannot contain: a character who wants something else, an object that does not fit, a rule that cannot cope.
4. Keep enough of the repeated form intact for each attempt to continue the routine to reveal a new contradiction.
5. Choose the last beat: the form restores (the routine wins), transforms (it becomes something new) or is exposed (it is shown to be hollow).

The expected roles and result decide which deviations the audience recognises; arbitrary disruption just looks random. The same device works for objects and type as well as people.

## Satire from the subject's own logic

Build satire from the specific subject's observable language, visual forms and operating priorities, and let an object or an action expose the gap between what it says it is for and what it does. Imitate faithfully enough that the audience recognises the target, then extend that same logic: the escalation comes from taking the subject's priorities to their consequence, not from adding unrelated ridicule. Leave a readable consequence. Research the target's actual language, outputs and conduct first (see `premise-causality-and-story-question.md`), keep what is observed apart from what is exaggerated, and do not make factual claims the visual contradiction does not need. Satire is one way to criticise: where the audience might take the imitation at face value, or the target is a private person, prefer a plain juxtaposition of claim and record, or an understated counter-text (`text-dialogue-and-picture-relationships.md`).

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| The repeats drag | nothing changes, or too many returns | `identical-repeat`, `repetition-wearing` |
| The audience cannot predict the next attempt | several features change at once | `several-features-change` |
| No payoff to the repetition | no residue; no final consequence | what persists between returns |
| Callback missed | same context, or too faint | `callback-unchanged`; test with a fresh viewer |
| Callback feels forced | explained in text | `callback-explained` |
| Disruption reads as random | routine not established | whether a viewer could predict the next step |
| Satire feels like sneering | ridicule not drawn from the subject's own logic | which of the subject's priorities is extended |

## Completion checks

- [ ] The repeated action and the feature that changes each time are named.
- [ ] The pattern escalates, reverses or stops on purpose; residue carries between returns.
- [ ] Callbacks change the context, and are noticed without explanation.
- [ ] A routine is established before it is broken, and the last beat restores, transforms or exposes it.
- [ ] Satire extends the subject's own logic and leaves a readable consequence.
