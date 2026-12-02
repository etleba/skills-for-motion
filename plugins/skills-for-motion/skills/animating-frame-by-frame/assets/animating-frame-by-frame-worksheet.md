# Frame-by-Frame and Mixed-Media Worksheet

Fill this in for one shot or sequence. Leave a line blank rather than guessing: a blank is a question to answer before the work goes on.

## 1. The shot

- What the viewer should understand or feel, in one sentence:
- Where it plays (screen, projection, print, a physical display), at what size and how often it repeats:
- Source material: drawings, captures, plates, reference footage, existing sound or edit:
- Delivery: formats, canvas, frame rate, alpha, length, loop or one-way:

## 2. Cadence and exposure

- Frame rate and shooting rate (ones, twos, threes; `step` in the capture plan):
- Columns on the exposure sheet (layer, what it carries, its cadence):
- Keys, breakdowns and accents, with frames:
- Holds and why (reading, tension, impact, a settle):
- Command: `python scripts/exposure_sheet.py check SHEET.json` and result:
- Command: `python scripts/exposure_sheet.py render SHEET.json --out-dir frames/`:

## 3. How the drawings or captures are made

- Pose-first, straight-ahead or hybrid, and why:
- Frame budget by segment, if it was an open question: `python scripts/inbetween_optimizer.py plan.json --output allocation.json`
- Physical capture (leave blank if drawn): camera, lens, focus, locked settings, lights, stage geometry, grey card and registration regions, replacement inventory, plan file:
- Capture audit: `python scripts/capture_check.py audit --frames ... --plan plan.json` and result:
- Registration: `python scripts/frame_registration.py measure --frames ... --region x,y,w,h ...`; kept (trend) or removed (jitter):
- Flicker: `python scripts/flicker_flash.py measure ...` / `correct ...` with splits at:

## 4. Line, edge and material

- What each kind of boundary is for, and the one rule per kind (weight driver, outline from the surface, lost and broken edges):
- Marks assigned to: form / light / object / camera:
- Boil or handmade variation: amplitude, cadence, coherence, held parts, cycle length: `python scripts/line_boil.py make ...` / `measure ...`
- Texture bands kept, and the cause of each imperfection:

## 5. Combination and layers

- Why these media are together, and the rule on each axis (edge, depth, scale, texture, crop, colour, transition):
- Layer that owns each cue:
- Rotoscope, mattes or painted light: `python scripts/roto_shapes.py build ...`; `python scripts/scan_cleanup.py lines|guide ...`:
- Composite space (encoded or linear) and order of operations:
- Effects drawn by hand (motion lines, inked shade, displacement, break):

## 6. Loops and physical displays

- Cycle length and each component period; seam result: `python scripts/loop_seam.py check --frames ... [--region ...]`:
- Return frame or cross-dissolve: `python scripts/loop_seam.py return|dissolve ...`:
- Zoetrope, disc or strobe: `python scripts/zoetrope_layout.py plan ...`; flashing context stated and warned, or no strobing:

## 7. Delivery

- Manifest: `python scripts/frame_manifest.py collect|validate|inspect ...`
- Encode: `python scripts/sequence_encode.py encode ... --output ...` and the decoded read-back (frames, delays, total time, loops, worst error):
- Palette frames named for rare states, matte colour, dither:
- Flash screen: `python scripts/flicker_flash.py flash ...` result:
- Timing read back against the sheet: `python scripts/exposure_sheet.py read --frames ... --against SHEET.json`:

## 8. Checks and what was not run

| Check | Result (PASS / WARN / FAIL / NOT RUN) | Where the receipt is |
|---|---|---|
| Watched at real speed, with and without each deliberate hold |  |  |
| Judged at delivered size |  |  |
| Reduced-motion or still equivalent |  |  |
| Seam on the decoded delivered file |  |  |

- Not tested (devices, venues, hosts, people):
- Files handed over (frames, sheet, manifest, plan, shapes, mapping, logs, reference photographs):
