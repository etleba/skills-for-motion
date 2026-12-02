# Exposure, Timing and Holds

> **Load when:** deciding how many drawings a shot needs and how long each stays on screen: building or checking an exposure sheet, choosing ones, twos or longer holds, limited animation, an impact hold, a reversed or ping-pong cycle, reading time for words, an omitted action, flash screening of drawn frames, or carrying a shot to a new cut, rate or speed

## The sheet is the shot

Treat the exposure sheet as the authored object and the frames as its output. Frames count from 1. Each column is a layer (background, body, mouth, effects), listed bottom layer first; each cell names a drawing and how many frames it stays; a `null` drawing is a blank exposure. Write the sheet to the contract in `assets/exposure-sheet.schema.json`, which the tool checks before it uses the sheet, and put the frame rate, the shot length, the canvas and any `max_step_px` in it.

1. Run `exposure_sheet.py check SHEET.json`. It expands every column to one drawing per frame and reports the cadence (the share of the shot on ones, twos, threes and longer holds), new drawings per second, blank frames, overruns against the shot length, how many columns show at once, drawings named but missing or never used, and accents or sync marks that fall inside a hold when they should land on a new drawing.
2. Run `exposure_sheet.py render SHEET.json --out-dir frames/` to composite the columns frame by frame (each cell's drawing at the column offset plus its `move`, with the column's opacity and normal or multiply blending over the canvas background). It writes `frame_0001.png` onwards and a `manifest.json` with each image's duration; `--unique` writes one image per distinct composite instead, which is the right form for long holds.
3. Run `exposure_sheet.py read --frames frames/ --against SHEET.json` on what was actually delivered. Every frame where the delivered timing differs from the authored one is listed: twos lost to an encoder, a dropped or doubled frame, a hold that was re-timed by an edit. On decoded or scanned frames add `--tolerance`, since at 0 every frame of a lossy encode reads as a new drawing: raise it until a stretch you know is held reads as one hold, and keep it below the smallest real change. Each frame is compared with the first frame of its hold on the worst 16 px tile, so a small moving part still starts a new drawing.

Keep frame pixels and presentation time as separate data. A long hold is one stored image with a long duration, not two hundred copies; `frame_manifest.py collect --frames dir/ --output manifest.json` writes the manifest (durations from `--default-ms` or a timings file, a SHA-256 for every frame), `frame_manifest.py hold --manifest m.json --frame 4 --duration-ms 500 --output held.json` sets one hold (here on sheet frame 5: `--frame` is the manifest index, which counts from 0), and `frame_manifest.py validate` and `inspect` confirm the timeline is monotonic, the total is what the sheet says, and identical neighbours are merged on purpose. The encoder's own clock may be coarser than the sheet; the delivery reference covers that.

## Spend drawings where the action needs them

Limited animation is a decision, not a low frame rate applied to the whole shot.

1. List what actually moves and why: the performed gesture, the impact, the look, the lip shape. Give each its own column so it can run at its own cadence.
2. Put new drawings on the changes that carry the performance and the poses that sell the action. Hold, repeat or reuse everything else: a body can sit on a hold while the mouth and eyes change; a background can hold while a character crosses it.
3. Choose the cadence per column. Ones for fast action, a camera move, a small fast part or anything that strobes on twos; twos for most drawn performance; longer holds for a deliberate stillness, a beat of reading or tension. A single shot may carry ones on the hands and threes on the body; check that the mix reads as one performance.
4. Mark each key, accent and sync point on the sheet (`marks`, with `locked: true` where a later retime must keep its time). `check` then tells you when an accent falls inside a hold: move the accent to a new drawing, or put a new drawing under it.
5. Test that holds and swaps keep the intention and the registration. A swapped mouth or hand must sit exactly where the one before it sat; a held body with a swapped head should not slide. Compare neighbouring exposures on a labelled contact sheet: `onion_sheet.py sheet --frames frames/ --exposure-sheet SHEET.json --output sheet.png` numbers each frame and names the drawings that start on it in any column, or marks it `held` where nothing new starts.
6. Spend extra movement where the scene needs it: an extra in-between before an impact, a smear on the fastest step, a held look before the turn. Do not add drawings to the middle of an action that already reads.

When cells give a tracked point's `position`, `check` compares the step between drawings with `max_step_px`. A large move on a long exposure strobes: the eye sees a series of stills, not a movement. Fix it by adding a drawing, shortening the hold, or deliberately keeping the stepped look and checking it at speed.

## Timing treatments and what they cost

| Treatment | Use when | Watch for |
|---|---|---|
| Ones | fast action, camera moves, small fast parts | cost; a hand-drawn line that boils on ones reads as vibration, so boil on twos or threes |
| Twos | most drawn performance | a key pose that lands between drawings; strobing on a long move |
| Threes or longer | stillness, reading, tension, a stylised pace | a gesture that stops reading as movement |
| Smear or blur drawing | the fastest step of an action | a smear held longer than a frame or two, which reads as a deformed pose |
| Impact hold | a decisive contact or stop | everything pausing at once; see below |
| Mixed cadences | a controlled contrast between layers | judder where a moving layer and its shadow or background run on different cadences without intent |

