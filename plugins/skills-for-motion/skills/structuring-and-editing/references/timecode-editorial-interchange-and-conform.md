# Timecode, Editorial Interchange and Conform

> **Load when:** the work depends on an editor's timeline: reading an EDL, OpenTimelineIO or XML cut (an AAF is detected and refused, with the export to use instead), converting between frame rates or timecode, checking handles and retimes, tying shots and cues to a cut version, verifying a delivered render against a cut, or driving playback live from timecode. For what changed between two cuts and how to carry work across, continue in `reconform-cut-diff-and-turnover.md`.

## Settle the timebase before reading any number

An editorial number means nothing until four things are known: the frame rate as an exact rational, drop or non-drop counting, the timecode at the first frame, and whether a range includes its last frame.

- **Rate.** 23.976 is 24000/1001, 29.97 is 30000/1001 and 59.94 is 60000/1001. 24 and 23.976 are different rates. Carry rates as fractions; a rounded decimal loses a frame every few minutes. An EDL carries no rate at all, so ask for it. Never infer it from the timecode digits.
- **Drop-frame** is a labelling scheme, not a change of speed. At 29.97 and 59.94 it skips frame labels (two per minute, four at 59.94), except every tenth minute, so the clock stays near real time. It exists only for those rates; `00:01:00;00` and `;01` do not exist. The separator before the frame field is a semicolon (or a full stop) for drop-frame and a colon for non-drop. Mixing them shifts every cut after the first minute.
- **Start timecode.** A sequence rarely starts at zero (01:00:00:00 is common). Convert record timecode to frames from the sequence start before comparing two versions, or a changed start timecode reads as every shot moving.
- **Range semantics.** Editors write in and out as the first frame shown and the first frame not shown (end exclusive). Some tools and spreadsheets write the last frame shown (end inclusive). A one-frame error on every cut is almost always this. Decide once, convert at the boundary, and record which was assumed.

Keep frame indices, timecode, seconds and variable-frame-rate timestamps apart. Convert only at the edge of a tool, from exact values, once: do not round from timecode to seconds to frames. `scripts/edit_interchange.py timecode --fps 29.97 --drop --frames N` (or `--tc`, or `--seconds`) converts exactly, prints seconds as a fraction, and with `--to-fps 24` says whether the same instant lands on a whole frame at the other rate. A result that is not a whole frame is a warning to decide a rounding rule, not to round quietly.

### Converting durations to a coarser timebase

Moving a long cut to a coarser grid (a 24 fps edit shown at 12 fps, or presentation durations to GIF centiseconds) needs one decision: where the rounding error goes. Round each boundary once from exact cumulative time, never each duration. Per-item rounding drifts: forty shots rounded to the nearest frame can finish several frames away from the true total. Cumulative rounding keeps every boundary within half a frame of exact time and the total equal to the rounded total. Respect the target's own limits (a GIF delay is whole centiseconds and browsers raise delays under 20 ms), keep the boundaries that matter (a cut on a beat, a hold before a reveal) by rounding those edges first and distributing the remainder, and compare the requested timing with the decoded timing afterwards. `scripts/editorial_motion_builder.py cut-rhythm --fps` and `animatic` do this, and the animatic reads the written GIF back.

## Read the edit, never a description of it

`scripts/edit_interchange.py inspect FILE` reads a real cut into one frame-exact list and reports what it found.

