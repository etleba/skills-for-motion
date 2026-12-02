# Look Lock, Display Proof and Handoff

> **Load when:** deciding what is locked and what each shot may adjust; writing look rules another artist must reproduce; exposing shot controls and their override order; assigning looks through a layered scene description; checking shots against the approved look; testing a renderer, denoiser, colour-configuration or asset change for regressions; proofing the look through resizing, sharpening, bit depth, chroma subsampling, codecs, palettes and gamut; proofing it under the viewing conditions of each display; or packaging the look for handoff.

## Contents

Lock relationships, not only values; test the rules by rebuilding from them; controls shots can use; looks assigned through scene composition; check shots against the approved look; regress after a pipeline change; proof the look through delivery; proof the viewing conditions; hand off; failure signatures; completion checks.

## Lock relationships, not only values

A lock protects what makes the look recognisable while leaving shots room to work. Lock the relationships that define it: the response of each material family, light ratios, palette roles, texture scale relative to object size, the edge hierarchy, the display transform and its version, and the renderer and denoiser settings that change appearance. Leave adjustable whatever must follow the shot: an exposure trim within a range, key direction to match the set, atmosphere density, grain amount within its range.

For every locked relationship write three things: the value or range, the reason tied to the intended read ("roughness of painted wood stays 0.45 to 0.6: below it the boards read as plastic under the hard key"), and a counterexample showing what a break looks like. Take ranges from the wedge that found them (`look-thesis-and-wedge-plan.md`): its passing range is the tolerance. A lock with single values and no ranges gets broken silently by every shot that needs to adapt; a lock that covers everything prevents necessary adaptation.

A deliberate departure is an exception, not drift: record the shot, the parameter, the reason and where the look returns to the lock.

Write the lock as JSON following `assets/look-lock.schema.json` (`locks` with `value` and optional `tolerance`, `unit` and `why`; `shots` with `id` and the `parameters` each shot actually uses; `exceptions` with `shot`, `parameter`, `reason` and `returns_at`) and run `scripts/look_lock.py params --spec lock.json --output params.json`. The script checks the spec against the schema first and stops with exit 2, naming every mismatch, when it does not fit. It then compares each shot's numeric parameters with the locked value and tolerance and its categorical ones for equality, reports declared exceptions as declared, and warns on `look-drift`, `missing-parameter` and `exception-without-reason`.

## Test the rules by rebuilding from them

Rules that only their author can apply are not a lock. Give the written rules, without the approved frames, to someone who did not make the look, or rebuild a representative scene from them yourself after a break. Compare the rebuild with the approved frames side by side and with `look_lock.py signature` (below). Every place where the rebuild diverges marks an ambiguous rule: add a control, a range, an example frame or a counterexample, and rebuild again. Keep the expressive variation the rules allow; tightening a rule until every shot looks identical removes the shot-level expression the lock was meant to leave.

## Controls shots can use

Shot artists need a small set of controls that act on the look, not on the node graph:

- named by their visual effect (wear amount, highlight breakup, atmosphere depth, edge breakup), each with a useful range (the passing range from the wedge) and a reset to the locked value;
- a before and after comparison of the shot with the control at its locked value;
- debug views of what the control drives: material ID, roughness, masks, anchor density, the wear map;
- an explicit order of precedence, visible to the artist: shot over sequence over asset default, local over global. A control whose effect depends on a hidden global setting is a trap; so is one with no way back to the lock.

## Looks assigned through scene composition

When looks are bound through a layered scene description (USD or an equivalent composition system):

1. Bind materials and look parameters to stable object identities (prim paths or asset IDs), never to display names that change between versions.
2. Know which opinion wins. Within one layer stack the stronger (earlier) layer wins. Across composition arcs, USD's order is local opinions, then inherits, variant sets, references, payloads and specialises, strongest first. A shot override authored in a weaker arc than the asset's own opinion does nothing and gives no warning.
3. Use variant sets for coherent alternative looks of one asset (clean, damaged, wet) selected per shot, references to bring assets in, and payloads to defer heavy data until it is needed.
4. Reconcile time before overriding anything animated: time samples inside a referenced asset pass through the reference's layer offset and scale, so an override written in the asset's frame numbers but meant for the shot's (or the reverse) lands on the wrong frame. Author it in the layer whose time it uses, and check the frame where it lands.
5. After the override, inspect the composed value at the shot's own frames, then render.

## Check shots against the approved look

