# Colour Management, Proof and Delivery

> **Load when:** colour has to survive the trip from working files to a viewer: writing down or checking the transform chain, finding why a colour looks different somewhere, comparing two versions of a picture, combining layers with alpha, converting stills or frame sequences for delivery, encoding video, preparing a print, or judging a picture in real rooms, on devices and engines, in projection and installations.

## Write the chain down before judging any colour

A colour complaint cannot be settled until every stage between authoring and the viewer is named. For each stage record primaries, white, transfer, range (full or legal), alpha convention (none, straight, premultiplied), whether values are scene- or display-referred, bit depth, and for HDR the peak and metadata. For each edge record what the numbers undergo: none, convert, decode, encode, view, tone-map, odt, grade, curve, composite, light, blur, resample or range. `assets/colour-pipeline-graph.schema.json` is the form, with a worked example. Fill it from the actual application settings, export dialogs and file tags, not from what the pipeline is supposed to be.

`scripts/colour_pipeline_audit.py graph --input pipeline.json` checks it:

| Finding | Meaning | Fix |
|---|---|---|
| `silent-reinterpretation` (FAIL) | an edge marked `none` changes primaries, white, transfer, range, alpha or referral: the same numbers will be read as other colours | insert the conversion, or correct the tag that is wrong |
| `double-encode`, `double-decode` (FAIL) | a transfer applied to values already in that state: washed-out or darkened mid-tones | remove one |
| `range-mismatch` (FAIL) | full and legal range meet without a range conversion: lifted or crushed blacks | convert, or retag, at that edge |
| `nonlinear-light-operation` (FAIL) | a composite, light, blur or resample edge starts or ends at a stage whose transfer is not linear (sRGB, video gamma, PQ, HLG or log): darkened soft edges and highlights, overshooting added light, shifted hues | decode to a linear stage, run the operation there, and encode on an edge of its own. A blend the destination makes itself (a browser blending encoded sRGB) is not an edge of yours: note it on the display node and preview it as the alpha section below says |
| `no-view-transform` (WARN) | scene-referred light reaches a display through anything but a view, tone-map or output transform: highlights clip | put the view transform on that edge |
| `nonlinear-on-premultiplied` (WARN) | a grade, curve or view applied to premultiplied colour: darkened or fringed edges | unpremultiply, apply, premultiply again |
| `linear-8bit` (WARN) | linear light stored in 8 bits: shadow banding | half float, or encode before quantising |
| `no-scene-linear` (WARN) | compositing, light, blur or resampling in a graph where no stage is marked `scene_linear` | mark the linear stage those operations run in, or add one; declare every stage's transfer so `nonlinear-light-operation` can check each of those edges |
| `gamut-case-outside` (WARN) | a listed brand or data colour cannot exist on that output | decide its mapping (`references/gamut-palettes-and-roles.md`) |
| `hdr-peak-missing`, `hdr-metadata-missing`, `display-tone-maps` | an HDR output is under-described | `references/hdr-wide-gamut-and-display-transforms.md` |
| `cycle`, `unreachable`, `unknown-endpoint`, `no-display` | the graph itself is incomplete | finish the graph before trusting any edge |

