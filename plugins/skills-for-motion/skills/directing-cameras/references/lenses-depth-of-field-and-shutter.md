# Lenses, Depth of Field and Shutter

> **Load when:** choosing or auditing projection (perspective or orthographic), focal length, filmback and gate fit, a zoom against a dolly, a dolly zoom, clipping planes, focus and depth of field, a focus pull, shutter angle and motion blur, judder, strobing or rolling shutter.

## Contents

- Choose the projection
- Camera distance sets perspective; focal length crops
- Zoom or dolly
- Screen speed
- Clipping and depth precision
- Focus as staging
- Depth of field numbers and the focus pull
- Rendering depth of field
- Shutter, motion blur and temporal sampling
- Telling path problems from sampling problems
- Failure signatures
- Completion checks

## Choose the projection

- **Perspective** when depth should read as depth: things shrink with distance and parallel lines converge. It is set by focal length, filmback and the camera's position.
- **Orthographic** when size must not change with distance: diagrams, plans, isometric graphics, UI depth that must stay measurable. It is set by a view width or height in world units, never by a focal length; forcing orthographic work through perspective formulas gives sizes that drift with depth. Isometric is an orthographic camera at a particular orientation, not a separate projection.

Record the lens the way the receiving application expects it: focal length, filmback (sensor or gate size in mm), the gate fit that decides which filmback dimension fills which image dimension, film offset (lens shift), and the image size and pixel aspect. `scripts/lens_projection.py fov` reports the horizontal and vertical field of view, the focal length in pixels and the principal point for a lens and frame, and warns when filmback and image aspects differ, because then the gate fit crops or pads the filmback and every application that receives the camera must use the same fit. `scripts/lens_projection.py focal --hfov DEG` (or `--vfov`) gives the focal length for a wanted field of view.

## Camera distance sets perspective; focal length crops

From one camera position, a longer lens only crops the image; the relationships between near and far stay the same. Perspective changes only when the camera moves. "Long lens compression" is the look of a camera far from its subject, filled by a long lens.

So choose in this order: the camera's distance from the subject sets the spatial relation (how big the background is against the subject, how steep the converging lines are, how intimate the shot feels); then the focal length frames it. When comparing two lenses, say which you hold fixed, the camera position or the framing. Changing both at once and attributing the difference to the lens is the most common lens mistake.

Use `scripts/lens_projection.py projected --subject-size W H --distances ...` to see a subject's size in pixels at several distances, and `scripts/lens_projection.py frustum --distances ... --svg frustum.svg` to see the view's width at each depth and draw a top-view diagram with subjects marked (`--subject X Z WIDTH`).

## Zoom or dolly

A zoom magnifies every depth by the same factor, so nothing changes but size: the image enlarges like a crop. A dolly moves the camera, so near things enlarge more than far ones and the space opens or closes. They look the same only for a flat subject.

- `scripts/lens_projection.py dolly-vs-zoom --subject-distance D --magnification M --background-distances ...` compares the background's magnification for the zoom and for the dolly that gives the same subject size. A large difference means the choice is visible; choose by whether the shot needs the space to change.
- Choose a zoom for an observational, flat, "looked at" feel, or to reach a subject the camera cannot approach; choose a dolly when moving through space is the point.
- A **dolly zoom** holds the subject's size while the camera dollies, so the background swells or recedes behind it. For a subject plane at distance d, the focal length is f(d) = f0 x d / d0. `scripts/lens_projection.py dolly-zoom --distance-start D0 --distance-end D1 --duration S --fps F --easing smoothstep` gives the focal track per frame; `--subject-px` with `--subject-world` sets the start focal from a wanted subject height; `--background-offset` reports how much a background behind the subject grows; `--lens-range MIN MAX` fails the plan when the focal track leaves the available zoom. Only the subject plane holds its size; anything nearer or farther changes, so stage the subject flat to the camera.

## Screen speed

What the viewer feels is speed across the screen, not in the world. A world speed v at distance d moves at fx x v / d pixels per second, with fx the focal length in pixels. At the same framing, a longer lens puts the camera farther away, so the subject's screen speed is the same but the background's is lower: telephoto moves feel calmer behind the subject.

`scripts/lens_projection.py screen-velocity --world-speed V --distance D` reports pixels per second, per frame and frame widths per second; `--pan-deg-s RATE` reports a pan's speed at the frame centre and the time to cross the frame. Use these numbers with the shutter section below to judge judder before rendering.

