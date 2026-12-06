# Photosensitive Flicker and Flash Safety

> **Load when:** anything flashes, strobes, pulses in brightness or saturated red, cuts between very bright and very dark shots, alternates high-contrast patterns, or flickers through an effect, a codec or a loop; when an action game or interface adds hit flashes; or when a physical work (a zoetrope, a strobe turntable, a projection) flashes by design.

## The rule and the one exception

More than three general or red flashes in any one second over more than the area limit is not delivered. The only exception is a stated, warned context that the user has accepted, such as strobed physical work. A context counts as stated and warned only when all of these are true:

1. the work, its flash rate, the area it covers and how long it lasts are written down;
2. the warning reaches the viewer before the work starts and wherever the work is listed, not inside the work or in small print;
3. the user has accepted that risk for that context in so many words;
4. a non-flashing route is offered wherever the work can reasonably be shown another way.

The same sentence governs colour work and frame-by-frame work. A physical viewer that flashes once per slit view (a zoetrope seen through slits, a strobe turntable) is a stated, warned context when those four things are done; the tool still measures it and reports WARN, not PASS.

## What is measured

The screen follows WCAG 2.2.

- **General flash:** a pair of opposing changes in relative luminance of 0.1 or more (10% of the maximum), where the darker state is below 0.80. Changes are measured between successive peaks and valleys, not between neighbouring frames, so a slow fade is one change and a flicker riding on a fade is several.
- **Red flash:** a pair of opposing transitions where one state has R/(R+G+B) of 0.8 or more and the two states differ by more than 0.2 in CIE 1976 u'v'. The script takes R, G and B in linear light by default, which flags more colours; `--red-basis encoded` uses encoded values and flags fewer.
- **Count:** a flash is a pair, so three flashes in a second is six opposing transitions. Seven or more in any one-second window is more than three flashes. A window is half open: two transitions exactly one second apart do not share one.
- **Area:** content passes when the flashing region is no more than 25% of a 10-degree field. For ordinary screens the field is estimated as a 341 x 256 CSS px rectangle placed anywhere on the picture, so the limit is 21,824 CSS px of flashing pixels inside any such window. The script finds the worst window, not the whole-frame total, and scales it by `--display-css` (the size at which the picture is shown) and `--field-css`.
- **Fine balanced patterns:** WCAG excuses fine noise or a checkerboard with squares under 0.1 degree. Pixel tracking cannot judge that, so it reports such patterns as flashing. `--smooth N` box-filters first to apply the exception; a person must confirm that the pattern really is that fine and balanced.

A whole-frame mean luminance, a single maximum frame difference or keyframe values in the timeline are not this test. A flash in one corner can fail while the frame average barely moves.

## Procedure

1. Render or export the delivered file. Screen the file people will see (the encoded video, the GIF, the APNG), at its real frame rate and timing. Keyframes and source projects hide flicker added by blur, noise, temporal dithering, alpha-edge chatter and encoding.
2. Run `scripts/flash_luminance_audit.py` on it: `flash_luminance_audit.py cut.mp4 --display-css 1920x1080 --map worst.png`. For a folder of stills give `--fps` or `--durations`. Transparent images are composited over each `--background` (white and black by default). A loop is replayed across its seam automatically (`--plays 0` forces it). Frames are screened at full resolution by default. `--analysis-width` is faster, but downscaling blends flashing edges into their surroundings and moved the measured area by up to about 10% on Trace Center's test media, so a result within 80–120% of the limit at reduced width carries `near-limit-at-reduced-resolution` and needs a full-resolution rerun.
3. Read `backgrounds.<colour>.general` and `.red`: the largest number of transitions in a window, flashes per second, flashing area in CSS px against the limit, the bounding box of the worst region and its time. `--map` writes a picture of where flashing pixels sit (red for general, blue for red flashes), so the cause can be found.
4. Correct at the source (below), re-export, and screen again. A fix that passes in the project and fails after the encode is not a fix.
5. Screen every delivered size and crop. A smaller export can flash a larger share of its picture; a larger display scales the flashing area up. Use `--display-css` for the real display, and for a projection or installation derive the 10-degree field from viewing distance (the field is about 17.5% of the viewing distance across) and pass it as `--field-css` in CSS px.

When no frames exist yet, the script reads two authored forms. `series.json` holds regional luminance (and optional RGB) samples with times and area fractions: `{"regions": {"left": [{"t": 0.0, "luminance": 0.1}, ...]}, "display_css": [1280, 720]}`. `events.json` holds flash events with times, area fractions and optional regions. Both are planning aids: they cannot tell whether an event is a flash, and a whole-frame region hides a local patch. Rerun on rendered frames before delivery.

