# Driving Parameters from Data, Signals and Input

> **Load when:** a procedural system's parameters come from data, an audio track, an environmental sensor, user input, a state machine, a clock or a live cue list, or when procedural signals steer a generated sequence.

Contents: the driver contract; data; audio and vibration; environment and live input; clocks and state; steering generated motion; failure signatures; completion checks.

## The driver contract

Every external driver needs the same six answers before it touches a parameter:

1. **Source and unit.** What the value is, its unit, its sampling rate or update event, and its time origin on the motion timeline.
2. **Mapping.** The function from driver to parameter, with input range, output range and what happens outside them (clamp, compress, wrap). Write it down; a mapping chosen by feel cannot be checked later.
3. **Smoothing.** How fast the parameter may follow: an attack time for rises, a release time for falls, and a deadband or hysteresis so noise near a threshold does not make the image chatter.
4. **Missing and stale.** What the parameter does when the driver is absent, late, unknown or frozen. It must look different from a real zero.
5. **Exact reading.** Whether the viewer needs the actual value; if so, show it as text or a mark beside the expressive mapping.
6. **Ownership.** One owner sets the parameter at any moment. Two drivers writing the same property (an animation and a data update) produce flicker or lost updates.

## Data as the driver

Choose the visual channel from the question being asked, then let procedure animate it: common-baseline position or length for magnitude, an explicit whole for shares, order and time for sequence, colour or shape for categories and states, edges for defined relations. Expressive mappings (density, terrain, growth, weather, light) carry mood, not quantities; keep the exact reading available whenever a decision depends on it. Test combined encodings by reading each one alone.

Rules for data-bound procedures:

- **Interpolate in the data's own domain** and land exactly on the final value. Animate counts as whole steps, percentages within 0 to 100, dates along the calendar; never let a tween pass through impossible values, and handle a discontinuity (a category change, unknown data) as a cut or a staged change.
- **Missing is not zero.** Empty, unavailable, partial, stale, extreme and redacted states each get their own treatment; keep the last good output with its age when a refresh fails rather than inventing a current value.
- **Look at the event pattern at more than one window** before turning its rhythm into motion: recurrence, long holds, bursts and who participates. A seasonal process seen through a short window looks dead.
- **Check subgroups before animating an aggregate.** A rising total can hide a falling group or a shift in group sizes; compare within-group results and weights with the same scales, and choose one trajectory, parallel trajectories or a qualified conclusion accordingly.
- **Compact forms each keep their honesty rule** when a procedure generates them: a short time-series keeps its extremes and gaps and labels its interval; a state matrix keeps row and column identity when the visible subset changes; a staged process shows real transition conditions, not equal segments by default; a delta names its baseline, sign, unit and whether it is absolute or relative; a part-to-whole field states its denominator and treatment of small and missing parts; a threshold band stays distinct from targets and estimates; event marks keep "no event" apart from "not observed"; a calendar field keeps explicit day and week positions and missing dates; a distribution shows its spread, not just its mean; an uncertainty band says what kind of interval it is and keeps its apparent certainty when animated; a state-over-time trace keeps interval lengths proportional and brief interruptions visible; a rolling ratio states its window (time or count) and its denominator.
- **Numbers that change in place** use tabular figures with a reserved measure and aligned signs and decimals, so neighbours do not jump.

## Audio and vibration as the driver

Decide first which timing source drives each event: semantic emphasis, speech rhythm, musical structure or sound effects. Loudness is one source among several, and making everything follow it erases anticipation and aftermath.

When a track should drive a parameter, run `scripts/procedural_motion_builder.py drive --wav track.wav --fps 30 --output track.json` with:

- `--window` and `--hop` (seconds) for the RMS envelope: a longer window smooths and delays, a shorter one follows transients and jitters. `--origin` places the first sample on the motion timeline. `--channel mix` or a channel index states which channel was read.
- `--threshold` and `--min-gap` for onset candidates: a positive rise in the envelope that is a local peak and at least `--min-gap` seconds after the previous one, so sustained textures do not retrigger an accent.
- `--attack`, `--release` and `--gate open:close` for the shaped parameter: a fast attack lets a hit register promptly, a slower release keeps the decay legible, and the gate's two levels stop noise near one threshold from chattering.
- `--map low:high` for the output range.

The report lists onsets in seconds and a track sampled at `--fps`. RMS is signal energy, not perceived loudness, musical importance or meaning: choose which onsets become accents by watching and listening, and compare tracking delay against oversmoothing for the property being driven (a flash can take a 10 ms attack, a camera move cannot). When a sound and a visual pattern share a cause (a vibration that shapes both ornament and letters), drive both from that one authored oscillator or envelope rather than deriving one from the other's output.

## Environment and live input

- For a work coupled to a physical driver (wind, light, a sensor, a crowd), measure its real operating range, test disturbances and the loss of drive, and decide what stays controllable and what may vary. A rule tuned to a calm afternoon fails in a gust.
- For interactive actions, describe startup, active and recovery windows in fixed simulation steps or a stated frame rate so timing means the same at 60 and 120 Hz, and align the visible tell, the hit or contact region and the feedback with that state.
- When behaviour has states (idle, engaged, cancelled, complete), let an explicit state machine own the visual values and side effects, with guarded transitions, cancellation and re-entry. Independent animations that each guess the state will disagree.
- For live shows and installations, treat cues as states with guards and priorities on an authoritative clock or timecode with a stated tolerance; decide what an early, late or double trigger does (idempotent where possible), give the operator visible feedback, a manual override and a safe reset, and rehearse normal and failure paths on the real playback hardware while measuring latency and jitter.

## Clocks and state

An animation timeline counts elapsed frames since it began; it pauses in a background tab, restarts on reload and replays from caches. Anything that claims absolute time (a clock, an age, a countdown, "live" freshness) must come from an authoritative time source on resume or update, not from accumulated frames. When the host cannot run a live clock, show the stated timestamp.

## Steering generated motion

When procedural signals condition a learned generator over a long sequence (trajectories, depth, camera paths, masks), separate what must stay fixed (support, identity, layout anchors), what is meant to move and how the camera moves, and give each its own control window. Inspect early, middle and late checkpoints; measure drift only on the regions meant to stay stable, so the metric does not reward frozen motion; and recover with re-anchoring keys, tighter trajectory or depth constraints, composited stable support or shorter generated segments.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Motion twitches with the music | envelope window too short, no release, no gate | lengthen `--window`, raise `--release`, set `--gate` |
| Accents land late | long window or slow attack; wrong `--origin` | shorten the window, lower `--attack`, check the time origin |
| Every beat retriggers the same accent | no minimum separation | raise `--min-gap`, choose accents by ear |
| A chart animates through impossible values | interpolation outside the data domain | interpolate in the domain; stage discontinuities |
| Missing data reads as zero | no distinct missing state | design and render the missing and stale states |
| Values flicker during an update | two owners write one property | give the property one owner |
| An age label drifts after tab switching | time from animation frames | read the authoritative clock on resume |

## Completion checks

- [ ] Each driver has source, unit, origin, mapping, smoothing, missing behaviour, exact-reading decision and one owner.
- [ ] Audio-driven tracks came from `drive` with stated window, hop, onset and gate settings, and accents were chosen by eye and ear.
- [ ] Data-driven forms keep their honesty rule through every animated state.
- [ ] Interactive and live control is described as states on a stated clock, with failure paths rehearsed.
