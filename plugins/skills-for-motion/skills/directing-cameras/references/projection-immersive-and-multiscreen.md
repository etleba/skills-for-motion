# Projection, Immersive and Multiscreen

> **Load when:** motion will be seen on physical surfaces rather than one screen: projection mapping, LED walls and volumes, domes, multi-screen canvases, installations, tracked or immersive viewpoints, or any work where architecture, audience position, seams or ambient light become part of the image.

## Contents

- What changes when the image becomes a place
- Survey the site
- Choose the spatial grammar
- Map content to surfaces
- Blend overlaps and treat seams
- Calibrate, version and recheck
- Judge at site scale from the viewing zones
- Real and virtual boundaries
- Composing across several screens
- Physical and environment-driven displays
- Live playback, sync and recovery
- Failure signatures
- Completion checks

## What changes when the image becomes a place

A composition that works on a monitor can fail on a building. There is no single frame: people stand in different places, some see the surface obliquely, some never see one side. Physical scale changes reading distance, so type and detail sized for a laptop vanish at 20 m. Projectors overlap, LED tiles have gaps, surfaces meet at corners, and every one of those boundaries can become the most visible thing in the piece. Ambient light lifts the blacks and flattens contrast. Several outputs must agree in geometry, colour and time.

Treat the site as part of the design input from the start, not as a delivery format. The rest of this reference turns that into measurements and decisions.

## Survey the site

Measure before designing anything that depends on the surface. Record each item in the venue file (`assets/projection-venue.schema.json`), so the mapping can be rebuilt.

