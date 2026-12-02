# Delivery Variants and Handoff

> **Load when:** you are delivering a logo animation: choosing formats, recomposing for aspect ratios, producing durations, encoding GIF, APNG, WebP, MP4 or WebM, setting loop, poster and static partners, writing alt text and links, producing a print still, deciding on Lottie, or handing the package over.

Deliver the exact candidate that was reviewed, in every form it must exist, with each file decoded and checked. A request for a setting is not a delivered result.

## 1. The delivery manifest and the check

List every deliverable in a manifest (`assets/delivery-manifest.schema.json`): id, role (`animation`, `static`, `poster`, `loop` or your own), path, declared format, aspect, duration, hash and a `static_partner`. State the requirements: roles that must exist, the required durations and aspects, tolerances, a `safe_area`, byte and play-time budgets, a `master` still, and the tolerance for the settled frame.

`scripts/delivery_variants.py check manifest.json` decodes every file and compares what it finds with the declaration and the requirements:

- real size, reduced aspect ratio, frame count, play time, loop, alpha, bytes and SHA-256 (GIF, APNG and WebP through Pillow; MP4, MOV and WebM through ffprobe and ffmpeg; SVG by parsing, including its SMIL length);
- `aspect-mismatch` and `duration-mismatch` where the file is not what the manifest says, with the real values;
- the duration by aspect matrix on real values within `duration_tolerance_s` and `aspect_tolerance`, so "2s" and "2.0s" are one duration and a 4:3 file does not satisfy 16:9 (`missing-variants` lists what is absent);
- required roles, and the hash when declared;
- the mark inside the central `safe_area` in every sampled frame (`outside-safe-area`), a blank poster, GIF delays under 20 ms, a loop role that does not loop, files over budget;
- the last frame against the static partner or the master (`settled-frame`).

The older forms still read: `{"required_durations": [...], "required_aspects": [...], "variants": [...]}` and `{"deliverables": [...], "requirements": {"require_static", "require_poster", "require_loop"}}`. `scripts/delivery_variants.py inspect FILE...` reports what files really are without a manifest.

## 2. Recompose for each aspect ratio

A crop is not a variant. Recompose focal hierarchy, type and spatial relationships for each materially different aspect ratio and content density, holding identity relationships fixed rather than coordinates. Fix the scaffold (margins, modules, baselines, alignment families), decide whether it stays, moves or changes state, and keep clear space and the safe area. Build crop variants that preserve identity and an intentional off-frame continuation; test their resolution through motion and in the alternate formats, and avoid accidental amputations and unearned scale tension.

`scripts/delivery_variants.py reframe MARK.svg --aspects 16:9 9:16 1:1 --outdir variants --safe-area 0.9 --mark-fraction 0.6 --background "#ffffff"` writes one SVG per aspect with the mark placed inside the safe area at the stated share, and warns when the mark would span less than `--min-share` of the short side. For a shape the mark cannot serve (a narrow banner, a stacked social card) supply a different lockup: `--lockup 9:16=stacked.svg`. Then point the same timeline at each variant: `mark_motion_builder.py render --timeline sting.json --svg variants/variant-9x16.svg --frames-dir frames-9x16`, which needs the same element ids.

## 3. Choose the format by the host

| Format | Strength | Limit |
|---|---|---|
| SVG with SMIL or CSS | small, sharp, settled-first, no script | SMIL ignores reduced motion; hosts differ |
| GIF | works almost everywhere | 255 colours, binary alpha, delays under 20 ms raised |
| APNG | alpha, full colour | not everywhere; large |
| WebP (animated) | alpha, small | host support; encoder merges identical frames |
| MP4 (H.264) | broadcast and web video | no alpha, even dimensions, colour matrix must be tagged |
| WebM (VP9) | alpha in browsers | alpha needs the libvpx decoder to read back |
| Lottie | vector player contract | supported features per player |

Lottie is a player contract: map geometry, anchors, frame rate, keyframe times, in and out points and asset references to the intended sequence, and test the actual player for supported properties and for the way packaged assets resolve. This Skill does not export Lottie; if you author one elsewhere, check it against the settled frame and the timeline here.

