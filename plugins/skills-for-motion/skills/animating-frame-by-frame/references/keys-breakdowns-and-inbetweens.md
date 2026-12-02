# Keys, Breakdowns and In-betweens

> **Load when:** planning how drawings are made and in what order (pose-first, straight-ahead or a hybrid), placing keys, breakdowns and in-betweens, spacing an action, spending a frame budget across segments, pushing or deforming a pose, checking a path, morphing between drawings, or judging whether a posed drawing reads as the intended performance

## Choose how the drawings get made

| Approach | Choose when | What you do | What goes wrong |
|---|---|---|---|
| Pose-first | the timing is constrained (a hit on a beat, lip sync, a camera move) or the action is already known | draw the storytelling keys, then the breakdowns that say how the action travels between them, set the spacing, and only then draw the in-betweens | keys that illustrate the idea but give no timing; in-betweens that flatten the breakdown's arc |
| Straight-ahead (sequential) | the movement is being discovered: loose energy, fire, cloth, smoke, a searching performance | draw each drawing from the last, aiming at a planned destination | accumulated drift in size, volume, line weight or timing; an ending that does not meet its target |
| Hybrid | structured action needs evolving detail: keys and breakdowns for the structure, straight-ahead for the secondary parts | fix the structure first, then let hair, tails, cloth or effects run sequentially between them | the two passes disagreeing about contact or timing |

Work at the cheapest fidelity that answers the open question. A rough pose-first pass at the final exposures is a blocking test: revise it before any clean-up. In a sequential pass, stop every few drawings and overlay the latest on the first (`onion_sheet.py onion --stack first.png,latest.png --opacity 0.4 --output check.png`) to catch size and volume creep, and recheck the timing against the sheet.

## Keys, breakdowns and spacing

1. **Keys** are the poses that carry the story: the extremes, the contact, the look, the end. Give each its own held exposure on the sheet and mark it (`kind: "key"`).
2. **Breakdowns** say how the movement travels: the arc, the lead, the drag, the contact before the extreme. Mark them (`kind: "breakdown"`) and draw them before any in-between.
3. **In-betweens** fill the spacing. Spacing is where speed lives: close drawings read slow, wide gaps read fast, an even run reads mechanical. Slow-in and slow-out bunch the drawings near a key.
4. Run `onion_sheet.py chart KEYS.json --output positions.json --count 3 --spacing slow-in-out --arc-joints hand --arc-height 12 --chart chart.png` to get the in-between positions between two keys for named points (`{"start": {"hand": [x, y]}, "end": {...}}`) and a timing-chart picture with the keys long, the middle breakdown medium and the in-betweens short, as on a drawing's margin. Spacings are `linear`, `slow-out`, `slow-in`, `slow-in-out`, `halves-in` and `halves-out`; an arc follows the spacing, so every drawing lies on the arc.
5. When the number of frames is the open question, write the segments as `{"frame_budget": 24, "segments": [{"id": "wind-up", "distance": 120, "importance": 2, "curvature": 0.3, "min_frames": 3}, ...]}` (checked against `assets/inbetween-budget.schema.json`) and run `inbetween_optimizer.py plan.json --output allocation.json`. It spends the exact budget by dynamic programming, giving more frames to long, important, curved segments, and lists the cheapest one-frame swaps. It is arithmetic, not taste: it does not know where the acting is, so move frames by hand where the performance needs it. Take `distance` from the key positions (pixels between them, along the arc where there is one), `curvature` from how far that arc bows from its chord (0 for straight; `onion_sheet.py spacing` measures the bow on drawn roughs), and `importance` as your rank of what the viewer must read.
6. Measure what was drawn with `onion_sheet.py spacing --frames drawings/ --track-colour "#d64830"` (or `--region x,y,w,h` for the darkest blob): step per frame, velocity, acceleration, holds, evenly spaced runs, the largest step against `--max-step-px`, and how far the path bows from its chord. An even run at a place that should accelerate is a mechanical in-between.

## Pushing, deforming and paths

