# Dialogue, Lip Sync and Performance Capture

> **Load when:** dialogue, facial acting, voice-driven gesture, body or facial capture, capture cleanup, or performance retargeting materially determines the acting.

## Build the acting before the mouth shapes

Start with the phrase's intention, not a phoneme list. Mark what the speaker is trying to do, where the thought changes, which words carry stress, where breath or hesitation matters, and what the face and body are doing before, during and after the line. A mouth that matches sounds but ignores intention is synchronised, not performed.

Work at nested time scales:

- **phrase:** objective, emotional turn, breath, head/body attitude and major gaze change;
- **stress group:** the words or syllables that deserve a visible accent, resistance or release;
- **syllable:** jaw opening, lip energy and local rhythmic change;
- **phoneme/viseme:** closures, contacts and shape distinctions that must actually read.

Do not give every level equal amplitude. Broad head, eye and body choices usually span several phonemes. Lip detail sits inside that larger performance.

## Block coarticulation deliberately

For each important speech span, identify a neutral or carried-in facial state, the next required articulation target and the carried-out state. Then decide which features move early, which arrive on the acoustic event and which release late. Adjacent sounds share transitions, so there should rarely be a complete reset between phonemes.

Use the following blocking order:

1. Place phrase and thought beats against the final audio.
2. Mark closures and high-information contacts such as bilabial closure, teeth/lip contact and strong jaw-open vowels.
3. Block jaw rhythm across syllables before polishing lips.
4. Blend lip shapes through neighbouring sounds, protecting only the distinctions necessary for recognition.
5. Add cheek, brow, eye, head and gesture changes at the broader phrase/stress scale.
6. Review the line at speed, then remove mouth changes that chatter without improving articulation or acting.
## Preserve closures without mechanical phoneme matching

A readable closure is a performance event, not a command to freeze the whole face. Protect the contact itself, then let the surrounding jaw, cheek, head and gesture continue when the acting demands it. For fast speech, fewer well-timed distinctions can read better than a literal shape for every detected sound.

When timing is uncertain, compare the visual articulation against both the waveform and the heard phrase. Keep authored visual lead or lag separate from playback latency. Frame quantisation can collapse a very short cue, so inspect the actual exposed frames rather than assuming timestamp precision survives delivery.

For localisation, rebuild phrase and stress timing from the actual translated recording. Do not stretch the original mouth track to fit a new language. Different phrase lengths, consonant clusters, stress positions and pauses can change the acting as well as the lip sync.

## Use audio as evidence, not as the performance controller

Audio analysis can locate energy changes, transients and candidate accents, but it does not decide which movement should occur. A transient can motivate an eye, head, hand or body accent only when that relation supports the scene. Sustained energy may require no visible response at all.

If a doubled or layered voice is part of the performance, decide whether the image should read as one thickened voice, an ensemble or separate speakers. Offset, pitch/timbre difference, level and spatial position change that reading. Do not duplicate a facial track simply because the audio was doubled.

## Calibrate capture before judging it

Before cleanup or retargeting, establish:

- source and target frame rates and time origins;
- body/face coordinate systems, units and handedness;
- source skeleton or facial control definitions;
- target rest pose, proportions and control spaces;
- body, face and audio latency or offset;
- which contacts, gaze targets and performance beats must survive.

A capture stream that looks noisy may actually be mis-scaled, mis-timed or mapped to the wrong control space. Correct the representation error before filtering the performance.
## Clean capture by channel and event

Do not apply one smoothing strength to the whole performance. Classify channels by what they mean in the take:

- **authoritative capture:** preserve timing and asymmetry unless there is a demonstrable tracking artefact;
- **noise-prone capture:** smooth between protected events, then inspect the transition into and out of the corrected span;
- **contact-critical channels:** preserve or solve the contact first, then clean residual movement around it;
- **keyframe takeover:** replace a bounded interval when the captured signal cannot express the intended pose or accent;
- **derived secondary channels:** regenerate from the cleaned driver when that produces a more coherent causal response.

Protect authored events with explicit time windows. A blink, consonant closure, hand impact or nervous micro-gesture can look like a spike to a generic filter. The useful question is whether the excursion is signal or noise in the performance.

