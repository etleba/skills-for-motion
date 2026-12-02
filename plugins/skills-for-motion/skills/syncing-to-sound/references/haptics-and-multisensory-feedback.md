# Haptics and Multisensory Feedback

Use this reference when haptic output participates in motion, interaction, simulation contact or live cueing.

## Give the haptic cue one communicative job

Classify each cue before choosing a pulse:
- acknowledgement of input;
- confirmation of a completed state change;
- warning or boundary/contact;
- impact/material event;
- directional/continuous guidance when the device actually supports it;
- expressive emphasis that is nonessential to understanding.

Do not make every visual accent vibrate. Repetition that is harmless once can become distracting or fatiguing in a high-frequency interaction. A quiet, peripheral cue for a routine status also needs a rule for when that status becomes important: write the escalation into the cue list (the condition that raises it, and the stronger pattern, second channel or message that carries it) and give the person a way to inspect the status on demand in case they missed it. If an important change would arrive as the same quiet cue, that is the failure. Check by triggering the escalation with the quiet channel disabled and confirming the change still reaches the person.

## Anchor to the real event

Choose the event authority first. For an interactive contact this may be a collision/contact event; for a live show it may be timecode/cue state; for authored motion it may be a timeline marker.

If visual, audio and haptic feedback are meant to read as one event, derive them from the same anchor and record any intentional offsets separately. Measure or estimate device-path latency independently from the authored timestamp.

`simulating-physics` owns whether the contact is physically valid. `syncing-to-sound` owns how the valid event is translated into felt/audible feedback.

## Calibrate on the actual actuator

Nominal amplitude and duration are control inputs, not perceived intensity. Prototype on the target device when the haptic result matters.

Calibrate:
- onset and actuator latency;
- duration/pulse train;
- amplitude/intensity control actually exposed by the platform;
- waveform or primitive family where supported;
- repetition interval and duty cycle;
- grip/contact context when material;
- interaction with concurrent audio and visual feedback.

Use `scripts/haptic_pattern_lint.py` to check declared pulse ranges, actuator-specific overlap, union duty cycle and fallback/control fields. It cannot tell you how a device feels.

## Distinguish overlap from duty cycle

When multiple pulse commands overlap on one actuator, summing durations overstates actual "on" time. Compute the union of active intervals for duty cycle, and separately report peak concurrent commands/overlap spans because they can indicate redundant or conflicting actuation.

Zero-amplitude pulses do not contribute active time. Clip analysis to the declared observation window rather than counting portions outside it.
## User control and alternate channels

Provide a way to reduce/disable haptics when the production context requires it. Preserve essential state/action through another appropriate channel rather than treating vibration as the only confirmation.

The alternate is job-specific:
- a visual state can confirm a touch action;
- a tone can confirm an event when audio is available;
- a textual/status change can preserve essential information;
- audio-only or blind-user contexts may require sound or speech rather than a purely visual substitute.

Do not assume one alternate channel works for every audience/environment.

## Contact, impact and material cues

For rigid-body impact, use the simulation/contact event as an anchor and design the haptic/audio response from impact purpose, scale and material reading. Do not infer force or correctness from a vibration amplitude alone.

For fracture/release, distinguish initial contact from structural release and debris/settle phases. For pyro or other volumetric events, haptics may be inappropriate even when the visual/audio event is strong. Use the channel only if it has a meaningful physical or communicative relationship.

## Pattern construction

`scripts/multisensory_motion_builder.py haptics` can turn explicit cue times and strengths into a portable pulse map. It produces data, not device actuation. Map that data to the target platform only after checking its supported primitive/waveform semantics.

When a pattern contains repeated pulses, review several repetitions at the actual interaction rate. If recognition/confirmation remains after removing pulses, prefer the quieter pattern unless the extra haptics serve another deliberate expressive job.

## Review

Test:
1. visual/audio state without haptics;
2. haptic pattern without relying on visual timing cues where practical;
3. combined event on target hardware;
4. high-frequency/repeated use;
5. disabled/unavailable actuator;
6. delayed or dropped haptic command if live reliability matters.

Stop when the cue purpose, event authority, device assumptions, overlap/duty behaviour, control/fallback and actual-hardware validation requirement are explicit.