# Animatic and Editorial Rhythm

> **Load when:** building or judging a finite sequence before final production: ordering shots or panels, setting their lengths, shaping the rhythm of cuts, holds, accents and rests, assembling an animatic or a reel, comparing thumbnails, planning a cutdown, or checking that a sequence's timing suits what it must show. For the choice of transition and what carries across a cut, read `transitions-and-continuity-across-cuts.md`.

## An animatic is a timed prototype

An animatic is the sequence at its real length with rough pictures: boards or thumbnails held for their planned time, temp type, temp sound, the transitions that matter. It exists to answer questions that only time can answer: does the order read, does each beat have room, where does it drag, where is it too busy. It is not a list of intervals, and a spreadsheet of durations is not an animatic.

Build in this order: beat sheet to frame timing (`scripts/beat_sheet.py`, `scripts/beat_constraint_solver.py`), rough frames for each beat, assembly at the solved timing (`scripts/editorial_motion_builder.py animatic`), then watch at speed. Keep shots rough until the cut is stable; animating shots to completion before the edit settles throws the work away at the first reorder. Protect handles at both ends of every shot so a later retime or transition has frames to use.

`animatic --input shots.json --output out.gif [--video out.mp4] [--fps N] [--width W --height H] [--labels] [--loop] [--force]` takes shots (`assets/animatic-shots.schema.json`) with an `image` or a `frames_dir`, and a start and end, a duration or a frame count. Every edge is rounded once from exact time. A dissolve or dip occupies the head of the incoming shot, as in an editor, so lengths do not change. The GIF is read back and compared with the plan; an MP4 (needs ffmpeg, otherwise NOT RUN) is the frame-exact version, because GIF delays are whole centiseconds.

## Compare the thumbnails together, then at speed

A sequence reviewed one full-screen shot at a time hides its patterns: the same composition three times running, the eye parked on one spot, a run of centred frames. Lay all the thumbnails side by side, then play them at speed.

`scripts/staging_pattern_check.py FOLDER --sheet sheet.png [--repeat-corr 0.9] [--run-len 3] [--jump 0.35] [--focal-eps 0.08]` measures each frame's coarse tonal layout and its focal point (the strongest smoothed local contrast) and reports runs of near-identical layouts, the same layout recurring far apart, long jumps of the focal point between neighbours, a focal point that stays in one place, and frames that all put focus in the middle. The defaults suit thumbnails of a finished board. Lower `--repeat-corr` toward 0.8 for flat graphic work, where layouts that differ only in detail still read as the same staging; raise `--run-len` where a held series of similar frames is the style (a slow dialogue scene); lower `--jump` for fast cutting, where the eye has less time to travel; raise `--focal-eps` when the frames are small or noisy enough that the contrast centre wanders. The sheet marks focal points and outlines repeated runs. Read these as leads: contrast is not attention (a small bright object can win over a face), two similar layouts can be a deliberate rhyme, and a held focus can be a signature. Then change what is accidental: vary scale, angle, framing or tonal arrangement across a run, move the next focal point nearer to where the eye already is, or settle a repeated spot as the grammar on purpose. Check the result at sequence speed, not on the sheet.

When actual eye-tracking observations exist, compare intended and observed viewing order, time to the relevant fixation and dwell for a defined task and areas of interest. Check calibration and tracking quality, and read gaze beside comprehension and action: a fixation is not understanding, and a missing fixation can be a capture problem.

## Let boards and designed frames revise each other

Alternate between story boards and designed frames, so staging and the visual system change each other before finish. Draw the boards from the beat sheet; design two or three key frames properly; put them back into the cut at their real lengths; then see which qualities disappear. A frame whose strength depends on being held for three seconds is wasted at 0.4 s: redesign it for its screen time, or give it the time. A representative frame per beat is a drawing convention, not a rule that nothing moves inside a shot; say in the notes what the temporal unit is (a held pose, a move, a sustained shot with internal action). Boards alone are enough when the visual system is already fixed (a series episode, a brand template) and only the staging is open; designed frames cut straight into an animatic suit a short graphic piece with little staging to solve. Alternate when both are still moving.