After cleanup, compare source and cleaned takes at speed. Check event timing, asymmetry, amplitude, contact stability and the blend at correction boundaries. If the cleaned take feels less specific, restore the responsible channel or shorten the corrected interval.

## Retarget around relationships, not copied coordinates

When proportions or control spaces change, preserve performance relationships in priority order: planted contacts, root/centre-of-mass support, gaze target, major pose silhouette, hand/prop relation, then local joint orientation. Copying source joint angles or local coordinates cannot guarantee those relationships on a differently proportioned target.

For each contact phase, solve the target root and affected limb around the required world-space contact, then restore the readable pose around that solution. Allow local pose change when necessary to keep the hand or foot planted. Recheck weight transfer before and after the contact so the fix does not create a frozen limb on a moving body.

Use `scripts/performance_retarget.py` for deterministic contact-preserving chain retargeting when its explicit skeleton model fits the task. It is a geometric solver, not an acting decision.

## Conform performance to the final edit

Final dialogue timing belongs to the final audio and editorial cut. When either changes, remap phrase beats, contact events, reactions and performance holds rather than shifting every key by one global offset. Preserve handles where a cut may move again, and verify the first and last visible performance states after reconform.

Generated, reconstructed or interpolated performance must be judged by the same standard. A plausible frame is not enough: compare identity, articulation, gaze, contact, timing and intentional asymmetry through the actual temporal span.
## Failure signatures and recovery

- **Mouth chatter:** too many isolated phoneme targets. Return to phrase, jaw and closure structure, then remove low-value shape changes.
- **Correct sync, weak acting:** audio timing is present but intention, gaze or body phrasing is absent. Reblock the phrase at the performance level before refining lips.
- **Rubbery retarget:** local rotations were copied while contacts and weight transfer drifted. Re-solve root/contact relationships, then rebuild pose clarity.
- **Dead cleaned capture:** smoothing removed accents or asymmetry. Restore protected events and use shorter, channel-specific cleanup spans.
- **Pop at cleanup boundary:** corrected and captured motion disagree in position or velocity. Extend the blend or move the correction boundary to a less sensitive phase.
- **Good solo face, poor shot:** facial detail exceeds the shot's useful scale or competes with body action. Reallocate the performance to the channels the framing can carry.
- **Drift after a recut:** cues were moved without re-establishing phrase/contact ownership. Reconform from the exact final edit and recheck boundary frames.

## Deterministic aids

- `scripts/dialogue_cue_lint.py` rejects a cue that ends before it starts, flags a non-zero cue that collapses to one frame at the declared fps, and flags overlapping cues on the same speaker and channel, all after applying each cue's visual offset. It sorts cues by visual start first, so it does not report cues entered out of order. It does not create lip sync.
- `scripts/dialogue_performance_builder.py` converts authored cues (start, end, attack, release, strength, priority, blend or additive mode and a value per control) into overlapping performance-control envelopes for blocking. It does not read the optional `kind` label, so phrase, stress and articulation differ only by the timing, strength and priority you give them.
- `scripts/capture_cleanup.py` performs channel- and event-sensitive cleanup with protected windows and optional keyframe overrides.
- `scripts/performance_retarget.py` retargets declared kinematic chains while preserving marked contacts where the model is applicable.
- `scripts/contact_phase_audit.py` measures planar drift inside the contact stretches it finds from point height (it takes no declared windows), after capture cleanup or retargeting.

## Completion checks

- [ ] Phrase intention, stresses and thought changes are explicit before phoneme polish.
- [ ] Jaw, lips, face, eyes, head and gesture operate at appropriate nested time scales.
- [ ] Important closures read without a reset on every phoneme.
- [ ] Capture coordinate, scale, timebase and latency assumptions are explicit.
- [ ] Cleanup protects intentional events and has been compared against the source take at speed.
- [ ] Retargeted contacts, gaze, weight transfer and silhouette survive changed proportions/control spaces.
- [ ] Final performance is conformed to the final audio/edit and reviewed both with and without sound.