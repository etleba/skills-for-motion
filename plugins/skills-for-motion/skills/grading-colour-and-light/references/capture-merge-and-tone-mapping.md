# Capture, Merge and Tone Mapping

> **Load when:** turning captured or rendered light into usable frames: developing a RAW sensor mosaic, merging exposure brackets into scene light, merging a burst against noise, fusing brackets straight into a display picture, tone-mapping scene light into an SDR picture or a whole shot, integrating rendered subframes into motion blur over a shutter, or shooting and correcting physical frame-by-frame capture (stop motion, timelapse, rostrum) whose exposure, white balance and light must hold from frame to frame.

## Choose the route by what the result must be

| The result must be | Route | It is not |
|---|---|---|
| linear RGB from a camera's sensor data, before any grading | `scripts/capture_merge.py develop` | a finished picture: it still needs a view transform or a tone map |
| scene light with more range than one exposure holds: a lighting reference, a plate to composite or relight, an HDR source | `merge` with brackets | a picture to look at as it is |
| one cleaner frame from several equal exposures | `merge` with equal times | an average of frames that were never aligned |
| a display picture with detail from every bracket, where no light values are needed | `fuse` | scene light: never light, composite or tone-map its output |
| an SDR picture or shot from scene light where no managed view transform is available | `tonemap` | a replacement for the display/view transform of a managed pipeline (`references/hdr-wide-gamut-and-display-transforms.md`) |
| motion blur from rendered subframes | `shutter` | a blur filter on a sharp frame |
| steady exposure through a captured sequence | `scripts/image_tone_ops.py deflicker` | a way to remove a lighting change that is meant |

When several apply, keep this order: develop, then merge or fuse, then corrections from `references/image-tone-and-illumination-correction.md` (white balance, noise, haze), then the tone map or view transform last. Every route reports what it could not recover; read those numbers before judging the picture.

## Develop sensor data before treating it as colour

A RAW file holds one value per photosite behind a colour filter mosaic, offset by a black level, limited by a white level, darkened toward the corners by the lens, and expressed in the camera's own primaries. No ordinary RGB operation means anything until those are undone, in this order, which `develop --input mosaic.npy --meta meta.json --out linear.hdr` follows (`meta.json` holds the pattern, black and white levels and, when known, the as-shot gains and the camera matrix; `assets/script-specs.json` has a starting one):

1. **Black.** Subtract the black level (one value, or four in pattern order) or, better for long exposures and warm sensors, a dark frame shot at the same exposure and temperature with the lens capped (`--dark`), which also removes hot pixels and amplifier glow.
2. **Clipped photosites.** Sites at the white level are marked before anything scales them; `clipped_photosites` gives the share per channel, and above half a per cent of one channel is `clipped-photosites`. That detail is gone unless a shorter bracket supplies it.
3. **Lens shading.** Divide by a flat-field frame (an evenly lit white card or diffuser shot with the same lens, aperture and focus distance; `--flat`), smoothed per colour sub-lattice so colour shading is corrected too; without one, a radial model `--shading k1,k2`. A corner gain above 2 multiplies corner noise by as much (`corner-gain`).
4. **Noise.** A photon-transfer fit (variance equals a shot-noise slope times signal, plus read variance) per channel from the flattest blocks, with the signal-to-noise ratio at 18% grey. Under 20 is `noisy-capture`: denoise or merge a burst before sharpening or grading (`references/image-tone-and-illumination-correction.md` measures noise in the developed frame and chooses a denoiser).
5. **White balance on the mosaic**, before demosaicing so the colour estimates stay neutral: `--wb as-shot`, explicit `--gains r,g,b`, or `--wb grey-region --region x,y,w,h` on a grey card in the mosaic. Gains are normalised so green, and with it the exposure, stays fixed.
6. **Highlights.** `--highlights clip` (default) makes clipped sites neutral instead of magenta, for a finished frame; `keep` leaves them for a merge with a shorter bracket.
7. **Demosaic.** Malvar-He-Cutler (`--demosaic mhc`, default) corrects each bilinear estimate with the Laplacian of the known channel and keeps edges sharper; `bilinear` is softer but cannot overshoot. `fine_chroma_energy` rises with zipper patterns and false-colour fringes: compare both on fine pattern (fabric, hair, signage) when fringes appear.
8. **Camera matrix to a stated space.** With the camera's XYZ-to-camera matrix (a DNG `ColorMatrix` for D65, or published Adobe coefficients) the result is in real sRGB-linear primaries, or `--space acescg` or `rec2020-linear`; without it the colours stay in camera primaries (`no-camera-matrix`).

