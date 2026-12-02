# Loops, Trails and Temporal Effects

> **Load when:** adding motion blur or choosing a shutter; building an echo, trail or speed streak; closing a loop with a crossfade, a hidden reset or a return frame; reversing or ping-ponging motion; retiming cached motion; choosing exposure cadence and holds; checking that a repeating sequence plays well over several cycles.

## Contents

- Shutter and motion blur
- Cadence, holds and marks
- Echoes and trails
- Periodic motion and loop construction
- Close a seam with a dissolve
- Hide a reset
- Find the return frame
- Reverse and ping-pong
- Retime cached motion
- Inspect the delivered loop
- Failure signatures and corrections
- Completion checks

## Shutter and motion blur

Motion blur is integration over time: the picture an open shutter collects while things move. Treat it as that, not as a spatial blur laid over a still.

- **The interval.** `composite_effects_builder.py shutter --fps 24 --angle 180 --samples 8 --frame 1 --phase centre` gives the exposure (180 degrees at 24 frames a second is 1/48 s), when the shutter opens and closes, and the sample times at the middle of equal slices. Every changing quantity (camera, transforms, deformation, particles, lights) must be sampled at those times, so blur from a camera move and from an object move agree.
- **Choose the angle for the motion.** 180 degrees is the film default. Under about 90 degrees reads crisp and staccato; over 270 smears. Choose for readability (can the eye still read the shape and the direction) and for the feel the action needs, not out of habit. `--phase start` or `end` moves the exposure within the frame for matching a plate.
- **Sample enough.** `--speed 600` (pixels a second) gives the blur length and the samples needed to keep the step between samples under a pixel (`--step`). Fewer than that and the blur breaks into copies; the tool warns.
- **Blur a layer along a path.** `composite_effects_builder.py motion-blur --input frame.png --path 24,6,3,1.02 --shutter 180 --out blurred.png` integrates the layer along a path given as the motion over one frame (dx, dy, optional rotation in degrees, optional scale), centred on the pose in the file, with `--pivot x,y`, `--samples auto` (or a number) and `--weights box` (a flat shutter) or `triangle` (a softer open and close). It integrates in associated linear light and reports the blur length and the step between samples.
- **Average rendered subframes.** If the renderer can output subframes, `motion-blur --frames sub/ --out-dir blur/ --subframes 8 --shutter 180` averages the subframes that fall inside the shutter for every output frame. The report gives the median shift between averaged subframes and warns when it exceeds a pixel and a half: render more subframes. This is the correct route for deformations and topology changes: do not interpolate between incompatible vertices; sample the state at the subframe times and integrate the images.
- Regularising velocity before sampling can iron out a deliberate accent (a snap, a hit); keep it where it belongs. Separate a changed time parameterisation (the same motion sampled differently) from resimulating under changed forces.

## Cadence, holds and marks

- **Cadence.** Choose exposure cadence (ones, twos, threes), holds, smears and blur with the acting and action, and test spacing both framewise and at speed; a stylistic timing treatment that obscures the performance is the wrong treatment. Write durations explicitly: `frame_export.py sequence --input-dir frames/ --out-dir seq/ --fps 24 --holds 0=400,11=800`.
- **Spend drawings where the action needs them.** Allocate new drawings and animated parts to the performed action and hold or reuse the rest; separate face, mouth and body changes where appropriate, choose exposures deliberately, and test that holds and swaps keep the intention and the spatial registration.
- **Direction lines and streaks.** Lines that express speed follow the action's path and lead the eye to its destination or impact. Control attachment, length, density, contrast, life and occlusion so they support the subject and do not point against it or replace it. A streak can be built from an echo in `lighten` mode (below).
- **Marks on a persistent surface** (chalk, paint, a sand table): the retained traces are part of the image. Keep framing and capture conditions stable, plan which changes can be undone, and test exposure and texture at playback speed.

## Echoes and trails

`composite_effects_builder.py echo --frames dir/ --out-dir trail/ --count 4 --spacing 3 --decay 0.55 --tint "#6aa0ff" --tint-amount 0.5 --mode over`

An echo composites earlier states of a moving subject behind (or with) the current one. Settings:

- **Sample age and spacing.** Echo k comes from frame i - k x `--spacing`. Pick the spacing from the speed: the first echo should sit a fraction of the subject's width behind it. The report gives the gap as a share of the subject width and the overlap of the first echo with the subject; a gap over 1 reads as a second subject (the tool warns `reads-as-copies`), an overlap over 0.9 means the echo hides under the subject (`reads-as-blur`) and adds nothing.
- **Count and decay.** Opacity falls as decay^k. Stop when the oldest echo is faint (under about 5 percent; the tool says when more echoes add nothing). Count is bounded to 64 because each echo is a decoded frame; the history in memory and the first frames, where no full trail exists yet (`count x spacing` frames), are reported.
- **Colour.** `--tint` and `--tint-amount` pull echoes toward a colour so they separate from the subject.
- **Mode.** `over` stacks ghosts behind the subject (oldest at the bottom), `add` makes light trails, `lighten` keeps the brightest value (streaks).
- Does it communicate motion, or create confusing duplicate identities? A trail should read as the path of one thing. This is different from a meaningful simultaneous clone and from spatial motion blur. Bound the cost: output work grows with count.

## Periodic motion and loop construction

