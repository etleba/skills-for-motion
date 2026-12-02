# Loops, Repetition and Handmade Variation

> **Load when:** authoring line boil or other deliberate handmade instability, closing a cycle (walk, run, idle, ambient, pattern), checking or repairing a loop seam, choosing a return frame or a cross-dissolve, coordinating several periods in one loop, or diagnosing a delivered loop that hitches, draws attention or breathes badly

## Line boil is authored, not applied

Line boil is a set of slightly different redraws of the same drawing, shown in a cycle. It reads as handmade energy only when four things are chosen:

| Control | What it is | Starting point to test | If wrong |
|---|---|---|---|
| Amplitude | how far points move, in delivered pixels | well under one line width to about a line width and a half; 95th-percentile displacement | too small: dead; too large: eyes, small type and contacts stop reading |
| Cadence | number of distinct drawings and how long each holds | three to six drawings, on twos or threes, matched to the cadence of the main action | two drawings read as flicker; a boil faster than the animation reads as noise |
| Spatial coherence | wavelength of the wobble | tens of pixels, so neighbouring marks move together | a short wavelength fizzes instead of wobbling |
| Focal hierarchy | what stays still | eyes, contacts, lettering and registration marks held; the periphery and secondary shapes boil more | the focus shimmers and the subject loses its anchor |

Make it with `line_boil.py make --input drawing.png --out-dir boil/ --frames 24 --drawings 3 --hold 2 --amplitude 1.2 --scale 40 --seed 1`. Each variant is warped by its own smooth random displacement field; `--anchor keep.png` (white keeps still, blurred into the field) holds the focal parts; `--texture paper.png` adds a grain layer that stays put unless `--texture-boil` is given; `--fps` sets the manifest rate. `--mode rigid` shifts and turns whole drawings by up to `--jitter` pixels and `--rotation` degrees: it reads as a shaking cut-out or a camera, not a line, so use it only for that. Bracket the controls (amplitude 0.5, 1, 2, 4 px, one at a time, everything else fixed) and judge at the delivered size and speed.

Tell designed boil from accidental movement with `line_boil.py measure --frames boil/ [--tile 32] [--min-ink 0.02]`. It removes the whole-frame shift between neighbours first (that is registration: peg, camera or scan drift) and then measures local shifts on tiles that hold ink: the boil amplitude, how coherent it is across the drawing, the hold cadence and the cycle length when the drawings repeat. A frame-wide shift larger than the local wobble is registration error, not boil: fix it with the registration tool, not the drawings. A boil that never repeats and has no coherence is noise from redrawing or capture. When the boil is redrawn by hand, trace over the previous pass on a light table (`onion_sheet.py onion`) and keep the redraw within the stated amplitude; each pass drifts otherwise. `line_boil.py series SPEC.json` gives the statistics of one sampled value through time (a mark's x, a line's width): mean, amplitude, RMS step, direction reversals and RMS second difference. Large high-contrast areas of boiling hatch can also flash; screen them (see the exposure reference).

## Make the cycle close

1. **Choose the period.** Write the cycle length in frames, and the phase of each component. A walk, an idle or a pattern is periodic when the picture and its speed at the last frame lead into the first.
2. **Coordinate the periods.** Every component must repeat within the cycle: the cycle length is a common multiple of the component periods (a body on 12 frames and hair on 8 close at 24). If the common multiple is too long, retune a component, or accept a longer or quasi-periodic loop on purpose. A boil of 3 drawings on twos repeats every 6 frames and closes a 24-frame cycle; a boil of 5 on twos (10 frames) does not, and the seam shows a boil jump.
3. **Gait cycles.** Plant each foot: during contact the foot moves backward at the ground speed (stride length over contact time), or on a treadmill background the background scrolls at that speed; sliding shows when they differ. Add the vertical bob (two per stride for a biped), the pelvis and shoulder counter-turn, the head stabilised against the body, and the follow-through of attached parts (hair, tail, cloth) offset in phase. Parts that run on their own unrelated periods look like separate animations. Measure the contact with `onion_sheet.py spacing --region x,y,w,h` on the foot: its step per frame in contact should equal the scroll speed.
4. **Check position and speed across the wrap.** `loop_seam.py check --frames dir/ --region x,y,w,h` reports every step including the wrap, classes the seam (repeated endpoint, pop, hold across the seam, ordinary), counts holds, and with `--region` on the moving subject reports its speed change at the wrap. A position that matches while the speed jumps still hitches: match the spacing of the last and first steps.
5. **Repeated endpoint.** If the last frame equals the first, the loop plays that picture twice. Drop the last frame, or the first.
6. **Hold across the seam.** Frames held at the end and at the start run together; trim one side so the hold is no longer than the holds inside the cycle.