When several applications or renderers share a pipeline, keep the conversions in one managed configuration (an OpenColorIO config, named and versioned in the graph's `ocio_config`) rather than in per-application settings. A display look baked into scene-linear data stays baked in: do it only when that baked file is the delivery master, and record it as an edge.

## Find where a mismatch enters

A colour shift reported as taste ("the greens feel dull on the client's laptop") is usually an interpretation error. Before any regrade:

1. Get the picture as it was seen: an export read back, a capture from the viewer's own device, a review-tool grab. A screen capture can itself be colour-converted by the capture tool, so prefer the decoded file where you can get it, and note how each observation was captured.
2. Run `colour_pipeline_audit.py trace --intended master.png --observed seen.png`. It applies each common mistake to the intended picture and ranks them by how closely each reproduces the observation (mean and 95th-percentile CIEDE2000): sRGB against a pure 2.2 gamma either way; BT.1886 (gamma 2.4) video on an sRGB path and the reverse; Display P3 or Rec. 2020 values shown as sRGB, and sRGB shown unmanaged on a P3 panel; legal range not expanded, or expanded twice; linear values shown as encoded; double encoding; D65 and D50 white swapped; BT.709 video decoded with the BT.601 matrix and the reverse. It also fits a per-channel tone curve (exponent and gain) and a linear 3x3 matrix.
3. Read the result. A named mistake that leaves under half the as-intended error points to one stage: find that edge in the graph. A fitted exponent above 1 darkens mid-tones; a near-diagonal matrix is a white-balance or exposure change; large off-diagonal terms are a primaries change. When no listed mistake explains it, the cause is a grade, a display setting, compression or a stage not listed: compare stage by stage with `diff`.
4. Fix the stage, capture again, and rerun until the result is `matches` (mean under 1.5 dE2000 unless `--tolerance` says otherwise).

Proof representative material, not one hero frame: saturated brand and data colours, dark gradients, skin and neutrals, emissive highlights, transparency edges, motion blur, thin lines and small type. Compare master and output through the same view transform. Numbers and scopes diagnose clipping, range and gamut; appearance needs eyes on the target display. Report the two separately.

## Compare two versions of a picture

When a correction should have changed one thing (a retouched region, a regraded sky, a re-export), check that it changed only that:

`colour_pipeline_audit.py diff --a before.png --b after.png --out heat.png` computes CIEDE2000 per pixel, writes a heat map (black below a fifth of `--threshold`, rising through blue and yellow to red at four times it) and lists the changed regions with boxes, areas and mean difference. `--align` first registers b onto a by a whole-pixel translation (median-threshold bitmaps refined on rank maps, as the bracket alignment in `scripts/capture_merge.py` does); `--resize` resamples b when the sizes differ; `--min-area` drops specks from the list.

Every listed region should be one you meant to change; an unexpected one is collateral damage from a mask edge, a global curve or an encode. The map says what changed and where, never whether it improved: judge the two pictures themselves, side by side at delivery size and in motion, for that.

## Combine layers with alpha deliberately

Alpha is coverage. It is stored two ways: straight, where colour is independent of alpha (PNG, most UI assets), and premultiplied or associated, where colour is already multiplied by alpha (EXR, most renderers and compositors). Over, premultiplied: `out = fg + bg × (1 − αfg)`, `αout = αfg + αbg × (1 − αfg)`. Over, straight: convert to premultiplied, apply that, divide by `αout` where it is above zero.

- Composite, resample, blur and motion-blur premultiplied colour in linear light. Filtering straight colour pulls the colour of invisible pixels into edges (dark or coloured fringes); compositing encoded values darkens soft edges. A white pixel half covering black is code 188 in linear-light sRGB compositing and 128 in encoded compositing.
- Unpremultiply before any non-linear operation (grade, curve, view transform, gamut mapping) and premultiply again after. Never divide where alpha is 0.
- Colour brighter than its coverage in a premultiplied image (colour above alpha) is additive light such as a glow, fire or a lens flare, not damage to clip. Keep it in float and premultiplied, and add it or composite it with its low alpha; unpremultiplied into straight 8-bit it exceeds 1 and is lost.
- When the destination composites, match what it does: browsers and CSS blend encoded sRGB by default, game engines follow their render-target settings, a compositor follows its working space. If a browser will place the asset over the page, preview the encoded blend, because that is what viewers see. Flatten in linear light when the delivery itself is flattened.
- Coverage must follow colour through temporal sampling: motion-blurred edges are fractional alpha, and premultiplying after the blur darkens them.

`scripts/colour_delivery.py convert` applies these rules when it resamples (premultiplied linear light), flattens (`--alpha-out flatten --background "#rrggbb"`, linear light, also reporting how far an encoded-space flatten of the same edge pixels would differ), unpremultiplies (`--alpha-in premultiplied`, counting pixels whose colour exceeds their coverage), and spreads edge colour under fully transparent pixels for consumers that filter straight alpha, such as texture mipmaps (`--bleed N`).

## Convert stills and sequences to a declared form

A label is not a conversion: tagging P3 values as sRGB, or calling a channel layout RGBA, changes nothing in the numbers. For each delivery declare the output space, bit depth, alpha representation, canvas, orientation and metadata, convert, and check every decoded frame.

`colour_delivery.py convert --frames shots/ --out-dir delivery/ --output-space srgb --canvas 1920x1080` writes one PNG per input. Each choice:

| Choice | Default | Choose otherwise when |
|---|---|---|
| source interpretation | from the file: PNG cICP, then the ICC profile, then the sRGB chunk; an untagged file is read as sRGB and reported | a tag is known to be wrong: `--source-space` overrides it and reports what it overrode |
| output space | `srgb` | `display-p3` for wide-gamut assets on platforms that honour tags; `rec2020` when a pipeline asks for it; the `-linear` forms only for intermediates, at 16 bits |
| out-of-gamut colour | `chroma`: OkLab lightness and hue held, chroma reduced until the colour fits | `clip`, when previewing a destination that clips per channel itself |
| bits | 8, or 16 for linear output or 16-bit sources | 16 for intermediates that will be graded again |
| dither | `none` | `static` or `per-frame` for 8-bit gradients that band: a static pattern can read as dirt on the screen when the picture pans; per-frame dither reads as fine grain, costs bitrate, and a lossy encoder may smooth it away |
| alpha out | `straight`, PNG's own convention | `flatten` for formats without alpha or a fixed background; `premultiplied` only for a consumer that expects it (reported, because PNG defines straight alpha) |
| canvas | the source size | `--canvas WxH` with `contain` (pads), `cover` (crops, only with `--allow-crop`), `stretch` (distorts), `none` (centred, unscaled) |
| orientation | EXIF orientation applied to the pixels, the tag dropped | `ignore` keeps the stored pixels; the tag is dropped either way, so nothing rotates them twice |
| tags | `both`: sRGB chunk or ICC profile, plus cICP | `icc` for readers that ignore cICP, `cicp` for the smallest files, `none` only when a downstream tool will tag (reported) |

EXIF (including GPS location), XMP and text chunks are dropped and listed in the report; put back deliberately only what the delivery needs, such as copyright or captions, with the tool that needs it.

Every written file is decoded again: its codes are compared with what was written, and its colour is re-derived from its own tags and compared with what was meant. `decode-mismatch` and `tags-disagree` are FAIL: a reader following the tags would show something else. `untagged-source`, `mixed-sources`, `mixed-sizes`, `colour-above-coverage` and `cropped` are WARN questions for a person. Matrix/TRC ICC profiles (Adobe RGB, ProPhoto, display and many camera profiles) are converted exactly; LUT-only profiles go through LittleCMS at 8 bits into sRGB, which clips wider colour; CMYK, Lab and YCbCr files are refused. PQ and HLG stills belong to `references/hdr-wide-gamut-and-display-transforms.md`.

`colour_delivery.py profile --space display-p3 --out DisplayP3.icc` writes the matching ICC v2 profile for a tool that must tag files itself.

## Encode video and check what players will show

Video stores Y'CbCr, so three settings decide colour beyond the grade: the matrix that turned R'G'B' into Y'CbCr (BT.709 for HD, BT.601 for SD, BT.2020 for UHD wide gamut), the range (limited, 16 to 235 in 8 bits, or full), and the tags that tell players which were used. Converting with one matrix and tagging another, or tagging nothing, visibly shifts reds, greens and skin (2 to 3 dE2000 averaged over a colourful frame, more on the most saturated colours). Players without tags guess, commonly BT.601 below 720 lines and BT.709 from 720 up, so small renders and previews are most at risk.

`colour_delivery.py encode --frames delivery/ --out spot.mp4` converts the frames to Y'CbCr itself (so the stated `--matrix` and `--range` are what is used, whatever ffmpeg's own format negotiation would do), encodes with `--codec-args` (default `-c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p`; pass it as `--codec-args='...'` because the value starts with a dash), writes the tags for `--primaries`, `--tag-matrix` and `--transfer-tag`, reads the stream's tags back, decodes its planes as a tag-following player would and as a guessing player would, and reports:

