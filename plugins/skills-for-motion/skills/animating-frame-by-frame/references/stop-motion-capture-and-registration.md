# Stop-Motion Capture and Registration

> **Load when:** planning or shooting a physical frame-by-frame shot (puppets, cut-outs, clay, drawing under camera, pixilation), auditing captures for exposure, focus, numbering and camera-setting drift, measuring registration against the movement you meant, correcting flicker, or preparing captured frames for compositing, including the camera, lens and set-geometry facts a later composite needs

## Plan the shoot before the first frame

Write the plan down; it becomes the input of `capture_check.py` (checked against `assets/capture-registration.schema.json`).

1. **Playback cadence.** Decide the playback rate and whether each capture is one frame or two (shooting on twos halves the captures and sets `step: 2` in the plan). Decide the shot length and the expected number of captures.
2. **Exposure and replacement states.** List the poses, mouth and hand sets, replacement parts and holds you will shoot, and which captures intentionally repeat the previous picture (`intended_repeats`).
3. **Camera.** Manual exposure, aperture, ISO and white balance; focus locked (and taped); autofocus, auto-ISO, auto white balance and stabilisation off; one lens at one focal length; a remote or tethered trigger; the highest-quality files the camera writes. Put the settings that must not change in `locked_settings`.
4. **Light.** Steady, flicker-free sources (DC or high-frequency lamps, not mains-dimmed tungsten or fluorescent tubes); daylight blocked or the shoot kept short; stands and cables fixed. Mark the stand feet and lamp positions on the floor.
5. **Stage geometry.** Fix the camera and set to a base. Measure and record the camera height, distance and angle, the lens, the focus distance and the set's marked positions; photograph the layout. A later composite needs these (see below).
6. **Reference regions.** Put a grey card in frame (a static, evenly lit patch that never clips) and a focus target (textured, in-focus detail). Put registration marks where nothing passes in front of them: a peg bar, crosses on the table, a corner of the set. Record their rectangles as `reference_region`, `focus_region` and `registration_regions` (x, y, width, height in pixels of the captured frame).
7. **Calibration shots.** Before the real shoot, shoot a short test: the longest move, the most extreme pose, and ten captures with nothing changed. The ten still captures are the noise floor: whatever flicker, drift and softness they show is what the rig produces by itself, so anything the real shot shows beyond it is real.
8. **Prototype the timing first.** Time the reading order, the anticipation and the payoff of any reveal with a rough version (a drawn animatic, a stand-in puppet shot on twos) before committing camera time. Choose practical or digital for each effect by whether it can hit the reveal repeatably; if the practical effect cannot hit its time, do it digitally.
9. **Staging and screen direction.** Draw the action axis on the set plan and mark the camera positions on each side. Keep the subject's direction and eyelines consistent between set-ups, or re-establish them on purpose when the camera crosses the axis; check the pairs of cut frames, not the plan.
10. **Reference to keep.** Save a grey-card frame at the start of each set-up, a photo of the lamp and stand layout, the lens and focus record, a pose reference still for each replacement, and a shooting log of anything changed. They are what lets you diagnose flicker and continuity errors and what lets a reshoot match.

## Audit while shooting

Run `capture_check.py audit --frames captures/ --pattern "*.jpg" --plan plan.json --output audit.json` after every set-up, not after the shoot. It reads every capture and reports:

- **numbering**: gaps against the plan's step, numbers claimed by two files, the expected count;
- **camera settings** from EXIF: any that change between captures, and automatic exposure or white balance left on, the usual cause of flicker;
- **size**: every capture must match the first;
- **exposure**: each frame's level in stops over the reference region (a trimmed mean of linear luminance) and its steps between frames (a warning past 0.1 stop with a reference region, 0.2 for the whole frame; set `max_exposure_step_stops` in the plan), plus per-channel drift of the reference (white balance creeping with warming lamps or daylight);
- **focus**: the variance of the Laplacian over the focus region against the shot's median; softer than `max_sharpness_drop` (default 0.3) flags a slipped lens or a knock;
- **misfires**: black or blown-out captures; **repeats**: near-identical neighbours that the plan does not list as intended (a double trigger, or a pose not moved).

`capture_check.py list FRAMES.json` is the older check of a list of frame numbers alone: duplicates and missing numbers; fractional numbers are refused. Fix a failure at the source: reshoot the frame, fix the setting, replace the lamp. Software correction is for what remains.

## Measure registration, then decide what to keep

Registration is what should stay still: the table, the set, the artwork, the peg bar. The subject moves, and that movement is not an error.

