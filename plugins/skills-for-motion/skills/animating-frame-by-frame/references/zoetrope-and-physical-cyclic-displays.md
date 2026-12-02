# Zoetropes and Physical Cyclic Displays

> **Load when:** planning or building a screenless cyclic animation display (zoetrope, phenakistoscope, praxinoscope, strobe zoetrope with turntable models, or a work driven by wind, water or light), laying out and printing its strips or discs, choosing slit width and strobe pulse, or deciding whether strobed physical work is acceptable for a venue and audience

## Flashing comes first

A slit or strobe viewer flashes once per view, which at 12 views a second is 12 flashes a second, far above three. Photosensitive reactions are most likely at about 15 to 25 flashes a second, the range most drive rates sit in. Flashing above three a second is FORBIDDEN for the general case; a slit or strobe flashes the whole view, so the area limit in the root's constraint 3 is always exceeded. Strobed physical work is allowed only for a stated, warned context: name the venue and audience, give a warning at the point of viewing, make viewing opt-in, and keep an unstrobed way to see the work (a praxinoscope, or a video screened for flashing). The plan command enforces it: `zoetrope_layout.py plan` FAILs above three flashes a second unless `--warned-context "gallery: posted strobe warning, opt-in viewing, unstrobed video beside it"` is given, and then reports WARN `strobe-in-warned-context`. A context the user has not accepted is not a stated context. Where no such context exists, build a praxinoscope or show the cycle as video and screen it with `flicker_flash.py flash`.

## Choose the device

| Device | How it shows the cycle | Light and flash | Choose when |
|---|---|---|---|
| Zoetrope | a drum with slits, the strip inside, viewed through the slits | dim; flashes once per slit | a hand-turned object, a classroom or gallery piece |
| Phenakistoscope | a disc with slits at the rim, viewed in a mirror | dim; flashes once per slit | a small, personal, printable piece |
| Praxinoscope | a drum with a ring of mirrors at half the strip's radius, no slits | brighter; no strobing | the work must be comfortable to watch for longer, or no warned context exists |
| Strobe zoetrope | models on a turntable lit by a strobe locked to the step | a short pulse once per model step | 3D figures, an installation |

## Plan the numbers

Run `zoetrope_layout.py plan --device zoetrope --frames 12 --fps 12 --diameter-mm 300 --shutter 0.15`. For a zoetrope or phenakistoscope it gives the turning speed (revolutions per second is views per second divided by slits), the strip length, the frame pitch, the slit width for the chosen shutter fraction, and what the figure does:

- slits equal to frames: the figure stays in place;
- slits one more or one fewer than frames: the figure walks round the drum, one pitch per slit, which suits a walking or running cycle that should travel;
- any other count: the figure jumps by several pitches per view and breaks up (the tool warns).

Under about 8 views a second the views read as separate pictures, not movement: turn faster or draw more frames. For a strobe zoetrope give `--radius-mm` and `--max-blur-mm`; the plan returns the rim speed, the longest pulse that keeps blur under the limit and the duty cycle. The strobe must be locked to the turntable, one flash per model step, from an encoder or a synchronised controller; a free-running strobe drifts and the figures crawl.

**The slit is a shutter.** Each view integrates over the time the slit is open, and the blur on the strip equals the slit width, because the strip moves one pitch between slits. A narrower slit (`--shutter` as a fraction of the slit pitch; start between 0.05 and 0.15) gives a crisper picture and less light; above 0.25 each view smears into the next and the tool warns. The same reasoning sets a strobe pulse: blur is rim speed times pulse length. When a cycle is simulated or shown as video, a short shutter interval needs subframe sampling of the motion, averaged over the interval, rather than a single frame; a hand-drawn strip simply has to be drawn for the blur it will have.

## Draw the cycle

1. Draw a true loop: the last drawing leads into the first, with no repeated endpoint (see the loops reference), and the same registration in every cell: ground line, scale and margins fixed so the figure does not bounce by accident.
2. Make the figure large and simple enough to read through a slit at the viewing distance; the slit removes most of the light, so contrast should be high.
3. Lay out the strip: `zoetrope_layout.py strip --frames cycle/ --output strip.png --diameter-mm 300 --band-mm 40 --dpi 300 --tab-mm 10` fits each frame into a cell of one pitch by the band height, with cutting ticks at the cell edges, small frame numbers and an optional glue tab; it stores the dpi and embeds an sRGB profile when Pillow can make one. For a disc, `zoetrope_layout.py disc --frames cycle/ --output disc.png --diameter-mm 280 [--slits N] --dpi 300` turns each frame so its top faces outward and mirrors it (it is seen reflected), puts the slits at the rim between them, frame 1 at the top and the rest anticlockwise; spinning the disc clockwise, seen from the picture side, plays the cycle forward.

## Print it correctly

Print at 100 per cent scale and check one pitch against a ruler before cutting. Render the frames at the cell size times the printing resolution (300 dpi for a piece held at arm's length) so the print is not upscaled. Use the embedded profile with the printer's colour handling set explicitly, and soft-proof or test-print one strip at scale before a run. Use paper that does not curl, an ink that is dark enough to read through a slit, and a matt finish: gloss throws reflections into the viewer's eye.

## Prototype before you scale

A plan is arithmetic; the optics need a built prototype seen from the real viewing position. Make a paper drum or card disc with the same slit proportions, and turn it at the planned speed. A figure that wobbles in place means uneven slit or frame pitch or a drum that is out of true; a figure that creeps round means the slit count and frame count differ and were not meant to; a dim image means the slit is too narrow for the light. Judge from the position the audience will use. A video of the prototype does not reproduce the scale, the viewpoint, the viewer's body position or the reflected light, and a phone camera's frame rate can alias the slit rate, so it cannot verify the installation: inspect the intended venue and viewing condition. Treat any motorised build as a machine: guard the moving parts, balance them, and test at the planned rpm before anyone stands close.

## A work driven by the environment

When the drive is wind, water, sun or a passer-by, identify what the driver changes: the cycle rate, the lighting, the viewer's experience. Test the operating range (the slowest drive at which the illusion still holds, usually about 8 views a second, and the fastest at which the strip is safe), the disturbances (gusts, shadows, a crowd) and the loss of drive (what the work shows when it stops, and whether that is a still you chose). Decide what must stay controllable (a governor or gear that keeps the rate in range) and what may vary on purpose. The planning numbers above apply at every speed in the range. Use the actual geometry, the supports and the operating limits of the site; a description of someone else's installation is not a build specification.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| The figure jumps and breaks up | slit count is not the frame count, or off by more than one | set slits to frames (or frames plus or minus one) |
| Smeared, soft pictures | slit too wide | narrow it, add light |
| Very dim | slit too narrow, or paper too dark | widen slightly, use brighter light, higher contrast |
| The figure bounces | registration not fixed between cells | fix ground line and margins; reprint |
| The loop hitches once a revolution | repeated endpoint | draw so the last leads into the first |
| Strip does not meet at the join | print scale wrong | check one pitch with a ruler; reprint at 100 per cent |
| Plan FAILs on strobe-flash-rate | flashing above three a second with no warned context | state the context, or use a praxinoscope or video |

## Completion checks

- The flashing context is stated and warned, or the build does not strobe.
- `zoetrope_layout.py plan` was run with the real frame count, rate and diameter, and its slit and rpm figures were used.
- The cycle is a true loop with fixed registration, and a prototype was viewed from the real position.
- The print was checked at 100 per cent scale against a ruler.