- **Push a pose or a timing** by amplifying the one feature that must read (the line of action, the anticipation, the overshoot, the contrast between fast and slow) and keeping the thing that makes the character recognisable. Compare the original and the pushed version at the real exposure and viewing size. If more amplitude does not improve the read, reduce what competes or change the hold instead.
- **Squash and stretch relative to force.** Deform along the direction of travel or force and about the contact anchor. Stretching by a factor s along the travel keeps the drawn area if the cross direction is scaled by 1/s, and keeps a solid's volume (two equal cross axes) if it is scaled by 1/sqrt(s). Pick the rule that matches the object: a flat graphic keeps area; a solid ball keeps volume; a deliberately growing or shrinking mass may break both. Recompute the complementary scale through the whole trajectory: s peaks at top speed, returns to 1 between, and the contact edge stays planted where the squash happens. Redraw the deformed drawings instead of stretching bitmaps, which thickens lines unevenly.
- **Keep the deformation range** within what preserves the critical masses, the gaps between limbs, and the motifs that identify the figure, and decide how and when an exaggerated shape recovers (a quick snap, a slow settle, an overshoot). Test the extremes as solid silhouettes and as few-value forms: the pose should still read.
- **Path from the real pivots.** Trace the path of a drawing from the joints or the articulated chain that make it, separate the shape of the path from progress along it, and inspect the screen-space track as the final camera will see it. A kink, a pivot that slides between drawings or a path that flattens in projection shows in `onion_sheet.py spacing`; fix the drawings, not the numbers.
- **Structure, compressed on purpose.** Study the real supports of the figure, keep those the pose, weight and recognition need, and compress or exaggerate the rest deliberately. Check the stylised result from several views and in action, not in one standing pose.

## Reading the performance

- **Act it out and record it** when a movement or physical metaphor is unclear: load, support, resistance, breath and the order of effort. Use the footage to author the drawing, keeping what the body did (observed) apart from what you chose to exaggerate (chosen) and what it means to the character (intended). Tracing the footage is a different job, covered in the rotoscope reference.
- **An internal state shows in the posed image**: posture, gaze, gesture, a facial change, contact with something in the world. Show the key drawing alone to someone who has not seen the brief and ask what the character is feeling; if the answer is wrong, change the pose or the shot distance before the timing. Restraint at close distances, broader pose at wide ones.
- **Overlay against the design.** Put the working drawing over the model sheet or the intended design (`onion_sheet.py onion --stack design.png,drawing.png --opacity 0.4 --output o.png`), note the meaningful differences in mass, angle, spacing, asymmetry and gesture, draw a concrete correction and rebuild only what it needs. Repeat in several views; a literal trace of one view is not the design.
- **Flip two drawings in place.** To find where one drawing's mass, baseline or centre differs from its neighbour's, register them at the same position and size and alternate them about twice a second (a column of two cells on `exposure_sheet.py`, A then B, rendered and played), in random order, at different scales and in positive and negative. Where the eye sees a jump, the drawings disagree. Keep the rate well under three alternations a second.

## Morphing between drawings

When an in-between must change one drawing into another, pair the parts on purpose: contours to contours, holes to holes, landmarks to landmarks, with the same number of control points per part. Keep the important contour, hole and identity relationships readable at every intermediate drawing, and look at each intermediate as a still. Where a continuous correspondence gives an unusable form (a hole opens, a limb passes behind, a shape splits), stage a break: hold the first shape until a smear drawing, a cut or a covering effect, then start the new one (`break` keys in `roto_shapes.py` do this for painted shapes). Draw the strange in-between by hand rather than accepting an interpolated blob.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| A figure grows or thins over a long take | sequential drift | overlay latest on first; redraw from the key |
| An action reads mechanical | evenly spaced run | `spacing` the drawings; add slow-in or slow-out |
| A pose is clear in the sketch and flat in the shot | keys without breakdowns | draw the breakdowns; chart the arc |
| A bounce lands between drawings | contact on a held frame | put a new drawing under the contact; mark it |
| Squash changes the apparent mass | one scale applied, the other forgotten | recompute the cross scale; keep the contact planted |
| The character reads as the wrong feeling | a pose without gaze or contact cues | test the still; change posture or gaze |

## Completion checks

- Every key and breakdown is marked on the exposure sheet, and every accent lands on a new drawing.
- Spacing was measured on the drawings, not assumed from the chart.
- Extremes were tested as silhouettes; overlays against the design were done in more than one view.
- Any frame-budget allocation was reviewed by hand against the performance.
- The sequence was watched at speed, then stepped, then watched again.