For a still-derived sequence, annotate the still first: camera and subject paths, depth, what persists, where reveals and masks fall, where attention transfers. Then block the implied motion with separable layers. For photographs given depth by projection onto shallow geometry, constrain the camera move so parallax stays believable and choose footage timing that bridges a static image and fully active footage. For generated motion, author the start, end and key states and the spatial anchors from the beat sheet, state which attributes must stay fixed and which may change, place anchors where identity or meaning needs them, and inspect the actual sequence for drift or discontinuity between anchors; add or move conditioning if one span cannot hold.

## Map the rhythm of arrivals, accents and rests

Uniformly fast or uniformly dense editing is a rhythm problem, and a fix applied shot by shot will not find it. Put on one time axis: when information arrives, where the accents fall, the holds, the cuts, the transitions, the sound, the density and the intensity. Then adjust the phrasing: where it breathes, where it runs on, where the biggest event has a quiet interval to stand out of.

`scripts/animatic_timing.py SHOTS.json` (or `--cut FILE` to read a real EDL, OTIO or xmeml; `--fps`, `--track`) reports:

- shot lengths: average, median, shortest, longest, spread (coefficient of variation) and quartiles; and cuts per minute in sliding windows (`window_s`);
- pace trend: whether lengths shorten or lengthen across the piece (the natural-log change from start to end, with the ratio), against an `intended_pace` you state;
- the phrase map from `events` (arrivals, accents, sound hits; the cuts are added): phrases, rests of at least `rest_s`, time in rests, and the longest run without a rest (`max_run_s` flags it);
- density: shots with an authored `intensity`, long runs at or above `dense_intensity` with no lower interval (`dense_run_s`), and each peak's contrast against the stretch before it (`min_contrast`);
- transitions: any longer than the shots either side, any non-cut transition that names no `relation`, and a menu of different types;
- overlaps: shots and authored `motion` tracks swept for simultaneous activity, with the boundary rule stated (a start counts, an end does not; zero-length tracks are reported, not counted), peak overlap and the periods it occurs;
- total running time against `target_duration`, and every edge as frames at `fps`.

The thresholds are yours and are echoed in the report; the defaults only decide what is flagged. A sequence that is fast on purpose should say so (`uniform_cv`, `fast_median_s`). Track count measures neither attention nor render cost; use overlap periods to find where to look, then look.

`editorial_motion_builder.py cut-rhythm --shots N --total S --pattern even|accelerando|decelerando|pulse|arc --min-ratio R [--fps F --min-frames M] [--output FILE]` produces a scaffold of shot lengths from a pattern (frame-rounded cumulatively when `--fps` is given). It is a starting shape, not a design: re-time it around the real reveals, reactions, jokes and information density.

### Event patterns as a source of rhythm

