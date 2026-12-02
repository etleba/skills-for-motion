# Viewing Conditions and Delivery Stress

> **Load when:** an experimental look has to survive a limited palette, a bright room, a different screen or surround, a saturated accent beside a neutral, or the flashing limits; or when a look that works on the proof screen is about to be promoted.

An experimental look is often fragile in exactly the way a proof hides: it relies on shadow detail, on saturation, on a fine pattern. Stress it against the real conditions before promoting it, and keep the controlled proof apart from ordinary use. `python delivery_stress.py` runs each test; its model of conditions is simple and stated, so it shows what to test on a real screen in a real room and does not replace that test.

## Limited palette, delivered and read back

A palette-limited delivery (GIF, indexed PNG, some video paths) changes texture and temporal stability, so the style experiment must be judged on the delivered file.

`python delivery_stress.py palette --input frames/ --colours 32 --dither none --priority-frames 30,31 --sample 24 --out-gif p.gif`

- **One palette for the whole sequence**, built from frames that include the rare but important states. A palette built from a sample that misses a brief highlight loses it; `--priority-frames` give those frames extra weight, and the report compares their error with the rest.
- **Allocate colours where the eye is**: more colours help gradients and skin, fewer suit flat graphics.
- **Dither by what you see.** Flat colour wants no dither. A gradient that bands may want it, with a stable pattern; error diffusion on a slightly noisy source makes pixels change palette entry between source frames that are the same, which crawls. The report gives that share (dither shimmer) and flags it above 0.5 per cent.
- **Decode and compare.** The delivered file is written and read back; each decoded frame is compared with its source (RMS error and Oklab colour difference). Judge the decoded file at the delivered size and speed.

## Ambient light, brightness and angle

`python delivery_stress.py ambient --input frames/ --glare 0.1 --brightness 0.6 --angle-contrast 0.85 --dark-smear 0.5 --white-shift 0.05 --pair "#ec7042=#202028" --sheet room.png --out-dir stressed/`

The model works in linear light: scale by the display's peak (a weaker display), shift the white, add reflected ambient light as a share of the peak and renormalise (veiling glare), reduce contrast about the mean (viewing at an angle), let dark pixels rise slowly (dark smear), and re-encode. It reports:

- **dark levels** that merge (distinct 8-bit levels below 40 before and after): shadow detail that disappears reads as one black;
- **saturation kept** (Oklab chroma after over before): a look that depends on saturated colour washes out;
- for each named **pair** of colours, the WCAG contrast ratio and Oklab difference before and after, flagged when contrast falls below the limit it met in the proof.

The numbers are stress settings, not measurements of a room: run a range (for example glare 0.02, 0.05 and 0.1, with a brightness of 0.6 to 1.0) and see where the look starts to fail; a glare of 0.1 with a weak display washes a dark picture almost to grey. Change the palette only after this shows a loss, and then test on a real screen: display mode, brightness, viewing angle and room lighting are the variables to separate from the colour proof.

## A saturated accent against a neutral

Equal luminance does not mean equal apparent brightness: a more chromatic colour tends to look brighter and draw the eye (the Helmholtz-Kohlrausch effect). `python delivery_stress.py matched --colour "#ec7042" --surround "#202028" --output swatch.png` gives the colour's relative luminance, a neutral grey of the same luminance, lightness and Oklab chroma of both, and an A and B swatch on the surround. Look at the pair at the size and surround it will have. If the accent dominates unexpectedly, adjust one of: hue, chroma, area, or the values around it, and look again. The report flags high chroma (above 0.15 Oklab, an authored threshold) as a prompt to look, not a verdict.

## Appearance under different conditions

The same colour looks different under another white point, adapting luminance, background or surround. `python delivery_stress.py appearance --colour "#ec7042" --dst-white 96.42,100,82.51 --dst-la 5 --dst-yb 10 --dst-surround dark` maps the colour's appearance under the source conditions (CAM16: lightness, chroma, hue) to the colour that gives the same appearance under the destination conditions. It reports the corresponding colour, whether it is inside the display's gamut (a clipped result is approximate), and how far it is from reusing the colour (Oklab distance). A small distance means the conditions barely matter; a large one means a single sample on one display proves little. Defaults for the destination are a dim warm room (D50-like white, 5 cd/m2 adapting luminance, 10 per cent background, dark surround); set your own.

## Flash screen

`python delivery_stress.py flash --input frames/ --fps 24 --css-scale 1` applies the WCAG 2.2 general and red flash definitions to every pixel: an opposing luminance change of at least 0.1 with the darker state under 0.80 counts as a transition, a saturated-red pair counts under the red rule, and seven or more transitions in a second (the conservative reading of more than three flashes) over more than a quarter of a ten-degree field (21,824 CSS px squared) fails; the same count over a smaller area warns. It is a screening proxy, not a certified analysis. Run it on any experiment that changes luminance quickly: glitch, interlace and persistence, strobing, audio-reactive light. `instability_probe.py` applies the screen to every level and refuses a level that fails.

The suite's exception stays: a stated, warned context such as strobed physical work (a zoetrope runs at 15 to 25 flashes a second) may exceed the limit when the user has accepted the risk. Say so in the brief and warn the audience.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| A highlight vanishes from the GIF | palette built from a sample that missed it | priority frames; more colours |
| Dither crawls on still areas | error diffusion on a noisy source | no dither, or a stable pattern |
| Shadows go black in the room | dark levels merge under glare | lift the darks; test on the real screen |
| The accent looks brighter than the headline | chroma at equal luminance | `matched`; lower chroma or area |
| The colour looks different on the destination | adaptation, background, surround | `appearance`; compare on the destination |
| The look passes on one screen only | proof conditions are not use conditions | separate colour proof from ordinary use |
| Complaints of flicker | luminance change not screened | `flash`; slow, shrink or lower contrast |

## Completion checks

- [ ] The delivered file, read back, was compared with the source.
- [ ] Dark detail, saturation and the named colour pairs were stressed with stated conditions.
- [ ] A saturated accent was judged beside a matched neutral at its real size.
- [ ] Anything that changes luminance quickly passed the flash screen, or has a stated, warned context.
- [ ] What was modelled and what was tested on a real screen are both recorded.