## Clipping and depth precision

Set the near plane from the nearest geometry that must be visible and the far plane from the farthest; keep their ratio as small as the shot allows. With conventional perspective depth most of the precision sits close to the camera, so a tiny near plane starves distant surfaces and they flicker through each other (z-fighting).

`scripts/lens_projection.py clip --near N --far F --distances ... --required-separation S` reports the depth step at each distance and fails any distance outside the range. It models conventional fixed-point depth; for reversed or floating-point depth, use the renderer's own behaviour. Recompute clipping whenever scene scale changes.

## Focus as staging

Focus is an attention tool and a depth cue, not decoration.

- Choose the focus target from the story beat: whose face, which object, which word. Put focus there for the whole beat, not wherever the eye happens to land.
- Look at the neighbouring depths. A shallow focus that looks lovely can erase action, type, contact points or the boundary between two subjects. When essential content blurs or shimmers, broaden depth of field (stop down), redirect focus, or restage so the essential things share a depth.
- A rack (focus pull) hands attention from one depth to another. Time it to the story: start when the viewer needs to look elsewhere and land before the new subject must be read. There is a moment mid-rack when nothing is sharp; keep it short, or motivate it (a reveal, a change of mind).
- Real lenses breathe: the field of view changes slightly as focus changes. When matching a plate, check whether the plate's lens breathes and match it.
- Depth of field and atmospheric haze both soften with distance, in different ways: haze lowers contrast with distance from the camera, depth of field blurs with distance from the focus plane. Combine them so landmarks that must stay readable remain the exception, and compare every depth layer after grading. Deliberately losing secondary contours into blur is a valid choice; keep the edges that carry identity sharp at the focus plane.

## Depth of field numbers and the focus pull

With the thin-lens model, for focal length f, f-number N, circle of confusion c and focus distance s: the hyperfocal distance is H = f^2 / (N c) + f, the near and far limits of acceptable focus follow from H and s, and an object at distance d blurs to a disc of diameter (f^2 / (N (s - f))) x |d - s| / d on the filmback. Converted to pixels, that diameter is what the viewer sees.

- `scripts/focus_and_shutter.py dof --focal-mm F --f-number N --focus-m S --distances ...` reports the hyperfocal distance, the near and far limits, and each subject's blur in mm and pixels. The default circle of confusion is the filmback diagonal over 1500; set `--coc-mm` when the delivery is small or large.
- For a pull, write a focus plan (`assets/lens-and-shutter.schema.json`): lens, frame, keyed focus distance (`focus_keys`, optionally `f_number_keys`), subjects with fixed distances or `distance_keys`, which are `essential`, and the readable blur limit in pixels. Run `scripts/focus_and_shutter.py focus-pull focus.json`. It reports each subject's blur per frame, flags frames where an essential subject is unreadable, and flags frames where no essential subject is readable at all.
- Set the readable limit from what the subject must do: type and fine detail need about 1 to 2 pixels of blur at most; a face can carry more; a silhouette more still. Judge the limit at delivery size.
- A `nothing-essential-sharp` gap longer than a few frames reads as a focus miss rather than a rack: shorten the pull, ease it so it leaves and arrives quickly, or overlap the depths.

## Rendering depth of field

For a 3D render, give the renderer the same lens values the plan used (focal length, filmback, f-number, focus distance or focus keys); its blur is physically consistent.

For a still with a depth map, a 2.5D plate or previs, `scripts/focus_and_shutter.py render-dof --image still.png --depth depth.npy --focal-mm F --f-number N --focus-m S --image-out out.png` blurs each part of the image by the thin-lens blur for its depth. Depth may be a `.npy` of metres or a grayscale image with `--depth-near`, `--depth-far` and `--depth-encoding`. It slices the image by blur radius (`--slices`, default 16; more slices give smoother steps), blurs each slice with a disc (radius capped by `--max-radius-px`, default 64) and composites far to near in linear light, normalising each slice inside its own pixels so cut edges do not darken. It is an approximation: blur steps within a slice, and background hidden behind a defocused foreground is not reconstructed, so a blurred foreground edge shows a halo of whatever lay behind it in the still. For 2.5D moves, `scripts/layer_camera_render.py` applies the same lens model per card (`dof` block, with `f_number` and `focus_m` or `focus_keys`). It blurs each card once, at the card's median depth, so a card that spans depth (a ground plane) is blurred as if flat: cut it into depth slices, or run `render-dof` on the finished plate.

## Shutter, motion blur and temporal sampling

Motion blur is the image of motion during the exposure. Exposure time is (shutter angle / 360) / frame rate: 180 degrees at 24 fps is 1/48 s. Blur length on screen is the element's travel per frame times the open fraction.

- Render blur by integrating the moving scene over the shutter interval, sampling camera, transforms and deformation at subframe times. Smearing a sharp frame afterwards cannot reproduce occlusion, rotation or curved paths. `scripts/layer_camera_render.py` does this for card scenes with a `shutter` block (angle, samples, phase); a 3D renderer does it with its motion-blur settings and enough motion steps for curved or rotating movement. Handle topology changes explicitly: vertices that do not correspond cannot be interpolated.
- **Phase** decides where the exposure sits around the frame time: centred, open (starting on the frame) or close (ending on it). Match the plate when compositing; otherwise blur leads or lags the object.
- **Judder:** when each frame jumps further than its blur covers, motion steps. Too little blur on fast pans looks staccato. A common cinematography rule of thumb is that an object should take at least about 7 seconds to cross the frame at 24 fps with a 180-degree shutter; faster pans judder, more so on large screens. Treat it as a starting point and watch the result at size.
- **Temporal aliasing:** a repeating pattern (wheel spokes, fences, stripes, LED walls) that moves more than half its period per frame appears slower, stopped or reversed.
- **Rolling shutter:** CMOS sensors expose rows at different times, so a horizontal pan slants verticals. Matching phone or mirrorless footage needs the same skew.
- `scripts/focus_and_shutter.py shutter --fps F --shutter-angle A --px-per-frame P` reports exposure, blur length and the gap between steps (warning above `--judder-gap-px`); `--max-blur-px` warns when blur exceeds what the detail can carry; `--pattern-period-px` reports the apparent speed of repeating detail; `--readout-s` with `--px-per-second` reports rolling-shutter skew. Angles above 360 degrees are refused: a shutter cannot stay open longer than a frame.
- Graphics and type often need less blur than cinematic motion; render them with a narrower shutter or as a separate pass, rather than letting realistic blur smear the words.

## Telling path problems from sampling problems

When a moving shot shimmers, flickers or crawls, separate the cause before changing the camera:

- render the same frames with the camera locked off: if the shimmer stays, it is spatial sampling or the denoiser, not the path;
- raise motion samples alone: if streaks or broken blur change, motion sampling was the problem;
- watch disocclusions and fast edges, where temporal denoisers fail first;
- only when the path itself is jerky (see `camera-path-and-motion.md`) change the move.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| "The longer lens changed the space" in a comparison | camera position changed too | fix position or framing, compare again |
| Zoom feels flat where travel was wanted | zoom used for a dolly | `dolly-vs-zoom`; dolly instead |
| Dolly zoom wobbles | subject not a plane facing the camera, or easing mismatch | stage the subject flat; one easing for distance and focal |
| Sizes drift in a diagram | perspective used for orthographic work | orthographic with a view width |
| Distant surfaces flicker | near plane too small | `clip`; raise near, lower far |
| Type unreadable during a rack | essential subject past its blur limit | `focus-pull`; shorten or ease the rack, stop down |
| Focus pumps around | no authored focus target per beat | key focus to the beats |
| Pan stutters | travel per frame far beyond blur | `shutter`; slow, open the shutter, or accept staccato |
| Wheels spin backwards | temporal aliasing | change speed or pattern, add blur |
| Verticals lean in matched footage | rolling-shutter skew not matched | match readout skew |
| Motion blur smears type | realistic shutter on graphics | narrow shutter or separate pass |

## Completion checks

- [ ] Projection, focal length, filmback, gate fit and film offset are recorded and agree in every application.
- [ ] Camera distance was chosen for the spatial relation and focal length for framing; any lens comparison held one of them fixed.
- [ ] Zoom or dolly was chosen for what the space should do; a dolly zoom stays inside the lens range.
- [ ] Clipping covers the visible range with enough depth precision.
- [ ] Focus targets follow the beats; essential subjects stay within their blur limits except for deliberate, short hand-offs.
- [ ] Shutter angle, phase and motion samples suit the fastest element; judder, aliasing and rolling shutter were checked where they apply.