`scripts/look_lock.py signature --reference approved_a.png [--reference approved_b.png] --shot sh010=sh010_0101.png --shot sh020=sh020_0057.png [--neutral x,y,w,h] [--tolerance exposure_stops=0.2] --output signature.json` measures each frame's look signature and reports drift from the averaged references (hue is averaged on the circle):

| Component | Measure | Default tolerance |
|---|---|---|
| exposure | median luminance, in stops | 0.3 stops (`exposure_stops`) |
| contrast | 5th to 95th luminance percentile, in stops | 0.5 stops (`contrast_stops`) |
| clipping and crushing | share of clipped pixels and of crushed blacks | 0.01 and 0.02 (`clipped_fraction`, `crushed_fraction`) |
| chroma and hue | mean Oklab chroma (relative) and chroma-weighted hue | 15% (`chroma_relative`), 10 degrees (`hue_degrees`) |
| detail | micro and meso band strength (relative), what a denoiser or texture filter changes | 25% each (`micro_detail_relative`, `meso_detail_relative`) |
| white balance | Oklab a and b of a grey card given by `--neutral`, present in every frame | 0.008 (`neutral_ab`, about 3 CIEDE2000 on an 18% grey) |

Content moves a signature as honestly as drift does: a darker set lowers exposure, a new subject changes hue. Read the drift beside the frames, and declare a real content difference rather than widening the tolerance. On a turning test object, frame 6 matched frame 0 within every default tolerance; a 4-sample render of the same view showed micro detail up 69% (sampling noise read as detail) and clipping up 2.6%; a warming CDL with 0.85 saturation showed chroma down 25%.

**Choosing a colour difference.** Use CIEDE2000 on registered frames viewed under the same condition, as `regress` does, and Oklab distance for neutral drift and for reasoning about hue and chroma separately. State the reference frame and the viewing condition with every number. As a rough guide, a CIEDE2000 under 1 is not visible side by side, 1 to 2 is visible to a careful eye, and above about 3 is visible in ordinary viewing; large values say "large" rather than "how large". No formula is perfectly uniform, and saturated blues are where CIELAB-based differences mislead most, so inspect those regions by eye.

## Regress after a pipeline change

A renderer upgrade, a new denoiser, a colour-configuration change, a new display transform or an updated texture set can each move the look without anyone touching it.

1. Render the same frames before and after: the shader ball and target-geometry suite under the diagnostic rigs, plus representative shot frames, including moving ones, with the same camera, sampling and seed where the renderer allows.
2. Run `scripts/look_lock.py regress --before v1/ --after v2/ --maps maps/ [--threshold 2.0] [--align] [--match order] --output regress.json`. Frames pair by file name; `--match order` pairs by sorted position when names carry a version and refuses folders of different lengths, because one dropped frame would shift every later pair. `--align` removes a whole-frame translation (a nudged camera) before differencing. Each frame gets CIEDE2000 mean, 95th percentile and maximum, the share of pixels changed beyond `--threshold`, exposure, chroma and micro-detail change, and a heat map. A before frame with no counterpart after, or a frame that changed size, is a FAIL; a frame that exists only after, or more than 0.1% of pixels beyond the threshold, is a WARN.
3. Judge the images separately from the map. The map shows where something changed, not whether it is better: look at before and after side by side at delivery size and in motion. Then accept the change into the lock (update the reference frames, signature and versions) or revert it. A denoiser that removes noise also removes fine texture: read `micro_detail_change` on the hero material.

Comparing the object-pinned and screen-pinned texture versions of a 12-frame turntable put the change exactly where the texture space differs: about 7% of pixels beyond 2 CIEDE2000 on every frame, 95th percentile 3.5, all of it on the torus.

## Proof the look through delivery

The approved frame is not what the audience sees. Run the real delivery path on it before approval:

`scripts/output_proof.py proof --master approved.png --chain "scale:1920x1080,bits:8d" --chain "scale:1280x720,encode:h264:23" --chain "scale:1280x720,sharpen:0.6:1.0,encode:vp9:32" --protect title=x,y,w,h --protect face=x,y,w,h --outdir proofs/ --sheet proofs.png --output proof.json`

Use `--frames dir/` instead of `--master` for a short sequence, because codecs treat motion differently from a still. Chain steps run in the order written:

| Step | What it does |
|---|---|
| `scale:WxH` | linear-light, premultiplied resize with `--filter` (default lanczos3) |
| `sharpen:AMOUNT:SIGMA` | unsharp mask on luma, to see what output sharpening adds |
| `bits:N` or `bits:Nd` | quantise to N bits, without or with triangular dither |
| `chroma:420` or `chroma:422` | BT.709 Y'CbCr round trip with subsampled chroma |
| `encode:CODEC:Q` | a real encode and decode through ffmpeg: h264, hevc, vp9 or av1 at CRF Q, mjpeg at q:v Q, as 8-bit 4:2:0 BT.709 limited range converted in numpy so ffmpeg acts only as the codec |

