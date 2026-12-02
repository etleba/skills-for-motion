# Controlled Instability and Perturbation

> **Load when:** destabilising part of a motion on purpose (boiling edges, misregistered plates, timing wobble, crawling texture, scan structure, glitch), deciding how much, or judging whether roughness is style or error. Also when a generated clip drifts and the drift has to be bounded.

## The idea

Instability reads as authorship when it is patterned, bounded, related to the motion and kept off the focal subject. It reads as error when it is uncorrelated, unbounded, indifferent to what moves and everywhere at once. The difference is four properties, and each can be set and measured:

- **Pattern:** the instability repeats on a cadence and recurs, instead of being fresh noise every frame.
- **Amplitude:** it is large enough to see and small enough that what must be recognised still is.
- **Relation to the motion:** it follows speed, direction or contact, or is deliberately independent of them; it does not ignore the subject by accident.
- **Hierarchy:** the focal subject is steadier than the periphery, or steadier on the beats that matter.

Say which temporal coherence the work uses before adding any instability: tied to the object, to a reference frame, to the screen with tracking, redrawn by hand frame to frame, or deliberately unstable. Boil that is tied to the screen while the subject moves reads as a dirty window, not a drawn line.

A brief can reject stable identity on purpose, for example a title sequence where partial illegibility is the point. Then state it, choose acceptance criteria for that experiment, and stop at what the audience or a legal requirement needs: longer text, required credits and legal or guild requirements do not tolerate the degree of distress a short credit does.

## Procedure

1. **Name the axis and the anchor.** Choose one axis (edge, timing, registration, texture, scan structure, a frequency band, topology, palette) and write what stays fixed: silhouette, event order, rhythm, framing, material family, semantic state. If the thesis is "everything unstable", say so and skip to step 6.
2. **Choose the operator** from the table below and its parameters. Start with the cadence and the spatial scale, then the amplitude.
3. **Run the envelope on real frames.** `python instability_probe.py envelope --input frames/ --operator boil --seeds 1,2,3 --sheet env.png --diff`. Add `--protect-auto` to spare the moving subject, or `--protect mask.png` (white spared). On graphics or type over a flat colour, add `--background` with that colour, or a clean plate image: without it the subject is only what moves against the median of the frames, so on a mostly still frame every edge the operator moves counts as new subject and the silhouette and path checks fail at any amplitude. Use `--probe-scale 0.5` for a first pass on large frames; pixel amplitudes scale with it.
4. **Read the window.** The report gives the **visibility floor** (the smallest amplitude at which the change shows), the **failure edge** (the first amplitude at which an invariant breaks, and which one) and the **usable window** between them. No window means the instability only appears once something important has broken. Spare the subject, change the axis, or accept the break explicitly in the brief. Event timing is read from the subject's centroid path, so it needs a subject that travels: when the centroid barely moves, or the operator moves it about as much as the subject does, the reported shift is noise and can read several frames for a spatial operator that changes no timing at all. Treat an event-timing break on such a subject as unconfirmed, and step through the base and perturbed frames side by side before accepting it as the failure edge.
5. **Look at the sheet and then at the clip at speed.** The sheet's difference rows show where the instability lands. Watch the GIF from `--gifs-dir` at real size. Numbers locate the window; only watching says whether it reads as intended.
6. **Archive the reproducing state.** Each level carries operator, amplitude, seeds, parameters and the base sequence digest. Keep it with any anomaly worth developing. Render again from it when the base changes.
7. **Keep diversity.** Make many seeds and axes, then `python instability_probe.py cluster --input base/ --candidate A=a/ --candidate B=b/ --min-distance 0.15`: candidates that break an invariant are rejected, near-identical anomalies are grouped, and one of each kind is kept.
8. **Screen for flashing** before promoting anything with luminance change (see the viewing-conditions reference). The envelope fails a level that fails the screen.

## Axes and operators

| Axis | Operator | Amplitude means | Hold fixed | Typical parameters |
|---|---|---|---|---|
| Edge and form, line boil | `boil` | RMS displacement in px | silhouette, event timing | `lattice` (spatial scale, px), `cadence` (frames per new pattern), `period` (frames after which the pattern recurs) |
| Timing | `jitter-time` | largest offset in frames | order of events, path | `cadence`, `monotonic` |
| Registration, plates | `registration` | plate offset in px | faces, text, small gaps | `mode` constant or speed, `angle` |
| Scan structure, persistence | `scanline` | line darkness 0..1 | readable core of type | `pitch`, `duty`, `triad`, `persistence`, `interlace` |
| Frequency content | `spectral` | edit strength | framing, event order | `basis`, `mode`, `band`, `block` |
| Scale band | `pyramid` | gain change of one band | everything outside the band | `levels`, `band`, `period` |
| Smoothing | `diffuse` | iterations at the last frame | edges | `kappa`, `lam`, `evolve` |
| Spatial warp | `warp` | peak displacement in px | landmarks, occlusion policy | `kind`, `wavelength`, `border`, `landmarks` |
| Trails | `echo` | opacity of first echo | identity of the subject | `count`, `spacing`, `decay` |
| Digital damage | `glitch` | largest band shift in px | focal region | `bands`, `max_band`, `channel_shift`, `hold` |
| Figure and ground | `contour` | share of figure hidden | the contour | `texture`, `bar_height` |
| Speed marks | `motion-lines` | line length in per-frame travels | subject legibility | `density`, `life` |

