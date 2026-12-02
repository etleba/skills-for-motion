# Story, tone and sound in graphic sequences

> **Load when:** a graphic sequence has to tell something (a cause, a turn, a joke, a shift of tone), relate to sound, or answer to a direction note: staging what the audience knows, ending and returning, drift and contradiction, words against pictures, and driving graphics from audio.

## Contents
- Sound relations
- Audio-driven graphics
- Causal beats and omission
- Knowledge, contradiction and irony
- Repetition, rules and satire
- Words against pictures
- Endings, reveals and adaptation
- Failure signatures
- Completion checks

Time the sequence with the tools in the temporal reference (`scripts/track_timeline.py sweep`, `allocate`, `repeat`); this reference decides what the beats are for.

## Sound relations

Choose the relation between an audible and a visible event deliberately: synchrony (they coincide), anticipation (one prepares the other), counterpoint (they differ productively) or silence. Compare alternatives at the level of the phrase, not the single hit: hitting every beat reads as mechanical unless that is the idea, and rhythm that only exists because of the sound is a visual gap to repair with the sound off.

Separate the timing sources: semantic emphasis, speech rhythm, musical structure and sound effects. Decide which source drives each typographic or graphic event, and use anticipation, coincidence and aftermath on purpose instead of letting every parameter follow loudness. Decide too where each sound belongs: the depicted world, an outside musical or narrative layer, or an intentional absence, then control when it enters, continues and leaves relative to visible events, using the actual source, timbre, space and timing to support or counter the picture. Review with sound on and off; both must pass.

## Audio-driven graphics

When graphics follow audio, build the control signal deliberately, then supply it to the animation as a per-frame series (a track given as `{"series": [...], "fps": 24}` in the scene, or sampled values you key).

- **Envelope.** A windowed root-mean-square envelope needs a stated sample rate, channel treatment (mix or pick), window and hop length, and the timeline origin; the window trades temporal precision against smoothness. RMS is not perceived loudness and not importance, so use it to find where energy changes or to drive a response, not to rank what matters.
- **Onsets.** Detect candidate transient changes from an audio descriptor, then accept or reject each in its semantic and visual context. Keep the signed envelope difference apart from a positive onset-strength estimate; threshold it, keep local peaks and impose a minimum separation suited to the source, so noise or sustained texture does not retrigger one accent.
- **Attack and release.** Shape an audio-driven control with separate attack and release so a sharp sound triggers promptly while the decay stays legible. A one-pole smoother does it: y[n] = y[n-1] + a (x[n] - y[n-1]) with a = 1 - exp(-dt / tau), using tau_attack while the input rises above the output and tau_release while it falls. Add hysteresis (on above a high threshold, off below a lower one) so noise does not make the image chatter. Choose the response bandwidth for the animated property and the real update interval, and compare tracking delay against oversmoothing on the actual cue.

## Causal beats and omission

- **Causal scene.** Build it from a subject's visible goal, a resistance, a consequential choice or turn, and a resulting change of state or value; connect beats by cause or contradiction, and check that the action reveals the belief, tension or relation instead of illustrating an adjective.
- **Omission.** Leave out an intermediate action on purpose and choose the before and after views so the audience can infer the transformation, time jump or consequence. Test the gap for the amount of closure or uncertainty needed, and add a cue only where the omission produces the wrong reading.
- **Interactive beats.** Build a beat around the available action, its visible consequence and what the participant knows when choosing; vary action intensity and observation or rest; and tell a meaningful branch or an expressive choice from a consequence the system promises and never delivers.

## Knowledge, contradiction and irony

- **Audience knows more.** Stage a gap between what the audience knows and what the acting subject recognises: let the viewer notice a consequential clue while the subject carries on, then time the recognition and the response.
- **Unequal knowledge.** Specify the concealed fact, each participant's current belief and what the audience knows. Use an entrance, exit, prop, overheard event or sightline to change one belief while raising the cost of concealment, and place the recognition where the information changes the action.
- **Contradiction.** Place sincere text or a public claim against a visibly contradictory action, control when each is understood, and leave time for the audience to infer the mismatch. Understatement works when the language stays restrained while the pictured consequence grows.
- **Decorative field with a secret.** Build a repeating decorative field with controlled secondary clues that reveal an underlying contradiction across the opening, the progression and the ending; ornament with no function is the failure. Give each clue one beat in each part and keep it below the primary read until the ending, then check with someone who has not seen the piece that they find the contradiction by the end without losing the main read.