Each result is compared with the master resized to the same size without the chain: CIEDE2000 mean, 95th percentile and maximum, survival of micro and meso detail, banding and whether dither is present, the overshoot the chain adds beside edges (`ringing_added_vs_reference`), edge width before and after, and for each `--protect` region its 95th-percentile colour error and the edge contrast it keeps. It warns at a 95th percentile above 3, micro survival below 0.5, added overshoot, banding without dither, and a protected region above 3 or keeping less than 0.8 of its edge contrast. An encode that cannot run is reported NOT RUN with the reason, never passed; the report names the ffmpeg it used.

On a 480x270 test frame, 4:2:0 alone changed the 95th percentile by 0.9 and 8-bit by 0.6; H.264 at CRF 28 and 240x136 changed it by 6.3, kept 83% of the fine detail and moved the protected torus by 9.6; sharpening before a VP9 encode added 30 levels of overshoot and raised the torus's edge contrast to 1.43 times the reference, visible as dark halos round the hole.

Decisions the proof settles:

- **Sharpen last and lightly.** Output sharpening belongs after the final resize, at a radius matched to the detail it restores in delivered pixels and the smallest amount that restores it. Compare against the same chain without `sharpen`: halos, broken small text and amplified compression blocks mean less or none.
- **Grain and fine texture.** Codecs discard fine detail first. When micro survival falls below about half, the grain is costing bits without reading: enlarge the grain and lower its strength (`lookdev_builder.py grain --size`), move the cue to a coarser band, or accept the loss on purpose.
- **Banding.** Smooth gradients in 8-bit delivery need dither or more bits, and an encode can strip dither again, so proof `bits:8d` followed by the encode, not the dither alone.
- **Protected regions.** Text, faces, logos and brand colours get `--protect`. Chroma subsampling smears thin saturated details (a thin red rule fails 4:2:0); widen the detail, change its lightness contrast or protect it in the edit.
- **Wide-gamut masters.** Give `--primaries display-p3`, `rec2020` or `acescg` when the master's linear light uses those primaries; the report states the share of pixels outside sRGB, which these proofs clip (see gamut below).

**Converting a sequence for delivery.** Convert the master sequence to the declared output canvas, channel depth, colour interpretation and alpha form as separate new files, never over the masters. Decide each step on purpose: the resampling filter; filtering in premultiplied form and writing straight alpha only where the format expects it; primaries and transfer conversion; and precision (16 to 8 bits with dither). Decode every output and compare it with the master through `output_proof.py proof --frames`.

**Indexed palettes.** When the look ships as GIF or another indexed format, build one palette from representative frames of the whole sequence, including rare states that matter (a two-frame flash, the hero colour that appears only at the end); give entries to the colours the eye studies; dither only where texture hides it, because dither that changes from frame to frame crawls on flat colour. This Skill has no palette encoder: encode with the delivery tool, export the decoded frames as PNG and compare them with the master frames using `look_lock.py regress --before master/ --after decoded/ --match order --maps maps/`.

**Previewing what a codec removes.** Before running encodes, a block transform shows whether fine grain or texture will survive. Take an 8x8 block (the JPEG transform size; H.264 uses 4x4 and 8x8 integer approximations of the same transform) from the textured region, transform it with a type-II DCT (`scipy.fft.dctn(block, norm="ortho")`), zero or coarsely quantise the high-frequency coefficients towards the bottom right, and reconstruct with the matching inverse (`scipy.fft.idctn(coeffs, norm="ortho")`). The inverse must match the forward transform's type and normalisation or the block comes back scaled. Grain that survives only in the discarded coefficients will turn into blocks or vanish. The `encode:` chain remains the proof.

## Proof the viewing conditions

