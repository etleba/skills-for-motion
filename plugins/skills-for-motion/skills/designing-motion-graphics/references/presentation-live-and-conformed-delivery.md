# Presentation, live and conformed delivery

> **Load when:** the graphics are driven by a person or a system rather than a fixed render: presenter builds, learner-controlled segments, live show or playback control, an edit that changes after motion was authored, or content mapped onto a physical surface.

## Contents
- Presenter builds
- Learner-controlled segments
- Live show and playback control
- Conforming motion to a changed edit
- Physical surfaces and installations
- Failure signatures
- Completion checks

## Presenter builds

A build coordinates the order of diagrams, labels and emphasis around spoken explanation and presenter or audience control. It must be usable while presenting, and understandable without any motion the target cannot play.

1. Write the builds in order. Each has an advance mode (`click`, `with-previous`, `after-previous` or `timed` with an `at` time), a delay and duration, the elements it shows and hides, what must be visible afterwards, and the words spoken against it.
2. Declare dependencies: a label may not appear before the element it names.
3. Rehearse the real advance sequence on the real display and note the click times.
4. Run `python scripts/track_timeline.py builds builds.json --wpm 150 --max-new 3`. The input is `{"builds": [{"id": "axis", "advance": "click", "duration": 0.5, "shows": ["axis"], "narration_words": 14, "required": ["axis"]}], "depends_on": {"label": ["axis"]}, "click_times": [2.0, 6.5]}`. It resolves absolute times, lists the visible set after every advance (each one is a static frame to print or fall back to), and reports builds that hide what was never shown, show something before its target, add more than three elements to one click, animate longer than the line takes to say at the given pace, or leave a required element out of its static frame.
5. Supply a coherent static version for any delivery that cannot play the motion, built from those static states, and check that every one carries its message on its own.

Click-driven and self-running variants need different timing: a click leaves the presenter in control, so never let a build wait for a second click to finish a thought; a timed build must survive being a second late. Use only animation features the presentation software and the export format support.

## Learner-controlled segments

For an animated explanation, divide it into meaningful segments the learner controls, keep one coherent diagram across them, cue the relevant change inside each segment, provide replay and an intelligible static or transcript path, and align the narration with the exact event it explains so the learner does not chase two channels. The same `builds` file describes the segments (`advance: click` per segment, `narration_words` per line, `required` elements per static state); run it and read the static states as the transcript-equivalent path.

## Live show and playback control

Treat live playback as a recoverable temporal system, not a long render.

- **Cues**: define each cue's states, transitions, guards and priorities, so what happens to an overlapping cue is decided in advance.
- **Clock**: choose the authoritative clock or timecode and the synchronisation tolerance.
- **Triggers**: specify early, late and double triggers, and retrigger and idempotency behaviour (a repeated go on the same cue must not restart it from a wrong state).
- **Operator**: give visible feedback about state, a manual override, a safe reset and a reconnect policy.
- **Rehearsal**: rehearse the normal path and the failure paths on the actual playback and display hardware, measuring latency and jitter, not on a laptop standing in for it.

Describe the cues as timed events and run `python scripts/track_timeline.py sweep cues.json --boundary closed` to see which overlap, and `groups` to see which will read as one. A cue sheet that cannot be restarted at any point from its stored state is not live-safe.

## Conforming motion to a changed edit

When the picture edit changes after graphics, motion and cues were authored, preserve their intent through the change:

1. Establish exact cut identity and version, and the timebase: rational frame rate, drop-frame or non-drop, and whether ranges include their last frame.
2. Establish what each clip references: media, handles, and a stable clip identity that owned motion can attach to.
3. Compare the old and new cut as operations on clips: trim, move, slip, retime, replacement, insert, remove.
4. Migrate owned motion and cues to the right frames, following the source frame they were tied to; report what falls outside the new clip.
5. Turn over, and verify boundary frames, handles, burn-ins and colour and audio assumptions against the exact conformed cut.

`python scripts/track_timeline.py conform edit.json` takes `{"fps": 24 | [30000, 1001], "drop_frame": false, "range": "exclusive", "old": [clips], "new": [clips], "cues": [{"id": "lt1", "owner": "A", "offset": 30, "length": 24}]}` with clips as `{id, record_in, record_out, source, source_in, source_out}`. It classifies each clip (unchanged, move, slip, trim head, trim tail, retime, replacement, removed, inserted), prints timecodes in the stated timebase (drop-frame skips frame numbers, never frames), moves each cue with its source frame, and fails on a cue whose clip was removed or whose source frame is no longer inside the clip; a cue that runs past its clip is truncated and warned. Retimes and replacements are warnings: owned motion must be rescaled or re-authored, not only moved. It handles the arithmetic; a person decides what to do with each loss.

## Physical surfaces and installations

To map authored moving content onto a measured surface, survey the surface geometry, the output devices, the viewing zones, occlusions and ambient conditions; define the content-to-surface coordinate mapping; calibrate and version the warp, blend and seam treatment; then judge hierarchy, scale and motion from representative site viewpoints on the actual output system. Record the calibration and output assumptions needed to rebuild the mapped result, because the next calibration will differ.

Inspect projected or installed motion from the real viewing positions on the real surface under the expected ambient light, and revise information scale, contrast or placement when the physical presentation removes cues. For size, work from visual angle, 2 x atan(height / (2 x distance)), and set the target angle from a test on site, then convert it to pixels with the surface's pixel pitch. Keep content out of occluded and seam zones, and check the safe region of each output with `python scripts/frame_safe_area.py scene.json` using the surface's own frame and safe area.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Presenter waits for an animation | animation longer than the line | shorten, or move it to `with-previous` |
| Label shows before its target | missing dependency | add `depends_on`; reorder |
| Static handout is incomplete | builds never rendered as states | check `required` for each static state |
| A cue lands on the wrong shot after a re-cut | cue tied to record time | tie it to the source frame and run `conform` |
| Timecode off by seconds over an hour | drop-frame ignored | state the timebase and use drop-frame labels |
| Live show double-fires a cue | no idempotency rule | define retrigger behaviour and test it |
| Installed content unreadable | screen-native scale | revise scale and contrast from site viewpoints |

## Completion checks

- [ ] Builds have rehearsed click times, dependencies and a complete static state after each advance.
- [ ] Live cues have a clock, tolerances, retrigger rules and a rehearsed failure path on the real hardware.
- [ ] Every owned cue was migrated against the exact conformed cut and losses were handled.
- [ ] Mapped content was judged from site viewpoints, and calibration assumptions were recorded.
