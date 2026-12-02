# Narrative and editorial job worksheet

Fill this in for a real job. Delete the sections the job does not need. Run each script on the project's own input and build from its output; write down what no script covers.

## 1. The story

- Story question (a condition, an action, a consequence, in terms that can be seen):
- Subject, want, opposition, pivot, consequence:
- Viewer's question, and the least they must know before it makes sense:
- What changes from what to what:
- Where it plays (size, speed, sound on or off, repeats), and the access paths it needs (captions, description, text alternative, reduced motion):

## 2. Beats and what each one changes

| Beat | Kind | Change (from to) | Caused by (therefore or but) | Residue left | Facts the audience gets | Facts the subject gets |
|---|---|---|---|---|---|---|
| | | | | | | |

Run: `scripts/beat_sheet.py beats.json --output beats-report.json` (`assets/beat-sheet.schema.json`).
Beat timing with order, windows, holds and a total: `scripts/beat_constraint_solver.py constraints.json --fps 24 --total-ms 12000 --output solved.json` (`assets/beat-constraints.schema.json`).

## 3. Reveals, clues, words

| Item | Setup read before | Boundary (cut, turn, edge) | Turn | Hold after | Reading need and the rate used |
|---|---|---|---|---|---|
| | | | | | |

Run: `scripts/reading_time_check.py reading.json` (`assets/reading-check.schema.json`). Reading rate: ______ (audience, language, size), checked with viewers: yes / no.

## 4. Rhythm and structure

- Shot or panel plan, lengths, pace intended (accelerating, steady, building):
- Rests and the events they protect:
- Transitions, each with the relation it keeps:
- Repeated actions, motifs, grammar and where it breaks:
- Run: `scripts/animatic_timing.py shots.json` (or `--cut FILE`), `scripts/editorial_rhythm_lab.py --input beats.json`, `scripts/staging_pattern_check.py frames/ --sheet sheet.png`.

## 5. Continuity

- Entities, carriers, direction, residue that persists, deliberate breaks:
- Run: `scripts/continuity_matrix.py continuity.json` (`assets/continuity-sheet.schema.json`).

## 6. Build

- Animatic: `scripts/editorial_motion_builder.py animatic --input shots.json --output animatic.gif --video animatic.mp4`
- Reel: `scripts/editorial_motion_builder.py reel --input reel.json --output reel.gif` (repeat only if it loops)
- Storyboard sheet: `scripts/editorial_motion_builder.py storyboard --input-dir frames --output sheet.png --timing shots.json`
- Ending or loop check on the delivered frames: `scripts/loop_ending_audit.py --frames FILE --intent closure|seamless-loop|causal-loop|cliff`

## 7. The edit

- Cut version id: ______  Frame rate (exact): ______  Drop or non-drop: ______  Start timecode: ______  Range convention: end exclusive / inclusive
- Source file and format (EDL, OTIO, xmeml): ______  Read with: `scripts/edit_interchange.py inspect FILE --fps N`
- Lint: `scripts/timecode_conform_lint.py FILE --fps N --min-handle H --media RENDER --count-frames`
- Previous version and diff: `scripts/cut_diff.py diff OLD NEW --csv changes.csv`
- Owned work and its shots (`assets/owned-cues.schema.json`), migrated with `scripts/cut_diff.py migrate OLD NEW --cues cues.json --write-cues cues-new.json`:
- Cues that were clipped, split, rescaled, lost or orphaned, and what was done:
- Handles requested and rendered:

## 8. Checks run

| Check | Command or review | Result (PASS, WARN, FAIL, NOT RUN) | Where saved |
|---|---|---|---|
| | | | |

Viewed at real speed in the real surroundings: yes / no. Several cycles watched (loops): yes / no. Fresh viewer asked what changed and why: yes / no.

## 9. Delivery

- Files, names and cut version on each:
- Fallback and reduced-motion version, and the frame the poster comes from:
- Probe of the delivered render against the cut (rate, frames, start timecode):
- Not tested, and why:
