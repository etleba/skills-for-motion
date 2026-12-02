# Vestibular and Spatial Comfort

> **Load when:** a piece fills much of the screen with movement; a camera, zoom, rotation, parallax, scroll-linked effect or ambient drift is planned; a projection, wall or large display shows motion at physical scale; or you need to say how much movement a design adds and compare it with a reduced version.

## What makes motion provocative

Large-field optic flow, fast zoom, simulated travel forward or back, rotation of the whole visual world, parallax between layers, camera shake and depth cues that disagree with each other are more provocative than small local object motion. Risk depends on the share of the field that moves, speed, acceleration, duration, how predictable the motion is, the display size and viewing distance, and the viewer. No single displacement, velocity or duration certifies comfort, and nothing here is a medical threshold. Treat every number below as a way to find what to inspect and to compare a design with its reduced version under the same viewing conditions.

Cognitive cost is a separate problem. Small, slow decorative motion can cost reading effort for viewers who feel no discomfort at all (see temporal readability). Immersive and XR camera motion has different consequences from small 2D interface motion and needs its own comfort review with people. In a headset, keep the horizon level and the person in charge of travel: snap turns and teleporting instead of smooth rotation and forward travel, a narrowed field (vignette) or a fixed reference such as a cockpit during any travel that must stay smooth, and no camera shake or forced head movement. Review it in short sessions, tell people they can stop at any time, ask about symptoms after each, and treat any reported discomfort as a failure of the design.

## Measure how much movement a design adds

### Area-time exposure

Exposure is the moving area fraction integrated through time, in viewport-fraction seconds. A constant 40% of the viewport moving for 2.5 s is 1.0. For a constant-area event it is fraction x duration. It locates long or widespread movement and compares reductions. It is not a limit.

Keep five things separate, because one number hides them: peak moving area, concurrent overlap, travel and speed, zoom and rotation, and repetition. Overlapping layers must not be counted twice: a sum of per-layer areas overstates the screen area that actually moves.

- **From frames:** `scripts/motion_exposure_audit.py clip.mp4 --viewport 1280x800 --display-css 1280x720 --map union.png`. Each pixel is counted once per interval, so overlap is handled by construction. The change between two frames is spread over the time between them. `--change-threshold` (default 8 levels) sets what counts as moving; `--plays 0` treats a loop as endless and reports exposure per cycle and per minute; `--budget N` fails above N viewport-seconds; `--user-started` records that the viewer starts the motion, so the five-second autoplay check does not apply. The report gives per-play exposure, peak fraction, mean fraction while moving, moving time, the longest continuous moving run, time with a quarter of the viewport or more changing, and the union of every pixel that ever changed.
- **From an authored timeline, before rendering:** `scripts/motion_exposure_budget.py timeline.json`. Each segment has start, end, viewport fraction and optionally a `rect` (x0, y0, x1, y1 in viewport fractions), `speed_viewports_per_s`, `zoom_rate_per_s` and `rotation_deg_per_s`. With a rect on every moving segment the area-time is an exact union of rectangles and the plain sum is shown beside it so the double counting is visible; without rects the overlap is unknown, so a lower and upper bound are reported. The earlier aggregate (duration x fraction x (speed + zoom + rotation/180)) and the five largest contributors remain. The input is checked against `assets/motion-exposure.schema.json`.
- **Concurrency:** the budget also sweeps segment starts and ends and lists the periods with two or more segments active and the peak. Segments are half open, so abutting segments are not concurrent; zero-length and hidden segments are not counted. Peak overlap is a prompt to inspect the moment, not a measure of attention or render cost.

Compare a design and its reduced version by running the same command, with the same viewport and display size, on both.

### Camera, zoom, rotation and parallax

`scripts/camera_motion_profile.py shot.mp4 --screen-width-cm 60 --distance-cm 60` cuts each frame pair into tiles, measures each textured tile's displacement by phase correlation, and fits translation, scale and rotation about the centre. It reports, per pair and in summary: translation in viewport widths a second (and degrees a second at the stated geometry), zoom as percent scale change a second, rotation in degrees a second (positive clockwise on screen), the share of the picture that moves, the share of the periphery that moves, residual flow (what one camera model cannot explain: parallax layers, moving objects, deformation), the largest change of speed between pairs, and the longest stretch over each review trigger.