## Close a cycle that does not return

| Problem | Fix | Tool |
|---|---|---|
| The action does return somewhere late in the shot | cut before the frame that matches the opening, so its next step continues the opening motion | `loop_seam.py return --frames dir/ --from 0.6 --top 5` ranks late frames by difference from the first frame and by whether their next step matches the opening step; take the presentation time from the exposure sheet or manifest by summing durations to that frame, and look at neighbouring motion, exposure and the story before cutting |
| The action never returns | redraw the last drawings toward the first | `onion_sheet.py onion` to overlay |
| Small drift or slow texture motion only | cross-dissolve the end into the start | `loop_seam.py dissolve --frames dir/ --overlap 6 --out-dir loop/` |
| A cut or hold can hide it | cover the seam with a hold, a smear or a cover shape | exposure sheet |

A cross-dissolve of the last N frames into the first N shortens the cycle by N frames and joins two consecutive original frames at the wrap. Choose the shortest overlap that hides the join, mix in linear light (`--space linear`) when the images are photographic, and inspect the dissolve itself: where the two pictures differ, drawn lines show twice. The report gives `crossfade_changed_share`; a high value (a panning background, a moving limb) means the dissolve will double structure, so use a cut on matching poses or redraw instead. Check alpha, luminance dips and texture motion through the seam, then run `check` again on the result.

## Repetition with a reason

A repeating decorative field (a border, a wallpaper, a tiled loop) can carry a story when each repeat changes one secondary clue: the pattern opens plain, a small contradiction accumulates across repeats, and the ending resolves it. Draw the base cycle once, list two or three clue elements, and give each its own schedule across the repeats. Test with and without the clues: if the clue-free version reads the same, the clue is invisible; if the clue is the first thing seen, the ornament has lost its job. Handmade variation across repeats (different boil drawings, a different crack) should also have a plan, so that no repeat is identical by accident and none differs by mistake.

## Diagnose the loop as delivered

Decode the delivered file to frames (ffmpeg or Pillow, keeping each frame's duration), then:

1. `loop_seam.py check` on the decoded frames: an encoder can add, drop or merge the frames that make the seam.
2. Read the holds list for active and held intervals at real timing, and look for a region meant to stay stable that changes (`--region`).
3. Watch several cycles in the real page or scene. A loop draws the eye at the same event every cycle; note the recurring focal event, and judge the repetition cost.
4. Change the loop by what you saw: shorten it, quieten the event, rephase it, stop it after some plays, or replace it with a still.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| A hitch each cycle | repeated endpoint, or a hold across the seam | `check`; drop the duplicate or trim the hold |
| A jolt at the wrap with matching positions | speed mismatch | `check --region`; match spacing across the wrap |
| Feet slide | contact speed differs from ground speed | measure the foot; fix the scroll or the drawings |
| Boil jumps once a cycle | boil period does not divide the cycle | change the number of drawings or the hold |
| The whole drawing shifts on a boil cycle | registration error read as boil | `measure`; register the frames |
| Double lines at a dissolve | moving contours during the overlap | shorter overlap, or redraw, or cut on a matching pose |

## Completion checks

- The cycle length and each component period are written down and agree.
- `check` reports an ordinary seam on the decoded delivered frames, with speed matched across the wrap.
- Boil amplitude, cadence, coherence and the held focal parts are stated and were measured.
- Several cycles were watched in context.
