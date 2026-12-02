# Speech, Voice and Type Timing

Use this reference when speech, narration, dialogue or linguistic structure drives motion, especially kinetic typography, limited facial animation or instructional sequencing.

## Keep four timing sources separate

Before authoring type or performance cues, distinguish:

1. **semantic emphasis:** what the phrase means and which word/relation must carry it;
2. **speech rhythm:** phrase onset, stress, pauses, closures, breath and actual vocal timing;
3. **musical structure:** beat, bar, phrase and score accent;
4. **sound effects:** events that may anticipate, coincide with or follow the language.

Choose the timing source for each visible event. Do not snap a semantically important word to a beat if the move changes the spoken emphasis or reading order.

## Choose the linguistic unit from the job

Use the largest unit that preserves the intended relation, then subdivide only when useful:
- phrase/block for meaning and reading continuity;
- word for lexical emphasis or contrast;
- syllable for performed rhythm;
- phonetic/articulatory landmarks for lip or mouth closure support;
- character/glyph only when the letterform action itself matters.

A continuous phrase may need only a few anchors even when the transcript contains many words. Dense word-by-word or phoneme-by-phoneme keying can destroy the performance.

## Speech-driven kinetic type

Start with real shaped text and the intended language. Preserve script joining, clusters, line breaks and semantic content while choosing what moves.

For each phrase:
1. mark the reading baseline with no motion;
2. identify the semantic stress and spoken stress;
3. choose entry, accent, hold and exit relationships;
4. decide whether the phrase is meant to be read in full, glanced at for its key word, or taken as texture, and check it against that: a phrase meant to be read needs its whole text legible, with no competing entry or exit, for as long as the viewer needs to read it (reading time depends on the language and script; `animating-text` owns the durations); if it can only be recognised, lengthen the hold, remove the competing event, or demote it to a glance word and carry the content in captions;
5. test sound-on and muted playback at the device size and playback speed it will be delivered at, with the entry and exit curves as designed, and at the shortest and longest duration the edit may impose, since a phrase that reads at one duration can drop to a glance at another.

Use `scripts/multisensory_motion_builder.py speech-cues` when word timing already exists and a simple enter/accent/hold/exit cue map is useful. It does not understand syntax or decide which words deserve emphasis.
## Localisation and translated speech

Treat translated copy as new shaped language, not as a string with the old timings. Recompose the phrase, then independently retime reading, spoken emphasis and any musical relationship. Test each translation in the actual layout and against its own recorded speech: longer text may overflow its container or stay on screen past its exit, shorter text leaves the hold too long, and numerals, names, units, punctuation or a right-to-left reading path can change where the eye reaches the stressed word. If the stressed word is reached before or after it is spoken, recompose the line breaks and retime the reading from the translated speech rather than squeezing the old timings.

Keep captions/transcripts available when expressive type cannot reliably carry the dialogue or sound information. Picture text, title type and captions are separate reading tasks and may need different placement/timing.

## Character dialogue handoff

Audio owns the phrase/stress anchors and intended audiovisual relation. Character owns the actual facial/body performance.

Give Character a small set of meaningful anchors: phrase intent, stressed syllables/words, required closures, breaths, interruption points and any deliberate lead/lag. Character then builds coarticulation across jaw, lips, cheeks, eyes, head and gesture.

Review the result sound-on for speech relationship and sound-off for performance readability. Do not treat a mouth-shape match as proof that the line is acted well. Keep these audio anchors authoritative through any capture cleanup or smoothing: stressed syllables, required closures, breaths and deliberate lead or lag must survive it. After cleanup, play the cleaned movement against the audio at speed, including into and out of each corrected stretch, and compare it with the uncleaned source; a closure or stress that has moved goes back to a key at its anchor rather than through another smoothing pass. The cleanup itself, and which captured channels stay authoritative, belong to the Character Skill.