| Measure | Reading |
|---|---|
| `flat_difference_mean` (as tagged) | colour shift measured in flat areas only (7x7 means where the source is flat), in CIEDE2000 for SDR and BT.2124 dE ITP for PQ and HLG. `likely_cause` ranks interpretation mistakes; when one explains the shift clearly better than "as intended", the finding is `colour-shift` (FAIL) naming it. A shift over `--tolerance` (1.5 dE2000, or 3 dE ITP, since 10-bit PQ quantisation with 4:2:0 alone reaches 1 to 2) that no mistake explains is `colour-shift-unexplained`: compression or quantisation |
| the untagged guess | what a player ignoring tags shows; a shift here but not as tagged means the tags carry the colour: keep them and test the real players |
| `luma_edge_contrast_kept` | under 0.85, thin lines thin out and small gaps close; above 1.15, ringing or sharpening |
| `chroma_edge_contrast_kept` | 4:2:0 halves colour resolution in both directions and 4:2:2 horizontally: red type on blue, coloured hairlines and colour-only data marks smear. Carry fine distinctions in lightness, or deliver 4:4:4 |
| `block_boundary_ratio` | above 1.3, the error sits on the 8x8 transform grid: raise the quality for this content |
| `flat_step_max` | frame-to-frame jumps in the error, usually at keyframes: pumping or breathing |