## Repetition, rules and satire

- **Changing repeat.** Repeat a recognisable action while changing one consequential feature on each return (effort, disguise, damage, residue, response), so the audience can compare attempts and anticipate the next change. Decide when to escalate, reverse or stop before repetition loses its effect; `track_timeline.py repeat` shows how many dimensions change per step and whether a break follows enough unchanged repeats.
- **Rule that breaks.** Establish an event's visible roles, repeated actions and promised result; then introduce a desire or physical obstruction its rules cannot contain. Keep enough of the repeated form intact that each attempted continuation reveals a new contradiction, and choose whether the last beat restores, transforms or exposes the form.
- **Satire.** Build it from the subject's own observable language, forms and operating priorities, let an object or action expose the mismatch between its stated purpose and its consequence, escalate by extending the same logic instead of adding unrelated ridicule, and leave a readable consequence.
- **Tonal drift.** Change a small set of environmental or sensory cues gradually while another channel keeps its original register; control cue strength, accumulation and ambiguity so the growing discrepancy is noticed at the intended point.
- **A word that changes the scene.** Let a word or phrase change the interpretation through literalisation, reversal, ambiguity or a callback. Stage the information so the audience reads or hears the first meaning before the decisive word or transformed picture supplies the second, and remove explanatory aftermath that blurs the turn.

## Words against pictures

Compare proposed dialogue, captions and narration with the visible action. Remove redundant explanation or choose a deliberately contrasting or complementary role, test the scene with one channel muted or hidden, and revise the text after boards or footage show what the images already say. Design the relation between a spoken line, the speaker's intention and their behaviour (direct, evasive, contradictory, revealing) and vary it across the scene so a plain line lands differently after concealment; distinguish speakers by their cadence and word choice.

## Endings, reveals and adaptation

- **Ending that recreates the start.** For a cycle, end by causally recreating the opening situation (emptying, closing, returning, transferring the active state) while leaving a readable consequence before the next cycle; compare repeated viewings for whether the reset undermines or strengthens the meaning.
- **Open ending.** End on a deliberately unresolved movement, question or changed relationship when continuation is intended, keeping enough orientation for the next scene or interaction to mean something; contrast it with a resolved ending or released attention according to the purpose.
- **Reveal on the real boundary.** Place a reveal across the boundary that conceals it (page turn, viewport edge, cut, slide advance, controlled interaction), look at what the audience can already see before that boundary, and allocate setup and reveal space and time to the format and reading direction.
- **Callback.** Return a motif in a changed context, keeping enough of its form to recall the earlier moment while changing its relationship, consequence or emotional reading; check that it is noticed without explanatory text.
- **New medium.** To adapt a source story, preserve its emotional and causal destination while reconsidering chronology, subplot spacing, action extent and the available visual and sound performance; prototype the new sequence and revise writing and imagery together.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Visuals hit every beat mechanically | literal synchrony | phrase-level alternatives, anticipation, silence |
| Graphics chatter on a steady sound | no hysteresis, one time constant | attack and release with hysteresis |
| Gag or turn not noticed | information given after the decisive moment | restage so the first reading comes first |
| Repetition goes dead | nothing changes, or several things do | change one consequential feature per return |
| Ending resets without meaning | reset not causal | recreate the start through the action |
| Text restates the picture | not compared with the visual action | mute the channel; cut or contrast |

## Completion checks

- [ ] The sound relation for each key moment is chosen and was reviewed with sound on and off.
- [ ] Any audio-driven control states its envelope, window, onset and smoothing settings.
- [ ] Each beat is connected to the next by cause or contradiction, and the information order lets the audience arrive at the turn.
- [ ] Repeats change one thing at a time and endings and reveals sit on the real boundary.