- **Surfaces:** corner positions and extents in metres, from a laser measure, total station or photogrammetry, with the accuracy of the method. Note material, colour and reflectance; a dark brick wall needs more light than white render and swallows dark content. For curved or broken surfaces, measure enough points for a mesh.
- **Outputs:** projector model, brightness, throw ratio, lens shift and resolution, or LED pitch and module size; mounting positions and what they can reach. Record each output's signal-to-light response (sRGB or a power-law gamma) and its black level as a fraction of white.
- **Viewing zones:** where the audience will actually stand or move, at eye height, including the worst positions you still want to serve (the far edge of a plaza, the street corner, the balcony).
- **Occlusions:** trees, railings, signs, scaffold, and people standing in front of low surfaces.
- **Ambient and surround:** illuminance on the surface (lux) at show time, street lighting, light spill from neighbours, how dark the surround is.
- **Safety and access:** exits, beams crossing walkways, areas where projection must not hit (windows of occupied rooms, drivers' eyes).

## Choose the spatial grammar

Decide how motion relates to the architecture before animating:

- **Follow it:** content keyed to windows, ledges and edges, so the building appears to move, open or light from inside. Needs accurate feature registration, because a 5 cm error at a window frame reads as a mistake.
- **Contradict it:** an illusion that breaks the surface (the wall collapses, a hole opens). Works only from a range of viewpoints near the illusion's design point; everywhere else it shears.
- **Traverse it:** motion travels across surfaces or screens; plan where it crosses corners and seams so the crossing is part of the movement.
- **One field:** the surfaces act as one canvas; hide the architecture's structure under the image. Usually the weakest choice on articulated buildings.

Give each surface its own content rectangle in the content canvas (`content_rect` in the venue file) so viewing checks can find what lands where.

## Map content to surfaces

The mapping takes each content pixel to the output pixel that lights the matching point of the surface.

1. Write a test pattern at each output's native resolution with `scripts/projection_mapping.py pattern --width W --height H --image-out pattern.png`. It draws a grid, numbered markers whose output coordinates are in the report, a centre cross and the raster edge.
2. Project it and record correspondences: for each marker, the content coordinate it should show (a window corner, a ledge end). Measure at least 8 points spread over each output's coverage, not 4 clustered points; four points fit any planar map exactly and therefore reveal nothing about error.
3. Solve the maps with `scripts/projection_mapping.py homography venue.json`.
   - A planar surface takes a homography: a normalised linear solve, then a refinement that minimises the error measured on the output itself.
   - Set `ransac_px` for an output when some measurements may be wrong; points outside the threshold are rejected and listed so you can remeasure them rather than trust them.
   - A curved surface (dome, cylinder, column) takes a measured mesh: `mesh.rows` x `mesh.cols` `output_points` (row-major, top row first) over a regular grid of the content, optionally limited by `mesh.content_rect`. The script reports cells that fold over, which would mirror content (FAIL `mesh-fold`).
4. Read the report before rendering. Inlier residuals under about 1 output pixel mean the surface is as flat as the map assumes; a high residual on a planar map usually means the surface is not planar, so use a mesh. A `degenerate-points` failure means the points are nearly collinear.
5. Render each output with `scripts/projection_mapping.py warp venue.json --out-dir proj`. For every output pixel it computes where that pixel reads in the content (the inverse map) and samples the content there; pushing content pixels forward instead leaves holes and doubled pixels. It writes `output_<id>.png` (warped content times the blend mask, encoded for the output's response) and `content_map_<id>.npy` (the content coordinate behind every output pixel), which media servers and later checks can reuse. Look at the warped boundary (the output's edge falloff) and at local scale: content that is minified across part of the output aliases there, and magnified content softens.

Keystone stretch matters even when the geometry is right: where an output meets the surface steeply, its pixels cover more area, so that part is dimmer and softer. `check` reports the stretch per output and warns above `limits.max_keystone_stretch` (default 2.0; 1.6 is a stricter working value). When it warns, move the projector squarer to the surface or split the surface between outputs.

## Blend overlaps and treat seams

Where projectors overlap, their light adds. Blend so the sum equals the content everywhere.

- Run `scripts/projection_mapping.py blend venue.json --out-dir proj`. Each output's weight is its distance to its own raster edge raised to the `blend.exponent`, normalised across outputs, so weights sum to one and each output fades out towards its edge.
- Blending happens in linear light; each mask is stored encoded for its output's response. A ramp applied to encoded signal without the response produces a bright or dark band in the middle of the overlap.
- An exponent of 1 gives a linear ramp; 2 gives a smoother start and end, which hides small geometric errors better.
- Overlap width is a trade: 10 to 25 percent of an output's width hides small misregistration; narrower overlaps show every error, wider ones waste brightness and resolution.
- Black level adds in overlaps: two projectors' black is twice as bright. `blend` warns when outputs have a black level. Either lift the black outside the overlap to match (black-level compensation), or keep dark scenes and slow fades away from blends.
- Match colour across outputs (same model, white point and age where possible) before blending; a blend cannot hide two different whites.
- Surface edges (corners, ledges) are seams of a different kind: the image folds. Plan motion that turns the corner on purpose, and keep protected content (type, faces, data) off both blends and surface edges. `check` reports protected regions that cross a blend zone or surface edge.

Verify the whole chain with `scripts/projection_mapping.py check venue.json --outputs-dir proj`. It reports coverage gaps (content no output reaches), overlap, protected-region crossings, local pixel scale and keystone stretch, and a reconstruction: the delivered output images sampled back into content space and summed in linear light. A 99th-percentile error under `--recon-tolerance` (default 0.02, linear) means warp and blend agree; `--sample-step` (default 4 content pixels) sets how finely coverage is sampled. A larger error points at a wrong map, a mask built for a different calibration, or a wrong response. The reconstruction resamples the content twice, so one-pixel lines and type edges raise the 99th percentile even for a correct calibration: with a fine grid and type the same maps read 0.035 at the 99th percentile and 0.002 on average, and on smooth content 0.004. Read the mean and the 99th percentile together, look at where the error sits (a wrong map moves every edge; resampling error clusters on fine detail), and use smooth or low-contrast content when the question is whether the map is right.

## Calibrate, version and recheck

- Put a `calibration` block in the venue file (version, date, method) for every survey. Reports echo it, so outputs can be traced to the survey that made them.
- Keep the previous calibration's maps until the new one has been checked on site; a rollback is faster than a re-survey on show night.
- Projectors drift with heat, vibration and rigging changes. Recheck the pattern after warm-up (30 to 60 minutes), after any rig move and on each show day; re-solve when markers have moved by more than a pixel or two.
- Record which media server consumes the content maps and how (mesh, UV map, warp file); export in the format it accepts and confirm it reproduces the check images.

## Judge at site scale from the viewing zones

Judging from the mapping software's preview proves geometry only. Hierarchy, scale, contrast and motion must be judged from where people stand.

- Run `scripts/projection_mapping.py viewzones venue.json`. For each element (`elements` in the venue file: a content rectangle, its surface and its cap height in content pixels) and each viewing position, it reports the cap height's visual angle in arcminutes, the off-axis angle to the surface and the distance.
- Set `min_cap_height_arcmin` from the reading the piece needs. As a working guide, about 20 arcminutes reads comfortably at a glance and 10 is near the legibility floor for short words; these are design limits to state, not standards.
- Set `max_off_axis_deg` from the surface: LED walls typically shift colour and lose contrast beyond about 60 degrees (check the panel's stated viewing angle and look from the site's extreme positions); projection on matt surfaces dims gradually; glossy surfaces show hotspots.
- When an element fails from a zone, revise in this order: move it to a surface that zone faces, enlarge it, simplify it, or accept that zone does not read it and give that information elsewhere.
- Ambient light lifts blacks: dark tones and slow fades disappear under street light, and shallow value steps merge. Test dark content at the measured ambient, not in a dark studio. A dim surround also changes adaptation, so colours chosen on a monitor in a lit room look more saturated and darker tones look lighter on site.
- Large-field motion on architecture moves the audience's sense of the building itself. Fast pans, rotation and looming across a whole facade provoke discomfort the same way camera motion does; screen them with `spatial-comfort-and-accessibility.md` and give rest zones.
- Proof on the real output system or a calibrated mock-up at scale before claiming the work reads. A desktop preview cannot show brightness, scale, blend quality or viewing angle.

## Real and virtual boundaries

When a physical camera, a tracked viewer or a physical set meets virtual content (LED volumes, in-camera effects, CAVEs, head-tracked displays, projection that must look correct from one tracked position), prototype the coupled system, not the environment alone.

- **Off-axis frustum.** A screen viewed from a position that is not on its centre axis needs an asymmetric frustum. Give the screen's corners as a surface and the tracked eye positions as `tracked_eye`, then run `scripts/projection_mapping.py offaxis venue.json --surface ID`. It returns per sample the frustum extents at the near plane, the projection matrix, the view rotation and an equivalent physical lens (focal length and film offset). A centred camera at the same position draws the wrong perspective on the physical screen.
- **Shared rules across the boundary.** Physical and virtual parts must share scale, horizon height, vanishing direction, depth cues, colour and light direction. Write them in the worksheet and check them from the camera's or viewer's actual positions.
- **The seam.** Where the physical floor meets the screen, or a set piece meets the wall, the join gives the illusion away. Light it, dress it or put the camera where it cannot see it; test from the extremes of the camera's or audience's movement.
- **Latency.** Tracking to render to display takes time; a moving camera sees the virtual background lag. Measure it, keep camera moves inside what it tolerates, and choose a fallback when frame rate drops (simplified environment, locked-off camera).
- **Representative tracked views.** Review from the real tracked positions with the real lens, including the widest and closest the shot will use.
- **Freedom of movement.** Decide how far the camera or audience may move before the illusion breaks, and stage within it.

## Composing across several screens

- **Panorama** (one image across screens): plan bezels and gaps so they fall in quiet parts of the image, never through faces or type.
- **Independent panels:** give each a job and a priority; decide which panel leads, the entry order, and whether panels share motion or deliberately differ. Equal panels force the eye to scan without direction.
- **Synchronised contrast:** the same moment from different viewpoints, or before and after; the relation must be readable at the distance between screens: check it from the real viewing positions, and where both screens cannot be seen in one glance, cue the pair by matched framing, colour or timing.
- **Fields for roaming attention:** in spaces with no single front, compose local actions that each read alone, keep landmarks for orientation, and offset loop phases so screens do not pulse together. Walk the space and check that no position sees only noise.
- Sound placed at the screen where an event happens helps people find off-axis events; plan it with the image, start the sound no later than the event it points to, and check from the off-axis positions that people turn to the right screen.

## Physical and environment-driven displays

- **Cyclic physical displays** (zoetropes, strobed sculptures, slit-viewed drums): the illusion depends on observer position, the slit or strobe rate and registration of the phases. Prototype the optical and mechanical relation at small scale before building. Strobing above three flashes a second is acceptable only when the user has accepted the risk for a stated, warned context; mark the warning and the acceptance in the worksheet.
- **Environment-driven motion** (wind, light, crowd, sensors): test each viewing zone across the driver's operating range, under disturbance and with the drive lost. Decide what stays under control, what may vary, and what the piece shows when the driver stops.

## Live playback, sync and recovery

When several outputs play together, their clocks must agree: content crossing a blend or a seam between outputs that are a frame apart tears or doubles. For this Skill:

- record the sync tolerance the mapping needs (normally frame-locked outputs from one media server or genlocked servers), and test moving content across every blend at show frame rate;
- record in the worksheet who owns cue state, the authoritative clock, retriggering, manual override and recovery after a crash or reconnect; that design belongs to the interactive and realtime discipline, not to the mapping;
- rehearse the normal path and the failure paths on the real playback hardware, and check that the calibration survives a restart (the maps load, the outputs come back in the right order).

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Detail and type vanish on site | sized for a monitor, not for viewing distance | `viewzones`; enlarge, move or simplify |
| A bright or dark band across an overlap | blend applied without the output's response, or different whites | blend in linear light with the right `response`; match colour first |
| A lighter rectangle in dark scenes | black levels add in the overlap | black-level compensation or keep dark scenes off blends |
| Content slides at one edge only | a planar map on a non-planar surface, or a bad measurement | check residuals; RANSAC; mesh warp |
| Image mirrored in one region | mesh fold-over | fix the listed mesh points |
| Title broken across a corner or blend | protected content not planned against seams | `check`; move the title or the blend |
| Illusion works only from the centre | contradicting grammar with a single design point | restage for the zones, or accept and limit the audience area |
| LED background lags the camera | tracking-to-display latency | slow the camera, reduce latency, fall back to a lock-off |
| Moving content tears across outputs | outputs out of sync | frame-lock the outputs; retest at show rate |
| It looked right on the laptop | desktop preview treated as proof | proof on the output system or a scale mock-up |

## Completion checks

- [ ] The venue file holds measured surfaces, outputs (with response and black level), viewing zones, elements, ambient light and a calibration version.
- [ ] Every output's map has acceptable residuals, no folds and no rejected point left unremeasured.
- [ ] Blend masks and warped outputs come from the same calibration, and `check` shows full coverage and a small reconstruction error.
- [ ] Protected content clears blends and surface edges.
- [ ] Each element reads from the zones meant to read it, at the measured ambient light.
- [ ] For tracked or real/virtual work, the off-axis frustum, shared rules, seam and latency were checked from real positions.
- [ ] Sync and recovery have an owner and were rehearsed on the real hardware; anything not tested on site is reported NOT RUN.