Frames go in already in the delivery colour space and without alpha (flatten them with `convert` first), with dimensions divisible by the chroma subsampling. For HDR, `scripts/hdr_delivery.py encode` writes the PQ or HLG frames and reports their metadata; `colour_delivery.py encode` then turns those frames into video, given `--primaries rec2020 --matrix bt2020 --transfer-tag pq` (or `hlg`) and a 10-bit codec, for example `--codec-args='-c:v libx265 -preset slow -crf 16 -pix_fmt yuv420p10le -x265-params <the x265_params that hdr_delivery reports>'`, so the HDR10 mastering and light-level metadata travel in the stream. Encode a short representative range at the real settings, inspect frames at full size and in motion, then encode the whole; `colour_delivery.py encode --stride N` analyses every Nth frame of a long sequence.

Test player behaviour rather than assuming it. Apple's colour-managed playback decodes video tagged with the BT.709 transfer using a gamma of about 1.96, so it looks lighter and flatter in the shadows there than in players that display it with BT.1886's 2.4. Deliver the tags the target platform expects, check on the players that matter, and run `trace` on a capture from each. For banding in dark gradients after an encode, a 10-bit encode (`-pix_fmt yuv420p10le` with a codec that supports it) removes most of it; dither or grain helps 8-bit only if it survives the encoder's quantisation, which at low bitrates it often does not.

## Prepare a print from a motion frame

Choose the frame for the print, not for the motion: motion blur, interlacing, compression and temporal noise that pass at 24 frames per second show on paper. Render the frame again at print resolution where possible.

`colour_pipeline_audit.py print --input frame.png --size 297x210mm --ppi 300 --viewing-distance 60 --profile press.icc --out-prefix proofs/a4` reports the effective resolution against the target and against the viewer's acuity (one arc-minute at the stated distance, in cm), the aspect against the paper (decide the crop or border yourself), and, with the output profile, a soft proof, an out-of-gamut map (magenta where a colorimetric round trip moves colour more than `--gamut-threshold`, 2 dE2000 by default), and total ink coverage for CMYK profiles against `--tac-limit`. Get the profile for the actual press, or printer and paper, from the printer; a generic profile proofs generic conditions.

- Rendering intent: relative colorimetric with black point compensation (`--intent relative --bpc`) for most images, which keeps in-gamut colour exact; perceptual for images with large out-of-gamut areas, where compressing everything keeps relationships; saturation only for business graphics.
- `--simulate-paper` shows paper white and ink black (absolute colorimetric). View proofs that way under D50 light or on a calibrated display.
- Decide a print equivalent for each out-of-gamut brand or data colour instead of letting the intent pick it.

## Judge under the conditions of use

A controlled proof (calibrated display, dim room) shows whether the file is right; ordinary use shows whether it works. Test both, separately, before changing a palette.

