# Editorial rhythm workbench

Use it to set the shape of a sequence before polishing any shot. Generate the scaffold, then adjust it around the real reveals, reactions, jokes and information density.

## Shots

| Shot | Function (what it changes) | Image | Wanted length (s or frames) | Transition in, and the relation it keeps | Intensity 0 to 1 |
|---|---|---|---:|---|---:|
| | | | | | |

## Scaffold

- Pattern: even / accelerando / decelerando / pulse / arc
- Total length, frame rate, shortest shot allowed (frames):
- Shortest shot as a fraction of the longest (`--min-ratio`):
- Build: `scripts/editorial_motion_builder.py cut-rhythm --shots N --total S --pattern P --min-ratio R --fps F --min-frames M --output rhythm.json`

## Phrases and rests

- Arrivals, accents and sound hits (time and channel), with the rests they need (`rest_s`):
- Longest stretch allowed without a rest (`max_run_s`):
- Strongest events, and the quieter interval before each:

## Check

- `scripts/animatic_timing.py rhythm.json` (add `events`, `intended_pace`, `intensity` in the file): shot lengths, pace trend, cuts per minute, phrase map, dense runs, peak contrast, transitions.
- `scripts/staging_pattern_check.py frames/ --sheet sheet.png`: repeated staging and focal patterns.
- Animatic built and watched at speed: `scripts/editorial_motion_builder.py animatic ...`. What dragged, what rushed, what to retime:
