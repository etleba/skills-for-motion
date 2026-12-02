# Waveform, Envelope and Dynamic Cue Analysis

Use this reference when audio data drives motion continuously or supplies candidate event times. This reference owns the signal-analysis mechanics; artistic importance remains a design judgement.

## Preserve the signal contract

Record:
- sample rate;
- channel count and channel-to-analysis interpretation;
- analysis timeline origin;
- window duration/samples;
- hop duration/samples;
- descriptor definition and normalisation;
- any smoothing, threshold, separation and mapping settings.

Do not compare descriptor indices across files as if they share time. Convert every result through its sample rate and hop/origin.

## Windowed RMS

For samples `x_k` in one analysis window of `N` samples:

`RMS = sqrt((1/N) * sum(x_k^2))`

When PCM samples are first normalised to roughly `[-1, 1]`, RMS is a convenient local energy-like amplitude descriptor. It is not perceived loudness, semantic importance or a guarantee of musical salience.

A sliding analysis normally uses a window longer than its hop, so neighbouring rows overlap. Timestamp rows consistently, such as at window start or centre, and record which convention is used.

Short windows localise changes better but fluctuate more. Long windows stabilise amplitude but can smear impacts, consonants and short beats. Choose the scale from the motion response you need, not a universal preset.

## Signed change and positive onset strength

For descriptor values `e[n]`:

`signed_delta[n] = e[n] - e[n-1]`

`onset_strength[n] = max(0, signed_delta[n])`

Keep the signed delta when decreases matter. Use positive onset strength only when increases are the candidate event mechanism.

A high positive delta is still just a candidate transient. It can be noise, repeated texture or an irrelevant component.

## Robust candidate transient selection

1. compute the chosen descriptor and onset-strength sequence;
2. apply a caller-defined threshold in that descriptor's units: run once with the default of 0 (every local peak is kept), then set it above the largest onset strength in a passage where no accent is intended and below the weakest accent you want;
3. keep local maxima rather than every above-threshold row;
4. enforce a minimum temporal separation: no shorter than one accent takes to attack and settle on screen (and at least one frame at the delivery rate), and shorter than the gap between accents you want heard as two events; a sustained texture that retriggers needs a longer separation or a higher threshold (the default of 0 allows any spacing);
5. when candidates within the separation window compete, retain the stronger peak unless the production deliberately needs both;
6. inspect the resulting times against the source and intended event hierarchy; if noise or a sustained texture retriggers, raise the threshold or the separation, and if intended accents are missing, lower the threshold or shorten the separation, then rerun and compare the count and times again.

`scripts/audio_motion_lab.py` and `scripts/audio_envelope_stats.py` implement this bounded detector. Neither identifies semantic beats or words automatically. Only `scripts/audio_motion_lab.py` also lists `tempo_candidates` (`--min-bpm`, `--max-bpm`, `--top-tempo`): each whole BPM in range is scored by how well the onset strength repeats at that period, rounded to whole analysis hops, so neighbouring BPMs often tie, a half tempo (twice the period) can score close to the true one, and the score is not normalised, so it means nothing across files and a noise-only file still returns a list. Use the list only as tempos to tap or listen against; when one holds against the source, give it to `scripts/beat_grid.py` with the beat unit declared, and overlay the grid on the transient times to check it.
## Time-based attack/release following

For a descriptor sampled every `dt` seconds, use a time constant `tau` to derive the per-update coefficient:

`alpha = 1 - exp(-dt / tau)`

Then update:

`y[n] = y[n-1] + alpha * (x[n] - y[n-1])`

Use `tau_attack` when the input is above the current follower and `tau_release` when it is below. A zero time constant means immediate tracking for that direction.

This makes a 100 ms response mean roughly the same thing when the analysis hop changes. A fixed coefficient such as `0.65 per update` does not.

Compare several meaningful events in source and followed signals. Measure lag as the time between a source peak and the matching followed peak. Too-slow attack delays accents (shorten `--attack-ms` until the lag is inside the offset tolerance the cue map allows); too-long release merges separate events (shorten `--release-ms` until the gap between events shows in the followed signal); too-fast values reproduce noise instead of useful phrase motion (lengthen the time constant, or add hysteresis for a binary state). If shortening the attack enough to meet the lag brings the noise back, a follower is the wrong tool for that accent: take the event from the transient list as a discrete cue and keep the follower for the slow property.

## Hysteresis

For a binary or accent state that chatters around one threshold, use two thresholds with `on > off`:

- inactive -> active only when follower >= `on`;
- active -> inactive only when follower <= `off`;
- retain the previous state inside the band.

Hysteresis stabilises state around a boundary. It does not replace continuous smoothing and should not be added when the motion actually needs every small change.

## Mapping to motion

Map the analysed value into a bounded property range after the descriptor/follower is accepted. State the mapping explicitly, for example:

`value = base + gain * follower^gamma`

Clamp only when the production requires a hard property bound. A nonlinear mapping changes contrast between low and high descriptor values; it is an art-direction decision, not signal truth.

Do not use the same mapping for data geometry, type readability, character contacts or other semantically constrained properties without checking those owners' invariants.

## Correlation as a diagnostic

Cross-correlation over candidate lags can reveal a repeated offset between two numeric envelopes. It is useful for finding a plausible alignment to inspect.

It does not prove that two sequences should be synchronised, and periodic material can create several strong lags. Report the lag in actual time as well as samples whenever the sample interval is known. Use it when an offset between the audio and a visual envelope is suspected: run `scripts/audio_motion_lab.py --wav <file> --compare-json <file>` with a `visual_envelope` array sampled at the analysis hop, and set `--max-lag-samples` (default 50, which is 0.5 s either way at the default 10 ms hop) to cover the largest offset you would call a defect, in hops, plus some margin (a `max_lag_samples` key in the JSON overrides the flag). A positive lag means the visual envelope follows the audio. If the best lag sits at the edge of the range, widen the range; if `paired_samples` is small or several lags score alike, treat the result as no finding; confirm any lag by shifting the visual by that amount and watching the accents.

## Practical sequence

1. listen/watch and state the intended response;
2. choose descriptor and time scale;
3. inspect unsmoothed descriptor;
4. select discrete candidates or build a time-based follower;
5. add hysteresis only if boundary chatter exists;
6. map to one meaningful motion property;
7. compare source, descriptor, follower and motion at representative events;
8. test quiet/noisy passages, repeated accents and the final playback path.

Stop when the chosen signal representation explains the intended control, its latency/smoothing trade-off is acceptable, false triggers are bounded, and the mapping preserves the target property's meaning.