`colour_pipeline_audit.py viewing --input frame.png --peak 250 --black 0.25 --ambient-lux 300 --reflectance 0.04 --ambient-colour 3000K --pair "#555555/#333333" --out room.png` adds the light the screen reflects (reflectance × lux ÷ π, tinted by the room light) to the display's own, then reports the effective contrast ratio, which dark codes stop being distinguishable, how much chroma is left, and how named colour pairs hold. Offices are often 300 to 500 lux, living rooms 50 to 150, outdoor shade thousands; glossy screens reflect about 4 to 5 per cent. The model is additive reflection only: it does not see viewing angle, panel behaviour or the viewer's adaptation.

On the real devices: raise and lower brightness; switch the display modes the platform has (warm night modes and ambient white adaptation shift white, auto-brightness, HDR on and off, dark mode); play the motion, because slow dark-to-dark transitions smear on some LCD panels (VA especially) and near-black can posterise or flicker on OLED; tilt the screen. Change the asset only once the cause is known: lift essential dark detail, widen the separations that matter, and keep fine detail out of moving near-black areas.

## Validate real-time and on-device output

Offline previews misrepresent engines and devices. Validate in the target engine on the target device while sweeping what changes at runtime: lighting and time of day, camera distance (level of detail, mip and texture streaming), temporal anti-aliasing and upscalers (ghosting on thin bright edges, colour smearing through history), frame-rate dependent effects, HDR and SDR output, post-processing and the engine's tone mapper. Capture device frames and compare them with the offline reference using `trace` (interpretation) and `diff` (where they differ). Put the engine's colour settings in the graph as edges: a texture flagged sRGB that holds linear data (normal maps, masks, roughness), or the reverse, is a silent reinterpretation.

## Installations, projection and mapped surfaces

A wall, a dome or an LED facade becomes part of the image.

1. Measure the light budget. A projector gives roughly lumens × screen gain ÷ (π × area in m²) cd/m² of white on the surface; its black is that divided by its native contrast. Measure the ambient illuminance at the surface with a lux meter. Feed them to `viewing` with `--peak`, `--black`, `--ambient-lux`, and the screen gain or the wall's reflectance (around 0.8 for a white wall) as `--reflectance`. Example: 10,000 lumens on a 20 m² gain-1.0 screen gives about 160 cd/m²; 50 lux of room light adds about 16, so the picture holds at most about 11:1 contrast whatever the file contains, and shadow detail goes first.
2. Match the units. Bring every projector or panel to a common white point and peak (the dimmest unit sets it) and to their common gamut, and blend overlaps with ramps defined in linear light so the summed light stays constant; a ramp authored in encoded values leaves a bright or dark band at every overlap. Check seams from audience positions, with moving content crossing them, at show brightness.
3. Record the survey and calibration: surface geometry, device positions and settings, warp and blend files, measured white and luminance per unit, ambient light. Version them with the content so the mapped result can be rebuilt.
4. Review on the real surface from representative audience positions under the expected light, not on the desktop preview. Revise scale, contrast and placement when the physical presentation removes needed cues: text and fine lines need several times their monitor size at distance, and low-contrast distinctions are the first to disappear in room light.

## Hand off reproducibly

- The graph JSON (with the `ocio_config` and its version), the profiles used, and the commands with their arguments travel with the delivery. LUTs and configs travel only when they are production dependencies and their licences allow it.
- Report numerical checks and appearance proofs separately. Mark any display, player, printer or venue that was not actually tested as NOT RUN rather than inferring its result.

## Completion checks

- [ ] Every stage and edge is in the graph, and the graph audit has no FAIL.
- [ ] Each reported mismatch is traced to a stage, or shown to be none of the listed mistakes, before any regrade.
- [ ] Before and after differences are confined to the intended regions.
- [ ] Every file's alpha convention is stated; compositing happened in linear light, or in the destination's own way, knowingly.
- [ ] Delivered files decode to what was meant, and their tags agree with their pixels.
- [ ] Encodes were checked as tagged and as guessed, with edge and chroma loss and blocking within limits, on representative material.
- [ ] Prints were proofed with the real output profile, and out-of-gamut areas decided.
- [ ] Viewing conditions, devices, engines and venues were tested or marked NOT RUN.
