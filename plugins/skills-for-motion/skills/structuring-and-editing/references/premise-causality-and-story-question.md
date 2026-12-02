# Premise, Causality and the Story Question

> **Load when:** a brief has a subject and a feeling but no story yet; a sequence illustrates an adjective instead of showing a change; you are defining what the viewer must follow and why; researching a subject, setting or person to find what can become action; or telling a story from data or an explanation.

## Write the story question as a causal proposition

Theme words ("resilience", "speed") are not a premise. A premise is a causal tension: what condition makes the subject do what, with what consequence. Write it in the form *a subject with this quality, under this pressure, does this, and this follows*, then check that every term can be seen. Then write the viewer's version: the question the sequence makes them ask ("will it reach the switch before the light goes?"), and the smallest amount of information they need before the question makes sense.

A sequence can follow a character, an object, a signal, a mark, a process or a data entity. The roles still apply, lightly:

- **Subject:** what the sequence follows.
- **Want:** the visible direction (acquire, assemble, escape, verify, reach, reveal, resolve).
- **Opposition:** what resists (distance, noise, concealment, conflicting paths, failure, time, darkness).
- **Pivot:** the moment the interpretation or direction changes.
- **Consequence:** what is different at the end.

Treat each beat as a state the viewer could photograph, and the change between states as the gap where the viewer builds the transformation. Nothing here needs melodrama.

## Build a causal scene

A causal scene is built from a visible goal, a resistance, a consequential choice or turn, and a resulting change of state or value. Connect beats by *therefore* or *but*; *and then* is only chronology. Not every sequence runs on cause: a mood piece, a loop or a demonstration can hold attention by rhythm, pattern or information, and its beats then connect by contrast or accumulation. Build the causal chain when the audience must follow why things happen.

1. State the change in one line: from what to what (calm to afraid, closed to open, unknown to verified).
2. Write the goal so it can be seen (reaching, assembling, hiding), not felt.
3. Write the resistance that stops it, then the choice or turn the subject makes against it, and what that costs.
4. List the beats and link each to its cause. A beat that follows from nothing, or leads to nothing and leaves no trace, is a candidate for cutting.
5. Test whether the action reveals the belief, tension or relationship you intended, or only illustrates an adjective. If you can swap the action for another and nothing changes, it is illustration.

`scripts/beat_sheet.py` carries this: each beat's `change`, its `causes` and `link`, its `consequence`, and its kind (opening, setup, escalation, pivot, consequence, recovery, hold, ending). It reports beats with no change, chronology-only links, effects before causes, cycles, dead ends and a missing pivot, and converts the beat edges to frames (`fps`) by rounding each edge once.

### Show an inner state through what can be seen

Prose emotion must become something a camera could record: posture, gaze, gesture, a change of face, contact, interaction with the environment. Then test whether the intended change can be read from the picture alone, with no caption. Choose shot distance, timing and restraint for the beat: the visible choice carries the performance, and may stay ambiguous on purpose. When an action cannot be tried safely, find another reference; when it can, act it out and record it, attending to load, support, resistance, breath and the order of effort, then use what you saw to author the animation and compare. Keep apart what was observed, what was exaggerated by choice and what it means in the fiction.

## Keep a contradiction open while exploring

When a character, brand or situation contains a contradiction (says one thing, does another), explore it before resolving it: set the stated goals beside the observable choices, take another perspective, and note what is left unsaid. Ask for concrete events ("what did they do next?"), not for an explanation or a psychological label, and keep several plausible readings open until the creative direction is chosen. Do not invent motives for a real person or organisation; if the contradiction is the premise, show it and let it stand. When the brief needs one clear message (an instruction, a product explainer), resolve the contradiction early instead and say which reading the piece takes. To check that the readings stayed open, show the rough to two or three people and ask what the character wants; if they all give the same answer, the contradiction has collapsed into one reading.

## Research the subject in its own language

For a title, mascot, identity or story about a real thing, collect what is actually observable: its own words, representative outputs, behaviours, existing imagery and the context audiences meet it in. Choose distinctive ingredients that can become an action or a relationship. Keep observed fact apart from the fictional or expressive interpretation you add.

When there is a large body of text to mine for distinctive words or phrases, extract candidates with field weighting (a title counts for more than body text), a diminishing contribution from repeats, credit for appearing in several documents, and care to keep meaningful compounds whole. Normalise identifiers for matching but keep the original wording for use. Read every candidate in context before accepting it: a high score is a search aid, and a generic repeated word must not crowd out a rare meaningful phrase. Retrieving related material, motion, spatial or narrative vocabulary from an index is the same kind of aid: keep it bounded, inspect the suggestions against the visual action intended, and keep useful relationships between terms rather than turning matches into a finished identity.

## Express the tension as a symbol and a visual proposition

Two compact tools turn a premise into design decisions. First, write the visual proposition as what the viewer should understand first, second and last, from what point of view, under what tension; then list what it predicts: the framing, the tempo, the first and last attention events and which scene will be hardest to get right. If it predicts nothing, it is an adjective. Second, where a graphic symbol will carry the story, compress the central tension into one, then derive its transformations and its reveal from that relationship, so the decoration cannot detach from the subject.

## Control information release

Decide what the audience knows at each beat and what is withheld; reveal the prerequisites before the conclusion unless mystery is the mechanism; do not let decorative motion imply a causal link the story does not have. The knowledge table and the checks are in `information-knowledge-and-reveals.md`.

## Stories from data and explanations

- **Aggregates.** Before animating an aggregate conclusion, compare the total with meaningful subgroups. A favourable overall figure can hide a group's decline or a change in the mix of groups. Find the segment definitions, sample sizes and comparable periods, look at within-group results and group weights, and choose one overall trajectory, parallel group trajectories or a qualified conclusion on that basis. Unknown segmentation does not justify saying every group improved; show consistent scales and what is missing.
- **Explanations.** A sequence meant to teach should be tested with the intended learner: ask them to predict, explain, distinguish or perform the concept, use the mistaken relationship or order to revise the cues, pacing, wording or representation, and test again. Segmenting and controls for explanatory animation are in `animatic-editorial-rhythm-and-transitions.md`.

## Test the premise rough

Use the beat sheet and a rough animatic before surface polish. Ask someone who has not seen it to say what changed and why. If you must explain it afterwards, simplify the staging or the premise. Do not polish a premise that only works in a description.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| Good-looking motion, nothing at stake | premise is a theme, not a cause | the one-line causal proposition |
| Viewer can describe the look but not what happened | no state change | each beat's `change` |
| Events feel arbitrary | chronology without causes | `chronology-only` and `no-cause` findings |
| Ending feels unearned | no consequence of the pivot | `pivot-without-consequence` |
| The emotion is told, not shown | adjective illustrated | whether the picture alone reads |
| Real person or brand reads as invented | motives assigned from imagination | what was observed versus added |
| Data story overstates | subgroups or weights hidden | total against segments |

## Completion checks

- [ ] The story question and its causal chain are written in terms that can be seen.
- [ ] Every beat names its change and links to its cause by therefore or but, or is justified.
- [ ] Inner states are shown by observable action and read without captions.
- [ ] Observed subject material is kept apart from invention.
- [ ] A rough animatic communicated the premise to a fresh viewer before polish.