Choose cadence, holds, smears and blur by what the acting and the action need, and test the spacing both frame by frame and at speed. When a treatment hides the performance (a glance that never lands on a drawing, a smear that reads as a deformed face, a hold that stops a gesture), change the treatment, not the acting. Judge a cadence at playback speed first and by stepping second: frame stepping finds what is wrong; only real-time viewing says whether it matters.

## Impact holds, reversal and omitted action

- **Impact hold.** Interrupt the movement for a few frames at the contact that decides the action. Decide exactly which things pause: the subject, the camera, the dust and sparks, the shadow, the sound's clock. A hold on the subject while the effect keeps moving reads as a snap; everything pausing reads as a freeze. Build the version with the hold and the version without, render both from their sheets, and compare perceived force and responsiveness. Decide how the scene resumes (a fast release, a drag, a re-start on the next drawing).
- **Reverse and ping-pong.** Reverse a cycle only when the material, causality and cues support it: a bounce, a breath, a pendulum swing; an impact, an emission or a spoken word do not. `exposure_sheet.py retime SHEET.json --sheet-out cycle.json --reverse` (or `--pingpong`) builds the schedule without doubling the turnaround drawings, so no frame plays twice at the turn. Check the velocity at the turn with `onion_sheet.py spacing`: a ping-pong that turns at full speed jolts, and its drawings need slow-in at the ends or a hold.
- **Omitted action.** Leave out an intermediate action on purpose and choose the before and after drawings so the viewer infers the transformation, the jump in time or the consequence. Test the gap with someone who has not seen the intent: they should describe the omitted action without being told. Add a cue (a smear, a sound, a line, a held reaction) only where the omission produces the wrong reading.

## Words and pictures

Words on screen, dialogue and narration compete with the image for attention. Compare each line with the action: remove what the picture already says, or choose a deliberate contrast or complement. Test the shot with the sound off, then with the text hidden; revise the words after the boards or footage show what the images already communicate. For reading time, start from how long a person takes to read the words once, add a beat for the eye to find them and a beat to look back at the image, then test with a fresh reader. Put the new drawing under the word that matters and hold the drawing still while it is read.

## Flash screening of drawn frames

Exposure patterns can flash even when nothing was meant to: a boil between a dark and a light drawing, a white flash drawing on ones, an alternating hold. Run `flicker_flash.py flash --frames frames/ --fps 24` (or `--manifest m.json --fps 24`, which repeats each frame by its duration) on the rendered frames. It reports general flashes (opposing changes of relative luminance of at least 0.1, where the darker state is below 0.8) and red flashes, and fails when more than three flashes fall in any one second over more than the area limit (21,824 CSS px squared, scaled with `--css-px-per-frame-px`, or 25 per cent of the frame with `--area broadcast`). Correct the triggering drawings (lower the contrast, lengthen the hold, shrink the area) and rerun. The screen is an aid, not a certified analysis: check the delivered file at its displayed size. Strobed physical work is a separate case, covered in the zoetrope reference.

## When the cut, rate or speed changes

A shot's exposure sheet outlives the edit. When the picture editor trims, retimes, moves or replaces it:

1. **Keep one identity per version.** Name the cut version, the shot, the frame rate (as the exact rational where it matters: 24, 23.976, 25, 30), the first and last frame numbers, whether the range includes its last frame, and the handles (extra frames before and after the used range). Frame numbers count frames; drop-frame is a timecode display convention, not a different frame count.
2. **Retime the sheet, not the pictures.** `exposure_sheet.py retime SHEET.json --sheet-out new.json --fps 25` (or `--factor 1.25`) carries each exposure's time by cumulative rounding, so locked marks stay within half a frame of their time and the total stays right. Resampling already-rendered frames duplicates and drops drawings at random.
3. **Classify the change per shot:** trim (only the used range or handles move), move (the shot sits elsewhere, so cues and marks re-sync), replacement (new drawings: re-render), retime (new speed or rate), insert or remove. Each changes a different part of the sheet or manifest.
4. **Re-render and read back.** Render the new sheet, run `exposure_sheet.py read --against` on the delivered frames, and check the boundary frames, handles and any burned-in marks against the exact conformed cut. Keep the old sheet; a cut can come back.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Movement stutters without being meant to | a long move held on twos, or layers on mismatched cadences | `check` the step against `max_step_px`; shorten the hold or add a drawing |
| A gesture or accent feels late | the accent sits inside a hold | move it onto a new drawing |
| The performance reads as a slideshow | limited animation applied to everything | give the carrying parts their own columns and cadence |
| The delivered file is a frame short or long | encoder or editor retimed it | `read --against`, then retime the sheet |
| A ping-pong jolts at the turn | the turnaround drawing is doubled or the speed does not reach zero | rebuild with `--pingpong`; ease the ends |
| A flash alert on a drawn effect | high-contrast alternation on ones | lower contrast, hold longer, rerun `flash` |

## Completion checks

- `exposure_sheet.py check` reports no blank, overrun, strobing-step or accent-in-hold finding left unexplained, and the sheet validates against its schema.
- The delivered frames read back against the sheet with no unexplained timing difference.
- Holds are single images with long durations, and the manifest total equals the sheet.
- The shot was watched at its real speed, with and without each deliberate hold.
- Flash screening ran on the rendered frames, or is marked NOT RUN.
