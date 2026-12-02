# Drivers, Sound and Reactive Experiments

> **Load when:** motion or light is coupled to something outside the drawing (a sound, a sensor, a device, the weather, an input), a sound is being related to a picture, or a voice is being doubled or processed as an experimental texture.

## Coupling to a real driver

A coupled work has a chain: **driver** (the thing measured) to **conditioning** (smoothing, clamping) to **mapping** (offset, gain, dead zone) to **element** (how the thing responds, with inertia) to **effect** (movement, illumination, and what the audience experiences). Write the chain down, then test where it breaks. `python driver_response.py sweep` does the testing on a stand-in element, so the settings carry to the real one.

1. **Operating range.** `--range 0.1,1.5,8` sweeps the drive amplitude. The report gives the small-signal gain, linearity (R squared of response against drive), the first drive that moves anything (a dead zone shows here), and the drive above which the gain falls below half (saturation). Choose the mapping so the working range sits in the linear part, or choose the saturation on purpose.
2. **The element.** `--omega` and `--zeta` set a second-order response, `x'' + 2 zeta w x' + w^2 x = w^2 u`. The report gives its step overshoot (matches `exp(-pi zeta / sqrt(1 - zeta^2))`) and its settle time. A low `zeta` overshoots and rings; a high one is sluggish. Pick it for the personality the work needs.
3. **Disturbance.** `--snr 20,10` adds noise at those signal-to-noise ratios and spikes of five times the amplitude. Read the share of the response's own variation that noise moves, and the spike amplification. A response that jitters under realistic noise needs smoothing in the chain, a longer response, or hysteresis.
4. **Loss of drive.** `--loss zero|hold|freeze` removes the drive halfway. `zero` should decay to the rest state; `hold` and `freeze` keep the last value, and a stale value looks alive and wrong. Decide the policy: fade to rest, or show that the drive is missing. Report the settle time after loss.
5. **Illumination.** When the response drives brightness (`--illum 0.4`), the rendered frames (`--frames-dir`, `--gif`, `--sheet`) are flash-screened. A response that rings at a few hertz in light can pass the amplitude tests and fail the screen.

Decide what stays **controllable** (gain, offset, smoothing, the rest state: set by the designer and the same every time) and what is **intentionally variable** (variation that comes from the driver and that the audience should be able to read). Hold fixed whatever must not wander: identity, legibility and the timing of the beats that carry meaning.

## Measuring sound as a driver

`python driver_response.py envelope --input a.wav --window-ms 50 --hop-ms 10 --to-fps 24` gives a windowed root-mean-square envelope. The report states the sample rate, the channel interpretation (`--channels mix|left|right`), the window and hop, what a time stamp means (window centre, or start with `--stamp start`) and the timeline origin (`--origin-s`, for a picture that starts at another time). `--to-fps` gives one value per animation frame, centred on the frame time.

RMS is the energy in the window. It is not perceived loudness, and it says nothing about what in the sound matters. A longer window smooths and blurs onsets; a shorter one follows them and chatters. Choose the window from the shortest event to resolve: tens of milliseconds for syllables and percussion, longer for swells.

## Shaping the control: attack, release, hysteresis

A raw envelope into a visual makes it twitch. Shape it:

```
y[t] = y[t-1] + a (x[t] - y[t-1]),   a = 1 - exp(-dt / tau)
tau = attack when x[t] > y[t-1], release otherwise
```

`python driver_response.py shape --input track.json --dt 0.0416667 --attack 0.04 --release 0.25 --onsets 0.4,0.9`. A short attack and a longer release make a sharp sound trigger promptly and decay legibly. Each constant is also a corner frequency, `1 / (2 pi tau)`; one above half the update rate cannot be shown, and the report warns. Compare the **tracking delay** (time from each intended onset to half the response peak) with the cue; a late response trails the sound. Compare the **peak retained**; below about 60 per cent a sharp sound will not read. Add a gate with `--high` and `--low` (low below high): it switches on above `high` and off below `low`, and the report compares toggles per second of the raw and gated signals. Hysteresis that cuts chatter by half or more is working.

## Relating a sound to a picture

Choose the relation, then build it as a version of the phrase. The five are:

- **Synchrony:** sound and picture event within about a frame (42 ms at 24 fps).
- **Anticipation:** the sound leads, preparing the picture or making an off-screen cause felt.
- **Lag:** the sound follows, suggesting weight or distance.
- **Counterpoint:** the sound falls between picture events, at least 40 per cent of the way to the next, and answers rather than hits.
- **Silence:** a picture event with no sound, so the absence is read.

`python driver_response.py relations --visual 0.5,1.0,1.5 --audio-wav a.wav` pairs each picture event with the nearest sound (onsets detected from the file, or `--audio` times), classifies it, and lists the offsets that realise each relation so alternatives can be built and compared in sequence at the phrase level. Hitting every beat is one relation, not the default.

**Where the sound belongs.** Decide for each sound whether it belongs to the depicted world, to an external musical or narrative layer, or is deliberately absent, and control its entry, continuation and departure against what is visible. A sound from the depicted world must not arrive before its visible cause unless an off-screen source is intended: `--kind diegetic` flags a lead. Give it the source, timbre and space of what makes it. An external layer is free to move; its entries and exits want phrase boundaries, not beats.

## Doubling a voice

A doubled voice is built from separate unison performances, or from a delayed copy. `python driver_response.py double --input voice.wav --delay-ms 25 --level-db -3 --pan 0.3 --detune-cents 8 --output double.wav` writes the delayed, levelled, panned and detuned copy mixed with the original. Offset decides the reading:

| Delay | Reads as | Note |
|---|---|---|
| under about 25 ms | one thickened voice | the sum has comb-filter notches at odd multiples of `1 / (2 delay)`; 10 ms puts the first at 50 Hz |
| about 25 to 80 ms | a double-track or a small ensemble | the copies are heard as two but one performer |
| above about 80 ms | separate: an echo, or a second speaker | the copies no longer fuse |

These ranges are a guide for speech-like material, not a measurement of your sound. Pitch or timbre differences (detune in cents), level, and pan (the spatial relation) move the reading. Detuning smears the comb. The report gives the notch frequencies, the correlation between the copies and a clipping check. Listen to the result before committing.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| Visual twitches with the audio | raw envelope, no shaping | attack and release, hysteresis gate |
| Visual trails the hit | attack too slow | shorten the attack; check the delay |
| Sharp sound barely shows | oversmoothed | shorten attack; check peak retained |
| Response saturates in loud passages | mapping gain too high | rescale; clamp on purpose |
| Light flickers with the driver | brightness coupled to a ringing response | raise `zeta`, lower `--illum`, screen |
| Display keeps an old value after the source dies | hold or freeze policy | decay to rest or show the loss |
| A sound arrives before its cause | diegetic sound led | move it, or make it an off-screen source |
| Doubled voice sounds hollow | short equal-level delay, comb filtering | detune, change level, lengthen the delay |

## Completion checks

- [ ] The chain from driver to effect is written down.
- [ ] Range, disturbance and loss of drive were tested, and the policy for loss is chosen.
- [ ] Anything driving light passed the flash screen.
- [ ] Window, hop, stamp, origin and channel handling of any envelope are recorded.
- [ ] The relation between each sound and its picture is chosen from the five and heard.