**Gamut.** When a wide-gamut master is delivered in sRGB or Rec. 709 and more than about 0.1% of pixels fall outside, decide the mapping before delivery. Clipping each channel shifts hue and flattens gradients in saturated highlights. Prefer reducing chroma while holding lightness and hue (in Oklab's polar form): for each out-of-gamut colour, search between zero and the original chroma for the largest that fits, by bisection to a stated tolerance. Handle the ends explicitly, since near black and near white almost no chroma fits, and check the encoded output, because a later transform or encode can push values out again. Implement the mapping once in the look or output transform, not per shot, and proof the mapped master here.

**Viewing condition.** Appearance depends on the viewer's adaptation, the background and the surround, not only on the pixels: the same image looks lower in contrast as the surround darkens, and a white point the viewer has adapted to reads as neutral. When the delivery is watched under conditions unlike the grading room (a cinema against a bright office, a dark living room, a phone outdoors), either predict the destination appearance with a colour appearance model (CIECAM02 or CAM16, stating adapting luminance, background and dim, dark or average surround) and solve the reproduction for it, or use an output transform designed for that surround. Make the adjustment in the output transform, never in the materials, and confirm it on the device.

**Ordinary use.** Keep the controlled proof (calibrated display, dim room) separate from proofs in ordinary use: a phone outdoors at full brightness, a laptop in an office, an OLED in a dark room, a television in vivid mode or with motion smoothing, HDR against SDR mode, a night-shift white point, off-axis viewing. Look for lost saturation and shadows lifted by veiling glare in bright ambient light, neutrals shifted by white-point adaptation, smearing as dark OLED pixels switch on during motion, and atmosphere and depth cues flattening. Confirm a problem on the device before changing the palette; the fix is often shadow separation or mid-tone contrast in the delivery grade rather than a material change.

**Record the conditions.** List every required condition and its proof in JSON following `assets/proof-coverage.schema.json` (`required_conditions`, `proofs` with `condition`, `status`, `evidence_path` and `notes`, and an optional `base_dir`) and run `scripts/output_proof.py coverage --spec proofs.json --output coverage.json`. The spec is checked against the schema first (exit 2 when it does not fit). Evidence is a delivered frame, a proof sheet or a capture from the target device under the condition; each file is opened, decoded and hashed. A required condition with no proof, or evidence that is missing or does not decode, is a FAIL; a status with no evidence file is a WARN. A condition nobody could test stays NOT RUN.

## Hand off

The handoff lets another department reproduce the look without its author:

- the written rules with ranges, reasons and counterexamples, the lock spec and its `params` report;
- approved reference frames and their `signature` report;
- LUTs or CDLs with the input encoding they expect and their output (build with `lookdev_builder.py cube-lut`, prove on a real frame with `apply-lut`);
- the display or view transform by name and version, and the colour interpretation of every texture and frame;
- renderer, version, denoiser and every setting that changes appearance; the shader-ball and target-geometry suite renders;
- the shot controls with ranges, resets and override precedence;
- the delivery proof sheets and the coverage report, with NOT RUN conditions named;
- declared exceptions and where each returns to the lock.

Ship only real dependencies, with exact versions, and only what the rights allow. Research boards and wedge histories stay out of the package. Record the job in `assets/developing-looks-production-template.md`.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| shots drift slowly away from the approved look | no tolerances, undeclared exceptions | `signature` on every shot; declare exceptions with their return |
| shot artists cannot adapt the look | everything locked as single values | move shot-dependent parameters into ranges with resets |
| an override has no effect | authored in a weaker composition arc, or at the wrong time offset | inspect the composed value at the shot's frames |
| the look changed after an upgrade | pipeline change never regressed | `regress` before and after; accept into the lock or revert |
| grain turns to blocks on delivery | codec discards the fine band | proof the encode; larger, weaker grain |
| halos round edges after delivery | sharpening before the resize, or too strong | sharpen last, less |
| thin saturated details smear | chroma subsampling | protect the region; widen or add lightness contrast |
| saturated highlights flatten in sRGB | per-channel clipping of a wide-gamut master | chroma-reducing gamut mapping in the output transform |
| right in the grading room, wrong on the phone | viewing condition never proofed | proof the real conditions; adjust the output transform |
| another studio cannot reproduce the look | missing transform, version or LUT encoding | complete the handoff package |

## Completion checks

- [ ] Locked relationships, adjustable ranges and declared exceptions are written with reasons and counterexamples, and `params` runs clean or with every warning explained.
- [ ] Someone else rebuilt a scene from the rules, and the ambiguities found were fixed.
- [ ] Shot controls have ranges, resets, debug views and a visible override order.
- [ ] Every shot's signature sits within tolerance or its difference is explained.
- [ ] Every pipeline change since approval was regressed and accepted or reverted.
- [ ] The look was proofed through each real delivery chain, including the encode and any palette or gamut conversion, and watched on the target displays in their real conditions.
- [ ] The coverage report lists every required condition with evidence, or NOT RUN.
- [ ] The handoff package reproduces the look without its author.