- Review triggers are screening defaults: translation 0.5 viewport widths a second, zoom 25% a second, rotation 30 degrees a second, 50% of the picture moving, held for a second. They are not published limits. Override them with `--limits translation=0.3,zoom=15,rotation=20,coverage=0.4,sustain=0.5` from the project's own tolerance.
- Read the 95th percentile and the sustained time, not the maximum: single frame pairs can spike, for example at a keyframe in the encode.
- Content motion is reported. A pan to the right moves content left (negative x).
- Accuracy on synthetic motion was within a few percent of the truth at the default 192 px analysis width, and fast motion saturates: more than a quarter of a tile per frame aliases, which the report states (`rate-saturation`). Raise `--analysis-width` or use a higher frame rate. Cuts and strong flashes break the model; cut pairs are listed and left out.
- A `parallax-or-independent-motion` warning means the layers move differently. Check them separately, then offer a flattened version.

## Reduce the provocative parts

| Provocative component | Alternatives, most conservative first |
|---|---|
| fast or large zoom | cut between scales; crossfade at the destination; shorter travel with a held reference |
| camera travel or pan across the world | cut to the new state; fade; slower onset and offset without raising peak acceleration |
| rotation of the scene | cut to the final orientation; bounded rotation of a small element; opacity change |
| multi-layer parallax | freeze background layers; single-plane state change; shallow depth range |
| continuous ambient drift behind reading | stop it while text is up; run once and settle |
| screen shake as impact or error | short local shake of the object; outline, text and sound carry the message |
| combined zoom, blur and sideways travel while reading | stage them one at a time; keep the reading plane still |

Preserve orientation: keep a stable horizon or persistent anchors; make the destination and direction inferable before a large move starts; do not let background and foreground imply different camera motions unless disorientation is the point and an alternative is supplied. Reducing duration while raising acceleration keeps the provocative peak, so compare peak speed change (`peak_speed_change_vp_per_s2`) as well as length.

## Scroll-linked and input-driven motion

A scroll-linked animation maps a declared scroll interval to progress. Account for the scroller and subject geometry, reverse scrolling, flicks, resize and the interval boundaries, and decide whether a property tracks position directly or intentionally follows through another response (position-tracking has no lag; follow-through springs behind it). Check the animation at every reachable scroll position, including fast and reversed travel, and at both extremes of input speed. Do not capture scroll to move content (scroll-jacking): it disorients and harms assistive technology. The reduced form maps position to a still state at the thresholds or a short fade, and leaves content readable at any position.

Viewpoint- or scroll-mapped parallax can convey depth or progress and can also disorient or make text unavailable. Keep text on a still plane, keep the input-to-motion relation predictable, set a maximum layer offset, and compare the reduced alternative at the full range of input speeds, not at one.

## Installations, projection and large physical surfaces

Judge projected or installed motion from the real viewing positions on the real surface under real ambient light; an editor preview cannot show field coverage. Angular speed falls with distance and rises with size, so give `camera_motion_profile.py` the real screen width and the nearest viewing distance. Mapped content on architecture, seams, viewing zones and occlusions change which parts of a viewer's field move: survey and calibrate the surface, and review from representative positions. The flashing area limit also scales with physical size (see flash safety). When consequences matter, ask people to try it; the metrics above do not replace that.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| called comfortable because velocity is under a figure | a threshold taken as a certificate | state the review conditions; test with people where it matters |
| persistent parallax behind reading text | ambient layer left running | stop it under text; reduced form removes it |
| shorter move felt worse | acceleration rose as duration fell | compare peak speed change |
| exposure lower after "fixing" but a layer still sweeps the screen | sum of layers, not union | use the union figure |
| comfort judged on a small editor preview | field coverage not seen | review at device size or projected size |
| shake is the only sign of impact | motion carries the whole message | add outline, text or sound |

## Completion checks

- [ ] Large-field, zoom, rotation, parallax and drift components are identified and measured on frames or on a budgeted timeline.
- [ ] Exposure is stated as area-time with peak, overlap, speed and repetition kept apart, compared under the same viewing conditions.
- [ ] A still, cut or fade alternative exists wherever spatial motion is not essential, with a stable reference kept.
- [ ] Scroll-linked motion was checked at every position and speed.
- [ ] Claims are limited to the review done; no figure is called a comfort certificate.
