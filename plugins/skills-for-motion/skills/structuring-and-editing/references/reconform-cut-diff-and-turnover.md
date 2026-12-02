# Reconform, Cut Diff and Turnover

> **Load when:** an editorial cut has changed (a new version, a trim, an insert, a retime, a replaced plate) and motion, graphics, effects, cues or shot-dependent animation must follow it; or when work is being turned over to or from an editor with handles, burn-ins and a named cut version. Read `timecode-editorial-interchange-and-conform.md` first for the timebase and for reading the cut.

## Tie every piece of owned work to a shot and a version

Work survives a recut only if it is attached to something that survives. Record, for each piece of motion, graphic, sound cue and note: the cut version it was made against, the shot it belongs to (by the shot id, not by position or event number), and its range. Attach to the picture's source frames where the work follows the picture (a camera move, a glow on a lamp, a lower third on a particular face) and to the record timeline only where it follows the cut itself (a title over the head of the film, music that ends with the film). An absolute timestamp with no version is an old guess.

Write the cues in the shape `assets/owned-cues.schema.json` expects: an id, a kind, the shot, and the range in the old cut as frames from the sequence start (end exclusive) or as timecode.

## Diff the two cuts

`scripts/cut_diff.py diff OLD NEW [--fps N] [--track NAME] [--match auto|id|media] [--csv PATH] [--output PATH]` reads both files (any mix of EDL, `.otio`, xmeml or cut-list JSON, with the same frame rate) and reports each shot as one of:

| Status | Meaning |
|---|---|
| unchanged | same source frames, speed and, if nothing before it changed, position |
| head trimmed, tail trimmed (or extended) | the source frames used at the start or end changed; the report gives the source frames and the change in length |
| slipped | same length, different window of source |
| retimed | speed changed; the report gives old and new speed |
| rippled | its position moved only because earlier shots changed length |
| moved | its position changed for another reason: something was inserted, removed or replaced before it, or it was reordered |
| reordered | it is out of order relative to the longest run of shots that kept their order |
| replaced | different material fills the same slot between the same neighbours (paired by closest length, and flagged for review) |
| inserted, removed | new in the new cut, gone from the old |

Matching goes by a unique id when both cuts have one, otherwise by media (reel or file base name) and overlapping source frames, then by slot. The `matched_by` column says which, and a match by media is a proposal: look at those rows before trusting a migration. Transition changes (added, removed, longer, shorter) are listed separately. `summary_lines` is the plain list a human needs: what moved, what changed length, what is new, what is gone. `--csv` writes the same table for an editor or a coordinator.

When the cuts differ in frame rate the tool stops: convert one version with the editor first, so no frame is rounded twice.

## Migrate the owned work

`scripts/cut_diff.py migrate OLD NEW --cues FILE [--write-cues OUT]` maps each cue through the picture. For every cue it finds the old shot under it, converts the cue's record range to source frames (using that shot's speed), keeps the part that is still inside the new shot's source frames, and converts back to the new record range. The result for each cue is one of:

| Status | What to do |
|---|---|
| kept, moved | range follows the picture exactly; look at it once in the new cut |
| rescaled | the shot was retimed; the range scaled with it but the motion inside did not. Retime or rebuild the motion by hand, and decide whether the ease still lands on the beat |
| clipped | trims removed part of the cue's source frames; the remaining part is mapped. Check that the move, title or glow still reads at its new length |
| split | the cue now covers separate ranges (a shot was cut inside it). Rebuild per range or choose one |
| lost | its source frames are no longer in the shot; the work has no home. Reassign, rebuild or retire it |
| orphaned | its shot was removed or replaced. The new picture needs new work |

Lost and orphaned cues make the report FAIL because they will otherwise be silently missing from the turnover. `--write-cues` writes the migrated ranges in the same format for the next tool. The mapping moves ranges, not motion: easing, anticipation and settle inside a cue are the animator's to re-time, and any change to the duration of a shot invalidates timing that was tuned to the old duration (a camera move that crossed a 3 s shot is wrong in a 2.5 s one).

## Order of operations in a reconform