Write linear `.hdr` or `.npy` for further work; a `.png` output is encoded sRGB at 16 bits.

A sequence (stop motion, timelapse, plates) must be developed frame by frame with identical settings: one `meta.json`, one black level or dark frame, one flat field, and explicit `--gains` measured once from a grey card. Never use each frame's as-shot gains: they follow the camera's automatic white balance and drift from frame to frame.

## Merge brackets into scene light

Shoot from a tripod with focus, aperture, ISO and white balance fixed, varying only the shutter time, about one to two stops apart (closer for 8-bit JPEGs, which carry fewer usable codes per bracket), from a shortest exposure with nothing clipped to a longest with clean shadows. Put a grey card or chart in one frame of the set for white balance and scale.

`merge --inputs a.png b.png c.png --times 1/30,1/125,1/500 --out merged.hdr` (or `--ev 0,-2,-4`):

- **Response.** Code values must be turned back into light first. `--response linear` for developed linear frames and float files; `srgb` (default) for sRGB-encoded renders and exports; `recover` solves the camera's own curve from three or more 8-bit brackets by Debevec and Malik. Its report lists sample codes against relative linear exposure and counts any steps where the curve falls (`response-not-monotonic`: raise `--smoothness` or add brackets that overlap more). Each channel is solved with code 128 as its own anchor, so check white balance after merging.
- **Alignment.** `--align mtb` registers each bracket on its neighbour in brightness order with median-threshold bitmaps, thresholded at a percentile the two share so differently exposed frames divide the same way, then refined on rank maps. It removes whole-pixel translation only, up to `2^max-bits - 1` pixels (fewer on small frames). Rotation, parallax and rolling shutter remain: `alignment-at-limit`, `large-shift` and `alignment-residual` say when to look for doubled edges. When they warn, raise `--max-bits` (6) for a shift beyond the search, reshoot from a firmer support with the brackets taken quickly, or register the brackets in a tool that models rotation and perspective, then merge them with `--align none`; where only a moving part is doubled, the ghost threshold below drops it.
- **Weights.** `--weighting snr` (default) trusts each sample in proportion to its exposure time, flat across the usable codes and falling to zero at black and at clipping; `hat` is the classic triangle. A sample with any channel at clipping gets no weight, so a clipped channel never bends a pixel's colour.
- **Movement.** Where a bracket disagrees with the reference frame (`--reference`, by default the middle exposure) by more than `--ghost-threshold` stops (0.5) and both are measurable, that bracket is dropped there; `ghost_fraction` says how much of each was dropped. Those regions come from fewer frames and are noisier.
- **What was not recovered.** `unrecovered_highlights` (clipped even in the shortest bracket: add a shorter one), `unrecovered_shadows`, the dynamic range in stops and `mean_effective_frames`.

The output is linear light scaled to the reference bracket's exposure. Use it to light, relight, composite or match plates; to see it, go through a view transform or `tonemap`.

## Merge a burst against noise

Frames at the same exposure, merged, lower noise by about the square root of their number wherever they agree: `merge --inputs n1.png n2.png n3.png n4.png --times 1,1,1,1 --align mtb --out clean.hdr`. Alignment and rejection matter more here than for brackets, because a burst merge has to tell three things apart:

- camera displacement, which alignment removes;
- moving subjects, which are rejected against the reference frame, so those regions keep the reference frame's noise;
- changes of light between frames (flicker, a passing cloud), which show up as rejection or as a shift in level: deflicker the burst first, or drop the odd frame.

Averaging frames that were never aligned blurs the picture instead of cleaning it. `burst` and `mean_effective_frames` (close to the frame count where everything agreed) show what happened. In stop motion a short burst per frame lowers noise without a longer exposure.

