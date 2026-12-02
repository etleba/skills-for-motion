# Scan and Plate Treatment

> **Load when:** correcting the light, colour, tone and range of scanned drawings, photographed pages and captured plates before they become frames: uneven scan or lamp light, white balance and exposure, histogram, local-contrast and gamma changes, RAW development, bracketed or fused exposures, tone mapping, haze or fog on a plate, merging several captures of one pose, or preparing lettering for text extraction

## Decide what the defect is

Handmade work carries its look in its grain, paper, wobble and tone, so correct only what the capture did, and do it once, the same way, for the whole shot.

| What you see | Cause | Treat |
|---|---|---|
| A gradient across the sheet, a hot spot, a dark corner | scanner falloff, lamp position, page curl | flatten the illumination |
| A colour cast, a shot that is dark or light | white balance or exposure | correct the cast and the level as separate controls |
| Grey paper, faint pencil | low contrast | a tone curve, or a guide-only contrast boost |
| Clipped highlights or crushed shadows | too much range for one exposure | bracket, merge or fuse; or re-shoot |
| Brightness pulsing frame to frame | flicker | the stop-motion reference: fix the source, then `flicker_flash.py correct` |
| Grain, paper texture, uneven line | the look | leave it |

Work in linear light for anything physical (exposure, white balance, merging) and keep a lossless master. Apply one fixed set of settings to every frame of a set-up. A setting that adapts to each frame (automatic white balance, per-frame equalisation, per-frame tone mapping) reintroduces the flicker you are removing. Judge the result at speed.

## Flatten uneven light

`scan_cleanup.py lines --input scan.png --output clean.png --flatten 40` (or `--frames scans/ --out-dir clean/` for a sequence) divides out uneven paper light, estimated as the brightest paper within R pixels, so one threshold works across the sheet; make R larger than the widest line or filled area, or the filter eats it. For photographs with uneven light the same idea comes in more general forms.

- **Retinex-family treatment** estimates the illumination as a heavily smoothed copy in the log domain and divides it out, at one or several spatial scales combined with weights. Choose the scales from the size of the lighting variation and the detail you must keep, and recombine so local contrast and the subject's colour survive. Failure: halos around strong edges, and a flat, over-corrected look where the light was meant to vary.
- **Homomorphic filtering** works in the log domain too: it attenuates the slowly varying part (illumination) and gently boosts the fast part (reflectance) with a smooth high-pass, controlled by a cut-off and a gain ratio, then exponentiates. It corrects slow lighting variation without simply boosting every edge. Use it when `--flatten` leaves a gradient on a photographed page.

## Colour and tone as separate controls

- **White balance** scales the red, green and blue channels in linear light until a neutral reference (the grey card) is neutral. Take it once per set-up from the card and apply it to every frame; keep intended warm or cool light, the subject's colours, and highlight and shadow detail.
- **Exposure** is one gain, in stops, in linear light; check for clipping at both ends afterwards.
- **A power-law tone change** `out = in^g` needs an explicit input range (set black and white to 0 and 1 first) and a stated space: in linear light a value of g below 1 lifts the shadows, but on encoded values the same number acts differently. Check the shadow detail, the highlight compression, and colour shifts (applying it per channel changes saturation; apply it to luminance when colour must hold).
- **Global histogram equalisation** redistributes the values of a channel to flatten its histogram. Use it when a faint scan or plate needs its range spread for a reading task (finding a pencil line to trace), apply it to luminance only, compare clipping, noise and colour effects, and keep it on a working copy for the tracing guide, not on the delivered frame: it turns paper grain into texture.
- **Contrast-limited adaptive equalisation (CLAHE)** equalises tiles with a clip limit, so noise is not boosted without bound. Choose the tile grid and the clip limit deliberately (a small clip limit and a grid of about eight tiles across is a start), inspect the seams between tiles and the amplified noise, and use identical parameters on every frame of a sequence: tile statistics that change with the content flicker.
- **Tone mapping** compresses a high-range image into the display's range. A global curve is stable through a sequence; local operators gain local contrast but create halos and flicker if their adaptation changes between frames. Fix the operator and its parameters for the shot and compare highlight behaviour, colour and halos on the hardest frame.

## More range from the camera

- **RAW development.** Develop sensor data in the right order: black level, lens-shading correction (shoot a flat-field frame), sensor-noise treatment, demosaicing, white balance, then the camera-to-RGB matrix, before any ordinary rendered-RGB operation. Use identical fixed settings for every frame of the shot, never per-frame auto, and export 16-bit PNG for the scripts here. The scripts here read PNG and common image files, not RAW.
- **Bracketed exposures to radiance.** To record more range than one exposure holds, shoot brackets of every frame at identical settings and the same pose, align them (`frame_registration.py` on a tripod set-up, which should need nothing), linearise them with the camera's response, weight well-exposed samples and drop clipped ones, and merge with the exposure ratios. Brackets of different poses ghost. Merge every frame with the same weights, or clipping that differs from frame to frame makes the radiance flicker.
- **Exposure fusion** merges aligned exposures into a display-referred picture with weights for contrast, saturation and well-exposedness, blended through a pyramid so seams vanish. Use it when you want a good-looking image, not recovered radiance; hold the weights steady through a sequence or the result flickers.
- **Haze and fog.** For a veil on a plate (dust, a fogged lens, smoke the shot did not intend), clean the capture first. If it must be removed in processing, use a haze model: observed = scene times transmission plus airlight times (1 minus transmission). Estimate the airlight and the transmission (a dark-channel estimate is the usual one), floor the transmission so dense haze does not blow up the noise, check that depth order and colours are plausible, and keep the parameters fixed through the shot. If the atmosphere is part of the look, leave it.

## Merge captures of one held pose

A held pose shot several times gives a free burst. Align the captures (`frame_registration.py`), merge them to raise the signal (noise falls with the square root of the number of frames) by a mean or, to reject outliers, a median, and where the captures disagree beyond the noise take the reference frame's pixels so anything that moved does not ghost. Merge only captures of the same pose; never across a movement. Check fine detail survives the merge, and that every held frame was merged the same way.

## Lettering for text extraction

To extract text from captured or scanned lettering (subtitles, a transcript, re-setting a hand-lettered sign), take the steps in order: correct orientation and deskew, rectify any perspective, denoise lightly, raise contrast, then threshold adaptively (locally, so lighting does not decide the result). Preserve thin strokes and structural marks (dots, accents, crossbars): inspect them before binarising. Check the output against the original by eye. No text-recognition engine ships with this Skill; the cleaned image is the product, and reading it back is a separate, checked step.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Halos round dark lines after flattening | Retinex or flatten radius too small | enlarge the radius or scale |
| Texture appears from paper grain | equalisation applied to the delivered frame | use it on a guide copy only |
| Brightness differs between frames after correction | per-frame adaptation | one fixed setting set per shot |
| Ghosts in a merged frame | the pose moved between captures | merge only identical poses; use the reference pixel where they disagree |
| Faint pencil disappears after thresholding | threshold before checking thin strokes | adaptive threshold; inspect strokes |

## Completion checks

- Each correction is tied to a capture defect, applied in the stated space with one fixed setting set per shot, and compared with the untreated frame.
- Authored grain, paper and wobble were not removed as if they were noise.
- The treated sequence was watched at speed for flicker and halos, and the master is kept.