## Reading the result

| Status | Meaning | Action |
|---|---|---|
| FAIL `general-flash` or `red-flash` | seven or more transitions in a second over more than the area limit | correct at the source and rescreen |
| WARN `...-below-area-limit` | the rate is exceeded but only in a region under the limit | allowed by the area exception; remove it where the message can be sent another way, and check the region is not larger on other displays |
| WARN `near-limit-at-reduced-resolution` | `--analysis-width` was used and the area is within 80–120% of the limit | rerun without `--analysis-width` before relying on the verdict |
| WARN `...-warned-context` | over the limit inside a context given with `--warned-context` | confirm the four conditions above; the tool cannot see the warning |
| PASS | no pixel exceeded three flashes a second over the limit | screening result only |

Small WARN results from codecs are real: an exact 3 Hz test clip encoded with H.264 showed one column of twelve pixels with eight transitions because the encoder overshot at a bar edge. That is under the area limit, and it is the kind of flicker that only decoded frames reveal.

## Correcting a failing sequence

- Lower the swing: bring the two states within 0.1 of each other, or keep both above 0.80 luminance, and the pair is no longer a general flash.
- Slow the rate to three flashes a second or fewer, then check the seam of a loop.
- Shrink the flashing area below the limit and confirm it on the largest display it will reach.
- Replace a repeated flash with one change plus a held state (a single highlight and a persistent outline).
- Avoid alternating saturated red; change hue or add luminance separation, or use a non-red colour for the alarm.
- For cuts, lengthen the held shots, reduce the brightness difference between adjacent shots, or add a fade; screen the edit, not each effect, because cuts, strobes and pulses add up.
- For noise, grain or temporal dither, lower the amplitude or blur before encoding.

## Messages that must not depend on flashing

An essential warning carries a persistent cue as well: text, an icon, a held colour or shape, and a sound or haptic where it fits. The reduced-motion preference does not cover photosensitivity, and a photosensitive viewer may not have set it: do not assume one setting solves both. If a flashing sequence is part of the design and cannot be removed, give the non-flashing route and state the limitation.

## Where flashes hide

- Hard cuts between bright and dark shots, lightning, camera flashes, muzzle flashes and explosions in a quick sequence.
- Hit flashes, damage flashes and screen shake plus flash in an action or interactive piece. Keep the tell and the contact window by shape, position and sound; do not carry them with a luminance strobe, and screen the rendered clip of the busiest fight, not one hit.
- Loop seams where the last and first frames differ strongly.
- Rapid colour pulses, alternating red states, status marks that blink.
- Regular high-contrast stripes or checks that move or flicker: the screen counts temporal transitions only, and a drifting stripe pattern can be hazardous without passing through a flash count. Avoid them, and have the result reviewed where the risk is real.

## Strobed physical work

A zoetrope, phenakistoscope or strobe turntable makes one flash per view through a slit, so the rate is the slit-passing rate (for example twelve slits at one turn a second is twelve a second) and the area is the viewing aperture. Write the rate, the aperture and the viewing distance down; compute the field in the way above; warn before the viewer reaches the device and at any listing; keep the rate steady (a drifting rate sweeps through sensitive frequencies); and offer a lit, non-strobed way to see the same motion, such as a filmed loop. Large mapped surfaces and projections raise the flashing area for any given picture, so check the area limit at the physical size.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| passes in the project, fails on the file | encoder, scaling or frame-rate change added flicker | screen the delivered file |
| passes full frame, fails in a region | whole-frame averaging | screen per pixel with the field window |
| passes on white, fails on black | transparent pixels composited differently | check every background the file ships on |
| a loop flashes only at the seam | last and first frames differ | replay across the seam; match or fade the endpoint |
| red alarm flashes below the general limit | red flash rule, not luminance | check `.red` separately |
| flashing in one monitor, not in another | display size changes the area | set `--display-css` to the real display |

## Completion checks

- [ ] The delivered file was screened, on every background it ships on, at the real display size, across any loop seam.
- [ ] No pixel exceeds three general or red flashes in a second over the area limit, or the context is stated, warned and accepted.
- [ ] Essential information has a persistent cue that does not flash.
- [ ] The result is reported as a screening of that file, never as a certification, with anything not run marked NOT RUN.
