# Colour, Contrast and Access

> **Load when:** choosing badge and state colours, light and dark variants, checking text contrast, colour-vision safety, forced colours and other host display settings, flashing, the amount of motion on screen, or the reduced-motion and static equivalent

## Make every state readable without motion and without colour

- The settled still must carry the full meaning: the same state, value and hierarchy as the animation's end. For reduced motion, show that still; do not simply delete the animation and leave a half-built frame. A reduced version is the complete final state, not a degraded placeholder.
- Every state that colour distinguishes also needs a non-colour cue: a word, a shape (check, cross, dash, ring), a position. Test recognition at the smallest size, at reduced contrast, in greyscale and under colour-vision simulation, then repeat the actual reading task after any fix.
- Moving or changing text in a micro-widget needs a way to pause or stop it when it would otherwise block reading, and the paused state must keep the readable text and its order.

## Check text contrast where it renders

Measure the colours as they are actually displayed: composite any transparency over its real background first, and re-check after theming, compositing and encoding.

- **WCAG 2.x ratio**: 4.5:1 for normal text, 3:1 for large text (24 px, or 18.66 px bold) and for coloured marks that carry meaning. Badge text is 11 px, so it needs 4.5:1. Many familiar badge colours fail with white text: GitHub's success green `#2da44e` gives about 3.2:1 with white. Darken the fill, use dark text, or make the text bold and larger where the design allows.
- **APCA Lc**: a newer, polarity-aware measure (dark-on-light and light-on-dark give different values). Report its signed value and the version (APCA-W3 0.0.98G-4g) alongside the WCAG ratio for judgement; it is not a WCAG 2 conformance test, and its size and weight guidance is a separate lookup: check the pair against the APCA font lookup table for that version at the badge's real size and weight, which the script does not do.

`badge_colour_check.py` computes both for each text pair, flags pairs below the WCAG threshold, checks each state colour against each theme background for the 3:1 non-text level, and compares state pairs under simulated colour-vision deficiency. It reads the colours you declare; for the re-check after theming and encoding, sample the rendered or decoded pixels (from the review sheet or the encoder's decoded frames) and run those values as a second spec.

When a pair fails, find the exact failing pair (and, in motion, the failing frame or interval) and change a real colour or the surface behind it.

## Simulate colour-vision deficiency with a named model

Check that states stay distinguishable for protanopia, deuteranopia and tritanopia. `badge_colour_check.py` uses Machado et al. (2009) severity-1.0 matrices in linear sRGB and reports OKLab distance and luminance difference per pair; red and green status colours often collapse under deuteranopia. A simulation is a model, not a viewer: fix collisions with redundant cues or a revised palette, and use reports from real users where you have them.

## Design light and dark separately

Do not invert one palette. For each polarity choose the background layers, the foreground tones, the accent strength and the depth cues that keep the same hierarchy, then compare with real content and through transitions. Badge fills that work on white can glow on near-black; borders that separate a badge from a white page may vanish on dark. Deliver separate variants through `<picture>` when the image cannot see the page's theme.

Bind colours to roles (label background, value background for each state, text on each), resolve each role per theme, and check every pair that will actually be used, including the colours a transition passes through. A theme switch should change values, not meanings.

## Build palettes from tones

- **Tonal palette**: choose the lightness stops the uses require (fill, text on fill, border, hover), adjust chroma to what the gamut allows at each lightness, check that steps look evenly spaced, and validate the real foreground and background pairs.
- **Material dynamic colour**: when a badge must sit in an app that uses Material's HCT scheme, derive its colours from the app's seed colour with the same scheme variant and assign roles by tone; then inspect the chroma and tone actually achieved (HCT reduces chroma that does not fit the gamut) and the rendered contrast. A hue rotation of a brand colour is not the same palette.

## Check colour in its surround

A colour looks different on different backgrounds and at different sizes: a small green dot next to a large grey label reads darker than the same green in a swatch. Compare the mark in its real surround, on a neutral surround and at the delivered size ratio. If the intended relation is lost, separate the mark, quieten the surround, change its size, or adjust the colour for that context.

## Respect host display settings

- **Forced colours** (Windows high contrast and similar) replace author colours with system colours at paint time; backgrounds, shadows and many fills disappear. An inline SVG micro-widget should use `currentColor` and system colour keywords for strokes and text, keep boundaries, focus and selected states visible, and be tested in forced-colours mode. An image badge is usually left as is or inverted; check it stays legible. An author's own high-contrast theme is a different mechanism; test both.
- **Increased contrast, bold text, button shapes, reduce transparency**: test the actual platform result. Replace translucency and blur with an opaque treatment when the user asks or when the background makes text unreadable, keeping the layer order.
- **Client inversion and themed sections**: some clients invert images in dark mode, or show a badge inside a themed card. Inspect the delivered asset in each context, look for exposed mattes and halos, and fix the asset or the colour roles.

## Screen for flashing

Flashing can trigger seizures. Avoid flashing in badges altogether: there is never a reason for a status mark to strobe.

- WCAG 2.2 sets the limit at three general or red flashes in any one second, unless the flashing area is small (25% of a 10-degree field: about 21,824 square CSS pixels, taking a 341 x 256 px rectangle on a 1024 x 768 screen as the field).
- `badge_motion_exposure.py` screens decoded frames against the general and red flash definitions on each background, playing repeats across the seam; it fails flashing above the area limit and warns about flashing below it.
- Screen the real displayed size: a row of identical flashing badges adds up, and a badge scaled up on a large display covers more area.

## Measure how much motion you add to a page

Motion in the periphery competes with reading. `badge_motion_exposure.py` integrates the area that changes in each frame over its duration (area-seconds as a fraction of a stated viewport), with peak changed fraction and moving time. Use it to compare reductions under the same viewing conditions (a smaller sweep, fewer plays, a shorter run). It is a proxy for exposure, not a comfort or vestibular threshold, and it counts overlapping changes once per pixel; keep peak area, travel and repetition in view separately.

## Failure modes to catch

- White text on a mid-tone fill that fails 4.5:1 at badge size.
- Red and green states with no shape or word to tell them apart.
- One palette inverted for dark mode.
- A reduced-motion version that is half an animation.
- Strobing or blinking status marks.
- Shadows and fills as the only state cues, lost under forced colours.

## Completion checks

- [ ] Every text pair meets its WCAG ratio on every background; APCA reported for judgement.
- [ ] States differ by a non-colour cue and survive colour-vision simulation.
- [ ] Light and dark variants were designed separately and every used pair checked.
- [ ] Forced colours, reduced transparency and inversion were checked where the host applies them.
- [ ] Flash screening passes; motion exposure was measured when the artefact moves.