When the rhythm comes from real events (a project's activity, sensor readings, a news timeline), look at more than one time window before translating it into motion: separate recurrence, long holds and bursts, and compare the recent interval with longer history, so a seasonal process is not read as permanent silence. When showing events as marks along a declared interval, show cadence, clustering and gaps; aggregate only when individual marks cannot be resolved; and keep "no event" distinct from "no observation". When accents are to be placed from sound, find candidate transients in an audio descriptor, then accept or reject each in context: separate the signed envelope difference from a positive onset strength, threshold it, take local peaks and enforce a minimum separation suited to the source so noise or a sustained texture does not retrigger one accent. The audio specialist owns detection; here the decision is whether a hit deserves a picture accent.

## Coordinate motion with the edit

- Motion into and out of a cut carries continuity; do not bring every shot to rest before the cut unless that is the style.
- Let sound lead or lag the picture across a cut (a J or L cut) where the next scene's sound should arrive before its picture, or a line should outlast its speaker. Decide, at each cut, whether sound and picture synchronise, anticipate, counterpoint or fall silent, by the relation intended, not by habit.
- Check blur and sampling at edges: a shutter or interpolation that behaves inside a shot can smear across a cut. Step through the frames either side of each cut; where motion blur, a frame blend or a retime's interpolation carries the other shot's image across the cut, end the effect on the cut frame.
- After any edit change, recompute everything downstream (see `reconform-cut-diff-and-turnover.md`), and keep the final timecode and timebase consistent with the interchange.

## Reels, exposure schedules and limited animation

`editorial_motion_builder.py reel --input reel.json --output reel.gif [--video reel.mp4] [--fps N] [--canvas WxH] [--force]` assembles stills and finished scenes (images, animated GIF/APNG/WebP, folders of frames) in order. Each item has a `path`, a `hold` (stills), and a `transition_in`; the file sets `repeat` and a `closing_transition`. Canvases are normalised to one size (items of a different aspect are padded and reported), and the closing transition from the last scene back to the first is built only when `repeat` is true, since a reel that does not repeat needs no return. Inspect the boundary between scenes, the end, and the final playback timing in the written file.

Write the timing as an explicit schedule: each state is a rendered image with a presentation interval; a hold sets an interval, an extension adds to it. Merge exposures that are truly unchanged, and check that the schedule is monotonic and that the total matches before export. Spend new drawings where the action needs them and hold or reuse the rest (separate mouth, face and body changes where useful); test that holds and swaps keep the intention and the spatial registration.

## Multi-panel, presentation and instructional timing

- **Concurrent panels** (split screens, walls of video): rank them. Decide which leads, their entry order, which move independently and which share motion, reading direction, which one the sound belongs to, how and when they converge, and when they reset. Equal panels all moving at once force uncontrolled scanning.
- **Small multiples versus a sequential reveal:** when the audience needs to compare, show the related views together with shared scale, units, ordering and local labels; a sequence makes them remember.
- **Presentation builds:** build the order of diagrams, labels and emphasis around the spoken explanation and who controls the advance (presenter, audience or a timer); rehearse the actual advance on the intended display; provide a coherent static version where the target cannot play the motion.
- **Instructional or explanatory animation:** divide it into meaningful segments the viewer can control, keep one coherent diagram, cue the relevant change in each segment, align narration with the exact event it explains, and provide replay and a static or transcript path. Then test it by asking the intended learner to predict, explain, distinguish or perform the concept, and revise cues, pacing, wording or representation where the answer is wrong.

## Cutdowns and versions

A shorter version is not the long one sped up. Find the smallest temporal action that still carries the identity or the point, and ask what recognition depends on: a late reveal, a characteristic order, a rhythm, a particular transformation. Keep that relation when shortening, and rebuild the short form around it; cutting off the defining event, or compressing everything equally, destroys it. Long openings, short stings and persistent identifiers need different staging around the shared signature.

## Judge at four scales

Evaluate a decision at the frame, the shot, the sequence and the recurring world. Follow what enters, develops and retires across them. A shot polished in isolation can weaken the sequence; a sequence-level rhythm can fail because one recurring cue never retires.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| Sequence feels breathless | uniform short shots, no rests | spread of shot lengths; phrase map rests |
| Climax does not land | the shots before it are as intense | density contrast; dense runs |
| Boards look varied but the cut looks samey | repeated staging | `staging_pattern_check.py` runs |
| Designed frame wasted in the cut | held far shorter than its design assumed | its real length in the animatic |
| Shot count is right but story is unclear | beats not ordered by cause | `beat_sheet.py` causal findings |
| Cutdown feels like fast-forward | defining relation lost | what recognition depended on |
| Reel jumps at its loop point | closing transition built when not needed, or missing when needed | `repeat` and `closing_transition` |
| GIF plays at the wrong speed | delays under 20 ms raised by browsers, or centisecond rounding | read-back timing; MP4 |
| Overlap report busy but sequence reads fine | track count is not attention | look at the overlap periods at speed |

## Completion checks

- [ ] The animatic was built from solved frame timing and watched at speed, not only scrubbed.
- [ ] Thumbnails were compared together; repeated staging and focal patterns were changed or accepted on purpose.
- [ ] Arrivals, accents, holds, cuts, sound and density were mapped; rests exist where the key events need them.
- [ ] Shot-length statistics and pace trend match the intended build.
- [ ] Transitions each name the relation they keep, or are cuts.
- [ ] Timing is written as an explicit schedule and read back from the written file.
- [ ] Cutdowns keep the defining relation of the long form.