| Source | What is read | What is not |
|---|---|---|
| CMX 3600 EDL (`--fps` required; `--drop` or the file's `FCM:` line) | events, record and source timecode, reel, `FROM`/`TO CLIP NAME`, `SOURCE FILE`, dissolves and wipes with their length, `M2` constant retimes, `LOC` markers | one track per label, no nested sequences, no speed ramps, reel names limited to eight characters |
| OpenTimelineIO `.otio` JSON | tracks, clips, gaps, transitions (in and out offsets), source and available ranges, linear time warps and freezes, markers, shot ids in metadata, global start time | nested stacks (reported, not flattened), non-linear time effects (reported) |
| Final Cut Pro 7 xmeml | sequence rate and timecode, tracks, clip items with start, end, in and out, file references, Time Remap speed, transition items, markers | nested sequences, generator effects |
| AAF | detected by its container signature, then refused | binary structured storage: export `.otio` or an EDL from the editor, or convert with the OpenTimelineIO tools |
| fcpxml (Final Cut Pro X) | refused | export an EDL or `.otio` |

Each clip becomes: id, name, media, record in and out (frames from the sequence start, end exclusive), source in and out (absolute frames at the media's rate), source rate and speed (source seconds per record second: 0.5 is half speed). A dissolve is a transition item with its record range and the shots it joins. `convert --to json|csv|edl --output PATH` writes the normalised list (`assets/cut-list.schema.json`), a table, or a CMX 3600 EDL (lossy: single track, eight-character reels, constant speed only), and refuses to overwrite without `--force`.

Read the notes the reader prints. It reports clip names that repeat, non-integer frames it rounded, speeds that disagree with the ranges, and anything it did not interpret.

### Identity

A shot's identity must survive the next version. Prefer, in order: a shot id in the editor's metadata, a unique clip name, and only then media plus source frames. Event numbers in an EDL are renumbered by every export and are not identity. When a name repeats (the same plate used twice), the reader suffixes it (`name#2`) and warns; ask the editorial department for unique names, because matching by media and overlapping source frames is a proposal that a reviewer must check.

## Lint the cut before building on it

`scripts/timecode_conform_lint.py FILE [--fps N] [--min-handle FRAMES] [--media RENDER --count-frames]` checks the cut itself, track by track:

- empty or inverted ranges; source before the start of the media or past its end (when the file records the media length);
- overlaps on a track (reported against a running maximum, so a clip nested inside another is not mistaken for a gap), and gaps on a video track that no explicit gap item accounts for;
- mixed timebases: 25 fps media in a 24 fps sequence plays at 0.96x unless it was retimed or frame-rate converted on purpose;
- retimes, and a speed field that disagrees with the ranges;
- transitions longer than either neighbour, and transitions that need more handle than the media has. The handle a transition needs depends on where it sits: an EDL dissolve starts at the cut and needs its whole length of tail on the outgoing clip; a transition centred on the cut needs half on each side;
- repeated clip names, markers outside the cut, audio ending at a different frame from picture, a start timecode that disagrees with the start frame.

`--min-handle N` warns where a clip has fewer than N frames of head or tail beyond what it uses. Say how many the destination needs: retimes need more at the slow end, transitions need their half-lengths, motion that eases in or out of a cut needs frames to settle in. Where the file does not record media length, the tool lists the handles it could not judge as NOT RUN rather than assuming enough.

`--media RENDER` (needs `ffprobe`; reported NOT RUN if none is found) compares a delivered file with the cut: frame rate, frame count (with `--count-frames`, which decodes), and start timecode. A render that is 18 frames longer than the cut is the previous version. A render one frame short or long is usually inclusive versus exclusive ends, or dropped handles.

The old flat contract `{"fps": 24, "clips": [{"id", "start_frame", "end_frame"}]}` is still read, with `end_frame` inclusive and fractional frames refused instead of truncated.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| Every cut a frame late or early | inclusive versus exclusive range, or a start timecode applied twice | one clip's in and out against the editor's own readout |
| Drift that grows through the cut | rounded rates (29.97 as 30), or per-shot rounding | rate as a fraction; cumulative rounding |
| Cuts land in the right place until the first minute, then slip two frames | drop-frame read as non-drop (or the reverse) | the separator and the `FCM:` line |
| A shot plays slightly slow or fast | media rate differs from the sequence rate | `mixed-timebase` finding |
| The wrong take shows up | matched by event number or by name that repeats | identity source in the inspect report |
| Dissolve pops at its ends | handle shorter than the transition needs | `transition-handle` finding |
| Media will not link | interchange references media, it does not carry it | resolve media paths separately and re-lint |
| Retime looks right in the editor but not in the turnover | an interchange format approximated a ramp as a constant | compare the speed at the start, middle and end of the shot |

## Live playback driven by timecode

When a show, installation or presentation plays a cut from timecode or a cue list, the editorial rules above still apply, and the playback system adds its own decisions. Name the authoritative clock (the timecode source, not each device's own timer) and the synchronisation tolerance in frames. Define each cue as a state with allowed transitions and priorities, so a late, early or doubled trigger has a defined result (ignore, retrigger, queue). Provide visible operator feedback of what is running, a manual override, a safe reset that returns to a known state, and a reconnect policy for lost sync. Then rehearse the normal path and the failure paths on the actual playback and display hardware, and measure latency and jitter there rather than on the editing machine. The speech and live-control specialists own the mechanics of the control system; here, keep the cue list tied to the cut version so a recut moves the cues (see `reconform-cut-diff-and-turnover.md`).

## Completion checks

- [ ] Frame rate (rational), drop or non-drop, start timecode and range convention are written down.
- [ ] The cut was read from the editor's file, not retyped, and the reader's notes were looked at.
- [ ] Shots have identities that survive a new version; repeated names were fixed or the matching was reviewed.
- [ ] Lint ran on the exact cut; handles are known or marked NOT RUN; retimes and rate mismatches were decided.
- [ ] Any delivered render was probed against the cut (rate, frames, start timecode), or marked NOT RUN.
- [ ] Rounding to a coarser timebase was done once, cumulatively, and compared with the decoded result.