1. Run `frame_registration.py measure --frames captures/ --pattern "*.jpg" --region x,y,w,h --region x,y,w,h --output registration.json` with regions that nothing crosses. Each region is matched against the reference frame (`--reference`, default the first) with phase correlation, refined below a pixel by a brightness-normalised gradient fit, so exposure flicker does not bias it. One region gives a translation; two or more give rotation and scale as well. For drawn or printed marks use `frame_registration.py marks ... --polarity dark|bright`, which tracks the centroid of the largest blob in each region (peg holes, crosses). `frame_registration.py points SPEC.json` compares positions you already have (from another tracker, or measured by hand) with the first frame and a tolerance; the tolerance may not be negative.
2. Read the report. Each motion channel is split into a slow trend (a straight line fitted over `--window` frames: creep, sag, a thermal drift or a deliberate camera move) and jitter (what remains: a loose peg, a knock, handheld capture), and sudden lasting jumps are reported as bumps (the rig was knocked at that frame). A frame whose match is well below the shot's typical match is flagged: something crossed the region or its light changed, and its value is not reliable. A low typical match means the region has too little texture; add a mark.
3. Decide per cause. A bump means the frames after it are a separate run: re-shoot from there or align them as another run. Jitter is accidental unless it is the look. A trend is either wanted (a move) or not (sag).
4. Run `frame_registration.py align --frames captures/ --out-dir aligned/ --transforms registration.json --mode jitter` to remove only the jitter and keep the trend, so an intended move or a deliberate handmade wobble survives; `--mode full` registers everything to the reference. It resamples every frame by the measured motion (`--order 3` cubic, which keeps sharpness steady; `--order 1` softens each frame by a different amount), writes the per-frame matrix it applied (`registration.json` beside the frames, so the step can be undone or redone) and reports the border each frame now needs cropped or filled (`--fill edge|black|transparent`). Measure again on the aligned frames: the declared regions should now sit still.

Registration marks do not exist on every set. Match features instead when the set has texture but no marks: find corners or blobs, estimate the transform robustly (so the moving subject is rejected as outliers), and look at the inliers, the residual pattern and the regions the model cannot align. A rigid model fails on cloth and flexible sets. Where a long straight edge crosses the frame (a peg bar, a table edge, a horizon), detect it (a Hough line fit, or `scan_cleanup.py guide` edges plus a line fit) and track its angle: it gives camera roll more precisely than two small regions can. When the camera looked at a drawing board or a photographed page at an angle, four corner correspondences give a projective correction (eight degrees of freedom); use an affine transform (six) when the camera was parallel and only rotated, scaled or sheared. Warp by inverse sampling, then check the warped boundary and scale. `frame_registration.py` fits a similarity (translation, rotation, scale); use another tool for a perspective warp and run the rest here.

## Correct flicker after the source is fixed

Run `flicker_flash.py measure --frames aligned/ --region x,y,w,h` over the grey card (otherwise it uses pixels that are unclipped and above black in every frame) to get each frame's level in stops, the steps, the jitter and the frames that jump most. Then `flicker_flash.py correct --frames aligned/ --out-dir level/ --window 9 --target trend --region x,y,w,h --split 20,45`: one gain per frame in linear light brings each frame to a straight line through its neighbours, so slow changes and ramps are kept, and `--split` starts a new run at a lighting cue or a cut so an intended change is not smoothed. It writes the frames, decodes them and measures again. Two things it reports are signals, not nuisances: runs of frames all pushed the same way (a real change shorter than the window, which the correction is flattening) and a reference region that something passes in front of. Use `--channel rgb` when the colour of the light drifts.

## Hand the frames on

Give the compositor aligned or unaligned frames as agreed, plus: the registration file, the capture log, the lens and focus record, the geometry measurements and the grey-card frames. If CG or drawn elements will be added, they must share the plate's projection: record the focal length and sensor, check lens distortion on a straight-line chart at the working focus (a model with at least a radial term; undistort for tracking and compositing, then re-distort the composited element so it matches), and keep the camera and lens unchanged through the shoot. Keep the originals; every correction above writes new frames.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Brightness pulses frame to frame | auto exposure, mains-dimmed light, a lamp flickering | audit EXIF; fix the source; then `flicker_flash correct` |
| A step in position partway through | the rig was knocked (bump) | re-shoot from there or align the later run separately |
| Wobble that the performer did not intend | loose pegs or tripod | `measure`, then `align --mode jitter` |
| Soft frames in the middle | focus slipped, lens bumped | `audit` focus; reshoot those frames |
| The subject's movement shows up as drift | a region includes the subject | choose regions the subject never crosses |
| A composited element slides against the set | lens or geometry record missing or wrong | re-measure; check distortion on a straight-line chart |

## Completion checks

- The plan, the camera settings and the reference regions are written down and saved with the shoot.
- A noise-floor test was shot and the real shot was judged against it.
- `capture_check.py audit` passes or each finding is explained; registration was measured on regions that exclude the subject, and the aligned frames re-measured.
- Flicker was corrected after, not instead of, fixing its source, with splits at intended changes.
- The originals and the reference photographs are kept.