## Fuse brackets into a display picture

When the goal is a picture that shows the highlight detail of the short bracket and the shadow detail of the long one, and no light values are needed, `fuse --inputs a.png b.png c.png --out fused.png` blends the brackets through Laplacian pyramids with Mertens, Kautz and Van Reeth's per-pixel weights: local contrast, saturation and closeness to mid-grey, each raised to an exponent (`--contrast-weight`, `--saturation-weight`, `--exposure-weight`). The output is display code values. It suits a reference still, a plate to paint over or a matte-painting base; it is wrong as light for compositing, relighting or tone mapping.

Read `overshoot` (the pyramid blend went outside 0..1 and was clipped: lower the contrast exponent or check alignment), `unused-input` (a bracket that adds almost nothing) and `dominant_fraction` (which bracket most pixels came from). Through a sequence of brackets the weights follow the content, so watch fused frames at speed for flicker where the dominant bracket changes.

## Tone-map scene light into a display picture

Use `tonemap --input merged.hdr --out display.png` where an SDR result is needed from scene light (a merged HDR, a render, a developed RAW) and no managed view transform exists; `references/hdr-wide-gamut-and-display-transforms.md` covers view transforms and HDR delivery. Set `--exposure` (stops) first so the subject sits where it should, then choose the operator:

| Operator | What it does | Choose it when | Watch |
|---|---|---|---|
| `reinhard` | scales luminance so the log-average lands on `--key` (0.18), then maps x to x(1 + x/white^2)/(1 + x), white at the 99.9th percentile or `--white` | a neutral, predictable global mapping | flat midtones when the range is very high |
| `filmic` | Hable's filmic curve with a toe and a shoulder | a film-like roll-off with some contrast | dark scenes lose their shadows: raise `--exposure` |
| `aces-fit` | Narkowicz's curve fitted to the ACES reference look | a quick ACES-like look without a colour-management configuration | an approximation, not the ACES output transform |
| `local` | splits log luminance into a base (`--base bilateral`, edge-preserving; `guided`; `gaussian`) and detail, compresses the base to `--target-stops` (5) and keeps or scales the detail (`--detail`) | very high range (interiors with windows, sun and shade) where any global curve flattens one end | halos beside strong edges with a base that is not edge-aware; an over-local look |

- **Luminance or channels.** `--apply luminance` (default) maps luminance and keeps colour ratios, so hues hold, but saturated highlights can leave the gamut; `--saturation` is an exponent on those ratios. `--apply rgb` maps each channel, which desaturates bright colour toward white as film and many displays do, but can skew hue (`hue-skew` above 6 degrees average).
- **Read the report.** `halo_index` (detail beside strong edges against flat regions; above 4 is `halos`: use an edge-aware base or compress less), `display_clipped` (above 2%), `mean_hue_shift_degrees`, `fine_detail_retained`, and `median_scene_pixel_display_lightness`, where the scene's median lands on the display. Keep the last one consistent between shots that cut together.

### Adapt over the shot, not frame by frame

A tone mapper adapts to what it sees: Reinhard to the log-average luminance and the white level, the local operator to the range of its base layer. Run on each frame on its own, a bright object entering the shot darkens everything else although the light in the scene did not change: the picture pumps. Give the shot as a folder, `tonemap --frames shot/ --out-dir display/`, and choose how it adapts:

- `--adapt shot` (default): the shot's median statistics for every frame, so one mapping covers the shot and nothing pumps. `wide-shot-range` (the scene's level moves more than two stops through the shot) means one mapping will crush one end: split the shot at the change, or adapt smoothly.
- `--adapt smooth`: the statistics follow the scene with a lag, as an eye or a camera's automatic exposure does, approaching brighter light with time constant `--adapt-up` (0.3 s) and darker light with `--adapt-down` (1.0 s) at `--fps`. Adapting to brightness is quicker than adapting to darkness; the defaults are starting values for a visible adaptation, not a model of human vision. Use it when the change of exposure is part of the shot (walking out of a tunnel, a door opening onto sunlight).
- `--adapt frame`: each frame on its own, for stills and tests. `adaptation-pumping` reports the brightness change it adds.