`python instability_probe.py operators` lists every parameter with its default and a default amplitude ladder for each axis. Operators with a share-valued amplitude (scan lines, echo, contour, and the frequency cut modes) clamp it to 0..1.

## Decisions

**Cadence.** A new pattern on every frame reads as noise or electronic interference. A pattern held for two or three frames reads as redrawn. A short recurring set (a boil of three to six drawings repeated) reads as a signature. Use `period` so bounded noise recurs and a loop closes. `instability_probe.py` reads the cadence back from the frames, so a requested cadence of 3 can be confirmed as 3. Cadence is readable only where the base is still and textured; if the report gives None, the clip has nothing static to read it from.

**Spatial scale.** Displacement smooth over many line widths bends a line; displacement that changes within one line width tears it. Set `lattice` from the line width, not the frame size. The spatial low-frequency share in the report says which you made.

**Amplitude.** Compare amplitude with the thinnest feature that must survive. Misregistration larger than about half a stroke width of small type breaks the word; boil larger than the stroke breaks the line. Choose from the usable window, nearer its lower end for work that is read, nearer its upper end for work that is felt.

**Focal hierarchy.** Quieter on the focal subject, louder in the periphery, or quiet on the beat and loud between beats. `--protect-auto` covers the moving foreground with a small margin. Pixels displaced from just inside the mask can still leak out beside it, so protect the margin as well as the subject; a hard edge between protected and boiling regions can itself be visible, so soften it where it matters.

**Relation to motion.** Registration with `mode speed` separates plates in proportion to how fast the subject moves, which reads as motion; constant offset reads as a print or lens fault. Warp driven by a field that follows the subject reads as force; a field independent of it reads as atmosphere.

## Plate separation and small forms

Separate colour plates or hatching and offset them against depth, motion or print character, then protect what cannot survive separation: small faces, type, and the gaps that carry identity. Measure survival, not intention: the envelope's silhouette overlap and edge-structure correlation fall when a plate offset eats a counter or merges two letters. A separation that stays inside its window at the smallest delivered size is the one to keep.

## Imperfection belongs to a cause

Random noise is not a cure for a look that is too synthetic. Locate the imperfection where it would arise and implement it at that layer, so it stays coherent as things move:

| Cause | Where it arises | How it behaves | Operator to rehearse it |
|---|---|---|---|
| Construction | the object or drawing was made imperfectly | fixed to the object, identical on every view | `warp` with a field tied to the object, small amplitude |
| Application | brush, ink, print or paint | follows the stroke; varies per mark, not per frame | `boil` with long `cadence` and small `lattice` |
| Use | wear, scuffs, dirt | accumulates and persists | `echo` and `diffuse` evolving through the clip |
| Medium | film gate weave, CRT, tape, compression | global or scan-locked, same everywhere | `jitter-time`, `scanline`, `registration` constant |
| Capture | lens, shutter, sensor | tied to the screen and the camera | screen-space `warp` or `glitch`, off the subject |

A defect placed at the wrong layer is what looks fake: weave on a single object, or boil that ignores the camera.

## Long generated sequences

Over a long horizon a generated clip drifts: identity, support, lighting and camera path wander. Treat drift as an instability to bound.

1. Separate **static support** (what must not change), **dynamic regions** (what should move), **camera motion** and **control windows** (where prompts or constraints change).
2. Check early, middle and late checkpoints. `python animatic_strip.py drift --sequence clip/ --key 0=anchor0.png --key 60=anchor60.png` gives overlap, offset and scale at each key and the shortfall accumulated.
3. Measure drift only against the regions meant to stay still. Use a mask for them with `instability_probe.py apply --protect mask.png` to see how much change lands inside.
4. Keep intended flow apart from consistency: read `moving_s` and `motion_energy_mean` from `variant_sheet.py measure` beside the drift, so a clip that has simply frozen cannot score as stable.
5. Recover with the cheapest change that works: re-anchor with keyframes or identity references, add trajectory, depth or camera constraints, composite a stable support over the moving part, or generate shorter controlled segments and join them.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| Looks like interference | a new pattern every frame, no recurrence | raise `cadence`, set `period` |
| Looks like a dirty window | boil tied to the screen while the subject moves | tie the field to the subject or protect it |
| Subject melts | amplitude above the failure edge, or no protection | lower to the window; `--protect-auto` |
| Nothing shows | below the visibility floor | raise amplitude or change axis |
| Type becomes unreadable | offset or boil above the stroke | check the smallest size, reduce, protect |
| Flicker complaint | luminance change passed unscreened | run the flash screen; slow or shrink |
| Anomalies all alike | many seeds of one axis and amplitude | `cluster`, keep one of each kind |
| "Stable" clip does not move | consistency scored without a motion floor | report motion energy with drift |

## Completion checks

- [ ] The axis allowed to destabilise and the anchors are written down.
- [ ] The envelope was run on the real frames with several seeds, and the window is stated.
- [ ] The chosen amplitude lies inside the window, or the break is accepted in the brief.
- [ ] Cadence, spatial scale and focal treatment are chosen, not defaulted.
- [ ] The reproducing seeds and parameters are kept.
- [ ] The result was watched at real size and speed, and passed the flash screen.