Link or embed images for the real renderer and host, resolve paths consistently, and package or inline the dependencies that must travel; size any raster for its greatest on-screen footprint.

## 4. Encode, then decode and compare

`scripts/delivery_variants.py encode frames --output tern.gif|tern.png|tern.webp|tern.mp4|tern.webm [--background "#ffffff"] [--loop 0] [--crf 18] [--lossy]`. Frames are a PNG folder with `frames.json` (written by `mark_motion_builder.py render` and `signature_timing.py retime`).

- **GIF** gets one palette built from frames sampled across the whole animation (up to 40, including the first and last), so rare states are in the palette; dither is off; delays are rounded cumulatively to centiseconds so the total time is preserved; a transparent index is reserved when the frames have alpha, with disposal 2 so trails do not build up.
- **MP4** converts RGB to Y'CbCr in the scale filter with a BT.709 matrix and tags it, in limited range; with alpha the frames are composited on a background (white unless you say) and the tool says so. Dimensions are made even.
- **WebM** keeps alpha as `yuva420p`.
- **After writing**, the tool decodes the file and compares each decoded frame with the source frame displayed at the same time (so merged identical frames and rounded delays are judged fairly), reports frame count, play time and the worst mean error, and warns when the error exceeds the limit. Encoders merge identical neighbours (GIF and WebP), so the decoded frame count can be lower with the play time kept.

## 5. Static partner, settled frame and play policy

- **Static partner.** Every animated file ships with a same-size still of the settled state, and the last frame must equal it. Compare the previous or reference image with the revised one as an overlaid difference to find unintended changes, then judge the images themselves for improvement; `check` reports the numeric difference.
- **Poster.** The first frame should show the mark or be an intentional blank.
- **Bound the repeats.** Limit a repeating animation by time, iterations or visibility, settle into an informative stable state, and define deliberate restart or resume. A continuing process may continue; decorative movement may not.
- **Reduced motion.** Provide the static or quick-swap equivalent for essential meaning.

## 6. Words, links and codes

- **Alt text.** Write the motion's essential subject, action and result, or the destination and function when the image is a link or control, in concise contextual text; put longer explanation adjacent when it cannot fit.
- **Action links.** An animated image is not interactive because its pixels resemble controls. If it links, make the outer link open the intended destination, construct and encode the destination's supported parameters, inspect the decoded target, and provide an ordinary alternative when the client cannot handle it.
- **Machine-readable codes** on an end board are a deliberate transfer operation: record payload, error-correction level and minimum module size before design, keep a decodable version through compression and styling, never animate the code, confirm the destination is current, print the address beside it as text, and decode the delivered file at its delivered size.
- **Print stills.** For a physical print from a motion mark, use the intended dimensions, enough raster sampling, a suitable colour profile, and a soft-proof or output check.

## 7. Rights and the handoff

Hand over together: the master SVG and its layers, the timeline JSON, the rules file with the measured signature, the frames and encodes, the manifest and the `check` report, and the list of what was not run. Record where each asset came from, the permission and version, and the immutable rules (geometry, lockup, clear space, colour, type, motion). Keep approved behaviour separate from exploratory studies, state which applications and devices were really reviewed, and use NOT RUN for approvals not obtained. Do not embed restricted source assets in a reusable package without permission.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| A 4:3 file listed as 16:9 | declared, not decoded | run `check` and read the real aspect |
| GIF colours shift between frames | per-frame palettes | one palette from sampled frames |
| Light halo on dark pages | binary alpha over white | matte per theme or use APNG, WebP, WebM |
| Video colours look wrong | matrix not tagged or converted | BT.709 conversion and tags |
| Last frame differs from the still | an unsettled track | settle on the artwork's values |

## Completion checks

- [ ] Every required role and the duration by aspect matrix exist as decoded files.
- [ ] Each animated file has a same-size static partner and its last frame matches.
- [ ] Encodes were decoded and compared; frame count, play time and error are known.
- [ ] Alt text, links and codes are specified and tested; rights and NOT RUN items are recorded.