`adaptation_added_change_max` is the largest frame-to-frame change in mean display lightness (Oklab L) beyond what one fixed mapping for the whole shot would give: 0 for `shot`, the size of the adaptation for `smooth`, the pumping for `frame`. Shots that cut together need the same operator, exposure, key and target, and similar median display lightness: check across the cut, not only within each shot.

## Integrate motion blur over the shutter

Motion blur is light gathered while the shutter is open. Rendered as subframes spread across the open part of each frame interval, it is their weighted average in linear light, with coverage (alpha) averaged alongside and colour premultiplied, so a moving edge over transparency keeps its colour as it fades instead of darkening. `shutter --subframes sub/ --per-frame 16 --shutter-angle 180 --out-dir blurred/` does this, frame by frame, from subframes sorted in time order.

- **Render the subframes from the moving state.** The renderer samples camera, transforms, deformation, simulation caches and changing light at each subframe time; blurring a sharp frame is not the same thing. The tool integrates whatever it is given and does not know the shutter phase (opening at the frame time, centred on it, or closing at it): set that in the renderer and keep it the same as the plate or shot being matched. Geometry whose topology changes between subframes must be rendered at each subframe, never interpolated between vertices that do not correspond.
- **Keep highlights in float.** A light or specular brighter than display white must be integrated before anything clips or tone-maps it: render linear `.hdr` or `.npy` subframes and pass `--encoding linear`. Averaging clipped or encoded subframes dims bright streaks and darkens blurred edges; with encoded input, `encoded_average_difference_p99` says how much an encoded average would have differed.
- **Blur what the viewer sees move.** In animation on twos or other stepped timing, a drawing or pose held for two frames does not move during its shutter. Sample the motion as it appears on screen, not the smooth curve underneath, or held poses smear although nothing moves.
- **Shutter profile.** `--profile box` is an ideal shutter, fully open at once, giving streaks with hard ends; `triangle` and `cosine` model a shutter that takes time to open and close, and soften the ends of streaks.
- **Angle and exposure.** The angle is the open share of the frame interval (180 degrees is half): larger angles give longer, smoother streaks and less strobing on fast motion; smaller angles give crisper, more staccato motion. The subframes are averaged, so the integrated brightness does not change with the angle, while a physical camera's exposure would, by `exposure_vs_180_degrees_stops` (90 degrees is one stop darker). When CG must sit in a plate, match the plate's angle and its exposure.
- **Enough subframes.** Edges should move about one pixel between subframes. `edge_travel_per_subframe_px` measures that on the subframes themselves: antialiased hard edges moving exactly 1 px read about 1.1, 1.5 px about 1.7 and 2 px about 2.4, and `--max-travel` (1.5) sets the `undersampled-blur` warning. Soft, defocused or smoky content tolerates several pixels. When the fastest screen-space speed is known, give it as `--speed` in pixels per frame: the spacing is then computed exactly (`too-few-subframes-for-speed`), and `subframes_for_one_px_steps` gives the count to render. That also catches what no image measure can: repeating detail (spokes, stripes, a grille) that moves a whole period between subframes looks still, then strobes or turns backwards.

Look at the blurred frames at full size. Steps along streaks, separate copies of thin lines and highlights flattened into bars are the visible failures.

## Shoot and correct physical frame-by-frame capture

In stop motion, timelapse and rostrum work every frame is a separate photograph, so anything that drifts between exposures shows as flicker.

Before shooting:

- Put the camera in full manual: shutter time, aperture, ISO, white balance and focus fixed; image stabilisation and automatic corrections off.
- An electronically set aperture does not stop at exactly the same size every frame, which flickers the exposure. Use a lens with a manual aperture ring, or shoot wide open, where the blades do not move.
- Mains-powered fluorescent, discharge and many LED lamps pulse at twice the mains frequency. A long exposure averages the pulses; a short one catches a different part of a pulse each frame. Use shutter times that hold a whole number of pulses (1/100, 1/50 or 1/25 s on 50 Hz mains; 1/120, 1/60 or 1/30 s on 60 Hz), or lamps driven by direct or high-frequency current. Black out daylight and practical lights that cannot be controlled, and keep people near the set in dark clothing: light bouncing off them changes the fill from frame to frame.
- Shoot a grey card or chart at the start of every shot, and where the framing allows, keep a small static grey patch at the edge of frame for the whole shot, to crop later. The card sets white balance; the patch is the steady reference deflickering measures.
- Shoot RAW where possible and develop every frame with one set of settings.

