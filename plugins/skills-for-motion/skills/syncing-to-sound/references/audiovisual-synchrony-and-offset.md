# Audiovisual Synchrony, Offset and Timing Authority

Use this reference when deciding whether an audible and visible event should coincide, lead, lag or remain independent, or when an apparent sync defect may actually be a timebase/latency problem.

## Start from the relationship, not zero offset

For each important pair, state what the audience should perceive:

- one causal event, such as contact plus impact;
- preparation, where sound or image anticipates the other;
- consequence, where one channel follows the initiating event;
- phrase agreement, where landmarks align without every local beat matching;
- counterpoint, where independent rhythms create the intended tension or flow;
- intentional silence, where absence gives the visible event its force.

Compare at least two plausible timing relationships when the choice is creative rather than mechanically specified. A nearest beat is not automatically the right cue.

## Establish a common clock

Record the authoritative clock and convert all compared events to it. Useful authorities include media sample time, editorial timecode, animation frame time, simulation event time, live transport timecode and wall clock.

For frame `f` at frame rate `r`, continuous presentation time is normally `t = f / r` once the frame-index convention is declared. Do not round audio time to a frame until the delivery representation actually requires it.

For sampled audio, preserve sample rate and timeline origin. A descriptor event at analysis index `i` is not at `i` seconds; it inherits the analysis window/hop and source sample clock.

If two systems use different start offsets, seek positions or clock epochs, resolve those before interpreting the residual as sensory asynchrony.

## Measure authored offset against the intended offset

Let `t_a` be the chosen audio anchor and `t_v` the chosen visual anchor on the same clock. Define:

`observed_offset_ms = 1000 * (t_v - t_a)`

Positive values mean the visual anchor is later than the audio anchor. Record a target offset separately:

`error_ms = observed_offset_ms - target_offset_ms`

This matters because a designed anticipation or aftermath should not be "corrected" to zero. Tune the lead to the action it prepares: a preparation that comes too early reads as a separate event and one that comes too late reads as a reaction, so scale the lead to the weight of the payoff and compare at least two lead values against it before fixing the target offset. A false preparation (a cue that promises an event that does not arrive) or an omitted one (a payoff with no warning) is a design choice: record it as intended in the cue map so the audit does not pull it back, and check with a viewer who has not seen the cut that it reads as surprise or tension, not as a sync error. Physical, pose and gaze preparation belong to `timing-and-easing`.
## Treat tolerances as task properties

Use tolerances to identify cases for review, not as universal perceptual laws. Different events can tolerate different early and late errors. Speech articulation, a hard impact, an ambient texture change and a comic reveal do not have the same acceptable relationship.

When the producer supplies separate early/late bounds, test the residual error against those bounds rather than collapsing them into one symmetric threshold.

`scripts/av_sync_audit.py` performs this authored-event comparison. It does not measure display scanout, audio device delay, Bluetooth buffering or haptic actuator latency.

## Separate authored timing from end-to-end latency

When the target is interactive or live, construct a latency path from measured stages where possible. Typical stages include:

1. source/event capture or input detection;
2. buffering or analysis-window delay;
3. decision/state update;
4. animation scheduling and frame presentation;
5. audio output buffering/device delay;
6. haptic command and actuator response.

Do not subtract a guessed platform constant from authored cues. Measure the delivered path or preserve the uncertainty.

If an analysis window is centred, its reported timestamp and its causal availability time are different questions. A centred window can describe an event accurately only after future samples have arrived.

## Hit-stop and contact holds

When a decisive contact uses a brief visual hold, declare which clocks and channels actually pause. A visual freeze can coexist with a continuing impact tail, ambience or music; alternatively, a deliberately shared stop may suspend several channels. Anchor the contact transient first, then author the hold and resume so repeated frames do not accidentally retrigger the sound or haptic event.

Compare the event with and without the hold. Keep it only when the pause improves force, recognition or responsiveness without breaking speech, music, live transport or another clock that must continue.

## Review tone with and without sound

First play the image/motion without the proposed sound and name the dominant tone and focal events. Then add the sound and ask what changed in emotional balance, scale, pace, materiality and attention.

If sound overwhelms a visually convincing passage, reduce or rephrase the sound before adding more image action. If the image lacks a needed cue that the sound alone cannot reliably carry, strengthen the visual event rather than assuming the mix will rescue it.

## Coupled cases

- **Speech/type:** use `references/speech-voice-and-type-timing.md` for linguistic ownership after the common clock is established.
- **Audio-reactive control:** use `references/waveform-envelope-and-dynamic-cue-analysis.md`; descriptor-window latency belongs in the timing interpretation.
- **Live cueing:** use `references/speech-interaction-and-live-cue-control.md` for reconnect/retrigger authority.
- **Haptics:** use `references/haptics-and-multisensory-feedback.md`; actual actuator latency is separate from an authored haptic timestamp.
- **Editorial reconform:** preserve the exact incoming cut/timebase and remap audio-owned markers to the changed ranges, then rerun sync checks.
- **Loops/reverse:** a matching audiovisual seam also requires compatible causality. Do not reverse a footfall, spoken phrase, fracture or emitted sound simply because the visual frames ping-pong.

Stop timing analysis when the intended relationship is stated, compared events share an authoritative clock, remaining offset is within the project-defined bounds or deliberately accepted, and actual-player uncertainty is either measured or explicitly left for delivery review.