For limited animation, allocate new drawings or substitutions where speech/performance changes. Hold other parts when that supports the scene, but keep mouth/face/body registration and exposure intentional. Check holds and swaps by stepping through the lines frame by frame against the speech: a substituted drawing or held part must stay in register with the parts around it (no jump in position or size on the swap), and the changes must still land on the stressed syllables and closures. If a swap pops or a hold hides a stress, change the exposure or add a drawing at that point; exposure sheets and registration checks belong to the Frame-by-Frame Skill.

## Dialogue and narration versus picture

Compare spoken lines, captions and narration with the visible action. Remove redundant explanation when the image already communicates the point, or deliberately use complement/contradiction when that is the narrative relationship. When the work adapts a source from another medium (prose, stage, comic), decide beat by beat which channel now carries what the source carried: keep the emotional and causal destination, let speech and sound take what the picture cannot show in the time available, and prototype a rough sequence with scratch audio before polishing, revising script and picture together where the new medium changes what can be understood. Chronology and subplot spacing belong to `structuring-and-editing`.

A spoken line can be direct, evasive, contradictory or revealing relative to the speaker's action. Plan that relationship across the scene rather than line by line: mark where each speaker's lines are direct, evasive or contradictory so that a plain line after concealment lands differently from the same line earlier, and give each speaker a cadence of their own (usual phrase length, pause and stress pattern) in the timing, so the speaker is recognisable from rhythm alone. Check by playing the dialogue with the picture hidden and naming the speaker and the stance of each line; word choice belongs to the script. Time the audience's access to each piece of information so the relationship is perceivable rather than explained afterwards. When a scene turns on unequal knowledge, write down the concealed fact and what each participant and the audience believe at each line; sound often carries the change (an overheard line, an off-screen noise, a prop's sound, an entrance heard before it is seen), so decide which sound changes whose belief and place the recognition on the line or sound where that change alters the action. Check by listing the beliefs at the recognition point and confirming the audience can derive each from what they have seen and heard; staging the entrance or sightline itself belongs to `structuring-and-editing`.

For wordplay, ambiguity, literalisation or reversal, stage the first readable/hearable meaning before the decisive word, visual transformation or callback supplies the second. Preserve enough pause or hold for the reinterpretation to land, then remove explanatory aftermath that merely repeats the joke or turn. Prototype the timing before committing to capture or final animation: lay a scratch read of the line against a rough animatic or previs with the intended holds, and judge whether the second meaning lands on the decisive word or visual change, not before it (which gives the joke away) or after it (which explains it). Choose practical action for the reveal only if it can be repeated to the needed frame on the day; if that cannot be guaranteed, build the reveal digitally so its timing can still move to the spoken word.

For instructional motion, align narration with the exact state or process step it explains. Segment the sequence at meaningful learner-controlled boundaries and provide replay plus a coherent static/transcript route where appropriate.

Test the intended learning relation rather than only asking whether the animation looks clear. Ask an intended learner to predict, explain, distinguish or perform the concept the sequence is meant to teach; use the mistaken relationship or ordering to revise cue timing, wording, representation or pacing, then inspect comprehension again.

For audio description, identify the visual change and why it matters. Fit description around essential dialogue and sound where possible; use an extended or alternate presentation when the available gaps cannot carry the necessary information.

## Editing and reconform

When the cut changes, preserve phrase ownership and source speech time. A trimmed shot may remove setup before a line, move a reaction or change the available caption/description gap. Re-evaluate the audiovisual relationship after conform rather than shifting all language cues by one constant.

## Review questions

- Does the moving unit match the linguistic relation rather than just the detected boundary?
- Can required text be read in the actual language at speed?
- Does musical alignment preserve spoken stress where it needs to?
- Do captions/transcripts and audio description preserve meaning when channels are unavailable?
- Does character articulation support phrase intention rather than chase every phoneme?
- Does the final edit preserve breath, pause, reaction and readable consequence?

Stop when phrase ownership, reading interval, speech anchors, channel alternatives and handoff to type/character/editorial work are explicit.