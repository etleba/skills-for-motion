# Tone, Emotion and Defining Tension

> **Load when:** a sequence has to feel a certain way and the feeling must come from timing, framing, contrast and consequence rather than palette and music alone: setting a tone, shaping tension and release, making quiet moments count, letting an unease grow gradually, or checking that sound, picture and performance agree.

## Turn the tone into relationships

An adjective is not a tone. Translate it into temporal, spatial and material relationships: restrained or impulsive timing, close or distant framing, soft or brittle response, stable or unstable rhythm. Then name the **defining tension** that can generate variation: control against chaos, intimacy against distance, fragility against force, warmth against threat. A tension can be turned to produce different moments without changing the identity of the piece; an adjective cannot.

Do not rely on colour or music to carry the emotion while the picture stays neutral. Each discipline (performance, camera, type, light, sound, material, edit) should interpret the same relationship in its own terms. Contradiction between them can create irony or unease when chosen; accidental mismatch just weakens the tone.

## Build contrast over time

Emotion lives in change: calm before rupture, hesitation before commitment, accumulation before release. Reserve the strongest exaggeration for meaningful shifts. Stillness and empty space are active tools: reserve regions of the frame, and intervals of time, for isolation, reading rests, entries, direction or the absence that makes the next thing loud, and do not fill them before they can serve a beat.

### Make strong events regain contrast

Novelty suppresses emotion when everything is novel. Reduce graphical accents during a performance and insert lower-density intervals, so strong events regain contrast. `scripts/animatic_timing.py` reads an authored `intensity` for each shot (0 to 1) and reports long runs at or above `dense_intensity` with no lower interval (`dense_run_s`) and each peak's contrast against the stretch before it (`min_contrast`, `contrast_window_s`). `scripts/editorial_rhythm_lab.py` reads `tension` for each beat and flags a sequence in which almost every beat is within a tenth of the peak (`plateau_fraction`), and one in which tension never drops after its peak. Start from the defaults (`dense_intensity` 0.7, `dense_run_s` 6, `min_contrast` 0.25 over `contrast_window_s` 3, `plateau_fraction` 0.6); shorten `dense_run_s` for a short piece, where six seconds is a large share of the whole, and lengthen the window for a slow piece whose peaks are prepared over longer stretches. Where the accents cannot be cut (a brand system requires them), regain contrast in another channel instead: drop the sound to room tone, desaturate, or hold the camera still before the event, so the event is the one thing that changes. Both are authored numbers, so they measure your plan, not the viewer: the check that matters is watching.

When a presentation is crowded, separate the complexity the content needs from complexity the presentation adds, and reduce the second without removing structure: regroup, reorder or remove competing signals, then test comprehension, not appearance.

## Let unease grow: tonal drift

A drift changes a small set of environmental or sensory cues gradually (light, sound, texture, motion) while another channel keeps its original register: a cheerful voice, a calm official surface, a normal routine. The discrepancy grows until the audience notices it at the intended moment. An abrupt change of register (a cut, a sound drop) is the alternative when the moment should land as a break rather than a dawning realisation; choose the drift when the audience should later wonder when it started.

1. Choose the cues that will drift and the channel that will not.
2. Control the cue strength per beat so the step between beats is small; an abrupt change reads as a break, not a drift.
3. Decide where the discrepancy should first be noticed and compare with where it actually crosses the notice threshold; keep some ambiguity so the audience can doubt what they saw.
4. Keep the held channel truly steady; a drifting surface wins the audience's attention only if the surface holds.

`editorial_rhythm_lab.py` reads `drift: {"cue": 0..1, "register": 0..1}` per beat and reports the discrepancy, the first beat at which it reaches `notice_threshold` (default 0.5), the largest step (`drift_max_step`, default 0.25) and whether it rose steadily, against an `intended_notice` beat. This is an authored treatment for a fiction; it is not a technique for manipulating the person watching.

## Check whether the feeling reads

- Show the sequence without naming the intended feeling and collect specific observed qualities ("slow", "watching", "too clean"). Separate personal taste from whether the intended tension reads.
- Compare the picture with and without the proposed sound and revise whichever channel lacks the intended balance; a visually convincing sequence can still be tonally incomplete.
- Look at the whole emotional design as three connected things: how it looks, whether the action succeeds, and what it is taken to mean. An attractive surface can hide awkward behaviour; a functional sequence can say the wrong thing about who made it.
- Relate each intended emotional moment to the viewer's concerns, expectations and appraisal of what has just happened. Change the event, framing or response so the feeling has a plausible cause for this audience.
- If the tone relies on aggressive sensory effects, check repeated exposure. Keep accessibility and clarity exceptions from being swallowed by mood: essential feedback must stay understandable.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| Tone reads as palette only | tone defined by adjectives | the temporal and spatial relationships chosen |
| Every moment equally intense | no contrast | `everything-intense`, `dense-run` |
| The big moment does not land | no quiet before it | `peak-lacks-contrast` |
| Music does all the work | picture neutral | the sequence with sound removed |
| Cross-discipline cues contradict by accident | no shared tension | each discipline's reading of the tension |
| Unease arrives as a jolt | drift step too large | `drift-abrupt` |
| Nobody notices the drift | cue never reached the threshold | `drift-never-noticed` |

## Completion checks

- [ ] The defining tension is named and expressed as relationships, not adjectives.
- [ ] Intensity varies: there are lower-density intervals and a release after each peak.
- [ ] Performance, camera, type, light, sound and edit agree on the tension, or contradict it on purpose.
- [ ] Any drift is gradual, with a held channel and a planned notice point.
- [ ] A viewer told nothing in advance described the intended quality.
