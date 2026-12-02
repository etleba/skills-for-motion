# Diagnostics and Validation

> **Load when:** checking delivered badge media, capturing animation frames for inspection, diagnosing a broken transition or a stale embedded image, measuring encode quality, finding concurrent motion, or reporting what a check does and does not establish

## Check each layer with the tool that can see it

| Layer | Question | Tool |
|---|---|---|
| Container | format, size, frames, delays, play count, palette, colour metadata | `badge_media_inspect.py` |
| SVG document | host-blocked features, timing, infinite runs, settled state, fonts, accessible name | `badge_svg_lint.py` |
| Frame folder | numbering, decoding, size drift, identical neighbours | `badge_frame_sequence.py inspect` |
| Encode fidelity | decoded frames against the master, timing read back | `badge_raster_encode.py --report` |
| Repetition | seam, holds, focal events, stable regions, total run | `badge_loop_audit.py` |
| Flashing and moving area | flash screening, area-time exposure | `badge_motion_exposure.py` |
| Colour | text contrast, state colours by theme, colour-vision confusions | `badge_colour_check.py` |
| Bundle | paths, hashes, pairs, budgets, embed snippet | `validate_badge_bundle.py` |
| What people see | key frames at 1x and enlarged on each background | `badge_review_sheet.py` |

A manifest check is not an image check, and no tool judges whether motion is readable, elegant or right. Run the tools on the delivered files, then look.

## Capture browser-rendered motion at controlled times

To inspect SVG or web motion frame by frame, or to produce raster frames:

1. Load the artwork in a headless browser with a fixed viewport and device-pixel ratio, and wait until fonts and images have loaded and layout has settled.
2. Seed any randomness before the scene initialises.
3. Seek, do not wait: pause SMIL with `svg.pauseAnimations()` and set `svg.setCurrentTime(t)`; pause CSS and Web Animations with `document.getAnimations()` and set each `currentTime`. Wall-clock waiting gives different frames on different runs.
4. Let the frame finish rendering, then capture. Use greyscale text antialiasing (`--disable-lcd-text` in Chromium) so captures carry no subpixel colour fringes, and a transparent background when you need alpha.
5. Capture with reduced motion forced on as well (`--force-prefers-reduced-motion`), and confirm it shows the settled state.

## Diagnose a transition that misbehaves

Trace it in order: the trigger (did the class or attribute change when expected?), the resolved start and end values (computed style, not authored values), whether the property interpolates (some values jump: `display`, `auto` sizes, mismatched transform lists), the element's lifetime (removed before its exit finished?) and other writers of the same property (a second animation, a hover rule, an inline style). Read the actual animation timeline and computed styles in the browser's tools, then fix the responsible trigger, cascade, transform composition or fill behaviour.

For a micro-widget that stutters, trace the animated property through the rendering pipeline. Animating `transform` and `opacity` usually stays in compositing; animating width, top, box-shadow, filters or SVG geometry can force layout or paint every frame. Record a performance trace on the target device, find the stage that takes the time, and choose an equivalent property or less work.

## Find moments of concurrent motion

When several parts animate, list each track's start and end and sweep through the events in time order to find when the most tracks are active at once and which they are. Decide first whether a zero-length event counts, whether end and start at the same instant overlap, and how repeats and hidden tracks count. Look at those peak moments: if the important change shares its moment with decoration, move start times, shorten tracks, group them or drop one. The count is a pointer to where to look, not a measure of attention or cost.

## Measure encode quality with stated settings

- **PSNR** compares two aligned images of the same size: `10 * log10(MAX^2 / MSE)`, with MAX the range (255 for 8-bit). State the channels (RGB, luma only, with or without alpha) and the reference, and look at where the error sits; a high average can hide a ruined glyph.
- **SSIM** compares local luminance, contrast and structure; state the window (commonly an 11-pixel Gaussian with sigma 1.5), the constants and the data range, and apply it to compatible images (same size, colour space and alignment).
- At badge size, read the text on the decoded frame, too. Numbers do not tell you whether "1.10" became "1.1O".

## Spot broken exports by size

In a series of comparable files (frames of one animation, the same badge in many states), a file far larger or smaller than the series median often marks a blank or missing frame, a changed encoder setting or a scene change. Compare like with like (same format and dimensions), then open the flagged files: content complexity, keyframes and longer exposures can legitimately change size. Size alone never establishes quality.

## Check text survives the pipeline

When a badge's text passes through rasterising, palette reduction, lossy coding or upscaling:

- Read the delivered text at delivered size, by eye, and with OCR where useful. For OCR on captured or photographed badge text, prepare the image for the task: correct rotation, crop, enlarge with a plain filter, raise contrast and threshold, keeping thin strokes and punctuation intact.
- If you upscale a tiny text-bearing badge (to recreate or document it), use a text-aware path and validate against the intended string: compare glyph shapes and the OCR or manual reading, not general sharpness. A plausible-looking upscale can invent letters.

## Diagnose stale embedded media across layers

A badge that shows an old image or an old frame can be stale at three independent layers: the origin file was never regenerated; the HTTP response tells clients to keep an old copy; or a separate proxy or client cache (an image proxy such as Camo, a CDN, a chat preview, the browser) is serving a copy the origin no longer has.

1. Fetch the origin directly, bypassing known proxies. If the origin is old, fix the generation pipeline; nothing downstream will help.
2. If the origin is current, inspect the response a real client gets: status, `Cache-Control`, `ETag`, `Last-Modified`, and whether a conditional request returns 304 when it should return the new file.
3. If the headers describe the new file but people still see the old one, compare hashes or timestamps at each hop (origin, proxy URL, what the page rendered) to find the layer.
4. Match the remedy to the layer: regenerate at origin; set explicit cache semantics with a validator (an `ETag` or `Last-Modified`; `Cache-Control: no-cache` asks for revalidation, it does not forbid caching); use versioned file names; or request the specific cache's purge. A cache-busting query string fixes a caching problem but not a stale origin, and regenerating does not fix a cache.

## Report narrowly

- Say what each check ran on and what it establishes ("the delivered GIF has 7 frames, 2200 ms, plays once").
- A structural PASS is not design approval.
- Keep warnings; do not silence them to make a release green.
- Mark device, host or app tests you could not run as NOT RUN.
- Re-run the checks on the final package, not the working folder.

## Failure modes to catch

- One PASS treated as certification of everything.
- Only self-tests run, with no project files.
- Captures taken by waiting, so frames differ between runs.
- Validation of the working folder instead of the delivered package.
- A cache-busting fix for a stale origin, or a regeneration for a cache problem.

## Completion checks

- [ ] Each layer was checked with a tool that can see it, on delivered files.
- [ ] Animation frames were captured by seeking, with reduced motion checked.
- [ ] Encoded text was read at size; quality numbers state their settings.
- [ ] Stale-media reports name the layer before the remedy.
- [ ] The final package was re-validated, and untested hosts are NOT RUN.