A loop is a genuinely periodic motion, built with an explicit period, phase and sampling, then checked across the wrap for the visual state and for velocity and acceleration, not position alone. Coordinate the periods of every component so the rendered cycle closes (the cycle is their common multiple; long periods mean a long loop), or deliberately use a longer or quasiperiodic behaviour for real-time work. When motion cannot be made periodic by construction, the sequence needs a seam, handled by one of the next three sections.

## Close a seam with a dissolve

`composite_effects_builder.py crossfade-loop --frames dir/ --overlap 12 --curve equal-power --out-dir loop/` (or `--search 4-24` to compare overlaps).

- The last K frames are blended with the first K, so the cycle has N - K frames. Choose K from the report: for each overlap it gives the seam step (the difference across the loop point) as a multiple of the typical frame-to-frame step (aim for about 1), the mean difference between the two frames being blended (large means doubled structure), and the lowest contrast ratio through the overlap.
- `--curve equal-power` keeps contrast through the dissolve on uncorrelated texture, where a linear mix dips to about 0.71 of the contrast in the middle; `smooth` eases the ends. `--space linear` blends light, `encoded` blends code values.
- Inspect the seam: doubled structure, alpha, luminance and texture motion. A dissolve suits atmosphere, water, foliage and similar footage; on a recognisable subject it ghosts and changes the rhythm, and it cannot repair incompatible motion.

## Hide a reset

Some loops need a reset that must never be seen (an object returning to its start, a construction cut). Hide it behind real occlusion, darkness or a sufficiently concealing transition, and restore all dependent state before it shows again. Check the whole frame, because shadows, reflections, trails and labels give it away. Prefer real occlusion when something can cross the frame, darkness when the piece already has a dark beat, and a concealing transition only when neither exists, since a transition added only to hide a reset reads as a cut; when none fits, close the loop with a crossfade or a return frame instead.

`composite_effects_builder.py reset-check --frames dir/ --reset-at 37 --cover cover_dir/ --threshold 0.04 --out leak.png`

The change happens between frame 36 and 37 (`--reset-at` is the index of the first frame after it). The cover is a matte image or a folder with one matte per frame; it must be solid (at least `--cover-min`, 0.98) on both frames. Every pixel that changes by more than the threshold outside the cover is a leak, reported with a count and a bounding box and drawn on a map (red is the leak). A FAIL means the reset shows: widen the cover, hide it with more of the frame, or restore the dependent state.

## Find the return frame

`sequence_qc.py return-frame --frames dir/ --window 0.6:1.0 --target 0 --top 5 --fps 24 --strip strip.png` (or `--input anim.gif`)

Searches a window late in the sequence for the frames that best match the opening state, and reports each with its exact presentation time and mismatch; the strip puts them beside the target. Pixel similarity only chooses candidates. Before cutting there, check the neighbouring motion (velocity continuity, not just position), exposure and story continuity, and play the cut: a similar frame at the wrong speed is a visible seam.

## Reverse and ping-pong

Reverse or ping-pong motion only when its material, causality and cues support it: an impact, emission or speech cannot run backward. Build the turnaround and the exposure schedule deliberately: the frame at each turn must appear once, not twice (a doubled endpoint reads as a hitch; `quality_metrics.py diff` between the two frames at the turn should show motion, zero means a duplicate), and velocity should ease through the turn unless the motion is meant to bounce.

## Retime cached motion

Retiming cached dynamics defines source time as a function of output time. Choose interpolation (when states keep their identity and topology and samples are dense) or resimulation (when contacts, topology or forces change). Update velocity and blur consistently (a motion that runs twice as fast needs twice the blur length, so re-integrate subframes rather than reusing the old blur), and handle source time that does not exist (before the start, after the end) explicitly. For image sequences, `frame_export.py retime --manifest seq.json --out new.json --fps 30` picks, for each output frame, the source frame on screen at its centre time and reports dropped frames. Transferring a moving state to another representation or controller keeps position, direction, velocity and the cues that identify it through a readable handoff, with coordinates and units converted explicitly.

## Inspect the delivered loop

Judge the file that ships, at its real timing: active and held intervals, seam differences, recurring focal events, and changes inside regions that should stay still. Watch several cycles in the real page or scene, because a loop that is smooth once becomes rhythmic and tiring when repeated. `sequence_qc.py inspect --input loop.gif --contact sheet.png` reads durations, play count and duplicate and blank frames; `quality_metrics.py diff --before first.png --after last.png` measures the closing step. Use what you saw to shorten, quiet, rephase, stop or replace the loop.

## Failure signatures and corrections

| Signature | Cause | Correction |
|---|---|---|
| blur breaks into copies | too few samples for the speed | more samples or subframes |
| blur direction wrong on a camera move | only object motion sampled | sample all changing state at the shutter times |
| echo reads as a second subject | spacing too wide | shorten spacing |
| a hitch at the loop point | doubled endpoint, or velocity jump | drop the duplicate, retime the turn, check velocity |
| ghosting through a dissolve | incompatible motion across the seam | choose another cut, hide the reset, or rebuild the motion |
| a leak at a hidden reset | cover not solid or state not restored | `reset-check`, widen the cover |
| loop tires after a few cycles | rhythm or a focal event repeats | rephase, quieten, lengthen |

## Completion checks

- [ ] Shutter angle and samples were chosen for the motion and every changing quantity was sampled at the same times.
- [ ] Echoes read as the path of one subject and their cost is bounded.
- [ ] The loop seam was measured (seam step, doubling, contrast) and watched over several cycles at the real timing.
- [ ] A hidden reset passed `reset-check` on the full frame.
- [ ] Reversed motion supports reversal and shows no doubled frame at the turn.