Do things in the order that loses nothing: identify and match shots first, then apply trims and slips (which change which frames are used), then retimes (which change duration and rate), then handles and transitions (which need the final ranges), then re-render only what changed. Retiming then trimming and trimming then retiming give different frames. Test the order on one shot rather than assuming operations commute, and do not move an operation later unless a comparison of actual frames shows the result is the same. Any operation that discards information (a crop, a render at lower resolution, a baked simulation) is an irreversible boundary: change what is upstream of it before it, not after.

### Retimed shots

A retime is a function from output time to source time. For a constant speed it is a line (`source = start + speed x (output - start)`); ramps are not carried by an EDL or by most interchange, so a ramped shot needs its curve from the editor and a frame-by-frame check. Choose between interpolating and re-rendering by what the content is: pixels that blend acceptably can be frame-blended or optical-flowed; simulated, generated or rigid motion should be re-run at the new speed, because resampling a cache or a physics result changes contact timing and velocity. Scale velocity with the speed and keep blur consistent with the new movement per frame (at half speed an object moves half as far each frame, so its blur streak should halve too), keep one-time accents (an impact flash, a sound hit) at fixed output times, and decide what happens when the new output asks for source time that does not exist (hold the last frame, loop, or ask for handles).

## Turnover and verification

When the conformed cut goes back out:

1. **Name the cut.** The version id appears in file names, slate and burn-in. A render with no version is unusable in a dispute.
2. **Include handles** the receiving department asked for (the frames before and after the used range), and say how many were rendered. Re-run the lint with `--min-handle` on the delivery cut.
3. **Burn in** record timecode and shot id on review renders, and give the frame count and start timecode of the render.
4. **State the assumptions** that change the picture or sound: colour space and transform, audio sample rate and start offset, aspect and resolution, frame rate.
5. **Probe the render** with `scripts/timecode_conform_lint.py CUT --media RENDER --count-frames`: frame rate, frame count and start timecode must equal the cut's.
6. **Look at the boundaries.** For each changed cut, view the last frame of the outgoing shot and the first of the incoming one, and the frames either side of any retime, against the approved edit. A matching count does not show the right frames.
7. **Version downstream work.** Anything built from the old cut (cached renders, baked simulations, comp scripts) is stale; mark it, or it will be reused.

### Reading a cut from a capture or a burn-in

Sometimes the only record of a cut is a screen capture, a reference video or a photographed monitor, with timecode burned into the picture. To read it by machine, prepare the images for text extraction in this order: correct orientation and skew, rectify perspective so lines are straight, denoise, raise contrast, then threshold; and check that characters and punctuation (the colon and semicolon that distinguish drop-frame) survive. The sequence of recovered timecodes must be continuous at the capture's frame rate; a gap or repeat marks a misread or a dropped frame, not an edit. Treat anything recovered this way as a lead to check against the editor's own list.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| Cues land on the wrong shot after a recut | positions were kept, not shots | migrate through shot ids and source frames |
| Everything after an insert is off by the same amount | ripple treated as independent moves | the `rippled` and `moved` flags |
| A cue is near its shot but no longer on the action | trim removed source frames under it | `clipped` cues; re-read the move against the picture |
| Effect speed looks wrong after a retime | motion rescaled in range only | rebuild the motion at the new speed |
| Two shots swap but the diff shows both as changed | reorder read as moves | `reordered` flag and the matched_by column |
| Turnover is rejected for length | inclusive end, dropped handles, or the previous version | `media-length` finding |
| Work built on a replaced plate is wrong | replaced shot treated as trimmed | `replaced` rows and orphaned cues |

## Completion checks

- [ ] Every piece of owned work names its shot and the cut version it was made against.
- [ ] The diff was read for matches by media (not id) and for replaced shots.
- [ ] Each migrated cue has a status; lost, orphaned, clipped, split and rescaled ones were handled by hand.
- [ ] Retimed shots had their motion rebuilt at the new speed, not only their ranges.
- [ ] The turnover carries a version id, handles, burn-in, stated assumptions and a probe of the render against the cut.
- [ ] Boundary frames at every changed cut were viewed against the approved edit.
- [ ] Downstream caches and renders from the old cut are marked stale.
