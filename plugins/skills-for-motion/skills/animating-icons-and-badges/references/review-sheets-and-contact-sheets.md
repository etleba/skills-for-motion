# Review Sheets and Contact Sheets

> **Load when:** preparing visual review of a compact animation or a set of variants: key-frame sheets, side-by-side comparisons, silhouette and value checks, contact sheets of existing assets, or a short reel of candidates

## Show time, not just a frame

A review sheet must let a reviewer see what happens over time and where it ends. `badge_review_sheet.py` picks, for each variant, the frames worth seeing and labels each with its index, start time and reason:

- **first**: what the viewer sees before anything moves;
- **peaks**: the largest changes between frames, which are the focal events;
- **hold**: the start of the longest hold;
- **seam**: the last frame, when the animation repeats, so it can be compared with the first;
- **final**: the settled state left on screen;
- any extra times asked for, such as a value's change point.

Choose frames for these reasons, not by uniform sampling alone: uniform samples skip the one frame where the failure is.

Each cell shows the frame at 1x with no resampling and enlarged with nearest-neighbour scaling, so the enlargement shows real pixels. Smooth enlargement hides one-pixel errors and can make a broken frame look fine.

## Compare under matched conditions

Every variant on a sheet gets the same background, the same scale, the same crop, the same frame times and the same label layout. Show each one on every background it will meet (light and dark at least). If variants differ in size, say so on the sheet; do not quietly rescale one to match.

Separate mechanism variants (SMIL against GIF) from parameter variants (300 ms against 450 ms) so a reviewer knows what changed. Put the reduced-motion or static partner on the sheet next to its animated version.

A still sheet cannot approve timing, rhythm or smoothness. Attach the moving file or a short recording, played at real speed and size.

## Use diagnostic views

- **Silhouette**: fill each mark solid black on white. A status icon whose silhouette is indistinguishable from its neighbour's will be confused at small size; compare silhouettes across the states and sizes the badge goes through. Look at gaps and overlaps too: at 1x a counter or the gap between a mark and its ring can fill in, and two parts that cross mid-transition merge into one shape. Open the gap, move the parts apart in time or simplify the mark, then recheck each state at the smallest size.
- **Values**: squint, blur slightly or reduce to a few grey levels. The value block should still separate from the label block and the focal element should still lead; texture or colour that hid a weak hierarchy shows up here. If this view fails, repair in order: quiet the competing mass, then strengthen the value block against the label block, then, for a micro-widget with a raised or pressed state, separate the surface from its base by tone before adding a shadow (a shadow drops out in this view, on dark themes and under forced colours).
- **Difference**: show the per-pixel difference between consecutive frames or between two variants to find flicker, shimmer and accidental changes in regions meant to stay still.
- **Alpha**: show the frame over a checkerboard and over the opposite theme to expose halos and premultiplication errors.

Keep diagnostic sheets plain. A beautified sheet can hide clipping and edge problems.

## Make contact sheets of existing assets

Before reusing or editing an existing badge set, icon family or brand marks, lay them out in a labelled contact sheet at a useful preview scale, with each cell's label pointing back to its original file. Compare identity, variants and reusable parts across the set, and report files that could not be read rather than dropping them silently.

## Assemble a reel when it helps

To present candidates in sequence, assemble the stills (or settled frames) into a reel with explicit holds and transitions, all at the same canvas size, and include a closing transition back to the start only if the reel is meant to repeat. Check the scene boundaries and the total playback time in the result.

## Keep the review package lean

Show current candidates and the observations that decide between them. Record which was chosen and why in a sentence; do not carry dozens of obsolete variants forward.

## Failure modes to catch

- A sheet of only flattering frames, or uniform sampling that skips the event.
- Cells at different scales, crops or backgrounds.
- A still sheet used to approve timing.
- Smoothly enlarged frames hiding pixel errors.
- Hundreds of variants with no decision.

## Completion checks

- [ ] Each variant shows first, focal, hold, seam and final frames with their times.
- [ ] Cells are matched in background, scale and crop, at 1x and enlarged without smoothing.
- [ ] Silhouette and value views were checked where recognition or hierarchy is in doubt.
- [ ] The moving file accompanies the sheet for any timing decision.
