# Sound Role, Space and Vocal Treatment

Use this reference when deciding where a sound belongs relative to the depicted world, how it enters/leaves across a sequence, how sound carries narrative counterpoint, or how to construct a doubled vocal treatment.

## Classify the sound relationship

For every important sound choose one of three relationships:

- **world/diegetic:** the depicted event or environment plausibly produces it;
- **external:** score, narration or editorial sound is organised outside the depicted world;
- **intentional absence:** a sound that might conventionally occur is withheld for clarity, tension, contrast or subjective point of view.

This classification can change through a sequence. A sound may begin as an unexplained external rhythm and later reveal a visible source, or a world sound may continue across a cut as a bridge. Record the transition rather than forcing one label for the whole track.

## Author source, space and lifecycle

A world sound needs more than synchrony. Define:
- source identity or event family;
- spatial relation to the listener/camera when spatialisation matters;
- material/timbre qualities that support the depicted cause;
- onset/continuation/release behaviour;
- whether occlusion, distance, environment or viewpoint changes its presentation;
- what happens across cuts, hides, off-screen continuation and returns.

The visual source can leave frame while the sound continues. Conversely, a cut to the visible source need not restart a sound already in progress. When a cut omits an intermediate action, choose what the sound does in the gap: stay silent so the audience infers the action from the before and after views, or carry one small cue from the omitted action (its result or its sound) across the gap. Test the cut with the sound off first and ask a viewer what happened in the gap; add the cue only if they infer the wrong thing, and take it out if they infer the right thing without it.

External score/narration can organise a larger phrase than the current shot. Preserve that continuity when the music is intentionally carrying editorial structure rather than local physical events.

## Use counterpoint deliberately

A sensory cue can hold one register while another changes. Examples include calm environmental sound against increasingly unstable imagery, restrained speech against a visibly escalating consequence, or a familiar sonic motif returning after its visual meaning changes.

Make the first relationship legible before the contradiction or callback. Give the audience enough time to infer the mismatch or changed meaning without explanatory aftermath. For a gradual drift, choose a small set of cues (a room tone, a pitch, the spacing of a recurring sound), change each in small steps across the sequence while the held channel stays fixed, and keep the earliest steps below the point where they read as an event, so the discrepancy builds by accumulation. Decide where the audience should first notice, and check with a viewer who has not seen the work by asking them to mark when it first feels wrong: if they notice early, reduce the step size or the number of cues changing at once; if late, add a cue or steepen the later steps.

A satire, joke or dramatic turn works only when the relevant language/event remains truthful to the chosen fiction or subject. Sound should expose the relationship, not invent evidence about a real person or system. Build the sound from the subject's own audible language (its real sounds, phrases and pace, researched rather than invented) and escalate by extending that same logic one step at a time, not by adding unrelated noise or ridicule; end on a consequence the audience can hear and follow. Check each added sound by asking what the subject actually does that it traces to, and remove any that traces to nothing.
## Vocal doubling

Choose the construction by the desired perceptual result.

### Separate unison performance

Use another performance when natural micro-differences in timing, pitch, articulation and timbre are part of the thickness or ensemble impression. Align broad phrase and stress while preserving useful performance variation.

### Delayed copy

Use a duplicate of the same signal only when a synthetic/controlled double is acceptable. Control:
- delay/offset;
- primary and double levels;
- left/right position or other spatial relation;
- any real pitch/timbre processing available in the production chain.

`scripts/vocal_double_builder.py` implements only delay, gain and stereo placement for PCM WAV. It deliberately does not claim pitch shifting, timbre transformation or independent performance.

A delayed identical signal can interfere with itself when channels combine. Check the stereo result and a mono fold-down. If the voice thins, hollows or loses consonant clarity, change delay/level/spatial strategy or use a genuinely different take rather than treating the artefact as unavoidable.

Do not use timing offset alone to describe harmonic dissonance. Pitch relationship requires actual pitch difference.

## Interaction with speech and character

For a doubled spoken performance, decide whether both layers represent one speaker, a chorus/ensemble, a memory/alter ego or separate subjects. That decision changes the acceptable timing spread, spatial separation and visual ownership.

If a character visibly articulates one voice, avoid making an obviously independent second performance appear to come from the same mouth unless the effect is intentional. Use the phrase/stress handoff in `references/speech-voice-and-type-timing.md`.

## Simulation and causal effects

When simulation supplies an impact, fracture release or pyro event, use its event time/state as the physical anchor. Audio then chooses source family, scale, material implication, space and aftermath. Do not use sound design to hide penetration/jitter or claim that the physical simulation is correct.

A fracture may need pre-stress/impact/release/debris/settle sound phases; pyro may need ignition, sustained body and dissipation; a rigid contact may need a short impact plus material response. These are sonic event structures, not replacement physics models.

## Short-form identity and motifs

When sound contributes to a brand signature, identify the smallest relation that carries recognition: a characteristic order, interval, rhythm, transformation sound or reveal relation. In a shortened ident, retain that relationship while removing setup or ornament. Do not uniformly speed a voice or score merely to hit duration.

For recurring narrative motifs, preserve enough sonic identity to recall the earlier event while changing context, spatial relation, instrumentation or consequence as intended. When a recurring cue accompanies a recurring visual unit, develop it by changing one dimension at a time (the spacing between occurrences, their duration or their level) and hold the others fixed, so the audience hears growth rather than a new motif. If the repeat stops sounding like the same cue, you changed more than one dimension or went too far: return to the previous repeat and take a smaller step. Check by playing the first and last occurrence back to back and asking what changed.

Stop when each important sound has a role, source/space/lifecycle where needed, any counterpoint/callback is staged intelligibly, and doubled vocals have an explicit construction plus stereo/mono review condition.