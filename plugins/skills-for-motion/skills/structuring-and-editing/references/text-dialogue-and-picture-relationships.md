# Text, Dialogue and Picture

> **Load when:** words (dialogue, captions, narration, titles, a label or a phrase) and pictures share the story: deciding what each channel says, whether a line should agree with, evade or contradict the action, building a joke or a turn on a word, timing speech and type against a reveal, or making sure the story survives with sound off, with captions on, or for someone who cannot see the picture.

## Give each channel its own job

Compare the proposed words with what the pictures already show. Where the picture says it, the words are redundant: remove them, or choose a deliberate contrast or complement. Test by hiding one channel at a time (picture without words, words without picture, sound off), and revise the text after boards or footage show what the images already communicate. This is a diagnostic, not a rule for silence: essential dialogue, an explanation, or an access path may carry information the image cannot, and a mute pass does not prove every fact is visible.

Assign the timing sources before synchronising them: meaning and emphasis, speech rhythm, musical structure, sound effects, picture action. Choose which governs each event, and use anticipation, coincidence and aftermath on purpose; making every parameter follow loudness, or every word land on a beat, is mechanical.

## Line, intention and behaviour

A spoken line has a relationship to what the speaker means and does: **direct** (says it plainly), **evasive** (circles it), **contradicted** (says one thing and acts another) or **revealing** (gives away more than meant). Choose the relationship for each line and vary it across the scene, so that a plainly stated line lands differently after a stretch of concealment. Tell speakers apart by their cadence, word choice and what they avoid; check by hiding speaker names and seeing whether the voices are still distinct. A numeric score of divergence is a way to label your own comparison, not a quality measure, and a direct line does not have to wait for a climax.

## Counter-text and understatement

Place sincere text or a public claim against a visibly contradictory action and control when each is understood, leaving the audience time to infer the mismatch. Do not explain the contradiction in a caption. When the language stays restrained while the pictured consequence grows, the understatement is the joke or the dread. For a factual display the text must remain true; the counterpoint is for fiction and satire, and a performed claim must not be mistaken for the sequence's own claim. Where missing the irony would cost the audience something (public information, viewers reading in a second language), let the action carry the contradiction without counter-text, or state it plainly. Test with someone who has not seen the script: they should name the mismatch before any later beat explains it.

## Turn on a word

Make a word or phrase change how the scene is read, by taking it literally, reversing it, using its ambiguity, or calling it back. Stage the information so the audience can read or hear the first meaning before the decisive word or the transformed picture supplies the second, and remove any explanation after it that would stop the turn registering. Language matters: the pivot need not be the last word of a sentence in every language, and translated versions may need a different order or a different joke. Choose by what the audience already holds: taking it literally needs a familiar phrase, a reversal needs the first meaning firmly set up, ambiguity needs both readings plausible in the picture, and a callback needs the earlier use to have registered. When none is secure, turn the scene with a picture instead of a word.

Use `scripts/reading_time_check.py` to check the timing. For each reveal give the `boundary` (the moment the second meaning arrives), the `setup` item (the first reading), the `turn` item, a `min_hold_after_ms` and any `explanation` items. The tool compares the setup's stable legibility before the boundary with its reading need, reports a turn visible too early or held too briefly, and an explanation that shows before the turn registers. The rate is yours: give `rates.words_per_minute` or `characters_per_second` for this audience, language and type size, or an explicit `needs_ms`; the tool supplies no universal rate, and a short margin is a candidate for review with real viewers, not a verdict. Items marked `required` fail when too brief; others warn.

## Type as part of the story

When on-screen text carries part of the story, decide what each unit must do (full reading, a glance, recognition, texture) before choosing its animation, and test whole units across durations and interpolations, with sound off and on realistic devices. Select the dominant relationship in a phrase (cause, contrast, sequence, emphasis) and let the type behaviour express that one; animating every word literally buries it. Start from the largest unit that suits the syntax (block, phrase, word) and add smaller articulation only where it helps without breaking reading. Plan when a word becomes identifiable, how it transforms and where attention recovers; delayed recognition and bounded illegibility need a known recovery point and enough supporting information. For translated copy, recompose the phrase and retime its reading and speech emphasis for the target language, with line breaks and containers suited to its script and direction, and test expansion, contraction, numerals, names and punctuation in context. The animating-text specialist owns glyph and word construction.

## Captions, description and alternatives

The story must have an equivalent path for people who cannot use one channel.

- **Captions or a transcript** must remain faithful and available when expressive type cannot carry dialogue and sound information reliably. Treat the picture, the captions and the titles as separate reading tasks, and do not let a joke turn on a word that captions expose early or never show.
- **Description of the picture:** make the visual action and state available in audio description or a text equivalent that says what changes and why it matters. Fit spoken description around essential dialogue and sound, or use an extended or alternative presentation when the gaps are too short.
- **Text alternatives** for images and animation should give the essential subject, action and result, or the destination when the image is a link or control; put longer explanation next to it when it cannot fit.
- **Mismatch scenarios:** write concrete scenarios for permanent, temporary and situational mismatches between a person and the viewing context (deaf, blind, a noisy train, a muted office, a small phone in sunlight), prototype the alternative each needs and test it under the real conditions.

## Voices and mouths

A doubled vocal event (an unsettling or expressive pairing) is made from separate unison takes or a delayed copy: choose the offset, the pitch or timbre difference, the relative level and the spatial relation, and check whether it reads as one thickened voice, an ensemble or distinct speakers. A copy of the identical signal delayed slightly produces comb-filtering, not richness, and a timing offset alone is not dissonance; check mono and intelligibility. The audio specialist owns the construction.

For speech on a face, build articulation around phrase intention, syllabic stress and coarticulation, not a different mouth shape for every detected sound; integrate jaw, lips, cheeks, eyes, head and gesture, keep closures and a readable articulation, and do not let sound matching consume the acting. Check both with sound and silent: they expose different failures.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| Words repeat what the picture shows | no division of labour | each channel hidden in turn |
| Line lands flat | same relation to behaviour throughout | the line relation per line |
| The joke is spoilt | explanation or a caption shows first | `explanation-early`; caption timing |
| The turn passes unnoticed | held too briefly | `turn-too-brief` |
| Setup not read | text on screen for too short a time | `setup-unread` |
| Story fails with sound off | essential information only in sound | the equivalent path |
| Translation loses the turn | pivot tied to English word order | the translated version tested alone |
| Voice sounds hollow or phasey | identical signal delayed | mono check; take separation |

## Completion checks

- [ ] Each channel's job is stated; redundancy was removed or made deliberate.
- [ ] Each line's relation to intention and behaviour is chosen and varied.
- [ ] Setup is read before the turn; the turn registers; explanation follows it.
- [ ] Reading need used the audience's own rate and was checked with viewers.
- [ ] Captions, picture description and text alternatives carry the story for each mismatch scenario.
- [ ] Translated and silent versions were tested on their own.