After shooting:

1. **Measure.** `scripts/colour_pipeline_audit.py series --frames shot/ --max-stops 0.05` lists each frame's mean luminance and the largest step in stops; 0.05 stops is a review level for steady lighting, not a verdict. Watch the frames at speed too: flicker in one part of the set (one lamp, one reflector) hardly moves a frame mean.
2. **Correct.** `scripts/image_tone_ops.py deflicker --frames shot/ --out-dir steady/ --region x,y,w,h` on the grey patch, or on the whole frame when there is none (it then uses a trimmed mean of the pixels that stay unclipped and above black in every frame). Where the lighting was meant to be constant, hold one level for the whole shot: `--target level` with a `--window` longer than the shot. Where light changes on purpose (a lamp switched on, a cloud), split the sequence at the change and correct each part: a window only keeps changes slower than itself. `--channel rgb` gives each channel its own gain when the flicker changes colour.
3. **Read the report.** `gain_stops` per frame and flicker before and after (`jitter_rms`, the frame-to-frame jitter with any steady ramp left out); `sustained-correction` (the window is flattening a real change: split there); `large-gain` (a cut, a misfire or a wrong frame); `reference-occluded` (something passed in front of the reference: those gains are wrong); `flicker-remains` (the flicker is local or in colour: try `--channel rgb`, mask the region, or fix the lamp and reshoot).
4. **Measure again** with `series` on the corrected frames, and watch them at speed.
5. **Reshoots.** Before reshooting a frame, bring the light back to the reference card's measured level and white balance, then check the new frame against its neighbours with `series` before it goes into the cut.

A gain is an exact exposure correction only in linear light. Deflicker developed linear frames (`.hdr`, `.npy`, or linear PNG with `--encoding linear`) where possible, and keep 16-bit sources at their depth with `--bits 16` (the default writes 8-bit PNG). An 8-bit camera JPEG with a strong tone curve responds to a gain only approximately, and raised frames can clip (`highlights-clipped`). In a timelapse whose camera settings were changed on purpose during the shot (day into night), take out each known setting change first as an exact gain (`image_tone_ops.py exposure --stops`), then deflicker what remains with the default `--target trend`, which keeps the slow change of daylight running right to the first and last frames.

Intended variation is not flicker: hand-made boil, a lighting animation and a candle that is meant to gutter all change from frame to frame. Decide what is meant before correcting, and keep the uncorrected frames.

## Failure modes to catch

- Grading or compositing sensor data before black, shading, white balance and demosaicing are done.
- Each frame of a sequence developed with its own as-shot white balance.
- A merged HDR viewed or graded without a view transform, or fused output used as light.
- Ghosts or doubled edges where brackets or burst frames were averaged without alignment or rejection.
- A tone-mapped shot that pumps when something bright enters, or shots that cut together under different mappings.
- Motion blur made by blurring sharp frames, integrated from clipped or encoded subframes, or from too few of them.
- Stop-motion flicker graded out by eye instead of fixed at the lamp and lens or measured against a reference.

## Completion checks

- [ ] Sensor data was developed in order, with one set of settings for the whole sequence, and its clipping, shading gain and noise were read.
- [ ] Brackets and bursts were aligned and merged with unrecovered highlights, rejection and residuals read; fused pictures were not used as light.
- [ ] The tone map's operator and route suit the job, its halos, clipping and hue shift were read, and each shot uses one adaptation policy that does not pump.
- [ ] Motion blur was integrated in linear light from float subframes dense enough for the fastest edge, and inspected at full size.
- [ ] Captured sequences were shot under locked settings and steady light, measured before and after deflickering, and watched at speed.
